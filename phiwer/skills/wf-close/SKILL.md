---
name: wf-close
description: Close a ticket built with /wf-build - verify it against the design doc's acceptance criteria, make the doc match what was actually built (As-built, status built), write a short retrospective into the doc, feed project-general lessons into CLAUDE.md / .claude/rules, and record the token totals. /wf-build runs it by itself after a short clean build; use the command after a long one, or when that did not happen or was interrupted.
argument-hint: [TICKET-ID]
allowed-tools: Read, Glob, Grep, Bash, Write, Edit, Agent, AskUserQuestion, EnterWorktree, ToolSearch
---

# Close a design-first ticket

A doc that describes a system that doesn't exist is worse than no doc, because future sessions
will trust it. This phase makes the doc true, then harvests what the ticket taught.

## Input

$ARGUMENTS

Where the ticket stands, and the facts of its close:

!`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/close-check.py" "$0"`

## Step 0: Start from the state

**The report** is what `close-check.py` prints: the state of the ticket and, with `state: built`, the facts of the close.
Take these facts from it, and don't collect them with commands of your own. To run it again:
`python3 "{SKILL_DIR}/../../scripts/close-check.py" {TICKET}`; `{SKILL_DIR}` is the "Base directory for this skill"
shown when this skill loaded.

**Started by `/wf-build`:** you only read this file, so the line above did not run. Run
`python3 "{SKILL_DIR}/../../scripts/close-check.py" {TICKET}` yourself; `{SKILL_DIR}` is now the folder of this file.
You are in the same session, so items 1 and 2 are done. The Jira check is not skipped: `/wf-build` did not do it.

Show the user the `ledger:` and `temp files:` lines. A fact that failed says `not checked: <reason>`: show it to the
user, and the close goes on (for `drift:`, see Step 1).

1. **Worktree.** If `worktree:` is not the current one, enter it (`EnterWorktree` with its path). If that is
   refused, ask the user to start the session there, and stop.
2. **Config.** `GIT_MAIN_ROOT` = `git worktree list | head -1 | awk '{print $1}'`. Read `specDir` (default `docs/specs`)
   and `roadmapFile` (only if set) in `.claude/workflow/project-config.json`, or in that of `{GIT_MAIN_ROOT}` when
   the worktree has none. `{prefix}` is the ticket ID's part before the first `-`, in lower case.
3. **Act on `state`.** Go on only with `built`; `{doc path}` is what `doc:` says. With every other state, show the lines and
   `next`, and stop. If the doc's own `status` is `built` already, an earlier close was interrupted: fill in what
   is missing, then always go on from Step 6, also when the ledger has a total already.
4. **Uncommitted files.** Show the user what `uncommitted` lists. What an interrupted close left can stay. Anything
   else is committed, stashed or removed first, as they choose. Never delete files yourself.

**Jira check.** Read the `jira` block of `{GIT_MAIN_ROOT}/.claude/workflow/project-config.json`. Unless
`jira.enabled` is true, skip everything about Jira in this skill and don't mention it. If it is true, read
`{SKILL_DIR}/../../references/jira.md`, load `getIssue`, `listTransitions`, `transition` and `addComment`
(`Tool loading`), and check whether there is a ticket (`Is there a ticket`).

## Step 1: Verify against the doc

1. Read the doc's Acceptance criteria and the last `- Build review:` line under Chunk progress,
   which `/wf-build` writes. `drift:` names what changed after the recorded range `{base-sha}..{head-sha}`, without the
   spec, its assets and the ledger. With `review: clean` and `drift: none`, don't re-run the review or the tests. If it
   names files, do item 4 for `{head-sha}..HEAD` only. `drift: not reviewed` or `drift: not checked` counts as drift over
   the whole branch: do item 4.
2. For each criterion, confirm it is covered: the test exists and asserts the stated behaviour. For a
   `(manual)` one, tell the user what to look at and ask for the result (AskUserQuestion). If they can't
   check it now, stop here: the ticket stays open, and `/wf-close {TICKET}` goes on later. List any gap.
3. Compare what changed against the Chunks table: `diff:` gives the size, `not in the Chunks table:` and
   `in the Chunks table, not changed:` the differences. Every difference must be explained in As-built.
4. **Review**, when `review` is not `clean` or item 1 asks for it. `{base}` is what `base:` says. Dispatch a fresh
   `phiwer:code-reviewer` with the doc path and the range (`$(git merge-base HEAD {base})..HEAD`, unless item 1 gave
   one), and let a subagent with `model: haiku` run the test and
   static-analysis commands in CLAUDE.md and report counts and failures only. Triage with the user. Then write the result under Chunk
   progress, below the older lines, with `CLEAN` only when no Blocker or Major is open and everything passed, and commit the doc alone:
   `- Build review: {CLEAN | VIOLATIONS: <what is open>} after 1 pass(es) on {base-sha}..{head-sha}; {commands} {green | <failures>}`

