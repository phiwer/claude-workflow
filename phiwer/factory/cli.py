"""Command line of the factory."""
import argparse
import json
import os
import sys

from . import approval, evals, spec as specs, workflow
from .common import FactoryError, git, read_json, repo_root, write_text
from .engine import EXIT, Run, build


def _overrides(pairs, config):
    found = {}
    for pair in pairs or []:
        role, _, name = pair.partition("=")
        if not name or name not in config["workers"]:
            raise FactoryError(f"--worker {pair}: use <role>=<worker>, with a worker from the config "
                               f"({', '.join(sorted(config['workers']))})")
        found[role] = name
    return found


def _setup(args):
    root = repo_root(os.getcwd())
    config = workflow.load_config(root)
    flow = workflow.load(args.workflow or workflow.default_path(root))
    return root, config, flow, _overrides(args.worker, config)


def _plan(spec, flow, config, overrides):
    """The steps that a build would run, in order. Also proves every role has a worker."""
    lines = []

    def describe(step):
        if "prompt" in step:
            worker = workflow.pick_worker(config, step["role"], spec, overrides)
            return f"{step['id']}: LLM, {step['role']} = {worker['name']} ({worker.get('model', 'command')})"
        return f"{step['id']}: {step.get('uses') or step['run']}"

    for step in flow["steps"]:
        if "forEach" not in step:
            lines.append(describe(step))
            continue
        inner = [describe(s) for s in step["steps"]]
        for chunk in spec["chunks"]:
            state = "done" if chunk["done"] else "to do"
            lines.append(f"chunk {chunk['number']} ({state}): {chunk['title']}")
            if not chunk["done"]:
                lines += [f"    {text}" for text in inner]
    return lines


def cmd_check(args):
    root, config, flow, overrides = _setup(args)
    spec = specs.load(root, specs.find(root, config["specDir"], args.spec))
    plan = _plan(spec, flow, config, overrides)
    print(json.dumps(spec, indent=2, ensure_ascii=False) if args.json else
          f"{spec['doc']} is a valid build input\n" + "\n".join(plan))
    return 0


def cmd_approve(args):
    root = repo_root(os.getcwd())
    try:
        return approval.approve(root, workflow.load_config(root), args.spec, args.yes)
    except KeyboardInterrupt:
        print("\ninterrupted; the spec is not approved", file=sys.stderr)
        return 1


def cmd_build(args):
    root, config, flow, overrides = _setup(args)
    known = args.branch and git(root, "rev-parse", "-q", "--verify", f"refs/heads/{args.branch}",
                                check=False).returncode == 0
    if known:  # its spec carries the progress, so switch before reading
        git(root, "switch", "-q", args.branch)
        config = workflow.load_config(root)
        flow = workflow.load(args.workflow or workflow.default_path(root))
    spec = specs.load(root, specs.find(root, config["specDir"], args.spec))
    _plan(spec, flow, config, overrides)
    if args.branch and not known:
        git(root, "switch", "-q", "-c", args.branch)
    run = Run(root, spec, flow, config, overrides, args.allow_default_branch, args.resume)
    print(f"Building {spec['ticket']}: {spec['title']}", flush=True)
    status, message = build(run)
    print(f"\n{status.upper()}: {spec['ticket']}, ${run.cost():.2f}, records in {run.rel(run.folder)}")
    if run.report:
        print(f"Build report: {run.report}")
    if run.warning:
        print(f"factory: warning: {run.warning}", file=sys.stderr)
    if message:
        print(message)
    if status in ("parked", "interrupted"):
        print("\nThe chunk's work is uncommitted in the tree. Then either:\n"
              "  - fix it by hand and run the same command with --resume: it is checked, then committed\n"
              "  - or discard it (and correct and commit the spec if that was wrong), and run again")
    return EXIT[status]


def cmd_eval(args):
    try:
        root = repo_root(os.getcwd())
    except FactoryError:
        root = os.getcwd()
    config = workflow.load_config(root)
    flow = workflow.load(args.workflow or workflow.default_path(root))
    overrides = _overrides(args.worker, config)
    cases = evals.find(args.case, os.path.abspath(args.cases))
    if args.list:
        for name, folder in cases:
            print(f"{name}: {read_json(os.path.join(folder, 'case.json'))['description']}")
        return 0
    baseline = read_json(args.baseline) if args.baseline else None
    out = os.path.join(root, ".factory", "runs", "evals")
    write_text(os.path.join(root, ".factory", "runs", ".gitignore"), "*\n")
    document, path = evals.run_all(cases, flow, config, overrides, args.trials, out)
    print()
    for name, case in document["cases"].items():
        print(f"{'ok ' if case['ok'] else 'BAD'} {name}: {case['passRate']:.0%} of "
              f"{len(case['trials'])} trial(s), ${case['costUsd']:.2f}")
    for line in evals.compare(document, baseline) if baseline else []:
        print(line)
    print(f"results: {path}")
    return 0 if all(c["ok"] for c in document["cases"].values()) else 1


def main(argv=None):
    parser = argparse.ArgumentParser(prog="factory", description="Builds an approved spec. Code "
                                     "decides every step; an LLM only works inside single steps.")
    commands = parser.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--workflow", help="workflow file (default: .factory/build.json, else built in)")
    common.add_argument("--worker", action="append", metavar="ROLE=NAME", help="use this worker for a role")

    check = commands.add_parser("check", parents=[common], help="validate a spec and show the plan")
    check.add_argument("spec", help="ticket ID or path of the spec")
    check.add_argument("--json", action="store_true", help="print the build input as JSON")
    check.set_defaults(run=cmd_check)

    approve = commands.add_parser("approve", help="check a spec against the repo and approve its text")
    approve.add_argument("spec", help="ticket ID or path of the spec")
    approve.add_argument("--yes", action="store_true", help="run the spec's commands and approve "
                         "without asking")
    approve.set_defaults(run=cmd_approve)

    run = commands.add_parser("build", parents=[common], help="build an approved spec")
    run.add_argument("spec", help="ticket ID or path of the spec")
    run.add_argument("--branch", help="build on this branch; created if it does not exist")
    run.add_argument("--allow-default-branch", action="store_true", help="allow building on main")
    run.add_argument("--resume", action="store_true",
                     help="the uncommitted changes are work on the next chunk: check them first")
    run.set_defaults(run=cmd_build)

    ev = commands.add_parser("eval", parents=[common], help="test single steps on fixture repos")
    ev.add_argument("case", help="all, a step id, or <step>/<case>")
    ev.add_argument("--trials", type=int, default=1, help="runs per LLM case (default 1)")
    ev.add_argument("--baseline", help="an earlier results.json to compare with")
    ev.add_argument("--cases", default=evals.CASES, help="folder with eval cases")
    ev.add_argument("--list", action="store_true", help="only list the matching cases")
    ev.set_defaults(run=cmd_eval)

    args = parser.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)
    try:
        return args.run(args)
    except FactoryError as exc:
        print(f"factory: {exc}", file=sys.stderr)
        return 2
