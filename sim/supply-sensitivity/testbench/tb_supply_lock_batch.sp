* gf180-pll :: supply-sensitivity :: locked steady-state deck -- batch-manifest port (#828)
*
* THIS IS tb_supply_lock.sp, the campaign's steady-state deck since its first
* record (20260801-024935-c4fe724), with exactly four things moved into
* tb.json because the harness owns them:
*
*   - `.option rshunt/itl4/reltol/abstol/vntol` -> the manifest's `options`
*   - the `.control` block's `tran`           -> the manifest's `analyses`
*   - every `.meas` card                      -> the manifest's `raw_measures`
*   - `.csparam c_tstep/c_tstop/c_tmax`       -> gone (the manifest substitutes
*                                               `{tstep} {tstop} {tmax}` into
*                                               its own analysis line)
*
* and one rename: the rail is the harness's `vdd_val`, not a runner-supplied
* `vsup`.  Every source, every `.ic`, the DUT instance line and the solver
* settings are those of the legacy deck; the header commentary that explains
* them is not repeated here -- read tb_supply_lock.sp.
*
* WHAT THIS DECK MEASURES.  One PVT point, the loop held in lock at a fixed
* output frequency, long enough for the loop's slowest pole to settle, and then
* read out in a late window for
*
*   1. output frequency and the residual frequency error         (#14 crit. 1)
*   2. static phase offset, two independent ways                 (#14 crit. 2)
*        (a) the REF -> FB edge skew the loop stands off, and
*        (b) the UP/DN pulse-WIDTH difference at the PFD that produces it
*   3. per-domain supply current with the loop locked            (#14 crit. 4)
*
* WARM START.  Both loop-filter nodes (VCTRL and the series capacitor's node
* NZ) are pre-charged with `.ic` to `vctrl0` -- this corner's in-loop-calibrated
* lock voltage (tb.json's `op` axis, from the calibration record
* sim/supply-sensitivity/testbench-vpre/ writes).  Pre-charging VCTRL alone is
* NOT a warm start: the loop's state lives on C1, and leaving NZ at 0 V is a
* cold-start acquisition ramp at every corner.
*
* `rforce` is the calibration switch the pre-pass manifest sets to a milliohm
* so this same deck becomes the open-loop f(Vctrl) measurement it solves:
* 1e15 ohm here, i.e. not there, and the deck is the closed loop.
*
* Expects from the generated header (sim/harness):
*   .lib <corner sections>   .temp <temp_c>   .param vdd_val=<volts>
* and from the manifest, one .param each:
*   fref        reference frequency, Hz
*   nratio      the divide ratio the SEL/P bits encode (reported, not applied)
*   vctrl0      warm-start control voltage for this corner, V
*   rforce      1e15 (closed loop) or ~1m (VCTRL forced to vctrl0, open loop)
*   b*_code     VCO band select bits        (sim/lib/pll_top_dut.sh)
*   cpb*_code   charge-pump Icp trim bits   (   "   )
*   ldt*_code   lock-detector window trim bits (DR-014, #411)
*   sel*_code, p*_code   divider chain-length / modulus bits   (   "   )
*   tstop, tstep, tmax   transient controls
*   ta, tb      the two late measurement instants

*--------------------------------------------------------------- stimulus ---
* Charge-pump bias references: four ideal sources at 4x the unit-leg current,
* exactly as every other charge-pump campaign in this repo drives them.  The
* bias generator is a separate, not-yet-designed block (design/README.md), so
* driving these ideally keeps the measured supply sensitivity the LOOP's own
* rather than folding in the supply sensitivity of a reference that has no
* design behind it yet.  That is a stated limitation of every number below.
.param iunit=8u

.param tref='1/fref'
.param tstart='0.5*tref'

* Three supply domains, one rail.  They are separate PINS on pll_top (the VCO
* has its own VDD_VCO/GND_VCO pair) so the per-domain current is separable,
* but they are tied to ONE source here because the block has one package
* supply: a supply-sensitivity claim about a rail that moved only under the
* VCO would not be a claim about this block.
vvdd     vdd     0 dc 'vdd_val'
vvddvco  vdd_vco 0 dc 'vdd_val'
vvdddiv  vdd_div 0 dc 'vdd_val'
vgndvco  gnd_vco 0 dc 0
vvss     vss     0 dc 0

* Reference clock, 200 ps edges (not an ideal step, which flatters every delay
* in the PFD's set path -- same reason sim/pfd-deadzone uses finite edges).
* The reference amplitude tracks the supply, because a real reference on this
* die is a CMOS input at the same rail; an amplitude-fixed reference would
* hide part of the supply sensitivity in the input receiver.
vref ref 0 pulse(0 'vdd_val' 'tstart' 200p 200p '0.5*tref' 'tref')

* Static configuration.  DR-001 Decision 2 keeps band select a static input
* with no calibration FSM, and DR-001 Decision 3 does the same for N -- so
* these are DC sources, and the band code CANNOT be re-chosen when the supply
* moves.  That constraint is the substance of this campaign's frequency
* criterion, not an artefact of the deck.
vb0   b0   0 dc 'vdd_val*b0_code'
vb1   b1   0 dc 'vdd_val*b1_code'
vb2   b2   0 dc 'vdd_val*b2_code'
vcpb0 cpb0 0 dc 'vdd_val*cpb0_code'
vcpb1 cpb1 0 dc 'vdd_val*cpb1_code'

* Lock-detector window trim (DR-014, #411): a 4-bit STATIC process trim,
* set once at test and held for the life of the part, so it is a DC source
* like the band and Icp codes beside it and never changes inside a run.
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

iibn vdd ibn dc 'iunit'
iicn vdd icn dc 'iunit'
iibp ibp 0   dc 'iunit'
iicp icp 0   dc 'iunit'

* OPEN-LOOP FORCING OF THE CONTROL NODE -- the calibration switch.  At
* `rforce` = 1m it pins VCTRL to `vctrl0` and the deck is an OPEN-LOOP
* f(Vctrl) measurement of the VCO as it sits inside pll_top; at 1e15 (3 fA at
* 3.3 V, far below the charge pump's microamps and below the rshunt already on
* every node) it is not there and the deck is the closed loop.
vforce vforce 0 dc 'vctrl0'
rforce vctrl vforce 'rforce'

* The DUT.  Port order generated by sim/lib/pll_top_dut.sh's
* `cloop_instance`, never transcribed by hand.
xdut ref b0 b1 b2 cpb0 cpb1 ldt0 ldt1 ldt2 ldt3 p0 p1 p2 p3 p4 p5 sel0 sel1 sel2 sel3 sel4 sel5
+ ibn icn ibp icp clk divout fb lock vctrl vdd vdd_vco gnd_vco vdd_div vss
+ pll_top

*--------------------------------------------------------- initial state ---
* Both filter nodes pre-charged to the predicted lock point: in lock the
* average current through R is zero, so VCTRL and NZ sit at the same voltage.
.ic v(vctrl)='vctrl0'
.ic v(xdut.xlf.nz)='vctrl0'

* Break the ring's DC symmetry so the operating point is not the metastable
* all-nodes-at-mid solution.  `uic` is deliberately NOT used: the VCO's
* constant-gm bias generator must be solved to its operating point before
* t = 0, or the first microseconds would be a bias start-up transient
* masquerading as loop settling.
.ic v(xdut.xvco.y1)=0 v(xdut.xvco.y2)='vdd_val' v(xdut.xvco.y3)=0
+ v(xdut.xvco.y4)='vdd_val' v(xdut.xvco.y5)=0
