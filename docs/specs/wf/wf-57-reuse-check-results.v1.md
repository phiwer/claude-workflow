---
type: Spec
spec_format: 1
id: WF-57
version: 1
---

# Do not run a check again while nothing it checks has changed

## Design gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too)

## Problem
A build runs the project's checks many times on code that has not changed since they last passed. In utopia-game the factory's
own check runs took 25.6 of the 49 minutes of SF-203, and 39.6 of the 107 minutes of SF-202. The developer waits for that time
and learns nothing from it. The builder also runs every check itself in each chunk, right before the factory does. The
finished code still has to be proved by every check, as today.

## Context
**Where checks run today.** The checks are those of `.factory/guardrails.json` and those under `## Checks` in the spec.
`against_repo.all_checks` lists both.

| When | Code | Which checks |
|---|---|---|
| `factory check --run-checks` | `against_repo.baseline` | all; new ones have to fail, the others to pass |
| `factory approve` | `against_repo.baseline` | the same |
| Start of a build, step `preflight` | `_preflight` in `factory/steps.py`, `against_repo.baseline` | the same, unless a chunk is finished or work is resumed |
| After each attempt at a chunk, step `guardrails` | `_guardrails` in `factory/steps.py`, chunk mode of `phiwer/scripts/run-guardrails.py` | those that are due (`against_repo.not_due` gives the others); stops at the first failure |
| Then, in the same step | `proof.prove` | the new checks that became due, with the chunk's code set back; they have to fail |
| End of the build, step `verify` | `_checks` in `factory/steps.py`, `--all` mode of the script | all; does not stop at a failure |
| `factory close`, only when commits followed the build | `_verify` in `factory/close.py` | all |

The script is a program of its own. The factory tells it through a scope file (`write_scope`) which checks to leave out
(`skipChecks`, project checks only) and which of the spec's checks to add (`extraChecks`). `--all` mode ignores `skipChecks`
today. The script's report has `checksRun`, a list of `{"id", "exit", "seconds"}`, and becomes the step's `output`;
`_criteria` in `factory/report.py` reads the column `Now` from the `checksRun` of `verify`.

**The builder.** `_progress_text` in `factory/steps.py` writes the file `Progress:` with the list `# Checks that chunk <n> has to
pass`, every check that is due, and `factory/prompts/implementer.md` tells the builder to run them. In all 9 chunks of SF-202
and SF-203 the builder reported that it ran the complete Java and frontend suites, also for a chunk that changed only
documents.

**What it costs**, in minutes, from the run records:

| | SF-203, 4 chunks | SF-202, 5 chunks |
|---|---|---|
| The whole build | 49.1 | 106.6 |
| Start of the build, on the code that was just approved | 2.9 | 5.4 |
| Final round, on the code of the last chunk | 6.2 | 4.7 |
| Frontend checks after the chunks; no chunk touched `frontend/` | 6.4 | 7.8 |

Discovery this comes from: none

Earlier specs this builds on, with what each still says that matters here:
- WF-14 (`docs/specs/wf/wf-14-immutable-spec.md`): the scope file, the checks before the build and the final round. Changed by
  this: `--all` with a scope file now leaves out the checks under `skipChecks`, and `verify` no longer runs a check that passed
  on the same files.
- WF-31 (`docs/specs/wf/wf-31-prove-new-tests.v1.md`): the proof of new checks. Still holds, and its runs are never reused.

## Plan
One rule: **a check that passed is not run again in a build while its command and the files it checks are the same.**

**The files.** Before a step runs checks, the factory takes the file list of the working tree: path, mode and git's content hash
of each file that is tracked, or new and not ignored. Left out are the ticket's design output (`progress.is_design_output`), as
in the proof, and paths under `guardrails.DROPPED_PREFIXES`. An uncommitted chunk and the same chunk after its commit give the
same list.

**The key.** A check's *full key* is a hash over its id, its command, the shell and the whole list. A project check can have
`paths` in `.factory/guardrails.json`, globs for the files it depends on. It then also has a *narrow key*, over the same things,
the globs, and only the files that match them.

**In a build** the `Run` object keeps the keys of the checks that passed, in memory only.

