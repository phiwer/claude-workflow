---
type: Spec
spec_format: 1
id: WF-28
version: 1
---

# Start the design session in the ticket's home with factory design

## Design gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too)

## Problem
Since WF-23, a ticket is designed in its home, its own worktree. When `/wf-design` is started anywhere
else (usually in the main checkout), it can only run `factory start`, then stop and tell the developer to
`cd` into the home, start Claude Code again and run `/wf-design` again. This came up on the first real use
(WF-26, 2026-12-23). Each design then costs two sessions, a change of folder, and typing the command and
the description twice. Developers need one command that works from anywhere in the repo and opens the
design session in the right place.

## Context
`factory start <ID>` (`ticket.start` in `factory/ticket.py`, called by `cmd_start` in `factory/cli.py`)
returns the ticket's home. If the ticket has no home yet, it first creates one: a worktree at
`<parent of main>/<main>.worktrees/<id>`, on the ticket's branch. The path goes to standard output and
what it did to standard error. It raises `FactoryError` (exit 2) on a refusal, for example when
`.factory/config.json` or `.factory/guardrails.json` has uncommitted changes. Every other command finds
the home with `ticket.home` / `ticket.find` from `git worktree list`. No file records it.

`/wf-design` (`phiwer/skills/wf-design/SKILL.md`, Step 0, "The ticket's home") runs `factory start`
and compares its output with `ROOT` (the session's `git rev-parse --show-toplevel`). If they differ, it
writes the context file `{home}/.claude/workflow/{TICKET}-context.json` (with the tier and any Jira
state) and tells the user to `cd "{home}"`, start Claude Code there and run `/wf-design {TICKET}`. Then
it stops. The new session reads the tier from the context file (Step 1, "Nothing exists on any branch")
and goes on. The description the user gave the first session is not saved, so it is lost.

The config is read by `workflow.load_config(root)`. It loads `factory/defaults/config.json` and lays the
project's `.factory/config.json` over it, after validating that file against
`factory/schemas/config.schema.json` (with `additionalProperties: false` at the top level). For `roles`
and `workers` the project's entries are merged in. Any other key is replaced whole. Workers run
headless through `common.run_process`, which pipes standard input and output and starts the child in a
new process group (`start_new_session`). That is right for a build step and wrong for an interactive
session, which needs the terminal.

`status.describe(root, config, target, here)` in `factory/status.py` returns the text of `factory status`.
It raises `FactoryError` when there is no usable spec, for example when the session ended before a spec
was written.

`claude [prompt]` starts an interactive Claude Code session whose first message is `prompt`. The roadmap
gives the manual version of this ticket as `cd "$(factory start <ID>)" && claude "/phiwer:wf-design <ID>"`.

This is the first piece of WF-22 step 2 (`ROADMAP.md`, "WF-22 The workspace"). That step decides that
`factory design <ID>` starts the configured interactive agent in the ticket's worktree, and later commits
and pushes the draft and runs `factory check` when the session ends. WF-28 does only the start and the
`factory status` afterwards. The config shape it adds is the one WF-22's interactive adapter will grow
from.

Discovery this comes from: none

Earlier specs this builds on, with what each still says that matters here:
- WF-23 (`docs/specs/wf/wf-23-ticket-branch.v2.md`): `factory start`, the home found from git, drafts
  committed by `/wf-design`, and `/wf-design` sending the user to a new session in the home. Changed by
  this: what `/wf-design` tells the user when it is not in the home. Everything else still holds.

## Plan
A new command, `factory design <ID> [<description>...]`. It needs no Claude Code session to start.

```
terminal, anywhere in the repo
  factory design WF-9 make the cache faster
    1. refuse unless standard input and output are a terminal       (exit 2, nothing created)
    2. home = ticket.start(here, WF-9)                              (log on stderr, as factory start)
    3. config = workflow.load_config(home)
    4. argv = config.design.command with {ticket}=WF-9, {description}="make the cache faster"
         default: ["claude", "/phiwer:wf-design WF-9 make the cache faster"]
    5. run argv as a child in home, sharing the terminal; ignore Ctrl-C meanwhile
    6. after it exits: print status.describe(home, config, WF-9, here)
       (or its FactoryError message on stderr)
    6b. if the spec exists and has no approval file: validate it as `factory check` does,
       without running its checks
    7. exit with the child's exit code
```

`here` is the checkout the command was started in (`repo_root(os.getcwd())`). The config is read from
the home, not from `here`, because the home's branch holds the config that the ticket is approved and
built with. `here` may be the main checkout, whose config can differ. `here` is passed on to
`status.describe` as the checkout the command was started in, just as `cmd_status` does.

**The child shares the terminal.** It starts with `subprocess.Popen(argv, cwd=home)`, without pipes and
without a new session or process group. It inherits standard input, output and error, and stays in the
terminal's foreground process group, so it gets the keyboard and Ctrl-C as if it had been started from
the shell. While it runs, the factory sets `SIGINT` to `SIG_IGN`, the way a shell does. Ctrl-C then
reaches the session, which handles it, and does not kill the factory, which still has to wait, print the
status and exit with the session's code. The previous handler is restored once the child has exited.
The factory does not use `common.run_process` for this. The handler is set right before `Popen`, and
the old one is restored in a `finally`, so it is restored also when `Popen` raises `OSError`. It is
restored as soon as the child has exited, before the status is printed.

**After the session, the factory checks the draft deterministically.** First it prints the status. Then,
if `contract.find(home, config["specDir"], ID)` finds a spec and there is no approval file beside it
(`contract.approval_path(doc)`), it validates that spec the way `cmd_check` does without
`--run-checks`: `approval.load`, `progress.read`, then `approval.stop_on(doc, against_repo.compare(...))`.
If that passes, it prints `<doc> is a valid build input; its checks run in factory approve` on standard
output, and otherwise `factory: <message>` on standard error. Nothing is validated when there is no spec
(the status has said so already) or when it is approved (the status tells about that, and the approved
text was checked when it was approved). The spec's checks are not run here: they take minutes, and a
session often ends in the middle of a design. They run in the session's own `factory check --run-checks`,
which is the design's feedback loop, and in `factory approve`, which is the deterministic gate.

**The command comes from the config.** The new top-level key is `design`:
`{"command": [<argv>...]}`. The default in `factory/defaults/config.json` is
`["claude", "/phiwer:wf-design {ticket} {description}"]`, and a project's `design` replaces it whole.
`{ticket}` becomes the ID in upper case and `{description}` the description words joined by single
spaces (`" ".join(words)`). They are replaced as plain text inside each argument with `str.replace`,
the way `workers._command` does it: `{ticket}` first, then `{description}`. So a description that
contains the text `{ticket}` stays as it is, other braces stay as they are, and nothing goes through a
shell. After the replacement, any argument whose template contained `{description}` is stripped of
leading and trailing white space. That way, a run without
a description gives `/phiwer:wf-design WF-9`, with no trailing space. Under WF-22 an `adapter` key can
join `command` later. This ticket adds none.

**Resuming a design** works by running `factory design <ID>` again. It is a new session, and
`/wf-design` picks up from the committed draft and the context file, as it does today. The factory does
not resume the agent's own chat.

**`/wf-design` outside the home.** Step 0's "Different" case stays as it is up to the message: it still
runs `factory start` and writes the context file in the home. It now also saves the user's description
in that file, under the key `description`, as a JSON string. A new description replaces one that is
there already. When there is none, the file's keys stay as they are, as Step 0 already does for an
existing file, so an earlier `description` is kept. The message changes to: end this session, and run
`factory design {TICKET}` in a terminal, in any folder of the repo. No change of folder is needed. The
`Input` section gets one more rule: when the arguments hold no description, use the context file's
`description`, if there is one. If images were attached, the message says to attach them again in the
new session, because they are not saved. The skill's minimum factory version becomes 0.6.0.

Versions: factory 0.6.0 (`factory/__init__.py`), plugin 3.4.0 (`phiwer/.claude-plugin/plugin.json`).
These are the only two places with a version: `.claude-plugin/marketplace.json` has none, and there is no
changelog.

## Assumptions
- A1 [verified: `factory/ticket.py`]: `ticket.start(root, spec_id, log)` returns the home's absolute path,
  creates the worktree only when there is no home, sends its messages to `log`, and raises `FactoryError`
  on a refusal before it creates anything.
- A2 [verified: `factory/workflow.py`]: `load_config` replaces every top-level key other than `roles` and
  `workers` whole, so a project's `design` replaces the default's.
- A3 [verified: `factory/schemas/config.schema.json`]: the config schema has `additionalProperties: false`
  at the top level, so `design` has to be added to it before a project can set it.
- A4 [verified: `factory/status.py`]: `status.describe(root, config, target, here)` returns the status text
  and raises `FactoryError` when there is no usable spec.
- A5 [verified: `factory/common.py`]: `run_process` pipes the child's standard streams and starts it in a
  new session, so it cannot be used for an interactive child.
- A6 [verified: claude --help of Claude Code 2.1.357]: `claude [options] [prompt]` starts an interactive
  session by default, and the positional argument is the first prompt.
- A7 [accepted]: a slash command given as that first prompt, as in `claude "/phiwer:wf-design WF-9 text"`,
  runs the skill with the rest of the line as its arguments. If wrong: AC15 fails, and the default
  command has to change. Report it and do not guess another command.
- A8 [accepted]: on POSIX, a child started without redirection and without a new session or process
  group stays in the terminal's foreground process group, so it reads the keyboard and gets SIGINT from
  Ctrl-C. Python's `signal.signal(signal.SIGINT, signal.SIG_IGN)` in the parent keeps the parent alive,
  on Windows too. If wrong: the session cannot read the terminal, or the factory dies on Ctrl-C (AC15).
  Stop and report.

## Decisions
- D1: run the session as a child process over replacing the factory's process with `exec`, because
  Windows has no real `exec` (`os.execvp` there starts a new process and the old one exits, which breaks
  the terminal hand-over), and because WF-22 needs to run steps after the session.
- D2: `/wf-design` outside the home tells the user to run `factory design <ID>` over switching its own
  session into the home with Claude Code's `EnterWorktree`. At exit, Claude Code may offer to remove a
  worktree it tracks, which would be the home with the draft in it. CLAUDE.md and `.claude/rules` would
  stay the launch checkout's versions. And the switch is Claude-only, while WF-22 is vendor-neutral.
- D3: after the session ends, print `factory status <ID>`, and validate an unapproved spec without
  running its checks. That wins over printing nothing, and over `factory check --run-checks`. The status
  shows the next step, and the validation tells deterministically whether the draft is a valid build
  input. Running the checks would take minutes after every session, including those that end in the
  middle of a design. The checks stay in the session's feedback loop and in `factory approve`, the gate.
- D4: the command is an argv list in `.factory/config.json`, with `{ticket}` and `{description}` replaced
  as text, over a shell string, which would have quoting problems and differ on Windows, and over a
  hard-coded `claude` command, which would leave WF-22's interactive adapter no place to grow.
- D5: a design is taken up again in a new session that reads the draft and the context file, over the
  agent's own resume (`claude --continue`). It is vendor-neutral, and WF-22 decided that design goes on
  from the draft, not from the chat.
- D6: refuse without a terminal over starting the session anyway. Otherwise a Claude Code Bash tool or
  a CI job would hang on an interactive child.
- D7: the exit code is the session's, also when the status afterwards fails, over taking the status's
  exit code. Only the session says whether the design run went well.
- D8: `/wf-design` saves the description in the context file when it sends the user to the home, over
  asking them to type it again in `factory design`. The text is often long, and quoting it for the shell
  is the user's problem only if they have to type it.

## Interfaces
- `factory/design.py` (new): `interactive()` → bool: whether standard input and standard output are
  both a terminal (`isatty()`). Tests patch it.
- `factory/design.py`: `command(config, spec_id, description)` → list of str: `config["design"]["command"]`
  with the placeholders replaced as in the Plan. `description` is a str, possibly empty.
- `factory/design.py`: `run(here, spec_id, description, log)` → int: steps 1 to 7 of the Plan. `here` is
  the checkout the command was started in, `repo_root(os.getcwd())`, and `log` gets the messages of
  `ticket.start` (`cmd_design` passes a function that prints to stderr, as `cmd_start` does). `run`
  itself prints the status text to stdout with `print`, or `factory: <message>` to stderr when
  `status.describe` raises. Then it calls `validate`. It raises `FactoryError` for every refusal before the session, including
  `cannot start <argv[0]>: <error>` when `Popen` raises `OSError`; `cli.main` turns that into
  `factory: <message>` and exit 2, as for every command. Once the session has run, it returns the
  session's code: as it is when it is 0 or more, and `128 + n` for a negative `returncode` (killed by
  signal n).
