# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.
Direction lives in the hand-written roadmap: [docs/ROADMAP.md](docs/ROADMAP.md).

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. The `_Generated:` stamp at the top of the generated region dates the snapshot; `git log -1 -- WORK_PLAN.md` finds the merge that wrote it.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-22T07:39:20Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#1033**: ci: move the labeled trigger out of ci.yml so label adds never re-run checks *(held: champion merge-risk hold)*
- **#1201**: docs: record DR-042's measured evidence; ratification outstanding *(held: champion ratification hold)*
- **#1203**: Bump Repo Skills 0.29.24 -> 0.29.29 *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#753**: Loop filter C2 is a MIM option-A device, but the repository's PV flow targets gf180mcuD (MIM option B)

## Important

`loom:important`; taken before unlabelled work.

- **#680**: sim: complete the 288-point reference-input-contract batch grid after the DR-039 pilot
- **#826**: Re-qualify VCO, output, charge-pump and PFD block records under open_pdks f6eeac7 (child of #790)
- **#828**: Re-qualify closed-loop campaign records under open_pdks f6eeac7 (child of #790) *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

- **#237**: [Epic #542] 3A — gf180-pll maturation + Challenge #5 brief — open PR #981 (held)
- **#826**: Re-qualify VCO, output, charge-pump and PFD block records under open_pdks f6eeac7 (child of #790) — open PR #1074 (held)

## In Progress

Issues currently being built (`loom:building`).

- **#680**: sim: complete the 288-point reference-input-contract batch grid after the DR-039 pilot
- **#753**: Loop filter C2 is a MIM option-A device, but the repository's PV flow targets gf180mcuD (MIM option B)
- **#1015**: ci: every label add re-runs the whole CI workflow, because 'labeled' is in the pull_request types for the ci:full opt-in alone

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#1205**: sim: record the full reference-input-contract batch grid and DR-045 *(held)*

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#1033**: ci: move the labeled trigger out of ci.yml so label adds never re-run checks — closes #1015 *(held: champion merge-risk hold)*
- **#1201**: docs: record DR-042's measured evidence; ratification outstanding *(held: champion ratification hold)*
- **#1203**: Bump Repo Skills 0.29.24 -> 0.29.29 *(held: champion merge-risk hold)*

## Proposed

Issues carrying `loom:curated`.

- **#237**: [Epic #542] 3A — gf180-pll maturation + Challenge #5 brief *(curated)*
- **#395**: Measure post-supply-step re-lock time instead of extrapolating it (DR-011 Decision 4) *(curated)* *(held)*
- **#405**: Run the post-supply-step re-lock campaign and write DR-011 Decision 4's replacement decision record (#395 remainder) *(curated)* *(held)*
- **#499**: sim: the Reference input contract (levels, edge rate, duty) is budget with no measurement and no owner — spec names a closed issue *(curated)* *(held)*
- **#549**: sim: bound the batch-vs-pinned ngspice divergence with a cross-version overlap measurement on a shared operating point *(curated)* *(held)*
- **#680**: sim: complete the 288-point reference-input-contract batch grid after the DR-039 pilot *(curated)*
- **#753**: Loop filter C2 is a MIM option-A device, but the repository's PV flow targets gf180mcuD (MIM option B) *(curated)*
- **#826**: Re-qualify VCO, output, charge-pump and PFD block records under open_pdks f6eeac7 (child of #790) *(curated)*
- **#828**: Re-qualify closed-loop campaign records under open_pdks f6eeac7 (child of #790) *(curated)* *(held)*
- **#1015**: ci: every label add re-runs the whole CI workflow, because 'labeled' is in the pull_request types for the ci:full opt-in alone *(curated)*

## Proposed (Architect / Hermit)

- **#237**: [Epic #542] 3A — gf180-pll maturation + Challenge #5 brief *(architect)*

## Epics

- **#127**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers)

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 3 |
| Very important | 1 |
| Important | 3 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 3 |
| Held, no other bucket | 12 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 3 |
| Curated | 10 |
| Architect / Hermit proposals | 1 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
