"""Re-derive DR-045's evidence claims from the committed tables and logs."""

import csv
import hashlib
import json
import re
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from checklib.markdown import plain, tables

SIM = ROOT / "sim"
sys.path.insert(0, str(SIM))
from harness.derived import PointView, RunView, load_module
from harness.numeric import crossings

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


def decision_text(number):
    start = f"\n**{number}. "
    end = f"\n**{number + 1}. "
    return DECISION.read_text().split(start, 1)[1].split(end, 1)[0]


def logged_delays_ps(log):
    return {
        name: Decimal(value) * PS_PER_SECOND
        for name, value in re.findall(r"^(d_fb|d_ref)\s*=\s*(\S+)", log.read_text(), re.MULTILINE)
    }


class ReferenceInputEvidence(unittest.TestCase):
    def test_open_loop_supply_sensitivity_carries_no_reference_qualifier(self):
        supply = SIM / "vco-tuning-range/testbench-supply"
        manifest = json.loads((supply / "tb.json").read_text())
        self.assertEqual(manifest["dut"], ["design/netlist/vco.spice"])
        deck = (supply / "tb_vco_supply_jitter.spice").read_text()
        self.assertRegex(deck, r"(?m)^vc vctl 0 dc 'vctrl'$")
        self.assertNotRegex(deck, r"(?i)\b(ref|fb|pfd|charge_pump)\b")

        proposal = (ROOT / "docs/chipalooza/challenge-5-proposal.md").read_text()
        sensitivity, = [
            row for table in tables(proposal) for row in table
            if table[0][0] == "Parameter" and row[0] == "Period jitter (open-loop sensitivity)"
        ]
        self.assertIn("2.51 % RMS", sensitivity[2])
        self.assertNotRegex(plain(" ".join(sensitivity)), r"(?i)\b(kd|reference|detector)\b")

        spec = (ROOT / "spec/pll.md").read_text()
        jitter, = [
            row for table in tables(spec) for row in table
            if row[:2] == ["5", "[Period jitter](#period-jitter)"]
        ]
        self.assertIn("2.51 % RMS", jitter[3])

    def test_future_verdict_notes_distinguish_grading_from_accuracy(self):
        reduction = load_module(CAMPAIGN / "testbench/derive.py")
        verdict, = [
            table for table in reduction.derive_tables(RunView(CAMPAIGN.name, (), ()))
            if table.name == "reference_input_verdict"
        ]
        notes = " ".join(verdict.notes)
        floor_ps = reduction.RESOLUTION_FLOOR_S * 1e12
        self.assertIn(f"{floor_ps:g} ps grading floor", notes)
        self.assertIn("Differential timing accuracy requires a convergence study", notes)
        self.assertIn("fixed-voltage crossing sensitivity", notes)
        self.assertIn("REF voltage perturbation", notes)

    def test_stimulus_extrema_and_manifest_guards_are_distinct(self):
        manifest = json.loads((CAMPAIGN / "testbench/tb.json").read_text())
        checks = manifest["checks"]
        period_ns = Decimal(manifest["params"]["period"].removesuffix("n"))
        edges_ns = []
        duties = []
        for log in GRID.glob("*.log"):
            measures = dict(re.findall(
                r"^(slew_ref|thigh_ref)\s*=\s*(\S+)", log.read_text(), re.MULTILINE
            ))
            edges_ns.append(Decimal(measures["slew_ref"]) * Decimal("1e9"))
            high_ns = Decimal(measures["thigh_ref"]) * Decimal("1e9")
            duties.append(100 * high_ns / period_ns)

        self.assertEqual(len(edges_ns), 288)
        decision = plain(decision_text(1))
        self.assertIn(f"{min(edges_ns):.2f}-{max(edges_ns):.2f} ns", decision)
        self.assertIn(f"{min(duties):.0f}-{max(duties):.0f} %", decision)
        duty_guard = checks["duty_ref_pct"]
        self.assertIn(f"{duty_guard['min']}-{duty_guard['max']} %", decision)
        self.assertIn(f"{checks['slew_ref']['max'] * 1e9:g} ns", decision)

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

    def test_pass_aggregate_discloses_signed_delay_misses(self):
        with (GRID / "reference_input_points.csv").open() as stream:
            points = list(csv.DictReader(line for line in stream if not line.startswith("#")))
        negative = {
            f"{p['process']}/{p['temp_c']}C/{p['vdd_v']}V"
            for p in points
            if p["phase"] == "p0" and float(p["d_ref_s"]) < 0
        }
        passing = {c for c, row in verdict_rows().items() if row["verdict"] == "pass"}
        self.assertEqual((len(passing), len(negative & passing)), (44, 7))
        self.assertEqual(len(passing - negative), 37)
        self.assertIn("37 corners both pass", plain(DECISION.read_text()))
        for name in ("sim/README.md", "sim/CHARACTERIZATION.md",
                     "docs/chipalooza/challenge-5-proposal.md"):
            with self.subTest(name=name):
                text = (ROOT / name).read_text()
                self.assertNotRegex(text, r"44 of 45 corners pass the deck")

    def test_zero_offset_secant_does_not_bracket_charge_balance(self):
        with (GRID / "reference_input_points.csv").open() as stream:
            charge = {
                p["phase"]: Decimal(p["qnet_c"])
                for p in csv.DictReader(line for line in stream if not line.startswith("#"))
                if (p["process"], p["temp_c"], p["vdd_v"], p["waveform"])
                == ("typical", "27", "3.30", "ideal")
            }
        self.assertLess(charge["pm200"], 0)
        self.assertLess(charge["pp200"], 0)
        derive = (CAMPAIGN / "testbench/derive.py").read_text()
        self.assertNotIn("bandwidth and stability depend on", derive)

    def test_duty_shifts_against_unfloored_limits(self):
        limits_ps = []
        comparisons = 0
        rows = verdict_rows()
        self.assertEqual(len(rows), 45)
        for corner, row in rows.items():
            process, temp, supply = corner.lower().split("/")
            prefix = f"{process}_{temp}_{supply}"
            ideal = logged_delays_ps(GRID / f"{prefix}_wideal_p0.log")["d_ref"]
            limits_ps.append(abs(ideal) / 100)
            for duty in (30, 70):
                with self.subTest(corner=corner, duty=duty):
                    delay = logged_delays_ps(GRID / f"{prefix}_wd{duty}_p0.log")["d_ref"]
                    shift = Decimal(row[f"shift_duty{duty}_s"]) * PS_PER_SECOND
                    self.assertEqual(delay - ideal, shift)
                    self.assertEqual(shift, 0)
                    comparisons += 1

        self.assertLess(max(limits_ps), 5)
        limits = f"{min(limits_ps):.3f}-{max(limits_ps):.3f} ps"
        spec = (ROOT / "spec/pll.md").read_text()
        duty_row, = (line for line in spec.splitlines() if line.startswith("| Duty cycle |"))
        decision = decision_text(1)
        for statement in (plain(duty_row), plain(decision)):
            self.assertIn(limits, statement)
            self.assertIn("5 ps grading floor", statement.lower())
            self.assertIn("printed", statement.lower())
            self.assertIn("differential timing", statement.lower())
            self.assertIn("unfloored duty criterion remains open", statement.lower())

        characterization = (SIM / "CHARACTERIZATION.md").read_text()
        pending, = (line for line in characterization.splitlines()
                    if line.startswith("| Reference input — thresholds/edge-rate sweep"))
        self.assertIn(f"All {comparisons} duty comparisons have equal printed delays", pending)
        self.assertIn("Differential timing accuracy is unestablished", pending)
        self.assertIn("5 ps grading floor", pending)
        self.assertIn("unfloored criterion remains open", pending)

    def test_combined_limits_are_one_variant_within_the_measured_extrema(self):
        rows = verdict_rows()
        shifts = [
            Decimal(value) for row in rows.values()
            for name, value in row.items() if name.startswith("shift_") and value
        ]
        self.assertEqual(len(shifts), 45 * 5 - 2)
        extrema = f"{min(shifts) * Decimal('1e9'):.4f} to {max(shifts) * Decimal('1e9'):+.4f} ns"
        corner = rows["ff/125C/2.97V"]
        edge = Decimal(corner["shift_edge5ns_s"]) * PS_PER_SECOND
        combined = Decimal(corner["shift_worst_s"]) * PS_PER_SECOND
        self.assertGreater(abs(edge), abs(combined))
        anchor = logged_delays_ps(GRID / "ff_125c_2.97v_wideal_p0.log")["d_ref"]
        self.assertEqual(logged_delays_ps(GRID / "ff_125c_2.97v_wedge_p0.log")["d_ref"] - anchor, edge)
        self.assertEqual(logged_delays_ps(GRID / "ff_125c_2.97v_wworst_p0.log")["d_ref"] - anchor, combined)

        manifest = json.loads((CAMPAIGN / "testbench/tb.json").read_text())
        erratum = manifest["methodology"][0]
        self.assertIn(extrema, erratum)
        self.assertIn(f"{edge:+.3f} ps", erratum)
        self.assertIn(f"{combined:+.3f} ps", erratum)
        self.assertIn("tested combination of limits",
                      manifest["sweeps"]["w"]["points"]["wworst"]["description"])
        decision = plain(decision_text(1), minus_is_dash=True)
        self.assertIn(extrema, decision)
        self.assertIn(f"{edge:+.3f} ps", decision)
        self.assertIn(f"{combined:+.3f} ps", decision)
        self.assertIn("across all measured zero-offset waveform variants", decision)

        # Exercise the live reduction at a corner where the edge-only shift
        # exceeds the combined-limit shift, using the recorded delays.
        points = []
        for log in GRID.glob("ff_125c_2.97v_*_p0.log"):
            wave = log.stem.split("_")[-2]
            measures = {name: float(delay / PS_PER_SECOND)
                        for name, delay in logged_delays_ps(log).items()}
            points.append(PointView("ff", log.stem, 125, 2.97,
                                    axes={"w": wave, "p": "p0"}, measurements=measures))
        reduction = load_module(CAMPAIGN / "testbench/derive.py")
        verdict, = [table for table in reduction.derive_tables(RunView(CAMPAIGN.name, (), tuple(points)))
                    if table.name == "reference_input_verdict"]
        largest = float(edge / PS_PER_SECOND)
        self.assertIn(f"largest measured absolute shift {largest:.4g} s across the waveform variants",
                      verdict.description)

    def test_live_frequency_scope_matches_the_manifest_period(self):
        manifest = json.loads((CAMPAIGN / "testbench/tb.json").read_text())
        period_ns = Decimal(manifest["params"]["period"].removesuffix("n"))
        ramp_ns = Decimal(manifest["sweeps"]["w"]["points"]["wedge"]["params"]["trf"].removesuffix("n"))
        edge_ns = ramp_ns * Decimal("0.8")
        self.assertEqual(period_ns, 40)
        self.assertEqual(edge_ns, 5)
        self.assertEqual(100 * edge_ns / period_ns, Decimal("12.5"))
        self.assertEqual(100 * edge_ns / 1000, Decimal("0.5"))
        deck = (CAMPAIGN / "testbench/tb_reference_input_contract.spice").read_text()
        frequency = manifest["methodology"][-1]
        for statement in (frequency, deck):
            self.assertIn("12.5 %", statement)
            self.assertIn("0.5 %", statement)
            self.assertIn("25 MHz only", statement)
        self.assertIn("Duty is a fraction of the period and the level limits are voltages", frequency)

    def test_ramp_crossing_estimate_uses_only_the_applied_waveform(self):
        rows = verdict_rows()
        estimates = {}
        with (GRID / "reference_input_points.csv").open() as stream:
            points = csv.DictReader(line for line in stream if not line.startswith("#"))
            for point in points:
                if (point["waveform"], point["phase"]) != ("worst", "p0"):
                    continue
                corner = f"{point['process']}/{point['temp_c']}C/{point['vdd_v']}V"
                # A linear 10-90 % edge traverses 80 % of the 0.6 VDD swing.
                swing = Decimal("0.6") * Decimal(point["vdd_v"])
                inverse_slope = Decimal(point["slew_ref_s"]) / (Decimal("0.8") * swing)
                reported = Decimal(rows[corner]["dtdv_worst_s_per_v"])
                self.assertEqual(reported, Decimal(f"{inverse_slope:.6g}"), corner)
                estimates[corner] = reported

        self.assertEqual(rows.keys() - estimates.keys(), {"fs/125C/3.30V"})
        self.assertEqual(rows["fs/125C/3.30V"]["dtdv_worst_s_per_v"], "")
        ns_per_v = [value * Decimal("1e9") for value in estimates.values()]
        span = f"{min(ns_per_v):.3f}-{max(ns_per_v):.3f} ns/V"
        decision = decision_text(2)
        self.assertIn(span, plain(decision))

    def test_source_quality_claim_is_limited_to_the_open_loop_bench(self):
        snapshot = CAMPAIGN / "netlist-snapshots" / f"{GRID.name}.spice"
        deck = snapshot.read_text()
        self.assertRegex(deck, r"(?m)^vfb\s+fb\s+0\s+pulse\(")
        self.assertRegex(deck, r"(?m)^vctrl\s+vctrl_src\s+0\s+dc\s+'vctrl'$")
        record = (CAMPAIGN / "records" / f"{GRID.name}.md").read_text()
        digest, = re.findall(r"composed SHA-256 `([0-9a-f]{64})`", record)
        # The harness prepends an informational header outside the digest.
        _, composed = snapshot.read_bytes().split(b"\n\n", 1)
        self.assertEqual(hashlib.sha256(composed).hexdigest(), digest)

        live = (CAMPAIGN / "testbench/tb_reference_input_contract.spice").read_text()
        self.assertIn("This measures open-loop UP timing", live)
        self.assertIn("where net charge per cycle balances", live)
        self.assertIn("locked-phase displacement under", live)
        self.assertIn("remains open under #499", live)

        spec = (ROOT / "spec/pll.md").read_text()
        self.assertNotIn("Ideal reference only", spec)
        for number, miss, issue in (("7", "−49.69 dBc", "#1255"), ("9", "1.049 ns", "#1256")):
            row, = (line for line in spec.splitlines() if line.startswith(f"| {number} | ["))
            disclosed = row.split("**Disclosed miss", 1)[1]
            self.assertIn(miss, disclosed)
            self.assertIn(issue, disclosed)
        self.assertIn("net charge per cycle balances", plain(decision_text(2)))
        owed, = [
            line for line in spec.split("## Verification owed", 1)[1].splitlines()
            if line.startswith("| [Reference input]") and "reference-input-contract" in line
        ]
        self.assertIn("perturb REF voltage", owed)
        self.assertIn("`UP` timing", owed)
        self.assertIn("numeric reference-jitter limit stays unowned", owed)

    def test_static_phase_miss_is_scoped_to_the_dr012_configuration(self):
        grid = SIM / "supply-sensitivity/corners/20260901-155456-46b92f8"
        source = (grid / "supply_steady.csv").read_text().splitlines()
        sample, = [
            row for row in csv.DictReader(line for line in source if not line.startswith("#"))
            if (row["bundle"], row["temp_c"], row["vdd_v"], row["band"])
            == ("typical", "-40", "3.63", "6")
        ]
        phase_ns = Decimal(sample["phi_b_s"]) * Decimal("1e9")
        self.assertGreater(phase_ns, 1)
        pin, = [line.split()[-1] for line in source if line.startswith("# pdk_open_pdks_hash:")]
        snapshot = SIM / f"supply-sensitivity/netlist-snapshots/{grid.name}.spice"
        self.assertIn("cap_mim_2f0_m2m3_noshield", snapshot.read_text())

        spec = (ROOT / "spec/pll.md").read_text()
        row_nine, = (line for line in spec.splitlines() if line.startswith("| 9 | [Lock time]"))
        scope = spec.split("**Scope of the 1 ns comparison", 1)[1].split("\n\n", 1)[0]
        proposal = (ROOT / "docs/chipalooza/challenge-5-proposal.md").read_text()
        proposal_row, = (line for line in proposal.splitlines()
                         if line.startswith("| Lock time (small-signal settling) | < 100 µs"))
        for name, disclosure in (
            ("row 9", row_nine), ("reference input", scope),
            ("proposal", proposal_row), ("DR-045", decision_text(1)),
        ):
            with self.subTest(name=name):
                statement = plain(disclosure)
                for detail in (f"{phase_ns:.3f} ns", pin[:7], "M2/M3", "band 6", "DR-012"):
                    self.assertIn(detail, statement)
                self.assertRegex(statement, r"current[^.]+(?:open|pending)[^.]+reviewed baseline")
                self.assertIn("#1256", statement)

    def test_charge_resolution_is_qualified_without_per_cycle_figures(self):
        # The shipped bench integrates one window, so DR-045 may not quote
        # per-cycle charge figures.
        decision = plain(decision_text(2))
        self.assertIn("gives no per-cycle charge", decision)
        self.assertNotIn("per-cycle-probe", decision_text(2))
        owed, = [
            line for line in (ROOT / "spec/pll.md").read_text().splitlines()
            if line.startswith("| [Reference input]") and "reference-input-contract" in line
        ]
        self.assertIn("linear ramp", owed)
        self.assertNotIn("worst legal slope", owed)

        manifest = json.loads((CAMPAIGN / "testbench/tb.json").read_text())
        methodology = " ".join(manifest["methodology"])
        self.assertIn("integration convention", methodology)
        self.assertIn("Charge comparability requires a charge convergence study", methodology)
        self.assertIn("cross-version quarantine applies to both `qnet` and `qnet2`", methodology)
        self.assertIn("qualifies only the six pilot `d_ref` measurements", methodology)
        reduction = load_module(CAMPAIGN / "testbench/derive.py")
        points, = [table for table in reduction.derive_tables(RunView(CAMPAIGN.name, (), ()))
                   if table.name == "reference_input_points"]
        notes = " ".join(points.notes)
        self.assertIn("Charge comparability requires convergence", notes)
        self.assertIn("DR-028's quarantine covers qnet, qnet2", notes)
        self.assertIn("six pilot d_ref measurements only", notes)

    def test_threshold_model_signs_at_combined_limits(self):
        rows = verdict_rows()
        shifts = {}
        for corner, row in rows.items():
            if row["shift_worst_s"]:
                measured = Decimal(row["shift_worst_s"])
                predicted = measured - Decimal(row["vth_model_resid_s"])
                shifts[corner] = (measured, predicted)

        reversals = sum(measured * predicted < 0 for measured, predicted in shifts.values())
        decision_one = decision_text(1)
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

    def test_startup_states_in_batch_logs(self):
        high_points = set()
        logs = list(GRID.glob("*.log"))
        self.assertEqual(len(logs), 288)
        for log in logs:
            with self.subTest(point=log.stem):
                text = log.read_text()
                initial = dict(re.findall(r"^(vdd|up|dn)[ \t]+(\S+)$", text, re.MULTILINE))
                midrail = float(initial["vdd"]) / 2
                self.assertLess(float(initial["dn"]), midrail)
                up_high = float(initial["up"]) > midrail
                if up_high:
                    high_points.add(log.stem)
                for measure in ("d_ref", "width_up"):
                    measured = re.search(rf"^{measure}\s*=", text, re.MULTILINE)
                    self.assertEqual(measured is None, up_high, measure)
        self.assertEqual(high_points, {"fs_125c_3.30v_wlevel_p0", "fs_125c_3.30v_wworst_p0"})

    def test_startup_response_on_third_ref_edge(self):
        diagnostics = CAMPAIGN / "diagnostics"
        with (diagnostics / "20261221-fs-startup.csv").open() as stream:
            traces = list(csv.DictReader(stream))
        with (diagnostics / "20261225-fs-ic-pinned.csv").open() as stream:
            pinned_ps = {r["point"]: float(r["d_ref_s"]) * 1e12 for r in csv.DictReader(stream)}

        for wave, expected_ps in (("wlevel", 388.3), ("wworst", 4.5)):
            with self.subTest(wave=wave):
                trace = [row for row in traces if row["waveform"] == wave]
                t = [float(row["time_ns"]) for row in trace]
                ref = [float(row["ref_v"]) for row in trace]
                up = [float(row["up_v"]) for row in trace]
                self.assertEqual((t[0], t[-1]), (0, 140))
                self.assertGreater(up[0], 1.65)
                ref_rises = crossings(t, ref, 1.65)
                self.assertEqual([round(x, 3) for x in ref_rises], [20.1, 60.1, 100.1])
                first_fall = crossings(t, up, 1.65, falling=True)[0]
                self.assertEqual(round(first_fall, 2), 22.32)
                up_rises = crossings(t, up, 1.65)
                self.assertEqual(len(up_rises), 2)
                for t_up, t_ref in zip(up_rises, ref_rises[1:]):
                    self.assertEqual(round((t_up - t_ref) * 1000, 1), expected_ps)
                third_delay_ps = (up_rises[-1] - ref_rises[-1]) * 1000
                self.assertAlmostEqual(third_delay_ps, pinned_ps[f"fs_125c_3.30v_{wave}_p0"],
                                       delta=0.002)  # 2 fs between local diagnostics

    def test_feedback_control_includes_logs_missing_reference_delay(self):
        feedback = {}
        complete = set()
        points = []
        failed_points = []
        for log in GRID.glob("fs_125c_3.30v_*_p0.log"):
            waveform = log.stem.split("_")[-2]
            measures = logged_delays_ps(log)
            feedback[waveform] = measures["d_fb"]
            point = PointView(
                "fs", log.stem, 125, 3.30,
                axes={"w": waveform, "p": "p0"},
                measurements={name: float(delay / PS_PER_SECOND)
                              for name, delay in measures.items()},
            )
            if "d_ref" in measures:
                complete.add(waveform)
                points.append(point)
            else:
                failed_points.append(point)

        self.assertEqual(set(feedback) - complete, {"wlevel", "wworst"})
        deviations = {wave: abs(delay - feedback["wideal"]) for wave, delay in feedback.items()}
        published = Decimal(verdict_rows()["fs/125C/3.30V"]["dfb_dev_max_s"]) * PS_PER_SECOND
        self.assertEqual(published, max(deviations[wave] for wave in complete))
        reduction = load_module(CAMPAIGN / "testbench/derive.py")
        run = RunView(CAMPAIGN.name, (), tuple(points), failed_points=tuple(failed_points))
        verdict, = [table for table in reduction.derive_tables(run)
                    if table.name == "reference_input_verdict"]
        row, = verdict.rows
        maximum = Decimal(row[verdict.columns.index("dfb_dev_max_s")]) * PS_PER_SECOND
        self.assertEqual(maximum, published)
        note, = (note for note in verdict.notes if note.startswith("dfb_dev_max_s:"))
        self.assertIn("successful zero-offset waveform runs", note)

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


