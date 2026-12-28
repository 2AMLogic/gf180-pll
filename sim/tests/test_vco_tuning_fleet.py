"""vco-tuning-range deck-list transport: grid identity, deck bytes, receipts, archive membership."""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SIM = Path(__file__).resolve().parents[1]
EXP = SIM / "vco-tuning-range"
BENCH = EXP / "testbench"


def load_campaign_modules():
    """Import this campaign's transport modules by path.

    sim/mc-cp-mismatch's testbench ships modules of the same names, and
    under ``unittest discover`` both test modules share one interpreter:
    a plain ``import fleet_batch`` would return whichever campaign's module
    was imported first. Load by file under the plain names (so
    ``fleet_archive``'s own ``from fleet_batch import`` resolves to this
    campaign's), then put the interpreter's previous entries back.
    """
    names = ("fleet_batch", "fleet_archive")
    saved = {name: sys.modules.get(name) for name in names}
    try:
        for name in names:
            spec = importlib.util.spec_from_file_location(name, BENCH / f"{name}.py")
            sys.modules[name] = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(sys.modules[name])
        return sys.modules["fleet_batch"], sys.modules["fleet_archive"]
    finally:
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


fleet, fleet_archive = load_campaign_modules()


def compose(grid, work, **env):
    run([str(BENCH / "run_batch.sh"), "compose", grid], env=dict(os.environ, RUN_BATCH_WORK=str(work), **env))


def run(cmd, env=None, check=True):
    return subprocess.run(cmd, env=env, check=check, capture_output=True, text=True)


def deck_cards(path):
    """The deck's ngspice cards: generated header comments dropped."""
    return [line for line in path.read_text().splitlines() if not line.startswith("*")]


def without_pin(cards):
    return [line for line in cards if line not in (".control", ".endc") and "num_threads" not in line]


