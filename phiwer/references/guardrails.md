# Guardrails reference

Shared by `/wf-init`, `/wf-build` and `/wf-close`. A **guardrail** is a deterministic check with a
pass or fail result, run by `phiwer/scripts/run-guardrails.py`. (The word "gate" stays reserved
for the six planning gates.) The same working tree, config and check output always get the same
verdict.

The script has two callers. `/wf-build` uses `--doc`: what a chunk may change is in the design doc's
Implementation table. The factory (a separate install) uses `--scope`: it has its own spec format and
writes a scope file before each run. The sections about the session, who edits the doc and the build
policy are about `/wf-build` only.

## When guardrails are active

Exactly when `.claude/guardrails.json` exists in `HEAD`:
`git cat-file -e HEAD:.claude/guardrails.json` succeeds (in the worktree when there is one). No
committed file means no guardrails, and every skill behaves exactly as without this feature. A
newly written config takes effect once it is committed. Skills read this file only when
guardrails are active.

**Stated limit.** The verdict is deterministic; the invocation is not. The orchestrating
session, a language model, is instructed to run the script before every commit and could skip
it. The factory (a separate install) closes that gap: a script that owns the commit. With `/wf-build`,
the project's CI, running the same check commands and protecting the same paths (for example
with CODEOWNERS), is the authority for merged code. The script also sees only what `git status`
shows: an implementer can hide a file from it (`git update-index --skip-worktree`, a new
`.gitignore` entry, `.git/info/exclude`).

## Config: `.claude/guardrails.json`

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
    {"id": "tests", "run": "./gradlew -q test", "timeoutSec": 1200}
  ],
  "ruleFiles": ["docs/adr/*.md"],
  "protectedPaths": ["CLAUDE.md", ".claude/rules/**", "docs/adr/**", "architecture-tests/**"],
  "shrinkOnlyPaths": ["architecture-tests/archunit_store/**"]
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
| `maxAttempts` | no | integer ≥ 1; attempts per chunk, the first dispatch included | `3` |
| `protectedPaths` | no | list of globs the implementer may not change | `[]` |
| `shrinkOnlyPaths` | no | list of globs from which lines may be removed but none added | `[]` |
| `ruleFiles` | no | list of globs; each matched file (an ADR) is one rule | `[]` |

Anything else is an invalid config (script exit 2). Unknown keys are ignored.

- **Checks** run in the listed order, cheapest first, from the repo (or worktree) root. The first
  failing check ends the run. Exit 0 passes.
- **Shell.** Each `run` is executed as `<bash> -c "<run>"`, where `<bash>` is
  `CLAUDE_CODE_GIT_BASH_PATH` if set, else `bash` on `PATH`, else the platform shell. On Windows
  it is `CLAUDE_CODE_GIT_BASH_PATH`, else the bash of Git for Windows, else `cmd`; `PATH` is not
  asked there, since a plain `bash` may be WSL's. The
  report's `shell` field names the one used (`"platform"` for the last). With a bash shell,
  exit 126 or 127 means the command could not start: a script error, not a failure.
- **Globs** (one matcher for `protectedPaths`, `shrinkOnlyPaths`, `ruleFiles` and File cells):
  matched against the whole `/`-separated repo-relative path, anchored, case-sensitive;
  backslashes become `/`. `**/` is zero or more whole directories, any other `**` is any
  characters including `/`, `*` is any characters except `/`, `?` is one character except `/`,
  everything else is literal. A pattern without `/` matches only a file in the repo root.
  `src/**` matches `src/A.java` and `src/a/B.java`; `**/pom.xml` matches `pom.xml` and
  `a/b/pom.xml`; `CLAUDE.md` does not match `docs/CLAUDE.md`.
- **Read from a commit**, never from the working tree: at `--base` in chunk mode, at `HEAD` in
  `--all` and preflight. An implementer can neither edit nor delete it to change its verdict.
- **Fixed rules.** `.claude/guardrails.json` is always protected and can never be authorized. A
  path matching `shrinkOnlyPaths` is exempt from `protectedPaths` and from scope, but still
  judged as shrink-only. Paths under `.claude/workflow/` and `.claude/worktrees/` are ignored.
- **Authorized protected paths.** The approved doc is the maintainer's authorization: a changed
  protected file is allowed when a File cell of the requested chunk holds that exact path as a
  literal backticked token (no `*` or `?`). A glob token never authorizes. Preflight lists every
  such authorization so the user sees it.

