#!/usr/bin/env python3
"""Measure signed pump charge at fixed REF/FB skew and fixed control voltage."""
import argparse
import cmath
import csv
import math
import sys
from dataclasses import replace
from pathlib import Path

from diagnose_spur import baseline_dut, BASELINE, CAMPAIGN, historical_misses, pump_width
from harness import pdk, runner, testbench
from harness.corners import PvtPoint


def current_tone(path):
    """Peak current at 25 MHz across the two periods used by qnet."""
    begin, end = 60e-9, 140e-9
    omega = 2 * math.pi * 25e6
    samples = []
    with path.open() as src:
        for line in src:
            t, current = map(float, line.split())
            if samples:
                prev_t, prev_y = samples[-1]
                if prev_t < begin < t:
                    weight = (begin - prev_t) / (t - prev_t)
                    samples.append((begin, prev_y + weight * (current - prev_y)))
            samples.append((t, current))
    if samples[0][0] > begin or abs(samples[-1][0] - end) > 1e-17:
        raise ValueError(f"missing charge integration interval in {path}")
    samples = [(t, v) for t, v in samples if t >= begin]
    weighted = [v * cmath.exp(-1j * omega * (t - begin)) for t, v in samples]
    integral = sum((b[0] - a[0]) * (wa + wb) / 2 for a, b, wa, wb
                   in zip(samples, samples[1:], weighted, weighted[1:]))
    return 2 * abs(integral) / (end - begin)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--worst-only", action="store_true")
    drive = parser.add_mutually_exclusive_group()
    drive.add_argument("--fb-lag-ns", type=float, help="one imposed FB delay in ns")
    drive.add_argument("--measured-skew", action="store_true",
                        help="drive the recorded late REF/FB skew and measure pump current at 25 MHz")
    parser.add_argument("--width-scale", type=float, choices=[1, 0.5, 0.25],
                        help="measure only this switch width")
    args = parser.parse_args()
    if args.fb_lag_ns is not None and (not math.isfinite(args.fb_lag_ns) or abs(args.fb_lag_ns) >= 20):
        parser.error("FB lag must be within half a reference period")
    out = args.out.resolve()
    out.mkdir(parents=True)
    loop = testbench.load(CAMPAIGN / "testbench")
    charge = testbench.load(CAMPAIGN.parent / "pfd-deadzone/testbench")
    misses = historical_misses()
    if args.worst_only:
        misses = {max(misses, key=misses.get)}
    points = [point for point in loop.declared_grid() if point.corner_id in misses]
    installation = pdk.find_pdk()

    stimulus = out / "stim.sp"
    # Include the lock detector's UP and DN input loading, at the same static
    # trim as the spur bench. Drive both PFD inputs with matched 200 ps edges.
    stimulus.write_text(charge.netlist.read_text() + """
vtrim ldt 0 'vdd_val'
xld up dn lock vwin 0 0 0 ldt vdd vss lock_detector
""")
    fields = ["corner_id", "width_scale", "fb_lag_ns", "q_per_cycle_fc",
              "third_up_width_ns", "third_dn_width_ns"]
    with BASELINE.open() as src:
        phi = {r["corner_id"]: (float(r["phi_b"]) + 20e-9) % 40e-9 - 20e-9
               for r in csv.DictReader(src)}
    analyses = ("tran 10p 140n 0 10p",)
    scales = (1, 0.5, 0.25)
    if args.measured_skew:
        scales = (1, 0.5)
        analyses += ("set wr_singlescale", "wrdata pump.dat i(vam)")
        fields.append("pump_tone_ua_peak")
    if args.width_scale is not None:
        scales = (args.width_scale,)
    fixed_skews = (0.0, 1e-9) if args.fb_lag_ns is None else (args.fb_lag_ns * 1e-9,)
    source = baseline_dut()
    with (out / "charge.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(fields)
        for scale in scales:
            dut = out / f"scale-{scale}.spice"
            dut.write_text(pump_width(source, scale))
            for point in points:
                for skew in ((phi[point.corner_id],) if args.measured_skew else fixed_skews):
                    params = {**charge.params, "vctrl": point.params["vstart"],
                              "b0_code": "0", "b1_code": "0", "dphi": str(skew)}
                    tb = replace(charge, params=params, netlist=stimulus, dut=(dut,),
                                 dut_export=None, derived=None, analyses=analyses)
                    # SweepPoint belongs to the spur bench. Pass only PVT to
                    # the charge bench, whose controls are specified above.
                    cell = PvtPoint(point.corner, point.temp_c, point.vdd)
                    work = out / f"scale-{scale}" / point.corner_id / f"lag-{skew * 1e9:g}ns"
                    result = runner.run_point(tb, installation, cell, work, timeout_s=900,
                                              omp_env={"OMP_NUM_THREADS": "1", "OMP_THREAD_LIMIT": "1"})
                    if result.status != "ok":
                        raise ValueError(f"{work}: {result.status} {result.message}")
                    m = result.measurements
                    widths = [m[key] * 1e9 if key in m else None for key in ("width_up", "width_dn")]
                    row = [point.corner_id, scale, skew * 1e9, m["qnet"] * 1e15, *widths]
                    if args.measured_skew:
                        row.append(current_tone(work / "pump.dat") * 1e6)
                    writer.writerow(row)
                    handle.flush()


if __name__ == "__main__":
    sys.exit(main())
