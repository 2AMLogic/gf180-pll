# gf180-pll

An integer-N, ring-oscillator phase-locked loop for the
[GlobalFoundries 180 nm MCU open PDK](https://github.com/google/gf180mcu-pdk)
(`gf180mcuD`), designed entirely in the open-source analog flow: **xschem** for
schematic capture, **ngspice** for simulation, and
[klayout-tools](https://github.com/2AMLogic/klayout-tools) for layout work.

This block is built by AI agents. Not "AI-assisted" — agents do the schematic
capture, write the testbenches, run the PVT corner sweeps, argue the design
decisions out in written decision records, and open the pull requests. The
verification evidence in `sim/` is the point of the repository: every claim
this project makes is meant to be backed by a testbench and a recorded corner
sweep, in a format designed so you can check that yourself.

## Status: early. Top-level layout assembled, signoff incomplete, pre-silicon.

Being honest about where this actually is. Every number in this repository is
simulation only; nothing has been fabricated or measured.

| Area | State | Detail |
|---|---|---|
| Spec | Architecture and scope captured as numbered decision records. | [`spec/`](spec/) |
| Schematics | VCO, PFD, charge pump, feedback divider, lock detector, and the shared 3.3 V logic cells. | [`design/`](design/) |
| Verification | **159 evidence records** across 31 verification campaigns, run over the PVT corner matrix; a record that covers a subset says so. `reference-input-closed-loop` has so far run only a single-corner smoke. | [`sim/STATUS.md`](sim/STATUS.md) |
| Closed-loop bring-up | Not done. Single-corner smoke test passes; the full-grid lock-time, output-range and supply-sensitivity campaigns do not yet show sustained lock across PVT. | [`sim/STATUS.md`](sim/STATUS.md) |
| Period jitter | Deterministic component covers 45 of the mandated 45 PVT corners; the random component is bounded, not estimated. | [`sim/STATUS.md`](sim/STATUS.md) |
| Reference spur | Closed-loop record covers 5 of the 45 PVT corners at 150 MHz; the 200 MHz band-top sweep is measured at all 45 corners and **11 miss the −55 dBc line** (worst −49.69 dBc). | [`sim/STATUS.md`](sim/STATUS.md); [`sim/reference-spur-band-top/records/20261122-174251-f9f5a7c.md`](sim/reference-spur-band-top/records/20261122-174251-f9f5a7c.md) |
| Layout | Per-sub-block drawn / DRC-clean / LVS-matched state is the generated table in `layout/STATUS.md`. The assembled `pll_top` GDS (all five blocks, with DR-042's option-B loop filter since 2026-12-27, #753) is committed; the stock variant-D LVS matches on KLayout 0.28.16, the DRC deck aborts on the same pinned engine, and its area is over the ratified row. | [`layout/STATUS.md`](layout/STATUS.md) |
| Silicon | Not started. `measurements/` stays empty until there is any. | [`measurements/`](measurements/) |

The machine verdict of record is `signoff/tier-report.json`, described in
[the evidence ladder section below](#where-this-block-stands-against-the-evidence-ladder).
The per-campaign narrative behind this table (lock-time, output range, supply
sensitivity, period jitter, reference spur, and the layout paragraph) lives in
[`sim/STATUS.md`](sim/STATUS.md) and [`layout/STATUS.md`](layout/STATUS.md).
The record, campaign, period-jitter and layout counts above are checked against
the evidence tree in CI, so they cannot silently go stale.

The maturity ladder being climbed: simulation-complete → layout DRC/LVS-clean
→ shuttle seat → measured silicon over temperature. This is partway up the
first rung: the blocks and top level are drawn; top-level signoff and
post-layout verification remain incomplete.

## Repository layout

```
spec/          specification + numbered decision records (DR-NNN)
design/        xschem schematics/symbols + the SPICE netlist exporter
sim/           testbenches, the PVT corner harness, and append-only evidence records
layout/        DRC/LVS flow + the four PLL sub-block layouts drawn against it
signoff/       this block's T1 evidence-tier verdict, machine-graded and CI-checked
measurements/  silicon characterization (empty until there is silicon)
```

Start with `spec/decision-records/` for *why the design is what it is*, and
`sim/README.md` for *how results are recorded and how to reproduce them*. An
integrator taking this block — top cell, port list, netlist/GDS paths,
measured area, maturity rung — reads
[`manifests/integrator.json`](manifests/integrator.json); a repo that
declares itself a consumer of this block is tracked in
[`spec/pll.md#consumers`](spec/pll.md#consumers).

## Where this block stands against the evidence ladder

The prose above is the human summary. The **machine verdict of record** is
`signoff/tier-report.json` — every item of klayout-tools'
[T1 evidence checklist](https://github.com/2AMLogic/klayout-tools/blob/main/docs/design-evidence-tiers.md)
rendered `met` or `unmet` with a reason, graded by `klt signoff --manifest`
from the evidence this repo actually cites, and re-checked in CI so it cannot
go stale. Today it reads **8 of 22 rows met** — items 1, 2, 9 and 10, each on
both the `analog` and `digital` partitions, citing the evidence envelopes
committed under `signoff/attest/`.

Read `signoff/README.md` for what that verdict does and does not say — in
particular, three quite different situations all render as `no_evidence`, and
the four items with no `klt` verb behind them (1, 2, 9 and 10) are graded on
an **artifact-anchored** envelope that pins the audited artifact by path and
content hash. This repo cites such envelopes for items 1 and 9 on each
partition and for items 2 and 10 once; item 2's pins the committed `pll_top`
GDS itself — its content hash, the assembly generator and that generator's
geometry digest — so it is a claim about the artifact, not a DRC or LVS
result (those are items 3 and 4, still `unmet`). No hand-maintained met/unmet
checklist is kept anywhere in this repository; if a claim about T1 status
conflicts with that report, the report wins.

## How verification works here

Two rules govern the repository, and most of its structure follows from them:

1. **No claim without a testbench.** A statement about the design is only
   admissible if there is a testbench that produces it, run across the PVT
   corner matrix (temperature, supply, and process corners), with the raw
   per-corner simulator logs committed alongside the summary.
2. **`sim/` is append-only evidence.** A record, once written, is never edited
   or deleted. Re-running — even to correct a mistake — mints a *new* record
   that names the record it supersedes. So the repository keeps its own
   mistakes, in order, with the corrections attached.

Each record pins the PDK version, the ngspice version, the exact DUT netlist
(by SHA-256), the repo commit, and whether the tree was dirty at run time. The
runner is `sim/run_corners.py` (stdlib Python, no virtualenv); `sim/selftest.sh`
is its acceptance test.

## Why this is public

This block is a canary. It exists partly to prove out an agent-driven analog
design flow end to end, and partly as a forcing function on the open-source
tooling: every time the layout tooling is awkward, missing a capability, or the
wrong shape for the job, that friction is filed as an issue against
[klayout-tools](https://github.com/2AMLogic/klayout-tools). Publishing the whole
record — decision records, evidence, dead ends, and the agent-authored pull
requests that produced them — is more useful than publishing a polished result,
so that is what is here.

## Chipalooza

[`docs/chipalooza/challenge-5-proposal.md`](docs/chipalooza/challenge-5-proposal.md)
is this block's proposal document for Open Circuit Design's Chipalooza
Challenge #5 (GF180MCU / Wafer.Space), re-derived from this repository's own
`sim/` evidence. It states plainly where the block does and does not meet the
brief today. The 3.3 V-only design does not yet exercise the Challenge's
5.0 V analog rail. The deterministic period-jitter measurement
covers 45 of the mandated 45 PVT corners at both 150 MHz and 200 MHz.
At 200 MHz, all 45 deterministic readings fall below the 1.0 % RMS target.
The upper bound on random jitter applies at 150 MHz. Layout has reached a
first assembled top level — the per-sub-block drawn, DRC-clean and LVS-matched
state is the generated table in [`layout/STATUS.md`](layout/STATUS.md)
— and the assembled
`pll_top` GDS with the option-B filter (#753) matches the stock variant-D
LVS on KLayout 0.28.16 (2026-12-28). The DRC deck aborts on that engine,
and the assembly measures 0.4078 mm² against the 0.30 mm² row. Top-level
signoff and post-layout re-verification are both still ahead
([`layout/evidence/pll-top-layout/PROOF.md`](layout/evidence/pll-top-layout/PROOF.md)).

## License

[Apache-2.0](LICENSE). Copyright 2026 2AM Logic.
