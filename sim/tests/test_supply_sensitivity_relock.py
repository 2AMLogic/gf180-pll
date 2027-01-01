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

import hashlib
import json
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
#: The two detector ladders and the pre-trim control (a negative test).
LD_WINDOW = SIM / "lock-detector" / "corners" / "20260916-052313-b1633b5" / "window_edges.csv"
LD_TRIMMED = SIM / "lock-detector" / "corners" / "20261114-091604-ffbc0e2" / "window_edges.csv"
PRE_TRIM_CTRL = EXP / "corners" / "20260901-155456-46b92f8" / "supply_steady.csv"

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
LD_ASSERT_NS = 1.2                   # historical edge at typical/27 C and ss/-40 C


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


def measure(cycles):
    return dyn.relock_measures(cycles, t_step=T_STEP, edge_end=EDGE_END, hold_end=HOLD_END,
                               tref=TREF, v_hi=V_HI, ld_assert_ns=LD_ASSERT_NS,
                               ld_assert_trimmed_ns=1.0)


def unpair(cycles, start_us: float, stop_us: float):
    """Take the feedback edge away from every cycle in a span after the edge."""
    return [(row[0], None, *row[2:]) if start_us <= (row[0] - EDGE_END) * 1e6 < stop_us else row
            for row in cycles]


PHASE_TIMES = ("t_relock_assert_s", "t_relock_assert_trimmed_s", "t_relock_1ns_s", "t_lockcrit_s")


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
                           ("t_relock_assert_trimmed_s", 1.0),
                           ("t_relock_1ns_s", campaign.ACC_PHI_S * 1e9)):
            with self.subTest(key=key):
                self.assertIsNotNone(self.out[key])
                # The answer is a sample instant, so it lands within one
                # reference cycle above the closed-form crossing.
                delta = self.out[key] * 1e6 - crossing_us(limit)
                self.assertGreaterEqual(delta, 0.0, key)
                self.assertLess(delta, TREF * 1e6, key)
        # The historical edge is looser than the ratified 1 ns bound.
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
        for key in (*PHASE_TIMES, "t_lockflag_s"):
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
            tref=TREF, v_hi=V_HI, ld_assert_ns=LD_ASSERT_NS))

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


class TestRelockMeasuresAcrossMissingCycles(unittest.TestCase):
    """A reference cycle with no feedback edge is not a locked cycle."""

    def setUp(self):
        self.cycles = build_phase(decaying_phi)
        self.base = measure(self.cycles)

    def test_a_missing_cycle_restarts_every_phase_time_after_it(self):
        out = measure(unpair(self.cycles, 50.0, 50.0 + TREF * 1e6))
        self.assertEqual((out["n_unpaired"], out["n_cycles"]), (1, self.base["n_cycles"] - 1))
        for key in PHASE_TIMES:
            with self.subTest(key=key):
                self.assertGreater(out[key] * 1e6, 50.0)
                self.assertLess(out[key] * 1e6, 50.0 + 2.01 * TREF * 1e6)
        # The flag is its own observable: no feedback edge is needed to read it.
        self.assertEqual(out["t_lockflag_s"], self.base["t_lockflag_s"])

    def test_fewer_than_twenty_cycles_after_the_gap_is_not_the_lock_criterion(self):
        last = self.cycles[-1][0]
        for after, qualifies in ((dyn.LOCK_CYCLES - 1, False), (dyn.LOCK_CYCLES, True)):
            with self.subTest(after=after):
                gap_us = (last - after * TREF - EDGE_END) * 1e6
                out = measure(unpair(self.cycles, gap_us - 0.01, gap_us + 0.01))
                self.assertEqual(out["n_unpaired"], 1)
                self.assertEqual(out["t_lockcrit_s"] is not None, qualifies)
                self.assertIsNotNone(out["t_relock_1ns_s"])

    def test_the_holds_last_reference_edge_must_be_paired(self):
        out = measure(unpair(self.cycles, self.base["hold_us"] - 0.01, 71.1))
        self.assertEqual(out["n_unpaired"], 1)
        for key in PHASE_TIMES:
            self.assertIsNone(out[key], key)
        self.assertEqual(out["t_lockflag_s"], self.base["t_lockflag_s"])
        self.assertEqual(out["hold_us"], self.base["hold_us"])

    def test_an_early_gap_before_a_settled_tail_still_allows_the_later_re_lock(self):
        out = measure(unpair(self.cycles, 1.0, 3.0))
        self.assertEqual(out["n_unpaired"], 25)
        for key in (*PHASE_TIMES, "t_lockflag_s"):
            self.assertEqual(out[key], self.base[key], key)

    def test_a_trace_without_all_its_reference_edges_is_not_a_measurement(self):
        middle = len(self.cycles) // 2
        for name, cycles in (("last", self.cycles[:-1]),
                             ("middle", self.cycles[:middle] + self.cycles[middle + 1:])):
            with self.subTest(missing=name):
                self.assertIsNone(measure(cycles))


