#!/usr/bin/env python3
"""gf180-pll :: vco-tuning-range :: period/TIE extraction from tb_vco_supply_jitter.

Reads the `jit.dat` written by the testbench's `.control` block (columns: time,
v(clkq) quiet, v(clks) stepped supply, v(clkr) rippled supply) and reduces the
three channels to the jitter metrics the record reports. The arithmetic --
interpolated half-supply crossings, the period / TIE statistics, the pre/post
step split and the quasi-static ripple predictions -- is
`testbench-supply/derive_supply.py :: extract_jitter`, the module the
`sim/harness` campaign runs; this script is the manual-invocation front end
`run_supply.sh` calls, kept so the superseded record's runner still reproduces
its own CSVs. See `derive_supply.py`'s docstring for what each metric is and
why crossings rather than `.meas`.

Usage:
  jitter_extract.py <jit.dat> <vsup> <tsettle> <tstepon> <astep> <arip> <frip>
                    <periods-csv-out>
Prints one CSV row (no header) on stdout; writes the full period/TIE sequences
to <periods-csv-out> so a record can commit the sequence as evidence.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness.derived import load_module  # noqa: E402

_HERE = Path(__file__).resolve().parent
# `_numeric.read_columns` rather than `derive_supply.read_columns`: the latter
# prefixes the bad-column-count error with the path, and this exit's wording
# predates it.
_numeric = load_module(_HERE / "_numeric.py")
read_columns = _numeric.read_columns
_derive = load_module(_HERE.parent / "testbench-supply" / "derive_supply.py")
extract_jitter = _derive.extract_jitter

#: The stdout row, in order: the 21 metric columns `supply_jitter.csv` carries
#: after its point-locator columns.
COLUMNS = (
    "quiet_f_hz", "quiet_tj_pp_s", "quiet_tj_rms_s", "quiet_c2c_rms_s",
    "quiet_tie_pp_s", "quiet_tie_rms_s",
    "step_f_pre_hz", "step_f_post_hz", "step_df_hz", "step_kvdd_hz_per_v",
    "step_tie_per_us_s",
    "rip_f_hz", "rip_tj_pp_s", "rip_tj_rms_s", "rip_c2c_rms_s",
    "rip_tie_pp_s", "rip_tie_rms_s",
    "rip_tie_pp_pred_s", "rip_tj_pp_pred_s", "quiet_cycles", "rip_cycles",
)

#: Predictions `extract_jitter` omits when the run has no ripple (`arip` or
#: `frip` zero); the row has always carried 0 for them.
_ZERO_WITHOUT_RIPPLE = ("rip_tie_pp_pred_s", "rip_tj_pp_pred_s")


def main():
    (dat, vsup, tsettle, tstepon, astep, arip, frip, pout) = sys.argv[1:9]
    vsup, tsettle, tstepon = float(vsup), float(tsettle), float(tstepon)
    astep, arip, frip = float(astep), float(arip), float(frip)

    try:
        t, ys = read_columns(dat)
    except ValueError as exc:
        # Deliberately no path suffix: the pre-dedup wording of the
        # bad-column-count exit carried none, and this stays byte-identical.
        raise SystemExit("jitter_extract: %s" % exc)
    if not t:
        raise SystemExit("jitter_extract: no numeric rows in %s" % dat)
    metrics = extract_jitter(
        t, ys[0], ys[1], ys[2], vsup, tsettle, tstepon, astep, arip, frip,
        with_sequences=True,
    )
    # A channel with too few crossings leaves extract_jitter without a result
    # (or without the stepped channel); a step outside the window leaves the
    # step columns out. Both are data to the harness and fatal here.
    if metrics is None or metrics["_seq"][1] is None:
        raise SystemExit("jitter_extract: too few crossings (deck window too short)")
    if "step_f_pre_hz" not in metrics:
        raise SystemExit("jitter_extract: step lands outside the measured window")

    mq, ms, mr = metrics["_seq"]
    with open(pout, "w") as fh:
        fh.write("# per-cycle period and TIE sequences, one row per measured cycle\n")
        fh.write("# vsup=%g tsettle=%g tstepon=%g astep=%g arip=%g frip=%g\n"
                 % (vsup, tsettle, tstepon, astep, arip, frip))
        fh.write("cycle,quiet_t_s,quiet_period_s,quiet_tie_s,")
        fh.write("step_t_s,step_period_s,step_tie_s,")
        fh.write("ripple_t_s,ripple_period_s,ripple_tie_s\n")
        n = min(len(mq["per"]), len(ms["per"]), len(mr["per"]))
        for i in range(n):
            fh.write(
                "%d,%.10g,%.6g,%.6g,%.10g,%.6g,%.6g,%.10g,%.6g,%.6g\n"
                % (i, mq["ts"][i], mq["per"][i], mq["tie"][i],
                   ms["ts"][i], ms["per"][i], ms["tie"][i],
                   mr["ts"][i], mr["per"][i], mr["tie"][i])
            )

    for name in _ZERO_WITHOUT_RIPPLE:
        metrics.setdefault(name, 0.0)
    sys.stdout.write(",".join("%.6g" % metrics[c] for c in COLUMNS) + "\n")


if __name__ == "__main__":
    main()
