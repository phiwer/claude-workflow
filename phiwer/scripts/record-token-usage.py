#!/usr/bin/env python3
"""Record Claude Code token usage for a workflow phase.

Locates the current session's transcript via $CLAUDE_CODE_SESSION_ID (searched
under $CLAUDE_CONFIG_DIR/projects), sums its `usage` plus the usage of any
subagents it spawned (`<session>/subagents/agent-*.jsonl`), then:

  --mode record : writes a "## Token Usage" section into the phase artifact (if
                  given) and a tokenUsage entry into the workflow context JSON.
  --mode total  : reads the context's recorded per-phase usage and writes a
                  "## Token Usage (all phases)" grand-total table into the
                  artifact (used by /wf-close). The table surfaces non-cached
                  output (generated) tokens per phase alongside the gross total.

If --ledger-dir is given, every --mode record call also appends to a git-committed CSV
ledger (ticket, phase, who ran it, model, tokens) -- unlike the context JSON (gitignored,
deleted by /wf-close) and the per-doc markdown tables (scattered across many files), the
ledger is a durable, structured record of what every feature/phase actually cost, and who
ran it. The ledger is one file per ticket, <ledger-dir>/<TICKET>.csv, so branches working on
different tickets never edit the same file and merging them cannot conflict. Read the whole
ledger by globbing the directory; each file has its own header. --mode total appends one further row per feature with phase="ALL_PHASES_TOTAL",
attributed to whoever ran the completing phase -- i.e. who completed the feature.

Ledger rows carry a `scope` column:
  phase    : the per-phase summary (the only kind before the detail columns were added; old
             rows have a blank scope). Fills main_total / subagent_total / phase_total.
  main     : the main session's tokens, one row per (model, effort) it ran on.
  subagent : the subagents' tokens, one row per (agent_type, model, effort), with the number
             of dispatches and their outcomes (implementer DONE/STOPPED/BLOCKED, reviewer
             CLEAN/VIOLATIONS).
Detail rows (main, subagent) leave the phase summary columns blank, so summing phase_total
over a file still counts each phase once. Every row counts each API response once (by
message id). Phase rows with a blank scope predate that: they summed every transcript line,
which repeats a response's usage once per content block, and run roughly twice as high.

--mode detail --session <id> prints (and with --ledger-dir appends) only the detail rows of
a past session, for backfilling tickets recorded before the detail columns existed.

--mode split --ledger <old TOKEN_LEDGER.csv> --ledger-dir <dir> converts the single-file
ledger of versions before 2.10 into per-ticket files, merging with any that already exist.
It leaves the old file in place; delete it once the result looks right.

A session can run several phases. Each API response belongs to the first ticket and phase that
recorded it: --mode record remembers the message ids per session in token-session-<id>.json next
to the context file, and later phases of that session leave them out.

Best-effort: any missing file is treated as zero and never aborts the phase.
"""
import argparse
import csv
import datetime
import glob
import json
import os
import re
import subprocess
import sys

USAGE_KEYS = ("input_tokens", "output_tokens",
              "cache_read_input_tokens", "cache_creation_input_tokens")
LEDGER_HEADER = ("timestamp", "ticket", "phase", "user", "model",
                  "main_total", "subagent_total", "subagent_count", "phase_total",
                  "scope", "agent_type", "effort", "dispatches", "outcomes",
                  "input_tokens", "output_tokens", "cache_read_tokens",
                  "cache_creation_tokens")
OUTCOME_RE = re.compile(r"(?:Status|Verdict):?\**:?\s*`?(DONE|STOPPED|BLOCKED|CLEAN|VIOLATIONS)")


def _find_main_transcript(cfg, sid):
    base = os.path.join(cfg, "projects")
    target = f"{sid}.jsonl"
    for root, _dirs, files in os.walk(base):
        if target in files:
            return root, os.path.join(root, target)
    return None, None


