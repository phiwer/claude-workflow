---
type: Spec
title: Build from an approved, immutable spec
ticket: WF-14
status: built        # draft | approved | built | superseded. Only the user sets approved.
superseded-by:       # set by /wf-close of the ticket that replaces this one
tier: large          # medium | large. Confirmed by the user 2026-12-20.
implementer: opus    # opus | sonnet. sonnet for routine, tightly specified tickets; see /wf-build.
implementer_effort: medium  # low | medium | high | xhigh. Raise only for high-stakes tickets.
updated: 2026-12-20
---

# Build from an approved, immutable spec

## Gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too). Both caps reached; the user accepted what is left, see
  Open questions

## Problem
When a build passes, nobody can say which text it was built from, because the spec is also the
progress log and the close-out record. Nor does "passed" mean that the spec was met: the project's
checks were green, and an LLM reviewed the rest. Each new build also overwrites the last build
report, so an earlier result is gone. Whoever relies on a build (the developer, a reviewer, a later
ticket) has to reconstruct what was asked and whether it was delivered.

## Context

### Scope: the first of three tickets
Split by the user on 2026-12-20. The other two are in `ROADMAP.md`.
- **WF-14 (this one):** the factory reads, approves and builds specs in the new format.
- **WF-15:** the factory as a standalone install with a `factory` command on Linux, macOS and Windows,
  no longer part of the Claude Code plugin.
- **WF-16:** `/wf-design` writes the new format, `/wf-close` writes a close record, `/wf-build` goes.

Until WF-16, `/wf-design`, `/wf-build` and `/wf-close` keep working together on the old format, and
the factory takes only the new one. Until WF-15 the command is `python3 <plugin>/factory`; this spec
writes `factory` for short. Because of WF-15, this ticket adds no new dependency from
`phiwer/factory/` on the rest of the plugin; the two scripts it already uses
(`run-guardrails.py`, `record-token-usage.py`) stay where they are for now. Modules reach the first one
as today: `from .common import guardrails`, then `guardrails.glob_match`, `guardrails._invalid_token`,
`guardrails.run_check` and so on (`common.py` loads the file by path).

### Words used here
- **Old format:** the spec this file itself is written in (`## Implementation` table, `### Chunk
  progress`, `status:`). **New format:** `phiwer/factory/spec-template.md`.
- **Project checks:** the commands under `checks` in the repo's `.claude/guardrails.json`.
- **Spec checks:** the commands under `## Checks` in a new-format spec.
- **Worker:** the LLM that a step calls. **Runner:** the factory's own code.

### How the factory works today
- `cli.py` has `check`, `build` and `eval`. `spec.py` finds a spec by ticket ID, reads the
  frontmatter, the Implementation table (through `parse_implementation_table` in
  `phiwer/scripts/run-guardrails.py`) and the Chunk progress ticks, and returns a dict that fits
  `schemas/build-input.schema.json`.
- `engine.py`, `build()` walks the steps in `defaults/build.json`: `preflight`, then per chunk
  `implement`, `guardrails`, `commit`, then `verify`, `review`, `report`. `decide()` is the whole
  retry and park policy. A run that parks or fails raises `Halt` and never reaches `report`.
- `steps.py`, `_commit` ticks the chunk and appends As-built lines in the spec, in the same commit as
  the chunk. A later build skips ticked chunks. `report.py` writes `docs/builds/<ticket>-build.md`,
  always the same name, and a `- Build review:` line into the spec.
- `run-guardrails.py --doc <spec> --chunk <n> --base <sha>` judges the uncommitted tree: the spec is
  untouched, protected and shrink-only paths, scope (File cells), then the project checks. It reads
  the config and the table from the base commit. `/wf-build` uses the same script.
- The implementer and reviewer prompts are `phiwer/agents/implementer.md` and
  `phiwer/agents/code-reviewer.md`, shared with `/wf-build`. They speak of `status: approved`, the
  Implementation table, Chunk progress and As-built.
- `evals.py` runs single steps on the fixture repos in `evals/`, each with an old-format spec.

Earlier specs this builds on:
- `WF-4` (`docs/specs/wf/wf-4-headless-build-runner.md`): the factory. Changed by this ticket: "the
  commit is the progress" now means a line in the commit message, not a tick in the spec; the report
  is one file per run; the prompts are no longer shared with `/wf-build`. The rest still holds.
- `WF-3` (`docs/specs/wf/wf-3-build-guardrails.md`): `run-guardrails.py` and its policy. Still holds.
  This ticket adds a second way to tell the script what a chunk may change.

## Assumptions
- Plans were not edited after approval in WF-1 to WF-3; every later change was a tick, an As-built
  line, the status or the close-out: verified with `git log -p` on the three specs, 2026-12-20. So
  the gain is traceability and proof, not protection against a known abuse.
- The same commit gives a different file hash on a checkout with `core.autocrlf=true`: verified in a
  scratch repo, 2026-12-20. Hence the normalised hash.
- After `git merge --squash`, git's trailer parser finds none of the trailers of the squashed
  commits, but every line is still in the message, indented by four spaces: verified in a scratch
  repo, 2026-12-20. Hence the line search.
- Some hosts may wrap long lines in a squash message: accepted risk, not checked. The progress line
  stays under 72 characters, so wrapping would not touch it.
- The patterns under "Reading a spec" match every item of the fixture spec, its Impact section covers
  every file that a search finds, and its checks fail and pass before the build as the criteria say:
  verified with a throwaway script on a scratch copy of the fixture, 2026-12-20.
- A copy of today's factory, made with `git archive`, accepts this spec and passes the two checks under
  "Before the build": verified in a scratch clone, 2026-12-20. No LLM step was run.
- Nobody but the maintainer has an own `.factory/build.json` yet, so removing the `report` step from
  the workflow format needs no migration: accepted risk.
- Running the checks once more before the first chunk costs minutes, not hours: accepted risk.
- Anyone with a shell, an LLM session included, can approve with `--yes` or write the file by hand:
  accepted. The approval records a decision and how it was confirmed; it is not a security control.

## Plan

### Overview
```
 spec .v1.md ──> factory approve ──> .v1.approval.json (SHA-256)
                  reads, searches,            │
                  runs checks, asks           v
                                    factory build
   preflight: approved? unchanged? progress from commits; files, Impact and checks as expected?
       per chunk: implement* -> guardrails (scope, checks that are due, leftovers) -> commit
   verify (all checks, leftovers) -> review* -> one build report, however the run ended   * = LLM
```

New modules in `phiwer/factory/`: `contract.py` reads a spec (text in, data and problems out, no git),
`against_repo.py` compares it with the repo (files, Impact, checks), `progress.py` reads the finished
chunks from commits, `approval.py` writes and verifies the approval. `spec.py` goes away.

### Reading a spec: `contract.py`
`parse(text, name) -> (data, problems)`. `data` fits the new `schemas/spec.schema.json`. `problems`
is a list of `(line, message)`, with line 1 when no single line applies. All problems are reported at once, as `<path>:<line>: <message>`.
For a line that does not fit, the message is
`<section>: cannot read "<first 60 characters>"; expected <form>`, with the form from the table below.

Steps, in order:
1. Decode as UTF-8 and turn CRLF into LF. Control characters other than tab and newline, and the
   characters that reverse text direction (U+202A to U+202E, U+2066 to U+2069), are problems: they could
   make a command look like another one when `approve` shows it.
2. Read the frontmatter with today's `frontmatter()`, moved here. Required: `type: Spec`,
   `spec_format: 1`, `id` (`^[A-Z][A-Z0-9]*-[0-9]+$`), `version` (integer from 1). Other keys are
   allowed and ignored. No `spec_format` at all gives one problem and stops: `this spec has the old
   format; the factory builds spec_format 1 only. Build it with /wf-build.`
3. Blank out HTML comments that start a line (leading spaces allowed), through `-->`, keeping the line
   numbers. One that is never closed is a problem.
4. Split on headings outside fenced blocks. Exactly one `# ` heading: the title. A `## ` heading that
   appears twice is a problem. Text before the first `## ` is the introduction; from version 2 on it
   must start with `Changed from version <version - 1>:`.
5. Read each section by its kind. Section names are exact. The order is free.

