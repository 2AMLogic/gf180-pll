"""The steady-state grid's reductions, ported from ``report.sh`` (#828).

Per point, ``derive_point`` produces the quantities ``run.sh``'s summary rows
and ``report.sh``'s ``supply_steady.csv`` computed that no single ``.meas``
can: the mean and spread of the three UP/DN pulse-width-difference probes, the
closed-loop power, the LOCK flag as a fraction of the rail, the output
frequency's relative error against N*f_ref, and how far the static phase moved
across the late window (``|ferr| * (tb - ta)``, the settledness measure #394
added).  Each is left out where a measurement it needs did not fire, which the
harness records as not measured.

Over the whole run, ``derive_tables`` writes the four tables the frozen
records carry, with ``report.sh``'s arithmetic:

``supply_steady``   one row per 100 MHz point, with the per-row verdict judged
                    twice -- at the campaign's criteria as settings.sh declares
                    them today, and at the static-phase threshold the original
                    full grid was judged at (0.02 of a reference period) before
                    #394 replaced it with the ratified 1 ns bound
``vctrl_window``    criterion 1b per (bundle, temperature) cell: control-
                    voltage travel over the full rail against Budget 2
                    (DR-037's 1.2 V; the superseded 0.6 V reported, ungraded)
                    and the ripple peaks against the measured 0.9-2.7 V window
``power_split``     I(f) = I_q + k*f per domain through the 100 MHz and 50 MHz
                    lock points at the typical bundle, 27 C
``window_crossing`` DR-013's window-vs-offset crossing, read in loop at the two
                    cells settings.sh names, at each cell's best-resolved row
"""

from __future__ import annotations

import csv
import sys
from math import isfinite
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = HERE.parents[1]

sys.path.insert(0, str(SIM))
from harness.derived import DerivedTable, load_module  # noqa: E402

_c = load_module(HERE / "campaign.py")

#: settings.sh: the window, the budget and the rail criterion 1b grades against.
ACC_VCTRL_LO, ACC_VCTRL_HI = 0.9, 2.7
ACC_BUDGET2_V, ACC_BUDGET2_LEGACY_V = 1.2, 0.6
ACC_RAIL_LO, ACC_RAIL_HI = 2.97, 3.63

#: settings.sh: the measured-vs-predicted frequency deviation line (criterion 1's headline).
ACC_FDEV_PPM = _c.ACC_FDEV_PPM

#: settings.sh XING_PICKS / CITE_DR013_XING: the two cells DR-013's §Consequences
#: names, and what DR-013 inferred at each at the untrimmed cell (crossed,
#: window_ns, offset_ns) -- transcribed so the verdict is a comparison.
XING_PICKS = (("typical", -40, 3.63), ("ff", 27, 3.63))
CITE_DR013_XING = {
    ("typical", -40, 3.63): ("crossed", 1.140, 1.049),
    ("ff", 27, 3.63): ("not-crossed", 1.155, 1.227),
}
#: The trimmed in-situ detector window, for corroboration only (lock-window-trim #411).
LD_RAW_JOIN = "ld_raw"

F100, F050 = 12.5e6, 6.25e6


# --------------------------------------------------------------------------
# per point
# --------------------------------------------------------------------------

def derive_point(point) -> dict:
    m, out = point.measurements, {}
    n, fref = int(float(point.params["nratio"])), float(point.params["fref"])
    skews = [m.get(f"skew{i}") for i in (1, 2, 3)]
    if None not in skews:
        out["skew_s"] = sum(skews) / 3.0
        out["skew_spread_s"] = max(skews) - min(skews)
    currents = [m.get("i_core"), m.get("i_vco"), m.get("i_div")]
    if None not in currents:
        p = point.vdd * sum(abs(i) for i in currents)
        out["p_tot_w"] = p
        out["p_tot_mw"] = p * 1e3
    if m.get("lock_lvl") is not None:
        out["lock_frac"] = m["lock_lvl"] / point.vdd
    if m.get("fout") is not None and n * fref:
        out["fout_rel_err"] = abs(m["fout"] - n * fref) / (n * fref)
    if m.get("ferr") is not None:
        window = _seconds(point.params["tb"]) - _seconds(point.params["ta"])
        out["dphi_win_s"] = abs(m["ferr"]) * window
    return out


