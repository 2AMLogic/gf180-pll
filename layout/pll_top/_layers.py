"""The one shared home for the gf180mcuD GDS ``(layer, datatype)`` table the
``layout/pll_top/*`` blocks draw from (issue #1149).

Every ``Canvas.LAYER`` under ``layout/pll_top/`` -- and the pure-GDS
extractors' ``METAL_LAYERS`` / ``LABEL_LAYER`` / ``FORBIDDEN_LAYERS`` /
``_EXTRA_LAYER`` -- transcribes the same integers from the gf180mcuD PDK's
own layer map: ``libs.tech/klayout/drc/rule_decks/layers_def.drc`` (its
``get_polygons(layer, datatype)`` calls), the LVS deck's
``libs.tech/klayout/lvs/rule_decks/layers_definitions.lvs``, and
``libs.tech/klayout/tech/gf180mcu.map`` (``MetalN PIN <layer> 10``). Until
this module existed those 30 distinct pairs were hand-copied 123 times
across 11 dictionaries in 9 files (``metal1 = (34, 0)`` in eight of them,
``comp = (22, 0)`` and ``metal1_label = (34, 10)`` in seven), each under a
comment saying it was the same table its siblings already cited -- with no
import, no derivation, and no test comparing any two of them. A mistyped
pair in one copy (``(34, 0)`` where the pin purpose ``(34, 10)`` belongs, or
``(38, 0)`` for ``(40, 0)``) would surface only as an LVS or DRC failure on
that one block, offline, on a run nobody makes before signoff. This is the
GDS-layer counterpart of what ``_drc.py`` (issue #922) did for the
PDK-fixed DRC rule *values*, and it follows that module's shape: one
literal definition here, every importer keeping its own public name bound
to it.

Each block's *subset* stays deliberate and local. ``_canvas.Canvas``
resolves a layer name through the subclass's own ``LAYER`` table and a name
missing from it raises ``KeyError`` -- the guard that keeps a block from
drawing a layer it never declared (``layout/tests/test_vco_layout.py``
asserts ``dualgate`` is absent from the VCO's table for exactly that
reason: one ``dualgate`` shape would silently turn every device into a
different SPICE model). So no module imports ``LAYERS`` whole; each builds
its own table with :func:`subset`, naming the layers it draws in the order
its hand-copied table listed them. The order is load-bearing: a ``Canvas``
assigns ``klayout.db`` layer indexes in table order, so reordering a table
rewrites the GDS.

Scope: the ``(layer, datatype)`` pairs only, plus what a layer *is* where
that is PDK-wide. Which layers a block draws, and why, remains that block's
own business, documented at its ``subset(...)`` call -- the per-block LVS
histories of labelling on the drawing datatype (#367, #440),
``loop_filter/primitives.py``'s ``FORBIDDEN_LAYERS`` rationale, and
``vco/primitives.py``'s account of why the VCO carries ``resistor`` but
never ``dualgate`` all stay there. Nothing here imports ``klayout`` or
``Canvas``, so the pure-GDS extractors (``pfd_cp/netcheck.py``,
``top_level/extract.py``) import this module without the generator
machinery ``_canvas.py`` pulls in.
"""

from __future__ import annotations

