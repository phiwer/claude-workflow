---
name: wf-design
description: Design-first planning (Elephant-Goldfish). The default entry point for any ticket - one live session co-designs with the user and keeps a spec as the source of truth, while fresh-context subagents research the codebase, test that the spec stands on its own (goldfish), and critique it. Ends with a checked spec that the user approves with `factory approve` and builds with `factory build`. Use when the user wants to plan, design or scope a change, says "let's plan", "design doc", "before we code", resumes a doc in the design directory, or wants to go on after a stopped `factory build` or change an approved spec.
argument-hint: [TICKET-ID] [what the change should do]
allowed-tools: Read, Glob, Grep, Bash, Write, Edit, Task, AskUserQuestion, ToolSearch
model: opus
---

<!--
Model: Opus, deliberately. Planning is the low-volume, high-judgment side of a ticket; the
high-volume side (implementation) runs in `factory build`, outside this session. Do not let
this session run the build: that is how an Opus context ends up paying for diffs and test output.
-->

# Design a change (Elephant-Goldfish)

This session is the **Elephant**: it holds the whole conversation, every argument and every
decision. That is its strength and its weakness, because anything it knows but the spec does
not say is invisible to everyone else, including the factory's builders and a future session
after compaction.

The **spec** (also called the doc below) is the durable state. The **Goldfish** is a subagent that
sees nothing but the spec and the files it references. If the Goldfish has to guess, the spec has
a gap.

The goal of this skill is a spec that a stranger could implement from, with the user's judgment
encoded in it. Code comes after that, from `factory build`.

## Input

$ARGUMENTS