## The script: `run-guardrails.py`

Stdlib only; never edits, reverts, stages or commits. Always started from the repo (or worktree)
root. It deletes any file at `--report` at start, so a stale report is never read as this run's.

```
python3 run-guardrails.py --doc <doc> --chunk <n|all> --base <sha> --attempt <k> --report <path>
python3 run-guardrails.py --scope <file> --base <sha> --attempt <k> --report <path>
python3 run-guardrails.py --all [--scope <file>] --report <path>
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
     Deleting one passes.
  6. `scope`: a changed file that matches no File-cell token of the chunk.
  7. Only if 3–6 found nothing: the checks.
  8. After the checks, the tree must be unchanged apart from shrink-only files (which are judged
     again as in step 5). A check that wrote into the tree is a script error
     (`check-changed-tree`); the maintainer fixes the check or its gitignore.
- **Chunk mode with a scope file** (`--scope <file>` instead of `--doc` and `--chunk`): the same
  steps, with the differences under "The scope file" below.
- **`--all` mode**: steps 7 and 8 only, at the end of the build. With `--scope` it runs all project
  checks, then the file's `extraChecks`, and does not stop at the first failure. It ignores the
  rest of the file.
- **Preflight mode**: validates config and table, judges nothing, runs no check. Reports
  `authorizedProtected` (`{chunk, path}` literal tokens matching `protectedPaths`), `warnings`
  (`{chunk, path}` tokens with no `/`, no glob character and no such file in the repo root:
  usually an abbreviated path) and `dirtyFiles` (step 2's list).

**The Implementation table** is read from the commit (`--base`, or `HEAD` in preflight): the
first Markdown table after `## Implementation` whose header starts with `Chunk | File`. Every
Chunk cell must be one integer; every File cell must hold at least one backticked token, each a
full repo-relative path or glob (not empty, not starting with `/`, no backslash, whitespace or
`..` segment, not `.claude/guardrails.json`). A broken table, or `--chunk <n>` with no rows, is
exit 2. A bare name like `frontend.md` means a root file and produces scope failures.

**The scope file** says what a chunk may change when that is not in an Implementation table. The
factory writes it just before each run, from the approved spec; it is not read from a commit. The
config still is.

```json
{"version": 1, "doc": "docs/specs/demo/demo-2-slugs.v1.md", "chunk": 2,
 "files": [{"op": "create", "path": "tests/test_slugify.py"}],
 "locked": ["docs/specs/**/*.approval.json"],
 "skipChecks": ["tests"],
 "extraChecks": [{"id": "slug-tests", "run": "python3 -m unittest tests.test_slugify", "timeoutSec": 600}]}
```

Every key is required (with `--all` only `version` and `extraChecks`). `doc` and all paths are
relative to the repo root.

- `doc`: changing it is `doc-edited`. The file itself is not read.
- `files`: paths or globs, each with an `op`. A changed file must match an entry whose `op` fits what
  happened to it: `create` (not in the base, exists now), `change` (was and is there) or `delete`
  (was there, is gone). Otherwise it is a `scope` failure. A literal path authorizes a protected
  file, whatever its `op`.
- **`missing`**: a literal `create` or `delete` that did not happen. A file that git ignores does not
  count as created. Globs are never missing, nor is a `change` that was not needed. Like the
  other path failures, it keeps the checks from running.
- `locked`: paths or globs. A changed file that matches is a `protected` failure that nothing can
  authorize, shrink-only files included.
- `skipChecks`: ids of project checks that do not run for this chunk.
- `extraChecks`: run after the project checks. One that cannot start (exit 126 or 127) is an
  ordinary `check` failure; for a project check that stays exit 2.

