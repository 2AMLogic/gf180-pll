# Batch executor identity for `sim/reference-input-contract`, 2026-12-21 — the six-point pilot and the 288-point grid

Issue [#680](https://github.com/2AMLogic/gf180-pll/issues/680) requires the
`reference-input-contract` grid to be run on "the currently deployed batch
executor" and requires the executor's identity to be **retained from actual
execution evidence**, because the banner alone cannot tell the builds apart:
`ngspice-47` and its patched successor `47p1` print the same banner, and so
does the build installed at the path `sim/README.md`'s pin text names. The
harness record carries only that banner (`Simulator: ngspice-47 : Circuit
level simulation program`). This note retains what the record cannot: per-job
ids, execution hosts, the simulator's creation date, the image manifest, the
PDK stamp and the staged-init checksum, read from each job's own collected
`ngspice.env` / `ngspice.rc` / `ngspice.host` / `ngspice.log`.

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
| `ngspice.host` | the executing instance's hostname |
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
| `typical_-40c_2.97v_wedge_p0` | `gf180-pll-sim-typical_-40c_2.97v_wedge_p0-b3f573c3` | `ip-172-31-70-64` | 0 | 0 | 2.85958e-10 | 2.85958e-10 |
| `typical_-40c_3.30v_wedge_p0` | `gf180-pll-sim-typical_-40c_3.30v_wedge_p0-6098028f` | `ip-172-31-78-93` | 0 | 0 | 2.56388e-10 | 2.56388e-10 |
| `typical_-40c_3.63v_wedge_p0` | `gf180-pll-sim-typical_-40c_3.63v_wedge_p0-b1db6f45` | `ip-172-31-67-244` | 0 | 0 | 2.41983e-10 | 2.41983e-10 |
| `ff_-40c_2.97v_wedge_p0` | `gf180-pll-sim-ff_-40c_2.97v_wedge_p0-56e2dde0` | `ip-172-31-44-11` | 0 | 0 | 2.24827e-10 | 2.24827e-10 |
| `ff_-40c_3.30v_wedge_p0` | `gf180-pll-sim-ff_-40c_3.30v_wedge_p0-d921beeb` | `ip-172-31-47-172` | 0 | 0 | 2.08867e-10 | 2.08867e-10 |
| `ff_-40c_3.63v_wedge_p0` | `gf180-pll-sim-ff_-40c_3.63v_wedge_p0-badd327b` | `ip-172-31-42-175` | 0 | 0 | 2.03094e-10 | 2.03094e-10 |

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
the overlap DR-045 Decision 3 rests on.

## The grid (record 20261221-053627-de47ed5)

- Minting attempt: `python3 sim/run_corners.py reference-input-contract --backend batch --batch-apply -j 8 --timeout 900 --artifact-store --resume 20261221-053627-de47ed5` (capacity wait 600 s per launch), 81 minutes of wall clock on a fleet that was over its vCPU budget for part of the run (336 vCPU in use against 224 at 06:03 UTC).
- All 288 declared points were executed. 286 carry `d_ref`; 2 do not — an electrical outcome (no third mid-rail `UP` crossing to time), not a job failure.
- Each of the 288 jobs represented in the record (31 replayed points and 257 freshly simulated points) supplied a collected `ngspice.env` naming one executor: `Mon Dec  7 11:16:27 UTC 2026`, image `2026-12-15T03:25:41Z`, PDK `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, init `d6efd5b2…`, solver `SPARSE 1.3`; 0 non-zero simulator exits, 0 timestep diagnostics, 283 distinct execution hosts.
- The harness's own lines: 8 concurrent off-host job(s) dispatched through the `batch` execution backend (sim/harness/execution.py) -- the host that minted this record ran no ngspice of i … 288 point(s) across 254 named execution host(s) -- `ip-172-31-1-141` (1), `ip-172-31-1-71` (1), `ip-172-31-10-208` (1),  …
- The minting attempt used `--artifact-store` for the 288 logs and `raw_measures.csv`. At minting, all 288 log copies matched the SHA-256 digests in the end-of-run manifest. The copies and three derived CSVs are in `sim/reference-input-contract/corners/20261221-053627-de47ed5/`.
- The two missing manifests were generated under `manifests/artifacts/` in the minting workspace. The Builder session was `step-builder-680-1797831126` on `host-523c5da3`. [Builder lease for #680](https://github.com/2AMLogic/gf180-pll/issues/680#issuecomment-7902674088)
  - `reference-input-contract-20261221-053627-de47ed5.manifest.json` (end of run)
  - `reference-input-contract-perpoint-20261221-053627-de47ed5.manifest.json` (per point)

  The end-of-run manifest is needed to verify the 288 stored logs and `raw_measures.csv` with `klt artifact verify` on a broker-enabled worker.
- The record's provenance line reads `DIRTY tree`: at minting the worktree held the earlier attempts' untracked corner logs. `git diff origin/main -- sim/reference-input-contract/testbench/` was and is empty.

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
  fleet uncollected. The build-identity table covers the 15 collected and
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
| `ff_-40c_2.97v_wd30_p0` | `gf180-pll-sim-ff_-40c_2.97v_wd30_p0-43c61085` | `ip-172-31-1-71` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_2.97v_wd70_p0` | `gf180-pll-sim-ff_-40c_2.97v_wd70_p0-da4e1246` | `ip-172-31-83-29` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_2.97v_wedge_p0` | `gf180-pll-sim-ff_-40c_2.97v_wedge_p0-d8f6050d` | `ip-172-31-19-80` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_2.97v_wideal_p0` | `gf180-pll-sim-ff_-40c_2.97v_wideal_p0-30954437` | `ip-172-31-89-41` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_2.97v_wlevel_p0` | `gf180-pll-sim-ff_-40c_2.97v_wlevel_p0-5de1cb68` | `ip-172-31-28-203` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_2.97v_wworst_p0` | `gf180-pll-sim-ff_-40c_2.97v_wworst_p0-4287793f` | `ip-172-31-85-15` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.30v_wd30_p0` | `gf180-pll-sim-ff_-40c_3.30v_wd30_p0-952c7e65` | `ip-172-31-39-3` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.30v_wd70_p0` | `gf180-pll-sim-ff_-40c_3.30v_wd70_p0-d715c9c1` | `ip-172-31-46-193` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.30v_wedge_p0` | `gf180-pll-sim-ff_-40c_3.30v_wedge_p0-fe38ff13` | `ip-172-31-15-107` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.30v_wideal_p0` | `gf180-pll-sim-ff_-40c_3.30v_wideal_p0-5ccc8c5f` | `ip-172-31-46-114` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.30v_wlevel_p0` | `gf180-pll-sim-ff_-40c_3.30v_wlevel_p0-6e72d296` | `ip-172-31-1-141` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.30v_wworst_p0` | `gf180-pll-sim-ff_-40c_3.30v_wworst_p0-03ceb570` | `ip-172-31-33-149` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wd30_p0` | `gf180-pll-sim-ff_-40c_3.63v_wd30_p0-0247cad8` | `ip-172-31-40-185` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wd70_p0` | `gf180-pll-sim-ff_-40c_3.63v_wd70_p0-769883cb` | `ip-172-31-25-31` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wedge_p0` | `gf180-pll-sim-ff_-40c_3.63v_wedge_p0-f6bc5e30` | `ip-172-31-12-185` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wedge_pm200` | `gf180-pll-sim-ff_-40c_3.63v_wedge_pm200-3dd05b68` | `ip-172-31-71-170` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wedge_pp200` | `gf180-pll-sim-ff_-40c_3.63v_wedge_pp200-86df98c8` | `ip-172-31-40-254` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wideal_p0` | `gf180-pll-sim-ff_-40c_3.63v_wideal_p0-6eb3265e` | `ip-172-31-44-120` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wideal_pm200` | `gf180-pll-sim-ff_-40c_3.63v_wideal_pm200-1c683865` | `ip-172-31-69-49` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wideal_pp200` | `gf180-pll-sim-ff_-40c_3.63v_wideal_pp200-f4e2ee9e` | `ip-172-31-68-135` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wlevel_p0` | `gf180-pll-sim-ff_-40c_3.63v_wlevel_p0-50fa412f` | `ip-172-31-83-64` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wworst_p0` | `gf180-pll-sim-ff_-40c_3.63v_wworst_p0-2d93dd4f` | `ip-172-31-5-8` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wworst_pm200` | `gf180-pll-sim-ff_-40c_3.63v_wworst_pm200-38a01bb1` | `ip-172-31-69-220` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_-40c_3.63v_wworst_pp200` | `gf180-pll-sim-ff_-40c_3.63v_wworst_pp200-69821880` | `ip-172-31-70-147` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_2.97v_wd30_p0` | `gf180-pll-sim-ff_125c_2.97v_wd30_p0-e9388990` | `ip-172-31-16-236` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_2.97v_wd70_p0` | `gf180-pll-sim-ff_125c_2.97v_wd70_p0-73b9b1d7` | `ip-172-31-36-125` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_2.97v_wedge_p0` | `gf180-pll-sim-ff_125c_2.97v_wedge_p0-22b4ce3b` | `ip-172-31-34-74` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_2.97v_wideal_p0` | `gf180-pll-sim-ff_125c_2.97v_wideal_p0-82b103d3` | `ip-172-31-36-244` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_2.97v_wlevel_p0` | `gf180-pll-sim-ff_125c_2.97v_wlevel_p0-8c9bb1ab` | `ip-172-31-28-6` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_2.97v_wworst_p0` | `gf180-pll-sim-ff_125c_2.97v_wworst_p0-d68752a7` | `ip-172-31-35-211` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.30v_wd30_p0` | `gf180-pll-sim-ff_125c_3.30v_wd30_p0-335b82eb` | `ip-172-31-78-34` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.30v_wd70_p0` | `gf180-pll-sim-ff_125c_3.30v_wd70_p0-7733f713` | `ip-172-31-38-57` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.30v_wedge_p0` | `gf180-pll-sim-ff_125c_3.30v_wedge_p0-f0cf0827` | `ip-172-31-45-17` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.30v_wideal_p0` | `gf180-pll-sim-ff_125c_3.30v_wideal_p0-0b0d6db4` | `ip-172-31-82-102` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.30v_wlevel_p0` | `gf180-pll-sim-ff_125c_3.30v_wlevel_p0-38b4af86` | `ip-172-31-21-91` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.30v_wworst_p0` | `gf180-pll-sim-ff_125c_3.30v_wworst_p0-7dd676ad` | `ip-172-31-42-175` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.63v_wd30_p0` | `gf180-pll-sim-ff_125c_3.63v_wd30_p0-1682b32d` | `ip-172-31-16-118` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.63v_wd70_p0` | `gf180-pll-sim-ff_125c_3.63v_wd70_p0-906e8333` | `ip-172-31-39-249` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.63v_wedge_p0` | `gf180-pll-sim-ff_125c_3.63v_wedge_p0-bd286f1f` | `ip-172-31-26-203` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.63v_wideal_p0` | `gf180-pll-sim-ff_125c_3.63v_wideal_p0-7d6de4f8` | `ip-172-31-38-51` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.63v_wlevel_p0` | `gf180-pll-sim-ff_125c_3.63v_wlevel_p0-696e6931` | `ip-172-31-75-42` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_125c_3.63v_wworst_p0` | `gf180-pll-sim-ff_125c_3.63v_wworst_p0-b4836c9b` | `ip-172-31-4-203` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_2.97v_wd30_p0` | `gf180-pll-sim-ff_27c_2.97v_wd30_p0-b8d2ad7c` | `ip-172-31-20-84` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_2.97v_wd70_p0` | `gf180-pll-sim-ff_27c_2.97v_wd70_p0-c808c1a2` | `ip-172-31-15-186` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_2.97v_wedge_p0` | `gf180-pll-sim-ff_27c_2.97v_wedge_p0-681dcdd6` | `ip-172-31-5-164` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_2.97v_wideal_p0` | `gf180-pll-sim-ff_27c_2.97v_wideal_p0-7af7fea3` | `ip-172-31-71-236` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_2.97v_wlevel_p0` | `gf180-pll-sim-ff_27c_2.97v_wlevel_p0-725191f9` | `ip-172-31-27-231` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_2.97v_wworst_p0` | `gf180-pll-sim-ff_27c_2.97v_wworst_p0-667347c4` | `ip-172-31-94-99` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.30v_wd30_p0` | `gf180-pll-sim-ff_27c_3.30v_wd30_p0-0af3c62a` | `ip-172-31-34-165` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.30v_wd70_p0` | `gf180-pll-sim-ff_27c_3.30v_wd70_p0-24c8dcd4` | `ip-172-31-43-17` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.30v_wedge_p0` | `gf180-pll-sim-ff_27c_3.30v_wedge_p0-d195a0be` | `ip-172-31-10-208` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.30v_wideal_p0` | `gf180-pll-sim-ff_27c_3.30v_wideal_p0-920a730c` | `ip-172-31-92-79` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.30v_wlevel_p0` | `gf180-pll-sim-ff_27c_3.30v_wlevel_p0-9bfff56c` | `ip-172-31-28-51` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.30v_wworst_p0` | `gf180-pll-sim-ff_27c_3.30v_wworst_p0-ac7c3352` | `ip-172-31-88-126` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.63v_wd30_p0` | `gf180-pll-sim-ff_27c_3.63v_wd30_p0-84b5ee11` | `ip-172-31-86-112` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.63v_wd70_p0` | `gf180-pll-sim-ff_27c_3.63v_wd70_p0-89d6aaf0` | `ip-172-31-41-143` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.63v_wedge_p0` | `gf180-pll-sim-ff_27c_3.63v_wedge_p0-b629404d` | `ip-172-31-70-189` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.63v_wideal_p0` | `gf180-pll-sim-ff_27c_3.63v_wideal_p0-dac779b2` | `ip-172-31-94-151` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.63v_wlevel_p0` | `gf180-pll-sim-ff_27c_3.63v_wlevel_p0-a87e67d0` | `ip-172-31-21-114` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ff_27c_3.63v_wworst_p0` | `gf180-pll-sim-ff_27c_3.63v_wworst_p0-e8829696` | `ip-172-31-34-235` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_2.97v_wd30_p0` | `gf180-pll-sim-fs_-40c_2.97v_wd30_p0-71249690` | `ip-172-31-40-185` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_2.97v_wd70_p0` | `gf180-pll-sim-fs_-40c_2.97v_wd70_p0-6a4d1511` | `ip-172-31-44-108` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_2.97v_wedge_p0` | `gf180-pll-sim-fs_-40c_2.97v_wedge_p0-bcff5b53` | `ip-172-31-34-9` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_2.97v_wideal_p0` | `gf180-pll-sim-fs_-40c_2.97v_wideal_p0-57ebcf53` | `ip-172-31-47-198` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_2.97v_wlevel_p0` | `gf180-pll-sim-fs_-40c_2.97v_wlevel_p0-bae66530` | `ip-172-31-37-7` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_2.97v_wworst_p0` | `gf180-pll-sim-fs_-40c_2.97v_wworst_p0-a56a56a8` | `ip-172-31-39-144` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.30v_wd30_p0` | `gf180-pll-sim-fs_-40c_3.30v_wd30_p0-b4078ad9` | `ip-172-31-42-24` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.30v_wd70_p0` | `gf180-pll-sim-fs_-40c_3.30v_wd70_p0-932a0115` | `ip-172-31-47-189` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.30v_wedge_p0` | `gf180-pll-sim-fs_-40c_3.30v_wedge_p0-cf15a527` | `ip-172-31-41-88` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.30v_wideal_p0` | `gf180-pll-sim-fs_-40c_3.30v_wideal_p0-c8843225` | `ip-172-31-46-111` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.30v_wlevel_p0` | `gf180-pll-sim-fs_-40c_3.30v_wlevel_p0-c1516391` | `ip-172-31-42-90` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.30v_wworst_p0` | `gf180-pll-sim-fs_-40c_3.30v_wworst_p0-173182a8` | `ip-172-31-36-44` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.63v_wd30_p0` | `gf180-pll-sim-fs_-40c_3.63v_wd30_p0-ac17ee9e` | `ip-172-31-42-35` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.63v_wd70_p0` | `gf180-pll-sim-fs_-40c_3.63v_wd70_p0-523f788e` | `ip-172-31-79-181` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.63v_wedge_p0` | `gf180-pll-sim-fs_-40c_3.63v_wedge_p0-6247dc99` | `ip-172-31-34-88` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.63v_wideal_p0` | `gf180-pll-sim-fs_-40c_3.63v_wideal_p0-9fe43fbd` | `ip-172-31-43-51` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.63v_wlevel_p0` | `gf180-pll-sim-fs_-40c_3.63v_wlevel_p0-4e780772` | `ip-172-31-45-154` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_-40c_3.63v_wworst_p0` | `gf180-pll-sim-fs_-40c_3.63v_wworst_p0-8ae0c77a` | `ip-172-31-43-116` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_2.97v_wd30_p0` | `gf180-pll-sim-fs_125c_2.97v_wd30_p0-362b9f64` | `ip-172-31-41-3` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_2.97v_wd70_p0` | `gf180-pll-sim-fs_125c_2.97v_wd70_p0-9ecf169f` | `ip-172-31-45-133` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_2.97v_wedge_p0` | `gf180-pll-sim-fs_125c_2.97v_wedge_p0-85ff143a` | `ip-172-31-37-218` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_2.97v_wideal_p0` | `gf180-pll-sim-fs_125c_2.97v_wideal_p0-fd45aaf4` | `ip-172-31-78-45` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_2.97v_wlevel_p0` | `gf180-pll-sim-fs_125c_2.97v_wlevel_p0-19b9eb89` | `ip-172-31-36-52` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_2.97v_wworst_p0` | `gf180-pll-sim-fs_125c_2.97v_wworst_p0-e914361e` | `ip-172-31-67-205` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.30v_wd30_p0` | `gf180-pll-sim-fs_125c_3.30v_wd30_p0-b44cf131` | `ip-172-31-78-216` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.30v_wd70_p0` | `gf180-pll-sim-fs_125c_3.30v_wd70_p0-f5a184ee` | `ip-172-31-45-161` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.30v_wedge_p0` | `gf180-pll-sim-fs_125c_3.30v_wedge_p0-f67ffe9c` | `ip-172-31-65-155` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.30v_wideal_p0` | `gf180-pll-sim-fs_125c_3.30v_wideal_p0-6bdd7a18` | `ip-172-31-25-144` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.30v_wlevel_p0` | `gf180-pll-sim-fs_125c_3.30v_wlevel_p0-2efea3e5` | `ip-172-31-78-99` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.30v_wworst_p0` | `gf180-pll-sim-fs_125c_3.30v_wworst_p0-24bba0a9` | `ip-172-31-76-227` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.63v_wd30_p0` | `gf180-pll-sim-fs_125c_3.63v_wd30_p0-cea3d410` | `ip-172-31-88-223` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.63v_wd70_p0` | `gf180-pll-sim-fs_125c_3.63v_wd70_p0-e78c15d3` | `ip-172-31-20-128` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.63v_wedge_p0` | `gf180-pll-sim-fs_125c_3.63v_wedge_p0-3e7523f6` | `ip-172-31-69-2` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.63v_wideal_p0` | `gf180-pll-sim-fs_125c_3.63v_wideal_p0-27f01665` | `ip-172-31-68-18` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.63v_wlevel_p0` | `gf180-pll-sim-fs_125c_3.63v_wlevel_p0-9e8e322b` | `ip-172-31-65-228` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_125c_3.63v_wworst_p0` | `gf180-pll-sim-fs_125c_3.63v_wworst_p0-0bf12afe` | `ip-172-31-74-108` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_2.97v_wd30_p0` | `gf180-pll-sim-fs_27c_2.97v_wd30_p0-4b83849d` | `ip-172-31-34-152` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_2.97v_wd70_p0` | `gf180-pll-sim-fs_27c_2.97v_wd70_p0-dff771b7` | `ip-172-31-38-79` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_2.97v_wedge_p0` | `gf180-pll-sim-fs_27c_2.97v_wedge_p0-b1d941b2` | `ip-172-31-37-32` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_2.97v_wideal_p0` | `gf180-pll-sim-fs_27c_2.97v_wideal_p0-eeaf1b72` | `ip-172-31-40-219` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_2.97v_wlevel_p0` | `gf180-pll-sim-fs_27c_2.97v_wlevel_p0-fa8117ad` | `ip-172-31-69-224` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_2.97v_wworst_p0` | `gf180-pll-sim-fs_27c_2.97v_wworst_p0-8d4a010d` | `ip-172-31-45-74` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.30v_wd30_p0` | `gf180-pll-sim-fs_27c_3.30v_wd30_p0-a2b39197` | `ip-172-31-79-253` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.30v_wd70_p0` | `gf180-pll-sim-fs_27c_3.30v_wd70_p0-f4fd8c27` | `ip-172-31-72-125` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.30v_wedge_p0` | `gf180-pll-sim-fs_27c_3.30v_wedge_p0-a025a3aa` | `ip-172-31-77-66` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.30v_wideal_p0` | `gf180-pll-sim-fs_27c_3.30v_wideal_p0-dbdf408e` | `ip-172-31-73-90` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.30v_wlevel_p0` | `gf180-pll-sim-fs_27c_3.30v_wlevel_p0-a178d101` | `ip-172-31-65-59` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.30v_wworst_p0` | `gf180-pll-sim-fs_27c_3.30v_wworst_p0-49f318db` | `ip-172-31-39-109` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.63v_wd30_p0` | `gf180-pll-sim-fs_27c_3.63v_wd30_p0-ca13cd2b` | `ip-172-31-68-72` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.63v_wd70_p0` | `gf180-pll-sim-fs_27c_3.63v_wd70_p0-c1fbbeca` | `ip-172-31-65-30` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.63v_wedge_p0` | `gf180-pll-sim-fs_27c_3.63v_wedge_p0-5b73b264` | `ip-172-31-69-243` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.63v_wideal_p0` | `gf180-pll-sim-fs_27c_3.63v_wideal_p0-8fcded11` | `ip-172-31-39-2` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.63v_wlevel_p0` | `gf180-pll-sim-fs_27c_3.63v_wlevel_p0-51882cd2` | `ip-172-31-67-100` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `fs_27c_3.63v_wworst_p0` | `gf180-pll-sim-fs_27c_3.63v_wworst_p0-49908a92` | `ip-172-31-34-184` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_2.97v_wd30_p0` | `gf180-pll-sim-sf_-40c_2.97v_wd30_p0-e19a4e60` | `ip-172-31-71-78` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_2.97v_wd70_p0` | `gf180-pll-sim-sf_-40c_2.97v_wd70_p0-086a809f` | `ip-172-31-65-179` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_2.97v_wedge_p0` | `gf180-pll-sim-sf_-40c_2.97v_wedge_p0-2feaa349` | `ip-172-31-70-89` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_2.97v_wideal_p0` | `gf180-pll-sim-sf_-40c_2.97v_wideal_p0-bec98287` | `ip-172-31-75-63` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_2.97v_wlevel_p0` | `gf180-pll-sim-sf_-40c_2.97v_wlevel_p0-55f42236` | `ip-172-31-65-197` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_2.97v_wworst_p0` | `gf180-pll-sim-sf_-40c_2.97v_wworst_p0-1f47e1c0` | `ip-172-31-79-242` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.30v_wd30_p0` | `gf180-pll-sim-sf_-40c_3.30v_wd30_p0-88d12cdd` | `ip-172-31-73-29` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.30v_wd70_p0` | `gf180-pll-sim-sf_-40c_3.30v_wd70_p0-d204833c` | `ip-172-31-65-138` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.30v_wedge_p0` | `gf180-pll-sim-sf_-40c_3.30v_wedge_p0-07e3d877` | `ip-172-31-77-151` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.30v_wideal_p0` | `gf180-pll-sim-sf_-40c_3.30v_wideal_p0-f689f015` | `ip-172-31-65-196` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.30v_wlevel_p0` | `gf180-pll-sim-sf_-40c_3.30v_wlevel_p0-4301fea9` | `ip-172-31-78-124` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.30v_wworst_p0` | `gf180-pll-sim-sf_-40c_3.30v_wworst_p0-c11809cd` | `ip-172-31-75-207` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.63v_wd30_p0` | `gf180-pll-sim-sf_-40c_3.63v_wd30_p0-1e9222ae` | `ip-172-31-71-125` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.63v_wd70_p0` | `gf180-pll-sim-sf_-40c_3.63v_wd70_p0-37b4fdb5` | `ip-172-31-69-227` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.63v_wedge_p0` | `gf180-pll-sim-sf_-40c_3.63v_wedge_p0-8b33c13d` | `ip-172-31-68-73` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.63v_wideal_p0` | `gf180-pll-sim-sf_-40c_3.63v_wideal_p0-689a50b1` | `ip-172-31-71-88` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.63v_wlevel_p0` | `gf180-pll-sim-sf_-40c_3.63v_wlevel_p0-0f74291e` | `ip-172-31-78-46` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_-40c_3.63v_wworst_p0` | `gf180-pll-sim-sf_-40c_3.63v_wworst_p0-bb7dcd7d` | `ip-172-31-72-209` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_2.97v_wd30_p0` | `gf180-pll-sim-sf_125c_2.97v_wd30_p0-072229ce` | `ip-172-31-75-172` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_2.97v_wd70_p0` | `gf180-pll-sim-sf_125c_2.97v_wd70_p0-e05e1694` | `ip-172-31-70-24` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_2.97v_wedge_p0` | `gf180-pll-sim-sf_125c_2.97v_wedge_p0-c3a95aed` | `ip-172-31-71-72` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_2.97v_wideal_p0` | `gf180-pll-sim-sf_125c_2.97v_wideal_p0-5ab56d4a` | `ip-172-31-79-191` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_2.97v_wlevel_p0` | `gf180-pll-sim-sf_125c_2.97v_wlevel_p0-f51067cd` | `ip-172-31-78-176` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_2.97v_wworst_p0` | `gf180-pll-sim-sf_125c_2.97v_wworst_p0-c30bde54` | `ip-172-31-69-144` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.30v_wd30_p0` | `gf180-pll-sim-sf_125c_3.30v_wd30_p0-93ede50a` | `ip-172-31-66-173` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.30v_wd70_p0` | `gf180-pll-sim-sf_125c_3.30v_wd70_p0-d18a0df4` | `ip-172-31-77-143` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.30v_wedge_p0` | `gf180-pll-sim-sf_125c_3.30v_wedge_p0-8ec51d15` | `ip-172-31-71-56` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.30v_wideal_p0` | `gf180-pll-sim-sf_125c_3.30v_wideal_p0-97c066eb` | `ip-172-31-77-114` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.30v_wlevel_p0` | `gf180-pll-sim-sf_125c_3.30v_wlevel_p0-4113c1ac` | `ip-172-31-68-92` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.30v_wworst_p0` | `gf180-pll-sim-sf_125c_3.30v_wworst_p0-0707916a` | `ip-172-31-73-147` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.63v_wd30_p0` | `gf180-pll-sim-sf_125c_3.63v_wd30_p0-7979ee38` | `ip-172-31-64-116` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.63v_wd70_p0` | `gf180-pll-sim-sf_125c_3.63v_wd70_p0-20e72410` | `ip-172-31-69-232` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.63v_wedge_p0` | `gf180-pll-sim-sf_125c_3.63v_wedge_p0-916a2459` | `ip-172-31-4-8` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.63v_wideal_p0` | `gf180-pll-sim-sf_125c_3.63v_wideal_p0-737b6fb6` | `ip-172-31-67-62` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.63v_wlevel_p0` | `gf180-pll-sim-sf_125c_3.63v_wlevel_p0-7530a440` | `ip-172-31-41-253` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_125c_3.63v_wworst_p0` | `gf180-pll-sim-sf_125c_3.63v_wworst_p0-054b5f55` | `ip-172-31-78-78` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_2.97v_wd30_p0` | `gf180-pll-sim-sf_27c_2.97v_wd30_p0-f3fc480a` | `ip-172-31-88-158` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_2.97v_wd70_p0` | `gf180-pll-sim-sf_27c_2.97v_wd70_p0-15908d59` | `ip-172-31-43-158` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_2.97v_wedge_p0` | `gf180-pll-sim-sf_27c_2.97v_wedge_p0-8ccf48a1` | `ip-172-31-64-57` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_2.97v_wideal_p0` | `gf180-pll-sim-sf_27c_2.97v_wideal_p0-72495634` | `ip-172-31-74-163` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_2.97v_wlevel_p0` | `gf180-pll-sim-sf_27c_2.97v_wlevel_p0-e1f80c16` | `ip-172-31-66-134` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_2.97v_wworst_p0` | `gf180-pll-sim-sf_27c_2.97v_wworst_p0-ec6ade51` | `ip-172-31-73-62` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.30v_wd30_p0` | `gf180-pll-sim-sf_27c_3.30v_wd30_p0-658fb6b7` | `ip-172-31-2-62` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.30v_wd70_p0` | `gf180-pll-sim-sf_27c_3.30v_wd70_p0-ad2fdfad` | `ip-172-31-72-195` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.30v_wedge_p0` | `gf180-pll-sim-sf_27c_3.30v_wedge_p0-25176371` | `ip-172-31-65-220` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.30v_wideal_p0` | `gf180-pll-sim-sf_27c_3.30v_wideal_p0-d04f443a` | `ip-172-31-71-196` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.30v_wlevel_p0` | `gf180-pll-sim-sf_27c_3.30v_wlevel_p0-1febacea` | `ip-172-31-71-239` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.30v_wworst_p0` | `gf180-pll-sim-sf_27c_3.30v_wworst_p0-b89980e1` | `ip-172-31-76-130` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.63v_wd30_p0` | `gf180-pll-sim-sf_27c_3.63v_wd30_p0-e7cc45e5` | `ip-172-31-13-126` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.63v_wd70_p0` | `gf180-pll-sim-sf_27c_3.63v_wd70_p0-75f508e3` | `ip-172-31-78-116` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.63v_wedge_p0` | `gf180-pll-sim-sf_27c_3.63v_wedge_p0-a9e73bda` | `ip-172-31-79-174` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.63v_wideal_p0` | `gf180-pll-sim-sf_27c_3.63v_wideal_p0-7b3f4d1d` | `ip-172-31-72-240` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.63v_wlevel_p0` | `gf180-pll-sim-sf_27c_3.63v_wlevel_p0-3f0eed91` | `ip-172-31-76-216` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `sf_27c_3.63v_wworst_p0` | `gf180-pll-sim-sf_27c_3.63v_wworst_p0-58c4d59e` | `ip-172-31-70-12` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_2.97v_wd30_p0` | `gf180-pll-sim-ss_-40c_2.97v_wd30_p0-141a412f` | `ip-172-31-85-61` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_2.97v_wd70_p0` | `gf180-pll-sim-ss_-40c_2.97v_wd70_p0-3d013c1a` | `ip-172-31-75-195` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_2.97v_wedge_p0` | `gf180-pll-sim-ss_-40c_2.97v_wedge_p0-b6ba7331` | `ip-172-31-78-36` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_2.97v_wideal_p0` | `gf180-pll-sim-ss_-40c_2.97v_wideal_p0-7ca83481` | `ip-172-31-47-10` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_2.97v_wlevel_p0` | `gf180-pll-sim-ss_-40c_2.97v_wlevel_p0-54660a97` | `ip-172-31-89-240` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_2.97v_wworst_p0` | `gf180-pll-sim-ss_-40c_2.97v_wworst_p0-877deeea` | `ip-172-31-41-230` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.30v_wd30_p0` | `gf180-pll-sim-ss_-40c_3.30v_wd30_p0-247a392d` | `ip-172-31-30-108` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.30v_wd70_p0` | `gf180-pll-sim-ss_-40c_3.30v_wd70_p0-27d2178a` | `ip-172-31-91-136` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.30v_wedge_p0` | `gf180-pll-sim-ss_-40c_3.30v_wedge_p0-5ac18fe5` | `ip-172-31-15-155` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.30v_wideal_p0` | `gf180-pll-sim-ss_-40c_3.30v_wideal_p0-6cb72557` | `ip-172-31-12-30` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.30v_wlevel_p0` | `gf180-pll-sim-ss_-40c_3.30v_wlevel_p0-42d009a1` | `ip-172-31-6-106` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.30v_wworst_p0` | `gf180-pll-sim-ss_-40c_3.30v_wworst_p0-00fadda0` | `ip-172-31-44-142` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.63v_wd30_p0` | `gf180-pll-sim-ss_-40c_3.63v_wd30_p0-069ae837` | `ip-172-31-26-128` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.63v_wd70_p0` | `gf180-pll-sim-ss_-40c_3.63v_wd70_p0-b1ebee07` | `ip-172-31-45-117` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.63v_wedge_p0` | `gf180-pll-sim-ss_-40c_3.63v_wedge_p0-6ff882cd` | `ip-172-31-16-22` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.63v_wideal_p0` | `gf180-pll-sim-ss_-40c_3.63v_wideal_p0-3741eb92` | `ip-172-31-82-211` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.63v_wlevel_p0` | `gf180-pll-sim-ss_-40c_3.63v_wlevel_p0-1bfbbfdc` | `ip-172-31-45-159` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_-40c_3.63v_wworst_p0` | `gf180-pll-sim-ss_-40c_3.63v_wworst_p0-66b570a4` | `ip-172-31-15-37` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wd30_p0` | `gf180-pll-sim-ss_125c_2.97v_wd30_p0-afb6d28f` | `ip-172-31-76-179` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wd70_p0` | `gf180-pll-sim-ss_125c_2.97v_wd70_p0-ff8f68a8` | `ip-172-31-79-142` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wedge_p0` | `gf180-pll-sim-ss_125c_2.97v_wedge_p0-d5c318fb` | `ip-172-31-69-112` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wedge_pm200` | `gf180-pll-sim-ss_125c_2.97v_wedge_pm200-3ff983c9` | `ip-172-31-4-108` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wedge_pp200` | `gf180-pll-sim-ss_125c_2.97v_wedge_pp200-8ce8f9db` | `ip-172-31-67-234` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wideal_p0` | `gf180-pll-sim-ss_125c_2.97v_wideal_p0-fbc4a389` | `ip-172-31-66-31` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wideal_pm200` | `gf180-pll-sim-ss_125c_2.97v_wideal_pm200-b9fed8a4` | `ip-172-31-70-225` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wideal_pp200` | `gf180-pll-sim-ss_125c_2.97v_wideal_pp200-fc802500` | `ip-172-31-34-185` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wlevel_p0` | `gf180-pll-sim-ss_125c_2.97v_wlevel_p0-c4045273` | `ip-172-31-76-83` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wworst_p0` | `gf180-pll-sim-ss_125c_2.97v_wworst_p0-f6aa1cff` | `ip-172-31-68-102` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wworst_pm200` | `gf180-pll-sim-ss_125c_2.97v_wworst_pm200-eb5c737a` | `ip-172-31-68-120` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_2.97v_wworst_pp200` | `gf180-pll-sim-ss_125c_2.97v_wworst_pp200-7b4214ed` | `ip-172-31-66-158` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.30v_wd30_p0` | `gf180-pll-sim-ss_125c_3.30v_wd30_p0-6e4c856d` | `ip-172-31-65-199` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.30v_wd70_p0` | `gf180-pll-sim-ss_125c_3.30v_wd70_p0-350e7b93` | `ip-172-31-69-187` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.30v_wedge_p0` | `gf180-pll-sim-ss_125c_3.30v_wedge_p0-41d00ae3` | `ip-172-31-78-2` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.30v_wideal_p0` | `gf180-pll-sim-ss_125c_3.30v_wideal_p0-b232d67b` | `ip-172-31-67-188` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.30v_wlevel_p0` | `gf180-pll-sim-ss_125c_3.30v_wlevel_p0-5f69ff1c` | `ip-172-31-72-57` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.30v_wworst_p0` | `gf180-pll-sim-ss_125c_3.30v_wworst_p0-42c82151` | `ip-172-31-65-133` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.63v_wd30_p0` | `gf180-pll-sim-ss_125c_3.63v_wd30_p0-8703c8ba` | `ip-172-31-79-63` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.63v_wd70_p0` | `gf180-pll-sim-ss_125c_3.63v_wd70_p0-d8fccaac` | `ip-172-31-64-220` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.63v_wedge_p0` | `gf180-pll-sim-ss_125c_3.63v_wedge_p0-63fc4c9d` | `ip-172-31-76-2` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.63v_wideal_p0` | `gf180-pll-sim-ss_125c_3.63v_wideal_p0-e0fa3540` | `ip-172-31-72-85` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.63v_wlevel_p0` | `gf180-pll-sim-ss_125c_3.63v_wlevel_p0-ab96097c` | `ip-172-31-78-44` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_125c_3.63v_wworst_p0` | `gf180-pll-sim-ss_125c_3.63v_wworst_p0-e67da66f` | `ip-172-31-69-248` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_2.97v_wd30_p0` | `gf180-pll-sim-ss_27c_2.97v_wd30_p0-679a3306` | `ip-172-31-92-224` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_2.97v_wd70_p0` | `gf180-pll-sim-ss_27c_2.97v_wd70_p0-edf161bf` | `ip-172-31-76-155` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_2.97v_wedge_p0` | `gf180-pll-sim-ss_27c_2.97v_wedge_p0-3b1f8fb8` | `ip-172-31-27-71` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_2.97v_wideal_p0` | `gf180-pll-sim-ss_27c_2.97v_wideal_p0-ce6b6c9e` | `ip-172-31-30-102` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_2.97v_wlevel_p0` | `gf180-pll-sim-ss_27c_2.97v_wlevel_p0-fa4918b1` | `ip-172-31-82-169` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_2.97v_wworst_p0` | `gf180-pll-sim-ss_27c_2.97v_wworst_p0-9201553e` | `ip-172-31-23-5` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.30v_wd30_p0` | `gf180-pll-sim-ss_27c_3.30v_wd30_p0-9cc715a9` | `ip-172-31-69-149` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.30v_wd70_p0` | `gf180-pll-sim-ss_27c_3.30v_wd70_p0-71fe8b15` | `ip-172-31-67-199` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.30v_wedge_p0` | `gf180-pll-sim-ss_27c_3.30v_wedge_p0-2d3fbd6e` | `ip-172-31-7-186` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.30v_wideal_p0` | `gf180-pll-sim-ss_27c_3.30v_wideal_p0-3d27cd5b` | `ip-172-31-8-171` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.30v_wlevel_p0` | `gf180-pll-sim-ss_27c_3.30v_wlevel_p0-c91b886a` | `ip-172-31-25-18` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.30v_wworst_p0` | `gf180-pll-sim-ss_27c_3.30v_wworst_p0-eeae8fee` | `ip-172-31-78-228` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.63v_wd30_p0` | `gf180-pll-sim-ss_27c_3.63v_wd30_p0-01705ab3` | `ip-172-31-77-253` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.63v_wd70_p0` | `gf180-pll-sim-ss_27c_3.63v_wd70_p0-83e62915` | `ip-172-31-65-62` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.63v_wedge_p0` | `gf180-pll-sim-ss_27c_3.63v_wedge_p0-1d4197d4` | `ip-172-31-41-118` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.63v_wideal_p0` | `gf180-pll-sim-ss_27c_3.63v_wideal_p0-777063be` | `ip-172-31-71-196` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.63v_wlevel_p0` | `gf180-pll-sim-ss_27c_3.63v_wlevel_p0-3a1c5548` | `ip-172-31-73-63` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `ss_27c_3.63v_wworst_p0` | `gf180-pll-sim-ss_27c_3.63v_wworst_p0-aa2633bd` | `ip-172-31-76-69` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_2.97v_wd30_p0` | `gf180-pll-sim-typical_-40c_2.97v_wd30_p0-5eab2935` | `ip-172-31-78-129` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_2.97v_wd70_p0` | `gf180-pll-sim-typical_-40c_2.97v_wd70_p0-03ddfe98` | `ip-172-31-77-186` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_2.97v_wedge_p0` | `gf180-pll-sim-typical_-40c_2.97v_wedge_p0-50071abf` | `ip-172-31-68-27` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_2.97v_wideal_p0` | `gf180-pll-sim-typical_-40c_2.97v_wideal_p0-f0c066c0` | `ip-172-31-36-32` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_2.97v_wlevel_p0` | `gf180-pll-sim-typical_-40c_2.97v_wlevel_p0-ee02e5a3` | `ip-172-31-10-27` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_2.97v_wworst_p0` | `gf180-pll-sim-typical_-40c_2.97v_wworst_p0-dd49e811` | `ip-172-31-67-62` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.30v_wd30_p0` | `gf180-pll-sim-typical_-40c_3.30v_wd30_p0-40758212` | `ip-172-31-72-240` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.30v_wd70_p0` | `gf180-pll-sim-typical_-40c_3.30v_wd70_p0-754e80b3` | `ip-172-31-45-112` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.30v_wedge_p0` | `gf180-pll-sim-typical_-40c_3.30v_wedge_p0-e59d9f7d` | `ip-172-31-71-252` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.30v_wideal_p0` | `gf180-pll-sim-typical_-40c_3.30v_wideal_p0-73f1b757` | `ip-172-31-1-170` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.30v_wlevel_p0` | `gf180-pll-sim-typical_-40c_3.30v_wlevel_p0-32d17f1b` | `ip-172-31-40-231` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.30v_wworst_p0` | `gf180-pll-sim-typical_-40c_3.30v_wworst_p0-fd311dec` | `ip-172-31-35-203` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.63v_wd30_p0` | `gf180-pll-sim-typical_-40c_3.63v_wd30_p0-83539bcd` | `ip-172-31-34-33` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.63v_wd70_p0` | `gf180-pll-sim-typical_-40c_3.63v_wd70_p0-dbb8b561` | `ip-172-31-41-195` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.63v_wedge_p0` | `gf180-pll-sim-typical_-40c_3.63v_wedge_p0-ae4b59eb` | `ip-172-31-47-217` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.63v_wideal_p0` | `gf180-pll-sim-typical_-40c_3.63v_wideal_p0-84c931eb` | `ip-172-31-45-240` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.63v_wlevel_p0` | `gf180-pll-sim-typical_-40c_3.63v_wlevel_p0-25809e15` | `ip-172-31-46-42` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_-40c_3.63v_wworst_p0` | `gf180-pll-sim-typical_-40c_3.63v_wworst_p0-50e8382d` | `ip-172-31-36-215` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_2.97v_wd30_p0` | `gf180-pll-sim-typical_125c_2.97v_wd30_p0-7a921bf9` | `ip-172-31-36-20` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_2.97v_wd70_p0` | `gf180-pll-sim-typical_125c_2.97v_wd70_p0-66af112f` | `ip-172-31-40-149` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_2.97v_wedge_p0` | `gf180-pll-sim-typical_125c_2.97v_wedge_p0-7eb01347` | `ip-172-31-44-148` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_2.97v_wideal_p0` | `gf180-pll-sim-typical_125c_2.97v_wideal_p0-eff78a8f` | `ip-172-31-40-22` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_2.97v_wlevel_p0` | `gf180-pll-sim-typical_125c_2.97v_wlevel_p0-2f3a0cac` | `ip-172-31-38-115` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_2.97v_wworst_p0` | `gf180-pll-sim-typical_125c_2.97v_wworst_p0-d5ba48f4` | `ip-172-31-43-110` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.30v_wd30_p0` | `gf180-pll-sim-typical_125c_3.30v_wd30_p0-70f90573` | `ip-172-31-46-5` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.30v_wd70_p0` | `gf180-pll-sim-typical_125c_3.30v_wd70_p0-13697c34` | `ip-172-31-38-142` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.30v_wedge_p0` | `gf180-pll-sim-typical_125c_3.30v_wedge_p0-f57bd758` | `ip-172-31-32-245` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.30v_wideal_p0` | `gf180-pll-sim-typical_125c_3.30v_wideal_p0-eb62cdc9` | `ip-172-31-38-141` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.30v_wlevel_p0` | `gf180-pll-sim-typical_125c_3.30v_wlevel_p0-024a5658` | `ip-172-31-34-134` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.30v_wworst_p0` | `gf180-pll-sim-typical_125c_3.30v_wworst_p0-c2cb3406` | `ip-172-31-38-201` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.63v_wd30_p0` | `gf180-pll-sim-typical_125c_3.63v_wd30_p0-41ba40a5` | `ip-172-31-33-17` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.63v_wd70_p0` | `gf180-pll-sim-typical_125c_3.63v_wd70_p0-7b2e8a0a` | `ip-172-31-88-240` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.63v_wedge_p0` | `gf180-pll-sim-typical_125c_3.63v_wedge_p0-1852cc0f` | `ip-172-31-26-50` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.63v_wideal_p0` | `gf180-pll-sim-typical_125c_3.63v_wideal_p0-fdc98a83` | `ip-172-31-26-6` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.63v_wlevel_p0` | `gf180-pll-sim-typical_125c_3.63v_wlevel_p0-fe5b7706` | `ip-172-31-88-190` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_125c_3.63v_wworst_p0` | `gf180-pll-sim-typical_125c_3.63v_wworst_p0-64d0b7c5` | `ip-172-31-9-115` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_2.97v_wd30_p0` | `gf180-pll-sim-typical_27c_2.97v_wd30_p0-1003071c` | `ip-172-31-33-209` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_2.97v_wd70_p0` | `gf180-pll-sim-typical_27c_2.97v_wd70_p0-ee2e7010` | `ip-172-31-37-222` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_2.97v_wedge_p0` | `gf180-pll-sim-typical_27c_2.97v_wedge_p0-4444b810` | `ip-172-31-37-196` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_2.97v_wideal_p0` | `gf180-pll-sim-typical_27c_2.97v_wideal_p0-aeebccb5` | `ip-172-31-36-115` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_2.97v_wlevel_p0` | `gf180-pll-sim-typical_27c_2.97v_wlevel_p0-c5beeba2` | `ip-172-31-77-79` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_2.97v_wworst_p0` | `gf180-pll-sim-typical_27c_2.97v_wworst_p0-320debf0` | `ip-172-31-45-125` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wd30_p0` | `gf180-pll-sim-typical_27c_3.30v_wd30_p0-45d90454` | `ip-172-31-37-175` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wd70_p0` | `gf180-pll-sim-typical_27c_3.30v_wd70_p0-79fcad2a` | `ip-172-31-92-234` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wedge_p0` | `gf180-pll-sim-typical_27c_3.30v_wedge_p0-d69ccc70` | `ip-172-31-45-1` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wedge_pm200` | `gf180-pll-sim-typical_27c_3.30v_wedge_pm200-a5ffd17a` | `ip-172-31-74-236` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wedge_pp200` | `gf180-pll-sim-typical_27c_3.30v_wedge_pp200-e314c77a` | `ip-172-31-77-105` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wideal_p0` | `gf180-pll-sim-typical_27c_3.30v_wideal_p0-ddbee4fc` | `ip-172-31-47-137` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wideal_pm200` | `gf180-pll-sim-typical_27c_3.30v_wideal_pm200-1f0a2d24` | `ip-172-31-14-24` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wideal_pp200` | `gf180-pll-sim-typical_27c_3.30v_wideal_pp200-8f40df1f` | `ip-172-31-6-125` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wlevel_p0` | `gf180-pll-sim-typical_27c_3.30v_wlevel_p0-0f37a665` | `ip-172-31-45-3` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wworst_p0` | `gf180-pll-sim-typical_27c_3.30v_wworst_p0-bd885254` | `ip-172-31-94-147` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wworst_pm200` | `gf180-pll-sim-typical_27c_3.30v_wworst_pm200-fd030b94` | `ip-172-31-77-66` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.30v_wworst_pp200` | `gf180-pll-sim-typical_27c_3.30v_wworst_pp200-d66904e3` | `ip-172-31-29-196` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.63v_wd30_p0` | `gf180-pll-sim-typical_27c_3.63v_wd30_p0-19426fff` | `ip-172-31-41-109` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.63v_wd70_p0` | `gf180-pll-sim-typical_27c_3.63v_wd70_p0-eefc086e` | `ip-172-31-39-88` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.63v_wedge_p0` | `gf180-pll-sim-typical_27c_3.63v_wedge_p0-a3966a3c` | `ip-172-31-33-10` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.63v_wideal_p0` | `gf180-pll-sim-typical_27c_3.63v_wideal_p0-15fc1480` | `ip-172-31-70-171` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.63v_wlevel_p0` | `gf180-pll-sim-typical_27c_3.63v_wlevel_p0-cd5a8eb7` | `ip-172-31-33-173` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
| `typical_27c_3.63v_wworst_p0` | `gf180-pll-sim-typical_27c_3.63v_wworst_p0-8f62fc71` | `ip-172-31-43-250` | 0 | 0 | ngspice-47 | SPARSE 1.3 |
