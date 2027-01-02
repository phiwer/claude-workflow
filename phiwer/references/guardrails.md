# Guardrails reference

Shared by `/wf-init`, `/wf-build` and `/wf-close`. A **guardrail** is a deterministic check with a
pass or fail result, run by `phiwer/scripts/run-guardrails.py`. The **commit gate** is the hook that
refuses a commit without a pass (below); it is not one of the seven planning gates. The same working tree, config and check output always get the same
verdict.

## When guardrails are active

Exactly when `.claude/guardrails.json` exists in `HEAD`:
`git cat-file -e HEAD:.claude/guardrails.json` succeeds (in the worktree when there is one). No
committed file means no guardrails, and every skill behaves exactly as without this feature. A
newly written config takes effect once it is committed. Skills read this file only when
guardrails are active.

## The commit gate

The plugin's hook (`phiwer/hooks/hooks.json`) starts `phiwer/scripts/commit_gate.py` before each git
command of Claude, also in a subagent and after a session is resumed. The gate judges no file itself: it
compares the files with the last pass, and asks git what the commit would hold. Commits that the developer
makes outside Claude never reach it.

- **The form.** The gate reads a commit in one form only, in a command of its own:
  ```
  [cd <folder> &&] [git add <paths> && …] git commit [-q] (-m '<text>' | -F <file>) [-- <paths>]
  ```
  - `git add` can have `-A`, `--all`, `-u`, `--update` and `--`, and can occur more than once.
  - `-m` can be repeated, and `-qm` is accepted too. The text can have several lines. `-F` reads a file that exists before the command
    runs. The message can also be a heredoc with quotes around its word, which ends the command:
    `git commit -F - <<'EOF'`.
  - Every word is literal. A variable, `$(…)`, a backtick, `$'…'`, `*`, `~`, `{a,b}` or a backslash outside quotes is refused
    (a backslash at the end of a line, between two words, is fine). In a message, `'costs $5'` and `"costs \$5"` are fine.
- **Everything that passed is in it.** A pass is about all changed files together, so the commit has to take every one that
  needs a pass, as it is on disk; with a `Workflow:` line that is every changed file, the free ones too. A passed change can't be split over two commits, and a stray new file blocks the commit.
- **The record.** A pass in chunk mode or `--change` mode records two digests in the git folder of the worktree, each of `HEAD` and
  of changed files: `state` of those that are not free (`null` when there are none), and `all` of every one. A commit with a
  `Workflow:` line is compared with `all`, any other with `state`. The next run in one of those modes removes the record first,
  and there is none when nothing changed. A changed file, a new file or a new commit after the pass makes it invalid, but for
  `state` a free file does not count; `git add` never does. A pass in chunk mode also records what it was for: the ticket in the
  doc's frontmatter, and the chunk or `all`. A record from before 7.10.0 has no `all` and fits no `Workflow:` line.
- **The message.** A line `Workflow: <ID> chunk <n>` in the message needs the pass of that ticket and that
  chunk, and a line `Workflow: <ID> fix` one of that ticket with `--chunk all`. Each such line must fit. No file is free in such
  a commit, so one of only a spec or the roadmap needs the pass too. A commit
  without such a line can have any pass, but its chunk does not count as done.
- **Free paths** need no pass in a commit without a `Workflow:` line: the files that match `freePaths` in the config of `HEAD`,
  by default only `docs/specs/**`. The list replaces the default, and `[]` frees nothing. `specDir` and `roadmapFile` in
  `project-config.json` free nothing. `.claude/guardrails.json`, and a file that matches `protectedPaths`, `shrinkOnlyPaths` or
  `growOnlyPaths`, is never free.
- **Goes on:** a commit while a merge is in progress, in any form. In the form, without a `Workflow:` line: a commit that names only
  free paths after `--` (whatever else has changed), a commit when only free files have changed, and a commit of all the files
  that passed, where free files may be left out. With the line: a commit of every changed file, when the message fits the pass.
- **Asks the user:** when the pass covers a changed protected file or a changed or removed line of an
  existing test, also when the doc or `--allow` permitted it. When nobody can answer, it is refused.
