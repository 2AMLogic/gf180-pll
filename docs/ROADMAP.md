# Roadmap

gf180-pll is an integer-N ring-oscillator PLL for the `gf180mcuD` open PDK, built by agents in the
open flow (xschem, ngspice, klayout-tools) with every claim backed by a committed evidence record.

Status as of 2026-11-13, `main` @ `658a7fdf`. The option-B C2 entries (#753) were
refreshed on 2026-12-19 at `66a41d20`; everything else is as of that pin.

Every `#N` open/closed annotation on this page is as of that pin, not the forge today — re-check
the forge before acting on one. State claims on this page are written one of two ways and no
other: "open as of `<sha>`", or the past tense ("closed on `<date>`", "merged as `<sha>`"). A
bare present-tense live state ("#N is open") is not used here. This page is not graded by
`check-issue-reference-state.sh`; the documents it defers to below are.

This page says what comes next and why. It does not restate status: the machine verdict is
[`signoff/tier-report.json`](../signoff/tier-report.json), the campaign detail is
[`sim/STATUS.md`](../sim/STATUS.md) and the layout detail is
[`layout/STATUS.md`](../layout/STATUS.md). Where this page and those disagree, they win.
`WORK_PLAN.md` is the generated label-state view; the tracker for the gap to T1 is #127.

## Where it stands

- **Spec.** `spec/pll.md` is ratified with amendments; Lock time (row 9) and Lock detector (row 16)
  are carved out and unratified. DR-037 (supply budget), DR-038 (output-band ceiling) and DR-042
  (loop-filter C2 device) are `proposed`, not ratified. DR-042's measured evidence is in its
  2026-12-19 revision, which awaits that approval.
- **Simulation.** 108 evidence records across 27 campaigns (`sim/STATUS.md`). Closed-loop lock is
  not shown across PVT: `lock-time` passes 21/135 cold-start rows, `output-range` 0/45. Period
  jitter: deterministic part at 45/45 corners, random part bounded (DR-032, DR-033). Reference spur:
  5/45 corners at 150 MHz; neither 200 MHz band-top campaign has a measured record.
- **Harness migration.** `loop-dynamics` reproduces its baseline on the batch backend (PR #903,
  pilot GO). `output-range` ran its full 90-row grid there (PR #909): 83/90 measured, NO-GO against
  the proposed tolerances.
- **Layout.** All four sub-blocks are drawn, DRC-clean and LVS-matched on the foundry decks
  (generated table in `layout/STATUS.md`). The assembled `pll_top` GDS is committed with one
  inherited DRC violation (`MIMTM.3` on the loop filter's C2), no top-level LVS, and 0.4078 mm²
  against the ratified 0.30 mm² area row (DR-041 holds the row and records the miss). The
  standalone option-B loop filter is DRC-clean and LVS-matched on the stock variant-D decks since
  `44122d92` (KLayout 0.30.12, accepted off the pin on 2026-12-19); the committed assembly still
  carries the option-A filter.
- **PDK pin.** The repo is on open_pdks `f6eeac7` (#789). The records the reader-facing documents
  cite were measured under the previous pin and are being re-qualified (#790).
- **T1 evidence ladder** (`klt signoff`, klayout-tools 0.9.2): **8 of 22 rows met** — items 1, 2, 9 and
  10 on both partitions.

| T1 item | Verdict | What is missing |
|---|---|---|
| 1 Design sources | met | — |
| 2 Layout | met | envelope pins the committed GDS by content hash plus the assembly generator and its geometry digest; the inherited `MIMTM.3` on C2 and the missing top-level LVS are items 3/4 (#753, #149), and a GDS change re-stales this row until re-attested |
| 3 DRC clean | unmet | block-level clean report; `MIMTM.3` on the committed assembly (the option-B filter is clean standalone since `44122d92`; re-assembly under #753, then #149) |
| 4 LVS clean | unmet | top-level LVS has not run (#149) |
| 5 Corner verification vs ratified spec | unmet | digital partition cites one `klt sim` envelope (divider-ratio-chain f200n33, 45/45, #1083) — row 3 covered at one divisor; still owed: the N=64 retiming margins (`timing_margin_missing`, #1090), the other campaigns' envelopes, and rows 9/16 unratified |
| 6 Monte Carlo evidence | unmet (digital: N/A) | see `signoff/README.md`, "Item 6" — `klt yield` envelopes derived and cited from both MC campaigns (#1081, `signoff/yield/`); analog `unmet` / `undersized_sample` (n < 183/corner on the four budget terms — #1092 owns the draw-count raise; the VCO coverage citation grades `met`), digital `not_applicable` granted |
| 7 Post-layout verification | unmet | needs a clean block layout to extract (#18) |
| 8 Characterization report | unmet | `sim/CHARACTERIZATION.md` exists but is uncited (#843) |
| 9 Testbenches shipped | met | — |
| 10 Repo hygiene | met | — |
| 11 Power delivery | unmet | `klt erc` on `pll_top` is clean; the paired block-level `klt lvs` envelope does not exist |

## Now

1. **Option-B C2: DR-042 before the operator (#753).** The measurement campaign ordered by
   the ruling on #753 is complete. Stock variant-D DRC and LVS of the option-B loop filter,
   with the opened-link control, merged as `44122d92` on 2026-12-03 (PR #1157, under
   `layout/evidence/loop-filter-optionB-variantD/`); the nine-point option-B-versus-option-A
   passive comparison and the 99-job loop-dynamics grid, both on a clean tree, merged as
   `0d863bfe` on 2026-12-04 (PR #1170), all 140 cells inside DR-042's predeclared tolerances.
   The operator's ruling of 2026-12-19 accepted the off-pin (KLayout 0.30.12)
   physical-verification run as recorded and returned DR-042 for ratification; its
   2026-12-19 revision carries the evidence. *Done when* the operator approves that record
   under the two-key ceremony in `spec/README.md`. Open after it: re-assembling `pll_top`
   with this filter (the committed assembly still carries the option-A filter and its
   `MIMTM.3`) and post-layout equivalence.
2. **Re-qualify the remaining record groups under `f6eeac7` (#826, #827, #828).** This item began
   as the device-characterization group (#825), which closed completed on 2026-11-14; what is
   live is the rest of #790's children — the VCO/output/charge-pump/PFD records (#826) first.
   *Done when* every cited record has a successor record naming what it supersedes, with an
   old-versus-new delta table.
3. **Correct the "no `klt drc` / `klt lvs` envelope exists" statements.** `signoff/README.md` and
   `layout/README.md` predate the envelopes committed under
   `layout/evidence/vco-layout/klt-curated-836*/` and
   `layout/evidence/pll-top-layout/klt-curated-836/`. *Done when* both files describe what is
   committed and why it is still uncited (#929).
4. **`klt lvs` envelope for `lock_detector`.** Only `vco_block` has one (`klt-curated-836-recheck/`,
   `status: match`). *Done when* a request, report and `RECORD.md` are committed under
   `layout/evidence/lock-detector-layout/`, whatever the verdict, with any tool gap filed on
   klayout-tools. No issue yet.

## Next

- **Formal block-level DRC and LVS reports for `pll_top` (#149)** — after #753's remainder:
  DR-042's ratification and re-assembly of `pll_top` with the option-B filter (the committed
  assembly still carries `MIMTM.3`; the option-B filter is clean standalone since `44122d92`).
  Done when both reports are committed and items 3 and 4 can be cited.
- **Post-layout extracted re-run of the verification suite (#18)** — after #149. Done when
  extracted-netlist records sit beside their schematic baselines with deltas stated (item 7).
- **Remaining re-qualification groups (#826, #827, #828)** — in motion as Now item 2; when they
  land, #829 cites the new records and regenerates the sign-off; then #843 cites
  `sim/CHARACTERIZATION.md` for item 8; then #790 and #788 close.
- **`klt lvs` envelopes for `pfd_cp` and `divider_chain`** — after Now 4 shows the recipe carries
  over. With all four, item 11's pairing has its sub-block half. The ERC half of that pairing is
  done since 2026-11-20 (#1082): every cell has an antenna-graded ERC envelope in its dated
  `erc-antenna-20261120/` record (`divider_chain` clean end to end; the `violate` verdicts
  elsewhere are corroborated false positives of the no-diode-credit area model,
  2AMLogic/klayout-tools#6975), and the pinned grader resolves the ERC half of `vco_block`,
  `divider_chain` and `lock_detector` with no reason — what remains for the pairing is the LVS
  envelopes and the citation decision (#149 / #987), plus the measured `supply_not_continuous`
  reasons on `pll_top`/`pfd_cp` (`erc.missing_tie` on the `PSRC` dump-buffer tub; #1085 declared
  their `ties[]` on the klt 0.9.2 box selectors and graded them, closed 2026-11-24 by PR #1095 —
  records in each cell's `erc-ties-20261121/`).
- **`mc-cp-mismatch` harness migration (#879)** — after #878 is closed out.
- **Option-B top-level reassembly and post-layout equivalence (#753 remainder)** — after DR-042
  is ratified. The option-B filter is measured standalone (nine-point passive comparison and
  99-job loop-dynamics grid, PR #1170, merged 2026-12-04); what is left is re-assembling
  `pll_top` with it and the post-layout extracted comparison.
- **200 MHz band-top campaigns (#503, #533)** — after #755 gives matching pilots on both backends.
  Done when each has a 45-point record.
- **Reference input contract (#499)** — after #680.
- **Post-supply-step re-lock campaign (#405, #395)** — after the simulator blocker below.

## Later

- **Sustained lock across PVT.** Is the `lock-time` shortfall a test window that is too short, or
  the loop? Rows 9 and 16 stay unratified until measured. `sim/STATUS.md` also lists measurements
  left unowned when #399, #437 and #540 closed; they need refiling with a scope.
- **Area.** Which levers from `layout/evidence/pll-top-layout/area-feasibility/` are worth drawing
  to move 0.4078 mm² toward the 0.30 mm² row?
- **Lock-detector trim on silicon.** DR-022 finds the trim rule executable only in simulation on
  this die; what observable would make it executable at test?
- **Items 5 and 6 as `klt` envelopes — answered for item 5 (2026-11-21, #1083): migrate.** The
  `f200n33` slice of `divider-ratio-chain` ran through `klt sim --backend batch` (45/45 corners
  PASS, every measurement identical to the committed f6eeac7 record, staged models pinning the
  PDK on the worker) and `klt signoff` grades the citation: item 5's digital reason moved off
  `no_evidence` to `timing_margin_missing` with row 3 covered by derived `spec_row` coverage.
  Migrating campaigns does yield gradeable envelopes; DR-028 quarantine was not needed here
  because the values agree at the record's printed precision (both report ngspice-47; the
  envelope records no binary hash, and the committed request stages no simulator init (DR-040 decision 1 unmet
  here) and no init marker was retained (decision 2 unmet; 2AMLogic/klayout-tools#7368),
  so the comparison is `unattributed` under DR-040 until the request stages the init and
  the runner retains evidence of it). Recommendation: migrate the remaining campaigns to `klt sim` and retire
  `sim/harness/batch.py` once the last grid it owns has a successor envelope — follow-ups:
  #1090 (the rest of `divider-ratio-chain`, including the N=64 retiming margins that clear
  `timing_margin_missing`), #1081 (item 6 `klt yield` sample sets). Upstream gaps that bound
  what the envelopes can say: 2AMLogic/klayout-tools#7006 (row coverage is row-binary — no
  way to declare a slice of a row's sweep), #7007 (`chgtol` cannot live in the request's
  `ngspice_options`); a failing envelope still credits nothing (#6027).
- **5.0 V analog rail.** The Chipalooza proposal records that the design is 3.3 V-only; is a 5.0 V
  variant in scope at all?

## Blocked and waiting

- **Simulator version.** #680, #755 and #405 are parked because the simulator now on the workers and
  the batch image fails at netlist load on this repo's MOS-capacitor instances (recorded on #755 and
  #680). Every grid campaign above waits on a matched simulator pair across both backends.
- **Operator decisions pending:** how #878 closes out given the NO-GO record; where the simulator
  init file is supplied (#755, DR-040); how the two band-top campaigns proceed after their pilots
  disagreed with the local run (#533, #503); the README chart source (#479).
- **Ratification pending:** DR-037, DR-038 and DR-042 are `proposed`; DR-042's evidence revision
  of 2026-12-19 is before the operator.
- **Held:** PR #739 (partial reference-input-contract record), PR #911, #861 (CodeQL flake).

## Not planned

- A hand-maintained T1 checklist: the report is the verdict.
- Relaxing a ratified spec row to make a result pass; a miss is recorded and a decision record is
  written.
- Silicon measurement: `measurements/` stays empty until there is silicon.
