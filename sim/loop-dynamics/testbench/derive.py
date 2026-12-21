"""loop-dynamics reductions for the harness form of the campaign.

The pre-migration `run.sh` fanned ngspice out by hand, stitched the raw
`wrdata` output into two CSVs with awk, and ran `analyze.py` over them.  Here
the harness runs the grid; this module does the stitching and calls the SAME
`analyze.py` unchanged in its algebra, so the numbers are produced by the
method the baseline record used and not by a re-implementation of it.

    derive_point    per filter-impedance point: R, C1, C2 of the 3-element fit
                    at Vctrl = 1.8 V (an integrity read: a passive corner that
                    silently failed to apply would show up as zero spread)
    derive_tables   the whole analysis (`analyze.py` -> the CSVs it always
                    wrote), plus `baseline_comparison`: every metric the pilot
                    go/no-go gate names, new value vs. the baseline record's,
                    with the tolerance and a pass/fail. A complete grid also
                    grades the DR-042 cell tolerances for the overall record.

Tolerances are the ones ratified in the issue and are NOT loosened here; a row
that misses is reported as FAIL and makes the gate NO-GO.
"""

import contextlib
import csv
import importlib.util
import io
import math
import re
import tempfile
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from harness.derived import DerivedError, DerivedTable, fmt_scalar

HERE = Path(__file__).resolve().parent
SIM = HERE.parents[1]
REPO = SIM.parent

#: The record this campaign supersedes; the comparison is against it.
BASELINE = "20260731-202550-82af5a9"
BASELINE_DIR = SIM / "loop-dynamics" / "corners" / BASELINE
BASELINE_RECORD = SIM / "loop-dynamics" / "records" / f"{BASELINE}.md"

#: Read-only design-input evidence, pinned exactly as `run.sh` pins it.
KVCO_CSV = SIM / "vco-tuning-range/corners/20260731-081628-239e73b/kvco_by_point.csv"
CPDC_CSV = SIM / "cp-compliance/corners/20260731-194124-afa338c/cp_dc.csv"
CPSW_CSV = SIM / "cp-compliance/corners/20260731-194124-afa338c/cp_switch.csv"

AXIS = "run"
Z_RUN = "z"
VCTRLS = (0.3, 0.9, 1.35, 1.8, 2.25, 2.7)
#: Z columns (m<k>, a<k>) per Vctrl, in `VCTRLS` order.
TYP_BUNDLE = "rtyp-mtyp-xtyp"
FZ_HEADER = "bundle,res_sec,moscap_sec,mimcap_sec,temp_c,vctrl_v,freq_hz,zmag_ohm,zph_deg"
LAC_HEADER = "tag,bundle,temp_c,vctrl_v,icp_a,kvco_hz_per_v,n_div,freq_hz,tmag,tph_deg"

SECTION = {"typ": "typical", "ff": "ff", "ss": "ss"}

# ---- tolerances (issue #741, "Baseline (what reproduces means)") ----------
TOL_RCC_REL = 0.005       # R, C1, C2, C-V: 0.5 % relative
TOL_FIT_ABS_PCT = 0.5     # 3-element-fit worst |Z| mismatch: <= 0.5 % absolute
TOL_PM_DEG = 0.5          # worst-case phase margin
TOL_REL_2PCT = 0.02       # f_c/f_ref and settling: 2 % relative
TOL_XC_PM_DEG = 0.5       # cross-check agreement margin over the baseline's own
TOL_XC_FC_PCT = 0.5       # same, for f_c (percent)
# ---- DR-042 Decision 3.2(c), per cell, against the option-A baseline -------------
DR042_PM_DROP_DEG = Decimal("0.5")   # option-B PM may not sit more than 0.5 deg below option A's
DR042_FC_REL = Decimal("0.01")       # option-B f_c within +/- 1 % of option A's (each bound of its range)
# The November option-A control has per-job worker banners indexed by log SHA-256.
DR042_CONTROL = "20261111-092132-343bafa"
DR042_COLUMNS = ("f_ref_mhz", "n_div", "trim", "pm_a_deg", "pm_b_deg", "d_pm_deg",
                 "d_fc_min_pct", "d_fc_max_pct", "pm_fcratio_a", "pm_fcratio_b", "change", "verdict")
