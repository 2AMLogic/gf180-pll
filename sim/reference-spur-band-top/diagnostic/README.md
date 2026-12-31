# 200 MHz spur investigation

The November 22 run measured a reference spur above −55 dBc at 11 of 45 operating points. The binding measurement is the larger of the lower and upper sidebands on the PLL output in the final spectral window. The direct comparison uses unrounded values. [Original record](../records/20261122-174251-f9f5a7c.md)

The candidate in `design/cp.sch` reduces the four steering and dump switches from 6 to 1.5 µm and both dummies from 3 to 0.75 µm. At the historical worst corner it measured −73.80 and −73.64 dBc with the 25 ps ceiling. The entire spectral window was in the phase and frequency hold, with 0.237 ns maximum absolute phase error. The generated PLL export is byte-identical to the DUT that produced this result (SHA-256 `8198fb2e845145f4df26593208d77ad533b2a22fe2c454763a7ace7048cfbd97`). This is one validated warm operating point. Qualification still requires timestep convergence, the 45-point in-lock grid and matched full-duration cold starts.

## Reproduce the measurements

Run these commands from the checkout root on a host with ngspice and the gf180mcuD PDK. Set `work` to a scratch directory with space for transistor-level waveforms. Each command creates its own output directory. The simulations retain the generated decks, logs and waveform data there.

```sh
work=$(mktemp -d)
diag=sim/reference-spur-band-top/diagnostic
export OMP_NUM_THREADS=1 OMP_THREAD_LIMIT=1
python3 sim/run_corners.py --check-env reference-spur-band-top
python3 "$diag/check_operating_points.py" > "$work/operating-points.csv"
python3 "$diag/diagnose_spur.py" "$work/coarse" --tmax-ps 100 -j 2
python3 "$diag/diagnose_spur.py" "$work/fine" --tmax-ps 25 -j 2
python3 "$diag/diagnose_spur.py" "$work/refinement" --tmax-ps 12 --worst-only
python3 "$diag/diagnose_spur.py" "$work/load" --control divider --worst-only
python3 "$diag/diagnose_spur.py" "$work/filter" --control ripple --worst-only
python3 "$diag/diagnose_spur.py" "$work/switches" --control pump --tmax-ps 25 --worst-only
python3 "$diag/diagnose_spur.py" "$work/grid-control" --control breakpoint --worst-only
python3 "$diag/diagnose_spur.py" "$work/settling" --worst-only --extra-windows 6
for control in baseline c2-double pump-quarter; do
    python3 "$diag/cold_start.py" "$work/cold" --corner sf_-40c_3.30v_b7vs1p525 \
        --control "$control" --duration-us 1.2
done
for control in baseline c2-double ripple; do
    python3 "$diag/filter_control.py" "$work/margins" --control "$control"
done
python3 "$diag/pump_charge.py" "$work/charge"
python3 "$diag/pump_charge.py" "$work/negative-skew" --fb-lag-ns -1
python3 "$diag/pump_charge.py" "$work/late-skew" --measured-skew
for control in baseline pump pump-quarter; do
    python3 "$diag/pump_compliance.py" "$work/dc" --control "$control"
    python3 "$diag/pump_margins.py" "$work/margins/baseline" "$work/dc/$control" "$work/pump-margins/$control"
done
for control in baseline pump-quarter; do
    python3 "$diag/pfd_recovery.py" "$work/recovery" --control "$control" -j 2
done
for ps in 100 25 12; do
    for ref in dc pulse; do
        python3 "$diag/vco_control.py" "$work/null" --tmax-ps "$ps" --reference "$ref" -j 2
    done
done
```

`diagnose_spur.py` selects the 11 misses from the historical raw CSV. Use `--corner` to reproduce an individual miss or `--all-corners` to run the same controls on the full 45-point grid. The script uses the campaign grid, DUT export, stimulus, initial conditions, convergence tolerances, lock measures and spectral reducer. Frequency, N, trim and the per-corner band and seed match the campaign. `results.json` contains both sidebands, the early and late window scores, the residual drift, the zero-drift fit and its R², and the harness verdict. A successful ngspice exit can still yield a failing verdict.

