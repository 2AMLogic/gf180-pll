# DR-042: Loop-filter C2 becomes the option-B MIM (`cap_mim_2f0_m4m5_noshield`) on gf180mcuD

- **Status**: ratified (2026-12-24, PR #1201) — by the two reviewer keys, not by an operator approval: the EE key returned `approve` and the market key `adequate-for-catalog` on head `0f5cb032`, and the PR merged as `dce6541f` with no operator sign-off (Consequences). Design and sim work may rely on Decisions 1–5. **Revised 2026-12-19** with the measured Decision 3 and Decision 4 evidence (operator ruling `d19-w3-f17`, recorded on #753); the revision leaves Decision 1, Decision 2 and the Decision 3 tolerances as written. **Ratified is not signed off**: post-layout equivalence is unmeasured, and Decision 4's block-level verification remains subject to its documented engine-pin limitation (Decision 5). The assembled `pll_top` has carried the option-B filter since 2026-12-27 (#753; Consequences). On 2026-12-28 its LVS matched on KLayout 0.28.16; the stock variant-D DRC deck aborted on that engine.
- **Date**: 2026-10-17; revised 2026-12-19; ratified 2026-12-24
- **Decided by**: operator ruling (attended session of 2026-10-16, batch 10 Q3 option 1, recorded 2026-10-17 00:15 UTC on #753) selected the direction; this record was drafted by a Builder agent, issue #753. The operator's ruling `r5-q43` (2026-11-04, #753) authorized the measurement campaign and its batch-fleet spend; the operator's ruling `d19-w3-f17` (2026-12-19, #753) accepted the off-pin Decision 4 run as recorded and returned this record for ratification. The record was ratified on 2026-12-24 by the two reviewer keys on PR #1201, with no operator approval.
- **Supersedes (in part)**: DR-006 Decision 1, **the C2 device only**. DR-006 stays ratified and its body is not rewritten; everything in it other than the C2 device row is unchanged (see Decision 2). Its header carries a one-line pointer to this record.
- **Evidence consumed**: `sim/devchar-passives/records/20260731-041345-833292f.md` and `sim/loop-dynamics/records/20260731-202550-82af5a9.md` (the option-A baseline); `layout/evidence/loop-filter-layout/PROOF.md` (#748; the recorded variant-D `MIMTM.3` violation and variant-D LVS mismatch that motivated this record). Added at the 2026-12-19 revision: `sim/devchar-passives/records/20261204-080655-79cf7a7.md` (Decision 3.1, clean tree); `sim/loop-dynamics/records/20261204-081022-9193341.md` (Decision 3.2); `sim/loop-dynamics/records/20261111-092132-343bafa.md` (the option-A harness control on ngspice-46, attributed by its `executing-simulator-provenance.csv`); `layout/evidence/loop-filter-optionB-variantD/PROOF.md` (Decision 4, PR #1157); the rulings `r5-q43` and `d19-w3-f17`, and the campaign's pre-launch estimate and post-run cost record, all on #753.

## Context

DR-006 ratifies C2 as `cap_mim_2f0_m2m3_noshield`, a gf180mcu **MIM option A**
device (Metal2 bottom plate, Metal3-level top plate). This repository's
process target is **gf180mcuD** (`sim/pdk.json`), whose decks select
**MIM option B** (`metal_top=11K mim_option=B metal_level=5LM`): the MIM sits
between Metal4 and Metal5 and its device is `cap_mim_2f0_m4m5_noshield`. #748
drew C2 exactly as ratified and recorded that the variant-D DRC deck reports
`MIMTM.3` on it and that the variant-D LVS deck does not recognise the MIM as a
device. #753 asked which side of that disagreement to move; the operator's
ruling keeps the process target and moves the device.

The ruling settles a **policy** question. It does not establish that the
option-B device is electrically equivalent, that the Metal4/Metal5 layout
passes physical verification, or that anything is signed off.

**Revision of 2026-12-19.** The first two have since been tested — the
device against the tolerances fixed below, the standalone layout against the
stock decks — and the third still stands: nothing is signed off. Ruling
`r5-q43` authorized the full measurement campaign and its batch-fleet spend on
the conditions that the cheap physical checks run first, that the cost is
recorded on #753 before and after the grid, and that a result which would
change a spec row comes back as a decision record. Decisions 3 and 4 below
are now measured (PR #1157 for Decision 4; PRs #1163 and #1170 for Decision
3), every point and cell inside the tolerances fixed here before any was
taken, so no spec row moves. Ruling `d19-w3-f17` accepted the Decision 4 run
as recorded and returned this record for ratification. The revision is
written as dated *Measured* blocks under Decisions 3 and 4 and a second dated
column in Decision 5's table; the original text stays readable beside them.

**Ratification of 2026-12-24.** PR #1201 carried the 2026-12-19 revision. The
EE and market reviewer keys both passed its head `0f5cb032`, and it merged as
`dce6541f` with no operator sign-off. Decisions 1–5 are binding from that
date. Ratification settles the device choice this record makes and nothing
else: it is not signoff (Decision 5), the Decision 4 verdicts are still off
the KLayout pin, and post-layout equivalence is still unmeasured. *(The
assembled `pll_top` held the option-A filter at ratification; it was
re-assembled with the option-B device on 2026-12-27, #753 — Consequences.)*

## Decision

**1. C2 is `cap_mim_2f0_m4m5_noshield` on gf180mcuD.** The exact contract:

| Item | Value |
|---|---|
| Device (netlist model) | `cap_mim_2f0_m4m5_noshield`, 1 instance (`XCF5`), `c_width` = `c_length` = 31.4 µm, `m` = 1 |
| Process target | gf180mcuD, unchanged (`sim/pdk.json`); no other block's process contract moves |
| Deck selection | `metal_top=11K`, `mim_option=B`, `metal_level=5LM` — the unmodified variant-D decks |
| Bottom plate | Metal4, net `VCTRL` (terminal 1) |
| Top plate | `FuseTop` under Metal5, net `VSS` (terminal 2), reached by a Via4 sea inside `FuseTop` |
| Nominal density | 2 fF/µm², the same as the option-A device |
| Terminals | unchanged: `VCTRL` / `VSS` |

The drawn size is **kept at 31.4 × 31.4 µm** because that is what DR-006's
existing electrical target (C2 ≈ 2.02 pF typical, 1.81 … 2.22 pF over the
passive corner bundles) was sized to, and no result yet says the option-B
device needs anything else. That equal nominal density makes the same drawing
the natural starting point; it is **not** evidence of equivalence (Decision 3).
Any change to the drawn size, the capacitance target, or the tolerances below
needs a further record. Nothing is adjusted here to obtain a pass.

**2. What does not change.** C1 (4 × `cap_nmos_03v3_b`, 87 × 87 µm), the
four-resistor `ppolyf_u` series chain, the fixed filter topology, the
Icp-trim-versus-`f_ref` rule of DR-006 Decision 5, and every ratified limit
(phase margin ≥ 45°, `f_c < f_ref/10`, the stability, settling and
operating-range limits, and the other spec rows) are unchanged. DR-006's C1/C2
ratio of ≈ 60 and the reasoning for it stand; they are re-checked, not
re-opened, by Decision 3.

**3. Equivalence is established only by new measurements, against tolerances
fixed here before any is taken.** Equal nominal density, a model card with the
same parameter values (the two cards for `…_m2m3_…` and `…_m4m5_…` in
`sm141064_mim.ngspice` are textually identical apart from the name — checked by
diff of the shipped file, sha256 `9b85cd00…666`), and any patched
option-A diagnostic are **insufficient**. The required new, append-only
evidence, each as its own `sim/` record that retains the old records untouched
and states plainly which device it measured:

1. *Selected-device model/PVT comparison* (`sim/devchar-passives`): the
   option-B device against the recorded option-A baseline at the drawn size,
   over the existing mandated matrix (every passive-corner bundle × the three
   temperatures of record 20260731-041345-833292f). **Tolerance: `C2_B / C2_A`
   within 1.00 ± 0.02 at every bundle × temperature point**, and the voltage
   coefficient over the 0.3 … 3.3 V window no worse than the option-A figure.
2. *Loop dynamics* (`sim/loop-dynamics`): the full DR-006 matrix (140
   `f_ref`/N/trim-code cells × 27 bundles × 3 temperatures × 5 `Vctrl` points)
   re-run on the option-B netlist. **Tolerances: (a) every ratified limit still
   holds at every cell exactly as DR-006 Decisions 3–5 state them, with the
   trim-code table unchanged; (b) no pass-to-fail regression of any cell
   relative to record 20260731-202550-82af5a9 (a fail-to-pass change is
   recorded and reported, not averaged away); (c) per cell, phase margin no
   more than 0.5° below the option-A value and `f_c` within ±1 %.**
3. *Failures are retained.* Any cell or point outside a tolerance is recorded
   as measured and reported against the ratified limits; it is not averaged
   away, relabelled as an option-A result, or re-toleranced after the fact.

*Why these numbers — and what they do not establish.* They are fixed from
the committed option-A baseline and a model estimate, before any option-B
result exists; none is tuned to a pass.

*Baseline margins (exact records).* Under DR-006 Decision 5's required
Icp-trim rule (trim 4 at 1 and 2 MHz, 3 at 4 MHz, 2 at 8 MHz, 1 at 16 and
25 MHz) the narrowest of the 35 rule cells is **47.41°** at 1 MHz, N = 32,
trim 4, bundle `rff-mff-xss`, 125 °C, 0.9 V
(`sim/loop-dynamics/corners/20260731-202550-82af5a9/loop_margins.csv`,
`pm_min_deg`), i.e. **2.41°** above the 45° criterion. (An earlier draft of
this record said 47.44° / 2.44°; that is the 1 MHz, N = 12 rule cell, the second
narrowest.) Arbitrary trim codes are a different population: 105 of 140 cells
pass, the narrowest passing one being 16 MHz, N = 4, trim 4 at **46.05°**
(1.05° headroom) — a code DR-006 does not require there — and the closest
failing cell is 44.41°. The tolerances below apply to all 140 cells, because
Decision 3.2(b) is about every cell, not only the rule cells.

*Sensitivity estimate (a model, not option-B data).* `ripple_tradeoff.csv`
cannot support the limits: apart from its as-built row it substitutes an
*ideal* C2 into the fitted 3-element model, and its `pm_min_deg_model` is the
minimum over all trim codes (33.5°, a failing cell), so its ≈ 1°/pF secant
(33.50° at 2.016 pF to 31.61° at 4 pF, with a much steeper 4–8 pF segment)
is neither measured nor taken at the rule cells. This record therefore uses
`spec/lib/dr042_c2_sensitivity.py`, which re-evaluates the baseline's own
fitted `(R, C1, C2)` points (`filter_rc.csv`, every bundle × temperature,
`Vctrl` ≥ 0.9 V) against each cell's loop-gain range `A = Icp·Kvco/N`
(25-point log grid) with only C2 scaled. It reproduces the record's
`pm_min_deg` for every cell to within **0.02°**, which validates the
*baseline* evaluation only. For a **+2 % C2** change it gives a worst-case
phase-margin loss of **≈ 0.40°** and a worst-case `f_c` shift of **≈ 0.8 %**
over all 140 cells (≈ 0.38° / 0.4 % over the rule cells), reached at
the 25 MHz cells; at the narrowest rule cell it is ≈ 0.10° and 0.05 %. A
−2 % change raises phase margin.

*Consequence for the limits.* The earlier draft's 0.25° phase-margin allowance
is **smaller than the loss a C2 inside its own ±2 % window can cause** at the
high-`f_ref` cells (≈ 0.40°), so a device that met the C2 tolerance could be
failed by the loop tolerance for the C2 value alone. The phase-margin
allowance is therefore **0.5°** and the `f_c` window **±1 %**: each is the
estimated effect of a full ±2 % C2 deviation plus ≈ 25 % for effects the
model omits. That 25 % is a judgement, not a derived figure. A result inside
these limits is still not "equivalent"; a result outside them means something
other than C2's value moved (parasitics, voltage coefficient, correlated
corner behaviour) and is reported as measured (item 3). The ratified limits
and the pass/fail check (items 2a, 2b) remain the controlling gates; the
tolerances are a tripwire on top of them. 0.5° is 21 % of the narrowest rule
margin (2.41°) and 48 % of the narrowest passing margin (1.05°).

*Where the model does not apply.* It holds R, C1 and `A` fixed and treats C2
as an ideal constant capacitance: it has no Metal4/Metal5 plate-to-substrate
parasitic on `VCTRL`, no C2 voltage coefficient, no correlation between C2
and the other passive corners beyond the 27 bundles already swept, and no
layout. It is exact only for the 3-element topology, and is checked against
the baseline only, not against any option-B simulation. These remain
uncertainties that Decision 3's measurements, Decision 4's checks and the
post-layout work exist to close; none is asserted away here.

*Measured (2026-12-19 revision).* Both comparisons are recorded, append-only,
each stating which device it measured. Every point and cell is inside the
tolerances fixed above before any option-B result existed.

1. *Model/PVT comparison: met at every point.* Record
   `sim/devchar-passives/records/20261204-080655-79cf7a7.md` (PR #1170; clean
   tree at `79cf7a70`; batch backend; open_pdks `f6eeac7`). Both devices sit
   in one deck at 31.4 × 31.4 µm, `m` = 1 — the `XCF5` instance line — over
   the baseline's nine passive points (`typical` / `all-fast` / `all-slow` ×
   −40 / 27 / 125 °C). `C2_B / C2_A` is **1.0 at 0.30, 1.65 and 3.30 V at all
   nine points**, to the full precision the record prints (tolerance
   1.00 ± 0.02), and the excess voltage coefficient is **0 at all nine**. C2
   reads 1.992 pF at typical / 27 °C (1.793 pF at `all-fast`, 2.191 pF at
   `all-slow`) by direct C–V. Decision 1's ≈ 2.02 pF typical and 1.81 … 2.22 pF
   are DR-006's figures from the loop-dynamics fit of the drawn device, and
   the option-B loop-dynamics record reproduces them at that precision; that
   fit reads about 1.2 % above the direct C–V for option A as well, so the two
   readings differ by the reduction, not by the device. The run's option-A
   branch reproduces the recorded baseline's corner and temperature scaling
   within that baseline's six-significant-digit precision (`baseline_anchor`).
   This record supersedes `20261204-004749-3c1f60e`, the same grid taken
   against a dirty working tree (PR #1163), which stays in place as history.
2. *Loop dynamics: met at every cell.* Record
   `sim/loop-dynamics/records/20261204-081022-9193341.md` (PR #1170; clean
   tree at `9e43cdd2`; 99 batch jobs — 81 filter-impedance points and 18
   whole-loop cross-check points; open_pdks `f6eeac7`) on the committed
   option-B export `design/netlist/loop_filter.spice`, graded per cell against
   the option-A baseline `20260731-202550-82af5a9`:
   **(a)** every ratified limit holds as DR-006 Decisions 3–5 state it — under
   Decision 5's trim rule all **35 rule-selected cells pass**, as in the
   baseline, with minimum phase margin 47.41°, maximum `f_c/f_ref` 0.07718
   (inside `f_ref/10`) and worst small-signal 1 % settling 71.05 µs;
   **(b)** **no pass-to-fail and no fail-to-pass change** — the same 105 of
   140 cells meet the phase-margin and crossover criteria and the same 120
   the settling line; **(c)** largest phase-margin drop **0.005°** against
   the 0.5° allowance and largest crossover deviation **0.0004 %** against
   ±1 %. **0 of 140 cells outside tolerance.**
3. *What the two results do not establish — retained limitations.*
   - *Schematic-level only.* Item 1 compares model cards: the two cards are
     textually identical apart from the name, so a ratio of 1.0 is what the
     cards predict. The measurement records that prediction as a simulated
     result at the drawn size. It says nothing about the Metal4/Metal5
     layout's parasitics, which remain the post-layout open item in
     Consequences.
   - *Item 2 is a regression check, not loop-level equivalence.* *(Added
     2026-12-24, on the EE key's review of PR #1201; no decision or tolerance
     changes.)* Item 2 runs on the same two cards, so renaming the instance
     cannot move the loop: its 0 of 140 cells and its 0.005° / 0.0004 %
     maxima carry no device information, any more than item 1's ratio does.
     What it establishes is that the swap is inert — the committed option-B
     export, the `loop-dynamics` manifest and the grading chain run clean on
     the option-B name and reproduce the option-A baseline. It does not
     establish that the two devices are equivalent in the loop.
   - *No bias dependence is modelled.* In `sm141064_mim.ngspice` both
     subcircuits instantiate a fixed `cap=c_c0` with temperature coefficients
     only; the line that would apply the voltage coefficients `c_vcr1` and
     `c_vcr2` is commented out. The excess voltage coefficient of 0 in item 1
     is therefore an identity of the two cards, and the near-unity `cv_ratio`
     behind it says nothing about how either fabricated device varies with
     bias.
   - *Simulator attribution.* The baseline `20260731-202550-82af5a9` ran on
     ngspice-46. The host that minted the option-B record reported ngspice-47
     but ran no point itself: all 99 points executed off-host on the batch
     backend, and none of the 99 AC logs identifies the executing version (the
     record reads `Executing simulator: unattributed (99)`). The comparison is
     therefore made twice — against that baseline, which mixes device and
     simulator differences, and against the option-A harness control
     `20261111-092132-343bafa`, which ran all 99 jobs on ngspice-46 through
     the same harness — with 0 cells outside under both and the same 0.005°
     and 0.0004 % maxima. The control's attribution does not come from its
     record, whose provenance block also reads `Executing simulator:
     unattributed (99)`. It comes from
     [`executing-simulator-provenance.csv`](../../sim/loop-dynamics/corners/20261111-092132-343bafa/executing-simulator-provenance.csv),
     recovered afterwards from the archived batch job outputs: ngspice-46 for
     each of the 99 jobs, each job's log matching the committed log by
     SHA-256. Which simulator executed the option-B points is not established
     by the record, and no split of the residual between device and simulator
     is claimed here.
   - *Small-signal, nominal skew.* Item 2 is a corner-matrix result with the
     statistical switches off; it is not a Monte Carlo, and it carries no
     layout.
4. *Campaign record (ruling `r5-q43`).* The pre-launch estimate, about $5.50
   for the two grids, was recorded on #753 before any launch. 108 batch jobs
   completed, 9 and 99, at the pilot's observed rate of about $0.05 a job:
   **$5.40 estimated**. The billed total is unavailable to the submitting
   credential and no billed figure is claimed. An earlier capacity-limited
   attempt (36 of 99 loop points, about $1.8 estimated) is accounted for
   separately on #753. The 2026-12-19 revision launched no fleet jobs.

**4. Physical verification is on the unmodified variant-D decks.** Required:
standalone DRC and LVS of the option-B loop filter with the stock gf180mcuD
decks (`mim_option=B`), recording the PDK version (the `ciel` revision), tool
versions, source and deck hashes, and the actual verdicts, plus an
opened-link negative control that must mismatch. A deck patched to make a
result match (the two-line option-A connectivity patch recorded by #748) is a
*diagnostic* and must be filed and labelled separately; a patched option-A
match or the historical variant-A clean DRC is not variant-D signoff. The
Metal4/Metal5 drawing must also satisfy the connectivity checks in
`layout/pll_top/loop_filter/netcheck.py` (plate-aware, with its negative
controls), which this record's preparation extends to the option-B stack.

*Measured (2026-12-19 revision).* The run is recorded in
`layout/evidence/loop-filter-optionB-variantD/PROOF.md` (PR #1157, 2026-12-03),
with the GDS, the reference and every deck file hashed in `hashes.txt` and
every deck log beside it. The PDK is the pinned open_pdks `f6eeac7`, variant
gf180mcuD, and no deck was patched.

- **Stock variant-D DRC: clean.** `drc-variant-D/`, deep mode with the
  off-grid checks on: 176 decks including `MIM Capacitor Option B section`
  (MIMTM.1–11), `DRC RESULT: SUCCESS (0 violations)`. The control
  discriminates — the same deck on the committed option-A GDS
  (`drc-variant-D-control-optionA/`) still reports `MIMTM.3` × 1.
- **What that DRC verdict does not cover.** The evidence is the raw deck log
  and report database; there is no rule-coverage report.
  - *Not run:* the die-level density rules (tag `density`: DCF.1b, DCF.1d,
    PL.8, M1.4–M5.4, MT30.7, MT.3), which the harness excludes on every run
    (`layout/harness/drc.py`).
  - *No geometric rule:* of the drawn marker layers, `mim_l_mk` (117/10) gets
    only the off-grid and angle checks. The metal1 and metal2 text layers
    (34/10, 36/10) are labels.
  - *Not established:* the log lists the rules executed, not whether each had
    geometry to act on, so a rule whose input layers are empty here passes
    vacuously.
- **Stock variant-D LVS: match.** `lvs-variant-D/`:
  `Congratulations! Netlists match.` on the reference as PR #796 wrote it,
  once its MIM card names the class the runset extracts, `cap_mim_2f0fF`.
  That class name is the one harness change the run needed
  (`layout/pll_top/loop_filter/block.py: reference_netlist()`); the
  schematic, both committed netlists, the device table and the GDS are
  unchanged. The stock deck recognises the option-B MIM and extracts it on
  the right nets (`C$5 VCTRL VSS 1.97192e-12 cap_mim_2f0fF A=985.96P
  P=125.6U`), which settles the reference-spelling question Consequences
  raised. Under `--combine` (DR-043) the comparison establishes the
  end-to-end chain resistance and the capacitor totals; the chain's internal
  links are established from the GDS by `netcheck.py`, which reports the
  plate-aware connectivity OK.
- **Negative controls: each mismatches.** The required opened-link control
  (`lvs-variant-D-control-open-link/`) extracts the chain as two `L=214U`
  resistors and mismatches. An opened VCTRL landing and a Via4 bridging the
  MIM plates — the two faults the Metal4/Metal5 stack adds — mismatch too.
  All three were re-run on hashed input (`replay/`).
- **The engine is off the pin, and the operator accepted that.** Every deck
  log was produced on KLayout **0.30.12**, not the 0.28.16 this repository
  pins (`KNOWN_GOOD_KLAYOUT_VERSION` in `layout/harness/env.py`): no 0.28.16
  binary exists on the capturing host (no GitHub release asset for that
  version; conda-forge, Debian and Ubuntu never shipped it; building it needs
  Qt development packages the host rules forbid installing). Operator ruling
  `d19-w3-f17` (2026-12-19, #753) **accepts the documented 0.30.12 run
  alongside that provenance note** as the Decision 4 evidence. **The verdicts
  are not reproduced on 0.28.16, and this record does not claim they are.**
  The logs stay listed in `OFF_PIN_DISCLOSED` in
  `layout/lib/check-layout-status-claims.sh`, the pin is unchanged, and the
  limitation stays stated in `PROOF.md`. The `loop_filter` cell's only on-pin
  match log is still the #748 patched option-A diagnostic, which is not a
  warrant for this run.

**5. Preparation, measured validation and signoff are three separate states.**
The original record claimed only the first. The table keeps that state beside
the state at the 2026-12-19 revision, which records the second as measured and
still does not claim the third:

| State | Status at the original record (2026-10-17) | Status at the 2026-12-19 revision |
|---|---|---|
| **Preparation** — this record, the schematic and regenerated netlist (`design/loop_filter.sch`, `design/netlist/loop_filter.spice`, `design/netlist/pll_top.spice`), the option-B drawing in the layout generator and its connectivity checks | done in the PR carrying this record | done (PR #796); unchanged |
| **Measured validation** — Decision 3 (model/PVT, loop dynamics) and Decision 4 (unmodified variant-D DRC/LVS) | **pending**; no option-B measurement exists | **measured.** Decision 3.1 and 3.2 met at every point and cell (records `20261204-080655-79cf7a7`, `20261204-081022-9193341`), with the limitations stated under Decision 3. Decision 4: DRC clean, LVS match, every control mismatches (`layout/evidence/loop-filter-optionB-variantD/`), on KLayout 0.30.12 — accepted off the pin by ruling `d19-w3-f17`, **not** reproduced on 0.28.16 — and so **not citable as DRC-clean or LVS-clean evidence (T1 items 3 and 4) until it is** *(added 2026-12-24, on the EE key's review of PR #1201)* |
| **Signoff / equivalence claim** — the substitution accepted as electrically and physically equivalent | **pending**; not claimed anywhere | **pending; still not claimed.** Post-layout equivalence is unmeasured, and the assembled `pll_top` still contains the option-A filter (Consequences) |

*Ratification on 2026-12-24 (PR #1201) moved no row of this table.* It made
Decisions 1–5 binding; the third row is still not claimed.
*The re-assembly on 2026-12-27 (#753) and its pinned-engine rerun on
2026-12-28 moved no row of this table.* `pll_top` now contains the option-B
filter. Stock variant-D LVS against a composed flat reference matches on
KLayout 0.28.16. The DRC deck aborts on that engine in deep and flat mode
(`layout/evidence/pll-top-layout/optionB-20261227/PROOF.md`). The operator's
2026-12-28 ruling requires pinned-engine verification for the assembly;
DRC closure remains unmet and the Decision 4 block-level record retains
its own provenance above. The third row still waits on post-layout
equivalence (#18).

## Alternatives considered

- **Keep option A and change the PDK variant to A (or F)** — preserves the
  ratified capacitor but changes the metal-stack contract under every other
  block's existing DRC/LVS evidence, which would all need re-running, and
  leaves the recorded option-A LVS-deck connectivity defect to resolve.
  Rejected by the operator ruling.
- **Keep both and document incomplete signoff** — accepts the variant-D
  `MIMTM.3` violation and the unmatched C2 as a permanent limitation; worst for
  integration. Rejected by the operator ruling.
- **Re-size C2 now so the option-B device lands on some other target** — not
  done: no measurement says it is needed, and sizing to a pass is exactly what
  the spec rules out. If Decision 3 fails a tolerance, resizing is a new record.

## Consequences

- **Historical evidence stays valid and is not relabelled.** Every `sim/`
  record and netlist snapshot naming `cap_mim_2f0_m2m3_noshield` measured the
  option-A device and remains correct for it; so does the `#748` layout
  evidence (variant-A and variant-D runs). The layout generator keeps an
  explicit `--mim-option A` path solely so those committed artifacts, and the
  assembled `pll_top` layout built from them, stay reproducible (`layout/README.md`).
- **The `sim/` testbenches that hard-code the option-A model name**
  (`sim/devchar-passives`, `sim/loop-dynamics`) are not rewritten for option
  B, so the option-A baseline stays reproducible. *(2026-12-19: Decision 3 is
  run and measured.)* `sim/devchar-passives` gained a second manifest,
  `testbench-c2-optionb/`, that puts both MIM devices in one deck; the parent
  manifest is unchanged and neither supersedes the other. `sim/loop-dynamics`
  now composes the committed option-B export, and its
  `dr042_cell_comparison` table grades every cell against Decision 3.2
  (PR #1163). Records `20261204-080655-79cf7a7` and `20261204-081022-9193341`
  are the measurements (PR #1170).
- ~~**The assembled `pll_top` layout still contains the option-A filter** and
  is therefore not consistent with `design/netlist/pll_top.spice` (which now
  names the option-B device). Re-assembling `pll_top` with the Metal4/Metal5
  loop filter, and the top-level routing and verification that implies, is
  follow-up work; the area row's status (DR-041) is not affected by this
  record. *(Still open at the 2026-12-19 revision and at ratification on
  2026-12-24; it is the step before the formal top-level DRC/LVS reports of
  #149 and the extracted re-run of #18, and it needs its own scoped
  authorization — #753 stays open for it.)*~~
  **(Closed 2026-12-27, #753: `pll_top` was re-assembled with the option-B
  filter, and `assemble.BLOCKS` now places it.)** The 2026-12-28 stock
  variant-D LVS rerun matches on KLayout 0.28.16 against a composed flat
  reference. Both DRC modes tested abort on that engine
  (`layout/evidence/pll-top-layout/optionB-20261227/PROOF.md`). The area
  remains 0.4078 mm² against the held 0.30 mm² row (DR-041, UNMET).
  What stays open: DRC closure and formal evidence citations (#149, #987)
  and the extracted re-run (#18).
- **A Metal4/Metal5 plate pair changes the parasitics on `VCTRL`** (different
  dielectric stack and plate-to-substrate geometry). Like DR-006, this record
  is schematic-level for the filter's own parasitics; post-layout simulation
  remains separate follow-up work.
- **The reference-netlist model name** for the option-B device in the LVS
  reference (`layout/pll_top/loop_filter/block.py: reference_netlist()`) was
  prepared by analogy with the option-A card. *(Settled by the Decision 4 run,
  PR #1157.)* The pinned runset extracts every 2 fF/µm² MIM as
  `cap_mim_2f0fF` and compares classes by name, so the reference's MIM card
  now carries that class, with a comment naming the schematic device. The
  schematic, both committed netlists, the device table and the GDS still say
  `cap_mim_2f0_m4m5_noshield`, and `layout/tests/test_loop_filter_layout.py`
  still pins them to it.
- The DR-006 header carries a one-line pointer to this record *(added
  2026-12-24, on ratification)*; the body of DR-006 is not rewritten.
- **The `spec/pll.md` as-built filter table C2 row is changed by this record.**
  It names `cap_mim_2f0_m4m5_noshield` (follow-up correction in PR #796, merge
  commit `e04f9e84`); its capacitance cells remain the option-A baseline from
  DR-006. *(2026-12-19.)* Decision 3.1 found the option-B device equal to
  option A at the drawn size, and the option-B loop-dynamics record reproduces
  the cells' figures at their printed precision (2.02 pF typical,
  1.81 … 2.22 pF), so the cells stand as the recorded baseline and no number
  has been edited for option B.
- **Open item: post-layout equivalence evidence.** Decision 3.1's schematic-level
  `C2_B / C2_A` is 1.0 by construction (same nominal density, textually identical
  model card) — and measured 1.0 on 2026-12-19 — so it cannot show equivalence.
  Decision 3.2's loop-dynamics comparison is the same kind of check: it runs
  on the same two cards (Decision 3, item 3). Equivalence needs post-layout
  evidence, now that the Metal4/Metal5 layout exists standalone; the assembled
  `pll_top` does not yet contain it. This is open; it does not reopen or
  relax any ratified tolerance.
- **The Decision 4 verdicts rest on an off-pin engine.** They were taken on
  KLayout 0.30.12 because no 0.28.16 binary exists on the capturing host, and
  ruling `d19-w3-f17` accepts them on that basis. The acceptance is of this
  run as documented; `KNOWN_GOOD_KLAYOUT_VERSION` is unchanged, and the
  verdicts are not reproduced on the pin.
- **Ratification (2026-12-24): by the two reviewer keys, not by the operator.**
  Ruling `r5-q43` authorized measurements and ruling `d19-w3-f17` returned
  this record for ratification; neither ratified it. PR #1201 carried the
  2026-12-19 revision. Its head `0f5cb032` passed the EE key (`approve`) and
  the market key (`adequate-for-catalog`) on 2026-12-24, the Champion recorded
  the ratification on that PR, and it merged as `dce6541f` with no operator
  sign-off. The operator's control is the post-merge veto
  (`.loom/docs/ratification-lane.md`, "The post-merge veto"): 24 hours from
  the merge, to 2026-12-25T15:28:39Z. This record was stamped on 2026-12-24,
  inside that window, with no veto on `main`.
  - *This is not how `spec/README.md` describes ratification.* That page
    still names the operator's approval of the PR as the ratifying act. This
    record states what happened to it and does not change that rule, which is
    the operator's to amend.
  - *What ratification did not do.* It decided the C2 device. It did not
    measure post-layout equivalence, assemble the option-B filter into
    `pll_top`, reproduce the Decision 4 verdicts on the pinned KLayout, or
    sign anything off (Decision 5).
