---
type: Spec
spec_format: 1
id: WF-30
version: 1
---

# Say what a result means in the output of approve, check and build

## Design gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too)

## Problem
Someone who runs `factory approve`, `factory check --run-checks` or `factory build` cannot see at a glance
whether all is well. Before a build, the checks of new behaviour have to fail, and the factory knows that, but it
prints `fail`; in a build, such lines are followed by `PASS`. `approve` gives no overall verdict: it lists every
file, command and criterion with equal weight, and the few things that a person has to check afterwards are
somewhere in the middle. The steps of a build have internal names, such as `preflight`. This was found on the
first real runs, those of WF-26, and every later ticket goes through the same three commands.

## Context
All in `factory/`, standard library only.

- `against_repo.baseline(root, spec, log)` runs every check on the tree before the build. A check is "new" when a
  criterion `[new: <check>]` names it: it has to fail now. Any other check has to pass now. It logs one line per
  check, `  <name>: <result>`, with the results `pass`, `fail`, `not started` and `timed out`, and returns
  `(results, problems)`. A new check that cannot start (exit 126 or 127) counts as failing, without a problem.
  Three callers use it: `approval.approve`, `cli._run_checks` (for `check --run-checks`) and `steps._preflight`.
- `approval.approve` prints the spec's own commands (`commands`), asks "Run them now?", runs the baseline, stops
  with exit 2 on a problem (`stop_on`), prints `summary`, and asks "Approve this spec? Nothing can change it
  afterwards." `_yes` asks. `--yes` skips both questions. The approval file stores `pass` or `fail` per check.
- `cli.cmd_check` prints `<spec> is a valid build input`, the approval's state, and `_plan`: the steps with their
  workers. With `--json` it prints the spec's data on standard output and everything else on standard error.
- `engine._step` prints `-> <label>` before a step and `   <VERDICT> (<seconds>s $<cost>) <reason>` after it. The
  label is the step's `id`, in a chunk followed by ` chunk 1 attempt 1/3`. When a step ends the run, the same label
  starts the message. `cli.cmd_build` prints that message, and `report.write` saves it in the build report
  under `## Why it stopped`, where `status._why` reads it to show it again.
- The steps come from `factory/defaults/build.json`, or from a project's own `.factory/build.json`. Their schema is
  `factory/schemas/workflow.schema.json`.
- A step with `"onFail": "continue"`, by default only `review`, never stops the build, whatever its verdict. A
  build whose review found a blocker, or gave no usable answer, still ends with `PASSED`.

Discovery this comes from: none

Earlier specs this builds on, with what each still says that matters here:
- WF-26 (`docs/specs/wf/wf-26-branch-name-check.v1.md`): its close record holds the finding behind this ticket.
  Still holds.
- WF-35 (`docs/specs/wf/wf-35-optional-worktrees.v1.md`): a build whose branch was switched parks before the next
  step, and names both branches. Still holds; only the step's name in front of that message changes.

## Plan
Three parts: one wording for check results, a summary that starts with the verdict, and a build that prints
numbered steps with plain names. Exit codes, stored files and the order of the work do not change.

**1. One wording for check results.** `against_repo` turns a result into words, and all three commands use them:

| Check | Result | Text |
|---|---|---|
| new | fail | `ok, fails until the build` |
| new | not started | `ok, cannot start until the build` |
| new | pass | `PROBLEM: passes already` |
| other | pass | `ok, passes` |
| other | fail | `PROBLEM: fails` |
| other | not started | `PROBLEM: cannot start` |
| any | timed out | `PROBLEM: timed out` |

After the last check comes the verdict:

```
Checks: all 6 as expected
  3 prove the new behaviour: they fail now and must pass after the build
  3 guard what exists: they pass now and must still pass
```

When a new check cannot start, a third line names it, because a mistyped command looks the same:
`  1 of them cannot start yet: slug-tests. Is its command right?`

With a problem there is no verdict. `approve` and `check` stop with exit 2 as before, and the message has the problems
in the sentences of today, with the end of the check's output. After them, `What to do:` and one line for each kind
of problem that occurred:

| Problem | Line |
|---|---|
| a new check passes already | `<names>: make the criterion unchanged, or let the command test the new behaviour` |
| another check fails | `<names>: make it pass before the build, or make its criterion new if the build has to` |
| another check cannot start | `<names>: correct the command, or install what it needs` |
| any check timed out | `<names>: find out why it takes so long, or give it a longer timeout` |

The sentence about checks that changed files in the repo gets its advice in itself, for all three commands: `the
checks changed files in the repo; let git ignore them, or write them elsewhere:`. The build's first step shows the
problems without `What to do:`, because an approved spec cannot be edited, and it has advice of its own.

The lines under `What to do:` are in the order of the table, two spaces in, with several names separated by commas.
When no row applies, the heading is left out too. That is so for changed files alone, and when the shell itself cannot
be started: then any check, also a new one, is a problem as today, and its line says `PROBLEM: cannot start`.

**2. The summary.** `approve` and `check` print the same one. The first part is what everyone needs:

```
WF-26 version 1: Read every branch name from its full ref, enforced by a check
docs/specs/wf/wf-26-branch-name-check.v1.md

Checks: all 6 as expected
  ...

The build may change 5 files (create 0, change 5, delete 0), in 1 chunk:
  1. Read the last two branch names from their full refs
Protected files among them: none

For you to check after the build:
  AC8  A person reads the clean-up step in `phiwer/skills/wf-close/SKILL.md`. [...]

Approve this spec? Nothing can change it afterwards. [y/N, d for details]
```

Before it, `approve` prints the commands, `Running the checks:` and the line of each check, as now. The verdict is
printed once, in the summary. `check` has one more line under the path: `Valid, and fits the repo. <approval state>`.
It takes the place of `is a valid build input`, which only `factory design` still prints. The state is the text of
today, such as `Valid, and fits the repo. approved by Ada at 2026-12-25T13:48:57+00:00` or
`Valid, and fits the repo. WF-26 version 1 is not approved; run: factory approve WF-26`.

The details look like this, here for the example spec DEMO-2 in `factory/tests/fixtures/complete`, shortened:

```
Files:
  Chunk 1: Rename shorten to shortened   (AC3)
    change textkit.py
    delete legacy.py

Criteria:
  AC1  new        slug-tests    ok, fails until the build   python3 -m unittest tests.test_slugify
  AC4  unchanged  tests         ok, passes
  AC5  manual     for a person

Manual criteria in full:
  AC5  The new line in `CHANGELOG.md` tells an author what they can do now.

Names under Impact:
  Removed `shorten`: 5 files, 4 in chunks, 1 kept

Not read by the factory:
  ## Rollout
```

A blank line separates the parts, and a part without content is left out. When the checks did not run, the column with
the result is left out. Whether a check is new goes by the check, not by the row. In `check`, a last part `Steps:`
has the steps and workers as now. `d` prints the details and asks again, without running a check again. `--details`
prints them right after the summary, on `approve` and on `check`.

**3. The build.** A step in the workflow file may have a `title`, and the default workflow gives every step one. A
step without one shows its `id`. The top-level steps and the chunks are numbered together:

```
Building WF-26 version 1: Read every branch name from its full ref, enforced by a check
Until it ends, do not edit files in /repo or switch its branch.
[1/4] Checking the starting point
        branch-names   ok, fails until the build
        ...
        Checks: all 6 as expected
          3 prove the new behaviour: they fail now and must pass after the build
          3 guard what exists: they pass now and must still pass
        ok, 100s
[2/4] Chunk 1 of 1: Read the last two branch names from their full refs
        writing the code, attempt 1 of 3
        ok, 178s, $0.44
        checking the change
        problem, 61s: check factory-tests. Trying again.
        writing the code, attempt 2 of 3
        ...
        committing
        ok, 1s: b7e725e515
[3/4] Checking the finished work
        ok, 60s
[4/4] Reviewing the changes
        ok, 32s, $0.35

Built: WF-26 version 1, $0.79
Build report: docs/builds/wf-26-v1-20261225T134920807807Z.md
Records: .factory/runs/WF-26/20261225T134920807807Z

For you to check:
  AC8  A person reads the clean-up step in `phiwer/skills/wf-close/SKILL.md`. [...]

Next: factory close WF-26
```

