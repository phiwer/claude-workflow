#!/usr/bin/env python3
"""Record Claude Code token usage for a workflow phase.

Finds the transcript of the current session ($CLAUDE_CODE_SESSION_ID, or --session) under
$CLAUDE_CONFIG_DIR/projects and those of the subagents it spawned
(`<session>/subagents/agent-*.jsonl`), then:

  --mode record : prints what the phase used, and with --ledger-dir appends it to the ledger of the
                  ticket. Then it adds the tails: what other sessions used after their last record.
  --mode total  : prints a table of the phases in the ticket's ledger and their sum (used by
                  /wf-close), and writes nothing. The table has the non-cached output (generated)
                  tokens of each phase next to its gross total.

The ledger is a directory of CSV files in git, one per ticket: <ledger-dir>/<TICKET>.csv, each with
its own header. Read the whole ledger by globbing the directory. A record can add a tail to the file of
another ticket, so two branches can change the same file. In a merge conflict, keep the rows of both sides.

Each API response counts once. A session can run several phases, also of several tickets, so every row of a
record names its `session` and `counted_until`, the time of the last response that it counted. The next
record of that session starts after the latest `counted_until`, which is looked up in the ledger files of
every worktree and in the commits of all local and remote-tracking branches. Without --ledger-dir there is
no such time: the whole session is printed.

A phase records before its last steps, such as its commit. The next record, of any ticket, adds those as a
row `<phase>-tail` to the ledger that has the last row of that session, and prints the path of that file,
which has to be committed too. --no-tails leaves them for a later record. A tail is added only when the ticket
has a ledger in --ledger-dir, and the session's transcript is still on this machine.

Ledger rows carry a `scope` column:
  phase    : the per-phase summary (the only kind before the detail columns were added; old
             rows have a blank scope). Fills main_total / subagent_total / phase_total.
  main     : the main session's tokens, one row per (model, effort) it ran on.
  subagent : the subagents' tokens, one row per (agent_type, model, effort), with the number
             of dispatches and their outcomes (implementer DONE/STOPPED/BLOCKED, reviewer
             CLEAN/VIOLATIONS, goldfish READY/GAPS/UNCLEAR, outsider CLEAR/GAPS/UNCLEAR,
             diagrammer RENDERED/NOT_RENDERED/FAILED; for the critic the sum of its findings,
             as in Blocker:1;Major:3). A subagent that runs on after a record is a dispatch in the
             record with its first response, and has its outcome in the record with that line.
Detail rows (main, subagent) leave the phase summary columns blank, so summing phase_total
over a file counts each phase once. Files of earlier versions also have rows with the phase
ALL_PHASES_TOTAL, the sum of the others at that time: leave them out. Phase rows with a blank scope
summed every transcript line, which repeats a response's usage once per content block, and run roughly
twice as high.

`plugin_version` is the version of the plugin that this script belongs to, which is the one the session
ran. It is blank in rows from before the column, and in those of --mode detail and --mode split.

--mode detail --session <id> prints (and with --ledger-dir appends) only the detail rows of
a past session, for backfilling tickets recorded before the detail columns existed. They have no `session`
and `counted_until`, so that they don't change where a next record starts.

--mode split --ledger <old TOKEN_LEDGER.csv> --ledger-dir <dir> converts the single-file
ledger of versions before 2.10 into per-ticket files, merging with any that already exist.
It leaves the old file in place; delete it once the result looks right.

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
from typing import NamedTuple

USAGE_KEYS = ("input_tokens", "output_tokens",
              "cache_read_input_tokens", "cache_creation_input_tokens")
LEDGER_HEADER = ("timestamp", "ticket", "phase", "user", "model",
                  "main_total", "subagent_total", "subagent_count", "phase_total",
                  "scope", "agent_type", "effort", "dispatches", "outcomes",
                  "input_tokens", "output_tokens", "cache_read_tokens",
                  "cache_creation_tokens", "plugin_version", "session", "counted_until")
MANIFEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".claude-plugin", "plugin.json")
TIME_RE = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z")
# A phase row with a `counted_until`, for git grep.
COUNTED_ROW = ",phase,.*,[0-9-]*T[0-9:.]*Z"
OLD_TOTAL = "ALL_PHASES_TOTAL"
TAIL = "-tail"
# Searched in JSON, where a line break is a backslash and an n. The verdict follows a colon or stands on the line
# after a heading. A list of verdicts ("RENDERED | FAILED") is the template, not a verdict.
OUTCOME_RE = re.compile(
    r"(?:Status|Verdict)\**\s*(?::|\\n)(?:[\s*`]|\\n)*"
    r"(DONE|STOPPED|BLOCKED|CLEAN|VIOLATIONS|READY|GAPS|UNCLEAR|CLEAR|RENDERED|NOT_RENDERED|FAILED)"
    r"\b(?!\s*\|)")
# The last line of a critic's report, as agents/critic.md words it.
FINDINGS_RE = re.compile(r"Findings:[\s*]*(\d+) Blocker, (\d+) Major, \d+ Minor, \d+ Nit\b")


class Transcript(NamedTuple):
    """What one transcript file used in the period that was asked for."""
    groups: dict      # {(model, effort): {usage keys}}
    outcome: dict     # what the last message with a verdict or findings reports (_outcome), or {}
    reporter: tuple   # the (model, effort) of that message
    last: str         # time of the last response, or "" when there is none
    dispatched: bool  # whether the first response of the file is in the period
    model: str        # the model of most responses, or ""


def _time_text(moment):
    """A time as the transcripts write it. Two of these compare as text."""
    return moment.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"


def _time(value):
    """The time in the one form that compares as text, or "" when it is no time."""
    if not isinstance(value, str) or TIME_RE.fullmatch(value):
        return value if isinstance(value, str) else ""
    try:
        moment = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return ""
    return _time_text(moment) if moment.tzinfo else ""


def _find_transcripts(cfg):
    """{session id: folder} of every transcript, from one walk."""
    found = {}
    for root, _dirs, files in os.walk(os.path.join(cfg, "projects")):
        for name in files:
            if name.endswith(".jsonl"):
                found.setdefault(name[:-len(".jsonl")], root)
    return found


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


def _outcome(content):
    """What a message of an agent reports, as counts: {"READY": 1} for a verdict,
    {"Blocker": 1, "Major": 3} for the findings of a critic, {} for neither."""
    text = json.dumps(content)
    findings = FINDINGS_RE.findall(text)
    if findings:
        return {"Blocker": int(findings[-1][0]), "Major": int(findings[-1][1])}
    verdicts = OUTCOME_RE.findall(text)
    return {verdicts[-1]: 1} if verdicts else {}


def _breakdown(path, after="", upto=""):
    """What one transcript used after the time `after`, up to and including `upto`; an empty one is no limit.
    A response is written once per content block, each line repeating the same usage, so it counts once per
    message id, at the time of its first line. The transcript format is undocumented, so every field is
    optional: a missing one lands in a blank-keyed group, never an error, and a line without a time has that
    of the line before."""
    def within(time):
        return (not after or time > after) and (not upto or time <= upto)

    groups, models, starts = {}, {}, {}
    outcome, reporter = {}, ("", "")
    counted = set()
    clock = last = ""
    dispatched = None
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(obj, dict):
                    continue
                clock = _time(obj.get("timestamp")) or clock
                message = obj.get("message")
                if obj.get("type") != "assistant" or not isinstance(message, dict):
                    continue
                effort = obj.get("effort")
                key = (message.get("model") or "", effort if isinstance(effort, str) else "")
                reported = _outcome(message.get("content")) if within(clock) else {}
                if reported:
                    outcome, reporter = reported, key
                msg_id = message.get("id")
                start = starts.setdefault(msg_id, clock) if msg_id else clock
                usage = message.get("usage")
                if not isinstance(usage, dict) or not usage or msg_id in counted:
                    continue
                if msg_id:
                    counted.add(msg_id)
                if dispatched is None:
                    dispatched = within(start)
                if not within(start):
                    continue
                last = max(last, start)
                if key[0]:
                    models[key[0]] = models.get(key[0], 0) + 1
                group = groups.setdefault(key, dict.fromkeys(USAGE_KEYS, 0))
                for usage_key in USAGE_KEYS:
                    value = usage.get(usage_key)
                    if isinstance(value, int):
                        group[usage_key] += value
    except (FileNotFoundError, IsADirectoryError):
        pass
    return Transcript(groups, outcome, reporter, last, bool(dispatched),
                      max(models, key=models.get) if models else "")


def _sum(transcripts):
    """Token totals over the transcripts."""
    totals = {key: sum(group[key] for one in transcripts for group in one.groups.values())
              for key in USAGE_KEYS}
    totals["total"] = sum(totals.values())
    return totals


def _agent_type(transcript_path):
    """The subagent's type from the meta file Claude Code writes next to its transcript."""
    meta = _load_json(transcript_path[:-len(".jsonl")] + ".meta.json")
    return meta.get("agentType") or "unknown"


