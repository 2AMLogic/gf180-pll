"""The closed-loop re-pin delta document (#828).

`sim/REPIN-DELTAS-f6eeac7-closed-loop.md` makes claims a reader cannot check
by eye, and each is asserted here instead of trusted:

- **Its delta table is generated, not typed.** The fenced `record_delta.py`
  command must keep working against the committed records and its output must
  still be what the document shows.

- **The three per-corner verdict flips are exactly the ones stated.**
  `typical` PASS -> FAIL on `spur_dbc_200m`; `ff` and `sf` FAIL -> PASS. Unlike
  the sibling groups this pair deliberately carries findings, so it cannot be
  added to `test_record_delta.py::PAIRS` (that test asserts zero findings);
  it lives in this dedicated module instead, shaped like
  `test_repin_deltas_lock_divider.py`.

- **The overlap-point figures agree between the document and the record.**
  The document's side-by-side table and the new record's `SIMULATOR EXPOSURE`
  bullet state the same numbers for the same corner; both are asserted, plus
  the 6.06 dB simulator-vs-PDK arithmetic the prose derives from them.

Scope across #828: the document grows one section per directory increment.
Later increments should extend this module (new pairs, new flip assertions)
rather than add siblings; the regeneration test already iterates every
command the document prints, so an appended section is covered for table
drift automatically. Tests here read committed files only; no simulator runs.

Run:  python3 -m unittest discover -s sim/tests -v
"""

from __future__ import annotations

import csv
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SIM_DIR.parent
sys.path.insert(0, str(SIM_DIR / "lib"))

import record_delta  # noqa: E402
from _repin_doc_check import REGEN, RepinGeneratedTablesMixin  # noqa: E402

DOC = SIM_DIR / "REPIN-DELTAS-f6eeac7-closed-loop.md"
OLD_ID = "20260816-132150-5f405e7"
NEW_ID = "20261118-212630-1649033"
OLD_REC = SIM_DIR / "reference-spur" / "records" / f"{OLD_ID}.md"
NEW_REC = SIM_DIR / "reference-spur" / "records" / f"{NEW_ID}.md"

#: corner-id -> (old verdict is PASS, new verdict is PASS)
EXPECTED_FLIPS = {
    "typical_27c_3.30v_vs1p795": (True, False),
    "ff_-40c_3.63v_vs2p430": (False, True),
    "sf_-40c_2.97v_vs1p677": (False, True),
}

#: (spur_dbc, spur_dbc_200m, spur_tie_dbc, tie_pk_ps) at the overlap corner.
OVERLAP = {
    "predecessor": ("-58.36", "-55.87", "-56.13", "3.31"),
    "ngspice-46 f6eeac7": ("-62.01", "-59.51", "-58.12", "2.63"),
    "ngspice-47 f6eeac7": ("-55.95", "-53.45", "-53.94", "4.26"),
}


OLD_CSV = SIM_DIR / "reference-spur" / "corners" / OLD_ID / "spur_by_corner.csv"
NEW_CSV = SIM_DIR / "reference-spur" / "corners" / NEW_ID / "spur_by_corner.csv"


def _csv_200m(path):
    """corner_id -> spur_dbc_at_200mhz (the document's `spur_dbc_200m`)."""
    with path.open(encoding="utf-8") as fh:
        rows = csv.DictReader(ln for ln in fh if not ln.startswith("#"))
        return {r["corner_id"]: float(r["spur_dbc_at_200mhz"]) for r in rows}


def _doc_text() -> str:
    return DOC.read_text(encoding="utf-8")


def _compare():
    return record_delta.compare(OLD_REC, NEW_REC)


def _flip_rows(lines):
    """(corner, old, new) from the 'Per-corner verdict flips' table."""
    rows, on = [], False
    for ln in lines:
        if ln.startswith("**Per-corner verdict flips**"):
            on = True
            continue
        if on and ln.startswith("| `"):
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if len(cells) == 4:
                rows.append((cells[1].strip("`"), cells[2], cells[3]))
        elif on and rows and not ln.strip().startswith("|"):
            break
    return rows


class TheDocumentsTablesAreGenerated(RepinGeneratedTablesMixin,
                                     unittest.TestCase):
    DOC = DOC

    #: The generator's own `###` heading is replaced by the document's
    #: section heading, so heading lines are not compared.
    CHECK_GENERATOR_HEADINGS = False

    def test_the_document_and_records_exist_and_a_command_is_named(self):
        for p in (DOC, OLD_REC, NEW_REC):
            self.assertTrue(p.is_file(), f"{p} missing")
        self.assertTrue(REGEN.findall(_doc_text()),
                        "no regeneration command found in the document")


class ThePerCornerVerdictFlips(unittest.TestCase):
    def test_exactly_three_findings(self):
        _lines, findings = _compare()
        self.assertEqual(findings, 3,
                         "the document accounts for exactly three findings")

    def test_each_flip_goes_the_stated_direction(self):
        lines, _ = _compare()
        rows = _flip_rows(lines)
        self.assertEqual(sorted(r[0] for r in rows), sorted(EXPECTED_FLIPS),
                         "\n".join(lines))
        for corner, old, new in rows:
            with self.subTest(corner=corner):
                old_pass, new_pass = EXPECTED_FLIPS[corner]
                self.assertEqual(old == "PASS", old_pass, f"old={old!r}")
                self.assertEqual(new == "PASS", new_pass, f"new={new!r}")
                for verdict in (old, new):
                    if verdict != "PASS":
                        self.assertTrue(verdict.startswith("FAIL"), verdict)
                        self.assertIn("spur_dbc_200m max=-55", verdict)

    def test_the_document_shows_the_same_flips(self):
        text = _doc_text()
        self.assertIn("**PASS → FAIL**", text)
        self.assertEqual(text.count("FAIL → PASS"), 2)
        for corner in EXPECTED_FLIPS:
            self.assertIn(f"`{corner}`", text)

    def test_the_stated_limits_did_not_move(self):
        lines, _ = _compare()
        self.assertIn("**Stated limits**: identical in both records.", lines)


class TheOverlapPointFigures(unittest.TestCase):
    """Document table and record bullet must tell the same story."""

    #: doc-table measurement name -> index into the OVERLAP tuples
    ROWS = {"spur_dbc": 0, "spur_dbc_200m": 1, "spur_tie_dbc": 2, "tie_pk_ps": 3}

    def _doc_row(self, name):
        m = re.search(rf"^\| `{name}`(?: \(max -55\))? \|(.*)\|$",
                      _doc_text(), re.MULTILINE)
        self.assertIsNotNone(m, f"overlap row for {name} missing")
        cells = [c.strip() for c in m.group(1).split("|")]
        self.assertEqual(len(cells), 3, cells)
        # The document prints some rows to 3 decimals; the record bullet
        # rounds to 2. Compare at the coarser precision.
        return [f"{float(re.match(r'-?\d+\.\d+', c).group(0)):.2f}"
                for c in cells]

    def test_the_document_table_matches_the_expected_figures(self):
        order = list(OVERLAP)
        for name, idx in self.ROWS.items():
            with self.subTest(measurement=name):
                self.assertEqual(self._doc_row(name),
                                 [OVERLAP[k][idx] for k in order])

    def test_the_record_exposure_bullet_states_the_same_figures(self):
        rec = NEW_REC.read_text(encoding="utf-8")
        self.assertIn("SIMULATOR EXPOSURE", rec)
        for label, vals in OVERLAP.items():
            with self.subTest(column=label):
                a, b, c, d = vals
                self.assertIn(f"{a} / {b} / {c} dBc / {d} ps", rec)
        # The spur_dbc_200m column is the one the flip hangs on.
        self.assertIn("-53.45", rec)

    def test_the_simulator_effect_arithmetic(self):
        s46 = float(OVERLAP["ngspice-46 f6eeac7"][0])
        s47 = float(OVERLAP["ngspice-47 f6eeac7"][0])
        pred = float(OVERLAP["predecessor"][0])
        self.assertAlmostEqual(abs(s46 - s47), 6.06, places=2)
        self.assertAlmostEqual(abs(pred - s46), 3.65, places=2)
        text, rec = _doc_text(), NEW_REC.read_text(encoding="utf-8")
        self.assertIn("6.06 dB", text)
        self.assertIn("6.06 dB", rec)

    def test_the_overlap_corner_is_the_typical_flip_corner(self):
        self.assertIn("typical_27c_3.30v_vs1p795", EXPECTED_FLIPS)
        self.assertIn("`typical_27c_3.30v_vs1p795`, 1/1 ok", _doc_text())
        # ngspice-46 under the new PDK passes where ngspice-47 fails: the
        # flip at this corner is a simulator effect, as stated.
        self.assertLessEqual(float(OVERLAP["ngspice-46 f6eeac7"][1]), -55.0)
        self.assertGreater(float(OVERLAP["ngspice-47 f6eeac7"][1]), -55.0)


