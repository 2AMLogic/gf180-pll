"""The step/ramp deck's reductions, ported from ``run.sh --one-dyn`` (#828).

The deck writes its five trace vectors at every internal timestep.  Nothing
downstream wants the whole trace; what the frozen records kept, and what their
re-examination records read, are two reduced sequences plus a few late-window
numbers, all of which ``run.sh`` produced with awk from the same file:

``supply_transient``  the trace decimated to the nearest sample every 20 ns
                       (``KD_DECIM``), no interpolation
``phase_trace``       the per-REFERENCE-cycle REF->FB phase trace of #395 --
                       ``phase_trace.awk``, line for line: each v(ref) rising
                       crossing at v_lo/2 (linearly interpolated between the
                       two straddling samples) paired with the nearest v(fb)
                       rising crossing, a pair further apart than half a
                       reference period dropped rather than folded
late-window numbers   the flag's level and the mean phase over the last 3.2 us
                       of the run, and when the flag first re-asserted after
                       the step and stayed asserted

``derive_point`` reduces each point's trace once, in place, and caches the
result for ``derive_tables``.  A point whose trace is not on disk -- one
replayed from a stored log on a later attempt -- is reported as missing rather
than silently absent.

``supply_dynamic`` is ``report.sh``'s step/ramp table: one row per (corner,
profile) with every plateau measurement and -- because a manifest cannot
branch on a result the way ``run.sh``'s escalations do -- each corner's
criterion-3 verdict read at the strongest criterion-3 hold it ran, which is
``run.sh``'s own rule.

``relock_measurement`` and ``relock_decay_law`` are the second half of this
module: ``relock_measurement.sh`` (#395, DR-011 Decision 4) ported over the same
phase trace, for the rows on the `rlk` hold profile.  See the block comment
above them, and ``README.md`` beside this file.
"""

from __future__ import annotations

import sys
from math import exp, isfinite, log, pi
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = HERE.parents[1]

sys.path.insert(0, str(SIM))
from harness.derived import DerivedTable, load_module  # noqa: E402

_c = load_module(HERE.parent / "testbench" / "campaign.py")

TRACE = "supply_transient_full.csv"
DECIM_S = 20e-9            # settings.sh KD_DECIM
LATE_S = 3.2e-6            # one plateau window of the deck (p7..p8, p11..p12)
#: The profile's place in the hold-length order, reported as the `rank` column
#: and the order rows are emitted in.  `rlk` is last: its tstop (91.2 us) is the
#: longest of the four.
PROF_RANK = {"dflt": 0, "xhi": 1, "xend": 2, "rlk": 3}

#: The profile's criterion-3 RESOLVING POWER, which is not the same order.
#: run.sh escalates dflt -> xhi (high-plateau hold out) -> xend (post-ramp
#: window out), each strictly stronger than the last on every plateau, and
#: best_row reads criterion 3 at the strongest row a corner ran.  `rlk` measures
#: the same three plateaus at the same instants as xhi -- its p7/p8 are xhi's
#: and its post-ramp window is the default t_rend + 1.6 us .. tstop - 1.6 us --
#: with only the high-plateau HOLD pushed further out, which does not move where
#: ferr_hi is read.  So rlk outranks xhi and xend still outranks both: a record
#: that ran xend reads criterion 3 there, exactly as before rlk existed.
CRIT3_RANK = {"dflt": 0, "xhi": 1, "rlk": 2, "xend": 3}
TARGET = _c.KFOUT

PLATEAU = (
    "ferr_lo", "ferr_hi", "ferr_end", "fout_lo", "fout_hi", "fout_end", "fout_s", "fout_r",
    "vc_lo", "vc_hi", "vc_end", "vc_smax", "vc_smin", "vc_rmax", "vc_rmin", "vc_all_max",
    "vc_all_min", "lock_lo", "lock_stp", "lock_hi", "lock_rmp", "lock_end", "lock_min",
    "i_core_lo", "i_vco_lo", "i_div_lo", "i_core_hi", "i_vco_hi", "i_div_hi",
    "i_core_end", "i_vco_end", "i_div_end",
)
PROBES = tuple(f"phi{i:02d}" for i in range(1, 13))
UNSETTLED_VERDICTS = {
    "ferr_lo": "low-plateau-unsettled",
    "ferr_hi": "high-plateau-unsettled",
    "ferr_end": "end-plateau-unsettled",
}
WINDOW_FIELDS = ("tstop", "t_step", "t_edge", "t_ramp", "t_rend") + tuple(f"p{i}" for i in range(1, 13))

_cache: dict[str, tuple[tuple, dict | None]] = {}


def seconds(literal: str) -> float:
    literal = str(literal)
    value = float(literal.rstrip("unp"))
    return value * {"u": 1e-6, "n": 1e-9, "p": 1e-12}.get(literal[-1], 1.0)