The arguments hold the ticket ID and the user's description of the change, plus any attached
images. Treat the description as the primary definition of the work. If no ticket ID is given,
ask for one (it names the doc, the ticket's branch, the ledger row and the commit prefix). When
`jira.enabled` (Step 0) and no ID is given, do not ask here: Step 2b handles it (create a Jira
ticket, or ask for a non-Jira ID).

When the arguments hold no description, use the context file's `description` (Step 0), if there is
one: an earlier session saved it there when it sent the user to `factory design`.

## Step 0: Config

Find two folders first:
- `ROOT`: the session's repo root, `git rev-parse --show-toplevel`. The spec, the ledger, the reports
  and the context file are read and written under `ROOT`.

  **A workspace.** When `ROOT` has the file `.factory/repos.json`, `ROOT` is a workspace beside the code
  repos, and the ticket may touch several of them. Read `references/several-repos.md` now and follow it:
  from here on it leads, and it wins over this file where they differ.
- `GIT_MAIN_ROOT`: the main checkout, the parent folder of
  `git rev-parse --path-format=absolute --git-common-dir`. It is used only to read the config below,
  which a worktree lacks, because `.claude/workflow/` is git-ignored. If reading it there is refused,
  tell the user to add the main checkout with `/add-dir {GIT_MAIN_ROOT}`.

Read `{GIT_MAIN_ROOT}/.claude/workflow/project-config.json` (defaults if absent):
- `specDir` = `docs/specs`
- `lensFile` = unset. Optional: a path from the repo root to the project's own critic lenses, see
  Step 5.
- `roadmapFile` = unset. Optional: a file in the repo that tracks tickets, for projects without
  an issue tracker. Unset means no roadmap is read.
- `jira` = unset. When `jira.enabled` is true, Steps 2b-7 have Jira branches. Each one first
  checks `jira.enabled` and that the ticket's context `jira` object has neither `noIssue` nor `disabled`; if the check fails, behave exactly as without Jira. Every
  Jira branch follows `{SKILL_DIR}/../../references/jira.md` (read it once, when the first Jira
  branch runs): sections `Tool loading`, `Failure policy`, `Transition by name`, `Comments`,
  `Milestone keys`, `Ticket state`. Only this session calls Jira; subagents never do.
- `discoveryDir` = `docs/discovery`. Where `/wf-discover` keeps discoveries (one folder per
  feature slug, with dated snapshots); read only, see Step 1.

If `designTemplate` is still set, say in one line that it was retired in 3.0.0 and that `/wf-init`
in upgrade mode moves its questions to a lens file. Otherwise ignore it.

The context file is `{ROOT}/.claude/workflow/{TICKET}-context.json`.

**Spec layout.** Specs are grouped by ticket prefix, so each team's specs share a folder:
`{prefix}` is the ticket ID's part before the first `-`, lowercased (`TRA-1544` → `tra`), and the
spec is `{specDir}/{prefix}/{ticket-lower}-{short-name}.v1.md`. Beside it, later, are its approval
(`<spec without .md>.approval.json`, written by `factory approve`) and its close record
(`<spec without .md>.close.md`). A spec has no status: it is approved when its approval file exists.
The token ledger is one file per ticket, `{specDir}/token-ledger/{TICKET}.csv`, so parallel
branches never edit the same file.

**Old-format docs.** Versions before 3.0.0 wrote design docs in another format (`status:` in the
frontmatter, an Implementation table, As-built). They are in
`{specDir}/{prefix}/{ticket-lower}-*.md` (names without `.v<n>.md` and without `.close.md`) or in
`{legacyDocDir}/{ticket-lower}-*.md`, where `{legacyDocDir}` is the config's `designDir` if set,
else `docs/design`. A file there without `spec_format:` is old format.

**The factory (medium and large only).** Check it as soon as the tier is known: right after Step 2
confirms it and before Step 2b, or at once when Step 1 finds a spec without a close record.

1. Run `factory --version`. It prints `factory <x.y.z> (<commit>), spec format <n>`, and more.
   - Command missing: print the install lines and stop:
     `uv tool install git+https://github.com/phiwer/claude-workflow`, and `uv tool update-shell` if
     uv warns about the `PATH`.
   - Version below 0.14.0: print `uv tool upgrade phiwer-factory` and stop.
   - A spec format other than 1: say that this skill was written for format 1, and go on with what
     `factory template` prints.
2. **Same `specDir`.** The factory reads `specDir` from `.factory/config.json` (default
   `docs/specs`), not from `project-config.json`. If it differs from the `specDir` above, stop and
   offer to write `.factory/config.json` as `{"version": 1, "specDir": "<the skills' specDir>"}`,
   or to add the key to the existing file. The user commits it at once, before the ticket's home is
   made: `factory start` refuses an uncommitted `.factory/config.json`. Switching this checkout to the
   ticket's branch needs a tree without uncommitted files, and a new worktree would not have the file.
   The build also refuses an uncommitted file that is not design output. Go on once it is committed.

**The ticket's home (medium and large only).** A ticket is designed, approved, built and closed on its
own branch (`{ticket-lower}`, from version 2 on `{ticket-lower}-v<n>`), in the checkout that has that
branch: the **home**. By default that is the developer's own checkout; a worktree of its own only on
request. Go there once the tier is confirmed and the factory is checked (Step 2), and at once on resume
(Step 1). If the ticket ID only comes from Step 2b, go there right after Step 2b.
1. Run `factory start {TICKET}`, or `factory start --worktree {TICKET}` when the user asked for a
   folder of its own (to work on two tickets side by side). It prints the home's path on standard
   output. When the ticket has no home yet, it switches the checkout it runs in, `ROOT`, to the
   ticket's branch, or, with `--worktree` or `"worktrees": true` in `.factory/config.json`, creates a
   worktree beside the main checkout on it. A new branch starts at the default branch. The switch needs
   a tree without changed, staged or untracked files that git does not ignore. A ticket that has a home
   stays there, whatever the option. In a worktree it also runs the project's setup, the key `setup`
   of `.factory/config.json`, which can install packages for a minute or more: run it with the longest
   timeout that the tool allows. On exit 2, show its message and stop. It lists the files that stop a
   switch and the ways out, or it says that the setup failed: then the worktree stays, and the user
   fixes the cause there and runs `factory start {TICKET}` again.
2. Compare the path with `ROOT`, both through `cd "<dir>" && pwd -P`.
   - The same: go on here. `ROOT` may just have been switched to the ticket's branch, so its files can
     differ from what you read before: read again what you need.
   - Different: write the context file in the home, `{home}/.claude/workflow/{TICKET}-context.json`,
     as in Step 3 (with the tier, and the Jira state if Step 2b ran; keep the keys of a file that is
     there already). If the arguments hold a description, save it there too, under the key
     `description`, as a JSON string; it replaces one that is there already. Without one, leave the
     keys as they are, so an earlier `description` is kept. Tell the user to end this session and run
     `factory design {TICKET}` in a terminal, in any folder of the repo (no `cd` needed). It starts
     a new session in the home, which goes on from the context file and its description. If images
     were attached, tell them to attach those again in the new session, because they are not saved.
     Then stop: this session writes nothing more.

If `roadmapFile` is set, the file exists and it has an entry for the ticket, use it to supplement (never
override) the user's description.

## Step 1: Resume or start

Find the spec with the glob `{specDir}/{prefix}/{ticket-lower}-*.v*.md`, without names that end in
`.close.md`: the highest version, compared as a number. `docPath` in the context file is only
information.

- **A spec exists and has a close record** (`<spec without .md>.close.md`): say that the ticket is closed.
- **A spec exists without a close record.** Check the factory and go to the ticket's home (Step 0).
  When the home is `ROOT`, find the spec again with the glob above: `factory start` may have switched
  `ROOT` to a branch with another version of it. If no spec is left without a close record, go by the
  case that fits now. Then run `factory status {TICKET}` in `ROOT`. It changes nothing. Go by its exit
  code and by what it prints; the first of these that applies decides:
  1. It exits with 2. If the spec has no approval file and the message is about the spec itself, the
     spec is half written: resume the design (below). If it has one and does not parse, see "The
     approved text was changed" below. Any other message, such as an unreadable build report: show it
     and stop.
  2. A build is running: say so, and stop.
  3. A newer version or build is on another branch: tell the user which branch, or which worktree has it
     (`git worktree list`), and stop.
  4. The branch is for a version that is not written yet, or the build stopped (it prints the ways on):
     read `references/stopped-build.md` and follow it.
  5. The spec has an approval file, but its text is another one than was approved: see "The approved text
     was changed" below.
  6. The commits do not fit this version: read `references/stopped-build.md` and follow it.
  7. A build of this text passed: point at `factory close {TICKET}`, in a terminal. If the report could not be committed,
     give the build command that it prints instead.
  8. Not approved, and there is no approval file: resume the design (below).
  9. Approved and not started: give the build command that it prints, with the files to commit or put
     away first if it names any. If the user wants to change the approved plan, read
     `references/stopped-build.md` and go to "Write the new version" there.

  **Resume the design.** Read the spec and the files it references, then tell the user in a few
  sentences where things stand: which gates are met, what is open. Continue from there. If every gate
  is ticked, only `factory approve` is missing: give the hand-over of Step 8 again.

  **The approved text was changed.** An approved spec is never edited, so never go on editing it. Show
  the message and offer two ways (AskUserQuestion):
  - *Restore the approved text* with `git checkout <commit> -- <spec>`. `<commit>` is the one that last
    changed the approval file (`git log -1 --format=%h -- <approval file>`). If the approval was never
    committed, git does not have the approved text: say so, and offer only the other way.
  - *Keep the changed text as the next version.* Copy it to the next version's file name, and set
    `version` and the line `Changed from version <n>:` there. Restore the approved text as above, if git
    has it. Then run `factory status {TICKET}` again. If it says that a new version needs another branch
    or a clean tree, follow "Correct the plan" in `references/stopped-build.md`; else go to "Write the
    new version" there.
- **No new-format spec here, but one on another branch.** A spec lives on the ticket's branch, in its
  home, so look there before the next two cases. Run
  `git log -1 --branches --remotes --not HEAD --format=%h -- '{specDir}/{prefix}/{ticket-lower}-*.v*.md'`.
  If it prints a commit, check that `git ls-tree -r --name-only <commit> -- {specDir}/{prefix}/` lists the
  spec. If so, check the factory and go to the ticket's home (Step 0). When the home is another folder, that
  sends the user there. When the home is `ROOT`, `factory start` may just have switched `ROOT` to the branch
  with the spec: find the spec again with the glob above. If it is there now, go on with "A spec exists
  without a close record" (or "has a close record"), without running `factory start` again. If it is still
  not there, list the commit's branches with `git branch -a --contains <commit>`, tell the user which branch
  has the spec, and stop. If `ls-tree` does not list it, the spec was removed there after
  its close: say so and stop. Do not start a second spec.
- **Only an old-format doc exists** (see Step 0). Tell the user, read it as input, like a
  discovery, and go on with Step 2 to write a new-format spec. Ask the user before deleting the old
  file.
- **Nothing exists on any branch:** start at Step 2. If the context file has a `tier` already (a
  session before this one went to the home), the tier is confirmed: check the factory and go on with
  Step 2b, or with Step 3 when Step 2b ran then (the context file has a `jira` object).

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

For **medium** and **large**: check the factory now (Step 0), go to the ticket's home (Step 0), then go
on with Step 2b.

For **small**: no doc. Run Step 2b first if `jira.enabled`. State the files you intend to touch
and why (if Jira is active, also post a one-line comment on what will change; see Comments in
`jira.md`), then implement
directly in this session, following the project's rules (`AGENTS.md`, or `CLAUDE.md` where that
folder has no `AGENTS.md`, and `.claude/rules/`), with tests. Stop using this
skill's remaining steps. If Jira is active, finish by commenting a short summary (`Design:`
label, 2 lines at most) and transitioning to `statuses.inReview` (no `factory close` runs for small tickets); Jira
state is session-only, nothing is written to a context file. Escalate to medium if the change
turns out bigger than it looked.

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

