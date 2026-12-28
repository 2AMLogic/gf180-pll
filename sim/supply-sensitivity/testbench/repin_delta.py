#!/usr/bin/env python3
"""Old-vs-new deltas for the supply-sensitivity re-pin (#828).

    python3 repin_delta.py --steady <record-id-or-dir> --dyn <record-id-or-dir> --cal <record-id> [--markdown]

`sim/lib/record_delta.py` grades one harness record against the record it
supersedes by reading both Markdown records. That does not reach this campaign:
its frozen predecessors were minted by `report.sh`, in its own CSV shapes, not
the harness's. This script does the same job on both sides' *derived tables*:

- the OLD side is not read from the legacy CSVs but rebuilt: every committed
  per-corner log of the frozen records is replayed through the ported
  reductions (`testbench/derive.py`, `testbench-dyn/derive.py`), which
  `sim/tests/test_supply_sensitivity_port.py` holds to the committed legacy CSVs
  digit for digit. Both sides therefore come out in one column vocabulary, and
  a column can only be compared because the same code computed it twice.
- the NEW side is read from the successor records' committed `corners/<id>/*.csv`.

With ``--markdown`` it prints the ledger section's delta tables and verdict
flips; `sim/tests/test_repin_deltas_closed_loop.py` asserts that what
`sim/REPIN-DELTAS-f6eeac7-closed-loop.md` prints is what this prints, so no
number in the ledger is typed by hand.

It reads only committed files. No simulator, no PDK, no network.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from math import isfinite
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
SIM = EXP.parent
sys.path.insert(0, str(SIM))
sys.path.insert(0, str(SIM.parent / "lib"))

from checklib.spice import instance_nodes, join_continuations  # noqa: E402
from harness.derived import JoinTable, load_module  # noqa: E402
from harness.runner import parse_measurements  # noqa: E402

steady = load_module(HERE / "derive.py")
campaign = load_module(HERE / "campaign.py")
crossing_levels = load_module(HERE / "crossing_levels.py")
dyn = load_module(EXP / "testbench-dyn" / "derive.py")

FROZEN = "20260901-155456-46b92f8"
FROZEN_TRIMMED = "20260920-180604-0f91a9b"
LD_RAW = SIM / "lock-detector" / "corners" / "20260919-002812-1b12179" / "raw_measures.csv"

#: Both sides carry the verdict word twice -- at the static-phase threshold the
#: original full grid was judged at (0.02 of a reference period; the committed
#: legacy `verdict` column, `verdict_frozen_phi` once rebuilt) and at today's
#: ratified 1 ns bound (`verdict`). The like-for-like pairing, in which a flip
#: is a measurement change rather than #394's threshold, depends on the record.
VERDICT_PAIR = ("verdict_frozen_phi", "verdict_frozen_phi")
TODAY_PAIR = ("verdict", "verdict")

POWER_LIMIT_W = campaign.ACC_PWR_MW / 1000
FDEV_LIMIT = f"min=-{campaign.ACC_FDEV_PPM}, max={campaign.ACC_FDEV_PPM} ppm"

#: measurement -> (group, stated limit or None). Limits are the campaign's own
#: (settings.sh); the static-phase bound is quoted at both readings.
STEADY_MEASURES = (
    ("fout_hz", "lock", "min=99.9e6, max=100.1e6 (abs(ferr_out) <= 1e-3)"),
    ("fdev_ppm", "lock", FDEV_LIMIT),
    ("ferr", "lock", "min=-1e-3, max=1e-3"),
    ("phi_b_s", "lock", "min=-1e-9, max=1e-9 (frozen: +-1.6e-9)"),
    ("nmeas", "lock", "min=7.99, max=8.01"),
    ("lock_lvl_v", "lock", "min=0.9*VDD"),
    ("skew_s", "phase-mechanism", None),
    ("skew_spread_s", "phase-mechanism", None),
    ("wup_s", "phase-mechanism", None),
    ("wdn_s", "phase-mechanism", None),
    ("vctrl_avg_v", "control-node", None),
    ("vctrl_min_v", "control-node", "min=0.9 (ripple peak)"),
    ("vctrl_max_v", "control-node", "max=2.7 (ripple peak)"),
    ("i_core_a", "power", None),
    ("i_vco_a", "power", None),
    ("i_div_a", "power", None),
    ("p_tot_w", "power", f"max={POWER_LIMIT_W:g} W ({campaign.ACC_PWR_MW:g} mW draft target)"),
)
SPLIT_MEASURES = ("i_at_100mhz_a", "i_at_50mhz_a", "i_quiescent_a", "i_dynamic_a",
                  "p_quiescent_w", "p_dynamic_w")
TRIMMED_MEASURES = tuple((name, group, "min=-1e-9, max=1e-9" if name == "phi_b_s" else limit)
                         for name, group, limit in STEADY_MEASURES)
WINDOW_MEASURES = (("travel_v", "max=1.2 (Budget 2, DR-037; superseded 0.6 reported)"),
                   ("dvctrl_dvdd", None), ("ripple_min_v", None), ("ripple_max_v", None),
                   ("margin_mv", None), ("fdev_hi_ppm", FDEV_LIMIT))
DYN_MEASURES = tuple(
    [(f"phi{i:02d}", None) for i in range(1, 13)]
    + [("ferr_lo", "min=-1e-3, max=1e-3"), ("ferr_hi", "min=-1e-3, max=1e-3"),
       ("ferr_end", "min=-1e-3, max=1e-3"), ("fout_lo", None), ("fout_hi", None), ("fout_end", None),
       ("fout_s", None), ("fout_r", None),
       ("vc_lo", None), ("vc_hi", None), ("vc_end", None), ("vc_smax", None), ("vc_smin", None),
       ("vc_rmax", None), ("vc_rmin", None), ("vc_all_max", None), ("vc_all_min", None),
       ("lock_lo", None), ("lock_stp", None), ("lock_hi", None), ("lock_rmp", None), ("lock_end", None),
       ("lock_min", None)]
    + [f"{d}_{p}" for p in ("lo", "hi", "end") for d in ("i_core", "i_vco", "i_div")]
)


# --------------------------------------------------------------------------
# reading both sides
# --------------------------------------------------------------------------

def _csv(path: Path) -> list[dict[str, str]]:
    with path.open() as handle:
        return list(csv.DictReader(line for line in handle if not line.startswith("#")))


def _rows(tables, name) -> list[dict[str, str]]:
    table = next(t for t in tables if t.name == name)
    return [dict(zip(table.columns, row)) for row in table.rows]


def _legacy_names(deck: str) -> tuple[str, ...]:
    return tuple(re.findall(r"^\.meas tran (\w+)", (HERE / deck).read_text(), flags=re.MULTILINE))


def _bundle_of(text: str) -> str:
    libs = [lib for lib in re.findall(r'sm141064\.ngspice" (\S+)', text)
            if lib not in ("res_typical", "moscap_typical", "mimcap_typical")]
    return libs[0] if libs else "typical"


def _header_params(log: Path) -> dict[str, str]:
    header = log.read_text(errors="replace").split("\n.end")[0]
    return dict(line[len(".param "):].split("=", 1) for line in header.splitlines()
                if line.startswith(".param ") and "=" in line)


def _legacy_point(log: Path, names: tuple[str, ...]) -> SimpleNamespace:
    text = log.read_text(errors="replace")
    params = _header_params(log)
    return SimpleNamespace(
        corner=_bundle_of(text), corner_id=log.stem, temp_c=int(float(params["sim_temp"])),
        vdd=float(params["vsup"]), axes={}, params=params,
        measurements=parse_measurements(text, list(names)),
    )


def _ld_join() -> dict[str, JoinTable]:
    rows = _csv(LD_RAW)
    return {"ld_raw": JoinTable(alias="ld_raw", path=LD_RAW, columns=tuple(rows[0]), rows=tuple(rows))}


def _run_view(points) -> SimpleNamespace:
    joins = _ld_join()
    return SimpleNamespace(points=tuple(points), failed_points=(), joins=joins, join=joins.__getitem__)


def trimmed_deviations(rows: list[dict]) -> list[dict]:
    """Reference each frequency to the nominal hold published for its cell.

    The frozen CSV selects the hold. Each side supplies its own measured fout.
    """
    published = _csv(EXP / "corners" / FROZEN_TRIMMED / "supply_steady.csv")
    holds = {(r["bundle"], r["temp_c"]): steady._seconds(r["tstop"])
             for r in published if r["vdd_v"] == "3.30"}
    nominal = {(r["bundle"], r["temp_c"]): float(r["fout_hz"]) for r in rows
               if r["vdd_v"] == "3.30" and steady._seconds(r["tstop"]) == holds.get((r["bundle"], r["temp_c"]))}
    adjusted = []
    for row in rows:
        ref = nominal.get((row["bundle"], row["temp_c"]))
        ppm = str((float(row["fout_hz"]) - ref) / ref * 1e6) if ref else "nan"
        adjusted.append(dict(row, fdev_ppm=ppm))
    return adjusted


def legacy_tables(record: str = FROZEN, logs: str = "f*_*.log") -> dict[str, list[dict[str, str]]]:
    """The frozen record's tables, rebuilt from its committed logs."""
    names = _legacy_names("tb_supply_lock.sp")
    points = [_legacy_point(log, names) for log in sorted(EXP.joinpath("corners", record).glob(logs))]
    tables = {t.name: _rows([t], t.name) for t in steady.derive_tables(_run_view(points))}
    if record == FROZEN_TRIMMED:
        tables["supply_steady"] = trimmed_deviations(tables["supply_steady"])
    return tables


