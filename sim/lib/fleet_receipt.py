"""The worker and completion rules shared by the fleet collectors (#1240).

`sim/mc-cp-mismatch/testbench/fleet_batch.py` and
`sim/vco-tuning-range/testbench/fleet_batch.py` each compose, submit, attach
and cache klt deck-list units for their campaign. What makes an executing
worker's environment acceptable, and what makes one unit's completion record
acceptable, is the same rule in both, so it is written once here. The
collectors pass their pins in -- the PDK description read from `sim/pdk.json`
and the ngspice version -- rather than this module reading them, so the rule
does not depend on where it is loaded from.

This module is loaded by path (its directory is not a package) and imports
nothing beyond the standard library.
"""

import hashlib
import re


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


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
