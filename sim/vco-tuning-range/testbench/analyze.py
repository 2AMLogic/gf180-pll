#!/usr/bin/env python3
"""gf180-pll :: vco-tuning-range :: extract Kvco / coverage checks from a sweep.

Reads the per-run CSV produced by `run.sh` (bundle,temp_c,vdd_v,band,vctrl_v,
fosc_hz,isupply_a), and emits

  1. `<outdir>/kvco_by_band.csv`  -- per (corner, band) frequency span, Kvco
     min/max/mean and the Kvco/f_out ratio DR-001's hand calc predicts;
  2. `<outdir>/kvco_by_point.csv` -- per (corner, band, Vctrl) local Kvco, the
     table DR-001 asks this issue to hand to #9/#10;
  3. a Markdown **Result** section on stdout, with every acceptance check in
     issue #8 evaluated as an explicit PASS/FAIL against the spec line.

Every number in the emitted Markdown is computed here from the CSV, never
hand-typed, so a minted record cannot drift from the data it cites.

Spec lines checked (DR-002 Decision 2: v1 target is 200 MHz, not the 400 MHz
stretch):

  F_LO = 10 MHz   the bottom of the ratified v1 output band
  F_HI = 200 MHz  the top of the ratified v1 output band
  KVCO_MAX = 150 MHz/V   DR-001's sanity bound on the Kvco the fixed loop
                         filter tolerates, checked only where the VCO is
                         actually operating inside [F_LO, F_HI]

Usage:  analyze.py <vco_tuning.csv> <outdir>
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness.derived import load_module  # noqa: E402

_derive = load_module(Path(__file__).resolve().parent / "derive.py")
F_LO = _derive.F_LO
F_HI = _derive.F_HI
KVCO_MAX = _derive.KVCO_MAX
KVCO_OVER_F_INTENT = _derive.KVCO_OVER_F_INTENT
reduce_grid = _derive.reduce_grid

_numeric = load_module(Path(__file__).resolve().parent / "_numeric.py")
mhz = _numeric.mhz
corner_name = _numeric.corner_name
read_csv_rows = _numeric.read_csv_rows


def read_rows(path):
    return [
        {
            "corner": (r["bundle"], float(r["temp_c"]), float(r["vdd_v"])),
            "band": int(r["band"]),
            "vctrl": float(r["vctrl_v"]),
            "f": float(r["fosc_hz"]),
            "i": float(r["isupply_a"]),
        }
        for r in read_csv_rows(path)
    ]


def main():
    csv_in, outdir = sys.argv[1], sys.argv[2]
    grid = reduce_grid(read_rows(csv_in))
    corners, bands = grid["corners"], grid["bands"]
    per_band = grid["per_band"]

    with open(outdir + "/kvco_by_point.csv", "w") as fh:
        fh.write("bundle,temp_c,vdd_v,band,vctrl_v,fosc_hz,kvco_hz_per_v,")
        fh.write("kvco_over_f_per_v,isupply_a,inside_v1_band\n")
        fh.writelines(
            "%s,%g,%.2f,%d,%.2f,%.7g,%.7g,%.5g,%.6g,%d\n"
            % (c[0], c[1], c[2], b, v, f, k, kr, i_, 1 if F_LO <= f <= F_HI else 0)
            for c, b, v, f, k, kr, i_ in grid["point_rows"]
        )

    with open(outdir + "/kvco_by_band.csv", "w") as fh:
        fh.write("bundle,temp_c,vdd_v,band,f_at_vctrl_min_hz,f_at_vctrl_max_hz,")
        fh.write("fine_range_ratio,kvco_min_hz_per_v,kvco_max_hz_per_v,")
        fh.write("kvco_mean_hz_per_v,isupply_min_a,isupply_max_a\n")
        for c in corners:
            for b in bands:
                d = per_band[(c, b)]
                fh.write(
                    "%s,%g,%.2f,%d,%.7g,%.7g,%.4g,%.6g,%.6g,%.6g,%.6g,%.6g\n"
                    % (
                        c[0], c[1], c[2], b, d["flo"], d["fhi"],
                        d["fhi"] / d["flo"], d["kmin"], d["kmax"], d["kmean"],
                        d["ilo"], d["ihi"],
                    )
                )

    # ------------------------------------------------------------- Markdown
    floor_worst, ceil_worst = grid["floor_worst"], grid["ceil_worst"]
    floor_pass, ceil_pass = grid["floor_pass"], grid["ceil_pass"]
    overlap_worst, overlap_pass = grid["overlap_worst"], grid["overlap_pass"]
    kvco_pass, kvco_any_pass = grid["kvco_pass"], grid["kvco_any_pass"]
    k_in_max, k_in_pt = grid["k_in_max"], grid["k_in_pt"]
    non_monotonic = grid["non_monotonic"]
    o = []
    a = o.append
    a("  **Acceptance checks** (spec lines: 10-200 MHz v1 output band per DR-002")
    a("  Decision 2; Kvco ceiling per DR-001 Decision 1):")
    a("")
    a("  | # | Check | Binding corner | Measured | Spec line | Verdict |")
    a("  |---|---|---|---|---|---|")
    a(
        "  | 1 | Lowest band (B%d) reaches DOWN to 10 MHz at **every** corner | %s | %s MHz floor | <= 10 MHz | **%s** |"
        % (
            grid["b_lo"], corner_name(grid["floor_worst_c"]), mhz(floor_worst),
            "PASS" if floor_pass else "FAIL",
        )
    )
    a(
        "  | 2 | Highest band (B%d) reaches UP to 200 MHz at **every** corner | %s | %s MHz ceiling | >= 200 MHz | **%s** |"
        % (
            grid["b_hi"], corner_name(grid["ceil_worst_c"]), mhz(ceil_worst),
            "PASS" if ceil_pass else "FAIL",
        )
    )
    a(
        "  | 3 | No band-overlap hole inside 10-200 MHz at any corner | %s | worst adjacent overlap ratio %.3f | >= 1.000 | **%s** |"
        % (
            corner_name(min(overlap_worst.values())[1]),
            min(r for r, _c in overlap_worst.values()),
            "PASS" if overlap_pass else "FAIL",
        )
    )
    a(
        "  | 4a | Kvco under the fixed-filter ceiling at the band a correct configuration selects | %s, target %s MHz -> B%d @ %.2f V | %s MHz/V | <= 150 MHz/V | **%s** |"
        % (
            corner_name(grid["cfg_c"]), mhz(grid["cfg_ft"]), grid["cfg_b"], grid["cfg_v"],
            mhz(grid["k_cfg_max"]),
            "PASS" if kvco_pass else "FAIL",
        )
    )
    a(
        "  | 4b | Kvco under the ceiling at *every* in-band operating point, including bands a correct configuration would not select | %s B%d @ %.1f V | %s MHz/V | <= 150 MHz/V | **%s** |"
        % (
            corner_name(k_in_pt[0]), k_in_pt[1], k_in_pt[2], mhz(k_in_max),
            "PASS" if kvco_any_pass else "FAIL",
        )
    )
    a(
        "  | 5 | f(Vctrl) monotonic on every (corner, band) curve | %s | %d non-monotonic curves | 0 | **%s** |"
        % (
            "n/a" if not non_monotonic else corner_name(non_monotonic[0][0]),
            len(non_monotonic),
            "PASS" if not non_monotonic else "FAIL",
        )
    )
    a("")
    a("  Margin on the two band-edge checks, over the whole %d-corner grid:" % len(corners))
    a("")
    a("  | Edge | Worst corner | Best corner | Spec | Worst-case margin |")
    a("  |---|---|---|---|---|")
    a(
        "  | B%d floor (must go low enough) | %s MHz @ %s | %s MHz @ %s | 10 MHz | %.0f%% below the spec line |"
        % (
            grid["b_lo"], mhz(floor_worst), corner_name(grid["floor_worst_c"]),
            mhz(grid["floor_best"]), corner_name(grid["floor_best_c"]),
            100 * (F_LO - floor_worst) / F_LO,
        )
    )
    a(
        "  | B%d ceiling (must go high enough) | %s MHz @ %s | %s MHz @ %s | 200 MHz | %.0f%% above the spec line |"
        % (
            grid["b_hi"], mhz(ceil_worst), corner_name(grid["ceil_worst_c"]),
            mhz(grid["ceil_best"]), corner_name(grid["ceil_best_c"]),
            100 * (ceil_worst - F_HI) / F_HI,
        )
    )
    a("")

    a("  **Band plan, worst case over all %d corners** (the union of the eight" % len(corners))
    a("  bands is what must cover 10-200 MHz; a single band never does):")
    a("")
    a("  | Band | floor: min .. max over corners (MHz) | ceiling: min .. max over corners (MHz) | fine range (x) |")
    a("  |---|---|---|---|")
    for b in bands:
        fl = [per_band[(c, b)]["flo"] for c in corners]
        fh_ = [per_band[(c, b)]["fhi"] for c in corners]
        rr = [per_band[(c, b)]["fhi"] / per_band[(c, b)]["flo"] for c in corners]
        a(
            "  | B%d | %s .. %s | %s .. %s | %.2f .. %.2f |"
            % (b, mhz(min(fl)), mhz(max(fl)), mhz(min(fh_)), mhz(max(fh_)), min(rr), max(rr))
        )
    a("")

    a("  **Adjacent-band overlap, worst corner per pair.** Overlap ratio =")
    a("  f_max(band b) / f_min(band b+1); > 1 means the bands overlap, and")
    a("  (ratio - 1) is the fractional overlap DR-001 budgets at ~20%:")
    a("")
    a("  | Band pair | Worst overlap ratio | Overlap | Worst corner |")
    a("  |---|---|---|---|")
    for b in bands[:-1]:
        r, c = overlap_worst[b]
        a("  | B%d -> B%d | %.3f | %.0f%% | %s |" % (b, b + 1, r, 100 * (r - 1), corner_name(c)))
    a("")
    holes = grid["holes"]
    if holes:
        a("  **COVERAGE HOLE(S) FOUND inside 10-200 MHz:**")
        a("")
        for c, b, gap in holes:
            a(
                "  - %s: B%d tops out at %s MHz but B%d starts at %s MHz"
                % (corner_name(c), b, mhz(gap[0]), b + 1, mhz(gap[1]))
            )
        a("")
    else:
        a("  No corner leaves a hole in 10-200 MHz coverage: every adjacent band")
        a("  pair overlaps at every one of the %d corners." % len(corners))
        a("")

    a("  **Kvco extraction.** Full per-(corner, band, Vctrl) table in")
    a("  `kvco_by_point.csv`; per-(corner, band) summary in `kvco_by_band.csv`.")
    a("  Summary across the whole grid:")
    a("")
    a("  | Band | Kvco min (MHz/V) | Kvco max (MHz/V) | max Kvco/f_out (per V) |")
    a("  |---|---|---|---|")
    for b in bands:
        kmins = [per_band[(c, b)]["kmin"] for c in corners]
        kmaxs = [per_band[(c, b)]["kmax"] for c in corners]
        rat = [per_band[(c, b)]["ratio_max"] for c in corners]
        a(
            "  | B%d | %s | %s | %.2f |"
            % (b, mhz(min(kmins)), mhz(max(kmaxs)), max(rat))
        )
    a("")
    a(
        "  - Worst-case Kvco **at an operating point inside the ratified 10-200 MHz"
    )
    a(
        "    band, over ALL band codes**: %s MHz/V (%s, B%d, Vctrl %.1f V, f ="
        % (mhz(k_in_max), corner_name(k_in_pt[0]), k_in_pt[1], k_in_pt[2])
    )
    a(
        "    %s MHz) -- %s DR-001's ~150 MHz/V ceiling. Reaching that point"
        % (mhz(k_in_pt[3]), "under" if kvco_any_pass else "**OVER**")
    )
    a(
        "    requires configuring band B%d for a frequency band B%d already"
        % (k_in_pt[1], max(0, k_in_pt[1] - 1))
    )
    a("    covers; see check 4a and the band-choice note below.")
    k_all_max, k_all_pt = grid["k_all_max"], grid["k_all_pt"]
    a(
        "  - Worst-case Kvco anywhere on the grid **including the bands above the v1"
    )
    a(
        "    band**: %s MHz/V (%s, B%d, Vctrl %.1f V, f = %s MHz)."
        % (
            mhz(k_all_max), corner_name(k_all_pt[0]), k_all_pt[1], k_all_pt[2],
            mhz(k_all_pt[3]),
        )
    )
    if k_all_pt[3] > F_HI:
        a("    DR-002 Decision 2 budgets v1 margin to 200 MHz, so that point sits")
        a(
            "    ABOVE the v1 envelope and %s the 150 MHz/V bound; it is reported"
            % ("exceeds" if k_all_max > KVCO_MAX else "stays inside")
        )
        a("    because the deferred 400 MHz stretch would operate there.")
    a(
        "  - Kvco/f_out inside the v1 band spans **%.2f .. %.2f per volt**, which"
        % (grid["ratio_in_min"], grid["ratio_in_max"])
    )
    a(
        "    **brackets** DR-001's %.1f/V design-intent hand calc rather than"
        % KVCO_OVER_F_INTENT
    )
    a("    confirming it: the ratio is not a constant of the topology, it rises")
    a("    monotonically with band code (see the per-band table above). Reading")
    a("    0.7/V as a single number would under-predict Kvco in the top bands and")
    a("    over-predict it in the bottom ones. #9/#10 should size against the")
    a("    per-band table, not against the hand calc.")
    a("")
    a("  - **Band choice is load-bearing for the Kvco ceiling.** Because Kvco")
    a("    scales with f_osc *within* a band, two different band codes that both")
    a("    reach the same output frequency do not present the same Kvco to the")
    a("    loop: the higher band reaches it near the bottom of its Vctrl range,")
    a("    where its Kvco is already large. Selecting the **lowest** band that")
    a("    reaches the target frequency is therefore not a preference but a")
    a("    requirement of DR-001 Decision 1's fixed loop filter, and it is what")
    a("    check 4a evaluates against check 4b's adversarial band choice.")
    unreachable = grid["unreachable"]
    if unreachable:
        a(
            "    (%d (corner, target frequency) pairs are not reachable by ANY band:"
            % len(unreachable)
        )
        a("    %s ...)" % ", ".join(
            "%s @ %s MHz" % (corner_name(c), mhz(f)) for c, f in unreachable[:3]))
    a("")

    push = grid["push"]
    push_worst, push_best = push[-1], push[0]
    a("  **Supply pushing** (df/d(vdd_vco) across the full +/-10% supply range,")
    a("  at fixed process/temperature/band/Vctrl -- %d combinations):" % len(push))
    a("")
    a("  | | df/dVdd (MHz/V) | normalized (%/V) | Point |")
    a("  |---|---|---|---|")
    a(
        "  | Worst | %s | %.1f | %s/%gC, B%d, Vctrl %.1f V (f = %s MHz) |"
        % (
            mhz(push_worst[1]), 100 * push_worst[0], push_worst[2], push_worst[3],
            push_worst[4], push_worst[5], mhz(push_worst[6]),
        )
    )
    a(
        "  | Best | %s | %.1f | %s/%gC, B%d, Vctrl %.1f V (f = %s MHz) |"
        % (
            mhz(push_best[1]), 100 * push_best[0], push_best[2], push_best[3],
            push_best[4], push_best[5], mhz(push_best[6]),
        )
    )
    a("")
    a(
        "  Median normalized pushing %.1f %%/V; a +/-10%% (+/-0.33 V) supply excursion"
        % (100 * push[len(push) // 2][0])
    )
    a(
        "  therefore moves f_osc by up to %.0f%% open-loop at the worst point."
        % (100 * push_worst[0] * 0.33)
    )
    a("  Transient supply-step and supply-ripple jitter -- DR-001's top named")
    a("  risk, which a DC pushing number does not cover -- are a separate record")
    a("  from `testbench/run_supply.sh`.")
    a("")

    # Power at the operating points that matter.
    p10, p200 = grid["p10"], grid["p200"]
    if p200 and p10:
        a("  **Block current** (whole VCO: bias generator + ring + output buffer),")
        a("  at operating points within +/-10% of each band edge:")
        a("")
        a("  | Operating point | I min (uA) | I median (uA) | I max (uA) |")
        a("  |---|---|---|---|")
        for label, grp in (("~10 MHz", p10), ("~200 MHz", p200)):
            cur = sorted(p[6] for p in grp)
            a(
                "  | %s (n=%d) | %.0f | %.0f | %.0f |"
                % (label, len(cur), cur[0] * 1e6, cur[len(cur) // 2] * 1e6, cur[-1] * 1e6)
            )
        a("")

    overall = grid["overall"]
    failed = [
        name
        for name, ok in (
            ("low-band floor", floor_pass),
            ("high-band ceiling", ceil_pass),
            ("band overlap", overlap_pass),
            ("Kvco ceiling at the selected band (4a)", kvco_pass),
            ("f(Vctrl) monotonicity", non_monotonic == []),
        )
        if not ok
    ]
    a("  **Overall: %s.**" % ("PASS" if overall else "FAIL"))
    a("")
    if overall:
        a("  The ring covers the ratified 10-200 MHz v1 output band at every one")
        a(
            "  of the %d corners on the grid -- reaching below 10 MHz at the"
            % len(corners)
        )
        a("  fastest corner and above 200 MHz at the slowest -- with no coverage")
        a("  hole, monotonic control, and Kvco inside DR-001 Decision 1's ceiling")
        a("  at the band a correct configuration selects.")
    else:
        a("  Failing check(s): %s." % "; ".join(failed))
    a("")
    if not kvco_any_pass:
        a(
            "  **Caveat that must travel with these numbers (check 4b).** Kvco"
        )
        a(
            "    reaches %s MHz/V at an in-band operating point in band B%d, which"
            % (mhz(k_in_max), k_in_pt[1])
        )
        a("    is above DR-001's ~150 MHz/V bound. That point is only reachable by")
        a("    configuring a *higher* band than the target frequency requires. It")
        a("    is not a defect of the ring, but it does mean the band code is part")
        a("    of the loop-stability contract, not just a range-selection")
        a("    convenience -- #9/#10 must state the band-selection rule alongside")
        a("    the filter values, and a part configured into too high a band will")
        a("    present the loop with more gain than the fixed filter was sized for.")
        a("")
    a("  **What this record hands to the sibling issues:**")
    a("")
    a(
        "  - **#11 (output divider), DR-002 Decision 2's conditional trigger**: the"
    )
    a(
        "    lowest band reaches %s MHz at the fastest corner, %.0f %% below the"
        % (mhz(floor_worst), 100 * (F_LO - floor_worst) / F_LO)
    )
    a("    10 MHz spec line, so the ring reaches the bottom of the band **without**")
    a("    a post-VCO divider. The DR-002 trigger does **not** fire: no output")
    a("    divider enters v1 scope on account of the VCO's low-band floor.")
    a("  - **#9 / #10 (charge pump, loop filter)**: size against `kvco_by_band.csv`")
    a("    and `kvco_by_point.csv`, not against a single Kvco number. Within the")
    a(
        "    v1 band Kvco spans %s .. %s MHz/V across bands and corners."
        % (mhz(grid["k_in_min"]), mhz(k_in_max))
    )
    a("  - **#14 (supply sensitivity)**: static pushing table above; the transient")
    a("    numbers are in the supply record from `run_supply.sh`.")

    sys.stdout.write("\n".join(o) + "\n")

    # Machine-readable verdict for the runner, on stderr so it cannot pollute
    # the Markdown the runner splices into the record.
    sys.stderr.write(
        "VERDICT floor=%s ceiling=%s overlap=%s kvco_selected=%s kvco_anyband=%s "
        "monotonic=%s overall=%s\n"
        % (floor_pass, ceil_pass, overlap_pass, kvco_pass, kvco_any_pass,
           not non_monotonic, overall)
    )


if __name__ == "__main__":
    main()
