---
title: Deterministic guardrails in the build loop
ticket: WF-3
status: built           # draft | approved | built | superseded. Only the user sets approved.
superseded-by:       # set by /wf-close of the ticket that replaces this one
structure: legacy
tier: large          # medium | large. Confirmed by the user 2026-12-12.
implementer: opus    # opus | sonnet. sonnet for routine, tightly specified tickets; see /wf-build.
implementer_effort: medium  # low | medium | high | xhigh. Raise only for high-stakes tickets.
updated: 2026-12-13
---

# Deterministic guardrails in the build loop

> Drafted outside `/wf-design`, in a claude.ai chat with the user on 2026-12-11 and 2026-12-12,
> from the repo at commit `f596bf1`. Resumed in `/wf-design WF-3` on 2026-12-12: ticket ID,
> tier (large), first slice, the invocation limit and the strict scope check are decided (see
> Decisions log). Context line references re-verified against `6884eb5`.

## Gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too): caps reached, passes on the user's acceptance of the residue under Open questions

## Problem
Everything that judges an implementer's work in `/wf-build` today is a language model: the
orchestrating session reads the diff, and the code-reviewer checks rules that exist only as
prose in `CLAUDE.md` and `.claude/rules/`. Those judgments are probabilistic, so the same
violation can pass one run and fail the next, and "change only the files listed for your
chunk" is a sentence in a prompt, not a check. The maintainer wants the project's architecture
rules (today written as ADRs that "a human has to know") checked so that the same code always
gets the same verdict, a failing chunk is retried a bounded number of times, and the build
loop does not commit it. The plugin has no place to declare such checks, no step that runs
them, no bound on retries, and no way to see which prose rules have a check behind them.
This ticket makes the verdict deterministic; that the build loop asks for it stays an
instruction to a language model until a later headless runner owns the commit, and CI stays
the authority for merged code. (Narrowed in `/wf-design` and agreed by the user on 2026-12-12.)

## Context
The plugin lives in `phiwer/` (manifest `phiwer/.claude-plugin/plugin.json`, version 2.12.1).
Skills are Markdown prompts; the only executable code is two stdlib-only Python scripts in
`phiwer/scripts/`. The plugin ships no hooks and no tests.

- `/wf-build` (`phiwer/skills/wf-build/SKILL.md`): Step 1 (line 55) is the chunk loop. It
  dispatches one fresh `phiwer:implementer` per chunk with a two-line brief, `Doc:` and
  `Chunk:` (line 59), then the orchestrating session reviews the report and `git diff` by
  reading them (line 71) and commits on `DONE` (line 74). `STOPPED` and `BLOCKED` go to the
  user (lines 80, 88). Chunks may be dispatched in parallel when the doc says they are
  independent. Step 2 (line 100) is the capped LLM rule-compliance review. Its item 3
  (lines 108–112) fixes Blocker and Major findings, small ones by the session itself, larger
  ones by a new implementer dispatch, folded into the commit of the chunk they correct. Its item 6
  (line 117) runs "the project's full test and static-analysis commands (see CLAUDE.md)" once,
  after all chunks are committed, and item 7 (lines 119–126) records a `Build review:` line in
  the doc under `### Chunk progress`.
- The implementer (`phiwer/agents/implementer.md`) is told to change only the files listed for
  its chunk (line 24), to write the chunk's tests in the same chunk (line 27), not to commit
  (line 31) and, in its Deviations section (lines 33–37), to log small deviations in the doc's
  As-built section; that is the only doc edit it is allowed (this ticket removes it when
  guardrails are configured, Plan part 3). So after a
  dispatch the chunk's whole change is in the working tree, uncommitted, and includes test
  files and possibly the spec itself.
- The code-reviewer (`phiwer/agents/code-reviewer.md`) builds its rubric under "Build the rule
  rubric first" (line 17) from `CLAUDE.md`, `.claude/rules/*.md` and agent files (lines 19–20)
  and judges the diff against it (line 29).
- `/wf-close` Step 4 (`phiwer/skills/wf-close/SKILL.md:81`) updates project rules with the
  user and runs `phiwer/scripts/check-rule-citations.py` (block starting line 89, invocation
  at lines 91–93), which reports rules whose
  origin ticket is never cited again. It reads ticket tags written in parentheses, for example
  `(TRA-1475)`, and excludes an `ORD-NN` rule-numbering prefix by default.
- `/wf-init` Step 4 (`phiwer/skills/wf-init/SKILL.md:248`) asks the setup questions and writes
  `.claude/workflow/project-config.json` (line 356). Step 5 (line 418) writes permissions,
  Step 7 (line 496) prints the summary. In `upgradeOnly` mode the Jira question runs only when
  the `jira` block is absent (line 331).
- `.claude/workflow/` is machine-local: the README advises ignoring it (`README.md:64–67`) and
  `/wf-init` adds it to the project's `.gitignore`, or to `.git/info/exclude` in local-only
  mode (`phiwer/skills/wf-init/SKILL.md:368–382`). `project-config.json` is therefore not
  shared between checkouts.
- Planning gate 5 (`phiwer/skills/wf-design/references/gates.md:41`, pass test at line 43)
  requires the Implementation table to list every file created or changed. The templates
  (`phiwer/skills/wf-design/references/templates/default.md`, `.../frontend.md`,
  `.../ddd-hexagonal.md`; table header at lines 62, 142 and 126) give the table as
  `| Chunk | File | Change | Why |` with the path in backticks.
- `docs/experiments/implementer-model.md` holds the only outcome data: 20 implementer
  dispatches, all `DONE` (line 24); 8 review passes, all `CLEAN` (line 25); the orchestrating
  session cost about $7 per build session (line 35) against about $0.53 for the implementers
  (line 27).
  Nothing deterministic was checking in that sample.
- Round caps exist "because uncapped review loops were the largest avoidable cost in this
  plugin's history" (`phiwer/skills/wf-design/references/tiers.md:42`).

Direction this ticket belongs to: the maintainer is moving the plugin from an interactive,
prompt-driven workflow toward a "software factory", where planning stays interactive and the
build runs headless against deterministic checks. This ticket is the first slice. The later
slices are listed under Out of scope.

Discovery this comes from: `docs/discovery/software-factory/2026-12-12-discovery.md`

Earlier specs this builds on, with what each still says that matters here:
- `WF-1` (`docs/specs/archive/wf/wf-1-jira-integration.md`): the pattern for an optional feature.
  Absent config means every skill behaves exactly as before; shared rules live in one file
  under `phiwer/references/`. Still holds, and this design copies it.
- `WF-2` (`docs/specs/archive/wf/wf-2-discovery.md`): unrelated in behaviour. Its Implementation table
  (line 419) has a File cell with three backticked tokens: one full path
  (`phiwer/skills/wf-design/references/templates/default.md`) followed by the bare names
  `frontend.md` and `ddd-hexagonal.md`. The scope check below would read those as files in
  the repo root and fail the real ones, which is why gate 5 gets a stricter rule.

## Assumptions
- After an implementer dispatch the chunk's change is uncommitted in the working tree, so
  `git status --porcelain` against `HEAD` yields exactly the chunk's files: verified in
  `phiwer/agents/implementer.md:31` (the agent is told not to commit; a prompt, not a
  guarantee, so the script detects an unexpected commit with `--base`, Plan part 2).
- Existing specs do not always give one full path per file in the File cell: verified in
  `docs/specs/archive/wf/wf-2-discovery.md:419` (bare file names after a full path). A deterministic scope check therefore needs a stricter
  rule for that cell.
- `project-config.json` is not shared between checkouts: verified in `README.md:64`. Guardrail
  config must therefore live elsewhere.
- Guardrail failures will be rare at first, so bounded retries add little cost: unverified.
  The baseline has zero failures, but it also had no deterministic checks. Accepted risk; the
  cap bounds the cost.
- The configured checks are themselves deterministic: unverified, and a flaky test breaks
  it. Accepted risk; the implementer is told to answer `STOPPED` on a failure unrelated to
  its change, and the attempt cap bounds the cost.
- `git status` shows every change the implementer made: not guaranteed. An implementer with a
  shell can hide files from it (`git update-index --skip-worktree`, a new `.gitignore`,
  `.git/info/exclude`), and the checks would then judge content that is never committed.
  Accepted limit for this ticket, stated in the README; CI on the committed tree is the
  authority. (Critic round 2, finding 3.)
- Check commands such as `./gradlew …` need a POSIX shell. On Windows, Python's
  `subprocess` with `shell=True` uses `cmd.exe`, not the Git Bash that Claude Code runs
  commands in; hence the shell rule in Plan part 1. Accepted risk: on Windows, a bare `bash`
  on `PATH` can be WSL's `bash.exe` rather than Git Bash when `CLAUDE_CODE_GIT_BASH_PATH` is
  unset; the report's `shell` field makes that visible. Unverified on the maintainer's machine.
- `python3` resolves on every machine that runs the skills: unverified, but the two existing
  scripts are already invoked that way, so this ticket adds no new dependency.
- Claude Code hooks are not a safe place for the authoritative check: Anthropic's headless-mode
  documentation (read 2026-12-11) says `--bare` skips hooks and is to become the default for
  `claude -p`. Relevant only to the Alternatives; not verified in this repo.

## Plan

### Language
- **Guardrail**: a deterministic check with a pass or fail result, run by a script. The word
  "gate" stays reserved for the six planning gates in `gates.md`.
