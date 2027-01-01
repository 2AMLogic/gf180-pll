#!/usr/bin/env python3
"""The #405 re-lock profile and its measurement (#395, DR-011 Decision 4).

`sim/supply-sensitivity/testbench/relock_campaign.sh` is the shell campaign
that measures the post-supply-step re-lock time: the step/ramp deck with the
high-plateau hold pushed to `t_ramp` = 76.8 us, and `relock_measurement.sh`
reading the per-REFERENCE-cycle phase trace it produces. This module tests the
*batch* port of both -- the `rlk` profile of `sim/supply-sensitivity/
testbench-dyn` and `derive.py`'s `relock_measures` -- without a simulator:

  * the profile carries exactly the shell campaign's timing, read out of
    `relock_campaign.sh` itself rather than retyped here, and leaves the three
    profiles that came before it untouched;
  * every reported measure is checked on SYNTHETIC traces whose settling curve
    is closed-form, so the crossing instants, the decay law and the sign-change
    count are all known analytically -- the same approach
    `test_supply_sensitivity_phase_trace.py` takes to the extraction itself;
  * a trace that never settles reports `>hold` -- a lower bound -- and never a
    number;
  * and one end-to-end pass takes a synthetic `supply_transient_full.csv` on
    the REAL rlk profile through `derive_tables`, joins and all.

    python3 -m unittest discover -s sim/tests -v

No PDK, no ngspice, no network.
"""

from __future__ import annotations

import math
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

SIM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM))

from harness import derived as derived_mod  # noqa: E402
from harness.derived import load_module  # noqa: E402

EXP = SIM / "supply-sensitivity"
TB = EXP / "testbench"
DYN = EXP / "testbench-dyn"
op = load_module(TB / "op_points.py")
dyn = load_module(DYN / "derive.py")
campaign = load_module(TB / "campaign.py")

CAMPAIGN_SH = TB / "relock_campaign.sh"
#: The detector assert edge and the steady-state control the manifest joins.
LD_WINDOW = SIM / "lock-detector" / "corners" / "20260916-052313-b1633b5" / "window_edges.csv"
STEADY_CTRL = EXP / "corners" / "20260901-155456-46b92f8" / "supply_steady.csv"

TREF = 1.0 / campaign.KFREF          # 80 ns at the campaign's 12.5 MHz reference
V_LO, V_HI = 3.30, 3.63


def _shell_exports(path: Path) -> dict[str, str]:
    """`export NAME=value` lines of a shell script, as a map."""
    return dict(re.findall(r"^export (\w+)=(\S+)$", path.read_text(), flags=re.MULTILINE))


def _table(tables, name):
    return next(t for t in tables if t.name == name)


def _rows(table) -> list[dict]:
    return [dict(zip(table.columns, row)) for row in table.rows]


# --------------------------------------------------------------------------
# the profile
# --------------------------------------------------------------------------

