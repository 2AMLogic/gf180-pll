"""Request identity, launch recovery and receipt checks for both fleet collectors.

The mc-cp-mismatch and vco-tuning-range collectors bind each request to its
ordered unit keys. On restart, the accepted job ledger takes precedence over
klt's launch receipt. Either record prevents a duplicate submission.

The collectors supply the PDK and ngspice pins for worker validation.
This module is loaded by path and uses only the standard library.
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_text())


def save(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, sort_keys=True, indent=1) + "\n")
    tmp.replace(path)


def request_name(request, units):
    keys = [units[d["id"]]["key"] for d in request["decks"]]
    fingerprint = sha(json.dumps([request, keys], sort_keys=True).encode())
    return f"request-{fingerprint}.json"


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


def check_worker(worker, pdk, engine):
    """Refuse a worker whose executed PDK stamp or simulator is not the pinned one."""
    stamp = worker["pdk"]
    require(worker["capture"] == "ok" and stamp["variant"] == pdk["variant"]
            and stamp["stamp_scope"] == "executed"
            and ["open_pdks", pdk["open_pdks"]] in [s.split() for s in stamp["stamp_text"].splitlines()],
            "worker PDK differs from sim/pdk.json or lacks an executed stamp")
    require(worker["simulator"]["version_probe"] == "ok"
            and re.search(rf"\bngspice-{engine}\b", worker["simulator"]["version_banner"]),
            f"worker simulator differs from ngspice-{engine}")


def check_result(tag, result, row, deck_sha256, *, expected_status):
    """The worker must record the completion. Attach may add fields, but
    every worker field must agree, including the engine's exit status."""
    require(isinstance(result, dict)
            and {"id", "status", "exit_code", "deck_sha256"} <= result.keys()
            and all(field in row and row[field] == value for field, value in result.items())
            and result["id"] == tag and result["deck_sha256"] == deck_sha256
            and type(result["exit_code"]) is int and type(row["exit_code"]) is int
            and result["status"] == expected_status
            and expected_status == ("pass" if result["exit_code"] == 0 else "error"),
            f"{tag}: unsuccessful or mismatched completion record")


def check_stream(tag, row, name, data):
    """After check_result, the attached row includes any worker digest."""
    digest = row.get(f"{name}_sha256")
    require(digest is None or digest == sha(data),
            f"{tag}: {name} differs from the worker's digest")


def check_completion(tag, result, row, deck_sha256, stdout):
    """Return a passing unit's stdout, read only after validating its completion."""
    check_result(tag, result, row, deck_sha256, expected_status="pass")
    data = stdout()
    check_stream(tag, row, "stdout", data)
    return data
