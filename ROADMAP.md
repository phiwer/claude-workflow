# Roadmap

Open tasks for the phiwer workflow plugin, added as we progress. Each task is designed with
`/phiwer:wf-design <ID> <title>`. Earlier ideas that are not planned now are in the discovery
snapshot [docs/discovery/software-factory/2026-12-14-discovery.md](docs/discovery/software-factory/2026-12-14-discovery.md),
section 10.

## WF-14 An immutable spec as the contract for the build

**Goal:** define the contract for a spec that is the input to the build phase. Once a spec is
approved nothing edits it, so every result can be traced to the exact spec it came from.

**Decided (2026-12-20):**
- One Markdown file in a strict form, with a proposed template in
  [factory/spec-template.md](factory/spec-template.md). Every acceptance criterion
  names a check or is marked manual.
- A spec is identified by its ID, version and SHA-256 hash. A correction is a new version file.
- Approval goes in a small file beside the spec, progress in the chunk commits, results in one build
  report per run, the retrospective in a close record.
- `/wf-build` is retired, since it edits the spec throughout.
- A new version does not reuse chunks built under an earlier one.
- The model choice moves from the spec to the factory's config.
- The end user runs `factory check`, `factory approve`, `factory build` and `factory eval`, not
  `python3 <path>`.

**What breaks this today:** the build ticks chunks in the spec and adds As-built notes and the review
line, `/wf-close` adds the retrospective, token totals and status and edits earlier specs, and a new
build overwrites the earlier build report. The build also resumes from the ticks.

**Split (2026-12-20):** WF-14 covers the factory only: read, approve and build specs in the new format.
The standalone install is WF-15 and the skills are WF-16.

**Status:** done, built and closed 2026-12-20: [docs/specs/wf/wf-14-immutable-spec.md](docs/specs/wf/wf-14-immutable-spec.md).
That spec uses the old format, because nothing could build the new one yet.

## WF-15 The factory as a standalone install

**Goal:** the factory is installed once, outside any repo, and `factory check`, `approve`, `build` and
`eval` work from any folder on Linux, macOS and Windows. Nobody types `python3 <path>`.

**Decided (2026-12-20):** it will not be a Claude marketplace plugin.

**To settle:**
- How it is installed and updated on each system. Python standard library only at run time.
- What it takes along from the plugin: `run-guardrails.py` and `record-token-usage.py` are in
  `phiwer/scripts/`, and the skills in the plugin will still call some of them.
- How the skills find out that the installed factory fits the spec format they write, now that the two
  no longer share a version.
- Whether the project's checks stay in `.claude/guardrails.json` or move to a place without a vendor's
  name.
- A build has to run from the installed copy, so that the factory can build this repo without running
  the files it is changing.

**Depends on:** nothing. Tier: medium.

**Status:** done, built and closed 2026-12-20:
[docs/specs/wf/wf-15-standalone-install.md](docs/specs/wf/wf-15-standalone-install.md). Installed with
`uv tool install git+https://github.com/phiwer/claude-workflow`; CI on Linux, macOS and Windows. Still open:
the check after the merge to `main`, and `factory template` writes CRLF on Windows (WF-17).

## WF-16 Move the skills to the new spec

**Goal:** `/wf-design` writes specs in the new format and hands over to `factory approve`.
`/wf-close` no longer edits any spec and writes a close record instead. `/wf-build` is retired.

**To settle:**
- What `/wf-close` reads (build reports, commits) and writes: retrospective, token totals, results of
  the manual criteria, and which earlier specs this one replaces or changes.
- What happens to specs in the old format that are not built yet, here and in other projects.
- What replaces the Jira comments that `/wf-build` posts.
- Projects without `.claude/guardrails.json`: the factory needs it, `/wf-build` did not.
- Whether that file moves to `.factory/guardrails.json` in each project, next to the factory's other
  settings. Left open in WF-15 (2026-12-20). The doubt was a feature that spans several repos; a build
  works on one repo, with that repo's own checks.
- The skills get the spec format from `factory template`, so it always fits the installed factory
  (decided in WF-15), and say how to install the factory when the command is missing.
