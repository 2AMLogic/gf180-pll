#!/usr/bin/env python3
"""Unit tests for the execution-backend seam (#496).

    python3 -m unittest discover -s sim/tests -v

No PDK, no ngspice, no network, no cloud credential and no `aws` binary: the
batch backend's transport is an injected callable in every test here, in the
same "no test in this suite ever calls the real thing" discipline the rest of
``sim/tests`` keeps for ``subprocess``. What is exercised is the part that
can be wrong *without* a fleet: how a deck is relocated, what job document is
shaped from it, how a returned status is classified back into the harness's
own per-point status vocabulary, and what all of that puts in a record's
provenance.
"""

from __future__ import annotations

import inspect
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

SIM_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM_DIR))

from _fixtures import ManifestFixture, fake_pdk  # noqa: E402
from harness import batch, corners, execution, report, runner, testbench  # noqa: E402


# ===========================================================================
# 1. Deck introspection -- what a relocating backend has to ship
# ===========================================================================

class DeckDependencyTests(unittest.TestCase):
    DECK = """* header
.param vdd_val=3.3
.include "/pdk/gf180mcuD/libs.tech/ngspice/design.ngspice"
.lib "/pdk/gf180mcuD/libs.tech/ngspice/sm141064.ngspice" typical
.lib "/pdk/gf180mcuD/libs.tech/ngspice/sm141064.ngspice" res_typical
.include /repo/design/netlist/pll_top.spice
.inc "/repo/sim/x/testbench/tb.sp"
.control
tran 1n 5u
.endc
.end
"""

    def test_every_include_and_lib_path_is_found_once(self):
        found = execution.deck_dependencies(self.DECK)
        self.assertEqual(
            found,
            [
                "/pdk/gf180mcuD/libs.tech/ngspice/design.ngspice",
                "/pdk/gf180mcuD/libs.tech/ngspice/sm141064.ngspice",
                "/repo/design/netlist/pll_top.spice",
                "/repo/sim/x/testbench/tb.sp",
            ],
        )

    def test_a_lib_section_name_is_not_mistaken_for_a_file(self):
        self.assertNotIn("typical", execution.deck_dependencies(self.DECK))
        self.assertNotIn("res_typical", execution.deck_dependencies(self.DECK))

    def test_non_card_lines_are_ignored(self):
        self.assertEqual(execution.deck_dependencies("* .include nope\ntran 1n 5u\n"), [])


class HostTallyTests(unittest.TestCase):
    def test_unattributed_points_are_counted_but_are_not_a_host(self):
        tally = execution.HostTally()
        tally.add("host-a")
        tally.add("host-a")
        tally.add("")
        self.assertEqual(tally.distinct, 1)
        self.assertEqual(tally.as_dict(), {"": 1, "host-a": 2})


# ===========================================================================
# 2. The local backend is still exactly what it always was
# ===========================================================================

class LocalBackendTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.deck = self.root / "d.spice"
        self.deck.write_text("* deck\n.end\n")

    def test_argv_cwd_and_output_join_are_unchanged(self):
        seen = {}

        def _run(argv, **kwargs):
            seen["argv"] = argv
            seen["cwd"] = kwargs.get("cwd")
            seen["env"] = kwargs.get("env")
            return subprocess.CompletedProcess(argv, 0, stdout="m_v = 1.0\n", stderr="warn")

        with mock.patch.object(subprocess, "run", side_effect=_run):
            got = execution.LocalBackend().run_deck(self.deck, self.root, 30, None)

        self.assertEqual(seen["argv"], ["ngspice", "-b", str(self.deck)])
        self.assertEqual(seen["cwd"], self.root)
        # An absent pin must leave the child's environment bit-for-bit ambient.
        self.assertIsNone(seen["env"])
        self.assertEqual(got.output, "m_v = 1.0\n" + "\n" + "warn")
        self.assertEqual(got.returncode, 0)
        self.assertTrue(got.host)

    def test_an_omp_pin_is_layered_over_the_ambient_environment(self):
        seen = {}

        def _run(argv, **kwargs):
            seen["env"] = kwargs.get("env")
            return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

        with mock.patch.object(subprocess, "run", side_effect=_run):
            execution.LocalBackend().run_deck(
                self.deck, self.root, 30, {"OMP_NUM_THREADS": "2"}
            )
        self.assertEqual(seen["env"]["OMP_NUM_THREADS"], "2")
        self.assertIn("PATH", seen["env"])

    def test_a_timeout_is_reported_as_a_timeout_not_an_exception(self):
        with mock.patch.object(
            subprocess, "run", side_effect=subprocess.TimeoutExpired("ngspice", 5)
        ):
            got = execution.LocalBackend().run_deck(self.deck, self.root, 5, None)
        self.assertTrue(got.timed_out)
        self.assertEqual(got.returncode, -1)
        self.assertEqual(got.output, "")

    def _timeout_with(self, stdout, stderr):
        exc = subprocess.TimeoutExpired("ngspice", 5, output=stdout, stderr=stderr)
        with mock.patch.object(subprocess, "run", side_effect=exc):
            return execution.LocalBackend().run_deck(self.deck, self.root, 5, None)

    def test_a_timeout_keeps_partial_text_stdout_and_stderr(self):
        got = self._timeout_with("tran step 1\n", "warn: slow\n")
        self.assertTrue(got.timed_out)
        self.assertIn("tran step 1", got.output)
        self.assertIn("warn: slow", got.output)

    def test_a_timeout_keeps_partial_bytes_streams(self):
        got = self._timeout_with(b"out-bytes", b"err-bytes")
        self.assertIn("out-bytes", got.output)
        self.assertIn("err-bytes", got.output)

    def test_a_timeout_with_incomplete_utf8_does_not_raise(self):
        truncated = "volt \u00b5".encode("utf-8")[:-1]  # half of a 2-byte char
        got = self._timeout_with(truncated, b"\xe2\x82")
        self.assertTrue(got.timed_out)
        self.assertIn("volt", got.output)

    def test_a_timeout_with_one_absent_stream_keeps_the_other(self):
        got = self._timeout_with(None, "only-stderr")
        self.assertIn("only-stderr", got.output)
        got = self._timeout_with("only-stdout", None)
        self.assertIn("only-stdout", got.output)

    def test_a_timeout_with_no_streams_has_empty_output(self):
        self.assertEqual(self._timeout_with(None, None).output, "")
        self.assertEqual(self._timeout_with(b"", b"").output, "")


# ===========================================================================
# 3. Batch config resolution -- and refusing to guess
# ===========================================================================

class BatchConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.script = self.root / "provision.sh"
        self.script.write_text("#!/bin/sh\n")

    def test_no_provision_script_is_an_error_naming_the_variable(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(execution.BackendError) as caught:
                batch.resolve_config()
        self.assertIn("SIM_BATCH_PROVISION_SCRIPT", str(caught.exception))

    def test_sim_batch_env_wins_over_the_layers_own_env_file(self):
        (self.root / "batch-fleet.env").write_text(
            'BATCH_JOB_BUCKET="from-file"\nBATCH_REGION="eu-west-1"\n'
        )
        env = {
            "SIM_BATCH_PROVISION_SCRIPT": str(self.script),
            "SIM_BATCH_JOB_BUCKET": "from-env",
        }
        with mock.patch.dict("os.environ", env, clear=True):
            config = batch.resolve_config()
        self.assertEqual(config.bucket, "from-env")
        # Not overridden, so it still falls through to the layer's own file --
        # which is the single source of truth its IAM policy is bound to.
        self.assertEqual(config.region, "eu-west-1")
        self.assertEqual(config.profile, batch.DEFAULT_PROFILE)

    def test_klt_names_are_honoured_so_one_host_export_drives_both(self):
        env = {
            "KLT_BATCH_PROVISION_SCRIPT": str(self.script),
            "KLT_BATCH_JOB_BUCKET": "b",
            "KLT_BATCH_REGION": "us-east-1",
        }
        with mock.patch.dict("os.environ", env, clear=True):
            config = batch.resolve_config()
        self.assertEqual(config.job_uri("j1"), "s3://b/jobs/j1")

    def test_an_unresolvable_bucket_says_all_three_places_it_looked(self):
        with mock.patch.dict(
            "os.environ", {"SIM_BATCH_PROVISION_SCRIPT": str(self.script)}, clear=True
        ):
            with self.assertRaises(execution.BackendError) as caught:
                batch.resolve_config()
        message = str(caught.exception)
        self.assertIn("SIM_BATCH_", message)
        self.assertIn("KLT_BATCH_", message)
        self.assertIn("batch-fleet.env", message)

    def test_provenance_withholds_the_bucket_and_the_host_path(self):
        """A record is committed evidence in a repo prepared to be public."""
        config = batch.BatchConfig(
            bucket="acct-12345-jobs",
            region="us-east-1",
            profile="p",
            provision_script=Path("/home/someone/infra/provision.sh"),
        )
        rendered = json.dumps(config.as_dict())
        self.assertNotIn("acct-12345-jobs", rendered)
        self.assertNotIn("/home/someone", rendered)
        self.assertIn("us-east-1", rendered)


# ===========================================================================
# 4. Relocating a composed deck
# ===========================================================================

def _config(root: Path) -> batch.BatchConfig:
    return batch.BatchConfig(
        bucket="bucket",
        region="us-east-1",
        profile="profile",
        provision_script=root / "provision.sh",
    )


class RelocateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.pdk_dir = self.root / "pdk" / "gf180mcuD"
        (self.pdk_dir / "libs.tech" / "ngspice").mkdir(parents=True)
        self.models = self.pdk_dir / "libs.tech" / "ngspice" / "sm141064.ngspice"
        self.models.write_text("* models\n")
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.dut = self.repo / "pll_top.spice"
        self.dut.write_text("* dut\n")
        self.backend = batch.BatchBackend(
            pdk_variant_dir=self.pdk_dir,
            pdk_variant="gf180mcuD",
            config=_config(self.root),
            runner=lambda argv, **kw: subprocess.CompletedProcess(argv, 0, "", ""),
        )

    def test_pdk_paths_become_a_token_and_are_never_uploaded(self):
        deck = f'.lib "{self.models}" typical\n.include "{self.dut}"\n'
        relocated, uploads = self.backend.relocate(deck)
        self.assertIn(
            f'{batch.PDK_TOKEN}/libs.tech/ngspice/sm141064.ngspice', relocated
        )
        self.assertEqual(list(uploads), ["pll_top.spice"])
        self.assertNotIn(str(self.pdk_dir), relocated)

    def test_repo_files_are_referenced_by_base_name(self):
        deck = f'.include "{self.dut}"\n'
        relocated, uploads = self.backend.relocate(deck)
        self.assertIn('.include "pll_top.spice"', relocated)
        self.assertEqual(uploads["pll_top.spice"], self.dut.resolve())

    def test_a_dangling_dependency_refuses_rather_than_shipping_a_broken_deck(self):
        deck = '.include "/nope/missing.spice"\n'
        with self.assertRaises(execution.BackendError) as caught:
            self.backend.relocate(deck)
        self.assertIn("missing.spice", str(caught.exception))

    def test_two_different_files_with_one_base_name_are_refused(self):
        other = self.repo / "sub"
        other.mkdir()
        twin = other / "pll_top.spice"
        twin.write_text("* other\n")
        deck = f'.include "{self.dut}"\n.include "{twin}"\n'
        with self.assertRaises(execution.BackendError) as caught:
            self.backend.relocate(deck)
        self.assertIn("base names must be distinct", str(caught.exception))


# ===========================================================================
# 5. The job document
# ===========================================================================

class JobPlanTests(RelocateTests):
    def _plan(self, timeout_s: int = 900):
        deck_path = self.root / "typical_27c_3.30v.spice"
        deck_path.write_text(f'.lib "{self.models}" typical\n.include "{self.dut}"\n')
        return self.backend.plan_deck(deck_path, timeout_s)

    def test_the_spec_carries_the_points_own_timeout_and_the_pdk_variant(self):
        plan = self._plan(900)
        self.assertEqual(plan.spec["timeout_seconds"], 900)
        self.assertEqual(plan.spec["pdk_variant"], "gf180mcuD")
        self.assertEqual(plan.spec["tool"], "ngspice")
        self.assertEqual(plan.spec["cores_per_job"], 1)

    def test_the_job_command_resolves_the_pdk_on_the_instance(self):
        cmd = self._plan().spec["cmd"]
        self.assertIn(batch.PDK_TOKEN, cmd)
        self.assertIn("${PDK_ROOT%/}/gf180mcuD", cmd)

    def test_the_job_command_returns_the_rc_and_the_host_and_never_fails_the_job(self):
        """A non-zero ngspice exit is a property of the POINT, not the job.

        A job marked ``failed`` would be indistinguishable from a transport
        fault, which is a different diagnosis and a different remedy.
        """
        cmd = self._plan().spec["cmd"]
        self.assertIn(batch.RC_NAME, cmd)
        self.assertIn(batch.HOST_NAME, cmd)
        self.assertTrue(cmd.rstrip().endswith("exit 0"))

    def test_the_job_command_captures_the_executor_environment_best_effort(self):
        """A batch-vs-local disagreement must be attributable to an image delta.

        The PDK revision stamp, the ngspice banner and the image manifest are
        written to a contract file, and the capture can never fail the job.
        """
        cmd = self._plan().spec["cmd"]
        self.assertIn(batch.ENV_NAME, cmd)
        self.assertIn("/SOURCES", cmd)
        self.assertIn("ngspice --version", cmd)
        self.assertIn("/etc/eda-batch-image.json", cmd)
        self.assertIn(batch.ENV_NAME, batch.CONTRACT_OUTPUT_NAMES)
        self.assertTrue(cmd.rstrip().endswith("exit 0"))

    def test_the_inputs_are_the_deck_plus_everything_it_includes(self):
        plan = self._plan()
        self.assertEqual(
            sorted(plan.inputs),
            ["harness.spiceinit", "pll_top.spice", "typical_27c_3.30v.spice"],
        )
        # The deck's own bytes travel in `plan.deck`, relocated, not as a copy
        # of the on-disk original -- which still names this host's paths.
        self.assertIsNone(plan.inputs["typical_27c_3.30v.spice"])

    def test_job_ids_are_unique_per_submission(self):
        self.assertNotEqual(self._plan().job_id, self._plan().job_id)

    def test_planning_touches_no_transport(self):
        calls = []
        self.backend._run = lambda argv, **kw: calls.append(argv) or (
            subprocess.CompletedProcess(argv, 0, "", "")
        )
        self._plan()
        self.assertEqual(calls, [])


# ===========================================================================
# 6. Submission: refused by default, and classified on return
# ===========================================================================

class _FakeTransport:
    """Stands in for `aws` + the launch script, recording every call.

    ``states`` is the sequence of ``status.json`` states served to successive
    polls, so a test can make a job be ``running`` before it is terminal.
    """

    def __init__(
        self, states, outputs: dict[str, str] | None = None, instance="i-0abc",
        collect_rc: int = 0, collect_stderr: str = "",
    ):
        #: Exit status/stderr of the recursive output download (the files in
        #: ``outputs`` are still written, as a partial transfer would).
        self.collect_rc = collect_rc
        self.collect_stderr = collect_stderr
        self.states = list(states)
        self.outputs = outputs or {}
        self.instance = instance
        self.calls: list[list[str]] = []

    def __call__(self, argv, **kwargs):
        argv = list(argv)
        self.calls.append(argv)
        if argv[0] != "aws":
            return subprocess.CompletedProcess(argv, 0, "", "")
        if "status.json" in " ".join(argv):
            state = self.states.pop(0) if self.states else "done"
            body = json.dumps({"state": state, "instance_id": self.instance})
            return subprocess.CompletedProcess(argv, 0, body, "")
        if "cp" in argv:
            source, dest = argv[argv.index("cp") + 1 : argv.index("cp") + 3]
            if source.endswith("/outputs/"):
                # Collect: materialise the job's outputs into the destination.
                out = Path(dest)
                out.mkdir(parents=True, exist_ok=True)
                for name, text in self.outputs.items():
                    (out / name).write_text(text)
                return subprocess.CompletedProcess(
                    argv, self.collect_rc, "", self.collect_stderr
                )
        return subprocess.CompletedProcess(argv, 0, "", "")

    def launched(self) -> list[str]:
        return [a for a in self.calls if a[0] != "aws"]


class SubmissionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.pdk_dir = self.root / "gf180mcuD"
        self.pdk_dir.mkdir()
        self.deck = self.root / "typical_27c_3.30v.spice"
        self.deck.write_text("* deck\n.end\n")
        self.rundir = self.root / "run"

    def _backend(self, transport, apply=True):
        return batch.BatchBackend(
            pdk_variant_dir=self.pdk_dir,
            pdk_variant="gf180mcuD",
            config=_config(self.root),
            apply=apply,
            runner=transport,
            poll_interval_s=0,
        )

    def test_without_apply_nothing_is_submitted_at_all(self):
        transport = _FakeTransport(["done"])
        backend = self._backend(transport, apply=False)
        with self.assertRaises(execution.BackendError) as caught:
            backend.run_deck(self.deck, self.rundir, 60, None)
        self.assertIn("--batch-apply", str(caught.exception))
        self.assertEqual(transport.calls, [])

    def test_a_completed_job_returns_the_log_the_rc_and_the_executing_host(self):
        transport = _FakeTransport(
            ["running", "done"],
            outputs={
                batch.LOG_NAME: "m_vout = 1.65\n",
                batch.RC_NAME: "0",
                batch.HOST_NAME: "ip-10-0-0-7\n",
            },
        )
        got = self._backend(transport).run_deck(self.deck, self.rundir, 60, None)
        self.assertEqual(got.output, "m_vout = 1.65\n")
        self.assertEqual(got.returncode, 0)
        self.assertEqual(got.host, "ip-10-0-0-7")
        self.assertFalse(got.timed_out)
        self.assertEqual(len(transport.launched()), 1)

    def test_the_job_document_and_the_relocated_deck_are_staged_before_launch(self):
        transport = _FakeTransport(["done"], outputs={batch.RC_NAME: "0"})
        backend = self._backend(transport)
        backend.run_deck(self.deck, self.rundir, 60, None)
        plan = backend.jobs[0]
        staging = self.rundir / f".batch-{plan.job_id}"
        self.assertTrue((staging / "job.json").is_file())
        self.assertTrue((staging / "inputs" / self.deck.name).is_file())
        spec = json.loads((staging / "job.json").read_text())
        self.assertEqual(spec["timeout_seconds"], 60)

    def test_a_layer_timeout_becomes_a_point_timeout(self):
        transport = _FakeTransport(["timeout"], outputs={batch.RC_NAME: "-1"})
        got = self._backend(transport).run_deck(self.deck, self.rundir, 60, None)
        self.assertTrue(got.timed_out)
        self.assertIn("budget", got.detail)

    def test_an_interrupted_job_is_reported_not_silently_retried_forever(self):
        transport = _FakeTransport(["interrupted"])
        got = self._backend(transport).run_deck(self.deck, self.rundir, 60, None)
        self.assertNotEqual(got.returncode, 0)
        self.assertIn("interrupted", got.detail)
        self.assertFalse(got.timed_out)

    def test_a_job_that_never_reaches_a_terminal_state_times_out_the_point(self):
        transport = _FakeTransport(["running"] * 50)
        backend = self._backend(transport)
        backend.provision_grace_s = 0
        got = backend.run_deck(self.deck, self.rundir, 0, None)
        self.assertTrue(got.timed_out)
        self.assertIn("never reached a terminal state", got.detail)

    def test_two_decks_sharing_one_rundir_do_not_read_each_others_output(self):
        """#509, observed live: three of ten decks came back with a fourth's log.

        Every job's outputs are named identically (`ngspice.log`/`.rc`/`.host`),
        and `runner._run_phase` hands the batch backend the run's SHARED work
        directory for any manifest that declares no `raw_files`. Collecting into
        it let concurrent points overwrite one another, and the caller read back
        whichever job landed last -- one point's output attributed to another
        point's corner, which parses cleanly (and silently) whenever the two
        decks expect the same measurement names.
        """
        other = self.root / "ss_125c_2.97v.spice"
        other.write_text("* a different deck\n.end\n")

        first = self._backend(
            _FakeTransport(
                ["done"],
                outputs={batch.LOG_NAME: "MINE = 1\n", batch.RC_NAME: "0"},
            )
        ).run_deck(self.deck, self.rundir, 60, None)
        second = self._backend(
            _FakeTransport(
                ["done"],
                outputs={batch.LOG_NAME: "THEIRS = 2\n", batch.RC_NAME: "0"},
            )
        ).run_deck(other, self.rundir, 60, None)

        self.assertEqual(first.output, "MINE = 1\n")
        self.assertEqual(second.output, "THEIRS = 2\n")
        # And the shared rundir holds neither, so a later job cannot pick one up.
        self.assertFalse((self.rundir / batch.LOG_NAME).exists())
        self.assertFalse((self.rundir / batch.RC_NAME).exists())

    def test_a_decks_own_artefact_is_still_published_where_a_local_run_leaves_it(self):
        """A `raw_files` waveform must land in `rundir`, or the reduction is blind."""
        transport = _FakeTransport(
            ["done"],
            outputs={
                batch.LOG_NAME: "m = 1\n",
                batch.RC_NAME: "0",
                "jit.dat": "0 1 2\n",
            },
        )
        self._backend(transport).run_deck(self.deck, self.rundir, 60, None)
        self.assertEqual((self.rundir / "jit.dat").read_text(), "0 1 2\n")

    def test_the_launch_runs_under_the_resolved_region_and_profile(self):
        """#509: a launch that omits them asks as the launch script's OWN default.

        That default is the layer's *admin* provisioning identity, which a
        day-to-day submitting host has no credential for -- and the resulting
        failure is not a permission error but an empty subnet list, surfacing
        later as `only 0 subnet/AZ(s) resolved, floor is 3`, i.e. "the fleet is
        not provisioned" when the fleet was fine. Every transport call must run
        under the submission's resolved identity, the launch included.
        """
        transport = _FakeTransport(["done"], outputs={batch.RC_NAME: "0"})
        backend = self._backend(transport)
        backend.run_deck(self.deck, self.rundir, 60, None)
        argv = transport.launched()[0]
        self.assertEqual(argv[argv.index("--region") + 1], backend.config.region)
        self.assertEqual(argv[argv.index("--profile") + 1], backend.config.profile)

    def test_a_failed_upload_raises_rather_than_launching_a_job_with_no_inputs(self):
        def transport(argv, **kwargs):
            argv = list(argv)
            if argv[0] == "aws":
                return subprocess.CompletedProcess(argv, 1, "", "AccessDenied")
            raise AssertionError("launch must not be reached")

        backend = self._backend(transport)
        with self.assertRaises(execution.BackendError) as caught:
            backend.run_deck(self.deck, self.rundir, 60, None)
        self.assertIn("AccessDenied", str(caught.exception))


class CollectionFailureTests(SubmissionTests):
    """A nonzero output download fails the point, keeping what arrived (#714)."""

    COMPLETE = {
        batch.LOG_NAME: "m_vout = 1.65\n",
        batch.RC_NAME: "0",
        batch.HOST_NAME: "ip-10-0-0-7\n",
    }

    def test_nonzero_download_after_a_complete_log_is_an_execution_failure(self):
        transport = _FakeTransport(
            ["done"], outputs=self.COMPLETE, collect_rc=1,
            collect_stderr="download failed: connection reset\n",
        )
        backend = self._backend(transport)
        got = backend.run_deck(self.deck, self.rundir, 60, None)
        job_id = backend.jobs[0].job_id
        self.assertTrue(got.execution_failed)
        self.assertFalse(got.timed_out)
        self.assertEqual(got.output, "m_vout = 1.65\n")
        self.assertEqual(got.host, "ip-10-0-0-7")
        for text in (job_id, "exit 1", "connection reset"):
            self.assertIn(text, got.detail)

    def test_nonzero_download_with_no_files_keeps_the_transport_reason(self):
        transport = _FakeTransport(
            ["done"], collect_rc=2, collect_stderr="AccessDenied: s3:GetObject"
        )
        got = self._backend(transport).run_deck(self.deck, self.rundir, 60, None)
        self.assertTrue(got.execution_failed)
        self.assertEqual(got.output, "")
        self.assertIn("AccessDenied", got.detail)
        self.assertIn("exit 2", got.detail)
        self.assertIn("no job outputs", got.detail)

    def test_successful_download_is_unchanged_even_with_a_nonzero_ngspice_exit(self):
        outputs = dict(self.COMPLETE, **{batch.RC_NAME: "1"})
        got = self._backend(_FakeTransport(["done"], outputs=outputs)).run_deck(
            self.deck, self.rundir, 60, None
        )
        self.assertFalse(got.execution_failed)
        self.assertEqual(got.returncode, 1)
        self.assertNotIn("collection", got.detail)

    def test_failed_state_and_collection_failure_are_both_reported(self):
        transport = _FakeTransport(
            ["failed"], outputs=self.COMPLETE, collect_rc=1,
            collect_stderr="download failed",
        )
        got = self._backend(transport).run_deck(self.deck, self.rundir, 60, None)
        self.assertTrue(got.execution_failed)
        self.assertIn("ended failed", got.detail)
        self.assertIn("output collection failed", got.detail)

    def test_timeout_stays_a_timeout_and_gains_the_collection_diagnostics(self):
        transport = _FakeTransport(
            ["timeout"], outputs={batch.RC_NAME: "-1"}, collect_rc=1,
            collect_stderr="boom",
        )
        got = self._backend(transport).run_deck(self.deck, self.rundir, 60, None)
        self.assertTrue(got.timed_out)
        self.assertIn("budget", got.detail)
        self.assertIn("output collection failed", got.detail)

    def test_partial_files_still_reach_the_rundir(self):
        outputs = dict(self.COMPLETE, **{"wave.dat": "0 1\n"})
        transport = _FakeTransport(["done"], outputs=outputs, collect_rc=1)
        self._backend(transport).run_deck(self.deck, self.rundir, 60, None)
        self.assertTrue((self.rundir / "wave.dat").is_file())


class _CeilingRefusingTransport(_FakeTransport):
    """Refuses the first ``refusals`` launches for want of a concurrency slot.

    The refusal text is the execution layer's own, copied verbatim from the
    submission that exposed this (#499).
    """

    REFUSAL = (
        "error: 9 instance(s) already running + 1 requested exceeds "
        "BATCH_MAX_CONCURRENT_INSTANCES=8"
    )

    def __init__(self, *args, refusals=0, refusal=None, **kwargs):
        super().__init__(*args, **kwargs)
        if refusal is not None:
            self.REFUSAL = refusal
        self.refusals = refusals
        self.launch_attempts = 0

    def __call__(self, argv, **kwargs):
        argv = list(argv)
        if argv[0] != "aws":
            self.launch_attempts += 1
            self.calls.append(argv)
            if self.launch_attempts <= self.refusals:
                return subprocess.CompletedProcess(argv, 1, "", self.REFUSAL)
            return subprocess.CompletedProcess(argv, 0, "", "")
        return super().__call__(argv, **kwargs)


class LaunchCeilingTests(SubmissionTests):
    """#499: the layer's fleet-wide instance ceiling must not abort a grid.

    The ceiling counts instances *other* campaigns launched, so no choice of
    ``-j`` keeps a submitter under it, and the refusal is transient by
    construction. Before this, one refusal out of twenty-four in-flight
    launches raised out of the backend and ended a 288-point run after 118
    points, leaving 170 never submitted.
    """

    def test_a_ceiling_refusal_is_waited_out_and_the_point_still_runs(self):
        transport = _CeilingRefusingTransport(
            ["done"], outputs={batch.LOG_NAME: "ok\n", batch.RC_NAME: "0"}, refusals=3
        )
        got = self._backend(transport).run_deck(self.deck, self.rundir, 60, None)
        self.assertEqual(got.returncode, 0)
        self.assertEqual(got.output, "ok\n")
        # Four launch calls: three refused, the fourth accepted. The retry is
        # a re-offer of the SAME job id, not a second job.
        self.assertEqual(transport.launch_attempts, 4)
        launches = transport.launched()
        self.assertEqual(len({a[a.index("--job") + 1] for a in launches}), 1)

    def test_a_refusal_that_is_not_the_ceiling_is_not_retried(self):
        """A permanent refusal must fail fast, not burn the retry budget.

        The subnet-resolution failure of #509 is the precedent: retrying it
        sixty times would have turned a clear, immediate error into twenty
        minutes of silence per point.
        """
        transport = _FakeTransport(["done"], outputs={batch.RC_NAME: "0"})

        def refuse(argv, **kwargs):
            argv = list(argv)
            if argv[0] != "aws":
                transport.calls.append(argv)
                return subprocess.CompletedProcess(
                    argv, 1, "", "error: only 0 subnet/AZ(s) resolved, floor is 3"
                )
            return transport(argv, **kwargs)

        backend = self._backend(refuse)
        with self.assertRaises(execution.BackendError) as caught:
            backend.run_deck(self.deck, self.rundir, 60, None)
        self.assertIn("subnet", str(caught.exception))
        self.assertEqual(len(transport.launched()), 1)

    def test_each_capacity_refusal_text_is_waited_out(self):
        for text in (
            _CeilingRefusingTransport.REFUSAL,
            "error: 4 vCPU requested, exceeds BATCH_MAX_VCPU=16",
            "error: no capacity in any of 3 pools",
        ):
            with self.subTest(text=text):
                transport = _CeilingRefusingTransport(
                    ["done"], outputs={batch.LOG_NAME: "ok\n", batch.RC_NAME: "0"},
                    refusals=2, refusal=text,
                )
                got = self._backend(transport).run_deck(self.deck, self.rundir, 60, None)
                self.assertEqual(got.returncode, 0)
                self.assertEqual(transport.launch_attempts, 3)

    def test_an_unending_capacity_refusal_gives_up_when_the_budget_expires(self):
        """Bounded by the time budget (fake clock), and names the budget."""
        transport = _CeilingRefusingTransport(
            ["done"], outputs={batch.RC_NAME: "0"}, refusals=10**6
        )
        backend = self._backend(transport)
        backend.poll_interval_s = 10
        backend.capacity_wait_s = 35
        now = [0.0]
        backend._clock = lambda: now[0]
        backend._sleep = lambda s: now.__setitem__(0, now[0] + s)
        with self.assertRaises(execution.BackendError) as caught:
            backend.run_deck(self.deck, self.rundir, 60, None)
        message = str(caught.exception)
        self.assertIn("capacity", message)
        self.assertIn("35s", message)
        self.assertIn("-j", message)
        # t=0,10,20,30 attempted; at t=30 the next poll (40) passes 35.
        self.assertEqual(transport.launch_attempts, 4)

    def test_a_budget_shorter_than_the_poll_interval_still_tries_once(self):
        transport = _CeilingRefusingTransport(
            ["done"], outputs={batch.RC_NAME: "0"}, refusals=10**6
        )
        backend = self._backend(transport)
        backend.capacity_wait_s = 1
        backend.poll_interval_s = 20
        backend._sleep = lambda s: self.fail("must not sleep past the budget")
        with self.assertRaises(execution.BackendError):
            backend.run_deck(self.deck, self.rundir, 60, None)
        self.assertEqual(transport.launch_attempts, 1)


# ===========================================================================
# 6a. Collecting jobs an earlier invocation launched (`--batch-ledger`)
# ===========================================================================

class _StoredJobs(_FakeTransport):
    """A store holding earlier jobs, with optional outputs for fresh launches."""

    def __init__(self):
        super().__init__([])
        self.stored: dict[str, dict] = {}

    def put(self, plan, *, state="done", log="m_vout = 1.65\n", pdk="rev1", **extra):
        inputs = {n: (Path(src).read_text() if src else None)
                  for n, src in plan.inputs.items()}
        inputs[plan.deck_name] = plan.deck
        if plan.init:
            inputs[batch.siminit.UPLOAD_NAME] = plan.init
        self.stored[plan.job_id] = {
            "job.json": json.dumps(plan.spec), "inputs": inputs,
            "status": {"state": state, "instance_id": "i-0abc",
                       "instance_type": "c7i.4xlarge", "elapsed_seconds": 1468},
            "outputs": {batch.LOG_NAME: log, batch.RC_NAME: "0",
                        batch.HOST_NAME: "ip-10-0-0-7\n",
                        batch.ENV_NAME: f"== pdk\nopen_pdks {pdk}\n", **extra},
        }

    def __call__(self, argv, **kwargs):
        argv = list(argv)
        self.calls.append(argv)
        ok = subprocess.CompletedProcess(argv, 0, "", "")
        if argv[0] != "aws":
            self.stored[argv[argv.index("--job") + 1]] = {
                "status": {"state": "done"}, "outputs": self.outputs,
            }
            return ok
        source, dest = argv[argv.index("cp") + 1 : argv.index("cp") + 3]
        if not source.startswith("s3://"):
            return ok  # an upload
        job_id, _, rest = source.split("/jobs/", 1)[1].partition("/")
        job = self.stored.get(job_id)
        if job is None:
            return subprocess.CompletedProcess(argv, 1, "", "NoSuchKey")
        if rest == "status.json":
            return subprocess.CompletedProcess(argv, 0, json.dumps(job["status"]), "")
        if rest == "job.json":
            Path(dest).write_text(job["job.json"])
            return ok
        Path(dest).mkdir(parents=True, exist_ok=True)
        for name, text in job[rest.strip("/")].items():
            (Path(dest) / name).write_text(text)
        return ok


class JobLedgerTests(SubmissionTests):
    """#499: a finished job is evidence after its submitter is gone, and only
    when it is proven to have run exactly this deck."""

    def setUp(self):
        super().setUp()
        self.fragment = self.root / "frag.sp"
        self.fragment.write_text("* fragment\n")
        self.deck.write_text(f'* deck\n.include "{self.fragment}"\n.end\n')
        self.ledger_path = self.root / "jobs.jsonl"
        self.store = _StoredJobs()

    def _ledgered(self, apply=False, pdk_version="rev1"):
        backend = self._backend(self.store, apply=apply)
        backend.ledger = batch.JobLedger(self.ledger_path)
        backend.pdk_version = pdk_version
        return backend

    def _store_job(self, timeout=60, **kwargs):
        plan = self._backend(self.store).plan_deck(self.deck, timeout)
        self.store.put(plan, **kwargs)
        batch.JobLedger(self.ledger_path).append(self.deck.stem, plan.job_id)
        return plan.job_id

    def _refused(self, **kwargs):
        backend = self._ledgered(**kwargs)
        got = backend.run_deck(self.deck, self.rundir, 60, None)
        self.assertTrue(got.execution_failed)
        self.assertEqual(backend.adopted, {})
        self.assertEqual(self.store.launched(), [])
        return got.detail

    def test_an_identical_finished_job_is_collected_and_nothing_is_launched(self):
        job_id = self._store_job(timeout=43200, **{"jit.dat": "0 1\n"})
        backend = self._ledgered()
        got = backend.run_deck(self.deck, self.rundir, 60, None)
        self.assertFalse(got.execution_failed)
        self.assertEqual(got.output, "m_vout = 1.65\n")
        self.assertEqual(got.host, "ip-10-0-0-7")
        # The deck's own run time, not how long the download took.
        self.assertEqual(got.seconds, 1468)
        self.assertEqual((self.rundir / "jit.dat").read_text(), "0 1\n")
        self.assertEqual(self.store.launched(), [])
        self.assertEqual(backend.adopted, {self.deck.stem: {
            "job_id": job_id, "instance_type": "c7i.4xlarge", "seconds": 1468.0,
            "pdk": "rev1"}})
        self.assertEqual(backend.describe()["adopted"], backend.adopted)
        self.assertNotIn("adopted", self._backend(self.store).describe())

    def test_a_job_given_different_bytes_is_refused_by_name(self):
        for change, expected in (
            (lambda job: job["inputs"].update({"frag.sp": "* edited\n"}), "frag.sp differs"),
            (lambda job: job["inputs"].update({self.deck.name: "* other\n"}), "differs"),
            (lambda job: job["inputs"].update({batch.siminit.UPLOAD_NAME: ""}), "differs"),
            (lambda job: job["inputs"].update({"extra.sp": ""}), "its inputs are"),
            (lambda job: job["inputs"].pop("frag.sp"), "its inputs are"),
            (lambda job: job.update({"job.json": '{"cmd": "true"}'}), "job.json"),
            (lambda job: job.update({"job.json": "{"}), "unreadable"),
        ):
            with self.subTest(expected=expected):
                self.ledger_path.unlink(missing_ok=True)
                job_id = self._store_job()
                change(self.store.stored[job_id])
                detail = self._refused()
                self.assertIn(job_id, detail)
                self.assertIn(expected, detail)

    def test_a_job_that_did_not_finish_or_ran_another_pdk_is_refused(self):
        self._store_job(state="failed")
        self.assertIn("ended failed", self._refused())
        self.ledger_path.unlink()
        self._store_job(pdk="rev0")
        self.assertIn("rev0", self._refused())
        # A host that cannot name its own revision has nothing to compare with.
        self.assertIn("a known revision", self._refused(pdk_version=""))

    def test_an_expired_or_unlisted_job_is_a_failed_point_when_only_collecting(self):
        self.assertIn("names none", self._refused())
        job_id = self._store_job()
        del self.store.stored[job_id]
        self.assertIn("NoSuchKey", self._refused())

    def test_an_older_failure_does_not_clear_a_newer_unresolved_job(self):
        self._store_job(state="failed")
        unknown = self._store_job()
        del self.store.stored[unknown]
        detail = self._refused(apply=True)
        self.assertIn(unknown, detail)
        self.assertIn("unresolved", detail)
        self.assertIn("ended failed", detail)

    def test_status_timeout_and_boot_gap_are_repolled_without_a_new_launch(self):
        job_id = self._store_job()
        backend = self._ledgered(apply=True)
        backend._status = mock.Mock(side_effect=[
            batch.StageTimeout("status", job_id, 1), {}, {"state": "running"},
            self.store.stored[job_id]["status"],
        ])
        got = backend.run_deck(self.deck, self.rundir, 60, None)
        self.assertEqual(self.store.launched(), [])
        self.assertEqual(got.output, "m_vout = 1.65\n")
        self.assertEqual(backend.adopted[self.deck.stem]["job_id"], job_id)

    def test_polling_deadline_leaves_an_unresolved_job_even_with_apply(self):
        job_id = self._store_job()
        for status in ({}, {"state": "running"}, None, ["bad status"]):
            with self.subTest(status=status):
                self.store.stored[job_id]["status"] = status
                backend = self._ledgered(apply=True)
                backend.provision_grace_s = 0.05
                backend.poll_interval_s = 0.01
                got = backend.run_deck(self.deck, self.rundir, 0, None)
                self.assertTrue(got.execution_failed)
                self.assertFalse(got.timed_out)  # no evidence of simulator timeout
                self.assertIn(job_id, got.detail)
                self.assertIn("unresolved", got.detail)
                self.assertEqual(self.store.launched(), [])
                self.assertEqual(backend.ledger.jobs_for(self.deck.stem), [job_id])
                self.assertEqual(backend.adopted, {})

    def _failed_download(self, job_id, name, apply):
        failures = []

        def transport(argv, **kwargs):
            result = self.store(argv, **kwargs)
            if any(arg.endswith(f"/{job_id}/{name}") for arg in argv):
                failures.append(argv)
                result.returncode = 1
                result.stderr = "download failed: s3://private/path to /local/dir"
            return result

        backend = self._ledgered(apply=apply)
        backend._run = transport
        run = backend.run_deck(self.deck, self.rundir, 60, None)
        self.assertTrue(run.execution_failed)
        self.assertEqual(self.store.launched(), [])
        self.assertEqual(len(failures), 3)
        self.assertFalse((self.rundir / "trace.csv").exists())
        return report._point_verdict(
            {"corner_id": self.deck.stem, "status": "failed", "message": run.detail}, {}
        )

    def test_unreadable_ledger_download_is_retried_and_stays_private(self):
        job_id = self._store_job(**{"trace.csv": "partial trace"})
        for name in ("job.json", "inputs/", "outputs/"):
            for apply in (False, True):
                with self.subTest(name=name, apply=apply):
                    verdict = self._failed_download(job_id, name, apply)
                    self.assertIn(job_id, verdict)
                    self.assertIn("exit 1", verdict)
                    self.assertNotIn("s3://", verdict)
                    self.assertNotIn("/local/", verdict)

    def test_failed_download_cannot_supply_a_trace_to_its_retry(self):
        job_id = self._store_job(**{"trace.csv": "partial trace"})
        backend = self._ledgered(apply=True)

        def transport(argv, **kwargs):
            result = self.store(argv, **kwargs)
            if (any(arg.endswith("/outputs/") for arg in argv)
                    and self.store.stored[job_id]["outputs"].pop("trace.csv", None)):
                raise subprocess.TimeoutExpired(argv, 1, stderr=b"s3://private")
            return result

        backend._run = transport
        got = backend.run_deck(self.deck, self.rundir, 60, None)
        self.assertEqual(got.output, "m_vout = 1.65\n")
        self.assertEqual(self.store.launched(), [])
        self.assertFalse((self.rundir / "trace.csv").exists())
        self.assertEqual(backend.adopted[self.deck.stem]["job_id"], job_id)

    def test_the_newest_usable_entry_wins(self):
        older = self._store_job(log="m_vout = 1\n")
        self._store_job(state="interrupted", **{"partial.dat": "interrupted"})
        self._store_job(pdk="other", **{"trace.csv": "wrong PDK"})
        backend = self._ledgered()
        self.assertEqual(backend.run_deck(self.deck, self.rundir, 60, None).output, "m_vout = 1\n")
        self.assertEqual(backend.adopted[self.deck.stem]["job_id"], older)
        self.assertFalse((self.rundir / "trace.csv").exists())
        self.assertFalse((self.rundir / "partial.dat").exists())
        # The producing job's private files remain available to job_provenance.py.
        outputs, = self.rundir.glob(".batch-*/outputs")
        self.assertEqual(outputs.parent.name, f".batch-{older}")
        self.assertEqual((outputs / batch.LOG_NAME).read_text(), "m_vout = 1\n")
        self.assertIn("open_pdks rev1", (outputs / batch.ENV_NAME).read_text())

    def test_missing_or_empty_log_does_not_mask_an_older_complete_job(self):
        older = self._store_job(log="older\n", **{"older.dat": "accepted"})
        self._store_job(log="")
        self._store_job(log=" \n")
        newer = self._store_job(**{"newer.dat": "reject"})
        del self.store.stored[newer]["outputs"][batch.LOG_NAME]
        for apply in (False, True):
            with self.subTest(apply=apply):
                backend = self._ledgered(apply=apply)
                got = backend.run_deck(self.deck, self.rundir, 60, None)
                self.assertEqual(got.output, "older\n")
                self.assertEqual(backend.adopted[self.deck.stem]["job_id"], older)
                self.assertEqual((self.rundir / "older.dat").read_text(), "accepted")
                self.assertFalse((self.rundir / "newer.dat").exists())
                self.assertEqual(self.store.launched(), [])

    def test_with_apply_a_refused_entry_is_resubmitted_and_the_new_job_recorded(self):
        failed = self._store_job(state="failed")
        stale = self._store_job(pdk="rev0", **{"trace.csv": "wrong PDK"})
        self.store.outputs = {batch.LOG_NAME: "ran\n", batch.RC_NAME: "0", "fresh.dat": "ok"}
        backend = self._ledgered(apply=True)
        self.assertEqual(backend.run_deck(self.deck, self.rundir, 60, None).output, "ran\n")
        self.assertFalse((self.rundir / "trace.csv").exists())
        self.assertEqual((self.rundir / "fresh.dat").read_text(), "ok")
        self.assertEqual(len(self.store.launched()), 1)
        new = backend.jobs[0].job_id
        self.assertEqual(
            batch.JobLedger(self.ledger_path).jobs_for(self.deck.stem), [new, stale, failed]
        )
        self.assertEqual(backend.adopted, {})

    def test_append_to_unterminated_ledger_can_be_reopened(self):
        self.ledger_path.write_text('{"run_id": "point", "job_id": "first"}')
        ledger = batch.JobLedger(self.ledger_path)
        ledger.append("point", "second")
        ledger.append("point", "third")
        self.assertEqual(
            batch.JobLedger(self.ledger_path).jobs_for("point"), ["third", "second", "first"]
        )

    def test_the_job_is_in_the_ledger_before_it_is_launched(self):
        """A launch that stalls may have submitted; its id must survive that."""
        seen = []

        def transport(argv, **kwargs):
            if argv[0] != "aws":
                seen.append(batch.JobLedger(self.ledger_path).jobs_for(self.deck.stem))
                raise subprocess.TimeoutExpired(argv, 1)
            return subprocess.CompletedProcess(argv, 0, "", "")

        backend = self._backend(transport)
        backend.ledger = batch.JobLedger(self.ledger_path)
        backend.run_deck(self.deck, self.rundir, 60, None)
        self.assertEqual(seen, [[backend.jobs[0].job_id]])

    def test_an_older_complete_job_wins_over_a_newer_one_without_the_trace(self):
        older = self._store_job(log="older\n", **{"trace.csv": "0 1\n"})
        newer = self._store_job(log="newer\n", **{"other.dat": "x"})
        newest = self._store_job(log="newest\n")
        for stored, want in ((3, older), (2, newest)):
            with self.subTest(want=want):
                if stored == 2:
                    self.store.stored[older]["status"]["state"] = "failed"
                    (self.rundir / "trace.csv").unlink()
                backend = self._ledgered(apply=True)
                backend.declare_outputs(self.deck.stem, ["trace.csv"])
                got = backend.run_deck(self.deck, self.rundir, 60, None)
                self.assertEqual(backend.adopted[self.deck.stem]["job_id"], want)
                self.assertFalse(got.execution_failed)
                self.assertEqual((self.rundir / "trace.csv").exists(), want == older)
                self.assertFalse((self.rundir / "other.dat").exists())
        self.assertNotIn(newer, backend.adopted[self.deck.stem].values())
        # The deck ran to completion without the file; running it again is not owed.
        self.assertEqual(self.store.launched(), [])

    def test_a_capacity_refusal_is_recorded_and_the_point_launches_later(self):
        full = _CeilingRefusingTransport([], refusals=10**6)
        backend = self._backend(full)
        backend.ledger = batch.JobLedger(self.ledger_path)
        backend.capacity_wait_s = 0
        backend.poll_interval_s = 1
        with self.assertRaises(execution.CapacityRefused):
            backend.run_deck(self.deck, self.rundir, 60, None)
        refused = backend.jobs[0].job_id
        self.assertTrue(batch.JobLedger(self.ledger_path).refused(refused))

        self.assertIn("names none", self._refused())  # collect-only: nothing to poll
        self.store.calls.clear()
        self.store.outputs = {batch.LOG_NAME: "ran\n", batch.RC_NAME: "0"}
        reopened = self._ledgered(apply=True)
        self.assertEqual(reopened.run_deck(self.deck, self.rundir, 60, None).output, "ran\n")
        self.assertEqual(len(self.store.launched()), 1)
        self.assertFalse(any(refused in arg for call in self.store.calls for arg in call))
        self.assertEqual(
            batch.JobLedger(self.ledger_path).jobs_for(self.deck.stem),
            [reopened.jobs[0].job_id],
        )

    def test_an_ambiguous_launch_is_not_recorded_as_refused(self):
        for failure in (
            subprocess.TimeoutExpired(["launch"], 1),
            subprocess.CompletedProcess([], 1, "", "error: connection reset"),
        ):
            with self.subTest(failure=failure):
                self.ledger_path.unlink(missing_ok=True)

                def transport(argv, **kwargs):
                    if argv[0] == "aws":
                        return subprocess.CompletedProcess(argv, 0, "", "")
                    if isinstance(failure, Exception):
                        raise failure
                    return failure

                backend = self._backend(transport)
                backend.ledger = batch.JobLedger(self.ledger_path)
                try:
                    backend.run_deck(self.deck, self.rundir, 60, None)
                except execution.BackendError:
                    pass
                self.assertEqual(
                    batch.JobLedger(self.ledger_path).jobs_for(self.deck.stem),
                    [backend.jobs[0].job_id],
                )

    def test_a_second_reader_collects_the_job_the_first_one_launched(self):
        first, second = self._ledgered(apply=True), self._ledgered(apply=True)
        self.store.outputs = {batch.LOG_NAME: "ran\n", batch.RC_NAME: "0"}
        first.run_deck(self.deck, self.rundir, 60, None)
        self.store.put(first.jobs[0], log="ran\n")
        got = second.run_deck(self.deck, self.root / "second", 60, None)
        self.assertEqual(got.output, "ran\n")
        self.assertEqual(len(self.store.launched()), 1)
        self.assertEqual(second.adopted[self.deck.stem]["job_id"], first.jobs[0].job_id)

    def _race(self, launch):
        """Two readers reach the upload together; ``launch`` serves the script."""
        together = threading.Barrier(2, timeout=10)
        uploads = []

        def transport(argv, **kwargs):
            if argv[0] != "aws":
                return launch(argv)
            if "cp" in argv and not argv[argv.index("cp") + 1].startswith("s3://"):
                uploads.append(argv)
                if len(uploads) <= 2:
                    together.wait()
            return self.store(argv, **kwargs)

        backends = [self._ledgered(apply=True) for _ in range(2)]
        results = [None, None]

        def go(i):
            backends[i]._run = transport
            backends[i].poll_interval_s = 0.01
            backends[i].capacity_wait_s = 0
            try:
                results[i] = backends[i].run_deck(
                    self.deck, self.root / f"run{i}", 60, None
                )
            except execution.CapacityRefused as exc:
                results[i] = exc

        threads = [threading.Thread(target=go, args=(i,)) for i in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
            self.assertFalse(thread.is_alive())
        return backends, results

    def test_overlapping_runs_launch_a_point_once(self):
        launches = []

        def launch(argv):
            job_id = argv[argv.index("--job") + 1]
            launches.append(job_id)
            plan = self._backend(self.store).plan_deck(self.deck, 60)
            plan.job_id = job_id
            self.store.put(plan, log="ran\n")
            return subprocess.CompletedProcess(argv, 0, "", "")

        backends, results = self._race(launch)
        self.assertEqual(len(launches), 1)
        self.assertEqual([r.output for r in results], ["ran\n", "ran\n"])
        self.assertEqual(sorted(len(b.jobs) for b in backends), [0, 1])
        self.assertEqual(sorted(len(b.adopted) for b in backends), [0, 1])
        self.assertEqual(
            batch.JobLedger(self.ledger_path).jobs_for(self.deck.stem), launches
        )

    def test_a_waiting_run_launches_once_the_others_launch_is_refused(self):
        launches = []

        def launch(argv):
            job_id = argv[argv.index("--job") + 1]
            launches.append(job_id)
            plan = self._backend(self.store).plan_deck(self.deck, 60)
            plan.job_id = job_id
            self.store.put(plan, log="ran\n")
            if len(launches) == 1:
                # Uploaded, so its inputs read back, but it never has a status.
                self.store.stored[job_id]["status"] = {}
                time.sleep(0.1)
                return subprocess.CompletedProcess(
                    argv, 1, "", _CeilingRefusingTransport.REFUSAL
                )
            return subprocess.CompletedProcess(argv, 0, "", "")

        _, results = self._race(launch)
        self.assertEqual(len(launches), 2)
        self.assertEqual(
            sorted(type(r).__name__ for r in results), ["CapacityRefused", "DeckRun"]
        )
        ledger = batch.JobLedger(self.ledger_path)
        self.assertEqual(ledger.jobs_for(self.deck.stem), [launches[1]])

    def test_a_malformed_ledger_is_refused_before_anything_runs(self):
        for line in ("nonsense", "[]", '{"run_id": "a"}', '{"run_id": "a", "job_id": "../b"}',
                     '{"run_id": "a", "job_id": null}', '{"run_id": "a", "job_id": 42}'):
            with self.subTest(line=line):
                self.ledger_path.write_text(line + "\n")
                with self.assertRaises(execution.BackendError) as caught:
                    batch.JobLedger(self.ledger_path)
                self.assertIn("line 1", str(caught.exception))

    def test_the_record_names_each_collected_job(self):
        lines = report._execution_ledger_lines({"ss_27c": {
            "job_id": "job-1", "instance_type": "", "seconds": 1468.0, "pdk": "rev1"}})
        text = "\n".join(lines)
        for part in ("1 deck(s)", "`rev1`", "`ss_27c`: job `job-1`, 1468 s", "not reported"):
            self.assertIn(part, text)
        self.assertEqual(report._execution_ledger_lines({}), [])


class ResumedPointTests(ManifestFixture):
    """#499: a point re-run in an interrupted attempt's directories is graded on
    the selected job's files, never on what that attempt left there."""

    def setUp(self):
        super().setUp()
        self.pdk = fake_pdk(self.root / "pdk")
        self.write({"raw_files": {"trace.csv": {"retain": True}, "wave.dat": {}}})
        self.tb = testbench.load(self.tb_dir)
        self.point, = corners.build_sweep_grid(
            corners.resolve_corners(["typical"]), [27.0], [3.3]
        )
        self.run_id = self.point.corner_id
        self.work, self.logs = self.root / "work", self.root / "logs"
        self.store = _StoredJobs()
        self.ledger_path = self.root / "jobs.jsonl"

    def _resume(self):
        """Leave a complete earlier attempt behind, then run the point again."""
        rundir = self.work / f"{self.run_id}.d"
        rundir.mkdir(parents=True, exist_ok=True)
        self.logs.mkdir(exist_ok=True)
        for path in (rundir / "trace.csv", rundir / "wave.dat",
                     self.logs / f"{self.run_id}-trace.csv"):
            path.write_text("stale")
        backend = batch.BatchBackend(
            pdk_variant_dir=self.pdk.path, pdk_variant=self.pdk.variant,
            config=_config(self.root), apply=True, runner=self.store, poll_interval_s=0,
            ledger=batch.JobLedger(self.ledger_path), pdk_version=self.pdk.version,
        )
        return backend, runner.run_point(
            self.tb, self.pdk, self.point, self.work, timeout_s=60,
            log_dir=self.logs, backend=backend,
        )

    def _assert_no_trace(self, result):
        self.assertEqual(result.measurements, {"vout": 1.65})
        self.assertEqual(sorted(result.raw_files_missing), ["trace.csv", "wave.dat"])
        self.assertFalse((self.logs / f"{self.run_id}-trace.csv").exists())

    def test_a_fresh_job_without_a_trace_has_no_trace(self):
        self.store.outputs = {batch.LOG_NAME: "m_vout = 1.65\n", batch.RC_NAME: "0"}
        backend, result = self._resume()
        self.assertEqual(len(self.store.launched()), 1)
        self.assertEqual(backend.adopted, {})
        self._assert_no_trace(result)

    def test_a_collected_job_without_a_trace_has_no_trace(self):
        self.test_a_fresh_job_without_a_trace_has_no_trace()
        backend, result = self._collect_stored()
        self.assertEqual(list(backend.adopted), [self.run_id])
        self._assert_no_trace(result)

    def test_the_manifests_raw_files_decide_which_job_is_complete(self):
        self.test_a_fresh_job_without_a_trace_has_no_trace()
        backend, result = self._collect_stored(**{"trace.csv": "new", "wave.dat": "new"})
        self.assertEqual(result.raw_files_missing, [])
        self.assertEqual(result.raw_files["trace.csv"].text(), "new")
        self.assertEqual((self.logs / f"{self.run_id}-trace.csv").read_text(), "new")

    def _collect_stored(self, **older_outputs):
        """Resume against a ledger whose newest job has a log and no trace."""
        self.ledger_path.unlink()
        self.store.calls.clear()
        deck = self.work / f"{self.run_id}.spice"
        ledger = batch.JobLedger(self.ledger_path)
        shaper = batch.BatchBackend(
            pdk_variant_dir=self.pdk.path, pdk_variant=self.pdk.variant,
            config=_config(self.root),
        )
        for outputs in ([older_outputs] if older_outputs else []) + [{}]:
            plan = shaper.plan_deck(deck, 60)
            self.store.put(plan, pdk=self.pdk.version, **outputs)
            ledger.append(self.run_id, plan.job_id)
        got = self._resume()
        self.assertEqual(self.store.launched(), [])
        return got

    def test_a_stale_file_that_cannot_be_removed_stops_the_point(self):
        with mock.patch.object(Path, "unlink", side_effect=PermissionError("read-only")):
            _, result = self._resume()
        self.assertEqual(result.status, "error")
        self.assertIn("read-only", result.message)
        self.assertEqual(result.raw_files, {})
        self.assertEqual(self.store.calls, [])


# ===========================================================================
# 6b. The default runner: the one seam an injected `runner=` cannot cover
# ===========================================================================

class _FinishedPopen:
    """The slice of a finished ``subprocess.Popen`` `_default_runner` drives."""

    def __init__(self, result: subprocess.CompletedProcess):
        self.result = result
        self.returncode = result.returncode
        self.pid = -1

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def communicate(self, timeout=None):
        return self.result.stdout, self.result.stderr


class _RecordingRun(_FakeTransport):
    """A `subprocess.Popen` stand-in that also records the keywords it got.

    ``__call__`` takes exactly ``Popen``'s positional/keyword shape and then
    binds the keywords against ``Popen``'s real signature, so a call site that
    hands `_default_runner` a keyword it already sets (``text``) or one
    ``Popen`` does not take at all (``capture_output``, ``check``) still
    raises ``TypeError`` here, as it would for real -- without a process.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.kwargs: list[dict] = []

    #: Taken before any test patches ``subprocess.Popen`` with an instance of
    #: this class -- looked up inside ``__call__`` it would be this stub's own.
    POPEN_SIGNATURE = inspect.signature(subprocess.Popen)

    def __call__(self, argv, **kwargs):
        self.POPEN_SIGNATURE.bind(argv, **kwargs)
        self.kwargs.append(dict(kwargs))
        return _FinishedPopen(super().__call__(argv, **kwargs))


class DefaultRunnerTests(unittest.TestCase):
    """Drive `batch._default_runner` itself, with `subprocess.Popen` patched.

    Every other test in this file injects its own ``runner=``, and such a stub
    absorbs any keyword a call site adds. The real submission path goes through
    ``batch._default_runner``, which already fixes output capture, text mode
    and exit-status handling -- so a call site that re-supplies one of them
    raises ``TypeError`` before ``aws`` or the provision script is ever
    reached (#512). Patching ``subprocess.Popen`` (which `_default_runner`
    drives directly so that it can kill a timed-out command's whole process
    group, #727) rather than the backend's runner keeps the collision
    reachable while still spawning no process.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.pdk_dir = self.root / "gf180mcuD"
        self.pdk_dir.mkdir()
        self.deck = self.root / "typical_27c_3.30v.spice"
        self.deck.write_text("* deck\n.end\n")
        self.rundir = self.root / "run"

    def _default_backend(self):
        return batch.BatchBackend(
            pdk_variant_dir=self.pdk_dir,
            pdk_variant="gf180mcuD",
            config=_config(self.root),
            apply=True,
            poll_interval_s=0,
        )

    def test_launch_composes_a_call_the_default_runner_accepts(self):
        """The regressed call site: `_launch` through the real default runner."""
        backend = self._default_backend()
        plan = backend.plan_deck(self.deck, 60)
        run = _RecordingRun(["done"])
        with mock.patch.object(batch.subprocess, "Popen", run):
            backend._launch(plan)
        self.assertEqual(len(run.launched()), 1)
        self.assertIn("--apply", run.launched()[0])

    def test_a_whole_submission_runs_through_the_default_runner(self):
        backend = self._default_backend()
        run = _RecordingRun(
            ["running", "done"],
            outputs={batch.LOG_NAME: "m_vout = 1.65\n", batch.RC_NAME: "0"},
        )
        with mock.patch.object(batch.subprocess, "Popen", run):
            got = backend.run_deck(self.deck, self.rundir, 60, None)
        self.assertEqual(got.returncode, 0)
        self.assertEqual(got.output, "m_vout = 1.65\n")
        self.assertEqual(len(run.launched()), 1)

    def test_the_runner_owned_keywords_are_supplied_exactly_once_each(self):
        """No call site may re-specify what `_default_runner` already sets."""
        backend = self._default_backend()
        run = _RecordingRun(["done"], outputs={batch.RC_NAME: "0"})
        with mock.patch.object(batch.subprocess, "Popen", run):
            backend.run_deck(self.deck, self.rundir, 60, None)
        self.assertTrue(run.kwargs)
        for seen in run.kwargs:
            self.assertEqual(seen.get("stdout"), subprocess.PIPE)
            self.assertEqual(seen.get("stderr"), subprocess.PIPE)
            self.assertEqual(seen.get("text"), True)
            self.assertEqual(seen.get("start_new_session"), True)
            self.assertNotIn("capture_output", seen)
            self.assertNotIn("check", seen)

    def test_a_duplicated_runner_keyword_is_still_a_type_error(self):
        """The #512 guard survives the move from `run` to `Popen`."""
        run = _RecordingRun(["done"])
        with mock.patch.object(batch.subprocess, "Popen", run):
            for keyword in ("text", "capture_output", "check"):
                with self.subTest(keyword=keyword), self.assertRaises(TypeError):
                    batch._default_runner(["aws", "s3", "ls"], **{keyword: True})
        self.assertEqual(run.calls, [])


# ===========================================================================
# 6b'. Transport stages are bounded, and a stalled one degrades one point (#727)
# ===========================================================================

def _stage_of(argv) -> str:
    """Which transport stage a batch backend command belongs to."""
    argv = list(argv)
    if argv[0] != "aws":
        return batch.STAGE_LAUNCH
    joined = " ".join(argv)
    if "status.json" in joined:
        return batch.STAGE_STATUS
    if "/outputs/" in joined:
        return batch.STAGE_COLLECT
    return batch.STAGE_UPLOAD


class _HangingTransport(_FakeTransport):
    """A `_FakeTransport` whose chosen stage(s) exceed their budget.

    A hang is injected the way the real runner reports one -- by raising
    ``subprocess.TimeoutExpired`` for the ``timeout`` the call site passed --
    so no test waits out a real budget. ``hang`` maps a stage to how many of
    its calls hang (``None`` = every one). ``only`` restricts the hang to
    commands whose argv mentions that substring (one job of a grid).
    ``before_hang`` runs first, e.g. to land a partial download.
    """

    def __init__(self, *args, hang=None, only="", partial_stderr="",
                 partial_stdout="", before_hang=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.hang = dict(hang or {})
        self.only = only
        self.partial_stderr = partial_stderr
        self.partial_stdout = partial_stdout
        self.before_hang = before_hang
        self.timeouts: list[tuple[str, float]] = []
        self._lock = threading.Lock()

    def _should_hang(self, stage, argv) -> bool:
        if self.only and self.only not in " ".join(argv):
            return False
        with self._lock:
            if stage not in self.hang:
                return False
            left = self.hang[stage]
            if left is None:
                return True
            if left <= 0:
                return False
            self.hang[stage] = left - 1
            return True

    def __call__(self, argv, **kwargs):
        argv = list(argv)
        stage = _stage_of(argv)
        timeout = kwargs.get("timeout")
        with self._lock:
            self.timeouts.append((stage, timeout))
        if self._should_hang(stage, argv):
            with self._lock:
                self.calls.append(argv)
            if self.before_hang is not None:
                self.before_hang(argv)
            # POSIX hands back partial output as bytes even in text mode.
            raise subprocess.TimeoutExpired(
                argv, timeout,
                output=self.partial_stdout.encode() or None,
                stderr=self.partial_stderr.encode() or None,
            )
        return super().__call__(argv, **kwargs)

    def stage_calls(self, stage) -> list[list[str]]:
        return [a for a in self.calls if _stage_of(a) == stage]


class TransportTimeoutTests(SubmissionTests):
    """#727: every transport command is bounded; a stall fails one point.

    The polling deadline cannot interrupt a command that never returns, and
    ``run_grid`` waits on every worker before a record is minted -- so before
    this, one stalled upload, launch, status read or download held back every
    sibling point's result indefinitely.
    """

    COMPLETE = {
        batch.LOG_NAME: "m_vout = 1.65\n",
        batch.RC_NAME: "0",
        batch.HOST_NAME: "ip-10-0-0-7\n",
    }

    def _backend(self, transport, apply=True, **budgets):
        backend = super()._backend(transport, apply)
        for name, value in budgets.items():
            setattr(backend, name, value)
        return backend

    # -- every call carries a budget ------------------------------------ #

    def test_every_transport_command_is_issued_with_its_stage_budget(self):
        transport = _HangingTransport(["running", "done"], outputs=self.COMPLETE)
        backend = self._backend(
            transport, transport_timeout_s=11, launch_timeout_s=22,
            collect_timeout_s=33,
        )
        got = backend.run_deck(self.deck, self.rundir, 60, None)
        self.assertEqual(got.returncode, 0)
        seen = {stage for stage, _ in transport.timeouts}
        self.assertEqual(
            seen,
            {batch.STAGE_UPLOAD, batch.STAGE_LAUNCH, batch.STAGE_STATUS,
             batch.STAGE_COLLECT},
        )
        expected = {
            batch.STAGE_UPLOAD: 11, batch.STAGE_LAUNCH: 22,
            batch.STAGE_COLLECT: 33,
        }
        for stage, timeout in transport.timeouts:
            self.assertIsNotNone(timeout, stage)
            if stage == batch.STAGE_STATUS:
                self.assertGreater(timeout, 0)
                self.assertLessEqual(timeout, 11)
            else:
                self.assertEqual(timeout, expected[stage], stage)

    def test_a_non_positive_budget_is_refused_at_construction(self):
        for name in ("transport_timeout_s", "launch_timeout_s", "collect_timeout_s"):
            for bad in (0, -1, None):
                with self.subTest(name=name, value=bad):
                    with self.assertRaises(execution.BackendError):
                        batch.BatchBackend(
                            pdk_variant_dir=self.pdk_dir, pdk_variant="gf180mcuD",
                            config=_config(self.root), apply=True,
                            runner=_FakeTransport(["done"]), **{name: bad},
                        )

    def test_the_defaults_are_bounded(self):
        backend = batch.BatchBackend(
            pdk_variant_dir=self.pdk_dir, pdk_variant="gf180mcuD",
            config=_config(self.root), runner=_FakeTransport(["done"]),
        )
        self.assertEqual(backend.transport_timeout_s, batch.DEFAULT_TRANSPORT_TIMEOUT_S)
        self.assertEqual(backend.launch_timeout_s, batch.DEFAULT_LAUNCH_TIMEOUT_S)
        self.assertEqual(backend.collect_timeout_s, batch.DEFAULT_COLLECT_TIMEOUT_S)

    # -- upload ----------------------------------------------------------- #

    def test_a_stalled_upload_fails_the_point_without_launching(self):
        transport = _HangingTransport(
            ["done"], hang={batch.STAGE_UPLOAD: None},
            partial_stderr="upload: inputs/deck.spice to s3://...",
        )
        backend = self._backend(transport, transport_timeout_s=7)
        with self.assertLogs(batch.__name__, level="DEBUG") as local:
            got = backend.run_deck(self.deck, self.rundir, 60, None)
        job_id = backend.jobs[0].job_id
        self.assertTrue(got.execution_failed)
        self.assertFalse(got.timed_out)
        self.assertEqual(got.output, "")
        for text in (job_id, "upload stage timed out after 7s", "not launched"):
            self.assertIn(text, got.detail)
        self.assertNotIn("inputs/deck.spice", got.detail)
        self.assertNotIn("s3://", got.detail)
        self.assertIn("upload: inputs/deck.spice", "\n".join(local.output))
        self.assertEqual(transport.launched(), [])

    # -- launch ----------------------------------------------------------- #

    def test_a_stalled_launch_fails_the_point_and_is_never_relaunched(self):
        """It may already have submitted a job; a retry could pay twice."""
        transport = _HangingTransport(
            ["done"], outputs=self.COMPLETE, hang={batch.STAGE_LAUNCH: None},
            partial_stdout="requesting spot instance ...",
        )
        backend = self._backend(transport, launch_timeout_s=9)
        got = backend.run_deck(self.deck, self.rundir, 60, None)
        job_id = backend.jobs[0].job_id
        self.assertTrue(got.execution_failed)
        self.assertFalse(got.timed_out)
        for text in (job_id, "launch stage timed out after 9s", "not relaunched"):
            self.assertIn(text, got.detail)
        self.assertNotIn("requesting spot instance", got.detail)
        self.assertEqual(len(transport.launched()), 1)
        # Nothing after the launch ran: no polling, no collection.
        self.assertEqual(transport.stage_calls(batch.STAGE_STATUS), [])
        self.assertEqual(transport.stage_calls(batch.STAGE_COLLECT), [])

    def test_a_launch_that_stalls_while_waiting_out_the_ceiling_stops_retrying(self):
        class _RefuseThenHang(_CeilingRefusingTransport):
            def __call__(self, argv, **kwargs):
                argv = list(argv)
                if argv[0] != "aws" and self.launch_attempts == self.refusals:
                    self.launch_attempts += 1
                    self.calls.append(argv)
                    raise subprocess.TimeoutExpired(argv, kwargs.get("timeout"))
                return super().__call__(argv, **kwargs)

        transport = _RefuseThenHang(["done"], outputs=self.COMPLETE, refusals=2)
        got = self._backend(transport).run_deck(self.deck, self.rundir, 60, None)
        self.assertTrue(got.execution_failed)
        self.assertIn("launch stage timed out", got.detail)
        # Two refusals re-offered, the third attempt stalled, no fourth.
        self.assertEqual(transport.launch_attempts, 3)

    # -- status ----------------------------------------------------------- #

    def test_status_reads_that_always_stall_end_at_the_polling_deadline(self):
        transport = _HangingTransport(["running"], hang={batch.STAGE_STATUS: None})
        backend = self._backend(transport, transport_timeout_s=3600)
        backend.provision_grace_s = 0.3
        backend.poll_interval_s = 0.05
        t0 = time.monotonic()
        got = backend.run_deck(self.deck, self.rundir, 0, None)
        elapsed = time.monotonic() - t0
        self.assertLess(elapsed, 5.0)
        self.assertTrue(got.timed_out)
        self.assertIn(backend.jobs[0].job_id, got.detail)
        self.assertIn("status read(s) timed out", got.detail)
        self.assertIn("status stage timed out", got.detail)
        # Each read's budget is clamped to what is left of the polling budget,
        # never the 3600 s per-command default.
        status_budgets = [t for s, t in transport.timeouts if s == batch.STAGE_STATUS]
        self.assertTrue(status_budgets)
        self.assertTrue(all(0 < t <= 0.3 for t in status_budgets), status_budgets)
        self.assertEqual(transport.stage_calls(batch.STAGE_COLLECT), [])

    def test_one_stalled_status_read_is_re_polled_not_fatal(self):
        transport = _HangingTransport(
            ["done"], outputs=self.COMPLETE, hang={batch.STAGE_STATUS: 2}
        )
        got = self._backend(transport).run_deck(self.deck, self.rundir, 60, None)
        self.assertEqual(got.returncode, 0)
        self.assertFalse(got.execution_failed)
        self.assertFalse(got.timed_out)
        self.assertEqual(got.output, "m_vout = 1.65\n")
        self.assertEqual(len(transport.stage_calls(batch.STAGE_STATUS)), 3)

    def test_the_poll_sleep_never_overruns_the_polling_deadline(self):
        transport = _HangingTransport(["running"] * 1000)
        backend = self._backend(transport)
        backend.poll_interval_s = 3600
        backend.provision_grace_s = 0.2
        sleeps: list[float] = []
        real_sleep = batch.time.sleep

        def _sleep(seconds):
            sleeps.append(seconds)
            real_sleep(seconds)

        with mock.patch.object(batch.time, "sleep", _sleep):
            got = backend.run_deck(self.deck, self.rundir, 0, None)
        self.assertTrue(got.timed_out)
        self.assertTrue(sleeps)
        self.assertTrue(all(s <= 0.2 for s in sleeps), sleeps)

    # -- collect ---------------------------------------------------------- #

    def _partial_download(self, argv):
        """What a download stopped part-way leaves: the log, and one waveform."""
        dest = Path(argv[argv.index("cp") + 2])
        dest.mkdir(parents=True, exist_ok=True)
        (dest / batch.LOG_NAME).write_text("m_vout = 1.65\n")
        (dest / "wave.dat").write_text("0 1\n")

    def test_a_stalled_download_keeps_what_arrived_but_fails_the_point(self):
        transport = _HangingTransport(
            ["done"], hang={batch.STAGE_COLLECT: None},
            before_hang=self._partial_download,
            partial_stderr="download: outputs/wave.dat",
        )
        backend = self._backend(transport, collect_timeout_s=13)
        got = backend.run_deck(self.deck, self.rundir, 60, None)
        job_id = backend.jobs[0].job_id
        self.assertTrue(got.execution_failed)
        self.assertFalse(got.timed_out)
        # The partial evidence is read and published, not discarded.
        self.assertEqual(got.output, "m_vout = 1.65\n")
        self.assertEqual((self.rundir / "wave.dat").read_text(), "0 1\n")
        for text in (job_id, "output collection failed", "collect stage timed out after 13s"):
            self.assertIn(text, got.detail)
        self.assertNotIn("download: outputs/wave.dat", got.detail)

    def test_a_stalled_download_after_a_layer_timeout_stays_a_timeout(self):
        transport = _HangingTransport(
            ["timeout"], hang={batch.STAGE_COLLECT: None},
            before_hang=self._partial_download,
        )
        got = self._backend(transport).run_deck(self.deck, self.rundir, 60, None)
        self.assertTrue(got.timed_out)
        self.assertIn("budget", got.detail)
        self.assertIn("collect stage timed out", got.detail)


class TransportTimeoutGridTests(ManifestFixture):
    """#727 at the harness level: one stalled job, the rest of the grid stands."""

    def setUp(self):
        super().setUp()
        self.pdk = fake_pdk(self.root / "pdk")
        self.write({
            "measure": {"vout": "v(out)"}, "analyses": ["tran 1n 10n"],
            "raw_files": {"jit.dat": {"retain": True}},
        })
        self.tb = testbench.load(self.tb_dir)
        self.points = corners.build_sweep_grid(
            corners.resolve_corners(["typical"]), [-40.0, 27.0, 125.0], [3.3]
        )

    def _grid(self, stage, before_hang=None):
        outputs = {
            batch.LOG_NAME: "m_vout = 1.65\n", batch.RC_NAME: "0",
            batch.HOST_NAME: "ip-10-0-0-7\n", "jit.dat": "0 1\n",
        }
        transport = _HangingTransport(
            ["done"] * 10, outputs=outputs, hang={stage: None},
            only="_27c_", before_hang=before_hang,
        )
        backend = batch.BatchBackend(
            pdk_variant_dir=self.pdk.path, pdk_variant=self.pdk.variant,
            config=_config(self.root), apply=True, runner=transport,
            poll_interval_s=0,
        )
        log_dir = self.root / "corners" / "rec-727"
        results = runner.run_grid(
            self.tb, self.pdk, self.points, self.root / "work", jobs=3,
            backend=backend, log_dir=log_dir,
        )
        return results, backend, transport

    def test_each_stalled_stage_fails_one_point_and_the_siblings_stand(self):
        for stage in (batch.STAGE_UPLOAD, batch.STAGE_LAUNCH, batch.STAGE_COLLECT):
            with self.subTest(stage=stage):
                results, backend, _ = self._grid(stage)
                self.assertEqual(len(results), 3)
                by_id = {r.point.corner_id: r for r in results}
                stalled = next(c for c in by_id if "_27c_" in c)
                self.assertNotEqual(by_id[stalled].status, "ok")
                self.assertIn(f"{stage} stage timed out", by_id[stalled].message)
                job = next(p.job_id for p in backend.jobs if "_27c_" in p.job_id)
                self.assertIn(job, by_id[stalled].message)
                for corner_id, result in by_id.items():
                    if corner_id != stalled:
                        self.assertEqual(result.status, "ok", corner_id)
                        self.assertEqual(result.measurements["vout"], 1.65)

                record = report.build_record(
                    tb=self.tb, pdk=self.pdk, points=self.points, results=results,
                    ngspice="ngspice-46", repo_root=self.root, record_id="rid",
                    started_utc="2026-01-01T00:00:00+00:00", wall_seconds=1.0,
                    execution={"jobs": 3, "omp": {}, **backend.describe()},
                )
                # An honest record: complete (not an aborted grid), but not a pass.
                self.assertFalse(record["partial"])
                self.assertEqual(record["status"], "error")
                self.assertEqual(record["grid"]["points_ok"], 2)

    def test_a_stalled_download_keeps_its_retained_raw_file_but_cannot_pass(self):
        def partial(argv):
            dest = Path(argv[argv.index("cp") + 2])
            dest.mkdir(parents=True, exist_ok=True)
            (dest / batch.LOG_NAME).write_text("m_vout = 1.65\n")
            (dest / "jit.dat").write_text("0 1\n")

        results, _, _ = self._grid(batch.STAGE_COLLECT, before_hang=partial)
        stalled = next(r for r in results if "_27c_" in r.point.corner_id)
        self.assertEqual(stalled.status, "failed")
        self.assertEqual(stalled.measurements["vout"], 1.65)
        self.assertTrue(stalled.raw_files["jit.dat"].exists())

    def test_a_stalled_status_read_on_every_poll_times_out_one_point(self):
        results, backend, _ = self._grid_with_status_hang()
        by_id = {r.point.corner_id: r for r in results}
        stalled = next(c for c in by_id if "_27c_" in c)
        self.assertEqual(by_id[stalled].status, "error")
        self.assertIn("status stage timed out", by_id[stalled].message)
        self.assertEqual(
            sorted(r.status for c, r in by_id.items() if c != stalled), ["ok", "ok"]
        )

    def _grid_with_status_hang(self):
        outputs = {batch.LOG_NAME: "m_vout = 1.65\n", batch.RC_NAME: "0",
                   "jit.dat": "0 1\n"}
        transport = _HangingTransport(
            ["done"] * 10, outputs=outputs, hang={batch.STAGE_STATUS: None},
            only="_27c_",
        )
        backend = batch.BatchBackend(
            pdk_variant_dir=self.pdk.path, pdk_variant=self.pdk.variant,
            config=_config(self.root), apply=True, runner=transport,
            poll_interval_s=0.05, provision_grace_s=0.3,
        )
        results = runner.run_grid(
            self.tb, self.pdk, self.points, self.root / "work", jobs=3,
            timeout_s=0, backend=backend,
        )
        return results, backend, transport


    def test_an_exhausted_capacity_wait_fails_one_point_and_the_siblings_stand(self):
        """#499: a full fleet costs the refused point, not the measured ones."""
        inner = _FakeTransport([], outputs={
            batch.LOG_NAME: "m_vout = 1.65\n", batch.RC_NAME: "0", "jit.dat": "0 1\n"})

        def transport(argv, **kwargs):
            if argv[0] != "aws" and "_27c_" in " ".join(argv):
                return subprocess.CompletedProcess(
                    argv, 75, "", _CeilingRefusingTransport.REFUSAL)
            return inner(argv, **kwargs)

        backend = batch.BatchBackend(
            pdk_variant_dir=self.pdk.path, pdk_variant=self.pdk.variant,
            config=_config(self.root), apply=True, runner=transport,
            poll_interval_s=1, capacity_wait_s=0,
        )
        results = runner.run_grid(
            self.tb, self.pdk, self.points, self.root / "work", jobs=1, backend=backend)
        self.assertEqual([r.status for r in results], ["ok", "failed", "ok"])
        self.assertIn("want of capacity", results[1].message)


class TransportTimeoutCliTests(unittest.TestCase):
    """The three budgets are configurable from `sim/run_corners.py` (#727)."""

    ENV = {
        "SIM_BATCH_PROVISION_SCRIPT": "/opt/layer/provision.sh",
        "SIM_BATCH_JOB_BUCKET": "bucket",
        "SIM_BATCH_REGION": "us-east-1",
    }

    def _backend(self, *flags):
        from harness import cli

        args = cli.build_parser().parse_args(["some-experiment", "--backend", "batch", *flags])
        pdk = mock.Mock(path=Path("/pdk/gf180mcuD"), variant="gf180mcuD")
        with mock.patch.dict("os.environ", self.ENV, clear=True):
            return cli.build_backend(args, pdk)

    def test_flags_reach_the_backend(self):
        backend = self._backend(
            "--batch-transport-timeout", "45", "--batch-launch-timeout", "90",
            "--batch-collect-timeout", "120",
        )
        self.assertEqual(
            (backend.transport_timeout_s, backend.launch_timeout_s,
             backend.collect_timeout_s),
            (45, 90, 120),
        )

    def test_defaults_are_the_modules_defaults(self):
        backend = self._backend()
        self.assertEqual(backend.transport_timeout_s, batch.DEFAULT_TRANSPORT_TIMEOUT_S)
        self.assertEqual(backend.launch_timeout_s, batch.DEFAULT_LAUNCH_TIMEOUT_S)
        self.assertEqual(backend.collect_timeout_s, batch.DEFAULT_COLLECT_TIMEOUT_S)

    def test_ledger_requires_batch_before_any_environment_or_grid_work(self):
        from harness import cli

        with mock.patch.object(cli, "_resolve_tb_path") as resolve, \
                mock.patch("sys.stderr", new_callable=io.StringIO) as stderr:
            result = cli.main(["some-experiment", "--batch-ledger", "jobs.jsonl"])
        self.assertEqual(result, cli.EXIT_ENVIRONMENT)
        resolve.assert_not_called()
        self.assertIn("--batch-ledger requires --backend batch", stderr.getvalue())


@unittest.skipUnless(hasattr(os, "killpg"), "process groups are POSIX-only")
class DefaultRunnerTimeoutTests(unittest.TestCase):
    """`_default_runner`'s budget against a real (local, network-free) process.

    The one test in this file that spawns anything: the current Python
    interpreter, running a few lines that sleep. It is here because the
    property under test -- that a budget kills the command's *descendants*,
    not just its direct child -- is a property of real process groups that no
    stub can show. Nothing touches ``aws``, a provision script or a network.
    """

    #: A "launch script" that starts a long-lived child sharing its stdout,
    #: reports that child's pid, and then stalls itself.
    SCRIPT = (
        "import subprocess, sys, time\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        "print(child.pid, flush=True)\n"
        "print('stalling', file=sys.stderr, flush=True)\n"
        "time.sleep(60)\n"
    )

    def test_a_stalled_command_and_its_children_are_killed_within_budget(self):
        started = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired) as caught:
            batch._default_runner([sys.executable, "-c", self.SCRIPT], timeout=1.0)
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 1.0 + batch._REAP_GRACE_S + 2.0)
        exc = caught.exception
        self.assertEqual(exc.timeout, 1.0)
        self.assertIn("stalling", batch._text(exc.stderr))
        grandchild = int(batch._text(exc.stdout).split()[0])
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            try:
                os.kill(grandchild, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:  # pragma: no cover - the failure being guarded against
            os.kill(grandchild, signal.SIGKILL)
            self.fail("the stalled command's child outlived its budget")

    def test_a_command_inside_its_budget_is_unchanged(self):
        got = batch._default_runner(
            [sys.executable, "-c", "import sys; print('out'); "
             "print('err', file=sys.stderr); sys.exit(3)"],
            timeout=30,
        )
        self.assertEqual(got.returncode, 3)
        self.assertEqual(got.stdout, "out\n")
        self.assertEqual(got.stderr, "err\n")


# ===========================================================================
# 6c. Two points, one rundir: a collected log/rc/host belongs to ONE job
# ===========================================================================

class _ConcurrentCollectTransport:
    """Transport that makes two overlapping collects interleave on purpose.

    ``run_grid`` runs points concurrently (``ThreadPoolExecutor``, at the CLI's
    own default ``-j``), and a testbench that declares no ``raw_files`` gives
    every point of the grid the *same* ``rundir``. The job contract's output
    names are fixed (``ngspice.log``/``ngspice.rc``/``ngspice.host``), so the
    download-then-read sequence in :meth:`batch.BatchBackend.run_deck` is only
    safe if each job's download lands somewhere no other job writes.

    This stub forces the worst ordering rather than hoping for it: every
    ``outputs/`` download writes *that job's own* marked content and then waits
    on a barrier, so **neither** point may read its collected files until
    **both** have downloaded. Any implementation that reads the three fixed
    names out of the shared ``rundir`` therefore serves both points whichever
    job wrote last -- misattributing one point's log, exit code and host.
    """

    def __init__(self, parties: int, timeout: float = 30.0):
        self.barrier = threading.Barrier(parties, timeout=timeout)
        #: Extra files a *deck* wrote (``wrdata`` output), which the harness
        #: reads back from the rundir via ``runner.capture_raw_files``.
        self.extra_outputs: dict[str, str] = {}
        #: The job command copies every file in its work directory to
        #: ``$EDA_OUTPUT_DIR``, so a job's own *inputs* -- the relocated deck,
        #: with the instance's PDK path substituted in -- come back too.
        self.echo_inputs = False
        #: Prepended to the log so a point can be made to measure cleanly.
        self.log_prefix = ""
        self.collected: list[str] = []
        #: ``{job id: the local staging directory it was uploaded from}``.
        self.staged: dict[str, Path] = {}

    @staticmethod
    def job_id_of(uri: str) -> str:
        """``s3://bucket/jobs/<job-id>/outputs/`` -> ``<job-id>``."""
        return uri.rstrip("/").rsplit("/", 2)[-2]

    def inputs_of(self, job_id: str) -> list[str]:
        """What this job's upload staged under ``inputs/``."""
        staging = self.staged.get(job_id)
        if staging is None:
            return []
        return sorted(p.name for p in (staging / "inputs").iterdir() if p.is_file())

    @staticmethod
    def rc_for(job_id: str) -> str:
        """A distinct exit code per point, so a swap cannot hide."""
        return "3" if "pointa" in job_id else "4"

    def __call__(self, argv, **kwargs):
        argv = list(argv)
        if argv[0] != "aws":
            return subprocess.CompletedProcess(argv, 0, "", "")
        if "status.json" in " ".join(argv):
            body = json.dumps({"state": "done", "instance_id": "i-unattributed"})
            return subprocess.CompletedProcess(argv, 0, body, "")
        if "cp" in argv:
            index = argv.index("cp")
            source, dest = argv[index + 1], argv[index + 2]
            if not source.startswith("s3://") and dest.startswith("s3://"):
                # Upload: remember where this job's inputs were staged.
                self.staged[dest.rstrip("/").rsplit("/", 1)[-1]] = Path(source)
            if source.endswith("/outputs/"):
                job_id = self.job_id_of(source)
                out = Path(dest)
                out.mkdir(parents=True, exist_ok=True)
                (out / batch.LOG_NAME).write_text(
                    f"{self.log_prefix}* log for {job_id}\n"
                )
                (out / batch.RC_NAME).write_text(self.rc_for(job_id))
                (out / batch.HOST_NAME).write_text(f"host-{job_id}\n")
                for name, text in self.extra_outputs.items():
                    (out / name).write_text(f"{text} {job_id}\n")
                if self.echo_inputs:
                    for name in self.inputs_of(job_id):
                        (out / name).write_text("* as the instance ran it\n")
                self.collected.append(job_id)
                self.barrier.wait()
        return subprocess.CompletedProcess(argv, 0, "", "")


class ConcurrentRundirTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.pdk_dir = self.root / "gf180mcuD"
        self.pdk_dir.mkdir()
        # The shared scratch directory `_run_phase` hands every point of a
        # grid whose manifest declares no `raw_files`.
        self.rundir = self.root / "work"
        self.decks = []
        for stem in ("pointa", "pointb"):
            deck = self.root / f"{stem}.spice"
            deck.write_text("* deck\n.end\n")
            self.decks.append(deck)

    def _backend(self, transport):
        return batch.BatchBackend(
            pdk_variant_dir=self.pdk_dir,
            pdk_variant="gf180mcuD",
            config=_config(self.root),
            apply=True,
            runner=transport,
            poll_interval_s=0,
        )

    def test_two_points_sharing_a_rundir_each_read_their_own_log_rc_and_host(self):
        transport = _ConcurrentCollectTransport(len(self.decks))
        backend = self._backend(transport)
        results: dict[str, execution.DeckRun] = {}
        failures: list[BaseException] = []

        def _point(deck: Path) -> None:
            try:
                results[deck.stem] = backend.run_deck(deck, self.rundir, 60, None)
            except BaseException as exc:  # noqa: BLE001 - reported below
                failures.append(exc)

        threads = [threading.Thread(target=_point, args=(d,)) for d in self.decks]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        self.assertEqual([repr(f) for f in failures], [])
        self.assertEqual(sorted(results), ["pointa", "pointb"])
        self.assertEqual(len(transport.collected), 2)

        for stem, got in results.items():
            job_id = got.detail.split()[-1]
            self.assertIn(stem, job_id, "the detail must name this point's own job")
            self.assertEqual(got.output, f"* log for {job_id}\n")
            self.assertEqual(got.host, f"host-{job_id}")
            self.assertEqual(got.returncode, int(transport.rc_for(job_id)))
        self.assertNotEqual(results["pointa"].host, results["pointb"].host)

    def test_a_decks_own_outputs_still_reach_the_rundir_the_harness_reads(self):
        """`runner.capture_raw_files` reads the rundir, so collect must fill it."""
        transport = _ConcurrentCollectTransport(1)
        transport.extra_outputs = {"jit.dat": "* raw from"}
        backend = self._backend(transport)
        got = backend.run_deck(self.decks[0], self.rundir, 60, None)
        job_id = got.detail.split()[-1]

        raw = self.rundir / "jit.dat"
        self.assertTrue(raw.is_file(), "the deck's own output must land in rundir")
        self.assertIn(job_id, raw.read_text())
        # ...while the three harness-internal names stay job-scoped, where a
        # second point running into the same rundir cannot overwrite them.
        collected = self.rundir / f".batch-{job_id}" / "outputs"
        self.assertEqual((collected / batch.LOG_NAME).read_text(), got.output)
        self.assertEqual((collected / batch.HOST_NAME).read_text().strip(), got.host)

    def test_the_composed_deck_the_record_names_is_never_overwritten(self):
        """A job returns its own inputs too -- and one of them is the deck.

        The job command copies everything in its work directory into
        ``$EDA_OUTPUT_DIR``, so a collect brings back the *relocated* deck with
        the job instance's own PDK path substituted into it. The rundir a
        testbench without ``raw_files`` gets is the workdir the harness wrote
        ``<run-id>.spice`` into -- the very file the record's ``deck`` field
        names as the reproduction input -- so an input that came back must not
        be published over it.
        """
        transport = _ConcurrentCollectTransport(1)
        transport.echo_inputs = True
        deck = self.rundir / "typical_27c_3.30v.spice"
        self.rundir.mkdir(parents=True, exist_ok=True)
        composed = "* composed on THIS host\n.end\n"
        deck.write_text(composed)
        backend = self._backend(transport)
        got = backend.run_deck(deck, self.rundir, 60, None)

        job_id = got.detail.split()[-1]
        self.assertEqual(transport.inputs_of(job_id), ["harness.spiceinit", deck.name])
        self.assertEqual(deck.read_text(), composed)
        self.assertFalse((self.rundir / ".spiceinit").exists())


# ===========================================================================
# 7. The harness end of the seam: per-point attribution reaches the record
# ===========================================================================

class _ScriptedBackend:
    """A backend whose per-deck outcome (including host) is dictated per call."""

    name = "batch"

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)

    def describe(self) -> dict:
        return {"backend": self.name, "region": "us-east-1"}

    def run_deck(self, deck_path, rundir, timeout_s, env=None):
        return self.outcomes.pop(0)


class BackendAttributionTests(ManifestFixture):
    def setUp(self):
        super().setUp()
        self.pdk = fake_pdk(self.root / "pdk")
        self.write({"measure": {"vout": "v(out)"}, "analyses": ["tran 1n 10n"]})
        self.tb = testbench.load(self.tb_dir)
        self.points = corners.build_sweep_grid(
            corners.resolve_corners(["typical"]), [27.0], [3.3]
        )

    def test_the_backends_host_lands_on_the_point_and_in_the_record(self):
        backend = _ScriptedBackend(
            [execution.DeckRun(output="m_vout = 1.65\n", returncode=0, seconds=1.0,
                               host="i-0feedface")]
        )
        results = runner.run_grid(
            self.tb, self.pdk, self.points, self.root / "work", backend=backend
        )
        self.assertEqual(results[0].host, "i-0feedface")
        self.assertEqual(results[0].as_dict()["host"], "i-0feedface")

        record = report.build_record(
            tb=self.tb, pdk=self.pdk, points=self.points, results=results,
            ngspice="ngspice-46", repo_root=self.root, record_id="rid",
            started_utc="2026-01-01T00:00:00+00:00", wall_seconds=1.0,
            execution={"jobs": 4, "omp": {}, **backend.describe()},
        )
        self.assertEqual(
            record["environment"]["execution"]["hosts"], {"i-0feedface": 1}
        )

    def test_an_unattributed_point_is_never_credited_to_the_recording_host(self):
        backend = _ScriptedBackend(
            [execution.DeckRun(output="m_vout = 1.65\n", returncode=0, seconds=1.0)]
        )
        results = runner.run_grid(
            self.tb, self.pdk, self.points, self.root / "work", backend=backend
        )
        self.assertEqual(results[0].host, "")
        self.assertNotIn("host", results[0].as_dict())

    def test_an_off_host_backend_is_not_given_a_local_openmp_pin(self):
        seen = {}

        class _Recording(_ScriptedBackend):
            def run_deck(self, deck_path, rundir, timeout_s, env=None):
                seen["env"] = env
                return super().run_deck(deck_path, rundir, timeout_s, env)

        backend = _Recording(
            [execution.DeckRun(output="m_vout = 1.0\n", returncode=0, seconds=0.1,
                               host="h")]
        )
        with mock.patch.object(
            runner, "omp_env_overrides", return_value={"OMP_NUM_THREADS": "4"}
        ):
            runner.run_grid(
                self.tb, self.pdk, self.points, self.root / "work", jobs=4,
                backend=backend,
            )
        self.assertIsNone(seen["env"])


class ExecutionFailureTests(ManifestFixture):
    """A terminal backend failure is a failure even with complete measurements (#702)."""

    def setUp(self):
        super().setUp()
        self.pdk = fake_pdk(self.root / "pdk")
        self.points = corners.build_sweep_grid(
            corners.resolve_corners(["typical"]), [27.0], [3.3]
        )

    def _single(self, manifest=None):
        body = {"measure": {"vout": "v(out)"}, "analyses": ["tran 1n 10n"]}
        body.update(manifest or {})
        self.write(body)
        return testbench.load(self.tb_dir)

    def _run(self, tb, outcomes):
        backend = _ScriptedBackend(outcomes)
        results = runner.run_grid(
            tb, self.pdk, self.points, self.root / "work", backend=backend
        )
        return results[0], backend

    def test_failed_with_complete_measurements_fails_and_keeps_them(self):
        tb = self._single()
        got, _ = self._run(tb, [execution.DeckRun(
            output="m_vout = 1.65\n", returncode=1, seconds=1.0,
            execution_failed=True, detail="job j1 ended failed: spot reclaimed")])
        self.assertEqual(got.status, "failed")
        self.assertEqual(got.measurements["vout"], 1.65)
        self.assertEqual(got.missing, [])
        self.assertTrue(got.message.startswith("job j1 ended failed"))

    def test_interrupted_with_complete_measurements_fails(self):
        tb = self._single()
        got, _ = self._run(tb, [execution.DeckRun(
            output="m_vout = 1.65\n", returncode=1, seconds=1.0,
            execution_failed=True, detail="job j2 ended interrupted")])
        self.assertEqual(got.status, "failed")
        self.assertIn("interrupted", got.message)

    def test_failed_with_missing_measurements_carries_detail_and_diagnostic(self):
        tb = self._single()
        got, _ = self._run(tb, [execution.DeckRun(
            output="Error: no such device\n", returncode=1, seconds=1.0,
            execution_failed=True, detail="job j3 ended failed")])
        self.assertEqual(got.status, "failed")
        self.assertEqual(got.missing, ["vout"])
        self.assertIn("job j3 ended failed", got.message)
        self.assertIn("no such device", got.message)

    def test_raw_artifacts_are_retained_on_an_execution_failure(self):
        tb = self._single({"raw_files": ["jit.dat"]})

        class _Writes(_ScriptedBackend):
            def run_deck(self, deck_path, rundir, timeout_s, env=None):
                (rundir / "jit.dat").write_text("0 1\n")
                return super().run_deck(deck_path, rundir, timeout_s, env)

        backend = _Writes([execution.DeckRun(
            output="m_vout = 1.65\n", returncode=1, seconds=1.0,
            execution_failed=True, detail="job j4 ended failed")])
        got = runner.run_grid(
            tb, self.pdk, self.points, self.root / "work", backend=backend
        )[0]
        self.assertEqual(got.status, "failed")
        self.assertTrue(got.raw_files["jit.dat"].exists())

    def test_a_failed_first_phase_stops_the_later_phase(self):
        for name in ("a.sp", "b.sp"):
            (self.tb_dir / name).write_text("v1 out 0 dc {vdd_val}\n")
        (self.tb_dir / "tb.json").write_text(json.dumps({
            "name": self.slug,
            "phases": {
                "one": {"netlist": "a.sp", "measure": {"va": "v(out)"},
                        "analyses": ["tran 1n 10n"]},
                "two": {"netlist": "b.sp", "measure": {"vb": "v(out)"},
                        "analyses": ["tran 1n 10n"]},
            },
        }))
        tb = testbench.load(self.tb_dir)
        got, backend = self._run(tb, [
            execution.DeckRun(output="m_va = 1.0\n", returncode=1, seconds=1.0,
                              execution_failed=True, detail="job j5 ended failed"),
            execution.DeckRun(output="m_vb = 2.0\n", returncode=0, seconds=1.0),
        ])
        self.assertEqual(got.status, "failed")
        self.assertEqual(len(got.phases), 1)
        self.assertEqual(len(backend.outcomes), 1, "the second phase must not run")
        self.assertNotIn("vb", got.measurements)

    def test_collection_failure_fails_the_point_and_stops_later_phases(self):
        for name in ("a.sp", "b.sp"):
            (self.tb_dir / name).write_text("v1 out 0 dc {vdd_val}\n")
        (self.tb_dir / "tb.json").write_text(json.dumps({
            "name": self.slug,
            "phases": {
                "one": {"netlist": "a.sp", "measure": {"va": "v(out)"},
                        "analyses": ["tran 1n 10n"]},
                "two": {"netlist": "b.sp", "measure": {"vb": "v(out)"},
                        "analyses": ["tran 1n 10n"]},
            },
        }))
        tb = testbench.load(self.tb_dir)
        got, backend = self._run(tb, [
            execution.DeckRun(output="m_va = 1.0\n", returncode=0, seconds=1.0,
                              execution_failed=True,
                              detail="job j7 output collection failed (exit 1): x"),
            execution.DeckRun(output="m_vb = 2.0\n", returncode=0, seconds=1.0),
        ])
        self.assertEqual(got.status, "failed")
        self.assertEqual(got.measurements["va"], 1.0)
        self.assertIn("output collection failed", got.message)
        self.assertEqual(len(backend.outcomes), 1, "the second phase must not run")

    def test_a_failed_collection_does_not_stop_other_grid_points(self):
        tb = self._single()
        points = corners.build_sweep_grid(
            corners.resolve_corners(["typical"]), [27.0, 85.0], [3.3]
        )
        backend = _ScriptedBackend([
            execution.DeckRun(output="m_vout = 1.65\n", returncode=0, seconds=1.0,
                              execution_failed=True,
                              detail="job j8 output collection failed (exit 1)"),
            execution.DeckRun(output="m_vout = 1.60\n", returncode=0, seconds=1.0),
        ])
        results = runner.run_grid(
            tb, self.pdk, points, self.root / "work", jobs=1, backend=backend
        )
        self.assertEqual([r.status for r in results], ["failed", "ok"])
        self.assertEqual(results[1].measurements["vout"], 1.60)

    def test_zero_exit_success_is_unchanged(self):
        got, _ = self._run(self._single(), [
            execution.DeckRun(output="m_vout = 1.65\n", returncode=0, seconds=1.0)])
        self.assertEqual(got.status, "ok")

    def test_nonzero_exit_alone_with_all_measurements_still_passes(self):
        got, _ = self._run(self._single(), [
            execution.DeckRun(output="m_vout = 1.65\n", returncode=1, seconds=1.0)])
        self.assertEqual(got.status, "ok")

    def test_timeout_is_still_an_error(self):
        got, _ = self._run(self._single(), [
            execution.DeckRun(output="", returncode=-1, seconds=5.0,
                              timed_out=True, detail="job j6 hit budget")])
        self.assertEqual(got.status, "error")

    def _log_text(self, got, phase_index=0):
        return (self.log_dir / got.phases[phase_index].log).read_text()

    def _run_logged(self, tb, outcomes):
        self.log_dir = self.root / "corners" / "rec-715"
        backend = _ScriptedBackend(outcomes)
        results = runner.run_grid(
            tb, self.pdk, self.points, self.root / "work", backend=backend,
            log_dir=self.log_dir,
        )
        return results[0], backend

    def test_timeout_output_is_retained_in_the_log_with_a_marker(self):
        got, _ = self._run_logged(self._single(), [
            execution.DeckRun(output="step 17 no convergence\n", returncode=-1,
                              seconds=5.0, timed_out=True)])
        self.assertEqual(got.status, "error")
        text = self._log_text(got)
        self.assertTrue(text.startswith("TIMEOUT after "))
        self.assertIn("step 17 no convergence", text)

    def test_timeout_with_empty_output_still_writes_the_marker(self):
        got, _ = self._run_logged(self._single(), [
            execution.DeckRun(output="", returncode=-1, seconds=5.0,
                              timed_out=True)])
        self.assertEqual(got.status, "error")
        self.assertTrue(self._log_text(got).startswith("TIMEOUT after "))
        self.assertNotIn("partial simulator output", self._log_text(got))

    def test_timeout_stays_error_even_with_every_measurement_present(self):
        tb = self._single({"raw_files": ["jit.dat"]})

        class _Writes(_ScriptedBackend):
            def run_deck(self, deck_path, rundir, timeout_s, env=None):
                (rundir / "jit.dat").write_text("0 1\n")
                return super().run_deck(deck_path, rundir, timeout_s, env)

        self.log_dir = self.root / "corners" / "rec-715b"
        backend = _Writes([execution.DeckRun(
            output="m_vout = 1.65\n", returncode=-1, seconds=5.0,
            timed_out=True)])
        got = runner.run_grid(
            tb, self.pdk, self.points, self.root / "work", backend=backend,
            log_dir=self.log_dir,
        )[0]
        self.assertEqual(got.status, "error")
        self.assertNotIn("vout", got.measurements)
        self.assertIn("m_vout = 1.65", self._log_text(got))
        self.assertTrue(got.raw_files["jit.dat"].exists())

    def test_timeout_stops_later_phases(self):
        for name in ("a.sp", "b.sp"):
            (self.tb_dir / name).write_text("v1 out 0 dc {vdd_val}\n")
        (self.tb_dir / "tb.json").write_text(json.dumps({
            "name": self.slug,
            "phases": {
                "one": {"netlist": "a.sp", "measure": {"va": "v(out)"},
                        "analyses": ["tran 1n 10n"]},
                "two": {"netlist": "b.sp", "measure": {"vb": "v(out)"},
                        "analyses": ["tran 1n 10n"]},
            },
        }))
        tb = testbench.load(self.tb_dir)
        got, backend = self._run_logged(tb, [
            execution.DeckRun(output="m_va = 1.0\n", returncode=-1, seconds=5.0,
                              timed_out=True),
            execution.DeckRun(output="m_vb = 2.0\n", returncode=0, seconds=1.0),
        ])
        self.assertEqual(got.status, "error")
        self.assertEqual(len(got.phases), 1)
        self.assertEqual(len(backend.outcomes), 1, "the second phase must not run")
        self.assertIn("m_va = 1.0", self._log_text(got))

    def test_a_timed_out_point_does_not_stop_other_grid_points(self):
        tb = self._single()
        points = corners.build_sweep_grid(
            corners.resolve_corners(["typical"]), [27.0, 85.0], [3.3]
        )
        backend = _ScriptedBackend([
            execution.DeckRun(output="partial\n", returncode=-1, seconds=5.0,
                              timed_out=True),
            execution.DeckRun(output="m_vout = 1.60\n", returncode=0, seconds=1.0),
        ])
        results = runner.run_grid(
            tb, self.pdk, points, self.root / "work", jobs=1, backend=backend
        )
        self.assertEqual([r.status for r in results], ["error", "ok"])

    def test_absent_optional_measure_is_not_an_execution_failure(self):
        tb = self._single({
            "measure": {},
            "raw_measures": {
                "n": {"analysis": "tran", "expr": "trig v(a) targ v(b)"},
                "asrt": {"analysis": "tran", "expr": "when v(a)=1 rise=1",
                         "optional": True},
            },
        })
        got, _ = self._run(tb, [
            execution.DeckRun(output="n = 3.0\n", returncode=0, seconds=1.0)])
        self.assertEqual(got.status, "ok")
        self.assertIn("asrt", got.not_measured)

    def test_the_batch_backend_marks_failed_and_interrupted_only(self):
        for state, flag in (("failed", True), ("interrupted", True)):
            deck = self.root / f"{state}.spice"
            deck.write_text("* d\n.end\n")
            backend = batch.BatchBackend(
                pdk_variant_dir=self.pdk.path, pdk_variant=self.pdk.variant,
                config=_config(self.root), apply=True,
                runner=_FakeTransport([state]), poll_interval_s=0,
            )
            got = backend.run_deck(deck, self.root, 60, None)
            self.assertEqual(got.execution_failed, flag)
        transport = _FakeTransport(["timeout"], outputs={batch.RC_NAME: "-1"})
        backend = batch.BatchBackend(
            pdk_variant_dir=self.pdk.path, pdk_variant=self.pdk.variant,
            config=_config(self.root), apply=True, runner=transport,
            poll_interval_s=0,
        )
        got = backend.run_deck(deck, self.root, 60, None)
        self.assertFalse(got.execution_failed)


class BatchRawFileCaptureTests(ManifestFixture):
    """A manifest that declares ``raw_files`` is unaffected by job isolation.

    Those testbenches already get a private per-point ``rundir``
    (``<workdir>/<run-id>.d``, ``runner._run_phase``), and the file the *deck*
    wrote is resolved from that rundir by ``runner.capture_raw_files`` -- so a
    batch collect that isolates only its own three contract files must still
    deliver the deck's output to the rundir the harness reads.
    """

    def test_a_raw_file_the_job_produced_is_captured_from_the_points_rundir(self):
        self.write(
            {
                "measure": {"vout": "v(out)"},
                "analyses": ["tran 1n 10n"],
                "raw_files": ["jit.dat"],
            }
        )
        tb = testbench.load(self.tb_dir)
        pdk = fake_pdk(self.root / "pdk")
        points = corners.build_sweep_grid(
            corners.resolve_corners(["typical"]), [27.0], [3.3]
        )
        transport = _ConcurrentCollectTransport(1)
        transport.extra_outputs = {"jit.dat": "* raw from"}
        transport.log_prefix = "m_vout = 1.65\n"
        backend = batch.BatchBackend(
            pdk_variant_dir=pdk.path,
            pdk_variant=pdk.variant,
            config=_config(self.root),
            apply=True,
            runner=transport,
            poll_interval_s=0,
        )
        results = runner.run_grid(
            tb, pdk, points, self.root / "work", backend=backend
        )
        self.assertEqual(results[0].status, "ok")
        self.assertEqual(results[0].measurements["vout"], 1.65)
        raw = results[0].raw_files["jit.dat"]
        self.assertTrue(raw.exists(), "the collected raw file must be readable")
        self.assertIn(backend.jobs[0].job_id, Path(raw.path).read_text())


# ===========================================================================
# 8. Provenance rendering
# ===========================================================================

class ExecutionProvenanceTests(unittest.TestCase):
    def test_a_single_host_local_record_renders_exactly_the_one_line_it_always_did(self):
        lines = report._execution_lines(
            {"jobs": 4, "omp": {}, "backend": "local", "hosts": {"box": 45}}, "box"
        )
        self.assertEqual(len(lines), 1)
        self.assertIn("4 parallel ngspice job(s)", lines[0])

    def test_a_record_with_no_execution_block_still_renders_nothing(self):
        self.assertEqual(report._execution_lines({}, "box"), [])

    def test_an_off_host_run_says_the_recording_host_ran_nothing(self):
        lines = report._execution_lines(
            {
                "jobs": 12,
                "omp": {},
                "backend": "batch",
                "hosts": {"i-0a": 23, "i-0b": 22},
            },
            "submitter",
        )
        self.assertIn("off-host job(s)", lines[0])
        self.assertIn("ran no ngspice of its own", lines[0])
        self.assertIn("budgets the recording host, which ran nothing", lines[0])
        self.assertIn("45 point(s) across 2 named execution host(s)", lines[1])
        self.assertIn("`i-0a` (23)", lines[1])

    def test_unattributed_points_are_disclosed_not_hidden(self):
        lines = report._execution_lines(
            {"jobs": 1, "omp": {}, "backend": "batch", "hosts": {"i-0a": 2, "": 1}},
            "submitter",
        )
        self.assertIn("unattributed (1)", lines[1])

    def test_a_local_run_that_somehow_reports_a_foreign_host_still_discloses_it(self):
        lines = report._execution_lines(
            {"jobs": 1, "omp": {}, "backend": "local", "hosts": {"elsewhere": 3}},
            "here",
        )
        self.assertEqual(len(lines), 2)
        self.assertIn("`elsewhere` (3)", lines[1])


# ===========================================================================
# 8b. Which ngspice actually ran the points (#509)
# ===========================================================================

class ExecutingSimulatorTests(unittest.TestCase):
    RECORDING = "ngspice-46 : Circuit level simulation program"

    def test_the_version_is_read_from_the_decks_own_closing_banner(self):
        self.assertEqual(
            execution.simulator_of("...\n\nngspice-42 done\n"), "ngspice-42"
        )

    def test_output_that_names_no_version_abstains_rather_than_guessing(self):
        self.assertEqual(execution.simulator_of("no banner here"), "")
        self.assertEqual(execution.simulator_of(""), "")

    def test_the_last_banner_wins_when_output_carries_more_than_one(self):
        self.assertEqual(
            execution.simulator_of("ngspice-42 done\nretry\nngspice-46 done\n"),
            "ngspice-46",
        )

    def test_no_line_when_every_point_ran_the_version_provenance_already_names(self):
        lines = report._execution_lines(
            {
                "jobs": 4,
                "omp": {},
                "backend": "local",
                "hosts": {"box": 5},
                "simulators": {"ngspice-46": 5},
            },
            "box",
            self.RECORDING,
        )
        self.assertEqual(len(lines), 1)

    def test_a_version_other_than_the_recording_hosts_is_called_out(self):
        """The #509 case: the batch image's pinned ngspice is not the submitter's."""
        lines = report._execution_lines(
            {
                "jobs": 5,
                "omp": {},
                "backend": "batch",
                "hosts": {"i-0a": 5},
                "simulators": {"ngspice-42": 5},
            },
            "submitter",
            self.RECORDING,
        )
        line = lines[-1]
        self.assertIn("Executing simulator", line)
        self.assertIn("`ngspice-42` (5)", line)
        self.assertIn("**not** the `ngspice-46`", line)
        self.assertIn("not interchangeable point-for-point", line)

    def test_a_point_whose_output_named_no_version_is_disclosed(self):
        lines = report._execution_lines(
            {
                "jobs": 2,
                "omp": {},
                "backend": "batch",
                "hosts": {"i-0a": 2},
                "simulators": {"ngspice-46": 1, "": 1},
            },
            "submitter",
            self.RECORDING,
        )
        self.assertIn("unattributed (1)", lines[-1])

    def test_a_mixed_version_grid_reports_every_version_it_ran(self):
        lines = report._execution_lines(
            {
                "jobs": 2,
                "omp": {},
                "backend": "batch",
                "hosts": {"i-0a": 3},
                "simulators": {"ngspice-42": 2, "ngspice-46": 1},
            },
            "submitter",
            self.RECORDING,
        )
        self.assertIn("`ngspice-42` (2)", lines[-1])
        self.assertIn("`ngspice-46` (1)", lines[-1])
        # ngspice-46 IS present, so the "not the version above" clause is wrong
        # here and must not fire -- the grid is mixed, not uniformly foreign.
        self.assertNotIn("**not** the", lines[-1])

    def test_no_simulators_key_renders_nothing_extra(self):
        """Every record minted before this field existed stays byte-comparable."""
        lines = report._execution_lines(
            {"jobs": 4, "omp": {}, "backend": "local", "hosts": {"box": 5}},
            "box",
            self.RECORDING,
        )
        self.assertEqual(len(lines), 1)


# ===========================================================================
# 8c. Which direct linear solver actually ran the points (#755)
# ===========================================================================

class ExecutingSolverTests(unittest.TestCase):
    """The solver is a property of the RUN, so it has to travel with the run.

    The #755 pilot compares one point taken on the local backend with the same
    point taken on the batch backend. ``sim/BATCH-IMAGE-DIAGNOSIS-2026-10-08.md``
    (Addendum 7) measured 204 of 414 initial-solution node values differing
    between SPARSE 1.3 and KLU on this repo's closed-loop deck, so a record
    that does not say which solver ran cannot support that comparison -- and
    the submitting host's own build cannot answer it for a point it did not
    run.
    """

    def test_the_solver_is_read_from_the_decks_own_output(self):
        self.assertEqual(
            execution.solver_of("...\nUsing SPARSE 1.3 as Direct Linear Solver\n"),
            "SPARSE 1.3",
        )
        self.assertEqual(
            execution.solver_of("Using KLU as Direct Linear Solver\n"), "KLU"
        )

    def test_output_that_names_no_solver_abstains_rather_than_guessing(self):
        self.assertEqual(execution.solver_of("no solver line here"), "")
        self.assertEqual(execution.solver_of(""), "")

    def test_the_last_line_wins_when_output_carries_more_than_one(self):
        self.assertEqual(
            execution.solver_of(
                "Using SPARSE 1.3 as Direct Linear Solver\n"
                "retry\n"
                "Using KLU as Direct Linear Solver\n"
            ),
            "KLU",
        )

    def test_provenance_names_the_solver_every_point_ran(self):
        lines = report._execution_lines(
            {
                "jobs": 1,
                "omp": {},
                "backend": "batch",
                "hosts": {"i-0a": 2},
                "simulators": {"ngspice-47": 2},
                "solvers": {"SPARSE 1.3": 2},
            },
            "submitter",
            "ngspice-47 : Circuit level simulation program",
        )
        line = lines[-1]
        self.assertIn("Active solver", line)
        self.assertIn("`SPARSE 1.3` (2)", line)
        self.assertNotIn("not comparable", line)

    def test_a_point_whose_output_named_no_solver_is_disclosed(self):
        lines = report._execution_lines(
            {
                "jobs": 1,
                "omp": {},
                "backend": "batch",
                "hosts": {"i-0a": 2},
                "simulators": {"ngspice-47": 2},
                "solvers": {"SPARSE 1.3": 1, "": 1},
            },
            "submitter",
            "ngspice-47 : Circuit level simulation program",
        )
        self.assertIn("unattributed (1)", lines[-1])

    def test_a_grid_that_split_across_solvers_says_so(self):
        lines = report._execution_lines(
            {
                "jobs": 1,
                "omp": {},
                "backend": "batch",
                "hosts": {"i-0a": 3},
                "simulators": {"ngspice-47": 3},
                "solvers": {"SPARSE 1.3": 2, "KLU": 1},
            },
            "submitter",
            "ngspice-47 : Circuit level simulation program",
        )
        line = lines[-1]
        self.assertIn("`SPARSE 1.3` (2)", line)
        self.assertIn("`KLU` (1)", line)
        self.assertIn("not comparable point-for-point", line)

    def test_no_solvers_key_renders_nothing_extra(self):
        """Every record minted before this field existed stays byte-comparable."""
        lines = report._execution_lines(
            {"jobs": 4, "omp": {}, "backend": "local", "hosts": {"box": 5}},
            "box",
            "ngspice-46 : Circuit level simulation program",
        )
        self.assertEqual(len(lines), 1)

    def test_a_point_carries_the_solver_its_own_output_named(self):
        """End to end through the runner, not just the parser."""
        run = runner.PhaseRun(
            name="",
            status="ok",
            deck="d.spice",
            log="d.log",
            seconds=1.0,
            solver=execution.solver_of("Using KLU as Direct Linear Solver\n"),
        )
        self.assertEqual(run.solver, "KLU")
        self.assertEqual(run.as_dict()["solver"], "KLU")

    def test_a_phase_that_named_no_solver_omits_the_key(self):
        run = runner.PhaseRun(
            name="", status="ok", deck="d.spice", log="d.log", seconds=1.0
        )
        self.assertNotIn("solver", run.as_dict())


class ExecutionConsoleLineTests(unittest.TestCase):
    """The console summary names the executor even when no record is minted (#503).

    A ``--no-write`` single-point pilot against the batch backend is the
    transport check #503 prescribes; it must be able to say which ngspice ran
    the point, or a pilot-versus-local mismatch cannot be attributed.
    """

    def test_a_batch_pilot_names_its_host_and_simulator(self):
        lines = report.execution_console_lines(
            {
                "jobs": 1,
                "backend": "batch",
                "hosts": {"ip-10-0-0-1": 1},
                "simulators": {"ngspice-46": 1},
            }
        )
        self.assertEqual(len(lines), 1)
        self.assertIn("backend batch", lines[0])
        self.assertIn("ip-10-0-0-1 (1)", lines[0])
        self.assertIn("ngspice-46 (1)", lines[0])

    def test_an_unnamed_simulator_is_unattributed_not_the_submitters(self):
        line = report.execution_console_lines(
            {"backend": "batch", "hosts": {"i-0a": 2}, "simulators": {"ngspice-42": 1, "": 1}}
        )[0]
        self.assertIn("ngspice-42 (1)", line)
        self.assertIn("unattributed (1)", line)

    def test_a_local_run_still_prints_the_line(self):
        line = report.execution_console_lines(
            {"backend": "local", "hosts": {"box": 3}, "simulators": {"ngspice-46": 3}}
        )[0]
        self.assertIn("backend local", line)
        self.assertIn("box (3)", line)

    def test_no_attribution_supplied_prints_nothing(self):
        self.assertEqual(report.execution_console_lines({}), [])
        self.assertEqual(report.execution_console_lines(None), [])
        self.assertEqual(report.execution_console_lines({"jobs": 1, "backend": "local"}), [])

    def test_the_console_line_names_the_solver_that_ran(self):
        """``--no-write`` mints no record, so the console line is the only
        place a transport pilot can read the solver off (#755)."""
        line = report.execution_console_lines(
            {
                "backend": "batch",
                "hosts": {"i-0a": 2},
                "simulators": {"ngspice-47": 2},
                "solvers": {"SPARSE 1.3": 2},
            }
        )[0]
        self.assertIn("solver(s) SPARSE 1.3 (2)", line)

    def test_an_unnamed_solver_is_unattributed_on_the_console_too(self):
        line = report.execution_console_lines(
            {
                "backend": "batch",
                "hosts": {"i-0a": 2},
                "simulators": {"ngspice-47": 2},
                "solvers": {"SPARSE 1.3": 1, "": 1},
            }
        )[0]
        self.assertIn("SPARSE 1.3 (1)", line)
        self.assertIn("unattributed (1)", line)

    def test_a_record_with_no_solvers_key_degrades_to_none(self):
        """Pre-#755 attribution dicts carry no ``solvers``; the line must not
        crash or imply a solver was named."""
        line = report.execution_console_lines(
            {"backend": "local", "hosts": {"box": 1}, "simulators": {"ngspice-46": 1}}
        )[0]
        self.assertIn("solver(s) none", line)

    def test_build_record_output_feeds_it(self):
        """The CLI reads it from where build_record puts it."""
        env = report.environment(
            mock.Mock(provenance=lambda: {}),
            "ngspice-46",
            Path("."),
            git={"commit": "x", "dirty": False},
            execution={"jobs": 1, "backend": "batch", "hosts": {"h": 1}, "simulators": {"ngspice-46": 1}},
        )
        self.assertIn("h (1)", report.execution_console_lines(env["execution"])[0])



# ===========================================================================
# 9. The transport contract itself: every call site must be callable through
#    the REAL default runner
# ===========================================================================

class StrictRunnerSignatureTests(unittest.TestCase):
    """The keyword rules ``_FakeTransport`` does not enforce, enforced.

    ``_FakeTransport.__call__(self, argv, **kwargs)`` accepts and silently
    drops whatever keywords a call site passes. That is the right shape for a
    stub *recording* calls, but it means the suite above says nothing about
    whether those keywords are legal for the runner the harness actually ships
    -- :func:`batch._default_runner`, which itself supplies
    ``capture_output``/``text``/``check`` to ``subprocess.run``.

    They were not. ``_launch`` repeated all three, so every real submission
    raised ``TypeError: subprocess.run() got multiple values for keyword
    argument 'capture_output'`` -- and did so *after* ``_upload`` had already
    written the job document and inputs to the bucket, i.e. the one failure
    mode that spends on a job that can never run. A full-grid submission from
    this repository failed at point 0 of 288 on it.

    This test closes the gap without a process, a credential or a network
    call: the transport binds each call against ``subprocess.run``'s own
    signature exactly as ``_default_runner`` would, and a duplicated keyword
    raises there the same way it does in production.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.pdk_dir = self.root / "gf180mcuD"
        self.pdk_dir.mkdir()
        self.deck = self.root / "typical_27c_3.30v.spice"
        self.deck.write_text("* deck\n.end\n")

    @staticmethod
    def _strict(inner):
        """Wrap a transport so it applies ``_default_runner``'s keyword rules."""
        import inspect

        signature = inspect.signature(subprocess.run)

        def transport(argv, **kwargs):
            # Exactly what _default_runner does with the call, minus running it.
            signature.bind(
                list(argv), capture_output=True, text=True, check=False, **kwargs
            )
            return inner(argv, **kwargs)

        return transport

    def test_every_submission_call_site_is_legal_for_the_default_runner(self):
        inner = _FakeTransport(
            ["done"],
            outputs={
                batch.LOG_NAME: "m_vout = 1.65\n",
                batch.RC_NAME: "0",
                batch.HOST_NAME: "ip-10-0-0-7\n",
            },
        )
        backend = batch.BatchBackend(
            pdk_variant_dir=self.pdk_dir,
            pdk_variant="gf180mcuD",
            config=_config(self.root),
            apply=True,
            runner=self._strict(inner),
            poll_interval_s=0,
        )
        got = backend.run_deck(self.deck, self.root / "run", 60, None)
        self.assertEqual(got.returncode, 0)
        # The launch call is the one that was broken; assert it was reached,
        # so a future refactor that stops launching cannot pass this test.
        self.assertEqual(len(inner.launched()), 1)

    def test_the_strict_transport_would_have_caught_the_defect(self):
        """The guard is real: re-introduce the duplicate and this fails."""
        transport = self._strict(_FakeTransport(["done"]))
        with self.assertRaises(TypeError):
            transport(["/provision.sh", "launch"], capture_output=True)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
