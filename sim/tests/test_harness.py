#!/usr/bin/env python3
"""Unit tests for the PVT harness. No PDK and no ngspice required.

    python3 -m unittest discover -s sim/tests -v

This file covers the harness's base manifest (one deck, one record) and the
record it renders. The *optional* manifest extension keys -- ``sweeps`` /
``grid``, ``optional``, ``derived``, ``dut`` / ``dut_export``, ``raw_files``
and ``phases`` -- are covered next door in ``test_manifest_extensions.py``,
which owns the fixture those keys need. Both files run under the same
``discover`` above; the split is by manifest surface, not by scope. Both also
share the ``fake_pdk`` fixture from ``_fixtures.py``.
"""

from __future__ import annotations

import contextlib
import datetime
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

SIM_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM_DIR))

from _fixtures import ManifestFixture, fake_pdk  # noqa: E402
from harness import moscap_probe  # noqa: E402
from harness import cli, corners, execution, report, runner, siminit, testbench  # noqa: E402
from harness.pdk import PdkNotFound  # noqa: E402


class CornerTests(unittest.TestCase):
    def test_pvt_axes_match_the_mandated_grid(self):
        self.assertEqual(corners.DEFAULT_TEMPERATURES_C, (-40.0, 27.0, 125.0))
        self.assertAlmostEqual(corners.DEFAULT_SUPPLY_TOLERANCE, 0.10)

    def test_supply_points_are_nominal_plus_minus_ten_percent(self):
        self.assertEqual(corners.supply_points(3.3, 0.10), [2.97, 3.3, 3.63])

    def test_zero_tolerance_collapses_the_voltage_axis(self):
        self.assertEqual(corners.supply_points(3.3, 0.0), [3.3])

    def test_every_corner_names_one_section_per_device_family(self):
        for name, corner in corners.CORNERS.items():
            with self.subTest(corner=name):
                self.assertEqual(len(corner.sections), 4, corner.sections)
                # MOS + resistor + MOS-cap + MIM-cap: no requirement that all
                # four differ (most bundles skew exactly one family).

    def test_no_bjt_or_diode_axis(self):
        """This repo's device menu has no BJT/diode -- unlike gf180-bandgap."""
        for corner in corners.CORNERS.values():
            for section in corner.sections:
                self.assertNotIn("bjt", section)
                self.assertNotIn("diode", section)

    def test_corner_sets_expand_and_deduplicate(self):
        resolved = corners.resolve_corners(["mos", "typical"])
        self.assertEqual([c.name for c in resolved], ["typical", "ff", "ss", "fs", "sf"])

    def test_full_set_includes_every_bundle(self):
        resolved = corners.resolve_corners(["full"])
        self.assertEqual(len(resolved), len(corners.CORNERS))

    def test_unknown_corner_is_rejected(self):
        with self.assertRaises(KeyError):
            corners.resolve_corners(["nope"])

    def test_grid_is_full_factorial_and_ordered(self):
        grid = corners.build_grid(corners.resolve_corners(["mos"]), (-40, 27, 125), [2.97, 3.3, 3.63])
        self.assertEqual(len(grid), 5 * 3 * 3)
        self.assertEqual(len({p.corner_id for p in grid}), 45)

    def test_corner_id_matches_the_ratified_naming(self):
        """sim/README.md: <corner-id> is <process>_<temp>c_<supply>v."""
        grid = corners.build_grid(
            corners.resolve_corners(["typical", "ss", "ff"]), (-40, 27, 125), [2.97, 3.3, 3.63]
        )
        ids = {p.corner_id for p in grid}
        self.assertIn("typical_27c_3.30v", ids)
        self.assertIn("ss_-40c_2.97v", ids)
        self.assertIn("ff_125c_3.63v", ids)

    def test_passive_only_bundles_hold_mos_at_typical(self):
        for name in ("res_ff", "res_ss", "moscap_ff", "moscap_ss", "mimcap_ff", "mimcap_ss"):
            with self.subTest(corner=name):
                self.assertEqual(corners.CORNERS[name].sections[0], "typical")

    def test_all_slow_and_all_fast_skew_every_family(self):
        slow = corners.CORNERS["all-slow"]
        self.assertEqual(slow.sections, ("ss", "res_ss", "moscap_ss", "mimcap_ss"))
        fast = corners.CORNERS["all-fast"]
        self.assertEqual(fast.sections, ("ff", "res_ff", "moscap_ff", "mimcap_ff"))


class TestbenchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def _write(self, netlist: str, manifest: dict | None = None) -> Path:
        """Lay out sim/<slug>/testbench/ the way sim/README.md specifies."""
        tb_dir = self.dir / "an-experiment" / "testbench"
        tb_dir.mkdir(parents=True, exist_ok=True)
        (tb_dir / "x.spice").write_text(netlist)
        base = {"name": "x", "netlist": "x.spice", "measure": {"vout": "v(out)"}}
        base.update(manifest or {})
        (tb_dir / "tb.json").write_text(json.dumps(base))
        return tb_dir

    def test_loads_a_valid_manifest(self):
        tb = testbench.load(self._write("v1 out 0 dc {vdd_val}\n"))
        self.assertEqual(tb.name, "x")
        self.assertEqual(tb.measure, {"vout": "v(out)"})
        self.assertEqual(tb.temperatures_c, (-40.0, 27.0, 125.0))
        self.assertEqual(tb.measure_names, ["vout"])

    def test_experiment_slug_comes_from_the_directory_layout(self):
        tb_dir = self._write("v1 out 0 dc {vdd_val}\n")
        # Loadable by testbench dir *and* by experiment dir.
        for target in (tb_dir, tb_dir.parent):
            with self.subTest(target=target.name):
                tb = testbench.load(target)
                self.assertEqual(tb.experiment, "an-experiment")
                self.assertEqual(tb.experiment_dir.name, "an-experiment")

    def test_discover_finds_experiments_not_bare_manifest_dirs(self):
        self._write("v1 out 0 dc {vdd_val}\n")
        found = testbench.discover(self.dir)
        self.assertEqual([p.name for p in found], ["an-experiment"])

    def test_rejects_netlists_that_pin_the_temperature(self):
        with self.assertRaises(ValueError) as ctx:
            testbench.load(self._write("v1 out 0 dc 3.3\n.temp 27\n"))
        self.assertIn(".temp", str(ctx.exception))

    def test_rejects_netlists_that_include_models_themselves(self):
        with self.assertRaises(ValueError):
            testbench.load(self._write('.lib "models" typical\nv1 out 0 dc 3.3\n'))

    def test_rejects_netlists_that_embed_a_measure(self):
        with self.assertRaises(ValueError) as ctx:
            testbench.load(self._write(".measure tran t1 when v(out)=1.0\nv1 out 0 dc 3.3\n"))
        self.assertIn(".measure", str(ctx.exception))

    def test_rejects_a_manifest_without_measurements(self):
        with self.assertRaises(ValueError):
            testbench.load(self._write("v1 out 0 dc 3.3\n", {"measure": {}}))

    def test_raw_measures_load(self):
        tb = testbench.load(
            self._write(
                "v1 out 0 dc {vdd_val}\n",
                {
                    "measure": {},
                    "analyses": ["tran 1n 10n"],
                    "raw_measures": {
                        "tpd": {"analysis": "tran", "expr": "when v(out)=1.0 rise=1"}
                    },
                },
            )
        )
        self.assertIn("tpd", tb.raw_measures)
        self.assertEqual(tb.raw_measures["tpd"].analysis, "tran")
        self.assertEqual(tb.measure_names, ["tpd"])

    def test_raw_measures_require_a_matching_analysis(self):
        with self.assertRaises(ValueError) as ctx:
            testbench.load(
                self._write(
                    "v1 out 0 dc {vdd_val}\n",
                    {
                        "measure": {},
                        "analyses": ["op"],
                        "raw_measures": {
                            "tpd": {"analysis": "tran", "expr": "when v(out)=1.0 rise=1"}
                        },
                    },
                )
            )
        self.assertIn("tran", str(ctx.exception))

    def test_measure_and_raw_measures_cannot_share_a_name(self):
        with self.assertRaises(ValueError):
            testbench.load(
                self._write(
                    "v1 out 0 dc {vdd_val}\n",
                    {
                        "measure": {"x": "v(out)"},
                        "analyses": ["op", "tran 1n 10n"],
                        "raw_measures": {"x": {"analysis": "tran", "expr": "when v(out)=1.0"}},
                    },
                )
            )

    def test_no_topology_groups_by_default(self):
        """Single-topology manifests stay flat -- '()' is the renderer's signal."""
        tb = testbench.load(self._write("v1 out 0 dc {vdd_val}\n"))
        self.assertEqual(tb.topology_groups, ())
        self.assertEqual(tb.measure_groups, ())

    def _multi_topology(self, groups) -> Path:
        return self._write(
            "v1 out 0 dc {vdd_val}\n",
            {
                "measure": {"ring_f": "v(a)", "ring_i": "v(b)", "chain_tpd": "v(c)"},
                "topology_groups": groups,
            },
        )

    def test_topology_groups_load_in_manifest_order(self):
        tb = testbench.load(
            self._multi_topology(
                {"ring": ["ring_f", "ring_i"], "chain": ["chain_tpd"]}
            )
        )
        self.assertEqual([g.name for g in tb.topology_groups], ["ring", "chain"])
        self.assertEqual(tb.topology_groups[0].measures, ("ring_f", "ring_i"))
        self.assertEqual(tb.topology_groups[0].description, "")
        # No leftovers -> measure_groups is exactly what the manifest declared.
        self.assertEqual([g.name for g in tb.measure_groups], ["ring", "chain"])

    def test_topology_group_object_form_carries_a_description(self):
        tb = testbench.load(
            self._multi_topology(
                {
                    "ring": {
                        "description": "5-stage current-starved ring",
                        "measures": ["ring_f", "ring_i"],
                    },
                    "chain": ["chain_tpd"],
                }
            )
        )
        self.assertEqual(tb.topology_groups[0].description, "5-stage current-starved ring")
        self.assertEqual(tb.topology_groups[0].measures, ("ring_f", "ring_i"))
        self.assertEqual(tb.topology_groups[1].description, "")

    def test_partial_grouping_collects_the_rest_into_an_ungrouped_group(self):
        """A group set covering only SOME names must not drop the others."""
        tb = testbench.load(self._multi_topology({"ring": ["ring_f", "ring_i"]}))
        groups = tb.measure_groups
        self.assertEqual([g.name for g in groups], ["ring", testbench.UNGROUPED_TOPOLOGY])
        self.assertEqual(groups[-1].measures, ("chain_tpd",))
        # Every measurement is still accounted for exactly once.
        self.assertEqual(
            sorted(n for g in groups for n in g.measures), sorted(tb.measure_names)
        )

    def test_topology_groups_reject_an_unknown_measurement_name(self):
        with self.assertRaises(ValueError) as ctx:
            testbench.load(self._multi_topology({"ring": ["ring_f", "typo_here"]}))
        self.assertIn("typo_here", str(ctx.exception))

    def test_topology_groups_reject_a_misspelled_key(self):
        with self.assertRaises(ValueError) as ctx:
            testbench.load(self._multi_topology({"ring": {"measure": ["ring_f"]}}))
        self.assertIn("measures", str(ctx.exception))

    def test_topology_groups_reject_the_reserved_ungrouped_name(self):
        with self.assertRaises(ValueError) as ctx:
            testbench.load(
                self._multi_topology({testbench.UNGROUPED_TOPOLOGY: ["ring_f"]})
            )
        self.assertIn("reserved", str(ctx.exception))

    def test_topology_groups_reject_an_empty_group(self):
        with self.assertRaises(ValueError):
            testbench.load(self._multi_topology({"ring": []}))

    def test_topology_groups_must_be_an_object(self):
        with self.assertRaises(ValueError) as ctx:
            testbench.load(self._multi_topology([["ring_f"]]))
        self.assertIn("topology_groups", str(ctx.exception))

    def test_the_repo_selftest_testbench_is_valid(self):
        tb = testbench.load(SIM_DIR / "harness-selftest")
        self.assertEqual(tb.nominal_supply_v, 3.3)
        self.assertEqual(tb.experiment, "harness-selftest")
        self.assertIn("idsat_n", tb.raw_measures)
        self.assertIn("idsat_n", tb.checks)


class DeckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        (root / "tb").mkdir()
        (root / "tb" / "x.spice").write_text("v1 out 0 dc {vdd_val}\n")
        (root / "tb" / "tb.json").write_text(
            json.dumps(
                {
                    "name": "x",
                    "netlist": "x.spice",
                    "measure": {"vout": "v(out)", "iq": "-i(v1)"},
                    "analyses": ["op", "tran 1n 10n"],
                    "raw_measures": {
                        "tpd": {"analysis": "tran", "expr": "when v(out)=1.0 rise=1"}
                    },
                    "params": {"cload": "1p"},
                    "options": ["reltol=1e-5"],
                }
            )
        )
        self.tb = testbench.load(root / "tb")
        self.pdk = fake_pdk(root / "gf180mcuD")
        self.point = corners.build_grid(corners.resolve_corners(["ss"]), (125,), [3.63])[0]
        self.deck = runner.compose_deck(self.tb, self.pdk, self.point)

    def test_deck_sets_the_pvt_point(self):
        self.assertIn(".param vdd_val=3.63", self.deck)
        self.assertIn(".param vdd_nom=3.3", self.deck)
        self.assertIn(".temp 125", self.deck)

    def test_deck_includes_design_switches_before_model_sections(self):
        design_at = self.deck.index("design.ngspice")
        lib_at = self.deck.index("sm141064.ngspice")
        self.assertLess(design_at, lib_at)

    def test_deck_selects_every_section_of_the_corner(self):
        for section in self.point.corner.sections:
            self.assertIn(f'sm141064.ngspice" {section}', self.deck)

    def test_deck_has_no_extra_lib_sections_by_default(self):
        """Omitting the key must compose exactly the deck it always did."""
        self.assertEqual(self.tb.extra_lib_sections, ())
        self.assertEqual(
            self.deck.count('sm141064.ngspice"'), len(self.point.corner.sections)
        )

    def test_deck_appends_extra_lib_sections_after_the_corner_bundle(self):
        """A section no bundle carries (e.g. cap_mim) is added at every point."""
        root = Path(self.tmp.name)
        (root / "tb2").mkdir()
        (root / "tb2" / "x.spice").write_text("v1 out 0 dc {vdd_val}\n")
        (root / "tb2" / "tb.json").write_text(
            json.dumps(
                {
                    "name": "x",
                    "netlist": "x.spice",
                    "measure": {"vout": "v(out)"},
                    "extra_lib_sections": ["cap_mim", "cap_mim"],
                }
            )
        )
        tb = testbench.load(root / "tb2")
        self.assertEqual(tb.extra_lib_sections, ("cap_mim",))  # de-duplicated
        deck = runner.compose_deck(tb, self.pdk, self.point)
        self.assertIn('sm141064.ngspice" cap_mim', deck)
        last_bundle = self.point.corner.sections[-1]
        self.assertLess(
            deck.index(f'sm141064.ngspice" {last_bundle}'),
            deck.index('sm141064.ngspice" cap_mim'),
        )

    def test_extra_lib_sections_must_be_a_list_of_names(self):
        root = Path(self.tmp.name)
        (root / "tb3").mkdir()
        (root / "tb3" / "x.spice").write_text("v1 out 0 dc {vdd_val}\n")
        (root / "tb3" / "tb.json").write_text(
            json.dumps(
                {
                    "name": "x",
                    "netlist": "x.spice",
                    "measure": {"vout": "v(out)"},
                    "extra_lib_sections": "cap_mim",
                }
            )
        )
        with self.assertRaises(ValueError) as ctx:
            testbench.load(root / "tb3")
        self.assertIn("extra_lib_sections", str(ctx.exception))

    def test_deck_carries_manifest_params_and_options(self):
        self.assertIn(".param cload=1p", self.deck)
        self.assertIn(".options reltol=1e-5", self.deck)

    def test_deck_emits_one_measurement_vector_per_measure_entry(self):
        self.assertIn("let m_vout = v(out)", self.deck)
        self.assertIn("let m_iq = -i(v1)", self.deck)
        self.assertIn("print m_vout", self.deck)
        self.assertTrue(self.deck.rstrip().endswith(".end"))

    def test_deck_emits_a_literal_measure_statement_for_raw_measures(self):
        self.assertIn(".measure tran tpd when v(out)=1.0 rise=1", self.deck)
        # Raw measures are declared before .control, not inside it -- ngspice
        # evaluates them per-analysis regardless of what runs afterward.
        self.assertLess(self.deck.index(".measure tran tpd"), self.deck.index(".control"))

    def test_deck_quits_after_raw_measures_to_skip_ngspice_s_redundant_rerun(self):
        """See #86: with a netlist-level `.measure` card in the deck, ngspice
        batch mode re-runs every `.analyses` line a second time after the
        `.control` block finishes, purely to service that card -- doubling
        wall clock for identical numbers. A `quit` at the end of the
        `.control` block (after the `let`/`print` lines it must not precede)
        ends the session before that second pass starts."""
        control_at = self.deck.index(".control")
        endc_at = self.deck.index(".endc")
        quit_at = self.deck.index("\n  quit\n")
        print_at = self.deck.rindex("print m_")
        self.assertLess(control_at, quit_at)
        self.assertLess(print_at, quit_at)
        self.assertLess(quit_at, endc_at)

    def test_deck_omits_quit_when_no_raw_measures_are_declared(self):
        root = Path(self.tmp.name)
        (root / "tb4").mkdir()
        (root / "tb4" / "x.spice").write_text("v1 out 0 dc {vdd_val}\n")
        (root / "tb4" / "tb.json").write_text(
            json.dumps(
                {
                    "name": "x",
                    "netlist": "x.spice",
                    "measure": {"vout": "v(out)"},
                    "analyses": ["op"],
                }
            )
        )
        tb = testbench.load(root / "tb4")
        deck = runner.compose_deck(tb, self.pdk, self.point)
        # No netlist `.measure` card means ngspice never re-runs the
        # analyses, so there is nothing for `quit` to pre-empt. (The
        # `set noaskquit` line legitimately contains the substring "quit" --
        # check for the standalone control-block command, not the substring.)
        self.assertNotIn("\n  quit\n", deck)


