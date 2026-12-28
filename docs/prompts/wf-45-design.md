# Brief for /wf-design: WF-45 Design a ticket that touches several repos

I want to design a change that touches more than one repo in one session, and have the session find what it
needs in each repo without being told where to look. Today a ticket, its home and its design session all belong
to one repo, so I explain the other repos by hand every time.

## Read first
- `ROADMAP.md`: WF-45, then WF-46 and WF-47 for what is left out, and WF-22 for the workspace this must fit later.
- `factory/ticket.py` (`find`, `default_path`, `start`) and `factory/design.py`.
- `factory/README.md`, "Where a ticket is worked on".
- `phiwer/skills/wf-design/SKILL.md`, Steps 0 and 1, and where it dispatches researchers and the goldfish.
- The first real case, in `../server-provisioning/ROADMAP.md`: OPS-15 and OPS-19.

## What I should be able to do
1. **Start one session for several repos.** One `factory` command gives each repo a worktree on the ticket's branch,
   side by side in one folder, and opens the design session there.
2. **Have it know the repos.** The session starts with a short map: what each repo is for, where it is, how it ships,
   and what the repos rely on in each other. It picks the repos to search from that.
3. **Add a repo during the design,** when the session finds that one more is involved.
4. **End with one spec per repo,** each naming the others and its place in the order. I approve, build and close each
   one with today's commands.

## What is known already
Check these, then build on them instead of finding them out again.
- **A home can be in any folder.** `find` looks a ticket up by its branch in `git worktree list`. Tried 2026-12-28 with
  throwaway repos: after a plain `git worktree add` of `ops-19` from two repos into one folder, `factory start OPS-19`
  found the right home from the main checkout of the one and from the worktree of the other.
- **The folder above is not a repo.** `factory start` and `factory status` exit with 2 there, and Step 0 of `/wf-design`
  finds `ROOT` with `git rev-parse --show-toplevel`. So the session cannot start there without a change.
- **What Claude Code loads from that folder** is in the WF-45 entry. In short: a repo's `CLAUDE.md` loads after a file in
  that repo is read, not after a search, and the subagents in a repo's `.claude/agents/` never load.
- **Soft links are out:** `rg`, `grep -r` and `find` skip what is behind them. Plain `rg` also skips `.github`, where the
  workflows are.
- **The pilot is not one ticket.** OPS-15 and OPS-19 are two IDs, and a home and its branch belong to one ID.
- **The pilot has three repos:** `server-provisioning`, `five-forks` (recipes) and `fishing`.
- **They differ.** `server-provisioning` has `CLAUDE.md`, guardrails and `"worktrees": true`. `fishing`
  has `CLAUDE.md` and `five-forks` does not, and neither has `.factory/`, so `factory approve` and `build` refuse in both.
- **An error in the roadmap:** WF-45 says that OPS-15 changes `server-provisioning`'s own deploy script. The scripts
  are `deploy/deploy.sh` in `five-forks` and in `fishing`; `server-provisioning` has the timers and services that run
  them. Correct the entry.

## Settle these with me
Take them in this order, because each one narrows the next.
1. **The smallest version.** Since homes already work in any folder, is it enough to create the folder, write the map
   and start the session in it? Tell me what I would miss.
2. **Where the session starts:** in the folder above the repos, or in one repo with the others added by `--add-dir`. In
   the second, `ROOT` and that repo's settings and hooks work as today, but the other repos' `CLAUDE.md` need an
   environment variable. Compare the two by trying them.
3. **Which repos:** how the command is told, for example `factory design OPS-15 --repo five-forks`, how a repo is added
   later, and where the factory finds a repo's checkout by its name.
4. **The map:** where it lives until WF-22's workspace exists, its format, who writes an entry, and how the session gets
   it. My starting point: at most 100 lines, one file, only what no single repo can tell, and a script that checks that
   its paths exist.
5. **The specs:** how they name each other, where the order is written, and whether `factory approve` or `build` checks
   it or I keep it by hand. A new contract between two repos has to read the same in both specs.
6. **The subagents:** what a researcher and a goldfish may read outside their own repo. The goldfish gets one spec's
   path; does it have to understand that spec without the others?
7. **Repos without guardrails, or owned by someone else,** such as `malinbjelle`: refuse, ask, or only read.
8. **When one repo's build passes and the other's parks:** what I do, and whether the factory has to know.
9. **The tier of the pilot.** OPS-15 and OPS-19 are both marked small, and a small ticket has no spec and no build. So as
   they stand they try the map and the shared folder, but not one spec per repo. Either the pilot becomes medium, or that
   part waits for a bigger ticket such as OPS-20. My starting point: medium, because it spans three repos and the order
   between them matters. Then `five-forks` and `fishing` need a committed `.factory/guardrails.json` before their specs
   are approved, and `.claude/workflow/` in `.gitignore`; `{"version": 1, "checks": []}` is enough to start. WF-45 itself
   does not wait for that.

## Constraints
- Code decides what runs where. The factory finds the repos, creates the worktrees and starts the session; the skill
  only designs, and never tells me to run another skill.
- A ticket in one repo works exactly as today, with the same commands and no new questions.
- Each spec is valid in today's format and is approved, built and closed in its own repo. Needing a new format means
  that it belongs in WF-46.
- No fallbacks or migration for other projects.
- Python standard library only, on Linux, macOS and Windows.
- For every step, say which repo and folder it runs in, on which branch, and what is uncommitted there. Use that as a
  critic lens too.
- Never switch or change another repo's main checkout. If creating a worktree fails in the second repo, say what
  happens to the first.
- Whether the map is good enough cannot be unit tested. Plan a trial on the pilot right after the build: give a fresh
  session the map and a question that crosses the repos, such as "what has to happen between a push to `five-forks` and
  the new image running on deathstar?", and see which files it opens. Compare with a session without the map.

## Not in this ticket
- One spec for all repos, `factory gate`, linked pull requests and a check across repos (WF-46).
- Checking a spec against the map for an existing service, and the owning team (WF-47).
- Moving to `AGENTS.md` (WF-48). Only make sure that nothing here gets in its way.
- The changes of OPS-15 and OPS-19 themselves.

I expect tier medium. Start by challenging the problem statement: with two or three repos, tell me whether a map of a
page and a folder made by hand would already do, and what the factory adds to that. If it is more than one ticket,
propose a split before going into detail.