When the run ends early, the block after the steps says how and why, and then the ways on, as now:

```
Parked, a person has to decide: WF-26 version 1, $0.44
Why: Chunk 1, writing the code, attempt 1 of 3: the plan is wrong
```

The text after `Why:` is also what the build report saves and what `factory status` shows. `Build report:` and
`Records:` follow it, as after a build that passed, and then the ways on. A warning goes to standard error, as now.

The line after a step is one of these. `<cost>` is there only when the step had one, and seconds are whole numbers:

| Verdict and what follows | Line |
|---|---|
| pass | `ok, <seconds>s, $<cost>`, after a commit with `: <short sha>`; no other reason is shown |
| fail, and the chunk is tried again | `problem, <seconds>s, $<cost>: <reason>. Trying again.` |
| not a pass, and `onFail` is `continue` | `not clean, <seconds>s, $<cost>: <reason>. The build goes on.` |
| the run ends | `stopped, <seconds>s, $<cost>`; the reason follows once, after `Why:` |

A reason on such a line is put on one line and cut at 200 characters. After `Why:` it is complete, with its lines
unchanged. Seconds are rounded, and a cost of 0 counts as none.
The reasons themselves stay as they are, such as `check factory-tests` or `2 blocker/major in findings`.

## Assumptions
- A1 [verified: `factory/status.py`]: nothing parses the step's label. `status._why` copies the lines under
  `## Why it stopped`, and every decision goes by the step's `id` in `result.json`.
- A2 [verified: `phiwer/skills/wf-design/SKILL.md`, `phiwer/skills/wf-close/SKILL.md`]: the skills go by the exit
  codes of `check`, `approve` and `build`, and quote none of the wording that changes.
- A3 [verified: `factory/evals.py`]: an eval runs its step with a `log` that prints nothing, so it needs no change.
- A4 [accepted]: the first sentence of a manual criterion says what to look at. If wrong: the details have the full
  text, and `[...]` shows that there is more.

## Decisions
- D1: the key `d` at the prompt as well as `--details` over the option alone, because the checks have already run
  when the summary appears, and an option alone means running them again.
- D2: the plain names also in the saved reason over the terminal only, because a stopped build would have one name
  for a step on the screen and another in the report and the status.
- D3: the tables and the frontmatter of the build report stay as they are over rewording them too, because they are a
  recorded format that `factory close` reads.
- D4: the first sentence of a manual criterion over a short title in the spec, because a title changes the spec
  format, its parser and every spec that is being written.
- D5: a `title` in the workflow file over a table of names in the code, because a project can have steps of its own.
- D6: every line complete over a line that is finished later (`... ok`), because the output is also read from a file
  or a pipe while the build runs.
- D7: factory 0.8.0, and no new minimum version in the skills, because no skill depends on the new output.

## Interfaces
- `against_repo.result_text(result, new) -> str`: the table above.
- `against_repo.verdict(spec, results) -> list[str]`: the lines of the verdict when there is no problem.
- `against_repo.what_to_do(spec, results) -> list[str]`: the lines of the second table, without the heading. `approve`
  and `cli._run_checks` add them to the message when there are problems.
- `against_repo.baseline` keeps its signature and what it returns. It logs `  <name>  <text>`, with the names padded to
  the longest one of all checks. The build's first step adds the rest of the indent.
- `approval.summary(root, spec, config, checks, state="")` and `approval.details(root, spec, config, results)`, both
  text. `checks` is a list of lines: `verdict(...)`, or the one line that says why the checks did not run. `state` is
  the approval's state, for `check`. `results` is None when the checks did not run.
- `approval.manual(spec) -> list[str]`: the lines `  <id>  <first sentence>`, used by the summary and the build.
- A step's `title`: an optional, non-empty string in `workflow.schema.json`. On a `forEach` group it has no effect.
- The titles in `factory/defaults/build.json`: preflight `Checking the starting point`, implement `writing the code`,
  guardrails `checking the change`, commit `committing`, verify `Checking the finished work`, review
  `Reviewing the changes`.
