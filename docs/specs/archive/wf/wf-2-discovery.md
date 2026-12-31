---
title: Discovery skill
ticket: WF-2
status: built           # draft | approved | built | superseded. Only the user sets approved.
superseded-by:       # set by /wf-close of the ticket that replaces this one
structure: legacy
tier: medium         # medium | large
implementer: opus    # opus | sonnet. sonnet for routine, tightly specified tickets; see /wf-build.
implementer_effort: medium  # low | medium | high | xhigh. Raise only for high-stakes tickets.
updated: 2026-12-07
---

# Discovery skill

## Gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too)

## Problem
The workflow starts at `/wf-design`, which assumes the work is already one ticket with a known
scope. Before that, there is often a fuzzier idea that has to be understood and communicated,
to engineers and to product people alike: what the feature is, which workflows, actors and
systems it touches, and how it splits into tickets. Today that happens in chat, where it is
lost, or in a design doc too early. Discovery produces dated, visual, shareable artifacts that a
team can iterate on, ending in tasks ready for `/wf-design`. (Agreed with the user 2026-12-07.)

## Context
The plugin lives in `phiwer/` (manifest `phiwer/.claude-plugin/plugin.json`, version 2.10.0).
Skills are `phiwer/skills/<name>/SKILL.md` with frontmatter `name`, `description`,
`argument-hint`, `allowed-tools`, `model`; agents are `phiwer/agents/<name>.md` with `name`,
`description`, `tools`, `model`. Users invoke skills as `/phiwer:<name>`.

- `/wf-design` (`phiwer/skills/wf-design/SKILL.md`): the per-ticket entry point. It reads
  `.claude/workflow/project-config.json` (`specDir`, `designTemplate`, `roadmapFile`,
  `deleteSpecOnClose`, `worktreesEnabled`), writes a context file
  `.claude/workflow/{TICKET}-context.json` and a spec `{specDir}/{prefix}/{ticket-lower}-{short-name}.md`,
  and dispatches `researcher`, `goldfish` and `critic` subagents. Attached images go to
  `{specDir}/{prefix}/{ticket-lower}-assets/`.
- `/wf-init` (`phiwer/skills/wf-init/SKILL.md`) writes `project-config.json` (around line 319) and
  prints a summary of paths (around line 465).
- Token usage: `phiwer/scripts/record-token-usage.py` takes `--phase`, `--context`,
  `--ledger-dir`, `--ticket`; any ticket string works, because it is sanitised into the file name
  `<ledger-dir>/<ticket>.csv` (`_ledger_file`, line 318).
- `README.md` documents the flow, the config keys and the agents.

Earlier specs this builds on:
- none (the repo had no specs when this was designed; WF-1, the Jira integration, landed on main
  in parallel and is unrelated)

## Assumptions
- Mermaid CLI (`mmdc`) and Graphviz (`dot`) are available on the author's machine (verified
  2026-12-07: mmdc 12.2.0, graphviz 14.1.4, both rendered SVG and PNG). Not guaranteed for other
  plugin users: the skill must detect them and degrade.
- Claude's Read tool shows PNG as an image but SVG only as XML text (verified 2026-12-07). Any
  visual self-check of a diagram therefore needs a PNG render.
- `mmdc` SVG output is large: a realistic 10-node flowchart with colour classes rendered to a
  207 KB SVG and a 26 KB PNG (`-s 2`) (verified 2026-12-07); a two-node chart is already 196 KB,
  so the size is mostly fixed overhead. `dot` SVG is a few KB. A discovery with 3–5 diagrams and a
  couple of snapshots adds roughly 1–2 MB to the repo. Accepted by the user as a known cost (2026-12-07).
- Mermaid `classDef` colour classes and the `title` front matter render as intended with mmdc
  12.2 (verified 2026-12-07 by rendering and viewing the PNG). A legend drawn as a separate
  subgraph is laid out as a large, loosely placed block, so the catalogue must prescribe a compact
  legend (`direction LR` inside the legend subgraph) or a legend line in the doc caption instead.

## Plan

### Position in the flow
`/phiwer:wf-discover` is an optional step before `/wf-design`. It is keyed by a feature
**slug**, not a ticket, because tickets usually don't exist yet. One discovery can end in N
proposed tasks; each becomes one `/wf-design` run, which reads the discovery doc as input.

```
 idea ──> /wf-discover <description> ──> {discoveryDir}/<slug>/ ──> proposed tasks ──> /wf-design WF-12 ...
              ▲                                │                    (+ roadmap entries)   /wf-design WF-13 ...
              └── /wf-discover <slug> (iterate)┘
```

Audience: engineers **and** product people. A product manager must be able to understand the
feature from the summary and the product-level diagrams alone, without reading code.

### Decisions (2026-12-07, with the user)
- Name: `wf-discover` (`/phiwer:wf-discover`), matching the `wf-` prefix of the other skills.
- Input: `/wf-discover <description>`. Claude proposes a slug (kebab-case, 2–4 words) and the
  user confirms it. `/wf-discover <slug>` where `{discoveryDir}/<slug>/` exists resumes that
  discovery; anything after the slug is new input for this iteration.
