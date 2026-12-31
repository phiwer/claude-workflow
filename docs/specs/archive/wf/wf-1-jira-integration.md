---
title: Jira integration for the workflow
ticket: WF-1
status: built
superseded-by:
structure: legacy
tier: medium
implementer: sonnet
implementer_effort: medium
updated: 2026-12-07
---

# Jira integration for the workflow

## Gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too)

## Problem
The workflow (`/wf-design` -> `/wf-build` -> `/wf-close`) keeps all progress in the design doc
and the repo. Teams that track work in Jira see none of it: the ticket stays in its old status
and nobody reading it knows a design was agreed or which chunks have landed. Someone has to move
the ticket and write the status comments by hand. Starting without a ticket also means there is
nothing in Jira to attach the work to.

This change lets the workflow talk to Jira through an MCP server the project chooses: it moves
the ticket through In Progress and In Review, comments on progress at each phase, and can create
the ticket when the user has none.

## Context
The plugin is markdown skills plus two helper scripts; there is no runtime code to change.

- `phiwer/skills/wf-init/SKILL.md`: project setup. Step 4 asks one AskUserQuestion per config
  value, one call each, and writes `.claude/workflow/project-config.json` (keys `specDir`,
  `designTemplate`, `roadmapFile`, `deleteSpecOnClose`, `worktreesEnabled`). Step 5 writes
  `Skill(wf-*)` permissions into `.claude/settings.local.json`. Step 7 prints a config summary.
  Frontmatter `allowed-tools` lists no MCP tools and no ToolSearch.
- `phiwer/skills/wf-design/SKILL.md`: Step 0 reads the config; the input is a ticket ID plus a
  description, and with no ID it asks for one; the ticket names the doc, worktree, ledger row and
  commit prefix. Step 3 writes `{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json` before any
  worktree. Step 7 is user approval; Step 8 records tokens and hands off. A small tier writes no
  doc.
- `phiwer/skills/wf-build/SKILL.md`: orchestrator; dispatches one `phiwer:implementer` per chunk,
  commits each chunk (Step 1.3, DONE outcome), runs a capped review (Step 2), records tokens
  (Step 3). Implementers get only doc path and chunk number and have no reason to touch Jira.
- `phiwer/skills/wf-close/SKILL.md`: verifies, makes the doc true (Step 2), retrospective, rules,
  tokens (Step 6), commit and cleanup (Step 7), which deletes the context file.
- The context file is a cache; the doc is the source of truth. It lives in the main checkout and
  is the place per-ticket workflow state goes.
- Existing best-effort pattern: token recording never blocks a phase when its script is missing.
- Plugin version in the repo is 2.10.0 (`phiwer/.claude-plugin/plugin.json`).

Earlier specs: none (first spec in this repo).

## Assumptions
- A skill's `allowed-tools` only pre-approves tools; it does not forbid MCP tools or ToolSearch.
  Verified against the Claude Code skills and permissions docs (lookup done in design): other
  tools stay callable under normal permission rules, and the pre-approval does not outlive the
  invoking turn, so the durable pre-approval is the allow rule `mcp__{server}` (matches every
  tool of that server) in `settings.local.json`. `ToolSearch` is also added to `allowed-tools`.
  A server name containing `.` or a space appears with `_` in tool names, so `/wf-init` takes the
  server prefix from the discovered tool names, never from what the user types.
- Unauthenticated MCP servers expose only `authenticate` / `complete_authentication` tools. Seen
  in this session's tool list; the Claude Code docs do not describe it, so `/wf-init` handles
  "no Jira tools found, authenticate tool present" and falls back to asking the user to
  authenticate (`/mcp`) when the flow fails.
- Jira MCP servers expose, in some form, these operations: fetch issue, list available
  transitions, transition issue, add comment, create issue, and a read-only project lookup.
  Accepted risk; `/wf-init` verifies it per server and refuses to enable Jira if one is missing.
- Status names vary per Jira workflow ("In Review" may be "Code Review"). Handled by a
  configurable name map and a one-time ask on mismatch.
- The Jira key is the TICKET: ticket IDs in this workflow are already `PREFIX-NUMBER`, same shape
  as Jira keys, so no separate Jira key field is needed.
- Only the orchestrating session (design, build, close) calls Jira, posting comments from the verdicts subagents report. Subagents (goldfish, critic, implementer, reviewer) never call Jira.

