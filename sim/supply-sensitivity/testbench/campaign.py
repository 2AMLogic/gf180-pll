"""The campaign's shared constants: the single source for every ported file.

`sim/supply-sensitivity/testbench/settings.sh` is the legacy declaration of
the operating point, the transient controls and the acceptance thresholds.
The batch-manifest port (#828) reads the same values from Python here, so
``op_points.py``, the three ``derive.py`` modules and the ledger's comparison
script cannot drift from one another.  Every constant names where
``settings.sh`` declares it; a threshold change is a change there first.

This module is imported by sibling testbench directories through
``harness.derived.load_module`` (the cross-directory reuse ``derive.py`` in
``sim/period-jitter`` already relies on), so it must stay importable with no
package context and no simulator.
"""

from __future__ import annotations

#: settings.sh: the operating point.
KFOUT, KN, KFREF = 100e6, 8, 12.5e6
KFOUT2, KFREF2 = 50e6, 6.25e6
KTRIM = 2
N = KN

#: settings.sh window_trim_code_of(): the LDT3:LDT0 code the normative
#: Lock-detector window trim-code rule selects per bundle (KWINTRIM=rule, the
#: campaign default) -- a transcription of lock-window-trim 20260917-185928-8adff3d.
TRIM_CODE = {"ss": 3, "fs": 6, "ff": 11, "typical": 7, "sf": 7}

#: settings.sh: the calibration pre-pass.
KVPRE_D = 0.25
KVPRE_LO, KVPRE_HI = 0.40, 2.95

#: settings.sh: the steady-state late window (seconds).
KWIN_S = 9.6e-6 - 6.4e-6

#: settings.sh: acceptance thresholds, as the campaign declares them TODAY.
ACC_FERR = 1e-3          # |residual fractional frequency error| in lock
ACC_PHI_S = 1e-9         # |static phase error at the PFD inputs|, spec/pll.md's ratified Lock criterion (#394)
ACC_NTOL = 0.01          # |f_out/f_fb - N|
ACC_LOCK_FRAC = 0.90     # LOCK flag level in the late window, fraction of the rail
ACC_PWR_MW = 5.0         # draft power target (placeholder pending #1)
ACC_FDEV_PPM = 1000      # |f_out(vdd) - f_out(3.30 V)| / f_out(3.30 V), ppm

#: The threshold the FROZEN predecessors were judged at, before #394 replaced
#: it: ACC_PHI_FRAC = 0.02 of a reference period (1.6 ns at 12.5 MHz).
ACC_PHI_FRAC_FROZEN = 0.02

#: The first-failure-wins verdict chain of report.sh's supply_steady.csv.
VERDICT_CHAIN = ("ferr", "phi", "N", "fout", "lock", "power")


def frozen_phi_bound(fref: float) -> float:
    """The static-phase bound the frozen records judged at, in seconds."""
    return ACC_PHI_FRAC_FROZEN / fref


def steady_verdict(ferr: float, phi_b: float, nmeas: float, fout: float, lock_lvl: float,
                   p_w: float, vdd: float, n: int, fref: float, phi_bound: float) -> str:
    """report.sh's per-row verdict, first failure wins.

    ``phi_bound`` is ``ACC_PHI_S`` for the campaign's current criterion or
    ``frozen_phi_bound(fref)`` to re-judge a row the way the frozen records
    were judged; every other threshold is the same in both readings.
    """
    if abs(ferr) > ACC_FERR:
        return "FAIL:ferr"
    if abs(phi_b) > phi_bound:
        return "FAIL:phi"
    if abs(nmeas - n) > ACC_NTOL:
        return "FAIL:N"
    if abs(fout - n * fref) / (n * fref) > ACC_FERR:
        return "FAIL:fout"
    if lock_lvl < ACC_LOCK_FRAC * vdd:
        return "FAIL:lock"
    if p_w * 1e3 > ACC_PWR_MW:
        return "FAIL:power"
    return "PASS"


def band_of(params: dict) -> int:
    return (int(params["b2_code"]) << 2) | (int(params["b1_code"]) << 1) | int(params["b0_code"])


def trim_of(params: dict) -> int | str:
    """The LDT3:LDT0 code, or "" for a DUT that predates the trim (no ports)."""
    if "ldt0_code" not in params:
        return ""
    return sum(int(params[f"ldt{i}_code"]) << i for i in range(4))
