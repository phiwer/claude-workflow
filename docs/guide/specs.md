# Specs, templates and ADRs

What a spec holds, where it is kept, and how the files that it relies on are checked.

## Where specs live

A spec is the design doc `/wf-design` writes. Specs are grouped by ticket prefix, so each
team's specs share a folder, and the token ledger is one file per ticket:

```
docs/specs/
  token-ledger/
    TRA-1544.csv
  tra/
    tra-1544-schedule-without-file-proxy.md
    tra-1544-assets/          (only when the ticket had images)
  been/
    been-7192-retrigger-order-events.md
```

`/wf-design` commits the spec when you approve it, and as a draft when planning goes on in another
session. On the default branch, its first question proposes a branch. It pushes only if you say yes to a draft pull request for the
design. It always asks for that right after the approved design is committed, and `/wf-build` asks again at its start if none is
open. To let others comment before you approve, ask for the pull request earlier. Specs are committed, so developers can review them and later sessions can read why the code is
the way it is: a commit's ticket prefix leads straight to its spec. `/wf-design` reads earlier
specs for the area it is changing and lists them after `Earlier specs:` in Interfaces and details.

**Archive.** `/wf-close` moves a finished spec to `docs/specs/archive/<prefix>/`, so what is outside the
archive is still open. It corrects the links to it, and a ticket does not close until As-built and the
retrospective are filled in and the move has worked. Links from other branches and from outside the repo can't
be corrected; search for the ticket ID there. To archive the specs that were finished before 5.6.0, once:
`python3 phiwer/scripts/archive-spec.py --all --spec-dir docs/specs`

A spec's `status` says whether it still holds: `built` specs are history (As-built overrides the rest, and
the code wins when they disagree), and when a later ticket replaces one, `/wf-close` of that
ticket sets it to `superseded` with `superseded-by: <TICKET>`. A ticket that changes part of
an earlier spec adds a "Changed by" line to its As-built instead.

## Templates

`designTemplate` picks the design doc template. Three are bundled:

| Name | For |
|------|-----|
| `default` | Any project. Only the shared sections. |
| `frontend` | Web frontends. Adds UI states, components, state and data flow, backend contract, routing and access, translations and accessibility. |
| `ddd-hexagonal` | **Only backends built with DDD and ports and adapters.** Adds domain language, aggregates and invariants, the transaction boundary and ports. For a plain layered backend, use `default`. |

## Sections of a spec

All three have the same seven sections:

| | Section | Holds |
|---|---|---|
| To approve | Intent | Who has what problem, why now, and what is different afterwards |
| | Decision | The approach, where it lives, the downside, the alternatives, what is not proven, and the C4 diagrams |
| | Acceptance criteria | What you see when it works and when it fails, and what must keep working |
| | Scope | What the builder should not do, and when it should stop and ask |
| For the builder | Interfaces and details | Exact formats and data, and the rollout, which a large spec must have |
| | Chunks | Which files change, in which order, for which criterion |
| Afterwards | As-built | What turned out differently, and the retrospective |

A draft also has Gates, the checklist of the planning, and may have Open questions; both go at the approval.
The one definition, with the order and what each status requires, is
`SPEC_SECTIONS` in [`check-docs.py`](../../phiwer/scripts/check-docs.py).

- **Length.** A medium spec has at most 600 words to approve and 1,500 with the details, a large one 1,000 and 3,000, without
  diagrams, tables and code. `check-spec.py` warns when it is longer; then `/wf-design` proposes what to cut or how to split the ticket.
- **Check.** The same script finds what is missing or left over: placeholders, criteria without a test or
  a chunk, missing diagrams, open questions. `python3 phiwer/scripts/check-spec.py <doc>`
- **Where it lives.** `/wf-design` asks you whether the change extends what exists or needs a new
  aggregate, component, feature package or service, before it plans any files. The spec records your
  choice, the owner's responsibility in one sentence, and the expected size of what can grow.
- **ADRs.** Name the folder of your architecture decision records in `AGENTS.md` or `CLAUDE.md`, for example
  "ADRs are in `docs/adr/`". `/wf-design` then lists the titles of those in force, has a researcher read the
  few that may apply, and puts the rules that bind into the spec. The full texts stay out of the design session.
- **C4 diagrams.** C1 (system context), C2 (containers) and C3 (components) of the change, as Mermaid
  source in the spec, with new, changed and unchanged parts in colour. The diagrammer checks them by
  rendering when the Mermaid CLI is installed. GitHub shows them as pictures.

## A template of your own

Any other value of `designTemplate` is a path to a project template, relative to the repo root. It is read from the
main checkout, so an untracked template also works from a worktree. A project template must
keep the frontmatter, Alternatives and the C4 headings in Decision, and Chunk progress in Chunks. It has every section that
`SPEC_SECTIONS` requires from `approved`, and Gates for the draft, in that order, and no unknown ones: other content goes under a `###` heading in one of them.
The bundled templates give structure only; project conventions belong in `CLAUDE.md` and
`.claude/rules/`, which every phase already follows. `/wf-init` recommends a template from the
detected stack.

## AGENTS.md, CLAUDE.md and ADRs

Keep shared rules in `AGENTS.md`, and start `CLAUDE.md` with the line `@AGENTS.md`. `/wf-close` then writes rules
to `AGENTS.md`. It proposes a rule only for a mistake that was made before, and a lint rule or test instead of
text where one can catch it.

`check-docs.py` checks these files. When they pass, `/wf-init` proposes it as a guardrail check and copies it to
`.claude/checks/`; when they don't, it says what to repair and how to add the check by hand. Run the same command in CI:

```bash
python3 .claude/checks/check-docs.py --adr-dir docs/adr --spec-dir docs/specs
```

It fails when `AGENTS.md` or `CLAUDE.md` has more than 200 lines (`--max-lines`) or a link to a missing file, when
`CLAUDE.md` does not import `AGENTS.md`, when a finished spec is not archived, and when a spec or an ADR has a problem
in its structure:

- **Frontmatter.** Both kinds have `title`, `status` and, when superseded, `superseded-by`; a spec also has `ticket` and `tier`, and an
  ADR `updated`. `unread` in a spec is optional: the parts that no reviewer read before the approval, or that only the goldfish of the last read saw. The status is written in lower case: `draft`, `approved`, `built` or `superseded` for a spec,
  `proposed`, `accepted`, `rejected`, `deprecated` or `superseded` for an ADR. An ADR's status in a list or a
  `## Status` section does not count.
- **Sections.** Those of a spec are in the [table above](#sections-of-a-spec). An ADR has Context, Decision, Alternatives and Consequences, in
  that order. Unknown sections, a wrong order and a section that is there twice fail at any status; missing and
  empty ones fail unless the status is `draft` or `proposed`, or `superseded` for a spec. Open questions and Gates fail in
  an `approved` or `built` spec. A `built` one needs text in As-built, and a `### Retrospective` in it.
- **Older files.** With `structure: legacy` in the frontmatter, the sections are not checked, only the status, the rule of an
  ADR, and the ticket and place of a spec. A spec may have it only when it is `built` or `superseded`, and `/wf-close`
  refuses it in a `built` spec that it archives.

An accepted ADR without a `**Rule:**` line is a warning, or a failure with `--require-rule`. The
[ADR template](../../phiwer/skills/wf-design/references/adr-template.md) has that line; `/wf-design` shows it when
it lists the ADRs.
