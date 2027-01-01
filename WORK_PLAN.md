# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.
Direction lives in the hand-written roadmap: [docs/ROADMAP.md](docs/ROADMAP.md).

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. The `_Generated:` stamp at the top of the generated region dates the snapshot; `git log -1 -- WORK_PLAN.md` finds the merge that wrote it.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2027-01-01T03:04:13Z (snapshot; compare against live labels)_
## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#753**: Loop filter C2 is a MIM option-A device, but the repository's PV flow targets gf180mcuD (MIM option B) *(held)*

## Important

`loom:important`; taken before unlabelled work.

- **#149**: Layout: commit formal DRC-clean and LVS-clean reports for the PLL-block GDS *(held)*
- **#828**: Re-qualify closed-loop campaign records under open_pdks f6eeac7 (child of #790) *(held)*
- **#829**: Cite re-qualified records in docs, regenerate sign-off, settle layout evidence under open_pdks f6eeac7 (child of #790) *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

- **#237**: [Epic #542] 3A — gf180-pll maturation + Challenge #5 brief — open PR #981 (held)

## In Progress

Issues currently being built (`loom:building`).

- **#1260**: Reference-input contract: measure the two fs/125 C/3.30 V points with no third UP crossing — PR #1261 (held)

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#1261**: Explain the missing UP crossings in the reference-input grid *(held)*

## Proposed

Issues carrying `loom:curated`.

- **#237**: [Epic #542] 3A — gf180-pll maturation + Challenge #5 brief *(curated)*
- **#395**: Measure post-supply-step re-lock time instead of extrapolating it (DR-011 Decision 4) *(curated)* *(held)*
- **#405**: Run the post-supply-step re-lock campaign and write DR-011 Decision 4's replacement decision record (#395 remainder) *(curated)* *(held)*
- **#499**: sim: the Reference input contract (levels, edge rate, duty) is budget with no measurement and no owner — spec names a closed issue *(curated)*
- **#549**: sim: bound the batch-vs-pinned ngspice divergence with a cross-version overlap measurement on a shared operating point *(curated)*
- **#753**: Loop filter C2 is a MIM option-A device, but the repository's PV flow targets gf180mcuD (MIM option B) *(curated)* *(held)*
- **#828**: Re-qualify closed-loop campaign records under open_pdks f6eeac7 (child of #790) *(curated)* *(held)*
- **#1255**: design: reference spur misses the <= -55 dBc limit at 200 MHz (worst -49.69 dBc, 11 of 45 corners) *(curated)* *(held)*

- **#1260**: Reference-input contract: measure the two fs/125 C/3.30 V points with no third UP crossing *(curated)*

## Proposed (Architect / Hermit)

- **#237**: [Epic #542] 3A — gf180-pll maturation + Challenge #5 brief *(architect)*
- **#1257**: Remove remaining unused imports, dead locals and three never-read definitions *(hermit)*

- **#1259**: Share result storage and callback dispatch for replayed and fresh run_grid points *(hermit)*

## Epics

- **#127**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers)

PR #1205 recorded 286 measurements across 288 reference-input points. #680 closed. #1260 tracks the two missing UP crossings and #499 owns the contract decision. #1255 tracks the reference spur miss and #1256 tracks lock verification.

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 1 |
| Important | 3 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 1 |
| Held, no other bucket | 10 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 1 |
| Curated | 9 |
| Architect / Hermit proposals | 3 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
