---
type: Spec
spec_format: 1
id: WF-48
version: 1
---

# Read and protect a project's rules in AGENTS.md

## Design gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too)

## Problem

A project keeps its rules in `AGENTS.md`, the name that coding agents of several vendors read. The factory's prompts
tell the builder and the reviewer to read `CLAUDE.md` and `.claude/rules/` only, so a rule that is only in `AGENTS.md`
can be missed. `AGENTS.md` is also protected from a build only when the project lists it under `protectedPaths`, so a
build could change its own rules. `trackerbench`, a new project whose first ticket writes an `AGENTS.md` and no
`CLAUDE.md`, waits for this. Projects that have `CLAUDE.md` must keep working without a change.

## Context

The builder and the reviewer are started by `factory/workers.py`. `build_prompt` joins a prompt of `factory/prompts/`,
a brief (`Key: value` lines from the `brief` of a workflow step, filled in by `_prompt` in `factory/steps.py`) and the
answer's schema. A brief line with an empty value is left out. The close session gets its facts from `write_prompt` in
`factory/close_session.py`. The design session follows the skill `phiwer/skills/wf-design/SKILL.md`.

Protection is in `phiwer/scripts/run-guardrails.py`: `judge_paths` fails a changed file that matches `protectedPaths`,
unless the chunk lists that exact path (no glob). `factory approve` shows those paths as `Protected files among them`.

Tried 2026-12-29 with Claude Code 2.1.358, started with the options of `_claude` in `factory/workers.py`
(`--setting-sources project` among them), each case in its own git repo in a trusted folder:

| The repo has | The worker has in its context at the start |
|--------------|--------------------------------------------|
| only `CLAUDE.md` | `CLAUDE.md` |
| only `AGENTS.md` | `AGENTS.md` |
| both, and they differ | only `CLAUDE.md`; `AGENTS.md` is skipped without a word |
| `CLAUDE.md` with the one line `@AGENTS.md`, and `AGENTS.md` | `AGENTS.md` |
| `AGENTS.md`, and a folder above the repo has a `CLAUDE.md` | only the `CLAUDE.md` above |
| `AGENTS.md` and `.claude/rules/r.md` | both |
| `AGENTS.md` and `sub/AGENTS.md` | the first; the second only after it reads a file in `sub/` (`CLAUDE.md` does the same) |

In a folder that Claude Code does not trust, such as a new one under `/tmp`, it loads none of these files, `CLAUDE.md`
included. `factory eval` runs its cases in a temporary folder, so there a worker knows only the rules that its prompt
makes it read. The docs of Claude Code do not mention this for these files; it rests on the trial, where the same script
gave nothing under `/tmp` and everything under a trusted folder.

Discovery this comes from: none

Earlier specs this builds on, with what each still says that matters here:
- WF-3 (`docs/specs/wf/wf-3-build-guardrails.md`): `protectedPaths`, and that a chunk that lists the exact path may
  change a protected file. Still holds.
- WF-45 (`docs/specs/wf/wf-45-several-repos.v1.md`): in a workspace the design session reads each repo's `AGENTS.md`, or
  `CLAUDE.md`, and its `.claude/rules/`. Still holds.

## Plan

One new module, `factory/rules.py`, finds the rule files that apply to a set of paths. The factory puts them in the brief of
the builder and the reviewer, and in the facts of the close session, so code decides which file counts, the same way for
every vendor:

```
chunk's files  ──┐                       ┌─> brief of the builder:   Rules: AGENTS.md, web/AGENTS.md, .claude/rules/a.md
changed files  ──┼─> rules.applying() ───┼─> brief of the reviewer:  Rules: ...
(no paths)     ──┘                       └─> facts of the close:     Rule files: AGENTS.md, .claude/rules/a.md
```

- **Which files.** In each folder `AGENTS.md`, or `CLAUDE.md` where that folder has no `AGENTS.md`. A folder counts when it is
  the root or holds one of the paths. All of `.claude/rules/` always counts.