def legacy_dyn_rows() -> dict[tuple[str, str], dict]:
    """(bundle, temp) -> {profile: row} from the frozen dyn logs, in the
    successor table's column vocabulary. A corner's best-resolved row is its
    longest hold (run.sh's rule), which is what report.sh's supply_dynamic.csv
    printed one row per corner for."""
    names = _legacy_names("tb_supply_dyn.sp")
    out: dict[tuple[str, str], dict] = {}
    for prefix, prof in (("dyn", "dflt"), ("dynx", "xhi"), ("dynend", "xend")):
        for log in sorted(EXP.joinpath("corners", FROZEN).glob(f"{prefix}_*.log")):
            text = log.read_text(errors="replace")
            params = _header_params(log)
            key = (_bundle_of(text), "%g" % int(float(params["sim_temp"])))
            row = parse_measurements(text, list(names))
            row.update({"prof": prof, "vctrl0_v": params["vctrl0"],
                        **{name: params[name] for name in dyn.WINDOW_FIELDS}})
            row["row_verdict"] = dyn.row_verdict(row)
            out.setdefault(key, {})[prof] = row
    return out


def legacy_dyn_best() -> dict[tuple[str, str], dict]:
    best = {}
    for key, profiles in legacy_dyn_rows().items():
        prof = max(profiles, key=lambda p: dyn.PROF_RANK[p])
        row = dict(profiles[prof])
        # the legacy column names fout_s / fout_r carried: fout_step / fout_ramp
        row["fout_s"], row["fout_r"] = row.get("fout_s"), row.get("fout_r")
        best[key] = row
    return best