def reduce_trace(path: Path, vth: float, half_period: float, tstop: float) -> dict | None:
    """One pass over ``wrdata``'s ten columns -> two sequences and late numbers.

    Column pairs are (t, vctrl), (t, lock), (t, vdd), (t, fb), (t, ref).
    """
    decimated: list[tuple] = []
    ref_t: list[float] = []
    ref_lock: list[float] = []
    ref_vctrl: list[float] = []
    ref_vdd: list[float] = []
    fb_t: list[float] = []
    next_t = 0.0
    last_step = 0.0
    prev_t = prev_fb = prev_ref = None
    with path.open() as handle:
        for line in handle:
            parts = line.split()
            if not parts:
                continue
            if len(parts) != 10:
                return None
            try:
                values = tuple(map(float, parts))
            except ValueError:
                return None
            if not all(map(isfinite, values)):
                return None
            t, vctrl, _, lock, _, vdd, _, fb, _, ref = values
            # The raw trace must cover the profile at the reported 20 ns resolution.
            if prev_t is None:
                if t > DECIM_S:
                    return None
            else:
                last_step = t - prev_t
                if not 0 <= last_step <= DECIM_S + 1e-15:
                    return None
            if t + 1e-15 >= next_t:
                decimated.append((t, vctrl, lock, vdd, fb))
                next_t = t + DECIM_S
            if prev_t is not None:
                if prev_ref < vth <= ref:
                    ref_t.append(prev_t + (t - prev_t) * (vth - prev_ref) / (ref - prev_ref))
                    ref_lock.append(lock)
                    ref_vctrl.append(vctrl)
                    ref_vdd.append(vdd)
                if prev_fb < vth <= fb:
                    fb_t.append(prev_t + (t - prev_t) * (vth - prev_fb) / (fb - prev_fb))
            prev_t, prev_fb, prev_ref = t, fb, ref
    if prev_t is None or abs(prev_t - tstop) > last_step + 1e-15:
        return None
    # phase_trace.awk's pairing: each REF crossing takes the nearest FB crossing,
    # found with a monotone cursor; |phi| >= half a period is dropped.
    # `cycles` keeps that dropped REF edge, with no phase, so a reader that needs
    # CONSECUTIVE reference cycles can see the hole; `phase` is the paired rows.
    cycles: list[tuple] = []
    j = 0
    for i, tr in enumerate(ref_t):
        while j + 1 < len(fb_t) and (fb_t[j + 1] - tr) ** 2 < (fb_t[j] - tr) ** 2:
            j += 1
        paired = bool(fb_t) and -half_period < fb_t[j] - tr < half_period
        cycles.append((tr, (fb_t[j] - tr) * 1e9 if paired else None,
                       ref_lock[i], ref_vctrl[i], ref_vdd[i]))
    phase = [row for row in cycles if row[1] is not None]
    late = [row for row in decimated if row[0] >= tstop - LATE_S]
    late_phi = [row[1] for row in phase if row[0] >= tstop - LATE_S]
    if not late or not late_phi:
        return None
    return {
        "decimated": decimated,
        "cycles": cycles,
        "phase": phase,
        "lock_last_avg": sum(r[2] for r in late) / len(late),
        "phi_last_ns": sum(late_phi) / len(late_phi),
    }


def reassert_time(trace: dict, edge_end: float) -> float | None:
    """Time after the edge when LOCK reaches 90% of the sampled rail and holds."""
    held_from = None
    for t, _vctrl, lock, vdd, _fb in trace["decimated"]:
        if t < edge_end:
            continue
        if lock < _c.ACC_LOCK_FRAC * vdd:
            held_from = None
        elif held_from is None:
            held_from = t
    return None if held_from is None else held_from - edge_end


def _reduce_point(point) -> dict | None:
    raw = point.raw(TRACE)
    if not raw.exists():
        return None
    p = point.params
    stat = raw.path.stat()
    args = (float(p["v_lo"]) / 2.0, 0.5 / float(p["fref"]), seconds(p["tstop"]))
    edge_end = seconds(p["t_step"]) + seconds(p["t_edge"])
    signature = (raw.path, stat.st_size, stat.st_mtime_ns, args, edge_end)
    cached = _cache.get(point.corner_id)
    if cached is not None and cached[0] == signature:
        return cached[1]
    trace = reduce_trace(raw.path, *args)
    if trace is not None:
        trace["reassert"] = reassert_time(trace, edge_end)
    _cache[point.corner_id] = (signature, trace)
    return trace


def row_verdict(measurements: dict) -> str:
    """Grade residual frequency on all three plateaus."""
    if any(measurements.get(key) is None or not isfinite(measurements[key]) for key in UNSETTLED_VERDICTS):
        return "incomplete-measurements"
    for key, verdict in UNSETTLED_VERDICTS.items():
        if abs(measurements[key]) > _c.ACC_FERR:
            return verdict
    return "stays-locked"


def derive_point(point) -> dict:
    m, out = point.measurements, {}
    for name in ("fout_lo", "fout_hi", "fout_end"):
        if m.get(name) is not None:
            out[name + "_rel"] = abs(m[name] - TARGET) / TARGET
    trace = _reduce_point(point)
    if trace is None:
        return out
    for key in ("lock_last_avg", "phi_last_ns"):
        if trace[key] is not None:
            out[key] = trace[key]
    if trace["reassert"] is not None:
        out["lock_reassert_s"] = trace["reassert"]
    out["n_trace_cycles"] = len(trace["phase"])
    return out


def _points(points):
    return sorted(points, key=lambda p: (p.corner, p.temp_c, PROF_RANK[p.axes["prof"]]))


#: How `supply_dynamic` describes its profiles and which row criterion 3 reads.
#: A run with no `rlk` point keeps the wording it had before that profile
#: existed, so its serialized table is byte-identical to one written then.
_PROFILE_TEXT = (
    "prof is dflt (hold to 30.4 us), xhi (the #253 high-plateau escalation, 55.5 us) or "
    "xend (the #255 end-plateau escalation, 84.3 us). row_verdict grades that row's "
    "ferr_lo, ferr_hi and ferr_end against ACC_FERR = 1e-3; best_row marks each corner's longest "
    "hold, at which criterion3_verdict is read -- run.sh's own rule, applied after the "
    "fact because a manifest cannot branch. "
)
_PROFILE_TEXT_RLK = (
    "prof is dflt (hold to 30.4 us), xhi (the #253 high-plateau escalation, 55.5 us), "
    "xend (the #255 end-plateau escalation, 84.3 us) or rlk (the #395/#405 re-lock "
    "hold, 91.2 us, measured in the relock_measurement table beside this one). "
    "row_verdict grades that row's ferr_lo, ferr_hi and ferr_end against "
    "ACC_FERR = 1e-3; best_row marks the strongest criterion-3 row each corner ran, "
    "at which criterion3_verdict is read -- run.sh's own rule, applied after the fact "
    "because a manifest cannot branch. rlk outranks xhi (same plateau instants, "
    "longer high-plateau hold) and xend still outranks both (same instants again, "
    "post-ramp window pushed out), so a record that ran xend reads criterion 3 there. "
)


