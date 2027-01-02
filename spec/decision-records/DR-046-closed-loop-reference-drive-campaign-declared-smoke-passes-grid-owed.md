# DR-046: The closed-loop reference-drive question gets its own campaign — `sim/reference-input-closed-loop` declares the 78-point cold-start grid (13 corners × 6 legal REF drives at 25 MHz / N = 4 / 100 MHz), defines how row 9's Lock criterion is read off the two PFD inputs and `CLK`, and records that the fleet smoke passes while the grid itself needs a step budget of hours per point

- **Status**: proposed, drafting for operator ratification via PR review — the
  same route DR-007, DR-009 … DR-045 record (a builder drafts the record on the
  evidence; the operator's PR approval is the ratifying act). Status stays
  `proposed` until that approval and merge.
- **Date**: 2027-01-01
- **Decided by**: Builder agent, issue #499
- **Amended**: 2027-01-02, [A1](#amendment-a1--the-ideal-drive-misses-row-9-at-all-13-corners-so-no-settled-shift-can-be-read). Read it first: it replaces this
  record's cost estimate and its account of what is owed.
- **Extends**: DR-045 (Decisions 1 and 2 assigned closed-loop verification to
  #499 and said the open-loop delay shift cannot establish lock or output
  phase). Does not revise any DR-045 decision; the open-loop checks DR-045
  retained under #499 are separate studies and are not discharged here.

## Context

DR-045 measured the Reference input contract open loop: the `pfd_cp` with
`Vctrl` clamped at 1.65 V and `FB` driven independently, the REF-to-UP delay
shifted by each legal waveform. It said plainly what that cannot answer —
a closed charge-pump loop settles where net charge per cycle balances, so the
locked phase under each drive is not a derivative of the open-loop shift —
and left two things to #499: does `pll_top` acquire lock from cold start with
each of the six drives, and where does `CLK` settle against `REF` compared
with the ideal drive at the same corner.

No campaign in this tree could answer it. `sim/lock-time` closes the loop but
clamps the cold start at 0.9 V, drives `REF` ideally, and scores against the
`LOCK` flag rather than row 9's criterion. `sim/supply-sensitivity`'s `rlk`
profile reads the Lock criterion off a per-cycle phase trace, but from a warm
start after a supply step, at 12.5 MHz / N = 8, and with the ideal reference.
Varying the REF waveform requires revisiting the ideal-reference premise.
As [DR-019 Amendment A5](DR-019-reference-input-contract-owner-and-source-quality-exclusion.md#amendment-a5--the-closed-loop-deck-that-answers-this-records-own-open-question-fired-rule-5-and-it-is-re-argued-the-same-way-issue-499-dr-046)
explains, this campaign measures deterministic lock time and settled timing
offsets. It reports neither jitter nor spur, so the source-quality exclusion
and the ideal-reference premise of both budgets remain unchanged.

The 101 µs fleet runtime is unmeasured. For planning, the
[supply-sensitivity record](../../sim/supply-sensitivity/records/20260901-155456-46b92f8.md)
used Darwin arm64, ngspice-46 and open_pdks `c6d73a3`. Its
[`ff` log](../../sim/supply-sensitivity/corners/20260901-155456-46b92f8/dynx_ff_125c_3.30v.log)
and [`ss` log](../../sim/supply-sensitivity/corners/20260901-155456-46b92f8/dynx_ss_-40c_3.30v.log)
report 8893.2 s and 9070.19 s of analysis time respectively. Both transients
ran to `tstop` = 55.5 µs with a 100 ps ceiling. The 40.08 µs value marks
probe `p8`. Dividing by 55.5 µs gives **160–163 s/µs**. The two decks used
12.5 MHz REF and N = 8, so their rates provide only a rough estimate for this
cold start on the current fleet.

## Decision

1. **A new campaign owns the question**: `sim/reference-input-closed-loop`,
   78 points = 13 corners × 6 drives, at 25 MHz REF, N = 4, 100 MHz CLK, Icp
   trim code 00 (the Icp trim-code rule's code at 25 MHz), nominal skew,
   typical passives. The 13 corners are the issue's: the nine `fs` cells (the
   bundle with all seven negative open-loop delays and the startup gap, and
   at −40 °C/2.97 V the open-loop shift's negative extreme, −0.5198 ns),
   `sf`/125 °C/2.97 V (its positive extreme, +0.4569 ns), and the three
   charge-comparison corners `ff`/−40 °C/3.63 V, `typical`/27 °C/3.30 V and
   `ss`/125 °C/2.97 V. The VCO band is
   per corner by the band-selection rule over 0.9–2.7 V (B6 at `fs`/−40 °C/
   3.63 V and `ff`/−40 °C/3.63 V, B4 at `ss`/125 °C/2.97 V, B5 elsewhere); the
   detector trim is per process by the window trim-code rule (`ss` 3, `fs` 6,
   `typical`/`sf` 7, `ff` 11) and held across temperature and supply. A fresh
   `wideal` control runs at every corner. Everything else — the other 32 MOS
   corners, passive variation, mismatch, other (f_ref, N, trim) points — is
   **unverified** for closed-loop operation under legal REF drive and is not
   claimed.

2. **The deck is `sim/lock-time`'s batch deck with two changes**: the clamp
   starts at `Vctrl` = 0 V (row 9's cold start), and the REF source carries
   `sim/reference-input-contract`'s (`vlo`, `vhi`, `trf`, `duty`) drive, placed
   by its mid-rail crossing, so the six variants are the open-loop record's
   own waveforms. Supplies, static pins, bias sources, ring symmetry break,
   clamp release, solver options and the 100 ps ceiling are unchanged. The
   transient runs to 101 µs so every 20-cycle window that could **start**
   before 100 µs is inside the trace. `pll_top` has no enable pin, so
   "enable-release" is read off the clamp, and two instants are distinguished:
   the switch has no hysteresis and **physically opens** at the midpoint of its
   control ramp, 1.3 ns; the **timing origin** is the ramp's end,
   `t_force + 10·tmax` = 1.8 ns. Lock time is measured from the origin. A
   window can start only on a REF edge (20 ns + k · 40 ns) and none falls
   within 0.5 ns of the 100 µs bound, so no verdict depends on the choice.

3. **How row 9 is read**, so that two readers cannot disagree:
   - **Pairing**: each REF rising VDD/2 crossing takes the *nearest* FB rising
     VDD/2 crossing; a pair half a period or more apart is **dropped,
     not folded**, and that cycle carries no phase. All six drives swing
     symmetrically about VDD/2, so the mid-rail crossing is well defined for
     every one.
   - **Frequency**: the fractional CLK frequency error of cycle *i* is
     `T / (t_clk,i − t_clk,i−1) − 1` between the two **corresponding CLK
     edges**, N CLK periods apart. FB is CLK retimed by the divider's output
     flop (`XFRT`), so the CLK edge that corresponds to an FB edge is the last
     rising VDD/2 crossing at or before it. FB's own period is not used: it
     also carries any change in the flop's clock-to-Q delay, and a 40 ps change
     is the whole 1000 ppm. REF's timestamps do not enter it. No per-cycle
     period count (resolution 1/N) and no differencing of wrapped
     `trig`/`targ` delays. Both premises are enforced on the trace. The two FB edges must be **consecutive**, or the cycle has
     no frequency and does not qualify: FB at 2 × REF pairs at zero phase and
     would otherwise read as lock. And every FB period of the qualifying
     window must hold exactly N = 4 CLK rising edges, counted from the
     trace's `v(clk)`: an apparent lock where that is missing or untrue is an
     `ERROR`, never a `PASS`. Each window starts with a phase sample and
     contains 20 subsequent intervals. A wrong CLK count leaves the affected
     interval's frequency and that window's frequency statistics blank.
     A later divider error leaves the acquisition verdict intact.
     Since the crossings are interpolated on steps up to 100 ps, the pilot
     must report the observed range of signed per-cycle errors on each
     `wideal` control before the grid is graded. Read `ferr_late_range_ppm`
     over the final 20 cycles alongside `late_settled`. Only a settled
     control establishes settled scatter. The range alone cannot separate
     numerical error from loop dynamics or change the 1000 ppm limit.
   - **Trace precision**: `set numdgt=16` precedes `wrdata`, so each value is
     printed to 17 significant digits and reads back as the simulator's own
     double. The harness default of 10 rounds a timestamp near 100 µs to
     10 fs, 0.25 ppm of a cycle. On source-only ngspice-47 traces that turned
     a −1000 ppm CLK error, which qualifies, into a `FAIL` and a
     +1000.0001 ppm error, which does not, into a `PASS`.
   - **Window**: the earliest REF edge *j* whose 20 consecutive cycles all
     qualify — every phase sample inside 1 ns **and** every cycle's frequency
     inside 1000 ppm, both limits inclusive to within floating-point
     rounding (under 1e-18 s), so a sample exactly on a limit qualifies
     however the subtraction rounds. A missing pair is a
     non-qualifying cycle, never a skip. Lock time strictly below 100 µs.
   - **Wrapping**: none is applied. The settled phase of a type-II loop sits
     at the charge-pump balance point, far from the half-period wrap; a cycle
     slip crosses it and fails the frequency half.
   - **Guard**: the DN-branch floor 3e-4 × VDD (`sim/README.md`) is applied on
     top: an apparent lock below the floor is `REJECTED`, an apparent failure
     to acquire below it is `SUSPECT`, a missing guard value is `ERROR`.
     Equality passes. At 3.30 V a six-digit summary rounds 0.0009899996 V
     up to the 0.00099 V floor. Even the stored ngspice-47 `meas` result
     rounds 0.00098999996 V up to that floor. The control block uses this
     first average `b` to compute `b + mean(DN − b)`. Both averages use
     the same samples from `0.9·tstop` through `tstop − 1 ps`. The harness
     prints the sum at 17 significant digits.
     A trace must start at zero and end at `tstop` within half the last printed
     digit. Each row must contain three finite (time, voltage) pairs with
     identical REF, FB and CLK timestamps. Time must increase strictly,
     with no step above the ceiling after accounting for the rounding of
     its two timestamps. Every ideal REF edge must occur at `tmid + k·T`
     to the last printed digit. A crossing due exactly at `tstop` may fall
     either side of the threshold after rounding. A
     trace too short to host a full window starting before 100 µs carries no
     lock verdict in either direction.
   - **Stimulus**: a point is an `ERROR` unless the measured REF meets the
     Reference input contract (both 10–90 % edges ≤ 5 ns, duty 30–70 %,
     V_IH ≥ 0.8·VDD, V_IL ≤ 0.2·VDD) **and** is the drive the point is labelled
     with. The six drives sit on those limits, so the only allowance is the
     rounding of a six-digit `.measure` value and the simulator's breakpoint
     resolution: 0.1 ps and 10 µV.
   - **Point reporting**. The 101 µs manifest requires `verdict_code` ≥ 4
     for a PASS in both the Markdown point row and `raw_measures.csv`.
     `lock_by_point` distinguishes a measured miss from a rejected,
     suspect or invalid result. The smoke checks only stimulus and trace.

4. **The 65 drive/control comparisons are always 65 rows**, enumerated from
   the manifest's own grid so an absent point is listed, never dropped:
   `shift_ns = clk_late(drive) − clk_late(wideal)` for a settled, locked pair,
   else why it is unavailable (`control-failed`, `control-rejected`,
   `drive-miss`, `drive-rejected`, `suspect`, `unsettled`,
   `missing-evidence`). `clk_late` is the mean signed CLK − REF offset over the
   last 20 REF cycles, taken from the corresponding CLK edges themselves, so
   the shift is the REF-to-CLK change #499 asks for. The FB − REF phases are
   reported beside it and their difference is **not** used as the output shift:
   the output flop's clock-to-Q delay can vary with CLK slew and the divider's
   setup, and nothing here establishes that it is equal between drives.
   **Settled** is a condition on
   *both* points, separate from the verdict, because row 9 grades the first
   qualifying window and a loop can leave lock after it: every one of the last
   20 REF cycles meets the Lock criterion as Decision 3 reads it, **and** neither
   the FB − REF phase nor the CLK − REF offset moves more than **0.1 ns** from
   the first edge of that window to the last. 0.1 ns is one internal-timestep ceiling and a tenth of the phase
   limit; it holds the bias a linear drift puts on the 20-cycle mean to about
   0.05 ns per point. It is a limit of this reduction, not of the spec, and
   the per-cycle phases are retained (`phase_windows`) so that a different
   value can be applied without re-running. Coverage and comparisons match
   the declared process, temperature, actual supply, drive and `op` (band and
   detector trim). Only the drive differs between a variant and its control.
   The campaign verdict is `pass` only when all 78 declared points are present
   and `PASS`. A lost point makes it `incomplete`, and an intentional subset
   such as the pilot carries no campaign verdict unless it measures a miss.

5. **A 1.5 µs smoke precedes every fleet spend**:
   `sim/reference-input-closed-loop/testbench-smoke` runs the same deck at one
   corner over all six drives for minutes. It establishes the simulator build
   and PDK on the executor, convergence from `Vctrl` = 0, a valid trace, the
   applied stimulus as declared, and the per-point cost. By Decision 3
   it cannot read a lock verdict. Its record is
   `20270101-230227-8a29f8f` (clean tree, batch backend, ngspice-47 / `f6eeac7`):
   **6 of 6 points, `Overall: PASS`** on the stimulus and trace checks, every
   drive converged from `Vctrl` = 0, `stim_ok` = 1, `trace_valid` = 1,
   `dt_int_max` = 100 ps, `dn_guard` = 2, 15.4k internal steps and a 1.1 MB
   trace per point, 460 s wall with three in flight. The record prints neither
   the trace size nor the wall time, so the re-run must report both.
   It supersedes the 4-of-6
   first attempt (`20270101-223741-6b57f60`), whose fifth launch was refused
   for fleet capacity (`BATCH_MAX_VCPU=1024` held by other work). That record
   predates Decision 3's CLK timing, divider and contract checks, the
   `v(clk)` trace column they need and its trace precision, so **the
   smoke is owed again, on the current manifest, before the pilot**; a re-run
   on 2027-01-01 found no fleet capacity. The six-point pilot and grid are
   **owed**. Use the pilot's measured runtimes to budget the grid.

   At 1.5 µs every drive ends near `Vctrl` = 0.116 V. Mean `UP` voltage
   (`up_lvl`) over the last 10 % of the smoke is about 3.03 V. Assuming
   rail-to-rail switching with negligible transition time, 3.03 V / 3.30 V
   implies roughly 92 % high time. The smoke did not measure duty from
   threshold crossings. The two late probes report FB−REF edge offsets of
   about −8.6 and −14.1 ns. Cycle slipping aliases these offsets, so they
   establish neither a phase lead nor a lag. `Vctrl` is still below the
   0.9 V control-window edge, where DR-025 located the pump's residual
   charge. The 101 µs run will show how acquisition proceeds from there.

## Alternatives considered

- **Extend `sim/lock-time`** — its claim is the `LOCK` flag over N ∈ {4, 16,
  64} from 0.9 V with the ideal reference; putting 78 waveform points into its
  grid would make its flag-verdict record depend on a drive axis it does not
  grade, and row 9 is not its criterion.
- **Reuse `sim/supply-sensitivity`'s `rlk` phase-trace reduction as is** — it
  reads the criterion from a warm start after a supply step, with a ±10-cycle
  *centred* frequency window and `v_lo/2` crossings; row 9 from cold start
  needs the per-cycle CLK span and the REF-driven mid-rail crossing, and
  the two must not drift apart silently. Its pairing rule is kept.
- **A coarser internal timestep to cut the cost** — forbidden: the 100 ps
  ceiling is a property of the PFD's set pulse and violating it produces a
  confident false "does not lock" (`sim/README.md`).
- **Read lock off the `LOCK` flag** — the criterion explicitly says a flag
  cannot establish a pass; the flag is reported beside the verdict, not as it.

## Consequences

- The Reference input row and the Lock time row gain a campaign that can
  discharge their closed-loop obligation; until the grid runs, both stay
  exactly as DR-045 left them. Nothing in this record moves a measured number.
- Linear extrapolation of the historical analysis times gives
  **4.50–4.59 h per point** (8893.2–9070.19 s × 101 / 55.5). At that rate
  even a fully parallel pilot would exceed a three-hour builder step. The
  78-point grid would take about **1.9 days** at eight instances (ten rounds),
  before queueing and transfer overhead. The pilot must establish the actual
  rate on the current fleet.
- `sim/tests/test_reference_input_closed_loop.py` pins the
  arithmetic off any simulator, including the cases the issue names: 19 vs 20
  cycles, interrupted windows, equality at each inclusive limit, a start
  exactly at 100 µs, wrapping, invalid traces, and the 78 / 13 / 65 counts —
  and FB at twice REF, a wrong divider ratio, CLK moving under a steady FB,
  displaced REF edges, inconsistent time columns, a missing final sample,
  illegal and mislabelled drives, and a loop that locks and then leaves.
  Equality and just-outside cases also run on traces printed at the
  manifests' own precision near 100 µs.
  It also checks the rendered CSV and Markdown point verdicts. When
  ngspice is available, a source-only test checks both manifests' DN
  measurements below, at and above the floor.
- The three open-loop checks DR-045 retained under #499 (near-pair charge
  convergence, REF-voltage perturbation, the unfloored duty recheck) are not
  touched and remain owed.

## Amendment A1 — the ideal drive misses row 9 at all 13 corners, so no settled shift can be read

**Date**: 2027-01-02. **No limit, criterion or definition of this record moves.**

**What ran.** Record `sim/reference-input-closed-loop/records/20270102-090220-4c79986.md` grades 35 of the 78
declared points: 13 `wideal`, 13 `wworst`, 8 `wedge`, 1 `wlevel`. It includes the six pilot points, collected from
their original jobs and regraded with the reduction Decision 3 defines. The smoke Decision 5
says is owed passed 6 of 6 on the current deck on 2027-01-02, without a record.

**Result.** All 35 points are FAIL. Each has a valid trace, the stimulus it is labelled
with and a DN guard above the floor, so none is SUSPECT or ERROR. No point has a
20-cycle qualifying window.

| Ideal-drive control | `CLK`, 200-cycle mean from 90 µs | `Vctrl` at 101 µs |
|---|---|---|
| `ff`/-40 °C/3.63 V | 85.7 MHz | 1.390 V |
| `fs`/-40 °C/2.97 V | 57.5 MHz | 1.069 V |
| `fs`/-40 °C/3.30 V | 54.1 MHz | 1.234 V |
| `fs`/-40 °C/3.63 V | 74.9 MHz | 1.039 V |
| `fs`/27 °C/2.97 V | 61.5 MHz | 1.042 V |
| `fs`/27 °C/3.30 V | 54.8 MHz | 1.111 V |
| `fs`/27 °C/3.63 V | 50.1 MHz | 1.145 V |
| `fs`/125 °C/2.97 V | 66.9 MHz | 1.003 V |
| `fs`/125 °C/3.30 V | 60.4 MHz | 1.065 V |
| `fs`/125 °C/3.63 V | 55.0 MHz | 1.111 V |
| `sf`/125 °C/2.97 V | 66.7 MHz | 0.956 V |
| `ss`/125 °C/2.97 V | 48.7 MHz | 1.131 V |
| `typical`/27 °C/3.30 V | 54.2 MHz | 1.107 V |

**What follows.**

1. **The cold-start miss is present with an ideal `REF`.** It therefore cannot be charged to
   the Reference input contract. It is a Lock time finding at this operating
   point (25 MHz, N = 4, Icp code 00). The traces end at 101 µs, so the lock time itself
   is unknown.
2. **No settled REF-to-CLK shift is available at any of the 13 corners.** 22 of the 65
   comparisons read `control-failed` and 43 read `missing-evidence`. Running the
   remaining drives cannot change that while the controls miss.
3. **The remaining 43 points are still owed for their lock verdicts** (5 `wedge`, 12 `wlevel`, 13 `wd30`, 13 `wd70`). A failed
   control does not establish how a variant behaves. Across the measured pairs the
   `CLK` average from 90 µs differs from its control by at most 0.55 MHz.
4. **The cost estimate in Context and Consequences is withdrawn.** A point took
   1230 – 1663 s on the fleet, against the 4.50–4.59 h extrapolated from Darwin arm64. The
   layer's default profile ends any job at 3600 s, so Decision 5's long timeouts had no effect.
5. **No repair is chosen here.** Changing the circuit, the Icp rule at 25 MHz or the
   acquisition method needs its own scope decision.

The three open-loop checks DR-045 retained under #499 remain owed.