STEADY_TABLES = ("supply_steady", "vctrl_window", "power_split", "window_crossing")
DYNAMIC_TABLES = ("supply_dynamic",)


def record_folder(record: str) -> Path:
    folder = Path(record)
    return folder if folder.is_dir() else EXP / "corners" / record


def new_tables(record: str, tables=STEADY_TABLES) -> dict[str, list[dict[str, str]]]:
    folder = record_folder(record)
    return {name: _csv(folder / f"{name}.csv") for name in tables}


# --------------------------------------------------------------------------
# comparing
# --------------------------------------------------------------------------

def _num(value):
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if isfinite(parsed) else None


def _fmt(x: float) -> str:
    """record_delta.py's number format, so the ledger reads alike throughout."""
    return "%.6g" % x


def key_label(key: tuple) -> str:
    """Format a PVT key. Supply and settling window are optional."""
    bundle, temp, *rest = key
    label = f"{bundle}_{temp}c"
    if rest:
        label += f"_{float(rest[0]):.2f}v"
    if len(rest) == 2:
        label += f" ({rest[1]})"
    return label


def compare(old: dict[tuple, dict], new: dict[tuple, dict], measures, label, *, format_key=key_label) -> dict:
    """Per measurement over the shared keys: ranges, largest absolute and
    relative changes (each tracked independently), and the worst corner."""
    shared = sorted(set(old) & set(new))
    rows = []
    for measure in measures:
        if isinstance(measure, tuple) and len(measure) == 3:
            name, _group, limit = measure
        elif isinstance(measure, tuple):
            name, limit = measure
        else:
            name, limit = measure, None
        pairs = [(_num(old[k].get(name)), _num(new[k].get(name)), k) for k in shared]
        pairs = [(a, b, k) for a, b, k in pairs if a is not None and b is not None]
        if not pairs:
            continue
        max_abs, max_rel, worst_abs, worst_rel = 0.0, 0.0, pairs[0][2], pairs[0][2]
        for a, b, k in pairs:
            delta = abs(b - a)
            if delta >= max_abs:
                max_abs, worst_abs = delta, k
            rel = delta / abs(a) * 100 if a != 0 else 0.0
            if rel >= max_rel:
                max_rel, worst_rel = rel, k
        worst = worst_rel if max_rel > 0 else worst_abs
        rows.append({
            "measurement": name, "limit": limit or "—",
            "old_min": min(a for a, _b, _k in pairs), "old_max": max(a for a, _b, _k in pairs),
            "new_min": min(b for _a, b, _k in pairs), "new_max": max(b for _a, b, _k in pairs),
            "max_abs": max_abs, "max_rel": max_rel, "worst": format_key(worst),
        })
    return {"label": label, "rows": rows, "n": len(shared)}


def verdict_flips(old: dict[tuple, dict], new: dict[tuple, dict], old_col: str, new_col: str,
                  new_today: str | None = None) -> list[tuple[str, str, str, str]]:
    """(corner, old verdict, new verdict, new verdict at today's criteria)."""
    out = []
    for key in sorted(set(old) & set(new)):
        before, after = old[key].get(old_col), new[key].get(new_col)
        if before != after:
            out.append((key_label(key), before, after, new[key].get(new_today, "") if new_today else ""))
    return out


def steady_side(rows, window: str = "base") -> dict[tuple, dict]:
    return {(r["bundle"], r["temp_c"], r["vdd_v"]): r for r in rows if r.get("window", "base") == window}


def _limit_crossing(key: tuple, old: dict, new: dict, name: str, limit: str, over) -> dict | None:
    before, after = _num(old.get(name)), _num(new.get(name))
    if before is None or after is None:
        return None
    was_over, is_over = over(before), over(after)
    if was_over == is_over:
        return None
    return {"corner": key_label(key), "measurement": name, "limit": limit,
            "old": before, "new": after,
            "old_verdict": "FAIL" if was_over else "PASS",
            "new_verdict": "FAIL" if is_over else "PASS"}


