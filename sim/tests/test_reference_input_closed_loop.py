#!/usr/bin/env python3
"""sim/reference-input-closed-loop: row 9's Lock criterion on synthetic traces.

The (t, ref, t, fb, t, clk) trace supplies the pairing, per-cycle frequency
error, first 20-cycle qualifying window and 100 us bound. The DN guard uses
the control block's time average over the last tenth of the run. These
tests pin that arithmetic off any simulator, against traces whose answer is
known by construction -- the cases the issue names: 19 vs 20 cycles, an
interrupted window, equality at each inclusive limit, a start exactly at
100 us, phase wrapping, invalid traces and the coverage counts (78 points,
13 corners, 65 drive/control comparisons).

No PDK required. One extra test exercises the serialized DN guard when
ngspice is available.

    python3 -m unittest discover -s sim/tests -v
"""

from __future__ import annotations

import csv
import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIM_DIR))

from harness import cli, corners, raw_measures, report, runner, testbench  # noqa: E402
from harness.derived import (  # noqa: E402
    DerivedError, DerivedTable, PointView, RawFile, RunView, derive_point_measures, load_module)
from harness.pdk import Pdk  # noqa: E402

CAMPAIGN = SIM_DIR / "reference-input-closed-loop"
DERIVE = load_module(CAMPAIGN / "testbench" / "derive.py")
Edge = DERIVE.Edge

T_REF = 40e-9
T_RELEASE = 1.8e-9
PHI_1NS = 1e-9
FERR_1000PPM = 1e-3


def pytest_approx(values):
    class _Approx(list):
        def __eq__(self, other):
            return len(self) == len(other) and all(math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-15)
                                                   for a, b in zip(self, other))
    return _Approx(values)


def cycles(n, *, phi=0.0, drift=0.0, t0=T_REF, period=T_REF, holes=(), bad=(),
           lead=2e-9, counts=4):
    """``n`` REF edges one period apart with a phase that drifts per cycle.

    ``holes`` are edge indexes left unpaired; ``bad`` are edges given a 2 ns
    phase.  A constant ``drift`` (seconds of phase per cycle) makes every
    cycle's fractional frequency error ``1 / (1 + drift / period) - 1``.
    CLK's launching edge leads each FB edge by ``lead`` (seconds, or a function
    of the edge index), and ``counts`` CLK edges (one number, or one per FB
    period) separate consecutive launching edges.
    """
    lead_at = lead if callable(lead) else lambda k: lead
    out, k_clk = [], 0
    for k in range(n):
        t = t0 + k * period
        if k in holes:
            out.append(Edge(t))
        else:
            value = 2e-9 if k in bad else phi + drift * k
            out.append(Edge(t, value, k, t + value - lead_at(k), k_clk))
        k_clk += counts if isinstance(counts, int) else (*counts, 4)[min(k, len(counts))]
    return out


def no_clk(edges):
    return [e._replace(t_clk=None, k_clk=None) for e in edges]


def grade(cs, **kw):
    return DERIVE.grade(cs, T_REF, **{"t_release": T_RELEASE, "t_end": 101e-6, **kw})


class TestFirstLockWindow(unittest.TestCase):
    def test_twenty_consecutive_qualifying_cycles_lock(self):
        cs = cycles(60)
        found = DERIVE.first_lock_window(cs, T_REF)
        self.assertEqual(found[0], 0)
        self.assertEqual(len(found[1]), 20)
        self.assertEqual(grade(cs)["lock_pass"], 1.0)
        self.assertAlmostEqual(grade(cs)["lock_time_s"], T_REF - T_RELEASE)

    def test_nineteen_cycles_is_not_lock(self):
        cs = cycles(41, bad=(19,))
        self.assertEqual(DERIVE.first_lock_window(cs, T_REF)[0], 20)
        self.assertEqual(grade(cs)["lock_pass"], 1.0)
        self.assertAlmostEqual(grade(cs)["lock_time_s"], T_REF + 20 * T_REF - T_RELEASE)

    def test_exactly_twenty_cycles_of_trace_lock_and_nineteen_do_not(self):
        self.assertEqual(DERIVE.first_lock_window(cycles(21), T_REF)[0], 0)
        self.assertIsNone(DERIVE.first_lock_window(cycles(20), T_REF))

    def test_a_trace_that_only_ever_has_nineteen_good_cycles_does_not_lock(self):
        cs = cycles(60, bad=(19, 39))
        self.assertIsNone(DERIVE.first_lock_window(cs, T_REF))
        self.assertEqual(grade(cs)["lock_pass"], 0.0)

    def test_an_interrupted_window_does_not_count(self):
        # A hole at edge h breaks cycles h-1 and h; the first qualifying window
        # starts at h+1, never before, and never spans the hole.
        for hole in (5, 10, 19):
            cs = cycles(45, holes=(hole,))
            self.assertEqual(DERIVE.first_lock_window(cs, T_REF)[0], hole + 1, hole)
        # A hole after a complete first window leaves that window the answer.
        cs = cycles(45, holes=(29,))
        self.assertEqual(DERIVE.first_lock_window(cs, T_REF)[0], 0)

    def test_a_later_window_after_a_slip_is_found_and_the_slip_is_not_skipped(self):
        cs = cycles(60, bad=(10,))
        self.assertEqual(DERIVE.first_lock_window(cs, T_REF)[0], 11)
        self.assertEqual(grade(cs)["lock_pass"], 1.0)
        self.assertAlmostEqual(grade(cs)["lock_time_s"], T_REF + 11 * T_REF - T_RELEASE)

    def test_a_frequency_error_alone_withholds_lock(self):
        cs = cycles(60, drift=0.004 * T_REF)  # ~ -4000 ppm every cycle
        self.assertIsNone(DERIVE.first_lock_window(cs, T_REF))
        self.assertEqual(grade(cs)["lock_pass"], 0.0)

    def test_a_phase_error_alone_withholds_lock(self):
        cs = cycles(60, phi=1.5e-9)
        self.assertIsNone(DERIVE.first_lock_window(cs, T_REF))
        self.assertEqual(grade(cs)["lock_pass"], 0.0)


class TestInclusiveLimits(unittest.TestCase):
    def _ferr_for(self, ppm):
        # ferr = T / (T + dphi) - 1  ->  dphi = T / (1 + ferr) - T
        return T_REF / (1 + ppm * 1e-6) - T_REF

    def test_phase_exactly_one_ns_qualifies_on_both_ends_of_the_window(self):
        self.assertEqual(grade(cycles(30, phi=PHI_1NS))["lock_pass"], 1.0)

    def test_phase_one_picosecond_over_fails(self):
        self.assertEqual(grade(cycles(30, phi=PHI_1NS + 1e-12))["lock_pass"], 0.0)

    def qualifies(self, p0, p1, ferr, t=T_REF):
        return DERIVE.cycle_qualifies((Edge(t, p0), Edge(t + T_REF, p1), ferr))

    def test_the_limits_are_inclusive_and_allow_only_arithmetic_rounding(self):
        for t in (T_REF, 100e-6):
            self.assertTrue(self.qualifies(0.0, 0.0, 1e-3, t))
            self.assertTrue(self.qualifies(0.0, 0.0, -1e-3, t))
            self.assertFalse(self.qualifies(0.0, 0.0, 1e-3 + 1e-10, t))
            self.assertFalse(self.qualifies(0.0, 0.0, -1e-3 - 1e-10, t))
            self.assertTrue(self.qualifies(PHI_1NS, -PHI_1NS, 0.0, t))
            self.assertFalse(self.qualifies(PHI_1NS + 1e-15, 0.0, 0.0, t))
            self.assertFalse(self.qualifies(0.0, -PHI_1NS - 1e-15, 0.0, t))
        self.assertFalse(self.qualifies(0.0, 0.0, None))
        self.assertLess(DERIVE.rounding(101e-6), 1e-18)

    def test_frequency_half_ppm_under_the_limit_passes_and_over_fails(self):
        for ppm, passes in ((999.0, True), (-999.0, True), (1001.0, False), (-1001.0, False)):
            drift = self._ferr_for(ppm)
            self.assertEqual(grade(cycles(30, drift=drift))["lock_pass"] == 1.0, passes, ppm)


class TestTheHundredMicrosecondBound(unittest.TestCase):
    def test_a_start_exactly_at_100us_fails(self):
        cs = cycles(60, t0=T_RELEASE + 100e-6)
        self.assertEqual(grade(cs)["lock_pass"], 0.0)
        self.assertAlmostEqual(grade(cs)["lock_time_s"], 100e-6)

    def test_a_start_one_picosecond_before_100us_passes(self):
        cs = cycles(60, t0=T_RELEASE + 100e-6 - 1e-12)
        self.assertEqual(grade(cs)["lock_pass"], 1.0)

    def test_lock_time_is_measured_from_the_clamp_release_not_from_t_zero(self):
        cs = cycles(60, t0=50e-6)
        self.assertAlmostEqual(grade(cs)["lock_time_s"], 50e-6 - T_RELEASE)

    def test_a_trace_too_short_to_host_a_window_is_not_a_failure_to_acquire(self):
        cs = cycles(40, t0=T_REF)
        short = grade(cs, t_end=1.5e-6)
        self.assertIsNone(short["lock_pass"])  # a qualifying window, but no verdict
        self.assertIsNotNone(short["lock_time_s"])
        slipping = grade(cycles(40, phi=3e-9), t_end=1.5e-6)
        self.assertIsNone(slipping["lock_pass"])
        self.assertEqual(DERIVE.verdict_code(trace_valid=True, stim_ok=True,
                                             lock_pass=None, dn_guard=2.0,
                                             div_ok=None), 0.0)

    def test_a_full_length_trace_with_no_window_is_a_failure_to_acquire(self):
        cs = cycles(3000, phi=3e-9, t0=T_REF)
        self.assertEqual(grade(cs)["lock_pass"], 0.0)


