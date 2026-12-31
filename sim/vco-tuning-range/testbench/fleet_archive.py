"""Package and restore one vco-tuning-range record using its measured unit IDs.

Each grid keeps its own cache root (`sim/vco-tuning-range/work/<grid>/`).
A record archives the sample grid units its CSVs were reduced from, plus
the control grid units when it embeds the control table.
"""

import csv
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

from fleet_batch import EXP, REPO, cached, execution_host, expected_units, require

# fleet_batch adds sim/lib to the import path.
# isort: split
import fleet_archive_io

GRIDS = ("control", "nominal", "band0", "pairgrid")
BENCH = "vco-tuning-range"
DUT = REPO / "design/netlist/vco.spice"


def work_root(grid):
    return EXP / "work" / grid


def seed_tag(prefix, seed):
    return f"{prefix}_seed{int(seed):03}"


def sources(grid):
    """The grids a record reduces: the single-band campaigns embed the control."""
    return ("control", grid) if grid == "nominal" else (grid,)


def record_tags(directory, grid):
    """Return (tags by source grid, CSV names) for the rows this record reduced.

    `grid` is the sample grid the record minted from, or `control` for the
    standalone control record.
    """
    tags = {source: set() for source in sources(grid)}
    csvs = []
    control = directory / "negative_control.csv"
    if "control" in tags:
        require(control.exists(), f"{directory}: missing negative_control.csv")
        csvs.append(control.name)
        with control.open() as stream:
            for row in csv.DictReader(line for line in stream if not line.startswith("#")):
                tags["control"].add(f"ctl_{row['stage']}_{row['corner']}_{row['run']}")
    samples = directory / "mismatch.csv"
    if grid != "control":
        require(samples.exists(), f"{directory}: sample record without mismatch.csv")
        csvs.append(samples.name)
        rows = 0
        with samples.open() as stream:
            for row in csv.DictReader(line for line in stream if not line.startswith("#")):
                if grid == "pairgrid":
                    tag = seed_tag(f"pair_{row['point_id']}", row["seed"])
                else:
                    tag = seed_tag(f"band{int(row['band'])}", row["seed"])
                tags[grid].add(tag)
                rows += 1
        require(rows == len(tags[grid]), f"{directory}: mismatch.csv repeats a unit")
        if grid == "pairgrid":
            require((directory / "per_point.csv").exists(), f"{directory}: missing per_point.csv")
            csvs.append("per_point.csv")
    for name in csvs:
        require(re.fullmatch(r"[\w.-]+\.csv", name), f"invalid CSV name {name}")
    for tag in set().union(*tags.values()):
        require(re.fullmatch(r"[\w.\-]+", tag), f"invalid unit ID {tag}")
    return tags, csvs


def snapshot(rid):
    found = sorted((EXP / "netlist-snapshots").glob(f"{rid}-vco-*.spice"))
    require(len(found) == 1, f"{rid}: expected one vco DUT snapshot, found {len(found)}")
    return found[0]


def members(directory, grid, rid):
    tags, csvs = record_tags(directory, grid)
    require(snapshot(rid).read_bytes() == DUT.read_bytes(), f"{rid}: DUT snapshot differs from the export")

    workers = {}
    receipts = {}
    for source in GRIDS:
        if source not in tags:
            continue
        expected = expected_units(work_root(source) / "batch")
        require(tags[source] == set(expected),
                f"{rid}: CSV rows are not the {source} grid "
                f"({len(set(expected) - tags[source])} units missing, {len(tags[source] - set(expected))} unexpected)")
        for tag in sorted(expected):
            receipt = cached(work_root(source), tag, expected[tag])
            worker = receipt.pop("worker_environment")
            job = receipt["job_id"]
            require(workers.setdefault(job, worker) == worker, f"{job}: inconsistent worker stamps")
            receipts[tag] = receipt
            archived = directory / f"{tag}.log"
            log = (work_root(source) / tag / "ngspice.log").read_bytes()
            if archived.exists():
                require(archived.read_bytes() == log, f"{rid}: {tag} differs from recorded output")
            yield f"{tag}.log", log
    for name in sorted(csvs):
        yield name, (directory / name).read_bytes()
    yield "fleet.json", json.dumps({"jobs": workers, "units": receipts}, sort_keys=True).encode()


def manifest(rid):
    return REPO / "manifests" / "artifacts" / f"{BENCH}-{rid}.manifest.json"


def execution_summary(evidence, grid):
    """Count only the units in this record, by executing host and source grid."""
    hosts = Counter()
    sources = defaultdict(Counter)
    jobs = set()
    for tag, unit in evidence["units"].items():
        job = unit["job_id"]
        jobs.add(job)
        worker = evidence["jobs"][job]
        hosts[execution_host(unit.get("execution_host"), worker.get("hostname"))] += 1
        source = unit["source_grid"]
        kind = "control" if tag.startswith("ctl_") else "sample"
        sources[kind, source][job] += 1

    labels = [f"`{name}` ({hosts[name]:,})" for name in sorted(hosts) if name]
    if hosts[""]:
        labels.append(f"unattributed ({hosts['']:,})")
    lines = [
        ("  - Execution backend: `batch` (klt deck list). The receipts cover "
         f"{len(evidence['units']):,} units from {len(jobs)} jobs."),
        "  - Execution hosts (unit counts): " + ", ".join(labels),
    ]
    for (kind, source), counts in sorted(sources.items()):
        origin = "from" if source == grid else "reused from"
        lines.append(f"  - {kind.capitalize()} units: {sum(counts.values()):,} {origin} the `{source}` grid "
                     f"({len(counts)} {'job' if len(counts) == 1 else 'jobs'}).")
    return "\n".join(lines)


def publish(directory, grid, rid):
    return fleet_archive_io.publish(
        members(directory, grid, rid),
        repo=REPO,
        bench=BENCH,
        rid=rid,
        manifest=manifest(rid),
        scratch_dir=work_root(grid),
    )


def restore(rid, directory):
    fleet_archive_io.restore(directory, repo=REPO, manifest=manifest(rid))


def main(args):
    action, directory, *rest = args
    directory = Path(directory)
    rid = rest[-1]
    require(re.fullmatch(r"\d{8}-\d{6}-[a-f0-9]{7}", rid), "invalid record ID")
    if action == "restore":
        restore(rid, directory)
    elif action == "publish" and rest[0] in GRIDS:
        grid = rest[0]
        evidence = publish(directory, grid, rid)
        print(execution_summary(evidence, grid))
    else:
        raise ValueError(f"unknown operation {args}")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (TypeError, KeyError, ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"fleet archive: {exc}")