- `factory/design.py`: `validate(home, config, spec_id)` → None: the check after the session, as in the
  Plan. It prints its result and never raises: a `FactoryError` becomes the `factory: <message>` line,
  and a `FactoryError` from `contract.find` (no spec) means it prints nothing.
- `factory/cli.py`: `cmd_design(args)` returns what `design.run` returns. Also a subparser `design` with
  `id` and `description` (`nargs="*"`), help "start the design session in the ticket's home". It checks
  the ID with `contract.SPEC_ID` and gives the same message as `cmd_start`, and passes
  `" ".join(args.description)`.
- `factory/defaults/config.json`: `"design": {"command": ["claude", "/phiwer:wf-design {ticket} {description}"]}`.
- `factory/schemas/config.schema.json`: a property `design`, an object with `required: ["command"]`,
  `additionalProperties: false`, and `command` an array of at least one string. Its description names the
  placeholders `{ticket}` and `{description}`.
- `factory/tests/fake_session.py` (new): a stand-in for the session. It writes
  `{"argv": sys.argv[1:], "cwd": os.getcwd()}` as JSON to the file named by `FAKE_SESSION_LOG`, first,
  before anything else. Then, with `FAKE_SESSION_SIGINT=1`, it sends SIGINT to its parent
  (`os.kill(os.getppid(), signal.SIGINT)`) and sleeps 0.5 seconds. With `FAKE_SESSION_SIGNAL=<n>` it
  kills itself with `os.kill(os.getpid(), n)`. Otherwise, or after the SIGINT, it exits with
  `FAKE_SESSION_EXIT` (default 0).
