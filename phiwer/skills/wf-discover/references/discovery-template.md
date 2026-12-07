# Discovery doc template

The template for a discovery snapshot, used by `/wf-discover`. A discovery explains a feature
idea to engineers and product people alike, before any ticket exists, and ends (optionally) in
proposed tasks for `/wf-design`. The top half (sections 1–5) is for everyone and must be readable
by a product manager without code knowledge; the bottom half (sections 6–11) is for engineers.

Copy the block below into `{discoveryDir}/{slug}/{YYYY-MM-DD}-discovery.md`. Create it with
headings only at the start and fill it in as the conversation settles things. Write for a reader
with no access to the conversation: a stakeholder reading the summary, an engineer resuming the
discovery, and the `outsider` agent, which sees nothing but this file and the diagram PNGs.

Embed a rendered diagram as `![<title>](<file>.svg)` followed by a line
`[PNG](<file>.png) · [source](<file>.mmd|.dot)`. A diagram that could not be rendered is embedded
as a fenced `mermaid` block holding its source, followed by `[source](<file>.mmd)`. A caption
legend returned by the diagrammer goes on its own line directly under the image, before the
links line. Always point at the latest version of each diagram, even if its date is older than
this snapshot's.

````markdown
---
title: <Feature idea in plain words>
slug: <kebab-case-slug>
status: exploring    # exploring | concluded
date: <YYYY-MM-DD>   # the date of this snapshot
previous:            # file name of the previous snapshot, or empty
---

# <Feature idea in plain words>

## 1. Summary
3–5 sentences a product manager could repeat to a stakeholder. No code, class or table names.
If the discovery concluded without tasks, say why here.

## 2. Problem and opportunity
Who has the problem, what goes wrong for them today, and why now.

## 3. Actors and systems
The people and systems involved, in plain words. Embeds `system-context` if drawn.

## 4. Today and proposed
Embeds `workflow` (required), with a few sentences on what changes for users.

## 5. Scope
In scope and out of scope, as two short lists. Embeds `scope` if drawn.

## 6. How it works
Interaction diagrams (`sequence-<topic>`, `state-<entity>`), each with one sentence on what it
shows.

## 7. What changes in the system
Embeds `system-map` (required) and `data-flow` if drawn. Researcher findings on the modules
involved, with `path/to/file.ext:line` references.

## 8. Decisions and alternatives
Each decision made, with the options that lost and why they lost.

## 9. Open questions
- <question> (owner, if not the user)

## 10. Proposed tasks
One row per task; each description can be passed to `/wf-design` as is. The ID column stays
empty until the IDs are confirmed. Embeds `task-plan` if drawn (3+ tasks).

| ID | Title | Description | Depends on | Suggested tier | Diagrams |
|----|-------|-------------|------------|----------------|----------|
|    | <title> | <2–4 sentences> | <titles or IDs, or none> | medium \| large | <kinds> |

## 11. Revision log
One line per session that edited the discovery.
- <YYYY-MM-DD>: <what changed>
````