| Control | Change to the loop |
| --- | --- |
| baseline | Original design |
| breakpoint | Add an electrically disconnected 25 MHz pulse source with an edge offset of 7.3 ns. It introduces solver breakpoints. |
| divider | Drive only the divider input through a unity-gain ideal voltage follower. Feedback continues to run. |
| buffer | Insert two transistor-level divider-domain inverters in that same path. |
| ripple | Increase the fixed MIM shunt capacitor C2 from one copy to five. |
| sense-rc | Put a 30 × 1 µm 3 kΩ/square poly resistor between VCTRL and the VCO tune port and an 11 µm square MIM capacitor from that port to VSS. |
| c2-double | Increase the C2 square plate from 31.4 to 44.4 µm on a side. |
| pump-quarter | Quarter the same six switch and dummy widths. |
| pump | Halve the widths of the pump's steering and dump switches and their dummies, preserving their width ratio. |

On this branch use `--control pump-quarter --all-corners` to run the schematic candidate and `--control baseline --all-corners` to run the archived design at identical settings. The regular band-top campaign reads the candidate directly from the regenerated PLL export.

The diagnostic writes the REF, FB and CLK waveforms to `lock.dat`. It checks for one FB rise per reference cycle, absolute phase error ≤1 ns, and the output frequency over N CLK periods within 1000 ppm. `spectral_window_in_lock_hold` requires a consecutive run of at least 20 such cycles covering the final 16-cycle DFT window. This check is for a warm, seeded run. Row 9 starts at enable-release with Vctrl = 0 V.

## Independent controls

The isolated VCO uses the exported oscillator, a stiff DC tuning voltage at the configured seed, ideal rails and an unloaded clock output. The unused source is either DC or an electrically isolated pulse with the reference waveform. In each of two 640 ns windows, a fit to half-rail rising edges locates the free-running carrier. The Hann transform measures its sidebands at ±25 MHz using the campaign's cubic resampling and density. These runs contain no physical reference modulation path. At nominal PVT with a DC source, the worse apparent sideband in the second window moves from −50.66 dBc at 100 ps to −119.83 dBc at 25 ps. Across the eleven isolated oscillators the highest value in that same DC-source window at 25 ps is −77.44 dBc. With a 12 ps ceiling, the largest second-window sideband across the eleven isolated oscillators was −88.70 dBc with a DC source and −86.92 dBc with an electrically disconnected pulsed source. The numerical floor depends on the simulated circuit and window. [Isolated VCO measurements](evidence/isolated-vco.csv)

The charge diagnostic uses the PFD and pump, the real lock detector's UP/DN input loading, the configured seed voltage and matched 200 ps PFD input edges at 25 MHz. Positive lag puts FB after REF. The ammeter integrates pump current over 60–140 ns and divides the result by two periods. The width columns measure the third UP and DN pulses at half rail. An empty width means the crossing was absent. The measured-skew control instead drives the wrapped delay recorded by the late historical REF-to-FB probe and reports the 25 MHz peak current component over the same two periods. A forced skew tests the charge path at that operating point. The closed loop can move to a different skew when switch sizes change. [Fixed-skew charge measurements](evidence/pump-charge.csv)

At each historical late skew, the charge-tone table gives the current fundamental, the measured filter impedance magnitude, and the local VCO slope. For the impedance, use the typical-passive curve at the point's temperature in the baseline `filter_control.py` output, interpolating linearly in frequency to 25 MHz and then in bias to the programmed control voltage. The first-order FM estimate is `20 log10(I1 × |Z| × Kvco / (2 fref))`, with peak current in amperes and gain in Hz/V. [Late-skew pump measurements](evidence/pump-late-skew.csv)

