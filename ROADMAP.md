# Roadmap

Open tasks for the phiwer workflow plugin, added as we progress. Each task is designed with
`/phiwer:wf-design <ID> <title>`. Earlier ideas that are not planned now are in the discovery
snapshot [docs/discovery/software-factory/2026-12-14-discovery.md](docs/discovery/software-factory/2026-12-14-discovery.md),
section 10.

## Order

Decided 2026-12-25, after a review of the factory against a general guide to software factories:

1. WF-35: worktrees become an option (put first later the same day), done
2. WF-30: output that says what a result means, done
3. WF-29: `factory close` starts the close session, done
4. WF-34: run the tests in parallel (placed 2026-12-26, because it makes the extra check runs of WF-31 cheaper), done
5. WF-31: prove that the new tests test the change, done
6. WF-41: `factory view` (placed 2026-12-26, so that WF-38 can describe it and WF-32 can use it), done
7. WF-38: the rework of the README (placed 2026-12-26, so that WF-32 can follow it), done
8. WF-32: one real utopia-game ticket, SF-202, through the factory (delta-report until 2026-12-28), done
9. WF-57: a build does not run the same check twice (placed 2026-12-30, because it makes every later build faster), done
10. WF-60: a build may change the `.claude/` files its chunk lists (placed 2026-12-30, the warning first, because it parked a
    build), done
11. WF-53: a new worktree is ready for the checks (placed 2026-12-30, because its stopgap `frontend-install` keeps the frontend
    checks of utopia-game from using the `paths` of WF-57 one by one), done
12. WF-59: numbers for coupling and cohesion (placed 2026-12-30, before WF-58, which needs the same dependencies from the
    code, and before utopia-game changes its architecture)
13. WF-58: diagrams of what a ticket changes in the architecture (placed 2026-12-30, before WF-54, because WF-32 showed a
    clear need for them, and that a design can find the rules by itself)
14. WF-33: `factory stats`, with WF-27 before it (moved up from last on 2026-12-30: the factory is improved further without a
    separate trial against plain Claude Code, so the evidence has to come from the normal tickets)
15. WF-54: every role knows the project's rules, and the spec answers them (placed 2026-12-30)
16. WF-20: project profiles (placed 2026-12-30, after WF-54 for its rule format)
17. WF-43: where review findings get fixed (placed 2026-12-26, after WF-32 for its evidence; moved after WF-20 on
    2026-12-30, because SF-203 and SF-202 passed every chunk on the first attempt and left only small findings)
18. WF-62: slow checks run once, at the end of a build (placed 2026-12-30, with WF-43, because both need a repair after the
    chunks; it moves up if the first utopia-game builds with WF-57 still spend much of their time in slow suites)
19. WF-40: `factory shell-init` (placed 2026-12-26, after WF-32 because it only matters with worktrees on)
20. WF-7: the structural contract (its size is looked at again after WF-58, which may cover much of it)

WF-36 and WF-37, in that order, come after WF-32 (added later the same day); their place beside WF-7 and WF-33 is
not decided.

WF-39, `/wf-design` only from `factory design`, was added 2026-12-26; its place is not decided.

WF-42, who writes the tests, was added 2026-12-26. It waited for WF-32, which is done, and can be decided now.

WF-44, `factory init`, was added 2026-12-28; its place is not decided.

WF-45, designing a ticket that touches several repos, was added 2026-12-28. It is done. WF-46 and WF-47 were
split from it the same day, and come after it; their places are not decided.

WF-48, from `CLAUDE.md` to `AGENTS.md`, was added 2026-12-28, and is done.

WF-49, routing files and contracts between repos, and WF-50, a discovery that names the repos, were added 2026-12-28 during
the design of WF-45. Both come after it; their places are not decided.

WF-51, no command needs to know the ticket's folder, was added 2026-12-28, from the trial of WF-45 on OPS-15. It was put next,
before WF-32 (decided later the same day), and is done.

WF-52, where the roadmap of a ticket in several repos belongs, was added 2026-12-28, during the design of WF-51; its place is
not decided.

WF-53, a new worktree is ready for the checks, was added 2026-12-28, while setting up utopia-game for WF-32, and
placed 2026-12-30.

WF-20, project profiles, was rewritten 2026-12-29. It comes before `factory init` (WF-44) lets a project choose a profile.

WF-55, `factory design` reads the brief from a file, was added 2026-12-29, before the trial of SF-202; its place is not
decided.

WF-56, where the rules for some files live, was added 2026-12-29, during the design of WF-48. It is open for discussion: no
solution is chosen. It comes after WF-54, or is settled together with it.

WF-60, a build that may change the `.claude/` files its chunk lists, was added 2026-12-30, after it parked a build, and
placed the same day.

WF-61, checks that run at the same time, was split from WF-57 on 2026-12-30; its place is not decided. The
spec and the build report of WF-57 call it WF-58, a number that another ticket got the same day.

WF-63, a graphical interface for the factory, was added 2026-12-30. It comes after WF-33, which calculates its numbers; its exact
place is not decided.

WF-25, commands without the ID, was paused until WF-51 was done. It is, so whether WF-25 is still worth doing can be decided now.

WF-22 stays active beside this list. WF-24 was paused until WF-32 was done. It is, so what is left of WF-24 can be decided now.

## WF-7 The structural contract

**Goal:** only a person creates structure. The spec declares the new public types, packages and dependencies
between packages, and a guardrail check fails a chunk that adds any other. Nothing declared means that nothing
may be added.

**Why:** the discovery gave this a higher priority than the build runner, which came first only so that the
check could not be skipped. It left this roadmap on 2026-12-20. Until it exists, a build may add any structure
inside the files that its chunk lists. The discovery has the reasoning and the full task, in sections 6, 8
and 10.

**To settle:**
- The format of the declared block, and how a project supplies its current public surface (proposed in the
  discovery: a configured command).
- Whether dependencies between packages matter more than new types. In WF-32 the builder added no type that the spec did not
  name. But the spec led to 16 new package dependencies that it did not list, and package pairs that depend on each other
  in both directions went from 11 to 19. No review, check or person noticed.
- Whether the constraints file, the contract critic lens and the change-request format belong here or in a
  ticket of their own.

- What is left after WF-58, which compares the planned dependencies with those in the code (2026-12-30).

**Depends on:** WF-3 (done). The spec structure check that it also needed (WF-5) is largely covered by
`factory check`. After WF-32. Suggested tier: large.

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

**Goal:** a project picks the profiles that fit its parts, and gets their rules, checks and review questions. There is no
single set of rules for every application.

**Why:** the user, 2026-12-29: rules that are right for one kind of application are wrong for another. A project built with
DDD wants entities that own their logic. The game server of utopia-game is a game engine, where a rich domain model would
not work: the data is open and the logic is in stateless systems, closer to structured programming. A reviewer with the
DDD rules would call that an anemic model, and be wrong.

**What exists after WF-16:** the design templates are gone. Bundled critic lenses `ddd-hexagonal` and `frontend`, and an
optional project lens file named in the config.

**Input:** the [guardrail catalogue](docs/discovery/software-factory/2026-12-29-guardrail-catalogue.md) of 2026-12-29, still
exploring. It has generic rules for hexagonal architecture and DDD, grouped in packs, with a bad and a good example of each,
and a list of [what the factory needs](docs/discovery/software-factory/2026-12-29-guardrail-catalogue.md#what-the-factory-needs)
for them. Its "profile" is only a project's settings, such as package names; what this ticket calls a profile is closer to its
packs.

**Proposed, agreed with the user 2026-12-29 in outline:**
- **A profile covers a part of a repo,** by globs, not the whole application. utopia-game needs three: data-oriented for
  `game-server`, layered Spring for `backend` and React for `frontend`.
- **A profile holds** rules in the format of WF-54, the checks that enforce them, such as an ArchUnit test, and review
  questions for what software cannot check. A small base is shared by most profiles, for example that every class belongs to a
  known layer. Without that rule, a check that only looks at marked classes is dodged by leaving out the mark.
- **Copied into the project, and replaced whole.** The project shows exactly what applies and works by itself. An update
  replaces the copies, so there is nothing to merge, and the person reviews the diff and commits it. Nothing changes until
  someone asks for it.
- **Nobody edits a copy.** What belongs to the project is in a file of its own: which profile covers which folder, its
  package names, its own rules, and the profile rules that it turned off, each with a reason. A copied test reads the
  package names from there. For example:

  ```text
  .factory/
    profiles/data-oriented/    copied, never edited
    rules.json                 the project's own
  ```
- **A rule keeps its id for good,** and the id of a removed rule is never used again, or a rule that is turned off could
  come to mean another one.
- **An existing project** starts with today's breaches in a list that may only shrink (`shrinkOnlyPaths`, and ArchUnit's
  frozen rules), so that only new breaches fail. The same holds for a new rule that comes with an update.
- **Start small:** copy the files and record the version. An update is the same copy again, read with `git diff`. A command
  that lists new, changed and removed rules comes when it is missed.
- **Two profiles first:** data-oriented, from utopia-game (the rules of SF-203 and its `game-engine.md`), and DDD with ports
  and adapters. They are so different that they show whether the format holds.
- **Who owns what (agreed with the user 2026-12-30).** Today the reusable rules are split: some in the factory, some written by
  hand in each project. The factory owns the reusable part: a rule, its test, its message and its review question. The project
  owns its choices: which profile covers which folder, its package names, the rules it turned off, and the rules that make sense
  only there. The project still holds a copy of the profile, as above.
- **A choice that projects make differently is a named setting,** not a fixed rule and not a sentence to interpret. The first is
  which frameworks the domain may use, for example Spring, JPA and jMolecules. A project where the domain classes are the JPA
  entities then shares the rule "the domain depends on no outer layer" with one that keeps its domain free of frameworks. The
  text that the designer, the builder and the reviewer read is made from the setting, so that it cannot say something else.
- **The DDD profile starts in a real project.** TB-2 in trackerbench writes the layer tests, with the package names and the
  settings in a file of their own. This ticket then moves the tests here, already tried on a real project.

**To settle:**
- Where the profiles live: in this repo, or in one of their own. This repo is public, so a rule that comes from a private
  project is written anew, with its own examples.
- How a hand edit of a copy is found: proposed is a checksum that `factory check` compares. The copies are also protected
  from builders.
