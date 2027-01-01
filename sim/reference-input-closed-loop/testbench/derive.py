"""reference-input-closed-loop's reduction: row 9's Lock criterion on a trace.

The deck writes ``v(ref)``, ``v(fb)`` (the two PFD inputs) and ``v(clk)`` at
every internal timestep of a 101 us cold start.  Everything the record carries
about lock is reduced from that trace here, in steps that are each a pure
function, so the regression tests can hand them a synthetic trace:

``parse_trace``      one pass over ``wrdata``'s (t, ref, t, fb, t, clk) rows.
                     Rejects, as an INVALID TRACE rather than a number: a
                     non-numeric or short row, a non-finite value, non-monotone
                     time, a trace that does not span 0 .. ``tstop``, or an
                     internal step above the 100 ps ceiling (sim/README.md).
                     The only slack on the ceiling is the rounding of the two
                     printed timestamps.
``ref_edge_defect``  the reference is an ideal source, so every REF crossing
                     must sit at ``tmid + k*T`` and none may be missing at
                     either end or in between; a defect invalidates the trace.
``pair_cycles``      each REF rising VDD/2 crossing takes the NEAREST FB rising
                     VDD/2 crossing; |phi| >= T/2 is dropped, not folded, and
                     that cycle carries no phase.  The FB edge's index is kept.
``per_cycle``         ``ferr_i = T / (t_fb,i - t_fb,i-1) - 1``, the fractional
                     frequency error of cycle i; ``None`` where a phase is, or
                     where the two FB edges are not CONSECUTIVE (an edge in
                     between means FB is not at the frequency the pair implies).
``first_lock_window`` the earliest j with cycles j .. j+19 ALL qualifying --
                     every phase sample inside 1 ns and every cycle's
                     frequency inside 1000 ppm.  A missing pair is a
                     non-qualifying cycle, never a skip.
``divider_check``    exactly N CLK edges in EVERY FB period of that window.
                     ``ferr`` is CLK's error only under that premise, so an
                     apparent lock without it is an ERROR, not a PASS.
``late_window``      the last 20 cycles' phase, and whether they are SETTLED:
                     every cycle still meets the Lock criterion and the phase
                     moves no more than ``DRIFT_LIMIT_S`` end to end.

Lock time is ``t_ref,j - t_release`` with ``t_release = t_force + 10*tmax``,
the END of the clamp's control ramp (pll_top has no enable pin), and row 9
requires it strictly below 100 us.  The switch itself opens at the ramp's
midpoint, 0.5 ns earlier; windows start only on REF edges, 40 ns apart, and
none falls between the two instants near the bound, so no verdict depends on
which of them is the origin.

Verdicts, with the DN-branch integration guard of sim/README.md applied on
top of the lock result (floor ``3e-4 * VDD`` of the point)::

    4  PASS      locked inside 100 us, detector resolved
    3  FAIL      did not lock inside 100 us, detector resolved
    2  SUSPECT   did not lock, detector NOT resolved -- attribution withheld
    1  REJECTED  an apparent lock with the detector NOT resolved
    0  ERROR     invalid trace, wrong stimulus, missing guard data, or an
                 apparent lock whose divider ratio is missing or not N

``verdict_code`` is that number; the tables carry the word.
"""

from __future__ import annotations

import re
import sys
from bisect import bisect_right
from dataclasses import replace
from math import floor, isfinite
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = HERE.parents[1]

sys.path.insert(0, str(SIM))
from harness.derived import DerivedError, DerivedTable  # noqa: E402

TRACE = "ref_drive_trace.csv"
#: spec/pll.md Lock criterion: 20 consecutive reference cycles.
LOCK_CYCLES = 20
#: |FB - REF| at the PFD inputs [s].
PHI_LIMIT_S = 1e-9
#: |df/f| of CLK, fractional.
FERR_LIMIT = 1e-3
#: DR-046 Decision 4: a late window whose phase moves more than this end to end
#: [s] is still moving, and no displacement is read from it.  One internal
#: timestep ceiling; it bounds the bias on the 20-cycle mean at about half that.
DRIFT_LIMIT_S = 100e-12
#: row 9: lock time from enable-release, strictly below [s].
LOCK_TIME_LIMIT_S = 100e-6
#: sim/README.md's DN-branch floor, as a fraction of the point's supply.
ACC_DN_FRAC = 3e-4
#: The open-loop record's stimulus guards, deliberately looser than the
#: contract's 5 ns and 30-70 %: a point outside them is an infrastructure
#: failure, not a DUT result.
SLEW_GUARD_S = 5.1e-9
DUTY_GUARD = (0.295, 0.705)
LEVEL_GUARD_FRAC = 0.02
#: Every REF edge must sit at tmid + k*T within this: the source is ideal.
REF_EDGE_TOL_S = 2e-9

