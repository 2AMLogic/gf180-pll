"""Shared launch recovery, worker and completion rules for both fleet collectors."""

import importlib.util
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
sys.path.insert(0, str(SIM / "lib"))

import fleet_receipt  # noqa: E402

PDK = json.loads((SIM / "pdk.json").read_text())
CAMPAIGNS = ("mc-cp-mismatch", "vco-tuning-range")
# Per campaign: the stage a unit's units.tsv row names, the deck it includes,
# and a log that passes that stage's measurement check.
STAGES = {"mc-cp-mismatch": ("dff", "dut_dff.spice", b"tcq_r = 1.2e-9\ntcq_f = 2.4e-9\n"),
          "vco-tuning-range": ("single", "tb_vco_band_pair.sp", b"f1 = 7e+06\ni1 = 1e-04\n")}
sha = fleet_receipt.sha


def worker_environment():
    """An executing worker: the pinned PDK, stamped as executed, on ngspice-47."""
    return {"capture": "ok",
            "pdk": {"variant": PDK["variant"], "stamp_scope": "executed",
                    "stamp_text": f"open_pdks {PDK['open_pdks']}\n"},
            "simulator": {"version_probe": "ok", "version_banner": "** ngspice-47 :"}}


def completion(tag, deck, **extra):
    """What the worker records in unit.json for one passing unit."""
    return {"id": tag, "status": "pass", "exit_code": 0, "deck_sha256": deck, **extra}


