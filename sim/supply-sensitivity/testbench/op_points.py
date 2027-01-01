#!/usr/bin/env python3
"""Where this campaign's per-point operating parameters come from (#828 port).

`sim/supply-sensitivity` runs each PVT point at its own VCO band code and its
own warm-start control voltage, and -- unlike `sim/period-jitter`, which takes
both from a committed open-loop record -- the control voltage is *calibrated
in loop* before the grid runs: the legacy `run.sh` forces VCTRL at two points
per corner, solves the measured in-loop f(Vctrl) line for the target frequency,
and releases the closed loop there. Under the harness that is two manifests,
because a manifest's parameters are static:

    testbench-vpre/   the calibration itself (two forced-Vctrl phases per
                      point) -> record -> corners/<id>/vctrl_cal.csv
    testbench/        the steady-state grid, released at the solved voltages
    testbench-dyn/    the supply step/ramp deck, likewise

This script is the arithmetic behind both, written down and re-runnable so no
number in any of the three manifests is typed by hand:

    python3 op_points.py --emit-vpre   [--write]   # calibration manifest
    python3 op_points.py --emit-steady --vctrl-cal <corners/<id>/vctrl_cal.csv> [--write]
    python3 op_points.py --emit-dyn    --vctrl-cal <corners/<id>/vctrl_cal.csv> [--write]
    python3 op_points.py --check       --vctrl-cal <...>   # diff tb.json vs this script

``--write`` builds each successor tb.json from its committed tb_manifest.json
and the solved operating points. From the repository root, plan the steady
grid with ``python3 sim/run_corners.py supply-sensitivity --backend batch``.
Plan the step/ramp grid with ``python3 sim/run_corners.py
supply-sensitivity/testbench-dyn --backend batch --subset-reason
"Replay the predecessor's three step/ramp corners at their nominal starting rail."``.
The `rlk` hold profile -- the #395/#405 re-lock campaign -- is planned on its own
with ``--axis prof=rlk``; ``sim/supply-sensitivity/testbench-dyn/README.md``
carries that command in full, its fleet-job count and why each flag is there.

It reads only committed CSV. No simulator, no PDK, no network.

THE FROZEN OPERATING POINT.  The band code per (bundle, temperature) is the
one every predecessor record actually ran, recovered from the `.param` header
of its committed per-corner logs (`f100_*.log` of `20260901-155456-46b92f8`
and `20260920-180604-0f91a9b`).  That table was produced by `run.sh`'s
*retired* mid-window heuristic (DR-025, #511), which differs from the
normative band-selection rule at exactly one cell, `ff`/27 C, where the rule
would pick band 5 and every frozen record ran band 6.  The re-qualification
replays the frozen configuration -- a like-for-like delta against the
predecessor is the point -- and both selectors are computed here so the one
disagreement is printed, not hidden.  The rule-selected `ff`/27 C band-5 cell
remains owed exactly as DR-025 left it; nothing here measures it.

Calibration-manifest methodology clarification: the 100 MHz band at -40 C
is 6 in every bundle except ss, where it is 5. The full-grid predecessor
ran the untrimmed detector, while the trimmed subset commanded codes 7
and 11 (see DR-026 for the trim MSB wiring). Keep the calibration manifest's
bytes for adoption of its banked points: its hash is part of the grid
fingerprint.

The predicted control voltage per (bundle, temperature, supply) is
`run.sh`'s `derive_op_points` arithmetic: linear interpolation of #8's
committed standalone-VCO f(Vctrl) table at the frozen band, with no
extrapolation.  It is only the *starting guess* of the calibration solve --
the loop is released at the solved value, never at this one.

Nothing downstream trusts these numbers to be right.  Every reported quantity
is measured after the loop has closed on its own lock point, and how far the
calibration missed is itself gated per point by the manifests' `ferr` /
`fout` / `nmeas` lock checks.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import campaign  # noqa: E402  -- settings.sh's constants, shared with the derive modules

EXP = HERE.parent
SIM = EXP.parent

#: #8's committed f(Vctrl) table: the source of every predicted control voltage.
VCO_RECORD = "20260731-175947-0a12e6c"
VCO_TUNING = SIM / "vco-tuning-range" / "corners" / VCO_RECORD / "vco_tuning.csv"

#: The predecessor records whose committed log headers freeze the band table.
FROZEN_RECORDS = ("20260901-155456-46b92f8", "20260920-180604-0f91a9b")
FROZEN_LOG_COUNTS = (45, 6)

BUNDLES = ("typical", "ff", "ss", "fs", "sf")
TEMPS = (-40, 27, 125)
SUPPLIES = (2.97, 3.30, 3.63)
SUPPLY_ALIAS = {2.97: "low", 3.30: "nom", 3.63: "high"}
WINDOW_LO, WINDOW_HI = 0.90, 2.70

#: settings.sh: the operating point, the Icp trim, the transient controls.
FOUT, FREF, N = campaign.KFOUT, campaign.KFREF, campaign.KN
FOUT2, FREF2 = campaign.KFOUT2, campaign.KFREF2
KTRIM = campaign.KTRIM
TRIM_CODE = campaign.TRIM_CODE
TSTEP, TMAX = "20n", "100p"
KTSTOP_BASE, KTA, KTB = "12.0u", "6.4u", "9.6u"
KTSTOP_X, KTA_X, KTB_X = "36.8u", "31.2u", "34.4u"

#: settings.sh: the calibration pre-pass window.  Every calibration point runs
#: at the RETRY length -- KVPRE_TB plus 2.4 x the 100 output cycles the deck
#: counts -- so the 100-cycle measurement always fits the transient whether or
#: not the standalone-VCO prediction undershoots.  The measured quantity (100
#: cycles from `tb`) is the same one the nominal window measures when it fits.
KVPRE_D = campaign.KVPRE_D
KVPRE_TA, KVPRE_TB = "0.16u", "0.32u"
KVPRE_RETRY_K = 2.4

#: The step/ramp deck's three corners (run.sh DYN_PICKS and the two settling
#: escalations of #253/#255), each at the 3.30 V warm start of its cell.
DYN_CELLS = (("typical", 27), ("ss", -40), ("ff", 125))

#: The step/ramp hold profiles, each spelled exactly as the shell campaign that
#: introduced it spells it.  `rlk` is `relock_campaign.sh`'s own profile (#395,
#: DR-011 Decision 4, run by #405): the `xhi` high-plateau WINDOW with the hold
#: pushed from 41.1 us to 76.8 us, so the post-step phase tail is measured
#: 71.1 us (7.64 tau) past the end of the step edge instead of 34.4 us
#: (3.70 tau) -- far enough past `lock` re-assertion that the re-lock time is an
#: instant the transient reached rather than an extrapolation.  t_rend and tstop
#: follow t_ramp, preserving that script's 103 mV/us ramp rate and its 8.0 us
#: post-ramp hold, so the ramp and END-plateau measurements stay comparable.
PROFILES = {
    "dflt": dict(t_ramp="16.0u", t_rend="22.4u", tstop="30.4u"),
    "xhi": dict(t_ramp="41.1u", t_rend="47.5u", tstop="55.5u"),
    "xend": dict(t_ramp="41.1u", t_rend="47.5u", tstop="84.3e-6"),
    "rlk": dict(t_ramp="76.8u", t_rend="83.2u", tstop="91.2u"),
}

#: The high-plateau probe window of every escalated profile (run.sh's
#: KD_TA_HI_X / KD_TB_HI_X).  `relock_campaign.sh` pins `rlk` to these same
#: instants deliberately: the profile is then identical to `xhi`/`xend`
#: everywhere before its own t_ramp, so phi07/phi08/ferr_hi must reproduce those
#: of an `xhi`/`xend` row released at the same vctrl0 from the same netlist and
#: PDK -- a reproducibility check the campaign gets for free.
ESCALATED_WINDOW = ("36.9u", "40.1u")

#: How the deck spells the two reference frequencies, as run.sh's KFREF/KFREF2.
FREF_LITERAL = {FREF: "12.5e6", FREF2: "6.25e6"}


def _suffix_seconds(literal: str) -> float:
    """`"12.0u"` -> 1.2e-5; a bare number passes through (run.sh's `sec()`)."""
    value = float(literal.rstrip("unp"))
    return value * {"u": 1e-6, "n": 1e-9, "p": 1e-12}.get(literal[-1], 1.0)


def vpre_tstop_for(fout: float) -> str:
    """run.sh's `vpre_tstop_retry_for`: KVPRE_TB + KVPRE_RETRY_K * 100 / f_out."""
    seconds = _suffix_seconds(KVPRE_TB) + KVPRE_RETRY_K * 100 / fout
    return "%.6gu" % (seconds * 1e6)


# --------------------------------------------------------------------------
# The operating-point table (run.sh's derive_op_points, both selectors).
# --------------------------------------------------------------------------

def _load_curves(target: float) -> dict[tuple[str, int, float, int], float]:
    """Vctrl at `target` for every (bundle, temp, vdd, band) that brackets it."""
    points: dict[tuple[str, int, float, int], list[tuple[float, float]]] = {}
    with VCO_TUNING.open() as handle:
        for row in csv.DictReader(line for line in handle if not line.startswith("#")):
            bundle = row["bundle"]
            if bundle in ("all-slow", "all-fast"):
                continue
            key = (bundle, int(float(row["temp_c"])), float(row["vdd_v"]), int(row["band"]))
            points.setdefault(key, []).append((float(row["vctrl_v"]), float(row["fosc_hz"])))
    solved: dict[tuple[str, int, float, int], float] = {}
    for key, curve in points.items():
        curve.sort()
        for (v1, f1), (v2, f2) in zip(curve, curve[1:]):
            if (f1 - target) * (f2 - target) <= 0 and f1 != f2:
                solved[key] = v1 + (target - f1) * (v2 - v1) / (f2 - f1)
    return solved


def op_table(target: float) -> dict[tuple[str, int], dict]:
    """Per (bundle, temperature): the rule band, the heuristic band, and each
    band's predicted control voltage at the three supplies."""
    solved = _load_curves(target)
    mid = 0.5 * (WINDOW_LO + WINDOW_HI)
    table: dict[tuple[str, int], dict] = {}
    for bundle in BUNDLES:
        for temp in TEMPS:
            rule = heuristic = None
            heuristic_cost = float("inf")
            for band in range(8):
                vctrls = [solved.get((bundle, temp, vdd, band)) for vdd in SUPPLIES]
                if any(v is None or v < WINDOW_LO or v > WINDOW_HI for v in vctrls):
                    continue
                if rule is None:
                    rule = band
                cost = max(abs(v - mid) for v in vctrls)
                if cost < heuristic_cost:
                    heuristic_cost, heuristic = cost, band
            table[(bundle, temp)] = {
                "rule": rule, "heuristic": heuristic,
                "vctrl": {band: [solved.get((bundle, temp, vdd, band)) for vdd in SUPPLIES]
                          for band in range(8)},
            }
    return table


def frozen_band(table: dict[tuple[str, int], dict], target: float, bundle: str, temp: int) -> int:
    """The band the predecessor records ran: the retired heuristic's pick."""
    band = table[(bundle, temp)]["heuristic"]
    if band is None:
        raise SystemExit(f"no band reaches {target:g} Hz at {bundle}/{temp} C in the window")
    return band


def band_params(band: int) -> dict[str, str]:
    """cloop_band_params: b0 = code & 1, b1 = code >> 1, b2 = code >> 2."""
    return {"b0_code": str(band & 1), "b1_code": str((band >> 1) & 1), "b2_code": str((band >> 2) & 1)}


def divider_params(n: int) -> dict[str, str]:
    """cloop_divider_params: one-hot SEL_(k-1) for k = floor(log2 n), residual in P."""
    k, pow2 = 0, 1
    while pow2 * 2 <= n:
        pow2 *= 2
        k += 1
    resid = n - pow2
    out = {f"sel{j}_code": "1" if j == k - 1 else "0" for j in range(6)}
    out.update({f"p{j}_code": "1" if (j < k and (resid >> j) & 1) else "0" for j in range(6)})
    return out


def trim_params(code: int) -> dict[str, str]:
    return {f"ldt{i}_code": str((code >> i) & 1) for i in range(4)}


def static_params(band: int, bundle: str) -> dict[str, str]:
    """Band + Icp trim + rule-selected window trim + N: everything but Vctrl/fref."""
    out = {}
    out.update(band_params(band))
    out.update({"cpb0_code": str(KTRIM & 1), "cpb1_code": str((KTRIM >> 1) & 1)})
    out.update(trim_params(TRIM_CODE[bundle]))
    out.update(divider_params(N))
    return out


def point_id(tag: str, band: int, vctrl: float, suffix: str = "") -> str:
    """`<tag>b<band>vc<value>` with `.` spelled `p`: written out, not derived."""
    return f"{tag}b{band}vc" + ("%.4f" % vctrl).replace(".", "p") + suffix


# --------------------------------------------------------------------------
# The calibration manifest (testbench-vpre/tb.json).
# --------------------------------------------------------------------------

def vpre_points() -> list[dict]:
    """48 calibration points: the 45-point grid at 100 MHz plus typical/27 C at
    50 MHz for the power split, each at its frozen band and predicted Vctrl."""
    rows = []
    for tag, fout, fref, cells in (
        ("f100", FOUT, FREF, [(b, t) for b in BUNDLES for t in TEMPS]),
        ("f050", FOUT2, FREF2, [("typical", 27)]),
    ):
        table = op_table(fout)
        for bundle, temp in cells:
            band = frozen_band(table, fout, bundle, temp)
            for vdd, vpred in zip(SUPPLIES, table[(bundle, temp)]["vctrl"][band]):
                rows.append({
                    "id": point_id(tag, band, vpred), "bundle": bundle, "temp": temp,
                    "vdd": vdd, "band": band, "fref": fref, "fout": fout, "vpred": vpred,
                    "tstop": vpre_tstop_for(fout),
                })
    return rows


def emit_vpre() -> dict:
    rows = vpre_points()
    points = {}
    for row in rows:
        points[row["id"]] = {"params": {
            "fref": FREF_LITERAL[row["fref"]], "nratio": str(N), "vpred": "%.4f" % row["vpred"],
            "tstop": row["tstop"], **static_params(row["band"], row["bundle"]),
        }}
    grid = []
    for row in rows:
        grid.append({
            "description": (
                "%s / %g C / %.2f V at f_out = %g MHz, band %d -- this corner's "
                "warm-start calibration, started at %.4f V, the control voltage VCO record "
                "%s puts this corner's standalone ring at in this band. One block per point "
                "because the band and the start are per point; the 45 f100 blocks are "
                "exactly the mandated PVT matrix, the 3 f050 ones the power split's cells."
                % (row["bundle"], row["temp"], row["vdd"], row["fout"] / 1e6, row["band"],
                   row["vpred"], VCO_RECORD)
            ),
            "corners": [row["bundle"]],
            "temperatures_c": [row["temp"]],
            "supplies": [SUPPLY_ALIAS[row["vdd"]]],
            "axes": {"op": [row["id"]]},
        })
    return {
        "sweeps": {"op": {
            "description": (
                "one operating point per calibration point: the VCO band code the frozen "
                "predecessor records ran (run.sh's retired mid-window heuristic, DR-025), "
                "the rule-selected lock-detector window trim, and `vpred` -- the control "
                "voltage at which sim/vco-tuning-range's committed f(Vctrl) table (record "
                "%s) puts that corner's standalone ring at the target frequency in that "
                "band. op_points.py in sim/supply-sensitivity/testbench/ recomputes all 48 "
                "and diffs them against this manifest. `vpred` only decides where the "
                "solve starts; the two forced phases measure f_out at `vpred` and at "
                "`vpred + %.2f` V and derive.py solves the line for the target."
                % (VCO_RECORD, KVPRE_D)
            ),
            "points": points,
        }},
        "grid": grid,
    }


# --------------------------------------------------------------------------
# The solved warm starts, from a committed calibration record.
# --------------------------------------------------------------------------

class Calibration:
    """A committed calibration record's table, keyed for the lookups below."""

    def __init__(self, path: Path):
        self.path = path
        self.record_id = path.parent.name
        self.rows: dict[tuple[str, int, float, float], dict] = {}
        with path.open() as handle:
            for row in csv.DictReader(line for line in handle if not line.startswith("#")):
                key = (row["bundle"], int(float(row["temp_c"])), float(row["vdd_v"]), float(row["fref_hz"]))
                if row["vctrl_cal_v"] in ("", "nan", "None"):
                    raise SystemExit(f"{path}: {row['corner_id']} has no solved control voltage")
                self.rows[key] = row

    def vctrl(self, bundle: str, temp: int, vdd: float, fref: float) -> float:
        try:
            return float(self.rows[(bundle, temp, vdd, fref)]["vctrl_cal_v"])
        except KeyError:
            raise SystemExit(
                f"{self.record_id} has no {bundle}/{temp} C/{vdd} V/{fref:g} Hz point")


def load_vctrl_cal(path: Path) -> Calibration:
    return Calibration(path)


def solved(cal: Calibration, bundle: str, temp: int, vdd: float, fref: float) -> float:
    return cal.vctrl(bundle, temp, vdd, fref)


# --------------------------------------------------------------------------
# The steady-state manifest (testbench/tb.json).
# --------------------------------------------------------------------------

def steady_points(cal: Calibration) -> list[dict]:
    """45 grid points at 12.0 us, 3 power-split points at 50 MHz, and the four
    36.8 us settling escalations of record 20260920-180604-0f91a9b."""
    table = op_table(FOUT)
    rows = []
    for bundle in BUNDLES:
        for temp in TEMPS:
            band = frozen_band(table, FOUT, bundle, temp)
            for vdd in SUPPLIES:
                vc = solved(cal, bundle, temp, vdd, FREF)
                rows.append({
                    "id": point_id("f100", band, vc, bundle), "bundle": bundle, "temp": temp,
                    "vdd": vdd, "band": band, "fref": FREF, "vctrl0": vc,
                    "tstop": KTSTOP_BASE, "ta": KTA, "tb": KTB,
                    "why": "the mandated PVT matrix at f_out = 100 MHz, released at this corner's solved lock voltage",
                })
    table2 = op_table(FOUT2)
    band2 = frozen_band(table2, FOUT2, "typical", 27)
    for vdd in SUPPLIES:
        vc = solved(cal, "typical", 27, vdd, FREF2)
        rows.append({
            "id": point_id("f050", band2, vc, "typical"), "bundle": "typical", "temp": 27,
            "vdd": vdd, "band": band2, "fref": FREF2, "vctrl0": vc,
            "tstop": KTSTOP_BASE, "ta": KTA, "tb": KTB,
            "why": "the second frequency of the quiescent/dynamic power split: same N, half the reference",
        })
    for bundle, temp, vdd in (("ff", 27, 2.97), ("ff", 27, 3.30), ("typical", -40, 2.97), ("typical", -40, 3.63)):
        band = frozen_band(table, FOUT, bundle, temp)
        vc = solved(cal, bundle, temp, vdd, FREF)
        rows.append({
            "id": point_id("f100", band, vc, bundle + "x368"), "bundle": bundle, "temp": temp,
            "vdd": vdd, "band": band, "fref": FREF, "vctrl0": vc,
            "tstop": KTSTOP_X, "ta": KTA_X, "tb": KTB_X,
            "why": "record 20260920-180604-0f91a9b's 36.8 us settling escalation of this cell, replayed at the same length",
        })
    return rows


def emit_steady(cal: Calibration) -> dict:
    rows = steady_points(cal)
    points = {}
    for row in rows:
        points[row["id"]] = {"params": {
            "fref": FREF_LITERAL[row["fref"]], "nratio": str(N), "vctrl0": "%.4f" % row["vctrl0"],
            "tstop": row["tstop"], "ta": row["ta"], "tb": row["tb"],
            **static_params(row["band"], row["bundle"]),
        }}
    grid = []
    for row in rows:
        grid.append({
            "description": (
                "%s / %g C / %.2f V, band %d, f_ref %g MHz -- %s (released at %.4f V, "
                "this corner's solved in-loop calibration; window %s, probes %s/%s). "
                "One block per point because the band and the release are per point."
                % (row["bundle"], row["temp"], row["vdd"], row["band"], row["fref"] / 1e6,
                   row["why"], row["vctrl0"], row["tstop"], row["ta"], row["tb"])
            ),
            "corners": [row["bundle"]],
            "temperatures_c": [row["temp"]],
            "supplies": [SUPPLY_ALIAS[row["vdd"]]],
            "axes": {"op": [row["id"]]},
        })
    return {
        "sweeps": {"op": {
            "description": (
                "one operating point per steady-state point: the VCO band code the frozen "
                "predecessor records ran, the rule-selected lock-detector window trim, and "
                "`vctrl0` -- the control voltage this corner's own in-loop calibration "
                "(record %s, testbench-vpre) solved for the target frequency, which both "
                "filter nodes are pre-charged to. op_points.py recomputes the band table "
                "from the committed VCO record and the release voltages from that "
                "calibration record, and diffs both against this manifest. The release "
                "only decides where the loop STARTS; the lock checks gate every point."
                % cal.record_id
            ),
            "points": points,
        }},
        "grid": grid,
    }


# --------------------------------------------------------------------------
# The step/ramp manifest (testbench-dyn/tb.json).
# --------------------------------------------------------------------------

def snap(t: float, fref: float) -> float:
    """run.sh `snap()`: the first reference half-period boundary at or after t."""
    period = 1.0 / fref
    tstart = 0.5 * period
    k = int((t - tstart) / period - 0.5 + 0.5)
    return tstart + (max(k, 0) + 0.5) * period


def profile_params(prof: str) -> dict[str, str]:
    """The twelve phase-probe instants of one profile, snapped as run.sh does."""
    prof_params = PROFILES[prof]
    t_step_s = _suffix_seconds("5.6u")
    t_ramp_s, t_rend_s, t_stop_s = (_suffix_seconds(prof_params[k]) for k in ("t_ramp", "t_rend", "tstop"))
    if prof == "dflt":
        ta_hi, tb_hi, p11, p12 = 12.8e-6, 14.4e-6, t_rend_s + 1.6e-6, t_stop_s - 1.6e-6
    elif prof in ("xhi", "rlk"):
        # rlk shares xhi's high-plateau window by construction (ESCALATED_WINDOW)
        # and takes run.sh's derived post-ramp probes, exactly as
        # relock_campaign.sh leaves them: it overrides SIM_DYN_TA_HI/_TB_HI but
        # not SIM_DYN_P11/_P12.
        ta_hi, tb_hi = (_suffix_seconds(v) for v in ESCALATED_WINDOW)
        p11, p12 = t_rend_s + 1.6e-6, t_stop_s - 1.6e-6
    else:  # xend: the #255 post-ramp offsets from the escalated profile's own t_rend
        ta_hi, tb_hi = (_suffix_seconds(v) for v in ESCALATED_WINDOW)
        p11, p12 = t_rend_s + _suffix_seconds(KTA_X), t_rend_s + _suffix_seconds(KTB_X)
    probes = [
        2.4e-6, 4.0e-6,
        t_step_s + 0.32e-6, t_step_s + 1.12e-6, t_step_s + 2.4e-6, t_step_s + 5.6e-6,
        ta_hi, tb_hi,
        t_ramp_s + 2.4e-6, t_rend_s - 0.8e-6,
        p11, p12,
    ]
    out = {
        "v_lo": "3.30", "v_hi": "3.63", "v_end": "2.97",
        "t_step": "5.6u", "t_edge": "100n", "tstep": TSTEP, "tmax": TMAX,
        **{k: prof_params[k] for k in ("t_ramp", "t_rend")},
        "tstop": prof_params["tstop"],
    }
    for index, instant in enumerate(probes, start=1):
        out[f"p{index}"] = "%.12g" % snap(instant, FREF)
    return out


def emit_dyn(cal: Calibration) -> dict:
    cells = {}
    members = []
    table = op_table(FOUT)
    for bundle, temp in DYN_CELLS:
        band = frozen_band(table, FOUT, bundle, temp)
        vc = solved(cal, bundle, temp, 3.30, FREF)
        pid = point_id("f100", band, vc, bundle)
        cells[pid] = {"params": {
            "fref": FREF_LITERAL[FREF], "nratio": str(N), "vctrl0": "%.4f" % vc,
            **static_params(band, bundle),
        }}
        members.append((pid, bundle, temp))
    profiles = {name: {"params": profile_params(name)} for name in PROFILES}
    grid = []
    for pid, bundle, temp in members:
        grid.append({
            "description": (
                "%s / %g C -- one of the three step/ramp corners run.sh names (nominal, the "
                "slow/cold extreme, the fast/hot extreme), at the 3.30 V rail the profile "
                "starts from, released at that cell's solved 3.30 V calibration, on all "
                "four profiles: the default hold, the #253 high-plateau escalation, the "
                "#255 end-plateau escalation and the #395/#405 re-lock hold. One block per "
                "corner because the band and the release are per corner. These three cells "
                "are also exactly the re-lock campaign's scope, so the rlk profile runs at "
                "no cell the campaign did not decide on before the run." % (bundle, temp)
            ),
            "corners": [bundle],
            "temperatures_c": [temp],
            "supplies": ["nom"],
            "axes": {"cell": [pid], "prof": list(PROFILES)},
        })
    return {
        "sweeps": {
            "cell": {
                "description": (
                    "the step/ramp corner's operating point: the band code the frozen "
                    "predecessor ran at that cell, the rule-selected window trim, and "
                    "`vctrl0`, the 3.30 V control voltage calibration record %s solved "
                    "for that cell (op_points.py recomputes it)." % cal.record_id
                ),
                "points": cells,
            },
            "prof": {
                "description": (
                    "the supply profile and its twelve snapped phase probes, exactly as "
                    "run.sh passes them: dflt -- 3.30 -> 3.63 V step at 5.6 us, 3.63 -> "
                    "2.97 V ramp 16.0..22.4 us, hold to 30.4 us, high-plateau window "
                    "12.8..14.4 us; xhi -- the #253 high-plateau escalation, window "
                    "36.9..40.1 us, ramp 41.1..47.5 us, hold to 55.5 us; xend -- the #255 "
                    "end-plateau escalation on the escalated profile, post-ramp probes at "
                    "t_rend + 31.2 / 34.4 us, hold to t_rend + 36.8 us. The predecessor "
                    "escalated a corner only when the shorter hold missed ACC_FERR; the "
                    "batch port cannot branch, so every corner runs every profile and "
                    "derive.py selects each corner's best-resolved row by the same rule. "
                    "rlk -- relock_campaign.sh's re-lock hold (#395 DR-011 Decision 4, run "
                    "by #405): xhi's high-plateau window with the hold pushed to 76.8 us "
                    "(71.1 us, 7.64 tau past the end of the step edge), ramp 76.8..83.2 us "
                    "at the same 103 mV/us, hold to 91.2 us. Its post-ramp window is the "
                    "default t_rend + 1.6 us .. tstop - 1.6 us, so it measures the POST-STEP "
                    "re-lock (derive.py's relock_measurement table) and does NOT supersede "
                    "xend's longer end-plateau reading."
                ),
                "points": profiles,
            },
        },
        "grid": grid,
    }


VPRE_TB_JSON = HERE.parent / "testbench-vpre" / "tb.json"
STEADY_TB_JSON = HERE / "tb.json"
DYN_TB_JSON = HERE.parent / "testbench-dyn" / "tb.json"


def _manifest(path: Path, fragment: dict) -> dict:
    """Use the committed static definitions for both calibrated successors."""
    source = path if path == VPRE_TB_JSON else path.with_name("tb_manifest.json")
    return json.loads(source.read_text()) | fragment


def _check(path: Path, fragment: dict, label: str) -> int:
    """Diff a manifest's sweeps + grid against what this script derives now."""
    if not path.is_file():
        print(f"FAIL: {label}: no manifest at {path}", file=sys.stderr)
        return 1
    manifest = json.loads(path.read_text())
    if path != VPRE_TB_JSON:
        if manifest != _manifest(path, fragment):
            print(f"FAIL: {label}: differs from the static manifest and calibration grid", file=sys.stderr)
            return 1
        print(f"PASS: {label}: matches the static manifest and calibration grid")
        return 0
    bad = 0
    for axis, spec in fragment["sweeps"].items():
        have = (manifest.get("sweeps") or {}).get(axis) or {}
        if list(have.get("points", {})) != list(spec["points"]):
            print(f"FAIL: {label}: sweeps.{axis} point ids differ", file=sys.stderr)
            bad += 1
        for pid, point in spec["points"].items():
            got = have.get("points", {}).get(pid)
            if got != point:
                print(f"FAIL: {label}: {axis}.{pid} params differ: {got} vs {point}", file=sys.stderr)
                bad += 1
    keys = ("corners", "temperatures_c", "supplies", "axes")
    have_g = [{k: b[k] for k in keys} for b in (manifest.get("grid") or [])]
    want_g = [{k: b[k] for k in keys} for b in fragment["grid"]]
    if have_g != want_g:
        print(f"FAIL: {label}: grid blocks differ", file=sys.stderr)
        bad += 1
    if bad == 0:
        print(f"PASS: {label}: sweeps + grid match op_points.py ({len(fragment['grid'])} point(s))")
    return bad


def check_frozen_bands(table: dict) -> int:
    """The heuristic band table must be exactly what the predecessor logs ran."""
    bad = seen = 0
    for record, expected in zip(FROZEN_RECORDS, FROZEN_LOG_COUNTS):
        checked = 0
        for (bundle, temp), row in table.items():
            for vdd in SUPPLIES:
                log = EXP / "corners" / record / f"f100_{bundle}_{temp}c_{vdd:.2f}v.log"
                if not log.is_file():
                    continue
                checked += 1
                header = log.read_text(errors="replace").split("\n.end")[0]
                params = dict(line[len(".param "):].split("=", 1) for line in header.splitlines()
                              if line.startswith(".param ") and "=" in line)
                band = (int(params["b2_code"]) << 2) | (int(params["b1_code"]) << 1) | int(params["b0_code"])
                if band != row["heuristic"]:
                    print(f"FAIL: {log.name} ran band {band}, the heuristic table says "
                          f"{row['heuristic']}", file=sys.stderr)
                    bad += 1
        if checked != expected:
            print(f"FAIL: {record}: checked {checked} of {expected} frozen band logs", file=sys.stderr)
            bad += 1
        seen += checked
    if bad == 0:
        print(f"PASS: the heuristic band table reproduces all {seen} committed predecessor band codes")
    return bad


def rule_disagreements(table: dict) -> list[str]:
    """Cells where the normative band rule and the frozen records disagree."""
    return [f"{bundle}/{temp} C: the band-selection rule picks B{row['rule']}, the frozen "
            f"records ran B{row['heuristic']} (the retired mid-window heuristic, DR-025)"
            for (bundle, temp), row in sorted(table.items()) if row["rule"] != row["heuristic"]]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--emit-vpre", action="store_true",
                        help="emit the calibration manifest's sweeps + grid")
    parser.add_argument("--emit-steady", action="store_true",
                        help="emit the steady manifest's sweeps + grid")
    parser.add_argument("--emit-dyn", action="store_true",
                        help="emit the step/ramp manifest's sweeps + grid")
    parser.add_argument("--check", action="store_true",
                        help="diff all three manifests against this script")
    parser.add_argument("--write", action="store_true",
                        help="write the runnable tb.json manifest (default: print its grid fragment)")
    parser.add_argument("--vctrl-cal", metavar="CSV",
                        help="a calibration record's corners/<id>/vctrl_cal.csv")
    args = parser.parse_args()

    bad = check_frozen_bands(op_table(FOUT))
    for note in rule_disagreements(op_table(FOUT)):
        print(f"note: {note}")

    cal = None
    if args.emit_steady or args.emit_dyn or args.check:
        if not args.vctrl_cal:
            parser.error("--emit-steady/--emit-dyn/--check need --vctrl-cal")
        cal = load_vctrl_cal(Path(args.vctrl_cal))

    fragments = []
    if args.emit_vpre or args.check:
        fragments.append((VPRE_TB_JSON, emit_vpre()))
    if cal:
        if args.emit_steady or args.check:
            fragments.append((STEADY_TB_JSON, emit_steady(cal)))
        if args.emit_dyn or args.check:
            fragments.append((DYN_TB_JSON, emit_dyn(cal)))
    if bad:
        return 1
    for path, fragment in fragments:
        if args.write:
            path.write_text(json.dumps(_manifest(path, fragment), indent=2) + "\n")
        elif not args.check:
            print(json.dumps(fragment, indent=2))
    if args.check:
        for path, fragment in fragments:
            bad += _check(path, fragment, f"{path.parent.name}/{path.name}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
