# Jira integration reference

Shared by `/wf-init`, `/wf-design` and `/wf-close`. A ticket moves to In Progress when its design starts and to In
Review when it is done, and gets one comment that says what was delivered. `/wf-design` and `/wf-close` read this file
only when `jira.enabled` is true. Without the `jira` block, or with `enabled: false`, they don't mention or call Jira.

Only the session itself calls Jira; subagents never do. Nothing about Jira is stored per ticket.

## Config schema

`/wf-init` adds a `jira` block to `project-config.json`; how it finds the values is in `jira-setup.md`:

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
- `createIssue` and `updateIssue` are left out of `tools` when the user doesn't want the offers (see `Offers`).
- `/wf-design` and `/wf-close` read the block from `{GIT_MAIN_ROOT}/.claude/workflow/project-config.json`: a worktree
  may not contain that file.

## Is there a ticket

Each session finds out for itself, once: the ID has the shape of a Jira key (`^[A-Z][A-Z0-9]+-\d+$`), and `getIssue`
finds it.

- It is no Jira key, or the ticket is not found: say so in one line and go on without Jira for the rest of the session.
- `getIssue` fails in another way: see `Failure policy`.

Jira is **active** in a session that found its ticket.

## Operations

Seven operations, each mapped to one MCP tool via `jira.tools`. An optional one may be missing there:

| Operation | Inputs |
|-----------|--------|
| `getProject` | `projectKey` (read-only project lookup) |
| `getIssue` | `key` |
| `listTransitions` | `key` |
| `transition` | `key`, `transitionId` |
| `addComment` | `key`, `body` |
| `createIssue` (optional) | `projectKey`, `issueType`, `summary`, `description` |
| `updateIssue` (optional) | `key`, `summary?`, `description?` |

- Pass `cloudId` / site on every call when configured.
- A `getIssue` error whose text contains "not found" or "404" means that there is no such ticket (see
  `Is there a ticket`). Every other error is a failure (see `Failure policy`).

## Tool loading

Tools are deferred and must be loaded before use. Before the first call, use
`ToolSearch` with query `select:<name1>,<name2>,...` listing the full names from `jira.tools` that
the skill needs and the config has. Do not search by keyword at runtime; the names were verified at init.

## Failure policy

On a failed call, show the error and ask the user: retry, or go on without this update. Never continue silently.

- The session's last message names each update left out, so that the user can make it by hand.
- Was it the `getIssue` of `Is there a ticket`? Then the rest of the session goes on without Jira.
- A failed `getIssue` or `listTransitions` during a move leaves out the move.

## Transition by name

1. `getIssue(key)`, right before the move. The ticket has the configured status (`jira.statuses`) already: do nothing.
2. `listTransitions(key)`; match the configured status name case-insensitively against the available transitions.
3. No match: list the available transitions, ask the user which one to use, and save the choice in `jira.statuses` of
   `{GIT_MAIN_ROOT}/.claude/workflow/project-config.json`. Where that write is refused (inside a worktree), use the
   choice in this session and show the user the line to change.
4. `transition(key, transitionId)`.

## Closing comment

The only comment on a ticket, posted when it is done. At most 60 words, for someone who watches the ticket and has not
followed the work:

- what was delivered: what changed for the user or the system, not what was typed
- whether every acceptance criterion holds; for a small ticket, the result of its checks instead
- one notable deviation, if any
- the pull request's link, if there is one

No phase label, file lists, commit ids, counts, spec text or secrets.

## Offers

`/wf-design` makes them. Each exists only when its tool is in `jira.tools`, and nothing is created or changed without a
yes. Neither gets a comment on the ticket.

**Create a ticket** (`createIssue`), when a design starts without an ID. Draft a one-line imperative title and a
description (problem, intended outcome, tier) from what the user said, and show both. On a yes, create it in
`jira.projectKey` with `jira.issueType`.

**Improve the ticket** (`updateIssue`), when the user has approved a design. Only if the ticket needs it: the title is
wrong, or the description is vague or doesn't match the approved scope. Never for a small ticket.

- Show the present and the proposed text side by side.
- Every requirement of the author stays, or the offer says which one goes and why.
- The description goes in this order: problem, intended outcome, scope and out of scope, acceptance notes, the spec's path.
- Change the title only when it is wrong or misleading, not for style.
