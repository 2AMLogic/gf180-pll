"""Parity test: the migrated supply reduction must reproduce the record it supersedes.

`sim/vco-tuning-range`'s supply campaign moved from the `sim/lib/simenv.sh`
runner + `jitter_extract.py` + `analyze_supply.py` trio onto `sim/harness`,
which meant re-expressing that arithmetic as the manifest's `derived` module
(`testbench-supply/derive_supply.py`). The risk a migration carries is a
*silent* one: a reduction that quietly changes a pushing coefficient, a worst
corner or a TIE would look exactly like a real electrical regression in the new
record, and would be attributed to the tooling instead of investigated.

This test removes that ambiguity without a simulator. It replays the **exact
measured grid** of the record the migration supersedes -- the 441 committed
pushing points and 90 committed transient points of
`corners/20260731-184845-0a12e6c/` -- through the new `derive_supply.py`, going
in the way a real run does (`derive_point()` per point, then
`derive_tables(run)`), and asserts every number that record's Result field
cites comes back identical.

What it therefore pins:

- `SupplyPushingParity` -- `reduce_pushing()` over each committed seven-supply
  curve, and the per-band table, worst/best corner citations, curvature and
  swing-term comparison built from them.
- `SupplyJitterTableParity` -- the step-response, ripple-jitter, band-dependence
  and ripple-frequency tables, from the committed transient metrics.
- `MigrationDeltaParity` -- the `migration_delta` table itself: replaying the
  superseded record against itself must report a zero delta, so a non-zero
  delta in a real run is a statement about the simulation and not about the
  comparison.
- `JitterExtractionMath` -- `extract_jitter()` against an analytic waveform
  whose period, TIE and jitter are known in closed form. The committed CSVs
  hold the *output* of the crossing extraction, not the waveform, so that half
  of the port cannot be replayed from them.

Both manual-invocation scripts of the superseded runner now delegate to the
same module, and two more classes pin that they add no arithmetic of their own:

- `AnalyzeSupplyCliParity` -- `analyze_supply.py` renders `derive_tables()`,
  through the same `run_view_from_csvs()` replay this suite uses, and its 31
  Markdown table lines are the committed records' own, byte for byte.
- `JitterExtractCliParity` -- `jitter_extract.py` prints exactly the 21 columns
  and per-cycle sequences `extract_jitter()` computes, and keeps its four exit
  messages.

Runs in the harness unit-test suite: no PDK, no ngspice, no network.
"""

from __future__ import annotations

import csv
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parents[1]
TESTBENCH = SIM_DIR / "vco-tuning-range" / "testbench-supply"
#: The pre-migration runner's scripts, which delegate to `TESTBENCH`'s module.
SCRIPTS = SIM_DIR / "vco-tuning-range" / "testbench"
#: The chain-head record this migration supersedes, and its committed CSVs.
SUPERSEDED_RECORD = "20260731-184845-0a12e6c"
CORNERS = SIM_DIR / "vco-tuning-range" / "corners" / SUPERSEDED_RECORD
PUSH_CSV = CORNERS / "supply_pushing.csv"
JIT_CSV = CORNERS / "supply_jitter.csv"
#: Both pre-migration records, each with its committed CSV pair and Result
#: section -- the table lines `analyze_supply.py` must keep reproducing.
PRE_MIGRATION_RECORDS = ("20260731-100401-07f4b7b", SUPERSEDED_RECORD)
RECORDS = SIM_DIR / "vco-tuning-range" / "records"

sys.path.insert(0, str(SIM_DIR))
from harness.derived import load_module, read_join_csv  # noqa: E402

analyze_supply = load_module(SCRIPTS / "analyze_supply.py")
_numeric = load_module(SCRIPTS / "_numeric.py")

#: Jitter columns the committed CSV and the migrated derived measures share by
#: name -- deliberately identical, so this replay is a straight rename-free map
#: -- and the order `jitter_extract.py` prints them in.
JIT_MEASURES = (
    "quiet_f_hz", "quiet_tj_pp_s", "quiet_tj_rms_s", "quiet_c2c_rms_s",
    "quiet_tie_pp_s", "quiet_tie_rms_s",
    "step_f_pre_hz", "step_f_post_hz", "step_df_hz", "step_kvdd_hz_per_v",
    "step_tie_per_us_s",
    "rip_f_hz", "rip_tj_pp_s", "rip_tj_rms_s", "rip_c2c_rms_s",
    "rip_tie_pp_s", "rip_tie_rms_s",
    "rip_tie_pp_pred_s", "rip_tj_pp_pred_s", "quiet_cycles", "rip_cycles",
)