- Revisions are **new dated snapshots**: a doc or diagram revised on a later day is written as
  a new file with that day's date, and the old file stays, so links never break and the
  evolution of the idea stays visible. A revision on the same day overwrites that day's file.
- Committed formats per diagram: **source + SVG + PNG**. Source (`.mmd` or `.dot`) keeps it
  editable and diffable, SVG is for docs and zooming, PNG is for pasting into Slack or slides,
  and it is what the outsider agent looks at (Read shows PNG as an image, SVG only as text).
- **No renderer** available: the source is still written and embedded in the doc as a fenced
  `mermaid` block (GitHub and most IDEs render it); the user is told how to install
  `@mermaid-js/mermaid-cli`; a later run renders any diagram that has a source but no SVG/PNG.
- Diagrams come from a **catalogue layered by audience** (below), with two required minimums.
- **No commits**: like `/wf-design`, the skill does not commit; it lists the files it wrote.
- **Outsider** comprehension test runs before tasks are finalised: at most 2 rounds.
- **Tasks**: always in the doc's Proposed tasks section. When `roadmapFile` is set and the file
  exists, also appended there. If the roadmap uses IDs (`[A-Z]+-\d+`), the next free IDs are
  proposed and the user confirms them before anything is written.

### Output layout
`{discoveryDir}` = `discoveryDir` in `project-config.json`, default `docs/discovery`.
```
docs/discovery/<slug>/
  2026-12-07-discovery.md                the narrative doc (template: discovery-template.md)
  2026-12-07-workflow.mmd  .svg  .png    before/after workflow        (required)
  2026-12-07-system-map.mmd .svg .png    systems/modules, new vs changed (required)
  2026-12-07-sequence-<topic>.mmd .svg .png   optional, from the catalogue
  2026-12-09-discovery.md                a later iteration: new snapshot, `previous:` links back
  2026-12-09-workflow.mmd .svg .png      only diagrams revised that day get a new date
```
File names: `{YYYY-MM-DD}-{kind}[-{topic}].{ext}`, `kind` from the catalogue, `topic` only
when a kind is used more than once. The doc embeds each diagram's SVG with a relative link
(`![...](2026-12-07-workflow.svg)`), and below it links the PNG. The doc always points at
the **latest** version of each diagram, which may carry an older date than the doc.

The "latest snapshot" of a discovery is the lexicographically last `*-discovery.md` in the
folder. On resume, if that file's date is before today, the first edit of the session copies it
to today's date, sets `previous:` to the old file name and `status: exploring`, and edits the
copy. Embed links are copied as they are, so they keep pointing at the older-dated diagram files
until a diagram is revised. If the latest snapshot is from today, it is edited in place (and set
back to `exploring` if it was `concluded`).

Every diagrammer dispatch writes files with **today's** date. If a file of that name exists it is
overwritten (same-day revision). After a dispatch for a kind the doc already embeds under an
older date, the session updates that embed (SVG and PNG links) in today's snapshot to the new
file names. Older snapshots are never edited.

### Diagram catalogue (`references/diagram-catalogue.md`)
Grouped by audience. Each entry: kind (the file-name `kind`), when to use it, the source
language, and what it must show.

| Layer | Kind | Language | Shows |
|---|---|---|---|
| Product | `workflow` (**required**) | Mermaid flowchart | the user/business workflow today and proposed, side by side or as two subgraphs; changed steps highlighted |
| Product | `system-context` | Mermaid flowchart | actors and external systems around the product, what crosses the boundary |
| Product | `scope` | Mermaid mindmap or flowchart | capabilities in and out of scope |
| Product | `task-plan` | Mermaid flowchart (or gantt) | proposed tasks, their dependencies and phasing; drawn when there are 3+ tasks |
| Interaction | `sequence-<topic>` | Mermaid sequenceDiagram | who calls whom, in what order, for one scenario, including the main failure path |
| Interaction | `state-<entity>` | Mermaid stateDiagram | lifecycle of a key entity when the feature adds or changes states |
| Engineering | `system-map` (**required**) | Mermaid flowchart; Graphviz when more than ~15 nodes | services/modules involved, coloured new / changed / unchanged, with dependencies |
| Engineering | `data-flow` | Mermaid flowchart | where data originates, is transformed and stored |

Shared style, which every diagram follows so a set reads as one:
- Colour code, identical across diagrams, with a legend on every diagram that uses it:
  **new** (green fill), **changed** (amber fill), **unchanged** (grey fill), **removed**
  (red dashed border). Exact values: new fill `#d4f4dd` stroke `#2e7d32`; changed fill `#ffe9b3`
  stroke `#b26a00`; unchanged fill `#eeeeee` stroke `#777777`; removed fill `#ffffff` stroke
  `#c62828` dashed. In Graphviz: `style=filled, fillcolor=<fill>, color=<stroke>` (removed:
  `style="filled,dashed"`), with `node [shape=box, fontname="Helvetica"]`. Defined as Mermaid `classDef new|changed|unchanged|removed` and the
  matching Graphviz node attributes, both written out verbatim in the catalogue.