def steady_limit_crossings(old: dict, new: dict, *, frozen_phase: bool = True) -> list[dict]:
    """Grade each steady-state limit even when an earlier check failed."""
    crossings = []
    for key in sorted(old.keys() & new.keys()):
        lock_min = campaign.ACC_LOCK_FRAC * float(key[2])
        checks = [
            ("p_tot_w", f"<= {POWER_LIMIT_W:g} W", lambda v: v * 1e3 > campaign.ACC_PWR_MW),
            ("fdev_ppm", f"abs <= {campaign.ACC_FDEV_PPM} ppm", lambda v: abs(v) > campaign.ACC_FDEV_PPM),
            ("ferr", f"abs <= {campaign.ACC_FERR:g}", lambda v: abs(v) > campaign.ACC_FERR),
            ("phi_b_s", f"abs <= {campaign.ACC_PHI_S:g} s (ratified)", lambda v: abs(v) > campaign.ACC_PHI_S),
            ("nmeas", f"{campaign.KN - campaign.ACC_NTOL:g}..{campaign.KN + campaign.ACC_NTOL:g}",
             lambda v: abs(v - campaign.KN) > campaign.ACC_NTOL),
            ("fout_hz", f"{campaign.KFOUT * (1 - campaign.ACC_FERR) / 1e6:g}.."
             f"{campaign.KFOUT * (1 + campaign.ACC_FERR) / 1e6:g} MHz",
             lambda v: abs(v - campaign.KFOUT) / campaign.KFOUT > campaign.ACC_FERR),
            ("lock_lvl_v", f">= {lock_min:g} V", lambda v: v < lock_min),
            ("vctrl_min_v", f">= {steady.ACC_VCTRL_LO:g} V", lambda v: v < steady.ACC_VCTRL_LO),
            ("vctrl_max_v", f"<= {steady.ACC_VCTRL_HI:g} V", lambda v: v > steady.ACC_VCTRL_HI),
        ]
        if frozen_phase:
            frozen_bound = campaign.frozen_phi_bound(campaign.KFREF)
            checks.append(("phi_b_s", f"abs <= {frozen_bound:g} s (frozen)", lambda v: abs(v) > frozen_bound))
        for name, limit, over in checks:
            crossing = _limit_crossing(key, old[key], new[key], name, limit, over)
            if crossing is not None:
                crossings.append(crossing)
    return crossings


def dynamic_limit_crossings(old: dict, matched: dict) -> list[dict]:
    """Grade each plateau independently at holds matched by profile and timing."""
    crossings = []
    for key in sorted(matched):
        for name in dyn.UNSETTLED_VERDICTS:
            crossing = _limit_crossing(
                key, old[key], matched[key], name, f"abs <= {campaign.ACC_FERR:g}",
                lambda v: abs(v) > campaign.ACC_FERR,
            )
            if crossing is not None:
                crossings.append(crossing)
    return crossings


def dyn_side(rows) -> dict[tuple, dict]:
    """Each corner's best-resolved row, keyed (bundle, temp)."""
    return {(r["bundle"], r["temp_c"]): r for r in rows if r["best_row"] == "yes"}


def dyn_window(row: dict | None) -> dict | None:
    """Profile and measurement times in microseconds, normalized across SPICE literals."""
    if row is None:
        return None
    return {"prof": row["prof"],
            **{name: "%.12g" % (dyn.seconds(row[name]) * 1e6) if row.get(name) else "missing"
               for name in dyn.WINDOW_FIELDS}}


def dynamic_evidence(row: dict | None, verdict_col: str) -> str:
    if row is None:
        return "missing row"
    verdict = row.get(verdict_col)
    if verdict == "incomplete-trace":
        return verdict
    if any(_num(row.get(name)) is None for name in dyn.UNSETTLED_VERDICTS):
        return "incomplete-measurements"
    if verdict == "stays-locked" or verdict in dyn.UNSETTLED_VERDICTS.values():
        return "measured"
    return "incomplete verdict"


def _saved_crossing_levels(folder: Path) -> dict:
    path = folder / "crossing_levels.csv"
    if not path.is_file():
        return {}
    jobs = {row["corner_id"]: row["job_log_sha256"]
            for row in _csv(folder / "executing-job-provenance.csv")}
    readings = {}
    for row in _csv(path):
        corner = row["corner_id"]
        if corner in readings:
            raise ValueError(f"{path}: duplicate corner {corner}")
        if jobs.get(corner) != row["log_sha256"]:
            raise ValueError(f"{path}: source digest mismatch for {corner}")
        readings[corner] = row
    return readings


