"""Command line of the factory."""
import argparse
import contextlib
import json
import os
import sys

from . import (against_repo, approval, close, close_session, commands, contract, design, evals, progress, proof, status,
               ticket, viewer, workflow, workspace)
from .common import HERE, FactoryError, current_ref, identity, read_json, refuse_own_repo, repo_root, write_text
from .engine import EXIT, Run, build

ENDED = {"passed": "Built", "parked": "Parked, a person has to decide", "failed": "Failed",
         "error": "Stopped by an error", "interrupted": "Interrupted"}


def _overrides(pairs, config):
    found = {}
    for pair in pairs or []:
        role, _, name = pair.partition("=")
        if not name or name not in config["workers"]:
            raise FactoryError(f"--worker {pair}: use <role>=<worker>, with a worker from the config "
                               f"({', '.join(sorted(config['workers']))})")
        found[role] = name
    return found


def _here():
    """The root of the checkout that the command was started in, or None outside a git repo."""
    try:
        return repo_root(os.getcwd())
    except FactoryError:
        return None


def _in_workspace(args):
    """The workspace that the command was started in, or None; refuses --repo anywhere else."""
    here = _here()
    if here is not None and workspace.is_workspace(here):
        return here
    if args.repo is not None:
        raise FactoryError(f"--repo {args.repo} is for a workspace, a git repo with {workspace.LIST}; "
                           f"{os.path.realpath(os.getcwd())} is in none. Leave out --repo")
    return None


def _options(args):
    """The options that the user gave, in the order of the help, without --repo: for printed commands."""
    found = []
    for action in args.parser._actions:
        if not action.option_strings or action.dest in ("help", "repo"):
            continue
        value, flag = getattr(args, action.dest, None), action.option_strings[0]
        if value is None or value is False or value == action.default:
            continue
        if value is True:
            found.append(flag)
        elif isinstance(value, list):
            for item in value:
                found += [flag, item]
        else:
            found += [flag, str(value)]
    return found


def _checkout(args, target, say=True):
    """The checkout that a command for one repo starts from: the one it was started in, or in a workspace the
    main checkout of the chosen repo, after `<ID>: <name>` on standard error. The place of the run then
    names the repo."""
    root = _in_workspace(args)
    if root is None:
        return repo_root(os.getcwd())
    spec_id = target.upper()
    if target.endswith(".md") or not contract.SPEC_ID.fullmatch(spec_id):
        raise FactoryError(f"{root} is a workspace, so factory {args.command} needs a ticket ID, like WF-14, "
                           f"not {target}")
    name, folder = workspace.choose(root, spec_id, args.repo, args.command, _options(args))
    if say:
        print(f"{spec_id}: {name}", file=sys.stderr, flush=True)
    args.stack.enter_context(commands.started_in(root, name))
    return folder


def _home(args, say=True):
    """The ticket's home when it has one, else the checkout the command starts from."""
    return ticket.home(_checkout(args, args.spec, say), args.spec)


def _setup(args, root):
    config = workflow.load_config(root)
    flow = workflow.load(args.workflow or workflow.default_path(root))
    return root, config, flow, _overrides(args.worker, config)


def _plan(spec, flow, config, overrides, finished=()):
    """The steps that a build would run, in order. Also proves every role has a worker."""
    lines = []

    def describe(step):
        if "prompt" in step:
            worker = workflow.pick_worker(config, step["role"], overrides)
            return f"{step['id']}: LLM, {step['role']} = {worker['name']} ({worker.get('model', 'command')})"
        return f"{step['id']}: {step.get('uses') or step['run']}"

    for step in flow["steps"]:
        if "forEach" not in step:
            lines.append(describe(step))
            continue
        inner = [describe(s) for s in step["steps"]]
        for chunk in spec["chunks"]:
            done = chunk["number"] in finished
            lines.append(f"chunk {chunk['number']} ({'done' if done else 'to do'}): {chunk['title']}")
            if not done:
                lines += [f"    {text}" for text in inner]
    return lines


def cmd_check(args):
    root, config, flow, overrides = _setup(args, _home(args))
    spec = approval.load(root, contract.find(root, config["specDir"], ticket.target_in(root, args.spec)))
    finished = progress.read(root, spec, config)
    approval.stop_on(spec["doc"], against_repo.compare(root, spec, config, finished))
    plan = _plan(spec, flow, config, overrides, finished)
    results = None
    if finished:
        checks = ["Checks: not run, because they show the state before the build and chunks are finished."]
    elif args.run_checks:
        results = _run_checks(root, spec, sys.stderr if args.json else sys.stdout)
        checks = against_repo.verdict(spec, results)
    else:
        checks = ["Checks: not run. Add --run-checks to run them."]
    if args.json:
        if args.run_checks:
            print("\n".join(checks), file=sys.stderr, flush=True)
        print(json.dumps(spec, indent=2, ensure_ascii=False))
        return 0
    try:
        found = approval.verify(root, spec)
        state = f"approved by {found['approvedBy']} at {found['approvedAt']}"
    except FactoryError as exc:
        state = str(exc)
    print(("\n" if results is not None else "") + approval.summary(root, spec, config, checks, state))
    if args.details:
        print("\n" + approval.details(root, spec, config, results) + "\n\nSteps:\n" +
              "\n".join(f"  {line}" for line in plan))
    return 0


