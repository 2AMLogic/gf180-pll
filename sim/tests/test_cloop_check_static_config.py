#!/usr/bin/env python3
"""The fixed-band check_config.sh body, now that it lives in one place (#1123).

``sim/reference-spur/testbench/check_config.sh`` and
``sim/reference-phase-transfer/testbench/check_config.sh`` used to carry the
same 43-line executable body, byte-for-byte but for the campaign name in the
banner and the stimulus deck the DUT instance line is read from. Both also
repeated what ``cloop_check_band_top_config`` already owned for the
per-point-band campaigns (#881): the N lookup, the window-trim default, the
instance-line section and the PASS/FAIL footer. That duplication was already
paid for once -- when the lock detector's window trim landed (``bfde9893``),
each check_config.sh took its own six-line edit -- and the consolidation is
the fix: the body is ``cloop_check_static_config`` in
``sim/lib/pll_top_dut.sh``, the single owner of what pll_top's static bits
mean, and each campaign's check_config.sh is one call into it.

What this pins, with no PDK, no ngspice and no network:

* the check PASSES on both campaigns' committed manifests and decks, with its
  sections in the order the two scripts always printed them;
* ``<band>`` and ``<trim>`` are arguments the check uses, not decoration: the
  defaults are the 150 MHz operating point, and any other code fails against
  a manifest configured for it;
* the check can FAIL -- a scratch manifest with one window-trim bit flipped,
  and a scratch deck with two instance-line nets swapped, each exit 1 with
  the failing field on stdout and the FAIL verdict on stderr. A configuration
  check that cannot report a failure is decoration;
* each check_config.sh IS that one call. Run the documented way (``./path``),
  it prints exactly what calling the library directly prints and exits with
  the same status, on the passing and on the failing path alike. That
  equivalence -- byte-identical stdout, stderr and exit status -- is the bar
  the consolidation was held to, made permanent here.

Reads committed JSON and SPICE text only; every mutation is applied to a
scratch copy under a temporary directory.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parents[1]
LIBRARY = SIM_DIR / "lib" / "pll_top_dut.sh"

#: The two fixed-band campaigns: the stimulus deck their DUT instance line is
#: read from, and the VCO band / Icp-trim codes each runs at (f_ref = 25 MHz,
#: N = 6, f_out = 150 MHz: the operating point sim/reference-phase-transfer
#: reuses from sim/reference-spur).
FIXED_BAND = {
    "reference-spur": ("tb_ref_spur.sp", "6", "0"),
    "reference-phase-transfer": ("tb_ref_phase_transfer.sp", "6", "0"),
}

#: The per-point-band campaigns, whose check_config.sh must stay on
#: ``cloop_check_band_top_config`` rather than grow a body of their own again.
BAND_TOP = ("period-jitter-band-top", "reference-spur-band-top")

PASS_LINE = (
    "PASS -- tb.json's configuration bits are sim/lib/pll_top_dut.sh's own encoding"
)
FAIL_LINE = "FAIL -- fix tb.json (or the deck) to match sim/lib/pll_top_dut.sh"

#: The section headers of a passing fixed-band check, top to bottom. Every
#: other line is an indented per-field ``ok``.
PASSING_SECTIONS = [
    "{campaign} config check -- N=6, band=6, Icp trim code=0",
    "divider (cloop_divider_params 6):",
    "VCO band (cloop_band_params 6):",
    "Icp trim (cloop_trim_params 0):",
    "window trim (cloop_window_trim_params 8):",
    "DUT instance line (cloop_instance xdut):",
    PASS_LINE,
]

#: The nets on the committed xdut instance line, and the same line with two
#: positional nets exchanged: a deck that still simulates, at the wrong wiring.
WIRED = " ibp icp clk divout fb lock "
SWAPPED = " ibp icp fb divout clk lock "


def run_static_check(tb: Path, deck: Path, *codes: str) -> subprocess.CompletedProcess:
    """What a check_config.sh sees from ``cloop_check_static_config``.

    (stdout, stderr, exit status). The library sets ``set -e``, so the
    function's return status is bash's exit status -- the same route a
    one-call check_config.sh takes.
    """
    args = " ".join(f'"{p}"' for p in (tb, deck, *codes))
    return subprocess.run(
        ["bash", "-c", f'. "{LIBRARY}" && cloop_check_static_config {args}'],
        capture_output=True,
        text=True,
    )


def run_wrapper(testbench: Path) -> subprocess.CompletedProcess:
    """One campaign's check_config.sh, invoked the way its own header says."""
    return subprocess.run(
        [str(testbench / "check_config.sh")], capture_output=True, text=True
    )