## Plan
**Config.** `/wf-init` adds a `jira` block to `project-config.json`:
```json
"jira": {
  "enabled": true,
  "mcpServer": "<server prefix taken from the discovered tool names>",
  "siteUrl": "https://example.atlassian.net",
  "cloudId": "<only if the server needs one; discovered at init>",
  "boardUrl": "<optional, informational>",
  "projectKey": "TRA",
  "issueType": "Task",
  "statuses": { "inProgress": "In Progress", "inReview": "In Review" },
  "tools": {
    "getProject": "mcp__<server>__<tool>", "getIssue": "...", "listTransitions": "...",
    "transition": "...", "addComment": "...", "createIssue": "...", "updateIssue": "..."
  }
}
```
`tools` values are full tool names including the `mcp__<server>__` prefix. They are loaded at
runtime with `ToolSearch` query `select:<name1>,<name2>,...`. Absent `jira` or `enabled: false`
means every skill behaves exactly as today. Every Jira branch in a skill starts with an explicit
`jira.enabled` check.

**Per-ticket state** lives in the context file, as one nested object (the doc stays the source of
truth for the design; this is only Jira bookkeeping):
```json
"jira": { "commented": ["started","design-chosen","chunk-1"], "skipped": ["<text of an update the user skipped>"],
          "disabled": false, "noIssue": false, "statuses": {"inReview": "Code Review"} }
```
- `commented`: milestone keys already posted. A skill checks it before posting, so a resumed
  session does not repost. Keys: `started`, `design-chosen`, `design-round-<n>`, `approved`, `description-updated-start`, `description-updated-approved`,
  `chunk-<n>`, `escalation-<n>-<k>`, `build-done`, `closed`. Status transitions are idempotent by
  themselves (already in the target status: do nothing).
- `skipped`: updates the user chose to skip after a failure; `/wf-close` lists them.
- `disabled`: the user chose "stop using Jira for this ticket"; later phases skip Jira.
- `noIssue`: the ticket has no Jira issue (user declined creation and gave a non-Jira ID); build and
  close skip Jira.
- `statuses`: per-ticket status-name overrides saved on a mismatch. Read before `project-config.json`.
  Also written to the config's `jira.statuses` when the write is allowed (outside a worktree).
- Writes follow the existing context-file rule: the main-root file first; from inside a worktree
  the worktree's own copy, and readers check both.

**Shared reference `phiwer/references/jira.md`** (new file; the `phiwer/references/` directory is new). Fixed section names, which skills cite: `Operations`, `Tool loading`, `Failure policy`, `Transition by name`, `Comments`, `Milestone keys`, `Config schema`, `Ticket state`. Read by each skill only when `jira.enabled` and
not `jira.noIssue`/`jira.disabled`. It defines:
- Seven operations with inputs: `getProject(projectKey)`, `getIssue(key)`, `listTransitions(key)`,
  `transition(key, transitionId)`, `addComment(key, body)`, `createIssue(projectKey, issueType,
  summary, description)`, `updateIssue(key, summary?, description?)`; plus `cloudId`/site where the server needs it. `getIssue` whose error text contains "not found" or "404" is
  a lookup miss (ask the user), every other error is a failure. Pass `cloudId`/site on every call when configured.
- **Failure policy: stop and ask.** On a failed call show the error and ask: retry / skip this
  update (append to `jira.skipped`) / stop using Jira for this ticket (`jira.disabled`). A long
  `/wf-build` can pause on this; that is the chosen trade-off.
- **Transition by name**: fetch available transitions, match the configured status name
  case-insensitively. Already in that status: nothing. No match: list the available transitions,
  ask the user, save the choice (per-ticket and, where allowed, config).
- **Comments** are plain prose for humans, begin with the phase label (`Design`, `Build`, `Close`),
  never paste the doc, never contain secrets, refer to the doc by repo-relative path.
- **Refreshing an existing ticket** (`updateIssue`). When the ticket already exists and the session
  knows more than the ticket says (scope clarified, design decided, wrong or vague title), the
  skill proposes a better title and/or description. Rules: show the current and proposed text side
  by side and update only after the user confirms; keep the original author's content (restructure
  or append, never silently drop a requirement; if something is dropped, say what); structure the
  description as problem, intended outcome, scope/out of scope, acceptance notes, link to the doc
  path; change the title only when it is wrong or misleading, not for style; after an update post
  a `description-updated-start` or `description-updated-approved` comment saying what changed. Same failure policy as any call.
