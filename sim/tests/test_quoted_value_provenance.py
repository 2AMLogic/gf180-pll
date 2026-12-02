#!/usr/bin/env python3
"""Unit tests for ``sim/lib/check-quoted-value-provenance.sh`` (issue #237).

    python3 -m unittest discover -s sim/tests -v

The check grades the *measured value itself*: a figure quoted in the Chipalooza
proposal's section 5 must be what the cited record's committed per-corner CSV
produces under the reduction section 5.1 names, rounded to the precision the
figure is written to.  It exists because eleven checks graded that table's
counts, citations, grid, verdicts and references when this one was written, and
none of them would have noticed a number that simply is not in the record.

Every test builds a throwaway tree whose answer is known and runs the real
script in it, because a check that only ever runs where it passes proves
nothing about what it would have caught.  No PDK, no ngspice, no simulation
input -- the script reduces committed CSVs and reads committed Markdown.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from _fixtures import TreeTestCase, install_checklib

SIM_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SIM_DIR.parent
CHECK = SIM_DIR / "lib" / "check-quoted-value-provenance.sh"
CHECK_PY = SIM_DIR / "lib" / "check_quoted_value_provenance.py"

PROPOSAL = "docs/chipalooza/challenge-5-proposal.md"
SPEC = "spec/pll.md"

CAMPAIGN = "vco-tuning-range"
RECORD = "20260731-175947-0a12e6c"
OTHER = "20260804-211600-f599a65"

#: Two corners, three samples each: min over all rows is 5.0, max is 40.0, and
#: the guaranteed floor (highest per-corner minimum) is 12.0 -- a figure no
#: single-stage reduction produces, which is what makes it worth grading.
TUNING_CSV = """\
# a committed per-corner reduction
bundle,temp_c,vdd_v,band,fosc_hz,isupply_a
all-fast,125,2.97,0,5000000,1.0e-4
all-fast,125,2.97,7,20000000,2.0e-4
all-fast,125,2.97,6,17500000,1.5e-4
all-slow,-40,3.63,0,12000000,3.0e-4
all-slow,-40,3.63,7,40000000,4.0e-4
all-slow,-40,3.63,6,33333333,3.5e-4
"""

#: The group-sequence fixture: five (corner, band) CURVES, not five cells.
#: Corner c1 holds bands 0-1 and c2 holds bands 0-2; every curve rises with
#: control voltage, so `non-monotonic` counts 0 -- the figure whose zero a
#: derivation that examined nothing would also report.
#:
#: Its adjacent-band overlaps are chosen so that a flattened implementation
#: gives a different answer: c1's only pair is 14/13 - 1 = 7.69 %, c2's first
#: is 15/14 - 1 = 7.14 % and its second 18/17 - 1 = 5.88 %. The worst pair of
#: the worst corner is therefore 5.88 % -- 5.9 % to one decimal -- and an
#: implementation that took the first pair, or the best one, or pooled the
#: corners would not produce it.
CURVES_CSV = """\
bundle,temp_c,vdd_v,band,vctrl_v,fosc_hz
c1,27,3.30,0,0.90,10000000
c1,27,3.30,0,1.20,12000000
c1,27,3.30,0,1.50,14000000
c1,27,3.30,1,0.90,13000000
c1,27,3.30,1,1.20,16000000
c1,27,3.30,1,1.50,20000000
c2,27,3.30,0,0.90,11000000
c2,27,3.30,0,1.20,13000000
c2,27,3.30,0,1.50,15000000
c2,27,3.30,1,0.90,14000000
c2,27,3.30,1,1.20,16000000
c2,27,3.30,1,1.50,18000000
c2,27,3.30,2,0.90,17000000
c2,27,3.30,2,1.20,19000000
c2,27,3.30,2,1.50,21000000
"""

#: The statistic fixture, for `sig3` and the `worst-magnitude` group verb.
#:
#: Two corners x three Monte Carlo samples x three control voltages. Each
#: sample's worst-MAGNITUDE signed value is designed, so every level of
#: `max(sig3(worst-magnitude(mism_pct by vctrl_v) by seed) by corner)` produces
#: a DIFFERENT number and a collapsed implementation cannot pass by accident:
#:
#:   per-sample worst magnitudes   k1: -3, 1, 5      k2: 1, 2, 3
#:   signed |mean|+3sigma          k1: 1 + 3*4 = 13  k2: 2 + 3*1 = 5
#:   the figure (worst corner)     13
#:   folded to magnitudes first    k1: 3 + 3*2 = 9   k2: 5        -> 9
#:   corners pooled, still signed  9.4937 -> 9.49
#:   selection by signed max       8.9117 -> 8.91
#:
#: 13 against 9 against 9.49 against 8.91 is the whole point: the campaign's
#: own readings differ the same way, level for level -- 17.4798 signed
#: per-corner (the figure DR-018 Amendment A1 states), 13.2172 folded,
#: 13.7936 pooled-but-still-signed, 10.944 pooled AND folded -- and a check
#: that quietly dropped a level would grade the wrong one of them.
MISMATCH_CSV = """\
# a committed Monte Carlo reduction
corner,seed,vctrl_v,mism_pct
k1,1,0.90,-3
k1,1,1.65,2
k1,1,2.40,1
k1,2,0.90,1
k1,2,1.65,-0.5
k1,2,2.40,0.25
k1,3,0.90,4
k1,3,1.65,5
k1,3,2.40,-2
k2,1,0.90,1
k2,1,1.65,0.5
k2,1,2.40,-0.25
k2,2,0.90,-1
k2,2,1.65,2
k2,2,2.40,1
k2,3,0.90,3
k2,3,1.65,-2
k2,3,2.40,1
"""

#: One value per sample, so `sig3` is exercised without the selection step:
#: grouped by corner the worst is 13, pooled over every row it is 9.49.
TERM3_CSV = """\
corner,seed,qnet_c
k1,1,1
k1,2,2
k1,3,3
k2,1,-3
k2,2,1
k2,3,5
"""

#: The magnitude-bound fixture, for `maxmag`.
#:
#: Its binding end is the NEGATIVE one, which the repository's own
#: `predicted_minus_measured_v` column is not: there the positive end happens
#: to be the larger, so a `max()` masquerading as a magnitude bound would pass
#: against the real tree and prove nothing. Here the three readings are three
#: different numbers -- `max` is +3.1 mV, `min` is -5.7 mV, and the bound is
#: 5.7 mV -- so only an implementation that folds the sign produces the figure.
#:
#: The zero row is deliberate too: it belongs to neither side of zero, and the
#: opposite-side count the OK line prints must not claim it for either.
SIGNED_CSV = """\
cell,corner,err_v
a,c1,+0.0020
b,c1,-0.0057
c,c2,+0.0031
d,c2,0.0000
"""

#: The rule-8 fixture: two residuals of the SAME quantity, in one table.
#:
#: 20 mV against 50 mV, so the linear fit falls 60 % short of the exponential
#: one -- while the RATIO of the two is 40 %, a true number that is not the
#: claim "60 % less residual". The `zero_mv` column is the measured-zero
#: divisor; `cell` gives two different filters over one column, which the
#: same-text guard must NOT refuse.
FITS_CSV = """\
cell,corner,rms_linear_mv,rms_exponential_mv,zero_mv
a,c1,20,50,0
b,c1,10,25,0
"""

#: The contracted-space fixture: `on-icp-trim-rule` must select only the rows
#: whose (f_ref, trim) pairing the spec table requires -- 47.4 and not 25.4.
MARGINS_CSV = """\
f_ref_hz,trim_units,fc_min_hz,pm_min_deg,pass_pm
1e6,4,25960,47.41,1
1e6,1,10700,25.46,0
2e6,4,45210,60.40,1
2e6,2,30000,55.00,1
"""

#: The rule-7 fixture: one measured column whose worst case is 1.0 V, to be
#: divided by the two ratified lines the fixture spec states.
BUDGET_CSV = """\
cell,span_v
a,0.40
b,1.00
"""

#: The rule-7 SUBTRACTION fixture: a dBc column read against a ratified line.
#:
#: The fixture's line is -60 dBc (not the repository's -55), and the numbers
#: are chosen so the two operators cannot be confused for each other. The
#: worst corner is -58.5, whose DISTANCE from the line is 1.5 dB and whose
#: RATIO to it is 0.975 -- and the `ff`/-40 corner is -59.4, 0.6 dB out and
#: 0.99 of the line. A check that divided where the table says subtract would
#: produce a number with no decimal in common with either figure.
SPUR_CSV = """\
corner,process,temp_c,spur_dbc_at_200mhz
a,sf,-40,-58.5
b,ff,-40,-59.4
c,typical,27,-65.0
"""

#: Ratified lines, DELIBERATELY NOT THE REPOSITORY'S OWN. Budget 2 is 0.5 V
#: here against the real 0.6, the control window is 1.0-3.0 V (2.0 V wide)
#: against the real 0.9-2.7 (1.8 V), the spur line is -60 dBc against the real
#: -55, and the period-jitter random-bound allocation is 0.50 % against the
#: real 0.50 % (the one constant this fixture shares with the repository,
#: because the figure it grades -- the ratio of two 0.338 %-scale numbers --
#: does not need a decoy to catch an operand-order bug the way `1.00/0.6` does
#: for Budget 2). A check that had the repository's numbers written into it
#: would grade 1.00/0.6 = 1.67 and fail every test below -- which is the
#: point: the constants have to be READ out of these documents.
#:
#: The summary table carries TWO rows linking to `#reference-spur`: the target
#: row, whose next cell is nothing but the line, and a "Verification owed" row
#: whose next cell is an owner. spec/pll.md has exactly this pair, and reading
#: the owner cell as a second statement of the line would report a document
#: that contradicts itself -- so the fixture keeps both rows present.
SPEC_TEXT = """\
# spec

## Summary

