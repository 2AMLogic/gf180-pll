#!/usr/bin/env bash
# gf180-pll :: mc-cp-mismatch :: Monte Carlo runner for the charge-pump
# mismatch budget (#15), checked against design/README.md's "Up/down
# mismatch budget" table.
#
# Four sub-campaigns, one record (they substantiate one claim -- "how far
# does RANDOM device mismatch actually push the charge-pump/PFD static phase
# error and reference-spur budget, on top of the SYSTEMATIC values
# cp-compliance and pfd-deadzone already measure, and does that dispersion
# still hold once temperature/supply/process corners are combined with the
# mismatch draw"):
#
#   dc    tb_mc_cp_dc.sp     x design/ `cp` (via the pfd_cp export) -- term 1
#         DC UP/DN current mismatch at 0.9/1.65/2.4 V, N_DC single-instance
#         samples per corner point.
#   sw    tb_mc_cp_switch.sp x the same `cp` -- terms 2/2a
#         Switching-time UP/DN mismatch at Vctrl = 1.65 V (mid-window only --
#         see the record's Methodology field for why a single Vctrl point is
#         used for the STATISTICAL claim), N_SW samples per corner point.
#   pfd   tb_mc_pfd_cp.sp    x design/ `pfd_cp` -- terms 3/4 + PFD-path
#         Residual charge at zero phase error and the local detector gain
#         (dphi = -1n/0/+1n), with the REAL PFD driving -- so PFD-gate
#         mismatch is folded into the same measurement as the charge pump's
#         own, N_PFD samples per corner point.
#   dff   tb_mc_dff_ctq.sp   x design/netlist/dff_tg_3v3.spice -- the
#         divider-retiming-flop contribution (a separate acceptance
#         criterion from the charge-pump terms above): clk->Q delay spread
#         under mismatch, N_DFF invocations x 2 samples each (rise + fall)
#         per corner point.
#
# --- Corner-combined Monte Carlo (#146) -------------------------------------
#
# The first version of this campaign (record 20260731-212614-640560e, still
# present under records/ -- append-only, not touched by this change) ran all
# four sub-campaigns at ONE nominal PVT point, justified there as: "corner
# sensitivity of the MEAN is already the corner-matrix campaigns' job
# (cp-compliance, pfd-deadzone); this campaign's job is the DISPERSION random
# mismatch adds on top." That satisfies sim/README.md's "single nominal point
# ... allowed with justification" rule for a distribution claim, but does NOT
# satisfy the T1/bronze checklist item (#127, item 6) this issue closes, which
# requires Monte Carlo evidence "combined with (not instead of) process
# corners" -- i.e. does mismatch DISPERSION itself vary across the PVT grid,
# not just its mean.
#
# CORNER_POINTS below is a 21-point subset of the repo's 45-point default grid
# (sim/README.md): `typical/27C/3.30V` (nominal) plus ALL 20 VERTICES of the
# process x temperature x supply box -- each of the five MOS bundles
# (`typical`, `ss`, `ff`, `fs`, `sf`) crossed with both temperature extremes
# (-40C, 125C) and both supply extremes (2.97 V, 3.63 V). The 24 points NOT
# visited are all interior on the temperature and/or supply axis (27 C and/or
# 3.30 V) and are bracketed on both sides by visited vertices at the same MOS
# bundle. The MOS-bundle axis is swept in full, with nothing left to
# interpolate across.
#
# --- Why 21 and not the 3 points this grid replaced (issue #597) ------------
#
# #146 ran three points -- `typical/27C/3.30V`, `ss/125C/2.97V`,
# `ff/-40C/3.63V` -- a further cut of the 5-point `WINDOW_CORNERS` set
# `sim/lock-detector/testbench/run.sh` established as a justified reduced-grid
# precedent, itself already a cut of the default grid. #482 then raised the
# per-corner sample counts but left the corner axis at three points, and
# #597's derivation of T1/bronze item 6 (#127) found the corner-combination
# sub-criterion still failing and unowned. #482 offered two routes: widen the
# axis, or ratify the 3-point subset in a decision record. This file takes the
# FIRST route, because on this campaign's own evidence the second route's
# argument cannot be made:
#
#   (1) `fs`/`sf` are structurally the worst case for THIS measurement and
#   were absent. Term 1 is an UP/DN current match between a PMOS source and an
#   NMOS sink. `ss` and `ff` skew both device flavours in the SAME direction,
#   which largely preserves the ratio the metric measures; `fs` and `sf` skew
#   them in OPPOSITE directions, which attacks it directly. That is not a
#   hypothesis about this repo -- `sim/cp-compliance`'s switching bench already
#   binds at `fs`/125C/3.63V (worst-corner `wskew` asymmetry 3.68 fC, the
#   figure `spec/pll.md`'s reference-spur derivation consumes), and
#   `sim/lock-window-sizing`'s two window edges bind at `fs` and `ss`
#   (sim/README.md's own "Default corner matrix" section cites this as the
#   reason a subset's worst case is not a default-grid worst case). A 3-point
#   tt/ss/ff subset therefore could not be claimed to bound the dispersion the
#   other 42 points would show, and a decision record asserting otherwise
#   would have been ratifying a subset because the grid is expensive rather
#   than because the subset bounds the quantity.
#
#   (2) The temp/supply axis was sampled on ONE diagonal only. The 3-point set
#   visited (125C, 2.97V) and (-40C, 3.63V) -- hot/low and cold/high -- and
#   never the anti-diagonal (-40C, 2.97V) or (125C, 3.63V). Mismatch
#   dispersion in a current mirror scales with `gm/I * sigma(Vth)`, which is
#   largest where the devices have the least overdrive: cold AND low-supply.
#   That vertex was exactly the one the diagonal omitted, so the old grid could
#   not even claim to bracket its own two axes.
#
# The full 45-point grid is still not run, and the cost analysis below is still
# why. What changed is that the 21 points now run are the grid's VERTICES
# rather than an interior diagonal, which is a coverage claim that can be
# stated without asserting anything the campaign has not measured: every MOS
# bundle appears, both ends of both continuous axes appear at every bundle, and
# the 24 omitted points sit between measured ones on those axes. The per-corner
# breakdown table in the minted record is what a reader checks that claim
# against -- if an interior point were to bind, it would have to do so
# non-monotonically between two measured vertices, and the table shows the
# behaviour along each axis rather than asserting it.
#
# Cost, re-measured for this grid on this build host (isolated invocations,
# `OMP_NUM_THREADS=1` applied, host load average ~12 of 18 cores): dc 1.2 s,
# sw 30 s, pfd 57 s (three sequential transients per seed), dff 2.3 s. The
# lever that made 21 affordable where #146 judged even 5 unaffordable is the
# `OMP_NUM_THREADS=1` fix (1) below, whose ~44x measured effect was found
# DURING #146's build and so could not be priced into that build's own grid
# decision. THE 21-POINT RUN WAS THEN TIMED END TO END rather than extrapolated
# from those per-invocation figures, because #146's finding (2) below says a
# shared host's wall clock does not extrapolate: at `SIM_JOBS=16` on 18 cores,
# 3864 invocations across the 21 corners took **2 h 20 min** of wall clock,
# throughout which the host's load average -- mostly other tenants -- ranged
# from 23 to 54, and 17 individual ngspice processes were SIGKILLed by the OS
# under memory pressure and recovered by `simenv_run_deck_retried`'s retry (no
# sample was lost; the per-corner row counts were asserted complete at the end,
# as they always are). Per-corner wall clock ranged from about 6 to 13 minutes
# depending on what else was running. The full 45-point grid at these same
# per-corner sample counts would be roughly 2.1x that -- still a handful of
# hours rather than the 45x the paragraph below was written against, since that
# paragraph priced 45 corners at the ORIGINAL N_PFD=40. So the honest statement
# after this run is NOT "45 is impossible": it is that 45 points buys 24 more
# interior points on axes this grid already brackets at both ends, which is a
# poor use of the next 2 hours compared with the gaps named in the record's
# Methodology field. That is a different argument from #146's, and it is the
# one this grid rests on.
#
# The 5-point candidate grid was found impractical during #146's own
# build, for reasons worth recording in full since both were only discovered
# empirically, not predictable from first principles:
#
#   (1) ngspice-46 on this repo's build host is compiled with OpenMP-parallel
#   BSIM model evaluation, so every `ngspice -b` invocation spawns several OS
#   threads on its own, INDEPENDENT of this script's own
#   `xargs -P $(simenv_jobs)` process-level fan-out -- running `simenv_jobs()`
#   (8 on this host) ngspice PROCESSES in parallel, each ALSO internally
#   multi-threaded, oversubscribed the host's 8 physical cores several times
#   over purely from self-contention (measured: one `tb_mc_cp_switch.sp`
#   invocation took 7m48s wall clock with ngspice's default threading vs.
#   10.7s wall clock -- ~44x faster -- with `OMP_NUM_THREADS=1`, for
#   essentially the same total CPU-seconds; see this file's
#   `export OMP_NUM_THREADS=1` below).
#
#   (2) Even with that fix, this build host is ALSO shared with other repos'
#   concurrent agent campaigns (sim/README.md's oversubscription note) whose
#   load is outside this campaign's control -- observed swinging the host
#   load average between ~4 and ~98 (on 8 cores) over the course of #146's own
#   build, and, more strikingly, making individual invocation wall-clock time
#   itself wildly non-reproducible: the SAME isolated (no self-contention)
#   `tb_mc_cp_switch.sp` invocation, run three separate times during this
#   build with no change other than ambient host load, measured 10.7s, 1m40s,
#   and 57 min wall clock. A campaign whose per-invocation cost can swing over
#   ~300x depending on what ELSE is running on the shared host cannot budget a
#   fixed sample count against a fixed wall-clock target the way it could on a
#   dedicated host.
#
# Given both findings, three independent levers were pulled together in #146 to
# keep total wall clock bounded and completion realistic on a host whose OTHER
# tenants cannot be controlled from here: the `OMP_NUM_THREADS=1` fix (1),
# cutting the corner grid from 5 to 3 points (dropping `ss/-40C/3.63V` and
# `ff/125C/2.97V`, the two "off-diagonal" process/temp-supply crossings), and
# cutting the expensive sub-campaigns' per-corner sample counts (below).
# ISSUE #597 REVERSED THE SECOND OF THOSE THREE and widened the axis past even
# the 5-point candidate, to the 21-point vertex set above -- see "Why 21 and not
# the 3 points this grid replaced" for the reasoning and the re-measured cost.
# Finding (2) above still holds and is still why the grid is 21 points and not
# 45: what changed is that lever (1)'s ~44x, discovered mid-#146 and therefore
# unavailable to that build's own sizing decision, moved the affordable corner
# count by roughly an order of magnitude.
#
# Per-corner sample counts are still SMALLER than the nominal-only record's
# (N_DC=200, N_SW=40, N_PFD=40, N_DFF=50 there), but were RAISED from #146's
# original N_DC=20/N_SW=2/N_PFD=2/N_DFF=10 to N_DC=100/N_SW=16/N_PFD=16/N_DFF=20
# PER CORNER (issue #482) once direct timing on this build host (`--one-sw`/
# `--one-pfd` isolated invocations, ~21s/~26s respectively with the
# `OMP_NUM_THREADS=1` fix already applied) showed the ORIGINAL n=2/corner for
# sw/pfd was the cheaper of the two remaining item-6 gaps to close, not a
# wall-clock necessity in its own right: the FULL raised campaign (below)
# measured well under the ~44x-slower unfixed baseline this file's earlier
# comment describes. n=2/corner was "deliberately thin" -- thin enough that a
# term binding the budget verdict at a 2.3% relative margin (term 1, see
# design/README.md's table) could not be told apart from sampling noise at
# that n. n=16 (sw/pfd) and n=100 (dc, cheap enough to raise further almost
# for free) do not reach the nominal-only record's own per-point n, but they
# are a real, measured improvement, not a re-assertion of the same thin
# sample at a later date. The COMBINED n pooled across every corner is
# reported alongside the per-corner breakdown, which is what the binding
# worst-corner verdict actually uses. (That pooled n was a fraction of the
# nominal-only record's own n at 3 corners; at #597's 21 corners it exceeds it
# several times over -- but pooling across corners is still NOT the figure the
# verdict uses, for the reason the dff bullet in the minted record gives:
# pooling mixes corner-to-corner systematic spread into a within-corner
# mismatch sigma.)
#
# THE RAISE CHANGED A VERDICT, which is the reason to record it here rather
# than only in one record's prose. At n=20/corner term 1 measured 11.7211%
# against design/README.md's then-current +-12% budget -- a PASS by a 2.3%
# relative margin. At n=100/corner, same corner grid, same seeds-from-1
# convention, same decks, it measures 13.2172% -- which was a FAIL against
# that budget, by 4.4 standard errors of the mean. The n=20 PASS was inside
# its own sampling noise and did not survive contact with a sample large
# enough to resolve it. This script did NOT widen the budget in response:
# design/README.md states that the resolution of a budget the statistics do
# not fit is a decision record, so the FAIL was emitted as a FAIL and the
# record named the decision record as the next step. Do not "fix" the sample
# size by lowering N_DC.
#
# THE STATISTIC ITSELF WAS ALSO MISLABELLED, AND FIXING THAT MOVES TERM 1'S
# NUMBER UP (#487). Term 1 used to be reported as `mean(|x|) + 3*sd(|x|)` on
# samples folded to their absolute value, while the record, the per-corner
# table and design/README.md all called that figure `|mean| + 3*sigma` (and
# the budget column "3 sigma"). Folding merges the distribution's two tails
# before the tail is formed, which makes the figure SMALLER, not larger: on
# the committed n=100/corner samples of `20260923-095854-1655e11` the binding
# corner is 13.2172% folded and 17.4798% signed. This script now reports both
# under honest names and takes the VERDICT on the signed `|mean| + 3*sigma`,
# which is the statistic design/README.md's budget column describes and the
# one DR-018 §Decision explicitly pre-authorised ("checks the same +-20%,
# without a further record"). Re-derive either figure from any committed
# campaign with `./run.sh --restat <record-id>` -- no simulation needed. Do
# not swap back to the folded form to buy margin.
#
# THE BUDGET HAS SINCE MOVED, AND THAT IS WHY THE VERDICT WILL FLIP (#483).
# DR-018 re-derived term 1's budget from the ratified <= -55 dBc
# reference-spur line -- via the PFD-reset-overlap mechanism that turns
# current mismatch into ripple charge, dQ1 = m * Icp * T_ov -- and widened it
# from +-12% to +-20% (TERM1_BUDGET_PCT below is the single place that number
# lives now). The next run of this campaign will therefore report PASS on the
# SAME design and the SAME measurement that the committed
# `20260923-095854-1655e11` record reports FAIL on. That is a budget change,
# not a measurement change; sim/ is append-only, so that record keeps its FAIL
# and its bytes, and anyone comparing the two must read the difference that
# way. Do not "reconcile" them by editing the older record.
#
# Deliberately does NOT attempt a closed-loop reference-spur check: the
# acceptance criteria (#15) ask for one using #12's lock-time/output-range
# bench specifically, "not a separate ad hoc closed-loop harness" -- and #12
# has landed on `main` since the original record (`sim/lock-time/`,
# `sim/output-range/` now exist), but wiring THAT check is a separate,
# already-tracked gap (see #127's checklist), not this issue's scope (#146 is
# specifically the MC-combined-with-corners + VCO band-select mirror gap).
# This record continues to state the gap honestly rather than fabricating a
# closed-loop number as a side effect of the corner-grid extension.
#
# --- Erratum: the `# switches:` line of the CSVs already committed (#601) ----
#
# Every CSV this script writes opens with `simenv_provenance`'s header, so the
# table stays self-describing away from its record. Until #601 that function
# hardcoded one switches line with no parameter --
#
#   # switches: design.ngspice defaults (sw_stat_global=0, sw_stat_mismatch=0
#   #           -> nominal skew, no Monte Carlo)
#
# -- which is the exact opposite of what this campaign does: SWITCHES_NOTE
# below records the `sw_stat_mismatch=1` this script passes on every ngspice
# invocation, and the record's own Environment provenance field has said so
# correctly since #15 (simenv_env_block grew the override parameter;
# simenv_provenance did not). The twelve CSVs minted before the fix therefore
# carry a header that contradicts their own record:
#
#   corners/20260731-212614-640560e/{mc_cp_dc,mc_cp_switch,mc_pfd_cp,mc_dff_ctq}.csv
#   corners/20260817-135712-0e9cfc9/{mc_cp_dc,mc_cp_switch,mc_pfd_cp,mc_dff_ctq}.csv
#   corners/20260923-095854-1655e11/{mc_cp_dc,mc_cp_switch,mc_pfd_cp,mc_dff_ctq}.csv
#
# The negative control (#602) joined this list rather than escaping it: its
# `--control` stage calls `simenv_provenance` too, and was written and merged
# before this erratum's pairing rule (sim/tests/test_provenance_switches_note.py)
# could see through the `mc_mismatch`-handle indirection sim/vco-tuning-range's
# half of #602 needed and flag it. One more file, minted before ITS fix:
#
#   corners/20260927-093235-b994116/negative_control.csv
#
# Those bytes are NOT edited and neither are the records beside them: `sim/` is
# append-only evidence and sim/README.md forbids rewriting a committed record
# even to add a true, helpful pointer. The correction is made forward, here, in
# the live testbench artifact -- the same disposition
# sim/lock-window-trim/testbench/tb.json uses for its own stale-figure erratum.
# For those thirteen files the record's Environment provenance field (or, for
# the negative control, its own "read the column not the header" note) is
# authoritative and the CSV's `# switches:` line is a harness default that was
# never true of the run; every CSV minted from this script after its own fix
# states the switches the run actually used.
#
# Nothing computed is affected: no figure in any record, and no check script,
# parses that line -- simenv_datarows drops every `#` comment before the data
# is read.
#
# Usage:
#   ./run.sh                 # full corner-combined campaign -> mints a records/<id>.md
#   ./run.sh --check         # a handful of samples per sub-campaign at nominal, to stdout
#   ./run.sh --restat <id>   # re-derive the statistics of an ALREADY-COMMITTED
#                            # campaign from corners/<record-id>/*.csv and print
#                            # them. Reads committed evidence only: no ngspice,
#                            # no netlist export, and no record is minted.
#   ./run.sh --control       # the NEGATIVE CONTROL only (#602), every
#                            # (stage, corner), ~4 min -> mints its own
#                            # records/<id>.md + corners/<id>/negative_control.csv.
#                            # The full campaign above also runs it and commits
#                            # the same artifact; this entry point exists so the
#                            # control can be re-established or extended without
#                            # paying for a whole sample campaign.
#   ./run.sh --recheck-control <id>
#                            # re-derive a committed campaign's control verdict
#                            # from corners/<id>/negative_control.csv. Bytes
#                            # only: no ngspice, no PDK, no record. Exits
#                            # non-zero if any leg fails.
#   SIM_JOBS=8 ./run.sh      # cap parallelism
#   N_DC=.. N_SW=.. N_PFD=.. N_DFF=..   override PER-CORNER sample counts
#   SIM_FLEET_REPLAY=1 ./run.sh
#                            # fleet transport (#826): consume each unit's
#                            # fleet-produced ${WORK}/<tag>/ngspice.log
#                            # (collected by testbench/run_batch.sh) instead
#                            # of running ngspice here. A missing log is a
#                            # hard error, never a local-grid fall-back.
#   MCCP_CORNER_POINTS="typical 27 3.30" ./run.sh
#                            # replace the 21-point corner array -- the
#                            # nominal-only grid of 20260731-212614-640560e