class ParseTests(unittest.TestCase):
    def test_parses_let_expression_output(self):
        text = "\n".join(
            [
                "Circuit: * x",
                "m_vout = 1.2003456789e+00",
                "m_iq = -4.5e-05",
                "v(other) = 9.9",
                "m_bad = not_a_number",
            ]
        )
        self.assertEqual(
            runner.parse_measurements(text), {"vout": 1.2003456789, "iq": -4.5e-05}
        )

    def test_parses_raw_measure_output_with_trailing_fields(self):
        """A trig/targ .measure prints extra fields after the value on the
        same line (e.g. 'res_tau = 3.8e-09 targ= 2.0e-07 trig= 1.9e-07')."""
        text = "res_tau             =  3.82724e-09 targ=  2.03827e-07 trig=  2.00000e-07"
        self.assertEqual(
            runner.parse_measurements(text, raw_names=["res_tau"]), {"res_tau": 3.82724e-09}
        )

    def test_raw_measure_name_does_not_false_positive_on_a_longer_name(self):
        text = "res_tau2 = 1.0e-06\n"
        self.assertEqual(runner.parse_measurements(text, raw_names=["res_tau"]), {})

    def test_a_failed_raw_measure_is_simply_absent(self):
        text = "Error: measure  ttest  when(WHEN) : out of interval\n .measure tran ttest when v(b)=0.5 rise=1 failed!\n"
        self.assertEqual(runner.parse_measurements(text, raw_names=["ttest"]), {})


class InvalidScalarTokenTests(unittest.TestCase):
    def test_let_form_rejects_overflow_and_malformed(self):
        for token in ("1e999", "-1e999", "1e+", "1.2garbage", "1e", "nan", "inf"):
            with self.subTest(token=token):
                self.assertEqual(runner.parse_measurements(f"m_gain = {token}\n"), {})

    def test_raw_form_rejects_overflow_and_malformed(self):
        for token in ("1e999", "-1e999", "1e+", "1.2garbage", "1e", "nan", "inf"):
            with self.subTest(token=token):
                text = f"gain = {token}\n"
                self.assertEqual(runner.parse_measurements(text, raw_names=["gain"]), {})
                _, invalid = runner.parse_measurements_checked(text, raw_names=["gain"])
                self.assertEqual(invalid, {"gain": token})

    def test_valid_values_still_parse(self):
        text = "m_a = -1.5e-3\nm_b = +2\ngain = 1.2 targ= 2e-7 trig= 1e-7\n"
        self.assertEqual(
            runner.parse_measurements(text, raw_names=["gain"]),
            {"a": -1.5e-3, "b": 2.0, "gain": 1.2},
        )


class WriteLogTests(unittest.TestCase):
    """``runner._write_log`` -- the #271 primitive that turns an ``OSError``
    on a per-point log write into a message instead of letting it propagate.
    """

    def test_returns_none_and_writes_the_file_on_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "ok.log"
            self.assertIsNone(runner._write_log(target, "hello\n"))
            self.assertEqual(target.read_text(), "hello\n")

    def test_returns_a_message_instead_of_raising_on_oserror(self):
        # A real OSError, not a mock: the parent directory does not exist, so
        # `Path.write_text` raises FileNotFoundError (an OSError subclass) --
        # exactly the shape of fault #271 reports (the untracked
        # corners/<record-id>/ directory disappearing mid-run).
        bogus = Path("/no/such/directory-271/should-not-exist.log")
        message = runner._write_log(bogus, "hello\n")
        self.assertIsNotNone(message)
        self.assertIn("log not written", message)
        self.assertFalse(bogus.exists())


class LogWriteFailureTests(ManifestFixture):
    """#271: one point's failed log write must degrade that point, not
    discard it (or its already-completed siblings) out of the grid.
    """

    def setUp(self):
        super().setUp()
        self.tb = testbench.load(self.write({"measure": {"vout": "v(out)"}}))
        self.pdk = fake_pdk(self.root / "gf180mcuD")
        self.points = corners.build_grid(
            corners.resolve_corners(["typical"]), (27, 125), [3.3]
        )
        self.point = self.points[0]

    @staticmethod
    def _stub_ngspice(output: str):
        return mock.patch.object(
            runner.subprocess,
            "run",
            return_value=subprocess.CompletedProcess(
                args=[], returncode=0, stdout=output, stderr=""
            ),
        )

    @staticmethod
    def _stub_ngspice_removing(output: str, victim: Path, calls_to_hit: int = 1):
        """Ngspice succeeds, but something deletes ``victim`` (simulating a
        concurrent worktree-hygiene pass / ``git clean``) while it "runs" --
        so the log write that follows lands against a missing directory. Only
        deletes on the first ``calls_to_hit`` invocations, so a multi-point
        grid's later points see a normal, healthy directory again (each point
        re-``mkdir``s its own ``log_dir`` at the top of ``run_point``).
        """
        state = {"n": 0}

        def _run(cmd, **kwargs):
            state["n"] += 1
            if state["n"] <= calls_to_hit:
                shutil.rmtree(victim, ignore_errors=True)
            return subprocess.CompletedProcess(
                args=cmd, returncode=0, stdout=output, stderr=""
            )

        return mock.patch.object(runner.subprocess, "run", side_effect=_run)

    def test_a_removed_log_dir_degrades_the_point_to_error(self):
        log_dir = self.root / "corners" / "rec-1"
        with self._stub_ngspice_removing("m_vout = 1.65000e+00\n", log_dir):
            result = runner.run_point(
                self.tb, self.pdk, self.point, self.root / "work", log_dir=log_dir
            )
        # Already parsed from the in-memory ngspice output -- must survive
        # even though the log evidence never made it to disk.
        self.assertEqual(result.measurements, {"vout": 1.65})
        self.assertEqual(result.status, "error")
        self.assertIn("log not written", result.message)

    def test_run_grid_continues_past_one_points_failed_log_write(self):
        """The actual defect reported in #271: one point's OSError used to
        propagate out of run_grid() and discard every completed sibling."""
        self.assertEqual(len(self.points), 2)
        log_dir = self.root / "corners" / "rec-2"
        with self._stub_ngspice_removing(
            "m_vout = 1.65000e+00\n", log_dir, calls_to_hit=1
        ):
            results = runner.run_grid(
                self.tb, self.pdk, self.points, self.root / "wgrid", log_dir=log_dir
            )
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].status, "error")
        self.assertIn("log not written", results[0].message)
        # The second point's own run_point() call re-creates log_dir before
        # its own subprocess call, which this time does not delete it.
        self.assertEqual(results[1].status, "ok")
        self.assertEqual(results[1].measurements, {"vout": 1.65})

    def test_a_timed_out_points_log_write_failure_is_also_degraded(self):
        log_dir = self.root / "corners" / "rec-3"

        def _run(cmd, **kwargs):
            shutil.rmtree(log_dir, ignore_errors=True)
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=kwargs.get("timeout", 1))

        with mock.patch.object(runner.subprocess, "run", side_effect=_run):
            result = runner.run_point(
                self.tb,
                self.pdk,
                self.point,
                self.root / "workt",
                log_dir=log_dir,
                timeout_s=1,
            )
        self.assertEqual(result.status, "error")
        self.assertIn("timed out", result.message)
        self.assertIn("log not written", result.message)

    def test_a_healthy_log_write_still_reports_ok(self):
        """Control: nothing above changes the happy path."""
        log_dir = self.root / "corners" / "rec-4"
        with self._stub_ngspice("m_vout = 1.65000e+00\n"):
            result = runner.run_point(
                self.tb, self.pdk, self.point, self.root / "workok", log_dir=log_dir
            )
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.message, "")
        self.assertTrue((log_dir / f"{self.point.corner_id}.log").is_file())


class InvalidRequiredScalarRunnerTests(ManifestFixture):
    """An invalid required scalar fails its point and keeps the raw log."""

    def setUp(self):
        super().setUp()
        self.tb = testbench.load(self.write({"measure": {"vout": "v(out)"}}))
        self.pdk = fake_pdk(self.root / "gf180mcuD")
        self.point = corners.build_grid(
            corners.resolve_corners(["typical"]), (27,), [3.3]
        )[0]

    @staticmethod
    def _stub_ngspice(output: str):
        return mock.patch.object(
            runner.subprocess,
            "run",
            return_value=subprocess.CompletedProcess(
                args=[], returncode=0, stdout=output, stderr=""
            ),
        )

    def test_invalid_required_scalar_fails_point(self):
        log_dir = self.root / "corners" / "rec-inv"
        with self._stub_ngspice("m_vout = 1e999\n"):
            result = runner.run_point(
                self.tb, self.pdk, self.point, self.root / "workinv", log_dir=log_dir
            )
        self.assertNotEqual(result.status, "ok")
        self.assertNotIn("vout", result.measurements)
        self.assertIn("vout", result.missing)
        self.assertIn("invalid", result.message)
        self.assertIn("1e999", result.message)
        log = (log_dir / f"{self.point.corner_id}.log").read_text()
        self.assertIn("m_vout = 1e999", log)


class RetainedRawCaptureFailureTests(ManifestFixture):
    """#724: a failed copy of a ``retain`` raw file must degrade that point to
    ERROR (keeping its log and scalars), never raise out of the grid, and never
    leave a partial copy readable as retained evidence.
    """

    def setUp(self):
        super().setUp()
        self.tb = testbench.load(
            self.write(
                {
                    "measure": {"vout": "v(out)"},
                    "raw_files": {"jit.dat": {"retain": True}},
                }
            )
        )
        self.pdk = fake_pdk(self.root / "gf180mcuD")
        self.points = corners.build_grid(
            corners.resolve_corners(["typical"]), (27, 125), [3.3]
        )
        self.real_copy = shutil.copyfile

    @staticmethod
    def _stub_ngspice(output="m_vout = 1.65000e+00\n", write_raw=True):
        def _run(cmd, **kwargs):
            if write_raw:
                (Path(kwargs["cwd"]) / "jit.dat").write_text("0 1\n1 2\n")
            return subprocess.CompletedProcess(
                args=cmd, returncode=0, stdout=output, stderr=""
            )

        return mock.patch.object(runner.subprocess, "run", side_effect=_run)

    def _failing_copy(self, fail_calls=None, partial=False):
        state = {"n": 0}

        def _copy(src, dst, *a, **kw):
            state["n"] += 1
            if fail_calls is None or state["n"] in fail_calls:
                if partial:
                    Path(dst).write_text("0 1\n")  # truncated destination
                raise OSError(28, "disk full")
            return self.real_copy(src, dst, *a, **kw)

        return mock.patch.object(runner.shutil, "copyfile", side_effect=_copy)

    def test_copy_failure_is_a_point_error_with_log_and_scalars(self):
        log_dir = self.root / "corners" / "r1"
        with self._stub_ngspice(), self._failing_copy():
            result = runner.run_point(
                self.tb, self.pdk, self.points[0], self.root / "w1", log_dir=log_dir
            )
        self.assertEqual(result.status, "error")
        self.assertIn("jit.dat", result.message)
        self.assertIn("disk full", result.message)
        self.assertEqual(result.measurements, {"vout": 1.65})
        self.assertTrue((log_dir / f"{self.points[0].corner_id}.log").is_file())
        self.assertIn("jit.dat", result.raw_files_missing)

    def test_partial_destination_is_removed_not_readable(self):
        log_dir = self.root / "corners" / "r2"
        with self._stub_ngspice(), self._failing_copy(partial=True):
            result = runner.run_point(
                self.tb, self.pdk, self.points[0], self.root / "w2", log_dir=log_dir
            )
        self.assertNotIn("jit.dat", result.raw_files)
        self.assertIn("jit.dat", result.raw_files_missing)
        self.assertFalse(
            (log_dir / f"{self.points[0].corner_id}-jit.dat").exists()
        )

    def test_partial_destination_hidden_even_when_cleanup_fails(self):
        """The partial copy survives because unlink also fails; the capture
        must still read as absent and the record must say why."""
        log_dir = self.root / "corners" / "r2b"
        dest = log_dir / f"{self.points[0].corner_id}-jit.dat"
        real_unlink = Path.unlink

        def _unlink(self_, *a, **kw):
            if self_ == dest:
                raise OSError(13, "read-only evidence directory")
            return real_unlink(self_, *a, **kw)

        with self._stub_ngspice(), self._failing_copy(partial=True), \
                mock.patch.object(Path, "unlink", _unlink):
            result = runner.run_point(
                self.tb, self.pdk, self.points[0], self.root / "w2b",
                log_dir=log_dir,
            )
        self.assertTrue(dest.is_file())  # the truncated copy is still there
        self.assertEqual(result.status, "error")
        self.assertNotIn("jit.dat", result.raw_files)
        self.assertIn("jit.dat", result.raw_files_missing)
        self.assertIn("disk full", result.message)
        self.assertIn("could not be removed", result.message)
        self.assertIn("read-only evidence directory", result.message)
        self.assertEqual(result.measurements, {"vout": 1.65})

    def test_mkdir_failure_is_contained(self):
        log_dir = self.root / "corners" / "r3"
        real_mkdir = Path.mkdir

        def _mkdir(self_, *a, **kw):
            # run_point's own mkdir precedes the log write; the capture's
            # mkdir comes after it.
            if self_ == log_dir and any(log_dir.glob("*.log")):
                raise OSError(13, "permission denied")
            return real_mkdir(self_, *a, **kw)

        with self._stub_ngspice():
            with mock.patch.object(Path, "mkdir", _mkdir):
                result = runner.run_point(
                    self.tb, self.pdk, self.points[0], self.root / "w3",
                    log_dir=log_dir,
                )
        self.assertEqual(result.status, "error")
        self.assertIn("permission denied", result.message)

    def test_serial_and_parallel_grids_continue_past_the_failed_point(self):
        for jobs in (1, 2):
            with self.subTest(jobs=jobs):
                log_dir = self.root / "corners" / f"g{jobs}"
                bad = self.points[0].corner_id
                real = self.real_copy

                def _copy(src, dst, *a, **kw):
                    if Path(dst).name.startswith(bad):
                        raise OSError(28, "disk full")
                    return real(src, dst, *a, **kw)

                with self._stub_ngspice(), mock.patch.object(
                    runner.shutil, "copyfile", side_effect=_copy
                ), mock.patch.object(runner, "omp_env_overrides", return_value={}):
                    results = runner.run_grid(
                        self.tb, self.pdk, self.points, self.root / f"wg{jobs}",
                        jobs=jobs, log_dir=log_dir,
                    )
                self.assertEqual([r.status for r in results], ["error", "ok"])
                self.assertTrue(results[1].raw_files["jit.dat"].exists())

    def test_timeout_plus_retention_failure_discloses_both(self):
        log_dir = self.root / "corners" / "r5"

        def _run(cmd, **kwargs):
            (Path(kwargs["cwd"]) / "jit.dat").write_text("0 1\n")
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=1)

        with mock.patch.object(runner.subprocess, "run", side_effect=_run), \
                self._failing_copy():
            result = runner.run_point(
                self.tb, self.pdk, self.points[0], self.root / "w5",
                log_dir=log_dir, timeout_s=1,
            )
        self.assertEqual(result.status, "error")
        self.assertIn("timed out", result.message)
        self.assertIn("jit.dat", result.message)
        self.assertIn("disk full", result.message)

    def test_successful_capture_and_absent_file_are_unchanged(self):
        log_dir = self.root / "corners" / "r6"
        with self._stub_ngspice():
            ok = runner.run_point(
                self.tb, self.pdk, self.points[0], self.root / "w6", log_dir=log_dir
            )
        self.assertEqual(ok.status, "ok")
        self.assertTrue(ok.raw_files["jit.dat"].exists())
        self.assertEqual(ok.raw_files_missing, [])
        with self._stub_ngspice(write_raw=False):
            absent = runner.run_point(
                self.tb, self.pdk, self.points[0], self.root / "w7", log_dir=log_dir
            )
        self.assertEqual(absent.status, "ok")
        self.assertEqual(absent.raw_files_missing, ["jit.dat"])

    def test_later_phases_do_not_run_after_a_capture_failure(self):
        (self.tb_dir / "x.spice").write_text("v1 out 0 dc {vdd_val}\n")
        (self.tb_dir / "tb.json").write_text(json.dumps({
            "name": self.slug,
            "phases": {
                "a": {
                    "netlist": "x.spice",
                    "measure": {"vout": "v(out)"},
                    "raw_files": {"jit.dat": {"retain": True}},
                },
                "b": {"netlist": "x.spice", "measure": {"vb": "v(out)"}},
            },
        }))
        tb = testbench.load(self.tb_dir)
        with self._stub_ngspice("m_vout = 1\nm_vb = 2\n") as run, \
                self._failing_copy():
            result = runner.run_point(
                tb, self.pdk, self.points[0], self.root / "w8",
                log_dir=self.root / "corners" / "r8",
            )
        self.assertEqual(result.status, "error")
        self.assertEqual(run.call_count, 1)