- Product-layer diagrams use plain-language labels: no class, file or table names. Engineering
  diagrams may use module names and add a file path in the node label only where it helps.
- At most ~15 nodes per diagram; split larger ones by topic rather than shrinking text.
- Every diagram has a title (Mermaid `---\ntitle: ...\n---` front matter, Graphviz `label=`).
- Legend: a compact `subgraph Legend` with `direction LR` containing one node per colour class
  actually used. If the layout still pushes it into a large separate block (the diagrammer sees
  this in the PNG), drop it from the diagram and put a one-line legend in the doc caption under
  the image instead.

Render commands (in the catalogue, used by the diagrammer):
- Mermaid: `mmdc -i X.mmd -o X.svg -b white` and `mmdc -i X.mmd -o X.png -b white -s 2`.
  If mmdc fails with a Chromium sandbox error, write `{"args":["--no-sandbox"]}` to a temp
  file and retry with `-p <that file>`.
- Graphviz: `dot -Tsvg X.dot -o X.svg` and `dot -Tpng -Gdpi=150 X.dot -o X.png`.
- Renderer detection: `command -v mmdc`, `command -v dot`. Mermaid-only kinds (sequence, state,
  mindmap, gantt) cannot fall back to Graphviz. A `system-map` is written in Mermaid whenever
  `dot` is missing (with more than ~15 nodes it is split by topic instead) and in Graphviz
  when only `dot` is present. With no renderer at all, every diagram is written in Mermaid, so
  the doc can always embed a `mermaid` block.

### The session
`model: opus`. The Elephant again: it holds the conversation and keeps the discovery doc as the
durable state. It does **not** draw diagrams or read code in depth itself; it delegates both,
which keeps render errors, image tokens and file dumps out of the Opus context.

Steps of `phiwer/skills/wf-discover/SKILL.md`:
0. **Config.** Read `.claude/workflow/project-config.json`: `discoveryDir` (default
   `docs/discovery`), `specDir` (default `docs/specs`, for the token ledger), `roadmapFile`
   (optional). `GIT_MAIN_ROOT` as in `/wf-design`. Detect renderers (`command -v mmdc`,
   `command -v dot`) and tell the user once if neither is present (with the install hint
   `npm install -g @mermaid-js/mermaid-cli`). No worktree: discovery writes docs only.
1. **Resume or start.** If the first whitespace-delimited token of the arguments equals the
   name of an existing folder `{discoveryDir}/<token>/`, this is a resume (the rest of the
   arguments is new input); anything else is a new discovery. On resume:
   read the latest snapshot and the sources of the diagrams it embeds, summarise where it stands
   (status, open questions, tasks) in a few sentences. Then render any diagram that has a source
   but no SVG/PNG if a renderer is now present. Otherwise → start: propose a slug, confirm it
   (AskUserQuestion), create the folder and today's doc from `references/discovery-template.md`.
2. **Context file.** Write `{GIT_MAIN_ROOT}/.claude/workflow/discovery-{slug}-context.json`
   if absent, so token usage can be recorded. The complete file is
   `{"featureId": "discovery-{slug}", "docPath": "<snapshot path relative to repo root>",
   "specDir": "{specDir}", "lastPhase": "wf-discover"}`; the script adds a `tokenUsage` object
   keyed by phase itself. On resume, update `docPath` when a new snapshot is created.
3. **Understand.** Interrogate before drawing: who is it for, what goes wrong today, what does
   success look like, what is out of scope, which systems are involved. A few pointed questions
   at a time. Propose the first framing yourself (summary + the two required diagrams'
   content in prose) rather than waiting for the user's. Disagree usefully, as in `/wf-design`.
   **Dispatch researchers early** (one question per area: current flow, modules involved,
   existing similar features; brief shape as in `/wf-design` Step 5), all in one message so
   they run in parallel, and in the background when the dispatch tool offers that
   (`run_in_background`), so the code is mapped while the user answers.
   Merge findings into the doc's engineering section with `file:line` references.
4. **Draw.** For each diagram needed, write a diagrammer brief and dispatch the independent ones
   in parallel. Tell the user the PNG paths to look at; do not Read the PNGs yourself by default
   (the diagrammer has already checked them). Iterate on the user's feedback with a new
   diagrammer dispatch per revision, writing today's date.
5. **Keep the doc current** after every decision, as in `/wf-design`: decisions, rejected
   alternatives, open questions, revision log. Test: could a fresh session resume from the doc?
6. **Draft tasks.** Propose the split into tasks: per task a title, a 2–4 sentence description
   that can be passed to `/wf-design` as is, dependencies, a suggested tier, and the diagrams it
   relates to. Argue it with the user. Draw `task-plan` when there are 3+ tasks. Write them
   into the doc's Proposed tasks section.
