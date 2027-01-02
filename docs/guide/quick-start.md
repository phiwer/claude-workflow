# Quick start

From nothing to a first ticket that is designed, built and closed. Steps 1 and 2 are done once; after that, each ticket is
steps 3 to 5.

## Before you start

| You need | For |
|---|---|
| Claude Code 2.1.295 or later, and a git repository with at least one commit | Everything |
| `python3` on your `PATH` | The plugin's scripts and its hook. **Without it, Claude's git commands are refused, in every repo.** Nothing has to be installed with pip. |
| `gh`, signed in (optional) | Opening pull requests on GitHub. Without it, you get the text and open them yourself. |
| `mmdc` from `@mermaid-js/mermaid-cli` (optional) | Checking diagrams by rendering them, and making the pictures of a [discovery](discovery.md) |

It also helps a lot to have an `AGENTS.md` or `CLAUDE.md` that names your build and test commands, since every subagent reads
it. A few lines are enough:

```markdown
# Project rules

- Build: `npm run build`
- Test: `npm test`
- Lint: `npm run lint`
```

With `AGENTS.md`, start `CLAUDE.md` with the line `@AGENTS.md`.

## 1. Install the plugin

In Claude Code:

```
/plugin marketplace add phiwer/claude-workflow
/plugin install phiwer@phiwer
/reload-plugins
```

## 2. Set up the project

```
/phiwer:wf-init
```

It asks a few questions, one at a time, with the recommended answer first. For a first try, take the recommended answers and:

- **Worktrees:** no. Turn them on when you want several tickets in work at once.
- **Guardrails:** yes, if the commands that it proposes are the ones you run yourself. They are what stops broken code from being
  committed; see [Guardrails](guardrails.md). Run each command once by hand first: a check that fails today fails every build.
- **Jira:** no. You can add it later by running `/phiwer:wf-init` again.

Then commit the files that its last message names. **Guardrails work only once `.claude/guardrails.json` is committed.**

## 3. Design

Pick a real ticket that needs a decision or two but stays within one module: a new filter, an extra endpoint, a new
validation. A typo shows you nothing of the workflow, and a migration is too much for a first try.

Start a new session and describe the change. The ID is letters, a dash and a number.
Take it from your tracker, or make one up, such as `DEMO-1`.

```
/phiwer:wf-design DEMO-1 Let support staff filter the order list by status, and keep the filter in the URL
```

The command puts the session on Opus, and `/wf-build` later on Sonnet
([the model of each phase](phases.md#the-model-of-each-phase)).

Say what should be different afterwards and for whom. Leave the solution open unless you have a reason not to. You can attach
images.

What you are asked:

1. **The plan,** in one question: the tier (small, medium or large), the branch, and who reads the design. Claude proposes it, and you
   can change a part. A small change is made right away in this session, without a design doc or steps 3 to 6.
2. **Questions about the problem:** edges, failures, existing data, and what "done" means.
3. **Where the new behaviour should live:** extend what exists, or add something new.
4. **What the readers found.** Fresh subagents read the doc without knowing your conversation. You decide on what they report.
5. **Your approval.** Read the first four sections: Intent, Decision, Acceptance criteria and Scope. The rest is for the builder.
   Claude also names the model that will build it; choose "Change something first" for another one.
6. **Whether to push** and open a draft pull request for the design. "Not now" is fine.

The result is a committed spec in `docs/specs/demo/`. This is where your time goes, and where it is best spent: a mistake costs a
sentence now and a rebuild later.

## 4. Build

Type `/clear`, or start a new session. The spec has all that the build needs, and the design conversation would only make it more expensive.

```
/phiwer:wf-build DEMO-1
```

Each chunk of the spec is built by a fresh implementer, which writes the tests, runs the checks and makes one commit. You can leave it
alone; it asks when it needs you. That happens when the plan turns out to be wrong, when a check still fails after three runs, or when a
protected file has to change. At the end, a reviewer compares the result with the spec and your rules.

## 5. Close

After a short clean build, the ticket is closed by itself. After a long one (more than two chunks in the session, or a review fix), the
build names the command instead: start a new session, which is cheaper, and run `/phiwer:wf-close DEMO-1`. Or tell the build to close.

The close checks each acceptance criterion, asks you about those that only a person can
check, writes into the spec what was built differently, and asks whether to push and open the pull request.

If it stopped before the close was done, run `/phiwer:wf-close DEMO-1`.

## What you have now

- One commit per chunk, each checked before it was made.
- A spec in `docs/specs/archive/demo/` that says what was built, why, and which alternatives lost.
- A pull request with a short description, if you wanted one.
- What the ticket cost, in `docs/specs/token-ledger/DEMO-1.csv`.

## When something stops

| What you see | What to do |
|---|---|
| A session was closed or got too long | Start a new one and run the same command with the same ticket. It goes on from the spec and the commits. |
| You don't know where a ticket stands | Run `/phiwer:wf-build <ticket>`. If there is nothing to build, it says so and names the next step. |
| The implementer `STOPPED` | It found something that the spec does not settle. Answer the question; the answer goes into the spec, and a new implementer goes on. |
| A commit is refused | Files changed after the checks passed, the checks did not run, the commit leaves out a file that passed, or the command has another form than the gate reads. The message says what to do, and Claude mostly does it by itself. See [the commit gate](guardrails.md#the-commit-gate). |
| Every git command is refused | `python3` or the plugin's script is missing, often after an update in a running session. Restart the session. |
| `/phiwer:wf-design` says that specs are ignored | A git ignore rule covers the spec folder. Remove the line that it shows. |
| The approved design turns out wrong | Run `/phiwer:wf-design <ticket>` again. It offers to reopen the design, and keeps the chunks that are done. |

## Next

- [Working effectively](working-effectively.md): the habits that save the most time and tokens.
- [Guardrails](guardrails.md): choose checks that catch your project's mistakes.
- [Adopting it in a team](team-adoption.md): from your own trial to a shared setup.