class PllTopSmokeReplay(unittest.TestCase):
    """Check the re-pin against the frozen seven-check bench and both raw logs."""

    def test_input_and_reported_deltas(self):
        campaign = SIM_DIR / "pll-top-smoke"
        (row,) = (
            line
            for line in _doc_text().splitlines()
            if line.startswith("| `pll-top-smoke` |")
        )
        ids = re.findall(r"`(\d{8}-\d{6}-[a-f0-9]{7})`", row)
        self.assertEqual(len(ids), 2, row)
        previous, replay = ids
        self.assertEqual(previous, "20260802-160926-8456ff3")
        snapshots = campaign / "netlist-snapshots"
        self.assertEqual(
            (snapshots / f"{previous}.spice").read_bytes(),
            (snapshots / f"{replay}.spice").read_bytes(),
        )
        record = (campaign / "records" / f"{replay}.md").read_text()
        self.assertIn(f"- **Supersedes**: {previous}\n", record)

        # The batch-mode log repeats measurements after the .control block.
        # The legacy runner reads the first evaluation of each measurement.
        logs = []
        settings = []
        for rid in ids:
            path = campaign / "corners" / rid / "typical_27c_3.30v.log"
            deck, output = path.read_text().split("==== ngspice output ====")
            # Compare all parameter cards, temperature and PDK library sections.
            # The absolute installation directory varies between recording hosts.
            settings.append(
                [
                    re.sub(r'"[^"]*/libs\.tech/', '"libs.tech/', line)
                    for line in deck.splitlines()
                    if line.startswith((".param ", ".lib ", ".temp ", ".option "))
                    or (line.startswith(".include ") and "libs.tech/" in line)
                ]
            )
            first = output.split("Measurements for Transient Analysis")[1]
            logs.append(
                dict(re.findall(r"^(\w+)\s+=\s+([-+.\deE]+)\b", first, re.MULTILINE))
            )

        self.assertEqual(settings[0], settings[1])

        # The record tabulates magnitudes for phase and residual error. All
        # other gated quantities on this bench are positive physical values.
        measures = {
            "ferr": 1,
            "phi_b": 10**9,
            "nmeas": 1,
            "fout": Decimal("1e-6"),
            "lock_lvl": 1,
            "vctrl_min": 1,
            "vctrl_max": 1,
            "dn_lvl": 1,
        }
        rows = [line for line in record.splitlines() if re.match(r"^\| [1-7] \|", line)]
        self.assertEqual(len(rows), len(measures))
        seen = set()
        for line in rows:
            _, quantity, _, old, new, delta, _ = (
                c.strip() for c in line.strip("|").split("|")
            )
            measure = re.search(r"`(\w+)`", quantity).group(1)
            with self.subTest(measure=measure):
                seen.add(measure)
                values = [Decimal(log[measure]) * measures[measure] for log in logs]
                if measure in ("phi_b", "ferr"):
                    values = [abs(value) for value in values]
                self.assertEqual([Decimal(old), Decimal(new)], values)
                self.assertEqual(Decimal(delta), values[1] - values[0])
        self.assertEqual(seen, set(measures))


class TheDispositionTableAndDerivedProse(unittest.TestCase):
    """Hand-maintained figures, each checked against an independent source."""

    @staticmethod
    def _norm(text):
        return text.replace("\u2212", "-")

    def _maxima(self, name):
        """(old_max, new_max) of a measurement from the generated delta table."""
        lines, _ = _compare()
        rows = [ln for ln in lines if ln.startswith(f"| `spur` | `{name}` |")]
        self.assertEqual(len(rows), 1, rows)
        cells = [c.strip() for c in rows[0].strip().strip("|").split("|")]
        return tuple(float(c.split("..")[1]) for c in cells[3:5])

    def _disposition_rows(self):
        """{corner: (old cell, new cell)} from the Disposition table only.

        The table is located by its header row, and only its contiguous
        data rows are collected: a corner listed in some other table is
        simply absent here, and one that appears twice is rejected rather
        than silently matched in whichever copy happens to fit the value
        pattern.
        """
        lines = self._norm(_doc_text()).splitlines()
        # Scoped to the `reference-spur` section: the later #828 sections carry
        # generated tables whose header rows also begin "| corner |".
        start = lines.index("## `reference-spur`")
        end = next(i for i in range(start + 1, len(lines))
                   if lines[i].startswith("## "))
        heads = [i for i in range(start, end)
                 if lines[i].startswith("| corner |")]
        self.assertEqual(len(heads), 1,
                         f"Disposition table header rows at {heads}, "
                         "expected exactly one")
        table = {}
        for ln in lines[heads[0] + 1:]:
            if not ln.startswith("|"):
                break
            if not re.search(r"[`a-zA-Z]", ln):
                continue  # the |---| separator
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            self.assertEqual(len(cells), 4, cells)
            corner = cells[0].strip("`")
            self.assertNotIn(corner, table,
                             f"{corner} occurs more than once in the "
                             f"Disposition table")
            table[corner] = (cells[1], cells[2])
        return table

    def test_each_disposition_row_matches_both_csvs(self):
        old, new = _csv_200m(OLD_CSV), _csv_200m(NEW_CSV)
        table = self._disposition_rows()
        self.assertEqual(sorted(table), sorted(EXPECTED_FLIPS),
                         "each expected corner must occur exactly once in "
                         "the Disposition table")
        for corner in EXPECTED_FLIPS:
            with self.subTest(corner=corner):
                old_cell, new_cell = table[corner]
                m = re.fullmatch(r"(-\d+\.\d+) \((?:PASS|FAIL)\)", old_cell)
                self.assertIsNotNone(m, f"{corner}: old cell {old_cell!r}")
                self.assertEqual(m.group(1), f"{old[corner]:.2f}")
                self.assertEqual(new_cell, f"{new[corner]:.2f}")

    def _prose(self):
        return re.sub(r"\s+", " ", self._norm(_doc_text()))

    def test_pdk_movement_prose_is_the_pinned_overlap_arithmetic(self):
        d = abs(float(OVERLAP["ngspice-46 f6eeac7"][0])
                - float(OVERLAP["predecessor"][0]))
        self.assertIn(f"moves it by {d:.2f} dB in the", self._prose())

    def test_worsening_at_200mhz_prose(self):
        old, new = self._maxima("spur_dbc_200m")
        self.assertIn(f"moves from {old:.2f} to {new:.2f} dBc, "
                      f"i.e. **{abs(new - old):.2f} dB worse**", self._prose())

    def test_150mhz_worst_margin_and_previous_prose(self):
        old, new = self._maxima("spur_dbc")
        margin = abs(-55.0 - new)
        prose = self._prose()
        self.assertIn(f"(worst {new:.2f} dBc, `typical`, only "
                      f"{margin:.2f} dB of margin; previously {old:.2f})", prose)