| Step | A check is not run when it passed earlier in this build with |
|---|---|
| `preflight` | see below |
| `guardrails` | the same full key or the same narrow key |
| `verify` | the same full key |

```mermaid
flowchart LR
    approve[factory approve] -- results file --> pre[preflight]
    pre -- keys of passed checks --> chunks["guardrails, per attempt:<br/>full or narrow key"]
    chunks -- keys of passed checks --> verify["verify:<br/>full key only"]
```

So after a chunk that changed no file under a check's `paths`, that check is not run. `verify` ignores `paths`: it runs every check that
did not pass on exactly these files, normally the ones that were left out after the last chunk. Globs that are too narrow are
found there, and the build then fails as it does today when `verify` fails.

Only a check that really ran and passed adds its keys, both of them. One that was left out adds nothing: had it been left out by its narrow
key, a full key would make `verify` skip it. A pass also counts when the attempt then fails for another reason, such as a later
check, `shrink-only`, `impact` or `unproven`.

**From the approval to the build.** `factory approve` writes the results it got, with their full keys, to
`.factory/runs/checks.json` in the checkout, which git ignores. `preflight` takes a result from there, whatever its age, when the
full key is the same and the result is the expected one: `pass`, or for a new check `fail` or `not started`. The other checks run.
What passed, taken from the file or run, counts as passed in this build, with both keys: the full key was the same, so nothing was
left out on the word of `paths`. The build reads the file only in `preflight`, before a
builder has started, and never writes it. A build that goes on after finished or resumed work runs no checks in `preflight`,
as today, and does not read the file either.

**What a person sees.** A check taken from the approval has `, not run again` after its text in the first step. In the other two steps the
build prints a line (`run.log`) before it starts the script, with the ids in the order of `all_checks`, and no line when nothing is left out:
```
        Not run again, nothing they check has changed: frontend-types, frontend-tests
```
The factory then adds the checks that were left out to `checksRun`, in the order of `all_checks`, as
`{"id": ..., "exit": 0, "seconds": 0, "reused": true}`: in `verify` when the script gave `pass` or `fail`, in `guardrails` only when it gave `pass`.
This goes by the script's own result and happens before the search for removed names and the proof, which may still fail the attempt. When
the script gave `fail` in `guardrails`, the list stays as it wrote it. So the build report still gives each criterion its result.

**The builder** gets two lists in place of one: the due checks that its chunk's criteria name, which it runs, and the other due checks,
which the factory runs after it. After a failed attempt, when the brief has a `Guardrails:` report, the first list has every due check and
the second is empty: the script stops at the first failing check, so a builder that ran only its own would learn of the others one
attempt at a time.

## Assumptions
- A1 [verified: `factory/steps.py`, `factory/engine.py`]: Between the checks of the last chunk and `verify` the default workflow
  does only the proof, which puts the files back, and the commit, so `verify` sees the same files.
- A2 [verified: `factory/against_repo.py`, `factory/progress.py`]: `not_due` is empty for the last chunk, so that chunk's
  `guardrails` step has every check due, and a pass means that each one passed or was left out by its narrow key.
- A3 [accepted]: Within one build, what is not in the file list stays good enough: files that git ignores, installed packages,
  Docker, and the commits themselves for a check that reads git's history. If wrong: a check that would now fail counts as passed
  until CI runs it, or
  `factory close` when the branch was rebased or got commits after the build; do not add these things to the key.
- A4 [accepted]: The same holds from the approval to the build, however long that is. If wrong: the first chunk's checks fail or
  cannot start, after one builder was paid for.
- A5 [accepted]: A builder could write a false `.factory/runs/checks.json` for a later build. If wrong: it can hide a check that fails
  before that build or after its chunks, but not in `verify`, whose full keys cover the built files.
- A6 [verified: `factory/tests/test_build.py`, `factory/tests/test_factory.py`, `factory/tests/test_output.py`, `factory/tests/test_docs.py`, `phiwer/scripts/tests/test_run_guardrails.py`]:
  A throwaway version of this plan ran against all existing tests. Only the tests that the chunks name failed.