def _trim_msb_node(snapshot: Path) -> str | None:
    """Find the DC node for pll_top.XLD's trim MSB in this record's circuit."""
    if not snapshot.is_file():
        return None
    lines = snapshot.read_text().lower().splitlines()
    in_pll_top = False
    for i, line in enumerate(lines):
        fields = line.split()
        if fields[:1] == [".subckt"]:
            in_pll_top = fields[1:2] == ["pll_top"]
        elif fields[:1] == [".ends"]:
            in_pll_top = False
        elif in_pll_top and fields[:1] == ["xld"]:
            logical, _ = join_continuations(lines, i)
            nodes, model = instance_nodes(logical)
            for terminal, dc_node in (("ldt3", "ldt3"), ("net1", "xdut.net1")):
                if model == "lock_detector" and nodes == [
                        "up", "dn", "lock", "vwin", "ldt0", "ldt1", "ldt2", terminal, "vdd", "vss"]:
                    return dc_node
            break
    raise ValueError(f"{snapshot}: cannot identify the trim wiring of pll_top.XLD")


def _crossing_index(rows, source: Path) -> dict:
    indexed = {}
    for row in rows:
        key = (row["bundle"], row["temp_c"], row["vdd_v"], row["window"])
        if key in indexed:
            raise ValueError(f"{source}: duplicate corner and window {key}")
        indexed[key] = row
    return indexed


def crossing_rows(record: str, tables: dict) -> dict:
    """Attach the detector's effective trim to each measured corner and hold.

    The CSV records the commanded code. Read the four DC levels on XLD's
    actual terminals, including the disconnected MSB in the DR-026 snapshot.
    Stored runs keep these readings and their source-log digests in a CSV.
    """
    folder = record_folder(record).resolve()
    snapshot = folder.parent.parent / "netlist-snapshots" / f"{folder.name}.spice"
    msb = _trim_msb_node(snapshot)
    named_points = (row for row in tables["supply_steady"] if row.get("corner_id"))
    steady_rows = _crossing_index(named_points, folder / "supply_steady.csv")
    crossings = _crossing_index(tables["window_crossing"], folder / "window_crossing.csv")
    readings = _saved_crossing_levels(folder)

    rows = {}
    for key, row in crossings.items():
        corner = steady_rows.get(key, {}).get("corner_id")
        rows[key] = dict(row, effective_trim_code=None)
        vdd = _num(row["vdd_v"])
        if msb is None or not corner or vdd is None or vdd <= 0:
            continue
        reading = readings.get(corner)
        if reading is None:
            log = folder / f"{corner}.log"
            if not log.is_file():
                continue
            reading = crossing_levels.log_levels(log)
        levels = [_num(reading[node]) for node in ("ldt0", "ldt1", "ldt2", msb)]
        if all(level is not None for level in levels):
            threshold = vdd / 2
            rows[key]["effective_trim_code"] = sum(1 << bit for bit, level in enumerate(levels) if level > threshold)
    return rows


def crossing_evidence(row: dict) -> str:
    if not row:
        return "missing row"
    if (row.get("verdict") in ("confirmed", "refuted", "moved")
            and row.get("lock_asserted") in ("yes", "no") and _num(row.get("lock_lvl_v")) is not None):
        return "measured"
    return "incomplete"


def settled_violations(rows: dict[tuple, dict]) -> list[tuple]:
    """Rows over the ratified 1 ns bound whose phase is settled: DR-012's
    grading (#394) -- |phi_b| > 1e-9 and |dphi_win| <= 0.1 ns (a tenth of the
    criterion, settings.sh ACC_PHI_SETTLE_S)."""
    out = []
    for key, row in sorted(rows.items()):
        phi, moved = _num(row["phi_b_s"]), _num(row["dphi_win_ns"])
        if phi is None or moved is None:
            continue
        if abs(phi) > campaign.ACC_PHI_S:
            out.append((key_label(key), phi * 1e9, moved, "settled" if moved <= 0.1 else "moving"))
    return out


def window_evidence(row: dict | None) -> dict:
    if row is None:
        return {"coverage": "missing row", "inside_window": "incomplete", "budget2_over": "incomplete",
                "observed_margin_mv": None}
    # The first port's CSVs had no coverage column. An absent rail in those
    # tables cannot establish that the window is inside either.
    complete = row.get("window_complete")
    if complete is None:
        complete = "yes" if all(_num(row.get(name)) is not None for name in
                                ("vctrl_2p97_v", "vctrl_3p30_v", "vctrl_3p63_v",
                                 "ripple_min_v", "ripple_max_v")) else "no"
    inside = row.get("inside_window")
    if inside != "no" and (complete != "yes" or inside != "yes"):
        inside = "incomplete"
    budget = row.get("budget2_over")
    if budget not in ("yes", "no") or _num(row.get("travel_v")) is None:
        budget = "incomplete"
    return {"coverage": "complete" if complete == "yes" else "incomplete",
            "inside_window": inside, "budget2_over": budget, "observed_margin_mv": _num(row.get("margin_mv"))}


def window_comparison_rows(rows: dict) -> dict:
    """Use only full-grid extrema for a numeric cell-to-cell comparison."""
    adjusted = {}
    for key, row in rows.items():
        evidence = window_evidence(row)
        adjusted[key] = dict(row, inside_window=evidence["inside_window"], budget2_over=evidence["budget2_over"])
        if evidence["coverage"] != "complete":
            adjusted[key].update(ripple_min_v="nan", ripple_max_v="nan", margin_mv="nan")
        if evidence["budget2_over"] == "incomplete":
            adjusted[key].update(travel_v="nan", dvctrl_dvdd="nan")
    return adjusted


