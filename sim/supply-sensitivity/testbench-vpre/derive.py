"""The calibration solve, ported from ``run.sh --one-vpre`` (#828).

Each point forces VCTRL at two voltages one phase apart and measures f_out at
both.  ``derive_point`` solves the two measured (Vctrl, f_out) points for the
control voltage that gives the target frequency, with ``run.sh``'s own
arithmetic and clamp::

    v = v0 + (ft - f0) * (v1 - v0) / (f1 - f0),   clamped to [KVPRE_LO, KVPRE_HI]

A point whose forced f_out did not measure at either voltage, or whose two
points measure the same frequency, has no solution: the reduction returns
nothing and the measure is recorded *not measured* -- the same outcome
``run.sh`` wrote as ``nan`` -- and the calibration table's verdict is FAIL,
never a silently reused prediction.

``derive_tables`` writes ``vctrl_cal.csv``, the committed evidence every
steady-state and step/ramp release voltage in this campaign's manifests is
generated from (``op_points.py --vctrl-cal`` reads it).
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = HERE.parents[1]

sys.path.insert(0, str(SIM))
from harness.derived import DerivedTable, load_module  # noqa: E402

#: settings.sh: where the solved control voltage is allowed to land.
KVPRE_LO, KVPRE_HI = 0.40, 2.95

_campaign = load_module(HERE.parent / "testbench" / "campaign.py")
N = _campaign.N
TRIM_CODE = _campaign.TRIM_CODE


def solve(v0: float, f0: float, v1: float, f1: float, ft: float) -> float | None:
    """``run.sh --one-vpre``'s solve, or ``None`` where it printed ``nan``."""
    if f0 != f0 or f1 != f1 or f1 == f0:  # nan, or a flat line
        return None
    v = v0 + (ft - f0) * (v1 - v0) / (f1 - f0)
    return min(max(v, KVPRE_LO), KVPRE_HI)


def derive_point(point) -> dict:
    f0, f1 = point.get("f_at_v0"), point.get("f_at_v1")
    v0 = float(point.params["vpred"])
    if f0 is None or f1 is None:
        return {}
    target = float(point.params["fref"]) * N
    v = solve(v0, f0, v0 + _campaign.KVPRE_D, f1, target)
    if v is None:
        return {}
    # run.sh writes the solve with "%.4f"; the manifests carry that rounding.
    solved = round(v, 4)
    return {"vctrl_cal": solved, "cal_minus_pred": solved - v0}


def derive_tables(run) -> list[DerivedTable]:
    rows = []
    planned = (*run.points, *run.failed_points)
    failed = {point.corner_id for point in run.failed_points}
    for point in sorted(planned, key=lambda p: (p.params["fref"], p.corner, p.temp_c, p.vdd)):
        band = (int(point.params["b2_code"]) << 2) | (int(point.params["b1_code"]) << 1) | int(point.params["b0_code"])
        trim = sum(int(point.params[f"ldt{i}_code"]) << i for i in range(4))
        solved = None if point.corner_id in failed else point.get("vctrl_cal")
        rows.append((
            point.corner_id, point.corner, "%g" % point.temp_c, "%.2f" % point.vdd,
            point.params["fref"], "%g" % (float(point.params["fref"]) * N), band, trim,
            "%.4f" % float(point.params["vpred"]),
            _fmt(point.get("f_at_v0")), _fmt(point.get("f_at_v1")),
            _fmt(solved, "%.4f"), _fmt(point.get("cal_minus_pred"), "%+.4f"),
            "solved" if solved is not None else "unsolved",
        ))
    unsolved = [row[0] for row in rows if row[-1] == "unsolved"]
    if unsolved:
        verdict, note = "fail", f"{len(unsolved)} of {len(rows)} point(s) had no solution: {', '.join(unsolved)}"
    elif rows:
        verdict, note = "pass", f"all {len(rows)} point(s) solved"
    else:
        verdict, note = "incomplete", "no calibration points"
    return [DerivedTable(
        name="vctrl_cal",
        description=(
            "in-loop control-voltage calibration per point: VCTRL forced at vpred and at "
            "vpred + 0.25 V, f_out over 100 output cycles from tb = 0.32 us at both, the "
            "control voltage solved for the target frequency (run.sh --one-vpre's "
            "v = v0 + (ft - f0)*(v1 - v0)/(f1 - f0), clamped to 0.40..2.95 V). "
            "cal_minus_pred_v is the solve minus the standalone-VCO prediction it started "
            "from: what the loaded VCO's f(Vctrl) differs by, and the error the closed-loop "
            "grid would otherwise have had to settle out. This table is the source of every "
            "vctrl0 in testbench/tb.json and testbench-dyn/tb.json (op_points.py --vctrl-cal)."
        ),
        columns=("corner_id", "bundle", "temp_c", "vdd_v", "fref_hz", "fout_target_hz", "band",
                 "trim_code", "vpred_v", "f_at_v0_hz", "f_at_v1_hz", "vctrl_cal_v",
                 "cal_minus_pred_v", "status"),
        rows=tuple(rows),
        verdict=verdict,
        notes=(note,),
    )]


def _fmt(value, pattern: str = "%.6g") -> str:
    return pattern % value if value is not None else "nan"