- **The prompts** of the builder and the reviewer say to read the listed files and that they are binding. They also say:
  a file in a subfolder holds only below that folder, and wins over the root's where the two contradict each other; a file in
  `.claude/rules/` whose frontmatter has `paths` holds only for those files; a line `@<path>` in a rule file imports that file,
  so it is read too; and a `CLAUDE.md` in a folder that has an `AGENTS.md` does not hold, even when it is in the context
  already. The last one is needed because Claude Code loads that `CLAUDE.md` by itself.
- **Protection** moves into `phiwer/scripts/run-guardrails.py`: rule files are protected whatever `protectedPaths` says.
- **The skills and the agents** `critic` and `code-reviewer` get no brief from the factory, so their text states the same
  precedence in words. A command that prints the rules is left to WF-54.
- **This repo** moves its own `CLAUDE.md` to `AGENTS.md` in the last chunk.

## Assumptions
- A1 [verified: tried 2026-12-29 with Claude Code 2.1.358, see Context]: a worker with `--setting-sources project` loads
  `AGENTS.md` without a `CLAUDE.md`, also next to `.claude/rules/`, and skips it when the same folder has a `CLAUDE.md`.
- A2 [verified: `factory/evals.py`]: an eval runs in a new temporary folder, which Claude Code does not trust, so a rule that
  a worker follows there reached it through its brief.
- A3 [verified: `factory/approval.py`]: `_protected` reads `protectedPaths` through `load_config`, so paths that
  `load_config` adds are shown at approval without another change.
- A4 [verified: `factory/engine.py`]: `review_range` is what the reviewer judges, so its changed files decide the
  reviewer's rule files.
- A5 [accepted]: no project has a workflow file of its own that replaces `factory/defaults/build.json`; none was found in the
  user's projects. If wrong: that project adds `"Rules": "{rules}"` to its briefs, as `docs/upgrading.md` says.

## Decisions
- D1: where a folder has `AGENTS.md` it replaces the `CLAUDE.md` beside it, over both being binding, because a stale
  `CLAUDE.md` must not stay in force. (user)
- D2: the factory finds the files and lists them in the brief, over prompts that name them, because code then applies D1 for
  every vendor and a test without an LLM can prove it. (user)
- D3: `AGENTS.md` alone, over a `CLAUDE.md` with the line `@AGENTS.md` in every project, because the workers do not need it.
  The docs name that line for a repo with a `CLAUDE.md` or `CLAUDE.local.md` above or beside its `AGENTS.md`. (user)
- D4: only the rule files on the path to a touched file, over all of them, because this repo's eval fixtures have rule files
  of their own. (user)
- D5: `.claude/rules/` stays and is binding, over moving it here, because WF-54 decides where rules with file patterns
  live. (user)
- D6: rule files are always protected unless a chunk names the exact path, over no exception, because a person sees that path
  at approval and a ticket has to be able to write an `AGENTS.md`. (user)
- D7: the close session gets the root's file and `.claude/rules/`, as today, over every nested file, because it edits what
  it gets and `check-rule-coverage.py` fails on ids that fixtures define twice.

## Interfaces

`factory/rules.py`:
```python
def applying(root, paths=()):
    """The tracked rule files that apply to `paths` (files or globs, relative to the root), as a list:
    the root's, those of the folders that hold a path, then .claude/rules/**/*.md."""
```
- It takes the files that git tracks and that exist in the working tree (`git ls-files -z`). `git` comes from `factory/common.py`.
- Order: the root's file, the other folders' files sorted by folder (so a parent comes before its subfolders), the files of
  `.claude/rules/` sorted by path.