def window_summary(rows: list[dict]) -> dict:
    evidence = [(r, window_evidence(r)) for r in rows]
    travel = [(_num(r["travel_v"]), f"{r['bundle']}_{r['temp_c']}C") for r, e in evidence
              if e["budget2_over"] != "incomplete"]
    margins = [(e["observed_margin_mv"], f"{r['bundle']}_{r['temp_c']}C") for r, e in evidence
               if e["observed_margin_mv"] is not None and e["coverage"] == "complete"]
    observed_margins = [(e["observed_margin_mv"], f"{r['bundle']}_{r['temp_c']}C") for r, e in evidence
                        if e["observed_margin_mv"] is not None]
    return {
        "cells": len(rows),
        "over_budget2": sum(e["budget2_over"] == "yes" for _, e in evidence),
        "over_legacy": sum(r["legacy06_over"] == "yes" for r, e in evidence if e["budget2_over"] != "incomplete"),
        "worst_travel": max(travel, default=None),
        "tightest_margin": min(margins, default=None),
        "tightest_observed_margin": min(observed_margins, default=None),
        "cells_outside": sum(e["inside_window"] == "no" for _, e in evidence),
        "window_incomplete": sum(e["coverage"] != "complete" for _, e in evidence),
        "budget2_incomplete": sum(e["budget2_over"] == "incomplete" for _, e in evidence),
    }


def absolute_values(rows: dict[tuple, dict], measure: str) -> list[float]:
    return [abs(value) for row in rows.values() if (value := _num(row.get(measure))) is not None]


