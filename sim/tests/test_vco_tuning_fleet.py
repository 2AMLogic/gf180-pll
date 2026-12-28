"""vco-tuning-range deck-list transport: grid identity, deck bytes, receipts, archive membership."""

import contextlib
import csv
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


def mirror(root):
    """Copy what the runners need into `root`, so a test never writes the checkout."""
    for name in ("sim/lib", "sim/vco-tuning-range/testbench"):
        shutil.copytree(SIM.parent / name, root / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("sim/pdk.json", "design/netlist/vco.spice"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SIM.parent / name, root / name)
    return root / "sim/vco-tuning-range"


def stub_tools(root):
    """A stub PDK, `ngspice` and `klt`; returns the environment that selects them."""
    (root / "pdk" / "gf180mcuD" / "libs.tech" / "ngspice").mkdir(parents=True)
    for name in ("design.ngspice", "sm141064.ngspice"):
        (root / "pdk" / "gf180mcuD" / "libs.tech" / "ngspice" / name).write_text("")
    (root / "pdk" / "gf180mcuD" / "SOURCES").write_text(f"open_pdks {fleet.PDK['open_pdks']}\n")
    stub = root / "bin"
    stub.mkdir()
    # The stub leaves an empty log where simenv_run_deck expects one.
    (stub / "ngspice").write_text("#!/bin/sh\n: > ngspice.log\nexit 0\n")
    (stub / "klt").write_text("#!/bin/sh\nexit 0\n")
    for tool in stub.iterdir():
        tool.chmod(0o755)
    env = dict(os.environ, GF180_PDK_ROOT=str(root / "pdk" / "gf180mcuD"), PDK_ROOT=str(root / "pdk"),
               SIM_NGSPICE_BIN=str(stub / "ngspice"), SIM_FLEET_REPLAY="0", PATH=f"{stub}:{os.environ['PATH']}")
    for name in ("CONTROL_SEED_A", "CONTROL_SEED_B", "N_SAMPLES", "RUN_BATCH_WORK", "SIM_RESUME"):
        env.pop(name, None)
    return env


def worker_environment():
    return {"capture": "ok",
            "pdk": {"variant": fleet.PDK["variant"], "stamp_scope": "executed",
                    "stamp_text": "open_pdks " + fleet.PDK["open_pdks"]},
            "simulator": {"version_probe": "ok", "version_banner": "** ngspice-47 :"}}


def run(cmd, env=None, check=True):
    return subprocess.run(cmd, env=env, check=check, capture_output=True, text=True)


def deck_cards(path):
    """The deck's ngspice cards: generated header comments dropped."""
    return [line for line in path.read_text().splitlines() if not line.startswith("*")]


def without_pin(cards):
    return [line for line in cards if line not in (".control", ".endc") and "num_threads" not in line]


def data_rows(path):
    """A campaign CSV's data rows: provenance comments and the header dropped."""
    lines = [line for line in path.read_text().splitlines() if line and not line.startswith("#")]
    return len(lines) - 1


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
        cls.exp = mirror(cls.work / "repo")
        env = stub_tools(cls.work)
        cls.pdk = cls.work / "pdk"
        for grid in ("nominal", "band0", "pairgrid", "control"):
            compose(grid, cls.work / grid)
        # One local unit per runner, composed by simenv_run_deck itself with a stub engine.
        for script, args in (("run_mismatch.sh", ["--one", "0", "0", "0", "0", "6526290", "1"]),
                             ("run_band0_worst_corner.sh", ["--one", "1"]),
                             ("run_band_pair_worst_corner.sh", ["--one", "8", "1"])):
            # The stub engine prints no measurements, so the runner's parser
            # fails afterwards; the composed deck.sp is written before that.
            run([str(cls.exp / "testbench" / script), *args, str(cls.work / "out.csv")], env=env, check=False)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def local_deck(self, tag):
        cards = deck_cards(self.exp / tag / "deck.sp")
        return [line.replace(f"{self.pdk}/", "$PDK_ROOT/") for line in cards]

    def fleet_deck(self, grid, tag):
        return without_pin(deck_cards(self.work / grid / "batch" / "decks" / f"{tag}.spice"))

    def assert_same_cards(self, grid, tag, local_tag):
        local = [line.replace(f'.include "{self.exp}/testbench/', '.include "') for line in self.local_deck(local_tag)]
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

    def launch(self):
        fleet.main("compose", self.batch)
        name, = fleet.load(self.batch / "requests.json")["requests"]
        (self.batch / Path(name).stem).mkdir()
        fleet.save(self.batch / Path(name).stem / "batch-receipt.json", {"job_id": "job-1"})
        fleet.save(self.batch / "accepted.json", {name: "job-1"})
        return name

    def fleet_says(self, state, broken=()):
        def check_output(cmd):
            if "--job-status" in cmd:
                return json.dumps({"job_id": cmd[-1], "state": state, "terminal": state != "running"})
            if state == "cancelled":
                raise subprocess.CalledProcessError(1, cmd, output=b"")
            report = json.loads(self.attach(cmd))
            for row in report["units"]:
                if row["id"] in broken:
                    out = Path(cmd[cmd.index("-o") + 1]) / row["id"] / "unit.json"
                    record = fleet.load(out)
                    record["result"]["status"] = row["status"] = "error"
                    fleet.save(out, record)
                    report["status"] = "error"
            if report["status"] != "pass":
                raise subprocess.CalledProcessError(1, cmd, output=json.dumps(report))
            return json.dumps(report)
        return patch.object(subprocess, "check_output", side_effect=check_output)

    def pending_after_retry(self):
        with contextlib.redirect_stdout(io.StringIO()):
            fleet.main("retry", self.batch)
        self.assertEqual(fleet.load(self.batch / "accepted.json"), {})
        name, = fleet.load(self.batch / "requests.json")["requests"]
        # No launch receipt survives for the new plan, so submit launches again.
        self.assertIsNone(fleet.accepted_job(self.batch, name, {}))
        return [d["id"] for d in fleet.load(self.batch / name)["decks"]]

    def test_retry_salvages_good_units_and_relaunches_only_the_failed_one(self):
        self.launch()
        with self.fleet_says("done", broken=[self.tags[1]]):
            self.assertEqual(self.pending_after_retry(), [self.tags[1]])
        fleet.cached(self.work, self.tags[0], self.units[self.tags[0]])

    def test_retry_retires_a_cancelled_job_with_the_same_request_name(self):
        name = self.launch()
        with self.fleet_says("cancelled"):
            self.assertEqual(self.pending_after_retry(), self.tags)
        self.assertEqual(fleet.load(self.batch / "requests.json")["requests"], [name])

    def test_retry_keeps_a_live_job(self):
        name = self.launch()
        with self.fleet_says("running"), contextlib.redirect_stdout(io.StringIO()):
            fleet.main("retry", self.batch)
        self.assertEqual(fleet.load(self.batch / "accepted.json"), {name: "job-1"})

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
        self.assertEqual(tags, {"pairgrid": {"pair_ss_125c_3.63v_b0b1_seed200"}})
        self.assertEqual(csvs, ["mismatch.csv", "per_point.csv"])

    def test_a_header_only_or_absent_csv_is_not_evidence(self):
        with self.assertRaisesRegex(ValueError, "missing negative_control.csv"):
            fleet_archive.record_tags(self.directory, "control")
        (self.directory / "negative_control.csv").write_text("stage,corner,run\n")
        with self.assertRaisesRegex(ValueError, "without mismatch.csv"):
            fleet_archive.record_tags(self.directory, "nominal")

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


class Replay(unittest.TestCase):
    """run_mismatch.sh over fabricated receipts, in a copy of the tree, with no simulator."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.repo = root / "repo"
        self.exp = mirror(self.repo)
        self.env = dict(stub_tools(root), N_SAMPLES="1")
        for grid in ("control", "nominal"):
            run([str(self.exp / "testbench/run_batch.sh"), "compose", grid], env=self.env)
            self.collect(grid)
        self.env["SIM_FLEET_REPLAY"] = "1"
        # Stands in for the store: writes the manifest, and records whether
        # each grid's lock was still held while the evidence was published.
        put = self.repo / "sim/lib/artifact-put.sh"
        put.write_text(f'''#!/bin/sh
for g in control nominal; do
  flock -n "{self.exp}/work/$g/batch/transport.lock" true && echo "$g unlocked" >>"{root}/locks"
done
echo checked >>"{root}/locks"
mkdir -p "{self.repo}/manifests/artifacts"
printf '{{"entries":[{{"sha256":"%s"}}]}}' "$(sha256sum "$3" | cut -d' ' -f1)" \\
  >"{self.repo}/manifests/artifacts/$1-$2.manifest.json"
''')
        self.locks = root / "locks"

    def collect(self, grid):
        batch = self.exp / "work" / grid / "batch"
        rows = (batch / "units.tsv").read_text().splitlines()
        for tag, stage, corner, timeout, deck in (row.split("\t") for row in rows):
            text = (batch / "decks" / f"{tag}.spice").read_bytes()
            key = {"deck": f"{tag}.spice", "engine": "ngspice", "deck_sha256": fleet.sha(text), "inputs": {},
                   "includes": {n: fleet.sha((batch / "decks" / n).read_bytes()) for n in (deck, "vco.spice")},
                   "outputs": [], "timeout_s": int(timeout), "engine_version": "47"}
            # Differs by point and by mismatch seed; mismatch OFF ignores the seed.
            point = tag.split("_mc")[0]
            draw = "off" if "_mc0_" in tag else tag.rsplit("_", 1)[0] if "run" in tag else tag
            value = 1 + int(fleet.sha(f"{point} {draw}".encode())[:6], 16)
            data = f"f1 = {value}\ni1 = {value}\n".encode()
            directory = batch.parent / tag
            directory.mkdir()
            (directory / "ngspice.log").write_bytes(data)
            fleet.save(directory / "fleet.json", {
                "id": tag, "job_id": f"job-{grid}", "source_grid": grid, "key": key,
                "worker_environment": worker_environment(), "stdout_sha256": fleet.sha(data)})

    def replay(self, **env):
        return run([str(self.exp / "testbench/run_mismatch.sh")], env=dict(self.env, **env), check=False)

    def test_replay_holds_both_locks_and_records_the_workers_simulator(self):
        proc = self.replay()
        self.assertEqual(proc.returncode, 0, proc.stderr[-3000:])
        self.assertEqual(self.locks.read_text().split(), ["checked"])
        evidence, = (self.exp / "work/evidence").iterdir()
        for name in ("mismatch.csv", "negative_control.csv"):
            self.assertIn("# simulator: ngspice-47", (evidence / name).read_text())

    def test_replay_refuses_seeds_the_executed_decks_do_not_carry(self):
        proc = self.replay(CONTROL_SEED_A="5", CONTROL_SEED_B="11")
        self.assertEqual(proc.returncode, 3, proc.stderr[-3000:])
        self.assertIn("differ from the deck that executed", proc.stderr)
        self.assertEqual(list((self.exp / "records").glob("*.md")), [])

    def test_replay_refuses_a_bad_receipt_before_writing_evidence(self):
        (self.exp / "work/nominal/band7_seed001/fleet.json").unlink()
        self.assertNotEqual(self.replay().returncode, 0)
        self.assertFalse((self.exp / "work/evidence").exists())


class PairGridReplay(unittest.TestCase):
    """run_band_pair_worst_corner.sh over fabricated receipts, with no simulator.

    The joint two-band grid's runner is replayed the way the re-qualification
    (#826) drives it: SIM_FLEET_REPLAY=1 over collected pairgrid units,
    SIM_SUPERSEDES naming the record being re-run. The fabricated logs print
    both bands inside each point's window bracket, as the fleet's do.
    """

    PREDECESSOR = "20260927-220631-546a397"
    CONTROL = "20260927-214737-546a397"
    SS = "ss_125c_3.63v_b3b4"
    SF = "sf_125c_3.63v_b3b4"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.repo = root / "repo"
        self.exp = mirror(self.repo)
        # The runner re-derives its grid against the systematic sweep and
        # requires the control record it cites before any replay.
        for name in (f"vco-tuning-range/corners/20260804-164956-72883fb/raw_measures.csv",
                     f"vco-tuning-range/records/{self.CONTROL}.md"):
            (self.repo / "sim" / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SIM / name, self.repo / "sim" / name)
        self.env = dict(stub_tools(root), N_SAMPLES="2", SIM_FLEET_REPLAY="1")
        compose("pairgrid", self.exp / "work/pairgrid", N_SAMPLES="2")
        self.collect()
        put = self.repo / "sim/lib/artifact-put.sh"
        put.write_text(f'''#!/bin/sh
flock -n "{self.exp}/work/pairgrid/batch/transport.lock" true && echo "pairgrid unlocked" >>"{root}/locks"
echo checked >>"{root}/locks"
mkdir -p "{self.repo}/manifests/artifacts"
printf '{{"entries":[{{"sha256":"%s"}}]}}' "$(sha256sum "$3" | cut -d' ' -f1)" \\
  >"{self.repo}/manifests/artifacts/$1-$2.manifest.json"
''')
        self.locks = root / "locks"

    def collect(self):
        """One fabricated fleet log per unit: both bands inside the window bracket."""
        batch = self.exp / "work/pairgrid/batch"
        grid = run([str(self.exp / "testbench/run_band_pair_worst_corner.sh"), "--grid"],
                   env=self.env).stdout
        fnom = {row.split()[0]: (float(row.split()[5]), float(row.split()[6])) for row in grid.splitlines()
                if row.startswith(("typical_", "ff_", "fs_", "sf_", "ss_"))}
        self.assertEqual(len(fnom), 11)
        for tag, stage, corner, timeout, deck in (row.split("\t") for row in (batch / "units.tsv").read_text().splitlines()):
            text = (batch / "decks" / f"{tag}.spice").read_bytes()
            key = {"deck": f"{tag}.spice", "engine": "ngspice", "deck_sha256": fleet.sha(text), "inputs": {},
                   "includes": {n: fleet.sha((batch / "decks" / n).read_bytes()) for n in (deck, "vco.spice")},
                   "outputs": [], "timeout_s": int(timeout), "engine_version": "47"}
            na, nb = fnom[tag.split("_seed")[0].removeprefix("pair_")]
            # A common-mode draw: both bands move together, the ratio barely does.
            draw = int(fleet.sha(tag.encode())[:6], 16) / 0xFFFFFF
            fa, fb = na * (0.9 + 0.1 * draw), nb * (0.9 + 0.1 * draw)
            data = (f"MCVCOPAIR_A tp=1.00000E-07 f={fa:.6E} i=1.000000E-04\n"
                    f"MCVCOPAIR_B tp=1.00000E-07 f={fb:.6E} i=1.000000E-04\n").encode()
            directory = batch.parent / tag
            directory.mkdir()
            (directory / "ngspice.log").write_bytes(data)
            fleet.save(directory / "fleet.json", {
                "id": tag, "job_id": "job-pairgrid", "source_grid": "pairgrid", "key": key,
                "worker_environment": worker_environment(), "stdout_sha256": fleet.sha(data)})

    def replay(self, **env):
        return run([str(self.exp / "testbench/run_band_pair_worst_corner.sh")], env=dict(self.env, **env), check=False)

    def test_replay_mints_the_grid_record_and_publishes_its_22_units(self):
        proc = self.replay()
        self.assertEqual(proc.returncode, 0, proc.stderr[-3000:])
        self.assertEqual(self.locks.read_text().split(), ["checked"])
        record, = [p for p in (self.exp / "records").glob("*.md") if p.stem != self.CONTROL]
        text = record.read_text()
        self.assertIn("**Result**: 11 PASS / 0 FAIL over 11 points", text)
        self.assertIn(f"records/{self.CONTROL}.md", text)
        self.assertIn("**No prior record is superseded**", text)
        # On the common-mode draws every tail is its systematic ratio, so
        # the deterministic prediction is also the lowest one.
        self.assertIn(f"The lowest observed mismatch tail is at `{self.SS}`", text)
        self.assertIn(f"its minimum at `{self.SF}`", text)
        self.assertIn(f"Its minimum is at `{self.SS}`", text)
        evidence, = (self.exp / "work/evidence").iterdir()
        self.assertIn("# simulator: ngspice-47", (evidence / "per_point.csv").read_text())
        # Under replay the logs are not copied: they are members of the
        # published archive, selected by the CSV's rows.
        self.assertEqual(list(evidence.glob("*.log")), [])
        self.assertEqual(data_rows(evidence / "mismatch.csv"), 22)
        self.assertEqual(data_rows(evidence / "per_point.csv"), 11)
        manifest = self.repo / "manifests/artifacts" / f"vco-tuning-range-{record.stem}.manifest.json"
        self.assertTrue(manifest.is_file())

    def test_a_requalified_record_names_its_predecessor_on_both_fields(self):
        proc = self.replay(SIM_SUPERSEDES=self.PREDECESSOR, SIM_AUTHOR_ISSUE="#826")
        self.assertEqual(proc.returncode, 0, proc.stderr[-3000:])
        record, = [p for p in (self.exp / "records").glob("*.md") if p.stem != self.CONTROL]
        text = record.read_text()
        self.assertIn(f"**Supersedes**: {self.PREDECESSOR}", text)
        self.assertIn(f"**This record supersedes `{self.PREDECESSOR}`**", text)
        # The first-run sentence would contradict the Supersedes field.
        self.assertNotIn("No prior record is superseded", text)
        self.assertNotIn("supersedes by CITATION only", text)
        self.assertIn("agent-builder (issue #826)", text)
        self.assertIn("Execution backend: `batch`", text)

    def redraw(self, point, frequencies):
        """Replace the two frequency pairs and update their output checksums."""
        work = self.exp / "work/pairgrid"
        for tag, (fa, fb) in zip(sorted(work.glob(f"pair_{point}_seed*")), frequencies):
            data = (f"MCVCOPAIR_A tp=1.00000E-07 f={fa:.6E} i=1.000000E-04\n"
                    f"MCVCOPAIR_B tp=1.00000E-07 f={fb:.6E} i=1.000000E-04\n").encode()
            (tag / "ngspice.log").write_bytes(data)
            receipt = fleet.load(tag / "fleet.json")
            receipt["stdout_sha256"] = fleet.sha(data)
            fleet.save(tag / "fleet.json", receipt)

    def record_text(self):
        record, = [p for p in (self.exp / "records").glob("*.md") if p.stem != self.CONTROL]
        return record.read_text()

    def test_a_small_paired_tail_gap_is_reported_without_a_sampling_claim(self):
        # A constant paired offset gives the same gap in every paired resample.
        fb = 30_000_000
        self.redraw(self.SS, [(38_130_000, fb), (38_190_000, fb)])
        self.redraw(self.SF, [(38_118_000, fb), (38_178_000, fb)])
        proc = self.replay()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        text = self.record_text()
        self.assertIn(f"The lowest observed mismatch tail is at `{self.SF}` (1.26736)", text)
        self.assertIn(f"its minimum at `{self.SF}`", text)
        self.assertIn("a deterministic ratio of 1.267 and an observed mismatch", text)
        self.assertIn("tail is 1.26776.", text)
        self.assertNotIn("sampling noise", text)

    def test_a_local_rerun_with_supersession_reports_local_provenance(self):
        Path(self.env["SIM_NGSPICE_BIN"]).write_text(
            '#!/bin/sh\n'
            'if [ "$1" = "--version" ]; then echo "** ngspice-47 :"; exit; fi\n'
            f'cp "{self.exp}/work/pairgrid/${{PWD##*/}}/ngspice.log" ngspice.log\n')
        proc = self.replay(SIM_FLEET_REPLAY="0", KLT_SIM_BACKEND="local", SIM_SUPERSEDES=self.PREDECESSOR)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        text = self.record_text()
        self.assertIn(f"**Supersedes**: {self.PREDECESSOR}", text)
        self.assertIn("Execution backend: `local`", text)
        self.assertNotIn("batch-fleet receipts", text)
        self.assertNotIn("different host's draw", text)
        self.assertEqual(list((self.repo / "manifests/artifacts").glob("*.json")), [])

    def test_comparator_preserves_the_runner_verdict_at_the_rounding_boundary(self):
        self.redraw(self.SS, [(30_001_200, 30_000_000), (31_002_000, 31_000_000)])
        proc = self.replay()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        evidence, = (self.exp / "work/evidence").iterdir()
        per_point = evidence / "per_point.csv"
        with per_point.open() as stream:
            rows = csv.DictReader(line for line in stream if not line.startswith("#"))
            result = next(row for row in rows if row["point_id"] == self.SS)
        self.assertEqual(result["ratio_3s_lo"], "1.00000")
        self.assertEqual(result["verdict"], "FAIL")
        for evidence_dir in (evidence, self.exp / "csv-only"):
            if evidence_dir != evidence:
                evidence_dir.mkdir()
                shutil.copyfile(evidence / "mismatch.csv", evidence_dir / "mismatch.csv")
            compared = run([sys.executable, str(BENCH / "compare_repin.py"),
                            str(evidence_dir), str(evidence_dir), self.SS])
            self.assertIn("| FAIL -> FAIL", compared.stdout)


class JointComparisonSeeds(unittest.TestCase):
    POINT = "ss_125c_3.63v_b0b1"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.new = Path(tmp.name)
        self.old = EXP / "corners/20260927-081930-d004d5b"
        grid_csv = EXP / f"corners/{PairGridReplay.PREDECESSOR}/mismatch.csv"
        with grid_csv.open() as stream:
            rows = csv.DictReader(line for line in stream if not line.startswith("#"))
            self.fields = rows.fieldnames
            self.draws = [row for row in rows if row["point_id"] == self.POINT]

    def compare(self, draws):
        with (self.new / "mismatch.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=self.fields)
            writer.writeheader()
            writer.writerows(draws)
        return run([sys.executable, str(BENCH / "compare_repin.py"),
                    str(self.old), str(self.new), self.POINT], check=False)

    def test_seed_comparison_is_invariant_under_row_reordering(self):
        proc = self.compare(reversed(self.draws))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("over 200 common seeds: median 0% max 0%", proc.stdout)

    def test_seed_comparison_requires_matching_coverage(self):
        for draws in (self.draws[:-1], [dict(row, seed=int(row["seed"]) + 200) for row in self.draws]):
            proc = self.compare(draws)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("do not cover the same seeds", proc.stderr)

    def test_seed_comparison_rejects_duplicate_point_seed_keys(self):
        proc = self.compare([*self.draws, self.draws[0]])
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("duplicate point/seed", proc.stderr)


if __name__ == "__main__":
    unittest.main()
