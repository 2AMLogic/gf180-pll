# Batch executor identity for `sim/reference-input-contract`, 2026-12-21 — the six-point pilot and the 288-point grid

Issue [#680](https://github.com/2AMLogic/gf180-pll/issues/680) requires the
`reference-input-contract` grid to be run on "the currently deployed batch
executor" and requires the executor's identity to be **retained from actual
execution evidence**, because the banner alone cannot tell the builds apart:
`ngspice-47` and its patched successor `47p1` print the same banner, and so
does the build installed at the path `sim/README.md`'s pin text names. The
harness record carries only that banner (`Simulator: ngspice-47 : Circuit
level simulation program`). The pilot table identifies the six jobs whose
simulator creation date, image manifest, PDK stamp and staged-init checksum
are documented below.
The grid table retains IDs, execution hosts, exit status, timestep
diagnostics, banners and solvers for a separate set of 288 jobs. Its
simulator build date and image were observed at minting.

It is a provenance note, not evidence for the spec row. The row's evidence is
record 20261221-053627-de47ed5 and its disposition is
[DR-045](../spec/decision-records/DR-045-reference-input-contract-measured-over-the-grid-on-ngspice-47.md).

## Where each fact comes from

The batch job command (`sim/harness/batch.py`, `job_command`) writes four
contract files per job after the deck has run:

| file | what it holds |
|---|---|
| `ngspice.env` | `ngspice --version` (banner and **Creation Date**), the staged `.spiceinit`'s sha256 and content, the instance's resolved PDK variant directory and its `SOURCES` stamp, the image manifest `/etc/eda-batch-image.json`, CPU model and thread environment |
| `ngspice.rc` | the simulator's exit status |
| `ngspice.host` | the executing instance's hostname (shown here, and in the record, as `host-` plus the first 8 hex digits of its SHA-256) |
| `ngspice.log` | the deck's own output, including `Using <solver> as Direct Linear Solver` |

They are collected into the reservation workdir's per-job directory and are
not published into the record. The tables below were reduced from those files
by tabulating them per job; no value here is read from the submitting host.

## The pilot (six points, 2026-12-21 05:44:31–05:54:57 UTC)

Run after the premature first grid submission and before the deliberate
grid resumption, `--no-write`, 625 s, **6 of 6 converged**:

```bash
python3 sim/run_corners.py reference-input-contract \
    --corners typical ff --temps -40 --supply 3.3 --supply-tol 0.1 \
    --axis w=wedge --axis p=p0 --no-write -j 2 \
    --backend batch --batch-apply --timeout 900
```

| point | job id | execution host | rc | timestep diagnostics | `d_ref` (s) | DR-039 image / DR-035 pin |
|---|---|---|---|---|---|---|
| `typical_-40c_2.97v_wedge_p0` | `gf180-pll-sim-typical_-40c_2.97v_wedge_p0-b3f573c3` | `host-99e8ff57` | 0 | 0 | 2.85958e-10 | 2.85958e-10 |
| `typical_-40c_3.30v_wedge_p0` | `gf180-pll-sim-typical_-40c_3.30v_wedge_p0-6098028f` | `host-62e29af3` | 0 | 0 | 2.56388e-10 | 2.56388e-10 |
| `typical_-40c_3.63v_wedge_p0` | `gf180-pll-sim-typical_-40c_3.63v_wedge_p0-b1db6f45` | `host-3d234faa` | 0 | 0 | 2.41983e-10 | 2.41983e-10 |
| `ff_-40c_2.97v_wedge_p0` | `gf180-pll-sim-ff_-40c_2.97v_wedge_p0-56e2dde0` | `host-cc090dee` | 0 | 0 | 2.24827e-10 | 2.24827e-10 |
| `ff_-40c_3.30v_wedge_p0` | `gf180-pll-sim-ff_-40c_3.30v_wedge_p0-d921beeb` | `host-947bbdc5` | 0 | 0 | 2.08867e-10 | 2.08867e-10 |
| `ff_-40c_3.63v_wedge_p0` | `gf180-pll-sim-ff_-40c_3.63v_wedge_p0-badd327b` | `host-fc4e8cb9` | 0 | 0 | 2.03094e-10 | 2.03094e-10 |

All six jobs reported one identical executor:

| property | value (6 of 6 jobs) |
|---|---|
| banner | `ngspice-47 : Circuit level simulation program` |
| Creation Date | `Mon Dec  7 11:16:27 UTC 2026` |
| image `built_at` / `base_ami` / `source_commit` / `pin_digest` | `2026-12-15T03:25:41Z` / `ami-0a084a1652a5603a3` / `ec638c50c` / `e100670f5f37837a7df69b15422b6c8ef5a9852a32fdc17c668011f97677d898` |
| image `tools.ngspice` / `tools.klt` | `ngspice-47` / `0.10.0` |
| PDK (instance) | `/opt/pdk/gf180mcuD`, `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` — equal to `sim/pdk.json`'s pin |
| staged `.spiceinit` | `sha256:d6efd5b23e4c9bcb6d97e0516269077b983e81ac453ca7ec74f412cfc0efd385` (DR-040's reference configuration) |
| active solver | `SPARSE 1.3` |

The `d_ref` column agrees with the ngspice-46 values DR-039 tabulated
to the six significant digits printed in the raw ngspice-47 logs. This is
the comparison DR-045 Decision 3 allows for these six pilot delays only.

## The grid (record 20261221-053627-de47ed5)

- Minting attempt: `python3 sim/run_corners.py reference-input-contract --backend batch --batch-apply -j 8 --timeout 900 --artifact-store --resume 20261221-053627-de47ed5` (capacity wait 600 s per launch), 81 minutes of wall clock on a fleet that was over its vCPU budget for part of the run (336 vCPU in use against 224 at 06:03 UTC).
- All 288 declared points were executed. 286 carry `d_ref`; 2 do not — the `UP` latch starts high in the DC solution, so the deck's `rise=3` index finds no third mid-rail `UP` crossing (DR-045 records local diagnostics), not a job failure.
- Each of the 288 jobs represented in the record (31 replayed points and 257 freshly simulated points) supplied a collected `ngspice.env` naming one executor: `Mon Dec  7 11:16:27 UTC 2026`, image `2026-12-15T03:25:41Z`, PDK `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, init `d6efd5b2…`, solver `SPARSE 1.3`; 0 non-zero simulator exits, 0 timestep diagnostics. The per-job environment files are not committed, so this bullet is a mint-time observation that the tree does not verify.
- The harness's own lines: 8 concurrent off-host job(s) dispatched through the `batch` execution backend (sim/harness/execution.py) -- the host that minted this record ran no ngspice of i … 288 point(s) across 254 named execution host(s) -- `host-e6becc79` (1), `host-3cff2324` (1), `host-bdf74eab` (1),  …
- The minting attempt used `--artifact-store` for the 288 logs and `raw_measures.csv`. At minting, all 288 log copies matched the SHA-256 digests in the end-of-run manifest. The copies and three derived CSVs are in `sim/reference-input-contract/corners/20261221-053627-de47ed5/`.
- **Both artifact manifests are lost.** They were generated under `manifests/artifacts/` in the minting workspace and were not committed. Searches on 2026-12-21 and 2026-12-25 found neither:
  - `reference-input-contract-20261221-053627-de47ed5.manifest.json` (end of run)
  - `reference-input-contract-perpoint-20261221-053627-de47ed5.manifest.json` (per point)

  Without the end-of-run manifest the 288 committed log copies cannot be verified against the stored run, and `raw_measures.csv` cannot be located in the artifact store.
- The record's provenance line reads `DIRTY tree`: at minting the worktree held the earlier attempts' untracked corner logs. `git diff origin/main -- sim/reference-input-contract/testbench/` was empty at minting (2026-12-21). It is no longer empty: later commits on the branch that carries this note changed the deck, manifest and reduction.

## Disclosure: the grid's first submission was not deliberate

The first submission of the full grid on this host was a mistake, and is
recorded here rather than left to be inferred from the record's id.

At 05:36:27 UTC on 2026-12-21 a command intended to *print* the full-grid
submission plan was issued with `--batch-apply` present, so it submitted. The
submitting process was killed at about 05:41 UTC when its tool call timed
out. No record was minted and no point was replayed into any other record.
Accounting, read from the job store after the fact:

- **23** job documents were uploaded; **18** were launched and every one
  reached `done`; **5** were uploaded but never launched (no `status.json`,
  no instance).
- The killed submitter had collected **15** of the 18; **3** finished on the
  fleet uncollected. The grid job table covers the 15 collected and
  replayed points from this attempt. The three uncollected jobs are included
  in the launch accounting.
- Total spend: 18 single-core jobs of roughly one to two minutes each.
  Nothing was left running. The execution layer's reconcile step treats a
  prefix with no ledger record and no `status.json` as settled and does not
  launch it.

The pilot above passed at 05:54:57 UTC. The second grid attempt began at
05:56:35 UTC **under the same reservation**, `--resume
20261221-053627-de47ed5`, and was stopped to enable the artifact store.
The minting attempt replayed 31 points on this executor (15 collected from
the first, pre-pilot attempt and 16 from the second, post-pilot attempt)
through the harness's parser and qualification gate. The record
therefore carries id `20261221-053627-de47ed5`, whose timestamp is that of the
premature first attempt, and discloses the replay on its face (`resumed`,
replayed points marked). Two consequences a reader should know: the replayed
points' executing hosts are reported `unattributed` by the harness's
conservative rule, although their `ngspice.host` files are among the 31
tabulated below and name real instances; and 15 of the 31 replayed points
were collected before the pilot passed. A total of 18 jobs launched before
the pilot, including the three that finished uncollected.

## What this does not establish

- **Not a general simulator equivalence.** One deck, one executor build, one
  PDK revision. DR-039 §"What this does not show" applies unchanged: a
  matching banner is necessary and not sufficient.
- **Not a decomposition.** The anchor-point agreement spans a simulator build
  change *and* an open_pdks re-pin at once; it shows the combined effect is
  below the report's resolution at that point and says nothing about which
  factor would have moved what.
- **Nothing about the local pin.** No deck was run on the submitting host. The
  binary at the pin path on that host self-reports `ngspice-47`; that is an
  observation about one host's installation, recorded because the issue's
  text calls the pin ngspice-46, and no number in record 20261221-053627-de47ed5 depends
  on it.
- **Nothing about `47p1` specifically.** The Creation Date is the build
  identity this note can offer; whether that date is the patched build is a
  question for the image's build record, not for a job's output.

## Per-job table (288 jobs represented in record 20261221-053627-de47ed5)

| point | job id | execution host | rc | timestep trouble | banner | solver |
|---|---|---|---|---|---|---|
| `ff_-40c_2.97v_wd30_p0` | `gf180-pll-sim-ff_-40c_2.97v_wd30_p0-43c61085` | `host-3cff2324` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_2.97v_wd70_p0` | `gf180-pll-sim-ff_-40c_2.97v_wd70_p0-da4e1246` | `host-97f9baba` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_2.97v_wedge_p0` | `gf180-pll-sim-ff_-40c_2.97v_wedge_p0-d8f6050d` | `host-b0b24c3e` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_2.97v_wideal_p0` | `gf180-pll-sim-ff_-40c_2.97v_wideal_p0-30954437` | `host-27596cf3` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_2.97v_wlevel_p0` | `gf180-pll-sim-ff_-40c_2.97v_wlevel_p0-5de1cb68` | `host-769f76d5` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_2.97v_wworst_p0` | `gf180-pll-sim-ff_-40c_2.97v_wworst_p0-4287793f` | `host-c245ed32` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.30v_wd30_p0` | `gf180-pll-sim-ff_-40c_3.30v_wd30_p0-952c7e65` | `host-37cb28d5` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.30v_wd70_p0` | `gf180-pll-sim-ff_-40c_3.30v_wd70_p0-d715c9c1` | `host-352e1744` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.30v_wedge_p0` | `gf180-pll-sim-ff_-40c_3.30v_wedge_p0-fe38ff13` | `host-39d7a591` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.30v_wideal_p0` | `gf180-pll-sim-ff_-40c_3.30v_wideal_p0-5ccc8c5f` | `host-0bee99ef` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.30v_wlevel_p0` | `gf180-pll-sim-ff_-40c_3.30v_wlevel_p0-6e72d296` | `host-e6becc79` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.30v_wworst_p0` | `gf180-pll-sim-ff_-40c_3.30v_wworst_p0-03ceb570` | `host-837adf97` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wd30_p0` | `gf180-pll-sim-ff_-40c_3.63v_wd30_p0-0247cad8` | `host-2d8ac6b1` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wd70_p0` | `gf180-pll-sim-ff_-40c_3.63v_wd70_p0-769883cb` | `host-38712437` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wedge_p0` | `gf180-pll-sim-ff_-40c_3.63v_wedge_p0-f6bc5e30` | `host-cbf28e5a` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wedge_pm200` | `gf180-pll-sim-ff_-40c_3.63v_wedge_pm200-3dd05b68` | `host-0e6cab8d` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wedge_pp200` | `gf180-pll-sim-ff_-40c_3.63v_wedge_pp200-86df98c8` | `host-1482658d` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wideal_p0` | `gf180-pll-sim-ff_-40c_3.63v_wideal_p0-6eb3265e` | `host-4f46ba81` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wideal_pm200` | `gf180-pll-sim-ff_-40c_3.63v_wideal_pm200-1c683865` | `host-72bc03ba` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wideal_pp200` | `gf180-pll-sim-ff_-40c_3.63v_wideal_pp200-f4e2ee9e` | `host-2413dbae` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wlevel_p0` | `gf180-pll-sim-ff_-40c_3.63v_wlevel_p0-50fa412f` | `host-b2a7278d` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wworst_p0` | `gf180-pll-sim-ff_-40c_3.63v_wworst_p0-2d93dd4f` | `host-671244ee` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wworst_pm200` | `gf180-pll-sim-ff_-40c_3.63v_wworst_pm200-38a01bb1` | `host-d90420dd` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wworst_pp200` | `gf180-pll-sim-ff_-40c_3.63v_wworst_pp200-69821880` | `host-b678787e` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_2.97v_wd30_p0` | `gf180-pll-sim-ff_125c_2.97v_wd30_p0-e9388990` | `host-159eff3f` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_2.97v_wd70_p0` | `gf180-pll-sim-ff_125c_2.97v_wd70_p0-73b9b1d7` | `host-9a563cc3` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_2.97v_wedge_p0` | `gf180-pll-sim-ff_125c_2.97v_wedge_p0-22b4ce3b` | `host-f07d8ece` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_2.97v_wideal_p0` | `gf180-pll-sim-ff_125c_2.97v_wideal_p0-82b103d3` | `host-07cec4c1` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_2.97v_wlevel_p0` | `gf180-pll-sim-ff_125c_2.97v_wlevel_p0-8c9bb1ab` | `host-6bb75e83` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_2.97v_wworst_p0` | `gf180-pll-sim-ff_125c_2.97v_wworst_p0-d68752a7` | `host-c92ac708` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.30v_wd30_p0` | `gf180-pll-sim-ff_125c_3.30v_wd30_p0-335b82eb` | `host-81b3a3a6` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.30v_wd70_p0` | `gf180-pll-sim-ff_125c_3.30v_wd70_p0-7733f713` | `host-2144b476` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.30v_wedge_p0` | `gf180-pll-sim-ff_125c_3.30v_wedge_p0-f0cf0827` | `host-19a8c9a7` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.30v_wideal_p0` | `gf180-pll-sim-ff_125c_3.30v_wideal_p0-0b0d6db4` | `host-0173f4b2` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.30v_wlevel_p0` | `gf180-pll-sim-ff_125c_3.30v_wlevel_p0-38b4af86` | `host-49482e11` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.30v_wworst_p0` | `gf180-pll-sim-ff_125c_3.30v_wworst_p0-7dd676ad` | `host-fc4e8cb9` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.63v_wd30_p0` | `gf180-pll-sim-ff_125c_3.63v_wd30_p0-1682b32d` | `host-3e1777f3` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.63v_wd70_p0` | `gf180-pll-sim-ff_125c_3.63v_wd70_p0-906e8333` | `host-bb3ce220` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.63v_wedge_p0` | `gf180-pll-sim-ff_125c_3.63v_wedge_p0-bd286f1f` | `host-d48f7c66` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.63v_wideal_p0` | `gf180-pll-sim-ff_125c_3.63v_wideal_p0-7d6de4f8` | `host-1efd8c71` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.63v_wlevel_p0` | `gf180-pll-sim-ff_125c_3.63v_wlevel_p0-696e6931` | `host-07eda76d` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.63v_wworst_p0` | `gf180-pll-sim-ff_125c_3.63v_wworst_p0-b4836c9b` | `host-c7df32d9` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_2.97v_wd30_p0` | `gf180-pll-sim-ff_27c_2.97v_wd30_p0-b8d2ad7c` | `host-ca191336` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_2.97v_wd70_p0` | `gf180-pll-sim-ff_27c_2.97v_wd70_p0-c808c1a2` | `host-0cf14a73` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_2.97v_wedge_p0` | `gf180-pll-sim-ff_27c_2.97v_wedge_p0-681dcdd6` | `host-9a6fc6db` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_2.97v_wideal_p0` | `gf180-pll-sim-ff_27c_2.97v_wideal_p0-7af7fea3` | `host-7211423f` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_2.97v_wlevel_p0` | `gf180-pll-sim-ff_27c_2.97v_wlevel_p0-725191f9` | `host-6b95fa65` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_2.97v_wworst_p0` | `gf180-pll-sim-ff_27c_2.97v_wworst_p0-667347c4` | `host-c80a5d08` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.30v_wd30_p0` | `gf180-pll-sim-ff_27c_3.30v_wd30_p0-0af3c62a` | `host-ea77c1b3` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.30v_wd70_p0` | `gf180-pll-sim-ff_27c_3.30v_wd70_p0-24c8dcd4` | `host-c889b439` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.30v_wedge_p0` | `gf180-pll-sim-ff_27c_3.30v_wedge_p0-d195a0be` | `host-bdf74eab` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.30v_wideal_p0` | `gf180-pll-sim-ff_27c_3.30v_wideal_p0-920a730c` | `host-4557a3dd` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.30v_wlevel_p0` | `gf180-pll-sim-ff_27c_3.30v_wlevel_p0-9bfff56c` | `host-7ccd6664` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.30v_wworst_p0` | `gf180-pll-sim-ff_27c_3.30v_wworst_p0-ac7c3352` | `host-bdce5113` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.63v_wd30_p0` | `gf180-pll-sim-ff_27c_3.63v_wd30_p0-84b5ee11` | `host-ccfcef62` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.63v_wd70_p0` | `gf180-pll-sim-ff_27c_3.63v_wd70_p0-89d6aaf0` | `host-9679d41e` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.63v_wedge_p0` | `gf180-pll-sim-ff_27c_3.63v_wedge_p0-b629404d` | `host-c017bb7d` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.63v_wideal_p0` | `gf180-pll-sim-ff_27c_3.63v_wideal_p0-dac779b2` | `host-2f4cecd2` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.63v_wlevel_p0` | `gf180-pll-sim-ff_27c_3.63v_wlevel_p0-a87e67d0` | `host-bafa4bd3` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.63v_wworst_p0` | `gf180-pll-sim-ff_27c_3.63v_wworst_p0-e8829696` | `host-e44aa660` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_2.97v_wd30_p0` | `gf180-pll-sim-fs_-40c_2.97v_wd30_p0-71249690` | `host-2d8ac6b1` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_2.97v_wd70_p0` | `gf180-pll-sim-fs_-40c_2.97v_wd70_p0-6a4d1511` | `host-2114d246` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_2.97v_wedge_p0` | `gf180-pll-sim-fs_-40c_2.97v_wedge_p0-bcff5b53` | `host-01232008` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_2.97v_wideal_p0` | `gf180-pll-sim-fs_-40c_2.97v_wideal_p0-57ebcf53` | `host-317c6c2c` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_2.97v_wlevel_p0` | `gf180-pll-sim-fs_-40c_2.97v_wlevel_p0-bae66530` | `host-072f04e9` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_2.97v_wworst_p0` | `gf180-pll-sim-fs_-40c_2.97v_wworst_p0-a56a56a8` | `host-42da281c` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.30v_wd30_p0` | `gf180-pll-sim-fs_-40c_3.30v_wd30_p0-b4078ad9` | `host-2c336794` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.30v_wd70_p0` | `gf180-pll-sim-fs_-40c_3.30v_wd70_p0-932a0115` | `host-88b4150c` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.30v_wedge_p0` | `gf180-pll-sim-fs_-40c_3.30v_wedge_p0-cf15a527` | `host-feb36a41` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.30v_wideal_p0` | `gf180-pll-sim-fs_-40c_3.30v_wideal_p0-c8843225` | `host-2e5f4d26` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.30v_wlevel_p0` | `gf180-pll-sim-fs_-40c_3.30v_wlevel_p0-c1516391` | `host-f24dcf03` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.30v_wworst_p0` | `gf180-pll-sim-fs_-40c_3.30v_wworst_p0-173182a8` | `host-ccc466f0` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.63v_wd30_p0` | `gf180-pll-sim-fs_-40c_3.63v_wd30_p0-ac17ee9e` | `host-3c5739ea` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.63v_wd70_p0` | `gf180-pll-sim-fs_-40c_3.63v_wd70_p0-523f788e` | `host-91ecf62d` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.63v_wedge_p0` | `gf180-pll-sim-fs_-40c_3.63v_wedge_p0-6247dc99` | `host-554a948b` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.63v_wideal_p0` | `gf180-pll-sim-fs_-40c_3.63v_wideal_p0-9fe43fbd` | `host-6c04a95e` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.63v_wlevel_p0` | `gf180-pll-sim-fs_-40c_3.63v_wlevel_p0-4e780772` | `host-fa582429` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.63v_wworst_p0` | `gf180-pll-sim-fs_-40c_3.63v_wworst_p0-8ae0c77a` | `host-e0479c05` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_2.97v_wd30_p0` | `gf180-pll-sim-fs_125c_2.97v_wd30_p0-362b9f64` | `host-d3bf73b5` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_2.97v_wd70_p0` | `gf180-pll-sim-fs_125c_2.97v_wd70_p0-9ecf169f` | `host-02a0e80d` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_2.97v_wedge_p0` | `gf180-pll-sim-fs_125c_2.97v_wedge_p0-85ff143a` | `host-8f6eae7d` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_2.97v_wideal_p0` | `gf180-pll-sim-fs_125c_2.97v_wideal_p0-fd45aaf4` | `host-0f110273` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_2.97v_wlevel_p0` | `gf180-pll-sim-fs_125c_2.97v_wlevel_p0-19b9eb89` | `host-8e98ecbb` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_2.97v_wworst_p0` | `gf180-pll-sim-fs_125c_2.97v_wworst_p0-e914361e` | `host-679b592e` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.30v_wd30_p0` | `gf180-pll-sim-fs_125c_3.30v_wd30_p0-b44cf131` | `host-b8bff339` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.30v_wd70_p0` | `gf180-pll-sim-fs_125c_3.30v_wd70_p0-f5a184ee` | `host-a868bc93` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.30v_wedge_p0` | `gf180-pll-sim-fs_125c_3.30v_wedge_p0-f67ffe9c` | `host-d0535c5d` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.30v_wideal_p0` | `gf180-pll-sim-fs_125c_3.30v_wideal_p0-6bdd7a18` | `host-a75938be` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.30v_wlevel_p0` | `gf180-pll-sim-fs_125c_3.30v_wlevel_p0-2efea3e5` | `host-4733ee47` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.30v_wworst_p0` | `gf180-pll-sim-fs_125c_3.30v_wworst_p0-24bba0a9` | `host-318ee7e7` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.63v_wd30_p0` | `gf180-pll-sim-fs_125c_3.63v_wd30_p0-cea3d410` | `host-3de10ac5` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.63v_wd70_p0` | `gf180-pll-sim-fs_125c_3.63v_wd70_p0-e78c15d3` | `host-773ccb1d` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.63v_wedge_p0` | `gf180-pll-sim-fs_125c_3.63v_wedge_p0-3e7523f6` | `host-19be8f0f` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.63v_wideal_p0` | `gf180-pll-sim-fs_125c_3.63v_wideal_p0-27f01665` | `host-9b676f20` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.63v_wlevel_p0` | `gf180-pll-sim-fs_125c_3.63v_wlevel_p0-9e8e322b` | `host-51084a8e` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.63v_wworst_p0` | `gf180-pll-sim-fs_125c_3.63v_wworst_p0-0bf12afe` | `host-cc69b7fd` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_2.97v_wd30_p0` | `gf180-pll-sim-fs_27c_2.97v_wd30_p0-4b83849d` | `host-75aaf08b` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_2.97v_wd70_p0` | `gf180-pll-sim-fs_27c_2.97v_wd70_p0-dff771b7` | `host-90382216` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_2.97v_wedge_p0` | `gf180-pll-sim-fs_27c_2.97v_wedge_p0-b1d941b2` | `host-6da08ba3` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_2.97v_wideal_p0` | `gf180-pll-sim-fs_27c_2.97v_wideal_p0-eeaf1b72` | `host-a7098a43` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_2.97v_wlevel_p0` | `gf180-pll-sim-fs_27c_2.97v_wlevel_p0-fa8117ad` | `host-75686f52` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_2.97v_wworst_p0` | `gf180-pll-sim-fs_27c_2.97v_wworst_p0-8d4a010d` | `host-52afce8d` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.30v_wd30_p0` | `gf180-pll-sim-fs_27c_3.30v_wd30_p0-a2b39197` | `host-5dcd2945` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.30v_wd70_p0` | `gf180-pll-sim-fs_27c_3.30v_wd70_p0-f4fd8c27` | `host-fd42ae6b` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.30v_wedge_p0` | `gf180-pll-sim-fs_27c_3.30v_wedge_p0-a025a3aa` | `host-a2d8d96d` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.30v_wideal_p0` | `gf180-pll-sim-fs_27c_3.30v_wideal_p0-dbdf408e` | `host-8799a92f` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.30v_wlevel_p0` | `gf180-pll-sim-fs_27c_3.30v_wlevel_p0-a178d101` | `host-5014b36b` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.30v_wworst_p0` | `gf180-pll-sim-fs_27c_3.30v_wworst_p0-49f318db` | `host-f11802ea` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.63v_wd30_p0` | `gf180-pll-sim-fs_27c_3.63v_wd30_p0-ca13cd2b` | `host-bf7250f9` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.63v_wd70_p0` | `gf180-pll-sim-fs_27c_3.63v_wd70_p0-c1fbbeca` | `host-4143f05c` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.63v_wedge_p0` | `gf180-pll-sim-fs_27c_3.63v_wedge_p0-5b73b264` | `host-7005df7e` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.63v_wideal_p0` | `gf180-pll-sim-fs_27c_3.63v_wideal_p0-8fcded11` | `host-fa17da0f` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.63v_wlevel_p0` | `gf180-pll-sim-fs_27c_3.63v_wlevel_p0-51882cd2` | `host-1c1f3bc5` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.63v_wworst_p0` | `gf180-pll-sim-fs_27c_3.63v_wworst_p0-49908a92` | `host-45c04e6a` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_2.97v_wd30_p0` | `gf180-pll-sim-sf_-40c_2.97v_wd30_p0-e19a4e60` | `host-a6a83401` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_2.97v_wd70_p0` | `gf180-pll-sim-sf_-40c_2.97v_wd70_p0-086a809f` | `host-129fc1f8` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_2.97v_wedge_p0` | `gf180-pll-sim-sf_-40c_2.97v_wedge_p0-2feaa349` | `host-75070564` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_2.97v_wideal_p0` | `gf180-pll-sim-sf_-40c_2.97v_wideal_p0-bec98287` | `host-d9f1d38f` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_2.97v_wlevel_p0` | `gf180-pll-sim-sf_-40c_2.97v_wlevel_p0-55f42236` | `host-4d3a5d92` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_2.97v_wworst_p0` | `gf180-pll-sim-sf_-40c_2.97v_wworst_p0-1f47e1c0` | `host-0189f370` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.30v_wd30_p0` | `gf180-pll-sim-sf_-40c_3.30v_wd30_p0-88d12cdd` | `host-58d19093` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.30v_wd70_p0` | `gf180-pll-sim-sf_-40c_3.30v_wd70_p0-d204833c` | `host-7cfd3f8f` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.30v_wedge_p0` | `gf180-pll-sim-sf_-40c_3.30v_wedge_p0-07e3d877` | `host-5052cfa4` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.30v_wideal_p0` | `gf180-pll-sim-sf_-40c_3.30v_wideal_p0-f689f015` | `host-50baa3d7` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.30v_wlevel_p0` | `gf180-pll-sim-sf_-40c_3.30v_wlevel_p0-4301fea9` | `host-ba409af2` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.30v_wworst_p0` | `gf180-pll-sim-sf_-40c_3.30v_wworst_p0-c11809cd` | `host-29e5e69e` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.63v_wd30_p0` | `gf180-pll-sim-sf_-40c_3.63v_wd30_p0-1e9222ae` | `host-e182d294` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.63v_wd70_p0` | `gf180-pll-sim-sf_-40c_3.63v_wd70_p0-37b4fdb5` | `host-c32b3ef6` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.63v_wedge_p0` | `gf180-pll-sim-sf_-40c_3.63v_wedge_p0-8b33c13d` | `host-093702ca` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.63v_wideal_p0` | `gf180-pll-sim-sf_-40c_3.63v_wideal_p0-689a50b1` | `host-bcb70071` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.63v_wlevel_p0` | `gf180-pll-sim-sf_-40c_3.63v_wlevel_p0-0f74291e` | `host-017798db` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.63v_wworst_p0` | `gf180-pll-sim-sf_-40c_3.63v_wworst_p0-bb7dcd7d` | `host-5761cbe0` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_2.97v_wd30_p0` | `gf180-pll-sim-sf_125c_2.97v_wd30_p0-072229ce` | `host-daf6c863` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_2.97v_wd70_p0` | `gf180-pll-sim-sf_125c_2.97v_wd70_p0-e05e1694` | `host-d176f0ef` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_2.97v_wedge_p0` | `gf180-pll-sim-sf_125c_2.97v_wedge_p0-c3a95aed` | `host-8755919a` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_2.97v_wideal_p0` | `gf180-pll-sim-sf_125c_2.97v_wideal_p0-5ab56d4a` | `host-7d61cc5e` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_2.97v_wlevel_p0` | `gf180-pll-sim-sf_125c_2.97v_wlevel_p0-f51067cd` | `host-ef78a2af` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_2.97v_wworst_p0` | `gf180-pll-sim-sf_125c_2.97v_wworst_p0-c30bde54` | `host-f6da31ae` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.30v_wd30_p0` | `gf180-pll-sim-sf_125c_3.30v_wd30_p0-93ede50a` | `host-aedbc1ed` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.30v_wd70_p0` | `gf180-pll-sim-sf_125c_3.30v_wd70_p0-d18a0df4` | `host-dbe59ba5` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.30v_wedge_p0` | `gf180-pll-sim-sf_125c_3.30v_wedge_p0-8ec51d15` | `host-ed6b75ed` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.30v_wideal_p0` | `gf180-pll-sim-sf_125c_3.30v_wideal_p0-97c066eb` | `host-2df79ce0` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.30v_wlevel_p0` | `gf180-pll-sim-sf_125c_3.30v_wlevel_p0-4113c1ac` | `host-882a7d98` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.30v_wworst_p0` | `gf180-pll-sim-sf_125c_3.30v_wworst_p0-0707916a` | `host-2e89b419` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.63v_wd30_p0` | `gf180-pll-sim-sf_125c_3.63v_wd30_p0-7979ee38` | `host-821d35a2` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.63v_wd70_p0` | `gf180-pll-sim-sf_125c_3.63v_wd70_p0-20e72410` | `host-760a1383` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.63v_wedge_p0` | `gf180-pll-sim-sf_125c_3.63v_wedge_p0-916a2459` | `host-7238d6b0` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.63v_wideal_p0` | `gf180-pll-sim-sf_125c_3.63v_wideal_p0-737b6fb6` | `host-cc3ffe66` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.63v_wlevel_p0` | `gf180-pll-sim-sf_125c_3.63v_wlevel_p0-7530a440` | `host-238453fd` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.63v_wworst_p0` | `gf180-pll-sim-sf_125c_3.63v_wworst_p0-054b5f55` | `host-8f4bcb87` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_2.97v_wd30_p0` | `gf180-pll-sim-sf_27c_2.97v_wd30_p0-f3fc480a` | `host-8bfaf365` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_2.97v_wd70_p0` | `gf180-pll-sim-sf_27c_2.97v_wd70_p0-15908d59` | `host-8956a891` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_2.97v_wedge_p0` | `gf180-pll-sim-sf_27c_2.97v_wedge_p0-8ccf48a1` | `host-35007ba2` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_2.97v_wideal_p0` | `gf180-pll-sim-sf_27c_2.97v_wideal_p0-72495634` | `host-5820c183` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_2.97v_wlevel_p0` | `gf180-pll-sim-sf_27c_2.97v_wlevel_p0-e1f80c16` | `host-99c24822` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_2.97v_wworst_p0` | `gf180-pll-sim-sf_27c_2.97v_wworst_p0-ec6ade51` | `host-7fce1058` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.30v_wd30_p0` | `gf180-pll-sim-sf_27c_3.30v_wd30_p0-658fb6b7` | `host-8ac2cb87` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.30v_wd70_p0` | `gf180-pll-sim-sf_27c_3.30v_wd70_p0-ad2fdfad` | `host-bb84a274` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.30v_wedge_p0` | `gf180-pll-sim-sf_27c_3.30v_wedge_p0-25176371` | `host-b3ce8a80` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.30v_wideal_p0` | `gf180-pll-sim-sf_27c_3.30v_wideal_p0-d04f443a` | `host-6f7703ee` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.30v_wlevel_p0` | `gf180-pll-sim-sf_27c_3.30v_wlevel_p0-1febacea` | `host-12b3ac11` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.30v_wworst_p0` | `gf180-pll-sim-sf_27c_3.30v_wworst_p0-b89980e1` | `host-c368d2ab` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.63v_wd30_p0` | `gf180-pll-sim-sf_27c_3.63v_wd30_p0-e7cc45e5` | `host-5079f82c` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.63v_wd70_p0` | `gf180-pll-sim-sf_27c_3.63v_wd70_p0-75f508e3` | `host-7048b070` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.63v_wedge_p0` | `gf180-pll-sim-sf_27c_3.63v_wedge_p0-a9e73bda` | `host-24f8f48c` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.63v_wideal_p0` | `gf180-pll-sim-sf_27c_3.63v_wideal_p0-7b3f4d1d` | `host-b8f3345b` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.63v_wlevel_p0` | `gf180-pll-sim-sf_27c_3.63v_wlevel_p0-3f0eed91` | `host-537022c1` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.63v_wworst_p0` | `gf180-pll-sim-sf_27c_3.63v_wworst_p0-58c4d59e` | `host-654e9311` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_2.97v_wd30_p0` | `gf180-pll-sim-ss_-40c_2.97v_wd30_p0-141a412f` | `host-b6899d57` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_2.97v_wd70_p0` | `gf180-pll-sim-ss_-40c_2.97v_wd70_p0-3d013c1a` | `host-00c6b163` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_2.97v_wedge_p0` | `gf180-pll-sim-ss_-40c_2.97v_wedge_p0-b6ba7331` | `host-48a35e3c` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_2.97v_wideal_p0` | `gf180-pll-sim-ss_-40c_2.97v_wideal_p0-7ca83481` | `host-4538a567` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_2.97v_wlevel_p0` | `gf180-pll-sim-ss_-40c_2.97v_wlevel_p0-54660a97` | `host-56e700e8` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_2.97v_wworst_p0` | `gf180-pll-sim-ss_-40c_2.97v_wworst_p0-877deeea` | `host-99d5826e` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.30v_wd30_p0` | `gf180-pll-sim-ss_-40c_3.30v_wd30_p0-247a392d` | `host-160c5866` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.30v_wd70_p0` | `gf180-pll-sim-ss_-40c_3.30v_wd70_p0-27d2178a` | `host-c1639e27` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.30v_wedge_p0` | `gf180-pll-sim-ss_-40c_3.30v_wedge_p0-5ac18fe5` | `host-8d276481` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.30v_wideal_p0` | `gf180-pll-sim-ss_-40c_3.30v_wideal_p0-6cb72557` | `host-26d19fe9` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.30v_wlevel_p0` | `gf180-pll-sim-ss_-40c_3.30v_wlevel_p0-42d009a1` | `host-9118661f` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.30v_wworst_p0` | `gf180-pll-sim-ss_-40c_3.30v_wworst_p0-00fadda0` | `host-77f35dce` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.63v_wd30_p0` | `gf180-pll-sim-ss_-40c_3.63v_wd30_p0-069ae837` | `host-b5e24db9` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.63v_wd70_p0` | `gf180-pll-sim-ss_-40c_3.63v_wd70_p0-b1ebee07` | `host-fdbb37c4` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.63v_wedge_p0` | `gf180-pll-sim-ss_-40c_3.63v_wedge_p0-6ff882cd` | `host-17e333c9` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.63v_wideal_p0` | `gf180-pll-sim-ss_-40c_3.63v_wideal_p0-3741eb92` | `host-76f1cf35` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.63v_wlevel_p0` | `gf180-pll-sim-ss_-40c_3.63v_wlevel_p0-1bfbbfdc` | `host-fbf4516e` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.63v_wworst_p0` | `gf180-pll-sim-ss_-40c_3.63v_wworst_p0-66b570a4` | `host-39d0b2e9` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wd30_p0` | `gf180-pll-sim-ss_125c_2.97v_wd30_p0-afb6d28f` | `host-ab90f572` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wd70_p0` | `gf180-pll-sim-ss_125c_2.97v_wd70_p0-ff8f68a8` | `host-7cd39554` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wedge_p0` | `gf180-pll-sim-ss_125c_2.97v_wedge_p0-d5c318fb` | `host-7db8ef7b` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wedge_pm200` | `gf180-pll-sim-ss_125c_2.97v_wedge_pm200-3ff983c9` | `host-8a85acc8` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wedge_pp200` | `gf180-pll-sim-ss_125c_2.97v_wedge_pp200-8ce8f9db` | `host-ba61f5e9` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wideal_p0` | `gf180-pll-sim-ss_125c_2.97v_wideal_p0-fbc4a389` | `host-1e8418c6` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wideal_pm200` | `gf180-pll-sim-ss_125c_2.97v_wideal_pm200-b9fed8a4` | `host-d10887be` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wideal_pp200` | `gf180-pll-sim-ss_125c_2.97v_wideal_pp200-fc802500` | `host-90a19df1` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wlevel_p0` | `gf180-pll-sim-ss_125c_2.97v_wlevel_p0-c4045273` | `host-9cfede65` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wworst_p0` | `gf180-pll-sim-ss_125c_2.97v_wworst_p0-f6aa1cff` | `host-eb7c50bd` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wworst_pm200` | `gf180-pll-sim-ss_125c_2.97v_wworst_pm200-eb5c737a` | `host-084741a1` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wworst_pp200` | `gf180-pll-sim-ss_125c_2.97v_wworst_pp200-7b4214ed` | `host-25137544` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.30v_wd30_p0` | `gf180-pll-sim-ss_125c_3.30v_wd30_p0-6e4c856d` | `host-12b6a505` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.30v_wd70_p0` | `gf180-pll-sim-ss_125c_3.30v_wd70_p0-350e7b93` | `host-a32d6364` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.30v_wedge_p0` | `gf180-pll-sim-ss_125c_3.30v_wedge_p0-41d00ae3` | `host-76333738` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.30v_wideal_p0` | `gf180-pll-sim-ss_125c_3.30v_wideal_p0-b232d67b` | `host-55e2a1a0` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.30v_wlevel_p0` | `gf180-pll-sim-ss_125c_3.30v_wlevel_p0-5f69ff1c` | `host-95d2cb7a` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.30v_wworst_p0` | `gf180-pll-sim-ss_125c_3.30v_wworst_p0-42c82151` | `host-5672448f` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.63v_wd30_p0` | `gf180-pll-sim-ss_125c_3.63v_wd30_p0-8703c8ba` | `host-e1c1ef6e` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.63v_wd70_p0` | `gf180-pll-sim-ss_125c_3.63v_wd70_p0-d8fccaac` | `host-94560a6f` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.63v_wedge_p0` | `gf180-pll-sim-ss_125c_3.63v_wedge_p0-63fc4c9d` | `host-8271d8d0` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.63v_wideal_p0` | `gf180-pll-sim-ss_125c_3.63v_wideal_p0-e0fa3540` | `host-f4638d13` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.63v_wlevel_p0` | `gf180-pll-sim-ss_125c_3.63v_wlevel_p0-ab96097c` | `host-54604263` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.63v_wworst_p0` | `gf180-pll-sim-ss_125c_3.63v_wworst_p0-e67da66f` | `host-a7146e93` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_2.97v_wd30_p0` | `gf180-pll-sim-ss_27c_2.97v_wd30_p0-679a3306` | `host-ef8be4a7` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_2.97v_wd70_p0` | `gf180-pll-sim-ss_27c_2.97v_wd70_p0-edf161bf` | `host-673414ac` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_2.97v_wedge_p0` | `gf180-pll-sim-ss_27c_2.97v_wedge_p0-3b1f8fb8` | `host-2fc901bf` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_2.97v_wideal_p0` | `gf180-pll-sim-ss_27c_2.97v_wideal_p0-ce6b6c9e` | `host-8ee10a50` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_2.97v_wlevel_p0` | `gf180-pll-sim-ss_27c_2.97v_wlevel_p0-fa4918b1` | `host-fbc75750` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_2.97v_wworst_p0` | `gf180-pll-sim-ss_27c_2.97v_wworst_p0-9201553e` | `host-df2d080f` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.30v_wd30_p0` | `gf180-pll-sim-ss_27c_3.30v_wd30_p0-9cc715a9` | `host-8dd25abe` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.30v_wd70_p0` | `gf180-pll-sim-ss_27c_3.30v_wd70_p0-71fe8b15` | `host-102ab5ef` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.30v_wedge_p0` | `gf180-pll-sim-ss_27c_3.30v_wedge_p0-2d3fbd6e` | `host-4549154b` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.30v_wideal_p0` | `gf180-pll-sim-ss_27c_3.30v_wideal_p0-3d27cd5b` | `host-eab831e8` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.30v_wlevel_p0` | `gf180-pll-sim-ss_27c_3.30v_wlevel_p0-c91b886a` | `host-6f684fb4` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.30v_wworst_p0` | `gf180-pll-sim-ss_27c_3.30v_wworst_p0-eeae8fee` | `host-d7c8d659` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.63v_wd30_p0` | `gf180-pll-sim-ss_27c_3.63v_wd30_p0-01705ab3` | `host-7ca4d8fa` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.63v_wd70_p0` | `gf180-pll-sim-ss_27c_3.63v_wd70_p0-83e62915` | `host-9f8ac314` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.63v_wedge_p0` | `gf180-pll-sim-ss_27c_3.63v_wedge_p0-1d4197d4` | `host-18fd5600` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.63v_wideal_p0` | `gf180-pll-sim-ss_27c_3.63v_wideal_p0-777063be` | `host-6f7703ee` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.63v_wlevel_p0` | `gf180-pll-sim-ss_27c_3.63v_wlevel_p0-3a1c5548` | `host-cf211b8d` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.63v_wworst_p0` | `gf180-pll-sim-ss_27c_3.63v_wworst_p0-aa2633bd` | `host-26f0b185` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_2.97v_wd30_p0` | `gf180-pll-sim-typical_-40c_2.97v_wd30_p0-5eab2935` | `host-3e9d7721` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_2.97v_wd70_p0` | `gf180-pll-sim-typical_-40c_2.97v_wd70_p0-03ddfe98` | `host-5a291e43` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_2.97v_wedge_p0` | `gf180-pll-sim-typical_-40c_2.97v_wedge_p0-50071abf` | `host-51f46901` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_2.97v_wideal_p0` | `gf180-pll-sim-typical_-40c_2.97v_wideal_p0-f0c066c0` | `host-2ff33ad1` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_2.97v_wlevel_p0` | `gf180-pll-sim-typical_-40c_2.97v_wlevel_p0-ee02e5a3` | `host-188e71f1` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_2.97v_wworst_p0` | `gf180-pll-sim-typical_-40c_2.97v_wworst_p0-dd49e811` | `host-cc3ffe66` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.30v_wd30_p0` | `gf180-pll-sim-typical_-40c_3.30v_wd30_p0-40758212` | `host-b8f3345b` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.30v_wd70_p0` | `gf180-pll-sim-typical_-40c_3.30v_wd70_p0-754e80b3` | `host-606ec452` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.30v_wedge_p0` | `gf180-pll-sim-typical_-40c_3.30v_wedge_p0-e59d9f7d` | `host-7e68e127` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.30v_wideal_p0` | `gf180-pll-sim-typical_-40c_3.30v_wideal_p0-73f1b757` | `host-51749c6e` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.30v_wlevel_p0` | `gf180-pll-sim-typical_-40c_3.30v_wlevel_p0-32d17f1b` | `host-d5900fa3` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.30v_wworst_p0` | `gf180-pll-sim-typical_-40c_3.30v_wworst_p0-fd311dec` | `host-e877a9ea` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.63v_wd30_p0` | `gf180-pll-sim-typical_-40c_3.63v_wd30_p0-83539bcd` | `host-36900dd1` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.63v_wd70_p0` | `gf180-pll-sim-typical_-40c_3.63v_wd70_p0-dbb8b561` | `host-8da0e215` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.63v_wedge_p0` | `gf180-pll-sim-typical_-40c_3.63v_wedge_p0-ae4b59eb` | `host-38e76024` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.63v_wideal_p0` | `gf180-pll-sim-typical_-40c_3.63v_wideal_p0-84c931eb` | `host-cd5207ae` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.63v_wlevel_p0` | `gf180-pll-sim-typical_-40c_3.63v_wlevel_p0-25809e15` | `host-e8496e2d` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.63v_wworst_p0` | `gf180-pll-sim-typical_-40c_3.63v_wworst_p0-50e8382d` | `host-475b8858` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_2.97v_wd30_p0` | `gf180-pll-sim-typical_125c_2.97v_wd30_p0-7a921bf9` | `host-83cab95e` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_2.97v_wd70_p0` | `gf180-pll-sim-typical_125c_2.97v_wd70_p0-66af112f` | `host-04f39914` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_2.97v_wedge_p0` | `gf180-pll-sim-typical_125c_2.97v_wedge_p0-7eb01347` | `host-229b0acf` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_2.97v_wideal_p0` | `gf180-pll-sim-typical_125c_2.97v_wideal_p0-eff78a8f` | `host-3689a9af` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_2.97v_wlevel_p0` | `gf180-pll-sim-typical_125c_2.97v_wlevel_p0-2f3a0cac` | `host-1d154ecf` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_2.97v_wworst_p0` | `gf180-pll-sim-typical_125c_2.97v_wworst_p0-d5ba48f4` | `host-99a72b9c` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.30v_wd30_p0` | `gf180-pll-sim-typical_125c_3.30v_wd30_p0-70f90573` | `host-c6c5eeb7` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.30v_wd70_p0` | `gf180-pll-sim-typical_125c_3.30v_wd70_p0-13697c34` | `host-d23a9555` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.30v_wedge_p0` | `gf180-pll-sim-typical_125c_3.30v_wedge_p0-f57bd758` | `host-d7c5e3db` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.30v_wideal_p0` | `gf180-pll-sim-typical_125c_3.30v_wideal_p0-eb62cdc9` | `host-51cb4366` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.30v_wlevel_p0` | `gf180-pll-sim-typical_125c_3.30v_wlevel_p0-024a5658` | `host-49f669f9` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.30v_wworst_p0` | `gf180-pll-sim-typical_125c_3.30v_wworst_p0-c2cb3406` | `host-33462e28` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.63v_wd30_p0` | `gf180-pll-sim-typical_125c_3.63v_wd30_p0-41ba40a5` | `host-325c9091` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.63v_wd70_p0` | `gf180-pll-sim-typical_125c_3.63v_wd70_p0-7b2e8a0a` | `host-01ff7c2b` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.63v_wedge_p0` | `gf180-pll-sim-typical_125c_3.63v_wedge_p0-1852cc0f` | `host-9d4b8331` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.63v_wideal_p0` | `gf180-pll-sim-typical_125c_3.63v_wideal_p0-fdc98a83` | `host-d18b221f` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.63v_wlevel_p0` | `gf180-pll-sim-typical_125c_3.63v_wlevel_p0-fe5b7706` | `host-031acd87` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.63v_wworst_p0` | `gf180-pll-sim-typical_125c_3.63v_wworst_p0-64d0b7c5` | `host-d123a935` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_2.97v_wd30_p0` | `gf180-pll-sim-typical_27c_2.97v_wd30_p0-1003071c` | `host-0743d5e0` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_2.97v_wd70_p0` | `gf180-pll-sim-typical_27c_2.97v_wd70_p0-ee2e7010` | `host-7a6019e0` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_2.97v_wedge_p0` | `gf180-pll-sim-typical_27c_2.97v_wedge_p0-4444b810` | `host-c9c4d68f` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_2.97v_wideal_p0` | `gf180-pll-sim-typical_27c_2.97v_wideal_p0-aeebccb5` | `host-52f6b595` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_2.97v_wlevel_p0` | `gf180-pll-sim-typical_27c_2.97v_wlevel_p0-c5beeba2` | `host-918b4714` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_2.97v_wworst_p0` | `gf180-pll-sim-typical_27c_2.97v_wworst_p0-320debf0` | `host-979097a9` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wd30_p0` | `gf180-pll-sim-typical_27c_3.30v_wd30_p0-45d90454` | `host-7fae46ea` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wd70_p0` | `gf180-pll-sim-typical_27c_3.30v_wd70_p0-79fcad2a` | `host-c22295fa` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wedge_p0` | `gf180-pll-sim-typical_27c_3.30v_wedge_p0-d69ccc70` | `host-e26f903e` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wedge_pm200` | `gf180-pll-sim-typical_27c_3.30v_wedge_pm200-a5ffd17a` | `host-9eae86f6` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wedge_pp200` | `gf180-pll-sim-typical_27c_3.30v_wedge_pp200-e314c77a` | `host-979cb006` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wideal_p0` | `gf180-pll-sim-typical_27c_3.30v_wideal_p0-ddbee4fc` | `host-30b6706a` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wideal_pm200` | `gf180-pll-sim-typical_27c_3.30v_wideal_pm200-1f0a2d24` | `host-59262c87` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wideal_pp200` | `gf180-pll-sim-typical_27c_3.30v_wideal_pp200-8f40df1f` | `host-0923141d` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wlevel_p0` | `gf180-pll-sim-typical_27c_3.30v_wlevel_p0-0f37a665` | `host-9740710f` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wworst_p0` | `gf180-pll-sim-typical_27c_3.30v_wworst_p0-bd885254` | `host-d36f1056` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wworst_pm200` | `gf180-pll-sim-typical_27c_3.30v_wworst_pm200-fd030b94` | `host-a2d8d96d` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wworst_pp200` | `gf180-pll-sim-typical_27c_3.30v_wworst_pp200-d66904e3` | `host-825bbd56` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.63v_wd30_p0` | `gf180-pll-sim-typical_27c_3.63v_wd30_p0-19426fff` | `host-55571479` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.63v_wd70_p0` | `gf180-pll-sim-typical_27c_3.63v_wd70_p0-eefc086e` | `host-6b01d6e0` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.63v_wedge_p0` | `gf180-pll-sim-typical_27c_3.63v_wedge_p0-a3966a3c` | `host-bcd05f42` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.63v_wideal_p0` | `gf180-pll-sim-typical_27c_3.63v_wideal_p0-15fc1480` | `host-5c7cafe5` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.63v_wlevel_p0` | `gf180-pll-sim-typical_27c_3.63v_wlevel_p0-cd5a8eb7` | `host-3b9c0870` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.63v_wworst_p0` | `gf180-pll-sim-typical_27c_3.63v_wworst_p0-8f62fc71` | `host-48077814` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
