---
type: Spec
spec_format: 1
id: WF-16
version: 1
---

# Move the skills to the new spec format

## Design gates
<!-- Planning checklist of /wf-design, tier large (confirmed by the user 2026-12-20). -->
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria
- [x] 6. Goldfish clean, critic clean: both caps reached; the user accepted the residue (Decisions log,
  2026-12-21)

## Problem
The factory builds only specs in the new format, but `/wf-design` still writes the old one, so nothing
the skills plan can be built by the factory. `/wf-build`, which builds the old format, edits the spec
throughout, and `/wf-close` then edits it again and edits earlier specs as well. So a finished spec is
never the text that was approved, which is what WF-14 set out to end. Anyone using the plugin today
has two build paths that disagree on what a spec is, and a close step that would break the new one.

## Context

### Words used here
- **Old format:** the design doc of `phiwer/skills/wf-design/references/templates/default.md`, with
  `status:`, an `## Implementation` table, `### Chunk progress` and `## As-built`.
- **New format:** `factory/spec-template.md`, printed by `factory template`. Final once approved.
- **Approval file:** `<spec without .md>.approval.json`, written by `factory approve`.
- **Build report:** `docs/builds/<id>-v<version>-<run>.md`, one per `factory build` run.
- **Close record:** new in this ticket, `<spec without .md>.close.md` beside the spec.
- **Ledger:** `docs/specs/token-ledger/<ID>.csv`, token rows of every phase.

### Earlier specs
- WF-14 (`docs/specs/wf/wf-14-immutable-spec.md`): the new format, approval, one build report per run,
  progress in commits. It planned this ticket as its third part. Still holds.
- WF-15 (`docs/specs/wf/wf-15-standalone-install.md`): the factory is installed with `uv tool install`
  and run as `factory`. The skills take the format from `factory template`. Still holds.
- WF-3 (`docs/specs/wf/wf-3-build-guardrails.md`): `run-guardrails.py` and the build policy of
  `/wf-build`. Changed by this ticket: the build policy and the modes that read the old format go.
- WF-1 (`docs/specs/wf/wf-1-jira-integration.md`): Jira comments. Changed by this ticket: the comments
  that `/wf-build` posted go; `/wf-close` posts one about the build.
- WF-4 (`docs/specs/wf/wf-4-headless-build-runner.md`): the factory. Still holds as changed by WF-14.

### Other projects
`delta-report` (a separate repo) uses the plugin with Jira and a project design template,
`docs/specs/DESIGN-TEMPLATE.md`, a variant of `ddd-hexagonal.md`. It has no `.claude/guardrails.json`,
so the factory cannot build there until one is committed. This ticket changes no file in that repo; the
`/wf-init` upgrade tells it what to do.

## Plan

### Overview
```
/wf-design ──> docs/specs/<prefix>/<id>-<name>.v1.md   (new format, skeleton from `factory template`)
    │  gate 5: factory check <ID> --run-checks          (run by the skill, exit 0 required)
    │  the user approves in the session
    └─ hand-over text; the person runs in a terminal:
           factory approve <ID>
           factory build <ID> --branch <branch>
factory build ──> chunk commits, build report, ledger rows         (unchanged)
/wf-close   (on the build's branch, before the merge; a rebase is allowed)
    1. factory close <ID>    no close record yet: writes its skeleton, exit 1
    2. triage the build's review if it was not clean, review commits made after the
       build, manual criteria with the user, earlier specs, retrospective, rules
    3. record the session's tokens in the ledger
    4. factory close <ID>    checks the person's parts; after a rebase or commits after
                             the build, runs the checks again; writes the generated part, exit 0
    5. commit close record, ledger and roadmap; then the rule changes
```
`/wf-build` and everything that exists only for it are deleted. No spec is edited after approval by
anything: not the factory, not `/wf-close`, not a later ticket. The planning conversation goes into extra
sections of the spec, which the factory lists but does not read.

