# Jira integration reference

Shared by `/wf-init`, `/wf-design`, `/wf-build` and `/wf-close`. Skills read this file only when
`jira.enabled` is true in `.claude/workflow/project-config.json` and the ticket's context `jira`
object has neither `noIssue` nor `disabled` set. Absent `jira` or `enabled: false` means the skill
behaves exactly as it did without Jira. Every Jira branch in a skill starts with that check.

Only the orchestrating session (design, build, close) calls Jira, posting comments from the
verdicts subagents report. Subagents (goldfish, critic, implementer, reviewer) never call Jira.

## Config schema

`/wf-init` adds a `jira` block to `project-config.json`:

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

- `tools` values are full tool names including the `mcp__<server>__` prefix.
- `mcpServer` is taken from the discovered tool names, never from what the user typed (a server
  name with `.` or a space appears with `_` in tool names).
- `cloudId` and `boardUrl` are optional.

## Ticket state

Per-ticket Jira bookkeeping lives in the context file
`{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json` as one nested object. The design doc stays
the source of truth for the design; this is only bookkeeping.

```json
"jira": { "commented": ["started","design-chosen","chunk-1"], "skipped": ["<text of an update the user skipped>"],
          "disabled": false, "noIssue": false, "statuses": {"inReview": "Code Review"} }
```

- `commented`: milestone keys already posted. Check it before posting so a resumed session does
  not repost. See `Milestone keys`. Status transitions are idempotent by themselves (already in
  the target status: do nothing).
- `skipped`: updates the user chose to skip after a failure. `/wf-close` lists them; never cleared.
- `disabled`: the user chose "stop using Jira for this ticket"; later phases skip Jira.
- `noIssue`: the ticket has no Jira issue (user declined creation and gave a non-Jira ID); build
  and close skip Jira.
- `statuses`: per-ticket status-name overrides saved on a mismatch. Read before
  `project-config.json`. Also written to the config's `jira.statuses` when the write is allowed
  (outside a worktree).
- Writes follow the existing context-file rule: the main-root file first; from inside a worktree
  the worktree's own copy, and readers check both.
- Until `/wf-design` Step 3 writes the context file, Jira state is held in memory. Small tier
  writes no context file, so its Jira state is session-only.
- Resume: trust `jira.commented`; do not compare against the issue's actual comments.

## Operations

Seven operations, each mapped to one MCP tool via `jira.tools`:

| Operation | Inputs |
|-----------|--------|
| `getProject` | `projectKey` (read-only project lookup) |
| `getIssue` | `key` |
| `listTransitions` | `key` |
| `transition` | `key`, `transitionId` |
| `addComment` | `key`, `body` |
| `createIssue` | `projectKey`, `issueType`, `summary`, `description` |
| `updateIssue` | `key`, `summary?`, `description?` |

- Pass `cloudId` / site on every call when configured.
- A `getIssue` error whose text contains "not found" or "404" is a lookup miss (ask the user).
  Every other error is a failure (see `Failure policy`).
- A ticket key matches `^[A-Z][A-Z0-9]+-\d+$`.

## Tool loading

Tools are deferred and must be loaded before use. At the start of a Jira branch, call
`ToolSearch` with query `select:<name1>,<name2>,...` listing the full names from `jira.tools` that
the phase needs. Do not search by keyword at runtime; the names were verified at init.

## Failure policy

Stop and ask. On a failed call show the error and ask the user: retry / skip this update (append
its text to `jira.skipped`) / stop using Jira for this ticket (set `jira.disabled`). A long
`/wf-build` can pause on this; that is the chosen trade-off. Never silently continue.

## Transition by name

1. `listTransitions(key)`; match the configured status name (`jira.statuses`, per-ticket override
   first) case-insensitively against the available transitions.
2. Issue already in that status: do nothing.
3. No match: list the available transitions, ask the user which one to use, and save the choice
   in `jira.statuses` of the context file (per-ticket) and, where allowed, in the config.
4. Otherwise `transition(key, transitionId)`.

## Comments

- Plain prose for humans. Format: `<Phase>: <headline>` then a short body. Phase label is
  `Design`, `Build` or `Close`.
- Never paste the doc, never include secrets; refer to the doc by repo-relative path.
- A milestone with nothing to say is not posted.
- After posting, append the milestone key to `jira.commented`.

## Milestone keys

| Key | Posted by | Content |
|-----|-----------|---------|
| `started` | design | tier and problem |
| `design-chosen` | design | approach and one line per rejected alternative, once gates 3 and 4 are met |
| `design-round-<n>` | design | verdict and what changed; `n` is a global counter across goldfish and critic rounds; posted only when the round changed the doc or its verdict was not clean |
| `approved` | design | problem, approach, chunk list, doc path |
| `description-updated-start` | design | what changed in the title or description at ticket setup (`/wf-design` Step 2b) |
| `description-updated-approved` | design | what changed in the title or description just before `approved` |
| `chunk-<n>` | build | chunk number, name, files, commit sha, tests added |
| `escalation-<n>-<k>` | build | chunk `n`, k-th STOPPED/BLOCKED outcome of that chunk |
| `build-done` | build | review verdict and test result |
| `closed` | close | verification result, As-built highlights, the `jira.skipped` list |

`jira.skipped` entries are listed one line each in the `closed` comment and in the chat.

## Refreshing an existing ticket

Uses `updateIssue`. When the ticket already exists and the session knows more than the ticket
says (scope clarified, design decided, wrong or vague title), the skill proposes a better title
and/or description.

- Show the current and proposed text side by side; update only after the user confirms.
- Keep the original author's content: restructure or append, never silently drop a requirement.
  If something is dropped, say what.
- Structure the description as: problem, intended outcome, scope / out of scope, acceptance
  notes, link to the doc path.
- Change the title only when it is wrong or misleading, not for style.
- After an update, post a `description-updated-start` or `description-updated-approved` comment (whichever offer it was) saying what changed.
- Same failure policy as any call.