def collector(campaign):
    """Load one campaign's fleet_batch.py by path, as its scripts and tests do."""
    path = SIM / campaign / "testbench" / "fleet_batch.py"
    spec = importlib.util.spec_from_file_location(f"fleet_batch_{campaign}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class WorkerRule(unittest.TestCase):
    def test_accepts_a_worker_that_executed_the_pinned_pdk_on_the_pinned_simulator(self):
        fleet_receipt.check_worker(worker_environment(), PDK, "47")

    def test_refuses_every_provenance_fault(self):
        other = "0" * 40
        faults = [
            ("capture", lambda w: w.update(capture="failed"), "worker PDK"),
            ("variant", lambda w: w["pdk"].update(variant="gf180mcuC"), "worker PDK"),
            ("stamp scope", lambda w: w["pdk"].update(stamp_scope="image"), "worker PDK"),
            ("stamp revision", lambda w: w["pdk"].update(stamp_text=f"open_pdks {other}"), "worker PDK"),
            ("no stamp", lambda w: w["pdk"].update(stamp_text=""), "worker PDK"),
            ("version probe", lambda w: w["simulator"].update(version_probe="failed"), "simulator"),
            ("simulator", lambda w: w["simulator"].update(version_banner="** ngspice-46 :"), "simulator"),
        ]
        for name, damage, message in faults:
            with self.subTest(name):
                worker = worker_environment()
                damage(worker)
                with self.assertRaisesRegex(ValueError, message):
                    fleet_receipt.check_worker(worker, PDK, "47")

    def test_the_pin_is_the_one_passed_in_not_one_read_from_disk(self):
        for pdk, engine in ((dict(PDK, open_pdks="0" * 40), "47"), (PDK, "46")):
            with self.subTest(engine=engine, open_pdks=pdk["open_pdks"][:7]):
                with self.assertRaises(ValueError):
                    fleet_receipt.check_worker(worker_environment(), pdk, engine)


class CompletionRule(unittest.TestCase):
    TAG = "unit_a"
    DATA = b"f1 = 7.18167e+06\ni1 = 6.50039e-05\n"
    DECK = sha(b"* composed deck")

    def check(self, result, row, data=DATA, deck=DECK):
        return fleet_receipt.check_completion(self.TAG, result, row, deck, lambda: data)

    def test_accepts_a_record_and_a_report_row_that_only_adds_fields(self):
        result = completion(self.TAG, self.DECK)
        # klt's attached report carries fields the worker's unit.json lacks.
        row = dict(result, output_sha256={}, duration_s=10.5)
        self.assertEqual(self.check(result, row), self.DATA)

    def test_requires_the_worker_itself_to_have_recorded_a_passing_completion(self):
        good = completion(self.TAG, self.DECK)
        cases = {"empty": {}}
        for field in ("id", "status", "exit_code", "deck_sha256"):
            cases[f"no {field}"] = {k: v for k, v in good.items() if k != field}
        cases["another unit"] = completion("unit_b", self.DECK)
        cases["not a pass"] = dict(good, status="error")
        cases["nonzero exit"] = dict(good, exit_code=1)
        # A recorded null is not satisfied by a report row lacking the field.
        cases["null absent from row"] = dict(good, engine_version=None)
        for name, result in cases.items():
            with self.subTest(name):
                row = {k: v for k, v in result.items() if v is not None}
                with self.assertRaisesRegex(ValueError, "unsuccessful or mismatched completion record"):
                    self.check(result, row)

    def test_refuses_a_report_row_that_contradicts_the_worker_record(self):
        result = completion(self.TAG, self.DECK, duration_s=10.5)
        with self.assertRaisesRegex(ValueError, "mismatched completion record"):
            self.check(result, dict(result, duration_s=99.0))

    def test_the_deck_digest_is_the_one_passed_in(self):
        result = completion(self.TAG, sha(b"* another deck"))
        with self.assertRaisesRegex(ValueError, "mismatched completion record"):
            self.check(result, result)

    def test_stdout_must_match_whichever_digest_is_available(self):
        result = completion(self.TAG, self.DECK)
        changed = b"f1 = 7.0e+06\ni1 = 6.5e-05\n        "
        recorded = dict(result, stdout_sha256=sha(self.DATA))
        with self.assertRaisesRegex(ValueError, "stdout differs from the worker's digest"):
            self.check(recorded, recorded, data=changed)
        # The report's digest stands in when the worker's record carries none.
        with self.assertRaisesRegex(ValueError, "stdout differs from the worker's digest"):
            self.check(result, dict(result, stdout_sha256=sha(self.DATA)), data=changed)
        self.assertEqual(self.check(result, result, data=changed), changed)

    def test_stdout_is_read_only_once_the_record_is_accepted(self):
        # Error ordering: a bad record is reported as such even where the
        # captured output could not be read at all.
        def unreadable():
            raise AssertionError("stdout read before the record was accepted")
        with self.assertRaisesRegex(ValueError, "mismatched completion record"):
            fleet_receipt.check_completion(self.TAG, {}, {}, self.DECK, unreadable)


class CleanEnvironment(unittest.TestCase):
    """Each script finds the shared rule through its own location alone."""

    def python(self, args, cwd):
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        return subprocess.run([sys.executable, *args], cwd=cwd, env=env,
                              capture_output=True, text=True, timeout=120)

    def test_both_scripts_import_and_resolve_the_rule_under_sim_lib(self):
        for campaign in CAMPAIGNS:
            with self.subTest(campaign):
                proc = self.python(["-c", "import fleet_batch, fleet_archive; "
                                    "print(fleet_batch.fleet_receipt.__file__, fleet_archive.cached.__module__)"],
                                   cwd=SIM / campaign / "testbench")
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stdout.split(), [str(SIM / "lib/fleet_receipt.py"), "fleet_batch"])

    def test_direct_execution_reaches_each_script_without_a_helping_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            batch = Path(tmp) / "batch"
            batch.mkdir()
            (batch / "units.tsv").write_text("")
            scripts = [("fleet_batch.py", ["verify", str(batch)], "run_batch: empty expected grid"),
                       ("fleet_archive.py", ["publish", tmp, "nominal", "not-a-record"],
                        "fleet archive: invalid record ID")]
            for campaign in CAMPAIGNS:
                for name, args, message in scripts:
                    with self.subTest(campaign, script=name):
                        proc = self.python([str(SIM / campaign / "testbench" / name), *args], cwd=Path(tmp))
                        self.assertEqual(proc.returncode, 1, proc.stderr)
                        self.assertIn(message, proc.stderr)