### `factory close`
A new command in `factory/cli.py`, with its logic in a new module `factory/close.py`. It never commits
and never asks. Exit codes, as for `build`: **0** the close record is complete and its generated part
is written; **1** a person has something to do (the skeleton was just written, a part is missing or
wrong, uncommitted files are in the way, or a check failed when verified again); **2** it cannot close at
all (a `factory: <message>` line, through `cli.main`'s `FactoryError` handling). `cmd_close` also turns
any other exception, and a `result: error` from `run-guardrails.py`, into exit 2 with a `factory:` line,
so that 1 always means "a person has something to do". Steps:
1. Find the spec as `check` does (`contract.find`, highest version), read it (`approval.load`), and
   verify the approval (`approval.verify`): the spec is approved and unchanged since. Else exit 2.
2. **The build report:** the newest file in `reportDir` named `<id lower>-v<version>-<run>.md` whose
   frontmatter (`contract.frontmatter`) has `result: passed` and the approval's `sha256`. Run ids sort
   by time, so the newest is the last name in sorted order. None: exit 2. Reports of the same version
   that are newer than this one and did not pass are remembered for the generated part.
3. **The build on this branch.** The report commit is the newest commit in `git rev-list --first-parent
   HEAD` whose message has the line `Factory-Run: <run>` (the run of that report), starting in the first
   column, and every file of which is design output of this ID (`progress.is_design_output`; a squash
   commit of the whole branch fails this). None: exit 2, saying to close on the build's branch, before
   the merge. The branch counts as **rebased** when the report's
   `head` is not an ancestor of `HEAD` (`git merge-base --is-ancestor`); a rebase is allowed.
4. **Commits after the build:** `git rev-list --first-parent <report commit>..HEAD`, oldest first. A
   commit does not count when its message has the line `Factory-Close: <ID> v<version>` in the first
   column (the close's own commits, see `/wf-close`), or when every file it changes
   (`git diff-tree --no-commit-id --name-only -r <sha>`) is design output of this ID
   (`progress.is_design_output`: specs, approvals, assets, ledger, build reports) or the close record.
   Every other commit counts, a **merge commit** always (it may hold a conflict resolution); the commits
   that a merge brings in are not on the first-parent line and are not listed one by one.
5. If the close record does not exist, write its skeleton (below), print its path, and go on: step 6
   fails on the skeleton's `?` placeholders.
6. Check the person's parts (rules below), in the text above `## Generated by factory close`, and the
   working tree: a changed or untracked file (`guardrails.changed_files`, as the build's preflight sees
   them) that is neither design output of this ID nor the close record is a problem
   (`uncommitted: <path>`). Problems: print them with `contract.format_problems` (`<close
   record>:<line>: <message>`), exit 1.
7. **Verify again**, only when the branch is rebased or there are commits after the build (a merge
   included): run what the
   build's `verify` step runs, on the working tree: every check, the project's and the spec's own, through
   `run-guardrails.py --all --scope <file>` with every spec check under `extraChecks` (the scope file that
   `steps.write_scope` writes without a chunk), then `against_repo.leftovers` for the Impact names. The
   scope file and the script's report go in `.factory/runs/<id>/close-<stamp>/`, which git ignores. A
   failure: print `verify: <check id> failed` or `verify: <path> mentions <name>`, one per line, exit 1.
   The scope file is built in `close.py` in the form `steps.write_scope` writes for no chunk (`chunk`
   null, no `files`, every spec check under `extraChecks`); `steps.py` is not changed. Since the script
   reads `.claude/guardrails.json` from `HEAD`, the generated part notes when that file differs from the
   approval's `commit`.
8. Write the generated part, print `<close record> is complete`, exit 0. When the new generated part
   differs from the one in the file only in its `closed:` line, the file is left as it is.

The manual criteria and their text come from the parsed spec: the `criteria` list of `approval.load`'s
result, each with `id`, `kind` (`new`, `unchanged`, `manual`), `check` and `text`
(`factory/schemas/spec.schema.json`). The spec's own checks run in step 7 were approved by a person with
the spec, whose text is verified in step 1; the project's checks are those of `HEAD`. `close` runs them
without asking, as `build` does.

**Close format.** `factory --version` prints `factory <x.y.z> (<commit>), spec format <n>, close format
<m>`, with `close format 1` for this format (a constant beside `contract.SPEC_FORMAT`). `/wf-close`
checks it as `/wf-design` checks the spec format.

### The close record
`<spec without .md>.close.md` beside the spec, for example
`docs/specs/wf/wf-16-skills-new-spec.v1.close.md`.

````markdown
---
type: Close Record
close_format: 1
id: WF-16
version: 1
---

# Close of WF-16 version 1: Move the skills to the new spec format

## Manual criteria
- AC19 [pass]: <what was looked at, and what was seen>
- AC20 [accepted]: <what is not as the criterion says, and why that is accepted>

## After the build
- build review: <what was done with each finding of the build's review>
- review 1a2b3c4d5e..9f8e7d6c5b: <clean, or the findings that are left>

## Earlier specs
- supersedes WF-3: <what of it no longer holds>
- changes WF-1: <what changed>

## Retrospective
<prose, written by /wf-close>

## Generated by factory close
<!-- Written by factory close and replaced on every run. Edits here are lost. -->
...
````

Rules that `factory close` checks:
- Frontmatter exactly as shown; `id` and `version` equal the spec's.
- Manual criteria, After the build and Earlier specs follow the strict rules of the spec format: lines
  that start with `- ` in the first column, continuation lines indented by two spaces, or `None`, or
  `None: <reason>`.
- **Manual criteria:** one line for each `manual` criterion of the spec and for no other; the status is
  `pass` or `accepted`; the text is not empty and not `?`. `None` only when the spec has no manual
  criterion.
- **After the build:** a `build review: <text>` line exactly when the report's `review` is not `clean`
  (`violations`, or `none` when the review did not run). A `review <from>..<to>: <text>` line exactly when
  there are commits after the build; `<to>` must resolve (`git rev-parse --verify --quiet <to>^{commit}`)
  to the newest of them, and an unknown or ambiguous id is a problem; `<from>` is not checked. No other
  line. Texts are not empty and not `?`. `None` when neither line is due.
- **Earlier specs:** `supersedes <ID>: <text>` or `changes <ID>: <text>`, where `<ID>` is not the
  close's own and has a file `<specDir>/<prefix>/<id lower>-*.md` (old or new format); for a spec
  elsewhere, such as a legacy `docs/design`, the form is `supersedes <ID> \`<path>\`: <text>` and the
  path must exist. Or `None`.
- **Retrospective:** not empty.
- Everything from `## Generated by factory close` to the end of the file belongs to the factory.

**The skeleton** has the frontmatter, the title, one line `- AC<n> [?]: <criterion text>` per manual
criterion, with the criterion's text on one line (continuation lines joined by a space), or `None`; under
After the build the due lines, `- build review: ?` and `- review <oldest>^..<newest>: ?` (commit ids of
10 characters, the commits listed in a comment below), or `None`; `None` under Earlier specs; and an
empty Retrospective. It fails the rules on purpose until a person or `/wf-close` fills it in.

**The generated part** is everything from the first line that is exactly `## Generated by factory
close` to the end of the file. Writing it cuts the file there (or, without that line, appends after one
blank line) and writes, in this form:

```markdown
## Generated by factory close
<!-- Written by factory close and replaced on every run. Edits here are lost. -->
- spec: `docs/specs/wf/wf-16-skills-new-spec.v1.md`, sha256 `<64 hex>`
- approved: by <approvedBy> at <approvedAt>, confirmed by <confirmedBy>
- build: `docs/builds/wf-16-v1-<run>.md`, run <run>, result passed, review <review>, checks <checks>,
  <base, 10 characters>..<head, 10 characters>
- later runs that did not pass: None
- criteria: <n> new, <n> unchanged, <n> manual
- commits after the build: None
- rebased: no
- verified again: no
- project checks changed since approval: no
- build cost: <sum of cost_usd, 2 decimals> USD over <n> runs
- closed: <UTC, YYYY-MM-DDTHH:MM:SSZ>

| phase | rows | total tokens |
|-------|-----:|-------------:|
| wf-design | 2 | 150 |
| wf-build | 1 | 300 |
| **total** | 3 | 450 |

1 ledger row was not counted: it has no scope or no whole-number phase_total.
```
- Later runs that did not pass, when there are any: `<run> (<result>)` each, separated by `, `.
- Commits after the build, when there are any: `- commits after the build:` followed by one line per
  commit, indented by two spaces, `- <id, 10 characters> <subject>`, oldest first.
- Rebased, when it is: `- rebased: yes, the build ran on <head, 10 characters>, which this branch no
  longer contains`.
- Verified again, when step 7 ran: `- verified again: on <HEAD, 10 characters>, <n> checks pass, no
  mentions of removed names`, where `<n>` is the number of checks the script ran (project and spec).
- Project checks changed since approval, when `.claude/guardrails.json` in `HEAD` differs from the one in
  the approval's `commit`: `- project checks changed since approval: yes`.
- `<review>` and `<checks>` in the build line are the report's frontmatter values, as they are.
- Build cost: the sum of `cost_usd` over every build report of this ID in `reportDir`, all versions; runs
  is the number of those reports.
- Tokens, from the ledger file that `record-token-usage.py`'s `_ledger_file(ledger_dir, ticket)` names
  for this ID with `ledger_dir` = `<specDir>/token-ledger` (the script loaded with
  `common.load_script`), read with the `csv` module: rows whose
  `scope` is `phase` and whose `phase` is not `ALL_PHASES_TOTAL`, grouped by `phase` in order of first
  appearance. `rows` is the number of such rows, `total tokens` the sum of their `phase_total`. A row
  without a scope, or a phase row whose `phase_total` is not a whole number (digits only, after removing
  spaces), is left out and counted in the line below the table, written only when that count is above 0:
  `1 ledger row was not counted: it has no scope or no whole-number phase_total.` or
  `<n> ledger rows were not counted: they have no scope or no whole-number phase_total.` Detail rows
  (`main`, `subagent`) are neither counted nor mentioned. No ledger file, or one without the columns
  `scope`, `phase` and `phase_total`: the table and the line are replaced by `No token ledger at <path>.`
  or `The token ledger <path> could not be read.`
- The tests assert these lines as shown, with the values of the test.

### `/wf-design`
`phiwer/skills/wf-design/SKILL.md` keeps its shape (Elephant and Goldfish, tiers, gates, researcher,
goldfish and critic), with these changes:
- **Step 0:** `designTemplate` and `templatePath` go, and so does the mention of `deleteSpecOnClose`,
  which only `/wf-close` reads. New: `lensFile` in
  `.claude/workflow/project-config.json` (optional, a path from the repo root to the project's own critic
  lenses). For medium and large, run
  `factory --version`, which prints `factory <x.y.z> (<commit>), spec format <n>`. If the command is
  missing, print the install lines from the README
  (`uv tool install git+https://github.com/phiwer/claude-workflow`, and `uv tool update-shell` if uv
  warns) and stop. If the version is below 0.2.0, print `uv tool upgrade phiwer-factory` and stop. If
  it shows a spec format other than 1, say that the skill was written for format 1 and go on with what
  `factory template` prints. **Same `specDir`:** the factory reads `specDir` from `.factory/config.json`
  (default `docs/specs`); if that differs from the skills' `specDir`, stop and offer to write
  `.factory/config.json` as `{"version": 1, "specDir": "<the skills' specDir>"}` (or add the key to the
  existing file). The user commits it at once, before any worktree is created, since the build refuses an
  uncommitted file that is not design output and a worktree would not have it. If `designTemplate` is still set, say in one line that
  it was retired in 3.0.0 and that `/wf-init` in upgrade mode moves its questions to a lens file.
- **Spec file:** `{specDir}/{prefix}/{ticket-lower}-{short-name}.v1.md`. The skeleton is the template that
  `factory template` prints inside its one fence of four backticks marked `markdown`, without the
  comments, plus these extra sections, in this
  order after `# <title>`: `## Design gates` (the six gates as a checklist), then the template's
  sections with `## Context` after `## Problem`, then `## Alternatives`, `## Decisions log` and the
  template's `## Open questions` last. The skill reads the rest of the `factory template` output (the
  questions, "How to write it") once, as the rules of the format.
- **No frontmatter beyond the template's.** `status`, `tier`, `implementer`, `implementer_effort` and
  `updated` go. The tier is kept in the context file. Whether a spec is approved is whether
  `<spec without .md>.approval.json` exists.
- **Step 1, resume:** find the spec by `docPath` or the glob
  `{specDir}/{prefix}/{ticket-lower}-*.v*.md` without names that end in `.close.md` (highest version). With an approval file: say it is
  approved and give the build command; with a passed build report: point at `/wf-close`; with a close
  record: say it is closed. Changing an approved spec means a new version, which this skill does not do
  yet (WF-18): say so. An old-format doc for the ticket is read as input, like a discovery, and a
  new-format spec is written; ask the user before deleting the old file. Old-format docs are looked for
  in `{specDir}/{prefix}/{ticket-lower}-*.md` (names without `.v<n>.md` and without `.close.md`) and in
  `{legacyDocDir}/{ticket-lower}-*.md`, where `{legacyDocDir}` is the config's `designDir` if set, else
  `docs/design`, as today; a file there without `spec_format:` is old format.
- **Step 4:** the chunking text follows the new format: a chunk is one commit that passes every check on
  its own; its file lines are a permission; `covers:` names its criteria; the title is a commit
  subject. Every criterion names a check from `## Checks` or `.claude/guardrails.json`, or is
  `manual`; a `new` one must fail before the build. Impact is found by searching for every name that is
  removed or redefined. Rejected options go in Decisions (`D<n>: X over Y, because Z`) and, with the
  argument, in Alternatives. Earlier specs are read as history and never edited: an old-format spec's
  As-built and a later ticket's close record (`supersedes`, `changes`) say what still holds. When this
  design replaces or changes an earlier spec, say so under Context, for `/wf-close` to record.
- **Gate 5** passes only when `factory check <ID> --run-checks` exits 0. The skill runs it whenever the
  chunks, checks or criteria change, and shows the problems.
- **Long check runs** (`factory check --run-checks` here, `factory close` in `/wf-close`): let `T` be the
  sum of the `timeoutSec` of every project check in `.claude/guardrails.json` and every spec check
  (600 each when not given) plus 60 seconds. If `T` is 540 or less, run in the foreground with the Bash
  `timeout` set to `T` seconds; else with `run_in_background`, and wait for the notice without polling.
  This is the rule of `/wf-build`'s "How to run the script", which goes with it.
- **Step 5:** lens critics come from `critic-lenses.md` and, if `lensFile` is set and exists, from that
  file too (missing file: say so and use the bundled ones). The skill reads the file and copies the
  chosen lens's checklist verbatim into the critic's brief, as for a bundled lens; the critic agent
  never reads `lensFile` itself. Medium tier may use lenses as well. A project's own lenses do not count
  against the limit of two lens critics: the skill proposes every project lens whose "Use when" fits, and
  the user confirms each.
- **Step 7, approval:** when every gate is met, ask the user to approve. On yes: tick the gates, run
  `factory check <ID> --run-checks` once more (exit 0 required), and do not run `factory approve`.
  No model choice is recorded in the spec; the hand-over says that the builder's model is set in
  `.factory/config.json` or with `--worker builder=<name>`. Jira: the `approved` comment keeps its key
  but says that the design was agreed in the session and that `factory approve` and the build follow.
- **Step 8, hand-over:**
  > Spec ready: `{path}`. In a terminal, in `{dir}`:
  > `factory approve {ID}` (it runs the checks and asks you), then
  > `factory build {ID} --branch {branch}`. After the build, run `/wf-close {ID}` on that branch.
  
  `{dir}` is the absolute path of the ticket's worktree when the context file has `worktreePath`, else
  of the repo root. `{branch}` is that worktree's branch when there is one, else `{ticket-lower}`;
  never some other branch that happens to be checked out. The spec, its approval, its assets and the
  ledger may stay uncommitted: the build commits them. Any other uncommitted file (from
  `git status --porcelain`) makes the build refuse, so the hand-over lists such files and asks the user to
  commit or stash them first.
- The small tier is unchanged.

`references/gates.md`: gate 2 says assumptions are written as `A<n> [verified: <source>]` or
`A<n> [accepted]` with what happens if wrong; gate 4 says rejected options are in Decisions and
Alternatives; gate 5 describes Chunks, Checks and Acceptance criteria and the `factory check` run.
`references/tiers.md`: lens critics are allowed for medium too, opt-in as for large.

### Critic lenses instead of templates
`phiwer/skills/wf-design/references/templates/` is deleted. `critic-lenses.md` gets two lenses whose
checklists carry the questions of the templates:
- **ddd-hexagonal** (use when: a domain model, aggregates, ports or messaging change): new terms and
  the synonyms that must not appear; which aggregate owns each new state or rule, and its invariants;
  one transaction per what, idempotency key, ordering; new ports in the domain's language; failure
  semantics with a default (retryable or terminal); a criterion written as a scenario against a port.
- **frontend** (use when: screens, components or client state change): every UI state (loading,
  empty, error, partial, success) and its copy; components reused or new; where state lives and how
  data flows; the backend contract and its errors; routing and who may see the page; translations;
  accessibility and right-to-left; criteria a person checks in a browser.

A section "Project lenses" says that a project can name a file of its own lenses in `lensFile`, each
lens a `## <name>` heading with a "Use when:" line and a checklist, in the same form as this file, and
that they do not count against the limit of two. The checklist items are taken from the sections of
`ddd-hexagonal.md` and `frontend.md` that the same chunk deletes, written as questions like the existing
lenses.

### `/wf-close`
`phiwer/skills/wf-close/SKILL.md` is rewritten. It edits no spec, old or new. Steps:
1. **Find** the spec (as `/wf-design` Step 1), the context file, the worktree. An old-format spec: say
   that its close is no longer supported since 3.0.0, and stop (old-format docs are found as in
   `/wf-design` Step 1). Check `factory --version` as `/wf-design` Step 0 does (0.2.0 or later), and that
   it says `close format 1`; another close format: say that this skill was written for format 1, and
   stop.
2. **`factory close {ID}`.** Exit 2: it cannot close (no passed build, changed spec, not the build's
   branch); show the message and stop; for a parked or failed build, the build report and the factory's
   message say how to go on. Exit 1: the problems are what is left to do. Exit 0: the record is already
   complete (a second `/wf-close`); go on from step 7. On a second `/wf-close`, sections that are
   already filled in are shown to the user, who says which to redo; the rest are kept.
3. **After the build.**
   - If the build report's `review` is `violations`, triage its findings with the user (fix now as new
     commits, or accept with a reason); if it is `none`, dispatch a fresh `phiwer:code-reviewer` with the
     spec path and the build's range (`base`..`head` of the report, or, on a rebased branch, from the
     merge base with the default branch to the report commit) and triage that. Write the `build review:`
     line.
   - If there are commits after the build, dispatch a fresh `phiwer:code-reviewer` with the spec path and
     their range, and triage with the user; fixes are new commits, and the range grows. At most 2 review
     passes, the second only over the fixes. Write the `review` line.
   - The checks are not run here: `factory close` runs them again itself when commits came after the
     build or the branch was rebased.
   - After a rebase of a branch that was already closed, the commit ids in the `review` line are stale:
     `factory close` reports it, and the line is written again for the new ids.
