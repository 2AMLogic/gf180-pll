"""The supply-sensitivity batch-manifest port, graded against the frozen records.

`sim/supply-sensitivity` was a `run.sh`/`report.sh` campaign until #828 ported
it to the harness.  The port's claim is "same testbench, corner grid and
settings", and these tests hold it to that without a simulator: the frozen
records' committed per-corner logs are replayed through the ported reductions,
and the committed legacy CSVs must come back out.

No PDK, no ngspice, no network: every input is a committed file.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))
sys.path.insert(0, str(SIM / "tests"))

from _fixtures import fake_pdk  # noqa: E402
from harness import artifacts, batch, runner  # noqa: E402
from harness import testbench as tb_mod  # noqa: E402
from harness.cli import _adopt_stored_points, build_derived_tables  # noqa: E402
from harness.derived import DerivedSpec, JoinTable, load_module  # noqa: E402
from harness.execution import DeckRun  # noqa: E402
from harness.runner import parse_measurements  # noqa: E402
from test_artifact_manifests import MERGE_KLT  # noqa: E402
from test_execution_backend import _FakeTransport, _config  # noqa: E402

EXP = SIM / "supply-sensitivity"
TB = EXP / "testbench"
op = load_module(TB / "op_points.py")
campaign = load_module(TB / "campaign.py")
steady = load_module(TB / "derive.py")
vpre = load_module(TB.parent / "testbench-vpre" / "derive.py")
dyn = load_module(TB.parent / "testbench-dyn" / "derive.py")
repin = load_module(TB / "repin_delta.py")
provenance = load_module(TB / "job_provenance.py")

FROZEN = "20260901-155456-46b92f8"
FROZEN_TRIMMED = "20260920-180604-0f91a9b"
CORNERS = EXP / "corners"

#: `run.sh --op-table` at the committed VCO record: bundle, temp, rule band,
#: Vctrl at 2.97 / 3.30 / 3.63 V for f_out = 100 MHz.
LEGACY_RULE_TABLE_100M = (
    ("typical", -40, 6, 0.9845, 1.2468, 1.4761),
    ("typical", 27, 5, 1.7999, 2.1682, 2.4994),
    ("typical", 125, 5, 1.5657, 1.8831, 2.1820),
    ("ff", -40, 6, 1.1300, 1.3519, 1.5478),
    ("ff", 27, 5, 1.9666, 2.2945, 2.5954),
    ("ff", 125, 5, 1.7308, 2.0214, 2.2894),
    ("ss", -40, 5, 1.7953, 2.2246, 2.6430),
    ("ss", 27, 5, 1.6008, 1.9884, 2.3581),
    ("ss", 125, 5, 1.3673, 1.7082, 2.0340),
    ("fs", -40, 6, 0.9800, 1.2283, 1.4499),
    ("fs", 27, 5, 1.7592, 2.1113, 2.4426),
    ("fs", 125, 5, 1.5407, 1.8500, 2.1421),
    ("sf", -40, 6, 0.9890, 1.2627, 1.4951),
    ("sf", 27, 5, 1.8402, 2.2100, 2.5474),
    ("sf", 125, 5, 1.5872, 1.9112, 2.2117),
)
#: The same table at f_out = 50 MHz for the power split's one cell.
LEGACY_RULE_TABLE_50M_TYPICAL_27 = (4, 1.5025, 1.7949, 2.0566)

DYN_LOGS = {  # log stem -> profile
    "dyn": "dflt", "dynx": "xhi", "dynend": "xend",
}


def _legacy_names(deck: str) -> tuple[str, ...]:
    """Every `.meas tran <name>` the legacy deck declares, in order."""
    return tuple(re.findall(r"^\.meas tran (\w+)", (TB / deck).read_text(), flags=re.MULTILINE))


STEADY_NAMES = _legacy_names("tb_supply_lock.sp")
DYN_NAMES = _legacy_names("tb_supply_dyn.sp")

def _legacy_logs(record: str, pattern: str) -> list[Path]:
    return sorted(CORNERS.joinpath(record).glob(pattern))


def _header_params(log: Path) -> dict[str, str]:
    header = log.read_text(errors="replace").split("\n.end")[0]
    return dict(line[len(".param "):].split("=", 1) for line in header.splitlines()
                if line.startswith(".param ") and "=" in line)


def _legacy_point(log: Path, names: tuple[str, ...], axes: dict | None = None) -> SimpleNamespace:
    """A PointView-shaped object rebuilt from one committed legacy log."""
    params = _header_params(log)
    libs = re.search(r'sm141064\.ngspice" (\S+)', log.read_text(errors="replace"))
    bundle = libs.group(1) if bundle_is_named(libs) else "typical"
    temp = int(float(params["sim_temp"]))
    return SimpleNamespace(
        corner=bundle, corner_id=log.stem, temp_c=temp, vdd=float(params["vsup"]),
        axes=axes or {}, params=params,
        measurements=parse_measurements(log.read_text(errors="replace"), list(names)),
    )


def bundle_is_named(match) -> bool:
    return bool(match and match.group(1) not in ("res_typical", "moscap_typical", "mimcap_typical"))


def _csv(path: Path) -> list[dict[str, str]]:
    with path.open() as handle:
        return list(csv.DictReader(line for line in handle if not line.startswith("#")))


def _table(tables, name):
    return next(t for t in tables if t.name == name)


def _rows(table) -> list[dict[str, str]]:
    return [dict(zip(table.columns, row)) for row in table.rows]


def _assert_close(test: unittest.TestCase, got: str, want: str, rtol: float = 2e-3, msg: str = "") -> None:
    """Legacy CSVs carry 4 significant digits; compare as numbers, loosely."""
    test.assertEqual(got != "nan", want != "nan", msg)
    if got == "nan":
        return
    g, w = float(got), float(want)
    test.assertAlmostEqual(g, w, delta=max(abs(w) * rtol, abs(w) * 1e-6, 1e-18), msg=msg)


def _run_view(points, joins=None) -> SimpleNamespace:
    """A RunView-shaped object: the points, and ``join(alias)`` over the joins."""
    joins = joins or {}
    return SimpleNamespace(points=tuple(points), failed_points=(), joins=joins, join=joins.__getitem__)


def _ld_join() -> dict[str, JoinTable]:
    path = SIM / "lock-detector" / "corners" / "20260919-002812-1b12179" / "raw_measures.csv"
    rows = _csv(path)
    return {"ld_raw": JoinTable(alias="ld_raw", path=path, columns=tuple(rows[0]), rows=tuple(rows))}


# --------------------------------------------------------------------------
# the operating-point table and the manifests
# --------------------------------------------------------------------------

class TestOperatingPointTable(unittest.TestCase):

    def test_the_rule_table_is_the_legacy_derive_op_points_output(self):
        table = op.op_table(100e6)
        for bundle, temp, band, v297, v330, v363 in LEGACY_RULE_TABLE_100M:
            row = table[(bundle, temp)]
            self.assertEqual(row["rule"], band, f"{bundle}/{temp}")
            for got, want in zip(row["vctrl"][band], (v297, v330, v363)):
                self.assertAlmostEqual(got, want, places=4, msg=f"{bundle}/{temp}")

    def test_the_power_split_cell_is_the_legacy_output_too(self):
        row = op.op_table(50e6)[("typical", 27)]
        band, v297, v330, v363 = LEGACY_RULE_TABLE_50M_TYPICAL_27
        self.assertEqual((row["rule"], row["heuristic"]), (band, band))
        for got, want in zip(row["vctrl"][band], (v297, v330, v363)):
            self.assertAlmostEqual(got, want, places=4)

    def test_the_frozen_bands_are_every_predecessor_log_header(self):
        result = subprocess.run([sys.executable, str(TB / "op_points.py")],
                                capture_output=True, text=True, check=True)
        self.assertIn("all 51 committed predecessor band codes", result.stdout)

    def test_successor_manifests_generate_from_a_checkout_without_tb_json(self):
        with tempfile.TemporaryDirectory() as directory:
            sim = Path(directory)
            exp = sim / EXP.name
            exp.mkdir()
            (sim / "vco-tuning-range").symlink_to(SIM / "vco-tuning-range", target_is_directory=True)
            (exp / "corners").symlink_to(CORNERS, target_is_directory=True)
            for source in (TB, EXP / "testbench-dyn", EXP / "testbench-vpre"):
                shutil.copytree(source, exp / source.name, ignore=shutil.ignore_patterns("__pycache__"))
            # The successor manifests land with the grid records; the fixture
            # is a checkout without them, so the static manifests must suffice.
            for folder in ("testbench", "testbench-dyn"):
                (exp / folder / "tb.json").unlink(missing_ok=True)
            cal = exp / "vctrl_cal.csv"
            with cal.open("w", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(("corner_id", "bundle", "temp_c", "vdd_v", "fref_hz", "vctrl_cal_v"))
                for row in op.vpre_points():
                    # Identical clamped solves are valid, even in the same band at different trims.
                    writer.writerow([row[key] for key in ("id", "bundle", "temp", "vdd", "fref")] + [2.95])

            script = exp / "testbench" / "op_points.py"
            for option, folder, points, legacy in (
                ("--emit-steady", "testbench", 52, "tb_supply_lock.sp"),
                ("--emit-dyn", "testbench-dyn", 9, "tb_supply_dyn.sp"),
            ):
                with self.subTest(folder=folder):
                    target = exp / folder
                    self.assertFalse((target / "tb.json").exists())
                    result = subprocess.run([sys.executable, str(script), option, "--vctrl-cal", str(cal), "--write"],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    manifest = tb_mod.load(target)
                    grid = manifest.declared_grid()
                    self.assertEqual(len(grid), points)
                    for point in grid:
                        self.assertEqual(campaign.trim_of(point.params), campaign.TRIM_CODE[point.corner.name],
                                         point.corner_id)
                        self.assertEqual(float(point.params["vctrl0"]), 2.95)
                    self.assertEqual(tuple(manifest.raw_measures), _legacy_names(legacy))
                    self.assertTrue(manifest.netlist.is_file())
                    self.assertTrue(manifest.derived.tables)
            result = subprocess.run([sys.executable, str(script), "--check", "--vctrl-cal", str(cal)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_artifact_retry_requires_the_waveform_but_calibration_reuses_both_logs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            exp = root / EXP.name
            for source in (TB, EXP / "testbench-dyn"):
                shutil.copytree(source, exp / source.name, ignore=shutil.ignore_patterns("__pycache__"))
            path = exp / "testbench-dyn" / "tb.json"
            fragment = op.emit_dyn(SimpleNamespace(vctrl=lambda *args: 2.16, record_id="fixture"))
            path.write_text(json.dumps(op._manifest(path, fragment)))
            dynamic = tb_mod.load(path.parent)
            point = next(p for p in dynamic.declared_grid()
                         if p.corner.name == "typical" and p.axes["prof"] == "xend")
            workdir, log_dir = root / "work", root / "logs"
            workdir.mkdir()
            log_dir.mkdir()
            frozen_log = CORNERS / FROZEN / "dynend_typical_27c_3.30v.log"
            stored = {point.corner_id: {point.corner_id: "stored-dynamic"}}

            def fetch_dynamic(sha, dest):
                shutil.copyfile(frozen_log, dest)
                return True

            with patch("harness.artifacts.lookup_stored_points", return_value=(stored, ["earlier"])), \
                    patch("harness.artifacts.fetch_stored_log", side_effect=fetch_dynamic):
                adopted, _ = _adopt_stored_points(dynamic, [point], workdir, log_dir, "fingerprint")
            self.assertEqual(adopted, {}, "the retry must dispatch the full waveform-producing deck")
            self.assertEqual(list(log_dir.iterdir()), [])

            calibration = tb_mod.load(EXP / "testbench-vpre")
            point = next(p for p in calibration.declared_grid()
                         if p.corner.name == "typical" and p.temp_c == 27 and p.vdd == 3.30
                         and float(p.params["fref"]) == 12.5e6)
            texts = {}
            for phase, frequency in zip(calibration.run_phases, (8.5e7, 9.5e7)):
                run_id = phase.run_id(point.corner_id)
                texts[run_id] = "".join(f"{name} = {frequency if name.startswith('f_at') else 100 / frequency}\n"
                                        for name in phase.required_measure_names)

            def fetch_calibration(sha, dest):
                dest.write_text(texts[sha])
                return True

            stored = {point.corner_id: {run_id: run_id for run_id in texts}}
            with patch("harness.artifacts.lookup_stored_points", return_value=(stored, ["earlier"])), \
                    patch("harness.artifacts.fetch_stored_log", side_effect=fetch_calibration):
                adopted, sources = _adopt_stored_points(calibration, [point], workdir, log_dir, "fingerprint")
            self.assertEqual(sources, ["earlier"])
            result = adopted[point.corner_id]
            self.assertEqual(len(result.phases), 2)
            self.assertEqual(result.status, "ok")
            self.assertIn("vctrl_cal", result.measurements)

    def test_the_retired_heuristic_differs_from_the_rule_at_exactly_ff_27c(self):
        notes = op.rule_disagreements(op.op_table(100e6))
        self.assertEqual(len(notes), 1)
        self.assertTrue(notes[0].startswith("ff/27 C: the band-selection rule picks B5"))
        self.assertEqual(op.op_table(100e6)[("ff", 27)]["heuristic"], 6)
        # ... at the band the frozen ff/27 C logs actually ran.
        self.assertEqual(op.frozen_band(op.op_table(100e6), 100e6, "ff", 27), 6)

    def test_the_calibration_grid_is_the_pvt_matrix_plus_the_split_cell(self):
        rows = op.vpre_points()
        self.assertEqual(len(rows), 48)
        self.assertEqual(len({r["id"] for r in rows}), 48)
        hundred = [r for r in rows if r["fout"] == 100e6]
        self.assertEqual({(r["bundle"], r["temp"], r["vdd"]) for r in hundred},
                         {(b, t, v) for b in op.BUNDLES for t in op.TEMPS for v in op.SUPPLIES})
        fifty = [r for r in rows if r["fout"] == 50e6]
        self.assertEqual([(r["bundle"], r["temp"], r["band"]) for r in fifty], [("typical", 27, 4)] * 3)
        # the always-fits calibration window, per settings.sh's retry formula
        self.assertEqual({r["tstop"] for r in hundred}, {"2.72u"})
        self.assertEqual({r["tstop"] for r in fifty}, {"5.12u"})

    def test_the_profile_probes_are_the_frozen_dyn_log_headers(self):
        for prefix, prof in DYN_LOGS.items():
            for log in _legacy_logs(FROZEN, f"{prefix}_*.log"):
                params = _header_params(log)
                want = op.profile_params(prof)
                for key in ("t_ramp", "t_rend", "tstop", "tstep", "tmax", "t_step", "t_edge"):
                    self.assertEqual(op._suffix_seconds(params[key]), op._suffix_seconds(want[key]), f"{log.stem} {key}")
                for key in ("v_lo", "v_hi", "v_end"):
                    self.assertEqual(float(params[key]), float(want[key]), f"{log.stem} {key}")
                for i in range(1, 13):
                    self.assertAlmostEqual(float(params[f"p{i}"]), float(want[f"p{i}"]), delta=1e-15,
                                           msg=f"{log.stem} p{i}")

    def test_the_shared_deck_is_the_legacy_deck_minus_what_the_harness_owns(self):
        def circuit(path: Path, control: bool = False) -> list[str]:
            out = []
            for line in path.read_text().splitlines():
                stripped = line.strip().lower()
                if not line or line.startswith("*"):
                    continue
                if line.startswith(".control"):
                    control = True
                if line.startswith(".endc"):
                    control = False
                if control or stripped.startswith((".option", ".csparam", ".meas", ".endc")):
                    continue
                out.append(line.rstrip())
            return out
        for batch, legacy in ((TB / "tb_supply_lock_batch.sp", TB / "tb_supply_lock.sp"),
                              (EXP / "testbench-dyn" / "tb_supply_dyn_batch.sp", TB / "tb_supply_dyn.sp")):
            got = [line.replace("vdd_val", "vsup") for line in circuit(batch)]
            self.assertEqual(got, circuit(legacy), batch.name)
        # ... and the solver options the manifest declares are the deck's own.
        for manifest_path in (EXP / "testbench-vpre" / "tb.json",):
            options = json.loads(manifest_path.read_text())["options"]
            self.assertEqual(".option " + " ".join(options),
                             ".option rshunt=1e12 itl4=200 reltol=1e-3 abstol=1e-13 vntol=1e-6")
        self.assertIn(".option rshunt=1e12 itl4=200 reltol=1e-3 abstol=1e-13 vntol=1e-6",
                      (TB / "tb_supply_lock.sp").read_text())


# --------------------------------------------------------------------------
# the calibration solve
# --------------------------------------------------------------------------

class TestCalibrationSolve(unittest.TestCase):

    def test_failed_planned_solve_is_reported_in_the_record(self):
        tb = tb_mod.load(EXP / "testbench-vpre")
        good, bad = tb.declared_grid()[:2]
        results = [SimpleNamespace(point=point, status=status, measurements={"vctrl_cal": 1.2}, raw_files={})
                   for point, status in ((good, "ok"), (bad, "error"))]
        table = _table(build_derived_tables(tb, results, []), "vctrl_cal")
        self.assertEqual(table.verdict, "fail")
        rows = {row["corner_id"]: row for row in _rows(table)}
        self.assertEqual(rows[good.corner_id]["status"], "solved")
        self.assertEqual((rows[bad.corner_id]["status"], rows[bad.corner_id]["vctrl_cal_v"]), ("unsolved", "nan"))
        self.assertIn(f"1 of 2 point(s) had no solution: {bad.corner_id}", table.notes)
        self.assertEqual(_table(build_derived_tables(tb, [], []), "vctrl_cal").verdict, "incomplete")

    def test_the_solve_is_run_shs_secant_with_its_clamp(self):
        # v0 + (ft - f0)*(v1 - v0)/(f1 - f0): the legacy awk, verbatim.
        self.assertAlmostEqual(vpre.solve(1.7999, 84.4861e6, 2.0499, 95.1196e6, 100e6), 2.16464, places=4)
        self.assertAlmostEqual(vpre.solve(0.9845, 99.0e6, 1.2345, 121.0e6, 100e6), 0.995864, places=6)
        # clamped to settings.sh's KVPRE_LO / KVPRE_HI
        self.assertEqual(vpre.solve(0.5, 200e6, 0.75, 210e6, 100e6), vpre.KVPRE_LO)
        self.assertEqual(vpre.solve(2.5, 10e6, 2.75, 11e6, 100e6), vpre.KVPRE_HI)

    def test_a_point_with_no_solution_is_not_a_number_not_a_guess(self):
        self.assertIsNone(vpre.solve(1.0, float("nan"), 1.25, 90e6, 100e6))
        self.assertIsNone(vpre.solve(1.0, 90e6, 1.25, float("nan"), 100e6))
        self.assertIsNone(vpre.solve(1.0, 90e6, 1.25, 90e6, 100e6))

    def test_derive_point_returns_nothing_rather_than_a_prediction(self):
        point = SimpleNamespace(params={"vpred": "1.0", "fref": "12.5e6"},
                                measurements={"f_at_v0": 90e6},
                                get=lambda n, d=None: {"f_at_v0": 90e6}.get(n, d))
        self.assertEqual(vpre.derive_point(point), {})

    def test_derive_point_rounds_to_the_four_decimals_the_manifests_carry(self):
        measurements = {"f_at_v0": 84.4861e6, "f_at_v1": 95.1196e6}
        point = SimpleNamespace(params={"vpred": "1.7999", "fref": "12.5e6"}, measurements=measurements,
                                get=lambda n, d=None: measurements.get(n, d))
        out = vpre.derive_point(point)
        self.assertEqual(out["vctrl_cal"], 2.1646)
        self.assertAlmostEqual(out["cal_minus_pred"], 0.3647, places=4)


# --------------------------------------------------------------------------
# the steady-state reduction, on the frozen record's own logs
# --------------------------------------------------------------------------

class TestSteadyReductionOnTheFrozenRecord(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        names = STEADY_NAMES
        cls.points = [_legacy_point(log, names) for log in _legacy_logs(FROZEN, "f1*_*.log") + _legacy_logs(FROZEN, "f050_*.log")]
        cls.tables = steady.derive_tables(_run_view(cls.points, _ld_join()))
        cls.steady = {r["corner_id"]: r for r in _rows(_table(cls.tables, "supply_steady"))}

    def test_every_frozen_log_measured_the_whole_declared_set(self):
        for point in self.points:
            missing = [n for n in STEADY_NAMES if n not in point.measurements]
            self.assertEqual(missing, [], point.corner_id)

    def test_the_grid_is_the_frozen_45_plus_the_split_3(self):
        hundred = [p for p in self.points if p.params["fref"] == "12.5e6"]
        self.assertEqual(len(hundred), 45)
        self.assertEqual(len(self.steady), 45)
        self.assertEqual(len(_rows(_table(self.tables, "power_split"))), 9)

    def test_every_base_row_reproduces_the_committed_supply_steady_csv(self):
        committed = _csv(CORNERS / FROZEN / "supply_steady.csv")
        self.assertEqual(len(committed), 45)
        columns = ("fout_hz", "fdev_ppm", "ferr", "phi_b_s", "skew_s", "skew_spread_s", "wup_s", "wdn_s",
                   "nmeas", "vctrl_avg_v", "vctrl_min_v", "vctrl_max_v", "lock_lvl_v", "i_core_a",
                   "i_vco_a", "i_div_a", "p_tot_w")
        for row in committed:
            key = f"f100_{row['bundle']}_{row['temp_c']}c_{float(row['vdd_v']):.2f}v"
            got = self.steady[key]
            for column in columns:
                _assert_close(self, got[column], row[column], msg=f"{key} {column}: {got[column]} vs {row[column]}")
            self.assertEqual(int(got["band"]), int(row["band"]), key)
            self.assertEqual(got["window"], "base", key)
            self.assertEqual(got["tstop"], row["tstop"], key)

    def test_the_frozen_verdict_word_is_the_first_failure_wins_chain_at_the_frozen_threshold(self):
        """The committed `verdict` column, reproduced -- including the seven
        rows #394 found carrying PASS over the ratified bound."""
        committed = _csv(CORNERS / FROZEN / "supply_steady.csv")
        over_bound_passing = 0
        for row in committed:
            key = f"f100_{row['bundle']}_{row['temp_c']}c_{float(row['vdd_v']):.2f}v"
            got = self.steady[key]
            self.assertEqual(got["verdict_frozen_phi"], row["verdict"], f"{key}: {got['verdict_frozen_phi']} vs {row['verdict']}")
            if row["verdict"] == "PASS" and abs(float(row["phi_b_s"])) > 1e-9:
                over_bound_passing += 1
            # at the ratified bound the phase check can only get stricter
            if row["verdict"] == "PASS":
                self.assertIn(got["verdict"], ("PASS", "FAIL:phi"), key)
            else:
                self.assertNotEqual(got["verdict"], "PASS", key)
        self.assertEqual(over_bound_passing, 7)
        notes = _table(self.tables, "supply_steady").notes
        self.assertEqual(notes[1], "10 of 45 base row(s) fail at the original full grid's static-phase threshold")
        self.assertTrue(notes[0].startswith("17 of 45"), notes[0])

    def test_the_power_split_reproduces_the_committed_table(self):
        committed = _csv(CORNERS / FROZEN / "power_split.csv")
        got = _rows(_table(self.tables, "power_split"))
        self.assertEqual(len(got), len(committed))
        for want, have in zip(sorted(committed, key=lambda r: (r["vdd_v"], r["domain"])),
                              sorted(got, key=lambda r: (r["vdd_v"], r["domain"]))):
            self.assertEqual((have["vdd_v"], have["domain"]), (want["vdd_v"], want["domain"]))
            for column in ("i_at_100mhz_a", "i_at_50mhz_a", "i_quiescent_a", "i_dynamic_a",
                           "p_quiescent_w", "p_dynamic_w"):
                _assert_close(self, have[column], want[column], msg=f"{want['vdd_v']} {want['domain']} {column}")

    def test_budget_two_and_the_window_on_the_frozen_grid(self):
        rows = _rows(_table(self.tables, "vctrl_window"))
        self.assertEqual(len(rows), 15)
        by_cell = {f"{r['bundle']}/{r['temp_c']}C": r for r in rows}
        # DR-021 / DR-037's reading of this very grid: 9 of 15 cells over the
        # superseded 0.6 V, none over 1.2 V, worst 0.846 V at ss/-40 C, and a
        # 53 mV ripple-peak margin at ss/-40 C.
        self.assertEqual(sum(r["legacy06_over"] == "yes" for r in rows), 9)
        self.assertEqual(sum(r["budget2_over"] == "yes" for r in rows), 0)
        self.assertEqual(min(rows, key=lambda r: -float(r["travel_v"]))["bundle"], "ss")
        self.assertAlmostEqual(float(by_cell["ss/-40C"]["travel_v"]), 0.846, places=3)
        self.assertAlmostEqual(float(by_cell["ss/-40C"]["margin_mv"]), 53.0, places=0)
        # against the MEASURED 0.9-2.7 V window nothing leaves it (DR-003 / DR-037);
        # the frozen record's own "4 of 45" was graded on the superseded 0.9-2.4 V.
        self.assertEqual(sum(r["inside_window"] == "no" for r in rows), 0)
        self.assertEqual(_table(self.tables, "vctrl_window").verdict, "pass")

    def test_power_split_needs_both_planned_frequencies_at_each_rail(self):
        for mhz in (50, 100):
            with self.subTest(mhz=mhz):
                failed = next(p for p in self.points if p.corner == "typical" and p.temp_c == 27
                              and p.vdd == 3.30 and float(p.params["fref"]) * 8 == mhz * 1e6)
                run = _run_view(p for p in self.points if p is not failed)
                run.failed_points = (failed,)
                table = _table(steady.derive_tables(run), "power_split")
                self.assertEqual((table.verdict, len(table.rows)), ("incomplete", 6))
                self.assertIn("2 of 3 planned frequency pairs measured", table.notes)
                self.assertIn(f"typical/27C/3.30V/{mhz}MHz", table.notes[-1])

    def test_missing_steady_measurements_leave_both_tables_incomplete(self):
        point = SimpleNamespace(**vars(self.points[0]))
        point.measurements = {}
        tables = steady.derive_tables(_run_view([point]))
        for name in ("supply_steady", "vctrl_window"):
            self.assertEqual(_table(tables, name).verdict, "incomplete")
        self.assertEqual(_table(tables, "supply_steady").rows, ())
        row, = _rows(_table(tables, "vctrl_window"))
        self.assertEqual((row["inside_window"], row["budget2_over"], row["margin_mv"]),
                         ("incomplete", "incomplete", "nan"))
        self.assertIn(point.corner_id, _table(tables, "supply_steady").notes[-1])

    def test_a_single_measured_rail_cannot_grade_budget_two(self):
        point = next(p for p in self.points if p.vdd == 2.97)
        table = _table(steady.derive_tables(_run_view([point])), "vctrl_window")
        self.assertEqual(table.verdict, "incomplete")
        row, = _rows(table)
        self.assertEqual((row["inside_window"], row["budget2_over"], row["travel_v"], row["window_complete"]),
                         ("incomplete", "incomplete", "nan", "no"))
        self.assertIn("3.63V", table.notes[-1])

    def test_window_peaks_are_graded_independently_of_missing_rails(self):
        for missing_rail in (2.97, 3.30, 3.63):
            for violation in (False, True):
                with self.subTest(missing_rail=missing_rail, violation=violation):
                    points = [_legacy_point(log, STEADY_NAMES) for log in
                              _legacy_logs(FROZEN, "f100_typical_27c_*.log")]
                    failed = next(p for p in points if p.vdd == missing_rail)
                    measured = [p for p in points if p is not failed]
                    if violation:
                        measured[0].measurements["vctrl_max"] = 2.75
                    run = _run_view(measured)
                    failed.measurements = {}
                    run.failed_points = (failed,)
                    table = _table(steady.derive_tables(run), "vctrl_window")
                    row, = _rows(table)
                    self.assertEqual(table.verdict, "fail" if violation else "incomplete")
                    self.assertEqual(row["inside_window"], "no" if violation else "incomplete")
                    self.assertEqual(row["window_complete"], "no")
                    self.assertEqual(row["budget2_over"], "no" if missing_rail == 3.30 else "incomplete")
                    if violation:
                        self.assertEqual(float(row["margin_mv"]), -50)
                        self.assertIn("1 point(s) with ripple peaks outside", table.notes[2])
                    else:
                        self.assertGreater(float(row["margin_mv"]), 0)
                    self.assertIn(f"{missing_rail:.2f}V", table.notes[-1])

    def test_window_uses_observed_peaks_even_with_other_missing_measurements(self):
        points = [_legacy_point(log, STEADY_NAMES) for log in _legacy_logs(FROZEN, "f100_typical_27c_*.log")]
        mid = next(p for p in points if p.vdd == 3.30)
        mid.measurements["vctrl_max"] = 2.75
        del mid.measurements["vctrl_min"]
        del mid.measurements["lock_lvl"]
        table = _table(steady.derive_tables(_run_view(points)), "vctrl_window")
        row, = _rows(table)
        self.assertEqual((table.verdict, row["inside_window"], row["budget2_over"], row["window_complete"]),
                         ("fail", "no", "no", "no"))
        self.assertEqual(float(row["margin_mv"]), -50)

    def test_runner_preserves_completed_control_measurements_for_the_window(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bench = root / "testbench"
            shutil.copytree(TB, bench, ignore=shutil.ignore_patterns("__pycache__"))
            calibration = SimpleNamespace(record_id="fixture", vctrl=lambda *args: 2.0)
            manifest = op._manifest(op.STEADY_TB_JSON, op.emit_steady(calibration))
            (bench / "tb.json").write_text(json.dumps(manifest))
            tb = tb_mod.load(bench)
            points = [p for p in tb.declared_grid()
                      if p.corner.name == "typical" and p.temp_c == 27 and p.params["fref"] == "12.5e6"]
            self.assertEqual({p.vdd for p in points}, {2.97, 3.30, 3.63})
            pdk = fake_pdk(root / "gf180mcuD")
            logs = {p.vdd: (CORNERS / FROZEN / f"f100_typical_27c_{p.vdd:.2f}v.log").read_text()
                    for p in points}
            logs[3.30] = re.sub(r"^\s*lock_lvl\s*=.*$", "", logs[3.30], flags=re.MULTILINE)
            logs[3.30] = re.sub(r"^vctrl_max\s*=.*$", "vctrl_max = 2.75", logs[3.30],
                                 flags=re.MULTILINE)

            for outcome, aborted, wanted_status, wanted_window in (
                ({}, False, "failed", "fail"),
                ({"execution_failed": True, "detail": "job interrupted"}, False, "failed", "incomplete"),
                ({"timed_out": True}, False, "error", "incomplete"),
                ({"returncode": -15}, False, "failed", "incomplete"),
                ({}, True, "failed", "incomplete"),
            ):
                with self.subTest(outcome=outcome, aborted=aborted):
                    results = []
                    for point in points:
                        log = logs[point.vdd]
                        options = {"returncode": 0, "seconds": 0}
                        if point.vdd == 3.30:
                            options.update(outcome)
                            if aborted:
                                log += "\nrun simulation(s) aborted\n"
                        deck_run = DeckRun(output=log, **options)
                        backend = SimpleNamespace(run_deck=lambda *args: deck_run)
                        results.append(runner.run_point(tb, pdk, point, root / "work", backend=backend))

                    nominal = next(r for r in results if r.point.vdd == 3.30)
                    self.assertEqual(nominal.status, wanted_status)
                    if not outcome.get("timed_out"):
                        self.assertEqual(nominal.missing, ["lock_lvl"])
                        self.assertEqual(nominal.measurements["vctrl_max"], 2.75)
                    tables = build_derived_tables(tb, results, [])
                    steady_table = _table(tables, "supply_steady")
                    self.assertEqual(len(steady_table.rows), 2)
                    self.assertIn(nominal.point.corner_id, steady_table.notes[-1])
                    window = _table(tables, "vctrl_window")
                    row, = _rows(window)
                    self.assertEqual(window.verdict, wanted_window)
                    if wanted_window == "fail":
                        self.assertEqual((row["inside_window"], row["window_complete"]), ("no", "yes"))
                        self.assertEqual(float(row["margin_mv"]), -50)
                        self.assertIn("1 point(s) with ripple peaks outside", window.notes[2])
                    else:
                        self.assertEqual((row["inside_window"], row["window_complete"]), ("incomplete", "no"))
                        self.assertGreater(float(row["margin_mv"]), 0)

    def test_a_failed_simulation_stays_in_the_harness_coverage(self):
        points = [p for p in self.points if p.corner == "typical" and p.temp_c == 27
                  and p.params["fref"] == "12.5e6"]
        measurements = dict(points[0].measurements, ferr=0, phi_b=0, fout=1e8, nmeas=8, lock_lvl=3.3)
        results = []
        for point in points:
            simulated = SimpleNamespace(**(vars(point) | {"corner": SimpleNamespace(name=point.corner)}))
            status = "error" if point.vdd == 3.63 else "ok"
            results.append(SimpleNamespace(point=simulated, status=status, measurements=measurements, raw_files={}))
        tb = SimpleNamespace(
            experiment=EXP.name, measure_names=STEADY_NAMES, params={},
            derived=DerivedSpec(module_path=TB / "derive.py", tables=repin.STEADY_TABLES),
        )
        tables = build_derived_tables(tb, results, [])
        for name in ("supply_steady", "vctrl_window"):
            self.assertEqual(_table(tables, name).verdict, "incomplete")
        self.assertIn("f100_typical_27c_3.63v", _table(tables, "supply_steady").notes[-1])

    def test_the_derived_point_measures_match_the_frozen_summary_columns(self):
        names = STEADY_NAMES
        for log in _legacy_logs(FROZEN, "f100_typical_27c_*.log"):
            out = steady.derive_point(_legacy_point(log, names))
            row = next(r for r in _csv(CORNERS / FROZEN / "supply_steady.csv")
                       if r["bundle"] == "typical" and r["temp_c"] == "27"
                       and abs(float(r["vdd_v"]) - float(_header_params(log)["vsup"])) < 1e-9)
            _assert_close(self, "%.6g" % out["skew_s"], row["skew_s"])
            _assert_close(self, "%.6g" % out["skew_spread_s"], row["skew_spread_s"])
            _assert_close(self, "%.6g" % out["p_tot_w"], row["p_tot_w"])

    def test_the_crossing_table_on_the_trimmed_subset_record(self):
        names = STEADY_NAMES
        points = []
        for log in _legacy_logs(FROZEN_TRIMMED, "f100*_*c_*.log"):
            axes = {"op": "x368"} if log.stem.startswith("f100x_") else {"op": "f100"}
            points.append(_legacy_point(log, names, axes))
        rows = _rows(_table(steady.derive_tables(_run_view(points, _ld_join())), "window_crossing"))
        committed = _csv(CORNERS / FROZEN_TRIMMED / "window_crossing.csv")
        self.assertEqual(len(rows), 2)
        for got, want in zip(rows, committed):
            # each cell's best-resolved row: the trimmed record escalated
            # typical/-40 C at 3.63 V but ff/27 C only at 2.97 and 3.30 V
            window = "x368" if got["bundle"] == "typical" else "base"
            self.assertEqual((got["bundle"], got["temp_c"], got["vdd_v"], str(got["trim_code"]), got["window"]),
                             (want["bundle"], want["temp_c"], want["vdd_v"], want["trim_code"], window))
            for column in ("phi_b_ns", "dphi_win_ns", "lock_lvl_v", "lock_asserted",
                           "in_loop_window_vs_offset", "twin_r_ns", "twin_f_ns", "dr013_crossed",
                           "dr013_window_ns", "dr013_offset_ns", "verdict"):
                if column.endswith("_ns") or column in ("lock_lvl_v",):
                    _assert_close(self, got[column], want[column], msg=column)
                else:
                    self.assertEqual(got[column], want[column], column)

    def test_crossing_requires_the_planned_escalation_even_with_a_valid_base_row(self):
        points = [_legacy_point(log, STEADY_NAMES)
                  for log in _legacy_logs(FROZEN_TRIMMED, "f100*_*c_*.log")]
        escalation = next(p for p in points if p.corner_id == "f100x_typical_-40c_3.63v")
        for failed in (True, False):
            with self.subTest(failed=failed):
                missing = SimpleNamespace(**vars(escalation))
                missing.measurements = {}
                measured = [p for p in points if p is not escalation]
                run = _run_view(measured if failed else measured + [missing], _ld_join())
                run.failed_points = (escalation,) if failed else ()
                table = _table(steady.derive_tables(run), "window_crossing")
                self.assertEqual(table.verdict, "incomplete")
                typical = next(r for r in _rows(table) if r["bundle"] == "typical")
                self.assertEqual((typical["window"], typical["verdict"], typical["phi_b_ns"]),
                                 ("x368", "incomplete", "nan"))
                self.assertIn(escalation.corner_id, table.notes[0])


# --------------------------------------------------------------------------
# the step/ramp trace reduction, against the awk it ports
# --------------------------------------------------------------------------

class TestDynTraceReduction(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "supply_transient_full.csv"

    def tearDown(self):
        self.tmp.cleanup()

    def _synthetic(self) -> None:
        """A 12.5 MHz REF and an FB lagging it by a phi(t) that ramps from 1 to
        3 ns, sampled every 100 ps, with slow control / flag / rail vectors."""
        fref, fstep = 12.5e6, 100e-12
        with self.path.open("w") as handle:
            t = 0.0
            while t < 6.0e-6:
                phi = 1e-9 + 2e-9 * min(t / 3e-6, 1.0)
                ref = 1.65 * (1.0 + _square(t, fref, 0.0))
                fb = 1.65 * (1.0 + _square(t, fref, phi))
                handle.write(_wr(t, 1.5 + 0.1 * t / 6e-6, 3.3 if t > 2e-6 else 0.05,
                                 3.3 + 0.3 * (t > 1e-6), fb, ref))
                t += fstep

    def test_phase_trace_is_phase_trace_awk(self):
        self._synthetic()
        awk = subprocess.run(["awk", "-v", "vth=1.65", "-v", "halfT=4e-8", "-f",
                              str(TB / "phase_trace.awk"), str(self.path)],
                             capture_output=True, text=True, check=True).stdout
        want = [tuple(float(x) for x in line.split(",")) for line in awk.splitlines()]
        got = dyn.reduce_trace(self.path, 1.65, 4e-8, 6.0e-6)["phase"]
        self.assertEqual(len(got), len(want))
        self.assertGreater(len(got), 50)
        for g, w in zip(got, want):
            self.assertAlmostEqual(g[0], w[0], delta=1e-15)
            self.assertAlmostEqual(g[1], w[1], delta=1e-6)
            self.assertAlmostEqual(g[2], w[2], delta=abs(w[2]) * 1e-5)  # awk prints %.6g
            self.assertAlmostEqual(g[3], w[3], delta=abs(w[3]) * 1e-5)
            self.assertAlmostEqual(g[4], w[4], delta=abs(w[4]) * 1e-5)

    def test_the_decimation_is_run_shs_nearest_sample_every_20ns(self):
        self._synthetic()
        awk = subprocess.run(["awk", "-v", "d=20e-9",
                              '/^[ \\t]*[-0-9]/ { t = $1 + 0; if (t + 1e-15 >= next_t) { print $1; next_t = t + d } }',
                              str(self.path)], capture_output=True, text=True, check=True).stdout
        want = [float(x) for x in awk.split()]
        got = [row[0] for row in dyn.reduce_trace(self.path, 1.65, 4e-8, 6.0e-6)["decimated"]]
        self.assertEqual(got, want)
        self.assertEqual(len(got), 300)

    def test_the_reassert_time_is_measured_after_the_edge_and_held(self):
        trace = {"decimated": [(0.0, 1.0, 3.3, 3.3, 0.0), (1.0e-6, 1.0, 3.3, 3.63, 0.0),
                               (2.0e-6, 1.0, 0.0, 3.63, 0.0), (3.0e-6, 1.0, 3.0, 3.63, 0.0),
                               (4.0e-6, 1.0, 0.1, 3.63, 0.0), (5.0e-6, 1.0, 3.6, 3.63, 0.0),
                               (6.0e-6, 1.0, 3.6, 3.63, 0.0)]}
        # 0.9 * v_hi = 3.267: first held from 5 us, i.e. 4.3 us after the 0.7 us edge end.
        self.assertAlmostEqual(dyn.reassert_time(trace, 0.7e-6), 4.3e-6)
        trace["decimated"][-1] = (6.0e-6, 1.0, 0.0, 3.63, 0.0)
        self.assertIsNone(dyn.reassert_time(trace, 0.7e-6))

    def test_reassertion_stays_valid_through_a_falling_rail(self):
        trace = {"decimated": [(6e-6, 1.0, 0.0, 3.63, 0.0),
                               (8e-6, 1.0, 3.6, 3.63, 0.0),
                               (18e-6, 1.0, 3.2, 3.2, 0.0),
                               (24e-6, 1.0, 2.97, 2.97, 0.0)]}
        self.assertAlmostEqual(dyn.reassert_time(trace, 5.7e-6), 2.3e-6)

    def test_the_row_verdict_grades_all_three_plateaus(self):
        passing = {"ferr_lo": 0, "ferr_hi": 1e-4, "ferr_end": -2e-4}
        self.assertEqual(dyn.row_verdict(passing), "stays-locked")
        self.assertEqual(dyn.row_verdict(passing | {"ferr_lo": 0.01}), "low-plateau-unsettled")
        self.assertEqual(dyn.row_verdict(passing | {"ferr_hi": 3.5e-3}), "high-plateau-unsettled")
        self.assertEqual(dyn.row_verdict(passing | {"ferr_end": 1.7e-3}), "end-plateau-unsettled")
        for absent in (None, float("nan"), float("inf")):
            self.assertEqual(dyn.row_verdict(passing | {"ferr_hi": absent}), "incomplete-measurements")

    def test_the_frozen_dyn_plateau_readings_are_what_the_verdict_reads(self):
        """The frozen record's own numbers through the ported grading: all
        three corners miss the high plateau at the default hold, all three
        resolve it at the escalation, and ss/-40 C still misses the end."""
        names = DYN_NAMES
        verdicts = {}
        for prefix, prof in DYN_LOGS.items():
            for log in _legacy_logs(FROZEN, f"{prefix}_*.log"):
                verdicts[(log.stem.split("_")[1], prof)] = dyn.row_verdict(
                    parse_measurements(log.read_text(errors="replace"), list(names)))
        self.assertEqual({p: verdicts[("typical", p)] for p in ("dflt", "xhi", "xend")},
                         {"dflt": "high-plateau-unsettled", "xhi": "end-plateau-unsettled", "xend": "stays-locked"})
        self.assertEqual({p: verdicts[("ff", p)] for p in ("dflt", "xhi", "xend")},
                         {"dflt": "high-plateau-unsettled", "xhi": "end-plateau-unsettled", "xend": "stays-locked"})
        self.assertEqual({p: verdicts[("ss", p)] for p in ("dflt", "xhi", "xend")},
                         {"dflt": "high-plateau-unsettled", "xhi": "end-plateau-unsettled", "xend": "end-plateau-unsettled"})

    def test_a_point_without_its_trace_is_missing_not_empty(self):
        point = SimpleNamespace(corner_id="x", params={}, measurements={},
                                raw=lambda name: SimpleNamespace(exists=lambda: False))
        self.assertEqual(dyn.derive_point(point), {})
        self.assertIsNone(dyn._reduce_point(point))

    def test_dynamic_verdict_requires_phase_and_samples_through_the_hold(self):
        point = _legacy_point(CORNERS / FROZEN / "dynend_typical_27c_3.30v.log", DYN_NAMES, {"prof": "xend"})
        point.raw = lambda name: SimpleNamespace(exists=self.path.is_file, path=self.path)
        run = _run_view([point])
        step = 10e-9
        count = round(float(point.params["tstop"]) / step) + 1
        complete, flat = [], []
        for i in range(count):
            signal = 3.3 if i % 8 >= 4 else 0.0
            complete.append(_wr(i * step, 1.5, 3.3, 3.3, signal, signal))
            flat.append(_wr(i * step, 1.5, 3.3, 3.3, 0, 0))
        self.path.write_text("".join(complete))
        self.assertEqual(_table(dyn.derive_tables(run), "supply_dynamic").verdict, "pass")
        for problem, data in (("empty", []), ("wrong width", ["0 1\n"]),
                              ("invalid number", ["bad " * 10]), ("nonfinite", ["nan " * 10]),
                              ("no crossings", flat), ("truncated", complete[:-10]),
                              ("gap during hold", complete[:500] + complete[1000:]),
                              ("no late phase", complete[:500] + flat[500:])):
            with self.subTest(problem=problem):
                self.path.write_text("".join(data))
                tables = dyn.derive_tables(run)
                grades = _table(tables, "supply_dynamic")
                self.assertNotEqual(grades.verdict, "pass")
                row = _rows(grades)[0]
                self.assertEqual((row["row_verdict"], row["criterion3_verdict"]),
                                 ("incomplete-trace", "incomplete-trace"))
                for name in ("supply_transient", "phase_trace"):
                    table = _table(tables, name)
                    self.assertEqual((table.verdict, table.rows), ("incomplete", ()))
                    self.assertIn(point.corner_id, table.notes[0])


# --------------------------------------------------------------------------
# the ledger's comparison tool, on the frozen records alone
# --------------------------------------------------------------------------

class TestLedgerComparisonTool(unittest.TestCase):
    """repin_delta.py rebuilds the OLD side of the re-pin delta from the frozen
    records' logs. Until the successor records exist that is all it can be
    graded on: against itself it must be zero, and its reading of the frozen
    grid must be the reading the decision records already committed to."""

    def test_the_frozen_grid_against_itself_is_zero_deltas(self):
        frozen = repin.legacy_tables()
        old = {(r["bundle"], r["temp_c"], r["vdd_v"]): r for r in frozen["supply_steady"]}
        block = repin.compare(old, old, repin.STEADY_MEASURES, "steady")
        self.assertEqual(block["n"], 45)
        self.assertEqual(len(block["rows"]), len(repin.STEADY_MEASURES))
        self.assertTrue(all(row["max_abs"] == 0 and row["max_rel"] == 0 for row in block["rows"]))
        self.assertEqual(repin.verdict_flips(old, old, "verdict", "verdict"), [])
        # ... and no verdict flips when the frozen word is read back at the
        # frozen threshold: that pairing is the like-for-like one the ledger uses.
        self.assertEqual(repin.verdict_flips(old, old, *repin.VERDICT_PAIR), [])

    def test_its_reading_of_the_frozen_grid_is_the_decision_records(self):
        """DR-012's settled violations, DR-021's frequency content and Budget 2
        numbers, and the criterion-3 verdicts -- as the committed record states them."""
        frozen = repin.legacy_tables()
        old = {(r["bundle"], r["temp_c"], r["vdd_v"]): r for r in frozen["supply_steady"]}
        settled = repin.settled_violations(old)
        self.assertEqual((len(settled), sum(s[3] == "settled" for s in settled)), (17, 2))
        self.assertEqual([(s[0], round(s[1], 3)) for s in settled if s[3] == "settled"],
                         [("ff_27c_3.63v", 1.227), ("typical_-40c_3.63v", 1.049)])
        window = repin.window_summary(frozen["vctrl_window"])
        self.assertEqual((window["cells"], window["over_budget2"], window["over_legacy"]), (15, 0, 9))
        self.assertAlmostEqual(window["worst_travel"][0], 0.846, places=3)
        self.assertEqual(window["worst_travel"][1], "ss_-40C")
        self.assertAlmostEqual(window["tightest_margin"][0], 53.0, places=0)
        self.assertEqual(window["cells_outside"], 0)
        best = repin.legacy_dyn_best()
        self.assertEqual({k: v["row_verdict"] for k, v in best.items()}, {
            ("ff", "125"): "stays-locked", ("typical", "27"): "stays-locked",
            ("ss", "-40"): "end-plateau-unsettled"})
        self.assertTrue(all(v["prof"] == "xend" for v in best.values()))

    def test_trimmed_replay_matches_the_six_published_holds(self):
        rows = repin.legacy_tables(FROZEN_TRIMMED, "f100*_*c_*.log")["supply_steady"]
        by_hold = {(r["bundle"], r["temp_c"], r["vdd_v"], r["tstop"]): r for r in rows}
        published = _csv(CORNERS / FROZEN_TRIMMED / "supply_steady.csv")
        self.assertEqual(len(published), 6)
        for row in published:
            key = (row["bundle"], row["temp_c"], row["vdd_v"], row["tstop"])
            replay = by_hold[key]
            self.assertEqual(replay["verdict"], row["verdict"], key)
            for field in row.keys() - {"bundle", "verdict", "tstop", "tmax"}:
                _assert_close(self, replay[field], row[field], msg=f"{key} {field}")

    def test_the_markdown_table_is_the_ledgers_shape(self):
        frozen = repin.legacy_tables()
        old = {(r["bundle"], r["temp_c"], r["vdd_v"]): r for r in frozen["supply_steady"]}
        lines = repin._table(repin.compare(old, old, repin.STEADY_MEASURES, "steady"))
        self.assertEqual(lines[0].split("|")[1].strip(), "measurement")
        self.assertTrue(any(line.startswith("| `phi_b_s` | min=-1e-9, max=1e-9 (frozen: +-1.6e-9) |") for line in lines))
        self.assertTrue(all("`typical_27c_3.63v`" in line for line in lines[2:]), lines[2])

    def test_it_refuses_to_name_a_record_that_is_not_committed(self):
        with self.assertRaises(FileNotFoundError):
            repin.new_tables("20260101-000000-abc1234")

    def test_dynamic_comparison_requires_matching_profiles_and_windows(self):
        frozen = repin.legacy_tables()
        profiles = repin.legacy_dyn_rows()
        for prof, expected_count in (("dflt", 0), ("xend", 3)):
            with self.subTest(prof=prof):
                rows = [dict(rows[prof], bundle=bundle, temp_c=temp, best_row="yes",
                             criterion3_verdict=rows[prof]["row_verdict"], flag_hi_asserted="yes",
                             lock_reassert_s="nan", phi_last_ns="nan")
                        for (bundle, temp), rows in profiles.items()]
                if prof == "xend":
                    # The generated deck uses suffixes while predecessor logs use seconds.
                    rows[0]["tstop"] = "84.3u"
                with patch.object(repin, "new_tables", side_effect=[frozen, {"supply_dynamic": rows}]):
                    data = repin.build("steady", "dynamic", "cal")
                self.assertEqual(data["dyn"]["n"], expected_count)
                self.assertEqual(data["dyn_flips"], [])
                self.assertEqual(len(data["dyn_missing_comparisons"]), 3 - expected_count)
                if prof == "dflt":
                    md = repin.markdown(data)
                    self.assertIn("typical_27c", md)
                    self.assertIn("prof=xend, tstop=84.3", md)
                    self.assertIn("prof=dflt, tstop=30.4", md)
                else:
                    rows[0]["p7"] = "37u"  # same profile name, different measurement window
                    with patch.object(repin, "new_tables", side_effect=[frozen, {"supply_dynamic": rows}]):
                        changed = repin.build("steady", "dynamic", "cal")
                    self.assertEqual(changed["dyn"]["n"], 2)
                    self.assertEqual(len(changed["dyn_missing_comparisons"]), 1)
                    self.assertEqual(changed["dyn"]["limit_crossings"], [])

    def test_ledger_reports_window_budget_and_crossing_changes(self):
        full = [_legacy_point(log, STEADY_NAMES) for log in
                _legacy_logs(FROZEN, "f1*_*.log") + _legacy_logs(FROZEN, "f050_*.log")]
        high = next(p for p in full if p.corner_id == "f100_typical_27c_3.63v")
        high.measurements.update(vctrl_avg=2.74, vctrl_max=2.75)
        low = next(p for p in full if p.corner_id == "f100_typical_27c_2.97v")
        low.measurements.update(vctrl_avg=1.5, vctrl_min=1.49)
        new = {table.name: _rows(table) for table in steady.derive_tables(_run_view(full))}
        trimmed = [_legacy_point(log, STEADY_NAMES)
                   for log in _legacy_logs(FROZEN_TRIMMED, "f100*_*c_*.log")]
        ff = next(p for p in trimmed if p.corner_id == "f100_ff_27c_3.63v")
        ff.measurements["lock_lvl"] = ff.vdd
        trimmed_tables = steady.derive_tables(_run_view(trimmed, _ld_join()))
        for name in ("window_crossing", "supply_steady"):
            new[name] = _rows(_table(trimmed_tables, name))
        with patch.object(repin, "new_tables", side_effect=[new, {"supply_dynamic": []}]):
            # Change the flag with the original wiring and log-derived trim on both sides.
            data = repin.build(FROZEN_TRIMMED, "dynamic", "cal")
        self.assertEqual(data["inside_window_flips"], [("typical_27c", "yes", "no", "")])
        self.assertEqual(data["budget2_flips"], [("typical_27c", "no", "yes", "")])
        self.assertEqual(data["crossing_flips"], [("ff_27c_3.63v (base)", "confirmed", "moved", "")])
        md = repin.markdown(data)
        self.assertIn("| `typical_27c` | yes | no |", md)
        self.assertIn("| `typical_27c` | no | yes |", md)
        self.assertIn("| `ff_27c_3.63v (base)` | confirmed | moved |", md)

    def test_changed_or_unrecorded_probe_time_excludes_the_dynamic_corner(self):
        points = [_legacy_point(log, DYN_NAMES, {"prof": "xend"}) for log in _legacy_logs(FROZEN, "dynend_*.log")]
        changed = next(p for p in points if p.corner == "typical")
        changed.params["p1"] = "3u"
        changed.measurements["ferr_lo"] = 0.002
        with patch.object(dyn, "_reduce_point", return_value={"phase": []}):
            rows = _rows(dyn.supply_dynamic_table(_run_view(points)))
        for row, point in zip(rows, sorted(points, key=lambda p: p.corner)):
            for name in ("t_step", "t_edge", *(f"p{i}" for i in range(1, 13))):
                self.assertEqual(row[name], point.params[name])
                self.assertNotEqual(repin.dyn_window(row), repin.dyn_window(dict(row, **{name: "123u"})))
        older_row = next(row for row in rows if row["bundle"] == "ff")
        del older_row["p9"]
        with patch.object(repin, "new_tables", side_effect=[repin.legacy_tables(), {"supply_dynamic": rows}]):
            data = repin.build("steady", "dynamic", "cal")
        self.assertEqual(data["dyn"]["n"], 1)
        self.assertEqual(data["dyn_flips"], [])
        gaps = {r["corner"]: r for r in data["dyn_missing_comparisons"]}
        self.assertEqual((gaps["typical_27c"]["old"]["p1"], gaps["typical_27c"]["new"]["p1"]), ("2.4", "3"))
        self.assertEqual(gaps["ff_125c"]["new"]["p9"], "missing")

    def test_failed_holds_are_missing_comparisons_in_the_published_tables(self):
        failed = [_legacy_point(log, DYN_NAMES, {"prof": "xend"})
                  for log in _legacy_logs(FROZEN, "dynend_*.log")]
        for point in failed:
            point.measurements = {}
        dynamic = _run_view([])
        dynamic.failed_points = failed
        dyn_table = dyn.supply_dynamic_table(dynamic)
        self.assertEqual(dyn_table.verdict, "incomplete")
        self.assertTrue(all(row["flag_hi_asserted"] == "unknown" for row in _rows(dyn_table)))

        points = [_legacy_point(log, STEADY_NAMES)
                  for log in _legacy_logs(FROZEN_TRIMMED, "f100*_*c_*.log")]
        escalation = next(p for p in points if p.corner_id == "f100x_typical_-40c_3.63v")
        run = _run_view([p for p in points if p is not escalation], _ld_join())
        run.failed_points = (escalation,)
        with tempfile.TemporaryDirectory() as directory:
            for table in [*steady.derive_tables(run), dyn_table]:
                with (Path(directory) / f"{table.name}.csv").open("w", newline="") as handle:
                    writer = csv.writer(handle)
                    writer.writerow(table.columns)
                    writer.writerows(table.rows)
            data = repin.build(directory, directory, "cal")
        self.assertEqual((data["dyn"]["n"], data["dyn"]["rows"], data["dyn_flips"]), (0, [], []))
        self.assertEqual(len(data["dyn_missing_comparisons"]), 3)
        self.assertTrue(all(r["new_evidence"] == "incomplete-trace" for r in data["dyn_missing_comparisons"]))
        self.assertEqual(data["dyn_best"]["typical_27c"]["flag_hi"], "unknown")
        self.assertEqual(data["crossing_flips"], [])
        self.assertEqual(data["crossing_missing_comparisons"],
                         [{"corner": "ff_27c_3.63v (base)", "old_code": 3, "new_code": None,
                           "old": "measured", "new": "measured",
                           "old_verdict": "confirmed", "new_verdict": "confirmed"},
                          {"corner": "typical_-40c_3.63v (x368)", "old_code": 7, "new_code": None,
                           "old": "measured", "new": "incomplete",
                           "old_verdict": "confirmed", "new_verdict": "incomplete"}])
        md = repin.markdown(data)
        self.assertEqual(md.count("| measured | incomplete-trace |"), 3)
        self.assertIn("| `typical_-40c_3.63v (x368)` | 7 | confirmed | unknown | incomplete |", md)

    def test_only_measured_plateau_changes_flip_in_a_partially_measured_record(self):
        points = [_legacy_point(log, DYN_NAMES, {"prof": "xend"}) for log in _legacy_logs(FROZEN, "dynend_*.log")]
        next(p for p in points if p.corner == "typical").measurements["ferr_lo"] = 0.01
        with patch.object(dyn, "_reduce_point", return_value={"phase": []}):
            rows = _rows(dyn.supply_dynamic_table(_run_view(points)))
        # An older reducer called an absent residual unsettled and an absent flag low.
        ff = next(row for row in rows if row["bundle"] == "ff")
        ff.update(ferr_hi="nan", criterion3_verdict="high-plateau-unsettled", lock_hi="nan", flag_hi_asserted="no")
        with patch.object(repin, "new_tables", side_effect=[repin.legacy_tables(), {"supply_dynamic": rows}]):
            data = repin.build("steady", "dynamic", "cal")
        self.assertEqual(data["dyn"]["n"], 2)
        self.assertEqual(data["dyn_flips"], [("typical_27c", "stays-locked", "low-plateau-unsettled", "")])
        crossing, = data["dyn"]["limit_crossings"]
        self.assertEqual((crossing["corner"], crossing["measurement"]), ("typical_27c", "ferr_lo"))
        gap, = data["dyn_missing_comparisons"]
        self.assertEqual((gap["corner"], gap["new_evidence"]), ("ff_125c", "incomplete-measurements"))
        self.assertEqual(data["dyn_best"]["ff_125c"]["verdict"], "incomplete-measurements")
        self.assertEqual(data["dyn_best"]["ff_125c"]["flag_hi"], "unknown")

    def test_power_and_nominal_rail_deviation_cross_independently_of_lock_verdicts(self):
        points = [_legacy_point(log, STEADY_NAMES) for log in _legacy_logs(FROZEN, "f*_*.log")]
        by_id = {p.corner_id: p for p in points}
        by_id["f100_ff_125c_3.63v"].measurements["i_core"] = -0.002
        by_id["f100_typical_27c_3.30v"].measurements["fout"] = 99.91e6
        by_id["f100_typical_27c_3.63v"].measurements["fout"] = 100.09e6
        new = {t.name: _rows(t) for t in steady.derive_tables(_run_view(points))}
        with patch.object(repin, "new_tables", side_effect=[new, {"supply_dynamic": []}]):
            data = repin.build("steady", "dynamic", "cal")
        self.assertEqual(data["flips_frozen"], [])
        self.assertEqual(data["flips_today"], [])
        crossings = {(r["corner"], r["measurement"]): r for r in data["steady"]["limit_crossings"]}
        for corner, measure in (("ff_125c_3.63v", "p_tot_w"), ("typical_27c_3.63v", "fdev_ppm")):
            row = crossings[corner, measure]
            self.assertEqual((row["old_verdict"], row["new_verdict"]), ("PASS", "FAIL"))
            self.assertIn(f"| `{corner}` | `{measure}` |", repin.markdown(data))
        self.assertAlmostEqual(crossings["typical_27c_3.63v", "fdev_ppm"]["new"], 1802, delta=1)
        self.assertIn("min=-1000, max=1000 ppm", repin.markdown(data))
        self.assertIn("5 mW draft target", repin.markdown(data))

    def test_ledger_distinguishes_incomplete_window_from_measured_violation(self):
        for missing_rail, violation in ((3.63, True), (3.30, False), (3.63, False)):
            with self.subTest(missing_rail=missing_rail, violation=violation):
                points = [_legacy_point(log, STEADY_NAMES) for log in _legacy_logs(FROZEN, "f*_*.log")]
                cell = [p for p in points if p.corner == "typical" and p.temp_c == 27 and p.params["fref"] == "12.5e6"]
                failed = next(p for p in cell if p.vdd == missing_rail)
                if violation:
                    next(p for p in cell if p.vdd == 3.30).measurements["vctrl_max"] = 2.75
                run = _run_view(p for p in points if p is not failed)
                failed.measurements = {}
                run.failed_points = (failed,)
                new = {t.name: _rows(t) for t in steady.derive_tables(run)}
                with patch.object(repin, "new_tables", side_effect=[new, {"supply_dynamic": []}]):
                    data = repin.build("steady", "dynamic", "cal")
                self.assertEqual(data["inside_window_flips"], [("typical_27c", "yes", "no", "")] if violation else [])
                self.assertEqual(data["budget2_flips"], [])
                gap, = data["window_missing_comparisons"]
                self.assertEqual(gap["corner"], "typical_27c")
                self.assertEqual(gap["new"]["coverage"], "incomplete")
                self.assertEqual(gap["new"]["inside_window"], "no" if violation else "incomplete")
                self.assertEqual(gap["new"]["budget2_over"], "no" if missing_rail == 3.30 else "incomplete")
                self.assertEqual(data["window_new"]["cells_outside"], int(violation))
                self.assertEqual(data["window_new"]["window_incomplete"], 1)
                self.assertEqual(data["window_new"]["budget2_incomplete"], int(missing_rail != 3.30))
                self.assertEqual(next(r for r in data["window"]["rows"] if r["measurement"] == "margin_mv")["max_abs"], 0)
                md = repin.markdown(data)
                if violation:
                    self.assertEqual(data["window_new"]["tightest_observed_margin"], (-50.0, "typical_27C"))
                    self.assertIn("| `typical_27c` | yes | no |", md)
                    self.assertIn("incomplete / no / incomplete / -50.0", md)
                else:
                    self.assertIn("incomplete / incomplete /", md)

    def test_lock_and_divider_crossings_are_independent_and_use_full_precision(self):
        points = [_legacy_point(log, STEADY_NAMES) for log in _legacy_logs(FROZEN, "f*_*.log")]
        points.extend(_legacy_point(log, STEADY_NAMES) for log in _legacy_logs(FROZEN_TRIMMED, "f100x_*.log"))
        base = next(p for p in points if p.corner_id == "f100_ff_125c_3.63v")
        trimmed = next(p for p in points if p.corner_id == "f100x_ff_27c_3.30v")
        base.measurements.update(lock_lvl=3.267001, nmeas=8.010001)
        trimmed.measurements.update(lock_lvl=2.969999, nmeas=7.989999)
        tables = steady.derive_tables(_run_view(points))
        with tempfile.TemporaryDirectory() as directory:
            for table in tables:
                with (Path(directory) / f"{table.name}.csv").open("w", newline="") as handle:
                    writer = csv.writer(handle)
                    writer.writerow(table.columns)
                    writer.writerows(table.rows)
            (Path(directory) / "supply_dynamic.csv").write_text("bundle,temp_c,best_row\n")
            command = [sys.executable, str(TB / "repin_delta.py"), "--steady", directory,
                       "--dyn", directory, "--cal", "calibration"]
            data = json.loads(subprocess.check_output(command, text=True))
            md = subprocess.check_output(command + ["--markdown"], text=True)
        self.assertEqual(data["flips_frozen"], [])
        self.assertEqual(data["flips_today"], [])
        self.assertFalse(any(r[0] == "ff_27c_3.30v (x368)" for r in data["trimmed_flips"]))
        for block, corner, lock_verdicts, ratio in (
            ("steady", "ff_125c_3.63v", ("FAIL", "PASS"), 8.010001),
            ("trimmed", "ff_27c_3.30v (x368)", ("PASS", "FAIL"), 7.989999),
        ):
            crossings = {r["measurement"]: r for r in data[block]["limit_crossings"] if r["corner"] == corner}
            lock = crossings["lock_lvl_v"]
            self.assertEqual((lock["old_verdict"], lock["new_verdict"]), lock_verdicts)
            nmeas = crossings["nmeas"]
            self.assertEqual((nmeas["old_verdict"], nmeas["new_verdict"], nmeas["new"]), ("PASS", "FAIL", ratio))
            for measurement in ("lock_lvl_v", "nmeas"):
                self.assertIn(f"| `{corner}` | `{measurement}` |", md)

    def test_crossings_back_to_the_inclusive_bounds_and_missing_measurements(self):
        key = ("ff", "27", "3.63", "x368")
        over = {key: {"p_tot_w": 0.005000001, "fdev_ppm": -1000.01, "ferr": -0.001000001,
                      "phi_b_s": -1.600001e-9, "nmeas": 8.010001, "fout_hz": 99.899999e6,
                      "lock_lvl_v": 3.266999, "vctrl_min_v": 0.899999, "vctrl_max_v": 2.700001}}
        edge = {key: {"p_tot_w": 0.005, "fdev_ppm": -1000, "ferr": -0.001,
                      "phi_b_s": -1e-9, "nmeas": 8.01, "fout_hz": 99.9e6,
                      "lock_lvl_v": 3.267, "vctrl_min_v": 0.9, "vctrl_max_v": 2.7}}
        flips = repin.steady_limit_crossings(over, edge)
        expected = set(over[key])
        self.assertEqual({r["measurement"] for r in flips}, expected)
        self.assertEqual(len(flips), len(expected) + 1)  # both phase bounds
        self.assertTrue(all((r["corner"], r["old_verdict"], r["new_verdict"]) ==
                            ("ff_27c_3.63v (x368)", "FAIL", "PASS") for r in flips))
        trim_flips = repin.steady_limit_crossings(over, edge, frozen_phase=False)
        self.assertEqual(len(trim_flips), len(expected))
        self.assertFalse(any("frozen" in r["limit"] for r in trim_flips))
        self.assertEqual(repin.steady_limit_crossings(over, {key: {"fdev_ppm": "nan"}}), [])

    def test_legacy_partial_window_row_cannot_certify_the_window(self):
        row = next(r for r in repin.legacy_tables()["vctrl_window"] if r["bundle"] == "typical" and r["temp_c"] == "27")
        del row["window_complete"]
        row["vctrl_3p30_v"] = ""
        evidence = repin.window_evidence(row)
        self.assertEqual((evidence["coverage"], evidence["inside_window"], evidence["budget2_over"]),
                         ("incomplete", "incomplete", "no"))

    def test_cli_outputs_complete_deltas_and_flips_from_separate_records(self):
        frozen = repin.legacy_tables()
        before = frozen["supply_steady"][0]
        after = "FAIL:fout" if before["verdict_frozen_phi"] == "PASS" else "PASS"
        corner = repin.key_label((before["bundle"], before["temp_c"], before["vdd_v"]))
        old = before["verdict_frozen_phi"]
        before["verdict_frozen_phi"] = after
        trimmed = repin.legacy_tables(FROZEN_TRIMMED, "f100*_*c_*.log")["supply_steady"]
        trimmed_ids = {r["corner_id"] for r in trimmed}
        frozen["supply_steady"] = [r for r in frozen["supply_steady"] if r["corner_id"] not in trimmed_ids] + trimmed
        for row in trimmed:
            row["fdev_ppm"] = "999"  # the successor's base-reference column is irrelevant to this comparison
            if row["corner_id"] == "f100x_ff_27c_3.30v":
                row["verdict"] = "PASS"
        moving = _legacy_point(CORNERS / FROZEN / "f100_ff_125c_3.63v.log", STEADY_NAMES)
        residual = 3.125625e-5
        moving.measurements.update(ferr=residual, phi_a=moving.measurements["phi_b"] - residual * 3.2e-6)
        (moving_row,) = _rows(_table(steady.derive_tables(_run_view([moving])), "supply_steady"))
        frozen["supply_steady"] = [moving_row if row["corner_id"] == moving.corner_id else row
                                   for row in frozen["supply_steady"]]
        with tempfile.TemporaryDirectory() as directory:
            steady_dir, dyn_dir = [Path(directory) / name for name in ("steady", "dynamic")]
            for folder in (steady_dir, dyn_dir):
                folder.mkdir()
            for name, rows in frozen.items():
                with (steady_dir / f"{name}.csv").open("w", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=tuple(rows[0]))
                    writer.writeheader()
                    writer.writerows(rows)
            points = [_legacy_point(log, DYN_NAMES, {"prof": "xend"})
                      for log in _legacy_logs(FROZEN, "dynend_*.log")]
            next(p for p in points if p.corner == "ss").measurements.update(
                ferr_lo=0.00100001, ferr_hi=-0.002)
            next(p for p in points if p.corner == "ff").measurements["ferr_hi"] = 0.004
            next(p for p in points if p.corner == "typical").measurements["ferr_end"] = -0.002
            with patch.object(dyn, "_reduce_point", return_value={"phase": []}):
                dyn_rows = _rows(dyn.supply_dynamic_table(_run_view(points)))
            with (dyn_dir / "supply_dynamic.csv").open("w", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=tuple(dyn_rows[0]))
                writer.writeheader()
                writer.writerows(dyn_rows)
            command = [sys.executable, str(TB / "repin_delta.py"), "--steady", str(steady_dir),
                       "--dyn", str(dyn_dir), "--cal", "calibration"]
            out = subprocess.run(command, capture_output=True, text=True, check=True).stdout
            data = json.loads(out)
            self.assertEqual((data["split"]["n"], data["window"]["n"], data["dyn"]["n"]), (9, 15, 3))
            self.assertEqual(data["flips_frozen"][0][:3], [corner, old, after])
            self.assertEqual(data["trimmed_flips"], [["ff_27c_3.30v (x368)", "FAIL:phi", "PASS", ""]])
            ppm = next(r for r in data["trimmed"]["rows"] if r["measurement"] == "fdev_ppm")
            self.assertEqual(ppm["max_abs"], 0)
            self.assertIn("99.9e6, max=100.1e6", data["steady"]["rows"][0]["limit"])
            moving_result = next(row for row in data["settled_new"] if row[0] == "ff_125c_3.63v")
            self.assertAlmostEqual(moving_result[2], 0.10002)
            self.assertEqual(moving_result[3], "moving")
            crossings = {(row["corner"], row["measurement"]): row
                         for row in data["dyn"]["limit_crossings"]}
            self.assertEqual(set(crossings), {("ss_-40c", "ferr_lo"), ("ss_-40c", "ferr_hi"),
                                             ("ff_125c", "ferr_hi"), ("typical_27c", "ferr_end")})
            for row in crossings.values():
                self.assertEqual((row["old_verdict"], row["new_verdict"]), ("PASS", "FAIL"))
            self.assertEqual(crossings[("ss_-40c", "ferr_lo")]["new"], 0.00100001)
            high = next(row for row in data["dyn"]["rows"] if row["measurement"] == "ferr_hi")
            self.assertEqual(high["worst"], "ff_125c")
            md = subprocess.run(command + ["--markdown"], capture_output=True, text=True, check=True).stdout
            self.assertIn(f"| `{corner}` | {old} | {after} |", md)
            self.assertIn("Independent step/ramp plateau crossings", md)
            for (pvt, measurement), row in crossings.items():
                self.assertIn(f"| `{pvt}` | `{measurement}` | {row['limit']} | "
                              f"{row['old']} | {row['new']} | PASS | FAIL |", md)


# --------------------------------------------------------------------------
# the per-job provenance table
# --------------------------------------------------------------------------

class TestJobProvenance(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.exp = self.root / "sim" / "supply-sensitivity"
        manifest_dir = patch.object(artifacts, "MANIFEST_DIR", self.root / "manifests" / "artifacts")
        manifest_dir.start()
        self.addCleanup(manifest_dir.stop)
        self._old_exp = provenance.EXP
        provenance.EXP = self.exp

    def tearDown(self):
        provenance.EXP = self._old_exp
        self.tmp.cleanup()

    @staticmethod
    def _worker_env(pdk: str) -> str:
        return (
            "== ngspice\n******\n** ngspice-47 : Circuit level simulation program\n"
            "== spiceinit\nd6efd5b23e4c9bcb6d97e0516269077b983e81ac453ca7ec74f412cfc0efd385  .spiceinit\n"
            f"== pdk_variant_dir /opt/pdk/gf180mcuD\nopen_pdks {pdk}\n== image manifest\n"
            '{"built_at": "2026-12-15T03:25:41Z"}\n')

    def _job(self, record: str, stem: str, log: bytes, committed: bytes | None, pdk: str,
             *, raw=False, suffix="0c017bb6") -> str:
        job_id = f"gf180-pll-sim-{stem}-{suffix}"
        rundir = self.exp / "work" / record
        if raw:
            rundir = rundir / f"{stem}.d"
        outputs = rundir / f".batch-{job_id}" / "outputs"
        outputs.mkdir(parents=True)
        (outputs / f"{stem}.spice").write_text("* deck\n")
        (outputs / "pll_top.spice").write_text("* DUT upload\n")
        (outputs / "ngspice.log").write_bytes(log)
        (outputs / "ngspice.host").write_text("ip-172-31-75-26\n")
        (outputs / "ngspice.env").write_text(self._worker_env(pdk))
        if committed is not None:
            (self.exp / "corners" / record).mkdir(parents=True, exist_ok=True)
            (self.exp / "corners" / record / f"{stem}.log").write_bytes(committed)
        return job_id

    def test_one_row_per_collected_job_with_its_own_stamp_and_a_log_match(self):
        record = "20261221-043341-de47ed5"
        log = b"vpre0 output\n"
        job_id = self._job(record, "vpre0_typical_27c_3.30v_f100b5vc1p7999", log, log, "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7")
        self._job(record, "vpre1_typical_27c_3.30v_f100b5vc1p7999", b"vpre1 output\n", b"vpre1 output\n", "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7")
        rows = provenance.collect(record)
        self.assertEqual([r["corner_id"] for r in rows],
                         ["vpre0_typical_27c_3.30v_f100b5vc1p7999", "vpre1_typical_27c_3.30v_f100b5vc1p7999"])
        row = rows[0]
        self.assertEqual(row["job_id"], job_id)
        self.assertEqual(row["log_match"], "yes")
        self.assertEqual(row["committed_log_sha256"], hashlib.sha256(log).hexdigest())
        self.assertEqual((row["executing_simulator"], row["open_pdks"], row["image_built_at"], row["host"]),
                         ("ngspice-47", "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7", "2026-12-15T03:25:41Z", "ip-172-31-75-26"))
        self.assertEqual(row["simulator_init_sha256"],
                         "d6efd5b23e4c9bcb6d97e0516269077b983e81ac453ca7ec74f412cfc0efd385")

    def test_a_log_that_differs_from_the_committed_one_is_a_mismatch_not_a_match(self):
        record = "20261221-043939-92957f4"
        self._job(record, "vpre0_ss_27c_3.63v_f100b5vc2p3581", b"job log\n", b"other bytes\n", "f6eeac7" + "0" * 57)
        row = provenance.collect(record)[0]
        self.assertEqual(row["log_match"], "no")
        self.assertEqual(row["problem"], "no matching job log")
        self.assertNotEqual(row["committed_log_sha256"], row["job_log_sha256"])

    def test_write_requires_an_init_checksum_and_full_pdk_revision(self):
        revision = "46b92f8" + "a" * 33
        valid_env = self._worker_env(revision)
        checksum_line = valid_env.split("== spiceinit\n", 1)[1].splitlines()[0]
        cases = (
            ("missing-init", "simulator_init_sha256", valid_env.replace(
                checksum_line, "sha256sum: .spiceinit: No such file or directory")),
            ("long-checksum", "simulator_init_sha256", valid_env.replace(checksum_line, "a" + checksum_line)),
            ("unknown-pdk", "open_pdks", self._worker_env("unknown")),
            ("short-pdk", "open_pdks", self._worker_env(revision[:7])),
            ("long-pdk", "open_pdks", self._worker_env(revision + "a")),
        )
        for record, field, invalid_env in cases:
            with self.subTest(record=record):
                job = self._job(record, "vpre0_x_y", b"log\n", b"log\n", revision)
                worker_env = self.exp / "work" / record / f".batch-{job}/outputs/ngspice.env"
                table = self.exp / "corners" / record / "executing-job-provenance.csv"
                worker_env.write_text(invalid_env)
                stdout = io.StringIO()
                stderr = io.StringIO()
                with patch.object(sys, "argv", ["job_provenance.py", record, "--write"]), \
                        redirect_stdout(stdout), redirect_stderr(stderr):
                    self.assertEqual(provenance.main(), 1, stdout.getvalue())
                    self.assertIn("0/1 phase log(s) with complete job evidence", stdout.getvalue())
                    self.assertIn(f"vpre0_x_y: invalid or missing worker environment fields: {field}",
                                  stderr.getvalue())
                    self.assertFalse(table.exists())
                    worker_env.write_text(valid_env)
                    self.assertEqual(provenance.main(), 0)
                rows = _csv(table)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["open_pdks"], revision)
                self.assertEqual(rows[0]["simulator_init_sha256"], checksum_line.split()[0])

    def test_published_fresh_and_adopted_phases_require_matching_worker_logs(self):
        record = "successor"
        pdk = "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
        tb = tb_mod.load(EXP / "testbench-vpre")
        fresh, adopted = tb.declared_grid()[:2]
        worker = (b"Reference value: 0.1\rReference value: 0.2\r\n"
                  b"tclkn0 = 1e-6\nf_at_v0 = 8.5e7\ntclkn1 = 9e-7\nf_at_v1 = 9.5e7\n")
        legacy = worker.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        worker_sha = hashlib.sha256(worker).hexdigest()
        legacy_sha = hashlib.sha256(legacy).hexdigest()
        self.assertNotEqual(worker_sha, legacy_sha)
        model = fake_pdk(self.root / "gf180mcuD")
        transport = _FakeTransport(["done"], outputs={
            batch.LOG_NAME: worker.decode(), batch.ENV_NAME: self._worker_env(pdk), batch.RC_NAME: "0"})
        backend = batch.BatchBackend(pdk_variant_dir=model.path, pdk_variant=model.variant,
                                     config=_config(self.root), apply=True, runner=transport)
        work = self.exp / "work" / record
        record_dir = self.exp / "corners" / record
        self.assertEqual(runner.run_point(tb, model, fresh, work, log_dir=record_dir, backend=backend).status, "ok")
        expected = {}
        for phase, job in zip(tb.run_phases, backend.jobs, strict=True):
            stem = phase.run_id(fresh.corner_id)
            self.assertEqual((record_dir / f"{stem}.log").read_bytes(), worker)
            expected[stem] = (job.job_id, worker_sha, worker_sha, "raw")

        stored = {}
        for phase in tb.run_phases:
            stem = phase.run_id(adopted.corner_id)
            job_id = self._job("older-attempt", stem, worker, None, pdk)
            stored[stem] = legacy_sha
            expected[stem] = (job_id, worker_sha, legacy_sha, "legacy-newlines")

        def fetch(sha, dest):
            self.assertEqual(sha, legacy_sha)
            dest.write_bytes(legacy)
            return True

        with patch.object(artifacts, "lookup_stored_points", return_value=({adopted.corner_id: stored}, ["older-attempt"])), \
                patch.object(artifacts, "fetch_stored_log", side_effect=fetch):
            replay, _ = _adopt_stored_points(tb, [adopted], work, record_dir, "fingerprint")
        self.assertEqual(replay[adopted.corner_id].status, "ok")
        (record_dir / "raw_measures.csv").write_text("measurements\n")
        older_work = self.exp / "work" / "older-attempt"
        before = provenance.collect(record, (older_work,))
        # Publish through the end-of-run writer. Only klt's object store is stubbed.
        writer = self.root / "sim/lib/artifact-put.sh"
        writer.parent.mkdir()
        shutil.copy2(artifacts.PUT_SCRIPT, writer)
        klt = self.root / "klt"
        klt.write_text(MERGE_KLT)
        klt.chmod(0o755)
        with patch.object(artifacts, "STAGE_DIR", self.root / "sim/.artifact-stage"), patch.dict(
            os.environ, {"PATH": f"{self.root}:{os.environ['PATH']}", "KLT_ARTIFACT_BROKER": "local-fixture"}
        ):
            self.assertEqual(artifacts.store(self.exp.name, record, sorted(record_dir.iterdir()), writer), 0)
        self.assertEqual(list(record_dir.iterdir()), [])
        self.assertEqual(provenance.collect(record, (older_work,)), before)
        command = ["job_provenance.py", record, "--write"]
        with patch.object(sys, "argv", command):
            self.assertEqual(provenance.main(), 1)
        table = record_dir / "executing-job-provenance.csv"
        self.assertFalse(table.exists())
        with patch.object(sys, "argv", command + ["--job-work-dir", str(older_work)]):
            adopted_job = expected[tb.run_phases[0].run_id(adopted.corner_id)][0]
            worker_log = older_work / f".batch-{adopted_job}/outputs/ngspice.log"
            worker_log.write_bytes(b"wrong worker log")
            self.assertEqual(provenance.main(), 1)
            self.assertFalse(table.exists())
            worker_log.write_bytes(worker)
            self.assertEqual(provenance.main(), 0)
        rows = _csv(table)
        self.assertEqual({r["corner_id"]: (r["job_id"], r["job_log_sha256"],
                                           r["committed_log_sha256"], r["log_match_mode"]) for r in rows}, expected)

    def test_a_job_that_never_ran_is_skipped_and_the_table_is_append_only(self):
        record = "20261221-043939-92957f4"
        outputs = self.exp / "work" / record / ".batch-gf180-pll-sim-vpre0_x_y-0c017bb6" / "outputs"
        outputs.mkdir(parents=True)          # uploaded, never collected: no log
        self.assertEqual(provenance.collect(record), [])
        (self.exp / "corners" / record).mkdir(parents=True)
        (self.exp / "corners" / record / "executing-job-provenance.csv").write_text("# record_id: x\n")
        with self.assertRaises(SystemExit):
            provenance.write(record, [{"corner_id": "x"}])

    def test_raw_jobs_in_current_and_adopted_attempts_must_match_uniquely(self):
        pdk = "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
        fresh, adopted = "typical_27c_3.30v_xend", "ss_-40c_3.30v_dflt"
        fresh_id = self._job("current", fresh, b"fresh", b"fresh", pdk, raw=True)
        adopted_id = self._job("earlier", adopted, b"adopted\r\n", None, pdk, raw=True)
        (self.exp / "corners/current" / f"{adopted}.log").write_bytes(b"adopted\n")
        earlier = self.exp / "work/earlier"
        rows = provenance.collect("current", (earlier,))
        self.assertEqual({(r["job_id"], r["log_match"], r["problem"]) for r in rows},
                         {(fresh_id, "yes", ""), (adopted_id, "yes", "")})
        other_id = self._job("current", adopted, b"adopted\n", None, pdk, suffix="deadbeef")
        row = next(r for r in provenance.collect("current", (earlier,)) if r["corner_id"] == adopted)
        self.assertIn("multiple matching jobs", row["problem"])
        self.assertIn(adopted_id, row["problem"])
        self.assertIn(other_id, row["problem"])


def _wr(t: float, vctrl: float, lock: float, vdd: float, fb: float, ref: float) -> str:
    """One `wrdata ... v(vctrl) v(lock) v(vdd) v(fb) v(ref)` line: a (t, value)
    pair per vector."""
    return "%.9e %.6e %.6e %.6e %.6e %.6e %.6e %.6e %.6e %.6e\n" % (
        t, vctrl, t, lock, t, vdd, t, fb, t, ref)


def _square(t: float, f: float, delay: float) -> float:
    """+1 for the first half of each period, -1 for the second."""
    return 1.0 if ((t - delay) * f) % 1.0 < 0.5 else -1.0


if __name__ == "__main__":
    unittest.main()
