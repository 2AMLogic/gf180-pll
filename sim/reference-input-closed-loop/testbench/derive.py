"""reference-input-closed-loop's reduction: row 9's Lock criterion on a trace.

The deck writes ``v(ref)``, ``v(fb)`` (the two PFD inputs) and ``v(clk)`` at
every internal timestep of a 101 us cold start.  Everything the record carries
about lock is reduced from that trace here, in steps that are each a pure
function, so the regression tests can hand them a synthetic trace:

``parse_trace``      one pass over ``wrdata``'s (t, ref, t, fb, t, clk) rows.
                     Rejects, as an INVALID TRACE rather than a number: a
                     malformed row, a non-finite value, mismatched timestamps,
                     non-monotone time, a trace that does not span 0 .. ``tstop``, or an
                     internal step above the 100 ps ceiling (sim/README.md).
                     The only slack on the ceiling is the rounding of the two
                     printed timestamps.  Both manifests set ``numdgt=16``
                     before ``wrdata``: 17 significant digits return every
                     double exactly, so printing adds no error to a span.
``ref_edge_defect``  the reference is an ideal source, so every REF crossing
                     must sit at ``tmid + k*T``, to the precision of the
                     printed trace, and none may be missing at either end or in
                     between; a defect invalidates the trace.
``pair_cycles``      each REF rising VDD/2 crossing takes the NEAREST FB rising
                     VDD/2 crossing; |phi| >= T/2 is dropped, not folded, and
                     that cycle carries no phase.  FB is CLK retimed by the
                     divider's output flop, so the last CLK rising crossing at
                     or before that FB edge is the one that launched it: the
                     CORRESPONDING CLK edge, kept beside the phase.
``per_cycle``         ``ferr_i = T / (t_clk,i - t_clk,i-1) - 1``, the fractional
                     CLK frequency error of cycle i, from the two corresponding
                     CLK edges' own timestamps -- N CLK periods.  Neither REF's
                     placement nor the flop's clock-to-Q delay enters it.
                     ``None`` for missing pairs, non-consecutive FB edges or
                     a count other than N CLK periods.
``first_lock_window`` the earliest j with cycles j .. j+19 ALL qualifying --
                     every phase sample inside 1 ns and every cycle's
                     frequency inside 1000 ppm.  A missing pair is a
                     non-qualifying cycle, never a skip.
``divider_check``    exactly N CLK edges in EVERY FB period of that window.
                     The span above is N CLK periods only under that premise,
                     so an apparent lock without it is an ERROR, not a PASS.
``late_window``      the last 20 cycles' FB-REF phase and CLK-REF offset, and
                     whether they are SETTLED: every cycle still meets the Lock
                     criterion and neither moves more than ``DRIFT_LIMIT_S``
                     end to end.  The drive comparison is of the CLK offset.

Limits are compared with an allowance for floating-point arithmetic only
(``rounding``, under a femtosecond): an edge exactly on an inclusive limit
qualifies however the subtraction rounds, and nothing else is let through.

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
from typing import NamedTuple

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
#: spec/pll.md, Reference input: the limits every drive must meet.
EDGE_MAX_S = 5e-9
DUTY_RANGE = (0.30, 0.70)
VIL_MAX_FRAC, VIH_MIN_FRAC = 0.2, 0.8
#: Numeric rounding of the stimulus measures, and nothing more.  ``.measure``
#: values carry six significant digits -- half a digit is 50 fs at 12-28 ns and
#: 5 uV at 3.63 V -- and ngspice places a source corner to within 5e-5 of the
#: timestep ceiling, 5 fs at each end.
STIM_TIME_TOL_S = 0.1e-12
STIM_LEVEL_TOL_V = 1e-5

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
    """The weight of the last printed digit of ``'1.0000000000e-04'`` [s].

    Zero is the run's origin and is exact: ``0.0000000000e+00`` has no rounding
    to allow for, where its exponent would claim 100 ps of it.
    """
    if float(token) == 0.0:
        return 0.0
    mantissa, _, exponent = token.lower().partition("e")
    return 10.0 ** (int(exponent or 0) - len(mantissa.partition(".")[2]))


def rounding(t: float) -> float:
    """What floating-point arithmetic can put on a difference of two crossings
    near time ``t`` [s]: each is two stored timestamps and an interpolation.
    Under 1e-18 s at 101 us."""
    return 16 * sys.float_info.epsilon * abs(t)


def parse_trace(path: Path, *, tstop: float, tmax: float, tstart: float = 0.0):
    """One pass over the wrdata file -> ``(t, ref, fb, clk, stats)``.

    ``stats`` carries ``dt_int_max``, ``dt_int_mean``, ``n_rows``, ``t_digit``
    (the coarsest last printed digit of any timestamp) and, when the trace is
    rejected, ``reason``.  A rejected trace comes back with its four
    arrays ``None`` and the stats populated, so the record can say WHY.
    """
    reject = lambda reason: (None, None, None, None, {**stats, "reason": reason})  # noqa: E731
    t_out, ref_out, fb_out, clk_out = [], [], [], []
    stats = {"dt_int_max": None, "dt_int_mean": None, "n_rows": 0, "t_digit": 0.0,
             "reason": None}
    prev_t = prev_token = None
    over = None  # the first step above the ceiling: (line, step)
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
            if len(values) != 6:
                return reject(f"line {lineno} has {len(values)} columns, expected 6")
            t, ref, t_fb, fb, t_clk, clk = values
            # wrdata repeats the same time scale for every vector in this plot.
            if t_fb != t or t_clk != t:
                return reject(f"line {lineno} REF, FB and CLK timestamps differ")
            if prev_t is not None:
                if not t > prev_t:
                    return reject(f"line {lineno} time not increasing")
                if over is None and t - prev_t > tmax:
                    # Each printed timestamp is off by at most half its last digit.
                    step_slack = 0.5 * (timestamp_ulp(prev_token) + timestamp_ulp(parts[0]))
                    if t - prev_t > tmax + step_slack + 4 * sys.float_info.epsilon * t:
                        over = (lineno, t - prev_t)
            stats["n_rows"] += 1
            t_out.append(t)
            ref_out.append(ref)
            fb_out.append(fb)
            clk_out.append(clk)
            prev_t, prev_token = t, parts[0]
    if not t_out:
        return reject("empty trace")
    # Time only grows, so the last timestamp has the coarsest last digit.
    stats["t_digit"] = timestamp_ulp(prev_token)
    steps = [b - a for a, b in zip(t_out, t_out[1:])]
    stats["dt_int_max"] = max(steps) if steps else 0.0
    stats["dt_int_mean"] = (t_out[-1] - t_out[0]) / (len(t_out) - 1) if len(t_out) > 1 else 0.0
    if t_out[0] != tstart:
        return reject(f"trace starts at {t_out[0]:.3g} s, not {tstart:.3g} s")
    # Only the printed endpoint is rounded. Even a partial step can hide a lost row.
    if abs(t_out[-1] - tstop) > 0.5 * stats["t_digit"] + rounding(tstop):
        return reject(f"trace ends at {prev_token} s, expected tstop {tstop:.12g} s")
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


def ref_edge_defect(ref_t, period: float, *, tmid: float, tstop: float, tol: float):
    """Why the REF crossings are not ``tmid + k*period`` over the run, or ``None``.

    The reference is an ideal source, so a hole in its edges -- at either end
    or in between -- or an edge off its instant is a defect of the trace and
    not a loop result; no lock time may be read across one.  ``tol`` is the
    trace's own precision, the last printed digit of its timestamps: every
    drive's ramp is straight through VDD/2 for longer than one internal step
    either side, so the interpolated crossing is exact but for that rounding.
    An edge due within ``tol`` of ``tstop`` may or may not have crossed, so it is
    allowed and not required.
    """
    tol += rounding(tstop)
    required = floor((tstop - tol - tmid) / period) + 1
    allowed = floor((tstop + tol - tmid) / period) + 1
    if not max(required, 1) <= len(ref_t) <= allowed:
        return f"{len(ref_t)} REF edges where the source has {required}"
    for k, tr in enumerate(ref_t):
        if abs(tr - (tmid + k * period)) > tol:
            return f"REF edge {k} at {tr:.12g} s is missing or off-period"
    return None


# -------------------------------------------------------------- the cycles --

class Edge(NamedTuple):
    """One REF rising crossing and what it pairs with; ``None`` = no pair."""

    t_ref: float
    phi: float | None = None      #: FB - REF at the PFD inputs [s]
    k_fb: int | None = None       #: index of that FB crossing
    t_clk: float | None = None    #: the CLK crossing that launched it
    k_clk: int | None = None      #: index of that CLK crossing

    @property
    def clk_offset(self):
        """CLK - REF [s], signed: where the output sits against the reference."""
        return None if self.t_clk is None else self.t_clk - self.t_ref


class Cycle(NamedTuple):
    """A REF cycle, edge to edge; ``ferr`` is CLK's fractional frequency error."""

    start: Edge
    end: Edge
    ferr: float | None


