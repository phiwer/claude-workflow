#!/usr/bin/env python3
"""Run one read-only role of the workflow on Google's Antigravity CLI (`agy`). Optional: the skills
call it only for roles listed under "agy" in project-config.json. See references/agy.md.

    python3 run-agy.py --role code-reviewer --doc <doc> --range <base>..<head> --report <path>
    python3 run-agy.py --role critic|goldfish --doc <doc> --report <path>
    python3 run-agy.py --role researcher --brief "<question and scope>" --report <path>

The role's instructions are the plugin's own agent file. agy runs in a temporary git worktree, with
file writes and commands denied, so it can only read. Uncommitted work is not in that worktree, except
the doc. A blocked action does not make agy fail, so the report counts only if it has the verdict that
the role must give.

Exit codes: 0 a usable report was written, 2 no usable report (the reason is on stderr).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

AGENTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "agents")
SETTINGS = {"agentMode": "", "permissions": {"deny": ["write_file(*)", "command(*)"]}}
VERDICTS = {
    "code-reviewer": r"\b(CLEAN|VIOLATIONS(?::\s*\d+[^\n]*)?)",
    "goldfish": r"\b(READY|GAPS|UNCLEAR)\b",
    "critic": r"(?i)([^\n]*\bblockers?\b[^\n]*\bmajors?\b[^\n]*)",
    "researcher": r"(\bAnswer\b)",
}
INPUT = ".agy-input"


class Failure(Exception):
    pass


def git(args, cwd):
    result = subprocess.run(["git"] + args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode != 0:
        raise Failure(f"git {args[0]} failed: {result.stderr.decode('utf-8', 'replace').strip()}")
    return result.stdout


def role_text(role):
    with open(os.path.join(AGENTS, f"{role}.md"), encoding="utf-8") as handle:
        return re.sub(r"\A---\n.*?\n---\n", "", handle.read(), flags=re.S).strip()


def find_verdict(role, response):
    found = re.findall(VERDICTS[role], response)
    return found[-1].strip(" *`#|") if found else None


def put(tree, name, data):
    path = os.path.join(tree, INPUT, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data if isinstance(data, bytes) else data.encode("utf-8"))


def state(tree, doc):
    """What a run must leave alone: the changed files, and the doc and the input themselves."""
    parts = [git(["status", "--porcelain", "--untracked-files=all"], tree)]
    folder = os.path.join(tree, INPUT)
    for path in [os.path.join(folder, n) for n in sorted(os.listdir(folder))] + \
            ([os.path.join(tree, doc)] if doc else []):
        with open(path, "rb") as handle:
            parts.append(handle.read())
    return parts


def run(args, agy, root, tree):
    doc = None
    brief = []
    if args.doc:
        source = os.path.realpath(args.doc)
        doc = os.path.relpath(source, root).replace(os.sep, "/")
        if doc.startswith("../"):
            raise Failure(f"--doc {args.doc} is outside the repository")
        os.makedirs(os.path.dirname(os.path.join(tree, doc)), exist_ok=True)
        shutil.copyfile(source, os.path.join(tree, doc))
        brief.append(f"Doc: {doc}")
    if args.range:
        put(tree, "change.diff", git(["diff", "--no-ext-diff", args.range], root))
        put(tree, "commits.txt", git(["log", "--stat", "--format=%h %s%n%b", args.range], root))
        brief.append(f"Change set: {args.range}. The diff is in `{INPUT}/change.diff`, the commits in "
                     f"`{INPUT}/commits.txt`. The checkout is at the end of the range.")
    if args.brief:
        brief.append(args.brief)
    put(tree, "role.md", role_text(args.role))
    put(tree, "brief.md", "\n".join(brief) + "\n")
    prompt = (f"Read {INPUT}/role.md: it is your role, and its report format is binding. Then do the task "
              f"in {INPUT}/brief.md. You can only read files in this folder: you cannot run commands or "
              "write files, so skip steps that need them and say which you skipped. Nobody can answer "
              "questions. Your last message is the whole report, with the verdict the format asks for.")
    command = [agy, "-p", prompt, "--output-format", "json", "--settings", json.dumps(SETTINGS),
               "--print-timeout", f"{args.timeout}s"]
    if args.model:
        command += ["--model", args.model]
    if args.effort:
        command += ["--effort", args.effort]
    before = state(tree, doc)
    try:
        result = subprocess.run(command, cwd=tree, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=args.timeout + 30)
    except subprocess.TimeoutExpired:
        raise Failure(f"no answer after {args.timeout}s")
    except OSError as exc:
        raise Failure(f"agy could not be started: {exc}")
    notes = result.stderr.decode("utf-8", "replace").strip()
    try:
        answer = json.loads(result.stdout.decode("utf-8", "replace"))
        status, response = answer["status"], answer.get("response") or ""
    except (ValueError, KeyError, TypeError):
        raise Failure(f"no JSON answer (exit {result.returncode}): {notes[-800:]}")
    if result.returncode != 0 or status != "SUCCESS":
        raise Failure(f"status {status}, exit {result.returncode}: {answer.get('error') or notes[-800:]}")
    if state(tree, doc) != before:
        raise Failure("agy changed files although writing is denied; its report is not used")
    verdict = find_verdict(args.role, response)
    if not verdict:
        raise Failure("the answer has no verdict: " + (response[-400:] or notes[-400:]))
    return response, verdict, answer.get("usage") or {}, notes


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run one read-only role on the Antigravity CLI.")
    parser.add_argument("--role", required=True, choices=sorted(VERDICTS))
    parser.add_argument("--doc")
    parser.add_argument("--range", help="<base>..<head>, for code-reviewer")
    parser.add_argument("--brief", help="extra text for the brief; the question for researcher")
    parser.add_argument("--report", required=True)
    parser.add_argument("--model")
    parser.add_argument("--effort")
    parser.add_argument("--timeout", type=int, default=900, help="seconds")
    args = parser.parse_args(argv)
    if args.role == "researcher" and not args.brief:
        parser.error("researcher needs --brief")
    if args.role != "researcher" and not args.doc:
        parser.error(f"{args.role} needs --doc")
    if args.role == "code-reviewer" and not re.fullmatch(r"[^.\s-][^\s]*\.\.[^.\s][^\s]*", args.range or ""):
        parser.error("code-reviewer needs --range <base>..<head>")
    report = os.path.abspath(args.report)
    if os.path.exists(report):
        os.remove(report)
    root = tree = None
    try:
        agy = shutil.which("agy")
        if not agy:
            raise Failure("agy is not installed")
        root = os.path.realpath(git(["rev-parse", "--show-toplevel"], ".").decode().strip())
        head = args.range.split("..")[1] if args.range else "HEAD"
        folder = os.path.join(root, ".claude", "workflow", f"agy-{os.getpid()}")
        git(["worktree", "add", "--quiet", "--detach", folder, head], root)
        tree = folder
        response, verdict, usage, notes = run(args, agy, root, tree)
        os.makedirs(os.path.dirname(report), exist_ok=True)
        with open(report, "w", encoding="utf-8") as handle:
            handle.write(response.rstrip() + "\n")
        print(f"agy {args.role}: {verdict}")
        if usage.get("total_tokens"):
            print(f"tokens: {usage['total_tokens']}")
        if notes:
            print("notes: " + " ".join(notes.split())[:300])
        print(f"report: {args.report}")
        return 0
    except Failure as exc:
        print(f"agy {args.role}: no usable report: {exc}", file=sys.stderr)
        return 2
    finally:
        if tree:
            subprocess.run(["git", "worktree", "remove", "--force", tree], cwd=root,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    sys.exit(main())
