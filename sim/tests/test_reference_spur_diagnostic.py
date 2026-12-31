"""Known-answer checks for free-running sidebands and the spectral lock guard."""
import math
import sys
import tempfile
import unittest
from pathlib import Path

DIAGNOSTIC = Path(__file__).resolve().parents[1] / "reference-spur-band-top/diagnostic"
sys.path.insert(0, str(DIAGNOSTIC))
from lock_window import check_edges, check_trace
from vco_control import measure


class SpectralLockGuard(unittest.TestCase):
    def setUp(self):
        self.period = 40e-9
        self.ref = [i * self.period for i in range(61)]
        self.clk = [(i - 1) * self.period / 8 for i in range(490)]
        self.window = (25.5 * self.period, 41.5 * self.period)

    def covered(self, ref, fb, clk):
        return check_edges(ref, fb, clk, 1 / self.period, 8, self.window)["spectral_window_in_lock_hold"]

    def test_both_bounds_apply(self):
        for phase in (-0.95e-9, 0.95e-9):
            self.assertTrue(self.covered(self.ref, [t + phase for t in self.ref], self.clk))
        self.assertFalse(self.covered(self.ref, [t + 1.05e-9 for t in self.ref], self.clk))
        self.assertFalse(self.covered(self.ref, self.ref, [t * 1.002 for t in self.clk]))

    def test_first_cold_hold_is_timed_from_release(self):
        release = 4.5 * self.period
        result = check_edges(self.ref, self.ref, self.clk, 1 / self.period, 8, release=release)
        self.assertAlmostEqual(result["first_hold_start_s"], 5 * self.period, delta=1e-15)
        short = check_edges(self.ref[:24], self.ref, self.clk, 1 / self.period, 8, release=release)
        self.assertIsNone(short["first_hold_start_s"])

    def test_crossings_survive_a_waveform_block_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            trace = Path(directory) / "edges.dat"
            # Place simultaneous REF, FB and CLK rises at sample 8192, the
            # first sample of the second block. Losing this edge breaks hold.
            with trace.open("w") as out:
                for i in range(8700):
                    ref = int(i % 256 < 128)
                    clk = int(i % 32 < 16)
                    out.write(f"{i * self.period / 256:.16e} {ref} {ref} {clk}\n")
            result = check_trace(trace, 1.0, 1 / self.period, 8)
            self.assertEqual(result["longest_lock_hold_cycles"], 32)
            with self.assertRaisesRegex(ValueError, "trace ended"):
                check_trace(trace, 1.0, 1 / self.period, 8, expected_stop=100 * self.period)

    def test_twenty_consecutive_cycles_cover_the_scored_window(self):
        # 19 edges bracket only 18 valid cycles, even at exactly nominal frequency.
        self.assertFalse(self.covered(self.ref[24:43], self.ref, self.clk))
        gap = self.ref[:31] + self.ref[32:]
        self.assertFalse(self.covered(gap, self.ref, self.clk))
        self.assertFalse(self.covered(self.ref, gap, self.clk))
        self.assertFalse(self.covered(self.ref, self.ref[:31] + [self.ref[30] + 3e-9]
                                      + self.ref[31:], self.clk))


class FreeRunningSpectrum(unittest.TestCase):
    def test_unequal_sidebands_follow_shifted_carrier(self):
        carrier = 200.7e6
        t = [i * 40e-12 for i in range(17001)]
        clk = [1.65 + math.sin(2 * math.pi * carrier * x)
               + 1e-3 * math.sin(2 * math.pi * (carrier - 25e6) * x)
               + 5e-4 * math.sin(2 * math.pi * (carrier + 25e6) * x) for x in t]
        measured, lower, upper = measure(t, clk, 3.3, 20e-9)
        self.assertAlmostEqual(measured / carrier, 1, delta=1e-5)
        self.assertAlmostEqual(lower, -60, delta=0.1)
        self.assertAlmostEqual(upper, 20 * math.log10(5e-4), delta=0.1)


if __name__ == "__main__":
    unittest.main()
