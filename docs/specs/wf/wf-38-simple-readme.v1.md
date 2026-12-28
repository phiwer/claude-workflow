---
type: Spec
spec_format: 1
id: WF-38
version: 1
---

# Rework the README: who does what, one ticket, then one rule at a time

## Design gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean (large: critic clean too)

## Problem
A developer who has never seen the workflow cannot learn it from the README. It opens with installing and four
sections about upgrading, explains the whole flow in one dense table, and gives the simplest use and the rarest option
equal weight. Nowhere does it say which parts are deterministic code, which are an LLM's judgment and which are a
person's decision, although that is the main idea. The same facts are also written in two or three files, and the
copies have started to differ. The trial of WF-32 follows the README next, so it has to work by then.

## Context
- `README.md` is the only guide. It also holds the reference for the guardrails config, Jira, specs, discovery,
  worktrees and token usage, and the notes for upgrading to 3.0.0, 3.3.0, 3.5.0 and 4.0.0.
- `factory/README.md` is the reference for the factory, and the package's readme (`readme` in `pyproject.toml`). It has
  a Mermaid diagram of the build loop, under "What the steps pass on".
- `phiwer/references/guardrails.md` documents the config keys, globs, shell and script again. It ships with the plugin,
  and `/wf-init` and the close session read it. Only this copy describes how the shell is chosen on Windows.
- No test, skill or CI step depends on a heading of `README.md`; only the READMEs' own links do.
- The files under `factory/tests/` run as the check `factory-tests` and match `testPaths`.

Discovery this comes from: none. The scope is the entry WF-38 in `ROADMAP.md`.

Earlier specs this builds on, with what each still says that matters here:
- WF-28 (`docs/specs/wf/wf-28-factory-design.v1.md`): `factory design` starts the design session. Still holds.
- WF-29 (`docs/specs/wf/wf-29-factory-close.v1.md`): `factory close` starts the close session. Still holds.
- WF-31 (`docs/specs/wf/wf-31-prove-new-tests.v1.md`): new checks are proved when `testPaths` is set. Still holds.
- WF-35 (`docs/specs/wf/wf-35-optional-worktrees.v1.md`): the developer's own checkout is the default. Still holds.
- WF-41 (`docs/specs/wf/wf-41-factory-view.v1.md`): `factory view` and `o` in `factory approve`. Still holds.

## Plan
Every fact gets one home, and the README becomes a guide that links to the homes:

| File | What it is | For whom |
|---|---|---|
| `README.md` | the guide: a TL;DR, setting up, one feature, then one rule at a time | someone new |
| `docs/reference.md` (new) | the skills and what surrounds them | someone who uses it |
| `docs/upgrading.md` (new) | how to update, and what to do per old version | someone with an older version |
| `factory/README.md` | the factory: commands, homes, worktrees, stopped builds, its config | as today |
| `phiwer/references/guardrails.md` | the guardrails config, script and rule coverage | as today, also read by the skills |

Chunk 1 moves the reference out and adds the test that guards the docs. Chunk 2 rewrites what is left as the guide.

### Where each section of today's README goes
A fact that the target has already is not copied: the target's text stays, and gains only what it lacks. Where two
copies differ, the code decides.

| Section today | Goes to |
|---|---|
| Intro, Install | README, rewritten in chunk 2 |
| Updating, the minimum factory version, the note on the tag `v1-final`, all "Upgrading to" sections | `docs/upgrading.md`, newest version first |
| Setup, Upgrading after a plugin update, What to commit vs. ignore | `docs/reference.md` |
| The flow: the table and the examples | `docs/reference.md` for the skills and agents, `factory/README.md` for the commands |
| Factory, After a stopped build, Worktrees | `factory/README.md`, which has nearly all of it |
| Tiers, Critic lenses, Specs, Discovery | `docs/reference.md` |
| Config (`project-config.json`) | `docs/reference.md` |
| Guardrails, with the config keys, options, rule coverage and limits | `phiwer/references/guardrails.md` |
| Jira | `docs/reference.md`; the config block only as a link to `phiwer/references/jira.md` |
| Token usage, Session cost & hygiene, `/phiwer:wf-clear-context` | `docs/reference.md` |

