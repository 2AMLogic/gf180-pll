#!/usr/bin/env python3
"""gf180-pll :: vco-tuning-range :: supply pushing + supply-jitter Result section.

Reads the two CSVs `run_supply.sh` writes (static pushing, transient jitter) and
emits the Markdown **Result** section of the supply record on stdout. Every
number is computed here from the CSVs, never hand-typed.

The reductions are `testbench-supply/derive_supply.py`'s -- the `sim/harness`
campaign's `derived` module, which the migrated record runs and which carries
this script's arithmetic. `run_view_from_csvs()` replays the two CSVs into the
`RunView` that module consumes (the replay `sim/tests/test_vco_supply_derive.py`
pins the superseded record's numbers with); the rendering below adds only the
Markdown. A reduction with nothing to reduce says so under its heading.

Usage:  analyze_supply.py <supply_pushing.csv> <supply_jitter.csv>
"""

import re
import sys
import textwrap
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness.derived import PointView, RawFile, RunView, load_module  # noqa: E402

_numeric = load_module(Path(__file__).resolve().parent / "_numeric.py")
read_csv_rows = _numeric.read_csv_rows
_derive = load_module(Path(__file__).resolve().parents[1] / "testbench-supply" / "derive_supply.py")

#: The pushing deck runs at the nominal PVT supply (its seven-supply axis is
#: internal) and a CSV replay of it has no ripple divisor: those rows carry the
#: reference one, so they land on the jitter grid's own points where they overlap.
NOMINAL_VDD = 3.30

#: Process bundles in run_supply.sh's all-band sweep.
SPOT_BUNDLES = ("typical", "all-slow", "all-fast")

#: Manifest params a CSV may not spell out, used when the column is absent.
DEFAULT_PARAMS = {"vctrl": "1.8", "astep": "0.1", "arip": "0.05", "tedge": "1n"}

#: `supply_jitter.csv` columns that locate a point. Every other column is a
#: measurement and is carried across under its own name; `frip_hz` is the one
#: the migrated run names differently (`jfrip`, its raw measure).
JIT_KEYS = frozenset(
    ("bundle", "temp_c", "vdd_v", "band", "vctrl_v", "ripple_div",
     "arip_v", "astep_v", "frip_hz")
)


# ------------------------------------------------------------ CSV -> RunView
def _absent_raw():
    """A declared-but-unwritten `jit.dat`, as a point with no waveform has."""
    return {
        "jit.dat": RawFile(
            name="jit.dat",
            path=Path("/nonexistent/jit.dat"),
            columns=("t", "clkq", "clks", "clkr"),
        )
    }


def run_view_from_csvs(push_csv, jit_csv, *, derive=None, joins=None):
    """A RunView holding every point of the two CSVs, both grids merged.

    The pushing rows become one point per (bundle, temperature, band) carrying
    `f1..fN`/`i1..iN` over the deck's internal supply axis; the transient rows
    become one point per (bundle, temperature, supply, band, ripple divisor)
    carrying the jitter metrics. They share a point where the two grids overlap
    -- which is how a real run's points carry both phases' measurements in one
    row, so the replay exercises the reduction the way the runner does. Each
    point is then enriched through `derive.derive_point()`, as the harness does,
    so every figure the tables cite comes from the reduction and not from here.
    """
    derive = _derive if derive is None else derive
    push, jit = read_csv_rows(push_csv), read_csv_rows(jit_csv)

    params = dict(DEFAULT_PARAMS)
    for column, name in (("vctrl_v", "vctrl"), ("astep_v", "astep"), ("arip_v", "arip")):
        value = next((r[column] for r in push + jit if r.get(column)), None)
        if value is not None:
            params[name] = value
    supplies = sorted({float(r["vdd_v"]) for r in push})
    for k, v in enumerate(supplies, start=1):
        params["vs%d" % k] = str(v)

    merged = {}

    def slot(corner, temp, vdd, band, rdiv):
        """The measurements of the point `(corner, T, V, band, ripple divisor)`."""
        key = (corner, temp, vdd, band, rdiv)
        if key not in merged:
            merged[key] = PointView(
                corner=corner,
                corner_id="%s_%gc_%.2fv_band%d_r%d" % key,
                temp_c=temp,
                vdd=vdd,
                axes={"band": "band%d" % band, "rdiv": "r%d" % rdiv},
                params=dict(params, band=str(band), w_rdiv=str(rdiv)),
                measurements={},
                raw_files=_absent_raw(),
            )
        return merged[key].measurements

    for row in push:
        measurements = slot(
            row["bundle"], float(row["temp_c"]), NOMINAL_VDD, int(row["band"]),
            derive.MAIN_RDIV,
        )
        k = supplies.index(float(row["vdd_v"])) + 1
        measurements["f%d" % k] = float(row["fosc_hz"])
        # The deck's ammeter reads the supply current negative; the CSV
        # committed its magnitude, so put the sign back before handing it to a
        # reduction that takes the magnitude itself.
        measurements["i%d" % k] = -float(row["isupply_a"])

    for row in jit:
        measurements = slot(
            row["bundle"], float(row["temp_c"]), float(row["vdd_v"]),
            int(row["band"]), int(row["ripple_div"]),
        )
        measurements.update({c: float(row[c]) for c in row if c and c not in JIT_KEYS})
        measurements["jfrip"] = float(row["frip_hz"])
        # Two derived measures the pre-migration CSV did not carry as columns,
        # computed exactly as derive_point computes them from the same inputs --
        # the record cites both.
        measurements["rip_tj_rms_pct"] = (
            100.0 * measurements["rip_tj_rms_s"] * measurements["rip_f_hz"]
        )
        measurements["floor_margin_x"] = (
            measurements["rip_tie_rms_s"] / max(measurements["quiet_tie_rms_s"], 1e-18)
        )

    points = []
    for key in sorted(merged):
        view = merged[key]
        produced = derive.derive_point(view) or {}
        points.append(
            replace(
                view,
                measurements={**view.measurements,
                              **{k: v for k, v in produced.items() if v is not None}},
            )
        )
    return RunView(
        experiment="vco-tuning-range",
        measure_names=(),
        points=tuple(points),
        joins=joins or {},
    )


