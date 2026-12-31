---
name: wf-discover
description: Discovery before design. Explores and communicates a fuzzy feature idea with engineers and product people - what it is, which workflows, actors and systems it touches - in a dated discovery doc with rendered diagrams (Mermaid/Graphviz, drawn by a diagrammer subagent), tested by an outsider subagent for comprehension, and ending in proposed tasks ready for /wf-design. Optional step before /wf-design. Use when the user wants to explore, discover or communicate an idea, says "let's discover", asks for diagrams of a feature idea, or resumes a discovery by its slug.
argument-hint: "[slug to resume, or a description of what to discover]"
allowed-tools: Read, Glob, Grep, Bash, Write, Edit, Task, AskUserQuestion
model: opus
---

<!--
Model: Opus, deliberately. Discovery is low-volume, high-judgment conversation: framing an idea,
arguing scope and cutting it into tasks. The volume-heavy parts are delegated: diagrams to the
diagrammer (Sonnet), which renders, looks at the PNG and retries in its own throwaway context, so
render errors and image tokens never land here (every image Read in this session would be paid
again as cache-read on every later turn); code reading to researchers; the comprehension test to
the outsider. Do not draw diagrams, Read PNGs or read code in depth in this session.
-->

# Discover a feature idea

This session is the **Elephant** again: it holds the conversation and every argument. The
**discovery doc** is the durable state, and the diagrams next to it are how the idea is
communicated. Anything this session knows but the doc does not say is invisible to the team, to
`/wf-design` and to a future session that resumes the discovery.

The audience is engineers **and** product people. A product manager must be able to understand
the idea from the summary and the product-level diagrams alone, without reading code.

Discovery is keyed by a feature **slug**, not a ticket, because tickets usually don't exist yet.
It can end in N proposed tasks; each becomes one `/wf-design` run that reads the discovery doc as
input. Concluding without tasks (the idea was dropped or is not ready) is a valid outcome.

## Input

$ARGUMENTS

## Files and snapshots

`{SKILL_DIR}` = the "Base directory for this skill" shown when this skill loaded. Its files:
- `{SKILL_DIR}/references/discovery-template.md`: the doc template.
- `{SKILL_DIR}/references/diagram-catalogue.md`: the diagram kinds, shared style and render
  rules. Pass its absolute path to every diagrammer; read its Kinds table and "Fallback rules"
  yourself when choosing kinds and languages.

Layout, under `{discoveryDir}` (Step 0):
```
{discoveryDir}/<slug>/
  2026-12-07-discovery.md                the narrative doc (a snapshot)
  2026-12-07-workflow.mmd  .svg  .png    before/after workflow           (required)
  2026-12-07-system-map.mmd .svg .png    systems/modules, new vs changed (required)
  2026-12-07-sequence-<topic>.mmd .svg .png   optional, from the catalogue
  2026-12-09-discovery.md                a later iteration: new snapshot, `previous:` links back
  2026-12-09-workflow.mmd .svg .png      only diagrams revised that day get a new date
```

**File names**: `{YYYY-MM-DD}-{kind}[-{topic}].{ext}`, `kind` from the catalogue. `sequence` and
`state` always carry a topic or entity: `{date}-sequence-{topic}`, `{date}-state-{entity}`.
Other kinds get a `-{topic}` suffix only when the kind is drawn more than once. Every diagram
gets source + SVG + PNG when a renderer for its language exists.

**Snapshots.** Revisions are new dated files; old files stay, so links never break and the
evolution of the idea stays visible.
- The latest snapshot is the lexicographically last `*-discovery.md` in the folder.
- A new dated copy is made only when the session is about to change the doc or a diagram, not
  for a session that only answers questions.
- On that first edit, if the latest snapshot's date is before today: copy it to
  `{today}-discovery.md`, set `date:` to today, `previous:` to the old file name and
  `status: exploring`, and edit the copy. Embed links are copied as they are, so they keep
  pointing at the older-dated diagram files until a diagram is revised.
- If the latest snapshot is from today, edit it in place (set back to `exploring` if it was
  `concluded`).
- Each session that edits the doc adds one line to its Revision log.
- Older snapshots are never edited.

**Diagram revisions.** Every diagrammer dispatch writes files with **today's** date; a file of
that name is overwritten (same-day revision). After a dispatch for a kind the doc already embeds
under an older date, update that embed (SVG, PNG and source links) in today's snapshot to the
new file names. The doc always points at the **latest** version of each diagram.

**Embeds.**
- Rendered: `![<title>](<file>.svg)`, then, if the diagrammer returned a `Caption legend:`, that
  legend as a caption line, then the line `[PNG](<file>.png) · [source](<file>.mmd|.dot)`.
- NOT_RENDERED: a fenced `mermaid` block holding the source, then `[source](<file>.mmd)`.
- When a later run renders it (Step 1), replace the block with the image embed in the snapshot
  being edited. The source link is how Step 1 finds the sources.
