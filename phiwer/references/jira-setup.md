# Jira setup

Read by `/wf-init` when the user wants Jira. It finds the MCP server, maps its tools, verifies the project and gives the
`jira` block for `project-config.json`. The schema of the block, the operations and how tools are loaded are in `jira.md`
next to this file (`Config schema`, `Operations`, `Tool loading`): read it first. Each question is an AskUserQuestion
call of its own.

**With an existing `jira` block**, offer its values first in every question, and verify again. Keep `statuses` and
`boardUrl` as they are unless the user changes them.

1. **Discover servers.** `ToolSearch` with the keywords `jira issue transition comment`. Group the results by their
   `mcp__<server>__` prefix and offer the servers found, plus "Other / not listed". If the chosen server has only
   `authenticate` and `complete_authentication` tools, run that flow and search again; if it fails, tell the user to
   authenticate with `/mcp` and retry. `mcpServer` is the prefix in the tool names, never what the user typed (a name with
   `.` or a space has `_` there).
2. **Details.** Ask, one call each: site URL, board URL (optional, informational), project key, issue type (default
   `Task`). Don't ask for the status names: they start as `In Progress` and `In Review`, and are corrected at the first
   move that finds another name (`Transition by name` in `jira.md`).
3. **Map operations to tools.** Five are required: `getProject`, `getIssue`, `listTransitions`, `transition` and
   `addComment`. Two are optional: `createIssue` and `updateIssue`.
   - Ask one question about the optional two: "Should `/wf-design` offer to create a missing ticket, and to improve a
     ticket's title or description? Nothing changes without your yes." Yes or no. When the existing block has them,
     recommend yes. On no, leave both out of `tools`, also when they were there.
   - Read the schemas of the shortlisted tools with `ToolSearch` `select:`, and map each operation that is wanted to
     exactly one tool, by its full name `mcp__<server>__<tool>`. Ask the user when several fit.
   - If calls need a `cloudId` and the server has a tool that finds it, call that and record the value.
   - A required operation has no tool: Jira can't be enabled. Say which one is missing, and offer the choices for a
     failure in step 4. An optional one has no tool: say which one, and go on without it.
4. **Verify.** Call `getProject` with the project key, and `cloudId` when it is set. Then check that the issue type
   exists, if the server can list issue types.
   - Success: `enabled: true`.
   - Failure: show the error and ask: retry, change the server, or save with `enabled: false`.

Then go back to `/wf-init`, which writes the block and, when Jira is enabled, the permission rule `mcp__<server>`.
