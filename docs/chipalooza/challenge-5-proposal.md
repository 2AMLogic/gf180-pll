# Chipalooza Challenge #5 (GF180MCU / Wafer.Space) — integer-N PLL proposal

Submission target: Open Circuit Design's Chipalooza Challenge #5 (GF180MCU
test chip fabricated through Wafer.Space), 3.3 V digital / 5.0 V analog rail
structure, same as Challenge #3 unless that challenge's own rules page states
otherwise. This repository has not observed a published, dated submission
deadline for Challenge #5 as of this document's writing — none is asserted
here; the operator submitting this proposal should confirm the current
deadline directly against the challenge's own rules page before emailing it.

**Source repository**: `2AMLogic/gf180-pll` (public, Apache-2.0 — see §8).
Every number in §5 is transcribed from this repository's own append-only
`sim/` evidence, with a dated citation to the record it came from — nothing
here is asserted without a re-runnable testbench, per `CLAUDE.md`'s "no claim
without a testbench."

This document is written to be emailed verbatim as the block's public
proposal. It contains no personal or institutional identifiers; a designer
CV and a test-equipment list, if needed, are separate attachments the
submitting operator supplies outside this repository.

**Maturity note, stated up front rather than left for a reader to discover.**
This repository is, at the time of writing, **schematic-complete and at a
first assembled top level**: each PLL sub-block's drawn, DRC-clean and
LVS-matched state is the generated table in `layout/STATUS.md`,
and the assembled `pll_top` GDS is committed but is not signoff — one
inherited DRC violation, top-level LVS still to run, area over the ratified
row (§6). Every §5 number is therefore a *schematic-level* simulation result:
extracted-netlist re-verification of that top level is still to be run.
This proposal documents the block honestly at that maturity: §5's
target-specification table reports what the schematic-level `sim/` evidence
shows, marks every row met or unmet against `spec/pll.md` (**ratified with
amendments** on 2026-09-08 via #1, with two rows explicitly carved out and
still unratified — see §5.0), and does not assume or forward-cite work that
has not happened. Top-level DRC/LVS closure and post-layout
re-verification are open items (§7), each tracked by its own
issue in this repository, not silently implied by this document's existence.

---

## 1. Type of IP block

