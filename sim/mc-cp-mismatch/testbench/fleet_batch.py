"""Validate mc-cp-mismatch deck-list inputs, submission receipts and collected logs."""

import csv
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
PDK = json.loads((EXP.parent / "pdk.json").read_text())
ENGINE = "47"
# Upper bound on the decks of one batch job. A job's units run concurrently on
# its instance's worker pool, so a job's wall clock is its serial engine time
# divided by that pool width -- and the fleet kills a job at its whole-job
# ceiling (3600 s) regardless. At this campaign's pinned per-unit costs
# (dc 1.2 s, sw 17 s, pfd 14 s, dff 2.3 s) a slice of at most this many decks
# is at most ~6,900 s of serial engine time, about 15 min at the 8 workers of
# a 16-vCPU `sim` instance, so it stays under the ceiling even on a pool half
# as wide. The 184-unit default grid (100/16/16/20) still fits one job per
# corner; the 1,020-unit grid of 200/200/200/20 (#1092) becomes two.
UNITS_PER_JOB = int(os.environ.get("FLEET_UNITS_PER_JOB", "512"))
# The worker and completion rules are shared with sim/vco-tuning-range.
LIB = EXP.parent / "lib"
if str(LIB) not in sys.path:
    sys.path.insert(0, str(LIB))
import fleet_receipt  # noqa: E402
# Units allowed to END in a solver error (testbench/nonconverged-units.txt).
# They are composed and run like any other; only these may be collected as
# errored attempts. Anything else not passing fails the collection.
NONCONVERGED = frozenset(
    line.split("#", 1)[0].strip()
    for line in (HERE / "nonconverged-units.txt").read_text().splitlines()
    if line.split("#", 1)[0].strip())
METRICS = {
    "dc": {f"MCDC_{v}": ["iup", "idn"] for v in ("LO", "MID", "HI")},
    "sw": {"MCSW": ["iup_ss", "idn_ss", "qup", "qdn", "wup", "wdn", "wskew"]},
    "pfd": {"MCPFD": ["qnet"]},
    "dff": {"tcq_r": ["tcq_r"], "tcq_f": ["tcq_f"]},
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_text())


def save(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, sort_keys=True, indent=1) + "\n")
    tmp.replace(path)


def require(condition, message):
    if not condition:
        raise ValueError(message)


require(UNITS_PER_JOB >= 1, "FLEET_UNITS_PER_JOB must be a positive integer")


def check_log(data, stage):
    text = data.decode("utf-8", errors="replace")
    for marker, fields in METRICS[stage.removeprefix("ctl_")].items():
        rows = re.findall(rf"^{marker}\s+[^\n]*", text, re.MULTILINE)
        require(rows, f"missing {marker}")
        for field in fields:
            value = re.search(rf"\b{field}\s*=\s*(\S+)", rows[-1])
            require(value and math.isfinite(float(value[1])), f"invalid {field}")


def expected_units(batch):
    decks = batch / "decks"
    work = batch.parent.parent
    units = {}
    includes = {}
    with (batch / "units.tsv").open() as stream:
        for tag, stage, corner, timeout, deck in csv.reader(stream, delimiter="\t"):
            if deck not in includes:
                names = [deck] if deck == "dut_dff.spice" else [deck, "dut.spice"]
                includes[deck] = {}
                for name in names:
                    source = work / name if name.startswith("dut") else HERE / name
                    digest = sha(source.read_bytes())
                    require(sha((decks / name).read_bytes()) == digest,
                            f"{name} changed since compose")
                    includes[deck][name] = digest
            require(tag not in units, f"duplicate unit {tag}")
            units[tag] = {"stage": stage, "corner": corner,
                          "key": {"deck": f"{tag}.spice", "engine": "ngspice",
                                  "deck_sha256": sha((decks / f"{tag}.spice").read_bytes()),
                                  "inputs": {}, "includes": includes[deck], "outputs": [],
                                  "timeout_s": int(timeout), "engine_version": ENGINE}}
    require(units, f"empty expected grid in {batch}; compose first")
    return units


def execution_host(*observations):
    """Return a reported machine identifier suitable for a record, if any."""
    for name in observations:
        if (isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9._-]+", name)
                and name.lower() not in ("unavailable", "unknown", "unattributed")):
            return name
    return ""


def check_unit(tag, unit, receipt, data):
    require(receipt["id"] == tag and receipt["key"] == unit["key"],
            f"{tag}: deck/DUT or simulator differs")
    require(bool(receipt["job_id"]) and receipt["stdout_sha256"] == sha(data),
            f"{tag}: missing fleet job or changed stdout")
    fleet_receipt.check_worker(receipt["worker_environment"], PDK, ENGINE)
    check_log(data, unit["stage"])


