"""Loads the workflow and the config, and enforces the rules a JSON Schema cannot express."""
import os

from .common import HERE, FactoryError, read_json, validate

KINDS = ("uses", "run", "prompt", "forEach")
PLACEHOLDERS = ("ticket", "doc", "chunk", "attempt", "base", "head", "range", "diff", "feedback")
IN_GROUP = ("guardrails", "commit")


def kind(step):
    found = [k for k in KINDS if k in step]
    if len(found) != 1:
        raise FactoryError(f"step {step['id']}: needs exactly one of {', '.join(KINDS)}")
    return found[0]


def _check_step(step, grouped, folder):
    sid = step["id"]
    what = kind(step)
    if what == "prompt":
        for key in ("role", "access", "output"):
            if key not in step:
                raise FactoryError(f"step {sid}: a prompt step needs {key}")
        for key in ("prompt", "output"):
            step[key] = os.path.normpath(os.path.join(folder, step[key]))
            if not os.path.isfile(step[key]):
                raise FactoryError(f"step {sid}: {key} file {step[key]} does not exist")
        rule = step.get("verdict", {})
        if rule and ("failIfAny" in rule) == ("field" in rule and "map" in rule):
            raise FactoryError(f"step {sid}: verdict needs either field and map, or failIfAny")
        for value in step.get("brief", {}).values():
            try:
                value.format(**dict.fromkeys(PLACEHOLDERS, ""))
            except (KeyError, ValueError, IndexError) as exc:
                raise FactoryError(f"step {sid}: unknown placeholder in brief: {exc}")
    else:
        extra = {"role", "access", "brief", "output", "verdict"} & set(step)
        if extra:
            raise FactoryError(f"step {sid}: {', '.join(sorted(extra))} only fits a prompt step")
    if what == "uses" and (step["uses"] in IN_GROUP) != grouped:
        place = "inside" if step["uses"] in IN_GROUP else "outside"
        raise FactoryError(f"step {sid}: {step['uses']} belongs {place} a forEach group")
    if what == "uses" and step.get("onFail") == "continue":
        raise FactoryError(f"step {sid}: a built-in action cannot be skipped with onFail: continue")
    if step.get("onFail") == "retry" and not grouped:
        raise FactoryError(f"step {sid}: onFail: retry needs a forEach group")


def load(path):
    """The workflow with absolute file paths and an explicit onFail on every step."""
    path = os.path.abspath(path)
    flow = read_json(path)
    validate(flow, "workflow.schema.json", path)
    folder = os.path.dirname(path)
    seen = set()
    for step in flow["steps"]:
        group = kind(step) == "forEach"
        if group and "steps" not in step:
            raise FactoryError(f"step {step['id']}: forEach needs steps")
        for inner in [step] + (step["steps"] if group else []):
            if inner["id"] in seen:
                raise FactoryError(f"step id {inner['id']} is used twice")
            seen.add(inner["id"])
            if not group and "steps" in inner:
                raise FactoryError(f"step {inner['id']}: steps needs forEach")
            if not (group and inner is step):
                if kind(inner) == "forEach":
                    raise FactoryError(f"step {inner['id']}: groups cannot be nested")
                _check_step(inner, group, folder)
                inner.setdefault("onFail", "retry" if group else "halt")
        if group:
            _check_group(step)
    if flow["steps"][0].get("uses") != "preflight":
        raise FactoryError("the first step must be uses: preflight")
    for step in flow["steps"]:
        if step.get("access") == "write":
            raise FactoryError(f"step {step['id']}: write access is only possible inside forEach, "
                               f"where guardrails run before the commit")
    return flow


def _check_group(group):
    """Whatever a project customises, nothing is committed that the guardrails did not just pass."""
    actions = [s.get("uses") for s in group["steps"]]
    if actions.count("commit") != 1 or actions[-1] != "commit" or actions[-2:-1] != ["guardrails"]:
        raise FactoryError(f"group {group['id']}: must end with guardrails, then commit")


def load_config(root):
    """Defaults, overlaid with the project's .factory/config.json (roles and workers by name)."""
    config = read_json(os.path.join(HERE, "defaults", "config.json"))
    path = os.path.join(root, ".factory", "config.json")
    if os.path.exists(path):
        own = read_json(path)
        validate(own, "config.schema.json", path)
        for key, value in own.items():
            if key in ("roles", "workers"):
                config[key].update(value)
            else:
                config[key] = value
    for name, worker in config["workers"].items():
        if (worker["adapter"] == "command") != ("command" in worker):
            raise FactoryError(f"worker {name}: command is for the command adapter, and required there")
        if worker["adapter"] == "claude" and "model" not in worker:
            raise FactoryError(f"worker {name}: the claude adapter needs a model")
    return config


def default_path(root):
    own = os.path.join(root, ".factory", "build.json")
    return own if os.path.exists(own) else os.path.join(HERE, "defaults", "build.json")


def pick_worker(config, role, spec, overrides):
    """Command line, then the spec's `implementer` (builder role only), then the config's role."""
    name = overrides.get(role) or (spec.get("builder") if role == "builder" else None) \
        or config["roles"].get(role)
    if name not in config["workers"]:
        raise FactoryError(f"role {role}: no worker named {name!r} in the config "
                           f"(known: {', '.join(sorted(config['workers']))})")
    worker = dict(config["workers"][name], name=name)
    if role == "builder" and role not in overrides and spec.get("builderEffort"):
        worker["effort"] = spec["builderEffort"]
    return worker
