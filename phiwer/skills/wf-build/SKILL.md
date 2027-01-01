---
name: wf-build
description: Implement an approved /wf-design doc chunk by chunk. Runs in a fresh session, resumes from the doc and the commits, dispatches one fresh implementer subagent per chunk, which checks and commits it, ends with a capped rule-compliance review, and closes the ticket when the result is clean. Use after /wf-design approval, or to resume a build that was interrupted.
argument-hint: [TICKET-ID]
allowed-tools: Read, Glob, Grep, Bash, Write, Edit, Agent, AskUserQuestion, EnterWorktree, ToolSearch
---

# Build an approved design

This session writes no code. A fresh **implementer** builds, checks and commits each chunk
from the doc alone. Your job: decide what is built next, ask the user, and keep the doc true. Keep this
context small: don't read the diffs of chunks or the output of their checks.

## Input

$ARGUMENTS

Where the ticket stands:

!`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/ticket.py" "$0"`

## Step 0: Start from the state

1. **Worktree.** If `worktree:` is not the current one, enter it (`EnterWorktree` with its path). If that is
   refused, ask the user to start the session there, and stop.
2. `GIT_MAIN_ROOT` = `git worktree list | head -1 | awk '{print $1}'`. Read `specDir` (default `docs/specs`) in
   `.claude/workflow/project-config.json`, or in that of `{GIT_MAIN_ROOT}` when the worktree has none, and the doc.
3. **A chunk that is `done` with a commit but not ticked in the doc:** an interruption. Do "Into the doc" (Step 1) for it.
4. **Act on `state`:**

   | State | Action |
   |---|---|
   | `approved`, `building` | build the next open chunk (Step 1) |
   | `built`, `review: none` | review (Step 2) |
   | `built`, `review: clean` | close (Step 3) |
   | `built`, `review: violations` | show what is open and ask the user: fix it ("Fixes" in Step 2), with one more review pass over the fixes and a new review line, or stop |
   | `none`, `draft`, `closed`, `unclear` | build nothing; show the lines and `next` |
5. **Guardrails.** If `guardrails: active`, read `${CLAUDE_PLUGIN_ROOT}/references/guardrails-build.md` and do its
   "Before the first chunk". Otherwise skip everything about guardrails.
6. **Clean tree.** Before the first dispatch, show the user what `uncommitted` lists. Unfinished work of the
   next chunk can stay: its implementer goes on from it. Anything else is committed, stashed or removed first, as
   they choose. Never delete files yourself.
7. **The design's pull request.** In state `approved` or `building`, when the branch has no open pull request
   (`gh pr view --json url,state`; without `gh`, a branch that was pushed counts as having one), ask whether to push and open
   the draft: follow "For a design" in `${CLAUDE_PLUGIN_ROOT}/references/pull-request.md`, where `{SKILL_DIR}/../..` is
   `${CLAUDE_PLUGIN_ROOT}`. After "Not now", or with nothing to open, the build goes on.

Tell the user in two lines which chunks are done and which one is next.

## Step 1: The chunk loop

One chunk at a time: the first open one whose dependencies in the chunk notes are done.

1. **Dispatch.** Note `git rev-parse HEAD` as `{base}`. Start a fresh `phiwer:implementer` with exactly this brief,
   without the `Guardrails` line when they are not active:
   ```
   Doc: {doc path}
   Chunk: {n}
   Guardrails: python3 "${CLAUDE_PLUGIN_ROOT}/scripts/run-guardrails.py" --doc {doc path} --chunk {n} --report .claude/workflow/{TICKET}-guardrails.json
   Attempts: {maxAttempts, else 3}
   ```
   If it needs more than that, fix the gap in the doc. Set the Agent call's `model` and `effort` from the doc's
   `implementer` (default `sonnet`, for a large tier `opus`) and `implementer_effort` (default `medium`), the same for every dispatch.
2. **Verify,** whatever the answer says:
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/ticket.py" {TICKET}; git log -1 --format='%H, parent %P%n%B'
   ```
   Go on only when three things hold: the chunk is `done`, `uncommitted` is `none`, and exactly one commit was added since
   the dispatch, the one that `ticket.py` names (it is `HEAD`, and its only parent is `{base}`). Otherwise show the user what differs and ask;
   do not commit in the implementer's place, and never reset.
3. **Into the doc,** from the message of the chunk's commit, not the diff: each `Deviation:` and `Not seen failing:` goes into
   As-built, above its first `###` heading if it has one; each `Gap:` where it belongs in the doc. Tick the chunk, with its `Attempts:` if there are any
   (`- [x] Chunk 2: … (attempts: 2)`). Commit the doc alone:
   `git add -- {doc path} && git commit -m "{TICKET} Record chunk {n}" -- {doc path}`.
   Tell the user in a line, and go on with the next chunk.

