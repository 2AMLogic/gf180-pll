# Work Log Archive — 2026-10

Sections moved byte-for-byte from [WORK_LOG.md](../WORK_LOG.md) by `loom-daemon work-docs archive`.

### 2026-10-30

- **PR #850**: docs(layout): curated-deck DRC evidence for VDD_VCO strap; LVS reference unreadable by klt

### 2026-10-29

- **PR #831**: feat(sim): store new run output in the artifact store, commit manifests only
- **Issue #830** (closed): Adopt the common artifact store for sim evidence (manifests in git, bytes via klt artifact)
- **PR #846**: fix(sim): render record environment block via klt env-provenance, drop PDK path
- **Issue #844** (closed): Evidence record writer emits a host-absolute PDK path: adopt klt env_provenance render_text_lines (blocks #739)

### 2026-10-27

- **PR #840**: ci(signoff): pin klayout-tools 0.8.0 and regenerate ERC and tier reports
- **Issue #839** (closed): Bump klayout-tools pin 0.6.0 → 0.8.0
- **PR #837**: layout(vco): join vtoi_core's second VDD_VCO tap band to the supply on metal

### 2026-10-23

- **PR #791**: feat(sim): pin open_pdks and refuse PDK trees at another revision
- **Issue #789** (closed): Re-pin PDK to open_pdks f6eeac7 via ciel: code, CI, docs, hash-checked search

### 2026-10-22

- **PR #822**: refactor: drop prose-grading scope/deferral rules from layout status-claims checker
- **PR #819**: refactor(sim): share the period-jitter run-deck wrapper in legacy_provenance
- **Issue #817** (closed): Consolidate four period-jitter run_deck() wrappers and duplicated FATAL patterns

### 2026-10-21

- **PR #813**: ci: pin setup-python to 3.13 so klayout installs from a wheel
- **PR #809**: Bump Repo Skills 0.24.3 -> 0.24.7
- **Issue #810** (closed): CI: headless checks job fails building klayout on Python 3.15 (python-version 3.x)

### 2026-10-17

- **PR #802**: refactor(sim): derive period-jitter MOS bundles from harness, share full_grid
- **Issue #801** (closed): Remove duplicated MOS_BUNDLES/full_grid and dead SUPPLY_ALIAS in period-jitter generators

### 2026-10-16

- **PR #795**: Bump Repo Skills 0.24.1 -> 0.24.3
- **PR #794**: docs(layout): bound pll_top area recovery levers; none reaches 0.30 mm2
- **Issue #792** (closed): Bounded feasibility study: recover pll_top area toward the 0.30 mm^2 row (divider aspect ratio, planning spacings)

### 2026-10-15

- **PR #793**: docs(spec): hold the Area row at 0.30 mm² and record the assembled pll_top as unmet (DR-041)
- **PR #787**: docs: state closed measurement issues as unowned, not open owners
- **PR #784**: feat(sim): stage one shared simulator init file on local and batch backends
- **Issue #786** (closed): CI red on main: docs cite issues #399/#437/#540 as open after they were closed
- **Issue #758** (closed): Area row: assembled pll_top measures 0.4078 mm^2 against the 0.30 mm^2 row (x2.217 overhead) -- needs a decision record
- **PR #783**: Bump Repo Skills 0.19.5 -> 0.24.1
- **Issue #540** (closed): sim: run the two closed-loop cells DR-025 names against the ratified <= 1 ns Lock criterion
- **Issue #437** (closed): sim/supply-sensitivity: full 45-point grid at the trimmed lock-detector window
- **Issue #439** (closed): sim/lock-time: re-take the full 270-run PVT grid against the DR-014-trimmed lock detector
- **Issue #399** (closed): Settled static phase at the 15 over-bound corners the 12 µs grid sampled on a decaying tail (DR-012 Decision 6)

### 2026-10-14

- **Issue #292** (closed): Layout: draw real per-block transistor-level layout for VCO, PFD/CP, divider-chain, lock-detector (#17's floorplan is planning-only)

### 2026-10-11