def supply_dynamic_table(run) -> DerivedTable:
    rows: list[dict] = []
    best: dict[tuple, dict] = {}
    failed = {point.corner_id for point in run.failed_points}
    for point in _points((*run.points, *run.failed_points)):
        m = {} if point.corner_id in failed else point.measurements
        p = point.params
        prof = point.axes["prof"]
        trace = None if point.corner_id in failed else _reduce_point(point)
        row = {
            "point": point, "prof": prof, "rank": PROF_RANK[prof],
            "crit3": CRIT3_RANK[prof],
            "bundle": point.corner, "temp": point.temp_c, "m": m, "p": p,
            "trace": trace, "verdict": row_verdict(m) if trace is not None else "incomplete-trace",
        }
        rows.append(row)
        key = (point.corner, point.temp_c)
        if key not in best or row["crit3"] > best[key]["crit3"]:
            best[key] = row
    missing = [r["point"].corner_id for r in rows if r["trace"] is None]
    not_locked = sum(row["verdict"] in UNSETTLED_VERDICTS.values() for row in best.values())
    missing_residuals = [r["point"].corner_id for r in rows if r["verdict"] == "incomplete-measurements"]
    has_rlk = any(row["prof"] == RELOCK_PROF for row in rows)
    out = []
    for row in rows:
        m, p, trace = row["m"], row["p"], row["trace"] or {}
        v_hi = float(p["v_hi"])
        flag_hi = m.get("lock_hi")
        asserted = "unknown"
        if flag_hi is not None and isfinite(flag_hi):
            asserted = "yes" if flag_hi >= _c.ACC_LOCK_FRAC * v_hi else "no"
        best_row = best[(row["bundle"], row["temp"])] is row
        out.append(tuple(
            [row["point"].corner_id, row["bundle"], "%g" % row["temp"], row["prof"], row["rank"],
             "%.4f" % float(p["vctrl0"]), _c.band_of(p), _c.trim_of(p)]
            + [p[k] for k in WINDOW_FIELDS]
            # Full precision for residuals graded again by the comparison tool.
            + [str(m[k]) if k in UNSETTLED_VERDICTS and m.get(k) is not None else _f(m.get(k))
               for k in PROBES + PLATEAU]
            + [_f(m.get("fout_lo_rel"), "%.4g"), _f(m.get("fout_hi_rel"), "%.4g"),
               _f(m.get("fout_end_rel"), "%.4g"),
               _f(trace.get("lock_last_avg"), "%.4g"), _f(trace.get("phi_last_ns"), "%.4g"),
               _f(trace.get("reassert"), "%.6g"), len(trace["phase"]) if trace else "nan",
               row["verdict"], "yes" if best_row else "no",
               asserted,
               row["verdict"] if best_row else ""]
        ))
    return DerivedTable(
        name="supply_dynamic",
        description=(
            "the supply step/ramp, one row per (corner, profile): the twelve snapped REF->FB "
            "phase probes, the residual frequency error, output frequency, control voltage, "
            "LOCK flag and per-domain current on each plateau, and the two disturbance windows. "
            + (_PROFILE_TEXT_RLK if has_rlk else _PROFILE_TEXT) +
            "flag_hi_asserted is lock_hi >= 0.90 of the "
            "high rail at this row, or unknown when lock_hi is unmeasured. lock_last_avg / "
            "phi_last_ns are the flag and the mean phase "
            "over the last 3.2 us of the trace; lock_reassert_s is when the flag first "
            "re-asserted after the step edge and held at 90% or more of the sampled rail "
            "(seconds after the edge ends; nan = "
            "it never did). An unsettled plateau at a corner's longest hold fails the campaign. "
            "Missing traces or residuals leave the evidence incomplete."
        ),
        columns=(("corner_id", "bundle", "temp_c", "prof", "rank", "vctrl0_v", "band", "trim_code")
                 + WINDOW_FIELDS + PROBES + PLATEAU
                 + ("fout_lo_rel", "fout_hi_rel", "fout_end_rel", "lock_last_avg", "phi_last_ns",
                    "lock_reassert_s", "n_trace_cycles", "row_verdict", "best_row",
                    "flag_hi_asserted", "criterion3_verdict")),
        rows=tuple(out),
        verdict="fail" if not_locked else "incomplete" if missing or missing_residuals or not rows else "pass",
        notes=tuple(
            [f"{not_locked} of {len(best)} corner(s) measured unsettled at their longest hold"]
            + ([f"trace missing or incomplete for {', '.join(missing)}"] if missing else [])
            + ([f"plateau residuals missing for {', '.join(missing_residuals)}"] if missing_residuals else [])),
    )