- **Refused:** everything else, with what to do in the message.
  - **Another form:** any other option, such as `-a`, `--amend`, `--no-verify`, `-C` or `--trailer`, `git add -f` or `--chmod`,
    `git -C <folder> commit`, an assignment or another command before the commit, anything after it
    (`git commit … && git log`), and `;` or a new line in place of `&&`. This holds when the session's folder, or one that the command
    names, has guardrails, so also for a commit in a repo without them, from a session in one that has them.
  - **No commit at all:** a command that only mentions `git … commit`, when it also has a heredoc, `$`, a backtick, a backslash or
    a bracket. Run its git part in a command of its own.
  - **A part:** a commit that leaves out a file that needs a pass, or takes it in an older staged version. The message
    names the files. Add them too; if one does not belong in the commit, ask the user.
  - **A `Workflow:` line** when nothing changed, or without the pass of what it names over every changed file.
  - **Temp folders:** a commit that takes a new, changed or deleted file under `.claude/workflow/` or `.claude/worktrees/`, which no
    run judges. This holds after a pass and for a free path too. Leave it out of `git add`, or unstage it with
    `git restore --staged -- <paths>`. Only the user commits such a file or its removal, outside Claude.
  - **Git can't make the commit**, for example because its `git add` fails, or the git calls take over 50 seconds together.

  Never work around a refusal: run what the message says, or ask the user.
- **The config itself:** no run passes while `.claude/guardrails.json` is changed, so only the user can
  commit it, outside Claude. While the one in `HEAD` is invalid, every commit of Claude is refused, except
  during a merge.

## Limits

- **A commit during a merge** goes on unjudged, so it can also change the config, and with it `freePaths`.
- **Commits that another command makes** are not seen: `git merge`, `git rebase`, a script, `bash -c "git commit"`, `sh -c`, `eval`
  or a git alias. Nor are pushes, and `claude --bare` runs no hooks.
- **Words that the shell builds** hide a commit: `git $ARGS`, `$2git commit`, `{git,commit}`.
- **A folder that the gate can't read** hides one too, from a session in a folder without guardrails: `cd "$DIR" && git commit …`.
- **How the gate starts.** `hooks.json` starts it for `Bash(git *)` and, for a path such as `/usr/bin/git`, `Bash(*/git *)`. Before
  Claude Code 2.1.295, a gate that cannot start, for example without `python3`, lets the commit go on.
- **A `pre-commit` hook** of the project that changes files runs after the gate, so those changes are not checked.
- **File modes.** With `core.fileMode=false`, a file mode staged by hand (`git update-index --chmod`) is committed although it is
  not on disk and the pass did not cover it; with `core.fileMode=true` the gate refuses it.
- **Hidden files.** The script sees only what `git status` shows: an implementer can hide a file from it
  (`git update-index --skip-worktree`, a new `.gitignore` entry, `.git/info/exclude`).
- **A shrink-only baseline** can't grow in a run that passes. Only the user adds to one, outside Claude.

So the project's CI, running the same check commands and protecting the same paths (for example with CODEOWNERS), stays the
authority for merged code.

## Config: `.claude/guardrails.json`

Committed and shared with the team; machine-local `project-config.json` is not used for this.
The path is fixed (the script has no `--config` argument). How `/wf-init` chooses the checks and paths of a new file is in
`guardrails-setup.md`.

```json
{
  "version": 1,
  "maxAttempts": 3,
  "checks": [
    {"id": "compile", "run": "./gradlew -q compileJava compileTestJava", "timeoutSec": 300},
    {"id": "architecture", "run": "./gradlew -q :architecture-tests:test", "timeoutSec": 600,
     "rules": ["docs/adr/0012-aggregate-references.md", "ARCH-3"]},
    {"id": "tests", "run": "./gradlew -q test", "timeoutSec": 1200}
  ],
  "ruleFiles": ["docs/adr/*.md"],
  "protectedPaths": ["CLAUDE.md", "AGENTS.md", ".claude/rules/**", ".claude/checks/**", "docs/adr/**",
                     "architecture-tests/**"],
  "shrinkOnlyPaths": ["architecture-tests/archunit_store/**"],
  "growOnlyPaths": ["**/src/test/**"],
  "freePaths": ["docs/specs/**", "ROADMAP.md"]
}
```

| Key | Required | Type and rule | Default |
|-----|----------|---------------|---------|
| `version` | yes | the integer `1` | |
| `checks` | yes | list, may be empty; each item an object | |
| `checks[].id` | yes | non-empty string, unique within the file | |
| `checks[].run` | yes | non-empty string | |
| `checks[].timeoutSec` | no | number > 0 | `600` |
| `checks[].rules` | no | list of strings: rule ids or rule-file paths this check enforces | `[]` |
| `maxAttempts` | no | integer ≥ 1; how many runs of one implementer may fail before it stops and asks. A new implementer counts from 1 again | `3` |
| `protectedPaths` | no | list of globs the implementer may not change | `[]` |
| `shrinkOnlyPaths` | no | list of globs from which lines may be removed but none added | `[]` |
| `growOnlyPaths` | no | list of globs (tests) where files and lines may be added, but no existing line changed or removed | `[]` |
| `freePaths` | no | list of globs; files that Claude may commit without a pass, such as the specs and the roadmap ("Free paths" above) | `["docs/specs/**"]` |
| `ruleFiles` | no | list of globs; each matched file (an ADR) is one rule | `[]` |