class TestPairingAndWrapping(unittest.TestCase):
    def test_nearest_edge_pairing_is_signed(self):
        ref = [1e-6, 1e-6 + T_REF, 1e-6 + 2 * T_REF]
        fb = [1e-6 + 2e-9, 1e-6 + T_REF - 1e-9, 1e-6 + 2 * T_REF + 5e-9]
        self.assertEqual([e.phi for e in DERIVE.pair_cycles(ref, fb, [], T_REF / 2)],
                         pytest_approx([2e-9, -1e-9, 5e-9]))

    def test_a_pair_at_exactly_half_a_period_is_dropped_not_folded(self):
        ref = [1e-6]
        for sign in (1, -1):
            fb = [1e-6 + sign * T_REF / 2]
            self.assertEqual(DERIVE.pair_cycles(ref, fb, [], T_REF / 2), [Edge(1e-6)])
        # ... and however the subtraction rounds, on a running trace
        ref = [20e-9 + k * T_REF for k in range(2500)]
        for sign in (1, -1):
            fb = [t + sign * 20e-9 for t in ref]
            self.assertTrue(all(DERIVE.pair_cycles([r], [f], [], T_REF / 2)[0].phi is None
                                for r, f in zip(ref, fb)))

    def test_a_pair_just_inside_half_a_period_is_kept(self):
        ref, fb = [1e-6], [1e-6 + T_REF / 2 - 1e-12]
        self.assertAlmostEqual(DERIVE.pair_cycles(ref, fb, [], T_REF / 2)[0][1], T_REF / 2 - 1e-12)

    def test_a_cycle_slip_across_the_wrap_fails_the_frequency_half(self):
        # FB runs a whole reference period fast for one cycle: phi wraps from
        # just under +T/2 to just under -T/2 and the cycle's period is ~2 ns.
        cs = cycles(60)
        for k, phi in ((10, T_REF / 2 - 1e-12), (11, -T_REF / 2 + 1e-12)):
            cs[k] = cs[k]._replace(phi=phi, t_clk=cs[k].t_ref + phi - 2e-9)
        per = DERIVE.per_cycle(cs, T_REF)
        self.assertGreater(abs(per[10].ferr), 10.0)  # a ~2 ns feedback period
        self.assertEqual(DERIVE.first_lock_window(cs, T_REF)[0], 12)

    def test_no_feedback_edges_at_all_leaves_every_cycle_unpaired(self):
        self.assertEqual(DERIVE.pair_cycles([1e-6, 1e-6 + T_REF], [], [], T_REF / 2),
                         [Edge(1e-6), Edge(1e-6 + T_REF)])

    def test_fb_at_twice_ref_is_not_lock(self):
        # Every REF edge has an FB edge at zero phase; the pairs skip one each time.
        ref = [T_REF + k * T_REF for k in range(60)]
        fb = [T_REF + k * T_REF / 2 for k in range(120)]
        clk = [5e-9 + k * T_REF / 8 for k in range(520)]
        cs = DERIVE.pair_cycles(ref, fb, clk, T_REF / 2)
        self.assertTrue(all(abs(e.phi) < 1e-18 for e in cs))
        self.assertTrue(all(c.ferr is None for c in DERIVE.per_cycle(cs, T_REF)))
        self.assertIsNone(DERIVE.first_lock_window(cs, T_REF))
        self.assertEqual(grade(cs)["lock_pass"], 0.0)

    def test_one_extra_fb_edge_breaks_the_window_it_falls_in(self):
        ref = [T_REF + k * T_REF for k in range(60)]
        fb = sorted(ref + [T_REF + 10.5 * T_REF])
        clk = [8e-9 + k * T_REF / 4 for k in range(260)]
        cs = DERIVE.pair_cycles(ref, fb, clk, T_REF / 2)
        self.assertEqual(DERIVE.first_lock_window(cs, T_REF)[0], 11)

    def test_the_corresponding_clk_edge_is_the_last_one_at_or_before_fb(self):
        fb = [1e-6, 1e-6 + T_REF]
        clk = [1e-6 - 0.5e-9 + k * T_REF / 4 for k in range(6)]
        for lead, want in ((0.0, 0), (0.5e-9, 0)):
            edge = DERIVE.pair_cycles([1e-6], [1e-6], [1e-6 - lead, 1e-6 - lead + 10e-9], T_REF / 2)[0]
            self.assertEqual(edge.k_clk, want)
        first, second = DERIVE.pair_cycles(fb, fb, clk, T_REF / 2)
        self.assertEqual((first.k_clk, second.k_clk), (0, 4))
        self.assertAlmostEqual(first.clk_offset * 1e9, -0.5)
        self.assertIsNone(DERIVE.pair_cycles([1e-6], [1e-6], [1.1e-6], T_REF / 2)[0].t_clk)


class TestDividerRatio(unittest.TestCase):
    def test_every_period_must_hold_n_edges_not_just_the_mean(self):
        self.assertEqual(DERIVE.divider_check(cycles(21), 4), (4.0, 1.0))
        self.assertEqual(DERIVE.divider_check(cycles(21, counts=8), 4), (8.0, 0.0))
        self.assertEqual(DERIVE.divider_check(cycles(21, counts=[3, 5] * 10), 4), (4.0, 0.0))

    def test_missing_clk_evidence_is_not_a_ratio_a_lock_or_a_failure_to_lock(self):
        self.assertEqual(DERIVE.divider_check(no_clk(cycles(21)), 4), (None, None))
        self.assertEqual(DERIVE.divider_check(cycles(21, holes=(5,)), 4), (None, None))
        out = grade(no_clk(cycles(60)))
        self.assertEqual((out["lock_pass"], out["div_ok"]), (None, None))
        # No FB either: the divider never ran, and that is a loop that did not lock.
        self.assertEqual(grade(cycles(60, holes=range(60)))["lock_pass"], 0.0)

    def test_the_ratio_is_read_over_the_qualifying_window(self):
        # first window: edges 11 .. 31
        good = cycles(60, bad=(10,), counts=[5] * 11 + [4] * 20 + [5] * 29)
        self.assertEqual(grade(good)["div_ok"], 1.0)
        self.assertEqual(grade(cycles(60, bad=(10,), counts=[4] * 30 + [5]))["div_ok"], 0.0)


class TestPerCycleFrequency(unittest.TestCase):
    def test_only_intervals_with_the_declared_clk_count_have_a_frequency(self):
        cs = cycles(5, counts=[4, 3, 5, 4])
        for nratio in (3, 4, 5):
            per = DERIVE.per_cycle(cs, T_REF, nratio=nratio)
            self.assertEqual([c.ferr is not None for c in per],
                             [n == nratio for n in (4, 3, 5, 4)])

    def test_the_closed_form_recovers_a_known_frequency_error(self):
        cs = cycles(10, drift=0.001 * T_REF)
        per = DERIVE.per_cycle(cs, T_REF)
        self.assertAlmostEqual(per[3].ferr, 1 / 1.001 - 1, places=12)

    def test_zero_drift_is_zero_error(self):
        per = DERIVE.per_cycle(cycles(10), T_REF)
        self.assertTrue(all(abs(c.ferr) < 1e-12 for c in per))

    def test_an_unpaired_edge_gives_no_frequency_for_either_adjacent_cycle(self):
        per = DERIVE.per_cycle(cycles(10, holes=(4,)), T_REF)
        self.assertIsNone(per[3].ferr)
        self.assertIsNone(per[4].ferr)
        self.assertIsNotNone(per[2].ferr)


    def test_frequency_is_clks_own_not_fbs(self):
        # FB is exactly periodic; only the CLK lead alternates, 500 / 400 ps.
        cs = cycles(60, lead=lambda k: 0.5e-9 - 0.1e-9 * (k % 2))
        per = DERIVE.per_cycle(cs, T_REF)
        self.assertAlmostEqual(per[0].ferr * 1e6, (40 / 40.1 - 1) * 1e6, places=6)  # -2494 ppm
        self.assertAlmostEqual(per[1].ferr * 1e6, (40 / 39.9 - 1) * 1e6, places=6)  # +2506 ppm
        self.assertEqual(grade(cs)["lock_pass"], 0.0)

    def test_ref_displacement_does_not_hide_in_the_span(self):
        # REF, FB and CLK all move together by 100 ps on alternate cycles.
        cs = [e._replace(t_ref=e.t_ref + 1e-10 * (k % 2), t_clk=e.t_clk + 1e-10 * (k % 2))
              for k, e in enumerate(cycles(60))]
        self.assertAlmostEqual(DERIVE.per_cycle(cs, T_REF)[0].ferr * 1e6, (40 / 40.1 - 1) * 1e6, places=6)
        self.assertEqual(grade(cs)["lock_pass"], 0.0)


