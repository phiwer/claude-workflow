---
name: wf-close
description: Close a ticket built with /wf-build - verify it against the design doc's acceptance criteria, make the doc match what was actually built (As-built, status built), write a short retrospective into the doc, feed project-general lessons into CLAUDE.md / .claude/rules, and record the token totals. /wf-build runs it by itself after a clean build; use the command when that did not happen or was interrupted.
argument-hint: [TICKET-ID or doc path]
allowed-tools: Read, Glob, Grep, Bash, Write, Edit, Agent, AskUserQuestion, EnterWorktree, ToolSearch
---

# Close a design-first ticket

A doc that describes a system that doesn't exist is worse than no doc, because future sessions
will trust it. This phase makes the doc true, then harvests what the ticket taught.

## Input

$ARGUMENTS

## Step 0: Config and doc

**Started by `/wf-build`:** you are in the same session, so config, doc and worktree are known. Skip this step,
except that `{SKILL_DIR}` is now the folder of this file. The Jira check is not skipped: `/wf-build` did not do it.

Same as `/wf-build` Step 0: read config (`specDir`, `deleteSpecOnClose`, and `roadmapFile` only if set) and set
`{prefix}` and `{legacyDocDir}` the same way, find the doc
and context file — globbing both `{GIT_MAIN_ROOT}/.claude/workflow/` and
`{GIT_MAIN_ROOT}/.claude/worktrees/*/.claude/workflow/` — and enter the worktree if one is
recorded. The doc must be `approved` with every
chunk ticked; if not, point the user at `/wf-build` and stop. If it is `built` but not in the archive, an earlier
close was interrupted: fill in what is missing and go on from Step 6, or from Step 7 if the token totals are in
the doc.

**Jira check.** Read the `jira` block of `{GIT_MAIN_ROOT}/.claude/workflow/project-config.json`. Unless
`jira.enabled` is true, skip everything about Jira in this skill and don't mention it. If it is true, read
`{SKILL_DIR}/../../references/jira.md`, load `getIssue`, `listTransitions`, `transition` and `addComment`
(`Tool loading`), and check whether there is a ticket (`Is there a ticket`).

## Step 1: Verify against the doc

1. Read the doc's Acceptance criteria (Verification in older docs) and the `- Build review:` line under Chunk progress,
   which `/wf-build` writes. If it says CLEAN and green, check that nothing but the doc changed
   after the recorded range: `git diff --stat {head-sha}..HEAD -- . ':!{doc path}' ':!{specDir}/token-ledger'` must be
   empty. If it is, don't re-run the review or the tests. If code changed after `{head-sha}`,
   review only `{head-sha}..HEAD` (as in item 4) and re-run the tests. Ask the user only if
   the line is missing (a doc built before this line existed).
2. For each criterion, confirm it is covered: the test exists and asserts the stated behaviour. For a
   `(manual)` one, tell the user what to look at and ask for the result (AskUserQuestion). If they can't
   check it now, stop here: the ticket stays open, and `/wf-close {TICKET}` goes on later. List any gap.
3. Compare the changed files (`git diff --stat $(git merge-base HEAD {base})..HEAD`) against the
   Implementation table. Every difference must be explained in As-built.
4. If `/wf-build`'s review was never run or never came back CLEAN, dispatch a fresh
   `phiwer:code-reviewer` with the doc path and the range now, and triage with the user.

Gaps are the user's call: fix now (small: here; larger: `/wf-build` for a new chunk added to the
doc), or accept and record under Open questions. With guardrails, run and commit such a fix before Step 2 edits
the doc (Step 7, item 2): the run fails when the doc has changed.

## Step 2: Make the doc true

- Fill in As-built: deviations from the plan and why, anything a future reader would otherwise
  be misled by. Remove nothing from Alternatives. If what was built differs from a C4 diagram, correct the
  diagram's source in the doc and say so in As-built.
- Set `status: built`, bump `updated:`. (With `deleteSpecOnClose` the doc is deleted in Step 7,
  but still make it true: the retrospective and rule candidates are drawn from it.)