set -euo pipefail

# --- Host oversubscription fix (#146) ---------------------------------------
#
# ngspice-46 on this repo's build host is compiled with OpenMP-parallel BSIM
# model evaluation: EVERY `ngspice -b` invocation spawns ~5-6 OS threads on
# its own (confirmed via `pstree -p` on a running invocation), independent of
# `simenv_jobs`'s process-level fan-out. Running `simenv_jobs()` (8 on this
# host) PROCESSES in parallel, each ALSO internally OpenMP-threaded, meant the
# `sw`/`pfd` sub-campaigns (the two with a genuinely stiff `cp_dumpbuf`-loaded
# transient) were oversubscribing the host's 8 physical cores by roughly 6x
# from self-contention alone, on top of whatever other campaigns/repos share
# the host (sim/README.md's oversubscription note). Direct measurement during
# #146: one `tb_mc_cp_switch.sp` invocation, run in isolation, took 7m48s
# real (46m42s user -- i.e. ~6 threads averaging ~85% each) with ngspice's
# default threading; the SAME invocation with `OMP_NUM_THREADS=1` took 10.7s
# real (~44x faster) for 1m04s of user time -- confirming the wall-clock cost
# was self-inflicted thread oversubscription, not genuine compute. Pinning to
# one thread per ngspice PROCESS and letting `simenv_jobs` provide the
# parallelism at the process level (the level `xargs -P` below already
# fans out at) is the correct division of the host's 8 cores. #241
# centralized the DETECTION half of this fix into
# sim/lib/simenv.sh::simenv_apply_omp_pin -- called below, right after
# sourcing that file -- while keeping this campaign's own OPT-IN call (not a
# changed default inside simenv.sh itself), for the same "don't silently
# change every other campaign's behavior" reason the original fix stated.
# An explicit OMP_NUM_THREADS in the environment still always wins.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXP="$(cd "${HERE}/.." && pwd)"
REPO="$(cd "${EXP}/../.." && pwd)"
# shellcheck source=../../lib/simenv.sh
. "${HERE}/../../lib/simenv.sh"
simenv_apply_omp_pin

DECK_DC="${HERE}/tb_mc_cp_dc.sp"
DECK_SW="${HERE}/tb_mc_cp_switch.sp"
DECK_PFD="${HERE}/tb_mc_pfd_cp.sp"
DECK_DFF="${HERE}/tb_mc_dff_ctq.sp"
WORK="${EXP}/work"
NETLIST="${WORK}/dut.spice"
DFF_NETLIST_SRC="${REPO}/design/netlist/dff_tg_3v3.spice"
DUT_DFF="${WORK}/dut_dff.sp"

# Corner point for a single invocation (--one-* entry points and --check).
# Overridable per-invocation via env so the corner loop below can spawn one
# fresh bash process per (corner, sample) through xargs without editing this
# file per point.
CORNER="${SIM_CORNER:-typical}"
TEMP="${SIM_TEMP:-27}"
VDD="${SIM_VDD:-3.30}"
# Mid-window Vctrl, matching pfd-deadzone / design/README.md's term 3/4.
VCTRL_MID=1.65

# Per-corner sample counts. dc/dff are cheap (<2 s/invocation, confirmed
# during #146's build: 20 dc samples completed in 17 s even under today's
# heavy host contention); sw/pfd are expensive (cp_dumpbuf's stiff control
# node) AND -- discovered during #146's own build -- their wall-clock time
# varies wildly under shared-host contention (the SAME isolated `sw`
# invocation measured 10.7 s, 1m40s, and 57 min at different points during
# this campaign's own build, with no change other than ambient host load).
# The dominant cost of this campaign is per-invocation WALL-CLOCK LATENCY
# under contention, not sample count: sw/pfd invocations already run at full
# `simenv_jobs` parallelism (8 on this host), so wall clock per BATCH is set
# by the slowest invocation in it, not the sum -- which means raising N only
# multiplies the number of BATCHES (ceil(N / simenv_jobs)), not the raw
# invocation count's wall-clock cost. #146 originally kept N_SW=N_PFD=2 (one
# batch, whatever that batch's slowest invocation happened to cost) --
# "deliberately too thin ... to assert a tight per-corner sigma" by that
# record's own admission, and specifically what issue #482 flagged as the
# thinner and cheaper of item 6's two remaining gaps to close. #482 raised
# N_SW/N_PFD to 16 (two batches instead of one, roughly 2x this campaign's
# per-corner sw/pfd wall clock, not 8x) and N_DC to 100 (dc is cheap enough,
# <1s/invocation even under contention, that raising it costs single-digit
# seconds per corner). N_DFF was raised to 20 for the same cheap-enough
# reason, tightening the divider-retiming-flop contribution's own worst-case
# estimate. This still leans on the corner-vs-sample-count tradeoff (the
# per-corner breakdown is tighter than #146's but still short of the
# nominal-only record's own per-point n; the pooled, all-corner statistic
# remains the tighter combined-distribution estimate) -- it does not attempt
# the full 45-point grid, which the header comment's cost analysis above
# still rules out.
#
# #1092 raised the count the SIGNOFF record is minted at, by override rather
# than by moving these defaults: `klt yield`'s sample-size verdict for the T1
# item-6 envelopes (signoff/yield/) needs n >= 183 per measurement at zero
# failures at its default CI half-width, so the record signoff/yield/ derives
# from is minted with N_DC=200 N_SW=200 N_PFD=200 through the fleet transport
# (testbench/run_batch.sh, same overrides, FLEET_UNITS_PER_JOB slicing each
# corner's 1,020 units into two jobs) and reduced with the same overrides
# under SIM_FLEET_REPLAY=1. N_DFF stays 20: the flop's figure feeds no yield
# envelope. The defaults below stay where they are because a local run pays
# the full 200/200/200 cost on one host.
N_DC="${N_DC:-100}"
N_SW="${N_SW:-16}"
N_PFD="${N_PFD:-16}"
N_DFF="${N_DFF:-20}"

# --- Draws left out of the grid ---------------------------------------------
#
# A mismatch draw whose transient does not converge is an errored draw, not a
# sample: the PDK's agauss() mismatch terms are untruncated, so a large enough
# draw can stall the transient. nonconverged-units.txt (beside this script)
# names the units ALLOWED to end that way. The fleet transport still runs
# them; only one whose collected attempt errored (${WORK}/<tag>/errored.json)
# is left out of the reduction, and it is written to mc_cp_errored.csv so the
# record and the yield evidence count it. A local run skips nothing. A seed
# absent from both CSVs still fails the row-count assertions below.
NONCONVERGED="${HERE}/nonconverged-units.txt"
nonconverged_tags() {
  local tag
  [ "${SIM_FLEET_REPLAY:-0}" = 1 ] && [ -s "${NONCONVERGED}" ] || return 0
  awk '{ sub(/#.*/, ""); if ($1) print $1 }' "${NONCONVERGED}" | while read -r tag; do
    if [ -f "${WORK}/${tag}/errored.json" ]; then echo "${tag}"; fi
  done
}
# excluded_list -> "<stage> <corner-tag> <seed>" per draw THIS grid leaves
# out, once (a pfd seed stands for its three dphi units). An entry outside
# the corner array or past the stream's N is not this grid's to leave out.
excluded_list() {
  nonconverged_tags | awk -F_seed -v corners="${GRID_CORNER_TAGS}" \
    -v n_dc="${N_DC}" -v n_sw="${N_SW}" -v n_pfd="${N_PFD}" -v n_dff="${N_DFF}" '
    { s = $2; sub(/_.*/, "", s); split($1, f, "_"); c = substr($1, length(f[1]) + 2)
      n = (f[1] == "dc") ? n_dc : (f[1] == "sw") ? n_sw : (f[1] == "pfd") ? n_pfd : n_dff
      if (s + 0 <= n && index(corners, " " c " ")) print f[1], c, s + 0 }' | sort -u
}
# Use the same in-grid draws for replay, row checks and the record's usable n.
excluded_seeds() {
  excluded_list | awk -v stage="$1" -v corner="$2" '$1 == stage && $2 == corner { print $3 }'
}
# excluded_rows <stage> -> CSV rows the file removes from this grid.
excluded_rows() { excluded_list | awk -v s="$1" '$1 == s' | wc -l | tr -d ' '; }
# seeds_to_run <stage> <corner-tag> <N> -> the seeds of one (stage, corner).
seeds_to_run() {
  # An empty pattern set passes every line through `grep -v`.
  seq 1 "$3" | grep -vxF -f <(excluded_seeds "$1" "$2") || true
}

DC_HEADER="corner,seed,vctrl_v,iup_a,idn_a,mism_pct"
SW_HEADER="corner,seed,vctrl_v,wskew_s"
PFD_HEADER="corner,seed,qnet0_c,qplus_c,qminus_c,kd_wide_a,t_offset_s"
DFF_HEADER="corner,seed,tcq_r_s,tcq_f_s"

# The `# switches:` line of every CSV this script writes (#601). Passed to
# simenv_provenance as its optional fifth argument, in one place so the four
# sub-campaigns cannot drift apart; the prose counterpart is the
# simenv_env_block switches-note in the record body below, and the fact it
# states is the `sw_stat_mismatch=1` every ngspice invocation in this file
# passes. Without it simenv_provenance emits its design.ngspice-default
# wording, which for this campaign says the opposite of what ran -- see the
# erratum in this file's header comment for the CSVs that shipped that way.
SWITCHES_NOTE="design.ngspice defaults OVERRIDDEN by this campaign (sw_stat_global=0, sw_stat_mismatch=1 -> mismatch-only Monte Carlo, .option rndseed set per sample)"

# The negative control (#602) deliberately runs BOTH switch values -- see its
# own comment above -- so neither SWITCHES_NOTE above nor the unmodified
# simenv_provenance default is honest for its CSV. Same #601 pairing rule,
# same enforcement (sim/tests/test_provenance_switches_note.py).
CONTROL_SWITCHES_NOTE="design.ngspice defaults OVERRIDDEN per run -- this control artifact runs BOTH switch values (sw_stat_mismatch=1 for the repeat/vary legs, OFF for the gate leg); read the per-row sw_stat_mismatch column, not this line, for the authoritative per-run value"

# simenv_run_deck_retried (3-attempt retry wrapper around simenv_run_deck,
# #146 host-flakiness mitigation) is hoisted to sim/lib/simenv.sh -- #184.
# Every simenv_run_deck call in this file goes through it rather than being
# called directly; see that function's comment there for the full
# investigation.

# --- Fleet replay transport (#826) ------------------------------------------
#
# On a dispatch host KLT_SIM_BACKEND=batch selects the remote batch fleet, and
# simenv_guard_local_grid (#740) correctly refuses this campaign's multi-unit
# local fan-out there. The fleet's sanctioned route for a campaign that
# composes its own decks is `klt sim`'s deck-list transport ("pre-composed
# decks"): each unit's deck ships byte-for-byte, runs with `ngspice -b` on its
# own execution host, and the raw stdout comes back. testbench/run_batch.sh
# composes exactly the decks simenv_run_deck composes (same header order, same
# kv overrides, same per-sample `.option rndseed`), submits them, and collects
# each unit's stdout to ${WORK}/<tag>/ngspice.log -- the path simenv_run_deck
# itself writes. With SIM_FLEET_REPLAY=1 this file then runs its ENTIRE
# reduction, control, statistics and record-minting path unchanged, minus the
# local ngspice: every simenv_run_deck_retried call below is wrapped in
# fleet_replay_skip, which consumes the collected log instead. A missing log
# under replay is a hard error, never a silent fall-back to the local grid the
# guard exists to refuse.
#
# Call as:  if ! fleet_replay_skip "${tag}"; then simenv_run_deck_retried ...; fi
# Returns 0 (skip the engine) when replaying and the log is present; 1 when
# not replaying (the caller runs ngspice as before); exits 3 when replaying
# and the log is missing.
fleet_replay_skip() {
  if [ "${SIM_FLEET_REPLAY:-0}" != "1" ]; then return 1; fi
  local tag="$1"
  if [ -s "${WORK}/${tag}/ngspice.log" ]; then return 0; fi
  echo "ERROR: SIM_FLEET_REPLAY=1 but ${WORK}/${tag}/ngspice.log is missing." >&2
  echo "       Refusing to fall back to a local ngspice run; collect the unit" >&2
  echo "       first (testbench/run_batch.sh collect ...)." >&2
  exit 3
}

# ===========================================================================
# dc: tb_mc_cp_dc.sp -- term 1 (DC UP/DN current mismatch)
# ===========================================================================
run_dc() {
  local seed="$1" sfile="$2"
  local ctag="${CORNER}_${TEMP}c_${VDD}v"
  local tag="dc_${ctag}_seed$(printf '%03d' "${seed}")"
  simenv_stage_netlist "${WORK}/${tag}" "${NETLIST}"
  if ! fleet_replay_skip "${tag}"; then
    simenv_run_deck_retried "${DECK_DC}" "${WORK}" "${tag}" "${CORNER}" "${TEMP}" \
      "vsup=${VDD}" "sw_stat_mismatch=1" "rndseed=${seed}" >/dev/null
  fi
  local log="${WORK}/${tag}/ngspice.log"
  local pt line iup idn
  for pt in "LO:0.9" "MID:1.65" "HI:2.4"; do
    local tag2="${pt%%:*}" v="${pt##*:}"
    line=$(grep "^MCDC_${tag2} " "${log}" | tail -1)
    [ -n "${line}" ] || { echo "ERROR: missing MCDC_${tag2} for corner=${ctag} seed=${seed}" >&2; return 1; }
    iup=$(echo "${line}" | sed -n 's/.*iup=\([^ ]*\).*/\1/p')
    idn=$(echo "${line}" | sed -n 's/.*idn=\([^ ]*\).*/\1/p')
    awk -v c="${ctag}" -v s="${seed}" -v v="${v}" -v iu="${iup}" -v id="${idn}" \
      'BEGIN { printf "%s,%s,%s,%.6g,%.6g,%.4f\n", c, s, v, iu, id, 100*(iu-id)/(0.5*(iu+id)) }' >>"${sfile}"
  done
}

# ===========================================================================
# sw: tb_mc_cp_switch.sp -- terms 2/2a (switching-time UP/DN mismatch)
# ===========================================================================
run_sw() {
  local seed="$1" sfile="$2"
  local ctag="${CORNER}_${TEMP}c_${VDD}v"
  local tag="sw_${ctag}_seed$(printf '%03d' "${seed}")"
  simenv_stage_netlist "${WORK}/${tag}" "${NETLIST}"
  if ! fleet_replay_skip "${tag}"; then
    simenv_run_deck_retried "${DECK_SW}" "${WORK}" "${tag}" "${CORNER}" "${TEMP}" \
      "vsup=${VDD}" "vctrl=${VCTRL_MID}" "sw_stat_mismatch=1" "rndseed=${seed}" >/dev/null
  fi
  local log="${WORK}/${tag}/ngspice.log" line wskew
  line=$(grep "^MCSW " "${log}" | tail -1)
  [ -n "${line}" ] || { echo "ERROR: missing MCSW for corner=${ctag} seed=${seed}" >&2; return 1; }
  wskew=$(echo "${line}" | sed -n 's/.*wskew=\([^ ]*\).*/\1/p')
  printf '%s,%s,%s,%s\n' "${ctag}" "${seed}" "${VCTRL_MID}" "${wskew}" >>"${sfile}"
}

# ===========================================================================
# pfd: tb_mc_pfd_cp.sp -- terms 3/4 (residual charge / static phase offset)
# ===========================================================================
run_pfd() {
  local seed="$1" sfile="$2"
  local ctag="${CORNER}_${TEMP}c_${VDD}v"
  local sseed dphi qnet0="" qplus="" qminus=""
  sseed=$(printf '%03d' "${seed}")
  for dphi in -1n 0 1n; do
    local dsuf="d${dphi}"; dsuf="${dsuf//./p}"; dsuf="${dsuf//-/m}"
    local dtag="pfd_${ctag}_seed${sseed}_${dsuf}"
    simenv_stage_netlist "${WORK}/${dtag}" "${NETLIST}"
    if ! fleet_replay_skip "${dtag}"; then
      simenv_run_deck_retried "${DECK_PFD}" "${WORK}" "${dtag}" "${CORNER}" "${TEMP}" \
        "vsup=${VDD}" "dphi=${dphi}" "sw_stat_mismatch=1" "rndseed=${seed}" >/dev/null
    fi
    local log="${WORK}/${dtag}/ngspice.log" line q
    line=$(grep "^MCPFD " "${log}" | tail -1)
    [ -n "${line}" ] || { echo "ERROR: missing MCPFD for corner=${ctag} seed=${seed} dphi=${dphi}" >&2; return 1; }
    q=$(echo "${line}" | sed -n 's/.*qnet=\([^ ]*\).*/\1/p')
    case "${dphi}" in
      0) qnet0="${q}" ;;
      1n) qplus="${q}" ;;
      -1n) qminus="${q}" ;;
    esac
  done
  awk -v c="${ctag}" -v s="${seed}" -v q0="${qnet0}" -v qp="${qplus}" -v qm="${qminus}" '
    BEGIN {
      kd = (qp - qm) / 2e-9
      toff = q0 / kd
      printf "%s,%s,%.6g,%.6g,%.6g,%.6g,%.6g\n", c, s, q0, qp, qm, kd, toff
    }' >>"${sfile}"
}

