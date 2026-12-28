# signoff/ — this block's gap to T1, graded rather than hand-read

`signoff/tier-report.json` is **this block's T1 verdict of record**. It is
machine-rendered by `klt signoff --manifest` from `signoff/block-manifest.json`
and re-checked in CI. Nothing in this repository hand-maintains a parallel
met/unmet checklist; if a sentence anywhere claims this block does or does not
clear a T1 item, the report is what settles it.

Today the verdict is **8 of 22 T1 rows met** (items 1, 2, 9 and 10, on both
partitions; the block's tier is still `none`) — see "Why the remaining rows are `unmet`"
below for the other fourteen. ~~**0 of 22 T1 rows met**~~ was the verdict until
2026-10-17 (issue #798); item 2 was cited 2026-11-20 (issue #1080). An honest
machine-readable statement of the gap is
worth more than a prose checklist nobody re-reads, and it is the reason this
directory exists before the evidence does rather than after.

## Files

| File | What it is |
| --- | --- |
| `block-manifest.json` | The block manifest: this block's `block` name, its `kind`, and the evidence envelope cited per T1 item. Hand-edited; the only file here a human writes. |
| `tier-report.json` | `klt signoff --manifest … --format json` output. **Generated — do not edit.** Re-render with `bash signoff/run-signoff.sh`. |
| ~~`design-evidence-tiers.md`~~ | ~~A pinned copy of `klayout-tools`' T1 checklist. See "Why the checklist is vendored here".~~ — **removed (2026-09-26, issue #564):** klt 0.6.0 bundles the eleven-item checklist, which was this file's own stated deletion condition. See "Which checklist this is graded against". |
| `run-signoff.sh` | Renders the report (`bash signoff/run-signoff.sh`) or verifies the committed one (`--check`, which is what CI runs). Both modes re-attest the item-2 layout envelope first (`klt signoff --attest 2 --check`). |

## Reproducing

```sh
pip install 'klayout-tools==0.9.2'
bash signoff/run-signoff.sh --check    # verify the committed report
python3 signoff/t1_attest.py --check   # items 1/9/10 inventories vs. the tree (stdlib only)
bash signoff/run-signoff.sh            # re-render it after changing the manifest
```

The CI `checks` job runs `--check` on every push and pull request. That is
what stops this verdict from rotting: an evidence artifact that changes after
the manifest pinned its `content_hash` re-renders as `unmet` /
`stale_evidence`, the committed report no longer matches, and the build fails
instead of a stale green row surviving. Both halves of that are demonstrated
under "Negative controls" below.

**The item-2 envelope is re-attested by the same script, never re-rendered.**
Both modes of `run-signoff.sh` re-attest
`signoff/attest/item-2.evidence.json` (`klt signoff --attest 2 --check`,
handed the generator and geometry digest the envelope records) *before*
rendering, so a `pll_top.gds` that moved underneath it fails at the envelope
with the re-attest procedure named instead of as a bare report diff. Producing
a fresh one after the stream changes is an evidence step, not a mechanical
one: regenerate the stream with the recorded generator, read the geometry
digest `klt stats --format json` prints for the regenerated file, then

```sh
klt signoff --attest 2 \
  --input layout/evidence/pll-top-layout/pll_top.gds \
  --generator 'cd layout && python3 -m pll_top.top_level.assemble --outdir evidence/pll-top-layout' \
  --regenerated-hash sha256:<geometry digest> --hash-kind geometry \
  -o signoff/attest/item-2.evidence.json
```

then update three pins before re-rendering: the `2.analog` / `2.digital`
`content_hash` values in `block-manifest.json` (the command prints the new
stream hash), and the `ITEM2_GEOMETRY` constant in `run-signoff.sh` (the
`--check` re-attest must be handed the same regeneration claim the envelope
records — a bare `--input` re-attest drops the `regeneration` block and every
committed envelope would read `drifted`).

**A local `--check` run is only meaningful against the klt version CI
currently pins.** `klt signoff --format json` output is not guaranteed
byte-stable across releases -- 0.6.0 added new provenance fields (`build`,
`build_t1_item_count`, `source_doc_content_hash`, and a per-item
`graded_by_build`) that 0.5.0 did not emit, so running `--check` on a
different local klt version than the one CI pins can report the committed
report "stale" even when no T1 verdict actually changed. The version CI
pins is always `.github/workflows/ci.yml`'s "Install klt (klayout-tools) for
the signoff tier check" step (`pip install 'klayout-tools==…'`) -- treat that
line, not this README, as the source of truth if the two ever drift.

**Match the *full* version string, suffix included -- a source build of the
pinned version is not the pinned version.** The pinned klt records its own
build provenance in the report (`build.version`, `git_commit`, `git_tag`,
`is_release`, `grading_ruleset_id`), and those fields differ between the
released PyPI wheel and a locally source-built tree at the same release number,
so a report rendered by the latter fails CI's `--check` on the provenance block
alone. A source build reports a PEP 440 local-version suffix --
`klt <pin>+g<sha>` (a fleet host once carried `klt 0.8.0+gef984d3414d4`),
`is_release: false`, `git_tag: null` -- where the
released wheel reports exactly `klt <pin>`. **`klt --version` is the only
reliable discriminator**: `pip show klayout-tools` prints a bare version with
`INSTALLER: pip` for *both*, and a source build installed into `~/.local/bin`
can shadow the wheel on `PATH`. If your `klt --version` carries a `+g<sha>`
suffix, render in a clean environment that has the release instead:

```sh
python3 -m venv /tmp/klt-pinned
/tmp/klt-pinned/bin/pip install 'klayout-tools==0.9.2'
/tmp/klt-pinned/bin/klt --version          # must print exactly: klt 0.9.2
PATH=/tmp/klt-pinned/bin:$PATH bash signoff/run-signoff.sh
```

(`uvx --from 'klayout-tools==0.9.2' klt --version` answers the same question in
one line, but this script needs `klt` on `PATH`, so the venv above is what to
render or `--check` through.)

**`run-signoff.sh` enforces that match now rather than asking you to make it**
(issue #630). It reads the pin out of the workflow step named above -- never
restating it, so a pin bump needs no edit in the script -- and refuses to
render or `--check` anything unless `klt --version` prints exactly
`klt <pin>`, exiting 2 with both versions named and the escape hatch above
quoted. Until it did, the mismatch surfaced as a **false `--check` failure**:
an off-pin `klt` re-renders a current `tier-report.json` differently in the
`build` block alone, and the script blamed the committed report ("is stale")
rather than the tool that had moved. Both halves are driven against a stub
`klt` by `signoff/tests/test_run_signoff.py` -- the pinned release accepted, a
`+g<sha>` source build rejected with the new message -- so the check is
exercised where it fails as well as where it passes.

For the residual case the version check cannot catch -- two klt builds that
report the same version but differ in `git_commit`, `dirty`, or
`grading_ruleset_id` -- `--check` now adds a line saying that the report's own
`build` block is the only top-level key that moved and that no T1 verdict
changed, so "stale" is not read as a verdict having shifted when it has not.

## Block kind: `mixed-signal`, and the partition boundary

`kind: "mixed-signal"`. The checklist requires a mixed-signal claim to state
its partition boundary explicitly, so that a reviewer can tell which evidence
covers which silicon. This repo's boundary is the one
`spec/decision-records/DR-008-full-custom-digital-verification-methodology.md`
already draws (recorded status: `proposed`):

- **Digital partition** — the feedback divider (`design/divider_chain.sch`,
  `design/div23_cell.sch`), the lock detector (`design/lock_detector.sch`), and
  the shared 3.3 V static-CMOS logic library instantiated only by those two
  (`design/inv_3v3.sch`, `nand2_3v3`, `nor2_3v3`, `tgate_3v3`, `dff_tg_3v3`, …).
- **Analog partition** — everything else: the VCO and its bias
  (`design/vco.sch`, `design/vco_bias.sch`, `design/vco_stage.sch`), the PFD
  and its dedicated logic cells (`design/pfd.sch`, `design/pfdcp_*.sch`), the
  charge pump (`design/cp.sch` and its legs/dump buffer), and the loop filter
  (`design/loop_filter.sch`).

The digital partition is **full-custom**: no RTL, no synthesis, no
place-and-route, because the two open gf180mcu standard-cell libraries are
5 V-flavour and this design is 3.3 V thick-oxide-only (DR-002 Decision 3). The
checklist covers that as the "Full-custom digital sub-case" of the Digital
column — such a partition still declares `kind: "digital"` and is graded the
same way, with the Analog column's artifacts standing in for items 1, 2 and 5.
DR-008 is this repo's own statement of that substitution and predates the
checklist text adopting it.

## Why the remaining rows are `unmet`

**Updated (2026-10-17, issue #798):** items 1, 9 and 10 are now cited and `met`
(case 3 below); item 2 followed on 2026-11-20 (issue #1080 — a `klt signoff
--attest 2` envelope over the committed `pll_top.gds`, shared by both
partitions). The text of cases 1 and 2 describes the fourteen rows that are
still `no_evidence` — **updated (2026-11-21, issue #1083):** thirteen of them;
item 5 on the digital partition now reads ~~`timing_margin_missing` with one
cited `klt sim` envelope~~ (see the correction in case 1) — **corrected
(2026-11-23, issue #1108):** true as written at `772b38d0`, stale since #1090
landed (2026-11-23): the committed report now gives that row reason
`partial_coverage`, and the manifest's `5.digital` cites three artifacts —
the f200n33 envelope of #1083 plus the two N=64 migration reports of #1090 —
not one envelope.

~~The report's `reason` for all 22 T1 rows is `no_evidence`: the manifest cites
nothing.~~ — **corrected (2026-11-21, issue #1089):** that stopped being true
when #798 first made rows `met`, as the note above already records: the
manifest now cites envelopes under `signoff/attest/` (among others), and the
`met` rows carry `reason: null`. `no_evidence` is the reason for most of the
rows that are still `unmet` (those that cite nothing at all), not for all of T1 — read the current verdicts from
`signoff/tier-report.json`, not from this paragraph. That machine code still
covers materially different situations among the rows that carry it, and the
difference is the point of this section: cases 1 and 2 explain the remaining
unmet rows; case 3 records the history of the items that now have cited
evidence.

**1. The artifact exists, but not as a citable `klt` JSON envelope.**
~~There is no `klt` `--format json` envelope of any kind committed anywhere in
this repository. The layout evidence under `layout/evidence/*/` is the foundry
runset's own stdout plus `.lyrdb`/`.lvsdb` databases;~~ — **corrected
(2026-09-29, issue #654):** that was false from PR #587 (2026-09-26) onward, and
contradicted case 2's own correction below. ~~Four `klt erc --format json`
envelopes are committed:
`layout/evidence/vco-layout/erc-report.json`,
`layout/evidence/pfd-cp-layout/erc-report.json`,
`layout/evidence/divider-chain-layout/erc-report.json` and
`layout/evidence/lock-detector-layout/erc-report.json`. None is cited in
`signoff/block-manifest.json` (`"evidence": {}`), each covers one sub-block
rather than the block, and item 11 additionally needs a paired `klt lvs`
envelope with `ties[]`, which does not exist. No `klt drc`, `klt lvs`,
`klt sim` or `klt pex` envelope exists, which is what makes items 3, 4, 5 and 6
uncitable. Apart from those four reports, `layout/evidence/*/` holds the
foundry runset's own stdout plus `.lyrdb`/`.lvsdb` databases; the `sim/`
campaigns recorded in
`sim/CHARACTERIZATION.md` are this repo's own Markdown-plus-raw-log record
format, produced by `sim/run_corners.py`, not by `klt sim`.~~ —
**corrected (2026-11-16, issue #929):** the committed set has grown well past
that sentence, in all three of its clauses. Five `klt erc` envelopes are
committed — the four above plus
`layout/evidence/pll-top-layout/erc-report.json` — and the set is no longer
uniformly sub-block-scoped: the `pll_top` report covers the assembled block.
A sweep of every tracked `*.json` on `3d4eedb3` (2026-11-16) finds 2 `klt drc`
and 8 `klt lvs` envelopes committed as well, none of them cited in
`signoff/block-manifest.json` either:

- **`klt drc` (2, both `status: clean`):**
  `layout/evidence/vco-layout/klt-curated-836/drc-vco_block.json` and
  `layout/evidence/pll-top-layout/klt-curated-836/drc-pll_top.json` (the
  latter block-scoped: its `file.path` is the assembled
  `pll-top-layout/pll_top.gds`). Both ran on klt's curated gf180mcu deck
  (`provenance.deck.released: false`) and checked 50 and 80 of the 126
  modeled rules respectively (76 and 46 skipped, 191 unmodeled). That is why
  item 3 still has nothing citable: a curated pre-check deck that leaves 191
  rules unmodeled is not the foundry deck `layout/README.md` gates on, and
  nothing is cited in the manifest.
- ~~**`klt lvs` (8):**~~ — **corrected (2026-11-17, issue #929):**
  **`klt lvs` (9 at `07bf0f03`, 2026-11-17; the (8) was the `3d4eedb3`
  sweep above):** six on `vco_block` — the committed `mismatch`
  (`klt-curated-836/lvs-vco_block.json`), its four diagnosis-probe reports
  (`klt-curated-836/diagnosis-probes/probe-{a,b,c,d}-report.json`), and the
  re-run `match` (`klt-curated-836-recheck/lvs-report.json`, whose
  `RECORD.md` states resistor and capacitor values are unverified by the
  run: no device value was compared at all) — two on `lock_detector`
  (`klt-curated-930/lvs-report.json`, `status: match`, committed by #930,
  and its diagnosed first attempt
  `klt-curated-930/lvs-report-plain-element.json`, `mismatch`) — and one on
  `pfd_cp`, committed by #945 after that sweep:
  `layout/evidence/pfd-cp-layout/klt-curated-945/lvs-report.json`,
  `status: match` (92/92 nets and 168/168 devices, `error_count: 0` on the
  first attempt — the one envelope of the nine whose
  `provenance.deck.released` is `true`, per `layout/README.md`'s reason-1
  correction). There is
  still no `pll_top` LVS envelope, so item 4 has nothing block-scoped to
  cite even before citation is considered.
- **`klt sim` and `klt pex`:** ~~still no envelope of either kind exists
  anywhere, which keeps items 5 and 6 uncitable on the format axis; the
  `sim/` campaigns recorded in `sim/CHARACTERIZATION.md` remain this repo's
  own Markdown-plus-raw-log record format, produced by `sim/run_corners.py`,
  not by `klt sim`.~~ — **corrected (2026-11-21, issue #1083):** the first
  `klt sim` envelope is committed and cited —
  `sim/divider-ratio-chain/klt-sim/envelope.json` (the campaign's f200n33
  slice, 45/45 corners PASS, every measurement identical to the committed
  f6eeac7 record), cited for item 5 on the digital partition with derived
  `spec_row` coverage of the multiplication-ratio row. ~~Item 5 digital
  therefore reads `timing_margin_missing`, not `no_evidence` (the N=64
  retiming margins are not yet migrated — #1090, and 2AMLogic/klayout-tools#7006
  records that row coverage cannot express the one-divisor slice).~~ —
  **corrected (2026-11-23, issue #1108):** true as written at `772b38d0`
  (2026-11-21); stale since #1090 landed (70944182, 2026-11-23): the N=64
  retiming margins are migrated and cited, and the row now reads `unmet` with
  reason `partial_coverage`, not `timing_margin_missing` — all three
  `5.digital` citations grade `met` (the f200n33 envelope over the
  multiplication-ratio row, the two N=64 reports over both it and
  retiming-margin), and what keeps the row `unmet` is its declared gap: the
  lock-detector row is unratified (DR-007 Amendment A1), so item-5 evidence
  may not cite it yet. No `klt
  pex` envelope exists, and every other `sim/` campaign remains in the
  repo-format record; the analog partition's item 5 is still `no_evidence`.

`klt signoff` grades envelopes, so none of it is citable as it stands. This
affects items 3, 4, 5 and 6 most directly. ~~Item 6 also carries a further,
independent gap on top of the envelope question — its evidence is currently
unreachable on the pinned install regardless of format.~~
**Correction (2026-11-20, issue #1079).** CI installs `klt-yield-native`
alongside `klayout-tools==0.9.2`, so the pinned install can run `klt yield`.
~~Issue #1081 tracks deriving and validating the Monte Carlo sample sets needed
for item 6.~~ **Done (#1081):** the sample sets and envelopes are committed
under `signoff/yield/` and cited for
[item 6](#item-6-statistical-evidence-klt-yield); the analog row grades
the digital row `not_applicable`. The analog row graded `unmet` /
`undersized_sample` until **#1092** raised the charge-pump campaign to 200
draws per corner (record `20261228-123958-9780310`); it now grades `unmet` /
`partial_coverage` on its two declared gaps alone.

**2. The artifact does not exist yet.** No PLL-block layout has been drawn.
`layout/pll_top/` holds real transistor-level layout for sub-blocks (the
assembled VCO, the PFD, divider and lock-detector leaf cells) — but T1 is
block-scoped, and a sub-block's clean DRC is not the block's item 3. Item 7
(post-layout verification) accepts only a `klt pex` report for an analog
partition, and there is neither a PEX run nor a block layout to extract one
from. ~~Item 11 (power delivery, structural) needs a `klt erc` supply spec and
report; this repo has neither — that gap is tracked separately as #427.~~ —
**corrected (2026-09-26, issue #564):** ~~item 11 (power delivery, structural)
needs a `klt erc` supply-spec run *and* a `klt lvs` envelope. A supply spec and
report exist for one sub-block, `vco_block`, and have been committed since
2026-09-20 (`layout/evidence/vco-layout/erc-supply-spec.json` and
`erc-report.json`, PR #434, which closed #427). They are not cited here: they
cover one sub-block rather than the block, no `klt lvs` envelope exists to
pair them with, and they would not grade `met` even if both of those were
fixed (see "Item 11 under the klt 0.6.0 checklist" below). The remaining
item-11 gap was filed as #565 (then open).~~ — **corrected (2026-09-26, issue
#588):** PR #587 closed #565: every real block (`vco_block`, `pfd_cp`,
`divider_chain`, `lock_detector`) now has a committed `klt erc` supply spec
and report, produced on the klt version CI pins (see "Item 11 under the klt
0.6.0 checklist" below for what each one renders). None of the four is cited
in `signoff/block-manifest.json`, so none of it changes today's verdict, and
citing the clean ones would not be enough on its own either: ~~item 11 grades a
*set*, a `klt erc` supply citation paired with a `klt lvs` citation, and no
`klt lvs` envelope exists for any block — the same "not a `klt` envelope" gap
point 1 above names for items 3, 4, 5 and 6. No open issue in this repository
tracks producing that envelope; the remaining item-11 gap is unowned.~~ —
**corrected (2026-11-16, issue #929):** item 11 still grades that *set* and
nothing is cited, but envelope absence is no longer the reason, and the gap
has an owner history now: ~~`klt lvs` envelopes exist for two cells —
`vco_block` (a topology-only `match` whose `RECORD.md` states no device value
was compared) and `lock_detector` (a `match` produced by #930).~~ —
**corrected (2026-11-17, issue #929):** `klt lvs` envelopes exist for three
cells — `vco_block` (a topology-only `match` whose `RECORD.md` states no
device value was compared), `lock_detector` (a `match` produced by #930) and
`pfd_cp` (a `match` produced by #945: 92/92 nets and 168/168 devices,
`error_count: 0` on the first attempt). (**Added 2026-12-25, issue #1217:**
`divider_chain` is a fourth; see the per-cell picture below.) What still
blocks item 11 is citability, not existence: no block has a *citable* ERC+LVS
pair on file — every committed `klt erc` envelope is `status: not_checked`
(its antenna coverage checked nothing, every entry `missing_antenna_pdk`),
and `pll_top` has no LVS envelope at all.

**3. The tool cannot check what the item claims, and we decline to game it.**
~~Items **1** (design sources), **2** (layout), **9** (testbenches shipped) and
**10** (repo hygiene) have no `klt` verb behind them. `klt signoff` grades them
on whether *some* passing envelope was cited at all, not on whether the cited
evidence has anything to do with the claim — one clean DRC report cited four
times would render four `met` rows and the tool would have no basis to object.
This repo cites nothing for them.~~ — **corrected (2026-10-17, issue #798):**
that was true of klt 0.6.0. klayout-tools#2718 (in 0.7.0) makes items 1, 2, 9
and 10 accept only an **artifact-anchored** `generic` envelope: it declares
`t1_item`, pins the audited artifact by path and content hash, and the row is
`met` only while that artifact still re-hashes to the pin. CI now pins 0.9.2 (which carries 0.7.0's envelope support)
and this repo cites such envelopes for items **1** and **9** per partition
(`1.analog`, `1.digital`, `9.analog`, `9.digital`) and for item **10** once
(it is a repository property, so the bare `10` key serves both partitions).
Six of the 22 T1 rows were `met` from #798; item **2** followed on 2026-11-20
(issue #1080) with one shared envelope cited as `2.analog` and `2.digital` —
produced by `klt signoff --attest 2` itself, not by `t1_attest.py` (see
below). Eight of the 22 T1 rows are now `met`; the other fourteen are
unchanged (`no_evidence`).

What these envelopes pin, all under `signoff/attest/` — items 1, 9 and 10
produced by `signoff/t1_attest.py` (stdlib only), item 2 by klt itself:

- **Item 1** — per partition, the committed schematics and symbols, the xschem
  setup, and the netlists derived from them under `design/netlist/`. The
  digital partition is full-custom (DR-008), so its item 1 is the Analog
  column's artifact, schematic plus derived netlist. The freshness gate is the
  `./design/netlist.sh --check` step CI's `pdk-checks` already runs; the script
  refuses to attest if that step is gone. `pfd_cp` is exported per evidence
  record and has no committed netlist, so the analog inventory says so rather
  than implying coverage.
- **Item 2** — one shared envelope, `item-2.evidence.json`, cited for both
  `2.analog` and `2.digital`: the digital partition is full-custom (DR-008),
  so its item 2 is the Analog column's artifact — the same committed stream,
  not a separate digital one. It is the one envelope here produced by klt
  itself (`klt signoff --attest 2`, klayout-tools#4188, on the pin since the
  0.9.2 bump): it pins
  `layout/evidence/pll-top-layout/pll_top.gds` by content hash, records the
  assembly generator (`python3 -m pll_top.top_level.assemble`, the entry
  point `layout/harness/reproduce.py` re-runs) and that generator's geometry
  digest, and asserts three mechanical stream properties only — readable,
  non-empty top cell, dbu on grid. What it does **not** claim: the stream
  still carries the inherited `MIMTM.3` on the loop filter's C2 and has no
  matching top-level LVS (items 3 and 4; #753, #149), and when #753 swaps C2
  to the option-B device the GDS hash changes and this row goes
  `stale_evidence` until re-attested — the intended behaviour, not an
  exemption.
- **Item 9** — per partition, every `sim/<slug>/` campaign that has a committed
  record, with its `testbench*/` files hash-pinned, a cold-start command, the
  PDK revision CI installs, and the xschem and klt pins. `ngspice` is recorded
  as **unpinned** (CI installs apt's); each evidence record states the version
  it ran on. The closed-loop `pll_top` campaigns are carried by the analog
  partition.
- **Item 10** — `README.md`, `CONTRIBUTING.md`, `LICENSE`, `spec/pll.md`, and
  the CI commands (`sim/selftest.sh`, `design/netlist.sh --check`, this
  directory's two `--check`s). `README.md` and the workflow are edited often
  and are audited, not hash-pinned.

**`--attest` is used for item 2 only.** The pinned release carries it
(`klt signoff --attest` first shipped in klt 0.8.0; 0.9.2 extends it to items
2 and 8), and item 2's envelope is its output — the checks it runs for a
layout stream (readable, non-empty top cell, dbu on grid) are read-only
stream properties, so none of the concerns below apply. Items 1, 9 and 10
keep their envelopes with `t1_attest.py`, because for those the tool-produced
form *executes* what the inventory declares -- an item-9 attestation runs
each campaign's cold start, an item-1 attestation runs the declared netlist
freshness command -- which would turn CI's stdlib tree-vs-inventory check
(which runs before klt is even installed) into a re-export and simulation
campaign, and because upstream's docs make re-attesting the repo owner's
sign-off action rather than the mechanical regeneration this repository's
`--check` loop relies on. Switching producer for those items is a CI-shape
decision of its own, not a rider on a pin bump.

**Why there is a second check.** The grader re-hashes only the inventory a
citation pins, so editing a schematic or a testbench would not by itself change
`tier-report.json`. `python3 signoff/t1_attest.py --check` (a CI step, with the
negative controls in `signoff/tests/test_t1_attest.py`) re-derives every
inventory from the tree and fails until `python3 signoff/t1_attest.py` and
`bash signoff/run-signoff.sh` are re-run. A `met` here means "the inventory is
complete, consistent and current", not "every result passes".

**Still uncited:** items 3-8 and 11, which need `klt` verb envelopes this
repo does not have. **Coordination:**
the PDK re-pin (#789) changes the revision item 9 records; whichever lands
second re-runs `t1_attest.py`.

Two further things the report does **not** say, which belong with any claim
made from it:

- **Item 5 needs a ratified spec.** `spec/pll.md` is ratified with amendments
  (#1, DR-007), but two rows — lock time (row 9) and lock detector (row 16) —
  are explicitly carved out and remain unratified. A future item-5 citation
  covers those two rows only when they are.
- **Items 3 and 4 report their coverage, they do not grade it.** When a DRC or
  LVS citation eventually lands here, a `met` verdict will not by itself mean
  the deck's rule-free layers or an `unchecked` `power_connectivity` were
  disclosed. Those disclosures have to be written into the claim, not inferred
  from the row.

## Which checklist this is graded against

**Corrected (2026-09-26, issue #564).** `run-signoff.sh` no longer passes
`--tiers-doc`. It grades against the checklist bundled inside the pinned `klt`
release itself — klt 0.6.0, whose bundled `docs/design-evidence-tiers.md`
carries all eleven T1 items — and the vendored bridge copy that used to live in
this directory has been deleted, exactly as its own stated deletion condition
("once a released `klt` bundles an eleven-item checklist") required. The
report's `source_doc` now reads `docs/design-evidence-tiers.md` and its
`source_doc_content_hash` is the bundled file's hash,
`sha256:63eeec72e3d849761cf32dcf091af5728b069b1515e32bb3138e9454303671e5`.

That also closes the bridge's first stated limit (below, struck). Because the
report pins the bundled checklist's hash, a future `klt` pin bump that ships an
amended checklist re-renders a different report and fails CI's `--check` until
someone re-renders it — so an upstream amendment can no longer arrive silently
through the pin. **No separate re-hash guard was added**, because there is no
longer a vendored copy for one to guard. What this does *not* do: the
`--check` failure only says the report changed; re-reading the checklist diff
at that moment is still a deliberate act, as the next section is.

The re-render against the bundled checklist changed four lines of
`tier-report.json` and no verdict: `source_doc`, `source_doc_content_hash`, and
item 11's `notes` entry on each of its two partition rows (its `text`
is unchanged). ~~All 22 T1 rows are still
`unmet` / `no_evidence`, and all 22 still read `graded_by_build: true`.~~ —
**corrected (2026-11-23, issue #1108):** both halves held at that re-render
(PR #577, the klt 0.6.0 regrade) and stayed true until #798 began clearing
rows; the first half no longer does. Re-derived from the committed
`signoff/tier-report.json` at `ace44545` (2026-11-23): the 22 T1 rows read
8 `met` (reason `null`), 13 `unmet` / `no_evidence`, and 1 `unmet` /
`partial_coverage` (item 5 digital). The `graded_by_build: true` half still
holds — all 22 rows read it.

### Item 11 under the klt 0.6.0 checklist

The vendored copy had fallen behind the klt 0.6.0 bundle by three unified-diff
hunks (`diff -u signoff/design-evidence-tiers.md` against the installed
wheel's `klayout_tools/data/design-evidence-tiers.md`):

1. **Mixed-signal partition boundary** — a new, optional manifest field,
   `partition_boundary` (klayout-tools#2278), which the report echoes onto
   every row of the partition it names. It is reported, not graded. This
   repo's manifest does not declare it yet; the boundary is stated in prose in
   "Block kind" above.
2. **Item 11, power delivery** — the substantive change, read below.
3. **Staleness** — every citation now reports `input_verified: true | false |
   null` (klayout-tools#2196): whether `klt signoff` re-hashed the artifact
   itself rather than only comparing the envelope's self-reported hash. Never
   graded on. ~~This manifest cites nothing, so no row carries it.~~ —
   **corrected (2026-11-23, issue #1108):** the manifest now carries eight
   evidence keys — seven over the six `signoff/attest/` envelopes (item 2's
   is shared by both partitions) and `5.digital` over three `klt sim`
   artifacts — and its citations do report the field: the eight `met` rows'
   citations each read `input_verified: true`; item 5 digital's three
   `klt sim` citations read `input_verified: null`.

~~Item 11's notes gained, among other things, two rules that bear on the only
item-11 evidence this repository has — the `vco_block` supply spec and report
under `layout/evidence/vco-layout/` (see "Why the remaining rows are `unmet`"). Neither
is cited, so neither changes today's verdict; this is what they would render
if they were. The ERC half was checked by calling klt 0.6.0's own item-11
supply-spec grader (`klayout_tools.signoff._resolve_erc_supply_spec`) on the
committed report and spec directly. A full manifest run cannot reach that code
path here: item 11 also requires a `klt lvs` envelope, none exists, and the
grader returns `wrong_kind` for a set without one before it reads the ERC
half.~~ — **corrected (2026-11-16, issue #929):** ~~both halves of the item-11
pair now exist for exactly one cell — `lock_detector` has
`layout/evidence/lock-detector-layout/erc-report.json` and
`layout/evidence/lock-detector-layout/klt-curated-930/lvs-report.json`
(`status: match`) — and the pair is still not citable: that ERC envelope is
`status: not_checked`, like all five committed ERC reports (the antenna half
of every one was skipped, each entry `missing_antenna_pdk`), so there is no
passing ERC half for the grader to read.~~ — **corrected (2026-11-17, issue
#929):** ~~both halves of the item-11 pair now exist for three cells —
`lock_detector` (`layout/evidence/lock-detector-layout/erc-report.json` +
`klt-curated-930/lvs-report.json`, `status: match`), `pfd_cp`
(`layout/evidence/pfd-cp-layout/erc-report.json` +
`klt-curated-945/lvs-report.json`, `status: match`) and `vco_block` (ERC
report + topology-only LVS `match`; its ERC half carries the
`supply_not_continuous` finding named below) — and no pair is citable:
every committed ERC envelope is `status: not_checked` (the antenna half of
every one was skipped, each entry `missing_antenna_pdk`), so no cell has a
passing ERC half for the grader to read — and past that skip, `pfd_cp`'s ERC
half renders `supply_spec_disclosed_tool_limitation` (its `PROOF-erc.md`),
so its pair is uncitable twice over.~~ — **corrected (2026-11-20, issue
#1082):** the antenna half has now been graded on all five cells — dated
`erc-antenna-20261120/` records beside each committed report, produced on
the pinned `klayout-tools==0.9.2` with `--pdk gf180mcu` (the table
2AMLogic/klayout-tools#4003 added) and a spec copy per cell whose stackup
names are the table's canonical `Metal*` spelling (the exact-name lookup
that makes that necessary is
[2AMLogic/klayout-tools#6976](https://github.com/2AMLogic/klayout-tools/issues/6976)).
Antenna coverage is now checked everywhere, skipped nowhere
(`divider_chain` 420/0, `vco_block` 145/0, `pfd_cp` 219/0,
`lock_detector` 117/0, `pll_top` 1380/0). `divider_chain` comes back
`status: clean`; the other four read `status: violations` whose verdicts
are all one corroborated false-positive class — gate nets that also carry
source/drain junctions (supply rails, a driven delay node), which the
table's documented no-diode-credit cumulative-area model flags
([2AMLogic/klayout-tools#6975](https://github.com/2AMLogic/klayout-tools/issues/6975))
and the PDK's own `antenna.drc` (run on each GDS, committed in each dated
dir, zero violations) clears. Calling the pinned item-11 grader
(`_resolve_erc_supply_spec`) on the new envelopes resolves the ERC half
of `vco_block`, `divider_chain` and `lock_detector` (reason `None`, no
supply finding); ~~`pll_top` and `pfd_cp` render
`supply_spec_disclosed_tool_limitation` — quoted verbatim in each dated
`RECORD.md`. Removing the marker needs a well-class marker layer or an
upstream fix
([2AMLogic/klayout-tools#2540](https://github.com/2AMLogic/klayout-tools/issues/2540));
no open issue in this repository owns that removal (the gap is unowned).
So "no passing ERC half for the grader to read" is no longer the
blocker for three cells; what remains is the pairing/citation decision
(#149 / #987 own the LVS half), and the two disclosures, which are
deliberately not relaxed.~~ — **corrected (2026-11-24, issue #1113):**
klt 0.9.2 added the well-side box selectors
(`well_requires_boxes` / `well_excludes_boxes`) that #1085 (closed by
#1095) used to replace each cell's disclosure with a declared `ties[]`
partition, recorded with its own envelope and spec copy in each dated
`erc-ties-20261121/` directory; on those envelopes the pinned grader
resolves the spec (`pll_top`: 5 supply nets, `tie_count: 5`; `pfd_cp`:
2 / 2) and each `RECORD.md` quotes the reason verbatim as
`supply_not_continuous` — an `erc.missing_tie` on the `PSRC` dump-buffer
tub, whose real tap no in-stream label names for `klt erc` to credit.
Both cells are item-11 `unmet` by measurement now, not by disclosure;
what remains is the pairing/citation decision (#149 / #987 own the LVS
half). The five committed `erc-report.json` files are
byte-unchanged; the dated directories are the record.

- **A spec declaring no `ties[]` now renders `supply_spec_incomplete`.** The
  committed `erc-supply-spec.json` declares no `ties[]` and no
  `ties_disclosure`, and the grader returns exactly that reason for it. The
  spec's own `_ties_omitted` note gives klayout-tools#2169 (a `ties[]` bug that
  falsely merged routed supplies) as the reason for omitting them; that bug was
  fixed upstream on 2026-09-20, so the rationale no longer holds. Adding a
  `ties_disclosure` to the spec file would not change the reason on its own:
  0.6.0 reads the disclosure from the ERC *envelope's* recorded coverage, and
  the committed report was produced by a 0.5.0 build that records none. The
  route to a graded item-11 ERC half is a fresh `klt erc` run on 0.6.0 with
  `ties[]` declared, which is #565's work, not this directory's.
- **`VDD_VCO`'s second island no longer reads as a confirmed defect.** The
  report's one supply finding is `erc.unconnected_net`: `VDD_VCO` resolves to
  two islands. The new item-11 caveat (klayout-tools#2180) says a multi-island
  finding on a well-tap-strapped supply is not a confirmed power-delivery
  defect on its own, and asks for a cross-check against an independent,
  device-aware LVS extraction whose deck does not join nets by label alone
  (naming a bare `connect_implicit('*')` as the trap). That cross-check is
  already committed: `layout/evidence/vco-layout/PROOF-433-vdd-island-fix.md`
  identified this PDK deck's `connect_implicit('*')` name-join, bypassed it by
  counting geometric islands of the extracted `VDD_VCO` net's own shapes on
  every extracted layer including the n-well, and found the remaining island
  (`vtoi_core`'s bottom tap band) joined to the rest through the continuous
  n-well. Under the caveat, then, that island is a false positive of the
  metal-only model, which is what `PROOF-erc.md` already concluded. **The
  caveat is guidance for a reader, not a grading exemption:** the grader still
  returns the `VDD_VCO` finding as a supply finding, and would render
  `supply_not_continuous` for it once the `ties[]` rule above was satisfied.
  (It checks `ties[]` first, so today the finding is masked by
  `supply_spec_incomplete`.) Whether declaring `ties[]` in a 0.6.0 re-run also
  merges the second island in `klt erc`'s own model is not verified here.

Net: item 11 is `unmet` for this block for more reasons than the row's
`no_evidence` says, and none of them is a known power-delivery defect.~~ —
**corrected (2026-09-26, issue #588):** the above described `vco_block` as the
only block with item-11 evidence, and worked out what its ERC half would
render by calling the grader directly, because no fresh run existed yet. PR
#587 (issue #565) did that fresh run, on the klt version CI pins, for
`vco_block` and the three blocks that had none — `pfd_cp`, `divider_chain`,
`lock_detector`. Each block's own `PROOF-erc.md` under `layout/evidence/` is
now the record of what the grader renders for it; this section summarizes
rather than re-derives them:

- **`vco_block`** (`layout/evidence/vco-layout/PROOF-erc.md`): the `ties[]`
  rule above is now satisfied — a real declaration, not the closed-bug
  rationale this section used to describe — but `VDD_VCO` still resolves to
  two electrical islands under `klt erc`'s metal-only model, so the grader
  renders `supply_not_continuous`, unmasked. Cross-checked against an
  independent, device-aware LVS extraction as klayout-tools#2180's caveat
  requires (`PROOF-433-vdd-island-fix.md`, reused rather than re-run): the
  second island is real silicon, joined to the first through the shared
  n-well, and not a power-delivery defect — but `klt erc` has no
  well-mediated-continuity model to credit that with, so the block stays
  `unmet` for this precisely named, non-defect reason.
- **`pfd_cp`** (`layout/evidence/pfd-cp-layout/PROOF-erc.md`): the
  supply-continuity finding is clean, but the block's dual-biased well cannot
  be expressed as a single `ties[]` takeoff, so the spec discloses the
  omission (`ties_disclosure`, `kind: "tool_limitation"`) rather than
  declaring or silently omitting it. ~~The grader renders
  `supply_spec_disclosed_tool_limitation` — an honest disclosure, still
  `unmet`. The underlying gap in `ties[]`'s well-side selector is filed
  upstream (klayout-tools#2540, klayout-tools#2541), not tracked in this
  repository.~~ — **corrected (2026-11-24, issue #1113):** klt 0.9.2's
  well-side box selectors express the split, and #1085 (closed by #1095)
  declared it in a dated `erc-ties-20261121/` spec copy; on that
  envelope the grader's reason is the measured `supply_not_continuous`
  (an `erc.missing_tie` on the `PSRC` tub), so the block is `unmet` by
  measurement, not by disclosure.
- **`divider_chain`** and **`lock_detector`** (their own `PROOF-erc.md`
  files): both declare and check a real `ties[]` entry with zero
  `erc.missing_tie` findings, and both declared supplies resolve to exactly
  one labelled island — the ERC half's supply-continuity finding is clean for
  both.

~~None of the four is cited in `signoff/block-manifest.json`, so none of this
changes `tier-report.json`'s verdict today, and citing `divider_chain` and
`lock_detector` — the two blocks with no adverse ERC-half reason at all —
would not be enough on its own either: item 11 also requires a `klt lvs`
envelope, none exists for any block, and the grader returns `wrong_kind` for a
set without one before it reads the ERC half at all (see "Scope note" in each
`PROOF-erc.md`).~~ — **corrected (2026-11-16, issue #929):** none of the five
committed ERC envelopes is cited, so the verdict is unchanged, and the grader
still returns `wrong_kind` for a cited set without an LVS half before it reads
the ERC half at all (see "Scope note" in each `PROOF-erc.md`). But "no `klt
lvs` envelope exists" is no longer the blocker: ~~`lock_detector` now has both
halves of the pair committed — `layout/evidence/lock-detector-layout/erc-report.json`
and `layout/evidence/lock-detector-layout/klt-curated-930/lvs-report.json`,
the latter a `match` produced by #930. It stays uncitable for the ERC half's
sake: its envelope is `status: not_checked` — the antenna half of every
committed ERC report was skipped (`missing_antenna_pdk`) — so there is no
passing ERC half to pair it with. `divider_chain` still has the clean ERC
half but no LVS envelope; `vco_block`'s ERC half carries the
`supply_not_continuous` finding named above and its LVS `match` is
topology-only (its `RECORD.md` states no device value was compared);
`pll_top` has block-scoped ERC and DRC envelopes and no LVS envelope at
all.~~ — **corrected (2026-11-17, issue #929):** `lock_detector` and
`pfd_cp` now have both halves of the pair committed —
`layout/evidence/lock-detector-layout/erc-report.json` +
`klt-curated-930/lvs-report.json` (`match`, #930) and
`layout/evidence/pfd-cp-layout/erc-report.json` +
`klt-curated-945/lvs-report.json` (`match`, #945) — and both stay
uncitable for the ERC half's sake: the envelopes are
`status: not_checked` — the antenna half of every committed ERC report was skipped
(`missing_antenna_pdk`) — so there is no passing ERC half to pair with
either. The per-cell picture: ~~`divider_chain` still has the clean ERC half
but no LVS envelope;~~ — **corrected (2026-12-25, issue #1217):**
`divider_chain` now has both halves on file: the clean ERC envelope
(`layout/evidence/divider-chain-layout/erc-antenna-20261120/erc-report.json`)
and a curated-deck LVS `match` on the same GDS
(`klt-curated-1217/lvs-report.json`: 215/215 nets, 452/452 devices,
`error_count: 0`). Neither is cited in `signoff/block-manifest.json`, so no
verdict changes. `vco_block`'s ERC half carries the
`supply_not_continuous` finding named above and its LVS `match` is
topology-only (its `RECORD.md` states no device value was compared);
~~`pfd_cp`'s ERC half renders `supply_spec_disclosed_tool_limitation` (its
`PROOF-erc.md` names the unexpressible dual-biased well), so it stays
uncitable even once the antenna half is satisfied;~~ — **corrected
(2026-11-24, issue #1113):** `pfd_cp`'s ERC half is graded on a declared
`ties[]` partition since #1085 (closed by #1095) and carries the
measured `supply_not_continuous` (its `erc-ties-20261121/RECORD.md`);
`pll_top` has block-scoped ERC and DRC envelopes and no LVS envelope
at all.

~~Net: item 11 is `unmet` for every block, for reasons that are now precisely
named per block rather than uniform, and none of them is a known
power-delivery defect. The one gap left with no open owner is the `klt lvs`
envelope itself.~~ — **corrected (2026-11-16, issue #929):** ~~the summary
stands except for its last clause. #930 closed that gap by committing the
`lock_detector` LVS envelope, and `vco_block`'s topology-only LVS `match` was
already on file; what remains for every block is citability, not existence —
nothing is cited in the manifest, and no committed ERC envelope renders a
passing ERC half (all five are `status: not_checked` on the antenna half).~~
— **corrected (2026-11-20, issue #1082):** the last clause is superseded:
every cell now has an antenna-graded ERC envelope (its dated
`erc-antenna-20261120/` record), and the pinned grader resolves the ERC
half of `vco_block`, `divider_chain` and `lock_detector` with no reason at
all — `divider_chain`'s is `status: clean` end to end, and the `violate`
verdicts on the other four are the corroborated no-diode-credit false
positives of 2AMLogic/klayout-tools#6975 (the PDK's own `antenna.drc`
clears every one of them; the corroboration runs are committed beside
the envelopes). Item 11 remains `unmet` for every partition row — the
manifest still cites nothing — and the honest blockers are now: the
pairing/citation decision for the three resolved cells (#149 / #987 own
the LVS half), ~~and the `supply_spec_disclosed_tool_limitation`
disclosures on `pll_top` and `pfd_cp` (#1085 owns their removal; they
are deliberately not relaxed to manufacture a pass).~~ — **corrected
(2026-11-24, issue #1113):** and, for `pll_top` and `pfd_cp`, the
measured `supply_not_continuous` reason each
`erc-ties-20261121/RECORD.md` quotes: #1085 (closed by #1095) declared
their `ties[]` partitions on the klt 0.9.2 box selectors, and the
finding the declaration computes — the `PSRC` dump-buffer tub's tap,
which no in-stream label credits — blocks item 11 by measurement, not
by disclosure.

### Superseded: why the checklist was vendored here

The section below is kept for its history and struck, per this repository's
convention for withdrawn claims. Every present-tense statement in it is false
as of issue #564; the correction is the section above.

~~`run-signoff.sh` passes `--tiers-doc signoff/design-evidence-tiers.md` rather
than using the checklist bundled inside the installed `klt` wheel. The released
wheel (`klayout-tools` 0.5.0, released 2026-09-15) bundles a **ten**-item
checklist; T1 item 11 landed upstream on 2026-09-17 (klayout-tools#2025). Graded
against the bundled copy this block renders 20 rows and item 11 does not exist
at all — which is exactly the silent staleness this directory is here to
prevent. (The underlying release lag is upstream's own klayout-tools#2173, not
something this repo can close.)~~ — **corrected:** CI pins klt 0.6.0, whose
bundled checklist has eleven items and renders 22 T1 rows for this block.

~~`--tiers-doc` is `klt signoff`'s own documented override for this, so the
vendored copy is a bridge, not a fork. It is a byte-for-byte copy of
`2AMLogic/klayout-tools` `docs/design-evidence-tiers.md` at commit
`428951e036935d37161732adb55915049c598cc4` ("feat(signoff): add T1 item 11,
power delivery (structural) (klayout-tools#2057)", 2026-09-19), sha256
`275964ed6cdc3ed57566710540daa76beb26c1b67fb4b3dbf598d05b640a7ce0`. It carries
no local edits and must not acquire any: the checklist is upstream's to write,
and an edit here would be this repo grading itself against its own rules.
**Delete this file and the `--tiers-doc` flag once a released `klt` bundles an
eleven-item checklist.** Editing it is caught immediately — every item's text
is copied verbatim into `tier-report.json`, so any change re-renders the report
and fails CI's `--check`.~~ — **corrected:** the copy was also stale — three
hunks behind the 0.6.0 bundle, all read above — and both it and the flag are
deleted.

Two limits of the bridge, stated rather than assumed:

- ~~Because item text is baked into the committed report, a *silent* upstream
  amendment to the checklist is not detected here — only a change to this
  pinned copy is. Re-pinning is a deliberate act, and re-reading the diff is
  part of it.~~ — **corrected:** with no pinned copy, an amended checklist
  arriving through a `klt` pin bump changes the report's
  `source_doc_content_hash` and fails `--check`.
- ~~klt 0.5.0 parses and renders item 11's row but has none of item 11's grading
  logic (its compound array-of-citations evidence entry, its `erc` /
  `place-and-route` accepted kinds). With no citation the row is `unmet` either
  way, so the verdict is correct today — but **do not cite item 11 evidence
  against 0.5.0 and read the result as graded.** Filed upstream as the friction
  issues named below.~~ — **corrected:** CI pins 0.6.0, which implements item
  11's grading, and the committed report says so mechanically: item 11 reads
  `graded_by_build: true` on both partition rows.

## Item 6: statistical evidence (`klt yield`)

Item 6's own text (`signoff/tier-report.json`, both partition rows, read
against klt 0.6.0's bundled `docs/design-evidence-tiers.md`,
`source_doc_content_hash:
sha256:63eeec72e3d849761cf32dcf091af5728b069b1515e32bb3138e9454303671e5`):

> …Where it does apply, MC runs need a recorded seed, sample count, a
> deterministic negative control, and results combined with (not instead of)
> process corners (#344). A `klt yield` JSON report — a yield estimate with
> its confidence interval, sample-size verdict, and Cpk/sigma-to-spec against
> the row's own limits — is the machine-checkable evidence for this item
> (`klt signoff`'s tier-verdict mode grades it the same way it grades the
> deterministic items above).

That is a second, independent requirement layered on top of the four
sub-criteria (seed, sample count, negative control, corner combination)
`#127`'s item-6 text already assesses: a `klt yield` JSON envelope citing a
yield estimate, its confidence interval, a sample-size verdict, and
Cpk/sigma-to-spec against the *row's own limits*. This section names that
requirement the way "Item 11 under the klt 0.6.0 checklist" above names item
11's structural gap. It does not restate or revisit `#127`'s four-criteria
assessment, and it does not move `#127`'s item-6 checkbox (#594).

**Exercised as of #1081: the evidence is committed and cited.** The
per-draw CSVs of the two genuine Monte Carlo campaigns above are derived
into `klt yield` sample-set documents and envelopes under
[`signoff/yield/`](yield/) (`klt yield-csv` + `klt yield`, on the pinned
0.9.2 release with the `klt-yield-native` wheel), and
`signoff/block-manifest.json` cites them for item 6 with a declared row
set. The verdicts, and what still blocks `met`, are recorded below
("Item 6 today: the machine verdicts"). ~~**Unreachable on
the pinned install, regardless of citation.** `klt yield`'s statistics run in
a separately built `klt_yield_native` Rust extension that is not published as
a prebuilt wheel and is therefore unreachable from a single-package `pip
install`/`uv tool install` — including its git-pinned `@git+…` form — on the
klt version CI pins (`klt 0.6.0`), verified on this fleet host:~~ —
**corrected (2026-11-20, issue #1079):** upstream now publishes the extension
as the prebuilt `klt-yield-native` wheel (0.1.0 on PyPI since 2026-11-05:
manylinux x86_64 and macOS arm64, abi3), and CI's "Install klt" step installs
it beside the pin — `pip install 'klayout-tools==0.9.2'
'klt-yield-native>=0.1.0,<0.2'` — so in the CI environment
`import klt_yield_native` succeeds and `klt yield` runs. The pin is kept as
the literal `klayout-tools==<version>` token on that line (the second
requirement rides beside it) because the three pin readers —
`run-signoff.sh`, the netlist job's pin grep, and `t1_attest.py` — all match
that literal. What the gap looked like while it existed, on this fleet host:

```
$ klt --help | grep -A1 '^ *yield'
    yield               Monte Carlo sample set + spec limits -> yield estimate
                        with CIs (needs a separately built Rust extension)
$ .../klayout-tools/bin/python -c "import klt_yield_native"
ModuleNotFoundError: No module named 'klt_yield_native'
```

`klt yield`'s own evidence was **klayout-tools#2531** ("Friction:
`klt_yield_native` still has no prebuilt wheel after two closed friction
reports asking for one") — filed from other work, not from this repository,
and cited here rather than re-filed, per this repository's friction protocol;
closed on 2026-10-03 once the wheel was published, and its recurrences are
closed too. Two related friction reports record the consequence this item
carried while the gap existed: **klayout-tools#2466** ("`klt yield`'s native
extension is unreachable from every published release, so `klt signoff`'s
kind-restricted T1 item 6 is ungradeable for a release-pinning consumer")
and **klayout-tools#1061** (the same gap for the git-pinned install method).
Host policy still forbids agents on this fleet from changing host-wide tool
installs, which is why the fix here was the CI pin-step change plus a
throwaway venv, not a host install.

**Which spec rows are statistical, named explicitly.** The checklist's
converse obligation is that a block whose spec has no statistical row must
say so explicitly rather than omit the item; this block's spec *does* have
statistical rows, so the obligation here is to name which ones, since
`spec/pll.md` does not itself mark any row as statistical — the set below is
assembled from where each row is actually checked, not from spec annotation,
and is not a spec change:

- **The up/down mismatch budget, terms 1–4**
  (`design/README.md#up-down-mismatch-budget`): DC UP/DN current mismatch,
  effective UP/DN switching-time skew (and its mid-window sub-case), residual
  net charge per reference cycle, and the resulting static phase offset.
  Checked against `|mean| + 3σ` at the worst corner by `sim/mc-cp-mismatch`'s
  Monte Carlo campaign (#15), most recently
  `sim/mc-cp-mismatch/records/20261228-123958-9780310.md` (#1092) — recorded
  seed count n = 200/corner over **21 corners**: nominal plus all 20 vertices
  of the process × temperature × supply box, so every MOS bundle appears at
  both temperature and both supply extremes. That record supersedes
  `20260923-095854-1655e11.md`, which carried the same n over a 3-point
  diagonal subset; three of the four terms' binding corner moved to a point
  the subset did not contain, two of them onto a newly added mixed bundle, so
  the corner-combination sub-criterion is now satisfied by coverage rather
  than by a subset argument. All four terms still PASS. ~~`sw_stat_mismatch =
  0` decks are the systematic-only negative control, and #597's record re-ran
  that control at `fs`/125 °C/2.97 V, a bundle no earlier record of this
  campaign visited.~~ — **corrected (#602):** an *available* deck, or a
  manual re-check of one at however many corners, is not a control. The
  committed control is `sim/mc-cp-mismatch/records/20260927-093235-b994116.md`
  and its `corners/20260927-093235-b994116/negative_control.csv`; see "Item
  6(c)" below.
- **The VCO band-select mirror mismatch** (`sim/vco-tuning-range`,
  #146/#482/#597/#622): device-level Monte Carlo at nominal PVT, N = 25/band at the
  two cascade extremes (`sim/vco-tuning-range/records/20260817-143524-0e9cfc9.md`);
  band 0's own-corner closure at N = 100
  (`sim/vco-tuning-range/records/20260923-084925-1655e11.md`, #482);
  `sim/vco-tuning-range/records/20260927-081930-d004d5b.md` (#597), the first
  record here to draw **two band codes from one mismatch draw** — both sides of
  the B0→B1 adjacent pair in one netlist parse, so the coverage-hole inequality
  is measured as a per-draw ratio (1.28193 at its own one-sided 3σ tail against
  a 1.0 floor, N = 200) instead of proxied by one band's relative dispersion;
  and `sim/vco-tuning-range/records/20260927-220631-546a397.md` (#622), which
  widens that joint draw from **one point to an 11-point grid** — N = 200 per
  point, 2200 draws — spanning **all five MOS bundles**, all four vertices of
  the temperature × supply box at the thinnest bundle, and four of the seven
  adjacent pairs. All 11 points PASS; the binding point is `ss`/125 °C/3.63 V
  on **B3→B4** at 1.13935, not the B0→B1 pair the campaign had sampled until
  then.
  The two earliest records' percentage-of-mean proxy is retired by the joint
  draw: the pair's two frequencies are strongly correlated, so the
  independent-draw treatment those records were limited to double-counts
  common-mode dispersion — on #622's grid that treatment would have failed
  10 of the 11 points the joint statistic passes.
  **Two findings the single-point predecessor could not have produced**, both
  derived in the record from its own committed `per_point.csv` rather than
  asserted: (i) mismatch did **not** move the binding point off the
  deterministically thinnest corner — previously an assumption, now a
  measurement over 11 points; and (ii) ρ is a property of the **band pair**,
  not of the corner. Holding the pair at B3→B4 and varying bundle, temperature
  and supply moves ρ only over 0.8874–0.8996 (width 0.0122), while holding the
  corner fixed and varying the pair moves it over 0.8921–0.9958 (width 0.1037,
  8.5× wider). That matters because less common-mode cancellation eats more
  margin: the B3→B4 points keep ~42–56 % of their systematic overlap margin
  against ~88 % at B0→B1, which is why the binding pair moved and why the
  pre-#622 campaign was reading this claim at its most favourable pair.
  All four sample records discharge the
  negative-control sub-criterion by *citation* to `sim/mc-cp-mismatch` ("Not
  re-derived here"); the campaign's own committed control is
  `sim/vco-tuning-range/records/20260927-214737-546a397.md` (#602, widened by
  #622), covering all **25** (corner, temperature, supply, Vctrl, band) points
  the four sample records draw at — the three the earlier control covered plus
  the 11-point grid decomposed into its single-band ends — 75/75 legs PASS.
- **The random period-jitter bound** (`spec/pll.md`'s period-jitter row,
  [DR-032](../spec/decision-records/DR-032-random-period-jitter-bounded-over-the-grid.md)) —
  new since DR-032 superseded DR-020 Decision 1 and DR-023 Decision 2's "not
  obtainable on this toolchain" finding.

  **This third row is statistical in kind but not in evidence shape, and that
  distinction matters here.** The first two rows are genuine Monte Carlo
  campaigns: repeated, seeded per-device-mismatch samples read out as a
  scalar per `(corner, seed)` — exactly what a `klt yield` sample-set
  document's `measurements[].samples` array is shaped to carry.
  `sim/period-jitter/random-bound/` is not that: it is a deterministic
  noise-injection/ISF bound computed once per corner (each committed
  `results/*.json` holds one corner's per-device power-spectral-density and
  ISF-integral quantities, with no `seed` field and nothing sampled), not a
  population of repeated stochastic trials. DR-032 says as much itself — "No
  *estimate* of the random half exists… the bound does not need [the ISF
  route's ingredients]." A bound derived this way has no sample array for
  `klt yield` to consume regardless of the extension: it is a different
  *evidence shape* than item 6's clause anticipates, not merely an unreached
  one. Recorded here so the gap this row carries is not read as "the same
  problem, times three" when it is a narrower one for two of the three rows
  and a shape mismatch for the third.

### Item 6(c), the negative control: which form this repository scores, and which rows have it

Item 6's text names four sub-criteria — recorded seed, sample count,
deterministic negative control, combined with (not instead of) process
corners. Its middle clause, "deterministic negative control", does not say
whether a control *described in a record* counts or whether it must be a
*committed artifact*. This repository scores the **committed-artifact form**,
and this section is where that reading is written down, because a checklist
sub-criterion nobody has had to adjudicate is one that will be adjudicated
differently by the next two readers.

The reason is not a preference between two equally good shapes. It is
`CLAUDE.md`'s founding rule — *"Verification is the product: no claim without
a testbench"* — and item 9 of this same checklist, *"every claimed
measurement's testbench committed, documented cold-start invocation"*. A
manual invocation whose result survives only as a sentence is precisely the
form those two rules exist to exclude: it cannot be re-run, cannot be
regressed, and its failure mode is silence. A control is a claim about the
campaign, so it is held to the campaign's own standard.

**Concretely, a control scores here when** (a) its runs are produced by a
committed stage of the campaign's own runner, against the campaign's own deck
and readout, (b) its measurements are committed alongside the samples they
validate, and (c) the verdict is *derived* from those committed bytes rather
than asserted in the record's prose — so a reader, or CI, can re-check it
without a simulator. `sim/README.md`'s "Statistical convention" field
describes the shape and `sim/lib/simenv.sh` implements it.

**Where each of the three statistical rows above stands today**, readable from
this table without following a citation into a third record's prose:

| Statistical row | Control | Where the bytes are | Re-check from committed bytes |
|---|---|---|---|
| Up/down mismatch budget, terms 1–4 (`sim/mc-cp-mismatch`) | **Committed** (#602) — `repeat`/`vary`/`gate`, all 4 sub-campaigns × all 3 sampled corners, 36/36 legs PASS | `sim/mc-cp-mismatch/corners/20260927-093235-b994116/negative_control.csv` + 60 raw logs; record `…/records/20260927-093235-b994116.md` | `sim/mc-cp-mismatch/testbench/run.sh --recheck-control 20260927-093235-b994116` |
| VCO band-select mirror mismatch (`sim/vco-tuning-range`) | **Committed** (#602, widened #622) — same three legs, at all 25 (corner, temperature, supply, Vctrl, band) points its four Monte Carlo records sample, 75/75 legs PASS | `sim/vco-tuning-range/corners/20260927-214737-546a397/negative_control.csv` + 125 raw logs; record `…/records/20260927-214737-546a397.md` | `sim/vco-tuning-range/testbench/run_mismatch.sh --recheck-control 20260927-214737-546a397` |
| Random period-jitter bound (`sim/period-jitter/random-bound`) | **Committed, and it always was** — a noiseless `floor` leg measured in the same deck as each point's noisy run, in all 45 committed per-point results | the `floor` object of each `sim/period-jitter/random-bound/results/transient_<point>.json` | read `floor.sigma_s` against `noisy.sigma_s` in the same file (no runner flag needed) |

Two things about that third row, both re-derived from the committed JSONs
rather than quoted: the floor leg is present at **45 of 45** points, and the
noisy-to-floor σ ratio spans **848.6×** (`ff_-40c_3.63v`) to **6632.2×**
(`fs_27c_2.97v`) — i.e. the noiseless reference's own period spread is three
to four orders of magnitude below the quantity the bound reports, at every
point. Its `validate` stage, which additionally re-runs a same-seed repeat,
has been run at **one** point (`results/validate_typical_27c_3.30v.json`), not
all 45; the per-point `floor` leg is what carries this row, and it needs no
flag to re-read.

**What this section does not do.** It does not move item 6's checkbox — but as
of #622 the reason has changed, and the change is worth stating exactly because
this paragraph has been corrected once already. **Sub-criterion (d), corner
combination, is now met on all three rows.** `sim/mc-cp-mismatch` samples
**21 of the 45** mandated PVT points (nominal plus all 20 vertices of the
process × temperature × supply box), which the statistical-rows bullet above
records as satisfying (d) by coverage rather than by a subset argument;
`sim/period-jitter/random-bound` samples all 45. `sim/vco-tuning-range` samples
**8 of the 45** — the five MOS bundles at 125 °C/3.63 V plus `ss` at the other
three vertices of the temperature × supply box — up from the **2** it visited
before #622, and the specific gap that issue named (three of the five MOS
bundles never drawn) is closed.

Eight is a *subset*, not coverage, so unlike `sim/mc-cp-mismatch` this row rests
on a subset argument — and the distinction that makes it a sound one is that the
subset is now **tested rather than assumed**. The pre-#622 single-point campaign
asserted that the deterministically thinnest corner is also where the dispersion
binds; #622's grid measured that ordering at 11 points and found it holds (the
binding point did not move), while also finding that ρ tracks the band pair
rather than the corner — which moved the binding *pair* from B0→B1 to B3→B4.
Both findings are derived in the record from its committed `per_point.csv`, not
argued in prose. The residual this row still carries is named in that record's
own "What is still not measured" field: the grid is a union of three
one-dimensional cuts, not the full 5 bundles × 4 vertices × 7 pairs cross
product, so an interaction appearing off all three cuts is unsampled.

**What still blocks `met` is therefore not (d) — it is the sample-size
verdict.** ~~What remains is producing and validating the sample-set export
itself: the deferral recorded at the end of this section, and #1081.~~
**Done (#1081):** the export exists, is validated against the campaigns' own
committed figures, and is cited; see "Item 6 today: the machine verdicts"
below. Nor does this section change any measured number: the two control
records re-measure nothing and supersede nothing, and both campaigns' sample
records keep their bytes and their verdicts. A campaign minted before #602
has no `negative_control.csv`, and `--recheck-control` says so rather than
inventing one.

### Item 6 today: the machine verdicts (#1081)

`signoff/yield/` carries the derivation and the evidence; its
[README](yield/README.md) documents the chain
(record CSV → derived CSV → sample-set document → `klt yield` envelope →
manifest citation; the manifest's `content_hash` for each citation pins the **sample-set document** under `signoff/yield/samples/` — the bytes the grader hashes — while `file` names the envelope under `signoff/yield/reports/`, and the tests regenerate every envelope from its sample set and limits). The rendered verdicts in `signoff/tier-report.json`:

- **6.analog: `unmet` / `partial_coverage`.** All five citations grade
  `met`: every measurement **passes against its own stated 3σ bound**
  (`target_sigma: 3` — the budget rows' own `|mean| + 3σ` form; worst CI
  lower bound 3.17 on term 1 at `sf`/−40 °C/3.63 V) and every measurement's
  `sample_size` reads `sufficient`. `klt yield`'s sample-size verdict at
  its documented default ±1-percentage-point CI half-width needs n ≥ 183 per
  measurement at zero failures (exact Clopper-Pearson form); the committed
  charge-pump record (`20261228-123958-9780310`, #1092) holds n = 200 per
  corner for terms 1, 2/2a, 3 and 4 — 199 for term 2/2a at
  `ss`/125 °C/2.97 V, whose seed 138 does not converge and is recorded in
  `sim/mc-cp-mismatch/testbench/nonconverged-units.txt` — and the VCO
  band-coverage citation N = 200 per point over 11 points. Before #1092 the
  four charge-pump citations graded `unmet` / `undersized_sample` at
  n = 100 and n = 16; the raise is a property of the campaign, not of the
  derivation. What keeps the row `unmet` is now only its two declared gaps,
  below. No limit, spec row or grader input was changed to make any of this
  pass — in particular `target_ci_halfwidth` stays at the default and no
  `target_yield` is declared anywhere, because the spec states none.
- **The `period-jitter/random-bound` row is declared, as a gap.** It is in
  the manifest's declared row set with `gap` text naming the shape mismatch
  (a deterministic per-corner bound, not a sampled population — DR-032), so
  even with sufficient samples the analog row tops out at
  `unmet` / `partial_coverage` until an estimate-shaped evidence route
  exists. Declaring it was chosen over omitting it: item 6 is a claim about
  every statistical row.
- **6.digital: `not_applicable`, granted — for the ratified rows only.**
  None of the digital partition's *ratified* spec rows is statistical — the
  divider ratio is a static configuration with a corner-bounded retiming
  margin. The checklist's converse obligation ("a block whose spec has no
  statistical row must say so explicitly") is discharged by the committed
  statement `signoff/yield/digital/item6-statement.json`, which accounts for
  **every ratified row** of the spec (the analog rows too, pointing at the
  analog partition's citations). The spec withholds ratification from lock
  time (row 9) and the lock detector (row 16) (`spec/pll.md` header,
  DR-007 Amendment A1), so the projection
  `signoff/yield/digital/spec-rows.json` — generated from `spec/pll.md`'s
  summary table by the same tested derivation step, stamped `ratified` —
  **excludes both**, and the statement lists them under `unratified_rows`
  with no not-applicable claim. The pinned schema has no partial-
  ratification form, so the rendered `not_applicable` verdict's
  `spec.status: ratified` and `row_count: 17` describe exactly the
  ratified rows; nothing is asserted for rows 9 and 16 until they ratify.
- **Negative controls are `not_declared` on every citation — upstream gap.**
  Both campaigns have committed, re-checkable negative controls (the table
  above), but they are CSV-record harness controls
  (`sw_stat_mismatch` repeat/vary/gate legs), not the seeded known-bad
  *variant draw* shape `klt yield`'s `negative_control` block analyses, and
  `klt yield-csv` has no way to derive one from a second per-draw CSV
  (**klayout-tools#6974**, closed upstream 2026-11-22, after the pinned
  0.9.2 release, so the capability is still absent on the pinned install).
  The grader discloses this
  (`citation.yield_campaign.negative_control: "not_declared"`) rather than
  failing on it; once this repository pins a klt release carrying
  klayout-tools#6974, the committed control CSVs are the starting material
  for declaring one properly.

**The export is no longer deferred — here is what replaced the deferral.**
The deferral recorded below was written when the native extension could not
be installed from a release: nobody could validate a candidate export
against the campaigns' own committed figures, so committing one would have
been a citation waiting to be trusted. The pinned install now runs the
statistics, and the validation the deferral demanded is exactly what
`signoff/tests/test_yield_evidence.py` does: the derived per-draw CSVs
re-derive byte-for-byte from the committed records, each sample-set
document's `derivation` block re-hashes its CSV, the committed envelope
hashes match the manifest's pins, and — the check the old deferral named
specifically — the term-1 per-draw worst-of-window selection reproduces
`design/README.md`'s own committed figure (17.5558 % signed `|mean| + 3σ` at
`sf`/−40 °C/3.63 V, n = 200) to the digit, so a flattening that silently misstated
the budget quantity the row checks would fail CI. Two capability gaps were
hit and filed rather than worked around beyond the thinnest possible step
(see `signoff/yield/README.md`): **klayout-tools#7019** (the `#` metadata
preamble every one of these record CSVs opens with breaks `klt yield-csv`'s
header line) and **klayout-tools#6974** (no CSV-route negative control
above).

*(The historical deferral text follows, struck through, because its
reasoning — the citation-that-merely-grades trap applied to the input side —
is what the validation test now guards against.)*

~~**The sample-set export: deferred, not done — and here is exactly why.**~~
~~`klt yield`'s sample-set schema (`measurements[]`, each entry
`{name, samples, limits, …}`) is parsed entirely on the Python side, ahead
of any call into the native extension~~ (confirmed on this host by feeding
the pinned `klt yield` a syntactically valid, minimal sample-set document).

*(Correction, 2026-09-27: this paragraph read* ~~"`sim/mc-cp-mismatch` samples 3
of the 45 mandated PVT points … tracked as `#597`"~~ *— written before #602's PR
was rebased onto #597's widened axis, and left standing when it merged. Both
halves were false on `main`: the campaign was at 21 points, and #597 had closed,
so the gap was described as tracked by the very issue that had closed it.
`#127`'s derivation pass found it;
`docs/lib/check-issue-reference-state.sh` did not, because its rule-3 phrase
list had "tracked at" and "tracked by" but not "tracked as" — now fixed, so this
class of stale owner fails CI here.)*

**The sample-set export: deferred, not done — and here is exactly why.** `klt
yield`'s sample-set schema (`measurements[]`, each entry
`{name, samples, limits, …}`) is parsed entirely on the Python side, ahead of
any call into the native extension — confirmed on this host by feeding the
pinned `klt yield` a syntactically valid, minimal sample-set document: it
clears the "neither a `klt sim` report … nor a sample-set document" check and
fails one step later, at the extension call itself:

```
$ klt yield /tmp/test_sample_set.json --format json
{
  "schema_version": 1,
  "error": {
    "command": "yield",
    "message": "the klt_yield_native extension is not installed -- ..."
  }
}
```

~~So *producing a well-formed sample-set document* is reachable without the
extension, exactly as the issue that prompted this section observes — the
remaining work is not blocked on the wheel. What is **not** reachable without
the extension is verifying that the document says the *right* thing. Two of
the three rows above have raw per-sample CSVs that could seed a
`measurements[]` entry: `sim/mc-cp-mismatch`'s `mc_cp_dc.csv` (term 1),
`mc_cp_switch.csv` (term 2), and `mc_pfd_cp.csv` (terms 3 and 4) for the
up/down mismatch budget — the same campaign directory's `mc_dff_ctq.csv`
holds the divider-retiming flop's own clk→Q mismatch samples, a related but
separately-tracked figure that `design/README.md` deliberately keeps out of
the four-term table — and `sim/vco-tuning-range`'s four band-select-mismatch
`mismatch.csv` records for the VCO row, the largest of which (#622's 11-point
grid) also commits a derived `per_point.csv` beside its raw per-draw rows. The third row, the period-jitter
random bound, has none, per the shape mismatch above. But the committed statistic for, e.g., term 1 is not "every row of
`mc_cp_dc.csv`" — it is the worst-corner, worst-Vctrl-point, signed
`|mean| + 3σ` figure that `sim/mc-cp-mismatch/testbench/run.sh`'s own
worst-point-selection logic derives (the same logic issue #487 corrected
once already, from a folded to a signed statistic, after the folded form was
found to read about 1.3× optimistic on the same 300 samples). A
`measurements[]` entry built by flattening the CSV without reproducing that
selection would silently misstate the very quantity `design/README.md`'s
budget table checks each term against — and there is no way to catch that
mistake locally: unlike the schema check above, `klt yield` cannot run its
own statistics here to reveal a *wrong* sample set, only a malformed one.
Committing an unverifiable derivation is the citation-that-merely-grades trap
**klayout-tools#2467** already names for the verdict side (`klt signoff`
grades a yield citation on status alone, so an undersized or mis-derived
campaign can render `met`), applied here to the input side instead: an
export nobody can validate is not evidence that would survive being read, it
is a citation waiting to be trusted. **This is deferred**, to whoever
next has a built `klt_yield_native` and can validate a candidate export
against `sim/mc-cp-mismatch`'s and `sim/vco-tuning-range`'s own committed
figures before trusting it. At that point the two exportable rows above, and
`run.sh`'s existing worst-point-selection logic, are the starting material;
the period-jitter random bound is out of scope for this particular artifact
regardless of tooling, for the reason stated above.~~ — **resolved
(#1081)**: the extension is installable from the release pin, the export is
committed under `signoff/yield/`, and the worst-of-window-selection concern
is guarded by the derivation test reproducing the committed figure (17.5558 %
at #1092's draw count).

## Negative controls

Two properties were demonstrated before this directory was committed, in the
same spirit as `layout/harness/faults.py`'s injected-violation controls: a gate
that cannot fail is not a gate.

**A pinned `content_hash` catches an artifact that changed.** A scratch
manifest citing a scratch `klt drc` envelope with a matching pinned hash graded
`met`. Changing only that envelope's `provenance.input.content_hash` — the
artifact moving on underneath a manifest that still pins the old revision —
re-graded the same row:

```
fresh : met   None            {'kind': 'drc', 'check_status': 'clean', …}
stale : unmet stale_evidence  None
```

**CI's `--check` catches a report that no longer matches its manifest.**
Editing one field of the committed `tier-report.json` and re-running
`bash signoff/run-signoff.sh --check` exits 1 and prints the diff:

```
-  "t1_met_count": 99,
+  "t1_met_count": 0,
```

**The item-2 re-attest gate catches a stream that moved under its envelope.**
Erasing one top-level shape from a scratch copy of `pll_top.gds` and
re-attesting against the committed envelope makes `klt signoff --attest 2
--check` exit 3 (`drift: provenance.input.content_hash`, committed vs. fresh
stream hash), which `run-signoff.sh` turns into exit 1 with the re-attest
procedure named — before any report diff. Letting the render run anyway
grades the row `unmet` / `stale_evidence` on both partitions. The
gate-both-ways behaviour is driven against a stub klt by
`signoff/tests/test_run_signoff.py` (`TestItem2Envelope`).

## Upstream friction filed from this work

Per this repo's friction protocol (`CLAUDE.md`), tool gaps hit while wiring
this up were filed generically against `2AMLogic/klayout-tools` rather than
worked around silently. Their upstream state was re-checked on 2026-09-26
(issue #564); two of the three are fixed, and the committed report shows it.

- **klayout-tools#2175** — ~~the tier report names the checklist it graded
  against (`source_doc`) but does not pin its content, so a committed report
  cannot be checked against a checklist that has since changed. The grader
  demands `content_hash` pinning from every citation for exactly this reason
  and does not apply it to its own governing document.~~ — **corrected:**
  closed as completed upstream on 2026-09-20 and shipped in klt 0.6.0 as the
  report's `source_doc_content_hash`, which `tier-report.json` carries.
- **klayout-tools#2176** — ~~with `--tiers-doc`, the doc's item list and the
  build's grading logic can be at different versions, and the report says
  nothing about which items the running build actually implements. An
  ungradeable row is indistinguishable from a correctly-graded `unmet` one.~~
  — **corrected:** closed as completed upstream on 2026-09-20 and shipped in
  klt 0.6.0 as the report's `build` block, `build_t1_item_count`, and
  per-item `graded_by_build`, all of which `tier-report.json` carries.
- **klayout-tools#2177** — a manifest cannot record *why* an item is honestly
  uncited, so the machine verdict and its explanation live in two files that
  drift apart. Most of the section "Why the remaining rows are `unmet`" above is prose
  that wants to be manifest data. **Still a gap in klt 0.6.0.** The issue was
  closed upstream on 2026-09-20 as *not planned* — on a citation-accuracy
  defect in its implementation guidance, not on the merits, with a re-filed
  proposal invited — so nothing shipped. It has not been re-filed from this
  repository as of issue #564.
- **klayout-tools#2531** — ~~`klt_yield_native`, the Rust extension
  `klt yield` needs, has no prebuilt wheel, so item 6's evidence
  (`klt yield` JSON reports) cannot be produced from this repository's pinned
  install; see "Item 6: statistical evidence (`klt yield`) and the
  pinned-install gap" above.~~ — **closed 2026-10-03** once the
  `klt-yield-native` wheel was published; this repository's pinned install
  now reaches `klt yield` (issue #1079's pin bump; see the corrected "Item 6"
  section above). Unlike the three issues above, **this one was
  not filed from this repository's own work** — it predates issue #594 and
  was filed from other work — and is cited here rather than duplicated, per
  issue #594.
- **klayout-tools#7019** — filed from #1081's work: `klt yield-csv` (0.9.2)
  takes the per-draw CSV's first line as its header, so the `#` metadata
  preamble every harness-recorded CSV in this repository opens with (campaign,
  record id, PDK hash, simulator, switch settings — the convention
  `sim/README.md`'s record format writes) breaks the ingest before any row
  is read. Worked around by the thinnest possible tested step
  (`signoff/yield/derive.py` strips the preamble into a committed,
  re-derivable header-first CSV); the strip is pure boilerplate and should
  live upstream. **Closed upstream 2026-11-22**, after the pinned 0.9.2
  release, so the strip is still needed on the pinned install.
- **klayout-tools#6974** — cited, not filed from here (it predates #1081):
  `klt yield-csv` has no way to attach a `negative_control` (or run
  provenance) to a CSV-derived sample set, so this repository's committed
  CSV-shape campaign controls cannot be declared on the item-6 citations,
  which read `negative_control: "not_declared"` — disclosed, not hidden; see
  "Item 6 today" above. **Closed upstream 2026-11-22**, after the pinned
  0.9.2 release, so the citations still read `not_declared` on the pinned
  install.