def group_of(tag):
    """Units that must execute on one worker: a PFD seed's three dphi decks, and
    the five negative-control runs of a stage and corner, which are compared
    with each other (a difference between hosts would read as a seed effect)."""
    match = (re.fullmatch(r"(pfd_.+_seed\d+)_(?:dm1n|d0|d1n)", tag)
             or re.fullmatch(r"(ctl_.+)_(?:mc1_seedA_run[12]|mc1_seedB|mc0_seed[AB])", tag))
    return match[1] if match else tag


def grouped(tags):
    groups = {}
    for tag in tags:
        groups.setdefault(group_of(tag), []).append(tag)
    return groups


def split_groups(receipts):
    """Groups whose receipts name more than one fleet job. One job is one
    worker, the only common execution host the receipts establish."""
    return [name for name, tags in grouped(receipts).items()
            if len({receipts[tag]["job_id"] for tag in tags}) > 1]


def solver_error_reason(tag, receipt, stdout, stderr):
    """Require the worker and attach evidence before excluding this draw, even on replay."""
    result = receipt.get("worker_result", {})
    row = receipt.get("reported_result", {})
    fleet_receipt.check_result(tag, result, row, receipt["key"]["deck_sha256"], expected_status="error")
    # This grid declares no output files. Its only outputs are the two streams.
    require(row.get("output_sha256", {}) == {}, f"{tag}: undeclared output digest")
    fleet_receipt.check_stream(tag, row, "stdout", stdout)
    fleet_receipt.check_stream(tag, row, "stderr", stderr)
    evidence = b"\n".join((stdout, stderr)).decode(errors="replace")
    match = re.search(r"Timestep too small[^\r\n]*", evidence)
    require(match, f"{tag}: error is not a solver non-convergence")
    return match[0]


def cached(work, tag, unit):
    directory = work / tag
    if tag in NONCONVERGED and (directory / "errored.json").exists():
        receipt = load(directory / "errored.json")
        data = (directory / "ngspice.log").read_bytes()
        stderr = (directory / "stderr.log").read_bytes()
        require(receipt["id"] == tag and receipt["key"] == unit["key"]
                and receipt["status"] == "error" and bool(receipt["job_id"])
                and receipt["stdout_sha256"] == sha(data)
                and receipt["stderr_sha256"] == sha(stderr)
                and receipt["reason"] == solver_error_reason(tag, receipt, data, stderr),
                f"{tag}: errored attempt differs from the grid")
        fleet_receipt.check_worker(receipt["worker_environment"], PDK, ENGINE)
        return receipt
    receipt = load(directory / "fleet.json")
    check_unit(tag, unit, receipt, (directory / "ngspice.log").read_bytes())
    return receipt


def request_name(request, units):
    keys = [units[d["id"]]["key"] for d in request["decks"]]
    fingerprint = sha(json.dumps([request, keys], sort_keys=True).encode())
    return f"request-{fingerprint}.json"