VERDICT_WORD = {4: "PASS", 3: "FAIL", 2: "SUSPECT", 1: "REJECTED", 0: "ERROR"}
DN_PASS, DN_SUSPECT, DN_FAIL = 2.0, 1.0, 0.0


# --------------------------------------------------------------- the trace --

def seconds(literal) -> float:
    """An ngspice-scale suffix literal (``'100p'``, ``'101u'``, ``'0.8n'``)."""
    if isinstance(literal, (int, float)):
        return float(literal)
    text = str(literal).strip().lower()
    # "meg" before the single letters: its last letter is the giga suffix.
    for suffix, scale in (("meg", 1e6), ("t", 1e12), ("g", 1e9), ("k", 1e3), ("m", 1e-3),
                          ("u", 1e-6), ("n", 1e-9), ("p", 1e-12), ("f", 1e-15), ("a", 1e-18)):
        if text.endswith(suffix):
            return float(text[:-len(suffix)]) * scale
    return float(text)


def timestamp_ulp(token: str) -> float:
    """The weight of the last printed digit of ``'1.0000000000e-04'`` [s]."""
    mantissa, _, exponent = token.lower().partition("e")
    return 10.0 ** (int(exponent or 0) - len(mantissa.partition(".")[2]))


def parse_trace(path: Path, *, tstop: float, tmax: float, tstart: float = 0.0):
    """One pass over the wrdata file -> ``(t, ref, fb, clk, stats)``.

    ``stats`` carries ``dt_int_max``, ``dt_int_mean``, ``n_rows`` and, when the
    trace is rejected, ``reason``.  A rejected trace comes back with its four
    arrays ``None`` and the stats populated, so the record can say WHY.
    """
    reject = lambda reason: (None, None, None, None, {**stats, "reason": reason})  # noqa: E731
    t_out, ref_out, fb_out, clk_out = [], [], [], []
    stats = {"dt_int_max": None, "dt_int_mean": None, "n_rows": 0, "reason": None}
    prev_t = prev_token = None
    over = None  # the first step above the ceiling: (line, step)
    width = None
    with path.open() as handle:
        for lineno, line in enumerate(handle, start=1):
            parts = line.split()
            if not parts or parts[0].startswith(("#", "*")):
                continue
            try:
                values = tuple(map(float, parts))
            except ValueError:
                return reject(f"line {lineno} is not numeric")
            if not all(map(isfinite, values)):
                return reject(f"line {lineno} is not finite")
            if width is None:
                width = len(values)
            if len(values) != width or width < 6:
                return reject(f"line {lineno} has {len(values)} columns")
            t, ref, fb, clk = values[0], values[1], values[3], values[5]
            if prev_t is not None:
                if not t > prev_t:
                    return reject(f"line {lineno} time not increasing")
                if over is None and t - prev_t > tmax:
                    # Each printed timestamp is off by at most half its last digit.
                    rounding = 0.5 * (timestamp_ulp(prev_token) + timestamp_ulp(parts[0]))
                    if t - prev_t > tmax + rounding + 4 * sys.float_info.epsilon * t:
                        over = (lineno, t - prev_t)
            stats["n_rows"] += 1
            t_out.append(t)
            ref_out.append(ref)
            fb_out.append(fb)
            clk_out.append(clk)
            prev_t, prev_token = t, parts[0]
    if not t_out:
        return reject("empty trace")
    steps = [b - a for a, b in zip(t_out, t_out[1:])]
    stats["dt_int_max"] = max(steps) if steps else 0.0
    stats["dt_int_mean"] = (t_out[-1] - t_out[0]) / (len(t_out) - 1) if len(t_out) > 1 else 0.0
    if t_out[0] > tstart + tmax:
        return reject(f"trace starts at {t_out[0]:.3g} s, not {tstart:.3g} s")
    if t_out[-1] < tstop - tmax:
        return reject(f"trace ends at {t_out[-1]:.6g} s before tstop {tstop:.6g} s")
    if over is not None:
        return reject(f"line {over[0]} internal step {over[1]:.4g} s exceeds the {tmax:.3g} s ceiling")
    return t_out, ref_out, fb_out, clk_out, stats