def pair_cycles(ref_t, fb_t, clk_t, half_period: float) -> list[Edge]:
    """One ``Edge`` per REF crossing: the nearest FB crossing, and the CLK
    crossing that launched it.

    A pair half a reference period or more apart is dropped rather than
    folded, and that REF edge carries no phase and no CLK edge.  The cursor over
    ``fb_t`` is monotone, so a REF edge never pairs with an FB edge an earlier
    one took.  The CLK edge is the last at or before the FB edge, the only one
    the divider's output flop can have launched it from.
    """
    out = []
    j = 0
    for tr in ref_t:
        while j + 1 < len(fb_t) and (fb_t[j + 1] - tr) ** 2 < (fb_t[j] - tr) ** 2:
            j += 1
        phi = fb_t[j] - tr if fb_t else None
        if phi is None or abs(phi) >= half_period - rounding(tr):
            out.append(Edge(tr))
            continue
        c = bisect_right(clk_t, fb_t[j] + rounding(fb_t[j])) - 1
        out.append(Edge(tr, phi, j, *((clk_t[c], c) if c >= 0 else (None, None))))
    return out


def _span_error(a: Edge, b: Edge, period: float) -> float | None:
    """Compare the launching CLK span to T for two consecutive FB edges.

    This timing test can identify an apparent lock even at a wrong divider
    ratio. Only an N-period span measures CLK's fractional frequency error.
    Using FB's span would include changes in the flop's clock-to-Q delay,
    where 40 ps alone accounts for the whole 1000 ppm.
    """
    if a.t_clk is None or b.t_clk is None or b.k_fb != a.k_fb + 1:
        return None
    span = b.t_clk - a.t_clk
    return period / span - 1.0 if span > 0 else None