class NonlinearMoscapGuardTests(unittest.TestCase):
    """#153/#926: one ngspice-47 release mis-expands this PDK's nonlinear-
    capacitance moscap family (a ``c=<expr>`` behavioral coefficient) into a
    malformed internal element ("unknown parameter (e9)"). The measured
    trigger (#926, 2026-11-14, both installed 47 builds on the reference
    host) is the ``m=`` multiplier on the instance line -- NOT ``.subckt``
    nesting, which the fixtures here previously asserted: in this repo's
    decks the two properties are perfectly correlated (every ``m=`` instance
    lives in a nested DUT export, every ``m=``-less one in a flat
    device-characterization deck), so no committed deck could have falsified
    the nesting story. Whether the resolved *binary* is affected cannot be
    read off the version banner either (the patched point build prints the
    same ``ngspice-47`` token), so the warnings take the capability probe's
    verdict (:mod:`harness.moscap_probe`) as a parameter and decide on it.
    These tests fix the gate matrix and the warning text with small fixtures
    -- no ngspice, no PDK required.
    """

    # The measured trigger: the family + an `m=` multiplier. Nesting is
    # irrelevant to the gate, so fixtures pair both shapes with both.
    NESTED_M = (
        ".subckt vco vctrl clk vdd vss\n"
        "xcdec1 vdd vss cap_nmos_03v3 c_width=50u c_length=50u m=1\n"
        ".ends\n"
    )
    FLAT_M = "xcn n_cn 0 cap_nmos_03v3 c_length=cl c_width=cw m=1\n"
    NESTED_NO_M = (
        ".subckt vco vctrl clk vdd vss\n"
        "xcdec1 vdd vss cap_nmos_03v3 c_width=50u c_length=50u\n"
        ".ends\n"
    )
    FLAT_NO_M = "xcn n_cn 0 cap_nmos_03v3 c_length=cl c_width=cw\n"
    NO_MOSCAP = "v1 in 0 dc 1\nr1 out in 1k\n"

    def _gate(self, *texts: str):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for i, text in enumerate(texts):
                path = Path(tmp) / f"s{i}.spice"
                path.write_text(text)
                paths.append(path)
            return runner.dut_uses_nonlinear_moscap(paths)

    def test_gate_matches_the_measured_trigger(self):
        """The measured trigger (#926) is family + `m=` -- nesting is
        irrelevant, so flat-with-`m=` matches too. `#926` measured a flat
        `m=1` instance FAILING on the broken build; the old nesting gate
        was silent about exactly that deck."""
        self.assertEqual(self._gate(self.FLAT_M), "cap_nmos_03v3")
        self.assertEqual(self._gate(self.NESTED_M), "cap_nmos_03v3")

    def test_gate_ignores_a_family_instance_without_a_multiplier(self):
        """#926 measured a nested instance WITHOUT `m=` loading cleanly on
        the broken build -- the old gate warned about exactly that deck."""
        self.assertIsNone(self._gate(self.NESTED_NO_M))
        self.assertIsNone(self._gate(self.FLAT_NO_M))

    def test_gate_ignores_lookalike_tokens(self):
        # `1m` is a value suffix, `cm=` starts m mid-word, and the family's
        # own .subckt definition line is not an instance of it.
        self.assertIsNone(self._gate("xc1 a b cap_nmos_03v3 c_width=1m\n"))
        self.assertIsNone(self._gate("xc1 a b cap_nmos_03v3 cm=1\n"))
        self.assertIsNone(
            self._gate(".subckt cap_nmos_03v3_b a b c_width=w m=1\n.ends\n")
        )

    def test_b_variant_and_case_insensitivity_match(self):
        text = ".SUBCKT loop_filter vctrl vss\nXCF1 nz vss CAP_NMOS_03V3_B c_width=87u c_length=87u m=1\n.ENDS\n"
        self.assertEqual(self._gate(text), "CAP_NMOS_03V3_B")

    def test_dut_uses_nonlinear_moscap_skips_unreadable_sources(self):
        self.assertIsNone(runner.dut_uses_nonlinear_moscap([Path("/no/such/file.spice")]))

    def test_dut_uses_nonlinear_moscap_scans_every_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            no_trigger = root / "cap_cv.spice"
            trigger = root / "vco.spice"
            no_trigger.write_text(self.FLAT_NO_M)
            trigger.write_text(self.NESTED_M)
            self.assertEqual(
                runner.dut_uses_nonlinear_moscap([no_trigger, trigger]), "cap_nmos_03v3"
            )

    def test_dut_warning_fires_only_on_a_failed_probe_with_the_trigger(self):
        with tempfile.TemporaryDirectory() as tmp:
            trigger = Path(tmp) / "vco.spice"
            trigger.write_text(self.NESTED_M)
            sources = [trigger]
            warning = runner.nonlinear_moscap_ngspice47_warning(
                "ngspice-47 : Circuit level simulation program", sources, False
            )
            self.assertIsNotNone(warning)
            self.assertIn("#153", warning)
            self.assertIn("unknown parameter (eN)", warning)
            self.assertIn("cap_nmos_03v3", warning)
            # A probe that loads, or cannot tell, is not a prediction of
            # failure -- no warning either way, whatever the version token.
            self.assertIsNone(
                runner.nonlinear_moscap_ngspice47_warning("ngspice-47", sources, True)
            )
            self.assertIsNone(
                runner.nonlinear_moscap_ngspice47_warning("ngspice-47", sources, None)
            )

    def test_dut_warning_silent_without_the_trigger_even_on_a_failed_probe(self):
        """A DUT that carries no `m=` instance of the family -- e.g.
        sim/devchar-passives' flat cap-CV decks -- must stay silent on every
        probe outcome."""
        for loads in (True, False, None):
            self.assertIsNone(
                self._dut_warning_with_fixture(self.FLAT_NO_M, loads)
            )
        self.assertIsNone(self._dut_warning_with_fixture(self.NO_MOSCAP, False))

    def _dut_warning_with_fixture(self, text, loads):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "dut.spice"
            source.write_text(text)
            return runner.nonlinear_moscap_ngspice47_warning(
                "ngspice-47 : Circuit level simulation program", [source], loads
            )

    def test_probe_is_the_authority_not_the_version_token(self):
        """#926: the patched point build prints the same `ngspice-47` banner
        as the broken one, so no version token may decide. An unparseable
        version string must not suppress a failed probe's warning, on either
        function."""
        self.assertIsNotNone(self._dut_warning_with_fixture(self.NESTED_M, False))
        self.assertIsNotNone(runner.ngspice47_advisory("some dev build", False))

    def test_version_only_advisory_fires_only_on_a_failed_probe(self):
        advisory = runner.ngspice47_advisory(
            "ngspice-47 : Circuit level simulation program", False
        )
        self.assertIsNotNone(advisory)
        self.assertIn("#153", advisory)
        self.assertIn("unknown parameter (eN)", advisory)
        self.assertIn("ngspice-46", advisory)
        self.assertIsNone(runner.ngspice47_advisory("ngspice-46", True))
        self.assertIsNone(runner.ngspice47_advisory("ngspice-46", None))
        # The probe is the authority: a failed probe fires on any version
        # token, including one that looks known-good.
        self.assertIsNotNone(runner.ngspice47_advisory("ngspice-46", False))


class MoscapProbeTests(unittest.TestCase):
    """#926: the capability probe's three verdicts, headless -- no ngspice
    and no PDK required. The probe deck's ``m=1`` is load-bearing (a deck
    without it loads cleanly on the broken build, #926's measured row 5, so
    a probe built that way would silence the warning permanently), so its
    composition is pinned here too.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pdk = fake_pdk(Path(self.tmp.name) / "gf180mcuD")
        # lru_cache persists across tests; every test starts and ends with
        # an empty cache so the at-most-once assertions below are exact.
        moscap_probe._loads_cached.cache_clear()
        self.addCleanup(moscap_probe._loads_cached.cache_clear)

    def test_probe_deck_carries_the_measured_trigger(self):
        deck = moscap_probe.probe_deck(self.pdk)
        self.assertIn("cap_nmos_03v3", deck)
        self.assertIn("m=1", deck)  # the measured trigger -- load-bearing
        self.assertIn(".subckt probe_wrap", deck)  # superset of the real DUT
        self.assertIn("moscap_typical", deck)
        self.assertIn(str(self.pdk.model_lib), deck)
        self.assertIn(moscap_probe.MARKER, deck)

    def test_verdict_of_the_three_outcomes(self):
        self.assertTrue(moscap_probe.verdict_of(f"op done\n{moscap_probe.MARKER}\n"))
        self.assertFalse(
            moscap_probe.verdict_of("Error on line 4 or its substitute:\n unknown parameter (e9)")
        )
        self.assertIsNone(moscap_probe.verdict_of(""))
        self.assertIsNone(moscap_probe.verdict_of("Error: could not open include file"))

    def test_regression_signature_wins_over_the_marker(self):
        both = f"{moscap_probe.MARKER}\nunknown parameter (e9)\n"
        self.assertFalse(moscap_probe.verdict_of(both))

    def test_override_env_selects_the_verdict_without_probing(self):
        with mock.patch.object(moscap_probe, "_run_probe") as run_probe:
            for value, expected in (
                ("loads", True),
                ("malformed", False),
                ("unknown", None),
                ("MALFORMED", False),  # case-insensitive
                ("  loads  ", True),  # surrounding whitespace tolerated
                ("garbage", None),  # unrecognized abstains rather than guesses
            ):
                self.assertEqual(
                    moscap_probe.nonlinear_moscap_loads(
                        self.pdk, env={moscap_probe.PROBE_OVERRIDE_ENV: value}
                    ),
                    expected,
                    value,
                )
            run_probe.assert_not_called()

    def test_probe_runs_at_most_once_per_process(self):
        """AC: the probe adds no simulator invocation per grid point -- the
        verdict is memoized on the resolved binary + PDK, whatever the
        grid size."""
        with mock.patch.object(moscap_probe, "_run_probe", return_value=True) as run_probe, \
            mock.patch.object(runner, "ngspice_executable", return_value="/usr/bin/ngspice"):
            for _ in range(5):
                self.assertTrue(moscap_probe.nonlinear_moscap_loads(self.pdk, env={}))
            run_probe.assert_called_once()
            # A different PDK is a different cache entry, probed separately.
            other = fake_pdk(Path(self.tmp.name) / "other")
            self.assertTrue(moscap_probe.nonlinear_moscap_loads(other, env={}))
            self.assertEqual(run_probe.call_count, 2)

    def test_missing_ngspice_abstains_without_invoking_anything(self):
        with mock.patch.object(runner, "ngspice_executable", return_value=None), \
            mock.patch.object(moscap_probe.execution.LocalBackend, "run_deck") as run_deck:
            self.assertIsNone(moscap_probe.nonlinear_moscap_loads(self.pdk, env={}))
            run_deck.assert_not_called()

    def test_probe_timeout_is_inconclusive_not_a_failure(self):
        timed_out = moscap_probe.execution.DeckRun(
            output="partial output", returncode=-1, seconds=1.0, timed_out=True
        )
        with mock.patch.object(runner, "ngspice_executable", return_value="/usr/bin/ngspice"), \
            mock.patch.object(
                moscap_probe.execution.LocalBackend, "run_deck", return_value=timed_out
            ):
            self.assertIsNone(moscap_probe.nonlinear_moscap_loads(self.pdk, env={}))

    def test_backend_output_shapes_classify_to_the_three_verdicts(self):
        cases = [
            (f"banner\n{moscap_probe.MARKER}\n", True),
            ("Error on line 4 or its substitute:\n unknown parameter (e9)\n", False),
            ("Error: could not open include file\n", None),
        ]
        for output, expected in cases:
            run = moscap_probe.execution.DeckRun(output=output, returncode=0, seconds=0.1)
            with mock.patch.object(
                runner, "ngspice_executable", return_value="/usr/bin/ngspice"
            ), mock.patch.object(
                moscap_probe.execution.LocalBackend, "run_deck", return_value=run
            ):
                # Same PDK every iteration: drop the per-process memo between
                # cases so each really runs the (mocked) probe.
                moscap_probe._loads_cached.cache_clear()
                self.assertEqual(moscap_probe.nonlinear_moscap_loads(self.pdk, env={}), expected)


class CheckEnvTests(unittest.TestCase):
    """#268/#926: ``--check-env`` must never print an unqualified ``OK`` when
    the resolved ngspice cannot expand the PDK's nonlinear moscap family --
    but the verdict is the capability probe's, not the version token's (the
    patched ngspice-47 point build prints the same banner as the broken
    one). Pins all three probe outcomes: the generic advisory path (no
    experiment argument) and the DUT-aware path (an experiment argument
    reuses ``nonlinear_moscap_ngspice47_warning`` for a precise verdict).
    """

    def _check_env(self, version, experiment=None, ngspice_exe="/usr/bin/ngspice",
                   loads=True, find_pdk_raises=False):
        buf = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            # A real (if fake) PDK, so the assertions below isolate the
            # moscap advisory's own exit status rather than a PdkNotFound
            # this test has nothing to do with (#268 only touches the
            # ngspice half of --check-env).
            pdk = fake_pdk(Path(tmp))
            find_patch = (
                mock.patch.object(cli, "find_pdk", side_effect=PdkNotFound("no pdk"))
                if find_pdk_raises
                else mock.patch.object(cli, "find_pdk", return_value=pdk)
            )
            with mock.patch.object(runner, "ngspice_version", return_value=version), \
                mock.patch.object(runner, "ngspice_executable", return_value=ngspice_exe), \
                find_patch, \
                mock.patch.object(cli.moscap_probe, "nonlinear_moscap_loads", return_value=loads), \
                mock.patch.dict(os.environ, {"SIM_NGSPICE_BIN": "/no/such/pin/ngspice"}), \
                contextlib.redirect_stdout(buf):
                status = cli.cmd_check_env(experiment)
        return status, buf.getvalue()

    def test_failed_probe_warns_with_the_actionable_text(self):
        status, out = self._check_env("ngspice-47 : Circuit level simulation program", loads=False)
        self.assertIn("ngspice : WARN", out)
        self.assertNotIn("ngspice : OK", out)
        self.assertIn("#153", out)
        self.assertIn("unknown parameter (eN)", out)
        self.assertIn("ngspice-46", out)
        self.assertEqual(status, cli.EXIT_OK)  # advisory only, never a block

    def test_probe_pass_is_a_plain_ok_on_the_same_banner(self):
        """AC: on a build that loads the family -- indistinguishable from the
        broken one by banner -- no warning is printed."""
        status, out = self._check_env("ngspice-47 : Circuit level simulation program", loads=True)
        self.assertEqual(status, cli.EXIT_OK)
        self.assertIn("ngspice : OK", out)
        self.assertNotIn("WARN", out)
        self.assertNotIn("#153", out)
        self.assertNotIn("expected to fail", out)

    def test_inconclusive_probe_says_so_and_exits_ok(self):
        status, out = self._check_env("ngspice-47 : Circuit level simulation program", loads=None)
        self.assertEqual(status, cli.EXIT_OK)
        self.assertIn("ngspice : OK", out)
        self.assertIn("could not tell", out)
        self.assertNotIn("WARN", out)
        self.assertNotIn("expected to fail", out)

    def test_missing_pdk_is_an_inconclusive_probe_not_an_extra_error(self):
        """The probe needs the PDK; without one it abstains (the PDK block
        below still reports its own MISSING and its own exit status)."""
        status, out = self._check_env("ngspice-47", loads=False, find_pdk_raises=True)
        self.assertIn("ngspice : OK", out)
        self.assertIn("could not run", out)
        self.assertNotIn("#153", out)

    def test_failed_probe_with_a_moscap_dut_names_the_family(self):
        """``vco-tuning-range`` composes ``design/netlist/vco.spice``, which
        instantiates ``cap_nmos_03v3`` with `m=1` inside ``.subckt vco`` --
        a real, committed instance of the measured trigger -- so the
        DUT-aware path must name that family rather than only the generic
        advisory."""
        status, out = self._check_env("ngspice-47", experiment="vco-tuning-range", loads=False)
        self.assertEqual(status, cli.EXIT_OK)
        self.assertIn("ngspice : WARN", out)
        self.assertIn("#153", out)
        self.assertIn("cap_nmos_03v3", out)

    def test_passing_probe_with_a_moscap_dut_is_a_plain_ok(self):
        """The inverted version of the old version-keyed expectation: the
        same experiment now reports OK when the probe passes."""
        status, out = self._check_env("ngspice-47", experiment="vco-tuning-range", loads=True)
        self.assertEqual(status, cli.EXIT_OK)
        self.assertIn("ngspice : OK", out)
        self.assertNotIn("WARN", out)

    def test_failed_probe_on_an_experiment_without_the_family_still_warns(self):
        """``harness-selftest``'s DUT carries no moscap at all, but a binary
        that cannot expand the family is worth naming on any --check-env --
        the generic advisory is the fallback, as it was under the
        version-keyed behavior."""
        status, out = self._check_env("ngspice-47", experiment="harness-selftest", loads=False)
        self.assertEqual(status, cli.EXIT_OK)
        self.assertIn("ngspice : WARN", out)
        self.assertIn("#153", out)

    def test_pin_awareness_reports_the_259_discipline(self):
        """#268 suggested-fix item 3: report whether SIM_NGSPICE_BIN /
        ~/.local/bin/ngspice resolved, so a silent PATH fall-through to an
        unpinned build is visible."""
        _, out = self._check_env("ngspice-46", ngspice_exe="/opt/homebrew/bin/ngspice")
        self.assertIn("pin", out)
        self.assertIn("/no/such/pin/ngspice", out)
        self.assertIn("#259", out)


class RunGridResultPathTests(unittest.TestCase):
    """``run_grid`` treats a point taken from ``replay`` (#973) and a point it
    ran the same way once the result exists: stored by grid index, reported
    through ``on_result`` from the worker that produced it, and returned.

    ``run_point`` is replaced, so nothing here needs a deck, a PDK or ngspice:
    the subject is the dispatch around it, for every mix of the two sources.
    """

    WORKERS = (1, 3)

    def setUp(self):
        self.points = corners.build_grid(
            corners.resolve_corners(["typical"]), (-40.0, 27.0, 125.0), [3.3]
        )
        self.assertEqual(len(self.points), 3)
        self.ids = [point.corner_id for point in self.points]
        self.tb, self.pdk, self.backend = object(), object(), mock.Mock()
        self.backend.name = "local"
        self.workdir, self.log_dir = Path("work"), Path("logs")
        self.omp_env = {"OMP_NUM_THREADS": "1"}

    def _replayed(self, *indexes):
        return {
            self.ids[i]: runner.PointResult(
                point=self.points[i], status="ok", replayed=True
            )
            for i in indexes
        }

    def _grid(self, jobs, replay, on_result=None, run_point=None):
        """Run the grid over a stand-in ``run_point``; returns what
        ``run_grid`` returned and the stand-in's own call record."""

        def fresh(tb, pdk, point, workdir, **kwargs):
            return runner.PointResult(point=point, status="ok")

        with mock.patch.object(
            runner, "run_point", side_effect=run_point or fresh
        ) as ran, mock.patch.object(
            runner, "omp_env_overrides", return_value=self.omp_env
        ):
            results = runner.run_grid(
                self.tb, self.pdk, self.points, self.workdir, jobs=jobs,
                timeout_s=7, on_result=on_result, log_dir=self.log_dir,
                backend=self.backend, replay=replay,
            )
        return results, ran

    def test_every_point_is_reported_once_and_only_missing_points_run(self):
        shapes = {
            "absent": (None, ()),
            "empty": ({}, ()),
            "partial": (None, (1,)),
            "full": (None, (0, 1, 2)),
        }
        for jobs in self.WORKERS:
            for shape, (replay, indexes) in shapes.items():
                with self.subTest(jobs=jobs, replay=shape):
                    if indexes:
                        replay = self._replayed(*indexes)
                    reported = []
                    results, ran = self._grid(jobs, replay, reported.append)

                    self.assertEqual(
                        [r.point.corner_id for r in results], self.ids,
                        "results come back in grid order",
                    )
                    self.assertCountEqual(
                        [id(r) for r in reported], [id(r) for r in results],
                        "each returned result reached the callback exactly once",
                    )
                    for i, result in enumerate(results):
                        self.assertEqual(result.replayed, i in indexes)
                        if i in indexes:
                            self.assertIs(result, replay[self.ids[i]])
                    fresh = [p for i, p in enumerate(self.points) if i not in indexes]
                    self.assertCountEqual(
                        ran.call_args_list,
                        [
                            mock.call(
                                self.tb, self.pdk, point, self.workdir,
                                timeout_s=7, log_dir=self.log_dir,
                                omp_env=self.omp_env, backend=self.backend,
                            )
                            for point in fresh
                        ],
                        "a replayed point makes no run_point call; every "
                        "other point makes one, with the grid's arguments",
                    )

    def test_a_grid_without_a_callback_returns_both_sources_in_grid_order(self):
        for jobs in self.WORKERS:
            with self.subTest(jobs=jobs):
                replay = self._replayed(0, 2)
                results, ran = self._grid(jobs, replay)
                self.assertEqual([r.point.corner_id for r in results], self.ids)
                self.assertEqual([r.replayed for r in results], [True, False, True])
                self.assertEqual(ran.call_count, 1)

    def test_a_serial_grid_reports_each_point_before_the_next_one_starts(self):
        """Progress -- and the per-point evidence upload that rides on it --
        must not wait for the rest of the grid, whichever source the point
        came from."""
        events = []

        def fresh(tb, pdk, point, workdir, **kwargs):
            events.append(("run", point.corner_id))
            return runner.PointResult(point=point, status="ok")

        self._grid(
            1, self._replayed(1),
            on_result=lambda r: events.append(("reported", r.point.corner_id)),
            run_point=fresh,
        )
        first, second, third = self.ids
        self.assertEqual(
            events,
            [
                ("run", first), ("reported", first),
                ("reported", second),
                ("run", third), ("reported", third),
            ],
        )

    def test_a_parallel_grid_reports_from_the_worker_that_produced_the_point(self):
        caller = threading.get_ident()
        ran_on, reported_on = {}, {}

        def fresh(tb, pdk, point, workdir, **kwargs):
            ran_on[point.corner_id] = threading.get_ident()
            return runner.PointResult(point=point, status="ok")

        def report_thread(result):
            reported_on[result.point.corner_id] = threading.get_ident()

        self._grid(3, self._replayed(1), on_result=report_thread, run_point=fresh)

        self.assertEqual(sorted(reported_on), sorted(self.ids))
        self.assertEqual(sorted(ran_on), sorted([self.ids[0], self.ids[2]]))
        for corner_id, thread in reported_on.items():
            with self.subTest(corner_id=corner_id):
                self.assertNotEqual(
                    thread, caller, "reported from the calling thread, not a worker"
                )
                if corner_id in ran_on:
                    self.assertEqual(thread, ran_on[corner_id])

    def test_an_exception_from_the_callback_propagates_for_either_source(self):
        """The CLI's fail-closed upload (#1048) raises out of the callback and
        relies on ``run_grid`` letting it through."""

        class Refused(Exception):
            pass

        for jobs in self.WORKERS:
            for source, failing in (("replayed", 1), ("fresh", 2)):
                with self.subTest(jobs=jobs, source=source):
                    reported = []

                    def report_or_refuse(result):
                        if result.point.corner_id == self.ids[failing]:
                            raise Refused(result.point.corner_id)
                        reported.append(result.point.corner_id)

                    with self.assertRaises(Refused) as caught:
                        self._grid(jobs, self._replayed(1), report_or_refuse)
                    self.assertEqual(str(caught.exception), self.ids[failing])
                    if jobs == 1:
                        self.assertEqual(
                            reported, self.ids[:failing],
                            "a serial grid stops at the point whose report raised",
                        )

    def test_an_exception_from_run_point_propagates(self):
        def broken(tb, pdk, point, workdir, **kwargs):
            raise runner.NgspiceMissing("ngspice not found on PATH")

        for jobs in self.WORKERS:
            with self.subTest(jobs=jobs):
                reported = []
                with self.assertRaises(runner.NgspiceMissing):
                    self._grid(
                        jobs, self._replayed(0),
                        on_result=lambda r: reported.append(r.point.corner_id),
                        run_point=broken,
                    )
                if jobs == 1:
                    self.assertEqual(reported, [self.ids[0]])


class CliPartialGridRecoveryTests(ManifestFixture):
    """#271: an unexpected exception escaping ``runner.run_grid`` inside
    ``cli.run()`` must still mint a record from whatever points completed,
    rather than losing them via ``main()``'s top-level handler (which only
    ever caught the intentionally-narrow set of expected exceptions, never
    this one).
    """

    def setUp(self):
        super().setUp()
        self.write({"measure": {"vout": "v(out)"}})
        self.pdk = fake_pdk(self.root / "gf180mcuD")

    def _args(self, *extra):
        return cli.build_parser().parse_args(
            [
                self.slug,
                "--corners", "typical",
                "--temps", "27", "125",
                "--supply-tol", "0",
                "--subset-reason", "unit test: exercising the partial-grid recovery path",
                "--quiet",
                *extra,
            ]
        )

    def _run_cli(self, fake_run_grid, *extra):
        buf_out, buf_err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "find_pdk", return_value=self.pdk), \
             mock.patch.object(runner, "ngspice_version", return_value="ngspice-46"), \
             mock.patch.object(report, "klt_env_provenance_lines",
                               return_value=["host: host-00000000"]), \
             mock.patch.object(runner, "run_grid", side_effect=fake_run_grid), \
             mock.patch.object(cli, "SIM_DIR", self.root), \
             contextlib.redirect_stdout(buf_out), contextlib.redirect_stderr(buf_err):
            status = cli.run(self._args(*extra))
        return status, buf_out.getvalue(), buf_err.getvalue()

    def test_an_exception_out_of_run_grid_still_mints_a_partial_record(self):
        def fake_run_grid(
            tb, pdk, points, workdir, jobs=1, timeout_s=300, on_result=None,
            log_dir=None, backend=None, replay=None,
        ):
            self.assertEqual(len(points), 2)
            first = runner.PointResult(point=points[0], status="ok", measurements={"vout": 1.65})
            if on_result:
                on_result(first)
            raise OSError(2, "No such file or directory", "simulated mid-run fault")

        status, _, err = self._run_cli(fake_run_grid)

        self.assertEqual(status, cli.EXIT_SIM_ERROR)
        self.assertIn("simulated mid-run fault", err)
        record_files = list((self.root / self.slug / "records").glob("*.md"))
        self.assertEqual(len(record_files), 1, "the completed point must still be minted")
        text = record_files[0].read_text()
        self.assertIn("PARTIAL RUN", text)
        self.assertIn("1/2", text)
        self.assertIn("**Overall: ERROR**", text)

    def test_an_aborted_run_with_supersedes_writes_no_record(self):
        """A partial record naming --supersedes could pass for a full re-take,
        so none is minted; the exit is non-zero and logs stay in place."""

        def fake_run_grid(
            tb, pdk, points, workdir, jobs=1, timeout_s=300, on_result=None,
            log_dir=None, backend=None, replay=None,
        ):
            first = runner.PointResult(point=points[0], status="ok", measurements={"vout": 1.65})
            if on_result:
                on_result(first)
            raise OSError(2, "No such file or directory", "simulated capacity abort")

        status, _, err = self._run_cli(fake_run_grid, "--supersedes", "20260101T000000Z-abc")

        self.assertEqual(status, cli.EXIT_ENVIRONMENT)
        self.assertIn("simulated capacity abort", err)
        self.assertIn("1/2", err)
        self.assertIn("--supersedes", err)
        self.assertEqual(list((self.root / self.slug / "records").glob("*.md")), [])

    def test_ngspice_missing_is_unaffected_and_still_fails_fast(self):
        """The broadened net must not swallow NgspiceMissing -- no environment
        means no point could have meaningfully run, so there is nothing
        partial to salvage."""

        def fake_run_grid(*args, **kwargs):
            raise runner.NgspiceMissing("ngspice not found on PATH")

        status, _, _ = self._run_cli(fake_run_grid)
        self.assertEqual(status, cli.EXIT_ENVIRONMENT)
        self.assertFalse((self.root / self.slug / "records").exists())