class TestLateWindow(unittest.TestCase):
    def test_pilot_scatter_sees_alternating_errors_hidden_by_the_mean(self):
        for delta, settled in ((20e-12, 1.0), (50e-12, 0.0)):
            cs = cycles(21, lead=lambda k: 2e-9 + (k % 2) * delta)
            late = DERIVE.late_window(cs, T_REF)
            span = T_REF / (T_REF - delta) - T_REF / (T_REF + delta)
            self.assertAlmostEqual(late["ferr_late_range_ppm"], span * 1e6, places=5)
            self.assertAlmostEqual(late["ferr_late_ppm"], 0.0)
            self.assertEqual(late["late_settled"], settled)
        for cs in (cycles(21, holes=(7,)), cycles(21, counts=5),
                   cycles(21, counts=[3, 5] * 10), no_clk(cycles(21))):
            late = DERIVE.late_window(cs, T_REF)
            self.assertIsNone(late["ferr_late_range_ppm"])
            self.assertIsNone(late["ferr_late_ppm"])

    def test_settled_phase_drift_and_frequency(self):
        cs = cycles(100, phi=0.8e-9, drift=-0.0005 * T_REF)
        late = DERIVE.late_window(cs, T_REF)
        self.assertAlmostEqual(late["phi_late_ns"] * 1e-9,
                               sum(e.phi for e in cs[-21:]) / 21, delta=1e-20)
        self.assertAlmostEqual(late["clk_late_ns"], late["phi_late_ns"] - 2.0, places=6)
        self.assertAlmostEqual(late["clk_late_drift_ns"], late["phi_late_drift_ns"], places=6)
        self.assertAlmostEqual(late["phi_late_drift_ns"] * 1e-9, -20 * 0.0005 * T_REF, places=15)
        self.assertAlmostEqual(late["ferr_late_ppm"] * 1e-6, 20 * T_REF / (20 * T_REF * 0.9995) - 1)

    def test_an_unpaired_edge_in_the_last_twenty_cycles_leaves_the_window_unsettled(self):
        late = DERIVE.late_window(cycles(100, holes=(95,)), T_REF)
        self.assertIsNone(late["phi_late_ns"])
        self.assertIsNone(late["phi_late_drift_ns"])
        self.assertIsNone(late["ferr_late_ppm"])
        self.assertEqual(late["late_settled"], 0.0)

    def settled(self, cs):
        return DERIVE.late_window(cs, T_REF)["late_settled"]

    def test_settled_needs_lock_drift_and_divider(self):
        self.assertEqual(self.settled(cycles(100, phi=0.5e-9)), 1.0)
        self.assertEqual(self.settled(cycles(100, phi=8e-9)), 0.0)      # steady, out of lock
        self.assertEqual(self.settled(cycles(100, bad=(90,))), 0.0)     # one cycle out
        self.assertEqual(self.settled(cycles(20)), 0.0)                 # too short to say
        self.assertEqual(self.settled(no_clk(cycles(100))), 0.0)
        self.assertIsNone(DERIVE.late_window(no_clk(cycles(100)), T_REF)["clk_late_ns"])
        self.assertEqual(self.settled(cycles(100, counts=8)), 0.0)

    def test_a_clk_offset_still_moving_under_a_still_fb_is_not_settled(self):
        self.assertEqual(self.settled(cycles(100, lead=lambda k: 2e-9 + 4.9e-12 * k)), 1.0)
        self.assertEqual(self.settled(cycles(100, lead=lambda k: 2e-9 + 5.1e-12 * k)), 0.0)

    def test_the_drift_limit_bites_inside_the_lock_criterion(self):
        # 20 cycles at 5.1 ps each: every cycle is under 1 ns and 1000 ppm.
        self.assertEqual(self.settled(cycles(100, drift=4.9e-12)), 1.0)
        self.assertEqual(self.settled(cycles(100, drift=5.1e-12)), 0.0)
        self.assertIsNotNone(DERIVE.first_lock_window(cycles(100, drift=5.1e-12), T_REF))


def write_wrdata(path, *, tstop, dt=100e-12, period=T_REF, phi=1.5e-9,
                 edge=200e-12, vdd=3.3, drop_last=0, corrupt=None, step_at=None,
                 fb_div=1, clk_div=4, lead=2e-9, shake=0.0, mute_clk=None):
    """A synthetic (t, ref, t, fb, t, clk) trace, with hooks for defects.

    Each waveform is a trapezoid whose rising VDD/2 crossing lands on
    ``offset + k*period`` and whose falling one lands half a period later;
    FB's is REF's shifted by ``phi`` (seconds, or a function of time), and CLK
    runs ``clk_div`` times as fast and leads FB by ``lead`` (seconds, or a
    function of time).  ``shake`` moves all three together on alternate REF
    cycles.  ``fb_div`` speeds FB up against REF.  ``edge`` = 2*dt, so every mid-rail crossing is interpolated
    exactly (both straddling samples lie on a ramp).
    """
    rows = []
    n = int(round(tstop / dt))
    mid = 20e-9
    phase = phi if callable(phi) else lambda t: phi
    ahead = lead if callable(lead) else lambda t: lead

    def wave(t, offset, period=period):
        w = ((t - offset + period / 2) % period) - period / 2
        if t < offset - period / 2:
            return 0.0
        if abs(w) < edge / 2:
            return vdd * (w + edge / 2) / edge
        if period / 2 - edge / 2 <= w:
            return vdd * (period / 2 + edge / 2 - w) / edge
        if w < -period / 2 + edge / 2:
            return vdd * (-period / 2 + edge / 2 - w) / edge
        return vdd if 0 <= w else 0.0

    for i in range(n + 1 - drop_last):
        t = i * dt
        if step_at is not None and i == step_at:
            continue
        p = phase(t)
        m = mid + shake * (int((t + 1e-15) / period) % 2)
        clk = wave(t, m + p - ahead(t), period / clk_div)
        if mute_clk is not None and mute_clk[0] <= t < mute_clk[1]:
            clk = 0.0
        rows.append(f"{t:.10e} {wave(t, m):.6e} {t:.10e} {wave(t, m + p, period / fb_div):.6e} "
                    f"{t:.10e} {clk:.6e}")
    if corrupt is not None:
        rows[corrupt] = "not a number"
    path.write_text("\n".join(rows) + "\n")


class TestTraceValidity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "trace.csv"

    def parse(self, **kw):
        write_wrdata(self.path, **kw)
        tstop = kw["tstop"]
        return DERIVE.parse_trace(self.path, tstop=tstop, tmax=100e-12)

    def test_a_well_formed_trace_is_valid_and_reports_its_timestep(self):
        t, _, _, _, stats = self.parse(tstop=2e-6)
        self.assertIsNotNone(t)
        self.assertIsNone(stats["reason"])
        self.assertAlmostEqual(stats["dt_int_max"], 100e-12)
        self.assertAlmostEqual(stats["dt_int_mean"], 100e-12)

    def test_a_truncated_trace_is_invalid(self):
        self.assertIsNone(self.parse(tstop=2e-6, drop_last=50)[0])

    def test_a_non_numeric_row_is_invalid(self):
        self.assertIsNone(self.parse(tstop=1e-6, corrupt=500)[0])

    def test_a_missing_internal_step_is_invalid(self):
        self.assertIsNone(self.parse(tstop=1e-6, step_at=500)[0])

    def test_a_step_above_the_ceiling_is_invalid(self):
        self.assertIsNone(self.parse(tstop=1e-6, dt=150e-12)[0])

    def rows(self, times, *, tstop=None):
        self.path.write_text("".join(f"{t} 0 {t} 0 {t} 0\n" for t in times))
        if tstop is None:
            tstop = float(times[-1])
        return DERIVE.parse_trace(self.path, tstop=tstop, tmax=100e-12)[-1]["reason"]

    def test_endpoint_allows_only_rounding_of_the_last_timestamp(self):
        times = ["0.0000000000e+00", "8.0000000000e-11", "1.5000000000e-10"]
        # The last printed digit is 1e-20 s. Only half of it can be rounding.
        for sign in (-1, 1):
            self.assertIsNone(self.rows(times, tstop=1.5e-10 + sign * 4e-21))
            self.assertIn("tstop", self.rows(times, tstop=1.5e-10 + sign * 6e-21))
            self.assertIn("tstop", self.rows(times, tstop=1.5e-10 + sign * 51e-12))

    def test_the_trace_has_exactly_three_time_value_pairs(self):
        for width in (4, 7, 8):
            self.path.write_text(" ".join(["0"] * width) + "\n")
            stats = DERIVE.parse_trace(self.path, tstop=0, tmax=100e-12)[-1]
            self.assertIn("columns", stats["reason"])

    def test_a_step_four_percent_over_the_ceiling_is_invalid(self):
        reason = self.rows(["0.0000000000e+00", "1.0000000000e-10", "2.0400000000e-10"])
        self.assertIn("line 3 internal step 1.04e-10 s exceeds", reason)

    def test_the_only_slack_on_the_ceiling_is_timestamp_rounding(self):
        # Ten decimals at 20 ns resolve 1e-18 s: one last digit over is rounding,
        # two are not.
        grid = [f"{k}.0000000000e-10" for k in range(1, 10)] + [f"{k / 10:.10f}e-09" for k in range(10, 100)]
        grid = ["0.0000000000e+00"] + grid + [f"{k / 100:.10f}e-08" for k in range(100, 201)]
        self.assertIsNone(self.rows(grid + ["2.0100000001e-08"]))
        self.assertIn("exceeds", self.rows(grid + ["2.0100000002e-08"]))
        self.assertAlmostEqual(DERIVE.timestamp_ulp("1.0000000000e-04") / 1e-14, 1.0)
        self.assertAlmostEqual(DERIVE.timestamp_ulp("0.25") / 1e-2, 1.0)

    def test_the_zero_origin_is_exact_and_buys_no_slack(self):
        # Its exponent would claim a 100 ps last digit: 50 ps of false allowance.
        self.assertEqual(DERIVE.timestamp_ulp("0.0000000000e+00"), 0.0)
        reason = self.rows(["0.0000000000e+00", "1.2800000000e-10", "2.2800000000e-10"])
        self.assertIn("line 2 internal step 1.28e-10 s exceeds", reason)
        self.assertIsNone(self.rows(["0.0000000000e+00", "1.0000000000e-10", "2.0000000000e-10"]))

    def test_a_trace_that_does_not_start_at_zero_is_invalid(self):
        self.assertIn("starts at", self.rows(["6.4000000000e-11", "1.6400000000e-10"]))

    def test_a_missing_ref_edge_is_invalid(self):
        # REF stops toggling for one period: the source is ideal, so this is a
        # defect of the trace, never a loop result.
        tstop, dt = 3e-6, 100e-12
        write_wrdata(self.path, tstop=tstop, dt=dt)
        out = []
        for line in self.path.read_text().splitlines():
            parts = line.split()
            if 1.0e-6 <= float(parts[0]) < 1.0e-6 + T_REF:
                parts[1] = "0.0"
            out.append(" ".join(parts))
        self.path.write_text("\n".join(out) + "\n")
        t, ref, _, _, _ = DERIVE.parse_trace(self.path, tstop=tstop, tmax=100e-12)
        self.assertIsNotNone(self.defect(DERIVE.rising_crossings(t, ref, 1.65), tstop=tstop))

    def defect(self, ref_t, tstop=3e-6):
        return DERIVE.ref_edge_defect(ref_t, T_REF, tmid=20e-9, tstop=tstop, tol=1e-16)

    def test_ref_edges_are_checked_against_the_source_not_each_other(self):
        full = [20e-9 + k * T_REF for k in range(75)]  # the last is at 2.98 us
        self.assertIsNone(self.defect(full))
        self.assertIn("0 REF edges", self.defect([]))
        self.assertIsNotNone(self.defect(full[1:]))      # leading edge missing
        self.assertIsNotNone(self.defect(full[:-1]))     # trailing edge missing
        self.assertIsNotNone(self.defect(full[:30] + full[31:]))
        self.assertIsNotNone(self.defect([t + 3e-9 for t in full]))  # regular, misplaced
        self.assertIsNotNone(self.defect(full + [3.02e-6]))
        for shift in (100e-12, 1e-12, 1e-15):  # alternate edges, down to the trace's precision
            self.assertIn("off-period", self.defect([t + shift * (k % 2) for k, t in enumerate(full)]))
        self.assertIsNone(self.defect([t + 0.5e-16 * (k % 2) for k, t in enumerate(full)]))

    def test_an_edge_due_exactly_at_tstop_may_or_may_not_have_crossed(self):
        edges = [20e-9 + k * T_REF for k in range(38)]  # the smoke: the 38th is at 1.5 us
        self.assertIsNone(self.defect(edges, tstop=1.5e-6))
        self.assertIsNone(self.defect(edges[:-1], tstop=1.5e-6))
        self.assertIsNotNone(self.defect(edges[:-2], tstop=1.5e-6))

    def test_crossings_are_linearly_interpolated(self):
        t = [0.0, 1e-10, 2e-10, 3e-10]
        v = [0.0, 0.0, 3.3, 3.3]
        self.assertAlmostEqual(DERIVE.rising_crossings(t, v, 1.65)[0], 1.5e-10)


