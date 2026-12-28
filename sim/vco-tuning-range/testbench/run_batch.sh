#!/usr/bin/env bash
# gf180-pll :: vco-tuning-range :: batch-fleet transport for the band-select
# mirror Monte Carlo family (#826 re-qualification under open_pdks f6eeac7)
#
# This family's three runners (run_mismatch.sh, run_band0_worst_corner.sh,
# run_band_pair_worst_corner.sh) each compose one ngspice deck per unit
# themselves, via sim/lib/simenv.sh's simenv_run_deck -- a campaign form the
# harness's corner manifest cannot express (run_mismatch.sh's header records
# the two gaps: the sw_stat_mismatch override ordering and the per-sample
# `.option rndseed` axis). On a dispatch host KLT_SIM_BACKEND=batch rightly
# refuses that local fan-out (simenv_guard_local_grid, #740), so the
# sanctioned fleet route is `klt sim`'s DECK-LIST transport ("pre-composed
# decks"), the same one sim/mc-cp-mismatch/testbench/run_batch.sh uses: each
# unit's deck ships byte-for-byte, runs with `ngspice -b` on its own execution
# host under the batch image's pinned PDK, and the unit's raw stdout comes
# back. This driver is that transport's compose/submit/collect half; the
# reduction, control, statistics and record minting stay the runners', driven
# with SIM_FLEET_REPLAY=1 over the collected logs.
#
# Deck bytes mirror simenv_run_deck's composition exactly -- same card order
# (`.include design.ngspice`, one `.lib` per requested section, `.temp`,
# `.param sim_temp`, the kv overrides with `.option rndseed` special-cased,
# `.include <campaign deck>`, `.end`) -- with exactly three differences the
# transport requires, the same three mc-cp-mismatch's driver documents: PDK
# files named through `$PDK_ROOT/...` (expanded by the executing host), repo
# files (campaign deck, vco.spice) staged relatively as unit inputs, and the
# in-deck thread pin (`.control` / `set num_threads=1` / `.endc` ahead of the
# campaign deck; without it a fleet worker's ngspice takes every core of its
# host and a unit's wall clock is thread thrashing, not compute -- see
# mc-cp-mismatch's run_batch.sh and klayout-tools#11552). The unit id IS the
# runner's own ${WORK} tag, so a collected log lands exactly where the
# runners' parsers and log archivers expect it.
#
# CACHE ROOT. The runners keep one scratch directory each locally
# (work-mismatch, work-band0-worst-corner, work-band-pair-worst-corner)
# because two of them name a band-0 sample `band0_seedNNN` at DIFFERENT
# corners. Under replay each runner reads its units from this transport's
# per-grid cache root `sim/vco-tuning-range/work/<grid>/`, so the two
# `band0_seed001` decks never share a directory. The control units live under
# `work/control/` and are shared by every record that embeds the control
# table, the way mc-cp-mismatch's corner-combined record reuses its control
# grid's units.
#
# Grids (one per successor record this re-qualification mints):
#   control   run_mismatch.sh --control's grid: 25 (corner, Vctrl, band)
#             points x 5 runs
#   nominal   run_mismatch.sh's default sample campaign: bands 0 and 7 at
#             typical/27C/3.30V, Vctrl=1.8V, N_SAMPLES per band (default 25)
#   band0     run_band0_worst_corner.sh: band 0 at ss/125C/3.63V, Vctrl=2.7V,
#             N_SAMPLES (default 100)
#   pairgrid  run_band_pair_worst_corner.sh: the 11-point joint two-band
#             grid, N_SAMPLES draws per point (default 200)
#
# Compose retains every expected unit. A cached unit is eligible for reuse
# only when its collected worker receipt, input digests and log agree.
#
# Usage:
#   ./run_batch.sh compose <grid>            # stage DUT + campaign decks, write every unit deck
#   ./run_batch.sh submit <grid>             # --submit-only each request (persist each accepted job)
#   ./run_batch.sh status <grid>             # one klt sim --job-status line per job
#   ./run_batch.sh collect <grid>            # --attach every job, copy stdout -> WORK/<tag>/ngspice.log
#   ./run_batch.sh retry <grid>              # retire confirmed failed jobs, salvaging good units; then submit
#   ./run_batch.sh recover <grid>            # re-attach jobs from the original two-column jobs.tsv
#   ./run_batch.sh publish <grid> <record-id> # store verified evidence from an existing record
#   ./run_batch.sh verify <grid>             # every expected tag present + parseable (no klt)
# A submit refused for capacity is retried by klt's own --wait-for-capacity
# (600 s, per CLAUDE.md host rules); a refusal that outlives it is reported,
# never worked around with a local grid.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXP="$(cd "${HERE}/.." && pwd)"
REPO="$(cd "${EXP}/../.." && pwd)"
# RUN_BATCH_WORK relocates the cache root for the compose test only
# (sim/tests/test_vco_tuning_fleet.py); a real run never sets it.
GRID="${2:-}"
WORK="${RUN_BATCH_WORK:-${EXP}/work/${GRID}}"
BATCH_DIR="${WORK}/batch"