def _load_derive():
    return load_module(TESTBENCH / "derive_supply.py")


def _replay_record(derive):
    """The superseded record's two grids, as a `RunView` -- the way the CLI
    analyzer replays them: through `analyze_supply.run_view_from_csvs()`, with
    the record's own CSVs as the `migration_delta` joins."""
    return analyze_supply.run_view_from_csvs(
        PUSH_CSV, JIT_CSV, derive=derive,
        joins={
            "legacy_push": read_join_csv("legacy_push", PUSH_CSV),
            "legacy_jit": read_join_csv("legacy_jit", JIT_CSV),
        },
    )


def _table_lines(markdown):
    """The Markdown table lines of a Result section, in order."""
    return [line for line in markdown.splitlines() if line.lstrip().startswith("|")]


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.derive = _load_derive()
        cls.runview = _replay_record(cls.derive)
        cls.tables = {t.name: t for t in cls.derive.derive_tables(cls.runview)}

    def table(self, name):
        self.assertIn(name, self.tables)
        return self.tables[name]

    def assertNote(self, name, fragment):
        notes = " ".join(self.table(name).notes)
        self.assertIn(fragment, notes, f"{name} notes: {notes}")


class SupplyPushingParity(_Base):
    """Section 1 of the superseded record, from its own 441 committed points."""

    def test_per_band_table(self):
        rows = {r[0]: r for r in self.table("supply_pushing_summary").rows}
        self.assertEqual(sorted(rows), ["B0", "B4", "B7"])
        # band, curves, most negative, ..., median, least negative, ..., shift
        for band, most, median, least, shift in (
            ("B0", "-35.3", "-29.0", "-24.1", "12"),
            ("B4", "-50.7", "-41.3", "-33.7", "17"),
            ("B7", "-50.1", "-44.6", "-32.7", "17"),
        ):
            row = rows[band]
            self.assertEqual(row[1], 21, band)          # 7 bundles x 3 temps
            self.assertEqual(row[2], most, band)
            self.assertEqual(row[4], median, band)
            self.assertEqual(row[5], least, band)
            self.assertEqual(row[7], shift, band)

    def test_worst_and_best_corner_citations(self):
        self.assertNote(
            "supply_pushing_summary",
            "Worst (most supply-sensitive) point: **-50.7 %/V** (-24.68 MHz/V at "
            "48.68 MHz) at ss/-40C, band 4, Vctrl 1.8 V.",
        )
        self.assertNote("supply_pushing_summary", "Best: **-24.1 %/V** at ff/-40C, band 0.")

    def test_curvature_and_swing_term(self):
        self.assertNote("supply_pushing_summary", "is 2.26 % of f_nom")
        self.assertNote("supply_pushing_summary", "-30.3 %/V")
        self.assertNote("supply_pushing_summary", "measured median of -39.4 %/V is 1.30x")

    def test_curve_count(self):
        self.assertNote("supply_pushing_summary", "63 curves of 7 points each")

    def test_verdict_reads_the_same_numbers(self):
        rows = {r[0]: r for r in self.table("supply_verdict").rows}
        self.assertEqual(rows["static supply pushing, worst corner"][1], "-50.7 %/V")
        self.assertEqual(rows["pushing linearity, worst curve"][1], "2.26 % of f_nom")


