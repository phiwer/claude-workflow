---
name: wf-design
description: Design-first planning (Elephant-Goldfish). The default entry point for any ticket - one live session co-designs with the user and keeps a design doc as the source of truth, while fresh-context subagents research the codebase, test that the doc stands on its own (goldfish), and critique it. Ends with an approved doc that /wf-build implements chunk by chunk. Use when the user wants to plan, design or scope a change, says "let's plan", "design doc", "before we code", or resumes a doc in the design directory.
argument-hint: [TICKET-ID] [what the change should do]
allowed-tools: Read, Glob, Grep, Bash, Write, Edit, Agent, AskUserQuestion, EnterWorktree, ToolSearch
---

# Design a change (Elephant-Goldfish)

This session is the **Elephant**: it holds the whole conversation. What it knows but the doc does
not say is invisible to everyone else, the /wf-build session and a session after compaction included.

The **design doc** is the durable state. The **Goldfish** is a subagent that sees nothing but
the doc and the files it references. If the Goldfish has to guess, the doc has a gap.

The goal is a doc, with the user's judgment in it, that a stranger could implement from, in a
different session.

## Input

$ARGUMENTS

The arguments hold the ticket ID and the user's description of the change, plus any attached
images. Treat the description as the primary definition of the work. If no ticket ID is given,
ask for one. With
`jira.enabled` (Step 0), don't ask here: Step 2b does, after it has offered to create a ticket.

Where the ticket stands:

!`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/ticket.py" "$0"`

If it says `none given`, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/ticket.py" {TICKET}` as soon as you have the ID, and act on
that (Step 1).

## Step 0: Config

In a file that you read here, `{PLUGIN_ROOT}` is `${CLAUDE_PLUGIN_ROOT}`.

Read `.claude/workflow/project-config.json` (defaults if absent):
- `specDir` = `docs/specs`
- `designTemplate` = `default`
- `roadmapFile` = unset. Optional: a file in the repo that tracks tickets, for projects without
  an issue tracker. Unset means no roadmap is read.
- `worktreesEnabled` = `false`
- `jira` = unset. Read this block from `{GIT_MAIN_ROOT}/.claude/workflow/project-config.json` (below). Unless
  `jira.enabled` is true, skip everything about Jira in this skill and don't mention it. If it is true, read
  `${CLAUDE_PLUGIN_ROOT}/references/jira.md` before the first Jira step and follow it.
- `discoveryDir` = `docs/discovery`. Where `/wf-discover` keeps discoveries (one folder per
  feature slug, with dated snapshots); read only, see Step 1.

Run `git worktree list 2>/dev/null | head -1 | awk '{print $1}'` → `GIT_MAIN_ROOT`.
A worktree may have no `project-config.json`: then read the one in `{GIT_MAIN_ROOT}`.

**Spec layout.** Specs (the design docs this skill writes) are grouped by ticket prefix: `{prefix}` is the ticket ID's
part before the first `-`, lowercased (`TRA-1544` → `tra`), and the spec is
`{specDir}/{prefix}/{ticket-lower}-{short-name}.md`. The token ledger is one file per ticket,
`{specDir}/token-ledger/{TICKET}.csv`. A record can also add the last steps of an earlier ticket to the file of that
one, and prints its path. `/wf-close` moves every finished spec to `{specDir}/archive/{prefix}/`, so what is outside the
archive is still open.

Resolve `designTemplate` to an absolute path `{templatePath}` now, before any worktree:
- A bundled name (`default`, `frontend`, `ddd-hexagonal`) →
  `${CLAUDE_PLUGIN_ROOT}/skills/wf-design/references/templates/{name}.md`.
- Anything else is a project template path relative to the repo root →
  `{GIT_MAIN_ROOT}/{path}`. Resolving against the main checkout keeps an untracked template
  usable from a worktree.
- If the file does not exist, tell the user which path was missing and use the `default`
  template.

If `roadmapFile` is set, the file exists and it has an entry for the ticket, use it to supplement (never
override) the user's description.

## Step 1: Resume or start

Act on the `state` that `ticket.py` printed. If `worktree:` is not the current one, first enter it (`EnterWorktree` with
its path); if that is refused, ask the user to start the session there, and stop.