| # | Parameter | Target | Notes |
|---|---|---|---|
| 7 | [Reference spur](#reference-spur) | ≤ −60 dBc | measured at five corners |

## Icp trim-code rule

| f_ref | Required Icp trim (unit legs) | Worst phase margin at that code |
|---|---|---|
| 1 MHz | **4** | 47.4 deg |
| 2 MHz | **4** | 60.4 deg |

## Ratified assumptions

- Vctrl operating window **1.0 – 3.0 V** (DR-003 Decision 5);

## Supply sensitivity

A DC rail excursion must consume ≤ 0.5 V of the Vctrl window.

### Budget 2 -- DC: a full-range rail excursion must consume ≤ 0.5 V of the Vctrl window

## Reference spur

**Target: ≤ −60 dBc**, at `f_ref` offset from the carrier, in lock.

## Period jitter

At 20 mV pp that is **0.50 % RMS** — half the budget, leaving the rest to the
random/thermal component.

| Component | Status | Number |
|---|---|---|
| Supply-ripple sensitivity at the normative 20 mV pp condition | derived | 0.50 % RMS |

## Verification owed

| Parameter | What is owed | Owner |
|---|---|---|
| [Reference spur](#reference-spur) | the mandated grid at the binding point | **#533** |

## Something else
"""

DR003_TEXT = """\
# DR-003 -- VCO band map

**5. The usable Vctrl window is 1.0–3.0 V**, wider than DR-001 predicted.
"""

#: The Phase margin row's measured cell. Every figure section 5.1's tables
#: grade against this row has to appear here verbatim, including the two
#: rule-7 derived ones, so the tests that override the row build on this
#: string rather than retyping a shorter one and losing them.
PM_MEASURED = (
    "Worst 47.4 deg; 3/4 cells pass; 1.9 deg of margin; travel 2.00x of the "
    "budget, 50 % of the window"
)

SPEC_ROWS = (
    # (name, measured cell, verdict, source cell)
    ("Output band",
     "Floor 12 MHz; ceiling 20 MHz; the floor is 40 % short of the ceiling",
     "**MET**", f"`sim/{CAMPAIGN}/records/{RECORD}.md`"),
    ("Phase margin", PM_MEASURED, "**MET**", "Same record"),
    ("Standby current", "n/a -- no standby state exists", "**N/A**",
     "`spec/pll.md#standby-current`"),
)

#: The section 5 Output band row as the group-sequence tests need it: the two
#: curve figures have to appear verbatim in the row, which is the rule that
#: keeps the two tables one artefact.
CURVE_SPEC_ROW = (
    "Output band",
    "Floor 12 MHz; ceiling 20 MHz; the floor is 40 % short of the ceiling; "
    "0 non-monotonic curves of 5; worst adjacent overlap 5.9 %",
    "**MET**",
    f"`sim/{CAMPAIGN}/records/{RECORD}.md`",
)

MONOTONIC_ENTRY = (
    "Output band", "`0 non-monotonic curves of 5`", RECORD, "kvco_by_point.csv",
    "count(non-monotonic(fosc_hz by vctrl_v) by bundle+temp_c+vdd_v+band)", "1",
)
OVERLAP_ENTRY = (
    "Output band", "`5.9 %`", RECORD, "kvco_by_point.csv",
    "min(adjacent-overlap(fosc_hz by band) by bundle+temp_c+vdd_v)", "100",
)

PROVENANCE_HEADER = (
    "| §5 row | Quoted value | Record(s) | Evidence file | Reduction | Scale |\n"
    "|---|---|---|---|---|---|\n"
)
DERIVED_HEADER = (
    "| §5 row | Quoted value | Record(s) | Evidence file | Derivation | "
    "Constant | Scale |\n|---|---|---|---|---|---|---|\n"
)
RELATIVE_HEADER = (
    "| §5 row | Quoted value | Record(s) | Evidence file | Derivation | "
    "Scale |\n|---|---|---|---|---|---|\n"
)
EXCLUSION_HEADER = (
    "| §5 row | Why no value here is re-derived from a CSV |\n|---|---|\n"
)
UNGRADED_HEADER = (
    "| §5 row | Figure | Why it is not re-derived |\n|---|---|---|\n"
)

DEFAULT_PROVENANCE = [
    ("Output band", "`12 MHz`", RECORD, "vco_tuning.csv",
     "max(min(fosc_hz) by bundle+temp_c+vdd_v)", "1e-6"),
    ("Output band", "`20 MHz`", RECORD, "vco_tuning.csv",
     "min(max(fosc_hz) by bundle+temp_c+vdd_v)", "1e-6"),
    ("Phase margin", "`47.4`", RECORD, "loop_margins.csv",
     "min(pm_min_deg where on-icp-trim-rule)", "1"),
    ("Phase margin", "`3`", RECORD, "loop_margins.csv",
     "count(rows where pass_pm == 1)", "1"),
]

#: Rule 7: a measurement over a ratified line. 1.00 V of travel is 2.00x the
#: fixture's 0.5 V budget and 50 % of its 2.0 V window -- two different
#: arithmetics over one reduction, so a check that ignored the constant or the
#: scale could not pass both.
DEFAULT_DERIVED = [
    ("Phase margin", "`2.00x`", RECORD, "budget.csv",
     "max(span_v) / budget2-vctrl-consumption-v", "0.5 V", "1"),
    ("Phase margin", "`50 %`", RECORD, "budget.csv",
     "max(span_v) / dr003-vctrl-window-width-v", "2.0 V", "100"),
]

#: Rule 8: one measurement against another. The fixture's floor is 12 MHz and
#: its ceiling 20 MHz, so the floor falls 40 % short of the ceiling -- while
#: the RATIO of the two is 60 %, a true number that is not the claim. Both
#: operands are reductions DEFAULT_PROVENANCE already grades, which is rule
#: 8b: this table may not introduce an ingredient nobody graded.
DEFAULT_RELATIVE = [
    ("Output band", "`40 %`", RECORD, "vco_tuning.csv",
     "max(min(fosc_hz) by bundle+temp_c+vdd_v) shortfall-from "
     "min(max(fosc_hz) by bundle+temp_c+vdd_v)", "100"),
]

DEFAULT_EXCLUSIONS = [
    ("Standby current", "Waived -- no power-down mode exists in v1, so there "
                        "is no state to measure"),
]

#: A figure inside a GRADED row that nothing re-derives. The check requires
#: this list to exist and to stay attached to a figure section 5 still writes.
DEFAULT_UNGRADED = [
    ("Phase margin", "1.9 deg of margin",
     "The distance to the line is a spec arithmetic, not a column of the "
     "committed evidence file"),
]


def _spec_table(rows) -> str:
    out = ["| Parameter | v1 draft target | Measured / derived (3.3 V) | "
           "Verdict | Source (dated) |", "|---|---|---|---|---|"]
    for name, measured, verdict, source in rows:
        out.append(f"| {name} | a target | {measured} | {verdict} | {source} |")
    return "\n".join(out) + "\n"


def _provenance_table(entries) -> str:
    body = "".join(
        "| %s | %s | `%s` | `%s` | `%s` | `%s` |\n" % entry for entry in entries
    )
    return PROVENANCE_HEADER + body


def _derived_table(entries) -> str:
    body = "".join(
        "| %s | %s | `%s` | `%s` | `%s` | `%s` | `%s` |\n" % entry
        for entry in entries
    )
    return DERIVED_HEADER + body


def _relative_table(entries) -> str:
    body = "".join(
        "| %s | %s | `%s` | `%s` | `%s` | `%s` |\n" % entry for entry in entries
    )
    return RELATIVE_HEADER + body


def _exclusion_table(entries) -> str:
    body = "".join("| %s | %s |\n" % entry for entry in entries)
    return EXCLUSION_HEADER + body


def _ungraded_table(entries) -> str:
    body = "".join("| %s | %s | %s |\n" % entry for entry in entries)
    return UNGRADED_HEADER + body


def narration(groups=0, pairs=0, values=0, opposite=0,
              group_terms=None, pair_terms=None) -> str:
    """Section 5.1's prose about the check's OWN OK-line counts (rule 9).

    Rule 9 grades the three sentences in which section 5.1 quotes this check's
    OK line back to the reader, and a MISSING sentence fails rather than
    passing quietly -- deleting a narration must not be the way to stop it
    being stale.  So every fixture document has to carry all three, with the
    counts *that* fixture produces: the default is the all-zero document (no
    group-sequence derivation, no magnitude bound), and a test class that adds
    one passes its own counts here.

    ``group_terms``/``pair_terms`` are the breakdown operands, which the rule
    requires to come to the total beside them -- summed under ``+`` and
    multiplied under ``×``.  Both default to a two-operand breakdown of the
    total given, because a breakdown of one operand restates the total and
    explains nothing, which the rule refuses.
    """
    group_terms = ([(groups, "curves"), (0, "corners")]
                   if group_terms is None else group_terms)
    pair_terms = ([(pairs, "pairs"), (1, "corner")]
                  if pair_terms is None else pair_terms)
    sums = " + ".join("`%d` %s" % term for term in group_terms)
    products = " × ".join("`%d` %s" % term for term in pair_terms)
    return (
        "A derivation that examined nothing reports the same `0` as a clean "
        "grid, so the check prints the number of groups it examined "
        f"(`{groups}` here: {sums}) in its own OK line.  A worst overlap is "
        "silent the same way about how many intervals it beat, so that line "
        f"also prints the number of adjacent band pairs examined (`{pairs}` "
        f"here: {products}).\n\n"
        "A magnitude bound discards the sign it was taken over, so the check "
        "prints how many signed values each bound covered and how many of them "
        f"fell on the far side of zero from the binding end (`{values}` and "
        f"`{opposite}` here).\n"
    )


def proposal(
    spec_rows=SPEC_ROWS,
    provenance=None,
    derived=None,
    relative=None,
    exclusions=None,
    ungraded=None,
    include_5_1=True,
    include_derived=True,
    include_relative=True,
    narrated=None,
) -> str:
    provenance = DEFAULT_PROVENANCE if provenance is None else provenance
    derived = DEFAULT_DERIVED if derived is None else derived
    relative = DEFAULT_RELATIVE if relative is None else relative
    exclusions = DEFAULT_EXCLUSIONS if exclusions is None else exclusions
    ungraded = DEFAULT_UNGRADED if ungraded is None else ungraded
    narrated = narration() if narrated is None else narrated
    text = "# proposal\n\n## 5. Target specification\n\n"
    text += _spec_table(spec_rows) + "\n"
    if include_5_1:
        text += "### 5.1 Value provenance\n\n"
        text += narrated + "\n"
        text += _provenance_table(provenance) + "\n"
        if include_derived:
            text += _derived_table(derived) + "\n"
        if include_relative:
            text += _relative_table(relative) + "\n"
        text += _exclusion_table(exclusions) + "\n"
        text += _ungraded_table(ungraded) + "\n"
    text += "## 6. Next section\n"
    return text


class _Tree:
    """A throwaway repo tree with the real check installed at sim/lib/."""

    def __init__(self, root: Path):
        self.root = root
        (root / "sim" / "lib").mkdir(parents=True)
        shutil.copy2(CHECK, root / "sim" / "lib" / CHECK.name)
        shutil.copy2(CHECK_PY, root / "sim" / "lib" / CHECK_PY.name)
        install_checklib(root)

        rec_dir = root / "sim" / CAMPAIGN / "records"
        rec_dir.mkdir(parents=True)
        for rid in (RECORD, OTHER):
            (rec_dir / f"{rid}.md").write_text("# record\n")

        corners = root / "sim" / CAMPAIGN / "corners" / RECORD
        corners.mkdir(parents=True)
        (corners / "vco_tuning.csv").write_text(TUNING_CSV)
        (corners / "loop_margins.csv").write_text(MARGINS_CSV)
        (corners / "kvco_by_point.csv").write_text(CURVES_CSV)
        (corners / "mc_cp_dc.csv").write_text(MISMATCH_CSV)
        (corners / "mc_term3.csv").write_text(TERM3_CSV)
        (corners / "budget.csv").write_text(BUDGET_CSV)
        (corners / "spur_by_corner.csv").write_text(SPUR_CSV)
        (corners / "signed.csv").write_text(SIGNED_CSV)
        (corners / "fits.csv").write_text(FITS_CSV)

        (root / "spec").mkdir()
        (root / SPEC).write_text(SPEC_TEXT)
        dr_dir = root / "spec" / "decision-records"
        dr_dir.mkdir()
        (dr_dir / "DR-003-vco-band-map.md").write_text(DR003_TEXT)

        (root / "docs" / "chipalooza").mkdir(parents=True)
        self.write(proposal())

    def write(self, text: str) -> None:
        (self.root / PROPOSAL).write_text(text)

    def write_curves(self, text: str) -> None:
        (self.root / "sim" / CAMPAIGN / "corners" / RECORD
         / "kvco_by_point.csv").write_text(text)

    def write_evidence(self, name: str, text: str) -> None:
        (self.root / "sim" / CAMPAIGN / "corners" / RECORD
         / name).write_text(text)

    def write_other_evidence(self, name: str, text: str) -> None:
        """Evidence under the SECOND record, for a multi-record entry.

        Section 5.1 has entries that reduce six records of one file at once, so
        "the columns this entry may name" is a property of all of them together
        rather than of whichever one happens to be read first.
        """
        corners = self.root / "sim" / CAMPAIGN / "corners" / OTHER
        corners.mkdir(parents=True, exist_ok=True)
        (corners / name).write_text(text)

    def write_spec(self, text: str) -> None:
        (self.root / SPEC).write_text(text)

    def write_dr003(self, text: str) -> None:
        (self.root / "spec" / "decision-records"
         / "DR-003-vco-band-map.md").write_text(text)

    def write_record(self, rid: str, text: str) -> None:
        (self.root / "sim" / CAMPAIGN / "records" / f"{rid}.md").write_text(text)

    def write_logs(self, rid: str, names) -> None:
        """The per-corner logs a record's own table is checked against.

        Their CONTENTS are never read -- the check reads their names, to prove
        a markdown table has one row per simulation that ran.
        """
        corners = self.root / "sim" / CAMPAIGN / "corners" / rid
        corners.mkdir(parents=True, exist_ok=True)
        for name in corners.glob("*.log"):
            name.unlink()
        for name in names:
            (corners / f"{name}.log").write_text("ngspice log\n")

    def run(self) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", str(self.root / "sim" / "lib" / CHECK.name)],
            capture_output=True,
            text=True,
        )


class _TreeTest(TreeTestCase):
    tree_cls = _Tree


class TestCleanTree(_TreeTest):
    def test_a_consistent_document_passes(self):
        result = self.assertPasses()
        self.assertIn("4 quoted values re-derived", result.stdout)
        self.assertIn("all 3 section 5 rows accounted for", result.stdout)

    def test_the_grouped_reduction_is_not_a_flat_one(self):
        """`max(min(x) by corner)` must be the guaranteed floor, not min(x).

        The fixture's flat minimum is 5.0 MHz and its guaranteed floor is
        12.0 MHz. A check that silently dropped the grouping would accept
        5.000 here; this asserts it does not.
        """
        rows = list(SPEC_ROWS)
        rows[0] = ("Output band", "Floor 5.000 MHz; ceiling 20 MHz", "**MET**",
                   f"`sim/{CAMPAIGN}/records/{RECORD}.md`")
        entries = list(DEFAULT_PROVENANCE)
        entries[0] = ("Output band", "`5.000 MHz`", RECORD, "vco_tuning.csv",
                      "max(min(fosc_hz) by bundle+temp_c+vdd_v)", "1e-6")
        self.tree.write(proposal(spec_rows=tuple(rows), provenance=entries))
        self.assertFails("gives 12", "does not round to it")


class TestValueRule(_TreeTest):
    def test_a_drifted_value_fails(self):
        rows = list(SPEC_ROWS)
        rows[0] = ("Output band", "Floor 12.999 MHz; ceiling 20 MHz",
                   "**MET**", f"`sim/{CAMPAIGN}/records/{RECORD}.md`")
        entries = list(DEFAULT_PROVENANCE)
        entries[0] = ("Output band", "`12.999 MHz`", RECORD, "vco_tuning.csv",
                      "max(min(fosc_hz) by bundle+temp_c+vdd_v)", "1e-6")
        self.tree.write(proposal(spec_rows=tuple(rows), provenance=entries))
        self.assertFails("does not round to it at the 3 decimal place(s)")

    def test_a_value_correct_to_the_precision_written_passes(self):
        """12.0 MHz written to no decimals is 12; to four it is 12.0000.

        Both spellings must pass, and a figure the derived value does NOT
        round to at the precision written must not -- the neighbouring
        drift test covers that direction.
        """
        rows = list(SPEC_ROWS)
        rows[0] = ("Output band",
                   "Floor 12.0000 MHz; ceiling 20 MHz; the floor is 40 % "
                   "short of the ceiling",
                   "**MET**", f"`sim/{CAMPAIGN}/records/{RECORD}.md`")
        entries = list(DEFAULT_PROVENANCE)
        entries[0] = ("Output band", "`12.0000 MHz`", RECORD, "vco_tuning.csv",
                      "max(min(fosc_hz) by bundle+temp_c+vdd_v)", "1e-6")
        self.tree.write(proposal(spec_rows=tuple(rows), provenance=entries))
        self.assertPasses()

    def test_a_wrong_count_fails_exactly(self):
        entries = list(DEFAULT_PROVENANCE)
        entries[3] = ("Phase margin", "`4`", RECORD, "loop_margins.csv",
                      "count(rows where pass_pm == 1)", "1")
        rows = list(SPEC_ROWS)
        rows[1] = ("Phase margin",
                   PM_MEASURED.replace("3/4 cells pass", "4/4 cells pass"),
                   "**MET**", "Same record")
        self.tree.write(proposal(spec_rows=tuple(rows), provenance=entries))
        self.assertFails("counts 3")

    def test_the_scale_is_applied(self):
        rows = list(SPEC_ROWS)
        rows[0] = ("Output band", "Floor 12000000 MHz; ceiling 20 MHz",
                   "**MET**", f"`sim/{CAMPAIGN}/records/{RECORD}.md`")
        entries = list(DEFAULT_PROVENANCE)
        entries[0] = ("Output band", "`12000000 MHz`", RECORD, "vco_tuning.csv",
                      "max(min(fosc_hz) by bundle+temp_c+vdd_v)", "1e-6")
        self.tree.write(proposal(spec_rows=tuple(rows), provenance=entries))
        self.assertFails("does not round to it")


class TestSignFlippingScale(_TreeTest):
    """A magnitude quoted from a uniformly-signed column, graded at scale -1.

    The Supply sensitivity -- DC row quotes `0.60-0.72 ns` of static-phase
    movement from a column holding -0.6048 and -0.7216. Scale -1 grades it,
    and swaps which aggregate gives which end. What makes that safe is that
    the check compares the SIGNED product: a positive value in the selection,
    or a larger negative one, moves the result off the quoted figure rather
    than being read as a magnitude. Each of those is asserted here.
    """

    DECAY_CSV = "corner,d_phi_ns\nc1,-0.6048\nc2,-0.7216\n"

    def _grade(self, quoted, reduction, scale):
        self.tree.write_evidence("phase_decay.csv", self.DECAY_CSV)
        rows = list(SPEC_ROWS)
        rows[1] = ("Phase margin",
                   PM_MEASURED + "; 0.60-0.72 ns of movement",
                   "**MET**", "Same record")
        entries = list(DEFAULT_PROVENANCE) + [
            ("Phase margin", "`%s`" % quoted, RECORD, "phase_decay.csv",
             reduction, scale),
        ]
        self.tree.write(proposal(spec_rows=tuple(rows), provenance=entries))

    def test_both_ends_pass_at_scale_minus_one(self):
        self._grade("0.60", "max(d_phi_ns)", "-1")
        self.assertPasses()
        self._grade("0.72 ns", "min(d_phi_ns)", "-1")
        self.assertPasses()

    def test_without_the_sign_flip_the_magnitude_fails(self):
        self._grade("0.60", "max(d_phi_ns)", "1")
        self.assertFails("gives -0.6048")

    def test_the_flip_swaps_which_aggregate_gives_which_end(self):
        self._grade("0.72 ns", "max(d_phi_ns)", "-1")
        self.assertFails("gives 0.6048")

    def test_a_mixed_sign_column_is_not_read_as_a_magnitude(self):
        self._grade("0.60", "max(d_phi_ns)", "-1")
        self.tree.write_evidence("phase_decay.csv",
                                 self.DECAY_CSV + "c3,0.6048\n")
        self.assertFails("gives -0.6048")


class TestDriftBetweenTheTwoTables(_TreeTest):
    def test_a_figure_not_present_in_the_section_5_row_fails(self):
        """The rule that makes the two tables one artefact rather than two.

        `12.0000 MHz` is the correct value at a precision section 5 does not
        write it to, so rule 4 is satisfied and only rule 3 fires: the failure
        really is "these two tables disagree", not a wrong number.
        """
        entries = list(DEFAULT_PROVENANCE)
        entries[0] = ("Output band", "`12.0000 MHz`", RECORD, "vco_tuning.csv",
                      "max(min(fosc_hz) by bundle+temp_c+vdd_v)", "1e-6")
        self.tree.write(proposal(provenance=entries))
        self.assertFails("does not appear in that section 5 row", "drifted")

    def test_an_entry_naming_no_section_5_row_fails(self):
        entries = DEFAULT_PROVENANCE + [
            ("Nonexistent row", "`12 MHz`", RECORD, "vco_tuning.csv",
             "min(fosc_hz)", "1e-6")
        ]
        self.tree.write(proposal(provenance=entries))
        self.assertFails("names a section 5 row that does not exist")


class TestGradingRowPrologue(_TreeTest):
    """The row checks all three grading tables make before their own rule.

    The value-provenance table, rule 7's and rule 8's read a row the same
    way before grading anything: it has the table's column count, it names a
    section 5 row that exists, and -- rule 3 -- the figure it quotes appears
    verbatim in that row. The code is one function and only the wording
    differs, so each table's wording is pinned here beside the other two:
    sharing the code must not blur them. Every diagnostic a row produces is
    prefixed with its `section 5.1 <kind> <row> / <figure>` context, so that
    prefix is pinned with it.
    """

    #: Two cells: short of every table's column count.
    SHORT_ROW = "| Output band | `12 MHz` |\n"

    def write_short_row(self, header):
        self.tree.write(proposal().replace(header, header + self.SHORT_ROW, 1))

    def test_a_short_value_provenance_row_fails(self):
        self.write_short_row(PROVENANCE_HEADER)
        self.assertFails("section 5.1 provenance row has 2 columns, expected 6")

    def test_a_short_derived_figure_row_fails(self):
        self.write_short_row(DERIVED_HEADER)
        self.assertFails("section 5.1 derived-figure row has 2 columns, "
                         "expected 7")

    def test_a_short_relative_figure_row_fails(self):
        self.write_short_row(RELATIVE_HEADER)
        self.assertFails("section 5.1 relative-figure row has 2 columns, "
                         "expected 6")

    def test_a_value_naming_no_section_5_row_fails(self):
        self.tree.write(proposal(provenance=DEFAULT_PROVENANCE + [
            ("Ghost row", "`12 MHz`", RECORD, "vco_tuning.csv",
             "min(fosc_hz)", "1e-6"),
        ]))
        self.assertFails("section 5.1 entry Ghost row / `12 MHz`: names a "
                         "section 5 row that does not exist")

    def test_a_derived_figure_naming_no_section_5_row_fails(self):
        self.tree.write(proposal(derived=DEFAULT_DERIVED + [
            ("Ghost row", "`2.00x`", RECORD, "budget.csv",
             "max(span_v) / budget2-vctrl-consumption-v", "0.5 V", "1"),
        ]))
        self.assertFails("section 5.1 derived figure Ghost row / `2.00x`: "
                         "names a section 5 row that does not exist")

    def test_a_relative_figure_naming_no_section_5_row_fails(self):
        self.tree.write(proposal(relative=DEFAULT_RELATIVE + [
            ("Ghost row", "`40 %`", RECORD, "vco_tuning.csv",
             DEFAULT_RELATIVE[0][4], "100"),
        ]))
        self.assertFails("section 5.1 relative figure Ghost row / `40 %`: "
                         "names a section 5 row that does not exist")

    def test_a_value_not_in_its_section_5_row_fails(self):
        entries = list(DEFAULT_PROVENANCE)
        entries[0] = ("Output band", "`12.0000 MHz`", RECORD, "vco_tuning.csv",
                      "max(min(fosc_hz) by bundle+temp_c+vdd_v)", "1e-6")
        self.tree.write(proposal(provenance=entries))
        self.assertFails("section 5.1 entry Output band / `12.0000 MHz`: the "
                         "quoted value does not appear in that section 5 row")

    def test_a_derived_figure_not_in_its_section_5_row_fails(self):
        rows = list(SPEC_ROWS)
        rows[1] = ("Phase margin",
                   PM_MEASURED.replace("travel 2.00x of the budget, ", ""),
                   "**MET**", "Same record")
        self.tree.write(proposal(spec_rows=tuple(rows)))
        self.assertFails("section 5.1 derived figure Phase margin / `2.00x`: "
                         "the derived figure does not appear in that section "
                         "5 row")

    def test_a_relative_figure_not_in_its_section_5_row_fails(self):
        rows = list(SPEC_ROWS)
        rows[0] = ("Output band", "Floor 12 MHz; ceiling 20 MHz", "**MET**",
                   f"`sim/{CAMPAIGN}/records/{RECORD}.md`")
        self.tree.write(proposal(spec_rows=tuple(rows)))
        self.assertFails("section 5.1 relative figure Output band / `40 %`: "
                         "the relative figure does not appear in that section "
                         "5 row")


class TestCitationRule(_TreeTest):
    def test_reducing_a_record_the_row_does_not_cite_fails(self):
        entries = list(DEFAULT_PROVENANCE)
        entries[0] = ("Output band", "`12 MHz`", OTHER, "vco_tuning.csv",
                      "max(min(fosc_hz) by bundle+temp_c+vdd_v)", "1e-6")
        self.tree.write(proposal(provenance=entries))
        self.assertFails("which that section 5 row does not cite")

    def test_same_record_inherits_the_preceding_rows_citation(self):
        """The Phase margin row's Source cell says only "Same record"."""
        self.assertPasses()

    def test_a_record_not_on_the_tree_fails(self):
        missing = "20990101-000000-fffffff"
        rows = list(SPEC_ROWS)
        rows[0] = ("Output band", "Floor 12 MHz; ceiling 20 MHz",
                   "**MET**", f"`sim/{CAMPAIGN}/records/{missing}.md`")
        entries = list(DEFAULT_PROVENANCE)
        entries[0] = ("Output band", "`12 MHz`", missing, "vco_tuning.csv",
                      "max(min(fosc_hz) by bundle+temp_c+vdd_v)", "1e-6")
        entries[1] = ("Output band", "`20 MHz`", missing, "vco_tuning.csv",
                      "min(max(fosc_hz) by bundle+temp_c+vdd_v)", "1e-6")
        self.tree.write(proposal(spec_rows=tuple(rows), provenance=entries))
        self.assertFails("is not on the tree")

    def test_an_uncommitted_evidence_file_fails(self):
        entries = list(DEFAULT_PROVENANCE)
        entries[0] = ("Output band", "`12 MHz`", RECORD, "not_committed.csv",
                      "max(min(fosc_hz) by bundle+temp_c+vdd_v)", "1e-6")
        self.tree.write(proposal(provenance=entries))
        self.assertFails("no committed evidence file at")


class TestCoverageRule(_TreeTest):
    def test_a_row_in_neither_table_fails(self):
        self.tree.write(proposal(exclusions=[]))
        self.assertFails("appears in neither of section 5.1's tables")

    def test_a_row_in_both_tables_fails(self):
        self.tree.write(
            proposal(
                exclusions=DEFAULT_EXCLUSIONS
                + [("Output band", "a reason long enough to be a real one")]
            )
        )
        self.assertFails("is both graded and excluded")

    def test_an_exclusion_without_a_reason_fails(self):
        self.tree.write(proposal(exclusions=[("Standby current", "n/a")]))
        self.assertFails("gives no real reason")

    def test_an_exclusion_naming_no_section_5_row_fails(self):
        self.tree.write(
            proposal(
                exclusions=DEFAULT_EXCLUSIONS
                + [("Ghost row", "a reason long enough to be a real one")]
            )
        )
        self.assertFails("names a section 5 row that does not exist")


class TestGroupSequenceDerivations(_TreeTest):
    """The two figures that are properties of a CURVE, not of cells.

    `count(non-monotonic(...))` grades a **zero**, which is the most dangerous
    kind of figure to grade: a derivation that examined nothing reports exactly
    what a clean grid reports. Most of these tests exist to show that this one
    does not pass vacuously.
    """

    def write(self, entries=None, spec_rows=None, csv_text=None):
        if csv_text is not None:
            self.tree.write_curves(csv_text)
        rows = list(SPEC_ROWS)
        rows[0] = CURVE_SPEC_ROW if spec_rows is None else spec_rows
        provenance = DEFAULT_PROVENANCE + (
            [MONOTONIC_ENTRY, OVERLAP_ENTRY] if entries is None else entries
        )
        self.tree.write(proposal(
            spec_rows=tuple(rows),
            provenance=provenance,
            # Rule 9: five curves + two corners is the group count these
            # entries produce, and three the adjacent-pair count -- the same
            # two numbers this class's passing test asserts out of the OK line.
            narrated=narration(
                groups=7, pairs=3,
                group_terms=[(5, "curves"), (2, "corners")],
                pair_terms=[(3, "pairs"), (1, "corner")],
            ),
        ))

    @staticmethod
    def remap_bands(csv_text, bundle, mapping):
        """CURVES_CSV with one bundle's band codes relabelled.

        One pass over the rows rather than chained `str.replace` calls, which
        would re-match rows an earlier substitution had just renamed.
        """
        out = [csv_text.strip().split("\n")[0]]
        for line in csv_text.strip().split("\n")[1:]:
            fields = line.split(",")
            if fields[0] == bundle:
                fields[3] = mapping.get(fields[3], fields[3])
            out.append(",".join(fields))
        return "\n".join(out) + "\n"

    def test_both_curve_derivations_pass_and_report_their_group_count(self):
        self.write()
        result = self.assertPasses()
        self.assertIn("6 quoted values re-derived", result.stdout)
        # Seven groups: five curves for the monotonicity derivation and two
        # corners for the overlap one. Three pairs: c1's single 0-1 and c2's
        # 0-1 and 1-2 -- the count that tells a worst overlap taken over every
        # adjacent band apart from one taken over a gapped subset of them.
        self.assertIn("2 of them group-sequence derivations over 7 groups, "
                      "3 adjacent-axis pair(s) examined", result.stdout)

    def test_a_dip_in_one_curve_is_counted(self):
        """The fault the figure exists to exclude: f falls back mid-sweep."""
        self.write(csv_text=CURVES_CSV.replace(
            "c1,27,3.30,0,1.50,14000000", "c1,27,3.30,0,1.50,11000000"))
        self.assertFails("counts 1")

    def test_a_falling_curve_is_still_monotonic(self):
        """"Monotonic" is the document's word, and it has two directions.

        This pins the definition rather than assuming it: a curve that falls
        throughout is monotonic, and the check must not silently grade the
        stronger "strictly rising" claim the document does not make.
        """
        self.write(csv_text=CURVES_CSV.replace(
            "c1,27,3.30,1,0.90,13000000\nc1,27,3.30,1,1.20,16000000\n"
            "c1,27,3.30,1,1.50,20000000",
            "c1,27,3.30,1,0.90,20000000\nc1,27,3.30,1,1.20,16000000\n"
            "c1,27,3.30,1,1.50,13000000"))
        # c1's overlap pair is now 14/13 - 1 with band 1's minimum at 13 MHz
        # still, so 5.9 % is unchanged and only monotonicity is under test.
        self.assertPasses()

    def test_a_tie_inside_a_curve_is_still_monotonic(self):
        self.write(csv_text=CURVES_CSV.replace(
            "c1,27,3.30,0,1.20,12000000", "c1,27,3.30,0,1.20,10000000"))
        self.assertPasses()

    def test_a_misspelled_grouping_column_fails(self):
        """Without this, every curve pools into one group and 0 is a fluke."""
        entries = [
            ("Output band", "`0 non-monotonic curves of 5`", RECORD,
             "kvco_by_point.csv",
             "count(non-monotonic(fosc_hz by vctrl_v) by bundel+band)", "1"),
            OVERLAP_ENTRY,
        ]
        self.write(entries=entries)
        self.assertFails("names column `bundel`",
                         "kvco_by_point.csv does not have",
                         "Its columns are: bundle, temp_c, vdd_v, band, "
                         "vctrl_v, fosc_hz")

    def test_an_evidence_file_with_no_data_rows_cannot_report_zero(self):
        self.write(csv_text="bundle,temp_c,vdd_v,band,vctrl_v,fosc_hz\n")
        self.assertFails("hold no data rows")

    def test_a_one_point_curve_is_not_a_sequence_test(self):
        self.write(csv_text=CURVES_CSV + "c3,27,3.30,0,0.90,9000000\n")
        self.assertFails("a sequence test over fewer than two points is not a "
                         "test")

    def test_a_repeated_ordering_value_is_ambiguous(self):
        self.write(csv_text=CURVES_CSV.replace(
            "c1,27,3.30,0,1.20,12000000", "c1,27,3.30,0,0.90,12000000"))
        self.assertFails("repeats a value of the ordering column `vctrl_v`")

    def test_a_non_numeric_cell_is_an_error_not_a_skip(self):
        self.write(csv_text=CURVES_CSV.replace(
            "c1,27,3.30,0,1.20,12000000", "c1,27,3.30,0,1.20,n/a"))
        self.assertFails("is not a number",
                         "error rather than a skip")

    def test_the_overlap_is_the_worst_pair_of_the_worst_corner(self):
        """7.1 % is c2's FIRST pair; 7.7 % is c1's only one. Neither passes.

        Both are figures a flattened implementation would produce, so quoting
        either against this fixture must fail.
        """
        for wrong in ("7.1 %", "7.7 %"):
            with self.subTest(wrong=wrong):
                entries = [
                    MONOTONIC_ENTRY,
                    ("Output band", "`%s`" % wrong, RECORD,
                     "kvco_by_point.csv",
                     "min(adjacent-overlap(fosc_hz by band) "
                     "by bundle+temp_c+vdd_v)", "100"),
                ]
                self.write(
                    entries=entries,
                    spec_rows=(
                        "Output band",
                        "Floor 12 MHz; ceiling 20 MHz; 0 non-monotonic curves "
                        "of 5; worst adjacent overlap %s" % wrong,
                        "**MET**",
                        f"`sim/{CAMPAIGN}/records/{RECORD}.md`",
                    ),
                )
                self.assertFails("does not round to it")

    def test_a_corner_with_no_consecutive_bands_fails(self):
        self.write(csv_text=CURVES_CSV.replace(
            "c1,27,3.30,1,", "c1,27,3.30,3,"))
        self.assertFails("no pair of consecutive `band` values")

    def test_a_partially_gapped_corner_fails(self):
        """The case a `continue` used to pass quietly (issue #566).

        A corner holding bands `0, 1, 3` has one pair where it looks like it
        has two, and the figure the derivation reports -- a worst overlap --
        says nothing about how many intervals it was the worst of. So a gap is
        an error, not a shorter walk: the wholly gapped corner above already
        hard-fails, and it would be strange for a corner that is *half* missing
        to be the one that passes.

        Gaps at the end of the run, at the start, and in the middle are each
        exercised, because a walk that pairs `k` with `k+1` fails differently
        at each position.

        The first case is the negative control: c2's bands become `1, 2, 5`,
        whose surviving `1`-`2` pair is the 5.88 % one the document quotes, so
        the whole tree still GRADES CLEAN and the gap is the only thing wrong
        with it. That fixture passed under the `continue` this replaced.
        """
        cases = (
            # bands 1, 2, 5 -- the quoted 5.9 % survives the gap untouched
            ({"0": "5"}, None, "2 then 5", "1 pair(s) of the 2 that 3 values"),
            # bands 0, 1, 3 -- gap after the last pair
            ({"2": "3"}, None, "1 then 3", "1 pair(s) of the 2 that 3 values"),
            # bands 1, 3, 4 -- gap before the only pair
            ({"0": "1", "1": "3", "2": "4"}, None,
             "1 then 3", "1 pair(s) of the 2 that 3 values"),
            # bands 0, 1, 3, 4 -- a pair on either side of the gap
            ({"2": "3"},
             "c2,27,3.30,4,0.90,22000000\nc2,27,3.30,4,1.20,24000000\n"
             "c2,27,3.30,4,1.50,26000000\n",
             "1 then 3", "2 pair(s) of the 3 that 4 values"),
        )
        for mapping, extra, gap, counted in cases:
            with self.subTest(mapping=mapping, extra=extra):
                csv_text = self.remap_bands(CURVES_CSV, "c2", mapping)
                self.write(csv_text=csv_text + (extra or ""))
                self.assertFails(
                    "group c2/27/3.30 has a gap in its `band` run (%s)" % gap,
                    "pairs `band` with `band`+1",
                    "would examine %s look like they hold" % counted,
                )

    def test_a_whole_run_of_bands_is_not_read_as_a_gap(self):
        """The other direction: relabelling a whole run must still pass.

        Without this, "fail on a gap" could be satisfied by a check that fails
        on any band code it does not recognise. c2's bands become 5, 6, 7 --
        still unit-spaced, so still two pairs, and 5.9 % is unchanged because
        the frequencies did not move.
        """
        self.write(csv_text=self.remap_bands(
            CURVES_CSV, "c2", {"0": "5", "1": "6", "2": "7"}))
        result = self.assertPasses()
        self.assertIn("3 adjacent-axis pair(s) examined", result.stdout)

    def test_count_over_a_group_scalar_is_rejected(self):
        entries = [
            MONOTONIC_ENTRY,
            ("Output band", "`5.9 %`", RECORD, "kvco_by_point.csv",
             "count(adjacent-overlap(fosc_hz by band) by bundle+temp_c+vdd_v)",
             "100"),
        ]
        self.write(entries=entries)
        self.assertFails("is a group scalar, not a predicate")

    def test_an_aggregate_over_a_group_predicate_is_rejected(self):
        entries = [
            ("Output band", "`0 non-monotonic curves of 5`", RECORD,
             "kvco_by_point.csv",
             "min(non-monotonic(fosc_hz by vctrl_v) by bundle+band)", "1"),
            OVERLAP_ENTRY,
        ]
        self.write(entries=entries)
        self.assertFails("is a group predicate")

    def test_a_where_clause_on_a_sequence_derivation_is_rejected(self):
        """Rejected explicitly rather than silently misparsed."""
        entries = [
            ("Output band", "`0 non-monotonic curves of 5`", RECORD,
             "kvco_by_point.csv",
             "count(non-monotonic(fosc_hz by vctrl_v) by bundle+band "
             "where band == 0)", "1"),
            OVERLAP_ENTRY,
        ]
        self.write(entries=entries)
        self.assertFails("takes no where-clause")


class TestSignedTailStatistic(_TreeTest):
    """`sig3` and `worst-magnitude`: the statistic DR-018's term 1 is.

    Every other reduction in this grammar is an extremum or a count -- a figure
    a reader can find by eye in the CSV. This one is not: it is a selection
    (worst point of the control window), then a tail (`|mean| + 3*sigma` over
    that corner's samples), then a worst case (over corners). Collapsing any
    level gives a smaller, plausible-looking number, which is exactly how the
    campaign's own reported figure was 13.2172 % for months when the honest
    reading of its column header was 17.4798 % (DR-018 Amendment A1, #487). So
    most of these tests assert that a COLLAPSED reading fails.
    """

    SPUR_ROW = (
        "Reference spur",
        "term 1 at its measured 13 %; term 3 residual 13 C",
        "**MET**",
        f"`sim/{CAMPAIGN}/records/{RECORD}.md`",
    )
    THREE_LEVEL = (
        "max(sig3(worst-magnitude(mism_pct by vctrl_v) by seed) by corner)"
    )

    def write(self, value="`13 %`", reduction=None, measured=None,
              entries=None, groups=6):
        rows = list(SPEC_ROWS) + [
            (self.SPUR_ROW[0],
             self.SPUR_ROW[1] if measured is None else measured,
             self.SPUR_ROW[2], self.SPUR_ROW[3])
        ]
        if entries is None:
            entries = [(
                "Reference spur", value, RECORD, "mc_cp_dc.csv",
                self.THREE_LEVEL if reduction is None else reduction, "1",
            )]
        self.tree.write(proposal(
            spec_rows=tuple(rows),
            provenance=DEFAULT_PROVENANCE + entries,
            exclusions=DEFAULT_EXCLUSIONS,
            # Rule 9: the default entry's innermost grouping is two corners x
            # three samples, so section 5.1 has to narrate six groups. An
            # override that drops the group verb narrates none.
            narrated=narration(
                groups=groups,
                group_terms=[(groups, "windows"), (0, "curves")],
            ),
        ))

    def test_the_three_level_statistic_passes_and_counts_its_groups(self):
        self.write()
        result = self.assertPasses()
        self.assertIn("5 quoted values re-derived", result.stdout)
        # One derivation (this entry), six innermost groups (2 corners x 3
        # samples) -- not two derivations, one per corner partition.
        self.assertIn("1 of them group-sequence derivations over 6 groups",
                      result.stdout)

    def test_folding_the_samples_to_magnitudes_gives_a_different_number(self):
        """9 is the folded reading. It is the mistake DR-018 A1 corrected."""
        self.write(value="`9 %`", measured="term 1 at its measured 9 %")
        self.assertFails("gives 13", "does not round to it")

    def test_pooling_the_corners_gives_a_different_number(self):
        """9.49 pools the six samples into one tail instead of two."""
        self.write(value="`9.49 %`", measured="term 1 at its measured 9.49 %")
        self.assertFails("gives 13", "does not round to it")

    def test_selecting_the_window_point_by_value_gives_a_different_number(self):
        """8.91 is what selecting each sample's largest SIGNED value gives.

        `worst-magnitude` compares magnitudes and then keeps the sign, which is
        the "worst point in the window" convention sim/cp-compliance uses; a
        plain max would silently drop every negative worst case.
        """
        self.write(value="`8.91 %`", measured="term 1 at its measured 8.91 %")
        self.assertFails("gives 13", "does not round to it")

    def test_a_magnitude_tie_with_opposite_signs_is_ambiguous(self):
        self.write_tie = MISMATCH_CSV.replace(
            "k1,1,1.65,2", "k1,1,1.65,3")
        self.tree.write_evidence("mc_cp_dc.csv", self.write_tie)
        self.write()
        self.assertFails("tying at magnitude", "sign is ambiguous")

    def test_a_repeated_control_voltage_inside_a_window_is_ambiguous(self):
        self.tree.write_evidence("mc_cp_dc.csv", MISMATCH_CSV.replace(
            "k1,1,1.65,2", "k1,1,0.90,2"))
        self.write()
        self.assertFails("repeats a value of the ordering column `vctrl_v`")

    def test_a_misspelled_outer_grouping_column_fails(self):
        """Without this the two corners pool and the tail is the wrong one."""
        self.write(reduction=(
            "max(sig3(worst-magnitude(mism_pct by vctrl_v) by seed) by cornor)"
        ))
        self.assertFails("groups by column `cornor`",
                         "mc_cp_dc.csv does not have",
                         "Its columns are: corner, seed, vctrl_v, mism_pct")

    def test_a_group_predicate_does_not_compose_three_deep(self):
        self.write(reduction=(
            "max(sig3(non-monotonic(mism_pct by vctrl_v) by seed) by corner)"
        ))
        self.assertFails("is a group predicate",
                         "does not compose into a three-level reduction")

    def test_count_over_the_worst_magnitude_verb_is_rejected(self):
        self.write(reduction=(
            "count(worst-magnitude(mism_pct by vctrl_v) by seed)"
        ))
        self.assertFails("is a group scalar, not a predicate")

    def test_the_grouped_statistic_is_the_worst_corner(self):
        """Two-level `max(sig3(COL) by KEY)`, no selection step."""
        self.write(groups=0, entries=[(
            "Reference spur", "`13 C`", RECORD, "mc_term3.csv",
            "max(sig3(qnet_c) by corner)", "1",
        )])
        self.assertPasses()

    def test_the_flat_statistic_is_the_pooled_one(self):
        """`sig3(COL)` with no grouping pools every row, and says so: 9.49."""
        self.write(
            groups=0,
            measured="term 1 at its measured 13 %; term 3 residual 9.49 C",
            entries=[(
                "Reference spur", "`9.49 C`", RECORD, "mc_term3.csv",
                "sig3(qnet_c)", "1",
            )],
        )
        self.assertPasses()

    def test_a_one_sample_group_is_not_a_tail(self):
        """A single sample has no standard deviation, so no 3 sigma either."""
        self.tree.write_evidence("mc_term3.csv", TERM3_CSV + "k3,1,7\n")
        self.write(entries=[(
            "Reference spur", "`13 C`", RECORD, "mc_term3.csv",
            "max(sig3(qnet_c) by corner)", "1",
        )])
        self.assertFails("sig3 needs at least two samples")


class TestMagnitudeBound(_TreeTest):
    """`maxmag`: a two-sided bound over a signed column.

    Section 5's `5.7 mV` says the closed loop's measured `VCTRL` travel agrees
    with what the selected band requires "to within 5.7 mV at every cell" --
    a claim about BOTH ends of a signed column. `max()` grades its positive
    end and `min()` its negative one, so either would have graded half of a
    two-sided bound and printed it as the bound. That is why the figure sat in
    section 5.1's ungraded list until this aggregate existed, with the reason
    "the grammar has no magnitude aggregate".

    The fixture's binding end is NEGATIVE on purpose (the repository's is
    positive), so a `max()` wearing the new name cannot pass these tests by
    matching the real tree's arithmetic by luck.
    """

    ROW = (
        "Supply sensitivity",
        "the open-loop prediction agrees to within 5.7 mV at every cell",
        "**MET**",
        f"`sim/{CAMPAIGN}/records/{RECORD}.md`",
    )

    def write(self, value="`5.7 mV`", reduction="maxmag(err_v)", scale="1e3",
              measured=None, values=4, opposite=2):
        rows = list(SPEC_ROWS) + [
            (self.ROW[0], self.ROW[1] if measured is None else measured,
             self.ROW[2], self.ROW[3])
        ]
        self.tree.write(proposal(
            spec_rows=tuple(rows),
            provenance=DEFAULT_PROVENANCE + [
                (self.ROW[0], value, RECORD, "signed.csv", reduction, scale),
            ],
            # Rule 9: the flat bound covers all four signed values, two of them
            # on the positive side of a negative binding end. Grouping the
            # bound by corner moves the second number, and section 5.1's
            # narration of it has to move too.
            narrated=narration(values=values, opposite=opposite),
        ))

    def test_the_bound_is_the_largest_magnitude_either_side_of_zero(self):
        self.write()
        result = self.assertPasses()
        # 4 signed values, 2 of them positive against a negative binding end;
        # the zero row is claimed by neither side.
        self.assertIn(
            "1 magnitude bound(s) over 4 signed value(s), 2 of them on the "
            "far side of zero from the binding end",
            result.stdout,
        )

    def test_max_grades_the_other_end_and_fails(self):
        """The half-bound this aggregate exists to stop being written."""
        self.write(reduction="max(err_v)")
        self.assertFails("gives 3.1", "does not round to it")

    def test_min_is_a_signed_end_not_a_bound(self):
        """`min` returns -5.7 mV: the right magnitude, the wrong figure."""
        self.write(reduction="min(err_v)")
        self.assertFails("gives -5.7", "does not round to it")

    def test_the_name_is_not_parsed_as_max(self):
        """`max` is a PREFIX of `maxmag`, and alternations are first-match.

        If the grammar's name list were read in declaration order without the
        length sort, a regex engine that did not backtrack would match `max`
        and then fail on the leading `mag` -- or, worse, a future form added
        to this grammar would. The passing case above already depends on this;
        this test names the hazard so a regression is diagnosed rather than
        puzzled over.
        """
        self.write(reduction="maxmag(err_v)", value="`3.1 mV`",
                   measured="the open-loop prediction agrees to within "
                            "3.1 mV at every cell")
        self.assertFails("gives 5.7", "does not round to it")

    def test_a_bound_over_a_single_value_is_that_value(self):
        self.write(reduction="maxmag(err_v where cell == b)")
        self.assertFails("a magnitude bound is a bound over a set",
                         "a bound over one value is that value")

    def test_an_opposite_sign_tie_is_not_ambiguous_here(self):
        """`worst-magnitude` refuses this tie; `maxmag` must not.

        That verb keeps the selected point's sign, so +x against -x is a coin
        toss. This aggregate discards the sign, so both ties give the same
        answer -- and a guard copied without its reason would reject a
        document that is not wrong.
        """
        self.tree.write_evidence(
            "signed.csv", SIGNED_CSV.replace("c,c2,+0.0031", "c,c2,+0.0057"))
        self.write()
        self.assertPasses()

    def test_it_composes_with_grouping(self):
        """`min(maxmag(COL) by KEY)`: the best corner's own bound, 3.1 mV.

        Different from the flat bound (5.7), so a check that dropped the
        grouping could not pass this.
        """
        self.write(
            value="`3.1 mV`",
            reduction="min(maxmag(err_v) by corner)",
            measured="no corner's own bound is worse than 3.1 mV at best",
            opposite=1,
        )
        result = self.assertPasses()
        self.assertIn("2 magnitude bound(s) over 4 signed value(s), 1 of "
                      "them on the far side of zero", result.stdout)

    def test_a_misspelled_column_fails(self):
        self.write(reduction="maxmag(errr_v)")
        self.assertFails("names column `errr_v`",
                         "signed.csv does not have")


class TestNarratedOkLineCounts(_TreeTest):
    """Rule 9: section 5.1's narration of this check's OWN OK-line counts.

    Rules 1-8 grade section 5's numbers.  The counts in the OK line -- how many
    groups a sequence derivation examined, how many adjacent pairs a worst
    overlap was the worst of, how many signed values a magnitude bound covered
    and how many of them sat on the far side of zero -- are quoted back to the
    reader in section 5.1's prose, and until 2026-09-28 not one of them was
    graded.

    They had already drifted.  #597 widened `sim/mc-cp-mismatch`'s corner axis
    from three corners to 21; the group count moved from 867 to 2667 and the
    Monte Carlo addend inside the same parenthetical from 300 to 2100, the
    check went on printing the true numbers, and CI stayed green for a day over
    the one paragraph whose entire subject is numbers that cannot drift.  So
    the tests below are mostly about what this rule *catches*: a drifted total,
    a drifted addend, a narration that has been reworded past its anchor, and a
    narration that has been deleted outright.
    """

    #: The curve fixture's counts: seven groups (five curves for the
    #: monotonicity derivation, two corners for the overlap one) over three
    #: adjacent band pairs -- the same numbers TestGroupSequenceDerivations
    #: asserts out of the OK line, here asserted from the document's side.
    GROUPS, PAIRS = 7, 3

    #: The magnitude-bound row, graded exactly as TestMagnitudeBound grades it,
    #: because this rule's third narration is about that class's two counts.
    BOUND_ROW = TestMagnitudeBound.ROW

    def write_curves(self, narrated=None, **kwargs):
        rows = list(SPEC_ROWS)
        rows[0] = CURVE_SPEC_ROW
        if narrated is None:
            narrated = self.curve_narration(**kwargs)
        self.tree.write(proposal(
            spec_rows=tuple(rows),
            provenance=DEFAULT_PROVENANCE + [MONOTONIC_ENTRY, OVERLAP_ENTRY],
            narrated=narrated,
        ))

    def curve_narration(self, groups=None, pairs=None,
                        group_terms=None, pair_terms=None):
        return narration(
            groups=self.GROUPS if groups is None else groups,
            pairs=self.PAIRS if pairs is None else pairs,
            group_terms=([(5, "curves"), (2, "corners")]
                         if group_terms is None else group_terms),
            pair_terms=([(3, "pairs"), (1, "corner")]
                        if pair_terms is None else pair_terms),
        )

    def write_bound(self, values=4, opposite=2):
        rows = list(SPEC_ROWS) + [self.BOUND_ROW]
        self.tree.write(proposal(
            spec_rows=tuple(rows),
            provenance=DEFAULT_PROVENANCE + [
                (self.BOUND_ROW[0], "`5.7 mV`", RECORD, "signed.csv",
                 "maxmag(err_v)", "1e3"),
            ],
            narrated=narration(values=values, opposite=opposite),
        ))

    # -- the counts themselves ------------------------------------------------

    def test_a_document_that_narrates_its_counts_correctly_passes(self):
        self.write_curves()
        result = self.assertPasses()
        self.assertIn("group-sequence derivations over 7 groups, "
                      "3 adjacent-axis pair(s) examined", result.stdout)
        self.assertIn("4 of this line's own count(s) re-checked against "
                      "section 5.1's narration of them", result.stdout)

    def test_a_drifted_group_count_fails(self):
        """The 867 -> 2667 drift, in the fixture's own arithmetic."""
        self.write_curves(groups=8, group_terms=[(6, "curves"), (2, "corners")])
        self.assertFails("narration of the number of groups",
                         "section 5.1 says `8` groups examined",
                         "this run counted 7",
                         "the tree moved and the sentence did not")

    def test_a_drifted_adjacent_pair_count_fails(self):
        self.write_curves(pairs=4, pair_terms=[(4, "pairs"), (1, "corner")])
        self.assertFails("narration of the number of adjacent-axis pairs",
                         "this run counted 3")

    def test_a_drifted_signed_value_count_fails(self):
        self.write_bound(values=5)
        self.assertFails("signed values covered by a magnitude bound",
                         "this run counted 4")

    def test_a_drifted_far_side_of_zero_count_fails(self):
        """The half of that narration a `max()` in disguise would get wrong."""
        self.write_bound(opposite=0)
        self.assertFails("of them on the far side of zero",
                         "this run counted 2")

    # -- a narration that is not there ---------------------------------------

    def test_no_narration_at_all_fails(self):
        """The doctrine: deleting the sentence must not silence the check.

        Section 5.1's tables are all present and correct here, and every value
        in them re-derives -- the ONLY thing wrong with this document is that
        it no longer says what the check counted.
        """
        self.write_curves(narrated="")
        result = self.assertFails(
            "section 5.1 does not state it",
            "a MISSING sentence fails here rather than passing quietly",
        )
        self.assertEqual(
            3, result.stderr.count("section 5.1 does not state it"),
            msg=result.stderr,
        )

    def test_a_narration_reworded_past_its_anchor_fails(self):
        """Rewording is deletion as far as an anchor is concerned.

        The number is still there and still right; what is gone is the phrase
        that ties it to the count it claims to be -- and a number a check can
        no longer find is a number nothing keeps honest.
        """
        self.write_curves(narrated=self.curve_narration().replace(
            "number of groups it examined", "number of groups it looked at"))
        self.assertFails("narration of the number of groups",
                         "section 5.1 does not state it")

    def test_a_missing_magnitude_bound_narration_fails(self):
        self.write_bound()
        text = (Path(self.tree.root) / PROPOSAL).read_text(encoding="utf-8")
        self.tree.write(text.replace("far side of zero from the binding end",
                                     "far side of zero from the bound"))
        self.assertFails("how many signed values the magnitude bounds covered",
                         "section 5.1 does not state it")

    def test_a_narration_stated_twice_fails(self):
        """Two statements of one count is a document that can disagree."""
        self.write_curves(
            narrated=self.curve_narration() + self.curve_narration())
        self.assertFails("section 5.1 states it 2 times",
                         "grading whichever matched first would hide exactly "
                         "that")

    # -- the breakdown inside the parenthetical ------------------------------

    def test_a_breakdown_that_does_not_come_to_its_total_fails(self):
        """The 300 -> 2100 drift: the total is right, an ADDEND is not.

        This is the case grading the total alone would have missed, and it is
        the case that actually happened.
        """
        self.write_curves(group_terms=[(5, "curves"), (3, "corners")])
        self.assertFails("the breakdown does not come to the total it "
                         "explains -- 5 + 3 = 8, and the parenthetical states "
                         "`7`")

    def test_a_breakdown_of_one_operand_is_not_a_breakdown(self):
        """Restating the total once explains nothing, and would be the way out.

        Without this the addend rule is opt-out: an editor faced with a failing
        sum could delete the addends instead of fixing them and be green again.
        """
        self.write_curves(group_terms=[(7, "groups")])
        self.assertFails("states the total and does not break it down",
                         "Write at least two operands")

    def test_a_product_breakdown_is_multiplied_and_not_summed(self):
        """`×` and `+` are different arithmetic, and the check must know it.

        The pair breakdown is `3` pairs × `1` corner: 3 as a product and 4 as a
        sum, so a check that added here could not pass this document.
        """
        self.write_curves()
        self.assertPasses()

    def test_a_product_breakdown_that_does_not_multiply_out_fails(self):
        """The mirror: `1` × `2` is 2, and only summing them would give 3."""
        self.write_curves(pair_terms=[(1, "pair"), (2, "corners")])
        self.assertFails("the breakdown does not come to the total it "
                         "explains -- 1 × 2 = 2, and the parenthetical states "
                         "`3`")

    def test_prose_numbers_after_the_arithmetic_are_not_operands(self):
        """The real document's parenthetical carries one, and it must pass.

        `... the 2100 Monte Carlo samples of the next paragraph, which are 100
        samples at each of that campaign's 21 corners` -- the `100` is prose,
        not a fourth addend, and the operand run ends at the first quoted
        number the operator does not join.
        """
        self.write_curves(narrated=self.curve_narration().replace(
            "`2` corners)",
            "`2` corners, which are `100` points at each of 21 corners)"))
        self.assertPasses()


class TestUngradedFigureDisclosure(_TreeTest):
    """Rule 6: the per-figure disclosure is an artefact, not prose.

    It was prose until 2026-09-26, and it had already gone wrong -- it named
    four ungraded figures and silently missed a fifth.
    """

    def test_a_missing_disclosure_table_fails(self):
        text = proposal()
        text = text[: text.index(UNGRADED_HEADER)] + "\n## 6. Next section\n"
        self.tree.write(text)
        self.assertFails("no non-empty section 5.1 ungraded-figure table")

    def test_an_empty_disclosure_table_fails(self):
        self.tree.write(proposal(ungraded=[]))
        self.assertFails("no non-empty section 5.1 ungraded-figure table")

    def test_a_figure_no_longer_in_its_row_fails(self):
        """The rule with teeth: section 5 edited, the disclosure not."""
        self.tree.write(proposal(ungraded=[
            ("Phase margin", "2.4 deg of margin", DEFAULT_UNGRADED[0][2]),
        ]))
        self.assertFails("does not appear in the section 5 row it is declared "
                         "against", "gone stale")

    def test_a_figure_that_is_also_graded_fails(self):
        self.tree.write(proposal(ungraded=[
            ("Phase margin", "47.4", DEFAULT_UNGRADED[0][2]),
        ]))
        self.assertFails("cannot be both re-derived and declared "
                         "un-re-derived")

    def test_a_disclosure_against_a_fully_excluded_row_fails(self):
        self.tree.write(proposal(ungraded=[
            ("Standby current", "n/a -- no standby state exists",
             DEFAULT_UNGRADED[0][2]),
        ]))
        self.assertFails("already accounted for by the exclusion table")

    def test_a_disclosure_naming_no_section_5_row_fails(self):
        self.tree.write(proposal(ungraded=[
            ("Ghost row", "1.9 deg of margin", DEFAULT_UNGRADED[0][2]),
        ]))
        self.assertFails("names a section 5 row that does not exist")

    def test_a_disclosure_without_a_reason_fails(self):
        self.tree.write(proposal(ungraded=[
            ("Phase margin", "1.9 deg of margin", "no CSV"),
        ]))
        self.assertFails("gives no real reason")


class TestIcpTrimRulePredicate(_TreeTest):
    def test_the_rule_is_read_from_the_spec_not_the_check(self):
        """Move the ratified pairing and the graded figure must move with it.

        The spec fixture requires trim 4 at 1 MHz, which selects pm 47.41.
        Requiring trim 1 instead selects 25.46 -- so the same document, the
        same CSV and the same reduction now fail. This is the property that
        makes the predicate a reading of spec/pll.md rather than a constant.
        """
        self.assertPasses()
        self.tree.write_spec(SPEC_TEXT.replace("| 1 MHz | **4** |",
                                               "| 1 MHz | **1** |"))
        self.assertFails("gives 25.46")

    def test_a_missing_rule_table_fails_rather_than_matching_everything(self):
        self.tree.write_spec("# spec\n\nNo rule table here.\n")
        self.assertFails("no Icp trim-code rule table could be read")


class TestSelfDefence(_TreeTest):
    """A parser that gave up must not be reported as a clean document."""

    def test_a_missing_proposal_fails(self):
        (Path(self.tree.root) / PROPOSAL).unlink()
        self.assertFails("does not exist")

    def test_a_missing_5_1_section_fails(self):
        self.tree.write(proposal(include_5_1=False))
        self.assertFails("no non-empty section 5.1 value-provenance table")

    def test_a_missing_exclusion_table_fails(self):
        text = proposal()
        text = text[: text.index(EXCLUSION_HEADER)] + "\n## 6. Next section\n"
        self.tree.write(text)
        self.assertFails("no section 5.1 exclusion table")

    def test_an_unparsable_reduction_fails(self):
        entries = list(DEFAULT_PROVENANCE)
        entries[0] = ("Output band", "`12 MHz`", RECORD, "vco_tuning.csv",
                      "median(fosc_hz)", "1e-6")
        self.tree.write(proposal(provenance=entries))
        self.assertFails("cannot parse reduction")

    def test_an_unknown_column_fails(self):
        entries = list(DEFAULT_PROVENANCE)
        entries[0] = ("Output band", "`12 MHz`", RECORD, "vco_tuning.csv",
                      "min(not_a_column)", "1e-6")
        self.tree.write(proposal(provenance=entries))
        self.assertFails("names column `not_a_column`",
                         "vco_tuning.csv does not have",
                         "Its columns are: bundle, temp_c, vdd_v, band, "
                         "fosc_hz, isupply_a")

    def test_a_where_clause_selecting_nothing_fails(self):
        entries = list(DEFAULT_PROVENANCE)
        entries[0] = ("Output band", "`12 MHz`", RECORD, "vco_tuning.csv",
                      "min(fosc_hz where bundle == nonesuch)", "1e-6")
        self.tree.write(proposal(provenance=entries))
        self.assertFails("selected no")

    def test_a_count_with_a_scale_fails(self):
        entries = list(DEFAULT_PROVENANCE)
        entries[3] = ("Phase margin", "`3`", RECORD, "loop_margins.csv",
                      "count(rows where pass_pm == 1)", "1e-6")
        self.tree.write(proposal(provenance=entries))
        self.assertFails("count reduction must carry scale 1")


class TestColumnExistence(_TreeTest):
    """Every column a reduction names must exist in its evidence (issue #579).

    This is the one validation rule whose absence was INVISIBLE rather than
    loud, because the natural behaviour of a filter over a column that does not
    exist is to match no rows -- and a count of no rows is `0`, which is a
    legitimate and load-bearing value here: `0 of 45 corners` and `0 ratio
    errors of 235 chain points` are both graded figures on the real tree. A
    mistyped `Status` in `count(rows where Status == PASS)` returned 0, equalled
    the quoted 0, and printed OK: a green check asserting a number it had never
    computed.

    Six of the nine cases below printed `OK` before this check existed, and each
    of those says so in its docstring -- because "it fails now" is only half the
    claim, and the half that matters is what it used to do instead. The other
    three already failed, but for the wrong reason ("selected no rows", which
    reads as a too-narrow filter rather than a column that is not there, and the
    two have opposite fixes).
    """

    def _grade(self, quoted, reduction, evidence="vco_tuning.csv", scale="1"):
        """One extra graded entry on the Output band row, and the row to match.

        The figure is appended to the section 5 row verbatim so that rule 3 is
        satisfied and the failure under test is the only one reported.
        """
        rows = list(SPEC_ROWS)
        rows[0] = (
            "Output band",
            "Floor 12 MHz; ceiling 20 MHz; the floor is 40 %% short of the "
            "ceiling; %s" % quoted,
            "**MET**",
            f"`sim/{CAMPAIGN}/records/{RECORD}.md`",
        )
        entries = list(DEFAULT_PROVENANCE) + [
            ("Output band", "`%s`" % quoted, RECORD, evidence, reduction, scale),
        ]
        self.tree.write(proposal(spec_rows=tuple(rows), provenance=entries))

    def test_a_zero_count_over_a_mistyped_where_column_fails(self):
        """THE dangerous case: a filtered count whose honest answer is zero.

        Spelled right, `where bundle == nonesuch` selects nothing and 0 is the
        true count -- asserted first, so this test cannot pass merely because
        the entry is broken some other way. Mistyped, the filter selects nothing
        FOR A DIFFERENT REASON, and before this check the two were
        indistinguishable: both printed OK against the quoted 0.
        """
        self._grade("0 corners out of band",
                    "count(rows where bundle == nonesuch)")
        self.assertPasses()
        self._grade("0 corners out of band",
                    "count(rows where bundel == nonesuch)")
        self.assertFails(
            "where-clause names column `bundel`",
            "sim/%s/corners/%s/vco_tuning.csv does not have"
            % (CAMPAIGN, RECORD),
            "Its columns are: bundle, temp_c, vdd_v, band, fosc_hz, isupply_a",
            "never a passing zero",
        )

    def test_a_mistyped_where_column_under_not_equals_fails(self):
        """`!=` fails the other way: a total silently becomes a zero.

        `count(rows where band != 99)` is the whole table (6 rows). Mistype the
        column and the same reduction returned 0 -- so a mistyped column could
        turn a count of everything into a count of nothing, which is a much
        easier number to quote by accident.
        """
        self._grade("6 corners measured", "count(rows where band != 99)")
        self.assertPasses()
        self._grade("6 corners measured", "count(rows where bnad != 99)")
        self.assertFails("where-clause names column `bnad`",
                         "vco_tuning.csv does not have")

    def test_a_mistyped_group_key_fails_rather_than_pooling(self):
        """Before this check, a mistyped `by` key pooled every row silently.

        `max(min(fosc_hz) by bundel)` puts all six rows in one group keyed on
        the empty string, so the guaranteed floor collapses into the flat
        minimum: it returned 5 MHz, and a document quoting 5 MHz would have been
        graded green against a reduction that had stopped grouping at all.
        """
        self._grade("5 MHz floor", "max(min(fosc_hz) by bundel)", scale="1e-6")
        self.assertFails("groups by column `bundel`",
                         "vco_tuning.csv does not have",
                         "Its columns are: bundle, temp_c, vdd_v, band, "
                         "fosc_hz, isupply_a")

    def test_a_mistyped_distinct_key_fails_rather_than_counting_one(self):
        """`count(distinct bundel)` counted 1 -- one empty-string key.

        Any document quoting `1` for a distinct count would have passed against
        evidence the reduction never actually read.
        """
        self._grade("1 distinct bundle", "count(distinct bundel)")
        self.assertFails("counts distinct values of column `bundel`",
                         "vco_tuning.csv does not have")

    def test_a_mistyped_aggregated_column_inside_a_group_fails(self):
        """The inner aggregate's column, which only the flat form checked.

        `max(min(fosc_hzz) by ...)` used to fail with "selected no rows" -- a
        failure, but one that reads as "the where-clause was too narrow" rather
        than "that column does not exist", and the two have opposite fixes.
        """
        self._grade("12 MHz guaranteed",
                    "max(min(fosc_hzz) by bundle+temp_c+vdd_v)", scale="1e-6")
        self.assertFails("names column `fosc_hzz`",
                         "vco_tuning.csv does not have")

    def test_a_mistyped_sequence_axis_column_fails(self):
        """The ordering column of a group-sequence derivation.

        This position was already covered, and is asserted here so that routing
        it through the shared check did not lose it -- what it gains is the
        evidence source in the message.
        """
        self._grade(
            "0 non-monotonic curves of 5",
            "count(non-monotonic(fosc_hz by vctrl_vv) "
            "by bundle+temp_c+vdd_v+band)",
            evidence="kvco_by_point.csv",
        )
        self.assertFails("names column `vctrl_vv`",
                         "kvco_by_point.csv does not have")

    def test_the_icp_trim_rule_predicate_needs_its_implicit_columns(self):
        """The two column names no reduction spells out.

        `on-icp-trim-rule` reads `f_ref_hz` and `trim_units` itself, so a
        reduction carrying it over evidence that has neither matched no rows at
        all -- and `count(rows where on-icp-trim-rule)` therefore returned a
        clean, passing 0 over a CSV with nothing to do with the trim rule.
        """
        self._grade("0 contracted corners",
                    "count(rows where on-icp-trim-rule)")
        self.assertFails(
            "`on-icp-trim-rule` predicate reads column `f_ref_hz`",
            "vco_tuning.csv does not have",
        )

    def test_the_icp_trim_rule_predicate_needs_both_of_them(self):
        """Half the pairing is not the pairing: `trim_units` is required too."""
        self.tree.write_evidence(
            "half_rule.csv", "f_ref_hz,pm_min_deg\n1e6,47.41\n2e6,60.40\n")
        self._grade("0 contracted corners",
                    "count(rows where on-icp-trim-rule)",
                    evidence="half_rule.csv")
        self.assertFails(
            "`on-icp-trim-rule` predicate reads column `trim_units`",
            "half_rule.csv does not have",
            "Its columns are: f_ref_hz, pm_min_deg",
        )

    def test_a_column_only_some_of_the_records_have_is_refused(self):
        """A multi-record entry may only name columns ALL of its records have.

        Section 5.1's closed-loop period-jitter figures reduce six records of
        one filename at once. If one of them renamed the column, a reduction
        naming it would read a SUBSET of the evidence -- the rows that still
        have it -- and quietly grade a worst case over part of the grid. So the
        usable columns are the ones every row carries, and the failure lists
        exactly those.
        """
        self.tree.write_other_evidence(
            "vco_tuning.csv", TUNING_CSV.replace("fosc_hz", "f_osc_hz"))
        rows = list(SPEC_ROWS)
        rows[0] = (
            "Output band",
            "Floor 12 MHz; ceiling 20 MHz",
            "**MET**",
            f"`sim/{CAMPAIGN}/records/{RECORD}.md`, "
            f"`sim/{CAMPAIGN}/records/{OTHER}.md`",
        )
        entries = list(DEFAULT_PROVENANCE)
        entries[0] = ("Output band", "`12 MHz`", f"{RECORD}`, `{OTHER}",
                      "vco_tuning.csv",
                      "max(min(fosc_hz) by bundle+temp_c+vdd_v)", "1e-6")
        self.tree.write(proposal(spec_rows=tuple(rows), provenance=entries))
        self.assertFails(
            "names column `fosc_hz`",
            "sim/%s/corners/%s/vco_tuning.csv; "
            "sim/%s/corners/%s/vco_tuning.csv does not have"
            % (CAMPAIGN, RECORD, CAMPAIGN, OTHER),
            "Its columns are: bundle, temp_c, vdd_v, band, isupply_a",
        )


class TestInRecordTableEvidence(_TreeTest):
    """Rule 1's second evidence form: the table committed INSIDE a record.

    Three rows of section 5 were ungraded until 2026-09-26 for the reason "no
    reduced CSV was committed, so the count cannot be re-derived" -- and all
    three records had committed their full per-point table all along, in their
    own Markdown. "No CSV" is not "no evidence". These tests cover the form
    that closed that, and above all the correspondence rule that stops a
    markdown table from being trusted the way a CSV can be: a CSV cannot be
    abbreviated without being wrong, a markdown table can.
    """

    #: Four points: two at 200 MHz with N in {4, 5}, one 10 MHz point at N = 9,
    #: and a second corner at N = 5. So `count(distinct n_target)` is 3 over the
    #: whole table and 2 once the `~= f200` filter selects the 200 MHz points --
    #: the filter is load-bearing, which is what makes it worth testing.
    POINT_TABLE = """\
  | corner-id | n_target | ratio_pass | DN guard |
  |---|---|---|---|
  | `ss_125c_2.97v_f200n04` | 4 | 1 | PASS |
  | `ss_125c_2.97v_f200n05` | 5 | 1 | PASS |
  | `ss_125c_2.97v_f010n09` | 9 | 1 | ERROR |
  | `ff_-40c_3.63v_f200n05` | 5 | 1 | PASS |
"""

    #: The same four runs as a record that does NOT write a point-id column:
    #: the corner is spread over three columns, as sim/output-range and
    #: sim/lock-time write it. Only the row-count rule is available here.
    CORNER_TABLE = """\
  | Corner | Temp | VDD | Status |
  |---|---|---|---|
  | `ss` | 125C | 2.97V | FAIL |
  | `ss` | 125C | 2.97V | FAIL |
  | `ss` | 125C | 2.97V | FAIL |
  | `ff` | -40C | 3.63V | FAIL |
"""

    POINT = "20260901-010203-abcdef0"
    LOGS = (
        "ss_125c_2.97v_f200n04",
        "ss_125c_2.97v_f200n05",
        "ss_125c_2.97v_f010n09",
        "ff_-40c_3.63v_f200n05",
    )

    MEASURED = (
        "4 chain points, 0 ratio errors, 2 distinct N at 200 MHz, "
        "3 guard passes"
    )

    def setUp(self) -> None:
        super().setUp()
        self.tree.write_record(self.POINT, "# record\n\n" + self.POINT_TABLE)
        self.tree.write_logs(self.POINT, self.LOGS)
        self.write()

    def entries(self, **overrides):
        entries = {
            "points": ("`4 chain points`", "count(rows)"),
            "errors": ("`0 ratio errors`", "count(rows where ratio_pass != 1)"),
            "ratios": ("`2 distinct N`",
                       "count(distinct n_target where corner-id ~= f200)"),
            "guard": ("`3 guard passes`", "count(rows where DN guard == PASS)"),
        }
        entries.update(overrides)
        evidence = overrides.pop("evidence", f"{self.POINT}.md § corner-id")
        return list(DEFAULT_PROVENANCE) + [
            ("Multiplication ratio", quoted, self.POINT, evidence,
             reduction, "1")
            for quoted, reduction in entries.values()
        ]

    def write(self, provenance=None, measured=None) -> None:
        row = ("Multiplication ratio", measured or self.MEASURED, "**MET**",
               f"`sim/{CAMPAIGN}/records/{self.POINT}.md`")
        spec_rows = SPEC_ROWS[:2] + (row,) + SPEC_ROWS[2:]
        self.tree.write(proposal(
            spec_rows=spec_rows,
            provenance=self.entries() if provenance is None else provenance,
        ))

    def test_a_table_committed_inside_a_record_is_gradeable(self):
        result = self.assertPasses()
        self.assertIn("8 quoted values re-derived", result.stdout)
        self.assertIn("4 checked row-for-row against the committed logs by "
                      "point id", result.stdout)

    def test_the_substring_filter_is_load_bearing(self):
        """Drop ` where corner-id ~= f200` and the answer changes.

        The fixture's 10 MHz point runs an N the 200 MHz sweep does not, so an
        implementation that ignored the filter would count 3 where the document
        says 2. That is exactly the accident the real campaign's figure would
        have been graded by: its own 10 MHz points reuse N in {4, 64}, so the
        unfiltered count is right today and wrong the first time one does not.
        """
        self.write(provenance=self.entries(
            ratios=("`2 distinct N`", "count(distinct n_target)")))
        self.assertFails("counts 3")

    def test_a_column_name_with_a_space_is_usable(self):
        """`DN guard` is how a record heads that column, so it has to work."""
        self.assertPasses()
        self.write(provenance=self.entries(
            guard=("`3 guard passes`", "count(rows where DN guard != PASS)")))
        self.assertFails("counts 1")

    def test_a_truncated_table_fails(self):
        """The rule with teeth: an elided table must not read as an answer."""
        trimmed = "\n".join(self.POINT_TABLE.strip().split("\n")[:-1]) + "\n"
        self.tree.write_record(self.POINT, "# record\n\n" + trimmed)
        self.assertFails("3 row(s) against the 4 per-corner log(s)",
                         "must not read as a smaller, passing answer")

    def test_a_duplicated_row_at_the_right_count_fails(self):
        """The count rule alone would pass this; the point-id rule must not."""
        doubled = self.POINT_TABLE.replace(
            "| `ss_125c_2.97v_f010n09` | 9 |",
            "| `ss_125c_2.97v_f200n04` | 9 |",
        )
        self.tree.write_record(self.POINT, "# record\n\n" + doubled)
        self.assertFails("not by identity", "duplicated row id")

    def test_a_table_with_no_point_id_column_uses_the_count_rule_and_says_so(self):
        """The weaker rule is applied where it is all the evidence supports.

        A record that heads its first column `Corner` cannot be checked row for
        row, so it is checked by count -- and the OK line has to report which
        rule each table got, because a weaker check applied silently is how a
        reader ends up trusting the stronger one.
        """
        self.tree.write_record(self.POINT, "# record\n\n" + self.CORNER_TABLE)
        self.write(
            provenance=list(DEFAULT_PROVENANCE) + [(
                "Multiplication ratio", "`4 chain points`", self.POINT,
                f"{self.POINT}.md § Corner", "count(rows)", "1",
            )],
            measured="4 chain points",
        )
        result = self.assertPasses()
        self.assertIn("1 in-record table(s) read, 0 checked row-for-row "
                      "against the committed logs by point id and 1 by row "
                      "count alone", result.stdout)

    def test_an_entry_may_not_read_another_records_markdown(self):
        self.write(provenance=list(DEFAULT_PROVENANCE) + [(
            "Multiplication ratio", "`4 chain points`", self.POINT,
            f"{OTHER}.md § corner-id", "count(rows)", "1",
        )])
        self.assertFails("may only read the record it declares")

    def test_a_table_name_that_matches_nothing_fails(self):
        self.write(provenance=list(DEFAULT_PROVENANCE) + [(
            "Multiplication ratio", "`4 chain points`", self.POINT,
            f"{self.POINT}.md § not_a_column", "count(rows)", "1",
        )])
        self.assertFails("has no table whose first column is `not_a_column`")

    def test_an_ambiguous_table_name_fails(self):
        self.tree.write_record(
            self.POINT, "# record\n\n" + self.POINT_TABLE + "\n"
            + self.POINT_TABLE)
        self.assertFails("has 2 tables whose first column is `corner-id`",
                         "name one table")

    def test_a_record_committing_no_logs_fails(self):
        self.tree.write_logs(self.POINT, ())
        self.assertFails("commits no per-corner logs",
                         "table nothing corroborates is prose")


class TestMethodDirectoryEvidence(_TreeTest):
    """Rule 1's third evidence form: a method directory of per-point JSON.

    The random/noise-driven period-jitter row was ungraded until 2026-09-27 for
    the reason "an upper bound from a method directory, not a record ... and
    this check resolves record ids" -- which is a fact about the check, stated
    as a property of the evidence, in the same shape as the three "no CSV was
    committed" reasons that were false. `sim/period-jitter/random-bound` commits
    45 per-point reductions beside the 45 logs that produced them.

    The rule these tests exist for is the correspondence one. A directory of
    per-point files can be trimmed as quietly as a markdown table can be
    elided, and more dangerously: `max()` over 44 of 45 points still bounds
    something, and `count(rows)` over them is 44, which reads like an answer.
    """

    METHOD = "period-jitter/random-bound"
    #: Three points whose numbers are all different, so a reduction that read
    #: one file, or the wrong file, cannot produce the right answer by accident:
    #: the worst bound is 0.338 %, the best 0.255 %, and the mean neither.
    POINTS = {
        "typical_27c_3.30v": 0.2549,
        "ss_-40c_2.97v": 0.3012,
        "sf_-40c_2.97v": 0.3381,
    }
    MEASURED = (
        "Bounded, not estimated -- <= 0.338 % RMS at all 3 of the mandated PVT "
        "points, one-sided 95 % confidence"
    )
    RESULTS = "results/transient_*.json against logs/grid_*.txt"

    def method_root(self):
        return self.tree.root / "sim" / self.METHOD

    def write_points(self, points=None, confidence=0.95, declared=None):
        """One per-point JSON per point, plus the log that produced each.

        `declared` overrides what a file says its own `point` is, which is the
        mutation the filename-agreement rule exists for.
        """
        points = self.POINTS if points is None else points
        results = self.method_root() / "results"
        logs = self.method_root() / "logs"
        for directory in (results, logs):
            if directory.is_dir():
                shutil.rmtree(directory)
            directory.mkdir(parents=True)
        for point, bound in points.items():
            (results / f"transient_{point}.json").write_text(json.dumps({
                "point": declared or point,
                "confidence": confidence,
                "bound": {"total_pct": bound, "bias_generator_pct": bound / 2},
                "operating_point": {"temp_c": -40.0, "band": [0, 1, 2]},
                "copies": [{"copy": 0, "periods_s": [1e-9, 2e-9]}],
            }))
            (logs / f"grid_{point}.txt").write_text("ngspice log\n")

    def entries(self, extra=None, evidence=None, record=None):
        defaults = [
            ("`0.338 %`", "max(bound.total_pct)", "1"),
            ("`3 of the mandated PVT points`", "count(rows)", "1"),
            ("`95 %`", "min(confidence)", "100"),
        ]
        return list(DEFAULT_PROVENANCE) + [
            ("Period jitter, random", quoted,
             record or f"sim/{self.METHOD}",
             evidence or self.RESULTS, reduction, scale)
            for quoted, reduction, scale in (extra or defaults)
        ]

    def write(self, provenance=None, measured=None, source=None):
        row = ("Period jitter, random", measured or self.MEASURED, "**MET**",
               source if source is not None
               else f"`sim/{self.METHOD}/results/transient_*.json`")
        spec_rows = SPEC_ROWS[:2] + (row,) + SPEC_ROWS[2:]
        self.tree.write(proposal(
            spec_rows=spec_rows,
            provenance=self.entries() if provenance is None else provenance,
        ))

    def setUp(self) -> None:
        super().setUp()
        self.write_points()
        self.write()

    def test_a_method_directorys_per_point_json_is_gradeable(self):
        result = self.assertPasses()
        self.assertIn("7 quoted values re-derived", result.stdout)
        self.assertIn("3 method-directory point set(s) read, 9 per-point JSON "
                      "document(s), every one matched to a committed log by "
                      "point id", result.stdout)

    def test_a_nested_key_is_a_dotted_column(self):
        """`bound.total_pct` must reduce the nested value, not nothing.

        A reduction over a column the evidence does not have selects no rows,
        and the check's own column-existence rule turns that into an error
        rather than a passing zero -- so this asserts the flattening reached the
        nested key by reducing a DIFFERENT nested key and getting its answer.
        """
        self.write(provenance=self.entries(extra=[
            ("`0.338 %`", "max(bound.bias_generator_pct)", "1"),
        ]))
        self.assertFails("gives 0.16905")

    def test_a_list_is_not_a_column(self):
        """`copies` and `operating_point.band` are lists, so neither is a cell.

        Taking a list's length, or its first element, would answer a question
        the document did not ask -- and would do it silently. The columns that
        DO exist are printed beside the refusal, which is the diagnosis a reader
        needs.
        """
        self.write(provenance=self.entries(extra=[
            ("`0.338 %`", "max(copies)", "1"),
        ]))
        self.assertFails("names column `copies`", "bound.total_pct")

    def test_a_trimmed_result_set_fails(self):
        """The rule with teeth, in this form's dialect.

        Drop one point's result and leave its log: `max()` over the remaining
        two still bounds something and `count(rows)` is 2. Both would read like
        answers, so the set comparison must refuse before either is computed.
        """
        (self.method_root() / "results"
         / "transient_sf_-40c_2.97v.json").unlink()
        self.assertFails("the point sets differ",
                         "1 log(s) with no result (sf_-40c_2.97v)",
                         "must not read as a smaller, passing answer")

    def test_a_result_with_no_log_fails(self):
        """The other direction: a reduction nothing corroborates."""
        (self.method_root() / "logs" / "grid_sf_-40c_2.97v.txt").unlink()
        self.assertFails("the point sets differ",
                         "1 result(s) with no log (sf_-40c_2.97v)")

    def test_a_file_copied_to_another_points_name_fails(self):
        """Set identity alone would pass this; the filename rule must not.

        A file copied to a new name is counted once, matched to a log, and then
        contributes another point's numbers under this point's id -- which is
        how a bound over 45 points becomes 44 points and a duplicate without
        any count changing.
        """
        self.write_points(declared="typical_27c_3.30v")
        self.assertFails("declares point `typical_27c_3.30v`, not the",
                         "passes the set comparison")

    def test_a_directory_with_no_logs_at_all_fails(self):
        shutil.rmtree(self.method_root() / "logs")
        self.assertFails("is not a directory on the tree")

    def test_a_single_point_glob_is_refused_rather_than_reduced(self):
        """One member is a single file wearing a glob's clothes.

        Every aggregate over it returns that point's own number while the
        entry's shape says "over the grid". This is what keeps the real tree's
        one-point `validate` stage out of the graded table.
        """
        self.write_points(points={"typical_27c_3.30v": 0.338})
        self.write(provenance=self.entries(extra=[
            ("`0.338 %`", "max(bound.total_pct)", "1"),
        ]))
        self.assertFails("matches 1 point (`typical_27c_3.30v`)",
                         "proves nothing about a grid")

    def test_a_method_directory_that_has_records_is_refused(self):
        """Otherwise the form is a route around the record citation rule.

        If a campaign's evidence is reachable by record id, it must be reduced
        that way -- rules 1 and 2 are what stop section 5.1 reducing evidence
        the row does not point a reader at, and this form has no record id to
        compare against the row's citations.
        """
        (self.method_root() / "records").mkdir()
        self.assertFails("commits a records/ directory",
                         "not as a route around rules 1 and 2")

    def test_the_row_must_cite_the_results_path_itself(self):
        """Rule 2 in this dialect: the path, because there is no id.

        Citing the directory is not citing the files: a row that points a reader
        at `sim/period-jitter/random-bound/` leaves them to guess which of its
        five stages' result sets a figure came from.
        """
        self.write(source=f"`sim/{self.METHOD}/`")
        self.assertFails("which that section 5 row does not cite",
                         "the results path itself")

    def test_the_logs_glob_is_named_rather_than_guessed(self):
        """A missing `against <logs glob>` is refused, not defaulted.

        These results are `transient_*` and the logs that produced them are
        `grid_*`, because one grid run per point feeds four stages. A check that
        derived the log glob from the results glob would have compared a set
        against itself and called it corroborated.
        """
        self.write(provenance=self.entries(evidence="results/transient_*.json"))
        self.assertFails("whose evidence spec is",
                         "stated rather than guessed")

    def test_a_logs_glob_that_matches_nothing_fails(self):
        self.write(provenance=self.entries(
            evidence="results/transient_*.json against logs/nope_*.txt"))
        self.assertFails("matches no committed simulation log",
                         "nothing corroborates is prose")

    def test_a_method_directory_that_is_not_on_the_tree_fails(self):
        """With the row citing it, so the citation rule is not what fires.

        The citation rule is checked before the tree is read -- an entry that
        may not read this evidence is refused whether or not the evidence
        exists -- so reaching this branch means citing the absent path too.
        """
        self.write(
            provenance=self.entries(record="sim/period-jitter/absent"),
            source="`sim/period-jitter/absent/results/transient_*.json`",
        )
        self.assertFails("no method directory at sim/period-jitter/absent")

    def test_unreadable_json_fails(self):
        (self.method_root() / "results"
         / "transient_sf_-40c_2.97v.json").write_text("{not json")
        self.assertFails("is not readable JSON")

    def test_a_json_array_is_not_a_point_document(self):
        (self.method_root() / "results"
         / "transient_sf_-40c_2.97v.json").write_text("[1, 2, 3]")
        self.assertFails("is a JSON list, not an object")

    def test_the_derived_figure_table_may_now_read_a_method_directory(self):
        """Rule 7 grew this path for the real tree's `1.48x` on 2026-09-27.

        Until then it was declared in the ungraded-figure table for exactly
        this reason -- "only the first table reads a method directory" -- and
        the declaration named the path itself as what a graded figure would
        need to arrive with. This is that arrival: a rule-7-shaped figure
        (`5.9154x`, a decoy constant over the fixture's `0.3381` max) reduced
        from the same method-directory evidence the first table already reads.
        """
        derived = list(DEFAULT_DERIVED) + [(
            "Period jitter, random", "`5.9154x`", f"sim/{self.METHOD}",
            self.RESULTS,
            "max(bound.total_pct) \\ dr003-vctrl-window-width-v", "2.0 V", "1",
        )]
        self.tree.write(proposal(
            spec_rows=SPEC_ROWS[:2]
            + (("Period jitter, random", self.MEASURED + "; 5.9154x the window",
                "**MET**", f"`sim/{self.METHOD}/results/transient_*.json`"),)
            + SPEC_ROWS[2:],
            provenance=self.entries(),
            derived=derived,
        ))
        result = self.assertPasses()
        self.assertIn("dr003-vctrl-window-width-v = 2", result.stdout)

    def test_the_relative_figure_table_still_may_not_read_a_method_directory(self):
        """Rule 8 states no figure of this shape today, so it stays refused.

        Both operands below are reductions `entries()` already grades in the
        first table for this row -- rule 8b is satisfied -- so the failure
        below is the method-directory refusal specifically, not a symptom of
        an ungraded operand.
        """
        relative = [(
            "Period jitter, random", "`10 %`", f"sim/{self.METHOD}",
            self.RESULTS,
            "max(bound.total_pct) shortfall-from min(confidence)", "100",
        )]
        self.tree.write(proposal(
            spec_rows=SPEC_ROWS[:2]
            + (("Period jitter, random", self.MEASURED + "; 10 %", "**MET**",
                f"`sim/{self.METHOD}/results/transient_*.json`"),)
            + SPEC_ROWS[2:],
            provenance=self.entries(),
            relative=relative,
        ))
        self.assertFails("Only the first section 5.1 table reads a method "
                         "directory")

    def test_a_record_id_and_a_method_directory_are_told_apart(self):
        """The two Record(s) shapes must not be confused for one another.

        A record id in that column still resolves through rules 1 and 2, and a
        cell that is neither says so rather than silently reducing nothing.
        """
        self.write(provenance=self.entries(record="not-a-record-or-a-dir"))
        self.assertFails("names neither a record id nor a method directory")


class TestNamedSinglePointEvidence(_TreeTest):
    """Rule 1's fourth evidence form: a NAMED single point, no glob.

    The third form refuses a glob that matches one point, and is right to: a
    glob promises a set, so one member is a promise unkept. But that refusal's
    own comment in the check said what was owed instead -- "a single-point
    figure is owed a named single-file form, with its own paragraph and its own
    tests" -- and for one day the ungraded-figure table quoted the deferral and
    not the promise, declining `0.910 +/- 0.042` as though a guard of this
    section were a property of DR-032's evidence. It is not: the `validate`
    stage commits results/validate_<point>.json beside the log that produced
    it.

    What these tests exist for is the pair of rules that make the form an
    ANSWER to the one-point refusal rather than a way around it: the reduction
    may name no aggregate (a grid-shaped verb over one row is the overclaim the
    refusal objects to), and the document's own `point` must be the tail of
    both filenames (with no glob there is no captured id, so the document's
    claim about itself is the only thing that can pair the two files).
    """

    METHOD = "period-jitter/random-bound"
    POINT = "typical_27c_3.30v"
    RESULTS = (
        f"results/validate_{POINT}.json against logs/validate_{POINT}.txt"
    )
    MEASURED = (
        "Validated at the reference point: a transient-over-model ratio of "
        "0.910, standard error 0.042"
    )

    def method_root(self):
        return self.tree.root / "sim" / self.METHOD

    def write_point(self, declared=None, ratio=0.9098832, se=0.0418807,
                    results_name=None, log_name=None, drop_log=False):
        results = self.method_root() / "results"
        logs = self.method_root() / "logs"
        for directory in (results, logs):
            if directory.is_dir():
                shutil.rmtree(directory)
            directory.mkdir(parents=True)
        doc = {
            "bias_lti_vs_transient": {"ratio": ratio, "se": se},
            "copies": [{"copy": 0}],
            "point": self.POINT if declared is None else declared,
        }
        (results / (results_name or f"validate_{self.POINT}.json")).write_text(
            json.dumps(doc)
        )
        if not drop_log:
            (logs / (log_name or f"validate_{self.POINT}.txt")).write_text(
                "ngspice log\n"
            )

    def entries(self, extra=None, evidence=None, record=None):
        defaults = [
            ("`0.910`", "bias_lti_vs_transient.ratio", "1"),
            ("`0.042`", "bias_lti_vs_transient.se", "1"),
        ]
        return list(DEFAULT_PROVENANCE) + [
            ("Period jitter, random", quoted,
             record or f"sim/{self.METHOD}",
             evidence or self.RESULTS, reduction, scale)
            for quoted, reduction, scale in (extra or defaults)
        ]

    def write(self, provenance=None, measured=None, source=None, **kwargs):
        row = ("Period jitter, random", measured or self.MEASURED, "**MET**",
               source if source is not None
               else f"`sim/{self.METHOD}/results/validate_{self.POINT}.json`")
        spec_rows = SPEC_ROWS[:2] + (row,) + SPEC_ROWS[2:]
        self.tree.write(proposal(
            spec_rows=spec_rows,
            provenance=self.entries() if provenance is None else provenance,
            **kwargs,
        ))

    def setUp(self) -> None:
        super().setUp()
        self.write_point()
        self.write()

    def test_a_named_single_point_document_is_gradeable(self):
        """Two figures, and the OK line must say they came out of ONE file.

        A form that proves nothing about a set has to say how many figures
        were graded without one, or "graded" in this section reads as "graded
        over the grid" -- and it must distinguish two figures from one
        document (this case: a ratio and its standard error) from two figures
        from two, which is a different amount of evidence.
        """
        result = self.assertPasses()
        self.assertIn("6 quoted values re-derived", result.stdout)
        self.assertIn("2 figure(s) graded from 1 named single-point "
                      "document(s) with no aggregate over them", result.stdout)

    def test_the_value_is_graded_at_the_precision_written(self):
        """The form is not a way of quoting a number nothing checks."""
        self.write_point(ratio=0.8)
        self.assertFails("gives 0.8", "does not round to it")

    def test_an_aggregate_over_one_point_is_refused(self):
        """The rule that makes this an answer to the glob refusal.

        `max()` over one row returns that row's number under a verb that says
        "over the grid". Permitting it here would have defeated the third
        form's one-point refusal rather than answering it -- the same sentence,
        one spelling of the path later.
        """
        self.write(provenance=self.entries(extra=[
            ("`0.910`", "max(bias_lti_vs_transient.ratio)", "1"),
        ]))
        self.assertFails("names an aggregate over a single named point",
                         "grid-shaped verb", "Name the column itself")

    def test_a_count_over_one_point_is_refused_with_the_rest(self):
        """`count(rows)` here is 1 for every document ever written."""
        self.write(provenance=self.entries(extra=[
            ("`1`", "count(rows)", "1"),
        ]))
        self.assertFails("names an aggregate over a single named point")

    def test_a_where_clause_is_refused_too(self):
        """Filtering one row is selecting it or discarding it, not reducing."""
        self.write(provenance=self.entries(extra=[
            ("`0.910`", "bias_lti_vs_transient.ratio where point == x", "1"),
        ]))
        self.assertFails("names an aggregate over a single named point")

    def test_a_column_the_document_does_not_have_fails(self):
        self.write(provenance=self.entries(extra=[
            ("`0.910`", "bias_lti_vs_transient.rato", "1"),
        ]))
        self.assertFails("names column `bias_lti_vs_transient.rato`",
                         "bias_lti_vs_transient.ratio")

    def test_a_list_is_not_a_column_here_either(self):
        self.write(provenance=self.entries(extra=[
            ("`0.910`", "copies", "1"),
        ]))
        self.assertFails("names column `copies`")

    def test_a_non_numeric_cell_is_refused(self):
        self.write(provenance=self.entries(extra=[
            ("`0.910`", "point", "1"),
        ]))
        self.assertFails("is not a number")

    def test_a_document_that_declares_another_point_fails(self):
        """The filename-agreement rule, which here also does the pairing.

        A file copied to another point's name is the same defect the third
        form catches by comparing the glob's captured id; with no glob, the
        document's own claim is what the two filenames are checked against.
        """
        self.write_point(declared="ss_-40c_2.97v")
        self.assertFails("declares point `ss_-40c_2.97v`",
                         "not the tail of the results file's own name")

    def test_a_log_of_another_point_fails(self):
        """Named, not guessed -- and named wrongly must not pass.

        The entry states its log rather than deriving it from the results
        name, which is what lets a reduction stage differ from the run that
        produced it. The cost of that freedom is that a mis-stated log would
        otherwise corroborate a different point's simulation, so the log's
        name is checked against the document's declared point too.
        """
        self.write_point(log_name="validate_ss_-40c_2.97v.txt")
        self.write(provenance=self.entries(
            evidence=f"results/validate_{self.POINT}.json against "
                     "logs/validate_ss_-40c_2.97v.txt"))
        self.assertFails("not the tail of the log's own name")

    def test_a_different_stage_prefix_on_the_log_is_allowed(self):
        """The stems need not be equal, only to end in the same point.

        A method directory's reduction stage need not share a name with the
        run that produced it -- `transient_*` is reduced from `grid_*` in the
        third form for exactly that reason -- so requiring equality here would
        have rejected a document that is not wrong.
        """
        self.write_point(log_name=f"grid_{self.POINT}.txt")
        self.write(provenance=self.entries(
            evidence=f"results/validate_{self.POINT}.json against "
                     f"logs/grid_{self.POINT}.txt"))
        self.assertPasses()

    def test_a_document_with_no_point_field_fails(self):
        """Nothing else in this form can pair the two files."""
        self.write_point(declared="")
        self.assertFails("declares no `point`")

    def test_a_missing_log_fails(self):
        self.write_point(drop_log=True)
        self.assertFails("is not a committed file")

    def test_a_missing_results_file_fails(self):
        self.write(provenance=self.entries(
            evidence=f"results/validate_absent.json against "
                     f"logs/validate_{self.POINT}.txt"),
            source="`sim/period-jitter/random-bound/results/"
                   "validate_absent.json`")
        self.assertFails("is not a committed file")

    def test_the_row_must_cite_the_results_path_itself(self):
        """Rule 2's path dialect, unchanged by the new form."""
        self.write(source=f"`sim/{self.METHOD}/`")
        self.assertFails("which that section 5 row does not cite")

    def test_a_method_directory_that_has_records_is_still_refused(self):
        """The shared gate, so the new reader cannot be a route around it."""
        (self.method_root() / "records").mkdir()
        self.assertFails("commits a records/ directory")

    def test_unreadable_json_fails(self):
        (self.method_root() / "results"
         / f"validate_{self.POINT}.json").write_text("{not json")
        self.assertFails("is not readable JSON")

    def test_a_json_array_is_not_a_point_document(self):
        (self.method_root() / "results"
         / f"validate_{self.POINT}.json").write_text("[1, 2, 3]")
        self.assertFails("is a JSON list, not an object")

    def test_the_derived_figure_table_may_not_read_a_named_single_point(self):
        """Rule 7 states no figure of this shape today, so it stays refused.

        Rule 7 gained the GLOB form on 2026-09-27 for a figure that needed it;
        this is the separate flag that keeps that grant from having silently
        handed it the named-point path as well, untested and unused.
        """
        derived = list(DEFAULT_DERIVED) + [(
            "Period jitter, random", "`0.505x`", f"sim/{self.METHOD}",
            self.RESULTS,
            "bias_lti_vs_transient.ratio / dr003-vctrl-window-width-v",
            "1.8 V", "1",
        )]
        self.write(measured=self.MEASURED + "; 0.505x the window",
                   derived=derived)
        self.assertFails("names one point of sim/period-jitter/random-bound",
                         "Only the first section 5.1 table reads a single "
                         "named point")

    def test_the_relative_figure_table_may_not_read_one_either(self):
        relative = [(
            "Period jitter, random", "`95 %`", f"sim/{self.METHOD}",
            self.RESULTS,
            "bias_lti_vs_transient.se shortfall-from "
            "bias_lti_vs_transient.ratio", "100",
        )]
        self.write(measured=self.MEASURED + "; 95 %", relative=relative)
        self.assertFails("Only the first section 5.1 table reads a method "
                         "directory")

    def test_a_glob_in_either_path_is_still_the_third_form(self):
        """The two forms are told apart by the `*`, not by the reader.

        With a glob present this is the third form, whose one-point refusal
        must still fire -- otherwise "name the file" would be advice a writer
        could take by writing a glob that happens to match one file.
        """
        self.write(provenance=self.entries(
            evidence="results/validate_*.json against logs/validate_*.txt"),
            source=f"`sim/{self.METHOD}/results/validate_*.json`")
        self.assertFails("matches 1 point", "proves nothing about a grid")


class TestDerivedAgainstARatifiedLine(_TreeTest):
    """Rule 7: a reduction divided by a constant read out of the documents.

    The figures this grades -- `1.41x` and `47 %` on the real tree -- are a
    measurement over a *spec line*, and sat in the ungraded list until
    2026-09-26 for the reason "arithmetic on the line, not a column of the
    committed evidence". Both ingredients are written down, so the arithmetic
    is checkable; what these tests assert is that it is checked against the
    DOCUMENTS and not against anything written into the script.
    """

    def _derived(self, **kwargs):
        self.tree.write(proposal(**kwargs))

    def test_a_derived_figure_passes_and_is_reported(self):
        result = self.assertPasses()
        self.assertIn("2 further figure(s) derived against 2 ratified", result.stdout)
        self.assertIn("budget2-vctrl-consumption-v = 0.5", result.stdout)
        self.assertIn("dr003-vctrl-window-width-v = 2", result.stdout)

    def test_a_drifted_derived_figure_fails(self):
        rows = list(SPEC_ROWS)
        rows[1] = ("Phase margin", PM_MEASURED.replace("2.00x", "1.90x"),
                   "**MET**", "Same record")
        entries = list(DEFAULT_DERIVED)
        entries[0] = ("Phase margin", "`1.90x`", RECORD, "budget.csv",
                      "max(span_v) / budget2-vctrl-consumption-v", "0.5 V", "1")
        self._derived(spec_rows=tuple(rows), derived=entries)
        self.assertFails("over the ratified 0.5 that is 2", "does not round to it")

    def test_the_constant_is_read_from_the_documents_not_the_check(self):
        """Re-ratify the line and the figure must fail in the same commit.

        The fixture's budget moves 0.5 -> 1.0 V in both of its statements, so
        the documents stay self-consistent and only the ARITHMETIC changes:
        1.00 / 1.0 is 1.00x, not the 2.00x section 5 states.
        """
        self.tree.write_spec(SPEC_TEXT.replace("0.5 V", "1.0 V"))
        self.assertFails("the Constant column states 0.5 V",
                         "budget2-vctrl-consumption-v` reads 1")

    def test_a_line_stated_once_is_not_corroborated(self):
        spec = SPEC_TEXT.replace(
            "A DC rail excursion must consume ≤ 0.5 V of the Vctrl window.",
            "A DC rail excursion is budgeted.",
        )
        self.tree.write_spec(spec)
        self.assertFails("found 1 statement(s) of this ratified line",
                         "at least 2 independent ones are required")

    def test_two_statements_that_disagree_fail(self):
        spec = SPEC_TEXT.replace(
            "### Budget 2 -- DC: a full-range rail excursion must consume "
            "≤ 0.5 V",
            "### Budget 2 -- DC: a full-range rail excursion must consume "
            "≤ 0.7 V",
        )
        self.tree.write_spec(spec)
        self.assertFails("stated inconsistently", "is a spec question")

    def test_the_decision_record_must_agree_with_the_spec(self):
        """The window is ratified in two documents; a split between them fails.

        The real proposal's own section 5 row cites DR-003 Decision 5 for this
        window, so a divergence between the decision record and the spec is a
        divergence the figure rests on -- not a detail.
        """
        self.tree.write_dr003(DR003_TEXT.replace("3.0 V", "2.5 V"))
        self.assertFails("dr003-vctrl-window-width-v", "stated inconsistently")

    def test_a_missing_decision_record_is_not_silently_a_pass(self):
        self.tree.write_dr003("# DR-003\n\nNothing about the window here.\n")
        self.assertFails("found 1 statement(s) of this ratified line")

    def test_the_tables_own_statement_of_the_constant_is_graded(self):
        entries = list(DEFAULT_DERIVED)
        entries[0] = ("Phase margin", "`2.00x`", RECORD, "budget.csv",
                      "max(span_v) / budget2-vctrl-consumption-v", "0.6 V", "1")
        self._derived(derived=entries)
        self.assertFails("the Constant column states 0.6 V",
                         "The document and the ratified line have drifted apart")

    def test_an_unknown_constant_fails(self):
        entries = list(DEFAULT_DERIVED)
        entries[0] = ("Phase margin", "`2.00x`", RECORD, "budget.csv",
                      "max(span_v) / some-number-i-made-up", "0.5 V", "1")
        self._derived(derived=entries)
        self.assertFails("is not a ratified constant this check knows how to read")

    def test_an_unparsable_derivation_fails(self):
        entries = list(DEFAULT_DERIVED)
        entries[0] = ("Phase margin", "`2.00x`", RECORD, "budget.csv",
                      "max(span_v)", "0.5 V", "1")
        self._derived(derived=entries)
        self.assertFails("cannot read the derivation")

    def test_a_count_numerator_is_refused(self):
        rows = list(SPEC_ROWS)
        rows[1] = ("Phase margin", PM_MEASURED + "; 4 over the line",
                   "**MET**", "Same record")
        entries = list(DEFAULT_DERIVED) + [
            ("Phase margin", "`4`", RECORD, "budget.csv",
             "count(rows) / budget2-vctrl-consumption-v", "0.5 V", "1"),
        ]
        self._derived(spec_rows=tuple(rows), derived=entries)
        self.assertFails("the measured operand is a count", "is not a ratio")

    def test_the_scale_is_applied_to_the_ratio(self):
        """The two entries share a numerator and a row; only scale differs."""
        entries = list(DEFAULT_DERIVED)
        entries[1] = ("Phase margin", "`50 %`", RECORD, "budget.csv",
                      "max(span_v) / dr003-vctrl-window-width-v", "2.0 V", "1")
        self._derived(derived=entries)
        self.assertFails("does not round to it")

    def test_a_derived_figure_not_in_its_section_5_row_fails(self):
        rows = list(SPEC_ROWS)
        rows[1] = ("Phase margin", "Worst 47.4 deg; 1.9 deg of margin; 50 %",
                   "**MET**", "Same record")
        self._derived(spec_rows=tuple(rows))
        self.assertFails("the derived figure does not appear in that section 5 row")

    def test_reducing_a_record_the_row_does_not_cite_fails(self):
        entries = list(DEFAULT_DERIVED)
        entries[0] = ("Phase margin", "`2.00x`", OTHER, "budget.csv",
                      "max(span_v) / budget2-vctrl-consumption-v", "0.5 V", "1")
        self._derived(derived=entries)
        self.assertFails("which that section 5 row does not cite")

    def test_a_row_graded_only_here_counts_as_graded(self):
        """Rule 5 is satisfied by a derived figure, not only by a reduction."""
        rows = list(SPEC_ROWS) + [
            ("Loop bandwidth", "travel 2.00x of the budget", "**MET**",
             f"`sim/{CAMPAIGN}/records/{RECORD}.md`"),
        ]
        entries = list(DEFAULT_DERIVED) + [
            ("Loop bandwidth", "`2.00x`", RECORD, "budget.csv",
             "max(span_v) / budget2-vctrl-consumption-v", "0.5 V", "1"),
        ]
        self._derived(spec_rows=tuple(rows), derived=entries)
        result = self.assertPasses()
        self.assertIn("all 4 section 5 rows accounted for", result.stdout)

    def test_a_row_graded_here_and_excluded_fails(self):
        exclusions = list(DEFAULT_EXCLUSIONS) + [
            ("Phase margin", "There is nothing here to re-derive at all"),
        ]
        self._derived(exclusions=exclusions)
        self.assertFails("is both graded and excluded")

    def test_a_derived_figure_also_declared_ungraded_fails(self):
        ungraded = list(DEFAULT_UNGRADED) + [
            ("Phase margin", "2.00x",
             "A ratio to a spec line is arithmetic on the line, not a column"),
        ]
        self._derived(ungraded=ungraded)
        self.assertFails("cannot be both re-derived and declared un-re-derived")

    def test_a_missing_derived_table_fails(self):
        self._derived(include_derived=False)
        self.assertFails("no non-empty section 5.1 derived-figure table",
                         "ungraded and silent")

    def test_an_empty_derived_table_fails(self):
        self._derived(derived=[])
        self.assertFails("no non-empty section 5.1 derived-figure table")


#: The section 5 row the subtraction tests grade against. Both distances have
#: to appear verbatim in it, so the tests that override the row build on this
#: string rather than retyping a shorter one and losing them.
SPUR_MEASURED = (
    "Worst −58.5 dBc scaled to the binding point; the two cold corners are "
    "1.5 dB and 0.6 dB over the line"
)

SPUR_ROW = (
    "Reference spur", SPUR_MEASURED, "**UNMET at 2 corners**",
    f"`sim/{CAMPAIGN}/records/{RECORD}.md`",
)

SPUR_DERIVED = [
    ("Reference spur", "`1.5 dB`", RECORD, "spur_by_corner.csv",
     "max(spur_dbc_at_200mhz) - reference-spur-line-dbc", "−60 dBc", "1"),
    ("Reference spur", "`0.6 dB`", RECORD, "spur_by_corner.csv",
     "max(spur_dbc_at_200mhz where process == ff and temp_c == -40) "
     "- reference-spur-line-dbc", "−60 dBc", "1"),
]


class TestDistanceFromARatifiedLine(_TreeTest):
    """Rule 7's second operator: a measurement's DISTANCE from a spec line.

    A ratio answers "how many times the allowance", which is what a budget row
    states; a distance answers "how far past the line", which is what a dBc row
    states. Until the subtraction existed the real proposal could not write the
    reference spur's two cold corners as figures at all -- it wrote them as the
    range `0.1-0.5 dB`, which the range guard refuses, and the ungraded list
    carried the pair as a declaration. Both ends were already graded as dBc
    values; only the operator was missing.

    The fixture's line is -60 dBc and its worst corner is -58.5, so the
    distance is 1.5 dB and the RATIO is 0.975 -- no decimal in common, which is
    what makes "it divided where the table says subtract" a visible failure
    rather than a near miss.
    """

    def _spur(self, spec_rows=None, derived=None, **kwargs):
        rows = tuple(SPEC_ROWS) + (SPUR_ROW,) if spec_rows is None else spec_rows
        entries = list(DEFAULT_DERIVED) + SPUR_DERIVED if derived is None else derived
        self.tree.write(proposal(spec_rows=rows, derived=entries, **kwargs))

    def test_a_distance_passes_and_the_line_is_reported(self):
        self._spur()
        result = self.assertPasses()
        self.assertIn("4 further figure(s) derived against 3 ratified",
                      result.stdout)
        self.assertIn("reference-spur-line-dbc = -60", result.stdout)
        self.assertIn("all 4 section 5 rows accounted for", result.stdout)

    def test_dividing_where_the_table_subtracts_is_a_different_number(self):
        """The operator is load-bearing: 0.975 is not 1.5."""
        entries = list(DEFAULT_DERIVED) + [
            ("Reference spur", "`1.5 dB`", RECORD, "spur_by_corner.csv",
             "max(spur_dbc_at_200mhz) / reference-spur-line-dbc", "−60 dBc", "1"),
            SPUR_DERIVED[1],
        ]
        self._spur(derived=entries)
        self.assertFails("over the ratified -60 that is 0.975",
                         "does not round to it")

    def test_a_drifted_distance_fails(self):
        rows = tuple(SPEC_ROWS) + (
            ("Reference spur", SPUR_MEASURED.replace("1.5 dB", "1.4 dB"),
             "**UNMET at 2 corners**",
             f"`sim/{CAMPAIGN}/records/{RECORD}.md`"),
        )
        entries = list(DEFAULT_DERIVED) + [
            ("Reference spur", "`1.4 dB`", RECORD, "spur_by_corner.csv",
             "max(spur_dbc_at_200mhz) - reference-spur-line-dbc", "−60 dBc", "1"),
            SPUR_DERIVED[1],
        ]
        self._spur(spec_rows=rows, derived=entries)
        self.assertFails("its distance from the ratified -60 is 1.5",
                         "does not round to it")

    def test_the_line_is_read_from_the_spec_not_the_check(self):
        """Re-ratify the line in both places and the figure fails with it.

        -58.5 is 1.5 dB past -60 and 0.5 dB past -59, so moving the line moves
        both distances -- which is the whole reason the constant is read rather
        than written down here.
        """
        self._spur()
        self.tree.write_spec(SPEC_TEXT.replace("−60 dBc", "−59 dBc"))
        self.assertFails("the Constant column states −60 dBc",
                         "reference-spur-line-dbc` reads -59")

    def test_the_owed_row_is_not_a_second_statement_of_the_line(self):
        """Dropping the target line leaves ONE statement, not two.

        spec/pll.md's "Verification owed" table links to the same section as
        the summary table's target row, so a looser match would read its owner
        cell as a corroborating statement and this tree would pass with the
        line stated once. The fixture keeps that row present; removing only the
        `**Target:**` line has to be enough to leave the constant
        uncorroborated.
        """
        self._spur()
        self.tree.write_spec(
            SPEC_TEXT.replace("**Target: ≤ −60 dBc**", "**Target: as below**")
        )
        self.assertFails("reference-spur-line-dbc",
                         "found 1 statement(s) of this ratified line")

    def test_two_statements_of_the_line_that_disagree_fail(self):
        self._spur()
        self.tree.write_spec(
            SPEC_TEXT.replace("**Target: ≤ −60 dBc**", "**Target: ≤ −62 dBc**")
        )
        self.assertFails("reference-spur-line-dbc",
                         "stated inconsistently", "is a spec question")

    def test_a_negative_literal_in_a_where_clause_is_not_the_operator(self):
        """`where temp_c == -40` must not be split as the subtraction.

        The operator carries whitespace on both sides and a negative literal
        does not, which is what keeps the two apart. With the operator removed
        the derivation is unreadable -- it must say so rather than quietly
        deriving `max(... temp_c ==` minus `40) ...`.
        """
        entries = list(DEFAULT_DERIVED) + [
            SPUR_DERIVED[0],
            ("Reference spur", "`0.6 dB`", RECORD, "spur_by_corner.csv",
             "max(spur_dbc_at_200mhz where process == ff and temp_c == -40)",
             "−60 dBc", "1"),
        ]
        self._spur(derived=entries)
        self.assertFails("cannot read the derivation", "<reduction> <op>")

    def test_a_count_as_the_measured_operand_is_refused(self):
        rows = tuple(SPEC_ROWS) + (
            ("Reference spur", SPUR_MEASURED + "; 3 corners", "**UNMET**",
             f"`sim/{CAMPAIGN}/records/{RECORD}.md`"),
        )
        entries = list(DEFAULT_DERIVED) + SPUR_DERIVED + [
            ("Reference spur", "`3`", RECORD, "spur_by_corner.csv",
             "count(rows) - reference-spur-line-dbc", "−60 dBc", "1"),
        ]
        self._spur(spec_rows=rows, derived=entries)
        self.assertFails("the measured operand is a count",
                         "a count minus one is not a distance")


#: The section 5 row the inverse-operator tests grade against. The fixture's
#: measured span is `min(span_v)` = 0.40 V (not the `max(span_v)` = 1.00 V the
#: `/` tests above reduce), so a check that silently kept `/`'s operand order
#: for `\` too would produce 0.40 / 0.50 = 0.80x, not the 1.25x this row states
#: -- a different decimal, not a near miss.
INVERSE_MEASURED = (
    "Worst 0.40 V of margin over the line; the ratified allocation is 1.25x it"
)

INVERSE_ROW = (
    "Loop bandwidth", INVERSE_MEASURED, "**MET**",
    f"`sim/{CAMPAIGN}/records/{RECORD}.md`",
)

INVERSE_DERIVED = [
    ("Loop bandwidth", "`1.25x`", RECORD, "budget.csv",
     "min(span_v) \\ period-jitter-random-allocation-pct", "0.50 %", "1"),
]


class TestInverseOfARatifiedLine(_TreeTest):
    """Rule 7's third operator: a ratified LINE over a measurement.

    The real proposal's `1.48x` is DR-032's margin between the random/noise
    period-jitter bound (`0.338 %`) and the 0.50 % `spec/pll.md` allocates to
    it -- the mirror image of the existing `/`: "how many times a measurement
    the allowance is", not "how many times the allowance a measurement is".
    Until 2026-09-27 it sat in the ungraded list for a reason that named the
    operand order rather than a missing ingredient; these tests assert the
    reversed arithmetic is checked against the DOCUMENTS, exactly as `/`
    and `-` are, and that the operator is not interchangeable with either.
    """

    def _inverse(self, spec_rows=None, derived=None, **kwargs):
        rows = tuple(SPEC_ROWS) + (INVERSE_ROW,) if spec_rows is None else spec_rows
        entries = (list(DEFAULT_DERIVED) + INVERSE_DERIVED
                   if derived is None else derived)
        self.tree.write(proposal(spec_rows=rows, derived=entries, **kwargs))

    def test_an_inverse_figure_passes_and_is_reported(self):
        self._inverse()
        result = self.assertPasses()
        self.assertIn("3 further figure(s) derived against 3 ratified",
                      result.stdout)
        self.assertIn("period-jitter-random-allocation-pct = 0.5", result.stdout)
        self.assertIn("all 4 section 5 rows accounted for", result.stdout)

    def test_dividing_the_other_way_gives_a_different_number(self):
        """The operator is load-bearing: 0.8 is not 1.25."""
        entries = list(DEFAULT_DERIVED) + [
            ("Loop bandwidth", "`1.25x`", RECORD, "budget.csv",
             "min(span_v) / period-jitter-random-allocation-pct", "0.50 %", "1"),
        ]
        self._inverse(derived=entries)
        self.assertFails("over the ratified 0.5 that is 0.8",
                         "does not round to it")

    def test_a_drifted_inverse_figure_fails(self):
        rows = tuple(SPEC_ROWS) + (
            ("Loop bandwidth", INVERSE_MEASURED.replace("1.25x", "1.30x"),
             "**MET**", f"`sim/{CAMPAIGN}/records/{RECORD}.md`"),
        )
        entries = list(DEFAULT_DERIVED) + [
            ("Loop bandwidth", "`1.30x`", RECORD, "budget.csv",
             "min(span_v) \\ period-jitter-random-allocation-pct", "0.50 %", "1"),
        ]
        self._inverse(spec_rows=rows, derived=entries)
        self.assertFails("the ratified 0.5 is 1.25 times it",
                         "does not round to it")

    def test_the_constant_is_read_from_the_documents_not_the_check(self):
        """Re-ratify the allocation and the figure must fail in the same commit.

        The fixture's allocation moves 0.50 -> 1.00 % in both of its
        statements, so the documents stay self-consistent and only the
        ARITHMETIC changes: 1.00 / 0.40 is 2.50x, not the 1.25x section 5
        states.
        """
        self._inverse()
        self.tree.write_spec(SPEC_TEXT.replace("0.50 % RMS", "1.00 % RMS"))
        self.assertFails("the Constant column states 0.50 %",
                         "period-jitter-random-allocation-pct` reads 1")

    def test_a_line_stated_once_is_not_corroborated(self):
        self._inverse()
        spec = SPEC_TEXT.replace(
            "| Supply-ripple sensitivity at the normative 20 mV pp condition "
            "| derived | 0.50 % RMS |",
            "| Supply-ripple sensitivity at the normative 20 mV pp condition "
            "| derived | not yet re-stated |",
        )
        self.tree.write_spec(spec)
        self.assertFails("found 1 statement(s) of this ratified line",
                         "at least 2 independent ones are required")

    def test_two_statements_that_disagree_fail(self):
        self._inverse()
        spec = SPEC_TEXT.replace(
            "| Supply-ripple sensitivity at the normative 20 mV pp condition "
            "| derived | 0.50 % RMS |",
            "| Supply-ripple sensitivity at the normative 20 mV pp condition "
            "| derived | 0.60 % RMS |",
        )
        self.tree.write_spec(spec)
        self.assertFails("stated inconsistently", "is a spec question")

    def test_a_count_numerator_is_refused(self):
        """A count cannot be `\\`'s divisor either -- the guard is shared."""
        rows = tuple(SPEC_ROWS) + (
            ("Loop bandwidth", INVERSE_MEASURED + "; 2 cells",
             "**MET**", f"`sim/{CAMPAIGN}/records/{RECORD}.md`"),
        )
        entries = list(DEFAULT_DERIVED) + [
            ("Loop bandwidth", "`2`", RECORD, "budget.csv",
             "count(rows) \\ period-jitter-random-allocation-pct", "0.50 %", "1"),
        ]
        self._inverse(spec_rows=rows, derived=entries)
        self.assertFails("the measured operand is a count",
                         "not a multiple")

    def test_a_zero_measured_operand_is_refused(self):
        """`\\`'s own guard: it is the DIVISOR here, not the constant.

        `fits.csv`'s `zero_mv` column is genuinely zero at every row -- the
        measured-zero divisor the rule-8 tests use for the same reason.
        """
        rows = tuple(SPEC_ROWS) + (
            ("Loop bandwidth", INVERSE_MEASURED, "**MET**",
             f"`sim/{CAMPAIGN}/records/{RECORD}.md`"),
        )
        entries = list(DEFAULT_DERIVED) + [
            ("Loop bandwidth", "`1.25x`", RECORD, "fits.csv",
             "max(zero_mv) \\ period-jitter-random-allocation-pct",
             "0.50 %", "1"),
        ]
        self._inverse(spec_rows=rows, derived=entries)
        self.assertFails(
            "the measured operand reduces to zero",
            "cannot be the divisor of `period-jitter-random-allocation-pct`'s "
            "multiple of it",
        )


class TestRelativeToAnotherMeasurement(_TreeTest):
    """Rule 8: a figure whose second ingredient is measured, not ratified.

    `A shortfall-from B` is `(B - A) / B`. The repository figure it exists for
    is `33 %` -- how much less residual a straight line leaves than a single
    exponential over the same post-ramp samples. Its divisor is another column
    of the same CSV, so rule 7's registry has no line to resolve, which is
    exactly what section 5.1's ungraded list said before this table existed.

    The fixture's two residuals are 20 and 50, so the shortfall is 60 % and the
    RATIO is 40 %: a check that divided where the table says "falls short of"
    would produce a number with no digit in common with the figure.
    """

    ROW = (
        "Fit residual",
        "a straight line leaves 60 % less residual -- 20 mV rms against "
        "50 mV, over 2 rows; the degenerate self-comparison is 0 %; a zero "
        "divisor reads 0 mV; one cell's 10 mV is 50 % short of another's "
        "20 mV",
        "**MET**",
        f"`sim/{CAMPAIGN}/records/{RECORD}.md`",
    )
    LEFT = "max(rms_linear_mv)"
    RIGHT = "max(rms_exponential_mv)"

    #: Every operand rule 8b can legally see, graded in the first table.
    OPERANDS = [
        ("Fit residual", "`20 mV`", RECORD, "fits.csv",
         "max(rms_linear_mv)", "1"),
        ("Fit residual", "`50 mV`", RECORD, "fits.csv",
         "max(rms_exponential_mv)", "1"),
        ("Fit residual", "`2 rows`", RECORD, "fits.csv", "count(rows)", "1"),
        ("Fit residual", "`0 mV`", RECORD, "fits.csv", "max(zero_mv)", "1"),
        ("Fit residual", "`10 mV`", RECORD, "fits.csv",
         "max(rms_linear_mv where cell == b)", "1"),
        ("Fit residual", "`20 mV`", RECORD, "fits.csv",
         "max(rms_linear_mv where cell == a)", "1"),
    ]

    def write(self, value="`60 %`", derivation=None, scale="100",
              operands=None):
        rows = list(SPEC_ROWS) + [self.ROW]
        entries = self.OPERANDS if operands is None else operands
        self.tree.write(proposal(
            spec_rows=tuple(rows),
            provenance=DEFAULT_PROVENANCE + entries,
            relative=[(
                "Fit residual", value, RECORD, "fits.csv",
                ("%s shortfall-from %s" % (self.LEFT, self.RIGHT))
                if derivation is None else derivation,
                scale,
            )],
        ))

    def test_the_shortfall_is_graded_and_counted(self):
        self.write()
        result = self.assertPasses()
        self.assertIn(
            "1 figure(s) derived as one measurement against another, both "
            "operands graded in the first table",
            result.stdout,
        )

    def test_the_ratio_is_not_the_figure(self):
        """20/50 is 40 %, a true number that is not "60 % less"."""
        self.write(value="`40 %`")
        self.assertFails("20 short of 50 is 60", "does not round to it")

    def test_the_operands_are_not_interchangeable(self):
        """(20 - 50)/20 is -150 %: the direction is part of the claim."""
        self.write(derivation="%s shortfall-from %s" % (self.RIGHT, self.LEFT))
        self.assertFails("50 short of 20 is -150", "does not round to it")

    def test_an_operand_nobody_graded_is_refused(self):
        """Rule 8b: this table may not introduce an ungraded ingredient."""
        self.write(derivation="mean(rms_linear_mv) shortfall-from %s"
                              % self.RIGHT)
        self.assertFails(
            "`mean(rms_linear_mv)` is not graded in the value-provenance "
            "table",
            "introduces an ingredient nobody graded",
        )

    def test_both_ungraded_operands_are_named(self):
        self.write(derivation="mean(rms_linear_mv) shortfall-from "
                              "mean(rms_exponential_mv)")
        self.assertFails("`mean(rms_linear_mv)` is",
                         "`mean(rms_exponential_mv)` is")

    def test_a_column_compared_with_itself_is_refused(self):
        """`1 - A/A` is 0 for any A, and 0 is a legitimate figure here."""
        self.write(value="`0 %`",
                   derivation="%s shortfall-from %s" % (self.LEFT, self.LEFT))
        self.assertFails("both sides of the derivation are the same reduction",
                         "0 for any evidence at all")

    def test_the_same_column_under_two_filters_is_allowed(self):
        """The guard above refuses identical TEXT, not a repeated column."""
        self.write(
            value="`50 %`",
            derivation="max(rms_linear_mv where cell == b) shortfall-from "
                       "max(rms_linear_mv where cell == a)",
        )
        self.assertPasses()

    def test_a_count_is_not_a_measurement(self):
        self.write(derivation="count(rows) shortfall-from %s" % self.RIGHT)
        self.assertFails("`count(rows)` is a count",
                         "a relative difference between two measurements")

    def test_a_measured_zero_divisor_is_refused(self):
        self.write(derivation="%s shortfall-from max(zero_mv)" % self.LEFT)
        self.assertFails("`max(zero_mv)` measures zero",
                         "nothing for the other measurement to fall short of")

    def test_a_symbolic_operator_is_not_this_form(self):
        """Rule 7's `/` between two reductions is not silently accepted."""
        self.write(derivation="%s / %s" % (self.LEFT, self.RIGHT))
        self.assertFails("cannot read the derivation",
                         "<reduction> shortfall-from <reduction>")

    def test_a_figure_missing_from_the_section_5_row_fails(self):
        self.write(value="`61 %`")
        self.assertFails("the relative figure does not appear in that section "
                         "5 row")

    def test_deleting_the_table_is_not_a_way_to_pass(self):
        self.tree.write(proposal(include_relative=False))
        result = self.tree.run()
        self.assertEqual(result.returncode, 1)
        self.assertIn("no non-empty section 5.1 relative-figure table",
                      result.stderr)
        self.assertIn("ungraded and silent", result.stderr)


class TestARangeIsNotAFigure(_TreeTest):
    """All three grading tables refuse a two-ended range.

    `parse_quoted` reads the number at the front of the string, so a quoted
    `0.1-0.5 dB` would be graded as `0.1` and the other end would never be
    looked at. "Grading half of a two-sided bound and calling it the bound" is
    the named defect section 5.1's ungraded list exists to make visible, and
    before this guard the check would have committed it silently.
    """

    def test_a_range_in_the_graded_table_is_refused(self):
        rows = list(SPEC_ROWS)
        rows[0] = ("Output band", "Floor 12-20 MHz", "**MET**",
                   f"`sim/{CAMPAIGN}/records/{RECORD}.md`")
        entries = list(DEFAULT_PROVENANCE)
        entries[0] = ("Output band", "`12-20 MHz`", RECORD, "vco_tuning.csv",
                      "max(min(fosc_hz) by bundle+temp_c+vdd_v)", "1e-6")
        self.tree.write(proposal(spec_rows=tuple(rows), provenance=entries))
        self.assertFails("two-ended range", "calling it the bound")

    def test_an_en_dash_range_is_refused(self):
        rows = list(SPEC_ROWS)
        rows[1] = ("Phase margin", PM_MEASURED + "; 0.1–0.5 dB over",
                   "**MET**", "Same record")
        entries = list(DEFAULT_DERIVED) + [
            ("Phase margin", "`0.1–0.5 dB`", RECORD, "budget.csv",
             "max(span_v) / budget2-vctrl-consumption-v", "0.5 V", "1"),
        ]
        self.tree.write(proposal(spec_rows=tuple(rows), derived=entries))
        self.assertFails("two-ended range")

    def test_a_range_in_the_relative_table_is_refused(self):
        rows = list(SPEC_ROWS)
        rows[0] = ("Output band",
                   "Floor 12 MHz; ceiling 20 MHz; 12-20 MHz as one figure; "
                   "the floor is 40 % short of the ceiling",
                   "**MET**", f"`sim/{CAMPAIGN}/records/{RECORD}.md`")
        relative = [(
            "Output band", "`12-20 MHz`", RECORD, "vco_tuning.csv",
            DEFAULT_RELATIVE[0][4], "100",
        )]
        self.tree.write(proposal(spec_rows=tuple(rows), relative=relative))
        self.assertFails("the relative figure is a two-ended range",
                         "calling it the bound")

    def test_an_ellipsis_range_is_refused(self):
        rows = list(SPEC_ROWS)
        rows[0] = ("Output band", "Floor 12 … 20 MHz", "**MET**",
                   f"`sim/{CAMPAIGN}/records/{RECORD}.md`")
        entries = list(DEFAULT_PROVENANCE)
        entries[0] = ("Output band", "`12 … 20 MHz`", RECORD,
                      "vco_tuning.csv",
                      "max(min(fosc_hz) by bundle+temp_c+vdd_v)", "1e-6")
        self.tree.write(proposal(spec_rows=tuple(rows), provenance=entries))
        self.assertFails("two-ended range")

    def test_a_hyphenated_unit_is_still_a_figure(self):
        """`45-point PVT grid` and `2.255e-4` are figures, not ranges.

        The guard requires a DIGIT after the separator, which is what keeps it
        from swallowing the figures the tables already grade. Asserted here
        because a guard that over-fires would silently stop grading them.
        """
        self.tree.write_evidence(
            "hyphen.csv", "cell,v\na,0.0002255\nb,0.0001\nc,0.0002\n")
        rows = list(SPEC_ROWS)
        rows[1] = ("Phase margin",
                   PM_MEASURED + "; 2.255e-4 residual on a 3-point PVT grid",
                   "**MET**", "Same record")
        entries = list(DEFAULT_PROVENANCE) + [
            ("Phase margin", "`2.255e-4`", RECORD, "hyphen.csv", "max(v)", "1"),
            ("Phase margin", "`3-point PVT grid`", RECORD, "hyphen.csv",
             "count(distinct cell)", "1"),
        ]
        self.tree.write(proposal(spec_rows=tuple(rows), provenance=entries))
        self.assertPasses()


class TestTheRealTree(unittest.TestCase):
    """The check must pass on this repository, and grade a real amount."""

    def test_the_committed_proposal_is_consistent(self):
        result = subprocess.run(
            ["bash", str(CHECK)], capture_output=True, text=True, cwd=REPO_ROOT
        )
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        self.assertIn("quoted values re-derived", result.stdout)

    def test_it_grades_more_than_a_token_number_of_values(self):
        """A check wired up but grading two values would pass vacuously."""
        result = subprocess.run(
            ["bash", str(CHECK)], capture_output=True, text=True, cwd=REPO_ROOT
        )
        count = int(result.stdout.split("OK: ")[1].split(" ")[0])
        self.assertGreaterEqual(count, 30, msg=result.stdout)

    def test_the_curve_derivations_examined_the_real_grid(self):
        """The zero-valued figure's anti-vacuity assertion on the real tree.

        `0 non-monotonic curves of 504` is reported by a derivation that
        examined 504 curves and by a derivation that examined none. Only the
        group count tells them apart, so it is asserted here (as a floor, not
        as a second copy of a number the document already states and CI
        already grades).
        """
        result = subprocess.run(
            ["bash", str(CHECK)], capture_output=True, text=True, cwd=REPO_ROOT
        )
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        groups = int(
            result.stdout.split("group-sequence derivations over ")[1].split(" ")[0]
        )
        self.assertGreaterEqual(groups, 500, msg=result.stdout)

    def test_the_overlap_derivation_examined_every_adjacent_band_pair(self):
        """The same anti-vacuity assertion one level down (issue #566).

        The group count says 63 corners were examined; it does not say how many
        of each corner's seven adjacent band pairs were. A gap in a corner's
        band codes is now an error rather than a skipped pair, so the floor
        asserted here is the whole grid's worth of pairs -- again a floor, not a
        second copy of a number §5.1 already states.
        """
        result = subprocess.run(
            ["bash", str(CHECK)], capture_output=True, text=True, cwd=REPO_ROOT
        )
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        match = re.search(r"(\d+) adjacent-axis pair\(s\) examined",
                          result.stdout)
        self.assertIsNotNone(match, msg=result.stdout)
        self.assertGreaterEqual(int(match.group(1)), 400, msg=result.stdout)

    def test_it_derives_the_ratio_figures_against_the_ratified_lines(self):
        """Rule 7 on the real tree, asserted from the other side.

        The count and the resolved constants are asserted as floors and as
        names, not as a second copy of the document's own numbers: what must
        not happen is the derived table quietly emptying out and the check
        still reporting OK.
        """
        result = subprocess.run(
            ["bash", str(CHECK)], capture_output=True, text=True, cwd=REPO_ROOT
        )
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        match = re.search(r"(\d+) further figure\(s\) derived against (\d+) "
                          r"ratified constant", result.stdout)
        self.assertIsNotNone(match, msg=result.stdout)
        self.assertGreaterEqual(int(match.group(1)), 4, msg=result.stdout)
        self.assertGreaterEqual(int(match.group(2)), 3, msg=result.stdout)
        self.assertIn("budget2-vctrl-consumption-v", result.stdout)
        self.assertIn("dr003-vctrl-window-width-v", result.stdout)
        self.assertIn("reference-spur-line-dbc", result.stdout)

    def test_the_spur_line_it_reads_is_the_one_the_spec_ratifies(self):
        """The −55 dBc line, resolved out of spec/pll.md's two statements.

        This is the one resolved constant whose value is asserted here rather
        than only named, because the two Reference spur distances are small
        (0.5 dB and 0.1 dB) and a line read a few dB away would still produce
        a plausible-looking pair. `check-spur-derivation-arithmetic.sh` reads
        the same line independently for its own rule 6; if the spec re-ratifies
        it, both checks and this assertion have to move in that same commit.
        """
        result = subprocess.run(
            ["bash", str(CHECK)], capture_output=True, text=True, cwd=REPO_ROOT
        )
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        self.assertIn("reference-spur-line-dbc = -55", result.stdout)
        spec = (REPO_ROOT / SPEC).read_text(encoding="utf-8")
        self.assertEqual(
            2,
            len(re.findall(r"(?:≤|<=)\s*−55\s*dBc", spec)),
            msg="the spur line must be stated exactly twice in spec/pll.md -- "
                "the summary-table target cell and the '## Reference spur' "
                "target line",
        )

    def test_the_method_directory_reductions_read_the_whole_grid(self):
        """The anti-vacuity assertion for rule 1's third evidence form.

        `<= 0.338 % RMS at all 45 of the mandated PVT points` is reported by a
        reduction over 45 committed points and by a reduction over one of them.
        Only the point count tells them apart, so it is asserted here as a
        floor -- not as a second copy of a number §5 already states and this
        check already grades -- alongside the claim the OK line makes about how
        each point was corroborated.
        """
        result = subprocess.run(
            ["bash", str(CHECK)], capture_output=True, text=True, cwd=REPO_ROOT
        )
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        match = re.search(r"(\d+) method-directory point set\(s\) read, (\d+) "
                          r"per-point JSON document", result.stdout)
        self.assertIsNotNone(match, msg=result.stdout)
        self.assertGreaterEqual(int(match.group(1)), 1, msg=result.stdout)
        self.assertGreaterEqual(int(match.group(2)), 45, msg=result.stdout)
        self.assertIn("every one matched to a committed log by point id",
                      result.stdout)

    def test_the_named_single_point_figures_are_graded_without_a_set(self):
        """Rule 1's fourth evidence form on the real tree, declared as such.

        This form deliberately proves nothing about a grid, so the OK line has
        to keep saying so: a reader who sees "95 quoted values re-derived"
        must be able to find out how many of them rest on one point. Asserted
        as a floor and as the presence of the no-aggregate claim, not as a
        second copy of a count §5.1 already carries.
        """
        result = subprocess.run(
            ["bash", str(CHECK)], capture_output=True, text=True, cwd=REPO_ROOT
        )
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        match = re.search(r"(\d+) figure\(s\) graded from (\d+) named "
                          r"single-point document", result.stdout)
        self.assertIsNotNone(match, msg=result.stdout)
        self.assertGreaterEqual(int(match.group(1)), 2, msg=result.stdout)
        self.assertGreaterEqual(int(match.group(2)), 1, msg=result.stdout)
        self.assertIn("with no aggregate over them", result.stdout)

    def test_it_grades_its_own_ok_line_against_section_5_1s_narration(self):
        """Rule 9 on the real tree, which is where the drift happened.

        The check passing at all is the substantive assertion -- section 5.1's
        three narrations are graded against the counts this run produced, so a
        green exit means `2667`, `441`, `15` and `3` are this tree's numbers
        and not remembered ones.  What is asserted here is that the rule did
        not quietly stop running: four counts, the number section 5.1 narrates,
        rather than a silent zero from an anchor nobody noticed had rotted.
        """
        result = subprocess.run(
            ["bash", str(CHECK)], capture_output=True, text=True, cwd=REPO_ROOT
        )
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        match = re.search(r"(\d+) of this line's own count\(s\) re-checked",
                          result.stdout)
        self.assertIsNotNone(match, msg=result.stdout)
        self.assertEqual(4, int(match.group(1)), msg=result.stdout)

    def test_it_reports_the_ungraded_figures_it_disclosed(self):
        result = subprocess.run(
            ["bash", str(CHECK)], capture_output=True, text=True, cwd=REPO_ROOT
        )
        match = re.search(r"and (\d+) ungraded figure", result.stdout)
        self.assertIsNotNone(match, msg=result.stdout)
        disclosed = int(match.group(1))
        self.assertGreaterEqual(disclosed, 1, msg=result.stdout)

    def test_it_sees_every_row_of_the_real_section_5_table(self):
        """The other half of the check's own MIN_SPEC_ROWS guard.

        That guard is set at 3, deliberately far from the real count, so it
        reports a parser that gave up rather than duplicating a number that
        would go stale. The real count is asserted here instead: section 5 is
        re-parsed independently, and the check must report exactly as many
        rows as this test finds. A silently-truncating parser fails here.
        """
        text = (REPO_ROOT / PROPOSAL).read_text(encoding="utf-8")
        rows, in_table = 0, False
        for line in text.split("\n"):
            if line.startswith("| Parameter |") and "Verdict" in line:
                in_table = True
                continue
            if in_table:
                if not line.startswith("|"):
                    break
                if set(line) <= set("|-: "):
                    continue
                rows += 1
        self.assertGreaterEqual(rows, 20, msg="section 5 table not found")

        result = subprocess.run(
            ["bash", str(CHECK)], capture_output=True, text=True, cwd=REPO_ROOT
        )
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        self.assertIn("all %d section 5 rows accounted for" % rows, result.stdout)


if __name__ == "__main__":
    unittest.main()