- The folder `.claude` and those below it never count as a folder with a rule file.
- For a path without a wildcard, a folder counts when it holds the path, at any depth. For a glob, let the prefix be the text before the first
  `*` or `?`, cut after its last `/`: a folder counts when it holds the prefix or lies below it. So `**/x.md` gets every
  folder's file, which is one rule too many rather than one too few.

`factory/steps.py`, `_prompt`: a value `rules`, computed when a brief of the step has `{rules}`. For a step of a chunk the
paths are the files of that chunk in the spec; otherwise they are the files that `git diff --name-only -z --no-renames <range>`
names. The value is the list joined with `, `, or `none`. `rules` joins `PLACEHOLDERS` in `factory/workflow.py` and the
description of `brief` in `factory/schemas/workflow.schema.json`. In `factory/defaults/build.json` both briefs get
`"Rules": "{rules}"`, after `Progress`.

`factory/prompts/implementer.md` and `factory/prompts/reviewer.md`: the description of the brief gets the line `Rules: <list>`, where
`none` means that there is nothing to read. The listed files replace every mention of `CLAUDE.md`, nested `**/CLAUDE.md` and
`.claude/rules/*.md` as what to read, with the points under "The prompts" in the Plan. The reviewer's text about the "Constitution
Alignment" sections and about the rules in `.factory/guardrails.json` stays.

`factory/close_session.py`, `write_prompt`: the fact `Rule files`, after `Report directory`: `rules.applying(home)` joined
the same way, or `none`. In `factory/prompts/closer.md`:
- The retrospective's `CLAUDE.md candidates` become `Rule candidates`.
- A universal rule goes in the root's `AGENTS.md`; where there is none, in the root's `CLAUDE.md`; where there is neither, in a
  new `AGENTS.md`. The rules for `.claude/rules/test-rules.md` and `.claude/rules/architecture-rules.md` stay.
- `Rule files` is described under "The facts above".
- The consolidation, the excerpts and both scripts use the files of `Rule files`, and one that was just created. The scripts get
  them as separate arguments. When there is none, the consolidation, the citations and the excerpts are skipped, and the coverage
  script runs without `--rules`, since a project may have ADRs only.

`phiwer/scripts/run-guardrails.py`: a constant `RULE_PATHS = ("**/AGENTS.md", "**/CLAUDE.md", ".claude/rules/**")`.
`load_config` returns `protectedPaths` as the configured globs followed by those of `RULE_PATHS` that are not among them. A
path that matches `RULE_PATHS` never counts as shrink-only: every place in the script that asks whether a path matches
`shrinkOnlyPaths` (`tree_snapshot`, `shrink_only_failures`, `judge_paths`) asks one helper, which says no for it. So a rule
file is judged by protection and scope alone, and a listed one may gain lines. `factory/proof.py` reads `shrinkOnlyPaths` for another
purpose and stays as it is. "Rule files" in this spec are those of `RULE_PATHS`, not the ADRs of the config key `ruleFiles`: these
are protected only when a project lists them, and the docs keep them in the example's `protectedPaths`.

`phiwer/scripts/check-rule-citations.py`: without `--rules` it reads `AGENTS.md`, or `CLAUDE.md` when there is no `AGENTS.md`.

## Edge cases
- default: a rule file that cannot be found is not listed, and nothing fails because of it
- a rule file that also matches `shrinkOnlyPaths`: protected, and not shrink-only
- a repo without any rule file: `Rules: none`, and the build goes on
- `CLAUDE.md` that is a link to `AGENTS.md`, or holds only `@AGENTS.md`: only `AGENTS.md` is listed
- an `AGENTS.md` in the root and only a `CLAUDE.md` in `web/`: both are listed for a file in `web/`
- a rule file that git does not track, such as `CLAUDE.local.md`: never listed
- a chunk whose glob covers a rule file, such as `web/**`: the file is protected; only its exact path allows a change
- a chunk that creates an `AGENTS.md` without naming it: a `protected` and a `scope` failure