7. **Outsider test.** When the doc, the diagrams and the drafted tasks feel complete, dispatch
   a new outsider with only the snapshot's path. Without a renderer it still runs: the outsider
   reads the embedded `mermaid` blocks instead of PNGs. Fix what it misunderstood; one more
   round (with a new outsider) only if the first found real gaps. Cap 2 rounds; residue goes to
   Open questions with the user's OK.
8. **Finalise tasks.** If `roadmapFile` is set and exists: read it. If it contains IDs matching
   `[A-Z]+-\d+`, the next free ID for a prefix is the highest number for that prefix found in
   the roadmap file or in spec file names under `{specDir}/*/`, plus one, counting up per task;
   with several prefixes in the roadmap, ask the user which one. If it has no IDs, entries are a
   title and description without an ID, and the hand-off line omits the ID. Show the exact
   entries, mimicking the file's existing entry format and placing them where its other open
   items are (or at the end); write only after the user confirms in one AskUserQuestion. Each
   roadmap entry links to the discovery snapshot; confirmed IDs are also written into the
   Proposed tasks table. Set the doc's `status: concluded`.
9. **Record and hand off.** Record token usage with phase `wf-discover`, or `wf-discover-s2`,
   `-s3`, … when the context file's `tokenUsage` object already has a key starting with
   `wf-discover` (the same rule as `/wf-design` Step 8), ticket `discovery-{slug}`, ledger dir
   `{specDir}/token-ledger`. Do not commit; list the files written so the user can commit them.
   Display, per task: `/phiwer:wf-design {ID} {title}: see {snapshot path}`.

A discovery may stop before step 6: concluding without tasks (the idea was dropped or is
not ready) is a valid outcome, recorded as `status: concluded` with the reason in the summary.

### Discovery doc template (`references/discovery-template.md`)
Frontmatter: `title`, `slug`, `status: exploring | concluded`, `date` (this snapshot),
`previous` (file name of the previous snapshot, or empty). Sections, top half for everyone,
bottom half for engineers:
1. **Summary**: 3–5 sentences a PM could repeat to a stakeholder. No code names.
2. **Problem and opportunity**: who has it, what goes wrong today, why now.
3. **Actors and systems**: people and systems involved (embeds `system-context` if drawn).
4. **Today and proposed**: embeds `workflow`, with a few sentences on what changes for users.
5. **Scope**: in / out (embeds `scope` if drawn).
6. **How it works**: interaction diagrams (sequence, state) with a sentence each.
7. **What changes in the system**: embeds `system-map` and `data-flow`; researcher findings with
   `file:line` references.
8. **Decisions and alternatives**: each decision with the options that lost and why.
9. **Open questions**.
10. **Proposed tasks**: table (ID, title, description, depends on, suggested tier, diagrams) and
    `task-plan` if drawn.
11. **Revision log**: one line per iteration: date, what changed.

### New agents
**diagrammer** (`phiwer/agents/diagrammer.md`, `model: sonnet`, tools Read, Write, Bash, Glob).
Brief:
```
Kind: <catalogue kind>
Audience: product | interaction | engineering
Must show: <prose: elements, relations, grouping, which parts are new/changed/unchanged>
Language: mermaid | graphviz
Output: <absolute dir>/<YYYY-MM-DD>-<kind>[-<topic>]      (it adds .mmd/.dot, .svg, .png)
Renderers: mmdc=<yes|no> dot=<yes|no>
Catalogue: <absolute path to references/diagram-catalogue.md>
```
It reads the catalogue entry and shared style, writes the source, renders SVG and PNG, Reads the
PNG and fixes what it sees (overlaps, crossing edges that hide meaning, unreadable or truncated
labels, too dense, missing legend). At most 3 render-look-fix iterations. With no renderer it
writes the source only and reports NOT_RENDERED. Report: `RENDERED | NOT_RENDERED | FAILED`,
the paths written, one line on what the diagram shows, any compromise ("split X out, too
dense"), and for FAILED the last lines of the error. No other output.

**outsider** (`phiwer/agents/outsider.md`, `model: sonnet`, tools Read, Glob). Brief: only
`Doc: <snapshot path>`. Persona: a product manager who has never heard of the feature and
does not read code. It reads the doc and the PNG of every embedded diagram (same base name as
the SVG), never source files or code. Where a diagram has no PNG (no renderer), it reads the
`mermaid` block embedded in the doc instead and does not report the missing image. Report:
- **In my words**: what I would tell a stakeholder, 3–5 sentences.
- **Who is affected and how**.
- **The tasks as I understand them**.
- **Confusions**: jargon or unexplained terms; diagrams that don't stand alone (no title,
  no legend, unclear arrows); places where a diagram and the text disagree; anything I had
  to guess. Each with where in the doc the fix belongs.
- **Verdict**: CLEAR | GAPS | UNCLEAR.

### Clarifications (after goldfish round 2)
These are part of the skill's behaviour and belong in `SKILL.md` at the step named.
- **Arguments (Step 1).** Empty arguments: ask what to discover. First token equals an existing
  folder name and nothing follows: resume. First token equals an existing folder name and more
  text follows: ask (AskUserQuestion) "Resume `<slug>` or start a new discovery?", because a
  description can start with a word that is also a slug. No match: new discovery, the whole
  argument is the description. Slugs are always one kebab-case token.
