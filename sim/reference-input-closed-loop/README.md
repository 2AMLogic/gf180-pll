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
| `records/`, `netlist-snapshots/`, `corners/` | append-only summaries, composed decks and derived tables |
| [Artifact manifests](../../manifests/artifacts/) | SHA-256 and size of each stored log and raw measurement table |
| `sim/tests/test_reference_input_closed_loop.py` | Simulator-free tests cover the lock window and limits, wrapping, FB at twice REF, divider errors, CLK movement, loss of lock, invalid traces, illegal and mislabelled drives, grid coverage and the rendered CSV and Markdown verdicts. When ngspice is available, a source-only test also checks DN precision. |

## How the criterion is read

The phase and frequency calculations use `wrdata ref_drive_trace.csv v(ref) v(fb) v(clk)` —
the two PFD inputs and `CLK` at every internal timestep. Both manifests put
`set numdgt=16` immediately before it. That prints 17 significant digits, which
return every double exactly. At the harness default of 10, a timestamp near
100 µs is rounded to 10 fs, 0.25 ppm of a cycle, and that alone can reverse a
verdict at an inclusive limit. `derive.py`:

1. **pairs** each REF rising VDD/2 crossing with the *nearest* FB rising VDD/2
   crossing (a monotone cursor); a pair half a period or more apart is
   **dropped, not folded**, and that cycle carries no phase. All six drives
   swing symmetrically about VDD/2, so the mid-rail crossing is well defined
   for every one of them;
2. **times CLK** over each cycle: the fractional frequency error is
   `T / (t_clk,i − t_clk,i−1) − 1` between the two *corresponding* CLK edges,
   N CLK periods apart. FB is CLK retimed by the divider's output flop, so the
   corresponding edge is the last CLK rising crossing at or before the FB edge.
   FB's own period is not used: it also carries any change in the flop's
   clock-to-Q delay, and 40 ps of that is the whole 1000 ppm. The two FB edges
   must be **consecutive**; with one skipped between them the cycle has no
   frequency and does not qualify, so FB at 2 × REF is not a lock;
3. **searches** for the earliest REF edge `j` whose 20 consecutive cycles all
   qualify — every phase sample in the window inside 1 ns **and** every
   cycle's frequency inside 1000 ppm, both inclusive to within floating-point
   rounding (under 1e-18 s). A missing pair is a non-qualifying cycle, never a
   skip. Lock time is `t_ref,j − t_release` with
   `t_release` = `t_force + 10·tmax` = 1.8 ns, the end of the clamp's control
   ramp (`pll_top` has no enable pin). The switch has no hysteresis and
   physically opens at the ramp's midpoint, 1.3 ns; windows start only on REF
   edges (20 ns + k · 40 ns), so no verdict depends on which instant is the
   origin. Row 9 requires lock time **strictly** below 100 µs;
4. **checks the divider** over that window: each of its 20 FB periods must hold
   exactly N = 4 `CLK` rising edges (`div_ok` = 1, `clk_per_fb` = 4). Step 2's
   span is N CLK periods only if that is so;
5. **grades** with the DN guard. The detector is resolved when the mean
   `v(xdut.dn)` from `0.9·tstop` through `tstop − 1 ps` is **at least**
   `3e-4 × VDD`. Both manifests pass those endpoints as numeric literals.
   In ngspice-47 both the six-digit summary and the stored `meas` result
   can round a low value up to the floor. The control block takes that
   result as `b` and recovers the missing digits using
   `mean(DN) = b + mean(DN − b)` over the same samples. The harness prints
   the sum as `m_dn_lvl` at 17 significant digits.

| `verdict_code` | Verdict | Meaning |
|---|---|---|
| 4 | `PASS` | locked inside 100 µs, detector resolved |
| 3 | `FAIL` | did not lock inside 100 µs, detector resolved |
| 2 | `SUSPECT` | did not lock, detector below the floor — attribution withheld |
| 1 | `REJECTED` | an apparent lock with the detector below the floor |
| 0 | `ERROR` | invalid trace, a stimulus that breaks the contract or is not the point's drive, missing guard data, or an apparent lock without `div_ok` = 1 |