def build(steady_id: str, dyn_id: str, cal_id: str) -> dict:
    """Everything the ledger section states, as data."""
    frozen = legacy_tables()
    trimmed = legacy_tables(FROZEN_TRIMMED, "f100*_*c_*.log")
    new = new_tables(steady_id)
    new_dyn = dyn_side(new_tables(dyn_id, DYNAMIC_TABLES)["supply_dynamic"])
    old_dyn = legacy_dyn_best()
    old_steady = {(r["bundle"], r["temp_c"], r["vdd_v"]): r for r in frozen["supply_steady"]}
    old_trim = {(r["bundle"], r["temp_c"], r["vdd_v"], r["window"]): r for r in trimmed["supply_steady"]}
    new_base = steady_side(new["supply_steady"])
    new_trim = {(r["bundle"], r["temp_c"], r["vdd_v"], r["window"]): r for r in trimmed_deviations(new["supply_steady"])
                if (r["bundle"], r["temp_c"], r["vdd_v"], r["window"]) in old_trim}

    out = {"steady_id": steady_id, "dyn_id": dyn_id, "cal_id": cal_id}
    out["steady"] = compare(old_steady, new_base, STEADY_MEASURES, "steady")
    out["steady"]["limit_crossings"] = steady_limit_crossings(old_steady, new_base)
    out["flips_frozen"] = verdict_flips(old_steady, new_base, *VERDICT_PAIR, "verdict")
    out["flips_today"] = verdict_flips(old_steady, new_base, *TODAY_PAIR)
    out["fail_counts"] = {
        "old_frozen": sum(r["verdict_frozen_phi"] != "PASS" for r in old_steady.values()),
        "new_frozen": sum(r["verdict_frozen_phi"] != "PASS" for r in new_base.values()),
        "new_today": sum(r["verdict"] != "PASS" for r in new_base.values()),
        "old_over_1ns": sum(v > campaign.ACC_PHI_S for v in absolute_values(old_steady, "phi_b_s")),
        "new_over_1ns": sum(v > campaign.ACC_PHI_S for v in absolute_values(new_base, "phi_b_s")),
    }
    out["settled_old"] = settled_violations(old_steady)
    out["settled_new"] = settled_violations(new_base)
    out["frequency_content"] = {
        "old_worst_fdev_ppm": max(absolute_values(old_steady, "fdev_ppm"), default=None),
        "new_worst_fdev_ppm": max(absolute_values(new_base, "fdev_ppm"), default=None),
        "old_worst_ferr": max(absolute_values(old_steady, "ferr"), default=None),
        "new_worst_ferr": max(absolute_values(new_base, "ferr"), default=None),
    }
    out["split"] = compare({(r["vdd_v"], r["domain"]): r for r in frozen["power_split"]},
                           {(r["vdd_v"], r["domain"]): r for r in new["power_split"]},
                           SPLIT_MEASURES, "power split", format_key=lambda key: f"{float(key[0]):.2f}v_{key[1]}")
    old_window = {(r["bundle"], r["temp_c"]): r for r in frozen["vctrl_window"]}
    new_window = {(r["bundle"], r["temp_c"]): r for r in new["vctrl_window"]}
    old_window_comparable = window_comparison_rows(old_window)
    new_window_comparable = window_comparison_rows(new_window)
    out["window"] = compare(old_window_comparable, new_window_comparable, WINDOW_MEASURES, "vctrl window")
    for field, result in (("inside_window", "inside_window_flips"), ("budget2_over", "budget2_flips")):
        measured_old = {k: r for k, r in old_window_comparable.items() if r[field] in ("yes", "no")}
        measured_new = {k: r for k, r in new_window_comparable.items() if r[field] in ("yes", "no")}
        out[result] = verdict_flips(measured_old, measured_new, field, field)
    out["window_missing_comparisons"] = []
    for key in sorted(old_window.keys() | new_window.keys()):
        before, after = window_evidence(old_window.get(key)), window_evidence(new_window.get(key))
        if any(e["coverage"] != "complete" or e["budget2_over"] == "incomplete" for e in (before, after)):
            out["window_missing_comparisons"].append({"corner": key_label(key), "old": before, "new": after})
    out["window_old"] = window_summary(frozen["vctrl_window"])
    out["window_new"] = window_summary(new["vctrl_window"])
    out["trimmed"] = compare(old_trim, new_trim, TRIMMED_MEASURES, "0f91a9b")
    out["trimmed"]["limit_crossings"] = steady_limit_crossings(old_trim, new_trim, frozen_phase=False)
    out["trimmed_flips"] = verdict_flips(old_trim, new_trim, *TODAY_PAIR)
    # Criterion 3 is read at the longest hold on each side. A comparison
    # at different profiles or different windows is not a measurement delta.
    matched = {}
    out["dyn_missing_comparisons"] = []
    out["dyn_best"] = {}
    for key in sorted(set(old_dyn) | set(new_dyn)):
        before, after = old_dyn.get(key), new_dyn.get(key)
        old_profile, new_profile = dyn_window(before), dyn_window(after)
        old_evidence = dynamic_evidence(before, "row_verdict")
        new_evidence = dynamic_evidence(after, "criterion3_verdict")
        if after is not None:
            out["dyn_best"][key_label(key)] = {
                **{name: after[name] for name in ("prof", "ferr_hi", "ferr_end", "lock_hi", "phi07", "phi08",
                                                  "lock_reassert_s", "phi_last_ns")},
                "verdict": after["criterion3_verdict"] if new_evidence == "measured" else new_evidence,
                "flag_hi": after["flag_hi_asserted"] if _num(after["lock_hi"]) is not None else "unknown",
            }
        if old_profile == new_profile and old_evidence == new_evidence == "measured":
            matched[key] = new_dyn[key]
        else:
            out["dyn_missing_comparisons"].append({
                "corner": key_label(key), "old": old_profile, "new": new_profile,
                "old_evidence": old_evidence, "new_evidence": new_evidence,
            })
    out["dyn"] = compare(old_dyn, matched, DYN_MEASURES, "dyn")
    out["dyn"]["limit_crossings"] = dynamic_limit_crossings(old_dyn, matched)
    out["dyn_flips"] = verdict_flips(old_dyn, matched, "row_verdict", "criterion3_verdict")
    out["dyn_legacy"] = {f"{k[0]}_{k[1]}c": {"verdict": row["row_verdict"], "prof": row["prof"],
                                           "ferr_hi": "%.6g" % row["ferr_hi"], "ferr_end": "%.6g" % row["ferr_end"],
                                           "lock_hi": "%.6g" % row["lock_hi"]}
                         for k, row in old_dyn.items()}
    old_crossing = crossing_rows(FROZEN_TRIMMED, trimmed)
    new_crossing = crossing_rows(steady_id, new)
    matched_crossings = {}
    out["crossing_missing_comparisons"] = []
    for key in sorted(old_crossing.keys() | new_crossing.keys()):
        old_row, new_row = old_crossing.get(key, {}), new_crossing.get(key, {})
        before = crossing_evidence(old_row)
        after = crossing_evidence(new_row)
        old_code, new_code = old_row.get("effective_trim_code"), new_row.get("effective_trim_code")
        if before == after == "measured" and old_code is not None and old_code == new_code:
            matched_crossings[key] = new_row
        else:
            out["crossing_missing_comparisons"].append({
                "corner": key_label(key), "old_code": old_code, "new_code": new_code,
                "old": before, "new": after,
                "old_verdict": old_row.get("verdict"), "new_verdict": new_row.get("verdict"),
            })
    out["crossing_flips"] = verdict_flips(old_crossing, matched_crossings, "verdict", "verdict")
    out["crossing"] = {
        side: {f"{r['bundle']}_{r['temp_c']}c_{r['vdd_v']}": r for r in rows.values()}
        for side, rows in (("old", old_crossing), ("new", new_crossing))
    }
    return out


# --------------------------------------------------------------------------
# markdown
# --------------------------------------------------------------------------

def _table(block: dict) -> list[str]:
    lines = ["| measurement | limit | old min..max | new min..max | max abs delta | max rel delta % | worst corner |",
             "|---|---|---|---|---|---|---|"]
    for row in block["rows"]:
        lines.append("| `%s` | %s | %s..%s | %s..%s | %s | %.4g | `%s` |" % (
            row["measurement"], row["limit"], _fmt(row["old_min"]), _fmt(row["old_max"]),
            _fmt(row["new_min"]), _fmt(row["new_max"]), _fmt(row["max_abs"]), row["max_rel"], row["worst"]))
    return lines