## Step 3: Create the spec early

For medium and large:

1. **Write the context file** at `{ROOT}/.claude/workflow/{TICKET}-context.json` (Step 0), in the
   ticket's home. This phase's token usage is recorded against this file, and the close session of
   `factory close` reads it there. If the file already exists, update the keys below and keep the others, such as
   `tokenUsage`.
   ```json
   {
     "featureId": "{TICKET}",
     "docPath": "{spec path, relative to repo root}",
     "specDir": "{specDir}",
     "tier": "medium | large",
     "lastPhase": "wf-design",
     "jira": {"commented": [], "skipped": [], "disabled": false, "noIssue": false}
   }
   ```
   The `jira` object is written only when `jira.enabled`; fill it from the Jira state held in
   memory since Step 2b (`commented` includes `started` and any `description-updated-start`;
   `statuses` only if an override was saved). See `Ticket state` in `jira.md`.
2. Check that the home has the factory's files in `HEAD`, both, always. A branch that existed before
   (on `origin`, for example) may lack commits that the main checkout has:
   - `git cat-file -e HEAD:.factory/guardrails.json` succeeds.
   - The `specDir` in `git show HEAD:.factory/config.json` is the `specDir` of Step 0. Without the file or
     the key it is `docs/specs`. Check this also when Step 0's `specDir` is `docs/specs`: the branch may
     still have an older config that names another one.

   If one fails, ask the user which branch has the file (usually the default branch), and look for its
   commit with `git log -1 --format='%h %s' HEAD..<that branch> -- <file>` in `ROOT`:
   - There is one: tell the user that this commit is not on the ticket's branch, and offer to run
     `git merge <that branch>` in `ROOT`, which also brings that branch's other commits.
   - There is none for `.factory/guardrails.json`: go on; Step 4 offers to write it.
   - There is none for `.factory/config.json`: offer to write it in `ROOT` as in Step 0, for the user
     to commit there.

   Do not write the spec before the `.factory/config.json` in `HEAD` is right: being right only in the
   working tree is not enough, because the build refuses an uncommitted config.
