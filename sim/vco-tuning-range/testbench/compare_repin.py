"""Join a vco-tuning-range record's CSV with its predecessor's and print the deltas.

    compare_repin.py <old-evidence-dir> <new-evidence-dir>

Reads whichever of mismatch.csv and negative_control.csv both directories
hold. No simulator. The new directory is a `fleet_archive.py restore` target.
Relative changes are |new - old| / |old|; sd is the sample (n-1) form.
"""

import csv
import statistics
import sys
from pathlib import Path


def rows(path):
    with path.open() as stream:
        return list(csv.DictReader(line for line in stream if not line.startswith("#")))


# The 3-point control (#602) named its stages before #622 added Vctrl to them.
OLD_STAGES = {("band0", "typical_27c_3.30v"): "band0_vc1.8",
              ("band7", "typical_27c_3.30v"): "band7_vc1.8",
              ("band0", "ss_125c_3.63v"): "band0_vc2.7"}


def keyed(path, keys, value):
    table = {}
    for row in rows(path):
        if "stage" in row:
            row["stage"] = OLD_STAGES.get((row["stage"], row["corner"]), row["stage"])
        table[tuple(row[k] for k in keys)] = float(row[value])
    return table


def joined(old, new, keys, value, subset=False):
    """{key: (old value, new value)}, refusing unequal key sets.

    `subset` lets the new file cover more than the old one (a widened control).
    """
    a, b = (keyed(p, keys, value) for p in (old, new))
    if not a or not (a.keys() <= b.keys() if subset else a.keys() == b.keys()):
        raise SystemExit(f"{old.name}: the two files do not cover the same {keys}")
    return {k: (a[k], b[k]) for k in a}


def change(pair):
    return 100 * abs(pair[1] - pair[0]) / abs(pair[0])


def samples(old, new):
    pairs = joined(old, new, ("band", "seed"), "f_hz")
    for band in sorted({k[0] for k in pairs}):
        chosen = [v for k, v in pairs.items() if k[0] == band]
        for label, column in (("old", 0), ("new", 1)):
            values = [v[column] for v in chosen]
            mean, sd = statistics.mean(values), statistics.stdev(values)
            print(f"band {band} {label}: n={len(values)} mean={mean:.6g} sd={sd:.6g} 3sigma={300 * sd / mean:.4g}%")
        deltas = [change(v) for v in chosen]
        print(f"band {band} per-seed |change| in f: median {statistics.median(deltas):.3g}% max {max(deltas):.3g}%")


def control(old, new):
    pairs = joined(old, new, ("stage", "corner", "run", "metric"), "value", subset=True)
    for metric in ("f1", "i1"):
        for run in sorted({k[2] for k in pairs}):
            deltas = [change(v) for k, v in pairs.items() if k[2] == run and k[3] == metric]
            print(f"{metric} {run}: {len(deltas)} points, |change| min {min(deltas):.3g}% "
                  f"max {max(deltas):.3g}%, {sum(d <= 0.07 for d in deltas)} within 0.07%")


def main(old, new):
    for name, compare in (("mismatch.csv", samples), ("negative_control.csv", control)):
        a, b = Path(old) / name, Path(new) / name
        if a.exists() and b.exists():
            print(f"== {name}")
            compare(a, b)


if __name__ == "__main__":
    main(*sys.argv[1:])
