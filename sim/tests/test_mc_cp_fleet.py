"""Interrupted submits, fleet cache identity, and per-run archive membership."""

import contextlib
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
BENCH = SIM / "mc-cp-mismatch" / "testbench"
sys.path.insert(0, str(BENCH))
import fleet_archive
import fleet_batch as fleet


def attach_run(attach):
    """Adapt a check_output-style `klt sim --attach` stub to the
    subprocess.run call fleet_batch.collect() makes (a completed job whose
    report is on stdout, exit 0 for a passing one)."""
    def run(cmd, **kwargs):
        report = attach(cmd)
        code = {"pass": 0, "fail": 3, "error": 4}[json.loads(report)["status"]]
        return subprocess.CompletedProcess(cmd, code, report.encode(), b"")
    return run


class Transport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)
        self.batch = self.work / "batch/full"
        decks = self.batch / "decks"
        decks.mkdir(parents=True)
        self.tags = ["dff_ff_seed001", "dff_ss_seed001"]
        rows = []
        for corner, tag in zip(("ff", "ss"), self.tags):
            (decks / f"{tag}.spice").write_text(f"* seed 1, {corner}\n")
            rows.append(f"{tag}\tdff\t{corner}\t900\tdut_dff.spice\n")
        (self.batch / "units.tsv").write_text("".join(rows))
        for root in (decks, self.work):
            (root / "dut_dff.spice").write_text("DUT")
        self.units = fleet.expected_units(self.batch)
        self.worker = {"capture": "ok", "pdk": {"variant": fleet.PDK["variant"],
                       "stamp_scope": "executed", "stamp_text": "open_pdks " + fleet.PDK["open_pdks"]},
                       "simulator": {"version_probe": "ok", "version_banner": "** ngspice-47 :"}}

    def test_interrupted_submit_keeps_accepted_request_until_inputs_change(self):
        fleet.main("compose", self.batch)
        names = fleet.load(self.batch / "requests.json")["requests"]
        calls = []
        def accept(cmd, **kwargs):
            name = Path(cmd[2]).name
            calls.append(name)
            if len(calls) == 2:
                return subprocess.CompletedProcess(cmd, 1, "capacity refused")
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"job_id": f"job-{len(calls)}"}))
        errors = io.StringIO()
        with patch.object(subprocess, "run", side_effect=accept), contextlib.redirect_stderr(errors):
            with self.assertRaisesRegex(ValueError, "refused"):
                fleet.main("submit", self.batch)
            self.assertEqual(fleet.load(self.batch / "accepted.json"), {names[0]: "job-1"})
            fleet.main("compose", self.batch)
            fleet.main("submit", self.batch)
            self.assertEqual(calls, [names[0], names[1], names[1]])
            self.assertIn("capacity refused", errors.getvalue())
            (self.batch / "decks" / f"{self.tags[0]}.spice").write_text("* revised deck")
            with self.assertRaisesRegex(ValueError, "recompose"):
                fleet.main("submit", self.batch)
            fleet.main("compose", self.batch)
            fleet.main("submit", self.batch)
            self.assertNotIn(calls[-1], names)
            self.assertEqual(len(calls), 4)

    def test_interruption_after_klt_wrote_receipt_does_not_submit_again(self):
        fleet.main("compose", self.batch)
        names = fleet.load(self.batch / "requests.json")["requests"]
        for name in names:
            out = self.batch / Path(name).stem
            out.mkdir()
            fleet.save(out / "batch-receipt.json", {"job_id": "job-" + out.name})
        with patch.object(subprocess, "run", side_effect=AssertionError("duplicate submit")):
            fleet.main("submit", self.batch)
        self.assertEqual(set(fleet.load(self.batch / "accepted.json")), set(names))

    def test_compose_slices_a_corner_to_the_per_job_deck_cap_in_table_order(self):
        # Five units at one corner under a cap of two: three jobs holding
        # 2, 2 and 1 decks in units.tsv order, so a raised sample count
        # (#1092) cannot make one corner's job outrun the fleet's whole-job
        # ceiling. A corner that fits the cap stays one job.
        tags = [f"dc_ff_seed{i:03d}" for i in range(1, 6)]
        (self.batch / "units.tsv").write_text(
            "".join(f"{t}\tdc\tff\t900\ttb_mc_cp_dc.sp\n" for t in tags))
        decks = self.batch / "decks"
        for tag in tags:
            (decks / f"{tag}.spice").write_text(f"* {tag}\n")
        shutil.copyfile(BENCH / "tb_mc_cp_dc.sp", decks / "tb_mc_cp_dc.sp")
        for root in (decks, self.work):
            (root / "dut.spice").write_text("DUT")
        with patch.object(fleet, "UNITS_PER_JOB", 2):
            fleet.main("compose", self.batch)
        names = fleet.load(self.batch / "requests.json")["requests"]
        self.assertEqual(len(set(names)), 3)
        self.assertEqual([[d["id"] for d in fleet.load(self.batch / n)["decks"]] for n in names],
                         [tags[0:2], tags[2:4], tags[4:5]])
        with patch.object(fleet, "UNITS_PER_JOB", 5):
            fleet.main("compose", self.batch)
        names = fleet.load(self.batch / "requests.json")["requests"]
        self.assertEqual([[d["id"] for d in fleet.load(self.batch / n)["decks"]] for n in names],
                         [tags])

    def test_collect_takes_what_was_accepted_and_names_the_rest(self):
        fleet.main("compose", self.batch)
        names = fleet.load(self.batch / "requests.json")["requests"]
        fleet.save(self.batch / "accepted.json", {names[0]: "job-1"})
        def attach(cmd):
            out = Path(cmd[cmd.index("-o") + 1])
            tag = self.tags[0]
            key = self.units[tag]["key"]
            row = {"id": tag, "deck_sha256": key["deck_sha256"], "status": "pass", "exit_code": 0}
            (out / tag).mkdir(parents=True)
            (out / tag / "stdout.bin").write_text("tcq_r = 1.2e-9\ntcq_f = 2.4e-9\n")
            fleet.save(out / tag / "unit.json", {"key": key, "result": row})
            return json.dumps({"backend": "batch", "status": "pass", "units": [row],
                               "environment": {"remote": {"job_id": "job-1", "worker_environment": self.worker}}})
        with patch.object(subprocess, "run", side_effect=attach_run(attach)), contextlib.redirect_stdout(io.StringIO()) as out:
            fleet.main("collect", self.batch)
        self.assertTrue((self.work / self.tags[0] / "fleet.json").exists())
        self.assertFalse((self.work / self.tags[1]).exists())
        self.assertEqual(out.getvalue().strip(), f"not submitted: {names[1]}")

    def test_collect_recovers_launch_receipt_before_ledger_checkpoint(self):
        fleet.main("compose", self.batch)
        accepted, missing = fleet.load(self.batch / "requests.json")["requests"]
        out = self.batch / Path(accepted).stem
        out.mkdir()
        fleet.save(out / "batch-receipt.json", {"job_id": "job-1"})
        with patch.object(fleet, "collect") as attach, patch.object(fleet, "submit") as launch, \
                contextlib.redirect_stdout(io.StringIO()) as stdout:
            fleet.main("collect", self.batch)
        attach.assert_called_once_with(self.batch, accepted, "job-1", self.units)
        launch.assert_not_called()
        self.assertEqual(fleet.load(self.batch / "accepted.json"), {accepted: "job-1"})
        self.assertEqual(stdout.getvalue().strip(), f"not submitted: {missing}")

    def test_recompose_before_collect_keeps_the_launched_request(self):
        table = self.batch / "units.tsv"
        table.write_text(table.read_text().replace("\tss\t", "\tff\t"))
        self.units = fleet.expected_units(self.batch)
        fleet.main("compose", self.batch)
        accepted, = fleet.load(self.batch / "requests.json")["requests"]
        out = self.batch / Path(accepted).stem
        out.mkdir()
        fleet.save(out / "batch-receipt.json", {"job_id": "job-1"})
        # Another job fills one unit of the shared cache before collection.
        tag, data = self.tags[0], b"tcq_r = 1.2e-9\ntcq_f = 2.4e-9\n"
        (self.work / tag).mkdir()
        (self.work / tag / "ngspice.log").write_bytes(data)
        fleet.save(self.work / tag / "fleet.json", {
            "id": tag, "job_id": "job-0", "key": self.units[tag]["key"],
            "worker_environment": self.worker, "stdout_sha256": fleet.sha(data)})
        with patch.object(fleet, "collect") as attach, patch.object(fleet, "submit") as launch, \
                contextlib.redirect_stdout(io.StringIO()) as stdout:
            fleet.main("compose", self.batch)
            fleet.main("collect", self.batch)
        attach.assert_called_once_with(self.batch, accepted, "job-1", self.units)
        launch.assert_not_called()
        self.assertEqual(fleet.load(self.batch / "requests.json")["requests"], [accepted])
        self.assertNotIn("not submitted", stdout.getvalue())

    def test_collect_cache_and_verify_share_worker_and_input_checks(self):
        fleet.main("compose", self.batch)
        names = fleet.load(self.batch / "requests.json")["requests"]
        jobs = dict(zip(names, ["job-1", "job-2"]))
        fleet.save(self.batch / "accepted.json", jobs)
        def attach(cmd):
            job = cmd[cmd.index("--attach") + 1]
            out = Path(cmd[cmd.index("-o") + 1])
            tag = fleet.load(Path(cmd[2]))["decks"][0]["id"]
            key = self.units[tag]["key"]
            row = {"id": tag, "deck_sha256": key["deck_sha256"], "status": "pass", "exit_code": 0}
            (out / tag).mkdir(parents=True, exist_ok=True)
            (out / tag / "stdout.bin").write_text("tcq_r = 1.2e-9\ntcq_f = 2.4e-9\n")
            fleet.save(out / tag / "unit.json", {"key": key, "result": row})
            remote = {"job_id": job, "worker_environment": dict(self.worker, hostname="unknown")}
            if job == "job-1":
                remote["hostname"] = "worker-a"
            # klt's attached report carries a field the worker's unit.json lacks.
            return json.dumps({"backend": "batch", "status": "pass", "units": [dict(row, output_sha256={})],
                               "environment": {"remote": remote}})
        with patch.object(subprocess, "run", side_effect=attach_run(attach)):
            fleet.main("collect", self.batch)
        fleet.main("compose", self.batch)
        self.assertEqual(fleet.load(self.batch / "requests.json")["requests"], [])
        fleet.main("verify", self.batch)
        directory = self.work / self.tags[0]
        receipt = fleet.load(directory / "fleet.json")
        self.assertEqual(receipt["source_grid"], "full")
        self.assertEqual(receipt["execution_host"], "worker-a")
        self.assertNotIn("execution_host", fleet.load(self.work / self.tags[1] / "fleet.json"))
        for field, wrong in [("stamp_scope", "image"), ("stamp_text", "open_pdks different")]:
            with self.subTest(field=field):
                altered = json.loads(json.dumps(receipt))
                altered["worker_environment"]["pdk"][field] = wrong
                fleet.save(directory / "fleet.json", altered)
                with self.assertRaisesRegex(ValueError, "worker PDK"):
                    fleet.main("verify", self.batch)
        altered = json.loads(json.dumps(receipt))
        altered["worker_environment"]["simulator"]["version_banner"] = "ngspice-46"
        fleet.save(directory / "fleet.json", altered)
        with self.assertRaisesRegex(ValueError, "simulator"):
            fleet.main("verify", self.batch)
        fleet.save(directory / "fleet.json", receipt)
        (directory / "ngspice.log").write_text("unrelated nonempty text")
        with self.assertRaisesRegex(ValueError, "stdout"):
            fleet.main("verify", self.batch)
        (directory / "fleet.json").unlink()
        fleet.main("compose", self.batch)
        self.assertEqual(fleet.load(self.batch / "requests.json")["requests"], [names[0]])
        for root in (self.work, self.batch / "decks"):
            (root / "dut_dff.spice").write_text("different DUT")
        with self.assertRaisesRegex(ValueError, "deck/DUT"):
            fleet.cached(self.work, self.tags[1], fleet.expected_units(self.batch)[self.tags[1]])

    def one_job(self, statuses, job_status, log=b"", *, worker_error=None, reported_error=None):
        """Collect one two-unit request whose units end in `statuses`."""
        table = self.batch / "units.tsv"
        table.write_text(table.read_text().replace("\tss\t", "\tff\t"))
        self.units = fleet.expected_units(self.batch)
        fleet.main("compose", self.batch)
        name, = fleet.load(self.batch / "requests.json")["requests"]

        def attach(cmd):
            out = Path(cmd[cmd.index("-o") + 1])
            rows = []
            for tag, status in zip(self.tags, statuses):
                key = self.units[tag]["key"]
                row = {"id": tag, "deck_sha256": key["deck_sha256"], "status": status,
                       "exit_code": 0 if status == "pass" else 1}
                (out / tag).mkdir(parents=True, exist_ok=True)
                (out / tag / "stdout.bin").write_bytes(
                    b"tcq_r = 1.2e-9\ntcq_f = 2.4e-9\n" if status == "pass" else b"")
                (out / tag / "stderr.bin").write_bytes(b"" if status == "pass" else log)
                worker_result = dict(row)
                if status == "error":
                    worker_result.update(worker_error or {})
                    row.update(reported_error or {})
                fleet.save(out / tag / "unit.json", {"key": key, "result": worker_result})
                rows.append(row)
            return json.dumps({"backend": "batch", "status": job_status, "units": rows,
                               "environment": {"remote": {
                                   "job_id": "job-1", "worker_environment": self.worker}}})
        with patch.object(subprocess, "run", side_effect=attach_run(attach)):
            fleet.collect(self.batch, name, "job-1", self.units)

    def test_collect_records_a_listed_draw_as_an_errored_attempt(self):
        bad, good = self.tags
        stall = b"Timestep too small; time = 1e-09: trouble with node vod#branch\n"
        with patch.object(fleet, "NONCONVERGED", frozenset({bad})):
            self.one_job(["error", "pass"], "error", stall,
                         worker_error={"stdout_sha256": fleet.sha(b"")},
                         reported_error={"stdout_sha256": fleet.sha(b""), "stderr_sha256": fleet.sha(stall)})
            self.assertFalse((self.work / bad / "fleet.json").exists())
            receipt = fleet.load(self.work / bad / "errored.json")
            self.assertEqual((receipt["job_id"], receipt["status"]), ("job-1", "error"))
            self.assertEqual(receipt["worker_result"]["exit_code"], 1)
            self.assertEqual(receipt["reported_result"]["stderr_sha256"], fleet.sha(stall))
            self.assertIn("vod#branch", receipt["reason"])
            self.assertEqual((self.work / bad / "stderr.log").read_bytes(), stall)
            # The attempt counts as made; a changed deck tries the draw again.
            fleet.main("compose", self.batch)
            self.assertEqual(fleet.load(self.batch / "requests.json")["requests"], [])
            (self.batch / "decks" / f"{bad}.spice").write_text("* changed deck")
            fleet.main("compose", self.batch)
            name, = fleet.load(self.batch / "requests.json")["requests"]
            self.assertEqual([d["id"] for d in fleet.load(self.batch / name)["decks"]], [bad])

    def test_collect_checks_the_worker_completion_before_excluding_a_draw(self):
        bad, _ = self.tags
        stall = b"Timestep too small; trouble with node vod#branch\n"
        cases = [
            ({"status": "pass", "exit_code": 0}, {}, "completion record"),
            ({"exit_code": 2}, {}, "completion record"),
            ({"exit_code": 0}, {"exit_code": 0}, "completion record"),
            ({"deck_sha256": "other deck"}, {"deck_sha256": "other deck"}, "completion record"),
            ({"stdout_sha256": fleet.sha(b"wrong")}, {"stdout_sha256": fleet.sha(b"wrong")}, "stdout"),
            ({}, {"stderr_sha256": fleet.sha(b"wrong")}, "stderr"),
            ({}, {"output_sha256": {"unexpected.raw": fleet.sha(b"")}}, "undeclared output"),
        ]
        for worker, report, message in cases:
            with self.subTest(worker=worker, report=report), patch.object(fleet, "NONCONVERGED", {bad}):
                with self.assertRaisesRegex(ValueError, message):
                    self.one_job(["error", "pass"], "error", stall,
                                 worker_error=worker, reported_error=report)
                self.assertFalse((self.work / bad / "errored.json").exists())

    def test_legacy_error_receipt_requires_a_new_attach(self):
        bad, _ = self.tags
        with patch.object(fleet, "NONCONVERGED", {bad}):
            self.one_job(["error", "pass"], "error", b"Timestep too small\n")
            path = self.work / bad / "errored.json"
            receipt = fleet.load(path)
            receipt.pop("worker_result", None)
            receipt.pop("reported_result", None)
            fleet.save(path, receipt)
            fleet.main("compose", self.batch)
            self.assertEqual(self.requested(), [[bad]])

    def test_cache_rechecks_solver_error_against_the_saved_logs(self):
        bad, _ = self.tags
        with patch.object(fleet, "NONCONVERGED", frozenset({bad})):
            self.one_job(["error", "pass"], "error", b"Timestep too small\n")
            directory = self.work / bad
            receipt = fleet.load(directory / "errored.json")
            stderr = b"worker interrupted\n"
            (directory / "stderr.log").write_bytes(stderr)
            receipt["stderr_sha256"] = fleet.sha(stderr)
            fleet.save(directory / "errored.json", receipt)
            with self.assertRaisesRegex(ValueError, "not a solver non-convergence"):
                fleet.main("verify", self.batch)
            fleet.main("compose", self.batch)
            self.assertEqual(self.requested(), [[bad]])

    def test_compose_runs_a_listed_draw_that_has_no_attempt(self):
        with patch.object(fleet, "NONCONVERGED", frozenset(self.tags)):
            fleet.main("compose", self.batch)
        self.assertEqual(len(fleet.load(self.batch / "requests.json")["requests"]), 2)

    def test_collect_refuses_every_unexplained_job_error(self):
        stall = b"Timestep too small\n"
        cases = [("aggregate error, all units pass", ["pass", "pass"], "error", b"", "not explained"),
                 ("unlisted unit errored", ["pass", "error"], "error", stall, "unexpected fleet report"),
                 ("listed unit, no solver evidence", ["error", "pass"], "error", b"killed",
                  "not a solver non-convergence")]
        for label, statuses, job_status, log, message in cases:
            with self.subTest(label), patch.object(fleet, "NONCONVERGED", frozenset(self.tags[:1])):
                with self.assertRaisesRegex(ValueError, message):
                    self.one_job(statuses, job_status, log)
                self.assertFalse((self.work / self.tags[0] / "errored.json").exists())

    def pfd_grid(self, seeds):
        tags = [f"pfd_ff_seed{s:03d}_{d}" for s in seeds for d in ("dm1n", "d0", "d1n")]
        (self.batch / "units.tsv").write_text(
            "".join(f"{t}\tpfd\tff\t1800\ttb_mc_pfd_cp.sp\n" for t in tags))
        decks = self.batch / "decks"
        for tag in tags:
            (decks / f"{tag}.spice").write_text(f"* {tag}\n")
        shutil.copyfile(BENCH / "tb_mc_pfd_cp.sp", decks / "tb_mc_pfd_cp.sp")
        for root in (decks, self.work):
            (root / "dut.spice").write_text("DUT")
        return tags, fleet.expected_units(self.batch)

    def requested(self):
        return [[d["id"] for d in fleet.load(self.batch / n)["decks"]]
                for n in fleet.load(self.batch / "requests.json")["requests"]]

    def test_a_pfd_seed_is_never_split_across_jobs(self):
        tags, units = self.pfd_grid((1, 2))
        for cap in (1, 2):
            with self.subTest(cap=cap), patch.object(fleet, "UNITS_PER_JOB", cap):
                with self.assertRaisesRegex(ValueError, "FLEET_UNITS_PER_JOB"):
                    fleet.main("compose", self.batch)
        for cap in (3, 4, 5):
            with self.subTest(cap=cap), patch.object(fleet, "UNITS_PER_JOB", cap):
                fleet.main("compose", self.batch)
                self.assertEqual(self.requested(), [tags[:3], tags[3:]])

        def cache(tag, job):
            data = b"MCPFD qnet = 1e-15\n"
            (self.work / tag).mkdir(exist_ok=True)
            (self.work / tag / "ngspice.log").write_bytes(data)
            fleet.save(self.work / tag / "fleet.json", {
                "id": tag, "job_id": job, "key": units[tag]["key"],
                "worker_environment": self.worker, "stdout_sha256": fleet.sha(data)})
        # Seed 1 straddles two jobs; seed 2 lost one leg. Both rerun whole,
        # and the ledgered request that split seed 1 is not re-attached.
        for tag, job in zip(tags, ["a", "b", "b", "b", "b"]):
            cache(tag, job)
        fleet.main("compose", self.batch)
        self.assertEqual(self.requested(), [tags])
        with self.assertRaises((ValueError, OSError)):
            fleet.main("verify", self.batch)
        cache(tags[5], "b")
        with self.assertRaisesRegex(ValueError, "split across jobs"):
            fleet.main("verify", self.batch)
        cache(tags[0], "b")
        fleet.main("verify", self.batch)

    def test_control_comparisons_are_never_split_across_jobs(self):
        runs = ("mc1_seedA_run1", "mc1_seedA_run2", "mc1_seedB", "mc0_seedA", "mc0_seedB")
        tags = [f"ctl_{stage}_ff_{run}" for stage in ("dc", "sw") for run in runs]
        (self.batch / "units.tsv").write_text("".join(
            f"{t}\tctl_{t.split('_')[1]}\tff\t900\ttb_mc_cp_dc.sp\n" for t in tags))
        decks = self.batch / "decks"
        for tag in tags:
            (decks / f"{tag}.spice").write_text(f"* {tag}\n")
        shutil.copyfile(BENCH / "tb_mc_cp_dc.sp", decks / "tb_mc_cp_dc.sp")
        for root in (decks, self.work):
            (root / "dut.spice").write_text("DUT")
        with patch.object(fleet, "UNITS_PER_JOB", 8):
            fleet.main("compose", self.batch)
        self.assertEqual(self.requested(), [tags[:5], tags[5:]])
        # Cached receipts from two jobs: the mismatch-on seed-B run alone on
        # the second would pass the seed-sensitivity leg on a host difference.
        receipts = {tag: {"job_id": "a"} for tag in tags}
        receipts[tags[2]] = {"job_id": "b"}
        self.assertEqual(fleet.split_groups(receipts), ["ctl_dc_ff"])
        with patch.object(fleet, "cached", side_effect=lambda work, tag, unit: receipts[tag]):
            with self.assertRaisesRegex(ValueError, "split across jobs"):
                fleet.main("verify", self.batch)
            fleet.main("compose", self.batch)
        self.assertEqual(self.requested(), [tags[:5]])

    def archive_members(self, rows, errored_csv, errored_receipts=(), split=()):
        """Run the archive builder over a small record: one switching draw and
        one PFD draw, with `rows` naming the CSVs that list a measured draw."""
        record = self.work / "record"
        record.mkdir(exist_ok=True)
        for name in (*fleet_archive.SAMPLES.values(), "negative_control.csv"):
            (record / name).write_text("corner,seed\n" + ("ff,1\n" if name in rows else ""))
        (record / "negative_control.csv").write_text("stage,corner,run\n")
        (record / "mc_cp_errored.csv").write_text("stage,corner,seed\n" + errored_csv)
        rid = "20261120-000000-abcdef0"
        tags = ["sw_ff_seed001", "pfd_ff_seed001_dm1n", "pfd_ff_seed001_d0", "pfd_ff_seed001_d1n"]
        snapshots = self.work / "netlist-snapshots"
        snapshots.mkdir(exist_ok=True)
        for suffix, name in (("cppfd", "dut.spice"), ("dff", "dut_dff.spice")):
            (self.work / name).write_text("DUT")
            (snapshots / f"{rid}-{suffix}.spice").write_text("DUT")
        for tag in tags:
            (self.work / tag).mkdir(exist_ok=True)
            (self.work / tag / "ngspice.log").write_text(tag)

        def cached(work, tag, unit):
            receipt = {"job_id": "b" if tag in split else "a", "worker_environment": {}}
            if tag in errored_receipts:
                receipt["status"] = "error"
            return receipt

        units = dict.fromkeys(tags)
        with (patch.object(fleet_archive, "WORK", self.work),
              patch.object(fleet_archive, "EXP", self.work),
              patch.object(fleet_archive, "cached", side_effect=cached),
              patch.object(fleet_archive, "expected_units",
                           side_effect=lambda batch: units if batch.name == "full" else {})):
            return list(fleet_archive.members(record, "full", rid))

    def test_archive_requires_the_errored_csv_to_match_the_error_receipts(self):
        both = ("mc_cp_switch.csv", "mc_pfd_cp.csv")
        self.archive_members(both, "")
        self.archive_members(("mc_pfd_cp.csv",), "sw,ff,1\n", ["sw_ff_seed001"])
        # One errored leg errors the whole PFD seed.
        self.archive_members(("mc_cp_switch.csv",), "pfd,ff,1\n", ["pfd_ff_seed001_d0"])
        for rows, listed, receipts, message in (
                # A measured zero row beside an error receipt and an empty list.
                (both, "", ["sw_ff_seed001"], "receipts differ"),
                (both, "", ["pfd_ff_seed001_d1n"], "receipts differ"),
                (("mc_pfd_cp.csv",), "sw,ff,1\n", [], "receipts differ"),
                (both, "sw,ff,1\n", ["sw_ff_seed001"], "both measured and listed"),
                (both, "pfd,ff,1\n", ["pfd_ff_seed001_d0"], "both measured and listed")):
            with self.subTest(listed=listed, receipts=receipts):
                with self.assertRaisesRegex(ValueError, message):
                    self.archive_members(rows, listed, receipts)
        with self.assertRaisesRegex(ValueError, "split across jobs"):
            self.archive_members(both, "", split=["pfd_ff_seed001_d0"])

    def test_collect_rejects_a_report_row_that_contradicts_the_worker_record(self):
        fleet.main("compose", self.batch)
        names = fleet.load(self.batch / "requests.json")["requests"]
        fleet.save(self.batch / "accepted.json", dict(zip(names, ["job-1", "job-2"])))
        def attach(cmd):
            out = Path(cmd[cmd.index("-o") + 1])
            tag = fleet.load(Path(cmd[2]))["decks"][0]["id"]
            key = self.units[tag]["key"]
            row = {"id": tag, "deck_sha256": key["deck_sha256"], "status": "pass", "exit_code": 0,
                   "duration_s": 10.5}
            (out / tag).mkdir(parents=True, exist_ok=True)
            (out / tag / "stdout.bin").write_text("tcq_r = 1.2e-9\ntcq_f = 2.4e-9\n")
            fleet.save(out / tag / "unit.json", {"key": key, "result": dict(row, duration_s=99.0)})
            return json.dumps({"backend": "batch", "status": "pass", "units": [row],
                               "environment": {"remote": {"job_id": "job-1", "worker_environment": self.worker}}})
        with patch.object(subprocess, "run", side_effect=attach_run(attach)):
            with self.assertRaisesRegex(ValueError, "mismatched completion record"):
                fleet.main("collect", self.batch)
        self.assertFalse((self.work / self.tags[0] / "fleet.json").exists())

    def collect_one(self, edit_result=None, row_extra=None):
        """Collect one passing unit, after damaging the worker's record."""
        fleet.main("compose", self.batch)
        names = fleet.load(self.batch / "requests.json")["requests"]
        fleet.save(self.batch / "accepted.json", dict(zip(names, ["job-1", "job-2"])))
        def attach(cmd):
            out = Path(cmd[cmd.index("-o") + 1])
            tag = fleet.load(Path(cmd[2]))["decks"][0]["id"]
            key = self.units[tag]["key"]
            data = b"tcq_r = 1.2e-9\ntcq_f = 2.4e-9\n"
            result = {"id": tag, "deck_sha256": key["deck_sha256"], "status": "pass",
                      "exit_code": 0, "stdout_sha256": fleet.sha(data)}
            row = dict(result, **(row_extra or {}))
            (out / tag).mkdir(parents=True, exist_ok=True)
            (out / tag / "stdout.bin").write_bytes(data)
            if edit_result:
                edit_result(result, out / tag)
            fleet.save(out / tag / "unit.json", {"key": key, "result": result})
            return json.dumps({"backend": "batch", "status": "pass", "units": [row],
                               "environment": {"remote": {"job_id": "job-1", "worker_environment": self.worker}}})
        with patch.object(subprocess, "run", side_effect=attach_run(attach)):
            fleet.collect(self.batch, names[0], "job-1", self.units)

    def assert_no_receipt(self):
        self.assertFalse((self.work / self.tags[0] / "fleet.json").exists())

    def test_collect_requires_a_worker_completion_record(self):
        cases = {"empty": lambda result, _: result.clear()}
        for field in ("id", "status", "exit_code", "deck_sha256"):
            cases[f"no {field}"] = lambda result, _, field=field: result.pop(field)
        # A recorded null is not satisfied by a report row lacking the field.
        cases["null absent from row"] = lambda result, _: result.update(engine_version=None)
        for name, edit in cases.items():
            with self.subTest(name):
                with self.assertRaisesRegex(ValueError, "mismatched completion record"):
                    self.collect_one(edit)
                self.assert_no_receipt()

    def test_collect_rejects_stdout_that_differs_from_the_worker_digest(self):
        def replace(_, directory):
            (directory / "stdout.bin").write_bytes(b"tcq_r = 9e-9\ntcq_f = 9e-9\n")
        with self.assertRaisesRegex(ValueError, "worker's digest"):
            self.collect_one(replace)
        self.assert_no_receipt()

    def test_nominal_csv_selects_only_its_stage_corner_and_seed(self):
        (self.work / "negative_control.csv").write_text(
            "stage,corner,run\ndc,typical,mc1_seedA_run1\ndc,typical,mc1_seedA_run1\n")
        for name in fleet_archive.SAMPLES.values():
            (self.work / name).write_text("corner,seed\ntypical,1\n")
        (self.work / "pfd_ss_seed001_d0.log").touch()
        tags, listed, _ = fleet_archive.record_tags(self.work, samples=True)
        self.assertEqual(listed, set())
        self.assertEqual(tags, {"ctl_dc_typical_mc1_seedA_run1", "dc_typical_seed001",
                                "dff_typical_seed001", "sw_typical_seed001",
                                "pfd_typical_seed001_dm1n", "pfd_typical_seed001_d0",
                                "pfd_typical_seed001_d1n"})

    def test_record_provenance_uses_only_archived_units_and_their_source_jobs(self):
        # The same host ran two jobs. Older cached receipts omit their launch
        # grid, and a worker stamp can identify the PDK without naming a host.
        evidence = {
            "jobs": {"job-A": {"hostname": "unavailable"}, "job-B": {}, "job-C": {"hostname": "worker-a"}},
            "units": {
                "ctl_dc_one": {"job_id": "job-A"},
                "dc_seed001": {"job_id": "job-B", "execution_host": "worker-a"},
                "dc_seed002": {"job_id": "job-B", "execution_host": "worker-a"},
                "dc_seed003": {"job_id": "job-C", "source_grid": "nominal"},
            },
        }
        control = self.work / "batch/control"
        control.mkdir()
        (control / "jobs.tsv").write_text("request.json\tjob-A\n")
        fleet.save(self.batch / "accepted.json", {"request.json": "job-B", "unused.json": "unused"})
        rid = "20261227-000000-abcdef0"
        with (patch.object(fleet_archive, "WORK", self.work),
              patch.object(fleet_archive, "publish", return_value=evidence),
              contextlib.redirect_stdout(io.StringIO()) as out):
            fleet_archive.main(["publish", str(self.work), "nominal", rid])
        self.assertEqual(out.getvalue().splitlines(), [
            "  - Execution backend: `batch` (klt deck list). The receipts cover 4 units from 3 jobs.",
            "  - Execution hosts (unit counts): `worker-a` (3), unattributed (1)",
            "  - Control units: 1 reused from the `control` grid (1 job).",
            "  - Sample units: 2 reused from the `full` grid (1 job).",
            "  - Sample units: 1 from the `nominal` grid (1 job).",
        ])

    def test_correction_provenance_reports_both_backends(self):
        evidence = {"jobs": {"batch-a": {}, "local-b": {"execution_backend": "local-parallel"}},
                    "units": {"dc_a": {"job_id": "batch-a", "source_grid": "full"},
                              "pfd_b": {"job_id": "local-b", "source_grid": "local-correction"}}}
        summary = fleet_archive.execution_summary(evidence, "full")
        self.assertIn("Execution backend: `batch` (1 unit), `local-parallel` (1 unit)", summary)

    def test_published_archive_round_trips_and_rejects_changed_bytes(self):
        rid = "20261120-000000-abcdef0"
        path = self.work / "manifest.json"
        stored = self.work / "stored"
        contents = [("negative_control.csv", b"stage,corner"), ("fleet.json", b"{}")]

        def store_or_fetch(cmd, *, cwd, check, stdout=None):
            if cmd[0].endswith("artifact-put.sh"):
                self.assertEqual(cmd[1:3], ["mc-cp-mismatch", rid])
                shutil.copyfile(Path(cwd) / cmd[3], stored)
                fleet.save(path, {"entries": [{"sha256": fleet.sha(stored.read_bytes())}]})
            elif cmd[1:3] == ["artifact", "get"]:
                shutil.copyfile(stored, cmd[-1])
            else:
                self.assertEqual(cmd, ["klt", "artifact", "verify", str(path)])

        with (
            patch.object(fleet_archive, "WORK", self.work),
            patch.object(fleet_archive, "manifest", return_value=path),
            patch.object(fleet_archive, "members", return_value=contents),
            patch.object(subprocess, "run", side_effect=store_or_fetch),
        ):
            fleet_archive.publish(self.work, "control", rid)
            self.assertEqual(fleet_archive.publish(self.work, "control", rid), {})
            dest = self.work / "restored"
            fleet_archive.restore(rid, dest)
            self.assertEqual({p.name: p.read_bytes() for p in dest.iterdir()}, dict(contents))
            stored.write_bytes(b"unrelated archive")
            with self.assertRaisesRegex(ValueError, "checksum"):
                fleet_archive.restore(rid, self.work / "corrupt")