def compose(batch, units, jobs):
    work = batch.parent.parent
    # Ledger every launched request before regrouping: a unit cached since the
    # launch changes the request names, and an unledgered receipt is then lost.
    for path in sorted(batch.glob("request-*.json")):
        accepted_job(batch, path.name, jobs)
    receipts = {}
    for tag, unit in units.items():
        try:
            receipts[tag] = cached(work, tag, unit)
        except (OSError, ValueError, KeyError, TypeError):
            pass
    groups = grouped(units)
    split = set(split_groups(receipts))
    pending = {tag: units[tag] for name, tags in groups.items()
               if name in split or any(tag not in receipts for tag in tags)
               for tag in tags}
    count = len(pending)
    active = []
    # Re-attach an accepted, partially collected request after interruption.
    for name in jobs:
        request = load(batch / name)
        tags = [d["id"] for d in request["decks"]]
        if (all(tag in units for tag in tags) and any(tag in pending for tag in tags)
                and all(set(groups[group_of(tag)]) <= set(tags) for tag in tags)
                and request_name(request, units) == name):
            active.append(name)
            for tag in tags:
                pending.pop(tag, None)
    by_corner = defaultdict(list)
    for tag, unit in pending.items():
        by_corner[unit["corner"]].append({"id": tag, "deck": f"decks/{tag}.spice",
                                          "outputs": [], "timeout_s": unit["key"]["timeout_s"]})
    # Slices keep the corner's stage order (dc, sw, pfd, dff), so a slice's
    # cost is bounded by the cap, not by where the stage boundaries fall. A
    # group (group_of) is never cut: a slice closes early instead.
    # FLEET_PACK_CORNERS=1 lets a small re-run share jobs across corners.
    if os.environ.get("FLEET_PACK_CORNERS") == "1":
        by_corner = {"": [deck for decks in by_corner.values() for deck in decks]}
    slices = []
    for decks in by_corner.values():
        by_id = {deck["id"]: deck for deck in decks}
        current = []
        for name, tags in grouped(by_id).items():
            require(len(tags) <= UNITS_PER_JOB,
                    f"{name} needs {len(tags)} decks in one job; FLEET_UNITS_PER_JOB={UNITS_PER_JOB}")
            if current and len(current) + len(tags) > UNITS_PER_JOB:
                slices.append(current)
                current = []
            current.extend(by_id[tag] for tag in tags)
        if current:
            slices.append(current)
    for decks in slices:
        # One thread per unit, as the predecessor records ran under run.sh's
        # OMP pin. The pin is the in-deck `num_threads` write_unit_deck emits:
        # the batch worker does not apply `options.threads_per_worker`
        # (klayout-tools#11552; the fleet image's runner predates the option,
        # and a client that knows that refuses the request), so the request
        # states only what the worker honours.
        request = {"backend": "batch", "models": {"pdk": PDK["variant"]}, "decks": decks,
                   "options": {"timeout_s": 1800},
                   "batch": {"capacity_wait_s": 600, "poll_timeout_s": 86400}}
        name = request_name(request, units)
        save(batch / name, request)
        active.append(name)
    save(batch / "requests.json", {
        "expected_sha256": sha((batch / "units.tsv").read_bytes()), "requests": active})
    print(f"{len(units)} expected units, {len(units) - count} verified cached, {count} pending")


def checkpoint_job(batch, name, jobs, result):
    job_id = result["job_id"]
    require(isinstance(job_id, str) and re.fullmatch(r"[\w.-]+", job_id), "missing job ID")
    jobs[name] = job_id
    save(batch / "accepted.json", jobs)
    return job_id


def accepted_job(batch, name, jobs):
    if name in jobs:
        return jobs[name]
    # klt checkpoints the launch before returning control to submit.
    receipt = batch / Path(name).stem / "batch-receipt.json"
    if receipt.exists():
        return checkpoint_job(batch, name, jobs, load(receipt))
    return None


def submit(batch, name, jobs):
    if accepted_job(batch, name, jobs) is not None:
        return
    out = batch / Path(name).stem
    cmd = ["klt", "sim", str(batch / name), "--submit-only", "--wait-for-capacity", "600",
           "-o", str(out), "--format", "json"]
    print(f"Submitting {name}", flush=True)
    proc = subprocess.run(cmd, check=False, stdout=subprocess.PIPE, text=True)
    if proc.returncode:
        sys.stderr.write(proc.stdout)
        raise ValueError(f"{name}: submit refused (exit {proc.returncode})")
    checkpoint_job(batch, name, jobs, json.loads(proc.stdout))