- **`none`:** start at Step 2.
- **`draft`:** read the doc, not the code that it names (Step 4), then tell the user in a few sentences where things
  stand: which gates are met, what is open. Continue from there. The ticket is not moved in Jira; Step 7 checks whether there is one.
- **`approved`, `building`, `built` or `closed`:** say so and offer (AskUserQuestion) to reopen the design. On yes, read
  `references/reopen.md` and follow it. On no, name the command under `next` and stop.
- **Anything else** (`unclear`): show the lines and `next`, and stop.

**Discovery input.** Before proposing a tier for a new doc: if the description or the ticket's
roadmap entry references a path under `{discoveryDir}`, read that discovery's latest snapshot
(the lexicographically last `*-discovery.md` in its folder) and the sources of the diagrams it
embeds (the `[source](...)` links, `.mmd` or `.dot`). Treat it as input on intent and scope; the
code still wins on how the system works. Name the snapshot's path after `Discovery:`, in the first line of Interfaces
and details.

## Step 2: Propose the plan

Read `references/tiers.md`. Propose tier, branch and readers, in one question ("The plan" there), and let the
user confirm or override (AskUserQuestion). The user decides.

For **small**: no doc. Read `references/small-ticket.md` and follow it.

## Step 2b: Jira ticket

Only if `jira.enabled` (Step 0). Runs for every tier, once the tier is confirmed. Load the tools that this skill needs:
`getIssue`, `listTransitions`, `transition`, `addComment` for a small ticket, and `createIssue` and `updateIssue` if
they are in the config (`Tool loading` in `jira.md`).

1. **No ID given:** if `createIssue` is in the config, offer to create a ticket (`Offers`). The new key is the TICKET.
   If the user declines, the operation is not in the config, or the call fails and the user goes on without it, ask for
   an ID.
2. **Check** whether there is a ticket (`Is there a ticket`). If so, show its title, to catch a
   wrong ID.
3. **Move** it to `statuses.inProgress` (`Transition by name`).

## Step 3: Create the doc early

For medium and large:

1. **Specs have to be committed**, because the state of a ticket is in its commits. If
   `git check-ignore -q -- "{specDir}/{prefix}/{ticket-lower}-{short-name}.md"` succeeds, stop: say so, and show the rule that
   ignores it (`git check-ignore -v -- <the same path>` names the file and the line). The user removes it; then go on.
2. If `worktreesEnabled`: use **`EnterWorktree`** with name `{ticket-lower}` now, so the doc is
   born on the feature branch. Otherwise create the plan's branch, if it has one.
3. Create `{specDir}/{prefix}/{ticket-lower}-{short-name}.md` from `{templatePath}` (Step 0), headings and frontmatter
   only, `status: draft`. Read `references/writing-a-spec.md` first. If a project template lacks a section that
   `SPEC_SECTIONS` in `${CLAUDE_PLUGIN_ROOT}/scripts/check-docs.py` requires, or Gates, add it as in
   `references/templates/default.md`. If it has one that is not in there, put that content under a `###` heading in the
   section where it fits best, and tell the user.
4. If images were attached, save them under `{specDir}/{prefix}/{ticket-lower}-assets/` and transcribe
   every label, arrow and annotation into Interfaces and details. Chat images don't survive
   the session.

Update the doc whenever a decision is made, an assumption is settled or an alternative is rejected: fold it into the
text that is there, don't append. The test: if this session died now, could a fresh one resume from the doc?

**Commit the design.** This session commits what it writes: on approval (Step 8), and as a draft
before you suggest going on in a fresh session.

1. On the default branch, unless the user chose it in the plan, ask before the first commit
   (AskUserQuestion) which branch to use: a new one (recommended) or this one.
2. Commit only the ticket's own files, those that exist: the doc, its assets folder
   `{specDir}/{prefix}/{ticket-lower}-assets/` and `{specDir}/token-ledger/{TICKET}.csv`, and every other
   ledger that the record printed.
   ```bash
   git add -- <paths> && git commit -m "<message>" -- <paths>
   ```
   Message: `{TICKET} Draft design` or `{TICKET} Approve design`, adapted to the project's commit
   rules. If nothing changed, there is no commit. If a hook refuses it, show the error and let the user
   decide. Never push, except for the design's pull request (Steps 7 and 8) and on the user's yes.

## Step 4: Plan toward the gates