| Section | Required | Kind |
|---------|----------|------|
| Problem, Plan, Out of scope | yes | free text, not empty |
| Interfaces, Stop if | no | free text |
| Edge cases | no | free text, with one line that starts with `- default:` |
| Assumptions, Decisions, Impact, Acceptance criteria, Chunks | yes | strict |
| Checks, Open questions | no | strict |
| anything else | no | not read; `check` and `approve` list its heading |

**Strict sections** hold items and blank lines, nothing else. An item is a line that starts with `- `
in the first column, plus the lines after it that are indented by two or more spaces, joined with one
space. In Impact, an indented line that starts with `- ` is a sub-item. Instead of items, Assumptions,
Decisions, Impact and Open questions can hold one paragraph that starts with `None`, followed by
nothing, `.` or `:` and a reason. Anything else beside that paragraph is a problem.
In Chunks, every item is under a `### Chunk` heading, and other headings are problems. In free text,
`###` headings are fine.

The text after `- ` must match completely (Python `re.fullmatch`):

| Section | Pattern | Form shown in an error |
|---------|---------|------------------------|
| Assumptions | `A(\d+) \[verified: (.+?)\]: (.+)` | ``- A1 [verified: `path`]: claim`` |
| Assumptions | `A(\d+) \[accepted\]: (.+ If wrong: .+)` | `- A1 [accepted]: claim. If wrong: what then` |
| Decisions | `D(\d+): (.+)` | `- D1: choice over alternative, because reason` |
| Impact | ``(removed\|changed) `([^`]+)`(?: in `([^`]+)`)?`` | ``- removed `name` `` or ``- changed `name` in `glob` `` |
| Impact, sub-item | ``keep `([^`]+)`: (.+)`` | ``  - keep `glob`: reason`` |
| Checks | ``([A-Za-z0-9][\w.-]*): `([^`]+)`(?:, timeout (\d+))?`` | ``- name: `command` `` or ``- name: `command`, timeout 900`` |
| Acceptance criteria | `AC(\d+) \[(new\|unchanged): ([A-Za-z0-9][\w.-]*)\]: (.+)` | `- AC1 [new: check]: behaviour` |
| Acceptance criteria | `AC(\d+) \[manual\]: (.+)` | `- AC1 [manual]: what a person looks at` |
| Chunks, heading | `### Chunk (\d+): (.+)` | `### Chunk 1: title` |
| Chunks | `covers: (None\|AC\d+(?:, AC\d+)*)` | `- covers: AC1, AC2` |
| Chunks | ``(create\|change\|delete) `([^`]+)`: (.+)`` | ``- change `path`: what changes`` |
| Chunks | `note: (.+)` | `- note: text for the builder` |

(`\|` in this table is a plain `|`.) A command cannot contain a backtick; use `$(...)`. The timeout is
in seconds, default 600.

6. Rules across lines, each a problem when broken:
   - `A`, `D` and `AC` numbers are unique in their section. Chunk numbers run 1, 2, 3, ...
   - A chunk has exactly one `covers` line and at least one file line, and names a literal path only once. A glob may
     appear once per operation.
   - `<id> <chunk title>` is at most 72 characters, because it is the commit subject.
   - A path is relative to the repo root with forward slashes, on Windows too. It passes
     `_invalid_token` in `run-guardrails.py`, and is not the spec or its approval file.
   - `covers` names only existing criteria. `covers: None` is for a chunk that only prepares something. Every `new` and `manual` criterion is covered by at least
     one chunk. `unchanged` criteria need not be covered: they hold all the time.
   - All criteria that name the same check have the same kind.
   - If a chunk deletes a file, Impact is not `None`.
   - Open questions is missing or `None`.

**`data`** for the fixture below, shortened. `parse` fills everything except `doc` (the path) and
`sha256`, which the caller adds: the hash of the same bytes that were parsed. Every key is always there; an optional value is `null`, a missing or
`None` section `[]`.
```json
{"id": "DEMO-2", "version": 1, "title": "Rename shorten and add slugs",
 "doc": "docs/specs/demo/demo-2-slugs.v1.md", "sha256": "<64 hex digits>",
 "assumptions": [{"id": "A1", "kind": "verified", "source": "`report.py`, `legacy.py`", "text": "These are ..."}],
 "decisions": [{"id": "D1", "text": "Raise ..."}],
 "impact": [{"kind": "removed", "name": "shorten", "in": null,
             "keep": [{"glob": "CHANGELOG.md", "reason": "describes an earlier release"}]}],
 "checks": [{"name": "rename-tests", "run": "python3 -m unittest tests.test_shortened", "timeoutSec": 60}],
 "criteria": [{"id": "AC3", "kind": "new", "check": "rename-tests", "text": "..."},
              {"id": "AC5", "kind": "manual", "check": null, "text": "..."}],
 "chunks": [{"number": 1, "title": "Rename shorten to shortened", "covers": ["AC3"],
             "files": [{"op": "change", "path": "textkit.py", "text": "rename the function"}], "notes": []}],
 "notRead": ["Rollout"]}
```

### Finding and identifying a spec
- The file is `<specDir>/<prefix>/<id in lower case>-<short-name>.v<version>.md`, where the prefix is the
  part of the ID before the `-`, in lower case. `id` and `version` must match the file name. The short
  name may differ between versions.
- Nothing marks version 1 as replaced: the highest version counts. `approve` and `build` refuse a path to
  a lower one.
- `find(root, spec_dir, target)` takes a path or an ID. An ID means its highest version, approved or
  not: if version 2 exists and is not approved, `build` refuses instead of building version 1. Two
  files with the same ID and version are an error. If only an old-format `<id>-*.md` exists, the
  error is the old-format message above.
- The hash is the SHA-256 of the file's bytes after CRLF becomes LF.

### Comparing it with the repo: `against_repo.py`
Each function returns a list of problems. `check` and `approve` work in stages and stop after the first
stage that finds problems, reporting all of that stage:
1. `contract.py`.
2. `progress.read`, so that only open chunks are compared, and its refusals (see "Building").
3. `sources` (only while no chunk is finished), `check_names`, `files` and `impact`.
4. `baseline`, where it applies.

Stage 2 matters for a version 2 written on version 1's branch: its files and checks would be compared
with what version 1 built. It is refused there, with the commands to move it to a branch of its own,
and approved after that.

`.claude/guardrails.json` is always read from `HEAD`, with `guardrails.load_config(root, "HEAD")`, as
the script does. If it is not there, that is a problem of `check_names`: commit it first.

**`sources`**: every backticked text in an assumption's `verified:` source is an existing file or
folder. Other text (a URL, a version number) is accepted as it is. It runs only before the first chunk,
because a chunk may delete what an assumption was checked against. **`check_names`**: each criterion's
check is a project check or a spec check, and no spec check has a project check's name.

**What is compared.** `approve` and `check` look at the working tree. Preflight looks at `HEAD`
(`git ls-tree`, `git grep <pattern> HEAD`), so that half a chunk in the tree does not matter and
`--resume` gets the same comparison as any other build.

**`files`**: walks the open chunks in order over the files that git tracks, in the working tree also over
untracked files that are not ignored. `create` needs a path that does not exist at that point, `change` and `delete` one
that does. Only literal paths are tested, not globs. A `create` path that git ignores
(`git check-ignore`) is a problem: it would never be committed.

**`impact`**: finds the mentions of each name.
- Searched: file contents and file paths of tracked files. Not searched: `specDir` and `reportDir`
  (they are history and mention everything), ignored, untracked and binary files.
- Matching is exact and case-sensitive, on whole words: if the name starts (ends) with a letter,
  digit or `_`, the character before (after) it must not be one. So `status` does not match
  `status_code`, and `shorten` does not match `shortened`. Other spellings (`wf_build`) need an item
  of their own.
- `git grep -lIF -e <name>` finds candidate files, a Python regular expression decides.
- `in <glob>` limits the search. Globs use `glob_match` from `run-guardrails.py`.
- Before the build, for both kinds: every file found matches a path or glob on a file line of any chunk,
  or a `keep` of the same item. If nothing at all is found, that is a problem too: the name is
  probably mistyped. That last rule is skipped once a chunk is finished. The whole search is skipped
  when no chunk is open, so that a fix after a failed `verify` may mention a changed name.
- After the build nothing more is checked for `changed` names.
- **Common names** are handled by the writer, with `in`, with a longer text (`status: approved`) or
  with a `keep` glob. The message lists at most 20 files and the total, and says so.

**`leftovers`**: for `removed` names only, files that still mention the name and match no `keep`. It reads
the working tree, new files included; a file that no longer exists has no mentions. After
chunk n it looks at the existing files that match a file line of chunk n and none of a later chunk, so the builder gets the report
while it can still act. In `verify` it looks at everything; a finding there makes the step `fail`, which
ends the run as `failed`, as a failing check in `verify` does today. A person commits a fix and runs the
build again: no chunk is open, so it goes straight to `verify`.

**`baseline`**: runs all project checks, then all spec checks, on the tree as it is, without stopping
at the first failure. A check that a `new` criterion names must fail; every other check must pass. So
a broken starting point costs no LLM call. For a `new` check, "could not be started" (exit 126 or 127)
counts as failing, since the script may be what the build creates, and is shown as such. A timeout is
a problem for every kind. The tree must be the same before and after, compared with
`guardrails.tree_snapshot` as `run_checks` does; if not, that is a problem and names the files.

Ctrl-C has to stop the running command too. Today `run_check` starts it in its own process group and only
`main()` of the script kills that group, so from inside the factory it would go on running. `run_check`
therefore kills the group on any exception that ends it.

It runs in `approve`, in `check --run-checks`, and in preflight when no chunk is finished and `--resume`
is not given. With `--resume` on the first chunk, the approval is the proof: it is only written after a
baseline without problems, and it holds the results.

### Which checks run when
- A check that a `new` criterion names is **due** from the last chunk that covers any criterion naming
  it. Before that it is expected to fail and does not run. This also holds for a project check, for a
  ticket that repairs a red test suite.
- All other project checks and spec checks run after every chunk, also after one that covers nothing or
  only `manual` criteria.
- `verify` runs everything.

### `factory check` and `factory approve`
`check` prints the problems on stderr (exit 2), or a summary and the steps as today (exit 0). It also says
whether the spec is approved, which is not a problem either way. `--json` prints `data` instead of the
summary; with problems it prints nothing on stdout. `--run-checks` adds the baseline: it prints the
commands and runs them without asking, since the option asks for exactly that.

`approve` goes through the same stages. Before the baseline it shows the spec's own commands and asks,
because they are new with every spec, often written by an LLM, and run with the user's rights:
```
This spec runs these commands on your computer, now and during the build:
  slug-tests     python3 -m unittest tests.test_slugify
  rename-tests   python3 -m unittest tests.test_shortened
