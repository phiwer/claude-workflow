---
name: wf-design
description: Design-first planning (Elephant-Goldfish). The default entry point for any ticket - one live session co-designs with the user and keeps a design doc as the source of truth, while fresh-context subagents research the codebase, test that the doc stands on its own (goldfish), and critique it. Ends with an approved doc that /wf-build implements chunk by chunk. Use when the user wants to plan, design or scope a change, says "let's plan", "design doc", "before we code", or resumes a doc in the design directory.
argument-hint: [TICKET-ID] [what the change should do]
allowed-tools: Read, Glob, Grep, Bash, Write, Edit, Task, AskUserQuestion, EnterWorktree, ToolSearch
model: opus
---

<!--
Model: Opus, deliberately. Planning is the low-volume, high-judgment side of a ticket; the
high-volume side (implementation) runs in /wf-build in a separate session. Do not let
this session run the build: that is how an Opus context ends up paying for diffs and test output.
-->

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
ask for one (it names the doc, the worktree, the ledger row and the commit prefix). When
`jira.enabled` (Step 0) and no ID is given, do not ask here: Step 2b handles it (create a Jira
ticket, or ask for a non-Jira ID).

## Step 0: Config

Read `.claude/workflow/project-config.json` (defaults if absent):
- `specDir` = `docs/specs`
- `designTemplate` = `default`
- `roadmapFile` = unset. Optional: a file in the repo that tracks tickets, for projects without
  an issue tracker. Unset means no roadmap is read.
- `deleteSpecOnClose` = `false`. When `true`, `/wf-close` deletes the ticket's spec once it has
  harvested it, for projects that don't keep specs in the repo.
- `worktreesEnabled` = `false`
- `jira` = unset. When `jira.enabled` is true, Steps 2b-7 have Jira branches. Each one first
  checks `jira.enabled` and that the ticket's context `jira` object (both locations, see below)
  has neither `noIssue` nor `disabled`; if the check fails, behave exactly as without Jira. Every
  Jira branch follows `{SKILL_DIR}/../../references/jira.md` (read it once, when the first Jira
  branch runs): sections `Tool loading`, `Failure policy`, `Transition by name`, `Comments`,
  `Milestone keys`, `Ticket state`. Only this session calls Jira; subagents never do.
- `agy` = unset. Optional: roles that run on the Antigravity CLI, see
  `{SKILL_DIR}/../../references/agy.md`. Unset means that nothing in this skill uses it.
- `discoveryDir` = `docs/discovery`. Where `/wf-discover` keeps discoveries (one folder per
  feature slug, with dated snapshots); read only, see Step 1.

Run `git worktree list 2>/dev/null | head -1 | awk '{print $1}'` → `GIT_MAIN_ROOT`. The
context file is `{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json`.

**Spec layout.** Specs (the design docs this skill writes) are grouped by ticket prefix, so
each team's specs share a folder: `{prefix}` is the ticket ID's part before the first `-`,
lowercased (`TRA-1544` → `tra`), and the spec is
`{specDir}/{prefix}/{ticket-lower}-{short-name}.md`. The token ledger is one file per
ticket, `{specDir}/token-ledger/{TICKET}.csv`, so parallel branches never edit the same file.
Versions before 2.5 wrote specs to a flat `designDir`
(default `docs/design`); `{legacyDocDir}` = the config's `designDir` if set, else
`docs/design`. A spec still there is found and worked on in place; `/wf-init` moves the
finished ones. `/wf-close` moves every finished spec to `{specDir}/archive/{prefix}/`, so what is outside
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

**Worktree isolation.** Once a session has called `EnterWorktree`, Claude Code refuses every
write outside that worktree — including to `{GIT_MAIN_ROOT}`. Both the Write tool and a Bash
heredoc are blocked. So the context file must be written *before* entering a worktree (Step 3),
and any later update from inside one falls back to the worktree's own
`.claude/workflow/{TICKET}-context.json`. Readers therefore check both locations.

If `roadmapFile` is set, the file exists and it has an entry for the ticket, use it to supplement (never
override) the user's description.

## Step 1: Resume or start

- If a doc for this ticket exists (`docPath` in the context file, else glob
  `{specDir}/{prefix}/{ticket-lower}-*.md`, else `{legacyDocDir}/{ticket-lower}-*.md`, else `{specDir}/archive/{prefix}/{ticket-lower}-*.md`), read it and the files it references, then tell the user in a few sentences
  where things stand: status, which gates are met, what is open. If `worktreePath` is set in
  the context and you are not in it, `EnterWorktree` it first. Continue from there.
