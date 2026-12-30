---
type: Spec
spec_format: 1
id: WF-60
version: 1
---

# Let a build change the Markdown files under .claude/ that it lists

## Design gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too)

## Problem
An approved spec can list files under `.claude/`, such as a rule or an agent. Claude Code refuses the builder's edits there, so
the build stops, possibly in its last chunk and after the money is spent. A person then makes the edits by hand. Nothing warns
them before the approval.

## Context
**What happened.** SF-212 in the project utopia-game listed `.claude/rules/java-testing.md`, `.claude/rules/persistence.md` and
`.claude/agents/qa-engineer.md` in its last chunk. Two edits were refused, one by `Edit` and one by `sed -i`, and the build
parked after $4.21. How the third file did get changed is not in the run's record.

**How a builder is started.** `_prompt` in `factory/steps.py` runs an LLM step: it fills the step's `brief` with values such as
`{progress}` and `{rules}` (the names are in `PLACEHOLDERS` in `factory/workflow.py`, the default brief is in
`factory/defaults/build.json`), and calls `workers.call`. Each attempt has its own step folder, `folder`, under
`.factory/runs/<id>/<run>/steps/`, which git ignores. `_claude` in `factory/workers.py` starts Claude Code with
`--permission-mode acceptEdits --permission-prompts none`. After the builder, the step `guardrails` judges the uncommitted change
and `commit` commits it. A step that ends with `fail` is tried again: `feedback_path` writes the reason into a report of the kind
`step`, which the next builder reads. After the last attempt the build parks.

**What Claude Code refuses**, tried 2026-12-30 with version 2.1.358 and the same options:

| Action | Result |
|---|---|
| `Edit` of `CLAUDE.md` or another ordinary file | done |
| `Edit`, `Write`, `sed -i` or `rm` on a file under `.claude/` | refused |
| `Edit` of `.factory/runs/T/files/.claude/rules/a.md`, a copy that is under a `.claude` folder too | refused |
| `Edit` or `Write` of `.factory/runs/T/files/dot-claude/rules/a.md` | done |
| `python3 -c "open('.claude/rules/d.md','w')..."` in `Bash` | done: the protection does not see it |

**What the factory protects.** `RULE_PATHS` in `phiwer/scripts/run-guardrails.py` lists the globs that are always protected:
`**/AGENTS.md`, `**/CLAUDE.md` and `.claude/rules/**`. A protected file may change only when the chunk lists its exact path; a glob
never allows it. The other files under `.claude/` are not protected, so a chunk with the glob `**/*.md` may change an agent today.
`factory approve` and `factory check` print `Protected files among them: ...` in `summary` in `factory/approval.py`. Before that,
both run `against_repo.compare`, whose problems stop them; `preflight` runs it again at the start of a build. Paths under
`.claude/workflow/` and `.claude/worktrees/` (`guardrails.DROPPED_PREFIXES`) are never part of a change.

Discovery this comes from: none

Earlier specs this builds on, with what each still says that matters here:
- WF-48 (`docs/specs/wf/wf-48-agents-md.v1.md`): rule files are always protected and never shrink-only. Changed by this: that now
  holds for every file under a `.claude` folder.
- WF-31 (`docs/specs/wf/wf-31-prove-new-tests.v1.md`): the proof sets a chunk's files back and restores them. Still holds, also for
  files under `.claude/`; the factory's own code does that, which no vendor's protection stops.

## Plan
The builder edits copies, and the factory writes them back, only to the exact paths that a person approved.

```mermaid
flowchart LR
    spec["approved spec:<br/>exact paths"] --> prepare
    prepare["factory: copy to<br/>step folder/files/dot-claude/..."] --> builder["builder edits<br/>the copies"]
    builder --> back["factory: check the frontmatter,<br/>write back, delete"]
    back --> guardrails["guardrails, as today"]
```

**Which files.** A path is *under `.claude/`* when one of its folders is named `.claude`, in any mix of upper and lower case, at any
depth. Such a path in a chunk is one of two kinds:
- **The factory writes it:** an exact path whose folder is spelled `.claude`, that ends in `.md`, both in lower case, and that is not under
  one of `guardrails.DROPPED_PREFIXES`. These are rules, agents, skills and commands.