def sequence_tables(run) -> list[DerivedTable]:
    transient, phase = [], []
    missing = [point.corner_id for point in run.failed_points]
    for point in _points(run.points):
        trace = _reduce_point(point)
        if trace is None:
            missing.append(point.corner_id)
            continue
        prof = point.axes["prof"]
        for t, vctrl, lock, vdd, fb in trace["decimated"]:
            transient.append((point.corner_id, prof, "%.9g" % t, "%.6g" % vctrl, "%.6g" % lock,
                              "%.6g" % vdd, "%.6g" % fb))
        for tr, phi, lock, vctrl, vdd in trace["phase"]:
            phase.append((point.corner_id, prof, "%.12g" % tr, "%.6f" % phi, "%.6g" % lock,
                          "%.6g" % vctrl, "%.6g" % vdd))
    note = (f"trace missing or incomplete for {', '.join(missing)}",) if missing else ()
    verdict = "incomplete" if missing or not transient else None
    return [
        DerivedTable(
            name="supply_transient",
            description=(
                "the step/ramp transient decimated to the nearest ngspice sample every 20 ns, "
                "no interpolation -- the control node, the LOCK flag, the rail and the feedback "
                "divider output, one row per (corner, profile). The waveform the criterion-3 "
                "argument rests on (sim/README.md's waveform rule); the REF->FB phase run.sh "
                "kept v(ref) for is the phase_trace table beside it."
            ),
            columns=("corner_id", "prof", "t_s", "vctrl_v", "lock_v", "vdd_v", "fb_v"),
            rows=tuple(transient),
            verdict=verdict,
            notes=note,
        ),
        DerivedTable(
            name="phase_trace",
            description=(
                "per-REFERENCE-cycle REF->FB phase trace across the whole profile (#395): the "
                "interpolated v(ref) rising crossing at v_lo/2, one row per cycle, paired with "
                "the nearest v(fb) rising crossing; phi_ns positive means FB lags REF; a pair "
                "further apart than half a reference period is dropped, not folded. The flag, "
                "the control node and the rail are the ngspice sample at the crossing, "
                "un-interpolated. phase_trace.awk's algorithm exactly."
            ),
            columns=("corner_id", "prof", "t_ref_s", "phi_ns", "lock_v", "vctrl_v", "vdd_v"),
            rows=tuple(phase),
            verdict=verdict,
            notes=note,
        ),
    ]


# --------------------------------------------------------------------------
# The #405 post-supply-step RE-LOCK measurement (relock_measurement.sh, ported)
# --------------------------------------------------------------------------
# `relock_measurement.sh` is the analysis DR-011 Decision 4 names: it reads the
# per-REFERENCE-cycle REF->FB phase trace of a step/ramp run whose high-plateau
# hold was pushed past `lock` re-assertion (the `rlk` profile) and reports, for
# each corner, WHEN the phase got back inside each threshold and STAYED
# there, plus a measured decay law. The batch deck also has detector trim
# inputs, so we report its ladder beside the one the shell campaign used.
# The script reads a CSV that holds only the PAIRED
# reference cycles, so a reference cycle with no feedback edge is invisible to
# it and the rows on either side look adjacent.  Here every REF edge is a row,
# and one without a phase VIOLATES each phase threshold: an interval cannot be
# continuous lock across a feedback cycle that is missing.
#
# Why it is a separate table from `supply_dynamic`: the `rlk` profile's
# post-ramp window is the DEFAULT t_rend + 1.6 us .. tstop - 1.6 us, not
# `xend`'s escalated one, so it answers the re-lock question and does not
# supersede `xend`'s end-plateau reading.  Keeping the re-lock columns out of
# `supply_dynamic` also keeps that table byte-identical for a run without `rlk`.
#
#   t_relock_assert_us   against the historical untrimmed edge (#1265).
#   t_relock_assert_trimmed_us
#                        against the rule-trimmed detector's measured edge.
#   t_relock_1ns_us      against the ratified Lock criterion's phase bound
#                        (campaign.ACC_PHI_S, spec/pll.md "Lock criterion").
#   t_lockcrit_us        that criterion in FULL: LOCK_CYCLES consecutive
#                        reference cycles with |phi| <= ACC_PHI_S AND
#                        |df_out/f_target| <= ACC_FERR, reported at the START
#                        of the window, which is how spec/pll.md defines it.
# and one that is not a threshold question:
#   t_lockflag_us        when v(lock) itself comes up and stays up, sampled at
#                        every REF edge whether or not a feedback edge pairs
#                        with it.
#
# Every one means "...and STAYS satisfied to the end of the hold", scanned
# BACKWARD from the hold's end: a forward scan would report the first momentary
# excursion through the threshold during a ringing tail as the answer, which is
# exactly what an under-damped response produces.  A threshold never satisfied
# by the hold's end is reported as `>hold` -- a LOWER BOUND, not a number.

#: The profile whose hold is long enough for the re-lock measurement.
RELOCK_PROF = "rlk"

#: The dominant closed-loop pole as a FREQUENCY, exactly as spec/pll.md's
#: "Lock time" section states it (1/(2 pi R C1) = 17.09 kHz) and exactly as
#: relock_measurement.sh cites it.  tau is derived from it, so this module
#: carries one cited number and not two.
FP_HZ = 17.09e3
TAU_LOOP_US = 1e6 / (2.0 * pi * FP_HZ)

#: spec/pll.md "Lock criterion": the consecutive-reference-cycle hold both
#: parts of the criterion must satisfy together.
LOCK_CYCLES = 20

#: relock_measurement.sh's interpolation noise floor, in ns.  Crossing instants
#: come from linear interpolation across at most one closed-loop timestep
#: ceiling, so a |phi - phi_settled| below this is not a measurement of anything
#: and is excluded from the log-linear fit rather than dominating it.
E_FLOOR_NS = 0.02

#: The fixed, stated fit window for the log-linear decay fit: 1 tau .. 5 tau
#: after the step edge, and the smallest sample count that may be fitted.
FIT_TAU_LO, FIT_TAU_HI, FIT_MIN_N = 1.0, 5.0, 10