def rising_crossings(t, v, vth: float) -> list[float]:
    """Every rising crossing of ``v`` through ``vth``, linearly interpolated."""
    out = []
    prev_t = prev_v = None
    for ti, vi in zip(t, v):
        if prev_t is not None and prev_v < vth <= vi:
            out.append(prev_t + (ti - prev_t) * (vth - prev_v) / (vi - prev_v))
        prev_t, prev_v = ti, vi
    return out


def ref_edge_defect(ref_t, period: float, *, tmid: float, tstop: float,
                    tol: float = REF_EDGE_TOL_S):
    """Why the REF crossings are not ``tmid + k*period`` over the run, or ``None``.

    The reference is an ideal source, so a hole in its edges -- at either end
    or in between -- is a defect of the trace and not a loop result; no lock
    time may be read across one.  An edge due within ``tol`` of ``tstop`` may or
    may not have crossed, so it is allowed and not required.
    """
    required = floor((tstop - tol - tmid) / period) + 1
    allowed = floor((tstop + tol - tmid) / period) + 1
    if not max(required, 1) <= len(ref_t) <= allowed:
        return f"{len(ref_t)} REF edges where the source has {required}"
    for k, tr in enumerate(ref_t):
        if abs(tr - (tmid + k * period)) > tol:
            return f"REF edge {k} at {tr:.6g} s is missing or off-period"
    return None


# -------------------------------------------------------------- the cycles --

def pair_cycles(ref_t, fb_t, half_period: float):
    """``[(t_ref, phi_s, k_fb), ...]`` -- nearest FB crossing per REF edge.

    ``k_fb`` is that crossing's index in ``fb_t``.  A pair further apart than
    half a reference period is dropped rather than folded, and that REF edge
    carries ``None`` for both.  The cursor over ``fb_t`` is
    monotone, so a REF edge never pairs with an FB edge an earlier one took.
    """
    out = []
    j = 0
    for tr in ref_t:
        while j + 1 < len(fb_t) and (fb_t[j + 1] - tr) ** 2 < (fb_t[j] - tr) ** 2:
            j += 1
        phi = fb_t[j] - tr if fb_t else None
        paired = phi is not None and -half_period < phi < half_period
        out.append((tr, phi, j) if paired else (tr, None, None))
    return out


def per_cycle(cycles, period: float):
    """``[(t_ref_start, t_ref_end, phi_start, phi_end, ferr), ...]``.

    Cycle i runs from REF edge i to edge i+1.  ``ferr`` is the fractional FB
    frequency error over the cycle -- ``T / (t_fb,end - t_fb,start) - 1`` -- and
    is ``None`` whenever either phase is, or when the two FB edges are not
    consecutive: with an edge skipped between them the span is not one FB
    period, and FB at 2x REF would otherwise read zero error.
    """
    out = []
    for (t0, p0, k0), (t1, p1, k1) in zip(cycles, cycles[1:]):
        ferr = None
        if p0 is not None and p1 is not None and k1 == k0 + 1:
            span = period + (p1 - p0)
            ferr = period / span - 1.0 if span > 0 else None
        out.append((t0, t1, p0, p1, ferr))
    return out


def cycle_qualifies(cycle, phi_limit: float = PHI_LIMIT_S, ferr_limit: float = FERR_LIMIT) -> bool:
    _, _, p0, p1, ferr = cycle
    if p0 is None or p1 is None or ferr is None:
        return False
    return abs(p0) <= phi_limit and abs(p1) <= phi_limit and abs(ferr) <= ferr_limit


def first_lock_window(cycles, period: float, *, needed: int = LOCK_CYCLES,
                      phi_limit: float = PHI_LIMIT_S, ferr_limit: float = FERR_LIMIT):
    """The earliest run of ``needed`` consecutive qualifying cycles.

    Returns ``(index, window_cycles)`` where ``index`` is the position in
    ``cycles`` of the REF edge the window STARTS on (so the window is edges
    ``index .. index + needed``, ``needed + 1`` samples), or ``None``.
    """
    run = 0
    per = per_cycle(cycles, period)
    for i, cycle in enumerate(per):
        if cycle_qualifies(cycle, phi_limit, ferr_limit):
            run += 1
            if run == needed:
                return i - needed + 1, per[i - needed + 1:i + 1]
        else:
            run = 0
    return None


