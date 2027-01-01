# Experiment: Opus-medium vs Sonnet-medium as implementer

Status: ended 2027-01-01 by the user's decision, before the decision rule could be applied (see Outcome). It ran from
2026-12-04, when the plugin default was switched to `implementer: opus`, `implementer_effort: medium`.

## Question

Is Opus 5.5 at medium effort a better `/wf-build` implementer than Sonnet 5.5 at medium effort,
once the hidden costs of a weaker implementer (STOPPED escalations, review-fix redispatches,
second review passes) are counted?

Sonnet was never running at high effort: every implementer dispatch found in local transcripts
ran Sonnet at `medium`. So this compares models at the same effort, not Opus-medium against
Sonnet's best.

## Baseline (Sonnet-medium, before the switch)

From the local transcripts that still existed on 2026-12-04 (8 build sessions, 3 projects,
2026-10-30 to 2026-11-30), counted once per API response:

| | Sonnet-medium |
|---|---|
| Implementer dispatches | 20 (2.5 per build session) |
| Implementer outcomes | 20 DONE, 0 STOPPED, 0 BLOCKED |
| Review passes | 8, all CLEAN; the 2-pass cap was never hit |
| Implementer tokens per dispatch | 6.2k output, 232k cache-read, 41k cache-write |
| Implementer cost per dispatch | about $0.21 (about $0.53 per build session) |

Costs use list prices of $2/$10 (Sonnet) and $4/$20 (Opus) per MTok input/output, and assume
cache reads at 0.1x input and cache writes at 1.25x (5-minute) or 2x (1-hour).

Two things follow. The baseline is already at the floor on every failure metric, so in this
sample there are no hidden Sonnet costs for Opus to recover. And the implementer is a small
share of a build: at identical token counts Opus adds about $0.20 per dispatch, while the
orchestrating main session cost about $7 per build session in the same sample (an upper bound,
since some sessions continued with other work). The sample is small and mostly one
infrastructure project, so harder tickets may look different; that is what the experiment
tests.

## Design

- **Treatment:** the next 5 to 10 medium-tier tickets, built with the default (Opus, medium).
- **Control:** the baseline above, plus a concurrent control: set `implementer: sonnet` on
  every third medium-tier ticket, decided before design starts, not after seeing the doc.
  Historical controls alone confound the model with the project and the period.
- The code-reviewer moved from Sonnet-medium to Opus-medium on the same day, so review
  findings in the historical baseline came from a different reviewer. Compare review metrics
  only against the concurrent controls.
- Keep everything else fixed: same tier rules, one model and effort per ticket, no mid-ticket
  switches. Large-tier tickets are out of scope.
- Note in each doc's Retrospective how hard the ticket was (routine / some judgment / subtle),
  so tickets can be compared like for like.

## Metrics

All but the last two come from the ledger files (`{specDir}/token-ledger/*.csv`), rows with
`scope=subagent`:

| Metric | Source |
|---|---|
| Implementer tokens and cost per ticket and per dispatch | `agent_type=phiwer:implementer` rows, token columns x price of `model` |
| STOPPED and BLOCKED count | `outcomes` column of the implementer rows |
| Redispatches | `dispatches` minus the doc's chunk count |
| Review passes, and how often pass 2 is needed | `dispatches` of the `phiwer:code-reviewer` rows |
| Pass-2 cap hit | reviewer `outcomes` has `VIOLATIONS` on a 2-dispatch ticket; confirm on the doc's `Build review:` line |
| Blocker/Major findings per pass | the reviewer's `VIOLATIONS: <n>` verdict, from the doc's `Build review:` line or the build summary (not in the ledger) |
| Doc gaps and logged deviations per ticket | the doc's As-built section |
| Total cost per ticket | all `main` and `subagent` rows for the ticket |

Phase rows with a blank `scope` (written before 2026-12-04) counted a response once per
content block and run about twice as high; do not compare them with newer rows.

To backfill a session recorded before the detail columns existed (transcripts are cleaned up
after about a month, so do it soon):

```bash
python3 phiwer/scripts/record-token-usage.py --mode detail --session <session-id> \
  --phase wf-build --ticket <TICKET> --context unused --ledger-dir <specDir>/token-ledger
```

## Decision rule

After 5 to 10 treatment tickets and at least 3 concurrent controls:

- **Keep Opus-medium** if it shows fewer STOPPED/redispatches/pass-2 reviews or fewer doc gaps
  on comparable tickets, or is no worse on those and within about $1 per ticket.
- **Revert the default to Sonnet** if failure metrics are equal (both at the floor) and Opus
  costs more per ticket; keep `implementer: opus` as the opt-in for subtle tickets.
- If both arms stay at zero failures, the implementer model is not the lever: look at the
  orchestrator's share of build cost instead.

## Outcome

On 2027-01-01 the user set the default by tier (CW-21): `sonnet` at `medium` effort for a routine medium ticket, `opus` at
`medium` effort for a large ticket or a subtle medium one.

- **The concurrent controls never ran.** All medium tickets of this repo in the ledger (CW-3, CW-5, CW-7, CW-8, CW-9, CW-13)
  were built with Opus, so the rule above, which asks for at least 3 controls, was not met. This is a decision, not a result.
- **Opus** had no STOPPED or BLOCKED outcome in those tickets, in 13 dispatches of `/wf-build`. Its reviews were not all clean at
  the first pass: CW-9 has a `VIOLATIONS` verdict.
- **Sonnet** had none either in the baseline, in 20 dispatches, with all 8 reviews CLEAN. So no failure was seen that Opus
  avoids, and it costs twice as much per token.
- **What stays unknown:** the baseline is small, mostly one infrastructure project, and older (Sonnet 5.5, another reviewer). It says
  little about harder tickets, which is why those keep `opus`.

Reconsider the default if Sonnet tickets show STOPPED outcomes, redispatches or second review passes in the ledger.