# Campaign decks and DUT (same files the runners run).
DECK_SINGLE="${HERE}/tb_vco_mismatch.sp"
DECK_PAIR="${HERE}/tb_vco_band_pair.sp"
DUT="${REPO}/design/netlist/vco.spice"

N_SAMPLES="${N_SAMPLES:-}"
CONTROL_SEED_A=1
CONTROL_SEED_B=97

# Transient-window sizing, the runners' own formulas, each reproduced with
# the runner's own rounding chain so a fleet unit's tstep/tstop are the bytes
# a local run would write. run_mismatch.sh / run_band0_worst_corner.sh size
# the window in three shell steps and feed the PRINTED (%.6g) tsettle into the
# tstop sum; run_band_pair_worst_corner.sh's window_for does it in one awk
# at full precision.
#   window_single <fnom> <lo-frac> <hi-frac>  -> "tsettle tstop tmax" (run_one / control_run_one)
#   window_pair    <fnom>                    -> "tsettle tstop tmax" (window_for, 45%/45%)
window_single() {
  local flo fhi tsettle
  flo=$(awk -v f="$1" -v k="$2" 'BEGIN{print f*k}')
  fhi=$(awk -v f="$1" -v k="$3" 'BEGIN{print f*k}')
  tsettle=$(awk -v f="${flo}" 'BEGIN{printf "%.6g", 1.2*4/f}')
  awk -v ts="${tsettle}" -v f="${flo}" -v hi="${fhi}" \
    'BEGIN{printf "%s %.6g %.6g\n", ts, ts + 1.2*7/f, 1/(80*hi)}'
}
window_pair() {
  local flo fhi
  flo=$(awk -v f="$1" -v k=0.55 'BEGIN{print f*k}')
  fhi=$(awk -v f="$1" -v k=1.45 'BEGIN{print f*k}')
  awk -v lo="${flo}" -v hi="${fhi}" \
    'BEGIN{ ts = 1.2*4/lo; printf "%.6g %.6g %.6g\n", ts, ts + 1.2*7/lo, 1/(80*hi) }'
}