def _detail_rows(main, subs):
    """Ledger detail cells (scope .. cache_creation_tokens, preceded by model) for a session, from the
    Transcript of the main session and the (agent type, Transcript) of each subagent:
    a list of (model, scope, agent_type, effort, dispatches, outcomes, in, out, read, create)."""
    rows = []
    for (model, effort), tokens in sorted(main.groups.items()):
        rows.append((model, "main", "", effort, "", "") + tuple(tokens[k] for k in USAGE_KEYS))
    agents = {}
    for agent_type, one in subs:
        # The verdict can be in a later line of a response that an earlier record counted.
        groups = one.groups or ({one.reporter: dict.fromkeys(USAGE_KEYS, 0)} if one.outcome else {})
        for (model, effort), tokens in groups.items():
            entry = agents.setdefault((agent_type, model, effort), {
                "tokens": dict.fromkeys(USAGE_KEYS, 0), "dispatches": 0, "outcomes": {}})
            entry["dispatches"] += one.dispatched
            for name, count in one.outcome.items():
                entry["outcomes"][name] = entry["outcomes"].get(name, 0) + count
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


def _plugin_version():
    return _load_json(MANIFEST).get("version") or ""


def _full_row(row, version="", session="", counted_until=""):
    """The row padded to the header's width, with these three in the last columns."""
    last = (version, session, counted_until)
    return tuple(row) + ("",) * (len(LEDGER_HEADER) - len(last) - len(row)) + last