Run them now? [y/N]
```
Anything but `y` or `yes` runs nothing and approves nothing (exit 1). A spec without `## Checks` skips this
question; the project checks come from a committed config and need none. The build does not ask: the
approval covers it. After the baseline comes the summary, with the second question:

```
DEMO-2 version 1: Rename shorten and add slugs
docs/specs/demo/demo-2-slugs.v1.md

Chunk 1: Rename shorten to shortened   (AC3)
  change textkit.py
  delete legacy.py
...
AC1  new        slug-tests    fails now, as it should   python3 -m unittest tests.test_slugify
AC4  unchanged  tests         passes now
AC5  manual     for you to look at after the build
Removed `shorten`: 5 files, 4 in chunks, 1 kept
Allows changes to protected files: none
Not read by the factory: ## Rollout

Approve this spec? Nothing can change it afterwards. [y/N]
```

- The Impact line counts the files that `impact` found. For `changed` it starts with `Changed`. The
  protected files are the literal chunk paths that match `protectedPaths`. The last line is left out
  when every section was read.
- `y` or `yes` writes `<spec file without .md>.approval.json` (exit 0). Anything else writes nothing
  (exit 1).
- `--yes` prints the same commands and summary, and skips both questions. Problems still stop it (exit 2).
- Without `--yes` and without a terminal on stdin it stops before the first question, having run no
  command (exit 2): `approve asks questions; run it in a terminal, or add --yes`.
- Already approved and unchanged: says so, exit 0. Already approved but changed: exit 2 with
  `version 1 was approved with another text. Restore it, or save your text as version 2.`

The approval file, with `schemas/approval.schema.json`:
```json
{
  "version": 1,
  "spec": {"id": "DEMO-2", "version": 1, "file": "demo-2-slugs.v1.md", "sha256": "<64 hex digits>"},
  "approvedBy": "<git user.name>",
  "approvedAt": "2026-12-20T16:00:00+00:00",
  "confirmedBy": "<prompt, or --yes>",
  "commit": "<HEAD at approval>",
  "baseline": {"tests": "pass", "slug-tests": "fail", "rename-tests": "fail"}
}
```
The hash is the one of the text that was checked. If the file differs when the approval is written,
`approve` writes nothing and says that the spec changed meanwhile (exit 2).
`approvedBy` is `git config user.name`; without one, `approve` stops (exit 2) and says how to set it.
`approve` does not commit. As today, preflight commits the design output when it is the only
uncommitted change and no chunk is finished. **Design output** is: the specs and approval files of every
version of this ID, its assets folder, its ledger file, and its build reports.

### Building
**Preflight** stops with a message, before any LLM call, unless all of this holds, in this order:
1. The branch rules of today.
2. An approval exists and its ID, version and hash match the file.
3. Progress can be read (below).
4. The tree is clean, or `--resume` is given, or only design output is uncommitted and no chunk is
   finished (then it is committed). With `--resume`, the spec and its approval must be the same as in
   `HEAD`.
5. `check_names`, `files` (open chunks only) and `impact` find no problem, nor does `sources` if no chunk
   is finished. This also holds with `--resume`.
6. `baseline` finds no problem, if no chunk is finished and `--resume` is not given.

A problem in 5 or 6 means that the repo has moved on since the approval. The message ends with
the advice for a new version (below). There is no way to build anyway. If no chunk is finished, the message for
`files` and `baseline` also says what to do when the work is in fact on this branch and its progress lines
were lost: the `git commit --allow-empty` command, with the right message, that records a chunk as done.

**Progress.** A chunk commit's message is the subject `<id> <chunk title>`, a list of the worker's
deviations and spec gaps if any, and the progress lines, with an empty line between the three:
```
WF-20 Add slugify

- Deviation: named the helper `_clean`
- Spec gap: nothing said about tabs; treated as a separator

Factory-Chunk: WF-20 v1 chunk 2 sha256:0123456789abcdef
Factory-Run: 20261220T160000000000Z
Factory-Worker: opus (claude-opus-5-5)
```
with the first 16 digits of the spec's hash. `Factory-Run` is the run ID that is also in the report's file
name. `Factory-Worker` is written as today: the worker's name in the config and its `model`.

`progress.read(root, spec)` goes through all commits of `HEAD`, merges included, whose message contains `Factory-Chunk: <id> v` and reads every line that matches
`^\s*Factory-Chunk: (\S+) v(\d+) chunk (\d+) sha256:([0-9a-f]{16})\s*$`. One commit can hold several.
It returns `{chunk: commit}`, or refuses:

| Found | Message says |
|-------|--------------|
| this version with another hash | the spec was changed after chunks were built from it |
| another version | the advice for a new version |
| chunk 3 but not chunk 2 | which chunk is missing |
| a commit in `HEAD` that says `This reverts commit <a chunk commit>`, even if that was reverted again | chunk n was reverted, and the advice for a new version |

So a rebase changes nothing, and a squash keeps the progress as long as the message keeps the lines.
If the lines are lost, preflight stops, since the files and checks no longer look like a fresh start, and
says how to record the chunks (see above).

**Known limit:** a reverted chunk still counts as finished when the revert names a commit that is not in
`HEAD` any more (a revert, then a rebase) or names a merge commit (`git revert -m 1`). `verify` fails then
if a `new` check covers the chunk; a chunk with only `manual` criteria or none goes unnoticed.

