"""``pll_top``'s composed flat LVS reference (issues #237, #149, #753).

The composer (:mod:`pll_top.top_level.reference`) is the mechanical path
from the five blocks' own ``reference_netlist()`` outputs plus
``design/netlist/pll_top.spice``'s instance lines to the one flat netlist
the foundry LVS deck needs against the flat assembled GDS. These tests pin
the composition's contract -- device completeness, the substrate merge, the
loop filter's MIM option following the assembly, and the port-map/wiring
reading -- so a block reference or schematic wiring change that silently
desynchronises the top-level reference fails here before it wastes an LVS
run.

First written in PR #981 against the option-A assembly; the MIM-option tests
were rewritten for the option-B re-assembly (#753).

Run:

    python3 -m unittest discover -s layout/tests -t layout/tests \
        -p test_top_level_reference.py -v
"""

from __future__ import annotations

import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

from _env import HAVE_KLAYOUT, LAYOUT_DIR  # noqa: F401

from harness.spice_flatten import parse_subckts  # noqa: E402
from pll_top.loop_filter import devices as dev  # noqa: E402
from pll_top.top_level import assemble  # noqa: E402
from pll_top.top_level import netlist as NL  # noqa: E402
from pll_top.top_level import reference as REF  # noqa: E402

MIM_CLASS = {"A": "cap_mim_2f0_m2m3_noshield", "B": "cap_mim_2f0fF"}


