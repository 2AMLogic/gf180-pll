"""Deliberate faults in a copy of the exported loop-filter GDS -- the LVS negative controls.

A recorded LVS match is evidence only if the same deck is shown to *mismatch* a
wrong layout, and the foundry deck runs on the file, not on the generator's
canvas the way ``layout/tests/test_loop_filter_layout.py``'s own controls do.
Each injector below therefore mutates a copy of the exported GDS and locates
its target from the file alone -- a net label, the ``FuseTop`` polygon, the
Metal4 plate under it -- never from generator bookkeeping, and raises
:class:`FaultInjectionError` unless the target is found exactly once, so a
layout change that moves it cannot silently turn a control into a no-op.

    python3 -m pll_top.loop_filter.faults --gds loop_filter.gds --fault open-link --out bad.gds

prints one JSON line saying what changed; the evidence record quotes it.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import primitives as prim


class FaultInjectionError(RuntimeError):
    """Raised when the intended mutation could not be applied exactly once."""


def _load(src: Path):
    import klayout.db as db

    layout = db.Layout()
    layout.read(str(src))
    tops = list(layout.top_cells())
    if len(tops) != 1:
        raise FaultInjectionError(f"{src} has {len(tops)} top cells, expected exactly 1")
    return db, layout, tops[0]


def _write(layout, cell, dst: Path) -> Path:
    import klayout.db as db

    dst.parent.mkdir(parents=True, exist_ok=True)
    options = db.SaveLayoutOptions()
    options.select_cell(cell.cell_index())
    options.format = "GDS2"
    layout.write(str(dst), options)
    return dst


def _one(hits: list, what: str, src: Path):
    if len(hits) != 1:
        raise FaultInjectionError(f"expected exactly one {what} in {src}, found {len(hits)}")
    return hits[0]


def _box_um(box, dbu: float) -> tuple[float, float, float, float]:
    return (box.left * dbu, box.bottom * dbu, box.right * dbu, box.top * dbu)


def _mim_plates(layout, top, src: Path):
    """``(FuseTop, Metal4 bottom plate)``: the two polygons the MIM is drawn from.

    The plate encloses ``FuseTop`` by ``MIM_BOTTOM_ENC_UM`` on every side, so
    it is the one Metal4 polygon that overlaps ``FuseTop``.
    """
    import klayout.db as db

    fuse = _one(list(top.shapes(layout.layer(*prim.LAYER["fusetop"])).each()), "FuseTop polygon", src)
    ft = db.Region(fuse.polygon)

    def overlaps_fuse(s) -> bool:
        return not (db.Region(s.polygon) & ft).is_empty()

    plate = _one(
        [s for s in top.shapes(layout.layer(*prim.LAYER["metal4"])).each() if overlaps_fuse(s)],
        "Metal4 polygon overlapping FuseTop",
        src,
    )
    return fuse, plate


def inject_open_link(src: Path, dst: Path, net: str = "NR2") -> dict:
    """Erase the metal1 link carrying ``net``'s label -- the series chain is cut there.

    Same mutation as ``test_negative_control_open_link``: the link is the one
    Metal1 shape under the ``metal1_label`` wider than 4 um (a resistor link
    spans its two pads; nothing else lies under that label).
    """
    db, layout, top = _load(Path(src))
    dbu = layout.dbu
    anchor = None
    for shape in top.shapes(layout.layer(*prim.LAYER["metal1_label"])).each():
        if shape.is_text() and shape.text.string == net:
            anchor = shape.text.trans.disp
    if anchor is None:
        raise FaultInjectionError(f"no {net!r} metal1 label in {src}")
    metal1 = layout.layer(*prim.LAYER["metal1"])
    point = db.Point(anchor.x, anchor.y)
    bar = _one(
        [s for s in top.shapes(metal1).each() if s.bbox().contains(point) and s.bbox().width() > int(4.0 / dbu)],
        f"metal1 link bar under the {net!r} label",
        Path(src),
    )
    box = _box_um(bar.bbox(), dbu)
    top.shapes(metal1).erase(bar)
    _write(layout, top, Path(dst))
    return {"fault": "open-link", "net": net, "erased": "metal1 link bar", "box_um": box}


def inject_open_vctrl_landing(src: Path, dst: Path) -> dict:
    """Erase the Via3 that lifts VCTRL from the Metal3 landing into the Metal4 bottom plate.

    Same mutation as ``test_negative_control_open_vctrl_landing``: the landing's
    Via3 is the highest Via3 in the cell (it sits just under the plate; the VSS
    stack's Via3s are down on the resistor ring), and it is checked to be below
    the plate it serves.
    """
    db, layout, top = _load(Path(src))
    dbu = layout.dbu
    _, plate = _mim_plates(layout, top, Path(src))
    idx = layout.layer(*prim.LAYER["via3"])
    vias = list(top.shapes(idx).each())
    if not vias:
        raise FaultInjectionError(f"no via3 in {src}")
    highest = max(v.bbox().center().y for v in vias)
    via = _one([v for v in vias if v.bbox().center().y == highest], "Via3 at the VCTRL landing", Path(src))
    if via.bbox().top >= plate.bbox().bottom:
        raise FaultInjectionError(f"the highest Via3 in {src} is not below the Metal4 bottom plate")
    box = _box_um(via.bbox(), dbu)
    top.shapes(idx).erase(via)
    _write(layout, top, Path(dst))
    return {"fault": "open-vctrl-landing", "erased": "via3", "box_um": box}


def inject_short_mim_plates(src: Path, dst: Path) -> dict:
    """Insert one Via4 outside ``FuseTop``, where the VSS Metal5 strap crosses the VCTRL Metal4 plate.

    Same mutation as ``test_negative_control_via4_joining_the_mim_plates``: the
    strap is the only Metal5 shape in the band between the plate's lower edge
    and ``FuseTop``'s lower edge, so a Via4 there joins ``VCTRL`` to ``VSS``.
    """
    db, layout, top = _load(Path(src))
    dbu = layout.dbu
    fuse, plate = _mim_plates(layout, top, Path(src))
    band_y = (plate.bbox().bottom + fuse.bbox().bottom) // 2
    strap = _one(
        [
            s
            for s in top.shapes(layout.layer(*prim.LAYER["metal5"])).each()
            if s.bbox().bottom <= band_y <= s.bbox().top
            and s.bbox().left >= plate.bbox().left
            and s.bbox().right <= plate.bbox().right
        ],
        "Metal5 strap under the Metal4 bottom plate",
        Path(src),
    )
    h = int(round(prim.VIA_UM / 2.0 / dbu))
    x = strap.bbox().center().x
    via = db.Box(x - h, band_y - h, x + h, band_y + h)
    if via.top >= fuse.bbox().bottom:
        raise FaultInjectionError(f"the Via4 would land on FuseTop in {src}")
    via4 = top.shapes(layout.layer(*prim.LAYER["via4"]))
    if any(s.bbox() == via for s in via4.each()):
        raise FaultInjectionError(f"{src} already carries the bridging Via4")
    via4.insert(via)
    _write(layout, top, Path(dst))
    return {"fault": "short-mim-plates", "inserted": "via4", "box_um": _box_um(via, dbu)}


FAULTS = {
    "open-link": inject_open_link,
    "open-vctrl-landing": inject_open_vctrl_landing,
    "short-mim-plates": inject_short_mim_plates,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inject a fault into a copy of the loop_filter GDS (LVS negative controls).")
    parser.add_argument("--gds", required=True, help="the exported loop_filter.gds to mutate a copy of")
    parser.add_argument("--fault", choices=sorted(FAULTS), required=True)
    parser.add_argument("--net", default="NR2", help="open-link only: which chain link to erase")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    src, out = Path(args.gds), Path(args.out)
    if out.resolve() == src.resolve():
        parser.error("--out must differ from --gds: the control mutates a copy")
    try:
        if args.fault == "open-link":
            record = inject_open_link(src, out, args.net)
        else:
            record = FAULTS[args.fault](src, out)
    except FaultInjectionError as exc:
        parser.exit(2, f"error: {exc}\n")
    print(json.dumps({"source": str(src), "output": str(out), **record}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
