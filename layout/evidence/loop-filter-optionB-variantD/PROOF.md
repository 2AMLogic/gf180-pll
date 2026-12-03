# Loop filter with the option-B C2 -- stock variant-D DRC and LVS (issue #753, DR-042 Decision 4)

`loop_filter.gds`, top cell `loop_filter`, is `layout/pll_top/loop_filter/block.py`'s
default build: the passive loop filter of `design/netlist/loop_filter.spice` with C2
drawn as the **option-B** MIM (`cap_mim_2f0_m4m5_noshield`, Metal4 bottom plate under
a `FuseTop`/Metal5 top plate), the device DR-042 selects on gf180mcuD. This directory
records what the **unmodified** gf180mcuD decks say about it. It is a new directory:
the #748 option-A evidence in `../loop-filter-layout/` is untouched.

**Verdict in one line.** On the pinned open_pdks `f6eeac7` variant-D decks, run as
shipped, the option-B loop filter is **DRC-clean (0 violations)** -- the `MIMTM.3` the
option-A drawing carried is gone -- and **LVS-matched** to its reference once the
reference's MIM card names the class the runset extracts (`cap_mim_2f0fF`, not the
schematic's `cap_mim_2f0_m4m5_noshield`); three layout mutations, including the
required opened-link control, each **mismatch**. Every deck log was produced on
KLayout **0.30.12, not the 0.28.16 this repository pins**, and the match has **not**
been reproduced on the pinned engine -- see "The KLayout pin" below. Nothing here is
signoff or an equivalence claim: DR-042's Decision 3 measurements are still pending.

## What is drawn

Read back from the committed GDS (`census-and-connectivity.txt`, `netcheck.py`):

| Element | Netlist | Device | Drawn as | Drawn device extent |
|---|---|---|---|---|
| C1 | XCF1-XCF4, NZ / VSS | `cap_nmos_03v3_b` 87 x 87 um, x4 | 2 x 2 array, each in its own n-well | gate: 4 x 87.000 x 87.000 um |
| R | XRF1-XRF4, VCTRL-NR1-NR2-NR3-NZ, sub VSS | plain `ppolyf_u` 2 x 107 um, x4 | side by side, metal1 links at alternating ends | body: 4 x 2.000 x 107.000 um; no `(110, 5)` high-Rs marker |
| C2 | XCF5, VCTRL / VSS | `cap_mim_2f0_m4m5_noshield` 31.4 x 31.4 um | **Metal4** bottom plate = VCTRL (reached by a Metal2 stub, a Via2/Via3 landing and a Metal4 stub); `FuseTop` under **Metal5** = VSS (Metal5 strap to a Via4/Via3/Via2/Via1 stack) | FuseTop: 1 x 31.400 x 31.400 um; Metal4 bottom plate (187.0, 121.4)-(219.6, 154.0) |

Device problems: none. Connectivity, plate-aware: **OK** from the GDS alone (42
terminal probes) and **OK** on the generator's named terminal probes (43). The drawn
size, C1, the resistor chain and the topology are DR-006's, unchanged by DR-042.

**Layer census** -- the committed file's own `layer_indexes()`:
`{21/0, 22/0, 30/0, 31/0, 32/0, 33/0, 34/0, 34/10, 35/0, 36/0, 36/10, 38/0, 40/0, 41/0, 42/0, 46/0, 49/0, 75/0, 81/0, 110/5, 117/5, 117/10, 166/5}`
-- nwell, comp, poly2, pplus, nplus, contact, metal1 (+label), via1, metal2 (+label),
via2, via3, via4, metal3, metal4, sab, FuseTop, metal5, res_mk, cap_mk, mim_l_mk,
mos_cap_mk. Against the option-A file (`../loop-filter-layout/`, 19 members) it adds
exactly the option-B stack: via3 (40/0), via4 (41/0), metal4 (46/0), metal5 (81/0).
No `(0, 0)` boundary shape, no `(62, 0)` resistor marker, no `(55, 0)` `dualgate`.

## Provenance