def per_cycle(edges, period: float, *, nratio: int = 4) -> list[Cycle]:
    """One cycle per REF interval, with a frequency only for N CLK periods."""
    out = []
    for a, b in zip(edges, edges[1:]):
        counted = a.k_clk is not None and b.k_clk is not None and b.k_clk - a.k_clk == nratio
        out.append(Cycle(a, b, _span_error(a, b, period) if counted else None))
    return out


def cycle_qualifies(cycle, phi_limit: float = PHI_LIMIT_S, ferr_limit: float = FERR_LIMIT) -> bool:
    a, b, ferr = cycle
    if a.phi is None or b.phi is None or ferr is None:
        return False
    slack = rounding(b.t_ref)
    return (abs(a.phi) <= phi_limit + slack and abs(b.phi) <= phi_limit + slack
            and abs(ferr) <= ferr_limit + slack / (b.t_ref - a.t_ref))


def first_lock_window(cycles, period: float, *, needed: int = LOCK_CYCLES, nratio: int = 4,
                      phi_limit: float = PHI_LIMIT_S, ferr_limit: float = FERR_LIMIT):
    """The earliest run of ``needed`` cycles meeting the phase and timing limits.

    Returns ``(index, window_cycles)`` where ``index`` is the position in
    ``cycles`` of the REF edge the window STARTS on (so the window is edges
    ``index .. index + needed``, ``needed + 1`` samples), or ``None``.
    """
    run = 0
    # Find the first candidate before checking the divider. Skipping a bad
    # count here could turn an ERROR into a later PASS or an apparent miss.
    for i, (a, b) in enumerate(zip(cycles, cycles[1:])):
        if cycle_qualifies((a, b, _span_error(a, b, period)), phi_limit, ferr_limit):
            run += 1
            if run == needed:
                start = i - needed + 1
                return start, per_cycle(cycles[start:i + 2], period, nratio=nratio)
        else:
            run = 0
    return None