- The label in a message, before `: <reason>`: the title, and in a chunk
  `Chunk <n>, <title>, attempt <a> of <max>`.

## Edge cases
- default: when in doubt, print less, and never a text that disagrees with the result; no exit code changes.
- the counts in the verdict are checks, not criteria. No checks at all: `Checks: none`.
- several new checks that cannot start: `2 of them cannot start yet: a, b. Are their commands right?`
- one file or chunk: `1 file`, `1 chunk`.
- the files and chunks in the summary are those of the whole spec, also when chunks are finished.
- no new check, or only new checks: the verdict leaves out the line that would say 0.
- no manual criterion: `Nothing for you to check after the build.` in the summary, and no such part after a build.
- a file that several chunks list counts once: as deleted if one deletes it, else as created if one creates it, else
  as changed.
- only globs: `The build may change whatever matches docs/*.md, in 1 chunk:`, without counts. A glob that several chunks
  list is named once, in the order of the spec.
- a file line with a glob, beside others: it is not counted, but named after the counts, as in
  `5 files (create 1, change 4, delete 0) and whatever matches docs/*.md, src/*.py`. A glob never allows a change to a
  protected file, so the line about protected files has exact paths only, separated by commas.
- the first sentence ends at the first `.`, `!` or `?` outside backticks that white space or the end follows.
  `[...]` is added only when something was left out.
- `check` without `--run-checks`: `Checks: not run. Add --run-checks to run them.` When chunks are finished:
  `Checks: not run, because they show the state before the build and chunks are finished.`, with or without the option.
- `check --json` prints the same data as now on standard output; `--details` has no effect on it. With `--run-checks`
  the commands, the lines of the checks and the verdict go to standard error.
- `d` when the details are on the screen already (after `--details` or an earlier `d`): the prompt is `[y/N]`, and `d`
  counts as no.
- a build that goes on after finished chunks: each of them keeps its number and its line `[2/5] Chunk 1 of 2: ...`,
  with `built already` under it. The first step then says `the checks are not run, because the build of this version
  has begun`; also when no chunk is finished but uncommitted work on the first one is there.
- uncommitted work that is checked first: `checking the change` is then the first step of attempt 1.
- a workflow with two `forEach` groups: each chunk is numbered once, where it is built.
- only the first step of each attempt shows `, attempt <a> of <max>` on the screen; the label in a message always does.
- a step with `onFail: continue` that did not pass: its line is as in the table of the Plan, and after `Built:`,
  before the part for the person, there is `Look at this: <title>: <reason>`. A run that ended in another way does
  not have it. There is one such line for each result of that kind, with the reason on one line and cut at 200
  characters, and for a step in a chunk with the label of a message in place of the title.
- the build report could not be committed: the warning as now, and `Next: factory status <ID>` instead of the close.
- how a run ended: passed `Built`, parked `Parked, a person has to decide`, failed `Failed`, error
  `Stopped by an error`, interrupted `Interrupted`.

## Impact
- removed `fails now, as it should`
- removed `Allows changes to protected files`
- removed `for you to look at after the build`
- removed `_yes` in `factory/**`

## Out of scope
- `factory close` starting the close session (WF-29).
- The output of `status`, `start`, `design`, `close` and `eval`, except for the saved reason that `status` repeats.
- Colours, progress bars and a `--details` option for `build`: its details are in the build report and the records.
- The tables and frontmatter of the build report, and the format of the approval file.

## Stop if
- Something stored would change other than the reason a run stopped, in the build report and in `run.json`.

## Checks
- words: `python3 -m unittest factory.tests.test_output.WordsTest`
- summary: `python3 -m unittest factory.tests.test_output.SummaryTest`
- check-output: `python3 -m unittest factory.tests.test_output.CheckTest`
- build-output: `python3 -m unittest factory.tests.test_output.BuildOutputTest`

