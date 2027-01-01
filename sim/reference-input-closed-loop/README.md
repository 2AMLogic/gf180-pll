# `reference-input-closed-loop` — cold-start lock and settled phase under legal REF drives

Issue #499's remaining question: does `pll_top` acquire lock from cold start
(`Vctrl` = 0) and meet the 1 ns static-phase limit with each of the six legal
25 MHz `REF` waveforms, and once locked, how far does `CLK` move against `REF`
compared with the ideal drive at the same corner?

`sim/reference-input-contract` (DR-045) measured the REF-to-UP delay **open
loop**, with `Vctrl` clamped and `FB` driven independently. This campaign
**closes the loop** and asks the question that shift cannot answer.

| | |
|---|---|
| Operating point | 25 MHz REF, N = 4, 100 MHz CLK, Icp trim code 00 (one leg — the code the Icp trim-code rule requires at 25 MHz) |
| Band, detector trim | per corner, by the normative rules (`spec/pll.md`): the lowest band reaching 100 MHz over 0.9–2.7 V, and the detector trim once per process at 27 °C / 3.30 V |
| Corners | 13 (nine `fs` cells, `ff`/−40 °C/3.63 V, `typical`/27 °C/3.30 V, `ss`/125 °C/2.97 V, `sf`/125 °C/2.97 V) — the subset #499 names and justifies |
| Drives | `wideal`, `wlevel`, `wedge`, `wd30`, `wd70`, `wworst` — the open-loop record's own six, placed by their mid-rail crossing |
| Grid | 78 points = 13 × 6, `tb.json`'s `grid`; the 65 non-ideal drive/control comparisons are the record's `drive_shift` table |
| Window | 101 µs, so every 20-cycle window that could **start** before 100 µs is inside the trace |
| Ceiling | `.tran` 4th argument = 100 ps (`sim/README.md`, closed-loop internal-timestep bound); the DN guard is scored against 3e-4 × VDD |

## Layout

| Path | What |
|---|---|
| `testbench/tb_ref_drive_closed_loop.sp` | the deck: `sim/lock-time`'s batch deck with the clamp at `Vctrl` = 0 and the REF source carrying the open-loop campaign's (`vlo`, `vhi`, `trf`, `duty`) parameterisation |
| `testbench/tb.json` | the manifest: the 78-point `grid`, the stimulus checks, the late-window `.measure` cross-checks and the methodology |
| `testbench/derive.py` | the reduction: pairing, per-cycle frequency, the first 20-cycle qualifying window, the 100 µs bound, the DN guard, the three tables |
| `testbench-smoke/` | the 1.5 µs **smoke**: the same deck at one corner, for the fleet path and the cost |
| `corners/`, `records/`, `netlist-snapshots/` | append-only evidence, as everywhere under `sim/` |
| `sim/tests/test_reference_input_closed_loop.py` | 52 regression tests off any simulator: 19 vs 20 cycles, interrupted windows, equality at each inclusive limit, a start exactly at 100 µs, wrapping, invalid traces, coverage counts |

## How the criterion is read

Every number is reduced from `wrdata ref_drive_trace.csv v(ref) v(fb)` — the
two PFD inputs at every internal timestep. `derive.py`:

1. **pairs** each REF rising VDD/2 crossing with the *nearest* FB rising VDD/2
   crossing (a monotone cursor); a pair further apart than half a period is
   **dropped, not folded**, and that cycle carries no phase. All six drives
   swing symmetrically about VDD/2, so the mid-rail crossing is well defined
   for every one of them;
2. **differences** consecutive phases into the per-cycle fractional CLK
   frequency error `T / (t_fb,i − t_fb,i−1) − 1` — exact for a divide-by-N
   (N CLK edges between FB edges), so no per-cycle period count (resolution
   1/N) and no differencing of wrapped `trig`/`targ` delays. The N = 4 premise
   is checked per point: `clk_per_fb` must read 4;
3. **searches** for the earliest REF edge `j` whose 20 consecutive cycles all
   qualify — every phase sample in the window inside 1 ns **and** every
   cycle's frequency inside 1000 ppm. A missing pair is a non-qualifying
   cycle, never a skip. Lock time is `t_ref,j − t_release` with
   `t_release` = `t_force + 10·tmax` = 1.8 ns (the clamp fully open;
   `pll_top` has no enable pin). Row 9 requires it **strictly** below 100 µs;
4. **grades** with the DN guard on top:

| `verdict_code` | Verdict | Meaning |
|---|---|---|
| 4 | `PASS` | locked inside 100 µs, detector resolved |
| 3 | `FAIL` | did not lock inside 100 µs, detector resolved |
| 2 | `SUSPECT` | did not lock, detector below the floor — attribution withheld |
| 1 | `REJECTED` | an apparent lock with the detector below the floor |
| 0 | `ERROR` | invalid trace, stimulus outside the guard, or missing guard data |

A trace is **invalid** (never a number) when it does not start at 0 or end at
`tstop`, has a non-numeric or short row, a non-finite value, non-monotone
time, an internal step above the ceiling, or a hole in the REF edges (the
source is ideal). A trace that cannot host a full window starting before
100 µs carries **no** lock verdict in either direction — which is what makes
the smoke a smoke.

## Status