class PhaseTransferStatementTests(unittest.TestCase):
    """Spec and proposal wording tied to the current phase-transfer record."""

    CAMPAIGN = SIM / "reference-phase-transfer"
    RECORD_ID = "20261120-151718-d0000b5"

    def logs(self):
        found = sorted((self.CAMPAIGN / "corners" / self.RECORD_ID).glob("*.log"))
        self.assertEqual(len(found), 10)
        return found

    def measure(self, log, name):
        value, = re.findall(rf"^{name}\s*=\s*(\S+)", log.read_text(), re.MULTILINE)
        return Decimal(value)

    def test_proposal_quotes_the_current_record(self):
        record = (self.CAMPAIGN / "records" / f"{self.RECORD_ID}.md").read_text()
        rolloff, = [
            table for table in tables(record)
            if table[0][:2] == ["corner-id", "d_fast"]
        ]
        below = [-Decimal(row[4]) for row in rolloff[1:]]
        proposal = (ROOT / "docs/chipalooza/challenge-5-proposal.md").read_text()
        row, = (line for line in proposal.splitlines()
                if line.startswith("| Reference input | 1–25 MHz CMOS"))
        text = plain(row)
        self.assertIn(f"{min(below):.1f} … {max(below):.1f} dB below", text)
        self.assertNotIn("at one frequency", text)
        self.assertLess(text.index("Historical:"), text.index("21.6 … 32.7 dB"))

    def test_lock_readings_ran_at_trim_code_8(self):
        for log in self.logs():
            with self.subTest(log=log.name):
                text = log.read_text()
                levels = [
                    Decimal(re.findall(rf"^ldt{bit}\s+(\S+)", text, re.MULTILINE)[0])
                    for bit in range(4)
                ]
                self.assertEqual([level > 0 for level in levels],
                                 [False, False, False, True])

    def test_residual_is_compared_with_the_floor_per_corner(self):
        above = set()
        for log in self.logs():
            if not log.name.startswith("stp_"):
                continue
            control = log.with_name("ctl_" + log.name[len("stp_"):])
            # d(t) = phi_stp(t) - phi_ctl(t), at the pairing and late instants.
            floor, late = (
                self.measure(log, "s" + name) - self.measure(control, "c" + name)
                for name in ("phi_pre", "phi_post")
            )
            if abs(late) > abs(floor):
                above.add(log.name.split("_")[1])
        self.assertEqual(above, {"fs", "sf"})
        spec = plain((ROOT / "spec/pll.md").read_text())
        self.assertNotIn("no larger than the differential", spec)
