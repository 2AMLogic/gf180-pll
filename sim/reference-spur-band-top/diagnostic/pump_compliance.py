#!/usr/bin/env python3
"""Compare pump headroom and current over the cp-compliance DC grid."""
import argparse
import csv
from dataclasses import replace
from pathlib import Path

from diagnose_spur import CAMPAIGN, circuit_control
from harness import pdk, report, runner, testbench


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--control", choices=["baseline", "pump", "pump-quarter"], required=True)
    parser.add_argument("-j", type=int, default=2)
    args = parser.parse_args()
    work = args.out.resolve() / args.control
    work.mkdir(parents=True)
    loop = testbench.load(CAMPAIGN / "testbench")
    dc = testbench.load(CAMPAIGN.parent / "cp-compliance/testbench")
    dut = work / "export.spice"
    dut.write_text(circuit_control(loop.dut[0].read_text(), args.control))
    dc = replace(dc, dut=(dut,), dut_export=None)
    results = runner.run_grid(dc, pdk.find_pdk(), dc.declared_grid(), work, args.j, timeout_s=240)
    if len(results) != 180 or any(r.status != "ok" for r in results):
        raise ValueError("incomplete cp-compliance grid")
    verdicts = report.point_verdicts(dc, results)
    metrics = ["iup_mid_a", "idn_mid_a", "satcasc_lo_v", "satcasc_hi_v", "mism_absmax_pct",
               "iup_flat_pct", "idn_flat_pct"]
    with (work / "metrics.csv").open("w", newline="") as dst:
        table = csv.writer(dst)
        table.writerow(["corner_id", "verdict", *metrics])
        for r in results:
            table.writerow([r.point.corner_id, verdicts[r.point.corner_id],
                            *(r.measurements[key] for key in metrics)])


if __name__ == "__main__":
    main()
