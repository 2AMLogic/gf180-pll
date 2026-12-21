#!/usr/bin/env python3
"""One producing fleet job per point, with the PDK each executed under (#828).

    python3 job_provenance.py <record-id> [--write]

For every batch job the harness collected while minting ``<record-id>`` (the
``.batch-<job-id>/outputs/`` directories under the record's ``work/``
directory, which the submitting host alone holds), read the job's own
``ngspice.env`` -- executing simulator, simulator-init checksum, resolved
``open_pdks`` stamp and image build time -- and match its ``ngspice.log`` by
SHA-256 against the log committed under ``corners/<record-id>/``. The result is
``corners/<record-id>/executing-job-provenance.csv``.

The record's **Environment provenance** states the PDK of the run; this states
it for every producing worker, which is what the re-qualification's
confirm-before-spend rule is about: a stamp verified on one probe job is
evidence about that job, and this table is evidence about all of them.

The job id is also what a reader needs to retrieve the job's ``ngspice.env``
from the batch archive.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent

COLUMNS = ("corner_id", "job_id", "committed_log_sha256", "job_log_sha256", "log_match",
           "executing_simulator", "simulator_init_sha256", "open_pdks", "image_built_at", "host")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _env(outputs: Path) -> dict:
    text = (outputs / "ngspice.env").read_text(errors="replace")
    simulator = re.search(r"^\*\* (ngspice-\S+) :", text, flags=re.MULTILINE)
    init = re.search(r"^== spiceinit\n(\S+)", text, flags=re.MULTILINE)
    pdk = re.search(r"^== pdk_variant_dir \S+\n(open_pdks \S+)", text, flags=re.MULTILINE)
    built = re.search(r'"built_at":\s*"([^"]+)"', text)
    host = (outputs / "ngspice.host")
    return {
        "executing_simulator": simulator.group(1) if simulator else "",
        "simulator_init_sha256": init.group(1) if init else "",
        "open_pdks": pdk.group(1).split()[-1] if pdk else "",
        "image_built_at": built.group(1) if built else "",
        "host": host.read_text().strip() if host.is_file() else "",
    }


def collect(record_id: str) -> list[dict]:
    work = EXP / "work" / record_id
    corners = EXP / "corners" / record_id
    rows = []
    for outputs in sorted(work.glob(".batch-*/outputs")):
        job_id = outputs.parent.name[len(".batch-"):]
        # the job id is <prefix>-<deck stem>-<8 hex>; the DUT upload lands in
        # the same outputs directory, so the deck is named by the job, not globbed.
        stem = job_id[len("gf180-pll-sim-"):].rsplit("-", 1)[0]
        log = outputs / "ngspice.log"
        if not stem or not (outputs / f"{stem}.spice").is_file() or not log.is_file():
            continue
        committed = corners / f"{stem}.log"
        job_sha = _sha256(log)
        committed_sha = _sha256(committed) if committed.is_file() else ""
        rows.append({"corner_id": stem, "job_id": job_id,
                     "committed_log_sha256": committed_sha, "job_log_sha256": job_sha,
                     "log_match": "yes" if committed_sha == job_sha else "no",
                     **_env(outputs)})
    return rows


def write(record_id: str, rows: list[dict]) -> Path:
    out = EXP / "corners" / record_id / "executing-job-provenance.csv"
    if out.exists():
        raise SystemExit(f"{out} already exists; evidence is append-only")
    with out.open("w", newline="") as handle:
        handle.write(f"# record_id: {record_id}\n")
        handle.write("# one producing fleet job per point: the job's own ngspice.env (executing\n")
        handle.write("#   simulator, simulator-init sha256, resolved open_pdks stamp, image build\n")
        handle.write("#   time) and the SHA-256 of its ngspice.log, matched against the log committed\n")
        handle.write("#   beside this file. job_provenance.py in sim/supply-sensitivity/testbench/ writes it.\n")
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("record_id")
    parser.add_argument("--write", action="store_true", help="write corners/<record-id>/executing-job-provenance.csv")
    args = parser.parse_args()
    rows = collect(args.record_id)
    stamps = sorted({row["open_pdks"] for row in rows})
    print(f"{args.record_id}: {len(rows)} job(s); open_pdks {stamps}; "
          f"simulators {sorted({r['executing_simulator'] for r in rows})}; "
          f"log matches {sum(r['log_match'] == 'yes' for r in rows)}/{len(rows)}")
    if args.write:
        if not rows:
            print("no collected jobs: nothing to write", file=sys.stderr)
            return 1
        print(f"wrote {write(args.record_id, rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
