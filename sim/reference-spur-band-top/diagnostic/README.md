# 200 MHz spur investigation

The November 22 run measured a reference spur above −55 dBc at 11 of 45 operating points. The binding measurement is the larger of the lower and upper sidebands on the PLL output in the final spectral window. The direct comparison uses unrounded values. [Original record](../records/20261122-174251-f9f5a7c.md)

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
for control in baseline c2-double ripple; do
    python3 "$diag/filter_control.py" "$work/margins" --control "$control"
done
python3 "$diag/pump_charge.py" "$work/charge"
python3 "$diag/pump_charge.py" "$work/late-skew" --measured-skew
for ps in 100 25; do
    for ref in dc pulse; do
        python3 "$diag/vco_control.py" "$work/null" --tmax-ps "$ps" --reference "$ref" -j 2
    done
done
```

`diagnose_spur.py` selects the 11 misses from the historical raw CSV. Use `--corner` to reproduce an individual point. The script uses the campaign grid, DUT export, stimulus, initial conditions, convergence tolerances, lock measures and spectral reducer. Frequency, N, trim and the per-corner band and seed match the campaign. `results.json` contains both sidebands, the early and late window scores, the residual drift, the zero-drift fit and its R², and the harness verdict. A successful ngspice exit can still yield a failing verdict.

| Control | Change to the loop |
| --- | --- |
| baseline | Original design |
| breakpoint | Add an electrically disconnected 25 MHz pulse source with an edge offset of 7.3 ns. It introduces solver breakpoints. |
| divider | Drive only the divider input through a unity-gain ideal voltage follower. Feedback continues to run. |
| buffer | Insert two transistor-level divider-domain inverters in that same path. |
| ripple | Increase the fixed MIM shunt capacitor C2 from one copy to five. |
| c2-double | Increase the C2 square plate from 31.4 to 44.4 µm on a side. |
| pump-quarter | Quarter the same six switch and dummy widths. |
| pump | Halve the widths of the pump's steering and dump switches and their dummies, preserving their width ratio. |

The diagnostic writes the REF, FB and CLK waveforms to `lock.dat`. It checks for one FB rise per reference cycle, absolute phase error ≤1 ns, and the output frequency over N CLK periods within 1000 ppm. `spectral_window_in_lock_hold` requires a consecutive run of at least 20 such cycles covering the final 16-cycle DFT window. This check is for a warm, seeded run. Row 9 starts at enable-release with Vctrl = 0 V.

## Independent controls

The isolated VCO uses the exported oscillator, a stiff DC tuning voltage at the configured seed, ideal rails and an unloaded clock output. The unused source is either DC or an electrically isolated pulse with the reference waveform. In each of two 640 ns windows, a fit to half-rail rising edges locates the free-running carrier. The Hann transform measures its sidebands at ±25 MHz using the campaign's cubic resampling and density. These runs contain no physical reference modulation path. They test the simulation and reduction at the same PVT and tune settings. Their numerical floor depends on the circuit being simulated. [Isolated VCO measurements](evidence/isolated-vco.csv)

The charge diagnostic uses the PFD and pump, the real lock detector's UP/DN input loading, the configured seed voltage and matched 200 ps PFD input edges at 25 MHz. Positive lag puts FB after REF. The ammeter integrates pump current over 60–140 ns and divides the result by two periods. The width columns measure the third UP and DN pulses at half rail. An empty width means the crossing was absent. The measured-skew control instead drives the wrapped delay recorded by the late historical REF-to-FB probe and reports the 25 MHz peak current component over the same two periods. A forced skew tests the charge path at that operating point. The closed loop can move to a different skew when switch sizes change. [Fixed-skew charge measurements](evidence/pump-charge.csv)

At each historical late skew, the charge-tone table gives the current fundamental, the measured filter impedance magnitude, and the local VCO slope. For the impedance, use the typical-passive curve at the point's temperature in the baseline `filter_control.py` output, interpolating linearly in frequency to 25 MHz and then in bias to the programmed control voltage. The first-order FM estimate is `20 log10(I1 × |Z| × Kvco / (2 fref))`, with peak current in amperes and gain in Hz/V. [Late-skew pump measurements](evidence/pump-late-skew.csv)

## Provenance

The as-built runs use commit `66ad9e077`, ngspice-47 with SPARSE 1.3, and gf180mcuD open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`. The nonlinear-capacitor environment probe passed. The simulator executable SHA-256 is `8b94cdad49b3cf0e3ff5ce20421ac44e9051e6aa4f1756d1d6144542ac3aaa3c`. The staged initialization SHA-256 is `d6efd5b23e4c9bcb6d97e0516269077b983e81ac453ca7ec74f412cfc0efd385`. The DUT and original stimulus SHA-256 values are `a7daa6a71578a134935427cb12bbe107811f4c148ffc3b23c7f0afbeeb51186d` and `9da0b8d632cfd8ccab690dfd4312b8f09e4e7fa669eb89e224dd0bd2f8303be2`.

The 45 programmed bands match the lowest band reaching 200 MHz in the requalified tuning curves. The rule selects band 6 at 34 points and band 7 at 11. The largest difference between programmed seed and linearly interpolated tune voltage is 1.6281 mV. [Requalified tuning curves](../../vco-tuning-range/records/20261118-021803-deb4ec0.md)

## Loop dynamics and acquisition

Each filter control ran the 99-point `loop-dynamics` bench. The table selects the 35 configured cells from its 140-cell trim cross-product. The settling column and the source CSV's `pass_lock` describe the fitted model's 1% settling time. [Configured cells](evidence/configured-margins.csv)

| C2 | Bandwidth range (kHz) | Maximum fc/fref | Minimum phase margin | Cells below 45° | Maximum model settling (µs) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 25.959–429.480 | 0.07718 | 47.41° | 0/35 | 71.05 |
| 44.4 µm square | 25.645–370.442 | 0.07389 | 45.80° | 0/35 | 72.82 |
| Five parallel copies | 24.714–269.313 | 0.06668 | 31.06° | 26/35 | 78.95 |

Row 9 requires acquisition from Vctrl = 0 V to a 20-cycle phase and frequency hold. The archived 270-point lock-time bench releases “cold” at 0.9 V and observes the lock-detector output. The current-pin rerun is outstanding in [#828](https://github.com/2AMLogic/gf180-pll/issues/828). Verifying the row also requires both PFD input edges and the output frequency from the specified release through the hold. The 1.049 ns miss at 100 MHz and the outstanding `ff`/27 °C/3.63 V band-5 measurement are tracked separately in [#1256](https://github.com/2AMLogic/gf180-pll/issues/1256).
