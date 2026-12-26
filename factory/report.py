"""The build's output: one build report per run in the Open Knowledge Format (Markdown with
frontmatter), and the token ledger rows."""
import glob
import json
import os
import re

from . import against_repo, progress, proof
from .common import (FactoryError, identity, commit_paths, current_ref, git, guardrails, head, load_script,
                     one_line, read_json, utc_now, write_json, write_text)


def ref_name(ref):
    """A full ref as messages show it: without refs/heads/, and an empty one as a detached HEAD."""
    return ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ref or "a detached HEAD"


def switched(run):
    """Why the checkout is no longer on the branch that the build started on, or an empty text."""
    now = current_ref(run.root)
    if run.branch is None or now == run.branch:
        return ""
    return f"the checkout was switched from {ref_name(run.branch)} to {ref_name(now)} during the build"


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
    return ledger._ledger_file(f"{run.config['specDir']}/token-ledger", run.spec["id"])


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
    user, ticket = ledger._current_user(), run.spec["id"]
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


def _cell(text):
    return one_line(text).replace("|", "\\|")


def _chunk_states(run):
    """{chunk: how it was built}: attempts in this run, or the commit of an earlier one."""
    tries = {r["chunk"]: r["attempt"] for r in run.results
             if r["verdict"] == "pass" and r["chunk"] in run.finished and
             isinstance(r["output"], dict) and r["output"].get("commit") == run.finished[r["chunk"]]}
    return {c["number"]: "not finished" if c["number"] not in run.finished else
            f"commit {run.finished[c['number']][:10]}, earlier run" if c["number"] not in tries else
            f"{tries[c['number']]}{' resumed' if run.resumed_chunk == c['number'] else ''}"
            for c in run.spec["chunks"]}


def _due_chunk(spec, check):
    """The chunk where a new check becomes due: the last that covers a `new` criterion with it."""
    ids = {c["id"] for c in spec["criteria"] if c["kind"] == "new" and c["check"] == check}
    return max((c["number"] for c in spec["chunks"] if ids & set(c["covers"])), default=None)


def _without_code(run):
    """{check: what it did without the code}, for each new check: from the `Factory-Proof:` lines of the commit
    of the chunk where it became due, or for a chunk that is not finished from its last proof in this run."""
    texts = {text: result for result, text in progress.PROOF_TEXT.items()}
    shown = {"fails": "fails", "passes": "passes", "only tests": "not tried, only tests changed"}
    found, messages = {}, {}
    for check in {c["check"] for c in run.spec["criteria"] if c["kind"] == "new"}:
        chunk = _due_chunk(run.spec, check)
        result = None
        if chunk in run.finished:
            commit = run.finished[chunk]
            if commit not in messages:
                messages[commit] = git(run.root, "show", "-s", "--no-show-signature", "--format=%B", commit).stdout
            match = re.search(rf"^\s*Factory-Proof: {re.escape(check)}: (.*)$", messages[commit], re.MULTILINE)
            result = texts.get(match.group(1).strip()) if match else None
        elif chunk is not None:
            last = next((r["output"]["proof"] for r in reversed(run.results) if r["chunk"] == chunk
                         and isinstance(r["output"], dict) and "proof" in r["output"]), [])
            result = next((p["result"] for p in last if p["check"] == check), None)
        found[check] = shown.get(result, "not tried")
    return found


def _criteria(run):
    """A table row per criterion. What holds now comes from this run's verify and nowhere else."""
    now = {}
    for r in run.results:
        if r["step"] in run.check_steps:
            now = {c["id"]: "pass" if c["exit"] == 0 else "timed out" if c["exit"] is None else "fail"
                   for c in r["output"]["checksRun"]} if r["verdict"] in ("pass", "fail") else {}
    open_keys = {key for chunk in run.spec["chunks"] if chunk["number"] not in run.finished
                 for key in chunk["covers"]}
    rows, without = [], _without_code(run)
    for c in run.spec["criteria"]:
        result = "not built" if c["id"] in open_keys else "to be checked by a person" \
            if c["kind"] == "manual" else now.get(c["check"], "not verified")
        before = run.approval["baseline"].get(c["check"], "unknown") if c["check"] else ""
        proved = without.get(c["check"], "") if c["kind"] == "new" else ""
        rows.append(f"| {c['id']} | {c['kind']} | {c['check'] or ''} | {before} | {proved} | {result} | "
                    f"{_cell(c['text'])} |")
    return rows