class TestDecayFitOnADegenerateWindow(unittest.TestCase):
    def test_a_flat_window_has_no_fit_and_keeps_its_threshold_times(self):
        for level in (9.09, 3.0, 0.1):
            with self.subTest(level=level):
                out = measure(build_phase(lambda t: level if t < 60e-6 else 0.0))
                self.assertEqual((out["tau_meas_us"], out["tau_ratio"], out["fit_r2"]), (None,) * 3)
                self.assertGreater(out["fit_n"], dyn.FIT_MIN_N)
                expected = 54.3 if level > campaign.ACC_PHI_S * 1e9 else 0.0
                self.assertAlmostEqual(out["t_relock_1ns_s"] * 1e6, expected, delta=TREF * 1e6)


# --------------------------------------------------------------------------
# end to end: the real profile, a synthetic waveform, the declared joins
# --------------------------------------------------------------------------

T_RISE = 200e-12                     # the deck's vref rise and fall


def _pulse(u: float, high: float) -> float:
    """The deck's `pulse(0 v_lo 0.5*tref 200p 200p 0.5*tref tref)`, at time u."""
    u = (u - 0.5 * TREF) % TREF
    if u < T_RISE:
        return high * u / T_RISE
    if u < T_RISE + 0.5 * TREF:
        return high
    if u < 2 * T_RISE + 0.5 * TREF:
        return high * (2 * T_RISE + 0.5 * TREF - u) / T_RISE
    return 0.0


def _sample_times(tstop: float, phi, dt: float) -> list[float]:
    """A `dt` grid plus both corners of every REF and FB rise.

    With the corners sampled, linear interpolation recovers each mid-level
    crossing exactly, as the deck's own 100 ps timestep ceiling does.
    """
    times = {k * dt for k in range(int(round(tstop / dt)) + 1)}
    for k in range(int(tstop / TREF)):
        for corner in ((k + 0.5) * TREF, (k + 0.5) * TREF + T_RISE):
            fb = corner
            for _ in range(4):
                fb = corner + phi(fb) * 1e-9
            times |= {t for t in (corner, fb) if 0 <= t <= tstop}
    return sorted(times)


