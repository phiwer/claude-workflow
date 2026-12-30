# Upgrading

How to update the factory and the plugin, and what to do when you come from an older version.

- [Updating](#updating)
- [Upgrading to 4.8.0](#upgrading-to-480)
- [Upgrading to 4.7.0](#upgrading-to-470)
- [Upgrading to 4.5.0](#upgrading-to-450)
- [Upgrading to 4.0.0](#upgrading-to-400)
- [Upgrading to 3.5.0](#upgrading-to-350)
- [Upgrading to 3.3.0](#upgrading-to-330)
- [Upgrading to 3.0.0](#upgrading-to-300)

## Updating

After the repo changes, update the factory first:

```bash
uv tool upgrade phiwer-factory
```

Then the plugin, in Claude Code:

```
/plugin marketplace update phiwer
/plugin update phiwer
/reload-plugins
```

The skills of 4.6.0 need factory 0.14.0 or later. A check with `paths` in `.factory/guardrails.json`, which
4.6.0 describes, needs factory 0.15.0 or later: an older factory refuses no such config, but runs the check
after every chunk. The skills of 4.7.0 need factory 0.14.0 or later too, and a chunk that lists files under
`.claude/` needs factory 0.16.0 or later: an older factory gives the builder no copies, so the vendor refuses the
edits and the build parks. The skills of 4.8.0 need factory 0.14.0 or later, and the key `setup` in
`.factory/config.json` needs factory 0.17.0 or later: an older factory refuses the whole config because of the unknown
key. Coming from 4.7 or earlier, read [Upgrading to 4.8.0](#upgrading-to-480); coming from 4.6 or earlier, also
[Upgrading to 4.7.0](#upgrading-to-470); coming from 4.4 or earlier, also [Upgrading to 4.5.0](#upgrading-to-450); coming from 3.x, also
[Upgrading to 4.0.0](#upgrading-to-400); coming from 3.4 or earlier, also
[Upgrading to 3.5.0](#upgrading-to-350); coming from 3.2 or earlier, also
[Upgrading to 3.3.0](#upgrading-to-330); coming from 2.x, read [Upgrading to 3.0.0](#upgrading-to-300)
first.

When a plugin release changes the generated part of the project agents, see
[Upgrading after a plugin update](reference.md#upgrading-after-a-plugin-update).

The old six-phase pipeline (`wf-plan`, `wf-phase1-spec` … `wf-phase6-retrospective`) was
removed in 2.0.0. It is still available at the git tag `v1-final`.

## Upgrading to 4.8.0

A project may now name a setup command in `.factory/config.json`, such as `"setup": "script/setup"`, which
`factory start` and `factory design` run in a ticket's worktree, so that its checks can run there at once (see
[The setup of a worktree](../factory/README.md#the-setup-of-a-worktree)). A project without the key
needs no change. To use it:

1. **Everyone who works in the repo upgrades the factory** to 0.17.0 or later, before the key is committed:
   `uv tool upgrade phiwer-factory`. An older factory refuses the whole config because of the unknown key, and
   stops with exit 2.
2. **Add the script and the key**, by hand or with `/phiwer:wf-init`, which offers them for a project that
   installs packages inside its folder. The command has to be safe to run again: it runs at every start of a
   worktree. Commit both.

## Upgrading to 4.7.0

A chunk may now list Markdown files under `.claude/`, such as a rule, an agent, a skill or a command: the builder
edits copies of them, and the factory writes the copies back to the paths that the chunk lists (see
[Files under .claude/](../factory/README.md#files-under-claude)). Every file under a `.claude` folder is now
protected, whatever `protectedPaths` says. What to do:

1. **Upgrade the factory** to 0.16.0 or later: `uv tool upgrade phiwer-factory`.
2. **A workflow file of your own** (`.factory/build.json`) adds `"Copies": "{copies}"` to the `brief` of the
   implement step, after `Rules`, as [`factory/defaults/build.json`](../factory/defaults/build.json) does.
   Without it the builder is not told where the copies are, and its edits of those files are refused.
3. **A chunk may no longer list** `settings.json`, a hook script or any other file under `.claude/` that is not
   Markdown, nor a glob with a `.claude` folder in it, nor a path through a symbolic link: `factory check` and
   `factory approve` stop with exit 2. Take such a file out of the chunk and edit it yourself, before or after the
   build. A chunk that creates an agent states its `tools` in its file line, for example
   ``- create `.claude/agents/qa.md`: the test agent, with the frontmatter `tools: Read, Grep` ``.
4. **A glob such as `**/*.md`** no longer allows a change under `.claude/`; list each such file by its exact path.

## Upgrading to 4.5.0

A project's rules may now be in `AGENTS.md`, the name that coding agents of several vendors read. In each folder
the rule file is `AGENTS.md`, or `CLAUDE.md` where that folder has no `AGENTS.md`: an `AGENTS.md` replaces the
`CLAUDE.md` beside it, which then no longer holds. `.claude/rules/` stays and is binding. The factory lists the rule
files that apply in the brief of the builder and the reviewer, and protects them in every build, whatever
`protectedPaths` says. What to do:

1. **Upgrade the factory** to 0.14.0 or later: `uv tool upgrade phiwer-factory`.
2. **To move to `AGENTS.md`**, rename the file and commit it: `git mv CLAUDE.md AGENTS.md`, and the same for a
   `CLAUDE.md` in a subfolder. A project with only `CLAUDE.md` needs no change.
3. **Add a `CLAUDE.md` with the one line `@AGENTS.md`** only when the repo has a `CLAUDE.md` or `CLAUDE.local.md`
   above or beside its `AGENTS.md`: Claude Code then loads that file and skips the `AGENTS.md`. Otherwise
   `AGENTS.md` alone is enough.
4. **A workflow file of your own** (`.factory/build.json`) adds `"Rules": "{rules}"` to the `brief` of the
   implement and the review steps, after `Progress`, as [`factory/defaults/build.json`](../factory/defaults/build.json)
   does.
5. **`protectedPaths`** no longer needs `CLAUDE.md` or `.claude/rules/**`; listing them does no harm.

## Upgrading to 4.0.0

The close skill is gone: a ticket is closed with `factory close TRA-1` in a terminal, which starts the close
session in the ticket's home, then checks the close record and commits it. What to do:

1. **Upgrade the factory** to 0.9.0 or later: `uv tool upgrade phiwer-factory`.
2. **Close a ticket with `factory close <ID>`** in a terminal, anywhere in the repo, instead of the skill in a
   Claude Code session.
3. **Scripts and CI** that ran `factory close <ID>` to check a close record run
   `factory close --record-only <ID>` now: it asks nothing, starts no session and commits nothing.
4. **Specs are no longer removed after a close.** The setting for that in `project-config.json` is ignored;
   a project that wants them gone runs `git rm` itself.

## Upgrading to 3.5.0

A ticket is now worked on in your own checkout by default: `factory start TRA-1` switches the checkout it
runs in to the ticket's branch, and a worktree is an option (see
[Where a ticket is worked on](../factory/README.md#where-a-ticket-is-worked-on)). What to do:

1. **Upgrade the factory** to 0.7.0 or later: `uv tool upgrade phiwer-factory`.
2. **To keep a worktree per ticket**, as in 3.3.0 and 3.4.0, set `"worktrees": true` in
   `.factory/config.json` and commit it. For one ticket, `factory start --worktree TRA-1` or
   `factory design --worktree TRA-1` does the same.
3. **Worktrees that exist stay in use:** a ticket whose branch is checked out in one keeps it as its home,
   whatever the setting.

A switch needs a tree without changed, staged or untracked files that git does not ignore, and a new
ticket branch now starts at the default branch, not at your `HEAD`.

## Upgrading to 3.3.0

With 3.3.0, every ticket got its own branch and worktree, named after its ID, from the first draft to the
close. Since 3.5.0 the worktree is an option, see above. What was to do for 3.3.0:

1. **Upgrade the factory** to 0.5.0 or later: `uv tool upgrade phiwer-factory`. `factory build` takes no
   branch option any more, and finds out by itself whether a stopped chunk's work is uncommitted.
2. **Finish tickets in flight** with the plugin they were started with, or start them again with
   `factory start <ID>` once their branch is named after the ID (`tra-1`, or `tra-1-v2` for version 2).
3. **Run `/phiwer:wf-init`** and choose "Upgrade agents to current template". It offers to remove the
   worktree switch from `project-config.json`: Claude Code's own worktrees (`.claude/worktrees/`) are no
   longer used.

## Upgrading to 3.0.0

`/wf-build` is gone: `factory build` builds every spec. Specs have a new format, in which nothing edits
a spec after you have approved it, and the close skill writes a close record beside it instead. What to do:

1. **Close old-format tickets first**, with the close skill of 2.x: every ticket that `/wf-build` has
   built, or has started to build, and that is not closed yet. The close skill of 3.0.0 refuses them. A
   design doc that is not built yet is written again: after the upgrade, `/wf-design <TICKET>` reads the
   old doc as input for a new spec. Docs that are closed already stay as they are.
2. **Install the factory**, or upgrade it: `uv tool install git+https://github.com/phiwer/claude-workflow`,
   or `uv tool upgrade phiwer-factory`. `factory --version` has to show 0.5.0 or later.
3. **Update the plugin**, as under [Updating](#updating).
4. **In each project, run `/phiwer:wf-init`** and choose "Upgrade agents to current template". Besides
   the agents, it deals with these, and asks before each change to the config:
   - `designTemplate` is retired and removed. The questions of the `frontend` and `ddd-hexagonal`
     templates are bundled [critic lenses](reference.md#critic-lenses) now. For a template of your own, it
     drafts a lens file from the template's sections and sets `lensFile`.
   - `.factory/guardrails.json` is needed for a build. If the project has none, it proposes one.
   - `.factory/config.json` is needed when `specDir` is not `docs/specs`.
   - In a local-only setup, `specDir` may no longer be in `.git/info/exclude`, because the factory
     refuses to build a spec that git ignores.
5. **Commit `.factory/guardrails.json`**, and `.factory/config.json` and the lens file if there are any.
   Without check commands, `{"version": 1, "checks": []}` is enough.

The setting that removes a spec after its close still works, but removes the spec in a commit of its own
after the close. 4.0.0 drops it.
