"""Package and restore one mc-cp-mismatch record using its measured unit IDs."""

import csv
import gzip
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from fleet_batch import (EXP, cached, execution_host, expected_units, group_of, load, require,
                         sha, split_groups)

WORK = EXP / "work"
REPO = EXP.parents[1]
BENCH = "mc-cp-mismatch"
SAMPLES = {"dc": "mc_cp_dc.csv", "sw": "mc_cp_switch.csv",
           "pfd": "mc_pfd_cp.csv", "dff": "mc_dff_ctq.csv"}


def record_tags(directory, samples):
    """Return the log basenames behind this record's measured rows and behind
    the draws it lists as errored, plus the CSV names."""
    measured, errored = set(), set()
    files = dict(SAMPLES) if samples else {}
    files["control"] = "negative_control.csv"
    if samples and (directory / "mc_cp_errored.csv").exists():
        files["errored"] = "mc_cp_errored.csv"
    for stage, name in files.items():
        tags = errored if stage == "errored" else measured
        with (directory / name).open() as stream:
            for row in csv.DictReader(line for line in stream if not line.startswith("#")):
                corner = row["corner"]
                if stage == "control":
                    tags.add(f"ctl_{row['stage']}_{corner}_{row['run']}")
                else:
                    kind = row["stage"] if stage == "errored" else stage
                    base = f"{kind}_{corner}_seed{int(row['seed']):03}"
                    suffixes = ("_dm1n", "_d0", "_d1n") if kind == "pfd" else ("",)
                    tags.update(base + suffix for suffix in suffixes)
    require(all(re.fullmatch(r"[\w.\-]+", tag) for tag in measured | errored), "invalid unit ID")
    return measured, errored, files.values()


def members(directory, grid, rid):
    measured, listed, csvs = record_tags(directory, grid != "control")
    tags = measured | listed
    expected = expected_units(WORK / "batch" / "control")
    if grid == "nominal":
        expected = {t: u for t, u in expected.items() if u["corner"] == "typical_27c_3.30v"}
    if grid != "control":
        expected.update(expected_units(WORK / "batch" / grid))
    require(tags == expected.keys(), f"{rid}: CSV rows and composed grid differ")
    for suffix, dut in [("cppfd", "dut.spice"), ("dff", "dut_dff.spice")]:
        snapshot = EXP / "netlist-snapshots" / f"{rid}-{suffix}.spice"
        require(snapshot.read_bytes() == (WORK / dut).read_bytes(), f"{dut} differs from snapshot")

    workers = {}
    receipts = {}
    for tag in sorted(tags):
        receipt = cached(WORK, tag, expected[tag])
        worker = receipt.pop("worker_environment")
        job = receipt["job_id"]
        require(workers.setdefault(job, worker) == worker, f"{job}: inconsistent worker stamps")
        receipts[tag] = receipt
        archived = directory / f"{tag}.log"
        log = (WORK / tag / "ngspice.log").read_bytes()
        if archived.exists():
            require(archived.read_bytes() == log, f"{rid}: {tag} differs from recorded output")
        yield f"{tag}.log", log
        if "stderr_sha256" in receipt:
            stderr = (WORK / tag / "stderr.log").read_bytes()
            require(sha(stderr) == receipt["stderr_sha256"], f"{tag}: changed stderr")
            yield f"{tag}.stderr.log", stderr
    split = split_groups(receipts)
    require(not split, f"{rid}: grouped units split across jobs: {split[:5]}")
    # A draw is one unit, or a PFD seed's three legs: any errored leg errors it.
    listed_draws = {group_of(tag) for tag in listed}
    errored_draws = {group_of(tag) for tag, receipt in receipts.items()
                     if receipt.get("status") == "error"}
    both = sorted(listed_draws & {group_of(tag) for tag in measured})
    require(not both, f"{rid}: draws both measured and listed as errored: {both[:5]}")
    differ = sorted(listed_draws ^ errored_draws)
    require(not differ, f"{rid}: errored CSV and error receipts differ: {differ[:5]}")
    for name in sorted(csvs):
        yield name, (directory / name).read_bytes()
    yield "fleet.json", json.dumps({"jobs": workers, "units": receipts}, sort_keys=True).encode()


def manifest(rid):
    return REPO / "manifests" / "artifacts" / f"{BENCH}-{rid}.manifest.json"


def legacy_job_grids(units):
    """Consult launch ledgers only for measured units missing their source grid."""
    needed = {unit["job_id"] for unit in units if not unit.get("source_grid")}
    if not needed:
        return {}
    origins = {}
    for grid in ("control", "full", "nominal"):
        batch = WORK / "batch" / grid
        ledger = batch / "accepted.json"
        jobs = set(load(ledger).values()) if ledger.exists() else set()
        legacy = batch / "jobs.tsv"
        if legacy.exists():
            with legacy.open() as stream:
                jobs.update(job for _, job in csv.reader(stream, delimiter="\t"))
        for job in jobs & needed:
            require(origins.setdefault(job, grid) == grid, f"{job}: conflicting launch grids")
    return origins