def _sum_file(path, skip=frozenset()):
    """Token totals of one transcript. A response is written once per content block, each
    line repeating the same usage, so it is counted once per message id. Ids in `skip` are left
    out."""
    totals = dict.fromkeys(USAGE_KEYS, 0)
    seen = set()
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                message = obj.get("message")
                if not isinstance(message, dict):
                    continue
                usage = message.get("usage") or {}
                msg_id = message.get("id")
                if msg_id and (msg_id in seen or msg_id in skip):
                    continue
                seen.add(msg_id)
                for key in USAGE_KEYS:
                    value = usage.get(key)
                    if isinstance(value, int):
                        totals[key] += value
    except (FileNotFoundError, IsADirectoryError):
        pass
    totals["total"] = sum(totals[k] for k in USAGE_KEYS)
    return totals


def _sum_files(paths, skip=frozenset()):
    """Totals over the transcripts, and how many of them have anything outside `skip`."""
    agg = dict.fromkeys(USAGE_KEYS, 0)
    count = 0
    for path in paths:
        one = _sum_file(path, skip)
        if one["total"] or not skip:
            count += 1
        for key in USAGE_KEYS:
            agg[key] += one[key]
    agg["total"] = sum(agg[k] for k in USAGE_KEYS)
    return agg, count


def _message_ids(path):
    ids = set()
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                try:
                    message = json.loads(line).get("message")
                except (ValueError, AttributeError):
                    continue
                if isinstance(message, dict) and message.get("usage") and message.get("id"):
                    ids.add(message["id"])
    except (FileNotFoundError, IsADirectoryError):
        pass
    return ids


def _session_file(context_path, sid):
    return os.path.join(os.path.dirname(context_path) or ".", f"token-session-{sid}.json")


def _save_session(path, owners):
    """Write the ids of this session, and drop the files of sessions a month old: Claude Code
    removes their transcripts after about that time."""
    limit = datetime.datetime.now().timestamp() - 31 * 24 * 3600
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(owners, handle)
        for old in glob.glob(os.path.join(os.path.dirname(path), "token-session-*.json")):
            if os.path.getmtime(old) < limit:
                os.remove(old)
    except OSError as exc:
        print(f"token-usage: could not write {path}: {exc}", file=sys.stderr)


def _fmt(number):
    return f"{number:,}"


def _row(label, data, bold_total=False):
    total = f"**{_fmt(data['total'])}**" if bold_total else _fmt(data["total"])
    return (f"| {label} | {_fmt(data['input_tokens'])} | {_fmt(data['output_tokens'])} "
            f"| {_fmt(data['cache_read_input_tokens'])} "
            f"| {_fmt(data['cache_creation_input_tokens'])} | {total} |")


def _phase_section(main, sub, subcount):
    combined = {k: main[k] + sub[k] for k in USAGE_KEYS}
    combined["total"] = main["total"] + sub["total"]
    lines = [
        "## Token Usage",
        "",
        "| scope | input | output | cache-read | cache-create | total |",
        "|-------|------:|-------:|-----------:|-------------:|------:|",
        _row("main session", main),
    ]
    if subcount:
        lines.append(_row(f"subagents (×{subcount})", sub))
    lines.append(_row("**phase total**", combined, bold_total=True))
    lines.append("")
    lines.append("_As of phase completion; main session + spawned subagents. "
                 "Excludes this recording step and the phase's final summary._")
    lines.append("")
    return "\n".join(lines), combined


def _upsert(artifact, heading, body):
    """Insert or replace a section that begins with an exact heading line."""
    try:
        with open(artifact, encoding="utf-8") as handle:
            content = handle.read()
    except FileNotFoundError:
        return False
    pattern = re.compile(r"(?m)^" + re.escape(heading) + r"\n.*?(?=\n## |\Z)", re.S)
    if pattern.search(content):
        content = pattern.sub(body.rstrip() + "\n", content, count=1)
    else:
        content = content.rstrip() + "\n\n" + body.rstrip() + "\n"
    with open(artifact, "w", encoding="utf-8") as handle:
        handle.write(content)
    return True