# Every (corner, temperature, supply, Vctrl, band) point the Monte Carlo
# sample records in this experiment directory draw at -- the same
# CONTROL_POINTS rows run_mismatch.sh holds, in its order and spelling; the
# test suite asserts the two lists agree (run_mismatch.sh --control-points).
#   stage libs bundle temp vdd vctrl b0 b1 b2 fnom win_lo win_hi
CONTROL_POINTS=(
  "band0_vc1.8 typical,res_typical,moscap_typical typical 27 3.30 1.8 0 0 0 6526290 0.7 1.3"
  "band7_vc1.8 typical,res_typical,moscap_typical typical 27 3.30 1.8 1 1 1 261947000 0.7 1.3"
  "band0_vc2.7 ss,res_typical,moscap_typical      ss      125 3.63 2.7 0 0 0 9122300 0.7 1.3"
  "band3_vc2.7 typical,res_typical,moscap_typical typical 125 3.63 2.7 1 1 0 40223800 0.55 1.45"
  "band4_vc0.9 typical,res_typical,moscap_typical typical 125 3.63 0.9 0 0 1 30785300 0.55 1.45"
  "band3_vc2.7 ff,res_typical,moscap_typical      ff      125 3.63 2.7 1 1 0 39128100 0.55 1.45"
  "band4_vc0.9 ff,res_typical,moscap_typical      ff      125 3.63 0.9 0 0 1 29226700 0.55 1.45"
  "band3_vc2.7 fs,res_typical,moscap_typical      fs      125 3.63 2.7 1 1 0 41040100 0.55 1.45"
  "band4_vc0.9 fs,res_typical,moscap_typical      fs      125 3.63 0.9 0 0 1 30531400 0.55 1.45"
  "band3_vc2.7 sf,res_typical,moscap_typical      sf      125 3.63 2.7 1 1 0 39601500 0.55 1.45"
  "band4_vc0.9 sf,res_typical,moscap_typical      sf      125 3.63 0.9 0 0 1 31229800 0.55 1.45"
  "band3_vc2.7 ss,res_typical,moscap_typical      ss      125 3.63 2.7 1 1 0 41913500 0.55 1.45"
  "band4_vc0.9 ss,res_typical,moscap_typical      ss      125 3.63 0.9 0 0 1 33058900 0.55 1.45"
  "band3_vc2.7 ss,res_typical,moscap_typical      ss      -40 2.97 2.7 1 1 0 49967100 0.55 1.45"
  "band4_vc0.9 ss,res_typical,moscap_typical      ss      -40 2.97 0.9 0 0 1 35676900 0.55 1.45"
  "band3_vc2.7 ss,res_typical,moscap_typical      ss      -40 3.63 2.7 1 1 0 35705500 0.55 1.45"
  "band4_vc0.9 ss,res_typical,moscap_typical      ss      -40 3.63 0.9 0 0 1 26525300 0.55 1.45"
  "band3_vc2.7 ss,res_typical,moscap_typical      ss      125 2.97 2.7 1 1 0 57273800 0.55 1.45"
  "band4_vc0.9 ss,res_typical,moscap_typical      ss      125 2.97 0.9 0 0 1 43730500 0.55 1.45"
  "band0_vc2.7_bp ss,res_typical,moscap_typical   ss      125 3.63 2.7 0 0 0 9122300 0.55 1.45"
  "band1_vc0.9 ss,res_typical,moscap_typical      ss      125 3.63 0.9 1 0 0 6917000 0.55 1.45"
  "band1_vc2.7 ss,res_typical,moscap_typical      ss      125 3.63 2.7 1 0 0 14890400 0.55 1.45"
  "band2_vc0.9 ss,res_typical,moscap_typical      ss      125 3.63 0.9 0 1 0 11464100 0.55 1.45"
  "band6_vc2.7 ss,res_typical,moscap_typical      ss      125 3.63 2.7 0 1 1 232629000 0.55 1.45"
  "band7_vc0.9 ss,res_typical,moscap_typical      ss      125 3.63 0.9 1 1 1 169811000 0.55 1.45"
)

# run_band_pair_worst_corner.sh's GRID, same rows and order (`--grid` there
# re-derives the reference frequencies against the systematic sweep).
#   bundle temp vdd band_a fnom_a fnom_b group
PAIR_GRID=(
  "typical 125 3.63 3 40223800 30785300 bundle"
  "ff      125 3.63 3 39128100 29226700 bundle"
  "fs      125 3.63 3 41040100 30531400 bundle"
  "sf      125 3.63 3 39601500 31229800 bundle"
  "ss      125 3.63 3 41913500 33058900 bundle"
  "ss      -40 2.97 3 49967100 35676900 tempvolt"
  "ss      -40 3.63 3 35705500 26525300 tempvolt"
  "ss      125 2.97 3 57273800 43730500 tempvolt"
  "ss      125 3.63 0  9122300  6917000 pair"
  "ss      125 3.63 1 14890400 11464100 pair"
  "ss      125 3.63 6 232629000 169811000 pair"
)

# Per-grid draw counts, the predecessors' own; N_SAMPLES overrides them for
# a reduced test grid only -- a re-qualification runs the recorded counts.
grid_sample_counts() {
  case "${GRID}" in
    nominal) N_SAMPLES="${N_SAMPLES:-25}" ;;
    band0) N_SAMPLES="${N_SAMPLES:-100}" ;;
    pairgrid) N_SAMPLES="${N_SAMPLES:-200}" ;;
  esac
}

# emit <tag> <kind> <corner-key> <deck-abs-path> <libs-csv> <temp> <timeout_s> [kv...]
# (vsup=<vdd> is prepended to every unit's kv list, exactly as every
# simenv_run_deck_retried call in the runners passes it.)
emit() {
  local tag="$1" kind="$2" corner="$3" deck="$4" libs="$5" temp="$6" tmo="$7"
  shift 7
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
    "${tag}" "${kind}" "${corner}" "${deck}" "${libs}" "${temp}" "${tmo}" "$*"
}

