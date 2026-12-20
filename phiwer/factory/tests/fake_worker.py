"""Stands in for an LLM. Reads the prompt on stdin, takes the next entry of the plan in
$FAKE_PLAN, changes the files it names, and prints its answer."""
import json
import os
import subprocess
import sys

plan_path = os.environ["FAKE_PLAN"]
prompt = sys.stdin.read()
with open(plan_path, encoding="utf-8") as handle:
    plan = json.load(handle)
entry = plan["calls"].pop(0)
plan.setdefault("prompts", []).append(prompt)
with open(plan_path, "w", encoding="utf-8") as handle:
    json.dump(plan, handle)
for path, text in entry.get("files", {}).items():
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
if entry.get("shell"):
    subprocess.run(entry["shell"], shell=True, check=True, stdout=subprocess.DEVNULL)
print(entry["raw"] if "raw" in entry else json.dumps(entry["answer"]))
sys.exit(entry.get("exit", 0))