# --------------------------------------------------------------- rendering
_WIDTH = 74  # the record indents this section by two spaces

_PUSHING_HEADER = (
    "  | Band | pushing, most negative | median | least negative | "
    "worst-case frequency shift over a +/-10 % rail |",
    "  |---|---|---|---|---|",
)
_STEP_HEADER = (
    "  | | df for the step | df/f | transient pushing | "
    "open-loop timing error per us |",
    "  |---|---|---|---|---|",
)
_RIPPLE_HEADER = (
    "  | | period jitter pp | period jitter RMS | TIE pp | TIE RMS |",
    "  |---|---|---|---|---|",
)
_BAND_HEADER = (
    "  | Band | f_osc (MHz) | TIE pp (ps) | period jitter RMS (% of period) |",
    "  |---|---|---|---|",
)
_FREQUENCY_HEADER = (
    "  | Ripple freq | TIE pp measured | TIE pp predicted from the step | "
    "measured/predicted |",
    # Four rules under five cells, as the committed records carry it: the table
    # lines are pinned byte-for-byte against them.
    "  |---|---|---|---|",
)


def _cap(text):
    """Upper-case the first letter, past any leading Markdown emphasis marks."""
    return re.sub("[a-z]", lambda m: m.group(0).upper(), text, count=1)


def _sentence(text):
    text = _cap(text)
    return text if text.endswith((".", "?", "!")) else text + "."


def _para(out, text):
    out.append(textwrap.fill(text, _WIDTH, initial_indent="  ", subsequent_indent="  ",
                             break_on_hyphens=False))
    out.append("")


def _bullet(out, text):
    out.append(textwrap.fill(text, _WIDTH, initial_indent="  - ", subsequent_indent="    ",
                             break_on_hyphens=False))


def _has_data(table):
    """A reduction with nothing to reduce returns one placeholder row."""
    return bool(table.rows) and table.rows[0][0] != "—"


def _open(out, heading, table):
    """Emit the heading; `True` when the table has rows to render."""
    out.append("  " + heading)
    out.append("")
    if _has_data(table):
        return True
    _para(out, _sentence(table.rows[0][-1]))
    return False


def _table(out, header, rows):
    out.extend(header)
    out.extend("  " + row for row in rows)
    out.append("")


def _pushing(out, t):
    if not _open(out, "### 1. Static supply pushing (`tb_vco_pushing.sp`)", t):
        return
    intro, *rest = t.notes
    _para(out, intro)
    _table(out, _PUSHING_HEADER, (
        "| %s | %s %%/V | %s %%/V | %s %%/V | %s %% |"
        % (band, most, median, least, shift)
        for band, _curves, most, _most_at, median, least, _least_at, shift in t.rows
    ))
    for bullet in rest[:3]:  # the worst, best and curvature citations
        _bullet(out, bullet)
    out.append("")
    for paragraph in rest[3:]:
        _para(out, paragraph)