## Acceptance criteria
- AC1 [new: words]: `against_repo.result_text` shall return the text of the table in the Plan for each of its rows.
- AC2 [new: words]: When `approve` runs on the fixture spec DEMO-2, it shall print a line for `slug-tests` that ends in
  `ok, fails until the build`, one for `tests` that ends in `ok, passes`, and `Checks: all 3 as expected` with the two
  lines `2 prove the new behaviour: ...` and `1 guard what exists: ...`. No line shall end in `: fail`.
- AC3 [new: words]: When the check of a `new` criterion passes already, `approve` and `check --run-checks` shall
  exit with 2 and print `PROBLEM: passes already` for it, the problem, and its line under `What to do:`. When
  another check fails, they shall print the end of its output, and its line under `What to do:`. A build that finds
  such a problem shall not print `What to do:`.
- AC4 [new: words]: When the check of a `new` criterion cannot start, the verdict shall name it on the line
  `1 of them cannot start yet: <name>. Is its command right?`, and `approve` shall go on.
- AC5 [new: summary]: The summary of `approve` shall have, in this order: the title, the path, the verdict, the number
  of files by operation with the titles of the chunks, the protected files, and each manual criterion with its first
  sentence. It shall have no line for a single file (`change report.py`), no command of a check, and
  no line for a `new` or `unchanged` criterion.
- AC6 [new: summary]: When the answer to the last question of `approve` is `d`, it shall print the files per chunk, a
  row for each criterion, the names under Impact and the full text of the manual criteria, and ask again with
  `[y/N]`, without running a check again. `y` then approves.
- AC7 [new: summary]: When `approve` runs with `--details`, or with `--yes --details`, it shall print the details without
  a `d`. With `--yes` alone it shall print the summary only.
- AC8 [new: summary]: When a chunk lists a protected file by its exact path, the summary shall name that path. When a
  file line is a glob, the summary shall show the glob.
- AC9 [new: check-output]: `check` shall print the same summary as `approve`, with the approval's state, and with the
  steps and workers only after `--details`. Without `--run-checks` it shall say that the checks were not run.
- AC10 [new: build-output]: A build of the fixture with two chunks shall print `[1/5] Checking the starting point`,
  `[2/5] Chunk 1 of 2: Rename shorten to shortened`, `[3/5] Chunk 2 of 2: Add slugify`,
  `[4/5] Checking the finished work` and `[5/5] Reviewing the changes`, then `Built: DEMO-2 version 1`, the manual
  criterion AC5 and `Next: factory close DEMO-2`. The word `preflight` shall not be in the output.
- AC11 [new: build-output]: When an attempt fails, the build shall print the reason with `Trying again.`, and then
  `writing the code, attempt 2 of <max>`.
- AC12 [new: build-output]: When a builder stops in chunk 2, the output, the build report under `## Why it stopped` and
  `factory status` shall all say `Chunk 2, writing the code, attempt 1 of 3: the plan is wrong`.
- AC13 [new: build-output]: When the review has a `major` finding, or gives no usable answer, the build shall exit with
  0 as before, and print a line `Look at this: Reviewing the changes: <reason>` after `Built:`.
- AC14 [new: build-output]: When a workflow's step has no `title`, the output and the messages shall show its `id`.
- AC15 [unchanged: factory-tests]: every exit code, the approval file, `check --json`, the frontmatter and tables of the
  build report, and `result.json` shall stay the same. Existing tests change only where they expect the old wording.
- AC16 [unchanged: script-tests]: every script test shall still pass.
- AC17 [manual]: A person reads the output of `factory approve` and of `factory build` on the next ticket. Someone who
  does not know the factory can tell whether all is well, what happens next and what is left to do.

## Chunks

### Chunk 1: Say what each check result means
- covers: AC1, AC2, AC3, AC4
- change `factory/against_repo.py`: `result_text`, `verdict`, `what_to_do`, and the lines of `baseline`
- change `factory/approval.py`: print the verdict right before today's summary, and `What to do:` after the problems
- change `factory/cli.py`: the same in `_run_checks`
- change `factory/steps.py`: the first step logs the verdict too
- note: the rest of `approval.summary` stays as it is here; chunk 2 replaces it and moves the verdict into it
- create `factory/tests/test_output.py`: WordsTest, on the `FixtureCase` of `factory/tests/test_approval.py`
- change `factory/tests/test_approval.py`: only where a test expects the old wording
- change `factory/tests/test_factory.py`: only where a test expects the old wording

