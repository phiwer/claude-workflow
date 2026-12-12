---
name: wf-build
description: Implement an approved /wf-design doc chunk by chunk. Runs in a fresh session, resumes from the doc alone, dispatches one fresh implementer subagent per chunk, reviews and commits each chunk, and ends with a capped rule-compliance review. Use after /wf-design approval, or to resume a build that was interrupted.
argument-hint: [TICKET-ID or doc path]
allowed-tools: Read, Glob, Grep, Bash, Edit, Task, AskUserQuestion, EnterWorktree, ToolSearch
model: sonnet
---

# Build an approved design

This session is an orchestrator, not an author. The **implementer** subagent writes the code,
one chunk per dispatch, from the doc alone; that makes implementation the final goldfish test,
and keeps this context small. Your job: pick the next chunk, dispatch, review, commit, and keep
the doc true.

## Input

$ARGUMENTS

## Step 0: Config and doc

1. Read `.claude/workflow/project-config.json` (default `specDir` = `docs/specs`). `{prefix}` =
   the ticket ID's part before the first `-`, lowercased (`TRA-1544` → `tra`). `{legacyDocDir}` =
   the config's `designDir` if set, else `docs/design` (where versions before 2.5 kept specs).
   `GIT_MAIN_ROOT` = `git worktree list 2>/dev/null | head -1 | awk '{print $1}'`.
2. Find the doc: the argument (a path, or a ticket → the context's `docPath`, else
   `{specDir}/{prefix}/{ticket-lower}-*.md`, else `{legacyDocDir}/{ticket-lower}-*.md`), else glob
   `{GIT_MAIN_ROOT}/.claude/workflow/*-context.json` **and**
   `{GIT_MAIN_ROOT}/.claude/worktrees/*/.claude/workflow/*-context.json`, and ask which ticket
   if more than one. A session that planned from inside a worktree could only write the
   worktree copy, so the second glob is not optional. If both exist for one ticket, prefer the
   worktree copy — it is the one a worktree-isolated session was able to keep current.
3. If the context has `worktreePath` and you are not in it, `EnterWorktree` it before anything
   else.
4. Read the doc. **The doc is the source of truth; the context file is only a cache.** If
   `status` is not `approved`, stop and tell the user to finish `/wf-design` first.