- Whether `factory check` says that a newer version exists. It should not stop anyone.
- What happens where two profiles cover the same file.
- How a profile's check reaches the build tool, for example ArchUnit as a dependency in the project's `pom.xml`.
- How a rule that a project learned gets back into the profile.
- Whether the critic lenses become part of the profiles.
- How a profile is chosen: `factory init` asks (WF-44), and may suggest one for an existing project.

**Split from WF-16 (2026-12-21).** **Depends on:** WF-54, for the format of a rule. Comes before the choice of profile in
WF-44. Suggested tier: large, or split: the format and the copy first, then one ticket per profile.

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
- Several repos, and the catalogue of services: moved to WF-45, WF-46 and WF-47 (2026-12-28).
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
5. Several repos, with the new spec format. This is WF-45, then WF-46.
6. The workspace as a repo of its own, with several teams. delta-report moves out.

**Depends on:** WF-18. Replaces the first `/wf-init` upgrade of delta-report, still open since WF-16.
Tier: large, as the split above.

## WF-23 A ticket's branch and worktree from its ID

Step 1 of WF-22. Designed in [docs/specs/wf/wf-23-ticket-branch.v1.md](docs/specs/wf/wf-23-ticket-branch.v1.md).

**Status:** done, built and closed 2026-12-23, in version 2:
[docs/specs/wf/wf-23-ticket-branch.v2.md](docs/specs/wf/wf-23-ticket-branch.v2.md), with its
[close record](docs/specs/wf/wf-23-ticket-branch.v2.close.md). Factory 0.5.0 (`factory start`), plugin 3.3.0.

## WF-24 Testing a ticket's work locally

**Status:** paused 2026-12-25, until WF-32 was done; it is since 2026-12-30, and what is left is to be decided. Mostly replaced by WF-35: without a
worktree, the ticket is already in the developer's checkout. What is left is for those who keep worktrees on.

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

**Status:** paused 2026-12-28 until WF-51 was done. It is, so whether this is still worth doing is to be decided. WF-51 makes the ID
work from anywhere, so leaving it out helps only on a ticket's own branch, and not in a workspace.

**Goal:** in the ticket's own checkout the ID is never typed: `factory build`, `factory status` and the rest
take it from the branch that is checked out. The ID is needed only where no ticket's branch is.

**Why:** since WF-23 the branch follows from the ID (`wf-23`, `wf-23-v2`), and every ticket's worktree has its
branch checked out. Typing the ID there repeats what the folder already says. In CI, a job that checks the
branch out could run `factory build` with nothing else.

**Proposed:**
- `check`, `approve`, `build`, `status`, `view` and `close` take the ID as optional. Without it, the ticket comes from
  the branch checked out where the command runs: the reverse of WF-23's `ticket.version_of` (`wf-23` and
  `wf-23-v2` give `WF-23`). `start` keeps the ID required, since it creates the branch.
- No guessing. On the default branch, on a detached HEAD (in the middle of a rebase) or on a branch that is not
  a ticket's, the command exits 2 and asks for the ID. A branch that only looks like one (`feature-12`) gets
  "no spec for FEATURE-12 on this branch; give the ID".
- In a workspace (WF-45) the ID stays required, because it has no ticket branch.
- An ID given explicitly works as in WF-23, from any checkout. When it differs from the branch's ticket, the
  command says in its first line which ticket's home it works in.
- The skills drop the ID when their session runs in the ticket's home; `factory status` prints commands
  without it when run there.

**To settle:**
- Whether the printed commands (`status`'s ways on, the skills' hand-over) leave the ID out in the home, or
  always print it so that they can be pasted anywhere.
- Whether `--` or another marker is needed to tell an omitted ID from a spec path in the future.

**Depends on:** WF-23 and WF-45 (both done), and WF-51, which changes the same commands. Suggested tier: small to medium.

## WF-26 The branch-name rule as a guardrail check

**Status:** done, built and closed 2026-12-25:
[docs/specs/wf/wf-26-branch-name-check.v1.md](docs/specs/wf/wf-26-branch-name-check.v1.md), with its
[close record](docs/specs/wf/wf-26-branch-name-check.v1.close.md). The check `branch-names` in
`.factory/guardrails.json` enforces GIT-1, in the code and in the skills.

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

**Status:** done, built and closed 2026-12-26:
[docs/specs/wf/wf-29-factory-close.v1.md](docs/specs/wf/wf-29-factory-close.v1.md), with its
[close record](docs/specs/wf/wf-29-factory-close.v1.close.md). Factory 0.9.0 (`factory close`), plugin 4.0.0.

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

**Status:** done, built and closed 2026-12-25:
[docs/specs/wf/wf-30-clear-output.v1.md](docs/specs/wf/wf-30-clear-output.v1.md), with its
[close record](docs/specs/wf/wf-30-clear-output.v1.close.md). Factory 0.8.0.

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

## WF-31 Prove that the new tests test the change

**Status:** done, built and closed 2026-12-26:
[docs/specs/wf/wf-31-prove-new-tests.v1.md](docs/specs/wf/wf-31-prove-new-tests.v1.md), with its
[close record](docs/specs/wf/wf-31-prove-new-tests.v1.close.md).

**Goal:** a chunk passes only when its new checks depend on the code it changed, and a person sees when a build
took something out of an existing test.

**Why:** a `new` check has to fail before the build, but `baseline` in `factory/against_repo.py` accepts almost
any failure, and usually the check fails only because its test does not exist yet. The builder then writes that
test, so an empty one would pass. Only the reviewer could notice, and its verdict does not stop a build.

**Proposed:**
- After a chunk has passed its guardrails, run its `new` checks again with the tests kept and the other files
  as they were before the chunk. Each has to fail; one that passes fails the chunk.
- The build report lists the lines that the build removed from test files that existed before it.

**To settle:**
- How the factory knows which files are tests: probably a list of globs in `.factory/guardrails.json`.
- Checks that are no tests, such as a `grep` over a skill or a version number, and chunks that change only
  tests.
- Several chunks behind one criterion: which state "before" is.
- Where the old state is put together: a temporary worktree leaves the build's own tree alone, but lacks the
  files that git ignores.
- The extra time, when the checks are already a large part of a build (5.1 of 8.6 minutes in WF-26).
- Whether a person can also approve tests written during the design, which no chunk may then change. Today a
  failing test in the project's own suite stops the approval.

**Known limit:** for a new module the check fails without the code whatever the test asserts, so a weak test
still passes there. The reviewer stays the only guard for that.

**Depends on:** nothing. Suggested tier: medium.

## WF-32 One real utopia-game ticket through the factory

**Status:** done 2026-12-30. SF-202 passed all 5 chunks on the first attempt, in 107 minutes and for 12.62 USD. What it
showed, with SF-203 beside it: [docs/experiments/2026-12-30-first-java-ticket.md](docs/experiments/2026-12-30-first-java-ticket.md).
The findings are in WF-7, WF-43 and WF-54.

**Goal:** one real ticket of utopia-game goes from design to close with the factory, and what goes wrong
becomes tickets here. The ticket is SF-202, Age Reset Removes Provinces (decided 2026-12-28, in place of a
delta-report ticket).

**Why:** the factory has only built this repo, which is Python with the standard library only. utopia-game has
three Maven modules, a React frontend and Postgres, so it tests what this repo cannot: slow checks, a real build
tool, tests that need Docker, and a ticket that crosses several modules. SF-202 is needed anyway, and probably
adds some structure, as input for WF-7.

**Proposed:**
- Set utopia-game up by hand: `.factory/guardrails.json` with its compile and test checks, and
  `.factory/config.json` where the defaults do not fit. What is awkward is input for WF-44. The workspace of
  WF-22 is not needed first.
- If the design shows that SF-202 is larger than medium, split it, for example the Chancellery button.
- Note the time and cost per phase, the attempts, the hand-backs, the fixes after the build's review, and the
  structure that the builder added without the spec asking for it.

**Known limit:** utopia-game has ArchUnit rules since SF-203 (2026-12-29), but only a few, and all about which classes
may depend on which. So this trial shows what such rules catch of the undeclared structure, not what a fuller set would.

**To settle:** which checks are fast enough to run after every chunk.

**Depends on:** WF-31, by the order above. Suggested tier: none, it is a trial; the ticket has its own.

## WF-33 `factory stats`: how the factory does over many tickets

**Goal:** one command adds up what the factory already records, so that a trend is visible.

**Why:** every run records its steps, attempts, times and cost, and every close its later commits, but nothing
adds them up. By hand on 2026-12-25, over WF-14, 16, 18, 23, 26 and 28: 23 of 24 chunks passed at the first
attempt, yet WF-16, 18, 23 and 28 needed fixes after a clean review.

**Proposed:** per ticket and in total:
- chunks that passed at the first attempt, retries and parked builds
- tickets with fix commits after a clean build review
- cost and tokens of design, build and close, with failed runs included
- time spent in checks and in LLM calls

**Added 2026-12-30:** `--json` prints the same numbers for other programs. The numbers are calculated only here, so the terminal
and the interface of WF-63 cannot disagree.

**To settle:**
- What can come from committed files only (build reports, close records, the ledger), since the run folders are local.
- How the run records are kept. They hold the time of every step and check, git ignores them, and they are gone when their
  worktree is deleted. A trend needs them for longer: for example as a copy in one folder for all repos, or as a short
  summary that is committed at the close. No record may leave the machine without the user asking for it.
- How fixes are told from other commits after the build.

**Depends on:** WF-27, or the tokens of phases that share a session are counted twice. Suggested tier: small.

## WF-34 Run the tests in parallel

**Status:** done 2026-12-26, as a small ticket without a spec: `factory/tests/run_parallel.py` shares single
tests, not files or classes, between processes, one per core and at most 8. The factory tests went from 116 to
19 seconds on Linux with 20 cores, and in CI from 15 to 7 minutes on Windows (4 processes), from 7 to 3 on macOS
(3) and from 2.5 to 1 on Linux (4), compared with the run of WF-30 on 2026-12-25. Not decided: whether the macOS
job may block a merge.

**Goal:** the factory tests take a fraction of the time, in CI and in every build and close, without testing less.

**Why:** `unittest` runs everything one after another. In CI the factory tests take 11 of the 12 minutes of the
Windows job, 4 to 6 on macOS and under 2 on Linux (runs of 2026-12-23), and every push waits for Windows. A
runner of our own would not help: the slow systems are the ones it could not run easily, and the repo is public.

**Measured (2026-12-25, Linux, 20 cores):** the 8 test files, each in its own process and 6 at a time, all pass,
in 35 seconds. Their times add up to 103 seconds. `test_build.py` (35 s) and `test_status.py` (26 s) are the
longest, so one process per file can never be faster than `test_build.py`.