class SupplyJitterTableParity(_Base):
    """Sections 2-5 of the superseded record, from its 90 committed points."""

    def test_step_response(self):
        rows = {r[0]: r for r in self.table("supply_step_response").rows}
        for case, corner, df, frac, kvdd, tie in (
            ("worst", "all-slow/-40C/2.97V", "-4.77", "-6.08", "-47.7", "-60.8"),
            ("median", "fs/125C/3.30V", "-4.06", "-4.16", "-40.6", "-41.6"),
            ("best", "ff/-40C/3.63V", "-1.68", "-2.57", "-16.8", "-25.7"),
        ):
            self.assertEqual(rows[case][1], corner, case)
            self.assertEqual(rows[case][2], df, case)
            self.assertEqual(rows[case][3], frac, case)
            self.assertEqual(rows[case][4], kvdd, case)
            self.assertEqual(rows[case][5], tie, case)

    def test_step_response_grid_size(self):
        self.assertIn("63-point", self.table("supply_step_response").description)

    def test_ripple_jitter(self):
        rows = {r[0]: r for r in self.table("supply_ripple_jitter").rows}
        for case, corner, tjpp, tjrms, tiepp, tierms in (
            ("rippled, worst", "all-slow/-40C/2.97V", "910 ps", "320 ps", "3.37 ns", "1.02 ns"),
            ("rippled, median", "ff/-40C/3.63V", "540 ps", "191 ps", "1.69 ns", "516 ps"),
            ("rippled, best", "all-fast/125C/3.63V", "349 ps", "123 ps", "829 ps", "259 ps"),
            # The superseded record does not name the corner of the quiet row
            # (its label is fixed text), so only its four numbers are pinned.
            ("**quiet reference, worst** (numerical floor)", None,
             "2.27 ps", "0.614 ps", "9.63 ps", "2.81 ps"),
        ):
            if corner is not None:
                self.assertEqual(rows[case][1], corner, case)
            self.assertEqual(rows[case][2:], (tjpp, tjrms, tiepp, tierms), case)

    def test_numerical_floor_margin_and_worst_case_fraction(self):
        self.assertNote("supply_ripple_jitter", "is **134x** in TIE RMS")
        self.assertNote(
            "supply_ripple_jitter",
            "**2.51 % RMS period jitter** and 7.15 % peak-to-peak, at "
            "all-slow/-40C/2.97V, f_osc = 78.52 MHz.",
        )
        self.assertNote("supply_ripple_jitter", "sufficient to break")

    def test_band_dependence(self):
        rows = {r[0]: r for r in self.table("ripple_band_dependence").rows}
        self.assertEqual(sorted(rows), ["B%d" % b for b in range(8)])
        for band, fmin, fmax, tie, pct in (
            ("B0", "5.344", "8.577", "16.2 ns", "1.18"),
            ("B3", "24.18", "37.92", "4.83 ns", "1.59"),
            ("B5", "70.89", "110", "2.38 ns", "2.12"),
            ("B7", "217.1", "343.9", "924 ps", "2.33"),
        ):
            self.assertEqual(rows[band][2], fmin, band)
            self.assertEqual(rows[band][3], fmax, band)
            self.assertEqual(rows[band][4], tie, band)
            self.assertEqual(rows[band][5], pct, band)

    def test_ripple_frequency_check(self):
        rows = {r[0]: r for r in self.table("ripple_frequency_check").rows}
        for case, frip, meas, pred, ratio in (
            ("f_osc/4", "23.5", "673 ps", "303 ps", "2.22"),
            ("f_osc/16", "5.86", "1.76 ns", "1.21 ns", "1.45"),
            ("f_osc/32", "2.93", "2.99 ns", "2.44 ns", "1.23"),
        ):
            self.assertEqual(rows[case][2], frip, case)
            self.assertEqual(rows[case][3], meas, case)
            self.assertEqual(rows[case][4], pred, case)
            self.assertEqual(rows[case][5], ratio, case)

    def test_projection_is_withheld_with_the_same_reasoning(self):
        self.assertNote(
            "ripple_frequency_check",
            "the measured/predicted ratio spans 1.22 .. 2.29 (median 1.45)",
        )
        self.assertNote("ripple_frequency_check", "must be **measured**, not extrapolated")

    def test_verdict_reads_the_same_numbers(self):
        rows = {r[0]: r for r in self.table("supply_verdict").rows}
        self.assertEqual(rows["supply-ripple TIE, worst corner"][1], "3.37 ns peak-to-peak")
        self.assertEqual(
            rows["supply-ripple period jitter, worst corner"][1], "2.51 % RMS of the period"
        )
        self.assertIn("BREAKS", rows["supply-ripple period jitter, worst corner"][3])
        self.assertEqual(
            rows["margin over the solver's numerical floor"][1], "134x in TIE RMS"
        )


class MigrationDeltaParity(_Base):
    """The comparison itself: the superseded record against itself is zero."""

    def test_every_quantity_is_compared(self):
        rows = {r[0]: r for r in self.table("migration_delta").rows}
        self.assertIn("fosc_hz", rows)
        self.assertIn("rip_tie_pp_s", rows)
        self.assertEqual(rows["fosc_hz"][1], 441)
        self.assertEqual(rows["rip_tie_pp_s"][1], 90)

    def test_replaying_a_record_against_itself_reports_no_delta(self):
        for row in self.table("migration_delta").rows:
            if not row[1]:
                continue
            self.assertLess(float(row[3]), 1e-9, f"{row[0]} moved: {row}")