## Decisions
- D1: One rule about unchanged files over three separate features (skip the final round, skip by glob, trust the approval),
  because one key covers all three and says exactly when a result counts.
- D2: `verify` ignores `paths` over trusting it to the end, because globs that are too narrow would then never be found.
- D3: The approval's results count whatever their age over a limit of an hour or running them always, because the user prefers the
  time saved to an early sign that the machine has changed.
- D4: Results in a file in the checkout over the committed approval file, because another machine has not shown that the checks
  work there.
- D5: Passes within a build in memory over a file, because the builder can write files.
- D6: A build resumed or continued starts without known passes over reading the earlier run's records, because a person or a
  builder may have changed anything in between.
- D7: The builder runs the checks of its own criteria over all due checks, because the factory runs all of them right after it. A
  failure elsewhere then costs another attempt, and only one, because the next builder runs all due checks.
- D8: Checks still run one after another over running some at the same time, because that needs a setting for which may overlap
  and gains up to a minute per round.
- D9: The time per check stays in the run records over a column in the build report, because WF-33 is about such numbers.
- D10: That a check with `paths` neither needs nor makes files for another check is a documented rule over a check by the factory, because
  the factory cannot see what a command reads and writes.

## Interfaces
New module `factory/reuse.py`:
- `FILE = ".factory/runs/checks.json"`
- `files(root, spec_id, config) -> {path: "<mode> <hash>"}`: the file list. It copies git's index to a temporary folder with `shutil.copy2`,
  because git needs the index's modification time to notice an edit within the same second, runs `git add -A` and
  `git ls-files -s -z` with `GIT_INDEX_FILE` set to the copy, and leaves the real index alone. The path of the index comes from
  `git rev-parse --path-format=absolute --git-path index`; without an index it starts from none.
  A git call that fails raises `FactoryError`, as everywhere: the commit of the chunk would fail on it too.
- `key(check, listed, paths=None) -> str`: the full key, or with `paths` the narrow one. `check` is an entry of
  `against_repo.all_checks`, the shell is `guardrails.select_shell()`, globs match with `guardrails.glob_match`.
- `keys(check, listed) -> set`: the full key, and the narrow one when the check has `paths`.
- `save(root, checks, listed, results)` and `load(root) -> {check id: {"key", "result"}}`, for `checks.json`:
  `{"version": 1, "results": {"tests": {"key": "<hash>", "result": "pass"}}}`. `save` also writes `.factory/runs/.gitignore` with
  `*`, as `engine.Run` does, and replaces an earlier file whole.

Changed:
- `common.git(..., env=None)`: passed on to `subprocess.run`.
- `engine.Run` gets `passed = set()`, the keys.
- `against_repo.baseline(root, spec, log=print, known=None)`: `known` is `{check id: result}`; these are not run and are in the
  results like the others.
- `_progress_text(run, chunk, retry=False)` in `factory/steps.py`: `retry` is true when the step has `feedback`.
- `write_scope(run, path, chunk=None, reused=())` in `factory/steps.py`: leaves the ids in `reused` out, project checks through
  `skipChecks` and the spec's own by not adding them to `extraChecks`.
- `guardrails.load_config`: each check has `paths`, a list or `None`. `load_scope` with `checks_only` also returns `skipChecks`, `[]`
  when the key is missing; any other value than a list of strings is a bad scope file, exit 2, as in chunk mode.

Do not change the script's command line, and do not let the script know about keys or reuse.

## Edge cases
- default: when it is not certain that a result still holds, run the check
- `.factory/runs/checks.json` is missing, cannot be read, is no valid JSON, or has another version or shape, also in a single entry: the whole
  file counts as missing, so every check runs, and nothing is said about it
- `paths` is there but is `null`, no list, an empty list, or has an item that is no string or is empty: invalid config, as for the other keys: `invalid config: check <id>: paths must be a
  non-empty list of strings`
- the globs match no file: the narrow key is the same after every chunk, so the check runs again only in `verify`
- a new check with `paths` that becomes due: it failed before the build, so no pass is known and it runs
- an attempt fails: checks that passed before the failing one count as passed on those files; the checks after it do not
- a check changes a file under `shrinkOnlyPaths`: the list was taken before the checks ran, so the next step sees other files and
  runs them again
