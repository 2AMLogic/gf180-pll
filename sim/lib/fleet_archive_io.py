"""Publish and restore the ordered evidence files for a fleet record."""

import gzip
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from fleet_receipt import require, sha


def publish(members, *, repo, bench, rid, manifest, scratch_dir):
    """Return the receipt index after verifying the archive with the broker."""
    with tempfile.TemporaryDirectory(dir=scratch_dir) as scratch:
        # The archive basename enters the gzip header. Keep it and the member
        # metadata stable so a retry can reuse the manifest for this record.
        archive = Path(scratch) / f"{rid}.tar.gz"
        with (
            archive.open("wb") as raw,
            gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz,
            tarfile.open(mode="w|", fileobj=gz) as tar,
        ):
            for name, data in members:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        if manifest.exists():
            entries = json.loads(manifest.read_text())["entries"]
            require(
                [entry["sha256"] for entry in entries] == [sha(archive.read_bytes())],
                f"{rid}: existing manifest describes different evidence",
            )
        else:
            subprocess.run(
                [str(repo / "sim/lib/artifact-put.sh"), bench, rid, archive.name],
                cwd=scratch,
                check=True,
                stdout=sys.stderr,
            )
        subprocess.run(
            ["klt", "artifact", "verify", str(manifest)],
            cwd=repo,
            check=True,
            stdout=sys.stderr,
        )
        with tarfile.open(archive) as tar:
            return json.load(tar.extractfile("fleet.json"))


def restore(directory, *, repo, manifest):
    """Restore regular evidence files into an empty directory after verification."""
    (entry,) = json.loads(manifest.read_text())["entries"]
    directory.mkdir(exist_ok=True, parents=True)
    require(
        not any(directory.iterdir()), f"restore needs an empty directory: {directory}"
    )
    with tempfile.TemporaryDirectory() as scratch:
        archive = Path(scratch) / "evidence.tar.gz"
        subprocess.run(
            ["klt", "artifact", "get", entry["sha256"], "-o", str(archive)],
            cwd=repo,
            check=True,
        )
        require(
            sha(archive.read_bytes()) == entry["sha256"],
            "downloaded archive checksum differs",
        )
        with tarfile.open(archive) as tar:
            for member in tar:
                require(
                    member.isfile()
                    and re.fullmatch(r"[\w.-]+\.(csv|log|json)", member.name),
                    f"invalid evidence file {member.name}",
                )
                with (directory / member.name).open("xb") as dest:
                    shutil.copyfileobj(tar.extractfile(member), dest)