def markdown(data: dict) -> str:
    out = []
    for name, title in (("steady", "Steady-state grid, 45 base points vs `20260901-155456-46b92f8`"),
                        ("split", "Power split vs the same record"),
                        ("window", "Control-voltage window vs the same record"),
                        ("trimmed", "The trimmed subset's ten points vs `20260920-180604-0f91a9b`"),
                        ("dyn", "Step/ramp, matching longest holds vs the same record")):
        out.append(f"**{title}** ({data[name]['n']} shared point(s))")
        out.append("")
        out += _table(data[name])
        out.append("")
        if "limit_crossings" in data[name]:
            title = ("Independent step/ramp plateau crossings" if name == "dyn"
                     else "Independent steady-state limit crossings")
            out.extend((f"**{title}**", ""))
            if data[name]["limit_crossings"]:
                out.extend(("| corner | measurement | limit | old | new | old verdict | new verdict |",
                            "|---|---|---|---|---|---|---|"))
                for crossing in data[name]["limit_crossings"]:
                    out.append("| `{corner}` | `{measurement}` | {limit} | {old} | {new} | "
                               "{old_verdict} | {new_verdict} |".format(**crossing))
            else:
                out.append("None.")
            out.append("")
    for name, title, show_today in (
        ("flips_frozen", "Steady-state verdict flips at the frozen phase bound", True),
        ("flips_today", "Steady-state verdict flips at the ratified phase bound", False),
        ("trimmed_flips", "Trimmed-subset verdict flips at its ratified 1 ns phase bound", False),
        ("inside_window_flips", "Control-window changes (inside_window)", False),
        ("budget2_flips", "Ratified Budget 2 changes (budget2_over)", False),
        ("crossing_flips", "DR-013 crossing verdict flips at matching effective trim codes", False),
        ("dyn_flips", "Step/ramp verdict flips at matching longest holds", False),
    ):
        out.extend((f"**{title}**", ""))
        if data[name]:
            out.append("| corner | old verdict | new verdict |" + (" new at ratified bound |" if show_today else ""))
            out.append("|---|---|---|" + ("---|" if show_today else ""))
            for corner, before, after, today in data[name]:
                out.append(f"| `{corner}` | {before} | {after} |" + (f" {today} |" if show_today else ""))
        else:
            out.append("None.")
        out.append("")
    out.extend(("**Control-window cells with incomplete evidence**", ""))
    if data["window_missing_comparisons"]:
        out.extend(("| corner | old window coverage / inside / Budget 2 over / observed margin (mV) | "
                    "new window coverage / inside / Budget 2 over / observed margin (mV) |", "|---|---|---|"))
        for row in data["window_missing_comparisons"]:
            evidence = ["{coverage} / {inside_window} / {budget2_over} / {observed_margin_mv}".format(**row[side])
                        for side in ("old", "new")]
            out.append(f"| `{row['corner']}` | {evidence[0]} | {evidence[1]} |")
    else:
        out.append("None.")
    out.extend(("", "**DR-013 corners without comparable crossing evidence**", ""))
    if data["crossing_missing_comparisons"]:
        out.extend(("| corner and hold | old effective code | old evidence | new effective code | new evidence |",
                    "|---|---|---|---|---|"))
        for row in data["crossing_missing_comparisons"]:
            cells = []
            for side in ("old", "new"):
                code = row[f"{side}_code"]
                evidence = row[f"{side}_verdict"] if row[side] == "measured" else row[side]
                cells.extend((str(code) if code is not None else "unknown", evidence))
            out.append(f"| `{row['corner']}` | " + " | ".join(cells) + " |")
    else:
        out.append("None.")
    out.extend(("", "**Step/ramp corners without comparable longest-hold evidence**", ""))
    if data["dyn_missing_comparisons"]:
        out.extend(("| corner | old profile and times (µs) | new profile and times (µs) | old evidence | new evidence |",
                    "|---|---|---|---|---|"))
        for row in data["dyn_missing_comparisons"]:
            windows = []
            for side in ("old", "new"):
                profile = row[side]
                windows.append(", ".join(f"{k}={v}" for k, v in profile.items()) if profile else "missing")
            out.append(f"| `{row['corner']}` | {windows[0]} | {windows[1]} | "
                       f"{row['old_evidence']} | {row['new_evidence']} |")
    else:
        out.append("None.")
    out.append("")
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--steady", required=True, metavar="RECORD_ID_OR_DIR")
    parser.add_argument("--dyn", required=True, metavar="RECORD_ID_OR_DIR")
    parser.add_argument("--cal", required=True, metavar="RECORD_ID")
    parser.add_argument("--markdown", action="store_true")
    args = parser.parse_args()
    data = build(args.steady, args.dyn, args.cal)
    if args.markdown:
        print(markdown(data))
        return 0
    print(json.dumps(data, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