- **Check**: one configured shell command (compile, architecture tests, unit tests). Passes on
  exit code 0.
- **Protected path**: a file the implementer may not change (the guardrail config, rule
  files, architecture tests, build and linter config), unless the approved doc names that
  exact file for the chunk (an **authorized** protected path).
- **Preflight**: one run of the script before the first dispatch of a build session, which
  checks the config and the doc's table without looking at any change.
- **Shrink-only path**: a file from which lines may be removed but to which none may be added
  (a baseline of tolerated legacy violations, such as ArchUnit's freeze store).
- **Scope check**: the changed files must be a subset of the files the doc lists for the chunk.
- **Attempt**: one implementer dispatch for a chunk followed by one guardrail run.
- **Parked**: a chunk whose last allowed attempt failed. It is not committed and waits for the
  user.

### What becomes deterministic, and what does not yet
After this ticket the verdict on a chunk is deterministic: the same working tree always gets
the same pass or fail. What stays prompt-driven is the invocation: the orchestrating session,
a language model, is instructed to run the script before every commit, and could skip it.
Closing that gap needs a process that owns the commit, which is the headless runner in the
follow-up ticket. Until then the project's CI, running the same check commands, is the
authority for merged code. This limit must be stated in the README, not hidden.

### 1. A committed config file: `.claude/guardrails.json`
Committed, shared with the team, and itself always protected. No file means no guardrails and
every skill behaves exactly as before this ticket.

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
  "shrinkOnlyPaths": ["architecture-tests/archunit_store/**"]
}
```

**Fields and validation.** Anything that breaks these rules is an invalid config (exit 2).
Unknown keys are ignored.

| Key | Required | Type and rule | Default |
|-----|----------|---------------|---------|
| `version` | yes | the integer `1` | |
| `checks` | yes | list, may be empty; each item an object | |
| `checks[].id` | yes | non-empty string, unique within the file | |
| `checks[].run` | yes | non-empty string | |
| `checks[].timeoutSec` | no | number > 0 | `600` |
| `checks[].rules` | no | list of strings (see part 4) | `[]` |
| `maxAttempts` | no | integer ≥ 1; attempts per chunk, the first dispatch included | `3` |
| `protectedPaths` | no | list of glob strings | `[]` |
| `shrinkOnlyPaths` | no | list of glob strings | `[]` |
| `ruleFiles` | no | list of glob strings (see part 4) | `[]` |

**Checks** run in the listed order, cheapest first, with the repo (or worktree) root as working
directory and the script's own environment. The first failing check ends the run.

**Shell.** Each `run` string is executed as `<bash> -c "<run>"`, where `<bash>` is the value of
the environment variable `CLAUDE_CODE_GIT_BASH_PATH` if set (Claude Code's own Git Bash setting
on Windows), else `bash` if `shutil.which("bash")` finds it. If neither exists, the platform
shell is used (`subprocess` with `shell=True`). The report's `shell` field holds the path of
the bash binary used, or `"platform"`. No config key.

**Globs.** One matcher, used for `protectedPaths`, `shrinkOnlyPaths`, `ruleFiles` and File
cells. A pattern is matched against the whole `/`-separated repo-relative path of a file,
anchored at both ends, case-sensitively. Backslashes in a pattern are first replaced by `/`.

- `**/` matches zero or more whole directories; any other `**` matches any characters,
  `/` included.
- `*` matches any characters except `/`. `?` matches one character except `/`.
- Everything else is literal. No negation, no character classes, no special meaning for a
  trailing `/`, and a pattern without `/` matches only a file in the repo root.

Examples: `src/*.java` matches `src/A.java`, not `src/a/B.java`. `src/**` matches both.
`**/pom.xml` matches `pom.xml` and `a/b/pom.xml`. `CLAUDE.md` does not match `docs/CLAUDE.md`.

**The config is read from a commit, never from the working tree,** so an implementer can
neither edit nor delete it to change its own verdict: chunk mode reads it as committed at
`--base`, `--all` and preflight read it as committed at `HEAD` (`git show <rev>:<path>`).
Guardrails are active for a project exactly when `.claude/guardrails.json` exists in `HEAD`.
A newly written config therefore takes effect once it is committed.

**Fixed rules.** In chunk mode `.claude/guardrails.json` is protected whether listed or not and
can never be authorized, so a chunk can neither change nor create it; a project introduces the
file by hand or with `/wf-init`. A path matching `shrinkOnlyPaths` is exempt from
`protectedPaths` but still subject to the shrink-only and scope steps. Paths under
`.claude/workflow/` and `.claude/worktrees/` are removed from the changed-file list before any
step.

**Authorized protected paths.** The approved doc is the maintainer's authorization. A changed
file that matches `protectedPaths` is allowed when a File cell of the requested chunk holds
that exact path as a literal token (no `*` or `?`). A glob token never authorizes. Because the
table is read from the committed base (part 2), an implementer cannot add such a row itself.

### 2. One script: `phiwer/scripts/run-guardrails.py`
Stdlib only, like the existing scripts. It never edits, reverts, stages or commits anything.

```
python3 run-guardrails.py --doc <doc> --chunk <n|all> --base <sha> \
    --attempt <k> --report <path>
python3 run-guardrails.py --all --report <path>
python3 run-guardrails.py --preflight --doc <doc> --report <path>
```

The config path is fixed: `.claude/guardrails.json` at the repo root. There is no `--config`
argument, so the always-protected file and the file that is read cannot differ. At start the
script deletes any existing file at `--report`, so a stale report is never mistaken for this
run's. On `SIGTERM` or `SIGINT` it kills the running check's process group and writes an error
report with `error: "interrupted"` before exiting 2.

There are three modes, and the similar names are deliberate but distinct:

- **Chunk mode** (`--chunk`): all five arguments above are required. `--chunk <n>` is one chunk
  number; `--chunk all` is still chunk mode, with the rows of every chunk as scope (used for
  review fixes, part 3). `--attempt` is only copied into the report.
- **`--all` mode**: checks only. Requires `--report`; takes no `--doc`,
  `--chunk`, `--base` or `--attempt`.
- **`--preflight` mode**: no change is judged and no check runs. Requires `--doc`
  and `--report`.

`--chunk` is parsed as an integer (`02` is chunk 2) or the word `all`. A missing or
contradictory argument is an `argparse` usage error (exit 2, no report). `--doc` is converted
to a repo-relative `/`-separated path before any comparison. The script finds the repo
root with `git rev-parse --show-toplevel`; `--doc` and `--report` are resolved
against the directory the script was started in, and everything else runs from the root. The
report's parent directory is created if missing. Each git call the script makes has a
60-second timeout.

**Chunk mode**, in this fixed order:

1. Base: if `git rev-parse HEAD` is not `--base`, something was committed against the
   instructions: failure `kind: unexpected-commit`, and steps 2–8 are skipped.
2. Changed files: `git status --porcelain=v1 -z --untracked-files=all`, so tracked changes
   against `HEAD` (staged or not) plus untracked, non-ignored files. Every record counts as
   its path, whatever its status letters, with these special cases: a rename (`R`) counts as
   both the new and the old path (in `-z` output the record `R  <new>` is followed by a second
   NUL-terminated field `<old>`), and both must pass every step; a copy (`C`) has the same
   two-field form and counts as the new path only; any unmerged record (`U` in either column,
   `AA`, `DD`) is a script error (exit 2). Paths under `.claude/workflow/` and
   `.claude/worktrees/` are dropped.
3. Doc untouched: if the `--doc` path is among the changed files, that is a failure
   `kind: doc-edited`. With guardrails configured nobody edits the doc between the base and the
   guardrail run (part 3), so the table at the base is the table. The doc is then left out of
   steps 4–6.
4. Protected: every changed file that equals `.claude/guardrails.json`, or that matches
   `protectedPaths` and neither matches `shrinkOnlyPaths` nor is authorized (part 1), is a
   failure. Authorized ones are listed in the report's `authorizedProtected`.
5. Shrink-only: for every changed file matching `shrinkOnlyPaths`: an untracked file (`??`)
   is a failure with `addedLines` set to its line count, counted by the script (`null` if it
   does not decode as UTF-8); a deleted file passes; for every other status, added lines are
   counted with `git diff --numstat HEAD -- <path>` (this covers staged files and files
   renamed into the path), more than zero is a failure, and a binary file (numstat prints
   `-`) is a failure with `addedLines: null`.
6. Scope: every changed file must match a File-cell token of the requested chunk (any chunk
   for `all`). Files matching `shrinkOnlyPaths` are exempt from scope: a baseline may shrink
   in any chunk, by the implementer's fix or by the check itself (step 8).
7. If steps 3–6 found nothing, run the checks. Steps 3–6 report all their findings together;
   checks stop at the first failure.
8. After the checks (passed or failed), two tests on what the checks did to the tree. Before
   step 7 the script recorded the changed-file list and a SHA-256 of each file's content; now
   it repeats the listing of step 2 and the hashing.
   - Files matching `shrinkOnlyPaths` are left out of the comparison, because tools such as
     ArchUnit's freeze store remove fixed violations from their baseline during the run.
     Instead step 5 is run again on the final tree; an added line there is a `shrink-only`
     failure (exit 1) like any other.
   - Any other difference means a check wrote into the tree (a report file that is not
     gitignored, a formatter in apply mode). The verdict would not describe the tree that gets
     committed, so this is a script error (exit 2) with `error: "check-changed-tree"` and the
     differing paths in `changedByChecks`. The fix is the maintainer's (gitignore the output,
     or make the check read-only), not the implementer's.

**Reading the Implementation table** (not in `--all` mode). The doc is read from a commit,
never from the working tree: `git show <base>:<doc>` in chunk mode, `git show HEAD:<doc>` in
preflight. A doc that does not exist in that commit is a usage error. The table is the first Markdown table after the line `## Implementation` whose header row has
`Chunk` and `File` as its first two cells (trimmed, case-insensitive). It ends at the first
line that does not start with `|`. Cells are split on `|`; a `|` inside a cell is not supported.
Every data row is read, not only the requested chunk's:

- The Chunk cell must be one integer.
- The File cell must hold at least one backticked token. Every backticked token in it is one
  path or glob (matcher from part 1); the script does not try to tell paths from other
  backticked text. A token is invalid if it is empty, starts with `/`, contains a backslash,
  whitespace or a `..` segment, or equals `.claude/guardrails.json`.
- The same file may be listed for several chunks.

A missing table, a bad Chunk cell, a File cell without a token, an invalid token, or a
`--chunk <n>` with no rows is a usage error (exit 2), so the doc gets fixed instead of the
check guessing. A bare file name such as `frontend.md` is a valid token and means a file in
the repo root; the script cannot know the author meant another directory, so such a doc
produces scope failures, not a usage error. Gate 5's new rule (part 5) is what prevents it.

**`--all` mode** runs only the checks (step 7) and the two after-check tests (step 8), for the
end of the build.

**Preflight mode** validates the config, reads and validates the whole table, and reports
without judging anything:

- `authorizedProtected`: every `{chunk, path}` whose literal token matches `protectedPaths`.
  These are the protected files this doc authorizes implementers to change.
- `warnings`: every `{chunk, path}` whose token has no `/`, no glob character, and names no
  existing file in the repo root. Such a token usually is an abbreviated path from a doc
  written before the gate 5 rule.
- `dirtyFiles`: the changed-file list of chunk mode's step 2 (same listing, same dropped
  paths). Chunk mode blames every changed file on the chunk, so the session must know what is
  already changed before it dispatches (part 3).

Exit 2 on any config or table error, else exit 0 (warnings and dirty files do not change the
exit code). The stdout summary lists the three groups, under the 30-line cap.

**Running a check.** The command is started in its own process group (`start_new_session=True`
on POSIX, `CREATE_NEW_PROCESS_GROUP` on Windows) with stdout and stderr merged into a
temporary file in the system temp directory (not a pipe: a detached grandchild that keeps a
pipe open would hang the script). The script waits for the command itself, not for end of
output, reads the tail from the file and deletes it. When
`timeoutSec` passes, the group is killed (`os.killpg` with `SIGKILL` on POSIX,
`taskkill /T /F /PID` on Windows) and the check fails with `exit: null, timedOut: true`.
Exit 0 passes. A timeout is judged first. Otherwise, with a bash shell, exit 126 or 127 means the command could not be started and
is a script error (exit 2), not a guardrail failure; the error message names the check id and
ends with the last 20 lines of its output. A check that legitimately exits with those codes is
not supported. With the platform shell there is no such detection: every non-zero
exit is a failure.

**Exit codes.** `0` pass. `1` at least one guardrail failed (including a check timeout).
`2` the script could not give a verdict: missing or invalid config, not a git repository, a
git call failing or timing out, unmerged paths, a usage error in the table, a check that could
not be started (bash shells only, see above), or a check that changed the tree.

**Report.** JSON at `--report`, written for every exit code. If it cannot be written, the
script says so on stderr and keeps the verdict's exit code. On exit 2 it is
`{"version": 1, "result": "error", "error": "<message>"}` plus `mode`, and for
`check-changed-tree` also `changedByChecks` and the `checksRun` so far.

```json
{"version": 1, "mode": "chunk", "doc": "docs/specs/…", "chunk": "2", "attempt": 1,
 "base": "<sha>", "shell": "/usr/bin/bash", "result": "fail",
 "changedFiles": ["…"], "authorizedProtected": [],
 "failures": [
   {"kind": "unexpected-commit", "head": "<sha>"},
   {"kind": "doc-edited", "path": "docs/specs/…"},
   {"kind": "protected", "path": ".claude/rules/architecture-rules.md"},
   {"kind": "shrink-only", "path": "architecture-tests/archunit_store/x.txt", "addedLines": 3},
   {"kind": "scope", "path": "src/main/java/…/Foo.java"},
   {"kind": "check", "id": "architecture", "exit": 1, "timedOut": false, "outputTail": "…"}],
 "checksRun": [{"id": "compile", "exit": 0, "seconds": 12.3}]}
```

(The example shows every failure kind at once for illustration; a real report cannot hold all
of them.) `changedFiles` and path failures are sorted. `outputTail` is the last 150 lines of
the check's output, cut to the last 12 000 characters. The script itself adds nothing that
varies between runs except `seconds`: given the same tree, config and check output, the report
is identical.

**Stdout summary**, at most 30 lines, so the orchestrating context stays small:

```
guardrails: FAIL (chunk 2, attempt 1)        # or PASS / ERROR; "(all)" in --all mode
protected: .claude/rules/architecture-rules.md
scope: src/main/java/…/Foo.java
check architecture: exit 1                   # or "timed out after 600s"
  <the last lines of outputTail, as many as fit>
report: .claude/workflow/WF-3-guardrails-chunk-2.json
```

One line per path failure, at most 15 in total across the four path kinds (then one line
`… and N more`), then the failing check with as many trailing output lines as still fit under
30, then the `report:` line last. On ERROR the second line is
the error message.

### 3. `/wf-build` runs it before every commit
Only when guardrails are active: `git cat-file -e HEAD:.claude/guardrails.json` succeeds
(checked in Step 0, in the worktree when there is one). The shared rules live in a new `phiwer/references/guardrails.md`, read once, as with
`jira.md`. The script is always started from the repo (or worktree) root.

**Who edits the doc.** With guardrails active, only the session edits the design doc, and
every edit it makes is committed at once: as a doc-only commit
(`git add -- <doc> && git commit -m "{TICKET} Update design doc" -- <doc>`) or as part of a
chunk commit. The implementer does not touch the doc; it puts deviations in its report and the
session writes them into As-built. Before any edit of its own the session runs
`git checkout HEAD -- <doc>` (when the doc exists in `HEAD`), which discards anything an
implementer wrote there against its instructions. So the doc in `HEAD` is always the doc the
user and the session agreed on, and that is the only version the script reads.

**Step 0, once per build session.** After the item that enters the worktree:

