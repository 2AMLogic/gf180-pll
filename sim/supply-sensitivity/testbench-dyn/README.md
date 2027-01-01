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

Three re-lock times, because there are three different thresholds in play and
conflating them is how a settling result turns into a spec claim it cannot
support:

- `t_relock_assert_us` — against `lock_detector`'s **own measured assert edge**
  (`sim/lock-detector/corners/20260916-052313-b1633b5/window_edges.csv`, join
  `ld_window`): when the phase re-enters the window the detector can assert on.
  This is the quantity DR-011 bracketed.
- `t_relock_1ns_us` — against the ratified Lock criterion's phase bound
  (`campaign.ACC_PHI_S`, `spec/pll.md` "Lock criterion"). DR-010 already
  establishes these are not the same threshold today.
- `t_lockcrit_us` — that criterion **in full**: 20 consecutive reference cycles
  with |φ| ≤ 1 ns *and* |Δf_out/f_target| ≤ 0.1 %, reported at the START of the
  window, which is how `spec/pll.md` defines lock time.

plus `t_lockflag_us`, when `v(lock)` itself comes up and stays up. Every one of
them means "…**and stays**, to the end of the hold", scanned **backward** from
the hold's end — a forward scan would report the first momentary excursion
through the threshold during a ringing tail as the answer, which is exactly what
an under-damped response produces. A threshold never satisfied by the hold's end
is reported as **`>hold`**: a lower bound, explicitly not a number.

The three phase times need every reference cycle to have a feedback edge. One
with none within half a period (`n_unpaired` counts them) violates each phase
threshold, so a time is only ever read after the last such cycle, and a hold
whose final cycle is unpaired reports `>hold`. Cycle slips soon after the step do
this normally and do not prevent a later re-lock. `t_lockflag_us` is sampled at
every reference edge, paired or not. `relock_measurement.sh` reads a CSV of
paired cycles only and cannot see such a gap; this is the one place the port
differs from it.

`phi07_trace_ns`/`phi08_trace_ns` are the trace's phase at the cycle the deck's
`.measure` triggers on — the first reference rise after each probe delay — and
must agree with `phi07_meas_ns`/`phi08_meas_ns`.

The table is marked incomplete, never filled in, when a corner's detector assert
edge is absent or is not a positive phase error under half a reference period,
when its steady-state control is unreadable, or when the trace is missing
reference edges.

The decay law is reported two ways, and the second is the one that adjudicates
DR-011's stated contradiction: `tau_meas_us`/`fit_r2` (a log-linear fit of
|φ − φ_settled| over a fixed 1 τ … 5 τ window after the step edge) and
`e_sign_changes` (how many times φ − φ_settled crosses zero — completely
model-free: a first-order decay crosses 0 times, an under-damped second-order
response rings through). `relock_decay_law.csv` is the per-τ shrink table over
the whole hold.

`steady_lock_ok` is the control condition, read from the same corner's
undisturbed steady state at the same 3.63 V rail (join `steady_ctrl`): where it
is `no`, the corner is structural (spec row 16 / #393) and no amount of settling
time changes its flag.

## Running it

**The run goes to the batch fleet.** Each corner is a single-threaded, multi-hour
`ngspice` transient; a dispatch worker must not run that grid locally (see the
host rules in `CLAUDE.md`). The harness submits one job per composed deck, so
`--axis prof=rlk` is **3 fleet jobs**, one per corner.

`testbench-dyn/tb.json` is *generated*, not committed: the release voltages come
from the calibration record, so the batch port starts with
[`../testbench-vpre/`](../testbench-vpre/). Once PR #1207's calibration record is
on `main`, skip step 1 and pass its `vctrl_cal.csv` to step 2: that also gives the
run an exact `xhi` baseline. From the repository root:

```sh
# 1. the in-loop calibration that solves each cell's release voltage
#    (48 points x 2 phases = 96 fleet jobs)
python3 sim/run_corners.py supply-sensitivity/testbench-vpre \
    --backend batch --batch-apply -j 12

# 2. mint this manifest from that record's vctrl_cal.csv (no simulator)
python3 sim/supply-sensitivity/testbench/op_points.py --emit-dyn --write \
    --vctrl-cal sim/supply-sensitivity/corners/<vpre-record-id>/vctrl_cal.csv

# 3. plan the re-lock grid -- prints 3 jobs, submits nothing
python3 sim/run_corners.py supply-sensitivity/testbench-dyn \
    --backend batch --axis prof=rlk --no-write

# 4. THE RUN: the same command with --batch-apply, a hold-sized timeout and the
#    reason this is an axis subset
python3 sim/run_corners.py supply-sensitivity/testbench-dyn \
    --backend batch --batch-apply --axis prof=rlk -j 3 \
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