class CliRecordReservationTests(ManifestFixture):
    """#720: the CLI reserves the record id before any point runs, and only
    when the invocation can produce evidence."""

    def setUp(self):
        super().setUp()
        self.write({"measure": {"vout": "v(out)"}})
        self.pdk = fake_pdk(self.root / "gf180mcuD")
        self.experiment = self.root / self.slug
        self.seen = {}

    def _args(self, *extra):
        return cli.build_parser().parse_args(
            [
                self.slug,
                "--corners", "typical",
                "--temps", "27",
                "--supply-tol", "0",
                "--subset-reason", "unit test: exercising record-id reservation",
                "--quiet",
                *extra,
            ]
        )

    def _fake_run_grid(self, tb, pdk, points, workdir, jobs=1, timeout_s=300,
                       on_result=None, log_dir=None, backend=None, replay=None):
        # What exists on disk at the moment the first point would start.
        self.seen = {
            "workdir": workdir.is_dir(),
            "log_dir": log_dir,
            "log_dir_exists": log_dir is not None and log_dir.is_dir(),
            "ownership": (workdir / report.RESERVATION_FILE).is_file(),
        }
        results = [runner.PointResult(point=p, status="ok", measurements={"vout": 1.65})
                   for p in points]
        for r in results:
            if on_result:
                on_result(r)
        return results

    def _run_cli(self, args, run_grid=None, backend=None):
        buf_out, buf_err = io.StringIO(), io.StringIO()
        patches = [
            mock.patch.object(cli, "find_pdk", return_value=self.pdk),
            mock.patch.object(runner, "ngspice_version", return_value="ngspice-46"),
            mock.patch.object(report, "klt_env_provenance_lines",
                              return_value=["host: host-00000000"]),
            mock.patch.object(runner, "run_grid", side_effect=run_grid or self._fake_run_grid),
            mock.patch.object(cli, "SIM_DIR", self.root),
        ]
        if backend is not None:
            patches.append(mock.patch.object(cli, "build_backend", return_value=backend))
        with contextlib.ExitStack() as stack:
            for patch in patches:
                stack.enter_context(patch)
            stack.enter_context(contextlib.redirect_stdout(buf_out))
            stack.enter_context(contextlib.redirect_stderr(buf_err))
            status = cli.run(args)
        return status, buf_out.getvalue(), buf_err.getvalue()

    def test_a_recording_run_reserves_before_the_first_point(self):
        status, _, err = self._run_cli(self._args())
        self.assertEqual(status, cli.EXIT_OK, err)
        self.assertTrue(self.seen["workdir"])
        self.assertTrue(self.seen["log_dir_exists"])
        self.assertTrue(self.seen["ownership"])
        record_id = self.seen["log_dir"].name
        self.assertTrue((self.experiment / report.RECORDS_DIR / f"{record_id}.md").is_file())
        # published: the ownership file is released, the evidence stays
        self.assertFalse(
            (self.experiment / report.WORK_DIR / record_id / report.RESERVATION_FILE).exists()
        )
        self.assertNotIn("stays reserved", err)

    def test_a_no_write_run_reserves_no_evidence_id(self):
        status, _, err = self._run_cli(self._args("--no-write"))
        self.assertEqual(status, cli.EXIT_OK, err)
        self.assertIsNone(self.seen["log_dir"])
        self.assertFalse(self.seen["ownership"])
        self.assertFalse((self.experiment / report.CORNERS_DIR).exists())
        self.assertFalse((self.experiment / report.RECORDS_DIR).exists())
        self.assertFalse(list((self.experiment / report.WORK_DIR).glob(f"*/{report.RESERVATION_FILE}")))

    def test_a_batch_plan_reserves_no_evidence_id(self):
        backend = mock.Mock()
        backend.name = "batch"
        with mock.patch.object(cli, "print_batch_plan", return_value=cli.EXIT_OK) as plan:
            status, _, _ = self._run_cli(self._args(), backend=backend)
        self.assertEqual(status, cli.EXIT_OK)
        plan.assert_called_once()
        self.assertFalse((self.experiment / report.CORNERS_DIR).exists())
        self.assertFalse(list((self.experiment / report.WORK_DIR).glob(f"*/{report.RESERVATION_FILE}")))

    def test_an_unpublished_run_says_its_id_stays_reserved(self):
        def missing(*args, **kwargs):
            raise runner.NgspiceMissing("ngspice not found on PATH")

        status, _, err = self._run_cli(self._args(), run_grid=missing)
        self.assertEqual(status, cli.EXIT_ENVIRONMENT)
        self.assertIn("stays reserved", err)
        ownership = list((self.experiment / report.WORK_DIR).glob(f"*/{report.RESERVATION_FILE}"))
        self.assertEqual(len(ownership), 1)

    def test_an_earlier_interrupted_reservation_is_reported_not_reused(self):
        earlier = report.reserve_record_id(
            SIM_DIR, self.experiment,
            datetime.datetime(2026, 7, 29, 15, 30, 0, tzinfo=datetime.timezone.utc),
            git={"commit": "f" * 40, "short": "fffffff"},
        )
        (earlier.log_dir / "typical_27c_3.3v.log").write_text("half a run\n")
        info = json.loads(earlier.ownership_path.read_text())
        info["pid"] = _dead_pid()
        earlier.ownership_path.write_text(json.dumps(info))

        status, _, err = self._run_cli(self._args())
        self.assertEqual(status, cli.EXIT_OK, err)
        self.assertIn(earlier.record_id, err)
        self.assertIn("interrupted", err)
        self.assertNotEqual(self.seen["log_dir"].name, earlier.record_id)
        self.assertEqual((earlier.log_dir / "typical_27c_3.3v.log").read_text(), "half a run\n")