def _seconds(literal: str) -> float:
    value = float(literal.rstrip("unp"))
    return value * {"u": 1e-6, "n": 1e-9, "p": 1e-12}.get(literal[-1], 1.0)


def _row(point) -> dict | None:
    """One steady-state row of report.sh's supply_steady.csv, or None if the
    point did not measure the lock criterion."""
    m, p = point.measurements, point.params
    needed = ("fout", "ffb", "nmeas", "ferr", "phi_b", "vctrl_avg", "vctrl_min",
              "vctrl_max", "lock_lvl", "i_core", "i_vco", "i_div")
    if any(m.get(k) is None or not isfinite(m[k]) for k in needed):
        return None
    n, fref = int(float(p["nratio"])), float(p["fref"])
    return {
        "corner_id": point.corner_id, "bundle": point.corner, "temp": point.temp_c,
        "vdd": point.vdd, "fref": fref, "n": n,
        "band": _c.band_of(p), "trim": _c.trim_of(p), "vctrl0": float(p["vctrl0"]),
        "window": "x368" if _seconds(p["tstop"]) > 20e-6 else "base",
        "tstop": p["tstop"], "ta": _seconds(p["ta"]), "tb": _seconds(p["tb"]),
        "fout": m["fout"], "ffb": m["ffb"], "nmeas": m["nmeas"], "ferr": m["ferr"],
        "phi_b": m["phi_b"], "phi_a": m.get("phi_a"),
        "skews": [m.get(f"skew{i}") for i in (1, 2, 3)],
        "wup": m.get("wup1"), "wdn": m.get("wdn1"),
        "vctrl_avg": m["vctrl_avg"], "vctrl_min": m["vctrl_min"], "vctrl_max": m["vctrl_max"],
        "lock_lvl": m["lock_lvl"],
        "i_core": m["i_core"], "i_vco": m["i_vco"], "i_div": m["i_div"],
        "p_tot_w": point.vdd * (abs(m["i_core"]) + abs(m["i_vco"]) + abs(m["i_div"])),
    }


def _verdicts(row: dict) -> tuple[str, str]:
    """(at the trimmed record's 1 ns criterion, at the original grid's threshold)."""
    common = (row["ferr"], row["phi_b"], row["nmeas"], row["fout"], row["lock_lvl"],
              row["p_tot_w"], row["vdd"], row["n"], row["fref"])
    now = _c.steady_verdict(*common, _c.ACC_PHI_S)
    frozen = _c.steady_verdict(*common, _c.frozen_phi_bound(row["fref"]))
    return now, frozen


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def _phase_movement_ns(row: dict) -> str:
    return str(abs(row["ferr"]) * (row["tb"] - row["ta"]) * 1e9)


# --------------------------------------------------------------------------
# whole run
# --------------------------------------------------------------------------