- If the doc is `approved` or `built`, say so and point at `/wf-build` or `/wf-close` instead
  of re-planning, unless the user wants to reopen the design (then set `status: draft`; if it is in the archive, first move it
  back with `python3 "{SKILL_DIR}/../../scripts/archive-spec.py" "<doc>" --spec-dir "{specDir}" --restore`).
- Otherwise, start at Step 2.

**Discovery input.** Before proposing a tier for a new doc: if the description or the ticket's
roadmap entry references a path under `{discoveryDir}`, read that discovery's latest snapshot
(the lexicographically last `*-discovery.md` in its folder) and the sources of the diagrams it
embeds (the `[source](...)` links, `.mmd` or `.dot`). Treat it as input on intent and scope; the
code still wins on how the system works. List the snapshot's path in the doc's Context under
"Discovery this comes from". Without such a reference, nothing changes.

## Step 2: Propose a tier

Read `references/tiers.md`. Propose small, medium or large with a one-line reason and let the
user confirm or override (AskUserQuestion). The user decides. Don't run large-tier ceremony on
small work; that is how a process gets abandoned.

For **small**: no doc. Run Step 2b first if `jira.enabled`. State the files you intend to touch
and why (if Jira is active, also post a one-line comment on what will change; see Comments in
`jira.md`), then implement
directly in this session, following CLAUDE.md and `.claude/rules/`, with tests: write the test of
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
2. **Commit** after a pass, by the project's commit rules. On the default branch, ask first whether to
   create a branch, as in "Commit the design" in Step 3.
3. **Pull request:** follow `{SKILL_DIR}/../../references/pull-request.md`. "Why" and "What" come from this
   conversation.
4. **Jira**, if active: comment a short summary (`Design:` label, 2 lines at most) with the pull request's
   link, if any. Move the ticket to `statuses.inReview`, unless the user chose "Not now" for the pull request.
   No `/wf-close` runs for small tickets. Jira state is session-only; nothing is written to a context file.

## Step 2b: Jira ticket

Only if `jira.enabled` (Step 0). Runs for every tier, once the tier is confirmed. Load the tools
(`Tool loading` in `jira.md`). Jira state (`commented`, `noIssue`, `skipped`, `disabled`,
`statuses`) is held in memory until Step 3 writes it into the context file's `jira` object.

- **Key given**: check the shape `^[A-Z][A-Z0-9]+-\d+$`, then `getIssue`. A lookup miss (see
  `Operations`) asks the user: retype the key, or continue without Jira (`noIssue: true`, skip
  the rest of this step and all later Jira branches).
- **No key**: ask (AskUserQuestion) "Create a Jira ticket for this?". Yes: draft a one-line
  imperative title and a description (problem, intended outcome, tier) from the user's
  description, show it, and `createIssue` in `jira.projectKey` with `jira.issueType` on
  confirmation. The new key is the TICKET. No: ask for a ticket ID as usual and set
  `noIssue: true`.
- **Key given and fetched**: compare the issue's title and description with what the user said
  and what is already known. If vague or contradicting, propose a refresh per "Refreshing an
  existing ticket" in `jira.md` (key `description-updated-start`). A ticket created above is
  already written from the full description; do not refresh it.