Anything else is an invalid config (script exit 2). Unknown keys are ignored.

- **Checks** run in the listed order, cheapest first, from the repo (or worktree) root. The first
  failing check ends the run. Exit 0 passes.
- **Shell.** Each `run` is executed as `<bash> -c "<run>"`, where `<bash>` is
  `CLAUDE_CODE_GIT_BASH_PATH` if set, else `bash` on `PATH`, else the platform shell. The
  report's `shell` field names the one used (`"platform"` for the last). With a bash shell,
  exit 126 or 127 means the command could not start: a script error, not a failure.
- **Globs** (one matcher for `protectedPaths`, `shrinkOnlyPaths`, `growOnlyPaths`, `freePaths`, `ruleFiles` and File cells):
  matched against the whole `/`-separated repo-relative path, anchored, case-sensitive;
  backslashes become `/`. `**/` is zero or more whole directories, any other `**` is any
  characters including `/`, `*` is any characters except `/`, `?` is one character except `/`,
  everything else is literal. A pattern without `/` matches only a file in the repo root.
  `src/**` matches `src/A.java` and `src/a/B.java`; `**/pom.xml` matches `pom.xml` and
  `a/b/pom.xml`; `CLAUDE.md` does not match `docs/CLAUDE.md`.
- **Read from a commit**, never from the working tree: at `--base` in chunk mode, at `HEAD` in
  `--all`, preflight and the commit gate. An implementer can neither edit nor delete it to change its verdict.
- **Fixed rules.** `.claude/guardrails.json` is always protected and can never be authorized. A
  path matching `shrinkOnlyPaths` is exempt from `protectedPaths` and from scope, but still
  judged as shrink-only. Paths under `.claude/workflow/` and `.claude/worktrees/` are ignored, and
  the commit gate refuses a commit that takes one.
- **Authorized protected paths.** The approved doc is the maintainer's authorization: a changed
  protected file is allowed when a File cell of the requested chunk holds that exact path as a
  literal backticked token (no `*` or `?`). A glob token never authorizes. Preflight lists every
  such authorization so the user sees it.

- **Existing tests.** A file matching `growOnlyPaths` may gain lines. Changing or removing a line that
  was there at the base, or deleting or renaming the file, fails. The approved doc can allow it: a row
  of the requested chunk that names the exact path and has the words `may change existing tests` in
  its Change cell. A glob never allows it. It judges lines, not meaning: an added `@Disabled` passes,
  so ban that with a check of its own. A file that is also shrink-only is judged as shrink-only.

## The script: `run-guardrails.py`

Stdlib only; never edits, reverts, stages or commits. It records a pass for the commit gate. Always started from the repo (or worktree)
root. It deletes any file at `--report` at start, so a stale report is never read as this run's. A `--report` path in the
repo that `git status` would show is refused, and nothing is deleted: the report would change the tree that it is about.
`.claude/workflow/` and `.claude/worktrees/` are never judged, so a path there is always taken.

```
python3 run-guardrails.py --doc <doc> --chunk <n|all> --base <sha> --attempt <k> --report <path>
python3 run-guardrails.py --change --base <sha> [--allow <path>]... --report <path>
python3 run-guardrails.py --all --report <path>
python3 run-guardrails.py --preflight --doc <doc> --report <path>
```

- **Chunk mode** (`--chunk <n>`, or `--chunk all` to scope by every chunk's rows, used for
  review fixes). In this fixed order:
  1. `HEAD` must equal `--base`, else `unexpected-commit` and nothing else runs.
  2. Changed files: `git status` (tracked changes against `HEAD`, staged or not, plus untracked
     non-ignored files). A rename counts as both paths, a copy as the new path; an unmerged path
     is a script error.
  3. The doc itself changed: `doc-edited`. The doc is then left out of steps 4–6.
  4. `protected`: a changed protected file that is not shrink-only and not authorized.
  5. `shrink-only`: an untracked file, a binary change, or any added line in a shrink-only file.
     Deleting one passes. `grow-only`: a removed or changed line, a binary change, or a deleted or
     renamed file in a grow-only file, unless the doc allows it. A last line that only gets its missing
     newline is not a changed line.
  6. `scope`: a changed file that matches no File-cell token of the chunk.
  7. Only if 3–6 found nothing: the checks.
  8. After the checks, the tree must be unchanged apart from shrink-only files (which are judged
     again as in step 5). A check that wrote into the tree is a script error
     (`check-changed-tree`); the maintainer fixes the check or its gitignore.