# stage_table lines: "<tag> <kind> <corner> <deck> <libs> <temp> <timeout_s> <kv1 kv2 ...>"
grid_units() {
  local point stage libs cb temp vdd vctrl b0 b1 b2 fnom wlo whi runtag mism seed
  local bundle ba fnom_a fnom_b group bb a0 a1 a2 b0c b1c b2c pid s
  grid_sample_counts
  case "${GRID}" in
    control)
      for point in "${CONTROL_POINTS[@]}"; do
        read -r stage libs cb temp vdd vctrl b0 b1 b2 fnom wlo whi <<<"${point}"
        for runtag in mc1_seedA_run1 mc1_seedA_run2 mc1_seedB mc0_seedA mc0_seedB; do
          case "${runtag}" in
            mc1_seedA_run1|mc1_seedA_run2) mism=1; seed=${CONTROL_SEED_A} ;;
            mc1_seedB) mism=1; seed=${CONTROL_SEED_B} ;;
            mc0_seedA) mism=0; seed=${CONTROL_SEED_A} ;;
            mc0_seedB) mism=0; seed=${CONTROL_SEED_B} ;;
          esac
          # shellcheck disable=SC2086,SC2046
          emit "ctl_${stage}_${cb}_${temp}c_${vdd}v_${runtag}" single "${cb}_${temp}c_${vdd}v" "${DECK_SINGLE}" \
            "${libs}" "${temp}" 900 "vsup=${vdd}" "vctrl=${vctrl}" "b0v=$((b0))*${vdd}" "b1v=$((b1))*${vdd}" "b2v=$((b2))*${vdd}" \
            $(window_single "${fnom}" "${wlo}" "${whi}" | awk '{printf "tsettle=%s tstop=%s tstep=%s tmax=%s", $1, $2, $3, $3}') \
            "mc_mismatch=${mism}" "rndseed=${seed}"
        done
      done
      ;;
    nominal|band0)
      if [ "${GRID}" = nominal ]; then
        local pts=("0 0 0 0 6526290" "7 1 1 1 261947000"); local libs="typical,res_typical,moscap_typical" temp=27 vdd=3.30 vctrl=1.8
      else
        local pts=("0 0 0 0 9122300"); local libs="ss,res_typical,moscap_typical" temp=125 vdd=3.63 vctrl=2.7
      fi
      local ctr="${libs%%,*}_${temp}c_${vdd}v"
      for point in "${pts[@]}"; do
        read -r band b0 b1 b2 fnom <<<"${point}"
        for s in $(seq 1 "${N_SAMPLES}"); do
          # shellcheck disable=SC2046  # the window kv list is split on purpose
          emit "band${band}_seed$(printf '%03d' "${s}")" single "${ctr}" "${DECK_SINGLE}" "${libs}" "${temp}" 900 \
            "vsup=${vdd}" "vctrl=${vctrl}" "b0v=$((b0))*${vdd}" "b1v=$((b1))*${vdd}" "b2v=$((b2))*${vdd}" \
            $(window_single "${fnom}" 0.7 1.3 | awk '{printf "tsettle=%s tstop=%s tstep=%s tmax=%s", $1, $2, $3, $3}') \
            "mc_mismatch=1" "rndseed=${s}"
        done
      done
      ;;
    pairgrid)
      for point in "${PAIR_GRID[@]}"; do
        # shellcheck disable=SC2034  # group names the row, it is not a unit field
        read -r bundle temp vdd ba fnom_a fnom_b group <<<"${point}"
        bb=$(( ba + 1 ))
        a0=$(( ba & 1 )); a1=$(( (ba >> 1) & 1 )); a2=$(( (ba >> 2) & 1 ))
        b0c=$(( bb & 1 )); b1c=$(( (bb >> 1) & 1 )); b2c=$(( (bb >> 2) & 1 ))
        pid="${bundle}_${temp}c_${vdd}v_b${ba}b${bb}"
        for s in $(seq 1 "${N_SAMPLES}"); do
          # shellcheck disable=SC2046  # the window kv list is split on purpose
          emit "pair_${pid}_seed$(printf '%03d' "${s}")" pair "${pid}" "${DECK_PAIR}" \
            "${bundle},res_typical,moscap_typical" "${temp}" 1800 \
            "vsup=${vdd}" "vctrl0=2.7" "vctrl1=0.9" \
            "b0c0=${a0}" "b1c0=${a1}" "b2c0=${a2}" "b0c1=${b0c}" "b1c1=${b1c}" "b2c1=${b2c}" \
            $(window_pair "${fnom_a}" | awk '{printf "ts0=%s tstop0=%s tmax0=%s ", $1, $2, $3}') \
            $(window_pair "${fnom_b}" | awk '{printf "ts1=%s tstop1=%s tmax1=%s ", $1, $2, $3}') \
            "rndseed=${s}"
        done
      done
      ;;
    *) echo "ERROR: unknown grid '${GRID}' (control|nominal|band0|pairgrid)" >&2; exit 1 ;;
  esac
}