**Proposed:**
- A small runner, standard library only, that starts one process per test file, at most as many at a time as
  there are cores, prints the output of the ones that fail, and fails when any of them fails or runs no test.
- The check `factory-tests` in `.factory/guardrails.json` and `.github/workflows` both use it.
- Split `test_build.py` if it holds up the rest.

**To settle:**
- Whether to split by file or by test class.
- How many processes the GitHub runners take before the tests that depend on timing or signals get unreliable.
- Whether the macOS job may block a merge: on 2026-12-25 it failed once because GitHub had no free runner.

**Depends on:** nothing. It makes the extra check runs of WF-31 cheaper. Suggested tier: small.

## WF-35 Worktrees are an option

**Status:** done, built and closed 2026-12-25:
[docs/specs/wf/wf-35-optional-worktrees.v1.md](docs/specs/wf/wf-35-optional-worktrees.v1.md), with its
[close record](docs/specs/wf/wf-35-optional-worktrees.v1.close.md).

**Goal:** a ticket is designed, built and closed on its branch in the developer's own checkout. A worktree of
its own is a setting, for those who want several tickets side by side.

**Why:** since WF-23 every ticket gets a worktree, and for one person with one ticket at a time that is more
trouble than it is worth (the user, 2026-12-25). In WF-26 alone, the same roadmap entry ended up in two checkouts
and blocked the close, and roadmap numbers that were taken in the main checkout looked free in the worktree.
The IDE and local setup do not follow to the other folder either (WF-24).

**Proposed:**
- A key in `.factory/config.json`, such as `"worktrees": true`, off by default. Only `factory start` (and so
  `factory design`) reads it. The other commands find the ticket's home by its branch (`find` in
  `factory/ticket.py`), which already covers the main checkout.
- Off: `factory start <ID>` switches the checkout it runs in to the ticket's highest version branch, or creates
  `<id>` there, with the same choice of branch as today. It needs a clean tree, see below.
- On: as today.
- A ticket whose branch is already checked out somewhere stays there, whatever the setting says.
- The skills and the README stop assuming a worktree. `/wf-close` already prints a different clean-up when the
  home is the main checkout.
- Not the old `worktreesEnabled`: that used Claude Code's worktrees and other branch names (WF-23, D4).

