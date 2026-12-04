"""Replay the DR-042 gates against committed option-A and passive measurements."""

import csv
import shutil
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from _fixtures import fake_pdk

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))
from harness import cli, corners, report, testbench
from harness.derived import PointView, RawFile
from harness.runner import PointResult, parse_measurements, replay_point, run_point


class LoopComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tb = testbench.load(SIM / "loop-dynamics/testbench")
        cls.loop = cls.tb.derived.module()
        cls.baseline = cls.loop._read(cls.loop.BASELINE_DIR / "loop_margins.csv")
        cls.points = corners.build_sweep_grid(
            corners.resolve_corners(cls.tb.corners), cls.tb.temperatures_c, [3.3],
            axes=cls.tb.sweeps, blocks=cls.tb.grid_blocks)
        raw = cls.loop._read(cls.loop.BASELINE_DIR.parent / cls.loop.DR042_CONTROL / "raw_measures.csv")
        by_id = {row["corner_id"]: row for row in raw}
        cls.results = [
            PointResult(point=p, status="ok", measurements={
                k: float(by_id[p.corner_id][k]) for k in cls.tb.measure_names
                if by_id[p.corner_id][k] != "not measured"
            }) for p in cls.points
        ]

    def record(self, *tables):
        with tempfile.TemporaryDirectory() as tmp:
            return report.build_record(self.tb, fake_pdk(Path(tmp) / "gf180mcuD"),
                                       self.points, self.results, "ngspice-46", SIM.parent,
                                       "replay", "", 0, derived_tables=tables)

    def test_complete_replay_and_isolated_cell_failure(self):
        control = self.loop._read(self.loop.BASELINE_DIR.parent / self.loop.DR042_CONTROL / "loop_margins.csv")
        for margins in (self.baseline, control):
            table = self.loop._dr042_table(margins)
            self.assertEqual(len(table.rows), 140)
            self.assertEqual(self.record(table)["status"], "pass")
        rows = [row.copy() for row in self.baseline]
        cell = next(r for r in rows if (float(r["f_ref_hz"]), r["n_div"], r["trim_units"])
                    == (1e6, "12", "4"))
        cell["fc_min_hz"] = str(float(cell["fc_min_hz"]) * 1.015)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            for name in ("filter_rc.csv", "loop_ac_crosscheck.csv"):
                (out / name).symlink_to(self.loop.BASELINE_DIR / name)
            with (out / "loop_margins.csv").open("w") as fp:
                writer = csv.DictWriter(fp, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
            pilot = self.loop._comparison(out, self.loop.BASELINE_RECORD.read_text())
        self.assertEqual(len(pilot), 95)
        self.assertTrue(all(r[-1] == "pass" for r in pilot))
        table = self.loop._dr042_table(rows)
        self.assertEqual(sum(r[-1] == "FAIL" for r in table.rows), 1)
        record = self.record(table)
        self.assertEqual(record["status"], "fail")
        self.assertFalse(record["checks"]["passed"])
        self.assertIn("**Overall: FAIL**", report.render_record(record, self.tb.experiment))

    def test_inclusive_crossover_bounds_and_missing_cell_column(self):
        base = dict(self.baseline[0], fc_min_hz="10000", fc_max_hz="10000")
        for bound in ("fc_min_hz", "fc_max_hz"):
            for value, verdict in (("9900", "pass"), ("10100", "pass"),
                                   ("9899.999999", "FAIL"), ("10100.000001", "FAIL")):
                with self.subTest(bound=bound, value=value):
                    rows, _ = self.loop._dr042_cells([base], [dict(base, **{bound: value})])
                    self.assertEqual(rows[0][-1], verdict)
        for value, verdict in (("24.98", "pass"), ("24.979999999", "FAIL")):
            rows, _ = self.loop._dr042_cells([dict(base, pm_min_deg="25.48")],
                                             [dict(base, pm_min_deg=value)])
            self.assertEqual(rows[0][-1], verdict)
        table = self.loop._dr042_table(self.baseline[1:])
        self.assertEqual(len(table.rows[0]), len(table.columns))
        self.assertEqual(table.rows[0][table.columns.index("verdict")], "missing")
        self.assertEqual(self.record(table)["status"], "error")

    def test_requires_filter_and_crosscheck_raw_data_from_each_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            z, t = (RawFile(name, Path(tmp) / name) for name in ("z.dat", "t.dat"))
            z.path.write_text("".join(f"{100 + i} " + "1 0 " * 6 + "\n" for i in range(10)))
            t.path.write_text("10 2 0\n100 0.2 -90\n")
            absent = RawFile("z.dat", Path(tmp) / "absent")
            empty = RawFile("t.dat", Path(tmp) / "empty")
            empty.path.touch()
            for lost_kind, coverage in (("z", "80/81"), ("d6s", "17/18")):
                with self.subTest(lost=lost_kind):
                    results = [PointResult(point=p, status="ok", raw_files={"z.dat": z, "t.dat": t})
                               for p in self.points]
                    missing = next(r for r in results if r.point.axes["run"] == lost_kind)
                    missing.raw_files = {"z.dat": absent, "t.dat": empty}
                    # A duplicate of a different point cannot replace the missing identity.
                    results.append(results[1])
                    tables = cli.build_derived_tables(self.tb, results, [])
                    table = next(t for t in tables if t.name == "dr042_cell_comparison")
                    self.assertEqual(table.verdict, "incomplete")
                    self.assertFalse(table.rows)
                    self.assertIn(coverage, " ".join(table.notes))
                    self.assertEqual(self.record(table)["status"], "error")

    def raw_replay(self, tmp, phase_shift=0.0, frequency_scale=1.0):
        control = self.loop.BASELINE_DIR.parent / self.loop.DR042_CONTROL
        impedance = self.loop._analyze().load_filter_z(control / "filter_z.csv")
        checks = {row["tag"]: row for row in self.loop._read(control / "loop_ac_crosscheck.csv")}
        results = []
        for result in self.results:
            p = result.point
            path = Path(tmp) / p.corner_id
            if p.axes["run"] == "z":
                name = "z.dat"
                curves = [impedance[p.corner.name, p.temp_c, bias] for bias in self.loop.VCTRLS]
                columns = [[f * frequency_scale for f in curves[0].f]]
                for curve in curves:
                    columns.extend(([m * frequency_scale for m in curve.mag],
                                    [ph + phase_shift for ph in curve.ph]))
                path.write_text("\n".join(" ".join(map(str, row)) for row in zip(*columns)))
            else:
                name = "t.dat"
                tag = (f"loop_{p.corner.name}_T{p.temp_c:g}_F{p.params['fref_mhz']}"
                       f"_N{p.params['ndiv']}_L{p.params['legs']}")
                fc = float(checks[tag]["fc_sim_hz"]) * frequency_scale
                phase = float(checks[tag]["pm_sim_deg"]) - 180 + phase_shift
                header = "frequency tmag tph\n" if p.axes["run"] == "d6s" else ""
                path.write_text(f"{header}{fc / 2} 2 {phase}\n{fc * 2} 0.5 {phase}\n")
            results.append(replace(result, raw_files={name: RawFile(name, path)}))

        return results

    def test_raw_replay_grades_unrounded_phase_margin(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = self.raw_replay(tmp, phase_shift=-0.149353859)
            tables = cli.build_derived_tables(self.tb, results, [])
        table = next(t for t in tables if t.name == "dr042_cell_comparison")
        cell = next(r for r in table.rows if r[:3] == ("4", "6", "4"))
        self.assertEqual(cell[-1], "FAIL")
        self.assertAlmostEqual(float(cell[4]), 69.696, places=5)
        self.assertLess(float(cell[5]), -0.5)
        self.assertEqual(self.record(*tables)["status"], "fail")

    def test_raw_replay_grades_unrounded_crossover_bounds(self):
        # Scaling both |Z| and frequency preserves |Z|/omega and scales f_c.
        # These unscaled bounds come from the first cell of the pinned raw replay.
        for bound, unscaled, candidate, sign in (
            ("min", 10784.857941797594, 10857.905, 1),
            ("max", 19835.374753267977, 19464.084, -1),
        ):
            with self.subTest(bound), tempfile.TemporaryDirectory() as tmp:
                results = self.raw_replay(tmp, frequency_scale=candidate / unscaled)
                tables = cli.build_derived_tables(self.tb, results, [])
                margins = next(t for t in tables if t.name == "loop_margins")
                comparison = next(t for t in tables if t.name == "dr042_cell_comparison")
                cell = next(r for r in comparison.rows if r[:3] == ("1", "12", "1"))
                self.assertAlmostEqual(float(margins.rows[0][margins.columns.index(f"fc_{bound}_hz")]),
                                       candidate, places=7)
                self.assertGreater(sign * float(cell[comparison.columns.index(f"d_fc_{bound}_pct")]), 1)
                self.assertEqual(cell[-1], "FAIL")
                self.assertEqual(self.record(*tables)["status"], "fail")

    def test_raw_replay_requires_usable_filters_and_crosschecks(self):
        with tempfile.TemporaryDirectory() as tmp:
            results = self.raw_replay(tmp)
            tables = cli.build_derived_tables(self.tb, results, [])
            table = next(t for t in tables if t.name == "dr042_cell_comparison")
            self.assertEqual(len(table.rows), 140)
            self.assertEqual(self.record(*tables)["status"], "pass")

            def assert_incomplete(*details):
                tables = cli.build_derived_tables(self.tb, results, [])
                table = next(t for t in tables if t.name == "dr042_cell_comparison")
                self.assertEqual(table.verdict, "incomplete")
                self.assertFalse(table.rows)
                for detail in details:
                    self.assertIn(detail, " ".join(table.notes))
                record = self.record(*tables)
                self.assertFalse(record["checks"]["passed"])
                self.assertEqual(record["status"], "error")
                self.assertIn("**Overall: ERROR**", report.render_record(record, self.tb.experiment))

            target = next(r for r in results if r.point.corner_id == "rtyp-mff-xss_27c_3.30v_z")
            original = target.raw_files["z.dat"]
            samples = original.rows()
            phase_column = 2 + 2 * self.loop.VCTRLS.index(0.9)
            nan_phase = [list(row) for row in samples]
            next(row for row in nan_phase if row[0] == 25118.9)[phase_column] = float("nan")
            for label, rows, reason in (
                ("missing phase", nan_phase, "invalid impedance sample at 25118.9 Hz"),
                ("no covered gains", [row for row in samples if row[0] <= 10000], "does not bracket"),
                ("partially covered gains", [row for row in samples if row[0] <= 100000], "does not bracket"),
            ):
                with self.subTest(label):
                    bad = Path(tmp) / "bad-filter"
                    bad.write_text("\n".join(" ".join(map(str, row)) for row in rows))
                    target.raw_files["z.dat"] = RawFile("z.dat", bad)
                    assert_incomplete("rtyp-mff-xss at 27 C, Vctrl", reason)
            target.raw_files["z.dat"] = original

            target = next(r for r in results if r.point.axes["run"] == "d6s")
            for label, trace in (
                ("no crossing", "100 5 -135\n110 4 -135\n"),
                ("missing phase", "100 2 nan\n110 0.5 -135\n"),
                ("undefined log gain", "100 2 -135\n110 0 -135\n"),
                ("extra scale column", "152101.5 2 152101.5 -113.679\n608406 0.5 608406 -113.679\n"),
                ("missing phase column", "100 2\n110 0.5\n"),
                ("ragged trace", "100 2 -135\n110 0.5\n"),
                ("nonnumeric phase", "100 2 -135\n110 0.5 invalid\n"),
                ("malformed first sample", "90 3 invalid\n100 2 -135\n110 0.5 -135\n"),
                ("nonfinite phase outside crossing", "90 3 nan\n100 2 -135\n110 0.5 -135\n"),
            ):
                with self.subTest(label):
                    bad = Path(tmp) / "bad-trace"
                    bad.write_text(trace)
                    target.raw_files["t.dat"] = RawFile("t.dat", bad)
                    assert_incomplete("17/18", "loop_rss-mss-xss_T-40_F25_N6_L1")


class PassiveComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tb = testbench.load(SIM / "devchar-passives/testbench-c2-optionb")
        cls.grid = corners.build_grid(corners.resolve_corners(cls.tb.corners),
                                      cls.tb.temperatures_c, [3.3])

    def test_historical_logs_agree_at_printed_precision_only(self):
        logs = self.tb.experiment_dir / "corners/20261204-004749-3c1f60e"
        names = [f"{quantity}_{device}" for device in ("a", "b")
                 for quantity in ("c030", "c165", "c330", "cvr")]
        with tempfile.TemporaryDirectory() as tmp:
            for point in self.grid:
                text = (logs / f"{point.corner_id}.log").read_text()
                m = parse_measurements(text, names)
                for bias in ("030", "165", "330"):
                    self.assertEqual(m[f"c{bias}_b"] / m[f"c{bias}_a"], 1.0)
                self.assertEqual((m["cvr_a"], m["cvr_b"]), (1.0, 1.0))
                result = replay_point(self.tb, point, Path(tmp), logs)
                self.assertEqual(result.status, "error")
                self.assertIn("missing or non-finite ramp samples", result.message)

    def test_ratio_uses_matching_bias_even_for_equal_independent_extrema(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ramp.dat"
            path.write_text("0 0 0 0\n1 0.30 1.04 1\n2 1.65 1 1.04\n3 3.30 1 1\n")
            point = PointView("typical", "typical", 27, 3.3,
                              raw_files={path.name: RawFile(path.name, path)})
            derived = self.tb.derived.module().derive_point(point)
        self.assertEqual(derived["vc_excess"], 0)
        self.assertGreater(derived["c2_ratio_165"], self.tb.checks["c2_ratio_165"]["max"])
        self.assertLess(derived["c2_ratio_030"], self.tb.checks["c2_ratio_030"]["min"])

    def test_interpolated_endpoints_contribute_to_both_devices_extrema(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ramp.dat"
            path.write_text("0 0.25 0.98 1.04\n1 0.35 1 1\n2 3.25 1 1\n3 3.35 1.06 0.96\n")
            point = PointView("typical", "typical", 27, 3.3,
                              raw_files={path.name: RawFile(path.name, path)})
            derived = self.tb.derived.module().derive_point(point)
        self.assertAlmostEqual(derived["imin_a"], 0.99)
        self.assertAlmostEqual(derived["imax_a"], 1.03)
        self.assertAlmostEqual(derived["imax_b"], 1.02)
        self.assertAlmostEqual(derived["imin_b"], 0.98)

    @unittest.skipUnless(shutil.which("ngspice"), "ngspice is not on PATH")
    def test_ngspice_waveform_grades_coefficient_and_both_ratio_limits(self):
        ratios = {"c2_ratio_030", "c2_ratio_165", "c2_ratio"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdk = fake_pdk(root / "gf180mcuD")
            # Exercise the real deck and harness with identical ideal capacitors
            # at the typical model's capacitance. CI needs no installed PDK.
            sections = sorted({s for p in self.grid for s in p.corner.sections})
            pdk.model_lib.write_text("".join(f".lib {s}\n.endl {s}\n" for s in sections))
            pdk.design_include.write_text("".join(
                f".subckt cap_mim_2f0_{metal}_noshield p n c_width=1 c_length=1\n"
                "Cdevice p n 1.992048604e-12\n.ends\n" for metal in ("m2m3", "m4m5")))
            controls = [run_point(self.tb, pdk, p, root / "control") for p in self.grid]
            typical = next(p for p in self.grid if p.corner.name == "typical" and p.temp_c == 27)
            for label, added, expected in (
                ("control", "", set()),
                ("upper-edge", "Cedge n_b 0 Q='1e-15*max(v(n_b)-3.299,0)^2'", {"vc_excess"}),
                ("nonlinear", "Ctest n_b 0 Q='5e-19*v(n_b)^2'", {"vc_excess"}),
                ("near-coefficient", "Ctest n_b 0 Q='1e-21*v(n_b)^2'", {"vc_excess"}),
                ("above", "Cextra n_b 0 3.98413e-14", ratios),
                ("below", "Cextra n_b 0 -3.98413e-14", ratios),
            ):
                with self.subTest(label):
                    directory = root / label
                    if added:
                        fragment = root / f"{label}.spice"
                        fragment.write_text(self.tb.netlist.read_text() + "\n" + added + "\n")
                        bench = replace(self.tb, netlist=fragment)
                        run_point(bench, pdk, typical, directory)
                    point = replay_point(self.tb, typical, root, directory)
                    self.assertIsNotNone(point)
                    self.assertEqual(point.status, "ok", point.message)
                    results = [point if r.point == typical else r for r in controls]
                    tables = cli.build_derived_tables(self.tb, results, [])
                    record = report.build_record(self.tb, pdk, self.grid, results, point.simulator,
                                                 SIM.parent, "replay", "", 0, derived_tables=tables)
                    failures = record["checks"]["failures"]
                    self.assertEqual({f["measurement"] for f in failures}, expected)
                    self.assertEqual(record["status"], "fail" if expected else "pass")
                    if expected:
                        comparison = next(t for t in tables if t.name == "c2_option_comparison")
                        row = next(r for r in comparison.rows if r[:3] == ("typical", "typical", "27"))
                        for failure in failures:
                            if failure["measurement"] in ratios:
                                self.assertLess(abs(failure["value"] - failure["limit"]), 1e-6)
                            elif label == "near-coefficient":
                                self.assertLess(failure["value"], 1e-8)
                            self.assertEqual(failure["at"], typical.corner_id)
                            self.assertEqual(float(row[comparison.columns.index(failure["measurement"])]),
                                             failure["value"])