class CliResumeTests(ManifestFixture):
    """#973: ``--resume`` re-adopts an interrupted reservation and replays
    its completed points from their per-point logs; every other reservation
    state is refused by name; a resumed run mints one full record that
    discloses the resume, and the ``--supersedes`` partial-mint refusal is
    untouched.
    """

    #: Shaped like raw ngspice output: the ``let``-measure print the parser
    #: reads, plus a banner for ``simulator_of`` to find.
    LOG_TEXT = "ngspice-46\n\nm_vout = 1.6500000000e+00\n"

    def setUp(self):
        super().setUp()
        self.write({"measure": {"vout": "v(out)"}})
        self.pdk = fake_pdk(self.root / "gf180mcuD")
        self.experiment = self.root / self.slug
        self.tb = testbench.load(self.tb_dir)

    def _points(self, temps=(27.0, 125.0)):
        return corners.build_sweep_grid(
            corners.resolve_corners(["typical"]),
            list(temps),
            corners.supply_points(3.3, 0.0),
            axes=self.tb.sweeps,
            blocks=self.tb.grid_blocks,
            axis_filter={},
        )

    def _reserve(self, points, fingerprint="default"):
        kwargs = {}
        if fingerprint == "default":
            kwargs["grid_fingerprint"] = report.grid_fingerprint(self.tb, points)
        elif fingerprint is not None:
            kwargs["grid_fingerprint"] = fingerprint
        return report.reserve_record_id(
            self.root, self.experiment,
            datetime.datetime(2026, 11, 15, 19, 42, 0, tzinfo=datetime.timezone.utc),
            git={"commit": "f" * 40, "short": "fffffff"},
            **kwargs,
        )

    @staticmethod
    def _set_ownership(reservation, **changes):
        info = json.loads(reservation.ownership_path.read_text())
        info.update(changes)
        reservation.ownership_path.write_text(json.dumps(info))

    def _interrupt(self, reservation):
        self._set_ownership(reservation, pid=_dead_pid())

    def _args(self, *extra, quiet=True):
        argv = [
            self.slug,
            "--corners", "typical",
            "--temps", "27", "125",
            "--supply-tol", "0",
            "--subset-reason", "unit test: exercising --resume",
        ]
        if quiet:
            argv.append("--quiet")
        argv.extend(extra)
        return cli.build_parser().parse_args(argv)

    def _run(self, args, run_grid=None, backend=None):
        buf_out, buf_err = io.StringIO(), io.StringIO()
        patches = [
            mock.patch.object(cli, "find_pdk", return_value=self.pdk),
            mock.patch.object(runner, "ngspice_version", return_value="ngspice-46"),
            mock.patch.object(report, "klt_env_provenance_lines",
                              return_value=["host: host-00000000"]),
            mock.patch.object(cli, "SIM_DIR", self.root),
        ]
        if run_grid is not None:
            patches.append(mock.patch.object(runner, "run_grid", side_effect=run_grid))
        if backend is not None:
            patches.append(mock.patch.object(cli, "build_backend", return_value=backend))
        with contextlib.ExitStack() as stack:
            for patch in patches:
                stack.enter_context(patch)
            stack.enter_context(contextlib.redirect_stdout(buf_out))
            stack.enter_context(contextlib.redirect_stderr(buf_err))
            status = cli.run(args)
        return status, buf_out.getvalue(), buf_err.getvalue()

    @staticmethod
    def _never_backend():
        """A backend whose every deck invocation is a test failure."""
        backend = mock.Mock()
        backend.name = "local"
        backend.describe.return_value = {"backend": "local"}
        backend.run_deck.side_effect = AssertionError(
            "backend called for a replayed point"
        )
        return backend

    @staticmethod
    def _rerun_backend():
        """A backend that 'simulates' a passing point for every deck."""
        backend = mock.Mock()
        backend.name = "local"
        backend.describe.return_value = {"backend": "local"}

        def run_deck(deck_path, rundir, timeout_s, env=None):
            return execution.DeckRun(
                output="ngspice-46\nm_vout = 1.2340000000e+00\n",
                returncode=0,
                seconds=1.0,
                host="host-run",
            )

        backend.run_deck.side_effect = run_deck
        return backend

    def _record_text(self, record_id):
        path = self.experiment / report.RECORDS_DIR / f"{record_id}.md"
        return path.read_text() if path.is_file() else None

    def test_a_complete_log_is_replayed_without_a_backend_call(self):
        points = self._points()
        reservation = self._reserve(points)
        for point in points:
            (reservation.log_dir / f"{point.corner_id}.log").write_text(self.LOG_TEXT)
        self._interrupt(reservation)

        backend = self._never_backend()
        status, out, err = self._run(
            self._args("--resume", reservation.record_id, quiet=False), backend=backend
        )

        self.assertEqual(status, cli.EXIT_OK, err)
        backend.run_deck.assert_not_called()
        self.assertIn(
            "2 point(s) replayed from the earlier attempt's logs, 0 re-run", out
        )
        self.assertIn("[replayed from earlier attempt]", out)
        text = self._record_text(reservation.record_id)
        self.assertIsNotNone(text, "a resumed run that completes mints its record")
        self.assertIn("**Resumed run**", text)
        self.assertIn("Attempt 1: started", text)
        self.assertIn("Attempt 2 (this record): started", text)
        self.assertIn("describe the FINAL attempt only", text)
        self.assertIn("PASS (replayed)", text)
        # Published: the ownership file is released, the adoption lock is gone.
        work = self.experiment / report.WORK_DIR / reservation.record_id
        self.assertFalse((work / report.RESERVATION_FILE).exists())
        self.assertFalse((work / report.RESUME_LOCK_DIR).exists())

    def test_a_batch_attempt_resumed_locally_leaves_replayed_points_unattributed(self):
        """#973: the replay host comes from attempt 1's argv, not the
        resuming invocation's. Adoption overwrites the ownership file's
        top-level argv with ``sys.argv`` of the attempt doing the resuming
        -- which is always local, since ``--resume`` refuses off-host
        backends -- so the top level can never witness attempt 1's batch
        choice. A batch attempt's logs must stay unattributed rather than
        being stamped with the recording host: that stamp would suppress
        the ``Execution hosts`` disclosure entirely and the record would
        claim every point ran where the record was minted.
        """
        points = self._points()
        reservation = self._reserve(points)
        self._set_ownership(
            reservation,
            argv=["sim/run_corners.py", self.slug, "--backend", "batch",
                  "--batch-apply"],
        )
        for point in points:
            (reservation.log_dir / f"{point.corner_id}.log").write_text(self.LOG_TEXT)
        self._interrupt(reservation)

        backend = self._never_backend()
        status, out, err = self._run(
            self._args("--resume", reservation.record_id), backend=backend
        )

        self.assertEqual(status, cli.EXIT_OK, err)
        backend.run_deck.assert_not_called()
        text = self._record_text(reservation.record_id)
        self.assertIsNotNone(text)
        self.assertIn(
            "Execution hosts: 2 point(s) across 0 named execution host(s)"
            " -- unattributed (2)",
            text,
        )

    def test_a_mixed_backend_attempt_history_leaves_replayed_points_unattributed(self):
        """#973: with more than two attempts the replayed logs may come from
        any earlier attempt, and one ``replay_host`` cannot describe a
        history that switched backends -- the conservative reading is
        unattributed unless every earlier attempt ran local.
        """
        points = self._points()
        reservation = self._reserve(points)
        self._set_ownership(
            reservation,
            attempts=[
                {"started_utc": "2026-11-15T19:42:00+00:00",
                 "argv": ["sim/run_corners.py", self.slug,
                          "--backend", "batch", "--batch-apply"]},
                {"started_utc": "2026-11-15T20:10:00+00:00",
                 "argv": ["sim/run_corners.py", self.slug,
                          "--resume", reservation.record_id],
                 "resumed": True},
            ],
        )
        for point in points:
            (reservation.log_dir / f"{point.corner_id}.log").write_text(self.LOG_TEXT)
        self._interrupt(reservation)

        backend = self._never_backend()
        status, out, err = self._run(
            self._args("--resume", reservation.record_id), backend=backend
        )

        self.assertEqual(status, cli.EXIT_OK, err)
        text = self._record_text(reservation.record_id)
        self.assertIsNotNone(text)
        self.assertIn("Attempt 3 (this record): started", text)
        self.assertIn(
            "Execution hosts: 2 point(s) across 0 named execution host(s)"
            " -- unattributed (2)",
            text,
        )

    def test_an_all_local_attempt_history_keeps_the_recording_host_attribution(self):
        """#973: every earlier attempt local -- the replayed points ran on
        the recording host, so the single-host ``Execution hosts`` line
        stays suppressed exactly as for a never-interrupted run.
        """
        points = self._points()
        reservation = self._reserve(points)
        self._set_ownership(
            reservation,
            attempts=[
                {"started_utc": "2026-11-15T19:42:00+00:00",
                 "argv": ["sim/run_corners.py", self.slug]},
                {"started_utc": "2026-11-15T20:10:00+00:00",
                 "argv": ["sim/run_corners.py", self.slug,
                          "--resume", reservation.record_id],
                 "resumed": True},
            ],
        )
        for point in points:
            (reservation.log_dir / f"{point.corner_id}.log").write_text(self.LOG_TEXT)
        self._interrupt(reservation)

        backend = self._never_backend()
        status, out, err = self._run(
            self._args("--resume", reservation.record_id), backend=backend
        )

        self.assertEqual(status, cli.EXIT_OK, err)
        text = self._record_text(reservation.record_id)
        self.assertIsNotNone(text)
        self.assertIn("Attempt 3 (this record): started", text)
        self.assertNotIn("Execution hosts", text)

    def test_an_incomplete_log_is_re_run_not_replayed(self):
        points = self._points()
        reservation = self._reserve(points)
        # Point 1 completed in the earlier attempt; point 2's log is missing
        # the declared measurement entirely.
        (reservation.log_dir / f"{points[0].corner_id}.log").write_text(self.LOG_TEXT)
        (reservation.log_dir / f"{points[1].corner_id}.log").write_text("m_other = 9.9\n")
        self._interrupt(reservation)

        backend = self._rerun_backend()
        status, out, err = self._run(
            self._args("--resume", reservation.record_id, quiet=False), backend=backend
        )

        self.assertEqual(status, cli.EXIT_OK, err)
        self.assertEqual(backend.run_deck.call_count, 1, "only the incomplete point re-runs")
        self.assertIn(
            "1 point(s) replayed from the earlier attempt's logs, 1 re-run", out
        )
        text = self._record_text(reservation.record_id)
        self.assertIn("PASS (replayed)", text)
        self.assertEqual(text.count("PASS (replayed)"), 1)

    def test_a_timeout_or_truncated_log_is_never_replayed(self):
        points = self._points()
        bad_logs = {
            "timeout banner": (
                "TIMEOUT after 300s\n--- partial simulator output ---\n"
                "m_vout = 1.6500000000e+00\n"
            ),
            "truncated exponent": "m_vout = 1.65e+",
            "empty": "",
        }
        for label, text in bad_logs.items():
            with self.subTest(log=label):
                reservation = self._reserve(self._points())
                for point in points:
                    (reservation.log_dir / f"{point.corner_id}.log").write_text(text)
                self._interrupt(reservation)
                backend = self._rerun_backend()
                status, out, err = self._run(
                    self._args("--resume", reservation.record_id, quiet=False),
                    backend=backend,
                )
                self.assertEqual(status, cli.EXIT_OK, err)
                self.assertEqual(
                    backend.run_deck.call_count, len(points),
                    f"{label}: every point must be re-simulated",
                )
                self.assertIn(
                    "0 point(s) replayed from the earlier attempt's logs, "
                    f"{len(points)} re-run",
                    out,
                )
                self.assertNotIn("PASS (replayed)", self._record_text(reservation.record_id))

    def test_a_resumed_run_that_aborts_under_supersedes_mints_nothing(self):
        points = self._points()
        reservation = self._reserve(points)
        (reservation.log_dir / f"{points[0].corner_id}.log").write_text(self.LOG_TEXT)
        self._interrupt(reservation)

        def aborting_run_grid(tb, pdk, points, workdir, jobs=1, timeout_s=300,
                              on_result=None, log_dir=None, backend=None, replay=None):
            first = runner.PointResult(point=points[0], status="ok",
                                       measurements={"vout": 1.65})
            if on_result:
                on_result(first)
            raise OSError(2, "No such file or directory", "simulated mid-resume abort")

        status, _, err = self._run(
            self._args(
                "--resume", reservation.record_id,
                "--supersedes", "20260101T000000Z-abc",
            ),
            run_grid=aborting_run_grid,
        )

        self.assertEqual(status, cli.EXIT_ENVIRONMENT)
        self.assertIn("not writing a record", err)
        self.assertEqual(list((self.experiment / report.RECORDS_DIR).glob("*.md")), [])
        # Still reserved, still un-owned by anything live-on-disk-false: the
        # adoption is reversible exactly like a fresh reserve.
        work = self.experiment / report.WORK_DIR / reservation.record_id
        self.assertTrue((work / report.RESERVATION_FILE).exists())
        self.assertFalse((work / report.RESUME_LOCK_DIR).exists())

    def test_resume_refuses_every_non_interrupted_state_by_name(self):
        points = self._points()
        # No reservation at all.
        status, _, err = self._run(
            self._args("--resume", "20261115-194200-fffffff"),
            backend=self._never_backend(),
        )
        self.assertEqual(status, cli.EXIT_ENVIRONMENT)
        self.assertIn("no reservation file", err)

        published = self._reserve(points)
        self._interrupt(published)
        records = self.experiment / report.RECORDS_DIR
        records.mkdir(parents=True)
        (records / f"{published.record_id}.md").write_text("# already published\n")
        running = self._reserve(points)
        self._set_ownership(running, pid=os.getpid())
        unknown = self._reserve(points)
        self._interrupt(unknown)
        self._set_ownership(unknown, host="some-other-host")
        unreadable = self._reserve(points)
        unreadable.ownership_path.write_text("not json{")

        for state, reservation in (
            ("published", published),
            ("running", running),
            ("unknown", unknown),
            ("unreadable", unreadable),
        ):
            with self.subTest(state=state):
                status, _, err = self._run(
                    self._args("--resume", reservation.record_id),
                    backend=self._never_backend(),
                )
                self.assertEqual(status, cli.EXIT_ENVIRONMENT)
                self.assertIn(f"'{state}'", err)
                if state != "published":
                    self.assertEqual(list(records.glob(f"{reservation.record_id}.md")), [])

    def test_resume_with_no_write_is_refused(self):
        status, _, err = self._run(
            self._args("--resume", "20261115-194200-fffffff", "--no-write")
        )
        self.assertEqual(status, cli.EXIT_ENVIRONMENT)
        self.assertIn("nothing to resume into", err)

    def test_resume_with_a_batch_plan_is_refused(self):
        backend = mock.Mock()
        backend.name = "batch"
        status, _, err = self._run(
            self._args("--resume", "20261115-194200-fffffff"), backend=backend
        )
        self.assertEqual(status, cli.EXIT_ENVIRONMENT)
        self.assertIn("no run to resume into", err)

    def test_a_changed_grid_is_refused(self):
        points = self._points()
        reservation = self._reserve(points)
        self._interrupt(reservation)
        # Same experiment, a different grid: one temperature instead of two.
        backend = self._never_backend()
        status, _, err = self._run(
            self._args("--resume", reservation.record_id, "--temps", "27"),
            backend=backend,
        )
        self.assertEqual(status, cli.EXIT_ENVIRONMENT)
        self.assertIn("does not match", err)
        backend.run_deck.assert_not_called()

    def test_resume_accepts_fingerprints_from_before_reported_deck_paths(self):
        # Captured from these fixtures at 6b57f605. Keep the composed
        # snapshot's source names independent of the temporary directory.
        with mock.patch.object(testbench, "REPO_ROOT", self.root.resolve()):
            for phased, fingerprint in (
                (False, "c7af9cc0bd0c5fd9d0cb5fc16efbe9c6c78ba0d8f9b56b1d1845cff4436cf6da"),
                (True, "a938ac95a2872a647af52700857e635f2a639a0d258179822be14a1a381d8b00"),
            ):
                with self.subTest(phased=phased):
                    if phased:
                        (self.root / "dut.spice").write_text("* DUT\n")
                        self.tb = self._write_phased({"dut": ["dut.spice"]})
                    points = self._points()
                    reservation = self._reserve(points, fingerprint)
                    self._interrupt(reservation)
                    _, info = self._adopt(points, reservation.record_id)
                    self.assertEqual(info["grid_sha256"], fingerprint)
                    provenance = self.tb.provenance()
                    for deck in [provenance, *provenance.get("phases", ())]:
                        self.assertEqual(deck["netlist_path"], f"sim/{self.slug}/testbench/x.spice")

    def test_changed_deck_dut_or_manifest_still_refuses_resume(self):
        dut = self.root / "dut.spice"
        dut.write_text("* DUT\n")
        self.tb = self._write_phased({"dut": [str(dut)]})
        points = self._points()
        reservation = self._reserve(points)
        self._interrupt(reservation)
        for path in (self.tb.netlist, dut, self.tb_dir / "tb.json"):
            with self.subTest(path=path.name):
                original = path.read_bytes()
                path.write_bytes(original + b"\n")
                with self.assertRaisesRegex(report.ResumeRefused, "does not match"):
                    self._adopt(points, reservation.record_id)
                path.write_bytes(original)

    def test_a_reservation_without_a_grid_fingerprint_is_refused(self):
        reservation = self._reserve(self._points(), fingerprint=None)
        self._interrupt(reservation)
        status, _, err = self._run(
            self._args("--resume", reservation.record_id),
            backend=self._never_backend(),
        )
        self.assertEqual(status, cli.EXIT_ENVIRONMENT)
        self.assertIn("predates --resume", err)

    def test_a_reservation_whose_evidence_directory_is_gone_is_refused(self):
        reservation = self._reserve(self._points())
        self._interrupt(reservation)
        shutil.rmtree(reservation.log_dir)
        status, _, err = self._run(
            self._args("--resume", reservation.record_id),
            backend=self._never_backend(),
        )
        self.assertEqual(status, cli.EXIT_ENVIRONMENT)
        self.assertIn("does not exist", err)

    def test_a_path_like_resume_argument_is_refused(self):
        status, _, err = self._run(
            self._args("--resume", "../escape"), backend=self._never_backend()
        )
        self.assertEqual(status, cli.EXIT_ENVIRONMENT)
        self.assertIn("not a record id", err)

    def _adopt(self, points, record_id):
        """Call ``adopt_interrupted_reservation`` with the reserved grid's
        fingerprint, as ``cli.py`` does on ``--resume``. Patch
        ``report.time`` (``_FakeResumeTime``) around the call to make the
        bounded waits deterministic.
        """
        return report.adopt_interrupted_reservation(
            self.experiment,
            record_id,
            report.grid_fingerprint(self.tb, points),
            started=datetime.datetime(
                2026, 11, 17, 12, 0, 0, tzinfo=datetime.timezone.utc
            ),
        )

    def test_a_second_adopter_reading_running_refuses_without_waiting(self):
        """The contention branch of the adoption lock: the pre-lock read sees
        state ``interrupted`` (the original run is dead), but by the time this
        process collides with the lock, the rival adopter has rewritten the
        ownership file to name itself -- the in-lock read sees ``running``
        and the adoption refuses on the spot, with no bounded wait.
        """
        points = self._points()
        reservation = self._reserve(points)
        self._interrupt(reservation)
        lock = reservation.workdir / report.RESUME_LOCK_DIR
        lock.mkdir()

        real_read = report.read_reservation
        reads = {"n": 0}

        def rival_rewrote_between_reads(workdir):
            info = real_read(workdir)
            reads["n"] += 1
            if reads["n"] > 1:
                # The rival adopter's rewrite: same file, but it now names a
                # live process -- state reads "running".
                info["state"] = "running"
            return info

        clock = _FakeResumeTime()
        with mock.patch.object(
            report, "read_reservation", side_effect=rival_rewrote_between_reads
        ), mock.patch.object(report, "time", clock):
            with self.assertRaises(report.ResumeRefused) as caught:
                self._adopt(points, reservation.record_id)

        self.assertIn("another process adopted it", str(caught.exception))
        self.assertEqual(reads["n"], 2, "one read before the lock, one inside it")
        self.assertEqual(
            clock.sleep_calls, 0, "refused on the first collision, no waiting"
        )

    def test_a_dead_adopter_stale_lock_is_stolen_once_and_adoption_succeeds(self):
        """The stale-lock branch: the previous adopter was killed between
        taking the lock and rewriting the ownership file (the state still
        reads ``interrupted``). The next adoption waits out its bounded
        deadline once, steals the lock, and completes.
        """
        points = self._points()
        reservation = self._reserve(points)
        self._interrupt(reservation)
        lock = reservation.workdir / report.RESUME_LOCK_DIR
        lock.mkdir()

        clock = _FakeResumeTime()
        with mock.patch.object(report, "time", clock):
            adopted_reservation, adopted = self._adopt(points, reservation.record_id)
        self.addCleanup(adopted_reservation.release_resume_lock)

        self.assertEqual(
            clock.sleep_calls,
            2,
            "one bounded wait before the steal, one before the retry that wins",
        )
        self.assertEqual(adopted_reservation.resume_lock, lock)
        self.assertTrue(lock.is_dir(), "the stolen lock now belongs to this adopter")
        self.assertEqual(adopted["pid"], os.getpid())
        self.assertEqual(len(adopted["attempts"]), 2)
        self.assertTrue(adopted["attempts"][1]["resumed"])
        # The ownership file names this process: a fresh read sees "running".
        self.assertEqual(
            report.read_reservation(reservation.workdir)["state"], "running"
        )

    def test_a_stale_lock_is_stolen_only_once_per_adoption(self):
        """One steal per adoption, not a free retry loop: if the lock is
        already taken again by the time the steal's retry lands, the second
        bounded wait refuses rather than stealing someone else's lock --
        and it leaves that lock in place for whoever holds it.
        """
        points = self._points()
        reservation = self._reserve(points)
        self._interrupt(reservation)
        lock = reservation.workdir / report.RESUME_LOCK_DIR
        lock.mkdir()

        def rival_takes_the_lock_back():
            # The steal's rmdir succeeded; before our retry's mkdir runs, the
            # rival adopter has taken the lock again -- and it has not yet
            # rewritten the ownership file, so state still reads "interrupted".
            if not lock.exists():
                lock.mkdir()

        clock = _FakeResumeTime(on_sleep=rival_takes_the_lock_back)
        with mock.patch.object(report, "time", clock):
            with self.assertRaises(report.ResumeRefused) as caught:
                self._adopt(points, reservation.record_id)

        self.assertIn("never claimed", str(caught.exception))
        self.assertTrue(
            lock.is_dir(), "the refusal leaves the rival's lock alone"
        )

    def test_replay_point_synthesizes_a_replayed_result(self):
        point = self._points((27.0,))[0]
        log_dir = self.root / "corners" / "replay-unit"
        log_dir.mkdir(parents=True)
        (log_dir / f"{point.corner_id}.log").write_text(self.LOG_TEXT)
        result = runner.replay_point(
            self.tb, point, self.root / "work-unit", log_dir, host="host-old"
        )
        self.assertIsNotNone(result)
        self.assertTrue(result.replayed)
        self.assertEqual(result.measurements, {"vout": 1.65})
        self.assertEqual(result.host, "host-old")
        self.assertEqual(result.seconds, 0.0)
        self.assertEqual(result.as_dict().get("replayed"), True)

    def test_a_replayed_point_carries_the_solver_its_log_named(self):
        """The adoption path re-derives solver provenance from the log's own
        text, exactly as it re-derives simulator and init: an adopted point's
        record must not report as missing evidence the log does name."""
        point = self._points((27.0,))[0]
        log_dir = self.root / "corners" / "replay-solver"
        log_dir.mkdir(parents=True)
        (log_dir / f"{point.corner_id}.log").write_text(
            "ngspice-46\n"
            "Using SPARSE 1.3 as Direct Linear Solver\n"
            "\n"
            "m_vout = 1.6500000000e+00\n"
        )
        result = runner.replay_point(
            self.tb, point, self.root / "work-solver", log_dir, host="host-old"
        )
        self.assertIsNotNone(result)
        self.assertEqual(result.solver, "SPARSE 1.3")
        self.assertEqual(result.as_dict()["solver"], "SPARSE 1.3")

    def test_a_replayed_phase_log_is_parsed_once(self):
        """Qualifying a log and extracting its measurements share ONE parse
        of the text. Two parses of the same bytes on the replay path is the
        same shape as the two aggregation paths that drifted apart (#755's
        solver provenance, fixed by ``d390cd09``)."""
        point = self._points((27.0,))[0]
        log_dir = self.root / "corners" / "replay-once"
        log_dir.mkdir(parents=True)
        (log_dir / f"{point.corner_id}.log").write_text(self.LOG_TEXT)
        real_parse = runner.parse_measurements_checked
        calls = []

        def counting_parse(text, raw_names=()):
            calls.append(text)
            return real_parse(text, raw_names)

        with mock.patch.object(
            runner, "parse_measurements_checked", side_effect=counting_parse
        ):
            result = runner.replay_point(
                self.tb, point, self.root / "work-once", log_dir, host="host-old"
            )
        self.assertIsNotNone(result)
        self.assertEqual(result.measurements, {"vout": 1.65})
        self.assertEqual(len(calls), 1, "one parse per replayed phase log")

    #: The line ``siminit.init_of`` reads: the proof that the shared init file
    #: ran. ``ngspice-<N> done`` is the banner ``execution.simulator_of`` reads.
    INIT_LINE = f"{siminit.MARKER} wnflag=1\n"
    INIT_ID = f"sha256:{siminit.INIT_SHA256}"

    def _write_phased(self, manifest=None):
        """Load a two-phase manifest (``push`` then ``jit``), one required
        ``let``-measure each, both decks sharing the fixture's ``x.spice``.
        Written directly: a phased manifest must not carry top-level
        ``netlist``/``measure`` keys, which ``ManifestFixture.write`` adds."""
        spec = {
            "name": self.slug,
            "phases": {
                "push": {"netlist": "x.spice", "measure": {"vpush": "v(out)"}},
                "jit": {"netlist": "x.spice", "measure": {"vjit": "v(out)"}},
            },
        }
        spec.update(manifest or {})
        (self.tb_dir / "tb.json").write_text(json.dumps(spec))
        return testbench.load(self.tb_dir)

    def _phase_log(self, simulator, init, solver, measure, value):
        """Raw output for one phase, naming exactly the provenance given."""
        text = ""
        if simulator:
            text += f"{simulator} done\n"
        if init:
            text += self.INIT_LINE
        if solver:
            text += f"Using {solver} as Direct Linear Solver\n"
        return text + f"\nm_{measure} = {value}\n"

    @staticmethod
    def _backend_by_phase(outputs):
        """A backend whose every deck 'runs' cleanly and reports ``host-run``,
        returning the canned output of whichever phase's deck it was given."""
        backend = mock.Mock()
        backend.name = "local"

        def run_deck(deck_path, rundir, timeout_s, env=None):
            phase = deck_path.name.split("_")[0]
            return execution.DeckRun(
                output=outputs[phase], returncode=0, seconds=1.0, host="host-run"
            )

        backend.run_deck.side_effect = run_deck
        return backend

    def _assert_replay_matches_run(self, tb, outputs, *, init, phase_inits):
        """Replay the per-phase logs of a run that produced ``outputs`` and
        assert the replayed point's provenance is the live point's, by field
        and on the record row. ``init`` is the expected point-level init
        identity, ``phase_inits`` each phase's own, in phase order."""
        point = self._points((27.0,))[0]
        live = runner.run_point(
            tb, self.pdk, point, self.root / "work-live",
            log_dir=self.root / "corners" / "live",
            backend=self._backend_by_phase(outputs),
        )
        self.assertEqual(live.status, "ok", live.message)

        replay_dir = self.root / "corners" / "replay-phased"
        replay_dir.mkdir(parents=True)
        for phase in tb.phases:
            run_id = phase.run_id(point.corner_id)
            (replay_dir / f"{run_id}.log").write_text(outputs[phase.name])
        replayed = runner.replay_point(
            tb, point, self.root / "work-replay", replay_dir, host="host-run"
        )
        self.assertIsNotNone(replayed)
        self.assertEqual(replayed.status, "ok", replayed.message)
        self.assertTrue(replayed.replayed)
        self.assertFalse(live.replayed)
        self.assertEqual(
            [p.name for p in replayed.phases], [p.name for p in live.phases]
        )
        expected = {
            "host": "host-run",
            "simulator": "ngspice-46+ngspice-47",
            "solver": "SPARSE 1.3+KLU",
            "init": init,
        }
        for result in (live, replayed):
            for name, value in expected.items():
                self.assertEqual(getattr(result, name), value, f"{name}: {result}")
            # The record row carries each provenance key only when attributed.
            attributed = {k: v for k, v in expected.items() if v}
            record = result.as_dict()
            self.assertEqual({k: record.get(k) for k in attributed}, attributed)
            # Each phase's own row carries that deck's provenance, un-joined.
            self.assertEqual(
                [(p.simulator, p.solver) for p in result.phases],
                [("ngspice-46", "SPARSE 1.3"), ("ngspice-47", "KLU")],
            )
            self.assertEqual([p.init for p in result.phases], list(phase_inits))

    def test_a_multi_phase_replayed_point_aggregates_provenance_like_a_run(self):
        """The replay path reduces a phased point's provenance by exactly the
        live path's rules: distinct named simulators and solvers ``+``-joined
        in phase order, one host, and the init identity kept -- once -- when
        every deck shows it."""
        tb = self._write_phased()
        outputs = {
            "push": self._phase_log("ngspice-46", True, "SPARSE 1.3", "vpush", "1.0e+00"),
            "jit": self._phase_log("ngspice-47", True, "KLU", "vjit", "2.0e+00"),
        }
        self._assert_replay_matches_run(
            tb, outputs, init=self.INIT_ID, phase_inits=(self.INIT_ID, self.INIT_ID)
        )

    def test_a_replayed_point_blanks_init_when_one_phase_lacks_the_line(self):
        """A deck whose output does not show the init file makes the whole
        point unattributed -- on the replay path too, not only live. The
        sibling deck's named solver and simulator survive, as live."""
        tb = self._write_phased()
        outputs = {
            "push": self._phase_log("ngspice-46", True, "SPARSE 1.3", "vpush", "1.0e+00"),
            "jit": self._phase_log("ngspice-47", False, "KLU", "vjit", "2.0e+00"),
        }
        self._assert_replay_matches_run(
            tb, outputs, init="", phase_inits=(self.INIT_ID, "")
        )

    def test_a_replayed_point_turns_a_derived_error_into_an_error_status(self):
        """A reduction that breaks on replay is reported, not raised and not
        retried: ``status="error"`` with the point's simulated evidence kept
        and the ``replayed`` marker on -- the live path's treatment."""
        (self.tb_dir / "boom.py").write_text(
            "def derive_point(point):\n    raise RuntimeError('boom')\n"
        )
        tb = testbench.load(
            self.write({"derived": {"module": "boom.py", "measures": ["tsetup"]}})
        )
        point = self._points((27.0,))[0]
        log_dir = self.root / "corners" / "replay-derived"
        log_dir.mkdir(parents=True)
        (log_dir / f"{point.corner_id}.log").write_text(self.LOG_TEXT)
        result = runner.replay_point(
            tb, point, self.root / "work-derived", log_dir, host="host-old"
        )
        self.assertIsNotNone(result)
        self.assertEqual(result.status, "error")
        self.assertTrue(result.replayed)
        self.assertIn("boom", result.message)
        self.assertEqual(result.measurements, {"vout": 1.65})
        record = result.as_dict()
        self.assertEqual(record["status"], "error")
        self.assertEqual(record["replayed"], True)
        self.assertNotIn("tsetup", record["measurements"])

    def test_a_phase_run_built_from_output_names_the_provenance_its_text_proves(self):
        """``PhaseRun.from_output`` reads simulator, init and solver out of
        the deck's own output -- the one place both paths do it."""
        run = runner.PhaseRun.from_output(
            self._phase_log("ngspice-46", True, "KLU", "vout", "1.0e+00"),
            name="", status="ok", deck="d.spice", log="d.log", seconds=1.0,
            host="box",
        )
        self.assertEqual(run.simulator, "ngspice-46")
        self.assertEqual(run.init, self.INIT_ID)
        self.assertEqual(run.solver, "KLU")
        self.assertEqual(run.host, "box")
        self.assertEqual(run.as_dict(), {
            "phase": "", "status": "ok", "deck": "d.spice", "log": "d.log",
            "seconds": 1.0, "host": "box", "simulator": "ngspice-46",
            "init": self.INIT_ID, "solver": "KLU",
        })
        # A silent output leaves every provenance field unattributed, and
        # the record omits the keys rather than reporting empty strings.
        silent = runner.PhaseRun.from_output(
            "m_vout = 1.0\n", name="", status="ok", deck="d.spice", log="d.log"
        )
        self.assertEqual(
            (silent.simulator, silent.init, silent.solver), ("", "", "")
        )
        self.assertEqual(
            silent.as_dict(),
            {"phase": "", "status": "ok", "deck": "d.spice", "log": "d.log",
             "seconds": 0.0},
        )


