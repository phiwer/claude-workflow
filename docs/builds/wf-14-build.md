---
type: Build Report
title: "Build from an approved, immutable spec: build"
ticket: WF-14
spec: docs/specs/wf/wf-14-immutable-spec.md
result: pass
review: violations
checks: pass
base: "818dc095fce887a1b67deafc1e2fd8f862a773e9"
head: "5bb8b589ebfaaafdb9cd415ab2ec9f291956be4e"
run: 20261220T164415826644Z
cost_usd: 12.22
generated: { by: "process:factory", at: "2026-12-20T17:17:16+00:00" }
---

# Build of WF-14: Build from an approved, immutable spec

## Chunks

| Chunk | Title | Attempts |
|-------|-------|----------|
| 1 | Read specs in the new format | 1 |
| 2 | Let the guardrails take a scope file | 1 |
| 3 | Approve a spec and read progress from commits | 1 |
| 4 | Write one build report per run and the new prompts | 1 |
| 5 | Build from approved specs | 1 |
| 6 | Document the new build and release 2.14.0 | 1 |

## Review

Advisory: the factory records these and fixes none of them.

- **major** `phiwer/factory/against_repo.py:173` (Correctness; spec 'leftovers' and 'impact' (preflight promises a repo that fits before any LLM call)): `leftovers` searches untracked files that are not ignored, including `.claude/workflow/` and `.claude/worktrees/`. The rest of the pipeline deliberately skips those prefixes: `changed_files` drops them (DROPPED_PREFIXES in run-guardrails.py), so preflight calls the tree clean, and `impact` searches tracked files only. Scenario: a repo that does not ignore `.claude/workflow/` (this repo has untracked `.claude/workflow/WF-*-context.json` files right now) builds a spec with `removed `foo``, and a context file mentions `foo`. approve, preflight and every chunk pass. Then, after all LLM cost, `verify` fails with `impact .claude/workflow/X-context.json`, the run ends as `failed` and the review is skipped. The advised remedy, committing a fix and building again, does not fit a machine-local file that is not part of the change. Suggestion: In `mentions` (or `_existing` when `untracked` is set), leave out untracked paths that start with `guardrails.DROPPED_PREFIXES`, as `changed_files` does. Add a test with an untracked `.claude/workflow/x.json` that mentions a removed name.
- **minor** `phiwer/factory/common.py:207` (Spec 'baseline': "Ctrl-C has to stop the running command too"; resource cleanup): The new cleanup in `run_check` only helps where the factory calls it in-process (baseline). In the `guardrails` and `verify` steps the check is a grandchild: `run_process` starts run-guardrails.py in its own session, and that script starts each check in yet another session. On Ctrl-C, `run_process` sends SIGKILL to the script's group. The script cannot catch that, so neither its signal handler nor the `except BaseException` in `run_check` runs, and the check's own group is not hit. The test command keeps running after the factory has reported `interrupted`, for up to its whole timeout, and can write into the tree or collide with the checks of an immediate `--resume`. Suggestion: On an exception in `run_process`, send SIGTERM to the group first, wait a few seconds, and only then SIGKILL. run-guardrails.py already handles SIGTERM by killing the check's group. Add a test that interrupts `run_guardrails` during a long check.
- **minor** `phiwer/factory/contract.py:521` (Spec 'Reading a spec' step 6: a path is relative to the repo root; 'files' comparison): Paths that are not in normal form, such as `./new.py` or `src//new.py`, pass `_invalid_token` and are compared as plain text everywhere. `create `./new.py`` passes `files`, because that exact string is not among the existing paths, so `approve` accepts the spec. In the build the worker creates `new.py`, git reports `new.py`, and the guardrails fail with `scope new.py` plus `missing ./new.py` on every attempt. All attempts are paid for, the chunk parks, and since the spec is immutable the only way out is a new version. An existing file listed as `create `./textkit.py`` is not noticed either. Suggestion: In `_path`, report a problem when a path differs from `posixpath.normpath(path)` (this also catches a trailing slash), and test it in test_contract.py.
- **minor** `phiwer/factory/steps.py:278` (Spec 'Progress': a chunk commit's message lists the worker's deviations and spec gaps): `_commit` takes deviations, spec gaps and the worker's name only from `run.results` of the current run. When a worker answers DONE with deviations, the guardrails park the chunk, and a person fixes it and uses `--resume`, the commit is made in a new run that has no worker result. The commit then has no Deviation, Spec gap or Factory-Worker lines, although most of the work is that worker's. The next chunk's builder and the reviewer read deviations only from the `Progress:` file, so they do not learn of them, and the reviewer reports known deviations as findings. Suggestion: On `--resume`, also read the implement results for this chunk from the earlier run folders of the same spec hash, back to the chunk's last commit. Otherwise record this limit in As-built and the README.
- **minor** `phiwer/factory/against_repo.py:57` (Spec 'Per chunk': a file that matches `locked` is a failure that nothing can allow): A chunk may literally list another approved spec or an approval file, for example `change `docs/specs/demo/demo-1-other.v1.md``. Neither contract.py nor `files` objects, so `approve` and preflight pass. The scope file then locks that same path (`write_scope`), so every attempt that does what the approved spec says fails with `protected`, until the chunk parks. The contradiction is knowable before any LLM call, and after approval it can only be fixed with a new version. Suggestion: In `files`, report a literal path that ends in `.approval.json` under specDir, or that is a spec with an approval file, as a problem: approved specs cannot be changed by a chunk.

## Spec and code differ

- `factory check --json --run-checks` prints the commands and check results on stderr, so that stdout holds only the JSON; the spec describes the two options separately and does not say this.

## LLM calls

| Step | Chunk | Worker | Model | Verdict | Seconds | USD |
|------|-------|--------|-------|---------|---------|-----|
| implement | 1 | opus | claude-opus-5-5 | pass | 287.3 | 1.53 |
| implement | 2 | opus | claude-opus-5-5 | pass | 184.3 | 1.31 |
| implement | 3 | opus | claude-opus-5-5 | pass | 347.1 | 2.00 |
| implement | 4 | opus | claude-opus-5-5 | pass | 200.1 | 1.41 |
| implement | 5 | opus | claude-opus-5-5 | pass | 526.4 | 2.90 |
| implement | 6 | opus | claude-opus-5-5 | pass | 105.3 | 1.21 |
| review |  | opus | claude-opus-5-5 | fail | 122.3 | 1.86 |