3. Run `factory template` and read all of it, once: its questions and "How to write it" are the
   rules of the format. Create `{specDir}/{prefix}/{ticket-lower}-{short-name}.v1.md` from the
   template inside its one fence of four backticks marked `markdown`, without the comments and with
   `id` filled in. After `# <title>` the sections come in this order:
   1. `## Design gates` (extra)
   2. `## Problem`
   3. `## Context` (extra)
   4. the template's other sections in the template's order, `## Plan` to `## Chunks`
   5. `## Alternatives` (extra)
   6. `## Decisions log` (extra)
   7. `## Open questions`

   Add nothing to the template's frontmatter: no status, tier, model or date. The tier is in the
   context file. The factory lists the extra sections but does not read them. They look like this:
   ```markdown
   ## Design gates
   - [ ] 1. Problem stated and agreed
   - [ ] 2. Assumptions challenged
   - [ ] 3. First design proposed by Claude, argued to a choice
   - [ ] 4. Alternatives recorded
   - [ ] 5. File-level plan and acceptance criteria
   - [ ] 6. Goldfish clean (large: critic clean too)

   ## Context
   How the relevant parts of the system work today, with file references. Only what a reader needs
   to understand this change.

   Discovery this comes from: <path to the snapshot> (or none)

   Earlier specs this builds on, with what each still says that matters here:
   - <TICKET> (`<path>`): <what it decided>. <replaced by this | changed by this: <what> | still holds>

   ## Alternatives
   ### <Option>
   What it was, the argument, and why it lost.

   ## Decisions log
   - <YYYY-MM-DD>, <user or Claude>: <what was decided, or what a review round found>
   ```
   Replace the example lines as the design takes shape. None may be left when the first goldfish
   reads the spec.