**STOPPED or BLOCKED:** bring the question to the user with your recommendation. Write the decision into the doc
(Chunks, Alternatives or As-built), commit the doc alone, and dispatch a *new* implementer for the same
chunk; it goes on from the uncommitted files. A decision that changes the design materially (a new public
interface, another aggregate or transaction boundary) goes back through `/wf-design`: say so and let the user choose.

**Long builds.** Every 3-4 chunks, record token usage (Step 3) and suggest a fresh session with
`/wf-build {TICKET}`: it is cheaper.

## Step 2: Review (at most 2 passes)

1. **Bring in `main` first,** so that the review judges what will be merged; not on the default branch or without a remote.
   `{BASE}` = `git symbolic-ref --quiet refs/remotes/origin/HEAD | sed 's@^refs/remotes/@@'`, else `origin/main`, `main` or `master`. `git fetch origin`, and if
   `git rev-list --count HEAD..{BASE}` is not 0: `git merge --no-edit {BASE}`, or a rebase if the project's rules ask
   for one. On a conflict, abort it, show the files and what both sides changed, and ask the user who
   solves it. If the fetch fails, show the error and ask: it can need a touch of the user's security key. "Try again", as often
   as it takes, or "Go on without it": the same with the local `{BASE}`, and `main: not checked: fetch failed` in item 6.
2. **Pass 1:** a fresh `phiwer:code-reviewer` (or the project's `.claude/agents/compliance-reviewer.md`) with the doc
   path and the range `$(git merge-base HEAD {BASE})..HEAD`. If `agy.roles` in `project-config.json` lists `code-reviewer`,
   follow `${CLAUDE_PLUGIN_ROOT}/references/agy.md`, in both passes.
3. **Fixes.** Write all Blocker and Major findings to `.claude/workflow/{TICKET}-findings.md`. Dispatch one fresh implementer as in Step 1,
   with `Chunk: all`, `--chunk all`, and a last line `Findings: .claude/workflow/{TICKET}-findings.md`. A fix is a
   follow-up commit, never folded into a chunk's. Go on only when `uncommitted` is `none` and exactly one commit was added, with
   the line `Workflow: {TICKET} fix`. Its lines go into the doc like those of a chunk.
4. **Pass 2,** only over the fixes (`{base}..HEAD`), with a new reviewer. If it isn't CLEAN, stop fixing: a human decides.
5. **Tests.** A subagent with `model: haiku` runs the project's full test and static-analysis commands (CLAUDE.md) and, with guardrails, first
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/run-guardrails.py" --all --report .claude/workflow/{TICKET}-guardrails.json`.
   It reports counts and failures only. A failure is a finding too: its fix goes through 3 and 4 and counts as a review
   pass, so after pass 2 it stays open. Run the tests again after a fix.
6. **Record the result,** whatever it is, under `### Chunk progress`, and commit the doc alone. CLEAN only when no Blocker or
   Major is open and everything passed, since `ticket.py` reads only that word:
   ```
   - Build review: {CLEAN | VIOLATIONS: <what is open>} after {n} pass(es) on {base-sha}..{head-sha}; {commands} {green | <failures>}; main: {up to date | merged <sha> | not checked: <reason>}
   ```
   `{head-sha}` is `HEAD` before this commit. With guardrails, end with `; guardrails: PASS` or `; guardrails: FAIL <check id>`.

## Step 3: Record and close

1. **Token usage.** `{phase-key}` is `wf-build` when no row of `{specDir}/token-ledger/{TICKET}.csv` in this worktree has it in the `phase`
   column, else the next number (`wf-build-s2`, `-s3`), also for a second recording in one session:
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/record-token-usage.py" --phase {phase-key} --context "{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json" --ledger-dir "{specDir}/token-ledger" --ticket "{TICKET}"
   ```
   If it fails, say so and go on. Commit the ledger alone, by name (`{TICKET} Record token usage`).
2. Show: chunks built, commits, verdict and passes, test result, what is left to the user.
3. **Close** when the review is CLEAN and nothing is left for the user: read
   `${CLAUDE_PLUGIN_ROOT}/skills/wf-close/SKILL.md` and follow it from its Step 0. It still asks about manual criteria, rule changes
   and the pull request. Otherwise say what is open, and:
   > **Next**: when that is settled, run `/wf-build {TICKET}`.
