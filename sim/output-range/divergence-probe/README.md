# Output-range divergence probe: one row of record `20261111-184929-73837b9` against its August baseline

The investigation for [#1176](https://github.com/2AMLogic/gf180-pll/issues/1176),
run 2026-12-06/07. One operating point, re-run under each input that differs
between the grid record and the baseline record it is compared with, one
input at a time.

**This directory measures the environment, not the design.** It mints no
evidence record, and no number here is a claim about how this PLL behaves.
The finding is that this particular number is not one either.

## The question

The grid record `20261111-184929-73837b9` (harness form, batch backend)
compares itself row by row with the August baseline
`20260819-160843-4e32f91`, `vctrl_final` at a 5 mV tolerance. At
`ff` / −40 °C / 2.97 V / `hi` (`op=hiin1p364`, seed 1.364 V) the two rows
have the same status (FAIL) and the same DN-guard verdict (PASS), and
`vctrl_final` differs by **+313.79 mV** as the record's comparison states it
(it reads the baseline's table value, 1.357 V); against the baseline log's
own digits it is +314.26 mV. The "vs baseline" column below uses the logs'
digits.

| | baseline `20260819-160843-4e32f91` | grid `20261111-184929-73837b9` |
|---|---|---|
| `vctrl_final` | 1.35653 V | 1.67079 V |
| status / DN guard | FAIL / PASS | FAIL / PASS |
| `lock_at_end` | 2.7e-08 V | −8.2e-09 V |
| simulator | ngspice-46, Darwin arm64 (`brew ngspice@46`) | ngspice-46, batch image, Linux x86_64 |
| open_pdks | `c6d73a35…` | `f6eeac7d…` |
| simulator init | ambient, `Compatibility modes selected: hs a` | repository-staged `set wnflag=1` (DR-040) |
| active solver | SPARSE 1.3 | SPARSE 1.3 |
| DUT export | pre-trim `pll_top`, snapshot `623c0518…` | `design/netlist/pll_top.spice` `a7daa6a7…` |

Four inputs differ, and each is switched alone below. #1176 names two: the
simulator build (which the record's "Simulator / host delta" bullet states
together with its host) and the open_pdks pin. The third is the simulator
init file. The fourth is the **DUT**: between 2026-08-19 and 2026-11-11 the
export gained the lock-detector window trim (DR-014, 2026-09-18; DR-026,
2026-09-25) and moved loop-filter C2 to the option-B MIM (DR-042,
2026-10-17), so the two records were not taken on the same netlist.

## What was run

A *cell* is one combination of the inputs below at this one operating point.
`probe.py` composes each deck the way the campaign's own tooling composes one,
runs it through `sim.harness.execution`, and appends `logs/<cell>.log`: a
header of input and environment identifiers, then the simulator's own output.
Nothing under `records/` or `corners/` is written. A cell name is
`<deck>_<build>_<pin>_<init>[_<edit>]`.

| axis | values |
|---|---|
| `deck` | `august`: the baseline's own deck (its generated header, read from its committed log, including its committed snapshot; two path substitutions). `harness`: the committed manifest's deck. `augusthf`: the baseline's DUT and stimulus elements inside the harness's deck form. |
| `build` | `47p1`: the pinned build (`~/.local/opt/ngspice-47p1`, banner `ngspice-47`, sha256 `e12148ba…1314`), which is also the batch image's build. `42`: `/usr/bin/ngspice` (sha256 `82065831…fc45`). |
| `pin` | `f6eeac7d` (`~/.ciel`), `c6d73a35` (`~/.volare`); both trees are on the probe host, and each cell's log records the tree's own `SOURCES` stamp and model-file checksums. |
| `init` | `wnflag`: the DR-040 reference bytes. `hsa`: `set ngbehavior=hsa`, the only setting the baseline's log evidences. (`none` and `hsa+wnflag` are defined but were not run.) |
| deck edits | `c2m2m3` / `c2m4m5`: loop-filter C2's MIM variant switched. `dwaugust`: `delaywin_3v3` given the baseline's body, port list kept. `danglingtrim` / `danglinglast` (`augusthf` only): the harness's four `vldt0..3` sources added, where the harness has them or as the last elements of the stimulus. |

Local cells ran one at a time, single-threaded, on a shared host whose
1-minute load average was between 9 and 51 during the probe; the wall times in
the table are not comparable to each other. Three local attempts exceeded
their budget under that load and contribute no number: `dwaugust` was re-run
locally with a longer budget, and `augusthf` and `august…c2m4m5` were taken on
the fleet, one job each. The five fleet cells were first taken before the
probe recorded the job's simulator banner; they were taken again, on other
instances, with the same printed numbers, and only the second takes are
committed.

The first two cells predate two header lines (`pdk_sources_open_pdks`, and
`omp_num_threads` for the first of them); their pin is the `pdk_pin` line,
and their model-file checksums are recorded the same way as every other
cell's.

## Result

Every cell, then the cells whose every printed number is identical.
"Identical" means the DC operating-point table, the measurement lines and the
data-row count are equal; it never says anything about the trajectory between
printed points. Regenerate both with `python3 probe.py table` and
`python3 probe.py groups`.

<!-- probe:table begin -->
| cell | deck | backend | simulator | open_pdks | init | DC path | `fb` at DC | `vctrl_final` | vs baseline | vs grid | `dn_lvl` | `lock_at_end` | rows | s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| baseline `20260819-160843` | august | local | ngspice-46 (record provenance) | c6d73a35 | ambient `ngbehavior=hs a` | dynamic failed > true completed | 1.43577 | 1.35653e+00 |  |  | 2.20120e-02 | 2.74324e-08 | 21223 | 420.928 |
| grid `20261111-184929` | harness | batch | ngspice-46 | f6eeac7d | `wnflag=1` staged | dynamic completed | 3.82377e-09 | 1.67079e+00 |  |  | 2.14532e-02 | -8.22121e-09 | 20175 |  |
| `august_42_c6d73a35_hsa` | august | local | ngspice-42 (no banner in this deck form; from the binary path) | c6d73a35 | hsa | dynamic failed > true completed | 1.43577 | 1.467650e+00 | +111.12 | -203.14 | 1.921605e-03 | 1.098866e-08 | 20718 | 144.6 |
| `august_47p1_c6d73a35_hsa` | august | local | ngspice-47p1 (no banner in this deck form; from the binary path) | c6d73a35 | hsa | dynamic completed | 3.82377e-09 | 1.36154e+00 | +5.01 | -309.25 | 2.19917e-02 | 2.13413e-08 | 20172 | 155.5 |
| `august_47p1_f6eeac7d_wnflag` | august | local | ngspice-47p1 (no banner in this deck form; from the binary path) | f6eeac7d | `wnflag=1` staged | dynamic completed | 3.82377e-09 | 1.36154e+00 | +5.01 | -309.25 | 2.19917e-02 | 2.13413e-08 | 20172 | 100.1 |
| `august_47p1_f6eeac7d_wnflag_c2m4m5` | august | batch | ngspice-47p1 (no banner in this deck form; from the binary path) | f6eeac7d | `wnflag=1` staged | dynamic completed | 3.82377e-09 | 1.36154e+00 | +5.01 | -309.25 | 2.19917e-02 | 2.13413e-08 | 20172 | 135.6 |
| `augusthf_47p1_f6eeac7d_wnflag` | augusthf | batch | ngspice-47 | f6eeac7d | `wnflag=1` staged | dynamic completed | 3.82377e-09 | 1.36154e+00 | +5.01 | -309.25 | 2.19917e-02 | 2.13413e-08 | 20172 | 135.6 |
| `augusthf_47p1_f6eeac7d_wnflag_danglinglast` | augusthf | batch | ngspice-47 | f6eeac7d | `wnflag=1` staged | dynamic failed > true completed | 1.43577 | 1.65667e+00 | +300.14 | -14.12 | 2.19433e-02 | 4.26850e-09 | 20167 | 134.0 |
| `augusthf_47p1_f6eeac7d_wnflag_danglingtrim` | augusthf | batch | ngspice-47 | f6eeac7d | `wnflag=1` staged | dynamic failed > true completed | 1.43577 | 1.65667e+00 | +300.14 | -14.12 | 2.19433e-02 | 4.26850e-09 | 20167 | 135.6 |
| `harness_42_f6eeac7d_wnflag` | harness | local | ngspice-42 | f6eeac7d | `wnflag=1` staged | dynamic completed | 3.82377e-09 | 1.670778e+00 | +314.25 | -0.01 | 2.196397e-02 | -6.190335e-09 | 20182 | 117.3 |
| `harness_47p1_c6d73a35_wnflag` | harness | local | ngspice-47 | c6d73a35 | `wnflag=1` staged | dynamic failed > true completed | 1.43577 | 1.65666e+00 | +300.13 | -14.13 | 2.19434e-02 | -4.05435e-09 | 20167 | 105.4 |
| `harness_47p1_f6eeac7d_hsa` | harness | local | ngspice-47 | f6eeac7d | hsa | dynamic failed > true completed | 1.43577 | 1.65666e+00 | +300.13 | -14.13 | 2.19434e-02 | -4.05435e-09 | 20167 | 151.7 |
| `harness_47p1_f6eeac7d_wnflag` | harness | local | ngspice-47 | f6eeac7d | `wnflag=1` staged | dynamic failed > true completed | 1.43577 | 1.65666e+00 | +300.13 | -14.13 | 2.19434e-02 | -4.05435e-09 | 20167 | 209.7 |
| `harness_47p1_f6eeac7d_wnflag_batch` | harness | batch | ngspice-47 | f6eeac7d | `wnflag=1` staged | dynamic failed > true completed | 1.43577 | 1.65666e+00 | +300.13 | -14.13 | 2.19434e-02 | -4.05435e-09 | 20167 | 144.6 |
| `harness_47p1_f6eeac7d_wnflag_c2m2m3` | harness | local | ngspice-47 | f6eeac7d | `wnflag=1` staged | dynamic failed > true completed | 1.43577 | 1.65666e+00 | +300.13 | -14.13 | 2.19434e-02 | -4.05435e-09 | 20167 | 119.6 |
| `harness_47p1_f6eeac7d_wnflag_dwaugust` | harness | local | ngspice-47 | f6eeac7d | `wnflag=1` staged | dynamic failed > true completed | 1.43577 | 1.65667e+00 | +300.14 | -14.12 | 2.19433e-02 | 4.26850e-09 | 20167 | 408.2 |
| `harness_47p1_f6eeac7d_wnflag_omp1` | harness | local | ngspice-47 | f6eeac7d | `wnflag=1` staged | dynamic failed > true completed | 1.43577 | 1.65666e+00 | +300.13 | -14.13 | 2.19434e-02 | -4.05435e-09 | 20167 | 102.5 |
<!-- probe:table end -->

<!-- probe:groups begin -->
1 cell, every printed number identical:
  - `august_42_c6d73a35_hsa`
4 cell(s), every printed number identical:
  - `august_47p1_c6d73a35_hsa`
  - `august_47p1_f6eeac7d_wnflag`
  - `august_47p1_f6eeac7d_wnflag_c2m4m5`
  - `augusthf_47p1_f6eeac7d_wnflag`
1 cell, every printed number identical:
  - `augusthf_47p1_f6eeac7d_wnflag_danglinglast`
2 cell(s), every printed number identical:
  - `augusthf_47p1_f6eeac7d_wnflag_danglingtrim`
  - `harness_47p1_f6eeac7d_wnflag_dwaugust`
1 cell, every printed number identical:
  - `harness_42_f6eeac7d_wnflag`
6 cell(s), every printed number identical:
  - `harness_47p1_c6d73a35_wnflag`
  - `harness_47p1_f6eeac7d_hsa`
  - `harness_47p1_f6eeac7d_wnflag`
  - `harness_47p1_f6eeac7d_wnflag_batch`
  - `harness_47p1_f6eeac7d_wnflag_c2m2m3`
  - `harness_47p1_f6eeac7d_wnflag_omp1`
<!-- probe:groups end -->

## Reading

1. **The open_pdks pin has no effect at this row.** On the grid record's deck,
   `harness_47p1_c6d73a35_wnflag` and `harness_47p1_f6eeac7d_wnflag` are
   identical: all 459 lines of the DC table, all three measurements and the
   data-row count. On the baseline's deck, switching the pin and the init
   together (`august_47p1_c6d73a35_hsa` → `august_47p1_f6eeac7d_wnflag`)
   changes nothing either. The two pins' model files differ widely as text
   (`sm141064.ngspice`: 94,651 differing lines, most of it reformatting and
   renamed sections), which is why the pin was a candidate; none of it reaches
   a printed number here.

2. **The simulator init has no effect at this row.** On the grid record's
   deck, `harness_47p1_f6eeac7d_hsa` (the baseline's `ngbehavior=hsa`, and
   the log shows `Compatibility modes selected: hs a`) is identical to the
   `wnflag` cell, DC path included. This is a statement about this row and
   does not touch the state split DR-040 measured on the band-7
   reference-spur deck at 3.63 V.

3. **The simulator build and platform move the row by −0.01 to +111 mV,
   depending on the build and on the deck.** At the grid record's inputs the
   committed row is 1.67079 V (ngspice-46, batch image); ngspice-42 on the
   probe host gives 1.670778 V, 0.01 mV away, and ngspice-47p1 gives
   1.65666 V, 14.13 mV away, on the probe host and on the batch image alike
   (`harness_47p1_f6eeac7d_wnflag` and its `_batch` twin are identical). At
   the baseline's inputs the committed row is 1.35653 V (ngspice-46, Darwin
   arm64); ngspice-47p1 on Linux x86_64 gives 1.36154 V, 5.01 mV away, and
   ngspice-42 gives 1.467650 V, 111.12 mV away. Neither record's ngspice-46
   build was available to the probe; 42 and 47p1 bracket it, closely at one
   end and not at the other.

4. **The deck moves the row by +295.12 mV, and all of it comes from four
   nodes that nothing in the loop touches.** On ngspice-47p1 the grid
   record's deck reads 1.65666 V where the baseline's reads 1.36154 V, at
   either (pin, init). Splitting the deck:

   | edit, on the grid record's deck unless noted | `vctrl_final` | vs the unedited deck |
   |---|---|---|
   | `augusthf`: the baseline's elements in the harness's deck form | 1.36154 V | = the baseline's deck, identical |
   | `c2m4m5` on the baseline's deck, `c2m2m3` on the grid's | 1.36154 V / 1.65666 V | identical (the two MIM variants are the same model under two names) |
   | `dwaugust`: the trim's devices removed, its ports kept | 1.65667 V | +0.01 mV |
   | `danglingtrim` / `danglinglast` on `augusthf`: four sources driving nodes the baseline DUT has no port for | 1.65667 V / 1.65667 V | +295.13 mV / +295.13 mV |

   The last row is the finding. Four voltage sources attached to nothing
   reproduce the whole deck effect, and `danglingtrim` is identical to
   `dwaugust` to every printed digit, which is what it should be: the two are
   the same circuit. The trim's devices, its electrical content, move the row
   by 0.01 mV.

**Attribution.** Along the measured path, the +314.26 mV between the two
committed rows is:

| step | Δ | evidence |
|---|---|---|
| ngspice-46 on Darwin arm64 → ngspice-47p1 on Linux x86_64, at the baseline's own inputs | +5.01 mV | `august_47p1_c6d73a35_hsa` |
| open_pdks `c6d73a35` → `f6eeac7d`, then init `hsa` → `wnflag` | 0.00 mV | `august_47p1_f6eeac7d_wnflag`, and the two single switches on the other deck |
| the baseline's deck → the grid record's deck | +295.12 mV | `august_47p1_f6eeac7d_wnflag` → `harness_47p1_f6eeac7d_wnflag`; all of it the four nodes |
| ngspice-47p1 → ngspice-46 on the batch image, at the grid record's own inputs | +14.13 mV | the committed row against `harness_47p1_f6eeac7d_wnflag` |

The two build steps are each a build and a platform change together; they
could not be separated (below). On ngspice-42 the same deck switch is
+203.13 mV (1.467650 V → 1.670778 V), so the size of the deck step depends
on the build. Whether the four nodes carry it on ngspice-42 as well was not
measured; that cell was run on 47p1 only.

5. **What that says about the comparison.** `vctrl_final` on this row is
   `v(vctrl)` at the end of a 2 µs window in which the loop never locks:
   `lock_at_end` is within 3e-08 V of zero and `t_lock_last_rise` is never
   measured, in every cell and in both committed rows. It is a sample of an
   unfinished acquisition. At this corner that sample takes two values about
   295 mV apart on one build of one deck, selected by whether four nodes
   that connect to nothing are present, and a third value on another build
   of the same deck. A 5 mV tolerance cannot compare it between two records.
   It does not follow that the loop behaves differently in the two records,
   and nothing here says whether it ever locks at this corner; the 2 µs
   window bounds that in neither record.

## What is not established

- **The mechanism inside the simulator.** With the four nodes present the DC
  solve ends by true gmin stepping with the PFD's `fb` at 1.43577 V and `dn`
  asserted; without them it completes dynamic gmin stepping with both near
  0 V. That DC state does not predict the outcome across builds: the
  committed grid row and the ngspice-42 `harness` cell reached the high value
  from the second state, and the ngspice-42 and Darwin ngspice-46 cells on
  the baseline's deck reached other values from the first.
- **One row.** Whether the record's other failing rows behave the same is
  not measured. The same probe at a second failing row is the cheap check.
- **Neither ngspice-46 build was re-run.** Both were absent from the probe
  host and from the batch image, so each committed row is bracketed, not
  reproduced: ngspice-42 lands 0.01 mV from the committed grid row and
  111.12 mV from the committed baseline row, ngspice-47p1 14.13 mV and
  5.01 mV.
- **Build and platform are one step at each end.** No probe ran on Darwin
  arm64, so the two build steps above are build and platform jointly.
- **The trim as a circuit.** That its devices move this row by 0.01 mV says
  nothing about other rows, where the lock detector may matter.

## Follow-up

The row-comparison consequence is filed as
[#1180](https://github.com/2AMLogic/gf180-pll/issues/1180): whether the
baseline comparison should grade `vctrl_final` at all on rows that do not
lock. 17 of the record's 28 failing rows are rows that FAIL to lock in both
records and are flagged for `vctrl_final`. The decision is the testbench and
spec owners'; nothing here changes a tolerance.

## Reproduce

From this directory. A cell refuses to overwrite an existing log; repeat a
cell with `--tag <name>`.

```sh
# local, one process at a time
OMP_NUM_THREADS=1 python3 probe.py run --build 47p1 --pin f6eeac7d --init wnflag --deck harness
OMP_NUM_THREADS=1 python3 probe.py run --build 47p1 --pin c6d73a35 --init hsa --deck august
OMP_NUM_THREADS=1 python3 probe.py run --build 42 --pin f6eeac7d --init wnflag --deck harness
OMP_NUM_THREADS=1 python3 probe.py run --build 47p1 --pin f6eeac7d --init wnflag --deck harness --delaywin august

# one job on the batch fleet (committed pin, init and build only)
python3 probe.py run --backend batch --build 47p1 --pin f6eeac7d --init wnflag --deck augusthf
python3 probe.py run --backend batch --build 47p1 --pin f6eeac7d --init wnflag --deck augusthf --dangling trim

# the two tables above, and the committed rows they are read against
python3 probe.py table
python3 probe.py groups
grep -E "^(vctrl_final|lock_at_end|dn_lvl)" ../corners/20260819-160843-4e32f91/ff_-40c_2.97v_hi.log
grep -E "^(vctrl_final|lock_at_end|dn_lvl)" ../corners/20261111-184929-73837b9/ff_-40c_2.97v_hiin1p364.log
```

The unit test `sim/tests/test_output_range_divergence_probe.py` re-derives
the two embedded tables from the committed logs and checks the deck
compositions and edits; it runs without the PDK, ngspice or the network.

## Environment of the committed cells

| | local cells | fleet cells |
|---|---|---|
| host | Linux x86_64, release 7.0.0-1018-aws, Intel Xeon Platinum 8488C, 16 logical CPUs | the instances named in each log's `execution_host` line |
| simulator | the binary in each log's `simulator_binary` line and its sha256 | banner `ngspice-47`, `Creation Date: Fri Nov 13 23:19:32 UTC 2026` (each log's `simulator_creation_date`): the creation date of the local `47p1` binary and of the 2026-11-14 pilot's batch build. The job does not return the binary's sha256. |
| threads | `OMP_NUM_THREADS=1` (the first cell ran with the build's own threading; it is identical to the `_omp1` cell) | unset on the instance |
| init | the bytes in each log's `spiceinit_text` lines, echoed by the simulator in the log body | the DR-040 bytes the job stages |
| active solver | SPARSE 1.3, in every log | SPARSE 1.3, in every log |
