#!/usr/bin/env bash
# gf180-pll :: vco-tuning-range :: the runners' side of fleet replay (#826)
#
# Sourced by run_mismatch.sh, run_band0_worst_corner.sh and
# run_band_pair_worst_corner.sh, which set EXP and HERE first. Under
# SIM_FLEET_REPLAY=1 a runner reduces logs that run_batch.sh collected; these
# two functions bind that reduction to what actually ran.

# fleet_replay_open <grid>...
#
# Call before the first byte of evidence is written. Takes each grid's
# transport lock and holds it until the runner exits, so no collect can change
# a log between the reduction reading it and publication archiving it. Then
# verifies every receipt (executed PDK stamp, simulator, deck and log digests)
# and makes the workers' simulator the one every artifact header names.
# Callers with several grids name `control` first: one fixed order.
fleet_replay_open() {
  local grid fd=8 batch
  for grid in "$@"; do
    batch="${EXP}/work/${grid}/batch"
    mkdir -p "${batch}"
    eval "exec ${fd}>\"\${batch}/transport.lock\""
    flock "${fd}"
    fd=$(( fd + 1 ))
  done
  for grid in "$@"; do
    batch="${EXP}/work/${grid}/batch"
    if ! python3 "${HERE}/fleet_batch.py" verify "${batch}" >&2; then
      echo "ERROR: SIM_FLEET_REPLAY=1 but the ${grid} receipts do not verify." >&2
      echo "       Refusing to fall back to a local ngspice run; collect first" >&2
      echo "       (testbench/run_batch.sh collect ${grid})." >&2
      exit 3
    fi
    replay_simulator=$(python3 "${HERE}/fleet_batch.py" simulator "${batch}")
  done
  simenv_ngspice_version() { printf '%s\n' "${replay_simulator}"; }
}

# fleet_replay_skip <tag> <cache-root> <libs-csv> <temp> <kv>...
#
# Call as:  if ! fleet_replay_skip ...; then simenv_run_deck_retried ...; fi
# Returns 1 when not replaying (the caller runs ngspice). Returns 0 (skip the
# engine) only when the collected log is present AND the executed deck carries
# exactly the libs, temperature, parameters and seed this runner would compose
# now -- otherwise the runner's own settings would label another deck's log.
# Exits 3 on either failure: never a local fall-back.
fleet_replay_skip() {
  if [ "${SIM_FLEET_REPLAY:-0}" != "1" ]; then return 1; fi
  local tag="$1" root="$2" libs="$3" temp="$4" kv sec expected actual
  shift 4
  if [ ! -s "${root}/${tag}/ngspice.log" ]; then
    echo "ERROR: SIM_FLEET_REPLAY=1 but ${root}/${tag}/ngspice.log is missing." >&2
    echo "       Refusing to fall back to a local ngspice run; collect the unit" >&2
    echo "       first (testbench/run_batch.sh collect <grid>)." >&2
    exit 3
  fi
  expected=$(
    for sec in ${libs//,/ }; do
      printf '.lib "$PDK_ROOT/gf180mcuD/libs.tech/ngspice/sm141064.ngspice" %s\n' "${sec}"
    done
    printf '.temp %s\n.param sim_temp=%s\n' "${temp}" "${temp}"
    for kv in "$@"; do
      case "${kv}" in
        rndseed=*) printf '.option %s\n' "${kv}" ;;
        *) printf '.param %s\n' "${kv}" ;;
      esac
    done
  )
  actual=$(grep -E '^\.(lib|temp|param|option) ' "${root}/batch/decks/${tag}.spice" || true)
  if [ "${actual}" != "${expected}" ]; then
    echo "ERROR: ${tag}: this run's settings differ from the deck that executed:" >&2
    diff <(printf '%s\n' "${actual}") <(printf '%s\n' "${expected}") >&2 || true
    exit 3
  fi
}