class LoopDynamicsProvenance(unittest.TestCase):
    """The `loop-dynamics` successor's unattributed simulator, recovered.

    Record `20261111-092132-343bafa` says "Executing simulator: unattributed
    (99)" because the harness cannot see inside a batch job. The archived
    fleet job outputs can, and the recovered mapping is committed beside the
    record's raw logs as `executing-simulator-provenance.csv`. Everything the
    `## loop-dynamics` section of the document claims from that CSV is
    re-derived here from committed files only -- no simulator runs, no
    network: the byte-match itself is recomputed as sha256 over each
    committed corner log, so a CSV row that drifted from the evidence it
    speaks for fails rather than trusts.
    """

    RECORD_ID = "20261111-092132-343bafa"
    BASELINE_ID = "20260731-202550-82af5a9"
    PIN = "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
    INIT = "d6efd5b23e4c9bcb6d97e0516269077b983e81ac453ca7ec74f412cfc0efd385"
    AMI = "ami-095c25ae241a4d360"
    IMAGE_BUILT_AT = "2026-11-06T02:46:10Z"

    @classmethod
    def _rows(cls):
        campaign = SIM_DIR / "loop-dynamics"
        csv_path = campaign / "corners" / cls.RECORD_ID / "executing-simulator-provenance.csv"
        with csv_path.open(encoding="utf-8") as fh:
            return list(csv.DictReader(ln for ln in fh if not ln.startswith("#")))

    def test_every_committed_corner_log_is_covered_and_byte_matched(self):
        corners_dir = SIM_DIR / "loop-dynamics" / "corners" / self.RECORD_ID
        committed = {p.stem: p for p in corners_dir.glob("*.log")}
        rows = self._rows()
        self.assertEqual(sorted(r["corner_id"] for r in rows),
                         sorted(committed),
                         "the CSV must cover exactly the committed corner logs")
        self.assertEqual(len(rows), 99)
        for r in rows:
            with self.subTest(corner=r["corner_id"]):
                digest = hashlib.sha256(
                    committed[r["corner_id"]].read_bytes()).hexdigest()
                self.assertEqual(r["ngspice_log_sha256"], digest,
                                 "sha256 must be of the committed log itself")

    def test_the_attribution_is_uniform_and_names_the_re_pinned_pdk(self):
        rows = self._rows()
        self.assertEqual({r["executing_simulator"] for r in rows},
                         {"ngspice-46"},
                         "every point executed on ngspice-46")
        self.assertEqual({r["open_pdks"] for r in rows}, {self.PIN})
        self.assertEqual({r["simulator_init_sha256"] for r in rows}, {self.INIT})
        self.assertEqual({r["ami_id"] for r in rows}, {self.AMI})
        self.assertEqual({r["image_built_at"] for r in rows},
                         {self.IMAGE_BUILT_AT})
        for r in rows:
            with self.subTest(corner=r["corner_id"]):
                self.assertEqual(r["job_state"], "done")
                self.assertEqual(r["job_exit_code"], "0")
                self.assertRegex(
                    r["job_id"],
                    rf"^gf180-pll-sim-{re.escape(r['corner_id'])}-[0-9a-f]{{8}}$")

    def test_the_executing_hosts_are_the_records_own_ninety_nine(self):
        record = (SIM_DIR / "loop-dynamics" / "records"
                  / f"{self.RECORD_ID}.md").read_text(encoding="utf-8")
        self.assertIn("Executing simulator: unattributed (99)", record)
        hosts_span = re.search(r"Execution hosts:.*?-- (.*?)\n", record).group(1)
        named = set(re.findall(r"`(ip-[\d-]+)`", hosts_span))
        rows = self._rows()
        csv_hosts = {r["executing_host"] for r in rows}
        self.assertEqual(len(csv_hosts), 99, "99 points on 99 distinct hosts")
        self.assertEqual(csv_hosts, named,
                         "CSV hosts must be exactly the record's named hosts")

    def test_nine_pilot_points_report_byte_identical_prior_executions(self):
        rows = [r for r in self._rows() if r["prior_byte_identical_jobs"]]
        self.assertEqual(len(rows), 9)
        for r in rows:
            with self.subTest(corner=r["corner_id"]):
                self.assertRegex(
                    r["corner_id"],
                    r"^rtyp-mtyp-x(?:typ|ff|ss)_-?\d+c_3\.30v_z$")
                prefix = f"gf180-pll-sim-{r['corner_id']}-"
                for jid in r["prior_byte_identical_jobs"].split(";"):
                    self.assertTrue(jid.startswith(prefix), jid)
                    self.assertRegex(jid[len(prefix):], r"^[0-9a-f]{8}$")

    def test_the_document_cites_the_record_and_the_recovered_attribution(self):
        text = _doc_text()
        self.assertIn("## `loop-dynamics`", text)
        self.assertIn(self.RECORD_ID, text)
        self.assertIn("executing-simulator-provenance.csv", text)
        # The disposition row: provenance-verified, successor named.
        row = [ln for ln in text.splitlines()
               if ln.startswith("| `loop-dynamics` |")]
        self.assertEqual(len(row), 1)
        self.assertIn("**provenance-verified here**", row[0])
        self.assertIn(self.BASELINE_ID, row[0])
        self.assertIn(self.RECORD_ID, row[0])
        # The section states what the archive established.
        self.assertIn("ngspice-46 on all 99 points", text)
        self.assertIn("`open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`",
                      text)
        # And why no generated table is printed for this pair.
        self.assertIn("0 graded rows", text)


