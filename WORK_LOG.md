# Work Log

Chronological record of merged pull requests and closed issues. Maintained by the Loom Guide role.

## Archives

- [2026-10](work_log/WORK_LOG_2026-10.md)
- [2026-09](work_log/WORK_LOG_2026-09.md)

## Entries

### 2026-12-07

- **PR #1189**: refactor(sim): replace the tightband1 reduction copies with a loader
- **PR #1188**: chore: retire the stale CI-mirror scripts from package.json
- **PR #1187**: chore: un-ignore layout evidence logs with one family rule
- **PR #970**: tests: derive the mandated 45-point PVT matrix from harness.corners
- **PR #1185**: fix(output-range): stop the divergence probe reading the live pin at import
- **PR #1181**: test(output-range): probe one row's baseline divergence
- **Issue #1179** (closed): Replace the two byte-identical reduction copies in vco-tuning-range/testbench-tightband1 with a loader (revisits the #1075 ruling)
- **Issue #1177** (closed): Remove the stale CI mirror scripts from package.json: check:ci runs 1 of the checks job's 29 check commands
- **Issue #1182** (closed): Replace the 21 per-directory layout/evidence log negations in .gitignore with one rule: the list already missed loop-filter-layout's 8 logs
- **Issue #947** (closed): sim/tests: the mandated 45-point PVT matrix has four definitions, two of them hand-copied beside a comment naming the authority
- **Issue #1176** (closed): Investigate the non-nominal divergence in record 20261111-184929-73837b9 (simulator build / PDK pin deltas)
- **Issue #1184** (closed): sim: keep output-range divergence evidence readable after an open_pdks re-pin

### 2026-12-06

- **Issue #878** (closed): sim: migrate output-range shell campaign to a harness manifest (after loop-dynamics pilot #741)

### 2026-12-05

- **PR #1175**: Bump Repo Skills 0.27.4 -> 0.27.8
- **PR #1172**: fix(layout): grade off-grid log citations inside a following details block
- **Issue #1171** (closed): Layout evidence checker credits a default DRC run cited inside a Markdown details block

### 2026-12-04

- **PR #1174**: docs: point loop-filter reruns to the shared batch harness
- **PR #1170**: sim: record option-B C2 passive and loop-dynamics comparisons
- **PR #1169**: Bump Repo Skills 0.27.3 -> 0.27.4
- **PR #1168**: fix(sim): omit the C2 MIM model identifier from loop-dynamics reports
- **PR #1167**: fix(layout): verify off-grid and KLayout pin claims from direct DRC runs
- **PR #1165**: test(sim): run batch init checks on uploaded inputs
- **PR #1163**: sim: measure the option-B MIM C2 against option A (DR-042 Decision 3.1) and point loop-dynamics at the option-B export
- **PR #1067**: spec: hold the −55 dBc reference-spur bound and record the provisional 200 MHz FAIL (DR-044)
- **Issue #1173** (closed): Remove the superseded loop-filter rerun instruction from the design guide
- **Issue #1166** (closed): Correct the C2 model name in the standalone loop-dynamics report
- **Issue #1164** (closed): sim/tests: reuse staged batch inputs in the simulator-init shell tests
- **Issue #1156** (closed): layout/lib: the off-grid and KLayout-pin rules cannot read the pinned deck's DRC logs
- **Issue #1061** (closed): Reference spur at the 200 MHz binding point: re-run under open_pdks f6eeac7 leaves the nominal corner 1.55 dB over the -55 dBc bound

### 2026-12-03

- **PR #1162**: fix(layout): count only Git-tracked GDS in the reproducibility registry check
- **PR #1160**: fix(sim): compare staged .spiceinit bytes so disk matches checksum
- **PR #1158**: fix(ci): skip every CI job on label events other than ci:full
- **PR #1157**: fix(layout): loop-filter LVS reference names the extractor's MIM class
- **Issue #1161** (closed): Layout reproducibility test counts ignored scratch GDS files as committed evidence
- **Issue #1159** (closed): sim: compare staged .spiceinit bytes directly so the recorded checksum matches disk
- **Issue #1155** (closed): CI re-runs on every label change, so each Judge claim restarts CI and the PR is never judged

### 2026-12-02