- One dispatch may return several files (the diagrammer split a diagram over ~15 nodes into
  `-{topic}` parts): embed each one.

## Step 0: Config

Read `.claude/workflow/project-config.json` (defaults if absent):
- `discoveryDir` = `docs/discovery`
- `specDir` = `docs/specs` (for the token ledger and for ID lookup in Step 8)
- `roadmapFile` = unset. Optional, relative to the repo root.

Run `git worktree list 2>/dev/null | head -1 | awk '{print $1}'` → `GIT_MAIN_ROOT`.

Detect renderers: `command -v mmdc` and `command -v dot` → `mmdc=yes|no`, `dot=yes|no`. If
neither is present, tell the user once: diagrams will be written as Mermaid source and embedded
as `mermaid` blocks (GitHub and most IDEs render them), and a later run renders them after
`npm install -g @mermaid-js/mermaid-cli` (and optionally Graphviz).

No worktree: discovery writes docs only, on the current branch.

## Step 1: Resume or start

Parse the arguments (slugs are always one kebab-case token):
- **Empty**: ask what to discover.
- **First whitespace-delimited token equals an existing folder** `{discoveryDir}/<token>/`, and
  nothing follows: resume.
- **First token equals an existing folder and more text follows**: ask (AskUserQuestion)
  "Resume `<slug>` or start a new discovery?", because a description can start with a word that
  is also a slug. On resume, the rest of the arguments is new input for this iteration; on new,
  the whole argument is the description.
- **No match**: new discovery; the whole argument is the description.

**Resume**: read the latest snapshot and the sources of the diagrams it embeds (found via the
`[source](...)` links). Summarise in a few sentences where it stands: status, open questions,
tasks. Then, if a renderer is now present for a diagram that has a source but no SVG/PNG,
dispatch a diagrammer to render it (this is an edit: snapshot rules apply) and replace its
`mermaid` block with the image embed.

**Start**: propose a slug (kebab-case, 2–4 words) and confirm it with AskUserQuestion. If
`{discoveryDir}/<slug>/` already exists, never overwrite it: ask whether to resume it or pick
another slug. Create
`{discoveryDir}/<slug>/` and `{today}-discovery.md` from `references/discovery-template.md`,
headings and frontmatter only, `status: exploring`, `previous:` empty.

## Step 2: Context file

If absent, write `{GIT_MAIN_ROOT}/.claude/workflow/discovery-{slug}.context.json`, so token usage
can be recorded. The name deliberately ends in `.context.json`, not `-context.json`, so that
`/wf-build` and `/wf-clear-context`, which glob `*-context.json` for tickets, never see it. The complete file:
```json
{
  "featureId": "discovery-{slug}",
  "docPath": "{snapshot path, relative to repo root}",
  "specDir": "{specDir}",
  "lastPhase": "wf-discover"
}
```
The token script adds a `tokenUsage` object keyed by phase itself. On resume, update `docPath`
whenever a new snapshot is created.

## Step 3: Understand

How to behave:
- **Interrogate before drawing**: who is it for, what goes wrong today, what does success look
  like, what is out of scope, which systems are involved. A few pointed questions at a time,
  not a twenty-item dump.
- **Propose the first framing yourself**: the summary and the content of the two required
  diagrams (`workflow`, `system-map`) in prose, rather than waiting for the user's.
- **Disagree usefully.** Before agreeing with a claim or proposal, state the strongest objection
  to it. If there is none, say so briefly and move on.
- **Don't guess about the system.** Dispatch researchers rather than reading code in depth here.

**Dispatch researchers early** (`phiwer:researcher`), one question per area (current flow,
modules involved, existing similar features), all in one message so they run in parallel, and
in the background when the dispatch tool offers it (`run_in_background`), so the code is mapped
while the user answers. The brief has exactly these three fields, nothing else:
```
Question: <one specific question>
Scope: <directories/files to look in>
Why it matters: <one sentence, so it knows what evidence is relevant>
```
Researchers write no files. Merge their reports, when they arrive, into section 7 of the doc
with the `file:line` references they gave. Drawing `system-map` waits for them.

## Step 4: Draw

Choose the kinds from the catalogue: `workflow` and `system-map` always, others when they help
(`task-plan` when there are 3+ tasks, Step 6). Write one brief per diagram and dispatch the
independent ones in parallel (`phiwer:diagrammer`). The brief, verbatim in shape:
```
Kind: <catalogue kind>
Audience: product | interaction | engineering
Must show: <prose: elements, relations, grouping, which parts are new/changed/unchanged>
Language: mermaid | graphviz
Output: <absolute dir>/<YYYY-MM-DD>-<kind>[-<topic>]      (it adds .mmd/.dot, .svg, .png)
Renderers: mmdc=<yes|no> dot=<yes|no>
Catalogue: <absolute path to references/diagram-catalogue.md>
```
- `Kind:` is the bare kind (`sequence`, `state`, `workflow`, ...); the topic or entity goes only
  in `Output:`. `Output` uses today's date.