def divider_check(edges, nratio: int):
    """``(clk_per_fb, div_ok)`` over a window of consecutive paired edges.

    ``div_ok`` is 1 only when EVERY FB period of the window holds exactly
    ``nratio`` CLK edges, so 3 and 5 do not average to a pass.  Both are
    ``None`` when an edge has no CLK evidence or an FB edge was skipped.
    """
    if any(e.k_clk is None for e in edges) or edges[-1].k_fb - edges[0].k_fb != len(edges) - 1:
        return None, None
    counts = [b.k_clk - a.k_clk for a, b in zip(edges, edges[1:])]
    return sum(counts) / len(counts), 1.0 if all(c == nratio for c in counts) else 0.0


# ------------------------------------------------------- per-point verdict --

def grade(cycles, period: float, *, t_release: float, t_end: float,
          needed: int = LOCK_CYCLES, time_limit: float = LOCK_TIME_LIMIT_S,
          phi_limit: float = PHI_LIMIT_S, ferr_limit: float = FERR_LIMIT,
          nratio: int = 4):
    """The lock half of the verdict from the paired cycles, and the divider
    evidence (``clk_per_fb``, ``div_ok``) over the window it was read from.

    ``lock_pass`` is ``None`` -- not a result -- unless the trace covers the
    whole bound (a window starting just before ``time_limit`` through its
    ``needed`` cycles), so a short trace, whatever it shows, never reads as a
    lock verdict in either direction. A first window still provides phase,
    and frequency if the divider count holds. A trace whose FB edges have
    no CLK edge at all lacks the evidence to establish a miss.
    """
    out = {
        "lock_pass": None, "lock_time_s": None, "phi_win_mean_ns": None,
        "ferr_win_max_ppm": None, "clk_per_fb": None, "div_ok": None,
    }
    # Only a trace that covers the whole bound -- a window starting just
    # before the limit through its 20 cycles -- may carry a lock verdict.
    full = t_end - t_release >= time_limit + needed * period
    found = first_lock_window(cycles, period, needed=needed, nratio=nratio, phi_limit=phi_limit,
                              ferr_limit=ferr_limit)
    if found is not None:
        start, window = found
        lock_time = cycles[start].t_ref - t_release
        out["lock_time_s"] = lock_time
        if full:
            # Strict: a start ON the bound fails however the subtraction rounds.
            below = lock_time < time_limit - rounding(cycles[start].t_ref)
            out["lock_pass"] = 1.0 if below else 0.0
        phis = [e.phi for e in cycles[start:start + needed + 1]]
        out["phi_win_mean_ns"] = sum(phis) / len(phis) * 1e9
        out["clk_per_fb"], out["div_ok"] = divider_check(
            cycles[start:start + needed + 1], nratio)
        if out["div_ok"] == 1.0:
            out["ferr_win_max_ppm"] = max(abs(c.ferr) for c in window) * 1e6
    elif full and (any(e.k_clk is not None for e in cycles) or all(e.phi is None for e in cycles)):
        out["lock_pass"] = 0.0
    return out