def supply_steady_table(rows: list[dict], missing: list[str]) -> DerivedTable:
    hundred = [r for r in rows if abs(r["fref"] - F100) < 1.0]
    nominal = {(r["bundle"], r["temp"]): r["fout"] for r in hundred
               if r["window"] == "base" and abs(r["vdd"] - 3.30) < 0.005}
    out, fails_now, fails_frozen = [], 0, 0
    for r in sorted(hundred, key=lambda r: (r["window"], r["bundle"], r["temp"], r["vdd"])):
        fn = nominal.get((r["bundle"], r["temp"]))
        # Keep the threshold inputs at full precision for independent ledger grading.
        dev = str((r["fout"] - fn) / fn * 1e6) if fn else "nan"
        skews = r["skews"]
        sk = _mean(skews)
        spread = (max(skews) - min(skews)) if None not in skews else None
        now, frozen = _verdicts(r)
        if r["window"] == "base":
            fails_now += now != "PASS"
            fails_frozen += frozen != "PASS"
        out.append((
            r["corner_id"], r["bundle"], "%g" % r["temp"], "%.2f" % r["vdd"], r["band"], r["trim"],
            "%.4f" % r["vctrl0"], r["window"], r["tstop"],
            str(r["fout"]), dev, str(r["ferr"]), str(r["phi_b"]),
            _f(sk, "%.6g"), _f(spread, "%.6g"), _f(r["wup"], "%.6g"), _f(r["wdn"], "%.6g"),
            str(r["nmeas"]), _f(r["vctrl_avg"], "%.4g"), str(r["vctrl_min"]),
            str(r["vctrl_max"]), str(r["lock_lvl"]), _f(r["i_core"], "%.6g"),
            _f(r["i_vco"], "%.6g"), _f(r["i_div"], "%.6g"), str(r["p_tot_w"]),
            now, frozen, _phase_movement_ns(r),
        ))
    base = sum(1 for r in hundred if r["window"] == "base")
    return DerivedTable(
        name="supply_steady",
        description=(
            "the steady-state grid at 100 MHz, one row per point -- the 45 base points of the "
            "mandated PVT matrix at 12.0 us (window 6.4..9.6 us) and the four x368 points at "
            "36.8 us (window 31.2..34.4 us, record 20260920-180604-0f91a9b's escalations). "
            "fdev_ppm is against the same cell's 3.30 V base row. verdict is report.sh's "
            "first-failure-wins word at the campaign's criteria as settings.sh declares them "
            "today (static phase <= 1e-9 s, the ratified Lock criterion); verdict_frozen_phi "
            "judges the same row at the original full grid's threshold, 0.02 of a "
            "reference period, so a flip between the two columns is #394's threshold change "
            "and never a PDK effect. dphi_win_ns is |ferr|*(tb-ta): how far the phase moved "
            "across the window, i.e. how settled phi_b is. The campaign verdict grades the "
            f"{base} base rows at today's criteria."
        ),
        columns=("corner_id", "bundle", "temp_c", "vdd_v", "band", "trim_code", "vctrl0_v", "window",
                 "tstop", "fout_hz", "fdev_ppm", "ferr", "phi_b_s", "skew_s", "skew_spread_s",
                 "wup_s", "wdn_s", "nmeas", "vctrl_avg_v", "vctrl_min_v", "vctrl_max_v",
                 "lock_lvl_v", "i_core_a", "i_vco_a", "i_div_a", "p_tot_w", "verdict",
                 "verdict_frozen_phi", "dphi_win_ns"),
        rows=tuple(out),
        verdict="fail" if fails_now else "incomplete" if missing or not base else "pass",
        notes=(f"{fails_now} of {base} base row(s) fail at today's criteria",
               f"{fails_frozen} of {base} base row(s) fail at the original full grid's static-phase threshold")
        + ((f"required measurements missing for {', '.join(missing)}",) if missing else ()),
    )


