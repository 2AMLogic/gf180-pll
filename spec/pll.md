# PLL target specification — v1

- **Status**: **ratified, with amendments** (#1, 2026-09-08), per
  `spec/decision-records/DR-007-spec-review-verdict.md`'s
  `ratify-with-amendments` verdict, applied through this repo's
  spec/DR-ratification-via-PR policy (`2AMLogic/2am#357`, precedented on
  this repo by #148/PR #158): a Builder drafts the ratification as a PR on
  the evidence, and the operator's approval of that PR is the ratifying
  act. **Two rows are carved out of this ratification and remain
  unratified**, per DR-007 Amendment A1: [Lock time](#lock-time) (row 9)
  and [Lock detector](#lock-detector) (row 16) — both rows' own stated
  targets are *contradicted*, not merely unmeasured, by the evidence each
  row's own text already discloses, which is why DR-007 elevated exactly
  these two from footnote to a blocking condition on full ratification.
  Every other row is ratified as stated, including its own
  measured/derived/budget status column. DR-007's remaining amendments
  (A2, A3, A5) are evidence-maturity and traceability follow-ups, not
  additional blocking conditions, and are not applied as edits in this
  revision — see DR-007 and the ratifying PR's description for what each
  amendment's disposition was and why. **A3 has since been discharged** by
  DR-016 (#456) — see the Area-row revision bullet below. Amendment A4 (stale `sim/`
  citations) is partially applied in this revision: the `cp-compliance`,
  `lock-detector`, and `divider-ratio` citations below now point at their
  current `sim/harness`-migrated records; the `vco-tuning-range`
  `20260731-175947-0a12e6c` citation (output band / Kvco / band-selection
  rule) is deliberately **not** updated even though a migrated successor
  exists, because that successor's own printed numbers differ from this
  file's stated values in the last 1–2 significant digits at several rows
  (e.g. floor 6.449→6.451 MHz, ceiling 247.8→247.7 MHz, Kvco
  115.8→115.7 MHz/V) and reconciling every number those rows carry is out
  of this revision's scope — flagged here rather than silently applied;
  see the ratifying PR's description for detail.
- **Date**: 2026-07-31
- **Written by**: Builder agent, issue #55
- **Consumes**: DR-001 (architecture), DR-002 (scope ratification), DR-003
  (VCO band map / Kvco contract), DR-005 (dump-node buffer), DR-006 (loop
  filter values and the Icp trim rule), DR-010 (lock-detector window targets),
  DR-011 (post-supply-step settling), and the `sim/` evidence records each of
  those cites.
- **Revisions to the carved-out rows** (#387, 2026-09-15; row 16 updated
  again by #393, 2026-09-16, and again by #407, 2026-09-16). Row 16's targets
  **T1/T2 are replaced by T1′/T2′** per DR-010 — the original pair could not
  be satisfied simultaneously, as its own [section](#lock-detector) now shows
  with measured numbers — and the [Lock time](#lock-time) section gains a
  second limitation, on re-lock after a mid-operation supply excursion, per
  DR-011. DR-010's decided fix (W = 9.5 µm) is now implemented and
  re-characterized (#393): T1′ is met, but the re-characterization surfaces a
  new finding DR-010's own idealized sizing campaign did not show — **T2′ is
  exceeded** at the same corner it names as binding, by 0–5 %, under the
  realistic full-loop stimulus this in-situ campaign drives with rather than
  the isolated delay chain's ideal voltage step (#401). **DR-013** (#401) then
  decides that gap: T1′ and T2′ keep their numbers and T2′'s reach is **not**
  widened; what changes is that both are measured at the flag rather than at
  the delay chain, and that the window's PVT spread — not its centre — is what
  the fix has to move (#407). **#407** then sizes the miss precisely
  (**[2.02, 2.04) ns**, 1.0–2.0 % over budget) and **DR-014** picks the fix
  mechanism — a fixed test-set trim code, not a bias-referenced delay — with
  implementation and re-characterization scoped onward to **#411**. **#411**
  (2026-09-18) then builds the trimmed cell, sizes the code (four bits, a
  2.7–4.7 % step, on measurement rather than preference), adds the normative
  [Lock-detector window trim-code rule](#lock-detector-window-trim-code-rule)
  as a third normative condition, and re-characterizes the assembled loop under
  it: **T1′ and T2′ are both met**, the observable window holding
  [1.14, 1.16) ns … [1.78, 1.80) ns across the grid at a spread of 1.53–1.58×
  against DR-013 Decision 4's ≤ 1.65×.
  **Neither carved-out row leaves DR-007 Amendment A1's
  carve-out on this revision, and #411 does not change that.** Row 16's T1′/T2′
  contradiction is resolved, but the row carries more than those two targets:
  **T4 and T5 remain uncharacterized below 25 MHz**, and the row now also
  depends on a normative trim rule whose code table is schematic-level and
  mismatch-free — and, per **DR-022** (#501, 2026-09-25), whose code **no
  present bench or tester procedure can select on a packaged part**: every
  quantity `pll_top`'s pads expose has now been measured against the rule's
  internal measurand and none reaches the accuracy the row's own spread figure
  assumes. That is a third reason this row stays carved out, not a reason to
  move it. **DR-022 Amendment A1** (#965, 2026-11-16) refreshes the
  trim-execution subsection's quoted campaign figures onto the re-qualified
  open_pdks `f6eeac7` successor record
  (`20261114-194051-c8750de.md`) — no limit, bound or verdict moves with
  them. Row 9's cold-start question is unchanged, though DR-013
  Decision 7's *hold* on its re-take is released by #411's window landing.
  Lifting the carve-out is a ratification act on evidence that does not exist
  yet, not a consequence of these revisions.
- **Revision to a ratified row** (#456, 2026-09-22, under #442): **[Area](#area)
  (row 15) is amended from ≤ 0.15 mm² to ≤ 0.30 mm² by DR-016.** This is the
  first amendment in this file that *weakens* a ratified target, so the
  standard it was held to is stated here rather than left in the record: the
  draft number was never derived from anything (DR-007 **Amendment A3** — "the
  one `budget` row in the table with no rationale behind the number at all"),
  and the 78.6 % of it that A3 said had "no estimate of any kind" is now four
  committed, DRC-clean, LVS-matched block layouts **measured** off GDS by
  `python3 layout/run_pv.py area` — 0.2733 mm², **1.82×** the draft target, as
  measured when DR-016 was ratified (0.2254 mm², 1.50× today — see the DR-017
  bullet below).
  DR-016's amendment rests on measurement, not on projection: it is set at the
  measured total, explicitly *not* at either of the two bounds that also fail
  0.15 mm² (0.1799 mm² granting every remaining lever its geometric ceiling;
  0.1702 mm² assuming all Metal2 routing is free), because those are estimates
  of a class this repository has now measured delivering 42 % and 66 % of their
  sizing when built (#455, #454). **A3 is thereby discharged** — by
  measurement rather than by the hand-estimate it asked for. No other row moves,
  and the carve-out set (rows 9 and 16) is unchanged.
- **Ratified row held; assembled miss recorded** (#758, 2026-10-15): **[Area](#area)
  (row 15) keeps ≤ 0.30 mm² and is recorded as unmet as assembled by DR-041.**
  The first assembled `pll_top` measures 0.4078 mm² (×2.217 overhead), which
  is the event DR-017 Decision 3 named as grounds to revisit the row. The
  operator ruled to hold the limit and authorize a bounded compaction
  feasibility study (#792); an upward amendment would need a separate record.
  No other row moves.
- **Revision to a ratified row's *evidence*, with the row itself unchanged**
  (#476, 2026-09-23, follow-up to #458): **[Area](#area) (row 15) keeps
  ≤ 0.30 mm², and its measured table is refreshed to the committed GDS by
  DR-017.** Three Metal2 routing-track levers landed after DR-016 was ratified
  — #469 and #473 inside `pfd_cp`, #458 on `divider_chain` — taking the summed
  block footprint 218,631 → **180,307 µm²** (−17.5 %) and the total, after the
  floorplan's ×1.25 top-level overhead, 0.2733 → **0.2254 mm²** (91.1 % →
  **75.1 %** of the row; 1.82× → **1.50×** the draft target). None of those PRs
  refreshed this file, because refreshing DR-016's block-by-block figures is
  the same act as amending the row they sit under; DR-017 is that act.
  **The row is held, not amended down**, and the reason is that its margin is
  defined (DR-016 Decision 2) as covering the one factor nothing has measured —
  §5's ×1.25 multiplier, with no assembled `pll_top` to check it against (#17)
  — and that factor has not changed at all. DR-017 Decision 3 accordingly
  narrows DR-016 Decision 4's re-amendment trigger: a lower row now requires
  the uncertainty itself to shrink (an assembled `pll_top`, or a drawn loop
  filter whose 36,936 µm² stops being a DR-006 calculation), not another
  block-level lever. **No ratified row is relaxed by this revision** — the
  measured total moves further *under* the row, not past it — and no other row
  moves.
- **Supersedes**: nothing. The DRAFT target table that used to live in
  `README.md` was removed by the pre-publication audit (#38, PR #47) and is not
  restored there; this file is where the target spec lives from now on.

---

## How to read this file

Every parameter has:

1. a row in the [summary table](#summary-table), carrying the **v1 target**, a
   mandatory **corner binding**, and a **status** telling you whether the
   number is measured, derived, or a budget with no measurement behind it; and
2. a section further down whose heading is the parameter's stable **anchor** —
   `spec/pll.md#<anchor>` — which is what `sim/` evidence records cite.

Three status words are used, and the distinction is the point of the file:

| Status | Means |
|---|---|
| **measured** | a `sim/` record substantiates this number over a stated corner matrix |
| **derived** | computed from one or more measured records plus stated arithmetic; no single record reports it |
| **budget** | a target with no measurement behind it yet; the verification owed is named in [Verification owed](#verification-owed) |

A **corner binding** names the PVT point (and, where it matters, the band code,
trim code, N, or `f_ref`) at which the parameter is worst. Rows that are
conditions or interface contracts rather than PVT-varying quantities carry an
explicit `n/a` **with a reason** — never a blank.

Three rules in this file are **normative conditions**, not advice: the
[band-selection rule](#band-selection-rule), the
[Icp trim-code rule](#icp-trim-code-rule) and the
[Lock-detector window trim-code rule](#lock-detector-window-trim-code-rule). A
part configured against any one of them is operating outside this
specification, and no row below applies to it.

### Everything here is schematic-level

No layout parasitics, no extracted netlists, no silicon. Every measured number
is a pre-layout simulation result, and extraction (#18) is where most of them
are at risk. Nothing in this repository has been fabricated or measured.

### Who else reads this file

[Consumers](#consumers), near the end of this document, names every repo that
declares a dependency on this block and checks its stated requirements
against the rows above. The structured, machine-readable counterpart —
top cell, port list, netlist/GDS paths, measured area, maturity rung — is
[`manifests/integrator.json`](../manifests/integrator.json).

---

## Summary table

| # | Parameter | v1 target | Corner binding | Status |
|---|---|---|---|---|
| 1 | [Output band](#output-band) | static-code ceiling 166 MHz — one static band code held across the PVT box reaches up to 166 MHz, but not continuously below it (gaps listed in the Output band conditions; DR-038 Decision 4); 10 – 200 MHz only as a per-operating-point envelope (amended by DR-038, **proposed** — pending ratification; was 10 – 200 MHz, continuous) | floor `all-fast`/125 °C/2.97 V (6.449 MHz, 36 % below the line); ceiling `all-slow`/−40 °C/3.63 V (247.8 MHz, 24 % above) | **measured** |
| 2 | [Reference input](#reference-input) | 1 – 25 MHz, CMOS square wave, rising-edge triggered, duty 30–70 % | n/a — interface contract; the electrical limits are conditions on the driving system, not PVT-varying outputs | **open-loop sweep (DR-045, #680, 2026-12-21) — levels measured at 44 of 45 corners, edge rate and duty at all 45**; all 288 declared points of `sim/reference-input-contract` were executed on the batch executor: 44 of 45 PVT corners pass both acceptance bounds the record takes from the spec: 1 ns on the reference-induced shift **alone** (not a showing that the Lock criterion is met, because the loop's own settled static phase is a separate, unsummed term that already exceeds 1 ns) and 1 % of `d_ref` for duty and the `d_fb` control. The manifest's own `d_ref ≥ 0` and 288-point checks are separate, and both fail. In the 25 MHz open-loop test, 0.2·VDD–0.8·VDD levels shift the sampled instant at 44 corners by 0.0035 to 0.0185 ns; over all 45, the 5.00 ns (10–90 %) edge shifts it by -0.2538 to 0.3315 ns and 30 % / 70 % duty by 0.0000 ns / 0.0000 ns, against the 5 ps resolution floor at every corner. 2 of the 288 executed points are **unmeasured** at `fs_125c_3.30v` (`wlevel` and `wworst`: the `UP` latch's DC solution starts high there, so `UP` rises only twice in the window and the deck's fixed `rise=3` index finds nothing to time. A local two-point re-run with `UP`/`DN` pinned low, a diagnostic and not record evidence, gives `d_ref` +388.3 ps and +4.5 ps (shifts of +0.0062 ns and -0.3777 ns, inside the 1 ns bound)). **Two measured misses are on the record's face**: with all three limits applied, `d_ref` is negative at 7 of the 9 `fs` corners (-218.7 … -4.4 ps), violating the manifest's `d_ref ≥ 0` guard. That guard is a deck sanity check and not a spec limit: the sign follows from timing at mid-rail, and the shifts of both signs are inside the graded 1 ns bound. At 125 °C it is +26.5 ps at 2.97 V and unmeasured at 3.30 V. Separately, measured against its ideal-reference value, the detector gain at a legal slow-edge reference is 0.5724 … 0.6658× at the 3 failing pairs and 1.0280 … 1.1650× at the 3 passing ones — 3 of 6 gain checks outside ±20 % (record `sim/reference-input-contract/records/20261221-053627-de47ed5.md`). The shift bound is at nominal skew only (`sw_stat_mismatch = 0`, no mismatch allowance), and the charge resolution behind the `kd` ratios is not established, so neither the failing nor the passing gain checks are an established gain result (DR-045 Decision 2). The cell's text before that record, kept as history: **budget** (levels, edge rate **and** duty — duty is argued from `design/pfd.sch`, not measured); range is **measured** as an operating condition of rows 8/9. The sweep that would discharge all three is declared and unmeasured at `sim/reference-input-contract`, owed from #499 — and blocked on an aligned simulator rather than on compute, because the batch job image's ngspice-42 does not converge on the variant carrying the binding 5.00 ns edge (DR-035); DR-019 re-points that obligation off closed issue #12 and restates the reference-source-quality exclusion with its owner. The exclusion's own `20·log₁₀(N)` transfer figure is, since DR-027 (#509), **measured** — 15.529 … 16.366 dB against the stated 15.563 dB at N = 6, `sim/reference-phase-transfer/records/20260925-080736-b722f33.md`, 5/5 PASS — so the exclusion is now backed by a measurement rather than by theory; the *numeric reference-jitter limit* it still does not state remains unowned, and needs a closed-loop reference-noise methodology this repository does not have — the random-jitter bound that closed #520 covers the block's own generators, not a reference spectrum pushed through the loop. The executor note retains build details for six separate pilot jobs and 0 of 288 grid jobs. The grid build date and image were observed at minting. Both store manifests are lost, and 15 replayed grid points pre-date the pilot. [Executor note](../sim/BATCH-EXECUTOR-IDENTITY-2026-12-21.md) |
| 3 | [Multiplication ratio](#multiplication-ratio) | N = 4 – 64, every integer, static configuration | retiming setup `ss`/125 °C/2.97 V at N = 64, 200 MHz (6.1 % of a VCO period) | **measured** |
| 4 | [Integrated RMS jitter](#integrated-rms-jitter) | **not spec'd** — derived-only (DR-002 Decision 5) | n/a — deliberately unspecified; see the section for why this is visible rather than silent | **n/a** |
| 5 | [Period jitter](#period-jitter) | ≤ 1.0 % of the output period, RMS, **conditional on ≤ 20 mV pp `vdd_vco` ripple** | `all-slow`/−40 °C/2.97 V, band 5 (2.51 % RMS at 100 mV pp ripple, open-loop); closed-loop deterministic jitter measured at all 45 mandated PVT corners, 0.0508–0.2691 % RMS, PASS at every corner (`sim/period-jitter/`, #13); and at the 200 MHz top of the band, 0.0628–0.3825 % RMS at all 45, PASS at every corner (`sim/period-jitter-band-top/`, record `20261129-120623-f196fea`, #503) | **measured** (sensitivity, and the closed-loop **deterministic** half at 45/45 at 150 MHz and at 45/45 at the 200 MHz band top); **derived** (the ripple condition); the **random (noise-driven) half is bounded, not measured, over its full scope: ≤ 0.3388 % RMS at every one of the 45 mandated PVT corners** (upper bound, against the 0.50 % the ripple derivation leaves for it — `sim/period-jitter/random-bound/`, DR-032, every generator in `vco` and the loop-filter resistor, ≤ 0.338 % RMS on its own; `sim/period-jitter/in-band-bound/`, DR-033, the charge pump, PFD, divider and lock detector, ≤ 0.0249 % RMS on its own, 15.8× inside the margin DR-032 leaves; the two in quadrature is the figure quoted here). No *estimate* of the random half exists — the ISF route's ingredients are built (DR-030, DR-031) but not assembled, and the bound does not need them. **Ideal reference only:** a legal slow-edge reference's effect on detector gain `kd`, and so on this line, is not established (no record bounds it); the sampled-instant shift bound is nominal-skew only (DR-045 Decision 2, #499). |
| 6 | [Phase noise](#phase-noise) | **not spec'd** — derived-only (DR-002 Decision 5) | n/a — deliberately unspecified | **n/a** |
| 7 | [Reference spur](#reference-spur) | ≤ −55 dBc | **directly measured at 200 MHz, 2026-11-22**: worst −49.69 dBc (`sf`/−40 °C/3.30 V) over the mandated 45 points, 34 pass / 11 miss the line (record `sim/reference-spur-band-top/records/20261122-174251-f9f5a7c.md`, batch backend, ngspice-47/`f6eeac7`, DR-028 quarantine applies); earlier 150 MHz measurement worst −57.0 dBc (`sf`/−40 °C/2.97 V), i.e. −54.5 dBc scaled to 200 MHz; derived worst case −61 dBc at 200 MHz, or **−55.7 dBc** once DR-018's corner-combined statistical charge terms are folded into the same derivation and re-priced at that campaign's full 21-point corner axis (DR-034; it was −56.6 dBc at the superseded 3-point axis), against **−66.6 dBc** for the systematic-only stack a mismatch-off measurement is comparable with (DR-024) | **measured directly at the binding 200 MHz** — the mandated 45-point campaign ran 2026-11-22 on the batch backend (`sim/reference-spur-band-top/records/20261122-174251-f9f5a7c.md`, ngspice-47/open_pdks `f6eeac7`): worst **−49.69 dBc** at `sf`/−40 °C/3.30 V, 34 of 45 points clear the line and **11 miss it**, so the row's limit is **not met**; the 150 MHz measurement and the derivation stack stand as context, with DR-028's cross-version quarantine and the documented ngspice-46→47p1 shift as the version caveat — see [Verification owed](#verification-owed). **Ideal reference only:** a legal slow-edge reference's effect on detector gain `kd`, and so on this line, is not established (no record bounds it); the sampled-instant shift bound is nominal-skew only (DR-045 Decision 2, #499). |
| 8 | [Loop bandwidth](#loop-bandwidth) | f_c = 26 – 430 kHz over the ratified space, with `f_c < f_ref/10` as a hard ceiling | min 25.96 kHz at f_ref = 1 MHz / 4 legs; max 429.5 kHz at f_ref = 25 MHz / 1 leg; worst realized ratio `f_ref/13` | **measured** **Ideal reference only:** this line depends on the loop gain, which the detector gain `kd` scales; a legal slow-edge reference's effect on `kd` is not established (DR-045 Decision 2, #499). |
| 8a | [Phase margin](#phase-margin) | ≥ 45° everywhere in the contracted space | 47.4° at f_ref = 1 MHz, 4 legs (the tightest cell of the trim rule) | **measured** **Ideal reference only:** this line depends on the loop gain, which the detector gain `kd` scales; a legal slow-edge reference's effect on `kd` is not established (DR-045 Decision 2, #499). |
| 9 | [Lock time](#lock-time) | < 100 µs to the stated [lock criterion](#lock-time). **The < 20 µs stretch is dropped** | 71 µs at f_ref = 1 MHz under the trim rule; structural floor 43 µs. **The criterion this time is measured *to* is not met at 1 of the 45 mandated corners at the configuration the [band-selection rule](#band-selection-rule) selects, with a second corner owed** — the static-phase half settles at 1.049 ns at `typical`/−40 °C/3.63 V against the ratified ≤ 1 ns (DR-012), so at that corner there is no instant for a lock time to be measured to. The 1.227 ns at `ff`/27 °C/3.63 V is measured at **band 6**, which is not the band the rule selects there (DR-025); the rule-selected band-5 cell is unrun, so that corner is neither cleared nor confirmed and the count returns to 2 of 45 if it misses | **measured** (small-signal settling); **budget** (cold-start, owed to #163); target **not met** at 1/45 corners because the criterion itself is not reached there, with a 2nd corner's rule-selected configuration owed (DR-025, #511) **Ideal reference only:** this line depends on the loop gain, which the detector gain `kd` scales; a legal slow-edge reference's effect on `kd` is not established (DR-045 Decision 2, #499). |
| 10 | [Power](#power) | < 5 mW at 100 MHz, all domains, locked | `all-fast`/125 °C/3.63 V — derived total ≈ 1.98 mW | **derived** |
| 11 | [Standby current](#standby-current) | **no power-down mode in v1** — the block is always-on whenever its rails are up | n/a — no standby state exists to bind a corner to | **waived, with rationale** |
| 12 | [Supply sensitivity](#supply-sensitivity) | `vdd_vco` ripple ≤ 20 mV pp (100 kHz – 100 MHz); DC rail excursion over the full 2.97–3.63 V range (0.66 V) must consume ≤ 1.2 V of the Vctrl window (DR-037, awaiting two-key ratification; was 0.6 V, which priced a 0.33 V half-excursion) | pushing worst −50.7 %/V at `ss`/−40 °C, band 4 (−52.3 %/V on the coarser tuning-range grid). **Budget 2's consumption is measured on the closed loop at all 45 mandated points and the 1.2 V budget (DR-037, proposed; binding on ratification) is met at all 15 (bundle, temperature) cells**: 0.385 … 0.846 V consumed over the full 0.66 V rail, worst `ss`/−40 °C at **0.846 V** = 0.71× the budget (DR-021 measured it; DR-037 re-derived the budget). Against the superseded 0.6 V figure the same measurement was a miss at **9 of the 15** cells, worst 1.41× — that miss stays recorded as an artefact of a figure that priced half the excursion. It is not an anomaly — it matches what each cell's selected band requires, from the open-loop `f(Vctrl, vdd)` table, to within 5.7 mV at every cell — and the consequence the budget guards (band plan re-cut) is **not** observed: no point leaves the measured 0.9–2.7 V window, by 53 mV at the tightest. **The quantity that must not erode is the 53 mV window margin** (DR-037 Decision 4). The 0.6 V figure's derivation priced a ±0.33 V excursion where the row specified 0.66 V; DR-037 proposes the full range as governing, per the operator ruling on #525 | **measured** (pushing; and, since DR-021, Budget 2's consumption); **derived** (the two budget *values*; Budget 2's 1.2 V by DR-037); Budget 2 **met** at 15/15 cells at the re-derived 1.2 V (DR-037, proposed; binding on ratification) (**not met** at 9/15 against the superseded 0.6 V) |
| 13 | [Output duty cycle](#output-duty-cycle) | 45 – 55 % at `CLK`, over the whole band and all corners | measured 44.375 – 50.696 % (90 points); worst `fs`/27 °C/3.63 V at the `lo` edge (band 0, Vctrl 0.9 V) — the bottom-of-band binding condition the design basis predicted | **measured** (90 points, loaded); target **not met** at 7/90 points, all at the `lo` edge |
| 14 | [Output levels and drive](#output-levels-and-drive) | rail-to-rail CMOS on `vdd_vco`: V_OH ≥ 0.9·VDD_VCO, V_OL ≤ 0.1·VDD_VCO into ≤ 50 fF external load | measured V_OH 1.006 – 1.044·VDD_VCO, V_OL −0.040 … −0.006·VDD_VCO into a 50 fF load, at every one of 90 points | **measured** (90 points); target **met** at every point |
| 15 | [Area](#area) | ≤ **0.30 mm²** total — **amended by DR-016** from the draft ≤ 0.15 mm², which was never derived from anything (DR-007 Amendment A3) and is *measured* to be unreachable, and **held** at that value by **DR-017** on a floor re-measured 17.5 % lower. The drawn blocks sum to 0.1803 mm², 0.2254 mm² after the floorplan's ×1.25 top-level overhead, **1.50×** that draft target; assuming *all* Metal2 routing is free still gives 0.1702 mm² (1.13×), and every remaining named lever is above that bound. 57.2 % of what a 0.15 mm² row allowed is consumed by two terms no layout lever touches: the loop filter (capacitance-set by DR-006) and `vco_block`'s guard-ring/tap spacing. The row is the measured total *as DR-016 measured it* plus margin sized to the one unmeasured factor in it (it now holds for a top-level overhead up to ×1.664) — **not** an allowance for block growth. It did not move with the three levers that have landed since (#469, #458, #473): per DR-017 Decision 3, a downward re-amendment now needs the *uncertainty* to shrink — an assembled `pll_top` (#17), or a drawn loop filter — not another block-level lever | n/a — drawn area is not a PVT quantity; the *capacitance* it buys is (C1 = 107.1 … 133 pF over corners) | **measured** (the four drawn blocks, off committed DRC/LVS-clean GDS via `python3 layout/run_pv.py area`); **derived** (the loop filter — DR-006's measured device area ×1.15; it has no layout); **budget** (the ×1.25 top-level overhead — no assembled `pll_top` GDS exists, #17). Target **UNMET as assembled** (DR-041): the assembled `pll_top` measures 0.4078 mm² against the held ≤ 0.30 mm² row; the 0.2254 mm² block-sum estimate does not satisfy it |
| 16 | [Lock detector](#lock-detector) | digital `lock` output; assert window within **1 … 2 ns** of phase error — i.e. ≥ the ratified Lock criterion and ≤ 2× it — at every PVT point (T1′/T2′, DR-010), **measured at the flag** (the largest phase error for which `lock` asserts and stays asserted through the assembled detector loop) rather than at the bare delay chain (DR-013 Decision 1); hysteresis ≥ 25 % of the assert window; no chatter. Conditioned on the [Lock-detector window trim-code rule](#lock-detector-window-trim-code-rule) | **T1′ and T2′ are both met**, at the trimmed `delaywin_3v3` (DR-014, #411) with each part at the code the trim rule selects: window edge **[1.14, 1.16) ns** at `fs`/−40 °C/3.63 V (code 6, **+14 … +16 %** above the 1 ns lower edge) and **[1.78, 1.80) ns** at `ss`/125 °C/2.97 V (code 3, **10.0 … 11.0 % below** the 2 ns upper edge), each resolved to 0.02 ns at the corner it binds at. The observable's PVT spread is **1.53 … 1.58×** (≤ 1.62× as a resolution-independent bound), against DR-013 Decision 4's **≤ 1.65×** and **1.91–1.96×** for the untrimmed cell, whose edge sat at [2.02, 2.04) ns — 1.0–2.0 % past budget. Behaviour is unchanged by the trim: 0 of 205 points fail the four-check acceptance, no large static phase error and no frequency error asserted anywhere, worst deassert latency 5.63 ns. **An untrimmed part is outside this specification** — the spread at any one fixed code is 1.977–1.988× and no code holds the band. **That conditionality is not yet dischargeable on silicon** (DR-022, #501): the trim rule's measurand is internal, every quantity `pll_top`'s pads expose has now been measured against it and none selects the code to the accuracy this row's own spread figure assumes, so the rule is executable only in simulation — see [Executing the rule at test](#executing-the-rule-at-test--the-rule-is-normative-and-on-this-die-it-is-executable-only-in-simulation) | **measured** (205-point in-situ re-characterization, clean tree, plus a 1872-point code map); targets **met** (T1′/T2′), conditional on a trim rule with **no executable route on this die** (DR-022); **T4/T5 below 25 MHz still uncharacterized** |
| 17 | [Kvco](#kvco) | ≤ 150 MHz/V at every legal operating point under the [band-selection rule](#band-selection-rule) | 115.8 MHz/V at `all-fast`/27 °C/2.97 V, band 6, Vctrl 1.54 V (target 200 MHz) | **measured** |
| 18 | [Supply range](#supply-range) | 3.3 V ± 10 % (2.97 – 3.63 V), `nfet_03v3`/`pfet_03v3` only; three domains | n/a — the supply axis is the *independent* variable of every other row's corner binding | **measured** as a swept axis on every campaign |

Rows 4 and 6 are deliberately empty targets. They are listed rather than
omitted so that the omission is visible and attributable to DR-002 Decision 5,
which is exactly what a reader auditing this table for missing lines needs.

---

# Normative conditions

These two rules are part of the specification. Every number in the summary
table is stated under both of them; a part configured against either is outside
spec, and the failure mode in both cases looks like marginal stability rather
than like a configuration error.

## Band-selection rule

**A system targeting output frequency `f` must configure the lowest 3-bit band
code that reaches `f`.**

**"Reaches `f`" is evaluated over DR-003 Decision 5's measured 0.9 – 2.7 V
control-voltage window**: a band reaches `f` when its f(Vctrl) curve brackets
`f` at some Vctrl in 0.9 – 2.7 V, at the PVT point being configured. The
0.9 – 2.4 V window DR-001 Decision 2 *predicted* is superseded for this
purpose and is not an alternative reading (DR-036, proposed). Over the measured window
the rule has an answer at all 15 (bundle, temperature) cells measured at
100 MHz; over the predicted window it has none at 4 of them. The two windows
select different codes where both have an answer (`ff`/27 °C, 100 MHz: band 5
over 0.9 – 2.7 V, band 6 over 0.9 – 2.4 V).

Source: DR-003 Decision 4 (the rule) and Decision 5 (the window), named as
the rule's window by DR-036 (proposed; binding on ratification); from `sim/vco-tuning-range/records/20260731-175947-0a12e6c.md`
(checks 4a / 4b).

Why it is normative rather than advisory: `Kvco ∝ f_osc` *within* a band, so two
band codes that both reach the same output frequency do not present the same
gain to the loop. The higher code reaches `f` near the bottom of its Vctrl
range, where its Kvco is already large.

| Band choice | Worst Kvco inside 10–200 MHz | Against DR-001's ~150 MHz/V fixed-filter bound |
|---|---|---|
| Lowest band that reaches the target (this rule) | **115.8 MHz/V** (`all-fast`/27 °C/2.97 V, B6 @ 1.54 V) | **inside** |
| Any band that reaches the target (adversarial) | **154.3 MHz/V** (`all-fast`/27 °C/3.30 V, B7 @ 0.9 V) | **over** |

Band select is a **static configuration input** in v1 — there is no
auto-calibration FSM (DR-001 Decision 2). A part programmed into the wrong band
therefore costs loop margin as well as range, and nothing on-chip corrects it.

## Icp trim-code rule

**The 2-bit charge-pump current trim must be set from the reference frequency,
per the table below.** It is not a discretionary margin knob; it is the
mechanism that adapts the one fixed passive filter across the ratified 25:1
reference range.

Source: DR-006 Decision 5, from `sim/loop-dynamics/records/20260731-202550-82af5a9.md`
(section 6).

| f_ref | Required Icp trim (unit legs) | Worst phase margin at that code | Realized f_c | Small-signal 1 % settling | Other codes that also pass |
|---|---|---|---|---|---|
| 1 MHz | **4** | 47.4° | 25.96 – 73.8 kHz | 71 µs | none |
| 2 MHz | **4** | 60.4° | 45.21 – 154.4 kHz | 52 µs | 2, 3 |
| 4 MHz | **3** | 66.7° | 64.97 – 227.7 kHz | 54 µs | 1, 2, 4 |
| 8 MHz | **2** | 66.6° | 85.04 – 297.8 kHz | 55 µs | 1, 3, 4 |
| 16 MHz | **1** | 66.6° | 89.9 – 297.8 kHz | 55 µs | 2, 3 |
| 25 MHz | **1** | 60.0° | 135.9 – 429.5 kHz | 56 µs | 2 |

Unit-leg currents are 1.68–1.80 / 3.36–3.60 / 5.04–5.41 / 6.71–7.21 µA for
codes 00/01/10/11 across all 45 PVT corners
(`sim/cp-compliance/records/20260801-190821-734f483.md`, the `sim/harness`-
migrated successor to `20260731-194124-afa338c.md`, reproducing the same
range — DR-007 Amendment A4); the nominal code is 10 (three legs, ≈5.2 µA).

Reference frequencies between the decades above take the code of the **nearest
tabulated f_ref at or below** them; 105 of the 140 measured (f_ref, N, code)
cells pass both stability criteria unconditionally, and every one of the 35
failures is a code away from this rule, never a corner of a correctly
configured part.

## Lock-detector window trim-code rule

**The lock detector's 4-bit window trim (`LDT3:LDT0`) must be set, once per
part at test, from the part's own measured comparator-window delay at a fixed
reference condition.** It is not a discretionary margin knob and it is not a
per-application setting; it is the mechanism that holds the flag's assert
window inside the two-sided [T1′/T2′ band](#lock-detector) across the process
distribution.

Source: DR-014 (mechanism) and #411 (bit count, step, code table), from
`sim/lock-window-trim/records/20260917-185928-8adff3d.md` (1872 points, clean
tree).

**The rule.** Measure `t_win` — the `ERR → ERRD` propagation delay of
`delaywin_3v3`, a 1–2 ns quantity — at **27 °C and nominal supply (3.30 V)**,
and program the code whose `t_win` at that condition is **nearest 1.343 ns**.
"Nearest" is in the logarithmic sense, because the window's error budget is
multiplicative. The target is derived, not chosen: it is the band's own
geometric centre (√2 = 1.414 ns), divided by the measured 1.037× ratio between
the flag's observable window and the bare chain delay, times the measured
0.985 ratio between the reference condition and a bundle's geometric mean over
its own PVT box.

The reference condition is **one static measurement at one PVT point**, which
is what a production tester can hold. Nothing on-chip performs it: there is no
counter, no comparator and no state machine reading this code back, and
DR-002 Decision 4's "passive monitor, no band-search or self-calibration
hardware" boundary is unchanged by it. This is the same shape of rule as the
[Icp trim-code rule](#icp-trim-code-rule) above — *set from a fixed, known
condition*.

**What the rule selects, per simulated corner bundle**, and what the window
then does over that bundle's own nine voltage/temperature points:

| Corner bundle | Code | `LDT3:LDT0` | `t_win` at the reference condition | `t_win` over that bundle's PVT box | Codes left below / above |
|---|---|---|---|---|---|
| `ss`, `all-slow` | **3** | 0011 | 1.356 ns | 1.122 … 1.726 ns | 3 / 12 |
| `fs` | **6** | 0110 | 1.327 ns | 1.106 … 1.676 ns | 6 / 9 |
| `typical`, `sf`, and the six passive-only bundles | **7** | 0111 | 1.357–1.358 ns | 1.135 … 1.710 ns | 7 / 8 |
| `ff`, `all-fast` | **11** | 1011 | 1.363 ns | 1.152 … 1.694 ns | 11 / 4 |

That table is **illustrative, not normative** — a real part is not one of
thirteen simulated bundles. What is normative is the measurement and the
"nearest 1.343 ns" rule above; the table is what the rule produces when it is
applied to the bundles the PVT grid actually contains, and it is here so a
reader can see that the code range is well centred (the slowest bundle still
has 3 codes below it, the fastest 4 above) rather than running out at either
end.

**A part left untrimmed is outside this specification, and no single code
substitutes for the rule.** Measured over all sixteen codes: the window's PVT
spread with one fixed code is **1.977 … 1.988×** at *every* code — against a
band only 2× wide, that leaves at most ≈1 % of joint slack, and no code
actually holds it. The two closest both miss: code 6 falls to **0.9746 ns** at
`all-fast`/−40 °C/3.63 V (below the 1 ns T1′ edge) and code 7 reaches
**2.0029 ns** at `ss`/125 °C/2.97 V (above the 2 ns T2′ edge). With the rule
applied the same grid holds **1.106 … 1.726 ns**, a spread of **1.561×**.

**Step size and range**, measured rather than specified in advance
(DR-014 Decision 3 left both to this campaign): one code step is
**2.7–4.7 %** of window and the full 0 → 15 range is **1.69×**, against the
**1.31×** reference-condition spread between the fastest and slowest bundle.
The code-to-window map is **monotonic at every one of the 13 corner bundles**
— 0 of 195 adjacent steps non-monotonic — which is a property of the cell's
weighted switches and is checked per corner rather than assumed; see
`design/README.md`'s window-trim section for why an *un*weighted switch breaks
it.

### Executing the rule at test — the rule is normative, and on this die it is executable only in simulation

**DR-022 (#501).** The rule above says what code a part must carry. It does
not, and until DR-022 could not, say how anyone finds that code on a packaged
part. `t_win` is an internal node pair: neither `ERR` nor `ERRD` is a port of
`design/netlist/pll_top.spice`, and the quantity the pads *do* expose — the
flag's assert window, defined (DR-013 Decision 1) as the largest phase error
at the PFD inputs for which `LOCK` holds — is not one a bench can impose
either, because `FB` is an output of this block and no pad pair can be driven
to a known static phase offset.

**How accurate a substitute would have to be**, derived from this section's
own numbers at the measured 2.7–4.7 % trim step:

| Tier | What it protects | Tolerance on the selected code |
|---|---|---|
| **A** | the ratified [1, 2] ns T1′/T2′ band (+10.6 % / +13.7 % of margin under the rule) | never more than **2 codes low**, never more than **3 codes high** |
| **B** | DR-013 Decision 4's ≤ 1.65× spread, against the rule's own 1.610× continuous-population figure | **zero** — 2.48 % of allowance is left, and one code of bundle-dependent error costs two steps |

Tier B is the binding one, and it leaves no room: the rule's own rounding has
already spent all but 0.53 of a trim step of the spread allowance.

**What the pads can actually do**, measured over the full 13-bundle grid in
`sim/lock-window-proxy/records/20261114-194051-c8750de.md` (figures refreshed
2026-11-16 under **DR-022 Amendment A1**, off the superseded
`20260925-050022-6d57802.md` record the re-qualified campaign replaced) —
every candidate `pll_top`'s
pad list offers, each calibrated at one bundle and scored at the other twelve,
against a no-measurement control:

- **The free-running ring period at `CLK` is worse than not trimming at all** —
  2.434× spread against the untrimmed control's 1.984×, out of band at both
  edges, worst code error 8 of 16. Two measured reasons: the starved ring is
  biased through `ppolyf_u_3k` resistors (DR-009), so `res_ff`/`res_ss` move
  its period ∓27 % while `t_win` — all-MOS — does not move at all; and across
  the MOS axis its sign is inverted, the ring running 6 % *faster* at `ss`
  where the window is 16 % *slower*. Both ring operating points behave
  identically, so this is the topology, not the read point.
- **The `CLK`→`DIVOUT` pad-to-pad skew is the best candidate and is still not
  sufficient.** It leaves a 1.134× residual on the window's 1.316× process
  spread and holds the band at all 117 points, but at **1.670×** grid spread
  (1.72 … 1.75× continuous — the grid spread with one whole trim step of
  un-applied rounding added, per DR-022's derivation method) it fails Tier B,
  and its worst code error of +2, though now *inside* Tier A's derived +3
  bound, is not saved by that: Tier B needs a worst code error of exactly
  zero, so +2 still misses the rule's code at some bundles — the band survives
  on where this grid's thirteen bundles sit, not on a property of the
  selector. `CLK`→`FB` is worse (2.036×) and no longer holds the band at all
  (out of band somewhere; twin_max 2.191 ns).

**Therefore**, and this is the normative part of this subsection:

1. **The rule is executable only in simulation on this die.** A part built
   from this netlist is **characterized at a recorded trim code**, not
   trimmed-to-rule at test. The code is a configuration of every measurement
   taken from the part and must be reported with it.
2. **No `spec/` row may be graded as met on the strength of a pad-referred
   code selection.** The `CLK`→`DIVOUT` skew is a characterization aid, not a
   trim procedure.
3. **The [Lock detector](#lock-detector) row's T1′/T2′ verdict is conditional
   on a trim no present bench or tester procedure can select** to the accuracy
   that row's own 1.53–1.58× spread figure assumes.
4. **A precondition on all of it, now met**: `pll_top` used to leave `LDT3`
   unconnected (#515), so only 8 of the 16 codes were reachable on the
   assembled part — and the table above selects code 11 for `ff`/`all-fast`.
   **DR-026 connects it**: the `XLD` instance wires `LDT3` through to the
   top-level port, all 16 codes are reachable, and
   `design/lib/check-port-connectivity.sh` fails CI if any committed netlist
   again declares a port nothing inside the subcircuit connects to. Removing
   that obstacle validated no route; it only stopped one from being defeated
   before it was tried.

**Of the two routes DR-022 named, one has now been measured and does not
work.** DR-029 (#527) characterizes the **symmetric `REF` phase-step
bisection** — step `REF`'s phase by a signed Δ with the loop locked, bisect Δ
in both directions for the thresholds at which `LOCK` drops, and take their
mean as the flag window with the loop's static offset cancelled. The deassert
*is* observable at the pad, promptly and unambiguously, at `pll_top` rather
than through a block-level loop. But **the threshold in Δ is not `t_flag`**:
the flag window is a per-reference-cycle *charge balance* in the detector's
`VWIN` integrator, while a step threshold is a *stored-charge* question —
`LOCK` drops only if the discharge integrated over the handful of cycles before
the loop absorbs the step exceeds `C_VWIN·(V_rail − V_TL)`. The step threshold
therefore exceeds the flag window by an additive time set by the integrator's
capacitance, the Schmitt trigger's falling threshold, the discharge device and
the loop's own bandwidth — **four quantities, none of them the delay chain the
trim moves, each with its own corner dependence** — so no fixed factor removes
it. Measured at the rule's reference condition (`typical`/27 °C/3.30 V, at the
rule's own code 7): the threshold is **2.200 ± 0.200 ns** against a flag window
committed evidence puts at **1.3769 … 1.4529 ns** — **+55.5 %**, which at the
measured 50.4 ps per trim code is **−12.6 codes** of selection error on a 16-code
trim. Both tiers **FAIL**, and by a margin no ladder resolution can reach: the
discrepancy is 3.7× the measurement's own bracket and 19× the reference
interval's width.

The obstacle generalizes past this particular stimulus, which is why DR-029
closes the route rather than deferring it. The flag's measurand is a
**sustained** phase error; a locked loop holds exactly its own `φ_ss` and
corrects everything else, `FB` is an output with no drive path, and so every
`REF`-side stimulus is a transient whose effect on the flag is governed by the
integrator's stored charge and the loop's correction speed. A phase ramp is no
escape (an integrating filter's steady-state phase error to a frequency offset
is zero), and eliminating the additive term with a second measurement would be
a fit against a model whose four terms vary independently — which Tier B leaves
no allowance for.

**The successor is therefore DR-022's second route**: exposing `ERR`/`ERRD`
through matched observation buffers onto two of the free digital-test-output
slots, making `t_win` a pad-to-pad edge difference with the buffers' own delays
cancelling to first order. That is a `design/` change and **still needs its own
decision record first**; neither DR-022 nor DR-029 authorizes it. What DR-029
adds to its case is that the cheaper route is not merely uncharacterized — it
is measured, and it fails on what it measures rather than on how precisely it
measures it.

---

# Parameters

## Output band

**Target (amended by DR-038, `proposed` — pending the two-key ratification;
until then the ratified wording is "10 – 200 MHz, continuous, at every PVT
corner"): the ring reaches 10 – 200 MHz at every PVT corner *when the band code
may be re-selected per operating point* (the envelope claim, unchanged), but
the part promises only up to 166 MHz for a system that programs ONE static
band code and holds it across the full −40 … 125 °C × 2.97 – 3.63 V box in any
MOS bundle.**

The band code is a static input (DR-001 Decision 2) and nothing on-chip
re-selects it. Re-derived from the committed VCO record by
`sim/vco-tuning-range/testbench/static_band_coverage.py`: a code holds a
frequency across a bundle's 9 temperature × supply points only inside
[max band floor, min band ceiling]. Four of the five MOS bundles have no single
code that reaches 200 MHz (`ff` does: band 7), and the highest frequency below
the 200 MHz line that one static code holds in **every** bundle is **166.3 MHz**
(band 6, `ff`/−40 °C/3.63 V ceiling), stated as 166 MHz. Between 166.3 and
225.4 MHz no static code is held in every bundle. The route back to the full
10 – 200 MHz range for a static-configuration part is v2 auto-calibration
(DR-003, out of v1 scope). No measured number below moves: the table that
follows is the unchanged VCO characterization.

The v1 output band is covered by the ring's own eight overlapping bands with no
post-VCO output divider (DR-002 Decision 2; the divider trigger did not fire).

| Edge | Binding corner | Measured | Margin |
|---|---|---|---|
| Floor — B0 must reach **down** to 10 MHz | `all-fast` / 125 °C / 2.97 V | 6.449 MHz | 36 % below the line |
| Ceiling — B7 must reach **up** to 200 MHz | `all-slow` / −40 °C / 3.63 V | 247.8 MHz | 24 % above the line |
| No coverage hole | `ss` / 125 °C / 3.63 V | worst adjacent-band overlap ratio 1.267 (27 %) | overlaps at all 63 corners |
| Monotonic control | — | 0 non-monotonic curves of 504 | — |

Conditions:

- the [band-selection rule](#band-selection-rule) applies at every frequency in
  the band;
- the 166 MHz static-code figure is not a statement that every lower frequency
  is held by one code either: the same script lists the frequencies below
  166 MHz that no single static code holds in every bundle (12.5 – 14.5,
  21.0 – 24.4, 34.0 – 43.7, 57.2 – 75.7 and 94.4 – 133.4 MHz); there the
  band code must be re-selected as temperature and supply move (DR-038);
- Vctrl operating window **0.9 – 2.7 V** (DR-003 Decision 5);
- 5-stage ring, and there is no fallback stage count — 3 stages does not start
  at the fast corner and floors 14 % above 10 MHz, 7 stages tops out 9 % short
  of 200 MHz at the slow corner (DR-003 Decision 2).

**The 400 MHz stretch is out of v1 scope** (DR-002 Decision 2) and is *not*
merely unbudgeted: above 200 MHz the extracted Kvco reaches 206 MHz/V, past the
fixed filter's bound, so the stretch needs a filter re-design or a finer band
map — not just more Vctrl.

Evidence: `sim/vco-tuning-range/records/20260731-175947-0a12e6c.md` (3528
points: 7 corner bundles × 3 temperatures × 3 supplies × 8 bands × 7 control
voltages; passive axes swept deliberately).

## Reference input

**Target: 1 – 25 MHz.** The 32 kHz mode is stretch-only and formally deferred
out of v1 (DR-002 Decision 1) — it is not a target design margin has to reach,
and it collides with three other rows as drafted (multiplier range, area, lock
time).

The electrical limits below apply to the driving system. DR-045 tested the
waveform at 25 MHz in open loop over the 2.97/3.30/3.63 V supplies, with
10–90 % edge times and duty measured between mid-rail crossings. Closed-loop
lock and phase under those drives remain open under #499.

| Item | v1 requirement | Basis |
|---|---|---|
| Waveform | CMOS square wave into `REF`, referenced to the `vdd_ref` domain | design intent |
| Levels | V_IL ≤ 0.2·VDD, V_IH ≥ 0.8·VDD | **measured at 44 of 45 corners (DR-045)** — V_IL/V_IH at 0.2·VDD/0.8·VDD shift the sampled instant by 0.0035 to 0.0185 ns, inside the 1 ns static-phase bound (reference shift alone; see Scope below) at every corner where it is measured (44 of 45); at `fs_125c_3.30v` the reduced-level point is **unmeasured** — the detector's `UP` latch starts high in the DC solution and has no third mid-rail rise for the deck's `rise=3` index (a local re-run with `UP`/`DN` pinned low, not record evidence, gives a +0.0062 ns shift), owned by #499 (record `sim/reference-input-contract/records/20261221-053627-de47ed5.md`). Until 2026-12-21 this read **budget** — `sim/reference-input-contract` declared the sweep and no point of it was measured (DR-019, DR-035). The executor note retains build details for six separate pilot jobs and 0 of 288 grid jobs. The grid build date and image were observed at minting. Both store manifests are lost, and 15 replayed grid points pre-date the pilot. [Executor note](../sim/BATCH-EXECUTOR-IDENTITY-2026-12-21.md) Nominal skew only (`sw_stat_mismatch = 0`). |
| Edge rate | ≤ 5 ns, 10–90 % | **measured (DR-045)** — a 5.00 ns 10–90 % edge shifts it by -0.2538 to 0.3315 ns at all 45 corners, inside the 1 ns static-phase bound (reference shift alone; see Scope below) at every one (record `sim/reference-input-contract/records/20261221-053627-de47ed5.md`). Until 2026-12-21 this read **budget** — same campaign, same state, and the line the campaign's blocker bit hardest: the variant that drives this budget's binding 5.00 ns edge is the one the batch job image's ngspice-42 failed to converge on (DR-035; the image now signs off ngspice-46 and converges the −40 °C probe, DR-039). The executor note retains build details for six separate pilot jobs and 0 of 288 grid jobs. The grid build date and image were observed at minting. Both store manifests are lost, and 15 replayed grid points pre-date the pilot. [Executor note](../sim/BATCH-EXECUTOR-IDENTITY-2026-12-21.md) Nominal skew only (`sw_stat_mismatch = 0`). |
| Duty cycle | 30 – 70 % | **measured (DR-045)** — the falsifiable form below is now tested at all 45 PVT corners: the sampled instant moves by 0.0000 ns at 30 % duty and 0.0000 ns at 70 % duty, so it meets the criterion below (≤ 1 % of the reference-path set delay) with no floor applied. The campaign's own grading uses the larger of that 1 % and a 5 ps resolution floor; the floor does not change the criterion (record `sim/reference-input-contract/records/20261221-053627-de47ed5.md`). It was **argued, not measured** until 2026-12-21: the PFD's edge detectors fire on the **rising** edge only (`design/pfd.sch`), so duty affects only pulse-width margin, not the sampled phase, and `sim/reference-input-contract` states that argument falsifiably — the sampled phase must shift by ≤ 1 % of the reference-path set delay between 30 %, 50 % and 70 % duty. The executor note retains build details for six separate pilot jobs and 0 of 288 grid jobs. The grid build date and image were observed at minting. Both store manifests are lost, and 15 replayed grid points pre-date the pilot. [Executor note](../sim/BATCH-EXECUTOR-IDENTITY-2026-12-21.md) Nominal skew only (`sw_stat_mismatch = 0`). |
| Source quality | **excluded from the jitter and spur budgets** — see below | explicit assumption, see rationale |

**Scope of "inside 1 ns" (DR-045).** The sweep compares the reference-induced
shift **alone** with the whole 1 ns static-phase figure of the
[Lock criterion](#lock-time). It does not show that the loop meets that
criterion with such a reference. The loop's own settled static phase error
appears at the same detector input, no record sums the two, and that term alone
already exceeds 1 ns: 1.049 ns at `typical`/−40 °C/3.63 V (DR-012), with 15
further corners over the bound while still decaying, so their values are upper
bounds. No share of the 1 ns figure is allocated to the reference term, so
"inside" states no margin.

**Update (DR-045, #680, 2026-12-21): waveform sweep at 25 MHz in open loop** —
record `sim/reference-input-contract/records/20261221-053627-de47ed5.md`, 44 of 45 PVT corners pass both acceptance bounds the record takes from the spec: 1 ns on the reference-induced shift **alone** (not a showing that the Lock criterion is met, because the loop's own settled static phase is a separate, unsummed term that already exceeds 1 ns) and 1 % of `d_ref` for duty and the `d_fb` control. The manifest's own `d_ref ≥ 0` and 288-point checks are separate, and both fail. In the 25 MHz open-loop test, 0.2·VDD–0.8·VDD levels shift the sampled instant at 44 corners by 0.0035 to 0.0185 ns; over all 45, the 5.00 ns (10–90 %) edge shifts it by -0.2538 to 0.3315 ns and 30 % / 70 % duty by 0.0000 ns / 0.0000 ns, against the 5 ps resolution floor at every corner. 2 of the 288 executed points are **unmeasured** at `fs_125c_3.30v` (`wlevel` and `wworst`: the `UP` latch's DC solution starts high there, so `UP` rises only twice in the window and the deck's fixed `rise=3` index finds nothing to time. A local two-point re-run with `UP`/`DN` pinned low, a diagnostic and not record evidence, gives `d_ref` +388.3 ps and +4.5 ps (shifts of +0.0062 ns and -0.3777 ns, inside the 1 ns bound)). **Two measured misses are on the record's face**: with all three limits applied, `d_ref` is negative at 7 of the 9 `fs` corners (-218.7 … -4.4 ps), violating the manifest's `d_ref ≥ 0` guard. That guard is a deck sanity check and not a spec limit: the sign follows from timing at mid-rail, and the shifts of both signs are inside the graded 1 ns bound. At 125 °C it is +26.5 ps at 2.97 V and unmeasured at 3.30 V. Separately, measured against its ideal-reference value, the detector gain at a legal slow-edge reference is 0.5724 … 0.6658× at the 3 failing pairs and 1.0280 … 1.1650× at the 3 passing ones — 3 of 6 gain checks outside ±20 %. The shift bound is at nominal skew only (`sw_stat_mismatch = 0`, no mismatch allowance), and the charge resolution behind the `kd` ratios is not established, so neither the failing nor the passing gain checks are an established gain result (DR-045 Decision 2). The paragraphs that follow are
this section's history as written before that record and are left as written.

**None of the three lines above was measured** until 2026-12-21, and until DR-019 they were owed
from a closed issue on an unrelated subject (#12), which read as discharged.
The campaign that would discharge them now exists as a committed, self-checking
manifest and deck with **zero measured points** — `sim/reference-input-contract`
holds the DUT at `sim/pfd-deadzone`'s operating point and sweeps the `REF`
*waveform* to each boundary of this table, grading the per-corner shift of the
reference-path set delay `d_ref` (the interval from the reference edge's
mid-rail crossing to the instant the PFD acts on it — i.e. the phase the
detector sampled) against the 1 ns static-phase bound of the
[Lock criterion](#lock-time). A campaign directory is not evidence; see
[Verification owed](#verification-owed) for what is owed against each line, and
#499 for the measurement.

**What is owed there is an aligned simulator, not compute (DR-035).** Until
2026-10-02 this section and the [Verification owed](#verification-owed) row
said the remaining obligation was "compute, not mechanism or design". That has
been attempted and is false. The grid was submitted to the batch execution
backend — the route this repository's operating rules require for a
multi-corner grid — and 118 of its 288 declared points ran before the
submission ended.
**All 12 of the convergence failures among them were the same waveform
variant**, `wedge`, the full-rail 6.25 ns ramp that places the 10–90 % edge
rate at exactly the 5 ns budget: 8 of 20 `wedge` points converged on the job
image's **ngspice-42**, and every one of the −40 °C points failed. The same six
`-40 °C` points converge 6-of-6 on the **ngspice-46** this repository pins
(#259). So the campaign has no route to a complete grid on the current job
image at any budget, the missing points are precisely the ones that test the
edge-rate line, and what discharges #499 is the job image realigned to the pin
(**#680**, which is DR-028's own option 1 — preferred there, promoted to
*required* by DR-035, and newly given an open owner because #536, where that
option was raised, is closed), not a
larger compute budget. DR-035 also declines to retune the deck's solver options
to accommodate ngspice-42: that would move the numbers and forfeit the stated
comparability with `sim/pfd-deadzone`, to suit a simulator this file does not
pin. **Update (DR-039, #680, 2026-10-08):** the job image now signs off ngspice-46 and the six −40 °C `wedge` points converge 6 of 6 on the fleet; the ngspice-42 blocker described here is cleared for the probe, the 288-point grid (#499) is still unrun, and nothing on this row is measured. **Update (DR-045, #680, 2026-12-21):** all six pilot jobs converged on ngspice-47 and reproduced DR-039's `d_ref` to the six significant digits printed. The separate grid ran 288 jobs with 286 completed — record `sim/reference-input-contract/records/20261221-053627-de47ed5.md`, 44 of 45 PVT corners pass both acceptance bounds the record takes from the spec: 1 ns on the reference-induced shift **alone** (not a showing that the Lock criterion is met, because the loop's own settled static phase is a separate, unsummed term that already exceeds 1 ns) and 1 % of `d_ref` for duty and the `d_fb` control. The manifest's own `d_ref ≥ 0` and 288-point checks are separate, and both fail. In the 25 MHz open-loop test, 0.2·VDD–0.8·VDD levels shift the sampled instant at 44 corners by 0.0035 to 0.0185 ns; over all 45, the 5.00 ns (10–90 %) edge shifts it by -0.2538 to 0.3315 ns and 30 % / 70 % duty by 0.0000 ns / 0.0000 ns, against the 5 ps resolution floor at every corner. 2 of the 288 executed points are **unmeasured** at `fs_125c_3.30v` (`wlevel` and `wworst`: the `UP` latch's DC solution starts high there, so `UP` rises only twice in the window and the deck's fixed `rise=3` index finds nothing to time. A local two-point re-run with `UP`/`DN` pinned low, a diagnostic and not record evidence, gives `d_ref` +388.3 ps and +4.5 ps (shifts of +0.0062 ns and -0.3777 ns, inside the 1 ns bound)). **Two measured misses are on the record's face**: with all three limits applied, `d_ref` is negative at 7 of the 9 `fs` corners (-218.7 … -4.4 ps), violating the manifest's `d_ref ≥ 0` guard. That guard is a deck sanity check and not a spec limit: the sign follows from timing at mid-rail, and the shifts of both signs are inside the graded 1 ns bound. At 125 °C it is +26.5 ps at 2.97 V and unmeasured at 3.30 V. Separately, measured against its ideal-reference value, the detector gain at a legal slow-edge reference is 0.5724 … 0.6658× at the 3 failing pairs and 1.0280 … 1.1650× at the 3 passing ones — 3 of 6 gain checks outside ±20 %. The shift bound is at nominal skew only (`sw_stat_mismatch = 0`, no mismatch allowance), and the charge resolution behind the `kd` ratios is not established, so neither the failing nor the passing gain checks are an established gain result (DR-045 Decision 2).

**Reference-source quality assumption (the "[no recorded value]" item, resolved
as an explicit exclusion rather than an invented number).** No
reference-noise-transfer measurement exists in `sim/`, and inventing a
reference phase-noise limit without one would be exactly the unsupported number
CLAUDE.md forbids. So this specification states the assumption instead: **every
jitter and spur number in this file is the block's own contribution, measured
or derived against an ideal reference.** Reference phase noise inside the loop
bandwidth transfers to the output multiplied by `20·log₁₀(N)` = 12 dB at N = 4
to 36 dB at N = 64, so a system integrating this block must budget its
reference against that multiplication itself.

**The `20·log₁₀(N)` transfer is now MEASURED at N = 6, not asserted from theory
(DR-027, #509).** Until this paragraph the multiplication above rested on
theory alone: no testbench in `sim/` had ever perturbed the reference edge **in
time** and read the consequence at the output. Every closed-loop record here
drives `REF` from a perfectly periodic pulse source, and
`sim/reference-input-contract` (#499, DR-019) — the closest existing campaign —
varies the reference *waveform shape* at a fixed phase, which is a different
question. `sim/reference-phase-transfer` closes that gap with a deterministic
bench needing no noise methodology: a single, known 1 ns reference phase step,
read out through the loop's own REF-vs-FB static phase error, **differentially
against a paired control run** that is the same deck with the step switched off
(the loop's own slow phase winding is common-mode and cancels — see the record
for why a single-run difference cannot separate the two).

Measured, at N = 6 / band 6 / f_ref = 25 MHz / f_out = 150 MHz, over the same
5-corner PVT subset `sim/reference-spur` uses
(`sim/reference-phase-transfer/records/20260925-080736-b722f33.md`, 5/5 PASS):

| Quantity | Measured | Against |
|---|---|---|
| In-band REF→output phase transfer | **15.529 … 16.366 dB** | `20·log₁₀(6)` = **15.563 dB** |
| Transfer error vs. the stated figure | **−0.035 … +0.803 dB** | — |
| Loop's tracking of the 1 ns step | 903 … 1004 ps tracked; **−4 … +97 ps untracked** | full tracking = 0 ps |
| Differential's own noise floor (`pair_resid`) | **−10 … +26 ps** | — |
| Baseline drift the pairing removed (`drift_ctl`) | **−1.410 … +0.085 ns** | up to 15× the residual |
| Transfer 120 ns after the step (**above** the loop bandwidth) | **−16.77 … −5.99 dB**, i.e. **21.6 … 32.7 dB below** the in-band figure | the roll-off this derivation also asserts |

So the multiplication this specification states holds on this design to within
about **1 dB** at N = 6, and the low-pass shape it assumes is measured at one
frequency above the loop bandwidth as well. "About 1 dB" rather than three
digits is deliberate: the untracked residual is only a few times the
differential's own solver-noise floor, which the record measures on every point
instead of assuming.

**This does not convert the exclusion into a number, and does not change what
is owed below.** A measured *gain* is not a reference-jitter *limit*: the limit
additionally needs a statistical reference phase-noise spectrum pushed through
this gain against an output jitter allocation, which needs the closed-loop noise
methodology for a *reference* spectrum, which does not exist here: DR-020
records it as unavailable, and the random-jitter bound that closed #520
(DR-032) bounds the block's own generators rather than pushing a reference
spectrum through the loop. What changes is that
the exclusion is now backed by a measurement rather than by theory — which is
the disposition DR-027 ratifies. Its limits are on the record's own face and in
DR-027 Decision 4: one N, five of 45 PVT points, two frequency points rather
than a swept curve, MOS-only, schematic-level, and **not** evidence about lock.

**What this exclusion does and does not cover (DR-019 Decision 3).** It
excludes the *reference source's* own phase noise. It does **not** license this
block's reference-input path to contribute: that path's contribution is inside
this block's budget, not the integrator's, and is what
`sim/reference-input-contract` measures. Two things follow for an integrating
system, and the second is not covered by the `20·log₁₀(N)` line above:

- a reference whose edges sit at the ≤ 5 ns budget converts its own **amplitude**
  noise into timing noise at the input, at a rate set by the mid-rail slope —
  the campaign reports that coefficient per corner as `dtdv_worst`, in seconds
  of sampling-instant displacement per volt, so it can be budgeted; a reference
  with fast edges does not pay it;
- a reference well inside the contract still moves the *locked* reference-to-output
  phase by whatever `d_ref` shift its waveform causes, which is a static offset
  rather than jitter.

Converting the exclusion into a numeric reference-jitter limit requires the
closed-loop noise bench. This paragraph previously pointed that at **#12**,
which is closed and was never about it. It is **not** re-pointed at #13 either:
#13 is *also* closed (2026-09-08), and its bookkeeping successor #505 is
closed too (DR-023). The
honest state is that the numeric limit is **unowned**, sequenced behind a
closed-loop reference-noise methodology that does not exist (DR-032's bound
covers the block's own generators only) — and [Verification owed](#verification-owed) now
records it that way. Naming a plausible-looking owner is what hid this
obligation twice; an empty owner column is the more useful fact. **This is a
different ask from the transfer figure measured above (DR-027).** Measuring that
a known phase step is multiplied by `20·log₁₀(N)` needs no noise process at
all — it is a transient, and it is done. Turning a *statistical*
reference-jitter spectrum into an output jitter allocation does, which is
a methodology this repository still lacks — #520 closed on a bound of the
block's own generators (DR-032), not on it. **The transfer being measured does not
sequence, unblock, or otherwise change this paragraph's numeric-limit gap**; it
removes one of the two inputs that gap needed, and the other one is still
absent.

## Multiplication ratio

**Target: N = 4 – 64, every integer, no holes.**

| Check | Measured | Corner |
|---|---|---|
| Distinct N exercised at 200 MHz | 61 (N = 4 … 64) | 235 chain points |
| Points where the measured ratio was not exactly N | **0** | — |
| Retiming setup margin, N = 64 at 200 MHz | 3.03e-10 s (6.1 % of a VCO period) | `ss` / 125 °C / 2.97 V |
| Retiming hold margin | 2.00e-09 s | `ff` / −40 °C / 3.63 V |
| Feedback-edge delay spread across N at a fixed corner | 4 fs over 60 values of N | `ss` / 125 °C / 2.97 V |

Conditions:

- **N is a static configuration**, set alongside the band code; the loop
  re-locks after a change. Glitch-free on-the-fly modulus switching is out of
  v1 scope (DR-001 Decision 3).
- N and the band code must be *mutually consistent*: `f_out = N · f_ref` must
  land inside [the output band](#output-band) **and** `f_ref` inside
  [the reference input range](#reference-input). Not every (N, f_ref) pair in
  the two ranges is legal.
- The 6-cell ÷2/3 chain physically reaches N = 127. **That is spare margin, not
  a claim**: nothing above 64 is corner-verified and nothing above 64 is
  specified.
- The retiming margin above is *schematic-level* and is a difference of two
  numbers that both grow with parasitic load — it is an upper bound on the
  post-layout margin, and it is the single most important number for #18 to
  re-take before the 200 MHz ceiling is treated as closed.

Evidence: `sim/divider-ratio-chain/records/20260802-100727-082c879.md`
(chain), `sim/divider-ratio-cell/records/20260801-140529-3f883e3.md`
(single cell), `sim/divider-ratio-dff/records/20260801-125114-3f883e3.md`
(flop setup/hold) — the `sim/harness`-migrated successors to the
pre-migration `sim/divider-ratio/records/20260731-171817-0a12e6c.md` /
`…-171816-…` / `…-171815-…`, each reproducing its predecessor's measured
values (DR-007 Amendment A4).

## Integrated RMS jitter

**Not spec'd. Derived-only.**

DR-002 Decision 5 ratifies **period jitter** as the spec'd,
simulation-substantiable jitter quantity and records any integrated-RMS-jitter
figure as *derived*, not spec'd, until the flow demonstrably produces one
directly. A free-running oscillator's phase noise is not an AC `.noise` result
in ngspice, and this repo has no evidence-backed transient-noise or ISF
pipeline for it.

This row exists so the omission is **visible and attributed**, not silent. If
an integrated-jitter number ever appears in a datasheet draft or marketing
text, it must be labelled derived and sourced from the period-jitter
measurement — never presented as an independently spec'd quantity.

Corner binding: **n/a** — no target, so nothing to bind.

## Period jitter

**Target: ≤ 1.0 % of the output period, RMS**, at the output `CLK`, in lock —
**conditional on** the `vdd_vco` ripple budget below.

### The spec'd quantity, stated unambiguously

The ratified quantity is the **percentage** form: 1.0 % of the output period,
RMS. At 100 MHz that is **100 ps RMS**; at 200 MHz, 50 ps RMS.

DR-001's Context section glosses the draft line as "Period jitter < 1 % RMS
(stretch < 0.5 %) — 10 ps RMS at 100 MHz". Those two clauses differ by 10×:
1 % of a 10 ns period is 100 ps, not 10 ps. This specification resolves the
inconsistency **in favour of the percentage**, because (a) the percentage is
what DR-002 Decision 5 ratifies as the spec'd quantity, and (b) every recorded
evidence number is quoted against the percentage form (DR-003's "2.5 % RMS
against a draft spec line of < 1 %", DR-006 and the supply record likewise).
DR-001's parenthetical is a drafting error in a *Context* gloss, not in a
Decision, so nothing in DR-001's decision set is superseded by fixing it here —
but the arithmetic disagreement is recorded rather than quietly dropped.

**The < 0.5 % stretch is retained as a stretch** (uncommitted, no evidence
either way).

### The supply-ripple condition — without it this line is not ratifiable

`vdd_vco` ripple alone can break the 1 % line. Measured open-loop at 100 mV
peak-to-peak sinusoidal ripple at `f_osc/16`, over the full 63-point grid:

| | Period jitter pp | Period jitter RMS | TIE pp | TIE RMS |
|---|---|---|---|---|
| Worst — `all-slow`/−40 °C/2.97 V, f_osc = 78.52 MHz | 910 ps | 320 ps (**2.51 % of the period**) | 3.37 ns | 1.02 ns |
| Median — `ff`/−40 °C/3.63 V | 540 ps | 191 ps | 1.69 ns | 516 ps |
| Quiet reference (solver noise floor) | 2.27 ps | 0.614 ps | 9.63 ps | 2.81 ps |

The smallest margin between any rippled result and its own run's quiet
reference is 134× in TIE RMS, so these are circuit results, not solver noise.

Therefore the jitter line carries a **normative supply condition**:

> **`vdd_vco` ripple ≤ 20 mV peak-to-peak, integrated over 100 kHz – 100 MHz.**

Derivation: the measured worst-corner sensitivity is 2.51 % RMS per 100 mV pp,
i.e. 0.0251 %/mV pp. At 20 mV pp that is **0.50 % RMS** — half the budget,
leaving the other half for the random/thermal contribution that has not been
measured. The measurement is taken at a ripple frequency (`f_osc/16` ≈ 5 MHz)
an order of magnitude *above* the loop bandwidth (26–430 kHz), where the loop
does **not** correct the disturbance, so the open-loop number applies directly
at the frequencies the condition covers. Below the loop bandwidth the loop
attenuates ripple and the condition is conservative.

Ripple jitter is **not extrapolatable** from a supply step: across 90 rippled
runs the measured/predicted ratio spans 1.22 … 2.29 (median 1.45), because
`f ∝ 1/vdd` is convex. Ripple at a frequency that matters must be measured.

### Measurement configuration this line is stated at

| Item | Value |
|---|---|
| Output frequency | 100 MHz (band 5, Vctrl 1.8 V) is the reference point; the % form makes the line frequency-independent |
| Band | selected per the [band-selection rule](#band-selection-rule) |
| N / f_ref | any legal pair, with the [Icp trim-code rule](#icp-trim-code-rule) applied |
| Supply ripple | ≤ 20 mV pp, 100 kHz – 100 MHz (above) |
| Reference | ideal (see [Reference input](#reference-input)) |

### Limits of the present evidence

Open-loop, deterministic disturbances only, schematic-level, ideal supply
network, for the ripple-sensitivity figure above. **The closed-loop
deterministic component is now measured** — `sim/period-jitter/` holds six
merged records (`20260905-192724-a2ba48f` through `20260906-095050-3a8a6ef`,
#13) covering all 45 mandated PVT corners, the full temperature × supply
plane at every MOS bundle: 0.0508–0.2691 % RMS, PASS against the draft
target at every corner (see `sim/CHARACTERIZATION.md`'s `period-jitter`
row). **The same component is now also measured at the 200 MHz top of the
band** — `sim/period-jitter-band-top/records/20261129-120623-f196fea.md`
(#503) covers all 45 mandated PVT corners there, each at the band code the
[band-selection rule](#band-selection-rule) selects: 0.0628–0.3825 % RMS,
PASS at every corner, worst `sf`/−40 °C/3.30 V. Against the 150 MHz figure
the same toolchain gives (`sim/period-jitter/records/20261121-184803-04533bf.md`:
0.0464–0.2795 % RMS) it is higher at every one of the 45 points, by 1.02× to
2.02× — the period shortens by 1.33× between the two, so the percentage rise
is period-proportional on average, not point for point. No closed-loop record
of either campaign covers the 10 MHz floor of the band. The band sweep (1.18 % at B0 rising to 2.46 % at B6, as a fraction of
the period) is a separate, open-loop measurement that varies band rather
than temperature/supply, and was taken at nominal temperature and supply
only.

**No *estimate* of the random (noise-driven) jitter exists, and none is
obtainable on this toolchain** (DR-023) — **but an upper bound now does, at
all 45 mandated corners, and it clears the budget (DR-032, below).** Every record's Methodology field discloses that
DR-002 Decision 5's specified transient-noise method (`.option TRANNOISE=1`)
injects no noise on this repo's pinned ngspice-46 build. DR-023 narrows the
reason: the device noise data is *not* the missing piece — `.noise` reports
each device's channel-thermal and flicker generators, for the gf180mcu models,
at a bias point. What is missing is any periodic-steady-state/`pnoise` path
(`pss` is not a command in this build) to weight those stationary PSDs over
the ring's switching trajectory, across which they move by 46.6 dB and
95.9 dB respectively. DR-002 Decision 5 therefore remains `proposed`, and is
**not** superseded: its method has not failed on the physics, it has not been
runnable. The measurement was owed at **#520**; the probes are committed at
`sim/period-jitter/noise-toolchain-probe/`.

**One ingredient of the route that would close that gap is now built, and it
converges (DR-030).** DR-023 Decision 2 stated the condition that would overturn
its finding — "if `pss` resolves, or if an ISF pipeline demonstrates
convergence" — and half of it has now been tested rather than reasoned about.
`sim/period-jitter/isf-bringup/` measures the impulse sensitivity function of the
ring, `h(x) = Γ(x)/q_max`, by injecting a known charge at a known phase into a
copy of the whole VCO that shares one deck, and therefore one adaptive timestep
sequence, with an uninjected reference copy. The risk #520 named as load-bearing
— that Γ's accuracy would fail exactly at the switching edge, where the timestep
control is weakest — **is retired with a number**: halving the internal-timestep
ceiling **from 2 ps to 1 ps**, the last step of the sweep and the setting the
bring-up runs at, moves `h` by ≤ 0.02 % at every sampled phase, including the two
switching edges. (The qualifier is the claim: the *first* halving in that sweep,
8 ps → 4 ps, still moves `h` by up to 2.32 %, so 8 ps is not a converged setting
and "per halving" without naming the step would be false — see DR-030.) What the
bring-up *also* found is that the quantity the jitter
sum needs is not the one a reader would reconstruct from a per-node table: a
device's channel generator is a current source between drain and source, the two
nodes' ISFs are nearly equal on this ring, and the residue must be injected
directly rather than subtracted. **None of this produces a jitter number.**

**The other two ingredients now exist too, and so does the bound that #520's
option (B) was refused for want of (DR-031).** `sim/period-jitter/sid-trajectory/`
tabulates each ring device's channel-thermal and flicker generator at the bias it
actually occupies at 24 phases of the oscillation, together with the trajectory it
is evaluated along, at three PVT points of the mandated grid — sampled out of the
ISF bring-up's *own* reference deck, so the two ingredients share one phase axis
by construction (the two decks' periods agree to −3.7 × 10⁻⁶). Its load-bearing
result is the *cost of the stationary approximation*, and it is the weighted form
that matters: substituting a constant `S₀` into the jitter integral makes it wrong
by `S₀/S_eff` with `S_eff = Σh²S/Σh²`, and the ISF weighting moves that effective
density down 1.0–4.1 dB (thermal) and up 3.3–5.2 dB (flicker) from the plain cycle
average — so the unweighted span, 67–115 dB for a switching device, bounds nothing.
Against `S_eff`, biasing each device at its own peak-|I_d| phase reproduces the
channel-thermal generator to **−1.15 … +1.06 dB** for all four device classes,
i.e. 0.88–1.13× in jitter RMS.

**That still does not produce a jitter number, and DR-031 states why in its own
Decision 2**: the bound exists at the *one* PVT point where a committed `h` exists
while the unweighted spans move 40 dB across three corners; the weighted average
rests on an effective 2.4 of 12 sampled phases for the two device classes whose ISF
weight is exact; and the flicker term cannot be turned into an RMS at all until
this row states an observation interval (DR-031 Decision 5 — now listed in
[Verification owed](#verification-owed)). What remains unbuilt is the **assembly**:
`h_gen(x)` for all four device classes at the `S_id` grid's phase resolution, `h`
at the ISF's zero crossings extrapolated to `dq → 0`, the integral, and then the
45-point grid. DR-023's finding is narrowed by DR-030 and unchanged by DR-031;
after DR-031 the row was still owed at **#520**. (That assembly would give an
*estimate*; DR-032, next, answers the row's pass/fail without it.)

**The random half is now bounded, over the full mandated grid (DR-032).**
`sim/period-jitter/random-bound/` bounds it in three independent terms. **The
ring and the output buffer**: a `trnoise()` current source across every
channel, each sized at the **maximum of that device's own noise density over
its own trajectory** (`.noise` on each device standalone at its in-situ bias,
sampled down to the trajectory's own 2 ps resolution around each switching
device's peaks). Because the ISF weight `h²` is non-negative, a stationary
injection at a generator's maximum produces **at least** the period variance
the cyclostationary generator does, with the ring's true `h`: the stationary
approximation's error is one-signed by construction, which is the bound #520's
option (B) was refused for want of. The flicker half is folded into the same
injection through the closed loop's error transfer over every loop the as-built
filter admits at the 45° floor — so it needs **no observation interval** (the
bound is on the stationary variance, which no finite window's expected sample
variance exceeds). **The bias generator**, whose noise reaches the ring through
the slow shared nets VBP/VBN and so moves the frequency for many periods: a
small-signal `.noise` about its DC operating point, referred to the ring's
frequency through measured sensitivities and integrated through the same loop
envelope with its own flicker spectrum — checked against the transient, which
it over-predicts by ~9 %, the safe direction. It is the largest of the three
terms at every point. **The loop-filter resistor**: equipartition through the
control node. Result: **≤ 0.338 % RMS at every one of the 45 points**
(worst `sf_-40c_2.97v`; one-sided 95 % confidence), a 1.48× margin on
the 0.50 % allocation. It is an **upper bound, not an estimate**, and its
scope is stated: the charge pump, PFD, divider and lock detector are in-band
sources — DR-032 argued them small (the closed loop's ≤ 1.4 MHz low-pass, then
the period difference's `(2πfT)²` ≈ 3.4 × 10⁻³) but did not bound them, and
handed that to **#580**.

**The in-band generators DR-032 left open are now bounded too (DR-033).**
`sim/period-jitter/in-band-bound/` turns DR-032's argument into a loop-referred
bound: each block's timing or current noise, referred to the PFD's input
through `charge_to_phase`/`timing_to_phase`, passed through the **complementary**
closed-loop transfer `|T/(1+T)|²` (what an input-referred source sees, as
opposed to `|1/(1+T)|²`, what DR-032's VCO-side sources see) over the same
1606 admissible loops DR-032 envelopes, then the exact `4 sin²(π f T₀)` period
weight — never its `(2πfT)²` in-band limit. The charge pump's pulsed duty
cycle (its switches conduct only for the measured 1.26 … 2.86 ns reset-window
overlap, out of a 40 ns reference period) is the one adaptation DR-032's
continuously-biased injection needed for a source that is not live every
instant, and it is what sets the bound: the charge pump's own output current
is essentially all of it, the three timing blocks together ≤ 0.0025 %, the
lock detector ≤ 0.00006 %. Result: **≤ 0.0249 % RMS at every one of the 45
points** (worst `sf_125c_2.97v`), a headroom of **15.8×** against the
0.368 … 0.430 % margin DR-032's own bound leaves inside the 0.50 % allocation.
Combined with DR-032's bound in quadrature (independent sources), the whole
random half is **0.2559 … 0.3388 % RMS** — DR-032's own figure to three
decimal places: this record adds nothing measurable to the row's pass/fail.

So the split the ripple derivation above makes is now evidenced on all three
lines:

| Component | Status | Number |
|---|---|---|
| Deterministic, closed-loop (control ripple) | **measured**, 45/45 corners | 0.0508–0.2691 % RMS |
| Supply-ripple sensitivity at the normative 20 mV pp condition | **derived** from a measured 100 mV pp open-loop sensitivity | 0.50 % RMS |
| Random / noise-driven | **bounded**, 45/45 corners, full scope (DR-032: every `vco` generator and the loop-filter resistor, ≤ 0.338 % RMS; DR-033: the charge pump, PFD, divider and lock detector, ≤ 0.0249 % RMS) | ≤ 0.3388 % RMS combined (upper bound) against the 0.50 % allocation |

A bound above 0.50 % RMS at any mandated corner would not have been a FAIL — a
bound can only clear a line, not miss it — but it would have left the
allocation unverified; DR-023 §Consequences named a *measured* random component
above 0.50 % as one of the conditions forcing a new record, and a re-run of
either bound after any change to the block it covers is what keeps that
condition checked.

Evidence: `sim/vco-tuning-range/records/20260804-211600-f599a65.md`, the
`sim/harness`-migrated successor to `20260731-184845-0a12e6c.md` (DR-007
Amendment A4). The worst- and median-corner figures quoted above (910 ps /
320 ps / 3.37 ns / 1.02 ns; 540 ps / 191 ps / 1.69 ns / 516 ps) and the
worst-case 2.51 % RMS reproduce exactly; the migrated record's own "quiet
reference" solver-noise-floor row (an incidental figure, not a design
result) reads a few percent different from the value this file's own
[Period jitter](#period-jitter) table above still quotes — noted, not
silently reconciled, since it is not the number either row's own
pass/fail turns on.

## Phase noise

**Not spec'd. Derived-only, on the same basis as
[integrated RMS jitter](#integrated-rms-jitter)** (DR-002 Decision 5).

No dBc/Hz figure at any offset is committed for v1. This choice is load-bearing
upstream, not merely cautious: DR-001 Decision 1 rejected the sub-sampling and
injection-locked architectures *specifically* because their headline advantage
is a phase-noise number this flow cannot substantiate.

Corner binding: **n/a** — no target.

## Reference spur

**Target: ≤ −55 dBc**, at `f_ref` offset from the carrier, in lock, over the
ratified operating space.

Status: **measured** — five spanning PVT corners at 150 MHz (below), and all
45 mandated points directly at the binding 200 MHz (`sim/reference-spur-band-top`,
2026-11-22: 34 pass, 11 miss, worst −49.69 dBc at `sf`/−40 °C/3.30 V), so the
−55 dBc line is **not met** by the direct measurement. `sim/reference-spur` (delivered by #145, **closed**) runs the assembled
`pll_top` to lock and reads the sidebands straight out of the locked output
spectrum — the first closed-loop spur measurement in `sim/`. It does **not**
retire the whole row:
it is five of the 45 PVT points, at one (f_ref, N, band, trim) operating point,
and at f_out = 150 MHz rather than the binding 200 MHz. What remains owed is
named in [Verification owed](#verification-owed).

The measurement at the binding frequency is now a **declared campaign of its
own**, `sim/reference-spur-band-top` — the full mandated 45-point PVT matrix at
f_ref = 25 MHz, N = 8, f_out = 200 MHz, Icp trim code 0, sharing
`sim/reference-spur`'s deck, spectral reduction and solver settings so the two
are comparable point for point. **Run to completion 2026-11-22** (record
`sim/reference-spur-band-top/records/20261122-174251-f9f5a7c.md`, batch
backend, ngspice-47/open_pdks `f6eeac7`, DR-040 staged init): all 45 points
measured and valid, **34 clear the −55 dBc line and 11 miss it**, worst
**−49.69 dBc** at `sf`/−40 °C/3.30 V — the row's direct measurement is a
**FAIL**. A campaign directory is not evidence; the record is. One property of it is a finding in its own right and is why 200 MHz
could not simply be dialled into the campaign above: the normative
[band-selection rule](#band-selection-rule) does **not** hold one band code
across the 200 MHz grid — band 6 at 34 of the 45 points, band 7 at the other 11
— so the binding-point measurement is configured per corner. Projected onto a
*static* code that split leaves four of the five MOS bundles with no single
code that reaches 200 MHz across the full ratified temperature × supply box;
that bears on [Output band](#output-band) rather than on this row, and is
addressed there by DR-038 (#534, proposed — pending ratification): the Output
band row is derated to a 166 MHz ceiling for a static band code.

Measured — `sim/reference-spur/records/20260816-132150-5f405e7.md`, f_ref =
25 MHz, N = 6, f_out = 150 MHz, band 6, Icp trim code 0 (the trim the
[Icp trim-code rule](#icp-trim-code-rule) requires at 25 MHz):

| Corner | Measured spur at 150 MHz | Scaled to 200 MHz (`+20·log₁₀(200/150)` = +2.50 dB) |
|---|---|---|
| `sf` / −40 °C / 2.97 V | **−57.0 dBc** (worst) | **−54.5 dBc** |
| `ff` / −40 °C / 3.63 V | −57.4 dBc | −54.9 dBc |
| `typical` / 27 °C / 3.30 V | −58.4 dBc | −55.9 dBc |
| `ss` / 125 °C / 2.97 V | −63.1 dBc | −60.6 dBc |
| `fs` / 125 °C / 3.63 V | −72.7 dBc (best) | −70.2 dBc |

**Against the −55 dBc target: PASS at 150 MHz at all five corners; the two
cold corners do not clear it once scaled to the binding 200 MHz** (−54.5 and
−54.9 dBc, i.e. 0.1–0.5 dB over). The scaling is arithmetic on the
narrowband-FM relation `θ = 2π·f_out·TIE`, not a measurement — 200 MHz is not
reachable in one static band code across the PVT grid (band 6's ceiling falls
to 166 MHz at the slowest corner while band 7's floor rises to 225 MHz at the
fastest), which is why the measurement is at 150 MHz. **The bound is not
relaxed on the strength of that extrapolation**; a direct measurement at
200 MHz, per corner, is what would settle it.

That direct measurement now exists (`sim/reference-spur-band-top`, run to
completion 2026-11-22, all 45 mandated points). The corners the Chipalooza
proposal quotes from it, in the same form as the 150 MHz table above but
**read, not scaled** — each figure is the record's own `spur_dbc` for that
point at the binding f_out = 200 MHz, and
`spec/lib/check-spur-derivation-arithmetic.sh` re-reads each one from the
committed record named in the header:

| Corner | Directly measured spur at 200 MHz (`sim/reference-spur-band-top/records/20261122-174251-f9f5a7c.md`) | Record point | Against −55 dBc |
|---|---|---|---|
| `sf` / −40 °C / 3.30 V | **−49.69 dBc** (worst of 45) | `sf_-40c_3.30v_b7vs1p525` | FAIL |
| `ff` / −40 °C / 3.63 V | −53.51 dBc | `ff_-40c_3.63v_b7vs1p886` | FAIL |
| `sf` / −40 °C / 2.97 V | −64.77 dBc | `sf_-40c_2.97v_b6vs2p283` | PASS |

How much to trust each number: the loop's slow pole is 9.3 µs and the run is
8 µs, so a residual settling drift is still present and is reported per point
as `drift_q_fc` (−1.60 … +2.78 fC, against the 2.16–3.68 fC charge-pump
asymmetry the spur is made of). It is of **either sign** — it can add to or
partly cancel the asymmetry — so an individual corner's number can be biased
in either direction, and the first-window-to-last-window spread (up to 11 dB
at `fs`) is the honest width of the per-corner uncertainty. The record's own
Methodology field calls `spur_dbc` unconditionally conservative; its own
`drift_q_fc` column disproves that, and the campaign manifest carries the
correction (records are append-only, so it is stated here rather than edited
into the record). What the five points do establish, and the derivation below
does not, is that the measured spur sits in the same −57…−73 dBc neighbourhood
the derivation predicts, by direct spectral measurement rather than by
assumption.

Derivation from the recorded dominant mechanism (charge-pump per-event charge
asymmetry landing on C2 once per reference cycle), kept as the cross-check the
measurement above is read against:

| Step | Value | Source |
|---|---|---|
| Systematic per-event charge asymmetry \|q_up + q_dn\|, worst corner | 3.68 fC (`fs`/125 °C/3.63 V, Vctrl 0.9 V) | `sim/cp-compliance/records/20260802-061841-c24ee3a.md` (the `sim/harness`-migrated switching-timing successor to `…-194124-afa338c`, reproducing the same `q_up`/`q_dn` pair at this corner — DR-007 Amendment A4) via DR-006 §8 |
| Statistical residual net charge, \|mean\| + 3σ | 2.99 fC | `sim/mc-cp-mismatch/…-212614-640560e` term 3 |
| Worst-case sum | 6.67 fC | linear add (conservative) |
| C2, worst-case minimum over corners | 1.814 pF | DR-006 Decision 1 |
| Peak Vctrl ripple, `ΔQ/C2` | 3.68 mV | — |
| Peak TIE, scaled from the recorded 0.669 ps at 1.825 mV | 1.35 ps | DR-006 §8 / loop-dynamics §7 |
| Peak phase deviation at f_out = 200 MHz | 1.70e-3 rad | `θ = 2π·f_out·TIE` |
| Single-sideband spur, `20·log₁₀(θ/2)` | **−61 dBc** | narrowband-FM |

The −55 dBc target leaves ~6 dB against that bound for the mechanisms this
derivation does not cover: UP/DN *current* mismatch during the ~1 ns
anti-backlash window (measured at 4.7 %, contributing under 1 fC per cycle, so
small but non-zero), supply and substrate coupling of `f_ref` into the VCO
rail, and layout coupling that does not exist yet. The bound improves at lower
output frequencies (−67 dBc at 100 MHz), so 200 MHz is the binding frequency as
well as the binding corner.

**That ~6 dB reserve is now 0.67 dB, once the first mechanism it lists —
UP/DN current mismatch — is priced at its statistical 3σ instead of its
systematic value, and the table's own statistical-residual row is refreshed to
the corner-combined campaign at its full corner axis (DR-018, re-priced by
DR-034).** The table predates that campaign: its statistical residual row is
the *nominal-only* 2.99 fC, and it excludes term-1 current mismatch entirely,
on the "under 1 fC" estimate in the paragraph above. That estimate is right for
the systematic 4.7 % (0.88 fC at the largest trim code and the worst measured
reset overlap); at the measured 3σ tail the same product is ≈ 1.10 – 2.08 fC
corner-consistent and 3.18 fC stacked, and at the ±20 % term-1 budget DR-018
derives it is 3.73 fC. Carrying those through the same chain:

| Charge accounting at 200 MHz | Total ΔQ | Derived spur |
|---|---|---|
| **Systematic asymmetry alone**, no statistical term — the row a **mismatch-off measurement** is comparable with (DR-024 Decision 4) | 3.68 fC | **−66.6 dBc** |
| The table above (systematic 3.68 fC + nominal-only statistical 2.99 fC) | 6.67 fC | **−61 dBc** |
| Corner-combined statistical residual, term 1 still excluded | 9.24 fC | −58.6 dBc |
| …plus term 1 at its **measured** 17.0863 % (signed `\|mean\| + 3σ`) | 12.43 fC | −56.0 dBc |
| …plus term 1 at its **budgeted** ±20 % | 12.97 fC | **−55.7 dBc** |
| The same terms read **corner-consistently** at that budget — each measured corner with its own term 3, asymmetry, `Icp` and `T_ov`, worst of the 21 (`sf`/125 °C/3.63 V) | 11.40 fC | −56.8 dBc |

**Term 3, the statistical residual net charge, is priced by DR-034 at
5.56626 fC** — the worst corner (`sf`/125 °C/3.63 V) of the 21-point corner
axis `sim/mc-cp-mismatch` has run since #597, where DR-018 priced it at
4.25246 fC from that campaign's superseded 3-point axis. The "measured" row
quotes term 1 as the signed `|mean| + 3σ` at the same record's worst corner
for that term (`sf`/−40 °C/3.63 V), the statistic `sim/mc-cp-mismatch` has
reported since #487; the folded `mean(|x|) + 3·sd(|x|)` companion of the same
samples, the pre-#487 convention, is quoted 15.6653 %. Both terms, and all
three totals above, re-derive from one record's committed samples
(`sim/mc-cp-mismatch/testbench/run.sh --restat 20260927-102154-d004d5b`) —
term 1 and term 3 must come from the same run, or the column mixes two corner
axes. At the superseded 3-point axis the same three rows read 7.93 / 11.19 /
11.66 fC and −59.9 / ≈ −57.0 / −56.6 dBc (DR-018 and its Amendment A1);
DR-034 §Context shows the substitution term by term.

The −55 dBc **target does not move**, and neither does the −61 dBc row, which
is retained as the historical cross-check it always was. What changes is how
much of the target's margin is spoken for: the **budgeted ±20 %** row above is
a deliberately conservative stack (three different worst corners added
linearly, the largest
trim code, the longest overlap, and term 1 counted on top of a term-3
measurement that already contains it), but it is the honest upper bound, and it
sits 0.67 dB from the line. Read corner-consistently instead — each measured
corner with its own term 1, term 3, systematic asymmetry, `Icp` and `T_ov` —
the worst of the 21 corners is −57.95 dBc at the measured term 1 and
−56.79 dBc at the ±20 % budget (DR-034 §Context and §Decision 4), so the gap
between the two readings is now larger than the stacked reading's remaining
margin. Read alongside the measured table's −54.5 dBc at the two cold corners
once scaled to 200 MHz, the spur row has far less slack than the −61 dBc
figure alone suggests.

**Which of these rows a measurement may be read against** (DR-024 Decision 4).
Every closed-loop spur campaign in this repository — `sim/reference-spur` and
`sim/reference-spur-band-top` — runs with **device mismatch off**, so
what they measure is the systematic, corner-driven spur. The comparable row is
therefore the **first** one, −66.6 dBc, *not* the −55.7 dBc stack, which adds
two statistical terms each at its own worst corner. Two things follow, and the
second is the reason this paragraph exists rather than being left to inference:

- A PASS from the binding-point campaign will not discharge the statistical
  half of this budget, and a FAIL will not by itself impeach DR-018's
  charge-pump mismatch budget. What either does is replace the binding-point
  number with a measured one. The closed-loop **statistical** spur — a
  Monte-Carlo closed-loop sideband, as distinct from `sim/mc-cp-mismatch`'s
  mismatch *charge* — is **unowned**.
- **The derivation does not predict the measurement's corner ordering.** The
  measured table above, scaled, exceeds the systematic-only −66.6 dBc by ~12 dB
  at the two cold corners (−54.5 and −54.9 dBc) while sitting 3.6 dB *below* it
  at `fs`/125 °C/3.63 V — the derivation's own worst corner — with mismatch off
  in every case. Whatever drives the cold-corner spur is not the
  charge-asymmetry term this derivation is built from. That is an argument for
  measuring at the frequency the line binds at, not for widening the line.

Closing [Verification
owed](#verification-owed)'s direct 200 MHz measurement is what would settle it;
a wider charge-pump mismatch budget is not.

The derivation's own −61 dBc lands inside the measured −57…−73 dBc range above,
which is a useful agreement and not a verification: the derivation is stated at
200 MHz and at its own worst corner, the measurement is at 150 MHz at five
corners, and the two are not the same quantity. **The −61 dBc row remains a
derivation — cite `sim/reference-spur`'s record for a measured number.**

## Loop bandwidth

**Target: f_c = 26 – 430 kHz** across the ratified (f_ref, N, corner, trim)
space, with **`f_c < f_ref/10`** as a hard ceiling.

| Quantity | Value | Binding point |
|---|---|---|
| Minimum f_c | 25.96 kHz | f_ref = 1 MHz, 4 legs |
| Maximum f_c | 429.5 kHz | f_ref = 25 MHz, 1 leg |
| Worst realized `f_c/f_ref` | `f_ref/13` | inside the ceiling at **every** point of the full cross-product, with no exception |

Conditions: the [Icp trim-code rule](#icp-trim-code-rule) and the
[band-selection rule](#band-selection-rule) both apply. A fixed passive filter
**cannot** span the ratified 25:1 reference range on its own — read down a
column of the trim table and the loop is too slow at low f_ref and too fast at
high f_ref. The trim code is what closes that gap.

As-built filter (DR-006 Decision 1), the values these bandwidths are measured
against:

| Element | Device | Drawn | Typical (27 °C, Vctrl 1.8 V) | Min … max over 27 passive bundles × 3 temperatures |
|---|---|---|---|---|
| R | 4 × `ppolyf_u` in series | W = 2 µm, L = 107 µm each | 77.1 kΩ | 61.6 … 93.4 kΩ |
| C1 | 4 × `cap_nmos_03v3_b` | 87 × 87 µm each | 120.8 pF | 107.1 … 133 pF |
| C2 | 1 × `cap_mim_2f0_m4m5_noshield` (Metal4/Metal5, option B; DR-042, PR #796 merge `e04f9e84`) | 31.4 × 31.4 µm | 2.02 pF† | 1.81 … 2.22 pF† |

† The C2 capacitance cells are the option-A (`cap_mim_2f0_m2m3_noshield`) baseline from DR-006: the
three-element loop-dynamics fit of the drawn filter at `Vctrl` = 1.8 V over 27 passive bundles × 3
temperatures (`sim/loop-dynamics/records/20260731-202550-82af5a9.md`). The device-density baseline is
`sim/devchar-passives/records/20260731-041345-833292f.md` (30 × 30 µm devices, fF/µm²; not the source
of these two cells). DR-042 Decision 3.1 measured the option-B device against option A at the drawn
size (`sim/devchar-passives/records/20261204-080655-79cf7a7.md`): `C2_B / C2_A` = 1.0 at all nine
passive points and three biases, and no excess voltage coefficient. The latter is an identity of the
model cards, neither of which applies a bias dependence, not a measured property of either device.
No number has been edited for option B. DR-042 is ratified (2026-12-24, PR #1201), by the two reviewer
keys and not by an operator approval. The row names the schematic device: the assembled `pll_top` layout
and its committed GDS still carry the option-A C2 (DR-042 Consequences), and ratification is not signoff.

`C1/C2 ≈ 60`, **not** DR-001's placeholder `C1/C2 = 10`, which does not clear
45° of phase margin at the top of the reference range (DR-006 Decision 2).

Evidence: `sim/loop-dynamics/records/20260731-202550-82af5a9.md` — 405 filter
curves (27 passive bundles × 3 temperatures × 5 in-window Vctrl points) ×
25 loop-gain points × all legal N × all 4 trim codes, cross-checked against an
independent whole-loop AC simulation agreeing to 0.000 % in f_c and 0.000° in
phase margin.

The option-B filter (DR-042 Decision 3.2) reproduces that baseline on a clean
tree: `sim/loop-dynamics/records/20261204-081022-9193341.md`, 99 batch jobs on
the committed option-B netlist, all 140 cells inside DR-042's predeclared
tolerances (largest phase-margin drop 0.005°, largest crossover deviation
0.0004 %), no pass/fail change, and the same figures in this section's tables.
That record is schematic-level and does not identify the simulator that
executed its batch points; DR-042 states both limitations.

## Phase margin

**Target: ≥ 45°** at every point of the contracted operating space.

DR-001 states the `f_c < f_ref/10` ceiling but no phase-margin number; DR-006
Decision 3 adopts 45°, and this specification carries it.

| Quantity | Value |
|---|---|
| Worst phase margin under the [Icp trim-code rule](#icp-trim-code-rule) | **47.4°** at f_ref = 1 MHz, 4 legs |
| Cells passing both criteria unconditionally | 105 of 140 (f_ref, N, code) |
| Cells failing | 35 — **every one at a trim code away from the rule**, never a corner of a correctly configured part |

f_ref = 1 MHz has **no alternative trim code**: 4 legs is the only code that
passes there, so that row of the rule has the least configuration slack as well
as the least margin.

## Lock time

**Target: < 100 µs**, cold start, to the lock criterion below.

**The < 20 µs stretch is dropped from this specification.** It is not
re-scoped, deferred, or carried as a reach goal — it is removed, for a
structural reason:

- 0 of 140 measured (f_ref, N, trim-code) cells reach it;
- settling saturates at **≈43 µs** regardless of how much Icp is applied,
  because the slowest closed-loop pole sits near `1/(2πRC1)` = 17.09 kHz — a
  property of the fixed filter, not of the drive level;
- reaching it would require reopening DR-001 Decision 1's fixed-filter
  constraint (a bandwidth-boost-during-acquisition scheme, which needs a
  band-search FSM DR-001 Decision 2 keeps out of v1).

DR-001's hand calc predicted exactly this and DR-006 Decision 7 confirmed it
with measured data. Carrying an unreachable stretch value in a ratified table
would be the "Not simulated" failure DR-001 §Prior art explicitly warns against.

**Lock criterion** (the "[no recorded value]" item, resolved):

> The loop is **locked** when, continuously for **≥ 20 consecutive reference
> cycles**, both hold: `|Δf_out / f_target| ≤ 0.1 %` (1000 ppm) **and** the
> static phase error at the PFD inputs is `≤ 1 ns`. Lock time is measured from
> enable-release (cold start, Vctrl = 0) to the start of that window.

Rationale for the two thresholds: 0.1 % is comfortably inside the fine
resolution the loop can hold and is a decade tighter than any band-overlap
margin; the 1 ns phase bound is set where the [lock detector](#lock-detector)'s
measured window sits (0.877 … 1.702 ns), so the criterion and the on-chip
observable are describing the same event rather than two different ones. The
20-cycle hold excludes a late re-acquisition from counting as lock.

**Both thresholds are absolute, and the phase one deliberately does not scale
with f_ref.** The `lock_detector` window is an inverter-chain delay — a fixed
number of nanoseconds — so a criterion expressed as a fraction of a reference
period would stop describing the same event as the flag watching it, and
DR-010's T1′/T2′ (which tie that window to this criterion's value) would lose
their anchor. A testbench judging this quantity therefore cites the 1 ns
itself; a per-period proxy is not an acceptable substitute, and one campaign
was found applying a 1.6× looser one (DR-012 Decision 5).

**This criterion is not met at every mandated corner today, and the axis it is
lost on is the control voltage.** Closed-loop, the loop settles at 1.227 ns of
static phase at `ff`/27 °C/3.63 V and 1.049 ns at `typical`/−40 °C/3.63 V —
nominal skew, systematic only, at f_ref = 12.5 MHz / N = 8 / Icp b1b0 = 10.
Open-loop, the charge pump's residual per-cycle charge nulls at a static offset
that grows steeply toward the bottom of DR-001 Decision 2's ratified 0.9–2.4 V
control window: at Vctrl = 0.90 V it exceeds this entire criterion by itself at
**36 of the 45** mandated corners (worst 1.873 ns), while at 1.65 V and 2.40 V
it exceeds it at none. The criterion is therefore reachable over most of the
control window and not at its bottom. It is **not** relaxed to accommodate that
(DR-012 Decision 1); the gap is recorded against the design in
[Verification owed](#verification-owed).

**Which of those two closed-loop corners is evidence about a *compliant* part
is narrower than it looks, and the band plan does not fix either (DR-025).**
The 1.227 ns at `ff`/27 °C/3.63 V was measured at band 6; over DR-003
Decision 5's measured 0.9–2.7 V control window the normative
[band-selection rule](#band-selection-rule) selects **band 5** at that cell,
which parks the control node at 1.967–2.595 V rather than 1.008–1.394 V — and
that configuration has never been run closed-loop, so the corner is neither
cleared nor confirmed. The 1.049 ns at `typical`/−40 °C/3.63 V is at the
rule-selected band under every reading and stands. Applying the rule is
nevertheless **not** a resolution: swept across the ratified 10–200 MHz output
band it still parks some corner at `Vctrl ≤ 1.05 V` at 23 of 39 output
frequencies — floor **0.919 V**, at `ss`/125 °C/2.97 V, f_out = 135 MHz — and
still misses this criterion on DR-012 Decision 4a's summed budget at 1397 of
1628 rule-selected points. The resolution has to reduce the pump's residual
charge at low Vctrl; no band plan substitutes for it
(`sim/supply-sensitivity/records/20260925-090649-4422f1d.md`).

| Quantity | Value | Binding point |
|---|---|---|
| Worst small-signal 1 % settling **under the trim rule** | 71 µs | f_ref = 1 MHz, 4 legs |
| Best | 52 µs | f_ref = 2 MHz, 4 legs |
| Structural settling floor | ≈43 µs | set by `1/(2πRC1)` |
| Cells meeting < 100 µs across the whole cross-product | 120 of 140 | the 20 failures are all off-rule trim codes |
| Cells meeting < 20 µs | **0 of 140** | — |

**Limitation, and it is a large one.** These are *small-signal settling*
estimates from a fitted 3-element model. Cold-start acquisition involves cycle
slipping and the VCO's large-signal nonlinearity, and is #163's number, not
this one. The < 100 µs target above is therefore **measured for settling and a
budget for cold start**; see [Verification owed](#verification-owed).

**A second limitation, and it is a different one: this specification states no
bound on re-lock after a mid-operation supply excursion** (DR-011). Every
number above is cold-start — from enable-release at `Vctrl = 0`. A supply step
*during* operation is a different disturbance, and the only evidence about it
is a lower bound: after a 3.30 → 3.63 V step (+10 % of nominal, 100 ns edge),
`lock` had **not** re-asserted **34.4 µs (3.70 τ)** later at 2 of the 3
sampled corners, with the static phase still decaying monotonically at that
instant (`sim/supply-sensitivity/records/20260901-155456-46b92f8.md`, the
escalated 40.08 µs high-plateau hold; classified as a settling tail rather
than a structural miss by `.../20260915-105055-2d6ab99.md` and
`.../20260915-124108-49f539f.md`). Arithmetic on that data brackets the
recovery at 37.2 … 42.6 µs after the step edge — at or below this loop's own
≈43 µs cold-start settling floor, so **nothing in evidence indicts the loop
filter** (DR-011 Decision 1) — but that bracket is a two-sample extrapolation
and `46b92f8` §3c's `under-damped` result at one of the same corners is
inconsistent with the model it rests on
(`.../20260915-202323-62391c6.md`). **A consumer gating logic on `lock` must
therefore treat post-excursion re-lock as unbounded above 34.4 µs** until
#395 measures it. Only 3 of 45 corners, one excursion size, and one
(f_ref, N, trim-code) cell have been run on that deck at all.

## Power

**Target: < 5 mW at 100 MHz output, in lock, all supply domains summed.**

Domain definition: `vdd_vco` (constant-gm bias + band mirrors + V→I converter +
5-stage ring + output buffer + on-chip decap) + `vdd_div` (÷2/3 chain, output
mux, retiming flop) + `vdd_ref` (PFD, charge pump, `cp_dumpbuf`, lock
detector). All three are separate pins (DR-001 Decisions 2 and 3).

Derived total at the binding corner — `all-fast` / 125 °C / 3.63 V:

| Domain | Current at 100 MHz | Power at 3.63 V | Basis |
|---|---|---|---|
| `vdd_vco` | 318 µA | 1.15 mW | **measured** — worst of 159 grid points with 90 ≤ f_osc ≤ 110 MHz (`vco_tuning.csv`); best is 133 µA at `all-slow`/−40 °C/2.97 V |
| `vdd_div` | ≈179 µA | 0.65 mW | **derived** — measured 16.95 µA worst at 10 MHz and 357 µA worst at 200 MHz; the two decades scale linearly to within 6 %, so 100 MHz interpolates cleanly |
| `vdd_ref` | ≲50 µA | ≲0.18 mW | **budget** — not separately measured; `cp_dumpbuf` alone is ≈16 µA (≈53 µW) by design, plus two polarities of ≤7.2 µA charge-pump legs and the PFD's dynamic current at f_ref ≤ 25 MHz |
| **Total** | **≈547 µA** | **≈1.98 mW** | **derived** |

That is 2.5× inside the 5 mW target at the worst corner measured so far.

**The < 2 mW stretch is retained as a stretch, uncommitted.** The derived total
lands right on it, which means the stretch is not obviously out of reach and is
equally not demonstrated — the `vdd_ref` line is a budget, the `vdd_div` line
is an interpolation, and none of it is a closed-loop measurement. Promoting the
stretch to a target requires #14.

Note that power binds at the **fast/hot/high-supply** corner, not at the
cold corner: at the fast corner the same 100 MHz is reached at a higher band
code and a higher Vctrl, so the starving current is larger.

## Standby current

**Waived: there is no power-down or standby mode in v1. The block is always-on
whenever its rails are powered.**

This is an explicit statement, not an omission. There is no enable, power-down,
or shutdown pin anywhere in `design/`, and neither DR-001 nor DR-002 scopes
one. A standby-current row with a number would imply a state the block cannot
enter.

Consequences a system integrating this block must plan for:

- the only way to stop the block drawing current is to remove its rails, and
  after that it must re-acquire lock from cold start ([lock time](#lock-time));
- there is no fast wake path, because there is no state to wake from.

If a future revision adds an enable pin, it needs its own decision record and
its own row here — including what the enable does to the Vctrl node, which is
the highest-impedance node in the block and the one most damaged by being
floated.

Corner binding: **n/a** — no standby state exists.

## Supply sensitivity

Two normative budgets, plus the characterized open-loop sensitivity they are
derived from. This is the most load-bearing row in the table for a
current-starved ring, and DR-001 Decision 2 accepted the underlying weakness
with eyes open.

### Budget 1 — AC: `vdd_vco` ripple ≤ 20 mV peak-to-peak, 100 kHz – 100 MHz

Derived in [Period jitter](#period-jitter) and repeated here because it is the
condition a system integrator has to design the rail against. Above the loop
bandwidth the PLL does not correct this disturbance at all.

### Budget 2 — DC: a full-range rail excursion must consume ≤ 1.2 V of the Vctrl window

With the loop closed and locked the output frequency is set by `N·f_ref`, so DC
supply pushing does not appear as a frequency error — it appears as a **Vctrl
re-positioning**, and the Vctrl window is finite (0.9–2.7 V, 1.8 V wide).

**The excursion is the whole ratified rail, 2.97 → 3.63 V (0.66 V)** — the
operator's ruling on #525, recorded in DR-037. The figure was 0.6 V until
DR-037; that number priced half this excursion (see below), and the
re-derivation here supersedes it. DR-037 is `proposed` until ratified through
the two-key route; this section states what it proposes.

Derivation: pushing is linear across the rail (see the table below), so a
0.66 V excursion moves the open-loop frequency by twice what a ±10 %
(±0.33 V) one does — up to 2 × 17 % = **34 %** (50.7 %/V × 0.66 V = 33.5 % at
the worst corner). The loop cancels that by moving Vctrl by
`0.34 / (Kvco/f_out)`, and `Kvco/f_out` spans 0.31 … 0.84 per volt across
bands and corners, so the required Vctrl shift is **0.40 V (high-Kvco bands) to
1.10 V (low-Kvco bands)** — up to 61 % of the window. The 1.2 V budget covers
the worst of that with the same ~9.5 % allowance the superseded 0.6 V carried
over its own worst case (0.6 / 0.548 = 1.095; 1.097 × 1.095 = 1.20 V — equally
0.6 V × 0.66 / 0.33). It was derived, not fitted to the measurement. If a
future change pushes consumption past 1.2 V, the fine tuning range left inside
a band is no longer enough to hold lock across the rail range and the band plan
has to be re-cut.

**Budget 2 is measured, and met at all 15 (bundle, temperature) cells.** With
the loop closed and locked at every one of the 45 mandated points, the control
node moves **0.385 … 0.846 V** across the 2.97–3.63 V rail. The worst cell is
`ss`/−40 °C at **0.846 V** — 0.71× this budget (0.354 V of headroom), and
**47 %** of the 1.8 V window consumed by the rail alone
(`sim/supply-sensitivity/records/20260925-044237-4ff4f65.md`, arithmetic on the
committed 45-point grid of `.../20260901-155456-46b92f8.md`; DR-021 Decisions 3
and 4). The effective `Kvco/f_out` at that cell is 0.335 / 0.846 = 0.395/V,
inside the 0.31 … 0.84/V envelope assumed above. Three things a reader has to be
told alongside that number:

- **The 9-of-15 miss against 0.6 V stays recorded.** Graded over the full
  range, 9 of the 15 cells exceeded the superseded 0.6 V figure, worst
  0.846 V = 1.41×, 47 % of the window. That is true of that figure and is kept
  here and in the committed records, which are not edited. It is an artefact of
  a budget that priced a **0.33 V** excursion — its 17 % was `%/V × 0.33 V`,
  the same arithmetic the pushing table below uses for its "worst frequency
  shift over a ±10 % rail" column — against a row that specified 0.66 V. Over
  the half-excursion, 0 of 15 cells exceeded 0.6 V (worst 0.431 V).
- **The measurement is not anomalous.** It agrees with what each cell's own
  selected band requires, read off `sim/vco-tuning-range`'s committed open-loop
  `f(Vctrl, vdd)` table, to within **5.7 mV at every one of the 15 cells** and
  1.9 mV (0.2 %) at the worst. The loop is absorbing exactly the pushing
  characterized below; nothing in this number indicts the charge pump, the loop
  filter or the VCO.
- **The quantity that must not erode is the 53 mV window margin, not the
  budget.** 1.2 V is two thirds of the 1.8 V window, so a cell can meet it and
  still leave the window if the band plan places its lock point badly. What
  protects lock is the ripple peak staying inside the measured 0.9–2.7 V
  control window (DR-003 Decision 5). The tightest margin anywhere is
  **53 mV**, at `ss`/−40 °C/3.63 V (ripple peak 2.647 V against the 2.7 V
  edge); the next tightest are the three −40 °C band-6 cells at the window's
  *bottom*, at +78 … +91 mV. A change that reduces the 53 mV has to say so even
  while Budget 2 still passes. The testbench's criterion 1b grades both.

**Criterion 1b of `sim/supply-sensitivity` grades the budget DR-037 proposes
(binding on ratification).**
Before DR-037 it graded whether the control node stayed inside DR-001
Decision 2's *predicted* 0.9–2.4 V window (which DR-003 Decision 5 superseded)
and did not grade Budget 2 at all; its recorded "4 of 45 outside the window"
FAIL is against that superseded figure and stands, unedited, as the evidence it
was. The deck now grades the 1.2 V budget over the 2.97 → 3.63 V excursion
and the ripple peaks against 0.9–2.7 V, reporting the tightest margin and,
ungraded, the count over the legacy 0.6 V figure (DR-012 Decision 5: where this
specification ratifies a value, the deck cites that value). That change is
exercised by the next run — #437's full-grid re-take at the trimmed detector
window is the next one planned — and re-judges no existing record.

### Characterized open-loop pushing (what the budgets are derived from)

| Band | Most negative | Median | Least negative | Worst frequency shift over a ±10 % rail |
|---|---|---|---|---|
| B0 | −35.3 %/V | −29.0 %/V | −24.1 %/V | 12 % |
| B4 | −50.7 %/V | −41.3 %/V | −33.7 %/V | 17 % |
| B7 | −50.1 %/V | −44.6 %/V | −32.7 %/V | 17 % |

- Worst point: **−50.7 %/V** at `ss` / −40 °C, band 4, Vctrl 1.8 V (measured on
  the purpose-built 7-supply-point bench). The coarser tuning-range grid, which
  sweeps all eight bands at three supply points, reports −52.31 %/V at
  `ss`/−40 °C, B5, Vctrl 2.1 V — consistent, and quoted here so the two records
  are not read as disagreeing.
- Best: −24.1 %/V at `ff` / −40 °C, band 0.
- Pushing is **linear** across the whole ±10 % rail (worst departure from a
  straight-line fit is 2.26 % of f_nom), so one coefficient per corner is fair.

**This is structural, not a sizing error.** A current-starved ring runs at
`f ≈ I_stage/(n·C_stage·V_swing)` and `V_swing` *is* the supply, so even a
perfectly supply-independent starving current carries a `−1/vdd` term =
**−30.3 %/V** at 3.3 V. The measured median of −39.4 %/V is 1.30× that floor;
the bias generator contributes only the remainder. Reducing pushing materially
needs a regulated VCO rail or a swing-independent cell — the alternatives
DR-001 Decision 2 considered and rejected.

**The condition that reopens DR-001 Decision 2 is now explicit and measurable**:
if the system cannot deliver a rail inside Budget 1, the delay-cell choice must
be revisited, and `sim/vco-tuning-range/records/20260804-211600-f599a65.md`
(the `sim/harness`-migrated successor to `20260731-184845-0a12e6c.md`,
DR-007 Amendment A4) is the evidence that would drive it.

Supply-step response, for a loop-bandwidth budget: a 0.1 V step walks the
open-loop output edge by −25.7 ns/µs (best) to **−60.8 ns/µs** (worst,
`all-slow`/−40 °C/2.97 V) for as long as the loop takes to correct it. That is
why the loop bandwidth cannot be set arbitrarily low.

## Output duty cycle

**Target: 45 – 55 % at `CLK`, over the whole output band and all PVT corners.**

Status: **measured — 90/90 points, target not met at 7.** Measured on a
loaded `CLK` (50 fF, the same load [Output levels and drive](#output-levels-and-drive)
uses) at the two extremes of the ratified band-code/Vctrl window (band 0 /
Vctrl 0.9 V = `lo`, the slowest starved edges; band 7 / Vctrl 2.7 V = `hi`,
the fastest), across all five MOS process bundles and the full temperature/
supply grid (`sim/output-driver/records/20260817-100354-0e9cfc9.md`, 90
points). Measured duty cycle spans **44.375 – 50.696 %**. 7 of the 90 points
fall below the 45 % floor — **all seven are at the `lo` edge**: `ff`/−40 °C/
3.30 V (44.7873 %), `fs`/−40 °C/3.30 V (44.5683 %), `fs`/−40 °C/3.63 V
(44.894 %), `fs`/27 °C/3.30 V (44.4337 %), `fs`/27 °C/3.63 V (44.375 %, the
worst point), `fs`/125 °C/3.30 V (44.9554 %), `fs`/125 °C/3.63 V
(44.7828 %). Every `hi`-edge point clears the floor with margin
(47.26 – 50.696 %). No point exceeds the 55 % ceiling in either direction.

Design basis for believing it is reachable: the delay cell's PMOS head and NMOS
tail are *matched* — sized for equal charge and discharge current — so the
ring's duty stays near 50 % without the output buffer having to recover it
(`design/README.md`, delay cell §), and the buffer is a symmetric three-stage
tapered inverter chain.

Design basis for the ±5 % width rather than something tighter: DR-001
Decision 2's Consequences state plainly that duty cycle at the VCO output "is
not controlled to better than the cell's rise/fall symmetry", and that the
answer to a *tight* duty requirement is an output ÷2 — which halves the usable
output band and forces a VCO band re-plan. **A duty spec tighter than ±5 % is
therefore a scope change, not a design tweak**, and this row is written at the
loosest width a consumer of a clock is likely to accept so that the trade never
gets made by accident.

**Binding condition, confirmed by measurement**: the **bottom** of the band,
where the starved ring's internal edges are slowest and the buffer's first
stage is doing the most squaring — not the top, matching the design-basis
prediction above. The shortfall is concentrated in one process bundle: 6 of
the 7 failing points are `fs` (fast-NMOS/slow-PMOS) at the two higher supply
rails (3.30 V and 3.63 V) across all three temperatures — every `fs`/`lo`
point at the nominal-or-above rail fails, while the `fs`/2.97 V points at the
same edge pass. The seventh failing point, `ff`/−40 °C/3.30 V, is the one
excursion outside that pattern. The worst point is 0.625 percentage points
below the 45 % floor — small in absolute terms, but systematic within the
`fs` bundle rather than a single outlier. This gap is a design finding, not a
missing measurement — see [Verification owed](#verification-owed) for what
post-extraction work remains.

## Output levels and drive

**Target: rail-to-rail CMOS on the `vdd_vco` domain — V_OH ≥ 0.9·VDD_VCO,
V_OL ≤ 0.1·VDD_VCO — driving ≤ 50 fF of external load plus the on-die divider
input, over the whole output band and all corners.**

Status: **measured — 90/90 points PASS.** `CLK` driving an ideal 50 fF
capacitor to `GND_VCO` (the external-load half of the budget; see
Limitations below for the on-die divider input, which this record does not
add), swept at the same 90-point grid as
[Output duty cycle](#output-duty-cycle)
(`sim/output-driver/records/20260817-100354-0e9cfc9.md`). Measured V_OH spans
**1.006 – 1.044·VDD_VCO** (min at `ff`/125 °C/3.63 V, max at `ss`/125 °C/
2.97 V) and V_OL spans **−0.040 … −0.006·VDD_VCO** (most negative at
`ss`/125 °C/2.97 V, least at `ff`/125 °C/3.63 V) — both comfortably inside
the ≥ 0.9 / ≤ 0.1 budget at every corner, with V_OL's small negative values
coming from post-edge ringing into the load cap rather than a floor
violation. The loaded 10–90 % edge rate (the drive-strength proxy) ranges
from ~84 ps (fastest `hi`-edge corners) to ~16 ns (slowest `lo`-edge
corners) at the well-behaved points, tracking the ring's own edge-rate
extremes as expected — with one data-quality caveat: 5 of the 180 `trise`/
`tfall` readings (all at `hi`-edge, sub-nanosecond-period corners) came back
negative, a threshold-ordering artifact of the same kind
[Output duty cycle](#output-duty-cycle)'s methodology documents for
`thigh` (ngspice's `trig`/`targ` measure clauses search independently and
are not guaranteed ordered at these edge rates), not a physical negative
transition time. Excluded from the range above; see Limitations.

What *is* known beyond the measurement:

- `CLK` is driven by a three-stage tapered inverter buffer (×3 per stage,
  1.25/0.5 → 3.75/1.5 → 11.25/4.5 µm) on `VDD_VCO`/`GND_VCO`, with ≈22 pF of
  on-chip decoupling on that domain (`design/README.md`).
- The first buffer stage is deliberately small so it does not burn crowbar
  current on the ring's slow internal edges and inject it back into the VCO
  rail — so the buffer's drive is set by its *last* stage, and its input-side
  behaviour is what the band floor depends on.
- Frequency is measured at `CLK` rather than at a ring node specifically so
  that the record proves the buffer squares the ring's slow internal edges into
  a rail-to-rail clock at the bottom of the band.

**Limitations of the measurement** (full detail in the record's own
Limitations field): the 50 fF load is external-only — the on-die divider's
own input capacitance is not additionally modelled, so both this row's and
[Output duty cycle](#output-duty-cycle)'s numbers are mildly optimistic
relative to the assembled chip; the corner sweep is MOS-only (passives held
typical); only the two band/Vctrl extremes are swept, not the full band plan;
schematic-level, no layout parasitics; clean DC supply, no ripple; and
Vctrl is open-loop (a fixed DC source), isolating this measurement from loop
dynamics. Post-extraction re-run and the divider-input-capacitance addition
are owed to #18 — see [Verification owed](#verification-owed).

**Consequence of the domain choice, stated because it is easy to miss**: the
output clock's levels ride on `vdd_vco`, the same rail the
[supply-sensitivity](#supply-sensitivity) budgets constrain. A system that
regulates `vdd_vco` to meet Budget 1 changes the output swing at the same time.

## Area

**Budget: ≤ 0.30 mm² for the whole block — amended by DR-016 from the draft's
≤ 0.15 mm², and held there by DR-017.** The draft number was never derived
from anything — DR-007's review raised it as Amendment A3, "the one `budget`
row in the table with no rationale behind the number at all" — and the design
is estimated at **0.2254 mm²** on the block sum (1.50× that draft target) and
**measured at 0.4078 mm² as assembled — unmet against the held row (DR-041)**, which itself stays
out of reach even with every Metal2 track in the design assumed to route for
free (0.1702 mm², **1.13×**). DR-016 is the amendment and carries the full
derivation; **DR-017** (#476) re-measures the floor after three reduction
levers, holds the row where DR-016 put it, and is what the table below is
refreshed onto.

**This row is no longer a budget for the drawn blocks.** Four of the five items
are **measured**, read from committed, DRC-clean, LVS-matched GDS by
`python3 layout/run_pv.py area`; the fifth (the loop filter) is **derived**
from DR-006's measured device area, because the loop filter has no layout.
The top-level overhead factor, a **budget** in the table below, has since
been measured by the first assembled `pll_top` (#297) at ×2.217; see DR-041.

Measured at `main` @ `8c6cb7f3` (2026-09-23), reproducible with
`python3 layout/run_pv.py area`; the per-block rows are
[`layout/evidence/area-audit/area-audit.md`](../layout/evidence/area-audit/area-audit.md),
which `layout/tests/test_area_audit.py` re-derives from the committed GDS and
byte-compares on every test run:

| Item | As-drawn | % of the 0.30 mm² row | Status |
|---|---|---|---|
| Loop filter (R + C1 + C2) | 0.0369 mm² (36,936 µm²) | 12.3 % | **derived** — DR-006's 32,118 µm² of *measured* device area (C1 30,276 at the measured 3.988 fF/µm², R 856, C2 986) ×1.15 for bulk taps and interconnect. Not measured: the loop filter has no drawn layout |
| `vco_block` (226.69 × 184.48 µm) | 0.0418 mm² (41,820 µm²) | 13.9 % | **measured** — committed GDS bbox; re-measured 2026-10-09 (issue #759) with the 22 pF decap drawn as two real `cap_nmos_03v3` devices instead of overlapping markers |
| `pfd_cp` (344.98 × 74.30 µm) | 0.0256 mm² (25,630 µm²) | 8.5 % | **measured** — committed GDS bbox (folded at #455, glue bus packed at #469, glue inverters interleaved at #473) |
| `divider_chain` (1317.66 × 41.99 µm) | 0.0553 mm² (55,329 µm²) | 18.4 % | **measured** — committed GDS bbox (macro band packed at #454, tracks routed over the device rows at #458) |
| `lock_detector` (294.80 × 103.75 µm) | 0.0306 mm² (30,586 µm²) | 10.2 % | **measured** — committed GDS bbox |
| **Sum of block footprints** | **0.1803 mm² (180,307 µm²)** | **60.1 %** | |
| **× the floorplan's ×1.25 top-level overhead** | **0.2254 mm² (225,384 µm²)** | **75.1 %** | **budget** — ROM multiplier; no assembled `pll_top` exists to measure it (#17) |

> **Update 2026-10-09 (issue #759) — the table above is a dated snapshot and
> only the `vco_block` row was re-measured.** The block (31,826 µm² at the snapshot) grew by 9,994 µm² when
> its decap pair became real device geometry; the other rows and the two sum
> rows are as of 2026-09-23 and were not re-derived here. With the new VCO row
> the block sum would be 190,301 µm² (0.1903 mm²) and 237,876 µm² (0.2379 mm²)
> after the ×1.25, still inside the formula this row is held on. That formula
> is superseded as the measure of record by the assembled `pll_top`, which
> measures 0.4078 mm² (`layout/evidence/pll-top-layout/PROOF.md`; the VCO's
> growth did not change the assembled bounding box, which the divider chain's
> width sets). The decision on that miss is DR-041 (#758): the
> row is held and recorded unmet; nothing in this row was relaxed.

**Unmet as assembled (DR-041, 2026-10-15).** The row is held at ≤ 0.30 mm²;
the assembled `pll_top` measures 407,776.2 µm² (0.4078 mm², 135.9 % of the
row, ×2.217 top-level overhead) and stays unmet until a committed assembled
GDS is ≤ 0.30 mm². A bounded compaction feasibility study (#792) is
authorized; any upward amendment needs a separate decision record. The
sentences below describe the **block-sum estimate** (0.2254 mm²), which met
the row on that basis only. The 24.9 % margin on the block-sum
allowance is sized to exactly one thing — the unmeasured ×1.25 factor, which
the row now carries up to **×1.664** before it fails — and is not an allowance
for block growth. It was 0.2733 mm² / 8.9 % / ×1.372 when DR-016 was ratified;
three routing-track levers have since landed (#469, #458, #473, in
`PLL-FLOORPLAN.md` §5.12–§5.14), taking the block sum down 17.5 %. **The row
did not move with them**, and DR-017 §Decision 1 states why in one sentence: a
margin sized to an uncertainty does not shrink because the measurement it sits
on top of shrank. Nothing has yet measured the ×1.25, and the loop filter still
has no layout.

**Why 0.15 mm² was not reachable, stated as a measurement** (DR-016 §Context,
re-derived at DR-017 §Context): two terms no layout lever touches consume
57.2 % of the 120,000 µm² of block footprint that a 0.15 mm² row allowed — the
loop filter (36,936 µm², set by DR-006's C1/C2 *capacitance*, so reducing it
moves [Loop bandwidth](#loop-bandwidth) and [Phase margin](#phase-margin), not
layout) and `vco_block` at its own ceiling (31,654 µm², whose height *is* its
device band, its 60.8 % whitespace being the guard-ring and 15 µm tap-pitch
spacing the foundry deck requires). DR-016's two bounds have since converged on
one, because #458 spent exactly the `divider_chain` term that separated them:
assuming **all** Metal2 routing is free gives 0.1702 mm² (**1.13×**), a bound
that survives any row fold and that every remaining named lever is also above.

**Reduction is still tracked, and a lower row now needs a *measurement*, not a
lever**: one unnamed `lock_detector` lever remains open, and DR-017 Decision 3
replaces DR-016 Decision 4's "any lever landing is grounds" trigger with a
narrower one — this row is re-amended downward when an assembled `pll_top`
(#17) turns the ×1.25 overhead into a measurement, or when the loop filter is
drawn and its 36,936 µm² (20.5 % of the block sum) stops being a calculation.
Further block-level reduction refreshes the table above; it does not move the
row.

Corner binding: **n/a** — drawn area does not vary with PVT. What *does* vary
is the capacitance that area buys: C1 spans 107.1 … 133 pF over the 27 passive
corner bundles × 3 temperatures, and moves only 1.6 % across the 0.9–2.7 V
Vctrl window (the body-tied connection is what buys that; the raw
`cap_nmos_03v3` has a 45× C–V ratio over the same span).

The 32 kHz reference mode is excluded partly on this row: it would need
single-digit-nF loop-filter capacitance, roughly 0.9 mm² — about **6× the
entire block budget** as that exclusion was ratified against the draft
≤ 0.15 mm² (DR-002 Decision 1), and still **3×** the amended ≤ 0.30 mm² row, so
the exclusion stands unchanged.

## Lock detector

**A digital `lock` status output is in v1 scope** (DR-002 Decision 4),
implemented as a phase-error window comparator — a passive monitor, explicitly
**not** bundled with any band-search or self-calibration FSM.

**Targets** (the "[no recorded target]" item, resolved; T1/T2 replaced by
T1′/T2′ per DR-010 — see the gap discussion below for why the original pair
could not be satisfied):

| # | Target | Rationale |
|---|---|---|
| T1′ | Assert window ≥ **1 ns** — the ratified [Lock criterion](#lock-time) itself — at every point of the mandated PVT grid | a part that *meets* the criterion must always be able to assert `lock`; a window narrower than the criterion at any corner is a false negative on a genuinely locked part |
| T2′ | Assert window ≤ **2 × the ratified Lock criterion** (2 ns), at every point of the same grid | the flag must not assert far outside the criterion it observes. 2× is the stated reach — **re-derived and left unchanged** by DR-013 Decision 2 against the loop's own measured static phase offsets — and this is the direction whose failure is unsafe for a consumer gating logic on `lock` |
| T3 | Hysteresis ≥ **25 % of the assert window** | so the flag cannot chatter at the window edge |
| T4 | Deassert latency ≤ **1 reference period** at every f_ref in 1–25 MHz | a consumer gating logic on `lock` needs the deassert to be prompt at the *bottom* of the reference range, which is where the present design is weakest |
| T5 | No chatter at any corner, at any f_ref in 1–25 MHz | measured today at 25 MHz only |

**"Assert window" means the observable, not the delay** (DR-013 Decision 1).
T1′ and T2′ bound *the largest phase error at the PFD inputs for which `lock`
asserts and stays asserted*, measured through the assembled detector loop
(`sim/lock-detector`'s `window_edges` table). That is **not** the same quantity
as the `ERR → ERRD` delay `t_win`: `WIDE = ERR · ERRD` is high for only
`terr − t_win`, so a phase error just past `t_win` makes a WIDE pulse of a few
tens of picoseconds that the `MDNW`/`VWIN` charge network cannot act on, and
the flag keeps asserting for a further **δ** — measured at **+1.4 … +3.3 %** at
`ff`/−40 °C/3.63 V and **+1.7 … +7.0 %** at `ss`/125 °C/2.97 V, i.e. larger at
the corner where T2′ binds. An isolated-delay-chain campaign cannot see δ, so
no T1′/T2′ verdict may rest on one alone.

**The window is trimmed, and every number below is conditioned on the
[Lock-detector window trim-code rule](#lock-detector-window-trim-code-rule).**
`delaywin_3v3` carries a 4-bit static process trim `LDT3:LDT0` (DR-014, sized
by #411): each of the four delay stages is loaded by one always-on
`nfet_03v3` MOS capacitor plus four binary-weighted switched segments. The
code is set once at test from the cell's own delay at a fixed reference
condition and held for the life of the part — it is not a runtime knob and
nothing on-chip writes it, so DR-002 Decision 4's "passive monitor, no
band-search or self-calibration hardware" boundary is unchanged. A part left
untrimmed is outside this specification: measured over all sixteen codes, the
window's PVT spread at any **one** fixed code is 1.977 … 1.988×, and neither of
the two codes that come closest holds the band (code 6 falls to 0.9746 ns at
`all-fast`/−40 °C/3.63 V, code 7 reaches 2.0029 ns at `ss`/125 °C/2.97 V).

**And the condition cannot presently be discharged on a part** (DR-022, #501).
Every number in this section is conditioned on the trim rule, and the rule is
executable only in simulation: its measurand is internal, and
`sim/lock-window-proxy` has now measured every quantity `pll_top`'s pads
expose against it — the best of them, the `CLK`→`DIVOUT` skew, holds the
[1, 2] ns band across the 13-bundle grid but lands at a 1.670× spread against
DR-013 Decision 4's ≤ 1.65×, while the free-running ring period is worse than
not trimming at all. The full statement, and the two-tier accuracy bound a
future route must clear, is
[Executing the rule at test](#executing-the-rule-at-test--the-rule-is-normative-and-on-this-die-it-is-executable-only-in-simulation).

**Measured behaviour** (`sim/lock-detector/records/20260919-002812-1b12179.md`,
205 points, clean tree — the trimmed cell driven through the assembled
detector loop with each corner bundle at the code the trim rule selects for it
(#411); supersedes `20260916-122705-98c935b.md`, which measured the untrimmed
W = 9.5 µm cell over the same claim). The code-to-window map itself — step,
range, monotonicity, and the code table the rule produces — is
`sim/lock-window-trim/records/20260917-185928-8adff3d.md`, 16 codes × the full
13-bundle grid, 1872 points:

| Metric | Value | Corner |
|---|---|---|
| Points failing the four-check behavioural acceptance | **0** of 205 | — |
| Points where a large static error or a frequency error falsely asserted | **0** | — |
| Comparator window `t_win` (the delay, *not* the target's observable) | 1.108 … 1.740 ns | min at `fs`/−40 °C/3.63 V (code 6), max at `ss`/125 °C/2.97 V (code 3) |
| Assert time from cold start, deep in lock | 0.680 … 1.913 µs | max at `ss`/125 °C/2.97 V |
| Worst deassert latency after a perturbation | 5.63 ns | `sf`/125 °C/2.97 V |
| **Window edges — the T1′/T2′ observable** (asserted up to / did not assert from) | 1.14 ns / 1.16 ns at `fs`/−40 °C/3.63 V (code 6, T1′ binds); 1.78 ns / 1.80 ns at `ss`/125 °C/2.97 V (code 3, T2′ binds) | each resolved to 0.02 ns at the corner it binds at |
| Margin at each edge | **+14 … +16 %** above T1′'s 1 ns; **10.0 … 11.0 % below** T2′'s 2 ns | — |
| PVT spread of the observable (T2′ edge ÷ T1′ edge) | **1.53 … 1.58 ×**, against DR-013 Decision 4's ≤ 1.65 × | bounds, not a point |

**The spread figure does not depend on the ladder's resolution at any corner
other than those two.** `ERR` is a pulse exactly as wide as the phase error and
`ERRD` is that same pulse delayed by the (non-inverting, four-stage) chain, so
`WIDE = ERR · ERRD` opens at the chain's **rising**-edge delay and closes when
`ERR` itself falls: `WIDE` is empty for every phase error below that delay, the
flag cannot assert below it, and the observable is therefore never smaller than
it. The delay in question is the record's `twin_r` column — **not** `twin_f`,
which sets only how long `WIDE` would persist after `ERR` fell and never gates
the assert. This record measures `twin_r` at all 205 points and its minimum
there is 1.1084 ns (`fs`/−40 °C/3.63 V, code 6), which caps the spread at
1.80 / 1.1084 = **1.62 ×** whatever the unresolved edges at the non-binding
ladder corners turn out to be. (`twin_f`'s own minimum is lower, 1.0849 ns at
the same corner, and 1.80 / 1.0849 = 1.66 × — that number is *not* a bound on
this observable, and is spelled out here so a reader working from the adjacent
column does not derive it as one.)
What is *not* resolved to 0.02 ns is the edge at `ff`/−40 °C/3.63 V
and `ss`/−40 °C/3.63 V, where only the coarse ladder ran: each asserts at
1.0 ns and not at 1.2 ns, so T1′ is met at both but the margin there is bounded
only to [0, 20) %. See [Verification owed](#verification-owed).

**Gaps, recorded rather than papered over:**

1. **T2′ is now met, and the history of how is worth keeping** (DR-010 →
   DR-013 → DR-014 → #411). It was missed twice, by two different mechanisms,
   and each miss changed the shape of the problem rather than just its size.

   *First miss — the sizing was measured on the wrong quantity.* DR-010 sized
   the untrimmed cell to W = 9.5 µm against `sim/lock-window-sizing`'s ladder,
   which drives `delaywin_3v3` in isolation from an ideal voltage step and
   measured 1.956 ns at `ss`/125 °C/2.97 V — in-band, +2.2 % margin. Driving
   the same cell through the assembled loop (XOR → delay chain → `WIDE`/`VWIN`
   charge network → Schmitt trigger) from a realistic PFD-modeled UP/DN edge
   rate put the flag's own edge at **[2.02, 2.04) ns — 1.0–2.0 % past the 2 ns
   budget**. The delay itself reproduced in situ to within 0.9 %; the rest of
   the gap was **δ**, the residual `WIDE` pulse the charge network cannot act
   on, which the targets' observable includes and an isolated chain
   structurally cannot see. **DR-013 Decision 1** makes that permanent: no
   T1′/T2′ verdict may rest on an isolated-chain measurement.

   *Second miss — no sizing of that topology could have met it.* The chain's
   PVT spread is a property of the chain, not of its sizing: 1.928× at
   W = 8 µm, 1.906× at W = 26 µm, so a 3.25× sizing change buys 1 % of spread.
   Against a band only 2× wide that leaves ≈ 0 % of joint slack, before
   extraction (#18) or mismatch. **DR-013 Decision 2** re-derived T2′'s 2×
   reach and left it **unchanged** — at W = 9.5 µm the flag's window had
   already risen past the loop's *own* settled static phase offset at
   `typical`/−40 °C/3.63 V (1.140 ns in situ against DR-012's settled
   1.049 ns) and to within 6 % of it at `ff`/27 °C/3.63 V, so the reach had no
   room to widen into without licensing the flag to assert on exactly the
   parts DR-012 identifies as the design's real gap. **Decision 4** put the
   requirement on the *spread* instead: ≤ **1.65×** over the mandated grid, a
   2× band with 10 % of margin per edge, where 10 % per edge is derived from δ
   alone measuring up to 7 % at the binding corner.

   *The fix.* **DR-014** picked the mechanism — a fixed, test-set trim code in
   the same idiom as the [Icp trim-code rule](#icp-trim-code-rule), not a
   bias-referenced delay and not a self-calibration FSM — and **#411**
   implemented it and re-characterized T1′–T5 under it. The trim removes the
   *process* axis post-silicon; what is left is the voltage/temperature spread
   *within* one process bundle, measured at 1.471× (`ff`) … 1.538× (`ss`),
   plus the quantization of rounding to the nearest code. Four bits at a
   2.7–4.7 % step were chosen on measurement, not preference: a first build
   with three bits on a 2 µm unit segment measured a 4.9–6.8 % step, which
   leaves the continuous-population spread at 1.631× against the 1.65× target
   — 1.2 % of margin, smaller than δ itself
   (`sim/lock-window-trim/records/20260917-180533-92bd3ee.md`, 936 points, is
   that build's own record and is kept as the evidence for the bit count).

   *What it measures.* Through the assembled loop, with each bundle at its own
   code: **[1.14, 1.16) ns** at `fs`/−40 °C/3.63 V and **[1.78, 1.80) ns** at
   `ss`/125 °C/2.97 V — T1′ met with +14 … +16 %, T2′ met with 10.0 … 11.0 %
   to spare, and a spread of **1.53 … 1.58×** (bounded at 1.62×) against
   ≤ 1.65×. **T1′ binds at a different corner than it did untrimmed** — `fs`,
   not `ff` — because with every bundle pulled toward the same
   reference-condition target, which bundle ends up narrowest at its own PVT
   extreme is a measured question rather than "the fastest one".

   *What this does not fix.* The trim is schematic-level and mismatch-free
   like everything else here: a segment-to-segment mismatch inside one stage's
   binary array would appear as trim DNL, and #18 must re-take both the code
   map and this verdict after extraction. The two erosions DR-010 named as
   unquantified — extraction and device mismatch — are still unquantified, and
   the margin above is what there is to absorb them.

2. **T1′ is met, and was already met before the trim.** At the trimmed cell it
   closes between 1.14 and 1.16 ns at the narrowest corner
   (`fs`/−40 °C/3.63 V, code 6), **+14 … +16 %** above the ratified 1 ns Lock
   criterion; the untrimmed W = 9.5 µm cell closed between 1.04 and 1.06 ns at
   `ff`/−40 °C/3.63 V, +4–6 %. Both resolve the gap DR-010 was decided against:
   as drawn at
   W = 8 µm the window was 0.877–1.702 ns, 12 % *below* T1′ at that same
   corner, so a part meeting the criterion could fail to assert `lock`. It is
   **not** a change to the integrating capacitor: `WIDE = ERR · ERRD` fires
   when the error pulse outlasts the `ERR → ERRD` delay, so the phase
   threshold *is* that delay, and `MCW`/`VWIN` set the assert/deassert time
   constants (T4's subject) instead.

   **The original T1/T2 could not be satisfied at all**, which is why DR-010
   replaced them with T1′/T2′ in the first place. T1 (≥ 2.5 ns) is a
   *minimum*; "do not assert far outside the criterion" is a *maximum*; and
   the delay chain's fixed ≈1.92× PVT spread means the smallest sizing
   meeting T1 at every corner is W = 26 µm, where the window reaches
   **4.924 ns** — the flag would assert on a part 4.9× outside the very
   criterion it exists to observe. T1/T2's premise was that the window must
   cover "the worst-case static phase offset the loop actually stands off in
   lock" — 0.671 ns systematic worst-corner plus 0.576 ns statistical
   (`mc-cp-mismatch` term 4, |mean| + 3σ) plus 0.239 ns of divider-retiming
   flop clk→Q mismatch, up to ≈1.49 ns summed, and worse at the top of the
   reference range because the charge-derived component scales as `ΔQ/Icp`
   while the [trim rule](#icp-trim-code-rule) mandates the *smallest* Icp
   (1 leg, ≈1.7 µA) at f_ref ≥ 16 MHz. But ≈1.49 ns is **itself already
   outside** the ratified ≤ 1 ns Lock criterion: a part standing off that much
   phase is not locked, and a flag refusing to assert there is correct.

   **The systematic term is not a worst case and may not be quoted as one**
   (DR-012 Decision 4). 0.671 ns is `pfd-deadzone`'s worst corner
   (`ff`/125 °C/3.63 V) **at f_ref = 25 MHz with the control node pinned at
   1.65 V** — one point on a surface the term varies over by up to **87×** at a
   fixed corner (`ss`/−40 °C/2.97 V: 0.0089 ns at 1.65 V, 0.778 ns at 0.90 V),
   and by at least 4× at every one of the 45. Re-measured across DR-001
   Decision 2's ratified 0.9–2.4 V control window at the closed loop's own
   f_ref = 12.5 MHz (405 points,
   `sim/pfd-deadzone/records/20260916-051356-8cedbba.md`), it rises to
   **1.873 ns** at the window's bottom — 2.8× the cited figure — and at
   Vctrl = 0.90 V it exceeds the entire ratified 1 ns criterion **by itself at
   36 of the 45 corners**, leaving nothing for the other two terms. At 1.65 V
   and 2.40 V no corner does. The **reference frequency is nearly irrelevant**
   by comparison: at the cited corner and 1.65 V, halving f_ref moves the term
   only from 0.671 ns to 0.628 ns (−6.4 %). So the ≈1.49 ns sum above is the
   budget **at mid-window**; at the bottom of the control window the same three
   terms sum to ≈2.69 ns. The axis this criterion is lost on is the **control
   voltage**, not the PVT corner — and the budget never named it.

   **A separate, larger finding this does not fix**, restated on better
   evidence by **DR-012** (#394). The loop **does** miss the ratified ≤ 1 ns
   Lock criterion in its own undisturbed steady state, and no window change can
   make it do so without making the flag lie — but not at the corner this
   paragraph previously named. `sim/supply-sensitivity`'s 45-point
   steady-state grid, re-read as a population in
   `records/20260916-051708-8cedbba.md`, settles at **1.227 ns** at
   `ff`/27 °C/3.63 V and **1.049 ns** at `typical`/−40 °C/3.63 V — both
   stationary to ≈11 ps across the run's late window and cross-checked from
   the PFD's UP/DN pulse-width difference to better than 2.3 %. The
   **1.796 ns** previously quoted for `ff`/125 °C/3.63 V is **not a steady
   state**: that run was stopped at ≈1.3 of the loop's slowest time constant
   with the phase still falling (2.518 ns one window earlier), so it is an
   upper bound on a decaying tail and the settled value there is unmeasured.
   The detector agrees with the criterion at both settled violations — each
   carries `FAIL:lock` in the source record — which is Decision 4 of DR-010
   reporting correctly, not failing. **DR-025 later narrows which of the two
   is evidence about a rule-compliant part** — `ff`/27 °C/3.63 V was run at a
   band the [band-selection rule](#band-selection-rule) does not select — and
   changes nothing about the detector's behaviour at either. See
   [Verification owed](#verification-owed).
3. **T4/T5 are unverified below 25 MHz.** The detector was characterized at
   f_ref = 25 MHz only. Its assert hold-off is an *absolute* time set by a weak
   pull-up charging a MOS cap, so at the 1 MHz bottom of the reference range
   the hold-off is of order one reference period, where the flag would be
   expected to **chatter**. The record makes no claim at 1 MHz, and neither
   does this specification.

Item 3 is open and is listed in [Verification owed](#verification-owed);
items 1 and 2 are kept above as the history of two targets that are now met,
not as open gaps.

**Corner binding**: `ss` / 125 °C / 2.97 V at code 3 for the window width, the
assert time and the deassert latency; `fs` / −40 °C / 3.63 V at code 6 for the
*narrowest* window. T1′ therefore binds at `fs` / −40 °C / 3.63 V and T2′ at
`ss` / 125 °C / 2.97 V — the two edges of the band bind at opposite corners,
which is why the window must be checked against the whole grid at once rather
than at a nominal point, and why no single geometric re-size could fix T2′
without risking T1′ (see gap 1 above). **Which bundle T1′ binds at is itself a
measured result, not "the fastest one":** untrimmed it was `ff`, and with the
trim rule applied it is `fs`, because every bundle is pulled toward the same
reference-condition target and which one ends up narrowest at its own PVT
extreme then depends on that bundle's own voltage/temperature spread
(in situ at 4 ns of phase error: `fs` 1.1221 ns, `ss` 1.1357 ns, `typical`
1.1434 ns, `sf` 1.1450 ns, `ff` 1.1598 ns). Neither edge moves when the eight
passive
corner bundles are added to the five MOS ones: `delaywin_3v3`'s load is an
`nfet_03v3` wired as a MOS capacitor, not a device from the PDK's `moscap`
family, so the window rides entirely on the MOS axis (measured over all 13
bundles, in the 117-point-per-sizing sizing ladder in
`20260915-202802-79c0cee`, in the 117-point-per-code trim map in
`20260917-185928-8adff3d`, and in this record's own 117-point PVT grid).

Note that the window is an **absolute** number of nanoseconds (it is an
inverter-chain delay), so the *phase* band it implies is a fixed time, not a
fixed fraction of a cycle — it is a much tighter fraction of a cycle at 25 MHz
than at 1 MHz.

## Kvco

**Target: ≤ 150 MHz/V at every legal operating point** — "legal" meaning under
the [band-selection rule](#band-selection-rule). This is the bound DR-001
Decision 1's fixed passive filter is sized against, and DR-006 sizes the real
filter against the per-band table rather than against the bound.

**Kvco is specified as a per-band, per-corner table, not a single coefficient**
(DR-003 Decision 3). The interface is
`sim/vco-tuning-range/corners/20260731-175947-0a12e6c/kvco_by_band.csv` and
`kvco_by_point.csv`.

| Band | Kvco min (MHz/V) | Kvco max (MHz/V) | max Kvco/f_out (per V) |
|---|---|---|---|
| B0 | 1.722 | 4.702 | 0.71 |
| B1 | 2.767 | 7.910 | 0.71 |
| B2 | 4.649 | 13.33 | 0.73 |
| B3 | 7.556 | 23.95 | 0.74 |
| B4 | 12.84 | 45.32 | 0.76 |
| B5 | 21.42 | 81.52 | 0.78 |
| B6 | 38.50 | 135.3 | 0.80 |
| B7 | 67.32 | 205.9 | 0.84 |

| Case | Worst Kvco | Verdict |
|---|---|---|
| Inside 10–200 MHz, band chosen per the rule | **115.8 MHz/V** at `all-fast`/27 °C/2.97 V, B6 @ Vctrl 1.54 V | **inside** the 150 MHz/V bound |
| Inside 10–200 MHz, adversarial band choice | 154.3 MHz/V at `all-fast`/27 °C/3.30 V, B7 @ Vctrl 0.9 V | **over** — this is why the rule is normative |
| Above 200 MHz (the deferred stretch) | 205.9 MHz/V at `all-fast`/125 °C/2.97 V, B7 @ Vctrl 1.5 V | far over; the stretch needs a filter re-design |

Within the v1 band Kvco spans **3.182 … 154.3 MHz/V** across bands and corners.
`Kvco/f_out` spans **0.31 … 0.84 per volt** and rises monotonically with band
code — it **brackets** DR-001's 0.7/V design-intent hand calc rather than
confirming it, and DR-003 Decision 3 withdraws that hand calc as a design
value. Reading 0.7/V as a single number under-predicts Kvco in the top bands,
which are the ones nearest the ceiling where the filter has least margin.

**Uncharacterized**: band-select mirror **mismatch**. Every cited record runs
with `sw_stat_mismatch = 0`, and mirror mismatch directly perturbs the 1.65×
ratio the band-overlap margins depend on.

## Supply range

**Target: 3.3 V ± 10 % (2.97 – 3.63 V).** Device flavor: gf180mcu **3.3 V
thick-oxide** (`nfet_03v3` / `pfet_03v3`) **exclusively** — no dual-flavor
design (DR-002 Decision 3). The **1.8 V core variant is formally deferred past
v1**; DR-001 and DR-002 both record it as a different block, not a variant.

Three separate supply domains, as a pin-list commitment (DR-001 Decisions 2 and
3, and `design/README.md`):

| Domain | Contents | Why separate |
|---|---|---|
| `vdd_vco` / `gnd_vco` | constant-gm bias, band mirrors, V→I converter, 5-stage ring, output buffer, ≈22 pF on-chip decap | the ring is the block's supply-sensitive element; [supply sensitivity](#supply-sensitivity) is written against *this* rail |
| `vdd_div` | ÷2/3 chain, output mux, retiming flop | keeps divider switching noise off the VCO rail |
| `vdd_ref` | PFD, charge pump, `cp_dumpbuf`, lock detector | reference-domain switching, and the charge pump's own bias |

Corner binding: **n/a** — the supply is the independent variable every other
row's corner binding is stated against. All three supply points (2.97 / 3.30 /
3.63 V) are swept on every campaign.

---

# Consumers

**This block's consumers are part of its spec** (2am cross-cutting rule 9,
`2AMLogic/2am` `REUSE.md` §"Adopt or record", ratified 2am#899, widened
2026-09-21 to same-PDK sub-blocks and cross-repo clock interfaces). A repo
becomes a consumer of this block exactly when `2AMLogic/2am` `repos.yml`
records a `consumes: [gf180-pll]` edge on it. **As of a live read of that
file at commit `9032d1d`, 2026-09-21, three repos do**: `gf180-tmds-tx`,
`gf180-usb2-phy`, and one private full-chip canary. Each gets a row set
below. "Unknown" is a legitimate row value (the consumer states no bound);
an unnamed consumer or an unstamped row is not.

The machine-readable integrator view this section's Meets/Unknown column is
checked against — top cell, port list, netlist/GDS paths, measured area,
maturity rung — lives at [`manifests/integrator.json`](../manifests/integrator.json),
not duplicated here.

## gf180-tmds-tx — DVI-mode TMDS transmitter (gf180mcu)

[`gf180-tmds-tx`](https://github.com/2AMLogic/gf180-tmds-tx) `README.md`
(§Scope, read at commit `8578f8b`, 2026-09-15) states: *"Not in scope: the
PLL. It comes from a sibling canary; specify the interface to it, including
the jitter budget, and stop."* — the sibling is never named. The numeric
interface contract is `spec/tmds-tx.md` §2 / DR-0004, read at the same
repo's commit `595b5c1` (2026-09-15):

| Requirement | Consumer's value (`gf180-tmds-tx` @ `595b5c1`) | This block's ratified spec | Verdict |
|---|---|---|---|
| Reference input | 27.000 MHz, single-ended CMOS, ±100 ppm | [Reference input](#reference-input): 1 – 25 MHz | **Not met** — 27.000 MHz is 2 MHz (8 %) above the ratified 25 MHz ceiling |
| Output ("bit-rate clock"), 720p60 target | 742.5 MHz | [Output band](#output-band): 10 – 200 MHz, ratified; measured ceiling 247.8 MHz at one fast-corner point (`all-slow`/−40 °C/3.63 V) is evidence, not a ratified extension | **Not met** — over 3.7× the ratified ceiling, and over 3× even the unratified measured point |
| Output ("bit-rate clock"), 480p fallback | 270 MHz | same | **Not met** — 35 % over the ratified 200 MHz ceiling, and 9 % over the unratified 247.8 MHz measured point |
| PLL-attributable jitter | ≤ 0.10 UI peak-to-peak on the bit-rate clock (≈135 ps @ 742.5 MHz, ≈370 ps @ 270 MHz) | [Period jitter](#period-jitter): ≤ 1.0 % of the output period, RMS — a different quantity (RMS-of-period vs. peak-to-peak-in-UI) at a different frequency | **Unknown** — no closed-loop jitter measurement exists at either requested frequency (both are outside the ratified band), and the unit mismatch means an in-band number would still need an explicit conversion before comparison |
| Clock relationship | bit-rate and pixel-rate clocks delivered as a fixed, edge-aligned 10:1 pair | n/a — this block has one output (`CLK`) and a static integer divider ratio `N` = 4 – 64 in the *feedback* path, not a second, pixel-rate output | **Not met as stated** — supplying both outputs described would need a second divided output or a different integration architecture, neither of which exists here |

Both requested frequencies exceed the ratified [output band](#output-band)
ceiling, and the reference frequency separately exceeds the ratified
[reference input](#reference-input) ceiling. This is the mismatch
[`gf180-tmds-tx#194`](https://github.com/2AMLogic/gf180-tmds-tx/issues/194)
(open, `loom:operator-only` as of 2026-09-21) exists to resolve, naming three
options: (a) this repo extends its output band, (b) `gf180-tmds-tx` takes a
lower-rate clock and multiplies/serializes locally, or (c) a different,
named clock source. **This section does not decide that question.**
Extending the ratified [output band](#output-band) past 200 MHz is a scope
change [Output band](#output-band) already prices as non-trivial: past
200 MHz the extracted Kvco reaches 206 MHz/V, past the fixed loop filter's
bound, so the stretch needs a filter re-design or a finer band map, not just
more Vctrl — it is not undertaken by this PR. When `gf180-tmds-tx#194`
decides, the outcome is carried here as a spec row change or a new decision
record.

## gf180-usb2-phy — USB 2.0 device PHY (gf180mcu)

[`gf180-usb2-phy`](https://github.com/2AMLogic/gf180-usb2-phy) records
`consumes: [gf180-pll]` in `2am/repos.yml` (@ `9032d1d`) with the comment
*"clock source not yet named in the repo; the kit PLL per product's block
matrix"*. That repo's own ratified spec (`spec/usb2-device-phy.md` §7, read
at commit `e831a7b`, 2026-09-05) states a **12 MHz external
crystal/resonator** as its reference clock and a 12 MHz UTMI interface
clock — it names no PLL-derived clock requirement anywhere in its ratified
target table.

| Requirement | Consumer's value (`gf180-usb2-phy` @ `e831a7b`) | This block's ratified spec | Verdict |
|---|---|---|---|
| Any clock this block would supply | **Unknown** — not stated in `gf180-usb2-phy`'s own ratified spec; the `repos.yml` edge comment itself says the source is unnamed | n/a — nothing named to check a ratified row against | **Unknown** |

## Private full-chip canary

`2am/repos.yml` (@ `9032d1d`) records a third `consumes: [gf180-pll]` edge,
on a private full-chip canary. Per this repo's own `CLAUDE.md` ("nothing
about ... the contents of other 2AM Logic repositories belongs in this
one"), no requirement rows or other content from that repo are reproduced
here — a private repo is also not a public audience for a public spec
section. What is stated publicly is the edge's existence and its date. If
that consumer's own requirements are ever made public, this section gains a
row set for it the same way the two above have one.

## Mechanism for future consumers

A new row set is added here the same way the three above were: a `consumes:
[gf180-pll]` edge appears in `2AMLogic/2am` `repos.yml`, this section
records the consumer's stated requirements (or the literal value `Unknown`
where none is stated, with a note naming where was checked) against this
block's ratified rows, and a verdict is recorded. Findings about a
consumer's *own* block belong on that consumer's repo, not here (the
`sky130-sar-adc#346` pattern cited in `2am/REUSE.md`) — this section records
what a consumer *requires* of this block, not defects in the consumer's own
design.

---

## Anchor index

Every anchor `sim/` cites against `spec/pll.md#…`, and where:

| Anchor | Section | Cited by |
|---|---|---|
| `#output-band` | [Output band](#output-band) | `sim/vco-tuning-range/records/20260731-175947-0a12e6c.md`, `…-081628-239e73b.md`, `sim/vco-tuning-range/testbench/run.sh` |
| `#kvco` | [Kvco](#kvco) | same three |
| `#supply-sensitivity` | [Supply sensitivity](#supply-sensitivity) | `sim/vco-tuning-range/records/20260804-211600-f599a65.md` (migrated successor to `20260731-184845-0a12e6c.md`, DR-007 Amendment A4), `…-100401-07f4b7b.md`, `sim/vco-tuning-range/testbench/run_supply.sh` |
| `#period-jitter` | [Period jitter](#period-jitter) | same three, plus `sim/README.md`'s worked example |
| `#lock-time` | [Lock time](#lock-time) | `sim/README.md` worked example, `sim/harness/README.md`, `sim/harness/cli.py` |

**Two deliberate non-anchors.** A mechanical
`git grep 'spec/pll.md#' -- 'sim/*'` also matches two strings that are *not*
citations and for which no section is created here:

- `spec/pll.md#anchor` in `sim/README.md` — metasyntax in the sentence that
  *defines* the citation format ("a ratified spec line (`spec/pll.md#anchor`)").
- `spec/pll.md#example` in `sim/tests/test_harness.py` — a fixture string in a
  unit test for the harness's claim-string handling.

Neither is a claim made by an evidence record, so neither creates an obligation
on this file. Every other match resolves to a section above.

## Verification owed

What this specification asserts that `sim/` does not yet substantiate. Each
line is a *known* gap, listed so that a reader auditing the table does not have
to reconstruct it from the status column.

| Row | What is owed | Whose campaign |
|---|---|---|
| [Period jitter](#period-jitter) | the **output-band** axis of that sweep, below its top — the temperature × supply axis is retired by the row above, and **the binding f_out = 200 MHz top of [Output band](#output-band) is no longer owed**: `sim/period-jitter-band-top` ran its 45-point grid on 2026-11-29 (`sim/period-jitter-band-top/records/20261129-120623-f196fea.md`) at 0.0628–0.3825 % RMS, PASS at every corner, each point at the band code the normative [band-selection rule](#band-selection-rule) selects — which does not hold one band code across the 200 MHz grid (band 6 at 34 of the 45 points, band 7 at the other 11), so the loop gain the one fixed filter sees varies 1.6× across it against 1.05× across the 150 MHz grid. What no record covers: no closed-loop point of either campaign is at the 10 MHz floor of the band, and the open-loop band sweep (B0 → B6) remains nominal temperature and supply only | `period-jitter` (#13, closed) at 150 MHz and `period-jitter-band-top` (#503) at 200 MHz, both measured; the band floor and the open-loop band sweep's temperature and supply axes have no owning campaign |
| [Reference spur](#reference-spur) | **the mandated 45 PVT points at the binding f_out = 200 MHz** — restated from "the remaining 40 points [at 150 MHz], and a direct 200 MHz measurement" by DR-024 Decision 3, because completing the 150 MHz grid would produce 40 more numbers that still have to be scaled by +2.50 dB before they can be read against this row's line. The closed-loop measurement itself exists at 150 MHz (`sim/reference-spur/records/20260816-132150-5f405e7.md`, 5 spanning corners, not superseded), and its two cold corners do **not** clear −55 dBc once scaled to 200 MHz (−54.5 and −54.9 dBc). The binding-point sweep is `sim/reference-spur-band-top`, **run to completion 2026-11-22** (record `sim/reference-spur-band-top/records/20261122-174251-f9f5a7c.md`, batch backend, ngspice-47/open_pdks `f6eeac7`, 45 of 45 points valid): **34 points clear −55 dBc and 11 miss it**, worst **−49.69 dBc** at `sf`/−40 °C/3.30 V; of the two cold corners the 150 MHz scaling flagged, `sf`/−40 °C/2.97 V passes directly at −64.77 dBc while `ff`/−40 °C/3.63 V misses at −53.51 dBc. The line does not move (DR-024 Decision 2): the direct measurement is a **FAIL** against it, and the disposition of the 11 misses — design change or a ratified spec decision through `spec/` — is now the open item this row tracks. DR-028 quarantines the record from point-for-point composition with ngspice-46-era figures; the −61.71 → −53.51 ngspice-46→47p1/PDK shift at the pilot corner is documented (`sim/BATCH-LOCAL-EQUIVALENCE-PILOT-2026-11-14.md`, 2026-11-22 addendum) but not decomposed for this deck (#549). Its derivation shows the normative [band-selection rule](#band-selection-rule) does not hold one band code across the 200 MHz grid (band 6 at 34 of the 45 points, band 7 at the other 11), which is why the measurement is configured per corner; the per-part consequence of that split is #534's, not this row's. **Not owed against this row**: the statistical half of the spur, which no closed-loop campaign here measures — see the derivation's own "which of these rows a measurement may be read against" | **#533** (`reference-spur-band-top`, the campaign run). Re-pointed off closed issue #145 by [DR-024](decision-records/DR-024-reference-spur-binding-point-owner-and-mismatch-relation.md) Decision 1 — attribution and scope; no target moves. The closed-loop **statistical** spur is **unowned** |
| [Lock time](#lock-time) | cold-start acquisition including cycle slipping — the closed-loop measurement itself now exists (`sim/lock-time/records/20260831-052456-effc505.md`, full 270-run PVT × N grid against the design's own `lock_detector` criterion): 22 PASS / 233 FAIL / 15 ERROR of 270; most `cold` FAILs read as a transient window too short for the detector to assert rather than a broken loop, and the majority of `relock` FAILs are not yet attributed to a cause (see `sim/CHARACTERIZATION.md`'s `lock-time` row and #284). **The re-take of that grid is no longer held.** DR-013 Decision 7 held it until #411 landed a window meeting Decision 4's ≤ 1.65× spread target, because the grid's verdicts are taken against the design's own `lock_detector` and would otherwise be read against a window that was about to move. #411 has landed that window (`sim/lock-detector/records/20260919-002812-1b12179.md`, observable spread 1.53–1.58×, T1′ and T2′ both met), so the hold is **released** and the re-take is owed on its own merits. Anyone re-running it must configure the lock detector's trim per the [Lock-detector window trim-code rule](#lock-detector-window-trim-code-rule) — the 233 FAILs above were taken against the untrimmed cell and are not comparable point-for-point to a re-take at the rule's codes | #163 (`lock-time`); hold released by #411 |
| [Reference input](#reference-input) | **Three things, not the sweep itself:** (1) the **2 unmeasured points** of 288, `wlevel` and `wworst` at `fs_125c_3.30v` — 286 are measured, and making these two record evidence takes the deck fix and a full 288-point re-run (#680, DR-045 Decision 1); (2) the contract's **closed-loop disposition** (#499); (3) the **detector-gain question** — whether a legal reference changes `kd` is not established, because the charge resolution behind the ratios is not (DR-045 Decision 2). All 288 points were executed on the ngspice-47 executor, record `sim/reference-input-contract/records/20261221-053627-de47ed5.md` — 44 of 45 PVT corners pass both acceptance bounds the record takes from the spec: 1 ns on the reference-induced shift **alone** (not a showing that the Lock criterion is met, because the loop's own settled static phase is a separate, unsummed term that already exceeds 1 ns) and 1 % of `d_ref` for duty and the `d_fb` control. The manifest's own `d_ref ≥ 0` and 288-point checks are separate, and both fail. In the 25 MHz open-loop test, 0.2·VDD–0.8·VDD levels shift the sampled instant at 44 corners by 0.0035 to 0.0185 ns; over all 45, the 5.00 ns (10–90 %) edge shifts it by -0.2538 to 0.3315 ns and 30 % / 70 % duty by 0.0000 ns / 0.0000 ns, against the 5 ps resolution floor at every corner. 2 of the 288 executed points are **unmeasured** at `fs_125c_3.30v` (`wlevel` and `wworst`: the `UP` latch's DC solution starts high there, so `UP` rises only twice in the window and the deck's fixed `rise=3` index finds nothing to time. A local two-point re-run with `UP`/`DN` pinned low, a diagnostic and not record evidence, gives `d_ref` +388.3 ps and +4.5 ps (shifts of +0.0062 ns and -0.3777 ns, inside the 1 ns bound)). **Two measured misses are on the record's face**: with all three limits applied, `d_ref` is negative at 7 of the 9 `fs` corners (-218.7 … -4.4 ps), violating the manifest's `d_ref ≥ 0` guard. That guard is a deck sanity check and not a spec limit: the sign follows from timing at mid-rail, and the shifts of both signs are inside the graded 1 ns bound. At 125 °C it is +26.5 ps at 2.97 V and unmeasured at 3.30 V. Separately, measured against its ideal-reference value, the detector gain at a legal slow-edge reference is 0.5724 … 0.6658× at the 3 failing pairs and 1.0280 … 1.1650× at the 3 passing ones — 3 of 6 gain checks outside ±20 %. The shift bound is at nominal skew only (`sw_stat_mismatch = 0`, no mismatch allowance), and the charge resolution behind the `kd` ratios is not established, so neither the failing nor the passing gain checks are an established gain result (DR-045 Decision 2); the record fails six 288-point measurement-coverage checks, and #680's measurement criterion remains open pending operator disposition. *Superseded history, from before record `20261221-053627-de47ed5` — none of it is current:* `sim/reference-input-contract`'s manifest, deck and reduction were committed and self-checking, and none of its 288 declared points was measured (the full mandated 45-point PVT grid × six `REF` waveform variants — the ideal pulse every other record here drives, plus one at each stated boundary of the [Reference input](#reference-input) contract and one at all three at once — plus an 18-point detector-gain slice at three corners). What was owed was then an aligned simulator, not compute (DR-035): the grid was submitted to the batch backend and 118 of the declared points ran, of which all 12 convergence failures were the `wedge` variant — the full-rail 6.25 ns ramp that *is* the edge-rate budget's binding 5.00 ns point — on the job image's ngspice-42; the same −40 °C points converge 6-of-6 on the ngspice-46 this repository pinned. There was no route to a complete grid on that image at any budget, so the prerequisite was the image realigned to the pin (**#680**; raised as option 1 on now-closed #536, required rather than preferred since DR-035). The three lines it discharges stayed budget until it had a record. DR-039 then found that the image signed off ngspice-46 and the −40 °C `wedge` probe converged 6 of 6, with the grid then still unrun. | **#499** (`reference-input-contract`, which owns the contract's closed-loop disposition and takes its evidence from record `20261221-053627-de47ed5`); **#680** (unmet 288-point measurement criterion); the numeric reference-jitter limit stays unowned (DR-019) |
| [Reference input](#reference-input) | **the `20·log₁₀(N)` in-band transfer figure — MEASURED at N = 6, with four named residuals** (DR-027). `sim/reference-phase-transfer/records/20260925-080736-b722f33.md` measures 15.529 … 16.366 dB against the stated 15.563 dB (error −0.035 … +0.803 dB), 5/5 PASS, and measures the roll-off above the loop bandwidth at one frequency (21.6 … 32.7 dB below the in-band figure). What remains owed is **not** the figure: (a) **other N** — this is evidence at N = 6 only, and extending it needs a `vco-tuning-range`-derived `vstart` table at another (N, band, f_out) triple; (b) **a swept transfer function** rather than two frequency points, which is #509's "option 1" and would let the loop bandwidth be read off this measurement instead of cited from `sim/loop-dynamics`; (c) **the remaining 40 PVT points**, on `sim/reference-spur`'s own justification for the same 5-corner subset; (d) **the passive process axes**, held at typical. Note also that this record is **not** evidence about lock — the design's own detector does not assert at four of its five corners at that release point **with the window trim at effective code 0, not at the code 8 the decks programmed**: all three records were taken on the pre-DR-026 netlist that leaves `LDT3` unconnected at `pll_top` (#515), so the detector saw `code & 0b0111` = 0, the narrowest window the trim offers and not a code the [trim-code rule](#lock-detector-window-trim-code-rule) selects for any bundle. The measured transfer is unaffected — the trim pins reach only `delaywin_3v3`, and the detector's outputs drive nothing inside `pll_top` — so nothing above moves; what the code-0 scope costs is the lock remark's reach (DR-027 Amendment A1; record Limitations (6); row 16 and #437 own the lock question) | **#509** (`reference-phase-transfer`) — figure **measured**; (a)–(d) unowned; DR-027 (the measurement, its limits, and its non-effect on the row below), Amendment A1 (the effective trim code the three records ran at) |
| [Reference input](#reference-input) | a numeric reference-jitter limit to replace the current exclusion — which needs the closed-loop noise bench, i.e. this repository's noise methodology, **not** the closed-loop lock bench, and is a different ask from the transfer figure in the row above (DR-027): that row has now *measured* the gain a known step is multiplied by, and this row needs a statistical reference-jitter spectrum pushed through that gain into an output jitter allocation. One of the two inputs exists; the other does not. **It has no owner, and this row now says so rather than naming one.** Its prerequisite is a closed-loop reference-noise methodology, which does not exist: #520 (the successor to issue #505, closed, which was itself the successor to issue #13, closed too — DR-023) closed on DR-032's bound of the block's own generators, which does not push a reference spectrum through the loop; the reference-jitter limit is a further measurement on top of that methodology and is unowned today. The exclusion itself is defensible and is restated with its boundary in [Reference input](#reference-input); what is owed is the number, and its input-side half (`dtdv_worst`, the AM-to-PM coefficient at the worst legal reference slope) is a deliverable of the campaign two rows above | **unowned** — sequenced behind #520 |
| [Power](#power) | a measured `vdd_ref` domain current, and a closed-loop total | #14 (`supply-sensitivity`) |
| [Supply sensitivity](#supply-sensitivity) | **Budget 2 is measured; the excursion question is decided, and what is owed is ratification and a re-take** (DR-021, DR-037): the closed loop consumes 0.385 … 0.846 V of the control window across the full 2.97–3.63 V rail, which meets the re-derived 1.2 V budget at all 15 (bundle, temperature) cells (worst `ss`/−40 °C at 0.71×) and missed the superseded 0.6 V figure at **9 of the 15** (worst 1.41×) — a miss that stays recorded. The quantity that must not erode is the 53 mV window margin at `ss`/−40 °C/3.63 V. Two residuals. (a) **The passive process axes** — every input is pinned `res_typical`/`moscap_typical`/`mimcap_typical`, and C1 alone spans 107.1–133 pF over corners (DR-006), so nothing bounds this consumption, or the 53 mV, over the loop filter's own spread. (b) **The 10 of 45 rows the source grid flags as still converging**, nine of which sit in cells that exceeded the superseded 0.6 V figure — their settled `vctrl_avg_v` would move the consumption and the 9-of-15 count, which is why those figures are the count on *that* grid and #437's re-take is entitled to another. Criterion 1b of the deck now grades the re-derived budget and the measured window (DR-037 Decision 5); no run has exercised that change yet | **#437** (b, the trimmed-window full-grid re-take, the first run of the revised criterion 1b); (a) unowned; DR-037's ratification is the two-key route |
| [Output duty cycle](#output-duty-cycle) | the design does not meet its own 45 % floor at 7/90 measured points (`fs` bundle, `lo` edge, nominal-or-above supply); post-extraction re-run; the on-die divider's own input capacitance is not modelled (this record's 50 fF load is external-only) — the measurement itself now exists (`sim/output-driver/records/20260817-100354-0e9cfc9.md`, 90 points) | #144 (`output-driver`); #18 (extraction) |
| [Output levels and drive](#output-levels-and-drive) | post-extraction re-run; the on-die divider's own input capacitance is not modelled (this record's 50 fF load is external-only) — the loaded-output swing/edge-rate measurement itself now exists and PASSES at every point (`sim/output-driver/records/20260817-100354-0e9cfc9.md`, 90 points) | #144 (`output-driver`); #18 (extraction) |
| [Lock detector](#lock-detector) | **T1′ and T2′ are both met** at the trimmed `delaywin_3v3` under the [Lock-detector window trim-code rule](#lock-detector-window-trim-code-rule) (DR-010 → DR-013 → DR-014 → #411): edges [1.14, 1.16) ns at `fs`/−40 °C/3.63 V and [1.78, 1.80) ns at `ss`/125 °C/2.97 V, observable spread 1.53–1.58× against DR-013 Decision 4's ≤ 1.65×. What is still owed against this row: (a) **T4/T5 below 25 MHz** — the detector has only ever been characterized at f_ref = 25 MHz, its assert hold-off is an absolute time, and at the 1 MHz bottom of the reference range that hold-off is of order one reference period, where the flag would be expected to chatter; **unowned**; (b) **discharged at ONE of the two cells DR-013 names — the second is withdrawn** (DR-026, #515). `sim/supply-sensitivity` has been run at the trimmed window and DR-013's window-vs-offset crossing is **measured inside one closed loop** rather than inferred across two campaigns (**#417**, `sim/supply-sensitivity/records/20260920-180604-0f91a9b.md`, `SIM_PICKS='typical -40 ff 27'` at `KWINTRIM=rule`). At `typical`/−40 °C/3.63 V (code 7) the loop settles at a **0.814 ns** static offset and the flag **asserts** — window above the offset, which is what DR-013 inferred; that cell **stands**. At `ff`/27 °C/3.63 V the record states code 11 and the loop **ran at code 3**: `design/pll_top.sch` left the `LDT3` trim MSB unconnected inside `pll_top` (#515), so the detector saw `code & 0b0111` and the run's `1.233 ns` offset / `6.9 nV` flag is an observation at code 3, not at the code the rule selects. **That cell's crossing verdict is withdrawn pending a re-take**, and the withdrawal is not neutral: at code 11 the committed 1872-point code map puts `t_win` at **1.3015 / 1.2801 ns** against the same 1.2331 ns offset, i.e. **above** it, so the re-take is predicted to read `above` and make the cell **`moved`** rather than `confirmed` — a margin of only 3.8–5.5 %, and quoted from a campaign at another f_ref, which is why it is a prediction and not a verdict (`sim/supply-sensitivity/records/20260925-111906-1937f52.md`, which re-simulates nothing). Decision 4's "marginal observer at two corners and a wrong one at one" therefore rests on **one** in-loop cell, not two. **The rest of the residual is coverage, not method**: that record is a declared 2-cell / 6-point subset of the 45-point grid, so every other cell of the campaign is still at the untrimmed cell and the full-grid `20260901-155456-46b92f8` record remains its PVT statement — a trimmed-window **full-grid** re-run of that campaign is **#437**, which now also owns the `ff` cell's re-take and **must be run on a netlist at or after DR-026** (9 of its 45 points carry an MSB-set code and would otherwise be corrupted identically and silently); (c) a **0.02 ns edge refinement at `ff`/−40 °C/3.63 V (code 11) and `ss`/−40 °C/3.63 V (code 3)** — only the coarse ladder ran at those two, so each is bounded to [1.0, 1.2) ns: T1′ is met at both, but their margin is stated as [0, 20) % rather than to 0.02 ns, and the spread figure leans on the `t_win` bound (1.62×) instead of a measured edge there; (d) **extraction (#18) and device mismatch**, both still unquantified — including segment-to-segment mismatch inside one stage's binary trim array, which would appear as trim DNL; (e) **an executable route to the trim rule itself** — DR-022 (#501) measured every quantity `pll_top`'s pads expose against the rule's internal measurand and none selects the code to the accuracy this row's own 1.53–1.58× spread figure assumes, so **every verdict in this row is conditional on a trim that no present bench or tester procedure can perform**. The two candidate routes DR-022 named were a symmetric `REF` phase-step bisection read at `LOCK` and an output-side observation point for `ERR`/`ERRD` (a design change, needing its own decision record); both were blocked behind **#515**, which left `LDT3` unconnected at `pll_top` so only 8 of the 16 codes were reachable on the assembled part. **That obstacle is removed** (DR-026): the label now lands on the pin, `XLD`'s eighth argument reads `LDT3`, all 16 codes are reachable, and `design/lib/check-port-connectivity.sh` fails CI if any committed netlist ever again declares a port nothing inside the subcircuit connects to. **Route 1 has since been measured and does not work**: DR-029 (#527) reads the bisection at the trim rule's own reference condition (`typical`/27 °C/3.30 V, code 7) and finds the step threshold is **2.200 ± 0.200 ns** against a flag window committed evidence puts at **1.3769 … 1.4529 ns** — **+55.5 %**, which at the measured 50.4 ps per trim code is **−12.6 codes** of selection error on a 16-code trim — because a step threshold is a stored-charge question while the flag window is a per-reference-cycle charge balance, an additive difference set by four quantities none of which is the delay chain the trim moves and which no fixed factor removes. The obstacle generalizes to the whole class of `REF`-side stimuli, which is why DR-029 closes the route rather than deferring it. **Route 2 is therefore the only candidate left, and it is unowned**: exposing `ERR`/`ERRD` through matched observation buffers is a `design/` change that still needs its own decision record, which neither DR-022 nor DR-029 authorizes. **DR-022's finding stands in full** — removing an obstacle that would have defeated a route is not the same as having one, and closing the cheaper of two routes is not the same as having the other — see [Executing the rule at test](#executing-the-rule-at-test--the-rule-is-normative-and-on-this-die-it-is-executable-only-in-simulation) | DR-013 (decision, #401); DR-014 (mechanism, #407); #411 (implementation + re-characterization); **#417** (b, discharged at `typical`/−40 °C only); **DR-026 / #515** (b, the `ff` cell withdrawn; e, the trim-MSB wiring); **#18** (d); **#437** (the trimmed-window full-grid `supply-sensitivity` re-run, which now also owns the `ff` cell's re-take); **DR-022; DR-029** (e — route 1 closed negative by #527; route 2 unowned and needs its own decision record); T4/T5 unowned |
| [Lock criterion](#lock-time) | **a design gap, measured, and now narrowed to one corner plus one owed run** (DR-012, narrowed by DR-025): the loop misses the ratified ≤ 1 ns static-phase bound in its own undisturbed steady state at **1 of the 45** mandated corners *at the configuration the normative [band-selection rule](#band-selection-rule) selects* — **1.049 ns** at `typical`/−40 °C/3.63 V, nominal-skew and systematic-only, before `mc-cp-mismatch`'s 0.576 ns statistical term is added. The second violation, **1.227 ns** at `ff`/27 °C/3.63 V, is a correct measurement of **band 6**, which is *not* the band the rule selects there over DR-003 Decision 5's measured 0.9–2.7 V control window (it selects band 5, `Vctrl` 1.967–2.595 V against band 6's 1.008–1.394 V); that cell has never been run closed-loop, so the corner is **neither cleared nor confirmed** and the count returns to 2 of 45 if it misses (`sim/supply-sensitivity/records/20260925-090649-4422f1d.md`, the first re-derivation of the rule against the band map — DR-012 Decision 4b deliberately did not make it). What is *owed* is the rest of the picture, not the existence of the gap: (a) the settled static phase at the **15** further corners that exceed the bound with the phase still decaying — their committed values are upper bounds on a tail, needing `run.sh`'s 36.8 µs settling escalation (≈10 h of ngspice per corner); (b) a **closed-loop** measurement at an (f_ref, N, trim-code) cell other than 12.5 MHz / N = 8 / b1b0 = 10, the only cell characterized — **the cell is now named rather than left open**: f_out = 135 MHz at `ss`/125 °C, band 6 per the rule, which parks at 0.919 / 1.201 / 1.463 V, the lowest rule-compliant parking anywhere in the ratified output band (N = 8 ⇒ f_ref = 16.875 MHz ⇒ one Icp unit leg, b1b0 = 00, per the [Icp trim-code rule](#icp-trim-code-rule)); plus the `ff`/27 °C band-5 run above; (c) the design resolution — **DR-025 narrows DR-012 Decision 7's four candidate loci to one** by eliminating the band-selection axis on measurement: applying the rule across the ratified 10–200 MHz output band still parks some corner at `Vctrl ≤ 1.05 V` at 23 of 39 output frequencies (floor 0.919 V) and still misses the criterion on DR-012 Decision 4a's summed budget at **1397 of 1628** rule-selected points, so the resolution must reduce the pump's residual charge `q_zero` at low Vctrl and no band plan substitutes for it. The earlier entry here — "`ff`/125 °C/3.63 V stands off 1.796 ns" — was a sample on a decaying tail and is withdrawn by DR-012 Decision 2; that corner is neither cleared nor confirmed | #394 (found, closed); #399 (a, the 15-corner settling escalation); **#511** (b and c, via DR-025) |
| [Lock time](#lock-time) | any bound at all on **re-lock after a mid-operation supply excursion** — distinct from row 9's cold-start acquisition. Measured today only as a lower bound: `lock` had not re-asserted 34.4 µs (3.70 τ) after a +10 % step at 2 of 3 sampled corners (DR-011) | #395 |
| [Area](#area) | **the block-level numbers are no longer owed** — a floorplan exists (`layout/floorplan/PLL-FLOORPLAN.md`) and all four non-passive sub-blocks are drawn, DRC-clean, LVS-matched and measured off committed GDS by `python3 layout/run_pv.py area`, which is what DR-016 amends the row on and DR-017 refreshes it against. What remains owed is (a) an **assembled `pll_top`**, which would replace the ×1.25 top-level overhead factor — the only estimated term left in the row — with a measured extent, and (b) the loop filter's own **layout**, whose 36,936 µm² (20.5 % of the block sum) is still DR-006's device-data calculation ×1.15, not a drawn cell. **These two are now also the only triggers for a downward re-amendment of the row** (DR-017 Decision 3): the block-level reduction levers refresh the measured table, not the budget | #17 (top-level assembly, and the loop-filter layout with it), #18 (extraction) |
| [Kvco](#kvco), [Output band](#output-band) | Monte Carlo band-select mirror mismatch; **post-extraction re-run of every VCO number** | #15, #18 |
| [Multiplication ratio](#multiplication-ratio) | post-extraction retiming setup margin at N = 64, 200 MHz — the thinnest margin in the block at 6.1 % of a VCO period | #18 |