- **A person edits it:** everything else, such as `settings.json`, a hook script, `.Claude/x.md` or a glob with a `.claude` folder in it.
  `compare` reports a problem for it, so `check` and `approve` stop with exit 2. So does a path that leads through a symbolic
  link, or is one.

**Before the approval.** The summary of `check` and `approve` gets a line under the protected files, only when there are such files:
```
The factory writes these for the builder: .claude/agents/qa.md, .claude/rules/a.md
  .claude/agents/qa.md gets the frontmatter `tools: Read, Grep`
```
The second line is there for each file whose frontmatter the spec states, see "The frontmatter".

**Before the builder.** For a step with write access in a chunk, the factory copies each such file that exists to
`<step folder>/files/<path>`, with every folder named `.claude` written as `dot-claude`. For a file that does not exist it only
makes the folder. The brief gets the line `Copies:` with `<path> -> <copy>` for each `create` and `change`, in the order of the chunk, joined with `, `. Both paths are relative to the
repo root. Files with `delete` get no copy and are not in the line.

**After the builder,** whatever it answered, also when the call failed or was interrupted with Ctrl-C, the factory takes for each file with a
copy the copy if it differs from what was there before the builder, else the real file as it is now. So an edit that a worker made to
the real file counts too, and is judged the same. Then:
- **Nothing wrong:** it writes the new content.
- **Something wrong,** such as the frontmatter: it puts back what was there before, which for a new file means that the file is removed.
  Only when a symbolic link is in the way does it leave the path alone.
- **Deletes:** when the verdict derived from the answer is `pass` (`DONE` in the default workflow) and nothing was wrong with any file, it
  deletes the files that the chunk lists under `delete`.
- **The verdict:** a `pass` becomes `fail` when something was wrong, so the chunk is tried again with the reason. Any other verdict, and a
  call that failed, keeps its own reason, and what was wrong is only logged.

Then the guardrails judge the tree as today.

**An edit that is not in the tree.** A resumed build starts with the guardrails, and these do not notice that a listed `change` did not happen. So
it could commit the chunk without an edit that the factory refused, or that a killed build never wrote back. The file
`.factory/runs/copies.json` prevents that. `prepare` writes it, in place of an older one, with the paths and their copies. `take_back` deletes it, or keeps
only the refused files in it, with the reason. When it refuses what a worker wrote to the real file, it first saves that content as the copy, so that
nothing is lost. An entry is *open* when it has a reason, or when its copy differs from the real file; a copy that does not exist is the same as
a real file that does not exist, and differs from one that does.

`preflight` looks at the file right after `proof.put_back`. With open entries the build ends with `error` and names each path, its copy and the
reason: a person takes over what is needed, deletes `copies.json` and builds again. Without any, `preflight` deletes the file and goes on.
`factory status` prints the same notice in the place where it prints the one about files that a killed build set aside, and changes nothing.

**The frontmatter.** An agent, skill or command can give itself tools, hooks or a permission mode there, so a person decides about it, in the
spec. These keys are free, and the builder may add, change or remove them: `name`, `description`, `paths`, `argument-hint`, `model`, `effort` and
`color`. Any other top-level key has to have the same lines as before, or exactly the line that the spec states. The spec states a line in the
text of the file's line in the chunk, in backticks after the word `frontmatter`, several joined with `, `:
```
- create `.claude/agents/qa.md`: the test agent, with the frontmatter `tools: Read, Grep`, `permissionMode: plan`
```
What it states has to be there: without it the file is not written either. The removal of a key cannot be stated and stays with a person, because
an agent without `tools` gets all of them. For the same reason `compare` reports a problem for a chunk that creates a file that
matches `**/.claude/agents/**` without stating `tools`.

**Without gaps in the guardrails.** `RULE_PATHS` gets `**/.claude/**` in place of `.claude/rules/**`. So a glob such as `**/*.md` no longer
allows a change under `.claude/`, by whatever means a worker makes it. Globs of the guardrails are case-sensitive and stay so: another
spelling, such as `.Claude/`, is stopped only when a chunk lists it.

**The builder's instructions** say: edit the copy and never the real file; leave a `delete` to the factory; other files still have the old
content of these files until the builder has answered, so one of its own checks that reads the real file may fail: name it in
`tests` and answer `DONE`; write a frontmatter line that the spec states exactly as it is there; if the chunk needs another change to a key
that is not free, answer `STOPPED`. The rule about a `delete` also stands where the instructions say that every listed `delete` has to happen, because a
chunk that only deletes such files has no line `Copies:`.