`factory/README.md` also gets a section `### Config keys` with a table of every key of `.factory/config.json`, its
meaning and its default. No file has that today. `phiwer/references/guardrails.md` gets the options and exit codes of
`check-rule-coverage.py`, which only the README has.

Known errors in today's text, to correct on the way. The table of The flow gives one model for the whole design session:
`/wf-design` asks for Opus (`model` in its `SKILL.md`), but Claude Code applies that only to the turn that starts the
skill, and `factory design` starts `claude` without a model. So `docs/reference.md` says: the first turn runs on Opus,
the later ones on the person's own default model, and the `design` key of `.factory/config.json` can set one for the
whole session. The README's text on the shell
leaves out how it is chosen on Windows; `phiwer/references/guardrails.md` is right.

**The split of The flow.** `docs/reference.md` gets a section `The skills`, with what `/wf-discover`, `/wf-design`,
`/wf-init` and `/wf-clear-context` do, the agents, and the paragraph on small tickets, which have no spec and no build.
What a `factory` command does, how `/wf-design` and `factory start` work together, and the merge without a squash go to
`factory/README.md`.

**The order in `docs/reference.md`,** as `##` headings: The skills, Setting up a project, What to commit, Tiers, Critic
lenses, Project config, Specs, Discovery, Jira, Token usage, Session cost.

### The guide
At most 300 lines. The title, one sentence on what it is, then these `##` headings in this order:

1. **`## TL;DR`:** at most 20 lines, blank ones included. It is the test of how simple the factory is to use, so when it
   gets too long, it is cut, and the picture stays below it. It holds one sentence on the idea (a person decides, software
   does what has to be the same every time, an LLM does what needs judgment), the four commands for a ticket in one
   block, each with a comment of a few words (`design`, `approve`, `build`, `close`, all with `DEMO-1`), and one line that
   says that a project is set up once, with links to "Set up a project" and "Build a feature".
2. **`## Who does what`:** the picture `docs/who-does-what.svg`, with an alt text that names the three lanes. Below it one
   short item per stage that says who does what and why that step is in its lane, such as: the software runs the checks,
   because a check has to give the same answer to everyone. The items are also the text alternative of the picture.
   Then a link to the detailed diagram of the build in `factory/README.md`, and the credit to Dave Rensin's
   Elephant-Goldfish model with its link.
3. **`## Set up a project`:** what is done once. The numbered steps:
   1. Install the factory with uv, and the plugin in Claude Code. One line links to `docs/upgrading.md`.
   2. Write `.factory/guardrails.json` with one check, the project's test command, and `testPaths`, as in "The example"
      below. Say what a guardrail is. A project without a test command starts with `{"version": 1, "checks": []}`.
   3. Have git ignore `.claude/workflow/` and what the project's commands write, such as `__pycache__/`. Say why: a check
      that leaves a file that git does not ignore is refused.
   4. Commit both files.

   Then one sentence: in an existing project, `/phiwer:wf-init` can propose the checks, and project agents.
4. **`## Build a feature`:** the ticket `DEMO-1`, "Add slugify", from the description to the merge, with the defaults
   throughout. Each step shows the command, what the person sees, and what they are asked:
   - `factory design DEMO-1 add slugify, which makes an address from a title`: it switches the checkout to the branch
     `demo-1`, so the tree has to be clean. In the session the person confirms the tier (medium), answers questions, and
     agrees to the design. The result is a spec: a Markdown file with the plan, the files the build may change, and the
     criteria.
   - `factory approve DEMO-1`: the output below, with its two questions: `Run them now? [y/N]` before the checks run, and
     `Approve this spec? Nothing can change it afterwards. [y/N, d for details, o to open it]` at the end.
   - `factory build DEMO-1`: takes minutes and costs money; do not edit files or switch the branch until it ends. If it
     stops, `factory status DEMO-1` says how to go on.
   - `factory close DEMO-1`: a session goes through the findings and the manual criteria, then the factory commits the
     close record and prints the clean-up.
   - Merge the branch as you always do, with a pull request or `git merge demo-1`, but without a squash, because the
     factory finds the build by its commits. Then run the clean-up that `factory close` printed.
