#!/usr/bin/env bash
# gf180-pll :: run the simulation campaigns wired into this script
#
#   ./run-all.sh            full corner grids; every campaign below mints a new
#                           append-only record under sim/<slug>/records/
#   ./run-all.sh --check    nominal corner of each campaign, printed to stdout,
#                           nothing recorded -- the fast smoke test
#   SIM_JOBS=4 ./run-all.sh cap parallelism
#   SIM_SUPERSEDES_DFF|_CELL|_CHAIN=<id> (divider-ratio), SIM_SUPERSEDES=<id>
#   (lock-detector), SIM_SUPERSEDES_NOTE=<why>  name the predecessor record
#
# This is NOT every campaign under sim/. The script predates sim/harness and
# still covers only the campaigns listed below; the rest are run through
# `python3 sim/run_corners.py <slug-or-manifest-path>` (see
# sim/harness/README.md) or through their own testbench/run.sh. Why this
# script and sim/lib/simenv.sh are kept rather than retired is recorded in
# sim/README.md, "sim/lib/simenv.sh / sim/run-all.sh retention".
#
# See README.md for the environment pin and the corner conventions.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib/simenv.sh
. "${HERE}/lib/simenv.sh"

simenv_require_tools

echo "PDK      : $(simenv_pdk_variant) @ $(simenv_pdk_hash)"
echo "Simulator: $(simenv_ngspice_version)"
echo

MODE="${1:-}"

# --------------------------------------------------------------------------
# Campaigns migrated onto sim/harness (#40): run through the shared corner
# runner, NOT through their superseded run.sh. `--check` maps to the harness's
# own debugging form -- nominal corner, nothing recorded.
#
#   run_harness <testbench-path-or-slug> [extra run_corners.py args ...]
# --------------------------------------------------------------------------
run_harness() {
  local target="$1"
  shift
  # Forward the worker cap only when the caller set one, so the harness keeps
  # its own default otherwise (the devchar campaigns' previous behaviour).
  local jobs_args=()
  if [ -n "${SIM_JOBS:-}" ]; then
    jobs_args=(-j "${SIM_JOBS}")
  fi
  if [ -n "${MODE}" ]; then
    python3 "${HERE}/run_corners.py" "${target}" \
      --corners typical --temps 27 --supply-tol 0 --no-write \
      ${jobs_args[@]+"${jobs_args[@]}"} "$@"
  else
    # A full grid is multi-unit by construction: honour KLT_SIM_BACKEND=batch
    # the way the superseded runners did (refuse a local fan-out unless
    # SIM_ALLOW_LOCAL_GRID=1).
    simenv_guard_local_grid multi "${target##*/}" || exit $?
    python3 "${HERE}/run_corners.py" "${target}" \
      ${jobs_args[@]+"${jobs_args[@]}"} "$@"
  fi
}

# Explicit predecessor for a full-grid record, from the variables the
# superseded runners documented: SIM_SUPERSEDES_{DFF,CELL,CHAIN} for the three
# divider-ratio slugs, SIM_SUPERSEDES for lock-detector, qualified by
# SIM_SUPERSEDES_NOTE. Sets SUPERSEDES_ARGS (empty under --check, which records
# nothing, or when the variable is unset).
supersedes_args() {
  SUPERSEDES_ARGS=()
  local id="${1:-}"
  if [ -z "${MODE}" ] && [ -n "${id}" ]; then
    SUPERSEDES_ARGS=(--supersedes "${id}")
    if [ -n "${SIM_SUPERSEDES_NOTE:-}" ]; then
      SUPERSEDES_ARGS+=(--supersedes-note "${SIM_SUPERSEDES_NOTE}")
    fi
  fi
}

# The passive-axis decks are a deliberate subset of the mandated PVT matrix
# (no MOS bundles, no supply axis -- see each record's Corner matrix field),
# and sim/README.md requires the reason to travel with the record.
CAP_SUBSET_REASON="Passive-axis campaign, not a MOS or supply campaign: the DUT is ten capacitors with no active devices, so the five MOS process bundles are N/A; the cap axes (mimcap_* and moscap_*) step together via the typical / all-fast / all-slow bundles, and each device depends only on its own axis, so every device still gets its full min/typ/max envelope. The voltage axis is this deck's own 0 -> 3.63 V C-V ramp, which already spans the whole 3.3 V +/-10% control range, so supply is the sweep variable rather than an independent corner axis."
RES_SUBSET_REASON="Passive-axis campaign, not a MOS or supply campaign: the DUT is seven poly resistors with no active devices, so the five MOS process bundles are N/A and only the res_* axis is meaningful; the voltage axis is this deck's own 0 -> 1.0 V device sweep, which measures the voltage coefficient directly, so supply is not an independent corner axis."

