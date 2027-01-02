# The phases in detail

What each command does, in order. For a first ticket, the [quick start](quick-start.md) is the better page.

## The model of each phase

You don't have to pick it. From the moment you type a phase command, the session's requests go to the phase's model:

| Command | Model |
|---|---|
| `/wf-discover`, `/wf-design` | Opus |
| `/wf-build`, `/wf-close` | Sonnet |

- It lasts **until `/clear`** or the next phase command, so other work in between runs on that model too. A resumed session
  keeps it. The status line names it, such as `wf-build: sonnet`.
- **`/model` wins.** Pick a model after the phase command and it is used instead. A model that you picked before the command
  is replaced, unless it is of the same family: `opus[1m]` stays when you design.
- Subagents are not touched: each of the plugin's agents names its own model. Your session's model setting stays as it was,
  so a subagent of your own that names none gets that one.
- Only a command that you type does this, not a skill that Claude starts by itself.
- The model is told which one it is, so a `Co-Authored-By` line names it, by family only: `Claude Sonnet`.
- **To turn it off,** set "Pick the model of each workflow phase" to off in `/config`. Installing the plugin asks it;
  it is on by default.

A skill cannot do this, since a `model:` in it holds for one turn only, so the plugin does it with a
[mod](../../phiwer/hooks/register.ts). It is tried on Claude Code 2.1.354 and 2.1.358. If the status line shows nothing after
a phase command, the mod does not run there: start the session with `claude --model opus` or `claude --model sonnet` instead.

## wf-discover

Optional, before design. Explores a fuzzy idea with you and turns it into dated, shareable artifacts: a discovery doc readable by product people and engineers, diagrams drawn by a **diagrammer** (Mermaid or Graphviz, rendered to SVG and PNG), a comprehension test by an **outsider** (a fresh subagent playing a product manager), and proposed tasks for `/wf-design`. See [Discovery](discovery.md).

## wf-design

The **Elephant**: proposes a plan in one question (the tier, small / medium / large, the branch and the readers), creates the spec (design doc) early and keeps it current, asks you where the new behaviour should live, has the change drawn in C4 diagrams, argues the design with you toward seven gates, dispatches **researchers**, has the doc read by a **goldfish** (a fresh subagent that knows only the doc) and, in parallel, a **critic** (always for large tier, optional for medium; for large also up to two opt-in lens critics, e.g. security or data, when the design has those risks), with a second round only over what the first one changed (for medium, the critic joins it only when it first found a Blocker or at least two Majors), says when the second round is no better than the first, and can have a new goldfish do one last read of what nobody read, gets your approval, which also covers the implementer's model, commits the design, and asks whether to push it and open a draft pull request that shows the C4 diagrams.

## wf-build

Start it after `/clear` or in a new session. Resumes from the doc and the commits, asks about the design's draft pull request if none is open, dispatches one fresh **implementer** per chunk (at medium effort, Sonnet by default and Opus for a large or subtle ticket; the doc's `implementer` and `implementer_effort` keys override it), which checks and commits its chunk (when [guardrails](guardrails.md) are configured, only after they pass, with bounded retries), makes sure that each chunk is one commit, handles STOPPED escalations with you, then runs a capped rule-compliance review (**code-reviewer**), whose Blocker and Major findings a fresh implementer fixes. For Minor findings it asks you once, after the first pass: accept them (recommended), or have the ones you select fixed in the same go. Accepted ones are recorded in the spec under Accepted gaps, and the close does not raise them again. Before that review it merges `main` into the branch. If all is clean and the build was short, it closes the ticket. After a long one, where the session built more than two chunks or a review fix, it ends with the `/wf-close` command for a new session instead, unless you say to close: that is cheaper.

## wf-close

Runs by itself after a short clean build; the command is there for after a long one, and for when it did not run. Verifies against the doc, fills in As-built, sets `status: built`, writes a short retrospective into the doc, feeds lessons into CLAUDE.md / `.claude/rules`, records token totals, and offers to push and open a pull request, or to update the one from the design.

## Tiers

| Tier | Typical | Ceremony |
|---|---|---|
| Small | Clear bug fix, config change, local refactor | No doc; state the files and proceed. Before the commit, each thing that the ticket asks for is listed as done, or as left out with the reason; the list goes into the commit message, and the roadmap is ticked only when you agree to what is left out. Guardrails and the pull request still apply. One code review is offered when more than two files change (tests not counted) or a risky path is touched |
| Medium | A feature within one module, an internal interface change | Doc, goldfish, critic optional |
| Large | Public/cross-team APIs, migrations, security or money paths | Doc, goldfish, critic plus optional lens critics, higher implementer effort optional |

Size by risk and blast radius, not lines of code. A tier in the roadmap is a proposal: a ticket that names more than three
things to do, or changes more than four files, is proposed as medium or as two tickets. Tests, documentation of the
change, the version and the roadmap do not count. The readers of a design work in parallel, in
one round. A second one runs only if the fixes change what gets built, and there is no third: what is still open
then goes to you. You are told when the second round found no fewer problems than the first: a split is recommended when
the critics did not improve, and a last read when only the goldfish did not. In that last read, one new goldfish reads the
parts that nobody has read since they were fixed. It checks that they are clear, not that they are right.

## Models

The skills do not set a model: Claude Code would apply it to one turn only, so the session's model decides.
The agents set their own, which holds for their whole run:

| Agent | Model |
|---|---|
| `phiwer:implementer` | At medium effort, Sonnet by default and Opus for a large or subtle ticket, unless the spec has `implementer` or `implementer_effort` |
| `phiwer:code-reviewer` | Opus at medium effort |
| `phiwer:critic` | Opus |
| `phiwer:researcher`, `phiwer:goldfish`, `phiwer:diagrammer`, `phiwer:outsider` | Sonnet |
