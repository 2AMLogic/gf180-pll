#!/usr/bin/env python3
"""One producing fleet job per point, with the PDK each executed under (#828).

    python3 job_provenance.py <record-id> [--job-work-dir DIR ...] [--write]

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
from the batch archive. For adopted logs, pass the producing attempts' work
directories with ``--job-work-dir``. A log without uniquely matching job
evidence makes the report incomplete and prevents writing the record's table.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import os
import re
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

HERE = Path(__file__).resolve().parent
EXP = HERE.parent

COLUMNS = ("corner_id", "job_id", "committed_log_sha256", "job_log_sha256", "log_match",
           "executing_simulator", "simulator_init_sha256", "open_pdks", "image_built_at", "host")
ENV_FIELDS = ("executing_simulator", "simulator_init_sha256", "open_pdks", "image_built_at")
JOB_NAME = re.compile(r"\.batch-(gf180-pll-sim-(.+)-[0-9a-f]{8})")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _env(outputs: Path) -> dict:
    path = outputs / "ngspice.env"
    text = path.read_text(errors="replace") if path.is_file() else ""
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


def collect(record_id: str, job_work_dirs: tuple[Path, ...] = ()) -> list[dict]:
    corners = EXP / "corners" / record_id
    logs = {path.stem: path for path in sorted(corners.glob("*.log")) if path.is_file()}
    jobs: dict[str, dict[str, list[tuple[str, Path]]]] = {}
    for work in (EXP / "work" / record_id, *job_work_dirs):
        # The harness isolates decks with raw waveform outputs in <corner-id>.d/.
        for outputs in sorted((*work.glob(".batch-*/outputs"), *work.glob("*.d/.batch-*/outputs"))):
            match = JOB_NAME.fullmatch(outputs.parent.name)
            log = outputs / "ngspice.log"
            if not match or not log.is_file():
                continue
            job_id, stem = match.groups()
            if stem in logs:
                jobs.setdefault(stem, {}).setdefault(_sha256(log), []).append((job_id, outputs))

    rows = []
    for stem, committed in logs.items():
        committed_sha = _sha256(committed)
        candidates = jobs.get(stem, {})
        matches = dict(candidates.get(committed_sha, []))
        row = dict.fromkeys(COLUMNS, "")
        row.update(corner_id=stem, committed_log_sha256=committed_sha, log_match="no")
        if len(matches) == 1:
            job_id, outputs = next(iter(matches.items()))
            row.update(job_id=job_id, job_log_sha256=committed_sha, log_match="yes", **_env(outputs))
            row["problem"] = "" if all(row[key] for key in ENV_FIELDS) else "missing worker environment"
        elif matches:
            row["problem"] = f"multiple matching jobs ({', '.join(sorted(matches))})"
        else:
            row["problem"] = "no matching job log" if candidates else "no collected job log"
        rows.append(row)
    return rows


def write(record_id: str, rows: list[dict]) -> Path:
    out = EXP / "corners" / record_id / "executing-job-provenance.csv"
    with NamedTemporaryFile(mode="w", newline="", dir=out.parent) as handle:
        handle.write(f"# record_id: {record_id}\n")
        handle.write("# one producing fleet job per point: the job's own ngspice.env (executing\n")
        handle.write("#   simulator, simulator-init sha256, resolved open_pdks stamp, image build\n")
        handle.write("#   time) and the SHA-256 of its ngspice.log, matched against the log committed\n")
        handle.write("#   beside this file. job_provenance.py in sim/supply-sensitivity/testbench/ writes it.\n")
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
        handle.flush()
        try:
            os.link(handle.name, out)
        except FileExistsError:
            raise SystemExit(f"{out} already exists; evidence is append-only") from None
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("record_id")
    parser.add_argument("--job-work-dir", type=Path, action="append", default=[],
                        help="also search this attempt's .batch-*/outputs for evidence of adopted logs")
    parser.add_argument("--write", action="store_true", help="write corners/<record-id>/executing-job-provenance.csv")
    args = parser.parse_args()
    rows = collect(args.record_id, tuple(args.job_work_dir))
    complete = [row for row in rows if not row["problem"]]
    stamps = sorted({row["open_pdks"] for row in complete})
    print(f"{args.record_id}: {len(complete)}/{len(rows)} phase log(s) with complete job evidence; "
          f"open_pdks {stamps}; simulators {sorted({r['executing_simulator'] for r in complete})}; "
          f"log matches {sum(r['log_match'] == 'yes' for r in rows)}/{len(rows)}")
    if not rows:
        print("incomplete provenance: no committed phase logs", file=sys.stderr)
        return 1
    if len(complete) != len(rows):
        for row in rows:
            if row["problem"]:
                print(f"incomplete provenance: {row['corner_id']}: {row['problem']}", file=sys.stderr)
        return 1
    if args.write:
        print(f"wrote {write(args.record_id, rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