def _run_checks(root, spec, out):
    """Runs the checks before the build, and returns their results. Problems raise FactoryError."""
    def say(text):
        print(text, file=out, flush=True)

    if spec["checks"]:
        say(approval.commands(spec))
    say("Running the checks:")
    results, problems = against_repo.baseline(root, spec, log=say)
    approval.stop_on(spec["doc"], problems, against_repo.what_to_do(spec, results))
    return results


def _in_one_repo(args, spec_id):
    """For start and design: the checkout to start from and the worktree option. In a workspace, with
    --repo, the repo's main checkout, and always a worktree for a ticket without a home."""
    root = _in_workspace(args)
    if root is None:
        return repo_root(os.getcwd()), args.worktree
    if args.worktree is False:
        raise FactoryError(f"{root} is a workspace, where a ticket without a home always gets a worktree, so "
                           "that no main checkout is switched; leave out --no-worktree")
    folder = workspace.choose(root, spec_id, args.repo, args.command, [])[1]
    args.stack.enter_context(commands.started_in(root, args.repo))
    return folder, True


def cmd_start(args):
    spec_id = args.id.upper()
    if not contract.SPEC_ID.fullmatch(spec_id):
        raise FactoryError(f"{args.id} is not an ID like WF-14")
    root = _in_workspace(args)
    if root is not None and args.repo is None:
        names = ", ".join(workspace.load(root)) or "none"
        raise FactoryError(f"{root} is a workspace, and factory start creates a branch and a worktree, so it "
                           f"needs the repo: factory start --repo <name> {spec_id}, with a name of the list: "
                           f"{names}")
    folder, worktree = _in_one_repo(args, spec_id)
    print(ticket.start(folder, spec_id, lambda text: print(text, file=sys.stderr, flush=True), worktree))
    return 0


def cmd_design(args):
    spec_id = args.id.upper()
    if not contract.SPEC_ID.fullmatch(spec_id):
        raise FactoryError(f"{args.id} is not an ID like WF-14")
    log = lambda text: print(text, file=sys.stderr, flush=True)     # noqa: E731
    if args.repo is None:
        return design.run(repo_root(os.getcwd()), spec_id, " ".join(args.description), log, args.worktree)
    folder, worktree = _in_one_repo(args, spec_id)
    return design.run(folder, spec_id, " ".join(args.description), log, worktree)


def cmd_repo(args):
    try:
        root = repo_root(os.getcwd())
    except FactoryError:
        root = os.path.realpath(os.getcwd())     # refused as no workspace
    return workspace.add(root, args.url, args.purpose, args.also,
                         lambda text: print(text, file=sys.stderr, flush=True))


def cmd_approve(args):
    root = ticket.require_home(_checkout(args, args.spec), args.spec)
    try:
        return approval.approve(root, workflow.load_config(root), ticket.target_in(root, args.spec), args.yes,
                                    args.details)
    except KeyboardInterrupt:
        print("\ninterrupted; the spec is not approved", file=sys.stderr)
        return 1


def cmd_close(args):
    """1 means that a person has something to do, so whatever else goes wrong is a FactoryError: 2."""
    if args.record_only and args.force:
        raise FactoryError("use --record-only or --force, not both")
    start = _checkout(args, args.spec)
    try:
        if not args.record_only:
            return close_session.run(start, args.spec, args.force)
        root = ticket.home(start, args.spec)
        path, problems = close.close(root, workflow.load_config(root), ticket.target_in(root, args.spec))
    except FactoryError:
        raise
    except KeyboardInterrupt:
        raise FactoryError("interrupted; the close record is not complete")
    except Exception as exc:
        raise FactoryError(f"unexpected {type(exc).__name__}: {exc}")
    close.print_problems(path, problems)
    if problems:
        return 1
    print(f"{path} is complete")
    return 0


def cmd_template(args):
    # The file's bytes as they are: a text stream would turn \n into \r\n on Windows.
    path = os.path.join(HERE, "spec-template.md")
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError as exc:
        raise FactoryError(f"cannot read {path}: {exc}")
    sys.stdout.flush()
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()
    return 0


def _set_aside(root):
    """Whether a proof left files set aside."""
    try:
        return bool(proof.pending(root))
    except FactoryError:
        return True     # a manifest that cannot be read: the copies are still there


