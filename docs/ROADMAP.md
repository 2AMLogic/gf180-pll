# Roadmap

gf180-pll is an integer-N ring-oscillator PLL for the `gf180mcuD` open PDK, built by agents in the
open flow (xschem, ngspice, klayout-tools) with every claim backed by a committed evidence record.
It is a canary: its second job is to file every tooling gap it hits against klayout-tools
([`README.md`](../README.md), "Why this is public"). The deliverable it is driving toward is T1
(sim-validated) on the klayout-tools design-evidence ladder, meaning every applicable T1 row of
[`signoff/tier-report.json`](../signoff/tier-report.json) graded `met` (tracker #127). Of the 22
T1 rows today, 8 are `met`, 13 are `unmet` and one is `not_applicable`: digital item 6, exempt
because none of that partition's ratified spec rows is statistical
([`signoff/README.md`](../signoff/README.md), "Item 6 today"). The report's three other rows, one
each for T2 to T4, are later rungs and not part of this goal. T1 is on the way up the README's
ladder: simulation-complete, then layout DRC/LVS-clean, then a shuttle seat, then measured silicon.

Status as of 2026-12-21, `main` @ `82990262`.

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
  are carved out and unratified. By their `Status` lines, 37 of the 44 decision records are
  `proposed`, not ratified; DR-042 (loop-filter C2 device) was ratified on 2026-12-24 (PR #1201,
  merged as `dce6541f`). This page names six of the most recent still `proposed`, a selection and
  not the full list: DR-037 (supply budget), DR-038 (output-band ceiling), DR-040 (simulator init
  file), DR-041 (area row held, miss recorded), DR-043 (LVS `--combine`) and DR-044
  (reference-spur bound held, 200 MHz miss recorded). DR-039 and the 30 older `proposed` records
  wait on ratification too.
- **Simulation.** 144 evidence records across 29 campaigns (`sim/STATUS.md`). Closed-loop lock is
  not shown across PVT: `lock-time` passes 21/135 cold-start rows, `output-range` 0/45. Period
  jitter: deterministic part inside the 1.0 % line at 45/45 corners at both 150 MHz and 200 MHz,
  random part bounded (DR-032, DR-033). Reference spur at the 200 MHz binding point: all 45 points
  measured, 34 pass and 11 miss −55 dBc (#533 closed on 2026-11-23; DR-044).
- **Harness migration.** `loop-dynamics`, `lock-time` (PR #1118) and `supply-sensitivity`
  (PR #1204) run from batch manifests. `output-range` ran its full 90-row grid there: 83/90
  measured, NO-GO against the proposed tolerances (#878 closed on 2026-12-06).
- **Layout.** All four sub-blocks are drawn, DRC-clean and LVS-matched on the foundry decks
  (generated table in `layout/STATUS.md`). The assembled `pll_top` GDS is committed —
  since 2026-12-27 with the option-B loop filter (#753) — and on the stock variant-D decks
  it is LVS-matched against a composed flat reference on the pinned KLayout 0.28.16
  (2026-12-28). The DRC deck aborts on that engine in deep and flat mode
  ([`PROOF.md`](../layout/evidence/pll-top-layout/optionB-20261227/PROOF.md)). It measures
  0.4078 mm² against the ratified 0.30 mm² area row (DR-041).
- **PDK pin.** The repo is on open_pdks `f6eeac7` (#789). Re-qualifying the cited records (#790)
  is done for device characterization (#825) and lock-detector/divider (#827); the ledgers
  `sim/REPIN-DELTAS-f6eeac7-*.md` list what is still owed under #826 and #828.
- **T1 evidence ladder** (`klt signoff`, klayout-tools 0.9.2): **8 of 22 rows met** — items 1, 2,
  9 and 10 on both partitions. Of the other 14, 13 are unmet and one (digital item 6) is
  `not_applicable`.

| T1 item | Verdict | What is missing |
|---|---|---|
| 1 Design sources | met | — |
| 2 Layout | met | pins the committed GDS by content hash; a GDS change (the option-B reassembly) re-stales this row until re-attested |
| 3 DRC clean | unmet | a completed clean `pll_top` run on the pinned foundry deck and engine; the pinned DRC run aborts (#149, #753) |
| 4 LVS clean | unmet | block-level evidence envelope and citation; the option-B `pll_top` matches on the pinned engine (#987, #149, #753) |
| 5 Corner verification vs ratified spec | unmet | digital: `partial_coverage` — three cited `klt sim` artifacts grade met (#1083, #1090); the lock-detector row is unratified. Analog: `no_evidence`, no campaign cited as a `klt sim` envelope |
| 6 Monte Carlo evidence | unmet (digital: N/A) | analog `undersized_sample`: n < 183 per corner on the four budget terms (#1092) |
| 7 Post-layout verification | unmet | needs a clean block layout to extract (#18) |
| 8 Characterization report | unmet | `sim/CHARACTERIZATION.md` exists but is uncited (#843, after #829) |
| 9 Testbenches shipped | met | — |
| 10 Repo hygiene | met | — |
| 11 Power delivery | unmet | ERC envelopes exist for every cell (#1082, #1085); `klt lvs` envelopes exist for `vco_block`, `lock_detector` (#930), `pfd_cp` (#945) and `divider_chain` (#1217), none for `pll_top`; nothing is cited |

## Now

1. **Close out the option-B C2 (#753).** Stage one (stock variant-D DRC and LVS with the
   opened-link control) and stage two (the `devchar-passives` comparison and the `loop-dynamics`
   grid, all 140 cells inside DR-042 Decision 3.2) are recorded on `main`. The operator's ruling
   of 2026-12-19 accepted the off-pin (KLayout 0.30.12) physical-verification run as recorded and
   returned DR-042 for ratification; DR-042 was ratified on 2026-12-24 by the two reviewer keys
   (PR #1201, merged as `dce6541f`, with no operator sign-off). Ratification decided the device
   and is not signoff: post-layout equivalence is unmeasured, and the Decision 4
   block-level verdicts were recorded off the pin. The option-B `pll_top` was
   reassembled on 2026-12-27 (#753, under the operator's 2026-12-24 ruling).
   The 2026-12-28 rerun on KLayout 0.28.16 gives an LVS match and two DRC
   tool errors. What is left is DRC closure and the formal evidence citations
   (#149, #987), and post-layout equivalence (#18), which needs its own scoped authorization
   with a cost cap, as the 2026-12-24 ruling says.
   *Done when* the formal DRC and LVS reports are committed and post-layout equivalence is
   recorded. Everything in layout signoff waits on that authorization.
2. **Finish re-qualification under `f6eeac7` (#826, #828).** Owed per the ledgers: under #826 the
   six `vco-tuning-range` Monte Carlo records and the three `mc-cp-mismatch` records (PR #1074,
   open as of `82990262`); under #828 `supply-sensitivity` (PR #1207, open as of `82990262`,
   with its verdict movements filed as #1206) and the 270-point `lock-time` grid. *Done when*
   every cited record has a successor record naming what it supersedes, with an old-versus-new
   delta table.
3. **Reference input contract (#499).** PR #1205 merged as `8d0b3690` with 286 of 288
   delays measured. Of the 44 corners that pass the shift reduction, seven miss the
   `d_ref ≥ 0` guard. The operator accepted the two missing delays as a disclosed miss
   and closed #680 on 2026-12-31. The first grid submission launched 18 jobs before the
   pilot and 15 of those points were reused. The ruling calls for the pilot first on future
   runs. DR-045 Decision 7 explains the startup behavior at the two missing points (#1260).
   #499 owns the closed-loop lock and phase decision under legal reference drives.
   `sim/reference-input-closed-loop` (DR-046 Amendment A1, proposed) has measured 35 of its
   78 cold-start points. **None locks within 100 µs, including the ideal-drive control at
   all 13 corners**, so no settled phase shift can be read and the miss is not
   attributable to the waveform. Still owed: 5 `wedge`, 12 `wlevel`, 13 `wd30`, 13 `wd70`, then the three
   open-loop checks. Whether to address cold-start acquisition at 25 MHz / N = 4 is a
   separate scope decision.
4. **Stop label adds re-running CI (#1015).** PR #1033 was open and held as of `82990262`.

## Next

- **Cite the re-qualified records (#829), then item 8 (#843), then close #790 and #788** — after
  Now 2.
- **Formal DRC and LVS for the reassembled option-B `pll_top` (#149, #987)** —
  the 2026-12-28 pinned-engine LVS matches. The stock DRC deck aborts on the pinned engine;
  compatibility must be resolved before claiming DRC closure. PR #981 holds the first
  top-level LVS run (a mismatch, fully decomposed); #987 is its successor run on the
  `f6eeac7` invocation. Done when both items 3 and 4 can be cited.
- **Post-layout extracted re-run of the verification suite (#18)** — after #149. Done when
  extracted-netlist records sit beside their schematic baselines with deltas stated (item 7).
- **Item 11 pairing.** The block-level
  `pll_top` envelope (#149 / #987), then the citation decision.
- **Item 6 sample size (#1092)** — raise the per-corner draw count to at least 183 on the four
  budget terms, on the record PR #1074 lands.
- **Supply-sensitivity movements under the new pin (#1206)** — two 3.63 V cells cross the
  static-phase bound and the lock flag moves at six cells; no limit is changed. Needs a
  disposition once PR #1207 lands.
- **Post-supply-step re-lock campaign (#405, #395)** — instrumentation is on `main` and the batch
  profile that lets it run on the fleet is too (`prof=rlk` of
  `sim/supply-sensitivity/testbench-dyn`, #1265); the attended run and DR-011 Decision 4's
  replacement record are owed.

## Later

- **Sustained lock across PVT.** Is the `lock-time` shortfall a test window that is too short, or
  the loop? Rows 9 and 16 stay unratified until measured. `sim/STATUS.md` also lists measurements
  left unowned when #399, #437 and #540 closed; they need refiling with a scope.
- **Reference spur at 200 MHz.** DR-044 proposes holding the −55 dBc bound and recording the miss.
  All 45 corners were measured and 11 of them are limit violations, not unmeasured points;
  `sim/STATUS.md` names the disposition of those 11 misses as the open item.
- **Area.** DR-041 holds the 0.30 mm² row, records 0.4078 mm² as unmet and authorized a bounded
  feasibility study (Decision 3), not a layout change. The study ran (#792 closed on
  2026-10-16): neither lever it tested, nor the two combined, reaches the row, and its best
  assembled result is 0.3513 mm², 17.1 % over
  ([`PROOF.md`](../layout/evidence/pll-top-layout/area-feasibility/PROOF.md)). It leaves two
  routes it did not take: a re-floorplan outside those levers, or the separate decision record
  DR-041 Decision 4 requires for any upward amendment. Either one needs a new authorization.
- **Lock-detector trim on silicon.** DR-022 finds the trim rule executable only in simulation on
  this die; what observable would make it executable at test?
- **Remaining campaigns as `klt sim` envelopes.** Item 5's pilot answered "migrate" (#1083,
  #1090): migrated campaigns yield gradeable envelopes. The analog partition's campaigns are
  still in the repository's own record format, and `sim/harness/batch.py` retires once the last
  grid it owns has a successor envelope. Upstream gaps that bound what an envelope can say:
  2AMLogic/klayout-tools#7006, #7007, #7368.
- **5.0 V analog rail.** The Chipalooza proposal records that the design is 3.3 V-only (#237).

## Blocked and waiting

- **Ratification pending (operator, two-key process in `spec/README.md`):** 37 of the 44
  decision records are `proposed`; DR-042 left the list when PR #1201 merged as `dce6541f` on
  2026-12-24. The six named under "Where it stands" (DR-037, DR-038, DR-040, DR-041, DR-043 and
  DR-044) are a selection, not the full list. #986, open as of `82990262`, is the reminder to
  refresh DR-038's evidence transcript in its ratification commit.
- **`mc-cp-mismatch` harness migration (#879):** deferred behind the seeded-validation gate,
  which `output-range`'s NO-GO record did not clear (decision recorded on #879 on 2026-12-09,
  reversible by the operator).
- **Batch-versus-pinned simulator divergence (#549):** parked `loom:blocked` as of `82990262`;
  the park reason is on the issue.
- **Held pull requests, open as of `82990262`:** #1205 and #1074 (operator disposition), #1207
  (changes requested), #981 (changes requested; top-level LVS), #1033 (merge-risk hold, listed
  in #270). #1201 (DR-042 ratification) left the list: it merged as `dce6541f` on 2026-12-24.

## Not planned

- A hand-maintained T1 checklist: the report is the verdict.
- Relaxing a ratified spec row to make a result pass; a miss is recorded and a decision record is
  written.
- Silicon measurement: `measurements/` stays empty until there is silicon.

## Open direction questions

1. The option-B `pll_top` reassembly and pinned DRC/LVS attempts are recorded under #753.
   How should the pinned-engine DRC incompatibility be resolved (#149), and when is the
   post-layout re-run (#18) authorized?
2. Closed-loop lock is not shown across PVT (`lock-time` 21/135 cold-start rows, `output-range`
   0/45) and no open issue owns the measurements left behind when #399, #437 and #540 closed.
   Should they be refiled, with what scope, and before or after layout signoff?
3. Eleven of 45 corners miss the −55 dBc reference-spur line at 200 MHz. After DR-044 records the
   miss, is the follow-up a design change, a change to the ratified band, or neither for v1?
4. The assembled block measures 0.4078 mm² against the 0.30 mm² row. DR-041 authorized a bounded
   feasibility study, not a layout change; that study (#792 closed on 2026-10-16) found that
   neither tested lever, nor the two combined, reaches 0.30 mm². Is new layout work on area
   authorized (the re-floorplan the study did not evaluate), and if so before or after the
   option-B reassembly?
5. Is a 5.0 V analog-rail variant in scope at all, or does the block stay 3.3 V-only against the
   Challenge #5 brief (#237)?