class TestPrintedTracePrecision(unittest.TestCase):
    """The limits, read back from the text ``wrdata`` prints.

    Near 100 us one digit of ngspice's ``numdgt=10`` is 10 fs, 0.25 ppm of a
    cycle: enough to move a cycle across an inclusive limit in either
    direction. These traces go through the manifest's own print format.
    """

    HARNESS_DIGITS = 10    # sim/harness/runner.py, unless a manifest overrides it
    CYCLES = 20
    START = 99e-6          # a printed trace is coarsest at the end of the run
    K0 = 2475              # the first REF edge after START, at 99.02 us
    CASES = (              # (FB - REF at the first edge [s], CLK error [ppm], locks)
        (0.0, 1000.0, True),
        (0.0, -1000.0, True),
        (0.0, 1000.0001, False),
        (0.0, -1000.0001, False),
        (1e-9, 0.0, True),
        (-1e-9, 0.0, True),
        (1e-9 + 1e-15, 0.0, False),
        (-1e-9 - 1e-15, 0.0, False),
    )

    def printed_digits(self, directory):
        """``numdgt`` in force when the trace is written."""
        analyses = json.loads((CAMPAIGN / directory / "tb.json").read_text())["analyses"]
        digits = self.HARNESS_DIGITS
        for line in analyses:
            if line.startswith("wrdata "):
                return digits
            if line.startswith("set numdgt="):
                digits = int(line.split("=")[1])
        self.fail(f"{directory} writes no trace")

    def locks(self, phi, ppm, digits):
        """Print one 20-cycle trace and take it through the campaign's reduction."""
        first, edge, vdd = 20e-9 + self.K0 * T_REF, 200e-12, 3.3
        t_fb = T_REF / (1 + ppm * 1e-6)

        def wave(t, mid, period):
            w = (t - mid + period / 2) % period - period / 2
            return vdd * min(max(0.5 + w / edge, 0.0), 1.0) if w < period / 4 else 0.0

        # An internal step that no short decimal represents, under the ceiling.
        times = [self.START + i * 97.3137e-12 for i in range(int(0.83e-6 / 97.3137e-12))]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trace.csv"
            with path.open("w") as out:
                for t in times:
                    row = (t, wave(t, first, T_REF), t, wave(t, first + phi, t_fb),
                           t, wave(t, first + phi - 0.5e-9, t_fb / 4))
                    out.write(" ".join(f"{v:.{digits}e}" for v in row) + "\n")
            t, ref, fb, clk, stats = DERIVE.parse_trace(
                path, tstart=self.START, tstop=times[-1], tmax=100e-12)
        self.assertIsNone(stats["reason"])
        ref_t, fb_t, clk_t = (DERIVE.rising_crossings(t, v, vdd / 2) for v in (ref, fb, clk))
        self.assertIsNone(DERIVE.ref_edge_defect(
            ref_t, T_REF, tmid=first, tstop=times[-1], tol=stats["t_digit"]))
        edges = DERIVE.pair_cycles(ref_t, fb_t, clk_t, T_REF / 2)
        self.assertEqual(len(edges), self.CYCLES + 1)
        found = DERIVE.first_lock_window(edges, T_REF)
        if found is not None:
            self.assertEqual(found[0], 0)
            self.assertEqual(DERIVE.divider_check(edges, 4), (4.0, 1.0))
        return found is not None

    def test_the_printed_trace_resolves_every_inclusive_limit(self):
        for directory in ("testbench", "testbench-smoke"):
            digits = self.printed_digits(directory)
            for phi, ppm, expected in self.CASES:
                with self.subTest(manifest=directory, phi=phi, ppm=ppm):
                    self.assertEqual(self.locks(phi, ppm, digits), expected)

    def test_both_manifests_print_every_double_exactly(self):
        for directory in ("testbench", "testbench-smoke"):
            digits = self.printed_digits(directory)
            t = 99e-6
            for _ in range(200):  # neighbouring doubles stay distinct and ordered
                self.assertEqual(float(f"{t:.{digits}e}"), t)
                t = math.nextafter(t, 1.0)

    def test_the_harness_default_precision_would_misgrade_these_cases(self):
        got = [self.locks(phi, ppm, self.HARNESS_DIGITS) for phi, ppm, _ in self.CASES]
        self.assertNotEqual(got, [expected for _, _, expected in self.CASES])


class TestDnPrecision(unittest.TestCase):
    def test_control_block_prints_the_original_dn_window_at_full_precision(self):
        for directory in ("testbench", "testbench-smoke"):
            tb = testbench.load(CAMPAIGN / directory)
            with self.subTest(directory=directory):
                deck = runner.compose_deck(tb, Pdk(CAMPAIGN, "gf180mcuD", "test"), tb.declared_grid()[0])
                self.assertNotIn("dn_lvl", tb.raw_measures)
                self.assertIn("dn_lvl", tb.run_phases[0].required_measure_names)
                control = deck.split(".control\n")[1].split("set numdgt=16")[1]
                self.assertIn("let dn_residual = v(xdut.dn) - dn_avg", control)
                tstop = DERIVE.seconds(tb.params["tstop"])
                for expr in ("dn_avg avg v(xdut.dn)", "dn_correction avg dn_residual"):
                    meas, = (line for line in control.splitlines() if f"meas tran {expr} " in line)
                    start, end = (DERIVE.seconds(token.split("=")[1]) for token in meas.split()[-2:])
                    self.assertAlmostEqual(start, 0.9 * tstop, delta=1e-18)
                    self.assertAlmostEqual(end, tstop - 1e-12, delta=1e-18)
                self.assertIn("let m_dn_lvl = dn_avg + dn_correction", control)
                self.assertIn("print m_dn_lvl", control)

    @unittest.skipUnless(shutil.which("ngspice"), "ngspice is not on PATH")
    def test_ngspice_serializes_distinct_dn_levels_on_both_sides_of_the_floor(self):
        # Run each manifest's composed control block with constant sources.
        # Only the time grid is coarser, to keep this independent of DUT cost.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for directory in ("testbench", "testbench-smoke"):
                tb = testbench.load(CAMPAIGN / directory)
                tb.params.update(tstep="10n", tmax="10n")
                point = next(p for p in tb.declared_grid() if p.corner.name == "typical")
                deck = runner.compose_deck(tb, Pdk(root, "gf180mcuD", "test"), point)
                control = deck[deck.index(".control\n"):]
                # At 40 pV even the control-block meas vector rounds to the
                # floor. Averaging its residual recovers the missing digits.
                for dn, expected in ((0.0009899996, (0, 1)), (0.00098999996, (0, 1)),
                                     (0.0009900000, (2, 2)), (0.00099000004, (2, 2)),
                                     (0.0009900004, (2, 2)), (0.041767001237654, (2, 2))):
                    with self.subTest(directory=directory, dn=dn):
                        probe = root / "dn.sp"
                        probe.write_text(f"* DN guard\nVdn xdut.dn 0 {dn}\n"
                                         "Vref ref 0 0\nVfb fb 0 0\nVclk clk 0 0\n"
                                         "Vctrl vctrl 0 0\nVlock lock 0 0\n"
                                         "Vup xdut.up 0 0\nVwin xdut.vwin 0 0\n" + control)
                        log = subprocess.run(["ngspice", "-n", "-b", probe.name], cwd=root,
                                             text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                             check=True, timeout=30).stdout
                        measured = runner.parse_measurements(log, tb.raw_measures).get("dn_lvl")
                        self.assertIsNotNone(measured, log)
                        self.assertAlmostEqual(measured, dn, delta=dn * 1e-13, msg=log)
                        self.assertEqual(tuple(DERIVE.dn_guard_code(measured, point.vdd, locked)
                                               for locked in (1.0, 0.0)), expected)


