# claude-workflow

A design-first feature workflow for Claude Code, based on Dave Rensin's
[Elephant-Goldfish model](https://drensin.medium.com/elephants-goldfish-and-the-new-golden-age-of-software-engineering-c33641a48874).
One live session co-designs a change with you and keeps a design doc as the source of truth;
fresh-context subagents research the codebase, test that the doc stands on its own, critique
it, and later implement it chunk by chunk from the doc alone.

## Install

```
/plugin marketplace add phiwer/claude-workflow
/plugin install phiwer@phiwer
/reload-plugins
```

Skills are namespaced as `/phiwer:wf-init`, `/phiwer:wf-design`, etc.

**Updating** after the repo changes:

```
/plugin marketplace update phiwer
/plugin update phiwer
/reload-plugins
```

The old six-phase pipeline (`wf-plan`, `wf-phase1-spec` … `wf-phase6-retrospective`) was
removed in 2.0.0. It is still available at the git tag `v1-final`.

### Coming from 6.x

In 7.0.0 a spec has seven sections, and you approve from the first four. See [Config](#config) for the list.

- **Close open tickets first,** with 6.1.0. The skills no longer read a spec with the old sections.
- **Finished specs keep their old sections.** Add `structure: legacy` to their frontmatter, or the docs check refuses them.
- **A project template** needs the new sections. Compare it with a [bundled one](phiwer/skills/wf-design/references/templates/default.md).
- **A copy of the docs check** in `.claude/checks/check-docs.py` has to be replaced by the new
  [`check-docs.py`](phiwer/scripts/check-docs.py).

### Coming from 5.x

In 6.0.0 an implementer checks and commits its own chunk, and `/wf-build` only directs. The skills read where a
ticket stands from its spec and its commits, not from a context file.

- **Close open tickets first.** To go back, install 5.9.0: it reads the ticks in the spec, so a half-built ticket can go
  on there.
- **Specs have to be committed.** `deleteSpecOnClose` is gone, and so is hiding specs from git. If `/wf-init` once hid them
  ("Local only"), remove the line with your spec folder from `.git/info/exclude`. The token ledger is in that
  folder, so it becomes visible too.
- **Specs in `docs/design`** (from before 2.5) are no longer found, and `designDir` and `archiveDir` are ignored. Move them
  to `docs/specs/<ticket prefix>/` with 5.9.0 first, or by hand.
- **`/wf-init` writes no agents and no rule excerpts.** Delete `.claude/context/`, and the line in each agent in
  `.claude/agents/` that points to it, because nothing refreshes it. The agents themselves go on working; keep those
  that are [worth it](#project-agents).
- **`/wf-clear-context` is gone.** There is no saved state left to clear.
- **`/wf-build` and `/wf-close` take a ticket ID**, no longer the path of a spec.
- **Chunks are always built one at a time**, also without guardrails.

### Coming from 3.x or 4.x

5.0.0 goes back to the workflow of 2.13.0, where every phase is a skill: `/wf-design`, `/wf-build` and
`/wf-close`. The software factory that 3.x and 4.x needed is now a project of its own,
[software-factory](https://github.com/phiwer/software-factory), and needs no plugin. Its last state in this repo has the
git tag `factory-final`.

- **Finish or close open tickets first.** `/wf-build` does not read the specs that 3.x and 4.x wrote.
- **Guardrails** are read from `.claude/guardrails.json` again, not from `.factory/guardrails.json`. The
  options are under [Guardrails](#guardrails).
- **Rules** are read from `CLAUDE.md` and `.claude/rules/`, not from `AGENTS.md`. To keep them in `AGENTS.md`,
  start `CLAUDE.md` with the line `@AGENTS.md`.

---

## Setup

Run once per project:

```
/phiwer:wf-init
```

It looks at the project and asks at most six questions, each with the detected value first: the spec folder, the design doc
template, the roadmap file (when there is one), worktrees, [guardrails](#guardrails), and `agy` (when it is installed).
Then it asks about [Jira](#jira). It writes only the settings that differ from the defaults, see [Config](#config).

Without asking, it adds `.claude/workflow/` to `.gitignore` if it is not ignored yet, and allows the plugin's skills in
`.claude/settings.local.json`. Its last message names both, what to commit, and what the project lacks, such as an
`AGENTS.md` with the build and test commands.

**Run it again** to see every setting with its value. "Keep everything" writes nothing; "Change something" asks only about what
you name.

### Project agents

The plugin's agents read `CLAUDE.md` and the project's rules by themselves, so most projects need no agents of their own.
One is worth writing when a part of the project needs knowledge that is not in the code or the rules, such as a
domain expert or a security reviewer who knows your threat model. Put it in `.claude/agents/<name>.md` and say in its
`description` what it covers: `/wf-design` can then use it for research or as a lens critic. `/wf-init` neither writes nor
changes these files.

### What to commit vs. ignore

- **Commit** `.gitignore`, `.claude/guardrails.json` and `.claude/checks/`, and your [project agents](#project-agents) if you have any. The whole team then gets the same checks and specialists.
- **Ignore** `.claude/workflow/` — it holds machine-local config (`project-config.json`) and temporary files of open tickets, such as reports and token counts, that should not be shared. Add this to your project's `.gitignore`:

  ```gitignore
  .claude/workflow/
  ```

  Because `project-config.json` is ignored, each fresh clone needs one run of `/phiwer:wf-init`, or the small JSON written by hand (see [Config](#config)). `.claude/settings.local.json` is for your clone only too.

---

## The flow

| Skill | Start the session with | What it does |
|---|---|---|
| `/phiwer:wf-discover` | `claude --model opus` | Optional, before design. Explores a fuzzy idea with you and turns it into dated, shareable artifacts: a discovery doc readable by product people and engineers, diagrams drawn by a **diagrammer** (Mermaid or Graphviz, rendered to SVG and PNG), a comprehension test by an **outsider** (a fresh subagent playing a product manager), and proposed tasks for `/wf-design`. See [Discovery](#discovery). |
| `/phiwer:wf-design` | `claude --model opus` | The **Elephant**: proposes a tier (small / medium / large), creates the spec (design doc) early and keeps it current, asks you where the new behaviour should live, has the change drawn in C4 diagrams, argues the design with you toward seven gates, dispatches **researchers**, has the doc read by a **goldfish** (a fresh subagent that knows only the doc) and, in parallel, a **critic** (always for large tier, optional for medium; for large also up to two opt-in lens critics, e.g. security or data, when the design has those risks), with a second round only over what the first one changed, gets your approval, commits the design, and asks whether to push it and open a draft pull request that shows the C4 diagrams. |
| `/phiwer:wf-build` | `claude --model sonnet` | New session. Resumes from the doc and the commits, asks about the design's draft pull request if none is open, dispatches one fresh **implementer** per chunk (at medium effort, Sonnet by default and Opus for a large or subtle ticket; the doc's `implementer` and `implementer_effort` keys override it), which checks and commits its chunk (when [guardrails](#guardrails) are configured, only after they pass, with bounded retries), makes sure that each chunk is one commit, handles STOPPED escalations with you, then runs a capped rule-compliance review (**code-reviewer**), whose findings a fresh implementer fixes. Before that review it merges `main` into the branch. If all is clean, it closes the ticket. |
| `/phiwer:wf-close` | `claude --model sonnet` | Runs by itself after a clean build; the command is there for when it did not. Verifies against the doc, fills in As-built, sets `status: built`, writes a short retrospective into the doc, feeds lessons into CLAUDE.md / `.claude/rules`, records token totals, and offers to push and open a pull request, or to update the one from the design. |

The skills do not set a model: Claude Code would apply it to one turn only, so the session's model decides.
The agents set their own, which holds for their whole run.

```
/phiwer:wf-discover <description of the idea>    # optional; ends in proposed tasks
# new session
/phiwer:wf-design TRA-1 [description + attach images]
# new session
/phiwer:wf-build TRA-1                           # closes the ticket too when the build is clean
/phiwer:wf-close TRA-1                           # only when the build could not close it
```

The seven agents ship with the plugin (`phiwer:researcher`, `phiwer:goldfish`, `phiwer:critic`,
`phiwer:implementer`, `phiwer:code-reviewer`, `phiwer:diagrammer`, `phiwer:outsider`). [Project agents](#project-agents) that you
write yourself are domain specialists that `/wf-design` can use for research or as a lens critic.

### Tiers

| Tier | Typical | Ceremony |
|---|---|---|
| Small | Clear bug fix, config change, local refactor | No doc; state the files and proceed. Guardrails and the pull request still apply |
| Medium | A feature within one module, an internal interface change | Doc, goldfish, critic optional |
| Large | Public/cross-team APIs, migrations, security or money paths | Doc, goldfish, critic plus optional lens critics, higher implementer effort optional |

Size by risk and blast radius, not lines of code. The readers of a design work in parallel, in
one round. A second one runs only if the fixes change what gets built, and there is no third: what is still open
then goes to you.

### Config

`.claude/workflow/project-config.json`:

```json
{
  "designTemplate": "frontend",
  "worktreesEnabled": true
}
```

`/wf-init` writes a key only when its value differs from the default, so the file can be just `{}`:

| Key | Default |
|---|---|
| `specDir` | `docs/specs` |
| `designTemplate` | `default` |
| `roadmapFile` | not set |
| `discoveryDir` | `docs/discovery` |
| `worktreesEnabled` | `false` |
| `jira` | not set, see [Jira](#jira) |
| `agy` | not set, see [A second model with agy](#a-second-model-with-agy) |

`roadmapFile` is optional and unset by default. Set it (e.g. `"roadmapFile": "ROADMAP.md"`)
only if the project keeps its tickets in a file rather than an issue tracker: `/wf-design` then
reads a ticket's entry from it, and `/wf-close` marks the ticket complete. `/wf-init` offers it
when it finds a `ROADMAP.md`, `BACKLOG.md` or `TODO.md`.

`discoveryDir` is optional and defaults to `docs/discovery`: the folder where `/wf-discover`
keeps its discoveries, one subfolder per feature slug. `/wf-design` reads a discovery from there
when a ticket's description or roadmap entry references it. `/wf-init` does not ask about it;
set it by hand (`"discoveryDir": "docs/ideas"`) to use another folder.

`designTemplate` picks the design doc template. Three are bundled:

| Name | For |
|------|-----|
| `default` | Any project. Only the shared sections. |
| `frontend` | Web frontends. Adds UI states, components, state and data flow, backend contract, routing and access, translations and accessibility. |
| `ddd-hexagonal` | **Only backends built with DDD and ports and adapters.** Adds domain language, aggregates and invariants, the transaction boundary and ports. For a plain layered backend, use `default`. |

All three have the same seven sections:

| | Section | Holds |
|---|---|---|
| To approve | Intent | Who has what problem, why now, and what is different afterwards |
| | Decision | The approach, where it lives, the downside, the alternatives, what is not proven, and the C4 diagrams |
| | Acceptance criteria | What you see when it works and when it fails, and what must keep working |
| | Scope | What the builder should not do, and when it should stop and ask |
| For the builder | Interfaces and details | Exact formats and data, and the rollout, which a large spec must have |
| | Chunks | Which files change, in which order, for which criterion |
| Afterwards | As-built | What turned out differently, and the retrospective |

A draft also has Gates, the checklist of the planning, and may have Open questions; both go at the approval.
The one definition, with the order and what each status requires, is
`SPEC_SECTIONS` in [`check-docs.py`](phiwer/scripts/check-docs.py).

- **Length.** A medium spec has at most 600 words to approve and 1,500 with the details, a large one 1,000 and 3,000, without
  diagrams, tables and code. `check-spec.py` warns when it is longer; then `/wf-design` proposes what to cut or how to split the ticket.
- **Check.** The same script finds what is missing or left over: placeholders, criteria without a test or
  a chunk, missing diagrams, open questions. `python3 phiwer/scripts/check-spec.py <doc>`
- **Where it lives.** `/wf-design` asks you whether the change extends what exists or needs a new
  aggregate, component, feature package or service, before it plans any files. The spec records your
  choice, the owner's responsibility in one sentence, and the expected size of what can grow.
- **ADRs.** Name the folder of your architecture decision records in `AGENTS.md` or `CLAUDE.md`, for example
  "ADRs are in `docs/adr/`". `/wf-design` then lists the titles of those in force, has a researcher read the
  few that may apply, and puts the rules that bind into the spec. The full texts stay out of the design session.
- **C4 diagrams.** C1 (system context), C2 (containers) and C3 (components) of the change, as Mermaid
  source in the spec, with new, changed and unchanged parts in colour. The diagrammer checks them by
  rendering when the Mermaid CLI is installed. GitHub shows them as pictures.

Any other value is a path to a project template, relative to the repo root. It is read from the
main checkout, so an untracked template also works from a worktree. A project template must
keep the frontmatter, Alternatives and the C4 headings in Decision, and Chunk progress in Chunks. It has every section that
`SPEC_SECTIONS` requires from `approved`, and Gates for the draft, in that order, and no unknown ones: other content goes under a `###` heading in one of them.
The bundled templates give structure only; project conventions belong in `CLAUDE.md` and
`.claude/rules/`, which every phase already follows. `/wf-init` recommends a template from the
detected stack.

### Guardrails

Optional. Guardrails are deterministic checks (compile, architecture tests, unit tests) that
every chunk of `/wf-build` has to pass before its implementer commits it, so the same code always gets the same pass
or fail instead of a language model's judgment. They live in `.claude/guardrails.json`, which,
unlike `project-config.json`, is **committed** and shared with the team. Without that file in
`HEAD`, every skill behaves exactly as before. `/wf-init` proposes checks and
paths from what it finds in the project, and writes the file when you accept them. It never changes an existing file:
edit that by hand, after this example. It takes effect once it is committed.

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
                     "**/archunit.properties", "**/archunit_ignore_patterns.txt",
                     "**/build.gradle*"],
  "shrinkOnlyPaths": ["architecture-tests/archunit_store/**"],
  "growOnlyPaths": ["**/src/test/**"]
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
| `maxAttempts` | no | integer ≥ 1: how many runs of one implementer may fail before it stops and asks; a new implementer counts from 1 again | `3` |
| `protectedPaths` | no | list of globs: files the implementer may not change | `[]` |
| `shrinkOnlyPaths` | no | list of globs: baselines of tolerated violations (such as ArchUnit's freeze store); lines may be removed, never added | `[]` |
| `growOnlyPaths` | no | list of globs: tests. New files and added lines pass; changing or removing an existing line, or deleting a file, fails unless the design doc allows it | `[]` |
| `ruleFiles` | no | list of globs: files that are each one rule, such as ADRs (see Rule coverage) | `[]` |

- **Shell.** Each `run` string is executed as `<bash> -c "<run>"`, with the bash named by the
  environment variable `CLAUDE_CODE_GIT_BASH_PATH` if set, else `bash` from `PATH`, else the
  platform shell. There is no config key for it. Under bash, exit 126 or 127 counts as "could
  not start" (an error, not a failure).
- **Globs** are matched against the whole repo-relative path, case-sensitively. `*` and `?` do
  not cross `/`; `**/` is zero or more whole directories; any other `**` matches anything.
  There is no negation and there are no character classes, and a pattern without `/` matches
  only a file in the repo root. `src/*.java` matches `src/A.java` but not `src/a/B.java`;
  `**/pom.xml` matches `pom.xml` and `a/b/pom.xml`.
- **Protected paths.** `.claude/guardrails.json` is always protected, listed or not. Any other
  protected file is allowed only when the approved design doc lists that exact path (not a
  glob) for the chunk; `/wf-build` shows every such authorization before the first dispatch.
  A path that also matches `shrinkOnlyPaths` is exempt from `protectedPaths`.
- **Existing tests.** To let a chunk change them, its row in the Chunks table names the exact
  path and says `may change existing tests` in the Change cell. The rule judges lines, not meaning:
  an added `@Disabled` passes, so ban that with a check, such as an ArchUnit rule.
- **Scope.** Every changed file must be listed for the chunk in the doc's Chunks table
  (full repo-relative paths in backticks, test files included), or the run fails with a scope
  failure. Shrink-only files are exempt. Files under `.claude/workflow/` and
  `.claude/worktrees/` are never judged.

**The script** is `phiwer/scripts/run-guardrails.py` (stdlib Python). The implementer and `/wf-build` run it for
you; you can also run it by hand from the repo root. It never edits, reverts, stages or commits
anything; it only records a pass for the commit gate. It reads the config and the design doc from
commits, never from the working tree, so an implementer cannot change its own verdict. The config
path is fixed; there is no `--config` option.

```
python3 run-guardrails.py --doc <doc> --chunk <n|all> --base <sha> --attempt <k> --report <path>
python3 run-guardrails.py --change --base <sha> [--allow <path>]... --report <path>
python3 run-guardrails.py --all --report <path>
python3 run-guardrails.py --preflight --doc <doc> --report <path>
```

| Option | Used in | Meaning |
|--------|---------|---------|
| `--chunk <n\|all>` | chunk mode | Judge the uncommitted change against chunk `n`'s rows, or every chunk's rows for `all` (review fixes), then run the checks. |
| `--change` | change mode | For a change outside a chunk, such as a small ticket without a design doc: judge protected files and existing tests in the uncommitted change, then run the checks. |
| `--allow <path>` | change | A protected file or existing test that you let this change touch. Can be repeated. |
| `--all` | `--all` mode | Run only the checks, for the end of the build. Config read from `HEAD`. |
| `--preflight` | preflight mode | Judge nothing and run no check: validate the config and the Chunks table, list the protected paths the doc authorizes, bare file names that look like abbreviated paths, and files already changed. |
| `--doc <path>` | chunk, preflight | The design doc. Required in both; not allowed with `--all`. |
| `--base <sha>` | chunk, change | `HEAD` as recorded before the change was made. The config and doc are read from this commit, and a `HEAD` that has moved since fails as an unexpected commit. |
| `--attempt <k>` | chunk | Integer ≥ 1, copied into the report. |
| `--report <path>` | all modes | Where the JSON report is written. Always required; an existing file there is deleted at start. |

Exit codes: `0` pass, `1` at least one guardrail failed (a check timeout included), `2` no
verdict (missing or invalid config, bad Chunks table, git error, a check that could not
start or that changed the tree, interrupted). Stdout is a summary of at most 30 lines; the
details are in the report. The full rules are in `phiwer/references/guardrails.md`.

**In `/wf-build`.** First a preflight run
checks the config and the Chunks table, and shows which protected files and existing tests
the doc allows the build to change. Then the implementer of each chunk runs the checks itself:

- **Pass:** it commits the chunk, with the line `Workflow: <TICKET> chunk <n>` in the message. `/wf-build` ticks the
  chunk with the attempts it took, e.g. `(attempts: 2)`.
- **Fail:** it repairs what the report names and runs them again, up to `maxAttempts` runs (default 3).
- **Anything else** (the last run failed, a protected file has to change, or the script could give no
  verdict): it commits nothing, and the build asks you.

Without guardrails, the implementer runs the project's tests instead, with the same limit of 3. It never edits the design
doc: deviations and gaps are lines in its commit message, and the build session copies them into the doc. At the end of
the build the checks run once more, next to the test commands in `CLAUDE.md`.

**The commit gate.** A hook of the plugin runs before each git command of Claude. In a repo with guardrails
in `HEAD`, it refuses a `git commit` unless the files are exactly the ones that passed the last run, also in
a subagent and after you resume a session. Your own commits outside Claude are not affected.

- **The pass has to fit the message.** A commit with the line `Workflow: <TICKET> chunk <n>` needs a pass for that chunk, and one
  with `Workflow: <TICKET> fix` (a review fix) a pass with `--chunk all`. A message that the gate can't read, or that git copies from
  another commit (`-C`), is refused.
- **No pass needed:** the files under `specDir` and the `roadmapFile`, when only those have changed or when the
  commit names only those, unless the config protects them. Also the commit that ends a merge.
- **You are asked** at the commit when it changes a protected file or an existing test, also when the design doc
  or `--allow` permits that.
- **Changing `.claude/guardrails.json`:** commit it yourself, outside Claude; no run passes with it. If the file in
  `HEAD` is invalid, every commit of Claude is refused, except during a merge, until you repair it.
- **`python3` or the script is missing**, for example after a plugin update in a running session: every git command
  of Claude is refused, in every repo, and the message names the missing file. Restart the session, or
  disable the plugin.

**Rule coverage.** A check names the rules it enforces in `rules`: ADR paths matched by
`ruleFiles`, or ids of prose rules in `CLAUDE.md` and `.claude/rules/*.md`, written as a
bracketed id at the start of a list item (`- [ARCH-3] Aggregates reference other aggregates by
id only.`; ticket tags stay in parentheses). `/wf-close` runs
`phiwer/scripts/check-rule-coverage.py` and shows which rules are still prose only, as
candidates for a check. The code-reviewer still judges every rule.

```
python3 check-rule-coverage.py --rules CLAUDE.md '.claude/rules/*.md' --config .claude/guardrails.json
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
- The commit gate sees only `git commit` itself, not a commit that another command makes: `git merge`,
  `git rebase`, a script, `bash -c "git commit"` or a git alias. It does not look at pushes, and
  `claude --bare` runs no hooks.
- A commit of only a part of the files that passed, or of an older staged version, goes on. The checks at the
  end of the build and CI judge the result.
- The script sees only what `git status` shows. A file hidden from it (`git update-index
  --skip-worktree`, a new `.gitignore` entry, `.git/info/exclude`) is not judged.
- Growing a shrink-only baseline is a human edit.

So your **CI** stays the authority for merged code: have it run the same check commands, and
protect the same paths there (for example with CODEOWNERS).

### Jira

Optional. `/wf-init` asks whether to use Jira and, on yes, finds the Jira MCP server your project uses,
asks for the site URL, project key and issue type, maps each operation to one of the server's
tools, asks whether you want the two offers below, and verifies the project with a read-only
lookup. Nothing is enabled until that check passes. The result is a `jira` block in `project-config.json`:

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

`cloudId` and `boardUrl` are optional, and so are the tools `createIssue` and `updateIssue`: without one, its offer is
not made. `statuses` maps the two workflow states to your Jira status names (for example
`"inReview": "Code Review"`); on a mismatch the skill asks once and saves the answer there.
When you run `/wf-init` again, it offers the present values first and keeps `statuses` and `boardUrl`. It removes the
block only after you confirm. `/wf-init` also adds an `mcp__<server>` allow rule to
`.claude/settings.local.json` so the Jira tools do not prompt on every call. With `jira` absent
or `enabled: false`, every skill behaves as before.

The flow, with the Jira key as the ticket ID:

| Phase | In Jira |
|---|---|
| `/wf-design` | Reads the ticket, shows its title and moves it to In Progress. Without an ID, it offers to create a ticket. After your approval, it offers a better title or description if the ticket needs one. |
| `/wf-build` | Nothing. |
| `/wf-close` | Posts the only comment: what was delivered, whether the criteria hold, and the pull request. Then moves the ticket to In Review, unless you chose not to open a pull request yet. |

The comment has at most 60 words, for people who watch the ticket. Nothing is created or changed without your yes.
A small ticket gets its comment and its move to In Review from `/wf-design`, since no `/wf-close` runs for it.

Each session looks for the ticket itself. If the ID is no Jira key, or Jira has no such ticket, it says so in one line
and goes on without Jira. When a call fails, the skill shows the error and asks whether to retry or to go on without
that update; its last message names what was left out. Only the session itself calls Jira; subagents never do. The
shared rules live in `phiwer/references/jira.md`.

### A second model with agy

Optional, and off unless you turn it on. Read-only roles can run on Google's Antigravity CLI (`agy`), for
example to have a second model review next to Claude. Add to `.claude/workflow/project-config.json`, which is
yours alone and not committed:

```json
"agy": {
  "roles": {"code-reviewer": "alongside", "critic": "alongside"}
}
```

| Key | Meaning |
|---|---|
| `roles` | `code-reviewer`, `critic`, `goldfish` or `researcher`, each `alongside` (both models) or `instead` (only `agy`, with Claude as the fallback) |
| `model`, `effort` | Optional, passed to `agy`. `agy models` lists the models. |

Sign in once by starting `agy`. It runs in a temporary checkout with file writes and commands denied. If it
fails, Claude's review goes on without it. It sends code and specs to Google, so check that your
organization allows that. Remove the block to turn it off.

### Specs

A spec is the design doc `/wf-design` writes. Specs are grouped by ticket prefix, so each
team's specs share a folder, and the token ledger is one file per ticket:

```
docs/specs/
  token-ledger/
    TRA-1544.csv
  tra/
    tra-1544-schedule-without-file-proxy.md
    tra-1544-assets/          (only when the ticket had images)
  been/
    been-7192-retrigger-order-events.md
```

`/wf-design` commits the spec when you approve it, and as a draft when planning goes on in another
session. It asks before it commits on the default branch. It pushes only if you say yes to a draft pull request for the
design. It always asks for that right after the approved design is committed, and `/wf-build` asks again at its start if none is
open. To let others comment before you approve, ask for the pull request earlier. Specs are committed, so developers can review them and later sessions can read why the code is
the way it is: a commit's ticket prefix leads straight to its spec. `/wf-design` reads earlier
specs for the area it is changing and lists them after `Earlier specs:` in Interfaces and details.

**Archive.** `/wf-close` moves a finished spec to `docs/specs/archive/<prefix>/`, so what is outside the
archive is still open. It corrects the links to it, and a ticket does not close until As-built and the
retrospective are filled in and the move has worked. Links from other branches and from outside the repo can't
be corrected; search for the ticket ID there. To archive the specs that were finished before 5.6.0, once:
`python3 phiwer/scripts/archive-spec.py --all --spec-dir docs/specs`

A spec's `status` says whether it still holds: `built` specs are history (As-built overrides the rest, and
the code wins when they disagree), and when a later ticket replaces one, `/wf-close` of that
ticket sets it to `superseded` with `superseded-by: <TICKET>`. A ticket that changes part of
an earlier spec adds a "Changed by" line to its As-built instead.

### AGENTS.md, CLAUDE.md and ADRs

Keep shared rules in `AGENTS.md`, and start `CLAUDE.md` with the line `@AGENTS.md`. `/wf-close` then writes rules
to `AGENTS.md`. It proposes a rule only for a mistake that was made before, and a lint rule or test instead of
text where one can catch it.

`check-docs.py` checks these files. When they pass, `/wf-init` proposes it as a guardrail check and copies it to
`.claude/checks/`; when they don't, it says what to repair and how to add the check by hand. Run the same command in CI:

```bash
python3 .claude/checks/check-docs.py --adr-dir docs/adr --spec-dir docs/specs
```

It fails when `AGENTS.md` or `CLAUDE.md` has more than 200 lines (`--max-lines`) or a link to a missing file, when
`CLAUDE.md` does not import `AGENTS.md`, when a finished spec is not archived, and when a spec or an ADR has a problem
in its structure:

- **Frontmatter.** Both kinds have `title`, `status` and, when superseded, `superseded-by`; a spec also has `ticket` and `tier`, and an
  ADR `updated`. `unread` in a spec is optional: the parts that no reviewer read before the approval. The status is written in lower case: `draft`, `approved`, `built` or `superseded` for a spec,
  `proposed`, `accepted`, `rejected`, `deprecated` or `superseded` for an ADR. An ADR's status in a list or a
  `## Status` section does not count.
- **Sections.** Those of a spec are under [Config](#config). An ADR has Context, Decision, Alternatives and Consequences, in
  that order. Unknown sections, a wrong order and a section that is there twice fail at any status; missing and
  empty ones fail unless the status is `draft` or `proposed`, or `superseded` for a spec. Open questions and Gates fail in
  an `approved` or `built` spec. A `built` one needs text in As-built, and a `### Retrospective` in it.
- **Older files.** With `structure: legacy` in the frontmatter, the sections are not checked, only the status, the rule of an
  ADR, and the ticket and place of a spec. A spec may have it only when it is `built` or `superseded`, and `/wf-close`
  refuses it in a `built` spec that it archives.

An accepted ADR without a `**Rule:**` line is a warning, or a failure with `--require-rule`. The
[ADR template](phiwer/skills/wf-design/references/adr-template.md) has that line; `/wf-design` shows it when
it lists the ADRs.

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
wrote and prints one `/phiwer:wf-design` line per task. A discovery may also conclude without
tasks when the idea is dropped. Its token usage goes to
`{specDir}/token-ledger/discovery-<slug>.csv`.

### Worktrees

With `worktreesEnabled: true`, `/wf-design` enters a native worktree (`EnterWorktree`) for the
ticket before creating the doc, so the doc is born on the feature branch; `/wf-build` and
`/wf-close` find the doc in whichever worktree has the newest commits of the ticket, and enter that one. So several
tickets can be in flight at once. `/wf-close` offers to remove the worktree.

---

## Token usage

Each session (design, build, close, and any resumed `-s2`, `-s3` sessions) records its token
usage — main session **plus every subagent it spawned** — into a temporary file in
`.claude/workflow/`, which `/wf-close` deletes, and a row in `{specDir}/token-ledger/{TICKET}.csv`. Next to that `scope=phase` row, the ledger gets one
`main` row per model and effort the session ran on and one `subagent` row per agent type,
model and effort (dispatch count, outcomes, tokens by type), so models can be compared per
role. `/wf-close` shows an all-phases total and writes a final `ALL_PHASES_TOTAL`
ledger row. The ledger is one file per ticket so that branches working on different tickets
never edit the same file; read it all by globbing the directory. Versions before 2.10 kept a
single `{specDir}/TOKEN_LEDGER.csv`, which is no longer written; convert it with
`record-token-usage.py --mode split --ledger {specDir}/TOKEN_LEDGER.csv --ledger-dir
{specDir}/token-ledger` and delete it. Commit the ledger: it is the only durable, cross-feature record
of what each ticket cost and who ran it. Best-effort: if the helper
(`scripts/record-token-usage.py`) is missing, the session proceeds without recording.

A session that runs several phases counts each response once, for the first phase that recorded it.
Before 5.1.0 every phase counted the whole session again, so older ledgers are too high for tickets
whose phases shared a session.

## Session cost & hygiene

Design and build run in separate sessions, and implementers check and commit their own chunks, so neither session pays
for the diffs of chunks and the output of their tests. Two habits handle the rest, because **cache-read on a large accumulated context is the
dominant cost driver** (far more than generation):

- **Start a fresh session when a build gets long.** `/wf-build` suggests this every 3–4
  chunks; it resumes from the doc and the commits.
- **`/clear` between unrelated ad-hoc tasks**, so you're not re-reading the previous task's
  transcript.

Run `/usage` to see this directly.