def cmd_build(args):
    root = ticket.require_home(_checkout(args, args.spec), args.spec)
    refuse_own_repo(root)
    root, config, flow, overrides = _setup(args, root)
    spec = approval.load(root, approval.find(root, config, ticket.target_in(root, args.spec)))
    _plan(spec, flow, config, overrides)
    run = Run(root, spec, flow, config, overrides)
    print(f"Building {spec['id']} version {spec['version']}: {spec['title']}", flush=True)
    print(f"Until it ends, do not edit files in {root} or switch its branch.", flush=True)
    result, message = build(run)
    print(f"\n{ENDED[result]}: {spec['id']} version {spec['version']}, ${run.cost():.2f}")
    if message:
        print(f"Why: {message}")
    if run.report:
        print(f"Build report: {run.report}")
    print(f"Records: {run.rel(run.folder)}")
    if run.warning:
        print(f"factory: warning: {run.warning}", file=sys.stderr)
    if result == "passed":
        if run.notices:
            print("\n" + "\n".join(f"Look at this: {notice}" for notice in run.notices))
        person = approval.manual(spec)
        if person:
            print("\nFor you to check:\n" + "\n".join(person))
        print(f"\nNext: {commands.factory('status' if run.warning else 'close', spec['id'])}")
    # The ways on are commands for the build's branch: not shown when the checkout is on another one, nor
    # while files are set aside, when the reason says what to do.
    if result != "passed" and run.results and run.results[0]["verdict"] == "pass" \
            and current_ref(root) == run.branch and not _set_aside(root):     # it got past preflight
        try:
            text = status.ways_on(root, spec, config, progress.read(root, spec, config))
        except FactoryError as exc:
            text = str(exc)     # the build's own result stays the exit code
        print(f"\n{text}")
    return EXIT[result]


def cmd_status(args):
    """In a workspace without --repo, a block for each repo with a home; with it, as in that repo."""
    here = _in_workspace(args)
    if here is not None and args.repo is None:
        print(workspace.describe(here, args.spec))
        return 0
    root = _home(args, say=False)
    print(status.describe(root, workflow.load_config(root), ticket.target_in(root, args.spec)))
    return 0


def cmd_view(args):
    """The absolute path on standard output, before anything is opened; everything else on standard error."""
    root = _home(args)
    config = workflow.load_config(root)
    target = ticket.target_in(root, args.spec)
    if not target.endswith(".md") and contract.SPEC_ID.fullmatch(target.upper()):
        newer = status.newer_version(root, config, target.upper())
        if newer:
            raise FactoryError(newer)
    path = os.path.normpath(os.path.join(root, contract.find(root, config["specDir"], target)))
    print(path, flush=True)
    print(viewer.show(path, root), file=sys.stderr)
    return 0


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