def clk_edges_per_fb_period(fb_t, clk_t) -> list[int]:
    """CLK rising edges in each FB period: entry k spans FB edges k to k+1."""
    at = [bisect_right(clk_t, t) for t in fb_t]
    return [b - a for a, b in zip(at, at[1:])]


def divider_check(edges, clk_counts, nratio: int):
    """``(clk_per_fb, div_ok)`` over a window of consecutive paired edges.

    ``div_ok`` is 1 only when EVERY FB period of the window holds exactly
    ``nratio`` CLK edges, so 3 and 5 do not average to a pass.  Both are
    ``None`` when the window or the CLK evidence is incomplete.
    """
    first, last = edges[0][2], edges[-1][2]
    if clk_counts is None or first is None or last is None:
        return None, None
    counts = clk_counts[first:last]
    if last - first != len(edges) - 1 or len(counts) != len(edges) - 1:
        return None, None
    return sum(counts) / len(counts), 1.0 if all(c == nratio for c in counts) else 0.0


# ------------------------------------------------------- per-point verdict --

def grade(cycles, period: float, *, t_release: float, t_end: float,
          needed: int = LOCK_CYCLES, time_limit: float = LOCK_TIME_LIMIT_S,
          phi_limit: float = PHI_LIMIT_S, ferr_limit: float = FERR_LIMIT,
          clk_counts=None, nratio: int = 4):
    """The lock half of the verdict from the paired cycles, and the divider
    evidence (``clk_per_fb``, ``div_ok``) over the window it was read from.

    ``lock_pass`` is ``None`` -- not a result -- unless the trace covers the
    whole bound (a window starting just before ``time_limit`` through its
    ``needed`` cycles), so a short trace, whatever it shows, never reads as a
    lock verdict in either direction. The first window's phase and frequency
    are still reported when one is found.
    """
    out = {
        "lock_pass": None, "lock_time_s": None, "phi_win_mean_ns": None,
        "ferr_win_max_ppm": None, "clk_per_fb": None, "div_ok": None,
    }
    # Only a trace that covers the whole bound -- a window starting just
    # before the limit through its 20 cycles -- may carry a lock verdict.
    full = t_end - t_release >= time_limit + needed * period
    found = first_lock_window(cycles, period, needed=needed, phi_limit=phi_limit,
                              ferr_limit=ferr_limit)
    if found is not None:
        start, window = found
        lock_time = cycles[start][0] - t_release
        out["lock_time_s"] = lock_time
        if full:
            out["lock_pass"] = 1.0 if lock_time < time_limit else 0.0
        phis = [c[2] for c in window] + [window[-1][3]]
        out["phi_win_mean_ns"] = sum(phis) / len(phis) * 1e9
        out["ferr_win_max_ppm"] = max(abs(c[4]) for c in window) * 1e6
        out["clk_per_fb"], out["div_ok"] = divider_check(
            cycles[start:start + needed + 1], clk_counts, nratio)
    elif full:
        out["lock_pass"] = 0.0
    return out


def late_window(cycles, period: float, needed: int = LOCK_CYCLES, *,
                clk_counts=None, nratio: int = 4, drift_limit: float = DRIFT_LIMIT_S):
    """The last ``needed`` cycles: phase, drift, frequency error, and settling.

    The three quantities are ``None`` when any phase in the window is missing
    or an FB edge is skipped: a mean over the survivors would hide it.
    ``late_settled`` is 1 only when every one of these cycles meets the Lock
    criterion, the phase moves no more than ``drift_limit`` from the first edge
    to the last, and every FB period holds ``nratio`` CLK edges.  Row 9 grades
    the FIRST window, so a loop that locked and then left is caught only here.
    """
    out = {"phi_late_ns": None, "phi_late_drift_ns": None, "ferr_late_ppm": None,
           "late_settled": 0.0}
    if len(cycles) < needed + 1:
        return out
    tail = cycles[-(needed + 1):]
    if any(p is None for _, p, _ in tail) or tail[-1][2] - tail[0][2] != needed:
        return out
    phis = [p for _, p, _ in tail]
    t0, p0, _ = tail[0]
    t1, p1, _ = tail[-1]
    out["phi_late_ns"] = sum(phis) / len(phis) * 1e9
    out["phi_late_drift_ns"] = (p1 - p0) * 1e9
    span = (t1 + p1) - (t0 + p0)
    out["ferr_late_ppm"] = (needed * period / span - 1.0) * 1e6 if span > 0 else None
    if (all(cycle_qualifies(c) for c in per_cycle(tail, period))
            and abs(p1 - p0) <= drift_limit
            and divider_check(tail, clk_counts, nratio)[1] == 1.0):
        out["late_settled"] = 1.0
    return out