- **Smoke measured, clean tree**: record
  `records/20270101-230227-8a29f8f.md` — 6 of 6 points at `typical`/27 °C/3.30 V,
  `Overall: PASS` on the stimulus and trace checks, ngspice-47 / `f6eeac7`,
  460 s wall with three in flight; supersedes the 4-of-6 first attempt
  `records/20270101-223741-6b57f60.md` (one launch refused for fleet
  capacity).
- **Pilot and grid: owed.** Not yet run; neither fits a builder step.

## Running it — in this order

The cost is stated first because it decides everything else. A locked loop at
the 100 ps ceiling has measured **~225 s/µs** on the fleet
(`sim/supply-sensitivity/testbench-dyn`'s 40 µs holds: 8893–9070 s), and the
cold start is cheaper only while the VCO is slow. Budget **~5 h per point**,
`--timeout 43200`, and at the layer's 8-instance ceiling the 78-point grid is
**~2 days of wall clock**. Run from the repository root.

```sh
# 0. the arithmetic, off any simulator
python3 -m unittest discover -s sim/tests -p 'test_reference_input_closed_loop.py' -v

# 1. the plan -- 78 shaped jobs, nothing submitted, no record minted
python3 sim/run_corners.py reference-input-closed-loop --backend batch

# 2. the 1.5 us smoke on the fleet: 6 jobs of minutes, not hours. Shows the
#    simulator build, the PDK, convergence from Vctrl = 0, valid stimuli,
#    valid traces and the per-point cost. Stop here on any failure.
python3 sim/run_corners.py reference-input-closed-loop/testbench-smoke \
    --backend batch --batch-apply -j 6 --timeout 1800 --batch-wait-for-capacity 600 \
    --subset-reason "the #499 pilot precondition at one corner; not a lock result"

# 3. the six-point pilot (~5 h wall; needs a step budget that spans it)
python3 sim/run_corners.py reference-input-closed-loop \
    --backend batch --batch-apply -j 6 --timeout 43200 --batch-wait-for-capacity 600 \
    --corners ff --temps -40 --supply 3.63 --supply-tol 0 --axis op=b6ldt11 \
    --axis w=wideal,wedge,wworst --no-write
python3 sim/run_corners.py reference-input-closed-loop \
    --backend batch --batch-apply -j 3 --timeout 43200 --batch-wait-for-capacity 600 \
    --corners fs --temps 125 --supply 3.3 --supply-tol 0 --axis op=b5ldt6 \
    --axis w=wideal,wlevel,wworst --no-write
#    Read: six job ids, the executing ngspice and PDK per point, dn_guard = 2
#    on every point, stim_ok = 1, trace_valid = 1, and the seconds and
#    ref_drive_trace.csv size per point. A measured electrical miss is a
#    valid result; an infrastructure or measurement failure is a stop.

# 4. the grid -- 78 jobs, ~2 days at 8 in flight
python3 sim/run_corners.py reference-input-closed-loop \
    --backend batch --batch-apply -j 8 --timeout 43200 --batch-wait-for-capacity 600
```

The pilot is two submissions because the issue's six points are three drives
at one corner and three at another; the harness thins an axis per
invocation. Neither pilot run writes evidence (`--no-write`): the pilot is the
gate, the grid is the record.

`--batch-wait-for-capacity 600` is the host rule (`CLAUDE.md`): the fleet is
vCPU-budgeted and a burst without it is refused rather than queued. If a
batch submit still fails, report the error on the issue — do not fall back to
running the grid locally.

## What a record carries

- `lock_by_point` — per point: the verdict, lock time, the first qualifying
  window's mean phase and worst frequency error, the last 20 cycles' mean
  phase (`phi_late_ns`), its end-to-end drift and frequency error, the late
  CLK frequency and `clk_per_fb`, `dn_lvl` and `dn_guard`, `Vctrl` at the end
  and its extremes, the measured stimulus and the trace statistics. The
  table's verdict is the campaign's: `pass` only when every point is `PASS`,
  `fail` on any `FAIL`/`REJECTED`, `incomplete` on any `SUSPECT`/`ERROR` or a
  missing point.
- `drive_shift` — the **65** drive/control comparisons, always 13 × 5 rows
  from the manifest's own grid: `shift_ns = phi_late_ns(drive) −
  phi_late_ns(wideal)` for a settled, locked pair, or why it is unavailable
  (`control-failed`, `control-rejected`, `drive-miss`, `drive-rejected`,
  `suspect`, `unsettled`, `missing-evidence`). FB is CLK retimed by the
  divider and its output flop, a path whose delay does not depend on how REF
  is driven, so the REF-to-CLK timing change equals this REF-to-FB change.
- `phase_windows` — the per-cycle phase and frequency error of the first
  qualifying window and of the last 20 cycles, per point.

## Scope

MOS-only corners, nominal skew, one operating point of the ratified space,
schematic level, the ideal 4×-unit-leg bias sources every closed-loop
campaign here uses. The other 32 MOS corners, passive variation, mismatch and
every other (f_ref, N, trim) point remain **unverified** for closed-loop
operation under legal REF drive. The open-loop checks #499 retains under
`sim/reference-input-contract` (near-pair charge convergence, REF-voltage
perturbation, the duty recheck) are separate studies and are not this
campaign.