- **Issue #774** (closed): Dedupe claim-checker Python helpers copied across check scripts
- **Issue #776** (closed): Consolidate duplicated h_wire, snap_um, via1_stack, tap_strip helpers into _canvas.py
- **PR #775**: refactor: dedupe claim-checker Python helpers into lib/checklib
- **PR #777**: refactor: consolidate h_wire, snap_um, via1_stack and tap_strip into _canvas.py

### 2026-10-10

- **PR #770**: layout(pll_top): klt erc supply-island run on the assembled top level (Part of #127)

### 2026-10-09

- **PR #764**: layout(vco): draw the 22 pF decap as real cap_nmos_03v3 devices (#759)
- **Issue #759** (closed): VCO block: draw the 22 pF decap pair as device geometry instead of layer-(0,0) markers
- **PR #763**: docs: describe top-level assembly as delivered by #297 (fixes closed-owner CI failure)
- **Issue #762** (closed): Build/runtime failure on main: proposal tracks closed issue #297
- **PR #760**: layout: assemble pll_top from the five real block layouts, with DRC and connectivity evidence
- **Issue #297** (closed): Layout: assemble pll_top GDS from real per-block layouts, run full DRC, re-check #149/#18
- **PR #754**: layout: physical loop-filter generator (MOS caps, MIM cap, poly resistors, ties) (#748)
- **PR #756**: docs: reconcile active-solver claim; reproduce wnflag DC split on ngspice-42 (Part of #533)
- **PR #752**: docs: set wnflag=1 in the deck's .control block does not reproduce the local result (#533)
- **Issue #748** (closed): Layout: physical loop-filter generator (MOS caps, MIM cap, poly resistors, ties)

### 2026-10-08

- **PR #750**: docs: Addendum 5, wnflag alone reproduces the local full-transient result (#533)
- **PR #747**: docs: pilot spur gap tracks the host init file in the full transient (Part of #533)
- **PR #745**: docs: Linux x86 pin run of the DC-only deck; wnflag=1 isolates the latch-state split (#533)
- **PR #743**: docs: claim-checker inventory for #699 (no checker safely consolidable)
- **PR #742**: sim: pinned ngspice-46 DC-only check for the batch-vs-local state split (Part of #533)
- **PR #738**: sim/harness: reject misspelled and invalid manifest acceptance checks
- **PR #737**: sim/harness: bound batch transport commands and contain stage timeouts
- **PR #736**: sim/harness: reject overflowing and malformed scalar measurement tokens
- **PR #733**: fix(sim/harness): contain retained-waveform copy errors within the affected point
- **Issue #699** (closed): Consolidate or retire the 14 prose-claim checker scripts (12.8k lines grading a 2.2k-line doc)
- **Issue #735** (closed): sim/harness: reject misspelled and invalid manifest acceptance checks
- **Issue #727** (closed): sim/harness: bound batch transport subprocesses and contain stage timeouts
- **Issue #728** (closed): sim/harness: reject overflowing and malformed scalar measurement tokens
- **Issue #712** (closed): sim/period-jitter: route the random-bound and in-band-bound grids through the harness execution backends instead of grid.sh + direct ngspice
- **Issue #724** (closed): sim/harness: contain retained-waveform copy errors within the affected PVT point
- **Issue #713** (closed): Auditor Capability Request: Python interpreter for local validation
- **PR #730**: Record batch image ngspice-46 sign-off and wedge probe 6/6 (DR-039)
- **PR #732**: sim/period-jitter: route runner deck execution and provenance through the harness (#712 step 1)
- **PR #729**: docs(sim): active-solver check and controlled DC comparison for the #533 batch mismatch
- **PR #723**: sim: capture batch executor environment; diagnose batch-vs-local divergence (#533)
- **PR #721**: sim/harness: atomically reserve record ids before execution
- **PR #719**: ci: run sim/lib simenv bash regression tests in the checks job
- **PR #717**: sim: retain simulator diagnostics in timeout evidence logs
- **PR #716**: sim: fail batch points when output collection fails, retaining partial outputs
- **PR #711**: Consolidate duplicated devgen helpers into _canvas.py (#707)
- **PR #710**: README: cut Status to a scannable table; move campaign narrative under sim/ and layout/ (#703)
- **Issue #720** (closed): sim/harness: atomically reserve record IDs before execution to protect append-only evidence
- **Issue #718** (closed): CI: run the sim/lib simenv bash regression tests (never wired in)
- **Issue #715** (closed): sim: retain simulator diagnostics in timeout evidence logs
- **Issue #714** (closed): sim: fail batch points when evidence collection fails, retaining partial outputs
- **Issue #707** (closed): Consolidate duplicated devgen helpers (_connect_pads, well_tap, Device) into _canvas.py
- **Issue #703** (closed): README: cut the 1,200-word Status wall to a scannable summary; move campaign narrative under sim/