class TestVerdicts(unittest.TestCase):
    def test_dn_guard_dispositions_match_lock_time(self):
        self.assertEqual(DERIVE.dn_guard_code(0.05, 3.3, 1.0), 2.0)
        self.assertEqual(DERIVE.dn_guard_code(0.05, 3.3, 0.0), 2.0)
        self.assertEqual(DERIVE.dn_guard_code(1e-6, 3.3, 1.0), 0.0)
        self.assertEqual(DERIVE.dn_guard_code(1e-6, 3.3, 0.0), 1.0)
        self.assertIsNone(DERIVE.dn_guard_code(None, 3.3, 1.0))
        self.assertEqual(DERIVE.dn_guard_code(0.9 * 3e-4 * 3.3, 3.3, 1.0), 0.0)
        self.assertEqual(DERIVE.dn_guard_code(3e-4 * 3.3, 3.3, 1.0), 2.0)

    def test_the_five_verdicts(self):
        def v(**kw):
            return DERIVE.verdict_code(**{"trace_valid": True, "stim_ok": True, "lock_pass": 1.0,
                                          "dn_guard": 2.0, "div_ok": 1.0, **kw})
        self.assertEqual(v(), 4.0)
        self.assertEqual(v(lock_pass=0.0), 3.0)
        self.assertEqual(v(lock_pass=0.0, div_ok=None), 3.0)  # no window, no ratio to hold
        self.assertEqual(v(lock_pass=0.0, dn_guard=1.0), 2.0)
        self.assertEqual(v(dn_guard=0.0), 1.0)
        for broken in ({"trace_valid": False}, {"stim_ok": False}, {"lock_pass": None},
                       {"dn_guard": None}, {"div_ok": None}, {"div_ok": 0.0}):
            self.assertEqual(v(**broken), 0.0, broken)
        self.assertEqual(DERIVE.VERDICT_WORD[4], "PASS")

    DRIVES = json.loads((CAMPAIGN / "testbench" / "tb.json").read_text())["sweeps"]["w"]["points"]

    def stim(self, w, vdd=3.3, **change):
        """``stim_ok`` for drive ``w``, its exact waveform with ``change`` applied."""
        params = {"period": "40n", **self.DRIVES[w]["params"]}
        edge = 0.8 * DERIVE.seconds(params["trf"])
        seen = {"slew_ref": edge, "slew_ref_fall": edge, "thigh_ref": float(params["duty"]) * 40e-9,
                "vhi_meas": DERIVE.level(params["vhi"], vdd),
                "vlo_meas": DERIVE.level(params["vlo"], vdd), **change}
        # as the harness reads them: six significant digits
        return DERIVE.stimulus_ok({k: float(f"{v:.5e}") for k, v in seen.items() if v is not None},
                                  params, vdd)[0]

    def test_every_declared_drive_passes_as_itself(self):
        for w in self.DRIVES:
            for vdd in (2.97, 3.3, 3.63):
                self.assertEqual(self.stim(w, vdd), 1.0, (w, vdd))

    def test_the_contract_is_enforced_without_margin(self):
        for name, value in (("slew_ref", 5.05e-9), ("slew_ref_fall", 5.05e-9), ("slew_ref", 5.001e-9),
                            ("thigh_ref", 0.2975 * 40e-9), ("vhi_meas", 2.61), ("vlo_meas", 0.69)):
            self.assertEqual(self.stim("wworst", **{name: value}), 0.0, name)
        self.assertEqual(self.stim("wd70", thigh_ref=0.7025 * 40e-9), 0.0)

    def test_a_legal_waveform_under_the_wrong_label_is_refused(self):
        wlevel = {"slew_ref": 160e-12, "slew_ref_fall": 160e-12, "thigh_ref": 20e-9}
        self.assertEqual(self.stim("wlevel", **wlevel), 1.0)
        self.assertEqual(self.stim("wworst", **wlevel), 0.0)
        for name, value in (*wlevel.items(), ("vhi_meas", 3.3), ("vlo_meas", 0.0)):
            self.assertEqual(self.stim("wworst", **{name: value}), 0.0, name)

    def test_a_missing_stimulus_measure_is_not_a_pass(self):
        for name in ("slew_ref", "slew_ref_fall", "thigh_ref", "vhi_meas", "vlo_meas"):
            self.assertEqual(self.stim("wideal", **{name: None}), 0.0, name)

    def test_scale_literals(self):
        for text, value in (("100p", 100e-12), ("101u", 101e-6), ("0.8n", 0.8e-9),
                            ("25e6", 25e6), ("3.3", 3.3), ("1.5u", 1.5e-6), (2, 2.0),
                            ("25meg", 25e6), ("25MEG", 25e6), ("1g", 1e9), ("1t", 1e12),
                            ("3k", 3e3), ("2m", 2e-3), ("4f", 4e-15), ("5a", 5e-18)):
            self.assertTrue(math.isclose(DERIVE.seconds(text), value, rel_tol=1e-12), text)


class SyntheticPoint:
    def _point(self, w="wideal", **kw):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / DERIVE.TRACE
        extra = kw.pop("params", {})
        write_wrdata(path, tstop=kw.pop("tstop", 2e-6), **kw)
        params = {"fref": "25e6", "tstop": "2u", "tmax": "100p", "t_force": "0.8n",
                  "period": "40n", "vhi": "vdd_val", "vlo": "0", "trf": "200p", "duty": "0.5",
                  "tmid": "20n", "nratio": "4"}
        params.update(extra)
        measurements = {"slew_ref": 160e-12, "slew_ref_fall": 160e-12, "thigh_ref": 20e-9,
                        "vhi_meas": 3.3, "vlo_meas": 0.0, "dn_lvl": 0.05, "tclk200_a": 2.0e-6,
                        "tfb20_a": 8e-7, "vctrl_final": 1.9}
        return PointView(corner="typical", corner_id=f"typical_27c_3.30v_{w}_b5ldt7",
                         temp_c=27.0, vdd=3.3, axes={"w": w, "op": "b5ldt7"},
                         params=params, measurements=measurements,
                         raw_files={DERIVE.TRACE: RawFile(DERIVE.TRACE, path)})


class TestDerivePointEndToEnd(SyntheticPoint, unittest.TestCase):
    """derive_point over a real (synthetic) wrdata file through a PointView."""

    def test_a_locked_trace_reduces_to_phase_frequency_and_guard(self):
        out = DERIVE.derive_point(self._point(phi=1.5e-9))
        self.assertEqual(out["trace_valid"], 1.0)
        self.assertEqual(out["stim_ok"], 1.0)
        self.assertEqual(out["n_ref_cycles"], 50)
        self.assertAlmostEqual(out["phi_late_ns"], 1.5, places=6)
        self.assertAlmostEqual(out["phi_late_drift_ns"], 0.0, places=6)
        self.assertAlmostEqual(out["ferr_late_ppm"], 0.0, places=3)
        self.assertAlmostEqual(out["clk_late_mhz"], 100.0)
        self.assertAlmostEqual(out["fb_late_mhz"], 25.0)
        self.assertEqual(out["n_clk_edges"], 4 * out["n_fb_periods"])
        self.assertIsNone(out["clk_per_fb"])  # 1.5 ns never qualifies: no window to read it over
        self.assertEqual(out["late_settled"], 0.0)
        self.assertEqual(out["dn_guard"], 2.0)
        self.assertIsNone(out["lock_pass"])  # 2 us cannot host a 100 us window
        self.assertEqual(out["verdict_code"], 0.0)

    def test_a_truncated_trace_is_invalid_and_reads_no_phase(self):
        out = DERIVE.derive_point(self._point(drop_last=500))
        self.assertEqual(out["trace_valid"], 0.0)
        self.assertNotIn("phi_late_ns", out)
        self.assertNotIn("lock_pass", out)
        self.assertEqual(out["verdict_code"], 0.0)

    def test_a_missing_trace_file_is_invalid(self):
        point = self._point()
        point.raw_files[DERIVE.TRACE].path.unlink()
        self.assertEqual(DERIVE.derive_point(point)["trace_valid"], 0.0)

    def test_a_low_dn_level_on_a_short_trace_is_not_yet_a_disposition(self):
        point = self._point()
        object.__setattr__(point, "measurements", {**point.measurements, "dn_lvl": 1e-7})
        out = DERIVE.derive_point(point)
        self.assertEqual(out["dn_guard"], 1.0)
        self.assertEqual(out["verdict_code"], 0.0)