- Comment format: plain prose, `<Phase>: <headline>` then a short body. Milestones with nothing to say are not posted.
- `escalation-<n>-<k>`: chunk `n`, k-th STOPPED/BLOCKED outcome of that chunk. `design-round-<n>`: global counter across goldfish and critic rounds, posted only when the round changed the doc or its verdict was not clean.
- `jira.skipped` in `/wf-close`: listed one line each in the closing comment and the chat; not cleared.
- Resume: trust `jira.commented`; do not compare against the issue's actual comments.

**`/wf-init`.** A new Step 4J (Jira), each question its own AskUserQuestion call:
1. "Use Jira?" yes/no. No: omit `jira`, skip the rest.
2. Discover servers: ToolSearch for Jira-shaped tools (issue, transition, comment) grouped by the
   `mcp__<server>__` prefix. Offer the servers found plus "Other / not listed". If the chosen
   server shows only `authenticate`/`complete_authentication`, run that flow and search again; if
   it fails, tell the user to authenticate via `/mcp` and retry.
3. Ask site URL, board URL (optional), project key, issue type (default Task).
4. Map each operation to one tool (ask the user when several candidates); record `cloudId` if a
   discovery tool exists for it.
5. Verify with `getProject`; on success also check `issueType` exists if the server can list
   types. Success: `enabled: true`. Failure: show it, offer retry / change server / save disabled.
6. Step 5 adds the allow rule `mcp__<server>` (prefix from the tool names) to `.claude/settings.local.json`, even in local-only mode (that file is already local). Step 7 prints Jira. A user who skips Step 5 gets ordinary permission prompts.
Placement: 4J is the last question of Step 4, before Step 4b. Discovery query: ToolSearch keywords `jira issue transition comment`, then `select:` the shortlisted names to read their schemas.
Re-runs: "Re-run full setup" and "Add missing agents only" run 4J, pre-filled from an existing `jira` block
and re-verified; upgradeOnly leaves config alone but, when `jira` is absent, offers 4J once.
`ToolSearch` is added to `allowed-tools`.

**`/wf-design`.**
- Input: with Jira enabled and no ID given, the existing "ask for one" is deferred to Step 2b (the ask for a non-Jira ID lives there).
- **New Step 2b "Jira ticket"**, after the tier is confirmed, for every tier:
  - Key given: validate the shape (`^[A-Z][A-Z0-9]+-\d+$`), `getIssue`; not found asks the user
    (retype, or continue without Jira: `noIssue`).
  - No key: ask "create a Jira ticket for this?". Yes: draft a one-line imperative title and a
    description (problem, intended outcome, tier) from the user's description, show it, create on
    confirm in `projectKey`. The new key is the TICKET. No: ask for an ID as today and mark
    `noIssue`.
  - Key given and fetched: compare the issue's title and description with what the user said and
    what is already known; if they are vague or contradict it, propose a refresh (see `jira.md`
    "Refreshing an existing ticket"). A ticket created in this step is already written from the
    full description.
  - Transition to inProgress and post "Design started: tier and problem" (`started`).
- Until Step 3 writes the context file, Jira state (`commented`, `noIssue`) is held in memory; Step 3 then writes it into the file's `jira` object. From Step 2b on, TICKET is the Jira key when one was created or given. Small tier writes no context file, so its Jira state is session-only.
- Milestone comments (Steps 4-7): `design-chosen`, posted in Step 4 once gates 3 and 4 are met (approach and one
  line per rejected alternative), `design-round-<n>` after each goldfish or critic round with a
  non-trivial outcome (verdict and what changed), `approved` at Step 7 (problem, approach, chunk
  list, doc path). Just before posting `approved`, offer a second refresh of an existing ticket's
  description to match the approved scope (once; own milestone key). About 4-6 comments.