At zero imposed skew, halving the switches reduces absolute per-cycle charge at all eleven corners. At `fs`/27 °C/3.30 V the as-built pump delivers −69.95 fC and the third DN pulse never crosses half rail. Its charge result includes that missed pulse. At the historical worst corner, Q changes from −2.208 to −0.429 fC. Holding FB at the *old* late skew instead gives a larger 25 MHz pump-current tone with the narrower switches. The closed-loop phase matters to interpreting the width change.

With the two PFD inputs driven at opposite ends of the allowed static phase range (FB lag of −1 and +1 ns), the signed pump charge brackets zero at 3/11 as-built points, 11/11 half-width points and 11/11 quarter-width points. This measures the charge response to imposed phase. The closed loop sets its own phase and control voltage. [Negative-skew control](evidence/pump-negative-skew.csv)

The standard PFD dead-zone sweep (trim code 2 at 1.65 V control bias) compared the original and quarter-width switches at nominal PVT, the slow/cold 2.97 V recovery corner and the worst spur corner. All six cell verdicts passed the near-to-wide phase-to-charge gain ratio and pulse-presence criteria. The candidate reduced the near-zero gain at all three points. At the worst spur corner the ratio moved from 1.3564 to 1.0083 against a 0.5 minimum. [PFD recovery measurements](evidence/pfd-recovery.csv)

The as-built, half-width and quarter-width switches each passed all 180 DC compliance cells. The minimum high-side cascode headroom was 0.335, 0.323 and 0.299 V, respectively. Across the grid, mid-voltage source/sink current changed by at most 0.0075% for half width and 0.0225% for quarter width. These are static measurements.

## Provenance