def vctrl_window_table(points, expected_cells: set[tuple]) -> DerivedTable:
    # Window evidence needs only the control-node measurements. A missing
    # unrelated lock or power measurement must not hide an observed violation.
    hundred = {(p.corner, p.temp_c, round(p.vdd, 2)): p.measurements for p in points
               if abs(float(p.params["fref"]) - F100) < 1.0 and _seconds(p.params["tstop"]) <= 20e-6}
    out, over, over_legacy, paired, outside = [], 0, 0, 0, 0
    worst, worst_id, tight, tight_id = None, "", None, ""
    missing_rails = []
    rails = (ACC_RAIL_LO, 3.30, ACC_RAIL_HI)
    for bundle, temp in sorted(expected_cells):
        cell = f"{bundle}/{temp:g}C"
        measured = []
        for rail in rails:
            values = hundred.get((bundle, temp, rail), {})
            finite = {k: v for k, v in values.items() if v is not None and isfinite(v)}
            measured.append(finite)
            if any(k not in finite for k in ("vctrl_avg", "vctrl_min", "vctrl_max")):
                missing_rails.append(f"{cell}/{rail:.2f}V")
        _, mid, hi = measured
        lo_avg, mid_avg, hi_avg = (r.get("vctrl_avg") for r in measured)
        span = slope = None
        budget2 = legacy06 = "incomplete"
        if lo_avg is not None and hi_avg is not None:
            paired += 1
            span = abs(hi_avg - lo_avg)
            slope = (hi_avg - lo_avg) / (ACC_RAIL_HI - ACC_RAIL_LO)
            budget2 = "yes" if span > ACC_BUDGET2_V else "no"
            legacy06 = "yes" if span > ACC_BUDGET2_LEGACY_V else "no"
            over += budget2 == "yes"
            over_legacy += legacy06 == "yes"
            if worst is None or span > worst:
                worst, worst_id = span, cell
        minima = [r["vctrl_min"] for r in measured if "vctrl_min" in r]
        maxima = [r["vctrl_max"] for r in measured if "vctrl_max" in r]
        complete = len(minima) == len(maxima) == len(rails)
        vmin, vmax = min(minima, default=None), max(maxima, default=None)
        margins = [v - ACC_VCTRL_LO for v in minima] + [ACC_VCTRL_HI - v for v in maxima]
        margin = min(margins, default=None)
        if margin is not None and (tight is None or margin < tight):
            tight, tight_id = margin, cell
        violation = margin is not None and margin < 0
        outside += sum((r.get("vctrl_min", ACC_VCTRL_LO) < ACC_VCTRL_LO or
                        r.get("vctrl_max", ACC_VCTRL_HI) > ACC_VCTRL_HI) for r in measured)
        inside = "no" if violation else "yes" if complete else "incomplete"
        fdev = ((hi["fout"] - mid["fout"]) / mid["fout"] * 1e6
                if mid.get("fout") and "fout" in hi else None)
        out.append((
            bundle, "%g" % temp, _f(lo_avg, "%.4f"), _f(mid_avg, "%.4f"), _f(hi_avg, "%.4f"),
            _f(span, "%.4g"), _f(slope, "%.4g"), budget2, legacy06,
            _f(vmin, "%.4g"), _f(vmax, "%.4g"), inside, _f(margin * 1e3 if margin is not None else None, "%.1f"),
            str(fdev) if fdev is not None else "nan", "yes" if complete else "no",
        ))
    return DerivedTable(
        name="vctrl_window",
        description=(
            "criterion 1b per (bundle, temperature) cell of the 100 MHz base grid: the settled "
            "control voltage at 2.97 / 3.30 / 3.63 V, its travel over the full rail, the "
            "dVctrl/dVdd slope, and the ripple peaks against the measured 0.9-2.7 V control "
            "window (DR-003 Decision 5). budget2_over grades the travel against DR-037's 1.2 V; "
            "legacy06_over reports the superseded 0.6 V figure ungraded. Both require the end rails. "
            "inside_window is no for any measured violation, yes when all three rail peak pairs "
            "are inside, and incomplete otherwise. margin_mv is the signed distance of the observed "
            "ripple peaks to the nearer window edge. With window_complete=no it is an upper bound "
            "on the cell's true margin, whose tightest value DR-037 says must not erode. "
            "fdev_hi_ppm is the 3.63 V output frequency's deviation "
            "from the same cell's 3.30 V value."
        ),
        columns=("bundle", "temp_c", "vctrl_2p97_v", "vctrl_3p30_v", "vctrl_3p63_v", "travel_v",
                 "dvctrl_dvdd", "budget2_over", "legacy06_over", "ripple_min_v", "ripple_max_v",
                 "inside_window", "margin_mv", "fdev_hi_ppm", "window_complete"),
        rows=tuple(out),
        verdict="fail" if (over or outside) else "incomplete" if missing_rails or not out else "pass",
        notes=(f"{over} of {paired} measured cell(s) exceed Budget 2 at {ACC_BUDGET2_V} V (worst "
               f"{_f(worst, '%.4g')} V at {worst_id}); {len(out) - paired} cell(s) unmeasured",
               f"{over_legacy} of {paired} measured cell(s) exceed the superseded {ACC_BUDGET2_LEGACY_V} V figure",
               f"{outside} point(s) with ripple peaks outside {ACC_VCTRL_LO}-{ACC_VCTRL_HI} V; "
               f"tightest observed margin {_f(tight * 1e3 if tight is not None else None, '%.1f')} mV at {tight_id}")
        + ((f"required rails missing for {', '.join(missing_rails)}",) if missing_rails else ()),
    )


