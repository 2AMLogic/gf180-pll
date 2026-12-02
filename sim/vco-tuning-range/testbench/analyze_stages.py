#!/usr/bin/env python3
"""gf180-pll :: vco-tuning-range :: stage-count Result section.

Reads `stage_count.csv` from `run_stages.sh` and emits the Markdown **Result**
section of the stage-count record on stdout. Every number is computed from the
CSV, never hand-typed.

The reduction and the verdict prose are the harness `derived` module's:
`../testbench-stages/derive_stages.py` ported this file's arithmetic verbatim
when the campaign migrated onto `sim/harness`, so that the migrated record
compares line by line with the one it supersedes. `run_view_from_csv()` replays
the pre-migration CSV through that module, and this file keeps only the
Markdown wrapper: the `### 0.`-`### 4.` headings, the `stage_count.csv`
static-ring note, and the two places where the record turns a harness sentence
into a lead-in for the table that follows it.

The decision this supports is DR-001 Decision 2's open question -- 3 vs 5 vs 7
stages -- judged on four things the record can measure:

  1. does the count reach the 200 MHz top of the v1 band at the SLOW corner?
  2. does it reach the 10 MHz bottom at the FAST corner?
  3. what does it cost in supply current at a matched frequency?
  4. does the ring keep full swing at the bottom of the band? (a starved ring
     that has lost swing is not a usable oscillator, and losing it is the
     specific failure mode a low stage count risks)

Usage:  analyze_stages.py <stage_count.csv>
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness.derived import PointView, RunView, load_module  # noqa: E402

_derive = load_module(
    Path(__file__).resolve().parent.parent / "testbench-stages" / "derive_stages.py"
)

_numeric = load_module(Path(__file__).resolve().parent / "_numeric.py")
read_csv_rows = _numeric.read_csv_rows


def run_view_from_csv(path) -> RunView:
    """Rebuild the harness's per-point view from a pre-migration `stage_count.csv`.

    The pre-migration runner wrote one row per (corner, band, Vctrl, stage
    count) with `fosc_hz = 0` for a ring that did not start; the harness's
    shape is one *point* per (corner, band, Vctrl) carrying that point's three
    rings as separate measurements, with a non-starting ring recorded as an
    absent (`optional`) measurement rather than a zero. This translates the
    former into the latter, which is exactly the shape change the migration
    makes.
    """
    grouped = {}
    for r in read_csv_rows(path):
        key = (r["bundle"], float(r["temp_c"]), float(r["vdd_v"]),
               int(r["band"]), float(r["vctrl_v"]))
        entry = grouped.setdefault(key, {})
        n = int(r["nstage"])
        f = float(r["fosc_hz"])
        if f > 0:  # a zero is "did not oscillate" -> no measurement at all
            entry["f%d" % n] = f
        entry["i%d" % n] = float(r["isupply_a"])
        entry["s%dhi" % n] = float(r["swing_hi_v"])
        entry["s%dlo" % n] = float(r["swing_lo_v"])

    points = []
    for (bundle, temp_c, vdd, band, vctrl), meas in grouped.items():
        view = PointView(
            corner=bundle,
            corner_id="%s_%gc_%.2fv_band%d_vc%g" % (bundle, temp_c, vdd, band, vctrl),
            temp_c=temp_c,
            vdd=vdd,
            axes={"band": "band%d" % band, "vc": "vc%g" % vctrl},
            params={"band": str(band), "vctrl": str(vctrl)},
            measurements=meas,
        )
        # derive_point() runs before derive_tables() in a real run; replay that
        # order so the derived columns are present for the reduction.
        meas.update(_derive.derive_point(view))
        points.append(view)
    return RunView(experiment="vco-tuning-range",
                   measure_names=(), points=tuple(points))


def _heading(table):
    """`### N. Title` -- the record's heading, from the table's description."""
    num, sep, text = table.description.partition(" -- ")[0].partition(". ")
    return "  ### %s%s%s%s" % (num, sep, text[:1].upper(), text[1:])


def _table(a, table):
    a("  | " + " | ".join("Stages" if c == "stages" else c for c in table.columns) + " |")
    a("  |" + "---|" * len(table.columns))
    for row in table.rows:
        a("  | " + " | ".join(row) + " |")


def _notes(a, notes):
    """Record-indent the harness's notes.

    The record body is indented two spaces. Verdict bullets and their
    continuation lines arrive already carrying that indentation (so a bullet
    sits at the body indent and its continuation one step further in), so a
    note that starts with whitespace is emitted as-is.
    """
    for note in notes:
        if note == "":
            a("")
        elif note[0].isspace():
            a(note)
        else:
            a("  " + note)


def _dead(view, n):
    """`(corner, band, vctrl)` of every point whose n-stage ring did not start."""
    return sorted(
        (p.corner, p.params["band"], p.params["vctrl"])
        for p in view.points if not p.get("f%d" % n)
    )


def main():
    view = run_view_from_csv(sys.argv[1])
    startup, band_edges, energy, swing, verdict = _derive.derive_tables(view)

    corners = sorted({p.corner for p in view.points})
    nom = "typical" if "typical" in corners else corners[0]

    o = []
    a = o.append

    # 0. start-up. The harness ends its Barkhausen paragraph with a full stop
    # and follows it with its own `optional .measure` account of every static
    # ring; the record ends that paragraph with a colon (the table answers it)
    # and describes a static ring in `stage_count.csv`'s own terms, below the
    # table.
    a(_heading(startup))
    a("")
    barkhausen = list(startup.notes)
    if "" in barkhausen:
        del barkhausen[barkhausen.index(""):]
    barkhausen[-1] = barkhausen[-1][:-1] + ":"
    _notes(a, barkhausen)
    a("")
    _table(a, startup)
    a("")
    for n in _derive.STAGES:
        dead = _dead(view, n)
        if dead:
            a("  The %s-stage ring is **static** (max = min on the measured ring" % n)
            a("  node across the whole window, despite the same start-up kick that")
            a("  dislodged the other counts) at: %s."
              % ", ".join("%s B%s @ %s V" % p for p in dead[:6]))
            a("  This is a measured outcome, not a missing measurement -- see the")
            a("  `fosc_hz = 0` convention in `stage_count.csv`.")
            a("")

    # 1. band edges
    a(_heading(band_edges))
    a("")
    _notes(a, band_edges.notes)
    a("")
    _table(a, band_edges)
    a("")

    # 2. cost at a matched frequency
    a(_heading(energy))
    a("")
    a("  Supply current of each complete ring (bias generator included) at the")
    a("  band/Vctrl point closest to 100 MHz at the nominal corner (%s), which is" % nom)
    a("  where the draft power line is quoted:")
    a("")
    _table(a, energy)
    a("")
    _notes(a, energy.notes)
    a("")

    # 3. worst-case swing. The harness's paragraph ends at "every corner."; the
    # record extends that sentence into the lead-in for the table.
    a(_heading(swing))
    a("")
    swing_intro = list(swing.notes)
    swing_intro[-1] += " Worst-case swing over the"
    _notes(a, swing_intro)
    a("  whole grid, as a fraction of that run's supply:")
    a("")
    _table(a, swing)
    a("")

    # 4. conclusion
    a(_heading(verdict))
    a("")
    _table(a, verdict)
    a("")
    _notes(a, verdict.notes)

    sys.stdout.write("\n".join(o) + "\n")


if __name__ == "__main__":
    main()
