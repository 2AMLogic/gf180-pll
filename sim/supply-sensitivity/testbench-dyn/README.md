# `supply-sensitivity` step/ramp — the batch manifest, and the `rlk` re-lock profile

This directory is the **supply step and ramp** half of `sim/supply-sensitivity`
(`#14` criterion 3): one transient that carries a fast +10 % supply step and a
slow ramp across the whole ratified ±10 % range, at the three corners the
campaign's predecessor records sampled. `tb_supply_dyn_batch.sp` is the deck,
`tb_manifest.json` the static half of the manifest, and `derive.py` the
reduction. The manifest's `sweeps`/`grid` — the operating point per corner and
the **hold profile** per row — are generated from the committed calibration by
[`../testbench/op_points.py`](../testbench/op_points.py); nothing under this
directory is a hand-typed number.

There are four hold profiles, and they are a chain of escalations plus one
profile that answers a different question:

| `prof` | `t_ramp` | `t_rend` | `tstop` | high-plateau window (p7/p8) | what it is for |
|---|---|---|---|---|---|
| `dflt` | 16.0 µs | 22.4 µs | 30.4 µs | 12.8 / 14.4 µs | the default hold |
| `xhi`  | 41.1 µs | 47.5 µs | 55.5 µs | 36.9 / 40.1 µs | the #253 high-plateau settling escalation |
| `xend` | 41.1 µs | 47.5 µs | 84.3 µs | 36.9 / 40.1 µs | the #255 end-plateau settling escalation |
| `rlk`  | **76.8 µs** | 83.2 µs | 91.2 µs | 36.9 / 40.1 µs | the #395/#405 **post-step re-lock** measurement |

## The `rlk` profile

`rlk` is [`../testbench/relock_campaign.sh`](../testbench/relock_campaign.sh)'s
own profile, ported so the campaign runs on the batch fleet instead of as a
local concurrent `ngspice` grid. Its timing is read out of that script by
`sim/tests/test_supply_sensitivity_relock.py` rather than retyped, and the
script's own header is the decision record for every value in it:

- **Hold**: `t_ramp` moves from 41.1 µs to **76.8 µs**, so the post-step hold
  runs **71.1 µs (7.64 τ)** past the end of the step edge instead of 34.4 µs
  (3.70 τ). 71 µs is this loop's own worst small-signal 1 % settling time under
  the trim rule (`spec/pll.md` "Lock time", DR-006), and 1.67× the top of the
  37.2 … 42.6 µs bracket DR-011 had to *extrapolate*.
- **`t_rend`/`tstop` follow it**, preserving the ramp's 103 mV/µs rate and the
  8.0 µs post-ramp hold, so the ramp and END-plateau measurements stay valid
  and comparable rather than being truncated.
- **p7/p8 are pinned to `xhi`/`xend`'s own instants** (36.9 / 40.1 µs). The
  profile is therefore identical to those profiles everywhere before its
  `t_ramp`, so `phi07`/`phi08`/`ferr_hi` must reproduce an `xhi`/`xend` row
  **released from the same warm start, netlist and PDK** — see
  [Which `xhi` row to compare with](#which-xhi-row-to-compare-with).
- **Excursion, corners and configuration are unchanged**: 3.30 → 3.63 V with a
  100 ns edge, `f_ref` = 12.5 MHz, N = 8, Icp trim code 2, at `typical`/27 °C,
  `ss`/−40 °C and `ff`/125 °C — exactly the three cells
  `20260901-155456-46b92f8` ran, and exactly the scope `relock_campaign.sh`
  decided on before the run. `rlk` runs at no other cell.

`rlk`'s **post-ramp** window is the default `t_rend + 1.6 µs … tstop − 1.6 µs`,
not `xend`'s escalated one. So it does **not** supersede `xend`'s end-plateau
criterion-3 reading: `derive.py`'s `CRIT3_RANK` puts `rlk` above `xhi` (same
plateau instants, longer high-plateau hold) and `xend` above both, and a record
that ran `xend` still reads criterion 3 there.

### Which `xhi` row to compare with

The warm start `vctrl0` comes from the calibration record passed to
`--vctrl-cal`, so the baseline is the step/ramp record minted from that **same**
calibration. Check `vctrl0_v` in the two `supply_dynamic.csv` files before
comparing anything else:

