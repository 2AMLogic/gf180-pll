# Re-pin deltas: closed-loop campaigns under open_pdks `f6eeac7`

`sim/` evidence is append-only, so re-qualifying a frozen reference record
after a PDK pin change mints a *new* record that names the old one in
**Supersedes** (`sim/README.md`, "Status / supersession language"). This
document records *how much the numbers moved*. It covers the closed-loop
group of the #790 re-qualification (#828), the fleet re-pin
`c6d73a35f524070e85faff4a6a9eef49553ebc2b` → `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`
(pinned by #789). Siblings:
[`REPIN-DELTAS-f6eeac7-devchar.md`](REPIN-DELTAS-f6eeac7-devchar.md),
[`REPIN-DELTAS-f6eeac7-vco-output-cp-pfd.md`](REPIN-DELTAS-f6eeac7-vco-output-cp-pfd.md),
[`REPIN-DELTAS-f6eeac7-lock-divider.md`](REPIN-DELTAS-f6eeac7-lock-divider.md).

The group is 29 cited records across seven directories and lands as
per-directory increments, each `Part of #828`. Nothing here edits a record.

| directory | live records | disposition |
|---|---|---|
| `reference-spur` | `20260816-132150-5f405e7` | **re-qualified here** (`20261118-212630-1649033`) |
| `reference-phase-transfer` | 3 | **re-qualified here** ([`20261120-151718-d0000b5`](reference-phase-transfer/records/20261120-151718-d0000b5.md)) |
| `period-jitter` | 6 | **re-qualified here** ([`20261121-184803-04533bf`](period-jitter/records/20261121-184803-04533bf.md)) |
| `supply-sensitivity` | 12 | **re-qualified here** ([`20261221-111830-3550af2`](supply-sensitivity/records/20261221-111830-3550af2.md), [`20261221-115030-2798f8d`](supply-sensitivity/records/20261221-115030-2798f8d.md)) |
| `lock-time` | 5 | still owed under #828 |
| `pll-top-smoke` | `20260802-160926-8456ff3` | **re-qualified** ([`20261120-025417-fe7841e`](pll-top-smoke/records/20261120-025417-fe7841e.md)) |
| `loop-dynamics` | `20260731-202550-82af5a9` | **provenance-verified here** ([`20261111-092132-343bafa`](loop-dynamics/records/20261111-092132-343bafa.md)) |

## `reference-spur`

Five-point non-rectangular grid, the same manifest, deck and settings as the
predecessor, run on the `batch` backend (5 jobs, 5/5 ok, open_pdks
`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, ngspice-47 on the fleet image).
A first attempt lost one point to a Spot reclamation and was discarded
uncommitted; the committed record is the complete second run, whose
`typical` point matches the first attempt's to every printed digit.

### What changed besides the PDK

The predecessor was minted on macOS/arm64 with ngspice-46 from a dirty tree.
The re-run differs in the PDK pin, the simulator (46 → 47), the host OS and
the execution backend. This is a closed-loop transient, so the movement below
is **not attributable to the PDK alone**. The deck also carries the
nonlinear-moscap `m=` trigger of #153/#926 (6 instances in the netlist
snapshot: `cap_nmos_03v3_b` x4 in `loop_filter`, `cap_nmos_03v3` x2 in
`vco`), and per #932 a build that loads that family is not evidence that it
returns the same values. The next subsection measures one overlap point.

### Overlap point: ngspice-46 under `f6eeac7`, one corner

```bash
SIM_NGSPICE_BIN=$HOME/.local/opt/ngspice-46/bin/ngspice \
PATH=$HOME/.local/opt/ngspice-46/bin:$PATH \
  python3 sim/run_corners.py reference-spur --backend local \
  --corners typical --temps 27 --supply 3.3 --supply-tol 0 \
  --axis vs=vs1p795 --timeout 1800 --no-write -j 1
```

Same deck, same PDK pin (`f6eeac7`), `typical_27c_3.30v_vs1p795`, 1/1 ok,
**935.3 s wall clock** on this host. A first attempt with the harness's
default 300 s per-point timeout was killed with no output (`TIMEOUT after
300s`), so a local run of this bench needs `--timeout` raised; it is a
single-unit run and was kept local. Not minted as a record (`--no-write`).

| measurement | predecessor (ngspice-46, `c6d73a3`) | ngspice-46, `f6eeac7` | this record (ngspice-47, `f6eeac7`) |
|---|---|---|---|
| `spur_dbc` | -58.36 | -62.01 | -55.95 |
| `spur_dbc_200m` (max -55) | -55.87 PASS | -59.51 PASS | -53.45 **FAIL** |
| `spur_tie_dbc` | -56.13 | -58.12 | -53.94 |
| `spur_dbc_fit` | -57.93 | -57.65 | -56.26 |
| `tie_pk_ps` | 3.313 | 2.634 | 4.264 |
| `phi_a` (s) | 2.84424e-09 | 2.85431e-09 | 2.85737e-09 |
| `fout` (Hz) | 1.50010e+08 | 1.50003e+08 | 1.50003e+08 |
| `ferr` | 1.20245e-04 | 1.39759e-04 | 1.39842e-04 |
| `drift_q_fc` | -1.6016 | -2.3894 | -3.1740 |

Reading, at this one corner and no other:

- The simulator moves `spur_dbc` by **6.06 dB** on an identical deck and PDK
  (ngspice-46 -62.01, ngspice-47 -55.95); the PDK moves it by 3.65 dB in the
  opposite direction (-58.36 -> -62.01 at ngspice-46). The two effects partly
  cancel in the predecessor-to-record comparison, so the headline 2.4 dB
  movement understates both.
- The lock-point columns (`phi_a`, `fout`, `ferr`, `ffb`) agree to better than
  0.3 % between the two simulators; the spur columns do not. The disagreement
  is in the sideband reduction's inputs (`tie_pk_ps` 2.63 vs 4.26 ps), not in
  whether the loop locks.
- The `typical` `spur_dbc_200m` PASS -> FAIL flip below is **a simulator
  effect at this corner**: ngspice-46 under the new PDK reads -59.51 dBc and
  passes. Whether it also holds at the other four corners is not measured.
- This is an overlap point, not an equivalence proof: it shows the batch
  ngspice-47 number is not interchangeable with an ngspice-46 one for this
  campaign, which is the reason DR-028 Decision 3(a) quarantines it. Whether
  that licenses the `Supersedes:` line in the new record is for the Judge and
  the operator; the ratified -55 dBc bound is untouched either way.

### Disposition: a verdict flips, and the bound is not relaxed

The `spur_dbc_200m` check (max −55 dBc, the +2.50 dB scaling of the measured
150 MHz spur to the ratified band's 200 MHz ceiling) was already failing at
two corners in the predecessor. The re-run:

| corner | `spur_dbc_200m` old | new | verdict |
|---|---|---|---|
| `typical_27c_3.30v_vs1p795` | −55.87 (PASS) | −53.45 | **PASS → FAIL** |
| `ff_-40c_3.63v_vs2p430` | −54.88 (FAIL) | −58.42 | FAIL → PASS |
| `sf_-40c_2.97v_vs1p677` | −54.51 (FAIL) | −65.69 | FAIL → PASS |

The worst point at 200 MHz moves from −54.51 to −53.45 dBc, i.e. **1.06 dB
worse**, and moves from a cold corner to the nominal one. At the measured
150 MHz every corner still meets −55 dBc (worst −55.95 dBc, `typical`, only
0.95 dB of margin; previously −57.01). The ratified spec is unchanged; the
shortfall is routed to #1061 rather than absorbed; the overlap point above
answers that issue's control-probe option for the `typical` corner (the flip
there is the simulator, not the PDK) and for no other corner.

### Delta table

Reproduce with:

```bash
python3 sim/lib/record_delta.py \
  sim/reference-spur/records/20260816-132150-5f405e7.md \
  sim/reference-spur/records/20261118-212630-1649033.md
```

| topology | measurement | limit | old min..max | new min..max | max abs delta | max rel delta % | worst corner |
|---|---|---|---|---|---|---|---|
| `integration` | `dn_lvl` | min=8.900000e-04 | 0.109695..0.208863 | 0.109722..0.208717 | 0.000187 | 0.1454 | `sf_-40c_2.97v_vs1p677` |
| `integration` | `dt_int_mean` | max=1.000000e-10 | 6.867679e-11..8.529698e-11 | 6.887747e-11..8.525656e-11 | 3.560100e-13 | 0.4841 | `typical_27c_3.30v_vs1p795` |
| `integration` | `up_lvl` | — | 0.202244..0.532161 | 0.191852..0.531656 | 0.010392 | 5.138 | `sf_-40c_2.97v_vs1p677` |
| `lock` | `dphi` | — | -1.244530e-09..2.908310e-10 | -1.218380e-09..3.351610e-10 | 9.955200e-11 | 16.3 | `typical_27c_3.30v_vs1p795` |
| `lock` | `drift_q_fc` | — | -1.60162..2.78074 | -3.17404..2.354 | 1.57242 | 256.4 | `sf_-40c_2.97v_vs1p677` |
| `lock` | `ferr` | min=-0.001, max=0.001 | -5.725010e-05..0.000244986 | -6.597660e-05..0.000239839 | 1.959700e-05 | 16.3 | `typical_27c_3.30v_vs1p795` |
| `lock` | `ffb` | — | 2.498630e+07..2.500870e+07 | 2.498560e+07..2.500830e+07 | 2200 | 0.008799 | `typical_27c_3.30v_vs1p795` |
| `lock` | `fout` | min=1.485000e+08, max=1.515000e+08 | 1.499310e+08..1.500500e+08 | 1.499190e+08..1.500490e+08 | 12000 | 0.008004 | `ff_-40c_3.63v_vs2p430` |
| `lock` | `lock_lvl` | — | 5.126830e-09..2.81545 | 5.126950e-09..2.97 | 0.15455 | 5.489 | `sf_-40c_2.97v_vs1p677` |
| `lock` | `nmeas` | min=5.99, max=6.01 | 5.99982..6.00053 | 5.99985..6.00021 | 0.00032 | 0.005333 | `ff_-40c_3.63v_vs2p430` |
| `lock` | `phi_a` | — | 1.081120e-09..5.035220e-09 | 9.538000e-10..5.013760e-09 | 1.273200e-10 | 11.78 | `sf_-40c_2.97v_vs1p677` |
| `lock` | `phi_b` | — | 8.887930e-10..3.790690e-09 | 7.518890e-10..3.795370e-09 | 1.369040e-10 | 15.4 | `sf_-40c_2.97v_vs1p677` |
| `lock` | `vctrl_ripple_mv` | — | 4.93..7.86764 | 4.90141..7.92154 | 0.0539 | 0.6851 | `ff_-40c_3.63v_vs2p430` |
| `spur` | `carrier_v` | — | 1.8847..2.30526 | 1.88487..2.30565 | 0.00039 | 0.01692 | `ff_-40c_3.63v_vs2p430` |
| `spur` | `fout_edge` | — | 1.500074e+08..1.500299e+08 | 1.500076e+08..1.500252e+08 | 4700 | 0.003133 | `ss_125c_2.97v_vs1p093` |
| `spur` | `spur_dbc` | max=-55 | -72.6594..-57.0128 | -70.4039..-55.9511 | 11.1754 | 19.6 | `sf_-40c_2.97v_vs1p677` |
| `spur` | `spur_dbc_200m` | max=-55 | -70.1606..-54.5141 | -67.9051..-53.4523 | 11.1753 | 20.5 | `sf_-40c_2.97v_vs1p677` |
| `spur` | `spur_dbc_first` | — | -63.2426..-52.1692 | -65.9341..-52.1428 | 3.8126 | 7.308 | `sf_-40c_2.97v_vs1p677` |
| `spur` | `spur_dbc_fit` | — | -64.847..-57.8113 | -64.3309..-56.2599 | 2.573 | 4.395 | `ff_-40c_3.63v_vs2p430` |
| `spur` | `spur_fit_r2` | — | 0.000540186..0.161665 | 0.00590533..0.533318 | 0.48257 | 993.2 | `ff_-40c_3.63v_vs2p430` |
| `spur` | `spur_lsb_dbc` | — | -72.8403..-57.0128 | -70.4039..-55.9511 | 11.1754 | 19.6 | `sf_-40c_2.97v_vs1p677` |
| `spur` | `spur_tie_dbc` | — | -65.2559..-51.4875 | -62.5288..-53.9366 | 7.5367 | 14.64 | `sf_-40c_2.97v_vs1p677` |
| `spur` | `spur_usb_dbc` | — | -72.6594..-57.4456 | -70.8633..-56.0566 | 13.4177 | 23.36 | `sf_-40c_2.97v_vs1p677` |
| `spur` | `tie_pk_ps` | — | 1.15854..5.65392 | 1.5858..4.26439 | 3.2797 | 74.02 | `fs_125c_3.63v_vs1p791` |
| `ungrouped` | `tclk160` | — | 1.066310e-06..1.067160e-06 | 1.066320e-06..1.067240e-06 | 8.000000e-11 | 0.007497 | `ff_-40c_3.63v_vs2p430` |
| `ungrouped` | `tfb20` | — | 7.997220e-07..8.004370e-07 | 7.997350e-07..8.004600e-07 | 7.200000e-11 | 0.009001 | `typical_27c_3.30v_vs1p795` |

**Per-corner verdict flips** (each one is a finding):

| topology | corner-id | old | new |
|---|---|---|---|
| `spur` | `ff_-40c_3.63v_vs2p430` | FAIL — spur_dbc_200m max=-55 (got -54.8808) | PASS |
| `spur` | `sf_-40c_2.97v_vs1p677` | FAIL — spur_dbc_200m max=-55 (got -54.5141) | PASS |
| `spur` | `typical_27c_3.30v_vs1p795` | PASS | FAIL — spur_dbc_200m max=-55 (got -53.4523) |

**Stated limits**: identical in both records.

**Measurement coverage differs between the two records:**

- in `20261118-212630-1649033` only: `lock`/`ferr_fb`

_3 finding(s) above need a human disposition._

## `reference-phase-transfer`

The paired control/step grid covers 5 of 45 mandated PVT combinations
(2 decks per point, 10 jobs). The re-run used the predecessor's manifest,
deck and settings on the `batch` backend (5/5 points completed, open_pdks
`f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` verified from the first
completing job's `SOURCES` stamp before the grid was spent, ngspice-47 on
the fleet image built 2026-11-14). Job ids, one per deck:
`gf180-pll-sim-ctl_typical_27c_3.30v_vs1p795-4ea005e6`,
`gf180-pll-sim-stp_typical_27c_3.30v_vs1p795-e4d49ed7`,
`gf180-pll-sim-ctl_ff_-40c_3.63v_vs2p430-eb0ef707`,
`gf180-pll-sim-stp_ff_-40c_3.63v_vs2p430-cb55b4bb`,
`gf180-pll-sim-ctl_ss_125c_2.97v_vs1p093-4e7c9d84`,
`gf180-pll-sim-stp_ss_125c_2.97v_vs1p093-c2d1e37c`,
`gf180-pll-sim-ctl_fs_125c_3.63v_vs1p791-fe7de866`,
`gf180-pll-sim-stp_fs_125c_3.63v_vs1p791-db768f89`,
`gf180-pll-sim-ctl_sf_-40c_2.97v_vs1p677-8344da86`,
`gf180-pll-sim-stp_sf_-40c_2.97v_vs1p677-8e7e5003`.
A first submission lost its `ss` point to a Spot reclamation and was
discarded uncommitted; the four points it did complete reproduce the
committed run's values to every printed digit.

### What changed besides the PDK

The predecessor's five points executed on the batch image's ngspice-42
(its `Simulator:` bullet named the minting host's ngspice-46, which ran no
deck); this run executed on ngspice-47 — the same simulator transition the
`reference-spur` record above carries. The composed DUT also differs from
the predecessor's frozen snapshot in exactly two lines, both design edits
on `main` that post-date it and that the `reference-spur` re-run's snapshot
already carries: `XCF5` moves from `cap_mim_2f0_m2m3_noshield` to the
option-B `cap_mim_2f0_m4m5_noshield` (same 31.4 µm × 31.4 µm `m=1`
geometry), and `XLD`'s fourth trim pin connects to the `LDT3` port instead
of an internal `net1` (the DR-026 lock-detector MSB connection). The
stimulus deck, solver options, `.tran` line and every measurement card are
unchanged. This is a closed-loop transient, so the movement below is
**not attributable to the PDK alone**.

### Overlap point: pinned ngspice-46 under `f6eeac7`, one corner

```bash
SIM_NGSPICE_BIN=$HOME/.local/opt/ngspice-46/bin/ngspice \
PATH=$HOME/.local/opt/ngspice-46/bin:$PATH \
  python3 sim/run_corners.py reference-phase-transfer --backend local \
  --corners typical --temps 27 --supply 3.3 --supply-tol 0 \
  --axis vs=vs1p795 --timeout 3600 --no-write -j 2
```

Same deck, same PDK pin (`f6eeac7`), `typical_27c_3.30v_vs1p795`, 1/1 ok,
**961.9 s wall clock** on this host, both phases. Not minted as a record
(`--no-write`).

| measurement | predecessor (executing ngspice-42, `c6d73a3`) | ngspice-46, `f6eeac7` | this record (executing ngspice-47, `f6eeac7`) |
|---|---|---|---|
| `measured_gain_db` | 15.8894 | 15.5871 | 15.5326 |
| `transfer_error_db` | 0.3264 | 0.0240 | -0.0305 |
| `phi_shift` (ps) | 38.3 | 2.8 | -3.5 |
| `pair_resid` (ps) | -10.5 | -3.4 | -16.9 |
| `settle_resid` (ps) | 9.1 | -37.5 | -64.6 |
| `tracking_ratio` | 1.03829 | 1.00277 | 0.9965 |
| `fout` (Hz) | 1.500140e+08 | 1.500240e+08 | 1.500220e+08 |
| `nmeas` | 6.00012 | 6.00027 | 6.00035 |

- At `typical`, gain fell from 15.8894 to 15.5871 dB between the
  predecessor and the local overlap. The **0.3023 dB** difference combines
  the PDK change, both DUT netlist edits, ngspice-42 → 46 and the move
  from batch to local execution. The individual contributions remain unknown.
- The local overlap and successor used the same new PDK and DUT netlist.
  Gain fell from 15.5871 to 15.5326 dB, a **0.0545 dB** simulator-plus-host
  difference between local ngspice-46 and batch ngspice-47 at `typical`.
- The operating-point columns (`fout`, `ffb`, `nmeas`) agree to better than
  0.01 % across all three runs. The overlap covers only `typical`.

### Method guards and resolution of the in-band residuals

The record's overall verdict is **FAIL** on the campaign's own
method-validity guards — the first time a `reference-phase-transfer`
record has failed them since DR-027 corrected the `pair_resid` band:

| corner-id | guard | old | new | verdict |
|---|---|---|---|---|
| `ff_-40c_3.63v_vs2p430` | `pair_resid` (±50 ps, DR-027) | 16.5 ps (PASS) | 53.54 ps | **PASS → FAIL** |
| `sf_-40c_2.97v_vs1p677` | `settle_resid` (±100 ps) | -37.7 ps (PASS) | 117.52 ps | **PASS → FAIL** |

The table compares the magnitude of the reported shift at `tb` with the
pre-step pairing floor and with the movement between `tc` and `tb`.

| MOS corner | abs(`phi_shift`) (ps) | abs(`pair_resid`) (ps) | abs(`settle_resid`) (ps) | method guards |
|---|---:|---:|---:|---|
| `typical` | 3.50 | 16.90 | 64.56 | PASS |
| `ff` | 35.00 | 53.54 | 16.62 | FAIL (pairing) |
| `ss` | 5.46 | 13.03 | 56.56 | PASS |
| `fs` | 19.61 | 8.68 | 58.52 | PASS |
| `sf` | 4.77 | 1.80 | 117.52 | FAIL (settling) |

At `typical`, `ff` and `ss`, the pairing floor exceeds the observed shift.
At `fs` the shift exceeds the pairing floor, but the late readings moved by
about three times the shift. At `sf` that movement also exceeds the settling guard.
These comparisons limit the precision of the fine residual at every point.
The graded transfer, operating-point and integration checks pass at all five.

| quantity | old (min…max) | new (min…max) |
|---|---|---|
| `transfer_error_db` | -0.0345…+0.8032 dB | -0.0305…+0.2988 dB |
| `measured_gain_db` | 15.5285…16.3662 dB | 15.5326…15.8618 dB |
| `tracking_ratio` | 0.996032…1.09688 | 0.9965…1.035 |

The largest reported deviation from `20·log₁₀(6)` fell from 0.80 to
0.30 dB. The method guards above determine the record's overall FAIL.
**Disposition (issue #1077, operator ruling 2026-11-23: retain the FAIL).**
Record `20261120-151718-d0000b5` keeps its overall **FAIL** under the existing
DR-027 guards. All five points pass the graded transfer, operating-point and
integration checks; the FAIL comes only from the two method guards above. No
guard band is changed and no replay or successor record is made.

- **Unresolved at this pin:** the fine in-band residuals at `ff` and `sf`.
  At `ff` the 35.00 ps shift is below the 53.54 ps pairing floor (±50 ps
  guard). At `sf` the 4.77 ps shift is smaller than the 117.52 ps movement
  between the late readings (±100 ps guard).
- **Pass both guards:** `typical`, `ss` and `fs`. These three support the
  in-band transfer claim at N = 6, subject to the precision caveat in the
  table above: at `typical` and `ss` the shift is smaller than the pairing
  floor, and at `fs` the late movement exceeds the shift.

The ngspice-46/47 overlap covers only `typical`, so this disposition does not
attribute the `ff` and `sf` failures to the simulator or the PDK.

### Delta table

Reproduce with:

```bash
python3 sim/lib/record_delta.py \
  sim/reference-phase-transfer/records/20260925-080736-b722f33.md \
  sim/reference-phase-transfer/records/20261120-151718-d0000b5.md
```

Each row reports the largest absolute and relative changes independently.
The last column identifies the corner with the largest relative change.

| topology | measurement | limit | old min..max | new min..max | max abs delta | max rel delta % | worst corner |
|---|---|---|---|---|---|---|---|
| `integration` | `cdn_lvl` | min=8.900000e-04 | 0.109533..0.208704 | 0.109627..0.208713 | 9.400000e-05 | 0.08582 | `ff_-40c_3.63v_vs2p430` |
| `integration` | `dn_lvl` | min=8.900000e-04 | 0.109416..0.208863 | 0.109617..0.208731 | 0.000201 | 0.1837 | `ff_-40c_3.63v_vs2p430` |
| `integration` | `up_lvl` | — | 0.18123..0.494493 | 0.179734..0.495692 | 0.004629 | 1.481 | `ff_-40c_3.63v_vs2p430` |
| `operating-point` | `ffb` | — | 2.500120e+07..2.500530e+07 | 2.500120e+07..2.500490e+07 | 800 | 0.0032 | `fs_125c_3.63v_vs1p791` |
| `operating-point` | `fout` | min=1.485000e+08, max=1.515000e+08 | 1.500070e+08..1.500320e+08 | 1.500040e+08..1.500300e+08 | 8000 | 0.005333 | `typical_27c_3.30v_vs1p795` |
| `operating-point` | `lock_lvl` | — | 5.124637e-09..2.97 | 5.126650e-09..2.97 | 2.275000e-12 | 0.04165 | `typical_27c_3.30v_vs1p795` |
| `operating-point` | `nmeas` | min=5.99, max=6.01 | 5.99984..6.00012 | 5.99989..6.00035 | 0.00027 | 0.0045 | `ff_-40c_3.63v_vs2p430` |
| `pairing` | `d_mid` | — | 2.345900e-11..6.287800e-11 | -1.127510e-10..7.813000e-11 | 1.465197e-10 | 433.9 | `sf_-40c_2.97v_vs1p677` |
| `pairing` | `drift_ctl` | — | -1.409533e-09..8.514300e-11 | -1.411510e-09..1.440800e-10 | 7.889900e-11 | 69.22 | `ff_-40c_3.63v_vs2p430` |
| `pairing` | `pair_resid` | min=-5.000000e-11, max=5.000000e-11 | -1.048500e-11..2.629800e-11 | -1.690000e-11..5.354000e-11 | 3.708100e-11 | 284.3 | `ss_125c_2.97v_vs1p093` |
| `pairing` | `settle_resid` | min=-1.000000e-10, max=1.000000e-10 | -5.207900e-11..7.342300e-11 | -6.456000e-11..1.175180e-10 | 1.552547e-10 | 1493 | `fs_125c_3.63v_vs1p791` |
| `phases` | `cphi_fast` | — | 1.024547e-09..4.789116e-09 | 9.013920e-10..4.808640e-09 | 1.231550e-10 | 12.02 | `sf_-40c_2.97v_vs1p677` |
| `phases` | `cphi_mid` | — | 7.555487e-10..4.085248e-09 | 8.716260e-10..4.107410e-09 | 1.191620e-10 | 15.36 | `sf_-40c_2.97v_vs1p677` |
| `phases` | `cphi_post` | — | 6.722134e-10..3.560114e-09 | 6.294400e-10..3.575020e-09 | 6.899200e-11 | 6.363 | `sf_-40c_2.97v_vs1p677` |
| `phases` | `cphi_pre` | — | 1.053434e-09..4.969647e-09 | 9.480630e-10..4.986530e-09 | 1.053710e-10 | 10 | `sf_-40c_2.97v_vs1p677` |
| `phases` | `sphi_fast` | — | 8.589610e-11..3.872757e-09 | -3.272030e-11..3.877950e-09 | 1.186164e-10 | 138.1 | `sf_-40c_2.97v_vs1p677` |
| `phases` | `sphi_mid` | — | 7.893174e-10..4.148126e-09 | 7.588750e-10..4.169430e-09 | 9.100100e-11 | 3.857 | `sf_-40c_2.97v_vs1p677` |
| `phases` | `sphi_post` | — | 6.682454e-10..3.570913e-09 | 6.342070e-10..3.580480e-09 | 1.107870e-10 | 5.315 | `typical_27c_3.30v_vs1p795` |
| `phases` | `sphi_pre` | — | 1.079732e-09..4.962576e-09 | 9.462660e-10..4.999560e-09 | 1.334660e-10 | 12.36 | `sf_-40c_2.97v_vs1p677` |
| `rolloff` | `d_fast` | — | -9.758290e-10..-9.163590e-10 | -9.779600e-10..-9.306900e-10 | 1.433100e-11 | 1.564 | `ss_125c_2.97v_vs1p093` |
| `rolloff` | `fast_gain` | — | 0.145026..0.501846 | 0.13224..0.41586 | 0.085986 | 37.73 | `ff_-40c_3.63v_vs2p430` |
| `rolloff` | `fast_gain_db` | — | -16.7711..-5.98859 | -17.5727..-7.62106 | 2.7807 | 27.26 | `ss_125c_2.97v_vs1p093` |
| `rolloff` | `fast_rejection_db` | — | -32.6605..-21.6449 | -33.1053..-23.2314 | 3.285 | 10.77 | `ff_-40c_3.63v_vs2p430` |
| `transfer` | `measured_gain` | — | 5.97619..6.58129 | 5.979..6.21 | 0.37129 | 5.642 | `ff_-40c_3.63v_vs2p430` |
| `transfer` | `measured_gain_db` | — | 15.5285..16.3662 | 15.5326..15.8618 | 0.5044 | 3.082 | `ff_-40c_3.63v_vs2p430` |
| `transfer` | `phi_shift` | — | -3.968000e-12..9.688200e-11 | -3.500000e-12..3.500000e-11 | 6.188200e-11 | 220.1 | `sf_-40c_2.97v_vs1p677` |
| `transfer` | `target_gain_db` | — | 15.563..15.563 | 15.563..15.563 | 0 | 0 | `—` |
| `transfer` | `tracking_ratio` | min=0.9, max=1.1 | 0.996032..1.09688 | 0.9965..1.035 | 0.06188 | 5.641 | `ff_-40c_3.63v_vs2p430` |
| `transfer` | `transfer_error_db` | — | -0.0345342..0.803198 | -0.0304539..0.298807 | 0.504391 | 219.6 | `sf_-40c_2.97v_vs1p677` |
| `ungrouped` | `tclk160` | — | 1.066438e-06..1.066616e-06 | 1.066450e-06..1.066640e-06 | 5.800000e-11 | 0.005438 | `typical_27c_3.30v_vs1p795` |
| `ungrouped` | `tfb20` | — | 7.998317e-07..7.999629e-07 | 7.998420e-07..7.999620e-07 | 2.570000e-11 | 0.003213 | `fs_125c_3.63v_vs1p791` |

**Per-corner verdict flips** (each one is a finding):

| topology | corner-id | old | new |
|---|---|---|---|
| `pairing` | `ff_-40c_3.63v_vs2p430` | PASS | FAIL — pair_resid max=5.000000e-11 (got 5.354000e-11) |
| `pairing` | `sf_-40c_2.97v_vs1p677` | PASS | FAIL — settle_resid max=1.000000e-10 (got 1.175180e-10) |

**Stated limits**: identical in both records.

_2 finding(s) above need a human disposition._

## `period-jitter`

The deterministic period-jitter grid -- the full mandated 45-point PVT matrix
(five MOS bundles x -40/27/125 C x 2.97/3.30/3.63 V), one job per point on
the `batch` backend -- re-run under `f6eeac7` as a single new record,
[`20261121-184803-04533bf`](period-jitter/records/20261121-184803-04533bf.md)
(45/45 ok, **overall PASS**). The `SOURCES` stamp was verified before the
grid was spent: a one-job probe at `typical_27c_3.30v_vs1p795` (fleet job
`gf180-pll-sim-typical_27c_3.30v_vs1p795-c552a7bc`, `--no-write`, nothing
minted) returned `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` in its
collected `ngspice.env`, and only then was the 45-job grid submitted. 46
fleet jobs total, ids `gf180-pll-sim-<corner-id>-<8-hex>`; the record's
**Execution hosts** line carries the per-point host tally.

**Executing job per point.** The 23 replayed points carry no host in the
record, so the producing job of every one of the 45 points is recovered from
the archived job outputs the same way the loop-dynamics section below does it:
for each corner, the archived job whose `outputs/ngspice.log` is
line-for-line identical to the committed `<corner_id>.log` (the archive keeps
ngspice's carriage-return progress lines, which the committed copy has as
newlines). Exactly one archived job matches per corner, and the mapping is
committed as
[`executing-job-provenance.csv`](period-jitter/corners/20261121-184803-04533bf/executing-job-provenance.csv)
-- corner, job id, committed-log sha256, executing simulator, simulator-init
sha256, resolved `open_pdks` stamp and image build time -- and asserted by
`sim/tests/test_repin_deltas_closed_loop.py`. All 45 jobs report
**ngspice-47**, simulator init `d6efd5b2...`, and `open_pdks
f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` on the image built
2026-11-14T00:22:48Z, so the PDK stamp is stated for every producing worker,
not just the pre-grid probe. The job id is also what a reader needs to
retrieve each job's `ngspice.env` from the archive (see the method note under
`loop-dynamics`).

The submission was interrupted once at the submitting host: the first
attempt's driver was killed 24 points in, and the record was completed by
`--resume` under the same record id -- 23 points replayed from that
attempt's collected logs (each re-parsed to its full declared measurement
set, no simulator call), 22 re-run (the record's **Resumed run** field
carries the split and the wall-clock caveat). Nothing was minted under a
second id and no evidence was discarded. One side effect is disclosed in the
record and worth restating: the minting attempt sampled git state with
attempt 1's own untracked evidence already under `corners/`, so the record's
tree flag reads **DIRTY**; no tracked file differed from `04533bf7` -- the
flag names that resume artifact, not a tree edit.

**Supersedes: `20260906-095050-3a8a6ef`** -- the campaign's latest record,
the #273 wrap-safe-gate re-measure -- and through it the whole union: the
re-run covers every point of `20260905-192724-a2ba48f` (1),
`20260906-015602-f9bef9d` (4), `20260906-024225-12bccda` (8),
`20260906-063728-f3c9c23` (18) and `20260906-080511-69b36ef` (16) -- 47
predecessor runs at the 45 distinct points the new grid measures once each.

### What changed besides the PDK

The six predecessors executed on ngspice-46 (the first on macOS/arm64, the
rest on Linux/x86-64, all local runs); this record executed on the fleet
image's ngspice-47 (built 2026-11-14). The composed DUT differs from the
September snapshots in the same design edits the `reference-spur` re-run
carries -- `XCF5` moves to the option-B MIM (`m2m3_noshield` ->
`m4m5_noshield`, DR-042, same 31.4 um x 31.4 um `m=1` geometry) -- plus, for
this campaign's snapshots, the DR-014 lock-detector window-trim ports on
`XLD`/`delaywin_3v3` (`LDT0`-`LDT3`), which post-date them. The solver options, `.tran` line and analysis commands are identical
across the campaign's manifests, and the six predecessor netlist snapshots
differ from one another only in their header lines. The deck is **not**
otherwise identical to the predecessors', though: against this record's
snapshot, all six lack the four DC trim sources `vldt0`-`vldt3` (successor
snapshot lines 1019-1022) and the four extra `ldt0`-`ldt3` connections on
the `xdut` line (line 1044); the five oldest records (`a2ba48f` through
`69b36ef`) report no `dphi` or `ferr_fb` and were gated on the original
`ferr = -(phi_b-phi_a)/(tb-ta)` (checked in the manifests at `9eb4a8f2`,
`12bccda1` and `f3c9c234`), where this record uses the wrap-safe
`ferr = -dphi/(tb-ta)` plus the independent `ferr_fb` of #273; the first
record's manifest also released the control node from a single `vstart`
parameter rather than the per-point `vs` axis. Only the #273 re-measure
`3a8a6ef` shares the wrap-safe gate. Every other measurement card is
unchanged.
The deck carries the nonlinear-moscap `m=` trigger of #153/#926 (4x
`cap_nmos_03v3_b` in `loop_filter`, 2x `cap_nmos_03v3` in `vco`), so per #932
the movement below is **not attributable to the PDK alone**.

### Overlap point: pinned ngspice-46 under `f6eeac7`, one corner

```bash
SIM_NGSPICE_BIN=$HOME/.local/opt/ngspice-46/bin/ngspice \
PATH=$HOME/.local/opt/ngspice-46/bin:$PATH \
  python3 sim/run_corners.py period-jitter --backend local \
  --corners typical --temps 27 --supply 3.3 --supply-tol 0 \
  --axis vs=vs1p795 --timeout 5400 --no-write -j 1
```

This record's deck, same PDK pin (`f6eeac7`), `typical_27c_3.30v_vs1p795`, 1/1 ok,
**287.0 s wall clock** on this host. Not minted as a record (`--no-write`).
This is also the only corner the first record `20260905-192724-a2ba48f`
measured, read here three ways (its corner-id predates the `vs` axis):

| measurement | first record (ngspice-46, `c6d73a3`, macOS) | ngspice-46, `f6eeac7` (local) | this record (ngspice-47, `f6eeac7`, batch) |
|---|---|---|---|
| `tj_rms_pct` (max 1.0) | 0.23339 PASS | 0.218059 PASS | 0.21977 PASS |
| `tj_rms_s` | 1.555757e-11 | 1.453507e-11 | 1.464894e-11 |
| `tj_pp_s` | 6.768892e-11 | 6.768740e-11 | 7.037071e-11 |
| `fout` (Hz) | 1.500010e+08 | 1.500130e+08 | 1.500420e+08 |
| `nmeas` | 5.99987 | 5.99941 | 6.00028 |
| `dn_lvl` (min 8.9e-4) | 0.174982 | 0.174946 | 0.174987 |

- Predecessor -> local overlap: `tj_rms_pct` moves **-6.6 % relative** against
  the first record's deck (which differs as listed above), combining the PDK, both DUT netlist edits and the host
  change.
- Local ngspice-46 -> batch ngspice-47 (PDK and netlist fixed): **+0.8 %**
  at this corner. The lock-point columns agree to better than 0.04 % across
  all three runs.
- One corner only; no claim is made for the other 44.

### Deltas per predecessor

**No per-corner verdict changed against current evidence, and no stated
limit moved.** The only flips the generator reports are against
`20260906-063728-f3c9c23`'s two `ferr` FAILs -- the #273 wrap-defect
verdicts `20260906-095050-3a8a6ef` already superseded with PASS; this record
agrees with `3a8a6ef` on all 8 graded rows of that pair (table below).
Headline movement across the union: `tj_rms_pct` **0.0508-0.2691 ->
0.0464-0.2795**, worst per-point move **-23.2 % relative**
(`ss`/27 C/3.63 V: 0.1732 -> 0.1331; the same re-pin moves `ff`/-40 C/3.30 V
0.2477 -> 0.1935, -21.9 %), every point inside the 1.0 % RMS line with a
worst-case margin of 3.6x. Nothing moved past a tolerance, so this increment
files no new issue or decision record.

#### vs `20260906-015602-f9bef9d` (four process-corner extremes at 27 °C/3.30 V)

Reproduce with:

```bash
python3 sim/lib/record_delta.py \
  sim/period-jitter/records/20260906-015602-f9bef9d.md \
  sim/period-jitter/records/20261121-184803-04533bf.md
```

| topology | measurement | limit | old min..max | new min..max | max abs delta | max rel delta % | worst corner |
|---|---|---|---|---|---|---|---|
| `integration` | `dn_lvl` | min=8.900000e-04 | 0.16218..0.212955 | 0.162163..0.212059 | 0.000896 | 0.4207 | `ss_27c_3.30v_vs1p633` |
| `integration` | `dt_int_mean` | max=1.000000e-10 | 7.358352e-11..7.644729e-11 | 7.354662e-11..7.650045e-11 | 6.423400e-13 | 0.8683 | `fs_27c_3.30v_vs1p764` |
| `integration` | `up_lvl` | — | 0.150014..0.367994 | 0.150666..0.495535 | 0.127541 | 34.66 | `ss_27c_3.30v_vs1p633` |
| `jitter` | `c2c_rms_s` | — | 1.496479e-11..2.367510e-11 | 1.460604e-11..2.217640e-11 | 4.758540e-12 | 24.57 | `fs_27c_3.30v_vs1p764` |
| `jitter` | `n_cycles` | — | 313..314 | 313..314 | 0 | 0 | `—` |
| `jitter` | `tie_pp_s` | — | 4.678269e-11..7.348412e-11 | 3.533734e-11..5.852974e-11 | 2.511759e-11 | 36.33 | `ss_27c_3.30v_vs1p633` |
| `jitter` | `tie_rms_s` | — | 9.072738e-12..1.615206e-11 | 6.984765e-12..1.067191e-11 | 7.209413e-12 | 48.29 | `ss_27c_3.30v_vs1p633` |
| `jitter` | `tj_pp_s` | — | 3.937769e-11..6.629769e-11 | 3.888072e-11..6.771119e-11 | 1.684124e-11 | 30.22 | `fs_27c_3.30v_vs1p764` |
| `jitter` | `tj_rms_pct` | max=1 | 0.133303..0.207204 | 0.133959..0.197684 | 0.034731 | 20.59 | `fs_27c_3.30v_vs1p764` |
| `jitter` | `tj_rms_s` | — | 8.886586e-12..1.381374e-11 | 8.930497e-12..1.317901e-11 | 2.315653e-12 | 20.59 | `fs_27c_3.30v_vs1p764` |
| `lock` | `ferr` | min=-0.001, max=0.001 | -6.779880e-06..1.387370e-05 | -3.036170e-05..-3.202910e-08 | 4.423540e-05 | 318.8 | `ff_27c_3.30v_vs1p931` |
| `lock` | `ffb` | — | 2.499790e+07..2.500100e+07 | 2.499990e+07..2.500130e+07 | 3400 | 0.0136 | `ff_27c_3.30v_vs1p931` |
| `lock` | `fout` | min=1.485000e+08, max=1.515000e+08 | 1.499930e+08..1.500250e+08 | 1.499920e+08..1.500130e+08 | 21000 | 0.014 | `ss_27c_3.30v_vs1p633` |
| `lock` | `lock_lvl` | — | 5.784600e-09..3.3 | 5.784230e-09..3.3 | 3.700000e-13 | 0.006396 | `ss_27c_3.30v_vs1p633` |
| `lock` | `nmeas` | min=5.99, max=6.01 | 6.00002..6.00151 | 5.99966..6.00019 | 0.00132 | 0.02199 | `ff_27c_3.30v_vs1p931` |
| `ungrouped` | `phi_a` | — | -7.616100e-11..1.580010e-09 | -7.798000e-11..2.879110e-09 | 1.299100e-09 | 82.22 | `ss_27c_3.30v_vs1p633` |
| `ungrouped` | `phi_b` | — | -9.003470e-11..1.574980e-09 | -4.761830e-11..2.879140e-09 | 1.304160e-09 | 82.8 | `ss_27c_3.30v_vs1p633` |
| `ungrouped` | `tclk20` | — | 1.333110e-07..1.333390e-07 | 1.333220e-07..1.333400e-07 | 1.900000e-11 | 0.01425 | `ss_27c_3.30v_vs1p633` |
| `ungrouped` | `tfb5` | — | 1.999920e-07..2.000170e-07 | 1.999900e-07..2.000010e-07 | 2.700000e-11 | 0.0135 | `ff_27c_3.30v_vs1p931` |

**Per-corner verdicts**: unchanged on all 16 graded rows.

**Stated limits**: identical in both records.

**Measurement coverage differs between the two records:**

- in `20261121-184803-04533bf` only: `lock`/`dphi`
- in `20261121-184803-04533bf` only: `lock`/`ferr_fb`

#### vs `20260906-024225-12bccda` (the `typical` temperature x supply plane)

Reproduce with:

```bash
python3 sim/lib/record_delta.py \
  sim/period-jitter/records/20260906-024225-12bccda.md \
  sim/period-jitter/records/20261121-184803-04533bf.md
```

| topology | measurement | limit | old min..max | new min..max | max abs delta | max rel delta % | worst corner |
|---|---|---|---|---|---|---|---|
| `integration` | `dn_lvl` | min=8.900000e-04 | 0.148101..0.211655 | 0.14837..0.212098 | 0.000985 | 0.6463 | `typical_-40c_3.30v_vs1p999` |
| `integration` | `dt_int_mean` | max=1.000000e-10 | 6.875859e-11..8.085560e-11 | 6.897417e-11..8.080808e-11 | 5.696100e-13 | 0.7747 | `typical_-40c_2.97v_vs1p644` |
| `integration` | `up_lvl` | — | 0.325179..0.53305 | 0.318307..0.533521 | 0.053189 | 10.33 | `typical_125c_2.97v_vs1p270` |
| `jitter` | `c2c_rms_s` | — | 1.281454e-11..3.153120e-11 | 1.357541e-11..3.205192e-11 | 3.233210e-12 | 12.31 | `typical_27c_2.97v_vs1p478` |
| `jitter` | `n_cycles` | — | 314..314 | 314..314 | 0 | 0 | `—` |
| `jitter` | `tie_pp_s` | — | 3.424473e-11..1.726805e-10 | 3.606053e-11..1.658866e-10 | 7.021390e-11 | 86.12 | `typical_27c_3.63v_vs2p094` |
| `jitter` | `tie_rms_s` | — | 6.583296e-12..4.011189e-11 | 8.439930e-12..3.752954e-11 | 1.712823e-11 | 96.87 | `typical_27c_3.63v_vs2p094` |
| `jitter` | `tj_pp_s` | — | 3.535206e-11..8.070263e-11 | 3.464833e-11..8.333656e-11 | 6.896710e-12 | 10.4 | `typical_125c_3.30v_vs1p549` |
| `jitter` | `tj_rms_pct` | max=1 | 0.11114..0.269086 | 0.116654..0.279518 | 0.02777 | 11.03 | `typical_-40c_2.97v_vs1p644` |
| `jitter` | `tj_rms_s` | — | 7.407988e-12..1.793773e-11 | 7.775906e-12..1.863092e-11 | 1.851120e-12 | 11.03 | `typical_-40c_2.97v_vs1p644` |
| `lock` | `ferr` | min=-0.001, max=0.001 | -1.488380e-05..2.979480e-05 | 6.391510e-07..3.526560e-05 | 2.775978e-05 | 518 | `typical_27c_2.97v_vs1p478` |
| `lock` | `ffb` | — | 2.499810e+07..2.500590e+07 | 2.500020e+07..2.500620e+07 | 5200 | 0.0208 | `typical_-40c_2.97v_vs1p644` |
| `lock` | `fout` | min=1.485000e+08, max=1.515000e+08 | 1.499850e+08..1.500430e+08 | 1.499760e+08..1.500390e+08 | 67000 | 0.04465 | `typical_27c_3.63v_vs2p094` |
| `lock` | `lock_lvl` | — | 4.150140e-09..5.737850e-08 | 4.064670e-09..5.734610e-08 | 3.450700e-10 | 6.397 | `typical_-40c_3.63v_vs2p330` |
| `lock` | `nmeas` | min=5.99, max=6.01 | 5.99932..6.00066 | 5.99885..6.00032 | 0.00181 | 0.03016 | `typical_27c_3.63v_vs2p094` |
| `ungrouped` | `phi_a` | — | 1.743470e-09..3.481720e-09 | 1.666420e-09..3.308540e-09 | 6.068700e-10 | 17.43 | `typical_125c_2.97v_vs1p270` |
| `ungrouped` | `phi_b` | — | 1.743980e-09..3.454480e-09 | 1.664250e-09..3.300270e-09 | 5.909100e-10 | 17.11 | `typical_125c_2.97v_vs1p270` |
| `ungrouped` | `tclk20` | — | 1.332950e-07..1.333470e-07 | 1.332980e-07..1.333550e-07 | 6.000000e-11 | 0.04501 | `typical_27c_3.63v_vs2p094` |
| `ungrouped` | `tfb5` | — | 1.999520e-07..2.000150e-07 | 1.999500e-07..1.999980e-07 | 4.200000e-11 | 0.021 | `typical_-40c_2.97v_vs1p644` |

**Per-corner verdicts**: unchanged on all 32 graded rows.

**Stated limits**: identical in both records.

**Measurement coverage differs between the two records:**

- in `20261121-184803-04533bf` only: `lock`/`dphi`
- in `20261121-184803-04533bf` only: `lock`/`ferr_fb`

#### vs `20260906-063728-f3c9c23` (the `ff` and `ss` planes)

Reproduce with:

```bash
python3 sim/lib/record_delta.py \
  sim/period-jitter/records/20260906-063728-f3c9c23.md \
  sim/period-jitter/records/20261121-184803-04533bf.md
```

| topology | measurement | limit | old min..max | new min..max | max abs delta | max rel delta % | worst corner |
|---|---|---|---|---|---|---|---|
| `integration` | `dn_lvl` | min=8.900000e-04 | 0.123712..0.25407 | 0.124014..0.253821 | 0.001915 | 1.15 | `ff_27c_2.97v_vs1p638` |
| `integration` | `dt_int_mean` | max=1.000000e-10 | 6.872638e-11..8.525480e-11 | 6.898498e-11..8.509980e-11 | 9.406000e-13 | 1.315 | `ff_-40c_2.97v_vs1p812` |
| `integration` | `up_lvl` | — | 0.14586..0.766845 | 0.146315..0.72952 | 0.235847 | 41.53 | `ff_-40c_3.30v_vs2p136` |
| `jitter` | `c2c_rms_s` | — | 5.942038e-12..2.909803e-11 | 5.314212e-12..2.739045e-11 | 6.074660e-12 | 25.24 | `ss_27c_3.63v_vs1p953` |
| `jitter` | `n_cycles` | — | 314..314 | 314..314 | 0 | 0 | `—` |
| `jitter` | `tie_pp_s` | — | 1.727898e-11..1.297270e-10 | 2.464492e-11..1.036310e-10 | 4.866798e-11 | 54.19 | `ss_125c_3.63v_vs1p664` |
| `jitter` | `tie_rms_s` | — | 3.101653e-12..3.217348e-11 | 5.600771e-12..2.383400e-11 | 9.821108e-12 | 89.57 | `ss_125c_2.97v_vs1p093` |
| `jitter` | `tj_pp_s` | — | 1.807482e-11..7.910367e-11 | 1.602519e-11..7.910342e-11 | 1.449913e-11 | 19.97 | `ff_-40c_3.30v_vs2p136` |
| `jitter` | `tj_rms_pct` | max=1 | 0.0507647..0.248428 | 0.0463528..0.240717 | 0.054211 | 23.19 | `ss_27c_3.63v_vs1p953` |
| `jitter` | `tj_rms_s` | — | 3.383759e-12..1.655856e-11 | 3.089687e-12..1.604607e-11 | 3.612190e-12 | 23.17 | `ss_27c_3.63v_vs1p953` |
| `lock` | `ferr` | min=-0.001, max=0.001 | -1.078020e-05..0.0399985 | -3.803670e-05..4.140200e-05 | 0.0400083 | 1.393e+04 | `ff_-40c_2.97v_vs1p812` |
| `lock` | `ffb` | — | 2.499720e+07..2.500710e+07 | 2.499510e+07..2.500710e+07 | 6600 | 0.0264 | `ff_-40c_2.97v_vs1p812` |
| `lock` | `fout` | min=1.485000e+08, max=1.515000e+08 | 1.499760e+08..1.500540e+08 | 1.499530e+08..1.500530e+08 | 46000 | 0.03067 | `ff_125c_2.97v_vs1p431` |
| `lock` | `lock_lvl` | — | 3.772400e-09..3.63 | 3.771480e-09..3.63 | 3.63 | 7.769e+10 | `ff_-40c_3.30v_vs2p136` |
| `lock` | `nmeas` | min=5.99, max=6.01 | 5.99923..6.00113 | 5.99882..6.00102 | 0.00134 | 0.02233 | `ff_125c_3.63v_vs1p929` |
| `ungrouped` | `phi_a` | — | -8.884970e-11..3.985710e-08 | -7.798000e-11..3.987780e-08 | 2.190690e-09 | 82.77 | `ss_27c_3.30v_vs1p633` |
| `ungrouped` | `phi_b` | — | -1.864790e-10..4.695000e-09 | -2.030200e-10..4.668750e-09 | 2.183630e-09 | 82.8 | `ss_27c_3.30v_vs1p633` |
| `ungrouped` | `tclk20` | — | 1.332860e-07..1.333550e-07 | 1.332860e-07..1.333750e-07 | 4.100000e-11 | 0.03075 | `ff_125c_2.97v_vs1p431` |
| `ungrouped` | `tfb5` | — | 1.999440e-07..2.000220e-07 | 1.999430e-07..2.000390e-07 | 5.300000e-11 | 0.0265 | `ff_-40c_2.97v_vs1p812` |

**Per-corner verdict flips** (each one is a finding):

| topology | corner-id | old | new |
|---|---|---|---|
| `lock` | `ff_27c_2.97v_vs1p638` | FAIL — ferr max=0.001 (got 0.0399985) | PASS (replayed) |
| `lock` | `ff_27c_3.63v_vs2p200` | FAIL — ferr max=0.001 (got 0.0399881) | PASS (replayed) |

**Stated limits**: identical in both records.

**Measurement coverage differs between the two records:**

- in `20261121-184803-04533bf` only: `lock`/`dphi`
- in `20261121-184803-04533bf` only: `lock`/`ferr_fb`

_2 finding(s) above need a human disposition._

#### vs `20260906-080511-69b36ef` (the `fs` and `sf` planes, closing the matrix)

Reproduce with:

```bash
python3 sim/lib/record_delta.py \
  sim/period-jitter/records/20260906-080511-69b36ef.md \
  sim/period-jitter/records/20261121-184803-04533bf.md
```

| topology | measurement | limit | old min..max | new min..max | max abs delta | max rel delta % | worst corner |
|---|---|---|---|---|---|---|---|
| `integration` | `dn_lvl` | min=8.900000e-04 | 0.145138..0.219175 | 0.145412..0.220046 | 0.001242 | 0.6127 | `sf_-40c_2.97v_vs1p677` |
| `integration` | `dt_int_mean` | max=1.000000e-10 | 6.903044e-11..8.098954e-11 | 6.942034e-11..8.096272e-11 | 5.304000e-13 | 0.6915 | `fs_27c_2.97v_vs1p460` |
| `integration` | `up_lvl` | — | 0.194922..0.557749 | 0.19799..0.557652 | 0.016056 | 6.441 | `sf_-40c_2.97v_vs1p677` |
| `jitter` | `c2c_rms_s` | — | 1.055707e-11..2.934851e-11 | 1.101916e-11..3.009598e-11 | 3.687540e-12 | 16.2 | `sf_27c_2.97v_vs1p500` |
| `jitter` | `n_cycles` | — | 314..314 | 314..314 | 0 | 0 | `—` |
| `jitter` | `tie_pp_s` | — | 3.332403e-11..9.900831e-11 | 3.185386e-11..1.288174e-10 | 7.625410e-11 | 145.1 | `fs_-40c_2.97v_vs1p620` |
| `jitter` | `tie_rms_s` | — | 6.700826e-12..2.168357e-11 | 8.043125e-12..2.845334e-11 | 1.836281e-11 | 182 | `fs_-40c_2.97v_vs1p620` |
| `jitter` | `tj_pp_s` | — | 2.700495e-11..7.862877e-11 | 2.711186e-11..7.928264e-11 | 1.069131e-11 | 16.82 | `fs_-40c_3.63v_vs2p279` |
| `jitter` | `tj_rms_pct` | max=1 | 0.0902712..0.247217 | 0.0931676..0.269041 | 0.028652 | 13.93 | `sf_27c_2.97v_vs1p500` |
| `jitter` | `tj_rms_s` | — | 6.017011e-12..1.648005e-11 | 6.209997e-12..1.793630e-11 | 1.909580e-12 | 13.93 | `sf_27c_2.97v_vs1p500` |
| `lock` | `ferr` | min=-0.001, max=0.001 | -1.977270e-05..3.649070e-05 | -1.398430e-05..5.300460e-05 | 2.318381e-05 | 3.486e+04 | `sf_27c_3.63v_vs2p128` |
| `lock` | `ffb` | — | 2.499760e+07..2.500770e+07 | 2.499720e+07..2.500820e+07 | 8000 | 0.03199 | `fs_27c_3.63v_vs2p055` |
| `lock` | `fout` | min=1.485000e+08, max=1.515000e+08 | 1.499710e+08..1.500550e+08 | 1.499610e+08..1.500710e+08 | 47000 | 0.03132 | `fs_27c_3.63v_vs2p055` |
| `lock` | `lock_lvl` | — | 3.865850e-09..3.63 | 3.835720e-09..3.63 | 3.63 | 6.653e+10 | `sf_-40c_3.63v_vs2p379` |
| `lock` | `nmeas` | min=5.99, max=6.01 | 5.99892..6.00088 | 5.99912..6.00085 | 0.00121 | 0.02017 | `fs_-40c_3.63v_vs2p279` |
| `ungrouped` | `phi_a` | — | 3.942430e-10..3.315890e-09 | 4.264440e-10..3.327370e-09 | 1.927330e-10 | 17.81 | `sf_-40c_2.97v_vs1p677` |
| `ungrouped` | `phi_b` | — | 3.956290e-10..3.285290e-09 | 4.330170e-10..3.307780e-09 | 1.887620e-10 | 17.49 | `sf_-40c_2.97v_vs1p677` |
| `ungrouped` | `tclk20` | — | 1.332850e-07..1.333590e-07 | 1.332710e-07..1.333680e-07 | 4.200000e-11 | 0.03151 | `fs_27c_3.63v_vs2p055` |
| `ungrouped` | `tfb5` | — | 1.999380e-07..2.000190e-07 | 1.999340e-07..2.000220e-07 | 6.400000e-11 | 0.03201 | `fs_27c_3.63v_vs2p055` |

**Per-corner verdicts**: unchanged on all 64 graded rows.

**Stated limits**: identical in both records.

**Measurement coverage differs between the two records:**

- in `20261121-184803-04533bf` only: `lock`/`dphi`
- in `20261121-184803-04533bf` only: `lock`/`ferr_fb`

#### vs `20260906-095050-3a8a6ef` (the #273 wrap-safe-gate re-measure -- the superseded record)

Reproduce with:

```bash
python3 sim/lib/record_delta.py \
  sim/period-jitter/records/20260906-095050-3a8a6ef.md \
  sim/period-jitter/records/20261121-184803-04533bf.md
```

| topology | measurement | limit | old min..max | new min..max | max abs delta | max rel delta % | worst corner |
|---|---|---|---|---|---|---|---|
| `integration` | `dn_lvl` | min=8.900000e-04 | 0.166548..0.173443 | 0.168463..0.17264 | 0.001915 | 1.15 | `ff_27c_2.97v_vs1p638` |
| `integration` | `dt_int_mean` | max=1.000000e-10 | 7.175941e-11..7.571325e-11 | 7.165657e-11..7.566898e-11 | 1.028400e-13 | 0.1433 | `ff_27c_3.63v_vs2p200` |
| `integration` | `up_lvl` | — | 0.14586..0.154897 | 0.146315..0.154482 | 0.000455 | 0.3119 | `ff_27c_2.97v_vs1p638` |
| `jitter` | `c2c_rms_s` | — | 2.263701e-11..2.785439e-11 | 2.345371e-11..2.502147e-11 | 2.832920e-12 | 10.17 | `ff_27c_2.97v_vs1p638` |
| `jitter` | `n_cycles` | — | 314..314 | 314..314 | 0 | 0 | `—` |
| `jitter` | `tie_pp_s` | — | 6.300712e-11..6.898545e-11 | 5.616357e-11..8.975187e-11 | 2.076642e-11 | 30.1 | `ff_27c_2.97v_vs1p638` |
| `jitter` | `tie_rms_s` | — | 1.269751e-11..1.415247e-11 | 1.131631e-11..1.739268e-11 | 3.240210e-12 | 22.9 | `ff_27c_2.97v_vs1p638` |
| `jitter` | `tj_pp_s` | — | 6.454633e-11..6.981386e-11 | 6.735212e-11..7.007651e-11 | 2.805790e-12 | 4.347 | `ff_27c_3.63v_vs2p200` |
| `jitter` | `tj_rms_pct` | max=1 | 0.199429..0.235105 | 0.205675..0.220465 | 0.01464 | 6.227 | `ff_27c_2.97v_vs1p638` |
| `jitter` | `tj_rms_s` | — | 1.329573e-11..1.567401e-11 | 1.371187e-11..1.469816e-11 | 9.758500e-13 | 6.226 | `ff_27c_2.97v_vs1p638` |
| `lock` | `dphi` | — | 1.466790e-12..1.186040e-11 | -3.001740e-12..2.021340e-11 | 8.353000e-12 | 304.6 | `ff_27c_2.97v_vs1p638` |
| `lock` | `ferr` | min=-0.001, max=0.001 | -1.186040e-05..-1.466790e-06 | -2.021340e-05..3.001740e-06 | 8.353000e-06 | 304.6 | `ff_27c_2.97v_vs1p638` |
| `lock` | `ferr_fb` | min=-0.002, max=0.002 | -0.000110489..0.000106812 | -6.352000e-05..0.000123471 | 0.00023396 | 211.7 | `ff_27c_3.63v_vs2p200` |
| `lock` | `ffb` | — | 2.499720e+07..2.500270e+07 | 2.499840e+07..2.500310e+07 | 5900 | 0.0236 | `ff_27c_3.63v_vs2p200` |
| `lock` | `fout` | min=1.485000e+08, max=1.515000e+08 | 1.499760e+08..1.500060e+08 | 1.500080e+08..1.500120e+08 | 36000 | 0.024 | `ff_27c_3.63v_vs2p200` |
| `lock` | `lock_lvl` | — | 2.97..3.63 | 2.97..3.63 | 0 | 0 | `—` |
| `lock` | `nmeas` | min=5.99, max=6.01 | 5.99961..5.99969 | 5.99975..6.0007 | 0.00109 | 0.01817 | `ff_27c_2.97v_vs1p638` |
| `ungrouped` | `phi_a` | — | 3.981210e-08..3.985710e-08 | 3.980000e-08..3.987780e-08 | 2.070000e-11 | 0.05194 | `ff_27c_3.63v_vs2p200` |
| `ungrouped` | `phi_b` | — | -1.864790e-10..-1.310450e-10 | -2.030200e-10..-1.020140e-10 | 2.903100e-11 | 22.15 | `ff_27c_3.63v_vs2p200` |
| `ungrouped` | `tclk20` | — | 1.333280e-07..1.333550e-07 | 1.333220e-07..1.333260e-07 | 3.300000e-11 | 0.02475 | `ff_27c_3.63v_vs2p200` |
| `ungrouped` | `tfb5` | — | 1.999790e-07..2.000220e-07 | 1.999750e-07..2.000130e-07 | 4.700000e-11 | 0.0235 | `ff_27c_3.63v_vs2p200` |

**Per-corner verdicts**: unchanged on all 8 graded rows.

**Stated limits**: identical in both records.

#### vs `20260905-192724-a2ba48f` (the campaign first record: single point, pre-`vs`-axis corner-id)

The first record names its one point `typical_27c_3.30v`; the successor names the
same operating point `typical_27c_3.30v_vs1p795` (the old log's `vctrl 1.795` is
the successor's `vs1p795` release voltage), so the generator is given that one-to-one
mapping explicitly -- without it the two corner-id sets do not intersect and the
table comes out empty. Reproduce with:

```bash
python3 sim/lib/record_delta.py \
  --alias typical_27c_3.30v=typical_27c_3.30v_vs1p795 \
  sim/period-jitter/records/20260905-192724-a2ba48f.md \
  sim/period-jitter/records/20261121-184803-04533bf.md
```

| topology | measurement | limit | old min..max | new min..max | max abs delta | max rel delta % | worst corner |
|---|---|---|---|---|---|---|---|
| `integration` | `dn_lvl` | min=8.900000e-04 | 0.174982..0.174982 | 0.174987..0.174987 | 5.000000e-06 | 0.002857 | `typical_27c_3.30v_vs1p795` |
| `integration` | `dt_int_mean` | max=1.000000e-10 | 7.367716e-11..7.367716e-11 | 7.367223e-11..7.367223e-11 | 4.930000e-15 | 0.006691 | `typical_27c_3.30v_vs1p795` |
| `integration` | `up_lvl` | — | 0.446691..0.446691 | 0.452485..0.452485 | 0.005794 | 1.297 | `typical_27c_3.30v_vs1p795` |
| `jitter` | `c2c_rms_s` | — | 2.751336e-11..2.751336e-11 | 2.564510e-11..2.564510e-11 | 1.868260e-12 | 6.79 | `typical_27c_3.30v_vs1p795` |
| `jitter` | `n_cycles` | — | 314..314 | 314..314 | 0 | 0 | `—` |
| `jitter` | `tie_pp_s` | — | 6.789522e-11..6.789522e-11 | 6.648156e-11..6.648156e-11 | 1.413660e-12 | 2.082 | `typical_27c_3.30v_vs1p795` |
| `jitter` | `tie_rms_s` | — | 1.452931e-11..1.452931e-11 | 1.452106e-11..1.452106e-11 | 8.250000e-15 | 0.05678 | `typical_27c_3.30v_vs1p795` |
| `jitter` | `tj_pp_s` | — | 6.768892e-11..6.768892e-11 | 7.037071e-11..7.037071e-11 | 2.681790e-12 | 3.962 | `typical_27c_3.30v_vs1p795` |
| `jitter` | `tj_rms_pct` | max=1 | 0.23339..0.23339 | 0.21977..0.21977 | 0.01362 | 5.836 | `typical_27c_3.30v_vs1p795` |
| `jitter` | `tj_rms_s` | — | 1.555757e-11..1.555757e-11 | 1.464894e-11..1.464894e-11 | 9.086300e-13 | 5.84 | `typical_27c_3.30v_vs1p795` |
| `lock` | `ferr` | min=-0.001, max=0.001 | 1.617960e-06..1.617960e-06 | 2.887960e-05..2.887960e-05 | 2.726164e-05 | 1685 | `typical_27c_3.30v_vs1p795` |
| `lock` | `ffb` | — | 2.500070e+07..2.500070e+07 | 2.500590e+07..2.500590e+07 | 5200 | 0.0208 | `typical_27c_3.30v_vs1p795` |
| `lock` | `fout` | min=1.485000e+08, max=1.515000e+08 | 1.500010e+08..1.500010e+08 | 1.500420e+08..1.500420e+08 | 41000 | 0.02733 | `typical_27c_3.30v_vs1p795` |
| `lock` | `lock_lvl` | — | 5.422690e-09..5.422690e-09 | 5.424550e-09..5.424550e-09 | 1.860000e-12 | 0.0343 | `typical_27c_3.30v_vs1p795` |
| `lock` | `nmeas` | min=5.99, max=6.01 | 5.99987..5.99987 | 6.00028..6.00028 | 0.00041 | 0.006833 | `typical_27c_3.30v_vs1p795` |
| `ungrouped` | `phi_a` | — | 2.769930e-09..2.769930e-09 | 2.831880e-09..2.831880e-09 | 6.195000e-11 | 2.237 | `typical_27c_3.30v_vs1p795` |
| `ungrouped` | `phi_b` | — | 2.768310e-09..2.768310e-09 | 2.803000e-09..2.803000e-09 | 3.469000e-11 | 1.253 | `typical_27c_3.30v_vs1p795` |
| `ungrouped` | `tclk20` | — | 1.333330e-07..1.333330e-07 | 1.332960e-07..1.332960e-07 | 3.700000e-11 | 0.02775 | `typical_27c_3.30v_vs1p795` |
| `ungrouped` | `tfb5` | — | 1.999950e-07..1.999950e-07 | 1.999530e-07..1.999530e-07 | 4.200000e-11 | 0.021 | `typical_27c_3.30v_vs1p795` |

**Per-corner verdicts**: unchanged on all 4 graded rows.

**Stated limits**: identical in both records.

**Measurement coverage differs between the two records:**

- in `20261121-184803-04533bf` only: `lock`/`dphi`
- in `20261121-184803-04533bf` only: `lock`/`ferr_fb`

One corner only: 19 shared numeric measurements and 4 graded verdicts. The large
`ferr` move (1685 %) compares two different expressions -- the first record's
raw phase difference and this record's wrap-safe `dphi` form (see "What changed
besides the PDK") -- on a near-zero quantity, so it is not a like-for-like loop
comparison; both values (1.6e-6, 2.9e-5) are far inside the +-1e-3 gate.

## `supply-sensitivity`

The frozen campaign re-run through the batch-manifest port of PR #1204, as
three records on the `batch` backend under `f6eeac7`, at the frozen band
table, operating point and settings:

- the in-loop control-voltage calibration every closed-loop point is released
  from, [`20261221-105834-8299026`](supply-sensitivity/records/20261221-105834-8299026.md):
  48 points (the 45-point PVT matrix at 100 MHz plus `typical`/27 °C at
  50 MHz) x two forced-VCTRL phases, 96 jobs, 48/48 ok. Supersedes nothing --
  the predecessor's calibration was `run.sh --one-vpre`'s inline pre-pass and
  was never a record.
- the steady-state grid and power split,
  [`20261221-111830-3550af2`](supply-sensitivity/records/20261221-111830-3550af2.md):
  the 45 mandated PVT points, the three 50 MHz power-split points and the
  trimmed predecessor's four 36.8 µs settling escalations, 52 jobs, 52/52 ok,
  **Overall: FAIL**.
- the criterion-3 supply step and ramp,
  [`20261221-115030-2798f8d`](supply-sensitivity/records/20261221-115030-2798f8d.md):
  the predecessor's three corners on all three hold profiles, 9 jobs, 9/9 ok,
  **Overall: FAIL**.

**Supersedes: `20260901-155456-46b92f8`**, per bench -- the steady-state
record for "steady-state grid and power split only", the step/ramp record for
"criterion-3 step/ramp half only". That is the live one of this directory's 12
cited ids; the four it superseded (`20260831-220545-c19e066`,
`20260831-133708-35c5a33`, `20260801-114140-f87afc5`,
`20260801-024935-c4fe724`) are covered through it, and the trimmed subset
`20260920-180604-0f91a9b` is compared on its own ten points below. The six
arithmetic records (`20260915-105055-2d6ab99`, `20260915-124108-49f539f`,
`20260915-202323-62391c6`, `20260916-051708-8cedbba`, `20260925-044237-4ff4f65`
and the DR-025 band-rule audit `20260925-090649-4422f1d`) re-read the
predecessor's own logs. One has a partial supersession: `20260915-124108-49f539f`
replaces the final Result paragraph's settling ranking and supporting comparison
in `20260915-105055-2d6ab99` and corrects the dropped sign on the quoted
`typical` phase. The tables below recompute DR-012's settled grading and
DR-021's window and Budget 2 counts from the new grid.

**Executing job per point.** One producing fleet job per phase log is
recovered from the job outputs the harness collected on the minting host and
matched by the SHA-256 of its `ngspice.log`, as the `period-jitter` section
does it: 157 jobs over the three records (96 + 52 + 9), committed as
`corners/<record-id>/executing-job-provenance.csv` -- corner, job id,
committed-log sha256, executing simulator, simulator-init sha256, resolved
`open_pdks` stamp and image build time -- and asserted by
`sim/tests/test_repin_deltas_closed_loop.py`. Every job reports **ngspice-47**,
simulator init `d6efd5b2…`, and `open_pdks
f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` on the image built
2026-12-15T03:25:41Z. The stamp was read off the first collected calibration
job (`gf180-pll-sim-vpre0_ff_-40c_2.97v_f100b6vc1p1300-6bc4be07`, host
`ip-172-31-3-26`) before either grid was submitted; the tables state it for
every producing worker, not just that job. Each record was minted against a
clean tree at its own commit. The 12 calibration points PR #1204 had banked in
the artifact store were not adopted: their producing jobs ran on another host,
whose collected job outputs a provenance table cannot reach, and the whole
calibration is 17 minutes on the fleet.

### What changed besides the PDK

- **Simulator and host.** Both predecessors executed on ngspice-46 as local
  runs on Darwin/arm64; this run executed on the fleet image's ngspice-47 --
  the same simulator transition the `reference-spur` section carries (DR-028,
  DR-039).
- **DUT.** The composed netlist differs from the predecessor's frozen snapshot
  in the two design edits every closed-loop re-run here carries: `XCF5` moves
  to the option-B MIM (`m2m3_noshield` -> `m4m5_noshield`, DR-042, same
  31.4 µm x 31.4 µm `m=1` geometry) and `XLD` gains the `LDT0`-`LDT3` trim
  ports relative to the full grid (DR-014). Relative to the trimmed subset,
  the re-run connects the detector's MSB to `LDT3` (DR-026).
  The deck keeps the nonlinear-moscap `m=` trigger of
  #153/#926 (4x `cap_nmos_03v3_b` in `loop_filter`, 2x `cap_nmos_03v3` in
  `vco`), so per #932 the movement below is **not attributable to the PDK
  alone**.
- **Lock-detector window trim.** The full grid `46b92f8` ran the untrimmed
  detector (effective code 0). The re-run delivers the rule-selected code at
  each point (`ss` 3, `fs` 6, `typical` and `sf` 7, `ff` 11). The trimmed
  subset `0f91a9b` commanded the same codes at its two cells. At `typical`
  the detector received code 7 in both runs. At `ff` it received code 3 in
  the subset and code 11 in the re-run. The subset's snapshot wires the MSB
  to `net1`, and its 3.63 V log shows `ldt3` at the rail and `xdut.net1` at
  0 V. DR-026 Decision 2 withdrew that observation as evidence for code 11.
  The [successor DC readings](supply-sensitivity/corners/20261221-111830-3550af2/crossing_levels.csv)
  give the measured node voltages in volts and the producing log's SHA-256
  for each DR-013 crossing. From the repository root, with both phase logs
  in the steady-state record directory, regenerate the CSV with

  ```sh
  run=sim/supply-sensitivity/corners/20261221-111830-3550af2
  python3 sim/supply-sensitivity/testbench/crossing_levels.py \
      "$run/ff_27c_3.63v_f100b6vc1p3964ff.log" \
      "$run/typical_-40c_3.63v_f100b6vc1p4760typicalx368.log" > "$run/crossing_levels.csv"
  ```

- **Frozen band table and warm start.** At −40 °C both grids used band 6
  except at `ss`, which used band 5 on all three rails, including the 3.63 V
  point that crosses 1 ns. At 125 °C all cells used band 5. At 27 °C all
  used band 5 except `ff`, which used band 6
  (the retired mid-window heuristic; the rule-selected `ff`/27 °C band-5 cell
  remains owed exactly as DR-025 left it). The warm start is the same solve
  (`run.sh --one-vpre`'s two-point secant), and the calibration reproduces the
  predecessors' committed `vctrl0` at all 48 points to within 0.1 mV. The
  solver options, `.tran` line and every measurement card are the legacy
  deck's, moved into the manifests; `sim/tests/test_supply_sensitivity_port.py`
  holds the ported decks to the legacy ones minus what the harness owns, and
  replays the frozen records' committed logs through the ported reductions to
  their committed CSVs digit for digit.
- **Calibration window.** The port runs every calibration point at the length
  `run.sh` reserved for a retry (2.72 µs at 100 MHz, 5.12 µs at 50 MHz); the
  predecessor's nominal window was 1.44 µs with a retry path it did not log,
  so the two cannot be separated point by point. Both measure the same 100
  cycles from `tb`.

### Overlap point: pinned ngspice-46 under `f6eeac7`, one corner

Not re-run here: the pinned ngspice-46 is not installed on the minting host
and building it is outside a Builder session. The one measured for this
campaign is the port's (PR #1204): this deck's circuit, same PDK pin
(`f6eeac7`), new DUT, trimmed detector, `typical`/27 °C/3.30 V, one local
unit, `--no-write`, nothing minted. Its figures are quoted from that PR.

| measurement | predecessor (ngspice-46, `c6d73a3`, untrimmed) | ngspice-46, `f6eeac7` (new DUT, trimmed; PR #1204) | this record (ngspice-47, `f6eeac7`, batch) |
|---|---|---|---|
| `phi_b` (ns) | 1.069 | 0.381 | 0.634 |
| `ferr` | 1.58e-4 | 6.1e-5 | 9.60e-5 |
| `p_tot` (mW) | 1.469 | 1.384 | 1.402 |
| `vctrl_avg` (V) | 2.16204 | 2.16186 | 2.16196 |

- The static phase moved 0.69 ns between the predecessor and that overlap and
  0.25 ns between the overlap and this record, at a corner whose phase is
  still moving (0.31 ns across this record's late window). The control voltage
  spans 0.18 mV across the three runs. All three round to 2.162 V.
- One corner, and the overlap differs from the predecessor in the trim as well
  as in the PDK and the DUT, so it separates nothing cleanly. It says the
  movement at this corner is not the simulator's alone; it attributes no
  other cell.

### Disposition of the lock-flag changes, static-phase crossings and criterion 3

Routed to **#1206**; no limit is changed.

- **The lock flag at six cells**, at the predecessor's 1.6 ns threshold.
  Four go `FAIL:lock` -> `PASS` because the flag now asserts -- `ff`/27 °C/3.63 V (6.9 nV -> 3.63 V), `fs`/−40 °C/
  3.30 V (0.615 -> 3.30 V), `typical`/−40 °C/3.63 V (2.924 -> 3.63 V),
  `typical`/125 °C/3.30 V (1.775 -> 3.30 V). Static phase at
  these four cells changed by at most 0.04 ns. The assertions coincide with
  the move from code 0 to the rule-selected trim. The PDK, simulator, host
  and DUT also changed, so these runs do not isolate the trim's contribution.
  Two cells go `PASS` -> `FAIL:phi` and lose the flag: `ss`/−40 °C/3.63 V
  (0.923 -> 1.899 ns) and `typical`/27 °C/3.63 V (−0.942 -> +1.943 ns).
- **Two cells enter the over-bound set at the ratified 1 ns bound and two
  leave.** 17 of 45 rows over it before and after, and DR-012's grading keeps
  its shape: **2 settled** (`ff`/27 °C/3.63 V 1.227 -> 1.244 ns and
  `typical`/−40 °C/3.63 V 1.049 -> 1.011 ns, the latter 0.814 -> 0.799 ns at
  the 36.8 µs hold) and **15 moving**. `ss`/27 °C/3.63 V (1.225 -> −0.720 ns)
  and `typical`/27 °C/3.30 V (1.069 -> 0.634 ns) leave it; the two cells above
  enter it, both **moving** -- 0.75 and 0.83 ns of phase travel across the
  late window, where DR-012 reads 0.1 ns as settled. What moved there is the
  UP/DN pulse-width skew (`wup` +0.98 and +1.87 ns, `wdn` +0.00 and −1.03 ns)
  while the control voltage moved 1 mV and the frequency error stayed inside
  ±2.6e-4. The predecessor passed both at its 1.6 ns threshold and so never
  escalated them; the re-run replays the frozen escalation set, so no longer
  hold exists for them at this pin.
- **Versus the trimmed subset `0f91a9b`**, at the ratified bound, three
  rows move: `ff`/27 °C/2.97 V `FAIL:phi` -> `PASS` at both holds (1.601 ->
  −0.037 ns at 12 µs, both sides moving; 1.027 -> 0.957 ns at 36.8 µs) and
  `typical`/−40 °C/3.63 V `PASS` -> `FAIL:phi` at 12 µs (0.982 -> 1.011 ns;
  inside the bound at 36.8 µs on both sides). At `ff`/27 °C/3.63 V, both
  DR-013 measurements used band 6. The subset measured a low flag at
  1.233 ns with effective code 3 (`confirmed`). The re-run measured an
  asserted flag at 1.244 ns with effective code 11 (`moved`). Only the
  re-run measures the crossing at code 11. The rule-selected band-5
  measurement remains open under DR-025.
- **Criterion 3 is unchanged** at matching longest holds (the `xend` profile,
  its windows ending at 81.9 µs): `ff`/125 °C and `typical`/27 °C
  `stays-locked`; `ss`/−40 °C `end-plateau-unsettled`, `ferr_end`
  −1.705e-3 -> −1.700e-3 against ±1e-3, the recovery DR-021 found about 8 µs
  short. The twelve phase probes through the step and the ramp agree within
  3.1 % and the control-node extremes within 0.005 %; the flag still does not
  recover on the high and end plateaus at any of the three corners.
- **Frequency, window and power.** Worst |ferr| 2.26e-4 -> 2.60e-4 of 1e-3;
  worst |fdev| 294 -> 243 ppm of 1000. Control window: 0 of 45 points outside
  0.9–2.7 V, 0 of 15 cells over the ratified 1.2 V Budget 2 (worst travel
  0.8461 -> 0.8464 V at `ss`/−40 °C), 9 of 15 over the superseded 0.6 V;
  tightest ripple-peak margin 53.3 -> 54.0 mV. Power 0.986–1.980 ->
  0.986–2.103 mW across the grid, under the 5 mW draft target everywhere. The
  worst cell is `ff`/125 °C/3.63 V on both sides (1.980 -> 2.103 mW, +6.2 %);
  the largest relative move is `typical`/−40 °C/3.63 V, down 15.3 %
  (1.940 -> 1.644 mW) as its `i_core` falls from 172 to 91 µA where the flag
  comes to assert. The
  power split's terms move while the total does not: at the nominal corner the
  quiescent share is 0.424 -> 0.370 mW and the dynamic 1.045 -> 1.032 mW; the
  largest single move is the core domain's dynamic current at 3.63 V,
  76.2 -> 39.9 µA (−47.6 %), offset by its quiescent term, 35.9 -> 55.3 µA.
  The 197 % relative figure in the table is on a quiescent term under 1 µA.

### Delta table

Reproduce with:

```bash
python3 sim/supply-sensitivity/testbench/repin_delta.py \
  --steady 20261221-111830-3550af2 --dyn 20261221-115030-2798f8d \
  --cal 20261221-105834-8299026 --markdown
```

`record_delta.py` cannot grade this pair -- the predecessors predate the
harness and were minted by `report.sh` in its own CSV shapes -- so this is its
job done on both sides' derived tables: the old side rebuilt by replaying the
frozen records' committed logs through the ported reductions, the new side
read from the successor records' committed CSVs. Both verdict words are
carried on the steady-state rows, at the threshold the full grid was judged at
(`verdict_frozen_phi`) and at today's ratified 1 ns bound (`verdict`), so
#394's threshold change is never read as a PDK effect. Everything from here to
the end of the section is that command's output.

**Steady-state grid, 45 base points vs `20260901-155456-46b92f8`** (45 shared point(s))

| measurement | limit | old min..max | new min..max | max abs delta | max rel delta % | worst corner |
|---|---|---|---|---|---|---|
| `fout_hz` | min=99.9e6, max=100.1e6 (abs(ferr_out) <= 1e-3) | 9.99826e+07..1.00015e+08 | 9.99854e+07..1.0002e+08 | 37400 | 0.03741 | `typical_27c_3.63v` |
| `fdev_ppm` | min=-1000, max=1000 ppm | -293.965..100 | -242.968..129.991 | 423.956 | 1550 | `ff_27c_2.97v` |
| `ferr` | min=-1e-3, max=1e-3 | -0.000200421..0.000225509 | -0.000142739..0.000259529 | 0.00045995 | 582.6 | `typical_-40c_3.63v` |
| `phi_b_s` | min=-1e-9, max=1e-9 (frozen: +-1.6e-9) | -9.42167e-10..2.13644e-09 | -7.19564e-10..2.16701e-09 | 2.88473e-09 | 306.2 | `typical_27c_3.63v` |
| `nmeas` | min=7.99, max=8.01 | 7.99961..8.00037 | 7.99913..8.00027 | 0.00078 | 0.00975 | `ss_125c_3.63v` |
| `lock_lvl_v` | min=0.9*VDD | 4.29893e-09..3.63 | 4.7346e-09..3.63 | 3.63 | 5.224e+10 | `ff_27c_3.63v` |
| `skew_s` | — | -9.33852e-10..2.10456e-09 | -7.1786e-10..2.11741e-09 | 2.82474e-09 | 302.5 | `typical_27c_3.63v` |
| `skew_spread_s` | — | 7.94e-13..7.403e-11 | 6.6e-14..7.781e-11 | 5.8062e-11 | 385.5 | `typical_-40c_2.97v` |
| `wup_s` | — | 1.53259e-09..3.97258e-09 | 1.53902e-09..3.97745e-09 | 1.87292e-09 | 111.2 | `typical_27c_3.63v` |
| `wdn_s` | — | 1.23265e-09..2.83726e-09 | 1.22965e-09..2.84536e-09 | 1.02684e-09 | 39.03 | `ss_27c_3.63v` |
| `vctrl_avg_v` | — | 0.9826..2.642 | 0.9826..2.643 | 0.001 | 0.04003 | `typical_27c_3.63v` |
| `vctrl_min_v` | min=0.9 (ripple peak) | 0.977795..2.64045 | 0.978095..2.64075 | 0.00198 | 0.07936 | `typical_27c_3.63v` |
| `vctrl_max_v` | max=2.7 (ripple peak) | 0.984569..2.64666 | 0.984389..2.64596 | 0.0007 | 0.02645 | `ss_-40c_3.63v` |
| `i_core_a` | — | -0.000172048..-7.23234e-05 | -0.000130931..-7.22707e-05 | 8.12536e-05 | 47.23 | `typical_-40c_3.63v` |
| `i_vco_a` | — | -0.00029805..-0.000152606 | -0.000298075..-0.000152663 | 2.01e-07 | 0.08987 | `ff_27c_3.30v` |
| `i_div_a` | — | -0.000150582..-0.000103673 | -0.000150446..-0.00010361 | 7.72e-07 | 0.5352 | `ff_27c_3.63v` |
| `p_tot_w` | max=0.005 W (5 mW draft target) | 0.00098629..0.00197976 | 0.000985912..0.00210341 | 0.000296323 | 15.27 | `typical_-40c_3.63v` |

**Independent steady-state limit crossings**

| corner | measurement | limit | old | new | old verdict | new verdict |
|---|---|---|---|---|---|---|
| `ff_27c_3.63v` | `lock_lvl_v` | >= 3.267 V | 6.94827e-09 | 3.63 | FAIL | PASS |
| `fs_-40c_3.30v` | `lock_lvl_v` | >= 2.97 V | 0.614661 | 3.3 | FAIL | PASS |
| `ss_-40c_3.63v` | `phi_b_s` | abs <= 1e-09 s (ratified) | 9.23221e-10 | 1.89856e-09 | PASS | FAIL |
| `ss_-40c_3.63v` | `lock_lvl_v` | >= 3.267 V | 3.63 | 5.27514e-09 | PASS | FAIL |
| `ss_-40c_3.63v` | `phi_b_s` | abs <= 1.6e-09 s (frozen) | 9.23221e-10 | 1.89856e-09 | PASS | FAIL |
| `ss_27c_3.63v` | `phi_b_s` | abs <= 1e-09 s (ratified) | 1.22512e-09 | -7.19564e-10 | FAIL | PASS |
| `typical_-40c_3.63v` | `lock_lvl_v` | >= 3.267 V | 2.92426 | 3.63 | FAIL | PASS |
| `typical_125c_3.30v` | `lock_lvl_v` | >= 2.97 V | 1.77531 | 3.3 | FAIL | PASS |
| `typical_27c_3.30v` | `phi_b_s` | abs <= 1e-09 s (ratified) | 1.06935e-09 | 6.34152e-10 | FAIL | PASS |
| `typical_27c_3.63v` | `phi_b_s` | abs <= 1e-09 s (ratified) | -9.42167e-10 | 1.94256e-09 | PASS | FAIL |
| `typical_27c_3.63v` | `lock_lvl_v` | >= 3.267 V | 3.63 | 6.173e-09 | PASS | FAIL |
| `typical_27c_3.63v` | `phi_b_s` | abs <= 1.6e-09 s (frozen) | -9.42167e-10 | 1.94256e-09 | PASS | FAIL |

**Power split vs the same record** (9 shared point(s))

| measurement | limit | old min..max | new min..max | max abs delta | max rel delta % | worst corner |
|---|---|---|---|---|---|---|
| `i_at_100mhz_a` | — | 7.53044e-05..0.000254344 | 7.45952e-05..0.000254519 | 2.02372e-05 | 19.53 | `3.30v_core` |
| `i_at_50mhz_a` | — | 5.42579e-05..0.000155707 | 5.4275e-05..0.000155807 | 1.85988e-05 | 20.45 | `3.30v_core` |
| `i_quiescent_a` | — | -2.318e-07..7.8298e-05 | -7.44e-08..6.47638e-05 | 1.94353e-05 | 197.4 | `3.63v_div` |
| `i_dynamic_a` | — | 1.34734e-05..0.000197274 | 9.8314e-06..0.000197424 | 3.62578e-05 | 47.61 | `3.63v_core` |
| `p_quiescent_w` | — | -7.6494e-07..0.000258383 | -2.4552e-07..0.000207255 | 7.055e-05 | 197.4 | `3.63v_div` |
| `p_dynamic_w` | — | 4.0016e-05..0.000716105 | 2.91993e-05..0.000716649 | 0.000131616 | 47.61 | `3.63v_core` |

**Control-voltage window vs the same record** (15 shared point(s))

| measurement | limit | old min..max | new min..max | max abs delta | max rel delta % | worst corner |
|---|---|---|---|---|---|---|
| `travel_v` | max=1.2 (Budget 2, DR-037; superseded 0.6 reported) | 0.3853..0.8461 | 0.3853..0.8464 | 0.0011 | 0.1575 | `typical_27c` |
| `dvctrl_dvdd` | — | 0.5837..1.282 | 0.5837..1.282 | 0.002 | 0.189 | `typical_27c` |
| `ripple_min_v` | — | 0.9778..1.839 | 0.9781..1.839 | 0.001 | 0.0625 | `ss_27c` |
| `ripple_max_v` | — | 1.4..2.647 | 1.399..2.646 | 0.001 | 0.07143 | `ff_27c` |
| `margin_mv` | — | 53.3..552.8 | 54..552.9 | 0.7 | 1.313 | `ss_-40c` |
| `fdev_hi_ppm` | min=-1000, max=1000 ppm | -293.965..100 | -242.968..129.991 | 423.956 | 886.7 | `ss_27c` |

**The trimmed subset's ten points vs `20260920-180604-0f91a9b`** (10 shared point(s))

| measurement | limit | old min..max | new min..max | max abs delta | max rel delta % | worst corner |
|---|---|---|---|---|---|---|
| `fout_hz` | min=99.9e6, max=100.1e6 (abs(ferr_out) <= 1e-3) | 9.9991e+07..1.00003e+08 | 9.99909e+07..1.00006e+08 | 6300 | 0.0063 | `ff_27c_2.97v (base)` |
| `fdev_ppm` | min=-1000, max=1000 ppm | -99.999..19.9998 | -100.999..61.0001 | 62.9994 | 315 | `ff_27c_2.97v (base)` |
| `ferr` | min=-1e-3, max=1e-3 | -7.41293e-05..8.18812e-05 | -7.79779e-05..2.61603e-05 | 0.000159859 | 303 | `ff_27c_2.97v (x368)` |
| `phi_b_s` | min=-1e-9, max=1e-9 | 2.32826e-11..1.60097e-09 | -3.7383e-11..1.24364e-09 | 1.63835e-09 | 102.3 | `ff_27c_2.97v (base)` |
| `nmeas` | min=7.99, max=8.01 | 7.99981..8.00018 | 7.99991..8.00022 | 0.00041 | 0.005125 | `ff_27c_2.97v (base)` |
| `lock_lvl_v` | min=0.9*VDD | 5.26619e-09..3.63 | 2.97..3.63 | 3.63 | 5.64e+10 | `ff_27c_2.97v (base)` |
| `skew_s` | — | 1.13015e-11..1.56983e-09 | -5.48766e-11..1.22479e-09 | 1.62471e-09 | 103.5 | `ff_27c_2.97v (base)` |
| `skew_spread_s` | — | 5.8e-13..4.091e-11 | 6.6e-14..3.5646e-11 | 1.3812e-11 | 422.4 | `ff_27c_3.30v (x368)` |
| `wup_s` | — | 1.54396e-09..3.22176e-09 | 1.53902e-09..2.64016e-09 | 1.58296e-09 | 49.13 | `ff_27c_2.97v (base)` |
| `wdn_s` | — | 1.40199e-09..1.69778e-09 | 1.4152e-09..1.70484e-09 | 7.015e-11 | 4.305 | `ff_27c_2.97v (base)` |
| `vctrl_avg_v` | — | 0.9887..1.476 | 0.9887..1.476 | 0 | 0 | `typical_-40c_3.63v (x368)` |
| `vctrl_min_v` | min=0.9 (ripple peak) | 0.984091..1.47126 | 0.984108..1.47123 | 0.00098 | 0.09728 | `ff_27c_2.97v (base)` |
| `vctrl_max_v` | max=2.7 (ripple peak) | 0.990642..1.47878 | 0.990649..1.4788 | 0.00092 | 0.0907 | `ff_27c_2.97v (base)` |
| `i_core_a` | — | -9.71402e-05..-7.61728e-05 | -9.65922e-05..-7.30531e-05 | 1.19117e-05 | 14.02 | `ff_27c_2.97v (base)` |
| `i_vco_a` | — | -0.000258864..-0.00015824 | -0.000258518..-0.00015826 | 3.46e-07 | 0.1337 | `ff_27c_3.63v (base)` |
| `i_div_a` | — | -0.000144589..-0.000104737 | -0.000145024..-0.000104634 | 5.75e-07 | 0.513 | `ff_27c_2.97v (x368)` |
| `p_tot_w` | max=0.005 W (5 mW draft target) | 0.00101937..0.00181715 | 0.00101936..0.00181549 | 3.53807e-05 | 3.086 | `ff_27c_2.97v (base)` |

**Independent steady-state limit crossings**

| corner | measurement | limit | old | new | old verdict | new verdict |
|---|---|---|---|---|---|---|
| `ff_27c_2.97v (base)` | `phi_b_s` | abs <= 1e-09 s (ratified) | 1.60097e-09 | -3.7383e-11 | FAIL | PASS |
| `ff_27c_2.97v (base)` | `lock_lvl_v` | >= 2.673 V | 5.26619e-09 | 2.97 | FAIL | PASS |
| `ff_27c_2.97v (x368)` | `phi_b_s` | abs <= 1e-09 s (ratified) | 1.0267e-09 | 9.57135e-10 | FAIL | PASS |
| `ff_27c_3.63v (base)` | `lock_lvl_v` | >= 3.267 V | 6.94917e-09 | 3.63 | FAIL | PASS |
| `typical_-40c_3.63v (base)` | `phi_b_s` | abs <= 1e-09 s (ratified) | 9.81921e-10 | 1.01106e-09 | PASS | FAIL |

**Step/ramp, matching longest holds vs the same record** (3 shared point(s))

| measurement | limit | old min..max | new min..max | max abs delta | max rel delta % | worst corner |
|---|---|---|---|---|---|---|
| `phi01` | — | 1.37369e-09..2.41573e-09 | 1.38244e-09..2.41223e-09 | 1.577e-11 | 1.06 | `typical_27c` |
| `phi02` | — | 1.11118e-09..1.96728e-09 | 1.14564e-09..1.97548e-09 | 3.446e-11 | 3.101 | `ss_-40c` |
| `phi03` | — | 3.24016e-08..4.47544e-08 | 3.24052e-08..4.4799e-08 | 4.46e-11 | 0.09966 | `ss_-40c` |
| `phi04` | — | -2.58263e-08..8.46236e-09 | -2.5824e-08..8.48658e-09 | 2.422e-11 | 0.2862 | `ss_-40c` |
| `phi05` | — | -3.23399e-08..-4.06439e-09 | -3.23331e-08..-4.05766e-09 | 6.8e-12 | 0.1656 | `ss_-40c` |
| `phi06` | — | -3.84522e-08..3.31506e-08 | -3.84524e-08..3.31535e-08 | 2.9e-12 | 0.008748 | `ff_125c` |
| `phi07` | — | 2.18459e-09..3.21056e-09 | 2.16419e-09..3.20328e-09 | 2.04e-11 | 0.9338 | `ff_125c` |
| `phi08` | — | 1.55889e-09..2.29808e-09 | 1.55212e-09..2.28436e-09 | 2.265e-11 | 1.201 | `typical_27c` |
| `phi09` | — | -3.19759e-08..3.84002e-08 | -3.19593e-08..3.83794e-08 | 2.08e-11 | 0.05417 | `typical_27c` |
| `phi10` | — | 7.81689e-09..2.75096e-08 | 7.80362e-09..2.75408e-08 | 3.12e-11 | 0.1698 | `ss_-40c` |
| `phi11` | — | -1.85685e-08..-3.21549e-09 | -1.85587e-08..-3.25526e-09 | 3.977e-11 | 1.237 | `ff_125c` |
| `phi12` | — | -1.31141e-08..-2.20692e-09 | -1.31177e-08..-2.22107e-09 | 1.896e-11 | 0.6412 | `ff_125c` |
| `ferr_lo` | min=-1e-3, max=1e-3 | 0.000164073..0.000280286 | 0.000148002..0.000272966 | 1.6071e-05 | 9.795 | `ss_-40c` |
| `ferr_hi` | min=-1e-3, max=1e-3 | 0.000195533..0.000285148 | 0.000191273..0.000287162 | 4.26e-06 | 2.179 | `ff_125c` |
| `ferr_end` | min=-1e-3, max=1e-3 | -0.00170451..-0.000315178 | -0.00170031..-0.000323182 | 8.004e-06 | 2.54 | `ff_125c` |
| `fout_lo` | — | 1.00016e+08..1.0003e+08 | 1.00016e+08..1.00031e+08 | 2000 | 0.002 | `typical_27c` |
| `fout_hi` | — | 1.00021e+08..1.00028e+08 | 1.0002e+08..1.00029e+08 | 1000 | 0.0009998 | `ff_125c` |
| `fout_end` | — | 9.98215e+07..9.99691e+07 | 9.98217e+07..9.99661e+07 | 3000 | 0.003001 | `ff_125c` |
| `fout_s` | — | 8.64817e+07..9.01034e+07 | 8.64714e+07..9.01058e+07 | 10300 | 0.01191 | `ss_-40c` |
| `fout_r` | — | 1.01456e+08..1.02394e+08 | 1.01465e+08..1.02393e+08 | 9000 | 0.008871 | `ff_125c` |
| `vc_lo` | — | 2.0236..2.22706 | 2.02357..2.22702 | 4e-05 | 0.001796 | `ss_-40c` |
| `vc_hi` | — | 2.29569..2.64282 | 2.2957..2.64284 | 2e-05 | 0.0008004 | `typical_27c` |
| `vc_end` | — | 1.73194..1.79818 | 1.73192..1.79821 | 3e-05 | 0.001668 | `typical_27c` |
| `vc_smax` | — | 2.33306..2.67807 | 2.33305..2.67812 | 5e-05 | 0.001867 | `ss_-40c` |
| `vc_smin` | — | 2.02293..2.22703 | 2.02285..2.22704 | 0.0001 | 0.004626 | `typical_27c` |
| `vc_rmax` | — | 2.29937..2.64534 | 2.29937..2.64533 | 8e-05 | 0.003197 | `typical_27c` |
| `vc_rmin` | — | 1.77351..2.22469 | 1.77349..2.22465 | 4e-05 | 0.001798 | `ss_-40c` |
| `vc_all_max` | — | 2.33306..2.67863 | 2.33305..2.67859 | 4e-05 | 0.001493 | `ss_-40c` |
| `vc_all_min` | — | 1.69822..1.76561 | 1.69822..1.76568 | 7e-05 | 0.003965 | `typical_27c` |
| `lock_lo` | — | 5.42204e-09..0.490493 | 5.15264e-07..0.949795 | 0.949795 | 1.752e+10 | `typical_27c` |
| `lock_stp` | — | 8.20635e-07..0.0773116 | 8.20666e-07..0.0773807 | 0.0002828 | 0.3668 | `typical_27c` |
| `lock_hi` | — | 5.25696e-09..5.56397e-07 | 5.24771e-09..5.56344e-07 | 5.3e-11 | 0.176 | `ss_-40c` |
| `lock_rmp` | — | -4.0759e-07..3.89557e-08 | -4.07573e-07..0.304537 | 0.304537 | 7.818e+08 | `ff_125c` |
| `lock_end` | — | 4.46142e-09..4.85595e-07 | 4.46246e-09..4.85737e-07 | 1.42e-10 | 0.36 | `typical_27c` |
| `lock_min` | — | -0.148792..-0.000167656 | -0.143924..-0.00139869 | 0.139799 | 734.3 | `ff_125c` |
| `i_core_lo` | — | -0.000121007..-9.15379e-05 | -0.00014645..-9.64147e-05 | 5.16718e-05 | 54.52 | `typical_27c` |
| `i_vco_lo` | — | -0.000260976..-0.000186887 | -0.00026093..-0.000186895 | 1.46e-07 | 0.06695 | `typical_27c` |
| `i_div_lo` | — | -0.000134007..-0.000118108 | -0.000133848..-0.000117896 | 2.12e-07 | 0.1795 | `ss_-40c` |
| `i_core_hi` | — | -9.6737e-05..-8.52193e-05 | -0.000110311..-8.56759e-05 | 1.3574e-05 | 14.03 | `ff_125c` |
| `i_vco_hi` | — | -0.000298559..-0.000222442 | -0.000298449..-0.000222473 | 1.34e-07 | 0.05265 | `typical_27c` |
| `i_div_hi` | — | -0.000150961..-0.000133388 | -0.000151028..-0.000133328 | 8.5e-08 | 0.06105 | `typical_27c` |
| `i_core_end` | — | -8.67935e-05..-8.03904e-05 | -9.11739e-05..-8.07002e-05 | 4.3804e-06 | 5.047 | `ff_125c` |
| `i_vco_end` | — | -0.000224832..-0.000152488 | -0.000224874..-0.000152412 | 7.6e-08 | 0.04984 | `ss_-40c` |
| `i_div_end` | — | -0.000117681..-0.000103543 | -0.000117622..-0.000103575 | 1.72e-07 | 0.1589 | `typical_27c` |

**Independent step/ramp plateau crossings**

None.

**Steady-state verdict flips at the frozen phase bound**

| corner | old verdict | new verdict | new at ratified bound |
|---|---|---|---|
| `ff_27c_3.63v` | FAIL:lock | PASS | FAIL:phi |
| `fs_-40c_3.30v` | FAIL:lock | PASS | FAIL:phi |
| `ss_-40c_3.63v` | PASS | FAIL:phi | FAIL:phi |
| `typical_-40c_3.63v` | FAIL:lock | PASS | FAIL:phi |
| `typical_125c_3.30v` | FAIL:lock | PASS | FAIL:phi |
| `typical_27c_3.63v` | PASS | FAIL:phi | FAIL:phi |

**Steady-state verdict flips at the ratified phase bound**

| corner | old verdict | new verdict |
|---|---|---|
| `ss_-40c_3.63v` | PASS | FAIL:phi |
| `ss_27c_3.63v` | FAIL:phi | PASS |
| `typical_27c_3.30v` | FAIL:phi | PASS |
| `typical_27c_3.63v` | PASS | FAIL:phi |

**Trimmed-subset verdict flips at its ratified 1 ns phase bound**

| corner | old verdict | new verdict |
|---|---|---|
| `ff_27c_2.97v (base)` | FAIL:phi | PASS |
| `ff_27c_2.97v (x368)` | FAIL:phi | PASS |
| `typical_-40c_3.63v (base)` | PASS | FAIL:phi |

**Control-window changes (inside_window)**

None.

**Ratified Budget 2 changes (budget2_over)**

None.

**DR-013 crossing verdict flips at matching effective trim codes**

None.

**Step/ramp verdict flips at matching longest holds**

None.

**Control-window cells with incomplete evidence**

None.

**DR-013 corners without comparable crossing evidence**

| corner and hold | old effective code | old evidence | new effective code | new evidence |
|---|---|---|---|---|
| `ff_27c_3.63v (base)` | 3 | confirmed | 11 | moved |

**Step/ramp corners without comparable longest-hold evidence**

None.

## `pll-top-smoke`

The [seven-check comparison](pll-top-smoke/records/20261120-025417-fe7841e.md) covers the
entire original smoke bench at 27 °C and 3.30 V. All seven checks pass on
both pins using ngspice-42 and the same frozen PLL assembly. The record
also grades the late static phase against the ratified 1 ns bound.

## `loop-dynamics`

Disposition: **provenance verified, no replay needed.** The successor record
[`20261111-092132-343bafa`](loop-dynamics/records/20261111-092132-343bafa.md)
already exists on `main` — 99/99 batch points under open_pdks `f6eeac7`,
`Supersedes: 20260731-202550-82af5a9` — but its Environment provenance lists
the executing simulator as *unattributed* for all 99 points, which is why this
campaign stayed open. The archive of the batch fleet's job outputs answers it.

### What the archived worker job metadata says

Every batch job's `outputs/ngspice.env` (written by the job contract,
`sim/harness/batch.py`) carries the executing binary's own banner, the
resolved PDK's `SOURCES` stamp, the image manifest and the instance's
hostname; `outputs/ngspice.log` is the deck stdout the harness published.
Matching those archives to the committed evidence:

- **99 of 99 committed corner logs byte-match an archived fleet job** — the
  `outputs/ngspice.log` of exactly one 2026-11-11 job per corner is
  sha256-identical to `corners/20261111-092132-343bafa/<corner_id>.log`.
  The recovered mapping is committed as
  [`executing-simulator-provenance.csv`](loop-dynamics/corners/20261111-092132-343bafa/executing-simulator-provenance.csv)
  and asserted by `sim/tests/test_repin_deltas_closed_loop.py`.
- **Executing simulator: ngspice-46 on all 99 points** (the banner in every
  job's `ngspice.env`; simulator init sha256 `d6efd5b2…`, the single value
  the record already states). Same major version as the baseline
  `20260731-202550-82af5a9` (ngspice-46, Darwin arm64, pinned-local), so the
  DR-039 hazard of a batch ngspice-47 number superseding an ngspice-46 one
  does not arise here; the remaining host/OS delta is exactly what the
  record's own `baseline_comparison` pilot gate grades — 95 rows, zero
  failing, PILOT GATE = GO.
- **PDK stamp: `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` on all
  99 points**, resolved at `/opt/pdk/gf180mcuD` — the re-pinned revision
  this issue requires, on image `ami-095c25ae241a4d360` (manifest
  `built_at 2026-11-06T02:46:10Z`, `tools.ngspice ngspice-46`), uniform
  across the grid.
- The 99 executing hosts in the CSV are exactly the record's 99 named
  `ip-*` execution hosts. Nine `rtyp-mtyp-*` filter points additionally
  have earlier archived executions (2026-11-06, 2026-11-08 — the pilot
  days) whose logs are byte-identical to the committed ones, on the same
  image; they are listed in the CSV's `prior_byte_identical_jobs` column.

Method note for re-verification: the job archive is addressed by job id
under the worker-exported batch configuration (`KLT_BATCH_PROVISION_SCRIPT`
env file: bucket, region, `jobs/` prefix); job ids are
`gf180-pll-sim-<corner-run-id>-<hex8>`. The per-job facts above come from
the archived `ngspice.env`/`ngspice.host`/`status.json`; the byte-match is
recomputable from the committed CSV's sha256 column alone.

### Delta table

The old-vs-new comparison for this campaign is the record's own ratified
pilot gate (every metric against the baseline with the ratified tolerance,
none loosened): see
[`baseline_comparison.csv`](loop-dynamics/corners/20261111-092132-343bafa/baseline_comparison.csv)
(95 metrics, failing rows: none, verdicts unchanged — the `s10 verdict` row
is the identical text on both sides: **Overall: PASS on the contracted
operating space, FAIL off it**, i.e. the conditional PASS
`sim/CHARACTERIZATION.md` records, only when the Icp trim-code rule is
followed — not an unqualified pass). No generated `record_delta.py` table is
printed for this pair: the predecessor predates the harness's graded-table
record format, so there are no overlapping graded measurements to tabulate
(0 graded rows).