### 2026-10-07

- **PR #708**: Add CONTRIBUTING/SECURITY, fix issue templates and package metadata
- **Issue #704** (closed): Add an outsider on-ramp: CONTRIBUTING, SECURITY, correct issue-template contact link, repo metadata
- **PR #706**: harness: fail a point when the execution layer reports a terminal failure
- **PR #705**: Normalise host paths in layout evidence + CI guard (#701)
- **Issue #702** (closed): sim: preserve failed and interrupted backend outcomes when measurements are complete
- **Issue #701** (closed): CI guard + capture-time normalization: layout evidence bundles still embed host-absolute paths (58/270 files)
- **Issue #696** (closed): Remove four duplicate pdk_models() helpers: harness Pdk.ngspice_dir already provides this
- **PR #694**: refactor(sim): resolve PDK models via find_pdk() in period-jitter runners
- **Issue #692** (closed): Replace four copies of pdk_models() in period-jitter run.py with harness find_pdk()

### 2026-10-03

- **PR #691**: Consolidate Metal2 track packing and nwell_over into _canvas.py
- **PR #689**: docs: state #525 as closed in challenge-5 supply-sensitivity row
- **PR #688**: sim/harness: name the executing ngspice in --no-write summaries; #503 pilot mismatch confirmed executor-side (0/45 recorded)
- **Issue #690** (closed): Consolidate duplicated Metal2 track-packing and nwell_over helpers into _canvas.py
- **Issue #687** (closed): docs: challenge-5-proposal.md:1508 hands work to closed #542 -- check-issue-reference-state.sh fails on main

### 2026-10-02

- **PR #686**: spec: Budget 2 governs the full rail range, re-derived as 1.2 V (DR-037)
- **PR #685**: spec: derate Output band to the static-code ceiling, DR-038 proposed (#534)
- **PR #684**: spec: band-selection rule is evaluated over the measured 0.9-2.7 V window (DR-036)
- **PR #683**: spec: re-stamp decision records ratified through #1; document Status convention (#446)
- **PR #682**: Consolidate duplicate mosfet()/MosfetPorts into _canvas.py
- **PR #681**: sim: the REF input contract's grid is blocked by the job image's ngspice-42, not by compute — batch ceiling-abort fixed, cross-version divergence measured (DR-035, issue #499)
- **Issue #542** (closed): spec/pll.md band-selection rule does not name the control window "reaches f" is evaluated over, and the two candidate windows select different bands
- **Issue #534** (closed): spec/pll.md Output band: at 200 MHz no single STATIC band code covers the ratified temp/supply box at four of the five MOS bundles
- **Issue #525** (closed): Budget 2 prices a ±0.33 V rail excursion but row 12 specifies the 0.66 V full range — 9 of 15 measured cells exceed 0.6 V under the row's own reading
- **Issue #446** (closed): spec: decision-record Status fields still read "proposed" after #1 ratified spec/pll.md
- **Issue #444** (closed): Consolidate pfd_cp/devgen.py and divider_chain/devgen.py's duplicate mosfet()/MosfetPorts into _canvas.py

### 2026-10-01

- **Issue #640** (closed): loom-daemon: issue #127 re-dispatched 4-5x in ~10 minutes despite unchanged repo state and noop-cooldown
- **Issue #442** (closed): Layout: the drawn blocks are ~2.0x over the 0.15 mm2 area target -- close it or amend the target
- **Issue #407** (closed): Lower-spread lock-detector delay reference: meet DR-013's 1.65x observable-window spread target
- **Issue #294** (closed): Layout: real transistor-level layout for the PFD + charge-pump block (incl. dump buffer)