- **You set `Language:`**, from the catalogue and the renderer rules; the diagrammer never
  switches it. Mermaid-only kinds (sequence, state, mindmap, gantt) are always Mermaid. A
  `system-map` is Graphviz only when `dot=yes` and `mmdc=no`, or when it has more than ~15
  nodes and `dot=yes`; with `dot=no` it is Mermaid and split by topic if large. With no
  renderer at all, everything is Mermaid so the doc can embed a `mermaid` block.
- `Must show` carries the content, not the style: the catalogue owns colours, legend and titles.

The diagrammer reports `RENDERED | NOT_RENDERED | FAILED` with the files written. Embed the
results as in "Embeds" above. Any Mermaid diagram on a machine with only `dot` (Mermaid-only
kinds, and every kind but `system-map`, which the catalogue gives as Mermaid) comes back
NOT_RENDERED: embed the `mermaid` block and tell the user once. On FAILED, read the error line,
fix the brief if it was the cause, and redispatch once; otherwise embed the source as a
`mermaid` block and note it under Open questions.

Tell the user the PNG paths to look at. **Do not Read the PNGs yourself** by default: the
diagrammer has already checked them, and every image read costs tokens on every later turn.
Iterate on the user's feedback with a new diagrammer dispatch per revision, with today's date.

## Step 5: Keep the doc current

After every decision, update the doc (snapshot rules apply): decisions and the alternatives that
lost with why, open questions, scope, and the Revision log line for this session. The test: if
this session died now, could a fresh one resume from the doc?

## Step 6: Draft tasks

Propose the split into tasks. Per task: a title, a 2–4 sentence description that can be passed
to `/wf-design` as is, dependencies, a suggested tier (medium or large), and the diagrams it
relates to. Argue the split with the user. Draw `task-plan` when there are 3+ tasks. Write the
tasks into the Proposed tasks section with the ID column empty.

A discovery may stop before this step: if the idea is dropped or not ready, record the reason in
the Summary, set `status: concluded` and go to Step 9.

## Step 7: Outsider test

When the doc, the diagrams and the drafted tasks feel complete, dispatch a **new**
`phiwer:outsider` with only the snapshot path, never a summary or extra context:
```
Doc: {snapshot path}
```
Without a renderer it still runs: it reads the embedded `mermaid` blocks instead of PNGs.

Fix what it misunderstood, in the doc or with a diagrammer redispatch. Run one more round, with
a new outsider, only if the first found real gaps (verdict GAPS or UNCLEAR with substantive
confusions). Cap: 2 rounds. Residue goes to Open questions, with the user's OK.

## Step 8: Finalise tasks

If `roadmapFile` is set and the file exists, read it:
- **IDs.** If it contains IDs matching `[A-Z]+-\d+` (case-insensitive; spec file names are lower
  case), the next free ID for a prefix is the highest number for that prefix found in the
  roadmap file or in spec file names under `{specDir}/*/` and `{specDir}/archive/*/`, plus one, counting up per task.
  With several prefixes in the roadmap, ask the user which one. IDs are written upper case.
- **No IDs**: entries are a title and description without an ID.
- Show the exact entries, mimicking the file's existing entry format and placed where its other
  open items are (or at the end). Each entry links to the discovery snapshot. Write only after
  the user confirms, in one AskUserQuestion.
- On confirmation, append the entries and write the confirmed IDs into the Proposed tasks
  table. If the user declines, write nothing to the roadmap and leave the ID column empty.

Without a roadmap, the tasks stay in the doc only. Set the doc's `status: concluded`.

## Step 9: Record and hand off

1. Record token usage. Phase key `wf-discover`, or `wf-discover-s2`, `-s3`, … when the context
   file's `tokenUsage` object already has a key starting with `wf-discover` (the next number
   after the existing ones):
   ```bash
   TU="{SKILL_DIR}/../../scripts/record-token-usage.py"  # {SKILL_DIR} = the "Base directory for this skill" shown when this skill loaded
   if [ -f "$TU" ]; then
     python3 "$TU" --phase {phase-key} --context "{GIT_MAIN_ROOT}/.claude/workflow/discovery-{slug}.context.json" --ledger-dir "{specDir}/token-ledger" --ticket "discovery-{slug}"
   else
     echo "token-usage: script not found, skipping (best-effort)"
   fi
   ```
   Also do this before suggesting the user continue the discovery in a fresh session.
2. **Do not commit.** List every file written or changed this session (snapshot, diagram
   sources/SVG/PNG, roadmap) so the user can commit them.
3. Display, per task:
   - with an ID: `/phiwer:wf-design {ID} {title}: see {snapshot path}`
   - without: `/phiwer:wf-design <your ticket ID> {title}: see {snapshot path}`

   For a discovery concluded without tasks, show the snapshot path and the reason instead.