def _worktree_option(parser):
    parser.add_argument("--worktree", action=argparse.BooleanOptionalAction, default=None,
                        help="for a ticket without a home: create a worktree at <repo>.worktrees/<id> "
                        "(--worktree), or switch this checkout, which needs a clean tree, to the ticket's "
                        "branch (--no-worktree); default: \"worktrees\" in .factory/config.json, else "
                        "no worktree. A new branch starts at the default branch")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="factory", description="Builds an approved spec. Code "
                                     "decides every step; an LLM only works inside single steps.")
    parser.add_argument("--version", action="version",
                        version=f"factory {identity()}, spec format {contract.SPEC_FORMAT}, "
                                f"close format {contract.CLOSE_FORMAT}")
    subcommands = parser.add_subparsers(dest="command", required=True)
    located = argparse.ArgumentParser(add_help=False)
    located.add_argument("--repo", metavar="NAME", help="in a workspace, a git repo with .factory/repos.json: "
                         "the repo of its list to work in; give it first, before the other options. Without it, "
                         "check, approve, build, view and close take the only repo where the ticket has a home "
                         "with a spec")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--workflow", help="workflow file (default: .factory/build.json, else built in)")
    common.add_argument("--worker", action="append", metavar="ROLE=NAME", help="use this worker for a role")

    check = subcommands.add_parser("check", parents=[located, common], help="validate a spec and show the plan")
    check.add_argument("spec", help="ticket ID or path of the spec")
    check.add_argument("--json", action="store_true", help="print the build input as JSON")
    check.add_argument("--run-checks", action="store_true", help="also run every check, without "
                       "asking, and compare the results with what the criteria say")
    check.add_argument("--details", action="store_true", help="also show the files per chunk, every "
                       "criterion, the names under Impact and the steps of the build")
    check.set_defaults(run=cmd_check)

    begin = subcommands.add_parser("start", parents=[located], help="find the ticket's home, or switch this "
                                "checkout to the ticket's branch (or create a worktree on it); prints the path. In "
                                "a workspace it needs --repo, and a new home is always a worktree. In a worktree, found or created, "
                                "it runs the config's setup command")
    begin.add_argument("id", help="ticket ID")
    _worktree_option(begin)
    begin.set_defaults(run=cmd_start)

    designing = subcommands.add_parser("design", parents=[located], help="start the design session in the "
                                    "ticket's home; in a workspace, a git repo with .factory/repos.json, in the "
                                    "workspace, with access to every repo of its list, or with --repo in the "
                                    "ticket's home in that repo, a worktree when it has none. In a worktree, the "
                                    "config's setup command runs before the session")
    designing.add_argument("id", help="ticket ID")
    designing.add_argument("description", nargs="*", help="what the ticket is about; passed to the session")
    _worktree_option(designing)
    designing.set_defaults(run=cmd_design)

    repos = subcommands.add_parser("repo", help="in a workspace, a git repo with .factory/repos.json: add a repo "
                                "to that list, clone it beside the workspace when its folder is missing, and "
                                "commit the list; never pushes")
    repos.add_argument("action", choices=["add"], help="add: put the repo into the list")
    repos.add_argument("url", help="the repo's git URL, or its absolute path; its last part is the name and "
                       "the folder beside the workspace")
    repos.add_argument("--for", dest="purpose", metavar="TEXT", help="what the repo is for, one line; asked "
                       "when it is missing")
    repos.add_argument("--also", action="append", default=[], metavar="NAME", help="another name that the "
                       "repo is known by; can be repeated")
    repos.set_defaults(run=cmd_repo)

    approve = subcommands.add_parser("approve", parents=[located], help="check a spec against the repo and approve its text")
    approve.add_argument("spec", help="ticket ID or path of the spec")
    approve.add_argument("--yes", action="store_true", help="run the spec's commands and approve "
                         "without asking")
    approve.add_argument("--details", action="store_true", help="show the files per chunk, every "
                         "criterion and the names under Impact right after the summary")
    approve.set_defaults(run=cmd_approve)

    run = subcommands.add_parser("build", parents=[located, common], help="build an approved spec")
    run.add_argument("spec", help="ticket ID or path of the spec; builds in the ticket's home, on its "
                     "branch, and checks the open chunk's uncommitted work first")
    run.set_defaults(run=cmd_build)

    state = subcommands.add_parser("status", parents=[located], help="show where a spec stands and how to go on; "
                                "in a workspace, for each of its repos with a home for the ticket, or with "
                                "--repo for that repo; changes nothing")
    state.add_argument("spec", help="ticket ID or path of the spec")
    state.set_defaults(run=cmd_status)

    view = subcommands.add_parser("view", parents=[located], help="open the spec in your viewer: FACTORY_VIEWER, else the system's "
                               "program for .md files; prints the path and changes nothing")
    view.add_argument("spec", help="ticket ID, which opens its highest version, or path of the spec")
    view.set_defaults(run=cmd_view)

    closing = subcommands.add_parser("close", parents=[located], help="close a built spec: the close session in the ticket's home, "
                                  "then the close record is checked, completed and committed")
    closing.add_argument("spec", help="ticket ID or path of the spec; a path counts only for its ID, "
                         "except with --record-only")
    closing.add_argument("--record-only", action="store_true", help="only check and complete the close "
                         "record, as scripts and the close session do: no terminal, no session, no commit")
    closing.add_argument("--force", action="store_true", help="start the close session also when the "
                         "close record is complete")
    closing.set_defaults(run=cmd_close)

    template = subcommands.add_parser("template", help="print the spec template")
    template.set_defaults(run=cmd_template)

    ev = subcommands.add_parser("eval", parents=[common], help="test single steps on fixture repos")
    ev.add_argument("case", help="all, a step id, or <step>/<case>")
    ev.add_argument("--trials", type=int, default=1, help="runs per LLM case (default 1)")
    ev.add_argument("--baseline", help="an earlier results.json to compare with")
    ev.add_argument("--cases", default=evals.CASES, help="folder with eval cases")
    ev.add_argument("--list", action="store_true", help="only list the matching cases")
    ev.set_defaults(run=cmd_eval)

    for name, sub in subcommands.choices.items():
        sub.set_defaults(parser=sub, repo=None)     # repo: for the commands without --repo
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    try:
        here = repo_root(os.getcwd())
    except FactoryError:
        here = None     # the command itself says what is wrong, if it needs a repo
    try:
        with contextlib.ExitStack() as stack:
            stack.enter_context(commands.started_in(here))
            args.stack = stack      # a command opens the place of its repo in it, once the repo is known
            return args.run(args)
    except FactoryError as exc:
        print(f"factory: {exc}", file=sys.stderr)
        return 2