def late_window(cycles, period: float, needed: int = LOCK_CYCLES, *, nratio: int = 4,
                drift_limit: float = DRIFT_LIMIT_S):
    """The last ``needed`` cycles: phase, CLK offset, drifts, frequency, settling.

    ``phi_late_*`` is FB - REF, what the detector holds; ``clk_late_*`` is
    CLK - REF, where the output sits.  They differ by the output flop's
    clock-to-Q delay, which is measured here and assumed nowhere.  Every
    quantity is ``None`` when any edge in the window is unpaired or an FB edge
    is skipped: a mean over the survivors would hide it.
    ``late_settled`` is 1 only when every one of these cycles meets the Lock
    criterion, neither offset moves more than ``drift_limit`` from the first
    edge to the last, and every FB period holds ``nratio`` CLK edges.  Row 9
    grades the FIRST window, so a loop that locked and then left is caught only
    here.
    """
    out = {"phi_late_ns": None, "phi_late_drift_ns": None, "clk_late_ns": None,
           "clk_late_drift_ns": None, "ferr_late_ppm": None, "ferr_late_range_ppm": None,
           "late_settled": 0.0}
    tail = cycles[-(needed + 1):]
    if len(tail) < needed + 1 or any(e.phi is None for e in tail):
        return out
    first, last = tail[0], tail[-1]
    if last.k_fb - first.k_fb != needed:
        return out
    out["phi_late_ns"] = sum(e.phi for e in tail) / len(tail) * 1e9
    out["phi_late_drift_ns"] = (last.phi - first.phi) * 1e9
    if any(e.t_clk is None for e in tail):
        return out
    out["clk_late_ns"] = sum(e.clk_offset for e in tail) / len(tail) * 1e9
    out["clk_late_drift_ns"] = (last.clk_offset - first.clk_offset) * 1e9
    late_cycles = per_cycle(tail, period, nratio=nratio)
    if any(c.ferr is None for c in late_cycles):
        return out
    span = last.t_clk - first.t_clk
    out["ferr_late_ppm"] = (needed * period / span - 1.0) * 1e6
    # Report scatter even if excursions prevent settling. The pilot uses
    # this diagnostic alongside the unchanged per-cycle limit.
    errors = [c.ferr for c in late_cycles]
    out["ferr_late_range_ppm"] = (max(errors) - min(errors)) * 1e6
    still = drift_limit + rounding(last.t_ref)
    if (all(cycle_qualifies(c) for c in late_cycles)
            and abs(last.phi - first.phi) <= still
            and abs(last.clk_offset - first.clk_offset) <= still):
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
    """``(stim_ok, duty_meas)``: the waveform the DUT saw, against the contract
    AND against the drive this point is labelled with.

    Both are needed.  The contract alone would pass a mislabelled legal drive,
    and the label alone would pass whatever the manifest asked for.  The six
    drives sit ON the contract's limits by design, so each comparison allows the
    rounding of a printed measure and nothing else.
    """
    names = ("slew_ref", "slew_ref_fall", "thigh_ref", "vhi_meas", "vlo_meas")
    rise, fall, thigh, vhi, vlo = (measurements.get(name) for name in names)
    if None in (rise, fall, thigh, vhi, vlo):
        return 0.0, None
    period = seconds(params["period"])
    near = lambda got, want, tol: abs(got - want) <= tol  # noqa: E731
    legal = (max(rise, fall) <= EDGE_MAX_S + STIM_TIME_TOL_S
             and DUTY_RANGE[0] * period - STIM_TIME_TOL_S <= thigh
             <= DUTY_RANGE[1] * period + STIM_TIME_TOL_S
             and vhi >= VIH_MIN_FRAC * vdd - STIM_LEVEL_TOL_V
             and vlo <= VIL_MAX_FRAC * vdd + STIM_LEVEL_TOL_V)
    edge = 0.8 * seconds(params["trf"])  # 10-90 % of a linear ramp
    selected = (near(rise, edge, STIM_TIME_TOL_S) and near(fall, edge, STIM_TIME_TOL_S)
                and near(thigh, seconds(params["duty"]) * period, STIM_TIME_TOL_S)
                and near(vhi, level(params["vhi"], vdd), STIM_LEVEL_TOL_V)
                and near(vlo, level(params["vlo"], vdd), STIM_LEVEL_TOL_V))
    return (1.0 if legal and selected else 0.0), thigh / period


# ----------------------------------------------------------- the harness --

_cache: dict = {}