def scratch_campaign(root: Path, campaign: str) -> Path:
    """A scratch tree holding one campaign's ``testbench/`` and the library.

    Returns the testbench directory. The directory keeps the campaign's name
    because the check reads the banner's campaign name off it.
    """
    testbench = root / "sim" / campaign / "testbench"
    testbench.mkdir(parents=True)
    for name in ("tb.json", FIXED_BAND[campaign][0], "check_config.sh"):
        shutil.copy2(SIM_DIR / campaign / "testbench" / name, testbench / name)
    lib = root / "sim" / "lib"
    lib.mkdir(parents=True, exist_ok=True)
    shutil.copy2(LIBRARY, lib / "pll_top_dut.sh")
    return testbench


def flip_window_trim_msb(tb: Path) -> None:
    """ldt3_code 1 -> 0 on a scratch manifest: centre code 8 becomes code 0."""
    manifest = json.loads(tb.read_text())
    if manifest["params"]["ldt3_code"] != "1":
        raise AssertionError(f"{tb}: expected the committed ldt3_code of 1")
    manifest["params"]["ldt3_code"] = "0"
    tb.write_text(json.dumps(manifest, indent=2) + "\n")


def swap_instance_line_nets(deck: Path) -> None:
    text = deck.read_text()
    if text.count(WIRED) != 1:
        raise AssertionError(f"{deck}: expected exactly one xdut instance line")
    deck.write_text(text.replace(WIRED, SWAPPED))


class PassesOnTheCommittedManifests(unittest.TestCase):
    def test_each_fixed_band_campaign_passes(self):
        for campaign, (deck, band, trim) in FIXED_BAND.items():
            with self.subTest(campaign=campaign):
                testbench = SIM_DIR / campaign / "testbench"
                proc = run_static_check(
                    testbench / "tb.json", testbench / deck, band, trim
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stderr, "")
                self.assertNotIn("FAIL", proc.stdout)

    def test_sections_keep_their_order_and_wording(self):
        # The sequence both scripts printed before consolidation, so a record
        # that quotes this check's output reads the same before and after.
        for campaign, (deck, band, trim) in FIXED_BAND.items():
            with self.subTest(campaign=campaign):
                testbench = SIM_DIR / campaign / "testbench"
                proc = run_static_check(
                    testbench / "tb.json", testbench / deck, band, trim
                )
                headers = [
                    line for line in proc.stdout.splitlines() if not line.startswith(" ")
                ]
                self.assertEqual(
                    headers,
                    [section.format(campaign=campaign) for section in PASSING_SECTIONS],
                )
                # Every other line is an indented per-field verdict: one per
                # static bit the check covers (6 SEL + 6 P + 3 B + 2 CPB +
                # 4 LDT), plus the instance line's.
                fields = [
                    line for line in proc.stdout.splitlines() if line.startswith("  ")
                ]
                self.assertEqual(len(fields), 22, proc.stdout)
                self.assertEqual(fields[-1], "  ok   36-port instance line matches")

    def test_band_and_trim_default_to_the_150mhz_operating_point(self):
        # A wrapper may pass only the manifest and the deck. The defaults must
        # then be what the 150 MHz campaigns run at, or such a wrapper would
        # quietly check its manifest against some other band.
        for campaign, (deck, band, trim) in FIXED_BAND.items():
            with self.subTest(campaign=campaign):
                testbench = SIM_DIR / campaign / "testbench"
                explicit = run_static_check(
                    testbench / "tb.json", testbench / deck, band, trim
                )
                defaulted = run_static_check(testbench / "tb.json", testbench / deck)
                self.assertEqual(defaulted.returncode, 0, defaulted.stderr)
                self.assertEqual(defaulted.stdout, explicit.stdout)
                self.assertEqual(defaulted.stderr, explicit.stderr)

    def test_the_band_and_trim_arguments_are_checked_not_assumed(self):
        # Against a manifest configured for band 6 / trim 0, asking for any
        # other code must fail on exactly that code's own bits.
        testbench = SIM_DIR / "reference-spur" / "testbench"
        tb, deck = testbench / "tb.json", testbench / "tb_ref_spur.sp"

        proc = run_static_check(tb, deck, "7", "0")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertEqual(
            [line for line in proc.stdout.splitlines() if "FAIL" in line],
            ["  FAIL %-12s tb.json=0  pll_top_dut.sh=1" % "b0_code"],
        )
        self.assertEqual(proc.stderr, FAIL_LINE + "\n")

        proc = run_static_check(tb, deck, "6", "1")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertEqual(
            [line for line in proc.stdout.splitlines() if "FAIL" in line],
            ["  FAIL %-12s tb.json=0  pll_top_dut.sh=1" % "cpb0_code"],
        )
        self.assertEqual(proc.stderr, FAIL_LINE + "\n")