The full manifest requires `stim_ok` = 1, `trace_valid` = 1 and
`verdict_code` ≥ 4 for a point to pass in both Markdown and `raw_measures.csv`.
For a failed check, read `lock_by_point` for the specific disposition above.
The 1.5 µs smoke checks only `stim_ok` and `trace_valid`. It cannot cover
the full acquisition interval and carries **no** lock verdict.

Each trace row must contain exactly three finite (time, voltage) pairs.
REF, FB and CLK must share one timestamp on every row. Time must increase
from exactly zero to `tstop` within half the last printed digit of the final
timestamp. The 100 ps step ceiling allows only rounding of the two printed
timestamps. Every ideal REF edge at `tmid + k·T` must be present to the last
printed digit. A crossing exactly at `tstop` can fall on either side of the
threshold after rounding, but the final sample is always required.
`lock_by_point.trace_reason` explains any rejection.

## Status

- **Smoke measured, clean tree**: record
  `records/20270101-230227-8a29f8f.md` — 6 of 6 points at `typical`/27 °C/3.30 V,
  `Overall: PASS` on the stimulus and trace checks, ngspice-47 / `f6eeac7`,
  460 s wall with three in flight; supersedes the 4-of-6 first attempt
  `records/20270101-223741-6b57f60.md` (one launch refused for fleet
  capacity).
- **Deck path in both records.** Their provenance names
  `testbench-smoke/tb_ref_drive_closed_loop.sp`, which never existed. The deck
  they ran is the shared `testbench/tb_ref_drive_closed_loop.sp` as committed in
  `8a29f8f1`: its sha256, `903a86b1…`, is the one both records give. Records are
  append-only, so the correction is here; the harness now writes the real path.
- **Raw output for both records.** The original `Raw logs` paths under
  `corners/<record-id>/` are the entry names in the artifact store manifests.
  The [first attempt](../../manifests/artifacts/reference-input-closed-loop-20270101-223741-6b57f60.manifest.json)
  has four logs and `raw_measures.csv`. The [complete smoke](../../manifests/artifacts/reference-input-closed-loop-20270101-230227-8a29f8f.manifest.json)
  has six logs and its own `raw_measures.csv`. Both manifests were verified
  against the store with `klt artifact verify`.
- **Smoke re-run: owed before the pilot.** That record was taken before the
  trace carried `v(clk)`, before the falling REF edge was measured, and before
  the CLK-timing, divider, settling, REF-placement, contract and
  strict-ceiling checks existed, and with the trace printed at `numdgt=10`.
  A re-run on 2027-01-01 found no fleet capacity for any of its six launches.
  Local `--no-write` runs exercise the current trace and reduction, but the
  fleet rerun remains outstanding.
- **Pilot and grid remain outstanding.** The estimate below exceeds a
  three-hour builder step.

## Running it — in this order

