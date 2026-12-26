---
type: Spec
spec_format: 1
id: WF-31
version: 1
---

# Prove that new checks depend on the code of their chunk

## Design gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too)

## Problem
A `new` check has to fail before the build, but it usually fails only because its test does not exist yet. The
builder writes both the test and the code, so a test that checks nothing would pass and be committed. Only the
reviewer could notice, and its verdict does not stop a build. Lines that a build removes from existing tests are
not shown to anyone either.

## Context
The factory (`factory/`, Python, standard library only) builds an approved spec chunk by chunk. Terms used here:

- A **new check** is a check that a criterion `[new: <check>]` names. It fails before the build
  (`against_repo.baseline`) and is **due** from the last chunk that covers such a criterion:
  `against_repo.not_due(spec, chunk)` gives the checks that are not due yet. It is a command under the spec's `##
  Checks`, or, rarely, a project check from `.factory/guardrails.json`. `against_repo.all_checks` lists both kinds.
- For each chunk, `engine._chunk` runs the steps `implement` (an LLM edits the tree), `guardrails` and `commit`.
  `workflow._check_group` makes sure that every workflow ends a chunk with the last two.
- `steps._guardrails` runs `phiwer/scripts/run-guardrails.py` in a process of its own. That judges the uncommitted
  change and runs the project's checks and the due spec checks, all in the ticket's checkout. Then `_add_leftovers`
  adds failures of the factory's own to the same `report.json`. A failure starts the next attempt, with that report
  for the builder; after the last attempt the build parks, and the work stays uncommitted.
- `steps._commit` commits the chunk. `progress.message` writes the message, with lines such as `Factory-Chunk:` and
  `Factory-Worker:`. `run.finished` maps each finished chunk to its commit.
- `report._render` writes the build report, `_criteria` its table of criteria. `run.notices` are printed after a
  passed build as `Look at this: <text>`.
- `guardrails.load_config` in `run-guardrails.py` reads `.factory/guardrails.json` from a commit and ignores unknown
  keys. No chunk can ever change that file.
- `.factory/runs/<ID>/` is ignored by git. It has one folder per run, and `close/` for the close session. Beside the
  tickets' folders are `lock`, which a running build holds and a killed one leaves behind, and `evals/`.
- `progress.record_command` gives a person an empty commit that records a chunk as done. `progress.is_design_output`
  tells the ticket's specs, approvals, ledger, assets and build reports from other files.

A replay on 2026-12-26 took the 52 new spec checks of the 8 tickets that the factory has built. Each ran again at
the commit of its chunk, with the test files kept and the chunk's other files set back. All 52 failed, as they
should; 18 of them are no unit tests but a `grep` or a version number. That took 29 seconds in total. No check was
covered by more than one chunk. In at least 15, the whole test file failed with one error, typically because the
new module was missing.

Discovery this comes from: none

Earlier specs this builds on, with what each still says that matters here:
- WF-3 (`docs/specs/wf/wf-3-build-guardrails.md`): the builder writes the tests, so test folders are not locked.
  Still holds.
- WF-35 (`docs/specs/wf/wf-35-optional-worktrees.v1.md`): a build runs in the ticket's home, by default the
  developer's own checkout. Still holds; this ticket also swaps files there for a short time.
- WF-30 (`docs/specs/wf/wf-30-clear-output.v1.md`): the wording of the output and `Look at this:`. Still holds.

## Plan
The proof is part of the `guardrails` step, so no workflow can leave it out:

```
guardrails step
  1. run-guardrails.py and the leftovers, as today. A failure ends the step here.
  2. The proof, for each new check that becomes due with this chunk:
       set aside    copy the non-test files that differ to .factory/runs/set-aside/
       set back     give those files the content from before the chunk
       run          the checks; each one has to fail
       put back     restore the copies, and see that the tree is what it was
  3. A check that passed without the code is a failure of the kind `unproven`: the chunk is tried again.