**The advice for a new version** comes from one function, so that no message sends anyone to a version
that `approve` would refuse. If a chunk of this ID is on the default branch: `version <n> is merged; use a
new ticket ID`. If no chunk is finished: `write version <n + 1>`. Otherwise it prints these commands, with real names, shell-quoted, one file per
argument and no globs. The first only if such files exist, the last only if it has files to name:
```bash
# unfinished work of version 1, everything uncommitted that is not design output
git stash push -u -m "WF-20 v1, unfinished" -- <files> &&
git switch -c wf-20-v2 <merge base> &&
# design output that is committed on the old branch and missing or different at the merge base
git checkout <old branch> -- <files>
```
While a tracked file of the design output has uncommitted changes, it prints none of them but names the
files and says to commit or restore them first: `git switch` could refuse, or the last command could
overwrite them.

So version 1's spec, approval and build reports come along and are committed with version 2's. An
uncommitted version 2 comes along by itself. The default branch is found as
today; `Run.default_branch()` becomes `default_branch(root)` in `common.py`, and the merge base is the one with it. Without a default branch, the message names the first
chunk commit and says to start before it. On the default branch itself, the chunks count as merged.

**Per chunk.** The runner writes a scope file into the step's folder and calls
`run-guardrails.py --scope <file> --base <sha> --attempt <k> --report <path>`:
```json
{"version": 1, "doc": "<spec path>", "chunk": 2,
 "files": [{"op": "create", "path": "tests/test_slugify.py"}],
 "locked": ["docs/specs/**/*.approval.json", "docs/specs/demo/demo-1-other.v1.md"],
 "skipChecks": ["tests"],
 "extraChecks": [{"id": "slug-tests", "run": "python3 -m unittest tests.test_slugify", "timeoutSec": 600}]}
```
`--scope` replaces `--doc` and `--chunk`; those keep working for `/wf-build`. Differences with
`--scope`:
- Read from the base commit: the project's config, as today. Not read from a commit: the scope file,
  which the runner writes just before each call from the spec it verified in preflight.
- `doc` is the spec. Changing it is `doc-edited`, as with `--doc`. Order and kind of the other rules stay:
  shrink-only files are exempt from scope, and a literal path in `files`, whatever its `op`, allows a
  change to a protected file. `.claude/guardrails.json` can never be allowed.
- A changed file that matches `locked` is a `protected` failure that nothing can allow. The runner lists
  every approval file under `specDir`, as a glob, and every spec that has one, as a path. So a broad
  entry like `docs/**` cannot change an approved spec.
- A changed file must match an entry whose `op` fits what happened to it: `create` was not in the base
  and exists now, `change` was and is, `delete` was and is gone. Otherwise the failure is `scope`.
- A literal `create` or `delete` that did not happen is a new failure kind, `missing`, after `scope`.
  A `change` that was not needed is not a failure; the build report lists the literal `change` paths that
  the chunk's commit does not touch.
- A scope file that is missing, is not JSON or lacks a key is exit 2. It has no schema file, since only the
  runner writes it. `doc` and all paths are relative to the repo root.
- The project checks run without `skipChecks`, then `extraChecks`. An extra check that cannot start
  (exit 126 or 127) is an ordinary `check` failure, so the builder gets it as feedback. For a project
  check it stays exit 2, as today.
- `--all --scope <file>` runs all project checks, then `extraChecks`, and ignores the rest of the file. It
  does not stop at the first failure, so that every criterion gets a result.

If the script passes, the runner adds the `leftovers` as failures of kind `impact` to the same report.
The script's report has `result: fail` for `missing` too, and the runner sets `fail` when it adds
`impact`; so `decide()` does not change, and both are retried, then parked, like `scope`. The commit holds only the chunk's files.

**The builder's brief** gets a line `Progress: {progress}`, a new placeholder: the path of `progress.md`,
which the runner writes into the step's folder. It replaces Chunk progress and As-built:
```markdown
# Finished chunks
## Chunk 1, commit 1a2b3c4d5e
<output of git show --stat --format=%B>
# Checks that chunk 2 has to pass
- tests: `python3 -m unittest discover -s tests -t .`
- slug-tests: `python3 -m unittest tests.test_slugify`
```
With no finished chunk, the first part says `None`. The review step gets the same file and the same line in
its brief, without the second part, because the reviewer has no shell to read commit messages with.

**Prompts.** `phiwer/factory/prompts/implementer.md` and `reviewer.md` are copies of the two agent
prompts, rewritten for the new format. The agents stay as they are for `/wf-build`. The answer schemas
(`implement-output`, `review-output`) do not change. What differs:
- *Implementer:* no check of `status:`; the runner has done that. It reads its `### Chunk n` section, the
  criteria that chunk covers, Interfaces, Edge cases, Out of scope and Stop if, then the `Progress:`
  file. It never edits the spec or the approval. Deviations go in `deviations`, guesses in `docGaps`.
  `STOPPED` also when something under Stop if happens, when an assumption is wrong (for an accepted one:
  unless "If wrong" covers it), and when a rejected option under Decisions looks necessary. The
  guardrail section also explains `missing` (a listed file was not created or deleted) and `impact` (a
  file still mentions a removed name).
- *Reviewer:* judges against the acceptance criteria, Decisions, Interfaces, Edge cases and Out of scope.
  For each `new` criterion: does the test behind its check really show that behaviour? `manual` criteria
  are left to a person. Deviations named in the `Progress:` file are known, not findings.

**Workers.** The builder comes from `--worker`, else from `roles` in the config. The spec has no say.

### One build report per run
- `docs/builds/<id>-v<version>-<run id>.md`, never overwritten. `build()` writes and commits it, so it
  is no longer a workflow step: `uses: report` is removed from `workflow.schema.json`.
- Every run that gets past preflight writes one, also when it parks, fails or is interrupted. Only the
  report and the ledger are committed, so a parked chunk stays uncommitted in the tree.
- Frontmatter: `type: Build Report`, `title`, `id`, `version`, `sha256` (full), `result` (`passed`,
  `parked`, `failed`, `error`, `interrupted`), and with the values of today `review`, `checks`, `base`,
  `head`, `run`, `cost_usd`, `generated`. `head` is the tip before the report's own commit.
- How a run ends as `parked`, `failed`, `error` or `interrupted` is decided in `build()` as today.
- If the report cannot be committed (a hook that runs the tests will refuse while a broken chunk is in the
  tree), the report moves to the run's folder in `.factory/runs/` and the ledger gets its old content
  back, so that neither looks like part of the chunk on `--resume`. The run keeps its result and exit
  code, and prints a warning with the reason and the path.
- Body: why it stopped, if it did. Chunks, with attempts, or the commit when an earlier run built it.
  **Acceptance criteria**, each with its kind, check, result before the build (from the approval) and
  result now. The result now comes from `verify` in this run and nowhere else; without one it says
  `not verified`. `manual` ones say `to be checked by a person`, and ones whose chunk was not built say
  `not built`. Deviations and spec gaps. Files listed under `change` that did
  not change. Then review findings, spec and code differences, and LLM calls as today.

### What this ticket does not do
- No `factory` on the `PATH` (WF-15). No change to what `/wf-design`, `/wf-build` and `/wf-close` do,
  except the hand-off text in `/wf-design` (WF-16).
- No conversion of old-format specs.
- No approval for evals: a case tests one step, so `evals.py` reads its spec with `contract.py` only. The
  step itself runs through `execute()` as in a build, so it gets the same brief, with a `progress.md`
  that says `None`. The `guardrails` grader calls the script with a scope file, like the runner.
- `.claude/guardrails.json` stays required for a build.
- No signature or access control on approvals.

## Alternatives

### One ticket for everything
Lost: the format, a command on three systems and three skills fail in different ways, and each of the
three parts leaves a working system on its own.

### A new version keeps the chunks that did not change
Cheaper: a one-line correction would not rebuild everything. WF-2 would have needed it (a file added
and a renumbering after its chunks were built). Lost: those chunks were built and reviewed against
another text, which is the uncertainty this ticket removes. Building a chunk costs cents.

### Criteria that only name a check, or a warning when it already passes
Lost: most criteria would name the whole test suite, which is green whether or not the new test exists.
A check that fails before and passes after is the cheapest proof that code can give.