class DeckComposition(unittest.TestCase):
    """A composed unit deck is simenv_run_deck's composition plus the thread pin."""

    PIN = [".control", "  set num_threads=1", ".endc"]
    # Stage decks that drive their transient from their own `.control` block,
    # and the one that relies on batch auto-run; the pin is set-only so that
    # it fits both (a `run` there re-runs the second kind's analysis).
    OWN_CONTROL = ("tb_mc_cp_dc.sp", "tb_mc_cp_switch.sp", "tb_mc_pfd_cp.sp")

    def legacy(self, tag, deck, libs, temp, kvs):
        """What write_unit_deck emitted before the pin, from the grid's own row."""
        lines = [
            "* GENERATED by run_batch.sh -- do not edit; mirrors simenv_run_deck's",
            "* composition (sim/lib/simenv.sh) for the klt sim deck-list transport.",
            f"* tag={tag} libs={libs} temp={temp}C",
            '.include "$PDK_ROOT/gf180mcuD/libs.tech/ngspice/design.ngspice"',
            f'.lib "$PDK_ROOT/gf180mcuD/libs.tech/ngspice/sm141064.ngspice" {libs}',
            f".temp {temp}",
            f".param sim_temp={temp}",
        ]
        for kv in kvs.split():
            key, value = kv.split("=", 1)
            lines.append(f".option rndseed={value}" if key == "rndseed" else f".param {key}={value}")
        return lines + [f'.include "{deck}"', ".end"]

    def test_every_unit_deck_pins_one_thread_right_before_the_campaign_deck(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                ["bash", str(BENCH / "run_batch.sh"), "compose", "control", "20260927-093235-b994116"],
                text=True, capture_output=True, check=False, timeout=60,
                env={**os.environ, "RUN_BATCH_WORK": tmp})
            self.assertEqual(proc.returncode, 0, proc.stderr)
            batch = Path(tmp) / "batch" / "control"
            with (batch / "grid.tsv").open() as stream:
                rows = [line.rstrip("\n").split("\t") for line in stream]
            decks = {tag: (batch / "decks" / f"{tag}.spice").read_text().splitlines()
                     for tag, *_ in rows}
        self.assertEqual(len(rows), 420)
        for tag, _, _, deck, libs, temp, _, _, kvs in rows:
            with self.subTest(tag=tag):
                lines = decks[tag]
                self.assertEqual(lines.count(".control"), 1)
                at = lines.index(".control")
                self.assertEqual(lines[at:at + 3], self.PIN)
                self.assertEqual(lines[at + 3:], [f'.include "{Path(deck).name}"', ".end"])
                self.assertEqual(lines[:at] + lines[at + 3:],
                                 self.legacy(tag, Path(deck).name, libs, temp, kvs))

    def test_the_set_only_pin_fits_both_deck_classes(self):
        # The set-only form relies on these deck classes; a change here is a
        # change to what write_unit_deck's pin has to fit.
        for name in self.OWN_CONTROL:
            self.assertIn("\n.control\n", (BENCH / name).read_text(), name)
        dff = ((SIM.parent / "design/netlist/dff_tg_3v3.spice").read_text()
               + (BENCH / "tb_mc_dff_ctq.sp").read_text())
        self.assertNotIn("\n.control\n", dff)
        self.assertNotIn("run", self.PIN)