def dn_guard_code(dn_lvl, vdd: float, locked):
    """PASS / FAIL / SUSPECT / None, exactly as sim/lock-time's derive.py."""
    if dn_lvl is None:
        return None
    if dn_lvl >= ACC_DN_FRAC * vdd:
        return DN_PASS
    return DN_FAIL if locked == 1.0 else DN_SUSPECT


def verdict_code(*, trace_valid, stim_ok, lock_pass, dn_guard, div_ok) -> float:
    if not trace_valid or not stim_ok or lock_pass is None or dn_guard is None:
        return 0.0
    if lock_pass == 1.0 and div_ok != 1.0:
        return 0.0  # the frequency half was never established for CLK
    if dn_guard < DN_PASS:
        return 1.0 if lock_pass == 1.0 else 2.0
    return 4.0 if lock_pass == 1.0 else 3.0


_LEVEL_EXPR = re.compile(r"^[0-9.*+\-/ ()]*vdd_val[0-9.*+\-/ ()]*$|^[0-9.eE+\-]+$")


def level(literal, vdd: float) -> float:
    """A manifest level (``'vdd_val'``, ``'0.8*vdd_val'``, ``'0'``) in volts."""
    text = str(literal).strip()
    if not _LEVEL_EXPR.match(text):
        raise ValueError(f"not a level expression: {literal!r}")
    return float(eval(text, {"__builtins__": {}}, {"vdd_val": vdd}))  # noqa: S307 - the manifest's own literal


def stimulus_ok(measurements, params, vdd: float):
    """``(stim_ok, duty_meas)``: the waveform the DUT saw against the guards."""
    slew = measurements.get("slew_ref")
    thigh = measurements.get("thigh_ref")
    vhi, vlo = measurements.get("vhi_meas"), measurements.get("vlo_meas")
    if slew is None or thigh is None or vhi is None or vlo is None:
        return 0.0, None
    period = seconds(params["period"])
    duty = thigh / period
    want_hi = level(params["vhi"], vdd)
    want_lo = level(params["vlo"], vdd)
    span = want_hi - want_lo
    ok = (slew <= SLEW_GUARD_S and DUTY_GUARD[0] <= duty <= DUTY_GUARD[1]
          and abs(vhi - want_hi) <= LEVEL_GUARD_FRAC * span
          and abs(vlo - want_lo) <= LEVEL_GUARD_FRAC * span)
    return (1.0 if ok else 0.0), duty


# ----------------------------------------------------------- the harness --

_cache: dict = {}


def _reduce_point(point):
    try:
        raw = point.raw(TRACE)
    except DerivedError:  # a failed point the harness hands the tables has no raw file
        return None
    if not raw.exists():
        return None
    p = point.params
    period = 1.0 / seconds(p["fref"])
    nratio = int(seconds(p["nratio"]))
    tstop, tmax = seconds(p["tstop"]), seconds(p["tmax"])
    t_release = seconds(p["t_force"]) + 10 * tmax
    stat = raw.path.stat()
    signature = (raw.path, stat.st_size, stat.st_mtime_ns)
    cached = _cache.get(point.corner_id)
    if cached is not None and cached[0] == signature:
        return cached[1]
    t, ref, fb, clk, stats = parse_trace(raw.path, tstop=tstop, tmax=tmax)
    cycles, clk_counts = [], None
    if t is not None:
        vth = point.vdd / 2.0
        ref_t = rising_crossings(t, ref, vth)
        stats["reason"] = ref_edge_defect(ref_t, period, tmid=seconds(p["tmid"]), tstop=tstop)
        if stats["reason"] is None:
            fb_t = rising_crossings(t, fb, vth)
            cycles = pair_cycles(ref_t, fb_t, period / 2.0)
            clk_counts = clk_edges_per_fb_period(fb_t, rising_crossings(t, clk, vth))
    result = {"stats": stats, "reason": stats["reason"], "cycles": cycles,
              "clk_counts": clk_counts, "nratio": nratio, "period": period,
              "t_release": t_release, "tstop": tstop}
    _cache[point.corner_id] = (signature, result)
    return result