5. **`## Add your own guardrail`:** one rule, followed from the LLM to the software, in three `###` steps:
   1. A prose rule in `CLAUDE.md` or `.claude/rules/`: the builder follows it and the reviewer judges it (LLM).
   2. The same rule with an id, such as `[GIT-1]`.
   3. A check that names the id in `rules`: from now on the same code always gets the same answer (software).

   The example is this repo's GIT-1 and its check `branch-names`, quoted from `CLAUDE.md` and `.factory/guardrails.json`.
   It ends with where rules come from: the close session proposes a prose rule from a lesson.
6. **`## More rules, step by step`:** four `###` steps. Each says which problem it solves, shows the smallest example, and
   names the lane that enforces it:
   1. Compile and lint as checks, the cheapest first (software).
   2. `protectedPaths` and `shrinkOnlyPaths` (software).
   3. ADRs as rules, with `ruleFiles` (a check that names one: software; else LLM).
   4. Critic lenses of the project's own, for the design (LLM): a lens file, and `lensFile` in
      `.claude/workflow/project-config.json`, which git ignores and which the person creates by hand or with
      `/phiwer:wf-init`.
7. **`## More`:** a table of links. To `factory/README.md`: a stopped build, worktrees, models and cost limits (Workers),
   the keys of `.factory/config.json` (Config keys). To `factory/spec-template.md`: the spec format. To
   `phiwer/references/guardrails.md`: the keys of `.factory/guardrails.json`. To `docs/reference.md`: tiers, critic
   lenses, discovery, Jira, `project-config.json`, token usage. To `docs/upgrading.md`: upgrading.

What a session says comes from an LLM and differs each time, so the guide describes the design and the close session in
prose and quotes nothing from them. Lines that the factory prints are quoted from its source: `factory/ticket.py` (the
switch), `factory/approval.py`, `factory/engine.py` (the build), `factory/status.py` and `factory/close_session.py` (the
close and the clean-up).

### The example
A Python repo with two files that exist before the ticket: `textkit.py`, with a function `shout` of two lines, and
`tests/test_shout.py`, which tests it. `tests/` needs no `__init__.py`. The guide names them in one sentence and does not
make the reader create them. Its `.factory/guardrails.json`:

```json
{
  "version": 1,
  "checks": [{"id": "tests", "run": "python3 -m unittest discover -s tests"}],
  "testPaths": ["tests/**"]
}
```

The output of `factory approve` for it, from a real run with factory 0.11.0 and the spec of DEMO-1 in
`factory/README.md`, with `--yes`, so without the two questions. The guide may shorten it with `...`, but shows no line
that the factory does not print:

```
This spec runs these commands on your computer, now and during the build:
  slug-tests  python3 -m unittest tests.test_slugify
Running the checks:
  tests       ok, passes
  slug-tests  ok, fails until the build

DEMO-1 version 1: Add slugify
docs/specs/demo/demo-1-slugify.v1.md

Checks: all 2 as expected
  1 prove the new behaviour: they fail now and must pass after the build
  1 guard what exists: they pass now and must still pass

The build may change 2 files (create 1, change 1, delete 0), in 1 chunk:
  1. Add slugify
Protected files among them: none

Nothing for you to check after the build.
```

For the output of a build, adapt the sample under "What a build prints" in `factory/README.md` to DEMO-1: one chunk, the
checks `tests` and `slug-tests`, `all 2 as expected`, and the closing lines after `Built:`. In every sample, the wording is the
factory's, while times, costs, commit ids and folders are examples. Say so once.

### The test of the docs
`factory/tests/test_docs.py` reads the five files of the table above and starts no session and no LLM.

## Assumptions
- A1 [verified: `factory/cli.py`]: A first ticket needs no `/wf-init`. In a new repo with the files of "The example",
  `factory start` and `factory approve` worked, and also with an empty list of checks (tried 2026-12-28 with 0.11.0).
- A2 [verified: `factory/against_repo.py`]: A check that writes files that git does not ignore, such as `__pycache__`,
  makes `factory check --run-checks` exit with 2, so the set-up needs a fitting `.gitignore` (same trial).