PILOT_COLUMNS = ("metric", "baseline", "new", "delta", "tolerance", "verdict")


def _analyze():
    spec = importlib.util.spec_from_file_location("loop_dynamics_analyze", HERE / "analyze.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _bundle_parts(corner):
    """`rtyp-mtyp-xtyp` -> (res, moscap, mimcap) section names."""
    r, m, x = corner.split("-")
    return SECTION[r[1:]], SECTION[m[1:]], SECTION[x[1:]]


def _z_curves(point):
    """[(vctrl, freqs, mags, phases)] from a bench-z point's z.dat, or None."""
    raw = point.raw("z.dat")
    if not raw.exists():
        return None
    try:
        samples = raw.rows()
    except DerivedError:  # malformed or inconsistent row width
        return None
    if not samples or len(samples[0]) != 1 + 2 * len(VCTRLS):
        return None
    if not all(math.isfinite(r[0]) for r in samples):
        return None
    rows = [r for r in samples if r[0] >= 100.0 * (1 - 1e-9)]
    if len(rows) < 10 or any(b[0] <= a[0] for a, b in zip(rows, rows[1:])):
        return None
    out = []
    for k, vctrl in enumerate(VCTRLS):
        out.append(
            (
                vctrl,
                [r[0] for r in rows],
                [r[1 + 2 * k] for r in rows],
                [r[2 + 2 * k] for r in rows],
            )
        )
    return out


def derive_point(point):
    if point.axes.get(AXIS) != Z_RUN:
        return {}
    curves = _z_curves(point)
    if curves is None:
        return {}
    an = _analyze()
    worst = 0.0
    typ = None
    for vctrl, f, m, p in curves:
        try:
            c = an.ZCurve((point.corner, point.temp_c, vctrl), f, m, p)
        except an.UnusableFilter:
            return {}  # The run-level coverage note identifies the unusable curve.
        worst = max(worst, c.fit["err"])
        if vctrl == 1.8:
            typ = c.fit
    return {
        "r_ohm": typ["r"],
        "c1_f": typ["c1"],
        "c2_f": typ["c2"],
        "fit_err_pct": 100.0 * worst,
    }


def _write_inputs(run, tmp):
    """The two CSVs `analyze.py` reads, rebuilt from the harness's raw files."""
    filters, crosschecks = set(), set()
    fz_lines = [FZ_HEADER]
    lac_lines = [LAC_HEADER]
    for point in run.points:
        kind = point.axes.get(AXIS)
        if kind == Z_RUN:
            curves = _z_curves(point)
            if curves is None:
                continue
            filters.add((point.corner, point.temp_c))
            res, mos, mim = _bundle_parts(point.corner)
            for vctrl, f, m, p in curves:
                for fi, mi, pi in zip(f, m, p):
                    fz_lines.append(
                        "%s,%s,%s,%s,%g,%s,%s,%s,%s"
                        % (point.corner, res, mos, mim, point.temp_c, vctrl, fi, mi, pi)
                    )
        elif kind:
            raw = point.raw("t.dat")
            try:
                samples = raw.rows(expected_columns=("frequency", "tmag", "tph"))
            except (DerivedError, UnicodeDecodeError):
                continue
            if len(samples) < 2 or not all(math.isfinite(v) for row in samples for v in row):
                continue
            pr = point.params
            tag = "loop_%s_T%g_F%g_N%d_L%d" % (
                point.corner,
                point.temp_c,
                float(pr["fref_mhz"]),
                int(float(pr["ndiv"])),
                int(float(pr["legs"])),
            )
            tag = tag.replace(".", "p")
            crosschecks.add(tag)
            for freq, mag, phase in samples:
                lac_lines.append(
                    "%s,%s,%g,%s,%s,%s,%s,%s,%s,%s"
                    % (tag, point.corner, point.temp_c, pr["vctrl"], pr["icp"],
                       pr["kvco"], pr["ndiv"], freq, mag, phase)
                )
    fz = Path(tmp) / "filter_z_raw.csv"
    lac = Path(tmp) / "loop_ac_raw.csv"
    fz.write_text("\n".join(fz_lines) + "\n")
    lac.write_text("\n".join(lac_lines) + "\n")
    return fz, lac, filters, crosschecks


def _read(path):
    lines = [l for l in Path(path).read_text().splitlines() if l.strip() and not l.startswith("#")]
    return list(csv.DictReader(lines))


def _input_coverage(filters, crosschecks):
    """Compare distinct measured point identities with the required option-A grid."""
    required_filters = {(r["bundle"], float(r["temp_c"])) for r in _read(BASELINE_DIR / "filter_rc.csv")}
    required_checks = {r["tag"] for r in _read(BASELINE_DIR / "loop_ac_crosscheck.csv")}
    if filters == required_filters and crosschecks == required_checks:
        return None
    missing = ", ".join(f"{bundle} at {temp:g} C" for bundle, temp in sorted(required_filters - filters))
    missing_checks = ", ".join(sorted(required_checks - crosschecks))
    return (f"Raw data cover {len(required_filters & filters)}/{len(required_filters)} required filter points "
            f"and {len(required_checks & crosschecks)}/{len(required_checks)} required cross-checks "
            f"({len(filters - required_filters)} extra filter points, "
            f"{len(crosschecks - required_checks)} extra cross-checks)."
            + (f" Missing usable filter data for {missing}." if missing else "")
            + (f" Missing usable cross-check data for {missing_checks}." if missing_checks else ""))


def _table_from_csv(name, path, description, *, header_only=False):
    with path.open(newline="") as fp:
        reader = csv.reader(line for line in fp if line.strip() and not line.startswith("#"))
        columns = tuple(next(reader))
        rows = () if header_only else tuple(tuple(r) for r in reader)
    return DerivedTable(name=name, description=description, columns=columns, rows=rows)


# ---------------------------------------------------------------------------
# Comparison against the baseline record
# ---------------------------------------------------------------------------

def _rc_stats(rows):
    """Typical and min..max R, C1 (in-window), C2 -- the baseline's section 1."""
    def f(r, k):
        return float(r[k])

    typ = [r for r in rows if r["bundle"] == TYP_BUNDLE and float(r["temp_c"]) == 27
           and float(r["vctrl_v"]) == 1.8][0]
    win = [r for r in rows if 0.9 <= float(r["vctrl_v"]) <= 2.7]
    return {
        "R typical": f(typ, "r_ohm"),
        "R min": min(f(r, "r_ohm") for r in rows),
        "R max": max(f(r, "r_ohm") for r in rows),
        "C1 typical": f(typ, "c1_f"),
        "C1 min (in window)": min(f(r, "c1_f") for r in win),
        "C1 max (in window)": max(f(r, "c1_f") for r in win),
        "C2 typical": f(typ, "c2_f"),
        "C2 min": min(f(r, "c2_f") for r in rows),
        "C2 max": max(f(r, "c2_f") for r in rows),
    }


def _cv(rows):
    return {
        float(r["vctrl_v"]): float(r["c1_f"])
        for r in rows
        if r["bundle"] == TYP_BUNDLE and float(r["temp_c"]) == 27
    }


def _cells(rows):
    """Section 4's table: per (f_ref, trim legs), the worst case over N."""
    out = defaultdict(lambda: [1e9, 0.0, 0.0])
    for r in rows:
        k = (float(r["f_ref_hz"]), int(float(r["trim_units"])))
        v = out[k]
        v[0] = min(v[0], float(r["pm_min_deg"]))
        v[1] = max(v[1], float(r["fc_over_fref_max"]))
        v[2] = max(v[2], float(r["settle_max_s"]))
    return out


def _sets(rows):
    star, lock = set(), set()
    for r in rows:
        k = (float(r["f_ref_hz"]), int(float(r["n_div"])), int(float(r["trim_units"])))
        if int(r["pass_pm"]) and int(r["pass_fcratio"]):
            star.add(k)
        if int(r["pass_lock"]):
            lock.add(k)
    return star, lock


def _delta_text(value, limit, places):
    """Keep an out-of-tolerance delta distinguishable from the inclusive limit."""
    short = f"{value:+.{places}f}"
    if abs(value) > limit and abs(Decimal(short)) == limit:
        return f"{value:+f}"
    return short


def _dr042_cells(base_m, new_m):
    """Per (f_ref, N, trim) cell: option A vs option B under DR-042 Decision 3.2."""
    def key(r):
        return (float(r["f_ref_hz"]), int(float(r["n_div"])), int(float(r["trim_units"])))

    def rated(r):
        return int(r["pass_pm"]) and int(r["pass_fcratio"])

    new_by = {key(r): r for r in new_m}
    rows, stats = [], {"pm_drop": 0.0, "fc_dev": 0.0, "regress": 0, "gain": 0, "outside": 0, "missing": 0}
    for b in base_m:
        n = new_by.get(key(b))
        label = ("%g" % (float(b["f_ref_hz"]) / 1e6), b["n_div"], b["trim_units"])
        if n is None:
            stats["missing"] += 1
            rows.append(label + ("-",) * 8 + ("missing",))
            continue
        # Grade the decimal CSV values at the inclusive limits before rounding for display.
        d_pm = Decimal(n["pm_min_deg"]) - Decimal(b["pm_min_deg"])
        dev = [Decimal(n[c]) / Decimal(b[c]) - 1 for c in ("fc_min_hz", "fc_max_hz")]
        was, is_ = bool(rated(b)), bool(rated(n))
        reg, gain = was and not is_, (not was) and is_
        outside = d_pm < -DR042_PM_DROP_DEG or max(abs(x) for x in dev) > DR042_FC_REL or reg
        stats["pm_drop"] = min(stats["pm_drop"], d_pm)
        stats["fc_dev"] = max(stats["fc_dev"], max(abs(x) for x in dev))
        stats["regress"] += reg
        stats["gain"] += gain
        stats["outside"] += outside
        rows.append(label + (
            b["pm_min_deg"], n["pm_min_deg"], _delta_text(d_pm, DR042_PM_DROP_DEG, 3),
            _delta_text(100 * dev[0], 100 * DR042_FC_REL, 4),
            _delta_text(100 * dev[1], 100 * DR042_FC_REL, 4),
            "yes" if was else "no", "yes" if is_ else "no",
            "pass-to-fail" if reg else ("fail-to-pass" if gain else ""),
            "FAIL" if outside else "pass"))
    return rows, stats


def _verdict_line(text):
    m = re.search(r"\*\*Overall:[^\n]*\*\*", text)
    return m.group(0) if m else ""


def _area_line(text):
    m = re.search(r"C1 is (\d+) um\^2 of `cap_nmos_03v3_b` = \*\*([\d.]+) mm\^2\*\*, "
                  r"\*\*([\d.]+) % of the", text)
    return m.groups() if m else ()


def _rel_row(rows, metric, base, new, tol_rel, unit=""):
    delta = (new - base) / base if base else float("inf")
    ok = abs(delta) <= tol_rel
    rows.append((metric, fmt_scalar(base), fmt_scalar(new), "%+.4f %%" % (100 * delta),
                 "%g %% relative" % (100 * tol_rel), "pass" if ok else "FAIL"))


def _comparison(new_dir, new_md):
    rows = []
    base_rc, new_rc = _read(BASELINE_DIR / "filter_rc.csv"), _read(Path(new_dir) / "filter_rc.csv")
    bs, ns = _rc_stats(base_rc), _rc_stats(new_rc)
    for k in bs:
        _rel_row(rows, "s1 " + k + " (ohm or F)", bs[k], ns[k], TOL_RCC_REL)

    bw = 100 * max(float(r["fit_err_frac"]) for r in base_rc)
    nw = 100 * max(float(r["fit_err_frac"]) for r in new_rc)
    rows.append(("s1 worst 3-element-fit |Z| mismatch (%)", fmt_scalar(bw), fmt_scalar(nw),
                 "%+.4f" % (nw - bw), "<= %g absolute" % TOL_FIT_ABS_PCT,
                 "pass" if nw <= TOL_FIT_ABS_PCT else "FAIL"))

    base_text = BASELINE_RECORD.read_text()
    ba, na = _area_line(base_text), _area_line(new_md)
    rows.append(("s2 C1 area (um^2 / mm^2 / % of budget)", " / ".join(ba), " / ".join(na),
                 "0" if ba == na else "differs", "exact", "pass" if ba and ba == na else "FAIL"))

    bc, nc = _cv(base_rc), _cv(new_rc)
    for v in sorted(bc):
        _rel_row(rows, "s3 C1 at Vctrl=%g V (typical corner, 27 C)" % v, bc[v], nc.get(v, float("nan")),
                 TOL_RCC_REL)

    base_m, new_m = _read(BASELINE_DIR / "loop_margins.csv"), _read(Path(new_dir) / "loop_margins.csv")
    bcell, ncell = _cells(base_m), _cells(new_m)
    for key in sorted(bcell):
        fr, legs = key
        label = "s4 f_ref=%g MHz, %d leg(s): " % (fr / 1e6, legs)
        if key not in ncell:
            rows.append((label + "cell", "present", "missing", "-", "present", "FAIL"))
            continue
        b, n = bcell[key], ncell[key]
        rows.append((label + "worst PM (deg)", fmt_scalar(b[0]), fmt_scalar(n[0]),
                     "%+.3f deg" % (n[0] - b[0]), "%g deg" % TOL_PM_DEG,
                     "pass" if abs(n[0] - b[0]) <= TOL_PM_DEG else "FAIL"))
        _rel_row(rows, label + "worst f_c/f_ref", b[1], n[1], TOL_REL_2PCT)
        _rel_row(rows, label + "worst 1 % settling (s)", b[2], n[2], TOL_REL_2PCT)

    bstar, block = _sets(base_m)
    nstar, nlock = _sets(new_m)
    for name, b, n in (("s4/s5 cells meeting PM and f_c/f_ref (the * cells)", bstar, nstar),
                       ("s5 cells meeting the small-signal lock-time limit", block, nlock)):
        rows.append((name, str(len(b)), str(len(n)),
                     "flipped: %d" % len(b ^ n), "identical set",
                     "pass" if b == n else "FAIL"))

    bx, nx = _read(BASELINE_DIR / "loop_ac_crosscheck.csv"), _read(Path(new_dir) / "loop_ac_crosscheck.csv")
    for col, tol, unit in (("fc_err_pct", TOL_XC_FC_PCT, "%"), ("pm_err_deg", TOL_XC_PM_DEG, "deg")):
        b = max(abs(float(r[col])) for r in bx)
        n = max(abs(float(r[col])) for r in nx) if nx else float("nan")
        rows.append(("s8 cross-check worst |%s|" % col, fmt_scalar(b), fmt_scalar(n),
                     "%+.4f" % (n - b), "baseline + %g %s" % (tol, unit),
                     "pass" if n <= b + tol else "FAIL"))
    rows.append(("s8 cross-check run count", str(len(bx)), str(len(nx)), "-", "equal",
                 "pass" if len(bx) == len(nx) else "FAIL"))

    bv, nv = _verdict_line(base_text), _verdict_line(new_md)
    rows.append(("s10 verdict", bv, nv, "-", "identical text", "pass" if bv and bv == nv else "FAIL"))
    return rows


def _dr042_table(margins):
    rows, stats = _dr042_cells(_read(BASELINE_DIR / "loop_margins.csv"), margins)
    if stats["missing"]:
        verdict = "incomplete"
        notes = (f"Missing {stats['missing']} required cell(s).",)
    else:
        verdict = "fail" if stats["outside"] else "pass"
        notes = (
            f"cells outside DR-042 Decision 3.2: {stats['outside']}",
            f"largest PM drop: {_delta_text(stats['pm_drop'], DR042_PM_DROP_DEG, 3)} deg; largest f_c deviation: "
            f"{_delta_text(100 * stats['fc_dev'], 100 * DR042_FC_REL, 4)} %",
            f"pass-to-fail changes: {stats['regress']}; fail-to-pass changes: {stats['gain']}",
        )
        control = BASELINE_DIR.parent / DR042_CONTROL / "loop_margins.csv"
        if control.exists():
            _, ctl = _dr042_cells(_read(control), margins)
            notes += (f"Against option-A harness control {DR042_CONTROL}: "
                      f"{ctl['outside']} cell(s) outside, largest PM drop "
                      f"{_delta_text(ctl['pm_drop'], DR042_PM_DROP_DEG, 3)} deg, largest f_c deviation "
                      f"{_delta_text(100 * ctl['fc_dev'], 100 * DR042_FC_REL, 4)} %, pass-to-fail {ctl['regress']}.",
                      "All 99 control workers reported ngspice-46 (sim/loop-dynamics/corners/"
                      f"{DR042_CONTROL}/executing-simulator-provenance.csv). Attributing a delta to C2 alone "
                      "requires a matching executing simulator version for this run.")
        else:
            notes += (f"Control record {DR042_CONTROL} unavailable.",)
    return DerivedTable(
        name="dr042_cell_comparison", verdict=verdict, notes=notes, columns=DR042_COLUMNS, rows=tuple(rows),
        description=f"DR-042 Decision 3.2 against option-A baseline {BASELINE}. A cell fails on a "
                    f"PM drop greater than {DR042_PM_DROP_DEG} deg, a change greater than "
                    f"{100 * DR042_FC_REL:g} % in either crossover bound, or a pass-to-fail change.",
    )


def derive_tables(run):
    with tempfile.TemporaryDirectory(prefix="loop-dynamics-") as tmp:
        fz, lac, filters, crosschecks = _write_inputs(run, tmp)
        coverage = _input_coverage(filters, crosschecks)
        outdir = Path(tmp) / "out"
        buf = io.StringIO()
        if coverage is None:
            analyzer = _analyze()
            try:
                curves = analyzer.load_filter_z(fz)
                checks = analyzer.crosscheck(lac, curves)
                # Each row ends with simulated, calculated and error values for f_c and PM.
                measured = {row[0] for row in checks if all(math.isfinite(v) for v in row[-6:])}
                unusable = sorted(crosschecks - measured)
                if unusable:
                    coverage = (f"{len(measured)}/{len(crosschecks)} required cross-checks "
                                f"have finite crossover comparisons. Unusable: {', '.join(unusable)}.")
                else:
                    with contextlib.redirect_stdout(buf):
                        analyzer.analyze(curves, checks, KVCO_CSV, CPDC_CSV, CPSW_CSV, outdir)
            except analyzer.UnusableFilter as exc:
                coverage = str(exc)
        spec = (
            ("filter_rc", "measured R / C1 / C2 per (passive bundle, temperature, Vctrl) from a "
                          "3-element fit of each measured Z(jw) curve"),
            ("loop_margins", "the full (f_ref, N, Icp trim code) cross-product verdict: worst PM, "
                             "f_c/f_ref and 1 % settling over every in-window filter curve"),
            ("loop_margins_by_filter_corner", "worst case per filter curve"),
            ("kappa_by_target", "Kvco per (f_ref, N) under the three band-selection rules"),
            ("ripple_tradeoff", "control-line ripple vs. lock time per C2"),
            ("loop_ac_crosscheck", "whole-loop simulated T(jw) vs. the impedance-plus-algebra result"),
            ("filter_z", "decimated measured impedance curves"),
        )
        if coverage:
            # The analyzer assumes its required corners exist and can emit all 140
            # margin rows even for one corner. Preserve the CSV schemas without grading.
            tables = [_table_from_csv(name, BASELINE_DIR / f"{name}.csv", coverage, header_only=True)
                      for name, _ in spec]
            tables.append(DerivedTable(name="dr042_cell_comparison", columns=DR042_COLUMNS,
                                       verdict="incomplete", notes=(coverage,)))
            tables.append(DerivedTable(name="baseline_comparison", columns=PILOT_COLUMNS,
                                       description="PILOT GATE = INCOMPLETE", notes=(coverage,)))
            return tables

        new_md = buf.getvalue()
        tables = [_table_from_csv(name, outdir / f"{name}.csv", desc) for name, desc in spec]
        tables.append(_dr042_table(_read(outdir / "loop_margins.csv")))

        comp = _comparison(outdir, new_md)
        failing = [r[0] for r in comp if r[-1] != "pass"]
        gate = "GO" if not failing else "NO-GO (%d failing row(s))" % len(failing)
        tables.append(
            DerivedTable(
                name="baseline_comparison",
                description=(
                    "every metric of the pilot go/no-go gate, this run vs. baseline record "
                    f"{BASELINE}: PILOT GATE = {gate}"
                ),
                notes=(
                    "tolerances are the ratified ones; a missed row is reported, never widened",
                    "baseline: ngspice-46 / Darwin arm64; see Environment provenance for this run's "
                    "simulator and host",
                    "failing rows: " + ("none" if not failing else "; ".join(failing)),
                ),
                columns=PILOT_COLUMNS,
                rows=tuple(comp),
            )
        )
    return tables
