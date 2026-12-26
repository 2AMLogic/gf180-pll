"""Re-derive DR-045's evidence claims from the committed tables and logs."""

import csv
import re
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from checklib.markdown import plain, tables

SIM = ROOT / "sim"
CAMPAIGN = SIM / "reference-input-contract"
GRID = CAMPAIGN / "corners/20261221-053627-de47ed5"
DECISION = next((ROOT / "spec/decision-records").glob("DR-045-*.md"))
PS_PER_SECOND = Decimal("1e12")


def verdict_rows():
    with (GRID / "reference_input_verdict.csv").open() as stream:
        return {
            row["corner"]: row
            for row in csv.DictReader(line for line in stream if not line.startswith("#"))
        }


def logged_delays_ps(log):
    return {
        name: Decimal(value) * PS_PER_SECOND
        for name, value in re.findall(r"^(d_fb|d_ref)\s*=\s*(\S+)", log.read_text(), re.MULTILINE)
    }


class ReferenceInputEvidence(unittest.TestCase):
    def test_spec_attributes_build_by_job_id(self):
        note = (SIM / "BATCH-EXECUTOR-IDENTITY-2026-12-21.md").read_text()
        job_tables = [table for table in tables(note) if table[0][:2] == ["point", "job id"]]
        pilot, = [table[1:] for table in job_tables if "`d_ref` (s)" in table[0]]
        grid, = [table[1:] for table in job_tables if "banner" in table[0]]
        pilot_ids = {row[1] for row in pilot}
        grid_ids = {row[1] for row in grid}
        self.assertEqual(len(pilot_ids), 6)
        self.assertEqual(len(grid_ids), 288)
        self.assertTrue({row[0] for row in pilot} <= {row[0] for row in grid})

        # Only the pilot IDs accompany retained build details. Joining on the
        # coordinate here would falsely credit six grid jobs with those details.
        retained = len(pilot_ids & grid_ids)
        spec = (ROOT / "spec/pll.md").read_text().splitlines()
        for row in ("| 2 | [Reference input]", "| Levels |", "| Edge rate |", "| Duty cycle |"):
            with self.subTest(row=row):
                cell, = [line for line in spec if line.startswith(row)]
                self.assertRegex(cell, rf"\b{retained} of {len(grid_ids)} grid jobs\b")

    def test_charge_comparison_uses_every_waveform_and_its_own_grid_log(self):
        probe = CAMPAIGN / "diagnostics/20261225-qnet-per-cycle-probe.csv"
        expected = {}
        fc_per_coulomb = Decimal("1e15")
        with probe.open() as stream:
            for row in csv.DictReader(stream):
                wave = row["waveform"]
                cycle1 = Decimal(row["qcycle_60_100ns_c"])
                cycle2 = Decimal(row["qcycle_100_140ns_c"])
                difference = abs(cycle1 - cycle2) * fc_per_coulomb
                average = Decimal(row["qall_60_140ns_c"]) * fc_per_coulomb / 2
                log = (GRID / f"ff_-40c_3.30v_{wave}_p0.log").read_text()
                qnet, = re.findall(r"^qnet\s*=\s*(\S+)", log, re.MULTILINE)
                printed_charge = Decimal(qnet)
                grid_charge = printed_charge * fc_per_coulomb
                matching_digits = 0
                for digits in range(1, len(printed_charge.as_tuple().digits) + 1):
                    precision = f".{digits}g"
                    if Decimal(format(average, precision)) == Decimal(format(grid_charge, precision)):
                        matching_digits = digits
                expected[wave] = (difference, average, grid_charge, matching_digits)
        self.assertEqual(set(expected), {"wideal", "wd30", "wd70"})

        decision = DECISION.read_text()
        comparison, = [table for table in tables(decision) if table[0][0] == "REF waveform"]
        actual = {
            plain(wave): tuple(Decimal(plain(n, minus_is_dash=True)) for n in values)
            for wave, *values in comparison[1:]
        }
        self.assertEqual(actual, expected)
        max_difference = max(values[0] for values in expected.values())
        self.assertIn(f"{max_difference:f} fC", decision)

    def test_threshold_model_signs_at_combined_limits(self):
        rows = verdict_rows()
        shifts = {}
        for corner, row in rows.items():
            if row["shift_worst_s"]:
                measured = Decimal(row["shift_worst_s"])
                predicted = measured - Decimal(row["vth_model_resid_s"])
                shifts[corner] = (measured, predicted)

        reversals = sum(measured * predicted < 0 for measured, predicted in shifts.values())
        decision_one = DECISION.read_text().split("## Decision", 1)[1].split("**2.", 1)[0]
        text = plain(decision_one, minus_is_dash=True)
        self.assertIn(f"opposite signs at {reversals} of {len(shifts)} measured corners", text)
        measured, predicted = shifts["typical/27C/3.30V"]
        self.assertIn(f"predicts {predicted * PS_PER_SECOND:+.3f} ps", text)
        self.assertIn(f"measured shift is {measured * PS_PER_SECOND:+.3f} ps", text)

        corner = "fs/125C/3.63V"
        ideal = Decimal(rows[corner]["d_ref_ideal_s"])
        _, predicted = shifts[corner]
        delay = logged_delays_ps(GRID / "fs_125c_3.63v_wworst_p0.log")["d_ref"]
        self.assertIn(f"delay of {(ideal + predicted) * PS_PER_SECOND:+.1f} ps", text)
        self.assertIn(f"log measures {delay:+.1f} ps", text)

    def test_feedback_control_includes_logs_missing_reference_delay(self):
        feedback = {}
        complete = set()
        for log in GRID.glob("fs_125c_3.30v_*_p0.log"):
            waveform = log.stem.split("_")[-2]
            measures = logged_delays_ps(log)
            feedback[waveform] = measures["d_fb"]
            if "d_ref" in measures:
                complete.add(waveform)

        self.assertEqual(set(feedback) - complete, {"wlevel", "wworst"})
        deviations = {wave: abs(delay - feedback["wideal"]) for wave, delay in feedback.items()}
        published = Decimal(verdict_rows()["fs/125C/3.30V"]["dfb_dev_max_s"]) * PS_PER_SECOND
        self.assertEqual(published, max(deviations[wave] for wave in complete))

        table, = [
            table for table in tables(DECISION.read_text()) if table[0][0] == "Feedback control sample"
        ]
        samples = {"Published complete points": complete, "All feedback logs": feedback}
        self.assertCountEqual([row[0] for row in table[1:]], samples)
        for label, count, waveform, deviation in table[1:]:
            sample = samples[label]
            largest = max(sample, key=deviations.__getitem__)
            self.assertEqual(int(count), len(sample))
            self.assertEqual(plain(waveform), largest)
            self.assertEqual(Decimal(deviation), deviations[largest])