class FailsOnAScratchMutation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_a_flipped_window_trim_bit_exits_1(self):
        for campaign, (deck, band, trim) in FIXED_BAND.items():
            with self.subTest(campaign=campaign):
                testbench = scratch_campaign(self.root / campaign, campaign)
                flip_window_trim_msb(testbench / "tb.json")
                proc = run_static_check(
                    testbench / "tb.json", testbench / deck, band, trim
                )
                self.assertEqual(proc.returncode, 1, proc.stdout)
                self.assertEqual(
                    [line for line in proc.stdout.splitlines() if "FAIL" in line],
                    ["  FAIL %-12s tb.json=0  pll_top_dut.sh=1" % "ldt3_code"],
                )
                self.assertNotIn(PASS_LINE, proc.stdout)
                # The verdict goes to stderr; the per-field detail to stdout.
                self.assertEqual(proc.stderr, FAIL_LINE + "\n")

    def test_a_swapped_instance_line_pair_exits_1(self):
        for campaign, (deck, band, trim) in FIXED_BAND.items():
            with self.subTest(campaign=campaign):
                testbench = scratch_campaign(self.root / campaign, campaign)
                swap_instance_line_nets(testbench / deck)
                proc = run_static_check(
                    testbench / "tb.json", testbench / deck, band, trim
                )
                self.assertEqual(proc.returncode, 1, proc.stdout)
                self.assertEqual(
                    [line for line in proc.stdout.splitlines() if "FAIL" in line],
                    ["  FAIL instance line does not match cloop_instance's output"],
                )
                # The report shows both lines, so the swapped pair is readable.
                deck_line = next(
                    line for line in proc.stdout.splitlines() if line.startswith("    deck:")
                )
                helper_line = next(
                    line
                    for line in proc.stdout.splitlines()
                    if line.startswith("    helper:")
                )
                self.assertIn(SWAPPED.strip(), " ".join(deck_line.split()))
                self.assertIn(WIRED.strip(), " ".join(helper_line.split()))
                self.assertNotIn(PASS_LINE, proc.stdout)
                self.assertEqual(proc.stderr, FAIL_LINE + "\n")


class CheckConfigShIsExactlyThatCall(unittest.TestCase):
    """A check_config.sh adds nothing to the library call it wraps."""

    def test_no_wrapper_calls_the_per_field_helpers_itself(self):
        # The body moved into the library so a change to the encoding is made
        # once. A wrapper that reaches for the per-field helpers is that body
        # growing back, one campaign at a time.
        for campaign in (*FIXED_BAND, *BAND_TOP):
            with self.subTest(campaign=campaign):
                text = (SIM_DIR / campaign / "testbench" / "check_config.sh").read_text()
                commands = [
                    line
                    for line in text.splitlines()
                    if line and not line.startswith("#")
                ]
                calls = [line for line in commands if line.startswith("cloop_")]
                self.assertEqual(len(calls), 1, commands)
                self.assertRegex(calls[0], r"^cloop_check_(static|band_top)_config ")

    def test_on_the_passing_path_each_wrapper_is_the_library_call(self):
        for campaign, (deck, band, trim) in FIXED_BAND.items():
            with self.subTest(campaign=campaign):
                testbench = SIM_DIR / campaign / "testbench"
                via_wrapper = run_wrapper(testbench)
                direct = run_static_check(
                    testbench / "tb.json", testbench / deck, band, trim
                )
                self.assertEqual(via_wrapper.returncode, 0, via_wrapper.stderr)
                self.assertEqual(via_wrapper.stdout, direct.stdout)
                self.assertEqual(via_wrapper.stderr, direct.stderr)

    def test_on_the_failing_path_each_wrapper_is_the_library_call(self):
        # ``set -e`` is what carries the function's return status out of the
        # one-call wrapper; this is the path that would drop it.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for campaign, (deck, band, trim) in FIXED_BAND.items():
            with self.subTest(campaign=campaign):
                testbench = scratch_campaign(Path(tmp.name) / campaign, campaign)
                flip_window_trim_msb(testbench / "tb.json")
                via_wrapper = run_wrapper(testbench)
                direct = run_static_check(
                    testbench / "tb.json", testbench / deck, band, trim
                )
                self.assertEqual(via_wrapper.returncode, 1, via_wrapper.stdout)
                self.assertEqual(via_wrapper.stdout, direct.stdout)
                self.assertEqual(via_wrapper.stderr, direct.stderr)
                self.assertEqual(via_wrapper.stderr, FAIL_LINE + "\n")


if __name__ == "__main__":
    unittest.main()