def power_split_table(rows: list[dict], expected_pairs: set[tuple]) -> DerivedTable:
    by_key = {(r["bundle"], r["temp"], round(r["vdd"], 2), r["fref"]): r for r in rows if r["window"] == "base"}
    out, missing = [], []
    for bundle, temp, vdd in sorted(expected_pairs):
        r100, r050 = (by_key.get((bundle, temp, vdd, f)) for f in (F100, F050))
        for row, mhz in ((r100, 100), (r050, 50)):
            if row is None:
                missing.append(f"{bundle}/{temp:g}C/{vdd:.2f}V/{mhz}MHz")
        if r100 is None or r050 is None:
            continue
        for domain, key in (("core", "i_core"), ("vco", "i_vco"), ("div", "i_div")):
            i100, i050 = abs(r100[key]), abs(r050[key])   # report.sh's abs(): magnitudes
            k = (i100 - i050) / (F100 - F050)
            i_dyn = k * F100
            i_q = i100 - i_dyn
            out.append((
                bundle, "%g" % temp, "%.2f" % vdd, domain, _f(i100, "%.6g"), _f(i050, "%.6g"),
                _f(i_q, "%.6g"), _f(i_dyn, "%.6g"), _f(vdd * i_q, "%.6g"), _f(vdd * i_dyn, "%.6g"),
            ))
    return DerivedTable(
        name="power_split",
        description=(
            "quiescent vs. dynamic power: I(f) = I_q + k*f fitted per supply domain through the "
            "same loop locked at 100 MHz and at 50 MHz (same N, half the reference). i_quiescent_a "
            "is the frequency-independent part and i_dynamic_a the frequency-proportional part at "
            "100 MHz; p_* is each times VDD. Currents are magnitudes of the ammeters' readings, "
            "as report.sh wrote them. Domains: core = PFD + charge pump + lock detector (the loop filter is "
            "passive); vco = bias, band mirrors, V->I converter, ring and output buffer; div = "
            "divider chain."
        ),
        columns=("bundle", "temp_c", "vdd_v", "domain", "i_at_100mhz_a", "i_at_50mhz_a",
                 "i_quiescent_a", "i_dynamic_a", "p_quiescent_w", "p_dynamic_w"),
        rows=tuple(out),
        verdict="pass" if out and not missing else "incomplete",
        notes=(f"{len(out) // 3} of {len(expected_pairs)} planned frequency pairs measured",)
        + ((f"missing power-split points: {', '.join(missing)}",) if missing else ()),
    )