def write_trace(path: Path, params: dict, phi, *, dt: float = 5e-9, lock_from: float,
                dead_fb=(0.0, 0.0), dead_lock=(0.0, 0.0)) -> None:
    """A synthetic `supply_transient_full.csv` for one profile.

    `dead_fb` / `dead_lock` hold that node at zero over a span, keeping every
    timestamp: a missing feedback cycle, a dropped flag.
    """
    t_step = op._suffix_seconds(params["t_step"])
    t_edge = op._suffix_seconds(params["t_edge"])
    t_ramp = op._suffix_seconds(params["t_ramp"])
    t_rend = op._suffix_seconds(params["t_rend"])
    tstop = op._suffix_seconds(params["tstop"])
    v_lo, v_hi, v_end = (float(params[k]) for k in ("v_lo", "v_hi", "v_end"))
    out = []
    for t in _sample_times(tstop, phi, dt):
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
        ref = _pulse(t, v_lo)
        fb = 0.0 if dead_fb[0] <= t < dead_fb[1] else _pulse(t - phi(t) * 1e-9, v_lo)
        lock = v_hi if t >= lock_from and not dead_lock[0] <= t < dead_lock[1] else 0.0
        out.append("%.12e %.6e %.12e %.6e %.12e %.6e %.12e %.6e %.12e %.6e\n"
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
        write_trace(cls.path, cls.params, decaying_phi, lock_from=EDGE_END + 30e-6)
        # What the deck's own .measure reads: the first REF rise after p7 / p8,
        # which is the trig= instant the committed xhi logs print.
        cls.trigger = {"phi07": 36.9201e-6, "phi08": 40.1201e-6}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _point(self, prof: str = "rlk", corner: str = "typical", temp: float = 27, path=None):
        path = path or self.path
        return SimpleNamespace(
            corner=corner, corner_id=f"f100b5vc2p1618{corner}_{prof}", temp_c=temp, vdd=V_LO,
            axes={"cell": f"f100b5vc2p1618{corner}", "prof": prof},
            params={**self.params, **op.static_params(5, corner)}, measurements=dict(DYN_MEASUREMENTS),
            raw=lambda name: SimpleNamespace(exists=path.is_file, path=path))

    def _relock_row(self, **dead) -> dict:
        """The re-lock row of the baseline waveform with one node held dead."""
        path = Path(self.tmp.name) / f"{self.id()}.csv"
        write_trace(path, self.params, decaying_phi, lock_from=EDGE_END + 30e-6, **dead)
        run = self._run([self._point(path=path)], steady_ctrl=self._control())
        table = _table(dyn.derive_tables(run), "relock_measurement")
        self.assertIsNone(table.verdict)
        return _rows(table)[0]

    def _control(self, **overrides):
        row = dict(bundle="typical", temp_c="27", vdd_v="3.63", trim_code="7",
                   lock_lvl_v="3.63", dphi_win_ns="0.01") | overrides
        return derived_mod.JoinTable(alias="steady_ctrl", path=Path("supply_steady.csv"),
                                     columns=tuple(row), rows=(row,))

    def _run(self, points, **joined):
        declared = json.loads((DYN / "tb_manifest.json").read_text())["derived"]["joins"]
        joins = {alias: derived_mod.read_join_csv(alias, SIM / path) for alias, path in declared.items()}
        joins.update(joined)
        return derived_mod.RunView(experiment="supply-sensitivity", measure_names=(),
                                   points=tuple(points), joins=joins)

    def test_the_manifest_pins_both_ladders_and_leaves_the_control_to_the_run(self):
        declared = json.loads((DYN / "tb_manifest.json").read_text())["derived"]["joins"]
        self.assertEqual(SIM / declared["ld_window"], LD_WINDOW)
        self.assertEqual(SIM / declared["ld_window_trimmed"], LD_TRIMMED)
        self.assertNotIn("steady_ctrl", declared)

    def test_one_row_per_rlk_corner_with_every_measure_populated(self):
        tables = dyn.derive_tables(self._run([self._point()], steady_ctrl=self._control()))
        table = _table(tables, "relock_measurement")
        self.assertIsNone(table.verdict)
        rows = _rows(table)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual((row["bundle"], row["temp_c"], row["prof"]), ("typical", "27", "rlk"))
        self.assertEqual(row["steady_lock_ok"], "yes")
        self.assertAlmostEqual(float(row["ld_assert_ns"]), LD_ASSERT_NS, places=6)
        self.assertEqual(float(row["ld_assert_trimmed_ns"]), LD_ASSERT_NS)
        self.assertEqual(row["t_relock_assert_trimmed_us"], row["t_relock_assert_us"])
        self.assertEqual(float(row["ld_window_vdd_v"]), 3.30)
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
        self.assertEqual(int(row["n_unpaired"]), 0)
        self.assertAlmostEqual(float(row["phi08_meas_ns"]), 1.02, places=4)
        decay = _rows(_table(tables, "relock_decay_law"))
        self.assertGreaterEqual(len(decay), 5)
        self.assertAlmostEqual(float(decay[1]["shrink"]), math.exp(-1.0), delta=0.02)
        self.assertEqual({r["bundle"] for r in decay}, {"typical"})

    def test_the_phase_self_check_reads_the_cycle_the_deck_triggers_on(self):
        """p7/p8 sit midway between two REF rises; the deck reads the later one."""
        row = _rows(_table(dyn.derive_tables(self._run([self._point()])), "relock_measurement"))[0]
        for probe, name in (("p7", "phi07"), ("p8", "phi08")):
            with self.subTest(probe=probe):
                trigger = self.trigger[name]
                log = (EXP / "corners" / "20260901-155456-46b92f8" / "dynx_typical_27c_3.30v.log").read_text()
                self.assertIn(f"{trigger:.5e}", re.search(rf"^{name} .*$", log, re.MULTILINE).group())
                before, at = decaying_phi(trigger - TREF), decaying_phi(trigger)
                self.assertGreater(before - at, 1e-3, "the two cycles are distinguishable")
                self.assertAlmostEqual(float(row[f"{name}_trace_ns"]), at, delta=3e-4)

    def test_a_feedback_cycle_lost_late_in_the_hold_ends_the_lock_before_it(self):
        """One FB edge gone at 75.96 us: ten cycles are left before the ramp."""
        row = self._relock_row(dead_fb=(75.91e-6, 76.02e-6), dead_lock=(75.91e-6, 76.02e-6))
        self.assertEqual(int(row["n_unpaired"]), 1)
        self.assertEqual(row["t_lockcrit_us"], ">hold")
        for column in ("t_relock_assert_us", "t_relock_assert_trimmed_us", "t_relock_1ns_us", "t_lockflag_us"):
            self.assertAlmostEqual(float(row[column]), 76.0401 - 5.7, delta=0.006, msg=column)

    def test_the_last_feedback_cycle_of_the_hold_is_required(self):
        row = self._relock_row(dead_fb=(76.70e-6, 76.81e-6))
        self.assertEqual(int(row["n_unpaired"]), 1)
        for column in ("t_relock_assert_us", "t_relock_assert_trimmed_us", "t_relock_1ns_us", "t_lockcrit_us"):
            self.assertEqual(row[column], ">hold", column)
        self.assertAlmostEqual(float(row["t_lockflag_us"]), 30.0, delta=0.1)

    def test_a_flag_drop_in_an_unpaired_cycle_is_still_seen(self):
        gap = (59.91e-6, 60.02e-6)
        up = self._relock_row(dead_fb=gap)
        down = self._relock_row(dead_fb=gap, dead_lock=gap)
        self.assertAlmostEqual(float(up["t_lockflag_us"]), 30.0, delta=0.1)
        self.assertAlmostEqual(float(down["t_lockflag_us"]), 60.0401 - 5.7, delta=0.006)
        self.assertEqual(up["t_lockcrit_us"], down["t_lockcrit_us"])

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

    def _edited_join(self, alias: str, path: Path, match: dict, column: str, value: str):
        join = derived_mod.read_join_csv(alias, path)
        rows = tuple({**row, column: value} if all(row[k] == v for k, v in match.items()) else row
                     for row in join.rows)
        self.assertNotEqual(rows, join.rows)
        return derived_mod.JoinTable(alias=alias, path=path, columns=join.columns, rows=rows)

    def test_an_assert_edge_that_is_not_a_phase_error_is_missing_evidence(self):
        for value in ("nan", "inf", "", "0", "-1.2e-09", "4e-08"):
            with self.subTest(asserted_up_to_s=value):
                join = self._edited_join(dyn.LD_WINDOW_JOIN, LD_WINDOW, {"process": "typical"},
                                         "asserted_up_to_s", value)
                tables = dyn.derive_tables(self._run([self._point()], **{dyn.LD_WINDOW_JOIN: join}))
                table = _table(tables, "relock_measurement")
                self.assertEqual((table.rows, table.verdict), ((), "incomplete"))

    def test_only_a_readable_control_at_the_same_trim_and_rail_can_answer(self):
        high = self._control()
        low = self._control(lock_lvl_v="0")
        conflicting = derived_mod.JoinTable(high.alias, high.path, high.columns, high.rows + low.rows)
        for reason, control in (
            ("no join", None),
            ("no trim column", derived_mod.read_join_csv("steady_ctrl", PRE_TRIM_CTRL)),
            ("wrong trim", self._control(trim_code="3", lock_lvl_v="0")),
            ("empty trim", self._control(trim_code="")),
            ("wrong rail", self._control(vdd_v="3.30")),
            ("invalid level", self._control(lock_lvl_v="nan")),
            ("ambiguous controls", conflicting),
        ):
            with self.subTest(reason=reason):
                joins = {"steady_ctrl": control} if control else {}
                run = self._run([self._point()], **joins)
                table = _table(dyn.derive_tables(run), "relock_measurement")
                row, = _rows(table)
                self.assertEqual(row["steady_lock_ok"], "unknown")
                self.assertNotEqual(row["t_relock_assert_us"], ">hold")
                self.assertEqual(table.verdict, "incomplete")
                self.assertIn("steady_ctrl", table.notes[0])

    def test_the_driven_trim_takes_precedence_over_the_process_default(self):
        point = self._point()
        point.params.update(op.trim_params(3))  # typical's ladder and control use code 7
        run = self._run([point], steady_ctrl=self._control())
        table = _table(dyn.derive_tables(run), "relock_measurement")
        row, = _rows(table)
        self.assertEqual(table.verdict, "incomplete")
        self.assertEqual(row["trim_code"], 3)
        self.assertEqual(row["steady_lock_ok"], "unknown")
        self.assertEqual(row["t_relock_assert_trimmed_us"], "n/a")

    def test_a_low_unsettled_control_does_not_preclude_later_assertion(self):
        point = self._point(corner="ff", temp=125)
        control = self._control(bundle="ff", temp_c="125", trim_code="11",
                                lock_lvl_v="0.801826", dphi_win_ns="0.72784")
        table = _table(dyn.derive_tables(self._run([point], steady_ctrl=control)), "relock_measurement")
        row, = _rows(table)
        self.assertIsNone(table.verdict)
        self.assertEqual(row["trim_code"], 11)
        self.assertEqual(row["steady_lock_ok"], "no")
        self.assertAlmostEqual(float(row["steady_dphi_win_ns"]), 0.72784, delta=0.0001)
        self.assertAlmostEqual(float(row["t_lockflag_us"]), 30.0, delta=0.1)
        self.assertEqual(float(row["ld_window_vdd_v"]), 2.97)
        self.assertEqual(float(row["ld_assert_trimmed_ns"]), 1.5)
        self.assertEqual(row["t_relock_assert_trimmed_us"], row["t_relock_assert_us"])

    def test_ss_reports_the_historical_and_trimmed_assert_edges_separately(self):
        point = self._point(corner="ss", temp=-40)
        control = self._control(bundle="ss", temp_c="-40", trim_code="3")
        table = _table(dyn.derive_tables(self._run([point], steady_ctrl=control)), "relock_measurement")
        row, = _rows(table)
        self.assertIsNone(table.verdict)
        self.assertEqual(row["trim_code"], 3)
        self.assertEqual(float(row["ld_window_vdd_v"]), 3.63)
        self.assertEqual(float(row["ld_assert_ns"]), 1.2)
        self.assertEqual(float(row["ld_assert_trimmed_ns"]), 1.0)
        self.assertAlmostEqual(float(row["t_relock_assert_us"]), crossing_us(1.2), delta=0.1)
        self.assertAlmostEqual(float(row["t_relock_assert_trimmed_us"]), crossing_us(1.0), delta=0.1)

    def test_a_missing_trimmed_edge_is_distinct_from_a_missed_threshold(self):
        for column, value in (("asserted_up_to_s", "nan"), ("vdd_v", "2.97")):
            with self.subTest(column=column):
                join = self._edited_join("ld_window_trimmed", LD_TRIMMED, {"process": "typical"},
                                         column, value)
                run = self._run([self._point()], ld_window_trimmed=join)
                table = _table(dyn.derive_tables(run), "relock_measurement")
                row, = _rows(table)
                self.assertEqual(table.verdict, "incomplete")
                self.assertEqual(row["ld_assert_trimmed_ns"], "n/a")
                self.assertEqual(row["t_relock_assert_trimmed_us"], "n/a")
                self.assertNotEqual(row["t_relock_assert_us"], ">hold")

    def test_a_missing_detector_row_leaves_the_measurement_incomplete(self):
        point = self._point(corner="fs", temp=27)
        tables = dyn.derive_tables(self._run([point]))
        table = _table(tables, "relock_measurement")
        self.assertEqual((table.rows, table.verdict), ((), "incomplete"))
        self.assertIn(point.corner_id, table.notes[0])


class TestTablesWithoutRlkAreByteIdentical(unittest.TestCase):
    """#1265: the profiles that came before `rlk` serialize exactly as before it.

    The digests are of the files `derive.py` as of commit f43d5903 -- the last
    one without `rlk` -- writes for this same input.
    """

    BEFORE_RLK = {
        "supply_dynamic.csv": "883174bc6020e20b9972ccad6f61ffcc729d4f30a14833d6ed45a804694d34bb",
        "supply_transient.csv": "720c7762f060587592e2be4a9f35886f85bef94ed730d5d855212ee2ed60d391",
        "phase_trace.csv": "78a8165978752d96869b45af26e9d600e9226e867dc98fa3b2aa4f74b6854693",
    }

    @staticmethod
    def write_tables(module, out_dir: Path) -> dict[str, str]:
        """Digests of what `module` writes for one xend point at a 0.25 ns lag."""
        params = {**op.profile_params("xend"), "fref": "12.5e6", "nratio": "8",
                  "vctrl0": "2.1618", **op.static_params(5, "typical")}
        trace = out_dir / "supply_transient_full.csv"
        write_trace(trace, params, lambda t: 0.25, lock_from=EDGE_END + 30e-6)
        point = SimpleNamespace(
            corner="typical", corner_id="typical_xend", temp_c=27, vdd=V_LO,
            axes={"prof": "xend"}, params=params, measurements=dict(DYN_MEASUREMENTS),
            raw=lambda name: SimpleNamespace(exists=trace.is_file, path=trace))
        run = SimpleNamespace(points=(point,), failed_points=())
        paths = derived_mod.write_derived_tables(module.derive_tables(run), out_dir / "tables")
        return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}

    def test_an_xend_only_run_writes_the_bytes_it_wrote_before(self):
        with tempfile.TemporaryDirectory() as tmp:
            got = self.write_tables(dyn, Path(tmp))
        self.assertEqual({name: got[name] for name in self.BEFORE_RLK}, self.BEFORE_RLK)


if __name__ == "__main__":
    unittest.main()
