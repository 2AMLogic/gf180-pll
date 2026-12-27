"""Flat LVS reference for the assembled ``pll_top`` (issues #237, #149, #753).

Every block in this repo proved its layout with the foundry LVS deck against
a *flat* reference netlist, because the deck (``align``) does not flatten a
hierarchical schematic to match a flat GDS on its own -- see
``layout/harness/spice_flatten.py``'s module docstring for that failure mode,
hit directly during ``divider_chain``'s bring-up (issue #310). The assembled
``pll_top.gds`` is one flat top cell over five flat block cells, so its LVS
reference has to be one flat netlist too. This module composes it from the
five blocks' *own* ``reference_netlist()`` outputs -- each already the
reference its block's evidence-directory LVS run matched or reported against
-- rather than re-deriving 809 devices a third time. The wiring between the
blocks is read from ``design/netlist/pll_top.spice`` itself
(:mod:`pll_top.top_level.netlist`), so a schematic change that rewires a
block port breaks this composition instead of silently desynchronising it.

First written for the option-A assembly in PR #981 (head ``09260d23``), which
pinned the loop filter to ``mim_option="A"`` and named the option-B
re-assembly as #753's. This is that re-assembly's reference.

Three deliberate, disclosed deviations from "concatenate the block
references":

* **The substrate merge.** The deck models the p-substrate as one global
  node named by ``--lvs_sub``, so ``VSS`` and ``GND_VCO`` -- separate
  *metal* nets of ``pll_top`` -- extract as one node. The composition maps
  ``GND_VCO`` to ``VSS`` (``SUBSTRATE_MERGE``); that the *routing* keeps the
  two apart is graded separately by ``netcheck.py``, whose own docstring
  states the same two-nets-one-substrate fact from the extraction side.
  Run the deck with ``--lvs-sub VSS`` (``layout/run_pv.py lvs``'s default).
* **The loop filter's C2 is the device the assembly draws.** The MIM option
  is read from ``assemble.BLOCKS`` (:func:`loop_filter_mim_option`), never
  restated: the assembly places DR-042's ratified option-B filter, so the
  reference asks ``reference_netlist()`` for option B too, and a future
  change to the assembly's pin moves the reference with it.
* **Internal names are path-qualified.** Each instance's devices and
  internal nets get its instance name (``XPFD``/``XLF``/``XVCO``/``XDIV``/
  ``XLD``) as a prefix, the same convention ``divider_chain.py``'s
  ``_instance_body`` and ``harness.spice_flatten`` use, so two blocks'
  internal nets can never merge by name collision in the flat reference.

Each statement in a flat block subcircuit must be a supported MOSFET,
resistor or capacitor card. ``harness.spice_flatten`` parses the subcircuit
body and tokenizes each statement. Terminal names map to actual chip nets
or get qualified as internal nets. The model and ``KEY=value`` parameters
pass through after validation.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

from . import netlist as NL

try:
    from ..loop_filter import devices as dev
except ImportError:  # layout/tests's flat-import convention (see route.py's
    # identical fallback) resolves this package one level short of "..".
    from loop_filter import devices as dev

#: PDK device models used by the five block references. The option-B loop
#: filter names C2's extracted class, ``cap_mim_2f0fF`` (PR #1157).
DEVICE_MODELS = frozenset(
    {
        "pfet_03v3",
        "nfet_03v3",
        "cap_nmos_03v3",
        "cap_nmos_03v3_b",
        "cap_mim_2f0_m2m3_noshield",
        "cap_mim_2f0_m4m5_noshield",
        "cap_mim_2f0fF",
        "ppolyf_u",
        "ppolyf_u_1k",
        "ppolyf_u_2k",
        "ppolyf_u_3k",
    }
)

#: The two substrate-domain nets ``pll_top.spice`` declares, and the one node
#: the deck's p-substrate actually is -- see the module docstring.
SUBSTRATE_MERGE = {"GND_VCO": "VSS"}

TOP_CELL = "pll_top"

#: Terminal counts of the supported GF180 LVS primitive cards, before the model.
_DEVICE_TERMINALS = {"M": 4, "R": 3, "C": 2}

#: subckt name (as ``design/netlist/pll_top.spice`` instantiates it) ->
#: reference_netlist keyword arguments, for the blocks whose reference takes none.
#: The loop filter's are derived (``mim_option``), and every module path is
#: ``assemble.BLOCKS``' own, reused rather than restated.
_BLOCK_REFERENCE_KWARGS: dict[str, dict[str, str]] = {
    "lock_detector": {},
    "pfd_cp": {},
    "vco": {},
    "divider_chain": {},
}


def loop_filter_mim_option() -> str:
    """The MIM option ``assemble.BLOCKS`` places the loop filter with.

    The generator's default is the ratified option B (DR-042); an explicit
    ``--mim-option <X>`` in the registered generator arguments selects the
    historical option ``X`` instead. Read, not restated, so this reference's
    C2 is the device the committed assembly draws.
    """
    from . import assemble  # noqa: PLC0415 -- keep the module importable without the block generators

    (spec,) = [s for s in assemble.BLOCKS if s.subckt == "loop_filter"]
    for i, arg in enumerate(spec.args):
        if arg == "--mim-option":
            return spec.args[i + 1]
    return dev.RATIFIED_MIM_OPTION


def _block_references() -> dict[str, tuple[str, dict[str, str]]]:
    """``{subckt: (module path, reference_netlist kwargs)}`` from ``assemble.BLOCKS``."""
    from . import assemble  # noqa: PLC0415

    out = {}
    for spec in assemble.BLOCKS:
        kwargs = {"mim_option": loop_filter_mim_option()} if spec.subckt == "loop_filter" else _BLOCK_REFERENCE_KWARGS[spec.subckt]
        out[spec.subckt] = (spec.module, kwargs)
    return out


def _harness():
    """Import ``layout/harness`` by putting ``LAYOUT_DIR`` on ``sys.path``.

    ``layout/run_pv.py``, ``layout/tests/_env.py`` and every block CLI do
    the same insert; this module is reachable from both worlds (CLI and
    unittest), so it performs the insert itself instead of assuming either.
    """
    layout_dir = Path(__file__).resolve().parents[2]
    if str(layout_dir) not in sys.path:
        sys.path.insert(0, str(layout_dir))
    from harness import spice_flatten  # noqa: PLC0415

    return spice_flatten


def _block_reference_text(subckt: str) -> str:
    """One block's own ``reference_netlist()`` output, imported lazily.

    The block modules pull in the klayout pip wheel through their geometry
    code, so this import -- like everything else in this package -- runs
    under the PV python (``layout/run_pv.py check-env`` names it).
    """
    module_name, kwargs = _block_references()[subckt]
    module = importlib.import_module(module_name)
    return module.reference_netlist(**kwargs)


def _compose_card(tokens: list[str], prefix: str, port_map: dict[str, str]) -> str:
    """Qualify a supported device's instance name and map its terminal nets."""
    name, *args = tokens
    kind = name[0].upper()
    if kind not in _DEVICE_TERMINALS:
        raise ValueError(f"{prefix}: unsupported statement {' '.join(tokens)!r}")
    n_terminals = _DEVICE_TERMINALS[kind]
    if len(args) <= n_terminals or args[n_terminals] not in DEVICE_MODELS:
        raise ValueError(f"{prefix}.{name}: expected {n_terminals} terminals followed by a PDK model")
    nets, model, params = args[:n_terminals], args[n_terminals], args[n_terminals + 1:]
    if any("=" in net for net in nets) or any("=" not in param for param in params):
        raise ValueError(f"{prefix}.{name}: expected terminal nets before the model and parameters after it")
    renamed = f"{kind}_{prefix}{name[1:]}"
    mapped_nets = [port_map.get(net, f"{prefix}_{net}") for net in nets]
    return " ".join([renamed, *mapped_nets, model, *params])