#: Fewer in-hold phase cycles than this is not a re-lock measurement; the shell
#: script errors out on it, and a row here is reported incomplete instead.
MIN_HOLD_CYCLES = 50

#: The same span the late-window averages use: how many trailing in-hold cycles
#: the MEASURED asymptote (phi_settled) is the mean of.
SETTLED_CYCLES = 20

#: The manifest pins the detector ladders. The attended run supplies
#: steady_ctrl with --join using the corresponding steady grid.
LD_WINDOW_JOIN = "ld_window"
LD_TRIMMED_JOIN = "ld_window_trimmed"
STEADY_CTRL_JOIN = "steady_ctrl"


def _covers_hold(times: list[float], edge_end: float, hold_end: float, tref: float) -> bool:
    """Whether every REF edge the hold should contain is there, first to last.

    The reference is an ideal source, so a hole in it is a defect of the trace
    and not a loop result: no re-lock time may be read across one.
    """
    marks = [edge_end, *times, hold_end]
    return all(b - a <= 1.01 * tref for a, b in zip(marks, marks[1:]))


def _stays_within(times: list[float], values: list, limit: float,
                  edge_end: float, lower: bool = False) -> float | None:
    """Seconds after ``edge_end`` from which ``values`` stays within ``limit``.

    ``relock_measurement.sh``'s backward scan: the answer is the sample AFTER
    the last one that violates the threshold, ``None`` (reported ``>hold``) when
    the violation is the hold's last sample, and the hold's first sample when
    nothing violates it at all.  A missing value (an unpaired reference cycle)
    is a violation.  ``lower`` grades ``value >= limit`` (the LOCK flag) instead
    of ``|value| <= limit``.
    """
    for index in range(len(values) - 1, -1, -1):
        value = values[index]
        if value is None or (value < limit if lower else abs(value) > limit):
            return times[index + 1] - edge_end if index < len(values) - 1 else None
    return times[0] - edge_end


def _fractional_frequency_error(times: list[float], phi_ns: list[float]) -> list[float]:
    """Per-cycle fractional frequency error, centred over +/-10 cycles.

    ``f_out = N * f_fb``, so the fractional error of ``f_out`` equals that of
    ``f_fb``, which is ``-d(phi)/dt``.  The window is 20 reference cycles wide
    -- the same hold the ratified criterion names -- so the two parts of that
    criterion are evaluated over the same span.  The cycles must be consecutive.
    """
    n = len(times)
    out = []
    for index in range(n):
        lo = max(index - 10, 0)
        hi = min(index + 10, n - 1)
        out.append(-((phi_ns[hi] - phi_ns[lo]) * 1e-9) / (times[hi] - times[lo]))
    return out


def _lock_criterion(hold: list[tuple], edge_end: float) -> float | None:
    """The ratified Lock criterion in full, in seconds after ``edge_end``.

    Only the unbroken run of paired cycles that ends on the hold's LAST REF edge
    can qualify.  The answer is the first cycle of that run from which phase and
    frequency both hold to its end, for at least ``LOCK_CYCLES`` cycles.
    """
    tail: list[tuple] = []
    for row in reversed(hold):
        if row[1] is None:
            break
        tail.append(row)
    if len(tail) < LOCK_CYCLES:
        return None
    tail.reverse()
    times, phi_ns = [row[0] for row in tail], [row[1] for row in tail]
    ferr = _fractional_frequency_error(times, phi_ns)
    start = len(tail)
    while start and abs(phi_ns[start - 1]) <= _c.ACC_PHI_S * 1e9 and abs(ferr[start - 1]) <= _c.ACC_FERR:
        start -= 1
    return times[start] - edge_end if len(tail) - start >= LOCK_CYCLES else None


def _decay_fit(times: list[float], error_ns: list[float], edge_end: float) -> tuple:
    """Log-linear fit of ``|phi - phi_settled|`` over the stated tau window.

    Returns ``(tau_us, r2, n)``.  The sums are taken about the means: a window
    whose log-amplitude does not vary beyond rounding has no slope and no
    correlation to report, and both come back ``None``.
    """
    points = []
    for t, err in zip(times, error_ns):
        micro = (t - edge_end) * 1e6
        if FIT_TAU_LO * TAU_LOOP_US <= micro <= FIT_TAU_HI * TAU_LOOP_US and abs(err) >= E_FLOOR_NS:
            points.append((micro, log(abs(err))))
    count = len(points)
    if count < FIT_MIN_N:
        return None, None, count
    mean_x = sum(x for x, _ in points) / count
    mean_y = sum(y for _, y in points) / count
    sxx = sum((x - mean_x) ** 2 for x, _ in points)
    sxy = sum((x - mean_x) * (y - mean_y) for x, y in points)
    syy = sum((y - mean_y) ** 2 for _, y in points)
    if sxx == 0 or syy <= count * (1e-12 * max(1.0, abs(mean_y))) ** 2:
        return None, None, count
    slope = sxy / sxx
    return (-1.0 / slope if slope < 0 else None), sxy * sxy / (sxx * syy), count


def _sign_changes(error_ns: list[float]) -> int:
    """How many times ``phi - phi_settled`` crosses zero across the hold.

    Completely model-free: a first-order decay crosses its asymptote zero
    times, an under-damped second-order response rings through it.
    """
    sign = 0
    changes = 0
    for err in error_ns:
        if abs(err) < E_FLOOR_NS:
            continue
        this = 1 if err > 0 else -1
        if sign and this != sign:
            changes += 1
        sign = this
    return changes