class _StubPoint:
    def __init__(self, corner_id):
        self.corner_id = corner_id


class _StubResult:
    def __init__(self, corner_id, measurements, status="ok"):
        self.point = _StubPoint(corner_id)
        self.measurements = measurements
        self.status = status


class ChecksTests(unittest.TestCase):
    def setUp(self):
        self.results = [
            _StubResult("a", {"v": 1.0}),
            _StubResult("b", {"v": 1.2}),
            _StubResult("c", {"v": 0.8}),
        ]
        self.summary = report.summarize(self.results, ["v"])

    def test_summary_finds_the_extremes(self):
        stats = self.summary["v"]
        self.assertEqual((stats["min"], stats["min_at"]), (0.8, "c"))
        self.assertEqual((stats["max"], stats["max_at"]), (1.2, "b"))
        self.assertAlmostEqual(stats["spread_pct"], 40.0)

    def test_min_max_violations_are_reported_with_their_corner(self):
        failures = report.evaluate_checks({"v": {"min": 0.9}}, self.results, self.summary)
        self.assertEqual(len(failures), 1)
        self.assertEqual((failures[0]["kind"], failures[0]["at"]), ("min", "c"))

    def test_max_spread_violation(self):
        failures = report.evaluate_checks(
            {"v": {"max_spread_pct": 10.0}}, self.results, self.summary
        )
        self.assertEqual(failures[0]["kind"], "max_spread_pct")

    def test_min_spread_catches_a_grid_that_never_moved(self):
        flat = [_StubResult("a", {"v": 1.0}), _StubResult("b", {"v": 1.0})]
        summary = report.summarize(flat, ["v"])
        failures = report.evaluate_checks({"v": {"min_spread_pct": 5.0}}, flat, summary)
        self.assertEqual(failures[0]["kind"], "min_spread_pct")

    def test_min_spread_does_not_apply_to_a_singleton_grid(self):
        """A single-point debugging run (e.g. --corners typical --temps 27
        --supply-tol 0) has zero spread by construction -- indistinguishable
        from a broken sweep by value alone, so min_spread_pct is not
        enforced rather than spuriously failing every quick/debug run."""
        one = [_StubResult("a", {"v": 1.0})]
        summary = report.summarize(one, ["v"])
        failures = report.evaluate_checks({"v": {"min_spread_pct": 5.0}}, one, summary)
        self.assertEqual(failures, [])

    def test_min_measured_points_does_not_apply_to_a_grid_smaller_than_the_limit(self):
        """A grid with fewer points than a min_measured_points limit cannot
        satisfy it even when every point measures -- the 11-point
        --corners typical --temps 27 --supply-tol 0 debugging form of a
        campaign whose recorded coverage claim is 205 points. The check is
        not applicable to such a grid rather than a failure of it, whether
        the measurement fired at every point or only some."""
        eleven = [_StubResult(f"c{i}", {"v": 1.0}) for i in range(11)]
        summary = report.summarize(eleven, ["v"])
        self.assertEqual(
            report.evaluate_checks({"v": {"min_measured_points": 205}}, eleven, summary),
            [],
        )
        partly = [_StubResult("a", {"v": 1.0}), _StubResult("b", {})]
        summary = report.summarize(partly, ["v"])
        self.assertEqual(
            report.evaluate_checks({"v": {"min_measured_points": 3}}, partly, summary), []
        )

    def test_min_measured_points_still_fails_on_a_grid_large_enough_to_meet_it(self):
        """The exemption is about the size of the grid, not the count: a grid
        with at least as many points as the limit still has to produce the
        measurement at every one of them."""
        for corner_ids in (["a", "b", "c"], ["a", "b", "c", "d"]):
            under = [
                _StubResult(c, {"v": 1.0} if i < 2 else {})
                for i, c in enumerate(corner_ids)
            ]
            summary = report.summarize(under, ["v"])
            failures = report.evaluate_checks(
                {"v": {"min_measured_points": 3}}, under, summary
            )
            self.assertEqual(
                [(f["kind"], f["limit"], f["value"], f["at"]) for f in failures],
                [("min_measured_points", 3, 2, "grid")],
                corner_ids,
            )
            exact = [
                _StubResult(c, {"v": 1.0} if i < 3 else {})
                for i, c in enumerate(corner_ids)
            ]
            summary = report.summarize(exact, ["v"])
            self.assertEqual(
                report.evaluate_checks({"v": {"min_measured_points": 3}}, exact, summary),
                [],
                corner_ids,
            )

    def test_max_measured_points_is_not_exempted_on_a_small_grid(self):
        small = [_StubResult("a", {"v": 1.0}), _StubResult("b", {"v": 1.0})]
        summary = report.summarize(small, ["v"])
        failures = report.evaluate_checks(
            {"v": {"min_measured_points": 5, "max_measured_points": 1}}, small, summary
        )
        self.assertEqual(
            [(f["kind"], f["limit"], f["value"], f["at"]) for f in failures],
            [("max_measured_points", 1, 2, "grid")],
        )

    def test_passing_checks_produce_no_failures(self):
        self.assertEqual(
            report.evaluate_checks(
                {"v": {"min": 0.5, "max": 1.5, "max_spread_pct": 50.0}},
                self.results,
                self.summary,
            ),
            [],
        )


#: 2 corners x 2 temperatures x 1 supply = 4 declared points.
_FOUR_POINTS = {
    "corners": ["typical", "ss"],
    "temperatures_c": [27.0, 125.0],
    "supply_tolerance": 0.0,
}
#: Blocks whose union is 6 points, not the 7 a per-block sum would count: the
#: second block re-states a point the first already covers.
_OVERLAPPING_BLOCKS = {
    "sweeps": {
        "n": {"points": {"n04": {"params": {"n": "4"}}, "n64": {"params": {"n": "64"}}}}
    },
    "grid": [
        {
            "description": "both moduli at the typical corner",
            "corners": ["typical"],
            "axes": {"n": ["n04", "n64"]},
        },
        {
            "description": "the fast modulus at 27 C, every corner",
            "temperatures_c": [27.0],
            "axes": {"n": ["n04"]},
        },
        {
            "description": "the slow modulus hot at the slow corner",
            "corners": ["ss"],
            "temperatures_c": [125.0],
            "axes": {"n": ["n64"]},
        },
    ],
}


class CoverageMinimumLoadTests(ManifestFixture):
    """``min_measured_points`` against the manifest's own declared grid (#1194).

    At run time the check is not applicable to an executed grid with fewer
    points than the limit (#1193) -- right for a ``--corners typical``
    debugging run, but the predicate is the *executed* size. A manifest whose
    minimum exceeds the grid it is declared on could therefore run its
    complete campaign and publish PASS with the coverage check never applied.
    The loader closes that: when a manifest declares a minimum it is compared
    against the full declared grid (no CLI narrowing), and an unreachable one
    is refused like any other malformed ``checks`` entry.
    """

    def _load(self, minimum: int, **manifest) -> testbench.Testbench:
        spec = {
            **_FOUR_POINTS,
            "checks": {"vout": {"min_measured_points": minimum}},
        }
        spec.update(manifest)
        return testbench.load(self.write(spec))

    def _assertRejected(self, minimum: int, *fragments: str, **manifest):
        with self.assertRaises(ValueError) as ctx:
            self._load(minimum, **manifest)
        message = str(ctx.exception)
        for fragment in fragments:
            self.assertIn(fragment, message)

    def test_a_minimum_above_the_declared_grid_is_refused(self):
        """The reproduction from the issue: a limit no complete campaign can
        meet used to load, and then never applied."""
        self._assertRejected(5, "tb.json", "'vout'", "min_measured_points=5", "4 point")

    def test_a_minimum_equal_to_the_declared_grid_loads(self):
        tb = self._load(4)
        self.assertEqual(tb.checks, {"vout": {"min_measured_points": 4}})

    def test_a_minimum_below_the_declared_grid_loads(self):
        for minimum in (0, 1, 3):
            with self.subTest(minimum=minimum):
                self.assertEqual(
                    self._load(minimum).checks, {"vout": {"min_measured_points": minimum}}
                )

    def test_the_offending_measurement_is_named_when_several_declare_a_minimum(self):
        spec = {
            **_FOUR_POINTS,
            "measure": {"vout": "v(out)", "vdd": "v(vdd)"},
            "checks": {
                "vout": {"min_measured_points": 4},
                "vdd": {"min_measured_points": 5},
            },
        }
        with self.assertRaises(ValueError) as ctx:
            testbench.load(self.write(spec))
        self.assertIn("checks['vdd']", str(ctx.exception))
        self.assertIn("min_measured_points=5", str(ctx.exception))

    def test_overlapping_grid_blocks_count_their_shared_point_once(self):
        """The declared size is the union a run executes, so a limit that only
        fits if a shared point is counted twice is still refused."""
        self._assertRejected(7, "min_measured_points=7", "6 point", **_OVERLAPPING_BLOCKS)
        grid = self._load(6, **_OVERLAPPING_BLOCKS).declared_grid()
        self.assertEqual(
            sorted(p.corner_id for p in grid),
            [
                "ss_125c_3.30v_n64",
                "ss_27c_3.30v_n04",
                "typical_125c_3.30v_n04",
                "typical_125c_3.30v_n64",
                "typical_27c_3.30v_n04",
                "typical_27c_3.30v_n64",
            ],
        )

    def test_the_declared_grid_is_what_an_unnarrowed_run_executes(self):
        """A corner-set name expands and a repeated corner resolves once, as
        in ``cli.run`` with no narrowing flags."""
        tb = testbench.load(self.write({"corners": ["mos", "typical"]}))
        grid = tb.declared_grid()
        self.assertEqual(len(grid), 45)
        self.assertEqual(len({p.corner_id for p in grid}), 45)

    def test_a_narrowed_run_still_finds_a_reachable_minimum_inapplicable(self):
        """#1193 is unchanged: the limit is held to the *declared* grid at load
        time and to the *executed* grid at run time, so a subset run loads and
        is exempt, while a complete run is still held to its minimum."""
        tb = self._load(4)
        subset = [
            _StubResult("typical_27c_3.30v", {"vout": 1.0}),
            _StubResult("typical_125c_3.30v", {"vout": 1.0}),
        ]
        summary = report.summarize(subset, ["vout"])
        self.assertEqual(report.evaluate_checks(tb.checks, subset, summary), [])

        complete = subset + [
            _StubResult("ss_27c_3.30v", {"vout": 1.0}),
            _StubResult("ss_125c_3.30v", {"vout": 1.0}),
        ]
        summary = report.summarize(complete, ["vout"])
        self.assertEqual(report.evaluate_checks(tb.checks, complete, summary), [])

        lost = complete[:3] + [_StubResult("ss_125c_3.30v", {})]
        summary = report.summarize(lost, ["vout"])
        self.assertEqual(
            [
                (f["kind"], f["limit"], f["value"], f["at"])
                for f in report.evaluate_checks(tb.checks, lost, summary)
            ],
            [("min_measured_points", 4, 3, "grid")],
        )

    def test_the_grid_is_resolved_only_when_a_minimum_is_declared(self):
        """A manifest with no ``min_measured_points`` loads exactly as before:
        its corners are not resolved until a run asks for them, so an unknown
        one still surfaces from the run rather than from the loader."""
        unknown = {**_FOUR_POINTS, "corners": ["typical", "nope"]}
        self.assertEqual(testbench.load(self.write(unknown)).checks, {})
        with self.assertRaisesRegex(KeyError, "unknown corner 'nope'"):
            self._load(1, corners=["typical", "nope"])

    def test_cli_run_stops_before_any_reservation_or_backend(self):
        path = self.write({**_FOUR_POINTS, "checks": {"vout": {"min_measured_points": 5}}})
        with mock.patch.object(report, "reserve_record_id") as reserve, mock.patch.object(
            runner, "run_grid"
        ) as run_grid, mock.patch.object(cli, "find_pdk") as pdk, contextlib.redirect_stderr(
            io.StringIO()
        ) as err:
            code = cli.main([str(path)])
        self.assertEqual(code, cli.EXIT_ENVIRONMENT)
        self.assertIn("min_measured_points=5", err.getvalue())
        reserve.assert_not_called()
        run_grid.assert_not_called()
        pdk.assert_not_called()
        self.assertEqual(list(self.root.glob("**/corners")), [])

    def test_every_checked_in_manifest_declares_only_reachable_minimums(self):
        """The rule must not turn a committed campaign into a load error: every
        manifest under sim/ still loads, so every coverage minimum it declares
        is at most the size of its own declared grid."""
        manifests = sorted(SIM_DIR.glob("*/*/tb.json"))
        self.assertTrue(manifests)
        with_minimum = 0
        for path in manifests:
            with self.subTest(manifest=str(path.relative_to(SIM_DIR))):
                tb = testbench.load(path)
                minimums = [
                    spec["min_measured_points"]
                    for spec in tb.checks.values()
                    if spec.get("min_measured_points") is not None
                ]
                if minimums:
                    with_minimum += 1
                    self.assertLessEqual(max(minimums), len(tb.declared_grid()))
        self.assertGreater(with_minimum, 0)