class TestRelockProfile(unittest.TestCase):
    """The batch profile is relock_campaign.sh's own timing, not a retyping."""

    def test_the_hold_is_the_shell_campaigns_exported_profile(self):
        exports = _shell_exports(CAMPAIGN_SH)
        want = op.profile_params("rlk")
        for env, key in (("SIM_DYN_TRAMP", "t_ramp"), ("SIM_DYN_TREND", "t_rend"),
                         ("SIM_DYN_TSTOP", "tstop")):
            self.assertIn(env, exports, CAMPAIGN_SH.name)
            self.assertEqual(op._suffix_seconds(exports[env]),
                             op._suffix_seconds(want[key]), env)
        # p7/p8 are pinned to the escalated run's OWN instants, so the profile is
        # identical to xhi everywhere before its t_ramp.
        for env, probe in (("SIM_DYN_TA_HI", "p7"), ("SIM_DYN_TB_HI", "p8")):
            self.assertAlmostEqual(op.snap(op._suffix_seconds(exports[env]), campaign.KFREF),
                                   float(want[probe]), delta=1e-15, msg=env)
        self.assertEqual(op._suffix_seconds(want["t_ramp"]), 76.8e-6)

    def test_the_post_step_hold_is_the_711_us_the_campaign_decided_on(self):
        want = op.profile_params("rlk")
        edge_end = op._suffix_seconds(want["t_step"]) + op._suffix_seconds(want["t_edge"])
        hold_s = op._suffix_seconds(want["t_ramp"]) - edge_end
        self.assertAlmostEqual(hold_s * 1e6, 71.1, places=6)
        self.assertAlmostEqual(hold_s * 1e6 / dyn.TAU_LOOP_US, 7.64, delta=0.01)
        # ... and the ramp rate and post-ramp hold the campaign preserves.
        t_rend = op._suffix_seconds(want["t_rend"])
        rate = (float(want["v_hi"]) - float(want["v_end"])) / (t_rend - op._suffix_seconds(want["t_ramp"]))
        self.assertAlmostEqual(rate * 1e-3, 103.0, delta=0.2)   # V/s -> mV/us
        self.assertAlmostEqual(op._suffix_seconds(want["tstop"]) - t_rend, 8.0e-6, places=12)

    def test_every_probe_is_snapped_onto_a_reference_half_period(self):
        want = op.profile_params("rlk")
        for index in range(1, 13):
            instant = float(want[f"p{index}"])
            self.assertAlmostEqual(op.snap(instant, campaign.KFREF), instant, delta=1e-15,
                                   msg=f"p{index}")
            self.assertLess(instant, op._suffix_seconds(want["tstop"]), f"p{index}")

    def test_the_three_profiles_that_came_before_it_are_untouched(self):
        """The frozen-log check owns the values; this owns the invariant."""
        self.assertEqual(list(op.PROFILES), ["dflt", "xhi", "xend", "rlk"])
        self.assertEqual(op.profile_params("xhi") | {
            k: op.profile_params("rlk")[k] for k in ("t_ramp", "t_rend", "tstop")
            }, {**op.profile_params("rlk"), "p9": op.profile_params("xhi")["p9"],
                "p10": op.profile_params("xhi")["p10"], "p11": op.profile_params("xhi")["p11"],
                "p12": op.profile_params("xhi")["p12"]})

    def test_the_grid_runs_rlk_only_at_the_campaigns_three_cells(self):
        fragment = op.emit_dyn(SimpleNamespace(vctrl=lambda *a: 2.16, record_id="fixture"))
        cells = {(block["corners"][0], block["temperatures_c"][0]) for block in fragment["grid"]
                 if "rlk" in block["axes"]["prof"]}
        self.assertEqual(cells, set(op.DYN_CELLS))
        self.assertEqual(len(fragment["grid"]), len(op.DYN_CELLS))
        for block in fragment["grid"]:
            self.assertEqual(block["supplies"], ["nom"])
            self.assertEqual(block["axes"]["prof"], list(op.PROFILES))
        self.assertIn("rlk", fragment["sweeps"]["prof"]["points"])

    def test_rlk_outranks_xhi_but_never_displaces_xends_criterion_3_reading(self):
        self.assertEqual(dyn.PROF_RANK["xend"], 2, "the reported rank of a committed row")
        self.assertGreater(dyn.CRIT3_RANK["rlk"], dyn.CRIT3_RANK["xhi"])
        self.assertGreater(dyn.CRIT3_RANK["xend"], dyn.CRIT3_RANK["rlk"])


# --------------------------------------------------------------------------
# the measurement, on closed-form synthetic phase traces
# --------------------------------------------------------------------------

EDGE_END = 5.7e-6                    # t_step + t_edge of every profile
HOLD_END = 76.8e-6                   # the rlk profile's t_ramp
T_STEP = 5.6e-6
TAU_S = dyn.TAU_LOOP_US * 1e-6       # the loop's own dominant-pole tau
PHI_SET = 0.2                        # the asymptote the tail decays to, ns
PHI_AMPL = 12.0                      # the excursion the step throws it to, ns
LD_ASSERT_NS = 1.2                   # typical/27 C in window_edges.csv


def decaying_phi(t: float) -> float:
    """A first-order tail: closed-form, so every threshold crossing is known."""
    return PHI_SET + PHI_AMPL * math.exp(-(t - EDGE_END) / TAU_S)


