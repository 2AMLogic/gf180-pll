#!/usr/bin/env python3
"""Look for apparent reference sidebands in an isolated, fixed-tune VCO."""
import argparse
import csv
import math
from dataclasses import replace
from pathlib import Path

from diagnose_spur import CAMPAIGN, baseline_dut, historical_misses
from harness import pdk, runner, testbench
from harness.derived import load_module
from harness.numeric import crossings, linfit

SPECTRUM = load_module(CAMPAIGN.parent / "reference-spur/testbench/derive.py")
WINDOWS = (0.36e-6, 1.0e-6)
FREF = 25e6
SPAN = 16 / FREF


def measure(t, clk, vdd, start):
    # The free-running oscillator is off-frequency. Centre the transform on
    # the carrier estimated from half-rail rising edges in this same window.
    stop = start + SPAN
    rises = crossings(t, clk, vdd / 2, window=(start, stop))
    if len(rises) < 2:
        raise ValueError("insufficient oscillator edges")
    period, _, _ = linfit(range(len(rises)), rises)
    carrier = 1 / period
    count = 16 * SPECTRUM.NSAMP_PER_REF
    dt = SPAN / count
    wave = SPECTRUM.resample(t, clk, start, dt, count)
    weighted = [sample * weight for sample, weight in zip(wave, SPECTRUM.hann(count))]

    def amplitude(frequency):
        step = 2 * math.pi * frequency * dt
        re = sum(value * math.cos(i * step) for i, value in enumerate(weighted))
        im = sum(value * math.sin(i * step) for i, value in enumerate(weighted))
        return math.hypot(re, im)

    scale = amplitude(carrier)
    lower, upper = [20 * math.log10(amplitude(carrier + offset) / scale)
                    for offset in (-FREF, FREF)]
    return carrier, lower, upper


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reference", choices=["dc", "pulse"], required=True)
    parser.add_argument("--tmax-ps", type=int, choices=[100, 50, 25, 12], default=100)
    parser.add_argument("--worst-only", action="store_true")
    parser.add_argument("-j", type=int, default=1)
    args = parser.parse_args()
    out = args.out.resolve() / f"{args.reference}-{args.tmax_ps}ps"
    out.mkdir(parents=True)
    tb = testbench.load(CAMPAIGN / "testbench")
    misses = historical_misses()
    if args.worst_only:
        misses = {max(misses, key=misses.get)}
    points = [p for p in tb.declared_grid() if p.corner_id in misses]
    source = "pulse(0 'vdd_val' 20n 200p 200p 20n 40n)" if args.reference == "pulse" else "dc 0"
    fragment = out / "vco.sp"
    fragment.write_text(f"""
vref unused 0 {source}
vvdd vdd 0 dc 'vdd_val'
vvc vctrl 0 dc 'vstart'
vb0 b0 0 dc 'vdd_val*b0_code'
vb1 b1 0 dc 'vdd_val*b1_code'
vb2 b2 0 dc 'vdd_val*b2_code'
xring vctrl b0 b1 b2 clk vdd 0 vco
.ic v(xring.y1)=0 v(xring.y2)='vdd_val' v(xring.y3)=0 v(xring.y4)='vdd_val' v(xring.y5)=0
""")
    dut = out / "dut.spice"
    dut.write_text(baseline_dut())
    tb = replace(tb, dut=(dut,), netlist=fragment, derived=None, raw_measures={}, measure={},
                 dut_export=None, checks={}, analyses=(f"tran 2n 1.65u 0.32u {args.tmax_ps}p",
                                                       "set wr_singlescale",
                                                       "wrdata spur.dat v(clk) v(vctrl)"))
    results = runner.run_grid(tb, pdk.find_pdk(), points, out, args.j, timeout_s=2400)
    with (out / "sidebands.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["corner_id", "start_s", "carrier_hz", "lsb_dbc", "usb_dbc"])
        for result in results:
            if result.status != "ok":
                raise ValueError(f"{result.point.corner_id}: {result.message}")
            raw = result.raw_files["spur.dat"]
            for start in WINDOWS:
                values = measure(raw.column("t"), raw.column("clk"), result.point.vdd, start)
                writer.writerow([result.point.corner_id, start, *values])


if __name__ == "__main__":
    main()