class BothCollectors(unittest.TestCase):
    """The mc-cp-mismatch and vco-tuning-range collectors apply the shared rule."""

    GOOD, BAD = "unit_a", "unit_b"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def grid(self, fleet, campaign):
        """Compose a two-unit grid of `campaign`; return (batch, units, log, cache root)."""
        stage, deck, log = STAGES[campaign]
        root = Path(self.tmp.name) / campaign
        batch = root / "batch"
        if campaign == "mc-cp-mismatch":
            batch = batch / "full"
        decks = batch / "decks"
        decks.mkdir(parents=True)
        for tag in (self.GOOD, self.BAD):
            (decks / f"{tag}.spice").write_text(f"* {tag}\n")
        if campaign == "vco-tuning-range":
            shutil.copyfile(SIM / campaign / "testbench" / deck, decks / deck)
            shutil.copyfile(SIM.parent / "design/netlist/vco.spice", decks / "vco.spice")
        else:
            for directory in (decks, root):
                (directory / deck).write_text("DUT")
        rows = [f"{tag}\t{stage}\ttypical_27c_3.30v\t900\t{deck}\n" for tag in (self.GOOD, self.BAD)]
        (batch / "units.tsv").write_text("".join(rows))
        return batch, fleet.expected_units(batch), log, root

    def test_submit_recovers_a_launch_then_prefers_the_saved_job(self):
        for campaign in CAMPAIGNS:
            with self.subTest(campaign):
                fleet = collector(campaign)
                batch, _, _, _ = self.grid(fleet, campaign)
                fleet.main("compose", batch)
                name, = fleet.load(batch / "requests.json")["requests"]
                receipt = batch / Path(name).stem / "batch-receipt.json"
                receipt.parent.mkdir()
                fleet.save(receipt, {"job_id": "job-1"})
                with patch.object(subprocess, "run", side_effect=AssertionError("duplicate submit")):
                    fleet.main("submit", batch)
                    # Once checkpointed, even an unreadable launch receipt can be ignored.
                    receipt.write_text("")
                    fleet.main("submit", batch)
                    self.assertEqual(fleet.load(batch / "accepted.json"), {name: "job-1"})

    def test_a_cached_receipt_is_vetted_by_the_shared_worker_rule(self):
        for campaign in CAMPAIGNS:
            with self.subTest(campaign):
                fleet = collector(campaign)
                data = b"any log"
                receipt = {"id": self.GOOD, "job_id": "job-1", "worker_environment": worker_environment(),
                           "key": {"deck_sha256": "x"}, "stdout_sha256": sha(data)}
                unit = {"key": receipt["key"], "stage": STAGES[campaign][0]}
                with patch.object(fleet_receipt, "check_worker", side_effect=ValueError("shared rule")) as rule:
                    with self.assertRaisesRegex(ValueError, "shared rule"):
                        fleet.check_unit(self.GOOD, unit, receipt, data)
                rule.assert_called_once_with(receipt["worker_environment"], fleet.PDK, fleet.ENGINE)

    def test_collect_applies_the_shared_rule_per_unit_and_keeps_each_campaigns_failure_handling(self):
        for campaign in CAMPAIGNS:
            with self.subTest(campaign):
                fleet = collector(campaign)
                batch, units, log, root = self.grid(fleet, campaign)
                worker = worker_environment()
                fleet.save(batch / "request-x.json", {"decks": [{"id": t} for t in (self.GOOD, self.BAD)]})
                written = {}

                def attach(cmd):
                    out = Path(cmd[cmd.index("-o") + 1])
                    rows = []
                    for tag in (self.GOOD, self.BAD):
                        # The report claims a pass for both units; only the bad
                        # unit's worker record shows that it ran another deck.
                        deck = units[tag]["key"]["deck_sha256"] if tag == self.GOOD else sha(b"* another deck")
                        result = completion(tag, deck)
                        (out / tag).mkdir(parents=True)
                        (out / tag / "stdout.bin").write_bytes(log)
                        fleet.save(out / tag / "unit.json", {"key": units[tag]["key"], "result": result})
                        written[tag] = dict(result, output_sha256={})
                        rows.append(written[tag])
                    return json.dumps({"backend": "batch", "status": "pass", "units": rows,
                                       "environment": {"remote": {"job_id": "job-1", "worker_environment": worker}}})

                # The two collectors launch `klt sim --attach` differently.
                run = lambda cmd, **_: subprocess.CompletedProcess(cmd, 0, attach(cmd).encode(), b"")
                with (patch.object(subprocess, "check_output", side_effect=attach),
                      patch.object(subprocess, "run", side_effect=run),
                      patch.object(fleet_receipt, "check_completion", wraps=fleet_receipt.check_completion) as done,
                      patch.object(fleet_receipt, "check_worker", wraps=fleet_receipt.check_worker) as vetted,
                      self.assertRaises(ValueError) as refused):
                    fleet.collect(batch, "request-x.json", "job-1", units)
                # The rule saw both units, each against its own composed deck.
                self.assertEqual([call.args[:4] for call in done.call_args_list],
                                 [(tag, fleet.load(batch / "attached-job-1" / tag / "unit.json")["result"],
                                   written[tag], units[tag]["key"]["deck_sha256"])
                                  for tag in (self.GOOD, self.BAD)])
                # ... and the job's worker, then the kept unit's own receipt, were vetted.
                self.assertEqual([call.args for call in vetted.call_args_list], [(worker, fleet.PDK, fleet.ENGINE)] * 2)
                # mc-cp-mismatch aborts on the bad unit; vco-tuning-range keeps
                # the good one for a retry that relaunches only the bad.
                self.assertTrue((root / self.GOOD / "fleet.json").exists())
                self.assertFalse((root / self.BAD / "fleet.json").exists())
                expected = "mismatched completion record" if campaign == "mc-cp-mismatch" else "1 of 2 units failed"
                self.assertRegex(str(refused.exception), expected)
                self.assertIs(refused.exception.__class__, ValueError if campaign == "mc-cp-mismatch" else fleet.UnitsFailed)


if __name__ == "__main__":
    unittest.main()
