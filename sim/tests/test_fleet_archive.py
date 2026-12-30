"""Archive compatibility at both mismatch campaign entry points."""

import gzip
import hashlib
import io
import json
import shutil
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SIM = Path(__file__).resolve().parents[1]
# Discovery adds sim/tests to the path; running by dotted name does not.
sys.path.insert(0, str(SIM / "tests"))

from _fleet import campaign_modules  # noqa: E402

RID = "20261120-000000-abcdef0"
CONTENTS = [
    ("unit.log", b"measurement = 1\n"),
    ("negative_control.csv", b"stage,corner"),
    ("fleet.json", b'{"jobs": {}, "units": {}}'),
]


def legacy_archive():
    """Build the pre-refactor fixture with this interpreter's gzip and tarfile."""
    raw = io.BytesIO()
    with (
        gzip.GzipFile(filename=f"{RID}.tar", fileobj=raw, mode="wb", mtime=0) as gz,
        tarfile.open(mode="w|", fileobj=gz) as tar,
    ):
        for name, data in CONTENTS:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return raw.getvalue()


class FleetArchive(unittest.TestCase):
    def test_publish_retry_and_restore(self):
        for campaign in ("mc-cp-mismatch", "vco-tuning-range"):
            with self.subTest(campaign), tempfile.TemporaryDirectory() as tmp:
                self.check_campaign(campaign, Path(tmp))

    def check_campaign(self, campaign, repo):
        _, archive = campaign_modules(SIM / campaign / "testbench")
        exp = repo / "sim" / campaign
        work = exp / "work"
        if campaign == "mc-cp-mismatch":
            scratch = work
            use_work = patch.object(archive, "WORK", work)
        else:
            scratch = work / "control"
            use_work = patch.object(archive, "EXP", exp)
        scratch.mkdir(parents=True)
        path = repo / "manifests/artifacts" / f"{campaign}-{RID}.manifest.json"
        path.parent.mkdir(parents=True)

        expected = legacy_archive()
        digest = hashlib.sha256(expected).hexdigest()
        stored = repo / "stored"
        put = [str(repo / "sim/lib/artifact-put.sh"), campaign, RID, f"{RID}.tar.gz"]
        verify = ["klt", "artifact", "verify", str(path)]
        get = ["klt", "artifact", "get", digest, "-o"]

        def store_or_fetch(cmd, *, cwd, check, stdout=None):
            self.assertTrue(check)
            if cmd == put:
                self.assertEqual(Path(cwd).parent, scratch)
                shutil.copyfile(Path(cwd) / cmd[-1], stored)
                path.write_text(json.dumps({"entries": [{"sha256": digest}]}))
            elif cmd == verify:
                self.assertEqual(cwd, repo)
            else:
                self.assertEqual(cwd, repo)
                self.assertEqual(cmd[:-1], get)
                self.assertIsNone(stdout)
                shutil.copyfile(stored, cmd[-1])
                return
            self.assertIs(stdout, sys.stderr)

        with (
            use_work,
            patch.object(archive, "REPO", repo),
            patch.object(archive, "members", return_value=CONTENTS) as members,
            patch("subprocess.run", side_effect=store_or_fetch) as broker,
        ):
            index = json.loads(dict(CONTENTS)["fleet.json"])
            self.assertEqual(archive.publish(exp, "control", RID), index)
            self.assertEqual(stored.read_bytes(), expected)
            self.assertEqual(archive.publish(exp, "control", RID), index)
            members.return_value = list(reversed(CONTENTS))
            with self.assertRaisesRegex(ValueError, "different evidence"):
                archive.publish(exp, "control", RID)
            self.assertEqual(
                [c.args[0] for c in broker.call_args_list], [put, verify, verify]
            )

            dest = repo / "restored"
            archive.restore(RID, dest)
            self.assertEqual(
                {p.name: p.read_bytes() for p in dest.iterdir()}, dict(CONTENTS)
            )
            with self.assertRaisesRegex(ValueError, "empty directory"):
                archive.restore(RID, dest)
            stored.write_bytes(b"unrelated archive")
            with self.assertRaisesRegex(ValueError, "checksum"):
                archive.restore(RID, repo / "corrupt")
            self.assertEqual(list((repo / "corrupt").iterdir()), [])
