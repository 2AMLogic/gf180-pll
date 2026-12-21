"""DR-042 Decision 3.1 reductions: option-B MIM C2 against option A.

Both devices are measured in one deck (``tb_c2_optionb.spice``), so the
per-point ratio is between two branches of the same solved circuit.

    derive_point    C2_B / C2_A at 0.30, 1.65 and 3.30 V, each device's voltage
                    coefficient over the 0.30 .. 3.30 V window, and the leakage ratio
    derive_tables   ``c2_option_comparison`` (one row per PVT point, the
                    DR-042 verdict per point) and ``baseline_anchor`` (this
                    run's normalized option-A capacitance against the recorded
                    option-A baseline, 20260731-041345-833292f)

Tolerances are DR-042 Decision 3.1's, fixed in the manifest's ``checks``
before any option-B point existed; nothing here widens them.
"""

from __future__ import annotations

import csv
import math
from bisect import bisect_left
from operator import itemgetter
from pathlib import Path

from harness.derived import DerivedTable

HERE = Path(__file__).resolve().parent
SIM = HERE.parents[1]

#: The recorded option-A baseline: 30 x 30 um devices, same three mimcap
#: sections x the same three temperatures.
BASELINE = "20260731-041345-833292f"
BASELINE_CSV = SIM / "devchar-passives" / "corners" / BASELINE / "cap_summary.csv"
BASELINE_DEVICE = "cap_mim_2f0_m2m3_noshield"
#: Harness bundle -> the mimcap_* section it composes (the MIM device's only
#: corner axis); the baseline CSV keys its rows by that section's short name.
MIMCAP_SECTION = {"typical": "typical", "all-fast": "ff", "all-slow": "ss"}

#: Drawn area of either C2, in square micrometres.
AREA_UM2 = 31.4 * 31.4

#: Cross-size check on normalized capacitance from the rounded baseline CSV.
ANCHOR_TOL_REL = 5e-4


def _ratio(num, den):
    if num is None or den is None or den == 0:
        return None
    return num / den


def _at_bias(rows, bias):
    """Interpolate time and both currents on the same voltage crossing."""
    index = bisect_left(rows, bias, key=itemgetter(1))
    right = rows[index]
    if right[1] == bias:
        return right
    left = rows[index - 1]
    fraction = (bias - left[1]) / (right[1] - left[1])
    return tuple(a + fraction * (b - a) for a, b in zip(left, right))


def derive_point(point):
    rows = point.raw("ramp.dat").rows(expected_columns=("time", "v_r", "i_a", "i_b"))
    if not rows or not all(math.isfinite(x) for row in rows for x in row):
        raise ValueError("missing or non-finite ramp samples")
    if any(b[0] <= a[0] or b[1] < a[1] for a, b in zip(rows, rows[1:])):
        raise ValueError("expected increasing time and a nondecreasing ramp voltage")
    if rows[0][1] > 0.30 or rows[-1][1] < 3.30:
        raise ValueError("ramp does not span 0.30 to 3.30 V")
    samples = [_at_bias(rows, bias) for bias in (0.30, 1.65, 3.30)]
    start, stop = samples[0][0], samples[-1][0]
    dvdt = 3.0 / (stop - start)
    window = [row for row in rows if 0.30 <= row[1] <= 3.30]
    if len(window) < 2:
        raise ValueError("insufficient samples for current extrema in the control window")
    window.extend((samples[0], samples[-1]))

    measurements = {"t_v030": start, "t_v330": stop, "dvdt": dvdt}
    for col, device in ((2, "a"), (3, "b")):
        for bias, sample in zip(("030", "165", "330"), samples):
            current = sample[col]
            measurements[f"i{bias}_{device}"] = current
            measurements[f"c{bias}_{device}"] = current / dvdt
        imin = min(row[col] for row in window)
        imax = max(row[col] for row in window)
        if imin <= 0:
            raise ValueError(f"expected positive ramp current for device {device}")
        measurements[f"imin_{device}"] = imin
        measurements[f"imax_{device}"] = imax
        measurements[f"dmin_{device}"] = imin / dvdt / AREA_UM2 * 1e15
        measurements[f"dmax_{device}"] = imax / dvdt / AREA_UM2 * 1e15
        measurements[f"cvr_{device}"] = imax / imin
        measurements[f"vc_{device}"] = measurements[f"cvr_{device}"] - 1.0
    measurements["c2_ratio"] = measurements["c330_b"] / measurements["c330_a"]
    measurements["c2_ratio_030"] = measurements["c030_b"] / measurements["c030_a"]
    measurements["c2_ratio_165"] = measurements["c165_b"] / measurements["c165_a"]
    measurements["vc_excess"] = measurements["vc_b"] - measurements["vc_a"]
    measurements["leak_ratio"] = _ratio(point.get("leak_b"), point.get("leak_a"))
    return measurements


