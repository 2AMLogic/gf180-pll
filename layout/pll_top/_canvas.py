"""Shared ``klayout.db`` layout/cell wrapper for ``layout/pll_top/*`` submodules
(issue #317).

``lock_detector/primitives.py``, ``vco/primitives.py``, and ``pfd_cp/devgen.py``
each independently defined a byte-for-byte-identical ``Canvas`` dataclass (plus
its ``_r()`` rounding helper) -- acknowledged duplication, not accidental: two
of the three docstrings already cross-referenced each other and this package
as "the same convention". This module gives that convention one shared home.

``klayout.db`` is imported lazily (inside ``__post_init__``), so any caller
that only touches a submodule's plain-Python placement math or ``devices.py``
constants stays importable with no PV environment.

The only real per-module deltas, factored out as class attributes a subclass
overrides rather than constructor arguments (so each submodule's own
``Canvas`` keeps its original single-``top_name``-argument call signature,
e.g. ``Canvas("some_top_cell")``, unchanged for every existing call site and
test):

* ``LAYER`` -- the GDS layer table; differs per submodule (each draws a
  different subset of the PDK's layers, built from the shared table in
  ``_layers.py``).
* ``GRID_UM`` -- an optional manufacturing-grid snap step for ``_u()``.
  ``vco/primitives.py`` and ``loop_filter/primitives.py`` set this (each to
  its own ``devices.LAYOUT_GRID_UM``); everywhere else it stays ``None``
  (no snapping, the original plain micron -> dbu rounding).
* ``PIN_LAYER`` -- the default layer ``pin()`` labels a net on. Every
  submodule but ``pfd_cp/devgen.py`` uses the drawing layer ``"metal1"``;
  ``pfd_cp/devgen.py`` uses ``"metal1_label"`` (34/10), the *purpose* layer
  gf180mcu's own LVS deck actually reads net names from. ``vco/primitives.py``
  additionally exposes a per-call ``layer`` override on ``pin()``, which
  composes with this default: an explicit ``layer=...`` argument wins,
  otherwise ``PIN_LAYER`` applies.

``at()`` (the block-assembly translation ``vco/block.py`` places its five
sub-block generators with, issue #293) lives here rather than in
``vco/primitives.py``, because it is generic placement plumbing rather than a
VCO-specific rule: assembling separately-written sub-block generators into one
flat top cell is what every block-level generator in this package will need.
It costs nothing to inherit -- the offset is ``(0, 0)`` for any caller that
never opens the context manager, so every existing standalone build is
byte-identical.

``bbox_union()``, ``_contact_positions()``, ``_via_square()``, and
``_riser()`` (issue #332, a follow-up to #317/#328's ``Canvas``/``_r()``
consolidation) are free functions rather than ``Canvas`` methods, matching
each submodule's original convention: each was independently re-authored
per ``layout/pll_top/*`` submodule with identical (or, for
``_contact_positions()``, near-identical) bodies. ``_contact_positions()``
and ``_riser()`` take their caller's own CO.1/via/wire-size constants as
explicit keyword arguments rather than hardcoding a shared value here, so
each submodule keeps deriving them from its own
``CONTACT_SIZE_UM``/``CONTACT_PITCH_UM``/``CONTACT_ROW_MARGIN_UM`` /
``VIA1_SIZE_UM``/``VIA2_SIZE_UM``/``VIA_ENCLOSURE_UM``/``METAL3_WIRE_WIDTH_UM``
constants, unchanged.

``v_wire()`` (issue #353, a later follow-up in the same wave) joins them the
same way, with its Metal1 wire width taken as an explicit ``width`` argument
rather than defaulted here: ``METAL1_WIRE_WIDTH_UM`` is 0.28 um in
``pfd_cp/devgen.py``, ``divider_chain/devgen.py``, and ``vco/primitives.py``,
but 0.32 um in ``lock_detector/primitives.py``, so each submodule binds its
own default via ``functools.partial`` at its own call site (already imported
everywhere for ``_contact_positions()``/``_riser()`` above) rather than this
module guessing one value that fits all four.

``pfd_cp/cp_array.py`` and ``pfd_cp/cp_dumpbuf.py`` (issue #666) bind
``_riser()`` with ``use_extra_layers=True`` (their ``devgen.Canvas`` has no
Via1/Metal2/Via2/Metal3 layers, so those are drawn with the shared
``_rect_extra()``/``_EXTRA_LAYER`` below); the drawn geometry is identical to
their earlier per-module copies.

One package riser is *structurally* different from ``_riser()`` and
deliberately stays local, documented at its own definition:

* ``lock_detector/primitives.py``'s -- since issue #322 it moves each
  riser's lane change onto **Metal1** before Via1 (``lane_dx``/``jog_y``,
  driven by that module's ``RiserLanes`` placer and its
  ``Canvas.net()``/``Canvas.via()`` net tagging). That is safe only under
  a module-local invariant -- lock_detector draws no Metal1 shape wider
  than one device pad -- which is **false** for ``divider_chain/devgen.py``
  (``v_wire()``/``h_wire()``/bypass lanes), so the capability must not be
  offered from here: cross-net metal that merges with no via is invisible
  to the DRC deck, which is exactly how issue #322's 114 shorts survived.

``_via_square()``, ``_contact_positions()`` and ``bbox_union()`` are also
shared by ``lock_detector``.

``NetTracks`` (issue #429) joins the same convention: ``divider_chain/devgen.py``,
``pfd_cp/cp_array.py``, ``pfd_cp/cp_dumpbuf.py``, and
``lock_detector/primitives.py`` each independently defined a byte-for-byte
identical Metal2 track-Y allocator class -- two of the four docstrings already
cross-referenced each other as "whose behaviour is identical". Its ``pitch``
default, ``0.75`` um, is what every one of those four modules' own
``METAL2_TRACK_PITCH_UM`` already independently evaluates to (``pfd_cp/rowgen.py``
separately defines an unrelated ``0.8`` for a different helper, not a fifth
value for this one). Unlike ``v_wire()``'s ``width`` below, that default is a
literal here rather than each caller's constant, because all four values agree
and ``NetTracks`` is named in type-annotation and ``:class:`` positions that a
``functools.partial`` re-binding would stop satisfying. The equality is
therefore asserted, not assumed: ``layout/tests/test_canvas_nettracks.py``
fails if any of the four constants (or this default) is changed alone, which
is the propagation the per-module copies used to get for free (issue #432).

``pad_center()`` (issue #475) joins the same convention:
``lock_detector/primitives.py``, ``divider_chain/devgen.py``,
``pfd_cp/cp_dumpbuf.py``, and ``pfd_cp/cp_array.py`` each independently
defined the same one-line box-midpoint helper, byte-for-byte identical in all
four. Each re-exports it under its own original module-level name
(``pad_center = _canvas.pad_center``), so every call site is unchanged --
including the ``from .devgen import pad_center`` importers
``divider_chain/divider_chain.py``, ``divider_chain/div23_cell.py``, and
``divider_chain/dff_tg_3v3.py``, and the ``cp_array.pad_center(...)`` /
``cp_output_stage``/``cp.py`` qualified call sites.

``Conductor``, ``Via``, ``VIA_LAYERS``, ``_TOUCH_EPS``, ``_boxes_touch()``,
``_contains()``, ``shorted_pairs()`` and ``disconnected_nets()`` (issue #364)
join the same convention: ``lock_detector/checks.py`` (issue #322) and
``pfd_cp/rowgen.py`` (issue #300) each independently authored a pure-Python
short/open connectivity check over the same ``(net, layer, x0, y0, x1, y1)``
conductor tuples, and the two bodies stayed byte-for-byte identical (down to
``_TOUCH_EPS``'s value and the ``VIA_LAYERS`` dict literal) ever since --
this module gives that logic, too, one shared home. Both submodules re-export
these names under their own original ``checks.shorted_pairs(...)`` /
``rowgen.shorted_pairs(...)`` call signatures, so no call site (including
``layout/tests/test_lock_detector_layout.py`` and
``layout/tests/test_pfd_layout.py``) changed.

``h_wire()``, ``snap_um()``, ``via1_stack()`` and ``tap_strip()`` (issue
#776) join the same convention, completing what #332/#353/#475/#690/#707
started: the last four small drawing/rounding helpers still re-authored per
``layout/pll_top/*`` submodule moved here.

* ``h_wire()`` -- ``vco/primitives.py`` and ``lock_detector/primitives.py``
  carried byte-identical copies and ``pfd_cp/rowgen.py`` a no-return one;
  like ``v_wire()``, its Metal1 wire width is an explicit ``width``
  argument, each submodule binding its own default via
  ``functools.partial``.
* ``snap_um()`` -- ``vco/devices.py`` and ``loop_filter/devices.py``
  carried byte-identical copies over the same 0.005 um manufacturing grid;
  the grid step is an explicit ``grid_um`` argument so this module never
  guesses one, and each ``devices.py`` binds its own ``LAYOUT_GRID_UM``.
* ``via1_stack()`` -- ``vco/primitives.py`` and
  ``loop_filter/primitives.py`` drew the same via1 + Metal1 + Metal2
  landing-square construction over different DRC constants; like
  ``_contact_positions()``, the sizes and the grid snap are explicit
  keyword arguments each caller binds.
* ``tap_strip()`` -- the rectangular tap band that ``well_tap()`` (issue
  #690's square-tap counterpart here) left behind: ``vco/primitives.py``,
  ``lock_detector/primitives.py``, ``pfd_cp/rowgen.py`` and
  ``loop_filter/primitives.py`` each carried a ~20-30-line copy of the same
  comp / implant / contact / Metal1-pad sequence. The shared body draws all
  of it and returns ``(comp box, Metal1 pad box)``; the per-module copies
  become thin adapters that translate their own public contract on top of
  that result (VCO adds a pin over the comp; lock detector pins over the
  pad; PFD/CP returns the comp box; loop filter returns the Metal1 pad).
  Contact placement is injected as two position callbacks over the comp box
  (a full 2-D grid for VCO and loop filter, a single centered row for lock
  detector and PFD/CP), and each adapter passes its own implant/margin/
  contact-size constants -- the four tap implementations' distinct return
  and net/pin contracts are preserved, not unified. ``net``, when given,
  draws the Metal1 pad inside ``canvas.net(net)`` (the caller's canvas must
  provide that context manager -- ``lock_detector``'s does, for its
  ``RecordingCanvas`` connectivity checks; the bare ``Canvas`` does not,
  and its callers pass ``None``).

``mosfet_horizontal()`` (issue #1138) joins the same convention as the
horizontal-current-flow counterpart of :func:`mosfet` above:
``lock_detector/primitives.py`` and ``pfd_cp/rowgen.py`` each carried a
90-150-line ``mosfet()`` -- the same comp / vertical gate bar / gate tab /
S/D contact columns / implant stack over the same ten device-geometry
constants -- and it was the last duplicated transistor-drawing routine
between them. The shared body draws all of it and returns ``(left_pad,
right_pad, gate_pad, comp_bbox)``; the two per-module copies become thin
adapters that keep their own ``mosfet()`` signature and ``MosfetPorts``
record on top of that result. The copies differed in exactly three
respects, each an optional argument here: lock detector's narrow-device
dog-bone terminals (its ``MUPW``, ``W=0.22u``; PFD/CP has no device below
its uniform-terminal floor and its adapter still refuses one); the Metal1
net tagging lock detector's ``RecordingCanvas`` needs (``net_left`` /
``net_right`` / ``net_gate``, the :func:`tap_strip` ``net`` convention --
``rowgen.Canvas``/``MirrorView`` have no ``net()`` and pass nothing); and
each module's own return record.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, ClassVar, Iterable, Iterator, Sequence

try:
    from . import _layers
except ImportError:  # this module is the flat top-level "_canvas" under
    # layout/tests's sys.path convention (see layout/tests/_env.py): there
    # is no parent package for "." to name.
    import _layers


def _r(v: float) -> float:
    return round(v, 6)


@dataclass
class Canvas:
    """A thin ``klayout.db`` layout/cell wrapper, float-micron coordinates in.

    Subclass and override ``LAYER`` (required -- an empty layer table cannot
    draw anything) and, optionally, ``GRID_UM``/``PIN_LAYER`` to adapt this to
    one submodule's own layer set and grid/pin-labelling convention.
    """

    #: GDS layer table, ``{name: (layer, datatype)}``. Each subclass supplies
    #: its own submodule-specific table.
    LAYER: ClassVar[dict[str, tuple[int, int]]] = {}

    #: Manufacturing-grid snap step in microns for ``_u()``, or ``None`` to
    #: leave coordinates at plain micron->dbu rounding (the default).
    GRID_UM: ClassVar[float | None] = None

    #: Default layer ``pin()`` labels a net on when its own ``layer``
    #: argument is not given.
    PIN_LAYER: ClassVar[str] = "metal1"

    top_name: str
    dbu: float = 0.001  # 1 nm/dbu, matches the PDK's stdcell GDS convention

    def __post_init__(self) -> None:
        import klayout.db as db  # noqa: PLC0415

        self._db = db
        self.layout = db.Layout()
        self.layout.dbu = self.dbu
        self._dbu_per_um = int(round(1.0 / self.dbu))
        self._grid_dbu = int(round(self.GRID_UM / self.dbu)) if self.GRID_UM else None
        self.top = self.layout.create_cell(self.top_name)
        self._layer_index = {name: self.layout.layer(*gds) for name, gds in self.LAYER.items()}
        self.pins: dict[str, list[tuple[float, float, float, float]]] = {}
        self._dx = 0.0
        self._dy = 0.0
        self._pin_scope: dict | None = None

    @contextmanager
    def at(self, dx: float, dy: float) -> Iterator[dict]:
        """Draw everything inside this block translated by ``(dx, dy)``.

        The one mechanism a block assembler (``vco/block.py``) needs to place
        several separately-written sub-block generators into one flat top cell
        without any of them learning about placement: each generator keeps
        computing in its own local coordinates (and stays byte-identically
        correct when built standalone, where the offset is ``(0, 0)``), while
        the assembler chooses where those coordinates land.

        Flat, not hierarchical, deliberately: the assembler's own top-level
        routing has to *merge* with sub-block shapes (a via1 landing on a
        sub-block's own Metal1 pin, a Metal2 track extended past a sub-block's
        boundary), and two shapes that merge into one polygon for DRC must be
        in the same cell -- a cell instance's shapes cannot be grown by the
        parent. Hierarchy would buy compactness and cost exactly the property
        a block's DRC run has to prove.

        Yields a per-scope pin dict, so the assembler can tell *which*
        sub-block a shared net's pin came from (``Canvas.pins`` is a single
        flat registry, and sub-blocks routinely declare the same net).
        Coordinates recorded in both dicts are absolute (post-offset).
        """
        prev = (self._dx, self._dy, self._pin_scope)
        scope: dict[str, list[tuple[float, float, float, float]]] = {}
        self._dx, self._dy, self._pin_scope = dx, dy, scope
        try:
            yield scope
        finally:
            self._dx, self._dy, self._pin_scope = prev

    def _u(self, v: float) -> int:
        """Micron -> database units, optionally snapped to a manufacturing grid.

        Snapping (when ``GRID_UM`` is set) happens here rather than at each
        call site because *derived* coordinates -- a pad midpoint, a bus
        centreline, a device width divided by its finger count -- go
        off-grid routinely, and the PDK's own ``geom.drc`` OFFGRID section
        (``ongrid(0.005)`` per layer) fails every one of them. Snapping is a
        monotone function of the coordinate, so shapes that shared an exact
        edge before still share it after.
        """
        if self._grid_dbu:
            return int(round(v * self._dbu_per_um / self._grid_dbu)) * self._grid_dbu
        return int(round(v * self._dbu_per_um))

    def rect(self, layer: str, x0: float, y0: float, x1: float, y1: float) -> None:
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
        box = self._db.Box(
            self._u(x0 + self._dx),
            self._u(y0 + self._dy),
            self._u(x1 + self._dx),
            self._u(y1 + self._dy),
        )
        self.top.shapes(self._layer_index[layer]).insert(box)

    def label(self, layer: str, text: str, x: float, y: float) -> None:
        self.top.shapes(self._layer_index[layer]).insert(
            self._db.Text(
                text,
                self._db.Trans(self._db.Vector(self._u(x + self._dx), self._u(y + self._dy))),
            )
        )

    def pin(self, net: str, x0: float, y0: float, x1: float, y1: float, layer: str | None = None) -> None:
        """Record a Metal1 (or override-layer) landing pad as a named net pin.

        Labels on ``PIN_LAYER`` unless ``layer`` is given explicitly.

        The recorded box is **absolute** -- ``at()``'s translation applied --
        so an assembler reading ``pins`` back gets coordinates it can route
        to directly. Standalone builds have a zero offset, so this is
        unchanged for every existing caller.
        """
        box = (_r(x0 + self._dx), _r(y0 + self._dy), _r(x1 + self._dx), _r(y1 + self._dy))
        self.pins.setdefault(net, []).append(box)
        if self._pin_scope is not None:
            self._pin_scope.setdefault(net, []).append(box)
        self.label(layer if layer is not None else self.PIN_LAYER, net, (x0 + x1) / 2.0, (y0 + y1) / 2.0)

    def place_cell(self, cell_index: int, x: float, y: float) -> None:
        """Insert a ``CellInstArray`` reference to ``cell_index`` at ``(x, y)`` um.

        The GDS-level half of this package's composition pattern: a block
        generator writes a sub-cell to a scratch GDS, ``layout.read()``s it
        back, resolves its index with ``layout.cell_by_name()``, places one
        or more instances with this method, and then ``top.flatten(-1,
        True)``s them into one flat cell (see ``pfd_cp/block.py``'s module
        docstring, and ``clear_inherited_labels()`` below for the label
        cleanup that has to follow the flatten).

        Takes **microns**, like every other coordinate this class accepts,
        and routes both through ``_u()`` -- so a placement offset obeys the
        same manufacturing-grid policy as the shapes the Canvas draws
        directly. That is the reason this lives here at all (issue #940):
        five call sites previously recomputed ``int(round(1.0 / canvas.dbu))``
        from the public ``dbu`` attribute and inlined the conversion, which
        silently opted them out of ``GRID_UM`` snapping. No ``Canvas``
        subclass that places cells sets ``GRID_UM`` today, so the five were
        equivalent -- but the policy had five places to not be applied, and
        now it has one.

        Composes with ``at()`` the way ``rect()``/``label()``/``pin()`` do,
        so an assembler can place a sub-cell inside a translated scope.
        """
        self.top.insert(
            self._db.CellInstArray(
                cell_index,
                self._db.Trans(self._db.Vector(self._u(x + self._dx), self._u(y + self._dy))),
            )
        )

    def clear_inherited_labels(self, layers: Sequence[str] | None = None) -> int:
        """Delete every *text* on ``layers`` from every cell, and return how
        many were removed.

        Default (``layers=None``): every ``"*_label"`` purpose this canvas's
        own ``LAYER`` table defines -- **not** only ``PIN_LAYER`` (issue
        #453; see "WHY THE DEFAULT COVERS EVERY ``_label`` PURPOSE" below).

        WHY AN ASSEMBLER HAS TO CALL THIS (issue #440)
        ----------------------------------------------
        A sub-block written for its own standalone LVS claim labels its own
        boundary nets with its own *local* port names (``cp_leg_n``'s
        ``EN``/``ENB``/``VBN``/``VCASCN``/``TAIL``, say). Those names are
        only meaningful inside that sub-block's own reference netlist. When
        an assembler composes the sub-block by reading its GDS and calling
        ``top.flatten(-1, True)`` (the pattern ``pfd_cp``'s own
        ``cp_array``/``cp_output_stage``/``cp``/``block`` all use), those
        label *shapes* are flattened in with the geometry -- and gf180mcu's
        LVS deck reads top-level net names straight off them
        (``connect(metal1_con, metal1_label)``). The parent's net then
        extracts under a merged name: the array ties a base leg's ``ENB``
        permanently to the block's ground rail, so that rail extracts as
        ``ENB,VSS`` rather than ``VSS``.

        That is not cosmetic. The deck synthesizes the p-substrate as a
        *global* net named by ``--lvs_sub`` (``VSS`` here -- see
        ``layout/README.md``'s "substrate-net gotcha"), and a global net
        merges into the drawn net that carries **exactly** that name. A net
        named ``ENB,VSS`` is not that name, so the merge silently does not
        happen: every n-channel bulk terminal lands on a net of its own,
        disconnected from the ground rail it is drawn on, and the whole
        block mismatches. ``pfd_cp``'s first block-level LVS run failed this
        way and no other (84 of 93 nets, 69 of 168 devices) -- removing the
        eight inherited ``ENB`` labels alone turned it into a match.

        So the rule this method exists to enforce is: **the level doing the
        assembling owns the net names.** Call it immediately after the
        composing ``flatten()``, before the assembler promotes its own
        boundary pins with :meth:`pin`; the sub-block's own standalone GDS
        (and its own standalone LVS claim) is untouched.

        WHY THE DEFAULT COVERS EVERY ``_label`` PURPOSE (issue #453)
        --------------------------------------------------------------
        The original (issue #440) default cleared only ``PIN_LAYER`` --
        every submodule's own default label purpose, ``"metal1_label"``
        (34/10). That is not the *only* purpose layer gf180mcu's LVS deck
        reads names from: ``pfd_cp``'s own ``UP``/``DN`` boundary pins are
        Metal2 geometry, so ``block.py`` labels them on ``"metal2_label"``
        (36/10, ``connect(metal2_con, metal2_label)``) via ``pin()``'s
        ``layer=`` override -- correctly, for ``pfd_cp``'s own standalone
        claim. A *future* assembler composing ``pfd_cp`` the same
        read-GDS-and-flatten way and calling the bare
        ``clear_inherited_labels()`` would strip the 34/10 texts (the case
        the narrow default covered) but inherit ``pfd_cp``'s two 36/10
        ``UP``/``DN`` texts untouched -- reintroducing exactly #440's bug
        class one level up, in the harder-to-see direction: a label that
        *is* on a purpose layer the deck reads, just not the one the narrow
        default checked. Defaulting to every ``"*_label"``-suffixed key in
        ``LAYER`` closes that: it is the naming convention every submodule's
        own ``LAYER`` table already uses for gf180mcu's LVS-purpose layers
        (``"metal1_label"``, ``"metal2_label"``; see ``pfd_cp/devgen.py``'s
        own ``LAYER`` table comments citing the deck's
        ``layers_definitions.lvs``), so no submodule has to opt in per call
        site. A ``LAYER`` table with no such key (none exist today, but a
        defensive fallback costs nothing) falls back to the original
        ``(PIN_LAYER,)`` behavior instead of silently clearing nothing.
        """
        if layers is not None:
            names = tuple(layers)
        else:
            names = tuple(name for name in self.LAYER if name.endswith("_label"))
            if not names and self.PIN_LAYER in self.LAYER:
                names = (self.PIN_LAYER,)
        removed = 0
        for name in names:
            gds = self.LAYER.get(name)
            if gds is None:
                continue
            index = self.layout.layer(*gds)
            for cell in self.layout.each_cell():
                shapes = cell.shapes(index)
                doomed = [s for s in shapes.each() if s.is_text()]
                for shape in doomed:
                    shapes.erase(shape)
                removed += len(doomed)
        return removed

    def write_gds(self, path) -> None:
        options = self._db.SaveLayoutOptions()
        options.select_cell(self.top.cell_index())
        options.format = "GDS2"
        self.layout.write(str(path), options)


@dataclass
class MosfetPorts:
    """Metal1 landing pads and routing coordinates for one vertical MOSFET."""

    name: str
    kind: str
    x0: float
    x1: float
    y0: float
    y3: float
    bottom_pad: tuple[float, float, float, float]
    top_pad: tuple[float, float, float, float]
    gate_pad: tuple[float, float, float, float]
    gate_y_center: float
    gate_tab_x1: float = 0.0
    gate_tab_x_center: float = 0.0


@dataclass
class LeafCell:
    """The finished-cell record every ``build_stack_cell()``-style generator
    returns: a drawn :class:`Canvas` plus the port/pin/well bookkeeping a
    caller composing several such cells needs, without re-deriving it.

    ``pfd_cp/devgen.py`` and ``divider_chain/devgen.py`` each independently
    defined a byte-for-byte-identical copy of this dataclass (issue #639,
    a follow-up in the same wave as this module's ``Canvas``/``_r()``
    (#317), ``bbox_union()``/``_contact_positions()``/``_via_square()``/
    ``_riser()`` (#332), ``v_wire()`` (#353), ``pad_center()`` (#475), and
    ``NetTracks`` (#429) consolidations).

    ``ports``'s element type is this module's own :class:`MosfetPorts`
    (consolidated here by issue #444; both submodules re-export it).
    """

    canvas: Canvas
    ports: list[MosfetPorts] = field(default_factory=list)
    pins: dict[str, tuple[float, float, float, float]] = field(default_factory=dict)
    nwell_box: tuple[float, float, float, float] | None = None
    footprint: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)

    def write_gds(self, path) -> None:
        self.canvas.write_gds(path)


def bbox_union(boxes: Iterable[tuple[float, float, float, float]]) -> tuple[float, float, float, float]:
    """The smallest axis-aligned box enclosing every box in ``boxes``."""
    boxes = list(boxes)
    return (
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    )


def nwell_over(
    view: Any,
    boxes: Iterable[tuple[float, float, float, float]],
    *,
    margin: float,
) -> tuple[float, float, float, float]:
    """Draw one nwell rectangle on ``view`` (anything with a ``rect()``, i.e. a
    ``Canvas`` or a ``rowgen`` view) enclosing every PMOS comp / ntap box in
    ``boxes``, ``margin`` clear on every side, and return it. ``margin`` is
    each caller's own ``NWELL_MARGIN_UM``.
    """
    x0, y0, x1, y1 = bbox_union(boxes)
    well = (x0 - margin, y0 - margin, x1 + margin, y1 + margin)
    view.rect("nwell", *well)
    return well


def net_x_extent(
    xs: Iterable[float],
    *,
    wire_width: float,
    via2_size: float,
    via_enclosure: float,
) -> tuple[float, float]:
    """The x range one net's drawn Metal2 geometry occupies at its own
    ``track_y``, given every x that net has a riser or a bus end at.

    Not simply the bus rectangle (``x_lo - wire_width/2 .. x_hi +
    wire_width/2``): at each extreme x the widest drawn shape is that riser's
    own Metal2 landing square (``_riser``'s ``via2_size/2 + via_enclosure``),
    which is wider than half the bus wire's width, so taking the wider of the
    two keeps a net's true leftmost/rightmost drawn edge from being
    under-reported. Raises ``ValueError`` when ``xs`` is empty.
    """
    xs = list(xs)
    if not xs:
        raise ValueError("net_x_extent(): no x coordinates")
    half = max(wire_width / 2.0, via2_size / 2.0 + via_enclosure)
    return (min(xs) - half, max(xs) + half)


def check_track_separation(
    track_y: Any,
    extents: Any,
    clearance: float,
) -> None:
    """Raise unless every two nets assigned the *same* ``track_y`` keep at
    least ``clearance`` between their drawn x extents.

    :func:`pack_tracks` produces an assignment with this property by
    construction and calls this on its own output; it is also public because
    the property has to survive the *caller's* own later geometry (e.g.
    ``cp_output_stage.build()`` re-checks the x values its link loop really
    extended each bus to).
    """
    by_track: dict[float, list[str]] = {}
    for net, y in track_y.items():
        by_track.setdefault(round(y, 6), []).append(net)
    for y, nets in sorted(by_track.items()):
        ordered = sorted(nets, key=lambda n: extents[n][0])
        for a, b in zip(ordered, ordered[1:]):
            gap = extents[b][0] - extents[a][1]
            if gap < clearance - 1e-9:
                raise ValueError(
                    f"track packing: nets {a!r} {extents[a]} and {b!r} {extents[b]} share "
                    f"track_y={y} but are only {gap:.3f} um apart; needs >= {clearance}"
                )


def pack_tracks(
    nets: Any,
    base_y: float,
    *,
    pitch: float,
    clearance: float,
    wire_width: float,
    via2_size: float,
    via_enclosure: float,
) -> dict[str, float]:
    """Assign every net in ``nets`` (net -> every x its own Metal2 geometry
    reaches) a ``track_y``, reusing one track across any nets whose extents
    (:func:`net_x_extent`) stay ``clearance`` apart -- the left-edge
    algorithm, optimal for this 1-D placement problem.

    Deterministic: nets are processed in increasing left-edge order with the
    net name as the tie-break, so the same geometry always yields the same
    band. Each submodule binds ``pitch``/``clearance`` and the via/wire
    constants from its own ``METAL2_*``/``VIA*`` values (``clearance`` is
    ``METAL2_TRACK_PITCH_UM - METAL2_WIRE_WIDTH_UM``, the margin
    ``NetTracks`` already keeps between two tracks in y, reused along x).
    """
    extents = {
        net: net_x_extent(xs, wire_width=wire_width, via2_size=via2_size, via_enclosure=via_enclosure)
        for net, xs in nets.items()
    }

    # Left-edge algorithm: place each net on the first track whose
    # most-recent occupant ends early enough to clear this net's own left
    # edge by `clearance`; open a new track only when none does.
    order = sorted(extents, key=lambda n: (extents[n][0], n))
    track_right: list[float] = []
    track_of: dict[str, int] = {}
    for net in order:
        lo, hi = extents[net]
        for i, right in enumerate(track_right):
            if lo >= right + clearance:
                track_right[i] = hi
                track_of[net] = i
                break
        else:
            track_right.append(hi)
            track_of[net] = len(track_right) - 1

    assignment = {net: base_y + i * pitch for net, i in track_of.items()}
    check_track_separation(assignment, extents, clearance)
    return assignment


def pad_center(pad: tuple[float, float, float, float]) -> tuple[float, float]:
    """The centre point of an axis-aligned pad box ``(x0, y0, x1, y1)``."""
    return ((pad[0] + pad[2]) / 2.0, (pad[1] + pad[3]) / 2.0)


def _contact_positions(
    lo: float,
    hi: float,
    *,
    size_um: float,
    pitch_um: float,
    margin_um: float,
    snap: Callable[[float], float] | None = None,
) -> list[float]:
    """Left-edge x (or y) positions for a row of contacts spanning ``[lo, hi]``.

    ``size_um``/``pitch_um``/``margin_um`` are the caller's own CO.1-derived
    contact size, pitch, and row-inset margin, passed explicitly rather than
    hardcoded here -- each submodule keeps deriving them from its own
    ``CONTACT_SIZE_UM``/``CONTACT_PITCH_UM``/``CONTACT_ROW_MARGIN_UM``
    constants, unchanged.

    ``snap``, when given, rounds each returned coordinate (and the
    intermediate ``start`` position) through a manufacturing-grid snap
    function before returning. ``vco/primitives.py`` is the one caller that
    needs this: ``CO.1`` makes 0.22 um the contact's min **and** max size,
    so an off-grid origin whose far edge rounds the other way is a
    0.215/0.225 um contact and a hard violation, not a cosmetic nudge. Every
    other caller passes nothing and keeps the original, unsnapped behavior.
    """
    snap = snap or (lambda v: v)
    usable_lo = lo + margin_um
    usable_hi = hi - margin_um
    span = usable_hi - usable_lo
    if span < size_um:
        center = (lo + hi) / 2.0
        return [snap(center - size_um / 2.0)]
    n = int((span - size_um) // pitch_um) + 1
    n = max(n, 1)
    total = size_um + (n - 1) * pitch_um
    start = snap(usable_lo + (span - total) / 2.0)
    return [snap(start + i * pitch_um) for i in range(n)]


def _via_square(canvas: Canvas, layer: str, x: float, y: float, size: float, enclosure: float) -> float:
    """Draw one square via centered at ``(x, y)`` and return the half-size of
    its enclosing metal landing pad (``size / 2 + enclosure``)."""
    half_v = size / 2.0
    canvas.rect(layer, x - half_v, y - half_v, x + half_v, y + half_v)
    return half_v + enclosure


#: GDS layers for the four routing layers a submodule's own ``Canvas.LAYER``
#: table may not carry (``pfd_cp``'s ``devgen.Canvas`` stops at Metal1). Used
#: by :func:`_rect_extra` / ``_riser(use_extra_layers=True)`` (issue #666).
#: The same gf180mcuD pairs every submodule's own ``LAYER`` table draws from
#: -- see ``_layers.py``.
_EXTRA_LAYER = _layers.subset("via1", "metal2", "via2", "metal3")


def _rect_extra(canvas: Canvas, layer: str, x0: float, y0: float, x1: float, y1: float) -> None:
    """Draw a rectangle on one of :data:`_EXTRA_LAYER`'s layers (not one of
    the canvas's own named layers) directly against the underlying
    ``klayout.db`` objects the canvas already exposes (``.layout``, ``.top``).
    Lazy-imports ``klayout.db`` itself, so this module stays importable with no
    PV environment. The 0.001 um database unit is fixed, as in ``Canvas``.
    """
    import klayout.db as db  # noqa: PLC0415

    idx = canvas.layout.layer(*_EXTRA_LAYER[layer])
    if x1 < x0:
        x0, x1 = x1, x0
    if y1 < y0:
        y0, y1 = y1, y0
    u = lambda v: int(round(v * 1000))  # noqa: E731
    canvas.top.shapes(idx).insert(db.Box(u(x0), u(y0), u(x1), u(y1)))


def _riser(
    canvas: Canvas,
    x: float,
    y_pad: float,
    track_y: float,
    *,
    via1_size_um: float,
    via2_size_um: float,
    via_enclosure_um: float,
    metal3_width_um: float,
    use_extra_layers: bool = False,
) -> None:
    """Metal1 pad -> Via1 -> Metal2 landing -> Via2 -> Metal3 riser -> Via2 -> Metal2 bus landing.

    The long vertical run (from ``y_pad`` to ``track_y``) is drawn entirely
    on Metal3 -- a layer this package's leaf-cell geometry never otherwise
    uses -- so it can freely cross any other net's Metal2 bus without a via
    (no via, no connection, no short: metal on two different layers
    overlapping with no via between them is not a DRC violation in this
    deck).

    ``via1_size_um``/``via2_size_um``/``via_enclosure_um``/``metal3_width_um``
    are the caller's own via/wire-size constants, passed explicitly so each
    submodule keeps deriving them from its own ``VIA1_SIZE_UM`` /
    ``VIA2_SIZE_UM`` / ``VIA_ENCLOSURE_UM`` / ``METAL3_WIRE_WIDTH_UM``
    constants, unchanged.

    The Metal1 landing square under Via1 (sized to fully enclose it, ``V1.3a``)
    is always drawn. ``use_extra_layers`` (default ``False``) is for a caller
    whose ``Canvas.LAYER`` has no Via1/Metal2/Via2/Metal3 entries
    (``pfd_cp``'s ``devgen.Canvas``): those four layers are then drawn with
    :func:`_rect_extra` instead of ``canvas.rect``. Metal1 always goes through
    ``canvas.rect``. The drawn geometry is identical either way.
    """
    draw = _rect_extra if use_extra_layers else (lambda c, layer, *box: c.rect(layer, *box))

    half_m2 = via1_size_um / 2.0 + via_enclosure_um
    canvas.rect("metal1", x - half_m2, y_pad - half_m2, x + half_m2, y_pad + half_m2)
    half_v1 = via1_size_um / 2.0
    draw(canvas, "via1", x - half_v1, y_pad - half_v1, x + half_v1, y_pad + half_v1)
    draw(canvas, "metal2", x - half_m2, y_pad - half_m2, x + half_m2, y_pad + half_m2)

    half_v2 = via2_size_um / 2.0
    half_m3 = half_v2 + via_enclosure_um
    draw(canvas, "via2", x - half_v2, y_pad - half_v2, x + half_v2, y_pad + half_v2)
    draw(canvas, "metal3", x - half_m3, y_pad - half_m3, x + half_m3, y_pad + half_m3)

    half_w = metal3_width_um / 2.0
    draw(canvas, "metal3", x - half_w, min(y_pad, track_y), x + half_w, max(y_pad, track_y))

    draw(canvas, "via2", x - half_v2, track_y - half_v2, x + half_v2, track_y + half_v2)
    draw(canvas, "metal3", x - half_m3, track_y - half_m3, x + half_m3, track_y + half_m3)
    draw(canvas, "metal2", x - half_m3, track_y - half_m3, x + half_m3, track_y + half_m3)


def v_wire(canvas: Canvas, x: float, y0: float, y1: float, width: float) -> tuple:
    """A vertical Metal1 wire segment centered on ``x``, spanning ``[y0, y1]``.

    ``width`` is the caller's own Metal1 minimum-wire-width constant, passed
    explicitly (no default here -- see the module docstring's ``v_wire()``
    note on why 0.28 um/0.32 um can't both be this function's default).
    """
    x0, x1 = x - width / 2.0, x + width / 2.0
    canvas.rect("metal1", x0, y0, x1, y1)
    return (x0, min(y0, y1), x1, max(y0, y1))


def h_wire(canvas: Canvas, x0: float, x1: float, y: float, *, width: float) -> tuple:
    """A horizontal Metal1 wire segment centered on ``y``, spanning ``[x0, x1]``.

    The horizontal counterpart of :func:`v_wire` (issue #776): ``width`` is
    the caller's own Metal1 minimum-wire-width constant, passed explicitly
    for the same reason ``v_wire()``'s is. Reversed endpoints are legal --
    ``Canvas.rect`` normalizes them and the returned box is normalized too,
    so callers that route right-to-left get the same box as left-to-right.
    """
    y0, y1 = y - width / 2.0, y + width / 2.0
    canvas.rect("metal1", x0, y0, x1, y1)
    return (min(x0, x1), y0, max(x0, x1), y1)


def snap_um(v: float, *, grid_um: float) -> float:
    """Round ``v`` to the nearest point of the manufacturing grid ``grid_um``.

    Shared home (issue #776) of the byte-identical rounding helpers
    ``vco/devices.py`` and ``loop_filter/devices.py`` each carried next to
    their own ``LAYOUT_GRID_UM`` constant. The grid step is an explicit
    ``grid_um`` argument -- this module doesn't guess a grid any more than
    ``v_wire()`` guesses a wire width -- and each ``devices.py`` binds its
    own constant: ``snap_um = partial(_canvas.snap_um, grid_um=LAYOUT_GRID_UM)``,
    so every existing ``dev.snap_um(x)`` call site is unchanged.
    """
    return round(round(v / grid_um) * grid_um, 6)


def via1_stack(
    canvas: Canvas,
    x: float,
    y: float,
    *,
    via_size_um: float,
    pad_um: float,
    snap: Callable[[float], float],
) -> tuple[float, float, float, float]:
    """One via1 at ``(x, y)`` with its own Metal1 and Metal2 landing pads.

    Shared home (issue #776) of the construction ``vco/primitives.py`` and
    ``loop_filter/primitives.py`` each carried: one square via plus one
    Metal1 and one Metal2 landing square of side ``pad_um``, centered on the
    via. ``via_size_um``/``pad_um`` are the caller's own DRC-derived via
    size and landing-pad side (each binding keeps its own rule citations):
    VCO passes ``VIA1_SIZE_UM`` and ``VIA1_SIZE_UM + 2*VIA1_METAL_ENCLOSE_UM``
    (= 0.44 um, satisfying V1.3a/V1.4a with real margin and staying at or
    above the 0.34 um width threshold below which the deck's V1.3c/V1.4b
    end-of-line-overlap rules would apply); loop filter passes its
    ``VIA_UM`` and ``METAL_PAD_UM``. ``snap`` is the caller's
    manufacturing-grid snap -- a via's min *and* max size rule (V1.1/V2.1)
    makes an off-grid corner a hard violation, not a cosmetic nudge, so the
    center is snapped explicitly here, same reasoning as
    :func:`_contact_positions`' ``snap``. Returns the landing-pad box.
    """
    x, y = snap(x), snap(y)
    half_v = via_size_um / 2.0
    canvas.rect("via1", x - half_v, y - half_v, x + half_v, y + half_v)
    half_p = pad_um / 2.0
    pad = (x - half_p, y - half_p, x + half_p, y + half_p)
    canvas.rect("metal1", *pad)
    canvas.rect("metal2", *pad)
    return pad


def mosfet(
    canvas: Canvas,
    device: Any,
    x0: float,
    y_bottom: float,
    *,
    sd_overhang_um: float,
    poly_endcap_um: float,
    gate_tab_w_um: float,
    gate_tab_h_um: float,
    gate_tab_overlap_um: float,
    contact_size_um: float,
    contact_pitch_um: float,
    contact_row_margin_um: float,
    metal1_pad_margin_um: float,
    implant_margin_um: float,
    w_um: float | None = None,
    min_sd_width_um: float | None = None,
    dog_bone_setback_um: float = 0.0,
    snap: Callable[[float], float] | None = None,
) -> MosfetPorts:
    """Draw one vertical-current-flow ``nfet_03v3``/``pfet_03v3`` instance.

    ``x0`` and ``y_bottom`` locate the lower left of the source/drain
    footprint. ``w_um`` overrides the channel width for a single finger.
    If the channel is narrower than ``min_sd_width_um``, widen the two
    terminals around it and keep the width transitions ``dog_bone_setback_um``
    away from the gate. ``snap`` rounds the gate contact origin and the
    x positions of the terminal contacts before drawing the contact boxes.

    ``device`` supplies ``name``, ``kind`` (``"nfet"``/``"pfet"``), ``w_um``
    and ``l_um``. Each caller supplies its own DRC-derived margins.
    """
    w = device.w_um if w_um is None else w_um
    sd_w = w if min_sd_width_um is None else max(w, min_sd_width_um)
    implant_layer = "pplus" if device.kind == "pfet" else "nplus"

    x1 = x0 + sd_w
    y1 = y_bottom + sd_overhang_um
    y2 = y1 + device.l_um
    y3 = y2 + sd_overhang_um

    if sd_w > w:
        x_center = x0 + sd_w / 2.0
        ch_x0, ch_x1 = x_center - w / 2.0, x_center + w / 2.0
        narrow_y0 = y1 - dog_bone_setback_um
        narrow_y1 = y2 + dog_bone_setback_um
        canvas.rect("comp", x0, y_bottom, x1, narrow_y0)
        canvas.rect("comp", ch_x0, narrow_y0, ch_x1, narrow_y1)
        canvas.rect("comp", x0, narrow_y1, x1, y3)
    else:
        ch_x0, ch_x1 = x0, x1
        canvas.rect("comp", x0, y_bottom, x1, y3)

    gate_x0 = ch_x0 - poly_endcap_um
    gate_x1 = ch_x1 + poly_endcap_um
    canvas.rect("poly2", gate_x0, y1, gate_x1, y2)

    gate_y_center = (y1 + y2) / 2.0
    tab_x1 = gate_x0 + gate_tab_overlap_um
    tab_x0 = tab_x1 - gate_tab_w_um
    tab_y0 = gate_y_center - gate_tab_h_um / 2.0
    tab_y1 = gate_y_center + gate_tab_h_um / 2.0
    canvas.rect("poly2", tab_x0, tab_y0, tab_x1, tab_y1)

    gate_contact_x0 = tab_x0 + (gate_tab_w_um - contact_size_um) / 2.0
    gate_contact_y0 = tab_y0 + (gate_tab_h_um - contact_size_um) / 2.0
    if snap is not None:
        gate_contact_x0 = snap(gate_contact_x0)
        gate_contact_y0 = snap(gate_contact_y0)
    canvas.rect(
        "contact",
        gate_contact_x0,
        gate_contact_y0,
        gate_contact_x0 + contact_size_um,
        gate_contact_y0 + contact_size_um,
    )
    gate_pad = (
        tab_x0 - metal1_pad_margin_um,
        tab_y0 - metal1_pad_margin_um,
        tab_x1 + metal1_pad_margin_um,
        tab_y1 + metal1_pad_margin_um,
    )
    canvas.rect("metal1", *gate_pad)

    def _terminal_pad(y_outer_edge: float, *, outer_is_max: bool) -> tuple[float, float, float, float]:
        xs = _contact_positions(
            x0,
            x1,
            size_um=contact_size_um,
            pitch_um=contact_pitch_um,
            margin_um=contact_row_margin_um,
            snap=snap,
        )
        if outer_is_max:
            cy1 = y_outer_edge - contact_row_margin_um
            cy0 = cy1 - contact_size_um
        else:
            cy0 = y_outer_edge + contact_row_margin_um
            cy1 = cy0 + contact_size_um
        for cx in xs:
            canvas.rect("contact", cx, cy0, cx + contact_size_um, cy1)
        pad_x0 = min(xs) - metal1_pad_margin_um
        pad_x1 = max(xs) + contact_size_um + metal1_pad_margin_um
        pad_y0 = cy0 - metal1_pad_margin_um
        pad_y1 = cy1 + metal1_pad_margin_um
        canvas.rect("metal1", pad_x0, pad_y0, pad_x1, pad_y1)
        return (pad_x0, pad_y0, pad_x1, pad_y1)

    bottom_pad = _terminal_pad(y_bottom, outer_is_max=False)
    top_pad = _terminal_pad(y3, outer_is_max=True)

    canvas.rect(
        implant_layer,
        x0 - implant_margin_um,
        y_bottom - implant_margin_um,
        x1 + implant_margin_um,
        y3 + implant_margin_um,
    )

    return MosfetPorts(
        name=device.name,
        kind=device.kind,
        x0=x0,
        x1=x1,
        y0=y_bottom,
        y3=y3,
        bottom_pad=bottom_pad,
        top_pad=top_pad,
        gate_pad=gate_pad,
        gate_y_center=gate_y_center,
        gate_tab_x1=tab_x1,
        gate_tab_x_center=(tab_x0 + tab_x1) / 2.0,
    )


def mosfet_horizontal(
    canvas: Any,
    kind: str,
    w_um: float,
    l_um: float,
    x0: float,
    y_center: float,
    *,
    tab_up: bool,
    sd_overhang_um: float,
    poly_endcap_um: float,
    gate_tab_w_um: float,
    gate_tab_h_um: float,
    gate_tab_overlap_um: float,
    contact_size_um: float,
    contact_row_margin_um: float,
    implant_margin_um: float,
    metal1_pad_margin_um: float,
    contact_positions: Callable[[float, float], list[float]],
    min_uniform_term_w_um: float | None = None,
    narrow_term_w_um: float | None = None,
    gate_term_clearance_um: float = 0.0,
    net_left: str | None = None,
    net_right: str | None = None,
    net_gate: str | None = None,
) -> tuple[
    tuple[float, float, float, float],
    tuple[float, float, float, float],
    tuple[float, float, float, float],
    tuple[float, float, float, float],
]:
    """Draw one horizontal-current-flow ``nfet_03v3``/``pfet_03v3`` instance.

    The horizontal counterpart of :func:`mosfet` (issue #1138): current runs
    left to right, the gate is a *vertical* poly bar, ``w_um`` is the comp's
    vertical extent and ``l_um`` its horizontal extent between the two S/D
    terminals. ``x0`` is the comp's left edge and ``y_center`` the row
    centreline every device in a row shares. ``tab_up`` grows the gate's
    contact tab above the gate bar (``True``) or below it (``False``).
    Source is the left terminal and drain the right -- an arbitrary but
    fixed convention; the device is symmetric.

    ``kind`` is ``"nfet"`` or ``"pfet"`` (selects ``nplus``/``pplus`` for
    the implant). The keyword-only ``*_um`` arguments are the caller's own
    DRC-derived geometry constants, passed explicitly so each submodule
    keeps its own copy with its own rule citations (see
    ``lock_detector/primitives.py``'s ``mosfet()`` docstring for the
    per-rule account). ``contact_positions`` places each terminal's contact
    column: it takes the terminal's ``[lo, hi]`` y span and returns contact
    lower-left y positions -- each caller's own ``_contact_positions``
    binding, which is why no contact pitch is an argument here.

    Returns ``(left_pad, right_pad, gate_pad, comp_bbox)``, every box in
    the caller's own coordinates: the three Metal1 pads just drawn and the
    comp's bounding box. Which pads get pinned, and what record wraps them,
    is each caller's contract (the two per-module ``mosfet()`` adapters
    return different ``MosfetPorts`` types), so nothing is pinned here.

    Three things are optional because the two former per-module copies
    differed in exactly those:

    * **Narrow-device dog-bone terminals** -- give both
      ``min_uniform_term_w_um`` and ``narrow_term_w_um`` to enable. Below
      ``min_uniform_term_w_um`` a contact cannot sit inside a comp strip of
      height ``w_um`` with ``contact_row_margin_um`` of enclosure on both
      sides (CO.4), so each S/D terminal's comp is widened to
      ``narrow_term_w_um`` while the gate-crossing segment -- the only part
      of comp the poly gate overlaps, i.e. the width LVS extracts -- stays
      at ``w_um``. A ``gate_term_clearance_um`` shoulder of unwidened comp
      separates the gate edge from the widening, so the wider comp never
      sits flush against the gate's own field-poly slivers. Without both
      arguments the comp is one rectangle at ``w_um`` (and a device too
      narrow for its contact is the caller's to refuse).
    * **Metal1 net tagging** -- ``net_left``/``net_right``/``net_gate``,
      following :func:`tap_strip`'s ``net`` convention: when a net is given
      its Metal1 pad is drawn inside ``canvas.net(net)`` (how
      ``lock_detector``'s ``RecordingCanvas`` connectivity checks learn the
      pad's net -- a no-op on the real canvas), otherwise it is drawn
      plainly, which is all a canvas with no ``net()`` (``pfd_cp``'s
      ``rowgen.Canvas``/``MirrorView``) needs.
    * The return record, built by each adapter.
    """
    if (min_uniform_term_w_um is None) != (narrow_term_w_um is None):
        raise ValueError(
            "mosfet_horizontal(): dog-bone terminals need both min_uniform_term_w_um and narrow_term_w_um"
        )

    implant_layer = "pplus" if kind == "pfet" else "nplus"

    x1 = x0 + sd_overhang_um  # left terminal right edge / gate left edge
    x2 = x1 + l_um  # gate right edge / right terminal left edge
    x3 = x2 + sd_overhang_um  # right terminal right edge

    y_lo = y_center - w_um / 2.0
    y_hi = y_center + w_um / 2.0

    w_term = narrow_term_w_um if (narrow_term_w_um is not None and w_um < min_uniform_term_w_um) else w_um
    y_lo_term = y_center - w_term / 2.0
    y_hi_term = y_center + w_term / 2.0

    # --- comp: a continuous active shape from x0 to x3. The channel is not
    # a gap in comp -- comp runs underneath the gate too; poly2 is drawn *on
    # top of* (overlapping) the middle of this same comp, not abutting a
    # break in it (tgate = poly2.and(comp) must have real area, not a
    # zero-width touch, or no channel is ever actually formed). At uniform
    # height this is one rectangle; for a dog-bone device it is five
    # abutting rectangles -- widened left/right terminal pads at ``w_term``,
    # each separated from the gate-crossing segment (still ``w_um``-tall, so
    # the electrical channel width is unchanged) by an unwidened shoulder
    # ``gate_term_clearance_um`` long, which keeps the terminal's contact
    # enclosure (CO.4) without the widened comp sitting flush against the
    # gate's own field-poly slivers (PL.5a_LV/PL.5b_LV). ---
    if w_term > w_um:
        shoulder_lo = x1 - gate_term_clearance_um
        shoulder_hi = x2 + gate_term_clearance_um
        canvas.rect("comp", x0, y_lo_term, shoulder_lo, y_hi_term)
        canvas.rect("comp", shoulder_lo, y_lo, x1, y_hi)
        canvas.rect("comp", x1, y_lo, x2, y_hi)
        canvas.rect("comp", x2, y_lo, shoulder_hi, y_hi)
        canvas.rect("comp", shoulder_hi, y_lo_term, x3, y_hi_term)
    else:
        canvas.rect("comp", x0, y_lo, x3, y_hi)

    # --- poly2 gate bar (vertical), ending ``poly_endcap_um`` beyond the
    # channel on both sides. ---
    gate_y0 = y_lo - poly_endcap_um
    gate_y1 = y_hi + poly_endcap_um
    canvas.rect("poly2", x1, gate_y0, x2, gate_y1)

    # --- gate contact tab: a field-poly square offset in Y beyond the gate
    # bar's near edge, overlapping it by ``gate_tab_overlap_um`` so the two
    # share real area, and wide/tall enough to enclose a contact regardless
    # of the gate's own L. Its centered contact and grown Metal1 pad. ---
    gate_x_center = (x1 + x2) / 2.0
    if tab_up:
        tab_y0 = gate_y1 - gate_tab_overlap_um
        tab_y1 = tab_y0 + gate_tab_h_um
    else:
        tab_y1 = gate_y0 + gate_tab_overlap_um
        tab_y0 = tab_y1 - gate_tab_h_um
    tab_x0 = gate_x_center - gate_tab_w_um / 2.0
    tab_x1 = gate_x_center + gate_tab_w_um / 2.0
    canvas.rect("poly2", tab_x0, tab_y0, tab_x1, tab_y1)

    gate_contact_x0 = tab_x0 + (gate_tab_w_um - contact_size_um) / 2.0
    gate_contact_y0 = tab_y0 + (gate_tab_h_um - contact_size_um) / 2.0
    canvas.rect(
        "contact",
        gate_contact_x0,
        gate_contact_y0,
        gate_contact_x0 + contact_size_um,
        gate_contact_y0 + contact_size_um,
    )
    gate_pad = (
        tab_x0 - metal1_pad_margin_um,
        tab_y0 - metal1_pad_margin_um,
        tab_x1 + metal1_pad_margin_um,
        tab_y1 + metal1_pad_margin_um,
    )

    def _metal1(net: str | None, pad: tuple[float, float, float, float]) -> None:
        if net is None:
            canvas.rect("metal1", *pad)
        else:
            with canvas.net(net):
                canvas.rect("metal1", *pad)

    _metal1(net_gate, gate_pad)

    # --- S/D contacts: each terminal's column hugs the outer (away-from-gate)
    # edge, so CO.7's contact-to-gate space is satisfied by
    # ``sd_overhang_um`` - ``contact_row_margin_um`` - ``contact_size_um``.
    # The column spans the *terminal's* height (``w_term``), not the
    # channel's. ---
    def _terminal_pad(net: str | None, x_outer_edge: float, *, outer_is_min: bool) -> tuple[float, float, float, float]:
        ys = contact_positions(y_lo_term, y_hi_term)
        if outer_is_min:
            cx0 = x_outer_edge + contact_row_margin_um
            cx1 = cx0 + contact_size_um
        else:
            cx1 = x_outer_edge - contact_row_margin_um
            cx0 = cx1 - contact_size_um
        for cy in ys:
            canvas.rect("contact", cx0, cy, cx1, cy + contact_size_um)
        pad = (
            cx0 - metal1_pad_margin_um,
            min(ys) - metal1_pad_margin_um,
            cx1 + metal1_pad_margin_um,
            max(ys) + contact_size_um + metal1_pad_margin_um,
        )
        _metal1(net, pad)
        return pad

    left_pad = _terminal_pad(net_left, x0, outer_is_min=True)
    right_pad = _terminal_pad(net_right, x3, outer_is_min=False)

    # --- implant covers the whole comp footprint (the wider of the channel
    # and the terminal pads) with margin (satisfies NP.5a/PP.5a's gate
    # enclosure and NP.5b/PP.5b's comp extension at once) ---
    canvas.rect(
        implant_layer,
        x0 - implant_margin_um,
        y_lo_term - implant_margin_um,
        x3 + implant_margin_um,
        y_hi_term + implant_margin_um,
    )

    return left_pad, right_pad, gate_pad, (x0, y_lo_term, x3, y_hi_term)


@dataclass(frozen=True)
class Device:
    """One ``nfet_03v3``/``pfet_03v3`` instance in a :func:`build_stack_cell` column.

    Consolidated here (issue #707); ``pfd_cp/devgen.py`` and
    ``divider_chain/devgen.py`` each carried a copy, the divider's a strict
    superset (the optional trailing ``body_net``), and both re-export this one.

    ``top_net``/``bottom_net`` are this device's two source/drain terminals,
    named for their position in the vertical stack (``top_net`` nearer the
    top of the column). ``gate_net``/``top_net``/``bottom_net`` are plain
    net names -- :func:`build_stack_cell` wires or promotes them purely by
    string equality across the whole device list, so a typo silently creates
    a spurious extra net rather than raising; callers are expected to keep
    ``layout/tests/``-level coverage on their own device tables the way
    ``vco/devices.py``'s own tests do.

    A static CMOS inverter ties both devices' ``gate_net`` to the same string
    (``"A"``). A transmission gate instead gives each device its *own*
    ``gate_net`` while both share ``top_net``/``bottom_net``.

    ``body_net``, when set, names the net this device's body/bulk ties to,
    independent of ``top_net``/``bottom_net``. Leave it ``None`` (the
    default) when the body legitimately *is* the same net as the device's
    own supply-facing diffusion terminal (the common case: an inverter's
    PMOS source is ``VDD``) -- :func:`build_stack_cell` then falls back to
    the convention (topmost pfet's ``top_net`` / bottommost nfet's
    ``bottom_net``). Set it explicitly when the diffusion terminals are
    *not* supply nets (a transmission gate's pass devices): reusing the
    fallback there would wire the tap onto a signal net, an LVS-incorrect
    short rather than a missing label.
    """

    name: str
    kind: str  # "nfet" or "pfet"
    w_um: float
    l_um: float
    gate_net: str
    top_net: str
    bottom_net: str
    body_net: str | None = None


def pad_overlap_x(pad_a: tuple, pad_b: tuple) -> float | None:
    """Center x of the x-overlap of two ``(x0, y0, x1, y1)`` pads, or ``None``."""
    lo = max(pad_a[0], pad_b[0])
    hi = min(pad_a[2], pad_b[2])
    return (lo + hi) / 2.0 if hi > lo else None


def connect_pads(canvas: Canvas, pad_a: tuple, pad_b: tuple, *, wire_width: float) -> None:
    """Wire two Metal1 pads that share an x-overlap with a straight vertical run.

    Every pad a ``build_stack_cell()`` column ever wires (gate tabs, or S/D
    pads of devices sharing the same left-aligned ``x0``) shares a real
    x-overlap by construction, so a single vertical run is always sufficient;
    no dogleg router is needed for the one-column topology supported.
    ``wire_width`` is the caller's own Metal1 wire width (see :func:`v_wire`).
    """
    x = pad_overlap_x(pad_a, pad_b)
    if x is None:
        raise ValueError(
            f"pads {pad_a} and {pad_b} share no x-overlap -- build_stack_cell() "
            "only wires devices left-aligned at a common x0"
        )
    y0 = pad_a[3] if pad_a[3] <= pad_b[1] else pad_b[3]
    y1 = pad_b[1] if pad_a[3] <= pad_b[1] else pad_a[1]
    if y0 > y1:
        y0, y1 = y1, y0
    v_wire(canvas, x, y0, y1, wire_width)


def well_tap(
    canvas: Canvas,
    kind: str,
    x0: float,
    y0: float,
    net: str,
    *,
    tap_size_um: float,
    implant_margin_um: float,
    contact_size_um: float,
    contact_pitch_um: float,
    contact_row_margin_um: float,
    metal1_pad_margin_um: float,
) -> tuple[float, float, float, float]:
    """A small square substrate/n-well tie: comp + implant + contact + Metal1 pad.

    ``kind='n'``: n-well tie (comp + ``nplus``), tied to the PMOS body net.
    ``kind='p'``: substrate tie (comp + ``pplus``), tied to the NMOS body net.
    Returns the drawn Metal1 pad, for the caller to wire to the rest of that
    net. Each family binds its own DRC-derived constants (keyword arguments).

    ``divider_chain/devgen.py`` exposes its binding publicly (as
    ``well_tap``) because a composite macro built from several columns in one
    shared ``Canvas`` draws its own periodic taps directly with it.
    """
    x1 = x0 + tap_size_um
    y1 = y0 + tap_size_um
    canvas.rect("comp", x0, y0, x1, y1)
    implant_layer = "nplus" if kind == "n" else "pplus"
    canvas.rect(
        implant_layer,
        x0 - implant_margin_um,
        y0 - implant_margin_um,
        x1 + implant_margin_um,
        y1 + implant_margin_um,
    )
    xs = _contact_positions(
        x0, x1, size_um=contact_size_um, pitch_um=contact_pitch_um, margin_um=contact_row_margin_um
    )
    ys = _contact_positions(
        y0, y1, size_um=contact_size_um, pitch_um=contact_pitch_um, margin_um=contact_row_margin_um
    )
    for cx in xs:
        for cy in ys:
            canvas.rect("contact", cx, cy, cx + contact_size_um, cy + contact_size_um)
    pad = (
        x0 - metal1_pad_margin_um,
        y0 - metal1_pad_margin_um,
        x1 + metal1_pad_margin_um,
        y1 + metal1_pad_margin_um,
    )
    canvas.rect("metal1", *pad)
    canvas.pin(net, *pad)
    return pad


def tap_strip(
    canvas: Canvas,
    kind: str,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    *,
    implant_margin_um: float,
    contact_size_um: float,
    contact_xs: Callable[[float, float], list[float]],
    contact_ys: Callable[[float, float], list[float]],
    metal1_pad_margin_um: float,
    net: str | None = None,
) -> tuple[tuple[float, float, float, float], tuple[float, float, float, float]]:
    """A rectangular substrate (``kind='p'``) or n-well (``kind='n'``) tap band:
    comp + matching implant + a contact grid + a Metal1 pad. Returns
    ``(comp box, Metal1 pad box)``.

    The rectangular counterpart of :func:`well_tap` (issue #776 -- the
    square tie was consolidated first; the strip-shaped band every family
    uses for guard rings and row taps was left behind in four per-module
    copies). The implant is grown ``implant_margin_um`` around the comp
    (always a legal implant shape on its own when that margin is the
    caller's NP.1/PP.1-derived constant); contacts fill the band wherever
    the caller's position callbacks place them, each drawn
    ``contact_size_um`` square at its returned lower-left corner; the Metal1
    pad is grown ``metal1_pad_margin_um`` around the comp.

    The two position callbacks take the comp box's ``[lo, hi]`` span along
    their own axis and return contact lower-left positions -- typically the
    caller's own :func:`_contact_positions` binding (a full 2-D grid when
    the same binding is passed for both axes, as ``vco/primitives.py`` and
    ``loop_filter/primitives.py`` do) or a single centered row (as
    ``lock_detector/primitives.py`` and ``pfd_cp/rowgen.py`` do). Keeping
    them explicit is what lets one body serve both shapes without this
    module learning any family's constants.

    ``net``, when given, draws the Metal1 pad inside ``canvas.net(net)`` --
    a no-op on the real canvas, but how ``lock_detector``'s
    ``RecordingCanvas`` connectivity checks learn the pad's net (the
    caller's canvas must provide that context manager; the bare
    :class:`Canvas` does not, and callers that don't need it pass
    ``None``). Pin labelling is deliberately *not* done here: the four
    former copies pinned different boxes (or none) and returned different
    boxes, so each module's adapter keeps its own contract on top of this
    result.
    """
    canvas.rect("comp", x0, y0, x1, y1)
    implant_layer = "nplus" if kind == "n" else "pplus"
    canvas.rect(
        implant_layer,
        x0 - implant_margin_um,
        y0 - implant_margin_um,
        x1 + implant_margin_um,
        y1 + implant_margin_um,
    )
    for cx in contact_xs(x0, x1):
        for cy in contact_ys(y0, y1):
            canvas.rect("contact", cx, cy, cx + contact_size_um, cy + contact_size_um)
    pad = (
        x0 - metal1_pad_margin_um,
        y0 - metal1_pad_margin_um,
        x1 + metal1_pad_margin_um,
        y1 + metal1_pad_margin_um,
    )
    if net is None:
        canvas.rect("metal1", *pad)
    else:
        with canvas.net(net):
            canvas.rect("metal1", *pad)
    return (x0, y0, x1, y1), pad


def draw_column(
    canvas: Canvas,
    devices: Sequence[Device],
    x0: float,
    y0: float = 0.0,
    *,
    mosfet: Callable[..., MosfetPorts],
    comp_gap_um: float,
    nwell_to_nmos_gap_um: float,
) -> list[MosfetPorts]:
    """Draw ``devices`` as one left-aligned vertical column, bare -- no net
    wiring, no pin promotion, no well/substrate tap.

    ``devices`` is ordered bottom-to-top. Adjacent same-``kind`` devices get
    ``comp_gap_um`` of clearance; a ``kind`` change (an n-well boundary) gets
    ``nwell_to_nmos_gap_um``. ``mosfet`` is the caller's constant-bound
    :func:`mosfet` (called as ``mosfet(canvas, device, x0, y)``).
    """
    ports: list[MosfetPorts] = []
    y_cursor = y0
    for i, d in enumerate(devices):
        if i > 0:
            gap = nwell_to_nmos_gap_um if d.kind != devices[i - 1].kind else comp_gap_um
            y_cursor += gap
        p = mosfet(canvas, d, x0, y_cursor)
        ports.append(p)
        y_cursor = p.y3
    return ports


def build_stack_cell(
    top_name: str,
    devices: Sequence[Device],
    *,
    x0: float = 0.0,
    add_taps: bool = True,
    bypass_nets: frozenset[str] = frozenset(),
    canvas_factory: Callable[[str], Canvas],
    draw_column: Callable[..., list[MosfetPorts]],
    connect_pads: Callable[[Canvas, tuple, tuple], None],
    well_tap: Callable[[Canvas, str, float, float, str], tuple[float, float, float, float]],
    bypass_wire: Callable[[Canvas, tuple, tuple, float], None] | None = None,
    nwell_margin_um: float,
    tap_gap_um: float,
    tap_size_um: float,
    comp_gap_um: float,
    poly_endcap_um: float,
    metal1_pad_margin_um: float,
    metal1_wire_width_um: float,
    bypass_lane_clearance_um: float = 0.0,
) -> LeafCell:
    """Draw ``devices`` as a single left-aligned vertical column (issue #707).

    The shared core of ``pfd_cp.devgen.build_stack_cell`` and
    ``divider_chain.devgen.build_stack_cell``; each family binds its own
    ``Canvas`` subclass (``canvas_factory`` -- the pin layer differs, so the
    neutral base is never instantiated here), column/pad/tap drawing
    callables and DRC-derived constants. See those wrappers' docstrings for
    the user-facing contract; this module imports neither family.

    Every net named by exactly one device terminal is promoted to a pin;
    every net named by exactly two is wired together -- with
    ``connect_pads`` or, for names in ``bypass_nets`` (requires
    ``bypass_wire``), the clear-lane router at a lane right of every pad.
    A net named by zero or more than two terminals raises ``ValueError``.
    A tap whose net (``Device.body_net``, else the device's own supply-facing
    terminal) differs from that terminal is labelled but not wired to the
    device's S/D pad, so it cannot short the body onto a diffusion net.
    """
    if not devices:
        raise ValueError("build_stack_cell() needs at least one device")

    canvas = canvas_factory(top_name)
    ports = draw_column(canvas, devices, x0)

    # --- net resolution: gate/top/bottom terminals only (well/substrate
    # ties are handled separately, below, and wired onto whichever pad
    # already carries their net). ---
    terminals: dict[str, list[tuple[float, float, float, float]]] = {}
    for d, p in zip(devices, ports):
        terminals.setdefault(d.gate_net, []).append(p.gate_pad)
        terminals.setdefault(d.top_net, []).append(p.top_pad)
        terminals.setdefault(d.bottom_net, []).append(p.bottom_pad)

    pins: dict[str, tuple[float, float, float, float]] = {}
    # The bypass lane sits right of every device's widest drawn Metal1 edge.
    rightmost_edge_um = max(pad[2] for p in ports for pad in (p.gate_pad, p.top_pad, p.bottom_pad))
    lane_x = rightmost_edge_um + bypass_lane_clearance_um + metal1_wire_width_um / 2.0
    used_bypass = False
    for net, pads in terminals.items():
        if len(pads) == 1:
            canvas.pin(net, *pads[0])
            pins[net] = pads[0]
        elif len(pads) == 2:
            if net in bypass_nets and bypass_wire is not None:
                bypass_wire(canvas, pads[0], pads[1], lane_x)
                used_bypass = True
            else:
                connect_pads(canvas, pads[0], pads[1])
        else:
            raise ValueError(
                f"net {net!r} has {len(pads)} device terminals in this stack; "
                "build_stack_cell() only resolves 1- or 2-terminal nets automatically"
            )

    # --- n-well: encloses every pfet device (+ its own tie, added below),
    # with nwell_margin_um clearance past the outermost pfet comp edge. ---
    pfet_ports = [p for p in ports if p.kind == "pfet"]
    nwell_box = None
    if pfet_ports:
        pfet_y0 = min(p.y0 for p in pfet_ports)
        pfet_y1 = max(p.y3 for p in pfet_ports)
        pfet_x1 = max(p.x1 for p in pfet_ports)
        tap_extent = (tap_gap_um + tap_size_um) if add_taps else 0.0
        nwell_box = (
            x0 - nwell_margin_um,
            pfet_y0 - nwell_margin_um,
            pfet_x1 + nwell_margin_um,
            pfet_y1 + tap_extent + nwell_margin_um,
        )
        canvas.rect("nwell", *nwell_box)

    footprint_y0 = min(p.y0 for p in ports)
    footprint_y1 = max(p.y3 for p in ports)
    footprint_x0 = x0 - poly_endcap_um - metal1_pad_margin_um
    footprint_x1 = max(p.x1 for p in ports)
    if nwell_box is not None:
        footprint_x0 = min(footprint_x0, nwell_box[0])
        footprint_x1 = max(footprint_x1, nwell_box[2])
        footprint_y1 = max(footprint_y1, nwell_box[3])
    if used_bypass:
        footprint_x1 = max(footprint_x1, lane_x + metal1_wire_width_um / 2.0)

    if add_taps:
        pfet_ports_top = max(pfet_ports, key=lambda p: p.y3, default=None)
        nfet_ports_bottom = min((p for p in ports if p.kind == "nfet"), key=lambda p: p.y0, default=None)

        if pfet_ports_top is not None:
            d_top = next(d for d, p in zip(devices, ports) if p is pfet_ports_top)
            net = d_top.body_net if d_top.body_net is not None else d_top.top_net
            tap_x0 = pfet_ports_top.x0
            tap_y0 = pfet_ports_top.y3 + tap_gap_um
            tap_pad = well_tap(canvas, "n", tap_x0, tap_y0, net)
            if net == d_top.top_net:
                # Same net as the device's own S/D pad (the common case: an
                # inverter's PMOS source *is* VDD) -- merge them with a
                # Metal1 run so both labels land on one physically-joined
                # shape.
                connect_pads(canvas, pfet_ports_top.top_pad, tap_pad)
            # else: an explicit body_net that differs from top_net (e.g. a
            # transmission gate's pass device, whose top_net is a signal
            # net) -- do NOT wire the tap's pad to the device's own S/D pad;
            # that would short the body-tie net onto the diffusion net.
            # well_tap() already independently labels `net` on the tap's
            # own pad, and the tap's comp sits inside the same continuous
            # n-well as the device (see nwell_box, above), so the body ties
            # correctly through the well itself with no Metal1 needed.
            footprint_y1 = max(footprint_y1, tap_y0 + tap_size_um + nwell_margin_um)

        if nfet_ports_bottom is not None:
            d_bot = next(d for d, p in zip(devices, ports) if p is nfet_ports_bottom)
            net = d_bot.body_net if d_bot.body_net is not None else d_bot.bottom_net
            tap_x0 = nfet_ports_bottom.x0
            tap_y1 = nfet_ports_bottom.y0 - tap_gap_um
            tap_y0 = tap_y1 - tap_size_um
            tap_pad = well_tap(canvas, "p", tap_x0, tap_y0, net)
            if net == d_bot.bottom_net:
                connect_pads(canvas, nfet_ports_bottom.bottom_pad, tap_pad)
            footprint_y0 = min(footprint_y0, tap_y0 - comp_gap_um)

    footprint = (footprint_x0, footprint_y0, footprint_x1, footprint_y1)

    return LeafCell(canvas=canvas, ports=ports, pins=pins, nwell_box=nwell_box, footprint=footprint)


class NetTracks:
    """Hands out a fresh, never-reused Metal2 track_y per net name.

    Because every track is unique (monotonically increasing by ``pitch``),
    two nets' buses can never be closer than the pitch on the Y axis --
    eliminating same-layer Metal2 collisions between different nets by
    construction, independent of each net's Metal2 bus's X extent (see
    ``route_net``/``_riser``'s docstrings).

    ``pitch``'s ``0.75`` um default is what each consuming module's own
    ``METAL2_TRACK_PITCH_UM`` evaluates to -- an equality
    ``layout/tests/test_canvas_nettracks.py`` asserts rather than assumes
    (issue #432). A caller whose Metal2 pitch differs must pass it
    explicitly; the default is not a claim that 0.75 um is safe everywhere.
    """

    def __init__(self, base_y: float, pitch: float = 0.75) -> None:
        self._next_y = base_y
        self._pitch = pitch
        self._assigned: dict[str, float] = {}

    def get(self, net: str) -> float:
        if net not in self._assigned:
            self._assigned[net] = self._next_y
            self._next_y += self._pitch
        return self._assigned[net]


# ---------------------------------------------------------------------------
# Connectivity checks (pure) -- what a DRC deck structurally cannot do
# ---------------------------------------------------------------------------
#
# A DRC deck checks widths, spaces, enclosures and densities. It does not
# check *connectivity*, and the two failure modes below are both invisible to
# it:
#
#   * a short -- two different nets' shapes overlapping on one layer merge
#     into a single polygon that is perfectly legal by every geometric rule;
#   * an open -- a net drawn as two pieces that never touch is likewise
#     legal.
#
# Both are caught by LVS, but LVS needs an extracted netlist and a reference
# netlist. These two functions run on the plain-Python shape model instead,
# so every build of a ``layout/pll_top/*`` block is checked for shorts and
# opens in the unit test suite with no PDK, no KLayout and no run_pv
# invocation. See #322 for the defect this caught (114 cross-net Metal3
# overlaps, 75 of them VDD/VSS, sitting undetected through a DRC-clean,
# merged ``lock_detector`` layout).

#: (net, layer, x0, y0, x1, y1) -- one Metal1/Metal2/Metal3 shape.
Conductor = tuple[str, str, float, float, float, float]
#: (net, "via1" | "via2", x, y) -- where a net changes layer.
Via = tuple[str, str, float, float]

#: Which two metal layers each via kind joins.
VIA_LAYERS = {"via1": ("metal1", "metal2"), "via2": ("metal2", "metal3")}

_TOUCH_EPS = 1e-6


def _boxes_touch(a: Conductor, b: Conductor) -> bool:
    return (
        a[4] >= b[2] - _TOUCH_EPS
        and b[4] >= a[2] - _TOUCH_EPS
        and a[5] >= b[3] - _TOUCH_EPS
        and b[5] >= a[3] - _TOUCH_EPS
    )


def shorted_pairs(conductors: Iterable[Conductor]) -> list[tuple[str, str, str]]:
    """Every ``(net_a, net_b, layer)`` where two different nets overlap.

    A DRC deck cannot see this: two overlapping same-layer shapes from
    different nets merge into one legal polygon. See issue #322, where this
    exact defect (114 cross-net Metal3 overlaps, 75 of them VDD/VSS) sat
    undetected through a DRC-clean, merged ``lock_detector`` layout.
    """
    items = sorted(conductors, key=lambda c: c[2])
    hits: list[tuple[str, str, str]] = []
    for i, a in enumerate(items):
        for b in items[i + 1 :]:
            if b[2] >= a[4]:
                break
            if a[0] == b[0] or a[1] != b[1]:
                continue
            if a[4] > b[2] and b[4] > a[2] and a[5] > b[3] and b[5] > a[3]:
                hits.append((a[0], b[0], a[1]))
    return sorted(set(hits))


def _contains(box: Conductor, x: float, y: float) -> bool:
    return box[2] - _TOUCH_EPS <= x <= box[4] + _TOUCH_EPS and box[3] - _TOUCH_EPS <= y <= box[5] + _TOUCH_EPS


def disconnected_nets(conductors: Iterable[Conductor], vias: Iterable[Via]) -> list[tuple[str, int]]:
    """Every ``(net, piece_count)`` whose shapes do not form one island.

    Two shapes on the same layer are connected when their boxes touch or
    overlap; a via connects a shape on its lower layer to one on its upper
    layer when both contain the via's centre.
    """
    items = list(conductors)
    parent = list(range(len(items)))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    by_net: dict[str, list[int]] = {}
    for i, c in enumerate(items):
        by_net.setdefault(c[0], []).append(i)

    for idxs in by_net.values():
        ordered = sorted(idxs, key=lambda i: items[i][2])
        for n, i in enumerate(ordered):
            for j in ordered[n + 1 :]:
                if items[j][2] > items[i][4] + _TOUCH_EPS:
                    break
                if items[i][1] == items[j][1] and _boxes_touch(items[i], items[j]):
                    union(i, j)

    for net, kind, x, y in vias:
        lower, upper = VIA_LAYERS[kind]
        below = [i for i in by_net.get(net, []) if items[i][1] == lower and _contains(items[i], x, y)]
        above = [i for i in by_net.get(net, []) if items[i][1] == upper and _contains(items[i], x, y)]
        if not below or not above:
            raise ValueError(f"via {kind} for net {net!r} at ({x}, {y}) lands on no {lower}/{upper} shape")
        for i in below:
            for j in above:
                union(i, j)

    return sorted(
        (net, len({find(i) for i in idxs})) for net, idxs in by_net.items() if len({find(i) for i in idxs}) != 1
    )
