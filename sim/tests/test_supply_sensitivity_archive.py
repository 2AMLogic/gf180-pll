"""Check which worker's deck and log the supply-sensitivity reporter publishes."""

import subprocess
import tempfile
import unittest
from pathlib import Path

SIM = Path(__file__).resolve().parents[1]


class SteadyArchiveTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.exp = root / "sim" / "supply-sensitivity"
        self.work = self.exp / "work"
        self.work.mkdir(parents=True)
        self.tb = self.exp / "testbench"
        self.tb.symlink_to(SIM / "supply-sensitivity" / "testbench")
        for path in ("lib", "lock-detector", "pdk.json"):
            (root / "sim" / path).symlink_to(SIM / path)
        for dut in ("dut_lock.sp", "dut_dyn.sp"):
            (self.work / dut).write_text("* archive test\n")

        stub = root / "ngspice.sh"
        stub.write_text(
            """ngspice() {
  if [ "$1" = -v ]; then echo ngspice-stand-in; return; fi
  cat > ngspice.log <<EOF
$(basename "$PWD")
Total analysis time
fout = $FOUT
nmeas = 8
lock_lvl = 3.3
phi_b = 0
ferr = 0
i_core = 0
i_vco = 0
i_div = 0
EOF
}
"""
        )
        self.env = {"BASH_ENV": str(stub), "HOME": str(root)}
        self.expected = {}

    def worker(self, series, voltage, tstop, tmax, tag):
        fout, fref = ("50e6", "6.25e6") if series == "050" else ("100e6", "12.5e6")
        summary = self.work / f"s{series}_typical_-40_{voltage}.csv"
        subprocess.run(
            [
                self.tb / "run.sh",
                "--one-lock",
                "typical",
                "-40",
                voltage,
                "2",
                "1.5",
                fout,
                fref,
                summary,
            ],
            env=dict(self.env, SIM_TSTOP=tstop, SIM_TMAX=tmax, FOUT=fout),
            check=True,
        )
        self.assertEqual(summary.read_text().strip().split(",")[26:28], [tstop, tmax])
        rundir = self.work / tag
        self.expected[f"f{series}_typical_-40c_{voltage}v"] = (
            (rundir / "deck.sp").read_text(),
            (rundir / "ngspice.log").read_text(),
        )
        return summary

    def check_report(self):
        proc = subprocess.run(
            [self.tb / "report.sh", self.work, self.exp, self.tb],
            cwd=SIM,
            env=self.env,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        (archive,) = (self.exp / "corners").iterdir()
        for name, (deck, log) in self.expected.items():
            with self.subTest(archive=name):
                self.assertEqual(
                    (archive / f"{name}.log").read_text(),
                    f"==== generated deck ({name}) ====\n{deck}\n==== ngspice output ====\n{log}",
                )

    def test_timestep_override_beside_baseline(self):
        for series in ("100", "050"):
            self.worker(
                series, "2.97", "12.0u", "100p", f"f{series}_typical_Tm40_V2p97"
            )
            base = f"f{series}_typical_Tm40_V3p63"
            self.worker(series, "3.63", "12.0u", "100p", base)
            self.worker(series, "3.63", "12.0u", "400p", base + "_M400p")
        self.check_report()

    def test_long_transient_and_return_to_base_ceiling_with_forced_trim(self):
        self.env["SIM_WINTRIM"] = "8"
        self.worker("100", "2.97", "12.0u", "100p", "f100_typical_Tm40_V2p97_W8")
        base = "f100_typical_Tm40_V3p63"
        self.worker("100", "3.63", "12.0u", "400p", base + "_M400p_W8")
        self.worker("100x", "3.63", "36.8u", "400p", base + "_X36p8u_M400p_W8")
        self.worker("100m", "3.63", "36.8u", "100p", base + "_X36p8u_W8")
        self.check_report()

    def test_older_rows_without_timing_fields(self):
        for voltage, width in (("2.97", 26), ("3.63", 27)):
            tag = "f100_typical_Tm40_V" + voltage.replace(".", "p")
            summary = self.worker("100", voltage, "12.0u", "100p", tag)
            fields = summary.read_text().strip().split(",")
            summary.write_text(",".join(fields[:width]) + "\n")
        self.check_report()
