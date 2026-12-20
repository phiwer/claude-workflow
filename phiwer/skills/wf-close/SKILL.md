---
name: wf-close
description: Close a ticket built with /wf-build - verify it against the design doc's Verification section, make the doc match what was actually built (As-built, status built), write a short retrospective into the doc, feed project-general lessons into CLAUDE.md / .claude/rules, and record the token totals. Use after /wf-build finishes.
argument-hint: [TICKET-ID or doc path]
allowed-tools: Read, Glob, Grep, Bash, Write, Edit, Task, AskUserQuestion, EnterWorktree, ToolSearch
model: sonnet
---

# Close a design-first ticket

A doc that describes a system that doesn't exist is worse than no doc, because future sessions
will trust it. This session makes the doc true, then harvests what the ticket taught.

## Input

$ARGUMENTS

## Step 0: Config and doc

Same as `/wf-build` Step 0: read config (`specDir`, `deleteSpecOnClose`, and `roadmapFile` only if set) and set
`{prefix}` and `{legacyDocDir}` the same way, find the doc
and context file — globbing both `{GIT_MAIN_ROOT}/.claude/workflow/` and
`{GIT_MAIN_ROOT}/.claude/worktrees/*/.claude/workflow/` — and enter the worktree if one is
recorded. The doc must be `approved` with every
chunk ticked; if not, point the user at `/wf-build` and stop.

**Jira state.** Read the `jira` block of `project-config.json` and the ticket's context `jira`
object (check both `{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json` and the worktree
copy; prefer the worktree copy). Jira is **active** only when `jira.enabled` is true and the
context `jira` object has neither `noIssue` nor `disabled`. When it is not active, every Jira
branch below is skipped and this skill behaves exactly as without Jira. When active, read
`{SKILL_DIR}/../../references/jira.md` once (sections `Tool loading`, `Failure policy`,
`Transition by name`, `Comments`, `Milestone keys`, `Ticket state`) and load the tools the phase
needs (`addComment`, `listTransitions`, `transition`) with `ToolSearch`. Only this session calls
Jira; subagents never do. Writes to the context's `jira` object follow `Ticket state`.

## Step 1: Verify against the doc

1. Read the doc's Verification section and the `- Build review:` line under Chunk progress,
   which `/wf-build` writes. If it says CLEAN and green, check that nothing but the doc changed
   after the recorded range: `git diff --stat {head-sha}..HEAD -- . ':!{doc path}'` must be
   empty, apart from the token ledger and, for a factory build, the build report the line names
   (read it: it holds the review's findings). If it is, don't re-run the review or the tests. If code changed after `{head-sha}`,
   review only `{head-sha}..HEAD` (as in item 4) and re-run the tests. Ask the user only if
   the line is missing (a doc built before this line existed).
2. For each Verification item, confirm it is covered: the test exists and asserts the stated
   behaviour, or the behaviour was observed. List any gap.
3. Compare the changed files (`git diff --stat $(git merge-base HEAD {base})..HEAD`) against the
   Implementation table. Every difference must be explained in As-built.
4. If `/wf-build`'s review was never run or never came back CLEAN, dispatch a fresh
   `phiwer:code-reviewer` with the doc path and the range now, and triage with the user.

Gaps are the user's call: fix now (small: here; larger: `/wf-build` for a new chunk added to the
doc), or accept and record under Open questions.

## Step 2: Make the doc true

- Fill in As-built: deviations from the plan and why, anything a future reader would otherwise
  be misled by. Remove nothing from Alternatives.
- Set `status: built`, bump `updated:`. (With `deleteSpecOnClose` the doc is deleted in Step 7,
  but still make it true: the retrospective and rule candidates are drawn from it.)
- **Earlier specs.** For each spec the doc's Context lists under Earlier specs as superseded by
  this ticket, set its `status: superseded` and add `superseded-by: {TICKET}` to its
  frontmatter. For each one this ticket changes in part, add a line to its As-built:
  `Changed by {TICKET} ({doc path}): <what changed>`. Edit nothing else in them: they are
  history. Specs are never moved to an archive; their status says whether they still hold.
- **Legacy location.** If the doc is still under `{legacyDocDir}` (planned before 2.5), move
  it, and its `{ticket-lower}-assets/` folder if any, to `{specDir}/{prefix}/` (`git mv` if
  tracked, else `mv`), and update links to its old path in Markdown files and in the context
  file's `docPath`. Use the new path as `{doc path}` from here on.

## Step 3: Retrospective (short, in the doc)

Append a `## Retrospective` section to the doc, at most ~15 lines:
- **Goldfish/implementer gaps:** what the doc missed that a STOPPED, a doc gap or a review
  finding exposed, and at which stage it was caught.
- **What went well / what to change** in the process, each traced to a cause.
- **CLAUDE.md candidates:** only project-general lessons a future, unrelated ticket would
  benefit from, each drafted as the exact text and target file. Tag each with the ticket, e.g.
  `(TRA-1234)`, so the citation check can track it.

## Step 4: Update project rules

Show the candidates to the user and apply the approved ones. A test rule goes in
`.claude/rules/test-rules.md`, a production-code rule in `.claude/rules/architecture-rules.md`
(if those files exist); root CLAUDE.md only for genuinely universal rules. Then do a surgical
consolidation pass across CLAUDE.md and `.claude/rules/*.md`: merge duplicates, resolve
contradictions (keep the newer/more specific), condense bloat. Report every change.