- the script gives `error`: nothing of that run counts
- a check that is left out is still due for the proof: it runs there as today
- `approve` finds the text approved already: it runs no checks and leaves the file as it is
- every check is left out in `verify`: the script still runs, with nothing to run, and the search for removed names runs as today
- one of the builder's two lists is empty: it says `None`

## Impact
- removed `Checks that chunk`
  - keep `docs/specs/wf/wf-14-immutable-spec.md`: history
- changed `skipChecks` in `phiwer/**`
- changed `skipChecks` in `factory/**`
  - keep `factory/close.py`: passes an empty list, so `close` still runs every check

## Out of scope
- `factory close` and `factory check --run-checks`: they run every check, and neither reads nor writes `checks.json`.
- `paths` for a spec's own checks, and `paths` in this repo's or utopia-game's `.factory/guardrails.json`. A build can never change
  that file; a person adds them afterwards.
- Checks at the same time, the time per check in the build report, an option to switch reuse off.

## Stop if
- An existing test that no chunk names fails because a check is no longer run.
- The file list of an uncommitted chunk differs from the one after its commit, with no commit hook involved.

## Checks
- check-paths: `cd phiwer/scripts/tests && python3 -m unittest test_run_guardrails.CheckPathsTest`
- build-reuse: `python3 -m unittest factory.tests.test_reuse.BuildTest`
- approval-reuse: `python3 -m unittest factory.tests.test_reuse.ApprovalTest`
- builder-checks: `python3 -m unittest factory.tests.test_reuse.BuilderTest`
- versions: `python3 -m factory --version | grep -qF 'factory 0.15.0 ' && grep -qF '"version": "4.6.0"' phiwer/.claude-plugin/plugin.json && grep -qF 'The skills of 4.6.0' docs/upgrading.md`

## Acceptance criteria
- AC1 [new: check-paths]: `load_config` shall return `paths` of a check as given, and `None` without the key. With `[]`, `null`, `"src/**"`, `[1]` or `[""]`
  the script shall end with exit 2 and `check <id>: paths must be a non-empty list of strings`.
- AC2 [new: check-paths]: With `--all` and a scope file, the script shall not run the project checks under `skipChecks`, and shall run
  all others and the `extraChecks`. Without the key it shall run them all.
- AC3 [new: build-reuse]: In a build of two chunks where all checks pass, each check shall run once after the last chunk and not again in
  `verify`. The build shall print under `verify` the line `Not run again, nothing they check has changed:` with all their names, its
  `checksRun` shall have an entry with `"reused": true` for each, and the build report shall say `pass` for their criteria.
- AC4 [new: build-reuse]: When a project check has `paths` and a chunk changes no matching file, the check shall not run after
  that chunk and shall run in `verify`. When the chunk changes, adds or deletes a matching file, it shall run after the chunk.
- AC5 [new: build-reuse]: When a check with too narrow `paths` fails on the finished code, the build shall end as failed in `verify`, with
  exit 1 and that check in the message.
- AC6 [new: build-reuse]: When an attempt fails at the second check, the next attempt shall run every check again whose files the builder
  changed, the failed one included, and shall not run a check with `paths` that passed and whose files are the same.
- AC7 [new: build-reuse]: When the commit of the last chunk contains other files than were checked, `verify` shall run every check.
- AC8 [new: build-reuse]: `files` shall give the same list for a changed, a new, a deleted and an executable file and for a link before and
  after their commit, another list when one byte or the mode of a file changes, and shall leave git's index and `git status` as they were.
  A file that git ignores and the ticket's design output shall not be in it.
- AC9 [new: approval-reuse]: When a build follows `factory approve` with no change to the code, its first step shall run no check, show
  each with `, not run again`, and end with the same verdict lines as today, also when `checks.json` has a modification time of a year ago.
- AC10 [new: approval-reuse]: When a commit after the approval changed any file outside the design output, `.factory/guardrails.json`
  included, or `checks.json` is missing or broken, the first step shall run every check. When the key of one check in `checks.json`
  differs, it shall run that check only.