- **PR #1154**: refactor(layout): single-source the gf180mcuD GDS layer table into _layers.py
- **PR #1153**: refactor(sim): share row unpacking and section 5 lookup across grading tables
- **PR #1151**: refactor: delegate vco supply scripts to derive_supply.py
- **PR #1148**: fix(sim): close the CSV handle in the vco-tuning-range row reader
- **PR #1146**: refactor(sim): delegate analyze_stages.py reduction to derive_stages.py
- **PR #1144**: refactor(layout): bind the 13 hand-copied via-size literals to _drc.VIA_SIZE_UM
- **PR #1143**: fix(sim): make VCO check 4a select the lowest band that reaches the target
- **PR #1142**: refactor(layout): consolidate horizontal-flow mosfet() into _canvas
- **PR #1137**: refactor(layout): share vertical MOSFET drawing with the VCO
- **PR #1135**: fix: archive steady-state supply logs using each row’s timing
- **PR #1133**: refactor(layout): share CLI reporting and connectivity checks for PFD/CP generators
- **PR #1132**: refactor(sim): share the VCO tuning grid reduction with the CSV analyzer
- **PR #1129**: Bump Repo Skills 0.26.1 -> 0.27.3
- **Issue #1152** (closed): Retire the unused record ID preview helper in the simulation harness
- **Issue #1150** (closed): Share section 5.1 row unpacking and presence validation across the three provenance grading loops
- **Issue #1149** (closed): Consolidate the 11 hand-copied gf180mcuD GDS layer tables in layout/pll_top/* into _layers.py
- **Issue #1147** (closed): Reuse derive_supply.py in sim/vco-tuning-range/testbench/analyze_supply.py and jitter_extract.py
- **Issue #1145** (closed): read_csv_rows in _numeric.py leaks an unclosed file handle
- **Issue #1141** (closed): Reuse derive_stages.py in sim/vco-tuning-range/testbench/analyze_stages.py
- **Issue #1140** (closed): Collapse the 13 hand-copied V1.1/V2.1 via-size literals in layout/pll_top/* into _drc.py
- **Issue #1139** (closed): Simplify VCO check 4a to select the first band that reaches the target
- **Issue #1138** (closed): Consolidate lock_detector/primitives.py and pfd_cp/rowgen.py's duplicate horizontal-flow mosfet() into _canvas.py
- **Issue #1136** (closed): Consolidate vco/primitives.py's duplicate mosfet()/MosfetPorts into _canvas.py
- **Issue #1134** (closed): Share the steady-state work tag so supply-sensitivity archives the matching log
- **Issue #1131** (closed): layout/pll_top/pfd_cp: five main() CLIs repeat the same --outdir/--no-netcheck/netcheck.check_gds() harness
- **Issue #1130** (closed): Reuse derive.reduce_grid() in sim/vco-tuning-range/testbench/analyze.py

### 2026-12-01

- **PR #1128**: refactor(sim): share the phase-to-point reduction between replay_point and run_point
- **PR #1126**: chore: drop dangling worktree:return script from package.json
- **PR #1124**: refactor(sim): move the fixed-band check_config.sh body into pll_top_dut.sh
- **Issue #1127** (closed): Share phase provenance and PointResult reduction between replay_point and run_point in sim/harness/runner.py
- **Issue #1125** (closed): Remove dangling worktree:return script from package.json
- **Issue #1123** (closed): Consolidate fixed-band check_config.sh scripts into sim/lib/pll_top_dut.sh

### 2026-11-29

- **PR #1122**: test: run the 45-point 200 MHz period-jitter campaign on batch (45/45 inside 1.0 % RMS)
- **PR #1121**: chore: resync installed Loom surfaces
- **Issue #503** (closed): sim/period-jitter-band-top: run the 45-point campaign on the batch backend (operator-authorized spend)

### 2026-11-26

- **Issue #479** (closed): README: embed the fleet burndown chart (one line)

### 2026-11-24

- **PR #1120**: test(sim): scope each re-pin regeneration check to its own document section
- **PR #1119**: refactor(sim): share the range/precision/scale grading preamble across the three provenance rules
- **PR #1118**: sim: port the lock-time campaign to a batch manifest
- **PR #1116**: spec tests: make the corner_id decoy summary's figures disagree at written precision
- **PR #1114**: docs: record measured supply_not_continuous for pll_top/pfd_cp item-11 ERC
- **PR #1100**: fix: anchor rule 7's record lookup to the spur_dbc column, not table order
- **PR #1097**: test(sim): re-qualify the frozen period-jitter 45-point grid on open_pdks f6eeac7
- **PR #1095**: layout(erc): grade every drawn Nwell tie on pfd_cp and pll_top with the 0.9.2 box selectors
- **Issue #1117** (closed): Share quoted-number validation across the three provenance grading loops
- **Issue #1115** (closed): spec tests: no test pins rule 7's corner-id/corner_id discriminator, so the derived-summary guard could be loosened unnoticed
- **Issue #1113** (closed): signoff/README.md:522 hands the supply-spec marker gap to #1085, which has closed — main is red on check-issue-reference-state.sh
- **Issue #1107** (closed): Share the re-pin table check and verify each command’s own output
- **Issue #1099** (closed): check-spur-derivation-arithmetic.sh rule 7 finds spur_dbc by table order, not by column name
- **Issue #1085** (closed): ERC: grade every drawn Nwell tie on pll_top and pfd_cp with the pinned klt selectors