**Gaps and findings are the user's call:** fix them now, or accept them and record them in As-built under `### Accepted gaps`. This session
edits no code. Only `### Retrospective` stands below that heading, and every later line for As-built goes above its first `###` heading.

- **Small:** one fresh implementer fixes all of them, before Step 2, because it accepts only a doc with
  `status: approved`. Commit the doc alone first if you changed it. Write the gaps to
  `.claude/workflow/{TICKET}-findings.md`, note `git rev-parse HEAD`, and start a `phiwer:implementer` with exactly this brief, and the `model` and
  `effort` from the doc's `implementer` (default `sonnet`, for a large tier `opus`) and `implementer_effort` (default `medium`):
  ```
  Doc: {doc path}
  Chunk: all
  Guardrails: python3 "{SKILL_DIR}/../../scripts/run-guardrails.py" --doc {doc path} --chunk all --report .claude/workflow/{TICKET}-guardrails.json
  Attempts: {maxAttempts, else 3}
  Findings: .claude/workflow/{TICKET}-findings.md
  ```
  Write the real path for `{SKILL_DIR}`. Leave the `Guardrails` line out when the report says `guardrails: inactive`; `maxAttempts` is in
  `git show HEAD:.claude/guardrails.json`. Whatever the answer says, run the report again, and `git log -1 --format='%H, parent %P%n%B'`.
  Go on only when `uncommitted` is `none` and exactly one commit was added (its only parent is the commit you noted), with the
  line `Workflow: {TICKET} fix`. Otherwise show the user what differs and ask; do not commit in the implementer's
  place, and never reset. On `STOPPED` or `BLOCKED`, bring the question to the user.
  Its `Deviation:` and `Not seen failing:` lines go into As-built, each `Gap:` where it belongs in the doc.
  Then do item 4 once, for this commit only. What is still open after that is for the user to decide.
- **Larger:** a new chunk. Add its rows and its `- [ ] Chunk {n}: …` line to the doc, with a number that no chunk and no commit has
  used, and change the start of each `- Build review:` line to `- Earlier build review:`, so that the build
  reviews again. Commit the doc alone, say that `/wf-build {TICKET}` is next, and stop.

## Step 2: Make the doc true

- Fill in As-built, above its first `###` heading if it has one: deviations from the plan and why, anything a future reader would otherwise
  be misled by. If nothing differs, write that: the docs check wants text there. If a chunk is `done` with a commit but not ticked, tick it, and take over the `Deviation:`, `Not seen failing:`
  and `Gap:` lines of its commit message. Remove nothing from Alternatives. If what was built differs from a C4 diagram, correct the
  diagram's source in the doc and say so in As-built.
- Set `status: built`.
- **Earlier specs.** For each spec that Interfaces and details lists under Earlier specs as superseded by
  this ticket, set its `status: superseded` and `superseded-by: {TICKET}` in its
  frontmatter. For each one this ticket changes in part, add a line to its As-built, above its first `###` heading if it has one:
  `Changed by {TICKET} ({doc path}): <what changed>`. Edit nothing else in them: they are
  history. Archived ones are edited where they are; their status says whether they still hold.

## Step 3: Retrospective (short, in the doc)

First read `.claude/workflow/{TICKET}-findings.md` if it is there: it holds what the review found.

As-built has one `### Retrospective`, its last heading, below `### Accepted gaps` if that is there, at most ~15 lines. If there is one
from an earlier close, extend it and never add a second. It says:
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

The report holds what to check, one line for each rule, over `CLAUDE.md`, `AGENTS.md` and `.claude/rules/*.md`:

- `rule never cited:` no spec of another ticket, the archive included, cites it. A candidate for the user to
  reconsider, not an automatic deletion.
- `rule without a check:` (these two only with `.claude/guardrails.json`) a prose rule that no check enforces. A
  candidate to convert into a check (see `{SKILL_DIR}/../../references/guardrails.md`); not a defect.
- `stale rule mapping:` a check's `rules` names an unknown id, a missing or unmatched path or an inactive ADR, or an id
  is defined twice. Fix it with the user before committing rule changes; renaming or removing an `[ID]` in this step
  is the usual cause, and the config is a protected file the user edits.

After a rule change, run the report again.

## Step 5: Roadmap

Only if `roadmapFile` is set and the file exists: mark the ticket complete in it. Otherwise
skip this step; the ticket's status lives in the issue tracker.