def crossing_us(limit: float) -> float:
    """When `decaying_phi` falls to `limit`, in us after the step edge."""
    return TAU_S * math.log(PHI_AMPL / (limit - PHI_SET)) * 1e6


def build_phase(phi, *, lock_from: float | None = EDGE_END, pre_phi: float = PHI_SET,
                hold_end: float = HOLD_END):
    """A whole-profile phase trace: one row per reference cycle, REF-aligned."""
    rows = []
    t = 0.5 * TREF
    while t < hold_end:
        if t < EDGE_END:
            value = pre_phi
        else:
            value = phi(t)
        lock = V_HI if lock_from is not None and t >= lock_from else 0.0
        rows.append((t, value, lock, 2.16, V_HI if t > EDGE_END else V_LO))
        t += TREF
    return rows


def measure(phase, **kwargs):
    return dyn.relock_measures(phase, t_step=T_STEP, edge_end=EDGE_END, hold_end=HOLD_END,
                               v_hi=V_HI, ld_assert_ns=LD_ASSERT_NS, **kwargs)


class TestRelockMeasuresOnASettlingCurve(unittest.TestCase):
    """Each reported measure, on a tail whose answer is known analytically."""

    def setUp(self):
        self.out = measure(build_phase(decaying_phi))
        self.assertIsNotNone(self.out)

    def test_the_hold_is_the_711_us_and_889_reference_cycles_the_profile_buys(self):
        # 71.1 us of hold at a 12.5 MHz reference: 889 whole cycles between the
        # first REF crossing at or after the edge and the last before t_ramp.
        self.assertAlmostEqual(self.out["hold_us"], 71.1 - TREF * 1e6, delta=0.09)
        self.assertAlmostEqual(self.out["hold_tau"], 7.64, delta=0.02)
        self.assertEqual(self.out["n_cycles"], 889)

    def test_the_asymptote_and_the_peak_are_measured_not_assumed(self):
        self.assertAlmostEqual(self.out["phi_settled_ns"], PHI_SET, delta=0.01)
        self.assertAlmostEqual(self.out["phi_peak_ns"], PHI_SET + PHI_AMPL, delta=0.05)
        self.assertLess(self.out["t_phipeak_us"], 0.1)
        self.assertAlmostEqual(self.out["phi_pre_ns"], PHI_SET, places=9)

    def test_each_threshold_is_crossed_where_the_closed_form_says(self):
        for key, limit in (("t_relock_assert_s", LD_ASSERT_NS),
                           ("t_relock_1ns_s", campaign.ACC_PHI_S * 1e9)):
            with self.subTest(key=key):
                self.assertIsNotNone(self.out[key])
                # The answer is a sample instant, so it lands within one
                # reference cycle above the closed-form crossing.
                delta = self.out[key] * 1e6 - crossing_us(limit)
                self.assertGreaterEqual(delta, 0.0, key)
                self.assertLess(delta, TREF * 1e6, key)
        # The detector's own assert edge is a LOOSER threshold than the
        # ratified 1 ns bound at this corner, so it is reached first.
        self.assertLess(self.out["t_relock_assert_s"], self.out["t_relock_1ns_s"])

    def test_the_full_lock_criterion_needs_phase_and_frequency_together(self):
        # On this tail the phase bound is the binding half: the frequency error
        # is already inside ACC_FERR long before |phi| reaches 1 ns.
        self.assertAlmostEqual(self.out["t_lockcrit_s"], self.out["t_relock_1ns_s"], places=12)

    def test_the_flag_is_reported_from_when_it_comes_up_and_stays_up(self):
        late = measure(build_phase(decaying_phi, lock_from=EDGE_END + 30e-6))
        self.assertAlmostEqual(late["t_lockflag_s"] * 1e6, 30.0, delta=TREF * 1e6)

    def test_the_decay_fit_recovers_the_loops_own_tau_and_no_ringing(self):
        self.assertAlmostEqual(self.out["tau_ratio"], 1.0, delta=0.05)
        self.assertGreater(self.out["fit_r2"], 0.999)
        self.assertGreaterEqual(self.out["fit_n"], dyn.FIT_MIN_N)
        self.assertEqual(self.out["e_sign_changes"], 0)

    def test_the_per_tau_table_shrinks_by_one_pole_per_tau(self):
        decay = self.out["decay"]
        self.assertGreaterEqual(len(decay), 5)
        for k, _start, _end, _e0, _e1, shrink in decay[:4]:
            with self.subTest(k=k):
                self.assertAlmostEqual(shrink, math.exp(-1.0), delta=0.02)

    def test_a_momentary_late_excursion_is_not_reported_as_the_answer(self):
        """The backward scan is the whole point: a ringing tail that pops back
        through the threshold at 60 us re-lands the answer after 60 us."""
        phase = build_phase(decaying_phi)
        bump = next(i for i, row in enumerate(phase) if row[0] - EDGE_END >= 60e-6)
        phase[bump] = (phase[bump][0], 5.0, *phase[bump][2:])
        out = measure(phase)
        self.assertGreater(out["t_relock_1ns_s"] * 1e6, 60.0)
        self.assertLess(out["t_relock_1ns_s"] * 1e6, 60.0 + 2 * TREF * 1e6)


