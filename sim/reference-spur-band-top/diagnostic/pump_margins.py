#!/usr/bin/env python3
"""Apply measured pump DC currents to the campaign's measured filter impedance."""
import argparse
import csv
import tempfile
from pathlib import Path

from diagnose_spur import CAMPAIGN
from filter_control import LEGS
from harness import cli, derived, runner, testbench


def replay(name, work):
    tb = testbench.load(CAMPAIGN.parent / name / "testbench")
    points = tb.declared_grid()
    results = [runner.replay_point(tb, point, work, work) for point in points]
    for point, result in zip(points, results):
        if result is None or result.status != "ok" or result.raw_files_missing:
            raise ValueError(f"incomplete {name} measurement for {point.corner_id} in {work}")
    return tb, results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filter_run", type=Path, help="completed baseline filter_control.py directory")
    parser.add_argument("dc_run", type=Path, help="completed pump_compliance.py control directory")
    parser.add_argument("out", type=Path, help="new directory for the configured margin results")
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    dc, currents = replay("cp-compliance", args.dc_run)
    loop, response = replay("loop-dynamics", args.filter_run)
    if len(currents) != 180 or len(response) != 99:
        raise ValueError("expected 180 pump measurements and 99 filter measurements")
    # Keep the campaign's exact VCO inputs, filter fit and crossover algorithm.
    # Only the six measured current extrema per pump row change between controls.
    reduction = loop.derived.module()
    analyzer = reduction._analyze()
    views = tuple(runner._point_view(loop, r.point, r.measurements, r.raw_files) for r in response)
    run = derived.RunView(loop.experiment, tuple(loop.measure_names), views)
    with tempfile.TemporaryDirectory(dir=args.out) as temporary:
        tmp = Path(temporary)
        derived.write_derived_tables(cli.build_derived_tables(dc, currents, []), tmp)
        z, ac, filters, checks = reduction._write_inputs(run, tmp)
        missing = reduction._input_coverage(filters, checks)
        if missing:
            raise ValueError(missing)
        curves = analyzer.load_filter_z(z)
        analyzer.analyze(curves, analyzer.crosscheck(ac, curves), reduction.KVCO_CSV,
                         tmp / "cp_dc.csv", reduction.CPSW_CSV, tmp)
        with (tmp / "loop_margins.csv").open() as src:
            rows = [r for r in csv.DictReader(src)
                    if int(r["trim_units"]) == LEGS[float(r["f_ref_hz"]) / 1e6]]
        if len(rows) != 35:
            raise ValueError("incomplete configured margin grid")
        with (args.out / "configured.csv").open("w", newline="") as dst:
            writer = csv.DictWriter(dst, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
