# DR-045: The Reference input contract is run over all 288 points on the deployed ngspice-47 batch executor — 44 of 45 corners pass the shift reduction (seven of those fail the signed-delay guard), 1 is incomplete, and the unfloored duty criterion remains open; the manifest's `d_ref ≥ 0` guard is missed at 7 points and the zero-offset charge-secant slice records 3 of 6 misses at an unestablished charge resolution; the ideal-reference premise is re-argued for a campaign that now holds a record, and DR-039's one-quantity relaxation is re-established for the six pilot delay measurements only

- **Status**: proposed, drafting for operator ratification via PR review — the
  same route DR-007, DR-009 … DR-044 record (a builder drafts the record on the
  evidence; the operator's PR approval is the ratifying act). Status stays
  `proposed` until that approval and merge.
- **Date**: 2026-12-21
- **Decided by**: Builder agent, issue #680
- **Revises**: DR-019 (the status of the Reference input row's three electrical
  lines, and the ideal-reference premise its Amendment A2 narrowed), DR-035
  (Decisions 2, 4 and 6: all 288 points were executed and the record reports
  `Overall: ERROR` with 286 completed points), DR-039 (Decision 3's relaxation, re-established for the six pilot delays only
  on a newer executor build; Decisions 4 and 5, advanced by this record).
  Decision 7 records the 2026-12-31 disposition of the two missing delays (#1260).

## Context

DR-019 made `sim/reference-input-contract` (#499) the owner of the three
electrical lines of `spec/pll.md`'s [Reference input](../pll.md#reference-input)
row — levels, 10–90 % edge rate, duty — and left all three **budget**. DR-035
then measured why the first batch submission could not discharge them: on the
job image's ngspice-42, every `wedge` point reached at −40 °C aborted with
`Timestep too small … trouble with node "vctrl#branch"`, and `wedge` is the
variant that places the edge rate at the row's binding 5.00 ns. DR-039 recorded
the image re-aligned to ngspice-46 and the six cold `wedge` points converging
6 of 6, and DR-028 Decision 3's quarantine was relaxed for that campaign's
`d_ref` on the strength of that overlap.

Since then the executor moved twice more. The fleet rolled to ngspice-47 and
then to a patched build; `2AMLogic/2am#7180` (ngspice-47 mis-expanding gf180
moscap instances that carry `m=`) is closed, and `#755`/DR-040 made both
backends stage the same `.spiceinit`. A first attempt to land this grid as a
15-of-288 partial record (PR #739) was closed unmerged on the operator's
2026-12-20 ruling (`r46-m03`): a partial run is not a record of this campaign.
Two things were therefore *not* established when this work started, and both
are premises DR-039's relaxation rests on: that the campaign converges on
today's executor at all, and that the newer build reproduces the pin's numbers.
"47 and 47p1 share the banner", so neither can be read off a version string.
This record takes both from execution evidence.

### The pilot (six points, before any grid spend was committed deliberately)

The six points DR-035 and DR-039 name, on 2026-12-21 05:44:31–05:54:57 UTC
(625 s), `--no-write` (harness id `20261221-054432-de47ed5`, nothing minted):

```bash
python3 sim/run_corners.py reference-input-contract \
    --corners typical ff --temps -40 --supply 3.3 --supply-tol 0.1 \
    --axis w=wedge --axis p=p0 --no-write -j 2 \
    --backend batch --batch-apply --timeout 900
```

**Six of six converged** (`ngspice.rc` 0, no timestep diagnostic, 8 measures
each), on six distinct execution hosts. Every job's own `ngspice.env` names the
same executor:

| | |
|---|---|
| Simulator banner | `ngspice-47 : Circuit level simulation program` — **Creation Date Mon Dec 7 11:16:27 UTC 2026** |
| Image manifest (`/etc/eda-batch-image.json`) | `built_at` `2026-12-15T03:25:41Z`, `base_ami` `ami-0a084a1652a5603a3`, `source_commit` `ec638c50c`, `tools.ngspice` `ngspice-47` |
| PDK stamp (instance's resolved variant) | `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` — equal to `sim/pdk.json`'s pin |
| Simulator init | `sha256:d6efd5b23e4c9bcb6d97e0516269077b983e81ac453ca7ec74f412cfc0efd385` (DR-040's reference configuration) |
| Active solver | `SPARSE 1.3` |

Per-job ids, hosts and outcomes are tabulated in
[`sim/BATCH-EXECUTOR-IDENTITY-2026-12-21.md`](../../sim/BATCH-EXECUTOR-IDENTITY-2026-12-21.md).
The `ngspice:` header line of the submitting host's console is not evidence
either way (DR-039 §Observed).

**Overlap with DR-039 and DR-035, `d_ref` (s):**

| `-40 °C` `wedge` point | this executor (ngspice-47) | DR-039 image (ngspice-46) | DR-035 pin (ngspice-46) |
|---|---|---|---|
| `typical_-40c_2.97v_wedge_p0` | 2.85958e-10 | 2.85958e-10 | 2.85958e-10 |
| `typical_-40c_3.30v_wedge_p0` | 2.56388e-10 | 2.56388e-10 | 2.56388e-10 |
| `typical_-40c_3.63v_wedge_p0` | 2.41983e-10 | 2.41983e-10 | 2.41983e-10 |
| `ff_-40c_2.97v_wedge_p0` | 2.24827e-10 | 2.24827e-10 | 2.24827e-10 |
| `ff_-40c_3.30v_wedge_p0` | 2.08867e-10 | 2.08867e-10 | 2.08867e-10 |
| `ff_-40c_3.63v_wedge_p0` | 2.03094e-10 | 2.03094e-10 | 2.03094e-10 |

All six points agree to the six significant digits printed in the raw
ngspice-47 logs, across a simulator build change (46 → 47), an open_pdks
re-pin (`c6d73a35…` → `f6eeac7…`) and a different machine.

### The full grid

Record 20261221-053627-de47ed5, minted 20261221-053627-de47ed5 on the `batch` backend:

```bash
python3 sim/run_corners.py reference-input-contract --backend batch \
    --batch-apply -j 8 --timeout 900 --artifact-store
```

- **All 288 declared points were executed on the fleet. 286 carry `d_ref`;
  2 do not**, because the `UP` latch starts high and the deck's fixed
  `rise=3` measure finds no third rise (see Result) — not a simulator, fleet or transport failure. The harness assigns `Overall: ERROR` because these two measurements
  are missing. Six minimum-coverage checks fail at 286 of 288 points.
- Composition: the 45-point mandated PVT grid (5 MOS bundles × 3 temperatures × 3 supplies) at zero applied phase offset for all six `REF` waveform variants (270 points), plus the 18-point detector-gain near pair (±200 ps at `wideal`, `wedge`, `wworst`; `ss`/125 °C/2.97 V, `typical`/27 °C/3.30 V, `ff`/−40 °C/3.63 V). 31 points were replayed from earlier attempts on this host and executor (15 from before the pilot, 16 from after it), and 257 were simulated by the minting attempt; the record discloses the split. The two unmeasured points are `fs_125c_3.30v_wlevel_p0` and `fs_125c_3.30v_wworst_p0`.
- **Executor identity, as observed at minting and not verifiable from this tree** (the per-job `ngspice.env` files are not committed): the 288 jobs represented in the record (31 replayed and 257 freshly simulated) supplied collected `ngspice.env` files naming `Mon Dec  7 11:16:27 UTC 2026`, image `2026-12-15T03:25:41Z`, PDK `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, init `d6efd5b2…`; every one exited 0 with no timestep diagnostic. The executor note lists each grid job’s ID, host, banner and solver. Its retained build details identify the six separate pilot jobs.
- The 288 log copies and three derived tables are under
  `sim/reference-input-contract/corners/20261221-053627-de47ed5/`.
  The [executor note](../../sim/BATCH-EXECUTOR-IDENTITY-2026-12-21.md#the-grid-record-20261221-053627-de47ed5)
  records the mint-time hash comparison. **Both store manifests are lost**
  (searched again 2026-12-25; not in this repository's history or any
  accessible workspace). The committed log copies therefore cannot be
  verified against the stored run, and `raw_measures.csv` cannot be
  located in the artifact store.

**Erratum on edge duration.** The [run record’s methodology](../../sim/reference-input-contract/records/20261221-053627-de47ed5.md#L47)
gives the full linear ramp’s percentages for the 10–90 % edge. The 5 ns
edge occupies 12.5 % of the 40 ns period at 25 MHz and 0.5 % of the
1,000 ns period at 1 MHz. The full ramp takes 6.25 ns (5 ns / 0.8),
or 15.625 % and 0.625 % of those periods, respectively. A fixed edge duration
occupies a larger fraction of the period at higher reference frequencies.
The duty limits are already fractions of the period and the level limits
are voltages. The grid ran at 25 MHz only. Delay shifts under the
same drive limits at other frequencies in the 1–25 MHz range remain
unmeasured.

**Result.** **Per-corner verdict** (`reference_input_verdict`, 45 rows): **44 pass, 1 FAIL**. Seven of the 44 passing corners (all `fs`) fail the `d_ref ≥ 0` guard on `wworst/p0`, so 37 corners both pass this reduction and clear the guard on all six zero-offset waveforms. The failing row has blank levels and combined-limit shifts. Levels (`wlevel`): `d_ref` shifts by 0.0035 to 0.0185 ns over the 44 corners where it is measured. Edge rate (`wedge`, 5.00 ns between 10 % and 90 % of the swing at 25 MHz): -0.2538 to 0.3315 ns over all 45. All three limits at once (`wworst`): -0.5198 to 0.4569 ns. The largest measured absolute shift is 0.5198 ns. The duty shifts print as 0.0000 ns at both 30 % and 70 % across all 45 corners. The 44 passes use the deck’s 5 ps floor for duty and feedback control (Decision 1). The `d_fb` control moved by at most 0.77 ps. Decision 2 interprets the reciprocal ramp slope `dtdv_worst`. The threshold model's check residual (measured minus predicted `d_ref` at `wworst`) is negative at all 44 measured corners, from -120.73 to -73.73 ps — the model over-predicts the delay at every one of them, a systematic offset this record does not explain; `vth_off` spans -0.1399 … +0.1880 V.

**Measured miss 1 — negative delay under the combined limits.** Seven of
the nine `fs` corners have a negative `wworst/p0` delay, from -218.7 to
-4.4 ps. At those corners the detector acts before REF rises through
mid-rail, violating the manifest’s `d_ref ≥ 0` guard. The other two corners
are both at 125 °C. At 2.97 V, `d_ref` is +26.5 ps. At 3.30 V it is
unmeasured. Every measured shift relative to the ideal drive is within 1 ns.

**Recorded miss 2 — the zero-offset charge-secant check, at an unestablished charge resolution (Decision 2).** `reference_input_gain` (6 graded pairs): `kd`, the zero-offset secant ΔQ/400 ps, is 0.5724 … 1.1650× its value at the ideal reference; 3 of 6 fall outside ±20 %, at ff/-40C/3.63V `edge5ns`, ff/-40C/3.63V `worst`, typical/27C/3.30V `worst`. The campaign's own question — does a legal reference degrade the gain the loop's bandwidth depends on — is not answered by these verdicts.

**The unmeasured corner.** The batch logs for `fs_125c_3.30v` report
`d_ref` target and `width_up` trigger out of interval for both `wlevel`
and `wworst`. The other four waveforms at this corner produced `d_ref`.

**Feedback-control erratum.** All six `p0` logs at `fs`/125 °C/3.30 V
report a feedback delay. The ideal `d_fb` is 344.334 ps. The published
`dfb_dev_max_s` uses successful `p0` points with a measured `d_fb`. Missing
`d_ref` excluded `wlevel` (344.273 ps) and `wworst` (344.710 ps). The latter has the
largest deviation from ideal. [Published corner verdict](../../sim/reference-input-contract/corners/20261221-053627-de47ed5/reference_input_verdict.csv#L26) · [Ideal log](../../sim/reference-input-contract/corners/20261221-053627-de47ed5/fs_125c_3.30v_wideal_p0.log) · [Levels log](../../sim/reference-input-contract/corners/20261221-053627-de47ed5/fs_125c_3.30v_wlevel_p0.log) · [Combined-limit log](../../sim/reference-input-contract/corners/20261221-053627-de47ed5/fs_125c_3.30v_wworst_p0.log)

| Feedback control sample | Waveforms | Waveform at maximum | Maximum deviation from ideal (ps) |
|---|---:|---|---:|
| Published complete points | 4 | `wedge` | 0.016 |
| All feedback logs | 6 | `wworst` | 0.376 |

The maximum over all six logs is within the control bound. At this corner
1 % of the ideal `d_ref` is 3.82 ps, so the 5 ps floor sets that bound.
The two missing reference delays still determine the corner’s failing verdict.

A two-point local diagnostic repeated those transients with the batch record’s
frozen netlist, manifest, gf180mcuD PDK revision and staged init. The local
ngspice-47 build reports the same creation date (2026-12-07 11:16:27 UTC)
and solver (SPARSE 1.3). The only added deck commands were
`set wr_singlescale` and `wrdata trace.tsv v(ref) v(up)` after the transient.
Both runs reproduced the failed measures, the row counts (7110 and 7154),
and the printed feedback delays (344.273 and 344.710 ps respectively).

In both traces, UP starts at 3.30 V and stays above the 1.65 V threshold
through the first REF rising edge. REF rises through mid-rail at 20.1, 60.1
and 100.1 ns. UP rises through it only twice, at 60.4883 and 100.4883 ns
for `wlevel` and at 60.1045 and 100.1045 ns for `wworst`. The deck asks
for UP’s third rise. The batch record therefore still has two missing
delays.

**Cause: the `UP` latch's DC state (2026-12-25).** `UP` is the output of a
cross-coupled NAND `srlatch`, which has two stable states while both of its
inputs are inactive, and the deck does not say which one the DC operating point
takes. In the committed logs the initial solution has `up` = 3.3 V at exactly
these 2 of 288 points; the other four waveforms at this corner and the
`wlevel`/`wworst` points at 2.97 V and 3.63 V start at `up` = 0, so the outcome
is not monotonic in supply. `UP` is then already high at REF's first edge and
the fixed `rise=3` index has no third rise to time.

Two local diagnostics support this, neither of them record evidence:

- **UP/DN pinned.** The two points were re-run with one deck line added,
  `.ic v(up)=0 v(dn)=0`, and `rise=3` unchanged. Both initial solutions then
  give `up` = `dn` = 0, and `d_ref` is +388.3 ps (`wlevel`) and +4.5 ps
  (`wworst`), shifts of +0.0062 ns and -0.3777 ns from the recorded ideal
  value ([values](../../sim/reference-input-contract/diagnostics/20261225-fs-ic-pinned.csv)).
  Host: local ngspice-47 (`47p1` install), PDK `f6eeac7`, DUT netlist
  identical to the record's snapshot.
- **Re-timed at `rise=2`** with no `.ic`
  ([values](../../sim/reference-input-contract/diagnostics/20261225-fs-retimed.csv)),
  which agrees to within 2 fs. It is a cross-check for these two traces only:
  a fixed index of either value still depends on the startup state, so
  `rise=2` is not a deck fix.

**Pinning is a diagnostic, not the deck fix.** `UP` high with `DN` low is a
legitimate idle state of this detector: the latch holds it until the next `FB`
edge raises `DN` and the reset clears both. `.ic v(up)=0 v(dn)=0` removes that
startup state instead of measuring correctly from it. The fix belongs in the
measurement: select the `UP` edge relative to the `REF` edge being timed
(allowing for the negative `d_ref` at `fs`), or add an explicit reset pre-roll
before the measured cycles, so that the result does not depend on which state
the DC solution picks.

The circuit, measurement statements, manifest settings and guards are
unchanged. The live deck and manifest wording now reflect the evidence limits.
The frozen snapshot retains the original stimulus and its recorded digest.
A superseding measurement record would require a startup-independent trigger
and a rerun of all 288 points. Decision 7 gives the disposition of the
existing record.

The earlier local capture retains the first sample of each 1 ns bin, both
samples bracketing each mid-rail crossing of either signal, and the final
sample. [Diagnostic waveforms](../../sim/reference-input-contract/diagnostics/20261221-fs-startup.csv)

## Decision

**1. The 25 MHz sweep measures the change in open-loop REF-to-UP delay.**

- **Edge rate.** At the 5.00 ns edge limit the shift ranges from −0.2538 to
  +0.3315 ns across all 45 corners, within the 1 ns comparison.
- **Duty.** At each of 45 corners, both the 30 % and 70 % delays equal
  the printed 50 % delay. The deck grades duty and the feedback control
  against the larger of 1 % of the ideal `d_ref` and 5 ps. The 45 unfloored
  limits span **2.228–4.978 ps**, so the 5 ps grading floor sets the bound
  everywhere. The record gives no timestep convergence result establishing
  differential timing accuracy at 5 ps. The **unfloored duty criterion remains open**
  until differential timing converges below each corner’s limit.
- **Levels.** The measured shifts span +0.0035 to +0.0185 ns at 44 corners.
  The record lacks a delay at `fs_125c_3.30v`. Pinning `UP` and `DN`
  in a local diagnostic gives a +0.0062 ns shift there.

**All three limits at once.** The measured shift from ideal ranges from
−0.5198 to +0.4569 ns, within the 1 ns bound. These also are the signed
extrema across all measured zero-offset waveform variants on the grid.
The `wworst` identifier denotes the tested combination of limits. At
`ff`/125 °C/2.97 V the single-limit edge shift is +60.623 ps and the
combined-limit shift is +8.868 ps. The measured extrema apply to the sampled
variants. The threshold model fits the
ideal and 5 ns full-swing edges. At the reduced swing of `wworst`, its
predicted shift is `shift_worst_s - vth_model_resid_s`, since the CSV
defines the residual as measured delay minus predicted delay. Prediction and
measurement have **opposite signs at 9 of 44 measured corners**. At
`typical`/27 °C/3.30 V the model predicts +23.515 ps and the measured shift
is −70.602 ps. [Per-corner shifts and model residuals](../../sim/reference-input-contract/corners/20261221-053627-de47ed5/reference_input_verdict.csv)

At all eight measured `fs` corners the fitted below-mid-rail threshold is
consistent with the observed shift to an earlier sampling instant. The
manifest applies its separate `d_ref ≥ 0` sanity check to the signed delay
from the REF mid-rail crossing to UP assertion. Seven `fs` corners fail
this guard because UP rose before REF reached mid-rail. At `fs`/125 °C/3.63 V
the fit predicts a delay of +89.4 ps while the log measures −4.4 ps. [Combined-limit log](../../sim/reference-input-contract/corners/20261221-053627-de47ed5/fs_125c_3.63v_wworst_p0.log)

**Stimulus checks.** Across all 288 logs, the measured 10–90 % edge times
(`slew_ref`) span **0.16–5.00 ns**. The mid-rail high times (`thigh_ref`)
span 12–28 ns out of 40 ns, giving **30–70 %** duty. These extrema meet the
contract. The [manifest](../../sim/reference-input-contract/testbench/tb.json)
allows up to **5.1 ns** and **29.5–70.5 %** duty. A guard pass alone can
therefore admit an out-of-contract waveform.

**Detector gain at a legal reference remains unresolved.** Three of six
zero-offset charge-secant checks fall outside ±20 % and three pass. Both groups need charge convergence
(Decision 2). The Levels line in `spec/pll.md` is **measured at 44 of 45
corners, unmeasured at 1**. #499 retains the closed-loop question.

The 1 ns comparison puts the open-loop delay shifts on the scale of the
closed-loop Lock criterion. The spec allocates no share of that limit to the
reference waveform. DR-012 recorded a settled static phase of 1.049 ns at
`typical`/−40 °C/3.63 V on rule-selected band 6 with open_pdks `c6d73a3`
and an M2/M3 loop-filter capacitor. At 15 further corners on that historical
grid the error was above 1 ns and still decaying, so those measurements are
upper bounds. The current design's settled result remains open pending the
reviewed baseline tracked by #1256. [Historical measurement](../../sim/supply-sensitivity/corners/20260901-155456-46b92f8/supply_steady.csv#L62) · [Lock time evidence](../pll.md#lock-time)

**2. The ideal-reference qualification on jitter and spur remains in force.**
DR-019 Amendment A2 and DR-027 Decision 3 scope the premise to records that
report a jitter or spur number and drive REF. The open-loop supply-ripple
measurement uses a free-running VCO at fixed `Vctrl`. The reference-input
campaign varies REF and reports delays, pulse widths, charge and derived
quantities. The bench measures **open-loop `UP` timing** relative to the REF
mid-rail crossing.
At 25 MHz the largest absolute shift in `d_ref` among the measured points is
**0.5198 ns**.

The historical record and CSV notes also interpret the shift as a displacement
of locked reference-to-output phase. Here `Vctrl` is clamped at 1.65 V and
an independent source drives FB. A closed charge-pump loop settles where
net charge per cycle balances. The charge response to legal drives remains
unresolved (below). #499 retains the locked-phase displacement question.
[Frozen stimulus and DUT](../../sim/reference-input-contract/netlist-snapshots/20261221-053627-de47ed5.spice)

**Ramp-crossing estimate.** For the combined-limit linear ramp,
`dtdv_worst = 1 / slope_ref` is **2.870–3.507 ns/V** across the 44
reported entries. This is the magnitude of the change in the time at
which the applied ramp crosses a fixed voltage, per volt of small additive
input perturbation. The calculation uses the REF swing and 10–90 % rise
time alone. Measuring the detector’s own timing sensitivity would require
perturbing REF voltage and observing the change in `UP` timing. That
measurement is owed on the combined-limit linear ramp. The edge-time limit
bounds average 10–90 % slew, so it defines no worst local slew over all
legal edges. The
record’s description of this column as a detector AM-to-PM coefficient
overstates the evidence. The reference-source exclusion still applies, and
the numeric reference-jitter limit remains unowned (DR-019, DR-027).
[Per-corner ramp estimates](../../sim/reference-input-contract/corners/20261221-053627-de47ed5/reference_input_verdict.csv)

**The open-loop delay bound is nominal-skew only.** The measured shifts and the fitted
threshold offsets (`vth_off` −0.140 … +0.188 V) come from a sweep with
`sw_stat_mismatch = 0`. It carries no mismatch allowance. #15's Monte Carlo
covers the charge pump, not the `REF` input path, so wherever this file or
another document cites the bound, it says nothing about a mismatched part.
**The bound does not cover detector gain, and no gain result in this record
is established, failing or passing.** `kd` is a secant of charge against
applied offset, taken about zero offset. It is not shown to be the gain at
the locked loop’s operating point: at `typical`/27 °C/3.30 V with ideal drive
the endpoints are −2.69833 fC (−200 ps) and −0.0805619 fC (+200 ps), so they
do not bracket charge balance. A locked-loop gain claim needs resolved charge,
the charge-balance phase located at the relevant `Vctrl`, and the local slope
verified there. Each `kd` is the difference of two
`qnet` values over 400 ps (2.6 fC for the `typical`/27 °C/3.30 V ideal
drive), and each ratio uses four. The 90 duty-versus-ideal zero-offset pairs
have the same printed `d_ref`, `d_fb`, `width_up` and `width_dn`, yet their
`qnet` differs by up to 0.7313 fC, 28 % of that signal. The cause of that
difference remains open, as does the dependence of `qnet` on the integration
step. The shipped bench integrates once over both reference cycles, so it
gives no per-cycle charge.
Nothing therefore establishes that the scatter cancels
inside a near pair, whose two runs place their FB edges, and so their time
steps, differently. The 3 failing and the 3 passing verdicts stand on the
record as recorded, and neither set is carried here as a statement about the
detector: whether a legal slow-edge reference changes `kd`, in which direction
and by how much, is open. This record draws no loop-bandwidth, damping,
stability or spur consequence from these ratios. Owed with #499: a near-pair
run with `qnet` measured per cycle and the step ceiling and tolerances varied
until the charge is resolved. #499 holds the exposure.
The rows of `spec/pll.md` keep their limits and the reference-source
exclusion keeps its wording (operator ruling, 2026-12-31). The row 7 spur miss
(−49.69 dBc against ≤ −55 dBc, 11 of 45 corners, repair #1255) and the row 9
historical static-phase miss (Decision 1, repair #1256) are disclosed.

**3. DR-039’s cross-version comparison extends to the six pilot
`d_ref` measurements only.** Each pilot job reproduced pinned-local
ngspice-46 `d_ref` at its own coordinate (`typical` or `ff`, −40 °C,
three supplies, `wedge/p0`). DR-028’s quarantine applies to all grid
executions, including the six at the pilot coordinates, to both charge
quantities (`qnet`, `qnet2`) and to the other campaigns. The integration
convention is shared with `sim/pfd-deadzone`. Cross-campaign charge
comparability needs separate evidence under DR-028, with charge convergence
as described in Decision 2. At the anchor
point `typical_-40c_3.30v_wideal_p0` the grid log reports `d_ref` 2.77907e-10 s, `d_fb` 2.55367e-10 s, `width_up`
1.40627e-09 s, `width_dn` 1.42716e-09 s, `qnet2` −3.13061e-15 C, `qnet`
−1.56530e-15 C against the six values DR-035 recorded on the pin, agreeing to
the six significant digits in the raw anchor log — an observation for #549.
DR-028 Decision 3 applies unchanged everywhere else. A matching banner remains
necessary and not sufficient (DR-039 §"What this does not show").

**4. Build provenance of the grid.** The executor note lists job IDs,
hosts, ngspice-47 banners and solvers for all 288 grid jobs.
The pilot and grid share six coordinates and zero job IDs. The retained
build details identify the six pilot executions. The grid’s attribution to
the 2026-12-07 simulator build and the 2026-12-15 image comes from the
minting host’s inspection of the grid jobs’ environment files. Those files
are absent from the tree. The grid can be cited as a standalone record
on open_pdks `f6eeac7`. [Executor note](../../sim/BATCH-EXECUTOR-IDENTITY-2026-12-21.md)

**5. Process disclosure.** The grid's first submission on 2026-12-21 was premature: a command meant only to print the plan carried `--batch-apply`, and spent 18 single-core jobs before it was stopped. Nothing was minted from it. The pilot then passed 6 of 6, ending at 05:54:57 UTC. The second grid attempt began at 05:56:35 UTC under the same reservation. The minting attempt replayed 31 points through the harness's parser and qualification gate: 15 collected from the premature first attempt and 16 collected from the second, post-pilot attempt. The remaining 257 points were simulated by the minting attempt. The 15 replayed points from attempt 1 preceded the required pilot; 18 jobs in total launched before it. The record gives the attempt timestamps, and the accounting is in `sim/BATCH-EXECUTOR-IDENTITY-2026-12-21.md`.

**6. What this record does not decide.** #499 owns the `REF` contract's
disposition, including whether the closed loop meets its lock and phase
limits with the legal drives that missed the zero-offset charge-secant check; #549's cross-version overlap
bound is a separate question for which the anchor-point observation above is
one data point, not an answer; the numeric reference-jitter limit stays
unowned (DR-019, DR-027); and no requirement, threshold or ratified number in
`spec/pll.md` moves.

The market review compares input levels as fractions of each input supply.
GF180 specifies low ≤0.2 and high ≥0.8 of VDD (≤0.66 V and ≥2.64 V at
3.30 V). The ICS501 specifies ≤0.65 V and ≥2.65 V at 3.30 V. TI’s CDCE913
accepts low ≤0.3 and high ≥0.7 of its 1.8 V input supply. This campaign's
levels sweep passed at 44 of 45 corners across the 2.97/3.30/3.63 V supplies,
with one unmeasured corner. For a linear full-swing ramp the GF180 5 ns
10–90 % edge limit corresponds to 3.75 ns at 20–80 %, compared with the
CDCE913's 3 ns maximum at 20–80 %. The GF180 30–70 % mid-rail duty target
is wider than the CDCE913's 40–60 % window. The 25 MHz open-loop sweep
printed equal delays at both duty extremes and 50 % duty. The 5 ps grading
floor leaves the 1 % criterion open (Decision 1). The lower reference-frequency
limit is the GF180 range advantage at 1 MHz, compared with 8 MHz for the CDCE913 PLL and
2 MHz for the ICS501 clock input. Both parts extend above 25 MHz. These
interface comparisons leave the closed-loop question and the contract's
disposition with #499 and the operator. [Market review and datasheet references](https://github.com/2AMLogic/gf180-pll/pull/1205#issuecomment-7905910708)

### 7. Startup state and the missing crossings

Classify the absent third UP rises as startup behavior of the simulated PFD
and retain the two missing delays as a coverage miss (#1260). The operator
accepted the 286/288 record on 2026-12-31. [Ruling on #680](https://github.com/2AMLogic/gf180-pll/issues/680#issuecomment-8262821526)

Grouping the 288 committed batch logs by the initial `UP` voltage relative to
each point's own mid-rail gives the following counts. `DN` starts low in
both groups. At the same `fs`/125 °C/3.30 V corner, the ideal pulse is a
low-start control. Its third REF rise at 100.1 ns gives a measured
`d_ref` of 382.126 ps. [Ideal log](../../sim/reference-input-contract/corners/20261221-053627-de47ed5/fs_125c_3.30v_wideal_p0.log) · [Levels log](../../sim/reference-input-contract/corners/20261221-053627-de47ed5/fs_125c_3.30v_wlevel_p0.log) · [Combined-limit log](../../sim/reference-input-contract/corners/20261221-053627-de47ed5/fs_125c_3.30v_wworst_p0.log)

| Initial UP | Batch points | With `d_ref` | With `width_up` |
|---|---:|---:|---:|
| Low | 286 | 286 | 286 |
| High | 2 | 0 | 0 |

For both high-start points, UP is already asserted when the first REF
edge arrives. The first FB edge sets DN and the shared reset clears the
latches. In the local traces UP first **falls** through mid-rail at 22.32 ns. It rises on
each of the next two cycles. The third REF edge therefore has a response
even though the 140 ns transient contains only two UP rises. Timing that
response gives +388.3 ps for `wlevel` and +4.5 ps for `wworst`. The
low-start diagnostic at the same two points times the third UP rise and
agrees within 2 fs. [Startup traces](../../sim/reference-input-contract/diagnostics/20261221-fs-startup.csv) · [Low-start comparison](../../sim/reference-input-contract/diagnostics/20261225-fs-ic-pinned.csv)

For the Reference input row, a rising REF edge can arrive while UP is
already high, so a fresh UP transition on the first edge cannot be assumed.
The batch record supports the levels and combined-limit delay shifts at
44 of 45 corners. It reports `Overall: ERROR` and six failed coverage
checks. Closed-loop acquisition and phase under these drives still require
the separate measurements in #499.

Replay the log counts and the diagnostic crossings from the repository root.

```sh
python3 -m unittest spec/tests/test_dr045_evidence.py -k startup
```

## Alternatives considered

- **Extend the transient while retaining `rise=3`.** For a latch that
  starts high and then pulses once per cycle, the third UP rise belongs to
  the fourth REF edge. Pairing it with the third REF edge would add a 40 ns
  period to the reported delay.
- **Wait for a single-attempt run before landing anything.** Rejected: the
  harness re-admits completed points through the same parser and qualification
  gate, discloses each one on the record, and the alternative is re-paying for
  evidence already taken on the same executor.
- **Land the pilot as the result.** Rejected: six points of one waveform
  variant at one corner family discharge nothing the row states; `tb.json`'s
  288-point guard refuses it and is right to.
- **Generalise the relaxation from the anchor-point agreement.** Rejected for
  the reason DR-039 gives: one deck, six points and one quantity (plus one
  point on five more) do not bound another deck's divergence.
- **Relax the quarantine outright because both sides now print `ngspice-47`.**
  Rejected: the banner is shared by the patched and unpatched builds and by
  the build this repository's text calls a pin; a version string is not an
  overlap.

## Consequences

- `spec/pll.md`'s Reference input row and table cite record 20261221-053627-de47ed5 for
  levels, edge rate and duty; the requirement text and every threshold are
  unchanged.
- `sim/lib/check-ref-drive-claims.sh` names this record in its `REARGUED`
  table for `reference-input-contract` (rule 5).
- The operator accepted the incomplete grid under #680. #499 owns the
  closed-loop contract decision, and #549 owns the separate overlap question.
- Bad consequence, stated plainly: the Levels line is measured at 44 of 45 corners and **unmeasured in the record at one** (`fs_125c_3.30v`), because the third UP rise required by the `rise=3` measure is absent (measured only as a local diagnostic); the store manifests are lost; the missing measurements give the record its `Overall: ERROR` verdict. Six minimum-coverage checks fail, seven measured delays fail the `d_ref ≥ 0` guard, and three of six zero-offset charge-secant checks are recorded as failing at an unestablished charge resolution. The contract remains open. The minting host reported the 2026-12-07 ngspice-47 build for all grid jobs (Decision 4). Of 31 replayed points, 15 were collected before the pilot passed. The campaign bounds the *shift of the sampling instant* in open loop at 25 MHz.
- The campaign adds a new [run record](../../sim/reference-input-contract/records/20261221-053627-de47ed5.md)
  and its [frozen netlist snapshot](../../sim/reference-input-contract/netlist-snapshots/20261221-053627-de47ed5.spice).
  The snapshot contains the exported DUT and the stimulus used for that run.