- **File names of kinds with a topic.** `sequence` and `state` always carry a topic or entity:
  kind `sequence`, file `{date}-sequence-{topic}`; kind `state`, file `{date}-state-{entity}`.
  Other kinds get a `-{topic}` suffix only when the kind is drawn more than once. The brief's
  `Kind:` is the bare kind; the topic is in `Output:`. Every diagram gets all three files when
  a renderer for its language exists.
- **Who picks the language (Step 4).** The session sets `Language:` in the brief from the
  catalogue and the renderer rules; the diagrammer derives the extension from it (`mermaid` →
  `.mmd`, `graphviz` → `.dot`) and never switches language itself.
- **Mermaid-only kind on a machine with only `dot`.** The diagrammer writes the `.mmd` and
  reports NOT_RENDERED; the doc embeds the `mermaid` block; the user is told once.
- **Embeds in the doc.** A rendered diagram is embedded as `![<title>](<file>.svg)` followed by a
  line `[PNG](<file>.png) · [source](<file>.mmd|.dot)`. A diagram that is NOT_RENDERED is embedded
  as a fenced `mermaid` block holding the source, followed by `[source](<file>.mmd)`. When a
  later run renders it (Step 1 on resume), the session replaces the block with the image embed
  in the snapshot it is editing. The source link is how Step 1 finds the sources.
- **Researcher brief (Step 3).** The three fields `Question:`, `Scope:`, `Why it matters:`,
  nothing else; researchers write no files. Their reports come back to the session, which
  merges them into section 7 of the doc with the `file:line` references they gave. Background
  reports are merged when they arrive; drawing `system-map` waits for them.
- **Snapshots.** A new dated copy is made only when the session is about to change the doc or
  a diagram, not for a session that only answers questions. The copy's `date` is today, and
  each session that edits adds one line to the Revision log.
- **IDs (Step 8).** Matching is case-insensitive (spec file names are lower case); IDs are
  written upper case. `roadmapFile` is relative to the repo root. If the user declines the
  roadmap write, nothing is written there and the ID column of Proposed tasks stays empty. Before
  confirmation the ID column is empty. Without IDs the hand-off line is
  `/phiwer:wf-design <your ticket ID> {title}: see {snapshot path}`.
- **Diagrammer report (Step 4, found in chunk 1).** The report may carry a `Caption legend:` line
  (always for sequence, state, mindmap and gantt diagrams that use colour, and whenever the
  legend was dropped from the image). The session writes it as a caption line directly under the
  embed, before the PNG/source links line. One dispatch may also return more than one diagram:
  when the content exceeds ~15 nodes the diagrammer splits it into files with `-{topic}`
  suffixes and lists every file in `Files:`; the session embeds each one.
- **Temp files.** The `--no-sandbox` puppeteer config goes in a `mktemp` file, deleted afterwards.
- **Chunk 2 YAML check**: `python3 -c "import sys,yaml;yaml.safe_load(open(sys.argv[1]).read().split('---')[1])" <file>`
  for each new skill/agent file (or by eye against an existing one if PyYAML is absent).

### Changes to existing parts
- `/wf-design`: config gains `discoveryDir` (default `docs/discovery`). In Step 1, before
  proposing a tier: if the description or the ticket's roadmap entry references a path under
  `{discoveryDir}`, read that discovery's latest snapshot and the sources of its embedded diagrams,
  and treat it as input on intent and scope (the code still wins on how the system works). List
  it in Context under a new line "Discovery this comes from".
- The three bundled spec templates gain that line in Context.
- `/wf-init`: `discoveryDir` is not asked about (the default is fine); the summary gains a
  "Discovery directory" line and `/wf-discover` in Available commands; in local-only mode
  `{discoveryDir}/` is added to the exclude list next to `{specDir}/`.
- `README.md`: the flow table, config, agents and a short Discovery section.
- `phiwer/.claude-plugin/plugin.json`: version 2.11.0, description mentions `/wf-discover`.

## Alternatives
### Name `discovery`
The user's first name for it. Lost to `wf-discover`, because every other skill carries the
`wf-` prefix and it groups them in the `/phiwer:` menu.

### Overwrite revised files under today's date
The folder would hold only the current state, with git keeping the history. Lost because it
breaks every link to the old file name (from specs, roadmap entries, chat) and hides how the
idea evolved, which is part of what discovery communicates.

### Dated folder per session (`<slug>/2026-12-07/workflow.svg`)
It groups each iteration cleanly, but it is not the per-file date prefix the user asked for, and
an unchanged diagram would have to be copied into every new folder.

### `npx @mermaid-js/mermaid-cli` when nothing is installed
It works without an install, but downloads Chromium (hundreds of MB) and needs network access, a
heavy side effect for a docs step.

### Claude writes SVG by hand when nothing is installed
It always produces an image, but the layout quality is poor and it costs a lot of tokens per
diagram.

