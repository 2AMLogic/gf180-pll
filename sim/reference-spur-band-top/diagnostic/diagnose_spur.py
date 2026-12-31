#!/usr/bin/env python3
"""Compare controlled circuit and solver changes at the 11 historical misses."""
import argparse
import csv
from dataclasses import replace
import hashlib
import json
import math
import re
from pathlib import Path
import sys

CAMPAIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CAMPAIGN.parent))
from harness import pdk, report, runner, testbench
from harness.derived import RawFile, load_module
from lock_window import check_trace
from check_operating_points import RULE, read_curves

BASELINE = CAMPAIGN / "corners/20261122-174251-f9f5a7c/raw_measures.csv"


def baseline_dut():
    """Read the original PLL export verbatim from the frozen campaign record."""
    snapshot = CAMPAIGN / "netlist-snapshots/20261122-174251-f9f5a7c.spice"
    digest = "a7daa6a71578a134935427cb12bbe107811f4c148ffc3b23c7f0afbeeb51186d"
    marker = f"* ---- design/netlist/pll_top.spice (sha256 {digest})\n"
    _, found, tail = snapshot.read_text().partition(marker)
    source, _, _ = tail.partition("* ---- sim/reference-spur-band-top/testbench/")
    if not found or hashlib.sha256(source.encode()).hexdigest() != digest:
        raise ValueError(f"missing original PLL export in {snapshot}")
    return source


def pump_width(dut, scale):
    # Resize the steering pair, dump switches and dummies together.
    def scaled(match):
        return f"{match[1]}{float(match[2]) * scale:g}u"

    pattern = r"^(XM(?:SWDN|SWUP|DMPDN|DMPUP|DUMN|DUMP) .*? W=)([0-9.]+)u"
    dut, count = re.subn(pattern, scaled, dut, flags=re.M)
    if count != 6:
        raise ValueError(f"expected six pump switches, found {count}")
    return dut


def circuit_control(dut, control):
    if control in ("baseline", "breakpoint"):
        return dut
    if control == "pump":
        return pump_width(dut, 0.5)
    if control == "pump-quarter":
        return pump_width(dut, 0.25)
    if control == "divider":
        # Unilateral voltage follower at the first divider input. The divider
        # still receives the clock and generates feedback.
        original = "XDIV CLK P0"
        replacement = "Ediag DIVCLK VSS CLK VSS 1\nXDIV DIVCLK P0"
    elif control == "buffer":
        original = "XDIV CLK P0"
        replacement = ("Xiso1 CLK CLKB VDD_DIV VSS inv_3v3\n"
                       "Xiso2 CLKB DIVCLK VDD_DIV VSS inv2x_3v3\n"
                       "XDIV DIVCLK P0")
    elif control == "sense-rc":
        # Isolate the VCO tune input at reference frequencies. The pump still
        # drives its original loop filter directly.
        original = "XVCO VCTRL B0 B1"
        replacement = ("XRFILT VCTRL VSENSE VSS ppolyf_u_3k r_width=1u r_length=30u m=1\n"
                       "XCFILT VSENSE VSS cap_mim_2f0_m4m5_noshield c_width=11u c_length=11u m=1\n"
                       "XVCO VSENSE B0 B1")
    elif control == "c2-double":
        # Double the nominal MIM area using one square plate.
        original = "c_width=31.4u c_length=31.4u m=1"
        replacement = "c_width=44.4u c_length=44.4u m=1"
    elif control == "ripple":
        # Parallel four additional copies of C2. This is a mechanism probe;
        # changing C2 may change the loop dynamics and residual settling.
        original = "c_width=31.4u c_length=31.4u m=1"
        replacement = "c_width=31.4u c_length=31.4u m=5"
    else:
        raise ValueError(f"unknown circuit control {control}")
    if dut.count(original) != 1:
        raise ValueError(f"Expected exactly one {original!r} in PLL export")
    return dut.replace(original, replacement)


def stage_sidebands(path, reduction, fref, nratio, window):
    raw = RawFile("stages.dat", path, ("t", "y5", "nb2"))
    measured = {}
    for node in ("y5", "nb2"):
        amplitudes = reduction.harmonic_amplitudes(raw.column("t"), raw.column(node), fref,
                                                  *window, kmax=nratio + 1)
        carrier = amplitudes[nratio]
        for name, index in (("lower", nratio - 1), ("upper", nratio + 1)):
            measured[f"{node}_{name}_dbc"] = 20 * math.log10(amplitudes[index] / carrier)
    return measured