#: gf180mcuD GDS layers, keyed by the name every ``layout/pll_top`` block
#: addresses them under. Sources: ``layers_def.drc``'s ``get_polygons()``
#: calls and ``layers_definitions.lvs`` for the drawing and marker layers,
#: ``gf180mcu.map`` for the pin purposes. Ordered by layer number, then
#: datatype; the per-block tables pick their own order through
#: :func:`subset`.
LAYERS: dict[str, tuple[int, int]] = {
    # DIEAREA. No rule in this PDK's DRC deck references it (grep against
    # every rule_decks/*.drc file, the same way
    # layout/floorplan/skeleton.py's docstring documents).
    "boundary": (0, 0),
    "nwell": (21, 0),
    "comp": (22, 0),
    "poly2": (30, 0),
    "pplus": (31, 0),
    "nplus": (32, 0),
    "contact": (33, 0),
    "metal1": (34, 0),
    # The pin/label *purpose* of each metal -- NOT the drawing datatype
    # above it. gf180mcu's own LVS deck reads net names only from here
    # (``layers_definitions.lvs``: ``metalN_label = labels(<N>, 10)``, then
    # ``general_connections.lvs``: ``connect(metalN_con, metalN_label)``).
    # A text dropped on the drawing datatype instead is invisible to that
    # connectivity step: the net extracts as an anonymous node under a real
    # LVS run while the geometry stays DRC-clean. Same ``(layer, 10)``
    # convention ``gf180mcu.map`` spells ``MetalN PIN <layer> 10``.
    "metal1_label": (34, 10),
    # Via between metal1 and metal2.
    "via1": (35, 0),
    "metal2": (36, 0),
    "metal2_label": (36, 10),
    # Via between metal2 and metal3.
    "via2": (38, 0),
    # Via between metal3 and metal4.
    "via3": (40, 0),
    # Via between metal4 and metal5.
    "via4": (41, 0),
    "metal3": (42, 0),
    "metal3_label": (42, 10),
    "metal4": (46, 0),
    "metal4_label": (46, 10),
    # Salicide block -- HRES.8/HRES.9/HRES.10.
    "sab": (49, 0),
    # The 5/6 V gate-oxide marker. The LVS deck uses it (with ``v5_xtor``)
    # to tell the 5 V/6 V device flavours from the 3.3 V ones, so a shape
    # here silently changes the SPICE model every device under it extracts
    # as. No 3.3 V block draws it; ``loop_filter`` forbids it by name.
    "dualgate": (55, 0),
    # The high-sheet ("high-Rs") poly-resistor marker. Same name in
    # ``layers_def.drc`` (``get_polygons(62, 0)``) and the LVS deck: it is
    # what separates the ``ppolyf_u_1k/_2k/_3k`` family from the plain
    # 350 ohm/sq ``ppolyf_u`` one, in both decks and in the PDK's own
    # pcells (``res_derivations.lvs``:
    # ``ppolyf_u_layer = pplus.and(poly2).and(sab).and(res_mk)
    # .not_interacting(resistor)``; see DR-009). Unrelated to drawing
    # datatype 62 as it appears in other GDS vocabularies.
    "resistor": (62, 0),
    # The MIM capacitor's top-plate metal (``FuseTop`` in the PDK's own
    # ``draw_cap_mim.py``).
    "fusetop": (75, 0),
    "metal5": (81, 0),
    "metal5_label": (81, 10),
    # Resistor body marker -- HRES.12a/HRES.12b.
    "res_mk": (110, 5),
    # The MIM capacitor's markers (``draw_cap_mim.py``): ``cap_mk`` is the
    # bottom plate, ``mim_l_mk`` the 0.1 um strip along the top plate's
    # bottom edge that says which plate is which.
    "cap_mk": (117, 5),
    "mim_l_mk": (117, 10),
    # ``cap_nmos_03v3`` (the non-``_b`` MOS capacitor): the marker that
    # makes a gate region a capacitor rather than a transistor, and the
    # low-voltage p-well the deck's P2 plate is derived from
    # (``moscap_extraction.lvs``: P1 => nmos_gate_3p3, P2 => lvpwell_con).
    "mos_cap_mk": (166, 5),
    "lvpwell": (204, 0),
}


def subset(*names: str) -> dict[str, tuple[int, int]]:
    """``{name: LAYERS[name]}`` for each of ``names``, in the order given.

    The builder for a block's own ``LAYER``-style table: the names are the
    layers that block draws, and they come out in the order the block has
    always listed them (which fixes its ``klayout.db`` layer-index order,
    hence its GDS byte order). A name absent from :data:`LAYERS` raises
    ``KeyError`` at import time, so a typo in a ``subset(...)`` call fails
    the module's import instead of a draw three levels down. Returns a new
    dict on every call: a module may annotate the table it gets without
    touching :data:`LAYERS` or a sibling's table.
    """
    return {name: LAYERS[name] for name in names}
