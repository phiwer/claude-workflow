---
type: Spec
title: The factory as a standalone install
ticket: WF-15
status: built         # draft | approved | built | superseded. Only the user sets approved.
superseded-by:       # set by /wf-close of the ticket that replaces this one
tier: medium         # medium | large. Confirmed by the user 2026-12-20.
implementer: sonnet  # opus | sonnet. sonnet for routine, tightly specified tickets; see /wf-build.
implementer_effort: medium  # low | medium | high | xhigh. Raise only for high-stakes tickets.
updated: 2026-12-20
---

# The factory as a standalone install

## Gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too). Cap of two rounds reached; the user accepted what is left,
  see Open questions

## Problem
The factory can only be started through the folder of the Claude Code plugin. That path contains the
plugin's version, so it changes with every update, and it does not exist for someone without Claude
Code. To build this repo with the factory, its maintainer first has to copy it by hand, because a build
must not run the files that it is changing. And nobody has ever tested the claim that it works on
Windows and macOS.

## Context

Discovery this comes from: none. The goal is in `ROADMAP.md`, WF-15.

### Words used here
- **Checkout:** a clone of this repo. **Install:** the copy that uv makes in an environment of its own.
- **The two scripts:** `run-guardrails.py` and `record-token-usage.py` in `phiwer/scripts/`.
- **Project checks:** the commands in `.claude/guardrails.json` of the repo that is built.

### How it works today
- The factory is the Python package `phiwer/factory/` (standard library only), started as
  `python3 <plugin>/factory <command>` through `phiwer/factory/__main__.py`. `cli.py`, `main()`, has the
  commands `check`, `approve`, `build` and `eval`. The plugin's marketplace entry copies all of `phiwer/`
  to every user of the plugin, the factory included.