def window_crossing_table(rows: list[dict], run) -> DerivedTable:
    # Select the longest planned hold before consulting measured rows.
    # A failed escalation must never be replaced by a shorter measurement.
    planned = {}
    for point in (*run.points, *run.failed_points):
        if abs(float(point.params["fref"]) - F100) >= 1.0:
            continue
        key = (point.corner, point.temp_c, round(point.vdd, 2))
        if key not in planned or _seconds(point.params["tstop"]) > _seconds(planned[key].params["tstop"]):
            planned[key] = point
    measured = {r["corner_id"]: r for r in rows}
    twin = {}
    try:
        for record in run.join(LD_RAW_JOIN).rows:
            try:
                twin[(record["corner"], int(float(record["temp_c"])), round(float(record["vdd"]), 2),
                      record["trim"])] = (float(record["twin_r"]) * 1e9, float(record["twin_f"]) * 1e9)
            except (KeyError, ValueError):
                continue
    except Exception:  # noqa: BLE001 - corroboration only; it never sets the verdict
        twin = {}
    out, missing = [], []
    for bundle, temp, vdd in XING_PICKS:
        point = planned.get((bundle, temp, vdd))
        if point is None:
            missing.append(f"no planned point for {bundle}/{temp:g}C/{vdd:.2f}V")
            continue
        crossed, window_ns, offset_ns = CITE_DR013_XING[(bundle, temp, vdd)]
        r = measured.get(point.corner_id)
        if r is None:
            window = "x368" if _seconds(point.params["tstop"]) > 20e-6 else "base"
            missing.append(f"{point.corner_id} ({window}, {point.params['tstop']})")
            out.append((
                bundle, "%g" % temp, "%.2f" % vdd, _c.trim_of(point.params), window,
                "nan", "nan", "nan", "", "", "nan", "nan",
                crossed, "%g" % window_ns, "%g" % offset_ns, "incomplete",
            ))
            continue
        asserted = r["lock_lvl"] >= _c.ACC_LOCK_FRAC * r["vdd"]
        yes_no = "yes" if asserted else "no"
        if crossed == "crossed":
            verdict = "confirmed" if asserted else "refuted"
        else:
            verdict = "moved" if asserted else "confirmed"
        r_ns, f_ns = twin.get((r["bundle"], int(r["temp"]), round(r["vdd"], 2), f"c{r['trim']}"), (None, None))
        out.append((
            bundle, "%g" % temp, "%.2f" % r["vdd"], r["trim"], r["window"],
            _f(r["phi_b"] * 1e9, "%.4g"), _phase_movement_ns(r),
            _f(r["lock_lvl"], "%.4g"), yes_no, "above" if asserted else "at-or-below",
            _f(r_ns, "%.6g"), _f(f_ns, "%.6g"), crossed, "%g" % window_ns, "%g" % offset_ns, verdict,
        ))
    return DerivedTable(
        name="window_crossing",
        description=(
            "DR-013 Consequences' window-vs-offset crossing read out of ONE closed-loop transient "
            "per cell, at each named cell's longest planned hold (the x368 escalation where one "
            "exists, as in record 20260920-180604-0f91a9b). phi_b_ns is this run's settled "
            "REF->FB offset; lock_asserted is the block's own flag at >= 0.90 VDD in the same "
            "window, which IS the comparison evaluated by the detector. twin_r_ns / twin_f_ns "
            "are CORROBORATION ONLY -- t_win at this cell and trim code from sim/lock-detector "
            "record 20260919-002812-1b12179, a different campaign at a different f_ref. "
            "dr013_* is what DR-013 inferred at the untrimmed cell; verdict is derived from "
            "dr013_crossed and lock_asserted, never typed."
        ),
        columns=("bundle", "temp_c", "vdd_v", "trim_code", "window", "phi_b_ns", "dphi_win_ns",
                 "lock_lvl_v", "lock_asserted", "in_loop_window_vs_offset", "twin_r_ns", "twin_f_ns",
                 "dr013_crossed", "dr013_window_ns", "dr013_offset_ns", "verdict"),
        rows=tuple(out),
        verdict="incomplete" if missing else "pass",
        notes=(f"missing planned crossing measurements: {', '.join(missing)}",) if missing else (),
    )


def derive_tables(run) -> list[DerivedTable]:
    rows, missing = [], []
    expected_cells = set()
    expected_pairs = set()
    failed = {point.corner_id for point in run.failed_points}
    planned = (*run.points, *run.failed_points)
    for point in planned:
        row = None if point.corner_id in failed else _row(point)
        if float(point.params["fref"]) == F050:
            expected_pairs.add((point.corner, point.temp_c, round(point.vdd, 2)))
        if abs(float(point.params["fref"]) - F100) < 1.0:
            if _seconds(point.params["tstop"]) <= 20e-6:
                expected_cells.add((point.corner, point.temp_c))
            if row is None:
                missing.append(point.corner_id)
        if row is not None:
            rows.append(row)
    return [
        supply_steady_table(rows, missing),
        vctrl_window_table(planned, expected_cells),
        power_split_table(rows, expected_pairs),
        window_crossing_table(rows, run),
    ]


def _f(value, pattern: str = "%.6g") -> str:
    return pattern % value if value is not None else "nan"


def read_supply_steady(path: Path) -> list[dict[str, str]]:
    """A committed record's supply_steady.csv, for the ledger's comparison."""
    with path.open() as handle:
        return list(csv.DictReader(line for line in handle if not line.startswith("#")))