- **Earlier specs.** For each spec the doc's Context lists under Earlier specs as superseded by
  this ticket, set its `status: superseded` and add `superseded-by: {TICKET}` to its
  frontmatter. For each one this ticket changes in part, add a line to its As-built:
  `Changed by {TICKET} ({doc path}): <what changed>`. Edit nothing else in them: they are
  history. Archived ones are edited where they are; their status says whether they still hold.
- **Legacy location.** If the doc is still under `{legacyDocDir}` (planned before 2.5), move
  it, and its `{ticket-lower}-assets/` folder if any, to `{specDir}/{prefix}/` (`git mv` if
  tracked, else `mv`), and update links to its old path in Markdown files and in the context
  file's `docPath`. Use the new path as `{doc path}` from here on.

## Step 3: Retrospective (short, in the doc)

Append a `## Retrospective` section to the doc, at most ~15 lines:
- **Goldfish/implementer gaps:** what the doc missed that a STOPPED, a doc gap or a review
  finding exposed, and at which stage it was caught.
- **What went well / what to change** in the process, each traced to a cause.
- **Rule candidates:** a mistake becomes a rule only when it was made before. Search the earlier
  retrospectives (`grep -rn -i "<key words>" {specDir} --include=*.md`). Not found: write it here as
  `Seen once: <mistake>`, and propose no rule, unless the user asks for one. Found: a candidate. First ask
  whether a linter, an ArchUnit test or another guardrail check can catch it; if so, propose that instead
  of text. Otherwise draft a rule that tells what an agent can't see from the code, each drafted as the exact text and target file. Tag each with the ticket, e.g.
  `(TRA-1234)`, so the citation check can track it.

## Step 4: Update project rules

`{rules}` is the root file that holds the project's rules: `AGENTS.md` when it exists and `CLAUDE.md` imports or
links to it, else `CLAUDE.md`. Never write the same rule in both. What only concerns Claude Code goes in
`CLAUDE.md`, below the import.

Show the candidates to the user and apply the approved ones. A test rule goes in
`.claude/rules/test-rules.md`, a production-code rule in `.claude/rules/architecture-rules.md`
(if those files exist); `{rules}` only for genuinely universal rules. Then do a surgical
consolidation pass across `{rules}` and `.claude/rules/*.md`: merge duplicates, resolve
contradictions (keep the newer/more specific), condense bloat. `{rules}` stays under 200 lines: when a rule goes in and it is full, another goes out or moves to
a file that it links to in one line. Report every change.

Check rule citations first:
```bash
CC="{SKILL_DIR}/../../scripts/check-rule-citations.py"  # {SKILL_DIR} = the "Base directory for this skill" shown when this skill loaded
[ -f "$CC" ] && python3 "$CC" --rules {rules} .claude/rules/*.md --design-dir "{specDir}" \
  || echo "check-rule-citations: script not found, skipping (best-effort)"
```
It scans every spec under `{specDir}`, the archive included, once each.
If an older config sets `archiveDir` to somewhere outside `{specDir}`, add
`--archive-dir "{archiveDir}"`. If specs are still under `{legacyDocDir}`, run it a second time
with `--design-dir "{legacyDocDir}"` and merge the counts.
Never-cited rules are candidates for the user to reconsider, not automatic deletions.