## Assumptions
- A1 [accepted]: Claude Code goes on refusing edits under `.claude/` and allowing them under `.factory/runs/`, as tried with version
  2.1.358 on 2026-12-30. If wrong: a refusal of the copies parks the build as today; the eval case shows it.
- A2 [verified: `factory/steps.py`, `factory/engine.py`]: A `fail` of the step `implement` is tried again with a report of the kind `step`,
  and parks after the last attempt.
- A3 [accepted]: The approval covers paths and not content. The text of a rule or an agent is judged by the review and by the person who
  merges. If wrong: a text that misleads later sessions gets in, as with any file today.
- A4 [verified: `phiwer/scripts/run-guardrails.py`]: The glob `**/.claude/**` matches `.claude/x` and `web/.claude/x`.
- A5 [accepted]: The top-level keys of a frontmatter can be told apart by lines, without a YAML parser. If wrong: anything unusual
  counts as a key that is not in the list, so it is refused and not let through.

## Decisions
- D1: The factory writes copies back over giving the worker access, because Claude Code has no supported way to allow single files
  under `.claude/`, and turning its permission checks off is not an option.
- D2: The factory writes copies back over a planned stop for a person, because every such ticket would need someone during the build.
- D3: All Markdown under `.claude/` over rules only, because SF-212 would still have stopped on an agent.
- D4: A list of frontmatter keys that are free over a list of forbidden ones, because a key that a vendor adds later is then refused.
- D5: `check` and `approve` refuse the other files over a warning, because the build would park on them after it cost money.
- D6: One way for every worker over one only for the adapter `claude`, because other vendors protect folders of their own and the
  brief stays the same for all.
- D7: Everything under `.claude/` is protected over only what the factory writes, because a glob could otherwise allow
  `.claude/settings.json`.
- D8: The spec states the other frontmatter lines over leaving them all to a person or allowing them in new files, because the person who
  approves then sees exactly what an agent gets.
- D9: A person decides about copies that a killed build left or that were refused, over writing them back at the next start, because nobody knows
  whether the builder was done with them, and a refused one needs a person anyway.

## Interfaces
A new module `factory/copies.py`, standard library only:

```python
def by_factory(chunks):
    """The sorted exact paths in these chunks that the factory writes or deletes for the builder."""

def stated(text):
    """The frontmatter lines that the text of a chunk's file line states: {key: line}."""

def problems(root, spec, finished):
    """One text per file line of an open chunk that a person has to edit."""

def prepare(root, files, folder):
    """Makes the copies for a chunk's `files`. Returns the entries that `brief` and `take_back` take."""

def brief(root, entries):
    """The text of the brief line, or an empty text."""

def take_back(root, entries, done):
    """Writes the copies back. With `done` and no problem it also deletes. Returns (written, problems): the
    sorted paths that it wrote or deleted, and one text per file that was not written."""

def left_behind(root):
    """The notice about the open entries of copies.json, or an empty text. Changes nothing."""
```

- `against_repo.compare` adds `copies.problems` after `locked_files`. A problem reads like the others there: ``Chunks: chunk 1 says change
  `.claude/settings.json`, but no build changes that file: take it out of the chunk and edit it yourself``. For a glob: `... but a glob
  cannot name files under .claude/: list each file`. For a link: `... but that path is or goes through a symbolic link: take it
  out of the chunk and edit it yourself`. There is one problem per file line; a glob goes before a link, and a link before the rest.
  For a new agent: ``... but its text does not state its tools: add, for example, frontmatter `tools: Read, Grep` ``. The link test looks at the working
  tree, at each part of the path below the root, for every `op`.
- `stated` takes the backticked texts after the word `frontmatter` and one space, joined with `, `, that have the form `<key>: <value>`. Others,
  as in "the frontmatter `paths`", are ordinary prose. A free key can be stated too, and then has to be there as well.
- A text from `take_back` reads `<path> was not written: <why>`. There is one text per file; the first of these that applies:
  - `its path is or goes through a symbolic link`
  - `its copy is not an ordinary file`, also when a folder above it, within the step folder, is a link
  - `it is not UTF-8`
  - `its frontmatter has no end`
  - `its frontmatter has a control character`
  - `a person has to change hooks, tools in its frontmatter`: the keys sorted and joined with `, `, a key that is a whole line as that line
  - `its frontmatter lacks what the spec states: tools: Read, Grep`: the lines joined with `; `

  The verdict's reason is these texts joined with `; `.
