# Configuration

Every setting of a project, and what to commit. For a first setup, follow the [quick start](quick-start.md).

## Setup

Run once per project:

```
/phiwer:wf-init
```

It looks at the project and asks at most six questions, each with the detected value first: the spec folder, the design doc
template, the roadmap file (when there is one), worktrees, [guardrails](guardrails.md), and `agy` (when it is installed).
Then it asks about [Jira](#jira). It writes only the settings that differ from the defaults, see [Config](#project-configjson).

Without asking, it adds `.claude/workflow/` to `.gitignore` if it is not ignored yet, and allows the plugin's skills in
`.claude/settings.local.json`. Its last message names both, what to commit, and what the project lacks, such as an
`AGENTS.md` with the build and test commands.

**Run it again** to see every setting with its value. "Keep everything" writes nothing; "Change something" asks only about what
you name.

## project-config.json

`.claude/workflow/project-config.json`:

```json
{
  "designTemplate": "frontend",
  "worktreesEnabled": true
}
```

`/wf-init` writes a key only when its value differs from the default, so the file can be just `{}`:

| Key | Default |
|---|---|
| `specDir` | `docs/specs` |
| `designTemplate` | `default` |
| `roadmapFile` | not set |
| `discoveryDir` | `docs/discovery` |
| `worktreesEnabled` | `false` |
| `jira` | not set, see [Jira](#jira) |
| `agy` | not set, see [A second model with agy](#a-second-model-with-agy) |

`roadmapFile` is optional and unset by default. Set it (e.g. `"roadmapFile": "ROADMAP.md"`)
only if the project keeps its tickets in a file rather than an issue tracker: `/wf-design` then
reads a ticket's entry from it, and `/wf-close` marks the ticket complete. `/wf-init` offers it
when it finds a `ROADMAP.md`, `BACKLOG.md` or `TODO.md`.

With [guardrails](guardrails.md), `specDir` and `roadmapFile` say only where these files are. What Claude may commit without a pass is
in `freePaths` of the committed `.claude/guardrails.json`, by default `docs/specs/**`. `/wf-init` fills it in a new file. When you
change one of the two later, change [`freePaths`](guardrails-reference.md#keys) by hand too.

`discoveryDir` is optional and defaults to `docs/discovery`: the folder where `/wf-discover`
keeps its discoveries, one subfolder per feature slug. `/wf-design` reads a discovery from there
when a ticket's description or roadmap entry references it. `/wf-init` does not ask about it;
set it by hand (`"discoveryDir": "docs/ideas"`) to use another folder.

## What to commit vs. ignore

- **Commit** `.gitignore`, `.claude/guardrails.json` and `.claude/checks/`, and your [project agents](#project-agents) if you have any. The whole team then gets the same checks and specialists.
- **Ignore** `.claude/workflow/` — it holds machine-local config (`project-config.json`) and temporary files of open tickets, such as reports, that should not be shared. Add this to your project's `.gitignore`:

  ```gitignore
  .claude/workflow/
  ```

  Because `project-config.json` is ignored, each fresh clone needs one run of `/phiwer:wf-init`, or the small JSON written by hand (see [Config](#project-configjson)). `.claude/settings.local.json` is for your clone only too.

## Project agents

The plugin's agents read `CLAUDE.md` and the project's rules by themselves, so most projects need no agents of their own.
One is worth writing when a part of the project needs knowledge that is not in the code or the rules, such as a
domain expert or a security reviewer who knows your threat model. Put it in `.claude/agents/<name>.md` and say in its
`description` what it covers: `/wf-design` can then use it for research or as a lens critic. `/wf-init` neither writes nor
changes these files.

## Worktrees

With `worktreesEnabled: true`, `/wf-design` enters a native worktree (`EnterWorktree`) for the
ticket before creating the doc, so the doc is born on the feature branch; `/wf-build` and
`/wf-close` find the doc in whichever worktree has the newest commits of the ticket, and enter that one. So several
tickets can be in flight at once. `/wf-close` offers to remove the worktree.

## Jira

Optional. `/wf-init` asks whether to use Jira and, on yes, finds the Jira MCP server your project uses,
asks for the site URL, project key and issue type, maps each operation to one of the server's
tools, asks whether you want the two offers below, and verifies the project with a read-only
lookup. Nothing is enabled until that check passes. The result is a `jira` block in `project-config.json`:

```json
"jira": {
  "enabled": true,
  "mcpServer": "atlassian",
  "siteUrl": "https://example.atlassian.net",
  "projectKey": "TRA",
  "issueType": "Task",
  "statuses": { "inProgress": "In Progress", "inReview": "In Review" },
  "tools": { "getProject": "mcp__atlassian__...", "getIssue": "...", "listTransitions": "...",
             "transition": "...", "addComment": "...", "createIssue": "...", "updateIssue": "..." }
}
```

`cloudId` and `boardUrl` are optional, and so are the tools `createIssue` and `updateIssue`: without one, its offer is
not made. `statuses` maps the two workflow states to your Jira status names (for example
`"inReview": "Code Review"`); on a mismatch the skill asks once and saves the answer there.
When you run `/wf-init` again, it offers the present values first and keeps `statuses` and `boardUrl`. It removes the
block only after you confirm. `/wf-init` also adds an `mcp__<server>` allow rule to
`.claude/settings.local.json` so the Jira tools do not prompt on every call. With `jira` absent
or `enabled: false`, every skill behaves as before.

The flow, with the Jira key as the ticket ID:

| Phase | In Jira |
|---|---|
| `/wf-design` | Reads the ticket, shows its title and moves it to In Progress. Without an ID, it offers to create a ticket. After your approval, it offers a better title or description if the ticket needs one. |
| `/wf-build` | Nothing. |
| `/wf-close` | Posts the only comment: what was delivered, whether the criteria hold, and the pull request. Then moves the ticket to In Review, unless you chose not to open a pull request yet. |

The comment has at most 60 words, for people who watch the ticket. Nothing is created or changed without your yes.
A small ticket gets its comment and its move to In Review from `/wf-design`, since no `/wf-close` runs for it.

Each session looks for the ticket itself. If the ID is no Jira key, or Jira has no such ticket, it says so in one line
and goes on without Jira. When a call fails, the skill shows the error and asks whether to retry or to go on without
that update; its last message names what was left out. Only the session itself calls Jira; subagents never do. The
shared rules live in `phiwer/references/jira.md`.

## A second model with agy

Optional, and off unless you turn it on. Read-only roles can run on Google's Antigravity CLI (`agy`), for
example to have a second model review next to Claude. Add to `.claude/workflow/project-config.json`, which is
yours alone and not committed:

```json
"agy": {
  "roles": {"code-reviewer": "alongside", "critic": "alongside"}
}
```

| Key | Meaning |
|---|---|
| `roles` | `code-reviewer`, `critic`, `goldfish` or `researcher`, each `alongside` (both models) or `instead` (only `agy`, with Claude as the fallback) |
| `model`, `effort` | Optional, passed to `agy`. `agy models` lists the models. |

Sign in once by starting `agy`. It runs in a temporary checkout with file writes and commands denied. If it
fails, Claude's review goes on without it. It sends code and specs to Google, so check that your
organization allows that. Remove the block to turn it off.

## Token ledger

Each session (design, build, close, and any resumed `-s2`, `-s3` sessions) records its token
usage — main session **plus every subagent it spawned** — as a row in `{specDir}/token-ledger/{TICKET}.csv`. Next to that `scope=phase` row, the ledger gets one
`main` row per model and effort the session ran on and one `subagent` row per agent type,
model and effort (dispatch count, outcomes, tokens by type), so models can be compared per
role. The outcomes of the critic are its findings, added up over its dispatches, such as `Blocker:1;Major:3`. Each row names the
version of the plugin that ran in `plugin_version`; rows from before 7.11.0 leave it empty. `/wf-close` shows the sum of all phases, and writes no row for it.
The ledger is one file per ticket; read it all by globbing the directory. Versions before 2.10 kept a
single `{specDir}/TOKEN_LEDGER.csv`, which is no longer written; convert it with
`record-token-usage.py --mode split --ledger {specDir}/TOKEN_LEDGER.csv --ledger-dir
{specDir}/token-ledger` and delete it. Commit the ledger: it is the only durable, cross-feature record
of what each ticket cost and who ran it. Best-effort: if the helper
(`scripts/record-token-usage.py`) is missing, the session proceeds without recording.

**The last steps of a phase** come after its record, since the commit has to hold the row. The next record, of any ticket, adds
them as a row `<phase>-tail`: a build adds the end of the design, and the next ticket adds the end of a close.

- **A pull request can hold ledger rows of another ticket.** The skills commit every ledger that the record names.
- **The end of a close stays uncounted** until someone records on the same machine, on a branch that has the merged ledger, while
  Claude Code still has the transcript.
- **`/wf-discover` adds no tails,** because it commits nothing.

**Each response counts once,** also when a session runs several phases or tickets. Every row names its `session` and, in
`counted_until`, the time of the last response that it counted; the next record of that session starts there. The script looks
this up in the ledgers of every worktree and of all local and remote-tracking branches. So session ids are in git. Run
`/clear` between two tickets, or work near the border can count for the wrong one.

**A merge conflict in a ledger** is possible when two branches add rows to the same file. Keep the rows of both sides, and a row that
stands in both only once.

**To add up ledgers yourself,** sum `phase_total`. Ledgers from before 7.13.0 can also have rows with the phase
`ALL_PHASES_TOTAL`, which repeat the sum of the others: leave those out.

A small ticket is recorded only if you want it: with the review that `/wf-design` offers for it, or when you ask. Its phase
is `small`.

Before 5.1.0 every phase counted the whole session again, so older ledgers are too high for tickets
whose phases shared a session.