4. **Manual criteria.** For each, tell the user what to look at, from the criterion's text, and write
   down the answer: `pass`, or `accepted` with the reason.
5. **Earlier specs.** From the spec's Context and Decisions: one `supersedes` or `changes` line each, or
   `None`. Confirm with the user.
6. **Retrospective**, at most about 15 lines: gaps the build found (the report's deviations and spec
   gaps, attempts, parked runs), review findings, what went well or should change, each with its cause.
   CLAUDE.md candidates as today, tagged with the ticket.
7. **Rule candidates:** drafted with the retrospective and shown to the user, who approves them; they are
   applied in step 10, after the final `factory close`, so that no uncommitted rule or roadmap edit is in
   the tree when it runs.
8. **Tokens:** `record-token-usage.py --phase wf-close` into the context and the ledger (no
   `--mode total`), unless the context file's `tokenUsage` already has `wf-close` from this session (a
   second run of `/wf-close` in the same session); the rows are running totals of the session, so a second
   row would count it twice. Work after this step is not in the table.
9. **`factory close {ID}`** again, under the rule for long check runs: it must exit 0. On exit 1, fix
   what it reports (a failed check after a rebase means a fix commit, reviewed as in step 3), then run it
   again.
10. **Commit** the close record and the ledger as `{ID} Close version {v}`. Then apply the approved rule
    changes as today (citation check, rule coverage, `.claude/context/`) and mark the ticket in the
    roadmap, and commit those as a second commit. Both messages end with the line
    `Factory-Close: {ID} v{v}`, so that `factory close` does not count them.
