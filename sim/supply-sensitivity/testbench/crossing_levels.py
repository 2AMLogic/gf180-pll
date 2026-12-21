#!/usr/bin/env python3
"""Extract measured DC node voltages (V) for DR-013 from the named phase logs."""

import argparse
import csv
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from harness.derived import load_module  # noqa: E402

trim_audit = load_module(HERE / "trim_msb_audit.py")
NODES = ("ldt0", "ldt1", "ldt2", trim_audit.PAD_NODE, trim_audit.STRAY_NET)


def log_levels(log: Path) -> dict:
    raw = log.read_bytes()
    text = raw.decode(errors="replace")
    return {"corner_id": log.stem, "log_sha256": hashlib.sha256(raw).hexdigest(),
            **{node: trim_audit.node_dc(text, node) for node in NODES}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path, nargs="+")
    args = parser.parse_args()
    writer = csv.DictWriter(sys.stdout, fieldnames=("corner_id", "log_sha256", *NODES),
                            lineterminator="\n")
    writer.writeheader()
    writer.writerows(log_levels(log) for log in sorted(args.logs))


if __name__ == "__main__":
    main()