class RecordIdTests(unittest.TestCase):
    def test_record_id_matches_the_ratified_shape(self):
        """sim/README.md: <record-id> is <YYYYMMDD>-<HHMMSS>-<short-git-sha>."""
        when = datetime.datetime(2026, 7, 29, 15, 30, 0, tzinfo=datetime.timezone.utc)
        self.assertEqual(report.format_record_id("1a7ef75", when), "20260729-153000-1a7ef75")
        self.assertRegex(
            report.format_record_id("1a7ef75", when), r"^\d{8}-\d{6}-[0-9a-f]{7}$"
        )

    def test_allocation_never_reuses_an_existing_record_id(self):
        when = datetime.datetime(2026, 7, 29, 15, 30, 0, tzinfo=datetime.timezone.utc)
        with tempfile.TemporaryDirectory() as tmp:
            records = Path(tmp)
            first = report.allocate_record_id(SIM_DIR, records, when)
            (records / f"{first}.md").write_text("# first\n")
            second = report.allocate_record_id(SIM_DIR, records, when)
            self.assertNotEqual(first, second)
            self.assertRegex(second, r"^\d{8}-\d{6}-")
            # the existing record was not touched
            self.assertEqual((records / f"{first}.md").read_text(), "# first\n")

    def test_write_record_refuses_to_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            experiment = Path(tmp) / "an-experiment"
            (experiment / report.RECORDS_DIR).mkdir(parents=True)
            (experiment / report.RECORDS_DIR / "20260729-153000-abc1234.md").write_text("keep\n")
            with self.assertRaises(report.RecordExists):
                report.write_record(
                    {"record_id": "20260729-153000-abc1234"}, experiment
                )


_GIT = {"commit": "abc1234" + "0" * 33, "short": "abc1234", "branch": "main", "dirty": False}
_WHEN = datetime.datetime(2026, 7, 29, 15, 30, 0, tzinfo=datetime.timezone.utc)
_ID_SHAPE = r"^\d{8}-\d{6}-abc1234$"


def _dead_pid() -> int:
    """A pid that belonged to a process which has already exited."""
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    return proc.pid


class _FakeResumeTime:
    """Stands in for ``report.time`` while the adoption lock is exercised.

    ``monotonic`` starts before the 15 s deadline
    ``adopt_interrupted_reservation`` computes, and every ``sleep`` jumps
    past it, so the bounded wait elapses without any real sleeping.
    ``on_sleep`` hooks the moment a wait completes -- the contention tests
    use it to stage a rival adopter between the steal and the retry.
    """

    def __init__(self, on_sleep=None):
        self.now = 0.0
        self.sleep_calls = 0
        self._on_sleep = on_sleep

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleep_calls += 1
        self.now += 30.0
        if self._on_sleep is not None:
            self._on_sleep()


class RecordReservationTests(unittest.TestCase):
    """#720: a record id is reserved atomically before anything is written.

    Hermetic: a temporary experiment directory, a fixed commit and a fixed
    timestamp -- no PDK, no ngspice, no git.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.experiment = Path(self.tmp.name) / "an-experiment"
        self.experiment.mkdir()

    def reserve(self, **kwargs):
        return report.reserve_record_id(SIM_DIR, self.experiment, _WHEN, git=_GIT, **kwargs)

    def test_reservation_backend_reads_the_recorded_argv(self):
        """#973: the backend a reservation's argv asked for, both spellings.

        The argv is the only durable record of the backend choice, so the
        function is total: no ``--backend`` flag means the default local
        backend, as does an argv that names nothing at all.
        """
        self.assertEqual(
            report.reservation_backend(
                {"argv": ["sim/run_corners.py", "bench", "--backend", "batch"]}
            ),
            "batch",
        )
        self.assertEqual(
            report.reservation_backend(
                {"argv": ["sim/run_corners.py", "bench", "--backend=batch"]}
            ),
            "batch",
        )
        self.assertEqual(
            report.reservation_backend({"argv": ["sim/run_corners.py", "bench"]}),
            "local",
        )
        self.assertEqual(report.reservation_backend({"argv": []}), "local")
        self.assertEqual(report.reservation_backend({}), "local")

    def test_synchronized_allocators_receive_distinct_conforming_ids(self):
        """Many allocators released at once, same experiment/commit/second,
        each get their own id -- and no summary record exists at any point."""
        n = 8
        barrier = threading.Barrier(n)
        got, errors = [], []
        lock = threading.Lock()

        def worker():
            try:
                barrier.wait()
                reservation = self.reserve()
                with lock:
                    got.append(reservation)
            except Exception as exc:  # noqa: BLE001 - surfaced below
                errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(errors, [])
        ids = [r.record_id for r in got]
        self.assertEqual(len(set(ids)), n, ids)
        for record_id in ids:
            self.assertRegex(record_id, _ID_SHAPE)
        self.assertEqual(len({r.log_dir for r in got}), n)
        self.assertEqual(len({r.workdir for r in got}), n)
        self.assertFalse((self.experiment / report.RECORDS_DIR).exists())

    def test_a_second_reservation_in_the_same_second_advances_the_timestamp(self):
        first = self.reserve()
        second = self.reserve()
        self.assertEqual(first.record_id, "20260729-153000-abc1234")
        self.assertEqual(second.record_id, "20260729-153001-abc1234")
        self.assertTrue(first.log_dir.is_dir())
        self.assertTrue(second.log_dir.is_dir())

    def test_logs_without_a_summary_keep_their_id(self):
        """A run that died after writing logs owns that id forever."""
        record_id = report.format_record_id("abc1234", _WHEN)
        sentinel = self.experiment / report.CORNERS_DIR / record_id / "typical_27c_3.3v.log"
        sentinel.parent.mkdir(parents=True)
        payload = b"partial ngspice output\x00\xff\n"
        sentinel.write_bytes(payload)

        reservation = self.reserve()
        self.assertNotEqual(reservation.record_id, record_id)
        self.assertRegex(reservation.record_id, _ID_SHAPE)
        self.assertEqual(sentinel.read_bytes(), payload)
        self.assertEqual(sorted(p.name for p in sentinel.parent.iterdir()), [sentinel.name])
        self.assertTrue(any(record_id in line for line in reservation.skipped))
        # the non-reserving allocator agrees
        self.assertNotEqual(
            report.allocate_record_id(
                SIM_DIR, self.experiment / report.RECORDS_DIR, _WHEN, git=_GIT
            ),
            record_id,
        )

    def test_a_snapshot_without_a_summary_keeps_its_id(self):
        record_id = report.format_record_id("abc1234", _WHEN)
        snapshot = self.experiment / report.SNAPSHOT_DIR / f"{record_id}.spice"
        snapshot.parent.mkdir(parents=True)
        snapshot.write_bytes(b"* frozen\n")

        reservation = self.reserve()
        self.assertNotEqual(reservation.record_id, record_id)
        self.assertEqual(snapshot.read_bytes(), b"* frozen\n")
        self.assertFalse((self.experiment / report.CORNERS_DIR / record_id).exists())

    def test_an_evidence_reservation_records_its_owner(self):
        reservation = self.reserve()
        self.assertTrue(reservation.evidence)
        info = json.loads(reservation.ownership_path.read_text())
        self.assertEqual(info["record_id"], reservation.record_id)
        self.assertEqual(info["pid"], os.getpid())
        self.assertEqual(info["experiment"], "an-experiment")
        self.assertEqual(info["commit"], _GIT["commit"])
        self.assertEqual(report.read_reservation(reservation.workdir)["state"], "running")
        # a live reservation is not reported as interrupted
        self.assertEqual(report.interrupted_reservations(self.experiment), [])

    def test_an_interrupted_reservation_is_reported_and_never_recycled(self):
        reservation = self.reserve()
        log = reservation.log_dir / "typical_27c_3.3v.log"
        log.write_text("half a run\n")
        info = json.loads(reservation.ownership_path.read_text())
        info["pid"] = _dead_pid()
        reservation.ownership_path.write_text(json.dumps(info))

        stale = report.interrupted_reservations(self.experiment)
        self.assertEqual([s["record_id"] for s in stale], [reservation.record_id])
        line = report.describe_reservation(stale[0])
        self.assertIn(reservation.record_id, line)
        self.assertIn(str(info["pid"]), line)
        self.assertIn("interrupted", line)

        again = self.reserve()
        self.assertNotEqual(again.record_id, reservation.record_id)
        self.assertTrue(
            any(reservation.record_id in s and "interrupted" in s for s in again.skipped),
            again.skipped,
        )
        # nothing of the interrupted run was cleaned up
        self.assertEqual(log.read_text(), "half a run\n")
        self.assertTrue(reservation.ownership_path.exists())

    def test_publishing_releases_only_the_ownership_file(self):
        reservation = self.reserve()
        (self.experiment / report.RECORDS_DIR).mkdir()
        (self.experiment / report.RECORDS_DIR / f"{reservation.record_id}.md").write_text("# r\n")
        self.assertEqual(report.read_reservation(reservation.workdir)["state"], "published")
        reservation.mark_published()
        self.assertFalse(reservation.ownership_path.exists())
        self.assertTrue(reservation.log_dir.is_dir())
        self.assertNotEqual(self.reserve().record_id, reservation.record_id)

    def test_a_scratch_reservation_leaves_no_evidence_behind(self):
        """--no-write and batch plans: a work directory and nothing else."""
        scratch = self.reserve(evidence=False)
        self.assertFalse(scratch.evidence)
        self.assertIsNone(scratch.log_dir)
        self.assertIsNone(scratch.ownership_path)
        self.assertTrue(scratch.workdir.is_dir())
        self.assertFalse((self.experiment / report.CORNERS_DIR).exists())
        self.assertEqual(list(scratch.workdir.iterdir()), [])
        scratch.mark_published()  # a no-op, not an error

    def test_a_scratch_run_never_shares_a_live_runs_work_directory(self):
        live = self.reserve()
        scratch = self.reserve(evidence=False)
        self.assertNotEqual(scratch.workdir, live.workdir)

    def test_a_concurrently_taken_work_directory_gives_back_the_evidence_dir(self):
        """Lost the work/ race after winning corners/: roll back and advance."""
        record_id = report.format_record_id("abc1234", _WHEN)
        real_mkdir = report._exclusive_mkdir

        def racing_mkdir(path):
            if path == self.experiment / report.WORK_DIR / record_id:
                path.mkdir(parents=True)  # a scratch run got there first
            return real_mkdir(path)

        with mock.patch.object(report, "_exclusive_mkdir", side_effect=racing_mkdir):
            reservation = self.reserve()
        self.assertNotEqual(reservation.record_id, record_id)
        self.assertFalse((self.experiment / report.CORNERS_DIR / record_id).exists())


class ExclusivePublicationTests(ManifestFixture):
    """#720: an already-published snapshot or summary is never truncated,
    even by a writer whose existence check raced with another writer."""

    RID = "20260729-153000-abc1234"

    def setUp(self):
        super().setUp()
        self.write({})
        self.tb = testbench.load(self.tb_dir)
        self.experiment = self.tb.experiment_dir

    def test_a_record_that_appears_after_the_check_is_not_truncated(self):
        path = self.experiment / report.RECORDS_DIR / f"{self.RID}.md"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"# the first writer's record\n")
        # The existence check passes (the other writer has not finished yet)...
        with mock.patch.object(Path, "exists", return_value=False), \
             mock.patch.object(report, "render_record", return_value="# second\n"):
            with self.assertRaises(report.RecordExists):
                report.write_record({"record_id": self.RID}, self.experiment)
        # ...but the exclusive create still refuses.
        self.assertEqual(path.read_bytes(), b"# the first writer's record\n")

    def test_a_snapshot_that_appears_after_the_check_is_not_truncated(self):
        path = self.experiment / report.SNAPSHOT_DIR / f"{self.RID}.spice"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"* the first writer's snapshot\n")
        with mock.patch.object(Path, "exists", return_value=False):
            with self.assertRaises(report.RecordExists):
                report.write_netlist_snapshot(self.tb, self.experiment, self.RID)
        self.assertEqual(path.read_bytes(), b"* the first writer's snapshot\n")

    def test_racing_record_writers_publish_exactly_one(self):
        n = 6
        barrier = threading.Barrier(n)
        outcomes = []
        lock = threading.Lock()

        # Patch once, outside the threads (mock.patch is not thread-safe);
        # each thread renders its own distinguishable text.
        texts = {}

        def render(record, experiment):
            return texts[threading.get_ident()]

        def worker(i):
            texts[threading.get_ident()] = f"# writer {i}\n" + "x" * 4096 + "\n"
            barrier.wait()
            try:
                report.write_record({"record_id": self.RID}, self.experiment)
                result = ("won", texts[threading.get_ident()])
            except report.RecordExists:
                result = ("refused", None)
            with lock:
                outcomes.append(result)

        (self.experiment / report.RECORDS_DIR).mkdir(parents=True)
        with mock.patch.object(report, "render_record", side_effect=render):
            threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

        winners = [text for kind, text in outcomes if kind == "won"]
        self.assertEqual(len(outcomes), n)
        self.assertEqual(len(winners), 1, outcomes)
        path = self.experiment / report.RECORDS_DIR / f"{self.RID}.md"
        self.assertEqual(path.read_text(), winners[0])


class MatrixConformanceTests(unittest.TestCase):
    """sim/README.md requires the full mandated matrix, or a stated reason."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        tb_dir = Path(self.tmp.name) / "an-experiment" / "testbench"
        tb_dir.mkdir(parents=True)
        (tb_dir / "x.spice").write_text("v1 out 0 dc {vdd_val}\n")
        (tb_dir / "tb.json").write_text(
            json.dumps({"name": "x", "netlist": "x.spice", "measure": {"vout": "v(out)"}})
        )
        self.tb = testbench.load(tb_dir)

    def _grid(self, corner_names, temps, supplies):
        return corners.build_grid(corners.resolve_corners(corner_names), temps, supplies)

    def test_full_matrix_is_recognised(self):
        grid = self._grid(["mos"], (-40, 27, 125), corners.supply_points(3.3, 0.10))
        self.assertEqual(report.matrix_conformance(self.tb, grid), {"full": True, "missing": []})

    def test_missing_temperature_is_flagged(self):
        grid = self._grid(["mos"], (27,), corners.supply_points(3.3, 0.10))
        result = report.matrix_conformance(self.tb, grid)
        self.assertFalse(result["full"])
        self.assertTrue(any("temperature" in m for m in result["missing"]))

    def test_missing_supply_and_process_are_flagged(self):
        grid = self._grid(["typical"], (-40, 27, 125), [3.3])
        result = report.matrix_conformance(self.tb, grid)
        self.assertFalse(result["full"])
        self.assertTrue(any("supply" in m for m in result["missing"]))
        self.assertTrue(any("process" in m for m in result["missing"]))

    def test_passive_only_corners_do_not_satisfy_the_process_axis(self):
        """MOS bundles are required; passive-only bundles don't substitute."""
        grid = self._grid(["passives"], (-40, 27, 125), corners.supply_points(3.3, 0.10))
        result = report.matrix_conformance(self.tb, grid)
        self.assertFalse(result["full"])
        self.assertTrue(any("process" in m for m in result["missing"]))