11. **`deleteSpecOnClose`** (if true in `project-config.json`): print the close record in the chat, then
    remove the spec, its approval, its close record and its assets folder in one more commit
    (`{ID} Remove the spec after its close`, with the `Factory-Close:` line). History keeps them; tell the
    user that rule citations tagged with this ticket now point at a removed spec.
12. **Jira** (if active): `build-reported` (who approved and when, from the approval file; result,
    chunks and attempts, review, from the build report), then `closed`, then move the ticket to
    `inReview`.
13. **Clean up** the context file as today. The worktree cannot go yet, since the branch is not merged:
    print the command for after the merge (`git worktree remove <path>`). Show the result: the build,
    the manual criteria, rule changes, the token total.

`phiwer/agents/code-reviewer.md` reviews a range against a new-format spec: the files each chunk may
change, the criteria, Decisions, Interfaces, Stop if and Out of scope, and the project's rules. Its
verdict stays `CLEAN` or `VIOLATIONS`. Only `/wf-close` dispatches it.

### `/wf-build` goes
- Deleted: `phiwer/skills/wf-build/`, `phiwer/agents/implementer.md`.
- `phiwer/scripts/run-guardrails.py` keeps the modes the factory uses: chunk mode with `--scope`,
  `--base` and `--attempt`, and `--all` with or without `--scope`. `--doc`, `--chunk`, `--preflight`,
  `parse_implementation_table`, `_cells`, `run_preflight_mode` and the table branch of
  `run_chunk_mode` go, with their tests. The `doc-edited` failure stays: the factory's scope file names
  the spec, and `factory/steps.py` relies on it.
- `phiwer/references/guardrails.md` keeps the config, the two modes, protected and shrink-only paths, and
  rule ids and coverage. "Who edits the design doc", "Build policy (/wf-build)" and the parts about
  `--doc`, `--chunk` and `--preflight` go.

### Jira
`phiwer/references/jira.md`: the keys `chunk-<n>`, `escalation-<n>-<k>` and `build-done` go, and with them
the text about `/wf-build`. New: `build-reported`, posted by `/wf-close`, with the approver from the
approval file. `approved` keeps its key and says that the design was agreed in the session, with the
approval and build to follow. During a build nothing posts to Jira.

### `/wf-init` and the upgrade
- The `designTemplate` question goes. "Keep specs?" (`deleteSpecOnClose`) stays, now described as removing
  the spec, approval and close record in a commit after the close. New, optional: a lens file. The text
  that says `critic-lenses.md` defines four lenses names six.
- Guardrails: the question stays in full setup but says that `factory build` needs the file committed,
  and recommends yes; with no command found, it offers `{"version": 1, "checks": []}`.
