# Guardrails reference

Shared by `/wf-init` and the close session of `factory close`. A **guardrail** is a deterministic check with a pass or fail
result, run by `phiwer/scripts/run-guardrails.py`. (The word "gate" stays reserved for the six
planning gates.) The same working tree, config, scope file and check output always get the same
verdict.

The caller of the script is the factory (a separate install). `factory build` runs it on every chunk
before it commits, and on the whole build at the end, each time without the checks that passed on the same
files (see [In a build](#in-a-build)); `factory close` runs it again when the branch has changed since. The factory writes a scope file before each run, from the approved spec. How often a
failing chunk is tried again, and when a build is parked, is the factory's business and described in its
README.

## When guardrails are active

Exactly when `.factory/guardrails.json` exists in `HEAD`:
`git cat-file -e HEAD:.factory/guardrails.json` succeeds. The factory needs the file: `factory check`,
`approve` and `build` refuse while it is not in `HEAD`. A project without check commands commits
`{"version": 1, "checks": []}`. A newly written config takes effect once it is committed. `/wf-init` offers
to write it: it proposes checks from the root's `AGENTS.md`, or its `CLAUDE.md` where there is no `AGENTS.md`, and never
overwrites an existing file. Or write it by
hand from the example below.

**Stated limit.** The script sees only what `git status` shows: a builder can hide a file from it
(`git update-index --skip-worktree`, a new `.gitignore` entry, `.git/info/exclude`). The project's
CI, running the same check commands and protecting the same paths (for example with CODEOWNERS), stays
the authority for merged code.

## Config: `.factory/guardrails.json`

Committed and shared with the team; machine-local `project-config.json` is not used for this.
The path is fixed (the script has no `--config` argument).

```json
{
  "version": 1,
  "maxAttempts": 3,
  "checks": [
    {"id": "compile", "run": "./gradlew -q compileJava compileTestJava", "timeoutSec": 300},
    {"id": "architecture", "run": "./gradlew -q :architecture-tests:test", "timeoutSec": 600,
     "rules": ["docs/adr/0012-aggregate-references.md", "ARCH-3"]},
    {"id": "tests", "run": "./gradlew -q test", "timeoutSec": 1200},
    {"id": "frontend-tests", "run": "npm --prefix frontend test", "timeoutSec": 600,
     "paths": ["frontend/**"]}
  ],
  "ruleFiles": ["docs/adr/*.md"],
  "protectedPaths": ["docs/adr/**", "architecture-tests/**"],
  "shrinkOnlyPaths": ["architecture-tests/archunit_store/**"],
  "testPaths": ["**/src/test/**"]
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
| `checks[].paths` | no | non-empty list of non-empty strings: globs for the files this check depends on; read by the script, used by the factory (see [In a build](#in-a-build)) | none |
| `maxAttempts` | no | integer ≥ 1; attempts per chunk, the first one included | `3` |
| `protectedPaths` | no | list of globs the builder may not change; the rule files are added to it (see Fixed rules) | the rule files only |
| `shrinkOnlyPaths` | no | list of globs from which lines may be removed but none added | `[]` |
| `ruleFiles` | no | list of globs; each matched file (an ADR) is one rule | `[]` |
| `testPaths` | no | list of globs: the test files; read by the script, used by the factory (see below) | `[]` |

Anything else is an invalid config (script exit 2). Unknown keys are ignored.

- **Checks** run in the listed order, cheapest first, from the repo (or worktree) root. The first
  failing check ends the run (but see `--all` with a scope file below). Exit 0 passes.
- **Shell.** Each `run` is executed as `<bash> -c "<run>"`, where `<bash>` is
  `CLAUDE_CODE_GIT_BASH_PATH` if set, else `bash` on `PATH`, else the platform shell. On Windows
  it is `CLAUDE_CODE_GIT_BASH_PATH`, else the bash of Git for Windows, else `cmd`; `PATH` is not
  asked there, since a plain `bash` may be WSL's. The
  report's `shell` field names the one used (`"platform"` for the last). With a bash shell,
  exit 126 or 127 means the command could not start: a script error, not a failure.
- **Globs** (one matcher for `protectedPaths`, `shrinkOnlyPaths`, `ruleFiles`, `testPaths` and the scope
  file):
  matched against the whole `/`-separated repo-relative path, anchored, case-sensitive;
  backslashes become `/`. `**/` is zero or more whole directories, any other `**` is any
  characters including `/`, `*` is any characters except `/`, `?` is one character except `/`,
  everything else is literal. There is no negation and there are no character classes. A pattern
  without `/` matches only a file in the repo root. `src/*.java` matches `src/A.java` but not
  `src/a/B.java`; `src/**` matches `src/A.java` and `src/a/B.java`; `**/pom.xml` matches `pom.xml` and
  `a/b/pom.xml`; `CLAUDE.md` does not match `docs/CLAUDE.md`.
- **Read from a commit**, never from the working tree: at `--base` in chunk mode, at `HEAD` in
  `--all`. A builder can neither edit nor delete it to change its verdict.
- **Fixed rules.** `.factory/guardrails.json` is always protected and can never be authorized.
  The rule files, `**/AGENTS.md`, `**/CLAUDE.md` and `**/.claude/**` (every file under a `.claude` folder, such as
  rules, agents and settings), are always protected, whatever
  `protectedPaths` says: the script adds those of these globs that the config does not list after its own.
  Like any protected file, a rule file may change when the chunk names its exact path. A path matching
  `shrinkOnlyPaths` is exempt from `protectedPaths` and from scope, but still judged as shrink-only;
  a rule file never counts as shrink-only, so it is judged by protection and scope alone, and a listed one
  may gain lines. Paths under `.claude/workflow/` and `.claude/worktrees/` are ignored.
- **Scope.** Every changed file, test files included, must be listed for the chunk in the spec, under
  `create`, `change` or `delete`, or the chunk fails with a `scope` failure. Shrink-only files are exempt.
- **Check paths.** The script reads and validates a check's `paths` (a non-empty list of non-empty
  strings, else exit 2), but judges nothing with it and runs the check whatever files changed. The factory
  uses it to leave the check out after a chunk that changed none of its files, see
  [In a build](#in-a-build).
- **Test paths.** The script reads and validates `testPaths` (a list of strings, else exit 2), but
  judges nothing with it. The factory uses it: in the `guardrails` step it proves each new check of a spec
  by running it with the chunk's other files set back to the state before the chunk; a check that still
  passes fails the chunk as `unproven`. Without the key, or with an empty list, there is no proof. How the
  proof works, and what to do when it parks a build, is in the factory's README. List every folder or
  file pattern that holds tests, fixtures and test data, and nothing else: a test file that is not listed
  is set back with the code, and a code file that is listed is not.
- **Authorized protected paths.** The approved spec is the maintainer's authorization: a changed
  protected file is allowed when the chunk's `files` in the scope file hold that exact path (no `*`
  or `?`). A glob never authorizes. `factory approve` shows every such authorization to the person who
  approves.

## The script: `run-guardrails.py`

Stdlib only; never edits, reverts, stages or commits. Always started from the repo (or worktree)
root. It deletes any file at `--report` at start, so a stale report is never read as this run's. The
factory brings its own copy and runs it for you; to run the project's checks by hand, use `--all` from the
repo root.

```
python3 run-guardrails.py --scope <file> --base <sha> --attempt <k> --report <path>
python3 run-guardrails.py --all [--scope <file>] --report <path>
```

- **Chunk mode** (`--scope` without `--all`) judges the uncommitted change of one chunk. In this
  fixed order:
  1. `HEAD` must equal `--base`, else `unexpected-commit` and nothing else runs.
  2. Changed files: `git status` (tracked changes against `HEAD`, staged or not, plus untracked
     non-ignored files). A rename counts as both paths, a copy as the new path; an unmerged path
     is a script error.
  3. The spec itself changed: `doc-edited`. The spec is then left out of steps 4–6.
  4. `protected`: a changed file that is locked, or protected and neither shrink-only nor
     authorized.
  5. `shrink-only`: an untracked file, a binary change, or any added line in a shrink-only file.
     Deleting one passes.
  6. `scope`: a changed file that the chunk does not list, or not with what happened to it; and
     `missing`: a listed `create` or `delete` that did not happen.
  7. Only if 3–6 found nothing: the checks.
  8. After the checks, the tree must be unchanged apart from shrink-only files (which are judged
     again as in step 5). A check that wrote into the tree is a script error
     (`check-changed-tree`); the maintainer fixes the check or its gitignore.
- **`--all` mode**: steps 7 and 8 only, at the end of the build. With `--scope` it runs the project
  checks that the file's `skipChecks` does not name, then the file's `extraChecks`, and does not stop at
  the first failure. It ignores the rest of the file.

**The scope file** says what a chunk may change. The factory writes it just before each run, from the
approved spec; it is not read from a commit. The config still is.

```json
{"version": 1, "doc": "docs/specs/demo/demo-2-slugs.v1.md", "chunk": 2,
 "files": [{"op": "create", "path": "tests/test_slugify.py"}],
 "locked": ["docs/specs/**/*.approval.json"],
 "skipChecks": ["tests"],
 "extraChecks": [{"id": "slug-tests", "run": "python3 -m unittest tests.test_slugify", "timeoutSec": 600}]}
```

Every key is required (with `--all` only `version` and `extraChecks`; `skipChecks` is optional there). `doc` and all paths are
relative to the repo root.

- `doc`: the spec. Changing it is `doc-edited`. The file itself is not read.
- `files`: paths or globs, each with an `op`. A changed file must match an entry whose `op` fits what
  happened to it: `create` (not in the base, exists now), `change` (was and is there) or `delete`
  (was there, is gone). Otherwise it is a `scope` failure. A literal path authorizes a protected
  file, whatever its `op`.
- **`missing`**: a literal `create` or `delete` that did not happen. A file that git ignores does not
  count as created. Globs are never missing, nor is a `change` that was not needed. Like the
  other path failures, it keeps the checks from running.
- `locked`: paths or globs. A changed file that matches is a `protected` failure that nothing can
  authorize, shrink-only files included.
- `skipChecks`: ids of project checks that do not run for this chunk, or in `--all` mode for this run.
- `extraChecks`: run after the project checks. One that cannot start (exit 126 or 127) is an
  ordinary `check` failure; for a project check that stays exit 2.

**Exit codes.** `0` pass. `1` at least one guardrail failed (a check timeout included). `2` no
verdict: invalid or missing config, not a git repository, a git call failing, unmerged paths, a bad
scope file, a project check that could not start (bash only), a check that changed the tree, or
`interrupted` (SIGTERM / SIGINT; the running check's process group is killed). An argument
error is exit 2 with no report.

**Report.** JSON at `--report`, written for every exit code (if it cannot be written the exit
code stands). `result` is `pass`, `fail` or `error`. Chunk mode carries `doc`, `chunk`,
`attempt`, `base`, `shell`, `changedFiles`, `authorizedProtected`, `failures` and `checksRun`.
Failure kinds: `unexpected-commit` (`head`), `doc-edited`, `protected`, `scope` (`path`, and `op`:
what happened to the file), `missing` (`path`, `op`: what should have happened),
`shrink-only` (`path`, `addedLines`, `null` for binary), `check` (`id`, `exit`, `timedOut`,
`outputTail`: the last 150 lines, at most 12 000 characters). An error report has `error`, and
for `check-changed-tree` also `changedByChecks` and `checksRun`. Only `seconds` varies between
runs on the same tree.

**Options.**

| Option | Used in | Meaning |
|--------|---------|---------|
| `--all` | `--all` mode | Run only the checks, for the end of the build. Config read from `HEAD`. |
| `--scope <file>` | both modes | Written by the factory from the approved spec. Without `--all`: judge the uncommitted change against what the file says the chunk may do, then run the checks. With `--all`: leave out the project checks under `skipChecks` and also run the spec's own checks. |
| `--base <sha>` | chunk mode | `HEAD` as recorded before the builder started. The config is read from this commit, and a `HEAD` that has moved since fails as an unexpected commit. |
| `--attempt <k>` | chunk mode | Integer ≥ 1, copied into the report. |
| `--report <path>` | both modes | Where the JSON report is written. Always required. |

**Stdout** is at most 30 lines: `guardrails: PASS|FAIL|ERROR (chunk n, attempt k)` (or `(all)`),
up to 15 path-failure lines, each failing check with the tail of its output, and `report: <path>`
last.

## In a build

Chunks are built one at a time, and the checks run after each attempt:

- **Pass:** the chunk is committed.
- **Fail:** a new builder fixes forward from the failure report, up to `maxAttempts` attempts per chunk
  (default 3). After the last one the chunk is **parked**: nothing is committed, the build stops, and
  the work stays in the tree. `factory status` prints the ways on, see
  [After a stopped build](../../factory/README.md#after-a-stopped-build).
- **Error** (bad config, a check that cannot start or that writes into the tree): the build stops, with
  no retry.

After the last chunk the factory checks the finished code with every check, and `factory close` runs them all
again when the branch was rebased or got more commits after the build. Growing a shrink-only baseline is a
human edit.

**A check that passed is not run again** in a build while its command and the files it checks are the same.
The files are those that git tracks, or that are new and not ignored, with their content and mode; the
ticket's design output is left out. So:

- **Before the first chunk,** a check whose result `factory approve` got on the same files is not run again,
  however long ago that was. The results are in `.factory/runs/checks.json` of the checkout, which git ignores;
  a missing or broken file means that every check runs. A build that goes on after finished or resumed chunks
  runs no checks there anyway.
- **After a chunk,** a check that passed earlier in the build is not run again when no file changed since, or
  when the check has `paths` and no file that matches them changed, was added or was deleted.
- **At the end,** `paths` does not count: every check runs that did not pass on exactly the finished files.
  Normally those are the ones that were left out after the last chunk by their `paths`. Globs that are too
  narrow are found there, and the build fails.

A check that was left out has `, not run again` after its line in the first step; the other steps print
`Not run again, nothing they check has changed:` with their ids, and the build report gives their criteria
the result they had. The proof of new checks always runs its checks, and `factory close` and
`factory check --run-checks` run every check and read no earlier result.

**What is not noticed.** Only the files above are in the comparison. A change to a file that git ignores
(such as `.env`), to installed packages, to Docker images, or to git's history for a check that reads it, does
not make a check run again, within a build or from the approval to the build. Then a check that would now fail
counts as passed until CI runs it.

**`paths` for one part of the repo.** A check that covers only one part of the repo gets `paths`, the globs
of everything it depends on, its build files and config included. For a frontend:

```json
{"id": "frontend-tests", "run": "npm --prefix frontend test", "timeoutSec": 600,
 "paths": ["frontend/**"]}
```

After a chunk that changes only Java code, `frontend-tests` is then not run, and it runs once at the end.

Give a check `paths` only if it neither needs files that another check makes nor makes files that another
check needs. The factory cannot see what a command reads and writes, and the proof of new checks runs checks
on the old code: a `compile` that is left out can leave the proof's old compiled files behind, and a `tests`
that reads them then passes on the wrong code. Without `paths`, a check runs after every chunk that changed
any file.

## Rule ids and coverage

- **Rule files** (ADRs) matched by `ruleFiles` are rules; the id is the repo-relative path. An ADR
  whose status (MADR frontmatter `status:`, the first line under `## Status`, or a `Status:`
  line) starts with `superseded`, `deprecated` or `rejected` is inactive.