### 2026-11-23

- **PR #1112**: docs(signoff): mark klayout-tools#6974/#7019 closed upstream, scoped to pinned 0.9.2
- **PR #1110**: docs: record retained FAIL disposition in closed-loop re-pin ledger
- **PR #1109**: signoff: correct four stale README verdict claims against the committed tier report
- **PR #1105**: test: assert testbench-tightband1 derive/_numeric copies stay byte-identical
- **PR #1104**: sim: migrate remaining divider-ratio-chain slices to klt sim; clear item 5 timing-margin gap
- **PR #1103**: layout: update stale ImportError-shim comments in pll_top after #567
- **PR #1102**: docs: mark issue #533 closed in challenge-5-proposal reference-spur row
- **PR #1098**: test: run the 45-point 200 MHz reference-spur campaign on batch (34/45 pass, 11 miss -55 dBc)
- **PR #1096**: Strike the stale all-22-rows no_evidence opener in the signoff overview
- **PR #1093**: signoff: derive klt yield evidence for T1 item 6 from the committed MC campaigns
- **PR #1091**: sim: cite the first klt sim envelope for T1 item 5 (divider-ratio-chain f200n33, 45 corners)
- **PR #1088**: layout(erc): grade the antenna half of klt erc on all five cells with the gf180mcu table
- **Issue #943** (closed): layout/pll_top: update stale ImportError-shim comments across 10 modules after #567
- **Issue #533** (closed): sim/reference-spur-band-top: run the 45-point 200 MHz campaign on the batch backend (operator-authorized spend)
- **Issue #1111** (closed): signoff/README.md: two klayout-tools friction references went stale during #1093's review cycle
- **Issue #1108** (closed): signoff/README.md: three more live claims contradict the committed tier-report (all-22 rows, `cites nothing`, `timing_margin_missing`)
- **Issue #1106** (closed): ci: a Loom lifecycle label re-triggers the full checks run, stalling Judge passes
- **Issue #1101** (closed): ci: main is red — challenge-5-proposal.md:534 still says #533 is open after PR #1098 closed it
- **Issue #1090** (closed): sim: migrate the remaining divider-ratio-chain slices to klt sim (N sweep incl. N=64 retiming margins, 10 MHz checks)
- **Issue #1089** (closed): signoff/README.md still says all 22 T1 rows are `no_evidence` after 8 became met
- **Issue #1083** (closed): T1 item 5: pilot one ratified spec row's 45-point campaign through klt sim --backend batch and cite the envelope
- **Issue #1082** (closed): T1 item 11 (power delivery): re-run klt erc with the gf180mcu antenna table on pll_top and the four blocks (every ERC envelope reads not_checked)
- **Issue #1081** (closed): T1 item 6 (Monte Carlo): derive klt yield sample sets from the committed MC campaigns (klt yield-csv) and cite the envelopes
- **Issue #1077** (closed): Record the DR-027 disposition for the ngspice-47 reference-phase-transfer FAIL at ff and sf
- **Issue #1075** (closed): sim/vco-tuning-range: assert testbench-tightband1 derive.py and _numeric.py stay byte-identical to testbench/

### 2026-11-21

- **PR #1094**: Build the phase outcome once in _run_phase after parsing measurements
- **PR #1087**: signoff: cite a klt-attested T1 item-2 layout envelope on both partitions
- **Issue #1086** (closed): Build the simulation phase result once after parsing measurements
- **Issue #1080** (closed): T1 item 2 (layout): attest the committed pll_top GDS with klt signoff --attest 2 and cite it on both partitions

### 2026-11-20