### One kind of Impact search
Lost: a removed name should have no mentions left, a changed one should have many. With one kind the
script could not check the result at all.

### Allow prose in the strict sections and read only the lines that fit
Friendlier to write. Lost: a mistyped criterion would silently be a comment.

### YAML or JSON for the strict sections
Easier to parse exactly. Lost: the decision of 2026-12-20 is one Markdown file, and the standard
library has no YAML parser.

### Progress as a state file, a git note or a tag
Lost: a state file drifts from the branch. Notes and tags are not pushed by default and point at
commits that a rebase replaces.

### Approve only in a terminal, without `--yes`
It would stop a script or an LLM session from approving by accident. Lost (user, 2026-12-20): scripts
and CI need it. `confirmedBy` shows which approvals were made that way.

### Show the spec's commands without asking before they run
One question less. Lost (user, 2026-12-20): a harmful command would have run before anyone could say no.

### Ask and record when the repo has moved on
The build would show the new mentions and go on if a person agrees. Lost (user, 2026-12-20): the
approved text would no longer cover everything, and a build could wait for a person.

### Compare finished chunks with the tree, to catch every revert
Lost (user, 2026-12-20): more code, and it would also stop a build after a deliberate later change.

### One prompt for both formats
Keeps WF-4's single prompt. Lost: until WF-16 it would have to explain two formats to a worker that
only ever sees one. The duplication ends when `/wf-build` goes.

### Hash the git blob instead of the file
Git normalises line endings by itself, depending on the user's settings. Lost: it does not work for an
uncommitted spec on every setup, and nobody can check it with a common tool.

## Implementation

### Before the build (the maintainer, not a chunk)
1. Commit `.claude/guardrails.json` (created during design, committed with this spec). The factory
   needs it and no chunk may touch it:
   ```json
   {
     "version": 1,
     "checks": [
       {"id": "script-tests", "run": "python3 -m unittest discover -s phiwer/scripts/tests", "timeoutSec": 300},
       {"id": "factory-tests", "run": "python3 -m unittest discover -s phiwer/factory/tests", "timeoutSec": 600}
     ]
   }
   ```
2. Commit `ROADMAP.md` with this spec. Commit, move or ignore the untracked `delta-report` (a link to another project), `docs/prompts/`
   and `.obsidian/`: a build needs a clean tree.
3. **Build with a copy of today's factory**, not with the files that the chunks change. The runner
   starts `run-guardrails.py` and reads prompts and schemas from its own folder during the build:
   ```bash
   D=$(mktemp -d) && git archive HEAD phiwer | tar -x -C "$D"
   # for this build only: 10 USD and 2 hours per Opus call, 40 USD per run
   sed -i 's/"maxCostUsdPerRun": 25/"maxCostUsdPerRun": 40/; s/"maxCostUsd": 5, "timeoutSec": 3600/"maxCostUsd": 10, "timeoutSec": 7200/' \
     "$D/phiwer/factory/defaults/config.json"
   python3 "$D/phiwer/factory" build WF-14 --branch wf-14
   ```
   Keep the folder until the build is done, and use the same copy for `--resume`.

| Chunk | File | Change | Why |
|-------|------|--------|-----|
| 1 | `phiwer/factory/contract.py` | New: `parse`, `find`, `spec_hash`, as in "Reading a spec" and "Finding and identifying a spec". Nothing uses it yet | The reader |
| 1 | `phiwer/factory/schemas/spec.schema.json` | New: the shape of the `data` example, with every key required, no other keys, and `in`, `source` and `check` allowed to be `null`. Beside the old `build-input.schema.json`, which goes in chunk 5 | Documents the input |
| 1 | `phiwer/factory/tests/fixtures/complete/**` | New: a small repo with the spec from "The fixture" below | The complete example |
| 1 | `phiwer/factory/tests/test_contract.py` | New tests | |
| 1 | `phiwer/factory/spec-template.md` | Keep its structure, questions and comments, and change the form to what is decided here: title only in the heading, `new`/`unchanged`/`manual`, `removed`/`changed`, `in`, `note`, `timeout`, strict sections. The notice that the factory does not read it yet stays until chunk 6 | The template is the writer's guide |
| 2 | `phiwer/scripts/run-guardrails.py` | `--scope` in chunk and `--all` mode, failure kind `missing`; `run_check` kills its process group on any exception. No change in behaviour with `--doc` | The factory's chunks are not in a table |
| 2 | `phiwer/scripts/tests/test_run_guardrails.py` | Tests for `--scope` | |
| 2 | `phiwer/references/guardrails.md` | Describe `--scope` and `missing` | |
| 3 | `phiwer/factory/against_repo.py` | New: `sources`, `check_names`, `files`, `impact`, `leftovers`, `baseline`, and which checks are due after a chunk | |
| 3 | `phiwer/factory/progress.py` | New: `read`, and the message of a chunk commit | |
| 3 | `phiwer/factory/approval.py`, `phiwer/factory/schemas/approval.schema.json` | New: the summary, the question, writing and verifying the approval. The schema is the example's shape, every key required | |
| 3 | `phiwer/factory/engine.py`, `phiwer/factory/common.py` | Move `default_branch` from `Run` to `common.py` | `progress.py` needs it and cannot import the engine |
| 3 | `phiwer/factory/cli.py` | Add `approve`. `check` still reads the old format; chunk 5 switches it and adds `--run-checks` | |
| 3 | `phiwer/factory/tests/test_approval.py` | New tests, on a copy of the fixture repo | |
| 4 | `phiwer/factory/engine.py`, `phiwer/factory/steps.py`, `phiwer/factory/report.py`, `phiwer/factory/cli.py` | `build()` writes and commits the report at the end of every run that got past preflight, one file per run: `report.write` is called from `build()` instead of as a step, and gets the run's status and message. In the old format the name is `<ticket>-<run id>.md`, and the `- Build review:` line is written into the spec only when the run passed, because `/wf-close` reads it. Ticks and As-built lines stay until chunk 5. The frontmatter fields `id`, `version`, `sha256` and the criteria come in chunk 5 | Works with the old format too, so it is a step of its own |
| 4 | `phiwer/factory/workflow.py`, `phiwer/factory/schemas/workflow.schema.json`, `phiwer/factory/defaults/build.json` | Remove the `report` step | |
| 4 | `phiwer/factory/tests/test_factory.py` | Adapt, and add parked, failed and second-run reports | |
| 4 | `phiwer/factory/prompts/implementer.md`, `phiwer/factory/prompts/reviewer.md` | New, for the new format. Nothing uses them before chunk 5 | Keeps chunk 5 smaller |
| 5 | `phiwer/factory/cli.py`, `phiwer/factory/engine.py`, `phiwer/factory/steps.py`, `phiwer/factory/report.py`, `phiwer/factory/workflow.py`, `phiwer/factory/workers.py`, `phiwer/factory/common.py`, `phiwer/factory/evals.py` | Read the new format only: preflight, scope file, progress, brief, criteria in the report, builder from the config only | The switch |
| 5 | `phiwer/factory/spec.py`, `phiwer/factory/schemas/build-input.schema.json` | Delete | Replaced by `contract.py` and `spec.schema.json` |
| 5 | `phiwer/factory/defaults/build.json`, `phiwer/factory/schemas/workflow.schema.json` | Prompts from `prompts/`, the `Progress:` line in both briefs | |
| 5 | `phiwer/factory/evals/**` | The specs of all five cases in the new format, named `demo-1-<name>.v1.md`, with the same promises: Verification items become criteria (`unchanged: tests` or `manual`, since the fixture repos have no test files per criterion), and the table becomes a chunk. `doc` in each `case.json` follows. Both review cases lose the ticked spec under `change/`; the one in `repo/` is enough. Repos, hidden tests and graders stay | |
| 5 | `phiwer/factory/tests/**` | Tests for the new build; the old-format spec in `test_factory.py` is replaced | |
| 6 | `phiwer/factory/README.md`, `README.md`, `phiwer/factory/spec-template.md` | Describe approve, the new input, progress, reports and "build the factory with itself" (the copy above). In the template only the notice at the top changes | |
| 6 | `phiwer/skills/wf-design/SKILL.md` | The hand-off names only `/wf-build` again | The factory no longer reads what `/wf-design` writes |
| 6 | `phiwer/references/guardrails.md` | The factory uses `--scope`, `/wf-build` uses `--doc` | |
| 6 | `phiwer/.claude-plugin/plugin.json` | Version 2.14.0 (today 2.13.0) | |