- `factory/tests/test_design.py` (new): builds on `TicketCase` from `test_ticket.py`. Its `setUp`
  rewrites `.factory/config.json` with a `design.command` of `[sys.executable, <fake_session.py>, ...]`
  and commits it, because `ticket.start` refuses an uncommitted config. It runs the command through
  `cli.main(["design", ...])`, with stdout and stderr captured the way `TicketCase.start` does it, and
  with `factory.design.interactive` patched to return True, except in the refusal test of AC9. Test
  method names start with the prefix of the check that runs them: `test_launch_`, `test_exit_`,
  `test_refuse_`, `test_config_`, `test_sigint_`, `test_validate_`. The `test_validate_` tests put the
  spec in place before they run `factory design`: the `SPEC` text of `test_factory.py`, a copy with a
  problem in it, or `SPEC` with its approval. Every `test_sigint_` test and the SIGTERM test of AC7
  are skipped on Windows (`os.name != "posix"`).

Do not reuse `common.run_process` or `workers.call` for the session.

## Edge cases
- default: refuse with exit 2 and a `factory: ` message before anything is created, and run no session.
- standard input or output is not a terminal: exit 2 with a message that `factory design` needs a
  terminal and names `factory start <ID>` for scripts. No worktree, no branch, no session.
- an ID that does not match `contract.SPEC_ID`: exit 2, the same message as `factory start`.
- `ticket.start` refuses (uncommitted `.factory/config.json`, a folder in the way, two homes): exit 2 with
  its message. No session.