| Item | Value |
|---|---|
| PDK | open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, the `sim/pdk.json` pin; variant **gf180mcuD** (`<HOME>/.ciel/gf180mcuD`, `check-env.txt`) |
| Deck entry points (unmodified) | DRC: `libs.tech/klayout/tech/drc/gf180mcu.drc`, run directly (`klayout -b -r`); LVS: `libs.tech/klayout/tech/lvs/run_lvs.py`. Every deck file's sha256 is in `hashes.txt` |
| KLayout application binary | **0.30.12** (`/usr/bin/klayout`) -- off the pin, see below |
| PV python | a throwaway venv inside the evidence scratch tree: `klayout` 0.30.14 + `docopt` 0.6.2 |
| `loop_filter.gds` sha256 | `ffbaecd807cbc231539088452814f912e15cf0feb14b96cdc4528a7f922237e3` (the GDS header carries a write time, so a rebuild differs in bytes; geometry identity is what `layout/harness/reproduce.py` checks -- this file is registered there, generator default) |
| `loop_filter.spice` sha256 | `fd79953634bf2e210802b7df906e91f76282248805f9c9eab7be4341067b3289` (flat LVS reference, `block.reference_netlist()`) |
| Run date | 2026-12-03, 18:59-19:00 UTC. The three controls were repeated at 22:15 UTC with hashed inputs. |

## Foundry DRC -- variant D, deck as shipped

Both runs are the same command, deep mode with the off-grid checks switched on and
die-level density excluded (the harness's only exclusion); the pinned deck's `all`
also selects its 13 antenna decks, which ran:

```
python3 layout/run_pv.py drc <gds> --top loop_filter --run-dir <dir> --offgrid
```

| Run | Input | Deck switches (from the log) | Exit | Result |
|---|---|---|---|---|
| `drc-variant-D/` | this directory's option-B GDS | MIM option **B**, 5LM, metal_top 11K; 176 decks, incl. `MIM Capacitor Option B section` (MIMTM.1-11); 93 `*_OFFGRID` rules | 0 | **`DRC RESULT: SUCCESS (0 violations)`**; 0 items in the report database |
| `drc-variant-D-control-optionA/` | the committed #748 **option-A** GDS (`../loop-filter-layout/loop_filter.gds`, sha256 `fdc76287...6e39c`) | same deck, same switches | 1 | **`DRC RESULT: FAILURE (1 violation(s))`**: `MIMTM.3` x1 on `loop_filter` |

Reading them:

* **The option-B drawing is clean on the variant every other block is verified
  on.** #748 recorded one violation, `MIMTM.3`, for this same block drawn with the
  option-A C2; with C2 on Metal4/Metal5 nothing fires, including every option-B MIM
  rule the Metal4/Metal5 stack was drawn against.
* **The control shows that verdict discriminates.** The same deck on the same
  binary, given the option-A file, still reports the `MIMTM.3` #748 recorded (there
  on the `c6d73a35`-era runner). The clean result is the drawing, not a deck that
  stopped checking.
* A format note for whoever grades off-grid claims: the pinned deck, run directly,
  prints no `Offgrid enabled:` line -- that was the legacy `run_drc.py` runner's echo
  of the flag. That the off-grid checks ran is read from the deck's own output in
  each DRC directory's `drc.stdout.log`: an `OFFGRID-ANGLES section` and one
  `Executing rule <layer>_OFFGRID` line per checked layer (93 in the option-B run).

## Foundry LVS -- variant D, deck as shipped

Reference: `loop_filter.spice`, i.e. `block.reference_netlist()`. Command:

```
python3 layout/run_pv.py lvs <gds> <reference> --top loop_filter --run-dir <dir>
```