class TestFullWindowEndToEnd(SyntheticPoint, unittest.TestCase):
    """101 us traces (on a 1 ns grid, for speed) through derive_point and the tables."""

    def full(self, w="wideal", **kw):
        point = self._point(w=w, tstop=101e-6, dt=1e-9, edge=2e-9,
                            params={"tstop": "101u", "tmax": "1n"}, **kw)
        point.measurements.update(DERIVE.derive_point(point))
        return point

    def table(self, name, *points):
        run = RunView(experiment="x", measure_names=(), points=points)
        table = getattr(DERIVE, name)(run)
        return [dict(zip(table.columns, row)) for row in table.rows]

    def shift(self, drive, control=None):
        control = control or self.full(phi=0.2e-9)
        self.assertEqual(control.measurements["verdict_code"], 4.0)
        self.assertEqual(drive.measurements["verdict_code"], 4.0)  # row 9: the first window
        row = next(r for r in self.table("drive_shift", control, drive)
                   if (r["process"], r["w"]) == ("typical", drive.axes["w"]))
        return row["status"], row["shift_ns"]

    def test_a_settled_pair_reports_its_shift(self):
        drive = self.full("wedge", phi=0.5e-9)
        self.assertEqual((drive.measurements["clk_per_fb"], drive.measurements["div_ok"]), (4.0, 1.0))
        self.assertEqual(self.shift(drive), ("settled", "0.3000"))

    def test_the_shift_is_clks_even_when_fb_does_not_move(self):
        # FB sits on REF under both drives; CLK leads it by 500 ps and by 400 ps.
        control, drive = self.full(phi=0.0, lead=0.5e-9), self.full("wd30", phi=0.0, lead=0.4e-9)
        self.assertAlmostEqual(control.measurements["clk_late_ns"], -0.5, places=6)
        self.assertAlmostEqual(drive.measurements["phi_late_ns"], 0.0, places=6)
        self.assertEqual(self.shift(drive, control), ("settled", "0.1000"))

    def test_clk_outside_the_frequency_limit_is_not_lock_under_a_steady_fb(self):
        # Four CLK periods span 40.1 and 39.9 ns in turn; FB is exactly 40 ns.
        m = self.full(phi=0.0, lead=lambda t: 0.5e-9 if t % (2 * T_REF) < T_REF else 0.4e-9).measurements
        self.assertEqual((m["trace_valid"], m["lock_pass"], m["verdict_code"]), (1.0, 0.0, 3.0))
        self.assertIsNone(m["lock_time_s"])
        self.assertEqual(m["late_settled"], 0.0)
        self.assertAlmostEqual(m["phi_late_ns"], 0.0, places=6)

    def test_ref_fb_and_clk_displaced_together_are_an_invalid_trace(self):
        m = self.full(phi=0.0, lead=0.5e-9, shake=100e-12).measurements
        self.assertEqual((m["trace_valid"], m["verdict_code"]), (0.0, 0.0))
        self.assertNotIn("lock_pass", m)

    def test_exactly_one_ns_throughout_is_lock(self):
        for phi in (PHI_1NS, -PHI_1NS):
            m = self.full(phi=phi).measurements
            self.assertEqual((m["lock_pass"], m["late_settled"], m["verdict_code"]), (1.0, 1.0, 4.0), phi)
            self.assertAlmostEqual(m["lock_time_s"] * 1e9, 20 - 10.8)  # 1 ns ceiling: origin at 10.8 ns
        self.assertEqual(self.full(phi=1.001e-9).measurements["lock_pass"], 0.0)

    def test_a_loop_that_locks_then_sits_8ns_off_is_unsettled(self):
        drive = self.full("wedge", phi=lambda t: 0.2e-9 if t < 50e-6 else 8e-9)
        self.assertAlmostEqual(drive.measurements["phi_late_ns"], 8.0, places=3)
        self.assertEqual(self.shift(drive), ("unsettled", ""))

    def test_a_loop_that_locks_then_drifts_is_unsettled(self):
        drive = self.full("wedge", phi=lambda t: 0.2e-9 + max(0.0, t - 100e-6) * 0.01125)
        self.assertLess(drive.measurements["ferr_late_ppm"], -10000)
        self.assertEqual(self.shift(drive), ("unsettled", ""))

    def test_a_drifting_control_unsettles_the_pair_too(self):
        control = self.full(phi=lambda t: 0.2e-9 if t < 50e-6 else 8e-9)
        rows = self.table("drive_shift", control, self.full("wedge", phi=0.2e-9))
        row = next(r for r in rows if (r["process"], r["w"]) == ("typical", "wedge"))
        self.assertEqual((row["status"], row["shift_ns"]), ("unsettled", ""))

    def test_fb_at_twice_ref_fails(self):
        m = self.full(phi=0.2e-9, fb_div=2, clk_div=8).measurements
        self.assertEqual((m["lock_pass"], m["verdict_code"]), (0.0, 3.0))

    def test_a_wrong_divider_ratio_is_an_error_not_a_pass(self):
        point = self.full(phi=0.2e-9, clk_div=5)
        m = point.measurements
        self.assertEqual((m["lock_pass"], m["clk_per_fb"], m["div_ok"]), (1.0, 5.0, 0.0))
        self.assertEqual(m["verdict_code"], 0.0)
        self.assertIsNone(m["ferr_win_max_ppm"])
        rows = self.table("phase_windows", point)
        self.assertEqual(len(rows), 42)
        self.assertTrue(all(row["ferr_ppm"] == "" for row in rows))

    def test_every_table_note_is_a_whole_sentence(self):
        """A bare string here rendered as one record line per character."""
        for table in DERIVE.derive_tables(RunView("x", (), ())):
            with self.subTest(table=table.name):
                self.assertIsInstance(table.notes, tuple)
                self.assertTrue(all(len(note) > 20 for note in table.notes))
        with self.assertRaisesRegex(DerivedError, "sequence of strings"):
            DerivedTable(name="t", columns=("a",), notes=("one note"))

    def test_each_window_only_reports_its_own_twenty_intervals(self):
        # The large frequency excursion at 249 -> 250 precedes the lock window.
        point = self.full(phi=lambda t: 2.010e-9 if t < 10e-6 else 0.361e-9, lead=527e-12)
        self.assertAlmostEqual(point.measurements["ferr_win_max_ppm"], 0, places=3)
        rows = self.table("phase_windows", point)
        for which, first in (("lock", 250), ("late", 2504)):
            window = [row for row in rows if row["window"] == which]
            self.assertEqual([r["k"] for r in window], list(range(first, first + 21)))
            self.assertEqual(window[0]["ferr_ppm"], "")
            self.assertEqual([float(r["ferr_ppm"]) for r in window[1:]], [0.0] * 20)

    def test_the_point_table_carries_the_timestep_and_the_reason(self):
        good = self._point(w="wideal")
        bad = self._point(w="wedge", corrupt=1)
        gone = self._point(w="wd30")
        gone.raw_files[DERIVE.TRACE].path.unlink()
        for point in (good, bad, gone):
            point.measurements.update(DERIVE.derive_point(point))
        rows = {r["w"]: r for r in self.table("lock_by_point", good, bad, gone)}
        self.assertEqual(rows["wideal"]["vdd_v"], "3.30")
        self.assertEqual((rows["wideal"]["dt_int_mean_ps"], rows["wideal"]["dt_int_max_ps"]),
                         ("100.00", "100.00"))
        self.assertEqual(rows["wideal"]["trace_reason"], "")
        self.assertEqual(rows["wedge"]["trace_reason"], "line 2 is not numeric")
        self.assertEqual(rows["wd30"]["trace_reason"], "no trace file")

    def assert_invalid_trace(self, point, reason):
        point.measurements.update(DERIVE.derive_point(point))
        self.assertEqual(point.measurements["trace_valid"], 0.0)
        self.assertEqual(point.measurements["verdict_code"], 0.0)
        self.assertNotIn("lock_pass", point.measurements)
        self.assertNotIn("phi_late_ns", point.measurements)
        row, = self.table("lock_by_point", point)
        self.assertEqual(row["verdict"], "ERROR")
        self.assertIn(reason, row["trace_reason"])

    def test_a_single_misaligned_fb_or_clk_timestamp_invalidates_the_trace(self):
        for column in (2, 4):
            with self.subTest(column=column):
                point = self._point(phi=0.0)
                path = point.raw(DERIVE.TRACE).path
                rows = path.read_text().splitlines()
                fields = rows[200].split()
                fields[column] = "2.2000000000e-08"  # REF is at 20 ns
                rows[200] = " ".join(fields)
                path.write_text("\n".join(rows) + "\n")
                self.assert_invalid_trace(point, "line 201 REF, FB and CLK timestamps differ")

    def test_missing_only_the_final_smoke_sample_is_invalid(self):
        # A REF crossing right at tstop is optional. Its time sample is required.
        point = self._point(tstop=1.5e-6, params={"tstop": "1.5u"}, drop_last=1)
        self.assert_invalid_trace(point, "trace ends at")


class TestRecordedVerdicts(SyntheticPoint, unittest.TestCase):
    def render(self, tb, view):
        """Run a one-point subset through both record writers."""
        point = next(p for p in tb.declared_grid() if p.corner_id == view.corner_id)
        measures = {**view.measurements, **derive_point_measures(tb.derived, view)}
        result = runner.PointResult(point=point, status="ok", measurements=measures,
                                    raw_files=view.raw_files)
        tables = cli.build_derived_tables(tb, [result], [], [point])
        root = view.raw(DERIVE.TRACE).path.parent
        record = report.build_record(
            tb=tb, pdk=Pdk(root, "gf180mcuD", "test"), points=[point], results=[result],
            ngspice="synthetic", repo_root=SIM_DIR, git={"commit": "fixture", "dirty": False},
            record_id="fixture", started_utc="2027-01-01T00:00:00+00:00", wall_seconds=0,
            derived_tables=tables,
        )
        markdown = report.render_record(record, tb.experiment)
        row, = (line for line in markdown.splitlines() if line.startswith(f"  | `{point.corner_id}` |"))
        with raw_measures.write_raw_measures_csv(tb, [result], root).open(newline="") as handle:
            raw, = csv.DictReader(handle)
        self.assertEqual(row.split("|")[-2].strip(), raw["verdict"])
        return raw, record["status"], tables

    def test_missing_late_clk_pulse_withholds_only_the_affected_frequency_data(self):
        tb = testbench.load(CAMPAIGN / "testbench")
        tb.params["tmax"] = "1n"
        view = self._point(tstop=101e-6, dt=1e-9, edge=2e-9, params=tb.params,
                           phi=361e-12, lead=527e-12, mute_clk=(100.506e-6, 100.516e-6))
        raw, status, (locks, _, phases) = self.render(tb, view)
        lock = dict(zip(locks.columns, locks.rows[0]))
        self.assertEqual((status, raw["verdict"], lock["verdict"]), ("pass", "PASS", "PASS"))
        self.assertEqual((lock["div_ok"], lock["late_settled"]), ("1", "0"))
        for name in ("ferr_late_ppm", "ferr_late_range_ppm"):
            self.assertEqual((raw[name], lock[name]), ("", ""))
        late = [dict(zip(phases.columns, row)) for row in phases.rows if row[1] == "late"]
        self.assertEqual(len(late), 21)
        # The first row is the start edge. Only 2512 -> 2513 lost a pulse.
        self.assertEqual([r["k"] for r in late if r["ferr_ppm"] == ""], [2504, 2513])
        self.assertTrue(all(float(r["ferr_ppm"]) == 0.0 for r in late if r["ferr_ppm"]))

    def test_only_a_resolved_lock_passes_the_full_manifest_point_checks(self):
        tb = testbench.load(CAMPAIGN / "testbench")
        tb.params["tmax"] = "1n"  # same synthetic grid as TestFullWindowEndToEnd
        for phi, dn, ratio, word, overall in (
            (2e-9, 0.0009900004, 4, "FAIL", "fail"),
            (2e-9, 0.0009899996, 4, "SUSPECT", "error"),
            (0.0, 0.0009899996, 4, "REJECTED", "fail"),
            (0.0, 0.04, 5, "ERROR", "error"),
            (0.0, 0.0009900000, 4, "PASS", "pass"),
        ):
            with self.subTest(word=word):
                view = self._point(tstop=101e-6, dt=1e-9, edge=2e-9, params=tb.params,
                                   phi=phi, clk_div=ratio)
                # Only the harness print retains the guard level at this precision.
                log = f"dn_avg = {dn:.5e} from= 9.09000e-05 to= 1.01000e-04\nm_dn_lvl = {dn:.16e}\n"
                view.measurements.update(runner.parse_measurements(log, tb.raw_measures))
                raw, status, tables = self.render(tb, view)
                locks = tables[0]
                self.assertEqual(float(raw["dn_lvl"]), dn)
                self.assertEqual(float(locks.rows[0][locks.columns.index("dn_lvl")]), dn)
                self.assertEqual(locks.rows[0][locks.columns.index("verdict")], word)
                self.assertEqual(status, overall)
                if word == "PASS":
                    self.assertEqual(raw["verdict"], "PASS")
                else:
                    self.assertIn("FAIL — verdict_code", raw["verdict"])

    def test_smoke_passes_on_stimulus_and_trace_alone(self):
        tb = testbench.load(CAMPAIGN / "testbench-smoke")
        view = self._point(tstop=1.5e-6, params=tb.params)
        raw, status, tables = self.render(tb, view)
        self.assertEqual(set(tb.checks), {"stim_ok", "trace_valid"})
        self.assertEqual((raw["verdict_code"], raw["verdict"], status), ("0.0", "PASS", "pass"))
        self.assertFalse(tables)


