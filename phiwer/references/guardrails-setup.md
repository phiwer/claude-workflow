# Guardrails setup

Read by `/wf-init` before it asks about guardrails. It says how to choose the checks and the paths of a new
`.claude/guardrails.json`. The format is in `guardrails.md` next to this file (`Config`). Never change an existing file.

## Checks

Take the test and static-analysis commands from `AGENTS.md` and `CLAUDE.md`, else those of the build tool. Choose a short
list, cheapest first: compile, then architecture tests or lint, then tests. Each has an `id`, the command in `run` and a
`timeoutSec`. This is a judgement, not a fixed mapping.

- A check may not change a file that git tracks or shows as new: its output has to be ignored.
- No command found: say so in the question, and ask for one. Never invent a command.

## Docs check

It keeps `AGENTS.md` and `CLAUDE.md` short and their links alive, checks the frontmatter and the sections of every ADR and
spec, and finds finished specs that are not in the archive.

Before the question, run the plugin's `check-docs.py` first, from the root of the repo:

```bash
python3 "{PLUGIN_ROOT}/scripts/check-docs.py" --spec-dir {specDir}
```

When `.claude/checks/check-docs.py` exists, run that copy instead, with the same options: it stays, and is what the
guardrail runs. Add `--adr-dir <folder>` when the project has ADRs, and use the spec folder that the user chose. Propose
the docs check only when it passes: with an old problem in it, every build would fail.

- **It passes:** propose it as the first check. If it is in the checks that the user settles on, copy the script to
  `.claude/checks/check-docs.py` when you write the file (see "The file"), because CI has no plugin. A copy that is
  there already stays. The entry takes the same options as the run, `--adr-dir <folder>` included:
  ```json
  {"id": "docs", "run": "python3 .claude/checks/check-docs.py --spec-dir {specDir}", "timeoutSec": 60}
  ```
- **It fails:** leave it out. The last message shows what it found, and how to add it by hand when that is fixed: copy the
  script (give its full path) to `.claude/checks/check-docs.py`, unless a copy is there, and put the entry above
  first in `checks`, with the same options as in the run. For finished specs outside the archive, also give the command
  that moves them:
  `python3 "{PLUGIN_ROOT}/scripts/archive-spec.py" --all --spec-dir "{specDir}"`.
  For ADRs, and for `built` or `superseded` specs, from before this structure, say that the line `structure: legacy` in the
  frontmatter turns the check of their sections off. Their `status` still has to be in the frontmatter, in lower case.

## Paths

Globs on the whole path from the root; a pattern without `/` matches only a file in the root. Leave out what the project
does not have, apart from the first four and `freePaths`:

- **`protectedPaths`**, which an implementer may not change: `CLAUDE.md`, `AGENTS.md`, `.claude/rules/**`,
  `.claude/checks/**`, the ADR folder, the build files, and the architecture tests with their config (such as
  `**/archunit.properties` and `**/archunit_ignore_patterns.txt`).
- **`growOnlyPaths`**, where existing lines stay: the test files.
- **`shrinkOnlyPaths`**, to which nothing is added: a store of frozen violations, such as ArchUnit's.
- **`freePaths`**, which Claude may commit without a pass: `{specDir}/**`, with the spec folder that the user chose, and the
  `roadmapFile` when one is set. Write it also when it equals the default, `docs/specs/**`: the list replaces that default, so
  it always names the spec folder. Propose nothing else here, since no check sees these files before they are committed.

## The file

After "Use these", or after "Change them" with the changes taken in, write this file, and the copy of the docs check only
when that check is in the checks that the user settled on. In a first run, write only after the last answer of
`/wf-init`:

```json
{
  "version": 1,
  "maxAttempts": 3,
  "checks": [{"id": "<id>", "run": "<command>", "timeoutSec": 600}],
  "protectedPaths": ["CLAUDE.md", "AGENTS.md", ".claude/rules/**", ".claude/checks/**"],
  "growOnlyPaths": ["<globs of the test files>"],
  "shrinkOnlyPaths": ["<store of frozen violations>"],
  "freePaths": ["{specDir}/**", "<roadmapFile, when set>"]
}
```