5. Read the Implementation table, the chunk notes, the Chunk progress list and As-built. The
   next chunk is the first unticked one whose dependencies are ticked. Cross-check against
   `git log` for the ticket prefix: if a chunk's commit exists but it isn't ticked, tick it and
   tell the user about the drift. **Guardrails:** when guardrails are active (item 7's test), do
   not tick such a chunk: show the commit to the user instead, since no guardrail run covers it,
   and let them decide.

6. **Jira state.** Read the `jira` block of `project-config.json` and the ticket's context `jira`
   object (check both `{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json` and the worktree
   copy; prefer the worktree copy). Jira is **active** only when `jira.enabled` is true and the
   context `jira` object has neither `noIssue` nor `disabled`. When it is not active, every Jira
   branch below is skipped and this skill behaves exactly as without Jira. When active, read
   `{SKILL_DIR}/../../references/jira.md` once (sections `Tool loading`, `Failure policy`,
   `Comments`, `Milestone keys`, `Ticket state`) and load the tools the phase needs
   (`addComment`) with `ToolSearch`. Only this session calls Jira; the implementer and reviewer
   never do. Writes to the context's `jira` object (`commented`, `skipped`, `disabled`) follow
   `Ticket state`: main-root file first, the worktree copy when inside a worktree.

7. **Guardrails state.** Run `git cat-file -e HEAD:.claude/guardrails.json` from the repo root
   (the worktree's root when you entered one in item 3). If it fails, guardrails are **not
   active**: every **Guardrails:** branch in this skill is skipped and the skill behaves exactly
   as without guardrails. If it succeeds, they are **active**: read
   `{SKILL_DIR}/../../references/guardrails.md` once (whole file) and set
   `{GR}` = `{SKILL_DIR}/../../scripts/run-guardrails.py` (`{SKILL_DIR}` = the "Base directory
   for this skill" shown when this skill loaded). If that script does not exist, tell the
   user and dispatch nothing. Then, before any dispatch:
   1. *Uncommitted design output.* `/wf-design` commits nothing, so the doc, the ticket's token
      ledger file and the doc's assets folder (`{designDir}/{ticket-lower}-assets/`, if any) may
      be uncommitted. If no chunk is ticked and `git status` shows no other changed file, commit
      those together (`{TICKET} Add design doc`). In every other case where the doc differs from
      `HEAD`, commit nothing yourself: show `git diff -- <doc>` to the user, who chooses between
      committing it and `git checkout HEAD -- <doc>`.
   2. *Drift* is handled in item 5: shown, never ticked.
   3. *Preflight.* Always in the foreground, from the repo (or worktree) root:
      ```bash
      python3 "{GR}" --preflight --doc "{doc path}" --report ".claude/workflow/{TICKET}-guardrails-preflight.json"
      ```
      Exit 2 (or no report written) goes to the user with the summary; nothing is dispatched
      until it is fixed. Show `authorizedProtected` entries as a notice (the user approved the
      doc; this makes the consequence visible) and continue. With `warnings`, show them and ask
      whether to fix the doc first or go on.
   4. *Clean tree.* If the report's `dirtyFiles` is not empty, show the list and ask the user
      before any dispatch: either the files are left from an interrupted attempt of the next
      unticked chunk (then **Resume** in Step 1 applies), or they are unrelated and the user
      commits, stashes or removes them first. Never decide this yourself and never delete them.

**How to run the script** (guardrails active). Always from the repo (or worktree) root. Let `T`
be the sum of all checks' `timeoutSec` (default 600 each) plus 60 seconds, from the config in
`HEAD` (`git show HEAD:.claude/guardrails.json`). If `T` ≤ 540, run chunk and `--all` mode in
the foreground with the Bash `timeout` parameter set to `T` seconds (`T × 1000` ms); otherwise
use `run_in_background` and wait for the completion notice, without polling. Preflight is always
foreground. A run that ends with no report file at its report path (killed, crashed), or with
`error: "interrupted"`, is handled like exit 2; before running again, check that no check
command from the config is still running.

Tell the user in two lines: which chunks are done, which one is next.

## Step 1: The chunk loop

**Guardrails: who edits the doc.** When guardrails are active (Step 0.7), only you edit the
design doc, and every edit you make is committed at once: as a doc-only commit
(`git add -- <doc> && git commit -m "{TICKET} Update design doc" -- <doc>`) or as part of a
chunk commit. Before any edit of your own, run `git checkout HEAD -- <doc>` (when the doc exists
in `HEAD`); that discards anything an implementer wrote there against its instructions. The
implementer does not touch the doc; it reports deviations and doc gaps and you write them into
As-built. The script reads the doc only from a commit, so the doc in `HEAD` must always be the
one the user and you agreed on.

**Guardrails: resume.** After Step 0 the tree is either clean or the user said its changed files
belong to an interrupted attempt of the next unticked chunk `n`. The chunk's report path is
`.claude/workflow/{TICKET}-guardrails-chunk-{n}.json` (the worktree's when there is one).
- Clean tree: delete any stale report file at that path; the chunk starts at attempt 1.
- Interrupted attempt, no report: a dispatch was interrupted before its guardrail run. Record
  `HEAD` as the base and go straight to item 2 (guardrail run) on the tree as it is, as attempt 1.
- Interrupted attempt and a report: compare `HEAD` with the report's `base`. If they differ and
  `git diff --name-only <report base> HEAD` lists anything but the doc, something was committed
  that should not have been: the chunk is **parked** as for an unexpected commit (item 4).
  Otherwise the base is the current `HEAD`, and the report's `result` decides: `fail` → dispatch
  a retry with the next attempt number (parked if that exceeds `maxAttempts`); `pass` or
  `error` → run the script again with the same attempt number, since the tree may have changed,
  and continue from its result.

Per chunk:

1. **Dispatch** a fresh `phiwer:implementer` subagent with exactly:
   ```
   Doc: {doc path}
   Chunk: {n}
   ```
   Pass nothing else. If it needs context the doc lacks, that is a doc gap to fix, not
   something to smuggle in through the brief.
   Set the dispatch's `model` and `effort` parameters from the doc's frontmatter on every
   implementer dispatch: `model` = `implementer` (`opus` if the key is absent), `effort` =
   `implementer_effort` (`medium` if absent). These are parameters of the Agent call, not
   part of the brief. Use the same model and effort for every implementer dispatch on this
   ticket, including redispatches and review fixes, so the ledger rows stay comparable.
   **Guardrails:** immediately before every implementer dispatch (first, retry, or redispatch
   after STOPPED or BLOCKED), record `git rev-parse HEAD` as the **base** for the guardrail run
   that follows; your own doc edits are already committed, and between recording a base and the
   run you commit nothing. Whenever the chunk's latest report is a `fail`, the brief gains
   exactly one third line, `Guardrails: {report path}`, and nothing else (in particular not the
   previous implementer's report).
2. **Guardrail run** (guardrails active, and the implementer reported DONE; STOPPED and BLOCKED
   go straight to item 4). Run `run-guardrails.py`, as in "How to run the script":
   ```bash
   python3 "{GR}" --doc "{doc path}" --chunk {n} --base {base} --attempt {k} --report ".claude/workflow/{TICKET}-guardrails-chunk-{n}.json"
   ```
   Attempt `k` is 1 plus the number of runs for this chunk that ended in exit 1 (a run repeated
   after a `doc-edited`-only failure not counted). STOPPED, BLOCKED, exit 2 and a redispatch
   do not change it. Each attempt overwrites the report. Read the stdout summary; open the
   report only for what it does not show.
   - **`doc-edited`** among the failures: run `git checkout HEAD -- <doc>` yourself. If it was
     the only failure, run the script again with the same base and attempt number and no new
     dispatch; otherwise handle the remaining failures as below.
   - **Exit 0**: go on to item 3.
   - **Exit 1, `k` < `maxAttempts`** (default 3): dispatch a new implementer (item 1) with the
     `Guardrails:` line; it keeps the working tree and fixes forward. Attempt `k+1`.
   - **Exit 1, `k` = `maxAttempts`**, or **exit 1 with `unexpected-commit`** at any attempt: the
     chunk is **parked** (item 4). An unexpected commit is never retried: no implementer can
     repair it, and one told to fix it might rewrite history.
   - **Exit 2** (or no report, or `error: "interrupted"`): the script could not judge. Handled
     like BLOCKED (item 4): no retry, no commit. Resolve the cause with the user, then run the
     script again with the same base and attempt number. It does not count against
     `maxAttempts`.
3. **Review** its report, then read `git diff` against the chunk's rows. Check that only the
   chunk's files changed, and that small deviations were logged in As-built (with guardrails
   active: listed in the report, for you to log). **Guardrails:** a pass is valid only for the
   tree it ran on. If you change any file after it (a small fix after your review), run the
   script again with the same base and attempt number before committing; a failing re-run is a
   failed run like any other (item 2): the attempt number rises, and you either fix again
   yourself when the fix is small or dispatch a retry, up to `maxAttempts`.
4. **Handle the outcome:**
   - **DONE**: fold any reported doc gaps into the doc. Commit the chunk as one commit,
     following the project's commit rules in CLAUDE.md (ticket prefix, subject/body style).
     Tick the chunk in Chunk progress (same commit). Summarize for the user in a line or two.
     **Guardrails:** only after the last guardrail run passed: `git checkout HEAD -- <doc>`,
     then your doc edits (As-built from the implementer's report, doc gaps, the tick), then the
     chunk commit including the doc. The tick carries the attempt number of the passing run,
     for example `- [x] Chunk 2: … (attempts: 3)`. Editing the doc before the last run would
     fail it with `doc-edited`.
     **Jira:** if Jira is active (Step 0.6) and `chunk-{n}` is not in `jira.commented`, post a
     concise `Build:` comment with that key (one line on what the chunk delivered; no files, shas or
     counts; see `Comments`), then record the key in `jira.commented`.
   - **STOPPED**: **Jira:** if Jira is active, first post a `Build:` comment with key
     `escalation-{n}-{k}` (`k` = how many escalations this chunk has had, counting this one:
     STOPPED and BLOCKED outcomes, and with guardrails also parked and exit-2 runs; derive it as
     the number of `escalation-{n}-*` keys in `jira.commented` plus one; skip if already in
     `jira.commented`) saying what stopped and what is being decided. Then bring the escalation
     to the user with your recommendation. Once decided,
     update the doc (Implementation, Alternatives or As-built), then dispatch a *new*
     implementer for the same chunk. A decision that changes the design materially (a new
     public interface, a different aggregate or transaction boundary) means the doc should go
     back through `/wf-design`; say so and let the user choose. **Guardrails:** the doc update
     follows "who edits the doc" (a doc-only commit) before the base for the redispatch is
     recorded; the chunk's uncommitted files stay in the tree.
   - **BLOCKED**: **Jira:** if Jira is active, post an `escalation-{n}-{k}` comment as for
     STOPPED. Resolve the environment problem with the user, then redispatch. A guardrail
     exit 2 is handled here: once resolved, re-run the script (item 2) instead of redispatching.
   - **PARKED** (guardrails only; last allowed attempt failed, or `unexpected-commit`): no
     commit. **Jira:** if Jira is active, post an `escalation-{n}-{k}` comment as for STOPPED.
     Show the user the summary and stop work on this chunk and all later ones. The user
     decides: fix by hand, change the doc, or change the guardrail (a protected path, so a human
     edit). When the user says the chunk is resolved, delete the report file, record a new base
     and run the script once more as attempt 1; commit only on a pass, and tick the chunk with
     `(attempts: parked)`.
5. Continue with the next chunk.

Dispatch chunks in parallel only when the doc's chunk notes say they are independent and their
files don't overlap; otherwise run them in order. When in doubt, sequential is cheaper than
untangling a conflict. **Guardrails:** when guardrails are active, dispatch chunks one at a time,
whatever the chunk notes say, so the working tree holds exactly one chunk's change and a failure
always belongs to one chunk.

**Checkpoint long builds.** Every 3-4 chunks, record token usage (Step 3) and suggest the user
continue in a fresh session with `/wf-build {TICKET}`: it resumes from the doc and git history,
and a fresh context is cheaper than a long one. Guidance, not a hard stop. **Guardrails:** when
guardrails are active, every ledger write after Step 0 (these checkpoints and Step 3) is
committed at once as its own commit, `{TICKET} Record token usage`. Checkpoints happen between
chunks, when the tree is otherwise clean.

## Step 2: Rule-compliance review (capped)

When all chunks are ticked:

1. Determine the base: `git symbolic-ref --quiet refs/remotes/origin/HEAD | sed 's@^refs/remotes/@@'`,
   falling back to `origin/main` → `main` → `master`. Range = `$(git merge-base HEAD "$BASE")..HEAD`.
2. Dispatch a fresh `phiwer:code-reviewer` (or the project's `.claude/agents/compliance-reviewer.md`
   if it exists) with the doc path and that range.
3. Fix every Blocker/Major. Small fixes you may make yourself; anything bigger, dispatch an
   implementer with the doc path, the chunk it belongs to, and nothing else, after first adding
   the finding to As-built so the doc carries it. Fold each fix into the commit of the chunk it
   corrects where practical (fixup + autosquash), otherwise a follow-up commit. Note
   `git rev-parse HEAD` before fixing.
   **Guardrails:** number the fixes `m` = 1, 2, … in the order you make them. The As-built
   entry for a dispatched fix is a doc-only commit made first ("who edits the doc", Step 1).
   Then record `HEAD` as the fix's base. With the fix in the working tree and before it is
   committed (as a fixup or a follow-up commit), run `run-guardrails.py` in chunk mode with
   every chunk's rows as scope, since a fix may touch any file of the ticket:
   ```bash
   python3 "{GR}" --doc "{doc path}" --chunk all --base {base} --attempt {k} --report ".claude/workflow/{TICKET}-guardrails-fix-{m}.json"
   ```
   Attempts start at 1 for each fix and follow Step 1's retry, park and exit-2 rules: after a
   failed run, fix again yourself when that is small, or dispatch an implementer with the doc
   path, the chunk the fix belongs to and the `Guardrails:` line. Neither commit nor autosquash
   between recording a fix's base and its run. A parked fix stays uncommitted: make no further
   fixes, skip the second pass (item 4), go on to items 6 and 7, and list the parked fix among
   the residual items. Review fixes post no escalation comment; their outcome goes into the
   item 7 line and the `build-done` comment.
4. **Second pass, scoped:** only the fix commits (`{sha-before-fixes}..HEAD`), with a new
   reviewer. Never re-review the whole range.
5. **Cap at 2 passes.** If pass 2 isn't CLEAN, stop and report the residual items to the user
   plainly; a human decides.
6. Run the project's full test and static-analysis commands (see CLAUDE.md). Delegate the run
   to a subagent that reports counts and failures only, not full logs. **Guardrails:** when
   guardrails are active, first run `run-guardrails.py --all` yourself, directly (the stdout
   summary is already short), as in "How to run the script":
   ```bash
   python3 "{GR}" --all --report ".claude/workflow/{TICKET}-guardrails-all.json"
   ```
   Then run the CLAUDE.md commands as above, leaving out only a command whose text equals a
   check's `run` string. The checks may be a subset of what the project runs, so `--all` adds
   to this step and does not replace it.
7. **Record the result in the doc.** `/wf-close` runs in a fresh session and can't see this
   conversation, so the doc must carry the evidence. Append one line under `### Chunk progress`
   and commit it alone (ticket prefix, e.g. `{TICKET} Record build review result`):
   ```
   - Build review: {CLEAN | VIOLATIONS: <residual items>} after {n} pass(es) on {base-sha}..{head-sha}; {test/static-analysis commands} {green | <failures>}
   ```
   `{head-sha}` is HEAD at the time of the last review and test run, before this commit. Run
   this step whatever the outcome, including after stopping at the pass cap.
   **Guardrails:** when guardrails are active, the line ends with the `--all` result and the
   attempts per chunk, read from the Chunk progress ticks:
   `…; guardrails: PASS; attempts: 1=1, 2=3, 3=1` or `…; guardrails: FAIL <check id>; attempts: …`
   (`n=parked` for a chunk that was parked and resolved by the user).
8. **Jira: `build-done`.** If Jira is active and `build-done` is not in `jira.commented`, post a
   `Build:` comment with that key: the review verdict (CLEAN or the residual items) and the test
   result, matching the line recorded in step 7. Then record the key in `jira.commented`. Do not
   transition the ticket; `/wf-close` moves it to In Review.

## Step 3: Record and hand off

1. Record token usage with phase key `wf-build`, or `wf-build-s2`, `-s3`… if the context
   already has a `wf-build*` entry (each session records its own row):
   ```bash
   TU="{SKILL_DIR}/../../scripts/record-token-usage.py"  # {SKILL_DIR} = the "Base directory for this skill" shown when this skill loaded
   if [ -f "$TU" ]; then
     python3 "$TU" --phase {phase-key} --context "{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json" --ledger-dir "{specDir}/token-ledger" --ticket "{TICKET}"
   else
     echo "token-usage: script not found, skipping (best-effort)"
   fi
   ```
   The ledger's `subagent_total` column is the implementers' and reviewers' share; the
   `scope=subagent` rows split it per agent type, model and effort, with dispatch counts and
   outcomes (implementer DONE/STOPPED/BLOCKED, reviewer CLEAN/VIOLATIONS).
   **Guardrails:** when guardrails are active, commit the ledger write at once as its own
   commit, `{TICKET} Record token usage`.
2. Set `lastPhase: "wf-build"` in `{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json`
   (absolute path; a relative one resolves inside the worktree). If you entered a worktree in
   Step 0, this write is refused by worktree isolation — write the worktree's own
   `.claude/workflow/{TICKET}-context.json` instead and say so in the Step 3 summary, so the
   user knows the main-root copy is stale.
3. Display: chunks built, commits, review verdict and passes, test result, anything handed to
   the user. Then:
   > **Next**: start a new session and run `/wf-close {TICKET}`.