def _current_user():
    """Best-effort identity of whoever is running this phase. git identity is preferred over
    the OS login since it reflects the actual developer on a shared machine, and matches how
    the rest of this project already attributes work (commit authorship)."""
    for cmd in (("git", "config", "user.name"), ("git", "config", "user.email")):
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=5, check=False)
        except (OSError, subprocess.SubprocessError):
            continue
        value = result.stdout.strip()
        if result.returncode == 0 and value:
            return value
    try:
        return os.getlogin()
    except OSError:
        return os.environ.get("USER") or os.environ.get("USERNAME") or "unknown"


def _extract_primary_model(path):
    """Best-effort: the most common `message.model` value in a transcript. Not load-bearing
    for anything else this script does -- if the field is absent (older transcript formats,
    subagent files that don't carry it) this just returns "" and the ledger row leaves the
    column blank rather than failing."""
    counts = {}
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                model = (obj.get("message") or {}).get("model")
                if model:
                    counts[model] = counts.get(model, 0) + 1
    except (FileNotFoundError, IsADirectoryError):
        pass
    return max(counts, key=counts.get) if counts else ""


def _breakdown(path, skip=frozenset()):
    """Tokens of one transcript grouped by (model, effort), counting each API response once.
    Returns ({(model, effort): {usage keys}}, outcome). `outcome` is the last Status/Verdict
    keyword the agent wrote (its report), or "". The transcript format is undocumented, so
    every field is optional: a missing one lands in a blank-keyed group, never an error."""
    groups = {}
    seen = set()
    outcome = ""
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                message = obj.get("message")
                if obj.get("type") != "assistant" or not isinstance(message, dict):
                    continue
                found = OUTCOME_RE.findall(json.dumps(message.get("content")))
                if found:
                    outcome = found[-1]
                usage = message.get("usage") or {}
                msg_id = message.get("id")
                if not usage or (msg_id and (msg_id in seen or msg_id in skip)):
                    continue
                seen.add(msg_id)
                effort = obj.get("effort")
                key = (message.get("model") or "", effort if isinstance(effort, str) else "")
                group = groups.setdefault(key, dict.fromkeys(USAGE_KEYS, 0))
                for usage_key in USAGE_KEYS:
                    value = usage.get(usage_key)
                    if isinstance(value, int):
                        group[usage_key] += value
    except (FileNotFoundError, IsADirectoryError):
        pass
    return groups, outcome


def _agent_type(transcript_path):
    """The subagent's type from the meta file Claude Code writes next to its transcript."""
    meta = _load_context(transcript_path[:-len(".jsonl")] + ".meta.json")
    return meta.get("agentType") or "unknown"


def _detail_rows(main_tx, sub_paths, skip=frozenset()):
    """Ledger detail cells (scope .. cache_creation_tokens, preceded by model) for a session:
    a list of (model, scope, agent_type, effort, dispatches, outcomes, in, out, read, create)."""
    rows = []
    for (model, effort), tokens in sorted(_breakdown(main_tx, skip)[0].items()):
        rows.append((model, "main", "", effort, "", "") + tuple(tokens[k] for k in USAGE_KEYS))
    agents = {}
    for path in sub_paths:
        groups, outcome = _breakdown(path, skip)
        agent_type = _agent_type(path)
        for (model, effort), tokens in groups.items():
            entry = agents.setdefault((agent_type, model, effort), {
                "tokens": dict.fromkeys(USAGE_KEYS, 0), "dispatches": 0, "outcomes": {}})
            entry["dispatches"] += 1
            if outcome:
                entry["outcomes"][outcome] = entry["outcomes"].get(outcome, 0) + 1
            for key in USAGE_KEYS:
                entry["tokens"][key] += tokens[key]
    for (agent_type, model, effort), entry in sorted(agents.items()):
        outcomes = ";".join(f"{name}:{count}" for name, count in sorted(entry["outcomes"].items()))
        rows.append((model, "subagent", agent_type, effort, entry["dispatches"], outcomes)
                    + tuple(entry["tokens"][k] for k in USAGE_KEYS))
    return rows


