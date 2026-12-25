# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.
Direction lives in the hand-written roadmap: [docs/ROADMAP.md](docs/ROADMAP.md).

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. The `_Generated:` stamp at the top of the generated region dates the snapshot; `git log -1 -- WORK_PLAN.md` finds the merge that wrote it.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-25T07:46:21Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#753**: Loop filter C2 is a MIM option-A device, but the repository's PV flow targets gf180mcuD (MIM option B) *(held)*

## Important

`loom:important`; taken before unlabelled work.

- **#680**: sim: complete the 288-point reference-input-contract batch grid after the DR-039 pilot
- **#826**: Re-qualify VCO, output, charge-pump and PFD block records under open_pdks f6eeac7 (child of #790)
- **#828**: Re-qualify closed-loop campaign records under open_pdks f6eeac7 (child of #790) *(held)*
- **#1217**: Commit a curated-deck klt lvs report for divider_chain

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#1217**: Commit a curated-deck klt lvs report for divider_chain
- **#1218**: Remove a few remaining never-read definitions and unused imports in layout, sim and signoff scripts
- **#1220**: Share check_riser_columns between cp_dumpbuf and cp_array, and drop the repeated declutter_riser_x tests
- **#1222**: Remove the uncalled crossing_verdict helper in the trim MSB audit and its tests

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

- **#237**: [Epic #542] 3A — gf180-pll maturation + Challenge #5 brief — open PR #981 (held)
- **#826**: Re-qualify VCO, output, charge-pump and PFD block records under open_pdks f6eeac7 (child of #790) — open PR #1074 (held)

## In Progress

Issues currently being built (`loom:building`).

- **#680**: sim: complete the 288-point reference-input-contract batch grid after the DR-039 pilot
- **#1221**: Remove the ngspice version parser left unused after the moscap advisory moved to a capability probe

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#1205**: sim: record the full reference-input-contract batch grid and DR-045 *(held)*
- **#1223**: sim: remove the unused ngspice major-version parser

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

_None._

## Proposed

Issues carrying `loom:curated`.

- **#237**: [Epic #542] 3A — gf180-pll maturation + Challenge #5 brief *(curated)*
- **#395**: Measure post-supply-step re-lock time instead of extrapolating it (DR-011 Decision 4) *(curated)* *(held)*
- **#405**: Run the post-supply-step re-lock campaign and write DR-011 Decision 4's replacement decision record (#395 remainder) *(curated)* *(held)*
- **#499**: sim: the Reference input contract (levels, edge rate, duty) is budget with no measurement and no owner — spec names a closed issue *(curated)* *(held)*
- **#549**: sim: bound the batch-vs-pinned ngspice divergence with a cross-version overlap measurement on a shared operating point *(curated)* *(held)*
- **#680**: sim: complete the 288-point reference-input-contract batch grid after the DR-039 pilot *(curated)*
- **#753**: Loop filter C2 is a MIM option-A device, but the repository's PV flow targets gf180mcuD (MIM option B) *(curated)* *(held)*
- **#826**: Re-qualify VCO, output, charge-pump and PFD block records under open_pdks f6eeac7 (child of #790) *(curated)*
- **#828**: Re-qualify closed-loop campaign records under open_pdks f6eeac7 (child of #790) *(curated)* *(held)*
- **#1217**: Commit a curated-deck klt lvs report for divider_chain *(curated)*

## Proposed (Architect / Hermit)

- **#237**: [Epic #542] 3A — gf180-pll maturation + Challenge #5 brief *(architect)*

## Epics

- **#127**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers)

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 1 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 4 |
| In Progress (`loom:building`) | 2 |
| Held, no other bucket | 12 |
| PRs awaiting review | 2 |
| Approved PRs awaiting merge | 0 |
| Curated | 10 |
| Architect / Hermit proposals | 1 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
