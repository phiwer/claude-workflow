#!/usr/bin/env python3
"""Report what ran for a ticket, against what the plugin says should run:
python3 ledger-report.py <TICKET-ID>... [--ledger-dir docs/specs/token-ledger]

Reads only the token ledger of each ticket (record-token-usage.py writes it) and prints
  ran:      the plugin version, the model of each phase, and its dispatches by agent and model, with their
            outcomes. The rows `<phase>-tail` belong to their phase.
  differs:  each fact that is not what this plugin states: the model of a phase (hooks/register.ts) or of an agent
            (its frontmatter), a design without a researcher, a dispatch without an outcome, and a review after
            which no subagent ran the tests on the model that the skill names. `none` when there is none.

The statements are those of the plugin that this script belongs to, also for a ticket that ran on an earlier version.
/wf-close gets the same lines from close-check.py. Writes nothing and exits 0. Stdlib only.
"""
import argparse
import csv
import glob
import json
import os
import re
from typing import NamedTuple

PLUGIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OWN = "phiwer:"
OLD_TOTAL = "ALL_PHASES_TOTAL"
# A small ticket runs in the session of this command.
COMMAND = {"small": "wf-design"}
# The agent types that can run the tests. The other built-in ones, such as web-fetch, have a purpose of their own.
GENERAL = ("general-purpose", "claude")
# How an agent's file words the line that record-token-usage.py takes the outcome from.
REPORTS = re.compile(r"\*\*(?:Status|Verdict):\*\*|^Status: |^`Findings: <n>", re.M)


class Stated(NamedTuple):
    """What the plugin says."""
    version: str
    phases: dict   # {skill: model}
    agents: dict   # {name: (model, whether it reports an outcome)}
    runners: dict  # {skill: the model of the subagent that runs the tests}


class Phase:
    """What the ledger has of one phase, its tail included."""

    def __init__(self):
        self.models, self.main_models = [], []
        self.agents = {}  # {(agent type, model): [dispatches, {outcome: count}]}
        self.detailed = False


def read(*parts):
    with open(os.path.join(PLUGIN, *parts), encoding="utf-8") as handle:
        return handle.read()


def stated():
    agents = {}
    for path in glob.glob(os.path.join(PLUGIN, "agents", "*.md")):
        text = read(path)
        model = re.search(r"^model:\s*(\S+)", text, re.M)
        agents[os.path.basename(path)[:-len(".md")]] = (model.group(1) if model else "", bool(REPORTS.search(text)))
    phases = dict(re.findall(r"^\s*'phiwer:([\w-]+)': '(\w+)',$", read("hooks", "register.ts"), re.M))
    runners = {}
    for skill in phases:
        found = re.search(r"subagent with `model: (\w+)`\s+runs?\s+the\s", read("skills", skill, "SKILL.md"))
        if found:
            runners[skill] = found.group(1)
    return Stated(json.loads(read(".claude-plugin", "plugin.json"))["version"], phases, agents, runners)


def number(text):
    return int(text) if text and text.isdigit() else 0


def add(names, name):
    if name and not name.startswith("<") and name not in names:  # "<synthetic>" is no model
        names.append(name)


def read_ledger(path):
    """({phase: Phase}, the plugin versions), in the order of the file."""
    phases, versions = {}, []
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as handle:
        for row in csv.DictReader(handle):
            name = re.sub(r"-tail$", "", row.get("phase") or "")
            if not name or name == OLD_TOTAL:
                continue
            add(versions, row.get("plugin_version"))
            phase, scope, model = phases.setdefault(name, Phase()), row.get("scope"), row.get("model") or ""
            if scope == "subagent":
                entry = phase.agents.setdefault((row.get("agent_type") or "unknown", model), [0, {}])
                entry[0] += number(row.get("dispatches"))
                for outcome in filter(None, (row.get("outcomes") or "").split(";")):
                    key, _, count = outcome.partition(":")
                    entry[1][key] = entry[1].get(key, 0) + number(count)
            else:
                add(phase.main_models if scope == "main" else phase.models, model)
            phase.detailed = phase.detailed or scope in ("main", "subagent")
    return phases, versions