- AC11 [new: approval-reuse]: A result in `checks.json` that is not the expected one shall not be used: with `fail` for an unchanged
  check or `pass` for a new one, that check shall run.
- AC12 [new: approval-reuse]: A `checks.json` that a builder writes during a build shall change nothing in that build, and a build that goes
  on with finished chunks shall not read it. An approval that a person declines shall not write it.
- AC13 [new: builder-checks]: The builder's `Progress:` file shall list under `# Checks to run yourself for chunk <n>` the due checks that
  the chunk's criteria name, and under `# Checks that the factory runs after you` the other due checks, each as
  `- <id>:` and its command as today, and `None` for an empty list. A check that is due only
  after a later chunk shall be in neither. In the attempt after a failed one the first list shall have every due check, and the second `None`.
- AC14 [unchanged: factory-tests]: The proof of new checks, `factory close` and a resumed build shall run their checks as before.
- AC15 [new: versions]: The factory shall be 0.15.0 and the plugin 4.6.0.
- AC16 [manual]: A person reads the parts on reuse and `paths` in `factory/README.md` and `phiwer/references/guardrails.md`. They say when
  a check is not run again, what is not noticed (ignored files, packages, Docker), and
  that a check gets `paths` only if it neither needs files that another check makes nor makes files that another check needs.

## Chunks

### Chunk 1: Let a check name its paths, and leave out checks in --all
- covers: AC1, AC2
- change `phiwer/scripts/run-guardrails.py`: `paths` in `load_config`; `skipChecks` in `load_scope` with `checks_only` and in `run_all_mode`
- change `phiwer/scripts/tests/test_run_guardrails.py`: `CheckPathsTest`; in `test_skip_and_extra_checks`, `--all` now leaves `red` out
- change `phiwer/references/guardrails.md`: `checks[].paths` in the example and the table of keys, `skipChecks` with `--all`. What a build
  does with `paths` comes in chunk 5; until then say that the factory reads it
- note: `factory/tests/test_docs.py` compares the table of keys with what `load_config` returns, so the table belongs in this chunk.

### Chunk 2: Reuse a check's result within a build
- covers: AC3, AC4, AC5, AC6, AC7, AC8, AC14
- create `factory/reuse.py`: `files`, `key`, `keys`
- create `factory/tests/test_reuse.py`: `BuildTest`
- change `factory/common.py`: `env` for `git`
- change `factory/engine.py`: `Run.passed`
- change `factory/steps.py`: `preflight` records what passed; `guardrails` and `verify` leave out, log, and complete `checksRun` in
  the output and in `report.json`
- change `factory/tests/test_build.py`: `test_a_fix_after_a_failed_verify` needs a commit that changes a file, because its check
  looks at a file in `.git`
- change `factory/tests/test_factory.py`: `test_a_failed_run` needs another way to fail only in `verify`, such as too narrow `paths`

### Chunk 3: Start a build from the approval's results
- covers: AC9, AC10, AC11, AC12
- change `factory/reuse.py`: `FILE`, `save`, `load`
- change `factory/approval.py`: takes the file list before the checks run, and saves the results once the person has agreed: after the
  check that the spec has not changed meanwhile, right before the approval file is written
- change `factory/against_repo.py`: `known` in `baseline`
- change `factory/steps.py`: `preflight` picks the results that count
- change `factory/tests/test_reuse.py`: `ApprovalTest`
- change `factory/tests/test_build.py`: `test_interrupted_in_preflight` has to delete `checks.json` first
- change `factory/tests/test_factory.py`: `test_a_build_refuses_when_git_tracks_the_running_code` looks for a run folder of the ticket and
  not for `.factory/runs`, which `approve` now creates
- change `factory/tests/test_output.py`: `test_the_first_step_of_a_build_logs_the_verdict` expects `, not run again`

### Chunk 4: Have the builder run only its chunk's checks
- covers: AC13
- change `factory/steps.py`: the two lists in `_progress_text`
- change `factory/prompts/implementer.md`: run the first list, and the tests nearest to a change while working; leave the second list to
  the factory. The line on `Progress:` under "Before you start" describes both lists
