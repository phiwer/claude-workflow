---
name: wf-build
description: Implement an approved /wf-design doc chunk by chunk. Runs in a fresh session, resumes from the doc and the commits, dispatches one fresh implementer per chunk, which checks and commits it, ends with a capped rule review, and closes the ticket after a short clean build, else names the command for that. Use after /wf-design approval, or to resume a build.
argument-hint: [TICKET-ID]
allowed-tools: Read, Glob, Grep, Bash, Write, Edit, Agent, AskUserQuestion, EnterWorktree, ToolSearch
---

# Build an approved design

This session writes no code. A fresh **implementer** builds, checks and commits each chunk
from the doc alone. You decide what is built next, ask the user, and keep the doc true. Keep this
context small: read no chunk diffs or check output.

## Input

$ARGUMENTS

Where the ticket stands:

!`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/ticket.py" "$0"`

## Step 0: Start from the state

1. **Worktree.** If `worktree:` is not the current one, enter it (`EnterWorktree` with its path). If that is
   refused, ask the user to start a session there, and stop.
2. `GIT_MAIN_ROOT` = `git worktree list | head -1 | awk '{print $1}'`. Read `specDir` (default `docs/specs`) in
   `.claude/workflow/project-config.json`, or in `{GIT_MAIN_ROOT}`'s when the worktree has none, and the doc.
3. **A chunk `done` with a commit but not ticked in the doc:** an interruption. Do "Into the doc" (Step 1) for it.
4. **Act on `state`:**

   | State | Action |
   |---|---|
   | `approved`, `building` | build the next open chunk (Step 1) |
   | `built`, `review: none` | review (Step 2) |
   | `built`, `review: clean` | close (Step 3) |
   | `built`, `review: violations` | show what is open and ask the user: fix it ("Fixes" in Step 2), with one more review pass over them and a new review line, or stop |
   | `none`, `draft`, `closed`, `unclear` | build nothing; show the lines and `next` |
5. **Guardrails.** In the other files that you read here, `{PLUGIN_ROOT}` is
   `${CLAUDE_PLUGIN_ROOT}`. If `guardrails: active`, read
   `${CLAUDE_PLUGIN_ROOT}/references/guardrails-build.md` and do its "Before the first chunk". Else skip all about guardrails.
6. **Clean tree.** Before the first dispatch, show the user what `uncommitted` lists. Unfinished work of the
   next chunk can stay for its implementer. Anything else is first committed, stashed or removed, as
   they choose. Never delete files yourself.
7. **The design's pull request.** In `approved` or `building`, if the branch has no open pull request
   (`gh pr view --json url,state`; without `gh`, a pushed branch counts as having one), ask whether to push and open
   a draft by "For a design" in `${CLAUDE_PLUGIN_ROOT}/references/pull-request.md`. After "Not now",
   or with nothing to open, the build goes on.

Say in two lines which chunks are done and which is next.

## Step 1: The chunk loop

One chunk at a time: the first open one whose dependencies (chunk notes) are done.

1. **Dispatch.** In `dispatch-implementer.md`, `{PLUGIN_ROOT}` is `${CLAUDE_PLUGIN_ROOT}`. Before the first dispatch, and
   again when it is no longer in context, read `${CLAUDE_PLUGIN_ROOT}/references/dispatch-implementer.md`. Note
   `git rev-parse HEAD` as `{base}`, and start a fresh `phiwer:implementer` as it says. If it needs more than that brief,
   fix the gap in the doc.
2. **Verify,** whatever the answer:
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/ticket.py" {TICKET}; git log -1 --format='%H, parent %P%n%B'
   ```
   Go on only when three things hold: the chunk is `done`, `uncommitted` is `none`, and exactly one commit was added since
   the dispatch, the one that `ticket.py` names (`HEAD`, whose only parent is `{base}`). Otherwise show the user what differs and ask;
   do not commit in the implementer's place, and never reset.
3. **Into the doc,** from the chunk's commit message, not the diff: each `Deviation:` and `Not seen failing:` goes into
   As-built, above its first `###` heading if it has one; each `Gap:` where it belongs in the doc. Tick the chunk, with its `Attempts:` if any
   (`- [x] Chunk 2: … (attempts: 2)`). Commit the doc alone:
   `git add -- {doc path} && git commit -m "{TICKET} Record chunk {n}" -- {doc path}`.
   Say so in a line, and go on.

**STOPPED or BLOCKED:** ask the user, with your recommendation. Write the decision into the doc
(Chunks, Alternatives or As-built), commit the doc alone, and dispatch a *new* implementer for that
chunk; it continues the uncommitted work. A decision that changes the design materially (a new public
interface, another aggregate or transaction boundary) goes back through `/wf-design`: the user chooses.