def _append_ledger(ledger_path, rows):
    """Append full rows to the git-committed token ledger, writing the header first if the file
    is new. Best-effort: a failure here must never abort the phase. Returns whether it worked."""
    try:
        os.makedirs(os.path.dirname(ledger_path) or ".", exist_ok=True)
        is_new = not os.path.exists(ledger_path)
        if not is_new:
            _migrate_ledger(ledger_path)
        with open(ledger_path, "a", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            if is_new:
                writer.writerow(LEDGER_HEADER)
            writer.writerows(rows)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"token-usage: could not write ledger {ledger_path}: {exc}", file=sys.stderr)
        return False
    return True


def _file_name(ticket):
    return re.sub(r"[^A-Za-z0-9._-]", "_", ticket)


def _ledger_file(ledger_dir, ticket):
    """Path of a ticket's ledger file, or "" when no ledger directory was given."""
    if not ledger_dir:
        return ""
    return os.path.join(ledger_dir, _file_name(ticket) + ".csv")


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


def _ledger_detail(stamp, ticket, phase, user, main, subs):
    return [(stamp, ticket, phase, user, row[0], "", "", "", "") + row[1:]
            for row in _detail_rows(main, subs)]


def _record_rows(stamp, ticket, phase, user, main, subs):
    """The phase row and the detail rows of one record."""
    main_total = _sum([main])["total"]
    sub_total = _sum([one for _type, one in subs])["total"]
    return [(stamp, ticket, phase, user, main.model, main_total, sub_total,
             sum(one.dispatched for _type, one in subs), main_total + sub_total, "phase"),
            *_ledger_detail(stamp, ticket, phase, user, main, subs)]