commit step        records the result of each proof in the commit's message
```

**Test files** are those that match a glob in the new key `testPaths` of `.factory/guardrails.json`. Everything
else is set back. Without the key, or with an empty list, there is no proof, and the build goes on. The
summary of `check` and `approve` and the build report say so.

**What "before" is.** The state before the first chunk that covers a `new` criterion with this check. That is the
chunk's base when it is the same chunk, else the first parent of that first chunk's commit. Every non-test file that
differs between that state and the tree is set back, whichever chunk or person changed it, except the ticket's design
output. When none differs, only tests changed: the check is not run, and that is recorded instead.

**A killed build.** There is one `set-aside/` per checkout, and it exists only during a proof. When a build of any
ticket finds it at its start, the last one was killed in between, and it puts the files back first. Files that someone
has edited since the kill are not overwritten. A killed build also leaves its lock: `factory status` then says, as
today, that a build is running or that the lock has to be deleted, and it adds which files are set aside.

**What a person sees.** The build report gets a column that says what each new check did without the code, and a
section with the lines that the build removed from test files that existed before it.

The proof does not show that a test is good. For a new module, a check fails without the code whatever its test
asserts. And a check that runs several tests fails as soon as one of them does.

## Assumptions
- A1 [verified: `factory/against_repo.py`]: `not_due` and the `covers` of the chunks are enough to know when a new
  check becomes due, and which chunk is the first that covers it.
- A2 [verified: `factory/workflow.py`]: `_check_group` refuses a workflow whose chunks do not end with `guardrails`
  and `commit`, so a proof inside `guardrails` always runs before the commit.
- A3 [verified: `phiwer/scripts/run-guardrails.py`]: `load_config` ignores unknown keys, so factory 0.9.0, which
  builds this ticket, accepts a config with `testPaths`.
- A4 [verified: an experiment on 2026-12-26 with Python 3.14]: Python runs a stale `.pyc` when a source file is
  replaced within the same second by one of the same size. So a swapped file needs a new modification time.
- A5 [verified: an experiment on 2026-12-26 with git]: `git --work-tree=<folder> restore --source=<commit>
  --worktree` writes files into that folder, with links and executable bits, and changes neither the index nor the
  checkout.
- A6 [accepted]: Checks may run a second time on older code without harm, also when they keep state outside the
  repo, such as a local database. If wrong: the project makes that check reset its state; the builder does nothing.

## Decisions
- D1: The proof runs in the ticket's checkout over a temporary worktree, because a worktree lacks the files that git
  ignores, such as `.venv` or `node_modules`. There a check could fail for that reason and look proved, unless it
  also ran with the new code, which doubles the runs.
- D2: The files are set aside as plain copies over a git commit object, because git may convert line endings on the
  way back (`core.autocrlf` on Windows), and then the tree is no longer the one that the guardrails passed.
- D3: Test files are named by `testPaths` in `.factory/guardrails.json` over built-in globs, because a wrong guess
  gives a wrong proof that nobody notices.
- D4: Without `testPaths` the build goes on without a proof over refusing it, because projects without tests need no
  setting. The summary of `approve` and the report say it.
- D5: "Before" is the state before the first chunk that covers the check over the state before the last one, because
  the last chunk may add only the tests for code that an earlier chunk wrote.
- D6: The proof is inside the `guardrails` step over a step of its own, because a project's own workflow could leave
  that step out.
- D7: The results are kept in the chunk's commit message over the run folder, because the report of a later run
  needs them and the run folders are local.
- D8: A check that times out or cannot start without the code counts as failing over being an error, because the
  question is only whether it passes without the code.
- D9: Tests that a person approves during the design, and a separate agent that writes the tests, are a ticket of
  their own (WF-42) over a part of this one, because they need another way to handle a failing suite before the
  build, and an extra LLM call per chunk.
- D10: One `set-aside/` per checkout over one per ticket, because the files are in the way of every ticket that is
  built in that checkout.

## Interfaces
New module `factory/proof.py`:

```python
def due(root, spec, chunk):
    """[(check name, first chunk that covers a `new` criterion with it)] for the new checks that become due
    with this chunk, in the order of against_repo.all_checks. Chunks are numbers."""

def prove(run, chunk, base):
    """Runs the proof on the working tree and leaves the tree as it was. Returns [{"check", "result"}] in the
    order of `due`, with the results `fails`, `passes` and `only tests`. A check that cannot be tried is left out;
    without testPaths that is every check. Raises FactoryError, and changes nothing, when set-aside/ has a
    manifest already: those are the only copies of someone's work."""

def put_back(root):
    """At the start of a build: restores what a killed build set aside. Returns the restored paths, [] when there
    is nothing. Raises FactoryError, and restores nothing, when that would lose someone's work."""

def pending(root):
    """The paths that are set aside, without changing anything; [] when there are none."""

