# Working effectively

What makes this workflow efficient, and the habits that keep it so.

## Why it works this way

**What you pay for is context, not code.** With each step, a session reads again all that it has gathered. In the eight tickets of this
repo from CW-3 to CW-13 that have a [ledger](configuration.md#token-ledger):

- 89% of all tokens were context read again from the cache. Generated text was 1.4%.
- Weighted by price, writing and reading context was about three quarters of the cost or more, and generated text a quarter or less.
- In the main sessions, reading the cache cost about three times as much as all the text they generated.

(An estimate from token counts, at the price ratios in [the implementer experiment](../experiments/implementer-model.md). One repo, and
small, so take the proportions and not the numbers.)

So the workflow keeps every context small, and keeps what was decided in files instead:

| What it does | What that saves |
|---|---|
| The **spec** holds every decision | Any session can stop, and a new one goes on without the old conversation |
| Design and build are **separate sessions** | The build doesn't carry the discussion with it |
| Each chunk has a **fresh implementer** | Chunk 4 doesn't pay for the files and test output of chunks 1 to 3. Building all chunks in one session was tried, and it worked worse and cost more. |
| The build session **only directs** | It reads commit messages, not diffs or test output |
| **Researchers** read the code for the design | You get the findings, and the files they read stay out of your session |
| **Scripts** decide what a script can decide | Whether a spec is complete, where a ticket stands and whether checks pass costs few tokens, and has one answer |
| Reviews have a **limit**: two rounds and at most one last read for a design, two passes for a build | What is still open then goes to you, instead of round after round |

The other saving is in rework. A wrong assumption that the goldfish finds in the spec costs a sentence. The same one found in the code
costs a chunk.

## Where your attention counts

You don't have to watch. You are needed at these points, roughly in the order of what they are worth:

1. **The problem, at the start of the design.** Say who needs what, and what goes wrong today. If you start with a solution, say why.
2. **Where it lives.** This is the hardest decision to change later. Claude asks; don't wave it through.
3. **The acceptance criteria.** Each should be something that you could see happen, with real values. This is what gets tested, and what
   "done" means at the end.
4. **Scope.** Say what should *not* be built. It is the cheapest way to get a small change.
5. **The questions during a build.** A stopped implementer has found a hole in the spec. Decide, and the build goes on.
6. **The pull request.** Its "Look closely at" names the places where a person helps most.

You can read the rest when it interests you. You approve from four sections, and the details are there for the builder.

## Habits that pay off

**Choose the tier by risk, not by size.** A two-line change to an auth check can be large, and 500 lines in a module of their own can be
medium. When the fix is obvious and easy to take back, say small: a design doc for a typo is how people give up on a process.

**Start each phase with an empty conversation:** `/clear`, or a new session. The phase command then picks
[the model](phases.md#the-model-of-each-phase): Opus for design and discovery, since that is where judgment counts, and Sonnet
for build and close, since that session only directs. The implementers have their own model, which you choose at the approval.

**Start again when a session gets long.** Nothing is lost: run the same command with the same ticket. The build suggests it every three
to four chunks; take the suggestion.

**Use `/clear` between unrelated tasks.** Otherwise each step of the new task reads the old one too.

**Put answers into the spec, not only into the chat.** The builder sees only the spec. If you explain something that matters, check that
it got there.

**Split what is too long.** When the check says that a spec is over its limit, or its critics report no fewer Blockers and Majors in the second round
than in the first, it is usually two tickets. When only the goldfish lists no fewer guesses, a last read by a new goldfish is recommended instead.

**Argue.** Ask for the strongest objection to the design, or what was rejected and why. This is the cheapest moment for it, and the
answer goes into the spec.

**Keep the rules short.** Every agent reads `AGENTS.md` and `CLAUDE.md` at every start. Keep what an agent can't see from the code, and turn
the rest into [guardrails](guardrails.md).

**Explore first when the idea is not clear.** If you can't say what the change is, use [`/phiwer:wf-discover`](discovery.md). It ends in
tickets that are ready to design.

## Habits that cost you

| Tempting | Why it hurts | Better |
|---|---|---|
| Going on to build in the design session | Each step pays for the whole discussion, and nobody tests whether the spec stands on its own | New session, `/phiwer:wf-build` |
| "Just fix this quickly" in the middle of a build | The change belongs to no chunk, so the checks and the spec no longer fit | Answer in the spec, or make a small ticket of it |
| Approving without reading the criteria | You get exactly what they say | Read the four sections; they are short |
| Changing the code yourself during a build | The next implementer finds files that it can't explain | Wait until the chunk is done, and commit your change before the next one starts |
| Everything as large | More readers and more questions, for little risk | Medium, and a critic when there is one real risk |
| Saying yes to every finding of a critic | The design grows with each one | Ask for a concrete failure; reject the rest with a reason |

## Turning cost up or down

| Setting | Cheaper | More careful |
|---|---|---|
| Tier | Small, without a doc | Large, with a critic and up to two specialists (lenses) |
| Critic on a medium ticket | Leave it out | Recommended when there is a risk that a reader of the text would miss |
| Implementer, chosen at the approval | `sonnet`, for work that follows existing patterns | `opus` at `high` effort, for money, security, migrations and concurrency |

## Measure it

`/wf-close` shows what each ticket cost by phase, and the [ledger](configuration.md#token-ledger) keeps it per agent and model. Look at it
after five tickets or so:

- **Design costs the most.** That is normal for work with real decisions. If it is so for simple tickets too, your tiers are too high.
- **Many implementers for few chunks.** They stop often, so the specs leave too much open. The retrospectives say what was missing.
- **The main session has most of the build's tokens.** The sessions are too long. Start again sooner.

What ran, and where that is not what the plugin says, such as a phase on another model or a design without a researcher, is in
the `ran:` and `differs:` lines that `/wf-close` shows before the retrospective. For any ticket, small ones and earlier ones too:
`python3 <plugin>/scripts/ledger-report.py <TICKET>... --ledger-dir docs/specs/token-ledger`. It reads only the ledger, and compares
with the plugin that the script belongs to, not with the version that ran.

`/usage` in Claude Code shows your own use.