4. If images were attached, save them under `{specDir}/{prefix}/{ticket-lower}-assets/` and transcribe
   every label, arrow and annotation into the spec's Context section. Chat images don't survive
   the session; the transcription is what the Goldfish and the builder will see.

Update the spec whenever a decision is made, an assumption is settled or an alternative is
rejected, and note it in the Decisions log. A decision that lives only in the conversation is lost
at compaction. The test: if this session died now, could a fresh one resume from the spec?

**Drafts are commits.** Before every hand-over (Step 8), and before you suggest that the user goes on in
a fresh session (started with `factory design {TICKET}` in a terminal), commit the ticket's changed design output, so that others can read the draft on the
branch. The paths are the spec, its assets folder `{specDir}/{prefix}/{ticket-lower}-assets/` and the
ledger `{specDir}/token-ledger/{TICKET}.csv`, those of them that exist. If
`git status --porcelain -- <paths>` prints nothing, there is no commit. Otherwise, in `ROOT`:
```bash
git add -- <paths> && git commit -m "{TICKET} Draft version {n}" -- <paths>
```
`{n}` is the spec's `version`. Commit only those paths, nothing else that is uncommitted. Never push:
the user pushes the branch to share a draft.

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
- **Don't guess about the system.** If you are unsure how something works, say so and either
  read the code or dispatch the researcher. Wrong beliefs about the system at this stage turn
  into wrong code later. Load-bearing claims go in Assumptions: `verified` with the source that
  someone looked at, or `accepted` by the user, with what happens if it is wrong.
- **Read the history.** Earlier specs say why the code is the way it is. Find the ones for the
  area you are changing: tickets in `git log --format=%s -- <files>` for the files in Context,
  then their specs under `{specDir}/*/` (and `{legacyDocDir}`), plus a grep of `{specDir}` for
  those paths. Read them as history, not as the current truth, and never edit them; the code wins
  when they disagree. Two places say what still holds: an old-format spec's As-built, which
  overrides its Plan, and the close records of later tickets, with lines like `supersedes <ID>` and
  `changes <ID>` (grep `{specDir}` for them in `*.close.md`). List the specs you relied on under
  Earlier specs in Context. If this design replaces or changes an earlier spec, say so there, and
  what; the close session of `factory close` records it in this ticket's close record.
