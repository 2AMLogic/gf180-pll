* gf180-pll :: supply-sensitivity :: supply STEP and RAMP on a locked loop --
* batch-manifest port (#828)
*
* THIS IS tb_supply_dyn.sp, the campaign's criterion-3 deck since record
* 20260831-133708-35c5a33, with exactly the same four things moved into
* tb.json as tb_supply_lock_batch.sp has -- `.option` to `options`, the
* `.control` block's `tran` and `wrdata` to `analyses`, every `.meas` to
* `raw_measures`, the `.csparam`s gone -- and one rename: the nominal rail the
* profile starts from is the harness's `vdd_val` (every point of this manifest
* runs at the nominal supply), not a runner-supplied `vsup`.  The circuit, the
* profile, the initial state and the DUT instance line are those of the legacy
* deck; read tb_supply_dyn.sp for why each is as it is.
*
* WHAT THIS DECK MEASURES (#14 criterion 3).  tb_supply_lock_batch.sp answers
* "where does the loop sit at each supply"; a stepped rail has no single
* steady state, so this deck answers the other half:
*
*   - does the loop STAY locked through a fast supply step, and through a slow
*     supply ramp that crosses the whole ratified +/-10 % range;
*   - how much output-phase and output-frequency disturbance couples through
*     while it does;
*   - and does it re-settle to the same phase afterwards.
*
* PROFILE.  One transient carries both events, separated by enough settling
* that neither contaminates the other:
*
*   0            .. t_step     hold at v_lo (the nominal rail)
*   t_step       .. +t_edge    STEP up to v_hi
*   .. t_ramp                  hold at v_hi (settle, then measure: p7/p8)
*   t_ramp .. t_rend           RAMP down to v_end
*   t_rend .. tstop            hold at v_end (settle, then measure: p11/p12)
*
* Both settling escalations (#253 high-plateau, #255 end-plateau) are the same
* deck at longer holds: the manifest's `prof` axis carries each profile's
* t_ramp / t_rend / tstop and its twelve snapped probe instants p1..p12.
*
* Expects from the generated header (sim/harness):
*   .lib <corner sections>   .temp <temp_c>   .param vdd_val=<volts>
* From the manifest, one .param each:
*   fref, nratio, vctrl0            operating point (as tb_supply_lock_batch.sp)
*   v_lo, v_hi, v_end, t_step, t_edge, t_ramp, t_rend   the profile above
*   b*_code, cpb*_code, ldt*_code, sel*_code, p*_code  configuration bits
*   tstop, tstep, tmax                                  transient controls
*   p1 .. p12                       phase-probe instants, each snapped by
*                                   op_points.py onto a reference HALF-period so
*                                   the REF and FB edges a probe pairs are the
*                                   same cycle's and cannot alias by a period

.param iunit=8u
.param tref='1/fref'
.param tstart='0.5*tref'

*--------------------------------------------------------------- the rail ---
* All three supply domains move together, on one PWL waveform.  They are
* separate pins on pll_top so their currents stay separable, but a block has
* one package supply and a supply-transient claim about a rail that moved only
* under the VCO would not be a claim about this block.
.param vpwl_t0=0
vvdd     vdd     0 pwl(0 'v_lo' 't_step' 'v_lo' 't_step+t_edge' 'v_hi'
+ 't_ramp' 'v_hi' 't_rend' 'v_end' 'tstop' 'v_end')
vvddvco  vdd_vco 0 pwl(0 'v_lo' 't_step' 'v_lo' 't_step+t_edge' 'v_hi'
+ 't_ramp' 'v_hi' 't_rend' 'v_end' 'tstop' 'v_end')
vvdddiv  vdd_div 0 pwl(0 'v_lo' 't_step' 'v_lo' 't_step+t_edge' 'v_hi'
+ 't_ramp' 'v_hi' 't_rend' 'v_end' 'tstop' 'v_end')
vgndvco  gnd_vco 0 dc 0
vvss     vss     0 dc 0

* Reference clock at the NOMINAL rail amplitude.  Unlike tb_supply_lock_batch.sp
* -- where the reference tracks the supply because it is a CMOS input on the
* same die -- the reference here is deliberately held at v_lo while the rail
* moves, so the measured disturbance is the loop's response to the SUPPLY and
* not to a simultaneous change in its own input amplitude.
vref ref 0 pulse(0 'v_lo' 'tstart' 200p 200p '0.5*tref' 'tref')

* Static configuration bits, referenced to the NOMINAL rail.  A real static
* configuration input is driven from the same moving rail as the block, but
* these are logic levels with a rail's worth of margin either way; scaling them
* to v_lo keeps the digital levels valid at every point on the profile and
* keeps them from injecting their own (meaningless) charge step at t_step.
vb0   b0   0 dc 'v_lo*b0_code'
vb1   b1   0 dc 'v_lo*b1_code'
vb2   b2   0 dc 'v_lo*b2_code'
vcpb0 cpb0 0 dc 'v_lo*cpb0_code'
vcpb1 cpb1 0 dc 'v_lo*cpb1_code'

* Lock-detector window trim (DR-014, #411): a 4-bit STATIC process trim, set
* once at test and held for the life of the part -- a DC source like the band
* and Icp codes beside it, at the code the campaign's manifest selects.
vldt0 ldt0 0 dc 'v_lo*ldt0_code'
vldt1 ldt1 0 dc 'v_lo*ldt1_code'
vldt2 ldt2 0 dc 'v_lo*ldt2_code'
vldt3 ldt3 0 dc 'v_lo*ldt3_code'

vp0   p0   0 dc 'v_lo*p0_code'
vp1   p1   0 dc 'v_lo*p1_code'
vp2   p2   0 dc 'v_lo*p2_code'
vp3   p3   0 dc 'v_lo*p3_code'
vp4   p4   0 dc 'v_lo*p4_code'
vp5   p5   0 dc 'v_lo*p5_code'
vs0   sel0 0 dc 'v_lo*sel0_code'
vs1   sel1 0 dc 'v_lo*sel1_code'
vs2   sel2 0 dc 'v_lo*sel2_code'
vs3   sel3 0 dc 'v_lo*sel3_code'
vs4   sel4 0 dc 'v_lo*sel4_code'
vs5   sel5 0 dc 'v_lo*sel5_code'

* Ideal charge-pump bias references, as every charge-pump campaign in this repo
* drives them.  Holding them CONSTANT through the supply excursion is the
* deliberate choice: the bias generator is a separate, unbuilt block, so any
* supply dependence assigned to it here would be invented.  The disturbance
* reported from this deck excludes whatever the real bias generator adds.
iibn vdd ibn dc 'iunit'
iicn vdd icn dc 'iunit'
iibp ibp 0   dc 'iunit'
iicp icp 0   dc 'iunit'

xdut ref b0 b1 b2 cpb0 cpb1 ldt0 ldt1 ldt2 ldt3 p0 p1 p2 p3 p4 p5 sel0 sel1 sel2 sel3 sel4 sel5
+ ibn icn ibp icp clk divout fb lock vctrl vdd vdd_vco gnd_vco vdd_div vss
+ pll_top

*--------------------------------------------------------- initial state ---
* Both filter nodes pre-charged to this corner's solved 3.30 V lock voltage --
* see tb_supply_lock_batch.sp for why setting VCTRL alone is not a warm start.
.ic v(vctrl)='vctrl0'
.ic v(xdut.xlf.nz)='vctrl0'
.ic v(xdut.xvco.y1)=0 v(xdut.xvco.y2)='v_lo' v(xdut.xvco.y3)=0
+ v(xdut.xvco.y4)='v_lo' v(xdut.xvco.y5)=0