- the home's `.factory/config.json` is invalid, or its `design` is: exit 2 from `load_config`. No session.
- the command's program cannot be started (`OSError`, for example `claude` not on the `PATH`): exit 2,
  `cannot start <argv[0]>: <error>`. The home stays, since it was created on purpose.
- no description: arguments that contained `{description}` are stripped of surrounding white space.
- a description with quotes, `$`, `;` or several spaces between words, as the shell passed it: the words
  joined by single spaces, as one argument, with nothing interpreted.
- the session exits non-zero, or is killed by a signal: the status is still printed, and the exit code
  is the session's (`128 + n` for signal n).
- Ctrl-C while the session runs: the factory stays alive. It waits for the session, prints the status
  and exits with the session's code.
- `status.describe` raises `FactoryError` after the session (no spec yet, unreadable report): print
  `factory: <message>` on stderr. The exit code is still the session's.
- the ticket is already started: `ticket.start` logs "already started" and the session runs in that home.
- after the session, the spec does not parse or does not fit the repo: `factory: <message>` on stderr,
  after the status. The exit code is still the session's.
- after the session, the spec is approved, or there is no spec: no validation output.

## Impact
None: nothing is removed, renamed or redefined. `/wf-design`'s message outside the home changes in
meaning, but it is not a name that others search for.

