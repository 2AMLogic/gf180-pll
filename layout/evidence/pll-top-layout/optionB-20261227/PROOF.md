# Option-B `pll_top`: the stock variant-D DRC and LVS of the re-assembled top level (issue #753)

`pll_top.gds` was re-assembled with DR-042's ratified loop filter -- C2 drawn
as the option-B `cap_mim_2f0_m4m5_noshield`, between Metal4 and Metal5 --
in place of DR-006's option-A device, and run through the foundry gf180mcuD
decks unmodified. This directory is that run. The parent record
([`../PROOF.md`](../PROOF.md)) covers the option-A assembly. Its 2026-10-09
update records the VCO decap regeneration. The VCO tap strap subsequently
changed the option-A stream in `389cf07d` before the option-B reassembly.

**Verdict in one line:** on the stock variant-D decks the re-assembled
`pll_top` is **DRC-clean (0 violations; the option-A assembly's one violation,
`MIMTM.3` on the loop filter's C2, is gone)** and **LVS-matched** against a
flat reference composed from the five blocks' own references
(`Netlists match.`); both runs are on KLayout **0.30.12, not the 0.28.16 pin**,
which is not obtainable where this ran, so neither verdict is citable as a
T1 item 3/4 result until it is reproduced on the pin (DR-042 Decision 5). The
post-layout extraction and simulation (#18) were not run.

## What changed from the committed (option-A) assembly

| | option-A assembly (`../PROOF.md`) | option-B assembly (this record) |
|---|---|---|
| Loop filter C2 | `cap_mim_2f0_m2m3_noshield`: FuseTop under Metal3, 1604 Via2 | `cap_mim_2f0_m4m5_noshield`: FuseTop under Metal5, 1604 Via4 |
| `loop_filter` block copy | `evidence/loop-filter-layout/loop_filter.gds` (`--mim-option A`) | `evidence/loop-filter-optionB-variantD/loop_filter.gds` (the generator's default) |
| Foundry DRC, variant D | 1 violation, `MIMTM.3`, in the historical option-A run | **0 violations** |
| Foundry LVS | not run | **match** against `pll_top.spice` (this directory) |
| `pll_top.gds` sha256 | `fbe4001364aa586f6bdbf1babe85cbb4d40d8fbf4560b899ee158d7f5f12b11c` (immediate predecessor) | `90105c99b07a863d1cb9cc37a1a7b5347c3e21c8a8cbbeb8bb0e9cf430198261` |

The 2026-10-09 option-A stream recorded in `../PROOF.md` hashes to
`111d9ae0760bfc5bbd31b964360ceb2890700cb3b25aea58e9f454d042d3ddeb`.

The option-B filter has the same footprint as the option-A one (219.9 x 184.6
um), so nothing else moved: the boundary, every placement, every track and 47
of the 48 port accesses match the immediate predecessor. The
`loop_filter.VCTRL` access moved from (922.23, 113.055) to (922.27, 112.925) um,
0.13 um along the VCTRL stub's Metal2. The `VCTRL` pin moved with it.
Top-level shape counts are unchanged: 59 Metal4, 59 Metal5, 57 Via3, 116
Via4 and 36 pin labels on Metal5 (`81/10`), top cell only.

## Generator changes this needed

* **`assemble.py`**: `BLOCKS` places the option-B filter (no `--mim-option A`;
  the committed copy is the one `loop-filter-optionB-variantD/`'s block-level
  DRC/LVS record was made on). The option-A loop filter stays reproducible
  through its own `harness/reproduce.py` registration.
* **`extract.py`**: the MIM's top via is split at FuseTop by the metal the
  plate sits under -- Via2 under Metal3 (option A, as before), Via4 under
  Metal5 (option B) -- so the option-B plates read as two nets, as the deck's
  own `top_via_cap` split does. Without it, a correct layout reads `VCTRL`
  shorted to `VSS`.
* **`access.py`**: the router treats every block's Metal4/Metal5/Via3/Via4
  as obstacles (the option-B filter is the one block that draws them): the
  Metal4 pad and its Via4 clear the block's shapes, and a column that would
  come within 1 um of a block Metal5 shape is refused. The parent record's
  "no block draws either layer" is no longer true; this is what replaces it.
  `layout/tests/test_pll_top_assembly.py` pins all three: the option-B
  drawing, a Via4 bridging the plates outside FuseTop as a short, and a block
  Metal5 shape under a port's column as a refused assembly.

## Foundry DRC

```
python3 layout/run_pv.py drc layout/evidence/pll-top-layout/pll_top.gds --top pll_top \
    --run-dir layout/evidence/pll-top-layout/optionB-20261227/drc-variant-D --offgrid
```

| Item | Value |
|---|---|
| Deck switches (from `drc-variant-D/drc.stdout.log`) | variant D, 5LM, METAL_TOP 11K, MIM option **B**, deep mode, off-grid checks on; every rule table the deck selects (`Selected decks:` lists all, including `mim_b`, `metal4`, `metal5`, `metaltop`, the `V3.*`/`V4.*` via tables, `pres`, `sab`); density and antenna off (the deck's defaults, not run) |
| Design area the deck reports | 407,776.24 um^2 |
| Exit | 0 |
| Result | **`DRC RESULT: SUCCESS (0 violations)`**; `pll_top.lyrdb` carries 0 items |

`MIMTM.3` was "MiM bottom plate overlap of top plate" with the bottom plate
taken as Metal4: an option-A device on the option-B deck. With C2 drawn as the
option-B device the rule is satisfied, and no other rule fires -- the deck's
FEOL rules over every block, every metal and via rule including the top-level
Metal4/Metal5/Via3/Via4 and the loop filter's new Metal4/Metal5/Via3/Via4, and
the off-grid checks. Rule coverage is evidenced by the deck configuration
above and the layer census below, not by a clean report listing rules.

## Foundry LVS

```
python3 -m pll_top.top_level.reference --outdir layout/evidence/pll-top-layout/optionB-20261227
python3 layout/run_pv.py lvs layout/evidence/pll-top-layout/pll_top.gds \
    layout/evidence/pll-top-layout/optionB-20261227/pll_top.spice --top pll_top \
    --run-dir layout/evidence/pll-top-layout/optionB-20261227/lvs-variant-D
```

| Item | Value |
|---|---|
| Deck switches (from `lvs-variant-D/lvs.stdout.log`) | `SIMPLIFY option: false`, `COMBINE option: true`, deep mode, METAL_TOP 11K, METAL_STACK 5LM, POLY_RES 3k, MIM Option **B**; `--lvs-sub VSS` (the harness default) |
| Reference | `pll_top.spice`, 809 cards (799 `M`, 7 `R`, 3 `C`), composed by `layout/pll_top/top_level/reference.py` |
| Extracted | `lvs-variant-D/pll_top.cir`: 799 `M$`, 4 `R$`, 3 `C$`; the loop filter's four series `ppolyf_u` come out as one 428 um resistor (`R$534`, the deck's `COMBINE`), the VCO's three `ppolyf_u_3k` as themselves |
| The MIM | extracted as `C$538 VCTRL GND_VCO\|VSS cap_mim_2f0fF A=985.96P P=125.6U` -- the 31.4 x 31.4 um plate, on `VCTRL` and the deck's one substrate node |
| Exit | 0 |
| Result | **`INFO : Congratulations! Netlists match.`** (7.2 s) |

**The reference.** `reference.py` composes the flat `pll_top` reference from
the five blocks' own `reference_netlist()` outputs, with the wiring read from
`design/netlist/pll_top.spice` and three disclosed rules: the substrate merge
(`GND_VCO` -> `VSS`; the deck models one p-substrate node), path-qualified
internal names, and -- new here -- the loop filter's MIM option **read from
`assemble.BLOCKS`**, so the reference's C2 is the device the assembly draws.
The module was first written in PR #981 (head `09260d23`) against the option-A
assembly, which pinned `mim_option="A"` and named this re-assembly as #753's;
this is that port. One token was added to its model set: `cap_mim_2f0fF`, the
class the pinned runset extracts every 2 fF/um^2 MIM as, which the option-B
loop-filter reference names for C2 (`devices.MIM_LVS_MODELS`, PR #1157).

**Why the option-A assembly could not have matched.** PR #981's first
top-level run (not on `main`) found the option-A C2 invisible to the
variant-D deck: under `MIM Option selected: B` the Metal2/Metal3 device does
not extract as a device at all. With C2 drawn option-B it extracts, as the
card above shows, and the comparison matches.

## Connectivity from the exported GDS (`netcheck.py`)

`python3 -m pll_top.top_level.assemble --outdir evidence/pll-top-layout --check`
(from `layout/`) prints, for the committed file:

```
pll_top netcheck: OK (362 labels, 39 top-level nets, 38 chip nets reaching a block pin)
  star VDD: 2 branch(es): lock_detector, pfd_cp
  star VSS: 4 branch(es): loop_filter, lock_detector, pfd_cp, divider_chain
```

The same checks as the parent record: differential connectivity (no short, no
open, every pin labelled), the pin walk over every net the top level touches,
the `VDD`/`VSS` star, and the keep-outs (15 um around the VCO, 3 um around the
MIM top plate). `layout/tests/test_pll_top_assembly.py` runs them on the
committed GDS and on fresh builds with the negative controls listed above.

## Layer census

The committed file's own `layer_indexes()`:
`{21/0, 22/0, 30/0, 31/0, 32/0, 33/0, 34/0, 34/10, 35/0, 36/0, 36/10, 38/0, 40/0, 41/0, 42/0, 46/0, 49/0, 62/0, 75/0, 81/0, 81/10, 110/5, 117/5, 117/10, 166/5, 204/0}`.
Both streams already use `46/0` (Metal4) and `41/0` (Via4) in top-level
routing. The change is inside the `loop_filter` cell, which gains 3 Metal4
and 3 Metal5 shapes, 5 Via3 and 1604 Via4. Its one FuseTop polygon sits at
(187.6, 122.0)-(219.0, 153.4) um. `klt cells` / `klt stats` agree on the
hierarchy (six cells, one top) and the bounding box (`klt-cells.txt`,
`klt-stats.txt`).

## Area

Unchanged from the parent record: bounding box (0, -21.0)-(1317.66, 288.47) um
= 1317.66 x 309.47 um = 407,776.2 um^2 (0.4078 mm^2), block bounding boxes
193,957.6 um^2, overhead x2.103 -- still over the ratified <= 0.30 mm^2 row
(#758). The device decision does not move the area row.

## Provenance

| Item | Value |
|---|---|
| `pll_top.gds` sha256 | `90105c99b07a863d1cb9cc37a1a7b5347c3e21c8a8cbbeb8bb0e9cf430198261` (the GDS header carries a write time, so a rebuild differs in bytes; geometry identity is what `layout/tests/test_gds_reproducibility.py` checks) |
| Loop filter block sha256 | `ffbaecd807cbc231539088452814f912e15cf0feb14b96cdc4528a7f922237e3` (`evidence/loop-filter-optionB-variantD/loop_filter.gds`, unchanged) |
| Generator | `layout/pll_top/top_level/` -- `cd layout && python3 -m pll_top.top_level.assemble --outdir evidence/pll-top-layout --check` |
| Netlist | `design/netlist/pll_top.spice`, read by `top_level/netlist.py`; the block references from each block's `reference_netlist()` |
| Layout writer | `klayout` Python wheel 0.30.14 |
| PV KLayout | **0.30.12** (`/usr/bin/klayout`) -- off the 0.28.16 pin; PV python a throwaway venv in the checkout -- `check-env.txt` |
| PDK | open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, `gf180mcuD` (repository default) |
| klt | 0.10.14.dev890+g7f510ae0cc2a (`klt cells`/`klt stats` cross-checks only) |

## Limitations (stated, not papered over)

1. **Off the KLayout pin.** Both verdicts are from 0.30.12. No 0.28.16 binary
   is obtainable where this ran -- KLayout's GitHub releases have none for
   0.28.16 and apt offers only 0.30.12 -- the same provenance
   `../../loop-filter-optionB-variantD/PROOF.md` records for the block-level
   run the operator accepted as recorded on 2026-12-19. `check-layout-status-claims.sh`
   discloses both logs and names `pll_top` in `OFF_PIN_TOPCELL_DISCLOSED` for
   it. Until the run is reproduced on 0.28.16, **neither verdict is citable as
   a T1 item 3/4 result**; the four sub-blocks' own on-pin verdicts are what
   the pin still warrants.
2. **The reference is composed, not the schematic.** It restates the five
   blocks' own flat references, each the one its block-level LVS was recorded
   against, and maps `GND_VCO` onto `VSS` for the deck's one substrate node.
   That the *routing* keeps `GND_VCO` and `VSS` apart is `netcheck.py`'s
   finding, not the deck's.
3. **No post-layout extraction or simulation** (#18). The operator's ruling of
   2026-12-24 did not approve it; DR-042's post-layout equivalence item stays
   unmeasured.
4. **No density or antenna DRC** (deck defaults off), and **ERC** was not
   re-run on this file (the parent record's `PROOF-erc.md` is the option-A
   assembly's).
5. **Area** is over the ratified row (above).
6. **Supply risers are mostly single vias** and are not IR-drop-analysed
   (parent record, limitation 6).