- `run-guardrails.py` and `record-token-usage.py` stay in `phiwer/scripts/` and are packed into the
  factory's install. `run-guardrails.py` can move into `factory/` when `/wf-build` goes.
- Which parts of the agents, templates and `guardrails.md` go when `/wf-build` goes.

**Not in scope:** what the skills do when a build parks. That is WF-18 (decided 2026-12-20).

**Depends on:** WF-14, WF-15. Suggested tier: medium or large.

**Status:** done, built and closed 2026-12-21:
[docs/specs/wf/wf-16-skills-new-spec.v1.md](docs/specs/wf/wf-16-skills-new-spec.v1.md), with its
[close record](docs/specs/wf/wf-16-skills-new-spec.v1.close.md). Still open: the first real `/wf-init`
upgrade, in delta-report. WF-19 fixed the two small gaps in the worktree check of `/wf-design`.

## WF-17 `factory template` writes LF on every system

**Goal:** `factory template > spec.md` gives the same bytes as `factory/spec-template.md` on Windows too.
Today stdout turns `\n` into `\r\n` there, so a spec written on Windows starts with CRLF line ends. Found
by the build review of WF-15.

**Likely fix:** in `cmd_template` (`factory/cli.py`), write the file's bytes to `sys.stdout.buffer`, or call
`sys.stdout.reconfigure(newline="\n")` first. Test with a real pipe, comparing bytes, so that the Windows CI job
catches it; today's unit test uses a wrapper with `newline="\n"` and cannot.

**Depends on:** WF-15. Before WF-16, which takes the format from this command. Tier: small.

**Status:** fixed 2026-12-20, small tier (no spec). `cmd_template` writes the file's bytes to
`sys.stdout.buffer`; `test_template_through_a_real_pipe_is_the_file_bytes` runs `factory template` as a
process and compares bytes. Confirmed by CI on Linux, macOS and Windows, 2026-12-20 (commit 0992b9f).

## WF-18 The way back from a parked build

**Goal:** when `factory build` parks a chunk (exit 1), the skills help the person choose and take one of
the two ways on: fix the code and build again with `--resume`, or correct the plan in a new spec version.
Today the factory's message is the only guide, and `/wf-design` cannot start a new version of an approved
spec.

**What exists:** a parked chunk stays uncommitted in the tree. A correction is a new file ending in
`.v2.md`, approved again, built on a branch without version 1's chunks; the factory prints the git
commands. The builder's `Spec gap:` and `Deviation:` lines are in the chunk commits and the build report.
In the discovery snapshot
[docs/discovery/software-factory/2026-12-14-discovery.md](docs/discovery/software-factory/2026-12-14-discovery.md)
this is steps 10 to 12: write a change request, park the chunk, fix the code or amend the plan.

**To settle:**
- How `/wf-design` starts a new version: what it reads (the approved version, the build report, the spec
  gaps) and what it carries over unchanged.
- Whether a skill helps decide between a fix and a new version, or the person decides from the build
  report alone.
- Who moves the work to the new branch: the person with the printed commands, or a skill.
- A failed `verify`, when all chunks are committed: whether the skills have a part in the fix.
- What `/wf-close` records for a ticket that needed more than one version, and how it adds up the tokens
  of every version and build run.

**Depends on:** WF-16. Suggested tier: medium.

**Status:** done, built and closed 2026-12-22:
[docs/specs/wf/wf-18-way-back.v1.md](docs/specs/wf/wf-18-way-back.v1.md), with its
[close record](docs/specs/wf/wf-18-way-back.v1.close.md). Factory 0.4.0 (`factory status`), plugin 3.2.0.

## WF-19 The project's checks in `.factory/guardrails.json`

**Goal:** the factory reads a project's checks from `.factory/guardrails.json`, next to its other settings,
instead of `.claude/guardrails.json`, so that a project without Claude Code needs no `.claude/` folder.

**To settle:**
- How projects move: a fallback to the old path for a while, a message that names the move, or a
  `/wf-init` upgrade that does it.
- Who else reads the file: `run-guardrails.py` (`CONFIG_PATH`), `check-rule-coverage.py`, the
  protected paths, the skills' texts and the README.