def derive_point(point) -> dict:
    out = {}
    stim_ok, duty = stimulus_ok(point.measurements, point.params, point.vdd)
    out["stim_ok"] = stim_ok
    reduced = _reduce_point(point)
    if reduced is not None and reduced["stats"].get("dt_int_max") is not None:
        out["dt_int_mean"] = reduced["stats"]["dt_int_mean"] * 1e12
        out["dt_int_max"] = reduced["stats"]["dt_int_max"] * 1e12
    if reduced is None or reduced["reason"] is not None:
        out["trace_valid"] = 0.0
    else:
        out["trace_valid"] = 1.0
        cycles = reduced["cycles"]
        out["n_ref_cycles"] = len(cycles)
        divider = {"clk_counts": reduced["clk_counts"], "nratio": reduced["nratio"]}
        out.update(grade(cycles, reduced["period"], t_release=reduced["t_release"],
                         t_end=reduced["tstop"], **divider))
        out.update(late_window(cycles, reduced["period"], **divider))
        out["n_fb_periods"] = len(reduced["clk_counts"])
        out["n_clk_edges"] = sum(reduced["clk_counts"])
    for name in ("tclk200_a", "tfb20_a"):
        value = point.get(name)
        if value is not None and value > 0:
            count = 200 if name == "tclk200_a" else 20
            out["clk_late_mhz" if name == "tclk200_a" else "fb_late_mhz"] = count / value / 1e6
    out["dn_guard"] = dn_guard_code(point.get("dn_lvl"), point.vdd, out.get("lock_pass"))
    out["verdict_code"] = verdict_code(
        trace_valid=out.get("trace_valid") == 1.0, stim_ok=stim_ok == 1.0,
        lock_pass=out.get("lock_pass"), dn_guard=out["dn_guard"], div_ok=out.get("div_ok"))
    return out


def _points(run):
    return sorted(run.points, key=lambda q: (q.corner, q.temp_c, q.vdd, q.axes.get("w", "")))


def _fmt(value, pattern="%.6g"):
    return "" if value is None else pattern % value


def _window_rows(reduced, point, which, count=LOCK_CYCLES + 1):
    if reduced is None or reduced["reason"] is not None:
        return []
    cycles = reduced["cycles"]
    if which == "late":
        edges = list(range(len(cycles) - count, len(cycles)))
    else:
        found = first_lock_window(cycles, reduced["period"])
        if found is None:
            return []
        start = found[0]
        edges = list(range(start, start + count))
    per = per_cycle(cycles, reduced["period"])
    rows = []
    for k in edges:
        t_ref, phi, _ = cycles[k]
        ferr = per[k - 1][4] if k >= 1 and k - 1 < len(per) else None
        rows.append((point.corner_id, which, k, _fmt(t_ref * 1e6, "%.4f"),
                     _fmt(phi * 1e9 if phi is not None else None, "%.4f"),
                     _fmt(ferr * 1e6 if ferr is not None else None, "%.1f")))
    return rows