def split_id(pid):
    """``<bundle>_<temp>c_<vdd>v_<w>_<op>`` -> ``(bundle, temp_c, vdd, w, op)``."""
    bundle, rest = pid.split("_", 1)
    temp, rest = rest.split("c_", 1)
    vdd, rest = rest.split("v_", 1)
    w, op = rest.rsplit("_", 1)
    return bundle, float(temp), float(vdd), w, op


class TestCoverageCounts(unittest.TestCase):
    """78 points, 13 corners, the issue's band table and the trim rule."""

    @classmethod
    def setUpClass(cls):
        cls.tb = testbench.load(CAMPAIGN / "testbench")
        cls.ids = sorted(p.corner_id for p in cls.tb.declared_grid())
        cls.manifest = json.loads((CAMPAIGN / "testbench" / "tb.json").read_text())

    def test_78_points_over_13_corners_and_6_drives(self):
        self.assertEqual(len(self.ids), 78)
        corners = {split_id(i)[:3] for i in self.ids}
        self.assertEqual(len(corners), 13)
        drives = {split_id(i)[3] for i in self.ids}
        self.assertEqual(drives, {"wideal", "wlevel", "wedge", "wd30", "wd70", "wworst"})
        for corner in corners:
            self.assertEqual(sum(1 for i in self.ids if split_id(i)[:3] == corner), 6, corner)
        self.assertEqual(corners, {
            ("fs", -40.0, 2.97), ("fs", -40.0, 3.3), ("fs", -40.0, 3.63),
            ("fs", 27.0, 2.97), ("fs", 27.0, 3.3), ("fs", 27.0, 3.63),
            ("fs", 125.0, 2.97), ("fs", 125.0, 3.3), ("fs", 125.0, 3.63),
            ("ff", -40.0, 3.63), ("typical", 27.0, 3.3), ("ss", 125.0, 2.97),
            ("sf", 125.0, 2.97)})

    def test_the_band_table(self):
        want = {
            ("fs", -40.0, 3.63): "b6ldt6",
            ("ff", -40.0, 3.63): "b6ldt11",
            ("ss", 125.0, 2.97): "b4ldt3",
            ("typical", 27.0, 3.3): "b5ldt7",
            ("sf", 125.0, 2.97): "b5ldt7",
        }
        for pid in self.ids:
            bundle, temp, vdd, drive, op = split_id(pid)
            self.assertEqual(op, want.get((bundle, temp, vdd), "b5ldt6"), pid)
            self.assertIn(drive, ("wideal", "wlevel", "wedge", "wd30", "wd70", "wworst"))
        self.assertIn("fs_-40c_3.63v_wideal_b6ldt6", self.ids)
        self.assertIn("fs_-40c_3.30v_wideal_b5ldt6", self.ids)
        self.assertEqual(sum(1 for i in self.ids if i.startswith("fs_")), 54)

    def test_supply_overrides_can_only_select_declared_rails_and_bands(self):
        def select(process, temp, vdd, drives, op=None):
            axes = {"w": drives}
            if op:
                axes["op"] = [op]
            return corners.build_sweep_grid(
                corners.resolve_corners([process]), [temp], corners.supply_points(vdd, 0),
                axes=self.tb.sweeps, blocks=self.tb.grid_blocks, axis_filter=axes,
            )

        pair = ["wideal", "wd30"]
        self.assertEqual([p.axes["op"] for p in select("fs", -40, 2.97, pair)], ["b5ldt6"] * 2)
        self.assertEqual(select("fs", -40, 3.30, pair, "b6ldt6"), [])
        self.assertEqual(select("fs", 125, 3.301, pair), [])
        # Both documented pilot commands still select three jobs.
        for proc, temp, vdd, op, middle in (("ff", -40, 3.63, "b6ldt11", "wedge"),
                                            ("fs", 125, 3.30, "b5ldt6", "wlevel")):
            drives = ["wideal", middle, "wworst"]
            self.assertEqual([p.axes["w"] for p in select(proc, temp, vdd, drives, op)], drives)

    def test_matching_display_ids_cannot_turn_other_voltages_into_coverage(self):
        rails = dict(zip(corners.supply_points(), corners.supply_points(3.301)))
        grid = self.tb.declared_grid()
        shifted = [replace(p, vdd=rails[p.vdd]) for p in grid]
        self.assertEqual(sorted(p.corner_id for p in shifted), self.ids)
        results = [runner.PointResult(p, "ok", {"verdict_code": 4.0, "clk_late_ns": 0.2,
                                                "late_settled": 1.0}) for p in shifted]
        locks, shifts, _ = cli.build_derived_tables(self.tb, results, [], grid)
        self.assertEqual(locks.verdict, "incomplete")
        self.assertIn("Coverage: 0 of 78", locks.notes[-1])
        self.assertEqual({float(row[3]) for row in locks.rows}, set(rails.values()))
        self.assertEqual(len(shifts.rows), 65)
        self.assertEqual({row[7] for row in shifts.rows}, {"missing-evidence"})

    def test_another_band_neither_supplies_nor_overwrites_a_comparison(self):
        def pair(op, code, shift):
            return tuple(PointView(
                corner="fs", temp_c=-40, vdd=3.3, corner_id=f"fs_-40c_3.30v_{w}_{op}",
                axes={"w": w, "op": op},
                measurements={"verdict_code": code, "clk_late_ns": offset, "late_settled": 1.0},
            ) for w, offset in (("wideal", 0.0), ("wd30", shift)))

        declared = pair("b5ldt6", 4.0, 0.3)
        other = pair("b6ldt6", 4.0, 0.1)
        for points, count, expected in (
            (other, 0, ("absent", "absent", "missing-evidence", "")),
            ((declared[0], other[1]), 1, ("PASS", "absent", "missing-evidence", "")),
            (declared + pair("b6ldt6", 3.0, 0.1), 2, ("PASS", "PASS", "settled", "0.3000")),
        ):
            run = RunView(experiment="x", measure_names=(), points=points,
                          planned_ids=tuple(p.corner_id for p in points))
            verdict, note = DERIVE.campaign_verdict(run)
            self.assertIn(f"Coverage: {count} of 78", note)
            self.assertEqual(verdict, None if count else "incomplete")
            row, = (r for r in DERIVE.drive_shift(run).rows
                    if r[:5] == ("fs", "-40", "3.30", "wd30", "b5ldt6"))
            self.assertEqual((*row[5:8], row[10]), expected)

    def test_every_op_point_encodes_its_band_and_the_trim_rule(self):
        points = self.manifest["sweeps"]["op"]["points"]
        trim_rule = {"b5ldt6": 6, "b6ldt6": 6, "b6ldt11": 11, "b5ldt7": 7, "b4ldt3": 3}
        band_of = {"b5ldt6": 5, "b6ldt6": 6, "b6ldt11": 6, "b5ldt7": 5, "b4ldt3": 4}
        for pid, spec in points.items():
            p = spec["params"]
            band = int(p["b0_code"]) + 2 * int(p["b1_code"]) + 4 * int(p["b2_code"])
            trim = int(p["ldt0_code"]) + 2 * int(p["ldt1_code"]) + 4 * int(p["ldt2_code"]) + 8 * int(p["ldt3_code"])
            self.assertEqual(band, band_of[pid], pid)
            self.assertEqual(trim, trim_rule[pid], pid)

    def test_static_configuration_is_the_operating_point(self):
        params = self.manifest["params"]
        self.assertEqual(params["fref"], "25e6")
        self.assertEqual(params["nratio"], "4")
        self.assertEqual((params["cpb0_code"], params["cpb1_code"]), ("0", "0"))
        self.assertEqual(params["vctrl_ic"], "0")
        self.assertEqual((params["sel0_code"], params["sel1_code"]), ("0", "1"))
        self.assertEqual(params["tmax"], "100p")
        self.assertEqual(params["tstop"], "101u")
        self.assertEqual(params["t_force"], "0.8n")
        deck = (CAMPAIGN / "testbench" / "tb_ref_drive_closed_loop.sp").read_text()
        self.assertIn("pulse('vlo' 'vhi' 'tmid-0.5*trf' 'trf' 'trf' 'pw' 'period')", deck)
        self.assertIn("sforce vctrl vsetnode sctrl 0 SWFORCE", deck)
        self.assertIn("+ pll_top", deck)

    def test_the_six_drives_are_the_open_loop_records(self):
        main = json.loads((CAMPAIGN / "testbench" / "tb.json").read_text())
        open_loop = json.loads((SIM_DIR / "reference-input-contract" / "testbench" / "tb.json").read_text())
        for pid, spec in open_loop["sweeps"]["w"]["points"].items():
            self.assertEqual(main["sweeps"]["w"]["points"][pid]["params"], spec["params"], pid)

    def test_65_drive_control_comparisons(self):
        views = []
        for pid in self.ids:
            bundle, temp, vdd, drive, op = split_id(pid)
            m = {"verdict_code": 4.0, "clk_late_ns": -0.5, "late_settled": 1.0, "dn_lvl": 0.05}
            views.append(PointView(corner=bundle, corner_id=pid, temp_c=temp, vdd=vdd,
                                   axes={"w": drive, "op": op}, measurements=dict(m)))
        table = DERIVE.drive_shift(RunView(experiment="x", measure_names=(), points=tuple(views)))
        self.assertEqual(len(table.rows), 65)
        self.assertEqual({r[7] for r in table.rows}, {"settled"})
        self.assertTrue(all(float(r[10]) == 0.0 for r in table.rows))
        self.assertEqual(len({(r[0], r[1], r[2]) for r in table.rows}), 13)
        self.assertEqual(len({r[3] for r in table.rows}), 5)
        self.assertEqual(len(DERIVE.declared_comparisons()), 65)

    def test_an_absent_point_is_still_listed_as_missing_evidence(self):
        views = tuple(PointView(corner="typical", corner_id=f"typical_27c_3.30v_{w}_b5ldt7",
                                temp_c=27.0, vdd=3.3, axes={"w": w, "op": "b5ldt7"},
                                measurements={"verdict_code": 4.0, "clk_late_ns": -0.5,
                                              "late_settled": 1.0})
                      for w in ("wideal", "wlevel", "wedge", "wd30", "wd70"))
        table = DERIVE.drive_shift(RunView(experiment="x", measure_names=(), points=views))
        rows = {(r[0], r[3]): r for r in table.rows}
        self.assertEqual(len(table.rows), 65)
        self.assertEqual(rows[("typical", "wlevel")][7], "settled")
        self.assertEqual(rows[("typical", "wworst")][7], "missing-evidence")
        self.assertEqual(rows[("typical", "wworst")][6], "absent")
        self.assertEqual(rows[("ss", "wedge")][7], "missing-evidence")
        self.assertEqual(sum(1 for r in table.rows if r[7] == "settled"), 4)

    def test_shift_statuses(self):
        def view(pid, code, phi):
            bundle, temp, vdd, drive, op = split_id(pid)
            return PointView(corner=bundle, corner_id=pid, temp_c=temp, vdd=vdd,
                             axes={"w": drive, "op": op},
                             measurements={"verdict_code": code, "clk_late_ns": phi,
                                           "late_settled": 1.0})
        base = [view(f"typical_27c_3.30v_wideal_b5ldt7", 4.0, 0.5),
                view("typical_27c_3.30v_wworst_b5ldt7", 4.0, 0.9),
                view("ss_125c_2.97v_wideal_b4ldt3", 3.0, None),
                view("ss_125c_2.97v_wworst_b4ldt3", 4.0, 0.3),
                view("ff_-40c_3.63v_wideal_b6ldt11", 4.0, 0.2),
                view("ff_-40c_3.63v_wworst_b6ldt11", 3.0, None),
                view("fs_125c_3.30v_wideal_b5ldt6", 4.0, 0.1),
                view("fs_125c_3.30v_wworst_b5ldt6", 2.0, None),
                view("sf_125c_2.97v_wideal_b5ldt7", 1.0, 0.1),
                view("sf_125c_2.97v_wworst_b5ldt7", 4.0, 0.3)]
        table = DERIVE.drive_shift(RunView(experiment="x", measure_names=(), points=tuple(base)))
        want = {("typical", "27", "3.30"): "settled", ("ss", "125", "2.97"): "control-failed",
                ("ff", "-40", "3.63"): "drive-miss", ("fs", "125", "3.30"): "suspect",
                ("sf", "125", "2.97"): "control-rejected"}
        by = {(r[0], r[1], r[2]): r[7] for r in table.rows if r[3] == "wworst"}
        self.assertEqual({k: by[k] for k in want}, want)
        self.assertEqual(sum(1 for r in table.rows if r[7] == "missing-evidence"), 60)
        row = next(r for r in table.rows if (r[0], r[1], r[2], r[3]) == ("typical", "27", "3.30", "wworst"))
        self.assertAlmostEqual(float(row[10]), 0.4)
        rejected = next(r for r in table.rows if (r[0], r[1], r[2], r[3]) == ("sf", "125", "2.97", "wworst"))
        self.assertEqual((rejected[5], rejected[6]), ("REJECTED", "PASS"))
        self.assertEqual(rejected[10], "")

    def campaign(self, codes, planned=()):
        """The ``lock_by_point`` table of a run that completed ``codes``' points."""
        views = []
        for pid, code in codes.items():
            bundle, temp, vdd, drive, op = split_id(pid)
            views.append(PointView(corner=bundle, corner_id=pid, temp_c=temp, vdd=vdd,
                                   axes={"w": drive, "op": op}, measurements={"verdict_code": code}))
        table = DERIVE.derive_tables(RunView(experiment="x", measure_names=(), points=tuple(views),
                                             planned_ids=tuple(planned)))[0]
        return table.verdict, table.notes[-1]

    def test_the_campaign_verdict_is_graded_over_every_declared_point(self):
        full = dict.fromkeys(self.ids, 4.0)
        one = self.ids[7]
        self.assertEqual(self.campaign(full), ("pass", "Coverage: 78 of 78 declared points completed."))
        for code, verdict in ((3.0, "fail"), (1.0, "fail"), (2.0, "incomplete"), (0.0, "incomplete")):
            self.assertEqual(self.campaign({**full, one: code})[0], verdict, code)

    def test_an_absent_point_or_an_empty_run_is_incomplete(self):
        short = dict.fromkeys(self.ids[1:], 4.0)
        for planned in ((), self.ids):
            verdict, note = self.campaign(short, planned)
            self.assertEqual(verdict, "incomplete")
            self.assertIn(f"77 of 78 declared points completed; planned and not delivered: {self.ids[0]}", note)
            self.assertEqual(self.campaign({}, planned)[0], "incomplete")
        # 78 points, one of them not a declared one: a count would call it complete.
        stray = {**short, "ss_27c_3.30v_wideal_b5ldt3": 4.0}
        self.assertEqual(len(stray), 78)
        self.assertEqual(self.campaign(stray)[0], "incomplete")

    def test_an_intentional_subset_neither_passes_nor_breaks_the_campaign(self):
        pilot = [i for i in self.ids if i.startswith("ff_") and split_id(i)[3] in ("wideal", "wedge", "wworst")]
        self.assertEqual(len(pilot), 3)
        verdict, note = self.campaign(dict.fromkeys(pilot, 4.0), pilot)
        self.assertIsNone(verdict)
        self.assertIn("3 of 78 declared points completed; an intentional subset", note)
        self.assertEqual(self.campaign({**dict.fromkeys(pilot, 4.0), pilot[0]: 3.0}, pilot)[0], "fail")
        self.assertEqual(self.campaign(dict.fromkeys(pilot[:2], 4.0), pilot)[0], "incomplete")

    def test_the_runner_says_what_it_planned(self):
        planned = [p for p in self.tb.declared_grid() if p.corner_id.startswith("ff_")]
        table = cli.build_derived_tables(self.tb, [], [], planned)[0]
        self.assertEqual(table.verdict, "incomplete")
        self.assertEqual(table.notes[-1].count("ff_-40c_3.63v"), 6)
        self.assertNotIn("fs_", table.notes[-1])

    def test_the_smoke_manifest_cannot_read_a_lock_verdict(self):
        smoke = json.loads((CAMPAIGN / "testbench-smoke" / "tb.json").read_text())
        self.assertEqual(smoke["params"]["tstop"], "1.5u")
        self.assertEqual(smoke["derived"]["tables"], [])
        self.assertEqual(smoke["netlist"], "../testbench/tb_ref_drive_closed_loop.sp")
        self.assertEqual(len(testbench.load(CAMPAIGN / "testbench-smoke").declared_grid()), 6)

    def test_the_smoke_record_cites_the_deck_where_it_is(self):
        deck = "sim/reference-input-closed-loop/testbench/tb_ref_drive_closed_loop.sp"
        for directory in ("testbench", "testbench-smoke"):
            provenance = testbench.load(CAMPAIGN / directory).provenance()
            self.assertEqual(provenance["netlist_path"], deck)
        self.assertTrue((SIM_DIR.parent / deck).is_file())

    def test_both_smoke_manifests_cover_the_recorded_points(self):
        manifests = SIM_DIR.parent / "manifests" / "artifacts"
        for run, count in (("20270101-223741-6b57f60", 4), ("20270101-230227-8a29f8f", 6)):
            record = (CAMPAIGN / "records" / f"{run}.md").read_text()
            ids = [line.split("`")[1] for line in record.splitlines() if line.startswith("  | `typical_")]
            self.assertEqual(len(ids), count)
            prefix = f"sim/{CAMPAIGN.name}/corners/{run}/"
            manifest = manifests / f"{CAMPAIGN.name}-{run}.manifest.json"
            entries = json.loads(manifest.read_text())["entries"]
            self.assertCountEqual(
                [entry["name"] for entry in entries],
                [prefix + "raw_measures.csv", *(prefix + pid + ".log" for pid in ids)],
            )

    def test_both_manifests_write_clk_and_declare_the_same_measures(self):
        smoke = json.loads((CAMPAIGN / "testbench-smoke" / "tb.json").read_text())
        self.assertEqual(smoke["analyses"], self.manifest["analyses"])
        self.assertIn("wrdata ref_drive_trace.csv v(ref) v(fb) v(clk)", smoke["analyses"])
        self.assertEqual(smoke["derived"]["measures"], self.manifest["derived"]["measures"])


if __name__ == "__main__":
    unittest.main()
