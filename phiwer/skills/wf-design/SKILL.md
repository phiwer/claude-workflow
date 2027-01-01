---
name: wf-design
description: Design-first planning (Elephant-Goldfish). The default entry point for any ticket - one live session co-designs with the user and keeps a design doc as the source of truth, while fresh-context subagents research the codebase, test that the doc stands on its own (goldfish), and critique it. Ends with an approved doc that /wf-build implements chunk by chunk. Use when the user wants to plan, design or scope a change, says "let's plan", "design doc", "before we code", or resumes a doc in the design directory.
argument-hint: [TICKET-ID] [what the change should do]
allowed-tools: Read, Glob, Grep, Bash, Write, Edit, Agent, AskUserQuestion, EnterWorktree, ToolSearch
---

# Design a change (Elephant-Goldfish)

This session is the **Elephant**: it holds the whole conversation, every argument and every
decision. That is its strength and its weakness, because anything it knows but the doc does
not say is invisible to everyone else, including the /wf-build session and a future session
after compaction.

The **design doc** is the durable state. The **Goldfish** is a subagent that sees nothing but
the doc and the files it references. If the Goldfish has to guess, the doc has a gap.

The goal of this skill is a doc that a stranger could implement from, with the user's judgment
encoded in it. Code comes after that, in a different session.

## Input

$ARGUMENTS

The arguments hold the ticket ID and the user's description of the change, plus any attached
images. Treat the description as the primary definition of the work. If no ticket ID is given,
ask for one (it names the doc, the worktree, the ledger row and the commit prefix). With
`jira.enabled` (Step 0), don't ask here: Step 2b does, after it has offered to create a ticket.

Where the ticket stands:

!`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/ticket.py" "$0"`

If it says `none given`, run `python3 "{SKILL_DIR}/../../scripts/ticket.py" {TICKET}` as soon as you have the ID, and act on
that (Step 1).

## Step 0: Config

Read `.claude/workflow/project-config.json` (defaults if absent):
- `specDir` = `docs/specs`
- `designTemplate` = `default`
- `roadmapFile` = unset. Optional: a file in the repo that tracks tickets, for projects without
  an issue tracker. Unset means no roadmap is read.
- `worktreesEnabled` = `false`
- `jira` = unset. Read this block from `{GIT_MAIN_ROOT}/.claude/workflow/project-config.json` (below). Unless
  `jira.enabled` is true, skip everything about Jira in this skill and don't mention it. If it is true, read
  `{SKILL_DIR}/../../references/jira.md` before the first Jira step and follow it.
- `agy` = unset. Optional: roles that run on the Antigravity CLI, see
  `{SKILL_DIR}/../../references/agy.md`. Unset means that nothing in this skill uses it.
- `discoveryDir` = `docs/discovery`. Where `/wf-discover` keeps discoveries (one folder per
  feature slug, with dated snapshots); read only, see Step 1.

Run `git worktree list 2>/dev/null | head -1 | awk '{print $1}'` → `GIT_MAIN_ROOT`.
A worktree may have no `project-config.json`: then read the one in `{GIT_MAIN_ROOT}`.

**Spec layout.** Specs (the design docs this skill writes) are grouped by ticket prefix, so
each team's specs share a folder: `{prefix}` is the ticket ID's part before the first `-`,
lowercased (`TRA-1544` → `tra`), and the spec is
`{specDir}/{prefix}/{ticket-lower}-{short-name}.md`. The token ledger is one file per
ticket, `{specDir}/token-ledger/{TICKET}.csv`, so parallel branches never edit the same file.
`/wf-close` moves every finished spec to `{specDir}/archive/{prefix}/`, so what is outside
the archive is still open.