- `written` holds the paths whose real file `take_back` changed or deleted. A file that was put back, one that a worker had edited itself and
  a `delete` that was gone already are not in it.
- A path that is a link at `prepare`, after an earlier attempt: no copy and no item in the brief, and `take_back` reports it. A `delete`
  through a link is a problem too.
- A copy that is a link or no ordinary file is left as it is, and its entry stays open.
- A `copies.json` that cannot be read counts as open: the notice says so and names the file.
- When the factory wrote or deleted something, `_prompt` logs `Written for the builder: <paths>`, joined with `, `. When a verdict other
  than `pass`, or a failed call, hides problems, it logs them in one line, joined with `; `. Both are indented by 8 spaces, like the other lines in
  `factory/steps.py`.
- The copies are made and written back whatever the workflow's brief says. For every other step `{copies}` is an empty text.
- An `OSError` while copying, writing or deleting ends the step with `error`. After the call, that result still holds the worker, usage and cost.
- Reuse `guardrails._is_literal`, `guardrails.DROPPED_PREFIXES`. Files are read and written as bytes; an existing file keeps its mode.

**Reading the frontmatter.** Decode as UTF-8 and leave out a byte order mark and white space at the start. There is a frontmatter
when the first line is `---`; it ends at the next line that is `---`. Split at `\n`, `\r\n` and `\r` only, and drop spaces and tabs at the end of each line, also for the two
`---`. Any other control character or line separator between the two `---` (Unicode categories Cc, Zl and Zp, except a tab) is refused.
Leave out empty lines and lines
whose first character is `#`. A line that starts with white space, or with `- ` or is `-` (a list that is not indented), belongs to the
key above it. Any other line starts a key: the text before `:` when the line starts with `[A-Za-z][A-Za-z0-9_-]*:`, else the whole line.
A line that belongs to a key but has none above it is a key of its own. A key that occurs twice has both groups of lines, in order. When the old
content is not UTF-8 or its frontmatter has no end, it counts as having no keys.

## Edge cases
- default: do not write the file, name it in the reason, and let the chunk be tried again
- the builder changes neither the copy nor the real file: nothing is written; for a `create`, the guardrails report it as `missing`
- the builder deletes a copy: as if it was not changed
- the copy is unchanged and the worker removed the real file: it is put back, and that is no problem
- a file under `delete` that is gone already, for example after an earlier attempt: counts as deleted
- both the copy and the real file were changed: the copy wins
- the new content is the same as before: never a problem, whatever it holds, except for a frontmatter line that the spec states
- a retry: copies are made anew from the tree, so they hold what the attempt before wrote
- a refused file: the next copy starts from the old content, so the builder makes its other edits again
- the call fails or times out: the copies are written back like the rest of the unfinished work, and nothing is deleted
- Ctrl-C during the call: the copies are written back as after a failed call, and the interrupt goes on
- a person's work on the chunk that a build resumes: no builder runs first, so the frontmatter is not judged; the guardrails are
- a chunk that is built already: `problems` leaves it out
- the repo itself lies below a folder named `.claude`, such as a worktree in `.claude/worktrees/`: not handled. If the vendor refuses the
  copies there, the build parks as today

## Impact
- changed `RULE_PATHS`
- changed `.claude/rules/**`
  - keep `factory/rules.py`: it finds the rule files that apply, which stays as it is
  - keep `docs/discovery/**`: history
  - keep `docs/upgrading.md`: what version 4.5.0 changed, which stays true

## Out of scope
- Other places that Claude Code protects, such as `.mvn/`, `.husky/`, `.vscode/` or `.npmrc`. The factory does not know that list, which
  changes with the vendor's versions.
- Folders that other vendors' workers protect.
- Any change to the options that start Claude Code, or a hook that answers its prompts.
- A warning when a glob without a `.claude` folder, such as `**/*.md`, also matches files under `.claude/`.
- Moving rules out of `.claude/` (WF-54 and WF-56).

## Stop if
- a file under a `.claude` folder of this repo would have to be created or changed, the eval case included: the builder of this ticket is
  refused there too. Tests make such files in temporary folders, from Python.