## Out of scope
- Committing or pushing the draft, or running `factory check`, after the session (WF-22 step 2).
- A vendor-neutral design prompt, other interactive adapters, and an `adapter` key under `design`
  (WF-22).
- `factory review` and the fresh-context reviews as factory steps (WF-22).
- Limiting the session's writes to the ticket folder, or passing permission flags (such as `--add-dir`
  for the main checkout) to Claude Code.
- Passing images through `factory design`.
- The same for `/wf-close`: it still sends the user to a new session in the home.
- Marking WF-28 done in `ROADMAP.md`. That happens after the close.

## Stop if
- The real `claude` started this way cannot read the keyboard, or Ctrl-C ends the factory (A8).
- A test outside the chunk's files fails.

## Checks
- design-launch: `python3 -m unittest discover -s factory/tests -p test_design.py -k test_launch_`, timeout 120
- design-exit: `python3 -m unittest discover -s factory/tests -p test_design.py -k test_exit_`, timeout 120
- design-refuse: `python3 -m unittest discover -s factory/tests -p test_design.py -k test_refuse_`, timeout 120
- design-config: `python3 -m unittest discover -s factory/tests -p test_design.py -k test_config_`, timeout 120
- design-sigint: `python3 -m unittest discover -s factory/tests -p test_design.py -k test_sigint_`, timeout 120
- design-validate: `python3 -m unittest discover -s factory/tests -p test_design.py -k test_validate_`, timeout 120
- factory-version: `python3 -c "import sys, factory; sys.exit(factory.__version__ != '0.6.0')"`, timeout 60
- plugin-version: `python3 -c "import json, sys; sys.exit(json.load(open('phiwer/.claude-plugin/plugin.json'))['version'] != '3.4.0')"`, timeout 60

## Acceptance criteria
- AC1 [new: design-launch]: When `factory design DEMO-1 fix the thing` runs in the main checkout of a
  repo where DEMO-1 has no branch, the factory shall create the home as `factory start DEMO-1` does (the
  worktree `<tmp>/repo.worktrees/demo-1` on a new branch `demo-1`), and run the configured command once,
  with its working folder being the home.
- AC2 [new: design-launch]: With the command `[python, fake_session.py, "{ticket}", "/x {ticket} {description}"]`,
  `factory design demo-1 fix  "the $thing"` shall pass the arguments `DEMO-1` and
  `/x DEMO-1 fix the $thing`. Without a description it shall pass `/x DEMO-1`, with no trailing space.
- AC3 [new: design-launch]: When the ticket is already started, `factory design DEMO-1` run from the main
  checkout and from inside the home shall run the command in that same home and create no worktree or
  branch.
- AC4 [new: design-config]: With `config` from `workflow.load_config` of a repo whose `.factory/config.json`
  has no `design` key, `design.command(config, "DEMO-1", "fix it")`
  shall return `["claude", "/phiwer:wf-design DEMO-1 fix it"]`. With an empty description it shall return
  `["claude", "/phiwer:wf-design DEMO-1"]`.
- AC5 [new: design-config]: A project config with `"design": {"command": []}`, with `"design": {"command": "claude"}`,
  or with another key under `design` shall make `load_config` raise `FactoryError`. A valid project
  `design` shall replace the default's whole.
- AC6 [new: design-exit]: When the session exits with 0 or 3, `factory design` shall exit with 0 or 3, and
  after the session it shall print the text of `status.describe` for DEMO-1 on standard output.
- AC7 [new: design-exit]: When the session is killed by SIGTERM (15), `factory design` shall exit with 143
  (POSIX only).
- AC8 [new: design-exit]: When DEMO-1 has no spec, the session's exit code shall still be returned, and
  stderr shall contain `factory: ` with the message of `status.describe`.
- AC9 [new: design-refuse]: When `design.interactive()` is false, `factory design DEMO-1` shall exit 2
  with a message that names `factory start DEMO-1`, create no worktree and no branch, and not run the
  command (no `FAKE_SESSION_LOG` file).
- AC10 [new: design-refuse]: `factory design DEMO` (not an ID) and `factory design DEMO-1` with an
  uncommitted change to `.factory/config.json` shall exit 2, and the command shall not run.