class JitterExtractionMath(unittest.TestCase):
    """`extract_jitter()` against a waveform whose jitter is known in closed form.

    The committed CSVs hold the extraction's *output*, so they cannot pin the
    crossing arithmetic itself. This does: a clock whose rising edges are placed
    analytically, one channel unmodulated and one frequency-modulated by a
    known sinusoid, sampled densely enough that linear interpolation of the
    crossing is exact to well under the tolerances asserted.
    """

    F0 = 100e6
    VSUP = 3.3
    NCYC = 128
    OVERSAMPLE = 400

    @classmethod
    def setUpClass(cls):
        cls.derive = _load_derive()

    def _clock(self, t, phase_of):
        """A triangle clock: linear through the threshold, so interpolation is exact."""
        return [self.VSUP * (phase_of(x) % 1.0) for x in t]

    def test_unmodulated_clock_has_no_jitter(self):
        dt = 1.0 / (self.F0 * self.OVERSAMPLE)
        n = int(self.NCYC / self.F0 / dt)
        t = [i * dt for i in range(n)]
        y = self._clock(t, lambda x: self.F0 * x)
        out = self.derive.extract_jitter(
            t, y, y, y, vsup=self.VSUP, tsettle=0.0, tstepon=self.NCYC / self.F0 / 2,
            astep=0.1, arip=0.05, frip=self.F0 / 16,
        )
        self.assertIsNotNone(out)
        self.assertAlmostEqual(out["quiet_f_hz"] / self.F0, 1.0, places=6)
        period = 1.0 / self.F0
        self.assertLess(out["quiet_tj_pp_s"], 1e-6 * period)
        self.assertLess(out["quiet_tie_pp_s"], 1e-6 * period)

    def test_frequency_modulated_clock_reports_the_analytic_tie(self):
        """f(t) = f0 (1 + m sin 2*pi*fr*t)  =>  TIE_pp = m*f0/(pi*fr*f0) ... """
        fr = self.F0 / 16
        m = 0.02
        # phase(t) = f0*t - (m*f0/(2*pi*fr)) * (cos(2*pi*fr*t) - 1)
        amp = m * self.F0 / (2 * math.pi * fr)

        def phase(x):
            return self.F0 * x - amp * (math.cos(2 * math.pi * fr * x) - 1.0)

        dt = 1.0 / (self.F0 * self.OVERSAMPLE)
        n = int(self.NCYC / self.F0 / dt)
        t = [i * dt for i in range(n)]
        quiet = self._clock(t, lambda x: self.F0 * x)
        modulated = self._clock(t, phase)
        out = self.derive.extract_jitter(
            t, quiet, quiet, modulated, vsup=self.VSUP, tsettle=0.0,
            tstepon=self.NCYC / self.F0 / 2, astep=0.1, arip=0.05, frip=fr,
        )
        self.assertIsNotNone(out)
        # Excess phase of amplitude `amp` cycles is a time error of amp/f0
        # peak, so 2*amp/f0 peak-to-peak.
        expected_tie_pp = 2 * amp / self.F0
        # 1.5 % of the closed form: the crossings sample the modulation at
        # discrete cycles, so the analytic extremes are approached, not hit.
        self.assertAlmostEqual(out["rip_tie_pp_s"] / expected_tie_pp, 1.0, delta=0.03)
        # Period modulation: T(t) ~ (1/f0)(1 - m sin), so 2*m/f0 peak-to-peak.
        self.assertAlmostEqual(out["rip_tj_pp_s"] / (2 * m / self.F0), 1.0, delta=0.05)

    def test_too_few_crossings_is_data_not_an_error(self):
        dt = 1.0 / (self.F0 * self.OVERSAMPLE)
        n = int(4 / self.F0 / dt)  # four cycles: below MIN_CROSSINGS
        t = [i * dt for i in range(n)]
        y = self._clock(t, lambda x: self.F0 * x)
        self.assertIsNone(
            self.derive.extract_jitter(
                t, y, y, y, vsup=self.VSUP, tsettle=0.0, tstepon=1e-9,
                astep=0.1, arip=0.05, frip=self.F0 / 16,
            )
        )