class ReferencePhaseTransferRepin(unittest.TestCase):
    """The `reference-phase-transfer` re-qualification pair (#828).

    Successor `20261120-151718-d0000b5` supersedes `20260925-080736-b722f33`
    under the re-pinned open_pdks. Its two findings are method-guard flips
    (`pair_resid` at `ff`, `settle_resid` at `sf`), routed to #1077 -- not
    spec-limit misses. Everything asserted here is re-derived from the
    committed records and the document, mirroring the classes above.
    """

    OLD_ID = "20260925-080736-b722f33"
    NEW_ID = "20261120-151718-d0000b5"
    OLD_REC = SIM_DIR / "reference-phase-transfer" / "records" / f"{OLD_ID}.md"
    NEW_REC = SIM_DIR / "reference-phase-transfer" / "records" / f"{NEW_ID}.md"

    #: corner-id -> the guard whose band the new record exceeds there
    GUARD_FLIPS = {
        "ff_-40c_3.63v_vs2p430": "pair_resid",
        "sf_-40c_2.97v_vs1p677": "settle_resid",
    }

    #: column label -> (measured_gain_db, transfer_error_db, phi_shift_ps,
    #:                   pair_resid_ps) at the overlap corner
    OVERLAP = {
        "predecessor": ("15.8894", "0.3264", "38.3", "-10.5"),
        "ngspice-46 f6eeac7": ("15.5871", "0.0240", "2.8", "-3.4"),
        "ngspice-47 f6eeac7": ("15.5326", "-0.0305", "-3.5", "-16.9"),
    }

    def _compare(self):
        return record_delta.compare(self.OLD_REC, self.NEW_REC)

    def test_both_records_exist_and_the_successor_supersedes(self):
        for p in (self.OLD_REC, self.NEW_REC):
            self.assertTrue(p.is_file(), f"{p} missing")
        record = self.NEW_REC.read_text(encoding="utf-8")
        self.assertIn(f"- **Supersedes**: {self.OLD_ID}", record)
        # Provenance: the re-pinned PDK, executed off-host.
        self.assertIn("f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7", record)
        self.assertIn("`batch` execution backend", record)

    def test_exactly_two_findings_and_they_are_the_method_guards(self):
        lines, findings = self._compare()
        self.assertEqual(findings, 2,
                         "the pair carries exactly the two guard findings")
        rows = [ln for ln in lines if ln.startswith("| `pairing` |")
                and ("pair_resid max=" in ln or "settle_resid max=" in ln)]
        self.assertEqual(len(rows), 2, "\n".join(lines))
        seen = {}
        for ln in rows:
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            corner, guard = cells[1].strip("`"), cells[3].split(" ")[2]
            self.assertEqual(cells[2], "PASS", ln)
            self.assertTrue(cells[3].startswith("FAIL"), ln)
            seen[corner] = guard
        self.assertEqual(seen, self.GUARD_FLIPS)
        # The stated limits did not move.
        self.assertIn("**Stated limits**: identical in both records.", lines)

    def _section(self):
        """The document's `## reference-phase-transfer` section only."""
        text = _doc_text()
        start = text.index("## `reference-phase-transfer`")
        nxt = text.find("\n## ", start + 1)
        return text[start:nxt if nxt != -1 else None]

    def test_the_document_section_states_the_same_flips(self):
        text = self._norm(_doc_text())
        self.assertIn("## `reference-phase-transfer`", text)
        for corner, guard in self.GUARD_FLIPS.items():
            self.assertIn(f"`{corner}`", text)
            self.assertIn(guard, text)
        section = self._norm(self._section())
        self.assertEqual(section.count("**PASS → FAIL**"), 2)
        # Routed, not absorbed.
        self.assertIn("#1077", section)
        self.assertIn("`pair_resid` (±50 ps, DR-027)", section)
        self.assertIn("`settle_resid` (±100 ps)", section)

    def test_residual_magnitudes_and_coverage_match_the_completed_grid(self):
        raw = SIM_DIR / "reference-phase-transfer" / "corners" / self.NEW_ID / "raw_measures.csv"
        with raw.open(encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        section = self._section()
        record = self.NEW_REC.read_text(encoding="utf-8")
        points = {(r["corner"], r["temp_c"], r["vdd"]) for r in rows}
        self.assertEqual(len(points), 5)
        for doc in (section, record):
            self.assertIn(f"{len(points)} of 45", doc)
        for row in rows:
            with self.subTest(corner=row["corner"]):
                magnitudes = [f"{abs(float(row[m])) * 1e12:.2f}"
                              for m in ("phi_shift", "pair_resid", "settle_resid")]
                cells = [f"`{row['corner']}`", *magnitudes, row["verdict"].split()[0]]
                self.assertIn("| " + " | ".join(cells), section)

    def test_the_disposition_row_names_the_successor(self):
        row = [ln for ln in _doc_text().splitlines()
               if ln.startswith("| `reference-phase-transfer` |")]
        self.assertEqual(len(row), 1)
        self.assertIn("**re-qualified here**", row[0])
        self.assertIn(self.NEW_ID, row[0])

    @staticmethod
    def _norm(text):
        return text.replace("\u2212", "-")

    def test_the_overlap_table_and_the_record_bullet_agree(self):
        text = self._norm(self._section())
        order = list(self.OVERLAP)
        rows = {
            "measured_gain_db": ("measured_gain_db", "", 0),
            "phi_shift (ps)": ("phi_shift", " (ps)", 2),
            "pair_resid (ps)": ("pair_resid", " (ps)", 3),
        }
        for name, (core, unit, idx) in rows.items():
            with self.subTest(measurement=name):
                row = re.escape(f"| `{core}`{unit} |") + r"(.+)\|"
                m = re.search(row, text)
                self.assertIsNotNone(m, f"overlap row for {name} missing")
                cells = [c.strip() for c in m.group(1).split("|")]
                self.assertEqual(len(cells), 3, cells)
                self.assertEqual(
                    cells, [self.OVERLAP[k][idx] for k in order], cells)
        record = self._norm(self.NEW_REC.read_text(encoding="utf-8"))
        self.assertIn("SIMULATOR EXPOSURE", record)
        self.assertIn("961.9 s", record)
        for label, vals in self.OVERLAP.items():
            with self.subTest(column=label):
                g, e, p, r = vals
                signed = f"+{e}" if float(e) >= 0 else e
                self.assertIn(f"{g} / {signed} dB / {p} ps / {r} ps", record)

    def test_typical_gain_differences_for_the_two_overlap_comparisons(self):
        s46 = float(self.OVERLAP["ngspice-46 f6eeac7"][0])
        s47 = float(self.OVERLAP["ngspice-47 f6eeac7"][0])
        pred = float(self.OVERLAP["predecessor"][0])
        self.assertAlmostEqual(s46 - s47, 0.0545, places=4)
        self.assertAlmostEqual(pred - s46, 0.3023, places=4)
        text = self._norm(self._section())
        record = self._norm(self.NEW_REC.read_text(encoding="utf-8"))
        for doc in (text, record):
            self.assertIn("0.0545 dB", doc)
            self.assertIn("0.3023 dB", doc)

    def test_the_verdict_flip_leaves_the_transfer_substance_stated(self):
        text = self._norm(_doc_text())
        # The tightened error range the disposition quotes, both ends.
        self.assertIn("-0.0305…+0.2988 dB", text)
        self.assertIn("-0.0345…+0.8032 dB", text)
        record = self._norm(self.NEW_REC.read_text(encoding="utf-8"))
        self.assertIn("**Overall: FAIL**", record)


class PeriodJitterRepin(unittest.TestCase):
    """The `period-jitter` re-qualification (#828).

    Successor `20261121-184803-04533bf` supersedes `20260906-095050-3a8a6ef`
    (the #273 wrap-safe-gate re-measure) and re-runs the whole 45-point
    mandated grid the six-record union covered. Expected findings: ZERO
    against current evidence -- the only flips the generator reports are the
    two `ferr` FAILs of `20260906-063728-f3c9c23` that `3a8a6ef` already
    superseded with PASS. Everything here is re-derived from the committed
    records, the generated tables and the document.
    """

    NEW_ID = "20261121-184803-04533bf"
    NEW_REC = SIM_DIR / "period-jitter" / "records" / f"{NEW_ID}.md"
    SUPERSEDED_ID = "20260906-095050-3a8a6ef"
    #: every predecessor pair the document tabulates
    PAIRS = (
        "20260905-192724-a2ba48f",
        "20260906-015602-f9bef9d",
        "20260906-024225-12bccda",
        "20260906-063728-f3c9c23",
        "20260906-080511-69b36ef",
        "20260906-095050-3a8a6ef",
    )

    #: tj_rms_pct at the overlap corner, three ways
    OVERLAP = {
        "first record": 0.23339,       # 20260905-192724-a2ba48f
        "ngspice-46 f6eeac7": 0.218059,
        "this record": 0.21977,
    }

    @staticmethod
    def _norm(text):
        return text.replace("\u2212", "-")

    def _prose(self):
        return re.sub(r"\s+", " ", self._norm(_doc_text()))

    def _record(self):
        return self._norm(self.NEW_REC.read_text(encoding="utf-8"))

    #: the first record's corner-id predates the `vs` axis: its one point is
    #: the successor's `typical_27c_3.30v_vs1p795` (the old log's `vctrl 1.795`)
    FIRST_ID = "20260905-192724-a2ba48f"
    FIRST_ALIAS = {"typical_27c_3.30v": "typical_27c_3.30v_vs1p795"}

    def _compare(self, old_id):
        alias = self.FIRST_ALIAS if old_id == self.FIRST_ID else None
        return record_delta.compare(
            SIM_DIR / "period-jitter" / "records" / f"{old_id}.md", self.NEW_REC,
            alias)

    def test_the_record_exists_supersedes_and_passes_on_the_new_pin(self):
        self.assertTrue(self.NEW_REC.is_file(), f"{self.NEW_REC} missing")
        record = self._record()
        self.assertIn(f"- **Supersedes**: {self.SUPERSEDED_ID}", record)
        self.assertIn("f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7", record)
        self.assertIn("`batch` execution backend", record)
        self.assertIn("45 point grid (process x temperature x supply x vs), "
                      "45 completed", record)
        self.assertIn("**Overall: PASS**", record)
        # The union coverage the Supersedes note claims, by its endpoints.
        self.assertIn("20260905-192724-a2ba48f", record)
        self.assertIn("20260906-080511-69b36ef", record)

    def test_zero_findings_against_every_current_predecessor(self):
        for old_id in ("20260905-192724-a2ba48f", "20260906-015602-f9bef9d",
                       "20260906-024225-12bccda", "20260906-080511-69b36ef",
                       "20260906-095050-3a8a6ef"):
            with self.subTest(old=old_id):
                _, findings = self._compare(old_id)
                self.assertEqual(findings, 0,
                                 "an unexpected verdict flip vs " + old_id)

    def test_every_pair_compares_real_overlap_not_just_zero_findings(self):
        """A zero-finding result is vacuous when the two corner-id sets do
        not intersect: assert the measurement rows and verdicts compared."""
        def rows_and_verdicts(lines):
            rows = [ln for ln in lines if ln.startswith("| `")
                    and not ln.startswith("| `period-jitter`")
                    and "| corner-id" not in ln]
            m = re.search(r"unchanged on all (\d+) graded rows", "\n".join(lines))
            return len(rows), int(m.group(1)) if m else 0
        for old_id in self.PAIRS:
            with self.subTest(old=old_id):
                lines, _ = self._compare(old_id)
                n_rows, n_verdicts = rows_and_verdicts(lines)
                self.assertGreater(n_rows, 0, "no shared measurement rows")
                if old_id != "20260906-063728-f3c9c23":  # has flips instead
                    self.assertGreater(n_verdicts, 0, "no graded verdicts")
        # The first record is one point: 19 shared measurements, 4 verdicts.
        lines, findings = self._compare(self.FIRST_ID)
        self.assertEqual(rows_and_verdicts(lines), (19, 4))
        self.assertEqual(findings, 0)
        # ... and the unaliased pair really is vacuous, which is why the doc
        # passes the mapping explicitly.
        bare, _ = record_delta.compare(
            SIM_DIR / "period-jitter" / "records" / f"{self.FIRST_ID}.md",
            self.NEW_REC)
        self.assertEqual(rows_and_verdicts(bare)[0], 0)

    def test_every_point_has_one_producing_job_with_the_pdk_stamp(self):
        d = SIM_DIR / "period-jitter" / "corners" / self.NEW_ID
        with (d / "executing-job-provenance.csv").open(encoding="utf-8") as fh:
            rows = list(csv.DictReader(ln for ln in fh if not ln.startswith("#")))
        with (d / "period_jitter_by_corner.csv").open(encoding="utf-8") as fh:
            corners = [r["corner_id"] for r in
                       csv.DictReader(ln for ln in fh if not ln.startswith("#"))]
        self.assertEqual([r["corner_id"] for r in rows], corners)
        self.assertEqual(len({r["job_id"] for r in rows}), 45)
        for r in rows:
            with self.subTest(corner=r["corner_id"]):
                self.assertRegex(
                    r["job_id"],
                    rf"^gf180-pll-sim-{re.escape(r['corner_id'])}-[0-9a-f]{{8}}$")
                self.assertEqual(r["executing_simulator"], "ngspice-47")
                self.assertEqual(r["open_pdks"],
                                 "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7")
                # The committed log is the one the mapping was matched on.
                digest = hashlib.sha256(
                    (d / f"{r['corner_id']}.log").read_bytes()).hexdigest()
                self.assertEqual(r["committed_log_sha256"], digest)
        self.assertEqual(len({r["simulator_init_sha256"] for r in rows}), 1)
        self.assertIn("executing-job-provenance.csv", self._record())

    def test_the_first_record_pair_is_documented_with_its_alias(self):
        prose = self._prose()
        self.assertIn("--alias typical_27c_3.30v=typical_27c_3.30v_vs1p795",
                      prose)
        self.assertIn("19 shared numeric measurements and 4 graded verdicts",
                      prose)

    def test_the_two_findings_vs_f3c9c23_are_the_273_wrap_defect(self):
        lines, findings = self._compare("20260906-063728-f3c9c23")
        self.assertEqual(findings, 2)
        rows = _flip_rows(lines)
        self.assertEqual(sorted(r[0] for r in rows),
                         ["ff_27c_2.97v_vs1p638", "ff_27c_3.63v_vs2p200"])
        for corner, old, new in rows:
            with self.subTest(corner=corner):
                self.assertIn("ferr", old)
                self.assertNotEqual(old, "PASS")
                self.assertTrue(new.startswith("PASS"),
                                f"new verdict {new!r} must be PASS")
        # ... and the successor agrees with the current evidence record.
        _, findings = self._compare(self.SUPERSEDED_ID)
        self.assertEqual(findings, 0)

    def test_headline_range_prose_matches_the_records_spread_table(self):
        record = self._record()
        m = re.search(r"\| `jitter` \| `tj_rms_pct` \| (\d+\.\d+) "
                      r"\(`[^`]+`\) \| (\d+\.\d+) \(`[^`]+`\) \|",
                      record)
        self.assertIsNotNone(m, "tj_rms_pct spread row not found in record")
        lo, hi = float(m.group(1)), float(m.group(2))
        self.assertAlmostEqual(hi / lo, 0.279518 / 0.0463528, places=5)
        self.assertIn(f"**0.0508-0.2691 -> {lo:.4f}-{hi:.4f}**",
                      self._prose())
        self.assertIn(f"worst-case margin of {1.0 / hi:.1f}x", self._prose())

    def test_the_worst_per_point_move_matches_both_by_corner_csvs(self):
        def load(rec_id):
            with (SIM_DIR / "period-jitter" / "corners" / rec_id
                  / "period_jitter_by_corner.csv").open(encoding="utf-8") as fh:
                rows = csv.DictReader(ln for ln in fh if not ln.startswith("#"))
                return {r["corner_id"]: float(r["tj_rms_pct"]) for r in rows}
        old = load("20260906-063728-f3c9c23")
        new = load(self.NEW_ID)
        shared = set(old) & set(new)
        corner = max(shared, key=lambda c: abs(new[c] - old[c]) / old[c])
        rel = abs(new[corner] - old[corner]) / old[corner] * 100
        self.assertEqual(corner, "ss_27c_3.63v_vs1p953")
        self.assertIn(f"(`ss`/27 C/3.63 V: {old[corner]:.4f} -> "
                      f"{new[corner]:.4f}", self._prose())
        self.assertIn(f"**-{rel:.1f} % relative**", self._prose())

    def test_overlap_figures_agree_between_the_doc_and_the_record(self):
        record, prose = self._record(), self._prose()
        first, v46, v47 = (self.OVERLAP[k] for k in
                           ("first record", "ngspice-46 f6eeac7",
                            "this record"))
        # The doc's overlap table and the record's exposure bullet state the
        # same three figures.
        self.assertIn(f"| `tj_rms_pct` (max 1.0) | {first} PASS | "
                      f"{v46} PASS | {v47} PASS |", prose)
        for v in (first, v46, v47):
            self.assertIn(str(v), record)
        # The two derived steps, as percentages of the predecessor value.
        self.assertIn(f"**{(v46 - first) / first * 100:+.1f} % relative**",
                      record)
        self.assertIn(f"**{(v47 - v46) / v46 * 100:+.1f} %**", prose)

    def test_the_disposition_row_names_the_successor(self):
        self.assertIn(
            "| `period-jitter` | 6 | **re-qualified here** "
            f"([`{self.NEW_ID}`](period-jitter/records/{self.NEW_ID}.md)) |",
            _doc_text())
        self.assertNotIn("| `period-jitter` | 6 | still owed under #828 |",
                         _doc_text())

    def test_every_documented_pair_uses_the_committed_successor(self):
        text = _doc_text()
        for old_rel, new_rel in REGEN.findall(text):
            if "period-jitter" in old_rel:
                self.assertEqual(
                    new_rel, f"sim/period-jitter/records/{self.NEW_ID}.md")
                self.assertIn(old_rel.split("/")[-1][:-3], self.PAIRS)


class SupplySensitivityRepin(unittest.TestCase):
    """The `supply-sensitivity` re-qualification (#828).

    Three successor records on the `batch` backend under `f6eeac7`: the
    in-loop control-voltage calibration the grids were released from (CAL),
    the steady-state grid and power split (STEADY) and the criterion-3 supply
    step and ramp (DYN), the last two superseding `20260901-155456-46b92f8`
    per bench. The frozen predecessors predate the harness, so
    `sim/lib/record_delta.py` cannot grade the pair: `testbench/repin_delta.py`
    rebuilds the old side from the committed logs and prints the ledger's
    tables, and the document's section is asserted here to be that output.
    Everything is re-derived from committed files; no simulator runs.
    """

    EXP = SIM_DIR / "supply-sensitivity"
    CAL = "20261221-105834-8299026"
    STEADY = "20261221-111830-3550af2"
    DYN = "20261221-115030-2798f8d"
    PREDECESSOR = "20260901-155456-46b92f8"
    TRIMMED = "20260920-180604-0f91a9b"
    PIN = "f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
    FINDINGS = "#1206"
    SECTION = "## `supply-sensitivity`"

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(SIM_DIR))
        from harness.derived import load_module
        cls.provenance = load_module(cls.EXP / "testbench" / "job_provenance.py")
        cls.repin = load_module(cls.EXP / "testbench" / "repin_delta.py")
        cls.data = cls.repin.build(cls.STEADY, cls.DYN, cls.CAL)

    def _record(self, record_id):
        path = self.EXP / "records" / f"{record_id}.md"
        self.assertTrue(path.is_file(), f"{path} missing")
        return path.read_text(encoding="utf-8")

    def _csv(self, record_id, name):
        with (self.EXP / "corners" / record_id / f"{name}.csv").open(
                encoding="utf-8") as fh:
            return list(csv.DictReader(ln for ln in fh if not ln.startswith("#")))

    def _section(self):
        lines = _doc_text().splitlines()
        start = lines.index(self.SECTION)
        end = next(i for i in range(start + 1, len(lines))
                   if lines[i].startswith("## "))
        return lines[start:end]

    def _prose(self):
        return re.sub(r"\s+", " ", self._norm("\n".join(self._section())))

    @staticmethod
    def _norm(text):
        return text.replace("\u2212", "-")

    def test_each_record_exists_carries_the_pin_and_ran_on_the_batch_backend(self):
        for record_id in (self.CAL, self.STEADY, self.DYN):
            with self.subTest(record=record_id):
                record = self._record(record_id)
                self.assertIn(self.PIN, record)
                self.assertIn("`batch` execution backend", record)
                self.assertIn("Simulator: ngspice-47", record)
                self.assertIn("(clean tree)", record)

    def test_the_grids_supersede_the_predecessor_per_bench_and_the_calibration_nothing(self):
        steady, dyn, cal = (self._record(r) for r in (self.STEADY, self.DYN, self.CAL))
        self.assertIn(f"- **Supersedes**: {self.PREDECESSOR}"
                      " -- steady-state grid and power split only", steady)
        self.assertIn(f"- **Supersedes**: {self.PREDECESSOR}"
                      " -- criterion-3 step/ramp half only", dyn)
        self.assertIn("- **Supersedes**: (none)", cal)
        # The grids name the calibration they were released from.
        self.assertIn(self.CAL, self._record(self.STEADY))
        self.assertIn(self.CAL, self._record(self.DYN))

    def test_the_grids_are_released_at_the_committed_calibration(self):
        cal_csv = self.EXP / "corners" / self.CAL / "vctrl_cal.csv"
        result = subprocess.run(
            [sys.executable, str(self.EXP / "testbench" / "op_points.py"),
             "--check", "--vctrl-cal", str(cal_csv)],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        for manifest in ("testbench/tb.json", "testbench-dyn/tb.json"):
            self.assertIn(f"PASS: {manifest}: matches the static manifest and "
                          "calibration grid", result.stdout)

    def test_the_calibration_reproduces_the_predecessors_warm_start(self):
        """Same operating point on both sides: the solve lands on the
        predecessors' committed `vctrl0` at every point, to 0.1 mV."""
        predecessor = self.EXP / "corners" / self.PREDECESSOR
        corners = []
        for row in self._csv(self.CAL, "vctrl_cal"):
            tag = "f100" if float(row["fout_target_hz"]) >= 9e7 else "f050"
            stem = f"{tag}_{row['bundle']}_{row['temp_c']}c_{row['vdd_v']}v"
            corners.append(stem)
            with self.subTest(corner=stem):
                params = self.repin._header_params(predecessor / f"{stem}.log")
                self.assertAlmostEqual(Decimal(row["vctrl_cal_v"]), Decimal(params["vctrl0"]),
                                       delta=Decimal("0.0001"))
        self.assertCountEqual(corners, [log.stem for log in predecessor.glob("f*_*.log")])
        self.assertIn("to within 0.1 mV", self._prose())

    def test_every_phase_log_has_one_producing_job_with_the_pdk_stamp(self):
        expected_logs = {self.CAL: 96, self.STEADY: 52, self.DYN: 9}
        total = 0
        for record_id, count in expected_logs.items():
            with self.subTest(record=record_id):
                digests = self.provenance.record_log_digests(record_id)
                rows = self._csv(record_id, "executing-job-provenance")
                self.assertEqual(len(rows), count)
                self.assertCountEqual([r["corner_id"] for r in rows], digests.keys())
                self.assertEqual(len({r["job_id"] for r in rows}), count)
                for r in rows:
                    self.assertRegex(
                        r["job_id"],
                        rf"^gf180-pll-sim-{re.escape(r['corner_id'])}-[0-9a-f]{{8}}$")
                    self.assertEqual(r["log_match"], "yes")
                    self.assertEqual(r["open_pdks"], self.PIN)
                    self.assertEqual(r["executing_simulator"], "ngspice-47")
                    digest = digests[r["corner_id"]]
                    self.assertEqual(r["log_match_mode"], "raw")
                    self.assertEqual(r["job_log_sha256"], digest)
                    self.assertEqual(r["committed_log_sha256"], digest)
                self.assertEqual(len({r["simulator_init_sha256"] for r in rows}), 1)
                self.assertEqual(len({r["image_built_at"] for r in rows}), 1)
                total += count
        self.assertEqual(total, 157)
        prose = self._prose()
        self.assertIn("157 jobs over the three records (96 + 52 + 9)", prose)
        # The records are not edited after minting; the ledger names the tables.
        self.assertIn("`corners/<record-id>/executing-job-provenance.csv`", prose)

    def test_the_documents_delta_tables_are_the_generators_output(self):
        result = subprocess.run(
            [sys.executable, "sim/supply-sensitivity/testbench/repin_delta.py",
             "--steady", self.STEADY, "--dyn", self.DYN, "--cal", self.CAL,
             "--markdown"],
            cwd=REPO_ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.data, self.repin.build(self.STEADY, self.DYN, self.CAL))
        section = self._section()
        start = section.index("the end of the section is that command's output.")
        self.assertEqual(section[start + 1:], ["", *result.stdout.splitlines()])

    def test_the_steady_state_flips_at_the_frozen_bound_are_exactly_the_six_stated(self):
        self.assertEqual(
            sorted(self.data["flips_frozen"]),
            [("ff_27c_3.63v", "FAIL:lock", "PASS", "FAIL:phi"),
             ("fs_-40c_3.30v", "FAIL:lock", "PASS", "FAIL:phi"),
             ("ss_-40c_3.63v", "PASS", "FAIL:phi", "FAIL:phi"),
             ("typical_-40c_3.63v", "FAIL:lock", "PASS", "FAIL:phi"),
             ("typical_125c_3.30v", "FAIL:lock", "PASS", "FAIL:phi"),
             ("typical_27c_3.63v", "PASS", "FAIL:phi", "FAIL:phi")])

    def test_the_flips_at_the_ratified_bound_are_exactly_the_four_stated(self):
        self.assertEqual(
            sorted(self.data["flips_today"]),
            [("ss_-40c_3.63v", "PASS", "FAIL:phi", ""),
             ("ss_27c_3.63v", "FAIL:phi", "PASS", ""),
             ("typical_27c_3.30v", "FAIL:phi", "PASS", ""),
             ("typical_27c_3.63v", "PASS", "FAIL:phi", "")])

    def test_the_over_bound_count_and_the_settled_grading_are_unchanged(self):
        counts = self.data["fail_counts"]
        self.assertEqual((counts["old_over_1ns"], counts["new_over_1ns"]), (17, 17))
        self.assertEqual((counts["old_frozen"], counts["new_frozen"]), (10, 8))
        settled = lambda rows: {c: (p, m) for c, p, m, s in rows if s == "settled"}
        old, new = settled(self.data["settled_old"]), settled(self.data["settled_new"])
        self.assertEqual(sorted(old), ["ff_27c_3.63v", "typical_-40c_3.63v"])
        self.assertEqual(sorted(new), sorted(old))
        self.assertAlmostEqual(old["ff_27c_3.63v"][0], 1.2272, places=4)
        self.assertAlmostEqual(new["ff_27c_3.63v"][0], 1.2436, places=4)
        self.assertAlmostEqual(old["typical_-40c_3.63v"][0], 1.0488, places=4)
        self.assertAlmostEqual(new["typical_-40c_3.63v"][0], 1.0111, places=4)
        moving = lambda rows: sorted(c for c, _p, _m, s in rows if s == "moving")
        self.assertEqual(len(moving(self.data["settled_old"])), 15)
        entered = set(moving(self.data["settled_new"])) - set(moving(self.data["settled_old"]))
        self.assertEqual(entered, {"ss_-40c_3.63v", "typical_27c_3.63v"})
        # The 36.8 us hold resolves typical/-40 C/3.63 V inside the bound.
        new_rows = {(r["bundle"], r["temp_c"], r["vdd_v"], r["window"]): r
                    for r in self._csv(self.STEADY, "supply_steady")}
        self.assertLess(abs(float(new_rows[("typical", "-40", "3.63", "x368")]["phi_b_s"])),
                        1e-9)

    def test_the_flag_and_trim_both_change_at_the_reported_corners(self):
        crossings = {(c["corner"], c["old_verdict"], c["new_verdict"])
                     for c in self.data["steady"]["limit_crossings"]
                     if c["measurement"] == "lock_lvl_v"}
        self.assertEqual(
            crossings,
            {("ff_27c_3.63v", "FAIL", "PASS"), ("fs_-40c_3.30v", "FAIL", "PASS"),
             ("typical_-40c_3.63v", "FAIL", "PASS"),
             ("typical_125c_3.30v", "FAIL", "PASS"),
             ("ss_-40c_3.63v", "PASS", "FAIL"), ("typical_27c_3.63v", "PASS", "FAIL")})
        campaign = self.repin.campaign
        new = self.repin.steady_side(self._csv(self.STEADY, "supply_steady"))
        for corner, _old, _new in sorted(crossings):
            bundle, temp, vdd = corner.split("_")
            row = new[(bundle, temp[:-1], vdd[:-1])]
            self.assertEqual(int(row["trim_code"]), campaign.TRIM_CODE[bundle], corner)
        # The frozen full grid commanded no trim at all.
        frozen = self.repin._header_params(
            self.EXP / "corners" / self.PREDECESSOR / "f100_typical_27c_3.30v.log")
        self.assertNotIn("ldt0_code", frozen)
        self.assertIn("these runs do not isolate the trim's contribution", self._prose())

    def test_the_two_entering_cells_are_moving_and_the_skew_is_what_moved(self):
        old = {(r["bundle"], r["temp_c"], r["vdd_v"]): r
               for r in self.repin.legacy_tables()["supply_steady"]}
        new = self.repin.steady_side(self._csv(self.STEADY, "supply_steady"))
        for corner, wup_move, wdn_move in (("ss_-40c_3.63v", 0.98, 0.00),
                                           ("typical_27c_3.63v", 1.87, -1.03)):
            with self.subTest(corner=corner):
                bundle, temp, vdd = corner.split("_")
                key = (bundle, temp[:-1], vdd[:-1])
                o, n = old[key], new[key]
                self.assertGreater(float(n["dphi_win_ns"]), 0.7)
                self.assertAlmostEqual((float(n["wup_s"]) - float(o["wup_s"])) * 1e9,
                                       wup_move, places=2)
                self.assertAlmostEqual((float(n["wdn_s"]) - float(o["wdn_s"])) * 1e9,
                                       wdn_move, places=2)
                self.assertLessEqual(abs(float(n["vctrl_avg_v"]) - float(o["vctrl_avg_v"])),
                                     1e-3)
                self.assertLess(abs(float(n["ferr"])), 1e-3)
                self.assertGreater(abs(float(n["phi_b_s"])), 1.6e-9)
                self.assertLess(float(n["lock_lvl_v"]), 0.9 * float(vdd[:-1]))

    def test_the_trimmed_subset_flips_and_the_dr013_crossing_are_the_ones_stated(self):
        self.assertEqual(
            sorted(self.data["trimmed_flips"]),
            [("ff_27c_2.97v (base)", "FAIL:phi", "PASS", ""),
             ("ff_27c_2.97v (x368)", "FAIL:phi", "PASS", ""),
             ("typical_-40c_3.63v (base)", "PASS", "FAIL:phi", "")])
        self.assertEqual(self.data["crossing_flips"], [])
        self.assertEqual(self.data["crossing_missing_comparisons"], [{
            "corner": "ff_27c_3.63v (base)", "old_code": 3, "new_code": 11,
            "old": "measured", "new": "measured", "old_verdict": "confirmed", "new_verdict": "moved",
        }])
        for side in ("old", "new"):
            crossing = self.data["crossing"][side]
            self.assertEqual(int(crossing["ff_27c_3.63"]["trim_code"]), 11)
            self.assertEqual(crossing["typical_-40c_3.63"]["effective_trim_code"], 7)

    def test_crossing_levels_verify_without_local_phase_logs(self):
        source = self.EXP / "corners" / self.STEADY
        tables = self.repin.new_tables(self.STEADY)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "corners" / self.STEADY
            folder.mkdir(parents=True)
            snapshot = Path(tmp) / "netlist-snapshots" / f"{self.STEADY}.spice"
            snapshot.parent.mkdir()
            shutil.copyfile(self.EXP / "netlist-snapshots" / snapshot.name, snapshot)
            levels = folder / "crossing_levels.csv"
            shutil.copyfile(source / levels.name, levels)
            shutil.copyfile(source / "executing-job-provenance.csv", folder / "executing-job-provenance.csv")

            rows = self.repin.crossing_rows(str(folder), tables)
            self.assertEqual({key: row["effective_trim_code"] for key, row in rows.items()},
                             {("ff", "27", "3.63", "base"): 11, ("typical", "-40", "3.63", "x368"): 7})

            digest = self._csv(self.STEADY, "crossing_levels")[0]["log_sha256"]
            levels.write_text(levels.read_text().replace(digest, "0" * 64))
            with self.assertRaisesRegex(ValueError, "source digest mismatch"):
                self.repin.crossing_rows(str(folder), tables)

    def test_crossing_comparison_rejects_an_ambiguous_corner_and_window(self):
        for table, conflicting_value in (("supply_steady", {"corner_id": "another_log"}),
                                          ("window_crossing", {"verdict": "conflicting"})):
            with self.subTest(table=table):
                tables = self.repin.new_tables(self.STEADY)
                tables[table].append(dict(tables[table][0], **conflicting_value))
                with self.assertRaisesRegex(ValueError, rf"{table}\.csv.*duplicate"):
                    self.repin.crossing_rows(self.STEADY, tables)

    def test_crossing_wiring_distinguishes_missing_and_unrecognized_snapshots(self):
        with tempfile.TemporaryDirectory() as tmp:
            snapshot = Path(tmp) / "record.spice"
            self.assertIsNone(self.repin._trim_msb_node(snapshot))
            top = (".subckt pll_top\n"
                   "XLD up dn lock vwin ldt0 ldt1 ldt2\n"
                   "+\tLDT3 vdd vss lock_detector\n"
                   ".ends\n")
            other = top.replace("pll_top", "other").replace("LDT3", "net1")
            snapshot.write_text(other + top)
            self.assertEqual(self.repin._trim_msb_node(snapshot), "ldt3")
            snapshot.write_text(other + top.replace("LDT3", "new_pin LDT3"))
            with self.assertRaisesRegex(ValueError, r"record\.spice.*XLD"):
                self.repin._trim_msb_node(snapshot)

    def test_crossing_code_requires_a_valid_supply_voltage(self):
        # Vary a single rail so the different supplies do not collapse to one key.
        tables = {name: [r for r in rows if r["vdd_v"] == "3.63"]
                  for name, rows in self.repin.new_tables(
                      self.STEADY, ("supply_steady", "window_crossing")).items()}
        for voltage in ("nan", "inf", "", "0"):
            with self.subTest(voltage=voltage):
                for table in ("supply_steady", "window_crossing"):
                    for row in tables[table]:
                        row["vdd_v"] = voltage
                rows = self.repin.crossing_rows(self.STEADY, tables)
                self.assertTrue(rows)
                self.assertTrue(all(row["effective_trim_code"] is None for row in rows.values()))

    def test_both_grids_use_band_five_on_all_three_slow_cold_rails(self):
        for record in (self.PREDECESSOR, self.STEADY):
            bands = {(r["vdd_v"], r["band"]) for r in self._csv(record, "supply_steady")
                     if r["bundle"] == "ss" and r["temp_c"] == "-40"}
            self.assertEqual(bands, {("2.97", "5"), ("3.30", "5"), ("3.63", "5")}, record)
        self.assertIn("except at `ss`, which used band 5 on all three rails", self._prose())

    def test_criterion_3_the_window_and_budget_2_did_not_move(self):
        data = self.data
        self.assertEqual(data["dyn_flips"], [])
        self.assertEqual(data["dyn"]["limit_crossings"], [])
        self.assertEqual(data["inside_window_flips"], [])
        self.assertEqual(data["budget2_flips"], [])
        self.assertEqual(data["dyn_missing_comparisons"], [])
        # Compared at the same longest hold on both sides, three corners.
        self.assertEqual(data["dyn"]["n"], 3)
        self.assertEqual({r["prof"] for r in data["dyn_best"].values()}, {"xend"})
        self.assertEqual({k: r["verdict"] for k, r in data["dyn_best"].items()},
                         {"ff_125c": "stays-locked", "typical_27c": "stays-locked",
                          "ss_-40c": "end-plateau-unsettled"})
        for side in ("window_old", "window_new"):
            summary = data[side]
            self.assertEqual((summary["over_budget2"], summary["over_legacy"],
                              summary["cells_outside"]), (0, 9, 0))
        self.assertAlmostEqual(data["window_old"]["worst_travel"][0], 0.8461, places=4)
        self.assertAlmostEqual(data["window_new"]["worst_travel"][0], 0.8464, places=4)
        self.assertAlmostEqual(data["window_old"]["tightest_margin"][0], 53.3, places=1)
        self.assertAlmostEqual(data["window_new"]["tightest_margin"][0], 54.0, places=1)

    def test_frequency_and_power_stay_inside_their_limits(self):
        new = self.repin.steady_side(self._csv(self.STEADY, "supply_steady"))
        self.assertLess(max(self.repin.absolute_values(new, "ferr")), 1e-3)
        self.assertLess(max(self.repin.absolute_values(new, "fdev_ppm")), 1000)
        worst = max(new, key=lambda k: float(new[k]["p_tot_w"]))
        self.assertEqual(worst, ("ff", "125", "3.63"))
        self.assertAlmostEqual(float(new[worst]["p_tot_w"]) * 1e3, 2.103, places=3)
        self.assertLess(max(self.repin.absolute_values(new, "p_tot_w")), 5e-3)
        prose = self._prose()
        self.assertIn("0.986–1.980 -> 0.986–2.103 mW across the grid", prose)
        self.assertIn("The worst cell is `ff`/125 °C/3.63 V on both sides "
                      "(1.980 -> 2.103 mW, +6.2 %)", prose)

    def test_the_disposition_row_names_the_successors_and_lock_time_stays_owed(self):
        doc = _doc_text()
        self.assertIn(
            "| `supply-sensitivity` | 12 | **re-qualified here** "
            f"([`{self.STEADY}`](supply-sensitivity/records/{self.STEADY}.md), "
            f"[`{self.DYN}`](supply-sensitivity/records/{self.DYN}.md)) |", doc)
        self.assertNotIn("| `supply-sensitivity` | 12 | still owed under #828 |", doc)
        self.assertIn("| `lock-time` | 5 | still owed under #828 |", doc)
        prose = self._prose()
        self.assertIn(f"Routed to **{self.FINDINGS}**; no limit is changed.", prose)
        self.assertIn("**Supersedes: `20260901-155456-46b92f8`**, per bench", prose)

    def test_the_reader_facing_documents_name_the_successors(self):
        for name in ("sim/CHARACTERIZATION.md",
                     "docs/chipalooza/challenge-5-proposal.md"):
            with self.subTest(document=name):
                text = (REPO_ROOT / name).read_text(encoding="utf-8")
                self.assertIn(self.PREDECESSOR, text)
                self.assertIn(self.STEADY, text)
                self.assertIn(self.DYN, text)
                self.assertIn("REPIN-DELTAS-f6eeac7-closed-loop.md", text)


if __name__ == "__main__":
    unittest.main()