Check rule citations first:
```bash
CC="{SKILL_DIR}/../../scripts/check-rule-citations.py"  # {SKILL_DIR} = the "Base directory for this skill" shown when this skill loaded
[ -f "$CC" ] && python3 "$CC" --rules CLAUDE.md .claude/rules/*.md --design-dir "{specDir}" \
  || echo "check-rule-citations: script not found, skipping (best-effort)"
```
It scans every spec under `{specDir}`, including `{specDir}/archive` from before 2.0, once each.
If an older config sets `archiveDir` to somewhere outside `{specDir}`, add
`--archive-dir "{archiveDir}"`. If specs are still under `{legacyDocDir}`, run it a second time
with `--design-dir "{legacyDocDir}"` and merge the counts.
Never-cited rules are candidates for the user to reconsider, not automatic deletions.

If `.claude/guardrails.json` exists, also check rule coverage (see
`{SKILL_DIR}/../../references/guardrails.md`), from the repo root:
```bash
CR="{SKILL_DIR}/../../scripts/check-rule-coverage.py"  # {SKILL_DIR} = the "Base directory for this skill" shown when this skill loaded
if [ -f "$CR" ]; then
  python3 "$CR" --rules CLAUDE.md '.claude/rules/*.md' --config .claude/guardrails.json
else
  echo "check-rule-coverage: script not found, skipping (best-effort)"
fi
```
It prints `| Rule | Text | Enforced by |`, one row per `[ID]` prose rule and per active rule
file from `ruleFiles`. Show the `prose only` rows to the user as candidates to convert into a
check; they are not defects. Exit 1 means a stale mapping (listed under `Stale mappings:`: a
check's `rules` names an unknown id, a missing or unmatched path or an inactive ADR, or an id
is defined twice). Fix it with the user before committing rule changes; renaming or removing
an `[ID]` in this step is the usual cause, and the config is a protected file the user edits.
Exit 2 (unreadable config, not a git repository) is reported and does not block the close.

If `.claude/context/` exists, regenerate `.claude/context/{agent}.md` for each agent in
`.claude/agents/` from the updated rules (same as `/wf-init` Step 6).

## Step 5: Roadmap

Only if `roadmapFile` is set and the file exists: mark the ticket complete in it. Otherwise
skip this step; the ticket's status lives in the issue tracker.

## Step 6: Token totals

Before deleting the context file. If `deleteSpecOnClose` is true, run only the first
`--phase wf-close` command and skip the `--mode total` one: the doc is about to be deleted,
so the ledger is the only record.
```bash
TU="{SKILL_DIR}/../../scripts/record-token-usage.py"  # {SKILL_DIR} = the "Base directory for this skill" shown when this skill loaded
CTX="{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json"
LEDGER="{specDir}/token-ledger"
if [ -f "$TU" ]; then
  python3 "$TU" --phase wf-close --context "$CTX" --ledger-dir "$LEDGER" --ticket "{TICKET}"
  python3 "$TU" --mode total --context "$CTX" --artifact "{doc path}" --ledger-dir "$LEDGER" --ticket "{TICKET}"
else
  echo "token-usage: script not found, skipping (best-effort)"
fi
```
This appends a "Token Usage (all phases)" table to the doc. Check that the table lists every
phase the ledger has for the ticket (`wf-design*`, `wf-build*`, `wf-close`); if one is missing,
the script's stderr says where it looked, so fix the table from the ledger rows before
committing.

## Step 7: Commit and finish

1. Commit the doc, rule, roadmap and ledger changes following the project's commit rules (one
   commit for the doc close-out including `{specDir}/token-ledger/{TICKET}.csv`, any earlier specs updated
   in Step 2 and, if the doc moved, the old path's deletion; a separate one for rule changes).
   The ledger is the only durable per-phase record once the context file is deleted, so it must
   be committed, even if it was untracked before.
   **If `deleteSpecOnClose` is true**, the commit also deletes the ticket's spec and its
   `{ticket-lower}-assets/` folder, if any (`git rm -r`, or `rm -r` if untracked), instead of
   committing the doc's close-out. Earlier specs edited in Step 2 are still committed. Before
   deleting, print the doc's As-built and Retrospective sections in the chat, since nothing
   else keeps them, and tell the user that rule citations tagged with this ticket now point at
   a deleted spec (history keeps it). Delete only this ticket's spec, never an earlier one.
2. **Jira: `closed`.** Before the context file is deleted, if Jira is active: unless `closed` is
   already in `jira.commented`, post a concise `Close:` comment with that key (what was delivered,
   whether verification passed, any notable deviation, in 2-3 lines, plus the `jira.skipped`
   entries one line each; see `Comments`), then record the key in `jira.commented`.
   Then move the ticket to the `inReview` status by `Transition by name` (already there: do
   nothing). Failures follow `Failure policy`.
3. Delete the context file from **both** locations it may exist in:
   `{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json` and
   `{worktreePath}/.claude/workflow/{TICKET}-context.json`. If you are inside the worktree,
   the first delete is refused by worktree isolation — remove the worktree copy, then give the
   user the one-liner for the other:
   `! rm .claude/workflow/{TICKET}-context.json`
4. If a `worktreePath` is recorded and its branch is merged, offer to remove the worktree
   (`ExitWorktree` with `remove`, or `git worktree remove`). Worktrees left behind accumulate:
   check `git worktree list` against `git branch --merged origin/main` and tell the user about
   any other stale ones you find.
5. Display: verification result, As-built summary (and "spec deleted" if it was), rule changes, never-cited rules flagged,
   token total, and the `jira.skipped` entries if any (Jira active). Then:
   > **{TICKET}** is built and closed. Start a new session with `/wf-design` for the next one.