class TestRelockMeasuresWhenItDoesNotSettle(unittest.TestCase):
    """A threshold never satisfied by the hold's end is a LOWER BOUND."""

    def test_a_tail_that_never_settles_reports_hold_for_every_threshold(self):
        out = measure(build_phase(lambda t: 3.0, lock_from=None))
        self.assertIsNotNone(out)
        for key in ("t_relock_assert_s", "t_relock_1ns_s", "t_lockcrit_s", "t_lockflag_s"):
            self.assertIsNone(out[key], key)
        self.assertEqual(dyn._hold(out["t_relock_1ns_s"]), ">hold")

    def test_a_tail_slower_than_the_hold_settles_on_no_threshold_but_the_loosest(self):
        slow = lambda t: PHI_SET + PHI_AMPL * math.exp(-(t - EDGE_END) / (3 * TAU_S))  # noqa: E731
        out = measure(build_phase(slow))
        self.assertIsNone(out["t_relock_1ns_s"])
        self.assertIsNone(out["t_lockcrit_s"])
        self.assertIsNotNone(out["t_relock_assert_s"])
        self.assertGreater(out["tau_ratio"], 1.0, "slower than the loop's own pole")

    def test_an_under_damped_tail_rings_through_its_own_asymptote(self):
        ring = lambda t: PHI_SET + PHI_AMPL * math.exp(-(t - EDGE_END) / TAU_S) * math.cos(  # noqa: E731
            2 * math.pi * (t - EDGE_END) / (4 * TAU_S))
        out = measure(build_phase(ring))
        self.assertGreaterEqual(out["e_sign_changes"], 3)
        # ... and the single-pole fit no longer describes it.
        self.assertTrue(out["fit_r2"] is None or out["fit_r2"] < 0.99)

    def test_a_hold_too_short_to_measure_is_not_a_measurement(self):
        short = build_phase(decaying_phi, hold_end=EDGE_END + 40 * TREF)
        self.assertLess(len([r for r in short if r[0] >= EDGE_END]), dyn.MIN_HOLD_CYCLES)
        self.assertIsNone(dyn.relock_measures(
            short, t_step=T_STEP, edge_end=EDGE_END, hold_end=EDGE_END + 40 * TREF,
            v_hi=V_HI, ld_assert_ns=LD_ASSERT_NS))

    def test_a_frequency_error_alone_withholds_the_full_lock_criterion(self):
        """|phi| inside 1 ns the whole hold, but drifting: phase alone is not lock."""
        drift = lambda t: 0.5 - 1.0e-3 * (t - EDGE_END) * 1e6 / 71.1  # noqa: E731
        out = measure(build_phase(drift, pre_phi=0.5))
        self.assertIsNotNone(out["t_relock_1ns_s"])
        # -d(phi)/dt = 1 ns over 71.1 us = 1.4e-5 -- inside ACC_FERR, so lock
        # holds; ten times that slope is not.
        self.assertIsNotNone(out["t_lockcrit_s"])
        fast = lambda t: 0.5 * math.cos(2 * math.pi * (t - EDGE_END) / (8 * TREF))  # noqa: E731
        self.assertIsNone(measure(build_phase(fast, pre_phi=0.5))["t_lockcrit_s"])