If `.claude/guardrails.json` exists, also check rule coverage (see
`{SKILL_DIR}/../../references/guardrails.md`), from the repo root:
```bash
CR="{SKILL_DIR}/../../scripts/check-rule-coverage.py"  # {SKILL_DIR} = the "Base directory for this skill" shown when this skill loaded
if [ -f "$CR" ]; then
  python3 "$CR" --rules CLAUDE.md AGENTS.md '.claude/rules/*.md' --config .claude/guardrails.json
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

## Step 7: Commit, pull request and finish

With `deleteSpecOnClose`, write the pull request's text (item 3) before you delete the spec.

1. **Archive the spec**, unless `deleteSpecOnClose` is true. A ticket is not closed before this has worked:
   ```bash
   python3 "{SKILL_DIR}/../../scripts/archive-spec.py" "{doc path}" --spec-dir "{specDir}"
   ```
   It moves the spec and its assets to `{specDir}/archive/{prefix}/` and corrects the links to them. It refuses a
   spec without `status: built`, As-built or Retrospective: complete that and run it again. Earlier specs that
   this ticket superseded are archived the same way if they are not yet. Use the new path as `{doc path}` from
   here on, in the pull request too, and commit every file it printed.
2. Commit the doc, rule, roadmap and ledger changes following the project's commit rules (one
   commit for the doc close-out including `{specDir}/token-ledger/{TICKET}.csv`, any earlier specs updated
   in Step 2 and, if the doc moved, the old path's deletion; a separate one for rule changes).
   The ledger is the only durable per-phase record once the context file is deleted, so it must
   be committed, even if it was untracked before.
   **With guardrails** (`git cat-file -e HEAD:.claude/guardrails.json` succeeds), a hook refuses a commit whose
   files have not passed. Give each commit a command of its own (only `git add` may come before it), with a plain
   `-m` or `-F <file>`, in this order:
   - **Code that Step 1 fixed** is a review fix, in a commit of its own before the close-out. Do "Every chunk" in
     `{SKILL_DIR}/../../references/guardrails-build.md` with `--chunk all`, never `--change`.
   - **The close-out** needs no pass when it names its paths, and only free ones: those under `{specDir}` and the
     `roadmapFile`, unless the config protects them. Name the old path of a moved or deleted spec too, if git
     tracked it: `git add -- <paths that exist> && git commit -m "<message>" -- <all paths>`.
   - **All the rest** goes in one second commit: rule changes, links that `archive-spec.py` corrected elsewhere,
     files deleted outside `{specDir}`. First run change mode from the repo root, with `--allow` for each protected
     file or existing test whose change the user approved:
     ```bash
     python3 "{SKILL_DIR}/../../scripts/run-guardrails.py" --change --base {git rev-parse HEAD} --allow <path> --report ".claude/workflow/{TICKET}-guardrails.json"
     ```
     Set the Bash timeout above the sum of the checks' `timeoutSec` (default 600 each), or run it in the background.
     If it fails, fix it or ask the user. The hook asks the user once more about the protected files. If
     `.claude/guardrails.json` itself has changed, no run passes: the user commits it first, outside Claude.
   **If `deleteSpecOnClose` is true**, the commit also deletes the ticket's spec and its
   `{ticket-lower}-assets/` folder, if any (`git rm -r`, or `rm -r` if untracked), instead of
   committing the doc's close-out. Earlier specs edited in Step 2 are still committed. Before
   deleting, print the doc's As-built and Retrospective sections in the chat, since nothing
   else keeps them, and tell the user that rule citations tagged with this ticket now point at
   a deleted spec (history keeps it). Delete only this ticket's spec, never an earlier one.
3. **Pull request.** Follow `{SKILL_DIR}/../../references/pull-request.md`.
4. **Jira**, if active: post the closing comment (`Closing comment` in `jira.md`). Then move the ticket to
   `statuses.inReview` (`Transition by name`). If the user chose "Not now" for the pull request, leave the status and
   say so: nobody can review it yet.
5. Delete the diagram files `.claude/workflow/{TICKET}-c4/`, if any (their source is in the doc), and the
   context file from **both** locations it may exist in:
   `{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json` and
   `{worktreePath}/.claude/workflow/{TICKET}-context.json`. If you are inside the worktree,
   the first delete is refused by worktree isolation — remove the worktree copy, then give the
   user the one-liner for the other:
   `! rm .claude/workflow/{TICKET}-context.json`
6. Delete the ticket's other files in `.claude/workflow/` (`{TICKET}-guardrails*.json`,
   `{TICKET}-agy-*.md`, `{TICKET}-pr.md`), if any. Keep `{TICKET}-pr.md` when the pull request is not open yet.
7. If a `worktreePath` is recorded and its branch is merged, offer to remove the worktree
   (`ExitWorktree` with `remove`, or `git worktree remove`). Worktrees left behind accumulate:
   check `git worktree list` against `git branch --merged origin/main` and tell the user about
   any other stale ones you find.
8. Display: verification result, the pull request (link, or what is left to do), As-built summary, where the spec is now (or "spec deleted"), rule changes, never-cited rules flagged,
   token total, and each Jira update that was left out, if any. Then:
   > **{TICKET}** is built and closed. Start a new session with `/wf-design` for the next one.