| source of `vctrl0` | `typical`/27 °C | `ss`/−40 °C | `ff`/125 °C | its `xhi` rows |
|---|---|---|---|---|
| calibration `20261221-105834-8299026` (PR #1207) | **2.1619 V** | 2.2266 V | 2.0230 V | `20261221-115030-2798f8d` (PR #1207) |
| frozen in `relock_campaign.sh` | **2.1618 V** | 2.2266 V | 2.0230 V | `20260901-155456-46b92f8` |

A run minted from #1207's calibration is therefore checked against
`20261221-115030-2798f8d`. `20260901-155456-46b92f8` is not an exact baseline for
any batch run: `typical` starts 0.1 mV away, and its deck predates the
lock-detector trim inputs and ran on the earlier PDK. A difference from it is
expected, and is not a reproducibility failure.

## What the re-lock measurement reports

`derive.py` ports [`../testbench/relock_measurement.sh`](../testbench/relock_measurement.sh)
over the same per-REFERENCE-cycle REF→FB phase trace it already extracts from
`supply_transient_full.csv`, and writes two further tables for the `rlk` rows —
`relock_measurement.csv` and `relock_decay_law.csv`. Nothing in them is
extrapolated: every time is an instant the transient reached, and the decay law
is measured from ~890 samples rather than fitted to 2.

The two detector comparisons use the largest swept phase error that still
asserted LOCK in each detector test. `t_relock_assert_us` keeps the historical
untrimmed threshold `ld_assert_ns` required by #1265
([`ld_window`](../../lock-detector/corners/20260916-052313-b1633b5/window_edges.csv)).
`t_relock_assert_trimmed_us` uses `ld_assert_trimmed_ns` from the detector
tested at the batch deck's rule-selected trim
([`ld_window_trimmed`](../../lock-detector/corners/20261114-091604-ffbc0e2/window_edges.csv)).

| Corner | Detector trim | Ladder rail (`ld_window_vdd_v`) | Historical edge | Trimmed edge |
|---|---|---|---|---|
| `typical` / 27 °C | 7 | 3.30 V | 1.2 ns | 1.2 ns |
| `ss` / −40 °C | 3 | 3.63 V | 1.2 ns | **1.0 ns** |
| `ff` / 125 °C | 11 | 2.97 V | 1.5 ns | 1.5 ns |

At `ss` the trimmed detector **did not assert at 1.2 ns**. Only this corner's
ladder was swept at the post-step rail. Both comparisons time phase crossings.
Read `t_lockflag_us` for the observed assertion of `v(lock)` in the transient.

`t_relock_1ns_us` uses the ratified phase bound (`campaign.ACC_PHI_S`).
`t_lockcrit_us` applies the full Lock criterion in `spec/pll.md` and reports
the start of 20 consecutive reference cycles with |φ| ≤ 1 ns *and*
|Δf_out/f_target| ≤ 0.1 %.

The reducer scans **backward** from the end of the hold to find when each
condition became true and stayed true. This excludes momentary crossings
during ringing. Times are in µs from the end of the step edge. **`>hold`**
is a lower bound when no qualifying interval was observed.

All four phase-based times need every reference cycle to have a feedback edge. One
with none within half a period (`n_unpaired` counts them) violates each phase
threshold, so a time is only ever read after the last such cycle, and a hold
whose final cycle is unpaired reports `>hold`. Cycle slips soon after the step do
this normally and do not prevent a later re-lock. `t_lockflag_us` is sampled at
every reference edge, paired or not. `relock_measurement.sh` reads a CSV of
paired cycles only and cannot see such a gap.

`phi07_trace_ns`/`phi08_trace_ns` are the trace's phase at the cycle the deck's
`.measure` triggers on — the first reference rise after each probe delay — and
must agree with `phi07_meas_ns`/`phi08_meas_ns`.

Missing reference edges or an unusable historical edge leave the measurement
incomplete. Each detector edge must be positive and below half a reference
period. If the trimmed edge is unavailable, uses a different ladder rail or
doesn't cover the point's trim, its columns read `n/a` and the table is
incomplete. The other measurements remain available.

The decay law is reported two ways, and the second is the one that adjudicates
DR-011's stated contradiction: `tau_meas_us`/`fit_r2` (a log-linear fit of
|φ − φ_settled| over a fixed 1 τ … 5 τ window after the step edge) and
`e_sign_changes` (how many times φ − φ_settled crosses zero — completely
model-free: a first-order decay crosses 0 times, an under-damped second-order
response rings through). `relock_decay_law.csv` is the per-τ shrink table over
the whole hold.

