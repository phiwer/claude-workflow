---
type: Spec
spec_format: 1
id: WF-45
version: 1
---

# Design a ticket that touches several repos in one session

## Design gates
- [ ] 1. Problem stated and agreed
- [ ] 2. Assumptions challenged
- [ ] 3. First design proposed by Claude, argued to a choice
- [ ] 4. Alternatives recorded
- [ ] 5. File-level plan and acceptance criteria
- [ ] 6. Goldfish clean (large: critic clean too)

## Problem
A ticket, its home and its design session belong to one repo. Some changes touch more than one: OPS-15 in
`server-provisioning` changes the deploy scripts in `five-forks` and `fishing`. The developer can already start the
ticket in each repo, but no command opens one session that sees all of them on the ticket's branch. So the developer
sets up the folders by hand and explains the other repos in every session. This is needed before OPS-15 and OPS-19 are
designed.

## Context
`factory start <ID>` (`ticket.start` in `factory/ticket.py`) gives a ticket its home in the repo it runs in.
`factory design <ID>` (`factory/design.py`) does the same, then runs the argv of `design.command` in the home through
`foreground` in `factory/session.py`, and afterwards prints the status and validates the spec. Every command finds a
home by its branch in `git worktree list`; no file records it. `/wf-design` takes the repo of its start folder as
`ROOT`.

Discovery this comes from: none. The brief is `docs/prompts/wf-45-design.md`.

Earlier specs this builds on, with what each still says that matters here:
- WF-28 (`docs/specs/wf/wf-28-factory-design.v1.md`): `factory design` starts the session in the home. Still holds.
- WF-35 (`docs/specs/wf/wf-35-optional-worktrees.v1.md`): a ticket is worked on in the current checkout, or in a
  worktree by option or config. Still holds for the repo that the command runs in.

## Plan
Direction, to be worked out after a trial by hand on OPS-15. The session starts in a permanent workspace: a git repo beside
the code repos, whose `AGENTS.md` says which repo to look in for what. The workspace also has a plain, vendor-neutral list
of the repos. `factory design <ID>` starts the agent there and turns the list into the option with which that agent gets
access to folders outside its start folder, `--add-dir` for Claude Code. The session reads the developer's normal
checkouts. Each repo still gets its own spec, in its own home. A ticket in one repo works as today.

## Assumptions
- A1 [verified: `factory/ticket.py`]: `factory start --worktree` works unchanged in each repo of the pilot. Tried
  2026-12-28 in clones of `server-provisioning`, `five-forks` and `fishing`.

Tried 2026-12-28 with Claude Code 2.1.358, outside `/tmp`, because below `/tmp` it reported no `CLAUDE.md` at all:
- `--add-dir` alone loads only the `CLAUDE.md` of the start folder, also after Read of a file in the added folder.
- With `CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD=1`, the `CLAUDE.md` and `.claude/rules/` of the added folder are
  there from the start. Its `.claude/agents/` are there too.
- The same holds for a session started in a plain folder above the repos, with each repo added by `--add-dir`: the
  folder's own `CLAUDE.md`, and the rules and subagents of every repo, are there from the start.

## Decisions
- D1: one `repos.json` in the workspace, with a git URL, a purpose and other names per repo, over a table in `AGENTS.md`
  beside it, because two lists drift apart. `AGENTS.md` points to the file.
- D2: `factory repo add <git URL>` clones a repo beside the workspace and commits its entry, over clones inside the
  workspace, because developers keep their normal checkouts. A checkout of the same repo that exists is used and never
  changed.

## Impact
None: not worked out yet

## Out of scope
- The information model (contracts between repos, ownership, how entries stay true): a ticket of its own.
- One spec for all repos, and a check across repos (WF-46). The catalogue of services (WF-47). `AGENTS.md` (WF-48).
- The changes of OPS-15 and OPS-19 themselves.

## Acceptance criteria

## Chunks

## Alternatives
### A ticket folder with one worktree per repo, and the session in the folder above
Every repo is on the ticket's branch and inside the start folder. It lost on the developer's experience: one more folder
per ticket, and worktrees that are not needed before a spec is written.

### The session in the home of one repo, with the others added
`ROOT`, `factory status`, settings and hooks would work as today. It lost because it makes one repo the main one.

### A Claude Code settings file in the workspace that lists the repos
It works, also with relative paths. It lost because it is specific to one vendor and repeats the list of repos.

## Decisions log
- 2026-12-28, user: tier medium.
- 2026-12-28, user: the map is split out of WF-45; sessions with and without a hand-written map are compared first.
- 2026-12-28, another session of the user: guardrails committed and pushed in `five-forks` (`dd9105f`) and `fishing`
  (`7c2a3d1`), and the brief corrected.
- 2026-12-28, Claude: compared read-only sessions with and without a hand-written map of about 25 lines, with two
  questions about deploys and two runs of each, on Opus. Both groups gave the same steps and found the same causes.
  With the map: 12 tool calls and 30 seconds on average; without: 19 and 39 seconds; the cost was about the same
  (0.71 and 0.67 USD). All sessions started in `server-provisioning`, whose `CLAUDE.md`, roadmap and links already lead
  to the other repos, so this says nothing about a start in a repo that names no other.
- 2026-12-28, user: the session starts in the root of a ticket folder, as the roadmap entry says. Claude had proposed the
  home of one repo.
- 2026-12-28, user: the information model gets a ticket of its own, but a pointer to where things live makes sense here.
- 2026-12-28, user: doubts about the ticket folder from the developer's side, then a trial with a permanent workspace,
  made by hand in `~/sources/personal/workspace`. This replaces the ticket folder above. What the trial shows is missing
  becomes the scope of this ticket.
- 2026-12-28, user: vendor-neutral markdown files and formats, and as little that is specific to Claude as possible.
- 2026-12-28, user: a routing file in each repo too, kept by its team. Claude proposed to do that part in the ticket for
  the information model.
- 2026-12-28, user: the list of repos is neutral, and `factory design` turns it into the agent's option.
- 2026-12-28, Claude: tried a session in the workspace. It chose the right repos, but Claude Code blocked shell reads of
  the repos beside it until they were added as folders.
- 2026-12-28, user: the repos are in a configuration that the factory reads; the factory also checks a repo out and adds
  it to that configuration.
- 2026-12-28, user: agreed to D1 and D2. The repos of a ticket are ideally found during discovery and added before the
  design starts.

## Open questions
- How `factory design` finds the workspace, and how `/wf-design` works from a start folder that is not the spec's repo.
- How the repos that a discovery finds reach the configuration before the design starts.
- Whether a repo that is added during the design needs more than a restart of `factory design`. It should be rare.
- Whether a session gets access to every repo of the list or only to some.
- How a repo is added during the design, and whether a later session has to name the repos again.
- How the specs name each other and where their order is written.
- What a researcher and a goldfish may read outside their own repo.
- What happens to a repo without guardrails, or one owned by someone else.
- What the developer does when one repo's build passes and another's parks.
- The tier of the pilot.