class AnalyzeSupplyCliParity(unittest.TestCase):
    """`analyze_supply.py` renders `derive_tables()`; its tables are the records' own.

    The script is a thin Markdown formatter over the same `run_view_from_csvs()`
    replay the classes above pin, so every table line is pinned here against
    what each committed record carries -- byte for byte, down to the four-rule
    separator under section 5's five-column header. The prose is
    `derive_tables()`'s own notes re-wrapped, so its figures are checked with
    the wrapping undone.
    """

    def _render(self, push=PUSH_CSV, jit=JIT_CSV):
        proc = subprocess.run(
            [sys.executable, SCRIPTS / "analyze_supply.py", push, jit],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout

    def _change_one_row(self, source, match, column, value):
        rows = _numeric.read_csv_rows(source)
        row = next(r for r in rows if all(r[k] == v for k, v in match.items()))
        row[column] = value
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / source.name
        with path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
        return path

    def test_table_lines_are_each_committed_records_own(self):
        for record in PRE_MIGRATION_RECORDS:
            with self.subTest(record=record):
                committed = (RECORDS / ("%s.md" % record)).read_text()
                self.assertEqual(len(_table_lines(committed)), 31)
                corners = CORNERS.with_name(record)
                out = self._render(corners / PUSH_CSV.name, corners / JIT_CSV.name)
                self.assertEqual(_table_lines(out), _table_lines(committed))

    def test_equivalent_voltage_spellings_preserve_pushing(self):
        push = self._change_one_row(PUSH_CSV, {"vdd_v": "3.30"}, "vdd_v", "3.3")
        self.assertEqual(self._render(push=push), self._render())

    def test_band_sweep_excludes_full_grid_only_bundles(self):
        jit = self._change_one_row(
            JIT_CSV, {"bundle": "ff", "temp_c": "27", "vdd_v": "3.30",
                      "band": "5", "ripple_div": "16"}, "rip_tie_pp_s", "5e-9",
        )
        out = self._render(jit=jit)
        self.assertIn("  | B5 | 70.89 .. 110 | 2.38 ns | 2.12 |", _table_lines(out))
        self.assertIn("5 ns peak-to-peak (ff/27C/3.30V)", " ".join(out.split()))

    def test_partial_ripple_sweep_without_common_bundle_keeps_other_sections(self):
        rows = _numeric.read_csv_rows(JIT_CSV)
        keep = [
            r for r in rows
            if r["ripple_div"] == "16"
            or (r["ripple_div"] == "4" and r["bundle"] == "typical")
            or (r["ripple_div"] == "32" and r["bundle"] == "all-fast")
        ]
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / JIT_CSV.name
        with path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(keep)
        out = self._render(jit=path)
        headings = [line.split()[1] for line in out.splitlines() if line.strip().startswith("### ")]
        self.assertEqual(headings, ["1.", "2.", "3.", "4.", "5.", "6."])
        self.assertIn("no common process bundle", " ".join(out.split()))
        self.assertIn("**-50.7 %/V**", " ".join(out.split()))

    def test_six_sections_carry_the_records_figures(self):
        out = self._render()
        headings = [line.split()[1] for line in out.splitlines() if line.strip().startswith("### ")]
        self.assertEqual(headings, ["1.", "2.", "3.", "4.", "5.", "6."])
        prose = " ".join(out.split())
        for figure in (
            "63 curves of 7 points each",
            "**-50.7 %/V**",
            "is 2.26 % of f_nom",
            "measured median of -39.4 %/V is 1.30x that floor",
            "over the 63-point mandated PVT grid",
            "**134x** in TIE RMS",
            "**2.51 % RMS period jitter** and 7.15 % peak-to-peak, at "
            "all-slow/-40C/2.97V, f_osc = 78.52 MHz.",
            "spans 1.22 .. 2.29 (median 1.45)",
            "must be **measured**, not extrapolated",
            "Supply-ripple TIE, worst corner**: 3.37 ns peak-to-peak",
            "**This does not by itself supersede DR-001 Decision 2.**",
        ):
            self.assertIn(figure, prose)

    def test_a_campaign_with_no_results_says_so_under_every_heading(self):
        """Header-only CSVs: each section keeps its heading and names what is missing."""
        with tempfile.TemporaryDirectory() as tmp:
            push = Path(tmp) / "supply_pushing.csv"
            push.write_text("# campaign: vco-tuning-range (supply pushing)\n"
                            "bundle,temp_c,band,vctrl_v,vdd_v,fosc_hz,isupply_a\n")
            jit = Path(tmp) / "supply_jitter.csv"
            jit.write_text("bundle,temp_c,vdd_v,band,vctrl_v,ripple_div,arip_v,astep_v,frip_hz,"
                           + ",".join(JIT_MEASURES) + "\n")
            out = self._render(push, jit)
        self.assertEqual(_table_lines(out), [])
        self.assertEqual(out.count("### "), 6)
        for placeholder in (
            "No pushing curve completed.", "No step measurement completed.",
            "No ripple measurement completed.", "Fewer than two band codes completed.",
            "Fewer than two ripple frequencies completed.", "No data.",
        ):
            self.assertIn(placeholder, " ".join(out.split()))


class JitterExtractCliParity(unittest.TestCase):
    """`jitter_extract.py` is a front end over `extract_jitter()`, nothing more.

    On a synthetic three-channel `jit.dat` -- one channel stepped and one
    sinusoidally rippled, so every column including the quasi-static predictions
    is live -- the script's stdout row and periods CSV are checked against what
    `extract_jitter(..., with_sequences=True)` computes from the same parsed
    waveform. That pins the wrapper's own work: column order, formatting, and
    the zero the row carries for a prediction when there is no ripple. The
    arithmetic behind it is `JitterExtractionMath`'s, against the closed form.
    """

    F0 = 100e6
    VSUP = 3.3
    NCYC = 128
    OVERSAMPLE = 400
    #: The stepped channel's frequency drops this fraction after the step.
    DROP = 0.04
    #: The rippled channel's fractional FM depth, at f_osc/16.
    DEPTH = 0.02

    @classmethod
    def setUpClass(cls):
        cls.derive = _load_derive()
        cls.tstepon, cls.frip = cls.NCYC / cls.F0 / 2, cls.F0 / 16
        cls.tsettle, cls.astep, cls.arip = 4 / cls.F0, 0.1, 0.05

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.dat = self.work / "jit.dat"
        self._write_waveform(self.dat)

    def _write_waveform(self, path):
        """The deck's `wr_singlescale` layout: `t clkq clks clkr` per print step."""
        dt = 1.0 / (self.F0 * self.OVERSAMPLE)
        t = [i * dt for i in range(int(self.NCYC / self.F0 / dt))]
        amp = self.DEPTH * self.F0 / (2 * math.pi * self.frip)

        def stepped(x):
            if x < self.tstepon:
                return self.F0 * x
            return self.F0 * self.tstepon + self.F0 * (1.0 - self.DROP) * (x - self.tstepon)

        def rippled(x):
            return self.F0 * x - amp * (math.cos(2 * math.pi * self.frip * x) - 1.0)

        # A triangle clock is linear through the threshold, so the interpolated
        # crossing is exact.
        channels = [
            [self.VSUP * (phase(x) % 1.0) for x in t]
            for phase in (lambda x: self.F0 * x, stepped, rippled)
        ]
        with open(path, "w") as fh:
            for i, x in enumerate(t):
                fh.write("%.10g %s\n" % (x, " ".join("%.10g" % c[i] for c in channels)))

    def _cli(self, dat, **override):
        args = {
            "tsettle": self.tsettle, "tstepon": self.tstepon, "arip": self.arip,
        }
        args.update(override)
        return subprocess.run(
            [sys.executable, SCRIPTS / "jitter_extract.py", dat, "%g" % self.VSUP,
             "%g" % args["tsettle"], "%g" % args["tstepon"], "%g" % self.astep,
             "%g" % args["arip"], "%g" % self.frip, self.work / "periods.csv"],
            capture_output=True, text=True, check=False,
        )

    def _oracle(self):
        """What the wrapper should print, from the same parsed waveform."""
        t, ys = _numeric.read_columns(self.dat)
        metrics = self.derive.extract_jitter(
            t, ys[0], ys[1], ys[2], self.VSUP, self.tsettle, self.tstepon,
            self.astep, self.arip, self.frip, with_sequences=True,
        )
        row = ",".join("%.6g" % metrics.get(name, 0.0) for name in JIT_MEASURES) + "\n"
        return metrics, row

    def test_stdout_row_is_extract_jitters_21_columns(self):
        proc = self._cli(self.dat)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        metrics, row = self._oracle()
        self.assertEqual(proc.stdout, row)
        # The waveform exercises every column: the predictions are not the
        # no-ripple zero, and the step moved the frequency.
        self.assertGreater(metrics["rip_tie_pp_pred_s"], 0.0)
        self.assertLess(metrics["step_df_hz"], 0.0)

    def test_periods_csv_is_extract_jitters_sequences(self):
        proc = self._cli(self.dat)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        mq, ms, mr = self._oracle()[0]["_seq"]
        expected = [
            "# per-cycle period and TIE sequences, one row per measured cycle\n",
            "# vsup=%g tsettle=%g tstepon=%g astep=%g arip=%g frip=%g\n"
            % (self.VSUP, self.tsettle, self.tstepon, self.astep, self.arip, self.frip),
            "cycle,quiet_t_s,quiet_period_s,quiet_tie_s,step_t_s,step_period_s,"
            "step_tie_s,ripple_t_s,ripple_period_s,ripple_tie_s\n",
        ]
        for i in range(min(len(mq["per"]), len(ms["per"]), len(mr["per"]))):
            expected.append(
                "%d,%.10g,%.6g,%.6g,%.10g,%.6g,%.6g,%.10g,%.6g,%.6g\n"
                % (i, mq["ts"][i], mq["per"][i], mq["tie"][i],
                   ms["ts"][i], ms["per"][i], ms["tie"][i],
                   mr["ts"][i], mr["per"][i], mr["tie"][i])
            )
        self.assertEqual((self.work / "periods.csv").read_text(), "".join(expected))

    def test_no_ripple_zeroes_only_the_two_predictions(self):
        without = dict(zip(JIT_MEASURES, self._cli(self.dat, arip=0.0).stdout.strip().split(",")))
        with_ripple = dict(zip(JIT_MEASURES, self._cli(self.dat).stdout.strip().split(",")))
        self.assertEqual((without["rip_tie_pp_pred_s"], without["rip_tj_pp_pred_s"]), ("0", "0"))
        self.assertEqual(
            {name for name in JIT_MEASURES if with_ripple[name] != without[name]},
            {"rip_tie_pp_pred_s", "rip_tj_pp_pred_s"},
        )

    def test_exit_messages_are_unchanged(self):
        five = self.work / "five_columns.dat"
        five.write_text("".join(line + " 0\n" for line in self.dat.read_text().splitlines()[:200]))
        empty = self.work / "empty.dat"
        empty.write_text("")
        for label, dat, override, message in (
            ("bad column count", five, {}, "jitter_extract: unexpected column count 5"),
            ("no numeric rows", empty, {}, "jitter_extract: no numeric rows in %s" % empty),
            ("too few crossings", self.dat, {"tsettle": (self.NCYC - 4) / self.F0},
             "jitter_extract: too few crossings (deck window too short)"),
            ("step outside the window", self.dat, {"tstepon": (self.NCYC - 3) / self.F0},
             "jitter_extract: step lands outside the measured window"),
        ):
            with self.subTest(label):
                proc = self._cli(dat, **override)
                self.assertEqual(proc.returncode, 1, proc.stderr)
                self.assertEqual(proc.stderr.strip(), message)
                self.assertEqual(proc.stdout, "")


class ManifestShape(unittest.TestCase):
    """The manifest declares exactly what the reduction produces."""

    @classmethod
    def setUpClass(cls):
        import json

        cls.manifest = json.loads((TESTBENCH / "tb.json").read_text())
        cls.derive = _load_derive()

    def test_declared_tables_match_derive_tables(self):
        declared = set(self.manifest["derived"]["tables"])
        produced = {t.name for t in self.derive.derive_tables(_replay_record(self.derive))}
        self.assertEqual(declared, produced)

    def test_joins_point_at_the_superseded_record(self):
        joins = self.manifest["derived"]["joins"]
        self.assertIn(SUPERSEDED_RECORD, joins["legacy_push"])
        self.assertIn(SUPERSEDED_RECORD, joins["legacy_jit"])
        self.assertEqual(self.derive.SUPERSEDED_RECORD, SUPERSEDED_RECORD)

    def test_both_phases_are_declared_with_their_own_deck(self):
        phases = self.manifest["phases"]
        self.assertEqual(list(phases), ["push", "jit"])
        for name in phases:
            self.assertTrue((TESTBENCH / phases[name]["netlist"]).is_file(), name)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