## Step 6: Token totals

`{phase-key}` is what `phase-key:` says in the latest report. For a second recording in one session, run the report
again first. If it is `not checked`, ask the user for the key. After the close-out is committed the state is `closed`
and the report has no `phase-key:` line: the key is then `wf-close-s{n}`, with `{n}` one above the highest `wf-close`
number in the ledger (`wf-close` counts as 1), and `wf-close` when the ledger has none.
```bash
TU="{SKILL_DIR}/../../scripts/record-token-usage.py"  # {SKILL_DIR} = the "Base directory for this skill" shown when this skill loaded
LEDGER="{specDir}/token-ledger"
if [ -f "$TU" ]; then
  python3 "$TU" --phase {phase-key} --context "{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json" --ledger-dir "$LEDGER" --ticket "{TICKET}"
  python3 "$TU" --mode total --context "{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json" --ledger-dir "$LEDGER" --ticket "{TICKET}"
else
  echo "token-usage: script not found, skipping (best-effort)"
fi
```
The second command prints a table of all phases and adds a total row to the ledger. After an interrupted close there can
be more than one: the last `ALL_PHASES_TOTAL` row counts. Nothing goes into the doc. Check that the printed table lists
every phase that the ledger has for the ticket (`wf-design*`, `wf-build*`, `wf-close*`). One is missing when it was
recorded on another machine, or before a closed ticket was reopened, since the first close deleted the context file: tell
the user which phases are not in the total, and leave the ledger as it is.

## Step 7: Commit, pull request and finish

1. **Archive the spec.** A ticket is not closed before this has worked:
   ```bash
   python3 "{SKILL_DIR}/../../scripts/archive-spec.py" "{doc path}" --spec-dir "{specDir}"
   ```
   It moves the spec and its assets to `{specDir}/archive/{prefix}/` and corrects the links to them. It refuses a
   spec without `status: built`, with a problem in its frontmatter or sections, or, when it is `built`, with `structure: legacy`, and names
   what is wrong: correct that and run it again. Earlier specs that
   this ticket superseded are archived the same way if they are not yet. Use the new path as `{doc path}` from
   here on, in the pull request too, and commit every file it printed.
2. Commit the doc, rule, roadmap and ledger changes following the project's commit rules (one
   commit for the doc close-out including `{specDir}/token-ledger/{TICKET}.csv`, any earlier specs updated
   in Step 2 and, if the doc moved, the old path's deletion; a separate one for rule changes).
   Name the ledger, also without guardrails and even if it was untracked before: it is the only record per phase
   that stays.
   **With guardrails** (`git cat-file -e HEAD:.claude/guardrails.json` succeeds), a hook refuses a commit whose
   files have not passed. Give each commit a command of its own (only `git add` may come before it), with a plain
   `-m` or `-F <file>`, in this order:
   - **The close-out** needs no pass when it names its paths, and only free ones: those under `{specDir}` and the
     `roadmapFile`, unless the config protects them. Name the old path of the moved spec too, if git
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
3. **Pull request.** Follow `{SKILL_DIR}/../../references/pull-request.md`. If one was opened during the design, its
   description is replaced and the draft marked ready, on the user's yes.
4. **Jira**, if active: post the closing comment (`Closing comment` in `jira.md`). Then move the ticket to
   `statuses.inReview` (`Transition by name`). If the user chose "Not now" for the pull request, leave the status and
   say so: nobody can review it yet.
5. **Clean up,** after the commits and the pull request, and before the worktree goes:
   ```bash
   python3 "{SKILL_DIR}/../../scripts/close-check.py" {TICKET} --cleanup
   ```
   Add `--pr-open` when the pull request is open; without it the script keeps `{TICKET}-pr.md`. It deletes the ticket's
   temp files in every checkout and names them. Show the user the `kept:` and `unknown:` lines. For each
   `could not delete:` line, give the user the command: `! rm "<path>"` (`rm -r` for a folder). When it prints only the
   state of the ticket, the close is not committed yet: see item 2 of this step.
6. If `worktree:` is not the main checkout, offer to remove it (`ExitWorktree` with `remove`, or `git worktree remove`).
   Say first what `worktree merged:` says: while it is `no`, keeping the worktree is the better choice, and the branch has
   to stay. Worktrees left behind accumulate: tell the user the ones that `stale worktrees:` names.
7. Display: verification result, the pull request (link, or what is left to do), As-built summary, where the spec is now, rule changes, never-cited rules flagged,
   token total, with the phases that are not in it, if any, and each Jira update that was left out, if any. Then:
   > **{TICKET}** is built and closed. Start a new session with `/wf-design` for the next one.