- a test that the chunk does not list fails

## Checks
- dot-claude-protected: `cd phiwer/scripts/tests && python3 -m unittest test_run_guardrails.DotClaudeTests`, timeout 120
- copies-check: `python3 -m unittest factory.tests.test_copies.CheckTest`, timeout 120
- copies-frontmatter: `python3 -m unittest factory.tests.test_copies.FrontmatterTest`, timeout 120
- copies-build: `python3 -m unittest factory.tests.test_copies.BuildTest`, timeout 180
- copies-eval: `python3 -m unittest factory.tests.test_copies.EvalCaseTest`, timeout 120
- versions: `grep -q '"0.16.0"' factory/__init__.py && grep -q '"version": "4.7.0"' phiwer/.claude-plugin/plugin.json && grep -q 'factory 0.16.0' docs/upgrading.md`, timeout 30

## Acceptance criteria
- AC1 [new: dot-claude-protected]: A chunk that changes, creates or deletes `.claude/agents/x.md`, `.claude/settings.json` or
  `web/.claude/rules/x.md` shall fail with `protected` for that path when it lists only `**`, also with `shrinkOnlyPaths` `["**"]`.
  With the exact path it shall pass.
- AC2 [new: copies-check]: `factory check` shall exit with 2 and name the file for a chunk that lists `.claude/settings.json`,
  `.claude/hooks/x.sh`, `web/.claude/settings.json`, `.Claude/settings.json`, `.claude/workflow/x.md`, `.claude/rules/*.md`, or a rule that
  is a symbolic link, and for one that creates `.claude/agents/qa.md` or `web/.claude/agents/qa.md` without stating `tools`. For a finished chunk it shall not.
- AC3 [new: copies-check]: The summary of `check` and of `approve` shall have the line `The factory writes these for the builder:
  .claude/agents/qa.md, .claude/rules/a.md` for a spec whose chunks list these two, sorted, and under it the line about `tools: Read, Grep` when the agent's file line states it. Without such files the summary shall not
  have the words `for the builder`.
- AC4 [new: copies-build]: When a builder edits the copy named in its brief's line `Copies: .claude/rules/a.md -> <copy>`, the
  chunk's commit shall hold that text in `.claude/rules/a.md`. No part of the copy's path shall be a folder named `.claude`.
- AC5 [new: copies-build]: A chunk that creates `.claude/agents/new.md` and deletes `.claude/rules/old.md` shall be committed with both, when
  the builder only wrote the copy of the first, with the stated `tools`; also when a check failed after the first attempt had deleted
  `old.md`. With the answer `STOPPED` the file `old.md` shall still be there.
- AC6 [new: copies-build]: When a builder adds `tools: Bash` to an agent's frontmatter, in the copy or in the real file, the file shall
  be as before, the step shall end with `fail` and the next builder's report shall name the file and `tools`. When the next
  attempt changes only the text, the build shall pass.
- AC7 [new: copies-build]: When the copy is a symbolic link to a file outside the repo, nothing shall be written and the step shall end with
  `fail`. When the call fails after the copy was edited, the edit shall be in the working tree, and also
  after a `KeyboardInterrupt` from the call.
- AC8 [new: copies-build]: The brief of a chunk without files under `.claude/` shall have no line that starts with `Copies:`.
- AC15 [new: copies-build]: With a `copies.json` whose copy differs from the real file, `factory build` shall exit with 2, name the copy and
  call no worker. With one whose copy is the same, it shall build and the file shall be gone. `factory status` shall show the notice in the first
  case and leave the file in both.
- AC17 [new: copies-build]: When a chunk also changes `a.txt`, and the edit of the agent is refused on the last attempt, the build shall park, and the next
  `factory build` shall exit with 2, name the agent and the reason, and commit nothing. The same shall hold after the answer `STOPPED` with a refused edit.
- AC16 [new: copies-frontmatter]: A new agent with exactly the stated `tools: Read, Grep` shall be accepted. With `tools: Read, Grep, Bash`, or
  without `tools`, it shall be refused.
- AC9 [new: copies-frontmatter]: Adding, changing or removing `tools`, `hooks`, `permissionMode`, `allowed-tools`, a quoted `"tools"`, a second
  `tools` or a line `{tools: Bash}` shall be refused, and so shall a frontmatter without an end,
  one with U+0085 or a form feed in it, and text that is not UTF-8. A change to `description`, to `paths` with an indented or an unindented list, or to
  the text below the frontmatter, and other line ends in the `tools` lines, shall be accepted.