def lock_by_point(run) -> DerivedTable:
    columns = ("corner_id", "process", "temp_c", "vdd_v", "w", "op", "verdict",
               "lock_time_us", "phi_win_mean_ns", "ferr_win_max_ppm", "phi_late_ns",
               "phi_late_drift_ns", "ferr_late_ppm", "late_settled", "clk_late_mhz",
               "fb_late_mhz", "clk_per_fb", "div_ok",
               "dn_lvl", "dn_guard", "lock_at_end", "vctrl_final", "vctrl_max", "vctrl_min",
               "slew_ref_ns", "duty_meas", "stim_ok", "trace_valid", "n_ref_cycles",
               "dt_int_mean_ps", "dt_int_max_ps", "trace_reason")
    rows = []
    for point in _points(run):
        m = point.measurements
        code = m.get("verdict_code")
        duty = stimulus_ok(m, point.params, point.vdd)[1]
        reduced = _reduce_point(point)
        reason = "no trace file" if reduced is None else reduced["reason"] or ""
        rows.append((
            point.corner_id, point.corner, _fmt(point.temp_c, "%g"), _fmt(point.vdd, "%.2f"),
            point.axes.get("w", ""), point.axes.get("op", ""),
            VERDICT_WORD.get(int(code), "not measured") if code is not None else "not measured",
            _fmt(m["lock_time_s"] * 1e6 if m.get("lock_time_s") is not None else None, "%.4f"),
            _fmt(m.get("phi_win_mean_ns"), "%.4f"), _fmt(m.get("ferr_win_max_ppm"), "%.1f"),
            _fmt(m.get("phi_late_ns"), "%.4f"), _fmt(m.get("phi_late_drift_ns"), "%.4f"),
            _fmt(m.get("ferr_late_ppm"), "%.1f"), _fmt(m.get("late_settled"), "%g"),
            _fmt(m.get("clk_late_mhz"), "%.4f"), _fmt(m.get("fb_late_mhz"), "%.4f"),
            _fmt(m.get("clk_per_fb"), "%.4f"), _fmt(m.get("div_ok"), "%g"), _fmt(m.get("dn_lvl"), "%.3e"),
            _fmt(m.get("dn_guard"), "%g"), _fmt(m.get("lock_at_end"), "%.3f"),
            _fmt(m.get("vctrl_final"), "%.4f"), _fmt(m.get("vctrl_max"), "%.4f"),
            _fmt(m.get("vctrl_min"), "%.4f"),
            _fmt(m.get("slew_ref") * 1e9 if m.get("slew_ref") is not None else None, "%.4f"),
            _fmt(duty, "%.4f"), _fmt(m.get("stim_ok"), "%g"), _fmt(m.get("trace_valid"), "%g"),
            _fmt(m.get("n_ref_cycles"), "%d"), _fmt(m.get("dt_int_mean"), "%.2f"),
            _fmt(m.get("dt_int_max"), "%.2f"), reason,
        ))
    return DerivedTable(
        name="lock_by_point", columns=columns, rows=tuple(rows),
        description="per point: row 9's Lock criterion on the cold-start trace, the late-window "
                    "settled phase and frequency error, and the guards",
        notes=(
            "lock_time_us is measured from t_release = t_force + 10*tmax (the end of the clamp's "
            "release ramp); row 9 requires it below 100. phi_late_ns is the mean signed FB-REF "
            "mid-rail offset over the last 20 REF cycles; phi_late_drift_ns is its end-to-end change "
            "over that window; ferr_late_ppm is 20*T/(t_fb,end - t_fb,start) - 1. late_settled is 1 "
            "when every one of those cycles meets the Lock criterion, |phi_late_drift_ns| <= 0.1 and "
            "the divider ratio holds; the verdict grades the FIRST window, so PASS with "
            "late_settled = 0 is a loop that locked and then left. clk_per_fb is CLK edges per FB "
            "period over the first qualifying window, counted in the trace; div_ok is 1 when every "
            "one of its 20 periods holds exactly N = 4. clk_late_mhz and fb_late_mhz are .measure "
            "cross-checks. trace_reason says why trace_valid is 0. verdict: PASS locked in time with "
            "the detector resolved; FAIL not locked in time with the detector resolved; SUSPECT not "
            "locked and the detector below the DN floor (attribution withheld); REJECTED an apparent "
            "lock below the DN floor; ERROR invalid trace, stimulus outside the guard, missing guard "
            "data, or an apparent lock without div_ok = 1.",
        ),
    )


DRIVES = ("wlevel", "wedge", "wd30", "wd70", "wworst")


def declared_comparisons():
    """The 65 (corner, drive) pairs the manifest's grid promises: every non-ideal
    drive at each of the 13 corners, read from tb.json so a point that never
    completed is still accounted for rather than silently absent."""
    from harness import testbench
    ids = sorted(p.corner_id for p in testbench.load(HERE).declared_grid())
    keys = []
    for pid in ids:
        bundle, rest = pid.split("_", 1)
        temp, rest = rest.split("c_", 1)
        vdd, rest = rest.split("v_", 1)
        w, op = rest.rsplit("_", 1)
        if w != "wideal":
            keys.append((bundle, float(temp), float(vdd), w, op))
    return keys