def top_reference_netlist() -> str:
    """The flat ``pll_top`` LVS reference, composed as the docstring states."""
    sf = _harness()
    nl = NL.read()
    refs = _block_references()
    body: list[str] = []
    for inst in nl.instances:
        if inst.subckt not in refs:
            raise ValueError(
                f"pll_top.spice instantiates {inst.subckt!r}, which has no block reference"
            )
        port_map = {port: SUBSTRATE_MERGE.get(net, net) for port, net in inst.port_net().items()}
        subckts = sf.parse_subckts(_block_reference_text(inst.subckt))
        if len(subckts) != 1:
            raise ValueError(f"{inst.name}: {inst.subckt}'s reference must contain one flat subcircuit")
        (ref,) = subckts.values()
        if set(ref.ports) != port_map.keys():
            raise ValueError(f"{inst.name}: reference ports {ref.ports} differ from schematic ports {inst.ports}")
        if not ref.lines:
            raise ValueError(f"{inst.name}: {inst.subckt}'s reference emitted no device cards")
        body.extend(
            _compose_card(sf._tokenize(line), inst.name, port_map) for line in ref.lines
        )
    lines = [
        f"* Flat LVS reference for the assembled pll_top (issues #237, #149, #753),",
        "* composed by layout/pll_top/top_level/reference.py from the five blocks'",
        "* own reference_netlist() outputs; wiring read from design/netlist/pll_top.spice.",
        f"* The loop filter's C2 is MIM option {loop_filter_mim_option()}, as assemble.BLOCKS places it.",
        f".subckt {TOP_CELL} {' '.join(nl.pins)}",
        *body,
        f".ends {TOP_CELL}",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Write the flat pll_top LVS reference netlist (issues #237, #149, #753)."
    )
    parser.add_argument("--outdir", required=True)
    args = parser.parse_args(argv)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    path = outdir / "pll_top.spice"
    path.write_text(top_reference_netlist())
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