def _point_key(point):
    """Exact grid coordinates. The display id rounds the supply to 0.01 V."""
    # PvtPoint holds a Corner, PointView holds the corner's name.
    process = point.corner if isinstance(point.corner, str) else point.corner.name
    return process, point.temp_c, point.vdd, point.axes.get("w"), point.axes.get("op")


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
    key = _point_key(point)
    cached = _cache.get(key)
    if cached is not None and cached[0] == signature:
        return cached[1]
    t, ref, fb, clk, stats = parse_trace(raw.path, tstop=tstop, tmax=tmax)
    cycles, n_fb, n_clk = [], 0, 0
    if t is not None:
        vth = point.vdd / 2.0
        ref_t = rising_crossings(t, ref, vth)
        stats["reason"] = ref_edge_defect(ref_t, period, tmid=seconds(p["tmid"]), tstop=tstop,
                                          tol=stats["t_digit"])
        if stats["reason"] is None:
            fb_t, clk_t = rising_crossings(t, fb, vth), rising_crossings(t, clk, vth)
            cycles = pair_cycles(ref_t, fb_t, clk_t, period / 2.0)
            if fb_t:
                n_fb = len(fb_t) - 1
                n_clk = bisect_right(clk_t, fb_t[-1]) - bisect_right(clk_t, fb_t[0])
    result = {"stats": stats, "reason": stats["reason"], "cycles": cycles,
              "n_fb_periods": n_fb, "n_clk_edges": n_clk, "nratio": nratio, "period": period,
              "t_release": t_release, "tstop": tstop}
    _cache[key] = (signature, result)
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
        nratio = reduced["nratio"]
        out.update(grade(cycles, reduced["period"], t_release=reduced["t_release"],
                         t_end=reduced["tstop"], nratio=nratio))
        out.update(late_window(cycles, reduced["period"], nratio=nratio))
        out["n_fb_periods"] = reduced["n_fb_periods"]
        out["n_clk_edges"] = reduced["n_clk_edges"]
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


def _supply_text(vdd):
    """Preserve the two-decimal rail labels without hiding finer overrides."""
    return f"{vdd:.2f}" if vdd == round(vdd, 2) else str(vdd)


def _window_rows(reduced, point, which):
    if reduced is None or reduced["reason"] is not None:
        return []
    cycles = reduced["cycles"]
    period, nratio = reduced["period"], reduced["nratio"]
    if which == "late":
        start = len(cycles) - LOCK_CYCLES - 1
        if start < 0:
            return []
        window = per_cycle(cycles[start:], period, nratio=nratio)
    else:
        found = first_lock_window(cycles, period, nratio=nratio)
        if found is None:
            return []
        start, window = found
    rows = []
    for i in range(len(window) + 1):
        k = start + i
        edge = cycles[k]
        ferr = window[i - 1].ferr if i else None
        rows.append((point.corner_id, which, k, _fmt(edge.t_ref * 1e6, "%.4f"),
                     _fmt(edge.phi * 1e9 if edge.phi is not None else None, "%.4f"),
                     _fmt(edge.clk_offset * 1e9 if edge.t_clk is not None else None, "%.4f"),
                     _fmt(ferr * 1e6 if ferr is not None else None, "%.1f")))
    return rows


