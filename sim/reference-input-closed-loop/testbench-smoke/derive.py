"""gf180-pll :: reference-input-closed-loop-smoke :: the campaign's reduction, reused.

The smoke runs sim/reference-input-closed-loop's deck at a 1.5 us window.  It
must reduce that trace with the campaign's OWN code -- ``../testbench/derive.py``
-- so that what the smoke establishes about the trace parser, the crossing
and pairing arithmetic and the stimulus guards is established about the code
the 101 us record will run, not about a copy of it.  This module therefore
loads the sibling file rather than copying it, the same cross-directory
``load_module`` reuse sim/reference-spur-band-top makes of its sibling.

Only ``derive_point`` is re-exported; ``derive_tables`` is the campaign's and
is not declared here, because a six-point smoke has no 65-comparison table to
write and a table of its own would read as a result.
"""

from __future__ import annotations

import sys
from pathlib import Path

SIM = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SIM))
from harness.derived import load_module  # noqa: E402

_base = load_module(SIM / "reference-input-closed-loop" / "testbench" / "derive.py")

derive_point = _base.derive_point