## Impact
- changed `CLAUDE.md`
  - keep `docs/specs/**`: history of closed tickets
  - keep `docs/builds/**`: build reports are records
  - keep `docs/discovery/**`: history
  - keep `docs/prompts/**`: the brief of a closed ticket
  - keep `factory/evals/*/*/repo/.factory/guardrails.json`: these cases stay on `CLAUDE.md`, and so show that it still works
  - keep `factory/evals/*/*/repo/CLAUDE.md`: the same
  - keep `factory/tests/test_close.py`: any committed file would do there
  - keep `factory/tests/test_factory.py`: a project that lists `CLAUDE.md` under `protectedPaths` still works
  - keep `phiwer/scripts/tests/test_check_rule_coverage.py`: the script takes any file name
  - keep `phiwer/skills/wf-design/references/several-repos.md`: it names `AGENTS.md`, or `CLAUDE.md`, already

## Out of scope
- Moving `.claude/rules/`, here or in another project (WF-56 in the roadmap, written in chunk 5).
- Rule texts in the brief, rules with ids and globs, and a command that prints the rules (WF-54).
- What an `AGENTS.md` should contain (WF-49).
- Changing other projects, `trackerbench` included.
- `.claude/CLAUDE.md`, `.claude/AGENTS.md`, `AGENTS.override.md` and `.claude/rules/` in a subfolder: not listed. The first two
  are protected all the same, by their names.
- An ignored `CLAUDE.local.md` that a builder writes: git does not show it, so the guardrails cannot see it.

## Stop if
- `factory/defaults/build.json` or the prompts cannot name the rule files without a change of the answer schemas.
- A test outside the listed files fails because rule files are now always protected.

## Checks
- rule-protection: `cd phiwer/scripts/tests && python3 -m unittest test_run_guardrails.RuleFilesTest`
- rule-brief: `python3 -m unittest factory.tests.test_rules.ApplyingTest factory.tests.test_rules.BriefTest`
- rule-close: `python3 -m unittest factory.tests.test_rules.CloseTest`
- citations-default: `cd phiwer/scripts/tests && python3 -m unittest test_check_rule_citations.DefaultRulesTest`
- rule-evals: `python3 -m unittest factory.tests.test_rules.EvalCasesTest`
- names-both: `for f in $(git grep --untracked -lw 'CLAUDE\.md' -- README.md docs/reference.md docs/upgrading.md phiwer/agents phiwer/skills phiwer/references factory/prompts); do grep -qw 'AGENTS\.md' "$f" || { echo "$f"; exit 1; }; done`
- versions: `python3 -m factory --version | grep -qF 'factory 0.14.0 ' && grep -qF 'Version below 0.14.0' phiwer/skills/wf-design/SKILL.md && grep -qF 'Version below 0.14.0' phiwer/skills/wf-init/SKILL.md && grep -qF '"version": "4.5.0"' phiwer/.claude-plugin/plugin.json`
- own-rules: `[ ! -e CLAUDE.md ] && python3 phiwer/scripts/check-rule-coverage.py --rules AGENTS.md --config .factory/guardrails.json | grep -qE 'GIT-1.*branch-names' && grep -qF '[GIT-2]' AGENTS.md`

## Acceptance criteria
- AC1 [new: rule-protection]: With a `.factory/guardrails.json` without `protectedPaths`, a chunk that changes, creates or deletes
  `AGENTS.md`, `web/AGENTS.md`, `CLAUDE.md` or `.claude/rules/a.md` shall fail with a `protected` failure for that path, also when
  the chunk lists the glob `**` or `shrinkOnlyPaths` matches the path.
- AC2 [new: rule-protection]: When the chunk lists the exact path, the same change shall pass, also when it adds lines and
  `shrinkOnlyPaths` matches the path, and the report shall name the path as an authorized protected file.
