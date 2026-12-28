# claude-workflow

A design-first feature workflow for Claude Code, based on Dave Rensin's
[Elephant-Goldfish model](https://drensin.medium.com/elephants-goldfish-and-the-new-golden-age-of-software-engineering-c33641a48874).
One live session co-designs a change with you and writes it down as a spec; fresh-context subagents
research the codebase, test that the spec stands on its own and critique it. Once you have approved
the spec, a command-line tool, the [factory](factory/README.md), builds it chunk by chunk from the spec alone.

## Install

There are two parts: the **plugin**, with the skills that you use in Claude Code, and the **factory**,
the `factory` command that you run in a terminal.

The factory, with [uv](https://docs.astral.sh/uv/) (`uv tool update-shell` if uv warns about the `PATH`):

```bash
uv tool install git+https://github.com/phiwer/claude-workflow
```

The plugin, in Claude Code:

```
/plugin marketplace add phiwer/claude-workflow
/plugin install phiwer@phiwer
/reload-plugins
```

Skills are namespaced as `/phiwer:wf-init`, `/phiwer:wf-design`, etc.

To update, and for what to do when you come from an older version, see [Upgrading](docs/upgrading.md).

## The flow

You design a change with `/phiwer:wf-design`, which `factory design TRA-1` starts in a terminal, and the
session ends in a spec. `factory approve TRA-1` records your approval of it, `factory build TRA-1` builds it
chunk by chunk, and `factory close TRA-1` closes the ticket before the merge.

The skills, setting up a project, what to commit, tiers, critic lenses, the project config, specs, discovery,
Jira and token usage are in [docs/reference.md](docs/reference.md). The `factory` commands, a stopped build,
worktrees and `.factory/config.json` are in [factory/README.md](factory/README.md), and the guardrails in
[phiwer/references/guardrails.md](phiwer/references/guardrails.md).