Chunk notes: built in this order. 1, 2 and 4 need no earlier chunk, 3 needs 1, 5 needs 1 to 4, 6 needs 5.

### Chunk progress
Ticked by the factory with each chunk's commit.
- [x] Chunk 1: Read specs in the new format (attempts: 1)
- [x] Chunk 2: Let the guardrails take a scope file (attempts: 1)
- [x] Chunk 3: Approve a spec and read progress from commits (attempts: 1)
- [x] Chunk 4: Write one build report per run and the new prompts (attempts: 1)
- [x] Chunk 5: Build from approved specs (attempts: 1)
- [x] Chunk 6: Document the new build and release 2.14.0 (attempts: 1)
- Build review: VIOLATIONS: 1 blocker/major after 1 pass(es) on 818dc095fce887a1b67deafc1e2fd8f862a773e9..5bb8b589ebfaaafdb9cd415ab2ec9f291956be4e; checks green; guardrails: PASS; attempts: 1=1, 2=1, 3=1, 4=1, 5=1, 6=1; report: `docs/builds/wf-14-build.md`

### The fixture
`phiwer/factory/tests/fixtures/complete/` is a small repo. `fixtures/` gets no `__init__.py`, so that
`unittest discover` does not run the tests in it. `tests/test_slugify.py` and `tests/test_shortened.py`
are missing on purpose: the build would create them. Tests copy the folder and make it a git repo.
```python
# textkit.py
def shorten(text, limit):
    return text if len(text) <= limit else text[:limit - 1] + "…"

# report.py
from textkit import shorten

def report_line(title):
    return "* " + shorten(title, 10)

# legacy.py
from textkit import shorten

def cut(text):
    return shorten(text, 10)

# tests/__init__.py is empty

# tests/test_textkit.py
import unittest
from textkit import shorten

class ShortenTest(unittest.TestCase):
    def test_cuts(self):
        self.assertEqual(shorten("abcdef", 4), "abc…")

# tests/test_report.py
import unittest
from report import report_line

class ReportTest(unittest.TestCase):
    def test_line(self):
        self.assertEqual(report_line("a"), "* a")
```
`.gitignore` is `__pycache__/`; without it the checks would dirty the tree. `CHANGELOG.md` is ``# Changelog`` and ``- 1.0: `shorten` cuts a text``. `.claude/guardrails.json` has one
check, `tests`: `python3 -m unittest discover -s tests -t .`. The spec is
`docs/specs/demo/demo-2-slugs.v1.md`:

````markdown
---
type: Spec
spec_format: 1
id: DEMO-2
version: 1
---

# Rename shorten and add slugs

## Problem
Article addresses are typed by hand and contain typos. Authors need one derived from the title.
Callers also read `shorten` as a command that changes its argument, and ignore the result.

## Plan
`slugify` in `textkit.py` builds an address from a title. `shorten` becomes `shortened` and behaves
as before. `legacy.py` only forwards to it and goes away.

## Assumptions
- A1 [verified: `report.py`, `legacy.py`]: These are the only callers of `shorten`.
- A2 [accepted]: Titles are in English. If wrong: other letters count as separators; do not add
  transliteration.

## Decisions
- D1: Raise `ValueError` for a title without usable characters over returning an empty text,
  because an empty address leads to the index page.

## Interfaces
- `textkit.slugify(text: str, limit: int = 40) -> str`
- `textkit.shortened(text: str, limit: int) -> str`

## Edge cases
- default: raise `ValueError`
- the cut falls on a separator: the result does not end in `-`

## Impact
- removed `shorten`
  - keep `CHANGELOG.md`: describes an earlier release
- removed `legacy`
- changed `report_line`
  - keep `tests/test_report.py`: proves that the output stays the same

## Out of scope
Transliteration, and redirects from old addresses.

## Stop if
- `report_line` gives another output than before.

## Checks
- slug-tests: `python3 -m unittest tests.test_slugify`
- rename-tests: `python3 -m unittest tests.test_shortened`, timeout 60

## Acceptance criteria
- AC1 [new: slug-tests]: When the title is `Hello, World!`, `slugify` shall return `hello-world`.
- AC2 [new: slug-tests]: When the title has no letter or digit, `slugify` shall raise `ValueError`.
- AC3 [new: rename-tests]: `shortened("abcdef", 4)` shall return `abc…`.
- AC4 [unchanged: tests]: `report_line` shall return the same text as before.
- AC5 [manual]: The new line in `CHANGELOG.md` tells an author what they can do now.

## Chunks

### Chunk 1: Rename shorten to shortened
- covers: AC3
- change `textkit.py`: rename the function
- change `report.py`: call `shortened`
- delete `legacy.py`: nothing calls it
- delete `tests/test_textkit.py`: its cases move to the new test file
- create `tests/test_shortened.py`: the cases for `shortened`

### Chunk 2: Add slugify
- covers: AC1, AC2, AC5
- change `textkit.py`: add `slugify`
- create `tests/test_slugify.py`: AC1, AC2 and the cut on a separator
- change `CHANGELOG.md`: one line about `slugify`
- note: keep `slugify` free of regular expressions that depend on the locale

## Open questions
None
````

## Verification
All with `python3 -m unittest discover` on the two test folders, no LLM calls.

**Chunk 1.** The fixture spec gives no problem, and `data` has 2 chunks, 5 criteria, 2 spec checks and
3 Impact entries with 2 `keep`s. For every pattern in the table, one line that breaks it gives the right line number,
section and expected form. One test per rule in step 6. Two broken lines give two problems. A
misspelt optional heading is listed as not read. The hash is the same with LF and CRLF and differs
after any other change. An old-format spec gives the old-format message. The highest version is found.

**Chunk 2.** Each `op` with a file that fits and one that does not; `missing` for `create` and
`delete`; `skipChecks` and `extraChecks` in both modes; a protected file named literally is allowed, a
`locked` one is not, not even through a glob; an extra check that exits 127 is a `check` failure. `--all --scope` with two failing checks reports both. An
interrupted `run_check` leaves no process behind.
The existing test cases pass without being edited.

**Chunk 3.** On the fixture repo: `approve` with `y`, with `n` to each question (after
`n` to the first, no command has run), with `--yes`, without a terminal, twice,
and after an edit, also an edit made while the question is open. Files: an ignored `create` path. Advice: no chunk finished, chunks on
this branch, chunks on the default branch, and a ledger with uncommitted rows (no commands printed, rows
still there). Impact: a file outside chunks and keeps is reported; `shortened` is no mention of `shorten`; a
path counts; `in` limits; a name that is nowhere is reported; more than 20 files are cut. Baseline: a `new` check that passes, an
`unchanged` check that fails, a `new` check that cannot start, and a check that writes into the tree. Progress: after a rebase, after
`git merge --squash` with the default message, and each row of the refusal table.

**Chunk 4.** A passed, a parked and a failed run each leave one committed report, two runs leave two,
and a parked chunk is still uncommitted afterwards. With a commit hook that fails, a parked run stays
`parked` with exit 1, the tree holds only the chunk's work, and `--resume` then works.

**Chunk 5.** The fixture spec builds with the fake worker, and the spec and approval files have the
same bytes before and after. Refused: not approved, changed after approval, version 2 on version 1's
branch (by `approve` too), a path to version 1 when version 2 exists, and `--resume` after a commit that
adds a new mention of a removed name. A fix after a failed `verify` that mentions a `changed` name in a new
file is accepted. A chunk that leaves `shorten` in `report.py` is retried with an `impact` failure. `slug-tests`
does not run in chunk 1. A build parked in chunk 2 resumes without redoing chunk 1, although chunk 1 deleted `legacy.py`,
which A1 cites. From a version 1 parked with uncommitted work, the printed commands lead to an approved
and built version 2, with version 1's spec and report in the new branch. The reviewer's brief names a
progress file with chunk 1's deviation. The report shows
AC1 as failing before and passing now, and AC5 as to be checked by a person. All non-LLM eval cases
pass.