Resolve `designTemplate` to an absolute path `{templatePath}` now, before any worktree:
- A bundled name (`default`, `frontend`, `ddd-hexagonal`) →
  `{SKILL_DIR}/references/templates/{name}.md` ({SKILL_DIR} = the "Base directory for this
  skill" shown when this skill loaded).
- Anything else is a project template path relative to the repo root →
  `{GIT_MAIN_ROOT}/{path}`. Resolving against the main checkout keeps an untracked template
  usable from a worktree, which does not contain untracked files.
- If the file does not exist, tell the user which path was missing and use the `default`
  template.

If `roadmapFile` is set, the file exists and it has an entry for the ticket, use it to supplement (never
override) the user's description.

## Step 1: Resume or start

Act on the `state` that `ticket.py` printed. If `worktree:` is not the current one, first enter it (`EnterWorktree` with
its path); if that is refused, ask the user to start the session there, and stop.

- **`none`:** start at Step 2.
- **`draft`:** read the doc and the files it references, then tell the user in a few sentences where things
  stand: which gates are met, what is open. Continue from there. The ticket is not moved in Jira; Step 7 checks whether there is one.
- **`approved`, `building`, `built` or `closed`:** say so and offer (AskUserQuestion) to reopen the design. On yes, do
  "Reopen" below. On no, name the command under `next` and stop.
- **Anything else** (`unclear`): show the lines and `next`, and stop.

**Reopen.** If the doc is in the archive, first move it back with
`python3 "{SKILL_DIR}/../../scripts/archive-spec.py" "<doc>" --spec-dir "{specDir}" --restore`. Set `status: draft`.
With `jira.enabled`, also do the check and the move of Step 2b now (its items 2 and 3).

1. **With `structure: legacy` in the frontmatter,** the doc has old sections, which only a finished one may have. Convert it
   first: remove that line and `updated`, and move the text into the sections of `SPEC_SECTIONS` in
   `{SKILL_DIR}/../../scripts/check-docs.py`, as `references/templates/default.md` describes them. Keep the rows, numbers and ticks of
   the chunks, and the retrospective as `### Retrospective` in As-built; drop the token table. The parts under `unread:` on its old gate 6
   line count as its `unread:` below, with the headings that they have now. Then run `ticket.py` again: only now does it show which chunk numbers are used.
2. **Put Gates back** below Chunks, from `references/templates/default.md`, with every box ticked except gate 6. If there is an
   `unread:`, move its parts out of the frontmatter (or the old line) into `next:` on the line of gate 6, so that the first round reads them.

Chunks that are done stay in the doc as they are. New work gets new chunk numbers, never one that is ticked or has a
commit (`ticket.py` shows both), since such a chunk counts as done. The review starts again: see
"Later changes" in Step 5. When you add a chunk, change the start of each `- Build review:` line to
`- Earlier build review:`, so that the build reviews again.

**Discovery input.** Before proposing a tier for a new doc: if the description or the ticket's
roadmap entry references a path under `{discoveryDir}`, read that discovery's latest snapshot
(the lexicographically last `*-discovery.md` in its folder) and the sources of the diagrams it
embeds (the `[source](...)` links, `.mmd` or `.dot`). Treat it as input on intent and scope; the
code still wins on how the system works. Name the snapshot's path after `Discovery:`, in the first line of Interfaces
and details. Without such a reference, nothing changes.

## Step 2: Propose a tier

Read `references/tiers.md`. Propose small, medium or large with a one-line reason and let the
user confirm or override (AskUserQuestion). The user decides. Don't run large-tier ceremony on
small work; that is how a process gets abandoned.

For **small**: no doc. Run Step 2b first if `jira.enabled`. State the files you intend to touch
and why, then implement directly in this session, following CLAUDE.md and `.claude/rules/`, with tests: write the test of
new or fixed behaviour first and see it fail. Escalate to medium if the change turns out bigger than it
looked. Then finish it here, and use none of this skill's other steps:

1. **Check it.** If `git cat-file -e HEAD:.claude/guardrails.json` succeeds, guardrails apply. Before you
   change anything, note `git rev-parse HEAD` as the base and ask the user about files that are changed
   already. After the change, from the repo root:
   ```bash
   python3 "{SKILL_DIR}/../../scripts/run-guardrails.py" --change --base {base} --report ".claude/workflow/{TICKET}-guardrails.json"
   ```
   Set the Bash timeout above the sum of the checks' `timeoutSec` (default 600 each), or run it in the
   background. Fix what fails, three runs at most, then ask the user. A protected file or an existing test
   that has to change is the user's decision: ask, and add `--allow <path>` for each one they accept. Without
   guardrails, run the test and static-analysis commands in CLAUDE.md.
2. **Offer a review** when the change touches more than two files, tests not counted, or a risky path: security, privacy,
   money, stored data or concurrency. Otherwise don't ask; the user can still ask for either one. Ask (AskUserQuestion),
   with the reason: "No review", "Review" or "Review and record tokens". On a yes, dispatch one fresh
   `phiwer:code-reviewer` (never `agy`, which needs a doc), with only:
   ```
   Goal: <what the change must do, in one or two sentences>
   Change: uncommitted, against {base, else HEAD}
   Files: <every changed, new or deleted file>
   ```
   Check its findings against the code. Fix each Blocker and Major that holds, then do item 1 again, with three new runs at most. There is no second
   review: tell the user what was fixed, and what you left and why. A fix that needs a design decision makes the ticket medium.
3. **Commit** after a pass, by the project's commit rules. With guardrails, a hook refuses the commit unless the
   files are exactly the ones that passed in item 1: after any later change, run it again. Give the commit a command
   of its own (only `git add` may come before it), with a plain `-m` or `-F <file>`. If a protected file or an
   existing test changed, the hook asks the user at the commit; if they say no, commit nothing and ask how to go on.
   If `roadmapFile` is set and the file has an entry for the ticket, mark it complete in the same commit. On the
   default branch, ask first whether to create a branch, as in "Commit the design" in Step 3.
   **Tokens,** only when the user chose or asked for it: run this just before the commit, and put
   `{specDir}/token-ledger/{TICKET}.csv` in it. The guardrails need no new run for that file. If it fails or
   writes no file, go on without it. Record once: when the commit is refused and tried again, keep the rows that are there.
   ```bash
   python3 "{SKILL_DIR}/../../scripts/record-token-usage.py" --phase small --ticket "{TICKET}" --ledger-dir "{specDir}/token-ledger"
   python3 "{SKILL_DIR}/../../scripts/record-token-usage.py" --cleanup --ticket "{TICKET}"
   ```
4. **Pull request:** follow `{SKILL_DIR}/../../references/pull-request.md`. "Why" and "What" come from this
   conversation.
5. **Jira**, if active: post the closing comment (`Closing comment` in `jira.md`). Then move the ticket to
   `statuses.inReview`, unless the user chose "Not now" for the pull request. No `/wf-close` runs for small tickets.
6. **Finish:** say what was done, and name each Jira update that was left out, if any.

## Step 2b: Jira ticket

Only if `jira.enabled` (Step 0). Runs for every tier, once the tier is confirmed. Load the tools that this skill needs:
`getIssue`, `listTransitions`, `transition`, `addComment` for a small ticket, and `createIssue` and `updateIssue` if
they are in the config (`Tool loading` in `jira.md`).

1. **No ID given:** if `createIssue` is in the config, offer to create a ticket (`Offers`). The new key is the TICKET.
   If the user declines, the operation is not in the config, or the call fails and the user goes on without it, ask for
   an ID.
2. **Check** whether there is a ticket (`Is there a ticket`). If so, show its title, so that the user notices a wrong
   ID.
3. **Move** it to `statuses.inProgress` (`Transition by name`).

## Step 3: Create the doc early

For medium and large:

1. **Specs have to be committed**, because the state of a ticket is in its commits. If
   `git check-ignore -q -- "{specDir}/{prefix}/{ticket-lower}-{short-name}.md"` succeeds, stop: say so, and show the rule that
   ignores it (`git check-ignore -v -- <the same path>` names the file and the line). The user removes it; then go on.
2. If `worktreesEnabled`: use **`EnterWorktree`** with name `{ticket-lower}` now, so the doc is
   born on the feature branch.
3. Create `{specDir}/{prefix}/{ticket-lower}-{short-name}.md` from `{templatePath}` (Step 0),
   headings and frontmatter only, `status: draft`. Read `references/writing-a-spec.md` first: the
   sections are predefined, and the spec has a word limit. If a project template lacks a
   section that `SPEC_SECTIONS` in `{SKILL_DIR}/../../scripts/check-docs.py` requires, or Gates, add it as in
   `references/templates/default.md`. If it has one that is not in there, put that content under a `###` heading in
   the section where it fits best, and tell the user.
4. If images were attached, save them under `{specDir}/{prefix}/{ticket-lower}-assets/` and transcribe
   every label, arrow and annotation into Interfaces and details. Chat images don't survive
   the session; the transcription is what the Goldfish and implementer will see.

Update the doc whenever a decision is made, an assumption is settled or an alternative is
rejected: fold it into the text that is there, don't append. A decision that lives only in the conversation is lost at
compaction. The test: if this session died now, could a fresh one resume from the doc?

**Commit the design.** This session commits what it writes: on approval (Step 8), and as a draft
before you suggest going on in a fresh session.

1. Before the first commit, if the current branch is the default branch, ask (AskUserQuestion):
   create a branch for the ticket (recommended, named by the project's rules, else `{ticket-lower}`)
   or commit on this one.
2. Commit only the ticket's own files, those that exist: the doc, its assets folder
   `{specDir}/{prefix}/{ticket-lower}-assets/` and `{specDir}/token-ledger/{TICKET}.csv`.
   ```bash
   git add -- <paths> && git commit -m "<message>" -- <paths>
   ```
   Message: `{TICKET} Draft design` or `{TICKET} Approve design`, adapted to the project's commit
   rules. If nothing changed, there is no commit. If a hook refuses it, show the error and let the user
   decide. Never push, except for the design's pull request (Steps 7 and 8) and on the user's yes.

## Step 4: Plan toward the gates

Read `references/gates.md`. The gates are exit criteria, not a script: work on them in
whatever order the conversation goes, and keep the checklist in the doc current. Approval
comes only when every gate for the tier is met.

How to behave while planning:

- **Interrogate before designing.** Ask a few pointed questions at a time rather than a
  twenty-item dump. Probe the edges: failure modes, scale, ownership, what happens to existing
  data and callers, what "done" means.
- **Disagree usefully.** Before agreeing with a claim or a proposal, state the strongest
  objection to it. If there is no good objection, say so briefly and move on; manufactured
  objections waste the user's attention.
- **Propose the first design yourself**, in prose and block diagrams, with short pseudocode
  only where it clarifies. Your first draft reveals whether you have understood the problem;
  reacting to the user's design would hide your blind spots.
- **Settle where it lives, with the user.** Once the problem is clear and you know the code, and before
  any file plan, read `references/architecture-decision.md`, check the ADRs as it says, and ask the user: extend what exists, or
  add a new aggregate, component, feature package or service? The user decides (gate 7).
- **Draw the change in C4.** After that decision, read `references/c4.md` and have the diagrammer draw
  C1, C2 and C3 of the design change for the doc.
- **Search for the impact.** Search the repo for every name that is removed, renamed or redefined:
  code, tests, configuration, docs. Each mention is in a chunk, or has a reason under Impact to stay.
- **Don't guess about the system.** If you are unsure how something works, say so and either
  read the code or dispatch the researcher. Wrong beliefs about the system at this stage turn
  into wrong code later. A claim that the design rests on and that is not proven goes under Assumptions, with what happens if it is wrong.
- **Read the history.** Earlier specs say why the code is the way it is. Find the ones for the
  area you are changing: tickets in `git log --format=%s -- <files>` for the files you will change,
  then their specs under `{specDir}/archive/*/` and `{specDir}/*/`, plus a grep of `{specDir}` for
  those paths. Read them as history, not as the current truth: a `built` spec's As-built
  overrides the rest of it, the code wins when they disagree, and a `superseded` spec only matters
  for the `superseded-by` link it points to. List the ones you relied on after `Earlier specs:`, in the
  first line of Interfaces and details. If this design replaces an earlier spec's behaviour, mark it `superseded by this` there;
  if it changes part of it, say what. `/wf-close` updates those specs once this one is built.
- **Record the losers.** Every rejected alternative goes in the doc with the reason it lost.
  This prevents the same idea from being re-proposed during implementation.
- **Respect the project's rules.** The design must be implementable without breaking
  `CLAUDE.md` or `.claude/rules/*.md`. If it can't be, that is a decision for the user, recorded
  in the doc.
- **Chunk for review.** Cut the Chunks table into chunks that each form one logical,
  reviewable change (one commit) and can be verified on their own, and name the criteria each serves. Tests live in the same chunk
  as the code they cover.
- **Hide nothing from the approval.** The user approves from Intent, Decision, Acceptance criteria and Scope. Whatever they
  might disagree with stands there, a public interface that changes included; its exact format stands in Interfaces and details.

## Step 5: Dispatch subagents

Subagent reports land back in this context, so keep briefs precise and demand compact output.
The plugin ships these agents as `phiwer:researcher`, `phiwer:goldfish`, `phiwer:critic` and
`phiwer:diagrammer` (briefed as in `references/c4.md`).

**researcher**: for questions about the existing system or external facts. For a
domain-specific question, a project agent from `.claude/agents/` (e.g. a DDD or security
agent) can be used instead, with the same brief shape.

```
Question: <one specific question>
Scope: <directories/files to look in>
Why it matters: <one sentence, so it knows what evidence is relevant>
```

Parallelize independent questions. Merge what comes back into the doc, with file references, rather than
leaving it only in the conversation: what the builder needs in Interfaces and details, what is not proven under Assumptions.

**goldfish**: tests whether the doc stands alone. **critic**: finds what the design missed. Pass them **only what is
shown here**, never a summary, a reason or what you suspect. Anything you add is the Elephant's memory leaking in, and
it defeats the test. Each round takes new agents: one that has read the doc before is no longer a goldfish.

```
Doc: {doc path}
```

**Lens critics (large tier, opt-in).** Read `references/critic-lenses.md`. If the design has
risks that match a lens, propose up to two lens critics to the user alongside the general
critic, one line of reason each; add them only if the user agrees. Brief each lens critic with:

```
Doc: {doc path}
Lens: {lens name}
Checklist:
{the lens's checklist, verbatim}
```

**agy.** If the config's `agy.roles` lists an agent you are about to dispatch, read `agy.md` (Step 0) and
follow it for that role.

**First round.** Before it, run the check in `references/writing-a-spec.md`, and settle who reads (`references/tiers.md`).
For medium, recommend a critic or not, with the risk that is your reason, and let the user decide. The goldfish and the
critic read the same draft in parallel, with the lens critics and those on `agy`: dispatch them all at once. Nobody edits
the doc until all reports are in, since the others are still reading it.

Then merge the reports: drop duplicates (keep the most concrete version), and critic findings without a concrete failure
scenario. Go through what is left with the user (Step 6), fix the doc once, and cut it back under its limit.

**Second round.** It runs only when the fixes added or changed something that decides what gets built: a behaviour, an
interface, an acceptance criterion, a chunk, an assumption or the architecture decision. A clearer wording of what the doc
or the code already said does not count. The same roles read as in the first round, but a lens only if one of its own
findings led to a change. Their brief says where to look, not what changed there or why:

```
Doc: {doc path}
Changed: Interfaces and details, AC4, AC7, chunk 2
```

`Changed:` names what changed since the last round: headings of the doc, and ids where there are some. For something
removed, name the heading that it stood under. A lens critic gets its `Lens:` and `Checklist:` after this line. Handle the
reports as in the first round.

When the goldfish answered `UNCLEAR`, or explained the goal or the system wrongly, the second round always runs, and all
its readers get and report on the whole doc, as in a first round: without the `Changed:` line. Every reader of the first
round then comes back, each lens too, whether or not its findings led to a change.

**After the second round.** There is no third round. For each point that is still open, propose a fix or a reason to leave
it. The user decides: accept it, change the spec, or split the ticket; a doc that is not clean by now is usually two
designs. Nobody reads the fixes made here, and the user accepts that with the approval.

**Later changes.** A change that the user or a comment on the pull request brings before the approval counts like a fix: if
it decides what gets built, it gets the second round, or is read by nobody when that is used up. A reopened design starts
again: gate 6 is open again, without its old note, and you choose the readers anew. Its first round already has a `Changed:` line, with
what is new since the approval and the parts that "Reopen" (Step 1) moved from `unread:` to `next:`.

**The line of gate 6** in the doc holds what a fresh session needs to go on. Update it after each round and each fix:

```
- [ ] 6. Goldfish clean (large: critic clean too): round 1 (goldfish, critic, security); next: goldfish, critic on Interfaces and details, AC4
- [x] 6. Goldfish clean (large: critic clean too): round 1 (goldfish, critic, security); round 2 (goldfish, critic); unread: AC4
```

- `next:` names the readers of the second round and what they look at, or `the whole doc`. Remove it when that round is done.
  In a reopened design it is there before the first round, such as `next: first round on AC4, chunk 2`; add what changes.
- Tick the box when no round is due and no point is open; untick it when a later change needs the second round. Points that
  wait for the user go under Open questions.
- `unread:` names what was fixed after the last round. At the approval it moves to the frontmatter (Step 7).

A case that this step does not cover goes to the user.

## Step 6: Triage findings with the user

Answer a guess of the goldfish yourself when the code or an earlier decision settles it, and ask the user otherwise. Show
your answers together with the critic's findings, so that the user decides on all of them at once.

Critic findings are input to the user's judgment, not instructions. Present them grouped by
severity with your own recommendation for each: accept, reject with reason, or needs the
user's call. Record accepted changes in the doc, and a rejected one as one line under Alternatives
if someone would raise it again. Expect a fair share of findings to be noise; filtering is the point.

## Step 7: Approval

Only the user approves. Run the check in `references/writing-a-spec.md`: problems are fixed first, and a
warning about length goes to the user with what you propose to cut or split.

**Pull request before the approval:** only when the user asks for one; don't offer it, since Step 8 asks after the approval.
Commit the draft ("Commit the design" in Step 3), follow "For a design" in `{SKILL_DIR}/../../references/pull-request.md`, and ask
whether to wait for comments or go on to the approval. If they wait, record the token usage (Step 8, item 1), commit it, ask
to push it, and stop: `/wf-design {TICKET}` goes on from the draft. If the branch has an open pull request, read its comments
before you ask for approval. They are input for the user's judgment, as in Step 6; what they change may need the second
round ("Later changes" in Step 5).

When all gates for the tier are met, ask the user to read the first four sections, Intent, Decision, Acceptance criteria and Scope:
the rest is for the builder. Add in a few lines what does not stand there: what gate 6 has under `unread:`, and every existing test,
architecture test, rule or build file that the chunks will change. Ask for approval via AskUserQuestion.

On approval, set `status: approved` in the frontmatter and remove Open questions and Gates from the doc. What gate 6 has under
`unread:` goes into `unread:` in the frontmatter, such as `unread: AC4, chunk 2`: the user accepted it with the approval, and a reopened
design reads it first. Leave the key out when everything was read. Then run the check once more.

In the same question, propose the implementer model and effort, with the reason. Default `sonnet` at `medium`
effort for a routine medium ticket: tightly specified, the chunks follow existing patterns, and a mistake would
be cheap to catch in review. Default `opus` at `medium` effort for a large ticket, and for a medium one that is
subtle, where a mistake would be hard to catch in review; it costs twice as much per token. Suggest
`high` effort only for a large-tier doc where a subtle mistake would be costly and hard to catch
in review: security, privacy or money paths, data migrations, concurrency. Record the choice as
`implementer:` and `implementer_effort:` in the frontmatter.

**Jira, after the approval.** Only with `jira.enabled` and `updateIssue` in the config. If this session has not checked
yet whether there is a ticket (a resumed design), do that now, as in Step 2b item 2, without moving the ticket. If Jira is
active and the ticket needs it, offer a better title or description (`Offers` in `jira.md`).

## Step 8: Record and hand off

1. Record token usage. `{phase-key}` is `wf-design` when no row of `{specDir}/token-ledger/{TICKET}.csv` in this worktree
   has it in the `phase` column, else the next number (`wf-design-s2`, `-s3`), also for a second recording in one session:
   ```bash
   TU="{SKILL_DIR}/../../scripts/record-token-usage.py"  # {SKILL_DIR} = the "Base directory for this skill" shown when this skill loaded
   if [ -f "$TU" ]; then
     python3 "$TU" --phase {phase-key} --context "{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json" --ledger-dir "{specDir}/token-ledger" --ticket "{TICKET}"
   else
     echo "token-usage: script not found, skipping (best-effort)"
   fi
   ```
   Also do this before suggesting the user continue planning in a fresh session, and commit the ledger with the draft.
2. Commit the approved design, the ledger row included ("Commit the design" in Step 3).
3. **Pull request:** always ask, right after that commit, whether to push and open the draft pull request, or to update
   the one that is open. Follow "For a design" in `{SKILL_DIR}/../../references/pull-request.md`.
4. Display:
   > Design approved: `{doc path}`, committed as `{sha}` on `{branch}` (or: not committed, and why)
   > Pull request: {its result}
   >
   > **Next**: start a new session and run `/wf-build {TICKET}`. It works from the doc alone.

   Name each Jira update that was left out, if any.

Do not start implementation in this session for medium or large tiers, and do not offer it via
AskUserQuestion. If the user explicitly insists, say that it defeats the cost split and the
final goldfish test, then comply.