- AC11 [new: design-refuse]: When the command's program does not exist, `factory design DEMO-1` shall
  exit 2 with `cannot start` and the program's name on stderr.
- AC12 [new: design-sigint]: When the session sends SIGINT to the factory and then exits with 0,
  `factory design` shall exit 0 and print the status, and afterwards `signal.getsignal(signal.SIGINT)`
  shall return the handler it returned before (POSIX only).
- AC20 [new: design-validate]: When the session ends and DEMO-1 has a valid spec without an approval file,
  `factory design` shall print, after the status, `<doc> is a valid build input; its checks run in
  factory approve`, and shall not run the spec's checks: a check command that would create a file creates
  none.
- AC21 [new: design-validate]: When the spec has a problem (for example a chunk without `covers:`),
  stderr shall contain `factory: ` and the problem, and the exit code shall still be the session's (0).
- AC22 [new: design-validate]: When the spec is approved, or there is no spec, `factory design` shall print
  no `is a valid build input` line and no validation problem.
- AC13 [new: factory-version]: `factory.__version__` shall be `0.6.0`.
- AC14 [new: plugin-version]: the plugin's version in `phiwer/.claude-plugin/plugin.json` shall be
  `3.4.0`.
- AC15 [manual]: In a terminal, in the main checkout of a repo with the plugin installed,
  `factory design WF-99 try it` opens an interactive Claude Code session in
  `<repo>.worktrees/wf-99` that runs `/phiwer:wf-design WF-99 try it` at once. Ctrl-C and `/exit` in the
  session behave as in a session started by hand. After `/exit`, the `factory status WF-99` text (or its
  message that no spec exists) is printed, and `echo $?` shows the session's exit code. Clean up
  afterwards: remove the worktree and the branch `wf-99`.
- AC16 [manual]: A person reads `phiwer/skills/wf-design/SKILL.md`. Outside the home, Step 0 still runs
  `factory start` and writes the context file in the home, now with `description`. It tells the user to
  end the session and run `factory design {TICKET}` in a terminal (no `cd`), and to attach any images
  again. `Input` uses the context file's `description` when the arguments have none. The minimum factory
  version is 0.6.0. The advice to go on in a fresh session names `factory design {TICKET}`.
- AC17 [manual]: A person reads `README.md` and `factory/README.md`. The flow and the command lists show
  `factory design <ID> [description]` as the way to start a design, the exit-code text covers
  `design`, `design.py` is in the Code section, the `design` config key and its placeholders are
  described, and "The skills of 3.4.0 need factory 0.6.0 or later" is stated.
- AC18 [unchanged: factory-tests]: every existing factory test shall still pass.
- AC19 [unchanged: script-tests]: every script test shall still pass.

## Chunks

### Chunk 1: Add factory design, which starts the session in the home
- covers: AC1, AC2, AC3, AC4, AC5, AC6, AC7, AC8, AC9, AC10, AC11, AC12, AC13, AC15, AC20, AC21, AC22
- create `factory/design.py`: `interactive`, `command`, `run`, `validate`, as in Interfaces
- change `factory/cli.py`: `cmd_design` and the `design` subparser
- change `factory/defaults/config.json`: the `design` key with the default command
- change `factory/schemas/config.schema.json`: the `design` property
- create `factory/tests/fake_session.py`: the stand-in session
- create `factory/tests/test_design.py`: the tests, named by check prefix
- change `factory/__init__.py`: version 0.6.0
- change `factory/README.md`: `factory design` in the command block at the top; a sentence on its exit
  codes in the paragraph after the exit-code table (where `start` and `close` are); the `design` config
  key with its placeholders and an example under "### 3. Workers"; and `design.py` in "## Code". The
  "Build this repo with the factory" example stays as it is.

### Chunk 2: Send /wf-design users to factory design, and release 3.4.0
- covers: AC14, AC16, AC17
- change `phiwer/skills/wf-design/SKILL.md`: in Step 0, "The ticket's home", item 2, case "Different":
  `description` in the context file, and the new message. Under `## Input`: the rule about the context
  file's `description`. In Step 0's factory check, item 1: "Version below 0.6.0". In "Drafts are
  commits" (Step 4) and in Step 8 item 1, where a fresh session is suggested: that it is started with
  `factory design {TICKET}`.
