# Roadmap

Open tasks for the phiwer workflow plugin. Each task is designed with `/phiwer:wf-design <ID> <title>`.

## Software factory

From the discovery snapshot [docs/discovery/software-factory/2026-12-14-discovery.md](docs/discovery/software-factory/2026-12-14-discovery.md), section 10. Listed in suggested order; "Depends on" decides what can start.

| ID | Title | Description | Depends on | Tier |
|----|-------|-------------|------------|------|
| WF-4 | Headless build runner | A script that builds one approved spec without a coordinating Claude session: role-to-model config, one headless implementer per chunk, guardrails, commit, retry or park, final review, one state file, token ledger. Includes the end-to-end run that WF-3 skipped. | WF-3 | large |
| WF-5 | Spec structure check | A script that checks a spec's form before approval and returns JSON repair orders: frontmatter, tier and gates, round caps, real paths, a Verification entry and a test file per chunk. | none | medium |
| WF-6 | Java architecture starter | Reference and `/wf-init` scaffolding for Java projects: building-block annotations, standing ArchUnit rules from decision records, a frozen baseline on a shrink-only path, and a failing fixture per rule. | WF-3 | medium |
| WF-7 | Structural contract | A machine-readable block in the spec declares new public types, packages and dependencies. A guardrail check fails any chunk that adds undeclared structure. Includes the constraints-file hook, a contract critic lens and the change-request format. | WF-3, WF-5 | large |
| WF-8 | Business need on the code | The spec gains a Need section. A new method on an application interface must reference it, and a guardrail check fails on a missing or broken reference. | WF-7, WF-5 | medium |
| WF-9 | Code metrics snapshot | A script that writes a per-package metrics file on every merge: configured metric commands, change coupling from git, and the factory's own numbers. Baseline, agent-commit tagging and trend alerts. | WF-4 | medium |
| WF-10 | Scripted close | Move the mechanical parts of `/wf-close` into scripts: push, pull request, ticket comment and transition, token totals, clean-up. The retrospective and rule changes stay interactive. | WF-4 | medium |
| WF-11 | Verify and package | After the last chunk, rerun all checks on a clean checkout, then run a configured package command and record what was produced. | WF-4 | medium |
| WF-12 | Java contract adapters | The Java side of the structural contract, the need and the metrics: public-surface extractor, compiling skeleton, use-case annotation and detector, constraint checks, metric commands. | WF-6, WF-7, WF-8, WF-9 | large |
| WF-13 | Factory in CI | Run the runner on a build server: credentials, secrets, one run per ticket branch, how a parked chunk reaches a person, where the metrics snapshot runs. | WF-10, WF-11 | large |

## Done

- WF-1 Jira integration
- WF-2 Discovery skill
- WF-3 Build guardrails