1. *Uncommitted design output.* `/wf-design` commits nothing, so the doc, the ticket's token
   ledger file (written by `record-token-usage.py`) and the doc's assets folder
   (`{designDir}/{ticket-lower}-assets/`, if any) may be uncommitted. If no chunk is ticked
   and `git status` shows no other changed file, the session commits those together
   (`{TICKET} Add design doc`). In every other case where the doc differs from `HEAD`, the
   session commits nothing by itself: it shows `git diff -- <doc>` to the user, who chooses
   between committing it and `git checkout HEAD -- <doc>`. (A doc changed mid-build may hold
   an implementer's edit or a tick whose code was never committed.)
2. *Drift.* Today's Step 0 item 5 ticks a chunk when it finds a commit with the ticket prefix
   but no tick (`phiwer/skills/wf-build/SKILL.md:38-40`). With guardrails active the session
   does not tick such a chunk but shows the commit to the user, since no guardrail run covers
   it.
3. *Preflight.* Before any dispatch the session runs `--preflight` with report path
   `.claude/workflow/{TICKET}-guardrails-preflight.json`. Exit 2 goes to the user and nothing
   is dispatched until it is fixed. `authorizedProtected` entries are shown to the user as a
   notice (they approved the doc; this makes the consequence visible) and the build continues.
   With `warnings`, the session shows them and asks the user whether to fix the doc first or
   go on.
4. *Clean tree.* If `dirtyFiles` is not empty, the session shows the list and asks the user
   before any dispatch: either the files are left from an interrupted attempt of the next
   unticked chunk (then Resume, below, applies), or they are unrelated and the user commits,
   stashes or removes them first. The session never decides this itself and never deletes
   them. A chunk's first dispatch therefore always starts from a clean tree.

**The token ledger during a build.** Every later write to the ledger (the "Checkpoint long
builds" step and Step 3) is committed at once as its own commit (`{TICKET} Record token
usage`). Checkpoints happen between chunks, when the tree is otherwise clean.

**How the session runs the script.** Checks can take far longer than the Bash tool's default
2-minute timeout (its maximum is 10 minutes). Let `T` be the sum of all checks' `timeoutSec`
plus 60 seconds, from the config in `HEAD`. If `T` ≤ 540 the session runs chunk and `--all`
mode in the foreground with the Bash `timeout` parameter set to `T` seconds; otherwise it uses
`run_in_background` and waits for the completion notice, without polling. Preflight is always
foreground. If a run ends with no report file at the report path (killed, crashed), or with
`error: "interrupted"`, that is handled like exit 2, and before running again the session
checks that no check command from the config is still running.

Per chunk, after the implementer reports `DONE` and before the orchestrating session's own
review (today's Step 1 item 2):

```
implementer DONE ──> run-guardrails (attempt k)
                        │ exit 0 ──> review, commit, tick (as today)
                        │ exit 1, k < maxAttempts ──> new implementer, brief adds
                        │                             "Guardrails: <report path>", k+1
                        │ exit 1, k = maxAttempts ──> PARKED: no commit, escalate to the user
                        │ exit 1 with unexpected-commit ──> PARKED at once, never retried
                        │ exit 2 ──> handled like today's BLOCKED
implementer STOPPED / BLOCKED ──> as today, never retried automatically
```

- **Sequential only.** When guardrails are configured, chunks are dispatched one at a time,
  whatever the doc's chunk notes say. The working tree then holds exactly one chunk's change,
  so a failure always belongs to one chunk.
- **Base.** Before every implementer dispatch (first, retry, or redispatch after STOPPED or
  BLOCKED) the session records `git rev-parse HEAD` as the base for the guardrail run that
  follows. Its own doc edits are already committed (above), so the base holds the agreed doc,
  and the chunk's uncommitted files stay in the working tree across attempts. Between
  recording a base and the guardrail run the session commits nothing.
- **Order after a pass.** Review; if the session makes a small fix, run the script again (see
  below); only then the session's doc edits (As-built from the implementer's report, the
  progress tick), then the chunk commit. The doc is not edited before the last guardrail run,
  or that run would fail with `doc-edited`.
- **`doc-edited`.** When a report has this failure the session runs
  `git checkout HEAD -- <doc>` itself. If it was the only failure, the session runs the script
  again with the same attempt number and no new dispatch; otherwise the other failures are
  handled as usual.
- **Attempt number.** Attempt `k` is 1 plus the number of guardrail runs for this chunk that
  ended in exit 1 (a run repeated after a `doc-edited`-only failure not counted). A redispatch after STOPPED or BLOCKED does not change it. Whenever the
  chunk's latest report is a `fail`, the next brief carries the `Guardrails:` line.
- **Report path.** `.claude/workflow/{TICKET}-guardrails-chunk-{n}.json` (machine-local), in
  the worktree's `.claude/workflow/` when there is one. Each attempt overwrites it.
- **Retry.** A retry keeps the working tree: the new implementer fixes forward from the report.
  The brief gains exactly one line, `Guardrails: <report path>`; nothing else is passed, in
  particular not the previous implementer's report.
- **Exit 2.** The script could not judge (bad config, unparseable table, a check command that
  cannot start). No retry and no commit. The session posts the `escalation-{n}-{k}` Jira
  comment if Jira is active, shows the user the summary, and resolves the cause with the user
  before running the script again with the same attempt number. An exit-2 run does not count
  against `maxAttempts`; its report is overwritten by the re-run.
- **Unexpected commit.** A run whose failure is `unexpected-commit` parks the chunk at once,
  whatever the attempt number: no implementer can repair it, and one told to "fix" it might
  rewrite history. The user decides what to do with the commit.
- **Escalation key.** `k` in `escalation-{n}-{k}` counts every escalation chunk `n` has had:
  STOPPED, BLOCKED, parked and exit 2 alike. The session derives it as today, from the keys
  already in the context file's `jira.commented` (the number of `escalation-{n}-*` keys, plus
  one); without Jira the key is not used. Review fixes (below) post no escalation comment;
  their outcome goes into the `Build review:` line and the existing `build-done` comment.
- **Parked.** The session posts the `escalation-{n}-{k}` Jira comment if Jira is active, shows
  the user the summary, and stops work on that chunk and all later ones. The user decides: fix
  by hand, change the doc, or change the guardrail (a protected path, so a human edit). When
  the user says the chunk is resolved, the session deletes the report file, records a new base
  and runs the script once more as attempt 1; only a pass is committed, and the chunk's tick
  reads `(attempts: parked)`.
- **A pass is valid only for the tree it ran on.** If the session changes any file after a
  pass (a small fix after its review), it runs the script again with the same base before
  committing. If that run fails it is a failed run like any other: the attempt number rises,
  and the session either fixes again itself when the fix is small or dispatches a retry, up
  to `maxAttempts`. The session's doc edits come after the last run (Order after a pass) and
  need none.
- **Resume.** A new `/wf-build` session finds the next unticked chunk as today. After Step 0
  the tree is either clean or the user has said its changed files belong to an interrupted
  attempt of that chunk:
  - Clean tree: delete any stale report file, start at attempt 1.
  - Interrupted attempt, no report: a dispatch was interrupted before its guardrail run. The
    session records `HEAD` as the base and runs the script on the tree as it is, as attempt 1.
  - Interrupted attempt and a report: first compare `HEAD` with the report's `base`. If they
    differ and `git diff --name-only <report base> HEAD` lists anything but the doc, something
    was committed that should not have been: park the chunk as for an unexpected commit.
    Otherwise the base is the current `HEAD`, and the report's `result` decides: `fail` →
    dispatch a retry with the next attempt number (parked if that exceeds `maxAttempts`);
    `pass` or `error` → run the script again with the same attempt number, since the tree may
    have changed since, and continue from its result as usual.
- **Attempts are recorded in the doc.** When the session ticks a chunk in Chunk progress it
  appends the attempt number of the passing run, for example
  `- [x] Chunk 2: … (attempts: 3)`, so the count survives a new session and the deletion of
  report files.
- **Review fixes (Step 2 item 3).** Fixes are numbered `m` = 1, 2, … in the order they are
  made. Before each fix the session records `HEAD` as the base. After the fix is in the working
  tree and before it is committed (as a fixup or a follow-up commit), the session runs chunk
  mode with `--chunk all`, that base, and report path
  `.claude/workflow/{TICKET}-guardrails-fix-{m}.json`. Scope is every chunk's rows because a
  review fix may touch any file of the ticket. Item 3 has the session add the finding to
  As-built before a dispatched fix; that edit is a doc-only commit made before the base is
  recorded. Attempts start at 1 for each fix and follow the same retry, park and exit-2 rules:
  after a failed run the session fixes again itself when that is small, or dispatches an
  implementer with the chunk the fix belongs to (as today) plus the `Guardrails:` line. A parked fix stays uncommitted, the session makes no
  further fixes and skips the second review pass, and it goes on to items 6 and 7 with the
  parked fix listed among the residual items in the `Build review:` line. Because nothing
  uncommitted is left behind by any fix that was not parked, each fix's base is simply `HEAD`
  at the moment it starts; the session neither commits nor autosquashes between recording it
  and the run.
- **End of build.** Step 2 item 6 first runs `run-guardrails.py --all` with report path
  `.claude/workflow/{TICKET}-guardrails-all.json`, directly (the stdout summary is already
  short). It then runs, as today, the test and static-analysis commands from `CLAUDE.md`,
  leaving out only a command whose text equals a check's `run` string. The configured checks
  may be a subset of what the project runs, so `--all` adds to that step and does not replace
  it.
- **Build review line.** Item 7's line keeps its commands part and gains the guardrail result
  at the end: `…; guardrails: PASS; attempts: 1=1, 2=3, 3=1` or
  `…; guardrails: FAIL <check id>; attempts: …`, where `n=k` is the number of attempts chunk
  `n` used, read from the Chunk progress lines (`n=parked` for a chunk that was parked and
  resolved by the user).

The implementer agent learns two things. For every dispatch: if `.claude/guardrails.json`
exists in the repo, do not edit the design doc at all; put deviations and doc gaps in the
report (the session records them), and a file the chunk needs but does not list is `STOPPED`,
as today. For a dispatch with the third brief line: read the report first, fix only what it
names, revert its own edits to protected paths, and never change a check, a baseline or the
config to get a pass. If the guardrail itself looks wrong (for example a scope failure on a
file the chunk plainly needs), or the failing check looks unrelated to the chunk's change (a
flaky test), that is `STOPPED`, not a change to the test.

### 4. Rule coverage: which rules have a check behind them
A rule can come from two sources, and each has an id:

- **Rule files** (ADRs). Every file matched by `ruleFiles` is one rule. Its id is its
  repo-relative path, for example `docs/adr/0012-aggregate-references.md`; its text is its
  first `# ` heading, else the file name. The maintainer's ADRs follow the adr-tools / MADR
  layout `docs/adr/NNNN-title.md`.
- **Prose rules** in `CLAUDE.md` and `.claude/rules/*.md`. A rule meant to be enforced gets an
  id in square brackets at the start of its list item, for example `- [ARCH-3] Aggregates
  reference other aggregates by id only.` Pattern: `[A-Z][A-Z0-9]*-\d+`. Ticket tags stay in
  parentheses, so the two never collide.

A prose rule is recognised on a line that, outside fenced code blocks, matches
`^\s*([-*+]|\d+[.)])\s+\[ID\]\s+(text)`: bulleted or numbered, at any indent. The rule
text is the rest of that line only.

A check names the ids it enforces in `rules`; an entry containing a `/` is a rule-file path,
anything else is a bracketed id.

An ADR that is no longer in force is left out of the report. Its status is read, in this
order, from the first of: a `status:` key in YAML frontmatter (MADR); the first non-empty line
after a `## Status` heading (adr-tools); a line starting `Status:`. The ADR is inactive when
that value, lowercased, starts with `superseded`, `deprecated` or `rejected`. No status found
means active.

A new `phiwer/scripts/check-rule-coverage.py` joins the sources and the checks and prints a
Markdown table with the header `| Rule | Text | Enforced by |`, one row per active rule sorted
by id; the last cell holds the enforcing check ids, comma-separated, or `prose only`.
Inactive ADRs are not in the table. After the table, if there is anything stale, it prints
the line `Stale mappings:` followed by one `- <check id>: <entry> (<reason>)` line each, with
reason `unknown id`, `missing file`, `not in ruleFiles` or `inactive`, and
`- duplicate id: <ID> (<file>, <file>)` for duplicates. It exits 1 when a check's `rules` names a bracketed id that no prose file defines, a path that
does not exist or is not matched by `ruleFiles`, or an inactive ADR, and also when the same
bracketed id is defined twice. Otherwise it exits 0.

Arguments: `--rules <path or glob>…` are the prose files; the script expands globs itself
(Python `glob`, recursive) and skips paths that do not exist. `--config <path>` is required
but the file may be absent. `ruleFiles` globs are matched, with the matcher from part 1, against
the output of `git ls-files --cached --others --exclude-standard` run in the current
directory (so ignored directories such as `node_modules/` are not walked; outside a git
repository the script exits 2). `--rules`
globs are relative to the current directory. A rule file's text is its first line starting
with `# ` after any YAML frontmatter. A file that is both passed in `--rules` and matched by
`ruleFiles` counts as both: its bracketed list items are prose rules and the file itself is a
rule. A bracketed id named by a check but defined only in a file not passed in `--rules` is
`unknown id`. The matcher is a small function
duplicated in both scripts, since they are standalone files. `/wf-close` runs it from the repo
root as `check-rule-coverage.py --rules CLAUDE.md '.claude/rules/*.md' --config
.claude/guardrails.json`. `/wf-close` Step 4 runs it next to the citation check and shows the prose-only
rules as candidates to convert. The code-reviewer is given the mapping as information only: a
check usually enforces part of a rule, so the reviewer keeps judging every rule, and for a
mapped rule looks at what the check plausibly does not cover.

### 5. Setup and docs
`/wf-init` gains one question, "Guardrails?", directly after the "Git worktrees?" question
(`phiwer/skills/wf-init/SKILL.md:302`), in full setup only (not in `upgradeOnly` mode). On yes
it writes a `.claude/guardrails.json` skeleton: `version: 1`, `maxAttempts: 3`, `checks`, and
`CLAUDE.md` and `.claude/rules/**` as `protectedPaths`. The checks are proposed by the
`/wf-init` session from the test and static-analysis commands in `CLAUDE.md` and the build
tool it detected in its Step 1; this is the session's judgment, not an algorithm, and the
user confirms or edits the list before the file is written. With no command found, `checks`
is `[]`. An existing file is never overwritten. The summary tells the user that guardrails
become active once the file is committed. The README documents
the file, the retry and park behaviour, the limit stated above, and that CI should run the same
commands and protect the same paths (for example with CODEOWNERS).

Planning gate 5 and the three templates gain this sentence, verbatim: "Each File cell holds
the full repo-relative path of every file the chunk creates, changes or deletes, each in
backticks, test files included; no abbreviations such as `.../x.md`." Existing projects add
guardrails by creating the config file by hand from the README example; `/wf-init`'s upgrade
mode does not ask.

## Alternatives

### A `guardrails` block in `project-config.json`
The natural place by the Jira precedent. Lost because that file is machine-local and gitignored
(`README.md:64`): colleagues and CI would not share the rules, and an agent's edit to it would
not show in any diff.

### Strengthen the code-reviewer instead
Add the architecture rules to its rubric with stricter wording. Lost because it stays a
language model judging: the ticket exists to remove probability from these rules.

### Claude Code hooks as the enforcement point
A `PreToolUse` hook that denies edits to protected paths and a `PostToolUse` hook that compiles
after each edit. Gives the fastest feedback, but hooks do not run in bare headless mode, a
shell command can bypass an edit hook, and compiling on every edit is slow. Not chosen as the
authority. May return later as fast feedback on top of the script.

### Write-lock `tests/**` and `docs/specs/**` wholesale
Simple to state. Lost because the implementer must write the chunk's tests and log deviations
in the doc (`phiwer/agents/implementer.md:27`, `:36`). A per-chunk allowlist from the doc keeps
both contracts.

### The script silently reverts forbidden edits
Lost: it hides the signal. A protected-path edit means the implementer tried to change a rule
to get through, which the next attempt and the user should see.

### Retry until green
Lost to the lesson in `tiers.md:42`: uncapped loops were this plugin's largest avoidable cost.

### Retry automatically on `STOPPED`
Lost: `STOPPED` means the doc is wrong or incomplete. Retrying teaches the implementer to work
around the plan. Only a failed guardrail is retried.

### Reset the working tree before each retry
Gives every attempt a clean start. Not chosen for the first version because fixing forward is
cheaper when the failure is small. Revisit if retries thrash (see Open questions).

### Check parallel chunks together
An earlier draft kept parallel dispatch and ran one check over the union of the chunks' rows.
Lost in `/wf-design` (goldfish round 1): with interleaved changes a failure cannot be assigned
to one chunk, so retries, attempt counts and parking all become ambiguous. With guardrails
configured, chunks run one at a time; parallel dispatch returns with the headless runner, which
can give each chunk its own worktree.

### Protected paths with no exemption
A chunk that lists a protected file would be stopped at preflight and the maintainer would
make that change by hand. Strictest. Rejected by the user on 2026-12-12 (critic finding 3): the
follow-up ticket has implementers write one architecture test per ADR inside a protected
directory. The approved doc's exact row authorizes the file instead, and preflight shows it.

### Read the Implementation table from the working tree
The first draft did. Lost to critic finding 1: the doc is always in scope, so an implementer
could add a row and pass. The table is read from the committed base.

### `--all` replaces the CLAUDE.md commands at the end of the build
The first draft did. Lost to critic finding 7: commands not configured as checks would
silently stop running while the build line says `guardrails: PASS`.

### The code-reviewer skips rules that a check enforces
The first draft did. Lost to critic finding 8: a check usually covers one clause of an ADR.

### Let the implementer keep editing the doc's As-built section
Round 1's fix kept it and read the table from the base. Lost to critic round 2, finding 1
(blocker): the session commits the doc before a redispatch, which carried an implementer's
table edit into the base. Comparing only the table against the base was the critic's
suggestion; rejected by the user on 2026-12-12 because a STOPPED outcome has no guardrail run
before the session commits the doc. With guardrails active the implementer does not edit the
doc at all.

### Let a doc row authorize growth of a shrink-only file
The follow-up ticket freezes new ArchUnit rules, which adds lines to the store. Not in this
ticket (user, 2026-12-12): growth stays a human edit, and the follow-up decides with the real
need in front of it. Listed under Out of scope.

### Split the ticket: script now, `/wf-build` integration with the runner
Proposed in `/wf-design` after the third critic round: the script is stable under review, the
interactive-session integration is not. Not chosen by the user on 2026-12-12, because nothing
would be enforced per chunk until the runner exists. Kept as the fallback (Open questions).

### Run guardrails once, at the end of the build
Cheapest. Lost because the chunk commits would already contain the violations, and feedback
would arrive after later chunks were built on them.

### Disable ArchUnit's baseline updates instead of a shrink-only path
ArchUnit can be told not to update its freeze store. Lost because it then also throws when a
tolerated violation is fixed (seen in a public Apache Flink issue, FLINK-33655, found by web
search on 2026-12-12; not reproduced). Shrink-only is tool-independent and allows fixes.

### Build the headless runner first
A script that owns the chunk loop and the commits would make the invocation deterministic too
and removes most of the orchestrating session's cost. Deferred, not rejected: it is a larger
change to how a build runs, and it needs this ticket's script as its gate anyway.

### A pre-commit hook that requires a pass stamp
The script would write a stamp for the tree it passed, and a git hook would refuse commits
without a matching stamp. Makes the invocation deterministic before the runner exists, but adds
a hook to every clone, needs an escape for human commits, and can be bypassed with
`--no-verify`. Rejected for this slice by the user on 2026-12-12: the runner ticket closes the
gap properly, and the limit is stated instead (Problem, Plan "What becomes deterministic").

### The script owns the commit, direct `git commit` denied
`run-guardrails.py --commit` would commit only on a pass, and the build session's permission
settings would deny a direct `git commit`. Rejected with the stamp, for the same reason; it
also rests on an unverified claim that permission rules hold in bare headless mode.

### Scope check with an always-allowed test-path pattern
A configured glob such as `src/test/**` would be in scope for every chunk, so docs need not
list test files. Rejected by the user on 2026-12-12: weaker, and it lets an implementer change
any test, including ones that guard other chunks. Test files are listed like any other file.

### Drop the scope check from this slice
Keeps the script independent of the doc format. Rejected: "change only the files listed for
your chunk" is exactly the prose rule this ticket exists to make a check.

## Out of scope
Follow-up tickets, in the order discussed. None is designed yet.
- Headless build runner: an external script that picks the next chunk, runs one `claude -p`
  per implementer, calls `run-guardrails.py`, commits and ticks progress, with one state file
  outside the worktree.
- Spec-declared architecture delta: the spec lists new ports, modules, module dependencies and
  aggregates in a machine-readable block, and the guardrail run fails on any undeclared one.
- Java starter for architecture rules. Decided in chat for the maintainer's Java projects, to
  be carried into that ticket: mark DDD building blocks with annotations
  (`@AggregateRoot`, `@Entity`, `@ValueObject`, for example from jMolecules); one aggregate and
  one root per package; a completeness rule that every class in a domain package carries
  exactly one marker; value objects are records, checked for deep immutability at compile time;
  aggregate roots return only immutable types; legacy violations go in a shrink-only baseline.
  Each ADR becomes a test named after it, with a deliberately violating fixture that proves the
  test fails.
- A structural validator for the planning gates, scripts for the mechanical parts of
  `/wf-close` and Jira, and Claude Code hooks for per-edit feedback.
- Recording guardrail outcomes in the token ledger.
- Authorized growth of a shrink-only file (needed when a new frozen architecture rule is
  added); until then it is a human edit.

## Implementation
Paths are relative to the repo root. The repo has no tests today; chunks 1 and 2 add the first
ones, run with `python3 -m unittest discover -s phiwer/scripts/tests`.

| Chunk | File | Change | Why |
|-------|------|--------|-----|
| 1 | `phiwer/references/guardrails.md` | New. Shared reference in the style of `phiwer/references/jira.md`: when guardrails are active (the config file exists), the config schema, glob semantics and authorization rule from Plan part 1, the script's three modes, fixed order, exit codes and report format from part 2, the doc-editing rule, how the session runs the script (timeout, background, no report), and the Step 0, ledger, preflight, base, attempt, retry, park and resume policy from part 3, the rule-id convention from part 4, and the stated limit that invocation is prompt-driven until a runner exists. | One source for `/wf-init`, `/wf-build` and `/wf-close`. |
| 1 | `phiwer/scripts/run-guardrails.py` | New, stdlib only. Implements Plan parts 1 and 2 exactly: the fixed config path, report deletion at start, signal handling, argument parsing for chunk, `--all` and `--preflight` mode (with `dirtyFiles`), check output through a temp file, config loading and validation, changed-file detection, protected (with authorization), shrink-only and scope steps, Implementation-table parsing from the base commit, sequential check execution with timeouts, the doc-untouched step, the after-check tests, config and doc read from commits, JSON report, stdout summary of at most 30 lines, exit codes 0, 1 and 2. | The deterministic verdict. |
| 1 | `phiwer/scripts/tests/test_run_guardrails.py` | New, `unittest`. End-to-end cases run the script as a subprocess in a temporary git repository; the glob matcher and table parser are tested directly by loading the script with `importlib.util.spec_from_file_location` (its file name has a hyphen, so it cannot be imported by name). The cases listed under Verification for chunk 1. | A deterministic tool needs its own proof. |
| 2 | `phiwer/scripts/check-rule-coverage.py` | New, stdlib only. Copies the glob matcher function verbatim from chunk 1's `phiwer/scripts/run-guardrails.py`. Arguments `--rules <files or globs…>` (prose rule files) and `--config <guardrails.json>` (read from the working tree here: this script is run by a person or `/wf-close`, not against an implementer). Implements Plan part 4 exactly: `[ID]` list items from the prose files, one rule per `ruleFiles` match with the status rule for inactive ADRs, the join with each check's `rules`, the Markdown table, exit 1 on a stale mapping (unknown id, missing path, inactive ADR), else 0. Missing config: prints every bracketed prose rule as `prose only`, exits 0. | Shows the backlog of unenforced rules. |
| 2 | `phiwer/scripts/tests/test_check_rule_coverage.py` | New, `unittest`, same loading approach as chunk 1's tests: the cases listed under Verification for chunk 2, plus one test that the glob matcher function's source text is identical in both scripts. | As above. |
| 2 | `phiwer/skills/wf-close/SKILL.md` | Step 4: after the citation check block, add a block that runs `check-rule-coverage.py` when `.claude/guardrails.json` exists (same `{SKILL_DIR}/../../scripts/` lookup and best-effort wording as the block above it), shows prose-only rules as candidates to convert, and treats exit 1 as something to fix with the user before committing rule changes. | Keeps the mapping honest at the point where rules change. |
| 2 | `phiwer/agents/code-reviewer.md` | In "Build the rule rubric first": if `.claude/guardrails.json` exists, read it; note in the rubric which rules a check's `rules` names. Keep judging every rule; for a mapped rule, look at what the check plausibly does not cover. | A check usually enforces part of a rule; the mapping informs the reviewer and does not replace it. |
| 3 | `phiwer/skills/wf-build/SKILL.md` | Step 0: add an item, after the item that enters the worktree, that tests whether guardrails are active (`git cat-file -e HEAD:.claude/guardrails.json`) and, when they are, reads `{SKILL_DIR}/../../references/guardrails.md` once, and performs the four Step 0 items of Plan part 3 (uncommitted design output, drift, preflight, clean tree); item 5 gains the rule that a drift commit is shown to the user and not ticked when guardrails are active. The "Checkpoint long builds" paragraph and Step 3 gain the rule that a ledger write is committed at once when guardrails are active. A short "How to run the script" paragraph carries the timeout and background rule. Step 1 also gains the "who edits the doc" rule, the order after a pass and the `doc-edited` handling. Step 1: insert the guardrail run between the implementer's `DONE` and the review, with the retry, park, unexpected-commit and exit-2 branches, the base, attempt-number and report-path rules, the attempts suffix on the progress tick, the wider meaning of `k` in the STOPPED and BLOCKED bullets' `escalation-{n}-{k}` text, the one-line brief addition, the re-run rule after any non-doc edit, the resume rule and the sequential-only rule (also stated in the paragraph on parallel dispatch at the end of Step 1), all from Plan part 3. Step 2: item 3 runs chunk mode with `--chunk all` before each fix is committed; item 6 runs `--all` before the CLAUDE.md commands when guardrails are configured; item 7's line gains the guardrail result and attempts per chunk. No behaviour change when the config file is absent. | The loop that uses the verdict. |
| 3 | `phiwer/references/jira.md` | In the comment-key table, the `escalation-<n>-<k>` row: `k` counts STOPPED, BLOCKED, guardrail-parked and guardrail exit-2 outcomes of the chunk. | Keeps the key definition in step with part 3. |
| 3 | `phiwer/agents/implementer.md` | Frontmatter `description`: append the sentence "On a retry after a failed guardrail run the brief has a third line, `Guardrails: <report path>`." "Before you start": the same optional third line. "While implementing" and "Deviations": if `.claude/guardrails.json` exists, do not edit the design doc; report deviations and doc gaps in the final report instead. New short section "When a guardrail report is given" with the rules in the closing paragraph of Plan part 3. | The implementer must know what a retry is. |
| 3 | `phiwer/skills/wf-design/references/gates.md` | Gate 5 pass test: add that each File cell holds full repo-relative paths in backticks, test files included. | Makes the scope check possible. |
| 3 | `phiwer/skills/wf-design/references/templates/default.md` | Implementation section: add the same sentence under the first paragraph. | Same. |
| 3 | `phiwer/skills/wf-design/references/templates/frontend.md` | Same sentence. | Same. |
| 3 | `phiwer/skills/wf-design/references/templates/ddd-hexagonal.md` | Same sentence. | Same. |
| 4 | `phiwer/skills/wf-init/SKILL.md` | Step 4: a "Guardrails?" AskUserQuestion after the worktree question, full setup only; on yes, write the skeleton from Plan part 5 after showing the proposed checks; never overwrite an existing file. Step 7 summary: one line, `Guardrails: configured (.claude/guardrails.json, {N} checks; active once committed)` or `Guardrails: not configured`. | Setup. |
| 4 | `README.md` | New "### Guardrails" section after the "### Config" section (before "### Jira"): purpose, the config file with the example, retry and park behaviour, preflight and authorized protected paths, that the implementer does not edit the doc, the rule-id convention and coverage report, the stated limits (prompt-driven invocation; changes hidden from `git status`; shrink-only growth is a human edit), and the CI advice. The table under "## The flow": note the guardrail run in the `/phiwer:wf-build` row. | Users learn it exists and what it does not guarantee. |
| 4 | `phiwer/.claude-plugin/plugin.json` | `version` → `2.13.0`. | Release. |

Chunk notes: 2 and 3 each depend on 1 (config schema and reference file). 2 and 3 touch
different files and can run in parallel. 4 depends on 1–3.

### Chunk progress
Ticked by /wf-build after each chunk is reviewed and committed; this is how a new session
knows where to resume.
- [x] Chunk 1: guardrails reference, run-guardrails script and its tests
- [x] Chunk 2: rule coverage script, wf-close and code-reviewer integration
- [x] Chunk 3: wf-build loop, implementer brief, File-cell rule in gate 5 and templates
- [x] Chunk 4: wf-init question, README and version bump
- Build review: CLEAN after 1 pass(es) on 6884eb5..00eadaf; `python3 -m unittest discover -s phiwer/scripts/tests` green (52 tests). A first reviewer run that read only part of the doc and script was discarded and repeated in full; no CLAUDE.md commands exist in this repo.

## Verification
- Chunk 1, as unit tests in temporary git repositories:
  1. Clean pass: listed files changed, all checks exit 0 → exit 0, `result: pass`.
  2. A failing check → exit 1; the report names the check id and holds the output tail; later
     checks did not run.
  3. A changed protected file → exit 1, `kind: protected`; no check ran.
  4. `.claude/guardrails.json` changed, and separately newly created, while not listed in
     `protectedPaths` → exit 1, `kind: protected`.
  5. Shrink-only file: a removed line passes; an added line fails; a new untracked file fails
     with its line count; a deleted file passes; a shrink-only path that also matches
     `protectedPaths` is judged as shrink-only.
  6. A changed file not listed for the chunk → exit 1, `kind: scope`. The doc itself changed →
     exit 1, `kind: doc-edited`, and no `scope` failure for it. An untracked new file that is listed → pass. A deleted listed file → pass. A rename
     with only the new path listed → scope failure on the old path. A file under
     `.claude/workflow/` → ignored.
  7. `--chunk all` accepts a file listed for any chunk; `--chunk 2` rejects a file listed only
     for chunk 3.
  8. Usage errors, each exit 2 with `result: error` in the report: no Implementation table; a
     non-integer Chunk cell; a File cell without a backticked token; a token starting with `/`
     or containing `..`; `--chunk 9` with no rows; config missing from the base commit; config with `version: 2`,
     with duplicate check ids, with `maxAttempts: 0`. With bash available (skip otherwise): a
     check command that does not exist → exit 2.
  9. A check that exceeds `timeoutSec` → exit 1, `timedOut: true`, and the script returns
     within a few seconds of the timeout. (The Windows kill path is not tested in this repo's
     tests, which run on POSIX; accepted.)
  10. Glob matcher, directly: the four examples in Plan part 1, plus `?`, a backslash pattern
      normalised to `/`, and case sensitivity.
  11. Two runs on the same tree produce identical reports apart from `seconds`.
  12. `--all` runs the checks and ignores protected, shrink-only and scope, and needs no `--doc`.
  13. `HEAD` differs from `--base` → exit 1, `kind: unexpected-commit`; no other step ran.
  14. Shell selection: with `CLAUDE_CODE_GIT_BASH_PATH` set, that binary is used; without it
      and with `bash` on `PATH`, `bash` is used; the report's `shell` field says which.
  15. The stdout summary is at most 30 lines with 40 scope failures and with a check that
      prints 500 lines, and its last line is the `report:` line.
  16. A table File cell holding a glob (`src/*.py`) puts matching files in scope.
  17. Table from base: a row added to the working-tree doc but not committed does not put its
      file in scope (exit 1, with `doc-edited` and `scope`); the same row committed before
      `--base` does.
  18. Authorization: a protected file listed as a literal token for the chunk passes and is in
      `authorizedProtected`; listed only for another chunk, or only matched by a glob token, it
      fails `kind: protected`; a token `.claude/guardrails.json` → exit 2.
  19. A check that creates an untracked, non-ignored file, and one that modifies a tracked
      file → exit 2, `error: check-changed-tree`, path in `changedByChecks`; a check that
      writes only to a gitignored path → pass. A check that removes a line from a shrink-only
      file → pass, even when that file is not listed for the chunk; a check that adds a line
      to one → exit 1, `kind: shrink-only`.
  20. Preflight: valid config and table → exit 0; reports a literal protected token under
      `authorizedProtected` and a bare non-existent root name under `warnings`; a broken table
      → exit 2.
  21. Status handling: a copy counts as its new path only; an unmerged path → exit 2; a path
      under `.claude/worktrees/` is ignored; a shrink-only file not listed for the chunk →
      `kind: scope`.
  22. An unwritable `--report` path keeps the verdict's exit code.
  24. Preflight lists an uncommitted unrelated file under `dirtyFiles` and still exits 0.
  25. A stale file at `--report` is gone after a run that exits 2 before judging; `SIGTERM`
      during a long check → exit 2, `error: interrupted`, and the check's process is no longer
      running.
  26. A check that starts a background process holding its output open (`sleep 30 &`) and
      exits 0 → the script returns promptly with a pass.
  23. Config from the commit: a working-tree edit of `.claude/guardrails.json` that removes a
      failing check does not change the verdict (the check still runs and fails, and the edit
      is a `protected` failure); a config that exists only in the working tree → exit 2.
- Chunk 2, as unit tests: a rule with an id named by a check shows that check; a rule with an
  id named by none shows `prose only`; a config id no rule defines → exit 1; a parenthesised
  ticket tag is not read as a rule id; no config → all `prose only`, exit 0. Rule files: an ADR
  matched by `ruleFiles` and named by a check shows that check; one named by none shows
  `prose only`; a `rules` path that does not exist → exit 1; status `superseded` in MADR
  frontmatter, `Superseded by …` under `## Status`, and a `Status: Deprecated` line each make
  the ADR inactive (left out of the table; named by a check → exit 1); an ADR with no status
  is active. A `rules` path that exists but is not matched by `ruleFiles` → exit 1; a bracketed
  id defined twice → exit 1; an `[ID]` inside a fenced code block is not a rule; a numbered
  list item with an `[ID]` is a rule.
  `grep -n "check-rule-coverage" phiwer/skills/wf-close/SKILL.md` and
  `grep -n "guardrails.json" phiwer/agents/code-reviewer.md` both hit.
- Chunk 3: `grep -n "run-guardrails" phiwer/skills/wf-build/SKILL.md` hits in Steps 1 and 2;
  `grep -n "Guardrails:" phiwer/agents/implementer.md phiwer/skills/wf-build/SKILL.md` hits
  both; `grep -n "preflight" phiwer/skills/wf-build/SKILL.md` hits in Step 0; `grep -n "parked" phiwer/references/jira.md` hits; `grep -c "repo-relative" phiwer/skills/wf-design/references/templates/*.md` is at least
  1 per template; `head -n 1` of the changed skill and agent files is still `---` and their
  frontmatter keys are unchanged (`git diff` shows no change above the second `---`, except
  the implementer's `description`).
- Chunk 4: `python3 -m json.tool phiwer/.claude-plugin/plugin.json` succeeds and shows 2.13.0;
  `grep -n "guardrails" README.md phiwer/skills/wf-init/SKILL.md` hits both.
- End to end (after chunk 4, manual, fresh sessions with the plugin loaded from the working
  tree, in a scratch repo with one trivial check and one protected file): a normal chunk
  passes and is committed with `(attempts: 1)` on its tick; a chunk whose doc makes the check
  fail is retried and parked after `maxAttempts` with no commit made; a chunk that edits the
  protected file fails with `kind: protected`; a doc whose chunk lists the protected file
  shows it in the preflight notice and passes; an implementer that edits the doc gets
  `doc-edited` and the doc is restored; a build started with an uncommitted doc and ledger
  commits both in Step 0, and one started with an unrelated uncommitted file asks before
  dispatching; with `.claude/guardrails.json` removed, `/wf-build` behaves exactly as
  version 2.12.1.
- Must not change: `/wf-design`, `/wf-build` and `/wf-close` for projects without
  `.claude/guardrails.json`; existing `project-config.json` files; the two existing scripts;
  the token ledger format.

## Decisions log
- 2026-12-12: ticket `WF-3`, tier large (changes the build-loop contract for every opted-in
  project; first executable checks in the plugin).
- 2026-12-12: guardrails before the headless runner (architecture control is the priority;
  the runner needs this script as its gate).
- 2026-12-12: the invocation gap is accepted and stated, not closed in this slice; Problem
  narrowed to a deterministic verdict.
- 2026-12-12: Problem wording agreed (gate 1).
- 2026-12-12: chunk mode diffs against a `--base` recorded before dispatch and fails with
  `unexpected-commit` if `HEAD` moved.
- 2026-12-12: check commands run under Git Bash / `bash` when found, else the platform shell;
  no config key.
- 2026-12-12: CI runs the same commands; the script is not copied into projects. Guardrail
  outcomes in the token ledger stay out of scope.
- 2026-12-12: `maxAttempts` 3 and fix-forward retries are accepted as guesses until there is
  failure data (accepted risk).
- 2026-12-12: the maintainer's rules are ADR files (`docs/adr/NNNN-title.md`). Rule files are
  configured with `ruleFiles` and identified by repo-relative path; superseded, deprecated or
  rejected ADRs are left out of coverage. The `[ID]` convention stays for prose rules.
- 2026-12-12 (after goldfish round 1): with guardrails configured, chunks are dispatched
  sequentially; review fixes are checked with `--chunk all` before they are committed; exit 2
  is handled like BLOCKED; glob grammar, table parsing, config validation, timeouts, report
  and summary formats, and resume behaviour are specified in Plan parts 1–3.
- 2026-12-12 (critic round 1, all findings accepted by the user): table read from the
  committed base; a check that changes the tree is a script error; preflight mode before the
  first dispatch; an exact doc row authorizes a protected path (user's choice);
  `unexpected-commit` is never retried; `--all` adds to the CLAUDE.md commands; the reviewer
  keeps judging mapped rules; `.claude/worktrees/` is ignored; STOPPED does not consume an
  attempt.
- 2026-12-12: goldfish cap (3 rounds) reached with round 3 reporting edge-detail gaps; they
  were fixed in the doc without a further goldfish round, and the user accepted that residue.
- 2026-12-12 (critic round 2, cap reached; user allowed one extra critic round): with
  guardrails active the implementer never edits the doc and `doc-edited` is a failure; config
  and doc are read from commits; checks may shrink shrink-only files, which are exempt from
  scope; growth of shrink-only files is deferred; drift ticks go to the user; flaky checks and
  hidden git state are accepted limits. Finding 12 (doc under a protected path) is moot, since
  only the session edits the doc and its edits are not judged.
- 2026-12-12 (extra critic round 3: 1 blocker, 2 major, 2 minor; all accepted): Step 0
  commits doc, ledger and assets on a fresh build and otherwise asks; preflight reports dirty
  files and the user decides before any dispatch; ledger writes are committed at once; the
  script is run with a sized Bash timeout or in the background and "no report" is an error;
  check output goes to a temp file; the config path is fixed. The user chose to approve with
  these fixes unreviewed rather than split the ticket or run a fourth critic round.
- 2026-12-12: scope check is strict; every changed file, tests included, must be listed with a
  full repo-relative path.

## Open questions
None open. Accepted residue (gate 6 passed on the user's explicit acceptance, caps reached):

- The fixes for critic round 3 (Step 0 commits, clean-tree question, how the script is run,
  temp-file output, fixed config path) have not been seen by a critic or a goldfish. Three
  critic rounds each found a new blocker or major in the `/wf-build` integration (Plan part
  3), so more are likely there. The end-to-end verification in a scratch repo is the planned
  detector, and the feature is opt-in. If chunk 3 turns out to be unworkable, the fallback is
  to ship chunks 1, 2 and 4 and move the per-chunk integration to the headless-runner ticket.
- The script itself (Plan parts 1, 2 and 4) drew only minor findings in rounds 2 and 3.
- Close (2026-12-13), accepted by the user: the end-to-end verification in a scratch repo
  (fresh sessions, plugin loaded from the working tree) was not run. The `/wf-build` guardrail
  loop of chunk 3 is therefore reviewed against the plan but has never executed. Watch the
  first real use; the fallback above still applies.

## As-built
Filled in after implementation: deviations from the plan and why, and anything a future
reader would otherwise be misled by.

- Chunk 1: `--base` may be abbreviated; the script resolves it with `git rev-parse --verify
  <base>^{commit}` (not a commit: exit 2) and the report's `base` holds the full sha, so the
  `HEAD` comparison in step 1 is exact.
- Chunk 1: `--attempt` must be an integer ≥ 1 (argparse error otherwise); the plan only said it
  is copied into the report.
- Chunk 1: shrink-only counting uses `git diff --numstat --no-renames HEAD -- <path>`, so a
  user's `diff.renames` setting cannot change the count.
- Chunk 1: `checksRun` lists every check that ran, the failing one included (with `exit`, `null`
  on timeout); the plan's example showed only the passing one and did not say.
- Chunk 1: stdout details the plan left open: a PASS adds one line `checks passed: N`; preflight
  prints one line per entry (`authorized protected: chunk n: path`, `warning: …`, `dirty: path`);
  an ERROR for `check-changed-tree` adds `changed by checks: <path>` lines; all within 30 lines.
- Chunk 1: Verification case 4's "newly created" config is tested as the file removed from the
  index and present untracked, since chunk mode needs the config in the base.
- Chunk 1: preflight's `authorizedProtected` follows the plan literally (any literal token
  matching `protectedPaths`), so a token that also matches `shrinkOnlyPaths` is listed there
  although chunk mode treats such a file as exempt, not authorized.
- Chunk 1: the search for the Chunk|File table after `## Implementation` does not stop at the
  next heading, and table rows may be indented.
- Chunk 1: a background process that a check leaves running is not killed once the check itself
  has exited normally; only a timeout or a signal kills the process group.
- Chunk 2: `check-rule-coverage.py` validates the config only as far as it reads it (`checks`
  as objects with a string `id`, `rules` and `ruleFiles` as string lists); unreadable JSON or a
  wrong type there is exit 2 with a message on stderr. The plan defined only exits 0 and 1 and
  exit 2 outside a git repository.
- Chunk 2: `git ls-files` is called only when `ruleFiles` is non-empty, so without rule files
  (or without a config) the script also works outside a git repository.
- Chunk 2: a `rules` path counts as mapped only when it is one of the listed (`git ls-files`)
  files matched by `ruleFiles`; an existing file that is gitignored or not matched is
  `not in ruleFiles`. Paths are compared literally (no `./` normalisation).
- Chunk 2: a bracketed id defined twice keeps one table row per definition (both get the
  mapping); `--rules` paths are de-duplicated after `normpath`, so passing the same file twice
  is not a duplicate. `|` in rule text is escaped as `\|`. Fenced blocks are recognised by
  lines starting with ```` ``` ```` or `~~~`. `--rules` defaults to no files.
- Chunk 2: in `/wf-close` the coverage block uses `if/else` instead of the citation block's
  `[ -f ] && … || echo` form, so that exit 1 is not reported as "script not found"; exit 2 is
  reported and does not block the close.
- Chunk 3: in `/wf-build` the guardrail Step 0 work is item 7, after the Jira item, not a new
  item directly after the worktree item: it needs the doc and Chunk progress read (items 4–5),
  and appending keeps the existing numbering (`Step 0.6` is referenced in Step 1). Item 5's drift
  rule forward-references item 7's test. Step 1's items are renumbered (new item 2 is the
  guardrail run; review is 3, outcomes 4, continue 5), and the parked outcome is a fourth bullet
  under item 4. The "who edits the doc" and resume rules are paragraphs at the top of Step 1.
- Chunk 3: if `run-guardrails.py` is not found at `{SKILL_DIR}/../../scripts/` while guardrails
  are active, `/wf-build` tells the user and dispatches nothing (the plan did not say; the other
  scripts are best-effort, but a silent skip would defeat the guardrail).
- Chunk 3: a re-run after the session's own small fix keeps the same attempt number (the pass did
  not raise it); only a failing re-run raises it, as the plan's attempt rule implies.
- Chunk 3: the implementer gets a short "Before you start" paragraph naming the two- or
  three-line brief, and its report's "Deviations logged" line says that with guardrails the
  deviations are listed for the session to log.
- Chunk 3: the plan does not say how an `--all` run that ends in ERROR (exit 2) appears in the
  `Build review:` line; `/wf-build` documents only `guardrails: PASS` and `FAIL <check id>`.
- Chunk 3: the implementer's "When a guardrail report is given" section tells it to revert a
  file with a scope failure unless the chunk plainly needs it (then `STOPPED`); the plan named
  only protected paths for reverting.
- Chunk 4: `/wf-init` does not ask "Guardrails?" when `.claude/guardrails.json` already exists
  (it says so and counts that file's checks for the summary); the checks are confirmed with a
  second question ("Use them" / "Edit them"). The Step 7 `Guardrails:` line is also shown in
  `upgradeOnly` mode, read from an existing file. In `localOnly` mode the file is not added to
  `.git/info/exclude`, since it only works when committed. Step 2's list of questions never
  batched with the agent question gains "guardrails".
- Chunk 4: the README's guardrails example is the plan's (ADR paths in `rules`); the reference
  file's example uses one ADR path and one prose id. The `/wf-build` row in "The flow" links to
  the new section.
- Build review: `--all` mode also fails on lines added to a shrink-only file in a dirty tree,
  because step 8 re-runs the shrink-only step on the final tree; at the end of a build the tree
  is clean, so this does not show.
- Build review: the check-changed-tree comparison hashes a directory entry in `git status` (an
  untracked nested repository or a submodule) as the constant `dir`, so a check that rewrites
  files inside one is not detected.
- Close: after the build, the README's Guardrails section was rewritten to list every config key
  (table with defaults), the shell and glob rules, the protected-path and scope rules, and every
  option and exit code of `run-guardrails.py` and `check-rule-coverage.py`. This goes beyond
  chunk 4's row, which asked for a shorter section.
- Close: files changed against the Implementation table: only the ledger
  `docs/specs/token-ledger/WF-3.csv` (design output, committed by the build) is not listed.
  Verification: chunk 1 and 2 cases are covered by the 52 unit tests (the build reviewer mapped
  the test names to cases 1-26 and the chunk 2 list; the Windows kill path is excluded by the
  doc); the chunk 2-4 greps, the frontmatter check, version 2.13.0 and "existing scripts
  unchanged" were re-run at close and pass.
- Changed by CW-4 (docs/specs/archive/cw/cw-4-commit-gate.md): the stated limit that the session can skip the script is gone; a hook refuses a commit
  without a pass.
- Changed by CW-6 (`docs/specs/archive/cw/cw-6-implementers-commit.md`): the implementer runs the guardrails, repairs what fails in its own context and commits the chunk; `/wf-build` no longer does.

## Retrospective
- **Doc gaps found at build:** the plan placed the `/wf-build` Step 0 guardrail work "after the
  worktree item", but it needs the doc and progress read by later items (caught by the chunk 3
  implementer, logged, resolved by appending as item 7). Missing-script behaviour, `/wf-init`
  with an existing config, and the `--all` ERROR line in the build review were unspecified
  (caught at chunk 3, chunk 4 and the build review). All were small and resolved without a STOPPED.
- **Went well:** four chunks, each DONE on the first dispatch, zero escalations; the strict
  File-cell rule and table-from-commit design gave the implementers an unambiguous scope.
  Cause: three critic rounds had already hardened the script's contract.
- **To change:** the first code-reviewer run read only part of the doc and script and said so;
  it was discarded and repeated with an instruction to read everything. Cause: a 1050-line doc
  truncates in a single read. Brief reviewers to read large docs in parts.
- **Risk carried:** the prompt-driven `/wf-build` integration, where the critic rounds kept
  finding problems, was never run end to end (see Open questions).
- **CLAUDE.md candidates:** none; this repo has no CLAUDE.md or `.claude/rules`.

## Token Usage (all phases)

| phase | subagents | output (non-cached) | total tokens |
|-------|----------:|--------------------:|-------------:|
| wf-design | 7 | 316,609 | 13,543,531 |
| wf-build | 6 | 252,151 | 15,397,949 |
| wf-close | 6 | 267,268 | 18,745,579 |
| **grand total** |  | **836,028** | **47,687,059** |

_"output (non-cached)" is generated tokens, which are never served from cache; the remainder of each phase's total is input, the bulk of it cache reads._