- `phiwer/factory/common.py` defines `HERE` (the package's folder), `SCRIPTS` (`../scripts` beside it) and
  `GUARDRAILS_SCRIPT`. It imports `run-guardrails.py` as the module `guardrails` and also starts it as a
  program (`run_guardrails`). `report.py` imports `record-token-usage.py` with `load_script`, to write the
  token ledger. All other data files (prompts, schemas, defaults, eval cases) are found through `HERE`.
- `/wf-build` in the plugin runs `run-guardrails.py` too, with `--doc` instead of `--scope`, and three
  skills run `record-token-usage.py`. So both scripts have to stay in the plugin for now.
- `run-guardrails.py`, `select_shell()`, picks the shell for the project checks:
  `CLAUDE_CODE_GIT_BASH_PATH`, else `bash` on the `PATH`, else `"platform"` (`cmd` on Windows, `sh`
  elsewhere). `steps.py`, `_shell`, and `evals.py`, `_grade`, each have a variant of the same choice.
- `common.py`, `run_process()`, starts workers and steps. On a timeout it ends the process group on Linux
  and macOS, but on Windows only the program itself.
- `engine.py`, `Run.save()`, writes `run.json`. `report.py`, `_render()`, writes the build report.
  `evals.py`, `run_all()`, writes `results.json`. None of them says which factory made it.
- This repo has no CI. Its project checks are the two test suites, `phiwer/scripts/tests` and
  `phiwer/factory/tests`.

Earlier specs this builds on:
- `WF-14` (`docs/specs/wf/wf-14-immutable-spec.md`): the spec format, the approval and the build.
  Still holds. Changed: the factory is no longer started from the plugin's folder, and "build with a copy
  of today's factory" is no longer needed, because the install is that copy.
- `WF-4` (`docs/specs/wf/wf-4-headless-build-runner.md`): the factory. Still holds, except for its place.
- `WF-3` (`docs/specs/wf/wf-3-build-guardrails.md`): `run-guardrails.py`. Changed: on Windows the shell
  is the bash of Git for Windows and no longer whatever `bash` is on the `PATH`, which WF-3 had accepted as
  a risk. Its output is always UTF-8. Nothing changes on Linux and macOS.

## Assumptions
- `uv tool install git+<repo>` puts a `factory` command on the `PATH`, `uv tool upgrade` picks up a new commit
  although the version is the same, and the install records its commit in `direct_url.json`: verified in a
  scratch clone on Linux with uv 0.13.7, 2026-12-20. pipx installs the same package and records the
  commit too.
- After the move, with the changed lines in `common.py`, all 133 factory tests pass on Python 3.10, 3.12 and
  3.14, and the 66 script tests on 3.14: verified in the same clone.
- The install contains every file of `factory/` except the tests, hidden files under `evals/` included:
  verified in the same clone.
- The install, `factory eval guardrails` and both test suites work on Linux (Python 3.10), macOS and Windows
  (3.14) with the fixes under "Windows and macOS": verified in GitHub Actions on a throwaway branch,
  2026-12-20 (runs 50664252138 and 50665280596). Without the fixes the install and the eval worked too, but 17 factory tests and 2 script tests
  failed on Windows, and 1 script test on macOS.
- On Windows without Git's bash on the `PATH`, the `bash` that is found is WSL's
  (`C:\Windows\System32\bash.exe`), and `python3` is not found: verified in the same run.
- Claude Code as a native install is a `claude.exe` that the factory can start on Windows, and the npm version
  (`claude.cmd`) is not: accepted risk, not tried. If it is wrong, the first LLM step stops with "cannot
  start claude" and nothing is lost.
- A person whose Windows setup relies on another bash than Git's can set `CLAUDE_CODE_GIT_BASH_PATH`:
  accepted.
- The company Factory has a coding tool, `droid`, that keeps its project settings in `.factory/` too, for
  example `.factory/settings.json` (its docs, 2026-12-20). Its command and the files it documents there
  differ from ours (`config.json`, `build.json`, `runs/`), so both can be used in one repo: accepted risk.
- Whoever installs the factory trusts `main` of this repo, as with the plugin: accepted.

## Plan

### Overview
```
GitHub repo, main ── uv tool install git+https://github.com/phiwer/claude-workflow ──> own environment
                                                                                        │
                  ── uv tool upgrade phiwer-factory ──> newest commit on main            └─> `factory` on PATH
```
The code moves from `phiwer/factory/` to `factory/`, so the plugin no longer contains it. A `pyproject.toml`
in the root makes it installable. Nothing is published: an install comes straight from `main`, like the
plugin itself.

| To do | Command |
|---|---|
| Install | `uv tool install git+https://github.com/phiwer/claude-workflow` |
| Put uv's tools on the `PATH`, once, if uv warns about it | `uv tool update-shell` |
| Update | `uv tool upgrade phiwer-factory` |
| Remove | `uv tool uninstall phiwer-factory` |

The package is called `phiwer-factory` and the command `factory`. A short package name would be a risk: a
`uv tool install factory` without the address installs whatever a stranger published under that name.

### The package
`pyproject.toml`, complete. The prototype was installed with exactly this file:
```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "phiwer-factory"
description = "Builds an approved spec: code decides every step, an LLM works inside single steps"
readme = "factory/README.md"
license = "MIT"
requires-python = ">=3.10"
dependencies = []
dynamic = ["version"]

[project.scripts]
factory = "factory.cli:main"

[tool.hatch.version]
path = "factory/__init__.py"

[tool.hatch.build.targets.wheel]
packages = ["factory"]
exclude = ["factory/tests"]

# One source for the two scripts: the plugin's skills still run them from phiwer/scripts.
[tool.hatch.build.targets.wheel.force-include]
"phiwer/scripts/run-guardrails.py" = "factory/scripts/run-guardrails.py"
"phiwer/scripts/record-token-usage.py" = "factory/scripts/record-token-usage.py"
```
hatchling is needed to build the package, not to run it; uv fetches it by itself. An install has the two
scripts in `factory/scripts/`. A checkout does not have that folder, so there `SCRIPTS` points to
`phiwer/scripts/` (see "Before the build").

### Which factory is this
The version, `__version__ = "0.1.0"` in `factory/__init__.py`, is for people. It changes when someone
bumps it, and an update does not need that. What identifies an install is its commit, which uv and pipx
record in the package's metadata. `common.py` gets:

```python
def identity():
    """What is running: "0.1.0 (a1b2c3d4e5)"."""
```
- In a checkout: `0.1.0 (checkout)`. It is one when `os.path.isdir(os.path.join(HERE, "scripts"))` is
  false, the same test that sets `SCRIPTS`. The metadata is not read there,
  because another, installed factory could be found.
- In an install: `importlib.metadata.distribution("phiwer-factory").read_text("direct_url.json")`, then
  `vcs_info.commit_id`, the first 10 characters.
- Installed another way (from a folder or a wheel file), or metadata that is missing or unreadable:
  `0.1.0`. It never fails.

`__version__` is imported with `from . import __version__`.

It is used in three ways:
- `factory --version` (argparse's `action="version"`, so exit 0) prints
  `factory 0.1.0 (a1b2c3d4e5), spec format 1`. The 1 comes from a new constant `SPEC_FORMAT = "1"` in
  `contract.py`, which also replaces the literal in the check of that key and in the text `OLD_FORMAT`.
- The build report's frontmatter gets `factory: "0.1.0 (a1b2c3d4e5)"`, after `run:`.
- `run.json` and an eval's `results.json` get the top-level key `factory`, after `version`.

### `factory template`
Prints `spec-template.md`, found through `HERE`, unchanged and without an extra line end. It works outside a
repo. Its test compares with the file, not with fixed text, because chunk 3 edits the notice in it. With an install there is no folder where
people would find that file. It also settles how the skills and the factory stay in step: in WF-16
`/wf-design` takes the format from this command, so it always writes what the installed factory reads.

### The factory does not build the repo it runs from
`cmd_build` first finds the repo's root with `repo_root(os.getcwd())`, as `_setup` does, and then, before it
reads any config or spec, calls `refuse_own_repo(root)` in `common.py`. That raises a `FactoryError` (exit 2)
when git tracks the running code in that repo: `git ls-files -- <real path of HERE>`, run in the root with
`check=False`, prints something. (Outside
the repo, git fails and prints nothing. An environment inside the repo is ignored by git, so it is
allowed.) The message:
```
factory: this factory runs from <HERE>, inside the repo it would build, so the build could change the
code that is running. Install it and use that one:
  uv tool install git+https://github.com/phiwer/claude-workflow
```
`check`, `approve` and `eval` still work from a checkout. `python3 factory <command>` in the root of a
checkout stays possible for development.

### Windows and macOS
Found with a prototype in GitHub Actions and by reading the code. In the product:

1. **Output.** On Windows, text to a pipe uses an old code page. `…` in the guardrail summary arrived as a
   broken byte, and a character the code page lacks would end the program. `main()` in `cli.py` and in
   `run-guardrails.py` call `sys.stdout.reconfigure(encoding="utf-8")` first (in `cli.py` together with the
   `line_buffering=True` that is there).
2. **Ending a step.** The inner `kill()` of `run_process` becomes `guardrails._kill_group(proc)`, which
   already does the right thing on each system (`taskkill /T` on Windows). `stop()` stays as it is.
3. **The shell.** On Windows, `select_shell()` takes `CLAUDE_CODE_GIT_BASH_PATH`, else the bash of Git
   for Windows, else `"platform"`, and never asks the `PATH`: a plain `bash` there may be WSL's, which is
   another system without this one's tools. Git for Windows does not put its bash on the `PATH`.
   ```python
   def _git_bash():
       try:
           folder = os.path.normpath(git_text(["--exec-path"], None))
       except GuardrailError:
           return None
       # walk up from folder to the drive's root; return the first <parent>\bin\bash.exe that is a file,
       # else None. Typically C:\Program Files\Git\bin\bash.exe.
   ```
4. **One way to run a command.** `common.py` gets `shell_argv(command)`: `[shell, "-c", command]` with the
   shell of `select_shell()`, or `["cmd", "/c", command]` / `["sh", "-c", command]` when it says
   `"platform"`. `_shell` in `steps.py` and `_grade` in `evals.py` use it instead of their own variants.
   Today `_grade` starts `bash` even when there is none.
5. **`python3` in the eval cases.** Windows usually has no such command, and neither does a machine where uv
   brought the Python. `evals.py` gets a context manager `_python3_on_path()`, around each call of
   `run_trial` in `run_all`. It makes a temporary folder, puts it first on `os.environ["PATH"]` and removes
   it afterwards. The folder holds `python3`, a `sh` script that runs `exec "<sys.executable>" "$@"` (with
   forward slashes in the path, LF line ends, mode 755), and on Windows also `python3.cmd` with
   `@"<sys.executable>" %*`.

In the repo: `.gitattributes` with the one line `factory/** text=auto eol=lf`, because git on Windows
would turn the line ends of the fixtures into CRLF. It covers `factory/` only: a rule for everything would
rewrite old token ledgers.

In the tests, which assumed Linux:

| Test file | Change |
|---|---|
| `test_approval.py`, `test_build.py`, `test_factory.py` | The stdout stand-in becomes `io.TextIOWrapper(io.BytesIO(), write_through=True, newline="\n")`, without `encoding`, so that the tests cover `main()` setting it. The `write` helpers open with `newline="\n"` |
| `test_approval.py` | The log path in `count_runs` uses `/`, since bash reads it. `new file*.py` becomes `new [file].py`: Windows allows no `*` in a name, and git treats `[` as a glob character too |
| `test_build.py` | New, on every system: after a timeout of `run_process`, a grandchild process is gone |
| `test_run_guardrails.py` | `write` opens with `newline="\n"`. In `test_19_checks_changing_the_tree`, `sed -i` (which macOS reads differently) becomes `tail -n +2 store/s.txt > ignored/s && cp ignored/s store/s.txt`. `test_14_shell_selection` expects on Windows a path that ends in `\bin\bash.exe` and is not in `system32` |

All of this is tested on the three systems, and the code is ready:
`docs/specs/wf/wf-15-assets/windows-macos.patch`, with the full bodies of `_git_bash`, `shell_argv` and
`_python3_on_path`. Chunk 1 applies it with `git apply`. It fits the commit that the commands under "Before the
build" make; that was rehearsed in a fresh clone. Where this text and the patch differ, the patch counts.

### CI
`.github/workflows/test.yml`, on every push to any branch and by hand (`workflow_dispatch`), with
`permissions: contents: read` and `fail-fast: false`. Three jobs: `ubuntu-latest` with Python 3.10 (the
oldest supported), `macos-latest` and `windows-latest` with 3.14. All steps use `shell: bash` unless noted.
Actions: `actions/checkout@v7` and `actions/setup-python@v7`; uv comes from `python -m pip install uv`, so
that no third party's action is needed.

1. `python -m unittest discover -s factory/tests`
2. `python -m unittest discover -s phiwer/scripts/tests`, also when step 1 failed
3. `uv tool install "git+https://github.com/${{ github.repository }}@${{ github.sha }}"`, then
   `uv tool dir --bin` is appended to `$GITHUB_PATH`
4. `factory --version` contains the first 10 characters of `$GITHUB_SHA`; `factory template` contains
   `spec_format: 1`; `factory eval guardrails` passes
5. Windows only, `shell: pwsh`: `factory eval guardrails` with
   `$bin = uv tool dir --bin` and then `$env:PATH = "$bin;C:\Program Files\Git\cmd;C:\Windows\System32;C:\Windows"`, which is
   what an ordinary machine has: no Git bash and no `python3`

A step passes when its commands exit with 0. No step calls an LLM, so CI needs no secret.

### What this ticket does not do
- The project checks stay in `.claude/guardrails.json`. WF-16 decides whether they move.
- No skill changes: `/wf-design`, `/wf-build` and `/wf-close` do not use the factory yet (WF-16).
- A project's own `.factory/build.json` still needs its own copies of the prompts and schemas that it names,
  as today.
- No release process, no tags, no PyPI, no `factory update` command. `main` is what people get.
- No real build with an LLM on Windows or macOS. The README says so.

## Alternatives

### A PyPI package
Shorter install command and real releases. Lost (user, 2026-12-20): every change would need a publishing
step. The same package can be published later.

### Our own install script
No uv needed. Lost (user, 2026-12-20): a shell and a PowerShell script, `PATH` handling and updates would
be ours to maintain.

### Leave the code in `phiwer/factory/` and only package it
No move, so a smaller change. Lost: every user of the plugin would keep getting a second copy of the
factory that nobody updates or should run.

### Move or copy the two scripts into `factory/`
The factory would own everything it runs. Lost for now: `/wf-build` needs `run-guardrails.py` in the
plugin until WF-16, and two copies of 860 lines would drift. Packing them when the install is built keeps
one source.

### A range of versions that the skills accept
The skills would compare `factory --version` with the spec format that they write. Lost: both sides
would hold a copy of the format and a rule about which fit. With `factory template` there is one.

### A version that has to be bumped with every change
Lost: forgotten once, two different factories have the same number. The commit cannot be forgotten.

### Decide about `.claude/guardrails.json` now
Lost (user, 2026-12-20): the same file is read by three skills that change in WF-16 anyway.

### Linux only for now
Lost (user, 2026-12-20): the roadmap promises three systems.

## Implementation

### Before the build (the maintainer, not a chunk)
The project checks name the folder of the factory's tests, and no chunk may change
`.claude/guardrails.json`. So the move is a commit of its own before the build, after the commit of this spec, made
from the repo's root once the spec is approved. It was tried in
a scratch clone: afterwards both test suites pass.
```bash
git switch -c wf-15
git add docs/specs/wf/wf-15-standalone-install.md docs/specs/wf/wf-15-assets docs/specs/token-ledger/WF-15.csv ROADMAP.md
git commit -m "WF-15 Approve design: the factory as a standalone install"
git mv phiwer/factory factory && rm -rf phiwer/factory
sed -i 's#phiwer/factory/tests#factory/tests#' .claude/guardrails.json
python3 - <<'E'
path = "factory/common.py"
text = open(path, encoding="utf-8").read()
old = 'SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")\n'
new = '''# An install has the two scripts beside the code; a checkout has them in the plugin, until WF-16.
SCRIPTS = os.path.join(HERE, "scripts")
if not os.path.isdir(SCRIPTS):
    SCRIPTS = os.path.join(os.path.dirname(HERE), "phiwer", "scripts")
'''
assert text.count(old) == 1
open(path, "w", encoding="utf-8").write(text.replace(old, new))
E
python3 -m unittest discover -s factory/tests && python3 -m unittest discover -s phiwer/scripts/tests
git add -A factory phiwer .claude/guardrails.json && git commit -m "WF-15 Move the factory out of the plugin"
```
All chunks below start from that commit, so their paths are the new ones. A builder that finds no
`factory/common.py` stops: the commit is missing. The same goes for a patch that `git apply` refuses: report it, do
not rebuild it by hand.

| Chunk | File | Change | Why |
|-------|------|--------|-----|
| 1 | `phiwer/scripts/run-guardrails.py` | From the patch: UTF-8 output and `_git_bash()` | Windows |
| 1 | `factory/common.py`, `factory/steps.py`, `factory/evals.py`, `factory/cli.py` | From the patch: `_kill_group` in `run_process`, `shell_argv`, `_python3_on_path`, UTF-8 output | Windows |
| 1 | `.gitattributes` | From the patch: one line. The committed files already have LF, so nothing else changes | Fixtures keep LF |
| 1 | `factory/tests/test_factory.py`, `factory/tests/test_approval.py`, `factory/tests/test_build.py`, `phiwer/scripts/tests/test_run_guardrails.py` | From the patch, as in the table under "Windows and macOS". Not in the patch, so to be written: the tests for UTF-8 output and `_python3_on_path`, see Verification | |
| 1 | `phiwer/references/guardrails.md` | Not in the patch. The list item that starts with "**Shell.**" gets what is picked on Windows: `CLAUDE_CODE_GIT_BASH_PATH`, else the bash of Git for Windows, else `cmd` | |
| 2 | `pyproject.toml` | New, as under "The package" | Installable |
| 2 | `factory/__init__.py` | Add `__version__ = "0.1.0"` | |
| 2 | `factory/common.py` | Add `identity()` and `refuse_own_repo(root)` | |
| 2 | `factory/contract.py` | Add `SPEC_FORMAT` and use it | |
| 2 | `factory/cli.py` | `--version`, the command `template`, and the refusal in `cmd_build` | |
| 2 | `factory/engine.py`, `factory/report.py`, `factory/evals.py` | Record `identity()` in `run.json`, the build report and `results.json` | Traceable results |
| 2 | `factory/__main__.py` | The docstring names the new path | |
| 2 | `factory/tests/test_factory.py`, `factory/tests/test_approval.py`, `factory/tests/test_build.py`, `factory/tests/test_contract.py` | The command in each docstring; rename `PLUGIN` to `ROOT`, since it is now the repo's root; tests for the new parts | |
| 2 | `.github/workflows/test.yml` | New, as under "CI" | |
| 3 | `factory/README.md` | See "The READMEs" below | |
| 3 | `README.md` | See "The READMEs" below | |
| 3 | `factory/spec-template.md` | The notice at the top: the templates are in `phiwer/skills/wf-design/references/templates/` of this repo | It is printed without its folder |
| 3 | `phiwer/references/guardrails.md` | `phiwer/factory/` (twice) becomes "the factory, a separate install", without a path, because the plugin no longer has it | |
| 3 | `phiwer/.claude-plugin/plugin.json` | Version 2.15.0 (today 2.14.0). No other file holds the plugin's version | The plugin loses a folder |

**The READMEs.** `factory/README.md`:
- Starts with the table of install commands from the Plan, then what is needed: git, and uv or pipx; Python 3.10
  or newer, which uv can fetch itself; on Windows, Git for Windows and the native install of Claude Code (the npm
  version starts through a `.cmd` file, which the factory does not support).
- Says: "Tested on Linux, macOS and Windows without an LLM, in CI. A build with an LLM has only been run on
  Linux."
- Every `python3 $F <command>` becomes `factory <command>`, and the `F=` line goes. The sentence "Messages write
  `factory` for short" goes.
- Describes `--version`, `template`, and the `factory` key in the build report.
- Every `phiwer/factory` becomes `factory`. "The checks … see the main README" keeps its meaning.
- "Build the factory with itself" becomes: use the installed factory. It is a copy, so the build does not change it,
  and the checkout's own code refuses. After the merge, update the install.

`README.md`, section "Factory": the install command, the two example commands as `factory …`, the note that the
plugin does not contain it, and links to `factory/README.md` and `factory/spec-template.md`.

Chunk notes: in order, none in parallel. Files under `docs/` that mention `phiwer/factory` are history and
stay as they are.

### Chunk progress
- [x] Chunk 1: Make the factory work on Windows and macOS (attempts: 1)
- [x] Chunk 2: Install it as a package that knows its commit, and test that in CI (attempts: 1)
- [x] Chunk 3: Document the install and release 2.15.0 (attempts: 1)
- Build review: CLEAN after 1 pass on 1224a63..a01126f; script-tests and factory-tests green (67 and 148); guardrails: PASS; attempts: 1=1, 2=1, 3=1

## Verification
Both test suites after every chunk, no LLM calls.

**Chunk 1.** Tests as in the patch, and three that it lacks. In `test_run_guardrails.py`: `run-guardrails.py` with more than 15 changed files
outside the scope prints `… and <n> more` as UTF-8 when it runs with `PYTHONIOENCODING=cp1252` in its
environment. In `test_factory.py`: after `main()` of the factory, a stdout that was cp1252 has the encoding
`utf-8`. Also there: inside `_python3_on_path`,
`python3 -c "import sys; print(sys.version)"`, started through `shell_argv`, prints the version of the
Python that runs the tests; afterwards the `PATH` is as before and the folder is gone.

**Chunk 2.** Tests: `identity()` in a checkout, with a commit in the metadata, without `direct_url.json`,
with broken metadata, and without the package (metadata mocked, and an install layout imitated with a
`scripts` folder in a patched `HERE`). `--version` and `template` outside a repo. `build` refuses when the repo
that is built tracks the running code, and not when git ignores it (patched `HERE`); no branch is created and
nothing is written. Report, `run.json` and `results.json` name the factory.

By hand, by the session that runs the build and not by the builder: `uv tool install git+file://<this repo>@wf-15`
after the chunk's commit, with `UV_TOOL_DIR` and `UV_TOOL_BIN_DIR` set to temporary folders. Then
`factory --version` shows that commit and `factory eval guardrails` passes.

**After chunk 2, with the user:** the user pushes the branch `wf-15`, which needs their hardware key. All three CI
jobs have to be green. A failure is fixed within the files of chunks 1 and 2 and committed as a fix. If it
needs another file or another approach, stop and ask.

**Chunk 3.** `git grep -n "phiwer/factory"` finds only `docs/` and `ROADMAP.md`. `git grep -n 'python3 \$F'` finds
only `docs/`.

**By hand after the merge to `main`:** install with the command from the README, and `factory --version`
shows the commit of `main`.

**Must not change:** the spec format and the approval files; the exit codes of `build`; the options and the
report format of `run-guardrails.py`, which `/wf-build` uses; the shell on Linux and macOS; the token
ledger's format.

## Decisions log
- 2026-12-20, user: before this session, see "Decided" under WF-15 in `ROADMAP.md`.
- 2026-12-20, user: tier medium; installed with uv from GitHub; CI on Linux, macOS and Windows without an
  LLM, and no real LLM build on Windows; this spec in the old format, built with `/wf-build`.
- 2026-12-20, user: problem statement agreed.
- 2026-12-20, user: the project's checks stay in `.claude/guardrails.json` in this ticket. Whether they
  move to `.factory/guardrails.json` of each project is settled in WF-16, together with the question
  whether a feature that spans several repos changes the answer.
- 2026-12-20, user: a throwaway branch `wf-15-ci-probe` may be pushed to GitHub, to see what fails on
  Windows and macOS. Delete it when the design is done.
- 2026-12-20, user: design approved, with the residue under Open questions. Builder: Sonnet, medium effort.

## Open questions
- The second goldfish round still said GAPS. Its real points were answered in the text afterwards, and no goldfish
  has tested those answers. Accepted by the user, 2026-12-20.

## As-built
- Chunk 1: as planned; the patch applied cleanly. With its tests and the three it lacked there are 136
  factory tests and 67 script tests.
- Chunk 2: as planned. 12 new factory tests, 148 in all.
- After chunk 2: the trial install from `git+file://` showed the commit in `factory --version`, and
  `factory eval guardrails` passed. CI run 50678400275 on `wf-15` was green on all three jobs.
- Chunk 3: the self-build recipe in `factory/README.md` became a short section "Build this repo with the
  factory": use the installed copy, upgrade it after the merge.

## Retrospective
- **Doc gaps found at build:** none stopped a chunk. The implementers logged two: the exact wording that
  replaces the self-build recipe in `factory/README.md`, and how `cmd_template` reads the file. Both were small.
- **Found by the build review:** CLEAN on the first pass, with one minor and a few nits. The minor one:
  `factory template > file` writes CRLF on Windows, since stdout turns `\n` into `\r\n`. Cause: the
  plan said "unchanged" and the test used a wrapper with `newline="\n"`, so neither CI nor the unit test saw it.
  Not fixed here; WF-16 takes the format from this command and should settle it.
- **Went well:** three chunks, each done on the first attempt (Sonnet, medium effort). Cause: the
  Windows and macOS work was prototyped in CI beforehand and shipped as a tested patch, so chunk 1 was
  `git apply` plus three tests. The one real check on three systems, CI on the pushed branch, was green on the
  first run.
- **To change:** a doc that says "unchanged" about output needs a test that compares bytes on the system that
  differs. The roadmap link to `phiwer/factory/spec-template.md` went stale because the chunk 3 grep excluded
  `ROADMAP.md`; fixed at close.
- **Not run:** a build with an LLM on Windows or macOS, and the check after the merge (install from `main`).
- **CLAUDE.md candidates:** none; this repo has no `CLAUDE.md` or `.claude/rules`.

## Token Usage (all phases)

| phase | subagents | output (non-cached) | total tokens |
|-------|----------:|--------------------:|-------------:|
| wf-design | 2 | 69,614 | 8,311,601 |
| wf-build | 4 | 36,635 | 4,459,744 |
| wf-close | 4 | 39,126 | 5,092,618 |
| **grand total** |  | **145,375** | **17,863,963** |

_"output (non-cached)" is generated tokens, which are never served from cache; the remainder of each phase's total is input, the bulk of it cache reads._
