# Architecture decision

Where does the new behaviour live? The user decides this, before the file plan is written: a wrong
owner is the most expensive thing to correct later, and an implementer cannot see it from one chunk.
Claude brings the facts, a proposal and the best argument against it.

## Find the facts first

Take them from the reports of the researchers (`/wf-design` Step 4), and dispatch another one for what is missing:

- Who owns this kind of behaviour or data today? Does something already do part of it?
- What is each candidate owner responsible for now, in one sentence, and how large is it?
- Which collections would grow, and how large are they in practice? Ask the user when the code does
  not say. Never invent a number.

## Earlier decisions (ADRs)

An accepted ADR binds this ticket. Find the few that apply without loading the rest:

1. **Where.** The project's instructions (`CLAUDE.md`, or `AGENTS.md`) name the folder. If you have not seen
   it there, run `grep -n -i -E "\badrs?\b|decision record" CLAUDE.md AGENTS.md`. No folder named: skip this
   section, and tell the user in one line. Don't search the repo for it.
2. **List.** Titles and rules only, never the files:
   ```bash
   python3 "{PLUGIN_ROOT}/scripts/list-adrs.py" "<folder>"
   ```
   If it says that some are not shown, run it again with `--match <word>` for three to six words: the
   business terms, the modules and the technology that this change touches.
3. **Pick** at most six by title. General ones, about aggregates, module boundaries or messaging, often apply
   even when they don't name the feature. None fits: go on.
4. **Read only what the list leaves open.** A rule in the list that is clear needs no reading. For the picked
   ones without a rule, or with an unclear one, dispatch one researcher for all of them, so that their text
   stays out of this session:
   ```
   Question: Which of these ADRs bind a change that <one sentence>? For each that does: its path, its status,
   the rule in one sentence, and whether <the placements you consider> would break it. Name the others as
   "does not apply". At most 150 words.
   Scope: <the paths>
   ```
   Open an ADR yourself only when the user questions what it says.
5. **Use it.** Leave out a placement that an ADR forbids, or show it with the ADR it would break. Put the
   binding ones in the doc's `ADRs` line, each with its rule, so that nobody after you has to open them.
   If the best design breaks an accepted ADR, ask the user: follow the ADR, or replace it. Replacing it means
   a new ADR in the file plan (`adr-template.md`), and in the old one only a change of `status`, `superseded-by` and `updated` in its
   frontmatter. A proposed ADR does not bind; mention it.

## Placements

Use the names the project uses. From the smallest step to the largest:

| Placement | Fits when |
|---|---|
| Extend the existing owner | The behaviour protects or changes the state it already owns, and its responsibility still fits in one sentence. |
| New owner in an existing module: an aggregate root, a component, a service class | It has an identity, a lifecycle or rules of its own, but belongs to the same part of the business. |
| New module or feature package | It is a capability of its own, with its own language, that others use through a narrow interface. |
| New service or bounded context | It must be deployed, scaled or owned by a team separately. A new package is not enough reason. |

A change can have more than one part. Decide each part that lands in a different place.

## Questions that decide it

1. **Responsibility.** Say in one sentence what the owner does after the change. Does it need an
   "and" that joins two unrelated things? Then it is two owners.
2. **Reason to change.** Would the same people, for the same reason, ask to change the old and the
   new behaviour? If not, separate them.
3. **Consistency.** Must a rule hold over the old and the new state at the same moment? Then they
   belong together. If it may hold a little later, they can be apart and refer to each other by id.
4. **Growth.** Can a list inside the owner grow large or without a limit? Then its items are an
   owner of their own, not part of this one.
5. **Dependencies.** Which way would the new dependency point? A cycle, or a module that has to know
   another one's internals, means the placement is wrong.

## Ask the user

Propose one placement in a few lines: the answers above, why it fits, and the strongest case for the
runner-up. Then ask with AskUserQuestion, header "Placement": "Where should <the behaviour> live?",
with two to four concrete options that name real classes or packages ("Extend `Order`", "New
aggregate `Refund` in `orders`"), the proposed one first. Never decide it yourself, and never write
the file plan before the answer.

Record it in Decision, with its labels: Placement, Responsibility, Because, Downside, Public interfaces, Expected sizes,
ADRs and Decided by. The placement that lost is the first item under `### Alternatives`. If the user picks another option than the
one you proposed, record their reason. If a later finding contradicts the decision, ask again.
