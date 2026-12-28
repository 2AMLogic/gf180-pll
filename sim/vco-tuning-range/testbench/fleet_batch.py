"""Validate vco-tuning-range deck-list inputs, submission receipts and collected logs.

The compose/submit/collect/recover/verify state machine is sim/mc-cp-mismatch/
testbench/fleet_batch.py's, unchanged; what differs is campaign-specific and
lives in KINDS (the measurement lines a unit must print) and expected_units
(the inputs each unit deck closes over: the campaign deck and vco.spice).
"""

import csv
import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
REPO = EXP.parents[1]
PDK = json.loads((EXP.parent / "pdk.json").read_text())
ENGINE = "47"
# Terminal job states that did not complete (klt's "done" is the other one).
FAILED_STATES = ("failed", "timeout", "cancelled")
# Upper bound on units per fleet job (see compose).
REQUEST_UNITS = 500
# Measurement lines each deck kind must print (simenv_meas reads f1/i1 off the
# single-band deck's .meas output; run_band_pair_worst_corner.sh reads the
# two-band deck's echo lines).
KINDS = {
    "single": [r"^f1\s*=\s*(\S+)", r"^i1\s*=\s*(\S+)"],
    "pair": [r"^MCVCOPAIR_A\s+tp=\S+\s+f=(\S+)\s+i=(\S+)",
             r"^MCVCOPAIR_B\s+tp=\S+\s+f=(\S+)\s+i=(\S+)"],
}
# An error line simenv_run_deck would have refused locally.
FATAL = re.compile(r"^ *(fatal|error)|could not find|unknown subckt|no such (vector|parameter)",
                   re.IGNORECASE | re.MULTILINE)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_text())


def save(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, sort_keys=True, indent=1) + "\n")
    tmp.replace(path)


class UnitsFailed(ValueError):
    """A terminal job's own report shows units that did not complete."""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_log(data, stage):
    text = data.decode("utf-8", errors="replace")
    require(not FATAL.search(text), "ngspice reported an error")
    for pattern in KINDS[stage]:
        found = re.findall(pattern, text, re.MULTILINE)
        require(found, f"missing measurement {pattern}")
        for run in found:
            # findall yields a string for one capture group, a tuple otherwise.
            for value in (run,) if isinstance(run, str) else run:
                require(math.isfinite(float(value)), f"invalid {value}")


def expected_units(batch):
    decks = batch / "decks"
    work = batch.parent
    units = {}
    includes = {}
    with (batch / "units.tsv").open() as stream:
        for tag, stage, corner, timeout, deck in csv.reader(stream, delimiter="\t"):
            if deck not in includes:
                # Each campaign deck closes over itself and the DUT it includes
                # relatively (`.include "vco.spice"`).
                includes[deck] = {}
                for name in (deck, "vco.spice"):
                    source = REPO / "design/netlist/vco.spice" if name == "vco.spice" else HERE / name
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


def check_worker(worker):
    pdk = worker["pdk"]
    require(worker["capture"] == "ok" and pdk["variant"] == PDK["variant"]
            and pdk["stamp_scope"] == "executed"
            and ["open_pdks", PDK["open_pdks"]] in [s.split() for s in pdk["stamp_text"].splitlines()],
            "worker PDK differs from sim/pdk.json or lacks an executed stamp")
    require(worker["simulator"]["version_probe"] == "ok"
            and re.search(rf"\bngspice-{ENGINE}\b", worker["simulator"]["version_banner"]),
            f"worker simulator differs from ngspice-{ENGINE}")


def check_unit(tag, unit, receipt, data):
    require(receipt["id"] == tag and receipt["key"] == unit["key"],
            f"{tag}: deck/DUT or simulator differs")
    require(bool(receipt["job_id"]) and receipt["stdout_sha256"] == sha(data),
            f"{tag}: missing fleet job or changed stdout")
    check_worker(receipt["worker_environment"])
    check_log(data, unit["stage"])


def cached(work, tag, unit):
    directory = work / tag
    receipt = load(directory / "fleet.json")
    check_unit(tag, unit, receipt, (directory / "ngspice.log").read_bytes())
    return receipt