**By hand, after chunk 5:** `factory eval all` with a real LLM passes as before, and one real build of
the fixture repo.

**Must not change:** `/wf-build` with guardrails (same `--doc` calls, same output), the token ledger's
format, the exit codes of `build`, the rule that only checked work is committed.

## Decisions log
- 2026-12-20, user: before this session, see "Decided" under WF-14 in `ROADMAP.md`.
- 2026-12-20, user: tier large; three tickets.
- 2026-12-20, user: version 2 starts over, on a branch without version 1's chunks.
- 2026-12-20, user: a check for new behaviour must fail before the build and pass afterwards.
- 2026-12-20, user: Impact has `removed` and `changed`, whole words, optionally limited to a path.
- 2026-12-20, user: if the repo has moved on since the approval, the build refuses; write a new version.
- 2026-12-20, user: `approve` has `--yes`.
- 2026-12-20, user: this repo gets a `.claude/guardrails.json` for now. Later the factory is not a
  Claude marketplace plugin but an install outside any repo (WF-15).
- 2026-12-20, user: first critic round (1 blocker, 4 major, 8 minor, 1 nit): all accepted, except that
  missed reverts are documented as a known limit instead of fixed.
- 2026-12-20, user: `approve` shows the spec's commands and asks before it runs them.
- 2026-12-20: second critic round (0 blocker, 4 major, 7 minor, 1 nit): fixes for all written into the
  draft. The critic cap (two rounds) is reached; no critic has seen these fixes.
- 2026-12-20, user: this build gets 10 USD per builder call and 40 USD per run.
- 2026-12-20, user: design approved, with the accepted risks under Assumptions, the known limit for
  reverted chunks and the residue under Open questions. Builder: Opus, medium effort.

## Open questions
- The fixes for the second critic round have not been seen by a critic. Accepted by the user, 2026-12-20.
- The goldfish cap (three rounds) was reached with the verdict GAPS. The last list was answered in the
  text afterwards, and no goldfish has tested those answers. Accepted by the user, 2026-12-20.

## As-built
- Chunk 1: `frontmatter()` is copied into `contract.py` instead of moved, because `spec.py` is not listed for this chunk and is deleted in chunk 5; the copy splits on newline only, so that line numbers agree.
- Chunk 1: `parse` accepts bytes as well as text, so that a file that is not UTF-8 is an ordinary problem, and it returns `None` as data when there are problems.
- Chunk 1: Added public helpers beside the planned functions: `versions` (all versions of an ID), `approval_path` and `format_problems`, for later chunks.
- Chunk 1: Extra problems beyond the listed rules: a check name used twice under Checks, a timeout below 1 second, and a fenced block that is never closed (it could hide sections such as Open questions).
- Chunk 1: A rule that depends on a line that could not be read is skipped, so one broken line does not cause follow-up problems.
- Chunk 1, spec gap: Who refuses a path to a lower version: `find` returns that path, and `approve` and `build` have to compare it with `max(versions(...))`.
- Chunk 1, spec gap: A new-format path outside `<specDir>/<prefix>/` is not covered by the spec; `find` refuses it as being in the wrong folder.
- Chunk 1, spec gap: Only spec_format missing is described; another value than 1, or a missing or broken frontmatter block, also gives one problem and stops the reading.
- Chunk 1, spec gap: The spec does not say whether a blank line ends an item; here it does not, so indented lines after it still belong to the item.
- Chunk 1, spec gap: An empty Checks section is accepted, while an empty Open questions section is a problem, since the spec says `missing or None`.
- Chunk 1, spec gap: `None. reason` is accepted as well as `None: reason`, because the wording allows both readings.
- Chunk 1, spec gap: Numbers are normalised, so `A01` and `A1` count as the same ID.
- Chunk 1, spec gap: HTML comments are removed before fences are looked at, as the steps say, so an unclosed `<!--` at the start of a line inside a fenced example is a problem too.
- Chunk 2: With a scope file, `scope` failures also carry `op` (what happened to the file) and `missing` failures carry `op` (what should have happened), so the builder can see why a listed file was refused.
- Chunk 2: The stdout summary now lists every failing check and divides the 30 lines among their output, because `--all --scope` can report several; output with one failing check is unchanged.
- Chunk 2: The error text when no mode argument is given now also names --scope; the exit code is the same.
- Chunk 2, spec gap: `--all --scope` ignores the rest of the file, but a file that lacks a key is exit 2: here --all requires only `version` and `extraChecks`, and chunk mode requires every key.
- Chunk 2, spec gap: A `create` path that exists but is ignored by git counts as `missing`, because it would never be committed.
- Chunk 2, spec gap: `locked` also applies to files under shrinkOnlyPaths, since nothing can allow a change to a locked file.
- Chunk 2, spec gap: The spec does not say what happens to a file that was staged and then deleted before the run: it fits no op, so it is a `scope` failure.
- Chunk 2, spec gap: `baseline` in chunk 3 calls `run_check` directly: exit 126 or 127 raises GuardrailError unless the check dict has `extra: True`, in which case it is an ordinary failure.
- Chunk 3: Run.default_branch() stays as a one-line wrapper around common.default_branch, because steps.py still calls it and is not listed for this chunk; it can go when steps.py changes.
- Chunk 3: progress.read takes the factory config as a third argument, because the advice for a new version needs specDir and reportDir to recognise design output.
- Chunk 3: The printed commands start with `git reset -q` when something is staged and unfinished work has to be stashed, because `git stash push -- <file>` cannot name a file that was deleted with `git rm`.
- Chunk 3: Paths with glob characters are printed as `:(literal)path` in those commands, so that git does not expand them.
- Chunk 3: leftovers returns guardrail failure entries (kind impact, path, name) instead of texts, so that chunk 5 can add them to the report as they are; baseline returns the results together with the problems.
- Chunk 3: Added public helpers for chunk 5: approval.find, approval.load, approval.verify and approval.stop_on, against_repo.compare, against_repo.not_due and against_repo.all_checks, progress.is_design_output, and progress.record_command (the `git commit --allow-empty` command).
- Chunk 3: approve compares an existing approval with the file before it parses the spec, so that an edit that also broke the format still gets the message about the approved text.
- Chunk 3: progress.read also refuses a progress line for a chunk number that the spec does not have.
- Chunk 3, spec gap: The spec does not say what approve does when chunks are finished but the approval file is missing; it refuses and says to restore the approval file, since the baseline can no longer show the state before the build.
- Chunk 3, spec gap: A verified source counts as existing only if git tracks it or it is untracked and not ignored; an ignored file is a problem, because preflight compares with HEAD and would refuse it.
- Chunk 3, spec gap: A file that matches both a chunk and a keep counts as kept in the summary, which is what the example (4 in chunks, 1 kept) requires.
- Chunk 3, spec gap: A file that a chunk changes but that only an earlier glob `create` could have made is reported as missing, because only literal paths are followed.
- Chunk 3, spec gap: Ctrl-C in approve is not described; it writes nothing and exits 1.
- Chunk 3, spec gap: A missing git user.name and a missing terminal are reported after the comparison with the repo and before any command runs; without a terminal this also holds for a spec that has no Checks section.
- Chunk 3, spec gap: The summary has no wording for a new check that cannot start or a chunk that covers nothing; it says `cannot start now, counts as failing` and `covers no criterion`. The approval file stores the former as `fail`.
- Chunk 3, spec gap: When version 2 already exists on version 1's branch, the advice names version 2 itself; otherwise it names the version after the last one built.
- Chunk 3, spec gap: If the default branch exists both locally and at origin, chunks on either count as merged, and the closest merge base is used.
- Chunk 4: workflow.py is listed for this chunk but did not change: the `report` step was only named in the schema, defaults/build.json and steps.py.
- Chunk 4: The report's `checks` field can now also be `fail`, because a run whose verify step failed now gets a report and `not-run` would be wrong.
- Chunk 4: The report takes chunk attempts from the committed spec instead of the working tree, because a stopped worker may have left an edit of the spec there; unbuilt chunks say `not finished`.
- Chunk 4: When the report of a passed run cannot be committed, the spec's `- Build review:` line is undone too, not only the ledger, so /wf-close finds no line for that run.
- Chunk 4: `build` prints the path of the build report after the summary line, and the warning about a failed report commit on stderr.
- Chunk 4: Removed the wrapper Run.default_branch(), as chunk 3 announced; steps.py calls common.default_branch directly.
- Chunk 4: The new prompts have no agent frontmatter, since only the factory reads them; the implementer prompt also explains the failure kind `step`, which the runner already writes for other failed steps.
- Chunk 4, spec gap: The spec does not say whether cost_usd and the LLM calls table cover one run or more: as today they include earlier runs whose ledger rows were never committed, which now only happens after a failed report commit or a killed run.
- Chunk 4, spec gap: Chunk 4 does not say which parts of the new report body it includes: `Why it stopped` is in, while deviations and spec gaps, unchanged `change` files and the commit of chunks built by an earlier run are left for chunk 5, together with the criteria.
- Chunk 4, spec gap: Ctrl-C while the report is being written is not described: it is treated like a failed commit, and the run keeps its result.
- Chunk 4, spec gap: After a parked run the branch contains a committed report and ledger rows, so they are part of the reviewer's diff in a later run; the new reviewer prompt says to skip them, the old one does not.
- Chunk 4, spec gap: `workers.py` tells the worker to answer with JSON `instead of the report format above`, so both new prompts keep a section called `Report format` that describes the JSON fields.
- Chunk 5: `common.py` is listed for this chunk but did not need a change.
- Chunk 5: `--resume` is refused when every chunk is already finished, because `verify` would otherwise pass on uncommitted work.
- Chunk 5: Preflight also refuses a spec or approval file that is not in HEAD although the tree is clean, which happens when git ignores it.
- Chunk 5: `workers.py`: the closing text of every prompt no longer says `Instead of the report format above`, because the new prompts describe the JSON fields there.
- Chunk 5: The hint after a parked or interrupted run now ends with the advice for a new version instead of telling people to correct the spec, and it is left out when preflight itself was interrupted.
- Chunk 5: Preflight no longer lists the protected files that the spec may change; the summary of `approve` shows them.
- Chunk 5: `impact` failures also name the removed name in the log and in the stop reason, for example `impact report.py (mentions shorten)`.
- Chunk 5: `run.json`, `input.json`, `result.json`, the `{ticket}` placeholder and `FACTORY_TICKET` keep their names and now hold the spec's `id`, because `step-result.schema.json` is not listed for this chunk.
- Chunk 5: The report leaves out the old `ticket` and `spec` frontmatter fields, which are not in the spec's list, and names the spec's path in the body.
- Chunk 5, spec gap: The report's file name uses the ID in lower case, as before; the spec only says `<id>`.
- Chunk 5, spec gap: `check` accepts a path to a lower version, since the spec says that only `approve` and `build` refuse one.
- Chunk 5, spec gap: `check --run-checks` does not run the checks once a chunk is finished and says so, because `new` checks may pass by then.
- Chunk 5, spec gap: A criterion counts as `not built` when any chunk that covers it is unfinished; this also applies to `manual` and `unchanged` criteria.
- Chunk 5, spec gap: Deviations and spec gaps in the report come from the commit messages of finished chunks and, for an unfinished chunk, from the worker's answers in this run; after a squash they are listed under all chunks of that commit.
- Chunk 5, spec gap: The files listed under `change` that did not change are reported for all finished chunks, including those from earlier runs; a chunk recorded with an empty commit therefore lists all its `change` files.
- Chunk 5, spec gap: When progress lines were lost, preflight prints one `git commit --allow-empty` command per chunk, because it cannot know which chunks are done.
- Chunk 5, spec gap: A worker's edit of the spec is still undone by the runner before the rest is judged, as before; the spec does not say whether `doc-edited` should now cost an attempt.
- Chunk 5, spec gap: The eval specs state the new behaviour as `unchanged: tests` instead of `manual`, because the reviewer prompt tells the reviewer not to judge `manual` criteria and the planted bug has to be found.
- Chunk 5, spec gap: Until chunk 6, `phiwer/factory/README.md` still links to the deleted `build-input.schema.json`.
- Chunk 6: The main README also mentions --scope in its section about the guardrails script, with a pointer to phiwer/references/guardrails.md.
- Chunk 6, spec gap: The spec does not say what users should do with a finished factory build until WF-16, since /wf-close only handles the old format; the factory README says that the skills do not write or close the new format yet.
- Chunk 6, spec gap: phiwer/skills/wf-close/SKILL.md still mentions a factory build's report in Step 1; it is not listed for this chunk, so it was left for WF-16.
- Chunk 6, spec gap: The copy recipe in the factory README leaves out the raised cost limits from 'Before the build', because the spec says they are for this build only.
- After the build (`88a0963`), the five findings of the build review were fixed:
  - Untracked files under `.claude/workflow/` and `.claude/worktrees/` are left out of every comparison
    with the working tree (`sources`, `files`, `leftovers`), not only of `leftovers`. Tracked files there
    are still searched.
  - `contract.py` refuses a path that is not in normal form, such as `./new.py` or `src//new.py`.
  - The comparison with the repo has a step that the Plan does not list, `locked_files`: an open chunk
    may not name an approved spec or an approval file.
  - On a timeout or Ctrl-C a child gets SIGTERM and up to 5 seconds before SIGKILL, so stopping can take
    about 10 seconds.
  - The commit of a resumed chunk takes deviations, spec gaps and worker from the earlier run folders of
    the same spec hash, so only while those folders exist. `run.json` has the new keys `sha256` and
    `resume` for this.