**Exit codes.** `0` pass. `1` at least one guardrail failed (a check timeout included). `2` no
verdict: invalid or missing config, not a git repository, a git call failing, unmerged paths, a
table error, a bad scope file, a project check that could not start (bash only), a check that changed the tree, or
`interrupted` (SIGTERM / SIGINT; the running check's process group is killed). An argument
error is exit 2 with no report.

**Report.** JSON at `--report`, written for every exit code (if it cannot be written the exit
code stands). `result` is `pass`, `fail` or `error`. Chunk mode carries `doc`, `chunk`,
`attempt`, `base`, `shell`, `changedFiles`, `authorizedProtected`, `failures` and `checksRun`.
Failure kinds: `unexpected-commit` (`head`), `doc-edited`, `protected`, `scope` (`path`; with a
scope file also `op`, what happened to the file), `missing` (`path`, `op`: what should have happened),
`shrink-only` (`path`, `addedLines`, `null` for binary), `check` (`id`, `exit`, `timedOut`,
`outputTail`: the last 150 lines, at most 12 000 characters). An error report has `error`, and
for `check-changed-tree` also `changedByChecks` and `checksRun`. Only `seconds` varies between
runs on the same tree.

**Stdout** is at most 30 lines: `guardrails: PASS|FAIL|ERROR (chunk n, attempt k)` (or `(all)`,
`(preflight)`), up to 15 path-failure lines, each failing check with the tail of its output, and
`report: <path>` last.

## How the session runs the script

- Report paths, all machine-local under `.claude/workflow/` (the worktree's when there is one):
  `{TICKET}-guardrails-preflight.json`, `{TICKET}-guardrails-chunk-{n}.json` (overwritten by each
  attempt), `{TICKET}-guardrails-fix-{m}.json`, `{TICKET}-guardrails-all.json`.
- **Timeout.** Let `T` = the sum of all checks' `timeoutSec` + 60 s, from the config in `HEAD`.
  If `T` ≤ 540, run chunk and `--all` mode in the foreground with the Bash `timeout` set to `T`
  seconds; otherwise use `run_in_background` and wait for the completion notice without
  polling. Preflight is always foreground.
- **No report** at the report path (killed, crashed), or `error: "interrupted"`: handle as exit
  2, and before running again make sure no check command from the config is still running.

## Who edits the design doc

With guardrails active, only the session edits the doc, and every edit it makes is committed at
once: a doc-only commit (`git add -- <doc> && git commit -m "{TICKET} Update design doc" --
<doc>`) or part of a chunk commit. The implementer never edits the doc; it reports deviations and
doc gaps, and the session writes them into As-built. Before any edit of its own the session runs
`git checkout HEAD -- <doc>` (when the doc exists in `HEAD`), discarding anything an implementer
wrote there. The doc in `HEAD` is therefore always the agreed doc, and it is the only version
the script reads.

## Build policy (`/wf-build`)

**Step 0, once per build session**, after entering the worktree:

1. *Uncommitted design output.* If no chunk is ticked and `git status` shows nothing but the doc,
   the ticket's token ledger file and the doc's assets folder (`{designDir}/{ticket-lower}-assets/`),
   commit them together (`{TICKET} Add design doc`). In every other case where the doc differs
   from `HEAD`, commit nothing: show `git diff -- <doc>` and let the user choose between
   committing it and `git checkout HEAD -- <doc>`.
2. *Drift.* A commit with the ticket prefix for an unticked chunk is shown to the user, not
   ticked: no guardrail run covers it.
3. *Preflight* before any dispatch. Exit 2 goes to the user; nothing is dispatched until fixed.
   Show `authorizedProtected` as a notice and continue. With `warnings`, show them and ask
   whether to fix the doc first or go on.
4. *Clean tree.* If `dirtyFiles` is not empty, show it and ask: either the files are an
   interrupted attempt of the next unticked chunk (see Resume) or they are unrelated and the user
   commits, stashes or removes them first. Never decide this alone, never delete them.

**Token ledger.** Every later ledger write (checkpoints, Step 3) is committed at once as
`{TICKET} Record token usage`.

**Per chunk:**

```
implementer DONE ──> run-guardrails (attempt k)
                        │ exit 0 ──> review, commit, tick (as without guardrails)
                        │ exit 1, k < maxAttempts ──> new implementer, brief adds
                        │                             "Guardrails: <report path>", k+1
                        │ exit 1, k = maxAttempts ──> PARKED: no commit, escalate to the user
                        │ exit 1 with unexpected-commit ──> PARKED at once, never retried
                        │ exit 2 ──> handled like BLOCKED
implementer STOPPED / BLOCKED ──> as without guardrails, never retried automatically
```

- **Sequential only.** Chunks are dispatched one at a time, whatever the chunk notes say, so a
  failure always belongs to one chunk.
- **Base.** Before every implementer dispatch (first, retry, redispatch) record
  `git rev-parse HEAD` as the base for the run that follows. Commit nothing between recording a
  base and the run. The chunk's uncommitted files stay in the tree across attempts.
- **Order after a pass.** Review; if the session makes a small fix, run the script again with the
  same base; only then the session's doc edits (As-built, the tick) and the chunk commit. A pass
  is valid only for the tree it ran on; a failing re-run counts as a failed attempt.
- **`doc-edited`.** Run `git checkout HEAD -- <doc>`. If that was the only failure, run again with
  the same attempt number and no dispatch; otherwise handle the other failures as usual.
- **Attempt number.** `k` = 1 + the number of exit-1 runs for this chunk (a `doc-edited`-only
  re-run not counted). STOPPED, BLOCKED and exit 2 do not change it. Whenever the chunk's latest
  report is a `fail`, the next brief carries the `Guardrails:` line.
- **Retry.** Keeps the working tree; the new implementer fixes forward. The brief gains exactly
  one line, `Guardrails: <report path>`, and nothing else (not the previous report).
- **Exit 2.** No retry, no commit. Post the `escalation-{n}-{k}` Jira comment if Jira is active,
  show the summary, resolve the cause with the user, then run again with the same attempt
  number. It does not count against `maxAttempts`.
- **Parked** (last attempt failed, or `unexpected-commit`). Post the `escalation-{n}-{k}` Jira
  comment if Jira is active, show the summary, stop work on this chunk and all later ones. The
  user fixes by hand, changes the doc, or changes the guardrail (a human edit). When the user
  says it is resolved: delete the report, record a new base, run once more as attempt 1; commit
  only on a pass, and tick with `(attempts: parked)`.
- **Escalation key.** `k` in `escalation-{n}-{k}` counts every escalation of chunk `n`: STOPPED,
  BLOCKED, parked and exit 2 alike (number of `escalation-{n}-*` keys in `jira.commented`, plus
  one).
- **Tick.** `- [x] Chunk n: … (attempts: k)` with the attempt number of the passing run.
- **Resume.** After Step 0 the tree is clean or the user said its files belong to an interrupted
  attempt of the next chunk:
  - Clean tree: delete any stale report, start at attempt 1.
  - Interrupted, no report: record `HEAD` as base, run on the tree as it is, as attempt 1.
  - Interrupted with a report: if `HEAD` differs from the report's `base` and
    `git diff --name-only <report base> HEAD` lists anything but the doc, park as for an
    unexpected commit. Otherwise the base is `HEAD`; `fail` → retry with the next attempt
    number (parked if that exceeds `maxAttempts`); `pass` or `error` → run again with the same
    attempt number.
- **Review fixes** (Step 2 item 3), numbered `m` = 1, 2, …: a doc-only commit of the As-built
  entry first, then record `HEAD` as base, make the fix, run chunk mode with `--chunk all` and
  report `{TICKET}-guardrails-fix-{m}.json` before committing it. Same retry, park and exit-2
  rules, attempts starting at 1 per fix; a retry is an implementer with the fix's chunk plus the
  `Guardrails:` line. A parked fix stays uncommitted: no further fixes, no second review pass,
  continue with items 6 and 7 and list it among the residual items. Review fixes post no
  escalation comment.
- **End of build.** Run `--all` first, then the CLAUDE.md test and static-analysis commands,
  leaving out only a command whose text equals a check's `run`. The build review line ends with
  `; guardrails: PASS; attempts: 1=1, 2=3` or `; guardrails: FAIL <check id>; attempts: …`
  (`n=parked` for a parked-and-resolved chunk).

## Rule ids and coverage

- **Rule files** (ADRs) matched by `ruleFiles` are rules; the id is the repo-relative path. An ADR
  whose status (MADR frontmatter `status:`, the first line under `## Status`, or a `Status:`
  line) starts with `superseded`, `deprecated` or `rejected` is inactive.
- **Prose rules** in `CLAUDE.md` and `.claude/rules/*.md` that are meant to be enforced start their
  list item with a bracketed id: `- [ARCH-3] Aggregates reference other aggregates by id only.`
  Pattern `[A-Z][A-Z0-9]*-\d+`. Ticket tags stay in parentheses, `(TRA-1475)`, so they never
  collide.
- A check names what it enforces in `rules`: an entry with `/` is a rule-file path, anything else
  a bracketed id. `phiwer/scripts/check-rule-coverage.py` (run by `/wf-close`) prints which rules
  have a check behind them and which are prose only. A check usually enforces part of a rule, so
  reviewers keep judging every rule.