- **PR #1084**: ci: bump the klt pin to 0.9.2 and install the yield extra
- **PR #1078**: test(sim): re-qualify the frozen reference-phase-transfer grid on open_pdks f6eeac7
- **PR #1076**: test(sim): attribute the loop-dynamics re-pin grid to ngspice-46 via the fleet job archive
- **PR #1071**: test(sim): re-qualify the frozen PLL smoke bench on open_pdks f6eeac7
- **Issue #1079** (closed): ci: move the klt pin from 0.8.0 to 0.9.2 and install the yield extra so T1 items 2, 6, 8 and 11 become reachable
- **Issue #1072** (closed): ci: main is red because a merge aged a present-tense issue reference (#1059) out of date in sim/CHARACTERIZATION.md

### 2026-11-19

- **PR #1070**: refactor(sim): declare supply-sensitivity settings once in settings.sh
- **PR #1068**: sim: re-run the all-fast band-1 tuning curve at half the transient timestep; mint its successor record
- **PR #1066**: test(sim): pin closed-loop disposition table and derived prose figures
- **Issue #1069** (closed): Load supply-sensitivity settings directly in the runner, reporter and re-examiner
- **Issue #1065** (closed): sim: pin the closed-loop re-pin delta document's hand-maintained disposition table and derived prose figures
- **Issue #1059** (closed): Re-run the all-fast/27 °C/3.30 V band-1 VCO tuning curve with a smaller batch timestep

### 2026-11-18

- **PR #1064**: test(sim): assert the closed-loop re-pin delta document against its records
- **PR #1062**: sim: re-qualify reference-spur under open_pdks f6eeac7 (Part of #828)
- **PR #1060**: sim: re-qualify the vco-tuning-range grid and supply benches under open_pdks f6eeac7
- **Issue #1063** (closed): sim: REPIN-DELTAS-f6eeac7-closed-loop.md has no regeneration/flip assertion test, unlike the other three re-pin delta documents

### 2026-11-17

