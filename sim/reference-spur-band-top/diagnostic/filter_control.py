#!/usr/bin/env python3
"""Check candidate shunt capacitors on the loop-dynamics campaign's full grid."""
import argparse
import csv
from dataclasses import replace
from pathlib import Path

from diagnose_spur import CAMPAIGN, circuit_control
from harness import cli, derived, pdk, runner, testbench

# Configured legs at each f_ref in MHz, per spec/pll.md's Icp trim-code rule.
LEGS = {1: 4, 2: 4, 4: 3, 8: 2, 16: 1, 25: 1}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--control", choices=["baseline", "c2-double", "ripple"], required=True)
    parser.add_argument("-j", type=int, default=2)
    args = parser.parse_args()
    work = args.out.resolve() / args.control
    work.mkdir(parents=True)
    tb = testbench.load(CAMPAIGN.parent / "loop-dynamics/testbench")
    dut = work / "filter.spice"
    dut.write_text(circuit_control(tb.dut[0].read_text(), args.control))
    tb = replace(tb, dut=(dut,))
    results = runner.run_grid(tb, pdk.find_pdk(), tb.declared_grid(), work, args.j, timeout_s=600)
    if len(results) != 99 or any(r.status != "ok" for r in results):
        raise ValueError("incomplete loop-dynamics grid")
    derived.write_derived_tables(cli.build_derived_tables(tb, results, []), work)
    with (work / "loop_margins.csv").open() as src:
        reader = csv.DictReader(line for line in src if not line.startswith("#"))
        cells = [r for r in reader if int(r["trim_units"]) == LEGS[float(r["f_ref_hz"]) / 1e6]]
    if len(cells) != 35:
        raise ValueError(f"expected 35 configured cells, got {len(cells)}")
    with (work / "configured.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=cells[0].keys())
        writer.writeheader()
        writer.writerows(cells)


if __name__ == "__main__":
    main()