The diagnostic takes the original PLL export from the immutable November 22 snapshot and checks its SHA-256 before applying each control. The as-built runs use commit `66ad9e077`, ngspice-47 with SPARSE 1.3, and gf180mcuD open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`. The nonlinear-capacitor environment probe passed. The simulator executable SHA-256 is `8b94cdad49b3cf0e3ff5ce20421ac44e9051e6aa4f1756d1d6144542ac3aaa3c`. The staged initialization SHA-256 is `d6efd5b23e4c9bcb6d97e0516269077b983e81ac453ca7ec74f412cfc0efd385`. The DUT and original stimulus SHA-256 values are `a7daa6a71578a134935427cb12bbe107811f4c148ffc3b23c7f0afbeeb51186d` and `9da0b8d632cfd8ccab690dfd4312b8f09e4e7fa669eb89e224dd0bd2f8303be2`.

The 45 programmed bands match the lowest band reaching 200 MHz in the requalified tuning curves. The rule selects band 6 at 34 points and band 7 at 11. The largest difference between programmed seed and linearly interpolated tune voltage is 1.6281 mV. [Requalified tuning curves](../../vco-tuning-range/records/20261118-021803-deb4ec0.md)

## Loop dynamics and acquisition

Each filter control ran the 99-point `loop-dynamics` bench. The table selects the 35 configured cells from its 140-cell trim cross-product. The settling column and the source CSV's `pass_lock` describe the fitted model's 1% settling time. [Configured cells](evidence/configured-margins.csv)

| C2 | Bandwidth range (kHz) | Maximum fc/fref | Minimum phase margin | Cells below 45° | Maximum model settling (µs) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 25.959–429.480 | 0.07718 | 47.41° | 0/35 | 71.05 |
| 44.4 µm square | 25.645–370.442 | 0.07389 | 45.80° | 0/35 | 72.82 |
| Five parallel copies | 24.714–269.313 | 0.06668 | 31.06° | 26/35 | 78.95 |

For each pump width, the DC compliance sweeps also supplied the six source and sink currents at low, mid and high VCTRL to the standard loop-dynamics reduction. These comparisons share the 99 as-built filter runs and the campaign's pinned VCO-gain input. All 35 configured cells met the phase-margin and bandwidth ceilings with each width. Across as-built, half-width and quarter-width runs the minimum PM was 47.4137°, 47.4134° and 47.4127°, respectively. Maximum bandwidth moved from 429.480 to 429.472 and 429.458 kHz. The effective gain for pulses close to zero phase also depends on switching charge, which the DC-current loop model does not measure. [Pump-width margin comparison](evidence/pump-margins.csv)

Row 9 requires acquisition from Vctrl = 0 V to a 20-cycle phase and frequency hold. The archived 270-point lock-time bench releases “cold” at 0.9 V and observes the lock-detector output. The current-pin rerun is outstanding in [#828](https://github.com/2AMLogic/gf180-pll/issues/828). Verifying the row also requires both PFD input edges and the output frequency from the specified release through the hold. The 1.049 ns miss at 100 MHz and the outstanding `ff`/27 °C/3.63 V band-5 measurement are tracked separately in [#1256](https://github.com/2AMLogic/gf180-pll/issues/1256).

The cold-start diagnostic uses the lock-time bench's switched clamp, its measured half-rail release time, and the 200 MHz campaign's band, divider and trim settings. The clamp setpoint is 0 V. On the historical worst corner the clamp released at 1.3 ns, with an absolute error below 0.05 µV on the clamped control voltage. After 1.2 µs VCTRL reached 76.74 mV as built, 74.29 mV with the 44.4 µm C2 plate and 92.94 mV with the quarter-width pump. None of the three traces contains a qualifying cycle. The pilots exercise the measurement from release through early slew. To measure acquisition, omit `--duration-us 1.2` to capture 101 µs after release. The result reports time to the start of the first qualifying 20-cycle hold. [Cold-start pilots](evidence/cold-start-pilot.csv)

## Direct observation at the historical worst corner

The unchanged `sf`/−40 °C/3.30 V band-7 DUT reproduces the November record at its 100 ps limit. The last scored window spans 7.00–7.64 µs. Its lower and upper lines are at 175 and 225 MHz. The first-order estimate uses the measured 25 MHz component on VCTRL and the slope of the matching VCO tuning curve.

| Maximum step (ps) | Lower (dBc) | Upper (dBc) | VCTRL tone, peak (mV) | FM estimate (dBc) | Drift (fC/cycle) | Late phase (ns) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | −49.693 | −50.155 | 0.1821 | −67.56 | −0.295 | 2.128 |
| 50 | −61.603 | −61.116 | 0.1474 | −69.39 | +0.333 | 1.880 |
| 25 | −70.416 | −70.424 | 0.1481 | −69.35 | +0.031 | 1.909 |

The worse sideband changes by 20.72 dB from 100 to 25 ps. The control-voltage estimate changes by 1.79 dB. At 100 ps the eight windows span −58.64 to −47.42 dBc, and the regression of sideband amplitude against drift charge has R² = 0.018. Extrapolating that fit to zero drift cannot support a repair decision. At 25 ps the independent edge-timing cross-check gives −71.19 dBc.

Disconnecting the divider's reverse loading at 100 ps moves the worse sideband to −50.78 dBc. Five copies of C2 reduce the VCTRL tone to 0.0451 mV at 100 ps and 0.0362 mV at 25 ps. The corresponding output results are −53.40 and −76.70 dBc. Both five-copy runs fail the campaign's independent feedback-frequency check, and the configured phase-margin sweep rules this capacitor out. The 44.4 µm plate preserves at least 45.80° of modeled phase margin, but its 100 ps worst-corner output still measures −51.366 dBc and the stored trace has zero qualifying lock cycles.

An exact 100 ps replay saved the internal clock nodes and the REF/FB/CLK traces. The worse sideband in the same window is −58.92 dBc on ring node Y5, −54.55 dBc at buffer node NB2, and −49.69 dBc at CLK. The replay reproduces the original output sidebands. A disconnected pulse source in the full circuit moves the worse sideband by 0.18 dB. Adding two physical divider-input inverters yields −47.96 dBc. These observations locate a change through the output stages at the coarse timestep. The timestep refinement tests whether its magnitude is reliable.

The 100 ps edge trace contains zero complete qualifying cycles in the stored interval. In the scored window the maximum absolute phase error is 2.130 ns and the maximum per-reference-cycle frequency error is 1,028 ppm. Each as-built late phase sample above exceeds 1 ns inside the scored window. In the November archive the absolute wrapped phase, `abs((phi_b + 20 ns) mod 40 ns − 20 ns)`, exceeds 1 ns at this probe in 39/45 cells, including 9/11 spur misses. The remaining six samples cannot establish a 20-cycle hold. Earlier and later windows, solver refinement and direct phase traces are necessary to distinguish acquisition from a steady physical spur.

## Comparison over the eleven historical misses

The unchanged 100 ps replay completed at 11/11 historical misses. Of those, 11 match the archived direct level within 0.000001 dB. At 25 ps, 9 of 9 completed replays had both sidebands ≤ −55 dBc. The edge-hold column in the detailed CSV is filled only when REF and FB waveforms were captured. A passing manifest verdict uses the campaign's original tracking checks. [Closed-loop measurements](evidence/closed-loop.csv) · [Per-window results at the historical worst corner](evidence/worst-windows.csv)

The table lists every historical miss. A dash indicates a full warm-run result was unavailable on this host. The last column estimates only the control-voltage FM contribution from a separate pump measurement driven at the recorded late skew.

| PVT and operating point | November direct (dBc) | Local 100 ps (dBc) | Local 25 ps (dBc) | Driven pump FM estimate (dBc) |
| --- | ---: | ---: | ---: | ---: |
| `typical_27c_2.97v_b6vs2p026` | -53.3755 | -53.3755 | -71.4894 | -70.90 |
| `typical_27c_3.30v_b6vs2p417` | -54.9998 | -54.9998 | -76.3672 | -71.54 |
| `typical_27c_3.63v_b7vs1p570` | -54.2136 | -54.2136 | — | -58.24 |
| `ff_-40c_2.97v_b6vs2p427` | -53.4684 | -53.4684 | — | -78.05 |
| `ff_-40c_3.63v_b7vs1p886` | -53.5130 | -53.5130 | -71.8316 | -69.61 |
| `ss_-40c_3.30v_b6vs2p501` | -53.8576 | -53.8576 | -76.0036 | -71.16 |
| `fs_27c_3.30v_b6vs2p374` | -52.5487 | -52.5487 | -70.5562 | -66.64 |
| `fs_27c_3.63v_b7vs1p554` | -52.6824 | -52.6824 | -67.7233 | -63.81 |
| `sf_-40c_3.30v_b7vs1p525` | -49.6926 | -49.6926 | -70.4165 | -67.49 |
| `sf_27c_3.63v_b7vs1p583` | -53.1741 | -53.1741 | -62.9702 | -59.32 |
| `sf_125c_3.30v_b6vs2p150` | -53.5880 | -53.5880 | -89.1830 | -82.17 |

Two 25 ps replays, `ff`/−40 °C/2.97 V and `typical`/27 °C/3.63 V, hit the two-hour local per-point limit at 7.868 and 7.951 µs, respectively, before waveform writeout at 8 µs. The 12 ps as-built worst-corner run, the 25 ps half-width pump run and the 25 ps isolated tune-port RC run also timed out. Their output spectra are unavailable. A fresh 45-point in-lock record and a matched cold-start regression remain outstanding.

### Lock coverage of the refined runs

The late phase sample exceeded 1 ns in 7/9 completed as-built 25 ps replays. Full REF/FB/CLK traces were recorded at 6 of these points. The final spectral window was covered by a qualifying 20-cycle hold at 2/6. The qualifying points were `ff_-40c_3.63v_b7vs1p886`, `sf_125c_3.30v_b6vs2p150`.

At the historical worst, extending the unchanged 100 ps run by 3.84 µs moved the final analysis to 10.84–11.48 µs. The lower and upper sidebands measured -48.398 and -48.249 dBc. The late wrapped phase error was 2.040 ns. The longest qualifying stretch in the stored trace was 0 cycles.

Quarter-width switches at the historical worst gave -73.796 and -73.643 dBc at 25 ps. The maximum absolute phase error in the scored window was 0.237 ns. The window met the 20-cycle hold.