- Small tier (inside Step 2's small branch): after Step 2b, comment the files to be touched, implement, then comment a short
  summary and transition to inReview (no `/wf-close` runs for small tickets).

**`/wf-build`.** Step 0 reads `jira` and the context's `jira` object. One comment per committed
chunk (`chunk-<n>`: number, name, files, commit sha, tests added), one per STOPPED/BLOCKED
escalation, and `build-done` with the review verdict and test result.

**`/wf-close`.** Step 0 reads the same. Closing comment (`closed`: verification result, As-built
highlights, the `jira.skipped` list), then transition to inReview, before the context file is
deleted in Step 7.

```
 wf-init --> project-config.json {jira}
                    |
 wf-design: tier -> Step 2b [fetch or create issue] -> In Progress -> comments (milestones)
 wf-build : comment per chunk / escalation / review
 wf-close : closing comment -> In Review
        all calls follow phiwer/references/jira.md; state in context file "jira"
```

## Alternatives
### Resolve tool names fresh by keyword on every run
No cached names. Rejected: slower, and a different tool can be picked on different runs
(for example a search tool matched for "issue"); the cached names are verified once at init.

### Known-server adapter table
Ship tool maps for Atlassian Rovo and mcp-atlassian only. Rejected: the user said the server may
be something else; the cache-at-init approach gives the same reliability for any server.

### Warn and continue on Jira failure
Matches the token ledger. Rejected by the user: Jira accuracy matters more than an uninterrupted
flow, so the workflow stops and asks instead.

### Update the ticket automatically, without confirming
Rejected: the ticket's text belongs to its author and other people read it; a confirmed
before/after is cheap and avoids silently rewriting a requirement.

### Inline Jira instructions in each of the four skills
Rejected: the same rules (transition by name, failure policy, comment style) would drift across
four files. One shared reference keeps them identical.

### Separate `jira` field in the doc frontmatter
Rejected: ticket IDs are already Jira-shaped, so `ticket:` is the key.

## Implementation
| Chunk | File | Change | Why |
|-------|------|--------|-----|
| 1 | `phiwer/references/jira.md` (new) | Operations and inputs (incl. `updateIssue` and the refresh rules), tool loading via `ToolSearch select:`, failure policy, transition-by-name, comment style, milestone keys, `jira` config schema and context-file `jira` object | Single source of truth read by all four skills |
| 2 | `phiwer/skills/wf-init/SKILL.md` | New Step 4J (discovery, auth, tool mapping, verification, re-run and upgrade handling), `jira` in the config JSON, `mcp__<server>` permission in Step 5, Jira line in Step 7; `ToolSearch` in allowed-tools | Enable and verify Jira |
| 3 | `phiwer/skills/wf-design/SKILL.md` | Step 0 reads `jira`; Input no-ID rule; new Step 2b (incl. the existing-ticket refresh offer, and a second one before `approved`); context file gets the `jira` object in Step 3; milestone comments in Steps 4-7; small-tier flow; `ToolSearch` in allowed-tools | Start and design phase |
| 4 | `phiwer/skills/wf-build/SKILL.md` | Step 0 reads `jira`; chunk, escalation and final-review comments; `ToolSearch` in allowed-tools | Build phase |
| 5 | `phiwer/skills/wf-close/SKILL.md` | Step 0 reads `jira`; closing comment, transition to inReview, list `jira.skipped`; `ToolSearch` in allowed-tools | Close phase |
| 6 | `README.md`, `phiwer/.claude-plugin/plugin.json` | README: a Jira subsection under Config (keys, flow, failure policy); version 2.10.0 -> 2.11.0 (`marketplace.json` carries no version; README gets no version mention) | User-facing docs and release |

Chunk notes: chunk 1 first; chunks 2-5 each depend only on chunk 1 and are independent of each
other, but run sequentially (one commit each). Chunk 6 last.

Per-chunk checks (read-only, no test suite exists): chunks 2-5: every Jira branch has a
`jira.enabled` guard, reads `references/jira.md` by `{SKILL_DIR}/../../references/jira.md`, and
uses only milestone keys defined in chunk 1. Chunk 1: all seven operations, the failure policy and
the config/context schemas in this Plan are present. Chunk 6: the version appears nowhere else
(`grep -rn 2.10.0 --exclude-dir=.git` shows only `plugin.json`).

### Chunk progress
- [x] Chunk 1: Shared Jira reference
- [x] Chunk 2: wf-init Jira setup and verification
- [x] Chunk 3: wf-design ticket handling and milestone comments
- [x] Chunk 4: wf-build chunk comments
- [x] Chunk 5: wf-close closing comment and In Review
- [x] Chunk 6: README and version bump
- Build review: CLEAN after 1 pass on 14734ff..9ed21f6 (minor findings fixed in 99b7ece); no test suite, check-rule-citations.py runs, grep for 2.10.0 shows only plugin version history in this doc

## Verification
No test suite exists in this repo; verification is by reading and by a dry run.
- `python3 phiwer/scripts/check-rule-citations.py` still runs (no script changes).
- Every Jira mention in a skill resolves to a real section of `references/jira.md`.
- Dry run against a real Jira project: `/wf-init` with Jira yes verifies a project; `/wf-design`
  without a key creates a ticket and moves it to In Progress; a build comments per chunk;
  `/wf-close` moves it to In Review; with an existing vague ticket, `/wf-design` shows a before/after description and updates only on confirm; killing a session mid-design and resuming does not repost
  `started`.
- With `jira` absent or `enabled: false`, each skill's behaviour is unchanged; check by reading
  every Jira branch for the guard.

What must not change: the doc format and frontmatter, the context file keys already in use, the
ledger.

## Open questions
- Accepted residual risk (user, 2026-12-07): goldfish hit its 2-round cap; the round-2 gaps were fixed in this doc but not re-tested by a third goldfish. `/wf-build`'s implementer is the final test.
- Small tier moves the ticket to In Review after implementing (confirmed by the user).

## As-built
- Chunk 1: split the `description-updated` milestone key into `description-updated-start` and `description-updated-approved`, so the two refresh offers (Step 2b and before `approved`) are each guarded once. Later chunks must use these keys.
- Chunk 2: in `upgradeOnly` mode, Step 0 now says the config stays untouched except that a missing `jira` block is offered once via 4J (the plan said "leaves config alone but offers 4J", which needs a write). Step 4J is a `####` subsection placed before the config write so the `jira` block goes into the same JSON.
- Chunk 3: the pre-`approved` refresh offer is made for any Jira ticket, including one created in Step 2b, since by approval the scope may have moved (the plan said "an existing ticket"). Small-tier file list comment is posted with the `Design:` label and has no milestone key (session-only state, no resume).
- Chunk 4: Jira read is Step 0 item 6 in wf-build. The `escalation-<n>-<k>` comment is posted before the user is asked (so Jira shows the pause), for both STOPPED and BLOCKED. `build-done` is Step 2 item 8; no transition in build.
- Chunk 5: Jira read is a paragraph at the end of wf-close Step 0. The `closed` comment and the inReview transition are Step 7 item 2 (before the context file is deleted, which is now item 3); later items renumbered. The comment says "spec deleted" instead of a doc path when `deleteSpecOnClose` is true.
- Chunk 6 and review: README gained a "### Jira" subsection under Config; version bumped to 2.11.0. Build review fixes (99b7ece) reworded the wf-init upgrade-path text so it no longer contradicts 4J, and made each `/wf-design` milestone record its key after posting. A known narrow gap remains: if a `/wf-design` session dies between Step 2b and Step 3, the `started` comment is posted but not recorded, so a rerun posts it again.
- Not exercised: a dry run against a real Jira project (Verification item). The flow is verified by reading and review only.
- Changed by CW-3 (docs/specs/archive/cw/cw-3-jira-status-only.md): one closing comment per ticket in place of the milestone comments, no Jira state in the context file, no Jira in `/wf-build`, and `createIssue` and `updateIssue` are optional.

## Retrospective
- **Goldfish/implementer gaps:** goldfish round 1 found 19 gaps (step placement of ticket acquisition, context-file state, failure handling, non-Jira tickets), caught at design stage and fixed. Round 2 hit the 2-round cap and its fixes were accepted untested. Implementers reported no STOPPED or BLOCKED; their only doc gaps were small (escalation comment timing, phase label for small tier, whether to refresh a just-created ticket).
- **What went well:** one shared `references/jira.md` kept four skills consistent; the reviewer found only wording contradictions, not logic errors.
- **To change:** the plan allowed one milestone key for two refresh offers, found by the chunk-1 implementer; keys should be enumerated against every posting site during design. The installed plugin (2.8.0) lags the repo (2.10.0), so a design session followed older skill text than the repo.
- **CLAUDE.md candidates:** none; the repo has no CLAUDE.md or rules.

## Token Usage (all phases)

| phase | subagents | output (non-cached) | total tokens |
|-------|----------:|--------------------:|-------------:|
| wf-design | 3 | 38,469 | 2,105,917 |
| wf-design-s2 | 3 | 43,036 | 2,663,783 |
| wf-build | 10 | 77,831 | 7,391,985 |
| wf-close | 11 | 81,859 | 8,236,096 |
| **grand total** |  | **241,195** | **20,397,781** |

_"output (non-cached)" is generated tokens, which are never served from cache; the remainder of each phase's total is input, the bulk of it cache reads._