@unittest.skipUnless(HAVE_KLAYOUT, "needs the klayout pip wheel (the block modules import it)")
class CompositionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = REF.top_reference_netlist()
        cls.lines = cls.text.splitlines()
        cls.cards = parse_subckts(cls.text)["pll_top"].lines
        cls.nl = NL.read()

    def test_header_is_the_schematic_pins(self):
        header = next(line for line in self.lines if line.startswith(".subckt"))
        self.assertEqual(header, f".subckt pll_top {' '.join(self.nl.pins)}")
        self.assertIn("GND_VCO", header)  # still a top-level *pin* (a metal net), see the merge test

    def test_device_count_is_the_sum_of_the_block_references(self):
        per_block = {}
        for inst in self.nl.instances:
            ref = REF._block_reference_text(inst.subckt)
            per_block[inst.subckt] = sum(len(subckt.lines) for subckt in parse_subckts(ref).values())
        self.assertEqual(len(self.cards), sum(per_block.values()), per_block)

    def _compose_with_loop_filter_statement(self, statement):
        original = REF._block_reference_text

        def reference_with_statement(subckt):
            text = original(subckt)
            if subckt == "loop_filter":
                body, ends = text.rsplit(".ENDS", 1)
                return body + statement + "\n.ENDS" + ends
            return text

        with mock.patch.object(REF, "_block_reference_text", side_effect=reference_with_statement):
            return REF.top_reference_netlist()

    def test_composes_normal_spice_instance_name_and_continuation(self):
        text = self._compose_with_loop_filter_statement("  Rextra VCTRL VSS VSS ppolyf_u W=1u\n+ L=10u")
        cards = parse_subckts(text)["pll_top"].lines
        self.assertEqual(len(cards), len(self.cards) + 1)
        self.assertIn("R_XLFextra VCTRL VSS VSS ppolyf_u W=1u L=10u", cards)

    def test_rejects_unsupported_block_statements(self):
        for statement in ("Vextra VCTRL VSS 0", ".param extra=1"):
            with self.subTest(statement=statement), self.assertRaisesRegex(ValueError, "XLF.*unsupported"):
                self._compose_with_loop_filter_statement(statement)

    def test_every_card_names_exactly_one_model(self):
        for card in self.cards:
            tokens = card.split()
            models = [t for t in tokens if t in REF.DEVICE_MODELS]
            self.assertEqual(len(models), 1, card)

    def test_device_names_are_unique(self):
        names = [card.split()[0] for card in self.cards]
        self.assertEqual(len(names), len(set(names)))

    def test_substrate_merge_removed_every_device_terminal_gnd_vco(self):
        # GND_VCO survives only as the .subckt pin; no device terminal may
        # carry it, or the deck's single substrate node could never match.
        for card in self.cards:
            self.assertNotIn("GND_VCO", card.split(), card)
        self.assertIn("GND_VCO", next(l for l in self.lines if l.startswith(".subckt")))

    def test_vdd_vco_stays_its_own_net(self):
        joined = "\n".join(self.cards)
        self.assertIn("VDD_VCO", joined)
        self.assertTrue(any(card.split()[0].startswith("C_XVCO_") for card in self.cards))

    def test_vco_ground_terminal_follows_rewired_chip_net(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pll_top.spice"
            text = NL.NETLIST.read_text()
            actuals = "CLK VDD_VCO GND_VCO vco"
            self.assertIn(actuals, text)
            path.write_text(text.replace(actuals, "CLK VDD_VCO VDD_VCO vco", 1))
            rewired = NL.read(path)
        with mock.patch.object(NL, "read", return_value=rewired):
            cards = parse_subckts(REF.top_reference_netlist())["pll_top"].lines
        resistor = next(card for card in cards if card.startswith("R_XVCO_RCG "))
        self.assertEqual(resistor.split()[1:4], ["XVCO_NC", "VDD_VCO", "VDD_VCO"])

    def test_loop_filter_is_the_ratified_option_b_device(self):
        self.assertEqual(REF.loop_filter_mim_option(), "B")
        self.assertEqual(dev.RATIFIED_MIM_OPTION, "B")
        mim = [c for c in self.cards if c.split()[0].startswith("C_XLF_XCF5")]
        self.assertEqual(len(mim), 1, mim)
        # the extractor's class for option B, the one the pinned runset gives
        # every 2 fF/um^2 MIM (devices.MIM_LVS_MODELS), on VCTRL/VSS as drawn
        self.assertEqual(mim[0].split()[1:4], ["VCTRL", "VSS", MIM_CLASS["B"]])
        self.assertFalse([c for c in self.cards if "cap_mim_2f0_m4m5_noshield" in c], "schematic model, not the extractor's class")
        self.assertFalse([c for c in self.cards if MIM_CLASS["A"] in c], "option A is DR-006's superseded device")
        self.assertIn("* The loop filter's C2 is MIM option B, as assemble.BLOCKS places it.", self.lines)

    def test_loop_filter_mim_option_is_read_from_the_assembly(self):
        spec = next(s for s in assemble.BLOCKS if s.subckt == "loop_filter")
        self.assertEqual(spec.args, (), "the assembly draws the generator's default, option B")
        historical = assemble.BlockSpec(spec.subckt, spec.module, spec.gds, spec.cell, spec.orient, spec.evidence, ("--mim-option", "A"))
        with mock.patch.object(assemble, "BLOCKS", tuple(historical if s is spec else s for s in assemble.BLOCKS)):
            self.assertEqual(REF.loop_filter_mim_option(), "A")
            cards = [line for line in REF.top_reference_netlist().splitlines() if line.startswith("C_XLF_XCF5")]
            self.assertEqual(cards[0].split()[3], MIM_CLASS["A"])

    def test_port_maps_follow_the_schematic_instance_lines(self):
        # XPFD: its own B0/B1 land on pll_top's CPB0/CPB1; VOUT lands on VCTRL.
        pfd = next(inst for inst in self.nl.instances if inst.subckt == "pfd_cp")
        self.assertEqual(pfd.port_net()["B0"], "CPB0")
        self.assertEqual(pfd.port_net()["VOUT"], "VCTRL")
        pfd_cards = [c for c in self.cards if c.split()[0].startswith("M_XPFD_")]
        self.assertTrue(pfd_cards)
        self.assertFalse(any(" VOUT " in f" {c} " for c in pfd_cards), "VOUT must be renamed to VCTRL")
        # XDIV: its CKIN-equivalent port is named VCO and lands on CLK.
        div = next(inst for inst in self.nl.instances if inst.subckt == "divider_chain")
        self.assertEqual(dict(zip(div.ports, div.nets))["VCO"], "CLK")

    def test_internal_nets_are_path_qualified(self):
        bare_internals = ["NC", "NOFF", "NVI"]  # vco bias resistors' own nets
        for net in bare_internals:
            prefixed = [c for c in self.cards if f" XVCO_{net} " in f" {c} "]
            self.assertTrue(prefixed, net)
            for card in self.cards:
                tokens = card.split()
                self.assertNotIn(net, tokens[1:], f"bare internal net {net!r} leaked: {card}")

    def test_every_pll_top_net_reaches_at_least_one_device_or_is_the_vwin_input(self):
        # A top net that no device and no card carries would mean the wiring
        # reading dropped a port. VWIN is the one real exception: pll_top's
        # window-threshold input feeds only the lock detector's own gate
        # terminals, all of which carry VWIN.
        joined_tokens: Counter = Counter()
        for card in self.cards:
            joined_tokens.update(card.split())
        for pin in self.nl.pins:
            if pin in REF.SUBSTRATE_MERGE:
                # merged into the substrate node (VSS): no device terminal
                # carries it by design -- see reference.SUBSTRATE_MERGE.
                self.assertEqual(joined_tokens[pin], 0, pin)
            else:
                self.assertGreater(joined_tokens[pin], 0, pin)


if __name__ == "__main__":
    unittest.main()
