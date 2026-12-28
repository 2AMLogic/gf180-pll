# Curated-deck LVS on `divider_chain` (issue #1217)

`klt lvs` envelope for `divider_chain` on the curated extraction deck
(`deck: gf180mcu`), following the #930 / #945 request format. Single-unit
local run; no corner grid, no simulator. No layout or netlist change.

**Verdict: `status: match`, `error_count: 0`**: 215/215 nets and 452/452
devices matched.

## Inputs

| Input | sha256 |
|---|---|
| Layout `../divider_chain.gds` (top `divider_chain`) | `bb5d78a0f80130bd8fbcc766b0e71d07493c7d0e5c92edf549044f66a7704404` |
| Reference `../divider_chain.spice`, referenced in place | `c167dabb0cc31be1def3c31ee37f2a56fe85543b5d59ac47fca577041459ac7a` |

The reference is one flat `.subckt` with 17 terminals and 452 `M` cards
(226 `nfet_03v3` + 226 `pfet_03v3`). Request (`lvs-request.json`):
`poly_res: "3k"`, `reference.form: "subckt-call"`, `combine_devices: true`.
No `hints`, tolerance or parameter exclusions.

The GDS digest is also the one named by the clean ERC envelope in
`../erc-antenna-20261120/erc-report.json`, so both halves describe the same
layout.

## Tool and deck versions

| | |
|---|---|
| klt | `0.9.2` (commit `046ba74652fc096bd97071fc3237f7159dd40183`), the version CI pins |
| KLayout | `0.30.12`, the engine this klt build was tested against (`klayout_version_mismatch: false`). It is not the 0.28.16 pin of the foundry-deck flow. |
| Deck | `gf180mcu`, `sha256:c3f2cce49000857a3a71cb65203aabf0eb27cd0ee6b1c60e29792355c455c4b1`, `released: true` |
| Deck options | `poly_res: 3k` (explicit), `metal_top: 9K` and `mim_cap: cap_mim_2f0_m4m5_noshield` (defaults) |

```
$ K="uvx --from klayout-tools==0.9.2 --with klayout==0.30.12 klt"
$ $K lvs --format json lvs-request.json > lvs-report.json     # exit 0
```

## Result

| Count | Layout | Reference | Matched |
|---|---|---|---|
| Nets | 215 | 215 | 215 |
| Devices | 452 | 452 | 452 |
| Pins | 71 | 17 | 71 |

The pin row does not read "17 of 17". The reference declares 17 terminals,
while the extraction promotes every named layout net to a pin: 71 of the 215
nets are named, the other 144 are anonymous, and `matched` follows the layout
side. `../../pfd-cp-layout/klt-curated-945/RECORD.md` describes the same
behaviour.

- **One warning** (`mismatch_count: 1`, `error_count: 0`): `topology`, device
  class `bjt` has no counterpart, and no device of that class was extracted on
  either side. The report itself says it is not a real topology mismatch.
- `body_verification.status: verified`, no findings.
- `device_parameter_coverage` is empty; there are no resistors or capacitors.
- `power_connectivity: unchecked` by design: that check applies to the
  signal-only `gate-level-verilog` form. The SPICE reference carries its own
  supply pins and nets, which take part in the ordinary compare.

## `klt lvs --check`

Run from this directory, quoted verbatim:

```
$ $K lvs --check lvs-report.json
report: lvs-report.json
status: match
  [OK] environment.layout_sha256
  [OK] environment.reference_sha256
  [OK] provenance.deck.content_hash
                                           # exit 0

$ $K lvs --check lvs-report.json --rerun
report: lvs-report.json
status: match
                                           # exit 0
```

The `status: match` printed by `--check` says the report is consistent with its
inputs (and, with `--rerun`, with a fresh compare). It is not the LVS verdict:
the control report below, whose verdict is `mismatch`, also passes `--check`
with `status: match`. Already filed as 2AMLogic/klayout-tools#11112.

## Negative control

`control/reference-altered.spice` is a copy of the reference with one gate
connection changed (the committed reference is untouched):

```
19c19
< M_XD0_XN3_MPA XD0_SB MI0 VDD_DIV VDD_DIV pfet_03v3 L=0.28u W=2.5u
---
> M_XD0_XN3_MPA XD0_SB MO0 VDD_DIV VDD_DIV pfet_03v3 L=0.28u W=2.5u
```

`control/lvs-request.json` is the same request with only the two input paths
changed.

```
$ cd control && $K lvs --format json lvs-request.json > lvs-report.json   # exit 3
```

**`status: mismatch`, `error_count: 3`** (`mismatch_count: 4`):
`device.property` (`w_um` 2.5 vs 5.0 on `_XD0_XN3_MPA`),
`device.unmatched` (one layout `pfet`), `topology` on net `XD0_SB`, plus the
same `bjt` warning. Nets matched drop to 211/215 and devices to 450; the
reference side counts 451 devices because, with its gate moved, the altered
card combines with another one under `combine_devices`.

## Scope

- This establishes net correspondence and a 1:1 device pairing with MOS `L`/`W`
  compared, no tolerance.
- MOS diffusion parasitics (`ad`/`as`/`pd`/`ps`/`nrd`/`nrs`) are not compared,
  and the report does not disclose that.
- The foundry-deck results (`../lvs-clean/`, `../lvs-combine-f6eeac7/`) are
  unchanged.
- It does not establish that T1 item 11 is met. Nothing is cited in
  `signoff/block-manifest.json`, which grades the top-level block.

## Files

| File | What |
|---|---|
| `lvs-request.json` | the request |
| `lvs-report.json` | `klt lvs --format json` output, `status: match` |
| `control/reference-altered.spice` | altered reference for the negative control |
| `control/lvs-request.json` | control request |
| `control/lvs-report.json` | control output, `status: mismatch` |