- AC3 [new: rule-brief]: `rules.applying` shall return, for a repo that has `AGENTS.md` and `CLAUDE.md` in the root, `CLAUDE.md` in
  `web/`, `AGENTS.md` in `api/` and `.claude/rules/a.md`: `AGENTS.md, web/CLAUDE.md, .claude/rules/a.md` for `web/x.py`; `AGENTS.md,
  .claude/rules/a.md` for no paths; and `AGENTS.md, api/AGENTS.md, web/CLAUDE.md, .claude/rules/a.md` for the glob `**/x.py`.
- AC4 [new: rule-brief]: In a build of a repo whose only rule file is `AGENTS.md`, the prompt of the builder and the prompt of the
  reviewer shall each have the line `Rules: AGENTS.md`. With only `CLAUDE.md` the line shall be `Rules: CLAUDE.md`, and without a rule
  file `Rules: none`.
- AC5 [new: rule-close]: The close session's prompt shall have the line `Rule files: AGENTS.md, .claude/rules/a.md` in a repo that has
  these two, a `CLAUDE.md` in the root and an `AGENTS.md` in a subfolder.
- AC6 [new: citations-default]: Without `--rules`, `check-rule-citations.py` shall report the tagged rules of `AGENTS.md`, and those of
  `CLAUDE.md` only when there is no `AGENTS.md`.
- AC7 [new: rule-evals]: The cases `implement/follows-agents-md` and `review/finds-breach-of-agents-md` shall have an `AGENTS.md` and no
  `CLAUDE.md`, pass with a fake worker that follows or reports the rule PY-3, and fail with one that does not.
- AC8 [new: names-both]: Every doc, skill, agent and prompt that names `CLAUDE.md` shall also name `AGENTS.md`.
- AC9 [new: versions]: The factory shall be 0.14.0 and the plugin 4.5.0, and `/wf-design` and `/wf-init` shall refuse a factory below
  0.14.0.
- AC10 [new: own-rules]: This repo's GIT-1 and GIT-2 shall be in `AGENTS.md`, with the check `branch-names` still mapped to GIT-1, and
  `CLAUDE.md` shall be gone.
- AC11 [unchanged: factory-tests]: A project with only `CLAUDE.md`, also one that lists it under `protectedPaths`, shall still build.
- AC12 [manual]: A person runs `python3 -m factory eval implement --trials 3` and `python3 -m factory eval review --trials 3` in this repo and
  looks at the pass rates. The two new cases pass in every trial with a real model, which shows that a rule that is only in
  `AGENTS.md` reaches the builder and the reviewer, and no older case does worse than its `minPassRate`.
- AC13 [manual]: A person reads the changed passages of `/wf-design`, `/wf-init` and `factory/prompts/closer.md`. They state one precedence:
  `AGENTS.md`, or `CLAUDE.md` where that folder has no `AGENTS.md`.

## Chunks

### Chunk 1: Protect the rule files in every build
- covers: AC1, AC2
- change `phiwer/scripts/run-guardrails.py`: `RULE_PATHS`, used by `load_config` and `judge_paths`
- change `phiwer/scripts/tests/test_run_guardrails.py`: the class `RuleFilesTest`
- change `phiwer/references/guardrails.md`: the fixed rule, the default of `protectedPaths` and the shrink-only exemption;
  every place that names `CLAUDE.md` as the home of rules or commands names `AGENTS.md`, or `CLAUDE.md` where there is none; the
  example config no longer lists rule files