# --------------------------------------------------------------------------
# end to end: the real profile, a synthetic waveform, the declared joins
# --------------------------------------------------------------------------

def _trapezoid(u: float, high: float) -> float:
    """One 80 ns reference cycle: a 15 ns rise crossing mid-level at u = 20 ns.

    Linear segments, so the extraction's linear interpolation between the two
    straddling samples recovers the crossing instant exactly.
    """
    u = u % TREF
    if u < 12.5e-9:
        return 0.0
    if u < 27.5e-9:
        return high * (u - 12.5e-9) / 15e-9
    if u < 52.5e-9:
        return high
    if u < 67.5e-9:
        return high * (67.5e-9 - u) / 15e-9
    return 0.0


def write_trace(path: Path, params: dict, phi, *, dt: float = 5e-12, lock_from: float) -> None:
    """A synthetic `supply_transient_full.csv` for one profile, sampled at `dt`."""
    t_step = op._suffix_seconds(params["t_step"])
    t_edge = op._suffix_seconds(params["t_edge"])
    t_ramp = op._suffix_seconds(params["t_ramp"])
    t_rend = op._suffix_seconds(params["t_rend"])
    tstop = op._suffix_seconds(params["tstop"])
    v_lo, v_hi, v_end = (float(params[k]) for k in ("v_lo", "v_hi", "v_end"))
    steps = int(round(tstop / dt))
    out = []
    for k in range(steps + 1):
        t = k * dt
        if t <= t_step:
            vdd = v_lo
        elif t < t_step + t_edge:
            vdd = v_lo + (v_hi - v_lo) * (t - t_step) / t_edge
        elif t <= t_ramp:
            vdd = v_hi
        elif t < t_rend:
            vdd = v_hi + (v_end - v_hi) * (t - t_ramp) / (t_rend - t_ramp)
        else:
            vdd = v_end
        ref = _trapezoid(t - 20e-9, v_lo)
        fb = _trapezoid(t - 20e-9 - phi(t) * 1e-9, v_lo)
        lock = v_hi if t >= lock_from else 0.0
        out.append("%.9e %.6e %.9e %.6e %.9e %.6e %.9e %.6e %.9e %.6e\n"
                   % (t, 2.16, t, lock, t, vdd, t, fb, t, ref))
    path.write_text("".join(out))


DYN_MEASUREMENTS = {
    "ferr_lo": 1e-5, "ferr_hi": -2e-5, "ferr_end": 5e-5,
    "fout_lo": 100e6, "fout_hi": 100e6, "fout_end": 100e6,
    "lock_hi": 3.63, "phi07": 1.05e-9, "phi08": 1.02e-9,
}


