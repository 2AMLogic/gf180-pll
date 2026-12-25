# DR-045: The Reference input contract is run over all 288 points on the deployed ngspice-47 batch executor — 44 of 45 corners pass, 1 unmeasured; the manifest's `d_ref ≥ 0` guard is missed at 7 points and the gain slice records 3 of 6 misses at an unestablished charge resolution; the ideal-reference premise is re-argued for a campaign that now holds a record, and DR-039's one-quantity relaxation is re-established on the newer build for the six overlap points only

- **Status**: proposed, drafting for operator ratification via PR review — the
  same route DR-007, DR-009 … DR-044 record (a builder drafts the record on the
  evidence; the operator's PR approval is the ratifying act). Status stays
  `proposed` until that approval and merge.
- **Date**: 2026-12-21
- **Decided by**: Builder agent, issue #680
- **Revises**: DR-019 (the status of the Reference input row's three electrical
  lines, and the ideal-reference premise its Amendment A2 narrowed), DR-035
  (Decisions 2, 4 and 6: all 288 points were executed and the record reports
  `Overall: ERROR` with 286 completed points), DR-039 (Decision 3's relaxation, re-established for six points only
  on a newer executor build; Decisions 4 and 5, advanced by this record).
  #680 remains open for the unmet 288-point measurement criterion. Each earlier
  decision record gains a pointer here.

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
- Composition: the 45-point mandated PVT grid (5 MOS bundles × 3 temperatures × 3 supplies) at the lock point for all six `REF` waveform variants (270 points), plus the 18-point detector-gain near pair (±200 ps at `wideal`, `wedge`, `wworst`; `ss`/125 °C/2.97 V, `typical`/27 °C/3.30 V, `ff`/−40 °C/3.63 V). 31 points were replayed from earlier attempts on this host and executor (15 from before the pilot, 16 from after it), and 257 were simulated by the minting attempt; the record discloses the split. The two unmeasured points are `fs_125c_3.30v_wlevel_p0` and `fs_125c_3.30v_wworst_p0`.
- **Executor identity, as observed at minting and not verifiable from this tree** (the per-job `ngspice.env` files are not committed): the 288 jobs represented in the record (31 replayed and 257 freshly simulated) supplied collected `ngspice.env` files naming `Mon Dec  7 11:16:27 UTC 2026`, image `2026-12-15T03:25:41Z`, PDK `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, init `d6efd5b2…`; every one exited 0 with no timestep diagnostic. Only the six pilot jobs are tabulated with their identity in the executor note.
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
or 15.625 % and 0.625 % of those periods, respectively. The grid ran
at 25 MHz only.

**Result.** **Per-corner verdict** (`reference_input_verdict`, 45 rows): **44 pass, 1 FAIL**. The failing row has blank levels and combined-limit shifts. Levels (`wlevel`): `d_ref` shifts by 0.0035 to 0.0185 ns over the 44 corners where it is measured. Edge rate (`wedge`, 5.00 ns between 10 % and 90 % of the swing at 25 MHz): -0.2538 to 0.3315 ns over all 45. All three limits at once (`wworst`): -0.5198 to 0.4569 ns. The largest measured shift is 0.5198 ns, 2× inside the 1 ns bound. Duty: 0.0000 ns at 30 % and 0.0000 ns at 70 %, against the 5 ps resolution floor applied at every corner — the rising-edge-only argument holds at every corner. The `d_fb` control moved by at most 0.77 ps. `dtdv_worst` spans 2.870e-09 … 3.507e-09 s/V; the threshold model's check residual is at most 120.73 ps; `vth_off` spans -0.1399 … +0.1880 V.

**Measured miss 1 — negative delay under the combined limits.** Seven of
the nine `fs` corners have a negative `wworst/p0` delay, from -218.7 to
-4.4 ps. At those corners the detector acts before REF rises through
mid-rail, violating the manifest’s `d_ref ≥ 0` guard. The other two corners
are both at 125 °C. At 2.97 V, `d_ref` is +26.5 ps. At 3.30 V it is
unmeasured. Every measured shift relative to the ideal drive is within 1 ns.

**Recorded miss 2 — the detector-gain check, at an unestablished charge resolution (Decision 2).** `reference_input_gain` (6 graded pairs): `kd` is 0.5724 … 1.1650× its value at the ideal reference; 3 of 6 fall outside ±20 %, at ff/-40C/3.63V `edge5ns`, ff/-40C/3.63V `worst`, typical/27C/3.30V `worst`. The campaign's own question — does a legal reference degrade the gain the loop's bandwidth depends on — is not answered by these verdicts.

**The unmeasured corner.** The batch logs for `fs_125c_3.30v` report
`d_ref` target and `width_up` trigger out of interval for both `wlevel`
and `wworst`. The other four waveforms at this corner produced delays.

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

The committed deck, manifest and record are unchanged, and the record's counts
and `Overall: ERROR` stand. Turning these two points into record evidence means
changing the deck that way and re-running all 288 points, since a two-point run
is not a record of this campaign; #680 holds that.

The earlier local capture retains the first sample of each 1 ns bin, both
samples bracketing each mid-rail crossing of either signal, and the final
sample. [Diagnostic waveforms](../../sim/reference-input-contract/diagnostics/20261221-fs-startup.csv)

## Decision

**1. The three electrical lines of the Reference input row are measured, and
read as follows.** **Edge rate**, graded against the 1 ns static-phase bound of the Lock criterion: **met at all 45 corners** (-0.2538 to 0.3315 ns). **Duty**, graded against the falsifiable form of the row's rising-edge-only argument (1 % of the ideal-reference delay with a 5 ps resolution floor): **met at all 45 corners**; the argument is confirmed, not merely restated. The 5 ps floor is the deck's grading, not a change to the row's criterion: every recorded duty shift is zero, so the unfloored form (≤ 1 % of `d_ref`) is met too. **Levels**: **met at the 44 corners where the shift is measured** (0.0035 to 0.0185 ns) and **unmeasured in the record at `fs_125c_3.30v`** (the local diagnostic with `UP`/`DN` pinned gives +0.0062 ns there). **All three limits at once** stays inside the 1 ns bound at every measured corner (-0.5198 to 0.4569 ns), but at 7 of the 9 `fs` corners the detector acts before the reference's mid-rail crossing and the manifest's `d_ref ≥ 0` guard **fails** — a measured miss, kept on the record. That guard is a deck sanity check and not a spec limit: its sign follows from timing at mid-rail, and one input-threshold/slope mechanism (`vth_off` -0.140 V at `fs`, +0.188 V at `sf`) sets the sign of the shift both ways, inside the graded 1 ns bound. **Detector gain at a legal reference is not established**: the record grades 3 of 6 gain checks as failing ±20 % and 3 as passing, and neither outcome is resolved (Decision 2). The stimulus guards held at every executed point (measured `slew_ref` ≤ 5.00 ns, `duty_ref_pct` 30–70 %). `spec/pll.md`'s Levels line therefore reads **measured at 44 of 45 corners, unmeasured at 1**, and the row stays open there until #499 disposes of it; no threshold is relaxed to make anything pass. **Each "met" and "inside the 1 ns bound" above is about the reference term alone.** The whole 1 ns Lock-criterion figure is used as the comparison for the reference-induced shift; this does not show the loop meets the criterion with that reference. The loop's own settled static phase error is a separate term at the same detector input, no record sums the two, and that term already exceeds 1 ns (1.049 ns at `typical`/−40 °C/3.63 V, DR-012; 15 further corners exceed it while still decaying, so those values are upper bounds). No share of the 1 ns figure is allocated to the reference term, so "met" states no margin; allocating one is a spec change this record does not make.

**2. The ideal-reference premise is re-argued, and survives for sampling-instant displacement only.** The premise that
does work in `spec/pll.md` is that *every jitter and spur number in the file is
the block's own contribution, measured or derived against an ideal reference*
(DR-019; narrowed by DR-027 Decision 3 and DR-019 Amendment A2 to "no record
that reports a jitter or spur number was measured against a varied
reference"). `sim/reference-input-contract` is a deck that varies the
reference waveform and now holds a record, so the premise has to be argued for
it rather than assumed. It holds, for three reasons that can each be checked
against the record: (a) the campaign reports **no jitter number and no spur
number** — its quantities are set delays, pulse widths, per-cycle charge at the
detector, a detector gain and an input-side coefficient; (b) it is **open
loop** (the control node is held by an ideal source, FB is an idealised
buffered edge), so a `dphi_shift` is a displacement of the sampling instant,
not a settled loop error, and it is graded against a *phase* bound, not a
jitter or spur line; (c) the reference-source-quality **exclusion is unchanged**
— the record supplies the input side of it (`dtdv_worst`, the AM-to-PM
coefficient an integrator needs) and does not convert it into an output-referred
jitter limit, which remains unowned exactly as DR-019 and DR-027 left it. What
this record adds to the premise is a bound rather than a new exemption: a
reference inside the contract displaces the sampled instant by at most
**0.5198 ns** across the points with a measured shift at 25 MHz, which is the quantity every
jitter and spur row's "ideal reference" was implicitly assuming to be zero.
**That bound is nominal-skew only.** The shift follows the input path's trip
point (`vth_off` -0.140 … +0.188 V), and the sweep runs with
`sw_stat_mismatch = 0`. It carries no mismatch allowance. #15's Monte Carlo
covers the charge pump, not the `REF` input path, so wherever this file or
another document cites the bound, it says nothing about a mismatched part.
**The bound does not cover detector gain, and no gain result in this record
is established, failing or passing.** Each `kd` is the difference of two
`qnet` values over 400 ps (2.6 fC for the `typical`/27 °C/3.30 V ideal
drive), and each ratio uses four. The 90 duty-versus-ideal lock-point pairs
have the same printed `d_ref`, `d_fb`, `width_up` and `width_dn`, yet their
`qnet` differs by up to 0.7313 fC, 28 % of that signal. The term behind that
difference is **not identified**. A one-corner local probe
(`ff`/−40 °C/3.30 V, lock point, 20 ps step ceiling;
[values](../../sim/reference-input-contract/diagnostics/20261225-qnet-per-cycle-probe.csv);
not record evidence) split the window into its two reference cycles. It found
that the charge of two nominally identical cycles of one run differs by up to
0.62 fC, and that which cycle carries the larger value changes with duty. That
is not a steady per-cycle charge set by duty. It is consistent with
integration-step dependence, but the step ceiling was not successfully varied,
so this is not shown. The probe ran three waveforms in one local
ngspice-47 process on the frozen DUT netlist, altering the `REF` pulse between
transients; the repeat at a 5 ps ceiling ran out of time on a loaded host.
Half of its two-cycle integral, which is the record's `qnet`, matches the
record to six digits for the 30 % and 70 % duty points (−0.670 and
−0.604 fC) but not for the ideal pulse (−0.317 fC against +0.062 fC), at an
identical printed `d_ref`. Nothing therefore establishes that the scatter cancels
inside a near pair, whose two runs place their FB edges, and so their time
steps, differently. The 3 failing and the 3 passing verdicts stand on the
record as recorded, and neither set is carried here as a statement about the
detector: whether a legal slow-edge reference changes `kd`, in which direction
and by how much, is open. This record draws no loop-bandwidth, damping,
stability or spur consequence from these ratios. Owed with #499: a near-pair
run with `qnet` measured per cycle and the step ceiling and tolerances varied
until the charge is resolved. #499 holds the exposure, and `spec/pll.md`'s
period-jitter and reference-spur rows are marked accordingly.

**3. DR-039 Decision 3's relaxation is re-established on this executor for the
six pilot points only.** `d_ref` of `sim/reference-input-contract` at the six
`typical`/`ff`, −40 °C, three-supply `wedge`/`p0` points, as measured on the
ngspice-47 executor tabulated for the pilot, is **not** quarantined from
pinned-local `d_ref` taken on ngspice-46. It does not extend to the other
points of record 20261221-053627-de47ed5, whose executor identity is not
committed. Everything else DR-039 left in force stands: no other campaign
gains anything; the charge quantities (`qnet`, `qnet2`) are covered by no
relaxation. At the one anchor point `typical_-40c_3.30v_wideal_p0` this
executor returns `d_ref` 2.77907e-10 s, `d_fb` 2.55367e-10 s, `width_up`
1.40627e-09 s, `width_dn` 1.42716e-09 s, `qnet2` −3.13061e-15 C, `qnet`
−1.56530e-15 C against the six values DR-035 recorded on the pin, agreeing to
the six significant digits in the raw anchor log — an observation for #549.
DR-028 Decision 3 applies unchanged everywhere else. A matching banner remains
necessary and not sufficient (DR-039 §"What this does not show").

**4. The record's comparability limits, stated on its face.** It was executed
on ngspice-47, not on the build `sim/README.md`'s pin
text names, and on `f6eeac7`. The build date (2026-12-07), image and per-job
identity are committed only for the six pilot points; for the other 282 they
rest on the minting-time observation above and cannot be checked from this
tree. It may be cited as evidence on its own terms. It
may be compared with ngspice-46-era `d_ref` of this campaign only at the six
overlap points above. It may not be composed point-for-point with another campaign's
batch numbers, and it is not a statement about any other deck.

**5. Process disclosure.** The grid's first submission on 2026-12-21 was premature: a command meant only to print the plan carried `--batch-apply`, and spent 18 single-core jobs before it was stopped. Nothing was minted from it. The pilot then passed 6 of 6, ending at 05:54:57 UTC. The second grid attempt began at 05:56:35 UTC under the same reservation. The minting attempt replayed 31 points through the harness's parser and qualification gate: 15 collected from the premature first attempt and 16 collected from the second, post-pilot attempt. The remaining 257 points were simulated by the minting attempt. The 15 replayed points from attempt 1 preceded the required pilot; 18 jobs in total launched before it. The record gives the attempt timestamps, and the accounting is in `sim/BATCH-EXECUTOR-IDENTITY-2026-12-21.md`.

**6. What this record does not decide.** #499 owns the `REF` contract's
disposition, including whether the closed loop meets its lock and phase
limits with the legal drives that missed the detector-gain check; #549's cross-version overlap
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
is wider than the CDCE913's 40–60 % window; the measured duty result is
at 25 MHz in open loop. The lower reference-frequency limit is the GF180
range advantage at 1 MHz, compared with 8 MHz for the CDCE913 PLL and
2 MHz for the ICS501 clock input. Both parts extend above 25 MHz. These
interface comparisons leave the closed-loop question and the contract's
disposition with #499 and the operator. [Market review and datasheet references](https://github.com/2AMLogic/gf180-pll/pull/1205#issuecomment-7905910708)

## Alternatives considered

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
- #680 retains its 288-point measurement acceptance criterion (286 completed,
  six coverage checks failed) pending operator disposition. #499 owns the
  closed-loop contract decision, and #549 owns the separate overlap question.
- Bad consequence, stated plainly: the Levels line is measured at 44 of 45 corners and **unmeasured in the record at one** (`fs_125c_3.30v`), because the third UP rise required by the `rise=3` measure is absent (measured only as a local diagnostic); the store manifests are lost; the missing measurements give the record its `Overall: ERROR` verdict. Six minimum-coverage checks fail, seven measured delays fail the `d_ref ≥ 0` guard, and three of six gain checks are recorded as failing at an unestablished charge resolution. The contract remains open. The evidence was taken on one executor build (ngspice-47, 2026-12-07) that `sim/README.md`'s pin text does not name; 15 of its 31 replayed points were collected before the pilot passed; and the campaign is open loop and at 25 MHz only, so it bounds a *shift of the sampling instant*, not a closed-loop error and not behaviour at slower references.
- No schematic, netlist, layout or `sim/` evidence record changes.
