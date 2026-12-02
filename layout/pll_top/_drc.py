"""The one shared home for gf180mcu DRC rule values the ``layout/pll_top/*``
blocks may not disagree about (issue #922).

CO.1 pins the contact size as a minimum *and* a maximum -- 0.22 um square;
gf180mcu contacts are not resizable, so no block can ever be right drawing
any other size. Until this module existed that number was transcribed by
hand six times across the block generators, under three different public
names (``DRC_CONTACT_SIZE_UM``, ``CONTACT_SIZE_UM``, ``CONTACT_UM``), with
no import, no derivation, and no test comparing any two of them -- a typo
in one copy, or a rule revision applied to five of six, would surface only
as a DRC failure on that one block. Named with the same leading-underscore
package-private convention as ``_canvas.py`` (issue #317), the sibling
shared home this module follows. As of issue #1013 the module also pins
CO.7 (contact-to-gate-poly space), CO.8 (poly-contact-to-comp space) and
NP.5a/PP.5a (implant overlap of the gate), under the same
one-literal-definition alias discipline as CO.1. As of issue #1140 it also
pins V1.1/V2.1/V3.1/V4.1 (inter-metal via cut size), the exact structural
twin of CO.1: every via in gf180mcuD is a non-resizable 0.26 um square,
minimum *and* maximum, and that number had likewise been transcribed by
hand -- thirteen times across eight block modules, under four public names
(``DRC_VIA1_SIZE_UM``, ``VIA1_SIZE_UM``, ``VIA2_SIZE_UM``, ``VIA_UM``).

Scope: rule values the PDK fixes *exactly*, only. The per-block chosen
margins above rule minima -- ``VIA_ENCLOSURE_UM`` (0.09 in four modules,
deliberately 0.06 in ``lock_detector/primitives.py``),
``CONTACT_PITCH_UM``, ``CONTACT_ROW_MARGIN_UM``, ``IMPLANT_MARGIN_UM``,
``NWELL_MARGIN_UM`` -- legitimately differ or carry per-block headroom, so
they stay in each block's own module and keep being passed into the shared
``_canvas`` helpers as explicit keyword arguments, exactly that module's
documented design. CO.1 and V*.1 are the constants in that neighbourhood
that are rule values rather than margins, which is why they live here and
the margins do not. Via *spacing* (V1.2a/V2.2a, ``VIA_MIN_SPACE_UM``) is a
minimum with per-block headroom, not a fixed size -- it shares the number
0.26 with the via size but is a different rule, and stays in its block.

Every importing module keeps its own public constant name, bound to the
one definition here -- the same compatibility tactic ``_canvas.py`` used
for ``Canvas``: ``DRC_CONTACT_SIZE_UM`` in ``vco/devices.py`` and
``lock_detector/devices.py``, ``CONTACT_SIZE_UM`` in ``pfd_cp/devgen.py``,
``pfd_cp/rowgen.py`` and ``divider_chain/devgen.py``, ``CONTACT_UM`` in
``loop_filter/primitives.py``; ``VIA1_SIZE_UM``/``VIA2_SIZE_UM`` in
``divider_chain/devgen.py``, ``lock_detector/primitives.py``,
``pfd_cp/rowgen.py``, ``pfd_cp/cp_array.py`` and ``pfd_cp/cp_dumpbuf.py``,
``VIA_UM`` in ``loop_filter/primitives.py`` and ``top_level/route.py``,
``DRC_VIA1_SIZE_UM`` in ``vco/devices.py`` -- so no call site or test
changes.
"""

from __future__ import annotations

#: gf180mcu rule CO.1: contact size, minimum *and* maximum (0.22 um
#: square). Contacts are not resizable, so this is a hard constant, not a
#: derived margin.
CONTACT_SIZE_UM = 0.22

#: gf180mcu rule CO.7: minimum contact-to-gate-poly space (0.15 um).
CONTACT_TO_GATE_POLY_UM = 0.15

#: gf180mcu rule CO.8: minimum poly-contact-to-comp space (0.17 um).
POLY_CONTACT_TO_COMP_UM = 0.17

#: gf180mcu rule NP.5a / PP.5a: minimum implant overlap of the gate (0.23 um).
IMPLANT_GATE_ENCLOSE_UM = 0.23

#: gf180mcu rules V1.1 / V2.1 / V3.1 / V4.1: via cut size, minimum *and*
#: maximum (0.26 um square) for every inter-metal via. Vias are not
#: resizable, so this is a hard constant, not a derived margin -- the same
#: shape of rule as CO.1 above. Via *spacing* (V1.2a/V2.2a) is a different
#: rule that happens to share the number and is not pinned here.
VIA_SIZE_UM = 0.26
