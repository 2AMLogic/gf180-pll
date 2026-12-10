"""Unit test for sim/output-range's baseline row comparison (issue #1180).

`vctrl_final` is graded at 5 mV only where both rows PASS; on a row that does
not lock it is an end-of-window sample that varies by hundreds of mV with
simulator build and netlist details (#1176), so it is reported ungraded.
Status, missing-measurement and DN-guard checks stay graded on every row.

No PDK, no ngspice.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM_DIR))
from harness.derived import load_module

derive = load_module(SIM_DIR / "output-range" / "testbench" / "derive.py")

KEY = ("tt", "27", "3.30", "hi")
CONTROL = {"status": "PASS", "vctrl": 1.5, "dn": 1.0, "guard": "PASS"}


def row(status="PASS", vctrl=1.500, guard="PASS"):
    return {"status": status, "vctrl": vctrl, "dn": 1.0, "guard": guard}


def cmp(base, new, key=KEY):
    return derive._compare(base, new, key, CONTROL)


class VctrlGrading(unittest.TestCase):
    def test_pass_pass_within_tolerance(self):
        verdict, note, graded = cmp(row(), row(vctrl=1.504))
        self.assertEqual((verdict, note, graded), ("pass", "", True))

    def test_pass_pass_above_tolerance_fails(self):
        verdict, note, graded = cmp(row(), row(vctrl=1.510))
        self.assertEqual(verdict, "FAIL")
        self.assertIn("vctrl_final", note)
        self.assertTrue(graded)

    def test_fail_fail_large_delta_is_ungraded(self):
        verdict, note, graded = cmp(row("FAIL", 1.0, "SUSPECT"), row("FAIL", 1.295, "SUSPECT"))
        self.assertEqual(verdict, "pass")
        self.assertFalse(graded)
        self.assertIn("ungraded", note)

    def test_mixed_status_is_a_status_failure_only(self):
        verdict, note, graded = cmp(row("PASS"), row("FAIL", 2.0, "SUSPECT"))
        self.assertEqual(verdict, "FAIL")
        self.assertIn("status", note)
        self.assertNotIn("vctrl_final;", note + ";")
        self.assertFalse(graded)

    def test_guard_mismatch_still_fails_when_ungraded(self):
        verdict, note, _ = cmp(row("FAIL", 1.0, "SUSPECT"), row("FAIL", 1.3, "FAIL"))
        self.assertEqual(verdict, "FAIL")
        self.assertIn("DN guard", note)

    def test_missing_measurement_still_fails(self):
        verdict, note, _ = cmp(row("FAIL", 1.0, "SUSPECT"), row("FAIL", None, "SUSPECT"))
        self.assertEqual(verdict, "FAIL")
        self.assertIn("presence", note)

    def test_absent_new_row_fails(self):
        verdict, _, _ = cmp(row(), None)
        self.assertEqual(verdict, "FAIL")

    def test_marginal_row_judged_against_control(self):
        # baseline row FAILs, new row PASSes like the control: documented, graded
        # PASS/PASS against the control's voltage.
        base = row("FAIL", 0.2, "SUSPECT")
        verdict, note, graded = cmp(base, row("PASS", 1.502), derive.MARGINAL)
        self.assertEqual(verdict, "documented")
        self.assertTrue(graded)
        self.assertIn("marginal row", note)
        verdict, note, _ = cmp(base, row("PASS", 1.6), derive.MARGINAL)
        self.assertEqual(verdict, "FAIL")
        self.assertIn("vctrl_final", note)


if __name__ == "__main__":
    unittest.main()