def _load_json(path):
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as handle:
                return json.load(handle)
        except (ValueError, OSError):
            return {}
    return {}


def _git(cwd, *args, no_match=()):
    """Output of a git command. Raises OSError when it fails; an exit code in `no_match` is no failure."""
    try:
        result = subprocess.run(("git",) + args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                encoding="utf-8", errors="replace", timeout=60, check=False)
    except subprocess.SubprocessError as exc:
        raise OSError(str(exc)) from exc
    if result.returncode and result.returncode not in no_match:
        raise OSError(f"git {args[0]}: {result.stderr.strip() or result.returncode}")
    return result.stdout


def _counted_rows(text):
    """The phase rows in the text of a ledger that say how far a session was counted. Each line is read on its
    own, so a damaged one spoils no other."""
    for line in text.split("\n"):
        if ",phase," not in line:
            continue
        cells = next(csv.reader([line.rstrip("\r")]), [])
        row = dict(zip(LEDGER_HEADER, cells))
        if row.get("scope") == "phase" and row.get("session") and _time(row.get("counted_until")):
            row["counted_until"] = _time(row["counted_until"])
            yield row


def _folder_rows(folder):
    if not os.path.isdir(folder):
        return
    for name in sorted(os.listdir(folder)):
        if name.endswith(".csv"):
            with open(os.path.join(folder, name), encoding="utf-8", errors="replace", newline="") as handle:
                yield from _counted_rows(handle.read())


def _repository(ledger_dir):
    """(The root of the checkout, the path of the ledger folder in it), or None outside a git repository. The
    folder need not exist yet."""
    real = place = os.path.realpath(ledger_dir)
    while not os.path.exists(os.path.join(place, ".git")):
        if place == os.path.dirname(place):
            return None
        place = os.path.dirname(place)
    top = os.path.realpath(_git(place, "rev-parse", "--show-toplevel").rstrip("\n"))
    return top, os.path.relpath(real, top)


def _worktree_rows(ledger_dir):
    """The rows of this ledger folder in the files of every worktree."""
    found = _repository(ledger_dir)
    if not found:
        return
    for line in _git(found[0], "worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree "):
            yield from _folder_rows(os.path.join(line[len("worktree "):], found[1]))


def _branch_rows(ledger_dir):
    """The rows of this ledger folder in the commits of all local and remote-tracking branches."""
    found = _repository(ledger_dir)
    if not found:
        return
    top, folder = found
    commits = sorted(set(_git(top, "for-each-ref", "--format=%(objectname)", "refs/heads", "refs/remotes").split()))
    if commits:  # without one, git grep would search the working tree
        yield from _counted_rows(_git(top, "--literal-pathspecs", "grep", "-a", "-h", "-G", "--no-color",
                                      "--no-line-number", "--no-column", "-e", COUNTED_ROW, *commits, "--", folder,
                                      no_match=(1,)))


def _last_rows(ledger_dir):
    """Returns ({session: its last row}, the sessions in the files of ledger_dir, whether every place could be
    read). The last row is the one with the largest `counted_until`; of equal ones, the one recorded last."""
    last = {}
    own = set()
    complete = True
    for source, mine in ((_branch_rows, False), (_worktree_rows, False), (_folder_rows, True)):
        try:
            for row in source(ledger_dir):
                session = row["session"]
                if mine:
                    own.add(session)
                known = last.get(session)
                if not known or ((row["counted_until"], row["timestamp"])
                                 >= (known["counted_until"], known["timestamp"])):
                    last[session] = row
        except (OSError, csv.Error) as exc:
            complete = False
            print(f"token-usage: could not look up in every branch and worktree what was counted, so no tails are "
                  f"added: {exc}", file=sys.stderr)
    return last, own, complete


