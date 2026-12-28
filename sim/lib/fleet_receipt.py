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


def check_completion(tag, result, row, deck_sha256, stdout):
    """Accept one unit's completion record; return the stdout bytes it covers.

    `result` is what the worker recorded in its unit.json and `row` the
    attached report's entry for the same unit. The row can carry fields the
    worker's record predates (the client adds them). The reverse is not
    allowed: the worker must have recorded a completion, and every field it
    recorded must be present in the row and agree. `deck_sha256` is the digest
    of the deck composed for `tag`. `stdout` yields the captured output, read
    only once the record is accepted; when the worker or the report carries a
    digest of it, the bytes must match.
    """
    require({"id", "status", "exit_code", "deck_sha256"} <= result.keys()
            and all(field in row and row[field] == value for field, value in result.items())
            and result["id"] == tag and result["status"] == "pass"
            and result["exit_code"] == 0
            and result["deck_sha256"] == deck_sha256,
            f"{tag}: unsuccessful or mismatched completion record")
    data = stdout()
    digest = result.get("stdout_sha256", row.get("stdout_sha256"))
    require(digest is None or digest == sha(data),
            f"{tag}: stdout differs from the worker's digest")
    return data