- **`--change` mode**: for a change outside a chunk: a small ticket, which has no design doc, what is
  committed before the first chunk, and the rule changes of a close. Never for a chunk or a review fix,
  since it judges no scope. Steps 1, 2, 4, 5, 7 and 8. A protected file or an existing test may change only when `--allow` names its exact path, which
  the user decides. The config itself can't be allowed.
- **`--all` mode**: steps 7 and 8 only, at the end of the build.
- **Preflight mode**: validates config and table, judges nothing, runs no check. Reports
  `authorizedProtected` (`{chunk, path}` literal tokens matching `protectedPaths`),
  `authorizedRewrites` (grow-only files whose existing lines the doc lets a chunk change), `warnings`
  (`{chunk, path}` tokens with no `/`, no glob character and no such file in the repo root:
  usually an abbreviated path) and `dirtyFiles` (step 2's list).

**The Chunks table** is read from the commit (`--base`, or `HEAD` in preflight): the
first Markdown table after `## Chunks` whose header starts with `Chunk | File`. Every
Chunk cell must be one integer; every File cell must hold at least one backticked token, each a
full repo-relative path or glob (not empty, not starting with `/`, no backslash, whitespace or
`..` segment, not `.claude/guardrails.json`). A broken table, or `--chunk <n>` with no rows, is
exit 2. A bare name like `frontend.md` means a root file and produces scope failures.

**Exit codes.** `0` pass. `1` at least one guardrail failed (a check timeout included). `2` no
verdict: invalid or missing config, not a git repository, a git call failing, unmerged paths, a changed
file whose name is not UTF-8 (not in `--all` mode) or that cannot be read, a
table error, a check that could not start (bash only), a check that changed the tree, or
`interrupted` (SIGTERM / SIGINT; the running check's process group is killed). An argument
error, a refused `--report` path included, is exit 2 with no report.

**Report.** JSON at `--report`, written for every exit code (if it cannot be written the exit
code stands). `result` is `pass`, `fail` or `error`. Chunk mode carries `doc`, `chunk`,
`attempt`, `base`, `shell`, `changedFiles`, `authorizedProtected`, `failures` and `checksRun`.
Failure kinds: `unexpected-commit` (`head`), `doc-edited`, `protected`, `scope` (`path`),
`shrink-only` (`path`, `addedLines`, `null` for binary), `grow-only` (`path`, `removedLines`,
`deleted`), `check` (`id`, `exit`, `timedOut`,
`outputTail`: the last 150 lines, at most 12 000 characters). An error report has `error`, and
for `check-changed-tree` also `changedByChecks` and `checksRun`. Only `seconds` varies between
runs on the same tree.

**Stdout** is at most 30 lines: `guardrails: PASS|FAIL|ERROR (chunk n, attempt k)` (or `(all)`,
`(preflight)`), up to 15 path-failure lines, the failing check with the tail of its output, and
`report: <path>` last.

## In a build

The implementer runs the script in chunk mode for its chunk, or with `--chunk all` for review fixes. It repairs
what fails, up to `maxAttempts` runs, and commits after the pass; how is in `phiwer/agents/implementer.md`. `/wf-build`
runs the preflight before the first chunk and lets a subagent run `--all` at the end. What it has to know is in
`guardrails-build.md`.

## Rule ids and coverage

- **Rule files** (ADRs) matched by `ruleFiles` are rules; the id is the repo-relative path. An ADR
  whose status (MADR frontmatter `status:`, the first line under `## Status`, or a `Status:`
  line) starts with `superseded`, `deprecated`, `rejected`, `obsolete` or `withdrawn` is inactive.
- **Prose rules** in `CLAUDE.md` and `.claude/rules/*.md` that are meant to be enforced start their
  list item with a bracketed id: `- [ARCH-3] Aggregates reference other aggregates by id only.`
  Pattern `[A-Z][A-Z0-9]*-\d+`. Ticket tags stay in parentheses, `(TRA-1475)`, so they never
  collide.
- A check names what it enforces in `rules`: an entry with `/` is a rule-file path, anything else
  a bracketed id. `phiwer/scripts/check-rule-coverage.py` (run by `/wf-close`) prints which rules
  have a check behind them and which are prose only. A check usually enforces part of a rule, so
  reviewers keep judging every rule.