- **Record the losers.** Every rejected option goes in Decisions (`D<n>: X over Y, because Z`) and,
  with the argument, in Alternatives. This prevents the same idea from being re-proposed during the
  build.
- **Respect the project's rules.** The design must be implementable without breaking
  the project's rules: `AGENTS.md`, or `CLAUDE.md` where that folder has no `AGENTS.md`, and
  `.claude/rules/*.md`. If it can't be, that is a decision for the user, recorded
  in the doc.
- **Chunk for review.** A chunk is one commit: one logical, reviewable change that passes every
  check on its own. Its file lines are a permission, so list every file it creates, changes or
  deletes; the builder can change nothing else. `covers:` names its criteria, and its title is the
  commit subject. Tests live in the same chunk as the code they cover.
- **Give every criterion a check.** It names one from `## Checks` or `.factory/guardrails.json`, or
  is `manual`. The check of a `new` criterion must fail before the build. It must also fail without
  the chunk's non-test files: in the chunk where it becomes due, the factory sets every file that does
  not match `testPaths` in `.factory/guardrails.json` back to the state before the first chunk that
  covers it, and fails the chunk when the check still passes. So a check's code and its tests belong
  in the same chunk, or the code in an earlier chunk that also covers the check, and a check that
  depends on nothing the spec changes, such as a `grep` for a text that is there already, does not
  fit a `new` criterion. This needs `testPaths`; without it, there is no proof and `factory check`
  says so.
- **Find the impact by searching.** Search the repo for every name that is removed or redefined:
  code, tests, scripts, docs. Each mention is in a chunk, or has a reason to stay under Impact.
- **Let the factory check the spec (gate 5).** Whenever the chunks, checks or criteria change, run
  `factory check {TICKET} --run-checks` in `ROOT`, show the user the
  problems, and fix the spec. Gate 5 passes only when it exits 0. The command runs the spec's own
  checks without asking, so show the user new check commands first. It needs a committed
  `.factory/guardrails.json`; if there is none, offer to write one
  (`{"version": 1, "checks": []}` when the project has no check commands) for the user to commit.
- **Jira: `design-chosen`.** If Jira is active, once gates 3 and 4 are met post `design-chosen`
  (the approach and one line per rejected alternative). Skip if already in `jira.commented`; after posting, record the key there.

**Long check runs.** Before `factory check --run-checks`, let `T` be the sum of the `timeoutSec` of
every project check in `.factory/guardrails.json` and every spec check (600 each when not given) plus
60 seconds. If `T` is 540 or less, run it in the foreground with the Bash `timeout` set to `T`
seconds (`T × 1000` ms); otherwise use `run_in_background` and wait for the completion notice,
without polling.

## Step 5: Dispatch subagents

Subagent reports land back in this context, so keep briefs precise and demand compact output.
The plugin ships these agents as `phiwer:researcher`, `phiwer:goldfish`, `phiwer:critic`.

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

**Lens critics (medium and large, opt-in).** Read `references/critic-lenses.md` and, if `lensFile`
is set, that file too. If `lensFile` does not exist, say so and use the bundled lenses.

- Bundled lenses: if the design has risks that match, propose up to two.
- The project's own lenses do not count against that limit: propose every one whose "Use when" fits.

Give one line of reason for each, and add only those that the user confirms. They run alongside the
general critic. Copy the chosen lens's checklist into the brief yourself; the critic never reads
`lensFile`. Brief each lens critic with:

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

Run the goldfish first; there is no point critiquing a doc that cannot be understood. Loop:
fix the doc, spawn a *new* goldfish or critic (never reuse one; it is no longer a goldfish),
and stop when the goldfish's guess-list is empty or trivial and the critics return no blocker
or major findings. A second critic round reruns only the critics that found blockers or majors. **Respect the round caps in `references/tiers.md`**: when a cap is hit, stop
and hand the residue to the user instead of looping again.

