# Adopting it in a team

How to get from one person's trial to something the team uses, without asking everybody to change at once.

## Is it a fit?

**It fits** when changes need decisions, when people review what agents write, or when somebody asks half a year later why the code is
like this.

**It doesn't fit** throwaway prototypes, or work where you find out what you want by changing the code. Nobody has to use it for
everything: a change made without it does no harm to the tickets made with it.

The price is time before the first line of code, and tokens for the readers and reviewers. What you get for it is less rework, and reviews that are about
the design.

## Step by step

**1. One person, two or three tickets.** Follow the [quick start](quick-start.md) with real, medium tickets. Commit the guardrails only when
they have proved themselves, since they apply to everyone who uses the plugin in that repo.

**2. Show a pull request, not the process.** Let the team review one: the spec, one commit per chunk, and the short description. Open the
design's draft pull request for a ticket with a real choice in it, and ask for comments before the code exists. That is usually
the point where others see the use.

**3. Share the setup.** Add the plugin to the project, so that its settings are in the repo:

```bash
claude plugin marketplace add phiwer/claude-workflow --scope project
claude plugin install phiwer@phiwer --scope project
```

Commit `.claude/settings.json` with the other [shared files](#who-has-what). Run the guardrail commands in CI too.

**4. Let each person start with one ticket.** Together with somebody who has done it before, for the design at least. That is the part
that is new; the build mostly runs by itself.

**5. Look back after about five tickets.** Read the retrospectives and the ledger together. Which mistakes came back? Make checks of
them. Which designs felt heavy? Use a lower tier next time.

## Who has what

| Shared, committed | Yours, ignored by git |
|---|---|
| Specs and the token ledger in `docs/specs/` | `.claude/workflow/` with `project-config.json` |
| `.claude/guardrails.json` and `.claude/checks/` | `.claude/settings.local.json` |
| `AGENTS.md`, `CLAUDE.md`, `.claude/rules/` and `.claude/agents/` | |

`project-config.json` is not shared, so each person runs `/phiwer:wf-init` once per clone. Agree on the spec folder and the template, and
write them down in your `README`. The ledger has the git name of whoever ran each phase; tell the team, and agree that it is for
improving the process and not for comparing people.

## Working together

- **Comments on a design:** ask Claude for the draft pull request before you approve. When you run `/phiwer:wf-design <ticket>` again, it
  reads the comments with you.
- **Handing over:** push the branch. Somebody else runs `git fetch` and then the next command for the ticket, since the spec and the
  commits are all it needs. The command finds the branch and asks whether to go there. It never fetches by itself, so it
  doesn't see a branch, or newer commits on it, that were not fetched.
- **Several tickets at once:** turn on [worktrees](configuration.md#worktrees), one per ticket.
- **Squash merges:** fine once a ticket is closed, and so are rebase merges: the ticket stays closed, and its worktree counts as merged
  (with git 2.38 or later, and unless the merge had to solve a conflict). During the build, the commits say which chunks are
  done, so don't squash or reword them on the ticket's branch.
- **People who don't use it** commit as before. The commit gate looks only at commits that Claude makes, with the plugin installed.

## What people ask

**"Isn't this waterfall?"** A spec covers one ticket, not a project, and the part that you approve has at most 600 words for a medium one. You can
reopen it at any time.

**"I could have written it faster myself."** For a small change, yes. Use the small tier or no workflow at all. It pays off when the
change has to be understood by someone else, or by you in three months.

**"Who maintains all these specs?"** Nobody. A closed spec is history: it says what was built and why, and moves to the archive. The code is
the truth about today.

**"What if we stop using it?"** You keep Markdown files, a normal git history and a list of check commands. Uninstall the plugin, and
nothing else depends on it.