def lock_by_point(run) -> DerivedTable:
    columns = ("corner_id", "process", "temp_c", "vdd_v", "w", "op", "verdict",
               "lock_time_us", "phi_win_mean_ns", "ferr_win_max_ppm", "phi_late_ns",
               "phi_late_drift_ns", "clk_late_ns", "clk_late_drift_ns", "ferr_late_ppm",
               "ferr_late_range_ppm", "late_settled", "clk_late_mhz",
               "fb_late_mhz", "clk_per_fb", "div_ok",
               "dn_lvl", "dn_guard", "lock_at_end", "vctrl_final", "vctrl_max", "vctrl_min",
               "slew_ref_ns", "slew_ref_fall_ns", "duty_meas", "stim_ok", "trace_valid", "n_ref_cycles",
               "dt_int_mean_ps", "dt_int_max_ps", "trace_reason")
    rows = []
    for point in _points(run):
        m = point.measurements
        code = m.get("verdict_code")
        duty = stimulus_ok(m, point.params, point.vdd)[1]
        reduced = _reduce_point(point)
        reason = "no trace file" if reduced is None else reduced["reason"] or ""
        rows.append((
            point.corner_id, point.corner, _fmt(point.temp_c, "%g"), _supply_text(point.vdd),
            point.axes.get("w", ""), point.axes.get("op", ""),
            VERDICT_WORD.get(int(code), "not measured") if code is not None else "not measured",
            _fmt(m["lock_time_s"] * 1e6 if m.get("lock_time_s") is not None else None, "%.4f"),
            _fmt(m.get("phi_win_mean_ns"), "%.4f"), _fmt(m.get("ferr_win_max_ppm"), "%.1f"),
            _fmt(m.get("phi_late_ns"), "%.4f"), _fmt(m.get("phi_late_drift_ns"), "%.4f"),
            _fmt(m.get("clk_late_ns"), "%.4f"), _fmt(m.get("clk_late_drift_ns"), "%.4f"),
            _fmt(m.get("ferr_late_ppm"), "%.1f"), _fmt(m.get("ferr_late_range_ppm"), "%.1f"),
            _fmt(m.get("late_settled"), "%g"),
            _fmt(m.get("clk_late_mhz"), "%.4f"), _fmt(m.get("fb_late_mhz"), "%.4f"),
            _fmt(m.get("clk_per_fb"), "%.4f"), _fmt(m.get("div_ok"), "%g"), _fmt(m.get("dn_lvl"), "%s"),
            _fmt(m.get("dn_guard"), "%g"), _fmt(m.get("lock_at_end"), "%.3f"),
            _fmt(m.get("vctrl_final"), "%.4f"), _fmt(m.get("vctrl_max"), "%.4f"),
            _fmt(m.get("vctrl_min"), "%.4f"),
            *(_fmt(m[name] * 1e9 if m.get(name) is not None else None, "%.4f")
              for name in ("slew_ref", "slew_ref_fall")),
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
            "mid-rail offset over the last 20 REF cycles, clk_late_ns the mean signed CLK-REF offset "
            "over the same cycles (CLK's rising edge is the one that launched each FB edge), and the "
            "two *_drift_ns their end-to-end changes; ferr_*_ppm are CLK's frequency error from those "
            "CLK edges' timestamps, per cycle for ferr_win_max_ppm and over all 20 for ferr_late_ppm. "
            "ferr_late_range_ppm is the maximum minus minimum signed error over those 20 cycles. "
            "A wrong CLK count in any cycle leaves that window's frequency statistics blank. "
            "late_settled is 1 when every one of those cycles meets the Lock criterion, neither drift "
            "exceeds 0.1 in magnitude and "
            "the divider ratio holds; the verdict grades the FIRST window, so PASS with "
            "late_settled = 0 is a loop that locked and then left. clk_per_fb is CLK edges per FB "
            "period over the first qualifying window, counted in the trace; div_ok is 1 when every "
            "one of its 20 periods holds exactly N = 4. clk_late_mhz and fb_late_mhz are .measure "
            "cross-checks. trace_reason says why trace_valid is 0. verdict: PASS locked in time with "
            "the detector resolved; FAIL not locked in time with the detector resolved; SUSPECT not "
            "locked and the detector below the DN floor (attribution withheld); REJECTED an apparent "
            "lock below the DN floor; ERROR invalid trace, a stimulus that breaks the contract or is not "
            "this point's drive, missing guard data, or an apparent lock without div_ok = 1.",
        ),
    )


def declared_points():
    """Index the manifest's grid by coordinates, retaining ids for reporting."""
    from harness import testbench
    return {_point_key(p): p.corner_id for p in testbench.load(HERE).declared_grid()}


def declared_comparisons():
    """The 65 (corner, drive) pairs the manifest's grid promises: every non-ideal
    drive at each of the 13 corners, read from tb.json so a point that never
    completed is still accounted for rather than silently absent."""
    return sorted(key for key in declared_points() if key[3] != "wideal")


