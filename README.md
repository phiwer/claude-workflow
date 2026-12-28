# claude-workflow

A design-first feature workflow for Claude Code, based on Dave Rensin's
[Elephant-Goldfish model](https://drensin.medium.com/elephants-goldfish-and-the-new-golden-age-of-software-engineering-c33641a48874).
One live session co-designs a change with you and writes it down as a spec; fresh-context subagents
research the codebase, test that the spec stands on its own and critique it. Once you have approved
the spec, a command-line tool, the [factory](#factory), builds it chunk by chunk from the spec alone.

## Install

There are two parts: the **plugin**, with the skills that you use in Claude Code, and the **factory**,
the `factory` command that you run in a terminal.

The factory, with [uv](https://docs.astral.sh/uv/) (`uv tool update-shell` if uv warns about the `PATH`):

```bash
uv tool install git+https://github.com/phiwer/claude-workflow
```

The plugin, in Claude Code:

```
/plugin marketplace add phiwer/claude-workflow
/plugin install phiwer@phiwer
/reload-plugins
```

Skills are namespaced as `/phiwer:wf-init`, `/phiwer:wf-design`, etc.

**Updating** after the repo changes, the factory first:

```bash
uv tool upgrade phiwer-factory
```

```
/plugin marketplace update phiwer
/plugin update phiwer
/reload-plugins
```

The skills of 4.2.0 need factory 0.11.0 or later. Coming from 3.x, read
[Upgrading to 4.0.0](#upgrading-to-400); coming from 3.4 or earlier, also
[Upgrading to 3.5.0](#upgrading-to-350); coming from 3.2 or earlier, also
[Upgrading to 3.3.0](#upgrading-to-330); coming from 2.x, read [Upgrading to 3.0.0](#upgrading-to-300)
first.

The old six-phase pipeline (`wf-plan`, `wf-phase1-spec` … `wf-phase6-retrospective`) was
removed in 2.0.0. It is still available at the git tag `v1-final`.

---

## Setup

Run once per project to detect the tech stack, create project-specific domain agents, and write `project-config.json`:

```
/phiwer:wf-init
```

This creates `.claude/agents/` (e.g. `qa-engineer.md`, `backend-dev.md`) and `.claude/context/` (CLAUDE.md excerpts per agent). The close session of `factory close` refreshes the excerpts when it updates the project's rules.

### Upgrading after a plugin update

Agent files are part generated boilerplate, part project-specific content you tune over time.
When a plugin release changes the generated part, re-run `/phiwer:wf-init` and choose
**"Upgrade agents to current template"**:

```
/phiwer:wf-init
```

It replaces the boilerplate — everything from `## Review Process` down, carrying a
`<!-- wf-init template: X.Y.Z -->` stamp — and leaves the description, Project Context, Focus
Areas and Key Patterns exactly as they are. Anything it notices about the project-specific
half (a description predating a format change, a critic lens no agent claims) is **reported,
never edited**. Files that were not generated from the template are skipped untouched.

The upgrade never resets paths you chose in `project-config.json`. It may remove retired keys and add
`lensFile` or `jira`, each only with your consent. It also offers to write `.factory/guardrails.json`
and `.factory/config.json` when a build would need them, and stops at the start if the factory is
missing or too old. The context excerpts are regenerated, as they are on any run.

### Upgrading to 4.0.0

The close skill is gone: a ticket is closed with `factory close TRA-1` in a terminal, which starts the close
session in the ticket's home, then checks the close record and commits it. What to do:

1. **Upgrade the factory** to 0.9.0 or later: `uv tool upgrade phiwer-factory`.
2. **Close a ticket with `factory close <ID>`** in a terminal, anywhere in the repo, instead of the skill in a
   Claude Code session.
3. **Scripts and CI** that ran `factory close <ID>` to check a close record run
   `factory close --record-only <ID>` now: it asks nothing, starts no session and commits nothing.
4. **Specs are no longer removed after a close.** The setting for that in `project-config.json` is ignored;
   a project that wants them gone runs `git rm` itself.

### Upgrading to 3.5.0

A ticket is now worked on in your own checkout by default: `factory start TRA-1` switches the checkout it
runs in to the ticket's branch, and a worktree is an option (see [Worktrees](#worktrees)). What to do:

1. **Upgrade the factory** to 0.7.0 or later: `uv tool upgrade phiwer-factory`.
2. **To keep a worktree per ticket**, as in 3.3.0 and 3.4.0, set `"worktrees": true` in
   `.factory/config.json` and commit it. For one ticket, `factory start --worktree TRA-1` or
   `factory design --worktree TRA-1` does the same.
3. **Worktrees that exist stay in use:** a ticket whose branch is checked out in one keeps it as its home,
   whatever the setting.

A switch needs a tree without changed, staged or untracked files that git does not ignore, and a new
ticket branch now starts at the default branch, not at your `HEAD`.

### Upgrading to 3.3.0

With 3.3.0, every ticket got its own branch and worktree, named after its ID, from the first draft to the
close. Since 3.5.0 the worktree is an option, see above. What was to do for 3.3.0:

1. **Upgrade the factory** to 0.5.0 or later: `uv tool upgrade phiwer-factory`. `factory build` takes no
   branch option any more, and finds out by itself whether a stopped chunk's work is uncommitted.
2. **Finish tickets in flight** with the plugin they were started with, or start them again with
   `factory start <ID>` once their branch is named after the ID (`tra-1`, or `tra-1-v2` for version 2).
3. **Run `/phiwer:wf-init`** and choose "Upgrade agents to current template". It offers to remove the
   worktree switch from `project-config.json`: Claude Code's own worktrees (`.claude/worktrees/`) are no
   longer used.

### Upgrading to 3.0.0

`/wf-build` is gone: `factory build` builds every spec. Specs have a new format, in which nothing edits
a spec after you have approved it, and the close skill writes a close record beside it instead. What to do:

1. **Close old-format tickets first**, with the close skill of 2.x: every ticket that `/wf-build` has
   built, or has started to build, and that is not closed yet. The close skill of 3.0.0 refuses them. A
   design doc that is not built yet is written again: after the upgrade, `/wf-design <TICKET>` reads the
   old doc as input for a new spec. Docs that are closed already stay as they are.
2. **Install the factory**, or upgrade it: `uv tool install git+https://github.com/phiwer/claude-workflow`,
   or `uv tool upgrade phiwer-factory`. `factory --version` has to show 0.5.0 or later.
3. **Update the plugin**, as under [Install](#install).
4. **In each project, run `/phiwer:wf-init`** and choose "Upgrade agents to current template". Besides
   the agents, it deals with these, and asks before each change to the config:
   - `designTemplate` is retired and removed. The questions of the `frontend` and `ddd-hexagonal`
     templates are bundled [critic lenses](#critic-lenses) now. For a template of your own, it drafts a
     lens file from the template's sections and sets `lensFile`.
   - `.factory/guardrails.json` is needed for a build. If the project has none, it proposes one.
   - `.factory/config.json` is needed when `specDir` is not `docs/specs`.
   - In a local-only setup, `specDir` may no longer be in `.git/info/exclude`, because the factory
     refuses to build a spec that git ignores.
5. **Commit `.factory/guardrails.json`**, and `.factory/config.json` and the lens file if there are any.
   Without check commands, `{"version": 1, "checks": []}` is enough.

The setting that removes a spec after its close still works, but removes the spec in a commit of its own
after the close. 4.0.0 drops it.

### What to commit vs. ignore

- **Commit** `.claude/agents/` and `.claude/context/` — the domain agents are project-shared, so the whole team gets the same specialists.
- **Commit** `.factory/guardrails.json`, which a build needs, and `.factory/config.json` and the [lens file](#critic-lenses) if the project has them.
- **Ignore** `.claude/workflow/` — it holds machine-local config (`project-config.json`) and transient per-feature state (`{FEATURE-ID}-context.json`) that should not be shared. Add this to your project's `.gitignore`:

  ```gitignore
  .claude/workflow/
  ```

  Because `project-config.json` is ignored, each fresh checkout regenerates it by running `/phiwer:wf-init` once (or recreate the small JSON by hand — see Config below).

---

## The flow

| Step | Model | What it does |
|---|---|---|
| `/phiwer:wf-discover` | Opus | Optional, before design. Explores a fuzzy idea with you and turns it into dated, shareable artifacts: a discovery doc readable by product people and engineers, diagrams drawn by a **diagrammer** (Mermaid or Graphviz, rendered to SVG and PNG), a comprehension test by an **outsider** (a fresh subagent playing a product manager), and proposed tasks for `/wf-design`. See [Discovery](#discovery). |
| `/phiwer:wf-design` | Opus | The **Elephant**: proposes a tier (small / medium / large), creates the spec early and keeps it current while you plan, argues the design with you toward six gates, dispatches **researchers**, tests the spec with a **goldfish** (fresh subagent given only its path), runs a **critic** for large tier (optional for medium), plus opt-in [lens critics](#critic-lenses) when the design has such risks. It checks the spec with `factory check --run-checks`, asks whether you agree, and prints the next two commands. It never runs them. After a [stopped build](#after-a-stopped-build) it helps you choose how to go on, and writes version 2 if the plan was wrong. |
| `factory design` | none | In a terminal, anywhere in the repo. Runs `factory start`, then opens the `/wf-design` session in the ticket's home, with your description. When the session ends, it prints `factory status` and checks an unapproved draft without running its checks. |
| `factory start` | none | In a terminal, or run by `/wf-design`. Gives the ticket its own branch and prints its home: by default your checkout, switched to that branch, or with `--worktree` a worktree beside it. The design, the approval, the build and the close happen there. |
| `factory view` | none | In a terminal, anywhere in the repo, or run by `/wf-design` when you ask it to open the spec. Prints the path of the spec in the ticket's home and opens it in your viewer: `FACTORY_VIEWER`, else the system's program for `.md` files. Changes nothing. |
| `factory approve` | none | In a terminal. Compares the spec with the repo, runs its checks, asks you, records your approval with the hash of the text, and commits it with the spec. From then on nobody edits the spec. |
| `factory build` | Opus by default, see [Factory](#factory) | In a terminal, in the ticket's home; do not edit files there or switch its branch until it ends. A fresh builder implements each chunk; a script runs the [guardrails](#guardrails), tries a failing chunk again a limited number of times, and commits. At the end come every check once more, a review, and a build report. If it stops before that, `factory status` shows how to go on. |
| `factory close` | Sonnet | In a terminal, anywhere in the repo, before the merge. Opens the close session in the ticket's home, which goes through the build's review findings, later commits and the manual criteria with you, writes a short retrospective into the [close record](#specs), and feeds lessons into CLAUDE.md / `.claude/rules`. When the session ends, the factory checks the record, completes and commits it, and prints the clean-up for after the merge. A complete record skips the session; `--force` opens it anyway. |

```
/phiwer:wf-discover <description of the idea>    # optional; ends in proposed tasks
```

```bash
# in a terminal, anywhere in the repo
factory design TRA-1 [description]    # switches this checkout to the branch tra-1; opens
                                      # /phiwer:wf-design there; drafts are commits on tra-1
factory design --worktree TRA-1 [description]    # the same in ../<repo>.worktrees/tra-1
```

```bash
# in a terminal, in the ticket's home
factory approve TRA-1          # commits the approval
factory build TRA-1            # do not edit files in the home until it ends
```

```bash
# in a terminal, anywhere in the repo, before the merge
factory close TRA-1            # the close session, then the factory commits the close record
```

`/wf-design` runs `factory start` itself. When the home is the checkout of its session, it goes on there;
when it is a worktree, it sends you to `factory design TRA-1`, which goes on in the worktree with the
description you gave it (attach any images again there). Then merge the branch. A rebase between the build and the close is fine; a squash is not, because
`factory close` finds the build by its commits.

If the build stops before it is done, run `/phiwer:wf-design TRA-1` again, see
[After a stopped build](#after-a-stopped-build).

The six agents ship with the plugin (`phiwer:researcher`, `phiwer:goldfish`, `phiwer:critic`,
`phiwer:code-reviewer`, `phiwer:diagrammer`, `phiwer:outsider`). Project agents from `/wf-init` are domain
specialists that `/wf-design` can use for research or as a lens critic. Small-tier tickets have no spec
and no build: `/wf-design` makes the change itself.

### Factory

The factory is not part of the plugin, and it needs no Claude Code session:

```bash
factory design TRA-1 [description]    # start the ticket, open the design session in its home
factory start TRA-1                   # switch this checkout to the ticket's branch; prints its folder
factory start --worktree TRA-1        # or give the ticket a worktree of its own
factory check TRA-1                   # validate a spec and show the plan
factory approve TRA-1                 # compare it with the repo, ask you, commit the approval
factory build TRA-1                   # build it, in the ticket's home
factory status TRA-1                  # show where it stands and how to go on; changes nothing
factory view TRA-1                    # open the spec in your viewer; changes nothing
factory close TRA-1                   # the close session in the ticket's home, then check and commit the record
factory close --record-only TRA-1     # only check and complete the close record: no session, no commit
factory template                      # print the spec format
```

`factory close` exits with 0 when the ticket is closed (the close record is complete and committed), 1 when
you have something left to do in the record, and 2 when it cannot close. `--record-only` commits nothing, so
its 0 only means that the record is complete; its 1 and 2 are the same. The session of `factory close` is
the `close` key of `.factory/config.json`, beside `design`, and by default runs Claude Code with Sonnet. The
details are in [factory/README.md](factory/README.md).

`factory view` and `o` at the question of `factory approve` open the spec with the system's program for
`.md` files, which may be Obsidian without any setting, or with the command in the environment variable
`FACTORY_VIEWER`, such as `code` or `less`, see [The viewer](factory/README.md#the-viewer).

Python code runs the steps, the guardrails and the commits, and calls an LLM only to implement a
chunk and to review the result. An approved spec never changes: progress is in the commit messages,
and every run that gets as far as the first chunk leaves a build report in `docs/builds/`, with the
state of each acceptance criterion. When a chunk keeps failing, or the builder finds that the spec does
not fit, the build stops and says how to go on, see below.

The steps are defined in a file you can change, the LLM can be any vendor's, and every step can be
tested on its own with evals. It needs a committed `.factory/guardrails.json`, and does not post to Jira.
See [factory/README.md](factory/README.md).

**Factory config.** The factory reads `.factory/config.json`, which is committed, not
`project-config.json`. Without the file its defaults apply. If the project's `specDir` is not
`docs/specs`, it has to be in both files:

```json
{"version": 1, "specDir": "docs/my-specs"}
```

The same file says which model builds and which one reviews; `--worker builder=<name>` changes that for
one run. The spec has no say in it. `"worktrees": true` in it gives every new ticket a worktree of its
own, see [Worktrees](#worktrees).

**The spec format** is described in [factory/spec-template.md](factory/spec-template.md), and
`factory template` prints it. `/wf-design` writes it, but any tool or person can.

### After a stopped build

A build stops when a chunk keeps failing, when the builder finds that the spec does not fit, when the last run
of all checks fails, or when something breaks, such as a worker. It then prints the ways on, with every command,
and `factory status TRA-1` prints them again at any later time. There are three:

1. **Run it again**, when neither the code nor the plan is wrong: a cost limit, a crashed worker, a flaky check.
2. **Fix the code**, in the files that the chunk lists, yourself or with a builder's help.
3. **Correct the plan** with a version 2 of the spec, for example when the fix needs a file that the chunk does
   not list.

`/phiwer:wf-design TRA-1` helps you choose: it runs `factory status`, reads the build report, says what failed
and recommends a way on. For the first two it prints the command and ends. For the third it runs the printed git
commands once you agree, writes version 2, and goes through the design gates that the change touches.

Version 2 is built from the start, without version 1's chunks. If a chunk was committed already, it gets a branch
of its own, `tra-1-v2`, which starts right before the first chunk commit, so earlier commits on the branch are
kept. Unfinished work is stashed, not deleted. `factory close` closes the highest version, the close session names
the earlier ones in the close record, and at the end the factory lists the stashes and the old branch that you can
delete. The details are in
[factory/README.md](factory/README.md#after-a-stopped-build).

### Tiers

| Tier | Typical | Ceremony |
|---|---|---|
| Small | Clear bug fix, config change, local refactor | No spec; state the files and proceed |
| Medium | A feature within one module, an internal interface change | Spec, goldfish (≤ 2 rounds), critic and lens critics optional |
| Large | Public/cross-team APIs, migrations, security or money paths | Spec, goldfish (≤ 3 rounds), critic plus optional lens critics (≤ 2 rounds) |

Size by risk and blast radius, not lines of code. Review loops are capped; when a cap is hit,
the residue goes to you instead of looping again.

### Critic lenses

A lens critic checks a design for one kind of risk, from a checklist. The plugin bundles six:

| Lens | For designs with |
|------|------------------|
| `security` | authentication, authorization, secrets, personal data, money, untrusted input |
| `data` | schema changes, migrations, deletes, backfills |
| `api` | a public, cross-team or externally consumed interface |
| `concurrency` | shared state, parallel workers, retries, scheduled jobs |
| `ddd-hexagonal` | a domain model, aggregates, ports or messaging, in a backend with DDD and ports and adapters |
| `frontend` | screens, components or client state |

`/wf-design` proposes up to two of them, for medium and large tickets, and adds only those you confirm.

A project can add lenses of its own: name a file in `lensFile` (see Config), with one `## <name>`
heading per lens, a "Use when:" line and a checklist, like the bundled
[critic-lenses.md](phiwer/skills/wf-design/references/critic-lenses.md). These do not count against the
limit of two. Commit the file, so that a ticket's worktree has it too. Project conventions belong in `CLAUDE.md`
and `.claude/rules/`, which every phase already follows.

### Config

`.claude/workflow/project-config.json`:

```json
{
  "specDir": "docs/specs"
}
```

`roadmapFile` is optional and unset by default. Set it (e.g. `"roadmapFile": "ROADMAP.md"`)
only if the project keeps its tickets in a file rather than an issue tracker: `/wf-design` then
reads a ticket's entry from it, and the close session of `factory close` marks the ticket complete. `/wf-init` offers it
when it finds a `ROADMAP.md`, `BACKLOG.md` or `TODO.md`.

`discoveryDir` is optional and defaults to `docs/discovery`: the folder where `/wf-discover`
keeps its discoveries, one subfolder per feature slug. `/wf-design` reads a discovery from there
when a ticket's description or roadmap entry references it. `/wf-init` does not ask about it;
set it by hand (`"discoveryDir": "docs/ideas"`) to use another folder.

`lensFile` is optional and unset by default: a path from the repo root to the project's own
[critic lenses](#critic-lenses), for example `"lensFile": ".claude/critic-lenses.md"`. If the file is
missing, `/wf-design` says so and uses the bundled lenses.

The factory has a config of its own, `.factory/config.json`; see [Factory](#factory).

### Guardrails

Guardrails are deterministic checks (compile, architecture tests, unit tests) that `factory build`
runs on every chunk before it commits, so the same code always gets the same pass or fail instead of a
language model's judgment. They live in `.factory/guardrails.json`, which, unlike
`project-config.json`, is **committed** and shared with the team. The factory needs the file:
`factory check`, `approve` and `build` refuse while it is not in `HEAD`. `/wf-init` offers to write it
(it proposes checks from `CLAUDE.md` and never overwrites an existing file), or create it by hand from
this example. A project without check commands commits `{"version": 1, "checks": []}`.

```json
{
  "version": 1,
  "maxAttempts": 3,
  "checks": [
    {"id": "compile", "run": "./gradlew -q compileJava compileTestJava", "timeoutSec": 300},
    {"id": "architecture", "run": "./gradlew -q :architecture-tests:test", "timeoutSec": 600,
     "rules": ["docs/adr/0012-aggregate-references.md", "docs/adr/0014-module-boundaries.md"]},
    {"id": "tests", "run": "./gradlew -q test", "timeoutSec": 1200}
  ],
  "ruleFiles": ["docs/adr/*.md"],
  "protectedPaths": ["CLAUDE.md", ".claude/rules/**", "docs/adr/**", "architecture-tests/**",
                     "build.gradle.kts"],
  "shrinkOnlyPaths": ["architecture-tests/archunit_store/**"],
  "testPaths": ["**/src/test/**"]
}
```

**Config keys.** An invalid config stops the run with an error (exit 2). Unknown keys are
ignored.

| Key | Required | Type and rule | Default |
|-----|----------|---------------|---------|
| `version` | yes | the integer `1` | |
| `checks` | yes | list of objects, may be empty; run in the listed order, so put the cheapest first; the first failure ends the run | |
| `checks[].id` | yes | non-empty string, unique within the file | |
| `checks[].run` | yes | non-empty string: the command, run from the repo (or worktree) root | |
| `checks[].timeoutSec` | no | number > 0; when it passes, the check is killed and fails | `600` |
| `checks[].rules` | no | list of strings: the rules this check enforces (see Rule coverage) | `[]` |
| `maxAttempts` | no | integer ≥ 1: attempts per chunk, the first one included | `3` |
| `protectedPaths` | no | list of globs: files the builder may not change | `[]` |
| `shrinkOnlyPaths` | no | list of globs: baselines of tolerated violations (such as ArchUnit's freeze store); lines may be removed, never added | `[]` |
| `ruleFiles` | no | list of globs: files that are each one rule, such as ADRs (see Rule coverage) | `[]` |
| `testPaths` | no | list of globs: the test files. The factory uses it to prove that each new check of a spec fails without the code of its chunk; without it, or empty, there is no proof (see [factory/README.md](factory/README.md#the-proof-of-new-checks)) | `[]` |

- **Shell.** Each `run` string is executed as `<bash> -c "<run>"`, with the bash named by the
  environment variable `CLAUDE_CODE_GIT_BASH_PATH` if set, else `bash` from `PATH`, else the
  platform shell. There is no config key for it. Under bash, exit 126 or 127 counts as "could
  not start" (an error, not a failure).
- **Globs** are matched against the whole repo-relative path, case-sensitively. `*` and `?` do
  not cross `/`; `**/` is zero or more whole directories; any other `**` matches anything.
  There is no negation and there are no character classes, and a pattern without `/` matches
  only a file in the repo root. `src/*.java` matches `src/A.java` but not `src/a/B.java`;
  `**/pom.xml` matches `pom.xml` and `a/b/pom.xml`.
- **Protected paths.** `.factory/guardrails.json` is always protected, listed or not. Any other
  protected file is allowed only when the approved spec lists that exact path (not a glob) for the
  chunk; `factory approve` shows every such authorization before it asks you.
  A path that also matches `shrinkOnlyPaths` is exempt from `protectedPaths`.
- **Scope.** Every changed file must be listed for the chunk in the spec, under `create`, `change` or
  `delete` (test files included), or the chunk fails with a scope failure. Shrink-only files are exempt. Files under `.claude/workflow/` and
  `.claude/worktrees/` are never judged.

**The script** is `phiwer/scripts/run-guardrails.py` (stdlib Python). The factory brings its own copy
and runs it for you. It never edits, reverts, stages or commits anything, and it reads the config from
a commit, never from the working tree, so a builder cannot change its own verdict. The config path is
fixed; there is no `--config` option. To run the project's checks by hand, use `--all` from the repo
root:

```
python3 run-guardrails.py --all [--scope <file>] --report <path>
python3 run-guardrails.py --scope <file> --base <sha> --attempt <k> --report <path>
```

| Option | Used in | Meaning |
|--------|---------|---------|
| `--all` | `--all` mode | Run only the checks, for the end of the build. Config read from `HEAD`. |
| `--scope <file>` | both modes | Written by the factory from the approved spec. Without `--all`: judge the uncommitted change against what the file says the chunk may do, then run the checks. With `--all`: also run the spec's own checks. |
| `--base <sha>` | chunk mode | `HEAD` as recorded before the builder started. The config is read from this commit, and a `HEAD` that has moved since fails as an unexpected commit. |
| `--attempt <k>` | chunk mode | Integer ≥ 1, copied into the report. |
| `--report <path>` | both modes | Where the JSON report is written. Always required; an existing file there is deleted at start. |

Exit codes: `0` pass, `1` at least one guardrail failed (a check timeout included), `2` no
verdict (missing or invalid config, bad scope file, git error, a check that could not
start or that changed the tree, interrupted). Stdout is a summary of at most 30 lines; the
details are in the report. The full rules are in `phiwer/references/guardrails.md`.

**In a build.** Chunks are built one at a time, and the checks run after each attempt:

- **Pass:** the chunk is committed.
- **Fail:** a new builder fixes forward from the failure report, up to `maxAttempts` attempts per chunk
  (default 3). After the last one the chunk is **parked**: nothing is committed, the build stops, and
  the work stays in the tree. Run the build again, fix the code, or correct the plan with a new version of
  the spec: `factory status` prints the commands, see [After a stopped build](#after-a-stopped-build).
- **Error** (bad config, a check that cannot start or that writes into the tree): the build stops, with
  no retry.

After the last chunk every check runs once more. `factory close` runs them again when the branch was
rebased or got more commits after the build.

**Rule coverage.** A check names the rules it enforces in `rules`: ADR paths matched by
`ruleFiles`, or ids of prose rules in `CLAUDE.md` and `.claude/rules/*.md`, written as a
bracketed id at the start of a list item (`- [ARCH-3] Aggregates reference other aggregates by
id only.`; ticket tags stay in parentheses). The close session of `factory close` runs
`phiwer/scripts/check-rule-coverage.py` and shows which rules are still prose only, as
candidates for a check. Reviewers still judge every rule.

```
python3 check-rule-coverage.py --rules CLAUDE.md '.claude/rules/*.md' --config .factory/guardrails.json
```

| Option | Meaning |
|--------|---------|
| `--rules <path or glob>…` | The prose rule files. The script expands globs itself; paths that do not exist are skipped. |
| `--config <path>` | The guardrails config, read from the working tree. Required, but the file may be absent: then every rule is `prose only`. |

It prints a table `| Rule | Text | Enforced by |` and exits `1` on a stale mapping (a check
names an unknown id, a missing file, a path not matched by `ruleFiles` or an ADR whose status
is superseded, deprecated or rejected, or an id is defined twice), `2` on an unreadable config,
else `0`.

**Limits.**
- The script sees only what `git status` shows. A file hidden from it (`git update-index
  --skip-worktree`, a new `.gitignore` entry, `.git/info/exclude`) is not judged.
- Growing a shrink-only baseline is a human edit.

So your **CI** stays the authority for merged code: have it run the same check commands, and
protect the same paths there (for example with CODEOWNERS).

### Jira

Optional. `/wf-init` asks "Use Jira?" and, on yes, finds the Jira MCP server your project uses,
asks for the site URL, project key and issue type, maps each operation to one of the server's
tools and verifies the project with a read-only lookup. Nothing is enabled until that check
passes. The result is a `jira` block in `project-config.json`:

```json
"jira": {
  "enabled": true,
  "mcpServer": "atlassian",
  "siteUrl": "https://example.atlassian.net",
  "projectKey": "TRA",
  "issueType": "Task",
  "statuses": { "inProgress": "In Progress", "inReview": "In Review" },
  "tools": { "getProject": "mcp__atlassian__...", "getIssue": "...", "listTransitions": "...",
             "transition": "...", "addComment": "...", "createIssue": "...", "updateIssue": "..." }
}
```

`cloudId` and `boardUrl` are optional. `statuses` maps the two workflow states to your Jira
status names (for example `"inReview": "Code Review"`); on a mismatch the skill asks once and
remembers the answer. `/wf-init` also adds an `mcp__<server>` allow rule to
`.claude/settings.local.json` so the Jira tools do not prompt on every call. With `jira` absent
or `enabled: false`, every skill behaves as before.

The flow, with the Jira key as the ticket ID:

| Phase | In Jira |
|---|---|
| `/wf-design` | Fetches the ticket, or offers to create one when you give no ID. Offers a before/after refresh of a vague title or description (updated only on your confirmation). Moves it to In Progress and comments at the milestones: started, design chosen, review rounds that changed the design, and the design agreed in the session, with `factory approve` and the build to follow. |
| `factory approve`, `factory build` | Nothing: the factory does not know about Jira. |
| `factory close` | The close session posts a comment on the build (who approved the spec and when, the result, chunks and attempts, the review), then a closing comment (what was delivered, whether every criterion holds, any skipped updates). Moves the ticket to In Review. |

Comments are kept short for people watching the ticket: a headline and two or three short lines on the problem, the decision or what was delivered, and the outcome. No file lists, shas or process narration.

Small-tier tickets get a files-to-touch comment and a summary, and move to In Review after the
implementation, since no `factory close` runs for them.

Only the orchestrating session calls Jira; subagents never do. The failure policy is stop and
ask: when a call fails, the skill shows the error and asks whether to retry, skip that update
(it is listed by the close session) or stop using Jira for the ticket. Comments already posted are recorded in the ticket's context file, so a resumed
session does not repost them. The shared rules live in `phiwer/references/jira.md`.

### Specs

A spec is what `/wf-design` writes and `factory build` builds. Specs are grouped by ticket prefix, so
each team's specs share a folder, and the files that belong to a spec are beside it:

```
docs/specs/
  token-ledger/
    TRA-1544.csv
  tra/
    tra-1544-schedule-without-file-proxy.v1.md               the spec
    tra-1544-schedule-without-file-proxy.v1.approval.json    who approved which text, from factory approve
    tra-1544-schedule-without-file-proxy.v1.close.md         the close record, from factory close
    tra-1544-assets/                                         only when the ticket had images
docs/builds/
  tra-1544-v1-<run>.md                                       one build report per run
```

All of these are committed, so developers can review them and later sessions can read why the code is
the way it is: a commit's ticket prefix leads straight to its spec. `/wf-design` reads earlier
specs for the area it is changing and lists them under Earlier specs in Context.

**A spec has no status and is never edited once it is approved**, not by the build, not by the close and
not by a later ticket. What happened is in the other files:

- It is approved when its approval file exists. The approval holds the hash of the text, and the build
  refuses a text that differs.
- It is built when a build report says `result: passed`.
- **A correction is a new version**, a file of its own ending in `.v2.md`, which says under its title what
  changed from version 1 and is approved again. The highest version counts, and the earlier ones stay beside it.
- Its **close record** holds what people judged afterwards: the manual criteria, what was done with
  review findings and later commits, the retrospective, and which earlier specs this ticket `supersedes`
  or `changes`. `factory close` checks those parts and adds the facts: hashes, commits, cost, tokens.

So whether an earlier spec still holds is in the close records of later tickets, and the code wins when
they disagree. Specs are never moved to an archive, because moving them breaks every link to them.

**Docs from before 3.0.0** have another format, with a `status` and an As-built section. They stay as
history, and `/wf-design` reads them. They can no longer be built or closed; see
[Upgrading to 3.0.0](#upgrading-to-300). Before 2.5, they went into a flat `designDir` (default
`docs/design`). They are still found there, and `/wf-init` offers to move the finished ones.
`docs/specs/archive` from the pre-2.0 pipeline stays where it is and is still scanned for rule
citations.

### Discovery

`/phiwer:wf-discover` is for the step before a ticket exists: an idea that has to be understood
and explained, to engineers and product people alike, before it can be split into tickets. It
is keyed by a feature **slug** rather than a ticket. `/phiwer:wf-discover <description>` starts
one (Claude proposes the slug, you confirm it); `/phiwer:wf-discover <slug>` resumes it.

```
docs/discovery/<slug>/
  2026-12-07-discovery.md                 the discovery doc
  2026-12-07-workflow.mmd .svg .png       today vs proposed workflow (required)
  2026-12-07-system-map.mmd .svg .png     systems and modules, new / changed / unchanged (required)
  2026-12-07-sequence-<topic>.mmd ...     optional diagrams from the catalogue
  2026-12-09-discovery.md                 a later iteration; `previous:` links back
  2026-12-09-workflow.mmd .svg .png       only diagrams revised that day get a new date
```

Revisions are new dated snapshots: a doc or diagram changed on a later day is written under that
day's date and the old file stays, so links never break and the evolution of the idea stays
visible. A change on the same day overwrites that day's file. The doc's top half (summary,
problem, actors, today and proposed, scope) is written for product people; the bottom half
(system changes with `file:line` references, decisions, open questions, proposed tasks) for
engineers.

Diagrams come from a catalogue layered by audience (product, interaction, engineering) with one
shared colour code for new, changed, unchanged and removed parts. `workflow` and `system-map` are
always drawn; `task-plan` is drawn when there are three or more tasks. The **diagrammer** writes
the source, renders it, looks at the PNG and fixes what it sees, so the session never handles
render errors or images itself. Before the tasks are final, an **outsider** reads only the doc
and the PNGs and reports what it understood (at most two rounds).

Rendering needs the Mermaid CLI (`npm install -g @mermaid-js/mermaid-cli`, provides `mmdc`) and
optionally Graphviz (`dot`, used for large system maps). Without a renderer the diagram source
is still written and embedded in the doc as a `mermaid` block, which GitHub and most IDEs
render; a later run renders it once a renderer is installed. Expect roughly 200 KB per Mermaid
SVG.

A discovery ends in proposed tasks, each with a description you can pass to `/wf-design` as
is. If `roadmapFile` is set, the tasks are also appended there after you confirm them, with the
next free ticket IDs when the roadmap uses IDs. The skill does not commit; it lists the files it
wrote and prints one `factory design` command per task. A discovery may also conclude without
tasks when the idea is dropped. Its token usage goes to
`{specDir}/token-ledger/discovery-<slug>.csv`.

### Worktrees

Every ticket is worked on in a checkout that has its branch, its **home**. The branch is named after the
ID: `tra-1` for version 1, `tra-1-v2` for version 2. By default the home is your own checkout:
`factory start TRA-1` switches the checkout it runs in to the ticket's branch, so your IDE, its run
configurations and your ignored files such as `.env` stay where they are. A worktree is an option, for
two tickets side by side: `factory start --worktree TRA-1` creates one beside your checkout,
`../<repo>.worktrees/tra-1`. `"worktrees": true` in `.factory/config.json` makes that the default, and
`--no-worktree` overrides it for one ticket. `factory design` takes the same options, before the ID
(`factory design --worktree TRA-1 fix it`).

Both take the ticket's highest version branch if there is one (also one that is only on `origin`, after
your own `git fetch`), else a new branch that starts at the default branch, not at your `HEAD`, so a new
ticket is never stacked on another one's unmerged work. To stack on purpose, create the branch with git
first. `factory start` prints the folder, so `cd "$(factory start TRA-1)"` works.

The switch of your checkout needs a clean tree: with a changed, staged or untracked file it refuses, lists
the files, and leaves everything as it was. Commit them, move them away, or have git ignore them
(`.gitignore`, or `.git/info/exclude` for files of your own); files that git ignores never stop it. It
also refuses while a build runs in the checkout, and in a worktree of another ticket. With the first
ticket's work committed, `factory start TRA-2` switches to the second one and `factory start TRA-1`
switches back. A ticket that has a home stays there, whatever the option or the setting says.

Every factory command for a ticket finds the home by the branch that is checked out, wherever you run
it, also in a moved worktree. `/wf-design` commits each draft there (`TRA-1 Draft version 1`) and never
pushes: push the branch to share a draft. `factory approve` commits the approval, and `factory build`
builds there without options. While a build runs, do not edit files in the home or switch its branch:
the builder cannot tell your edits from its own, so they may be reverted or committed. A build whose
branch is switched stops as parked; switch back and run `factory build TRA-1` again. The skills' context
file lives in the home too, under `.claude/workflow/`; only `project-config.json` is read from the main
checkout, which a worktree lacks. `factory close` prints the commands for after the merge, which switch your
checkout back to the default branch, or remove the worktree, and delete the ticket's branches. It runs none
of them.

---

## Token usage

Each session (design, close, and any resumed `-s2`, `-s3` sessions) records its token
usage — main session **plus every subagent it spawned** — into the context file and a row in
`{specDir}/token-ledger/{TICKET}.csv`. Every `factory build` run adds its own row, under the phase
`wf-build`. Next to that `scope=phase` row, the ledger gets one
`main` row per model and effort the session ran on and one `subagent` row per agent type,
model and effort (dispatch count, outcomes, tokens by type), so models can be compared per
role. `factory close` sums the ledger per phase in the close record; ledgers from before 3.0.0 end with
an `ALL_PHASES_TOTAL` row instead. The ledger is one file per ticket so that branches working on different tickets
never edit the same file; read it all by globbing the directory. Versions before 2.10 kept a
single `{specDir}/TOKEN_LEDGER.csv`, which is no longer written; convert it with
`record-token-usage.py --mode split --ledger {specDir}/TOKEN_LEDGER.csv --ledger-dir
{specDir}/token-ledger` and delete it. Commit the ledger: it is the only durable, cross-feature record
of what each ticket cost and who ran it. Best-effort: if the helper
(`scripts/record-token-usage.py`) is missing, the session proceeds without recording.

## Session cost & hygiene

The build runs outside the design session, with a fresh builder per chunk, so the design's context
never pays for diffs and test output. A build has cost limits, per LLM call and per run, in
`.factory/config.json`. Two habits handle the rest, because **cache-read on a large accumulated context
is the dominant cost driver** (far more than generation):

- **Close with `factory close TRA-1`** in a terminal: it starts a fresh session, not the one that made the
  design, which has all it needs in the spec, the build report and git. A long design can also go on in a fresh session, started with
  `factory design TRA-1`: `/wf-design` resumes from the spec.
- **`/clear` between unrelated ad-hoc tasks**, so you're not re-reading the previous task's
  transcript.

Run `/usage` to see this directly.

---

**`/phiwer:wf-clear-context`** — clears saved workflow context for a ticket. Specs are untouched.