class TestRelockTablesEndToEnd(unittest.TestCase):
    """`derive_tables` on the real rlk profile and the real joins."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.params = {
            **op.profile_params("rlk"),
            "fref": "12.5e6", "nratio": "8", "vctrl0": "2.1618",
            **op.static_params(5, "typical"),
        }
        cls.path = Path(cls.tmp.name) / "supply_transient_full.csv"
        write_trace(cls.path, cls.params, decaying_phi, dt=5e-9,
                    lock_from=EDGE_END + 30e-6)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _point(self, prof: str = "rlk", corner: str = "typical", temp: float = 27):
        return SimpleNamespace(
            corner=corner, corner_id=f"f100b5vc2p1618{corner}_{prof}", temp_c=temp, vdd=V_LO,
            axes={"cell": f"f100b5vc2p1618{corner}", "prof": prof},
            params=dict(self.params), measurements=dict(DYN_MEASUREMENTS),
            raw=lambda name: SimpleNamespace(exists=self.path.is_file, path=self.path))

    def _run(self, points):
        joins = {dyn.LD_WINDOW_JOIN: derived_mod.read_join_csv(dyn.LD_WINDOW_JOIN, LD_WINDOW),
                 dyn.STEADY_CTRL_JOIN: derived_mod.read_join_csv(dyn.STEADY_CTRL_JOIN, STEADY_CTRL)}
        return SimpleNamespace(points=tuple(points), failed_points=(), joins=joins,
                               join=joins.__getitem__)

    def test_the_declared_joins_are_committed_and_carry_this_corners_row(self):
        for alias, path in ((dyn.LD_WINDOW_JOIN, LD_WINDOW), (dyn.STEADY_CTRL_JOIN, STEADY_CTRL)):
            self.assertTrue(path.is_file(), alias)
        manifest = (DYN / "tb_manifest.json").read_text()
        for rel in ("lock-detector/corners/20260916-052313-b1633b5/window_edges.csv",
                    "supply-sensitivity/corners/20260901-155456-46b92f8/supply_steady.csv"):
            self.assertIn(rel, manifest)

    def test_one_row_per_rlk_corner_with_every_measure_populated(self):
        tables = dyn.derive_tables(self._run([self._point()]))
        table = _table(tables, "relock_measurement")
        self.assertIsNone(table.verdict)
        rows = _rows(table)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual((row["bundle"], row["temp_c"], row["prof"]), ("typical", "27", "rlk"))
        self.assertEqual(row["steady_lock_ok"], "yes")
        self.assertAlmostEqual(float(row["ld_assert_ns"]), LD_ASSERT_NS, places=6)
        self.assertEqual(int(row["n_cycles"]), 889)
        self.assertAlmostEqual(float(row["hold_tau"]), 7.64, delta=0.02)
        for column, limit in (("t_relock_assert_us", LD_ASSERT_NS),
                              ("t_relock_1ns_us", campaign.ACC_PHI_S * 1e9)):
            self.assertNotEqual(row[column], ">hold", column)
            # The extraction's own interpolation is inside a ns of the
            # closed-form crossing, so the measure is too.
            self.assertAlmostEqual(float(row[column]), crossing_us(limit), delta=0.2, msg=column)
        self.assertAlmostEqual(float(row["t_lockflag_us"]), 30.0, delta=0.1)
        self.assertAlmostEqual(float(row["tau_ratio"]), 1.0, delta=0.05)
        self.assertEqual(int(row["e_sign_changes"]), 0)
        # the free self-check: the deck's own .measure against the trace
        self.assertAlmostEqual(float(row["phi07_trace_ns"]), decaying_phi(float(self.params["p7"])),
                               delta=0.05)
        self.assertAlmostEqual(float(row["phi08_meas_ns"]), 1.02, places=4)
        decay = _rows(_table(tables, "relock_decay_law"))
        self.assertGreaterEqual(len(decay), 5)
        self.assertAlmostEqual(float(decay[1]["shrink"]), math.exp(-1.0), delta=0.02)
        self.assertEqual({r["bundle"] for r in decay}, {"typical"})

    def test_the_criterion_3_row_still_grades_and_rlk_does_not_break_it(self):
        tables = dyn.derive_tables(self._run([self._point()]))
        dynamic = _rows(_table(tables, "supply_dynamic"))
        self.assertEqual(len(dynamic), 1)
        self.assertEqual(dynamic[0]["prof"], "rlk")
        self.assertEqual(dynamic[0]["rank"], dyn.PROF_RANK["rlk"])
        self.assertEqual(dynamic[0]["row_verdict"], "stays-locked")
        self.assertEqual(_table(tables, "supply_dynamic").verdict, "pass")

    def test_a_run_without_the_rlk_profile_leaves_the_tables_empty_not_missing(self):
        point = self._point(prof="xend")
        point.params["tstop"] = self.params["tstop"]      # the synthetic trace's own length
        tables = dyn.derive_tables(self._run([point]))
        for name in ("relock_measurement", "relock_decay_law"):
            table = _table(tables, name)
            self.assertEqual(table.rows, ())
            self.assertIsNone(table.verdict, name)
            self.assertIn("empty by construction", table.notes[0])

    def test_a_missing_detector_row_leaves_the_measurement_incomplete(self):
        point = self._point(corner="fs", temp=27)
        tables = dyn.derive_tables(self._run([point]))
        table = _table(tables, "relock_measurement")
        self.assertEqual((table.rows, table.verdict), ((), "incomplete"))
        self.assertIn(point.corner_id, table.notes[0])


if __name__ == "__main__":
    unittest.main()