`steady_lock_ok` compares the undisturbed control's **average** LOCK voltage
from `tb` to `tstop` with 90% of the 3.63 V rail. A `no` applies only to that
window. The flag can still assert later. `steady_dphi_win_ns` reports phase
movement over the preceding `ta` to `tb` interval when available. In #1207's
12 µs controls the phase moved 0.73–0.83 ns from 6.4 to 9.6 µs and all three
flags averaged below threshold from 9.6 to 12 µs.

The reducer needs one `steady_ctrl` row matching the process, temperature,
high rail and detector `trim_code` driven by the point. An absent, ambiguous or
unreadable control gives `unknown` and an incomplete table. The frozen
`20260901-155456-46b92f8` grid predates detector trim and cannot supply this
comparison.

## Running it

**The run goes to the batch fleet.** Each corner is a single-threaded, multi-hour
`ngspice` transient; a dispatch worker must not run that grid locally (see the
host rules in `CLAUDE.md`). The harness submits one job per composed deck, so
`--axis prof=rlk` is **3 fleet jobs**, one per corner.

`testbench-dyn/tb.json` is *generated*, not committed: the release voltages come
from the calibration record, so the batch port starts with
[`../testbench-vpre/`](../testbench-vpre/). Steps 2–4 use PR #1207's calibration
and corresponding high-rail control. With those two records in your checkout,
skip step 1. For a fresh calibration, substitute its ID in step 2 and the ID
of the steady grid generated from it in **both** `--join` paths. The harness
resolves these paths relative to `sim/` and reads them during reduction, so
check that the CSV exists before submitting. Run from the repository root.

```sh
# 1. the in-loop calibration that solves each cell's release voltage
#    (48 points x 2 phases = 96 fleet jobs)
python3 sim/run_corners.py supply-sensitivity/testbench-vpre \
    --backend batch --batch-apply -j 12

# 2. mint this manifest from that record's vctrl_cal.csv (no simulator)
python3 sim/supply-sensitivity/testbench/op_points.py --emit-dyn --write \
    --vctrl-cal sim/supply-sensitivity/corners/20261221-105834-8299026/vctrl_cal.csv

# 3. plan the re-lock grid -- prints 3 jobs, submits nothing
python3 sim/run_corners.py supply-sensitivity/testbench-dyn \
    --backend batch --axis prof=rlk --no-write --timeout 21600 \
    --join steady_ctrl=supply-sensitivity/corners/20261221-111830-3550af2/supply_steady.csv

# 4. Submit the three jobs with the same timeout and control as the plan
python3 sim/run_corners.py supply-sensitivity/testbench-dyn \
    --backend batch --batch-apply --axis prof=rlk -j 3 \
    --join steady_ctrl=supply-sensitivity/corners/20261221-111830-3550af2/supply_steady.csv \
    --timeout 21600 --batch-collect-timeout 1800 \
    --claim "#395 / DR-011 Decision 4: measure the post-supply-step re-lock time" \
    --subset-reason "The #395 re-lock campaign: relock_campaign.sh's three decided corners on the rlk hold only. The three criterion-3 profiles are the predecessor records' own evidence and are not re-run here."
```

Notes on step 4, each of which is a real constraint and not a preference:

- `--timeout 21600` — the 40.08 µs-hold runs this extends took 8893 … 9070 s of
  analysis each and this profile is 1.64× longer, so budget ~4 h per corner. The
  default 300 s would kill every job. `--batch-collect-timeout` is raised
  because each job returns a whole `supply_transient_full.csv`.
- `--batch-wait-for-capacity` already defaults to **600 s**, which is the value
  the host rules require; pass it explicitly if that default ever changes. The
  fleet is vCPU-budgeted, so a burst without it is refused rather than queued.
- `-j 3` bounds how many of the three jobs are in flight at once, not local
  processes.
- `--artifact-store` buys nothing here: a point that declares raw files always
  re-runs, because the per-point store does not hold them.
- The record is graded by `supply_dynamic` (criterion 3) as well as the two
  re-lock tables. A `rlk`-only run reads criterion 3 at `rlk`, which is `xhi`'s
  plateau resolution — read the end-plateau verdict from the `xend` rows of the
  record that ran them, not from this one.

If a batch submit fails for want of capacity even with the wait, report the
error in the run's issue or PR — do not fall back to running the grid locally.