- **Prose rules** in `AGENTS.md` (or `CLAUDE.md` where a folder has no `AGENTS.md`) and `.claude/rules/*.md`
  that are meant to be enforced start their list item with a bracketed id: `- [ARCH-3] Aggregates reference other aggregates by id only.`
  Pattern `[A-Z][A-Z0-9]*-\d+`. Ticket tags stay in parentheses, `(TRA-1475)`, so they never
  collide.
- A check names what it enforces in `rules`: an entry with `/` is a rule-file path, anything else
  a bracketed id. `phiwer/scripts/check-rule-coverage.py` (run by the close session of `factory close`) prints which rules
  have a check behind them and which are prose only. A check usually enforces part of a rule, so
  reviewers keep judging every rule.

**The script** `check-rule-coverage.py`, run from the repo root:

```
python3 check-rule-coverage.py --rules AGENTS.md '.claude/rules/*.md' --config .factory/guardrails.json
```

| Option | Meaning |
|--------|---------|
| `--rules <path or glob>…` | The prose rule files. The script expands globs itself; paths that do not exist are skipped. |
| `--config <path>` | The guardrails config, read from the working tree. Required, but the file may be absent: then every rule is `prose only`. |

It prints a table `| Rule | Text | Enforced by |`, one row per active rule sorted by id, then any stale
mappings. Exit codes: `1` on a stale mapping (a check names an unknown id, a missing file, a path not
matched by `ruleFiles` or an ADR whose status is superseded, deprecated or rejected, or an id is defined
twice), `2` on an unreadable config or, when `ruleFiles` is used, outside a git repository, else `0`.
