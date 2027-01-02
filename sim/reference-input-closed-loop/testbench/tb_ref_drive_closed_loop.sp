* gf180-pll :: reference-input-closed-loop :: cold-start lock and settled
* phase under the six legal 25 MHz REF waveforms (#499)
*
* DUT: `pll_top` -- the whole PLL, from design/pll_top.sch, committed as
* design/netlist/pll_top.spice and .include'd ahead of this fragment by the
* harness (`dut` in tb.json).  Nothing here re-implements a block, and nothing
* here wires the loop: the instance line below is sim/lib/pll_top_dut.sh's
* `cloop_instance` output, so a change to the loop's connectivity is a
* schematic diff rather than a silent divergence between campaigns.
*
* THIS DECK IS sim/lock-time's tb_lock_time_batch.sp WITH THE REFERENCE SOURCE
* REPLACED.  The supplies, the static configuration pins, the bias sources, the
* ring symmetry break, the released VCTRL clamp, the solver options and the
* transient controls are that deck's, and the transient is the batch-manifest
* port (#828) of it.  Two things differ, and only two:
*
*   1. THE START IS Vctrl = 0 V.  spec/pll.md's Lock criterion measures lock
*      time "from enable-release (cold start, Vctrl = 0)".  sim/lock-time's
*      cold profile clamps at 0.9 V; this deck clamps at `vctrl_ic` = 0 and
*      releases it the same way (a hard switch, Ron = 10 ohm, that opens
*      after `t_force` over a 10*tmax ramp).  pll_top has no enable pin, so
*      "enable-release" is read off the clamp.  The switch opens at the
*      midpoint of its control ramp (1.3 ns); the reduction measures lock time
*      from the ramp's END, `t_force + 10*tmax` = 1.8 ns.
*   2. THE REFERENCE WAVEFORM IS THE SWEPT AXIS.  The REF source carries the
*      same (vlo, vhi, trf, duty) parameterisation as
*      sim/reference-input-contract/testbench/tb_reference_input_contract.spice,
*      so the six variants -- wideal, wlevel, wedge, wd30, wd70, wworst -- are
*      byte-for-byte the waveforms the open-loop record 20261221-053627-de47ed5
*      drove.  As there, every pulse is PLACED BY ITS MID-RAIL CROSSING: the
*      pulse() delay is `tmid - 0.5*trf`, so the rising VDD/2 crossing of every
*      variant lands on tmid + k*period however slow its edge is, and the
*      applied phase is identical across the axis.  `pw = duty*period - trf`
*      is the width at the TOP of the pulse, so the mid-rail high span -- what
*      "duty cycle" means for a clock -- is `pw + trf = duty*period`.
*
* OPERATING POINT: 25 MHz REF, N = 4, 100 MHz CLK, Icp trim code 00 (one unit
* leg -- the code spec/pll.md's Icp trim-code rule REQUIRES at 25 MHz).  The
* VCO band and the lock-detector window trim are per corner, carried on the
* `op` sweep axis and selected by the normative rules in spec/pll.md
* (band-selection rule over 0.9-2.7 V; detector trim once per process at
* 27 C / 3.30 V).  tb.json's `grid` states which op point each of the 13
* corners runs and why those 13.
*
* WHAT IS WRITTEN.  `wrdata ref_drive_trace.csv v(ref) v(fb) v(clk)` -- the two
* PFD inputs and the output clock, at every internal timestep (<= the 100 ps
* ceiling), for the whole run.  derive.py pairs each REF rising VDD/2 crossing
* with the nearest FB rising VDD/2 crossing into a signed per-cycle phase
* error, and takes the last CLK rising crossing at or before that FB edge as
* the one that launched it.  CLK's frequency error is read from those CLK
* edges' own timestamps, N periods apart, and every FB period of a qualifying
* window must hold exactly N CLK edges.  It then searches for the FIRST 20
* consecutive cycles that meet both halves of the Lock criterion.  The
* late-window CLK and FB frequency cross-checks and the applied-stimulus
* checks use tb.json's raw_measures.  The DN guard uses the identity
* mean(DN) = b + mean(DN - b), with b the rounded control-block mean.
* Both averages use the same literal dn_from and dn_to times to preserve
* 0.9*tstop and tstop-1p through control-block substitution.
*
* Expects from the generated header (sim/harness):
*   .lib <corner> / .temp <temp_c>
*   .param vdd_val=<supply volts>  (also vdd_nom, temp_c)
*   .param iunit, fref, period, tmid, t_force, tstop, tstep, tmax   (manifest params)
*   .param b0_code b1_code b2_code, cpb0_code cpb1_code, ldt0_code..ldt3_code,
*        sel0_code..sel5_code, p0_code..p5_code, vctrl_ic              (`op` axis)
*   .param vlo, vhi, trf, duty, pw                                      (`w` axis)
*
*------------------------------------------------------------------ supplies
vvdd    vdd     0 dc 'vdd_val'
vvddvco vdd_vco 0 dc 'vdd_val'
vvdddiv vdd_div 0 dc 'vdd_val'
vgndvco gnd_vco 0 dc 0
vvss    vss     0 dc 0

*----------------------------------------------------------- reference clock
* The waveform under test.  See the header: placed by its mid-rail crossing,
* top-width parameterised so the mid-rail high span is duty*period.
vref ref 0 pulse('vlo' 'vhi' 'tmid-0.5*trf' 'trf' 'trf' 'pw' 'period')

*----------------------------------------------------- static configuration
* Every one of these is a real pin on pll_top: DR-001 Decision 2 keeps band
* select a static input with no calibration FSM, and Decision 3 does the same
* for N.  The `*_code` values are 0/1 and are encoded by
* sim/lib/pll_top_dut.sh, not by this deck.
vb0   b0   0 dc 'vdd_val*b0_code'
vb1   b1   0 dc 'vdd_val*b1_code'
vb2   b2   0 dc 'vdd_val*b2_code'
vcpb0 cpb0 0 dc 'vdd_val*cpb0_code'
vcpb1 cpb1 0 dc 'vdd_val*cpb1_code'

* Lock-detector window trim (DR-014, #411): a 4-bit STATIC process trim,
* set once at test and held for the life of the part.  The code per process
* bundle is the trim rule's (spec/pll.md), carried on the `op` axis.
vldt0 ldt0 0 dc 'vdd_val*ldt0_code'
vldt1 ldt1 0 dc 'vdd_val*ldt1_code'
vldt2 ldt2 0 dc 'vdd_val*ldt2_code'
vldt3 ldt3 0 dc 'vdd_val*ldt3_code'

vp0   p0   0 dc 'vdd_val*p0_code'
vp1   p1   0 dc 'vdd_val*p1_code'
vp2   p2   0 dc 'vdd_val*p2_code'
vp3   p3   0 dc 'vdd_val*p3_code'
vp4   p4   0 dc 'vdd_val*p4_code'
vp5   p5   0 dc 'vdd_val*p5_code'
vs0   sel0 0 dc 'vdd_val*sel0_code'
vs1   sel1 0 dc 'vdd_val*sel1_code'
vs2   sel2 0 dc 'vdd_val*sel2_code'
vs3   sel3 0 dc 'vdd_val*sel3_code'
vs4   sel4 0 dc 'vdd_val*sel4_code'
vs5   sel5 0 dc 'vdd_val*sel5_code'

* Charge-pump bias reference -- ideal current sources at 4x the unit-leg
* current, exactly as sim/lock-time, sim/pfd-deadzone and sim/devchar-cp drive
* the same four nodes (bias generation is out of scope for cp.sch).
iibn vdd ibn dc 'iunit'
iicn vdd icn dc 'iunit'
iibp ibp 0 dc 'iunit'
iicp icp 0 dc 'iunit'

*--------------------------------------------------------------------- DUT
* Generated by sim/lib/pll_top_dut.sh's `cloop_instance`, so the 36-port
* order is never transcribed by hand in a campaign.
xdut ref b0 b1 b2 cpb0 cpb1 ldt0 ldt1 ldt2 ldt3 p0 p1 p2 p3 p4 p5 sel0 sel1 sel2 sel3 sel4 sel5
+ ibn icn ibp icp clk divout fb lock vctrl vdd vdd_vco gnd_vco vdd_div vss
+ pll_top

* Break the ring's DC symmetry (sim/vco-tuning-range's technique; `uic` is
* deliberately NOT used: the bias generator must settle to its own operating
* point before t = 0).
.ic v(xdut.xvco.y1)=0 v(xdut.xvco.y2)='vdd_val' v(xdut.xvco.y3)=0
+ v(xdut.xvco.y4)='vdd_val' v(xdut.xvco.y5)=0

* Control-node start, WITHOUT `uic`.  Vctrl has a well-determined DC operating
* point (it is DC-connected through the charge pump's output impedance and the
* filter's own resistor to ground), so a bare `.ic v(vctrl)` would only seed
* the Newton iteration and NOT survive into the transient.  A hard, released
* clamp is used instead: a voltage-controlled switch ties VCTRL to `vctrl_ic`
* through a low Ron for the op solve and the first `t_force` of the transient,
* then opens (Roff) and the loop runs freely from there.  Here `vctrl_ic` = 0
* -- the Lock criterion's cold start.  The release transition spans 10*tmax
* because at the OLD 100 ps ramp (equal to the timestep ceiling) the Ron/Roff
* discontinuity fit in one ceiling-sized step and ngspice could not resolve it
* ("Timestep too small", 100 % reproducible at vctrl_ic = 0.9 V).  The
* ramp is complete at `t_force + 10*tmax`, which is the reduction's origin for
* lock time; with Vh = 0 the switch itself opens at the ramp's midpoint.
vsetv vsetnode 0 dc 'vctrl_ic'
vsctrl sctrl 0 pulse('vdd_val' 0 't_force' '10*tmax' '10*tmax' '2*tstop' '4*tstop')
sforce vctrl vsetnode sctrl 0 SWFORCE
.model SWFORCE SW(Ron=10 Roff=1G Vt='vdd_val/2' Vh=0)