- From here on, TICKET is the Jira key when one was created or given.
- Transition to `statuses.inProgress` (`Transition by name`) and post `started` ("Design started:
  the problem in a sentence, and the tier"), unless `started` is already in `jira.commented`.

## Step 3: Create the doc early

For medium and large:

1. **Write the context file first, before any `EnterWorktree`**, at the absolute path
   `{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json` from Step 0. This ordering is the
   whole point: after `EnterWorktree` the write is refused, and a relative
   `.claude/workflow/` path would land inside the worktree. `/wf-build` and `/wf-close` look
   in `{GIT_MAIN_ROOT}` first, and this phase's token usage is recorded against this file.

   If `worktreesEnabled`, fill `worktreePath` and `branchName` with the values
   `EnterWorktree` is about to produce for name `{ticket-lower}`:
   `{GIT_MAIN_ROOT}/.claude/worktrees/{ticket-lower}` and branch `worktree-{ticket-lower}`.
   Otherwise leave both out.
   ```json
   {
     "featureId": "{TICKET}",
     "docPath": "{doc path, relative to repo root}",
     "specDir": "{specDir}",
     "tier": "medium | large",
     "lastPhase": "wf-design",
     "worktreePath": "{if any}",
     "branchName": "{if any}",
     "jira": {"commented": [], "skipped": [], "disabled": false, "noIssue": false}
   }
   ```
   The `jira` object is written only when `jira.enabled`; fill it from the Jira state held in
   memory since Step 2b (`commented` includes `started` and any `description-updated-start`;
   `statuses` only if an override was saved). See `Ticket state` in `jira.md`.
2. If `worktreesEnabled`: use **`EnterWorktree`** with name `{ticket-lower}` now, so the doc is
   born on the feature branch. Read back the path and branch, and compare them with what you
   predicted in step 1. If either differs, say so to the user and give them the one-line fix
   (you can no longer correct the file yourself):
   `! sed -i 's|<predicted>|<actual>|' .claude/workflow/{TICKET}-context.json`
3. Create `{specDir}/{prefix}/{ticket-lower}-{short-name}.md` from `{templatePath}` (Step 0),
   headings and frontmatter only, `status: draft`. Read `references/writing-a-spec.md` first: the
   sections are predefined, and the spec has a word limit. If a project template lacks one of the
   sections that are always there, add it as in `references/templates/default.md`.
4. If images were attached, save them under `{specDir}/{prefix}/{ticket-lower}-assets/` and transcribe
   every label, arrow and annotation into the doc's Context section. Chat images don't survive
   the session; the transcription is what the Goldfish and implementer will see.

Update the doc whenever a decision is made, an assumption is settled or an alternative is
rejected: fold it into the text that is there, don't append. Bump `updated:`. A decision that lives only in the conversation is lost at
compaction. The test: if this session died now, could a fresh one resume from the doc?

**Commit the design.** This session commits what it writes: on approval (Step 8), and as a draft
before you suggest going on in a fresh session.

1. If `git check-ignore -q -- "{doc path}"` succeeds, the project keeps specs out of git. Commit
   nothing and say so in one line.
2. Before the first commit, if the current branch is the default branch, ask (AskUserQuestion):
   create a branch for the ticket (recommended, named by the project's rules, else `{ticket-lower}`)
   or commit on this one.
3. Commit only the ticket's own files, those that exist: the doc, its assets folder
   `{specDir}/{prefix}/{ticket-lower}-assets/` and `{specDir}/token-ledger/{TICKET}.csv`.
   ```bash
   git add -- <paths> && git commit -m "<message>" -- <paths>
   ```
   Message: `{TICKET} Draft design` or `{TICKET} Approve design`, adapted to the project's commit
   rules. If nothing changed, there is no commit. If a hook refuses it, show the error and let the user
   decide. Never push.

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
  into wrong code later. Unverified load-bearing claims go in Assumptions, marked as such.
- **Read the history.** Earlier specs say why the code is the way it is. Find the ones for the
  area you are changing: tickets in `git log --format=%s -- <files>` for the files in Context,
  then their specs under `{specDir}/archive/*/` and `{specDir}/*/` (and `{legacyDocDir}`), plus a grep of `{specDir}` for
  those paths. Read them as history, not as the current truth: a `built` spec's As-built
  overrides its Plan, the code wins when they disagree, and a `superseded` spec only matters
  for the `superseded-by` link it points to. List the ones you relied on under Earlier specs in
  Context. If this design replaces an earlier spec's behaviour, mark it `superseded by this` there;
  if it changes part of it, say what. `/wf-close` updates those specs once this one is built.
- **Record the losers.** Every rejected alternative goes in the doc with the reason it lost.
  This prevents the same idea from being re-proposed during implementation.
- **Respect the project's rules.** The design must be implementable without breaking
  `CLAUDE.md` or `.claude/rules/*.md`. If it can't be, that is a decision for the user, recorded
  in the doc.
- **Chunk for review.** Cut the Implementation table into chunks that each form one logical,
  reviewable change (one commit) and can be verified on their own, and name the criteria each serves. Tests live in the same chunk
  as the code they cover.
- **Jira: `design-chosen`.** If Jira is active, once gates 3 and 4 are met post `design-chosen`
  (the approach and one line per rejected alternative). Skip if already in `jira.commented`; after posting, record the key there.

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

Parallelize independent questions. Merge what comes back into the doc's Context or
Assumptions with file references, rather than leaving it only in the conversation.

**goldfish**: tests whether the doc stands alone. Pass it **only the doc path**, never a
summary, explanation or extra context. Anything you add is the Elephant's memory leaking in,
and it defeats the test.

```
Doc: {doc path}
```

**critic**: finds what the design missed. Again, pass only the doc path. Required for large,
optional for medium.

**Lens critics (large tier, opt-in).** Read `references/critic-lenses.md`. If the design has
risks that match a lens, propose up to two lens critics to the user alongside the general
critic, one line of reason each; add them only if the user agrees. Brief each lens critic with:

```
Doc: {doc path}
Lens: {lens name}
Checklist:
{the lens's checklist, verbatim}
```

Run the general critic and the lens critics in parallel. Together they count as one critic
round. Before triage, merge their reports: drop duplicates (keep the most concrete version),
and drop findings that have no concrete failure scenario.

**Jira: `design-round-<n>`.** If Jira is active, after each goldfish or critic round post
`design-round-<n>` (verdict and what changed) only when the round changed the doc or its verdict
was not clean, then record the key in `jira.commented`. `n` is one global counter across goldfish and critic rounds. The subagents never
call Jira; post from the verdict they report.

**agy.** If the config's `agy.roles` lists an agent you are about to dispatch, read `agy.md` (Step 0) and
follow it for that role.

Before the first round, run the check in `references/writing-a-spec.md`. After every round, cut the spec
back under its limit.

Run the goldfish first; there is no point critiquing a doc that cannot be understood. Loop:
fix the doc, spawn a *new* goldfish or critic (never reuse one; it is no longer a goldfish),
and stop when the goldfish's guess-list is empty or trivial and the critics return no blocker
or major findings. A second critic round reruns only the critics that found blockers or majors. **Respect the round caps in `references/tiers.md`**: when a cap is hit, stop
and hand the residue to the user instead of looping again.

## Step 6: Triage findings with the user

Critic findings are input to the user's judgment, not instructions. Present them grouped by
severity with your own recommendation for each: accept, reject with reason, or needs the
user's call. Record accepted changes in the doc, and a rejected one as one line under Alternatives
if someone would raise it again. Expect a fair share of findings to be noise; filtering is the point.

## Step 7: Approval

Only the user approves. Run the check in `references/writing-a-spec.md`: problems are fixed first, and a
warning about length goes to the user with what you propose to cut or split. When all gates for the tier are met, summarize the design in a few
lines (problem, architecture decision, chosen approach, chunk list, and every existing test, architecture test, rule or build
file that the chunks will change) and ask for approval via AskUserQuestion. On
approval, set `status: approved` in the frontmatter and tick the gates.

**Jira, on approval.** If Jira is active, offer once a second refresh of the ticket's description
to match the approved scope (`jira.md` "Refreshing an existing ticket", key
`description-updated-approved`; skip if already in `jira.commented`; record the key after posting that comment). Then post `approved`
(problem, approach, chunk list, doc path) and record the key. Across a whole design this is about 4-6 comments.

In the same question, propose the implementer model and effort. Default `opus` at `medium`
effort. Suggest `sonnet` (half the token price) for a routine, tightly specified ticket where
the chunks follow existing patterns and a mistake would be cheap to catch in review. Suggest
`high` effort only for a large-tier doc where a subtle mistake would be costly and hard to catch
in review: security, privacy or money paths, data migrations, concurrency. Record the choice as
`implementer:` and `implementer_effort:` in the frontmatter.

## Step 8: Record and hand off

1. Record token usage. Use phase key `wf-design`, or `wf-design-s2`, `-s3`… if the context
   file's `tokenUsage` already has a `wf-design*` entry (resumed planning):
   ```bash
   TU="{SKILL_DIR}/../../scripts/record-token-usage.py"  # {SKILL_DIR} = the "Base directory for this skill" shown when this skill loaded
   if [ -f "$TU" ]; then
     python3 "$TU" --phase {phase-key} --context "{GIT_MAIN_ROOT}/.claude/workflow/{TICKET}-context.json" --ledger-dir "{specDir}/token-ledger" --ticket "{TICKET}"
   else
     echo "token-usage: script not found, skipping (best-effort)"
   fi
   ```
   Also do this before suggesting the user continue planning in a fresh session.
2. Commit the approved design, the ledger row included ("Commit the design" in Step 3).
3. Display:
   > Design approved: `{doc path}`, committed as `{sha}` on `{branch}` (or: not committed, and why)
   >
   > **Next**: start a new session and run `/wf-build {TICKET}`. It works from the doc alone.

Do not start implementation in this session for medium or large tiers, and do not offer it via
AskUserQuestion. If the user explicitly insists, say that it defeats the cost split and the
final goldfish test, then comply.