def _step(out, t):
    if not _open(out, "### 2. Supply-step response (`tb_vco_supply_jitter.sp`)", t):
        return
    _para(out, _sentence(t.description))
    _table(out, _STEP_HEADER, (
        "| %s (%s) | %s MHz | %s %% | %s MHz/V | %s ns |"
        % (_cap(case), corner, df, frac, kvdd, tie)
        for case, corner, df, frac, kvdd, tie in t.rows
    ))
    for note in t.notes:
        _para(out, note)


def _ripple(out, t):
    if not _open(out, "### 3. Supply-ripple jitter, and the numerical floor", t):
        return
    _para(out, _sentence(t.description))

    def rows():
        for case, corner, *cells in t.rows:
            label = _cap(case)
            if case.startswith("rippled"):
                label += " (%s)" % corner
            yield "| %s | %s |" % (label, " | ".join(cells))

    _table(out, _RIPPLE_HEADER, rows())
    for note in t.notes:
        _para(out, note)


def _band(out, t):
    if not _open(out, "### 4. Band dependence", t):
        return
    _para(out, _sentence(t.description))
    _table(out, _BAND_HEADER, (
        "| %s | %s .. %s | %s | %s |" % (band, fmin, fmax, tie, pct)
        for band, _points, fmin, fmax, tie, pct, _at in t.rows
    ))


def _frequency(out, t):
    if not _open(out, "### 5. Ripple-frequency dependence, and whether these numbers project", t):
        return
    _para(out, _sentence(t.description))
    _table(out, _FREQUENCY_HEADER, (
        "| %s (%s MHz) | %s | %s | %s |" % (freq, fmhz, measured, predicted, ratio)
        for freq, _points, fmhz, measured, predicted, ratio in t.rows
    ))
    for note in t.notes:
        _para(out, note)


def _verdict(out, t):
    if not _open(out, "### 6. Conclusion", t):
        return
    for quantity, value, where, reading in t.rows:
        _bullet(out, "**%s**: %s (%s) -- %s." % (_cap(quantity), value, where, reading))
    out.append("")
    for note in t.notes:
        _para(out, note)


def render(tables):
    """The Result section: the six headings over `derive_tables()`'s output."""
    out = []
    for name, section in (
        ("supply_pushing_summary", _pushing),
        ("supply_step_response", _step),
        ("supply_ripple_jitter", _ripple),
        ("ripple_band_dependence", _band),
        ("ripple_frequency_check", _frequency),
        ("supply_verdict", _verdict),
    ):
        section(out, tables[name])
    return "\n".join(out).rstrip("\n") + "\n"


def _derive_tables(run):
    """`derive_tables(run)`, tolerating a ripple sweep with no common bundle.

    Section 5 averages only the process bundles that ran at every ripple
    divisor. A partial sweep can leave no such bundle, which the attested
    module does not handle; say so under that heading and keep every other
    section's full-grid result.
    """
    reduce_frequency = _derive._ripple_frequency

    def guarded(points, *args, **kwargs):
        try:
            return reduce_frequency(points, *args, **kwargs)
        except ZeroDivisionError:
            return _derive.DerivedTable(
                name="ripple_frequency_check",
                columns=("ripple_frequency", "note"),
                rows=(("—", (
                    "the completed ripple frequencies have no common "
                    "process bundle for a like-for-like comparison"
                )),),
                description="quasi-static model check -- no data",
            )

    _derive._ripple_frequency = guarded
    try:
        return _derive.derive_tables(run)
    finally:
        _derive._ripple_frequency = reduce_frequency


def main():
    push_csv, jit_csv = sys.argv[1:3]
    run = run_view_from_csvs(push_csv, jit_csv)
    tables = {t.name: t for t in _derive_tables(run)}
    # The legacy band comparison uses the three bundles swept at every band.
    # B5 also carries full-grid measurements for the ripple and verdict sections.
    band_points = [_derive._Point(p) for p in run.points if p.corner in SPOT_BUNDLES]
    band_table = _derive._band_dependence(band_points)
    tables[band_table.name] = band_table
    sys.stdout.write(render(tables))


if __name__ == "__main__":
    main()