def _migrate_ledger(ledger_path):
    """Widen a ledger written with an older, shorter header to the current one, padding its
    rows, so appended rows line up with the header."""
    with open(ledger_path, encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    if not rows or tuple(rows[0]) == LEDGER_HEADER:
        return
    if tuple(rows[0]) != LEDGER_HEADER[:len(rows[0])]:
        print(f"token-usage: {ledger_path} has an unrecognised header; appending as-is",
              file=sys.stderr)
        return
    width = len(LEDGER_HEADER)
    with open(ledger_path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(LEDGER_HEADER)
        writer.writerows(row + [""] * (width - len(row)) for row in rows[1:])


def _append_ledger(ledger_path, *rows):
    """Append rows to the git-committed token ledger, writing the header first if the file
    is new. Short rows are padded to the header's width. Best-effort: a failure here must
    never abort the phase."""
    if not ledger_path:
        return
    try:
        os.makedirs(os.path.dirname(ledger_path) or ".", exist_ok=True)
        is_new = not os.path.exists(ledger_path)
        if not is_new:
            _migrate_ledger(ledger_path)
        with open(ledger_path, "a", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            if is_new:
                writer.writerow(LEDGER_HEADER)
            for row in rows:
                writer.writerow(tuple(row) + ("",) * (len(LEDGER_HEADER) - len(row)))
    except OSError as exc:
        print(f"token-usage: could not write ledger {ledger_path}: {exc}", file=sys.stderr)


def _ledger_file(ledger_dir, ticket):
    """Path of a ticket's ledger file, or "" when no ledger directory was given."""
    if not ledger_dir:
        return ""
    return os.path.join(ledger_dir, re.sub(r"[^A-Za-z0-9._-]", "_", ticket) + ".csv")


def _split(args):
    """Convert a single-file ledger into per-ticket files in --ledger-dir."""
    if not args.ledger or not args.ledger_dir:
        print("token-usage: --mode split needs --ledger and --ledger-dir", file=sys.stderr)
        return
    with open(args.ledger, encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    if not rows or tuple(rows[0]) != LEDGER_HEADER[:len(rows[0])]:
        print(f"token-usage: {args.ledger} has an unrecognised header; nothing written",
              file=sys.stderr)
        return
    width = len(LEDGER_HEADER)
    by_ticket = {}
    for row in rows[1:]:
        if row:
            by_ticket.setdefault(row[1] if len(row) > 1 and row[1] else "unknown", []).append(
                row + [""] * (width - len(row)))
    os.makedirs(args.ledger_dir, exist_ok=True)
    for ticket, old_rows in sorted(by_ticket.items()):
        path = _ledger_file(args.ledger_dir, ticket)
        if os.path.exists(path):
            _migrate_ledger(path)
            with open(path, encoding="utf-8", newline="") as handle:
                existing = list(csv.reader(handle))[1:]
            old_rows = sorted(old_rows + [r for r in existing if r not in old_rows],
                              key=lambda r: r[0])
        with open(path, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(LEDGER_HEADER)
            writer.writerows(old_rows)
    print(f"token-usage: wrote {len(rows) - 1} rows to {len(by_ticket)} files in "
          f"{args.ledger_dir}; {args.ledger} left in place")


def _ledger_detail(stamp, ticket, phase, user, main_tx, sub_paths, skip=frozenset()):
    return [(stamp, ticket, phase, user, row[0], "", "", "", "") + row[1:]
            for row in _detail_rows(main_tx, sub_paths, skip)]


def _load_context(path):
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as handle:
                return json.load(handle)
        except (ValueError, OSError):
            return {}
    return {}


def _worktree_roots():
    """Every checkout of the current repository (main first), or [] outside git."""
    try:
        result = subprocess.run(("git", "worktree", "list", "--porcelain"), capture_output=True,
                                text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    if result.returncode != 0:
        return []
    return [line[len("worktree "):] for line in result.stdout.splitlines()
            if line.startswith("worktree ")]


def _merge_stray_contexts(context_path, data):
    """Best-effort recovery for a context file written into a worktree instead of the main
    checkout. Confirmed on TRA-1531: /wf-design wrote its context (and its token usage) under
    the worktree after EnterWorktree, while /wf-build and /wf-close used the main checkout's
    file, so the design phase was missing from the grand total. Copies in phases and keys the
    main file lacks; never overwrites, so a phase is never counted twice. Returns the list of
    stray files merged."""
    target = os.path.realpath(context_path)
    name = os.path.basename(context_path)
    usage = data.setdefault("tokenUsage", {})
    merged = []
    for root in _worktree_roots():
        candidate = os.path.join(root, ".claude", "workflow", name)
        if not os.path.isfile(candidate) or os.path.realpath(candidate) == target:
            continue
        stray = _load_context(candidate)
        for phase, value in (stray.get("tokenUsage") or {}).items():
            if phase not in usage:
                usage[phase] = value
            elif usage[phase] != value:
                print(f"token-usage: {candidate} has a different '{phase}' entry; "
                      f"keeping the one in {context_path}", file=sys.stderr)
        for key, value in stray.items():
            if key not in ("tokenUsage", "tokenUsageTotal", "lastPhase"):
                data.setdefault(key, value)
        merged.append(candidate)
        print(f"token-usage: merged stray context {candidate} into {context_path}",
              file=sys.stderr)
    if merged:
        data["tokenUsageTotal"] = sum(v.get("total", 0) for v in usage.values())
    return merged


def _subagent_transcripts(session_dir, sid):
    return sorted(glob.glob(os.path.join(session_dir, sid, "subagents", "**", "agent-*.jsonl"),
                            recursive=True))


def _detail(args, cfg, sid):
    """Backfill: emit only the detail rows of a (past) session."""
    session_dir, main_tx = _find_main_transcript(cfg, sid) if sid else (None, None)
    if not main_tx:
        print("token-usage: session transcript not found; skipping", file=sys.stderr)
        return
    stamp = datetime.datetime.fromtimestamp(
        os.path.getmtime(main_tx), datetime.timezone.utc).isoformat(timespec="seconds")
    rows = _ledger_detail(stamp, args.ticket or "unknown", args.phase, _current_user(),
                          main_tx, _subagent_transcripts(session_dir, sid))
    writer = csv.writer(sys.stdout)
    writer.writerow(LEDGER_HEADER)
    writer.writerows(rows)
    _append_ledger(_ledger_file(args.ledger_dir, args.ticket or "unknown"), *rows)


def _record(args, cfg, sid):
    if not sid:
        print("token-usage: no CLAUDE_CODE_SESSION_ID; skipping", file=sys.stderr)
        return
    session_dir, main_tx = _find_main_transcript(cfg, sid)
    if not main_tx:
        print("token-usage: session transcript not found; skipping", file=sys.stderr)
        return
    sub_paths = _subagent_transcripts(session_dir, sid)
    data = _load_context(args.context)
    owner = f"{args.ticket or data.get('featureId') or 'unknown'}/{args.phase}"
    session_file = _session_file(args.context, sid)
    owners = _load_context(session_file)
    skip = {msg_id for msg_id, by in owners.items() if by != owner}
    for path in [main_tx] + sub_paths:
        for msg_id in _message_ids(path):
            owners.setdefault(msg_id, owner)
    main = _sum_file(main_tx, skip)
    sub, subcount = _sum_files(sub_paths, skip)
    section, combined = _phase_section(main, sub, subcount)

    if args.artifact:
        _upsert(args.artifact, "## Token Usage", section)

    _merge_stray_contexts(args.context, data)
    usage = data.setdefault("tokenUsage", {})
    usage[args.phase] = {
        "main": main, "subagents": sub,
        "subagentCount": subcount, "total": combined["total"],
    }
    data["tokenUsageTotal"] = sum(v.get("total", 0) for v in usage.values())
    os.makedirs(os.path.dirname(args.context) or ".", exist_ok=True)
    with open(args.context, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    _save_session(session_file, owners)
    print(section)

    if args.ledger_dir:
        ticket = args.ticket or data.get("featureId") or "unknown"
        model = _extract_primary_model(main_tx)
        stamp = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        user = _current_user()
        _append_ledger(
            _ledger_file(args.ledger_dir, ticket),
            (stamp, ticket, args.phase, user, model,
             main["total"], sub["total"], subcount, combined["total"], "phase"),
            *_ledger_detail(stamp, ticket, args.phase, user, main_tx, sub_paths, skip))


def _total(args):
    data = _load_context(args.context)
    if _merge_stray_contexts(args.context, data):
        with open(args.context, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
    usage = data.get("tokenUsage", {})
    if not usage:
        print("token-usage: no per-phase usage recorded yet", file=sys.stderr)
        return
    lines = [
        "## Token Usage (all phases)",
        "",
        "| phase | subagents | output (non-cached) | total tokens |",
        "|-------|----------:|--------------------:|-------------:|",
    ]
    grand = 0
    grand_output = 0
    for phase, value in usage.items():
        grand += value.get("total", 0)
        output = ((value.get("main") or {}).get("output_tokens", 0)
                  + (value.get("subagents") or {}).get("output_tokens", 0))
        grand_output += output
        lines.append(f"| {phase} | {value.get('subagentCount', 0)} "
                     f"| {_fmt(output)} | {_fmt(value.get('total', 0))} |")

    lines.append(f"| **grand total** |  | **{_fmt(grand_output)}** | **{_fmt(grand)}** |")

    lines.append("")
    lines.append("_\"output (non-cached)\" is generated tokens, which are never served "
                 "from cache; the remainder of each phase's total is input, the bulk of "
                 "it cache reads._")
    body = "\n".join(lines)
    if args.artifact:
        _upsert(args.artifact, "## Token Usage (all phases)", body)
    print(body)

    if args.ledger_dir:
        ticket = args.ticket or data.get("featureId") or "unknown"
        _append_ledger(_ledger_file(args.ledger_dir, ticket), (
            datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            ticket, "ALL_PHASES_TOTAL", _current_user(), "",
            "", "", "", grand, "phase",
        ))


def main():
    parser = argparse.ArgumentParser(description="Record workflow phase token usage.")
    parser.add_argument("--phase", default="", help="phase key, e.g. wf-build")
    parser.add_argument("--context", default="", help="path to {FEATURE-ID}-context.json")
    parser.add_argument("--artifact", default="", help="phase artifact markdown file")
    parser.add_argument("--mode", choices=["record", "total", "detail", "split"],
                        default="record")
    parser.add_argument("--session", default="",
                         help="session id to read instead of $CLAUDE_CODE_SESSION_ID "
                              "(for --mode detail backfills)")
    parser.add_argument("--ledger-dir", default="",
                         help="directory of the git-committed per-ticket CSV ledger "
                              "(e.g. {specDir}/token-ledger); omit to skip ledger writing")
    parser.add_argument("--ledger", default="",
                         help="--mode split only: the old single-file ledger to convert")
    parser.add_argument("--ticket", default="",
                         help="ticket id for the ledger row; defaults to the context file's "
                              "featureId if omitted")
    args = parser.parse_args()

    cfg = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    sid = args.session or os.environ.get("CLAUDE_CODE_SESSION_ID", "")

    if args.mode == "split":
        _split(args)
    elif args.mode in ("record", "total") and not args.context:
        parser.error("--context is required for --mode " + args.mode)
    elif args.mode == "total":
        _total(args)
    elif args.mode == "detail":
        _detail(args, cfg, sid)
    else:
        if not args.phase:
            print("token-usage: --phase required for record mode", file=sys.stderr)
            return
        _record(args, cfg, sid)


if __name__ == "__main__":
    main()