def command(phase):
    """The skill that a phase key belongs to: wf-build for wf-build-s2."""
    name = re.sub(r"-s\d+$", "", phase)
    return COMMAND.get(name, name)


def ran(phases):
    lines = []
    for name, phase in phases.items():
        models = " and ".join(phase.main_models or phase.models) or "an unknown model"
        lines.append(f"{name} on {models}{'' if phase.detailed else ', no details recorded'}")
        for (agent, model), (count, outcomes) in phase.agents.items():
            text = ";".join(f"{key}:{value}" for key, value in outcomes.items())
            lines.append(f"{name}: {count} {agent} on {model or 'an unknown model'}{': ' + text if text else ''}")
    return lines


def without_outcome(agent, phases):
    """(dispatches without an outcome, all dispatches) of an agent. A verdict is counted once per report, over the
    whole ticket, since it can come after the record that has the dispatch. The findings of a critic are a sum that
    does not tell the number of reports, so there a phase without any is what shows."""
    entries = [entry for phase in phases.values() for (name, _), entry in phase.agents.items() if name == agent]
    total = sum(count for count, _ in entries)
    if any("Blocker" in outcomes for _, outcomes in entries):
        return sum(count for count, outcomes in entries if not outcomes), total
    return max(0, total - sum(sum(outcomes.values()) for _, outcomes in entries)), total


def differs(phases, plugin):
    lines = []
    for name, phase in phases.items():
        wanted = plugin.phases.get(command(name), "")
        lines += [f"{name} on {model}, not {wanted} (hooks/register.ts)"
                  for model in phase.main_models or phase.models if wanted not in model]
    used = list(dict.fromkeys(key for phase in phases.values() for key in phase.agents))
    own = [(agent, model, agent[len(OWN):]) for agent, model in used
           if agent.startswith(OWN) and agent[len(OWN):] in plugin.agents]
    for agent, model, name in own:
        wanted = plugin.agents[name][0]
        if model and wanted not in model:
            lines.append(f"{agent} on {model}, not {wanted} (agents/{name}.md)"
                         f"{', unless the spec names it' if name == 'implementer' else ''}")
    designs = [phase for name, phase in phases.items() if re.fullmatch(r"wf-design(-s\d+)?", name) and phase.detailed]
    if designs and not any(agent == f"{OWN}researcher" for phase in designs for agent, _ in phase.agents):
        lines.append(f"wf-design without a {OWN}researcher")
    for agent in dict.fromkeys(agent for agent, _, name in own if plugin.agents[name][1]):
        missing, total = without_outcome(agent, phases)
        if missing:
            lines.append(f"{missing} of {total} {agent} without an outcome")
    for skill, wanted in plugin.runners.items():
        agents = [key for name, phase in phases.items() if command(name) == skill for key in phase.agents]
        if (any(agent == f"{OWN}code-reviewer" for agent, _ in agents)
                and not any(agent in GENERAL and wanted in model for agent, model in agents)):
            lines.append(f"{skill} without a subagent on {wanted} for the tests (skills/{skill}/SKILL.md)")
    return lines


def report(path):
    """The `ran:` and `differs:` lines of a ledger file."""
    if not os.path.exists(path):
        return ["ran: no ledger", "differs: not checked: no ledger"]
    plugin = stated()
    phases, versions = read_ledger(path)
    version = f"plugin {', '.join(versions)}" if versions else "plugin version not recorded"
    return [f"ran: {line}" for line in [f"{version}, compared with what {plugin.version} says", *ran(phases)]] + [
        f"differs: {line}" for line in differs(phases, plugin) or ["none"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("tickets", nargs="+", metavar="TICKET-ID")
    parser.add_argument("--ledger-dir", default="docs/specs/token-ledger")
    args = parser.parse_args()
    for ticket in args.tickets:
        print(f"ticket: {ticket}")
        print("\n".join(report(os.path.join(args.ledger_dir, f"{ticket}.csv"))))


if __name__ == "__main__":
    main()