**Decided (2026-12-25):** a ticket starts from a clean tree.
- When `factory start` has to switch branches, it refuses if git shows any changed, staged or untracked file. It
  names the files and the ways out: commit them, move them away, or have git ignore them (`.gitignore`, or
  `.git/info/exclude` for one person's files). `.claude/workflow/` does not count, as in the build.
- Untracked files count because a check can see them: a test could pass here thanks to a file that was never
  committed, and fail in CI.
- `factory build` and `factory close` already refuse such files, so this only says it earlier. And with a clean
  tree at the start, every new file is the build's, so nothing has to record which files were there before.

**Known limit:** files that git ignores, such as `.env` or build output, do not stop a start, and a check can
depend on them. A new worktree does not have them; the developer's checkout does. CI finds it, on a fresh checkout.

**To settle:**
- Where a new branch starts: at the HEAD of the checkout, as today, may now be another ticket's branch.
- What happens when `factory start` is run for a second ticket while the first is parked or being built in the
  same checkout.
- That `factory build` runs in the checkout the developer edits: whether edits during a build are noticed, and
  WF-23's D5, which takes uncommitted files that the open chunk lists for that chunk's work.
- WF-22 says that the factory never switches the developer's checkout; this changes that.
- What is left of WF-24 afterwards, and whether to close it.

**Depends on:** WF-23. Suggested tier: medium.

## WF-36 Evals that tell models apart: project rules, harder cases, price against performance

**Goal:** for each step of the factory, one table shows which model does the work well enough, and at what price.

**Why:** the evals already run a case with any worker (`--worker`) and compare two runs (`--baseline`), but there are
only two cases for `implement` and two for `review`, all tiny. Most models may pass them all, and then the cheapest one
wins without proof. The reviewer also judges every project rule in `CLAUDE.md` and `.claude/rules`, mapped to a check or
not, and no case shows whether it finds a breach.

**Proposed:**
- Cases for rules that an LLM judges (the user's idea, 2026-12-25). For each rule a pair: a change that breaks it, and a
  similar one that keeps it. The existing graders are enough: `anyMatch` on the finding's `rule` and `file`, and
  `noneMatch` or the verdict for the clean one. Start with rules that no check can enforce.
- Harder cases from past tickets, first WF-16, 18, 23 and 28, which needed fixes after a clean review.
- A comparison of several workers in one table: for the reviewer the breaches found and the false alarms, for the builder
  the pass rate, and for both the cost per passed trial and the time.

**The user's preference (2026-12-26, at the close of WF-31):** "All of the rules should ideally be added as isolated
LLM tests if possible, without having them in CLAUDE.md or AGENTS.md." Two first cases, both for `review`, neither
with a rule in `CLAUDE.md`:
- Code that moves or restores files in a developer's checkout misses a path that changes between file, folder and
  link, or follows a linked folder. The defects of WF-31 (fixed in 11d9278 and d9b2e0b) are the material.
- A test gives the code a command that must fail, and never checks what the command saw, so it passes whatever the
  state was.

**To settle:**
- Where a project keeps the cases for its own rules, and whether a rule without a pair is reported, as
  `check-rule-coverage.py` does for checks.
- Whether rules are judged all at once, as now, or in smaller groups with a cheaper model.
- How many trials a comparison needs before a difference counts.
- How to keep the reviewer's prompt from being tuned to the cases: some of them are held back.

**Depends on:** nothing for the rule cases; WF-32 gives cases from a Java project. Suggested tier: medium.

## WF-37 Models from OpenRouter as workers, with their cost

**Goal:** any role can be filled by a model behind an API key, such as one from OpenRouter, and its cost counts like that
of the others.

**Why:** the `command` adapter runs any program, but always reports no usage and no cost. An eval then shows $0, and
`maxCostUsdPerRun` does not stop a build.

**Proposed:**
- Start with the reviewer. It only reads and gets the whole diff, so it is the safest place for another model.
- A worker that reports its tokens and cost. OpenRouter returns the cost with every response.
- The API key comes from an environment variable, never from the committed config, and is not in any record of a run.
- The builder later: it needs an agent that edits files and runs commands. OpenCode is a candidate; OpenRouter does not
  support models of other vendors in Claude Code.

**To settle:**
- How the reviewer reads files around the change and the project's rules: through an agent, or in the prompt.
- Whether OpenCode reports the cost of a run without a terminal. Not verified.
- Which projects may send their code to OpenRouter and the provider behind it.
- How a builder of another vendor is kept from committing and pushing, as `DENIED_TOOLS` does for Claude Code.

**Depends on:** WF-36, to judge the result. Suggested tier: medium.

## WF-38 A README that starts simple: who does what, then one rule at a time

**Status:** done, built and closed 2026-12-28:
[docs/specs/wf/wf-38-simple-readme.v1.md](docs/specs/wf/wf-38-simple-readme.v1.md), with its
[close record](docs/specs/wf/wf-38-simple-readme.v1.close.md).

**Goal:** a developer who has never seen the workflow understands from the README who does what at each stage, takes
one small ticket through it, and then knows how to add rules one at a time.

**Why:** the workflow was reworked from 3.0.0 to 4.0.0 (the factory, `factory design`, `factory close`, optional
worktrees), and the README was updated ticket by ticket. It opens with installing and five sections about upgrading,
explains the flow in one dense table, and gives the simplest use and the rarest option equal weight. Nowhere does it
show the main idea: which parts are deterministic code, which are an LLM's judgment, and which are a person's decision.

**Proposed:**
- **A diagram near the top**, a sequence diagram in lanes (the user's idea, 2026-12-26). The stages run horizontally:
  start, design, approve, build, close, merge. The lanes are stacked vertically, one for each kind of determinism:
  - *Human:* decides. Describes the change, argues the design, approves, checks the manual criteria, merges.
  - *Software:* deterministic, the same input gives the same result. Branches, validation, checks, scope, commits,
    records.
  - *LLM:* judgment, can differ from run to run. Designs with the human, tests the spec, writes the code, reviews,
    helps with the close.

  Arrows show the hand-overs, including the loop in the build: the LLM writes, the software checks, and a failure goes
  back to the LLM or, after the last attempt, to the human. A short text below says why each step is in its lane.
- **The simplest use first:** one medium ticket, from install to merge, with only the commands it needs: `factory design`,
  `approve`, `build` and `close`. The defaults throughout, no Jira, worktrees, lenses or discovery, and
  `.factory/guardrails.json` with an empty list of checks. It shows what the person sees and is asked at each step.
  `factory start` is not in it: `factory design` runs it. It is a helper, described in the reference with its uses: going
  back to a ticket without a session, a spec written without Claude Code, and scripts.
- **Then more rules, one at a time.** Each step says what problem it solves, shows the smallest example, and names the
  lane that enforces it:
  1. No checks: only the spec's own checks, its scope and the review.
  2. The project's test command as the first check; then compile and lint, cheapest first.
  3. A prose rule in `CLAUDE.md` or `.claude/rules/`, which an LLM follows and the reviewer judges.
  4. The same rule with an id, enforced by a check that names it in `rules`: it moves from the LLM to the software. One
     rule is followed all the way, such as GIT-1 and the check `branch-names` in this repo.
  5. `protectedPaths`, `shrinkOnlyPaths` and ADRs as `ruleFiles`.
  6. Critic lenses of the project's own, for the design.

  The close session is where new rules come from: a lesson becomes a prose rule, and a prose rule can become a check.
- **Then the options and the reference:** a stopped build, tiers, discovery, Jira, worktrees, the models, token usage,
  and every config key. Nothing that is documented today is lost; it moves behind the simple path.
- **One place per fact.** `README.md` is the guide, `factory/README.md` the reference for the factory. What is in both
  today stays in one, and the other links to it.
- Check every command, option, config key and example against the code, not against the old text.

**To settle:**
- How the diagram is made. Mermaid's `sequenceDiagram` puts the participants side by side and time downwards, the
  other way round, and lanes built from flowchart subgraphs may not keep their layout. A committed SVG with its source
  gives the wanted layout, but has to be readable in GitHub's light and dark mode and needs a text alternative.
- One diagram, or a simple one at the top and a detailed one of the build loop further down.
- Where the upgrade sections and the full config reference go: files of their own under `docs/`, or the end of the README.
- Whether a check guards the documentation, for example that every `factory` command in it exists and that relative
  links work.

**Depends on:** WF-29, which completes the flow it describes, and WF-31, by the order above. Before WF-32, whose trial
follows the new README. Suggested tier: medium.

## WF-39 `/wf-design` starts only from `factory design`

**Goal:** a design session has one way in, `factory design <ID>`. The skill is the prompt of that session, and no longer
starts tickets, looks for their home or sends the developer to another session.

**Why:** since WF-29 every phase is started by a deterministic factory command and no skill orchestrates; `/wf-close` was
removed for that. `/wf-design` is what is left. Opened by hand, it runs `factory start` itself, compares the home with
its own folder and, for a worktree, saves the description and sends the developer to `factory design`. So the same
start exists twice, once in code and once as instructions that an LLM has to follow. Found 2026-12-26, when the user
asked why `factory start` is a command of its own.

**Proposed:**
- `/wf-design` opened by hand refuses and names `factory design <ID>`, as was decided for the close in WF-29.
- The steps that find and switch to the ticket's home leave the skill, and so does the `description` in the context file.
- `factory start` stays as a helper: to go back to a ticket without a session, for a spec written without Claude Code,
  and for scripts.

**To settle:**
- How small tickets start. They have no spec, no branch from the factory and no build, and today `/wf-design` proposes the
  tier and then makes the change itself. `factory design` switches to the ticket's branch before the tier is known.
- A ticket without an ID: with Jira on, the skill can create the ticket first, but `factory design` needs the ID.
- Whether the prompt moves into the factory, as `factory/prompts/closer.md` did, or stays a skill that refuses when the
  factory did not start it; and in the second case, how it knows.
- What starts the way back after a stopped build: `/phiwer:wf-design <ID>`, which the README names today, or
  `factory design <ID>`.
- Whether `/wf-discover` gets the same (`factory discover`, WF-22 step 2), here or there.

**Depends on:** WF-28 and WF-29 (both done). Suggested tier: medium.

## WF-40 `factory shell-init`: the shell follows you into the ticket's folder

**Goal:** after `factory design <ID>` or `factory start <ID>`, the developer's shell is in the ticket's home, also when
that is a worktree, so that the next feature starts at once. This works in the shell that the developer uses, on Linux,
macOS and Windows.

**Why:** a program cannot change the folder of the shell that started it. Today that takes `cd "$(factory start <ID>)"`,
and after `factory design` the developer is back where they ran it. The user's wish, 2026-12-26.

**Proposed:**
- `factory shell-init <shell>` prints a shell function named `factory`, and one line in the shell's own config loads it,
  for example `eval "$(factory shell-init zsh)"` in `~/.zshrc`. Tools such as `zoxide` work the same way.
- The shells are zsh, bash, fish and PowerShell. PowerShell is there from the start, because the factory supports
  Windows; fish can wait if the ticket gets too big.
- As little shell code as possible: the function runs the program and changes folder, and everything else stays in
  Python, so that the shells do not drift apart.
- An unknown shell is refused, with a list of the supported ones. Nothing else in the factory needs the function.
- Each shell is tested in CI, on the systems where it is normally used.
- The function calls the real program, keeps its output and exit code, and then changes folder. It does so only for
  `design` and `start`; every other command passes through unchanged.
- Without the line in the shell's config, everything works as today.

**To settle:**
- How the function learns the folder after `design`, whose output belongs to the session: a second call such as
  `factory start`, which could switch a checkout, or a file that the factory writes the path to.
- That `cd "$(factory start <ID>)"` and scripts keep working when the function is loaded.
- Whether the shell also moves when the design session was cancelled or ended with an error.
- Whether zsh and bash share one function, and which versions count: macOS comes with bash 3.2, Windows with
  PowerShell 5.1.
- Git Bash on Windows, where the factory prints a Windows path.

**Depends on:** WF-28 (done). Most useful with worktrees on. Suggested tier: small to medium.

## WF-41 `factory view`: read the spec in your own Markdown viewer

**Status:** done, built and closed 2026-12-28:
[docs/specs/wf/wf-41-factory-view.v1.md](docs/specs/wf/wf-41-factory-view.v1.md), with its
[close record](docs/specs/wf/wf-41-factory-view.v1.close.md).

**Goal:** a developer reads a ticket's spec in the viewer they like, such as Obsidian, with one command and without
looking for the file, in the checkout or in a worktree.

**Why:** the review of the spec is the person's most important step, and a terminal is a poor place to read it. With
worktrees the user had to open another Obsidian workspace for every ticket (2026-12-26).

**Proposed:**
- `factory view <ID>` opens the highest version of the spec from the ticket's home. It changes nothing and never
  switches a branch.
- The design session offers to open the spec when it asks whether the person agrees. That is the best moment: the
  comments go straight back into the session.
- `factory approve` gets `o` for open at its question, beside `d` for details. If the file changed while the person was
  reading, it checks the spec again before it can be approved.
- The viewer is a personal setting, such as an environment variable, never in the committed `.factory/config.json`. The
  default is the system's program for `.md` files: `xdg-open` on Linux, `open` on macOS, and on Windows what `start`
  does. It is an ordinary command, so it works the same in every shell. Obsidian takes a link, `obsidian://open?path=<path>`, with the
  full path URL-encoded; it opens the file in the closest vault that contains it.
- The documentation says how to use Obsidian with worktrees: they are beside the repo, so one vault on the folder that
  holds both covers every ticket. That vault indexes the other projects in the folder too.

**To settle:**
- What `view` does when the ticket's branch is checked out nowhere: refuse and name `factory start <ID>`, or show the
  file from the branch as a copy to read.
- The form of the setting: a command with a `{path}`, and how it gets the URL-encoded path.
- Whether it also opens the build report and the close record.
- Systems without a desktop, such as a machine reached over SSH: print the path instead.
- Not tested yet: that Obsidian opens a file in a worktree through such a link.

**Depends on:** nothing. Suggested tier: small to medium.

## WF-42 Who writes the tests

**Goal:** a decision on whether someone other than the builder writes the tests of a chunk, and if so, who.

**Why:** the builder writes both the test and the code. WF-31 proves that a new check depends on the code, but for
a new module the check fails without the code whatever its test asserts, so a weak test still passes there.

**Two ways, which can be combined:**
- A separate agent writes the tests from the spec before the builder starts. The factory runs them and sees them
  fail, and the builder may not change them. This costs one more LLM call per chunk.
- A person approves tests that were written during the design, and no chunk may change them. This was an open point
  of WF-31, and of the discovery (section 9, "Who writes the acceptance tests").

**To settle:**
- A failing test in the project's own suite stops the approval today, and fails every chunk until its code exists.
- What happens when a test is wrong and the builder finds out.
- Whether real builds show weak tests at all: a replay of 52 checks on 2026-12-26 found none that passed without
  the code.

**Depends on:** WF-31, for `testPaths`, and WF-32, for the evidence. Suggested tier: medium or large.

## WF-43 Where review findings get fixed

**Goal:** a serious finding is fixed with the same care as the code of a chunk, at a point in the flow that feels natural
to the developer. Where that is, is what this ticket decides.

**Why:** today a build says `Built` with a major finding open, and the code is fixed in the close session, by hand, without
the build's limit on files or its retries. Closing is then two jobs: judging and recording, and writing code. In WF-31
the first fix made one case worse, and its first tests passed whatever the code did; the review in the close caught
both. The user questioned the developer experience of this on 2026-12-26.

**What speaks against a quick answer:**
- A finding can be wrong. Half of the major finding of WF-31 could not be reproduced.
- WF-16, 18, 23 and 28 needed fixes after a clean review. A fix that only the build's own review starts would have
  helped none of them.
- Some findings show a gap in the spec. A better design, or a critic, prevents those; a fix only repairs them.

**Ways to look at, which can be combined:**
- *In the build, after the review:* the least work for the person, but it acts on findings that nobody has judged.
- *In the build, per chunk:* a review before the commit, whose findings go into the next attempt. Costs a review per chunk
  and does not see problems between chunks.
- *A step of its own between build and close:* the person says which findings to fix, from the review or their own, and
  the factory's builder fixes them. Close to the `gate` of WF-22. One more command.
- *In the close, as today,* but the session hands the fix to the factory's builder instead of writing it.

**Ideas for any of them, none decided:** reproduce a finding with a failing test before fixing it, use the proof of
WF-31 on that test, limit the rounds, and leave minor findings and nits to the person.

**To settle:**
- Who decides that a finding gets fixed, and who fixes it. These are two questions.
- What a build with an open serious finding is called, if not `Built`.
- What a fix may change, when it needs a file that the approved spec does not list.
- What happens to a finding that nobody fixes. WF-32 and SF-203 left six small points, one of which matters, and none
  became a ticket by itself.

**Depends on:** WF-31 (done). Related: WF-62, which needs the same repair after the chunks. Touches WF-22 (`gate`). Suggested tier: medium.

## WF-44 `factory init`: set up a project from the terminal

**Goal:** one command in the terminal prepares a project for its first ticket.

**Why:** the TL;DR of WF-38 shows four commands per ticket, but setting up a project means writing
`.factory/guardrails.json` and lines in `.gitignore` by hand, or running `/phiwer:wf-init` in Claude Code, which also
asks about agents, a lens file, sharing and Jira. The user prefers deterministic factory commands to skills.

**Proposed:**
- `factory init` writes `.factory/guardrails.json`, with the test command and the test paths that the person gives, and
  adds `.claude/workflow/` to `.gitignore`. It never replaces a file that exists.
- The section "Set up a project" of the README becomes shorter.

**To settle:**
- Whether it guesses the test command from the build tool, or only asks.
- Whether it commits what it wrote.
- What is left for `/phiwer:wf-init`.

**Depends on:** WF-38, whose README it shortens. Suggested tier: medium.

## WF-45 Design a ticket that touches several repos

**Status:** done, built and closed 2026-12-28:
[docs/specs/wf/wf-45-several-repos.v1.md](docs/specs/wf/wf-45-several-repos.v1.md), with its
[close record](docs/specs/wf/wf-45-several-repos.v1.close.md).

**Goal:** a developer designs a change that touches more than one repo in one session, and the session finds what it
needs in each repo quickly, without being told where to look. Each repo gets its own spec, build and close, as today.

**Kept small on purpose (the user, 2026-12-28):** the map with its contracts, a ticket folder with one worktree per repo,
and one spec per repo that names the others. One spec for all repos is WF-46, and the check for an existing service is
WF-47.

**Why:** the factory works in one repo. `server-provisioning` is the first case: it deploys what other repos build.
OPS-15 there changes the deploy scripts in `five-forks` and `fishing` and a workflow in `five-forks`, and the planned observability work (OPS-20)
reaches into `utopia-game` and this repo. The user wants this settled before OPS-19, which is to be designed together
with OPS-15.

**Two questions that can be decided apart:**
1. *Where the session runs:* how the repos of a ticket are laid out on disk.
2. *What it reads:* the information model, so that it does not search every repo for every question.

**Where the session runs, ways to look at:**
- *A workspace with soft links to the repos.* Little to set up, but tried 2026-12-28: `rg`, `grep -r` and `find`, started
  in the folder above, skip what is behind a link and say nothing. A link also leads to the main checkout and not to the
  ticket's branch, and making links needs extra rights on Windows.
- *A root repo with links to the others inside it.* The same problems, an untracked link stops `factory start` in that
  checkout, and one repo owns the knowledge about the others.
- *A ticket folder with one worktree per repo*, such as `ops-19/server-provisioning` and `ops-19/five-forks`. Real
  folders, on the ticket's branch in each. Tried 2026-12-28 with these two repos: `rg` and `find` from the folder above
  reach both, but plain `rg` skips hidden folders such as `.github`, where the workflows are (`--hidden` finds them).
  Proposed 2026-12-28, not decided.

**The information model, proposed 2026-12-28, not decided.** Four layers, read in this order:

| Layer | Holds | Read |
|---|---|---|
| Map | an entry per repo: purpose, path, other names, how it ships | always; under about 100 lines |
| Contracts | what one repo relies on in another, with the file on each side | when a ticket crosses repos |
| Repo rules | each repo's own `CLAUDE.md` | when working in that repo |
| Code | found by searching | on demand |

- The map and the contracts hold only what no single repo can tell: names, ownership, connections. The rest is a
  pointer, because a copied fact goes stale.
- A script checks that every path they name exists. It cannot see that a service behaves differently, so before a
  spec relies on a contract, a researcher confirms it in the other repo's code, in a read-only copy, and the spec
  records the commit it read.
- The contracts layer holds the contracts that exist. A new or changed one is in the ticket's spec, and close updates
  the layer.
- Example of a contract: `five-forks/.github/workflows/recipes-deploy.yaml` publishes the image that
  `server-provisioning/roles/recipes` deploys, and git can change before the image is there (OPS-15).

**What Claude Code loads when the session starts in the folder above the repos,** tried 2026-12-28 with Claude Code
2.1.358, in throwaway repos, one a worktree and one a clone:
- At the start: nothing from the repos. After Claude reads a file in a repo, with Read or `cat`: that repo's `CLAUDE.md`
  and `.claude/rules/`, and the `CLAUDE.md` of the subfolder it read in. A worktree and a clone behave the same.
- A search with `rg` loads nothing, so a session that only searches a repo has not seen its rules.
- A repo's skills load after Read, but were not there after `cat`. Its subagents never loaded.
- Settings and hooks load only from the start folder, by the docs; not tried.
- An `AGENTS.md` in a repo is skipped without a word when the start folder has a `CLAUDE.md` (WF-48).

**To settle:**
- How the specs of one ticket name each other, and who keeps the order between them. Each spec has its own approval,
  build and close; the order is kept by hand here.
- Where the map lives: a small repo of its own, or a folder in one of the repos until WF-22's workspace exists.
- How `factory start` and `factory design` learn which repos a ticket needs, and whether one can be added during the design.
- What a reviewer, a goldfish and a builder may read and write in the other repos. A builder has a shell and is not
  sandboxed.
- Repos without `.factory/guardrails.json`, such as `five-forks`, and repos owned by someone else, such as
  `malinbjelle`.
- The merge order, and what happens when one repo's build passes and the other's parks.
- Whether this is enough for OPS-19 with OPS-15.
- Who writes the entries of the map, and how they stay true when a service changes.

**Depends on:** nothing that is open. The first part of "Several repos" from WF-22, step 5; must fit its ticket folder.
Suggested tier: medium.

## WF-46 One spec for all repos of a ticket

**Goal:** a ticket that touches several repos has one spec, with chunks that each belong to one repo, and one pull
request per repo. The developer runs the same commands as for one repo.

**Why:** with WF-45 each repo has its own spec, and the order between them is kept by hand. Split from WF-45 on
2026-12-28; the text comes from WF-22. Proposed, not decided:

- The factory writes a `repos.md` in the ticket folder: the repos in scope and why, their local paths and base commits,
  and the contracts between them. This folder with the worktrees is local and never committed; WF-22's ticket folder,
  with the spec and the records, is another one, and is.
- `factory design <ID> --repo <name>`, with `--repo` repeated, creates the worktrees and starts the session in the
  ticket folder. Research runs with one researcher per repo. `factory repo add <ID> <name>` adds a repo during the
  design.
- The spec names the repo of each chunk, qualifies paths with it, and has two new parts: the contracts between the repos
  (request, response, errors, an example), and the merge order. A new spec format.
- `approve` pins the base commit of each repo.
- `build` runs each chunk inside its own repo, with that repo's `CLAUDE.md` and `.factory/guardrails.json`. The worker
  gets the contracts from the spec and must not edit another repo; nothing enforces that yet. A contract that turns out
  wrong stops the build and needs a new version. Chunks run one at a time at first.
- `gate` shows the diffs of all repos together. `close` opens one pull request per repo, linked, with the merge order in
  each. `factory status` shows which of them are merged.
- The merges are not atomic, so each pull request must be safe to deploy before the next one is merged: a
  backward-compatible contract or a feature flag.

Example, with a frontend, a monolith and a supporting service (customers download an invoice as a PDF):

| Chunk | Repo | Needs |
|---|---|---|
| 1. Render the PDF | service | - |
| 2. Endpoint and access check | monolith | the service's contract |
| 3. Download button | frontend | the monolith's contract |

**To settle:**
- Whether one spec for all repos is worth a new spec format, from how WF-45 went on real tickets.
- Whether the check across repos at verify is required. Proposed: optional per ticket, with a reason in the spec
  when it is skipped.
- Whether version 2 keeps the finished chunks of a repo whose chunks and contracts did not change. WF-18 builds
  version 2 without version 1's chunks.

**Depends on:** WF-45, used on at least one real ticket. Suggested tier: large.

## WF-47 The catalogue: check a spec for a service that already does it

**Goal:** before a spec is approved, it is known whether an existing service already does what it needs, or should be
responsible for it.

**Why:** split from WF-45 on 2026-12-28; the idea comes from WF-22. Not decided:

The map is also an abstract catalogue of the
services, by what they can do and not by their code. When a spec is written, it is checked against the map for a service
that may already do what the spec needs, or that should be responsible for it. A match is only a suggestion, because an
entry can be out of date; a researcher confirms it in the service's code, as in WF-45.

For this, a map entry also needs the owning team, and what data and rules the service is responsible for.

**To settle:**
- When a service fits, whether its repo is then checked out so that the ticket can change it, if a change is
  required. Open. One option: using the service as it is needs only its contract; a change adds the repo to the ticket,
  after the developer agrees; and a service that another team owns gets a ticket of its own.
- When the check runs: during the design session, as a step of `factory review`, or both.
- Who writes these parts of an entry, and how they stay true when a service changes.

**Depends on:** WF-45, for the map. Suggested tier: medium.

## WF-48 From `CLAUDE.md` to `AGENTS.md`

**Status:** done, built and closed 2026-12-30:
[docs/specs/wf/wf-48-agents-md.v1.md](docs/specs/wf/wf-48-agents-md.v1.md), with its
[close record](docs/specs/wf/wf-48-agents-md.v1.close.md).

**Goal:** a project's rules are in `AGENTS.md`, which other coding agents read too, and the factory's builder, reviewers
and checks follow and protect them there.

**Why:** the user asked for it 2026-12-28. It fits the vendor-neutral design of WF-22: a worker or a design session from
another vendor does not read `CLAUDE.md` by itself.

**What Claude Code does,** by its docs, and tried 2026-12-28 with 2.1.358 where it says so:
- It reads `AGENTS.md` itself from 2.1.277. By default it does so only when there is no `CLAUDE.md` or `CLAUDE.local.md`
  in the start folder or above it.
- Tried: with a `CLAUDE.md` in the start folder, the `AGENTS.md` of a repo below it is skipped without a word. With an
  `AGENTS.md` in the start folder, both a repo with `CLAUDE.md` and one with `AGENTS.md` load.
- Tried: a `CLAUDE.md` with only the line `@AGENTS.md` loads it in that case too.
- A soft link from `CLAUDE.md` to `AGENTS.md` works as well, but not on Windows without extra rights.

**Proposed, not decided:** the rules move to `AGENTS.md`, and `CLAUDE.md` stays as the one line `@AGENTS.md`. Without
that line, one stray `CLAUDE.md` or `CLAUDE.local.md` higher up turns the project's rules off.

**What names `CLAUDE.md` today:**
- The prompts of the implementer, the reviewer and the closer in `factory/prompts/`, and the agents `code-reviewer` and
  `critic`.
- `protectedPaths` in `.factory/guardrails.json`: `AGENTS.md` must be protected as `CLAUDE.md` is, or a build can change
  its own rules.
- `check-rule-coverage.py` and `check-rule-citations.py`: their examples, and the default of the second.
- `/phiwer:wf-design` and `/phiwer:wf-init`, the README, `docs/reference.md` and `guardrails.md`.
- The repos in `factory/evals/`, and the tests.

**To settle:**
- Whether the factory reads both names, or only `AGENTS.md`. Other projects still have `CLAUDE.md`.
- What happens to `.claude/rules/`, which other agents do not read: stay, or become `AGENTS.md` files in subfolders.
- Whether a worker loads an `AGENTS.md` without the `@AGENTS.md` line, since the factory starts it with
  `--setting-sources project`. Not tried.
- How much is left to move, when rules should ideally be isolated LLM tests (WF-36).

**Depends on:** nothing that is open. Best before the map of WF-45 is written, so that the map has the right name from
the start. Suggested tier: medium.

## WF-49 Routing files and contracts: how an agent finds its way

**Goal:** an agent that starts on a ticket finds the right repo, the right place in it and the contracts between repos with
little context, and what it reads there is true.

**Why:** split from WF-45 on 2026-12-28. WF-45 answers "which repo?" with `repos.json` in the workspace. This ticket is
about the levels below it. The user wants a routing file in the repos too, maintained by their teams, and vendor-neutral
markdown with as little that is specific to Claude as possible.

**Proposed 2026-12-28, not decided:**
- Each repo's `AGENTS.md` is a short index, "for X, read Y", with ordinary paths. The details are in docs that are read on
  demand. No `@path` imports: Claude Code loads those files whole at the start.
- A contract is described in the repo that provides it, such as an OpenAPI file or a workflow, and changes in the same pull
  request as the code. The workspace has only an index: the provider, who uses it, and where it is described.
- The index changes only when a dependency appears, moves or goes away. The ticket's spec says so, and `factory close`
  proposes the line.
- A script checks that the paths in the index and the routing files exist. It cannot see that a service behaves
  differently, so a researcher checks the provider's code before a spec relies on a contract.

**Known:**
- `server-provisioning/CLAUDE.md` has 386 lines and would be a good first case. It says that the deploy timers run every
  minute, but those of recipes and fishing run every 5: a copied fact that went stale.
- Compared 2026-12-28, with two questions and two runs of each: sessions with a hand-written map of the repos and their
  contracts gave the same main answers as sessions without, with fewer tool calls (12 against 19) at about the same cost.
  They started in `server-provisioning`, which already names the other repos, so the gain elsewhere is not known.

**To settle:**
- Whether the index of contracts is worth its upkeep, from how the first tickets with WF-45 went.
- What a routing file must have, and whether an isolated LLM test can judge it (WF-36).
- How users of a contract that are not in the index are found.

**Depends on:** WF-45 for the workspace, and WF-48 for the name `AGENTS.md`. Suggested tier: medium.

## WF-50 A discovery names the repos of its tasks

**Goal:** the repos that a ticket touches are known, and in the workspace's `repos.json`, before its design starts.

**Why:** the user asked for it 2026-12-28, during the design of WF-45. A repo that is found during the design needs a restart
of `factory design`, because a running session does not get access to it. `/wf-discover` already draws a map of the
systems, but does not say which repos they are in.

**Proposed 2026-12-28, not decided:**
- The discovery reads `repos.json` and names the repos behind each proposed task.
- It lists the repos that are not in the file apart, with their git URL when it is known. The developer adds them with
  `factory repo add`; the skill does not start that.

**To settle:**
- How the discovery session starts in the workspace: `factory discover` is part of WF-22, step 2.
- Whether `factory design` reads the named repos from the discovery, or the ticket's text is enough.
- Tickets without a discovery, such as OPS-15: whether the ticket's text and the purposes in `repos.json` are enough. The
  trial of WF-45 on OPS-15 tests that.

**Depends on:** WF-45, for `repos.json` and `factory repo add`. Suggested tier: small.

## WF-51 The developer never needs to know the ticket's folder

**Status:** done, built and closed 2026-12-28:
[docs/specs/wf/wf-51-workspace-commands.v1.md](docs/specs/wf/wf-51-workspace-commands.v1.md), with its
[close record](docs/specs/wf/wf-51-workspace-commands.v1.close.md).

**Goal:** the developer gives a ticket ID, and every `factory` command finds the right repo and checkout, also from the
workspace. Whether the ticket has a worktree is the factory's business. A path may be shown as information, for example
to open the code, but no step requires one.

**Why:** the user's feedback, 2026-12-28, after designing OPS-15 in the workspace: this kind of workflow is annoying for
the developer, and `approve`, `build` and `close` should not care which worktree they are run in. Inside one repo they
already do not: they find the ticket's home by its ID. The folder still shows in these places:

- In the workspace, `check`, `approve`, `build`, `view` and `close` refuse, and send the developer to a repo.
- `factory status` in the workspace says "run its commands in <folder>", and `/wf-design` requires a folder on each line of
  Order in `notes.md`. The hand-over of OPS-15 sent the developer to three folders.
- Some messages ask for work on a path, such as deleting `<home>/.factory/runs/lock`.
- Steps without a command are done by hand in the home: committing a change to `.factory/guardrails.json`, and the commit,
  merge and cleanup of a small change.

**Proposed, not decided:**
- In the workspace, these commands work in the one repo that has a spec for the ticket. With several, they take
  `--repo <name>`, or the repo whose turn it is.
- `factory status`, the messages and the skill's hand-over print a command that works where the developer is, without a
  folder.
- The steps by hand are a ticket of their own, because they mean new commands for committing, merging and cleaning up.

**To settle:**
- How the factory knows whose turn it is when several repos have a spec: today only the text of Order says so.
- Whether this comes before WF-46, whose single spec for all repos would change how the repo is chosen.
- How it fits with WF-25 (commands without the ID) and WF-40 (the shell follows into the ticket's folder), which matters
  less once no command needs the folder.

**Depends on:** WF-45 (done). Suggested tier: medium.

## WF-52 Where the roadmap of a ticket in several repos belongs

**Goal:** it is decided whether each repo keeps its own roadmap, the workspace has a joint one, or both, and the design
session and the docs follow that.

**Why:** the user's question, 2026-12-28, during the design of WF-51: should the roadmap be in each repo, even when a ticket
spans several, or should there be one for all repos? It did not need to be decided then.

**Known:**
- In the user's own repos, the prefix of a ticket ID says which repo is the source of the ticket. In the user's team, the
  prefix is the team's and names no repo. So the factory cannot go by the prefix.
- WF-51, as designed, moves no roadmap. The design session searches for the exact ID in a `ROADMAP.md` of the workspace, if
  there is one, and in the roadmap of each repo, so each option below works with it.

**Options:**
- One per repo: the entry is beside the code and changes in the same pull request. There is no single order of priority.
- One in the workspace: a single order of priority, but every ticket needs a commit in a second repo, and someone with only
  the code repo does not see its plans.
- Both: a roadmap per repo, and one in the workspace only for tickets that belong to no single repo. Claude's proposal, not
  decided.

**To settle:**
- How often tickets of different repos have to be weighed against each other: the strongest reason for a joint one.
- What a team with an issue tracker needs, where the tracker may already be the joint roadmap.

**Depends on:** WF-51. Suggested tier: small.

## WF-53 A new worktree is ready for the checks

**Goal:** a ticket's worktree can run the project's checks as soon as the factory has created it. The developer does not have
to know which packages to install, or go to the folder to do it.

**Why:** found 2026-12-28, while setting up utopia-game for WF-32. A new worktree has only the files that git tracks, so
`frontend/node_modules` is missing and the frontend checks fail, though the code is fine. In a workspace every ticket gets a
worktree (WF-51), so this hits every project that keeps its packages in the repo's folder. The user: this should be a part of
the factory.

**Stopgap in utopia-game:** a first check, `frontend-install`, runs `pnpm install --frozen-lockfile`. It took 62 s in a new
worktree and about a second after that. But it is a step dressed up as a check: it runs again after every chunk, shows up as a
guardrail, and does nothing for a design session that wants to run a test before the first check.

**Direction, agreed 2026-12-30:** the project says what to run, the factory decides when. Setup is not a guardrail: a guardrail
judges a change, setup prepares the folder. So the factory knows no package manager or language.
- The project has a setup script, such as `script/setup`, that is safe to run again. In utopia-game it holds
  `pnpm install --frozen-lockfile`.
- `AGENTS.md` names the script in one line, so that people and other agents use the same one. Prose alone is not enough: the
  factory runs the checks in code, and no LLM reads `AGENTS.md` before the first check.
- `.factory/config.json` points to it with a new key, `"setup": "script/setup"`.
- `factory start` runs it when it has created a worktree. When it fails, the factory shows its output and stops. Without the
  key, nothing runs.
- `/wf-init` already detects the tech stack, so it proposes the script from a template once, for the developer to edit.
- `frontend-install` goes away in utopia-game.

**What others do,** read 2026-12-30: Cursor (`setup-worktree` in `.cursor/worktrees.json`), Copilot (`copilot-setup-steps.yml`)
and Codex cloud (a setup script in the environment's settings) all let the project define the commands and run them
themselves, before the agent starts. GitHub's "Scripts to Rule Them All" gives the names `script/bootstrap` and `script/setup`.
`AGENTS.md` has no required section for setup.

**To settle:**
- When it runs again: only for a new worktree, or also when the lock file has changed, for example after a rebase or in a
  chunk that adds a package.
- After a failure: whether the worktree stays, and how the developer runs the script again.
- Whether `factory build` runs it too, for a home that was made before the setting existed.
- Files that git ignores and a check needs, such as `.env`: copied by the project's script, or in WF-24, which lists copying
  them. The script would have to know the main checkout's path.
- That a script from the repo runs on `factory start`, before the developer has looked at the branch.

**Depends on:** WF-51 (done). Related: WF-24, WF-44, which could ask for the command. Suggested tier: small to medium.

## WF-54 Every role knows the project's rules, and the spec answers them

**Goal:** the design session, the critic, the builder and the reviewer get the project's enforced rules as context, whoever
their vendor is, and a spec says how it follows each rule that applies to it, before a person approves it.

**Why:** found 2026-12-29, at the close of SF-203 in utopia-game, which added ArchUnit tests. The checks judge code, so
nothing compares a design with the rules: `factory check --run-checks` only shows that today's code passes. A spec can let a
controller read from a repository, be approved, and fail in the build. `.factory/guardrails.json` does not help a
designer, since it only says `mvn -B -q test`. The builder gets the commands of its checks, and meets a rule that is in no
prose file only when a check fails.

**What others do,** read 2026-12-29:
- Spec Kit has a "Constitution Check" in every plan, before research and again after design. A breach has to be justified
  in a table. An LLM judges it.
- Stripe ties almost all rules to folders or file patterns, and has few global ones. Kiro can load rules by file pattern.
- BMAD warns that agents often skip a file that they have to choose to open, so a short rule belongs in the context itself.
- ContextCov (arXiv 2603.00822): 88% of the changes followed all rules when software checked them during the work, 67% with
  instructions only, and 50% when another LLM gave the feedback. So the checks still decide, and this ticket only makes
  the first attempt better.
- Nobody was found who proves by software that a spec in prose follows the architecture. Software can check that the
  question was answered.

**Proposed, not decided:**
- **Rules with paths.** Each rule has an id, one or two sentences, the globs it covers and the check that enforces it. The
  globs use the matcher of `protectedPaths` and `testPaths`:

  ```json
  {"id": "ARCH-1", "text": "Controllers handle HTTP only. Move data access into a service and call that.",
   "paths": ["backend/src/main/java/**/controller/**"], "check": "java-tests"}
  ```
- **The factory puts the text in the prompt,** not only a path to it. The design session gets all rules at the start, since
  there are no chunks yet. A builder gets the rules that match the files of its chunk, also files that it will create.
- **A section `Guardrails` in the spec.** For each rule that matches a file in the chunks it says how the design follows the
  rule, or that the rule has to change. `factory check` fails when a rule is missing there, and `factory approve` shows the
  rules that have to change.

**From WF-32 (2026-12-30):** the design of SF-202 found the ArchUnit rules without being told, because its ticket named the
one that added them. It also broke a rule in prose on purpose, through an interface that the ArchUnit test cannot see
through, and wrote the exception and its reason in the spec. That was the session's own choice.

**To settle:**
- Where the short text lives, so that it does not drift from the test that enforces it. The ArchUnit rules already have
  their own in `because`. The user prefers rules outside `CLAUDE.md` and `AGENTS.md` (WF-36).
- How this fits `ruleFiles`, `checks[].rules` and the bracketed ids in prose, which already name rules.
- A chunk that lists a glob: proposed is to include the rule whenever the two may overlap, since an extra rule costs a few
  lines and a missing one defeats the purpose.
- A glob that matches no file in the repo or the spec, for example after a package was renamed: proposed is a warning from
  `factory check`, or the rule stops applying without a word.
- A glob only comes near what a check covers: the controller test looks for annotations, wherever the class is.
- How a design session of another vendor gets the rules, since `/wf-design` is a Claude Code skill: for example a command
  that prints them.

**Follow-ups, not part of this ticket:**
- A fresh agent that reads only the rules and the spec, and reports to the user without blocking, if specs still get
  rules wrong. The critic is optional for medium tickets today.
- A guideline that the message of a new check says what to do instead, as the ArchUnit tests of SF-203 do.
- Which rule failed at which attempt, for WF-33.
- A pair of evals for WF-36: a spec that breaks a rule, and one that keeps it.

**Depends on:** WF-32, for the baseline. Related: WF-7, where the spec declares new structure, and WF-48, which moves the
prose rules. Suggested tier: medium.

## WF-55 `factory design` reads the brief from a file

**Goal:** a brief of several paragraphs reaches the design session without the shell reading it first.

**Why:** found 2026-12-29, while starting SF-202 for WF-32. `factory design` takes a description after the ID, but only as
arguments. The user pasted a longer brief into zsh, where the apostrophe in "universe's" opened a quote and left the shell
waiting at `quote>`. What works today is `factory design <ID> "$(cat brief.txt)"`, which nobody finds by themselves, and
`factory design --help` does not say that the description can be long.

**Proposed, not decided:**
- `factory design <ID> --file <path>`: the content of the file becomes the description. `--file -` reads from stdin.
- The help and the README show it with a brief of several lines.

**To settle:**
- A description and `--file` together: an error, or both.
- `--file -` takes the terminal's input, which the interactive session needs afterwards: reopen the terminal, or leave
  stdin out.
- A missing, empty or very large file: an error before a worktree is made. The text is passed as one argument, and systems
  limit how long that may be.
- Whether the text itself is passed, or a path that the session reads.
- Whether the brief is kept with the ticket, so that a later session can read what was asked for.

**Depends on:** WF-28 (done). Suggested tier: small.

## WF-56 Where the rules for some files live

**Status:** to discuss. The problem is agreed, the solution is not (2026-12-30).

**Goal:** the rules that hold only for some files reach the agents of every vendor, and each is written in one place.

**Why:** found 2026-12-29, during the design of WF-48. That ticket moved the prose rules to `AGENTS.md`, but kept
`.claude/rules/` binding (its D5), because WF-54 decides how a rule with file patterns is written. The folder is a feature
of Claude Code. utopia-game has 9 files in it; no other project here has any, but other users of the factory may.

**Known:**
- What it gives that `AGENTS.md` does not: a file of rules applies to a file pattern. `java-testing.md` in utopia-game holds
  for `**/src/test/**` in three Maven modules. An `AGENTS.md` holds for a folder, so that needs a copy per module, or a
  place in the root's file, which every session reads.
- Other tools have folders of their own for the same thing, such as `.cursor/rules/` and `.github/instructions/`.
- Since WF-48 the builder and the reviewer of every vendor get the paths of all files in `.claude/rules/`, whether or not
  their patterns match the chunk.

**Options, none chosen:**
- Leave them there. The factory already names them to every vendor.
- Move them into `AGENTS.md`, in the root and in subfolders, and accept copies or a longer root file.
- A neutral folder, such as `.factory/rules/`, in the format of WF-54. The factory puts the matching rules in the prompt.
- The neutral folder, with `.claude/rules/` generated from it, for sessions in Claude Code outside the factory.

**To settle:**
- What a session outside the factory should see, in Claude Code and in the tools of other vendors.
- Whether the factory keeps reading `.claude/rules/` in projects that have it.
- Whether this stays a ticket of its own or becomes a part of WF-54.
- `.claude` in a subfolder: `factory/rules.py` leaves out the root's `.claude/CLAUDE.md` but lists `web/.claude/CLAUDE.md`
  (review of WF-48). It should treat both the same.

**Depends on:** WF-54, for the format of a rule with file patterns. Related: WF-48 (done), WF-20, WF-49. Suggested tier:
small to medium, by the option chosen.

## WF-57 A build does not run the same check twice

**Status:** done, built and closed 2026-12-30:
[docs/specs/wf/wf-57-reuse-check-results.v1.md](docs/specs/wf/wf-57-reuse-check-results.v1.md), with its
[close record](docs/specs/wf/wf-57-reuse-check-results.v1.close.md).

**Goal:** a build takes less time and proves the same: every check still passes on the finished code.

**Why:** measured 2026-12-29 from the run records of utopia-game. The build of SF-203 took 49 minutes, and the factory's own
check runs were 25.6 of them. Per step: builder 22.6, checks after the chunks 16.5, final checks 6.2, checks before the
build 2.9, review 0.9. The same checks ran again on code that had not changed:
- The final round repeated the last chunk's round on the same code.
- The checks before the build had already run for the approval.
- The builder ran all checks itself in every chunk, and then the factory ran them again.
- The frontend's checks after the chunks took 6.4 minutes, in a ticket that changed no frontend file.
- The checks run one after another, on a machine with 20 cores.

In this repo the builder takes about two thirds of the time, so the gain here is smaller.

**Proposed, not decided:**
- **Reuse a result** when the code, the check and what it runs on are the same. About 6 minutes of SF-203.
- **Globs on a check:** after a chunk, only the checks whose globs match its files run. All run at the end. About 6 minutes.
- **The builder runs only the checks of its own chunk,** and the factory runs the full set. Estimated at 5 to 10 minutes.
- **Checks that do not depend on each other run at the same time.** Up to a minute per full round.

**To settle:**
- What makes a result reusable: files that git ignores, installed packages and Docker images are not in the commit.
- A glob that is too narrow finds the problem at the end and not in its chunk: what the build then does.
- How a project says which checks may run together. Two Maven runs in one checkout write to the same `target/`.
- Whether the time per check is shown in the build report, or belongs to WF-33.

**Depends on:** nothing. Related: WF-31, WF-33, WF-53, whose stopgap is a check that runs after every chunk. The slow suites of
utopia-game itself are tickets there. Suggested tier: medium.

## WF-58 Diagrams of what a ticket changes in the architecture

**Goal:** before approving a spec, a person sees in a diagram which parts and dependencies the ticket adds, changes or
removes. After the build, a second diagram from the code shows whether that is what was built.

**Why:** the user sees this as a core need from an architectural point of view (2026-12-29). In WF-32 a ticket added 16
dependencies between packages, and eight packages came to depend back on the one that wires everything together. The spec, two
goldfish rounds, the critic, the reviewer and the approval let it pass. A diagram showed it at a glance. The largest cycle
of packages in that module grew from 14 to 41 of 44, because of where one small class was placed.

**Decided (2026-12-30):** the diagram is visible on GitHub, where the spec is read after a push. So it is a `mermaid` block in the
spec itself, which GitHub draws, and not a link to an image or a file that has to be rendered first.

**Proposed, not decided:**
- **Planned:** the design session writes the diagram into the spec, so it is part of the text that is approved and hashed.
- **Actual:** the build compares the compiled code before and after, and puts its diagram in the build report. The approved
  spec is not edited (WF-14). For Java, `jdeps` gives the dependencies; the trial read them from classes that were already
  compiled.
- **The two are compared,** and a dependency that is only in the actual diagram is named in the build report.
- **One number beside the diagram,** from WF-59: the size of the largest dependency cycle, before and after. Before the approval it comes
  from today's code with the planned dependencies added, and after the build from the code. A ticket that makes it larger
  says so where the person approves.
- **Level:** packages or components (C3 of the C4 model) by default. Systems and containers (C1, C2) only when the ticket
  changes them. Classes (C4) never.
- **Colours:** new, changed, unchanged and removed, and a dependency that makes two parts depend on each other stands out.

**Known:** `factory check` already accepts a `mermaid` block in the section Plan (tried 2026-12-30).

**To settle:**
- Where the diagram stands in the spec: in Plan, or in a section of its own that `factory check` requires.
- Which tickets need one: all, or only those that add a type, a package or a dependency.
- How the planned dependencies are written so that software can compare them: read from the diagram, or from a list that the
  diagram is made from. WF-7 needs the same declaration.
- How a project names its command for the actual dependencies, since `jdeps` is only for Java.
- Whether a larger cycle only warns, or stops the approval or the build. A project can also have a test for it, as
  utopia-game plans in SF-214.
- How a large diagram stays readable: which unchanged parts are left out, and which packages are drawn as one.
- How calls that are not in the code's dependencies are shown, such as messages between processes.
- Whether the pull request shows the diagrams too, and whether colours work in GitHub's light and dark themes.
- Who sees that a diagram is wrong: `factory check` can tell that a block is there, not that GitHub can draw it.

**Depends on:** WF-32 (done), WF-59 for the dependencies and the number. Related: WF-7, WF-41, whose `factory view` shows the spec, and WF-54. Suggested tier: medium.

## WF-59 Numbers that show where the architecture is heading

**Goal:** a project sees whether coupling and cohesion get better or worse, over time and per ticket. The few numbers that
matter most may not get worse without a person saying yes.

**Why:** the user, 2026-12-30: to see in what direction a code base is heading, and to stop the drift. The numbers must be
recorded in utopia-game before its architecture changes, so that the effect shows.

**Tried on utopia-game (2026-12-30):** nine versions from July 2025 to today were compiled and measured with `jdeps`. The
measuring took 15 seconds for all of them. For its game server:

| | Feb 2026 | May 2026 | Before SF-202 | After SF-202 | Verdict |
|---|---|---|---|---|---|
| Largest cycle of packages | 8 | 13 | 14 | 41 | Guard: caught the jump |
| Pairs of packages that depend on each other | 4 | 5 | 6 | 14 | Guard: caught it too, and names the pairs |
| Packages that a package depends on, average | 3.8 | 3.9 | 4.0 | 4.2 | Trend of coupling |
| Dependencies that stay inside their package | 28.8% | 25.6% | 24.9% | 24.6% | Trend of cohesion |
| Largest file, lines | 929 | 1,937 | 2,475 | 2,553 | Trend |
| Classes that a class can reach, average | 27.8% | 23.3% | 24.0% | 23.5% | Left out: improved while the code got worse |
| Packages changed per commit | - | - | - | - | Left out: depends on how work is split into commits |

**Proposed, not decided:**
- **The project names a command that prints its dependencies,** one `from to` per line. The factory calculates the numbers. So
  they mean the same in every language: `jdeps` for Java, and a tool such as `dependency-cruiser` for TypeScript.
- **Per module,** since a repo often has several with different shapes.
- **`factory metrics`** prints the numbers, and measures an older commit on request, so a project that starts late still gets
  its history.
- **Recorded in a committed file,** one entry per ticket, at the end of the build. The build report shows before and after.
- **Two kinds:** a guard may not get worse, and a trend is only shown. A trend as a limit invites tricks: one large package
  has perfect cohesion.
- **A guard starts at today's value** and is lowered as the code improves. Making it worse takes a person's yes in the spec.

**To settle:**
- Whether a guard that gets worse stops the chunk or only the end of the build, since a chunk may be halfway through a move.
- How to count dependencies that point the wrong way, for example from the core to infrastructure. It would show best how far
  a clean-up has come, but needs the project's layers (WF-20).
- Measuring an old commit means compiling it: where, and what if it no longer compiles.
- Where the command stands: `guardrails.json`, or a file of its own.
- Whether numbers per class are worth it. Not tried. Common ones for cohesion assume that a class owns its logic, which is
  not so in data-oriented code.

**Depends on:** nothing; after WF-57 by order. WF-58 and WF-7 can use the same command, and WF-33 can show the trend.
Suggested tier: medium.

## WF-60 A build may change the `.claude/` files that its chunk lists

**Goal:** a chunk that lists a file under `.claude/`, such as a rule or an agent, gets built without a person making the edit.
Where that is not possible, the user learns it before the approval and not in the last chunk.

**Why:** SF-212 in utopia-game, 2026-12-30. Its approved spec listed three files under `.claude/` in chunk 5 and named two of
them as protected paths that may be changed. The builder's edits to two of the files were refused, so the build parked after
$4.21, with four of five chunks committed. A person made the two small edits by hand.

**What is known:**
- `factory/workers.py` starts the builder with `--permission-mode acceptEdits`, `--permission-prompts none`, and `Edit`,
  `Write` and `Bash` allowed. Nobody is there to answer a prompt, so what needs a prompt is refused.
- The run's record lists both refusals, one of `Edit` and one of `sed -i` in `Bash`.
- The factory's own permission, a protected path listed in the spec, never reaches the worker's permissions.
- Claude Code's documentation (read 2026-12-30, [permission modes](https://code.claude.com/docs/en/permission-modes.md)) says
  that `.claude/` is a protected path: `acceptEdits` asks before a write there, and an allow rule such as
  `Edit(.claude/**)` does not approve it in advance. It names no supported way to allow single files there without a terminal.

**Not known:**
- Whether that protection is what refused these edits. It fits, but was not tried on its own.
- Why the third file, `.claude/rules/java-testing.md`, did get changed in the same session.

**Options, none chosen:**
- **The worker gets access to exactly the listed files.** The documentation names no way to do this for Claude Code, see above.
  Turning all permission checks off is not an option.
- **The builder returns the change and the factory writes it,** only to files that the chunk lists. It works for every vendor,
  but it is a way around the vendor's protection, so a person must have said yes to those files in the spec.
- **A person makes these edits.** The spec marks them as manual, and the build stops for them at a planned point.
- **At the least, a warning:** `factory check` and `factory approve` say that a chunk lists files that the worker may not be able
  to change.

**To settle:**
- Which files count: `.claude/settings.json` and hooks change what an agent may do, and rules and agents change what it is
  told. The first group may need to stay with a person.
  The [guardrail catalogue](docs/discovery/software-factory/2026-12-29-guardrail-catalogue.md#what-the-factory-needs) has the
  same concern about a project's profile: whoever can edit it can switch a rule off. Its rules, with a sample project that
  they are tried on, are in [assets/generic](docs/discovery/software-factory/assets/generic).
- What other vendors' workers protect.

**Depends on:** nothing. Related: WF-54 and WF-56, which may move the rules out of `.claude/`, and WF-18, the way back from a
parked build. Suggested tier: small for the warning, medium with write access.

## WF-61 Checks run at the same time

**Goal:** a build waits less for its checks, because checks that do not depend on each other run at the same time.

**Why:** split from WF-57 on 2026-12-30 (its D8), where it is called WF-58. A build runs the project's checks
one after another, on a machine with 20 cores in utopia-game. Running some at the same time gains up to a minute per full
round, after WF-57 has left out the checks that do not need to run again.

**To settle:**
- How a project says which checks may overlap. Two Maven runs in one checkout write to the same `target/`, so the factory
  cannot decide this alone; it needs a setting in `.factory/guardrails.json`.
- What the script does when one of the checks that run together fails: today the first failing check ends the run in chunk
  mode.
- How the output of checks that run at the same time is kept apart in the report and its `outputTail`.
- Whether the proof of new checks runs its checks at the same time too.

**Depends on:** WF-57, for which checks still run. Related: WF-34, which runs the factory's own tests in parallel. Suggested
tier: medium.

## WF-62 Slow checks run once, at the end of a build

**Goal:** a build no longer waits for the slow suites after every chunk. The finished code is still proved by every check, and a
slow check that fails at the end is repaired in the build.

**Decide first (2026-12-30):** whether this is worth doing, after one or two utopia-game builds with WF-57. The run records already
split the builder's time into the model and the commands it ran, so this needs no new code. If slow suites still take a large
part of the build, this ticket moves up.

**Why:** in the builds of SF-202, SF-203 and SF-212 in utopia-game, 72 to 91% of the time went to checks and to commands that
the builder ran, not to the model. After WF-57 a suite over all the Java code still runs after every chunk that changes Java code.
Minutes, from the run records, all from before WF-57:

| | SF-202 | SF-203 | SF-212 |
|---|---|---|---|
| The whole build | 107 | 49 | 116 |
| Commands that the builder ran; WF-57 should shorten this, not measured | 38 | 17 | 44 |
| Estimated gain here, project checks only | 0 | 0 | 12.5 |
| Estimated gain here, with the spec's own checks | 7 | 0 | 16 |

The slow suite was a check of the spec itself in SF-202, and partly in SF-212.

73 of 74 check rounds after a chunk passed, and all 19 final rounds. The one failure was a removed name that was still mentioned,
not a test. That overstates how safe this is: the builder ran the full suites itself then, and since WF-57 it does not.

**What WF-57 already does:** a check with `paths` is left out after a chunk that changes none of its files, and runs in `verify`.
What is missing is a way to leave out a check whose files did change, and a repair when `verify` fails, which ends the build
today.

**Proposed, not decided:**
- **A check can be marked as slow,** in `.factory/guardrails.json` and in a spec. It is left out after the chunks and runs in `verify`.
- **A failure in `verify` gets a repair attempt** by the builder, with the failure report, before the build stops. This comes first:
  without it, a problem found late ends the build.

**To settle:**
- The repair, together with WF-43: which files it may change when the cause can be in any chunk, how it is committed, since a chunk's
  commit is its progress, and how many attempts it gets.
- A slow check that is also new: it still has to be proved after its chunk (WF-31).
- Whether a build with many chunks also runs the slow checks halfway.

**Known limit:** a break is found later, and with several chunks behind it, it is harder to see which one caused it.

**Depends on:** WF-57 (done), and the measurement above. Related: WF-43, WF-61, which runs checks at the same time, and WF-33, which
can show the times. Suggested tier: medium.

## WF-63 A graphical interface for the factory

**Goal:** the user sees in a page on their own computer how the factory is doing, over all their repos: what runs now, what
waits for a person, and how cost, time and quality develop.

**Why:** the user, 2026-12-30, after seeing the activity page of OpenRouter: they want a graphical interface for the pipeline,
for metrics and the like.

**Agreed in outline with the user 2026-12-30:**
- **It shows local data, and the data stays on the machine.**
- **It comes on top of WF-33** and calculates nothing itself: the numbers come from `factory stats --json`.
- **Not an export to Langfuse, Datadog or the like.** They follow single model calls, not tickets, chunks and guardrails, and
  it would send information about private projects to another service. It can be added later, from the same data.

**Proposed, not decided:**
- **No account and no server to host,** since others install the factory too.
- **Read-only at first.** Buttons, such as approve or start a build, come later if they are missed. An approval is where a person
  takes responsibility, so it needs more than a button.
- **Parts:**

  | Part | Shows | Data |
  |---|---|---|
  | Overview | builds that run or stopped, what waits for a person, the cost of the month | exists |
  | Trends | cost and time per ticket, chunks that passed at the first attempt, time in checks against time in the model | WF-33 |
  | A ticket | its spec, chunks, checks, review and close | exists |
  | Guardrails | which rule or check stopped a chunk, and how often | partly; a follow-up of WF-54 |
  | Architecture | coupling and cohesion over time | WF-59 |

**To settle:**
- How it runs: a file that a command writes and opens, or a small local server that also follows a build that runs. A server
  must not be reachable from other machines.
- How it finds the repos, since not everyone has a workspace.
- Which part comes first. The overview and one ticket need the least.
- Whether it needs a build step or libraries of its own. The factory is Python without dependencies today.

**Depends on:** WF-33. Related: WF-59 for the architecture, WF-58, whose diagrams a ticket's page can show, WF-41, which opens a
spec in a viewer, and WF-37 for the cost of other models. Suggested tier: medium, for the overview and one ticket.