- The doubt from WF-15: a feature that spans several repos. A build works on one repo with that repo's own
  checks, so it does not seem to change the answer.

**Split from WF-16 (2026-12-21).** **Depends on:** WF-16. Suggested tier: medium.

**Status:** done 2026-12-21, as a small ticket without a spec: the installed factory protects the old file,
so a build could not have moved it. No fallback and no migration: a project moves the file itself. Needs
factory 0.3.0, which the skills check for. Also fixed the two gaps in the worktree check of `/wf-design` that
WF-16 left.

## WF-20 Project profiles

**Goal:** a kind of project (for example DDD and hexagonal, or a frontend) is described once, by
composing parts instead of copying a template: the project's checks, the critic lenses its designs are
reviewed with, and perhaps optional sections of the spec.

**What exists after WF-16:** the design templates are gone. Bundled critic lenses `ddd-hexagonal` and
`frontend`, and an optional project lens file named in the config.

**To settle:** what a profile holds, where it lives, whether the factory reads any of it, and how
`/wf-init` proposes one.

**Split from WF-16 (2026-12-21).** **Depends on:** WF-16. Suggested tier: medium.

## WF-21 The factory in a repo of its own

**Goal:** the factory lives in its own repository, with its own name, issues, CI and releases, and the
Claude Code plugin depends on it only through the `factory` command.

**Why:** the factory is vendor-neutral, installed and versioned apart from the plugin, and tested on three
systems; "claude-workflow" is the wrong name for it. Building this repo needs the installed copy, because the
factory refuses to build the repo it runs from.

**The seam to cut:**
- `run-guardrails.py` and `record-token-usage.py` in `phiwer/scripts/`: packed into the factory and also
  called by the skills. They move into the factory, and the skills call `factory` instead.
- The install and upgrade URL in the skills, the README and `/wf-init`.
- The version check of the skills (factory 0.3.0 or later since WF-19).
- CI, `pyproject.toml`, and keeping the history of `factory/` (`git filter-repo`).

**Decided (2026-12-21):** not a fork of the whole repo, and not during WF-16, which changes both sides at
once. **Depends on:** WF-16, WF-19. Suggested tier: medium.

## WF-22 The workspace: one folder per ticket, from notes to close

**Goal:** the factory is the only thing to install. Everything about a ticket, from the first notes to the
close record, is in one folder of a workspace, and the developer runs five commands: `factory design`,
`approve`, `build`, `gate` and `close`. Branches and worktrees follow from the ticket ID, and nobody
names one. A workspace can be a folder in a code repo, so a project moves in without a new repo. Later it
can become a repo of its own that holds the work of several repos and teams.

**Decided (2026-12-22):**
- The Claude Code marketplace goes. The factory ships the design prompts and the reviewers' prompts, so
  they and the factory have one version, and the version check of the skills goes.
- Design is vendor-neutral, split along the line the factory already has (decided 2026-12-22):
  - The fresh-context reviews (goldfish, critic and its lenses, researcher, outsider) are factory steps,
    run through the worker adapters as the build's workers are: `factory review <ID>` runs the goldfish
    and the critics, in parallel, with the configured vendor. Their reports are files keyed by the spec's
    hash, so `approve` can require a clean goldfish report for exactly the text it approves: gate 6
    becomes a check, not a box ticked in a chat.
  - The design session (the Elephant) is a plain markdown prompt, started through an interactive adapter
    (Claude Code first, any agentic CLI later). It needs only to read and write files, run `factory`
    commands and talk with the developer. Claude-only conveniences (multiple-choice questions, subagents
    run by the session itself) are used when the adapter has them and are not required.
- A workspace holds what is worth reading a year later: the knowledge base, as content and not links,
  the specs, approvals, build reports, token totals and close records. Run state, clones and worktrees
  are local and never committed.
- No status file. Status follows from which files exist (approval, build report, close record), so
  teams that share a workspace never edit the same file. `factory status` reads them, also for a whole
  project key.
