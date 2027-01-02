# Reopen a design

Read when the user agrees to reopen. Steps and quoted headings are those of `/wf-design`.

If the doc is in the archive, first move it back with
`python3 "{PLUGIN_ROOT}/scripts/archive-spec.py" "<doc>" --spec-dir "{specDir}" --restore`. Set `status: draft`.
With `jira.enabled`, also do the check and the move of Step 2b now (its items 2 and 3).

1. **With `structure: legacy` in the frontmatter,** the doc has old sections, which only a finished one may have. Convert it
   first: remove that line and `updated`, and move the text into the sections of `SPEC_SECTIONS` in
   `{PLUGIN_ROOT}/scripts/check-docs.py`, as `references/templates/default.md` describes them. Keep the rows, numbers and ticks of
   the chunks, and the retrospective as `### Retrospective` in As-built; drop the token table. The parts under `unread:` on its old gate 6
   line count as its `unread:` below, with the headings that they have now. Then run `ticket.py` again: only now does it show which chunk numbers are used.
2. **Put Gates back** below Chunks, from `references/templates/default.md`, with every box ticked except gate 6. If there is an
   `unread:`, move its parts out of the frontmatter (or the old line) into `next:` on the line of gate 6, without `(goldfish only)`,
   so that the first round reads them.

Chunks that are done stay in the doc as they are. New work gets new chunk numbers, never one that is ticked or has a
commit (`ticket.py` shows both), since such a chunk counts as done. The review starts again: see
"Later changes" in Step 5. When you add a chunk, change the start of each `- Build review:` line to
`- Earlier build review:`, so that the build reviews again.