def _notes(run):
    """Deviations and spec gaps: of finished chunks from their commits, else from the answers."""
    by_commit, lines = {}, []
    for number, commit in sorted(run.finished.items()):     # a squash holds several chunks
        by_commit.setdefault(commit, []).append(number)
    for commit, numbers in by_commit.items():
        text = git(run.root, "show", "-s", "--no-show-signature", "--format=%B", commit).stdout
        lines += [f"- Chunk {', '.join(map(str, numbers))}: {note}"
                  for note in re.findall(r"^\s*- ((?:Deviation|Spec gap): .*)$", text, re.MULTILINE)]
    for r in run.results:
        if r["kind"] == "prompt" and r["chunk"] and r["chunk"] not in run.finished and r["output"]:
            for label, key in (("Deviation", "deviations"), ("Spec gap", "docGaps")):
                lines += [f"- Chunk {r['chunk']}: {label}: {one_line(n)}" for n in r["output"].get(key, [])]
    return list(dict.fromkeys(lines))


def _not_changed(run):
    """The literal `change` paths that a finished chunk's commit does not touch."""
    lines = []
    for chunk in run.spec["chunks"]:
        commit = run.finished.get(chunk["number"])
        if commit:
            touched = git(run.root, "log", "-1", "-m", "--first-parent", "--no-show-signature", "-z",
                          "--format=", "--name-only", "--no-renames", commit).stdout.split("\0")
            lines += [f"- Chunk {chunk['number']}: `{f['path']}`" for f in chunk["files"]
                      if f["op"] == "change" and guardrails._is_literal(f["path"])
                      and f["path"] not in touched]
    return lines


def _test_paths(run):
    """testPaths of the committed config, or None when it cannot be read: then the report says nothing about it."""
    try:
        return against_repo.project_config(run.root)["testPaths"]
    except FactoryError:
        return None


REMOVED_SHOWN = 30     # lines per file


def _removed(run, test_paths):
    """The lines that the build removed from test files that existed before it."""
    lines = []
    for entry in proof.removed_lines(run.root, run.spec, run.finished, test_paths or []):
        after = ", deleted" if entry["deleted"] else f", was `{entry['oldPath']}`" if entry["oldPath"] else ""
        lines.append(f"- `{entry['path']}`: {entry['count']} line{'' if entry['count'] == 1 else 's'}{after}")
        if entry["lines"]:
            shown, fence = entry["lines"][:REMOVED_SHOWN], "`" * max(3, _longest_ticks(entry["lines"]) + 1)
            lines += ["", f"      {fence}"] + [f"      {line}".rstrip() for line in shown] + [f"      {fence}"]
            rest = len(entry["lines"]) - len(shown)
            if rest:
                lines += ["", f"      and {rest} more line{'' if rest == 1 else 's'}"]
            lines.append("")
    while lines and not lines[-1]:
        lines.pop()
    return lines


def _longest_ticks(lines):
    return max((len(run) for line in lines for run in re.findall(r"`+", line)), default=0)


def notice(run):
    """The notice about removed test lines, or an empty text."""
    entries = proof.removed_lines(run.root, run.spec, run.finished, _test_paths(run) or [])
    if not entries:
        return ""
    count = sum(entry["count"] for entry in entries)
    return (f"Existing tests: {count} line{'' if count == 1 else 's'} removed from {len(entries)} "
            f"file{'' if len(entries) == 1 else 's'}, see the build report")