- One folder per ticket, under its project key. Build reports and the token ledger move into it, out of
  `reportDir` and `<specDir>/token-ledger`:

  ```
  <workspace>/
    tra/                                  one folder per project key; CODEOWNERS per team
      tra-1700/
        kb/                               notes, transcripts, screenshots, anything
        tra-1700-<slug>.v1.md             the spec
        tra-1700-<slug>.v1.approval.json
        tra-1700-<slug>.v1.close.md
        builds/v1-<run>.md
        tokens.json
  ```

- A workspace can be a folder inside a code repo: the repo's `.factory/config.json` names the folder.
  delta-report is the first, and moves to a workspace repo of its own when we trust the setup. Every path
  is relative to the ticket folder, so the move is a `git filter-repo` of one folder.
- Approval is a local commit. With the workspace inside the code repo, the whole ticket, from draft to
  close record, is one branch and one pull request.
- Drafts are shared: `factory design` commits the draft to the ticket branch and pushes it.
- The branch is the ticket ID in lower case. `--branch`, `--resume` and `--allow-default-branch` go: a
  build that is run again resumes.
- Design and build run in a worktree outside the repo's folder. The factory never switches branches in
  the developer's checkout.
- `factory design <ID>` finds the workspace and the ticket folder, and earlier versions of the spec (after
  a parked build it starts version 2, as in WF-18). It runs `factory start` (WF-23) and starts the
  configured interactive agent in the ticket's worktree with the design prompt, allowed to write only in
  the ticket folder.
  When the session ends, it runs `factory check` and prints the next command or the problems, commits the
  draft and pushes. Run again, it goes on from the draft, not from the chat. It never approves.
- `gate` and `close` become two commands; today `/wf-close` does both.
- No migration and no fallback for other projects. This repo and delta-report are moved by hand.

**To settle:**
- How version 2 fits one branch and one pull request, when WF-18 builds version 2 on a branch without
  version 1's chunks.
- What `gate` judges and what `close` keeps. Proposed: gate takes the review findings and the manual
  criteria and ends in accept, fix or a new version. Close writes the retrospective and the lessons,
  opens the pull request and cleans up.
- Where a discovery lives before it has tickets. Proposed: `discovery/<slug>/` at the top of the
  workspace, linked from each ticket's `kb/`.
- The permission rules that keep the design session writing only in the ticket folder.
- What becomes of `/wf-init`, `/wf-clear-context`, `.claude/workflow/project-config.json` and its Jira
  settings. Probably the workspace's config.
- The interactive adapter's contract: how the prompt is passed, how a session is resumed, and what the
  agent is allowed to write, per vendor.
- Whether `factory review` also runs during the session (the Elephant calls it) or only at its end.
- Several repos: chunks that name their repo, paths qualified with it, an approval that pins the base
  commit of each repo, a merge order section, and an optional check across repos at verify. A new spec
  format. Each repo keeps its own `.factory/guardrails.json`.
- Several teams in a workspace repo: whether approval stays a local commit when the workspace's main
  branch is protected.

**Changes WF-21:** this repo becomes the factory, and gets a new name, instead of the factory moving out.
There is no separate plugin left to depend on it.

**Split (proposed):** too large for one spec. In this order:
1. Ticket branch and worktree from the ID, in one repo: `factory start`, drafts committed on the
   ticket branch, approve commits. This is WF-23.
2. Vendor-neutral design: `factory review` runs the reviewers through worker adapters, with reports keyed
   by the spec's hash that `approve` requires; `factory design` and `factory discover` start the design
   or discovery prompt through an interactive adapter, commit the draft and push it. The factory ships
   the prompts and the marketplace goes. Possibly two tickets: the reviews first, then the session.
3. The ticket folder, with the workspace configurable inside a code repo. delta-report moves in.
4. `gate` and `close` apart.
5. Several repos, with the new spec format.
6. The workspace as a repo of its own, with several teams. delta-report moves out.

**Depends on:** WF-18. Replaces the first `/wf-init` upgrade of delta-report, still open since WF-16.
Tier: large, as the split above.

## WF-23 A ticket's branch and worktree from its ID

Step 1 of WF-22. Designed in [docs/specs/wf/wf-23-ticket-branch.v1.md](docs/specs/wf/wf-23-ticket-branch.v1.md).