Deck switches in every log: `SIMPLIFY false`, `COMBINE true` (DR-043's `--combine`),
`METAL_TOP 11K`, `METAL_STACK 5LM`, `POLY_RES 3k` (irrelevant here: unmarked
resistors), `MIM Option B`, `MIM CAP 2`; substrate `VSS`.

| Run | Reference | Exit | Result |
|---|---|---|---|
| `lvs-variant-D-before-class-fix/` | `loop_filter.prefix.spice` -- the reference as PR #796 wrote it (MIM card `cap_mim_2f0_m4m5_noshield`) | 1 | **mismatch** |
| `lvs-variant-D/` | `loop_filter.spice` (MIM card `cap_mim_2f0fF`) | 0 | **`Congratulations! Netlists match.`** |
| `lvs-variant-D-control-open-link/` | same, on a copy with the NR2 link erased | 1 | **mismatch** |
| `lvs-variant-D-control-open-vctrl-landing/` | same, on a copy with the VCTRL landing's Via3 erased | 1 | **mismatch** |
| `lvs-variant-D-control-short-mim-plates/` | same, on a copy with one Via4 bridging the plates | 1 | **mismatch** |

### What the mismatch before the class fix was: the reference, not the layout

The stock variant-D deck **recognises the option-B MIM**. Both the before-fix and
the matching run extract the same netlist from the same GDS (`loop_filter.cir`):

```
R$2 NZ VCTRL VSS 74900 ppolyf_u L=428U W=2U
C$5 VCTRL VSS 1.97192e-12 cap_mim_2f0fF A=985.96P P=125.6U
C$6 NZ VSS 1.332144e-10 cap_nmos_03v3_b A=30276P P=1392U
```

C2 comes out on the right nets (VCTRL / VSS) with the right area and perimeter
(31.4 x 31.4 um, 4 x 31.4 um), so #748's "no MIM device" is gone. The runset names
the device it extracts by **density alone**: `rule_decks/mimcap_extraction.lvs` does
`extract_devices(capacitor('cap_mim_2f0fF', 2.0e-15, MIMCap), ...)` for `MIM_CAP=2`,
whatever the metal option, and the comparison matches classes by name. The #796
reference said `cap_mim_2f0_m4m5_noshield` on the card -- the schematic model, the
spelling DR-042's Consequences flagged as untested against the deck -- so the deck
saw two different device classes and stopped. The PDK's own LVS references settle
the intended spelling: `testing/unit/mimcap_devices/netlist/cap_mim_2f0fF_B_5LM_2p0.cdl`
is the cell `cap_mim_2f0_m4m5_noshield`, and every MIM card in the PDK's own
references is `cap_mim_<density>fF` (120 cards across its 12 MIM reference files,
none named by metal option).

The fix is in `block.reference_netlist()` / `devices.MIM_LVS_MODELS`: the MIM card
now carries the extractor's class, with a comment naming the schematic device. It
changes the LVS reference only. The schematic, both committed netlists, the device
table and the GDS still say `cap_mim_2f0_m4m5_noshield`, and
`layout/tests/test_loop_filter_layout.py` still pins them to it. No deck was patched.

### What the match does and does not compare

With `--combine`, the runset merges the four series resistors **on both sides**
into one `L=428U W=2U` device between NZ and VCTRL, and the four parallel MOS caps
into one `A=30276P`. So the comparison establishes the end-to-end chain resistance
and the capacitor totals, not the four links individually; the chain's internal
nodes (NR1-NR3) are established from the GDS by `netcheck.py` in
`census-and-connectivity.txt`, not by this comparison. That is the ratified
comparison mode (DR-043), unchanged here.

### Negative controls -- each must mismatch, and does

Each control directory contains the original mutation record, extracted netlist
and deck log. The original records identify the mutated GDS by path only.
Each `replay/` directory contains a fresh stock-deck log, extracted netlist and
`fault.json` with the SHA-256 of the committed source and the exact mutated GDS
read by LVS. All three replays produced the electrical results in the table.
The injector probes both target terminals before and after each edit, and writes
the control GDS with zeroed timestamps so its digest can be reproduced.

| Control (`--fault`) | Mutation | What the stock deck extracted | Verdict |
|---|---|---|---|
| `open-link` (**the opened-link control DR-042 Decision 4 requires**) | erase the metal1 link under the `NR2` label, (193.4, 112.34)-(199.4, 112.8) | the chain in two: `R$2 VCTRL $6 ... L=214U` and `R$3 NZ $5 ... L=214U` | **mismatch** |
| `open-vctrl-landing` | erase the Via3 that lifts VCTRL from the Metal3 landing into the Metal4 plate, (202.27, 119.27)-(202.53, 119.53) | `C$5 $9 VSS cap_mim_2f0fF` -- C2's VCTRL terminal floats; the chain is intact | **mismatch** |
| `short-mim-plates` | insert one Via4 outside `FuseTop` where the VSS Metal5 strap crosses the VCTRL Metal4 plate, (194.87, 121.57)-(195.13, 121.83) | `VCTRL\|VSS` on R$2, C$5 and C$6 -- the two ports are one net | **mismatch** |

The first is the control #748's diagnostic used, re-run on the stock deck. The other
two exist for the geometry option B added: they show the deck's option-B MIM
connectivity (Metal4 to the virtual bottom plate, Metal5 through the Via4 sea to
the top plate) is live -- the match is not C2 being ignored -- and that a plate-to-
plate short is seen. No control log contains `Congratulations! Netlists match.`.

## The KLayout pin

Every deck log here was produced by KLayout **0.30.12**, not the 0.28.16 this
repository pins (`KNOWN_GOOD_KLAYOUT_VERSION` in `layout/harness/env.py`), because
no 0.28.16 binary exists on the capturing host: v0.28.16 has no GitHub release
asset; conda-forge, Debian and Ubuntu never shipped that version; building it needs
Qt development packages the host rules forbid installing. Per the pin rule in
`layout/lib/check-layout-status-claims.sh`, the five original LVS logs and three replay logs are listed in its
`OFF_PIN_DISCLOSED`. The DRC logs carry no version stamp in the pinned deck's
direct-run format and are not graded by that rule; their engine is stated here.

**The cell-level half of the pin rule is satisfied only formally.** It requires
every top cell that carries an LVS-match verdict to have at least one match log on
the pin. `loop_filter` has one -- `../loop-filter-layout/lvs-variant-A-mim-connect-diagnostic/`,
the #748 run on a *patched* option-A deck, which DR-042 Decision 4 names as a
diagnostic and not signoff. It is not an on-pin warrant for this run. The
variant-D option-B match has **not** been reproduced on 0.28.16 and this record
does not claim it has.

## What this record does not establish

- **Not signoff, not equivalence.** DR-042 Decision 3's measurements -- the
  option-B device's model/PVT comparison against the option-A baseline and the
  140-cell loop-dynamics re-run -- are pending and are separate records.
- **Not a verdict on the pinned KLayout engine** (above).
- **Nothing about the assembled `pll_top`.** It still contains the option-A filter
  and therefore its `MIMTM.3`; re-assembling it with this filter is follow-up work
  (DR-042, Consequences).
- **DR-042 is still `proposed`.** This is evidence toward its measured-validation
  state, not its ratification.
- **The historical option-A reference path is unchanged** and still carries the
  `c6d73a35`-era class name on its MIM card; on the pinned runset it would extract
  as `cap_mim_2f0fF` and mismatch the same way. It exists to reproduce the #748
  evidence, which was taken on that older runset, and was not re-verified here.

## Open items on this block

- [x] Stock variant-D DRC of the option-B drawing: clean (KLayout 0.30.12)
- [x] Stock variant-D LVS of the option-B drawing: match (KLayout 0.30.12)
- [x] Opened-link negative control mismatches (plus two option-B-specific controls)
- [ ] Reproduce both verdicts on KLayout 0.28.16 when a binary of the pin is available
- [ ] DR-042 Decision 3.1: option-B model/PVT comparison (`sim/devchar-passives`)
- [ ] DR-042 Decision 3.2: loop-dynamics re-run (`sim/loop-dynamics`)

## Reproduce

Run from the repository root in Bash. Set `LAYOUT_PV_PYTHON` to the absolute path
of a Python interpreter with `klayout==0.30.14` and `docopt==0.6.2`. The
commands below use the installed variant-D PDK and write all new files to scratch.

```bash
set -euo pipefail
cd layout
scratch=$(mktemp -d)
evidence=evidence/loop-filter-optionB-variantD
export GF180_PDK_ROOT="${GF180_PDK_ROOT:-$HOME/.ciel/gf180mcuD}"
"$LAYOUT_PV_PYTHON" run_pv.py check-env
(cd "$evidence" && grep -E '  (loop_filter\.|\.\./|lvs-variant-D-before-class-fix/)' hashes.txt | sha256sum -c -)
grep '  libs.tech/' "$evidence/hashes.txt" | (cd "$GF180_PDK_ROOT" && sha256sum -c -)

"$LAYOUT_PV_PYTHON" -m pll_top.loop_filter.block --outdir "$scratch/build" --reference-netlist --check-connectivity
cmp "$scratch/build/loop_filter.spice" "$evidence/loop_filter.spice"
"$LAYOUT_PV_PYTHON" run_pv.py drc "$evidence/loop_filter.gds" --top loop_filter --run-dir "$scratch/drc" --offgrid
"$LAYOUT_PV_PYTHON" run_pv.py lvs "$evidence/loop_filter.gds" "$evidence/loop_filter.spice" --top loop_filter --run-dir "$scratch/lvs"

for fault in open-link open-vctrl-landing short-mim-plates; do
    gds="loop_filter_$fault.gds"
    "$LAYOUT_PV_PYTHON" -m pll_top.loop_filter.faults --gds "$evidence/loop_filter.gds" --fault "$fault" --out "$scratch/$gds"
    grep -F "  $gds" "$evidence/hashes.txt" | (cd "$scratch" && sha256sum -c -)
    rc=0
    "$LAYOUT_PV_PYTHON" run_pv.py lvs "$scratch/$gds" "$evidence/loop_filter.spice" --top loop_filter --run-dir "$scratch/lvs-$fault" || rc=$?
    test "$rc" -eq 1
    grep -F "Netlists don't match" "$scratch/lvs-$fault/lvs.stdout.log"
done
```

A rebuild of the GDS differs from the committed file in its header timestamp only;
`layout/tests/test_gds_reproducibility.py` checks geometry.