class RecordRenderingTests(unittest.TestCase):
    """The rendered record carries exactly the fields sim/README.md lists."""

    RATIFIED_FIELDS = (
        "Record ID",
        "Claim",
        "Netlist provenance",
        "Environment provenance",
        "Corner matrix run",
        "Methodology / criteria / limitations",
        "Statistical convention",
        "Result",
        "Links",
        "Timestamp / author",
        "Supersedes",
    )

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        tb_dir = root / "harness-selftest" / "testbench"
        tb_dir.mkdir(parents=True)
        (tb_dir / "x.spice").write_text("v1 out 0 dc {vdd_val}\n")
        (tb_dir / "tb.json").write_text(
            json.dumps(
                {
                    "name": "harness-selftest",
                    "netlist": "x.spice",
                    "measure": {"vout": "v(out)"},
                    "methodology": ["op-point read of an ideal source, for plumbing only."],
                    "checks": {"vout": {"min": 0.0, "max": 10.0}},
                }
            )
        )
        self.tb = testbench.load(tb_dir)
        self.pdk = fake_pdk(root / "gf180mcuD")
        self.points = corners.build_grid(
            corners.resolve_corners(["mos"]), (-40, 27, 125), corners.supply_points(3.3, 0.10)
        )
        self.results = [
            runner.PointResult(point=p, status="ok", measurements={"vout": 1.0 + i * 0.01})
            for i, p in enumerate(self.points)
        ]
        self.record = report.build_record(
            tb=self.tb,
            pdk=self.pdk,
            points=self.points,
            results=self.results,
            ngspice="ngspice-46",
            repo_root=SIM_DIR,
            record_id="20260729-153000-1a7ef75",
            started_utc="2026-07-29T15:30:00+00:00",
            wall_seconds=9.5,
            claim="spec/pll.md#example",
        )

    def test_every_ratified_field_is_present_and_in_order(self):
        text = report.render_record(self.record, "harness-selftest")
        positions = []
        for field in self.RATIFIED_FIELDS:
            marker = f"**{field}**"
            self.assertIn(marker, text, f"missing ratified field {field!r}")
            positions.append(text.index(marker))
        self.assertEqual(positions, sorted(positions), "fields are out of ratified order")

    def test_links_point_at_the_ratified_paths(self):
        text = report.render_record(self.record, "harness-selftest")
        self.assertIn("sim/harness-selftest/testbench/x.spice", text)
        self.assertIn("sim/harness-selftest/netlist-snapshots/20260729-153000-1a7ef75.spice", text)
        self.assertIn("sim/harness-selftest/corners/20260729-153000-1a7ef75/", text)

    def test_links_cite_a_second_testbench_dir_not_the_default_name(self):
        """An experiment may carry more than one deck (devchar-passives does).

        A record must cite the directory ITS OWN manifest came from, or the
        capacitor record and the resistor record of the same experiment would
        both claim to have come from ``testbench/``.
        """
        root = Path(self.tmp.name)
        alt = root / "harness-selftest" / "testbench-alt"
        alt.mkdir(parents=True)
        (alt / "y.spice").write_text("v1 out 0 dc {vdd_val}\n")
        (alt / "tb.json").write_text(
            json.dumps({"name": "alt", "netlist": "y.spice", "measure": {"vout": "v(out)"}})
        )
        tb = testbench.load(alt)
        record = report.build_record(
            tb=tb,
            pdk=self.pdk,
            points=self.points,
            results=self.results,
            ngspice="ngspice-46",
            repo_root=SIM_DIR,
            record_id="20260729-153000-1a7ef75",
            started_utc="2026-07-29T15:30:00+00:00",
            wall_seconds=9.5,
        )
        text = report.render_record(record, "harness-selftest")
        self.assertIn("sim/harness-selftest/testbench-alt/y.spice", text)
        self.assertIn("sim/harness-selftest/testbench-alt/tb.json", text)
        self.assertNotIn("sim/harness-selftest/testbench/y.spice", text)

    def test_rendering_tolerates_a_record_written_before_the_directory_key(self):
        """Records are append-only; the oldest ones carry no testbench dir."""
        legacy = dict(self.record)
        legacy["testbench"] = {
            k: v for k, v in self.record["testbench"].items() if k != "directory"
        }
        text = report.render_record(legacy, "harness-selftest")
        self.assertIn("sim/harness-selftest/testbench/x.spice", text)

    def test_result_table_uses_corner_ids_and_reports_overall_verdict(self):
        text = report.render_record(self.record, "harness-selftest")
        self.assertIn("`typical_-40c_2.97v`", text)
        self.assertIn("`ff_125c_3.63v`", text)
        self.assertIn("**Overall: PASS**", text)

    def test_a_replayed_point_carries_the_marker_on_every_verdict(self):
        """``(replayed)`` marks a replayed verdict whatever the verdict is:
        a replayed failure must be distinguishable from a freshly-simulated
        one, not only a replayed pass. Fresh verdicts carry no marker.
        """
        points = self.points
        results = list(self.results)
        results[0] = runner.PointResult(
            point=points[0], status="ok", measurements={"vout": 99.0},
            replayed=True,
        )
        results[1] = runner.PointResult(
            point=points[1], status="error", message="derived: boom",
            replayed=True,
        )
        results[2] = runner.PointResult(
            point=points[2], status="ok", measurements={"vout": 98.0},
        )
        record = report.build_record(
            tb=self.tb,
            pdk=self.pdk,
            points=points,
            results=results,
            ngspice="ngspice-46",
            repo_root=SIM_DIR,
            record_id="20260729-153000-1a7ef75",
            started_utc="2026-07-29T15:30:00+00:00",
            wall_seconds=9.5,
            claim="spec/pll.md#example",
        )
        text = report.render_record(record, "harness-selftest")
        self.assertIn("FAIL (replayed) — ", text)
        self.assertIn("ERROR (replayed) — derived: boom", text)
        # A fresh failure is marked as a failure, and only as a failure.
        self.assertIn("FAIL — ", text)
        self.assertEqual(
            text.count("FAIL (replayed)"),
            1,
            "only the replayed failure carries the marker",
        )
        # A fresh pass renders exactly as it always did.
        self.assertIn(" | PASS |", text)

    def test_a_full_matrix_run_says_so(self):
        text = report.render_record(self.record, "harness-selftest")
        self.assertIn("Full PVT matrix per CLAUDE.md", text)

    def test_methodology_bullets_are_rendered(self):
        text = report.render_record(self.record, "harness-selftest")
        self.assertIn("op-point read of an ideal source, for plumbing only.", text)

    def test_environment_section_names_the_real_pdk_provenance(self):
        text = report.render_record(self.record, "harness-selftest")
        provenance = self.pdk.provenance()
        self.assertIn(str(provenance["open_pdks_version"]), text)
        self.assertIn(provenance["variant"], text)
        self.assertNotIn("open_pdks `None`", text)

    def test_git_state_is_taken_from_the_caller_not_resampled(self):
        """The harness dirties the tree by writing logs; provenance is pre-run."""
        pre_run = {"commit": "f" * 40, "short": "fffffff", "branch": "main", "dirty": False}
        env = report.environment(self.pdk, "ngspice-46", SIM_DIR, pre_run)
        self.assertEqual(env["git"], pre_run)

    def test_a_dirty_tree_is_called_out_in_netlist_provenance(self):
        dirty = dict(self.record)
        dirty["environment"] = dict(self.record["environment"])
        dirty["environment"]["git"] = {
            "commit": "f" * 40, "short": "fffffff", "branch": "main", "dirty": True,
        }
        text = report.render_record(dirty, "harness-selftest")
        self.assertIn("dirty working tree", text)

    def test_a_single_topology_record_renders_one_flat_table(self):
        """No topology_groups -> exactly the table this harness always wrote."""
        self.assertEqual(self.record["topology_groups"], [])
        text = report.render_record(self.record, "harness-selftest")
        self.assertIn("| corner-id | vout | pass/fail |", text)
        self.assertIn("| measurement | min | max | mean | spread % | limits |", text)
        self.assertNotIn("| topology |", text)

    def test_rendering_tolerates_a_record_written_before_topology_groups(self):
        """Records are append-only; older ones have no topology_groups key."""
        legacy = dict(self.record)
        legacy.pop("topology_groups")
        self.assertEqual(
            report.render_record(legacy, "harness-selftest"),
            report.render_record(self.record, "harness-selftest"),
        )

    def test_supersedes_with_no_note_renders_the_bare_record_id(self):
        """Unchanged existing behaviour: no note -> just the id (or '(none)')."""
        record = report.build_record(
            tb=self.tb,
            pdk=self.pdk,
            points=self.points,
            results=self.results,
            ngspice="ngspice-46",
            repo_root=SIM_DIR,
            record_id="20260729-153000-1a7ef75",
            started_utc="2026-07-29T15:30:00+00:00",
            wall_seconds=9.5,
            supersedes="20260731-194124-afa338c",
        )
        text = report.render_record(record, "harness-selftest")
        supersedes_line = next(
            ln for ln in text.splitlines() if "**Supersedes**" in ln
        )
        self.assertEqual(
            supersedes_line, "- **Supersedes**: 20260731-194124-afa338c"
        )

    def test_supersedes_absent_still_renders_none(self):
        text = report.render_record(self.record, "harness-selftest")
        self.assertIn("- **Supersedes**: (none)", text)

    def test_supersedes_note_renders_the_qualifier_after_the_record_id(self):
        """sim/README.md's per-bench supersession precedent: `<id> -- <note>`."""
        record = report.build_record(
            tb=self.tb,
            pdk=self.pdk,
            points=self.points,
            results=self.results,
            ngspice="ngspice-46",
            repo_root=SIM_DIR,
            record_id="20260729-153000-1a7ef75",
            started_utc="2026-07-29T15:30:00+00:00",
            wall_seconds=9.5,
            supersedes="20260731-194124-afa338c",
            supersedes_note="switching-timing half only",
        )
        text = report.render_record(record, "harness-selftest")
        self.assertIn(
            "- **Supersedes**: 20260731-194124-afa338c -- switching-timing half only",
            text,
        )

    def test_supersedes_note_without_supersedes_id_is_ignored(self):
        """A note with no id to attach to falls back to the '(none)' rendering."""
        record = report.build_record(
            tb=self.tb,
            pdk=self.pdk,
            points=self.points,
            results=self.results,
            ngspice="ngspice-46",
            repo_root=SIM_DIR,
            record_id="20260729-153000-1a7ef75",
            started_utc="2026-07-29T15:30:00+00:00",
            wall_seconds=9.5,
            supersedes_note="orphaned note",
        )
        text = report.render_record(record, "harness-selftest")
        self.assertIn("- **Supersedes**: (none)", text)

    def test_rendering_tolerates_a_record_written_before_supersedes_note(self):
        """Records are append-only; older ones have no supersedes_note key."""
        legacy = dict(self.record)
        legacy.pop("supersedes_note", None)
        self.assertEqual(
            report.render_record(legacy, "harness-selftest"),
            report.render_record(self.record, "harness-selftest"),
        )

    def test_netlist_snapshot_is_frozen_and_append_only(self):
        experiment = self.tb.experiment_dir
        path = report.write_netlist_snapshot(self.tb, experiment, "20260729-153000-1a7ef75")
        self.assertEqual(path.parent.name, report.SNAPSHOT_DIR)
        self.assertIn("v1 out 0 dc {vdd_val}", path.read_text())
        self.assertIn(self.tb.netlist_sha256, path.read_text())
        with self.assertRaises(report.RecordExists):
            report.write_netlist_snapshot(self.tb, experiment, "20260729-153000-1a7ef75")


class PartialRunRecordTests(unittest.TestCase):
    """#271: a run that raised out of run_grid() must mint an explicitly
    partial record instead of one that reads as a clean, complete pass just
    because every point that DID complete happened to be "ok".
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        tb_dir = root / "harness-selftest" / "testbench"
        tb_dir.mkdir(parents=True)
        (tb_dir / "x.spice").write_text("v1 out 0 dc {vdd_val}\n")
        (tb_dir / "tb.json").write_text(
            json.dumps(
                {"name": "harness-selftest", "netlist": "x.spice", "measure": {"vout": "v(out)"}}
            )
        )
        self.tb = testbench.load(tb_dir)
        self.pdk = fake_pdk(root / "gf180mcuD")
        self.points = corners.build_grid(
            corners.resolve_corners(["mos"]), (-40, 27, 125), corners.supply_points(3.3, 0.10)
        )
        self.assertGreater(len(self.points), 5)
        # Every completed point looks perfectly clean -- the failure mode this
        # guards against: a naive `n_ok == len(results)` check alone would
        # call this a PASS despite most of the grid never having run.
        self.completed = [
            runner.PointResult(point=p, status="ok", measurements={"vout": 1.0})
            for p in self.points[:3]
        ]

    def _build(self, **overrides):
        kwargs = dict(
            tb=self.tb,
            pdk=self.pdk,
            points=self.points,
            results=self.completed,
            ngspice="ngspice-46",
            repo_root=SIM_DIR,
            record_id="20260906-000000-abc1234",
            started_utc="2026-09-06T00:00:00+00:00",
            wall_seconds=42.0,
        )
        kwargs.update(overrides)
        return report.build_record(**kwargs)

    def test_fewer_results_than_points_is_detected_as_partial(self):
        record = self._build()
        self.assertTrue(record["partial"])
        self.assertEqual(record["status"], "error")

    def test_a_complete_grid_is_not_marked_partial(self):
        full_results = [
            runner.PointResult(point=p, status="ok", measurements={"vout": 1.0})
            for p in self.points
        ]
        record = self._build(results=full_results)
        self.assertFalse(record["partial"])
        self.assertEqual(record["status"], "pass")

    def test_points_run_reflects_only_what_completed(self):
        record = self._build()
        self.assertEqual(record["grid"]["points_run"], 3)
        self.assertEqual(record["grid"]["points"], len(self.points))
        self.assertEqual(record["grid"]["points_ok"], 3)

    def test_the_abort_reason_is_carried_and_rendered(self):
        record = self._build(
            abort_reason="OSError: [Errno 2] No such file or directory: 'x.log'"
        )
        text = report.render_record(record, "harness-selftest")
        self.assertIn("PARTIAL RUN", text)
        self.assertIn("OSError", text)
        self.assertIn(f"{len(self.completed)}/{len(self.points)}", text)

    def test_partial_does_not_read_as_a_clean_pass_in_the_overall_verdict(self):
        record = self._build()
        text = report.render_record(record, "harness-selftest")
        self.assertIn("**Overall: ERROR**", text)
        self.assertNotIn("**Overall: PASS**", text)

    def test_a_complete_grid_renders_no_partial_note(self):
        full_results = [
            runner.PointResult(point=p, status="ok", measurements={"vout": 1.0})
            for p in self.points
        ]
        record = self._build(results=full_results)
        text = report.render_record(record, "harness-selftest")
        self.assertNotIn("PARTIAL RUN", text)


class MultiTopologyRenderingTests(unittest.TestCase):
    """A deck with several sub-circuits renders one sub-table per topology.

    Mirrors the shape sim/devchar-delay needs: unstarved ring metrics, an
    inverter-chain delay, and a bare-device drive current that the manifest
    deliberately leaves ungrouped.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        tb_dir = root / "devchar-example" / "testbench"
        tb_dir.mkdir(parents=True)
        (tb_dir / "x.spice").write_text("v1 out 0 dc {vdd_val}\n")
        (tb_dir / "tb.json").write_text(
            json.dumps(
                {
                    "name": "devchar-example",
                    "netlist": "x.spice",
                    "measure": {
                        "r1_fosc": "v(a)",
                        "r1_tstage": "v(b)",
                        "ch_tpd": "v(c)",
                        "dc_idn": "v(d)",
                    },
                    "topology_groups": {
                        "ring1x": {
                            "description": "unstarved 5-stage ring, 1x sizing",
                            "measures": ["r1_fosc", "r1_tstage"],
                        },
                        "chain": ["ch_tpd"],
                    },
                    "checks": {"ch_tpd": {"max": 1.0e-9}},
                }
            )
        )
        self.tb = testbench.load(tb_dir)
        self.pdk = fake_pdk(root / "gf180mcuD")
        self.points = corners.build_grid(
            corners.resolve_corners(["mos"]), (-40, 27, 125), corners.supply_points(3.3, 0.10)
        )
        self.results = [
            runner.PointResult(
                point=p,
                status="ok",
                measurements={
                    "r1_fosc": 1.0e9 + i * 1.0e6,
                    "r1_tstage": 1.0e-11,
                    "ch_tpd": 2.0e-9,  # violates the max check, in 'chain' only
                    "dc_idn": 1.0e-3,
                },
            )
            for i, p in enumerate(self.points)
        ]
        self.record = report.build_record(
            tb=self.tb,
            pdk=self.pdk,
            points=self.points,
            results=self.results,
            ngspice="ngspice-46",
            repo_root=SIM_DIR,
            record_id="20260729-153000-1a7ef75",
            started_utc="2026-07-29T15:30:00+00:00",
            wall_seconds=9.5,
        )
        self.text = report.render_record(self.record, "devchar-example")

    def _block(self, topology: str) -> str:
        """The rendered lines belonging to one topology's sub-table."""
        captions = [f"  **{g['name']}**" for g in self.record["topology_groups"]]
        marker = f"  **{topology}**"
        start = self.text.index(marker)
        ends = [self.text.index(c) for c in captions if self.text.index(c) > start]
        return self.text[start : min(ends)] if ends else self.text[start:]

    def test_the_record_carries_the_grouping_with_an_ungrouped_fallback(self):
        self.assertEqual(
            [g["name"] for g in self.record["topology_groups"]],
            ["ring1x", "chain", testbench.UNGROUPED_TOPOLOGY],
        )

    def test_one_sub_table_per_topology_instead_of_one_flat_table(self):
        self.assertIn("| corner-id | r1_fosc | r1_tstage | pass/fail |", self.text)
        self.assertIn("| corner-id | ch_tpd | pass/fail |", self.text)
        self.assertIn("| corner-id | dc_idn | pass/fail |", self.text)
        self.assertNotIn(
            "| corner-id | r1_fosc | r1_tstage | ch_tpd | dc_idn | pass/fail |", self.text
        )

    def test_group_captions_carry_the_description_when_given(self):
        self.assertIn("**ring1x** — unstarved 5-stage ring, 1x sizing", self.text)
        self.assertIn("**chain**\n", self.text)  # no description declared

    def test_an_ungrouped_measurement_still_gets_a_table(self):
        self.assertIn(f"**{testbench.UNGROUPED_TOPOLOGY}**", self.text)
        self.assertIn("dc_idn", self._block(testbench.UNGROUPED_TOPOLOGY))

    def test_a_failure_appears_only_in_its_own_topology_table(self):
        chain = self._block("chain")
        ring = self._block("ring1x")
        self.assertIn("FAIL — ch_tpd max=", chain)
        self.assertNotIn("FAIL", ring)
        self.assertIn("| PASS |", ring)
        self.assertIn("**Overall: FAIL**", self.text)

    def test_every_point_appears_in_every_sub_table(self):
        for topology in ("ring1x", "chain", testbench.UNGROUPED_TOPOLOGY):
            block = self._block(topology)
            for point in self.points:
                self.assertIn(f"`{point.corner_id}`", block, topology)

    def test_the_spread_table_names_each_measurement_s_topology(self):
        self.assertIn(
            "| topology | measurement | min | max | mean | spread % | limits |", self.text
        )
        self.assertIn("| `ring1x` | `r1_fosc` |", self.text)
        self.assertIn("| `chain` | `ch_tpd` |", self.text)
        self.assertIn(f"| `{testbench.UNGROUPED_TOPOLOGY}` | `dc_idn` |", self.text)

    def test_grid_level_failures_are_reported_once_for_the_whole_record(self):
        summary = report.summarize(self.results, self.tb.measure_names)
        failures = report.evaluate_checks(
            {"r1_fosc": {"max_spread_pct": 0.1}}, self.results, summary
        )
        self.assertEqual([f["at"] for f in failures], ["grid"])
        record = dict(self.record)
        record["checks"] = dict(self.record["checks"])
        record["checks"]["failures"] = failures
        record["checks"]["spec"] = {"r1_fosc": {"max_spread_pct": 0.1}}
        record["status"] = "fail"
        text = report.render_record(record, "devchar-example")
        self.assertEqual(text.count("Grid-level check failures:"), 1)

    def test_every_ratified_field_survives_the_grouped_layout(self):
        for field in RecordRenderingTests.RATIFIED_FIELDS:
            self.assertIn(f"**{field}**", self.text, f"missing ratified field {field!r}")


if __name__ == "__main__":
    unittest.main()