**Status:** done, built and closed 2026-12-23, in version 2:
[docs/specs/wf/wf-23-ticket-branch.v2.md](docs/specs/wf/wf-23-ticket-branch.v2.md), with its
[close record](docs/specs/wf/wf-23-ticket-branch.v2.close.md). Factory 0.5.0 (`factory start`), plugin 3.3.0.

## WF-24 Testing a ticket's work locally

**Goal:** a developer can run, debug and try out a ticket's work in the IDE and local setup they already use,
without pointing the IDE at another folder, while the factory keeps building in the ticket's worktree.

**Why:** since WF-23 a ticket is built in a worktree in a sibling folder (`<repo>.worktrees/<id>`). The IDE's
project, run configurations, debugger, indexes and local services are set up for the developer's own checkout.
Opening each worktree as a project means importing it again (Maven, Gradle, npm), rebuilding indexes, and
missing the files that git ignores (`.idea/`, `.env`, local settings). Testing a ticket, and fixing a parked
chunk by hand, should not take more than one command.

**To settle:**
- Bring the ticket to the IDE: a command that moves the ticket's branch into the developer's checkout (the
  worktree goes, when it is clean and no build runs) and moves it back afterwards. Since WF-23 finds a ticket by
  its branch, every factory command then works in the developer's checkout. Refuses when that checkout has
  uncommitted changes. This breaks WF-22's "the factory never switches the developer's checkout", but only on
  request.
- Or look without taking: check out the ticket's commit detached in the developer's checkout, for a test run
  only; changes made there are not on the branch.
- Or bring the IDE to the ticket: one fixed path that always points to the ticket being tested (a link such as
  `<repo>.worktrees/current`), opened once in the IDE. Links on Windows, and IDE caches keyed by path.
- Files that git ignores and that a run needs: copied into a new worktree from a list (like Claude Code's
  `.worktreeinclude`), or not needed when the ticket comes to the checkout. WF-23's A5 assumed no check needs
  them.
- Where new worktrees go, when not in the sibling folder (left open by WF-23): perhaps here, perhaps with the
  factory in CI (WF-13).
- What a fix by hand of a parked chunk looks like in each option, and how `factory status` says where to make
  it.

**Depends on:** WF-23. Suggested tier: medium.

## WF-25 The ticket from the branch you are on

**Goal:** in the ticket's own checkout the ID is never typed: `factory build`, `factory status` and the rest
take it from the branch that is checked out. The ID is needed only where no ticket's branch is.

**Why:** since WF-23 the branch follows from the ID (`wf-23`, `wf-23-v2`), and every ticket's worktree has its
branch checked out. Typing the ID there repeats what the folder already says. In CI, a job that checks the
branch out could run `factory build` with nothing else.

**Proposed:**
- `check`, `approve`, `build`, `status` and `close` take the ID as optional. Without it, the ticket comes from
  the branch checked out where the command runs: the reverse of WF-23's `ticket.version_of` (`wf-23` and
  `wf-23-v2` give `WF-23`). `start` keeps the ID required, since it creates the branch.
- No guessing. On the default branch, on a detached HEAD (in the middle of a rebase) or on a branch that is not
  a ticket's, the command exits 2 and asks for the ID. A branch that only looks like one (`feature-12`) gets
  "no spec for FEATURE-12 on this branch; give the ID".
- An ID given explicitly works as in WF-23, from any checkout. When it differs from the branch's ticket, the
  command says in its first line which ticket's home it works in.
- The skills drop the ID when their session runs in the ticket's home; `factory status` prints commands
  without it when run there.

**To settle:**
- Whether the printed commands (`status`'s ways on, the skills' hand-over) leave the ID out in the home, or
  always print it so that they can be pasted anywhere.
- Whether `--` or another marker is needed to tell an omitted ID from a spec path in the future.

**Depends on:** WF-23. Suggested tier: small to medium.

## WF-26 The branch-name rule as a guardrail check

**Goal:** `[GIT-1]` in `CLAUDE.md` (read a branch name from its full ref, never with `--short` or
`%(refname:short)`) is enforced by a check in `.factory/guardrails.json`, not only by prose.

**Why:** WF-23 found the same mistake twice, in the factory code and again in its fix to `/wf-close`: with a tag
of the same name, the short form prints `heads/<name>`. A rule that only lives in prose is read by the builder
but never checked; `check-rule-coverage.py` lists it as `prose only`.

