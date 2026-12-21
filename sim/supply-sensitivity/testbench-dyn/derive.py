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
criterion-3 verdict read at its longest hold, which is ``run.sh``'s own rule.
"""

from __future__ import annotations

import sys
from math import isfinite
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = HERE.parents[1]

sys.path.insert(0, str(SIM))
from harness.derived import DerivedTable, load_module  # noqa: E402

_c = load_module(HERE.parent / "testbench" / "campaign.py")

TRACE = "supply_transient_full.csv"
DECIM_S = 20e-9            # settings.sh KD_DECIM
LATE_S = 3.2e-6            # one plateau window of the deck (p7..p8, p11..p12)
PROF_RANK = {"dflt": 0, "xhi": 1, "xend": 2}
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
    phase: list[tuple] = []
    j = 0
    for i, tr in enumerate(ref_t):
        while j + 1 < len(fb_t) and (fb_t[j + 1] - tr) ** 2 < (fb_t[j] - tr) ** 2:
            j += 1
        if not fb_t:
            break
        delta = fb_t[j] - tr
        if -half_period < delta < half_period:
            phase.append((tr, delta * 1e9, ref_lock[i], ref_vctrl[i], ref_vdd[i]))
    late = [row for row in decimated if row[0] >= tstop - LATE_S]
    late_phi = [row[1] for row in phase if row[0] >= tstop - LATE_S]
    if not late or not late_phi:
        return None
    return {
        "decimated": decimated,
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
            "bundle": point.corner, "temp": point.temp_c, "m": m, "p": p,
            "trace": trace, "verdict": row_verdict(m) if trace is not None else "incomplete-trace",
        }
        rows.append(row)
        key = (point.corner, point.temp_c)
        if key not in best or row["rank"] > best[key]["rank"]:
            best[key] = row
    missing = [r["point"].corner_id for r in rows if r["trace"] is None]
    not_locked = sum(row["verdict"] in UNSETTLED_VERDICTS.values() for row in best.values())
    missing_residuals = [r["point"].corner_id for r in rows if r["verdict"] == "incomplete-measurements"]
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
            "prof is dflt (hold to 30.4 us), xhi (the #253 high-plateau escalation, 55.5 us) or "
            "xend (the #255 end-plateau escalation, 84.3 us). row_verdict grades that row's "
            "ferr_lo, ferr_hi and ferr_end against ACC_FERR = 1e-3; best_row marks each corner's longest "
            "hold, at which criterion3_verdict is read -- run.sh's own rule, applied after the "
            "fact because a manifest cannot branch. flag_hi_asserted is lock_hi >= 0.90 of the "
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


def derive_tables(run) -> list[DerivedTable]:
    return [supply_dynamic_table(run)] + sequence_tables(run)


def _f(value, pattern: str = "%.6g") -> str:
    return pattern % value if value is not None else "nan"