def _decay_rows(times: list[float], error_ns: list[float], edge_end: float) -> list[tuple]:
    """The per-tau shrink table over the whole hold."""
    rows = []
    micros = [(t - edge_end) * 1e6 for t in times]
    for k in range(int(micros[-1] / TAU_LOOP_US)):
        start_us, end_us = k * TAU_LOOP_US, (k + 1) * TAU_LOOP_US
        first = next((i for i, m in enumerate(micros) if m >= start_us), None)
        last = None
        for i, m in enumerate(micros):
            if m <= end_us:
                last = i
        if first is None or last is None or last <= first:
            continue
        e_start, e_end = error_ns[first], error_ns[last]
        rows.append((k, start_us, end_us, e_start, e_end,
                     abs(e_end) / abs(e_start) if abs(e_start) > E_FLOOR_NS else None))
    return rows


def relock_measures(cycles, *, t_step: float, edge_end: float, hold_end: float,
                    tref: float, v_hi: float, ld_assert_ns: float,
                    ld_assert_trimmed_ns: float | None = None) -> dict | None:
    """``relock_measurement.sh``'s whole reduction over one phase trace.

    ``cycles`` is ``reduce_trace``'s per-REFERENCE-cycle sequence, whole-profile:
    ``(t_ref_s, phi_ns, lock_v, vctrl_v, vdd_v)``, with ``phi_ns`` ``None`` where
    no feedback edge pairs with that reference edge.  The measurement window is
    the post-step hold, ``edge_end <= t_ref < hold_end`` (``hold_end`` is the
    profile's ``t_ramp``, where the rail starts moving again).  Returns ``None``
    when that window is missing reference edges, or holds too few paired cycles
    to be a measurement.
    """
    pre = [(row[0], row[1]) for row in cycles if row[0] < edge_end and row[1] is not None]
    hold = [row for row in cycles if edge_end <= row[0] < hold_end]
    ref_times = [row[0] for row in hold]
    paired = [row for row in hold if row[1] is not None]
    if len(paired) < MIN_HOLD_CYCLES or not _covers_hold(ref_times, edge_end, hold_end, tref):
        return None
    times = [row[0] for row in paired]
    phi_ns = [row[1] for row in paired]
    ref_phi = [row[1] for row in hold]

    # The undisturbed static phase this corner was sitting at before the step.
    settled_pre = [phi for t, phi in reversed(pre) if t < t_step][:SETTLED_CYCLES]
    phi_pre = sum(settled_pre) / len(settled_pre) if settled_pre else 0.0

    # The excursion peak, and the MEASURED asymptote -- not solved for, not
    # assumed: the mean phase over the hold's last SETTLED_CYCLES paired cycles.
    peak_index = max(range(len(phi_ns)), key=lambda i: abs(phi_ns[i]))
    phi_settled = sum(phi_ns[-SETTLED_CYCLES:]) / SETTLED_CYCLES
    error_ns = [phi - phi_settled for phi in phi_ns]
    tau_meas, fit_r2, fit_n = _decay_fit(times, error_ns, edge_end)
    return {
        "n_cycles": len(paired),
        "n_unpaired": len(hold) - len(paired),
        "hold_us": (ref_times[-1] - edge_end) * 1e6,
        "hold_tau": (ref_times[-1] - edge_end) * 1e6 / TAU_LOOP_US,
        "phi_pre_ns": phi_pre,
        "phi_peak_ns": phi_ns[peak_index],
        "t_phipeak_us": (times[peak_index] - edge_end) * 1e6,
        "phi_settled_ns": phi_settled,
        "ld_assert_ns": ld_assert_ns,
        "ld_assert_trimmed_ns": ld_assert_trimmed_ns,
        "t_relock_assert_s": _stays_within(ref_times, ref_phi, ld_assert_ns, edge_end),
        "t_relock_assert_trimmed_s": (
            _stays_within(ref_times, ref_phi, ld_assert_trimmed_ns, edge_end)
            if ld_assert_trimmed_ns is not None else None
        ),
        "t_relock_1ns_s": _stays_within(ref_times, ref_phi, _c.ACC_PHI_S * 1e9, edge_end),
        "t_lockcrit_s": _lock_criterion(hold, edge_end),
        "t_lockflag_s": _stays_within(ref_times, [row[2] for row in hold],
                                      _c.ACC_LOCK_FRAC * v_hi, edge_end, lower=True),
        "tau_loop_us": TAU_LOOP_US,
        "tau_meas_us": tau_meas,
        "tau_ratio": tau_meas / TAU_LOOP_US if tau_meas else None,
        "fit_r2": fit_r2,
        "fit_n": fit_n,
        "e_sign_changes": _sign_changes(error_ns),
        "decay": _decay_rows(times, error_ns, edge_end),
    }


def _join_row(run, alias: str, match) -> dict | None:
    """Only an unambiguous match supplies evidence, regardless of CSV order."""
    join = run.joins.get(alias)
    matches = [row for row in join.rows if match(row)] if join else []
    return matches[0] if len(matches) == 1 else None


def _detector_edge(run, alias, point) -> tuple[float | None, float | None]:
    """Return the ladder rail and largest asserted phase error in ns.

    Both records have one ladder per (process, temperature). Of the three
    campaign cells only ss was swept at the high rail.
    """
    edge = _join_row(run, alias,
                     lambda row: row.get("process") == point.corner
                     and _num(row.get("temp_c")) == point.temp_c)
    if not edge:
        return None, None
    rail = _num(edge.get("vdd_v"))
    limit = _num(edge.get("asserted_up_to_s"))
    if rail is None or rail <= 0 or limit is None or not 0 < limit < 0.5 / float(point.params["fref"]):
        return None, None
    return rail, limit * 1e9