def _render(run, status, message, results):
    spec, tip = run.spec, head(run.root)
    prompts = [r for r in results if r["kind"] == "prompt"]
    reviews = [r for r in run.results if r["kind"] == "prompt" and r["chunk"] is None
               and isinstance(r["output"], dict) and "findings" in r["output"]]
    findings = [f for r in reviews for f in r["output"]["findings"]]
    failed = [r for r in run.results if r["chunk"] is None and r["verdict"] == "error"]
    review = "none" if failed or not reviews else \
        "violations" if any(f["severity"] in ("blocker", "major") for f in findings) else "clean"
    verdicts = {r["verdict"] for r in run.results if r["step"] in run.check_steps}
    checks = "fail" if "fail" in verdicts else "pass" if "pass" in verdicts else "not-run"
    costs = [r["costUsd"] for r in prompts if r["costUsd"] is not None]

    body = ["---", "type: Build Report", f"title: {json.dumps(spec['title'] + ': build', ensure_ascii=False)}",
            f"id: {spec['id']}", f"version: {spec['version']}", f"sha256: \"{spec['sha256']}\"",
            f"result: {status}", f"review: {review}",
            f"checks: {checks}", f"base: \"{run.review_range().split('..')[0]}\"",
            f"head: \"{tip}\"", f"run: {run.run_id}", f'factory: "{identity()}"', f"cost_usd: {sum(costs):.2f}",
            f"generated: {{ by: \"process:factory\", at: \"{utc_now()}\" }}",
            "---", "", f"# Build of {spec['id']} version {spec['version']}: {spec['title']}", "",
            f"Spec: `{spec['doc']}`", ""]
    if message:
        body += ["## Why it stopped", ""] + [f"> {line}".rstrip() for line in message.splitlines()] + [""]
    states = _chunk_states(run)
    body += ["## Chunks", "",
             "| Chunk | Title | Attempts |", "|-------|-------|----------|"]
    body += [f"| {c['number']} | {_cell(c['title'])} | {states[c['number']]} |" for c in spec["chunks"]]
    body += ["", "## Acceptance criteria", "",
             "| Criterion | Kind | Check | Before the build | Without the code | Now | Behaviour |",
             "|-----------|------|-------|------------------|------------------|-----|-----------|"] + _criteria(run)
    test_paths = _test_paths(run)
    if test_paths == [] and any(c["kind"] == "new" for c in spec["criteria"]):
        body += ["", proof.NOT_TRIED]
    for heading, lines in (("Deviations and spec gaps", _notes(run)),
                           ("Listed under change, but not changed", _not_changed(run)),
                           ("Removed from existing tests", _removed(run, test_paths))):
        if lines:
            body += ["", f"## {heading}", ""] + lines
    body += ["", "## Review", ""]
    if review == "none":
        body.append("NOT REVIEWED" + (f" ({one_line(failed[0]['reason'])[:120]})" if failed else "") + ".")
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
    return "\n".join(body) + "\n"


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


def _keep(run, path, reason, render):
    """The way out when the report cannot be committed: it goes to the run's folder, if it can be
    rendered, and run.warning says why."""
    run.warning = f"the build report could not be committed: {reason}"
    try:
        text = render()
    except (FactoryError, OSError):
        text = ""
    if text:
        kept = os.path.join(run.folder, os.path.basename(path))
        write_text(kept, text)
        run.report = run.rel(kept)
        run.warning += f"\nIt is in {run.report}"


def write(run, status, message):
    """Write and commit the report of a run that ended, with its ledger rows. Sets run.report.

    A report that cannot be committed goes to the run's folder, and every other file gets its old
    content back, so that nothing here looks like work on a chunk. That never changes how the run
    ended; it only sets run.warning.

    On another branch than the build's, the report goes straight to the run's folder, and the tree,
    the index and the ledger are not touched: they may hold the developer's work on that branch."""
    root, spec_id = run.root, run.spec["id"]
    path = f"{run.config['reportDir']}/{spec_id.lower()}-v{run.spec['version']}-{run.run_id}.md"
    reason = switched(run)
    if reason:
        _keep(run, path, reason, lambda: _render(run, status, message, _results(_unledgered_runs(run))))
        return
    tip, text, before = head(root), "", {}
    try:
        for name in (path, _ledger_path(run)):
            before[name] = _content(os.path.join(root, name))
        folders = _unledgered_runs(run)
        results = _results(folders)
        text = _render(run, status, message, results)
        write_text(os.path.join(root, path), text)
        ledger = _ledger(run, results)
        commit_paths(root, [path] + ([ledger] if ledger else []),
                     f"{spec_id} Record build result\n\nFactory-Run: {run.run_id}\n")
    except (FactoryError, OSError, KeyboardInterrupt) as exc:
        if head(root) == tip:   # else Ctrl-C came just after the commit
            git(root, "reset", "-q", check=False)
            for name, content in before.items():
                _restore(os.path.join(root, name), content)
            _keep(run, path, one_line(exc)[:500] or "interrupted", lambda: text)
            return
    run.report, run.ledgered = path, True
    for folder in folders:
        data = read_json(os.path.join(folder, "run.json"))
        data["ledgered"] = True
        write_json(os.path.join(folder, "run.json"), data)