## Step 6: Triage findings with the user

Critic findings are input to the user's judgment, not instructions. Present them grouped by
severity with your own recommendation for each: accept, reject with reason, or needs the
user's call. Record accepted changes in the spec, and rejected options in Decisions and
Alternatives. Residue that the user accepts goes in the Decisions log, not under Open questions: a
spec with an open question cannot be approved. Expect a fair share of findings to be noise;
filtering is the point.

## Step 7: Approval

Only the user approves. When all gates for the tier are met, summarize the design in a few
lines (problem, chosen approach, chunk list) and ask for approval via AskUserQuestion. Each time
you ask, offer a choice to open the spec first in the user's own viewer.

**Open the spec.** When the user picks it, run `factory view {TICKET}` and pass on what it printed,
the path included, then ask the same question again. Do so whether it opened the spec, said that
there is no desktop, or failed with exit 2. Comments that come back go straight into the session as
usual.

The user may have edited the file in the viewer. So after every answer that follows an opening, read
the spec again before you do anything else with it. If the text changed, say in a line or two what
changed. The edits are the user's own, so a yes covers them, unless you see a problem in them: then
say so and ask again.

On yes:

1. Tick the gates and note the approval in the Decisions log.
2. Run `factory check {TICKET} --run-checks` once more (see "Long check runs" in Step 4). It must
   exit 0. If it does not, fix the spec, and ask again if the fix changes what the user agreed to.

Do not run `factory approve`, not with `--yes` either. The approval records who decided, so the
person runs it in a terminal.

**Jira, on approval.** If Jira is active, offer once a second refresh of the ticket's description
to match the approved scope (`jira.md` "Refreshing an existing ticket", key
`description-updated-approved`; skip if already in `jira.commented`; record the key after posting that comment). Then post `approved`
(problem, approach, chunk list, doc path, and that the design was agreed in the session, with
`factory approve` and the build to follow) and record the key. From version 2 on, the key is
`approved-v<n>` instead, with what the build found and what changed. Across a whole design this is about
4-6 comments.

## Step 8: Record and hand off

1. Record token usage. Use phase key `wf-design`, or `wf-design-s2`, `-s3`… if the context
   file's `tokenUsage` already has a `wf-design*` entry (resumed planning):
   ```bash
   TU="{SKILL_DIR}/../../scripts/record-token-usage.py"  # {SKILL_DIR} = the "Base directory for this skill" shown when this skill loaded
   if [ -f "$TU" ]; then
     python3 "$TU" --phase {phase-key} --context "{ROOT}/.claude/workflow/{TICKET}-context.json" --ledger-dir "{ROOT}/{specDir}/token-ledger" --ticket "{TICKET}"
   else
     echo "token-usage: script not found, skipping (best-effort)"
   fi
   ```
   Also do this, and commit the draft, before suggesting the user continue planning in a fresh
   session, which they start with `factory design {TICKET}` in a terminal.
2. Commit the draft ("Drafts are commits" in Step 3).
3. Run `git status --porcelain` in `ROOT`. Design output that is still uncommitted is committed by
   `factory approve`; files under `.claude/workflow/` and `.claude/worktrees/` don't matter. Any other
   uncommitted file makes the build refuse: list those and ask the user to commit or stash them first.
4. Display, with `{branch}` the branch that is checked out in `ROOT`:
   > Spec ready: `{path}`, committed on `{branch}`. In a terminal, in any folder of the repo:
   > `factory approve {TICKET}` (it runs the checks, asks you and commits the approval), then
   > `factory build {TICKET}`. After the build, `factory close {TICKET}`, in a terminal.
   >
   > The builder's model is set in `.factory/config.json`, or for one run with
   > `--worker builder=<name>`.

Do not start implementation in this session for medium or large tiers, and do not offer it via
AskUserQuestion. If the user explicitly insists, say that it defeats the cost split and the
final goldfish test, then comply.