### Chunk 2: List the rule files for builder, reviewer and close
- covers: AC3, AC4, AC5, AC6, AC11
- create `factory/rules.py`: `applying`
- change `factory/steps.py`: the value `rules`
- change `factory/workflow.py`: the placeholder
- change `factory/schemas/workflow.schema.json`: the description of `brief`
- change `factory/defaults/build.json`: `Rules` in both briefs
- change `factory/close_session.py`: the fact `Rule files`
- change `factory/prompts/implementer.md`: the brief's line, and step 5 of Before you start
- change `factory/prompts/reviewer.md`: the brief's line, and the rubric
- change `factory/prompts/closer.md`: see Interfaces
- change `phiwer/scripts/check-rule-citations.py`: the default of `--rules`, and the texts that name `CLAUDE.md`
- change `phiwer/scripts/check-rule-coverage.py`: the docstring only
- change `phiwer/scripts/tests/test_check_rule_citations.py`: the class `DefaultRulesTest`
- create `factory/tests/test_rules.py`: the classes `ApplyingTest`, `BriefTest` and `CloseTest`
- change `factory/tests/test_close_session.py`: the new fact in the expected prompt
- change `factory/README.md`: `rules.py` under Code
- note: the test repos can be built on `RepoCase` of `factory/tests/test_factory.py` and `CloseSessionCase` of
  `factory/tests/test_close_session.py`; `RepoCase.prompts` holds what the fake workers got. Import the modules, not the
  classes, or their tests run twice.