def _baseline_rows():
    rows = {}
    with BASELINE_CSV.open(newline="") as fh:
        for row in csv.DictReader(line for line in fh if not line.startswith("#")):
            if row["device"] != BASELINE_DEVICE:
                continue
            rows[(row["corner_section"], int(float(row["temp_c"])))] = row
    return rows


def derive_tables(run):
    points = [p for p in run.points if p.get("c2_ratio") is not None]
    points.sort(key=lambda p: (p.corner, p.temp_c))

    comparison = DerivedTable(
        name="c2_option_comparison",
        description="DR-042 Decision 3.1 at every PVT point: option-B C2 (cap_mim_2f0_m4m5_noshield) "
                    "against option A (cap_mim_2f0_m2m3_noshield), both at 31.4 x 31.4 um in one deck. "
                    "Tolerance: c2_ratio within 1.00 +/- 0.02 (checked at matching biases of "
                    "0.30, 1.65 and 3.30 V) and vc_excess <= 0 (option B's voltage coefficient no "
                    "worse than option A's; the check's bound is a 1e-9 numerical floor).",
        columns=("corner", "mimcap_section", "temp_c", "c330_a_f", "c330_b_f", "c2_ratio",
                 "c2_ratio_030", "c2_ratio_165", "cvr_a", "cvr_b", "vc_excess", "leak_a", "leak_b"),
        rows=tuple(
            (p.corner, MIMCAP_SECTION.get(p.corner, p.corner), "%g" % p.temp_c,
             p.get("c330_a"), p.get("c330_b"), p.get("c2_ratio"),
             p.get("c2_ratio_030"), p.get("c2_ratio_165"), p.get("cvr_a"),
             p.get("cvr_b"), p.get("vc_excess"),
             "%.6g" % p.get("leak_a"), "%.6g" % p.get("leak_b"))
            for p in points
        ),
    )

    base = _baseline_rows()
    ref_key = ("typical", 27)
    base_ref = base.get(ref_key)
    new_ref = next((p.get("c330_a") for p in points if p.corner == "typical" and p.temp_c == 27), None)
    anchor_rows = []
    if base_ref is not None and new_ref:
        for p in points:
            key = (MIMCAP_SECTION.get(p.corner, p.corner), int(p.temp_c))
            row = base.get(key)
            if row is None:
                continue
            # C / C(typical, 27 C) is size-independent (the corner factor and the
            # temperature law scale the area and the perimeter term alike), so it
            # is the one quantity a 985.96 um^2 device and the baseline's 900 um^2
            # device must agree on.
            new_ratio = p.get("c330_a") / new_ref
            base_ratio = float(row["c_3v30_f"]) / float(base_ref["c_3v30_f"])
            delta = (new_ratio - base_ratio) / base_ratio
            anchor_rows.append((p.corner, key[0], "%g" % p.temp_c, "%.6g" % p.get("c330_a"),
                                "%.6f" % new_ratio, "%.6f" % base_ratio, "%+.4f" % (100.0 * delta),
                                "within" if abs(delta) <= ANCHOR_TOL_REL else "outside"))
    anchor = DerivedTable(
        name="baseline_anchor",
        description="This run's option-A branch against the recorded option-A baseline "
                    f"({BASELINE}, 30 x 30 um): C at 3.30 V divided by the typical / 27 C value, "
                    "which is size-independent, at every mimcap section x temperature. The baseline "
                    "CSV carries six significant figures, so 'within' means the two agree to better "
                    "than 0.05 % relative. Density itself is NOT compared: the model's perimeter term "
                    "makes it fall as the device grows (2.0218 fF/um^2 at 900 um^2, 2.0204 at "
                    "985.96 um^2 at typical / 27 C). The DR-042 verdict rests on the in-deck ratio, "
                    "not on this cross-record, cross-size, cross-simulator comparison.",
        columns=("corner", "mimcap_section", "temp_c", "c330_a_f", "this_run_ratio_to_typ_27c",
                 "baseline_ratio_to_typ_27c", "delta_pct", "agreement"),
        rows=tuple(anchor_rows),
    )
    return [comparison, anchor]