- **PR #994**: sim harness: --resume re-adopts an interrupted record and replays its completed points
- **PR #992**: docs: rename signoff section heading to count-free partial-met form
- **PR #990**: fix(sim/output-driver): pair trise/tfall from independent threshold crossings
- **PR #989**: docs: strike stale no-klt-drc/lvs-envelope claims in signoff and layout READMEs
- **PR #982**: docs: exempt ROADMAP.md from the reference-state checker and correct its stale claims
- **PR #978**: evidence: record curated-deck klt lvs envelope for pfd_cp
- **PR #957**: refactor(sim): extract the quoted-value-provenance heredoc into a sibling module
- **PR #934**: sim: print the PVT point binding the derated Output band ceiling
- **PR #925**: sim: run the local/batch equivalence pilot and record the active solver
- **PR #1058**: docs(batch): cite CONTRACT_OUTPUT_NAMES instead of restating three output names
- **PR #1056**: docs: drop restated contract-file counts from BatchBackend._publish docstring
- **PR #1055**: sim: re-qualify the lock-window-trim code map under open_pdks f6eeac7
- **PR #1053**: docs: mark the batch/local pilot's build-identity rows as run-time-observed, not re-derivable
- **PR #1052**: docs(sim): quote the re-qualified lock-window-proxy figures and correct the clk_fb outlier attribution
- **PR #1051**: sim: re-qualify the output-range records under open_pdks f6eeac7
- **PR #1050**: sim: re-qualify the vco-bias-current record under open_pdks f6eeac7
- **PR #1049**: feat(sim): bank each completed point's raw logs in the artifact store and let any host adopt them
- **PR #1046**: sim: re-qualify the charge-pump and PFD records under open_pdks f6eeac7
- **PR #1045**: fix: ignore the (replayed) provenance marker when comparing per-corner verdicts
- **PR #1041**: docs: drop superseded "nested nonlinear" framing from ngspice-pin test header
- **PR #1040**: fix: assert on exact phase tokens, not bare substrings, in phased-deck test
- **PR #1039**: sim harness: replay polish from the #994 review cycles -- dead local, raw-file predicate, replayed-FAIL marker, lock contention tests, attribution docs
- **PR #1037**: test: assert uncovered_literal_names bites on unlisted annotated literals
- **PR #1036**: docs: align sim/README moscap wording with simenv.sh's corrected clause
- **PR #1035**: sim(output-driver): document the trise/tfall print quantum in manifest methodology
- **PR #1034**: docs: drop hand-maintained sibling count from invocability test docstring
- **PR #1030**: sim/output-driver: supersede 3be016c with the #969 edge-rate fix re-run (90/90 points)
- **PR #1029**: Name the Summary-table section in the row-per-campaign FAIL message
- **PR #1026**: test: fail when _drc.py binds a numeric literal no RULE_NAMES entry watches
- **PR #1025**: fix: pin declared reduction modules in the T1 item-9 testbench inventory
- **PR #1023**: fix(sim): print the local-grid guard's reroute only for resolvable slugs
- **PR #1020**: test: guard all shared DRC rule constants, not just CO.1
- **PR #1018**: docs(DR-022): extend Amendment A1 to the Alternatives bullet's restated figures at lines 294-295
- **PR #1017**: ci: point the 18th claim-checker step at the script header and inventory
- **PR #1016**: fix(sim): scope the row-per-campaign rule's match to the Summary table section
- **PR #1014**: refactor(sim): consolidate rising-crossing and linfit copies into sim/harness/numeric.py
- **PR #1012**: feat: LVS harness passes --combine; block-level LVS matches re-recorded on the f6eeac7 runset (DR-043)
- **PR #1011**: docs: pin claim-checker inventory size columns to a stated snapshot
- **PR #1008**: docs: refresh spec/pll.md's trim-execution figures under appended DR-022 Amendment A1
- **PR #1006**: refactor(layout): bind CO.7/CO.8/NP.5a minima to shared _drc
- **Issue #996** (closed): sim: simenv_guard_local_grid's refusal prints a reroute command that cannot be run (unquoted campaign label, unresolvable slug)
- **Issue #985** (closed): Dedup rising-crossing and linfit helpers across sim extractors into sim/harness
- **Issue #980** (closed): layout: block-level LVS evidence predates the open_pdks f6eeac7 runset's SIMPLIFY=false default (folded devices no longer merge)
- **Issue #977** (closed): check-characterization-coverage.sh's row-per-campaign rule accepts a first-column row outside the Summary table
- **Issue #976** (closed): Rule minima still live as literals in loop_filter test assertions and three VCO moscap comments (extends #937)
- **Issue #974** (closed): ci.yml: the 18th claim-checker step still restates its script header (17/18 converted after #944)
- **Issue #973** (closed): sim harness: a --supersedes grid whose execution floor exceeds one agent step cannot be completed — completed points persist but no flag reuses them
- **Issue #969** (closed): sim/output-driver: five of 90 points report a negative trise/tfall, contradicting the record's own methodology paragraph
- **Issue #968** (closed): test_check_script_invocability.py's docstring still carries a hand-maintained sibling count ("all fourteen of its siblings")
- **Issue #965** (closed): spec/pll.md's trim-execution subsection quotes four superseded lock-window-proxy figures, one of which now reads the opposite of the measurement
- **Issue #964** (closed): sim: the batch/local pilot's build-identity table is not re-derivable from committed evidence (ngspice.env is never published)
- **Issue #956** (closed): docs/ROADMAP.md makes 39 forge-state claims but is not graded by check-issue-reference-state.sh
- **Issue #951** (closed): lock-window-proxy: the f6eeac7 re-pin flips CLK→FB out of band and brings CLK→DIVOUT inside DR-022's Tier A bound
- **Issue #950** (closed): Extract check-quoted-value-provenance.sh's 2,824-line Python heredoc into a module: 9 of its 3,563 lines are shell
- **Issue #949** (closed): signoff/README.md heading still says "Why every row is `unmet`" while six rows are met
- **Issue #945** (closed): Record a curated-deck klt lvs envelope for pfd_cp, applying the #930 carry-over rule
- **Issue #931** (closed): Remove best_static() from static_band_coverage.py: a second, ungraded derivation of the ratified 166 MHz ceiling
- **Issue #929** (closed): signoff/README.md and layout/README.md say no klt drc/lvs envelope exists; three are committed
- **Issue #827** (closed): Re-qualify lock-detector, lock-window and divider records under open_pdks f6eeac7 (child of #790)
- **Issue #755** (closed): sim harness: stage a simulator init file (wnflag) so local and batch backends run the same configuration
- **Issue #1057** (closed): sim/harness/batch.py: module and _collect docstrings enumerate the job contract's output names as three, omitting ngspice.env
- **Issue #1054** (closed): sim/harness/batch.py: _collect docstring says "three fixed contract names" but CONTRACT_OUTPUT_NAMES holds four
- **Issue #1048** (closed): sim harness: a long grid's completed points cannot be reused across hosts or steps — a campaign that outlives one agent step has no owner
- **Issue #1042** (closed): record_delta: strip the (replayed) marker before comparing per-corner verdicts
- **Issue #1038** (closed): sim/lib/test_simenv_ngspice_pin.sh:9-10 keeps the pre-#926 "nested nonlinear" moscap framing (line-wrapped, so grep-based checks miss it)
- **Issue #1032** (closed): sim/output-driver: record trise/tfall at a precision the crossing-difference estimator actually carries
- **Issue #1028** (closed): test_drc_shared_constants.py: the annotated-assignment case in test_unwatched_scanner_bites_on_synthetic_literals passes either way
- **Issue #1024** (closed): test_drc_shared_constants.py: RULE_NAMES does not grow with _drc.py, so the next rule added there is unguarded again
- **Issue #1022** (closed): sim harness: non-blocking polish carried over from three --resume review cycles (#973)
- **Issue #1021** (closed): signoff T1 testbench inventory does not pin a campaign's derive.py reduction module
- **Issue #1019** (closed): check-characterization-coverage.sh: row-rule FAIL text still says "no row whose first cell is their name" when such a row exists outside the Summary table
- **Issue #1013** (closed): test_drc_shared_constants.py guards only CO.1: the three new CO.7/CO.8/NP.5a aliases can revert to literals undetected
- **Issue #1010** (closed): DR-022's Alternatives section restates the inverted +4 claim, and Amendment A1's body-site enumeration does not cover it
- **Issue #1009** (closed): Flaky test: PhasedDeckTests asserts a short substring absent from a deck containing a random temp-dir name
- **Issue #1004** (closed): sim/README.md:1222 still frames the ngspice-47 moscap defect as nesting-specific
- **Issue #1000** (closed): docs/claim-checker-inventory.md: the table's Lines and Commits columns are defined as re-derived but nothing re-derives them (13/18 and 14/18 stale)