**Proposed:**
- Fix the two uses left: `factory/common.py` `default_branch` reads `origin/HEAD` with `symbolic-ref --short`,
  and `factory/status.py` `_newer_elsewhere` prints other branches through `%(refname:short)`.
- Add a check that fails on the short forms in code, with `"rules": ["GIT-1"]`, for example
  `! git grep -n -E 'refname:short|symbolic-ref.*--short|--abbrev-ref' -- 'factory/*.py' 'phiwer/scripts/*.py' ':!**/tests/**'`.

**To settle:** whether the skills' markdown is searched too (`/wf-close` names `refname:short` to warn against
it), and whether `--abbrev-ref` belongs in the pattern.

**Depends on:** WF-23. Suggested tier: small.

## WF-27 Token rows per phase when phases share a session

**Goal:** each ledger row counts only its own phase's tokens, also when one session runs several phases.

**Why:** `record-token-usage.py` records running totals of the session. In WF-23 the design and the close ran in
one session, so the `wf-close` row (33.7M) also held the design's 16.1M, and the close record's token total
counted them twice.

**Proposed:** record the session ID with each row, and subtract the earlier rows of the same session (main and
per subagent type) before writing a new one.

**To settle:** what to do with the existing ledgers, whose rows have no session ID; and whether a resumed or
compacted session keeps its ID.

**Suggested tier:** small.

## WF-28 `factory design`: the design session starts in the ticket's home

**Status:** done, built and closed 2026-12-23:
[docs/specs/wf/wf-28-factory-design.v1.md](docs/specs/wf/wf-28-factory-design.v1.md), with its
[close record](docs/specs/wf/wf-28-factory-design.v1.close.md). Factory 0.6.0 (`factory design`), plugin 3.4.0.

**Goal:** one command, from anywhere in the repo, starts the design of a ticket in its home:
`factory design <ID>` runs `factory start <ID>` and starts Claude Code there with `/phiwer:wf-design <ID>`.
Nobody changes folder or starts a second session.

**Why:** since WF-23, `/wf-design` started outside the ticket's home can only stop and send the developer to a
new session there. Found on the first real use, WF-26 (2026-12-23): the developer ran `/wf-design`, and was
asked to `cd`, start Claude Code again and run it again. This is the first piece of WF-22 step 2, without its
vendor-neutral prompt and `factory review`. Until then, the same by hand:
`cd "$(factory start <ID>)" && claude "/phiwer:wf-design <ID>"`.

**Proposed:**
- `factory design <ID> [<description>]`: run `factory start <ID>`, then the interactive command in the home,
  with the terminal handed over. Exit code is the session's.
- The command comes from `.factory/config.json`, default Claude Code with `/phiwer:wf-design <ID> <description>`,
  in a shape that WF-22's interactive adapter can grow from.
- `/wf-design` run outside the home prints `factory design <ID>` instead of the change of folder and the new
  session.