def request_name(request, units):
    keys = [units[d["id"]]["key"] for d in request["decks"]]
    fingerprint = sha(json.dumps([request, keys], sort_keys=True).encode())
    return f"request-{fingerprint}.json"


def compose(batch, units, jobs):
    work = batch.parent
    # Ledger every launched request before regrouping: a unit cached since the
    # launch changes the request names, and an unledgered receipt is then lost.
    for path in sorted(batch.glob("request-*.json")):
        accepted_job(batch, path.name, jobs)
    pending = {}
    for tag, unit in units.items():
        try:
            cached(work, tag, unit)
        except (OSError, ValueError, KeyError, TypeError):
            pending[tag] = unit
    count = len(pending)
    active = []
    # Re-attach an accepted, partially collected request after interruption.
    for name in jobs:
        request = load(batch / name)
        tags = [d["id"] for d in request["decks"]]
        if (all(tag in units for tag in tags) and any(tag in pending for tag in tags)
                and request_name(request, units) == name):
            active.append(name)
            for tag in tags:
                pending.pop(tag, None)
    # Units of one grid travel together in jobs of at most REQUEST_UNITS, in
    # tag order (so a grid's points stay contiguous within a job) rather than
    # one job per corner: the fleet's vCPU budget is spent per job, and on
    # 2026-12-28 a burst of small corner jobs met a 4-6 minute capacity wait
    # per submit.
    ordered = sorted(pending.items())
    for start in range(0, len(ordered), REQUEST_UNITS):
        decks = [{"id": tag, "deck": f"decks/{tag}.spice", "outputs": [],
                  "timeout_s": unit["key"]["timeout_s"]}
                 for tag, unit in ordered[start:start + REQUEST_UNITS]]
        # One thread per unit, as the predecessor records ran under run.sh's
        # OMP pin. Without a pin, oversubscription is the suspected cause of
        # fleet units running far slower than pinned local ones.
        # The thread pin travels inside each deck (run_batch.sh); the request
        # option is omitted: the fleet runner does not apply it
        # (klayout-tools#11552) and klt 0.10.14.dev1524 refuses a request that
        # carries it (batch_runner_feature_unsupported).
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


def job_state(batch, name, job_id):
    """The fleet's status document, asked before an attach that would
    otherwise block on a job still queued for capacity."""
    return json.loads(subprocess.check_output(
        ["klt", "sim", str(batch / name), "--job-status", job_id, "--format", "json"]))


def collect(batch, name, job_id, units):
    request = load(batch / name)
    out = batch / f"attached-{job_id}"
    cmd = ["klt", "sim", str(batch / name), "--attach", job_id, "-o", str(out),
           "--format", "json"]
    try:
        output = subprocess.check_output(cmd)
    except subprocess.CalledProcessError as exc:
        # A job with failed units exits non-zero but still reports every unit.
        if not exc.output:
            raise
        output = exc.output
    report = json.loads(output)
    remote = report["environment"]["remote"]
    require(report["backend"] == "batch"
            and remote["job_id"] == job_id, f"{job_id}: unexpected fleet report")
    worker = remote["worker_environment"]
    check_worker(worker)
    returned = {row["id"]: row for row in report["units"]}
    tags = [d["id"] for d in request["decks"]]
    require(set(tags) == returned.keys() and len(tags) == len(report["units"]),
            f"{job_id}: returned unit IDs differ from request")
    # Keep every successful unit: one failed unit must not discard the rest.
    failed = []
    for tag in tags:
        try:
            collect_unit(batch, out, tag, units[tag], returned[tag], job_id, worker, remote)
        except (OSError, KeyError, TypeError, ValueError) as exc:
            failed.append(f"{tag}: {exc}")
    if failed:
        raise UnitsFailed(f"{job_id}: {len(failed)} of {len(tags)} units failed; first: {failed[0]}")
    require(report["status"] == "pass", f"{job_id}: fleet report status {report['status']}")


