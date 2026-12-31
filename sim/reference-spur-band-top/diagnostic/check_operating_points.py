#!/usr/bin/env python3
"""Check the 200 MHz operating points against the requalified tuning curves."""
import re
import sys
from pathlib import Path

CAMPAIGN = Path(__file__).resolve().parents[1]
SIM = CAMPAIGN.parent
sys.path.insert(0, str(SIM))
from harness import testbench
from harness.derived import load_module

RULE = load_module(CAMPAIGN / "testbench/band_and_vstart_from_vco_record.py")
TUNING = SIM / "vco-tuning-range/records/20261118-021803-deb4ec0.md"


def read_curves():
    # The record prints the seven measured frequencies for each curve. Its
    # unrounded raw CSV resides in the artifact store.
    curves = {band: {} for band in RULE.BAND_CODES}
    columns = None
    for line in TUNING.read_text().splitlines():
        cells = [cell.strip(" `") for cell in line.strip().strip("|").split("|")]
        if cells[0] == "corner-id" and "f7" in cells:
            columns = [cells.index(f"f{i}") for i in range(1, 8)]
        match = re.fullmatch(r"([a-z-]+)_(-?\d+)c_([\d.]+)v_band([0-7])", cells[0])
        if match:
            if columns is None:
                raise ValueError("tuning table missing its f1 through f7 column headings")
            process, temp, supply, band = match.groups()
            key = process, float(temp), float(supply)
            curve = curves[int(band)]
            if key in curve:
                raise ValueError(f"duplicate curve {cells[0]}")
            curve[key] = [float(cells[col]) for col in columns]
    return curves


def main():
    tb = testbench.load(CAMPAIGN / "testbench")
    target = float(tb.params["fref"]) * int(tb.params["nratio"])
    curves = read_curves()
    differences = {}
    print("process,temp_c,vdd_v,band,vstart_v,curve_crossing_v,kvco_mhz_per_v")
    for point in tb.declared_grid():
        key = point.corner.name, point.temp_c, point.vdd
        if key in differences or not all(key in curve for curve in curves.values()):
            raise ValueError(f"duplicate operating point or missing tuning curve for {key}")
        params = point.params
        configured = sum(int(params[f"b{i}_code"]) << i for i in range(3))
        band, crossing, gain = RULE.select_band(curves, key, target)
        if configured != band:
            raise ValueError(f"{key} configured band {configured}, rule selects {band}")
        seed = float(params["vstart"])
        differences[key] = abs(seed - crossing)
        print(f"{point.corner.name},{point.temp_c:g},{point.vdd:.2f},{band},{seed:.3f},"
              f"{crossing:.7f},{gain/1e6:.4f}")
    if len(differences) != 45:
        raise ValueError(f"expected 45 distinct PVT cells, got {len(differences)}")
    print(f"45/45 bands match. Maximum seed difference {max(differences.values())*1000:.4f} mV.",
          file=sys.stderr)


if __name__ == "__main__":
    main()