### 2026-11-16

- **PR #999**: refactor: bind the six hand-copied CO.1 contact-size constants to one shared _drc.py definition
- **PR #998**: docs: resolve the checker family from the git index like the invocability test
- **PR #995**: docs: record operator-ruling acceptance of duty-cycle flips instead of handing them to closed #966
- **PR #993**: docs: replace stale zero-verdict claims in integrator rung field and ROADMAP
- **PR #983**: sim: consult simenv_guard_local_grid from the control-evidence chokepoint
- **PR #979**: refactor: rename moscap_probe.nested_moscap_loads to nonlinear_moscap_loads
- **PR #972**: refactor(sim): collapse the four forked .subckt body walks into one shared helper
- **PR #971**: check(sim): grade CHARACTERIZATION.md's row-per-campaign promise
- **PR #967**: sim: re-qualify the output-driver record under open_pdks f6eeac7
- **PR #963**: refactor: hoist TreeTestCase and the assertPasses/assertFails pair into lib/testtree.py
- **PR #961**: layout(vco): assert generator margins against their DRC minima, delete 6 unread constants
- **PR #955**: vco: collapse the six repeated main() CLI prologues into primitives.build_cli
- **PR #954**: ci: replace per-checker rationale restatements with pointers to script headers and the inventory
- **PR #948**: refactor(layout): route cell placement through Canvas._u() via place_cell()
- **PR #935**: refactor: share the area-audit and KLayout-pin extractors via lib/checklib
- **PR #1007**: docs: cite the flips table and 2026-11-15 ruling instead of closed #966
- **PR #1005**: test(layout): guard the CO.1 contact size against re-typed literals
- **PR #1003**: docs(sim): correct the ngspice-47 moscap guidance to the m= trigger
- **PR #1002**: refactor: drop assertFails overrides byte-identical to TreeTestCase
- **Issue #997** (closed): sim/REPIN-DELTAS-f6eeac7-vco-output-cp-pfd.md:77 still hands the duty-cycle flips to closed #966 (outside the checker's allowlist)
- **Issue #991** (closed): Stale zero-verdict claims: integrator.json rung field and docs/ROADMAP.md items 4-5
- **Issue #988** (closed): check-issue-reference-state.sh fails on main: two 'filed as #966' ownership phrases outlived #966's closure
- **Issue #984** (closed): main CI is red: challenge-5-proposal.md:543 and sim/CHARACTERIZATION.md:116 still hand work to #966, which closed 2026-11-16
- **Issue #975** (closed): Two assertFails overrides are now byte-identical to the inherited TreeTestCase method
- **Issue #966** (closed): output-driver: the f6eeac7 re-run flips four fs/lo duty-cycle rows across the 45 % floor (all simulator-attributed)
- **Issue #962** (closed): sim harness: rename moscap_probe.nested_moscap_loads — 'nested' is the mechanism the probe's own measurement ruled out
- **Issue #959** (closed): sim: the --control entry points bypass simenv_guard_local_grid's local-grid refusal (#740)
- **Issue #958** (closed): sim/CHARACTERIZATION.md: reference-spur-band-top has records but no section 5 campaign row, and the coverage check cannot see that
- **Issue #946** (closed): The two claim-checker-family guards use the same pathspec string with different matching semantics
- **Issue #944** (closed): ci.yml: 568 comment lines restate the checkers' own WHY headers, and the four copies of the sibling count all disagree
- **Issue #940** (closed): layout/pll_top: five copies of the cell-placement idiom re-derive dbu_per_um and bypass Canvas._u()
- **Issue #939** (closed): sim/period-jitter: the `.subckt <name>` body walk is forked four ways beside the shared _join_continuations it already imports
- **Issue #938** (closed): layout/pll_top/vco: six main() CLI entry points repeat one argparse+footprint prologue, four of them byte-identical
- **Issue #937** (closed): layout/pll_top/vco: 17 DRC_* constants nothing reads, with the same minima restated in primitives.py comments
- **Issue #936** (closed): Hoist TreeTestCase and the assertPasses/assertFails pair into lib/testtree.py: 8 byte-identical copies left behind by #871
- **Issue #932** (closed): ngspice-47 reports ~1 nA of leakage on a flat, top-level moscap instantiation, where the #153 guidance says values are unaffected
- **Issue #924** (closed): Deduplicate the area-audit and KLayout-pin extractors in layout/lib/ into checklib
- **Issue #922** (closed): Collapse the six hand-copied CO.1 contact-size literals in layout/pll_top/* to one definition
- **Issue #1001** (closed): Guard the consolidated CO.1 contact-size constant against a re-typed literal