- change `factory/tests/test_reuse.py`: `BuilderTest`
- change `factory/tests/test_build.py`: the expected `Progress:` file in `test_a_clean_build`, where the reviewer's file has neither of the two new headings

### Chunk 5: Document reused check results, release 0.15.0
- covers: AC15, AC16
- change `factory/README.md`: a section on when a check is not run again; the approve and build steps, the tables of artifacts, and the
  version in the example
- change `README.md`: the sentence on when the factory runs the checks
- change `phiwer/references/guardrails.md`: what a build does with `paths`, with a frontend check as the example. The rule of D10, with
  why: the proof runs checks on the old code, so a skipped `compile` can leave old compiled files for tests that then pass on the wrong code.
  "In a build" no longer says that every check runs once more
- change `phiwer/skills/wf-init/SKILL.md`: where it proposes the checks, also propose `paths` for a check that covers only one part of the repo, with the
  warning of `guardrails.md`
- change `docs/upgrading.md`: 4.6.0 under Updating, and that `paths` needs factory 0.15.0. The skills still need 0.14.0
- change `phiwer/.claude-plugin/plugin.json`: 4.6.0
- change `factory/__init__.py`: 0.15.0
- change `ROADMAP.md`: a new section at the end, `## WF-58 Checks run at the same time`, with Goal, Why, To settle and Depends on as in
  the other sections, from D8 and the alternative "Run checks at the same time". In the list under
  Order, only a line below it that says its place is not decided, as for WF-42

## Alternatives
### Only skip the final round
The engine would drop `verify` when the last chunk ran every check in the same build. Very little code, and it saves 3 to 6 minutes. It
does nothing for the frontend checks, which cost more, and with `paths` it would be wrong.

### A glob filter without keys
After a chunk, run the checks whose globs match the chunk's files. Simpler to explain, but a check that failed in one attempt and
does not match the files of the next would be skipped although it never passed. With keys only a pass counts.

### Trust `paths` in the final round too
It saves another minute or two. Globs that are too narrow would then be found by CI or by nobody.

### An age limit for the approval's results
With an hour's limit, the common case of approving and building at once is covered, and a machine that has changed since is
noticed before a builder is paid. Proposed by Claude; the user chose no limit.

### Keep the results in the approval file
It is committed, so it would work on every machine. That is the problem: a colleague's machine may lack Docker or the packages.

### The builder also runs project checks whose `paths` match
It finds failures elsewhere without another attempt, but runs the Java suite twice per chunk, as today. All 9 chunks measured passed
on their first attempt, but their builders had run every check, so that says little about builders that do not.

### Run checks at the same time
Two Maven runs in one checkout write to the same `target/`, so a project would have to say which checks may overlap. It becomes
its own ticket.

## Decisions log
- 2026-12-30, user: medium tier; the approval's results count whatever their age; the builder runs its chunk's checks; no checks at
  the same time.
- 2026-12-30, Claude: measured the numbers under Context from the run records of SF-202 and SF-203. How long the builder's own check
  runs take is not recorded, so no gain is claimed for them.
- 2026-12-30, Claude: a throwaway version showed which existing tests change: four in the factory's tests need the new behaviour, one its text, one
  the table of keys in `guardrails.md`, and one in the script's tests.
- 2026-12-30, goldfish round 1: gaps. Settled since: only a check that ran adds keys, when `checksRun` is completed, the text of an
  empty list, how the index is copied, and AC10, which expected one check to run after a change that makes all of them run.
- 2026-12-30, user: agreed to the wording of the problem, and accepted that changes in ignored files, installed packages, Docker or
  git's history go unnoticed within a build (A3).
- 2026-12-30, goldfish round 2, the last for this tier: one gap, when `checksRun` is completed, and six small points. All fixed since,
  read by no fresh reader.
- 2026-12-30, critic: no blocker, two major, one minor, all accepted. User: after a failed attempt the builder runs every due check; the
  rule on `paths` is documented in both directions. Claude: A3 no longer says that every `factory close` runs the checks again.
- 2026-12-30, user: agreed to the spec, and accepted that no fresh reader has read the fixes after goldfish round 2 and the critic.

## Open questions
None