- A3 [verified: `factory/defaults/config.json`]: `factory design` starts `claude` without a model, and `factory close`
  starts it with Sonnet. The builder and the reviewer are the worker `opus`.
- A6 [verified: https://code.claude.com/docs/en/skills]: The `model` of a skill is the model for the turn in which a
  person runs it with its name, not for the session.
- A4 [verified: `factory/cli.py`]: `factory <command> --help` lists every option of a command, so a test can read them
  without a change to the factory.
- A5 [accepted]: GitHub shows the SVG through an image link, with its system fonts and its own white background, in light
  and dark mode. If wrong: AC9 finds it before the merge, and the picture is corrected at the close.

## Decisions
- D1: one hand-written SVG with an opaque background over Mermaid, because Mermaid does not guarantee the lanes, and
  over two SVGs for light and dark, because every change would be made twice.
- D2: `docs/reference.md` and `docs/upgrading.md` over the end of the README, because a long page looks heavy to someone
  new, and over a file per topic, because eight small files need an order of their own.
- D3: a test of links, commands and config examples over no test, because the move breaks exactly those, and a reviewer
  does not try them.
- D4: setting up by hand, with `/wf-init` named as an option, over starting with it, because two small files are enough,
  and `/wf-init` asks about agents, lenses, sharing and Jira before the first result.
- D5: the guardrails reference stays in `phiwer/references/guardrails.md` over a new file under `docs/`, because the
  skills read it from the installed plugin.
- D6: one new diagram over two, because `factory/README.md` has the detailed one of the build already.
- D8: the TL;DR above the picture, with a limit of its own, over the picture first, because the picture explains the
  system but does not make it look simple.
- D9: set up, feature, own guardrail, in this order, over the guardrail before the feature, because the test command in
  the set-up already guards the first build, and a rule makes sense to someone who has seen what a build does.
- D7: no new version of the plugin or the factory over a patch release, because only documentation changes.

## Interfaces
In `factory/tests/test_docs.py`, `unittest` only, with the helpers as module functions so that they can be tested on
short texts. Each returns a list of strings, one per problem and empty when there is none, unless noted. `path` is
relative to the repo root, and an anchor without a file is looked up in `text`:
- `DOCS`: the five paths, relative to the repo root. A missing file is a failure.
- `anchors(text)`: the anchors that GitHub makes from the headings outside code fences: lower case, without inline
  markup and without punctuation other than `-` and `_`, each space a `-`, and `-1`, `-2` added to repeated ones.
- `broken_links(path, text)`: the relative links and images outside code whose file does not exist, or whose anchor is
  not in the target. Links with a scheme, such as `https:`, are skipped: the test needs no network.
- `commands(text)`: the commands found, as lists of words, used by `unknown_commands` and by the test of AC2.
- `unknown_commands(text)`: the `factory ...` commands, in fenced blocks (a line that starts with `factory`, with or
  without `$ ` before it, joined with the next one after a `\`) and in inline code, whose subcommand or `--option` does
  not exist. It asks `cli.main([command, "--help"])` in the same process, with `COLUMNS` set wide enough that no option is
  wrapped, and catches the `SystemExit` that argparse raises for help and for an unknown command. Without a subcommand only
  `--version` and `--help` are valid. Inline code may run over two lines, and counts only when its first word is exactly `factory`,
  so `cd "$(factory start DEMO-1)"` is not checked. What follows a `#` is a comment. An option has to match as a whole, so `--run` is not `--run-checks`. Also reports `/phiwer:<skill>`, anywhere in the
  text, without a folder in `phiwer/skills/`.
- `invalid_configs(text)`: the blocks marked `json` that are not valid JSON, or that their loader refuses. A block with a
  top-level `checks` goes to `guardrails.load_config` (`factory.common.guardrails`), with `show_from_commit` mocked to
  return it, and a key that the loader does not return, other than `version`, is an error too, at the top and inside each check,
  because the loader ignores unknown keys. A block with `version` and without `checks` and `doc` goes to `workflow.load_config`, as
  `.factory/config.json` in a temporary folder. Any other block only has to be JSON.
- Classes: `ValidTest` (chunk 1) and `GuideTest` (chunk 2).

## Edge cases
- default: the test fails and names the file and the link, command or block.
- `docs/upgrading.md`: its commands are not checked, because it may name commands of old versions. Its links are.
- A placeholder such as `<ID>`, `[description]` or `TRA-1` after a subcommand, or `<command>` in its place: ignored.
- Inline code that is only `factory`, or a path such as `factory/README.md`: not a command.

## Impact
None: sections move, but no name in the code, the config or the skills is removed or redefined. Only the READMEs link
to headings of `README.md`, and AC1 covers those links.

## Out of scope
- Changes to the behaviour of the factory, the skills or the guardrails script.
- A step in the guide on rules as LLM tests: that is WF-36.
- A command that sets up a project: that is WF-44.
- Docs of earlier tickets, `ROADMAP.md`, and the text of the skills.
- Checking links to other sites.

## Stop if
- A test other than `test_docs.py` depends on the text of one of the READMEs.
- The guide cannot describe a step truthfully without a change to the factory.

## Checks
- docs-valid: `python3 -m unittest factory.tests.test_docs.ValidTest`
- guide: `python3 -m unittest factory.tests.test_docs.GuideTest`
- picture: `cmp docs/specs/wf/wf-38-assets/who-does-what.svg docs/who-does-what.svg`

## Acceptance criteria
- AC1 [new: docs-valid]: Every relative link and image in the five files of `DOCS` shall lead to a file that exists, and
  every anchor to a heading in it.
- AC2 [new: docs-valid]: Every `factory` command, option and `/phiwer:` skill shown in the files of `DOCS` other than
  `docs/upgrading.md` shall exist, and `factory/README.md` shall show every subcommand that
  `factory --help` lists.
- AC3 [new: docs-valid]: Every `json` block in the five files shall be accepted as `invalid_configs` describes.
- AC4 [new: docs-valid]: The table under `### Config keys` in `factory/README.md` shall have, in backticks in
  its first column, every key in `factory/schemas/config.schema.json` other than `$schema`: the top-level ones, and each nested one written
  as `design.command`, `close.command` or `workers.<name>.model`. The first column of the first table under the heading
  that starts with `Config` in `phiwer/references/guardrails.md` shall have every key that `guardrails.load_config` returns, those of a check as
  `checks[].id`.
- AC5 [new: docs-valid]: When a short text has a link to a missing file, a link to a missing anchor, the command
  `factory destroy X-1`, the option `factory build --fast X-1`, the skill `/phiwer:wf-close`, a guardrails block with the
  key `testPath`, or a config block with `"worktrees": "yes"`, the helpers shall report each of them, and shall report
  nothing for the correct form of each.
- AC6 [new: guide]: `README.md` shall have at most 300 lines, and exactly the `##` headings `TL;DR`, `Who does what`,
  `Set up a project`, `Build a feature`, `Add your own guardrail`, `More rules, step by step` and `More`, in this order,
  with three `###` headings under the fifth and four under the sixth.
- AC7 [new: guide]: The section `TL;DR` shall have at most 20 lines and no image. It and `Build a feature` shall each show
  `factory design`, `factory approve`, `factory build` and `factory close` in this order as commands in fenced blocks, and
  neither shall contain `worktree`, `Jira`, `wf-init`, `wf-discover`, `lens` or `factory start`, in upper or lower case.
  The section `Who does what` shall show `docs/who-does-what.svg` with an alt text that contains `Human`, `Software` and
  `LLM`.
- AC8 [new: picture]: `docs/who-does-what.svg` shall be the picture that the user approved, byte for byte.
- AC9 [manual]: Look at `README.md` on GitHub on the pushed branch, in light and in dark mode. The picture is readable in
  both, and the TL;DR makes the factory look simple to use.
- AC10 [manual]: Read `README.md` from the top as someone new. It is clear who does what at each stage and why, setting
  up and the first feature can be followed without opening another file, and each rule step says which problem it solves and which
  lane enforces it.
- AC11 [manual]: Go through the table "Where each section of today's README goes" with the README from before the build.
  Every fact is in the file that the table names, or was wrong, and none is in two of the files at length.
- AC12 [unchanged: factory-tests]: The other tests of the factory shall still pass.

## Chunks

### Chunk 1: Move the reference out of the README and test the docs
- covers: AC1, AC2, AC3, AC4, AC5, AC11
- create `docs/reference.md`: the sections that the table in the Plan sends there, after a short list of contents
- create `docs/upgrading.md`: updating, the minimum factory version, then the notes per version, newest first
- change `README.md`: only what moves is taken out, with a link in its place; Install stays, and
  two or three sentences with links replace the table of The flow until chunk 2
- change `factory/README.md`: `### Config keys` right after `### 3. Workers`, what the table in the Plan sends there and is
  missing, and under "The build steps" a link to `phiwer/references/guardrails.md` in place of "see the main README"
- change `phiwer/references/guardrails.md`: the options and exit codes of `check-rule-coverage.py`, and any other fact
  of the README's Guardrails section that is missing
- create `factory/tests/test_docs.py`: the helpers and `ValidTest`
- note: move the text as it is where it is right, and check each command, option, key and default against the code. The
  tests also run on Python 3.10, macOS and Windows in CI: read files as UTF-8, and compare paths with `/`.

### Chunk 2: Rewrite the README as a guide
- covers: AC6, AC7, AC8, AC9, AC10, AC12
- change `README.md`: the guide, as in the Plan
- create `docs/who-does-what.svg`: an exact copy, with `cp`, of `docs/specs/wf/wf-38-assets/who-does-what.svg`
- change `docs/reference.md`: only facts that the rewrite takes out of the README and that no file has yet
- change `factory/README.md`: only for the same reason
- change `factory/tests/test_docs.py`: `GuideTest`
- note: short sentences, plain words. Explain spec, chunk, criterion and guardrail where each is first used after
  the TL;DR.

## Alternatives
### A Mermaid diagram with lanes
Easy to edit as text, and it follows GitHub's theme. But `sequenceDiagram` runs downwards, and a flowchart decides by
itself where subgraphs go, so the lanes may change place with any edit or new Mermaid version.

### Two SVGs, for light and dark
Looks at home in both themes. Every change has to be made twice, and one with its own background is readable in both.

### A Markdown table for who does what
Always readable and trivial to edit, but without arrows the loop in the build is not visible.

### The reference at the end of the README
One page that can be searched, as today. The length is part of the problem.

### One file per topic under `docs/`
Short files that are easy to link to, but about eight of them, most under 50 lines.

### The first ticket through `/phiwer:wf-init`
Sets up checks and agents at once. Someone new then meets agents, excerpts and config before the first result.

### The picture before the TL;DR
The user's fallback for a long TL;DR. A limit of 20 lines keeps it short instead.

### The guardrail before the feature
The order that the user named first. The reader would meet rules before any result.

### Only a test of the links
Less code, but a renamed option or an invalid example goes unnoticed.

## Decisions log
- 2026-12-28, user: tier medium.
- 2026-12-28, user: one SVG with its own background; two files under `docs/`; a test of links, commands and configs; the
  first ticket without `/wf-init`.
- 2026-12-28, user: approved the picture in `docs/specs/wf/wf-38-assets/who-does-what.svg`, and the problem statement.
- 2026-12-28, Claude: the guardrails reference stays in the plugin (D5), one new diagram (D6), no release (D7).

- 2026-12-28, Claude: goldfish round 1 found 14 gaps, mostly in the first ticket and in the exact rules of the test.
  All are settled in the text.
- 2026-12-28, Claude: goldfish round 2, the last one for this tier, found ten smaller gaps and one error: the model of
  `/wf-design`, now checked in the skill and in Claude Code's documentation (A6). All are settled in the text; no third
  goldfish has read these last changes.
- 2026-12-28, user: a TL;DR at the top as the test of how simple the factory is, the picture after it, and sections of
  their own for setting up, building a feature and adding a guardrail. After a look at eleven READMEs of popular repos
  (Spec Kit, OpenSpec, BMAD, uv and others): the feature before the guardrail, the test command in the set-up, and
  `/wf-init` as an option. The goldfish rounds came before this change.
- 2026-12-28, user: agreed to the design, and accepted that no goldfish read the guide after it was restructured.

## Open questions
None
