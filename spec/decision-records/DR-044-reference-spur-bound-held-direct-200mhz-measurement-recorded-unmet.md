# DR-044: The Reference spur row is held at ≤ −55 dBc; the direct 45-point 200 MHz measurement (11 of 45 points miss, worst −49.69 dBc) supersedes the 150 MHz scaled projection, which is recorded as an unreliable predictor

- **Status**: proposed — ratified only by operator approval of the PR that
  carries it (the two-key ceremony in `spec/README.md`).
- **Date**: 2026-11-19; revised 2026-11-30 after the direct 200 MHz
  measurement (record `20261122-174251-f9f5a7c`, committed 2026-11-22) and
  the closure of #533 (2026-11-23) superseded the projection this record
  was first written around.
- **Decided by**: the disposition this record drafts (hold the bound, record
  the miss, run a control probe first and then state a cause) was selected in
  an attended session on #1061 on 2026-11-18; that selection was not an
  operator ruling. This record was drafted by a Builder agent, issue #1061.
  Ratification stays with the operator's approval of the PR that carries it.
- **Evidence consumed**:
  `sim/reference-spur/records/20261118-212630-1649033.md` (batch, ngspice-47,
  open_pdks `f6eeac7`, minted by merged PR #1062, `Supersedes:
  20260816-132150-5f405e7`);
  `sim/reference-spur/records/20260816-132150-5f405e7.md` (local, ngspice-46,
  open_pdks `c6d73a3`, dirty tree); and the same-deck, same-PDK overlap at
  `typical_27c_3.30v_vs1p795` in
  [`sim/REPIN-DELTAS-f6eeac7-closed-loop.md`](../../sim/REPIN-DELTAS-f6eeac7-closed-loop.md)
  § "Overlap point" (local ngspice-46 control, `--no-write`, not minted);
  and, added at the 2026-11-30 revision,
  `sim/reference-spur-band-top/records/20261122-174251-f9f5a7c.md` (batch,
  ngspice-47, open_pdks `f6eeac7`, 45 of 45 points at the binding 200 MHz).

## Context

### Superseding measurement (added 2026-11-30)

This record was first drafted when the only 200 MHz figures were the 150 MHz
spur scaled by +2.50 dB. The mandated 45-point campaign has since run
directly at 200 MHz (`sim/reference-spur-band-top`, #533, closed 2026-11-23):
**34 of 45 points clear −55 dBc and 11 miss it; the worst is −49.69 dBc** at
`sf`/−40 °C/3.30 V. The row's limit is therefore not met on direct
measurement, which supersedes every projected figure below. At the five
corners the campaign shares with the 150 MHz subset (every corner of that
deck has a counterpart at the same process/temperature/supply point), the
projection and the measurement disagree:

| corner | projected (batch, +2.50 dB) | measured at 200 MHz | projection error |
|---|---:|---:|---:|
| `typical` / 27 °C / 3.30 V | −53.45 | −54.9998 (FAIL, 0.0002 dB over the line; see below) | −1.55 dB (pessimistic) |
| `sf` / −40 °C / 2.97 V | −65.69 | −64.77 (PASS) | +0.92 dB (optimistic) |
| `ff` / −40 °C / 3.63 V | −58.42 | −53.51 (FAIL) | **+4.91 dB (optimistic)** |
| `fs` / 125 °C / 3.63 V | −61.43 | −58.47 (PASS) | +2.96 dB (optimistic) |
| `ss` / 125 °C / 2.97 V | −67.91 | −64.33 (PASS) | +3.57 dB (optimistic) |

The projection is therefore **not a reliable predictor at these corners**:
the error is of either sign but not symmetric: the projection is
optimistic at four of the five shared corners (+0.92, +2.96, +3.57 and
+4.91 dB) and pessimistic at one (−1.55 dB), so it flatters the measurement
more often than not, by up to several times the 1.55 dB miss the projection
reported. This comparison does not isolate the constant
time-interval-error premise, and this record does not claim to have falsified
it. Two variables moved besides frequency: at the shared `ff` corner the
150 MHz deck ran `ff_-40c_3.63v_vs2p430` and the 200 MHz campaign ran
`ff_-40c_3.63v_b7vs1p886`, so the control point moved 2.430 → 1.886 V and a
band selector was introduced, and spur amplitude carries a VCO-gain
dependence this record does not quantify, although the ratified VCO
characterization predicts one: `Kvco/f_out` spans 0.31 … 0.84 per volt across
bands and corners (`spec/pll.md:2003`, a 2.7× or 8.7 dB envelope), and the
200 MHz campaign runs bands 6 and 7 at control points of 1.525 … 2.679 V
where the 150 MHz deck used a single static code. At 200 MHz the band-selection rule
selects band 6 at 34 of the 45 points and band 7 at the other 11, so the loop
is not on the same VCO band as the 150 MHz deck at some corners; this record
notes that coincidence and does not decompose the error (that decomposition
is not attempted here). The +4.91 dB error at the `ff` corner is also not
large against that point's own within-run spread: its row reads `spur_dbc`
−53.513 against `spur_dbc_first` −57.5895, a 4.08 dB first-vs-last window
spread.

The nominal-corner miss is at the resolution limit of the measurement. Its
`spur_dbc` of −54.9998 dBc misses the line by 0.0002 dB, while the same row
(`typical_27c_3.30v_b6vs2p417`) reads −63.128 dBc in the first window (an
**8.13 dB** first-vs-last spread, a PASS by 8.13 dB), −56.4599 dBc on the fit
and −55.6113 dBc on `spur_tie_dbc`: three of the four reduction paths pass.
`spur_fit_r2` there is 0.0712808, which the campaign's own methodology reads
as "the windows are not described by the linear model". That FAIL therefore
rests on which window is scored. This does not touch the count or the worst
case: at `sf_-40c_3.30v_b7vs1p525` all four paths fail (−49.6926 last window,
−47.4152 first, −51.911 fit, −46.4891 `spur_tie_dbc`), which is why that miss
is solid. Consequences: the projected −53.45 dBc figure and the
predecessor's projected −54.88 / −54.51 dBc cold-corner figures are no longer
the status of the row; the measured values above are. The measured misses
are read off an ngspice-47 record, with every caveat in the sections
below (DR-028 quarantine; DR-040's unquantified ~8 dB version-and-PDK shift,
which the spec records as not decomposed for this deck, #549). DR-040 makes
quantifying that shift a precondition for any −55 dBc **verdict** read off an
ngspice-47 record, and a FAIL is a verdict; the misses are therefore recorded
as **provisional pending that quantification**, and the bound is held. The disposition of the 11 misses — a design change, or a
separately ratified decision — is not made here (Decision 5).

The remainder of this Context is the original 150 MHz analysis, kept because
the backend-difference findings (Decision 3) concern the 150 MHz runs and
remain accurate for them.

The f6eeac7 re-qualification of `sim/reference-spur` (#828, PR #1062) moved
the `spur_dbc_200m` verdicts. The column is the measured 150 MHz spur scaled
**+2.50 dB** (`20·log10(200/150)`, arithmetic on the narrowband-FM relation,
not a measurement; it assumes the time-interval error is the same at 200 MHz
as at 150 MHz, an assumption no simulation here tests) to the ratified band's 200 MHz binding point, against the
unchanged −55 dBc bound:

| corner | predecessor (old) | re-run (new) | verdict |
|---|---:|---:|---|
| `typical_27c_3.30v_vs1p795` | −55.87 | **−53.45** | **PASS → FAIL** |
| `ff_-40c_3.63v_vs2p430` | −54.88 | −58.42 | FAIL → PASS |
| `sf_-40c_2.97v_vs1p677` | −54.51 | −65.69 | FAIL → PASS |

At the measured 150 MHz **all five corners pass on the batch run** (worst
−55.95 dBc, `typical`, 0.95 dB of margin; the predecessor's own worst was
−57.01). The worst
scaled point moves −54.51 → −53.45, i.e. 1.06 dB worse, and from a cold corner
to the nominal one; the nominal corner is **1.55 dB over** the bound (the
+2.50 dB scaling less the 0.95 dB measured margin). At the time of drafting
direct measurement at 200 MHz was not this record's to make: no single static
band code holds 200 MHz across the grid, which is why the binding-point
campaign `reference-spur-band-top` (#533) exists. It has since run; see
"Superseding measurement" above.

The two records differ in more than the PDK (predecessor: macOS/arm64,
ngspice-46, dirty tree; re-run: Linux, ngspice-47 on the batch fleet image,
clean tree), so the disposition selected on #1061 on 2026-11-18 ordered a
control probe before anything was recorded. That probe re-ran the `typical` corner on the
**local ngspice-46 pin under the same `f6eeac7` PDK and the same deck**:
−62.01 dBc measured, −59.51 dBc scaled, **PASS**. Alongside the two records it
decomposes the nominal corner's movement:

| `typical_27c_3.30v_vs1p795` | measured at 150 MHz | scaled to 200 MHz |
|---|---:|---:|
| predecessor, ngspice-46, `c6d73a3` | −58.36 | −55.87 (pass) |
| local control, ngspice-46, `f6eeac7` | −62.01 | −59.51 (pass) |
| batch record, ngspice-47, `f6eeac7` | −55.95 | −53.45 (fail) |

On an identical deck and PDK the two configurations differ by **6.06 dB**
(−62.01 local vs −55.95 batch), while the PDK at fixed ngspice-46 moved the
number 3.65 dB in the opposite direction (−58.36 → −62.01). That comparison
switches more than the simulator: it goes from the **local backend** (the
ngspice-46 pin, `--backend local`) to the **batch backend** (the
fleet image's ngspice-47). The nominal corner's PASS → FAIL flip is therefore
recorded as a **simulator-associated difference at that corner** — associated
with that local-to-batch switch, not attributed to the simulator alone — and
not a PDK effect and not a design change. Nothing here licenses attribution at
the other four corners: the overlap covers one corner and no other.

That 6.06 dB is not uniform across the columns the record reports. From the
same overlap table and the batch record's `spur_by_corner`:

| `typical_27c_3.30v_vs1p795` | local ngspice-46, `f6eeac7` | batch ngspice-47, `f6eeac7` | gap |
|---|---:|---:|---:|
| `spur_dbc` (last window; the scored column) | −62.01 | −55.95 | **6.06 dB** |
| `spur_dbc_zero_drift_fit` | −57.65 | −56.26 | **1.39 dB** |
| `spur_tie_dbc` | −58.12 | −53.94 | 4.18 dB |
| `tie_pk_ps` | 2.634 | 4.264 | — |

The gap is concentrated in the last-window measurement. On the batch run at
this corner that window is poorly settled: `fit_r2` is 0.122 (the record's own
methodology reads a low `fit_r2` as "the windows are not described by the
linear model"), and the first window reads −52.14 dBc against −55.95 dBc in
the last, a **3.81 dB within-run spread** — larger than the 1.55 dB miss this
record disposes of. A reader should therefore take the 6.06 dB as a difference
in the scored last-window metric, with an unquantified part of it riding on
settling, and not as a difference in a settled value.

Two further limits on the attribution:

- **The solver is not controlled.** The batch record names `Active solver:
  SPARSE 1.3`. The local control ran with `--no-write`, minted no record and
  so carries no active-solver line; its solver is not recorded, and solver is
  an unexcluded variable alongside simulator version and execution backend.
  [DR-040](DR-040-simulator-init-file-is-repository-staged-per-job-on-both-backends.md)
  measured 204 of 414 initial-solution node values differing between SPARSE
  1.3 and KLU on this deck.
- **DR-040 Decision 6 cuts toward the simulator build, narrowly.** It records
  that the local and batch backends agree exactly (ff, −40 °C, 3.63 V) when
  both run the same `ngspice-47p1` build. That is the closest in-repo evidence
  separating a simulator-build effect from a local-to-batch backend effect,
  and it points at the build rather than the backend as what moves numbers.
  It is one point on a different corner and a different build pair from the
  control here (ngspice-46), and DR-040 states it is not a general
  equivalence result — so it supports, and does not establish, reading the
  typical-corner difference as a simulator-build effect, which is why this
  record stays at "associated with the two configurations tested".
- **DR-040 also records an ~8 dB version-and-PDK shift that is not
  quantified, and a precondition attached to it.** At the pilot's point (ff,
  −40 °C, 3.63 V, same deck, same DC state) `spur_dbc` reads −61.7103 dBc on
  ngspice-46 against open_pdks `c6d73a35…` and −53.513 dBc on ngspice-47p1
  against `f6eeac7d…`. **Two** variables moved — simulator version and PDK
  revision — so nothing attributes the ~8 dB to either. DR-040 states that
  quantifying it with a controlled pair "is owed before any −55 dBc verdict is
  read off an ngspice-47 record", and
  `sim/BATCH-LOCAL-EQUIVALENCE-PILOT-2026-11-14.md` lists it as *Owed next*
  item 1. **That quantification has not been done and this record does not
  discharge it.** The shift is about five times the 1.55 dB this record
  disposes of and runs the same way (the ngspice-47 / `f6eeac7…` configuration
  reads the less favourable number), so it is the largest unquantified spread
  bearing on the −53.45 dBc figure. It is also a different point and a
  different version pair from the typical-corner comparison above, so it
  neither explains nor bounds that 6.06 dB gap. How this record stands given
  it: DR-040's precondition covers a **verdict**, and a FAIL is one, so this
  record does not treat the 34/11 result as settled. The direction of the
  unquantified shift is the adverse one for the misses' size: the
  ngspice-47 / `f6eeac7…` configuration reads the less favourable number, so
  were the shift removed the true spurs would sit lower, not higher. Every
  one of the 11 misses is between 0.0002 dB and 5.31 dB over the line, all
  smaller than the ~8 dB shift, so the shift is large enough to turn any of
  them into a pass; it does not defeat the *bound*, which this record holds
  regardless, but it does mean the misses may be overstated. They are
  recorded as a **provisional FAIL** scoped to the ngspice-47 / `f6eeac7…`
  run: this record moves no row, relaxes no bound, designates neither 150 MHz
  record as live evidence, and does not license reading the misses as the
  operator's grounds to accept, amend or design around the limit until the
  controlled pair is run. Were the shift to be quantified, the miss recorded
  here would be the one in doubt, which is a further reason Decision 1 holds
  the bound.

## Decision

1. **The Reference spur row stays at ≤ −55 dBc.** The limit, its margin and
   its budget for unmeasured mechanisms (layout parasitics, rail coupling, the
   statistical half) are unchanged. This record relaxes nothing.
2. **The direct 200 MHz measurement is the row's status; the projections are
   historical.** The 45-point record `20261122-174251-f9f5a7c` (34 pass, 11
   miss, worst −49.69 dBc) is the binding-point result and is recorded as a
   **provisional FAIL against the held bound**, provisional pending the
   quantification DR-040 owes before any −55 dBc verdict is read off an
   ngspice-47 record (Context); the +2.50 dB projection is recorded as not a
   reliable predictor at these corners (errors of −1.55, +0.92, +2.96, +3.57 and +4.91 dB at the five shared
   corners: optimistic at four, pessimistic at one). The per-run scoping that follows describes the 150 MHz records
   as they stood. Each record's verdicts are scoped to its own run. On the batch run
   (ngspice-47, `f6eeac7`) the nominal corner's 200 MHz projection is recorded
   as a **projected miss**: −53.45 dBc (−55.95 dBc measured at 150 MHz,
   +2.50 dB scaled), 1.55 dB over the bound, while its two cold corners pass
   (−58.42, −65.69). On the predecessor run (ngspice-46, `c6d73a3`) the two
   cold-corner projections fail (−54.88, −54.51). One record's passes do not
   discharge the other's misses: whether a batch-executed record may supersede
   a locally-executed one is DR-028 Decision 3(a)'s question, expressly left
   open in Decision 4 below and outside #1061. Direct verification at 200 MHz
   was done by #533 (above) and supersedes both runs' projections. The three verdict flips this record reports are exactly the three the
   delta tool reports for the record pair.
3. **The attribution is recorded with its reach**: at
   `typical_27c_3.30v_vs1p795` and no other corner, the flip is recorded as a
   **simulator-associated difference** between the two configurations actually
   tested — the local backend (ngspice-46 pin, `--backend local`) reads
   −59.51 dBc scaled and passes; the batch backend (ngspice-47 fleet image)
   reads −53.45 dBc scaled and fails. Both backends are named wherever this
   record states the cause, so each number can be read against the
   configuration that produced it. The reach is further limited as set out in
   Context: the gap is 6.06 dB on the last-window `spur_dbc` and 1.39 dB on
   the zero-drift fit, the batch point's last window is poorly settled
   (`fit_r2` 0.122, 3.81 dB within-run spread), and the control's solver is
   unrecorded, and the unquantified ~8 dB version-and-PDK shift DR-040 owes
   (Context) bounds nothing here.
4. **DR-028's cross-version comparison caveat is retained.** The overlap point
   is one corner, not an equivalence proof: it shows the batch ngspice-47
   number is not interchangeable with an ngspice-46 one for this campaign —
   the reason DR-028 Decision 3 quarantines cross-version composition, a
   quarantine DR-039 relaxed only for one other deck's `d_ref`. Whether that
   quarantine licenses the re-run's `Supersedes:` line, and any
   campaign-wide simulator-equivalence ruling, are **not decided here** (out
   of scope on #1061).
5. **No bound amendment is pre-authorized.** Any amendment of the −55 dBc
   bound — relaxing it, or accepting the miss as permanent — needs a separate
   record with an explicit operator-chosen value, the requirement DR-041
   Decision 4 attaches to an upward amendment. This requirement covers
   amendments of the bound only: a design change aimed at meeting the existing
   −55 dBc limit is a circuit change, outside this decision (#1061 scoped
   circuit changes out) and owed only its own evidence.
6. **No spec row moves, no evidence changes, no simulation is run.** This
   record adds itself only; `sim/` is untouched.

## Alternatives considered

- **Relax the bound to cover −53.45 dBc** — rejected. The ratified spec is not
  relaxed to make a projection pass (CLAUDE.md; #1061's 2026-11-18 decision
  entry says so explicitly — "The -55 dBc bound is not relaxed"), and the
  bound's unmeasured-mechanism budget has not shrunk.
- **Read the row against the ngspice-46 control numbers instead (−59.51 dBc,
  pass)** — rejected. That cherry-picks the subset that passes. The quarantine
  in DR-028 Decision 3 governs what may be *compared across versions* and, by
  Decision 3(a), which record may supersede which — a question this record
  does not answer, so neither record is designated the live evidence here.
  Both records stand with their own verdicts: the batch run projects the
  nominal corner as a miss; the predecessor's cold projections fail on its
  run.
- **Hold this record until #533 measures 200 MHz directly** — rejected on
  DR-041's reasoning when drafted, and now moot: #533 has run and this
  revision carries its result. This record changes no number #533 measured.
- **Attribute the whole campaign's movement to the simulator** — rejected.
  The overlap covers one corner; DR-028's own floor analysis (several percent
  same-version, cross-host spread on neighbouring quantities) is exactly why
  one point does not license a campaign-wide claim.

## Consequences

- The row's binding-point status is the **direct measurement**: a
  provisional miss at 11 of 45 points, worst −49.69 dBc (`sf`/−40 °C/3.30 V), on the batch backend
  (ngspice-47, `f6eeac7`). The earlier projected statuses (−53.45 dBc at the
  nominal corner on the batch run; −54.88 / −54.51 dBc at the predecessor's
  cold corners) are superseded and kept only as history; which 150 MHz
  record's verdicts carry forward is the supersession question DR-028
  Decision 3(a) owns and this record leaves open.
- `spec/pll.md` row 7 on `main` already states the direct measurement; this
  record adds no spec edit and changes no row.
- DR-040's owed quantification of the ~8 dB ngspice-46 → ngspice-47p1 and
  `c6d73a35…` → `f6eeac7d…` shift remains undone (Context). Until it is done,
  no −55 dBc verdict, pass or fail, may be treated as settled on the strength
  of an ngspice-47 record, this one included; the 11 misses stay provisional.
- #533 has delivered the direct 200 MHz verification; the open item is the
  disposition of its 11 misses (design change, or a ratified spec decision),
  which needs its own record.
- No public comparison establishes the 200 MHz result (worst −49.69 dBc;
  nominal corner −54.9998 dBc) as competitive. This record does not
  pre-authorize accepting the misses; whether to accept them is for the
  operator (Decision 5).
- The simulator-associated split this record records (batch ngspice-47 fleet
  image vs the local ngspice-46 pin) is a fact #828's remaining
  re-qualifications will keep meeting; each campaign's numbers stay
  quarantined from cross-version composition until an equivalence ruling
  exists.
