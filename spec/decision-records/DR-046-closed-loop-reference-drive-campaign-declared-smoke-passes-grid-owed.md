# DR-046: The closed-loop reference-drive question gets its own campaign — `sim/reference-input-closed-loop` declares the 78-point cold-start grid (13 corners × 6 legal REF drives at 25 MHz / N = 4 / 100 MHz), defines how row 9's Lock criterion is read off the two PFD inputs and `CLK`, and records that the fleet smoke passes while the grid itself needs a step budget of hours per point

- **Status**: proposed, drafting for operator ratification via PR review — the
  same route DR-007, DR-009 … DR-045 record (a builder drafts the record on the
  evidence; the operator's PR approval is the ratifying act). Status stays
  `proposed` until that approval and merge.
- **Date**: 2027-01-01
- **Decided by**: Builder agent, issue #499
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
The ideal-reference premise every jitter and spur record rests on is exactly
what the six drives violate.

Two practical facts forced the shape of the decision. First, the cost: a
locked loop at the mandatory 100 ps internal-timestep ceiling has measured
~225 s/µs on the batch fleet (`sim/supply-sensitivity/testbench-dyn`'s 40 µs
holds took 8893–9070 s), and row 9's bound needs a 101 µs window, so each
point is hours and the 78-point grid is days of wall clock at the layer's
8-instance ceiling. A builder step of three hours cannot host the pilot, let
alone the grid. Second, a prior builder pass at this issue (#499, sweep
`step-builder-499-1798825133`) was killed at 2097 s with exit 137 and no PR.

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
     `ERROR`, never a `PASS`.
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
     to acquire below it is `SUSPECT`, a missing guard value is `ERROR`. A
     trace is invalid — never a number — if it does not span the run, has a
     non-numeric or short row, a non-finite value, non-monotone time, an
     internal step above the ceiling (allowing only the rounding of the two
     printed timestamps; the zero origin is exact), or an ideal REF edge
     missing from `tmid + k·T`, or displaced off it by more than the last
     printed digit of the trace's timestamps, anywhere in the run. A
     trace too short to host a full window starting before 100 µs carries no
     lock verdict in either direction.
   - **Stimulus**: a point is an `ERROR` unless the measured REF meets the
     Reference input contract (both 10–90 % edges ≤ 5 ns, duty 30–70 %,
     V_IH ≥ 0.8·VDD, V_IL ≤ 0.2·VDD) **and** is the drive the point is labelled
     with. The six drives sit on those limits, so the only allowance is the
     rounding of a six-digit `.measure` value and the simulator's breakpoint
     resolution: 0.1 ps and 10 µV.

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
   value can be applied without re-running. The campaign verdict is `pass` only
   when all 78 declared point ids are present and `PASS`; a lost point makes it
   `incomplete`, and an intentional subset such as the pilot carries none unless
   it measures a miss.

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
   trace per point, 460 s wall with three in flight. It supersedes the 4-of-6
   first attempt (`20270101-223741-6b57f60`), whose fifth launch was refused
   for fleet capacity (`BATCH_MAX_VCPU=1024` held by other work). That record
   predates Decision 3's CLK timing, divider and contract checks and the
   `v(clk)` trace column they need, so **the
   smoke is owed again, on the current manifest, before the pilot**; a re-run
   on 2027-01-01 found no fleet capacity. The grid and
   the six-point pilot are **owed**, and the pilot requires a step budget that
   spans its ~6.3 h. One observation from the smoke, not a result: at 1.5 µs
   every drive sits at `Vctrl` ≈ 0.116 V with `UP` asserted 92 % of the time
   while `FB` leads `REF` by 8.6 → 14.1 ns, i.e. the loop is slewing *up*
   with the feedback already ahead of the reference — the low-`Vctrl`
   acquisition regime below the 0.9 V window edge, where DR-025 located the
   pump's residual charge. The 101 µs run is what shows how acquisition
   proceeds from there.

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
- The cost finding is itself a result: #499's "budget 78 jobs" is right in
  jobs and ~2.6 days in wall clock (225 s/µs × 101 µs = 6.3 h per point, ten
  rounds at 8 instances). A builder step cannot run the pilot; the
  pilot and grid need a dispatch whose budget spans hours, and the smoke is
  the gate that makes that spend safe.
- `sim/tests/test_reference_input_closed_loop.py` (88 tests) pins the
  arithmetic off any simulator, including the cases the issue names: 19 vs 20
  cycles, interrupted windows, equality at each inclusive limit, a start
  exactly at 100 µs, wrapping, invalid traces, and the 78 / 13 / 65 counts —
  and FB at twice REF, a wrong divider ratio, CLK moving under a steady FB,
  displaced REF edges, illegal and mislabelled drives, and a loop that locks
  and then leaves.
- The three open-loop checks DR-045 retained under #499 (near-pair charge
  convergence, REF-voltage perturbation, the unfloored duty recheck) are not
  touched and remain owed.
