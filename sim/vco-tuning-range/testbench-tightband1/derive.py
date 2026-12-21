"""gf180-pll :: vco-tuning-range :: tightband1 :: the campaign reduction, reused verbatim.

This directory is the campaign's one-curve re-run bench, not its main
testbench: the same deck as `testbench/` except for a halved transient
maximum timestep, run so that its band-1 f(Vctrl) curve can be laid beside
the campaign's row for the same point and read as a control (#1059). The
comparison is only a control if both curves are reduced by the same code, so
this module loads `sim/vco-tuning-range/testbench/derive.py` rather than
copying it -- the same cross-directory `load_module` reuse
`sim/period-jitter-band-top` and `sim/reference-spur-band-top` use for their
own sibling campaigns, and for the same reason. The harness confines a
manifest's `derived.module` to its own testbench directory, which is why this
file exists at all; that rule constrains only the file the manifest names,
not what that file loads.

Nothing is redefined here. `derive_point` and `derive_tables` are the
campaign's, unmodified, so `sim/tests/test_vco_tuning_derive.py`'s coverage
of the campaign's reduction covers this bench too, rather than covering a
copy of it.
"""

from __future__ import annotations

import sys
from pathlib import Path

SIM = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SIM))
from harness.derived import load_module  # noqa: E402

_base = load_module(SIM / "vco-tuning-range" / "testbench" / "derive.py")

derive_point = _base.derive_point
derive_tables = _base.derive_tables