def collect_unit(batch, out, tag, unit, row, job_id, worker, remote):
    record = load(out / tag / "unit.json")
    result = record["result"]
    # The attached report's row can carry fields the worker's own
    # unit.json predates (the client adds them). The reverse is not
    # allowed: the worker must have recorded a completion, and every
    # field it recorded must be present in the row and agree.
    require({"id", "status", "exit_code", "deck_sha256"} <= result.keys()
            and all(field in row and row[field] == value for field, value in result.items())
            and result["id"] == tag and result["status"] == "pass"
            and result["exit_code"] == 0
            and result["deck_sha256"] == unit["key"]["deck_sha256"],
            f"{tag}: unsuccessful or mismatched completion record")
    data = (out / tag / "stdout.bin").read_bytes()
    # The receipt digests the bytes received here, so compare them with
    # the worker's (or report's) own digest before that one is replaced.
    digest = result.get("stdout_sha256", row.get("stdout_sha256"))
    require(digest is None or digest == sha(data),
            f"{tag}: stdout differs from the worker's digest")
    receipt = {"id": tag, "job_id": job_id, "source_grid": batch.parent.name, "key": record["key"],
               "worker_environment": worker, "stdout_sha256": sha(data)}
    # A job ID identifies a launch. Only an identity reported for the
    # executing worker can attribute that launch to a machine.
    host = execution_host(worker.get("hostname"), remote.get("hostname"), remote.get("instance_id"))
    if host:
        receipt["execution_host"] = host
    check_unit(tag, unit, receipt, data)
    directory = batch.parent / tag
    directory.mkdir(exist_ok=True)
    tmp = directory / "ngspice.log.tmp"
    tmp.write_bytes(data)
    tmp.replace(directory / "ngspice.log")
    save(directory / "fleet.json", receipt)


def retry(batch, plan, jobs, units):
    """Retire confirmed failed launches so their uncollected units are pending again.

    A job that is not terminal stays. A failed, timed-out or cancelled job is
    retired after salvaging whatever it completed. A `done` job is retired
    only when its own report shows failed units; any other attach error
    propagates and the launch stays on the ledger.
    """
    work = batch.parent
    for name in plan["requests"]:
        job_id = accepted_job(batch, name, jobs)
        if job_id is None:
            continue
        state = job_state(batch, name, job_id)
        if not state.get("terminal"):
            print(f"kept live: {name} ({job_id})")
            continue
        try:
            collect(batch, name, job_id, units)
        except UnitsFailed as exc:
            print(exc)
        except (KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as exc:
            if state.get("state") not in FAILED_STATES:
                raise
            print(f"{job_id}: nothing to salvage ({exc})")
        else:
            continue
        # Move the launch receipt and request aside, or compose would adopt
        # the same job again (an identical request has an identical name).
        launch = batch / Path(name).stem
        if launch.exists():
            launch.rename(batch / f"retired-{job_id}")
        (batch / name).rename(batch / f"retired-{job_id}.request.json")
        del jobs[name]
        save(batch / "accepted.json", jobs)
        print(f"retired: {name} ({job_id})")
    compose(batch, units, jobs)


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
        for tag, unit in units.items():
            cached(batch.parent, tag, unit)
        print(f"verified all {len(units)} expected units")
    elif action == "simulator":
        tag = next(iter(units))
        receipt = cached(batch.parent, tag, units[tag])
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
                elif not job_state(batch, name, job_id).get("terminal"):
                    print(f"pending: {name} ({job_id})")
                else:
                    collect(batch, name, job_id, units)
            else:
                subprocess.run(["klt", "sim", str(batch / name), "--job-status", jobs[name],
                                "--format", "json"], check=True)
    elif action == "retry":
        for name in plan["requests"]:
            require(request_name(load(batch / name), units) == name, f"{name}: recompose inputs")
        retry(batch, plan, jobs, units)
    else:
        raise ValueError(f"unknown operation {action}")


if __name__ == "__main__":
    try:
        main(sys.argv[1], Path(sys.argv[2]))
    except (KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"run_batch: {exc}")
