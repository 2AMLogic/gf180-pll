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
import hashlib
import json
from pathlib import Path

from . import netcheck, primitives as prim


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
    options.gds2_write_timestamps = False  # reproduce the exact bytes sent to LVS
    layout.write(str(dst), options)
    return dst


def _one(hits: list, what: str, src: Path):
    if len(hits) != 1:
        raise FaultInjectionError(f"expected exactly one {what} in {src}, found {len(hits)}")
    return hits[0]


def _box_um(box, dbu: float) -> tuple[float, float, float, float]:
    return (box.left * dbu, box.bottom * dbu, box.right * dbu, box.top * dbu)


def _label_point(layout, top, layer, net, src):
    import klayout.db as db

    labels = top.shapes(layout.layer(*prim.LAYER[layer]))
    label = _one([s for s in labels.each() if s.is_text() and s.text.string == net], f"{net} {layer}", src)
    return db.Point(label.text.x, label.text.y)


def _require_connection(layout, top, probes, *, connected: bool):
    """Both terminals must exist and have the specified relationship in this extraction."""
    ex = netcheck.extract_layout(layout, top)
    nets = [ex.net_at(layer, p.x * layout.dbu, p.y * layout.dbu) for layer, p in probes]
    if None in nets or (nets[0] == nets[1]) != connected:
        expected = "connected" if connected else "on distinct nets"
        raise FaultInjectionError(f"expected {probes} to be {expected}, extracted {nets}")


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
    if net not in ("NR1", "NR2", "NR3"):
        raise FaultInjectionError(f"{net!r} is not an internal resistor-chain link (NR1, NR2, NR3)")
    point = _label_point(layout, top, "metal1_label", net, src)
    metal1 = layout.layer(*prim.LAYER["metal1"])
    bar = _one(
        [s for s in top.shapes(metal1).each()
         if s.bbox().width() > int(4.0 / dbu) and s.polygon is not None and s.polygon.inside(point)],
        f"metal1 link bar under the {net!r} label",
        Path(src),
    )
    poly = db.Region(top.begin_shapes_rec(layout.layer(*prim.LAYER["poly2"])))
    marker = db.Region(top.begin_shapes_rec(layout.layer(*prim.LAYER["res_mk"])))
    pads = poly.interacting(marker) & db.Region(bar.polygon)
    probes = [("poly", p.bbox().center()) for p in pads.each()]
    if len(probes) != 2:
        raise FaultInjectionError(f"expected the {net} link to span two resistor pads, found {len(probes)}")
    box = _box_um(bar.bbox(), dbu)
    _require_connection(layout, top, probes, connected=True)
    top.shapes(metal1).erase(bar)
    _require_connection(layout, top, probes, connected=False)
    _write(layout, top, Path(dst))
    return {"fault": "open-link", "net": net, "erased": "metal1 link bar", "box_um": box}


def inject_open_vctrl_landing(src: Path, dst: Path) -> dict:
    """Erase the Via3 that lifts VCTRL from the Metal3 landing into the Metal4 bottom plate.

    Follow the continuous Metal4 from the plate to its overlap with Metal3.
    The VCTRL pin and the plate must separate when the landing via is removed.
    """
    db, layout, top = _load(Path(src))
    dbu = layout.dbu
    _, plate = _mim_plates(layout, top, Path(src))
    idx = layout.layer(*prim.LAYER["via3"])
    m3 = db.Region(top.begin_shapes_rec(layout.layer(*prim.LAYER["metal3"])))
    m4 = db.Region(top.begin_shapes_rec(layout.layer(*prim.LAYER["metal4"])))
    landing = m3 & m4.merged().interacting(db.Region(plate.polygon))
    via = _one(
        [s for s in top.shapes(idx).each() if not (db.Region(s.polygon) & landing).is_empty()],
        "Via3 at the VCTRL landing", src,
    )
    probes = [
        ("metal2", _label_point(layout, top, "metal2_label", "VCTRL", src)),
        ("metal4", plate.bbox().center()),
    ]
    box = _box_um(via.bbox(), dbu)
    _require_connection(layout, top, probes, connected=True)
    top.shapes(idx).erase(via)
    _require_connection(layout, top, probes, connected=False)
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
    probes = [("metal4", plate.bbox().center()), ("fusetop", fuse.bbox().center())]
    _require_connection(layout, top, probes, connected=False)
    via4.insert(via)
    _require_connection(layout, top, probes, connected=True)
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
    print(json.dumps({
        "source": str(src), "source_sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
        "output": str(out), "output_sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
        **record,
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