def historical_misses():
    with BASELINE.open() as src:
        misses = {r["corner_id"]: float(r["spur_dbc"]) for r in csv.DictReader(src)
                  if float(r["spur_dbc"]) > -55}
    if len(misses) != 11:
        raise ValueError("expected 11 misses in the source record")
    return misses


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="scratch directory for decks, logs and results")
    parser.add_argument("--control", default="baseline",
                        choices=["baseline", "breakpoint", "divider", "buffer", "ripple", "c2-double",
                                 "pump", "pump-quarter", "sense-rc"])
    parser.add_argument("--tmax-ps", type=int, choices=[100, 50, 25, 12], default=100)
    parser.add_argument("--extra-windows", type=int, default=0,
                        help="extend the run and late probe by whole spectral windows")
    subset = parser.add_mutually_exclusive_group()
    subset.add_argument("--all-corners", action="store_true", help="use the full 45-point campaign grid")
    subset.add_argument("--worst-only", action="store_true")
    subset.add_argument("--other-misses", action="store_true")
    subset.add_argument("--corner", action="append", help="select a historical miss (repeatable)")
    parser.add_argument("--timeout", type=int, default=7200, help="per-point timeout in seconds")
    parser.add_argument("-j", type=int, default=1)
    args = parser.parse_args()

    if args.timeout <= 0 or args.j <= 0:
        parser.error("--timeout and -j must be positive")
    tb = testbench.load(CAMPAIGN / "testbench")
    grid = tb.declared_grid()
    misses = historical_misses()
    selected = set(misses)
    worst = max(misses, key=misses.get)
    if args.all_corners:
        selected = {p.corner_id for p in grid}
        if len(selected) != 45:
            raise ValueError("expected the full 45-point campaign grid")
    elif args.worst_only:
        selected = {worst}
    elif args.other_misses:
        selected.remove(worst)
    elif args.corner:
        selected = set(args.corner)
        unknown = selected - set(misses)
        if unknown:
            parser.error(f"not a historical miss: {sorted(unknown)}")
    points = [p for p in grid if p.corner_id in selected]
    if len(points) != len(selected):
        raise ValueError("source record and manifest operating points differ")

    if args.extra_windows < 0:
        parser.error("--extra-windows must be nonnegative")
    suffix = f"-plus{args.extra_windows}windows" if args.extra_windows else ""
    work = args.out.resolve() / f"{args.control}-{args.tmax_ps}ps{suffix}"
    work.mkdir(parents=True)
    dut = circuit_control(baseline_dut(), args.control)
    path = work / "dut.spice"
    path.write_text(dut)
    params = {**tb.params, "ktmax": f"{args.tmax_ps}p"}
    if args.extra_windows:
        extension = args.extra_windows * float(params["wcyc"]) / float(params["fref"])
        for end in ("ktstop", "wb", "tb"):
            params[end] = f"{float(params[end]) + extension:.12g}"
    tb = replace(tb, dut=(path,), params=params,
                 analyses=("save v(xdut.xvco.y5) v(xdut.xvco.nb2)", *tb.analyses,
                           "wrdata lock.dat v(ref) v(fb) v(clk)",
                           "wrdata stages.dat v(xdut.xvco.y5) v(xdut.xvco.nb2)"))
    if args.control == "breakpoint":
        # This source is electrically isolated. Its pulse edges can affect the
        # variable-step integration grid without injecting charge into the DUT.
        stimulus = work / "stim.sp"
        stimulus.write_text(tb.netlist.read_text() +
                            "\nVunused UNUSED 0 pulse(0 1 7.3n 200p 200p 20n 40n)\n")
        tb = replace(tb, netlist=stimulus)
    installation = pdk.find_pdk()
    results = runner.run_grid(tb, installation, points, work, args.j, timeout_s=args.timeout)
    verdicts = report.point_verdicts(tb, results)
    reduction = load_module(CAMPAIGN.parent / "reference-spur/testbench/derive.py")
    window = reduction.window_bounds(tb.params)[-1]
    curves = read_curves()
    rows = []
    for r in results:
        print(r.point.corner_id, r.status, r.message, r.measurements.get("spur_dbc"), flush=True)
        extra = {}
        if r.status == "ok":
            extra = check_trace(work / (r.point.corner_id + ".d") / "lock.dat", r.point.vdd,
                               float(tb.params["fref"]), int(tb.params["nratio"]), window)
            wave = r.raw_files["spur.dat"]
            fref = float(tb.params["fref"])
            ratio = int(tb.params["nratio"])
            extra.update(stage_sidebands(work / (r.point.corner_id + ".d") / "stages.dat",
                                         reduction, fref, ratio, window))
            target = fref * ratio
            _, _, gain = RULE.select_band(curves, (r.point.corner.name, r.point.temp_c, r.point.vdd),
                                          target)
            amplitude = reduction.harmonic_amplitudes(wave.column("t"), wave.column("vctrl"),
                                                      fref, *window, kmax=1)[1]
            extra["vctrl_tone_mv_peak"] = 1e3 * amplitude
            extra["small_signal_fm_estimate_dbc"] = (20 * math.log10(gain * amplitude / (2 * fref))
                                                     if amplitude > 0 and args.control != "sense-rc" else None)
        rows.append({"corner_id": r.point.corner_id, "status": r.status, "message": r.message,
                     "simulator": r.simulator, "solver": r.solver, "init": r.init,
                     "dut_sha256": hashlib.sha256(dut.encode()).hexdigest(),
                     "pdk": installation.variant, "open_pdks": installation.version,
                     "verdict": verdicts[r.point.corner_id], "seconds": r.seconds, **r.measurements, **extra})
    (work / "results.json").write_text(json.dumps(rows, indent=2) + "\n")
    return int(any(r.status != "ok" for r in results))


if __name__ == "__main__":
    sys.exit(main())
