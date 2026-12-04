"""DR-042 Decision 3.1 reductions: option-B MIM C2 against option A.

Both devices are measured in one deck (``tb_c2_optionb.spice``), so the
per-point ratio is between two branches of the same solved circuit.

    derive_point    C2_B / C2_A (at 3.30 V, and on the window's density
                    extremes), each device's voltage coefficient over the
                    0.30 .. 3.30 V window, and the leakage ratio
    derive_tables   ``c2_option_comparison`` (one row per PVT point, the
                    DR-042 verdict per point) and ``baseline_anchor`` (this
                    run's option-A branch by density against the recorded
                    option-A baseline, 20260731-041345-833292f)

Tolerances are DR-042 Decision 3.1's, fixed in the manifest's ``checks``
before any option-B point existed; nothing here widens them.
"""

from __future__ import annotations

import csv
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

#: The baseline CSV carries four decimals of fF/um^2; a difference below one
#: unit in the last place it wrote cannot be resolved against it.
ANCHOR_TOL_REL = 5e-4


def _ratio(num, den):
    if num is None or den is None or den == 0:
        return None
    return num / den


def derive_point(point):
    m = point.measurements
    c330_a, c330_b = m.get("c330_a"), m.get("c330_b")
    cvr_a, cvr_b = m.get("cvr_a"), m.get("cvr_b")
    if c330_a is None or c330_b is None or cvr_a is None or cvr_b is None:
        return {}
    vc_a, vc_b = cvr_a - 1.0, cvr_b - 1.0
    return {
        "c2_ratio": c330_b / c330_a,
        "c2_ratio_min": _ratio(m.get("dmin_b"), m.get("dmin_a")),
        "c2_ratio_max": _ratio(m.get("dmax_b"), m.get("dmax_a")),
        "vc_a": vc_a,
        "vc_b": vc_b,
        "vc_excess": vc_b - vc_a,
        "leak_ratio": _ratio(m.get("leak_b"), m.get("leak_a")),
    }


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
                    "Tolerance: c2_ratio within 1.00 +/- 0.02 (checked at 3.30 V and on the 0.30 .. 3.30 V "
                    "window's density extremes) and vc_excess <= 0 (option B's voltage coefficient no "
                    "worse than option A's; the check's bound is a 1e-9 numerical floor).",
        columns=("corner", "mimcap_section", "temp_c", "c330_a_f", "c330_b_f", "c2_ratio",
                 "c2_ratio_min", "c2_ratio_max", "cvr_a", "cvr_b", "vc_excess", "leak_a", "leak_b"),
        rows=tuple(
            (p.corner, MIMCAP_SECTION.get(p.corner, p.corner), "%g" % p.temp_c,
             "%.6g" % p.get("c330_a"), "%.6g" % p.get("c330_b"), "%.6f" % p.get("c2_ratio"),
             "%.6f" % p.get("c2_ratio_min"), "%.6f" % p.get("c2_ratio_max"),
             "%.6f" % p.get("cvr_a"), "%.6f" % p.get("cvr_b"), "%.3g" % p.get("vc_excess"),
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