class GridIdentity(unittest.TestCase):
    def test_control_grid_is_the_runners_control_points_times_five_runs(self):
        points = run([str(BENCH / "run_mismatch.sh"), "--control-points"]).stdout.splitlines()
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            compose("control", work / "control")
            units = fleet.expected_units(work / "control" / "batch")
        expected = set()
        for point in points:
            stage, libs, bundle, temp, vdd, vctrl, b0, b1, b2, fnom, lo, hi = point.split()
            for runtag, mism, seed in [("mc1_seedA_run1", 1, 1), ("mc1_seedA_run2", 1, 1), ("mc1_seedB", 1, 97),
                                       ("mc0_seedA", 0, 1), ("mc0_seedB", 0, 97)]:
                expected.add(f"ctl_{stage}_{bundle}_{temp}c_{vdd}v_{runtag}")
        self.assertEqual(set(units), expected)
        self.assertEqual(len(units), 25 * 5)

    def test_sample_grids_reproduce_the_predecessors_counts_and_corners(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for grid, count in (("nominal", 50), ("band0", 100), ("pairgrid", 2200)):
                compose(grid, work / grid)
                units = fleet.expected_units(work / grid / "batch")
                self.assertEqual(len(units), count, grid)
                corners = {u["corner"] for u in units.values()}
                if grid == "nominal":
                    self.assertEqual(corners, {"typical_27c_3.30v"})
                    self.assertEqual({t.rsplit("_seed", 1)[0] for t in units}, {"band0", "band7"})
                elif grid == "band0":
                    self.assertEqual(corners, {"ss_125c_3.63v"})
                else:
                    self.assertEqual(len(corners), 11)
                    self.assertIn("pair_ss_125c_3.63v_b0b1_seed200", units)
        self.assertEqual(run([str(BENCH / "run_band_pair_worst_corner.sh"), "--grid"]).returncode, 0)


class DeckBytes(unittest.TestCase):
    """A fleet unit deck is simenv_run_deck's composition plus the three documented differences."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.work = Path(cls.tmp.name)
        cls.pdk = cls.work / "pdk"
        (cls.pdk / "gf180mcuD" / "libs.tech" / "ngspice").mkdir(parents=True)
        stub = cls.work / "bin"
        stub.mkdir()
        # The stub leaves an empty log where simenv_run_deck expects one, so a
        # stale log from an earlier real run of the same tag cannot be read.
        (stub / "ngspice").write_text("#!/bin/sh\n: > ngspice.log\nexit 0\n")
        (stub / "ngspice").chmod(0o755)
        cls.env = dict(os.environ, GF180_PDK_ROOT=str(cls.pdk / "gf180mcuD"), SIM_NGSPICE_BIN=str(stub / "ngspice"),
                       PDK_ROOT=str(cls.pdk), SIM_FLEET_REPLAY="0", PATH=f"{stub}:{os.environ['PATH']}")
        for grid in ("nominal", "band0", "pairgrid", "control"):
            compose(grid, cls.work / grid)
        # One local unit per runner, composed by simenv_run_deck itself with a stub engine.
        for name in ("work-mismatch/band0_seed001", "work-band0-worst-corner/band0_seed001",
                     "work-band-pair-worst-corner/pair_ss_125c_3.63v_b0b1_seed001"):
            shutil.rmtree(EXP / name, ignore_errors=True)
        for script, args in (("run_mismatch.sh", ["--one", "0", "0", "0", "0", "6526290", "1"]),
                             ("run_band0_worst_corner.sh", ["--one", "1"]),
                             ("run_band_pair_worst_corner.sh", ["--one", "8", "1"])):
            # The stub engine prints no measurements, so the runner's parser
            # fails afterwards; the composed deck.sp is written before that.
            run([str(BENCH / script), *args, str(cls.work / "out.csv")], env=cls.env, check=False)

    @classmethod
    def tearDownClass(cls):
        for name in ("work-mismatch/band0_seed001", "work-band0-worst-corner/band0_seed001",
                     "work-band-pair-worst-corner/pair_ss_125c_3.63v_b0b1_seed001"):
            shutil.rmtree(EXP / name, ignore_errors=True)
        cls.tmp.cleanup()

    def local_deck(self, tag):
        cards = deck_cards(EXP / tag / "deck.sp")
        return [line.replace(f"{self.pdk}/", "$PDK_ROOT/") for line in cards]

    def fleet_deck(self, grid, tag):
        return without_pin(deck_cards(self.work / grid / "batch" / "decks" / f"{tag}.spice"))

    def assert_same_cards(self, grid, tag, local_tag):
        local = [line.replace(f'.include "{EXP}/testbench/', '.include "') for line in self.local_deck(local_tag)]
        self.assertEqual(self.fleet_deck(grid, tag), local)

    def test_single_band_sample_deck(self):
        self.assert_same_cards("nominal", "band0_seed001", "work-mismatch/band0_seed001")

    def test_band0_worst_corner_deck(self):
        self.assert_same_cards("band0", "band0_seed001", "work-band0-worst-corner/band0_seed001")

    def test_two_band_pair_deck(self):
        self.assert_same_cards("pairgrid", "pair_ss_125c_3.63v_b0b1_seed001",
                               "work-band-pair-worst-corner/pair_ss_125c_3.63v_b0b1_seed001")

    def test_control_deck_is_the_sample_deck_at_the_same_point_switch_and_seed(self):
        # control_run_one and run_band0_worst_corner.sh's run_one size the same
        # point (ss/125C/3.63V, Vctrl=2.7V, band 0, +/-30%) identically; only the tag differs.
        control = self.fleet_deck("control", "ctl_band0_vc2.7_ss_125c_3.63v_mc1_seedA_run1")
        sample = self.fleet_deck("band0", "band0_seed001")
        self.assertEqual(control, sample)

    def test_every_unit_deck_carries_the_thread_pin_and_no_run(self):
        decks = list((self.work / "pairgrid" / "batch" / "decks").glob("pair_*.spice"))
        self.assertEqual(len(decks), 2200)
        for deck in decks[:5]:
            cards = deck_cards(deck)
            pin = cards.index(".control")
            self.assertEqual(cards[pin:pin + 4], [".control", "  set num_threads=1", ".endc",
                                                 '.include "tb_vco_band_pair.sp"'])
            self.assertNotIn("run", [line.strip() for line in cards])


class Transport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name) / "pairgrid"
        self.batch = self.work / "batch"
        decks = self.batch / "decks"
        decks.mkdir(parents=True)
        self.tags = ["pair_ss_125c_3.63v_b0b1_seed001", "pair_ss_125c_3.63v_b0b1_seed002"]
        for tag in self.tags:
            (decks / f"{tag}.spice").write_text(f"* {tag}\n")
        shutil.copyfile(BENCH / "tb_vco_band_pair.sp", decks / "tb_vco_band_pair.sp")
        shutil.copyfile(SIM.parent / "design/netlist/vco.spice", decks / "vco.spice")
        rows = [f"{tag}\tpair\tss_125c_3.63v_b0b1\t1800\ttb_vco_band_pair.sp\n" for tag in self.tags]
        (self.batch / "units.tsv").write_text("".join(rows))
        self.units = fleet.expected_units(self.batch)
        self.assertEqual(self.units[self.tags[0]]["key"]["includes"], {
            "tb_vco_band_pair.sp": fleet.sha((decks / "tb_vco_band_pair.sp").read_bytes()),
            "vco.spice": fleet.sha((decks / "vco.spice").read_bytes())})
        self.worker = {"capture": "ok", "pdk": {"variant": fleet.PDK["variant"], "stamp_scope": "executed",
                       "stamp_text": "open_pdks " + fleet.PDK["open_pdks"]},
                       "simulator": {"version_probe": "ok", "version_banner": "** ngspice-47 :"}}
        self.stdout = (b"MCVCOPAIR_A tp=4.1E-07 f=9.75E+06 i=1.0E-04\n"
                       b"MCVCOPAIR_B tp=5.3E-07 f=7.4E+06 i=7.9E-05\n")

    def attach(self, cmd):
        if "--job-status" in cmd:
            return json.dumps({"job_id": cmd[-1], "state": "done", "terminal": True})
        out = Path(cmd[cmd.index("-o") + 1])
        rows = []
        for deck in fleet.load(Path(cmd[2]))["decks"]:
            tag = deck["id"]
            key = self.units[tag]["key"]
            row = {"id": tag, "deck_sha256": key["deck_sha256"], "status": "pass", "exit_code": 0}
            (out / tag).mkdir(parents=True)
            (out / tag / "stdout.bin").write_bytes(self.stdout)
            fleet.save(out / tag / "unit.json", {"key": key, "result": row})
            rows.append(row)
        return json.dumps({"backend": "batch", "status": "pass", "units": rows,
                           "environment": {"remote": {"job_id": "job-1", "worker_environment": self.worker}}})

    def collect_all(self):
        fleet.main("compose", self.batch)
        name, = fleet.load(self.batch / "requests.json")["requests"]
        request = fleet.load(self.batch / name)
        self.assertEqual([d["id"] for d in request["decks"]], self.tags)
        self.assertEqual(request["options"], {"timeout_s": 1800})
        self.assertEqual(request["batch"]["capacity_wait_s"], 600)
        fleet.save(self.batch / "accepted.json", {name: "job-1"})
        with patch.object(subprocess, "check_output", side_effect=self.attach):
            fleet.main("collect", self.batch)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            fleet.main("verify", self.batch)
        self.assertEqual(out.getvalue().strip(), "verified all 2 expected units")
        receipts = {tag: fleet.load(self.work / tag / "fleet.json") for tag in self.tags}
        self.assertEqual({r["source_grid"] for r in receipts.values()}, {"pairgrid"})
        self.assertEqual({r["job_id"] for r in receipts.values()}, {"job-1"})
        return receipts

    def test_collect_then_verify_and_recompose_is_a_no_op(self):
        self.collect_all()
        fleet.main("compose", self.batch)
        self.assertEqual(fleet.load(self.batch / "requests.json")["requests"], [])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            fleet.main("simulator", self.batch)
        self.assertEqual(out.getvalue().strip(), "ngspice-47")

    def test_verify_rejects_a_wrong_pdk_simulator_or_changed_stdout(self):
        receipts = self.collect_all()
        directory = self.work / self.tags[0]
        for field, wrong, message in [("stamp_scope", "image", "worker PDK"),
                                      ("version_banner", "ngspice-46", "simulator")]:
            with self.subTest(field=field):
                altered = json.loads(json.dumps(receipts[self.tags[0]]))
                altered["worker_environment"]["pdk" if field == "stamp_scope" else "simulator"][field] = wrong
                fleet.save(directory / "fleet.json", altered)
                with self.assertRaisesRegex(ValueError, message):
                    fleet.main("verify", self.batch)
        fleet.save(directory / "fleet.json", receipts[self.tags[0]])
        (directory / "ngspice.log").write_bytes(self.stdout.replace(b"f=9.75E+06", b"f=9.7E+06"))
        with self.assertRaisesRegex(ValueError, "stdout"):
            fleet.main("verify", self.batch)

    def test_check_log_requires_both_bands_and_refuses_an_ngspice_error(self):
        fleet.check_log(self.stdout, "pair")
        for bad in (self.stdout.splitlines(keepends=True)[0], b"Error: measure failed\n" + self.stdout,
                    b"MCVCOPAIR_A tp=1 f=nan i=1e-4\nMCVCOPAIR_B tp=1 f=7.4E+06 i=7.9E-05\n"):
            with self.subTest(bad=bad[:30]):
                with self.assertRaises(ValueError):
                    fleet.check_log(bad, "pair")
        fleet.check_log(b"f1 = 7.18167e+06\ni1 = 6.50039e-05 from= 1e-06 to= 2e-06\n", "single")
        with self.assertRaisesRegex(ValueError, "missing measurement"):
            fleet.check_log(b"f1 = 7.18167e+06\n", "single")


class ArchiveMembership(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)

    def test_control_csv_selects_its_units_and_the_sample_grid_its_own(self):
        (self.directory / "negative_control.csv").write_text(
            "# provenance\nstage,corner,run,sw_stat_mismatch,rndseed,metric,value\n"
            "band0_vc1.8,typical_27c_3.30v,mc1_seedA_run1,1,1,f1,7e+06\n")
        (self.directory / "mismatch.csv").write_text("# provenance\nband,seed,f_hz,i_a\n0,1,7e+06,1e-5\n7,25,2.8e+08,4e-4\n")
        tags, csvs = fleet_archive.record_tags(self.directory, "nominal")
        self.assertEqual(tags, {"control": {"ctl_band0_vc1.8_typical_27c_3.30v_mc1_seedA_run1"},
                                "nominal": {"band0_seed001", "band7_seed025"}})
        self.assertEqual(csvs, ["negative_control.csv", "mismatch.csv"])
        (self.directory / "per_point.csv").write_text("point_id\n")
        (self.directory / "mismatch.csv").write_text("point_id,seed\nss_125c_3.63v_b0b1,200\n")
        tags, csvs = fleet_archive.record_tags(self.directory, "pairgrid")
        self.assertEqual(tags["pairgrid"], {"pair_ss_125c_3.63v_b0b1_seed200"})
        self.assertEqual(csvs, ["negative_control.csv", "mismatch.csv", "per_point.csv"])
        (self.directory / "negative_control.csv").unlink()
        tags, csvs = fleet_archive.record_tags(self.directory, "control")
        self.assertEqual(tags, {"control": set()})
        self.assertEqual(csvs, [])

    def test_execution_summary_names_each_source_grid_once(self):
        evidence = {
            "jobs": {"job-A": {"hostname": "unavailable"}, "job-B": {"hostname": "worker-a"}},
            "units": {
                "ctl_one": {"job_id": "job-A", "source_grid": "control"},
                "band0_seed001": {"job_id": "job-B", "source_grid": "nominal"},
                "band0_seed002": {"job_id": "job-B", "source_grid": "nominal"},
            },
        }
        with contextlib.redirect_stdout(io.StringIO()) as out:
            print(fleet_archive.execution_summary(evidence, "nominal"))
        self.assertEqual(out.getvalue().splitlines(), [
            "  - Execution backend: `batch` (klt deck list). The receipts cover 3 units from 2 jobs.",
            "  - Execution hosts (unit counts): `worker-a` (2), unattributed (1)",
            "  - Control units: 1 reused from the `control` grid (1 job).",
            "  - Sample units: 2 from the `nominal` grid (1 job).",
        ])


if __name__ == "__main__":
    unittest.main()
