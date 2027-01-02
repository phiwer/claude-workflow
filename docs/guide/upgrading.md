# Upgrading

Newest first. A new project can skip this page.

## Coming from 7.14 or earlier

From 7.15.0 the [token ledger](configuration.md#token-ledger) alone says what was counted, and it also gets the last steps of each phase.

1. **Before the update,** finish your open sessions or run `/clear` in them. A session that recorded before the update and goes on
   after it counts twice.
2. **Delete the old side files by hand,** if you have them. Nothing reads or deletes them any more.
   They are `token-session-*.json` and `*context.json`, in `.claude/workflow/` and in `.git/phiwer-workflow/` of the main checkout.

Existing ledger rows stay as they are, and older files get the new columns with the next record. If a script of your own calls
`record-token-usage.py`, take out `--context` and `--cleanup`, which are gone.

## Coming from 7.13 or earlier

From 7.14.0 the workflow no longer runs reviews on a second model with Google's Antigravity CLI. An `agy` block in
`.claude/workflow/project-config.json` has no effect; remove it.

## Coming from 7.12 or earlier

From 7.13.0 `/wf-build` always reviews with the plugin's own code-reviewer, no longer with a `compliance-reviewer.md` in
`.claude/agents/`, and the reviewer no longer reads "Constitution Alignment" sections in that folder. Only projects set up before
6.0.0 can have them. If one holds a rule that is nowhere else, move it to `CLAUDE.md` or `.claude/rules/`.

## Coming from 7.9 or earlier

From 7.10.0 the commit gate reads which files need no pass from `freePaths` in `.claude/guardrails.json`, no longer from `specDir` and
`roadmapFile` in `project-config.json`. Without the key, only `docs/specs/**` is free. This matters only with guardrails, and only if you have
another spec folder or a roadmap:

1. Add both to `.claude/guardrails.json`. The list replaces the default, so always name the spec folder:

   ```json
   "freePaths": ["docs/specs/**", "ROADMAP.md"]
   ```
2. Commit it yourself, outside Claude.
3. Merge that commit into each open branch, since the gate reads the list from the branch. Until then, a commit of those files needs a
   pass there, and the spec of a stopped chunk can't be committed next to its unfinished code.

If a build is under way, a chunk that passed but is not committed yet has to be checked again after the update.

## Coming from 7.6 or earlier

From 7.7.0 a phase command picks [the model](phases.md#the-model-of-each-phase): `/wf-design` and `/wf-discover` Opus,
`/wf-build` and `/wf-close` Sonnet, until `/clear`. `claude --model` is no longer needed. To use another model for a phase,
pick it with `/model` after the command. To choose every model yourself, turn off
"Pick the model of each workflow phase" in `/config`.

## Coming from 6.x

In 7.0.0 a spec has seven sections, and you approve from the first four. They are listed under
[Sections of a spec](specs.md#sections-of-a-spec).

- **Close open tickets first,** with 6.1.0. The skills no longer read a spec with the old sections.
- **Finished specs keep their old sections.** Add `structure: legacy` to their frontmatter, or the docs check refuses them.
- **A project template** needs the new sections. Compare it with a [bundled one](../../phiwer/skills/wf-design/references/templates/default.md).
- **A copy of the docs check** in `.claude/checks/check-docs.py` has to be replaced by the new
  [`check-docs.py`](../../phiwer/scripts/check-docs.py).

## Coming from 5.x

In 6.0.0 an implementer checks and commits its own chunk, and `/wf-build` only directs. The skills read where a
ticket stands from its spec and its commits, not from a context file.

- **Close open tickets first.** To go back, install 5.9.0: it reads the ticks in the spec, so a half-built ticket can go
  on there.
- **Specs have to be committed.** `deleteSpecOnClose` is gone, and so is hiding specs from git. If `/wf-init` once hid them
  ("Local only"), remove the line with your spec folder from `.git/info/exclude`. The token ledger is in that
  folder, so it becomes visible too.
- **Specs in `docs/design`** (from before 2.5) are no longer found, and `designDir` and `archiveDir` are ignored. Move them
  to `docs/specs/<ticket prefix>/` with 5.9.0 first, or by hand.
- **`/wf-init` writes no agents and no rule excerpts.** Delete `.claude/context/`, and the line in each agent in
  `.claude/agents/` that points to it, because nothing refreshes it. The agents themselves go on working; keep those
  that are [worth it](configuration.md#project-agents).
- **`/wf-clear-context` is gone.** There is no saved state left to clear.
- **`/wf-build` and `/wf-close` take a ticket ID**, no longer the path of a spec.
- **Chunks are always built one at a time**, also without guardrails.

## Coming from 3.x or 4.x

5.0.0 goes back to the workflow of 2.13.0, where every phase is a skill: `/wf-design`, `/wf-build` and
`/wf-close`. The software factory that 3.x and 4.x needed is now a project of its own,
[software-factory](https://github.com/phiwer/software-factory), and needs no plugin. Its last state in this repo has the
git tag `factory-final`.

- **Finish or close open tickets first.** `/wf-build` does not read the specs that 3.x and 4.x wrote.
- **Guardrails** are read from `.claude/guardrails.json` again, not from `.factory/guardrails.json`. The
  options are under [Guardrails](guardrails-reference.md).
- **Rules** are read from `CLAUDE.md` and `.claude/rules/`, not from `AGENTS.md`. To keep them in `AGENTS.md`,
  start `CLAUDE.md` with the line `@AGENTS.md`.

## Coming from 1.x

The old six-phase pipeline (`wf-plan`, `wf-phase1-spec` … `wf-phase6-retrospective`) was
removed in 2.0.0. It is still available at the git tag `v1-final`.