def removed_lines(root, spec, finished, test_paths):
    """[{"path", "oldPath", "deleted", "count", "lines"}] for the test files that existed before the first chunk and
    lost lines. `oldPath` is None unless the file was renamed, `deleted` a boolean, `count` the number of lines
    that are gone, `lines` their texts, all of them, or [] for a deleted file."""
```

- `load_config` returns `testPaths`, read with `_string_list`. The proof reads it from `HEAD` through
  `against_repo.project_config`.
- Checks run with `guardrails.run_check(dict(check, extra=True), root, shell)`, as `baseline` does. Globs are
  matched with `guardrails.glob_match`.
- A failure is `{"kind": "unproven", "id": <check>}`. It goes into `failures` of the step's `report.json`, as those
  of `_add_leftovers` do. The list from `prove` goes there too, under the key `proof`, and into the step's output.
  `_commit` and the report take it from the chunk's last result in `run.results` whose output has the key `proof`,
  because a project's workflow may give the step another `id`.
- `progress.message` gets an optional last argument `proofs=()`, the list that `prove` returns. It writes one line
  per check after the `Factory-Worker:` lines: `Factory-Proof: <check>: fails without the code` or `Factory-Proof:
  <check>: not tried, only tests changed`.
- `.factory/runs/set-aside/` has `manifest.json` and two folders with files under their paths in the repo, links as
  links: `aside/`, the files as the chunk left them, and `back/`, the same files from before the chunk. A file that
  does not exist on one side is missing in that folder.
- `back/` is filled with `git --work-tree=<back> --literal-pathspecs restore --source=<before> --worktree`, which
  leaves the index and the checkout alone (see A5). It gets only the paths that exist in `<before>`, and does not
  run without any. Both folders are complete before anything in the checkout changes.
- The paths that differ come from a diff of the working tree against `<before>` without renames, with the new files
  that git does not ignore.
- The manifest is `{"version": 1, "ticket", "chunk", "head", "files": [{"path", "aside", "back", "baseline"}]}`:
  `head` is the `HEAD` commit, `aside` and `back` are the digests of the two files from `guardrails.file_digest`,
  null for no file, and `baseline` is true for a file that matches `shrinkOnlyPaths`. It is written once, in one
  step (`os.replace`), after both folders and before the first change in the checkout. A `set-aside/` without a
  manifest means that nothing was changed yet: it is deleted.
- Checks with different "before" states are grouped by that state. Each group sets aside, sets back, runs and puts
  back. Every check runs, also after one has passed.
- **Baselines.** Every file that matches `shrinkOnlyPaths` is set aside too, also when it does not differ, because a
  check may rewrite it on the old code. It is always put back, whatever is in its place, and one that a check
  created is deleted.
- The tree is compared with `common.tree_state` before and after each group, baselines included.
- The message about files that are set aside is the same in `status`, in `put_back`'s refusal and in the reason when
  `HEAD` moved: `Files are set aside in .factory/runs/set-aside, from <ticket> chunk <n>:`, then one path per line,
  then what to do. That is `The next factory build puts them back.` in `status`, and for the other two `Copy what
  you need from its folder aside, then delete .factory/runs/set-aside.` In `status` it follows the message about the
  lock or, without a lock, replaces everything after the header. It comes before a pointer to a newer version on
  another branch.
- When a build ends and `set-aside/` is still there, `cmd_build` does not print the ways on: the reason says it all.
- After `put_back` restored files, `preflight` logs `Put back <n> files that a killed build had set aside`.
- Every `OSError` and `GuardrailError` in `proof.py` becomes a `FactoryError`.
- The sentence about `testPaths`, for a spec with at least one new check: `New checks are not tried without the
  code: testPaths is missing or empty in .factory/guardrails.json`. In `approval.summary` it is the last line of the
  paragraph about the checks. In the build report it is a paragraph of its own under the table of criteria.
- The column `Without the code` follows `Before the build`. It is empty for `unchanged` and `manual`. For a new
  check it comes from the `Factory-Proof:` line in the commit of the chunk where the check became due. For a chunk
  that is not finished it comes from that chunk's last `guardrails` result in this run, where it can also be
  `passes`. Else it is `not tried`.
- `removed_lines` compares the first parent of the first finished chunk's commit with `HEAD` in one diff, with `-w`
  and `-M`, and leaves out blank lines, also in the count of a deleted file. A renamed file counts when its old path
  matches `testPaths`. Merges and commits by hand in between are included.
- The section `## Removed from existing tests` comes right before `## Review`. Each file has a line ``- `<path>`:
  <count> lines``, with `, deleted` or ``, was `<old path>` `` after it when that applies, and then the lines as a
  code block, indented by six spaces. After 30 lines comes `and <n> more lines`.