Read `references/gates.md`. The gates are exit criteria, not a script: work on them in
any order, and keep the checklist in the doc current. Approval
comes only when every gate for the tier is met.

**Researchers read the code, not this session.** What you read here stays in the context and is paid for on every
later turn. Once the problem is clear, and before you open any code, dispatch `phiwer:researcher` (Step 5), one question each,
all in one message:

- how the area works today, and who owns the behaviour or data;
- what the change touches: every mention of each name that is removed, renamed or redefined;
- what the earlier specs of the area decided ("Read the history" below).

Leave out a question that the change does not raise, and dispatch again when a new one comes up. Of the code, read
yourself at most two small files whose paths you already know, and the lines that a report cites when the design rests on them.

How to behave while planning:

- **Interrogate before designing.** Ask a few pointed questions at a time rather than a
  twenty-item dump. Probe the edges: failure modes, scale, ownership, what happens to existing
  data and callers, what "done" means.
- **Disagree usefully.** Before agreeing with a claim or a proposal, state the strongest
  objection to it. If there is no good objection, say so briefly and move on; don't manufacture one.
- **Propose the first design yourself**, in prose and block diagrams, with short pseudocode
  only where it clarifies: reacting to the user's design instead would hide your blind spots.
- **Settle where it lives, with the user.** Once the problem is clear and you know the code, and before
  any file plan, read `references/architecture-decision.md`, check the ADRs as it says, and ask the user: extend what exists, or
  add a new aggregate, component, feature package or service? The user decides (gate 7).
- **Draw the change in C4.** After that decision, read `references/c4.md` and have the diagrammer draw
  C1, C2 and C3 of the design change for the doc.
- **Search for the impact.** Have a researcher search the repo for every name that is removed, renamed or redefined:
  code, tests, configuration, docs. Each mention is in a chunk, or has a reason under Impact to stay.
- **Don't guess about the system.** If you are unsure how something works, say so and dispatch a researcher. A claim
  that the design rests on and that is not proven goes under Assumptions, with what happens if it is wrong.
- **Read the history.** Find the ones for the
  area you are changing: tickets in `git log --format=%s -- <files>` for the files you will change,
  then their specs under `{specDir}/archive/*/` and `{specDir}/*/`, plus the names of specs in `{specDir}` that mention
  those paths (`grep -rl`). A researcher reads them; it has no git, so give it their paths. A `built` spec's As-built
  overrides the rest of it, the code wins when they disagree, and a `superseded` spec only matters
  for the `superseded-by` link it points to. List the ones you relied on after `Earlier specs:`, in the
  first line of Interfaces and details. If this design replaces an earlier spec's behaviour, mark it `superseded by this` there;
  if it changes part of it, say what. `/wf-close` updates those specs once this one is built.
- **Record the losers.** Every rejected alternative goes in the doc with the reason it lost.
- **Respect the project's rules.** The design must be implementable without breaking
  `CLAUDE.md` or `.claude/rules/*.md`. If it can't be, that is a decision for the user, recorded
  in the doc.
- **Chunk for review.** Cut the Chunks table into chunks that each form one logical,
  reviewable change (one commit) and can be verified on their own, and name the criteria each serves. Tests live in the same chunk
  as the code they cover.
- **Hide nothing from the approval.** The user approves from Intent, Decision, Acceptance criteria and Scope. Whatever they
  might disagree with stands there, a public interface that changes included; its exact format stands in Interfaces and details.

## Step 5: Dispatch subagents

Reports land in this context, so keep briefs precise and output compact.
The plugin ships these agents as `phiwer:researcher`, `phiwer:goldfish`, `phiwer:critic` and
`phiwer:diagrammer` (briefed as in `references/c4.md`).

**researcher**: the default for every question about the existing system (Step 4), and for external facts. For a
domain-specific question, a project agent from `.claude/agents/` (e.g. DDD or security) can take it, with the same brief.

```
Question: <one specific question>
Scope: <directories/files to look in>
Why it matters: <one sentence, so it knows what evidence is relevant>
```

Parallelize independent questions. Merge the answers into the doc, with file references: what the builder needs in
Interfaces and details, what is not proven under Assumptions.