- At close (`24fda95`): notes of discarded work could still reach a resumed chunk's commit when the fresh
  build after it was interrupted in its first worker call. Fixed, with a test.
- Known and left: when a detached child holds the output open after a stop, `run_process` does not close
  the pipes. The tests show a `ResourceWarning`; a CLI run is not affected.

### Verification result
- Every item under Verification has a test. At close: 133 factory tests and 66 script tests pass.
- By hand, reported by the user on 2026-12-20: `factory eval all` with a real LLM passed 5 of 5 (0.35 USD),
  and a real build of the fixture repo (DEMO-2) passed with 0 review findings (0.35 USD).
- The `- Build review:` line above covers the build only. The commits after it, `88a0963` and `484349d`,
  were reviewed at close: CLEAN, 1 minor (fixed in `24fda95`) and 1 nit (left, see above). `24fda95` itself
  was tested but not reviewed.
- Changed by WF-15 (`docs/specs/wf/wf-15-standalone-install.md`): the factory is no longer started from the plugin's folder. It is installed with
  `uv tool install` and run as `factory <command>`, from `factory/` in this repo, and the plugin no longer
  contains it. "Build with a copy of today's factory" is replaced by the installed copy.

## Retrospective
- **Spec gaps found at build:** the chunks logged about 40, all settled by the builder without a STOPPED. Most
  were edge cases of reading the format (chunk 1) and of `approve` and progress (chunk 3).
- **Found by the build review:** 1 major and 4 minor. The major one was a search of untracked files that did
  not skip the prefixes the rest of the pipeline skips. Cause: the plan described `leftovers` without
  naming the existing rule in `run-guardrails.py`.
- **Found at close:** one fix from the review was incomplete for an interrupted run. Cause: the fix commit
  was made after the last review, and its test covered parked runs only.
- **Went well:** six chunks, each done on the first attempt, for 12.22 USD. Building with a copy of the old
  factory kept the running code apart from the code being changed.
- **To change:** review fixes made after the build review before closing, and test both ways a run can end
  early, parked and interrupted.
- **CLAUDE.md candidates:** none; this repo has no `CLAUDE.md` or `.claude/rules`.

## Token Usage (all phases)

| phase | subagents | output (non-cached) | total tokens |
|-------|----------:|--------------------:|-------------:|
| wf-design | 6 | 165,716 | 10,071,323 |
| wf-build | 7 | 195,213 | 4,807,007 |
| wf-close | 1 | 14,638 | 1,076,320 |
| **grand total** |  | **375,567** | **15,954,650** |

_"output (non-cached)" is generated tokens, which are never served from cache; the remainder of each phase's total is input, the bulk of it cache reads._