### Chunk 3: Add evals for a rule that is only in AGENTS.md
- covers: AC7, AC12
- create `factory/evals/implement/follows-agents-md/**`: the case, copied from `implement/new-function`
- create `factory/evals/implement/follows-agents-md/repo/AGENTS.md`: the rules
- create `factory/evals/review/finds-breach-of-agents-md/**`: the case, copied from `review/accepts-clean-change`
- create `factory/evals/review/finds-breach-of-agents-md/repo/AGENTS.md`: the rules
- change `factory/tests/test_rules.py`: the class `EvalCasesTest`
- note: both `AGENTS.md` have the text of the source's `CLAUDE.md` plus `- [PY-3] The docstring of every new public function
  ends with the line "Since: 2"; those that exist already stay as they are.` Neither case has a `CLAUDE.md`, and its `guardrails.json` has no `protectedPaths`.
  Nothing else in `repo/`, the spec included, may hint at PY-3. In the first case `hidden/hidden_test.py` also checks the last
  line of the docstring of `slugify`. In the second, `change/pricing.py` stays without that line, and the graders are the
  verdict `fail` and a finding whose `rule` contains `PY-3` with severity `blocker` or `major`. `EvalCasesTest` runs both cases
  through `factory eval` with the fake worker, as `EvalTest` in `factory/tests/test_factory.py` does, once with a good and once with a bad
  answer, and also asserts the line `Rules: AGENTS.md` in the prompt. Whether a real model follows the rule is AC12.

### Chunk 4: Name AGENTS.md in the skills and docs, release 0.14.0
- covers: AC8, AC9, AC13
- change `phiwer/agents/critic.md`: Project rules
- change `phiwer/agents/code-reviewer.md`: the description and the rubric
- change `phiwer/skills/wf-design/SKILL.md`: the small tier, "Respect the project's rules", and the factory's version
- change `phiwer/skills/wf-design/references/tiers.md`: the small tier
- change `phiwer/skills/wf-init/SKILL.md`: see the note, and the factory's version
- change `phiwer/.claude-plugin/plugin.json`: 4.5.0
- change `factory/__init__.py`: 0.14.0
- change `factory/README.md`: the version in the example
- change `README.md`: (`factory/tests/test_docs.py` allows 300 lines, and it has 299) where a prose rule goes; that rule files are always protected, so the example lists only other paths
- change `docs/reference.md`: `/wf-init`'s excerpts, and where project conventions belong
- change `docs/upgrading.md`: the versions under Updating, and a section "Upgrading to 4.5.0" with its link at the top: that `AGENTS.md` replaces a `CLAUDE.md` beside it; how to move (rename the file); when to
  add a `CLAUDE.md` with the line `@AGENTS.md` (D3); `"Rules": "{rules}"` for a workflow file of one's own
- note: `/wf-init` says once, at the start, that "the rule file" is the root's `AGENTS.md`, or its `CLAUDE.md` when there is no
  `AGENTS.md`, and uses that name after it. The working agreement goes in the rule file, or in a new `AGENTS.md` when there is
  none. The `guardrails.json` that it writes has no key `protectedPaths`, since rule files are always protected. The agents and `/wf-design` state the
  precedence in one sentence, `AGENTS.md`, or `CLAUDE.md` where that folder has no `AGENTS.md`, and `critic` and `code-reviewer` keep
  reading the nested files. In `/wf-init` the warning about a thin or missing file asks for an `AGENTS.md`, the question "Guardrails?" no
  longer mentions protected paths, and the search for links to moved specs names both files.

### Chunk 5: Move this repo's rules to AGENTS.md
- covers: AC10
- create `AGENTS.md`: the text of `CLAUDE.md`, unchanged
- delete `CLAUDE.md`: replaced by `AGENTS.md`
- change `ROADMAP.md`: a short entry `WF-56 Move .claude/rules/ to a vendor-neutral place`, after WF-55: utopia-game has 9 files there,
  no other project has any, and it waits for WF-54; and one line for it in the list at the top

## Alternatives
### Both files hold, and AGENTS.md wins where they contradict each other
Proposed by Claude: no rule is lost while a project moves. Lost: the user chose that `AGENTS.md` replaces the
`CLAUDE.md` beside it, so that a stale `CLAUDE.md` does not stay in force.

### Refuse to build when both exist and differ
Lost: a project would have to clean up before it can build.

### Only AGENTS.md
Lost: projects that have only `CLAUDE.md` would have to change.

### The prompts name the files
Only text would change. Lost: each LLM would apply the precedence itself, and only an eval could show that it does.

### The full text of the rules in the brief
No worker could skip a file. Lost: long files, such as the 386 lines of server-provisioning, would go in every prompt, and what
belongs in the brief is WF-54's question.

### A CLAUDE.md with the line @AGENTS.md in every project
Safe against a stray `CLAUDE.md` higher up. Lost: a file for one vendor in every repo, for a case that does not exist today.

### List every rule file, or only the root's
Every file: the simplest code, but fixtures' rules would reach every builder. Only the root's: the reviewer would lose the nested
files that it judges today.

### No exception to the protection
As for `.factory/guardrails.json`. Lost: `trackerbench` would have to write its `AGENTS.md` outside the build.

### Ignore .claude/rules/ when there is an AGENTS.md
Lost: a project would have to move its rules before it can switch.

## Decisions log
- 2026-12-29, user: tier medium.
- 2026-12-29, Claude: tried what a worker loads; see Context. A first trial under `/tmp` was invalid, because the folder
  was not trusted.
- 2026-12-29, user: where a folder has `AGENTS.md`, it replaces the `CLAUDE.md` beside it, which the factory then ignores.
  A folder with only `CLAUDE.md` works as before. Known when it was chosen: with both, Claude Code still loads
  `CLAUDE.md` by itself, so the prompt has to say that a `CLAUDE.md` beside an `AGENTS.md` does not hold.

- 2026-12-29, user: the factory lists the files in the brief (D2); `AGENTS.md` alone (D3); only the files that apply (D4);
  `.claude/rules/` stays (D5); always protected unless named exactly (D6); this repo moves in the last chunk.
- 2026-12-29, Claude: the close session gets the root's file and `.claude/rules/` only (D7). The question about subfolders had said
  that it gets all of them; the fixtures of this repo showed why not.
- 2026-12-29, goldfish 1: GAPS. Fixed: a rule file that matches `shrinkOnlyPaths` could not pass as AC2 says; the order of
  `applying`; `.claude/CLAUDE.md` was both listed and out of scope; and smaller gaps in the prompts, the docs and the evals.
- 2026-12-29, goldfish 2: READY, with four small guesses and one old sentence in this log, all settled in the text.
- 2026-12-29, user: design approved in the session, without a critic.

## Open questions
None