### Chunk 2: Start the summary with what a person needs
- covers: AC5, AC6, AC7, AC8, AC9
- change `factory/approval.py`: `summary`, `details`, `manual`, and the question with `d` in place of `_yes`
- change `factory/cli.py`: `--details` on `approve` and `check`, and the output of `check`
- change `factory/tests/test_output.py`: SummaryTest, CheckTest
- change `factory/tests/test_approval.py`: only where a test expects the old summary
- change `factory/tests/test_factory.py`: only where a test expects the old output of `check`
- change `factory/tests/test_build.py`: only where a test expects the old output of `check`

### Chunk 3: Print numbered steps with plain names in a build
- covers: AC10, AC11, AC12, AC13, AC14
- change `factory/schemas/workflow.schema.json`: the optional `title` of a step
- change `factory/defaults/build.json`: a title for every step in and outside the group
- change `factory/engine.py`: the numbers, the lines of a step, and the label in a message
- change `factory/steps.py`: indent the lines of the first step, and say when the checks are not run
- change `factory/cli.py`: the lines after the build
- change `factory/tests/test_output.py`: BuildOutputTest, on the `BuildCase` of `factory/tests/test_build.py`
- change `factory/tests/test_factory.py`: only where a test expects the old wording
- change `factory/tests/test_build.py`: only where a test expects the old wording
- change `factory/tests/test_status.py`: only where a test expects the old label
- change `factory/tests/test_checkout.py`: only where a test expects the old label

### Chunk 4: Describe the new output, factory 0.8.0
- covers: AC17
- change `factory/README.md`: `check`, `approve` with `d` and `--details`, `title` in the build steps, the example of
  `--version`, and what a build prints; keep the ids `preflight` and `verify` where the text is about the workflow file
- change `factory/spec-template.md`: start a manual criterion with a sentence that says what to look at, because
  `approve` shows that sentence
- change `factory/__init__.py`: version 0.8.0

## Alternatives
### Only the option `--details`
The first proposal in the roadmap. It is simpler, but the summary comes after the checks, which took about 100
seconds for WF-26. Whoever wants the files then has to say no and run them again.

### New wording in the terminal only
The smallest change. A stopped build would then be explained with `implement chunk 1 attempt 1/3` in the report and in
`factory status`, and with other words on the screen.

### Reword the whole build report
More consistent, but `factory close` reads the report, and `fail` under `Before the build` is a recorded value, the
same as in the approval file.

### A short title for each manual criterion
The best text for a summary. It needs a new field in the spec format, and the first sentence does nearly the same.

### Write the step and its result on one line
`[1/4] Checking the starting point ... ok (100s)`, as in the roadmap. The checks print lines in between, and an
unfinished line is not visible in a pipe or a log.

## Decisions log
- 2026-12-25, user: tier medium.
- 2026-12-25, user: `d` at the prompt and `--details`; the plain names also in the saved reason; the first sentence of a
  manual criterion.
- 2026-12-25, user: the problem is right as stated; the list of files stays behind `d`.
- 2026-12-25, Claude: results on their own line (D6), no `--details` for `build`, review problems after `Built:`, and
  the name of a new check that cannot start. Put to the user, who raised no objection.
- 2026-12-25, Claude: `factory check WF-30 --run-checks` exits 0.
- 2026-12-25, goldfish round 1: GAPS, 16 guesses. Claude added the advice lines, the lines after a step, the layout of
  `check` and of the details, and the edge cases. `derive_verdict` keeps its reason, because `result.json` stores it.
- 2026-12-25, goldfish round 2, the last: GAPS, 11 smaller guesses, chunks implementable. All are
  settled in the text, at the user's request; no third goldfish has read it, because two is the cap for medium.
- 2026-12-25, user: approved the design, and accepted that no goldfish has read the fixes after round 2.

## Open questions
None