- change `phiwer/.claude-plugin/plugin.json`: version 3.4.0
- change `README.md`: under "## The flow", the table gets a `factory design` row and the code blocks
  show `factory design TRA-1 [description]` in place of `cd "$(factory start TRA-1)"`, `claude` and
  `/phiwer:wf-design TRA-1`. The sentence "`/wf-design` runs `factory start` itself when you start it in
  your own checkout, and then sends you to the worktree" now says that it sends you to
  `factory design TRA-1`. Under "### Factory": a `factory design` line. Under "## Session cost & hygiene":
  the design goes on in a fresh session with `factory design TRA-1`. The line "The skills of 3.3.0 need
  factory 0.5.0 or later" becomes "The skills of 3.4.0 need factory 0.6.0 or later". "### Worktrees" and
  "### Upgrading to 3.3.0" stay as they are.

## Alternatives
### Replace the factory's process with exec
On POSIX, `os.execvp` would make the session the process the shell waits on. Then there is no Ctrl-C
handling to get right, and no Python process stays in memory. It lost because Windows has no real
`exec`, which means two code paths, and because nothing could run after the session: not the status of
this ticket, and not WF-22's commit, push and check.

### Switch the running Claude Code session into the home (EnterWorktree)
`EnterWorktree` with `path` can enter an existing worktree that `git worktree list` shows, so
`/wf-design` could go on in the same session with no second one. It lost for three reasons. On exit,
Claude Code may prompt to remove a worktree it tracks, which would be the home with an uncommitted draft.
The session keeps the launch checkout's CLAUDE.md and `.claude/rules`, which may differ from the
ticket's branch. And the switch is Claude-only, while WF-22 makes design vendor-neutral.

### Print nothing after the session, or run factory check --run-checks
Printing nothing is simplest, and `/wf-design` prints its own hand-over. But then nothing deterministic
says, after the session, what state the draft is in. Running the spec's checks after every session takes
minutes, and most of what it would report on a draft in progress is work the design has not reached
yet. The spec's validation without its checks is fast and catches format and repo problems, so it runs.

### Only check outside the session
The validation could leave the session and run only in `factory design` afterwards and in
`factory approve`. It lost because gate 5 needs the problems while the session can still fix the spec.
A "new" check that already passes, or a file that is missing from a chunk, is design work. The
in-session run is the feedback loop, and `factory approve` stays the deterministic gate.

### A shell string as the command
`"claude '/phiwer:wf-design {ticket} {description}'"` run through a shell is shorter to write. It lost
because the description would need quoting for the shell, and because the shell differs on Windows.

### Resume the agent's own chat
`claude --continue` would bring the earlier conversation back. It lost because it is Claude-only, because
it brings back the large context that a fresh session avoids, and because the spec and the context file
are meant to be enough to resume (WF-22: "Run again, it goes on from the draft, not from the chat").

## Decisions log
- 2026-12-23, user: tier medium.
- 2026-12-23, user: the session is a child process, not `exec` (D1).
- 2026-12-23, user: `/wf-design` outside the home prints `factory design <ID>` and does not switch with
  `EnterWorktree` (D2).
- 2026-12-23, user: after the session, print `factory status <ID>` (D3).
- 2026-12-23, Claude: the command is an argv list under `design.command` with textual placeholders (D4).
  Resuming is a new session from the files (D5). No terminal means a refusal (D6). The exit code is the
  session's (D7). `/wf-design` saves the description in the context file (D8).
- 2026-12-23, user: D8 confirmed: keep saving the description in the context file.
- 2026-12-23, goldfish round 1: GAPS, no contradictions. Added: the config comes from the home and why,
  `run` prints the status, `OSError` becomes a `FactoryError`, the join and the order of the
  placeholders, when the SIGINT handler is set and restored, the fake session's timing, the test
  harness (config committed in `setUp`, `interactive` patched, `cli.main`), the `description` key left
  out when empty, the two version files, and the sections of the README and SKILL edits.
- 2026-12-23, user: after the session, also validate an unapproved spec without running its checks
  (D3 changed). `factory check --run-checks` stays in the session as the feedback loop.
- 2026-12-23, goldfish round 2: READY. Added: a new description replaces the saved one, and none keeps
  it; the SIGINT handler is restored before the status is printed.
- 2026-12-23, user: design agreed in the session (critic skipped, optional for medium); every gate
  met. `factory approve` follows.

## Open questions
None