def _subagent_transcripts(session_dir, sid):
    return sorted(glob.glob(os.path.join(session_dir, sid, "subagents", "**", "agent-*.jsonl"),
                            recursive=True))


def _read_subagents(paths, after="", upto=""):
    """The (agent type, Transcript) of each subagent."""
    return [(_agent_type(path), _breakdown(path, after, upto)) for path in paths]


def _detail(args, cfg, sid):
    """Backfill: emit only the detail rows of a (past) session."""
    session_dir = _find_transcripts(cfg).get(sid) if sid else None
    if not session_dir:
        print("token-usage: session transcript not found; skipping", file=sys.stderr)
        return
    main_tx = os.path.join(session_dir, f"{sid}.jsonl")
    stamp = datetime.datetime.fromtimestamp(
        os.path.getmtime(main_tx), datetime.timezone.utc).isoformat(timespec="seconds")
    ticket = args.ticket or "unknown"
    rows = [_full_row(row) for row in _ledger_detail(
        stamp, ticket, args.phase, _current_user(), _breakdown(main_tx),
        _read_subagents(_subagent_transcripts(session_dir, sid)))]
    writer = csv.writer(sys.stdout)
    writer.writerow(LEDGER_HEADER)
    writer.writerows(rows)
    if args.ledger_dir:
        _append_ledger(_ledger_file(args.ledger_dir, ticket), rows)


def _record(args, cfg, sid, started):
    if not sid:
        print("token-usage: no CLAUDE_CODE_SESSION_ID; skipping", file=sys.stderr)
        return
    folders = _find_transcripts(cfg)
    if sid not in folders:
        print("token-usage: session transcript not found; skipping", file=sys.stderr)
        return
    last, own, complete = _last_rows(args.ledger_dir) if args.ledger_dir else ({}, set(), False)
    after = last[sid]["counted_until"] if sid in last else ""
    # The main transcript comes first: what a subagent writes from now on is after its last response.
    main = _breakdown(os.path.join(folders[sid], f"{sid}.jsonl"), after)
    until = main.last or after
    # Without any time in the main transcript, responses that have one wait for the next record.
    subs = _read_subagents(_subagent_transcripts(folders[sid], sid), after,
                           (until or "0") if args.ledger_dir else "")
    section, _combined = _phase_section(_sum([main]), _sum([one for _type, one in subs]),
                                        sum(one.dispatched for _type, one in subs))
    print(section)
    if not args.ledger_dir:
        return
    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    version = _plugin_version()
    _append_ledger(_ledger_file(args.ledger_dir, args.ticket), [
        _full_row(row, version, sid, until)
        for row in _record_rows(stamp, args.ticket, args.phase, _current_user(), main, subs)])
    if args.no_tails or not complete:
        return
    for session in sorted(own - {sid}):
        try:
            if session in folders:
                _add_tail(args.ledger_dir, folders[session], last[session], started)
        except Exception as exc:  # pylint: disable=broad-except  # a tail never costs the phase
            print(f"token-usage: could not add the tail of session {session}: {exc}", file=sys.stderr)