- The notice is `Existing tests: <count> lines removed from <n> files, see the build report`, deleted files
  included, with `1 line` and `1 file` in the singular. `engine.build` adds it to `run.notices` when the build
  passed.
- Each time a file is set back or put back, its modification time becomes the later of now and two seconds after
  that of the file it replaces (see A4), or now when there was none. Links are left out.

## Edge cases
- default: a problem in the proof itself, such as a failing git command, ends the step with the verdict `error`,
  after the files are put back. No attempt is counted.
- Ctrl-C, or any exception, while a check runs: the check is stopped and the files are put back before the build
  ends.
- A file that is new in the chunk: it is deleted for the proof, with the folders that this leaves empty. A file that
  the chunk deleted is there again for the proof, and folders made for it are gone afterwards.
- Symbolic links and executable bits: they are the same after the proof as before.
- A check writes into a file that was set back: the files are put back over it.
- `HEAD` moves, or another branch is checked out, during the proof: nothing is put back, the verdict is `error`, and
  `set-aside/` stays.
- `put_back` finds a file that is neither what was set back nor what was set aside, or a `HEAD` other than the
  manifest's: nothing is restored. The message names the files and the folder with the copies, and says to copy what
  is needed and delete the folder. The build stops in `preflight` with exit code 2.
- After the files are put back, the tree differs from before the proof, because a check wrote elsewhere in it: the
  verdict is `error`, with the paths in the reason, like `check-changed-tree` today.
- The first chunk that covers a check was recorded by hand, so its commit has the same tree as its first parent:
  that parent holds the chunk's code already, so the check is not tried and has no `Factory-Proof:` line.
- Files under `.claude/workflow/` and `.claude/worktrees/` (`guardrails.DROPPED_PREFIXES`), and what
  `progress.is_design_output` accepts for this ticket: never set back, and no difference that counts.
- A chunk whose work was resumed or fixed by hand: proved like any other.
- A chunk that was recorded by hand, or built by an older factory: its commit has no `Factory-Proof:` line, and the
  report says `not tried`.
- The first chunk that covers a check is neither this chunk nor in `run.finished`, as in an eval of the step: the
  check is not tried.
- The first finished chunk was recorded by hand: the lines it removed from tests are missing in the report.
- The `verify` step and `factory close`: no proof.
- A test file that the build deleted: the report says so with the number of lines, and does not list them.
- A test file that the build renamed: only the lines that are gone count, and the entry names both paths.

## Impact
None: nothing is removed, renamed or redefined

## Out of scope
- Judging how good a test is, such as mutation testing.
- Stopping a build because test lines were removed. The report only shows them.
- A setting that turns the proof off for one check or one chunk.
- Recognising lines that only moved to another place. Changes in white space alone are left out, though.
- `testPaths` in this repo's own `.factory/guardrails.json`: no chunk can change it, a person commits it.
- The evals, `spec-template.md` and the reviewer's prompt.

## Stop if
- An existing test has to change for another reason than the new column, sentence, lines or notices of this spec.

## Checks
- prove: `python3 -m unittest factory.tests.test_proof.ProveTest`
- test-paths: `python3 -m unittest factory.tests.test_proof.TestPathsTest`
- restore: `python3 -m unittest factory.tests.test_proof.RestoreTest`
- killed: `python3 -m unittest factory.tests.test_proof.KilledTest`
- proof-report: `python3 -m unittest factory.tests.test_proof.ReportTest`
- removed-lines: `python3 -m unittest factory.tests.test_proof.RemovedLinesTest`
- versions: `grep -q '"0.10.0"' factory/__init__.py && grep -q '"version": "4.1.0"' phiwer/.claude-plugin/plugin.json`
- docs: `for f in README.md factory/README.md phiwer/references/guardrails.md phiwer/skills/wf-init/SKILL.md phiwer/skills/wf-design/SKILL.md; do grep -q testPaths "$f" || exit 1; done`

## Acceptance criteria
- AC1 [new: prove]: When a new check passes with the chunk's non-test files set back, the `guardrails` step shall
  fail with `{"kind": "unproven", "id": <check>}`, and the next attempt's builder shall get that report.
- AC2 [new: prove]: When every new check of the chunk fails without the code, the chunk shall be committed, with
  `Factory-Proof: <check>: fails without the code` for each in the message.