**goldfish**: tests whether the doc stands alone. **critic**: finds what the design missed. Pass them **only what is
shown here**, never a summary, a reason or what you suspect: that is the Elephant's memory leaking in. Each round takes
new agents: one that has read the doc before is no longer a goldfish.

```
Doc: {doc path}
```

**Lens critics (large tier, opt-in).** Read `references/critic-lenses.md`. For risks that match a lens, propose up to two
lens critics beside the general critic, one line of reason each; add them only if the user agrees. Brief each with:

```
Doc: {doc path}
Lens: {lens name}
Checklist:
{the lens's checklist, verbatim}
```

**First round.** Before it, run the check in `references/writing-a-spec.md`, and take the readers from
`next:` in gate 6. For medium, ask about the critic only when they are missing there, or a new risk changes your
proposal. The goldfish and the critic read the same draft in parallel, with the lens critics: dispatch them all at once. Nobody edits
the doc until all reports are in.

Then merge the reports: drop duplicates (keep the most concrete version), and critic findings without a concrete failure
scenario. Go through what is left with the user (Step 6), fix the doc once, and cut it back under its limit.

**Second round.** It runs only when the fixes added or changed something that decides what gets built: a behaviour, an
interface, an acceptance criterion, a chunk, an assumption or the architecture decision. A clearer wording of what the doc
or the code already said does not count. The same roles read as in the first round, but a lens only if one of its own
findings led to a change. For medium, the goldfish always comes back, and the critic only when its first report had a
Blocker or at least two Majors. Their brief says where to look, not what or why:

```
Doc: {doc path}
Changed: Interfaces and details, AC4, AC7, chunk 2
```

`Changed:` names what changed since the last round: headings, and ids where there are some. For something removed, name
its heading. A lens critic's `Lens:` and `Checklist:` come after this line. Handle the reports as in the first round.

When the goldfish answered `UNCLEAR`, or explained the goal or the system wrongly, the second round always runs, and all
its readers get and report on the whole doc, without the `Changed:` line. Every reader of the first round then comes back,
each lens too.

**After the second round.** There is no third round. Compare the counts of the two rounds on the line of gate 6:

- **Critics:** those that read in both rounds, added up. At least one Blocker or Major in the second, and no fewer than in
  the first (2 then 2): say with the findings that the doc is not getting better, name both counts, and recommend a split.
- **Goldfish:** at least one guess listed in the second round, and no fewer than in the first (1 then 4): say so too, but
  recommend only a last read.

Each comparison stands on its own; when both apply, recommend the split. Say nothing for a count that fell (7 then 5),
ended at 0 or is missing, as after `UNCLEAR`.

For each point still open, propose a fix or a reason to leave it. The user decides: accept it, change the spec, or split
the ticket; a doc that is not clean by now is usually two designs.

**Last read.** After the second round, one new goldfish can read all that is `unread:`, after the fixes. It checks that
this is clear, not right: no critic sees it, and you tell the user so. Brief it as in a second round, with a `Changed:`
line that names what is `unread:`. Offer it when a comparison above applied and something is `unread:`. A large ticket
with Decision, Scope or a criterion in there gets it without a question. There is one at most, until a design is reopened.
Handle its findings as in Step 6; an `UNCLEAR` is an open point. What it read stays in `unread:`, marked
`(goldfish only)`; what is fixed after it is unmarked.

**Later changes.** A change that the user or a pull request comment brings before the approval counts like a fix: if it
decides what gets built, it gets the second round, or is read by nobody when that is used up, unless "Last read." asks
for one and it was not used yet. A reopened design starts again: gate 6 is open again, without its old note, and you
choose the readers anew. Its first round already has a `Changed:` line, with what is new since the approval and the
parts that `references/reopen.md` moved from `unread:` to `next:`.

**The line of gate 6** holds what a fresh session needs to go on. Update it after each round and each fix:

```
- [ ] 6. Goldfish clean (large: critic clean too): round 1 (goldfish 4, critic 2, security 1); next: goldfish, critic on Interfaces and details, AC4
- [ ] 6. Goldfish clean (large: critic clean too): round 1 (goldfish 4, critic 2); round 2 (goldfish 1, critic 1); next: last read, goldfish on Decision, AC4; unread: Decision, AC4
- [x] 6. Goldfish clean (large: critic clean too): round 1 (goldfish 4, critic 2); round 2 (goldfish 1, critic 1); last read (goldfish 1); unread: Decision (goldfish only), AC4
```