class RecordGrid(unittest.TestCase):
    """Render the production reports on a small grid without a simulator."""

    def render(self, points, predecessor=None, replay=False, errored_tags=()):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            runner = repo / "sim/mc-cp-mismatch/testbench/run.sh"
            runner.parent.mkdir(parents=True)
            shutil.copy2(BENCH / "run.sh", runner)
            (runner.parent / "tb_mc_dff_ctq.sp").touch()
            lib = repo / "sim/lib/simenv.sh"
            lib.parent.mkdir()
            # Production runner and heredoc; only tools and engine are stubbed.
            lib.write_text((SIM / "lib/simenv.sh").read_text() + """
simenv_require_tools() { :; }
simenv_apply_omp_pin() { :; }
simenv_record_id() { echo fixture; }
simenv_git_state() { echo clean; }
simenv_host() { echo "test recorder OS / arch"; }
simenv_git_sha() { echo abcdef0; }
simenv_ngspice_version() { echo ngspice-47; }
simenv_xschem_version() { :; }
simenv_provenance() { echo "# fixture"; }
simenv_run_deck_retried() {
  mkdir -p "$2/$3"
  cp "$FIXTURE_LOGS/$3.log" "$2/$3/ngspice.log"
}
""")
            args = ["--control"]
            fixture_env = {}
            if predecessor:
                # Use two archived draws per stage to exercise the sample report,
                # including the original nominal CSV schema on the older side.
                args = []
                for name in ("fleet_batch.py", "fleet_archive.py", "nonconverged-units.txt"):
                    shutil.copyfile(BENCH / name, runner.parent / name)
                shutil.copyfile(SIM / "lib/fleet_receipt.py", lib.parent / "fleet_receipt.py")
                shutil.copyfile(SIM / "pdk.json", repo / "sim/pdk.json")
                corners = runner.parent.parent / "corners"
                corners.mkdir()
                (corners / predecessor).symlink_to(BENCH.parent / "corners" / predecessor)
                fixture_env = {
                    "SIM_SUPERSEDES": predecessor, "N_DC": "2", "N_SW": "2",
                    "N_PFD": "2", "N_DFF": "2", "KLT_SIM_BACKEND": "local",
                    "FIXTURE_LOGS": str(BENCH.parent / "corners/20261120-024846-61c1dc6"),
                }
            else:
                with lib.open("a") as stream:
                    stream.write("simenv_emit_control_evidence() { :; }\n"
                                 "simenv_control_md_rows() { :; }\n"
                                 "simenv_control_report() { :; }\n")
            if replay:
                # Supply collected units and stand in for the network publisher.
                # The receipt-to-summary path is exercised in Transport.
                fixture_env["SIM_FLEET_REPLAY"] = "1"
                work = runner.parent.parent / "work"
                work.mkdir()
                for dut in ("dut.spice", "dut_dff.spice"):
                    (work / dut).touch()
                (runner.parent / "fleet_batch.py").write_text("print('ngspice-47')\n")
                (runner.parent / "fleet_archive.py").write_text(
                    "import sys\nassert sys.argv[1] == 'publish'\n"
                    "count = 20 if sys.argv[3] == 'control' else 32\n"
                    "print(f'  - Execution hosts (unit counts): unattributed ({count})')\n")
                if predecessor:
                    for log in Path(fixture_env["FIXTURE_LOGS"]).glob("*_typical_27c_3.30v_*.log"):
                        unit = runner.parent.parent / "work" / log.stem
                        unit.mkdir(parents=True)
                        (unit / "ngspice.log").symlink_to(log)
            if errored_tags:
                (runner.parent / "nonconverged-units.txt").write_text("\n".join(errored_tags) + "\n")
                for tag in errored_tags:
                    unit = runner.parent.parent / "work" / tag
                    unit.mkdir(parents=True, exist_ok=True)
                    (unit / "errored.json").write_text("{}")
            netlist = repo / "design/netlist.sh"
            netlist.parent.mkdir()
            netlist.write_text('#!/bin/sh\ntouch "$3/dut.spice"\n')
            netlist.chmod(0o755)
            (repo / "design/netlist").mkdir()
            (repo / "design/netlist/dff_tg_3v3.spice").touch()
            env = {k: v for k, v in os.environ.items()
                   if k not in ("MCCP_CORNER_POINTS", "SIM_FLEET_REPLAY")}
            if points:
                env["MCCP_CORNER_POINTS"] = points
            proc = subprocess.run(["bash", str(runner), *args], text=True,
                                  capture_output=True, check=False, timeout=30, env={**env, **fixture_env})
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return (repo / "sim/mc-cp-mismatch/records/fixture.md").read_text()

    def test_nominal_sample_record_compares_only_measured_corners(self):
        prior = "20260731-212614-640560e"
        report = self.render("typical 27 3.30", prior)
        self.assertIn("  - Host: test recorder OS / arch", report)
        self.assertNotIn("Recording host:", report)
        self.assertIn("This nominal-only distribution", report)
        self.assertIn(f"**Supersedes**: {prior}", report)
        self.assertIn(f"Comparison with predecessor `{prior}`", report)
        self.assertIn(f"| `{prior}` | +1.3420% | +0.7494% | +0.0742%", report)
        self.assertIn("| `fixture` | +3.2906% | +2.7584% | +2.1388%", report)
        self.assertNotIn("ff_-40c_3.63v", report)
        self.assertNotIn("an `sf` point", report)
        self.assertNotIn("host effect", report)

    def test_fleet_control_and_sample_render_the_recording_host_separately(self):
        for prior in (None, "20260731-212614-640560e"):
            with self.subTest(prior=prior):
                record = self.render("typical 27 3.30", prior, replay=True)
                count = 32 if prior else 20
                self.assertIn("  - Recording host: test recorder OS / arch\n"
                              f"  - Execution hosts (unit counts): unattributed ({count})", record)
                self.assertNotIn("  - Host:", record)

    def test_record_counts_only_errored_draws_inside_the_replayed_grid(self):
        corner = "typical_27c_3.30v"
        record = self.render("typical 27 3.30", "20260731-212614-640560e",
                             replay=True, errored_tags=[f"sw_{corner}_seed002",
                                                        f"sw_{corner}_seed003"])
        self.assertIn(f"`sw` at `{corner}` seed 2 (n=1)", record)
        self.assertNotIn("seed 3 (n=", record)

    def test_ff_sample_uses_the_declared_predecessor_and_requires_overlap(self):
        prior = "20260927-102154-d004d5b"
        report = self.render("ff -40 3.63", prior)
        self.assertIn(f"| `{prior}` | +3.7754% | +3.1553% | +2.3918%", report)
        self.assertIn("| `fixture` | +6.4859% | +5.9503% | +5.2664%", report)

        disjoint = self.render("ff -40 3.63", "20260731-212614-640560e")
        self.assertIn("no shared seed-1 DC corner", disjoint)
        self.assertNotIn("| Record | 0.9 V |", disjoint)

    def test_default_nominal_and_unmatched_grids(self):
        for points, count, sample in [
            (None, 21, "20260927-102154-d004d5b"),
            ("typical 27 3.30", 1, "20260731-212614-640560e"),
            ("ss 125 2.97", 1, None),
        ]:
            with self.subTest(points=points):
                text = self.render(points)
                self.assertIn(f"a {count}-point corner grid", text)
                self.assertIn(f"this {count}-of-45 corner grid", text)
                self.assertNotIn("3-of-45", text)
                belongs = text.split("Grid reference (sample record):")[1]
                belongs = belongs.split("Sibling campaign")[0]
                self.assertIn(f"{sample}.md" if sample else "(none", belongs)
                self.assertEqual("point for\n  point" in text, sample is not None)
                self.assertIn("this control verifies is its\n  own**", text)
                self.assertNotIn("belongs to", text)