- AC3 [new: prove]: When chunks 1 and 2 both cover a check, chunk 1 changes the code and chunk 2 only a test, the
  check shall be tried at chunk 2 against the state before chunk 1, and at chunk 1 not at all. A build report
  committed in between shall not be set back. When chunk 1 was recorded by hand with an empty commit, the check
  shall not be tried.
- AC4 [new: prove]: When only test files differ from the state before, the check shall not run again, and the
  message shall have `Factory-Proof: <check>: not tried, only tests changed`.
- AC5 [new: prove]: When a new check times out or cannot start without the code, it shall count as failing.
- AC6 [new: test-paths]: When `testPaths` is missing or empty, the build shall pass without a proof and without a
  `Factory-Proof:` line. When it is not a list of strings, `load_config` shall refuse the config.
- AC7 [new: restore]: After a proof, the content, executable bits, symbolic links and git status of every file shall
  be the same as before it, with files that the chunk created, changed and deleted, and `set-aside/` shall be gone.
  That also holds when a check wrote into a file that was set back.
- AC21 [new: restore]: When a check changes, creates or deletes a file under `shrinkOnlyPaths` while it runs without
  the code, that file shall be as before the proof, and the proof shall not end with an error.
- AC22 [new: restore]: When `set-aside/` has a manifest already as a proof starts, the step shall end with an error,
  and neither the tree nor `set-aside/` shall change.
- AC8 [new: restore]: When a Python file is set back and put back within a second, both with the same size, each run
  shall use the code that is there at that time.
- AC9 [new: restore]: When Ctrl-C arrives while a check runs without the code, the build shall end as interrupted,
  with the chunk's work in the tree.
- AC10 [new: killed]: When a build was killed during a proof, `factory status` shall name the files that are set
  aside and change nothing, with the lock still there and without it. Once the lock is deleted, the next `factory
  build` of any ticket in that checkout shall put them back before it looks at the tree.
- AC11 [new: killed]: When one of those files was edited since, or `HEAD` has moved, `factory build` shall exit with
  2, restore nothing, and name the folder with the copies, without the ways on.
- AC12 [new: proof-report]: The build report's table of criteria shall have a column `Without the code` with
  `fails`, `passes`, `not tried, only tests changed` or `not tried` for a new criterion, also for chunks of an
  earlier run.
- AC13 [new: proof-report]: When the spec has a new check and `testPaths` is missing or empty, the summary of
  `check` and `approve`, and the build report, shall say that new checks are not tried without the code and why.
- AC14 [new: removed-lines]: When finished chunks removed lines from a test file that existed before the build, the
  report shall list them under `Removed from existing tests`, at most 30 per file and then how many more. A passed
  build shall print `Look at this:` with the number of lines and files.
- AC15 [new: removed-lines]: When a build only adds test files or lines, changes white space, or removes a line that
  an earlier chunk of the same build added, the report shall not have that section.
- AC16 [new: versions]: The factory shall be 0.10.0 and the plugin 4.1.0.
- AC17 [new: docs]: Both READMEs, the guardrails reference, `/wf-init` and `/wf-design` shall describe `testPaths`.
- AC18 [unchanged: factory-tests]: All other tests of the factory shall still pass.
- AC19 [unchanged: script-tests]: The tests of the plugin's scripts shall still pass.
- AC20 [manual]: A person reads the part about the proof in `factory/README.md`. It says what the proof shows, what
  it does not show, and what to do when it parks a build.

## Chunks

### Chunk 1: Fail a chunk whose new check passes without its code
- covers: AC1, AC2, AC3, AC4, AC5, AC6, AC7, AC8, AC9, AC21, AC22
- create `factory/proof.py`: `due` and `prove`, with setting aside and putting back
- change `factory/steps.py`: the proof in `_guardrails`, its results in `_commit`
- change `factory/progress.py`: the `Factory-Proof:` lines in `message`
- change `factory/prompts/implementer.md`: the failure kind `unproven`: make the test depend on the behaviour, and
  answer `STOPPED` when the check cannot depend on this chunk's code
- change `phiwer/scripts/run-guardrails.py`: `testPaths` in `load_config`
- change `phiwer/scripts/tests/test_run_guardrails.py`: `testPaths` is read and validated
- create `factory/tests/test_proof.py`: `ProveTest`, `TestPathsTest` and `RestoreTest`
- change `factory/tests/test_approval.py`: only if the message of a chunk's commit needs it
- change `factory/tests/test_build.py`: only if a shared helper needs it
- note: `BuildCase` in `factory/tests/test_build.py` builds a fixture with a fake worker. Its config has no
  `testPaths`; the new tests commit one that has.

