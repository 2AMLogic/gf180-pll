"""`sim/output-range/divergence-probe` (#1176): compositions, edits, and the claims its README makes.

Rot this catches without a simulator run:

- a README table drifting from the committed logs it is read from,
- one of the identity classes the README's attribution rests on breaking,
  because a log was edited, dropped or renamed,
- a deck composition or a DUT edit silently changing shape, so that a hybrid
  cell's recorded checksum no longer re-derives from the committed sources,
- a re-pin of `sim/pdk.json` making the committed logs unreadable (#1184).

Runs in the harness unit-test suite: no PDK, no ngspice, no network.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path

from _fixtures import fake_pdk

SIM_DIR = Path(__file__).resolve().parents[1]
PROBE_DIR = SIM_DIR / "output-range" / "divergence-probe"

sys.path.insert(0, str(SIM_DIR))
from harness.report import read_snapshot_source


def _load(name):
    spec = importlib.util.spec_from_file_location(name, PROBE_DIR / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


probe = _load("probe")

GRID = "harness_47p1_f6eeac7d_wnflag"
BASELINE_INPUTS = "august_47p1_c6d73a35_hsa"

#: every committed cell and the `vctrl_final` its log prints. The README
#: quotes these; a log that stops printing one is a changed claim.
VCTRL_FINAL = {
    "august_42_c6d73a35_hsa": "1.467650e+00",
    "august_47p1_c6d73a35_hsa": "1.36154e+00",
    "august_47p1_f6eeac7d_wnflag": "1.36154e+00",
    "august_47p1_f6eeac7d_wnflag_c2m4m5": "1.36154e+00",
    "augusthf_47p1_f6eeac7d_wnflag": "1.36154e+00",
    "augusthf_47p1_f6eeac7d_wnflag_danglinglast": "1.65667e+00",
    "augusthf_47p1_f6eeac7d_wnflag_danglingtrim": "1.65667e+00",
    "harness_42_f6eeac7d_wnflag": "1.670778e+00",
    "harness_47p1_c6d73a35_wnflag": "1.65666e+00",
    "harness_47p1_f6eeac7d_hsa": "1.65666e+00",
    "harness_47p1_f6eeac7d_wnflag": "1.65666e+00",
    "harness_47p1_f6eeac7d_wnflag_batch": "1.65666e+00",
    "harness_47p1_f6eeac7d_wnflag_c2m2m3": "1.65666e+00",
    "harness_47p1_f6eeac7d_wnflag_dwaugust": "1.65667e+00",
    "harness_47p1_f6eeac7d_wnflag_omp1": "1.65666e+00",
}

#: sets of cells whose every printed number is equal -- the no-op switches,
#: the backend control and the two electrically equal hybrids.
IDENTICAL = (
    # the open_pdks pin
    (GRID, "harness_47p1_c6d73a35_wnflag"),
    # the simulator init
    (GRID, "harness_47p1_f6eeac7d_hsa"),
    # local against batch, and the thread count
    (GRID, "harness_47p1_f6eeac7d_wnflag_batch"),
    (GRID, "harness_47p1_f6eeac7d_wnflag_omp1"),
    # C2's MIM variant, on the grid record's deck
    (GRID, "harness_47p1_f6eeac7d_wnflag_c2m2m3"),
    # the baseline's deck: pin and init, C2's variant, and the harness's deck form
    (BASELINE_INPUTS, "august_47p1_f6eeac7d_wnflag"),
    (BASELINE_INPUTS, "august_47p1_f6eeac7d_wnflag_c2m4m5"),
    (BASELINE_INPUTS, "augusthf_47p1_f6eeac7d_wnflag"),
    # the trim's ports without its devices, and four nodes nothing reaches
    ("harness_47p1_f6eeac7d_wnflag_dwaugust", "augusthf_47p1_f6eeac7d_wnflag_danglingtrim"),
)


def output_of(cell):
    return probe.read_log(probe.LOGS / f"{cell}.log")[1]


def printed(cell):
    return probe.printed_numbers(output_of(cell))


def vctrl_final(cell):
    return float(probe.summarize(output_of(cell))["vctrl_final"])


class CommittedEvidence(unittest.TestCase):
    def test_every_cell_log_is_committed_and_the_readme_quotes_it(self):
        committed = {log.stem for log in probe.LOGS.glob("*.log")}
        self.assertEqual(committed, set(VCTRL_FINAL))
        for cell, value in VCTRL_FINAL.items():
            with self.subTest(cell=cell):
                self.assertIn(f"vctrl_final={value}", printed(cell)[1])

    def test_committed_rows_of_the_two_records(self):
        self.assertAlmostEqual(vctrl_final_of(probe.BASELINE_LOG), 1.35653, places=5)
        self.assertAlmostEqual(vctrl_final_of(probe.GRID_LOG), 1.67079, places=5)

    def test_identity_classes(self):
        for left, right in IDENTICAL:
            with self.subTest(left=left, right=right):
                self.assertEqual(printed(left), printed(right))

    def test_the_steps_the_attribution_adds_up_from(self):
        grid, baseline = vctrl_final_of(probe.GRID_LOG), vctrl_final_of(probe.BASELINE_LOG)
        mv = millivolts
        self.assertAlmostEqual(mv(grid, baseline), 314.26, places=2)
        # build and platform, at each record's own inputs
        self.assertAlmostEqual(mv(vctrl_final(BASELINE_INPUTS), baseline), 5.01, places=2)
        self.assertAlmostEqual(mv(vctrl_final("harness_42_f6eeac7d_wnflag"), grid), -0.01, places=2)
        self.assertAlmostEqual(mv(vctrl_final(GRID), grid), -14.13, places=2)
        self.assertAlmostEqual(mv(vctrl_final("august_42_c6d73a35_hsa"), baseline), 111.12, places=2)
        # the deck, on two builds
        self.assertAlmostEqual(mv(vctrl_final(GRID), vctrl_final("august_47p1_f6eeac7d_wnflag")), 295.12, places=2)
        self.assertAlmostEqual(mv(vctrl_final("harness_42_f6eeac7d_wnflag"),
                                  vctrl_final("august_42_c6d73a35_hsa")), 203.13, places=2)
        # the deck, split: four nodes nothing reaches carry it, the trim's devices do not
        self.assertAlmostEqual(mv(vctrl_final("augusthf_47p1_f6eeac7d_wnflag_danglingtrim"),
                                  vctrl_final("augusthf_47p1_f6eeac7d_wnflag")), 295.13, places=2)
        self.assertAlmostEqual(mv(vctrl_final("harness_47p1_f6eeac7d_wnflag_dwaugust"),
                                  vctrl_final(GRID)), 0.01, places=2)

    def test_the_row_never_locks_in_any_cell(self):
        for cell in VCTRL_FINAL:
            with self.subTest(cell=cell):
                s = probe.summarize(output_of(cell))
                self.assertEqual(s["lock_rise"], "failed")
                self.assertLess(abs(float(s["lock_at_end"])), 3e-08)

    def test_no_log_names_a_host_path(self):
        for log in probe.LOGS.glob("*.log"):
            with self.subTest(log=log.name):
                self.assertIsNone(re.search(r"/home/|/Users/|loom/worktrees", log.read_text()))

    def test_hybrid_checksums_rederive_from_the_committed_sources(self):
        # These log checksums identify the November DUT, even after later
        # schematics change the live export used for a new harness run.
        grid_snapshot = probe.BASELINE_SNAPSHOT.with_name(f"{probe.GRID_RECORD}.spice")
        digest = "a7daa6a71578a134935427cb12bbe107811f4c148ffc3b23c7f0afbeeb51186d"
        november = read_snapshot_source(grid_snapshot, "design/netlist/pll_top.spice", digest)
        august = probe.BASELINE_SNAPSHOT.read_text()
        for cell, source, edits in (
            ("harness_47p1_f6eeac7d_wnflag_c2m2m3", november, {"c2": "m2m3"}),
            ("harness_47p1_f6eeac7d_wnflag_dwaugust", november, {"delaywin": "august"}),
            ("august_47p1_f6eeac7d_wnflag_c2m4m5", august, {"c2": "m4m5"}),
        ):
            with self.subTest(cell=cell):
                facts, _ = probe.read_log(probe.LOGS / f"{cell}.log")
                self.assertEqual(facts["dut_sha256"], probe.sha256(probe.edit_dut(source, edits)))
        self.assertEqual(probe.sha256(november), digest)
        self.assertEqual(probe.sha256(august)[:8], "623c0518")



def millivolts(a: float, b: float) -> float:
    return (a - b) * 1000.0


def vctrl_final_of(log: Path) -> float:
    return float(probe.summarize(log.read_text())["vctrl_final"])


#: an open_pdks revision no cell was ever run at: `sim/pdk.json` re-pinned (#1184)
UNRELATED_PIN = "0123456789abcdef0123456789abcdef01234567"


class ReadmeTables(unittest.TestCase):
    module = probe

    def embedded(self, name):
        text = (PROBE_DIR / "README.md").read_text()
        begin, end = f"<!-- probe:{name} begin -->\n", f"<!-- probe:{name} end -->"
        self.assertEqual(text.count(begin), 1)
        self.assertEqual(text.count(end), 1)
        return text.split(begin)[1].split(end)[0].rstrip("\n")

    def generated(self, command):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(self.module.main([command]), 0)
        return out.getvalue().rstrip("\n")

    def test_both_tables_are_what_the_logs_generate(self):
        for name in ("table", "groups"):
            with self.subTest(table=name):
                self.assertEqual(self.embedded(name), self.generated(name))

    def test_groups_find_the_identity_classes(self):
        groups = [set(re.findall(r"`([^`]+)`", block))
                  for block in self.generated("groups").split(", every printed number identical:")[1:]]
        for left, right in IDENTICAL:
            self.assertTrue(any({left, right} <= group for group in groups), (left, right))


class UnrelatedLivePin(ReadmeTables):
    """`probe.py` loaded with `sim/pdk.json` pinning a revision it does not know.

    It inherits the README table tests: the committed logs name their own
    pins, so what they print cannot depend on which revision is pinned
    today. Only `run` needs the live pin, and refuses by name.
    """

    def setUp(self):
        original = probe.pdk_mod.pinned_open_pdks
        probe.pdk_mod.pinned_open_pdks = lambda: UNRELATED_PIN
        self.addCleanup(setattr, probe.pdk_mod, "pinned_open_pdks", original)
        self.module = _load("probe")

    def test_run_refuses_naming_the_live_pin_and_the_supported_ones(self):
        for backend in ("local", "batch"):
            with self.subTest(backend=backend):
                cell = "harness_47p1_f6eeac7d_wnflag_unpinned"
                with self.assertRaises(SystemExit) as refused:
                    self.module.main(["run", "--build", "47p1", "--pin", "f6eeac7d",
                                      "--init", "wnflag", "--deck", "harness",
                                      "--backend", backend, "--tag", "unpinned"])
                message = str(refused.exception)
                self.assertIn(f"sim/pdk.json pins open_pdks {UNRELATED_PIN}", message)
                for name, sha in self.module.PINS.items():
                    self.assertIn(f"{name} ({sha})", message)
                self.assertFalse((probe.LOGS / f"{cell}.log").exists())


class BatchCell(unittest.TestCase):
    """The fleet carries the committed configuration only."""

    def test_a_cell_at_the_old_pin_is_refused(self):
        args = argparse.Namespace(backend="batch", pin="c6d73a35", init="wnflag", build="47p1")
        with self.assertRaises(SystemExit) as refused:
            probe.make_backend(args, probe.OLD_PIN_TREE, "f6eeac7d")
        message = str(refused.exception)
        self.assertIn("serves pin f6eeac7d", message)
        self.assertIn("--pin c6d73a35", message)


class DeckComposition(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pdk = Path(self.tmp.name) / "gf180mcuD"
        original = probe.pdk_mod.find_pdk
        probe.pdk_mod.find_pdk = lambda *a, **k: fake_pdk(self.pdk)
        self.addCleanup(setattr, probe.pdk_mod, "find_pdk", original)

    def test_august_deck_is_the_baseline_header_over_its_snapshot(self):
        deck = probe.compose_august_deck(self.pdk)
        lines = deck.splitlines()
        self.assertEqual(lines[-1], ".end")
        self.assertEqual(lines[:5], [
            f'.include "{self.pdk}/libs.tech/ngspice/design.ngspice"',
            *[f'.lib "{self.pdk}/libs.tech/ngspice/sm141064.ngspice" {section}'
              for section in ("ff", "res_typical", "moscap_typical", "mimcap_typical")],
        ])
        self.assertIn(f'.include "{probe.BASELINE_SNAPSHOT}"', lines)
        for name, value in (("vctrl_ic", "1.364"), ("vsup", "2.97"), ("tmax", "100p"),
                            ("tstop", "2e-06"), ("t_force", "3.2e-09")):
            self.assertIn(f".param {name}={value}", lines)
        self.assertTrue("/Users/" not in deck, "a contributor's home directory is in the deck")

    def test_harness_deck_is_what_a_run_composes(self):
        deck = probe.compose_harness_deck()
        self.assertIn(".param vctrl_ic=1.364", deck)
        self.assertIn("tran 1e-10 2e-06 0 100p", deck)
        self.assertIn(f'.include "{probe.DUT_EXPORT}"', deck)
        self.assertIn(f'.include "{probe.HARNESS_STIMULUS}"', deck)

    def test_augusthf_keeps_the_harness_form_and_the_baseline_elements(self):
        plain = probe.compose_harness_deck()
        deck = probe.compose_august_hf_deck(self.pdk)
        self.assertTrue(f'.include "{probe.DUT_EXPORT}"' not in deck, "still includes the current DUT")
        self.assertTrue(f'.include "{probe.HARNESS_STIMULUS}"' not in deck, "still includes the harness fragment")
        self.assertIn(".subckt pll_top REF B0 B1 B2 CPB0 CPB1 P0 ", deck)
        self.assertIn(".model SWFORCE SW(Ron=10 Roff=1G Vt='vsup/2' Vh=0)", deck)
        self.assertEqual(deck[deck.index(".measure"):], plain[plain.index(".measure"):])
        self.assertEqual(deck[:deck.index("* ---- DUT")], plain[:plain.index("* ---- DUT")])
        for line in (".param vsup='vdd_val'", ".param iunit=8u", ".param t_force=3.2e-09",
                     ".param tmax=100p", ".param tstop=2e-06"):
            self.assertEqual(deck.count(line), 1, line)
        self.assertIsNone(re.search(r"\bldt[0-3]\b", deck[deck.index("* ---- DUT"):]),
                          "the baseline's elements name an ldt node")

    def test_dangling_nodes_are_reached_by_nothing(self):
        harness = probe.HARNESS_STIMULUS.read_text().splitlines()
        trim = [line for line in harness if line.startswith("vldt")]
        self.assertEqual(len(trim), 4)
        # `trim` is where the harness fragment itself has them: right after `vcpb1`.
        at = harness.index(next(l for l in harness if l.startswith("vcpb1 ")))
        self.assertEqual(next(l for l in harness[at + 1:] if l.strip() and not l.startswith("*")), trim[0])
        for placement in ("trim", "last"):
            with self.subTest(placement=placement):
                deck = probe.compose_august_hf_deck(self.pdk, dangling=placement)
                elements = deck[deck.index(".subckt pll_top"):deck.index(".measure")]
                body = [line for line in elements.splitlines() if line.strip() and not line.startswith("*")]
                for index, node in enumerate(("ldt0", "ldt1", "ldt2", "ldt3")):
                    self.assertEqual([line for line in body if re.search(rf"\b{node}\b", line)], [trim[index]])
                if placement == "trim":
                    at = next(i for i, line in enumerate(body) if line.startswith("vp0 "))
                    self.assertTrue(body[at - 4:at] == trim, "not where the harness has them")
                else:
                    at = next(i for i, line in enumerate(body) if line.startswith(".model SWFORCE"))
                    self.assertTrue(body[at + 1:at + 5] == trim, "not the last elements")
        plain = probe.compose_august_hf_deck(self.pdk)
        self.assertIsNone(re.search(r"\bldt[0-3]\b", plain[plain.index("* ---- DUT"):]),
                          "the baseline's elements name an ldt node")

    def test_c2_edit_touches_the_one_xcf5_line(self):
        text = probe.DUT_EXPORT.read_text()
        shipped = "XCF5 VCTRL VSS cap_mim_2f0_m4m5_noshield c_width=31.4u c_length=31.4u m=1"
        self.assertEqual([line for line in text.splitlines() if line.startswith("XCF5")], [shipped])
        for variant, replaced in (("m2m3", [shipped]), ("m4m5", [])):
            with self.subTest(variant=variant):
                edited = probe.edit_dut(text, {"c2": variant})
                self.assertEqual([a for a, b in zip(text.splitlines(), edited.splitlines()) if a != b], replaced)
                self.assertEqual(len(edited.splitlines()), len(text.splitlines()))
                self.assertIn(f"XCF5 VCTRL VSS cap_mim_2f0_{variant}_noshield c_width=31.4u c_length=31.4u m=1", edited)

    def test_delaywin_edit_swaps_the_body_and_keeps_the_port_list(self):
        text, august = probe.DUT_EXPORT.read_text(), probe.BASELINE_SNAPSHOT.read_text()
        edited = probe.edit_dut(text, {"delaywin": "august"})

        def body(deck_text):
            return probe.DELAYWIN_RE.search(deck_text).group(1)

        def without(deck_text):
            return probe.DELAYWIN_RE.sub("<delaywin>", deck_text)

        self.assertEqual(body(edited), body(august))
        self.assertEqual(probe.DELAYWIN_RE.search(edited).group(0).splitlines()[0],
                         ".subckt delaywin_3v3 A Y T0 T1 T2 T3 VDD VSS")
        self.assertEqual(without(edited), without(text))
        self.assertEqual(edited.count("\n.subckt "), text.count("\n.subckt "))
        self.assertEqual(edited.count("\n.ends"), text.count("\n.ends"))
        self.assertTrue("XMSN10" not in edited, "a trim device survived")


if __name__ == "__main__":
    unittest.main()