### Draft spec stubs per task
Creating a draft spec per proposed task would need a ticket ID for each one during discovery,
and would start `/wf-design`'s work before its tier and gates are set. Lost to the Proposed
tasks section plus the roadmap.

### Key discovery by ticket ID, like specs
It would reuse the context file and ledger logic unchanged, but discovery happens before tickets
exist and often ends in several of them. A slug fits; the ledger takes any string as its ticket
(`discovery-{slug}`).

### Reuse the goldfish agent for the comprehension test
The goldfish tests implementation readiness ("could I implement each chunk in one pass") and
reads code. Discovery's test is whether a non-engineer understands the idea from text and
pictures, so it needs a different persona and must not read code. Hence a separate outsider.

### The session draws diagrams and checks the PNGs itself
Simpler (no new agent), but every render error, retry and image read (each PNG costs tokens on
every later turn as cache-read) would land in the Opus context, which is the dominant
cost driver of this plugin. The diagrammer runs on Sonnet in a context that is thrown away.

### Haiku for the diagrammer
Cheaper, but judging a rendered layout (overlaps, density, legibility) is visual judgment where a
weak result costs a redispatch from Opus. Sonnet is the default; revisit with ledger data.

### Mermaid code blocks only, no rendered files
No renderer dependency and GitHub renders them, but the user asked for PNG/SVG files, and
blocks can't be pasted into Slack or slides or viewed by the outsider. Kept only as the
no-renderer fallback.

### Commit at the end of each session
One commit per discovery iteration. Lost: the user prefers to commit themselves, as with
`/wf-design`.

### No SVG for Mermaid diagrams
It would save about 200 KB per diagram (Mermaid SVG overhead) by embedding the source as a
`mermaid` block instead. Lost: the user accepted the size as a cost of having a file that
zooms and works outside GitHub.

## Implementation
All files are Markdown prompts except `plugin.json`. Paths are relative to the repo root.