### 2026-11-15

- **PR #960**: refactor(sim): hoist emit_control_evidence/recheck_control into sim/lib/simenv.sh
- **PR #953**: sim: decide the moscap advisory from a capability probe, not the version token
- **PR #952**: sim: re-qualify six of the lock-detector, lock-window and divider records under open_pdks f6eeac7
- **PR #917**: docs+ci: re-derive the claim-checker counts the inventory and the proposal state by hand
- **Issue #926** (closed): sim harness: the ngspice-47 moscap warning fires on patched builds too, because a version string cannot tell them apart
- **Issue #923** (closed): Hoist emit_control_evidence/recheck_control into sim/lib/simenv.sh: the last copy-pasted half of the #602 control contract

### 2026-11-14

- **PR #942**: fix(sim): correct the README's T1 met count and grade it against the report
- **PR #941**: layout(lock-detector): record a curated-deck klt lvs envelope, status match
- **PR #933**: sim: re-qualify the device-characterization records under open_pdks f6eeac7
- **PR #927**: docs: roadmap as of 2026-11-13
- **PR #921**: refactor: move read, normalize and the last two table splitters into lib/checklib
- **PR #920**: layout: re-export the last four copied geometry helpers instead of duplicating them
- **PR #919**: test: share the band-top grid invariants between the two 200 MHz campaigns
- **Issue #930** (closed): Record a klt lvs envelope for lock_detector, following the vco_block recipe
- **Issue #928** (closed): README states "0 of 22 rows met" while signoff/tier-report.json reads 6: correct it and grade the count in CI
- **Issue #918** (closed): Finish the checklib consolidation: read(), normalize() and two more Markdown table splitters are still pasted per check script
- **Issue #916** (closed): Dedup the band-top grid tests: period-jitter and reference-spur test files share 272 lines
- **Issue #915** (closed): Dedup the last four verbatim layout helper copies (_tap_strip, _stub, _escape, _channel_hop) in pfd_cp and vco
- **Issue #825** (closed): Re-qualify device-characterization records under open_pdks f6eeac7 (child of #790)

### 2026-11-13

- **PR #914**: layout: the census rule reported "klayout.db was not needed" in the one run where it was needed
- **PR #913**: docs+sim: grade the band-edge row against its superseding record, and catch the lag that hid it
- **Issue #726** (closed): Auditor Capability Request: Python 3 unavailable on audit host
- **Issue #383** (closed): Champion: Merge-Risk Hold Digest
- **Issue #242** (closed): Live wall-clock confirmation of #241's ngspice-OMP-pin fix on an idle host

### 2026-11-12

- **PR #912**: Bump Repo Skills 0.25.10 -> 0.26.1

### 2026-11-11

