#!/usr/bin/env python3
"""Compare minimum-pulse charge gain at representative PFD dead-zone points."""
import argparse
from dataclasses import replace
from pathlib import Path

from diagnose_spur import CAMPAIGN, baseline_dut, circuit_control
from harness import cli, derived, pdk, runner, testbench


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--control", choices=["baseline", "pump-quarter"], required=True)
    parser.add_argument("-j", type=int, default=2)
    args = parser.parse_args()
    work = args.out.resolve() / args.control
    work.mkdir(parents=True)
    circuit = work / "dut.spice"
    circuit.write_text(circuit_control(baseline_dut(), args.control))
    tb = testbench.load(CAMPAIGN.parent / "pfd-deadzone/testbench")
    tb = replace(tb, dut=(circuit,), dut_export=None)
    # Original slow/cold recovery corner, nominal PVT and the worst spur corner.
    cells = {("ss", -40, 2.97), ("typical", 27, 3.30), ("sf", -40, 3.30)}
    points = [p for p in tb.declared_grid() if (p.corner.name, p.temp_c, p.vdd) in cells]
    results = runner.run_grid(tb, pdk.find_pdk(), points, work, args.j, timeout_s=1200)
    if len(results) != 15 or any(r.status != "ok" for r in results):
        raise ValueError("incomplete PFD skew sweep")
    derived.write_derived_tables(cli.build_derived_tables(tb, results, []), work)


if __name__ == "__main__":
    main()