def drive_shift(run) -> DerivedTable:
    """The 65 drive/control comparisons: 13 corners x 5 non-ideal drives."""
    columns = ("process", "temp_c", "vdd_v", "w", "op", "control_verdict", "drive_verdict",
               "status", "phi_control_ns", "phi_drive_ns", "shift_ns")
    by = {}
    for point in list(run.points) + list(run.failed_points):
        by[(point.corner, point.temp_c, point.vdd, point.axes.get("w", ""))] = point
    rows = []
    for bundle, temp, vdd, w, op in declared_comparisons():
        control = by.get((bundle, temp, vdd, "wideal"))
        drive = by.get((bundle, temp, vdd, w))
        cv = control.measurements.get("verdict_code") if control is not None else None
        dv = drive.measurements.get("verdict_code") if drive is not None else None
        cp = control.measurements.get("phi_late_ns") if control is not None else None
        dp = drive.measurements.get("phi_late_ns") if drive is not None else None
        settled = all(q is not None and q.measurements.get("late_settled") == 1.0
                      for q in (control, drive))
        word = lambda c: VERDICT_WORD.get(int(c), "absent") if c is not None else "absent"  # noqa: E731
        if cv is None or cv == 0.0 or dv is None or dv == 0.0:
            status = "missing-evidence"
        elif cv == 2.0 or dv == 2.0:
            status = "suspect"
        elif cv == 1.0:
            status = "control-rejected"
        elif cv == 3.0:
            status = "control-failed"
        elif dv == 1.0:
            status = "drive-rejected"
        elif dv == 3.0:
            status = "drive-miss"
        elif not settled or cp is None or dp is None:
            status = "unsettled"
        else:
            status = "settled"
        rows.append((
            bundle, _fmt(temp, "%g"), _fmt(vdd, "%.2f"), w, op, word(cv), word(dv), status,
            _fmt(cp, "%.4f"), _fmt(dp, "%.4f"),
            _fmt(dp - cp, "%.4f") if status == "settled" else "",
        ))
    return DerivedTable(
        name="drive_shift", columns=columns, rows=tuple(rows),
        description="65 drive/control comparisons: the signed change in settled REF-to-FB timing "
                    "against the ideal drive at the same corner, or why it is unavailable",
        notes=(
            "shift_ns = phi_late_ns(drive) - phi_late_ns(wideal) at the same corner. FB is CLK "
            "retimed by the divider and its output flop, a path whose delay does not depend on how "
            "REF is driven, so the REF-to-CLK timing change equals this REF-to-FB change. Reported "
            "only for a settled, locked pair. control-failed: the ideal drive did not lock, so the "
            "corner has no reference phase; control-rejected / drive-rejected: an apparent lock "
            "whose DN guard fell below the floor; drive-miss: the control locked and this drive "
            "did not; suspect: a DN guard below the floor withholds attribution on one side; "
            "unsettled: both locked, but on one side late_settled is not 1 -- the last 20 cycles do "
            "not all meet the Lock criterion, or the phase still drifts by more than 0.1 ns across "
            "them; "
            "missing-evidence: a point that did not complete or did not measure. The row set is "
            "the manifest's own 13 x 5, so an absent point is listed, never dropped. The open-loop "
            "REF-to-UP shift of record 20261221-053627-de47ed5 is a different quantity and is not "
            "joined into this table.",
        ),
    )


def phase_windows(run) -> DerivedTable:
    columns = ("corner_id", "window", "k", "t_ref_us", "phi_ns", "ferr_ppm")
    rows = []
    for point in _points(run):
        reduced = _reduce_point(point)
        for which in ("lock", "late"):
            rows.extend(_window_rows(reduced, point, which))
    return DerivedTable(
        name="phase_windows", columns=columns, rows=tuple(rows),
        description="the per-cycle phase and frequency error of the first qualifying window "
                    "('lock') and of the last 20 REF cycles ('late'), per point",
        notes=("k indexes REF rising VDD/2 crossings from t = 0; t_ref_us is that crossing; "
               "phi_ns is the signed FB-minus-REF offset (nearest-edge pairing, dropped beyond "
               "half a period); ferr_ppm is T/(t_fb,k - t_fb,k-1) - 1 for the cycle ending at k."),
    )


def derive_tables(run):
    tables = [lock_by_point(run), drive_shift(run), phase_windows(run)]
    codes = [p.measurements.get("verdict_code") for p in run.points]
    if run.failed_points or any(c is None or c == 0.0 or c == 2.0 for c in codes):
        verdict = "incomplete"
    elif any(c in (1.0, 3.0) for c in codes):
        verdict = "fail"
    else:
        verdict = "pass"
    tables[0] = replace(tables[0], verdict=verdict)
    return tables