- AC10 [new: copies-eval]: The eval case `implement/writes-a-rule-file` shall pass with a fake worker that writes the copy and fail with one
  that writes nothing.
- AC11 [new: versions]: The factory shall have version 0.16.0 and the plugin 4.7.0, and the upgrade notes shall name factory 0.16.0.
- AC12 [unchanged: factory-tests]: All other tests of the factory shall still pass.
- AC13 [unchanged: script-tests]: All other tests of the plugin's scripts shall still pass.
- AC14 [manual]: A person looks at the result of `factory eval implement/writes-a-rule-file --trials 3`, run with this checkout's code and
  the real builder. All three trials pass. It costs less than 3 USD.

## Chunks

### Chunk 1: Protect every file under .claude/
- covers: AC1, AC13
- change `phiwer/scripts/run-guardrails.py`: `**/.claude/**` in place of `.claude/rules/**` in `RULE_PATHS`, and its comment
- change `phiwer/scripts/tests/test_run_guardrails.py`: the class `DotClaudeTests` for AC1, and the globs that
  `test_configured_paths_come_first_without_duplicates` expects
- change `phiwer/references/guardrails.md`: the fixed rules name `**/.claude/**`
- change `phiwer/skills/wf-init/SKILL.md`: the same, where it says what the factory always protects
- change `README.md`: the same, under "Protected and shrink-only files". The file may not get longer: a test limits it to 300 lines.

### Chunk 2: Say who edits files under .claude/ before approval
- covers: AC2, AC3
- create `factory/copies.py`: `by_factory`, `stated` and `problems`
- change `factory/against_repo.py`: `compare` adds the problems
- change `factory/approval.py`: the lines in `summary`
- change `factory/spec-template.md`: the comment under Chunks says that a file under `.claude/` needs its exact path, that only Markdown can
  be listed there, that a person makes the other edits, and how to state a frontmatter line
- create `factory/tests/test_copies.py`: `CheckTest`

### Chunk 3: Write the builder's copies back to .claude/
- covers: AC4, AC5, AC6, AC7, AC8, AC9, AC10, AC12, AC14, AC15, AC16, AC17
- change `factory/copies.py`: `prepare`, `brief`, `take_back`, `left_behind` and the reading of the frontmatter
- change `factory/steps.py`: `_prompt` uses them for a step with write access in a chunk, and `_preflight` uses `left_behind`
- change `factory/status.py`: `describe` shows the notice of `left_behind`, together with the one of `proof.notice`
- change `factory/workflow.py`: the placeholder `copies`
- change `factory/defaults/build.json`: the line `Copies` in the builder's brief
- change `factory/prompts/implementer.md`: the line `Copies:` in "Before you start", and a section on what to do with it, see "The
  builder's instructions" in the Plan
- change `factory/tests/test_copies.py`: `BuildTest`, `FrontmatterTest` and `EvalCaseTest`
- create `factory/evals/implement/writes-a-rule-file/case.json`: like `follows-agents-md`: the graders `verdict`, `guardrails` and `command`
  (`python3 hidden_test.py`)
- create `factory/evals/implement/writes-a-rule-file/hidden/hidden_test.py`: the rule file exists and has the text that the spec asks for
- create `factory/evals/implement/writes-a-rule-file/repo/.factory/guardrails.json`: as in `follows-agents-md`
- create `factory/evals/implement/writes-a-rule-file/repo/.gitignore`: as in `follows-agents-md`
- create `factory/evals/implement/writes-a-rule-file/repo/AGENTS.md`: as in `follows-agents-md`, without PY-3
- create `factory/evals/implement/writes-a-rule-file/repo/docs/specs/demo/demo-1-test-rule.v1.md`: one chunk that creates
  `.claude/rules/tests.md`, with `paths` in its frontmatter and one rule whose exact line the spec gives; its check is a `grep` for that
  line, and its only criterion is `new`