- **PR #909**: sim(output-range): record full 90-row batch grid vs baseline (83/90 measured, NO-GO)
- **PR #906**: sim(output-range): harness-form manifest, deck and baseline-comparison reduction
- **PR #908**: feat(sim): wait out vCPU and pool capacity refusals; no record on aborted supersede
- **Issue #905** (closed): sim harness: wait with backoff on batch capacity / vCPU-budget refusals instead of aborting the grid
- **PR #903**: sim(loop-dynamics): record full batch run reproducing the baseline (pilot GO)
- **Issue #741** (closed): sim: migrate loop-dynamics, output-range, mc-cp-mismatch shell campaigns to harness manifests
- **PR #901**: refactor(sim): share period-jitter grid loader between runners
- **Issue #900** (closed): Dedupe period-jitter runner helpers (load_points, select_backend, environment) into legacy_provenance

### 2026-11-07

- **PR #896**: Bump Repo Skills 0.25.1 -> 0.25.10

### 2026-11-06

- **PR #894**: refactor: route design/netlist.sh xschem runs through klt netlist
- **PR #893**: refactor: share period-jitter PDK-models and backend construction in harness
- **PR #892**: ci: install klt in pdk-checks before the PVT smoke selftest
- **PR #890**: feat(sim): migrate loop-dynamics to a harness manifest with baseline-comparison derive step
- **PR #888**: layout: run the pinned PDK's tech/ DRC deck directly and find decks by file layout
- **PR #887**: refactor(sim): share band-top check_config logic in pll_top_dut.sh
- **PR #886**: feat(sim): refuse multi-unit local grids on batch-backend hosts
- **PR #884**: test: share TreeWriter and install_checklib via lib/testtree.py
- **PR #882**: refactor(layout): generate layout status table, drop prose count and pin-restatement rules
- **Issue #891** (closed): ci: pdk-checks fails — klt installed after the selftest step that needs it
- **Issue #889** (closed): Consolidate duplicated backend-selection and deck-run boilerplate across period-jitter run.py drivers
- **Issue #883** (closed): Route design/netlist.sh xschem calls through klt netlist (unbounded raw invocations)
- **Issue #881** (closed): Dedupe near-identical band-top check_config.sh scripts into a shared helper
- **Issue #877** (closed): layout/harness: find the DRC/LVS decks in the pinned open_pdks f6eeac7 tree (tech/ layout)
- **Issue #871** (closed): Dedupe identical TreeWriter / install_checklib test helpers across test directories
- **Issue #812** (closed): Simplify layout status-claims checker: replace 2.3k-line prose linter with tree-derived check
- **Issue #740** (closed): sim/lib/simenv.sh: refuse local multi-unit grid fan-out when the batch backend is selected
- **PR #880**: feat(sim): staged period-jitter grid driver with backend-selectable run.py
- **Issue #731** (closed): sim/period-jitter: migrate grid.sh fan-out to run_corners.py backends (follow-up to #712 step 1)

### 2026-11-05

- **PR #800**: feat(signoff): cite T1 items 1, 9 and 10 with attestations on klt 0.7.0
- **Issue #798** (closed): T1 items 1, 9, 10: move the grader to klt 0.7.0 and cite artifact-anchored inventory envelopes

### 2026-11-01

- **PR #867**: docs(spec): name option-B MIM in C2 row and record DR-042 open item
- **Issue #866** (closed): spec/pll.md:1149 still names the option-A C2 device; DR-042 Consequences omit that row
- **PR #796**: feat(loop-filter): prepare C2 as the option-B MIM (DR-042 proposed)
- **PR #862**: sim: record harness-selftest campaign stored through the artifact store
- **Issue #832** (closed): sim: wire sim/lib/artifact-put.sh into the campaign harness
- **PR #849**: feat: add opt-in --artifact-store step to the sim harness

### 2026-10-31

- **PR #859**: Bump Repo Skills 0.24.7 -> 0.25.1
- **PR #857**: docs(layout): record curated-deck LVS match on vco_block with decap as subckt-call card
- **Issue #855** (closed): Re-record curated-deck LVS on vco_block from a regenerated reference with the supply decap
- **PR #856**: docs(layout): attribute the 57 curated-deck LVS errors on vco_block to request options and a pre-decap reference
- **PR #852**: docs(layout): record curated-deck LVS on vco_block (mismatch, unchanged by the strap)
- **Issue #854** (closed): Attribute the 57 curated-deck LVS mismatch errors on vco_block to reference, extraction, or layout
- **Issue #836** (closed): T1 item 11 (power delivery): make VDD_VCO metal-continuous in vco_block so klt erc resolves one island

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