| Chunk | File | Change | Why |
|-------|------|--------|-----|
| 1 | `phiwer/skills/wf-discover/references/diagram-catalogue.md` | New. The catalogue table from Plan, one subsection per kind (when to use, language, must show, a small complete example source), the shared style with the verbatim Mermaid `classDef new/changed/unchanged/removed` lines and the matching Graphviz node attributes, the legend convention, title convention, node limit, render commands, the no-sandbox retry and renderer fallback rules. | Single source of diagram conventions for the diagrammer, so a set of diagrams reads as one. |
| 1 | `phiwer/agents/diagrammer.md` | New agent as specified under New agents: frontmatter (`name: diagrammer`, a description that says it renders one diagram from a brief, `tools: Read, Write, Bash, Glob`, `model: sonnet`), how to work (read catalogue, write source, render, Read PNG, fix, max 3 iterations), the report format. | Keeps rendering and image tokens out of the Opus session. |
| 2 | `phiwer/skills/wf-discover/references/discovery-template.md` | New. Intro paragraph like `wf-design/references/templates/default.md` (how to use it, write for a reader without the conversation), then the template in a four-backtick block: frontmatter and the 11 sections from Plan, each with a one-line instruction. | The durable state of a discovery. |
| 2 | `phiwer/agents/outsider.md` | New agent as specified under New agents: frontmatter (`tools: Read, Glob`, `model: sonnet`), persona, what it may read (the doc and PNGs only, never code or sources), report format. | Tests that the artifacts communicate on their own. |
| 2 | `phiwer/skills/wf-discover/SKILL.md` | New skill. Frontmatter: `name: wf-discover`, description (when to use: before /wf-design, exploring or communicating an idea, "let's discover", diagrams of a feature idea), `argument-hint: [slug to resume, or a description of what to discover]`, `allowed-tools: Read, Glob, Grep, Bash, Write, Edit, Task, AskUserQuestion` (the same tool names `wf-design/SKILL.md` uses, minus `EnterWorktree`), `model: opus`. A comment explaining why Opus and why drawing is delegated. Body: Steps 0–9 from Plan "The session", the diagrammer brief and outsider brief verbatim, the snapshot rules from Output layout, the token-recording bash block modelled on `wf-design/SKILL.md` Step 8 (`TU="{SKILL_DIR}/../../scripts/record-token-usage.py"`, `--ticket "discovery-{slug}"`). | The skill itself. |
| 3 | `phiwer/skills/wf-design/SKILL.md` | Step 0: add `discoveryDir` = `docs/discovery` to the config list. Step 1: add the rule from Plan "Changes to existing parts" (read a referenced discovery's latest snapshot and its diagram sources before proposing a tier; input on intent and scope, code wins on how the system works; list it in Context). | Lets a task from discovery carry its context into design. |
| 3 | `phiwer/skills/wf-design/references/templates/default.md`, `frontend.md`, `ddd-hexagonal.md` | In Context, before "Earlier specs this builds on", add: `Discovery this comes from: <path to the snapshot> (or none)`. | Where /wf-design records it. |
| 3 | `phiwer/skills/wf-init/SKILL.md` | Step 7 summary: add `- Discovery directory: {discoveryDir, default docs/discovery}` under Config, and `- /wf-discover          Explore and communicate an idea with diagrams, ending in tasks (optional, before /wf-design)` as the first line of Available commands. Local-only exclude list (around line 344): add `{discoveryDir}/` (default `docs/discovery/`). Do not add a question. | Discoverability and local-only correctness. |
| 3 | `README.md` | Flow table: a first row for `/phiwer:wf-discover` (Opus). The command example: an optional `/phiwer:wf-discover` line before design. Agents sentence: seven agents, adding `phiwer:diagrammer` and `phiwer:outsider`. Config: document `discoveryDir`. A short "### Discovery" section: purpose, folder layout with dated snapshots, required diagrams and the catalogue, renderers (`npm install -g @mermaid-js/mermaid-cli`, Graphviz) and the no-renderer fallback, roadmap hand-off. | Users learn it exists and how it behaves. |
| 3 | `phiwer/.claude-plugin/plugin.json` | `version` → `2.11.0`; description → `A design-first feature workflow (Elephant-Goldfish): /wf-discover -> /wf-design -> /wf-build -> /wf-close, with fresh-context researcher, goldfish, critic, implementer, diagrammer and outsider agents.` | Release. |

Chunk notes: 2 depends on 1 (the skill's brief references the catalogue and agent). 3 depends on
2 (docs describe the skill). No chunk can run in parallel with another.

### Chunk progress
- [x] Chunk 1: diagram catalogue and diagrammer agent
- [x] Chunk 2: discovery template, outsider agent, wf-discover skill
- [x] Chunk 3: wf-design/wf-init/README integration and version bump
- Build review: CLEAN after 1 pass(es) on 14734ff..6765fe8 (4 minor, 4 nit findings left unfixed, reported to the user; the later one-line commit 0a493b3 was not reviewed); no project test or static-analysis commands exist (no CLAUDE.md), the chunk Verification checks were rerun by the reviewer and are green; the manual end-to-end check was not run

## Verification
- Chunk 1: every example source in the catalogue renders without error with the catalogue's
  own commands (`mmdc` for Mermaid, `dot` for Graphviz) into a temp dir, producing SVG and PNG;
  the colour classes are visible in the PNG.
- Chunk 2: frontmatter of the skill and both agents parses as YAML and has the fields of the
  existing skills/agents; the skill references only files that exist
  (`references/discovery-template.md`, `references/diagram-catalogue.md`,
  `../../scripts/record-token-usage.py`).
- Chunk 3: `python3 -m json.tool phiwer/.claude-plugin/plugin.json` succeeds and shows 2.11.0;
  `grep -n "discoveryDir" phiwer/skills/wf-design/SKILL.md phiwer/skills/wf-init/SKILL.md README.md`
  hits all three; `grep -c "Discovery this comes from" phiwer/skills/wf-design/references/templates/*.md`
  is 1 per template; `grep -n "wf-discover" README.md phiwer/skills/wf-init/SKILL.md` hits both.
  `phiwer/scripts/check-rule-citations.py` is not affected and need not be run.
- End to end (after chunk 3, manual, in a fresh session with the plugin loaded from the working
  tree): run `/phiwer:wf-discover` on a small idea in a scratch repo. Expect: slug confirmed;
  `{discoveryDir}/<slug>/<today>-discovery.md` from the template; `workflow` and `system-map` as
  `.mmd`+`.svg`+`.png`; the main session never Reads a PNG; an outsider report; with a
  `ROADMAP.md` using IDs, the next free IDs proposed and entries appended only after confirmation;
  a ledger file `docs/specs/token-ledger/discovery-<slug>.csv`. Rerun with the slug on a later
  date (or with the date faked by renaming the files): a new dated snapshot with `previous:` set.
  With `mmdc` hidden from PATH: Mermaid blocks embedded and the install hint shown.
- Must not change: `/wf-design`, `/wf-build`, `/wf-close` behaviour for tickets without a
  discovery; existing `project-config.json` files stay valid without `discoveryDir`.

## Open questions
- Goldfish cap (2 rounds, medium tier) was reached with verdict GAPS on both rounds. Round 2's
  guesses were small behavioural details, all answered in "Clarifications (after goldfish round
  2)"; no third round was run. Residual risk: the clarifications themselves are untested by a
  fresh reader. Accepted by the user as a known risk on approval (2026-12-07).
- The manual end-to-end run from Verification (scratch repo, `/phiwer:wf-discover` on a small
  idea, snapshot on a later date, `mmdc` hidden from PATH) has not been done; the first real use
  of the skill is its test. Accepted by the user at close (2026-12-07).

## As-built
- Chunk 1: Mermaid legend convention extended (verified by rendering with mmdc 12.2). `direction LR`
  alone still stacks unlinked legend nodes vertically, so the catalogue requires chaining them
  with `~~~`, anchoring the legend with `Legend ~~~ <first node/subgraph>`, and running it
  across the flow: `direction LR` (row above) in `flowchart TB`, `direction TB` (column at left)
  in `flowchart LR`. The `workflow` example is `flowchart TB` with Today/Proposed side by side.
- Chunk 1: no-sandbox retry uses plain `mktemp` (not `--suffix=.json`, which is GNU-only);
  mmdc accepts the config without a `.json` extension (verified).
- Chunk 1: sequence, state, mindmap and gantt have no legend block; the catalogue marks new and
  changed sequence parts with green/amber `rect` blocks and the diagrammer returns a one-line
  `Caption legend:` in its report for these and whenever it drops the legend. The diagrammer's
  report therefore has an optional `Caption legend:` line in addition to the planned fields
  (status, files, what it shows, compromises, error).
- Chunk 1: stateDiagram-v2 examples use `class A, B new` rather than `:::`.
- Chunk 2: SKILL.md Step 4 adds FAILED handling the plan left open: fix the brief and redispatch
  once; otherwise embed the source as a `mermaid` block and note it under Open questions.
- Chunk 2: the discovery template's intro repeats the embed and caption-legend conventions from
  Clarifications, so a reader of the doc template alone knows how diagrams appear.
- Chunk 2: Step 9 phase key suffix is "the next number after the existing ones" (the plan said
  only `-s2`, `-s3`, …); a discovery concluded without tasks shows the snapshot path and reason
  in place of hand-off lines.
- Chunk 3: the `/wf-design` discovery rule is a "Discovery input" paragraph at the end of Step 1,
  applied to new docs only (a resumed doc already lists it in Context); it names how to find the
  latest snapshot and the diagram sources (the `[source](...)` links). README's Discovery section
  sits between Specs and Worktrees.
- After chunk 3 (user decision, 2026-12-07): `/wf-init` Step 5 also writes `"Skill(wf-discover)"`
  to the allow list, so `/wf-discover` runs without a permission prompt like the other skills.
  The plan had not listed it.
- Rebase onto origin/main (2026-12-07): main had meanwhile released 2.11.0 with the Jira
  integration (also filed as WF-1, `wf-1-jira-integration.md`), so this ticket's release is
  **2.12.0**, not the 2.11.0 the Plan and Verification name. The `/wf-design` Step 0 config list
  keeps both new keys (`jira`, `discoveryDir`).
- Renumbered from WF-1 to WF-2 (user decision, 2026-12-07): the Jira integration on main had
  taken WF-1 in parallel. Spec file, context file, token ledger and commit subjects were renamed.
- Close-out fixes (2026-12-07) for the four minor review findings, none of which the plan
  specified: the context file is `discovery-{slug}.context.json` (ends `.context.json`, so the
  `*-context.json` globs of `/wf-build` and `/wf-clear-context` never match it); the diagrammer may
  exceed ~15 nodes for a Graphviz `system-map`; `/wf-discover` Start asks to resume or rename when
  the confirmed slug's folder exists; the skill's `argument-hint` is quoted (a bare comma made it
  a YAML list). Review nits left as they are: suggested tier limited to medium/large, the
  case-insensitive ID pattern also matching prose like `utf-8`, stale `marketplace.json`
  description, `orders-api` coloured differently in two catalogue examples.
- Verification note: the plan names version 2.11.0; the released version is 2.12.0 (see the rebase
  entry above). The manual end-to-end check was not run; see Open questions.

## Retrospective
- **Goldfish/implementer gaps:** the goldfish hit its 2-round cap on GAPS, and round 2's guesses
  went into "Clarifications". The implementers still met two gaps the doc left open, both found
  during chunk 1 and 2: the legend layout (the plan's `direction LR` alone does not compact the
  legend in mmdc 12.2; found by rendering) and what to do when the diagrammer reports FAILED.
  The compliance reviewer found four minors the goldfish could not: a name collision between the
  new context file and the `*-context.json` globs of other skills, and three edge cases.
- **What went well:** verifying the plan's assumptions by rendering before approval (Assumptions)
  meant the catalogue examples rendered first time; one implementer dispatch per chunk stayed
  cheap (about 45-65k tokens each).
- **What to change:** a new file or naming scheme that lives in a shared directory should be
  checked against every glob over that directory during design; the context-file collision was
  only found in review. The ticket ID WF-1 was also taken on main in parallel by another
  author, which forced a rebase, a version bump and a renumbering; fetch main before choosing a
  ticket ID.
- **CLAUDE.md candidates:** none. The repo has no CLAUDE.md or `.claude/rules`, and the lessons
  above are about this plugin's own design process, not rules for a project built with it.

## Token Usage (all phases)

| phase | subagents | output (non-cached) | total tokens |
|-------|----------:|--------------------:|-------------:|
| wf-design | 2 | 54,321 | 3,504,020 |
| wf-build | 4 | 56,789 | 4,085,963 |
| wf-close | 4 | 68,738 | 6,311,160 |
| **grand total** |  | **179,848** | **13,901,143** |

_"output (non-cached)" is generated tokens, which are never served from cache; the remainder of each phase's total is input, the bulk of it cache reads._
