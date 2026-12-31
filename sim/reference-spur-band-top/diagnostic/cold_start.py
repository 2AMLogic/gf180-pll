#!/usr/bin/env python3
"""Measure true acquisition after releasing the lock-time bench's clamp at 0 V."""
import argparse
import hashlib
import json
import math
from dataclasses import replace
from pathlib import Path

from diagnose_spur import baseline_dut, CAMPAIGN, circuit_control
from harness import pdk, runner, testbench
from lock_window import check_trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--corner", required=True, help="one 200 MHz campaign corner ID")
    parser.add_argument("--control", choices=["baseline", "pump", "pump-quarter", "c2-double", "ripple"],
                        default="baseline")
    parser.add_argument("--duration-us", type=float, default=101,
                        help="time after release, including the 20-reference-cycle hold")
    parser.add_argument("--tmax-ps", type=int, choices=[100, 50, 25, 12], default=100)
    parser.add_argument("--timeout", type=int, default=86400, help="wall-clock limit in seconds")
    args = parser.parse_args()
    if not math.isfinite(args.duration_us) or args.duration_us <= 0 or args.timeout <= 0:
        parser.error("duration and timeout must be positive and finite")
    warm = testbench.load(CAMPAIGN / "testbench")
    cold = testbench.load(CAMPAIGN.parent / "lock-time/testbench")
    points = {p.corner_id: p for p in warm.declared_grid()}
    if args.corner not in points:
        parser.error(f"unknown 200 MHz operating point {args.corner!r}")
    point = points[args.corner]
    fref = float(warm.params["fref"])
    tmax = args.tmax_ps * 1e-12
    # SWFORCE opens at half rail, halfway through its 10*tmax falling ramp.
    force = 0.02 / fref
    stop = force + 5 * tmax + args.duration_us * 1e-6
    work = args.out.resolve() / f"{args.control}-{args.tmax_ps}ps-{args.duration_us:g}us" / args.corner
    work.mkdir(parents=True)
    dut = work / "dut.spice"
    dut.write_text(circuit_control(baseline_dut(), args.control))
    params = {**cold.params, **warm.params, "vctrl_ic": "0", "t_force": f"{force:.12g}",
              "tmax": f"{tmax:.12g}", "tstop": f"{stop:.12g}"}
    measures = {
        "release_s": testbench.RawMeasure("tran", "when v(sctrl)='vdd_val/2' fall=1"),
        "clamped_v": testbench.RawMeasure("tran", "find v(vctrl) at='t_force'"),
        "final_v": testbench.RawMeasure("tran", "find v(vctrl) at='tstop-1p'"),
    }
    cold = replace(cold, dut=(dut,), dut_export=None, params=params, derived=None, checks={},
                   raw_measures=measures, raw_files=(testbench.RawFileSpec("edges.dat"),),
                   analyses=("save v(sctrl) v(vctrl) v(ref) v(fb) v(clk)",
                             "tran {tstep} {tstop} 0 {tmax}", "set wr_singlescale",
                             "wrdata edges.dat v(ref) v(fb) v(clk)"))
    install = pdk.find_pdk()
    result = runner.run_point(cold, install, point, work, timeout_s=args.timeout)
    if result.status != "ok":
        raise RuntimeError(f"{point.corner_id}: {result.status} {result.message}")
    release = result.measurements["release_s"]
    if abs(release - (force + 5 * tmax)) > 1e-14:
        raise ValueError(f"unexpected clamp release time {release} s")
    edges = result.raw_files["edges.dat"].path
    hold = check_trace(edges, point.vdd, fref, int(warm.params["nratio"]),
                       release=release, expected_stop=stop)
    start = hold["first_hold_start_s"]
    record = {"corner_id": point.corner_id, "control": args.control, "tmax_ps": args.tmax_ps,
              "duration_us": args.duration_us, "simulator": result.simulator, "solver": result.solver,
              "init": result.init, "open_pdks": install.version, "pdk": install.variant,
              "dut_sha256": hashlib.sha256(dut.read_bytes()).hexdigest(),
              **result.measurements, "longest_hold_cycles": hold["longest_lock_hold_cycles"],
              "lock_time_us": None if start is None else (start - release) * 1e6}
    output = json.dumps(record, indent=2) + "\n"
    (work / "cold-start.json").write_text(output)
    print(output, end="")


if __name__ == "__main__":
    main()