# ===========================================================================
# dff: tb_mc_dff_ctq.sp -- divider-retiming clk->Q spread
# ===========================================================================
run_dff() {
  local seed="$1" sfile="$2"
  local ctag="${CORNER}_${TEMP}c_${VDD}v"
  local tag="dff_${ctag}_seed$(printf '%03d' "${seed}")"
  if ! fleet_replay_skip "${tag}"; then
    simenv_run_deck_retried "${DUT_DFF}" "${WORK}" "${tag}" "${CORNER}" "${TEMP}" \
      "vsup=${VDD}" "sw_stat_mismatch=1" "rndseed=${seed}" >/dev/null
  fi
  local log="${WORK}/${tag}/ngspice.log" tcq_r tcq_f
  tcq_r=$(simenv_meas "${log}" tcq_r)
  tcq_f=$(simenv_meas "${log}" tcq_f)
  printf '%s,%s,%s,%s\n' "${ctag}" "${seed}" "${tcq_r}" "${tcq_f}" >>"${sfile}"
}

# Corner grid this campaign combines MC with -- see the header comment's
# "Corner-combined Monte Carlo" section for why this 21-point vertex set (all
# 20 vertices of the process x temperature x supply box, plus nominal) and not
# the 3-point diagonal subset it replaced or the full 45-point default grid.
# bundle/temp/vdd. Defined up here, ahead of the entry points, because
# `--restat` (below) re-derives the per-corner breakdown of an
# already-committed campaign and needs the same corner list the run used.
#
# MCCP_CORNER_POINTS (optional, #826 re-qualification): a whitespace-separated
# list of "<bundle> <temp> <vdd>" triplets that REPLACES the default array, for
# re-running one of this campaign's own earlier grids exactly. The only user is
# the nominal-only re-qualification of `20260731-212614-640560e`, which ran
# ONE point at per-corner sample counts of 200/40/40/50:
#   MCCP_CORNER_POINTS="typical 27 3.30" N_DC=200 N_SW=40 N_PFD=40 N_DFF=50 \
#     SIM_FLEET_REPLAY=1 ./run.sh
# Everything downstream (CORNER_LIST_MD, the loops, the row-count
# assertions) derives from the array, so an override cannot drift from what ran.
CORNER_POINTS=(
  "typical 27 3.30"
  "typical -40 2.97"
  "typical -40 3.63"
  "typical 125 2.97"
  "typical 125 3.63"
  "ss -40 2.97"
  "ss -40 3.63"
  "ss 125 2.97"
  "ss 125 3.63"
  "ff -40 2.97"
  "ff -40 3.63"
  "ff 125 2.97"
  "ff 125 3.63"
  "fs -40 2.97"
  "fs -40 3.63"
  "fs 125 2.97"
  "fs 125 3.63"
  "sf -40 2.97"
  "sf -40 3.63"
  "sf 125 2.97"
  "sf 125 3.63"
)
# Order-independent identity of a grid, to name the sample record that drew at
# it (see SAMPLE_RECORD below).
grid_key() { printf '%s\n' "$@" | LC_ALL=C sort | tr '\n' ';'; }
DEFAULT_GRID_KEY="$(grid_key "${CORNER_POINTS[@]}")"
if [ -n "${MCCP_CORNER_POINTS:-}" ]; then
  # Parse into the array WITHOUT touching the positional parameters: this
  # script re-executes itself per sample (`--one-dc` and friends through
  # xargs), the child inherits MCCP_CORNER_POINTS from the campaign's
  # environment, and a `set --` here would CLOBBER the child's own
  # `--one-*` arguments -- the child would then fall through the entry-point
  # dispatch and run a whole campaign of its own, recursively. A `read -a`
  # into a scratch array leaves "$@" alone.
  CORNER_POINTS=()
  read -r -a __mccp_pts <<<"${MCCP_CORNER_POINTS}"
  if [ "${#__mccp_pts[@]}" -eq 0 ] || [ $(( ${#__mccp_pts[@]} % 3 )) -ne 0 ]; then
    echo "ERROR: MCCP_CORNER_POINTS must be '<bundle> <temp> <vdd>' triplets" >&2
    exit 1
  fi
  __i=0
  while [ "${__i}" -lt "${#__mccp_pts[@]}" ]; do
    CORNER_POINTS+=("${__mccp_pts[${__i}]} ${__mccp_pts[$(( __i + 1 ))]} ${__mccp_pts[$(( __i + 2 ))]}")
    __i=$(( __i + 3 ))
  done
  unset __mccp_pts __i
  [ "${#CORNER_POINTS[@]}" -gt 0 ] || {
    echo "ERROR: MCCP_CORNER_POINTS is empty" >&2
    exit 1
  }
fi
NUM_CORNERS=${#CORNER_POINTS[@]}
# The corner tags of the grid above, padded for awk's index() test in
# excluded_list -- the same <bundle>_<temp>c_<supply>v spelling the tags use.
GRID_CORNER_TAGS=" $(printf '%s\n' "${CORNER_POINTS[@]}" | awk '{ printf "%s_%sc_%sv ", $1, $2, $3 }')"

# Markdown rendering of the grid above,
# built from the SAME array the run loop and `--restat` iterate. The minted
# record interpolates these rather than carrying a hand-written corner list, so
# the record's "Corner matrix run" field cannot drift from the points that
# actually ran (which is exactly how the 3-point list survived two records).
CORNER_LIST_MD=""
for __point in "${CORNER_POINTS[@]}"; do
  read -r __pc __pt __pv <<<"${__point}"
  if [ "${__point}" = "typical 27 3.30" ]; then
    CORNER_LIST_MD="${CORNER_LIST_MD}  - \`${__pc}/${__pt}C/${__pv}V\` (nominal)
"
  else
    CORNER_LIST_MD="${CORNER_LIST_MD}  - \`${__pc}/${__pt}C/${__pv}V\`
"
  fi
done
unset __point __pc __pt __pv

# The --control record's grid-dependent prose, derived from the grid actually
# run: a narrowed grid must not claim to match the 21-point sample record.
case "$(grid_key "${CORNER_POINTS[@]}")" in
  "${DEFAULT_GRID_KEY}") SAMPLE_RECORD=20260927-102154-d004d5b ;;
  "$(grid_key "typical 27 3.30")") SAMPLE_RECORD=20260731-212614-640560e ;;
  "$(grid_key "typical 27 3.30" "ss 125 2.97" "ff -40 3.63")")
    SAMPLE_RECORD=20260923-095854-1655e11 ;;
  *) SAMPLE_RECORD="" ;;
esac
if [ -n "${SAMPLE_RECORD}" ]; then
  SAMPLE_RECORD_MD="\`sim/mc-cp-mismatch/records/${SAMPLE_RECORD}.md\`"
  GRID_JUSTIFICATION_MD="a negative control is run on the corners whose
  draws it is meant to speak for, so this grid is taken point for
  point from a sample record used as the grid reference (${SAMPLE_RECORD_MD}). The reference
  supplies the corner list only; this control verifies the execution archived
  here, not the reference's own runs. The grid's own justification (which
  points, and why not all 45) is \`run.sh\`'s header comment and that record's
  Corner-matrix field, unchanged by this record."
else
  SAMPLE_RECORD_MD="(none -- no committed sample record drew at exactly this grid)"
  GRID_JUSTIFICATION_MD="this grid was set with \`MCCP_CORNER_POINTS\` and matches
  no committed sample record's grid, so this control verifies its own draws at
  the listed points only."
fi

# ===========================================================================
# Negative control (#602) -- committed evidence, not a sentence
# ===========================================================================
#
# Until #602 this campaign's negative control existed only in its records'
# Methodology field: "run manually (not part of run.sh, to avoid adding wall
# clock to every future run) at ff_-40c_3.63v ...". Both legs it described
# were the right checks, but neither was recoverable from the repository --
# no artifact, no stage here, nothing to re-run and nothing to regress
# against. T1/bronze item 6 (#127) asks for a "deterministic negative
# control" and CLAUDE.md asks for "no claim without a testbench"; a manual
# invocation described in prose is exactly the form that rule excludes.
#
# The wall-clock argument the prose gave for staying manual does not survive
# measurement. The control is 5 invocations per (stage, corner): 4 stages x 3
# corners x 5 = 60 invocations, and only sw/pfd are expensive (~7 s each on
# this host with the OMP pin above applied) -- about 4 minutes total, against
# a full campaign of 561 invocations including 48 sw and 144 pfd. That is
# under 2% of the run it validates, so it now runs as part of every campaign
# AND is available standalone via `--control`.
#
# See sim/lib/simenv.sh's "Monte Carlo negative control" section for the
# three legs, the five run tags and the CSV schema -- including why the
# `vary` leg (different seed WITH mismatch on must produce a DIFFERENT
# result) is the one the prose form never had, and the reason the derived
# verdict compares recorded values as TEXT rather than within a tolerance.
CONTROL_SEED_A="${CONTROL_SEED_A:-1}"
CONTROL_SEED_B="${CONTROL_SEED_B:-97}"
CONTROL_STAGES=(dc sw pfd dff)

# control_metrics <stage> <ngspice.log> -> "<metric> <value>" lines
#
# The scalars each stage's deck emits, read back exactly as the production
# run_* functions above read them, so the control checks the same quantities
# the campaign reports rather than a parallel, easier-to-reproduce readout.
# `pfd` uses dphi=0 only: the control is about the DRAW, not about the
# detector-gain reduction the production sample builds from three dphi points.
control_metrics() {
  local stage="$1" log="$2" line pt lo k
  case "${stage}" in
    dc)
      for pt in LO MID HI; do
        line=$(grep "^MCDC_${pt} " "${log}" | tail -1)
        [ -n "${line}" ] || { echo "ERROR: missing MCDC_${pt} in ${log}" >&2; return 1; }
        lo=$(echo "${pt}" | tr 'A-Z' 'a-z')
        echo "iup_${lo} $(echo "${line}" | sed -n 's/.*iup=\([^ ]*\).*/\1/p')"
        echo "idn_${lo} $(echo "${line}" | sed -n 's/.*idn=\([^ ]*\).*/\1/p')"
      done
      ;;
    sw)
      line=$(grep "^MCSW " "${log}" | tail -1)
      [ -n "${line}" ] || { echo "ERROR: missing MCSW in ${log}" >&2; return 1; }
      for k in iup_ss idn_ss qup qdn wup wdn wskew; do
        echo "${k} $(simenv_kv "${line}" "${k}")"
      done
      ;;
    pfd)
      line=$(grep "^MCPFD " "${log}" | tail -1)
      [ -n "${line}" ] || { echo "ERROR: missing MCPFD in ${log}" >&2; return 1; }
      echo "qnet $(simenv_kv "${line}" qnet)"
      ;;
    dff)
      echo "tcq_r $(simenv_meas "${log}" tcq_r)"
      echo "tcq_f $(simenv_meas "${log}" tcq_f)"
      ;;
    *) echo "ERROR: unknown control stage '${stage}'" >&2; return 1 ;;
  esac
}

# control_run_one <stage> <corner-bundle> <temp> <vdd> <run-tag> <mismatch> <seed> <outfile>
control_run_one() {
  local stage="$1" pc="$2" pt="$3" pv="$4" runtag="$5" mism="$6" seed="$7" sfile="$8"
  local ctag="${pc}_${pt}c_${pv}v"
  local tag="ctl_${stage}_${ctag}_${runtag}"
  case "${stage}" in
    dc)
      simenv_stage_netlist "${WORK}/${tag}" "${NETLIST}"
      if ! fleet_replay_skip "${tag}"; then
        simenv_run_deck_retried "${DECK_DC}" "${WORK}" "${tag}" "${pc}" "${pt}" \
          "vsup=${pv}" "sw_stat_mismatch=${mism}" "rndseed=${seed}" >/dev/null
      fi
      ;;
    sw)
      simenv_stage_netlist "${WORK}/${tag}" "${NETLIST}"
      if ! fleet_replay_skip "${tag}"; then
        simenv_run_deck_retried "${DECK_SW}" "${WORK}" "${tag}" "${pc}" "${pt}" \
          "vsup=${pv}" "vctrl=${VCTRL_MID}" "sw_stat_mismatch=${mism}" "rndseed=${seed}" >/dev/null
      fi
      ;;
    pfd)
      simenv_stage_netlist "${WORK}/${tag}" "${NETLIST}"
      if ! fleet_replay_skip "${tag}"; then
        simenv_run_deck_retried "${DECK_PFD}" "${WORK}" "${tag}" "${pc}" "${pt}" \
          "vsup=${pv}" "dphi=0" "sw_stat_mismatch=${mism}" "rndseed=${seed}" >/dev/null
      fi
      ;;
    dff)
      if ! fleet_replay_skip "${tag}"; then
        simenv_run_deck_retried "${DUT_DFF}" "${WORK}" "${tag}" "${pc}" "${pt}" \
          "vsup=${pv}" "sw_stat_mismatch=${mism}" "rndseed=${seed}" >/dev/null
      fi
      ;;
  esac
  local m v
  control_metrics "${stage}" "${WORK}/${tag}/ngspice.log" | while read -r m v; do
    [ -n "${v}" ] || { echo "ERROR: empty control metric ${m} for ${tag}" >&2; exit 1; }
    printf '%s,%s,%s,%s,%s,%s,%s\n' "${stage}" "${ctag}" "${runtag}" "${mism}" "${seed}" "${m}" "${v}" >>"${sfile}"
  done
}

# control_campaign <outfile> -- every (stage, corner) x the five runs.
#
# Deliberately sequential rather than fanned out through `xargs -P` like the
# production sample loops: it is ~4 minutes of work on a host this repo's own
# run.sh header documents as shared with other tenants, and the five runs of
# one (stage, corner) are compared against each other, so serialising them
# also keeps the comparison away from any per-slot parallel-execution
# difference a future reader might otherwise have to rule out.
control_campaign() {
  local sfile="$1" point pc pt pv stage
  : >"${sfile}"
  for point in "${CORNER_POINTS[@]}"; do
    read -r pc pt pv <<<"${point}"
    for stage in "${CONTROL_STAGES[@]}"; do
      echo "mc-cp-mismatch control: ${stage} at ${pc}_${pt}c_${pv}v ..."
      control_run_one "${stage}" "${pc}" "${pt}" "${pv}" "${SIMENV_CONTROL_RUN_MC1_A1}" 1 "${CONTROL_SEED_A}" "${sfile}"
      control_run_one "${stage}" "${pc}" "${pt}" "${pv}" "${SIMENV_CONTROL_RUN_MC1_A2}" 1 "${CONTROL_SEED_A}" "${sfile}"
      control_run_one "${stage}" "${pc}" "${pt}" "${pv}" "${SIMENV_CONTROL_RUN_MC1_B}"  1 "${CONTROL_SEED_B}" "${sfile}"
      control_run_one "${stage}" "${pc}" "${pt}" "${pv}" "${SIMENV_CONTROL_RUN_MC0_A}"  0 "${CONTROL_SEED_A}" "${sfile}"
      control_run_one "${stage}" "${pc}" "${pt}" "${pv}" "${SIMENV_CONTROL_RUN_MC0_B}"  0 "${CONTROL_SEED_B}" "${sfile}"
    done
  done
}

# ===========================================================================
# Statistics: mean, sample stddev (N-1), |mean|+3sigma
# ===========================================================================
# Read back from the CSVs the run just wrote -- or, under `--restat`, from an
# ALREADY-COMMITTED campaign's CSVs -- so the record text cannot drift from
# the data. Data rows are neither the leading `simenv_provenance` `#` comment
# block nor the CSV header row -- strip both before handing the column to awk.
# (simenv_datarows / simenv_stats_from_values live in sim/lib/simenv.sh --
# #183.)
#
# --- WHICH statistic, and why term 1 reports two of them (issue #487) ------
#
# Terms 2/2a/3/4 are reduced from SIGNED samples with no folding: `stats()`
# takes the column as it stands and `sig3()` forms `|mean| + 3*sigma` -- the
# 3-sigma tail on the worse side of a systematic mean, which is the correct
# worst-case magnitude for a signed error checked against a two-sided budget,
# and is exactly what design/README.md's budget column says it is checked
# against. Those three terms were re-checked for the folding defect below and
# are clean: `stats`/`stats_corner` never take an absolute value.
#
# Term 1 was the exception, because its per-sample reduction is a WORST-OF-
# THREE-Vctrl-POINTS selection (`cp-compliance`'s "worst point in window"
# convention). Selecting the worst point requires comparing MAGNITUDES -- and
# the campaign then discarded the sign and reported `mean(|x|) + 3*sd(|x|)` of
# the surviving magnitudes, while the record, the per-corner table and
# design/README.md all called that figure `|mean|+3sigma` / "3 sigma". Those
# are not the same statistic, and the folded one is the LESS conservative:
# folding mixes the distribution's two tails into one pile, shrinking both the
# mean and the sd. On record `20260923-095854-1655e11`'s committed n=100/corner
# samples the binding corner (`ff`/-40C/3.63V) reads 13.2172% folded against
# 17.4798% signed -- the distribution's own 3-sigma tail is ~1.3x LARGER than
# the number that was being quoted as "3 sigma" -- and 13.2172% is not a clean
# quantile of anything either (~98.5th percentile of the sample, where a
# 3-sigma tail sits at 99.87th).
#
# So both are computed and both are reported, under names that say what they
# are, and the VERDICT is taken on the SIGNED form -- the conservative one.
# DR-018 priced term 1's +-20% budget against both readings explicitly and
# pre-authorised this in its Decision section: "A future campaign that reports
# the signed |mean| + 3*sigma form instead -- which would be the more honest
# statistic, and is filed as #487 -- checks the same +-20%, without a further
# record". This changes the reported number, not the budget, and it changes it
# UPWARDS. Do not swap back to the folded form to buy margin.

# Pooled stats across ALL corners for a given file/field.
stats() {
  # stats <file> <field> -> "mean sd n"
  simenv_datarows "$1" | awk -F, -v f="$2" '{print $f}' | simenv_stats_from_values
}

# Per-corner stats for a given file/field/corner tag.
stats_corner() {
  # stats_corner <file> <field> <corner_tag> -> "mean sd n"
  simenv_datarows "$1" | awk -F, -v f="$2" -v c="$3" '$1==c {print $f}' | simenv_stats_from_values
}

# Term 1's per-(corner,seed) reduction: the worst-MAGNITUDE of the 3 Vctrl
# points. Selection is always by magnitude (that is what "worst point in the
# window" means); what differs is what gets printed for the selected point:
#
#   dc_worst abs    [corner] -> the magnitude      (the FOLDED series)
#   dc_worst signed [corner] -> the signed value   (the SIGNED series)
#
# An empty/absent corner argument pools all corners. See the issue-#487 note
# above for why both series exist and which one carries the verdict.
dc_worst() {
  local mode="$1" corner="${2:-}"
  simenv_datarows "${OUT_DC}" | awk -F, -v m="${mode}" -v c="${corner}" '
    c != "" && $1 != c { next }
    { a = ($6<0 ? -$6 : $6); s = $1 SUBSEP $2
      if (!(s in seen) || a > worst[s]) { worst[s] = a; signed[s] = $6; seen[s] = 1 } }
    END { for (s in worst) print (m == "signed") ? signed[s] : worst[s] }'
}

# |mean| + 3*sd. For the folded series the mean is non-negative by
# construction, so the same helper also gives `mean(|x|) + 3*sd(|x|)`.
sig3() { awk -v m="$1" -v s="$2" 'BEGIN{printf "%.6g", (m<0?-m:m)+3*s}'; }

# Adapt the original nominal CSV layout for the same reducers used today.
# The corner must be declared in its provenance when there is no corner column.
nominal_comparison_csv() {
  local file="$1" header="$2"
  if ! grep -q '^# corners: typical/27C/3\.30V,' "${file}" ||
     ! grep -Fxq "${header#corner,}" "${file}"; then
    echo "Unrecognized nominal schema in ${file}" >&2
    return 1
  fi
  echo "${header}"
  simenv_datarows "${file}" | sed 's/^/typical_27c_3.30v,/'
}

comparison_sig3() {
  local mean sd n
  read -r mean sd n
  [ "${n}" -gt 0 ] || { echo "No samples for the shared-corner statistic" >&2; return 1; }
  sig3 "${mean}" "${sd}"
}

comparison_row() {
  local rid="$1" dir="$2" corner="$3" points dc sw q t
  local OUT_DC="${dir}/mc_cp_dc.csv"  # dc_worst reads this path
  points=$(awk -F, -v c="${corner}" '$1==c && $2==1 {v[$3]=$6; n++}
    END {
      if (n!=3 || !("0.9" in v && "1.65" in v && "2.4" in v)) exit 1
      printf "%+.4f%% | %+.4f%% | %+.4f%%", v["0.9"], v["1.65"], v["2.4"]
    }' "${OUT_DC}") || { echo "Incomplete seed 1 at ${corner} in ${OUT_DC}" >&2; return 1; }
  dc=$(dc_worst signed "${corner}" | simenv_stats_from_values | comparison_sig3)
  sw=$(stats_corner "${dir}/mc_cp_switch.csv" 4 "${corner}" | comparison_sig3)
  q=$(stats_corner "${dir}/mc_pfd_cp.csv" 3 "${corner}" | comparison_sig3)
  t=$(stats_corner "${dir}/mc_pfd_cp.csv" 7 "${corner}" | comparison_sig3)
  echo "    | \`${rid}\` | ${points} | ${dc} | ${sw} | ${q} | ${t} |"
}

# Use the declared predecessor's evidence and the CSVs about to be archived.
sample_comparison() (
  set -e
  local prior="${SIM_SUPERSEDES:-}" dir scratch corner
  [ -n "${prior}" ] || return 0
  [[ "${prior}" =~ ^[0-9]{8}-[0-9]{6}-[0-9a-f]{7}$ ]] || {
    echo "Invalid predecessor record ID: ${prior}" >&2; return 1
  }
  scratch=$(mktemp -d)
  trap 'rm -rf "${scratch}"' EXIT
  dir="${EXP}/corners/${prior}"
  if [ -f "${REPO}/manifests/artifacts/mc-cp-mismatch-${prior}.manifest.json" ]; then
    dir="${scratch}/prior"
    python3 "${HERE}/fleet_archive.py" restore "${dir}" "${prior}" >&2
  fi
  if grep -Fxq "${DC_HEADER#corner,}" "${dir}/mc_cp_dc.csv"; then
    mkdir "${scratch}/nominal"
    nominal_comparison_csv "${dir}/mc_cp_dc.csv" "${DC_HEADER}" >"${scratch}/nominal/mc_cp_dc.csv"
    nominal_comparison_csv "${dir}/mc_cp_switch.csv" "${SW_HEADER}" >"${scratch}/nominal/mc_cp_switch.csv"
    nominal_comparison_csv "${dir}/mc_pfd_cp.csv" "${PFD_HEADER}" >"${scratch}/nominal/mc_pfd_cp.csv"
    dir="${scratch}/nominal"
  fi

  # Keep the historical ff example when both grids measured it. Otherwise
  # use the first shared corner in the sorted sample CSV, if there is one.
  corner=$(awk -F, '
    $2 != 1 {next}
    NR == FNR {old[$1]=1; next}
    $1 in old {if (!first) first=$1; if ($1=="ff_-40c_3.63v") ff=$1}
    END {print ff ? ff : first}' "${dir}/mc_cp_dc.csv" "${OUT_DC}")
  echo "  - **Comparison with predecessor \`${prior}\`**."
  if [ -z "${corner}" ]; then
    echo "    The recorded grids have no shared seed-1 DC corner."
    return
  fi
  echo "    At \`${corner}\`, each row uses its own archived CSVs. The Vctrl columns"
  echo "    show seed 1's signed DC mismatch. The remaining"
  echo "    columns summarize all samples at that corner as the absolute mean"
  echo "    plus three sample standard deviations."
  echo
  echo '    | Record | 0.9 V | 1.65 V | 2.4 V | Term 1 (%) | Term 2/2a (s) | Term 3 (C) | Term 4 (s) |'
  echo '    |---|---|---|---|---|---|---|---|'
  comparison_row "${prior}" "${dir}" "${corner}"
  comparison_row "${RID}" "${CORNERSDIR}" "${corner}"
)

# Term 1's budget, in percent, and the ONLY place it is written down in this
# script. DR-018 (#483) sets it at 20%, derived from the ratified <= -55 dBc
# reference-spur line rather than from headroom over the systematic value; it
# was 12% before that record. design/README.md's "Up/down mismatch budget"
# table is the human-readable copy and must agree with this constant.
TERM1_BUDGET_PCT=20

verdict() { awk -v v="$1" -v b="$2" 'BEGIN{print (v<=b)?"PASS":"FAIL"}'; }

# compute_term_stats: reads ${OUT_DC}/${OUT_SW}/${OUT_PFD}/${OUT_DFF} and
# CORNER_POINTS; sets every DC_*/SW_*/PFD_*/DFF_*/WORST_*/V* global the record
# template and the stdout summary interpolate. Called on the normal run path
# right after the CSVs are written, and by `--restat` against a committed
# campaign's CSVs (no ngspice, no netlist export).
compute_term_stats() {
  local point pc pt pv ctag
  local c_dc c_dc_m c_dc_s c_dc_n c_dc_3s
  local c_dcs c_dcs_m c_dcs_s c_dcs_n c_dcs_3s
  local c_sw c_sw_m c_sw_s c_sw_n c_sw_3s
  local c_pfdq c_pfdq_m c_pfdq_s c_pfdq_3s
  local c_pfdt c_pfdt_m c_pfdt_s c_pfdt_n c_pfdt_3s
  local c_dffr c_dffr_m c_dffr_s c_dffr_n c_dffr_3s
  local c_dfff c_dfff_m c_dfff_s c_dfff_3s c_dff_3s c_dff_sig3 c_dff_mean

  # Term 1, pooled: folded (`mean(|x|)+3*sd(|x|)`) and signed (`|mean|+3sigma`).
  DC_N=$(dc_worst abs | wc -l | tr -d ' ')
  DC_STATS=$(dc_worst abs | simenv_stats_from_values)
  DC_MEAN=$(echo "${DC_STATS}" | awk '{print $1}'); DC_SD=$(echo "${DC_STATS}" | awk '{print $2}')
  DC_S_STATS=$(dc_worst signed | simenv_stats_from_values)
  DC_S_MEAN=$(echo "${DC_S_STATS}" | awk '{print $1}'); DC_S_SD=$(echo "${DC_S_STATS}" | awk '{print $2}')

  SW_STATS=$(stats "${OUT_SW}" 4)
  SW_MEAN=$(echo "${SW_STATS}" | awk '{print $1}'); SW_SD=$(echo "${SW_STATS}" | awk '{print $2}')

  PFD_Q_STATS=$(stats "${OUT_PFD}" 3)
  PFD_Q_MEAN=$(echo "${PFD_Q_STATS}" | awk '{print $1}'); PFD_Q_SD=$(echo "${PFD_Q_STATS}" | awk '{print $2}')
  PFD_T_STATS=$(stats "${OUT_PFD}" 7)
  PFD_T_MEAN=$(echo "${PFD_T_STATS}" | awk '{print $1}'); PFD_T_SD=$(echo "${PFD_T_STATS}" | awk '{print $2}')

  DFF_R_STATS=$(stats "${OUT_DFF}" 3)
  DFF_R_MEAN=$(echo "${DFF_R_STATS}" | awk '{print $1}'); DFF_R_SD=$(echo "${DFF_R_STATS}" | awk '{print $2}')
  DFF_F_STATS=$(stats "${OUT_DFF}" 4)
  DFF_F_MEAN=$(echo "${DFF_F_STATS}" | awk '{print $1}'); DFF_F_SD=$(echo "${DFF_F_STATS}" | awk '{print $2}')
  # Pooled n is the rows each CSV holds, not N x corners: a corner missing a
  # recorded non-converged draw (nonconverged-units.txt) holds one fewer.
  SW_ROWS=$(simenv_datarows "${OUT_SW}" | wc -l | tr -d ' ')
  PFD_ROWS=$(simenv_datarows "${OUT_PFD}" | wc -l | tr -d ' ')
  DFF_ROWS=$(simenv_datarows "${OUT_DFF}" | wc -l | tr -d ' ')

  DC_3S=$(sig3 "${DC_MEAN}" "${DC_SD}")
  DC_S_3S=$(sig3 "${DC_S_MEAN}" "${DC_S_SD}")
  SW_3S=$(sig3 "${SW_MEAN}" "${SW_SD}")
  PFD_Q_3S=$(sig3 "${PFD_Q_MEAN}" "${PFD_Q_SD}")
  PFD_T_3S=$(sig3 "${PFD_T_MEAN}" "${PFD_T_SD}")
  DFF_R_3S=$(sig3 "${DFF_R_MEAN}" "${DFF_R_SD}")
  DFF_F_3S=$(sig3 "${DFF_F_MEAN}" "${DFF_F_SD}")

  # ------------------------------------------------------------------------
  # Per-corner breakdown table + worst-across-corners (the number the verdict
  # uses -- corner-combined MC's whole point is that the worst corner, not the
  # pooled or nominal-only figure, is what has to fit the budget).
  # ------------------------------------------------------------------------
  PERCORNER_ROWS=""
  WORST_DC_3S=0; WORST_DCS_3S=0
  WORST_SW_3S=0; WORST_PFDQ_3S=0; WORST_PFDT_3S=0; WORST_DFF_3S=0
  WORST_SW_CORNER=""; WORST_PFDQ_CORNER=""; WORST_PFDT_CORNER=""
  # Term 1's binding worst-corner sample also gets its own standard error
  # tracked alongside it (issue #482) -- the verdict table states a PASS/FAIL
  # against a budget, but a margin narrower than a few standard errors is not
  # distinguishable from sampling noise at the sample size actually used, and
  # the record should say so explicitly rather than let a bare percentage imply
  # more precision than the sample size supports. Tracked on the SIGNED series,
  # because that is the series the verdict is taken on (issue #487); the folded
  # series' own binding corner is tracked too, for the figure the record quotes
  # beside it.
  WORST_DCS_MEAN=0; WORST_DCS_SD=0; WORST_DCS_N=0; WORST_DCS_CORNER=""
  WORST_DC_SD=0; WORST_DC_N=0; WORST_DC_CORNER=""
  # Worst-corner MISMATCH-ONLY dispersion for the divider-retiming flop (3sigma
  # with no |mean| term) -- see the in-loop comment below for why this, and not
  # WORST_DFF_3S, is the flop's actual contribution (issue #482).
  WORST_DFF_SIG3=0; WORST_DFF_SIG3_CORNER=""; WORST_DFF_SIG3_MEAN=0; WORST_DFF_SIG3_N=0
  # Span of the flop's per-corner MEAN clk->Q delay across the grid -- the
  # systematic corner-to-corner spread that pooling would fold into a
  # within-corner mismatch sigma. Derived rather than hand-written, because the
  # figure moves with the corner grid (issue #597 widened the grid from 3 points
  # to ${NUM_CORNERS} and the previously hand-written "165 ps to 371 ps" was a
  # 3-point-grid figure).
  DFF_MEAN_MIN=""; DFF_MEAN_MAX=""
  for point in "${CORNER_POINTS[@]}"; do
    read -r pc pt pv <<<"${point}"
    ctag="${pc}_${pt}c_${pv}v"

    c_dc=$(dc_worst abs "${ctag}" | simenv_stats_from_values)
    c_dc_m=$(echo "${c_dc}" | awk '{print $1}'); c_dc_s=$(echo "${c_dc}" | awk '{print $2}'); c_dc_n=$(echo "${c_dc}" | awk '{print $3}')
    c_dc_3s=$(sig3 "${c_dc_m}" "${c_dc_s}")

    c_dcs=$(dc_worst signed "${ctag}" | simenv_stats_from_values)
    c_dcs_m=$(echo "${c_dcs}" | awk '{print $1}'); c_dcs_s=$(echo "${c_dcs}" | awk '{print $2}'); c_dcs_n=$(echo "${c_dcs}" | awk '{print $3}')
    c_dcs_3s=$(sig3 "${c_dcs_m}" "${c_dcs_s}")

    c_sw=$(stats_corner "${OUT_SW}" 4 "${ctag}")
    c_sw_m=$(echo "${c_sw}" | awk '{print $1}'); c_sw_s=$(echo "${c_sw}" | awk '{print $2}'); c_sw_n=$(echo "${c_sw}" | awk '{print $3}')
    c_sw_3s=$(sig3 "${c_sw_m}" "${c_sw_s}")

    c_pfdq=$(stats_corner "${OUT_PFD}" 3 "${ctag}")
    c_pfdq_m=$(echo "${c_pfdq}" | awk '{print $1}'); c_pfdq_s=$(echo "${c_pfdq}" | awk '{print $2}')
    c_pfdq_3s=$(sig3 "${c_pfdq_m}" "${c_pfdq_s}")

    c_pfdt=$(stats_corner "${OUT_PFD}" 7 "${ctag}")
    c_pfdt_m=$(echo "${c_pfdt}" | awk '{print $1}'); c_pfdt_s=$(echo "${c_pfdt}" | awk '{print $2}'); c_pfdt_n=$(echo "${c_pfdt}" | awk '{print $3}')
    c_pfdt_3s=$(sig3 "${c_pfdt_m}" "${c_pfdt_s}")

    c_dffr=$(stats_corner "${OUT_DFF}" 3 "${ctag}")
    c_dffr_m=$(echo "${c_dffr}" | awk '{print $1}'); c_dffr_s=$(echo "${c_dffr}" | awk '{print $2}'); c_dffr_n=$(echo "${c_dffr}" | awk '{print $3}')
    c_dffr_3s=$(sig3 "${c_dffr_m}" "${c_dffr_s}")
    c_dfff=$(stats_corner "${OUT_DFF}" 4 "${ctag}")
    c_dfff_m=$(echo "${c_dfff}" | awk '{print $1}'); c_dfff_s=$(echo "${c_dfff}" | awk '{print $2}')
    c_dfff_3s=$(sig3 "${c_dfff_m}" "${c_dfff_s}")
    c_dff_3s=$(awk -v a="${c_dffr_3s}" -v b="${c_dfff_3s}" 'BEGIN{print (a>b)?a:b}')

    # Mismatch-ONLY dispersion for the flop: 3*sigma with NO |mean| term
    # (issue #482). Terms 1-4's sample mean is itself an ERROR centred near
    # zero, so `|mean|+3sigma` is the right worst-case magnitude for them. The
    # flop's tcq mean is NOT an error -- it is the nominal clk->Q PROPAGATION
    # DELAY, which sim/divider-ratio-dff already sweeps systematically over the
    # full 45-point grid (`sw_stat_mismatch=0`). Quoting `|mean|+3sigma` for
    # this quantity therefore reports the systematic delay with a sliver of
    # mismatch on top -- at this campaign's own worst corner the mean is ~98%
    # of that figure -- and double-counts a delay already measured elsewhere.
    # What THIS campaign uniquely measures for the flop is the dispersion the
    # mismatch draw adds, which is 3*sigma alone.
    c_dff_sig3=$(awk -v a="${c_dffr_s}" -v b="${c_dfff_s}" 'BEGIN{x=(a>b)?a:b; printf "%.6g", 3*x}')
    c_dff_mean=$(awk -v a="${c_dffr_m}" -v b="${c_dfff_m}" 'BEGIN{printf "%.6g", (a>b)?a:b}')
    if awk -v a="${WORST_DFF_SIG3}" -v b="${c_dff_sig3}" 'BEGIN{exit !(b+0>a+0)}'; then
      WORST_DFF_SIG3="${c_dff_sig3}"; WORST_DFF_SIG3_CORNER="${ctag}"
      WORST_DFF_SIG3_MEAN="${c_dff_mean}"; WORST_DFF_SIG3_N="${c_dffr_n}"
    fi
    if [ -z "${DFF_MEAN_MIN}" ] || awk -v a="${DFF_MEAN_MIN}" -v b="${c_dff_mean}" 'BEGIN{exit !(b+0<a+0)}'; then
      DFF_MEAN_MIN="${c_dff_mean}"
    fi
    if [ -z "${DFF_MEAN_MAX}" ] || awk -v a="${DFF_MEAN_MAX}" -v b="${c_dff_mean}" 'BEGIN{exit !(b+0>a+0)}'; then
      DFF_MEAN_MAX="${c_dff_mean}"
    fi

    PERCORNER_ROWS="${PERCORNER_ROWS}  | ${ctag} | ${c_dcs_3s}% (n=${c_dcs_n}) | ${c_dc_3s}% | ${c_sw_3s} s (n=${c_sw_n}) | ${c_pfdq_3s} C | ${c_pfdt_3s} s (n=${c_pfdt_n}) | ${c_dff_sig3} s (mean ${c_dff_mean} s, n=${c_dffr_n}) |
"

    if awk -v a="${WORST_DCS_3S}" -v b="${c_dcs_3s}" 'BEGIN{exit !(b+0>a+0)}'; then
      WORST_DCS_MEAN="${c_dcs_m}"; WORST_DCS_SD="${c_dcs_s}"; WORST_DCS_N="${c_dcs_n}"; WORST_DCS_CORNER="${ctag}"
    fi
    if awk -v a="${WORST_DC_3S}" -v b="${c_dc_3s}" 'BEGIN{exit !(b+0>a+0)}'; then
      WORST_DC_SD="${c_dc_s}"; WORST_DC_N="${c_dc_n}"; WORST_DC_CORNER="${ctag}"
    fi
    # Terms 2/2a, 3 and 4 track WHICH corner binds them as well as the value
    # (issue #597). At 3 corners all four terms happened to bind at the same
    # point and the record could name it once; at ${NUM_CORNERS} they do not,
    # and a re-grading table that names a corner has to read it from the data
    # rather than have it written in by hand.
    if awk -v a="${WORST_SW_3S}" -v b="${c_sw_3s}" 'BEGIN{exit !(b+0>a+0)}'; then
      WORST_SW_CORNER="${ctag}"
    fi
    if awk -v a="${WORST_PFDQ_3S}" -v b="${c_pfdq_3s}" 'BEGIN{exit !(b+0>a+0)}'; then
      WORST_PFDQ_CORNER="${ctag}"
    fi
    if awk -v a="${WORST_PFDT_3S}" -v b="${c_pfdt_3s}" 'BEGIN{exit !(b+0>a+0)}'; then
      WORST_PFDT_CORNER="${ctag}"
    fi
    WORST_DCS_3S=$(awk -v a="${WORST_DCS_3S}" -v b="${c_dcs_3s}" 'BEGIN{print (a>b)?a:b}')
    WORST_DC_3S=$(awk -v a="${WORST_DC_3S}" -v b="${c_dc_3s}" 'BEGIN{print (a>b)?a:b}')
    WORST_SW_3S=$(awk -v a="${WORST_SW_3S}" -v b="${c_sw_3s}" 'BEGIN{print (a>b)?a:b}')
    WORST_PFDQ_3S=$(awk -v a="${WORST_PFDQ_3S}" -v b="${c_pfdq_3s}" 'BEGIN{print (a>b)?a:b}')
    WORST_PFDT_3S=$(awk -v a="${WORST_PFDT_3S}" -v b="${c_pfdt_3s}" 'BEGIN{print (a>b)?a:b}')
    WORST_DFF_3S=$(awk -v a="${WORST_DFF_3S}" -v b="${c_dff_3s}" 'BEGIN{print (a>b)?a:b}')
  done

  # Term 1's standard error of the MEAN at its binding (worst) corner, and the
  # raw budget margin expressed in units of that SE -- issue #482's
  # "re-measure or re-state term 1's margin" ask. This is the standard error
  # of the SAMPLE MEAN (sd/sqrt(n)), a lower bound on the uncertainty in
  # WORST_DCS_3S itself (which also carries the 3-sigma multiplier's own
  # estimation error) -- reported as the honest, conservative side of that
  # uncertainty, not a claim of exact precision.
  WORST_DCS_SE=$(awk -v s="${WORST_DCS_SD}" -v n="${WORST_DCS_N}" 'BEGIN{printf "%.6g", (n>0)? s/sqrt(n) : 0}')
  WORST_DC_SE=$(awk -v s="${WORST_DC_SD}" -v n="${WORST_DC_N}" 'BEGIN{printf "%.6g", (n>0)? s/sqrt(n) : 0}')
  WORST_DC_MARGIN_SE=$(awk -v m="${WORST_DCS_3S}" -v se="${WORST_DCS_SE}" -v b="${TERM1_BUDGET_PCT}" 'BEGIN{printf "%.4g", (se>0)? (b-m)/se : 0}')
  # Budget utilisation under each reading, so the record states both.
  TERM1_UTIL_SIGNED=$(awk -v m="${WORST_DCS_3S}" -v b="${TERM1_BUDGET_PCT}" 'BEGIN{printf "%.3g", 100*m/b}')
  TERM1_UTIL_FOLDED=$(awk -v m="${WORST_DC_3S}" -v b="${TERM1_BUDGET_PCT}" 'BEGIN{printf "%.3g", 100*m/b}')

  # The verdict on term 1 is taken on the SIGNED statistic (issue #487) -- the
  # conservative reading, and the one design/README.md's budget column header
  # actually describes.
  V1=$(verdict "${WORST_DCS_3S}" "${TERM1_BUDGET_PCT}")
  V2=$(verdict "${WORST_SW_3S}" 3e-9)
  V2A=$(verdict "${WORST_SW_3S}" 2e-9)
  V3=$(verdict "${WORST_PFDQ_3S}" 20e-15)
  V4=$(verdict "${WORST_PFDT_3S}" 3e-9)

  # Combined static phase offset at the PFD input: the charge-pump-side term 4
  # statistic PLUS the divider-retiming flop's mismatch-driven clk->Q dispersion
  # (issue #482's "does the flop need its own budget line" question). Both are
  # phase offsets referred to the same node, so they are additive there, and
  # term 4's +-3 ns envelope is the budget they have to share. Checking the SUM
  # is what gives the flop contribution a verdict without inventing a second
  # budget line for a quantity that is not an up/down mismatch term. Worst
  # corners are taken independently (the two sub-campaigns' worst corners need
  # not coincide), which makes this a conservative bound, not a per-die figure.
  DFF_PLUS_T4=$(awk -v a="${WORST_PFDT_3S}" -v b="${WORST_DFF_SIG3}" 'BEGIN{printf "%.6g", a+b}')
  V4C=$(verdict "${DFF_PLUS_T4}" 3e-9)
  DFF_T4_SHARE=$(awk -v a="${WORST_DFF_SIG3}" -v t="${DFF_PLUS_T4}" 'BEGIN{printf "%.3g", (t>0)? 100*a/t : 0}')
}

# Pooled one-liners to stdout. Term 1 prints BOTH of its statistics, each
# under its own name, so the console output cannot be misread the way the
# record's table was (issue #487).
print_stats_summary() {
  echo "DC term1 SIGNED worst-of-3 (verdict statistic), pooled: mean=${DC_S_MEAN}% sd=${DC_S_SD}% |mean|+3sigma=${DC_S_3S}% (n=${DC_N})"
  echo "DC term1 FOLDED |worst mismatch|, pooled:               mean=${DC_MEAN}% sd=${DC_SD}% mean(|x|)+3*sd(|x|)=${DC_3S}% (n=${DC_N})"
  echo "SW term2a wskew, pooled: mean=${SW_MEAN}s sd=${SW_SD}s |mean|+3sigma=${SW_3S}s (n=${SW_ROWS})"
  echo "PFD term3 qnet0, pooled: mean=${PFD_Q_MEAN}C sd=${PFD_Q_SD}C |mean|+3sigma=${PFD_Q_3S}C (n=${PFD_ROWS})"
  echo "PFD term4 t_offset, pooled: mean=${PFD_T_MEAN}s sd=${PFD_T_SD}s |mean|+3sigma=${PFD_T_3S}s (n=${PFD_ROWS})"
  echo "DFF tcq_r, pooled: mean=${DFF_R_MEAN}s sd=${DFF_R_SD}s |mean|+3sigma=${DFF_R_3S}s (n=${DFF_ROWS})"
  echo "DFF tcq_f, pooled: mean=${DFF_F_MEAN}s sd=${DFF_F_SD}s |mean|+3sigma=${DFF_F_3S}s (n=${DFF_ROWS})"
}

# --restat <record-id | corners dir>: re-derive this campaign's statistics
# from an ALREADY-COMMITTED corners/<record-id>/ CSV set and print them. No
# ngspice, no xschem, no netlist export -- it only reads committed evidence,
# so it is the way to check what the current reduction code makes of a past
# campaign's raw samples without paying for (or fabricating) a new run. It
# deliberately does NOT mint or touch a record: sim/ is append-only, and a
# record is minted by a real run, not by re-reading one.
restat() {
  local dir="${1:-}"
  [ -n "${dir}" ] || { echo "usage: run.sh --restat <record-id | corners dir>" >&2; exit 2; }
  [ -d "${dir}" ] || dir="${EXP}/corners/${dir}"
  [ -d "${dir}" ] || { echo "ERROR: no such corners directory: ${1}" >&2; exit 1; }
  OUT_DC="${dir}/mc_cp_dc.csv"
  OUT_SW="${dir}/mc_cp_switch.csv"
  OUT_PFD="${dir}/mc_pfd_cp.csv"
  OUT_DFF="${dir}/mc_dff_ctq.csv"
  local f
  for f in "${OUT_DC}" "${OUT_SW}" "${OUT_PFD}" "${OUT_DFF}"; do
    [ -f "${f}" ] || { echo "ERROR: ${f} missing -- not a complete campaign directory" >&2; exit 1; }
  done
  # Schema + corner-grid guard. The pre-#146 nominal-only record
  # (`20260731-212614-640560e`) predates the corner column entirely -- its dc
  # CSV is `seed,vctrl_v,...`, not `corner,seed,vctrl_v,...`. Without this
  # check every per-corner filter below matches nothing, every statistic comes
  # out of an empty sample as 0, and the summary happily prints an all-PASS
  # verdict derived from no data at all. Refuse instead: a diagnostic that
  # fabricates a PASS is worse than one that does not run.
  # `head -1` closes its read end after the first line, which can SIGPIPE an
  # upstream `grep` still writing on a large file; under `set -o pipefail`
  # that 141 would masquerade as this check's own failure. Scope the waiver
  # to just this pipeline rather than disabling pipefail script-wide.
  local got_hdr
  got_hdr=$(set +o pipefail; grep -v '^#' "${OUT_DC}" | head -1)
  [ "${got_hdr}" = "${DC_HEADER}" ] || {
    echo "ERROR: ${OUT_DC} has header '${got_hdr}'," >&2
    echo "       expected '${DC_HEADER}' -- this is not a corner-combined campaign" >&2
    echo "       (records before #146 are single-corner and have no corner column)." >&2
    exit 1
  }
  # The corner grid `--restat` reduces over is the one the COMMITTED CSV holds,
  # not this script's current `CORNER_POINTS` (issue #597). #597 widened
  # CORNER_POINTS from 3 points to 21, and the two older corner-combined records
  # (`20260817-135712-0e9cfc9`, `20260923-095854-1655e11`) hold only the 3 --
  # so reducing them against the current array would report every one of the 18
  # absent corners as a missing-rows error and refuse to run at all. That would
  # break a reproduction path DR-018, sim/CHARACTERIZATION.md and
  # spec/lib/check-mismatch-charge-derivation.sh all name by record id. Reading
  # the grid out of the data instead makes `--restat` correct for ANY committed
  # campaign of this schema, past or future, which is what a
  # committed-evidence-only diagnostic should be. The tag parse below is the
  # inverse of `<bundle>_<temp>c_<supply>v`: bundle names contain no underscore
  # (sim/README.md's five MOS bundles), so field 1 is the bundle and the
  # temperature's leading `-` survives in field 2.
  local restat_points restat_line
  restat_points=$(simenv_datarows "${OUT_DC}" | awk -F, '{print $1}' | awk '!seen[$0]++' \
    | awk -F_ '{ t=$2; sub(/c$/, "", t); v=$3; sub(/v$/, "", v); print $1, t, v }')
  [ -n "${restat_points}" ] || {
    echo "ERROR: ${OUT_DC} holds no data rows -- nothing to reduce" >&2
    exit 1
  }
  CORNER_POINTS=()
  while IFS= read -r restat_line; do
    [ -n "${restat_line}" ] && CORNER_POINTS+=("${restat_line}")
  done <<<"${restat_points}"
  NUM_CORNERS=${#CORNER_POINTS[@]}
  echo "mc-cp-mismatch --restat: ${NUM_CORNERS} corner(s) read from the committed CSV"
  local point pc pt pv ctag
  for point in "${CORNER_POINTS[@]}"; do
    read -r pc pt pv <<<"${point}"
    ctag="${pc}_${pt}c_${pv}v"
    # Round-trip guard on the parse above: re-assembling the tag from the three
    # parsed fields has to match a tag actually present, or the split was wrong
    # (a bundle name with an underscore in it, say) and every per-corner filter
    # below would silently match nothing.
    # `grep -q` exits at the first match, closing its read end before
    # `simenv_datarows`'s pipeline finishes writing -- a SIGPIPE race that
    # under `set -o pipefail` can turn a real match into a false "no rows"
    # error (see the header-check comment above). `-c` must read to EOF to
    # produce an accurate count, so it can't race-quit; discard the count and
    # keep the same 0-vs-nonzero exit status `grep -q` gave us.
    simenv_datarows "${OUT_DC}" | grep -c "^${ctag}," >/dev/null || {
      echo "ERROR: ${OUT_DC} has no rows for corner '${ctag}' -- the corner tag" >&2
      echo "       parse above did not round-trip; the CSV's corner column does" >&2
      echo "       not follow '<bundle>_<temp>c_<supply>v'." >&2
      exit 1
    }
  done
  # Per-corner sample counts are whatever the committed CSVs hold, not this
  # script's current N_* defaults -- re-derive the sw/pfd/dff ones so the
  # pooled "(n=...)" annotations above are honest about the data being read.
  N_SW=$(( $(simenv_datarows "${OUT_SW}" | wc -l) / NUM_CORNERS ))
  N_PFD=$(( $(simenv_datarows "${OUT_PFD}" | wc -l) / NUM_CORNERS ))
  N_DFF=$(( $(simenv_datarows "${OUT_DFF}" | wc -l) / NUM_CORNERS ))

  compute_term_stats

  echo "mc-cp-mismatch --restat: re-derived from ${dir}"
  echo "  (committed samples only -- no simulation was run, no record was minted)"
  echo
  print_stats_summary
  echo
  echo "Per-corner breakdown:"
  echo "  | Corner | Term 1 signed |mean|+3sigma | Term 1 folded mean(|x|)+3sd(|x|) | Term 2/2a |mean|+3sigma | Term 3 |mean|+3sigma | Term 4 |mean|+3sigma | DFF clk->Q mismatch 3sigma (and mean delay) |"
  printf '%s' "${PERCORNER_ROWS}"
  echo
  echo "Worst corner (binding on the verdict):"
  echo "  term 1 SIGNED |mean|+3sigma = ${WORST_DCS_3S}% at ${WORST_DCS_CORNER} (mean ${WORST_DCS_MEAN}%, sd ${WORST_DCS_SD}%, n=${WORST_DCS_N}, SE ${WORST_DCS_SE}%)"
  echo "  term 1 FOLDED mean(|x|)+3*sd(|x|) = ${WORST_DC_3S}% at ${WORST_DC_CORNER} (sd ${WORST_DC_SD}%, n=${WORST_DC_N}, SE ${WORST_DC_SE}%)"
  echo "  term 1 verdict vs +-${TERM1_BUDGET_PCT}% (DR-018): ${V1}  [signed uses ${TERM1_UTIL_SIGNED}% of budget, folded ${TERM1_UTIL_FOLDED}%; margin ${WORST_DC_MARGIN_SE} SE of the mean]"
  echo "  term 2 ${WORST_SW_3S} s: ${V2} / term 2a: ${V2A} / term 3 ${WORST_PFDQ_3S} C: ${V3} / term 4 ${WORST_PFDT_3S} s: ${V4}"
  echo "  term 4 + DFF clk->Q 3sigma = ${DFF_PLUS_T4} s vs +-3 ns: ${V4C}"
}

# --------------------------------------------------------------------------
# Entry points
# --------------------------------------------------------------------------
# SIM_RESUME=1 (see the top-level driver below): each --one-* invocation
# writes its (sub-campaign, corner, seed[, dphi]) sample to a per-invocation
# output file that is unique across the whole grid (the outer xargs loop
# names it `${WORK}/<stage>_<corner-tag>_<seed>.csv`) -- so a non-empty
# existing file at that exact path IS the completed sample, and can be
# trusted without re-running ngspice. Guard is a no-op (falls through to the
# normal run_*) unless SIM_RESUME=1, so a plain invocation is unaffected.
if [ "${SIM_RESUME:-0}" = "1" ] && [ "${SIM_FLEET_REPLAY:-0}" != "1" ]; then
  case "${1:-}" in
    --one-dc|--one-sw|--one-pfd|--one-dff)
      if [ -n "${3:-}" ] && [ -s "${3}" ]; then
        echo "mc-cp-mismatch: SIM_RESUME=1 -- ${3} already present, skipping" >&2
        exit 0
      fi
      ;;
  esac
fi
# Historical records resolve to their committed directory. Fleet records
# resolve to the checksum-verified archive for this command's lifetime.
if [[ "${1:-}" = --restat || "${1:-}" = --recheck-control ]]; then
  if [[ "${2:-}" =~ ^[0-9]{8}-[0-9]{6}-[a-f0-9]{7}$ ]] &&
     [ -f "${REPO}/manifests/artifacts/mc-cp-mismatch-$2.manifest.json" ]; then
    evidence_tmp=$(mktemp -d)
    trap 'rm -rf "${evidence_tmp}"' EXIT
    python3 "${HERE}/fleet_archive.py" restore "${evidence_tmp}" "$2"
    set -- "$1" "${evidence_tmp}"
  fi
fi
case "${1:-}" in
  --one-dc) shift; run_dc "$@"; exit 0 ;;
  --one-sw) shift; run_sw "$@"; exit 0 ;;
  --one-pfd) shift; run_pfd "$@"; exit 0 ;;
  --one-dff) shift; run_dff "$@"; exit 0 ;;
  --restat) shift; restat "$@"; exit 0 ;;
  # --recheck-control: the shared simenv_recheck_control (sim/lib/simenv.sh,
  # where the verdict/report machinery lives), given this script's usage name,
  # EXP root, report label and absent-artifact hint.
  --recheck-control) shift
    simenv_recheck_control "${1:-}" "${EXP}" "run.sh" "mc-cp-mismatch negative control" \
      "that campaign predates the committed
       negative control (#602) and has only its record's prose."
    exit 0 ;;
esac

# Tree state as the campaign STARTED, not as the record renders (#826). The
# minting heredocs below call simenv_env_block after this run has already
# written corners/<id>/ and netlist-snapshots/ artifacts, and those untracked
# files would make a mint-time `git status --porcelain` read "DIRTY" even
# from a fully committed starting tree -- which is exactly how every record
# this campaign minted before #826 came to say "DIRTY tree" despite the runs
# themselves starting clean. #826's re-qualification AC requires clean-tree
# provenance, so the state is captured HERE, before any artifact is written
# (the --one-* single-unit entries above exit before this point, so per-sample
# xargs children pay nothing), and handed to simenv_env_block through its
# SIMENV_GIT_STATE override. A genuinely dirty starting tree still reads
# DIRTY -- the override changes WHEN the sample is taken, never what it says.
SIMENV_GIT_STATE="$(simenv_git_state)"

simenv_require_tools
mkdir -p "${WORK}"

# Sample reductions must see the same cache bytes the archive verifies.
if [ "${SIM_FLEET_REPLAY:-0}" = 1 ]; then
  mkdir -p "${WORK}/batch"
  exec 9>"${WORK}/batch/transport.lock"
  flock 9
  # Replay the same frozen DUTs that compose hashed into each unit key.
  # Publishing verifies both DUTs against the measured units and snapshots.
  DUT_DFF="${WORK}/dut_dff.spice"
  for dut in "${NETLIST}" "${DUT_DFF}"; do
    [ -f "${dut}" ] || { echo "ERROR: missing composed DUT: ${dut}" >&2; exit 1; }
  done
  replay_simulator=$(python3 "${HERE}/fleet_batch.py" simulator "${WORK}/batch/control")
  simenv_ngspice_version() { printf '%s\n' "${replay_simulator}"; }
else
  echo "mc-cp-mismatch: exporting design/ via xschem ..."
  "${REPO}/design/netlist.sh" --top pfd_cp "${WORK}" >/dev/null
  [ -f "${NETLIST}" ] || { echo "ERROR: ${NETLIST} not produced" >&2; exit 1; }
  [ -f "${DFF_NETLIST_SRC}" ] || {
    echo "ERROR: ${DFF_NETLIST_SRC} missing -- run design/netlist.sh" >&2; exit 1
  }
  cat "${DFF_NETLIST_SRC}" "${DECK_DFF}" >"${DUT_DFF}"
fi

if [ "${1:-}" = "--check" ]; then
  tmpdir=$(mktemp -d)
  trap 'rm -rf "${tmpdir}"' EXIT
  echo "mc-cp-mismatch --check: 2 samples per sub-campaign at nominal (${CORNER}/${TEMP}C/${VDD}V)"
  for s in 1 2; do run_dc "${s}" "${tmpdir}/dc.csv"; done
  for s in 1 2; do run_sw "${s}" "${tmpdir}/sw.csv"; done
  for s in 1 2; do run_pfd "${s}" "${tmpdir}/pfd.csv"; done
  for s in 1 2; do run_dff "${s}" "${tmpdir}/dff.csv"; done
  echo "${DC_HEADER}"; cat "${tmpdir}/dc.csv"
  echo "${SW_HEADER}"; cat "${tmpdir}/sw.csv"
  echo "${PFD_HEADER}"; cat "${tmpdir}/pfd.csv"
  echo "${DFF_HEADER}"; cat "${tmpdir}/dff.csv"
  exit 0
fi

# The writer itself (raw-CSV assembly, per-run log archiving, the provenance
# block, the header line and the sort that fix the artifact's byte layout)
# lives in sim/lib/simenv.sh as simenv_emit_control_evidence -- shared with
# the vco-tuning-range mismatch campaign so the artifact's format contract
# cannot drift between them. Only this campaign's provenance strings and its
# own control_campaign differ; both are expanded here, at the call sites.

# Retrieve store-backed records by id with the same --restat and
# --recheck-control commands used for historical corners directories.
record_evidence_dir() {
  if [ "${SIM_FLEET_REPLAY:-0}" = 1 ]; then
    echo "${WORK}/evidence/$1"
  else
    echo "${EXP}/corners/$1"
  fi
}

finalize_evidence() {
  local grid="$1"
  FLEET_PROVENANCE=""
  if [ "${SIM_FLEET_REPLAY:-0}" = 1 ]; then
    FLEET_PROVENANCE=$(python3 "${HERE}/fleet_archive.py" publish "${CORNERSDIR}" "${grid}" "${RID}")
    EVIDENCE_LINK="manifests/artifacts/mc-cp-mismatch-${RID}.manifest.json"
  else
    if [ "${grid}" != control ]; then
      python3 "${HERE}/fleet_archive.py" local-logs "${CORNERSDIR}"
    fi
    EVIDENCE_LINK="sim/mc-cp-mismatch/corners/${RID}/"
  fi
}

if [ "${1:-}" = "--control" ]; then
  # Standalone negative control: the three legs, every (stage, corner), minted
  # as its own record so the control is citable and re-checkable on its own
  # without re-running (or waiting for) a full sample campaign. #602.
  RID=$(simenv_record_id)
  SNAPDIR="${EXP}/netlist-snapshots"
  CORNERSDIR="$(record_evidence_dir "${RID}")"
  RECORDSDIR="${EXP}/records"
  mkdir -p "${SNAPDIR}" "${CORNERSDIR}" "${RECORDSDIR}"
  cp "${NETLIST}" "${SNAPDIR}/${RID}-cppfd.spice"
  cp "${DUT_DFF}" "${SNAPDIR}/${RID}-dff.spice"
  SHA_CPPFD=$(simenv_sha256 "${SNAPDIR}/${RID}-cppfd.spice")
  SHA_DFF=$(simenv_sha256 "${SNAPDIR}/${RID}-dff.spice")

  echo "mc-cp-mismatch --control: ${NUM_CORNERS} corners x ${#CONTROL_STAGES[@]} stages x 5 runs"
  simenv_emit_control_evidence "${CORNERSDIR}" "${WORK}" \
    "mc-cp-mismatch (negative control)" "${RID}" \
    "design/cp.sch + design/pfd_cp.sch (xschem export), design/netlist/dff_tg_3v3.spice" \
    "${NUM_CORNERS} corners x ${#CONTROL_STAGES[@]} stages x 5 runs (seeds ${CONTROL_SEED_A}/${CONTROL_SEED_B}, sw_stat_mismatch 1 and 0)" \
    "${CONTROL_SWITCHES_NOTE}" \
    control_campaign \
    "$(( NUM_CORNERS * ${#CONTROL_STAGES[@]} * 5 ))" "${SIM_FLEET_REPLAY:-0}"
  CONTROL_CSV="${CORNERSDIR}/negative_control.csv"
  CONTROL_ROWS="$(simenv_control_md_rows "${CONTROL_CSV}")"
  CONTROL_RC=0
  simenv_control_report "${CONTROL_CSV}" "mc-cp-mismatch negative control" || CONTROL_RC=$?
  if [ "${CONTROL_RC}" -eq 0 ]; then
    CONTROL_VERDICT="PASS"
  else
    CONTROL_VERDICT="FAIL"
  fi

  finalize_evidence control
  RECORD="${RECORDSDIR}/${RID}.md"
  cat >"${RECORD}" <<EOF
# Record ${RID}

- **Record ID**: ${RID}
- **Claim**: a design-input claim, and the one this campaign previously made
  in prose only -- are \`sim/mc-cp-mismatch\`'s Monte Carlo draws
  DETERMINISTIC in \`.option rndseed\`, and are they GATED BY
  \`sw_stat_mismatch\` rather than by the seed? This is T1/bronze checklist
  item 6's "deterministic negative control" sub-criterion (#127), for this
  campaign, as committed and re-checkable evidence instead of a sentence
  (#602). It reports no mismatch statistic and moves no budget verdict: the
  numbers checked against \`design/README.md\`'s "Up/down mismatch budget" table
  stay in the sample records. **The execution this control verifies is its
  own**: the five runs per (stage, corner) archived with this record, on the
  PDK and simulator identified in Environment provenance. It is not a
  re-run of an earlier record's samples, and does not by itself validate
  measurements made on another simulator or PDK. A sample record that reuses
  these run logs says so itself. The verdicts can be re-derived by a reader
  from \`negative_control.csv\`
  (\`./run.sh --recheck-control ${RID}\`, no simulator required).
- **Model-capability gate**: this record IS the gate, re-derived rather than
  cited. \`sim/mc-cp-mismatch/records/20260731-212614-640560e.md\` established
  the underlying finding (\`nfet_03v3_dss\`/\`pfet_03v3_dss\` carry
  \`mis_vth = agauss(0, var_vth, 1)\` / \`mis_k = agauss(0, var_k, 1)\`,
  independent per instance, gated by \`sw_stat_mismatch\`, and \`.option
  rndseed=N\` -- not \`set rndseed=N\` inside \`.control\` -- is what makes
  the draws reproducible, because they are evaluated once at netlist PARSE
  time). Every (stage, corner) below re-establishes it from raw bytes.
- **Netlist provenance**:
  - \`cp\`/\`pfd_cp\`: schematic (\`design/cp.sch\`, \`design/pfd_cp.sch\` and
    the cells below them) exported by \`design/netlist.sh --top pfd_cp\` ->
    \`sim/mc-cp-mismatch/netlist-snapshots/${RID}-cppfd.spice\`, SHA-256
    \`${SHA_CPPFD}\`
  - \`dff_tg_3v3\` (divider-retiming flop): committed export
    \`design/netlist/dff_tg_3v3.spice\`, frozen together with
    \`tb_mc_dff_ctq.sp\` into
    \`sim/mc-cp-mismatch/netlist-snapshots/${RID}-dff.spice\`, SHA-256
    \`${SHA_DFF}\`
  - Testbench decks are this campaign's own four, unmodified
    (\`tb_mc_cp_dc.sp\`, \`tb_mc_cp_switch.sp\`, \`tb_mc_pfd_cp.sp\`,
    \`tb_mc_dff_ctq.sp\`). The control deliberately reuses the PRODUCTION
    decks and the production readout rather than a simpler purpose-built one:
    a control that exercised a different deck would not be a control for
    these samples.
- **Environment provenance**:
$(simenv_env_block "$(simenv_xschem_version) (batch netlist export of
    \`design/\` via \`design/netlist.sh\`; the cp/pfd_cp DUT is a schematic
    export, dff_tg_3v3 is design/netlist/'s committed export)" \
  "\`design.ngspice\` included first; this record runs each (stage, corner)
    at BOTH \`sw_stat_mismatch = 1\` (the campaign's own override) and
    \`sw_stat_mismatch = 0\` (design.ngspice's default) -- comparing the two
    is the measurement. \`sw_stat_global\` stays 0 throughout, with
    \`.option rndseed\` set per run" "${FLEET_PROVENANCE}")
- **Corner matrix run**: a ${NUM_CORNERS}-point corner grid, the
  \`CORNER_POINTS\` array \`run.sh\` held for this run, listed exactly so this
  field cannot drift from what ran:

${CORNER_LIST_MD}
  Passive corner sections (\`res_*\`, \`mimcap_*\`, \`moscap_*\`) N/A -- the DUTs are
  \`nfet_03v3\`/\`pfet_03v3\` only.
  **Justification** (sim/README.md's "Default corner matrix" rule requires one
  for any subset): ${GRID_JUSTIFICATION_MD}
- **Methodology / criteria / limitations**:
  - **Five runs per (stage, corner)**, three legs derived from them. See
    \`sim/lib/simenv.sh\`'s "Monte Carlo negative control" section for the
    schema; in short: \`repeat\` (\`sw_stat_mismatch=1\`, seed
    ${CONTROL_SEED_A}, run twice) must be identical; \`vary\`
    (\`sw_stat_mismatch=1\`, seed ${CONTROL_SEED_A} vs ${CONTROL_SEED_B}) must
    DIFFER; \`gate\` (\`sw_stat_mismatch=0\`, seed ${CONTROL_SEED_A} vs
    ${CONTROL_SEED_B}) must be identical.
  - **The \`vary\` leg is new, and it is what makes the other two mean
    anything.** The prose control this record replaces asserted only that
    same-seed runs match and that \`sw_stat_mismatch=0\` runs are
    seed-independent. Both statements are equally true of a measurement that
    is insensitive to everything, including to the mismatch draw the campaign
    exists to sample. \`vary\` excludes that reading by requiring the seed to
    visibly move the result while mismatch is ON.
  - **Compared as TEXT, not within a tolerance.** The values compared are the
    exact strings each deck's \`echo\`/\`.meas\` line emitted. A tolerance
    would let a draw that had started to drift keep passing, which is the
    failure this leg exists to catch.
  - **Scalars compared are the production ones**: \`dc\` -> \`iup\`/\`idn\`
    at all three Vctrl points; \`sw\` -> all seven \`MCSW\` fields including
    \`wskew\`; \`pfd\` -> \`qnet\` at \`dphi=0\` (one dphi point: the control
    is about the draw, not about the three-point detector-gain reduction);
    \`dff\` -> \`tcq_r\`/\`tcq_f\`.
  - **What this record does NOT establish**: that the campaign's sample COUNT
    is adequate, or that this ${NUM_CORNERS}-of-45 corner grid is (item 6's
    sub-criterion (d), tracked as #597). A control validates that the samples
    are what they claim to be; it says nothing about how many of them there
    are.
  - **Read the CSV's \`sw_stat_mismatch\` COLUMN, not its \`# switches:\`
    header line.** This artifact deliberately runs BOTH switch values, so no
    single header sentence can state its switches (#601's fifth
    \`simenv_provenance\` argument says as much, in prose, for exactly this
    reason); the authoritative, per-run value is column 4 of every data row.
    A record minted before this note was wired (see the erratum in this
    file's header comment) shipped the unconditional design.ngspice-default
    header instead.
- **Statistical convention**: N/A as a distribution claim -- this record
  reports no mean, sigma or \`|mean|+3sigma\` and samples no distribution. The
  switch settings ARE the measurement: \`sw_stat_global = 0\` throughout,
  \`sw_stat_mismatch\` taking both 1 and 0, seeds ${CONTROL_SEED_A} and
  ${CONTROL_SEED_B} passed via \`.option rndseed\`. Every run's raw log is
  archived with this record, named by its full
  (stage, corner, run-tag) tag.
- **Result -- ${CONTROL_VERDICT}**, per (stage, corner):

  | Stage | Corner | \`repeat\` same seed -> identical | \`vary\` other seed -> differs | \`gate\` mismatch=0 -> seed-independent | Metrics that varied |
  |---|---|---|---|---|---|
${CONTROL_ROWS}

  Re-derive this table from the recorded bytes, with no simulator and no
  PDK, via \`sim/mc-cp-mismatch/testbench/run.sh --recheck-control ${RID}\`.
  That command exits non-zero if any leg fails, so the control is a gate and
  not only a description.
- **Links**:
  - Testbenches: \`sim/mc-cp-mismatch/testbench/tb_mc_cp_dc.sp\`,
    \`tb_mc_cp_switch.sp\`, \`tb_mc_pfd_cp.sp\`, \`tb_mc_dff_ctq.sp\`,
    \`run.sh\` (\`--control\` / \`--recheck-control\`)
  - Design: \`design/cp.sch\`, \`design/cp_dumpbuf.sch\`, \`design/pfd_cp.sch\`,
    \`design/pfd.sch\`, \`design/dff_tg_3v3.sch\`
  - Netlist snapshots:
    \`sim/mc-cp-mismatch/netlist-snapshots/${RID}-cppfd.spice\`,
    \`sim/mc-cp-mismatch/netlist-snapshots/${RID}-dff.spice\`
  - Raw logs and CSVs: \`${EVIDENCE_LINK}\`
  - Extracted metrics: \`negative_control.csv\`
  - Grid reference (sample record):
    ${SAMPLE_RECORD_MD}
  - Sibling campaign's own control (same three legs, same schema):
    \`sim/vco-tuning-range/records/\`
- **Timestamp / author**: $(date -u +%Y-%m-%dT%H:%M:%SZ), agent-builder (issue ${SIM_AUTHOR_ISSUE:-#602})
$(simenv_supersedes_field "${SIM_SUPERSEDES:-}")
EOF
  echo "mc-cp-mismatch: wrote ${RECORD}"
  echo "mc-cp-mismatch: wrote ${CONTROL_CSV}"
  exit "${CONTROL_RC}"
fi

echo "mc-cp-mismatch: N_DC=${N_DC} N_SW=${N_SW} N_PFD=${N_PFD} N_DFF=${N_DFF} PER CORNER x ${NUM_CORNERS} corners, $(simenv_jobs) parallel jobs"
# Refuse a multi-unit local grid on a batch-backend host (#740). Under
# SIM_FLEET_REPLAY=1 no engine runs here at all (every unit's log was produced
# on the fleet and is consumed from ${WORK}), so the refusal does not apply.
if [ "${SIM_FLEET_REPLAY:-0}" != "1" ]; then
  simenv_guard_local_grid "$(( (N_DC + N_SW + N_PFD + N_DFF) * NUM_CORNERS ))" "mc-cp-mismatch" || exit $?
fi

# SIM_RESUME=1 skips the usual clean-slate wipe below AND (via each per-sample
# xargs entry's own existing-output check, see the `[ -s "$3" ]` guard added
# to the --one-* case below) re-running any (sub-campaign, corner, seed)
# combination whose output file already exists from a prior, interrupted
# invocation of this same script. Added during #146's own build: this shared
# host was observed to sometimes terminate a long-running background
# invocation of this script outright (killed process tree, not a script-level
# error) well before a full corner grid could complete -- with SIM_RESUME=1,
# re-running `./run.sh` after such a kill picks up only the missing samples
# rather than repeating (and re-paying the wall-clock cost of) everything
# already on disk. Off by default so a normal invocation is always a clean,
# from-scratch campaign, matching every other campaign in this repo.
if [ "${SIM_RESUME:-0}" != "1" ] || [ "${SIM_FLEET_REPLAY:-0}" = "1" ]; then
  rm -f "${WORK}"/dc_*.csv "${WORK}"/sw_*.csv "${WORK}"/pfd_*.csv "${WORK}"/dff_*.csv
else
  echo "mc-cp-mismatch: SIM_RESUME=1 -- keeping any already-completed per-sample CSVs from a prior run"
fi

for point in "${CORNER_POINTS[@]}"; do
  read -r pc pt pv <<<"${point}"
  ctag="${pc}_${pt}c_${pv}v"
  echo "mc-cp-mismatch: corner ${ctag} ..."
  seeds_to_run dc "${ctag}" "${N_DC}" | xargs -P "$(simenv_jobs)" -I{} \
    env SIM_CORNER="${pc}" SIM_TEMP="${pt}" SIM_VDD="${pv}" \
    "${BASH:-/bin/bash}" -c "\"${HERE}/run.sh\" --one-dc {} \"${WORK}/dc_${ctag}_{}.csv\""
  seeds_to_run sw "${ctag}" "${N_SW}" | xargs -P "$(simenv_jobs)" -I{} \
    env SIM_CORNER="${pc}" SIM_TEMP="${pt}" SIM_VDD="${pv}" \
    "${BASH:-/bin/bash}" -c "\"${HERE}/run.sh\" --one-sw {} \"${WORK}/sw_${ctag}_{}.csv\""
  seeds_to_run pfd "${ctag}" "${N_PFD}" | xargs -P "$(simenv_jobs)" -I{} \
    env SIM_CORNER="${pc}" SIM_TEMP="${pt}" SIM_VDD="${pv}" \
    "${BASH:-/bin/bash}" -c "\"${HERE}/run.sh\" --one-pfd {} \"${WORK}/pfd_${ctag}_{}.csv\""
  seeds_to_run dff "${ctag}" "${N_DFF}" | xargs -P "$(simenv_jobs)" -I{} \
    env SIM_CORNER="${pc}" SIM_TEMP="${pt}" SIM_VDD="${pv}" \
    "${BASH:-/bin/bash}" -c "\"${HERE}/run.sh\" --one-dff {} \"${WORK}/dff_${ctag}_{}.csv\""
done

# The aggregate files below are named `<stage>_all.csv`, which MATCHES the
# `<stage>_*.csv` per-sample glob they are built from. On a from-scratch run
# that is harmless (the clean-slate wipe above removed them before the glob is
# expanded), but on a SIM_RESUME=1 re-run after a run that already COMPLETED,
# the previous aggregate is still on disk and would be concatenated into its
# own successor -- doubling every row and tripping the row-count assertions
# below with a count exactly 2x the expected one. Remove them explicitly so
# the resume path is correct regardless of how the previous run ended
# (issue #482, which re-minted a record from an already-complete work dir).
rm -f "${WORK}"/dc_all.csv "${WORK}"/sw_all.csv "${WORK}"/pfd_all.csv "${WORK}"/dff_all.csv
cat "${WORK}"/dc_*.csv | sort -t, -k1,1 -k2,2n >"${WORK}/dc_all.csv"
cat "${WORK}"/sw_*.csv | sort -t, -k1,1 -k2,2n >"${WORK}/sw_all.csv"
cat "${WORK}"/pfd_*.csv | sort -t, -k1,1 -k2,2n >"${WORK}/pfd_all.csv"
cat "${WORK}"/dff_*.csv | sort -t, -k1,1 -k2,2n >"${WORK}/dff_all.csv"

GOT_DC=$(wc -l <"${WORK}/dc_all.csv" | tr -d ' ')
GOT_SW=$(wc -l <"${WORK}/sw_all.csv" | tr -d ' ')
GOT_PFD=$(wc -l <"${WORK}/pfd_all.csv" | tr -d ' ')
GOT_DFF=$(wc -l <"${WORK}/dff_all.csv" | tr -d ' ')
EXCLUDED_DC=$(( $(excluded_rows dc) * 3 )); EXCLUDED_SW=$(excluded_rows sw)
EXCLUDED_PFD=$(excluded_rows pfd); EXCLUDED_DFF=$(excluded_rows dff)
[ "${GOT_DC}" -eq $(( N_DC * 3 * NUM_CORNERS - EXCLUDED_DC )) ] || { echo "ERROR: expected $(( N_DC * 3 * NUM_CORNERS - EXCLUDED_DC )) dc rows, got ${GOT_DC}" >&2; exit 1; }
[ "${GOT_SW}" -eq $(( N_SW * NUM_CORNERS - EXCLUDED_SW )) ] || { echo "ERROR: expected $(( N_SW * NUM_CORNERS - EXCLUDED_SW )) sw rows, got ${GOT_SW}" >&2; exit 1; }
[ "${GOT_PFD}" -eq $(( N_PFD * NUM_CORNERS - EXCLUDED_PFD )) ] || { echo "ERROR: expected $(( N_PFD * NUM_CORNERS - EXCLUDED_PFD )) pfd rows, got ${GOT_PFD}" >&2; exit 1; }
[ "${GOT_DFF}" -eq $(( N_DFF * NUM_CORNERS - EXCLUDED_DFF )) ] || { echo "ERROR: expected $(( N_DFF * NUM_CORNERS - EXCLUDED_DFF )) dff rows, got ${GOT_DFF}" >&2; exit 1; }

# --------------------------------------------------------------------------
# Mint the evidence record.
# --------------------------------------------------------------------------
RID=$(simenv_record_id)
SNAPDIR="${EXP}/netlist-snapshots"
CORNERSDIR="$(record_evidence_dir "${RID}")"
RECORDSDIR="${EXP}/records"
mkdir -p "${SNAPDIR}" "${CORNERSDIR}" "${RECORDSDIR}"

cp "${NETLIST}" "${SNAPDIR}/${RID}-cppfd.spice"
cp "${DUT_DFF}" "${SNAPDIR}/${RID}-dff.spice"
SHA_CPPFD=$(simenv_sha256 "${SNAPDIR}/${RID}-cppfd.spice")
SHA_DFF=$(simenv_sha256 "${SNAPDIR}/${RID}-dff.spice")

OUT_DC="${CORNERSDIR}/mc_cp_dc.csv"
OUT_SW="${CORNERSDIR}/mc_cp_switch.csv"
OUT_PFD="${CORNERSDIR}/mc_pfd_cp.csv"
OUT_DFF="${CORNERSDIR}/mc_dff_ctq.csv"
{
  simenv_provenance "mc-cp-mismatch (errored draws)" "${RID}" "design/pfd_cp.sch (xschem export)" \
    "${NUM_CORNERS} corners, draws whose transient did not converge" "${SWITCHES_NOTE}"
  echo "corner,seed,stage"
  excluded_list | awk '{ printf "%s,%d,%s\n", $2, $3, $1 }'
} >"${CORNERSDIR}/mc_cp_errored.csv"
{
  simenv_provenance "mc-cp-mismatch (dc)" "${RID}" "design/cp.sch (xschem export)" \
    "${NUM_CORNERS} corners x N=${N_DC} mismatch samples/corner" "${SWITCHES_NOTE}"
  echo "${DC_HEADER}"; cat "${WORK}/dc_all.csv"
} >"${OUT_DC}"
{
  simenv_provenance "mc-cp-mismatch (switch)" "${RID}" "design/cp.sch (xschem export)" \
    "${NUM_CORNERS} corners, Vctrl=${VCTRL_MID}, N=${N_SW} mismatch samples/corner" "${SWITCHES_NOTE}"
  echo "${SW_HEADER}"; cat "${WORK}/sw_all.csv"
} >"${OUT_SW}"
{
  simenv_provenance "mc-cp-mismatch (pfd_cp)" "${RID}" "design/pfd_cp.sch (xschem export)" \
    "${NUM_CORNERS} corners, dphi={-1n,0,+1n}, N=${N_PFD} mismatch samples/corner" "${SWITCHES_NOTE}"
  echo "${PFD_HEADER}"; cat "${WORK}/pfd_all.csv"
} >"${OUT_PFD}"
{
  simenv_provenance "mc-cp-mismatch (dff clk->Q)" "${RID}" "design/dff_tg_3v3.sch (committed netlist)" \
    "${NUM_CORNERS} corners, N=${N_DFF} mismatch samples/corner x 2 (rise+fall)" "${SWITCHES_NOTE}"
  echo "${DFF_HEADER}"; cat "${WORK}/dff_all.csv"
} >"${OUT_DFF}"

# --------------------------------------------------------------------------
# Negative control, run and committed alongside the samples it validates
# (#602). Before this, the control existed as a sentence in the record's
# Methodology field describing a manual re-check nobody could re-run; it is
# now ~4 minutes of the campaign's own wall clock and its verdict is derived
# from the committed CSV below, not asserted in prose.
# --------------------------------------------------------------------------
echo "mc-cp-mismatch: negative control (${NUM_CORNERS} corners x ${#CONTROL_STAGES[@]} stages x 5 runs) ..."
simenv_emit_control_evidence "${CORNERSDIR}" "${WORK}" \
  "mc-cp-mismatch (negative control)" "${RID}" \
  "design/cp.sch + design/pfd_cp.sch (xschem export), design/netlist/dff_tg_3v3.spice" \
  "${NUM_CORNERS} corners x ${#CONTROL_STAGES[@]} stages x 5 runs (seeds ${CONTROL_SEED_A}/${CONTROL_SEED_B}, sw_stat_mismatch 1 and 0)" \
  "${CONTROL_SWITCHES_NOTE}" \
  control_campaign \
  "$(( NUM_CORNERS * ${#CONTROL_STAGES[@]} * 5 ))" "${SIM_FLEET_REPLAY:-0}"
CONTROL_CSV="${CORNERSDIR}/negative_control.csv"
CONTROL_ROWS="$(simenv_control_md_rows "${CONTROL_CSV}")"
CONTROL_RC=0
simenv_control_report "${CONTROL_CSV}" "mc-cp-mismatch negative control" || CONTROL_RC=$?
if [ "${CONTROL_RC}" -eq 0 ]; then
  CONTROL_VERDICT="PASS"
else
  CONTROL_VERDICT="FAIL"
fi

# --------------------------------------------------------------------------
# Statistics + verdicts, from the just-written CSVs so the record text cannot
# drift from the data. Both helpers are defined near the top of this file so
# that `--restat` can reuse them against an already-committed campaign; see
# the "WHICH statistic" note there for term 1's signed-vs-folded pair
# (issue #487).
# --------------------------------------------------------------------------
compute_term_stats
print_stats_summary

# Term 1 exceedance note. design/README.md is explicit that if this campaign's
# statistics do not fit inside the stated budget, "the resolution is a decision
# record, not a quiet widening here" -- so a FAIL is reported as a FAIL, with
# the margin expressed in standard errors so a reader can tell an exceedance
# from sampling noise, and the required next step named. Emitted conditionally
# so a passing run's record is not cluttered with a hypothetical.
if [ "${V1}" = "FAIL" ]; then
  TERM1_NOTE="
  **Term 1 EXCEEDS its stated budget at the binding corner, and this record
  does not widen the budget to absorb it.** At \`N_DC=${N_DC}\`/corner the
  worst-corner term-1 statistic (signed \`|mean|+3sigma\`, issue #487) is
  ${WORST_DCS_3S}% against design/README.md's
  stated +-${TERM1_BUDGET_PCT}% (DR-018), i.e. the budget line sits $(awk -v x="${WORST_DC_MARGIN_SE}" 'BEGIN{printf "%.4g", (x<0?-x:x)}') standard errors of the mean BELOW the
  measured statistic (sd ${WORST_DCS_SD}%, n=${WORST_DCS_N}, SE ${WORST_DCS_SE}%)
  -- an exceedance, not a coin-flip. design/README.md's own rule for this case
  is explicit -- \"If #15's statistics or #10's spur analysis show these values
  do not buy the spur/jitter performance the ratified spec asks for, the
  resolution is a decision record superseding this budget -- not a quiet
  relaxation here\" -- so the budget column is left exactly as it stands and
  the resolution is deferred to a NEW decision record. DR-018 already spent
  the widening argument once (12% -> ${TERM1_BUDGET_PCT}%, derived from the
  ratified <= -55 dBc reference-spur line, which it leaves only ~1.6 dB of
  derived margin); a second widening needs a mechanism this campaign has not
  measured, not a repeat of that reasoning.
"
else
  TERM1_NOTE="
  **Term 1 fits, against the budget DR-018 derived rather than the +-12% that
  preceded it.** At \`N_DC=${N_DC}\`/corner the worst-corner term-1 statistic
  (signed \`|mean|+3sigma\`, issue #487) is ${WORST_DCS_3S}% against
  +-${TERM1_BUDGET_PCT}% (sd ${WORST_DCS_SD}%, n=${WORST_DCS_N},
  SE ${WORST_DCS_SE}%), i.e. the budget line sits
  ${WORST_DC_MARGIN_SE} standard errors of the mean ABOVE the measured
  statistic, and the measurement uses ${TERM1_UTIL_SIGNED}% of the budget.
"
fi

# The draws nonconverged-units.txt leaves out, stated in the record with the
# n each affected (stage, corner) still holds; empty when the file is empty.
EXCLUDED_MD=""
EXCLUDED_LIST=""
while read -r __stage __ctag __seed; do
  [ -n "${__stage}" ] || continue
  case "${__stage}" in dc) __n=${N_DC} ;; sw) __n=${N_SW} ;; pfd) __n=${N_PFD} ;; *) __n=${N_DFF} ;; esac
  __n=$(( __n - $(excluded_seeds "${__stage}" "${__ctag}" | wc -l) ))
  EXCLUDED_LIST="${EXCLUDED_LIST}\`${__stage}\` at \`${__ctag}\` seed ${__seed} (n=${__n}), "
done < <(excluded_list)
if [ -n "${EXCLUDED_LIST}" ]; then
  EXCLUDED_LIST="${EXCLUDED_LIST%, }"
  EXCLUDED_MD="  **Errored draws.** These draws were run and their transient did not
  converge (attempts allowed by
  \`sim/mc-cp-mismatch/testbench/nonconverged-units.txt\`). They carry no
  value: \`mc_cp_errored.csv\` lists them, the archive holds each failed
  attempt's log and receipt, and the yield evidence counts them as errored.
  Affected (stage, corner) and the usable draws: ${EXCLUDED_LIST}.
"
fi
SAMPLE_COMPARISON_MD=$(sample_comparison)
case "$(grid_key "${CORNER_POINTS[@]}")" in
  "${DEFAULT_GRID_KEY}")
    SAMPLE_GRID_NOTE="The grid covers nominal plus the 20 vertices of the five MOS bundles
  crossed with the two temperature and two supply extremes. This samples
  the mixed bundles and both temperature/supply diagonals. Interior points
  can bind if dispersion is non-monotonic between the measured vertices." ;;
  "$(grid_key "typical 27 3.30")")
    SAMPLE_GRID_NOTE="This nominal-only distribution measures mismatch at the design operating
  point. Temperature, supply and MOS bundle are fixed throughout." ;;
  *)
    SAMPLE_GRID_NOTE="The budget verdicts cover only the points listed above." ;;
esac
if [ "${NUM_CORNERS}" -eq 1 ]; then
  finalize_evidence nominal
else
  finalize_evidence full
fi
RECORD="${RECORDSDIR}/${RID}.md"
cat >"${RECORD}" <<EOF
# Record ${RID}

- **Record ID**: ${RID}
- **Claim**: Check the statistical contribution of device mismatch to terms
  1, 2/2a, 3 and 4 of design/README.md's "Up/down mismatch budget" over the
  measured grid, and quantify the divider-retiming flop's clk->Q dispersion.
  Term 1 measures ${WORST_DCS_3S}% at \`${WORST_DCS_CORNER}\` against
  +-${TERM1_BUDGET_PCT}% (verdict **${V1}**).
- **Model-capability gate**: unchanged from the nominal-only record -- see
  \`sim/mc-cp-mismatch/records/20260731-212614-640560e.md\`'s "Model-capability
  gate" and "What did NOT work" notes for the full \`agauss()\`/parse-time-seed
  finding this campaign continues to rely on (\`nfet_03v3_dss\`/
  \`pfet_03v3_dss\` carry \`mis_vth = agauss(0, var_vth, 1)\` /
  \`mis_k = agauss(0, var_k, 1)\`, independent per instance, gated by
  \`sw_stat_mismatch\`, and \`.option rndseed=N\` -- not \`set rndseed=N\`
  inside \`.control\` -- is what makes the draws reproducible because they are
  evaluated once at netlist PARSE time). That reproducibility claim is
  HOST-SCOPED: same host, same build, same seed -> same draw; a different
  host is an independent replicate, not a reproduction of the same sample --
  see sim/README.md's "Statistical convention" field. This record does not
  take that finding on the earlier record's word: it re-derives it at EVERY
  (stage, corner) sampled here. See the negative-control table and its source,
  \`negative_control.csv\`.
- **Netlist provenance**:
  - \`cp\`/\`pfd_cp\`: schematic (\`design/cp.sch\`, \`design/pfd_cp.sch\` and
    the cells below them) exported by \`design/netlist.sh --top pfd_cp\` ->
    \`sim/mc-cp-mismatch/netlist-snapshots/${RID}-cppfd.spice\`, SHA-256
    \`${SHA_CPPFD}\`
  - \`dff_tg_3v3\` (divider-retiming flop): committed export
    \`design/netlist/dff_tg_3v3.spice\`, frozen together with
    \`tb_mc_dff_ctq.sp\` into
    \`sim/mc-cp-mismatch/netlist-snapshots/${RID}-dff.spice\`, SHA-256
    \`${SHA_DFF}\`
  - Testbench decks contain stimulus, measurement and the
    \`sw_stat_mismatch\`/\`rndseed\` overrides only -- no hand-transcribed
    copy of the design. Unchanged from the nominal-only record; only
    \`run.sh\`'s corner-loop and per-invocation \`CORNER\`/\`TEMP\`/\`VDD\`
    plumbing changed for #146.
- **Environment provenance**:
$(simenv_env_block "$(simenv_xschem_version) (batch netlist export of
    \`design/\` via \`design/netlist.sh\`; the cp/pfd_cp DUT is a schematic
    export, dff_tg_3v3 is design/netlist/'s committed export)" \
  "\`design.ngspice\` included first; this campaign explicitly OVERRIDES its
    default \`sw_stat_mismatch = 0\` to \`sw_stat_mismatch = 1\` for every run
    (\`sw_stat_global\` stays at the design.ngspice default 0 -- mismatch
    only, global process variation off, exactly sim/README.md's worked
    distribution example), with \`.option rndseed\` set per sample (see the
    Statistical convention field)" "${FLEET_PROVENANCE}")
- **Corner matrix run**: ${NUM_CORNERS}-point subset of \`sim/README.md\`'s
  45-point default grid, combined with Monte Carlo sampling at each point.
  The points, listed exactly as \`run.sh\`'s \`CORNER_POINTS\` array holds them
  so this field cannot drift from what ran:

${CORNER_LIST_MD}
  ${SAMPLE_GRID_NOTE}
- **Methodology / criteria / limitations**:
  - **dc** (term 1): \`alter\`+\`op\` at Vctrl = 0.9/1.65/2.4 V, \`N_DC=${N_DC}\`
    single-instance invocations PER CORNER (\`$(( N_DC * NUM_CORNERS ))\` total),
    one \`.option rndseed\` per sample. The per-sample reduction is the
    WORST-MAGNITUDE of the 3 Vctrl points, matching \`cp-compliance\`'s own
    "worst point in window" convention for term 1.
  - **Which statistic term 1 is reported as (issue #487)**: the selection
    above is by MAGNITUDE, but the statistic formed from the selected samples
    is now the SIGNED \`|mean| + 3*sigma\`, and that is what the verdict is
    taken on. Earlier records of this campaign folded the samples to \`|x|\`
    FIRST and reported \`mean(|x|) + 3*sd(|x|)\` while calling it
    \`|mean|+3sigma\` -- two different statistics, the folded one being the
    LESS conservative (folding merges the distribution's two tails, shrinking
    both the mean and the sd; on record \`20260923-095854-1655e11\`'s committed
    300 samples the binding corner reads 13.2172% folded against 17.4798%
    signed, and 13.2172% is not a clean quantile either -- roughly the 98.5th
    percentile, where a 3-sigma tail sits at 99.87th). DR-018 §Context and
    §Decision priced the +-${TERM1_BUDGET_PCT}% budget against BOTH readings
    and pre-authorised reporting the signed form "without a further record",
    so this is a reporting correction, not a budget change -- and it moves the
    number UP. Both are reported here: signed ${WORST_DCS_3S}% (verdict) and
    folded ${WORST_DC_3S}% at their respective binding corners.
  - **Terms 2/2a, 3 and 4 were checked for the same defect and do not have
    it**: their samples are reduced by \`stats\`/\`stats_corner\`, which take
    the CSV column as it stands (no absolute value anywhere in the path) and
    form \`|mean| + 3*sigma\` on the signed series -- so the label those
    columns carry has always matched the statistic underneath it. They also
    have no worst-of-N-points selection step, which is what made term 1's
    reduction reach for a magnitude in the first place. The divider-retiming
    flop's figure is \`3*sigma\` with no \`|mean|\` term (see its own bullet
    below) and is likewise unfolded.
  - **Term 1 sampling uncertainty**. At \`N_DC=${N_DC}\` per corner,
    the binding corner for the verdict statistic is
    \`${WORST_DCS_CORNER}\`, whose signed worst-point samples have mean
    ${WORST_DCS_MEAN}% and sample standard deviation ${WORST_DCS_SD}%
    (n=${WORST_DCS_N}) -> standard error of the mean ${WORST_DCS_SE}%. The
    budget headroom (${TERM1_BUDGET_PCT}% minus the signed
    \`|mean|+3sigma\` figure below) is ${WORST_DC_MARGIN_SE} standard errors
    of the mean at this sample size -- a NEGATIVE value means the measured
    statistic has crossed the budget, by that many standard errors, rather
    than sitting inside it. This is the sample MEAN's standard
    error, a lower bound on the full statistic's uncertainty (the
    \`|mean|+3sigma\` figure also carries the 3-sigma multiplier's own
    estimation error on top) -- reported so the verdict's margin can be
    weighed against sampling noise explicitly rather than read as an exact
    percentage. The folded companion figure's own binding corner is
    \`${WORST_DC_CORNER}\` (sd ${WORST_DC_SD}%, n=${WORST_DC_N}, SE
    ${WORST_DC_SE}%); note the mean/sd pair quoted here is the SIGNED one,
    which is the distribution the 3-sigma tail is actually taken from.
  - **sw** (terms 2/2a): transient switching bench at Vctrl = 1.65 V ONLY
    (mid-window, same scope decision as the nominal-only record -- see that
    record's Methodology field for the post-#24 flatness finding this
    inherits), \`N_SW=${N_SW}\` single-instance invocations PER CORNER
    (\`$(( N_SW * NUM_CORNERS ))\` total).
  - **pfd** (terms 3/4 + PFD-path mismatch): full \`pfd_cp\` hierarchy at
    Vctrl = 1.65 V, dphi in {-1 ns, 0, +1 ns}, \`N_PFD=${N_PFD}\` samples PER
    CORNER (\`$(( N_PFD * NUM_CORNERS ))\` total), 3 invocations each sharing
    one \`.option rndseed\`. \`qnet0\` = term 3; \`kd_wide = (q(+1n) - q(-1n))
    / 2ns\`; \`t_offset = qnet0 / kd_wide\` = term 4. PFD-path mismatch is
    folded into this same measurement, not separable -- see the nominal-only
    record's Methodology field for the full explanation, unchanged here.
  - **dff** (divider-retiming flop): single clean 0->1 / 1->0 capture per
    invocation, \`N_DFF=${N_DFF}\` invocations PER CORNER x 2 directions
    (\`$(( N_DFF * NUM_CORNERS * 2 ))\` total samples). Same one-for-one
    phase-offset conversion as the nominal-only record. Following #482,
    the flop contribution is \`3sigma\` (mismatch dispersion), with
    mean clk->Q reported alongside it.
    The earlier \`|mean|+3sigma\` form is the correct worst-case magnitude for
    terms 1-4, whose means are errors centred near zero, but for a
    propagation delay it reports mostly the delay itself -- a quantity
    \`sim/divider-ratio-dff\` already sweeps over the full 45-point grid and
    checks against the divider chain's retiming margin. See the Result field
    for the numbers and the budget-line decision. Per-corner mean delays
    range from ${DFF_MEAN_MIN} s to ${DFF_MEAN_MAX} s. The budget uses
    within-corner dispersion to keep systematic corner differences separate.
  - **Negative control (#602)**. Five runs at each measured (stage, corner)
    provide the raw logs and \`negative_control.csv\`.
    Three legs per (stage, corner), each derived from the recorded CSV
    rather than asserted here -- \`repeat\` (\`sw_stat_mismatch=1\`, seed
    ${CONTROL_SEED_A}, twice) identical; \`vary\` (\`sw_stat_mismatch=1\`,
    seeds ${CONTROL_SEED_A} vs ${CONTROL_SEED_B}) DIFFERENT; \`gate\`
    (\`sw_stat_mismatch=0\`, seeds ${CONTROL_SEED_A} vs ${CONTROL_SEED_B})
    identical. The \`vary\` leg is the one the prose form never had, and it
    is what stops the other two from being equally satisfied by a
    measurement insensitive to everything. Overall: **${CONTROL_VERDICT}**;
    see the Result field's control table, and re-derive it with
    \`./run.sh --recheck-control ${RID}\` (recorded bytes only, no
    simulator).
${SAMPLE_COMPARISON_MD}
  - The four measured terms describe open-loop behavior. A closed-loop
    conversion to reference spur is outside this measurement.
  - Bias generation is out of scope and idealized, exactly as the
    nominal-only record and \`cp-compliance\`/\`pfd-deadzone\`/\`devchar-cp\`.
- **Statistical convention**: \`sw_stat_global = 0\`, \`sw_stat_mismatch = 1\`
  (mismatch-only, global process variation off). Per-corner sample counts:
  \`N_DC=${N_DC}\`, \`N_SW=${N_SW}\`, \`N_PFD=${N_PFD}\`, \`N_DFF=${N_DFF}\`
  (x2 for dff's rise/fall), each x ${NUM_CORNERS} corners. Distribution
  reported at mean +/- sample standard deviation (N-1 denominator) and at
  \`|mean| + 3*sigma\` on the SIGNED samples -- for every term, with no
  absolute value taken before the statistic is formed (issue #487) -- both
  pooled (all corners combined) and per corner. Term 1 additionally reports
  the folded \`mean(|x|) + 3*sd(|x|)\` that earlier records of this campaign
  used as their (mislabelled) headline figure, so the two conventions can be
  compared directly on the same draws; the flop's figure is \`3*sigma\` with
  no \`|mean|\` term, for the reason its own bullet gives.
  Seeds: sequential integers PER (sub-campaign, corner), the range of every
  stream being \`1..${N_DC}\` (dc), \`1..${N_SW}\` (sw), \`1..${N_PFD}\` (pfd;
  each seed's three dphi units share it) and \`1..${N_DFF}\` (dff) -- i.e. the
  same seed value 1 is reused at each of the ${NUM_CORNERS} corners, which is fine because
  a corner change (different \`.lib\` sections, different \`.temp\`/\`vsup\`)
  changes the circuit the same seed's draw is applied to; every seed's raw
  log is archived with this record, named by its full
  (sub-campaign, corner, seed[, dphi]) tag. A seed range is not a claim
  that this record's draw at seed k equals a predecessor's draw at seed k:
  the reproducibility claim is host-scoped (Model-capability gate above;
  sim/README.md, "Statistical convention") and the executing hosts are the
  ones Environment provenance names. A re-executed draw on a different host
  is an independent replicate. A reused receipt refers to the original
  measurement and contributes only once to this record.
${EXCLUDED_MD}
- **Result -- worst corner (binding on the budget verdict)**:

  | # | Term | Statistical, worst-corner \|mean\|+3sigma (signed samples) | Budget (design/README.md) | Verdict |
  |---|---|---|---|---|
  | 1 | DC UP/DN mismatch, worst of 0.9/1.65/2.4 V | ${WORST_DCS_3S}% (folded \`mean(\|x\|)+3*sd(\|x\|)\`: ${WORST_DC_3S}%) | +-${TERM1_BUDGET_PCT}% (DR-018) | **${V1}** |
  | 2 | Switching-time skew, whole window (assessed at mid-window) | ${WORST_SW_3S} s at \`${WORST_SW_CORNER}\` | +-3 ns | **${V2}** |
  | 2a | Switching-time skew, mid-window (Vctrl=1.65 V) | ${WORST_SW_3S} s at \`${WORST_SW_CORNER}\` | +-2 ns | **${V2A}** |
  | 3 | Residual net charge at zero phase error | ${WORST_PFDQ_3S} C at \`${WORST_PFDQ_CORNER}\` | +-20 fC | **${V3}** |
  | 4 | Static phase offset, q_zero / Kd | ${WORST_PFDT_3S} s at \`${WORST_PFDT_CORNER}\` | +-3 ns | **${V4}** |
${TERM1_NOTE}
  **Divider-retiming flop clk->Q mismatch, worst corner -- now checked against
  something (issue #482).** The flop's mismatch-driven clk->Q DISPERSION is
  \`3sigma\` = ${WORST_DFF_SIG3} s at \`${WORST_DFF_SIG3_CORNER}\`
  (n=${WORST_DFF_SIG3_N}), on a mean clk->Q delay of ${WORST_DFF_SIG3_MEAN} s at
  that corner. Added to term 4 at the PFD input -- the same node, so the two
  are additive there -- the combined worst-case static phase offset is
  ${DFF_PLUS_T4} s against term 4's stated +-3 ns envelope: **${V4C}**. The
  flop contributes ${DFF_T4_SHARE}% of that sum.

  The mean clk->Q is a propagation delay. The retiming check in
  \`sim/divider-ratio-dff\` covers that delay, while the combined offset above
  includes the flop's within-corner mismatch dispersion.

- **Result -- negative control (#602) -- ${CONTROL_VERDICT}**:

  | Stage | Corner | \`repeat\` same seed -> identical | \`vary\` other seed -> differs | \`gate\` mismatch=0 -> seed-independent | Metrics that varied |
  |---|---|---|---|---|---|
${CONTROL_ROWS}

  Derived from \`negative_control.csv\`, not written by hand.
  \`./run.sh --recheck-control ${RID}\` reproduces this table from the
  recorded bytes with no simulator, and exits non-zero if any leg fails.
- **Result -- per-corner breakdown**:

  | Corner | Term 1 \|mean\|+3sigma (signed; verdict) | Term 1 \`mean(\|x\|)+3*sd(\|x\|)\` (folded) | Term 2/2a \|mean\|+3sigma | Term 3 \|mean\|+3sigma | Term 4 \|mean\|+3sigma | DFF clk->Q mismatch 3sigma (and mean delay) |
  |---|---|---|---|---|---|---|
${PERCORNER_ROWS}
- **Result -- pooled across the measured grid** (the budget verdicts above
  use the worst measured corner):

  | # | Term | Pooled mean / sd / \|mean\|+3sigma (n) |
  |---|---|---|
  | 1 | DC UP/DN mismatch, worst of 0.9/1.65/2.4 V (signed) | ${DC_S_MEAN}% / ${DC_S_SD}% / ${DC_S_3S}% (n=${DC_N}) |
  | 1' | -- the same samples folded to \|x\| first (\`mean(\|x\|)+3*sd(\|x\|)\`, the pre-#487 convention) | ${DC_MEAN}% / ${DC_SD}% / ${DC_3S}% (n=${DC_N}) |
  | 2/2a | Switching-time skew, mid-window | ${SW_MEAN} s / ${SW_SD} s / ${SW_3S} s (n=${SW_ROWS}) |
  | 3 | Residual net charge at zero phase error | ${PFD_Q_MEAN} C / ${PFD_Q_SD} C / ${PFD_Q_3S} C (n=${PFD_ROWS}) |
  | 4 | Static phase offset, q_zero / Kd | ${PFD_T_MEAN} s / ${PFD_T_SD} s / ${PFD_T_3S} s (n=${PFD_ROWS}) |

  **Systematic vs. statistical, kept distinct** (unchanged convention from
  the nominal-only record): design/README.md's "Systematic (measured, all 45
  PVT corners)" column (terms 1-4) is the corner-swept MEAN (\`sw_stat_mismatch
  = 0\`). This record's numbers are the ADDITIONAL statistical dispersion
  \`sw_stat_mismatch = 1\` adds on top, measured over the
  ${NUM_CORNERS}-point grid named in the Corner-matrix field. They are
  not interchangeable and this record does not add them together.
- **Links**:
  - Testbenches: \`sim/mc-cp-mismatch/testbench/tb_mc_cp_dc.sp\`,
    \`tb_mc_cp_switch.sp\`, \`tb_mc_pfd_cp.sp\`, \`tb_mc_dff_ctq.sp\`,
    \`run.sh\`
  - Design: \`design/cp.sch\`, \`design/cp_dumpbuf.sch\`, \`design/pfd_cp.sch\`,
    \`design/pfd.sch\`, \`design/dff_tg_3v3.sch\`
  - Netlist snapshots:
    \`sim/mc-cp-mismatch/netlist-snapshots/${RID}-cppfd.spice\`,
    \`sim/mc-cp-mismatch/netlist-snapshots/${RID}-dff.spice\`
  - Raw logs and CSVs: \`${EVIDENCE_LINK}\`
  - Extracted metrics: \`mc_cp_dc.csv\`,
    \`mc_cp_switch.csv\`, \`mc_pfd_cp.csv\`, \`mc_dff_ctq.csv\`
- **Timestamp / author**: $(date -u +%Y-%m-%dT%H:%M:%SZ), agent-builder (issue ${SIM_AUTHOR_ISSUE:-#597})
$(simenv_supersedes_field "${SIM_SUPERSEDES:-}")
EOF

echo "mc-cp-mismatch: wrote ${RECORD}"
echo "mc-cp-mismatch: wrote ${OUT_DC}, ${OUT_SW}, ${OUT_PFD}, ${OUT_DFF}"
echo "mc-cp-mismatch: wrote ${CORNERSDIR}/ ($(( (N_DC + N_SW + N_PFD * 3 + N_DFF) * NUM_CORNERS )) corner logs)"