def collect(batch, name, job_id, units):
    request = load(batch / name)
    out = batch / f"attached-{job_id}"
    cmd = ["klt", "sim", str(batch / name), "--attach", job_id, "-o", str(out),
           "--format", "json"]
    # klt exits 0 / 3 / 4 for a completed job whose aggregate status is
    # pass / fail / error and still prints the report; only a tool or
    # transport failure leaves nothing to read. The verdict on the units the
    # grid expects is taken below, unit by unit.
    proc = subprocess.run(cmd, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    require(proc.returncode in (0, 3, 4) and proc.stdout,
            f"{job_id}: attach failed (exit {proc.returncode}): "
            f"{proc.stderr.decode(errors='replace')[-400:]}")
    report = json.loads(proc.stdout)
    remote = report["environment"]["remote"]
    returned = {row["id"]: row for row in report["units"]}
    tags = [d["id"] for d in request["decks"]]
    require(set(tags) == returned.keys() and len(tags) == len(report["units"]),
            f"{job_id}: returned unit IDs differ from request")
    require(all(tag in units for tag in tags),
            f"{job_id}: units outside the expected grid")
    failed = [tag for tag in tags if returned[tag]["status"] != "pass"]
    unexplained = [tag for tag in failed
                   if tag not in NONCONVERGED or returned[tag]["status"] != "error"]
    require(report["backend"] == "batch" and remote["job_id"] == job_id and not unexplained,
            f"{job_id}: unexpected fleet report: {unexplained[:5]}")
    require(report["status"] == ("error" if failed else "pass"),
            f"{job_id}: job status {report['status']!r} is not explained by its units")
    worker = remote["worker_environment"]
    fleet_receipt.check_worker(worker, PDK, ENGINE)
    for tag in tags:
        record = load(out / tag / "unit.json")
        directory = batch.parent.parent / tag
        if tag in failed:
            data = (out / tag / "stdout.bin").read_bytes()
            # ngspice reports the stall on stderr; keep it with the attempt.
            stderr = (out / tag / "stderr.bin").read_bytes()
            require(record["key"] == units[tag]["key"], f"{tag}: deck/DUT or simulator differs")
            require(record.get("output_sha256", {}) == {}, f"{tag}: undeclared output digest")
            receipt = {"id": tag, "job_id": job_id, "source_grid": batch.name, "key": record["key"],
                       "worker_environment": worker, "worker_result": record["result"],
                       "reported_result": returned[tag], "status": "error",
                       "stdout_sha256": sha(data), "stderr_sha256": sha(stderr)}
            receipt["reason"] = solver_error_reason(tag, receipt, data, stderr)
            directory.mkdir(exist_ok=True)
            (directory / "fleet.json").unlink(missing_ok=True)
            (directory / "ngspice.log").write_bytes(data)
            (directory / "stderr.log").write_bytes(stderr)
            save(directory / "errored.json", receipt)
            continue
        # The receipt digests the bytes received here, so the shared check
        # compares them with the worker's (or report's) own digest first.
        data = fleet_receipt.check_completion(tag, record["result"], returned[tag],
                                              units[tag]["key"]["deck_sha256"],
                                              (out / tag / "stdout.bin").read_bytes)
        receipt = {"id": tag, "job_id": job_id, "source_grid": batch.name, "key": record["key"],
                   "worker_environment": worker, "stdout_sha256": sha(data)}
        # A job ID identifies a launch. Only an identity reported for the
        # executing worker can attribute that launch to a machine.
        host = execution_host(worker.get("hostname"), remote.get("hostname"), remote.get("instance_id"))
        if host:
            receipt["execution_host"] = host
        check_unit(tag, units[tag], receipt, data)
        directory.mkdir(exist_ok=True)
        (directory / "errored.json").unlink(missing_ok=True)
        tmp = directory / "ngspice.log.tmp"
        tmp.write_bytes(data)
        tmp.replace(directory / "ngspice.log")
        save(directory / "fleet.json", receipt)


def main(action, batch):
    units = expected_units(batch)
    ledger = batch / "accepted.json"
    jobs = load(ledger) if ledger.exists() else {}
    if action == "compose":
        compose(batch, units, jobs)
        return
    plan = load(batch / "requests.json")
    require(plan["expected_sha256"] == sha((batch / "units.tsv").read_bytes()),
            "expected grid changed; compose first")
    if action == "verify":
        split = split_groups({tag: cached(batch.parent.parent, tag, unit)
                              for tag, unit in units.items()})
        require(not split, f"grouped units split across jobs: {split[:5]}")
        print(f"verified all {len(units)} expected units")
    elif action == "simulator":
        tag = next(iter(units))
        receipt = cached(batch.parent.parent, tag, units[tag])
        print("ngspice-" + receipt["key"]["engine_version"])
    elif action == "recover":
        # Original two-column ledgers do not pin request contents. Only a
        # successful attach and worker input-key check can adopt those units.
        with (batch / "jobs.tsv").open() as stream:
            for name, job_id in csv.reader(stream, delimiter="\t"):
                collect(batch, name, job_id, units)
    elif action in ("submit", "collect", "status"):
        for name in plan["requests"]:
            require(request_name(load(batch / name), units) == name, f"{name}: recompose inputs")
            if action == "submit":
                submit(batch, name, jobs)
            elif action == "collect":
                job_id = accepted_job(batch, name, jobs)
                if job_id is None:
                    print(f"not submitted: {name}")
                else:
                    collect(batch, name, job_id, units)
            else:
                subprocess.run(["klt", "sim", str(batch / name), "--job-status", jobs[name],
                                "--format", "json"], check=True)
    else:
        raise ValueError(f"unknown operation {action}")


if __name__ == "__main__":
    try:
        main(sys.argv[1], Path(sys.argv[2]))
    except (KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"run_batch: {exc}")
