"""Calls one LLM worker. This is the only module that knows a vendor.

A worker gets a prompt and a JSON Schema and returns a JSON answer. `claude` wraps Claude Code;
`command` runs any other program: prompt on stdin, answer as JSON in {output_file} when the
command names it, otherwise on stdout.
"""
import json
import os
import re

from .common import FactoryError, one_line, read_json, read_text, run_process, schema_errors, write_text

READ_TOOLS = "Read,Grep,Glob"
WRITE_TOOLS = "Read,Grep,Glob,Edit,Write,Bash"
DENIED_TOOLS = "Bash(git commit *),Bash(git push *),Bash(git reset *),Bash(git stash *)"


class WorkerError(Exception):
    """No usable answer: crash, timeout, limit, or an answer that does not fit the schema."""

    def __init__(self, message, usage=None, cost=None):
        super().__init__(message)
        self.usage = usage
        self.cost = cost


def _parse_answer(text):
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*\n(.*?)\n```", text, re.DOTALL)
    try:
        return json.loads(fenced.group(1) if fenced else text)
    except ValueError:
        raise WorkerError(f"the answer is not JSON: {one_line(text)[:300] or '(empty)'}")


def _claude(worker, root, prompt, schema_file, access, folder):
    argv = ["claude", "-p", "--output-format", "json",
            "--json-schema", json.dumps(read_json(schema_file)),
            "--model", worker["model"],
            "--permission-mode", "acceptEdits" if access == "write" else "dontAsk",
            "--permission-prompts", "none",
            "--tools", WRITE_TOOLS if access == "write" else READ_TOOLS,
            "--allowedTools", WRITE_TOOLS if access == "write" else READ_TOOLS,
            "--disallowedTools", DENIED_TOOLS,
            # Same behaviour for every user: no personal settings, hooks, plugins or MCP servers.
            "--setting-sources", "project", "--strict-mcp-config", "--no-session-persistence"]
    if worker.get("effort"):
        argv += ["--effort", worker["effort"]]
    if worker.get("maxCostUsd"):
        argv += ["--max-budget-usd", str(worker["maxCostUsd"])]
    code, out, err = run_process(argv, root, prompt, worker.get("timeoutSec"))
    write_text(os.path.join(folder, "raw.txt"), out + (f"\n--- stderr\n{err}" if err else ""))
    if code is None:
        raise WorkerError(f"timed out after {worker['timeoutSec']}s")
    try:
        data = json.loads(out)
    except ValueError:
        raise WorkerError(f"claude exited {code} without JSON: {one_line(err or out)[:300]}")
    raw = data.get("usage") or {}
    usage = {"input": raw.get("input_tokens", 0), "output": raw.get("output_tokens", 0),
             "cacheRead": raw.get("cache_read_input_tokens", 0),
             "cacheWrite": raw.get("cache_creation_input_tokens", 0)}
    cost = data.get("total_cost_usd")
    if data.get("is_error") or not isinstance(data.get("structured_output"), dict):
        detail = data.get("result") or data.get("errors") or ""
        raise WorkerError(f"claude gave no answer ({data.get('subtype')}): {one_line(detail)[:300]}",
                          usage, cost)
    return data["structured_output"], usage, cost


def _command(worker, root, prompt, schema_file, access, folder):
    output_file = os.path.join(folder, "answer.json")
    values = {"{prompt_file}": os.path.join(folder, "prompt.md"), "{schema_file}": schema_file,
              "{output_file}": output_file, "{model}": worker.get("model", ""),
              "{effort}": worker.get("effort", ""), "{access}": access}
    argv = list(worker["command"])
    for key, value in values.items():
        argv = [part.replace(key, value) for part in argv]
    code, out, err = run_process(argv, root, prompt, worker.get("timeoutSec"))
    write_text(os.path.join(folder, "raw.txt"), out + (f"\n--- stderr\n{err}" if err else ""))
    if code is None:
        raise WorkerError(f"timed out after {worker['timeoutSec']}s")
    if code != 0:
        raise WorkerError(f"{argv[0]} exited {code}: {one_line(err or out)[:300]}")
    if any("{output_file}" in part for part in worker["command"]):
        if not os.path.exists(output_file):
            raise WorkerError(f"{argv[0]} wrote no {output_file}")
        out = read_text(output_file)
    return _parse_answer(out), None, None


ADAPTERS = {"claude": _claude, "command": _command}


def build_prompt(prompt_file, brief, schema_file):
    """The same text for every vendor, so that eval results can be compared between them."""
    text = read_text(prompt_file)
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.DOTALL).strip()
    lines = "\n".join(f"{key}: {value}" for key, value in brief.items() if value)
    return (f"{text}\n\n---\n\n# Your brief\n\n{lines}\n\n# Your answer\n\n"
            f"You were started by a script and nobody can answer questions. Instead of the report "
            f"format above, answer with one JSON object that fits this JSON Schema, and nothing "
            f"else:\n\n```json\n{json.dumps(read_json(schema_file), indent=2)}\n```\n")


def call(worker, root, prompt, schema_file, access, folder):
    """Returns (answer, usage or None, cost in USD or None). Raises WorkerError."""
    write_text(os.path.join(folder, "prompt.md"), prompt)
    try:
        answer, usage, cost = ADAPTERS[worker["adapter"]](worker, root, prompt, schema_file, access,
                                                          folder)
    except FactoryError as exc:
        raise WorkerError(str(exc))
    errors = schema_errors(answer, read_json(schema_file))
    if errors:
        raise WorkerError("the answer does not fit the schema: " + "; ".join(errors[:5]), usage, cost)
    return answer, usage, cost
