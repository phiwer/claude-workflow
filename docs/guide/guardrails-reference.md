# Guardrails reference

The format of `.claude/guardrails.json`, the scripts, and the exact rules of the commit gate. What guardrails are for and how to start with them is in [Guardrails](guardrails.md).

## The config file

Guardrails live in `.claude/guardrails.json`, which,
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
  "growOnlyPaths": ["**/src/test/**"],
  "freePaths": ["docs/specs/**", "ROADMAP.md"]
}
```

### Keys

An invalid config stops the run with an error (exit 2). Unknown keys are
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
| `freePaths` | no | list of globs: files that Claude may commit without a pass, such as the specs and the roadmap. Your list replaces the default, so name the spec folder too; `[]` frees nothing | `["docs/specs/**"]` |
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
  `.claude/worktrees/` are never judged, and the commit gate refuses a commit that takes one.

## The script

It is `phiwer/scripts/run-guardrails.py` (stdlib Python). The implementer and `/wf-build` run it for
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
| `--report <path>` | all modes | Where the JSON report is written. Always required; an existing file there is deleted at start. A path that `git status` would show is refused, except under `.claude/workflow/` or `.claude/worktrees/`. |

Exit codes: `0` pass, `1` at least one guardrail failed (a check timeout included), `2` no
verdict (missing or invalid config, bad Chunks table, git error, a changed file whose name is not UTF-8 or
that cannot be read, a `--report` path that git shows, a check that could not
start or that changed the tree, interrupted). Stdout is a summary of at most 30 lines; the
details are in the report. The full rules are in `phiwer/references/guardrails.md`.

## During a build

First a preflight run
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

## The commit gate

A hook of the plugin runs before each git command of Claude. In a repo with guardrails
in `HEAD`, it refuses a `git commit` unless the files are exactly the ones that passed the last run, also in
a subagent and after you resume a session. Your own commits outside Claude are not affected.

- **One form.** The gate reads a commit only in this form, in a command of its own:

  ```
  [cd <folder> &&] [git add <paths> && …] git commit [-q] (-m '<text>' | -F <file>) [-- <paths>]
  ```

  The message can also be a heredoc: `git commit -F - <<'EOF'`. `git add` can have `-A` or `-u`. Every word is literal, without
  variables, `$(…)` or wildcards.
- **Any other form is refused**, such as `git commit -a`, `--amend`, `--no-verify`, `git -C <folder> commit`, another command before
  the commit, or `git commit … && git log`. The refusal shows the form and the part that doesn't fit. Two cases can surprise you: a
  commit in a repo without guardrails, from a session in one that has them, needs the form too; and a command that only mentions
  `git … commit` is refused when it also has a heredoc, `$`, a backtick, a backslash or a bracket.
- **Everything that passed is in the commit.** One that leaves out a changed file, or takes an older staged version of it, is refused,
  and the refusal names the files. So a passed change can't be split over two commits, and a stray new file blocks the commit.
  Only files that need no pass may be left out.
- **The pass has to fit the message.** A commit with the line `Workflow: <TICKET> chunk <n>` needs a pass for that chunk, and one
  with `Workflow: <TICKET> fix` (a review fix) a pass with `--chunk all`. No file is free in such a commit: it takes every changed
  file, the specs and the roadmap too.
- **No pass needed:** the files under `freePaths`, when only those have changed or when the
  commit names only those, unless the config protects them. The gate reads the list from `HEAD`, so a change counts once you have
  committed it, in each branch. `specDir` and `roadmapFile` in `project-config.json` free nothing. Also the commit that ends a merge.
- **Temp folders:** a commit that takes a new, changed or deleted file under `.claude/workflow/` or `.claude/worktrees/` is refused,
  also after a pass. Ignore these folders in git. To commit such a file or its removal, do it yourself, outside Claude.
- **You are asked** at the commit when it changes a protected file or an existing test, also when the design doc
  or `--allow` permits that.
- **Changing `.claude/guardrails.json`:** commit it yourself, outside Claude; no run passes with it. If the file in
  `HEAD` is invalid, every commit of Claude is refused, except during a merge, until you repair it.
- **`python3` or the script is missing**, for example after a plugin update in a running session: every git command
  of Claude is refused, in every repo, and the message names the missing file. Restart the session, or
  disable the plugin.

## Rule coverage

A check names the rules it enforces in `rules`: ADR paths matched by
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

## Limits

- The commit gate sees only `git commit` itself, not a commit that another command makes: `git merge`,
  `git rebase`, a script, `bash -c "git commit"`, `sh -c`, `eval` or a git alias. It does not look at pushes, and
  `claude --bare` runs no hooks.
- A commit during a merge goes on without a pass, so it can also change `.claude/guardrails.json`, and with it `freePaths`.
- It does not see a commit whose words the shell builds, such as `git $ARGS` or `{git,commit}`. From a session in a folder without
  guardrails, it also misses one in a folder that it can't read, as in `cd "$DIR" && git commit`.
- Before Claude Code 2.1.295, a commit goes on without a pass when the hook cannot start, for example without `python3`.
- With `core.fileMode=false`, a file mode staged by hand (`git update-index --chmod`) is committed although it is not on disk and
  the pass did not cover it. With `core.fileMode=true`, the gate refuses it.
- A `pre-commit` hook of your project that changes files runs after the gate, so those changes are not checked.
- The script sees only what `git status` shows. A file hidden from it (`git update-index
  --skip-worktree`, a new `.gitignore` entry, `.git/info/exclude`) is not judged.
- Growing a shrink-only baseline is a human edit.

So your **CI** stays the authority for merged code: have it run the same check commands, and
protect the same paths there (for example with CODEOWNERS).
