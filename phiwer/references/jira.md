# Jira integration reference

Shared by `/wf-init`, `/wf-design` and the close session that `factory close` starts. They read
this file only when
`jira.enabled` is true in `.claude/workflow/project-config.json` and the ticket's context `jira`
object has neither `noIssue` nor `disabled` set. Absent `jira` or `enabled: false` means the skill
behaves exactly as it did without Jira. Every Jira branch in a skill starts with that check.

Only the orchestrating session (design, close) calls Jira, posting comments from the verdicts
subagents report. Subagents (goldfish, critic, reviewer) never call Jira. Neither does the factory:
during a build nothing is posted, and the close session of `factory close` reports on the build
afterwards (`build-reported`).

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

Per-ticket Jira bookkeeping lives in the context file `{ROOT}/.claude/workflow/{TICKET}-context.json`
(`ROOT` is the session's repo root, the ticket's home) as one nested object. The spec stays the source
of truth for the design; this is only bookkeeping.

```json
"jira": { "commented": ["started","design-chosen","approved"], "skipped": ["<text of an update the user skipped>"],
          "disabled": false, "noIssue": false, "statuses": {"inReview": "Code Review"} }
```

- `commented`: milestone keys already posted. Check it before posting so a resumed session does
  not repost. See `Milestone keys`. Status transitions are idempotent by themselves (already in
  the target status: do nothing).
- `skipped`: updates the user chose to skip after a failure. The close session lists them; never cleared.
- `disabled`: the user chose "stop using Jira for this ticket"; later phases skip Jira.
- `noIssue`: the ticket has no Jira issue (user declined creation and gave a non-Jira ID); later
  phases skip Jira.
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
its text to `jira.skipped`) / stop using Jira for this ticket (set `jira.disabled`). Never
silently continue.

## Transition by name

1. `listTransitions(key)`; match the configured status name (`jira.statuses`, per-ticket override
   first) case-insensitively against the available transitions.
2. Issue already in that status: do nothing.
3. No match: list the available transitions, ask the user which one to use, and save the choice
   in `jira.statuses` of the context file (per-ticket) and, where allowed, in the config.
4. Otherwise `transition(key, transitionId)`.

## Comments

- The reader is someone watching the ticket, not the implementer. They need the progress and a
  little of how and why the work went the way it did: the problem, what was done or decided,
  and the outcome. Nothing else.
- **Keep it short.** Format: `<Phase>: <headline>` (one line), then at most 2-3 short lines or
  bullets, about 60 words in total. One sentence per point. No file lists, no function or
  config names unless the point is unintelligible without one, no commit shas, no test counts,
  no restating the spec, no process narration (which subagents ran, how many rounds).
  Phase label is `Design`, `Build` or `Close`.
- Say what changed for the user or the system and why it matters; not what was typed.
- Never paste the spec, never include secrets. The spec's path appears once, in `approved`
  (and that of a later version in `approved-v<n>`).
- A milestone with nothing to say is not posted.
- After posting, append the milestone key to `jira.commented`.

## Milestone keys

| Key | Posted by | Content |
|-----|-----------|---------|
| `started` | design | the problem in one sentence and the tier |
| `design-chosen` | design | the chosen approach in one or two sentences and the main alternative rejected, with why, once gates 3 and 4 are met |
| `design-round-<n>` | design | one line: what the review found that changed the design; `n` is a global counter across goldfish and critic rounds; posted only when the round changed the design, not for wording fixes or clean rounds |
| `approved` | design | that the design was agreed in the session, with `factory approve` and the build to follow; one line on the approach, the chunk titles as a short list, the spec's path |
| `approved-v<n>` | design | the same moment for version `n` of the spec, from version 2 on, since `approved` was posted for version 1: what the build found and what changed, in two or three lines, and the path of the new version |
| `description-updated-start` | design | one line: what changed in the title or description at ticket setup (`/wf-design` Step 2b) |
| `description-updated-approved` | design | one line: what changed in the title or description just before `approved` |
| `build-reported` | close | `Build:` label. Who approved the spec and when (from the approval file); the build's result, the number of chunks and attempts, and the review (from the build report), in two or three lines |
| `closed` | close | what was delivered, whether every criterion holds, and any notable deviation, in two or three lines; plus the `jira.skipped` list, one line each |

`jira.skipped` entries are listed one line each in the `closed` comment and in the chat.

## Refreshing an existing ticket

Uses `updateIssue`. When the ticket already exists and the session knows more than the ticket
says (scope clarified, design decided, wrong or vague title), the skill proposes a better title
and/or description.

- Show the current and proposed text side by side; update only after the user confirms.
- Keep the original author's content: restructure or append, never silently drop a requirement.
  If something is dropped, say what.
- Structure the description as: problem, intended outcome, scope / out of scope, acceptance
  notes, link to the spec's path.
- Change the title only when it is wrong or misleading, not for style.
- After an update, post a `description-updated-start` or `description-updated-approved` comment (whichever offer it was) saying what changed.
- Same failure policy as any call.