def execution_summary(evidence, grid):
    """Count only the units in this record, by executing host and launch grid."""
    origins = legacy_job_grids(evidence["units"].values())
    hosts = Counter()
    backends = Counter()
    sources = defaultdict(Counter)
    jobs = set()
    for tag, unit in evidence["units"].items():
        job = unit["job_id"]
        jobs.add(job)
        worker = evidence["jobs"][job]
        backends[worker.get("execution_backend", "batch")] += 1
        hosts[execution_host(unit.get("execution_host"), worker.get("hostname"))] += 1
        source = unit.get("source_grid") or origins.get(job, "")
        kind = "control" if tag.startswith("ctl_") else "sample"
        sources[kind, source][job] += 1

    labels = [f"`{name}` ({hosts[name]:,})" for name in sorted(hosts) if name]
    if hosts[""]:
        labels.append(f"unattributed ({hosts['']:,})")
    backend = ", ".join(f"`{name}` ({count:,} {'unit' if count == 1 else 'units'})"
                        for name, count in sorted(backends.items()))
    if len(backends) == 1:
        backend = f"`{next(iter(backends))}`"
    lines = [
        (f"  - Execution backend: {backend} (klt deck list). The receipts cover "
         f"{len(evidence['units']):,} units from {len(jobs)} jobs."),
        "  - Execution hosts (unit counts): " + ", ".join(labels),
    ]
    for (kind, source), counts in sorted(sources.items()):
        if source:
            origin = "from" if source == grid else "reused from"
            origin += f" the `{source}` grid"
        else:
            origin = "with unavailable source grid"
        lines.append(f"  - {kind.capitalize()} units: {sum(counts.values()):,} {origin} "
                     f"({len(counts)} {'job' if len(counts) == 1 else 'jobs'}).")
    return "\n".join(lines)


def publish(directory, grid, rid):
    # Stable metadata makes retries produce the same content-addressed object.
    with tempfile.TemporaryDirectory(dir=WORK) as scratch:
        archive = Path(scratch) / f"{rid}.tar.gz"
        with (
            archive.open("wb") as raw,
            gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz,
            tarfile.open(mode="w|", fileobj=gz) as tar,
        ):
            for name, data in members(directory, grid, rid):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        path = manifest(rid)
        if path.exists():
            require([entry["sha256"] for entry in load(path)["entries"]] == [sha(archive.read_bytes())],
                    f"{rid}: existing manifest describes different evidence")
        else:
            subprocess.run([str(REPO / "sim/lib/artifact-put.sh"), BENCH, rid, archive.name],
                           cwd=scratch, check=True, stdout=sys.stderr)
        subprocess.run(["klt", "artifact", "verify", str(path)], cwd=REPO, check=True, stdout=sys.stderr)
        # Render from the very same receipt index whose archive was verified.
        with tarfile.open(archive) as tar:
            return json.load(tar.extractfile("fleet.json"))


def restore(rid, directory):
    entry, = load(manifest(rid))["entries"]
    directory.mkdir(exist_ok=True, parents=True)
    require(not any(directory.iterdir()), f"restore needs an empty directory: {directory}")
    with tempfile.TemporaryDirectory() as scratch:
        archive = Path(scratch) / "evidence.tar.gz"
        subprocess.run(["klt", "artifact", "get", entry["sha256"], "-o", str(archive)], cwd=REPO, check=True)
        require(sha(archive.read_bytes()) == entry["sha256"], "downloaded archive checksum differs")
        with tarfile.open(archive) as tar:
            for member in tar:
                require(member.isfile() and re.fullmatch(r"[\w.-]+\.(csv|log|json)", member.name),
                        f"invalid evidence file {member.name}")
                with (directory / member.name).open("xb") as dest:
                    shutil.copyfileobj(tar.extractfile(member), dest)


def main(args):
    action, directory, *rest = args
    directory = Path(directory)
    if action == "local-logs":
        # Called after the CSVs and the shared control writer have completed.
        measured, errored, _ = record_tags(directory, True)
        for tag in measured | errored:
            if not tag.startswith("ctl_"):
                shutil.copyfile(WORK / tag / "ngspice.log", directory / f"{tag}.log")
        return
    rid = rest[-1]
    require(re.fullmatch(r"\d{8}-\d{6}-[a-f0-9]{7}", rid), "invalid record ID")
    if action == "restore":
        restore(rid, directory)
    elif action == "publish" and rest[0] in ("control", "full", "nominal"):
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