An integer-N, ring-oscillator, Type-II charge-pump phase-locked loop:
current-starved 5-stage ring VCO (8 overlapping geometric bands), a
phase-frequency detector and charge pump, a fixed passive R–C loop filter
with a 2-bit charge-pump current trim, a cascaded ÷2/3 feedback divider
(integer N = 4–64), and a digital phase-window lock detector. Architecture is
captured in
[`spec/decision-records/DR-001-pll-architecture.md`](../../spec/decision-records/DR-001-pll-architecture.md).
That record is **ratified** (2026-09-08, #1), as are DR-002, DR-003, DR-005,
DR-006 and DR-007. The other records stay `proposed` until they pass their
own ratification: DR-004/008/009/012 because they are not on
`spec/pll.md`'s `Consumes:` line (DR-004 and DR-008 predate the
ratification; DR-009 and DR-012 were created after it), and DR-010 onward
because they were created after that date — see
[`spec/README.md`](../../spec/README.md) for the convention. The target
specification those records feed, [`spec/pll.md`](../../spec/pll.md), is
itself **ratified, with amendments** (#1, closed 2026-09-08), and §5's
verdicts are stated against that ratified table. See §5.0 for the two rows the
ratification explicitly carved out.

---

## 2. I/O list, including test ports

### 2.1 Rails: this design is 3.3 V-only and does not yet exercise the Challenge's 5.0 V rail

Per [`spec/pll.md`](../../spec/pll.md)'s "Supply range" row (target #18), this
block is built **exclusively** on gf180mcu's 3.3 V thick-oxide devices
(`nfet_03v3`/`pfet_03v3`) — DR-002 Decision 3 explicitly rejects a dual-flavor
design, and the 1.8 V core variant is deferred past v1. **No 5.0 V-class
device (`nfet_06v0`/`pfet_06v0`) appears anywhere in `design/`.** This is the
single most load-bearing disclosure in this proposal: the Challenge #5 brief
asks that "analog blocks should operate across 3.3–5.0 V," and this design,
as it exists today, does not — it would need a design extension (most
plausibly, an on-die 5.0 V→3.3 V regulation stage, or simply leaving the
analog 5.0 V rail unconnected and drawing every domain from the digital
3.3 V rail with the harness's approval) before it exercises that rail at all.
Nothing in §5 reports a measurement above 3.63 V, and no row in §5 is stated
as "met" against a 5.0 V condition it was never run at.

### 2.2 Pad table, mapped to the Challenge #5 slot budget

`design/pll_top.sch`'s exported port list
(`design/netlist/pll_top.spice`, `.subckt pll_top REF B0 B1 B2 CPB0 CPB1 LDT0
LDT1 LDT2 LDT3 P0 P1 P2 P3 P4 P5 SEL0 SEL1 SEL2 SEL3 SEL4 SEL5 IBN ICN IBP
ICP CLK DIVOUT FB LOCK VCTRL + VDD VDD_VCO GND_VCO VDD_DIV VSS`) is the port
list this table maps, unedited, onto the Challenge #5 budget as this
repository understands it: one bandgap-referenced bias voltage, up to 2
bandgap-referenced current sources, up to 24 digital control inputs, up to 12
digital test outputs, up to 4 shared analog lines, up to 4 dedicated pads, SPI
control documented in the harness, and no transcribed line at all for
supply/ground pads. **That budget is transcribed here, not authored here** —
the challenge's own rules page is the authority, and the submitting operator
should confirm these slot counts against it in the same pass that confirms the
deadline (see this document's opening note). The rail line is written as an
*absence* rather than left out, because it is load-bearing: this block asks for
**five** supply/ground pads, and the table's own rail rows are what forbid
sharing them down — `VDD_VCO`/`GND_VCO` "must not be tied to the same physical
rail node as `VDD`", and `VDD_DIV` is "kept separate from the other two for the
same reason". A harness that budgets rails per block therefore has to be told
that number, and until this revision the totals paragraph below did not state
it at all.

| Signal(s) | Dir | Challenge slot | Count used | Notes |
|---|---|---|---|---|
| `VDD`, `VSS` | supply | supply/ground pad — 3.3 V digital rail | — (rail) | PFD, charge pump, `cp_dumpbuf`, lock detector domain (`vdd_ref` in `spec/pll.md`'s naming) |
| `VDD_VCO`, `GND_VCO` | supply | supply/ground pad — 3.3 V digital rail (proposed, see §2.1) | — (rail) | VCO bias/ring/output-buffer domain, kept electrically separate from `VDD`/`VSS` by design (DR-001 Decisions 2–3) specifically so ring switching noise does not couple into the reference domain; **must not be tied to the same physical rail node as `VDD` on the harness board**, even though both are proposed at 3.3 V |
| `VDD_DIV` | supply | supply/ground pad — 3.3 V digital rail (proposed, see §2.1) | — (rail) | ÷2/3 chain, output mux, retiming flop domain — kept separate from the other two for the same reason |
| `REF` | in | digital control input (budget ≤ 24) | 1 of 24 | Reference clock, CMOS square wave, rising-edge triggered, 1–25 MHz (`spec/pll.md#reference-input`); duty cycle 30–70 % (only pulse-width margin, not sampled phase, is duty-sensitive — the PFD's edge detectors fire on the rising edge only) |
| `B0`, `B1`, `B2` | in | digital control input | 3 of 24 | VCO band select (3-bit, 8 bands). **Static configuration only** — no on-chip auto-calibration FSM exists (DR-001 Decision 2); a system must apply the [band-selection rule](../../spec/pll.md#band-selection-rule) itself |
| `CPB0`, `CPB1` | in | digital control input | 2 of 24 | Charge-pump current trim (2-bit, 4 codes). **Not discretionary** — required to be set from `f_ref` per the [Icp trim-code rule](../../spec/pll.md#icp-trim-code-rule) |
| `LDT0`…`LDT3` | in | digital control input | 4 of 24 | Lock-detector window trim (4-bit, 16 codes). **Not discretionary** — required to be set once per part at test, from that part's own measured comparator-window delay, per the normative [Lock-detector window trim-code rule](../../spec/pll.md#lock-detector-window-trim-code-rule) (DR-014, DR-015). Same static-configuration idiom as `CPB0`/`CPB1`; nominal/unprogrammed code is 1000 (8) |
| `P0`…`P5`, `SEL0`…`SEL5` | in | digital control input | 12 of 24 | Feedback-divider configuration: `P5..P0` is each ÷2/3 cell's per-cycle mode; `SEL5..SEL0` is a one-hot chain-length code. Together they set `N = 2^k + Σ P_j·2^j (j<k)` for one-hot `SEL_(k-1)=1`, covering the ratified N = 4–64 range. Static configuration; the loop re-locks after any change (no glitch-free on-the-fly modulus switching, DR-001 Decision 3) |
| `IBN`, `ICN`, `IBP`, `ICP` | in | **does not fit the ≤ 2 bandgap-referenced current-source budget — open item, see §7** | 4 requested vs. 2 offered | Charge-pump / bias-mirror reference currents. **Every closed-loop `sim/` record in this repository drives these from ideal current sources at 4× the unit-leg current** — the bias generator that would derive them from a single bandgap-referenced current is "a separate, unbuilt block" (quoted verbatim from the Limitations field of `sim/pll-top-smoke/records/20260802-160926-8456ff3.md` and of `sim/supply-sensitivity/records/20260901-155456-46b92f8.md`; the lock-time, output-range, period-jitter and reference-spur records drive the same ideal sources without restating why — an earlier revision attributed the phrase to all of them, which `sim/lib/check-bias-drive-claims.sh` now fails). This is not a Challenge-specific gap invented for this proposal; it is a standing, disclosed limitation of the design today |
| `VCTRL` | analog, iopin | shared analog line (budget ≤ 4) | 1 of 4 | Loop-filter control voltage — a slow-moving DC/low-frequency analog test point, well suited to a multiplexed line. Usable window 0.9–2.7 V (DR-003 Decision 5) |
| `CLK` | out, dedicated | dedicated pad (budget ≤ 4) | 1 of 4 | PLL output clock, 10–200 MHz across the 8 bands (per-operating-point band selection; DR-038). **Needs a low-resistance, dedicated path** — a shared-mux line's added series resistance and capacitance would degrade the measured edge rates and duty cycle (`spec/pll.md#output-duty-cycle`, `#output-levels-and-drive`) directly |
| `LOCK` | out | digital test output (budget ≤ 12) | 1 of 12 | Digital lock-status flag from the phase-window comparator (DR-002 Decision 4). See §5's Lock detector row for the two disclosed gaps in this signal's own assert/deassert behavior — it is a real, measured signal, not an idealized one |
| `DIVOUT`, `FB` | out | digital test output (budget ≤ 12) | 2 of 12 (proposed) | Divider-chain diagnostic taps: `DIVOUT` is the one-hot-muxed chain output before retiming, `FB` is the retimed signal actually fed back to the PFD. Exposing both as test outputs (rather than only `FB`) lets a bench test independently check the divider's raw ratio against the retiming flop's contribution — proposed, not load-bearing; a minimal test plan could omit `DIVOUT` |

**Totals against the Challenge #5 budget**: 0 of 1 bandgap-referenced bias
voltage (this block draws no bandgap reference of its own — see the `IBN`/
`ICN`/`IBP`/`ICP` row), **4 requested vs. 2 offered** bandgap-referenced
current sources (open item, §7), 22 of ≤ 24 digital control inputs (18 without
the lock-detector trim; `LDT0`–`LDT3` add 4, leaving 2 slots of headroom — see
DR-015), 1–3 of ≤ 12 digital test outputs (`LOCK` alone, or `LOCK`+`DIVOUT`+`FB`),
1 of ≤ 4 dedicated pads, 1 of ≤ 4 shared analog lines, 5 supply/ground pads
(`VDD`, `VDD_VCO`, `VDD_DIV`, `VSS`, `GND_VCO` — three supplies the rail rows
above require be *distinct nodes* rather than one rail fanned out on the board,
plus two grounds, which §4's step 1 ties at a single low-impedance reference
off-die). Every *budgeted* category **except the
current-source count** fits inside budget with real headroom; the
current-source mismatch is the one place this design does not fit the
harness as specified, and it is stated as such rather than glossed over.

**The rails are the one line with no budget to fit inside**: the transcribed
budget above has no slot count for them, so five is a *request* — and until
this revision it was not even that, because the totals paragraph claimed to
cover every category while silently omitting the five pads without which
nothing on this die powers up. The submitting operator should confirm what the
harness offers for rails in the same pass that confirms the slot counts and the
deadline.

**Every number in that paragraph is the sum of the rows above it**,
machine-checked rather than maintained by hand:
`design/lib/check-io-list-coverage.sh` fails this repository's CI if a
category's total stops matching the pad rows carrying that slot, if a pad row's
slot is one the transcribed budget does not name, if a category the budget
names has no total, or if a "K of M" count quotes a budget M the transcription
does not have. That last class of drift is not hypothetical — this paragraph
read 18 of 24 digital control inputs against a real 22 for three days (issue
#441, DR-015), because a total is the cheapest thing in a document to leave
behind when the rows above it change.

### 2.3 What's dropped, multiplexed, substituted, or new relative to this repo's own port list

- **Nothing in `design/pll_top.sch`'s port list is dropped.** Every pin the
  schematic exposes is mapped to a slot above.
- **No pin is proposed as new** relative to the schematic — `DIVOUT` and `FB`
  are both already top-level pins of the committed design, simply optional
  as *test* outputs versus load-bearing feedback. **`LDT0`–`LDT3` are the
  same case, not a third one**: they are neither dropped nor newly added
  relative to this repo's own port list — they already exist as top-level
  `pll_top` ports (PR #418, commit `bfde9893`), mapped above in the exact
  same static-configuration-input idiom `CPB0`/`CPB1` already use (see
  DR-015).
- **`SPI control` does not apply.** This block has no addressable
  configuration register — its 21 configuration bits (`B0..B2`, `CPB0..1`,
  `LDT0..3`, `P0..5`, `SEL0..5`) are static levels, not an SPI-programmed
  state, and nothing in `design/` implies an SPI interface. A harness wrapper
  that drives these 21 lines from its own SPI-to-parallel shift register
  (rather than 21 dedicated harness pins) is a harness-side integration
  detail, not a change to this proposal's I/O list. (`REF`, the reference
  clock, is deliberately excluded from this count — it is a continuously
  toggling signal, not a static configuration level — which is why this
  count is one less than §2.2's "22 of ≤ 24 digital control inputs" total.
  The prior revision of this sentence read "18 configuration bits" for the
  17-bit set that existed before `LDT0`–`LDT3` were pins at all — an
  off-by-one that predates this change and is corrected here alongside the
  `LDT0`–`LDT3` addition.) That arithmetic is now machine-checked too:
  `design/lib/check-io-list-coverage.sh` expands the bus list in this
  sentence and fails if the stated count disagrees with what it expands to, if
  a bit named here has no pad row in §2.2, if those rows span more than one
  Challenge slot, or if a pin sharing their slot is dropped from this count
  without being named in this bullet as excluded — which is the only reason
  `REF` may be missing from it.
- **The 4-vs-2 current-source shortfall (§2.2) is the one real gap.** Closing
  it needs a bias-generator sub-block this repository has never designed —
  either a real bandgap-referenced current mirror producing all four
  polarities/magnitudes on-die from the harness's ≤ 2 supplied currents, or
  a negotiated harness accommodation. Neither exists today; see §7.

---

## 3. Functional description

`REF` (1–25 MHz CMOS) and the divider's feedback edge (`FB`) drive a
phase-frequency detector (`design/pfd.sch`) whose UP/DN outputs steer a
charge pump (`design/cp.sch`) into a fixed passive R–C loop filter
(`design/loop_filter.sch`, R ≈ 77 kΩ / C1 ≈ 121 pF / C2 ≈ 2.0 pF at typical
27 °C), producing the control voltage `VCTRL` that sets the frequency of a
5-stage current-starved ring VCO (`design/vco.sch`) across 8 overlapping
geometric bands (`B0`–`B2`) spanning 10–200 MHz at v1. The VCO's output
(`CLK`, buffered through a tapered three-stage inverter chain) also drives a
cascaded ÷2/3 feedback-divider chain (`design/divider_chain.sch`, six
identical ÷2/3 cells plus a one-hot output mux and a VCO-clocked retiming
flop) that divides the output down to `FB`, closing the loop at the
configured integer ratio N = 4–64. A digital lock detector
(`design/lock_detector.sch`) monitors the PFD's UP/DN outputs through a
phase-error window comparator and asserts `LOCK` once the error has stayed
inside a fixed window continuously long enough to charge a Schmitt-triggered
integrating node — a passive monitor, not a self-calibration mechanism. The
charge-pump current trim (`CPB0`/`CPB1`) is a required, not discretionary,
configuration input: because the loop filter is a single fixed passive
network, the trim is what lets one filter cover the full 25:1 reference-
frequency range while holding ≥ 45° phase margin (the [Icp trim-code
rule](../../spec/pll.md#icp-trim-code-rule)).

The complete top-level assembly (`design/pll_top.sch`) is verified, at one
nominal corner, to acquire and hold lock from a real frequency error
(`sim/pll-top-smoke/records/20261120-025417-fe7841e.md`, all 7 checks PASS on the frozen assembly).
Most of the circuitry described above also exists as drawn geometry: **the four
PLL sub-blocks** the layout effort partitions this design into — VCO,
PFD + charge pump, divider chain, lock detector — each have a block GDS whose
drawn, DRC-clean and LVS-matched state is the generated table in `layout/STATUS.md`. The passive loop filter is drawn as well (issue #748), and
all five are assembled into one `pll_top` GDS (issue #297) that is not yet
signoff-clean; §5's area row still quotes the loop filter as computed from
its sized devices. §6 gives the per-block table, the evidence paths, and
what is still open.

---

## 4. Bench test plan

All measurements below use only the pads in §2.2 — `REF`, `B0..B2`,
`CPB0..1`, `LDT0..3`, `P0..5`/`SEL0..5`, the four bias-reference currents
`IBN`/`ICN`/`IBP`/`ICP`, `CLK`, `LOCK`, and (optionally) `DIVOUT`/`FB`; none
require the Challenge's shared analog mux beyond `VCTRL`. **Every pin §2.2
maps is named by some step below**, which is a CI-enforced property of this
document rather than a claim (`design/lib/check-io-list-coverage.sh`) — an
earlier revision of this plan silently omitted both the bias references and
the lock-detector trim, and neither omission is one a bench operator could
work around from the rest of the text.

1. **Bring-up / DC sanity.** Power `VDD`, `VDD_VCO`, `VDD_DIV` (all proposed
   at the Challenge's 3.3 V digital rail, §2.1) with `VSS`/`GND_VCO` tied at
   a single low-impedance ground reference. **Supply the four charge-pump /
   bias-mirror reference currents from external sources before anything else
   is expected to work**: `IBN` and `ICN` are sourced *into* the die from the
   supply side, `IBP` and `ICP` are sunk *out of* the die to `VSS`, each at
   the 8 µA every closed-loop record in this repository drives them with
   (`.param iunit=8u` in the decks of `sim/period-jitter`,
   `sim/reference-spur`, `sim/supply-sensitivity`, `sim/pll-top-smoke` and
   `sim/output-range`; and, for `sim/output-range`, `IUNIT=8u` in its testbench
   script; the lock-time campaign instead takes it from the `iunit` entry of
   the `params` object in its `tb.json` manifest, since its decks set no value
   of their own; the polarity is those
   decks' own `iibn vdd ibn` / `iibp ibp 0`). Current, setting sites and polarity are all
   machine-checked against the committed decks
   (`sim/lib/check-bias-drive-claims.sh`) — an earlier revision of this step
   sent the reader to a `.param` line `tb_lock_time.sp` does not contain.
   There is no bias generator on
   this die — §2.2's 4-requested-vs-2-offered row and §7 item 6 are that
   same fact stated against the Challenge's budget — so with these four pins
   unconnected the charge pump passes no current and **no step below
   functions at all**. Confirm `VCTRL` sits inside its 0.9–2.7 V usable
   window at a chosen static `B0..B2` code with no `REF` applied.
2. **Open-loop VCO characterization.** With the loop broken (or `REF` held
   static so the PFD does not drive the charge pump), sweep `VCTRL` from an
   external source across each of the 8 band codes and measure `CLK`'s
   frequency, confirming each band's range and Kvco against
   `spec/pll.md#kvco`'s per-band table.
3. **Divider ratio check.** Drive `FB`/`DIVOUT` from a known `CLK`-rate input
   (or observe them directly with the loop closed) and confirm the measured
   ratio matches the programmed `P0..5`/`SEL0..5` code, across the N = 4–64
   range.
4. **Program the lock-detector window trim — before any step that reads
   `LOCK`.** `LDT3:LDT0` is not a margin knob: `spec/pll.md`'s normative
   [Lock-detector window trim-code rule](../../spec/pll.md#lock-detector-window-trim-code-rule)
   (DR-014, sized by #411) requires the 4-bit code to be set **once per part
   at test** from that part's own measured comparator-window delay, and
   states in terms that **a part left untrimmed is outside this
   specification** — measured over all sixteen codes, the window's PVT spread
   at any one fixed code is 1.977…1.988× against a band only 2× wide, and
   neither of the two codes that come closest holds it (code 6 falls to
   0.9746 ns, code 7 reaches 2.0029 ns). A part powered up at the
   unprogrammed nominal code 1000 (8) and measured against §5's Lock detector
   row would therefore read as a failure it is not.

   The rule's own measurand is `t_win`, the `ERR → ERRD` propagation delay of
   the `delaywin_3v3` cell at 27 °C and 3.30 V, programmed to the code whose
   `t_win` is nearest 1.343 ns in the logarithmic sense. **`ERR` and `ERRD`
   are internal nodes with no pad in §2.2's list, and this proposal states no
   pad-referred procedure for selecting the code because there is not one** —
   which is now a measured finding rather than an unexamined gap. **DR-022**
   (#501) derives how accurate a substitute would have to be and then measures
   every candidate the pad list offers against the cell's own sixteen-code
   window map over the full 13-bundle, 117-point PVT grid
   (`sim/lock-window-proxy/records/20260925-050022-6d57802.md`):

   - **Reading `CLK`'s free-running frequency is worse than not trimming at
     all** — 2.434× window spread against 1.984× for an untrimmed part, out of
     the ratified band at both edges. The starved ring is biased through poly
     resistors, so a resistor-only process skew moves its period ∓27 % while
     the all-MOS delay chain does not move at all; and across the MOS axis the
     ring's sign is inverted, running *faster* at the corner where the window
     is *slower*.
   - **The best candidate is the `CLK`→`DIVOUT` pad-to-pad skew**, and it is
     still not sufficient: it holds the ratified [1, 2] ns band at all 117
     points, and its worst code error of +2 sits inside DR-022 Tier A's +3
     bound — but at a 1.670× spread against DR-013 Decision 4's ≤ 1.65 ×, a
     target DR-022's binding tier rates as needing a worst code error of
     exactly zero. It is recorded as a
     **characterization aid, not a trim procedure**.

   **What a bench operator should therefore do**, stated as the posture rather
   than as a procedure this proposal cannot substantiate: set `LDT3:LDT0` to a
   deliberate, recorded value; treat that code as a property of every `LOCK`
   measurement taken from the part and report it alongside the result; and do
   not read §5's Lock detector row as met by a part whose code was chosen by
   any means other than the ratified rule. **Two things a reader must not
   miss.** The code space is complete but the *selection* is not: `pll_top`
   used to leave `LDT3` unconnected (**#515**), so only 8 of the 16 codes
   were reachable on the assembled part and the rule's own code 11 was not
   among them — **DR-026** has since connected it, and all 16 codes are
   reachable. And the one route that could have closed the selection gap
   without a design change — a symmetric `REF` phase-step bisection read at
   `LOCK` — has now been measured and **does not work**: **DR-029** (#527,
   closed) finds that the threshold in Δ is not the flag window but the
   window plus an additive time set by the detector's integrator and the
   loop's own bandwidth, **+55.5 %** at the rule's own reference condition,
   worth **−12.6 codes** of selection error on a 16-code trim. **Steps 5 and
   8 below are not valid on an untrimmed part, and no step below discharges
   the trim rule.**
5. **Closed-loop lock acquisition and lock time.** Apply `REF` at a chosen
   frequency with the matching `B0..B2` (band-selection rule) and `CPB0..1`
   (Icp trim-code rule) codes, release the loop from a cold start, and
   measure the time to `LOCK` assertion and to the output frequency settling
   to within the target tolerance. Compare against
   `spec/pll.md#lock-time`'s small-signal 71 µs / 43 µs-floor figures and
   against this proposal's own §5 disclosure that the closed-loop cold-start
   PVT grid has not yet demonstrated a sustained in-window PASS at most
   simulated corners.
6. **Output band, duty cycle, and levels.** Sweep every band code across the
   available supply/temperature range on the daughterboard (environmental
   chamber or temperature-controlled socket) and compare `CLK`'s frequency
   range, duty cycle, and levels against `spec/pll.md`'s Output band,
   Output duty cycle, and Output levels and drive rows.
7. **Reference spur and jitter.** With the loop locked, capture `CLK`'s
   spectrum and measure the ±`f_ref` sideband level against the −55 dBc
   target (`spec/pll.md#reference-spur`); measure period jitter directly on
   a scope/TIA against the 1.0 % RMS draft target
   (`spec/pll.md#period-jitter`). Measure at both 150 MHz and the 200 MHz
   band top. Simulation covers deterministic closed-loop period jitter at
   all 45 mandated PVT points at both frequencies (§5, §7). The random-jitter
   bounds were evaluated at 150 MHz only. The scope/TIA measurement would be
   the first direct measurement of the combined deterministic and random
   jitter at each operating point tested on silicon.
8. **Lock detector window and chatter — at a recorded trim code, which is not
   the same as a trimmed part.** With `LDT3:LDT0` set to the deliberate value
   step 4 requires, perturb the loop (a small `REF` frequency step) and
   observe `LOCK`'s deassert/reassert behavior against
   `spec/pll.md#lock-detector`'s targets, particularly near the bottom of
   the 1–25 MHz reference range where the design's own evidence flags T4/T5
   as unverified. Record the part's trim code with the result: §5's T1′/T2′
   verdict is conditional on the trim rule, so a window measured at some
   other code is not a measurement against that row — and per DR-022 no
   procedure available at these pads selects the rule's code, so **this step
   produces a characterization of the part at a known code, not a T1′/T2′
   verdict.** A related observation is worth taking while the board is set
   up, provided it is read for what it is: step `REF`'s phase by a known ±Δ
   and bisect the Δ at which `LOCK` drops, in both directions. **That
   bisection does not measure the window.** DR-029 (#527, closed)
   characterized exactly this procedure in simulation and returned a negative
   result: the threshold in Δ is the window plus an additive time set by the
   detector's integrator, its trigger threshold, the discharge device and the
   loop's bandwidth — none of them the delay chain the trim moves — so no
   fixed factor removes it. What the bench can usefully confirm is the half
   that came back clean: the deassert is observable at the `LOCK` pad
   promptly and unambiguously, one to two reference periods after the step
   rather than at the nanosecond scale `spec/pll.md`'s large-signal 5.63 ns
   figure would suggest.
9. **Repeat across the daughterboard's available supply/temperature range**
   and record any deviation from §5's simulated PVT grid as a genuine
   silicon finding requiring a new, dated `sim/` record — not folded
   silently into this document, per this repository's evidence-trail
   convention.

---

## 5. Target specification at the Challenge #5 rails (3.3 V; the 5.0 V rail is unexplored)

### 5.0 Citation convention and ratification status

Every row below cites a specific, dated `sim/` record from this repository.
**`spec/pll.md` is status "ratified, with amendments" (issue #1, closed
2026-09-08)** — ratified through this repository's ratification-via-PR
policy, with **two rows explicitly carved out and still unratified** per
DR-007 Amendment A1: [Lock time](../../spec/pll.md#lock-time) (row 9) and
[Lock detector](../../spec/pll.md#lock-detector) (row 16). Row 16's original
T1′/T2′ contradiction has since been resolved (#411 trims the comparator
window; see that row below), but the carve-out stands because T4/T5 remain
uncharacterized below 25 MHz and the row now also rests on a normative trim
rule. Rows marked MET/UNMET below are stated against the ratified targets
except those two, which are stated against the draft and say so. This table
re-derives
min/typ/max directly from the underlying `sim/` evidence rather than treating
`spec/pll.md`'s own summary table as settled, and flags, row by row, where
newer full-PVT-grid closed-loop evidence postdates and updates what
`spec/pll.md`'s own table cites. All evidence is **schematic-level**:
extraction of the assembled top level's parasitics is still ahead (§6, §7);
everything is at the 3.3 V digital rail only,
since no 5.0 V device exists in this design (§2.1).

**This table is complete against `spec/pll.md`, and that completeness is
machine-checked rather than asserted.** Every row of that specification's
summary table appears below with an explicit verdict —
`spec/lib/check-spec-row-coverage.sh` fails this repository's CI if one does
not, and if a row is reported here under a parameter name the specification
does not have. The check was written because one row was missing: **Reference
input** had no row here at all until 2026-09-24, so its unmeasured `budget`
limits and the ideal-reference exclusion for closed-loop jitter and spur were
missing from the table. A row this table cannot substantiate is reported
UNMET.

The same check also requires that **every decision record a specification row
rests on is named by the row reporting it here**, because a row can be
present and still report a reading the specification has moved past. Three
were: until 2026-09-25 the Lock time row read a bare MET without DR-012 (the
Lock criterion it is timed to is not reached at 1 of the 45 mandated corners
at a rule-compliant configuration, with a second owed — DR-012 as since
narrowed by DR-025), the Area
row still described the re-amendment trigger DR-017 replaced, and the
Reference spur row carried neither DR-018's re-priced margin nor any owner
for its unmeasured points.

**Which PVT grid a row was measured on is stated, not assumed.** Most rows
below are stated against this repository's **45-point mandated grid** — the
five MOS bundles (`typical`/`ff`/`ss`/`fs`/`sf`) × three temperatures
(−40/27/125 °C) × three supplies (2.97/3.30/3.63 V), as
`sim/harness/corners.py` defines it. **Eleven rows are not**, and each of them
now says so in its own cell. Nine are measured on a different corner universe:

- **Output band**, **Period jitter (open-loop sensitivity)**, **Power**,
  **Kvco**, and the **Supply sensitivity — AC (ripple) budget** row derived
  from the second of those, all come from the `vco-tuning-range` campaign,
  which runs a **63-point PVT grid** — seven bundles, adding `all-slow` and
  `all-fast`, the two combined bundles that skew every device family together
  (passives included) rather than MOS alone. That is a *superset* of the
  mandated grid, so those worst cases are taken over a wider corner universe,
  and the first four each bind at an `all-slow`/`all-fast` corner the mandated
  grid does not contain.
- **Lock detector** rests on a **13-bundle, 117-point** grid — those seven
  bundles plus the six passive-only ones (`res_ff`/`res_ss`,
  `moscap_ff`/`moscap_ss`, `mimcap_ff`/`mimcap_ss`) — shared by all three
  campaigns that row cites. Unlike `vco-tuning-range`'s, this superset moves
  no number it reports, and the row states why rather than leaving the reader
  to assume it either way.
- **Loop bandwidth**, **Phase margin** and **Lock time (small-signal
  settling)** are measured on **no MOS grid at all**, because their DUT has no
  MOS device in it. `loop-dynamics` sweeps the passive loop filter over **81
  filter-impedance points** — 27 passive-corner bundles (`res` × `moscap` ×
  `mimcap`, each `typical`/`ff`/`ss`) × three temperatures — and declares the
  MOS and supply axes N/A, folding the active devices' spread in as *measured
  extremes* rather than re-simulating them: Icp from `cp-compliance`'s own 45
  PVT corners, Kvco from `vco-tuning-range`'s 63. That is a wider envelope
  than the mandated grid on the axis that sets loop stability, not a narrower
  one, but it is not the mandated grid and this table should not have implied
  it was.

The other two are sampled rather than gridded: **Multiplication ratio**'s 235
points are a deliberately non-rectangular sample of a 61 × 45 cross-product
(see that row), and **Reference spur**'s 5 points are a declared subset of the
45, which that row already said.

Until 2026-09-25 this table said almost none of that. Four rows quoted a
corner a reader could not place, in a column whose every other row meant "of
45"; that was fixed the same day, and fixing it left behind every case a
quoted corner does not reveal. A row can rest entirely on a 13-bundle
campaign and still look clean by quoting two of that campaign's MOS corners,
which is exactly what the Lock detector row did.
`sim/lib/check-pvt-coverage-claims.sh` now fails this
repository's CI if a row quotes a corner outside the mandated grid **or rests
on a record measured outside it** without naming the grid it came from, if a
row names a process bundle `sim/harness/corners.py` does not define, or if a
PVT corner count in a row is neither the mandated grid size nor a count the
cited record's committed per-corner evidence produces.

Since 2026-09-25 it also grades the **converse** claim — a row asserting it
covers the *whole* mandated grid ("Full 45-point PVT grid", "All 45 of the
mandated PVT points", "45/45") must cite records whose committed per-corner
evidence, taken in **union**, contains every one of those 45 points. That is a
point-by-point test rather than a count: 45 measured points that are not *the*
45 fail it, while a grid completed across several partial records passes — the
closed-loop period-jitter row below reached the mandated 45 across five
records covering 1, 4, 8, 18 and 16 points, none of them the grid on its own.
The rule was needed because "of 45" is a legitimate thing for a partly-measured
row to say (**Reference spur**'s "5 of 45 PVT points measured, not the full
grid" is honest and stays legal), so the count rule has to allow 45
unconditionally — leaving the strongest claim a row can make, *I measured all
of it*, as the one claim nothing verified. Thirteen rows across this document
and `sim/CHARACTERIZATION.md` make a full-coverage claim; twelve were already
backed point for point, and the thirteenth — `sim/CHARACTERIZATION.md`'s
Verification-owed cross-reference for period jitter — cited campaign
directories instead of records and now names the five its 45 points come from.

The mandated grid is
computed from the harness, not written into the check, so widening the
temperature or supply axis moves what CI enforces in the same commit. Two
more bullets above were, until **#516**, stated here on a hand check rather
than a machine one — `loop-dynamics`' non-MOS corner axis and
`divider-ratio-chain`'s non-rectangular sample. Both are now read from the
committed record rather than trusted: `sim/lib/check-pvt-coverage-claims.sh`
fails if a row restating `loop-dynamics`' "81 filter-impedance points (27
passive-corner bundles x 3 temperatures)" declaration — in full or as a bare
"81-point" echo — disagrees with the record's own sentence, and fails if a
row's restatement of `divider-ratio-chain`'s "235 points run of the 2835"
declaration, or its "61 distinct N" claim, disagrees with the record's own
declared total or the distinct divide-ratio values its committed
`corners/<record-id>/` file names actually carry. `sim/README.md`'s Summary
record format section ratifies the two sentence shapes this reads.

| Parameter | v1 draft target | Measured / derived (3.3 V) | Verdict | Source (dated) |
|---|---|---|---|---|
| Output band | static-code ceiling 166 MHz — one static band code held across the PVT box reaches up to 166 MHz, with gaps below it where the code must be re-selected (12.5–14.5, 21.0–24.4, 34.0–43.7, 57.2–75.7, 94.4–133.4 MHz); 10–200 MHz only as a per-operating-point envelope (DR-038, **proposed** — pending two-key ratification; the ratified wording is 10–200 MHz continuous) | Floor 6.449 MHz (`all-fast`/125 °C/2.97 V); ceiling 247.8 MHz (`all-slow`/−40 °C/3.63 V); 0 non-monotonic curves of 504; worst adjacent-band overlap 27 %. **Measured over this campaign's 63-point PVT grid, a superset of the 45-point mandated grid** (§5.0) — both binding corners are `all-fast`/`all-slow` bundles the mandated grid does not contain. **That overlap figure is mismatch-off**, and per-instance mismatch is now measured against the same inequality rather than argued about: `sim/vco-tuning-range`'s joint two-band draw takes both bands of an adjacent pair from **one** mismatch draw, each at its own end of the 0.9–2.7 V control window, so `f_max(band b) ≥ f_min(band b+1)` is answered **on one die** and the overlap ratio is itself a per-sample quantity. Its one-sided 3σ low tail clears the 1.0 coverage-hole floor at every sampled point — 11/11 PASS over 2200 joint draws, 200 per point — and its worst value is 1.13935, at `ss`/125 °C/3.63 V on the B3→B4 pair, which is the very point the systematic 27 % above is the worst of (systematic ratio 1.26784 there). So roughly half the deterministic overlap margin is spent on mismatch, and at the thinnest of the 11 sampled points only 42.8 % of it survives. Two limits travel with that. The sample is a justified subset — **8 of the 45 mandated PVT points** (all five mandated MOS bundles at the deterministically thinnest pair, the remaining three vertices of the temperature × supply box at `ss`, and three further band pairs at one corner) and four of the seven adjacent pairs. And the margin survives because the dispersion is largely **common-mode**: the measured per-draw correlation between a pair's two frequencies runs from 0.8874 to 0.9958, and the independent-draw reading — pushing each band to its own opposite tail, which double-counts that common mode — would have failed 10 of the 11 points | **MET as a per-operating-point envelope** (open-loop characterization); static-code ceiling 166 MHz with gaps below it (DR-038, proposed); **no coverage hole under per-instance mismatch at any sampled point**, but that sample is 8 of the 45 mandated PVT points and four of the seven adjacent pairs, so the statistical half of this row is bounded **where it was sampled, not over the grid** | `sim/vco-tuning-range/records/20260731-175947-0a12e6c.md`; `sim/vco-tuning-range/records/20260927-220631-546a397.md` (the joint two-band mismatch draw, whose per-point reduction is committed at `corners/20260927-220631-546a397/per_point.csv` and whose 2200 per-draw ratios are in `corners/20260927-220631-546a397/mismatch.csv`); `sim/vco-tuning-range/records/20260927-214737-546a397.md` (that campaign's committed negative control — `repeat`/`vary`/`gate` at the same points, re-checkable from its own bytes with no simulator; re-qualified under the `f6eeac7` re-pin, on batch-fleet receipts, by `sim/vco-tuning-range/records/20261228-015130-7926b7d.md` (#826), which supersedes it — the same 25 points, 75 of 75 legs PASS, re-checkable from its manifest with no simulator) |
| Output band, **closed-loop** | Same, at any legal (N, band, `f_ref`) | Full 45-point PVT grid at both drawn-band edges (90 runs, `pll_top` DUT): **0 of 45 corners reach a sustained in-window PASS at either edge**. **That baseline was re-run on the batch backend on 2026-11-11 and did not reproduce.** `20261111-184929-73837b9` supersedes it in full — the same deck re-expressed as a `sim/harness` manifest, the same `90 rows`, of which **7 are unmeasured** (transient convergence aborts, per-job budget timeouts and spot reclamations, each recorded as no-measurement and never as a simulator verdict) — and its row-by-row comparison against the August union is a **recorded NO-GO**: **28 of 90 rows** fall outside the per-row tolerances that re-run proposed before it ran, which were not widened afterwards, and the cause of the divergence is not established (the Darwin arm64 → Linux x86_64 and PDK-pin deltas sit in that record's own provenance, read with DR-028 and DR-039). The divergence reaches this row's own headline rather than stopping at its margins: **2 rows** come back PASS where the August grid had none, both at the `hi` edge (`fs`/−40 °C/3.30 V and `ss`/−40 °C/3.63 V). So the zero above is the August baseline's figure and is **not** confirmed by a second run; what both records agree on is the weaker claim the verdict actually rests on — no corner reaches a sustained in-window PASS at **both** edges, and the `lo` edge PASSes nowhere in either | **UNMET / open finding** — closed-loop band-edge settling has not yet been demonstrated within the campaign's own measurement window at any corner, in either record. The re-run **strengthens** this verdict rather than softening it: the campaign's own reproduction gate is NO-GO, so the per-row figures above are the August baseline's and stand unreplicated — which is a weaker evidentiary position than the row held before 2026-11-11, not a stronger one | `sim/output-range/records/20261111-184929-73837b9.md` (the current record — the harness-form re-run of the full grid on the batch backend, superseding the August full-grid baseline outright, reproduction gate NO-GO); `sim/output-range/records/20260819-160843-4e32f91.md` (the August full grid this row's headline figures are taken from); `sim/output-range/records/20260819-190341-70a4128.md` (supersedes that record's single `ff`/27 °C/3.30 V `hi` row only, replacing a hand-killed ERROR with a reproducible CAPPED/stall characterization — still not a PASS; re-qualified 2026-11-17 under open_pdks `f6eeac7` by `sim/output-range/records/20261117-174951-33cbd72.md`, which re-runs that single row at the grid's own seed and completes: FAIL verdict, DN guard PASS — under the re-pinned PDK the transient no longer stalls, and the CAPPED row was a budget non-verdict, not a simulator verdict) |
| Reference input | 1–25 MHz CMOS square wave into `REF`, rising-edge triggered; duty 30–70 %; V_IL ≤ 0.2·VDD, V_IH ≥ 0.8·VDD; edge rate ≤ 5 ns (10–90 %); **reference-source quality explicitly excluded from the jitter and spur budgets** | **The electrical waveform sweep ran at 25 MHz in open loop. Before DR-045 there was no waveform-sweep record.** Every testbench in this repository that drives `REF` and has produced a record reporting a jitter, spur or phase-noise number drives `REF` the same way — an ideal full-rail 0 → VDD pulse, 200 ps edges, nominal 50 % duty. `grep -nE '^[vb][a-z0-9_]*\s+ref\s+0' sim/*/testbench*/*.sp sim/*/testbench*/*.spice` lists the REF sources. `sim/lib/check-ref-drive-claims.sh` reports the current deck counts and identifies three exceptions, each with a record. `sim/reference-input-contract`'s deck, below, varies the reference *waveform* deliberately and **carried no record until 2026-12-21** (it now holds `20261221-053627-de47ed5`, below). `sim/reference-phase-transfer`'s deck (#509, DR-027) and `sim/lock-window-bisection`'s deck (#527, DR-029) do have records, and both drive `ref` from a behavioural source rather than a `pulse()` — the former to displace the reference edge **in time** so it can move mid-run, the latter to switch between two pre-step/post-step `pulse()` trains for its own phase-step bisection — but neither reports a jitter or spur number: `reference-phase-transfer` reports the 20·log₁₀(N) transfer this row's own exclusion asserts, and `lock-window-bisection` reports the `LOCK`-pad deassert latency and trim-code viability DR-029 characterizes (a negative result for that route), which is why the scoped claim above survives both their existence. (That scoping is not a form of words: `sim/lib/check-ref-drive-claims.sh` refuses to let a deviating deck carry a record at all unless a named decision record re-argues the premise for it, and DR-027, DR-029 and DR-045 provide those arguments.) So no simulation *result* had varied the ≤ 5 ns edge-rate budget or the 30–70 % duty range, or swept the level limits, until the record below. The level had moved once, incidentally: the supply step in `sim/supply-sensitivity` holds `REF` at 3.30 V while the rail rises to 3.63 V, a high level of 0.909·VDD on that plateau (inside the V_IH limit). Until 2026-09-25 this row stated that uniformity over *decks* rather than over *records*, and offered a `sim/*/testbench/*.sp` glob as the proof — a glob that could not return the one deck which contradicts it, because that deck is `.spice` and landed in the very change (#518) that wrote the sentence. `sim/lib/check-ref-drive-claims.sh` now fails this repository's CI if a command quoted as evidence has a file glob its own pattern can outreach, if an unscoped uniformity claim is false over the decks that command reaches, or if a deck that varies the reference waveform ever produces a record — the last being the one that matters, since the closed-loop jitter and spur figures in this section assume an ideal reference. `spec/pll.md` stated levels and edge rate as **budget**, and duty as an argument from `design/pfd.sch` rather than a result, until DR-045. **A campaign for it now exists; until 2026-12-21 it had measured nothing**: `sim/reference-input-contract` holds the DUT at `sim/pfd-deadzone`'s operating point (`pfd_cp`, 25 MHz, Vctrl = 1.65 V, Icp code b1 b0 = 10) and sweeps the `REF` *waveform* instead — the ideal pulse above, plus 0.2·VDD – 0.8·VDD levels, 5.00 ns 10–90 % edges, 30 % and 70 % duty, and one variant at all three limits at once. Its graded quantity is the per-corner shift of the reference-path set delay `d_ref` (reference mid-rail crossing → the instant the PFD acts on it, i.e. the phase the detector sampled), against the 1 ns static-phase bound of the [Lock criterion](../../spec/pll.md#lock-time); the duty row's rising-edge-only argument is stated falsifiably as ≤ 1 % of `d_ref` between 30/50/70 % duty. Manifest, deck and reduction are committed and self-checking; **all 288 declared points were executed on the batch backend; 286 of them carry `d_ref` and 2 are unmeasured at `fs_125c_3.30v` — see the verdict cell** (45 mandated PVT corners × 6 waveform variants, plus an 18-point detector-gain slice at three corners). A campaign directory is not evidence; the record's numbers are quoted in this row and in DR-045. **Earlier executor limitation (DR-035).** The grid was submitted to the batch execution backend this repository's operating rules require for a multi-corner run; 118 of the 288 declared points executed, and **all 12 convergence failures among them were the same waveform variant** — `wedge`, the full-rail 6.25 ns ramp that places the 10–90 % edge rate at exactly the 5 ns budget, i.e. the binding point of the line it exists to test. 8 of 20 `wedge` points converged on the job image's **ngspice-42**, and every one of the −40 °C points failed; the same six −40 °C points converge **6 of 6** on the **ngspice-46** this repository pins (#259, DR-028). On that image the campaign had no route to a complete grid at any spend, and the missing points are not a random thinning but precisely the ones that test the edge-rate budget, at precisely the cold corners where a slow edge is hardest. That partial run is not committed — a grid that lost the binding point of its own budget is evidence about the simulator, not about the contract. DR-035 also declines to retune the deck's solver options until ngspice-42 converges, because that would move the numbers and forfeit the stated comparability with `pfd-deadzone`, to suit a simulator this repository does not pin. **Update (DR-045, #680, 2026-12-21): the executor is now ngspice-47; all 288 points were executed, with 286 completed.** All six cold `wedge` pilot jobs converged with `d_ref` equal to DR-039's ngspice-46 values to the six significant digits printed. The separate grid record `sim/reference-input-contract/records/20261221-053627-de47ed5.md` covers 288 jobs. 44 of 45 corners pass the shift reduction, seven of those fail the `d_ref ≥ 0` guard, and one corner is incomplete (5 ps floor); -0.5198 to 0.4569 ns worst-case sampled-instant shift against the 1 ns bound over the 44 fully measured corners; 2 `fs` points unmeasured at `fs_125c_3.30v` (the `UP` latch starts high, leaving no third rise for the `rise=3` measure; local diagnostic with `UP`/`DN` pinned, DR-045; owned by #499); `d_ref` negative at 7 `fs` points (detector acting before the reference's mid-rail crossing, `d_ref ≥ 0` guard missed); zero-offset charge secant (ΔQ/400 ps, not a locked-loop gain), against its ideal-reference value, 0.5724 … 0.6658× at the 3 failing pairs and 1.0280 … 1.1650× at the 3 passing ones at a legal reference — 3 of 6 secant checks FAIL. The shift bound is at nominal skew only (`sw_stat_mismatch = 0`, no mismatch allowance), and the charge resolution behind the secant (`kd`) ratios is not established, so neither the failing nor the passing secant checks are an established gain result (DR-045 Decision 2). | **At 25 MHz in open loop the edge-rate shift is within 1 ns at all 45 corners. The unfloored duty criterion remains open. Levels were measured at 44 corners.** The 288-delay coverage requirement is **NOT MET** (286 measured). Three of six zero-offset charge-secant checks failed at unresolved charge resolution in the 2026-12-21 batch run (record `sim/reference-input-contract/records/20261221-053627-de47ed5.md`, DR-045): 44 of 45 corners pass the shift reduction, seven of those fail the `d_ref ≥ 0` guard, and one corner is incomplete (open-loop delay shifts). The deck compares each shift with 1 ns and applies a 5 ps floor to the 1 % duty and feedback-control checks. The manifest's own `d_ref ≥ 0` and 288-point checks are separate, and both fail. In the 25 MHz open-loop test, 0.2·VDD–0.8·VDD levels shift the sampled instant at 44 corners by 0.0035 to 0.0185 ns; over all 45, the 5.00 ns (10–90 %) edge shifts it by -0.2538 to 0.3315 ns and the 30 % / 70 % duty shifts print as 0.0000 ns / 0.0000 ns. Both duty extremes match the printed 50 % delay at all 45 corners. The 5 ps grading floor exceeds every 1 % limit, so the unfloored criterion remains open. 2 of the 288 executed points are **unmeasured** at `fs_125c_3.30v` (`wlevel` and `wworst`: the `UP` latch's DC solution starts high there, so `UP` rises only twice in the window and the deck's fixed `rise=3` index finds nothing to time. A local two-point re-run with `UP`/`DN` pinned low, a diagnostic and not record evidence, gives `d_ref` +388.3 ps and +4.5 ps (shifts of +0.0062 ns and -0.3777 ns, inside the 1 ns bound)). **Two measured misses are on the record's face**: with all three limits applied, `d_ref` is negative at 7 of the 9 `fs` corners (-218.7 … -4.4 ps), violating the manifest's `d_ref ≥ 0` guard. That guard is a deck sanity check and not a spec limit: the sign follows from timing at mid-rail, and the shifts of both signs are inside the graded 1 ns bound. At 125 °C it is +26.5 ps at 2.97 V and unmeasured at 3.30 V. Separately, measured against its ideal-reference value, the zero-offset charge secant (ΔQ/400 ps, not a locked-loop gain) at a legal slow-edge reference is 0.5724 … 0.6658× at the 3 failing pairs and 1.0280 … 1.1650× at the 3 passing ones — 3 of 6 gain checks outside ±20 %. The shift bound is at nominal skew only (`sw_stat_mismatch = 0`, no mismatch allowance), and the charge resolution behind the secant (`kd`) ratios is not established, so neither the failing nor the passing secant checks are an established gain result (DR-045 Decision 2). The missing delays leave #680 open. #499 owns the closed-loop disposition. Until that record this cell read *budget, never measured* for the three electrical lines, and the evidence cell keeps that history. The half of this row a reader must not skip is the exclusion: **the closed-loop jitter and spur figures in this section cover the block's own contribution, measured or derived against an ideal reference** (scope of that premise: [`check-ref-drive-claims.sh`](../../sim/lib/check-ref-drive-claims.sh)). Reference phase noise inside the loop bandwidth reaches the output multiplied by 20·log₁₀(N) — 12 dB at N = 4, 36 dB at N = 64 — so a system integrating this block must budget its own reference against that multiplication; this proposal does not do it for them. **That multiplication is now measured on this design rather than quoted from theory (DR-027, #509)** — `sim/reference-phase-transfer` applies a single known 1 ns reference phase step inside the closed loop and reads the consequence differentially against a paired control run, measuring the in-band transfer at **15.529 … 16.366 dB against the 20·log₁₀(6) = 15.563 dB the formula gives** (error −0.035 … +0.803 dB, 5/5 corners PASS at N = 6), and measuring the roll-off above the loop bandwidth at one frequency as **21.6 … 32.7 dB below** that in-band figure. So an integrator budgeting against the multiplication is budgeting against something this design has been shown to do, to about 1 dB, at one N. **Two distinct benches, and only one of them now exists.** A reference-*perturbation* bench exists and has produced that measurement; the reference-*noise* bench a numeric reference-jitter limit additionally needs — a statistical phase-noise spectrum pushed through that gain against an output jitter allocation — still does not, and is DR-020's recorded methodology gap for a *reference* spectrum — the random-jitter work that #520 (the successor to #505, itself closed) carried ended in DR-032's bound of the block's **own** generators, which pushes no reference spectrum through the loop. Until 2026-09-25 this row said only "converting the exclusion into a numeric reference-jitter limit needs a reference-perturbation bench that does not exist", which conflated the two. `spec/pll.md`'s own Verification-owed line for this row used to name issue #12, which is **closed** and whose subject is closed-loop lock acquisition — so the work was, until recently, unowned. **DR-019** fixes that attribution in the ratified table: the levels/edge-rate/duty sweep is owed from **#499** (the campaign above), and the reference-jitter limit is recorded as **unowned**, sequenced behind a closed-loop reference-noise methodology that still does not exist (DR-032 bounds the block's own generators, not a reference spectrum) — deliberately not re-pointed at #13, which is itself closed, because naming a plausible-looking owner is what hid this obligation in the first place. DR-019 excludes the reference source’s own phase noise. The block’s reference-input path remains inside its budget. DR-045 identifies `dtdv_worst` as the reciprocal slope of the applied linear ramp. It estimates fixed-voltage crossing sensitivity. The detector’s `UP` timing response to an input voltage perturbation remains unmeasured. **None of the electrical-contract lines was a measurement until DR-045**, and that record is unchanged by any of this: the transfer measurement exercises the *exclusion*, not the levels, the edge rate or the duty range, and **DR-027 Decision 5 says so explicitly rather than letting a measurement in the neighbourhood soften a verdict.** DR-027 also re-argues, rather than re-asserts, the ideal-reference premise this whole section rests on — `sim/reference-phase-transfer` is a deck that varies the reference and *does* have records, so the surviving claim is narrower than it was: **no record reporting a jitter or spur number varies the reference waveform** (that campaign reports a transfer, in dB, and no jitter or spur number). DR-019 Amendment A2 carries the same narrowing, and `sim/lib/check-ref-drive-claims.sh` enforces it | `spec/pll.md#reference-input` (the contract and the exclusion); DR-019 + its Amendment A2 (the owner, the exclusion's boundary, and the narrowed ideal-reference premise); **DR-027** (the measured transfer, its four named limits, and why it does not move this verdict); `sim/reference-input-contract/testbench/` (manifest, deck and reduction); **DR-045** (the measured contract, the ideal-reference premise re-argued for displacement only, and DR-039's cross-version comparison for the six ngspice-47 pilot `d_ref` measurements only); `sim/reference-input-contract/records/20261221-053627-de47ed5.md` (the full-grid record, batch backend); `sim/reference-phase-transfer/records/20260925-080736-b722f33.md` (the measured 20·log₁₀(N) transfer, 5/5 PASS at N = 6; superseded by `20261120-151718-d0000b5.md` under the `f6eeac7` re-pin, whose transfer checks stay 5/5 PASS); issue #499 (open) |
| Reference input — frequency coverage | 1–25 MHz | `f_ref` spans the whole ratified range: the small-signal `loop-dynamics` cross-product is evaluated at 1/2/4/8/16/25 MHz (the six reference frequencies the [Icp trim-code rule](../../spec/pll.md#icp-trim-code-rule) is stated at), and closed-loop transients run at 1.25/5/20 MHz (`lock-time`, N = 4/16/64 at f_out = 80 MHz), 6.25/12.5 MHz (`supply-sensitivity`) and 25 MHz (`period-jitter`, `reference-spur`). | **MET as a swept operating condition.** | `sim/loop-dynamics/records/20260731-202550-82af5a9.md` (the 1–25 MHz small-signal axis); `sim/lock-time/records/20260831-052456-effc505.md` (closed-loop `f_ref` = 1.25/5/20 MHz) |
| Multiplication ratio | N = 4–64, every integer | 61 distinct N exercised at 200 MHz, 0 ratio errors of 235 chain points; worst retiming setup margin 6.1 % of a VCO period (302.83 ps of a 5 ns period, `ss`/125 °C/2.97 V). **Those 235 points are a deliberately non-rectangular sample of the 61-N × 45-corner cross-product — 235 of its 2835 cells, not a grid** (§5.0): all 61 N run at two stress corners only — `ss`/125 °C/2.97 V and `ff`/−40 °C/3.63 V, 61 points each — while the full 45-point mandated grid runs at N ∈ {4, 33} (86 points) and, at N = 64, thinned to the 2.97 V supply that is the retiming worst case (14 points, plus 1 nominal); a 10 MHz input-rate check at N ∈ {4, 64} adds the last 12. So "every integer" is verified at the two corners where retiming is hardest, and the mandated grid is verified at three values of N — which is what the full cross-product was traded for | **MET** | `sim/divider-ratio-chain/records/20260802-100727-082c879.md` (chain — the `sim/harness`-migrated successor to `sim/divider-ratio/records/20260731-171817-0a12e6c.md`, which is where the chain bench also moved into its own campaign directory; a tooling migration, not a value correction — the superseded record's 235 points, its 61 distinct N and its 3.0283e-10 s worst setup margin at `ss`/125 °C/2.97 V are all reproduced, per that record's own numeric-agreement check), sibling flop/cell records same date |
| Integrated RMS jitter | not spec'd (DR-002 Decision 5) | n/a by design — never presented as a spec'd figure | **N/A, by design** | `spec/pll.md#integrated-rms-jitter` |
| Period jitter (open-loop sensitivity) | ≤ 1.0 % RMS, conditional on ≤ 20 mV pp `vdd_vco` ripple | Worst 2.51 % RMS at 100 mV pp ripple (`all-slow`/−40 °C/2.97 V, band 5); implies 0.50 % RMS at the 20 mV pp budget, leaving headroom for an unmeasured random component. **Measured over this campaign's 63-point PVT grid, a superset of the 45-point mandated grid** (§5.0) — the binding corner is an `all-slow` bundle the mandated grid does not contain. **That grid sweeps one ripple frequency, f_osc/16**; the same record's separate 6-point ripple-frequency sub-sweep, at 27 °C / 3.30 V / band 5 only, reaches 3.24 % RMS at f_osc/4, and the record withholds extrapolation because its quasi-static model under-predicts by 1.2–2.3× — so the binding ripple frequency is unmeasured at the binding PVT corner (§5.1). The supply-ripple bench drives a free-running VCO at fixed `Vctrl`. | **derived, conditional PASS** at the stated ripple budget | `sim/vco-tuning-range/records/20260804-211600-f599a65.md` — the `sim/harness`-migrated successor to `20260731-184845-0a12e6c`, which reports the same 2.51 % RMS worst case at the same corner and carries its own `migration_delta` table over the 1872 measurements the two runs share; re-qualified under the `f6eeac7` re-pin by `sim/vco-tuning-range/records/20261118-023753-1b6f7c2.md`, which supersedes it and reads the same 2.51 % RMS worst case at the same corner (per-point verdicts unchanged on all 288 graded rows, `sim/REPIN-DELTAS-f6eeac7-vco-output-cp-pfd.md`) |
| Period jitter, **closed-loop, deterministic (control-ripple)** | Same 1.0 % RMS line | **All 45 of the mandated PVT points now measured**, at one operating point throughout (f_ref = 25 MHz, N = 6, f_out = 150 MHz, band 6, Icp code 0 — the same as `reference-spur`): the complete temperature × supply plane (−40/27/125 °C × 2.97/3.30/3.63 V) at every one of the five MOS bundles (`typical`, `ff`, `ss`, `fs`, `sf`). Range **0.0508–0.2691 % RMS** across all 45 — worst `typical`/−40 °C/3.63 V, best `ss`/125 °C/3.30 V, a 5.3× span, unchanged by the last 16 points (`fs`/`sf` span 0.0903–0.2472 % RMS, inside those bounds). Temperature is monotone at every bundle (hotter is better) — the finding from `typical`/`ff`/`ss` extends cleanly to `fs`/`sf`. The supply trend does not resolve into a clean two-valued-by-process-sign picture, though: `ff` falls and `ss` rises with supply, `fs` mostly rises (dipping slightly at −40 °C: 0.1903 → 0.1876 → 0.2097 %), and `sf` falls gently at −40 °C like `ff` (0.2472 → 0.2463 → 0.2454 %) but rises at 27 °C and dips at 125 °C — the "sign flips cleanly by process" reading from `ff`/`ss` alone does not fully generalize. One caveat is reported rather than smoothed over, and it has since been **closed**: one of the first five records' **overall status is FAIL**, because 2 of its 18 points fail a lock gate that is not wrap-safe — both loops are demonstrably locked (`fout` within 160 ppm of target, measured N = 6.000, jitter in family with their neighbours) and the gate's phase samples wrapped by exactly one reference period. That was a measurement defect, not a jitter result, and it was filed as issue #273 — **now fixed and closed**. The gate unwraps the phase difference into ±T_ref/2 before differentiating it and gains a wrap-free `ferr_fb` = `ffb`/`f_ref` − 1 corroboration check at ±2e-3 (the `ferr` gate itself is unchanged at ±1e-3), and a sixth record re-measures exactly those two points against it: same simulation, corrected gate — `phi_a`/`phi_b` and `tj_rms` come back identical to the digit and `ferr` reads −1.47e-06 / −1.19e-05 instead of 4.00e-2, both **PASS**. No record of this campaign now carries an unresolved FAIL The closed-loop jitter results at 150 and 200 MHz and the random bound below assume an ideal reference. The effect of a legal slow edge on detector gain `kd` and closed-loop jitter remains unresolved. The sampled-instant shift bound applies only at nominal skew (DR-045 Decision 2, #499). | **MET at every measured corner (45/45), with a 3.7× margin at the worst of them** — but **no record of this campaign varies the output band**: every point is at band 6 / 150 MHz. The next row reports the separate 200 MHz band-top measurement | `sim/period-jitter/records/20260905-192724-a2ba48f.md` (first, `typical` only); `sim/period-jitter/records/20260906-015602-f9bef9d.md` (adds `ff`/`ss`/`fs`/`sf`); `sim/period-jitter/records/20260906-024225-12bccda.md` (adds the `typical` temperature × supply plane); `sim/period-jitter/records/20260906-063728-f3c9c23.md` (adds the `ff` and `ss` planes; overall FAIL, see #273); `sim/period-jitter/records/20260906-080511-69b36ef.md` (adds the `fs` and `sf` planes' remaining 16 points, completing the matrix; overall PASS); `sim/period-jitter/records/20260906-095050-3a8a6ef.md` (supersedes `20260906-063728-f3c9c23`'s `ferr` lock-gate verdict at its two failing points **only**, re-measured against the wrap-safe gate of #273 — 2/2 PASS; that predecessor's jitter numbers and its other 16 points stand as recorded). **All six records above are superseded for this claim by `sim/period-jitter/records/20261121-184803-04533bf.md`** — the `f6eeac7` re-pin re-qualification (#828), one full-grid 45-point batch re-run (45/45 ok, PASS at every point; `tj_rms_pct` 0.0464–0.2795 % RMS), per-point movement in `sim/REPIN-DELTAS-f6eeac7-closed-loop.md`; the predecessor figures quoted in this row are not restated |
| Period jitter, **closed-loop, deterministic, at the 200 MHz band top** | Same 1.0 % RMS line | **Measured 2026-11-29: all 45 mandated points, `tj_rms` 0.0628–0.3825 % of period, inside the 1.0 % RMS line at every point** (record `sim/period-jitter-band-top/records/20261129-120623-f196fea.md`, batch backend; worst `sf`/−40 °C/3.30 V, best `ss`/125 °C/2.97 V; higher than the 150 MHz figure at all 45 points, by 1.02× to 2.02×, against `sim/period-jitter/records/20261121-184803-04533bf.md` on the same toolchain). `sim/period-jitter-band-top` is the row above's measurement moved to the binding end of the ratified band: same deck structure, same solver tolerances, same reduction module (loaded, not copied), f_ref and the Icp trim code held, N 6 → 8, f_out 150 → 200 MHz. Its full 45-point grid is declared and every point's operating point is derived from the committed VCO record `20260804-162735-72883fb` (re-qualified under the `f6eeac7` re-pin by `20261118-021803-deb4ec0`, same 504-point grid; that record's one non-monotonic curve is superseded, for that curve only, by the #1059 single-curve re-run `20261119-145734-a6e4fcb`, which reads it strictly monotonic) under [the band-selection rule](../../spec/pll.md#band-selection-rule), re-checkable without a simulator. That VCO record itself runs the **63-point** superset grid, but the derivation reads only its five mandated MOS bundles (`MOS_BUNDLES` in `band_and_vstart_from_vco_record.py`), so what this campaign declares is the mandated grid and not the wider one it is derived from (§5.0). One result did come out of that derivation and needs no simulator: **at 200 MHz the rule does not select a single band code across the PVT grid** — band 6 at 34 of the 45 points, band 7 at the other 11 (the cold and/or high-supply points where band 6's own curve tops out below 200 MHz) — where at 150 MHz one static code covers all 45. Local Kvco at the selected points spans 74.7–117.0 MHz/V, all inside the Kvco row's 150 MHz/V bound, but the loop gain the one fixed filter sees varies 1.6× across this grid against 1.05× across the 150 MHz one | **MET** — directly measured at 200 MHz over all 45 mandated points; the worst of them, 0.3825 % RMS at `sf`/−40 °C/3.30 V, is 2.6× inside the line. Deterministic component only, as the row above — random/noise-driven jitter is bounded, not measured (next row). Executed on the batch job image's ngspice-47, so quarantined by DR-028 from point-for-point composition with the ngspice-46-era 150 MHz records; the 150 MHz figure compared against here is the same-toolchain re-pin record. The band split above is a derivation from committed open-loop evidence, and the record was taken at exactly those 45 operating points | `sim/period-jitter-band-top/testbench/` (manifest, deck and derivation; `band_and_vstart_from_vco_record.py --check`); `sim/vco-tuning-range/records/20260804-162735-72883fb` (the f(Vctrl) table it reads); `sim/period-jitter-band-top/records/20261129-120623-f196fea.md` (the 45-point record and its per-corner logs); `sim/period-jitter/records/20261121-184803-04533bf.md` (the 150 MHz figure compared against) |
| Period jitter, **closed-loop, random/noise-driven** | Same 1.0 % RMS line | **Bounded, not estimated — ≤ 0.338 % RMS at all 45 of the mandated PVT points** (worst `sf`/−40 °C/2.97 V, one-sided 95 % confidence), from `sim/period-jitter/random-bound/` (DR-032). No analysis this toolchain offers *estimates* the random component: ngspice `TRANNOISE` injects nothing on the pinned build, and there is no periodic-steady-state/`pnoise` path to weight the per-device noise PSDs `.noise` does report over the ring's switching trajectory (DR-020, narrowed by DR-023; probes re-runnable at `sim/period-jitter/noise-toolchain-probe/`). DR-032 bounds it instead, in three independent terms. **The ring and output buffer**: a `trnoise()` current source across every channel, each sized at the **maximum** of that device's own `.noise` density over its own trajectory (sampled to the trajectory's 2 ps resolution around each switching device's peaks), so the stationary approximation can only over-state the jitter — with the ring's true impulse sensitivity, which the transient integrates itself; flicker folded into that injection through the closed loop's error transfer over every loop the as-built filter admits at the 45° floor, which is also why the bound needs no observation interval. **The bias generator**, whose noise moves the frequency for many periods and so cannot be held in a one-period window: `.noise` about its DC operating point, referred to the ring's frequency through measured sensitivities to its two outputs, integrated through the same loop envelope, and checked against the transient at the reference point, where the transient's σ̂ is 0.910 of the model's open-loop prediction with a standard error of 0.042 (written as two figures rather than as one `±` string because a `±` is two numbers, and grading only the front of it would state the estimate and never look at the error bar). It is the largest term. **The loop-filter resistor**: equipartition through the control node. Validated at the reference point for timestep, `trnoise` sample interval, 3× linearity and block decomposition. The impulse-sensitivity-function route to an *estimate* has its ingredients built and validated (DR-030: Γ converges at ≤ 0.02 % over the last halving of the timestep ceiling; DR-031: the per-device PSDs along the trajectory) but is not assembled, and the bound does not need it. **Scope**: this term covers every generator in `vco` and the loop-filter resistor. The charge pump, PFD, divider and lock detector are in-band sources DR-032 argued small (through the loop's ≤ 1.4 MHz low-pass, then the period difference's `(2πfT)²`) rather than bounding; **DR-033 (`sim/period-jitter/in-band-bound/`) now bounds them too** — ≤ 0.0249 % RMS at the worst of the same 45 points, a headroom of 15.8× against the margin DR-032's own bound leaves, with the charge pump's own pulsed-duty-cycle output current setting essentially all of it. Combined with DR-032's bound in quadrature (independent sources), the whole random half is **0.2559 … 0.3388 % RMS at all 45 points** | **MET — as an upper bound, at 45/45 corners, with a 1.48× margin** on the 0.50 % RMS `spec/pll.md`'s supply-ripple derivation allocates to this component, which is therefore a verified allocation rather than the unverified budget DR-023 Decision 3 recorded (DR-032 supersedes that status). One limit travels with the combined bound: it is **not an estimate** of the part's random jitter, only its ceiling — but it now **covers every generator this design's schematic level admits**, other than the reference source (excluded by DR-019) and the not-yet-designed current-reference block | `spec/decision-records/DR-032-random-period-jitter-bounded-over-the-grid.md` (the VCO-side bound, its inequalities, its scope); `spec/decision-records/DR-033-in-band-random-period-jitter-bounded-over-the-grid.md` (the in-band bound closing DR-032's scope, its seven inequalities, the charge pump's duty-cycle adaptation); `sim/period-jitter/random-bound/results/transient_*.json` and `sim/period-jitter/in-band-bound/results/bound_*.json` (the 45 per-point bounds, each with its own committed `SUMMARY.md`); `sim/period-jitter/random-bound/results/validate_typical_27c_3.30v.json` (the one-point `validate` stage, whose transient-over-model ratio and standard error are quoted above); `spec/decision-records/DR-023-random-period-jitter-owner-and-cyclostationary-gap.md` (why no estimate exists, and the budget split); `sim/period-jitter/noise-toolchain-probe/`; issue #580 (closed 2026-09-27) — the in-band generators' bound, which DR-033 delivered |
| Phase noise | not spec'd (DR-002 Decision 5) | n/a by design | **N/A, by design** | `spec/pll.md#phase-noise` |
| Reference spur | ≤ −55 dBc | −57.0…−72.7 dBc measured at 150 MHz (5 spanning corners); scaled to the binding 200 MHz, the two coldest corners land at −54.5/−54.9 dBc — **0.5 dB** and **0.1 dB** over the line respectively. **That measurement runs with charge-pump mismatch off.** The derivation it cross-checks has since been re-priced twice: by DR-018 (#483), which counted the UP/DN current mismatch ("term 1") at its statistical 3σ instead of its systematic value and refreshed the statistical residual to the corner-combined Monte Carlo campaign, and by **DR-034 (#610)**, which re-priced that residual again at the campaign's full 21-point corner axis (#597), where its worst corner rose from 4.25 fC to 5.57 fC. The deliberately conservative 200 MHz stack now lands at −56.0 dBc with term 1 at its measured `17.09 %` and **−55.7 dBc** at its ±20 % budget — **0.67 dB inside the line**, where DR-018's own pricing left 1.6 dB and the older −61 dBc derivation, which left term 1 out, implied a ~6 dB reserve. Read corner-consistently instead of stacked — each measured corner with its own five ingredients — the worst of the 21 corners is −56.79 dBc at the same budget, 1.79 dB inside Ideal reference only: a legal slow-edge reference's effect on detector gain `kd`, and so on this line, is not established (no record bounds it); the sampled-instant shift bound is nominal-skew only (DR-045 Decision 2, #499). | **PASS at 150 MHz (5/5 corners); UNMET at the binding 200 MHz, now measured directly — 11 of the 45 mandated points miss the line** (worst −49.69 dBc, `sf`/−40 °C/3.30 V); the 150 MHz campaign covered 5 of 45 PVT points, the 200 MHz campaign all 45. The derived stack including mismatch clears the line, but by 0.67 dB rather than ~6 dB (DR-018, re-priced by DR-034), so the reserve this row was once argued on is now almost entirely spoken for — and DR-034 states that the stack's five-fold conservatism is therefore load-bearing rather than decorative, which is why it grades the corner-consistent reading beside it. The owed work was handed by `spec/pll.md` to #145, which is closed. **DR-024 (#510) re-points it and restates it**: what is owed is the mandated 45 points *at the binding 200 MHz* — not 40 more at 150 MHz that would still have to be scaled by +2.50 dB. **#510 is closed** (superseded by #533, per the Curator's 2026-09-25 disposition on the Judge's review of #537 — #510's own remaining acceptance criteria, the 45-point 200 MHz grid, are exactly #533's scope, so the obligation moved rather than closing unmet) — and it was owed at **#533**, whose campaign **ran to completion 2026-11-22** (`sim/reference-spur-band-top`, record `20261122-174251-f9f5a7c`, all 45 points on the batch backend, ngspice-47/open_pdks `f6eeac7`): **34 points pass and 11 miss**, worst **−49.69 dBc** at `sf`/−40 °C/3.30 V; `sf`/−40 °C/2.97 V passes directly at −64.77 dBc while `ff`/−40 °C/3.63 V misses at −53.51 dBc. **DR-028 (#550)** quarantines that batch-executed ngspice-47 record from point-for-point composition with ngspice-46-era figures, so the −55.7/−56.0 dBc stacks above and the direct measurement are read as separate evidence; the ngspice-46→47p1+re-pin shift at the pilot corner (−61.71 → −53.51 dBc) is documented (`sim/BATCH-LOCAL-EQUIVALENCE-PILOT-2026-11-14.md`) but not decomposed, and the disposition of the 11 misses — design change or a ratified spec decision — is the open item. DR-024 also states which derived row a *mismatch-off* measurement may be read against: the systematic-only **−66.6 dBc**, not the −55.7 dBc stack above, which adds two statistical terms at their own worst corners. Read that way, the committed 150 MHz measurement already exceeds the systematic derivation by ~12 dB at the two cold corners while sitting 3.6 dB below it at the derivation's own worst corner — so the derivation does not predict the measurement's corner ordering, and the closed-loop **statistical** spur is unowned | `sim/reference-spur/records/20260816-132150-5f405e7.md`; `spec/pll.md#reference-spur` (the re-priced derivation table); `spec/decision-records/DR-018-cp-term1-mismatch-budget-derived-from-the-spur-line.md`; `sim/mc-cp-mismatch/records/20260923-095854-1655e11.md` (the superseded **3-corner subset** of the mandated 45 — `ff`/−40 °C/3.63 V, `typical`/27 °C/3.30 V and `ss`/125 °C/2.97 V, at n = 100 mismatch samples each — which DR-018's own pricing rests on); `sim/mc-cp-mismatch/records/20260927-102154-d004d5b.md` (#597 — the successor record, which **supersedes** that one for the campaign's own claim by widening the corner axis to every vertex of the process × temperature × supply box, and which adds the `fs` and `sf` bundles the subset never visited. (That record is itself re-qualified under the open_pdks `f6eeac7` re-pin, on batch-fleet receipts, by `sim/mc-cp-mismatch/records/20261227-210739-2453bd0.md` (#826): all four terms PASS again at the same binding corners, and the figures this proposal quotes remain the predecessor's, which DR-034 priced. That record is in turn superseded, at 200 draws per corner, by `sim/mc-cp-mismatch/records/20261228-123958-9780310.md` and its receipt-corrected successor `sim/mc-cp-mismatch/records/20261228-154956-c3a6435.md` (#1092).) This is the record the `17.09 %` above and the whole re-priced stack now come from, because `spec/pll.md`'s derivation cites it by record id and term 1 and term 3 have to be read off the same run or the column mixes two corner axes. Term 1 *fell* between the two records (17.48 % → 17.09 %), and most of the fall is the execution host rather than the axis: the same seed on a different host is an independent Monte Carlo replicate, not a reproduction — see that record's cross-host bullet and its own host/axis separation table. **What the successor moved, and what was owed elsewhere**: the statistical residual net charge the stack took 4.25 fC for reads 5.57 fC at the widened axis' own worst corner, and re-pricing this derivation belonged in a decision record rather than in a campaign record or in this table — **DR-034** is that record); `spec/decision-records/DR-034-reference-spur-charge-stack-repriced-at-the-widened-corner-axis.md` (the re-pricing at the widened axis, `proposed`); `spec/decision-records/DR-024-reference-spur-binding-point-owner-and-mismatch-relation.md`; `sim/reference-spur-band-top/records/20261122-174251-f9f5a7c.md` (the 45-point campaign record, 2026-11-22); `spec/decision-records/DR-028-batch-executed-records-run-a-second-ngspice-version.md`; issue #510 (closed); issue #533 (closed) The figures here are the predecessor's (`20260816-132150-5f405e7`); it was re-qualified under open_pdks `f6eeac7` by `20261118-212630-1649033`, whose deltas are in `sim/REPIN-DELTAS-f6eeac7-closed-loop.md`. |
| Loop bandwidth | 26–430 kHz over the ratified space, `f_c < f_ref/10` | 25.96–429.5 kHz measured; worst realized `f_c/f_ref` = `f_ref/13`, inside the ceiling at every point of the cross-product. **Not measured on the MOS grid, because the DUT has no MOS device in it**: `loop-dynamics` sweeps the passive loop filter over 81 filter-impedance points (27 passive-corner bundles × 3 temperatures) and declares the MOS and supply axes N/A, folding the active devices' spread in as measured extremes — Icp from `cp-compliance`'s own 45 PVT corners, Kvco from `vco-tuning-range`'s 63 — rather than re-simulating them. That is a wider envelope than the mandated grid on the axis that sets stability, not a narrower one (§5.0) Ideal reference only: this figure depends on the loop gain, which the detector gain `kd` scales; a legal slow-edge reference's effect on `kd` is not established (DR-045 Decision 2, #499). | **MET** | `sim/loop-dynamics/records/20260731-202550-82af5a9.md` |
| Phase margin | ≥ 45° in the contracted (trim-rule) space | Worst 47.4° at `f_ref` = 1 MHz, 4 legs; 105/140 cells pass unconditionally, all 35 failures are off-rule trim codes. Same 81-point filter-impedance basis as the row above (§5.0) Ideal reference only: this figure depends on the loop gain, which the detector gain `kd` scales; a legal slow-edge reference's effect on `kd` is not established (DR-045 Decision 2, #499). | **MET** (in the contracted space) | Same record |
| Lock time (small-signal settling) | < 100 µs to the ratified Lock criterion (output frequency within ±0.1 % **and** static phase error at the PFD inputs ≤ 1 ns) | Worst 71 µs (`f_ref` = 1 MHz, 4 legs); structural floor ≈ 43 µs (set by `1/(2πRC1)`, a derivation rather than a grid minimum); 120/140 cells meet the line, 0/140 meet the dropped < 20 µs stretch. The settling half of this row shares the Loop bandwidth row's 81-point filter-impedance basis, not the MOS grid (§5.0); the static-phase half below is measured on the mandated 45. **But the criterion this time is measured *to* is not reached at 1 of the 45 mandated corners at the configuration the normative band-selection rule selects, with a second corner owed** (DR-012, narrowed by **DR-025**): closed-loop, the loop settles at 1.049 ns of static phase at `typical`/−40 °C/3.63 V against the ratified ≤ 1 ns — nominal skew, systematic only, before the 0.576 ns statistical mismatch term — so at that corner there is no instant for a lock time to be measured to. The **1.227 ns** at `ff`/27 °C/3.63 V is a correct measurement of **band 6**, which is not the band the rule selects there over DR-003 Decision 5's measured 0.9–2.7 V control window (it selects band 5, `VCTRL` 1.967–2.595 V); that cell has never been run closed-loop, so the corner is neither cleared nor confirmed and the count returns to 2 of 45 if it misses. The axis it is lost on is the control voltage, not the corner: at `VCTRL` = 0.90 V the charge pump's residual charge alone exceeds the whole criterion at 36 of 45 corners, open-loop — and **DR-025 measures that the band-selection rule cannot fix that**: applied across the ratified 10–200 MHz output band it still parks some corner at `VCTRL` ≤ 1.05 V at 23 of 39 output frequencies (floor 0.919 V) and still misses the criterion on DR-012 Decision 4a's summed budget at 1397 of 1628 rule-selected points, so the resolution must reduce the pump's residual charge at low `VCTRL` Ideal reference only: this figure depends on the loop gain, which the detector gain `kd` scales; a legal slow-edge reference's effect on `kd` is not established (DR-045 Decision 2, #499). | **MET as a settling estimate (not cold-start) — and NOT MET at 1 of 45 corners at a rule-compliant configuration, with a 2nd corner's rule-selected configuration owed**, where the Lock criterion itself is never reached, exactly as `spec/pll.md`'s own row states it. DR-012 Decision 1 keeps the criterion unrelaxed and DR-025 Decision 1 restates it unchanged, so this is a design gap, not a spec one — and DR-025 narrows DR-012 Decision 7's four candidate loci to one (the pump's residual charge at low `VCTRL`) by eliminating the band-selection axis on measurement. Its settled value at 15 further over-bound corners is **not currently owned**: #399 (closed as not planned) was the issue for it, and the measurement is to be refiled with batch-adapter scope. **#511 is closed** (COMPLETED) — it is the issue DR-025 was filed against, and DR-025 discharges it by narrowing the four candidate loci to one; it did not run either closed-loop cell it named, and does not claim to. Those two runs (the rule-selected `ff`/27 °C band-5 cell, and the lowest rule-compliant parking anywhere in the output band — f_out = 135 MHz at `ss`/125 °C, `VCTRL` 0.919 V) are **not currently owned**: #540 (closed as not planned) was filed because both are multi-hour ngspice campaigns outside a Builder session's scope, and they are to be refiled with batch-adapter and remote-pilot scope | `sim/loop-dynamics/records/20260731-202550-82af5a9.md` (settling; superseded by the batch-backend re-run `sim/loop-dynamics/records/20261111-092132-343bafa.md`, whose `baseline_comparison` reproduces it, pilot gate GO; both measured the option-A C2 and remain its evidence, and the latter is superseded in turn by the option-B re-run `sim/loop-dynamics/records/20261204-081022-9193341.md`); `sim/supply-sensitivity/records/20260916-051708-8cedbba.md` (the 1.227 / 1.049 ns settled static phase); `sim/supply-sensitivity/records/20260925-090649-4422f1d.md` (the band-selection re-derivation, arithmetic only, no new simulation); `spec/decision-records/DR-012-static-phase-offset-evidence.md`; `spec/decision-records/DR-025-band-selection-is-not-the-lock-criterion-resolution.md`; issue #399 (closed); issue #511 (closed); issue #540 (closed) |
| Lock time, **closed-loop cold-start / worst-case re-lock** | Same < 100 µs line, cold-start basis | Full 270-run grid (45 corners × N ∈ {4,16,64} × {cold, relock}): sustained in-window `LOCK` PASS on **21/135** cold rows and **1/135** relock rows within the tested window; the remainder read as window-too-short (not necessarily non-convergent) per the record's own DN-branch integration guard (255/270 PASS, confirming the transient itself resolved correctly on those rows) Ideal reference only: this figure depends on the loop gain, which the detector gain `kd` scales; a legal slow-edge reference's effect on `kd` is not established (DR-045 Decision 2, #499). | **UNMET as a closed PASS bound** — real evidence now exists where `spec/pll.md` still lists this as "budget," but it does not establish that most corners lock inside any stated time | `sim/lock-time/records/20260831-052456-effc505.md` |
| Power | < 5 mW at 100 MHz, locked | Derived total ≈ 1.98 mW at the binding corner (`all-fast`/125 °C/3.63 V) from the open-loop/interpolated basis `spec/pll.md#power` uses. Its one measured term (`vdd_vco`, 318 µA) is the worst of the 159 grid points with 90 ≤ f_osc ≤ 110 MHz in that record's `vco_tuning.csv`, taken over the campaign's **63-point PVT grid, a superset of the 45-point mandated grid** (§5.0) — the binding corner is an `all-fast` bundle the mandated grid does not contain. The `vdd_div` term is an interpolation and the `vdd_ref` term is a budget, so this row is not a measurement at any grid | **MET** (derived) | `spec/pll.md#power`, whose `vdd_vco` line reads `vco_tuning.csv` from `sim/vco-tuning-range/records/20260731-175947-0a12e6c.md` |
| Power, **closed-loop measured** | Same line | Full 45-point grid + all 3 step/ramp corners: **0.9863–1.98 mW measured directly** (not derived), all points under the 5 mW target; quiescent/dynamic split reported per corner | **MET, measured** — supersedes the derived figure above with a direct closed-loop measurement | `sim/supply-sensitivity/records/20260901-155456-46b92f8.md` |
| Standby current | waived — no power-down mode in v1 | n/a — no standby state exists | **N/A, by design** | `spec/pll.md#standby-current` |
| Supply sensitivity — AC (ripple) budget | `vdd_vco` ripple ≤ 20 mV pp | Derived from the 2.51 %/100 mV pp measured sensitivity above, so it inherits that row's corner universe: this campaign's **63-point PVT grid**, a superset of the 45-point mandated one (§5.0), whose measured sensitivity binds at an `all-slow` bundle the mandated grid does not contain. The budget is therefore stated against the stricter of the two grids, not the mandated one. It also inherits that row's *ripple-frequency* limit: scaling the f_osc/4 sub-sweep's 3.24 % instead gives 0.65 % RMS at this budget rather than 0.50 %, still inside the 1.0 % line but at 1.5× margin instead of 2× (§5.1) | **derived, conditional** | Same record — `sim/vco-tuning-range/records/20260804-211600-f599a65.md` |
| Supply sensitivity — DC / closed-loop, full grid | ≤ 1.2 V of the `VCTRL` window consumed by a full-range (2.97–3.63 V) rail excursion (`spec/pll.md` Budget 2, re-derived by DR-037 from 0.6 V, which priced half that excursion); stays locked through a supply step + ramp | Full 45-point grid, with each of the record's three FAILs read against the **ratified** line rather than the deck's proxy for it (**DR-021**). **(1) The frequency-vs-supply FAIL has no frequency content**: 0 of 45 corners missed either frequency check — worst deviation −294 ppm against a 1000 ppm criterion (3.4× headroom), worst residual frequency error 2.255e-4 against 1e-3 (4.4×). Its 10 failing corners are the composite lock criterion's *other* checks, 2 static-phase and 8 lock-flag, and DR-012 measured both classes against the ratified ≤ 1 ns static-phase bound: the 2 were sampled while still decaying (0.60–0.72 ns of movement across the run's own window), and the 2 settled violations — the corners that **are** over the bound once settled — are inside the 8. It is the same static-phase finding as the Lock time row above. **(2) Budget 2 is measured for the first time**: the closed loop consumes 0.385 … 0.846 V of the `VCTRL` window over the ratified 2.97–3.63 V rail, worst `ss`/−40 °C at **0.846 V** (47 % of the 1.8 V window). That met the re-derived 1.2 V budget at **15 of 15 (bundle, temperature) cells** (0.71× at the worst) and exceeded the superseded 0.6 V figure at **9 of 15** (1.41 times; over the ±0.33 V half-excursion that figure priced, **0 of 15 cells exceed it**); the miss against the old figure stays recorded, and the **53 mV** window margin below is what must not erode. It is not an anomaly: it matches what each cell's selected band requires, from the open-loop `f(VCTRL, vdd)` table, to within 5.7 mV at every cell. The record's own "4 of 45 outside the window" FAIL is graded against DR-001's *predicted* 0.9–2.4 V window, which DR-003 Decision 5 superseded with a measured 0.9–2.7 V; against that window **0 of 45 points leave it**, by 53 mV at the tightest. **(3) The step+ramp FAIL is a hold ≈8 µs short of a slew-limited recovery, not an under-damped loop**: the retained waveform shows the control node slewing at a near-constant −20.3 mV/µs for 18.75 µs after the ramp at `ss`/−40 °C (a straight line fits it with 33 % less residual than a single exponential — **20.54 mV** rms against **30.75 mV**, in volts, on the same samples), and the model-free damping test — overshoot past the final value — does not separate that corner from the two the record calls `settles` (17.2 mV on 20.0 mV of its own ripple, against 19.5 and 22.5 mV). What separates it is that it is criterion 2's worst cell: the corner that consumes the most `VCTRL` window for a rail excursion takes longest to recover from one | **Budget 2 MET at 15 of 15 cells at the re-derived 1.2 V** (it was unmet at 9 of 15 against the superseded 0.6 V, which priced a ±0.33 V excursion while the row specifies the 0.66 V full range). The operator ruled that the full range governs; DR-037 re-derives the figure by arithmetic and is `proposed` pending two-key ratification, so this verdict is conditional on it. The consequence the budget guards against — re-cutting the band plan — is **not** observed, and is 53 mV away: that margin is the quantity that must not erode. **Not every finding has a named open owner** (what #506 was filed for): three are currently unowned, as listed below: the excursion question is decided by DR-037 (#525), whose revised criterion 1b has not yet been exercised by a run; the static-phase finding is DR-012's, narrowed by DR-025 — **#511 is closed** (DR-025 discharged it without running either cell it named), and the two runs that would settle it were filed as **#540 (closed as not planned)** — plus **#399 (closed)** (the 15 corners sampled on a tail) and **#437 (closed)** (the full-grid re-take at the trimmed detector window); none of the three has an open owner now, and each measurement is to be refiled with batch-adapter and remote-pilot scope; the post-ramp settling measurement is **#405 (open)**. No recorded verdict or value changes — `sim/` is append-only | `sim/supply-sensitivity/records/20260925-044237-4ff4f65.md` (the re-reading, arithmetic only, no new simulation) over `sim/supply-sensitivity/records/20260901-155456-46b92f8.md` (the grid); `spec/decision-records/DR-021-supply-sensitivity-fail-criteria-ownership.md`; `spec/decision-records/DR-003-vco-band-map-and-kvco-contract.md` Decision 5 (the measured control window); issue #525 (closed; DR-037 proposed, pending two-key ratification); issue #511 (closed); issue #540 (closed); issue #399 (closed); issue #437 (closed); issue #405 (open) |
| Output duty cycle | 45–55 % at `CLK`, full band, all corners | 44.375–50.696 % measured (90 points, loaded); 7/90 points below the 45 % floor, all at the low-frequency band edge, concentrated in the `fs` process bundle. Re-qualified under the `f6eeac7` re-pin by `sim/output-driver/records/20261115-130526-3be016c.md` (5/90 below the floor, same `fs`/low-band-edge concentration; per-corner flips recorded in `sim/REPIN-DELTAS-f6eeac7-vco-output-cp-pfd.md` and accepted as current evidence by operator ruling 2026-11-15), then re-measured by `sim/output-driver/records/20261117-033802-cdf629e.md` (issue #969: `trise`/`tfall` re-measured as independent 10 %/90 % crossings paired per edge, fixing five negative transition times; duty cycle and levels bit-identical, so the figures above stand) — the quoted values above are the predecessor's, kept for provenance | **UNMET at 5/90 points** (small excursion, 0.586 pp worst-case) | `sim/output-driver/records/20260817-100354-0e9cfc9.md` (superseded by `20261115-130526-3be016c`, then by `20261117-033802-cdf629e`) |
| Output levels and drive | V_OH ≥ 0.9·VDD_VCO, V_OL ≤ 0.1·VDD_VCO into ≤ 50 fF | V_OH 1.006–1.044·VDD_VCO, V_OL −0.040…−0.006·VDD_VCO, 90/90 points | **MET**, full 90-point grid | Same record |
| Area | ≤ **0.30 mm²** total — **amended by DR-016** (issue #456) from the draft ≤ 0.15 mm², on the measurement in the next column, and **held** there by **DR-017** (issue #476) on a floor re-measured 17.5 % lower | **Measured at the block level, and the spec row is now amended to it.** Every sub-block's as-drawn footprint, taken from the committed GDS bounding box rather than a hand-recorded figure: loop filter 0.0369 mm² (DR-006's device sum ×1.15, the figure this row was amended on; the loop filter has since been drawn, issue #748, and measures 40,593.5 µm² as drawn), VCO 0.0418 mm² (226.69 × 184.48 µm; it was 0.0318 mm² before issue #759 drew the decap pair as real devices), PFD + charge pump 0.0256 mm² (344.98 × 74.30 µm — it was 0.0353 mm² before the #455 fold, 0.0267 mm² before the #469 glue-bus packing and 0.0264 mm² before the #473 glue-inverter interleave), divider chain 0.0553 mm² (1317.66 × 41.99 µm — it was 0.2471 mm² as first drawn and came down 78 % through the #341 routing-track-packing, #344 row-fold, #454 macro-track-packing and #458 route-over-the-device-rows passes), lock detector 0.0306 mm² (294.80 × 103.75 µm — grown ~4.1× from 0.0075 mm² by issue #449, which drew DR-014's 4-bit trim network into `delaywin_3v3` and, with it, the block's first LVS match against its own ratified schematic). Sum **0.1803 mm²**, or **0.2254 mm²** after the floorplan's own ×1.25 top-level-overhead factor (it was 0.2186 / 0.2733 mm² when DR-016 was written; #469's glue-bus packing, #458's route-over-the-device-rows pass and #473's glue-inverter interleave have taken 38,324 µm² off since, without moving the row) | **UNMET as assembled: the first `pll_top` GDS (issue #297) measures 0.4078 mm², 135.9 % of ≤ 0.30 mm², a measured top-level overhead of ×2.217 against the ×1.664 the row holds to** — **DR-041 (issue #758) holds the row at ≤ 0.30 mm², records this miss as unmet, and authorizes a bounded compaction feasibility study (#792); an upward amendment needs a separate decision record** (`layout/evidence/pll-top-layout/PROOF.md`; `PLL-FLOORPLAN.md` §5.16). On the block sum alone the row was **MET — 0.2254 mm², 75.1 % of ≤ 0.30 mm² — and 1.50× over the draft 0.15 mm² target, which is now *measured* to be unreachable rather than merely unmet.** DR-016 is the amendment and the honest reading of it is this: the draft number was never derived from anything (DR-007 Amendment A3 called it "the one `budget` row in the table with no rationale behind the number at all"), and the 78.6 % of it that had no estimate of any kind is now four committed, DRC/LVS-clean block layouts. Three measured bounds, each tighter than the last, and none reaching 0.15 mm²: as drawn **1.50×** (1.82× when DR-016 was written; #469, #458 and #473 have since landed, below); every remaining named layout lever at its geometric ceiling **1.20×**; and — the one that settles it — **every Metal2 track routed at zero area cost, 1.13×**, a bound that survives any row fold and covers every lever this design has. 57.2 % of what a 0.15 mm² row allowed is consumed by two terms that every post-layout lever leaves untouched: the loop filter (set by DR-006's C1/C2 *capacitance*, so reducing it is a loop-dynamics change) and `vco_block`, whose height *is* its device band and whose 60.8 % whitespace is the guard-ring and 15 µm tap-pitch spacing the foundry deck requires. The amended row is the measured total plus margin sized to the single unmeasured factor in it (it holds for a top-level overhead up to ×1.664 on the sum as drawn today), **not** an allowance for block growth. Three levers have landed since DR-016 and none has moved the row — **by decision, not by lag**: DR-017 re-measured the floor after all three and **held** the row, because a margin sized to an uncertainty does not shrink when the measurement beneath it does, and the ×1.25 top-level overhead it covers has not moved. DR-017 Decision 3 also **replaced** DR-016's original trigger (any material lever landing is grounds for a downward successor record), which fired three times in two days: the row is now re-amended *down* when the uncertainty itself shrinks — an assembled `pll_top` GDS measures the top-level overhead, or the loop filter is drawn — and a further block-level lever (an unnamed `lock_detector` one remains open) earns a measured-table refresh, not a new row. Of the three: #469's glue-bus packing, at 259 µm², and #473's glue-inverter interleave, at 776 µm², are small; **#458** is not — it routed the divider chain's Metal2 tracks into the plane over its own device rows, 0.0926 → 0.0553 mm² (74.4 % of its sized ceiling), DRC-clean on both decks and still LVS-matched, moving the total 1.82× → 1.51× under an unchanged row. The divider-chain packing lever (#454) is already spent: packing the `div23_cell` macro's own Metal2 track band (31 nets onto 11 tracks, the provable minimum) took that block from 0.1321 to 0.0926 mm², moving the total from 2.03× to 1.70× on its own. Shared-diffusion device stacking — which this proposal previously named as *the* cause — remains worth only **0.10 %** of the (now larger) gap, falsified rather than deferred, because the divider chain's drawn diffusion is ~1 % of its own bounding box. The `pfd_cp` fold (#455) is spent as well, taking that block 0.0353 → 0.0265 mm² and the total from 1.89× to 1.82× (and #469's glue-bus packing plus #473's glue-inverter interleave have since taken it to 0.0256 mm², a further 0.5 % of the total — "Known gaps" item 8) — but it landed at **42 % of its sized ceiling**, and the shortfall was measured to be in the ceiling (a flat 57-track census over five levels of composition, of which `pfd_cp` owns 4) rather than in the execution. `lock_detector`'s own new footprint is not yet levered against at all. Earlier revisions of this row projected a post-lever floor of 1.64×, then 1.54×; both carried `divider_chain`'s pre-#454 ceiling, and re-derived from the current audit the figure is the 1.20× above — *better* than the record had been carrying, and still over (PLL-FLOORPLAN.md §5.11). §5.13 adds one caveat to that ceiling: `max(packed-track floor, device band) × width` assumes a block's tracks occupy an exclusive band, which is exactly what #458 stopped being true for `divider_chain`, so that block's term in any future ceiling sum has to come from its device band (0.0347 mm²) instead. A fourth lever, sized against `lock_detector`'s own newly-measured 65.5 % whitespace, is still not named. Note the 0.2254 mm² is a **sum of block extents**, which leaves out top-level routing and inter-block spacing — exactly the uncertainty the amended row's margin was sized to. The assembled top level has now measured it, and the margin does not cover it: the 1317.66 µm divider chain over the 184.6 µm block row alone bounds any rectangular top level at 0.2986 mm² before spacing or routing, so the row needs a decision record, not a further lever (`PLL-FLOORPLAN.md` §5.16) | `spec/decision-records/DR-016-area-budget-amended-on-measured-floor.md` (the amendment); `layout/evidence/area-audit/PROOF.md` (every lever's arithmetic; reproduce with `python3 layout/run_pv.py area`); `spec/decision-records/DR-017-area-row-held-at-0.30-on-the-refreshed-measured-floor.md` (the hold, and the replaced trigger); `layout/floorplan/PLL-FLOORPLAN.md` §5.1–§5.15 (the re-derived budget; §5.15 is DR-017's); `layout/evidence/vco-layout/PROOF-381-high-rs-resistor.md`; `layout/evidence/pfd-cp-layout/PROOF.md` + `PROOF-455-fold.md` + `PROOF-469-glue-bus-packing.md` + `PROOF-473-glue-inverter-interleave.md`; `layout/evidence/divider-chain-layout/PROOF-macro-track-packing.md` + `PROOF-over-device-rows.md`; `layout/evidence/lock-detector-layout/PROOF.md` "Addendum 4"; `spec/pll.md#area`; `spec/decision-records/DR-041-area-row-held-at-0.30-assembled-pll-top-recorded-unmet.md` (the hold and the unmet record) |
| Lock detector | assert window within **1 … 2 ns** of phase error at every PVT point (T1′/T2′, DR-010/DR-013), measured at the `lock` flag rather than at the bare delay chain; hysteresis ≥ 25 % of window (T3); deassert ≤ 1 `f_ref` period (T4); no chatter 1–25 MHz (T5). **Conditioned on the [lock-detector window trim-code rule](../../spec/pll.md#lock-detector-window-trim-code-rule)** | Re-characterized in situ on the trimmed `delaywin_3v3` cell (DR-014, #411): window edge **[1.14, 1.16) ns** at `fs`/−40 °C/3.63 V and **[1.78, 1.80) ns** at `ss`/125 °C/2.97 V, each at the code the trim rule selects, PVT spread **1.53–1.58×** against DR-013 Decision 4's ≤ 1.65×. 0 of 205 points fail the four-check acceptance; worst deassert latency 5.63 ns. The **untrimmed** cell sat at [2.02, 2.04) ns with a 1.91–1.96× spread — outside the band at every fixed code. **Measured over a 13-bundle, 117-point PVT grid** — the mandated five MOS bundles plus `all-slow`/`all-fast` and the six passive-only ones — which all three cited campaigns share, including the 1872-point trim code map (§5.0). **Unlike `vco-tuning-range`'s superset, this one moves nothing**, and that is checkable rather than asserted: the eight added bundles re-skew only the passive `.lib` sections, this DUT is an inverter-chain delay with no passive device in the measured path, and all 72 of their points reproduce their MOS twin's `twin_r`, `twin_f` and verdict to the digit in the record's own `raw_measures.csv`. Every quantity quoted here binds at a mandated-grid bundle: both window edges; the 1.1084 ns minimum bare-chain `t_win` over all 205 points, at `fs`/−40 °C/3.63 V, which the ≤ 1.62× resolution-independent bound rests on; and the 5.63 ns worst deassert at `sf`/125 °C/2.97 V | **T1′/T2′ MET, conditional on the trim rule** — this row supersedes this proposal's earlier "T1/T2 UNMET" reading, which predated #411. **T4/T5 still UNMET/uncharacterized below 25 MHz.** Three things a reader must not miss: an **untrimmed part is outside this specification**; the trim code table is schematic-level and mismatch-free, so the rule is not yet proven against a real trimmed part; and **the rule has no executable route on silicon — now measured, not merely unexamined**: its measurand is `t_win`, the `ERR → ERRD` delay of an internal cell, and neither node is a pad; **DR-022** (#501) measured all four candidates §2.2's pad list offers against the cell's own sixteen-code map over the full 13-bundle grid, and none selects the code to the accuracy this row's 1.53–1.58 × spread figure assumes — reading `CLK`'s frequency is *worse than not trimming* (2.434 × against 1.984 × untrimmed), and the best candidate, the `CLK`→`DIVOUT` skew, holds the band but lands at 1.670 × with a worst code error of +2 (§4 step 4, §7 item 11). `spec/pll.md` keeps this row inside DR-007 Amendment A1's ratification carve-out for exactly those reasons | `sim/lock-detector/records/20260919-002812-1b12179.md` (the 205-point in-situ verdict); `sim/lock-window-trim/records/20260917-185928-8adff3d.md` (the 1872-point code map the trim rule's table comes from); `sim/lock-window-proxy/records/20260925-050022-6d57802.md` (DR-022's 117-point pad-referred-candidate verdict); `sim/lock-window-sizing/records/20260915-202802-79c0cee.md`; superseded predecessors `sim/lock-detector/records/20260731-162119-0a12e6c.md` and its immediate `sim/harness`-migrated successor `sim/lock-detector/records/20260802-050119-c24ee3a.md` (a tooling migration over the same 95-point matrix, not a value correction), which the DR-010 re-characterization `sim/lock-detector/records/20260916-052313-b1633b5.md` (#393) supersedes in turn — the untrimmed `20260916-122705-98c935b` and then the DR-014-trimmed re-run cited first above carry the claim from there |
| Kvco | ≤ 150 MHz/V under the band-selection rule | Worst 115.8 MHz/V (`all-fast`/27 °C/2.97 V, B6); an adversarial band choice reaches 154.3 MHz/V, over the line, which is why the rule is normative. **Measured over this campaign's 63-point PVT grid, a superset of the 45-point mandated grid** (§5.0) — the binding corner is an `all-fast` bundle the mandated grid does not contain | **MET**, conditional on the band-selection rule being followed | `sim/vco-tuning-range/records/20260731-175947-0a12e6c.md` |
| Supply range | 3.3 V ± 10 %, 3.3 V devices exclusively | Every campaign above sweeps 2.97/3.30/3.63 V | **MET, as the swept independent axis of every other row** | `spec/pll.md#supply-range` |
| Supply range, **5.0 V analog rail** | Challenge #5 asks analog blocks to operate across 3.3–5.0 V | **No 5.0 V-class device exists in this design; never simulated above 3.63 V** | **UNMET / not attempted** — the single most load-bearing gap in this proposal, stated plainly per §2.1 | This proposal, §2.1 |

No row above is relaxed, narrowed, or omitted to make it pass. Every row the
table reports as wholly or partly not met is listed here, by its own parameter
name, with the part that is not met — exactly as the underlying evidence
states, per `CLAUDE.md`'s "agents do not relax the ratified spec to make
results pass":

- **Output band, closed-loop** — no sustained in-window PASS at either
  drawn-band edge at any of the 45 mandated corners.
- **Reference input** — measured 2026-12-21 (DR-045, record `20261221-053627-de47ed5`): 44 of 45 corners pass the shift reduction, seven of those fail the `d_ref ≥ 0` guard, and one corner is incomplete (5 ps floor). The unfloored duty criterion remains open. **Unmeasured at `fs_125c_3.30v`.** Both `wlevel` and `wworst` lack a delay measurement (no third mid-rail `UP` crossing for `d_ref` to time: the `UP` latch's DC solution starts high there, so `UP` rises only twice in the window and the deck's fixed `rise=3` index finds nothing to time. A local two-point re-run with `UP`/`DN` pinned low, a diagnostic and not record evidence, gives `d_ref` +388.3 ps and +4.5 ps (shifts of +0.0062 ns and -0.3777 ns, inside the 1 ns bound)) — not a simulator or fleet failure; owned by #499. With all three limits applied, the detector at 7 of 9 `fs` corners acts before the reference's mid-rail crossing (`d_ref` -218.7 … -4.4 ps, manifest `d_ref ≥ 0` guard), and the zero-offset charge secant (ΔQ/400 ps, not a locked-loop gain) at a legal slow-edge reference is 0.5724 … 1.1650× its ideal-reference value, 3 of 6 outside ±20 %. The shift bound is at nominal skew only (`sw_stat_mismatch = 0`, no mismatch allowance), and the charge resolution behind the secant (`kd`) ratios is not established, so neither the failing nor the passing secant checks are an established gain result (DR-045 Decision 2). The closed-loop jitter and spur figures assume an ideal reference.
- **Reference spur** — over the line at the binding 200 MHz, now measured
  directly: 11 of the 45 mandated points miss the line (worst −49.69 dBc,
  `sf`/−40 °C/3.30 V; `ff`/−40 °C/3.63 V at −53.51 dBc), with the direct
  ngspice-47 record quarantined by DR-028 from point-for-point composition
  with the ngspice-46-era derivations.
- **Lock time (small-signal settling)** — the Lock criterion it is timed to is
  not reached at 1 of the 45 mandated corners at a rule-compliant
  configuration, with a second corner's rule-selected run owed (DR-012,
  narrowed by DR-025).
- **Lock time, closed-loop cold-start / worst-case re-lock** — no closed PASS
  bound; most rows do not reach a sustained `LOCK` within the tested window.
- **Output duty cycle** — below the 45 % floor at the low-frequency band edge.
- **Lock detector** — T4/T5 uncharacterized below 25 MHz. T1′/T2′ are met only
  on a part trimmed to the rule, which no procedure available at this die's
  pads can perform (DR-022, DR-029).
- **Supply range, 5.0 V analog rail** — no 5.0 V-class device; never simulated
  above 3.63 V.
- **Area** — the first assembled `pll_top` measures 0.4078 mm², over the
  ≤ 0.30 mm² row (×2.217 top-level overhead against the ×1.664 the row holds
  to); the block sum alone still meets it. DR-041 holds the row and records
  it unmet; it is not re-derived to fit.

This list is machine-checked against the table rather than kept by hand:
`spec/lib/check-spec-row-coverage.sh` fails if a row whose Verdict says UNMET
or NOT MET has no bullet here, or if a bullet names a row that no longer says
so. Until 2026-09-26 it was a single hand-kept sentence, and it had drifted
three ways: it omitted four of the rows above outright (the 200 MHz band-top
jitter, the reference spur, the closed-loop cold-start lock time and the output
duty cycle), it still listed the lock detector's T1/T2 window as unmet after
#411's trim met it on a trimmed part, and it counted the Lock-criterion miss at
2 of 45 corners after DR-025 narrowed it to 1.

### 5.1 Value provenance: which quoted numbers CI re-derives from committed evidence

**Eleven of this repository's eighteen claim checkers read this document, and
until 2026-09-26 not one check in the tree graded a number.** They grade counts, citations
and their supersession, spec-row and decision-record coverage, the I/O list,
the corner universe a row was measured on, the reproduction commands, the
bias-pin drive, and the forge references — so a row could cite the current
record, name the right grid, carry the right verdict, and still quote a value
that is not in that record. The largest remaining ungraded surface was the
measured value itself.

**That sentence read "Eleven checks grade the table above" from 2026-09-26
until this revision, and what went wrong with it is worth stating rather than
quietly correcting.** Eleven was every checker this repository then had bar
the one the same commit added, each counted as grading this table because it
grades something the table rests on. Six more have landed since, so the number
stopped matching anything — and the convention it was counted under cannot be
re-derived at all, because "grades something the table rests on" is a
judgement. The two counts above are re-derived instead:
`docs/lib/check-claim-checker-inventory.sh` enumerates `*/lib/check-*.sh` and
counts the members whose own text — or that of a `.py` sibling they delegate
to — names this file's path, and it fails this repository's CI if either
number here differs, or if this sentence is **deleted**, which would otherwise
be the cheapest way to stop a count going stale. The same check grades
`docs/claim-checker-inventory.md`, the ratified answer to which checkers
exist, against the same enumeration — and that is where the drift had already
landed rather than merely threatened: `sim/lib/check-artifact-manifests.sh`
was committed on 2026-10-23 and that file went three weeks with no row for it,
asserting a total of sixteen over a table of sixteen while the tree held
seventeen. A total and a row count that are maintained together agree with
each other whatever the tree says, which is why rule 3 grades the row *set*
and not its length.

The table below closes it for the values it names. Each entry gives the
`sim/` record, the committed per-corner evidence inside it — a reduced CSV, or
the record's own per-point table where that is what the campaign committed — or,
for a campaign whose evidence is outside the record convention, a method
directory and either the per-point result *set* inside it or one *named* point
of it where the figure is a single point's and says so; and
the reduction that produces the figure, and
`sim/lib/check-quoted-value-provenance.sh` fails this repository's CI if the
re-derived value does not equal the figure **rounded to the precision written**
(`247.8 MHz` against a derived 247.751 passes; against 247.6 it does not), if
the figure has drifted between §5 and this table in either direction, if an
entry reduces a record the §5 row does not itself cite, or if a §5 row is
accounted for by neither a graded value (this table or either of the two
derived-figure tables below) nor a stated reason.

The reduction language is `min`/`max`/`mean`/`sum`/`sig3`/`maxmag`/`count` over
one committed table, optionally grouped (`max(min(fosc_hz) by bundle+temp_c+vdd_v)`
is the worst-case *guaranteed* floor: the lowest frequency each corner can
reach, taken over corners) and optionally filtered (` where col op value`, with
`~=` for substring containment on an id column). One named
filter, `on-icp-trim-rule`, is the contracted space the loop-dynamics rows are
stated over — the (f_ref, trim-code) pairing
[the Icp trim-code rule](../../spec/pll.md#icp-trim-code-rule) requires. **That
rule is read out of `spec/pll.md` by the check, never written into it**, for the
same reason `check-pvt-coverage-claims.sh` computes the mandated grid size from
the harness: if the ratified rule changes, what CI enforces changes in the same
commit.

Two figures in the Output band row are properties of an ordered *curve* rather
than reductions of cells, and the language carries a group-sequence form for
them. `count(non-monotonic(fosc_hz by vctrl_v) by bundle+temp_c+vdd_v+band)`
orders each of the 504 (corner, band) curves by control voltage and counts the
curves that are neither non-decreasing nor non-increasing — *monotonic* as this
document words it, in either direction. `min(adjacent-overlap(fosc_hz by band)
by bundle+temp_c+vdd_v)` takes, per corner, the worst
`max(f in band k) / min(f in band k+1) − 1` over every band code `k` and its
successor `k+1`, which is negative if a corner leaves a coverage hole. The
pairing is `band` with `band+1` rather than "the next band code present", so
the ordering column has to be integer-coded and spaced by exactly 1: a corner
holding bands `0, 1, 3` is **rejected** rather than examined over its one
remaining pair. **The monotonicity figure is a zero, which is the most
dangerous kind of figure to grade**: a derivation that quietly examined nothing
reports the same `0` as a clean grid. So the check treats an empty group set, a
curve with fewer than two points, and a repeated control voltage inside a curve
as failures rather than passes, and prints the number of groups it examined
(`2667` here: `504` curves + `63` corners + the `2100` Monte Carlo samples of
the next paragraph, which are `100` samples at each of that campaign's 21
corners) in its own OK line. A worst *overlap* is silent in the same way
about how many intervals it was the worst of, so that line also prints the
number of adjacent band pairs examined (`441` here: `7` pairs × each of the
`63` corners, one pair for each of the `8` band codes bar the last).

Those two sentences read `867` and `300` until 2026-09-28, and the correction is
worth stating rather than quietly applying: #597 widened the mismatch campaign's
corner axis from three corners to 21, so the group count the check prints moved
from 867 to 2667 and the sample count from 300 to 2100 — while every graded
*value* stayed correct, because the check re-derives each of them from the
evidence on every run. **A section that narrates what CI prints was the one part
of this document CI did not grade**, and this is what that cost: the numbers
drifted for a day in the paragraph whose whole subject is numbers that cannot
drift. The adjacent-pair count beside them (`441`) did not move, because the
systematic sweep it counts did not.

**So the narration itself is graded now, and its arithmetic with it** (issue
#626). `check-quoted-value-provenance.sh` locates each of the three sentences
that narrate its OK line — the two above and the magnitude-bound one below — by
the words it is written with, compares the count in its parenthetical
against the count the OK line is about to print, and fails if they differ — or
if the sentence has been **deleted**, because otherwise removing a narration
would be the way to stop it being stale, which is the doctrine
`check-characterization-coverage.sh`'s aggregate-count rule already states. The
breakdowns are graded as arithmetic rather than as decoration: operands joined
by `+` must sum to the total beside them and operands joined by `×` must
multiply to it, which is what makes `2100` — the addend that actually drifted —
a number CI re-derives rather than a number this paragraph remembers. The run of
operands ends at the first quoted number the operator does not join, so the
`100` samples per corner above is prose rather than a fourth addend.

**The overlap figure's mismatch counterpart is graded in the same table, and it
needed no new grammar.** `min(adjacent-overlap(...))` above reduces
*frequencies*, and it is **mismatch-off** — the systematic sweep runs one
nominal die, so the inequality it answers is "does band `k` reach band `k+1`'s
floor on the typical part". `sim/vco-tuning-range`'s joint two-band draw asks
the same question **per die**, by drawing both bands of a pair from one
per-instance mismatch draw, which makes the overlap ratio a per-sample quantity;
the campaign then commits its own reduction of those samples, one row per
sampled point in `corners/20260927-220631-546a397/per_point.csv`, with the 3σ
low tail, the systematic ratio at that same point, the fraction of margin kept,
the two bands' correlation and the independent-draw reading each in their own
column. (That record is itself re-qualified under the open_pdks `f6eeac7`
re-pin, on batch-fleet receipts, by
`sim/vco-tuning-range/records/20261228-052608-c2203a4.md` (#826); the
quoted figures remain the predecessor's.) So the nine figures §5 quotes
from it are plain `min`/`max`/`count` over
a committed table: `min(ratio_3s_lo)` is the binding point's tail, `min(sys_ratio)`
is the deterministic ratio at that point (the `27 %` above, restated as the
ratio the column holds), `min(margin_left_pct)` is the thinnest margin retention
on the sample, `count(rows)` over `per_point.csv` and over `mismatch.csv` are
the point and draw counts, `count(rows where verdict == PASS)` is the 11/11
verdict, `min(rho)`/`max(rho)` are the two ends of the correlation the
"largely common-mode" reading rests on, and `count(rows where ind_bound < 1.0)`
is how many points the wrong statistic would have failed. **One figure is
deliberately not restated as a percentage**: the per-die overlap stays a ratio,
because `(ratio − 1) × 100` is arithmetic this table has no operator for and
rule 7's `−` resolves a *ratified* constant rather than a literal 1 — so §5
quotes `1.13935` against `1.26784` where the mismatch-off row beside it quotes
`27 %`, and a reader comparing the two is comparing a ratio to a ratio.

**One figure is a statistic rather than an extremum, and it needed the language
to grow** — the Reference spur row's term-1 mismatch figure, **17.09 %**. It is
`|mean| + 3σ` (`sig3`, with σ the *sample* standard deviation) over the
per-sample worst-magnitude of three control-voltage points, at the worst of the
campaign's 21 corners: three nested reductions rather than one,
`max(sig3(worst-magnitude(mism_pct by vctrl_v) by seed) by corner)`. Every level
is load-bearing, and **the two readings the same samples give when a level is
collapsed are both smaller** — 15.6653 % with the samples folded to their
magnitudes before the tail is taken, and 12.421 % with that folding *and* all 21
corners pooled (`20260927-102154-d004d5b`'s own per-corner and pooled tables).
That is why **DR-018 Decision 3** names the statistic instead of describing it:
the campaign's own reported figure moved from the folded reading to this signed one
under DR-018 Amendment A1 (issue #487), *raising* term 1 from 13.22 % to 17.48 %
on the same 300 committed samples, on a design that had not changed. **Those
figures are this paragraph's history, not its current reading**, and until
2026-09-28 the paragraph presented them as both: `17.48 %` and the
13.2172 %/10.94 % collapse pair are the three-corner axis's, which #597
superseded by widening the axis to 21 corners. The statistic did not change, nor
did a word of why each of its levels is load-bearing — only the corner set the
worst case is taken over, which is exactly the drift the graded table below
cannot have, because it re-derives its `17.09 %` from the cited record's samples
on every CI run while this prose restated a number from memory. So the
reduction is spelled out here rather than hidden inside a verb a reader would
have to trust. §5.2's `check-mismatch-charge-derivation.sh` reduces the same
samples to the same statistic by its own arithmetic, because it needs the number
as an *ingredient* of the charge totals rather than as a figure quoted in prose;
the two are deliberately independent routes to one number, and each script's
header names the other so neither can drift quietly.

**One figure is a bound rather than an end, and the language grew a second
non-extremum aggregate for it** — the Supply sensitivity — DC row's
**`5.7 mV`**, the agreement between each cell's measured `VCTRL` travel and
what its selected band requires from the open-loop table. The column it
reduces, `predicted_minus_measured_v`, is *signed*: it runs from −0.6 mV to
+5.7 mV over the 15 cells. A claim written "to within 5.7 mV at every cell" is
therefore not `max()` — `max()` reports the positive end and `min()` the
negative one, and either would grade one side of a two-sided bound and print
it as the bound, which is precisely the defect the fourth table exists to
catch. `maxmag(predicted_minus_measured_v)` is `max(|v|)`: the smallest number
that bounds the column from both sides, whichever side happens to be the
larger today. If a future re-read moved the negative end past −5.7 mV, `max()`
would still report 5.7 and pass; `maxmag` reports the new bound and fails.

Discarding the sign is what makes the aggregate right, and it is also what
makes it quiet — `5.7` alone cannot tell a reader whether the set ever had two
sides at all, the same silence a worst adjacent overlap has about how many
intervals it beat. So the check prints, in its own OK line, how many signed
values each bound covered and how many of them fell on the far side of zero
from the binding end (`15` and `3` here). And one guard that `worst-magnitude`
carries is deliberately **absent** here: that verb keeps the selected point's
sign, so a tie between `+x` and `−x` is a coin toss and is refused; this
aggregate discards the sign, so both ties give the same answer and there is
nothing to be ambiguous about. A guard copied without its reason would reject
a document that is not wrong.

Two things this grading turned up rather than fixed silently. **`17.48 %` was
quoted in §5 and appeared in neither this table nor the ungraded list below** —
a figure nobody had graded and nobody had declared ungraded, which is exactly
the omission the fourth table exists to make visible, found in the row whose
verdict rests on a derivation. And the §5 row cited the decision record that
*interprets* the campaign without citing the campaign itself, so the
`sim/mc-cp-mismatch` record is added to that row's Source cell here. That
citation also states what the campaign is: a **3-corner subset** of the mandated
45 at n = 100 mismatch samples each, which is why this entry's Record column
names the subset rather than letting a reader assume the grid.

**Three rows were ungraded for a reason that was false, and the reason was
always the same one.** Two rows sat in the exclusion table below — Output band,
closed-loop ("the `output-range` records' `corners/` directories hold per-corner
simulator logs only; no reduced CSV was committed, so the '0 of 45 corners'
verdict cannot be re-derived without re-running the campaign") and Lock time,
closed-loop ("not a reduced per-corner CSV, so the 21/135 and 1/135 row counts
cannot be recomputed from committed evidence") — and two figures of a third,
Multiplication ratio, sat in the ungraded-figure table ("the record commits
`retiming_margin.csv` (17 rows, the margin claim) but not the per-point ratio
table"). **All three were wrong in the same way.** Each of those three records
commits its full per-point table: `sim/output-range`'s 90 closed-loop
band-edge runs with a `Status` per run, `sim/lock-time`'s 270 cold/relock runs
with a `Status` and a `DN guard` per run, and `sim/divider-ratio-chain`'s 235
chain points with the programmed `n_target`, the measured `n_fb` and
`testbench/derive.py`'s own `ratio_pass`. They are committed in the records' own
Markdown rather than in a `.csv` beside them, and **"no CSV" had been read as "no
evidence"** three times without anyone opening a record to look. Two of the
three excuses even said which files the directory *does* hold, so the reading
was never blocked by missing information — only by the assumption that evidence
means a file with a `.csv` on the end.

So the reduction language now accepts a second evidence form,
`<record-id>.md § <first column>` — the pipe table inside a record, named by its
first column. A markdown table can be elided where a CSV cannot, so that form
carries a correspondence rule a CSV does not need: **the table must have exactly
one row per committed per-corner log** — 90 rows against 90 logs, 270 against
270, 235 against 235 — and where the table's first column is the per-corner
point id (`sim/divider-ratio-chain` writes one; the other two head that column
`Corner` and split the corner across three) the row *sets* are compared too, not
merely their sizes. A truncated, summarised or hand-trimmed table fails instead
of reporting a smaller count that reads like an answer; the correspondence is
checked against the raw logs, never against the record's own declared point
count, which is the claim and not the evidence; and the check's OK line says
which tables got the stricter of the two rules, so the weaker one is never
applied silently.

**A fourth row left the exclusion table on 2026-09-27, and its reason had the
same shape as those three: a limit of the check, written as a property of the
evidence.** The random/noise-driven period-jitter row said "an upper bound from
a method directory, not a record — `sim/period-jitter/random-bound/` has no
`records/` …, and this check resolves record ids," and then said, in its own
next clause, that the evidence *is* committed and that every figure the row
quotes is regenerated from it. Both halves were true, and together they are not
a reason: "this check only reads records" is a fact about the check. DR-032's
campaign runs several decks per point with a reduction between them, which is
why it sits outside `sim/harness`'s record convention — but its 45 per-point
reductions are committed as `results/transient_*.json`, beside the 45
simulation logs that produced them, which is more per-point evidence than most
records commit, not less.

So the reduction language now accepts a **third evidence form: a method
directory.** The Record(s) column holds `sim/<campaign>/<method>` instead of a
record id, and the Evidence column holds
`<results glob> against <logs glob>` — two paths relative to it, each with
exactly one `*`, which is the point id. Each matched JSON document becomes one
row and its nested keys become dotted column names (`bound.total_pct`,
`noisy.sigma_upper_pct`, `operating_point.temp_c`), so the same grammar reduces
it. Four rules travel with the form, three of them the dialect of rules this
section already applies and one new:

- **The point sets must be equal by identity**, not by count — the 45 ids
  `results/transient_*.json` matches against the 45 that `logs/grid_*.txt`
  does. This is the in-record table's anti-truncation rule in a form where a
  directory can be trimmed as quietly as a markdown table can be elided: a
  `max()` over 44 of 45 points still bounds something and a `count(rows)` over
  them is 44, which reads like an answer. Identity is always available here —
  both names carry the id — so unlike the second form this one has **no weaker
  count-only rule to fall back on**, and none is offered.
- **The logs are named by the entry, not guessed by the check.** A method
  directory's stage names need not match its log names: these results are
  `transient_*` and the logs that produced them are `grid_*`, because one grid
  run per point feeds four stages' reductions. A check that guessed the log
  glob from the results glob would have compared a set against itself and
  called it corroborated.
- **Each document must agree with its own filename** — its `point` field must
  be the id the name declares. A file copied to a new name passes the set
  comparison and then contributes another point's numbers under this point's
  id.
- **A method directory that commits a `records/` is refused.** This form exists
  for evidence outside the record convention, and if a campaign ever gains
  records its evidence is reachable by id and must be reduced that way. Without
  that guard the form would be a route around rule 2's citation requirement for
  every record in the tree. In its place, the citation rule is enforced on the
  **path**: the §5 row's own Source cell must name the very results glob the
  entry reduces, not merely the directory it sits in.
- **A per-point glob matching one point is refused rather than reduced.** The
  form's whole purpose is to prove a *set* was complete; one member is a single
  file wearing a glob's clothes, and every aggregate over it returns that
  point's own number while the entry's shape says "over the grid." A
  single-point figure is owed the *fourth* form instead, below — which is what
  that refusal's own comment in the check said it was owed, and it was owed to
  the `validate` stage's `0.910 ± 0.042`.

**A fourth evidence form: a named single point, which is that refusal answered
rather than repeated.** The one-point refusal above is right about a *glob*: a
glob promises a set, so one member is a promise unkept. It is not a statement
about the evidence, and for one day it was read as one. `0.910 ± 0.042` sat in
the ungraded-figure table below citing that refusal, while DR-032's `validate`
stage had all along committed `results/validate_typical_27c_3.30v.json` beside
the log that produced it, with both numbers of the figure inside — which is the
same shape of reason as the three "no CSV was committed" excuses that were
false and the two operator-shaped ones that were work owed: **a limit of the
check written down as a property of the evidence.**

So the Record(s) column may hold the same method directory with an Evidence
cell of the same `<results> against <logs>` shape and **no `*` in either
path** — a form whose name states "one point" and therefore claims nothing
about a grid. Three rules travel with it, two of them the glob form's in this
dialect and one new:

- **Each file must declare the point its name does.** The document's `point`
  field must be the tail of *both* basenames' stems — the results file's and
  the log's. That is the glob form's filename-agreement rule and its
  named-not-guessed rule folded into one comparison, because with no glob
  there is no captured id and the document's own claim about itself is the
  only thing that can pair the two files. The stems need not be *equal*: a
  stage prefix may differ between a reduction and the run that produced it,
  which is the whole reason the glob form names its logs glob separately.
- **No aggregate, and therefore no count.** The reduction must be a bare
  dotted column name. This is the rule that makes the form an answer to the
  one-point refusal rather than a way around it: that refusal's objection is
  not that one point is too little evidence for any figure, it is that
  `max()` over one row returns that row's number *under a grid-shaped verb*,
  so the sentence is broader than the evidence. Dropping the verb removes the
  overclaim. `count(rows)` is refused with the rest, and would be even if
  counts were harmless here — over a named single point it is `1` for every
  document ever written, a figure about the form and not about the design.
- **The `records/` refusal and the path-citation rule apply unchanged**, the
  latter now naming the single results path the §5 row must cite. That
  citation is this entry's half of the bargain, exactly as writing `0.1 dB`
  and `0.5 dB` as two figures was the range refusal's.

And §5 owed the other half. `0.910 ± 0.042` is *two* numbers — a point
estimate and an interval half-width — so grading the figure as written would
have stated the estimate and never looked at the error bar, which is the
two-ended-range defect under a different punctuation mark. §5 now writes them
as two figures, and the table grades `bias_lti_vs_transient.ratio` and
`bias_lti_vs_transient.se` as two entries. Rules 7 and 8 refuse this form, for
the glob form's reason: no figure of that shape is graded today, and a path
nothing exercises is not a path to ship.

Three figures of that row are now graded against its 45 points: the headline
bound `0.338 %` (`max(bound.total_pct)` — the worst of the 45, which is what an
upper bound over a grid means), the `45 of the mandated PVT points` the bound is
claimed at (`count(rows)`, tied by the rule above to 45 simulations that ran),
and the `95 %` one-sided confidence (`min(confidence)` — a *minimum*, so a point
that had been reduced at a weaker limit would lower it and fail, where a maximum
would hide it behind the other 44). A fourth figure of the same row is graded
against a ratified line rather than against the grid directly: `1.48×`, the
margin DR-032 states between that `0.338 %` bound and the 0.50 % `spec/pll.md`'s
supply-ripple derivation allocates to the random component — the same
measurement, re-derived from the same evidence, against a constant read out of
the spec by its own resolver (§5.1's third table, which grows a `\` operator and
a method-directory evidence form for exactly this entry, below). The row's two
remaining headline figures — the `validate` stage's `0.910` transient-over-model
ratio and its `0.042` standard error — are graded through the named-single-point
form above, as two entries rather than as the one `±`-joined string §5 used to
write.

**The same row acquired a second bound and, for one day, an ungraded half of
itself.** DR-033 (`sim/period-jitter/in-band-bound/`) closed DR-032's declared
scope gap — the charge pump, PFD, divider and lock detector, which DR-032
*argued* small rather than bounding — and §5 quoted four new figures for it
(five, once the two-ended combined bound is written as the two figures it is)
while §5.1 gained no entry at all. Both of this section's mechanisms stayed
silent: the figures were not graded, and they were not disclosed as ungraded
either, so the honesty mechanism did not fire in place of the grading one and
neither of the check's own counts moved. The only reason the numbers were known
to be right was that a re-derivation pass had checked them by hand, and a hand
check is not a check — which is the sentence this whole section exists to act
on. **Five more entries of the glob form now grade them, over DR-033's own 45
`results/bound_*.json` documents**: the in-band bound `0.0249 %`
(`max(bound.in_band_pct)` — the worst of the 45, which is what an upper bound
over a grid means), the `45 points` it is claimed at (`count(rows)`, tied to 45
simulations that ran by the same point-set-identity rule), the `15.8×` headroom
(`min(bound.headroom)` — a *minimum*, for `min(confidence)`'s reason: a point
with less headroom must lower the figure rather than hide behind the other 44),
and both ends of the combined random half, `0.2559` and `0.3388 %` (`min` and
`max(bound.combined_pct)`), as two figures rather than as the `…`-joined range
§5 writes them in — the same discipline the `0.910 ± 0.042` pair and the spur
row's `0.1–0.5 dB` needed, for the same reason: **the number at the front of a
two-ended claim is not the claim.**

`15.8×` is worth a sentence on *which* table grades it, because its shape
argues for the third or the fifth and its evidence does not. It is a ratio of
two measurements — DR-033's own bound against the margin DR-032's leaves — so
there is no ratified line for the third table's registry to resolve, and the
fifth table's one operator is `shortfall-from`, which is a different figure
(`(B − A)/B`, not `B/A`). Neither of those is the reason it belongs in the
first table, though. The reason is that DR-033's reduction **already computed
the ratio and committed it**, as `bound.headroom` in every one of the 45
documents, so re-deriving it needs no operator and no second ingredient: it is
a column, and a column is the first table's business. Adding a
ratio-of-two-measurements operator to the fifth table to express a figure that
is already committed would be the untested, unused path that table's own text
declines to ship. With those five entries the row has **no ungraded figure at
all** again — the state it was in before DR-033 landed, and the state those
four figures' absence from §5.1 had quietly ended.

**One thing §5.1 alone could not have caught, and a sibling check now does.**
Nothing mechanically enumerates §5's headline figures (see the ungraded list's
own caveat below), so a *newly quoted* figure that is in neither of this
section's tables is invisible here by construction: rule 5 is exhaustive over
§5 *rows*, and this row was already graded. What the omission did leave behind
was a coverage claim with no per-bound evidence rule behind it —
`check-pvt-coverage-claims.sh` took the union across a row's citations, so
DR-032's complete 45 satisfied the row while DR-033's family, cited in the same
Source cell and claimed at all 45 points in its own right, was graded by
nothing. That check now grades each cited method-directory result family on its
own, which is the structural half of this repair: a future bound landing in
this row cannot be quoted at 45 points on evidence that covers three.

Fourteen figures across those two formerly-excluded rows are now graded: the
closed-loop band-edge row's `45-point PVT grid`, `90 runs` and its headline
`0 of 45 corners` (`count(rows where Status == PASS)` — a **zero**, of the kind
§5.1 already treats as the most dangerous figure to grade, which is why the row
count and the corner count beside it are graded from the same table rather than
assumed), the four figures its 2026-11-11 successor added to the same row
(`90 rows`, `7 are unmeasured`, `2 rows` and the `28 of 90 rows` its own
reproduction gate turned on), and the closed-loop lock-time row's `270-run
grid`, `45 corners`, both `135` halves, `21/135`, `1/135` and the `255/270`
DN-branch guard. Grading the
numerators while trusting the denominators would have been the same half-job this
section keeps catching, so each `135` is re-derived as its own
`count(rows where Condition == …)`. One caveat that the grading makes visible
rather than fixes: the band-edge row also cites `20260819-190341-70a4128`, which
supersedes exactly one of those 90 rows (`ff`/27 °C/3.30 V `hi`, replacing a
hand-killed `ERROR` with a reproducible CAPPED/stall characterization). That
record commits one row against four logs, so it is not readable under the
correspondence rule above, and its own status — still not a `PASS` — is what
keeps the graded zero true. The zero is therefore re-derived over the 90-run
table and *reasoned* over that one superseding row, which is stated here rather
than left for a reader to notice.

**What that zero is a claim about changed on 2026-11-11, and the grading is
what made the change visible.** `20261111-184929-73837b9` supersedes the
90-run baseline in full and its own table reads `2 rows` PASS, so the zero is
no longer a statement about this campaign's current record — it is a statement
about a superseded one, re-derived from that record's own committed table and
labelled as such in the row. Both halves of this document's convention had to
move for that to be legible rather than silent. The row names the successor and
attributes the zero to the baseline; and the four figures above are graded from
the successor's committed CSVs, so the sentence "it did not reproduce" is
itself re-derived rather than asserted. The weaker claim the verdict rests on
— no corner passing at **both** edges — is true of both records and is what
survives the supersession, which is why the verdict did not move while its
evidence did.

The check that should have caught the gap between those two states could not
see it, and that is fixed in the same pass.
`sim/lib/check-record-supersession.sh` asked only that a document name *some*
successor of a record it cites, so the proposal naming
`20260819-190341-70a4128` — the August one-row correction — satisfied it while
the November full-grid successor went unnamed here for two days, after
`sim/CHARACTERIZATION.md` had already been updated to cite it. That check now
also fails when a reader-facing document cites a predecessor whose successor
the aggregation names and it does not: the aggregation's job is to be current,
a separate check already keeps it level with the record tree, so deferring to
it needs no judgement about which of several successors is the important one.
Rule 3 in that script's header states why recency alone would have been the
wrong rule.

The Multiplication ratio row makes three claims, and each is now graded against
its 235 points.
**Coverage** — `61 distinct N` at 200 MHz — is graded twice deliberately, once
over the *programmed* ratio (`n_target`) and once over the *measured* one
(`n_fb`): the first is what "exercised" means, the second is what the chain
actually produced, and the two agreeing at 61 is the "every integer from 4 to
64, no holes" claim that neither count carries alone. The 200 MHz restriction is
`where corner-id ~= f200` because the per-point table has no input-rate column
of its own; the twelve 10 MHz bottom-of-band points reuse N ∈ {4, 64}, so
dropping the filter would give 61 by accident today and go wrong silently the
first time a bottom-of-band point adds an N the 200 MHz sweep does not have.
**Correctness** — `0 ratio errors` — is `count(rows where ratio_pass != 1)`, the
record's own two-node criterion: the settled retimed-FB period *and* the
un-retimed DIVOUT period both within 0.05 of the programmed N, so a mis-read on
either shows up as a disagreement rather than as a period counted twice. And the
denominator, `235 chain points`, is `count(rows)`, which the one-row-per-log rule
ties to 235 simulations that ran. `check-pvt-coverage-claims.sh` already graded
`235` and its `2835`-cell cross-product against the record's *declaration*;
these are the same numbers against the per-point evidence, which is precisely
what the ungraded list said could not be done.

**Two UNMET verdicts whose own counts nothing graded.** Until this pass the
Supply sensitivity — DC row had two graded figures, `−294` and `2.255e-4`,
both frequency figures from the 45-point grid record — the half of that row
that *passes*. Its verdict, **UNMET on Budget 2, at 9 of 15 cells**, and every
figure the row's three findings rest on came from the re-reading record
`20260925-044237-4ff4f65` (DR-021), which the row cites and which commits all
three of its analyses as per-corner CSVs, and none of them was graded or
declared ungraded: the verdict's own count was the omission this section's
fourth table exists to make visible, sitting in the row it was least safe to
miss. Twenty-nine entries now grade it. (The Reference spur row had the same
hole at a smaller scale: its `−54.5` was graded, but not the two corner-count
figures its verdict stated at the time, nor `−54.9`, the other of the "two
coldest
corners" that made that count. All reduce `spur_by_corner.csv` —
`spur_dbc <= -55` and the `ff`/−40 °C point — so they are graded beside it.) Its three findings each reduce the
CSV that states them — `criterion1_verdict_classes.csv` (45 rows: the 10
failing corners and their 2 / 8 split, the frequency headroom, and DR-012's
settled grading joined per corner), `criterion1b_vctrl_budget.csv` (15 rows,
one per (bundle, temperature) cell: the `VCTRL` travel, both Budget 2
readings, the window margin) and `criterion3_end_recovery.csv` (the three
step/ramp corners) — and the two point-level window claims reduce the grid
record's own `supply_steady.csv` ripple peaks, not the cell table, because
they are stated over 45 points rather than 15 cells. Four things the grading
needed are stated rather than left in the reductions:

- **A zero stated over a disjunction is graded as one zero per disjunct.**
  "0 of 45 corners missed either frequency check" and "0 of 45 points leave"
  the 0.9–2.7 V window are each an *or*; the where-clause is conjunctive, so
  each is two entries (`fdev` and `ferr` headroom below 1; ripple floor below
  0.9 V and ripple peak above 2.7 V), and two zero counts bound the union at
  zero. The record's "4 of 45 outside" DR-001's 0.9–2.4 V window is then
  `vctrl_max_v > 2.4` alone — exact because the floor-side count beside it is
  the graded zero.
- **The step/ramp figures are pinned to their corner.** `−20.3 mV/µs`,
  `18.75 µs`, `17.2 mV`, `20.0 mV` and the hold `≈8 µs short` are
  `ss`/−40 °C's, filtered as such; unfiltered, the slope reads `−31.7` from
  the `ff` corner. `8 µs short` grades the committed 7.69 µs at the precision
  written, and it is what the row already calls it — an extrapolation at a
  measured rate, the optimistic end of a bracket, not a measurement.
- **`0.60–0.72 ns` of static-phase movement is a magnitude of a signed column**
  (`d_phi_window_ns` is −0.6048 and −0.7216 at the two phase-class corners),
  so it is graded at scale `−1`, which swaps which aggregate gives which end.
  That is safe only because the check compares the *signed* result: a
  positive value in the selection would come out negative, and a larger
  negative one would move the `0.72`, so a sign-flipped scale fails loudly
  rather than reading a mixed-sign column as a magnitude.
- **Where the row states a membership, the membership is graded, not only
  the count.** "The 2 settled violations … are inside the 8" is two entries:
  the grid holds exactly 2 settled violations of the ratified ≤ 1 ns bound,
  and 2 of them are in the lock-flag class. "The 2 were sampled while still
  decaying" is the phase class's count of DR-012 `settled == no` — the whole
  class, not a sample of it.

Four figures of the row were left out of that pass, none of them a reduction
of one column: three ratios and one two-sided magnitude bound. Two of the
three ratios — `1.41×` and `47 %`, the ones whose second ingredient is a
*ratified line* — are graded in the third table below. **The magnitude bound
is graded in the first table now, and it is the entry that says most about
what this list is for.** `5.7 mV` was declined because the grammar had only
extrema: `max()` returns a signed column's positive end and `min()` its
negative one, and "matches … to within 5.7 mV at every cell" claims both ends
at once, so either aggregate would have graded half of a two-sided bound and
called it the bound. That is a statement about the *grammar*, not about the
evidence — the same kind of obstacle as the range refusal below, and with the
same disposition: it is work owed, not an exemption. `maxmag(COL)` is that
work. **The third ratio is graded in the fifth table**, for the reason the
fourth table had recorded against it: its divisor is not a ratified line but
another measurement, `rms_exponential_mv`, so there was nothing for the third
table's registry to resolve. That was a true statement about the third
table's reach and a wrong place to stop — none of the four figures left out
of that pass is still ungraded.

**Re-pinned evidence (#827, child of #790).** Two of the records this table
quotes have since been re-qualified under open_pdks `f6eeac7`, the revision
#789 re-pinned to: `20260802-100727-082c879` → `20261114-093804-ad9eef8`
(`divider-ratio-chain`) and `20260919-002812-1b12179` →
`20261114-091604-ffbc0e2` (`lock-detector`). Neither re-run moves a figure
quoted below — the chain's worst setup margin goes 302.83 → 302.86 ps, every
other chain figure reproduces exactly, and the lock detector's `window_edges`
table is byte-identical at all seven ladder corners — so the `Record(s)`
column still names the record each number was actually read from, which is
what a provenance row is for. Re-pointing these rows at the successors, and
re-deriving §5 against them, is #829's scope. The old-vs-new deltas are in
[`sim/REPIN-DELTAS-f6eeac7-lock-divider.md`](../../sim/REPIN-DELTAS-f6eeac7-lock-divider.md). A third record this
document cites outside the table, `20260925-050022-6d57802`
(`lock-window-proxy`), is re-qualified by `20261114-194051-c8750de` — and
that one *did* move two of its pad-proxy policy verdicts, which the same
delta document sets out in full. The last of the nine, the 1872-point
trim-code map `20260917-185928-8adff3d` (`lock-window-trim`), is re-qualified
by `20261117-201624-7252a70` — a **null on every point** (`twin_r`/`twin_f`
identical to the last printed digit, derived tables byte-identical), landed
by the harness's per-point artifact banking (#1049): the minting attempt
adopts 1871 of its 1872 points from earlier attempts' stored logs, which is
how a grid whose fleet floor exceeds one agent step completes without
re-spending any attempt's compute.

| §5 row | Quoted value | Record(s) | Evidence file | Reduction | Scale |
|---|---|---|---|---|---|
| Output band | `6.449 MHz` | `20260731-175947-0a12e6c` (63-point grid) | `vco_tuning.csv` | `max(min(fosc_hz) by bundle+temp_c+vdd_v)` | `1e-6` |
| Output band | `247.8 MHz` | `20260731-175947-0a12e6c` (63-point grid) | `vco_tuning.csv` | `min(max(fosc_hz) by bundle+temp_c+vdd_v)` | `1e-6` |
| Output band | `504` | `20260731-175947-0a12e6c` (63-point grid) | `kvco_by_point.csv` | `count(distinct bundle+temp_c+vdd_v+band)` | `1` |
| Output band | `0 non-monotonic curves of 504` | `20260731-175947-0a12e6c` (63-point grid) | `kvco_by_point.csv` | `count(non-monotonic(fosc_hz by vctrl_v) by bundle+temp_c+vdd_v+band)` | `1` |
| Output band | `27 %` | `20260731-175947-0a12e6c` (63-point grid) | `kvco_by_point.csv` | `min(adjacent-overlap(fosc_hz by band) by bundle+temp_c+vdd_v)` | `100` |
| Output band | `1.13935` | `20260927-220631-546a397` (11-point mismatch sample) | `per_point.csv` | `min(ratio_3s_lo)` | `1` |
| Output band | `1.26784` | `20260927-220631-546a397` (11-point mismatch sample) | `per_point.csv` | `min(sys_ratio)` | `1` |
| Output band | `42.8` | `20260927-220631-546a397` (11-point mismatch sample) | `per_point.csv` | `min(margin_left_pct)` | `1` |
| Output band | `11` | `20260927-220631-546a397` (11-point mismatch sample) | `per_point.csv` | `count(rows)` | `1` |
| Output band | `11` | `20260927-220631-546a397` (11-point mismatch sample) | `per_point.csv` | `count(rows where verdict == PASS)` | `1` |
| Output band | `2200` | `20260927-220631-546a397` (11-point mismatch sample) | `mismatch.csv` | `count(rows)` | `1` |
| Output band | `0.8874` | `20260927-220631-546a397` (11-point mismatch sample) | `per_point.csv` | `min(rho)` | `1` |
| Output band | `0.9958` | `20260927-220631-546a397` (11-point mismatch sample) | `per_point.csv` | `max(rho)` | `1` |
| Output band | `10` | `20260927-220631-546a397` (11-point mismatch sample) | `per_point.csv` | `count(rows where ind_bound < 1.0)` | `1` |
| Multiplication ratio | `302.83 ps` | `20260802-100727-082c879` | `retiming_margin.csv` | `min(setup_margin_s)` | `1e12` |
| Multiplication ratio | `235 chain points` | `20260802-100727-082c879` | `20260802-100727-082c879.md § corner-id` | `count(rows)` | `1` |
| Multiplication ratio | `0 ratio errors of 235 chain points` | `20260802-100727-082c879` | `20260802-100727-082c879.md § corner-id` | `count(rows where ratio_pass != 1)` | `1` |
| Multiplication ratio | `61 distinct N` | `20260802-100727-082c879` | `20260802-100727-082c879.md § corner-id` | `count(distinct n_target where corner-id ~= f200)` | `1` |
| Multiplication ratio | `61 distinct N` | `20260802-100727-082c879` | `20260802-100727-082c879.md § corner-id` | `count(distinct n_fb where corner-id ~= f200)` | `1` |
| Period jitter (open-loop sensitivity) | `2.51 %` | `20260804-211600-f599a65` (63-point grid) | `raw_measures.csv` | `max(rip_tj_rms_pct where rdiv == r16)` | `1` |
| Period jitter, closed-loop, deterministic (control-ripple) | `0.0508` | `20260905-192724-a2ba48f`, `20260906-015602-f9bef9d`, `20260906-024225-12bccda`, `20260906-063728-f3c9c23`, `20260906-080511-69b36ef`, `20260906-095050-3a8a6ef` | `period_jitter_by_corner.csv` | `min(tj_rms_pct)` | `1` |
| Period jitter, closed-loop, deterministic (control-ripple) | `0.2691` | `20260905-192724-a2ba48f`, `20260906-015602-f9bef9d`, `20260906-024225-12bccda`, `20260906-063728-f3c9c23`, `20260906-080511-69b36ef`, `20260906-095050-3a8a6ef` | `period_jitter_by_corner.csv` | `max(tj_rms_pct)` | `1` |
| Period jitter, closed-loop, deterministic, at the 200 MHz band top | `0.0628` | `20261129-120623-f196fea` | `period_jitter_by_corner.csv` | `min(tj_rms_pct)` | `1` |
| Period jitter, closed-loop, deterministic, at the 200 MHz band top | `0.3825` | `20261129-120623-f196fea` | `period_jitter_by_corner.csv` | `max(tj_rms_pct)` | `1` |
| Period jitter, closed-loop, deterministic, at the 200 MHz band top | `45 points` | `20261129-120623-f196fea` | `period_jitter_by_corner.csv` | `count(rows where verdict_vs_1pct_rms_draft == PASS)` | `1` |
| Period jitter, closed-loop, random/noise-driven | `0.338 %` | `sim/period-jitter/random-bound` | `results/transient_*.json against logs/grid_*.txt` | `max(bound.total_pct)` | `1` |
| Period jitter, closed-loop, random/noise-driven | `45 of the mandated PVT points` | `sim/period-jitter/random-bound` | `results/transient_*.json against logs/grid_*.txt` | `count(rows)` | `1` |
| Period jitter, closed-loop, random/noise-driven | `95 %` | `sim/period-jitter/random-bound` | `results/transient_*.json against logs/grid_*.txt` | `min(confidence)` | `100` |
| Period jitter, closed-loop, random/noise-driven | `0.910` | `sim/period-jitter/random-bound` | `results/validate_typical_27c_3.30v.json against logs/validate_typical_27c_3.30v.txt` | `bias_lti_vs_transient.ratio` | `1` |
| Period jitter, closed-loop, random/noise-driven | `0.042` | `sim/period-jitter/random-bound` | `results/validate_typical_27c_3.30v.json against logs/validate_typical_27c_3.30v.txt` | `bias_lti_vs_transient.se` | `1` |
| Period jitter, closed-loop, random/noise-driven | `0.0249 %` | `sim/period-jitter/in-band-bound` | `results/bound_*.json against logs/grid_*.txt` | `max(bound.in_band_pct)` | `1` |
| Period jitter, closed-loop, random/noise-driven | `45 points` | `sim/period-jitter/in-band-bound` | `results/bound_*.json against logs/grid_*.txt` | `count(rows)` | `1` |
| Period jitter, closed-loop, random/noise-driven | `15.8×` | `sim/period-jitter/in-band-bound` | `results/bound_*.json against logs/grid_*.txt` | `min(bound.headroom)` | `1` |
| Period jitter, closed-loop, random/noise-driven | `0.2559` | `sim/period-jitter/in-band-bound` | `results/bound_*.json against logs/grid_*.txt` | `min(bound.combined_pct)` | `1` |
| Period jitter, closed-loop, random/noise-driven | `0.3388 %` | `sim/period-jitter/in-band-bound` | `results/bound_*.json against logs/grid_*.txt` | `max(bound.combined_pct)` | `1` |
| Reference spur | `−57.0` | `20260816-132150-5f405e7` | `spur_by_corner.csv` | `max(spur_dbc)` | `1` |
| Reference spur | `−72.7` | `20260816-132150-5f405e7` | `spur_by_corner.csv` | `min(spur_dbc)` | `1` |
| Reference spur | `−54.5` | `20260816-132150-5f405e7` | `spur_by_corner.csv` | `max(spur_dbc_at_200mhz)` | `1` |
| Reference spur | `17.09 %` | `20260927-102154-d004d5b` (21-corner vertex set) | `mc_cp_dc.csv` | `max(sig3(worst-magnitude(mism_pct by vctrl_v) by seed) by corner)` | `1` |
| Reference spur | `−54.9` | `20260816-132150-5f405e7` | `spur_by_corner.csv` | `max(spur_dbc_at_200mhz where process == ff and temp_c == -40)` | `1` |
| Reference spur | `5/5 corners` | `20260816-132150-5f405e7` | `spur_by_corner.csv` | `count(rows where spur_dbc <= -55)` | `1` |
| Reference spur | `11 of the 45` | `20261122-174251-f9f5a7c` | `spur_by_corner.csv` | `count(rows where verdict_vs_minus55dbc == FAIL)` | `1` |
| Reference spur | `34 points pass` | `20261122-174251-f9f5a7c` | `spur_by_corner.csv` | `count(rows where verdict_vs_minus55dbc == PASS)` | `1` |
| Reference spur | `−49.69` | `20261122-174251-f9f5a7c` | `spur_by_corner.csv` | `max(spur_dbc)` | `1` |
| Loop bandwidth | `25.96` | `20260731-202550-82af5a9` | `loop_margins.csv` | `min(fc_min_hz where on-icp-trim-rule)` | `1e-3` |
| Loop bandwidth | `429.5` | `20260731-202550-82af5a9` | `loop_margins.csv` | `max(fc_max_hz where on-icp-trim-rule)` | `1e-3` |
| Phase margin | `47.4°` | `20260731-202550-82af5a9` | `loop_margins.csv` | `min(pm_min_deg where on-icp-trim-rule)` | `1` |
| Phase margin | `105` | `20260731-202550-82af5a9` | `loop_margins.csv` | `count(rows where pass_pm == 1)` | `1` |
| Phase margin | `140` | `20260731-202550-82af5a9` | `loop_margins.csv` | `count(rows)` | `1` |
| Lock time (small-signal settling) | `71 µs` | `20260731-202550-82af5a9` | `loop_margins.csv` | `max(settle_max_s where on-icp-trim-rule)` | `1e6` |
| Lock time (small-signal settling) | `120` | `20260731-202550-82af5a9` | `loop_margins.csv` | `count(rows where pass_lock == 1)` | `1` |
| Power | `318 µA` | `20260731-175947-0a12e6c` (63-point grid) | `vco_tuning.csv` | `max(isupply_a where fosc_hz >= 90e6 and fosc_hz <= 110e6)` | `1e6` |
| Power | `159` | `20260731-175947-0a12e6c` (63-point grid) | `vco_tuning.csv` | `count(rows where fosc_hz >= 90e6 and fosc_hz <= 110e6)` | `1` |
| Power, closed-loop measured | `0.9863` | `20260901-155456-46b92f8` | `supply_steady.csv` | `min(p_tot_w)` | `1e3` |
| Power, closed-loop measured | `1.98` | `20260901-155456-46b92f8` | `supply_steady.csv` | `max(p_tot_w)` | `1e3` |
| Power, closed-loop measured | `45` | `20260901-155456-46b92f8` | `supply_steady.csv` | `count(rows)` | `1` |
| Supply sensitivity — AC (ripple) budget | `2.51 %` | `20260804-211600-f599a65` (63-point grid) | `raw_measures.csv` | `max(rip_tj_rms_pct where rdiv == r16)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `−294` | `20260901-155456-46b92f8` | `supply_steady.csv` | `min(fdev_ppm)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `2.255e-4` | `20260901-155456-46b92f8` | `supply_steady.csv` | `max(ferr)` | `1` |
| Output duty cycle | `44.375` | `20260817-100354-0e9cfc9` | `raw_measures.csv` | `min(duty_pct)` | `1` |
| Output duty cycle | `50.696` | `20260817-100354-0e9cfc9` | `raw_measures.csv` | `max(duty_pct)` | `1` |
| Output duty cycle | `7` | `20260817-100354-0e9cfc9` | `raw_measures.csv` | `count(rows where duty_pct < 45)` | `1` |
| Output duty cycle | `90` | `20260817-100354-0e9cfc9` | `raw_measures.csv` | `count(rows)` | `1` |
| Output levels and drive | `1.006` | `20260817-100354-0e9cfc9` | `raw_measures.csv` | `min(voh_ratio)` | `1` |
| Output levels and drive | `1.044` | `20260817-100354-0e9cfc9` | `raw_measures.csv` | `max(voh_ratio)` | `1` |
| Output levels and drive | `−0.040` | `20260817-100354-0e9cfc9` | `raw_measures.csv` | `min(vol_ratio)` | `1` |
| Output levels and drive | `−0.006` | `20260817-100354-0e9cfc9` | `raw_measures.csv` | `max(vol_ratio)` | `1` |
| Lock detector | `1.14` | `20260919-002812-1b12179` (117-point grid) | `window_edges.csv` | `min(asserted_up_to_s where process == fs and temp_c == -40.0 and vdd_v == 3.63)` | `1e9` |
| Lock detector | `1.16` | `20260919-002812-1b12179` (117-point grid) | `window_edges.csv` | `min(did_not_assert_from_s where process == fs and temp_c == -40.0 and vdd_v == 3.63)` | `1e9` |
| Lock detector | `1.78` | `20260919-002812-1b12179` (117-point grid) | `window_edges.csv` | `min(asserted_up_to_s where process == ss and temp_c == 125.0 and vdd_v == 2.97)` | `1e9` |
| Lock detector | `1.80` | `20260919-002812-1b12179` (117-point grid) | `window_edges.csv` | `min(did_not_assert_from_s where process == ss and temp_c == 125.0 and vdd_v == 2.97)` | `1e9` |
| Kvco | `154.3` | `20260731-175947-0a12e6c` (63-point grid) | `kvco_by_point.csv` | `max(kvco_hz_per_v where inside_v1_band == 1)` | `1e-6` |
| Output band, closed-loop | `45-point PVT grid` | `20260819-160843-4e32f91` | `20260819-160843-4e32f91.md § Corner` | `count(distinct Corner+Temp+VDD)` | `1` |
| Output band, closed-loop | `90 runs` | `20260819-160843-4e32f91` | `20260819-160843-4e32f91.md § Corner` | `count(rows)` | `1` |
| Output band, closed-loop | `0 of 45 corners` | `20260819-160843-4e32f91` | `20260819-160843-4e32f91.md § Corner` | `count(rows where Status == PASS)` | `1` |
| Output band, closed-loop | `90 rows` | `20261111-184929-73837b9` | `output_range_rows.csv` | `count(rows)` | `1` |
| Output band, closed-loop | `7 are unmeasured` | `20261111-184929-73837b9` | `output_range_rows.csv` | `count(rows where status == ERROR)` | `1` |
| Output band, closed-loop | `2 rows` | `20261111-184929-73837b9` | `output_range_rows.csv` | `count(rows where status == PASS)` | `1` |
| Output band, closed-loop | `28 of 90 rows` | `20261111-184929-73837b9` | `row_comparison.csv` | `count(rows where verdict == FAIL)` | `1` |
| Lock time, closed-loop cold-start / worst-case re-lock | `270-run grid` | `20260831-052456-effc505` | `20260831-052456-effc505.md § Corner` | `count(rows)` | `1` |
| Lock time, closed-loop cold-start / worst-case re-lock | `45 corners` | `20260831-052456-effc505` | `20260831-052456-effc505.md § Corner` | `count(distinct Corner+Temp+VDD)` | `1` |
| Lock time, closed-loop cold-start / worst-case re-lock | `135` | `20260831-052456-effc505` | `20260831-052456-effc505.md § Corner` | `count(rows where Condition == cold)` | `1` |
| Lock time, closed-loop cold-start / worst-case re-lock | `135` | `20260831-052456-effc505` | `20260831-052456-effc505.md § Corner` | `count(rows where Condition == relock)` | `1` |
| Lock time, closed-loop cold-start / worst-case re-lock | `21/135` | `20260831-052456-effc505` | `20260831-052456-effc505.md § Corner` | `count(rows where Status == PASS and Condition == cold)` | `1` |
| Lock time, closed-loop cold-start / worst-case re-lock | `1/135` | `20260831-052456-effc505` | `20260831-052456-effc505.md § Corner` | `count(rows where Status == PASS and Condition == relock)` | `1` |
| Lock time, closed-loop cold-start / worst-case re-lock | `255/270` | `20260831-052456-effc505` | `20260831-052456-effc505.md § Corner` | `count(rows where DN guard == PASS)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `45-point grid` | `20260901-155456-46b92f8` | `supply_steady.csv` | `count(distinct bundle+temp_c+vdd_v)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `0 of 45 corners missed either frequency check` | `20260925-044237-4ff4f65` | `criterion1_verdict_classes.csv` | `count(rows where fdev_headroom_x < 1)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `0 of 45 corners missed either frequency check` | `20260925-044237-4ff4f65` | `criterion1_verdict_classes.csv` | `count(rows where ferr_headroom_x < 1)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `3.4×` | `20260925-044237-4ff4f65` | `criterion1_verdict_classes.csv` | `min(fdev_headroom_x)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `4.4×` | `20260925-044237-4ff4f65` | `criterion1_verdict_classes.csv` | `min(ferr_headroom_x)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `10 failing corners` | `20260925-044237-4ff4f65` | `criterion1_verdict_classes.csv` | `count(rows where verdict != PASS)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `2 static-phase` | `20260925-044237-4ff4f65` | `criterion1_verdict_classes.csv` | `count(rows where failing_check == phi)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `8 lock-flag` | `20260925-044237-4ff4f65` | `criterion1_verdict_classes.csv` | `count(rows where failing_check == lock)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `2 were sampled while still decaying` | `20260925-044237-4ff4f65` | `criterion1_verdict_classes.csv` | `count(rows where failing_check == phi and settled_dr012 == no)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `0.60` | `20260925-044237-4ff4f65` | `criterion1_verdict_classes.csv` | `max(d_phi_window_ns where failing_check == phi)` | `-1` |
| Supply sensitivity — DC / closed-loop, full grid | `0.72 ns` | `20260925-044237-4ff4f65` | `criterion1_verdict_classes.csv` | `min(d_phi_window_ns where failing_check == phi)` | `-1` |
| Supply sensitivity — DC / closed-loop, full grid | `2 settled violations` | `20260925-044237-4ff4f65` | `criterion1_verdict_classes.csv` | `count(rows where settled_dr012 == yes and over_ratified_1ns_dr012 == yes)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `2 settled violations` | `20260925-044237-4ff4f65` | `criterion1_verdict_classes.csv` | `count(rows where settled_dr012 == yes and over_ratified_1ns_dr012 == yes and failing_check == lock)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `0.385` | `20260925-044237-4ff4f65` | `criterion1b_vctrl_budget.csv` | `min(span_full_v)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `0.846 V` | `20260925-044237-4ff4f65` | `criterion1b_vctrl_budget.csv` | `max(span_full_v)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `9 of 15` | `20260925-044237-4ff4f65` | `criterion1b_vctrl_budget.csv` | `count(rows where over_budget2_full_range == yes)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `15 (bundle, temperature) cells` | `20260925-044237-4ff4f65` | `criterion1b_vctrl_budget.csv` | `count(distinct bundle+temp_c)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `0 of 15 cells exceed it` | `20260925-044237-4ff4f65` | `criterion1b_vctrl_budget.csv` | `count(rows where over_budget2_half_range == yes)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `4 of 45 outside the window` | `20260901-155456-46b92f8` | `supply_steady.csv` | `count(rows where vctrl_max_v > 2.4)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `0 of 45 points leave it` | `20260901-155456-46b92f8` | `supply_steady.csv` | `count(rows where vctrl_min_v < 0.9)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `0 of 45 points leave it` | `20260901-155456-46b92f8` | `supply_steady.csv` | `count(rows where vctrl_max_v > 2.7)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `53 mV` | `20260925-044237-4ff4f65` | `criterion1b_vctrl_budget.csv` | `min(margin_dr003_v)` | `1e3` |
| Supply sensitivity — DC / closed-loop, full grid | `5.7 mV` | `20260925-044237-4ff4f65` | `criterion1b_vctrl_budget.csv` | `maxmag(predicted_minus_measured_v)` | `1e3` |
| Supply sensitivity — DC / closed-loop, full grid | `−20.3 mV/µs` | `20260925-044237-4ff4f65` | `criterion3_end_recovery.csv` | `min(slope_mv_per_us where bundle == ss and temp_c == -40)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `18.75 µs` | `20260925-044237-4ff4f65` | `criterion3_end_recovery.csv` | `max(recovery_us where bundle == ss and temp_c == -40)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `8 µs short` | `20260925-044237-4ff4f65` | `criterion3_end_recovery.csv` | `max(t_to_close_phase_us where bundle == ss and temp_c == -40)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `17.2 mV` | `20260925-044237-4ff4f65` | `criterion3_end_recovery.csv` | `max(overshoot_mv where bundle == ss and temp_c == -40)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `20.0 mV` | `20260925-044237-4ff4f65` | `criterion3_end_recovery.csv` | `max(settled_ripple_pp_mv where bundle == ss and temp_c == -40)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `19.5` | `20260925-044237-4ff4f65` | `criterion3_end_recovery.csv` | `max(overshoot_mv where bundle == typical)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `22.5 mV` | `20260925-044237-4ff4f65` | `criterion3_end_recovery.csv` | `max(overshoot_mv where bundle == ff)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `20.54 mV` | `20260925-044237-4ff4f65` | `criterion3_end_recovery.csv` | `max(rms_linear_mv where bundle == ss and temp_c == -40)` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `30.75 mV` | `20260925-044237-4ff4f65` | `criterion3_end_recovery.csv` | `max(rms_exponential_mv where bundle == ss and temp_c == -40)` | `1` |
| Reference input | `-0.5198` | `20261221-053627-de47ed5` | `reference_input_verdict.csv` | `min(shift_worst_s)` | `1e9` |
| Reference input | `0.4569` | `20261221-053627-de47ed5` | `reference_input_verdict.csv` | `max(shift_worst_s)` | `1e9` |
| Reference input | `-0.2538` | `20261221-053627-de47ed5` | `reference_input_verdict.csv` | `min(shift_edge5ns_s)` | `1e9` |
| Reference input | `0.3315` | `20261221-053627-de47ed5` | `reference_input_verdict.csv` | `max(shift_edge5ns_s)` | `1e9` |
| Reference input | `0.0035` | `20261221-053627-de47ed5` | `reference_input_verdict.csv` | `min(shift_levels_s)` | `1e9` |
| Reference input | `0.0185` | `20261221-053627-de47ed5` | `reference_input_verdict.csv` | `max(shift_levels_s)` | `1e9` |
| Reference input | `0.0000` | `20261221-053627-de47ed5` | `reference_input_verdict.csv` | `min(shift_duty30_s)` | `1e9` |
| Reference input | `0.0000` | `20261221-053627-de47ed5` | `reference_input_verdict.csv` | `max(shift_duty30_s)` | `1e9` |
| Reference input | `0.0000` | `20261221-053627-de47ed5` | `reference_input_verdict.csv` | `min(shift_duty70_s)` | `1e9` |
| Reference input | `0.0000` | `20261221-053627-de47ed5` | `reference_input_verdict.csv` | `max(shift_duty70_s)` | `1e9` |
| Reference input | `44` | `20261221-053627-de47ed5` | `reference_input_verdict.csv` | `count(rows where verdict == pass)` | `1` |
| Reference input | `26.5` | `20261221-053627-de47ed5` | `reference_input_points.csv` | `min(d_ref_s where process == fs and temp_c == 125 and vdd_v == 2.97 and waveform == worst and phase == p0)` | `1e12` |
| Reference input | `0.5724` | `20261221-053627-de47ed5` | `reference_input_gain.csv` | `min(kd_ratio where verdict == FAIL)` | `1` |
| Reference input | `0.6658` | `20261221-053627-de47ed5` | `reference_input_gain.csv` | `max(kd_ratio where verdict == FAIL)` | `1` |
| Reference input | `1.0280` | `20261221-053627-de47ed5` | `reference_input_gain.csv` | `min(kd_ratio where verdict == pass)` | `1` |
| Reference input | `1.1650` | `20261221-053627-de47ed5` | `reference_input_gain.csv` | `max(kd_ratio where verdict == pass)` | `1` |

**And the rows that have no re-derived value, with the reason.** This second
table is what makes the grading tables' coverage a claim rather than a sample:
every row of §5 is either graded (above, or in the derived-figure table that
follows) or given a reason here, and CI fails if one is in neither — or in
both. A row here is not a row nobody checked — it is a row whose number
is not the kind of thing committed evidence can settle. **The Reference input
row left this table on 2026-12-21**, when record `20261221-053627-de47ed5` gave its three
electrical lines a per-corner reduction (DR-045). **Three rows left this
table on 2026-09-26 because their reason was false rather than superseded** —
they said no reduced evidence was committed, and it had been committed all
along (above). The wording of the reason matters accordingly: "no CSV exists"
is not a reason, because a CSV is not the only committed evidence; "no evidence
of this exists" is.

| §5 row | Why no value here is re-derived from committed evidence |
|---|---|
| Integrated RMS jitter | N/A by design (DR-002 Decision 5). There is no number to re-derive and deliberately never will be |
| Phase noise | N/A by design (DR-002 Decision 5) |
| Standby current | Waived — no power-down mode exists in v1, so there is no state to measure |
| Area | Re-derived in CI already, by `layout/lib/check-layout-status-claims.sh`, from `layout/evidence/area-audit/area-audit.md` — the GDS bounding boxes `python3 layout/run_pv.py area` measures. Its evidence is `layout/`, not `sim/`, so it is graded there and deliberately not duplicated here |
| Reference input — frequency coverage | Reports the swept reference-frequency axis (1–25 MHz) from the cited campaigns. The waveform measurements have their own re-derived values in the Reference input row above |
| Supply range | States the swept independent axis of every other row (2.97/3.30/3.63 V), which `check-pvt-coverage-claims.sh` grades against the harness's supply points. There is no measured quantity of its own |
| Supply range, 5.0 V analog rail | **UNMET / not attempted.** No 5.0 V-class device exists in this design and nothing was ever simulated above 3.63 V, so there is no evidence of any kind to reduce — the point of the row |

**And the figures that are a measurement read against a ratified line.** The
first table reduces committed evidence and stops there, so a figure whose
second ingredient is a *spec line* rather than a column fell outside it. Two
did, both in the Supply sensitivity — DC row: **`0.71×`**, the worst measured
`VCTRL` travel over the 1.2 V Budget 2 allows (DR-037; it read 1.41× over the superseded 0.6 V), and **`47 %`**, the same travel
over the 1.8 V width of DR-003 Decision 5's measured control window. Until
2026-09-26 this section declined both, in the ungraded list below, for the
reason "a ratio to a spec line is arithmetic on the line, not a column of the
committed evidence." That is true about the column and wrong about the
conclusion — and §5.2 below had already shown why, for the spur derivation:
**a hand derivation is not ungradeable, because every ingredient it uses is
written down beside it.** Here there are exactly two ingredients. One is a
reduction this section already evaluates. The other is a number in `spec/pll.md`.

**Two shapes of figure say "against the line," and the table now carries
both.** A *ratio* answers "how many times the allowance," which is the shape a
budget row states — `1.41×` of Budget 2. A *distance* answers "how far past the
line," which is the shape a dBc row states: the Reference spur row's two cold
corners are **`0.5 dB`** and **`0.1 dB`** over the ratified −55 dBc, which is
`−54.51` and `−54.88` minus that line. When this table graded ratios and only
ratios, those two had nowhere to go, so §5 wrote the pair as the single range
`0.1–0.5 dB` and the ungraded list below had to decline it — **not for want of
evidence.** Both ends were *already* graded in the first table, as the dBc
figures `−54.5` and `−54.9`, and the ratified line was already being read out
of `spec/pll.md` for two other constants. What blocked it was the shape: a
range is not a figure (below), so the number at the front would have been
graded and the other end never looked at. Adding the subtraction is what let §5
write the two ends as two figures, which is how a refusal of a *shape* is meant
to end — in a rewritten claim, not a permanent exemption.

**A third shape said "against the line" too, and it was declined for a reason
that named the shape's *operand order* rather than a missing ingredient.**
`1.48×` — DR-032's margin between the random/noise-driven period-jitter row's
`0.338 %` bound and the 0.50 % `spec/pll.md`'s supply-ripple derivation
allocates to it — is *also* a measurement against a ratified line, but the
other way round from a budget row: **how many times a measurement the
allowance is**, not how many times the allowance a measurement is. The
existing `/` computes `reduction / constant`; this needed `constant /
reduction`, its own operator (`\`, the mirror image of `/`, since the shape
is `/`'s own reversed rather than a third kind of figure the way the
subtraction was) and its own constant, `period-jitter-random-allocation-pct`,
read out of the two independent statements of the 0.50 % line already in
`spec/pll.md` — the ripple derivation's own prose and the evidenced-split
table beside it. It is also this table's first entry to reduce a **method
directory** rather than a record's committed CSV: the measurement is the same
`max(bound.total_pct)` graded in the first table's method-directory form,
over `sim/period-jitter/random-bound`'s 45 per-point JSON documents, so the
generalization that table's rule 1 form needed arrived here rather than being
duplicated. Its sibling `15.8×` — DR-033's in-band bound against the margin
DR-032's own bound leaves — looks like a fourth entry for this table and is not
one: both of its ingredients are measurements, so there is no line to resolve,
and DR-033's reduction committed the ratio itself as `bound.headroom`, which
makes it a column of the first table's evidence rather than arithmetic this
table has to perform.

So a third table grades them, under the same rules as the first — the record
must resolve and be cited by the §5 row, the evidence must be committed, and
the figure must appear verbatim in the row — plus three the arithmetic needs:

- **The constant is read out of the document, never written into the check.**
  `budget2-vctrl-consumption-v` and `dr003-vctrl-window-width-v` resolve by
  reading `spec/pll.md` (and, for the window, the decision record the spec
  cites), for the same reason the Icp trim-code rule and the mandated grid size
  are read rather than asserted: when a line is re-ratified, CI has to fail in
  that same commit instead of grading the figure against the superseded line.
- **Every statement of the line must agree.** Each constant is required to be
  stated at least **twice**, independently, and the check fails if the
  statements differ. Budget 2's 0.6 V is stated in the spec table's Supply
  sensitivity target cell *and* in the heading of the section that derives it;
  the 0.9–2.7 V control window is stated in `spec/pll.md`'s ratified
  assumptions *and* in DR-003 Decision 5, which this proposal's own §5 row
  cites. A document that contradicts itself about a ratified number is a
  failure here rather than a coin toss over whichever statement the check's
  regex reached first. The **width** is then derived from the two ends rather
  than matched against the "1.8 V wide" the spec writes in passing, because the
  ends are what is ratified. The −55 dBc spur line reads the same way, from the
  spec table's row-7 target cell *and* from the `**Target:**` line of the
  `## Reference spur` section that derives it. `spec/pll.md`'s "Verification
  owed" table has a row that links to that same section, so the target cell is
  located as *the cell after the link whose whole content is the line* — a
  looser match would read an owner cell as a target and then report that the
  document contradicts itself.
- **The table's own statement of the constant is graded too.** The Constant
  column is the reader's handle on the arithmetic — `0.846 / 0.6` is checkable
  by eye, `0.846 / budget2-vctrl-consumption-v` is not — so it is compared
  against the resolved value and is not an input to the derivation.

One more guard belongs to the subtraction and the reversed ratio specifically.
**A constant that reads as zero is a failed read, not a datum**, and is
rejected for all three operators even though subtracting zero is harmless
arithmetic. Nothing normative in this specification is a zero, so a resolver
returning one means its regex has stopped matching the document — and a
silently-zero line would grade `−54.51 − 0` and report 54.51 dB of overshoot as
though it were evidence. `\` carries a guard the other two do not need: a
**measured** operand that reads as zero is refused too, because it is the
divisor there rather than the constant, and a bound that measured exactly zero
would otherwise report an infinite margin as though it were a number.

| §5 row | Quoted value | Record(s) | Evidence file | Derivation | Constant | Scale |
|---|---|---|---|---|---|---|
| Supply sensitivity — DC / closed-loop, full grid | `0.71×` | `20260925-044237-4ff4f65` | `criterion1b_vctrl_budget.csv` | `max(span_full_v) / budget2-vctrl-consumption-v` | `1.2 V` | `1` |
| Supply sensitivity — DC / closed-loop, full grid | `47 %` | `20260925-044237-4ff4f65` | `criterion1b_vctrl_budget.csv` | `max(span_full_v) / dr003-vctrl-window-width-v` | `1.8 V` | `100` |
| Reference spur | `0.5 dB` | `20260816-132150-5f405e7` | `spur_by_corner.csv` | `max(spur_dbc_at_200mhz) - reference-spur-line-dbc` | `−55 dBc` | `1` |
| Reference spur | `0.1 dB` | `20260816-132150-5f405e7` | `spur_by_corner.csv` | `max(spur_dbc_at_200mhz where process == ff and temp_c == -40) - reference-spur-line-dbc` | `−55 dBc` | `1` |
| Period jitter, closed-loop, random/noise-driven | `1.48×` | `sim/period-jitter/random-bound` | `results/transient_*.json against logs/grid_*.txt` | `max(bound.total_pct) \ period-jitter-random-allocation-pct` | `0.50 %` | `1` |

Both `VCTRL` numerators are the same `0.846 V` graded in the first table, and
both spur minuends are the same `−54.5` and `−54.9` graded there, each
re-derived here rather than quoted from there, so no figure can drift from the
reduction it is made of. The two spur entries are also **the same two reductions
in a different unit** — that is the whole content of the claim "0.5 dB over the
line," and writing it that way is what makes the −55 dBc line an ingredient CI
reads rather than a number a reader is asked to subtract in their head. The
period-jitter entry's own reduction, `max(bound.total_pct)`, is the same
method-directory reduction the first table's `0.338 %` is graded from — the
`\` entry does not introduce a second reading of the bound, it re-derives the
one reading against a second, ratified, operand.

And one guard arrived with this table that the first one needed all along: **a
range is not a figure.** The figure parser reads the number at the front of the
string, so a quoted `0.1–0.5 dB` would have been graded as `0.1` and the other
end would never have been looked at — *grading half of a two-sided bound and
calling it the bound*, which is the defect the fourth table below exists to make
visible. A range-shaped figure is refused outright in all three grading
tables — this one, the first, and the fifth below. That
refusal is not a way of declining work, and the entry it produced did not
survive the day: `0.1–0.5 dB` was refused on 2026-09-26 and graded on
2026-09-26, as the two entries above, once §5 wrote the two ends as two
figures. Refusing a shape is meant to end in a rewritten claim, not a permanent
exemption.

**One figure's second ingredient is not written down anywhere, because it is
measured.** The third table reaches a figure whose other operand is a ratified
line a resolver can read out of `spec/pll.md`. `33 %` — how much less residual
a straight line leaves than a single exponential over the same post-ramp
samples — has no line to read: its divisor is `rms_exponential_mv`, another
column of the same committed CSV. The ungraded list said exactly that, and was
right about the third table's reach and wrong to stop there. A fifth table
carries the shape:

| §5 row | Quoted value | Record(s) | Evidence file | Derivation | Scale |
|---|---|---|---|---|---|
| Supply sensitivity — DC / closed-loop, full grid | `33 %` | `20260925-044237-4ff4f65` | `criterion3_end_recovery.csv` | `max(rms_linear_mv where bundle == ss and temp_c == -40) shortfall-from max(rms_exponential_mv where bundle == ss and temp_c == -40)` | `100` |

`A shortfall-from B` is `(B − A) / B`: how far the first measurement falls
short of the second, as a fraction of the second. It is **not** a ratio, and
the distinction is the claim — 20.54/30.75 is 67 %, a true number that is not
what "33 % less residual" says. There is one operator here where the third
table has two, because this document states one shape of figure; a
ratio-of-two-measurements would be owed its own operator, its own tests and its
own paragraph, the way the subtraction was.

Four guards, and the second is the one that keeps this table from becoming a
fresh source of the omission the fourth table exists to expose:

- **One evidence file, structurally.** The table has a single Evidence column,
  so both operands necessarily reduce the same committed table under the same
  records. A reader re-derives the whole figure from one file.
- **Both operands must themselves be graded in the first table**, for this same
  §5 row. This is the third table's Constant rule in its own dialect: there,
  the stated constant is what makes `0.846 / 0.6` checkable by eye. Here there
  is no constant to state, so the reader's handle is that both ingredients are
  quoted in §5 and re-derived above — `1 − 20.54/30.75` is checkable by eye,
  `1 − max(…)/max(…)` is not. §5 did not previously quote either residual;
  that it does now is this entry's half of the bargain, exactly as writing
  `0.1 dB` and `0.5 dB` as two figures was the range refusal's.
- **No count on either side.** What this grades is a relative difference
  between two measurements of one quantity — two residuals in volts. A count
  is not that, and a figure that needs one needs a stated reason first.
- **The two reductions may not be the same text.** `1 − A/A` is 0 for every
  `A`, and 0 is a legitimate figure here — "no better fit at all" — so a
  column quietly compared with itself would report exactly what a real null
  result reports. The same column under two *different filters* is a real
  figure shape and is allowed; identical text is not. A measured zero divisor
  is refused for the third table's reason in the same dialect: there is then
  nothing for the other measurement to fall short of.

**And the figures inside graded rows that are still not re-derived.** Coverage
above is per *row*, not per *number*: a row with one re-derived value is not a
fully re-derived row. This fourth table is where the remainder is declared, and
CI grades each entry — the row must exist and must be one of the graded rows,
the reason must be given, the figure may not also appear as a graded value, and
**the figure must still appear verbatim in the §5 row it is declared against**,
so that editing §5 and not this list fails the build.

That last rule exists because this list was prose until 2026-09-26, and prose
does not get graded. It named four figures and silently missed a fifth: the
Output band row's `27 %` worst adjacent-band overlap, which was neither
re-derived nor declared ungraded. It is graded above now — as is the
monotonicity count, which this list previously carried — and so is the
Reference spur row's derived charge **total**, now that
`check-mismatch-charge-derivation.sh` (§5.2) reduces it from
`sim/mc-cp-mismatch`'s own committed samples rather than taking it on faith. The
two Multiplication ratio figures this list carried are graded above too, and
they came off it for a different and worse reason than the others: **the reason
they were listed was false**, not merely superseded — the per-point evidence the
entry said the record did not commit had been committed all along, in the
record's own Markdown (see above), exactly as for the two rows that left the
exclusion table in the same pass. A disclosure that cannot rot is still only as
good as the reading behind each line of it, and neither this table nor the
exclusion table above had ever been audited against the records they excuse.
**Two more came off it in the same pass for a reason of the third kind** — not
false, not superseded, but *incomplete*: `1.41×` and `47 %` were declined
because a ratio to a spec line "is arithmetic on the line, not a column of the
committed evidence," which stated a true fact about the evidence and drew the
wrong conclusion from it. They are graded in the third table above now, and
`33 %` — the last arithmetic-shaped entry, and the one whose stated reason was
that its divisor is another *measurement* rather than a line — is graded in
the fifth. The lesson those three leave is that **"arithmetic rather than a
column" was never a reason at all**: it named the shape of the figure instead
of a missing ingredient, and in all three cases every ingredient was already
committed. An entry that reaches for that phrasing again should be read as an
unfinished derivation.

**And one came off it for a reason of a fourth kind: the reason was true, and
the document changed so that it stopped being.** `0.1–0.5 dB` was declined
because a two-ended range is not a figure — an accurate statement about how it
was *written*, not about what was known. Both ends were already graded as dBc
values, and the ratified line was already being read. So §5 now writes the two
ends as two figures and the third table subtracts the line from each. That is
the disposition this list is supposed to push a shape-refusal toward: an entry
here whose only obstacle is the shape of the sentence is a **rewrite owed by
§5**, not a standing exemption, and it should be read that way every time one
appears.

**And one came off it for a reason of a fifth kind: the reason was true about
the grammar, and the grammar grew.** `5.7 mV` was declined because "the
grammar has no magnitude aggregate" — an accurate statement about the language
the first table was written in, not about the evidence, which had committed
the signed column all along. `maxmag(COL)` is that gap closed, and the entry
is graded in the first table above. It sits alongside the range refusal as the
second shape of obstacle this list must never let harden: a missing *operator*
and a two-ended *sentence* are both work owed, and neither is a property of
the measurement.

**Taking the three kinds together, every entry this list has ever carried whose
obstacle was the language rather than the evidence is now gone** — a shape, an
operator, an aggregate, and three "arithmetic, not a column" readings that were
each an unfinished derivation. That is the whole disposition of this table: it
is a queue of work owed, and only an entry naming something the *evidence* does
not contain may sit in it indefinitely.

**A sixth figure came off this list on 2026-09-27, and its reason had the same
shape as the range and the missing aggregate: the obstacle was the operand
order, not the evidence.** `1.48×` was declined as "a ratified line over a
measurement, the one direction the third table's `/` does not carry" — true
about that table's one existing operator, and wrong to stop there, in the same
way the range refusal and the missing `maxmag` aggregate were: the fix was a
second operator, not a permanent exemption. It is graded in the third table
now, as `max(bound.total_pct) \ period-jitter-random-allocation-pct`.

**A seventh came off it the same day, and it is the sharpest instance of the
kind yet — because the reason cited *this document's own guard* as though a
guard were evidence.** `0.910 ± 0.042` was declined on two grounds, and both
were about the check. The first, that a `±` is two numbers, is the range
refusal wearing different punctuation, and the range refusal's stated
disposition has been a rewrite owed by §5 since the day it was written; §5 now
writes the estimate and the error bar as two figures. The second cited the
method-directory form's one-point refusal — and that refusal's own comment in
`check-quoted-value-provenance.sh` had already said what was owed instead: "a
single-point figure is owed a named single-file form, with its own paragraph
and its own tests." A guard that names the work it defers is not an exemption;
this list quoted only the deferral. The named-point form above is that work,
and the two figures are graded in the first table.

The lesson generalises past the three kinds already recorded here, and it is
the one that should be read first the next time an entry is written: **an
entry whose reason quotes a rule of this section is an entry with no reason at
all.** The evidence either contains the number or it does not, and every
sentence of the form "the check does X" is a description of work, not of a
measurement.

What remains is two figures in two rows, and neither is about the grammar:

| §5 row | Figure | Why it is not re-derived |
|---|---|---|
| Kvco | `115.8 MHz/V` | Two reasons, either sufficient. Selecting the point evaluates [the band-selection rule](../../spec/pll.md#band-selection-rule) (lowest band code that reaches the target) at every corner — a derivation, and one whose answer depends on the control window: DR-036 (proposed) names DR-003's measured 0.9–2.7 V window as the rule's window and retires the predicted 0.9–2.4 V one, and the two select different bands. And the point itself is at Vctrl = 1.54 V, which the 7-point control sweep does not sample (its neighbours are 114.93 MHz/V at 1.50 V and 120.85 at 1.80 V), so no reduction of this CSV returns it. The adversarial `154.3 MHz/V` figure the rule exists to exclude *is* graded above, which is the half that bounds the risk |
| Lock time, closed-loop cold-start / worst-case re-lock | `{4,16,64}` | A stimulus *set*, not a number: the grammar above re-derives a figure, and this one is the three divide ratios the grid was run at. Its cardinality is pinned from both sides by figures that are graded — the 270 rows, the 45 corners and the two conditions the record's own table carries, which multiply to 45 × 3 × 2 — while the membership is graded against the record's declared sweep axis by `check-pvt-coverage-claims.sh`, as the `f_ref` span is for the Reference input row |

Nothing mechanically enumerates "every headline figure" out of §5's prose
cells, which quote hundreds of numbers, most of them commentary on a figure
rather than a figure. So this list's *completeness* is still a reviewer's
judgement; what CI now guarantees is that it cannot rot, and that what it
declares ungraded is genuinely not graded elsewhere in this section.

**One disclosure this check produced on its first run.** Grading the open-loop
period-jitter row's `2.51 % RMS` showed that the figure is the worst case over
the ripple-frequency axis **held at f_osc/16** — the setting the full 63-point
grid runs at, hence the `where rdiv == r16` filter above. The same record also
carries a deliberate 6-point ripple-frequency sub-sweep at 27 °C / 3.30 V /
band 5, and at f_osc/4 that sub-sweep reaches **3.24 % RMS**, 29 % worse than
the gridded worst case; the record states plainly that ripple jitter "at a
ripple frequency that matters must be **measured**, not extrapolated," because
its quasi-static model under-predicts by 1.2–2.3×. So the binding ripple
frequency is not the one the PVT grid was swept at, and it has not been
measured at the binding PVT corner. Scaled to the 20 mV pp budget the way the
row's own derivation scales, 3.24 % becomes **0.65 % RMS** rather than 0.50 % —
still inside the 1.0 % line, so no verdict here changes, but the margin is
1.5× rather than 2×. Tracked as an owed measurement, not folded silently into
the existing number.

### 5.2 Derivation provenance: the derived spur figures CI re-derives arithmetically and to their own raw samples

§5.1 grades a **measured** value by reducing a committed per-corner CSV. One
row above does not rest on a measured value at all: **Reference spur**. Its
closed-loop campaign measures 5 of the 45 PVT points, every one of them at
150 MHz and with device mismatch off, so what this document tells you about the
binding 200 MHz point — **0.67 dB inside the line**, rather than the ~6 dB the
older −61 dBc figure implied — is a hand derivation: a per-event charge total
carried through C2, a recorded TIE scale point, the narrowband-FM relation
`θ = 2π·f_out·TIE`, and a `20·log₁₀(θ/2)` at the end. Five derived figures, in
two tables of `spec/pll.md`, quoted here in a third document. §5.1's own
ungraded list declined that figure because it is "not a reduction of one CSV",
which was true and incomplete: **a hand derivation is not ungradeable, because
every ingredient it uses is written down beside it.**

`spec/lib/check-spur-derivation-arithmetic.sh` re-derives it, and fails this
repository's CI if the derivation stops reproducing its own figures. It reads
the two relations out of `spec/pll.md` rather than asserting them — as
`check-quoted-value-provenance.sh` reads the Icp trim-code rule and
`check-pvt-coverage-claims.sh` computes the mandated grid size from the harness
— so a re-ratified derivation fails the check in the same commit instead of
being graded against the superseded chain. Six rules: the stated relations must
be the ones it implements; the worst-case sum must be the linear add it calls
itself; the step table's chain must follow row by row from its own displayed
figures, with the unrounded end-to-end chain agreeing within 0.1 dB so that
rounding cannot stand in for arithmetic; every charge-accounting row must
reproduce its spur from its own total ΔQ; the measured table's scaled column
must add the `20·log₁₀(200/150)` = +2.50 dB constant its own header names (the
arithmetic on which two cold corners are UNMET at 200 MHz, written out by hand
five times); and **every absolute dBc figure anywhere in this proposal must be
one the specification contains** — measured, scaled, derived, or the ratified
`≤ −55 dBc` line itself, either at the precision `spec/pll.md` writes it or at
the finer precision its own arithmetic produces (which is how the −55.667 dBc
disclosure below is allowed to be stated at all).

| Derived figure | Total ΔQ | What that total prices |
|---|---|---|
| `−66.6 dBc` | 3.68 fC | Systematic asymmetry alone — the row DR-024 says a mismatch-off measurement is comparable with |
| `−61 dBc` | 6.67 fC | The original derivation: systematic plus the nominal-only statistical residual |
| `−58.6 dBc` | 9.24 fC | Statistical residual refreshed to the corner-combined campaign at its 21-point axis, term 1 still excluded |
| `−56.0 dBc` | 12.43 fC | …plus term 1 (UP/DN current mismatch) at its measured 3σ |
| `−55.7 dBc` | 12.97 fC | …plus term 1 at its ±20 % budget — the figure this row's 0.67 dB margin is stated from |

**One disclosure this produced, and one it retired.** The `−55.7 dBc` row is
−55.667 dBc carried through unrounded, and the 0.67 dB margin this document
states for the Reference spur row is that figure against the ratified line
rather than a rounding of −55.7. Rule 6 accepts the finer figure because it is
a value the check's own arithmetic produces, which is the clause that lets this
document quote the derivation more precisely than `spec/pll.md` rounds it to.
What retired is the `≈` marker: until DR-034 re-priced the stack the
"measured 3σ" row was written `≈ −57.0 dBc` against an unrounded value 0.05 dB
away from it — the only figure in the derivation that did not match at the
precision written, and the only place this check accepted one unit of slack. At
the re-priced total that row rounds cleanly, so no figure in the derivation
carries the marker today. Neither figure was ever re-rounded here to make it
tidy: `spec/pll.md` is the ratified specification, amended through a decision
record rather than by an agent rounding it differently.

**Where the charge totals themselves come from, now graded too.** The 9.24 /
12.43 / 12.97 fC totals add a corner-combined statistical residual and a
term-1 product that DR-018 derives in prose — and DR-034 re-derives at the
widened corner axis — from `sim/mc-cp-mismatch`'s committed samples. `spec/lib/check-mismatch-charge-derivation.sh` gives that
derivation its own machine reduction: for every (corner, seed) triple of
Vctrl points in the committed `mc_cp_dc.csv`, it selects the worst-magnitude
reading (the `cp-compliance` "worst point in window" convention), forms the
signed and folded `|mean| + 3*sd` per corner, and keeps the worst corner of
each — the same reduction `sim/mc-cp-mismatch/testbench/run.sh --restat`
implements, independently re-derived rather than trusted. It does the same
for term 3's residual net charge from `mc_pfd_cp.csv`, and — since #573 — for
the three remaining ingredients as well, each from its own campaign's
committed 45-corner grid rather than from the value DR-018's Input table
states for it:

| Ingredient | Re-derived from | By the reduction stated in |
|---|---|---|
| `Icp` = 7.21 µA at trim code 11 | `sim/cp-compliance/…-190821-734f483`'s `cp_dc.csv` | the campaign's own `cp_trim_range.csv` header ("mean of the two polarities at Vctrl = 1.65 V, min/max across every corner"), cross-checked against that file's own committed reduction |
| `T_ov` = 2.584 ns | `sim/pfd-deadzone/…-051356-8cedbba`'s `raw_measures.csv` | DR-018's own row label ("min UP/DN pulse at zero phase error, 45 corners"), with the zero-phase rows selected by parsing the dphi axis and cross-checked against the campaign's own `q_zero` marker |
| Systematic `\|q_up + q_dn\|` = 3.68 fC | `sim/cp-compliance/…-061841-c24ee3a`'s `cp_switch.csv` | DR-006 §8, whose worst case **and** median are both graded |

Every figure DR-018's Input table states for those three is graded against the
reduction rather than trusted, the corner grid each is a worst case over is
counted (45, read out of the table's own rows), and the trim code priced, the
named worst corner and the record ids are all read out of the documents rather
than hardcoded. The three charge totals are then built from the reduced
figures — not the written ones — and CI fails if any of them no longer
reproduces.

**That same term-1 statistic is graded a second, independent way in §5.1**, and
that is deliberate rather than duplicated by accident. §5.1's provenance table
reduces the same committed `mc_cp_dc.csv` to the same `17.48 %` through the
reduction language — `max(sig3(worst-magnitude(mism_pct by vctrl_v) by seed) by
corner)`, which is what that language grew a `sig3` aggregate and a
`worst-magnitude` group verb for — rather than through the arithmetic this §5.2
check hard-codes. The two answer different questions: this one asks whether the
*charge totals* still follow from their samples, §5.1's asks whether the
**percentage quoted in §5's own prose** is a reduction of committed evidence at
all, which is the "quoted in §5, graded in neither accounting table" defect the
provenance section exists to catch. Because they reduce the same samples to the
same number by two routes, a change to either one that moves the statistic makes
CI disagree with itself rather than drift quietly, and each script's header names
the other so the pairing is discoverable from either end.

What is still not re-derived, stated so the remaining gap is visible rather
than implied: both checks read committed evidence and neither runs a
simulator, so neither can say whether the simulation behind a CSV was the
right experiment — that is what each campaign's manifest, testbench and
record Methodology field answer, and what
`sim/lib/check-record-supersession.sh` keeps honest about *which* record is
current. C2 (1.814 pF) and the TIE scale point (0.669 ps at 1.825 mV) are
still taken as given, downstream of the charge totals, which is the boundary
`check-spur-derivation-arithmetic.sh` draws for itself. Nor does either check
grade the dB *margins* stated in prose ("1.6 dB inside the line", "~12 dB at
the two cold corners"), because a bare "dB" in this document is as often a
spread or a reserve as it is a difference of two graded numbers.

---

## 6. Layout, DRC/LVS, and post-layout status

**Block-level layout exists, and so does a first assembled top level that is not yet signoff-clean.** `layout/` holds a
proven, `klt`-aware DRC/LVS flow (issue #16,
`layout/evidence/inv-tb-proof/PROOF.md`) validated on a trivial
standard-cell inverter test cell — including a demonstrated catch of a
deliberately injected DRC violation and LVS mismatch — and that flow has
since been run against this design's own sub-blocks. Each PLL sub-block's
drawn, DRC-clean and LVS-matched state (LVS against an independently derived
reference netlist) is the generated table in `layout/STATUS.md`;
the footprints and evidence per sub-block:

| Sub-block | Top cell | As-drawn footprint (committed-GDS bounding box) | DRC | LVS | Evidence |
|---|---|---|---|---|---|
| VCO (#293, folded at #324, mirror re-arrayed at #336, resistor re-shaped at #381) | `vco_block` | 226.69 × 184.48 µm (0.0418 mm²; decap pair drawn as real devices at #759) | clean | **matched** | `layout/evidence/vco-layout/` (`PROOF-fold.md`, `PROOF-2d-fold.md`, `PROOF-lvs.md`, `PROOF-381-high-rs-resistor.md`, `PROOF-433-vdd-island-fix.md`) |
| PFD + charge pump (#294 via #299–#303, #385, #386; LVS at #440/#448; folded at #455; glue bus packed at #469, glue inverters interleaved at #473) | `pfd_cp` | 344.98 × 74.30 µm (0.0256 mm²) | clean (default **and** `--offgrid` signoff-grade) | **matched** | `layout/evidence/pfd-cp-layout/` (`PROOF.md`, including the first run's recorded mismatch and its root cause; `PROOF-455-fold.md`, `PROOF-469-glue-bus-packing.md`, `PROOF-473-glue-inverter-interleave.md`) |
| Divider chain (#295 via #306–#310, packed at #341, folded at #344, macro-track-packed at #454, routed over its device rows at #458) | `divider_chain` | 1317.66 × 41.99 µm (0.0553 mm²) | clean (also under `--offgrid`) | **matched** | `layout/evidence/divider-chain-layout/` (`PROOF.md`, `PROOF-fold.md`, `PROOF-macro-track-packing.md`, `PROOF-over-device-rows.md`) |
| Lock detector (#296; DR-014 trim network + LVS at #440/#449) | `lock_detector` | 294.80 × 103.75 µm (0.0306 mm²) | clean | **matched** | `layout/evidence/lock-detector-layout/PROOF.md` (including the first run's recorded mismatch, its DR-014-staleness root cause, and the regrown geometry's clean re-proof) |

Every DRC run above is against the PDK's own foundry signoff decks
(`$PDK_ROOT/libs.tech/klayout/drc/…`), not a curated subset, and every LVS
run is the PDK's own `run_lvs.py` reporting `Congratulations! Netlists
match.` — the recorded deck output is committed next to each GDS. These
counts are re-derived from the evidence tree in CI by
`layout/lib/check-layout-status-claims.sh`, so this section cannot silently
drift from the tree (it did once, for about five weeks: this section denied
the four sub-block layouts that were already committed — and §3 kept denying
them even in the change that corrected this section, which is why that check
now grades every absence-of-layout claim in both documents rather than a
list of three remembered sentences).

The footprint column is the **committed GDS bounding box**, re-derived in CI
by the same check from `layout/evidence/area-audit/area-audit.md` — the
audit `python3 layout/run_pv.py area` regenerates by measuring each
committed GDS — so it is the same measurement §5's Area row sums, not a
separately maintained figure. It was maintained separately once, and drifted
for exactly as long as one would expect. This table carried `vco_block` at
the extent #324's fold produced, two later geometry changes out of date
(#336's 2-D mirror array and #381's re-shaped high-Rs resistor each moved
it), and it carried `pfd_cp` at that block's `footprint` tuple — a union of
recorded sub-block extents — rather than at the drawn-shape bounding box
this column's heading promises. §5 carried the correct figure for both at
the same time, so the document stated two different sizes for the same
block. The numbers are now graded the way the prose already was; the exact
superseded figures are recorded in
`layout/evidence/area-audit/PROOF.md` and `layout/floorplan/PLL-FLOORPLAN.md`
§5.5 rather than restated here, because a check that grades a claim cannot
tell asserting it from quoting it.

**What is still open, stated as plainly as what exists:**

- **The assembled `pll_top` GDS (issue #297) is committed but is not
  signoff.** It places the four blocks above plus the physical loop filter
  (issue #748) and wires them against `design/netlist/pll_top.spice`; its
  wiring is checked from the exported file, with negative controls. The
  foundry DRC deck reports **one violation**, `MIMTM.3` on the loop filter's
  MIM capacitor C2 — inherited unchanged from that block, an option-A MIM on a
  flow targeting variant D's option B, and an open decision (#753). Top-level
  LVS is still to be run (#149). Evidence:
  `layout/evidence/pll-top-layout/PROOF.md`.
- **Post-layout extracted-netlist re-verification is still to be run**
  (issue #18). Every number in §5 is a schematic-level simulation result,
  and this proposal makes post-layout claims of any kind only once that run
  exists.
- **All four blocks are now LVS-matched.** `lock_detector`'s own window-delay
  cell predated DR-014's 4-bit trim network through issue #440's first
  block-level LVS attempt, so it was a smaller circuit than the ratified
  schematic describes and the deck correctly refused to match the two; issue
  #449 drew that trim network and the deck now reports a match, closing the
  last gap of the four.
- **The block footprints exceed the *draft* 0.15 mm² area budget by 1.50×, and
  the spec row has since been amended to ≤ 0.30 mm² on that measurement**
  (§5's Area row, "Known gaps" item 8,
  `layout/floorplan/PLL-FLOORPLAN.md` §5.1–§5.15,
  `spec/decision-records/DR-016-area-budget-amended-on-measured-floor.md`, and
  `spec/decision-records/DR-017-area-row-held-at-0.30-on-the-refreshed-measured-floor.md`,
  which holds the row there).
  The draft target is unreachable by measurement, not by projection: even
  assuming every Metal2 track routes at zero area cost, the blocks' own drawn
  device bands plus the loop filter are 1.13× it. On the block sum alone the
  estimate is 0.2254 mm² — 75.1 % of the amended row — with the margin sized
  to the ×1.25 top-level overhead factor; **the assembled `pll_top` measures
  0.4078 mm² and the row is recorded unmet (DR-041, below)**. It was 0.2733 mm² when
  DR-016 was written; three levers have since landed — #469 packed
  `cp_output_stage`'s glue-bus track band (0.2733 → 0.2730 mm², §5.12), #458
  routed the divider chain's Metal2 tracks into the plane over its own device
  rows (0.0926 → 0.0553 mm² for that block, 0.2730 → 0.2264 mm², §5.13) and
  #473 interleaved `cp_output_stage`'s glue inverters with the switches they
  drive (0.0264 → 0.0256 mm² for `pfd_cp`, 0.2264 → 0.2254 mm², §5.14) —
  which is why the number moved *down* under an unchanged row. Reduction work
  stays open: an unnamed `lock_detector` lever (that block's footprint having
  grown ~4.1× for the LVS match above). Reported as a spec amendment on the
  record, not rounded away.

Top-level assembly was delivered by issue #297 (closed; its record is
`layout/evidence/pll-top-layout/PROOF.md`), formal DRC/LVS reporting is
tracked at #149, and post-layout re-verification at #18. Earlier revisions of this
sentence named **#17** for top-level assembly; that was wrong twice over —
#17 is the *floorplan* issue (the block-placement skeleton described in the
bullet above, which it delivered), and it closed on 2026-09-08. This
proposal claims exactly the DRC/LVS closure the table above records, and no
more.

---

## 7. Open items before this proposal's evidence trail is considered complete

1. **The 5.0 V analog rail is entirely unexplored** (§2.1, §5). This design
   would need explicit design work — most plausibly an on-die 5.0 V→3.3 V
   regulation stage, or a harness accommodation to draw every domain from
   the 3.3 V digital rail — before it meaningfully exercises the Challenge's
   5.0 V rail. Nothing here should be read as implying that work has started.
2. **Random closed-loop period jitter has an upper bound at 150 MHz. Its
   magnitude at 200 MHz remains unquantified.** The deterministic simulations
   cover all 45 mandated PVT points at each frequency (§5). At the 200 MHz
   band top, `sim/period-jitter-band-top` measured 0.0628–0.3825 % RMS of
   the output period. At 150 MHz, the random-jitter bound covers every
   generator class in #580. DR-032 covers the VCO and loop-filter resistor,
   and DR-033 covers the in-band charge pump, PFD, divider and lock detector.
   **DR-020 recorded why a random-jitter estimate was deferred, and DR-023
   narrowed that explanation.** DR-020 found the random component not
   obtainable from any analysis this project's toolchain offers — no device
   noise in a transient analysis, a small-signal `.noise` analysis that needs
   a DC operating point a free-running oscillator does not have, and a
   `trnoise()` source whose amplitude the deck author chooses — and deferred
   it to silicon or to a noise-referral pipeline this project has not built.
   DR-023 re-measured those claims as committed, re-runnable probes
   (`sim/period-jitter/noise-toolchain-probe/`, where DR-020 had run
   inline, uncommitted ones) and located the gap more precisely: `.noise`
   **does** report per-device channel-thermal and flicker PSDs for the
   gf180mcu models at a bias point, so the device noise data is not what is
   missing. What is missing is a periodic-steady-state / `pnoise` path (`pss`
   is not a command in this build) to weight those PSDs over the ring's
   switching trajectory, across which they move by 46.6 dB (thermal) and
   95.9 dB (flicker). An earlier revision of this item credited DR-023 with
   DR-020's broader wording, which DR-023 exists to narrow. Neither record
   relaxes the ≤ 1.0 % RMS target, and DR-023 Decision 3 states what that
   leaves: the target's own supply-ripple derivation already allocates
   **0.50 % RMS** to this component, so the line is met in simulation for its
   deterministic half only and **the other half was an unverified budget**,
   not a demonstrated margin — until DR-032, below. **DR-030 then tests the falsification condition
   DR-023 had the discipline to state.** DR-023 Decision 2 said its finding
   would be overturned "if `pss` resolves, or if an ISF pipeline demonstrates
   convergence". `pss` still does not resolve; an ISF *extraction* now does
   converge — `sim/period-jitter/isf-bringup/` retires the load-bearing risk
   #520 named, Γ's accuracy at the switching edge, at ≤ 0.02 % over the last
   halving of the internal-timestep ceiling (2 ps → 1 ps, the setting it runs
   at; *not* every halving — 8 ps → 4 ps still moves `h` by up to 2.32 %) — but
   a converging ingredient is not a
   converging pipeline, and the two ingredients that are missing are the ones
   that would do the cyclostationary weighting. **DR-031 then builds those two,
   and measures the bound the cheaper alternative route was refused for want
   of.** `sim/period-jitter/sid-trajectory/` tabulates each ring device's
   channel-thermal and flicker generator at the bias it actually occupies at 24
   phases of the oscillation, plus the trajectory it is evaluated along, at three
   PVT points — sampled out of the ISF bring-up's own reference deck, so the two
   ingredients share one phase axis by construction rather than by coincidence.
   Its bound is stated against the average the integral actually contains, not
   the one that is easy to quote: against the `h²`-weighted `S_eff = Σh²S/Σh²`,
   biasing each device at its own peak-\|I_d\| phase reproduces the
   channel-thermal generator to **−1.15 … +1.06 dB** (0.88–1.13× in jitter RMS)
   for all four device classes, where the raw cyclostationary span is 67–115 dB
   and bounds nothing. **The row stayed UNMET after DR-031, and DR-031 said why
   in its own words**: the assembly is not built; the bound holds at 1 of 45 corners
   while the unweighted spans move 40 dB across three; the weighted average rests
   on an effective 2.4 of 12 sampled phases for the two device classes whose ISF
   weight is exactly available; and the flicker half is not a defined quantity
   until `spec/pll.md`'s Period jitter row states an observation interval, which
   that row's Verification-owed table then recorded as owed. So DR-023's clause
   was narrowed rather than fired. **DR-032 then answers the row without the
   assembly, with an upper bound over all 45 mandated points** —
   `sim/period-jitter/random-bound/`, ≤ 0.338 % RMS at the worst of them
   against the 0.50 % allocation. Each ring and output-buffer generator is
   injected as `trnoise()` at the **maximum** of its own density over its own
   trajectory, so the stationary approximation can only over-state the jitter —
   the one-signed bound option (B) was refused for want of — with flicker
   folded in through the loop's error transfer, which makes the bound
   independent of the observation interval DR-031 asked about. The bias
   generator, whose noise has a memory of many periods, is bounded by a
   small-signal analysis checked against the transient; it is the largest of
   the terms. The row now reads **MET as an upper bound**; it is not an
   estimate. **DR-033 then bounds the in-band generators DR-032 left as an
   argument** — `sim/period-jitter/in-band-bound/`, ≤ 0.0249 % RMS at the
   worst of the same 45 points, a headroom of 15.8× against the margin
   DR-032's own bound leaves; combined in quadrature the whole random half is
   0.2559 … 0.3388 % RMS, DR-032's own figure to three decimal places. Until
   2026-09-25 this item handed both to **#13**, which closed on 2026-09-08,
   so for seventeen days it named a closed issue as the owner of the only
   row this document could not then report a number for. It then named **#505**,
   which was the bookkeeping issue for that ownership gap and closed
   `completed` the same day DR-020 landed naming #505 itself as owner — a
   stale reference from the moment it merged. DR-023, numbered after DR-020
   because DR-020 merged first against the same row, re-pointed the
   measurement at #520, which DR-032's bound closes. A defect in the
   campaign's own lock gate, which reported FAIL at two demonstrably-locked
   corners, was tracked separately at issue #273 and never affected any
   jitter number reported here; **#273 is closed** — the gate is wrap-safe
   and those two points re-measure PASS in
   `sim/period-jitter/records/20260906-095050-3a8a6ef.md` (§5). The
   output-band axis is a
   campaign of its own, `sim/period-jitter-band-top` — the same
   measurement and the same reduction code at 200 MHz, its full 45-point
   grid declared, every point's operating point derived from the committed
   VCO record under
   [`spec/pll.md`'s band-selection rule](../../spec/pll.md#band-selection-rule)
   and re-checkable without a simulator. It ran to completion on
   2026-11-29 (§5): all 45 points, 0.0628–0.3825 % RMS, inside the 1.0 %
   line at every point. Deriving it did produce one result that needed no
   simulator and is reported in §5: at 200 MHz the band-selection rule does
   **not** select a single band code across the PVT grid (band 6 at 34 of
   45 points, band 7 at the other 11), where at 150 MHz one code covers all
   45.
3. **Closed-loop `lock-time` and `output-range` full-PVT grids exist but do
   not establish a closed PASS bound** (§5) — `lock-time` reaches a
   sustained PASS on a minority of tested corners within its own window,
   and `output-range` reaches PASS on none, at either drawn-band edge.
   Neither result has yet been root-caused to a specific mechanism the way
   `supply-sensitivity`'s findings have been (its record named #9/#10/#11 for
   each class of finding, all three of which later closed; DR-021 re-derived
   each finding against the ratified line and re-pointed it at an open owner —
   item 4 below); closing that gap is separate follow-on work, not covered by
   this proposal.
4. **`supply-sensitivity`'s three FAILing criteria now each have a named open
   owner, and two of the three are not the findings the record's headings say
   they are** (§5, and DR-021). The record routed each class of finding by name
   to #9 (`pfd_cp`, post-#24), #10 (`loop-dynamics`) and #11
   (`lock_detector`); all three of those issues closed, so for 24 days the
   findings were recorded with nobody holding them, and this item said instead
   that they "are already routed to their owning issues" — true when written,
   false by the time anyone read it. Re-read against the ratified spec lines
   rather than the deck's proxies for them, on arithmetic over the same
   committed grid:
   - the **frequency-vs-supply** FAIL contains **no frequency content at all**
     (0 of 45 corners missed either frequency check, with 3.4× and 4.4×
     headroom); it is the static-phase finding DR-012 already owns, narrowed
     by DR-025 — which discharged and closed **#511** without running either
     cell it named — and now read at two nodes, **#540** and **#399**, plus
     **#437**;
   - the **`VCTRL`-window** FAIL is graded against a control window DR-003
     Decision 5 superseded, and does not reproduce against the current one
     (0 of 45 points leave it, by 53 mV at the tightest) — and the budget the
     specification ratifies, never graded before, was **missed at 9 of 15
     cells** (worst 1.41 times) against its original 0.6 V figure. That figure priced
     half the excursion its row states; DR-037 (#525, operator ruling) makes the
     full range govern and re-derives the budget as 1.2 V, met at 15 of 15 and
     `proposed` pending two-key ratification;
   - the **step+ramp** FAIL is a hold ≈8 µs short of a measurably
     *slew-limited* recovery, not the under-damped loop the escalation's own
     exponential-assuming discriminant labelled it — **#405**, whose scope
     already names that classification as something its measured decay law must
     test.

   No recorded verdict or value changes, and `sim/` is append-only, so the
   record's own routing text stands as the history it is. What changed is what
   the findings are understood to be evidence of, and that nobody has to
   reconstruct it from the record again.
5. **The lock detector's T1′/T2′ window targets are now met, but only on a
   trimmed part, and T4/T5 are still uncharacterized below 25 MHz** (§5).
   This item previously read "does not meet its own T1/T2 targets"; #411
   closed that gap by adding a 4-bit test-set window trim and a normative
   [trim-code rule](../../spec/pll.md#lock-detector-window-trim-code-rule),
   re-characterized in situ across 205 points. Three residuals a reader
   should weigh: an **untrimmed part is outside this specification** (no
   single fixed code holds the [1, 2] ns band across PVT); the code table is
   schematic-level and mismatch-free, so trim-array DNL is unquantified;
   and the detector has only ever been run at `f_ref` = 25 MHz, so T4
   (deassert latency) and T5 (no chatter) are unverified at the 1 MHz bottom
   of the reference range, where the assert hold-off is of order one
   reference period. `spec/pll.md` keeps this row inside its ratification
   carve-out for those reasons.
6. **The 4-vs-2 bandgap-current-source mismatch (§2.2) has no resolution
   today.** No bias-generator sub-block exists in this repository; every
   closed-loop simulation to date drives the four bias nodes from ideal
   current sources.
7. **Top-level DRC/LVS closure and post-layout re-verification are still
   open** (§6). Block-level layout exists (per-sub-block state: the generated table in `layout/STATUS.md`) — and since issue #297 so does an assembled `pll_top` GDS,
   with one inherited DRC violation (the loop filter's `MIMTM.3`, #753), no
   top-level LVS run yet, and no extraction yet, so every §5 number remains
   schematic-level. Tracked at issues #149 (formal DRC/LVS reporting) and #18
   (post-layout re-verification). Earlier revisions named **#17** here, the
   floorplan issue, which closed on 2026-09-08 having delivered exactly the
   placement skeleton §6 describes.
8. **The drawn blocks are 1.50× over the *draft* 0.15 mm² area target, that
   target is measured to be unreachable, and the spec row has been amended to
   ≤ 0.30 mm² on that measurement — which holds on the 0.2254 mm² block-sum
   estimate only and is recorded unmet as assembled at 0.4078 mm² (DR-041)**
   (§5, §6; `spec/decision-records/DR-016-area-budget-amended-on-measured-floor.md`).
   **Read that as a spec change, not as a solved area problem.** The draft
   number was never derived from anything — DR-007's own review raised it as
   Amendment A3, "the one `budget` row in the table with no rationale behind
   the number at all, not even a disposition-only hand calc" — and the 78.6 %
   of it that A3 said had no estimate of any kind is now four committed,
   DRC-clean, LVS-matched block layouts measured off GDS by a reproducible
   command. The answer is that the aspiration was 1.82× off when DR-016 was
   written (1.50× since issues #458 and #473, below), and DR-016
   records that permanently rather than letting it live as an indefinite
   "still over" in a layout file. What makes it unreachable is measured, not
   projected: strike **all** Metal2 routing — every net free, no band anywhere
   — and the blocks' own drawn device bands plus the loop filter still sum to
   0.1702 mm² (**1.13×**), a bound no row fold escapes, because folding halves
   a block's width and doubles its device band. 57.2 % of what the draft row
   allowed is the loop filter (capacitance-set by DR-006; reducing it moves
   [Loop bandwidth](../../spec/pll.md#loop-bandwidth) and
   [Phase margin](../../spec/pll.md#phase-margin), both ratified *and*
   measured) plus `vco_block`'s guard-ring and 15 µm tap-pitch spacing, which
   the foundry deck requires. The amended row's margin — 8.9 % on the sum
   DR-016 was written on, 24.9 % on the sum as drawn today — is sized to one
   thing — the ×1.25 top-level overhead factor — and **not** to block growth;
   it holds for an overhead up to ×1.372 at DR-016's sum and ×1.664 at
   today's. **The first assembled `pll_top` (issue #297) has now measured
   that factor at ×2.217 — 0.4078 mm², 135.9 % of the row — so the row is
   exceeded as assembled** (`layout/evidence/pll-top-layout/PROOF.md`,
   PLL-FLOORPLAN.md §5.16). **DR-041 (#758) holds the row at ≤ 0.30 mm²,
   records the assembled 0.4078 mm² as unmet, and authorizes a bounded
   compaction feasibility study (#792); an upward amendment would need a
   separate decision record**; with the 1317.66 µm divider chain over a
   184.6 µm block row, no rectangular arrangement of today's blocks fits
   under 0.2986 mm² even before spacing and routing. A lower
   row is still the goal, but **what earns one has changed**. DR-016 made
   each material lever landing grounds for a successor record amending the row
   back down; that trigger fired three times in two days, and DR-017 (issue
   #476, `spec/decision-records/DR-017-area-row-held-at-0.30-on-the-refreshed-measured-floor.md`)
   answered all three with a **hold** and replaced it. The row now comes down
   when the uncertainty its margin is sized to shrinks — an assembled
   `pll_top` GDS measures the top-level overhead, or the loop filter is drawn
   and its 20.5 % of the block sum stops being a calculation (both have now
   happened, and the measurement went the other way: above) — and a
   further block-level lever, such as the still-unnamed one against
   `lock_detector`'s 65.5 % whitespace, earns a refresh of the spec's measured
   table rather than a new row (PLL-FLOORPLAN.md §5.15). Earlier revisions of
   this item said the three landings below were grounds the row "has not yet
   followed"; under the specification as it now stands, the row not following
   them is the decision, not a lapse. #469, the first, is spent at 259 µm²
   (0.1 % of the sum; 0.2733 → 0.2730 mm², PLL-FLOORPLAN.md §5.12);
   #473, the third, is the *placement* half of that same band — the glue
   inverters interleaved with the switch groups they drive, 13 → 10 tracks,
   776 µm² (0.4 %, 0.2264 → 0.2254 mm², PLL-FLOORPLAN.md §5.14). #458, the
   second, does move the total
   materially: it made both of `divider_chain`'s Metal2 track assignments
   obstacle-aware, so its tracks sit in the plane over its own device rows
   rather than in a band above them — 0.0926 → **0.0553 mm²** for that block,
   74.4 % of its own sized ceiling, DRC-clean on both decks and still
   LVS-matched
   (`layout/evidence/divider-chain-layout/PROOF-over-device-rows.md`,
   PLL-FLOORPLAN.md §5.13). The figures, and the sequence of passes that
   produced them: **0.1803 mm² summed, 0.2254 mm²** with the floorplan's ×1.25
   top-level overhead, before any top-level routing is counted (0.2186 /
   0.2733 mm² when DR-016 was written, the difference being those three
   levers).
   The divider-chain packing lever is already
   spent: issue #454 packed the `div23_cell` macro's own Metal2 track band
   (31 nets onto 11 tracks, the provable minimum), taking that block
   0.1321 → 0.0926 mm² and the total 2.03× → 1.70× on its own, DRC- and
   LVS-clean at the new geometry
   (`layout/evidence/divider-chain-layout/PROOF-macro-track-packing.md`).
   `lock_detector` then grew ~4.1× (0.0075 → 0.0306 mm²) for its own first
   LVS match (issue #449), moving the total on to 1.89× — the first growth
   this record has stated since it began tracking a shrinking overrun at
   #341/#344/#454, and not a placement regression: it is 72 devices the
   block's own ratified schematic always specified, finally drawn. Shared-
   diffusion device stacking — which this proposal previously named as the
   cause — remains worth only **0.10 %** of the (now larger) gap, falsified
   rather than deferred, because the divider chain's drawn diffusion is
   ~1 % of its own bounding box. The `pfd_cp` fold (#455) is now spent too:
   `pfd` moved inside `cp`'s own 99.0 %-empty band above `cp_dumpbuf` and the
   Metal2 trunk band above both was re-pitched and re-based, taking that block
   0.0353 → 0.0265 mm² (−24.4 %), DRC-clean on both decks and still
   LVS-matched
   (`layout/evidence/pfd-cp-layout/PROOF-455-fold.md`). That outcome is
   **42 % of the 0.0149 mm² ceiling §5.5 sized it at**, and the shortfall is
   in the ceiling rather than the execution: the ceiling's 57-track census is
   flat over five levels of composition, of which only 4 tracks belong to
   `pfd_cp` itself, and the fold raises the block's own device-band floor
   above the packed-track floor it was measured against. That block's own
   residual routing lever (#469) is spent too, and reports the same shape of
   finding a third time: packing `cp_output_stage`'s glue bus took it to its
   interval graph's clique number — provably minimal — and that number is 13,
   not the 9 a census of the buses alone gives, because the level above
   extends six of the fourteen nets across the block's whole width. 0.0265 →
   **0.0262 mm²**, 20 % of what the lever was sized at
   (`layout/evidence/pfd-cp-layout/PROOF-469-glue-bus-packing.md`). That band
   had a second, *placement* half, and it is spent too: #473 interleaved the
   four glue inverters with the switch groups whose gates they drive, taking
   the same band 13 → 10 tracks and the block 0.0264 → **0.0256 mm²**. A
   clique number is a floor for one track assignment; in a placed-and-routed layout, where the
   intervals end is a placement decision, and 25,920 candidate row orders were
   costed against `pack_tracks()` before anything moved
   (`layout/evidence/pfd-cp-layout/PROOF-473-glue-inverter-interleave.md`).
   There is now no unexecuted routing-track *or* placement lever left in
   `pfd_cp`. A fourth lever,
   sized against `lock_detector`'s own 65.5 % whitespace, is still not
   named. (Earlier revisions of this item projected a post-lever floor of
   1.64×, then 1.54×; both carried `divider_chain`'s pre-#454 ceiling, and
   re-derived from the current audit the figure is **1.20×** — better than the
   record had been carrying, and still over. PLL-FLOORPLAN.md §5.11. #458 has
   since taken that block to 0.0553 mm², 74.4 % of the way from as-drawn to
   its own ceiling, and §5.13 records that the `max(packed-track floor, device
   band)` rule that ceiling uses no longer bounds a block which routes over
   its own device rows — for `divider_chain` the honest floor is now its
   device band alone, 0.0347 mm².)
   The decision record this history was waiting on is DR-016, written on the
   measured post-lever total once both sized levers (#454, #455) had landed
   DRC/LVS-clean — not on the bound.
9. **`spec/pll.md` is ratified with amendments, but two rows remain
   carved out and unratified** — [Lock time](../../spec/pll.md#lock-time)
   (row 9) and [Lock detector](../../spec/pll.md#lock-detector) (row 16),
   per DR-007 Amendment A1. Verdicts on those two rows in §5 are stated
   against the draft targets and say so; every other row's verdict is
   against a ratified target.
10. **The reference input's open-loop waveform sweep reports `Overall: ERROR`
    (DR-045); the numeric reference-jitter limit is still unowned, and the
    closed-loop jitter and spur figures assume an ideal reference** (§5). Other
    campaigns exercise the 1–25 MHz frequency range as an operating condition.
    The 25 MHz open-loop `reference-input-contract` sweep exercised levels at
    0.2·VDD and 0.8·VDD over the 2.97/3.30/3.63 V supplies, 5 ns edges
    (10–90 %), 30 % and 70 % duty (mid-rail), and the simultaneous limits.
    The 5 ns edge shifts open-loop `UP` timing by less than 1 ns at all 45 corners.
    All 90 duty comparisons give equal printed delays. The 5 ps grading floor
    exceeds every 1 % limit, so the unfloored criterion remains open.
    Levels passed at the 44 measured corners and remain unmeasured at
    `fs_125c_3.30v`. The combined-limit delay guard and three detector-gain
    checks missed their bounds. #680 remains open for the unmet 288-point
    measurement criterion. Closed-loop lock and phase under the legal
    drives remain owed by #499. A system integrating this block must budget its own reference
    phase noise against the loop's 20·log₁₀(N) multiplication (12 dB at
    N = 4, 36 dB at N = 64); this proposal does not do that for it.
    `spec/pll.md` named issue #12 as this row's owed verification, but #12
    is closed and is about closed-loop lock acquisition, so the work was
    newly filed as **#499**; **DR-019** has since re-pointed the
    specification's own row at it, and recorded the reference-jitter half as
    **unowned** rather than re-pointing it at #13, which is itself closed. The campaign that
    would discharge the three electrical lines now exists as a committed,
    self-checking manifest and deck — `sim/reference-input-contract` — and
    carried no measured point until 2026-12-21, which left this gap unchanged
    in substance and changed only in ownership. **The original blocker was
    measured in DR-035**: the batch job image's simulator.
    Of the 118 declared points that executed on the fleet, all 12 convergence failures
    were the `wedge` variant — the full-rail 6.25 ns ramp that *is* the
    5 ns edge-rate budget's binding point — on the image's ngspice-42, where
    the pinned ngspice-46 converges on the same points 6 of 6. The grid is
    therefore unobtainable on that ngspice-42 image, and the prerequisite
    was to realign the image to the pin (**#680**) — since delivered and probe-verified (DR-039). **All 288 points were then executed on 2026-12-21, with 286 completed** on the executor's ngspice-47 (record `sim/reference-input-contract/records/20261221-053627-de47ed5.md`): 44 of 45 corners pass the shift reduction, seven of those fail the `d_ref ≥ 0` guard, and one corner is incomplete (5 ps floor); -0.5198 to 0.4569 ns worst-case sampled-instant shift against the 1 ns bound (reference shift alone, not a Lock-criterion verdict) over the 44 fully measured corners; 2 `fs` points unmeasured at `fs_125c_3.30v` (the `UP` latch starts high, leaving no third rise for the `rise=3` measure; local diagnostic with `UP`/`DN` pinned, DR-045; owned by #499); `d_ref` negative at 7 `fs` points (detector acting before the reference's mid-rail crossing, `d_ref ≥ 0` guard missed); zero-offset charge secant (ΔQ/400 ps, not a locked-loop gain), against its ideal-reference value, 0.5724 … 0.6658× at the 3 failing pairs and 1.0280 … 1.1650× at the 3 passing ones at a legal reference — 3 of 6 secant checks FAIL. The shift bound is at nominal skew only (`sw_stat_mismatch = 0`, no mismatch allowance), and the charge resolution behind the secant (`kd`) ratios is not established, so neither the failing nor the passing secant checks are an established gain result (DR-045 Decision 2). The ideal-reference premise is re-argued for a deck that varies the reference and now holds a record — it reports no jitter or spur number, so the premise survives for sampling-instant displacement only; the detector-gain exposure is not established either way (DR-045 Decision 2). What remains open is the *numeric reference-jitter limit*, which needs the closed-loop reference-noise methodology named above and is still unowned.
11. **The lock-detector window trim-code rule is normative and, on this die,
    executable only in simulation** (§4 step 4; **DR-022**, closing #501).
    `spec/pll.md`'s rule is not optional — "a part left untrimmed is outside
    this specification" — yet its measurand is `t_win`, the `ERR → ERRD` delay
    of an internal cell, and neither node is a pad in §2.2's list. This item
    used to read "no *stated* route"; DR-022 replaces the absence of a
    statement with a measurement, and the measurement is negative:

    - **How accurate a substitute would have to be, derived** from the trim
      campaign's own margins: never more than 2 codes low or 3 high to hold
      the ratified [1, 2] ns band, and — the binding tier — **zero** code
      error to preserve DR-013 Decision 4's ≤ 1.65 × spread, because the
      rule's own rounding has already spent all but 2.48 % of that allowance.
    - **What the pads deliver, measured** over the full 13-bundle, 117-point
      grid (`sim/lock-window-proxy/records/20260925-050022-6d57802.md`): the free-running
      ring frequency at `CLK` is *worse than not trimming at all*, and the
      best candidate — the `CLK`→`DIVOUT` pad-to-pad skew — holds the band but
      misses the spread target at 1.670 × with a worst code error of +2.

    So the honest statement is that a part from this die is **characterized at
    a recorded trim code**, not trimmed to rule, and §5's Lock detector row's
    T1′/T2′ verdict is conditional on a trim no procedure available at these
    pads can perform. DR-022 named two routes that could still close it and
    authorized neither; **one of them has since been measured and does not
    work.** DR-029 (#527, closed) characterized the symmetric `REF`
    phase-step bisection read at `LOCK` — the route needing no design change
    — and found that the threshold in Δ is not the flag window: **+55.5 %**
    at the rule's own reference condition, **−12.6 codes** of selection error
    on a 16-code trim, failing both of DR-022's accuracy tiers by a margin no
    finer ladder reaches. The obstacle is structural rather than one of
    resolution: the flag's measurand is a *sustained* phase error, and a loop
    driven only at `REF` can be given nothing but transients. **The successor
    is DR-022's second route** — exposing `ERR`/`ERRD` through matched
    observation buffers onto two of the 9 free digital-test-output slots —
    which is a design change needing its own decision record, and which
    nothing in this repository presently owns. The precondition both routes
    shared is discharged: **DR-026** connects `LDT3` at `pll_top` (**#515**),
    so all 16 codes, including the rule's own code 11, are reachable on the
    assembled part.

None of the above items block *submitting* this proposal — consistent with
this program's stated goal for Chipalooza proposals, the aim is to state the
design honestly at its current maturity with every claim traceable to a
dated `sim/` record, not to have already closed every open item by the
submission date.

---

## 8. Licensing and EDA flow

- **License**: this entire repository — spec, decision records, schematics,
  testbenches, and every evidence record cited above — is licensed
  [Apache-2.0](../../LICENSE), satisfying the Challenge's requirement for a
  standard open license with all modifiable sources public.
- **Flow**: fully open-source. Schematic capture and netlisting via
  [xschem](https://xschem.sourceforge.io/); simulation via
  [ngspice](https://ngspice.sourceforge.io/); layout, DRC, and LVS via
  [KLayout](https://www.klayout.de/) driven by
  [klayout-tools](https://github.com/2AMLogic/klayout-tools) (`klt`) — a flow
  whose fault-detection was first validated on the inverter test cell
  referenced in §6 (it catches a deliberately injected DRC violation and LVS
  mismatch) and which has since been run in earnest against the PLL
  sub-blocks, with the PDK's own foundry signoff-deck and `run_lvs.py` output
  committed beside each GDS (§6; verdicts in the generated table in `layout/STATUS.md`). What remains open at the top level is DRC/LVS
  closure and extraction: the assembled `pll_top` GDS is committed with one
  inherited DRC violation and has had no top-level LVS run (§6). The gf180mcu PDK (`gf180mcuD`
  variant) is resolved via the standard `PDK_ROOT`/`PDK` environment convention
  this repository uses throughout. Every cited `sim/` record's own
  Environment-provenance field states the exact pinned toolchain versions
  that produced it, so any reviewer can re-run the cited evidence from a
  clean checkout (`sim/run_corners.py`, documented in `sim/README.md`).
- **Two tool pins, two engines, and what each one actually guarantees.** The
  layout evidence behind §6 comes out of two different programs, pinned in
  two different files. An earlier revision of this bullet named one pin for
  both, which was wrong in the direction that flatters the evidence, so both
  are stated here separately. `klt` (klayout-tools), which produces the
  committed `klt erc` reports, is pinned by `.github/workflows/ci.yml`, and
  every committed report's own `provenance.klt_version` must equal that pin
  exactly. The **KLayout application binary** that runs the foundry DRC and
  LVS decks — the engine behind every verdict in §6's table, and a different
  program from `klt` — is pinned by
  `KNOWN_GOOD_KLAYOUT_VERSION` in `layout/harness/env.py` (the version is
  echoed in the generated table in `layout/STATUS.md`). That pin is not
  housekeeping: a newer build has been observed reporting a **false** LVS
  mismatch on an unchanged, LVS-clean layout, while DRC on the same binary
  was unaffected (issue #360), so a verdict is only evidence about the engine
  that produced it.
- **What the KLayout pin guarantees is narrower than "every log is on it",
  and is stated here as narrowly as it holds.** Every top cell for which some
  committed deck log states a verdict — the four blocks §6's table scores and
  the sub-cells under them alike — has at least one committed log carrying
  that verdict on the pinned KLayout. Three cells are exempt by name, each
  supporting material rather than a block verdict or the warrant under one:
  the two `cp_leg_*` leaf-cell generator proofs and `inv_tb`, the DRC/LVS
  harness's own bring-up cell (with its two deliberate fault negative
  controls). Individual logs may still be off the pin — those three cells'
  runs, one deliberate cross-version re-check, and the superseded VCO runs
  that have since been re-derived on the pin. Off-pin runs are disclosed
  rather than deleted — `sim/`-style
  append-only evidence keeps a superseded run in the tree beside the on-pin
  one that re-derived it — and every one of them is named, with its reason,
  on every run of `layout/lib/check-layout-status-claims.sh`, which also
  fails the build on a new undisclosed one. The same check grades the two
  sentences above against `layout/harness/env.py`, so a pin bump cannot leave
  this paragraph behind. It once did: the claim that the committed DRC/LVS
  evidence had all been captured on the pin stood in `layout/README.md`, and
  in the harness's own runtime warning, for about five weeks before the
  census that checks it existed (issue #127).