write_unit_deck() {
  # args: tag deck-abs-path libs-csv temp kv...
  local tag="$1" deck="$2" libs="$3" temp="$4"
  shift 4
  local deckbase out kv key val
  deckbase="$(basename "${deck}")"
  out="${BATCH_DIR}/decks/${tag}.spice"
  {
    echo "* GENERATED by run_batch.sh -- do not edit; mirrors simenv_run_deck's"
    echo "* composition (sim/lib/simenv.sh) for the klt sim deck-list transport."
    echo "* tag=${tag} libs=${libs} temp=${temp}C"
    # PDK files are named through $PDK_ROOT/<variant>/...: the executing host
    # expands the variable (locally: the parent of the variant dir; on the
    # batch image: /opt/pdk, the family root volare enabled the variant into).
    # shellcheck disable=SC2016 # Expanded on the worker.
    echo '.include "$PDK_ROOT/gf180mcuD/libs.tech/ngspice/design.ngspice"'
    # One .lib card per requested section, as simenv_run_deck emits them.
    printf '%s\n' "${libs}" | tr ',' '\n' | while read -r sec; do
      [ -n "${sec}" ] && echo ".lib \"\$PDK_ROOT/gf180mcuD/libs.tech/ngspice/sm141064.ngspice\" ${sec}"
    done
    echo ".temp ${temp}"
    echo ".param sim_temp=${temp}"
    for kv in "$@"; do
      key="${kv%%=*}"
      val="${kv#*=}"
      if [ "${key}" = "rndseed" ]; then
        echo ".option rndseed=${val}"
      else
        echo ".param ${key}=${val}"
      fi
    done
    # One OpenMP thread per ngspice process, from inside the deck. The runners
    # run every local unit under `OMP_NUM_THREADS=1` (simenv_apply_omp_pin); a
    # fleet worker spawns `ngspice -b` with no such pin and the request's
    # `options.threads_per_worker` is not applied by the batch worker
    # (klayout-tools#11552), so each unit ran on every core of its execution
    # host. ngspice's `num_threads` shell variable is the in-deck form of the
    # same pin: set-only, so it neither runs nor re-runs an analysis -- neither
    # for the auto-run single-band deck nor for the two-band deck whose own
    # `.control` block issues its two `tran` commands.
    echo ".control"
    echo "  set num_threads=1"
    echo ".endc"
    echo ".include \"${deckbase}\""
    echo ".end"
  } >"${out}"
}

do_compose() {
  mkdir -p "${BATCH_DIR}/decks"
  [ -f "${DUT}" ] || { echo "ERROR: ${DUT} missing -- run design/netlist.sh --top vco" >&2; exit 1; }
  # The unit decks' `.include` targets must resolve on THIS host relative to
  # the deck file's directory, so the campaign decks and the DUT are staged
  # into decks/ beside them; klt's closure stager ships them (and each
  # campaign deck's own `.include "vco.spice"`) at those relative paths into
  # every unit directory, deduped by content.
  cp "${DECK_SINGLE}" "${DECK_PAIR}" "${DUT}" "${BATCH_DIR}/decks/"
  local tag kind corner deck libs temp tmo kvs
  grid_units >"${BATCH_DIR}/grid.tsv"
  while IFS=$'\t' read -r tag kind corner deck libs temp tmo kvs; do
    # shellcheck disable=SC2086
    write_unit_deck "${tag}" "${deck}" "${libs}" "${temp}" ${kvs}
    printf '%s\t%s\t%s\t%s\t%s\n' "${tag}" "${kind}" "${corner}" "${tmo}" "${deck##*/}"
  done <"${BATCH_DIR}/grid.tsv" >"${BATCH_DIR}/units.tsv.new"
  mv "${BATCH_DIR}/units.tsv.new" "${BATCH_DIR}/units.tsv"
}

case "${GRID}" in
  control|nominal|band0|pairgrid) ;;
  *) echo 'usage: run_batch.sh {compose|submit|status|collect|retry|recover|publish|verify} {control|nominal|band0|pairgrid}' >&2; exit 2 ;;
esac
mkdir -p "${BATCH_DIR}"
# The grids share nothing at the tag level but each grid's ledger is
# serialized on its own; the lock also guards the per-grid cache directory.
exec 9>"${BATCH_DIR}/transport.lock"
flock 9
if [ "${1:-}" = publish ]; then
  rid="${3:?publish needs the record ID}"
  exec python3 "${HERE}/fleet_archive.py" publish "${4:?publish needs the evidence directory}" "${GRID}" "${rid}"
fi
if [ "${1:-}" = compose ]; then
  do_compose
fi
exec python3 "${HERE}/fleet_batch.py" "${1:-}" "${BATCH_DIR}"