class ReplayGuard(unittest.TestCase):
    def run_vco_control(self, **env):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            runner = repo / "sim/vco-tuning-range/testbench/run_mismatch.sh"
            runner.parent.mkdir(parents=True)
            shutil.copyfile(SIM / runner.relative_to(repo / "sim"), runner)
            replay = runner.with_name("fleet_replay.sh")
            shutil.copyfile(SIM / replay.relative_to(repo / "sim"), replay)
            lib = repo / "sim/lib/simenv.sh"
            lib.parent.mkdir()
            # Only stub the tools and the engine. Run the production entry
            # point, callback registration and shared guard in the fixture.
            lib.write_text((SIM / "lib/simenv.sh").read_text() + """
simenv_require_tools() { :; }
simenv_apply_omp_pin() { :; }
simenv_record_id() { echo fixture; }
simenv_run_deck_retried() { echo 'engine reached' >&2; exit 98; }
""")
            dut = repo / "design/netlist/vco.spice"
            dut.parent.mkdir(parents=True)
            dut.touch()
            return subprocess.run(["bash", str(runner), "--control"], text=True,
                                  capture_output=True, check=False, timeout=10,
                                  env={**os.environ, "KLT_SIM_BACKEND": "batch",
                                       "SIM_ALLOW_LOCAL_GRID": "", **env})

    def test_vco_standalone_control_refuses_a_local_grid_under_batch(self):
        proc = self.run_vco_control(SIM_FLEET_REPLAY="")
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("SIM_ALLOW_LOCAL_GRID", proc.stderr)
        self.assertNotIn("engine reached", proc.stderr)

    def test_vco_standalone_control_replay_never_falls_back_to_the_engine(self):
        # Nothing collected: the replay must stop at its own hard error, not
        # at the local-grid guard and not at the engine.
        proc = self.run_vco_control(SIM_FLEET_REPLAY="1")
        self.assertEqual(proc.returncode, 3, proc.stderr)
        self.assertIn("SIM_FLEET_REPLAY=1 but", proc.stderr)
        self.assertIn("run_batch.sh collect", proc.stderr)
        self.assertNotIn("engine reached", proc.stderr)
        self.assertNotIn("SIM_ALLOW_LOCAL_GRID", proc.stderr)
