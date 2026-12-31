"""Check the 20-cycle phase and frequency hold around the spur window."""
from bisect import bisect_left, bisect_right
from itertools import islice
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness.numeric import crossings


def check_edges(ref, fb, clk, fref, nratio, window=None, release=0.0):
    """Reduce half-rail rising edges, with frequency measured over N CLK cycles."""
    half = 0.5 / fref

    def matching_feedback(edge):
        first = bisect_left(fb, edge - half)
        stop = bisect_left(fb, edge + half)
        return first if stop == first + 1 else None

    matches = [matching_feedback(edge) for edge in ref]
    first_good = first_hold = None
    count = longest = 0
    covered = False
    phase_in_window = []
    ppm_in_window = []
    for i, (begin, end) in enumerate(zip(ref, ref[1:])):
        left, right = matches[i:i + 2]
        clk_index = bisect_right(clk, begin) - 1
        if (begin < release or left is None or right != left + 1 or not half < end - begin < 3 * half
                or clk_index < 0 or clk_index + nratio >= len(clk)):
            first_good = None
            count = 0
            continue
        phase = max(abs(fb[left] - begin), abs(fb[right] - end))
        # N cycles span one reference period at the target output frequency.
        duration = clk[clk_index + nratio] - clk[clk_index]
        ppm = abs(1 / (duration * fref) - 1) * 1e6
        if window is not None and begin < window[1] and end > window[0]:
            phase_in_window.append(phase)
            ppm_in_window.append(ppm)
        if phase > 1e-9 or ppm > 1000:
            first_good = None
            count = 0
            continue
        if first_good is None:
            first_good = begin
        count += 1
        longest = max(longest, count)
        if count == 20 and first_hold is None:
            first_hold = first_good
        if window is not None and count >= 20 and first_good <= window[0] and end >= window[1]:
            covered = True
    return {"first_hold_start_s": first_hold, "spectral_window_in_lock_hold": covered, "longest_lock_hold_cycles": longest,
            "spectral_max_phase_ns": max(phase_in_window) * 1e9 if phase_in_window else None,
            "spectral_max_frequency_error_ppm": max(ppm_in_window) if ppm_in_window else None}


def check_trace(path, vdd, fref, nratio, window=None, release=0.0, expected_stop=None):
    # Cold-start runs can span millions of samples. Keep only crossing times,
    # carrying one sample between blocks to preserve straddling pairs.
    edges = ([], [], [])
    previous = []
    with path.open() as src:
        samples = (tuple(map(float, line.split())) for line in src)
        while block := list(islice(samples, 8192)):
            t, ref, fb, clk = zip(*(previous + block))
            for signal, rises in zip((ref, fb, clk), edges):
                rises.extend(crossings(t, signal, vdd / 2))
            previous = block[-1:]
    if not previous:
        raise ValueError(f"empty edge trace in {path}")
    if expected_stop is not None and abs(previous[-1][0] - expected_stop) > 1e-14:
        raise ValueError(f"edge trace ended at {previous[-1][0]} s, expected {expected_stop} s")
    return check_edges(*edges, fref, nratio, window, release)