def _add_tail(ledger_dir, session_dir, row, started):
    """Add what a session used after its last row, to the ticket and phase of that row. Everything in the tail
    comes from the row and the transcripts, so that two branches write the same text."""
    session, after, ticket = row["session"], row["counted_until"], row["ticket"]
    path = _ledger_file(ledger_dir, ticket)
    if not os.path.isfile(path):
        return

    def changed(transcript):
        moment = datetime.datetime.fromtimestamp(os.path.getmtime(transcript), datetime.timezone.utc)
        return _time_text(moment) >= after

    main_tx = os.path.join(session_dir, f"{session}.jsonl")
    main = _breakdown(main_tx if changed(main_tx) else "", after, started)
    subs = _read_subagents(filter(changed, _subagent_transcripts(session_dir, session)), after, started)
    until = max([main.last] + [one.last for _type, one in subs])
    if not until:
        return
    phase = row["phase"] if row["phase"].endswith(TAIL) else row["phase"] + TAIL
    rows = _record_rows(until, ticket, phase, row["user"], main, subs)
    if _append_ledger(path, [_full_row(one, row["plugin_version"], session, until) for one in rows]):
        print(f"token-usage: added {phase} of {ticket} to {path}")


def _number(text):
    return int(text) if text and text.isdigit() else 0


def _total(args):
    path = _ledger_file(args.ledger_dir, args.ticket)
    phases = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8", errors="replace", newline="") as handle:
            for row in csv.DictReader(handle):
                if not row.get("phase") or row["phase"] == OLD_TOTAL:
                    continue
                phase = phases.setdefault(row["phase"], {"subagents": 0, "output": 0, "total": 0})
                if row.get("scope") in ("main", "subagent"):
                    phase["output"] += _number(row.get("output_tokens"))
                else:
                    phase["subagents"] += _number(row.get("subagent_count"))
                    phase["total"] += _number(row.get("phase_total"))
    if not phases:
        print("token-usage: no per-phase usage recorded yet", file=sys.stderr)
        return
    lines = [
        "## Token Usage (all phases)",
        "",
        "| phase | subagents | output (non-cached) | total tokens |",
        "|-------|----------:|--------------------:|-------------:|",
    ]
    for name, phase in phases.items():
        lines.append(f"| {name} | {phase['subagents']} | {_fmt(phase['output'])} | {_fmt(phase['total'])} |")
    grand_output = sum(phase["output"] for phase in phases.values())
    grand = sum(phase["total"] for phase in phases.values())
    lines.append(f"| **grand total** |  | **{_fmt(grand_output)}** | **{_fmt(grand)}** |")

    lines.append("")
    lines.append("_\"output (non-cached)\" is generated tokens, which are never served "
                 "from cache; the remainder of each phase's total is input, the bulk of "
                 "it cache reads._")
    print("\n".join(lines))


def main():
    started = _time_text(datetime.datetime.now(datetime.timezone.utc))
    parser = argparse.ArgumentParser(description="Record workflow phase token usage.")
    parser.add_argument("--phase", default="", help="phase key, e.g. wf-build")
    parser.add_argument("--mode", choices=["record", "total", "detail", "split"], default="record",
                        help="default: record")
    parser.add_argument("--session", default="",
                         help="session id to read instead of $CLAUDE_CODE_SESSION_ID "
                              "(for --mode detail backfills)")
    parser.add_argument("--ledger-dir", default="",
                         help="directory of the git-committed per-ticket CSV ledger "
                              "(e.g. {specDir}/token-ledger); omit to skip ledger writing")
    parser.add_argument("--ledger", default="",
                         help="--mode split only: the old single-file ledger to convert")
    parser.add_argument("--ticket", default="", help="ticket id, which names the ledger file")
    parser.add_argument("--no-tails", action="store_true",
                         help="--mode record only: do not add what other sessions used after their last record")
    args = parser.parse_args()

    cfg = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    sid = args.session or os.environ.get("CLAUDE_CODE_SESSION_ID", "")

    if args.mode == "record" and not (args.phase and args.ticket):
        parser.error("--mode record needs --phase and --ticket")
    if args.mode == "total" and not (args.ticket and args.ledger_dir):
        parser.error("--mode total needs --ticket and --ledger-dir")

    if args.mode == "split":
        _split(args)
    elif args.mode == "total":
        _total(args)
    elif args.mode == "detail":
        _detail(args, cfg, sid)
    else:
        _record(args, cfg, sid, started)


if __name__ == "__main__":
    main()