echo "=== devchar-delay ==="
run_harness devchar-delay
echo
echo "=== devchar-cp ==="
run_harness devchar-cp
echo
echo "=== devchar-passives (capacitors) ==="
run_harness "${HERE}/devchar-passives/testbench" --subset-reason "${CAP_SUBSET_REASON}"
echo
echo "=== devchar-passives (resistors) ==="
run_harness "${HERE}/devchar-passives/testbench-res" --subset-reason "${RES_SUBSET_REASON}"
echo

# Campaign order matters only in that a campaign must not depend on a later
# one's output; each campaign mints its own append-only record(s). One does
# depend on an earlier one: the chain's retiming-margin reduction joins the
# dff record's setup/hold table, so divider-ratio-dff runs before
# divider-ratio-chain.
echo "=== divider-ratio-dff ==="
supersedes_args "${SIM_SUPERSEDES_DFF:-}"
DFF_LOG="$(mktemp)"
DFF_COMMITTED=""
trap 'rm -f "${DFF_LOG}" ${DFF_COMMITTED:+"${DFF_COMMITTED}"}' EXIT
run_harness divider-ratio-dff ${SUPERSEDES_ARGS[@]+"${SUPERSEDES_ARGS[@]}"} | tee "${DFF_LOG}"
echo
echo "=== divider-ratio-cell ==="
supersedes_args "${SIM_SUPERSEDES_CELL:-}"
run_harness divider-ratio-cell ${SUPERSEDES_ARGS[@]+"${SUPERSEDES_ARGS[@]}"}
echo
# A committed manifest cannot name the record id a run joins against, so the
# chain's join is passed here. Full mode: the setup/hold table THIS invocation's
# dff step reported (never a glob, which would pick up a concurrent run's
# table). --check: the newest table committed at HEAD, read from HEAD's blob
# (not the index or working tree), so a staged addition, an untracked local
# run or a local edit cannot change the input.
if [ -n "${MODE}" ]; then
  DFF_JOIN="$(git -C "${HERE}" ls-tree -r --name-only HEAD -- divider-ratio-dff/corners/ \
    | grep '/dff_setup_hold\.csv$' | sort | tail -n 1 || true)"
  if [ -n "${DFF_JOIN}" ]; then
    DFF_COMMITTED="$(mktemp)"
    git -C "${HERE}" show "HEAD:./${DFF_JOIN}" >"${DFF_COMMITTED}"
    DFF_JOIN="${DFF_COMMITTED}"
  fi
else
  DFF_JOIN="$(sed -n 's/^derived   : \(.*dff_setup_hold\.csv\)$/\1/p' "${DFF_LOG}" | tail -n 1)"
fi
if [ -z "${DFF_JOIN}" ] || [ ! -e "${DFF_JOIN}" ]; then
  echo "run-all.sh: no divider-ratio-dff setup/hold table for the chain to join" >&2
  exit 1
fi
echo "=== divider-ratio-chain ==="
supersedes_args "${SIM_SUPERSEDES_CHAIN:-}"
# --check keeps the chain's smoke run fast: the two 200 MHz points (divide-by-4
# and divide-by-64) exercise the DFF join, whereas the 10 MHz divide-by-64 point
# alone exceeds the simulator timeout on some hosts. A full run keeps every point.
CHAIN_SMOKE_ARGS=()
if [ -n "${MODE}" ]; then
  CHAIN_SMOKE_ARGS=(--axis point=f200n04,f200n64)
fi
run_harness divider-ratio-chain --join "dff=${DFF_JOIN}" \
  ${CHAIN_SMOKE_ARGS[@]+"${CHAIN_SMOKE_ARGS[@]}"} ${SUPERSEDES_ARGS[@]+"${SUPERSEDES_ARGS[@]}"}
echo
echo "=== lock-detector ==="
supersedes_args "${SIM_SUPERSEDES:-}"
run_harness lock-detector ${SUPERSEDES_ARGS[@]+"${SUPERSEDES_ARGS[@]}"}
echo

echo "All campaigns wired into this script are complete."