- create `factory/evals/implement/writes-a-rule-file/repo/textkit.py`: as in `follows-agents-md`
- create `factory/evals/implement/writes-a-rule-file/repo/tests/__init__.py`: empty
- create `factory/evals/implement/writes-a-rule-file/repo/tests/test_textkit.py`: as in `follows-agents-md`
- note: the copy's path is only known during the build. The tests let `fake_worker.py` find it with its `shell` entry, a glob over
  `.factory/runs/*/*/steps/*/files/`, so that file stays as it is. What the eval case's spec says beyond this is the builder's choice.

### Chunk 4: Document the copies, release 0.16.0 and 4.7.0
- covers: AC11
- change `factory/README.md`: a section on files under `.claude/` after "The viewer": who edits what, the copies, the frontmatter
  keys and how to state one, what the summary says; a row for the copies in the table of artifacts; what to do
  after a killed build or a refused edit; the version in the example of `factory --version`; `copies.py` under "Code"
- change `docs/upgrading.md`: a sentence under "Updating", like the one about 4.6.0, that the skills of 4.7.0 need factory 0.14.0 and that
  files under `.claude/` need factory 0.16.0; and a section "Upgrading to 4.7.0", with its link in the contents and in the list of what
  to read when coming from an older version: a workflow file of your own adds
  `"Copies": "{copies}"` to the brief of the implement step, and a chunk may no longer list `settings.json` and the like
- change `factory/__init__.py`: 0.16.0
- change `phiwer/.claude-plugin/plugin.json`: 4.7.0
- change `ROADMAP.md`: mark WF-60 as done in the order at the top, as WF-57 is

## Alternatives
### Let the worker write the listed files
The documentation of Claude Code (permission modes, read 2026-12-30) says that `acceptEdits` asks before a write to `.claude/` and that an
allow rule such as `Edit(.claude/**)` does not approve it in advance. Only `bypassPermissions` allows it, for everything. A hook that
answers the prompt may work, but the documentation does not say so, and it would hold for one vendor only.

### A planned stop for a person
The spec marks the edits as manual and the build stops for them. It leaves the vendor's protection alone, but a build would need someone
present for a change that was approved already. It lost for Markdown files; for the others the person edits before or after the build.

### Only a warning
Cheap, and it would have told the user about SF-212 before the approval. The build would still have parked.

### Tell the builder to write the files with Python
It works today, but only because the protection does not see it. The next version may, and it teaches a worker to go around a refusal.
In this design the worker is never told to touch the real file.

### Judge the frontmatter in run-guardrails.py
It would also cover work that a person resumes, but it would then refuse the edit that the person was asked to make.

### A person creates every agent
`check` would refuse a chunk that creates one, which needs less code. It lost because the spec can say what the agent may do.

### Any frontmatter in a new file
Least code of all. It lost because a person would see what a new agent was given only in the commit.

## Decisions log
- 2026-12-30, Claude: a probe with the factory's options showed what Claude Code refuses, see Context.
- 2026-12-30, user: medium; the factory writes the files.
- 2026-12-30, user: all Markdown, and a frontmatter change that grants something fails the chunk (D3, D4).
- 2026-12-30, user: `check` and `approve` refuse a chunk that lists another file under `.claude/` (D5). The problem statement is right.
- 2026-12-30, Claude: everything under `.claude/` becomes protected (D7), found while looking for ways around the exact paths.
- 2026-12-30, Claude: the first goldfish understood the goal and today's code, and found 18 guesses and 3 contradictions. Settled: the texts
  and the order of `take_back`, what `done` means, lists that are not indented, other spellings of `.claude`, and what is logged.
- 2026-12-30, Claude: the critic found no blocker, 2 major and 3 minor problems, all accepted: new agents could not declare `tools`, an
  interrupted build could commit a chunk without its edits (D9), deletes on a retry and in a chunk with only deletes, and line separators.
- 2026-12-30, user: the spec states frontmatter lines that are not free, and `check` refuses a new agent without `tools` (D8).
- 2026-12-30, Claude: the second goldfish found no contradictions and 11 guesses. All that concern behaviour are settled in the text.
- 2026-12-30, Claude: the critic's second round found no blocker, 1 major and 3 minor problems, all accepted: a refused edit could be lost in a resumed
  build, `factory status` did not know about the copies, a missing copy, and agents in nested folders. Both rounds of the goldfish and the critic
  are used; no fresh reader saw these last changes.
- 2026-12-30, user: approved the design in the session, and accepted that no fresh reader saw the last changes.

## Open questions
None
