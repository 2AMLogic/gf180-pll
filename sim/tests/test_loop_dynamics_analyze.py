"""`sim/loop-dynamics/testbench/analyze.py`'s standalone report must not name
a MIM model for C2 (issue #1166).

`emit_markdown` prints the record's whole Result section from fitted filter
curves. Its C2 row carried a hard-coded model name,
`cap_mim_2f0_m2m3_noshield` (option A, Metal2/Metal3), although
`design/netlist/loop_filter.spice` has instantiated C2 as
`cap_mim_2f0_m4m5_noshield` (option B, Metal4/Metal5) since #796. Every
standalone report therefore labelled C2 as option A, including one measured on
the option-B filter -- the wrong device provenance for anyone comparing it with
the option-A control.

Nothing the formatter receives identifies the metal pair. Its inputs are the
fitted R, C1 and C2 of each measured Z(jw) curve and the `mimcap_*` process
section each curve was taken at, and the two devices measure the same: record
`20261204-004749-3c1f60e` puts option B at `c2_ratio` = 1.000000 against
option A, with identical voltage-coefficient and leakage figures at the
record's printed precision, at all nine mimcap-section x temperature points.
So the option-B filter's fit equals the option-A control's, and the row can do
no better than report the capacitance and leave the model to the netlist
snapshot the record cites. That record's own provenance marks it as taken
against a dirty working tree; this test reads its ratio only to derive the
option-B inputs and asserts nothing about the ratio.

The two cases are that one fit arriving from the two circuits:

- the historical option-A control: standalone record `20260731-202550-82af5a9`,
  whose netlist snapshot instantiates `cap_mim_2f0_m2m3_noshield`, read from
  the `filter_rc.csv` it committed (typical point `rtyp-mtyp-xtyp` / 27 C /
  1.8 V, C2 range over all 486 fits);
- the current option-B circuit: the same fit, scaled by the device record's
  option-B/option-A ratio at the typical point.

For each, the C2 row must report the supplied capacitance (typical, and the
min .. max range) and name neither model identifier. The record header
`run.sh` emits around the Result section is held to the same rule.

    python3 -m unittest discover -s sim/tests -t sim/tests

No PDK and no ngspice required.
"""

from __future__ import annotations

import contextlib
import csv
import io
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

SIM_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM_DIR))
from harness.derived import load_module  # noqa: E402

EXPERIMENT = SIM_DIR / "loop-dynamics"
analyze = load_module(EXPERIMENT / "testbench" / "analyze.py")

OPTION_A = "cap_mim_2f0_m2m3_noshield"
OPTION_B = "cap_mim_2f0_m4m5_noshield"
CONTROL_RECORD = "20260731-202550-82af5a9"
TYPICAL = ("rtyp-mtyp-xtyp", 27.0, 1.8)
DEVICE_RECORD = SIM_DIR / "devchar-passives/corners/20261204-004749-3c1f60e"


def _control_fit():
    """The control record's fit at the typical point, and its C2 range [F]."""
    path = EXPERIMENT / "corners" / CONTROL_RECORD / "filter_rc.csv"
    with open(path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    row = next(
        r
        for r in rows
        if (r["bundle"], float(r["temp_c"]), float(r["vctrl_v"])) == TYPICAL
    )
    fit = {
        "r": float(row["r_ohm"]),
        "c1": float(row["c1_f"]),
        "c2": float(row["c2_f"]),
        "ctot": float(row["ctot_f"]),
        "fz": float(row["fz_hz"]),
        "fp3": float(row["fp3_hz"]),
        "phpk": float(row["ph_peak_deg"]),
        "err": float(row["fit_err_frac"]),
    }
    c2 = [float(r["c2_f"]) for r in rows]
    return fit, (min(c2), max(c2))


def _option_b_over_a():
    """The device record's option-B / option-A C2 at the typical, 27 C point."""
    with open(DEVICE_RECORD / "c2_option_comparison.csv", newline="") as fh:
        rows = [
            r
            for r in csv.DictReader(l for l in fh if not l.startswith("#"))
            if r["corner"] == "typical" and r["temp_c"] == "27"
        ]
    return float(rows[0]["c2_ratio"])


def _report(fit, c2_range):
    """`emit_markdown`'s output for a filter whose typical curve fits `fit`."""
    typ = SimpleNamespace(fit=fit)
    curves = {TYPICAL: typ}
    ex = {
        "typ": typ,
        "c2": c2_range,
        "r": (fit["r"], fit["r"]),
        "c1": (fit["c1"], fit["c1"]),
        "cv": [(TYPICAL[2], fit["c1"])],
        "c1_ref": fit["c1"],
        "worst_fit": fit["err"],
        "dq_med": 1e-15,
        "dq_max": 2e-15,
        "dq_at": "typical/27C/3.30V Vctrl=1.8",
        "icp_at_max": 1e-3,
        "rp": [(fit["c2"], 1, 0.0, 0.0, 0.0, 0.0, 0)],
    }
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        analyze.emit_markdown(curves, curves, {}, {}, {}, [], [], ex)
    return out.getvalue()


def _c2_row(text):
    """The cells of the component table's C2 row in a report."""
    line = next(ln for ln in text.splitlines() if ln.startswith("  | C2 |"))
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _models_named(text):
    """Both model identifiers, filtered to the ones `text` contains."""
    return [m for m in (OPTION_A, OPTION_B) if m in text]


class StandaloneReportC2Row(unittest.TestCase):
    def test_c2_row_reports_the_supplied_capacitance_and_names_no_mim_model(self):
        fit, c2_range = _control_fit()
        ratio = _option_b_over_a()
        cases = (
            ("historical option-A control", fit["c2"], c2_range),
            (
                "current option-B circuit",
                fit["c2"] * ratio,
                tuple(c2 * ratio for c2 in c2_range),
            ),
        )
        for case, c2_typ, c2_rng in cases:
            with self.subTest(case=case):
                text = _report({**fit, "c2": c2_typ}, c2_rng)
                row = _c2_row(text)
                self.assertEqual(row[0], "C2")
                self.assertEqual(row[1], "1 x MIM")
                self.assertEqual(row[3], f"{c2_typ * 1e12:.4g} pF")
                self.assertEqual(
                    row[4], f"{c2_rng[0] * 1e12:.4g} .. {c2_rng[1] * 1e12:.4g} pF"
                )
                self.assertEqual(_models_named(text), [])

    def test_control_row_is_the_frozen_record_row_minus_the_model_identifier(self):
        frozen = (EXPERIMENT / "records" / f"{CONTROL_RECORD}.md").read_text()
        was = _c2_row(frozen)
        self.assertEqual(was[1], f"1 x `{OPTION_A}`")
        fit, c2_range = _control_fit()
        self.assertEqual(_c2_row(_report(fit, c2_range)), [was[0], "1 x MIM"] + was[2:])

    def test_record_header_names_no_mim_model_either(self):
        run_sh = (EXPERIMENT / "testbench" / "run.sh").read_text()
        self.assertEqual(_models_named(run_sh), [])


if __name__ == "__main__":
    unittest.main()
