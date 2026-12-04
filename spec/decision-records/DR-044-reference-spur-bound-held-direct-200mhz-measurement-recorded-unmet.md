# DR-044: Hold the −55 dBc reference-spur bound and record a provisional FAIL at 200 MHz

- **Status**: proposed — ratified only by operator approval of the PR that
  carries it (the two-key ceremony in `spec/README.md`).
- **Date**: 2026-11-19; revised 2026-11-30 after the direct 200 MHz
  measurement (record `20261122-174251-f9f5a7c`, committed 2026-11-22) and
  the closure of #533 (2026-11-23) superseded the projection this record
  was first written around. Revised 2026-12-03 to distinguish the scored
  result from its cross-checks and compare it with the systematic charge budget.
- **Decided by**: the disposition this record drafts (hold the bound, record
  the miss and compare the local control with the batch result) was selected in
  an attended session on #1061 on 2026-11-18; that selection was not an
  operator ruling. This record was drafted by a Builder agent, issue #1061.
  Ratification stays with the operator's approval of the PR that carries it.
- **Evidence consumed**:
  `sim/reference-spur/records/20261118-212630-1649033.md` (batch, ngspice-47,
  open_pdks `f6eeac7`, minted by merged PR #1062, `Supersedes:
  20260816-132150-5f405e7`);
  `sim/reference-spur/records/20260816-132150-5f405e7.md` (local, ngspice-46,
  open_pdks `c6d73a3`, dirty tree); and the same-deck, same-PDK overlap
  reported at `typical_27c_3.30v_vs1p795` in
  [`sim/REPIN-DELTAS-f6eeac7-closed-loop.md`](../../sim/REPIN-DELTAS-f6eeac7-closed-loop.md)
  § "Overlap point" (local ngspice-46 control, `--no-write`, not minted);
  and, added at the 2026-11-30 revision,
  `sim/reference-spur-band-top/records/20261122-174251-f9f5a7c.md` (batch,
  ngspice-47, open_pdks `f6eeac7`, 45 of 45 points at the binding 200 MHz).

## Context

### Direct 200 MHz measurement

This record was first drafted when the only 200 MHz figures were the 150 MHz
spur scaled by +2.50 dB. The mandated 45-point campaign has since run
directly at 200 MHz with device mismatch off, a 25 MHz reference, N = 8
and charge-pump trim 00. On batch ngspice-47 / open_pdks `f6eeac7`, the
pre-registered score is the larger of the two reference-offset sidebands in
the last spectral window. A value greater than −55 dBc misses the bound.
The table applies that threshold to each reduction in the
[45-point record](../../sim/reference-spur-band-top/records/20261122-174251-f9f5a7c.md)
using the full-precision columns from its
[per-corner CSV](../../sim/reference-spur-band-top/corners/20261122-174251-f9f5a7c/raw_measures.csv).

| 200 MHz reduction | Pass | Miss |
|---|---:|---:|
| Last-window DFT (`spur_dbc`, scored) | 34 | 11 |
| First-window DFT (`spur_dbc_first`) | 35 | 10 |
| Zero-drift fit (`spur_dbc_fit`) | 39 | 6 |
| Edge-based time-interval error (`spur_tie_dbc`) | 27 | 18 |

Three points miss on **all four** reductions. At the worst scored point,
`sf_-40c_3.30v_b7vs1p525`, the last window reads −49.6926 dBc, the first
−47.4152, the fit −51.9110 and the TIE −46.4891. The other two are
`fs_27c_3.30v_b6vs2p374` and `sf_125c_3.30v_b6vs2p150`. Thus each
reduction finds the bound unmet on this run, while the count and membership
depend on the method. The worst TIE spur is −46.06 dBc at a different
point, `ff_-40c_2.97v_b6vs2p427`. Nine points change sides between the
first and last windows. The mean absolute first-to-last spread is 4.95 dB (maximum 20.78).
The absolute last-window to TIE difference averages 6.35 dB (median 5.12,
maximum 17.48). Median `spur_fit_r2` is 0.094, with 36 of 45 below 0.3,
so the linear zero-drift fit gives limited evidence for a settled value.

At nominal (`typical_27c_3.30v_b6vs2p417`), −54.9998 dBc misses by
0.0002 dB on the scored window. The first window reads −63.128 dBc. The
[reducer](../../sim/reference-spur/testbench/derive.py) calls `analyse_window`
on both intervals, so their 8.13 dB difference measures sensitivity to the
choice of time window. Its physical cause remains unresolved. The zero-drift
fit (−56.4599 dBc, `spur_fit_r2` = 0.0713) and edge TIE (−55.6113 dBc)
are separate estimators. The first window and both estimators pass.

On a synthetic unmodulated 150 MHz carrier, the shared reducer returns
−84.39 dBc. Its known-answer tests also recover injected sidebands from
−65 to −45 dBc to within 1 dB at the tested levels. The 200 MHz closed-loop
campaign has no independent null measurement of its floor.
[Reducer tests](../../sim/tests/test_reference_spur_derive.py)

### Comparison with the 150 MHz projection

The direct run supersedes the +2.50 dB projection. The table pairs the
[150 MHz batch run](../../sim/reference-spur/corners/20261118-212630-1649033/raw_measures.csv)
and the [200 MHz run](../../sim/reference-spur-band-top/corners/20261122-174251-f9f5a7c/raw_measures.csv)
by process, temperature and supply. Error is the direct last-window DFT
minus the projected last-window DFT, calculated before rounding. The last
column compares the independently measured edge-based TIE amplitude.

| Shared corner | Projected (dBc) | Direct (dBc) | Error (dB) | `tie_pk_ps`, 150 → 200 MHz (ps) |
|---|---:|---:|---:|---:|
| `typical` / 27 °C / 3.30 V | −53.45 | −54.9998 | −1.55 | 4.264 → 2.638 |
| `sf` / −40 °C / 2.97 V | −65.69 | −64.77 | +0.92 | 2.374 → 2.047 |
| `ff` / −40 °C / 3.63 V | −58.42 | −53.51 | +4.90 | 2.989 → 2.613 |
| `fs` / 125 °C / 3.63 V | −61.43 | −58.47 | +2.96 | 2.016 → 1.047 |
| `ss` / 125 °C / 2.97 V | −67.91 | −64.33 | +3.57 | 1.586 → 0.217 |

The projection is optimistic at four of five corners on the scored DFT and
pessimistic at nominal. That pattern depends on the observable. The edge
TIE amplitude falls at all five corners. Applying the same +2.50 dB scaling
to the 150 MHz TIE spur overpredicts the 200 MHz TIE spur at **all five**.
At `ff`, for example, the 200 MHz first window (−57.59 dBc), fit (−56.99)
and TIE (−55.70) all pass. Relative to the published −58.42 dBc projection,
they differ by +0.83 to +2.72 dB, compared with +4.90 dB on the scored DFT.

The frequency scaling assumes constant TIE. The two runs show how far the
measured TIE changes at their actual operating points. They cannot isolate
frequency as its cause. The 150 MHz deck uses band 6 throughout, while at
200 MHz the selection rule calls for band 6 at 34 points and band 7 at 11.
At `ff`, the control point moves from 2.430 V on band 6 to 1.886 V on band
7. At the 45 selected 200 MHz operating points, local `Kvco` ranges from
74.7 to 117.0 MHz/V. That gives `Kvco/f_out` of 0.37 to 0.59 per volt
(3.9 dB across this grid). The full-band characterization spans 0.31 to
0.84 per volt across bands and corners (`spec/pll.md:2003`).
The projection does not reliably predict the scored spur at these corners.
The separate contributions of tuning, gain, residual drift and frequency
remain unresolved.

### Historical 150 MHz results and control

The `f6eeac7` re-qualification of `sim/reference-spur` (#828, PR #1062)
changed three projected verdicts. Each run measured 150 MHz. Its
`spur_dbc_200m` column adds `20·log10(200/150)` = +2.50 dB to its
last-window measurement under the constant-TIE assumption.

| corner | predecessor (old) | re-run (new) | projected verdict |
|---|---:|---:|---|
| `typical_27c_3.30v_vs1p795` | −55.87 | **−53.45** | **PASS → FAIL** |
| `ff_-40c_3.63v_vs2p430` | −54.88 | −58.42 | FAIL → PASS |
| `sf_-40c_2.97v_vs1p677` | −54.51 | −65.69 | FAIL → PASS |

At the measured 150 MHz **all five corners pass on the batch run** (worst
−55.95 dBc, `typical`, 0.95 dB of margin; the predecessor's own worst was
−57.01). The worst scaled point moves −54.51 → −53.45, i.e. 1.06 dB worse,
and from a cold corner to the nominal one. The projected nominal miss is
1.55 dB, the +2.50 dB scaling less the 0.95 dB measured margin.

The predecessor ran locally on macOS/arm64 with ngspice-46 from a dirty
tree. The re-pin ran on Linux with batch ngspice-47 from a clean tree.
For the nominal corner, the
[published overlap table](../../sim/REPIN-DELTAS-f6eeac7-closed-loop.md#overlap-point-ngspice-46-under-f6eeac7-one-corner)
also gives a local ngspice-46 control run on the re-pinned deck and PDK.

| `typical_27c_3.30v_vs1p795` | measured at 150 MHz | scaled to 200 MHz |
|---|---:|---:|
| predecessor, ngspice-46, `c6d73a3` | −58.36 | −55.87 (pass) |
| local control, ngspice-46, `f6eeac7` | −62.01 | −59.51 (pass) |
| batch record, ngspice-47, `f6eeac7` | −55.95 | −53.45 (fail) |

From predecessor to local control, the scored spur fell **3.65 dB**
(−58.36 → −62.01 dBc) with the simulator version held at ngspice-46.
Along with the PDK change (`c6d73a3` → `f6eeac7`), C2 moved from M2/M3
to M4/M5 and the lock detector gained four trim inputs. The shift spans
those changes together. [Predecessor netlist](../../sim/reference-spur/netlist-snapshots/20260816-132150-5f405e7.spice)
and [re-pinned netlist](../../sim/reference-spur/netlist-snapshots/20261118-212630-1649033.spice)

From local control to batch, the overlap table reports **6.06 dB** on
the same deck and `f6eeac7` PDK (−62.01 → −55.95 dBc). This
simulator-associated difference moves the nominal projection from pass to
fail. The local ngspice-46 run (`--backend local --no-write`) produced
no frozen record for independent verification of its deck, PDK, init
file or solver. The comparison with the batch ngspice-47 fleet image
covers this one corner. The contributions of solver, simulator build and
execution backend remain unresolved.

That 6.06 dB is not uniform across the columns the record reports. From the
same overlap table and the batch record's `spur_by_corner`:

| `typical_27c_3.30v_vs1p795` | local ngspice-46, `f6eeac7` | batch ngspice-47, `f6eeac7` | gap |
|---|---:|---:|---:|
| `spur_dbc` (last window; the scored column) | −62.01 | −55.95 | **6.06 dB** |
| `spur_dbc_zero_drift_fit` | −57.65 | −56.26 | **1.39 dB** |
| `spur_tie_dbc` | −58.12 | −53.94 | 4.18 dB |
| `tie_pk_ps` | 2.634 | 4.264 | — |

At the batch nominal point the first window reads −52.14 dBc and the last
−55.95 dBc. That 3.81 dB within-run spread exceeds the historical 1.55 dB
projected miss. The zero-drift fit has `fit_r2` = 0.122, so the linear
model fits these windows poorly. These observations establish window
sensitivity and leave the contribution of settling to the 6.06 dB gap open.

Three limits on the attribution apply.

- **The solver is not controlled.** The batch record names `Active solver:
  SPARSE 1.3`. The local control ran with `--no-write`, minted no record and
  so carries no active-solver line; its solver is not recorded, and solver is
  an unexcluded variable alongside simulator version and execution backend.
  [DR-040](DR-040-simulator-init-file-is-repository-staged-per-job-on-both-backends.md)
  measured 204 of 414 initial-solution node values differing between SPARSE
  1.3 and KLU on this deck.
- **DR-040 Decision 6 compared backends at a different corner.** The
  local and batch backends agreed exactly at `ff`/−40 °C/3.63 V when both
  ran the same `ngspice-47p1` build. That result leaves the cause of the
  nominal-corner difference between the two builds unresolved.
- **DR-040 requires a controlled comparison before treating any −55 dBc
  verdict from ngspice-47 as settled.** At the 200 MHz pilot point (`ff`,
  −40 °C, 3.63 V), the older ngspice-46 / `c6d73a35…` pair read −61.7103 dBc
  and ngspice-47p1 / `f6eeac7d…` read −53.513 dBc on the same deck in the
  same DC state. The observed 8.20 dB shift crosses the line at that point.
  Its sign and size at the other 44 points are unknown. The
  [pilot addendum](../../sim/BATCH-LOCAL-EQUIVALENCE-PILOT-2026-11-14.md)
  records that the fleet no longer had the older binary to run the controlled
  pair. The comparison remains owed. Only the pilot corner has a measured
  cross-version difference at 200 MHz. The 0.0002 to 5.31 dB scored
  misses are therefore provisional on this toolchain. The measured signed
  residual drift (−1.42 to +3.31 fC over the grid) can add to or partially
  cancel the systematic charge asymmetry, so the measurement uncertainty
  can run in either direction.

### What the mismatch-off run implies for the charge budget

[DR-024 Decision 4](DR-024-reference-spur-binding-point-owner-and-mismatch-relation.md)
uses the systematic term of the
[DR-018 charge model](DR-018-cp-term1-mismatch-budget-derived-from-the-spur-line.md)
as a benchmark for a mismatch-off run. At `fs`/125 °C/3.63 V, the
[pump measurements](../../sim/cp-compliance/corners/20260802-061841-c24ee3a/cp_switch.csv)
give 3.6784 fC per event at 0.9 V and trim 10. The model combines that
charge with a minimum C2 of 1.814 pF and a ripple-to-TIE conversion of
0.669 ps per 1.825 mV. This gives −66.6 dBc at 200 MHz, 11.6 dB below
the limit under those assumptions.

At the same process, temperature and supply, the closed-loop campaign
uses typical passives and trim 00, releases at 2.415 V on band 6 and
scores −58.47 dBc. That score is 8.1 dB above the model benchmark. The
grid worst at `sf`/−40 °C/3.30 V is 16.9 dB above the same benchmark.
A prediction at either operating point would require its own pump charge
and ripple-to-phase gain. The two gaps alone cannot identify a missing
physical contribution. Against the ratified −55 dBc limit, the worst
scored measurement is 5.31 dB over.

For scale, DR-018's linear charge-to-sideband convention puts 14.00536 fC
at −55 dBc. On that scale −49.6926 dBc corresponds to 25.8 fC
(`14.00536 × 10^(5.3074/20)`). Adding DR-018's historical 4.25 and 3.73 fC
terms linearly would give about −47.35 dBc (7.65 dB over the bound).
[DR-034](DR-034-reference-spur-charge-stack-repriced-at-the-widened-corner-axis.md)
repriced the statistical residual to 5.56626 fC. Its published full-stack
model leaves 0.67 dB of margin with 3.68 fC of systematic charge. Substituting
the 25.8 fC equivalent gives about −47.02 dBc. These estimates assume linear
addition of the charge amplitudes, as in the derivation.
The closed-loop run leaves the relative phases of the spur contributions
unknown. The combined statistical spur remains unmeasured.

## Decision

1. **Hold the Reference spur limit at ≤ −55 dBc.** The worst scored
   measurement exceeds it by 5.31 dB. On DR-018's model assumptions, the
   `fs` score and the grid worst sit 8.1 and 16.9 dB above the −66.6 dBc
   benchmark. Neither gap establishes the physical cause or the remaining
   margin for mismatch.
2. **Record a provisional FAIL at the binding 200 MHz.** With mismatch off,
   a 25 MHz reference, N = 8 and pump trim 00, the pre-registered last-window
   DFT in `20261122-174251-f9f5a7c` gives 34 passes and 11 misses, worst
   −49.69 dBc. The first window, zero-drift fit and edge TIE give 10, 6
   and 18 misses respectively. Three points miss on all four reductions.
   The 34 passes leave the statistical spur unverified (DR-024 Decision 4).
   DR-018 also budgets for the reachable 200 MHz configuration with a
   3.125 MHz reference, N = 64 and trim 11. This campaign did not measure
   that configuration. DR-040's controlled toolchain comparison is still owed.

   The direct result supersedes both 150 MHz projections. The five shared
   corners give scored DFT errors from −1.55 to +4.90 dB, while the TIE
   comparison shows smaller edge modulation at 200 MHz at every shared
   corner. Each record's verdicts are scoped to its own run. On the batch run
   (ngspice-47, `f6eeac7`) the nominal corner's 200 MHz projection is recorded
   as a **projected miss**: −53.45 dBc (−55.95 dBc measured at 150 MHz,
   +2.50 dB scaled), 1.55 dB over the bound, while its two cold corners pass
   (−58.42, −65.69). On the predecessor run (ngspice-46, `c6d73a3`) the two
   cold-corner projections fail (−54.88, −54.51). One record's passes do not
   discharge the other's misses: whether a batch-executed record may supersede
   a locally-executed one is DR-028 Decision 3(a)'s question, expressly left
   open in Decision 4 below and outside #1061. The delta tool reports these
   three projected verdict flips for the record pair.
3. **Limit the simulator-associated difference to the reported nominal
   overlap.** At `typical_27c_3.30v_vs1p795`, the predecessor-to-control
   shift of −3.65 dB spans PDK and circuit changes at fixed ngspice-46.
   On the re-pinned deck and PDK, the overlap table reports a 6.06 dB
   local-to-batch shift on the scored window and 1.39 dB on the zero-drift
   fit. Local ngspice-46 projects −59.51 dBc (pass) and batch ngspice-47
   projects −53.45 dBc (fail). The control used `--no-write`. Its solver
   is unrecorded, and this comparison does not isolate a cause. The batch
   windows differ by 3.81 dB and fit the drift model poorly (`fit_r2`
   = 0.122). The 8.20 dB shift in DR-040 applies to a separate pilot point.
4. **DR-028's cross-version comparison caveat is retained.** The overlap point
   is one corner, not an equivalence proof: it shows the batch ngspice-47
   number is not interchangeable with an ngspice-46 one for this campaign —
   the reason DR-028 Decision 3 quarantines cross-version composition, a
   quarantine DR-039 relaxed only for one other deck's `d_ref`. Whether that
   quarantine licenses the re-run's `Supersedes:` line, and any
   campaign-wide simulator-equivalence ruling, are **not decided here** (out
   of scope on #1061).
5. **No bound amendment is pre-authorized.** Any amendment of the −55 dBc
   bound — relaxing it, or accepting the miss as permanent — needs a separate
   record with an explicit operator-chosen value, the requirement DR-041
   Decision 4 attaches to an upward amendment. This requirement covers
   amendments of the bound only: a design change aimed at meeting the existing
   −55 dBc limit is a circuit change, outside this decision (#1061 scoped
   circuit changes out) and owed only its own evidence.
6. **No spec row moves, no evidence changes, no simulation is run.** This
   record adds itself only; `sim/` is untouched.

## Alternatives considered

- **Relax the bound to cover −53.45 dBc** — rejected. The ratified spec is not
  relaxed to make a projection pass (CLAUDE.md; #1061's 2026-11-18 decision
  entry says so explicitly — "The -55 dBc bound is not relaxed"). The
  worst direct mismatch-off measurement also exceeds the limit by 5.31 dB.
- **Read the row against the ngspice-46 control numbers instead (−59.51 dBc,
  pass)** — rejected. That cherry-picks the subset that passes. The quarantine
  in DR-028 Decision 3 governs what may be *compared across versions* and, by
  Decision 3(a), which record may supersede which — a question this record
  does not answer, so neither record is designated the live evidence here.
  Both records stand with their own verdicts: the batch run projects the
  nominal corner as a miss; the predecessor's cold projections fail on its
  run.
- **Hold this record until #533 measures 200 MHz directly** — rejected on
  DR-041's reasoning when drafted, and now moot: #533 has run and this
  revision carries its result. This record changes no number #533 measured.
- **Attribute the whole campaign's movement to the simulator** — rejected.
  The overlap covers one corner; DR-028's own floor analysis (several percent
  same-version, cross-host spread on neighbouring quantities) is exactly why
  one point does not license a campaign-wide claim.

## Consequences

- The row's binding-point status is the **direct measurement**: a
  provisional miss at 11 of 45 points on the scored last-window DFT, worst
  −49.69 dBc (`sf`/−40 °C/3.30 V), on the batch backend (ngspice-47,
  `f6eeac7`). The earlier projected statuses (−53.45 dBc at the
  nominal corner on the batch run; −54.88 / −54.51 dBc at the predecessor's
  cold corners) are superseded and kept only as history; which 150 MHz
  record's verdicts carry forward is the supersession question DR-028
  Decision 3(a) owns and this record leaves open.
- `spec/pll.md` row 7 on `main` already states the direct measurement; this
  record adds no spec edit and changes no row.
- DR-040's owed quantification of the ~8 dB ngspice-46 → ngspice-47p1 and
  `c6d73a35…` → `f6eeac7d…` shift remains undone (Context). Until it is done,
  no −55 dBc verdict, pass or fail, may be treated as settled on the strength
  of an ngspice-47 record. This applies to the 11 scored misses as well as
  the 34 scored passes at 25 MHz reference, N = 8 and trim 00 with
  mismatch off. Statistical spur coverage remains open.
- #533 has delivered the direct 200 MHz verification; the open item is the
  disposition of the measured misses (design change, or a ratified spec decision),
  which needs its own record.
- No public comparison establishes the 200 MHz result (worst −49.69 dBc;
  nominal corner −54.9998 dBc) as competitive. This record does not
  pre-authorize accepting the misses; whether to accept them is for the
  operator (Decision 5).
- For #828, the reported 6.06 dB difference applies to local ngspice-46
  and batch ngspice-47 at the one nominal overlap point. It supplies no
  correction for other corners or campaigns. DR-028's cross-version
  comparison caveat continues to apply.
