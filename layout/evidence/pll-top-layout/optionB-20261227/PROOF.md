# Option-B `pll_top`: the stock variant-D DRC and LVS of the re-assembled top level (issue #753)

`pll_top.gds` was re-assembled with DR-042's ratified loop filter -- C2 drawn
as the option-B `cap_mim_2f0_m4m5_noshield`, between Metal4 and Metal5 --
in place of DR-006's option-A device, and run through the foundry gf180mcuD
decks unmodified. The assembly and reference date from 2026-12-27. The
[2026-12-28 pinned-engine run](../optionB-20261228-pin/) is the physical
verification record for this stream. The parent record
([`../PROOF.md`](../PROOF.md)) covers the option-A assembly. Its 2026-10-09
update records the VCO decap regeneration. The VCO tap strap subsequently
changed the option-A stream in `389cf07d` before the option-B reassembly.

**Verdict in one line:** KLayout **0.28.16** matches the assembled
`pll_top` against its composed flat LVS reference. The same engine aborts
the stock variant-D DRC deck in both deep and flat mode. Top-level DRC
closure remains unmet; the post-layout extraction and simulation (#18)
were not run. The area remains 0.4078 mm² against the ratified ≤ 0.30 mm² row.

## What changed from the committed (option-A) assembly

| | option-A assembly (`../PROOF.md`) | option-B assembly (this record) |
|---|---|---|
| Loop filter C2 | `cap_mim_2f0_m2m3_noshield`: FuseTop under Metal3, 1604 Via2 | `cap_mim_2f0_m4m5_noshield`: FuseTop under Metal5, 1604 Via4 |
| `loop_filter` block copy | `evidence/loop-filter-layout/loop_filter.gds` (`--mim-option A`) | `evidence/loop-filter-optionB-variantD/loop_filter.gds` (the generator's default) |
| Foundry DRC, variant D | 1 violation, `MIMTM.3`, in the historical option-A run | **tool error on 0.28.16** (both attempts incomplete) |
| Foundry LVS | not run | **match on 0.28.16** against `pll_top.spice` (this directory) |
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

## Foundry DRC (2026-12-28)

Set `KLAYOUT_BIN` to the standalone 0.28.16 executable (see Provenance) and
use an interpreter that imports `klayout.db` and `docopt`.

```sh
python3 layout/run_pv.py drc layout/evidence/pll-top-layout/pll_top.gds --top pll_top \
    --run-dir layout/evidence/pll-top-layout/optionB-20261228-pin/drc-variant-D --offgrid
python3 layout/run_pv.py drc layout/evidence/pll-top-layout/pll_top.gds --top pll_top \
    --run-dir layout/evidence/pll-top-layout/optionB-20261228-pin/drc-variant-D-flat --offgrid --run-mode flat
```

| Item | Value |
|---|---|
| Deck switches | variant D, 5LM, METAL_TOP 11K, MIM option **B**, 2 threads, `decks=all,-density` (off-grid and antenna decks included) |
| Design area the deck reports | 407,776.24 um^2 |
| Deep mode | runner exit 1, harness exit 2; aborts at rule `V1.1`: `Heap lost: the DeepShapeStore container no longer exists in Region::edges` |
| Flat mode | runner exit 1, harness exit 2; aborts at rule `ANT.16_i_ANT.2`: `undefined method 'evaluate_nets'` |
| Result | **DRC incomplete**; both logs end in a tool error before the deck emits a verdict |

Both stdout logs and their partial report databases are in
[`../optionB-20261228-pin/`](../optionB-20261228-pin/). The flat retry uses the
deck's own execution-mode switch and selects the same 176 decks. It passes
the deep-mode failure point but hits the missing antenna-check API. The
partial databases cannot establish a clean result. The deck is unchanged
and no selected rule was disabled.

The initial 2026-12-27 off-pin DRC and LVS bundles remain inspectable at
PR #1235's [reviewed head `e7c39fd9`](https://github.com/2AMLogic/gf180-pll/tree/e7c39fd95d098604f1a6972f62dfc398b69352b5/layout/evidence/pll-top-layout/optionB-20261227).
The operator rejected their use as physical-verification evidence on
2026-12-28. The proposed merge replaces those bundles with these pinned
results and removes the special gate exception. No previously merged
evidence is removed.

## Foundry LVS (2026-12-28)

```
PYTHONPATH=layout python3 -m pll_top.top_level.reference --outdir layout/evidence/pll-top-layout/optionB-20261227
python3 layout/run_pv.py lvs layout/evidence/pll-top-layout/pll_top.gds \
    layout/evidence/pll-top-layout/optionB-20261227/pll_top.spice --top pll_top \
    --run-dir layout/evidence/pll-top-layout/optionB-20261228-pin/lvs-variant-D
```

| Item | Value |
|---|---|
| Deck switches (from [`lvs.stdout.log`](../optionB-20261228-pin/lvs-variant-D/lvs.stdout.log)) | `SIMPLIFY option: false`, `COMBINE option: true`, `TOP_LVL_PINS: false`, deep mode, METAL_TOP 11K, METAL_STACK 5LM, POLY_RES 3k, MIM Option **B**; `--lvs-sub VSS` (the harness default) |
| Reference | `pll_top.spice`, 809 cards (799 `M`, 7 `R`, 3 `C`), composed by `layout/pll_top/top_level/reference.py` |
| Extracted | [`pll_top.cir`](../optionB-20261228-pin/lvs-variant-D/pll_top.cir): 799 `M$`, 4 `R$`, 3 `C$`; the loop filter's four series `ppolyf_u` come out as one 428 um resistor (`R$534`, the deck's `COMBINE`), the VCO's three `ppolyf_u_3k` as themselves |
| The MIM | extracted as `C$538 VCTRL GND_VCO\|VSS 1.97192e-12 cap_mim_2f0fF A=985.96P P=125.6U` -- the 31.4 x 31.4 um plate, on `VCTRL` and the deck's one substrate node |
| Exit | 0 |
| Result | **`INFO : Congratulations! Netlists match.`** (11.2 s) |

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
card above shows, and the comparison matches. The extracted `.SUBCKT pll_top`
has no formal ports with the deck's default `TOP_LVL_PINS=false`. See the GDS
pin walk below for top-level port verification.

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
| PV KLayout | **0.28.16**, Ubuntu Noble package `klayout_0.28.16-0ubuntu0.24.04.1_amd64.deb`, unpacked locally; see [`check-env.txt`](../optionB-20261228-pin/check-env.txt) |
| Package SHA-256 | `9962d4c3f93ae642e0ee15f9579f7da8216c2fbcbc0f8c5edf1bb44b90da7152`, verified against the Ubuntu archive's signed `noble-updates` universe package index |
| PV Python | Python 3.12; `klayout` wheel 0.30.14 and `docopt` 0.6.2 for the harness and LVS runner |
| LVS reference SHA-256 | `707948bf17c0e5a79e60b489ea049fdc011a9dd88ab47e352dc70a0635468472` (`pll_top.spice`) |
| PDK | open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, `gf180mcuD` (repository default) |
| klt | 0.10.14.dev890+g7f510ae0cc2a (`klt cells`/`klt stats` cross-checks only) |

The Ubuntu package is available from the
[Ubuntu archive mirror](https://mirrors.kernel.org/ubuntu/pool/universe/k/klayout/klayout_0.28.16-0ubuntu0.24.04.1_amd64.deb).
It was extracted with `dpkg-deb -x` to a private directory; the launcher
executes its `usr/lib/klayout/klayout` with `LD_LIBRARY_PATH` pointing to that
same package's `usr/lib/klayout` directory. `KLAYOUT_BIN` points to this
launcher, named `klayout` so the harness also resolves the same executable
when the LVS runner calls it through PATH. The existing system KLayout was
left installed.

## Limitations (stated, not papered over)

1. **DRC could not complete on the pin.** KLayout 0.28.16 aborts the
   pinned PDK's unmodified DRC deck in both deep and flat mode. The
   operator's 2026-12-28 ruling requires on-pin DRC and LVS; only LVS is
   reproduced. T1 item 3 remains unmet. The raw LVS match is available for
   item 4; the block-level klt evidence envelope and citation are still owed.
2. **The reference is composed, not the schematic.** It restates the five
   blocks' own flat references, each the one its block-level LVS was recorded
   against, and maps `GND_VCO` onto `VSS` for the deck's one substrate node.
   That the *routing* keeps `GND_VCO` and `VSS` apart is `netcheck.py`'s
   finding, not the deck's.
3. **No post-layout extraction or simulation** (#18). The operator's ruling of
   2026-12-24 did not approve it; DR-042's post-layout equivalence item stays
   unmeasured.
4. **Density DRC was excluded**. The selected antenna rules could not
   complete on the pinned engine. **ERC** was not re-run on this file
   (the parent record's `PROOF-erc.md` is the option-A assembly's).
5. **Area** is over the ratified row (above).
6. **Supply risers are mostly single vias** and are not IR-drop-analysed
   (parent record, limitation 6).