**Many chunks.** Every 3-4 chunks, record token usage (Step 3) and suggest a fresh session with
`/wf-build {TICKET}`: it is cheaper.

## Step 2: Review (at most 2 passes)

1. **Bring in `main` first,** so the review judges what will be merged; not on the default branch or without a remote.
   `{BASE}` = `git symbolic-ref --quiet refs/remotes/origin/HEAD | sed 's@^refs/remotes/@@'`, else `origin/main`, `main` or `master`. `git fetch origin`, and if
   `git rev-list --count HEAD..{BASE}` is not 0: `git merge --no-edit {BASE}`, or a rebase if the project's rules ask
   for one. On a conflict, abort it, show the files and both sides' changes, and ask the user who
   solves it. If the fetch fails, show the error and ask: it can need a touch of the user's security key. "Try again", as often
   as it takes, or "Go on without it": the same with local `{BASE}`, and `main: not checked: fetch failed` in item 6.
2. **Pass 1:** a fresh `phiwer:code-reviewer` (or the project's `.claude/agents/compliance-reviewer.md`) with the doc
   path and the range `$(git merge-base HEAD {BASE})..HEAD`. If `agy.roles` in `project-config.json` lists `code-reviewer`,
   follow `${CLAUDE_PLUGIN_ROOT}/references/agy.md`, in both passes.
3. **Fixes.** If pass 1 has Minors, also next to a Blocker or Major, show them and ask once: "Accept as-is"
   (recommended) or "Fix selected now". Write each Blocker, Major and selected Minor into
   `.claude/workflow/{TICKET}-findings.md`. If there are any, one fresh implementer fixes them, as in Step 1. A fix is a
   follow-up commit, never part of a chunk's. Go on only when `uncommitted` is `none` and exactly one commit was added,
   with the line `Workflow: {TICKET} fix`. Its lines go into the doc like a chunk's.
4. **Pass 2,** only over the fixes (`{base}..HEAD`), by a new reviewer. If not CLEAN, stop fixing: a human decides.
   Its Minors are accepted: no question, no fix.
5. **Tests.** A subagent with `model: haiku` runs the project's full test and static-analysis commands (CLAUDE.md) and, with guardrails, first
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/run-guardrails.py" --all --report .claude/workflow/{TICKET}-guardrails.json`.
   It reports only counts and failures. A failure is a finding too: its fix goes through 3 and 4 and counts as a review
   pass, so after pass 2 it stays open. Rerun the tests after a fix.
6. **Always record the result** under `### Chunk progress`, and each accepted Minor under `### Accepted gaps`
   in As-built. Commit the doc alone. CLEAN only when no Blocker or Major is open and all passed, since `ticket.py` reads
   only that word:
   ```
   - Build review: {CLEAN | VIOLATIONS: <what is open>} after {n} pass(es) on {base-sha}..{head-sha}; {commands} {green | <failures>}; main: {up to date | merged <sha> | not checked: <reason>}
   ```
   `{head-sha}` is `HEAD` before this commit. With guardrails, end with `; guardrails: PASS` or `; guardrails: FAIL <check id>`.

## Step 3: Record and close

1. **Token usage.** `{phase-key}` is `wf-build` if the `phase` column of this worktree's `{specDir}/token-ledger/{TICKET}.csv`
   lacks it, else the next number (`wf-build-s2`, `-s3`), also for a second recording:
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/record-token-usage.py" --phase {phase-key} --ledger-dir "{specDir}/token-ledger" --ticket "{TICKET}"
   ```
   If it fails, say so, go on. Commit only the ledger and every other it printed, by name (`{TICKET} Record token usage`).
2. Show: chunks built, commits, verdict, passes, accepted Minors, test result, what is left to the user.
3. **Close** when the review is CLEAN and nothing is left for the user. After a short build, close at once: read
   `${CLAUDE_PLUGIN_ROOT}/skills/wf-close/SKILL.md` and follow it from its Step 0. In that file
   `CLAUDE_PLUGIN_ROOT` is not expanded: in every path there, put `${CLAUDE_PLUGIN_ROOT}` for it. It still asks
   about manual criteria, rule changes and the pull request. A build is long when this session built more than two
   chunks or a review fix: then don't close, unless the user says to; end with:
   > **Next**: run `/wf-close {TICKET}` in a new session: it is cheaper.

   If the review is not CLEAN or something is left, say what is open, and:
   > **Next**: when that is settled, run `/wf-build {TICKET}`.