For planning, [DR-046](../../spec/decision-records/DR-046-closed-loop-reference-drive-campaign-declared-smoke-passes-grid-owed.md#context)
uses two historical `supply-sensitivity` transients on Darwin arm64,
ngspice-46 and open_pdks `c6d73a3`. Each ran for 55.5 µs at the 100 ps ceiling.
Analysis times of 8893.2 and 9070.19 s give 160–163 s/µs, or **4.50–4.59 h
per 101 µs point** by linear extrapolation. Ten rounds at eight instances
would take **about 1.9 days** before queueing and transfer overhead. The
12-hour `--timeout 43200` is a per-job limit. Measure the actual fleet rate
in the pilot before budgeting the grid.

Run from the repository root. The smoke and grid use
[`--artifact-store`](../harness/README.md#the-pvt-grid)
and require a configured `KLT_ARTIFACT_BROKER`. Before committing each record,
run `klt artifact verify` on its run and per-point manifests under
`manifests/artifacts/`. Keep both manifests with the summary and snapshot.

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
    --artifact-store --subset-reason "the #499 pilot precondition at one corner"

# 3. the six-point pilot (estimated 4.50-4.59 h with both submissions in
#    parallel, twice that in sequence, before overhead)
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

# 4. the grid -- 78 jobs, estimated ~1.9 days at 8 in flight before overhead
python3 sim/run_corners.py reference-input-closed-loop \
    --backend batch --batch-apply -j 8 --timeout 43200 --batch-wait-for-capacity 600 \
    --artifact-store
```

The pilot is two submissions because the issue's six points are three drives
at one corner and three at another; the harness thins an axis per
invocation. Neither pilot run writes evidence (`--no-write`): the pilot is the
gate, the grid is the record.

Before grading the grid, report `late_settled` and `ferr_late_range_ppm`
from the pilot console for each `wideal` control. The range is the maximum
minus minimum signed CLK frequency error over the final 20 REF cycles.
An unsettled control cannot establish settled scatter. A missing pair or
invalid divider count leaves both the late mean error and range unavailable.
The 1000 ppm limit corresponds to about 40 ps over 40 ns, so inspect the scatter before
interpreting a marginal cycle on the 100 ps timestep ceiling.

`--batch-wait-for-capacity 600` is the host rule (`CLAUDE.md`): the fleet is
vCPU-budgeted and a burst without it is refused rather than queued. If a
batch submit still fails, report the error on the issue — do not fall back to
running the grid locally.

## What a record carries

- `lock_by_point` — per point: the verdict, lock time, the first qualifying
  window's mean phase and worst frequency error, the last 20 cycles' mean
  FB−REF phase (`phi_late_ns`) and CLK−REF offset (`clk_late_ns`), their
  end-to-end drifts, the frequency error and whether the point is settled
  (`late_settled`), the late CLK and FB frequencies,
  `clk_per_fb` and `div_ok`, `dn_lvl` and `dn_guard`, `Vctrl` at the end
  and its extremes, the measured stimulus and the trace statistics. The
  table grades the 78 declared points by process, temperature, actual VDD,
  drive and `op` (band and detector trim). Only the drive changes between
  the control and variant. The two-decimal voltage in a corner id is for
  display. Voltage overrides select among the fixed rails in `tb.json`.
  Off-grid results contribute neither coverage nor shifts. The verdict is `pass`
  only when every point is present and `PASS`. It is `incomplete` on any
  `SUSPECT`/`ERROR`, an empty run, or a point that was planned and not
  delivered. Otherwise any `FAIL`/`REJECTED` gives `fail`. An intentional subset
  such as the pilot carries no campaign verdict unless it measures a miss. The
  table's last note states the coverage and names any lost point.
- `drive_shift` — the **65** drive/control comparisons, always 13 × 5 rows
  from the manifest's own grid: `shift_ns = clk_late_ns(drive) −
  clk_late_ns(wideal)` for a settled, locked pair, or why it is unavailable
  (`control-failed`, `control-rejected`, `drive-miss`, `drive-rejected`,
  `suspect`, `unsettled`, `missing-evidence`). It is the change in
  REF-to-CLK timing, read from CLK's own edges. The two FB−REF phases are listed
  beside it, but their difference is not the output shift: the output flop's
  clock-to-Q delay is not assumed equal between drives.
  **Settled** is `late_settled` = 1 on *both* points: every one of the last 20
  REF cycles meets the Lock criterion (1 ns, 1000 ppm, consecutive FB edges,
  4 CLK edges each) **and** neither FB−REF nor CLK−REF moves more than
  **0.1 ns** from the first edge of that window to the last. Row 9 grades the *first* window, so a
  loop can be `PASS` and have left lock since; that pair reads `unsettled`.
- `phase_windows` — the per-cycle phase, CLK offset and frequency error of the first
  qualifying window and of the last 20 cycles, per point. Each window has
  21 edges and 20 intervals. The first edge has no frequency entry. Later
  edges report the error for the interval ending there only when consecutive
  FB edges span exactly four CLK periods. A bad count leaves that entry and
  the window's frequency statistics blank. A bad count in the first apparent
  lock gives `ERROR`. A later one prevents a settled shift while preserving
  the acquisition verdict.

## Scope

MOS-only corners, nominal skew, one operating point of the ratified space,
schematic level, the ideal 4×-unit-leg bias sources every closed-loop
campaign here uses. The other 32 MOS corners, passive variation, mismatch and
every other (f_ref, N, trim) point remain **unverified** for closed-loop
operation under legal REF drive. The open-loop checks #499 retains under
`sim/reference-input-contract` (near-pair charge convergence, REF-voltage
perturbation, the duty recheck) are separate studies and are not this
campaign.
