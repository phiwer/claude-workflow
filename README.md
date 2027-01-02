# claude-workflow

A design-first workflow for Claude Code. You decide what gets built and approve it on one or two pages. Fresh agents build it in small,
checked commits. What was decided stays in your repo.

It is for changes that need some thought: where asking an agent to "just build it" gives you a large diff, decisions nobody made, and a
long session that forgets what you said at the start.

- **Decide before there is code.** You and Claude settle the design in a short spec. Agents that never saw your conversation read it and
  say where they had to guess.
- **Broken code isn't committed.** [Guardrails](docs/guide/guardrails.md) run your compiler, linter and tests before each commit, and keep
  the agent from changing the tests to get a pass.
- **Small contexts, lower cost.** Each phase has its own session and each chunk its own agent, so none pays for the history of the others.
  [Why that matters](docs/guide/working-effectively.md#why-it-works-this-way).
- **Stop at any time.** Where a ticket stands is in the spec and the commits. Run the same command again, and it goes on.

## Quick start

You need Claude Code 2.1.295 or later, a git repository and `python3`. In Claude Code:

```
/plugin marketplace add phiwer/claude-workflow
/plugin install phiwer@phiwer
/reload-plugins
```

Once per project, take the recommended answers and commit the files it names:

```
/phiwer:wf-init
```

Then, for a ticket:

```
/phiwer:wf-design DEMO-1 Let support staff filter the order list by status

/clear
/phiwer:wf-build DEMO-1
```

Each command [puts the session on its model](docs/guide/phases.md#the-model-of-each-phase): Opus to design, Sonnet to build.

The design ends with your approval. The build makes one checked commit per chunk, and has the result reviewed. When all is clean, it closes the ticket
after a short build; after a long one it names the command that closes it in a new session. The
[full quick start](docs/guide/quick-start.md) says what you are asked on the way, and what to do when something stops.

## How it works

```mermaid
flowchart LR
  D[/"wf-discover<br/>(optional)"/] -.-> A
  A["<b>wf-design</b><br/>you and Claude"] --> S[("Spec<br/>in git")]
  S --> B["<b>wf-build</b><br/>one agent per chunk"]
  B --> C["<b>wf-close</b><br/>check and record"]
  C --> P["Pull request"]
```

| Command | You | Claude |
|---|---|---|
| `/phiwer:wf-discover <idea>`, optional | Explore an idea that is not clear yet | Draws it, writes it down for engineers and product people, and proposes tickets. See [Discovery](docs/guide/discovery.md). |
| `/phiwer:wf-design <ticket>` | Explain the problem, decide, approve | Researches the code, proposes a design, keeps the spec up to date, and has it read by fresh agents |
| `/phiwer:wf-build <ticket>` | Answer when it asks | Builds chunk by chunk, runs the checks, and has the result reviewed against the spec and your rules |
| `/phiwer:wf-close <ticket>` | Check what only a person can check | Verifies the criteria, records what was built differently, and offers the pull request. Runs by itself after a short clean build. |

It pushes and opens pull requests only when you say yes, and never merges.

The idea is Dave Rensin's
[Elephant-Goldfish model](https://drensin.medium.com/elephants-goldfish-and-the-new-golden-age-of-software-engineering-c33641a48874). The session
that you design with is the *elephant*: it remembers everything, also what it forgot to write down. A *goldfish* knows only the spec. If
the goldfish understands it, so will the agent that builds it.

### As much process as the change needs

| Tier | Typical | What happens |
|---|---|---|
| Small | Clear bug fix, config change, local refactor | No spec. Changed, checked and committed in one session |
| Medium | A feature within one module, an internal interface | Spec, read by a goldfish; a critic if you want one |
| Large | Public APIs, migrations, security or money | Spec, goldfish and critic, specialists if you want them, and a rollout plan |

Claude proposes the tier and you decide. Size it by what can go wrong, not by lines of code.

### The agents

| Agent | Does |
|---|---|
| `researcher` | Answers one question about the code, with file and line |
| `goldfish` | Reads only the spec, and reports where it had to guess |
| `critic` | Looks for what the design missed, each with a concrete failure |
| `implementer` | Builds, checks and commits one chunk, or stops and asks |
| `code-reviewer` | Compares the result with the spec and your rules |
| `diagrammer` | Draws and checks the diagrams |
| `outsider` | Reads a discovery as a product manager who has never heard of it |

## Documentation

**Start here**

- [Quick start](docs/guide/quick-start.md): your first ticket, step by step
- [Working effectively](docs/guide/working-effectively.md): what makes it efficient, and which habits pay off
- [Guardrails](docs/guide/guardrails.md): what they are, how to choose them, and how to start small
- [Adopting it in a team](docs/guide/team-adoption.md): from a trial to a shared setup

**Look it up**

- [The phases in detail](docs/guide/phases.md): each step of each command, tiers, and the models of the agents
- [Configuration](docs/guide/configuration.md): settings, what to commit, worktrees, Jira, a second model, token ledger
- [Guardrails reference](docs/guide/guardrails-reference.md): config format, script options, rules of the commit gate
- [Specs, templates and ADRs](docs/guide/specs.md): sections, templates, archive, the docs check
- [Discovery](docs/guide/discovery.md): from an idea to tickets
- [Upgrading](docs/guide/upgrading.md): what to do when you come from an older version
- [Roadmap](ROADMAP.md)

## Updating

```
/plugin marketplace update phiwer
/plugin update phiwer
/reload-plugins
```

Before a new major version, read [Upgrading](docs/guide/upgrading.md) and close your open tickets.

## License

[MIT](LICENSE)