### Chunk 2: Put the files back after a killed build
- covers: AC10, AC11
- change `factory/proof.py`: `put_back` for a build that starts, and `pending`
- change `factory/steps.py`: `_preflight` puts the files back before anything else
- change `factory/status.py`: `describe` names the files that are set aside, after the message about the lock, and
  without a lock in place of the ways on
- change `factory/cli.py`: no ways on in `cmd_build` while files are set aside
- change `factory/tests/test_proof.py`: `KilledTest`
- change `factory/tests/test_status.py`: only if a shared helper needs it

### Chunk 3: Show proofs and removed test lines to a person
- covers: AC12, AC13, AC14, AC15
- change `factory/proof.py`: `removed_lines`
- change `factory/report.py`: the column, the sentence about `testPaths` and the section with removed lines
- change `factory/approval.py`: the sentence about `testPaths` in `summary`
- change `factory/engine.py`: the notice about removed lines
- change `factory/cli.py`: only if the notice needs it
- change `factory/tests/test_proof.py`: `ReportTest` and `RemovedLinesTest`
- change `factory/tests/test_approval.py`: the summary's new sentence
- change `factory/tests/test_build.py`: the report's new column
- change `factory/tests/test_output.py`: the summary's new sentence
- change `factory/tests/test_factory.py`: only if it checks the summary or the report

### Chunk 4: Describe the proof, factory 0.10.0 and plugin 4.1.0
- covers: AC16, AC17, AC20
- change `factory/README.md`: the proof, `set-aside/`, the `Factory-Proof:` line, the report, and what to do when it
  parks a build; the version in the example of `--version`
- change `README.md`: `testPaths` in the example and the table of config keys
- change `phiwer/references/guardrails.md`: the same, and that the script reads the key but the factory uses it
- change `phiwer/skills/wf-init/SKILL.md`: propose `testPaths` from the detected stack, together with the checks
- change `phiwer/skills/wf-design/SKILL.md`: at "Give every criterion a check", that a new check also has to fail
  without the chunk's non-test files, so its code and its tests belong together, and that this needs `testPaths`
- change `factory/__init__.py`: 0.10.0
- change `phiwer/.claude-plugin/plugin.json`: 4.1.0
- note: the skills still need only factory 0.9.0, so the minimum versions that they name stay.

## Alternatives
### A temporary worktree for the proof
It never touches the developer's checkout, and a killed build leaves nothing to repair. It lost because ignored files
are missing there. A check that fails for that reason looks proved, so each check would first have to pass there with
the new code. Projects with their dependencies inside the repo could often not be proved at all.

### Saving the work as a git commit object
This was the first proposal: git restores content, modes and links. It lost on line endings (D2).

### A separate agent that writes the tests first
The factory could run the tests before the code exists and see them fail, without setting files back. It lost as
part of
this ticket, not as an idea: it costs an LLM call per chunk, a builder sometimes has to correct a test, so the
proof afterwards is still needed, and nothing yet shows that builders write empty tests. It reuses `testPaths`.

### Only a warning
The report could say that a check passes without the code. It lost because the reviewer can say that today, and
nothing
stops the build.

## Decisions log
- 2026-12-26, user: tier medium.
- 2026-12-26, user: the problem as stated; the proof in the checkout; a build without `testPaths` goes on.
- 2026-12-26, user: this ticket before one about who writes the tests, which becomes WF-42 in the roadmap.
- 2026-12-26, Claude: replayed the proof on 52 checks of 8 built tickets: no false alarm, 29 seconds.
- 2026-12-26, Claude: plain copies in place of a git commit object (D2), after looking at line endings.

- 2026-12-26, goldfish round 1: 15 guesses and 4 contradictions. The user accepted Claude's answer to each. The main
  ones: one `set-aside/` per checkout (D10), the lock of a killed build, chunks recorded by hand, design output is
  never set back, and the missing `testPaths` is not repeated at the end of a build.

- 2026-12-26, goldfish round 2: 14 guesses and 3 contradictions, settled above with the user's consent. New
  behaviour: files under `shrinkOnlyPaths` are always put back (AC21). The user accepts as a known risk that no
  third goldfish has read these last changes.
- 2026-12-26, user: approved the design in the session, without a critic. `factory approve` follows.

## Open questions
None
