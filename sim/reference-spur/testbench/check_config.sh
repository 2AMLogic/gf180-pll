#!/usr/bin/env bash
# gf180-pll :: reference-spur :: verify tb.json's configuration bits against
# sim/lib/pll_top_dut.sh, the single owner of that encoding.
#
# WHY THIS EXISTS.  sim/lib/pll_top_dut.sh owns three things a closed-loop
# campaign must not re-derive by hand: where the DUT netlist comes from, how
# the deck is assembled, and what the 22 static configuration bits MEAN.  The
# third is the dangerous one -- `divider_chain.sch`'s one-hot SEL / binary P
# encoding is easy to get subtly wrong in a way that still locks, at the wrong
# N (that helper's own header says so).
#
# A `sim/harness` campaign gets the first two for free and better: tb.json's
# `dut` key composes the same committed `design/netlist/pll_top.spice`, and the
# harness freezes a self-contained snapshot per record.  What it cannot do is
# call a bash function for the bit codes, because a JSON manifest is data.  So
# the codes are written into tb.json -- and this script asserts they are
# EXACTLY what the helper produces, rather than leaving a reader to trust that
# they look plausible.  Run it whenever the operating point changes.
#
#   ./check_config.sh      # prints each field and a PASS/FAIL verdict
#
# Exit 0 if every bit matches, 1 otherwise.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${HERE}/../../.." && pwd)"

# shellcheck source=/dev/null
. "${ROOT}/sim/lib/pll_top_dut.sh"

# The check itself lives in sim/lib/pll_top_dut.sh, shared with the other
# fixed-band campaigns.  The two trailing arguments are this campaign's
# operating point: VCO band 6 and Icp trim code 0.
cloop_check_static_config "${HERE}/tb.json" "${HERE}/tb_ref_spur.sp" 6 0
