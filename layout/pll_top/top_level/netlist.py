"""The ``pll_top`` instance list, read from ``design/netlist/pll_top.spice``.

Every top-level connection this package draws comes from here: which block
port sits on which top-level net. Reading the committed netlist rather than
restating it means a schematic change that renames or rewires a port breaks
the assembly instead of silently leaving the layout behind.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

try:
    from harness import spice_flatten
except ImportError:  # "layout/" (harness's own package root) is not on sys.path
    # when sys.path holds layout/pll_top/ but not layout/ itself -- the same
    # try/except shape as pfd_cp/block.py and lock_detector/build.py, one
    # level further up (``parents[2]`` from this file is ``layout/``).
    import sys as _sys

    _LAYOUT_DIR = Path(__file__).resolve().parents[2]
    if str(_LAYOUT_DIR) not in _sys.path:
        _sys.path.insert(0, str(_LAYOUT_DIR))
    from harness import spice_flatten

REPO_ROOT = Path(__file__).resolve().parents[3]
NETLIST = REPO_ROOT / "design" / "netlist" / "pll_top.spice"
TOP_SUBCKT = "pll_top"


@dataclass(frozen=True)
class Instance:
    name: str  # e.g. "XPFD"
    subckt: str  # e.g. "pfd_cp"
    nets: tuple[str, ...]  # top-level nets, in port order
    ports: tuple[str, ...]  # the subcircuit's own port names, same order

    def port_net(self) -> dict[str, str]:
        return dict(zip(self.ports, self.nets))


@dataclass(frozen=True)
class TopNetlist:
    pins: tuple[str, ...]
    instances: tuple[Instance, ...]

    def instance(self, subckt: str) -> Instance:
        for inst in self.instances:
            if inst.subckt == subckt:
                return inst
        raise KeyError(subckt)

    def terminals(self) -> dict[str, list[tuple[str, str]]]:
        """``{top net: [(subckt, port), ...]}`` for every net that touches a block."""
        out: dict[str, list[tuple[str, str]]] = {}
        for inst in self.instances:
            for port, net in inst.port_net().items():
                out.setdefault(net, []).append((inst.subckt, port))
        return out


def read(path: Path = NETLIST) -> TopNetlist:
    subckts = spice_flatten.parse_subckts(Path(path).read_text(encoding="utf-8"))
    if TOP_SUBCKT not in subckts:
        raise ValueError(f"{path}: no .subckt {TOP_SUBCKT}")
    top = subckts[TOP_SUBCKT]
    instances = []
    for line in top.lines:
        tok = line.split()
        if not tok[0].upper().startswith("X"):
            raise ValueError(f"{path}: unexpected top-level element {tok[0]!r}")
        params = [t for t in tok[1:] if "=" in t]
        if params:
            raise ValueError(f"{path}: top-level instance {tok[0]} carries parameters {params}")
        subckt = tok[-1]
        nets = tuple(tok[1:-1])
        if subckt not in subckts:
            raise ValueError(f"{path}: {tok[0]} instantiates undefined subckt {subckt}")
        if len(nets) != len(subckts[subckt].ports):
            raise ValueError(
                f"{path}: {tok[0]} has {len(nets)} nets, {subckt} has {len(subckts[subckt].ports)} ports"
            )
        instances.append(Instance(tok[0], subckt, nets, subckts[subckt].ports))
    return TopNetlist(pins=top.ports, instances=tuple(instances))