def drive_shift(run) -> DerivedTable:
    """The 65 drive/control comparisons: 13 corners x 5 non-ideal drives."""
    columns = ("process", "temp_c", "vdd_v", "w", "op", "control_verdict", "drive_verdict",
               "status", "clk_control_ns", "clk_drive_ns", "shift_ns",
               "phi_control_ns", "phi_drive_ns")
    by = {_point_key(point): point for point in (*run.points, *run.failed_points)}
    rows = []
    for bundle, temp, vdd, w, op in declared_comparisons():
        control = by.get((bundle, temp, vdd, "wideal", op))
        drive = by.get((bundle, temp, vdd, w, op))
        cv = control.measurements.get("verdict_code") if control is not None else None
        dv = drive.measurements.get("verdict_code") if drive is not None else None
        late = lambda q, name: q.measurements.get(name) if q is not None else None  # noqa: E731
        cp, dp = late(control, "clk_late_ns"), late(drive, "clk_late_ns")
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
            bundle, _fmt(temp, "%g"), _supply_text(vdd), w, op, word(cv), word(dv), status,
            _fmt(cp, "%.4f"), _fmt(dp, "%.4f"),
            _fmt(dp - cp, "%.4f") if status == "settled" else "",
            _fmt(late(control, "phi_late_ns"), "%.4f"), _fmt(late(drive, "phi_late_ns"), "%.4f"),
        ))
    return DerivedTable(
        name="drive_shift", columns=columns, rows=tuple(rows),
        description="65 drive/control comparisons: the signed change in settled REF-to-CLK timing "
                    "against the ideal drive at the same corner, or why it is unavailable",
        notes=(
            "shift_ns = clk_late_ns(drive) - clk_late_ns(wideal) at the same corner, each the mean signed "
            "CLK-REF mid-rail offset over the last 20 REF cycles, read from CLK's own edges. Positive "
            "means CLK later against REF. phi_control_ns and phi_drive_ns are the FB-REF phases beside "
            "it: FB is CLK retimed by the divider's output flop, whose clock-to-Q delay is not assumed "
            "equal between drives, so their difference is not the output shift. Reported "
            "only for a settled, locked pair. control-failed: the ideal drive did not lock, so the "
            "corner has no reference phase; control-rejected / drive-rejected: an apparent lock "
            "whose DN guard fell below the floor; drive-miss: the control locked and this drive "
            "did not; suspect: a DN guard below the floor withholds attribution on one side; "
            "unsettled: both locked, but on one side late_settled is not 1 -- the last 20 cycles do "
            "not all meet the Lock criterion, or the phase still drifts by more than 0.1 ns across "
            "them, in FB-REF or in CLK-REF; "
            "missing-evidence: a point that did not complete or did not measure. The row set is "
            "the manifest's own 13 x 5, so an absent point is listed, never dropped. The open-loop "
            "REF-to-UP shift of record 20261221-053627-de47ed5 is a different quantity and is not "
            "joined into this table.",
        ),
    )


def phase_windows(run) -> DerivedTable:
    columns = ("corner_id", "window", "k", "t_ref_us", "phi_ns", "clk_ns", "ferr_ppm")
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
               "phi_ns is the signed FB-minus-REF offset (nearest-edge pairing, dropped at half a "
               "period or more); clk_ns is the signed CLK-minus-REF offset of the CLK edge that "
               "launched that FB edge; ferr_ppm is T/(t_clk,k - t_clk,k-1) - 1 between those CLK "
               "edges, for the cycle ending at k. The first edge starts the window and has no "
               "frequency. Later rows require consecutive FB edges spanning exactly N CLK periods.",),
    )


def campaign_verdict(run):
    """``(verdict, note)`` for the whole campaign, over the DECLARED grid.

    ``pass`` needs every one of the 78 declared operating points. A point the run
    planned and did not deliver makes it ``incomplete``, and so does a run that
    does not say what it planned and is short of the grid. An intentional
    subset -- the pilot, which planned fewer points and delivered them all --
    reads ``fail`` on a measured miss and otherwise carries NO campaign verdict:
    it is neither a pass of the campaign nor a defect of the run.
    """
    declared = declared_points()
    results = {_point_key(p): p for p in run.points}
    done = declared.keys() & results.keys()
    # Planned ids distinguish a subset from an interrupted run. Only an
    # exact match above can complete a point or contribute a verdict.
    planned = set(run.planned_ids)
    missing = declared.keys() - done
    lost = [declared[k] for k in missing if not planned or declared[k] in planned]
    codes = [results[k].measurements.get("verdict_code") for k in done]
    note = f"Coverage: {len(done)} of {len(declared)} declared points completed"
    if len(results) > len(done):
        note += f"; excluded {len(results) - len(done)} off-grid results"
    if lost:
        note += f"; planned and not delivered: {', '.join(sorted(lost))}"
    elif missing and done:
        note += "; an intentional subset, which cannot pass the campaign"
    if not codes or lost or any(_point_key(p) in declared for p in run.failed_points):
        return "incomplete", note + "."
    if any(c not in (1.0, 3.0, 4.0) for c in codes):
        return "incomplete", note + "."
    if any(c in (1.0, 3.0) for c in codes):
        return "fail", note + "."
    return (None if missing else "pass"), note + "."


def derive_tables(run):
    table = lock_by_point(run)
    verdict, note = campaign_verdict(run)
    return [replace(table, verdict=verdict, notes=(*table.notes, note)),
            drive_shift(run), phase_windows(run)]