- Upgrade mode also, each only with the user's consent: removes `designTemplate` from
  `project-config.json` and says why; if `designTemplate` was a project path,
  offers to draft a lens file from its sections and sets `lensFile`; if `.claude/guardrails.json` is not
  in HEAD, offers to create it. It checks `factory --version` as `/wf-design` does (missing: install lines;
  below 0.2.0: `uv tool upgrade phiwer-factory`). The rule that an upgrade leaves `project-config.json`
  alone except for adding `jira` (Step 3U, and the README's "Upgrading after a plugin update") becomes:
  it may also remove retired keys and add `lensFile`, with consent.
- Full setup and upgrade: when `specDir` is not `docs/specs`, offer to write `.factory/config.json` with
  it, as `/wf-design` Step 0 does.
- Permissions, in the `allow` list of `.claude/settings.local.json` that Step 5 keeps:
  `Skill(wf-build)` goes; `Bash(factory template:*)`, `Bash(factory close:*)` and
  `Bash(factory --version)` are added. Not `check`, whose `--run-checks` runs the commands of a spec that
  nobody has approved yet, and not `approve` or `build`.
- The flow text and the summary say `/wf-design` → `factory approve` → `factory build` → `/wf-close`.

### Release
Plugin 3.0.0 in `phiwer/.claude-plugin/plugin.json` (a skill is removed), with the description updated.
Factory 0.2.0 in `factory/__init__.py` (a new command). The README gets a short "Upgrading to 3.0.0"
section, upgrade the factory first (`uv tool upgrade phiwer-factory`) and then the plugin, and loses every
description of the old format as current.

### Closing this ticket
Until the merge, the installed plugin is 2.x, whose `/wf-close` would edit this spec, and the installed
factory is 0.1.0, which has no `close`. So WF-16 is closed with the branch's own versions, on the branch,
before the merge:
1. `uv tool install --force git+file://<this repo>@wf-16` installs the built factory (0.2.0).
2. With the installed `phiwer` plugin disabled for that session (`/plugin`), `claude --plugin-dir <this
   repo>/phiwer` starts a session with the branch's skills; check that `/phiwer:wf-close` is the one
   that runs `factory close` before using it. There AC20 and AC22 are checked and `/phiwer:wf-close
   WF-16` runs (AC21).
3. After the merge: `uv tool install --force git+https://github.com/phiwer/claude-workflow` and the
   plugin update bring both back to the published versions.

## Assumptions
- A1 [verified: `factory/contract.py`]: `versions` and `find` match only `<id>-<name>.v<n>.md`
  (`FILE_NAME`), so a `.close.md` beside the spec is never taken for a version of it.
- A2 [verified: `factory/steps.py`]: the factory runs `run-guardrails.py` as a command only with
  `--scope`, `--base` and `--attempt`, or with `--all` and `--scope`; it reacts to `doc-edited`. `--doc`,
  `--chunk` and `--preflight` are used only by `/wf-build`.
- A15 [verified: `factory/common.py`]: the factory also imports `run-guardrails.py` as a module and uses
  these names of it: `GuardrailError`, `_is_literal`, `glob_match`, `tree_snapshot`, `select_shell`,
  `load_config`, `run_check`, `_kill_group`, `_invalid_token`, `DROPPED_PREFIXES`,
  `DEFAULT_TIMEOUT_SEC`, `CONFIG_PATH`, `changed_files`. `_invalid_token` is called inside the script
  only by `parse_implementation_table`, which goes.
- A16 [verified: `factory/report.py`]: the commit that adds a build report has the trailer
  `Factory-Run: <run>` in its message, and a rebase keeps it.
- A17 [verified: `factory/workflow.py`]: the factory reads `specDir` and `reportDir` from
  `.factory/config.json` over its defaults (`docs/specs`, `docs/builds`), not from the skills'
  `project-config.json`; the file needs `version: 1`.
- A18 [accepted]: a passing re-run of the checks after a rebase does not prove that the LLM review and
  the `verified` assumptions still hold on the new base. If wrong: for that ticket the person builds again
  instead of closing.
- A3 [verified: `factory/report.py`]: the factory writes, per build report, one ledger row with scope
  `phase`, phase `wf-build` and the run's total in `phase_total`, plus detail rows with an empty
  `phase_total`. `record-token-usage.py --phase` writes the skills' rows in the same form.
- A4 [verified: `phiwer/scripts/record-token-usage.py`]: `--mode total` sums only the context file, so it
  would leave out the factory's build rows.
- A5 [verified: `phiwer/scripts/check-rule-citations.py`]: a design doc's ticket comes from `ticket:` in
  its frontmatter or an upper-case ID in its path. A new-format spec or a close record has `id:` and a
  lower-case name, so today it is skipped.
- A6 [verified: `phiwer/scripts/run-guardrails.py`]: `{"version": 1, "checks": []}` is a valid
  `.claude/guardrails.json`.
- A7 [verified: `factory/progress.py`]: `is_design_output` accepts the ID's specs, approvals, assets, ledger
  and build reports, so the build commits what `/wf-design` leaves uncommitted.
- A8 [verified: `factory/report.py`]: a build report's frontmatter has the flat keys `id`, `version`,
  `sha256`, `result`, `review`, `checks`, `base`, `head`, `run` and `cost_usd`, which
  `contract.frontmatter` reads.
- A9 [verified: `factory/common.py`]: a run id is `%Y%m%dT%H%M%S%fZ` in UTC, so report names of one
  version sort by time.
- A10 [verified: `factory/approval.py`]: `factory approve` without `--yes` refuses when there is no
  terminal, which is the case in a Claude Code session's Bash tool.
- A11 [verified: `factory/tests/test_factory.py`]: `RepoCase` builds a temporary git repo and runs
  `cli.main`, so the tests of `close` can follow it.
- A14 [verified: `docs/specs/wf/wf-16-skills-new-spec.v1.md`]: `factory check` accepts extra sections
  before, between and after the template's, in the order `/wf-design` writes them: this spec has that
  order and passes `factory check WF-16 --run-checks`.
- A12 [accepted]: `python3 -m unittest discover` with a `-p` or `-k` that matches no test exits with 5,
  so the checks for new tests fail before the build (seen on Python 3.14 here). If wrong:
  `factory approve` reports that a `new` check passes before the build; stop.
- A13 [verified: `.claude/workflow/project-config.json`]: besides this repo, seven projects on this
  machine use the plugin (`delta-report`, `benify-frontend`, `skynet`, `fps`, `utopia-game`,
  `malinbjelle`, `fishing`), seen in their `.claude/workflow/project-config.json` on 2026-12-21. None has
  `.claude/guardrails.json`. `benify-frontend` and `fps` have a `specDir` other than `docs/specs`;
  `delta-report`, `benify-frontend` and `fps` set `designTemplate`; `fps` sets `deleteSpecOnClose`;
  `utopia-game` and `malinbjelle` keep old specs in `docs/design`. The only approved, unbuilt old-format
  spec is `utopia-game`'s SF-184, which is written again with `/wf-design` (user, 2026-12-21).
- A19 [verified: `factory/approval.py`]: the approval file has the keys `approvedBy`, `approvedAt`,
  `confirmedBy` and `commit`, and `approval.verify` returns them.
- A20 [verified: `factory/tests/test_factory.py`]: a test asserts the exact `--version` text, so adding the
  close format changes it.

## Decisions
- D1: The planning conversation goes into extra sections of the spec (Design gates, Context,
  Alternatives, Decisions log) over a planning file beside it, because the goldfish and critic need one
  document and the factory lists extra headings without reading them.
- D2: `/wf-design` runs `factory check --run-checks` and the person runs `factory approve` in a terminal,
  over the skill running `approve --yes`, because the approval records who decided.
- D3: `factory close` checks and completes the close record over `/wf-close` writing it alone, because
  hashes, counts and token totals are where an LLM went wrong (WF-14's close), and a deterministic close
  needs that code anyway.
- D4: The close record is a file beside the spec, `<spec>.close.md`, over a folder of its own or a
  section of the build report, because the spec and its approval are there and a report covers one run.
- D5: No spec is edited after approval, old format included; a later ticket's close record says what it
  supersedes or changes, over `superseded-by:` in the earlier spec.
- D6: `/wf-build`, the `implementer` agent, the old-format modes of `run-guardrails.py` and the three
  design templates are deleted at once, over a deprecated release, because no unbuilt old spec matters.
- D7: The templates' questions become critic lenses, and a project adds its own in `lensFile`, over
  keeping templates or building project profiles now (WF-20).
- D8: Jira is silent during a build and `/wf-close` posts `build-reported` from the build report, over a
  factory step that posts to Jira, because the factory stays vendor-neutral and holds no credentials.
- D9: `deleteSpecOnClose` stays, in a new form: after the close commit, `/wf-close` removes the spec,
  approval, close record and assets in a commit of their own, over retiring it, because `fps` keeps no
  specs in its repo (user, 2026-12-21); history keeps every file the results lead back to.
- D10: The factory's ledger phase stays `wf-build`, over a new name, so that ledgers before and after
  compare. It names the build phase, not the skill.
- D11: `.claude/guardrails.json` stays where it is (WF-19), and `/wf-init` presents it as needed for a
  build over optional.
- D12: `run-guardrails.py` stays in `phiwer/scripts/`, over moving into `factory/`, because the factory
  imports it as a module and `check-rule-coverage.py` loads it; the split is WF-21.
- D13: `/wf-close` runs on the build's branch before the merge; `factory close` finds the build by the
  report commit's `Factory-Run:` trailer in the first-parent history, over the report's `head` alone,
  so that a rebase or a merge of the default branch does not stop a close. A commit that carries the
  line but changes more than design output (a squash) does not count, so after a squash merge it
  refuses.
- D14: Plugin 3.0.0 and factory 0.2.0.
- D15: After a rebase, a merge or commits after the build, `factory close` runs the checks and the
  Impact search again itself, over refusing a rebased branch and over a `checks:` line written by a person, because
  rebasing is how people work and the spec held at the commit it was built on, not necessarily now
  (user, 2026-12-21).
- D16: `factory close` exits 1 when a person has something to do and 2 when it cannot close, as `build`
  does, over one exit code, so that `/wf-close` can tell them apart.
- D17: `/wf-init` pre-allows `factory close`, which runs checks, but not `factory check`, because
  `close` runs the checks of an approved, unchanged spec and the project's committed checks, while
  `check --run-checks` runs commands that nobody has approved yet. The project's checks are read from
  `HEAD` and may have changed since approval; the generated part says so when they have.
- D18: Old-format tickets that are built but not closed are refused by the new `/wf-close`, over a
  reduced old-format path, because none exist (user, 2026-12-21). The upgrade section says to close them
  first. An approved but unbuilt one (SF-184) is written again with `/wf-design`, which reads it as input.
- D19: `/wf-close` marks its own commits with `Factory-Close: <ID> v<n>`, and `factory close` leaves out
  exactly those, over leaving out every commit from the one that adds the close record, because fixes
  made after the close (in review of the pull request) must still count.

## Interfaces
- `factory close <ID or spec path>`: exit 0, 1 or 2 as under "factory close". No options. Never commits,
  never asks.
- `factory/close.py`: `close(root, config, target)` returns `(path, problems)`: the close record's path
  relative to the repo root, and a list of `(line, message)` tuples (person parts, step 6) or of
  `verify: ...` texts (step 7), empty when the record is complete. A stop in steps 1 to 4 raises
  `FactoryError`, which `cli.main` already turns into exit 2. `cmd_close` gets `config` from
  `workflow.load_config(root)` and `root` from `repo_root(os.getcwd())`, as `cmd_check` does; it prints
  the problems to stderr and returns 1, or returns 0 when there are none. The generated part is written
  only when there are no problems.
- Helpers to reuse, with their arguments: `contract.find(root, spec_dir, target)`,
  `contract.frontmatter(text)`, `contract.format_problems(name, problems)`, `approval.load(root, doc)` (the
  spec as a dict), `approval.verify(root, spec)` (the approval as a dict), `progress.is_design_output(path,
  spec_id, config)`, `against_repo.leftovers(root, spec, config, chunk=None)`,
  `common.run_guardrails(root, report, *args)`, `common.load_script(filename)`, `common.git`,
  `guardrails.changed_files`. The scope file for step 7 is built in `close.py` (see step 7). Step 7 also writes `.factory/runs/.gitignore` (`*`) as `cli.py` does.
  Read the ledger with the `csv` module; `record-token-usage.py` has no reader, only `_ledger_file`.
- `factory/cli.py`: `cmd_close` and a `close` subparser, registered like `check`.
- `run-guardrails.py` after chunk 2: `--scope <file> --base <sha> --attempt <n> --report <path>` or
  `--all [--scope <file>] --report <path>`. Every name listed in A15 stays, with its behaviour.
- `check-rule-citations.py`: `_ticket_from_design_doc` takes the ticket from `ticket:` or else `id:` in the
  frontmatter, then from the path.
- Config: `lensFile` in `.claude/workflow/project-config.json`, a path from the repo root. Factory
  version check in the skills: `factory --version` at least 0.2.0, and `close format 1` for `/wf-close`.
- Commit trailer `Factory-Close: <ID> v<n>`, written by `/wf-close`, read by `factory close`.
- Names not to introduce: no `status`, `tier` or model keys in a spec; no new Jira keys but
  `build-reported`.

## Edge cases
- default: `factory close` exits 2 with a message that names the file and the problem when it cannot
  close, and 1 when a person has something to do; it writes nothing but the skeleton of a missing close
  record and, on exit 0, the generated part.
- no approval, or the spec changed since: exit 2 with `approval.verify`'s message.
- no passed build report of this version: exit 2, naming the version and `reportDir`.
- the newest report did not pass but an older one of the same hash did: the older one counts, and the
  newer ones are listed under "later runs that did not pass".
- no commit with the report's `Factory-Run:` line in the first-parent history (another branch, or after a
  squash merge): exit 2, saying to close on the build's branch before the merge.
- the branch was rebased after the build: allowed; the checks and the Impact search run again (step 7).
- the default branch was merged into the build branch: the merge commit counts as a commit after the
  build and is reviewed; the commits it brings in are not listed; the checks run again.
- no ledger file: the generated part says so instead of the token table; exit 0 if all else is valid.
- the close record is complete and `close` runs again, also after the close commits: those carry
  `Factory-Close:` and do not count, so the result is the same and the file is left as it is; exit 0. A
  code commit made after the close (a fix from the pull request's review) counts and needs a `review`
  line.
- a commit carries `Factory-Run: <run>` but changes more than design output (a squash): it is not the
  report commit.
- uncommitted files other than design output and the close record: exit 1, listing them.
- an exception other than `FactoryError`, or `result: error` from the script: exit 2.
- `factory` older than 0.2.0 in `/wf-design`, `/wf-close` or `/wf-init`: print
  `uv tool upgrade phiwer-factory` and stop.
- the skills' `specDir` differs from the factory's: `/wf-design` stops and offers `.factory/config.json`.
- an old-format spec for the ID: exit 2 with `contract.py`'s old-format message, which now says to
  write the spec again with `/wf-design`.
- `/wf-design` with no `factory` on the `PATH`, medium or large tier: print the install lines and stop.
- `lensFile` set but missing: say so, use the bundled lenses.
- `/wf-design` finds an old-format doc of the ticket: read it as input, write a new-format spec, ask before
  deleting the old file.

## Impact
- removed `/wf-build`
  - keep `docs/**`: history
  - keep `ROADMAP.md`: history of the tickets
  - keep `README.md`: its section on upgrading to 3.0.0 says that it is gone
- removed `phiwer:wf-build`
  - keep `docs/**`: history
- removed `phiwer:implementer`
  - keep `docs/**`: history
- removed `parse_implementation_table`
  - keep `docs/**`: history
- removed `--preflight`
  - keep `docs/**`: history
- removed `implementer_effort`
  - keep `docs/**`: history
- removed `designTemplate`
  - keep `docs/**`: history
  - keep `phiwer/skills/wf-design/SKILL.md`: the notice when it is still set
  - keep `phiwer/skills/wf-init/SKILL.md`: the upgrade removes the key
  - keep `README.md`: the upgrade section
- changed `deleteSpecOnClose` in `phiwer/**`
- changed `deleteSpecOnClose` in `README.md`
- removed `references/templates`
  - keep `docs/**`: history
- changed `/wf-close` in `phiwer/**`
- changed `/wf-close` in `README.md`

## Out of scope
- Moving `.claude/guardrails.json` (WF-19), project profiles (WF-20), and the way back from a parked build
  or a new version of an approved spec (WF-18).
- Converting old-format specs, and any file in `delta-report`.
- Changes to what `factory check`, `approve`, `build`, `eval` and `template` do. The text of
  `OLD_FORMAT` changes (chunk 1); the behaviour around it does not.
- A JSON schema for the close record; the factory reading extra sections or lens files.
- Removing `--mode total` or `--artifact` from `record-token-usage.py`; they become unused and stay.
- `/wf-discover`, beyond a mention of `/wf-build`.

## Stop if
- A factory test other than those of `close` fails and the fix would change `check`, `approve` or
  `build`.
- Removing the old modes of `run-guardrails.py` needs a change in `factory/`, or would remove a name
  listed in A15.
- A skill seems to need the factory to read an extra section of the spec or a lens file.

## Checks
<!-- script-tests and factory-tests come from .claude/guardrails.json. -->
- close-tests: `python3 -m unittest discover -s factory/tests -p test_close.py`
- factory-version: `python3 -c "import factory, sys; sys.exit(factory.__version__ != '0.2.0')"`
- old-modes-gone: `python3 -m unittest discover -s phiwer/scripts/tests -k old_modes_are_gone`
- wf-build-gone: `test ! -e phiwer/skills/wf-build && test ! -e phiwer/agents/implementer.md`
- design-uses-factory: `grep -q "factory template" phiwer/skills/wf-design/SKILL.md && grep -q "factory check" phiwer/skills/wf-design/SKILL.md && grep -q "factory approve" phiwer/skills/wf-design/SKILL.md`
- templates-gone: `test ! -e phiwer/skills/wf-design/references/templates`
- lenses: `grep -q "^## ddd-hexagonal" phiwer/skills/wf-design/references/critic-lenses.md && grep -q "^## frontend" phiwer/skills/wf-design/references/critic-lenses.md && grep -q "lensFile" phiwer/skills/wf-design/references/critic-lenses.md`
- close-uses-factory: `grep -q "factory close" phiwer/skills/wf-close/SKILL.md && ! grep -q "superseded-by" phiwer/skills/wf-close/SKILL.md`
- citations-tests: `python3 -m unittest discover -s phiwer/scripts/tests -p test_check_rule_citations.py`
- plugin-version: `grep -q '"version": "3.0.0"' phiwer/.claude-plugin/plugin.json`

## Acceptance criteria
- AC1 [new: close-tests]: When an approved spec has a passed build and no close record, `factory close`
  shall write the skeleton, with one `[?]` line per manual criterion and the commits after the build, and
  exit 1.
- AC2 [new: close-tests]: When the person's parts are valid, `factory close` shall write the generated
  part (spec hash, approval, build report, criteria counts, commits after the build, build cost, token
  table) and exit 0; run again, it shall replace that part and not add a second one.
- AC3 [new: close-tests]: When a manual criterion is missing or still `?`, or a criterion that is not
  manual is listed, `factory close` shall exit 1 and name the criterion.
- AC4 [new: close-tests]: When a commit that changes a file other than the ID's design output (specs,
  approvals, assets, ledger, build reports) and its close record follows the report commit, and no
  `review` line ends at the newest such commit, `factory close` shall exit 1 and list those commits;
  commits brought in by merging another branch shall not be listed one by one.
- AC5 [new: close-tests]: When there is no passed build report for the version, the spec changed after
  approval, or no commit on the first-parent line has the report's `Factory-Run:` line, `factory close`
  shall exit 2 with a message saying which, and write no file.
- AC6 [new: close-tests]: When an Earlier specs line names an ID that has no spec under `specDir`,
  `factory close` shall exit 1.
- AC23 [new: close-tests]: When the branch was rebased after the build, `factory close` shall run the
  checks and the Impact search again and, if they pass, exit 0 with `rebased: yes` and `verified again`
  in the generated part; when a check fails, it shall exit 1 with `verify: <check id> failed` and write no
  generated part.
- AC24 [new: close-tests]: When the build report's `review` is `violations` or `none`, `factory close`
  shall exit 1 until After the build has a `build review:` line, and shall exit 1 for a `build review:`
  line when the review was `clean`.
- AC25 [new: close-tests]: When a newer run of the same version failed after the passed one, the
  generated part shall list it under "later runs that did not pass".
- AC26 [new: close-tests]: When the default branch was merged into the build branch after the build,
  `factory close` shall list the merge commit among the commits after the build and run the checks
  again; commits whose message has `Factory-Close: <ID> v<n>` shall not be listed.
- AC27 [new: close-tests]: When a commit after the build carries the report's `Factory-Run:` line but
  also changes code (a squash), it shall not count as the report commit.
- AC28 [new: close-tests]: When a file outside design output and the close record is uncommitted,
  `factory close` shall exit 1 and name it; when an unexpected exception occurs, it shall exit 2.
- AC29 [new: close-tests]: `factory --version` shall end with `spec format 1, close format 1`; run again
  with nothing changed, `factory close` shall leave the close record byte for byte as it was.
- AC7 [new: close-tests]: For a ledger with phase rows `wf-design` 100 and 50, `wf-build` 300, an
  `ALL_PHASES_TOTAL` row and one row without a scope, the token table shall show `wf-design` 150,
  `wf-build` 300, a total of 450, and a line saying that 1 row was not counted.
- AC8 [new: factory-version]: `factory --version` shall show 0.2.0.
- AC9 [unchanged: factory-tests]: `check`, `approve`, `build`, `eval` and `template` shall still pass
  their tests.
- AC10 [new: old-modes-gone]: `run-guardrails.py` with `--doc`, `--chunk` or `--preflight` shall exit 2
  with a usage error.
- AC11 [unchanged: script-tests]: chunk mode with `--scope` and `--all` shall still pass their tests;
  tests that reached shared logic through `--doc` are kept, rewritten to use `--scope`.
- AC12 [new: wf-build-gone]: `phiwer/skills/wf-build/` and `phiwer/agents/implementer.md` shall not exist.
- AC13 [new: design-uses-factory]: `/wf-design` shall take the skeleton from `factory template`, run
  `factory check --run-checks` for gate 5 and at approval, and hand over with `factory approve` and
  `factory build` without running them.
- AC14 [new: templates-gone]: The design templates shall not exist.
- AC15 [new: lenses]: `critic-lenses.md` shall have the lenses `ddd-hexagonal` and `frontend` and
  describe a project's `lensFile`.
- AC16 [new: close-uses-factory]: `/wf-close` shall run `factory close` and shall not edit any spec.
- AC17 [new: citations-tests]: `check-rule-citations.py` shall count a mention of `WF-3` in
  `docs/specs/wf/wf-16-x.v1.close.md` with `id: WF-16` as a citation by WF-16, and still read `ticket:`
  in an old-format spec.
- AC18 [new: plugin-version]: The plugin's version shall be 3.0.0.
- AC19 [manual]: The README describes the flow `/wf-design`, `factory approve`, `factory build`,
  `/wf-close`; its section on upgrading to 3.0.0 says what a project has to do (install the factory,
  commit `.claude/guardrails.json`, run `/wf-init` to replace `designTemplate` with a lens file, close
  old-format tickets first); no section describes the old format as current.
- AC20 [manual]: With the branch's plugin (see "Closing this ticket"), `/wf-design` on a throwaway ticket in a scratch repo writes a
  spec that `factory check` accepts, posts nothing it should not, and leaves `factory approve` to the
  person.
- AC21 [manual]: WF-16 itself is closed with the branch's `/wf-close` and `factory close`, not with the
  2.x skill: after the session, this spec has no `status:` line and no As-built section, and `git diff`
  of it since its approval is empty.
- AC22 [manual]: With the branch's plugin, `/wf-init` in upgrade mode, on a copy of `delta-report`'s config, removes
  `designTemplate`, offers a lens file drafted from `docs/specs/DESIGN-TEMPLATE.md`, and offers
  `.claude/guardrails.json`.

## Chunks

### Chunk 1: Add factory close, which checks and completes the close record
- covers: AC1, AC2, AC3, AC4, AC5, AC6, AC7, AC8, AC23, AC24, AC25, AC26, AC27, AC28, AC29
- create `factory/close.py`: the steps and rules under "factory close" and "The close record"
- change `factory/cli.py`: `cmd_close` and the `close` subparser; `--version` adds `, close format 1`
- change `factory/tests/test_factory.py`: the expected `--version` text
- create `factory/tests/test_close.py`: AC1 to AC7 and AC23 to AC29, with a repo like `RepoCase`; a
  build is imitated by committing a report file with a `Factory-Run:` trailer, without an LLM
- change `factory/__init__.py`: version 0.2.0
- change `factory/contract.py`: `OLD_FORMAT` says to write the spec again with `/wf-design` from plugin
  3.0.0 or later; a constant `CLOSE_FORMAT = 1` beside `SPEC_FORMAT`
- change `factory/README.md`: `close` in the command table and "From spec to build", the close record as a
  fifth format, and no sentence saying that the skills do not use this format yet
- change `factory/spec-template.md`: its introduction says that `/wf-design` writes this format
- note: the tests compare with the constant `contract.OLD_FORMAT`, not its text, so they need no change

### Chunk 2: Retire /wf-build and the old-format modes of run-guardrails
- covers: AC10, AC11, AC12
- delete `phiwer/skills/wf-build/SKILL.md`: the skill goes
- delete `phiwer/agents/implementer.md`: only `/wf-build` dispatched it
- change `phiwer/scripts/run-guardrails.py`: remove `--doc`, `--chunk`, `--preflight` and the code only they
  reach, as under "/wf-build goes", but keep every name listed in A15; the usage text in the docstring
  follows
- change `phiwer/scripts/tests/test_run_guardrails.py`: remove the tests of the removed modes, keep what they
  covered of shared logic in `--scope` form, add `test_old_modes_are_gone`
- change `phiwer/references/guardrails.md`: as under "/wf-build goes"

### Chunk 3: Make /wf-design write the new format and use critic lenses
- covers: AC13, AC14, AC15
- change `phiwer/skills/wf-design/SKILL.md`: as under "/wf-design"
- change `phiwer/skills/wf-design/references/gates.md`: gates 2, 4 and 5
- change `phiwer/skills/wf-design/references/tiers.md`: lenses for medium too
- change `phiwer/skills/wf-design/references/critic-lenses.md`: the two lenses and "Project lenses"
- delete `phiwer/skills/wf-design/references/templates/default.md`: replaced by `factory template`
- delete `phiwer/skills/wf-design/references/templates/frontend.md`: replaced by the `frontend` lens
- delete `phiwer/skills/wf-design/references/templates/ddd-hexagonal.md`: replaced by the `ddd-hexagonal` lens
- change `phiwer/agents/critic.md`: check Decisions and Alternatives before proposing an alternative
- change `phiwer/agents/researcher.md`: what still holds comes from an old spec's As-built and a later
  ticket's close record, not from `status` or `superseded-by`

### Chunk 4: Make /wf-close write a close record through factory close
- covers: AC16, AC17
- change `phiwer/skills/wf-close/SKILL.md`: as under "/wf-close"
- change `phiwer/agents/code-reviewer.md`: as under "/wf-close"
- change `phiwer/references/jira.md`: as under "Jira"
- change `phiwer/scripts/check-rule-citations.py`: `id:` as under Interfaces; its output text and
  docstring, which say that `/wf-close` writes retrospectives into specs, say close records instead
- create `phiwer/scripts/tests/test_check_rule_citations.py`: AC17
- change `phiwer/scripts/record-token-usage.py`: comments and help text that name `/wf-build` or `/wf-close`

### Chunk 5: Update wf-init, the README and the other skills, and release 3.0.0
- covers: AC18, AC19, AC20, AC21, AC22
- change `phiwer/skills/wf-init/SKILL.md`: as under "/wf-init and the upgrade"
- change `phiwer/skills/wf-discover/SKILL.md`: the mention of `/wf-build`
- change `phiwer/skills/wf-clear-context/SKILL.md`: the mention of `/wf-build`; the output says that
  `/wf-design` and `/wf-close` resume from the spec and the files beside it
- change `phiwer/.claude-plugin/plugin.json`: version 3.0.0, the description without `/wf-build`
- change `README.md`: the flow, Factory, Config, Guardrails, Jira, Specs, Worktrees and session-cost
  sections, and a section "Upgrading to 3.0.0"
- note: AC19 to AC22 are manual: the build report lists them as to be checked by a person. AC20 to AC22
  are checked at the close, with the branch's plugin and factory, as under "Closing this ticket".

## Alternatives

### Keep /wf-build one more release, deprecated
Two build paths would disagree on what a spec is for one more release. Lost because no unbuilt
old-format spec matters (user, 2026-12-20).

### `/wf-close` writes the close record alone, a deterministic close later
Would rewrite `/wf-close` twice, and leaves the token totals to an LLM, which got them wrong at WF-14's
close. Lost to `factory close` in this ticket (user, 2026-12-21).

### `/wf-design` runs `factory approve --yes`
Mechanical, but the approval would record a decision that the skill made. Lost (user, 2026-12-21).

### Keep the design templates, or turn them into lists of extra sections
The factory reads no extra section, so for a builder they are prose either way, and a template that a
project copies goes stale. Lost to critic lenses and a project lens file; profiles that compose checks,
lenses and maybe sections are WF-20 (user, 2026-12-21).

### Mark earlier specs `superseded-by`, at least the old-format ones
One rule for every spec is simpler, and an old spec edited by a later ticket is what WF-14 ended. Lost
(user, 2026-12-21).

### Move `.claude/guardrails.json` to `.factory/` now
Cheapest now, with two projects, but a factory change and a migration in every project on top of the
largest ticket so far. Split off as WF-19 (user, 2026-12-21).

### Close record in `docs/closes/`, or as a section of the build report
A folder of its own separates it from the spec it closes; a report covers one run, and a ticket may
need several. Lost to a file beside the spec.

### Rename the factory's ledger phase to `build`
Clearer once `/wf-build` is gone, but ledgers from before and after would no longer compare, and the
name is a key, not a reference to the skill.

### Move `run-guardrails.py` into `factory/`
Allowed once `/wf-build` goes (WF-15), but `/wf-close` and `check-rule-coverage.py` still use it from the
plugin. Not worth a move in this ticket.

## Decisions log
- 2026-12-20, user: tier large.
- 2026-12-20, user: this spec is in the new format (`factory/spec-template.md`), approved with
  `factory approve` and built with `factory build`, as the first ticket of this repo to take that path.
- 2026-12-20, user: no old-format spec that is not yet built matters, here or in other projects, so
  `/wf-build` is deleted in this ticket without a transition period. An unbuilt old spec is redone with
  `/wf-design`.
- 2026-12-21, user: moving `.claude/guardrails.json` to `.factory/` is its own ticket, not WF-16.
- 2026-12-21, user: `/wf-design` does not run `factory approve`. It checks the spec with
  `factory check --run-checks`, and the person runs `factory approve` in a terminal.
- 2026-12-21, user: no spec is edited after approval, old-format specs included. Which spec replaces
  or changes another one is recorded in the close record of the later ticket.
- 2026-12-21, user: `/wf-close` is to become more deterministic later. This ticket keeps the
  close record's machine-derived parts apart from the parts a person decides, so that a later tool
  can produce the former.
- 2026-12-21, user: that tool is part of this ticket: `factory close <ID>`.
- 2026-12-21, user: the design templates go, `designTemplate` retires. Their questions become critic
  lenses (`ddd-hexagonal`, `frontend`), and a project can add lenses of its own in a file named in its
  config. Project profiles are WF-20; moving `guardrails.json` is WF-19 (both added to `ROADMAP.md`).
- 2026-12-21, user: `deleteSpecOnClose` retires (D9).
- 2026-12-21, user: problem statement agreed. `/wf-close` runs before the merge (D13). The close record's
  form, the ledger phase `wf-build` (D10), `lensFile`, the Jira key `build-reported` and the `factory`
  permissions of `/wf-init` as proposed.
- 2026-12-21: `factory check WF-16 --run-checks` passes: a valid build input, every Impact mention covered,
  every new check fails, `script-tests` and `factory-tests` pass.
- 2026-12-21: goldfish round 1, GAPS (16 guesses, mostly how exactly `factory close` works). Answered in
  the text: the return value of `close()`, which commits count after the build, which report counts, the
  exact generated part, how `/wf-close` tells a stop from a skeleton, where `lensFile` lives.
- 2026-12-21: goldfish round 2, GAPS (17 smaller guesses) and critic round 1, general and `api` lens
  together (0 blocker, 10 major, 13 minor, 2 nit; 7 major and 9 minor after merging duplicates). All
  accepted by the user and written in, with these choices of the user: rebasing stays allowed and
  `factory close` verifies again (D15); old-format tickets that are built but not closed are refused
  (D18). Also added: exit codes 1 and 2 (D16), the version check, the `specDir` check, the closing of
  this ticket with the branch's versions, the names of `run-guardrails.py` that the factory imports.
- 2026-12-21, user: no fork of the repo; splitting the factory into its own repo is WF-21 (added to
  `ROADMAP.md`), after WF-16 and WF-19.
- 2026-12-21: goldfish round 3, GAPS (16 small guesses); the goldfish cap of three rounds is reached.
  Critic round 2, general and `api` lens (0 blocker, 6 major, 11 minor, 4 nit before merging); the critic
  cap of two rounds is reached. The general critic found seven projects using the plugin, not one (A13).
- 2026-12-21, user: all round-2 findings and goldfish leftovers accepted and written in: merges count and
  trigger verification (D15), uncommitted files block `factory close`, the `Factory-Close:` trailer
  (D19), the timeout rule for long check runs, exit 2 for unexpected errors, the close format in
  `--version`, legacy old-format lookup. SF-184 of `utopia-game` is written again with `/wf-design`.
  `deleteSpecOnClose` stays in a new form for `fps` (D9, replacing the earlier entry that retired it).
- 2026-12-21, user: design approved, with this residue accepted: no goldfish or critic has seen the
  round-2 fixes; the skill and README chunks are prose that the builder writes from the plan; a passing
  re-check after a rebase does not re-prove the review or the verified assumptions (A18).
- 2026-12-21, user: this build gets 10 USD per builder call and 40 USD per run, through a committed
  `.factory/config.json`, since `factory build` takes no cost option.

## Open questions
None