**To settle:**
- Replace the factory's process (`exec`) or run the session as a child; Windows has no `exec`.
- How the description is passed and quoted, and how a design is taken up again (a new session reading the
  context file, or the agent's own resume).
- Whether `/wf-design`, already in a Claude Code session, switches that session into the home instead
  (Claude Code can enter an existing worktree), and what that does to the session's permissions and token
  ledger.
- What runs after the session ends: nothing yet, or `factory check` and the next command (WF-22 step 2 adds
  the draft commit and push).

**Depends on:** WF-23. Comes before WF-26. Suggested tier: medium.

## WF-29 `factory close`: the close session starts from the factory, and no skill orchestrates

**Goal:** closing a ticket is started by one deterministic command, as designing is since WF-28:
`factory close <ID>` finds the ticket's home, starts the interactive close session there, and then does the
deterministic part itself. No skill starts, chains or hands over to another phase; skills are only the prompt
of a session that the factory started.

**Why:** decided 2026-12-23, while designing WF-28: all orchestration is code. Today `/wf-close` is the entry
point. It sends the developer to a new session in the home when started elsewhere, and it runs
`factory close` itself at the end, so whether the close record gets checked depends on the session following
its skill. The same holds for the hand-overs: `/wf-design` ends by telling the developer to run `/wf-close`.

**Proposed:**
- `factory close <ID>`: find the home (as `factory start`, refusing when the ticket has none), refuse without a
  terminal, run the configured close session in the home with the terminal handed over, as `factory design`
  does. Afterwards, the factory checks and completes the close record, the step that `factory close` does
  today, and prints what is left for a person, or the next command (merge, clean-up).
- The command comes from `.factory/config.json`, next to `design`: default Claude Code with
  `/phiwer:wf-close <ID>`, in the same shape.
- `/wf-close` no longer runs `factory close`, and no longer sends the developer to another session; started
  outside a session of the factory, it says to run `factory close <ID>`.
- Every hand-over in the skills names factory commands only: `/wf-design` ends with `factory approve`,
  `factory build` and `factory close`, never with a skill.

**To settle:**
- The name of today's non-interactive step, which scripts and CI may call: a flag (`factory close <ID>
  --record-only`), or its own command. WF-22 splits `gate` (findings, manual criteria) from `close`
  (retrospective, lessons, clean-up); whether this ticket already makes that split, or keeps one session.
- What the factory does when the session ends without a complete close record: exit 1 with what is missing,
  as `factory close` does today, and whether the session's exit code counts at all.
- Whether `/wf-discover` gets the same treatment (`factory discover`, WF-22 step 2), here or there.
- How `/wf-close` knows it was started by the factory (an environment variable set by the factory, or none:
  the skill just never runs `factory close`).

**Depends on:** WF-28 (the session start and the config shape). Part of WF-22 steps 2 and 4.
Suggested tier: medium.

## WF-30 Output that shows the forest: `approve`, `check` and `build` say what a result means

**Goal:** someone who does not know the factory's internals sees at a glance whether all is well, what happens
next and what is left for them to do. The details are there on request.

**Why:** found on the first runs of WF-26 (2026-12-25). Before a build, the checks of `new` criteria have to
fail, and the factory knows it, but prints `branch-names: fail`. In `factory build`, three such lines are
followed by `PASS`, which looks like a contradiction. `factory approve` gives no overall verdict, and prints
the raw commands, every file and one row per criterion with equal weight; the manual criteria, the only part a
person has to act on, are somewhere in the middle.

**Decided (2026-12-25):** one ticket covers `factory approve`, `factory check --run-checks` and
`factory build`.

**Proposed:**
- One shared wording for check results. An expected failure never shows as `fail`: `ok, fails until the build`
  or `ok, passes`. Only a real surprise is shown as a problem, with its output and what to do next. The lines
  come from `baseline` in `factory/against_repo.py`, which all three commands use.
- `approve` gives the verdict first, then what the build may change and what the person checks afterwards:

  ```
  Checks: all 6 as expected
    3 prove the new behaviour: they fail now and must pass after the build
    3 guard what exists: they pass now and must still pass

  The build may change 5 files, none of them protected, in 1 chunk:
    1. Read the last two branch names from their full refs

  For you to check after the build:
    AC8  the clean-up step in phiwer/skills/wf-close/SKILL.md

  Approve this spec? Nothing can change it afterwards. [y/N]
  ```

- The files, the commands and the table of criteria go behind `--details`. The spec's own commands are still
  shown before "Run them now?", because the person agrees to run them.
- `build` prints numbered steps with plain names, not `preflight` and `implement chunk 1 attempt 1/3`:

  ```
  [1/4] Checking the starting point ... ok (100s)
          3 checks fail now and must pass after the build
          3 checks pass now and must still pass
  [2/4] Chunk 1 of 1: Read the last two branch names from their full refs
          writing the code, attempt 1 of 3 ...
  [3/4] Checking the finished work
  [4/4] Reviewing the changes
  ```

**To settle:**
- Whether the build report and `factory status` get the same wording.
- What exactly `--details` shows, and whether `build` has it too.
- The short text of a manual criterion in `approve`: the spec has only its full text.
- What a parked or failed build prints in this style, next to the ways on of WF-18.

**Depends on:** nothing. Suggested tier: medium.
