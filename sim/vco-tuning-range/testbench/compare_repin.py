"""Join a vco-tuning-range record's CSV with its predecessor's and print the deltas.

    compare_repin.py <old-evidence-dir> <new-evidence-dir> [<point_id>]

Reads whichever of mismatch.csv and negative_control.csv both directories
hold. No simulator. The new directory is a `fleet_archive.py restore` target.
Relative changes are |new - old| / |old|; sd is the sample (n-1) form.

A joint two-band mismatch.csv (columns point_id, f_a_hz, f_b_hz) is compared
per point as distributions: the verdict quantity is the per-draw ratio's
one-sided 3-sigma low tail, so each point's moments are recomputed from the
draws on both sides. <point_id> cuts the new side to one point of a wider
grid when the old side is the single-point record's form (no point_id
column).
"""

import csv
import statistics
import sys
from pathlib import Path

RATIO_FLOOR = 1.0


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


def joint_draws(path, point):
    """{point_id: [(f_a, f_b), ...]} in file order (the runner writes point, then seed)."""
    table = {}
    for row in rows(path):
        table.setdefault(row.get("point_id", point or ""), []).append(
            (float(row["f_a_hz"]), float(row["f_b_hz"])))
    return table


def moments(draws):
    """One point's verdict statistics, recomputed from its draws."""
    fa = [x for x, _ in draws]
    fb = [y for _, y in draws]
    ratio = [x / y for x, y in draws]
    mean, sd = statistics.mean(ratio), statistics.stdev(ratio)
    return {"n": len(draws), "fa": statistics.mean(fa), "fb": statistics.mean(fb),
            "mean": mean, "sd": sd, "lo": mean - 3 * sd,
            "rho": statistics.correlation(fa, fb),
            "ind": (statistics.mean(fa) - 3 * statistics.stdev(fa)) /
                   (statistics.mean(fb) + 3 * statistics.stdev(fb)),
            "verdict": "PASS" if mean - 3 * sd >= RATIO_FLOOR else "FAIL"}


def rel(x, y):
    return f"{100 * abs(y - x) / abs(x):.3g}%"


def joint(old, new, point=None):
    a, b = joint_draws(old, point), joint_draws(new, point)
    if not a or not (a.keys() <= b.keys() if point else a.keys() == b.keys()):
        raise SystemExit(f"{old.name}: the two files do not cover the same points")
    stats = {key: (moments(a[key]), moments(b[key])) for key in sorted(a)}
    for key, (x, y) in stats.items():
        print(f"point {key}: n {x['n']} -> {y['n']} | f_a mean {x['fa']:.6g} -> {y['fa']:.6g} ({rel(x['fa'], y['fa'])}) "
              f"| f_b mean {x['fb']:.6g} -> {y['fb']:.6g} ({rel(x['fb'], y['fb'])}) "
              f"| ratio mean {x['mean']:.5f} -> {y['mean']:.5f} ({rel(x['mean'], y['mean'])}) "
              f"| ratio sd {x['sd']:.5g} -> {y['sd']:.5g} ({rel(x['sd'], y['sd'])}) "
              f"| mean-3sigma {x['lo']:.5f} -> {y['lo']:.5f} | rho {x['rho']:.4f} -> {y['rho']:.4f} "
              f"| independent bound {x['ind']:.5f} -> {y['ind']:.5f} | {x['verdict']} -> {y['verdict']}")
    if point:
        # Same seed numbers on both sides; whether that is the same draw is a
        # property of the hosts (sim/README.md "Statistical convention"), so
        # the per-seed figure is reported, never graded.
        deltas = [100 * abs(p[0] - q[0]) / q[0] for p, q in zip(b[point], a[point])]
        print(f"  per-seed |change| in f_a over {len(deltas)} common seeds: "
              f"median {statistics.median(deltas):.3g}% max {max(deltas):.3g}%")
    old_bind = min(stats, key=lambda k: stats[k][0]["lo"])
    new_bind = min(stats, key=lambda k: stats[k][1]["lo"])
    flips = sum(x["verdict"] != y["verdict"] for x, y in stats.values())
    print(f"binding point {old_bind} ({stats[old_bind][0]['lo']:.5f}) -> {new_bind} ({stats[new_bind][1]['lo']:.5f}); "
          f"verdict flips {flips} of {len(stats)}")


def main(old, new, point=None):
    a, b = Path(old) / "mismatch.csv", Path(new) / "mismatch.csv"
    if a.exists() and b.exists():
        if "f_a_hz" in rows(b)[0]:
            print("== joint two-band draws (mismatch.csv, per point)")
            joint(a, b, point)
        else:
            print("== mismatch.csv")
            samples(a, b)
    a, b = Path(old) / "negative_control.csv", Path(new) / "negative_control.csv"
    if a.exists() and b.exists():
        print("== negative_control.csv")
        control(a, b)


if __name__ == "__main__":
    main(*sys.argv[1:])