- A number is the listed guesses of a goldfish, or the Blockers and Majors of a critic. `UNCLEAR` stands in place of the
  number of a goldfish that answered so.
- `next:` names the readers of the second round or the last read, and what they look at, or `the whole doc`; remove it
  when they are done. A new or reopened design has it before the first round, such as `next: first round on AC4, chunk 2`; add
  what changes.
- Tick the box when no round and no last read is due and no point is open; untick it when a later change needs one. Points
  that wait for the user go under Open questions.
- Only a fix that would need a second round makes a part `unread:`. At the approval it moves to the frontmatter (Step 7).

A case that this step does not cover goes to the user.

## Step 6: Triage findings with the user

Answer a guess of the goldfish yourself when the code or an earlier decision settles it, and ask the user otherwise.
Show your answers with the critic's findings, to be decided at once.

Critic findings are input to the user's judgment, not instructions. Present them grouped by
severity with your own recommendation for each: accept, reject with reason, or needs the
user's call. Record accepted changes in the doc, and a rejected one as one line under Alternatives
if someone would raise it again.

## Step 7: Approval

Only the user approves. Run the check in `references/writing-a-spec.md`: problems are fixed first, and a
warning about length goes to the user with what you propose to cut or split.

**Pull request before the approval:** only when the user asks for one; don't offer it (Step 8 asks).
Commit the draft ("Commit the design" in Step 3), follow "For a design" in `${CLAUDE_PLUGIN_ROOT}/references/pull-request.md`, and ask
whether to wait for comments or go on to the approval. If they wait, record the token usage (Step 8, item 1), commit it, ask
to push it, and stop: `/wf-design {TICKET}` goes on from the draft. If the branch has an open pull request, read its comments
before you ask for approval. They are input for the user's judgment, as in Step 6; what they change may need the second
round ("Later changes" in Step 5).

When all gates for the tier are met, ask the user to read the first four sections, Intent, Decision, Acceptance criteria
and Scope. Add in a few lines what does not stand there: what gate 6 has under `unread:`, and every existing test,
architecture test, rule or build file that the chunks will change. Ask for approval
(AskUserQuestion): "Approve" or "Change something first".

On approval, set `status: approved` in the frontmatter and remove Open questions and Gates from the doc. What gate 6 has under
`unread:` goes into `unread:` in the frontmatter, such as `unread: AC4, chunk 2`: the user accepted it with the approval, and a reopened
design reads it first. Leave the key out when everything was read. Then run the check once more.
The approval commit has one `Review:` line with the rounds and counts of gate 6, so note them before you remove Gates:
`Review: round 1 (goldfish 4, critic 2); round 2 (goldfish 1, critic 1); last read (goldfish 1)`.

In the text of the approval question, not as one of its own, propose the implementer model and effort, with the reason. Default
`sonnet` at `medium` effort for a routine medium ticket: tightly specified, the chunks follow existing patterns, and a
mistake would be cheap to catch in review. Default `opus` at `medium` effort for a large ticket, and for a medium one that is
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
   TU="${CLAUDE_PLUGIN_ROOT}/scripts/record-token-usage.py"
   if [ -f "$TU" ]; then
     python3 "$TU" --phase {phase-key} --ledger-dir "{specDir}/token-ledger" --ticket "{TICKET}"
   else
     echo "token-usage: script not found, skipping (best-effort)"
   fi
   ```
   Also do this before suggesting the user continue planning in a fresh session, and commit the ledgers with the draft.
2. Commit the approved design, the ledgers included ("Commit the design" in Step 3).
3. **Pull request:** always ask, right after that commit, whether to push and open the draft pull request, or to update
   the one that is open. Follow "For a design" in `${CLAUDE_PLUGIN_ROOT}/references/pull-request.md`.
4. Display:
   > Design approved: `{doc path}`, committed as `{sha}` on `{branch}` (or: not committed, and why)
   > Pull request: {its result}
   >
   > **Next**: start a new session and run `/wf-build {TICKET}`. It works from the doc alone.

   Name each Jira update that was left out, if any.

Do not start implementation in this session for medium or large tiers, and do not offer it via
AskUserQuestion. If the user explicitly insists, say that it defeats the cost split and the
final goldfish test, then comply.
