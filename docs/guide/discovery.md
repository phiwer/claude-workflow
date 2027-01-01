# Discovery

`/phiwer:wf-discover` is for the step before a ticket exists: an idea that has to be understood
and explained, to engineers and product people alike, before it can be split into tickets. It
is keyed by a feature **slug** rather than a ticket. `/phiwer:wf-discover <description>` starts
one (Claude proposes the slug, you confirm it); `/phiwer:wf-discover <slug>` resumes it.

```
docs/discovery/<slug>/
  2026-12-07-discovery.md                 the discovery doc
  2026-12-07-workflow.mmd .svg .png       today vs proposed workflow (required)
  2026-12-07-system-map.mmd .svg .png     systems and modules, new / changed / unchanged (required)
  2026-12-07-sequence-<topic>.mmd ...     optional diagrams from the catalogue
  2026-12-09-discovery.md                 a later iteration; `previous:` links back
  2026-12-09-workflow.mmd .svg .png       only diagrams revised that day get a new date
```

Revisions are new dated snapshots: a doc or diagram changed on a later day is written under that
day's date and the old file stays, so links never break and the evolution of the idea stays
visible. A change on the same day overwrites that day's file. The doc's top half (summary,
problem, actors, today and proposed, scope) is written for product people; the bottom half
(system changes with `file:line` references, decisions, open questions, proposed tasks) for
engineers.

Diagrams come from a catalogue layered by audience (product, interaction, engineering) with one
shared colour code for new, changed, unchanged and removed parts. `workflow` and `system-map` are
always drawn; `task-plan` is drawn when there are three or more tasks. The **diagrammer** writes
the source, renders it, looks at the PNG and fixes what it sees, so the session never handles
render errors or images itself. Before the tasks are final, an **outsider** reads only the doc
and the PNGs and reports what it understood (at most two rounds).

Rendering needs the Mermaid CLI (`npm install -g @mermaid-js/mermaid-cli`, provides `mmdc`) and
optionally Graphviz (`dot`, used for large system maps). Without a renderer the diagram source
is still written and embedded in the doc as a `mermaid` block, which GitHub and most IDEs
render; a later run renders it once a renderer is installed. Expect roughly 200 KB per Mermaid
SVG.

A discovery ends in proposed tasks, each with a description you can pass to `/wf-design` as
is. If `roadmapFile` is set, the tasks are also appended there after you confirm them, with the
next free ticket IDs when the roadmap uses IDs. The skill does not commit; it lists the files it
wrote and prints one `/phiwer:wf-design` line per task. A discovery may also conclude without
tasks when the idea is dropped. Its token usage goes to
`{specDir}/token-ledger/discovery-<slug>.csv`.