def _steady_control(run, point, trim_code: int | str, v_hi: float) -> tuple[str, float | None]:
    """Average LOCK from tb to tstop and phase movement from ta to tb.

    A low flag can still rise later. The pre-trim grid cannot supply this
    comparison because it has no detector trim code.
    """
    steady = _join_row(run, STEADY_CTRL_JOIN,
                       lambda row: row.get("bundle") == point.corner
                       and _num(row.get("temp_c")) == point.temp_c
                       and _num(row.get("vdd_v")) == v_hi
                       and _num(row.get("trim_code")) == trim_code)
    level = _num(steady.get("lock_lvl_v")) if steady else None
    if level is None:
        return "unknown", None
    flag = "yes" if level >= _c.ACC_LOCK_FRAC * v_hi else "no"
    return flag, _num(steady.get("dphi_win_ns"))


def _num(text) -> float | None:
    """A FINITE number, or ``None``: a ``nan`` cell is missing evidence."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if isfinite(value) else None


def _hold(value, pattern: str = "%.4g") -> str:
    """A measured "...and stays" time in us, or ``>hold`` -- a LOWER BOUND."""
    return ">hold" if value is None else pattern % (value * 1e6)


def _na(value, pattern: str = "%.4f") -> str:
    return "n/a" if value is None else pattern % value


RELOCK_COLUMNS = (
    "corner_id", "bundle", "temp_c", "prof", "t_edge_end_s", "t_hold_end_s",
    "hold_us_from_edge", "hold_tau", "n_cycles", "n_unpaired", "phi_pre_ns", "phi_peak_ns",
    "t_phipeak_us", "phi_settled_ns", "trim_code", "ld_window_vdd_v",
    "ld_assert_ns", "ld_assert_trimmed_ns", "steady_lock_ok", "steady_dphi_win_ns",
    "t_relock_assert_us", "t_relock_assert_trimmed_us", "t_relock_1ns_us", "t_lockcrit_us", "t_lockflag_us",
    "tau_loop_us", "tau_meas_us", "tau_ratio", "fit_r2", "fit_n", "e_sign_changes",
    "phi07_meas_ns", "phi07_trace_ns", "phi08_meas_ns", "phi08_trace_ns",
)
DECAY_COLUMNS = ("corner_id", "bundle", "temp_c", "k", "t_start_us", "t_end_us",
                 "e_start_ns", "e_end_ns", "shrink", "k_singlepole")


def _triggered_phi(cycles, delay: float) -> float | None:
    """The trace's phase at the cycle a ``.measure ... rise=1 td=delay`` reads.

    That is the first REF rise AFTER the delay, not the nearest one: the probes
    sit on a reference half-period, so the edge before is about as close.  The
    free SELF-CHECK on the extraction -- the deck's own phi07/phi08 read the same
    two cycles, so the two must agree.
    """
    return next((row[1] for row in cycles if row[0] >= delay), None)


def relock_tables(run) -> list[DerivedTable]:
    """The re-lock measurement and its per-tau decay table, for `rlk` points."""
    rows: list[tuple] = []
    decay: list[tuple] = []
    incomplete: list[str] = []
    no_trimmed_edge: list[str] = []
    no_control: list[str] = []
    planned = [p for p in (*run.points, *run.failed_points)
               if p.axes.get("prof") == RELOCK_PROF]
    failed = {p.corner_id for p in run.failed_points}
    for point in sorted(planned, key=lambda p: (p.corner, p.temp_c)):
        trace = None if point.corner_id in failed else _reduce_point(point)
        rail, assert_ns = _detector_edge(run, LD_WINDOW_JOIN, point)
        if trace is None or assert_ns is None:
            incomplete.append(point.corner_id)
            continue
        p = point.params
        v_hi = float(p["v_hi"])
        trim_code = _c.trim_of(p)
        trimmed_rail, trimmed_ns = _detector_edge(run, LD_TRIMMED_JOIN, point)
        # The trimmed ladder measures only the rule-selected code per process.
        if trimmed_rail != rail or trim_code != _c.TRIM_CODE.get(point.corner):
            trimmed_ns = None
        measures = relock_measures(
            trace["cycles"], t_step=seconds(p["t_step"]),
            edge_end=seconds(p["t_step"]) + seconds(p["t_edge"]),
            hold_end=seconds(p["t_ramp"]), tref=1.0 / float(p["fref"]),
            v_hi=v_hi, ld_assert_ns=assert_ns, ld_assert_trimmed_ns=trimmed_ns)
        if measures is None:
            incomplete.append(point.corner_id)
            continue
        if trimmed_ns is None:
            no_trimmed_edge.append(point.corner_id)
        steady_ok, steady_dphi = _steady_control(run, point, trim_code, v_hi)
        if steady_ok == "unknown":
            no_control.append(point.corner_id)
        m = point.measurements
        rows.append((
            point.corner_id, point.corner, "%g" % point.temp_c, point.axes["prof"],
            "%.6g" % (seconds(p["t_step"]) + seconds(p["t_edge"])),
            "%.6g" % seconds(p["t_ramp"]),
            "%.4f" % measures["hold_us"], "%.4f" % measures["hold_tau"],
            measures["n_cycles"], measures["n_unpaired"],
            "%.4f" % measures["phi_pre_ns"], "%.4f" % measures["phi_peak_ns"],
            "%.4f" % measures["t_phipeak_us"], "%.4f" % measures["phi_settled_ns"],
            trim_code, "%.2f" % rail, "%.4g" % assert_ns, _na(trimmed_ns, "%.4g"),
            steady_ok, _na(steady_dphi),
            _hold(measures["t_relock_assert_s"]),
            _hold(measures["t_relock_assert_trimmed_s"]) if trimmed_ns is not None else "n/a",
            _hold(measures["t_relock_1ns_s"]),
            _hold(measures["t_lockcrit_s"]), _hold(measures["t_lockflag_s"]),
            "%.4f" % measures["tau_loop_us"], _na(measures["tau_meas_us"]),
            _na(measures["tau_ratio"]), _na(measures["fit_r2"]),
            measures["fit_n"], measures["e_sign_changes"],
            _f(m.get("phi07") * 1e9 if m.get("phi07") is not None else None, "%.4f"),
            _f(_triggered_phi(trace["cycles"], float(p["p7"])), "%.4f"),
            _f(m.get("phi08") * 1e9 if m.get("phi08") is not None else None, "%.4f"),
            _f(_triggered_phi(trace["cycles"], float(p["p8"])), "%.4f"),
        ))
        for k, start_us, end_us, e_start, e_end, shrink in measures["decay"]:
            decay.append((point.corner_id, point.corner, "%g" % point.temp_c, k,
                          "%.4f" % start_us, "%.4f" % end_us,
                          "%.4f" % e_start, "%.4f" % e_end,
                          _na(shrink),
                          "%.6f" % exp(-1.0)))
    notes = []
    if not planned:
        notes.append("no point on the rlk profile in this run: the re-lock measurement is "
                     "empty by construction, not missing")
    if incomplete:
        notes.append(f"no re-lock measurement for {', '.join(incomplete)}")
    if no_trimmed_edge:
        notes.append(f"no matching ld_window_trimmed edge for {', '.join(no_trimmed_edge)}")
    if no_control:
        notes.append(f"no matching steady-state LOCK control for {', '.join(no_control)}. "
                     "Supply --join steady_ctrl=<supply_steady.csv> with the same corner, rail and trim_code.")
    return [
        DerivedTable(
            name="relock_measurement",
            description=(
                "the post-supply-step RE-LOCK measurement (#395, DR-011 Decision 4), one row "
                "per corner on the rlk profile. Each re-lock time is measured in us from "
                "the END of the supply step edge. A backward scan finds the first cycle "
                "from which the condition holds through the end of the hold. '>hold' is "
                "a lower bound when no such interval was observed. "
                "n_unpaired counts the hold's reference cycles with no feedback edge "
                "within half a period; each one violates every phase threshold, so no phase "
                "time is read across it. t_relock_assert_us uses the historical untrimmed "
                "ld_assert_ns (ld_window, #1265). t_relock_assert_trimmed_us uses "
                "ld_assert_trimmed_ns (ld_window_trimmed, rule-selected trim_code). Both "
                "ladders were swept at ld_window_vdd_v, which can differ from the high rail. "
                "A missing trimmed edge gives n/a. t_relock_1ns_us tests the ratified "
                "Lock criterion's phase bound. t_lockcrit_us tests that criterion "
                f"in full (|phi| and |df_out/f_target| together, {LOCK_CYCLES} consecutive "
                "reference cycles, reported at the START of the window); t_lockflag_us is "
                "when v(lock) itself comes up and stays up, sampled at every reference edge. "
                "steady_lock_ok tests whether the undisturbed control's mean LOCK level "
                "from tb to tstop was at least 90% of the high rail (steady_ctrl, same "
                "corner and trim_code). A 'no' allows later assertion. steady_dphi_win_ns "
                "gives the phase movement from ta to tb when available. "
                "phi_settled_ns is the MEASURED asymptote, "
                f"the mean phase over the hold's last {SETTLED_CYCLES} paired cycles. tau_meas_us / "
                f"fit_r2 are a log-linear fit of |phi - phi_settled| over {FIT_TAU_LO:g} tau "
                f".. {FIT_TAU_HI:g} tau after the edge, excluding |e| < {E_FLOOR_NS} ns (the "
                "interpolation floor): tau_ratio > 1 is SLOWER than the loop's own dominant "
                "pole, and a low fit_r2 means the tail is not one exponential at all whatever "
                "tau_meas says; both are n/a where the window has no slope to fit. e_sign_changes is model-free -- a first-order decay crosses "
                "its asymptote 0 times, an under-damped second-order response rings through. "
                "phi0{7,8}_meas_ns vs phi0{7,8}_trace_ns is the free self-check on the trace "
                "extraction: the deck's own .measure against the trace at the same cycle, the "
                "first reference rise after each probe delay."
            ),
            columns=RELOCK_COLUMNS,
            rows=tuple(rows),
            verdict="incomplete" if incomplete or no_control or no_trimmed_edge else None,
            notes=tuple(notes),
        ),
        DerivedTable(
            name="relock_decay_law",
            description=(
                "one row per (corner, tau window) across the post-step hold of the rlk "
                "profile. e_ns = phi_ns - phi_settled_ns, with phi_settled measured over the "
                f"hold's last {SETTLED_CYCLES} cycles. shrink = |e_end| / |e_start| over the "
                "window, 'n/a' where |e_start| is below the interpolation floor. "
                "k_singlepole = exp(-1), what ONE pole at the loop's own tau gives over one "
                "tau: shrink BELOW it is closing faster than one pole over that window, "
                "ABOVE it slower."
            ),
            columns=DECAY_COLUMNS,
            rows=tuple(decay),
            notes=tuple(notes),
        ),
    ]


def derive_tables(run) -> list[DerivedTable]:
    return [supply_dynamic_table(run)] + sequence_tables(run) + relock_tables(run)


def _f(value, pattern: str = "%.6g") -> str:
    return pattern % value if value is not None else "nan"
