"""Generate the design report after running simulation/simulate.py."""
from pathlib import Path
import csv,sys
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak,Image
root=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(root/'design'));import basis as b
def read(stem):
    with (root/'simulation'/(stem+'.csv')).open() as f:return list(csv.DictReader(f))
summary=read('summary')
def study(stem):
    with (root/'study'/'results'/(stem+'.csv')).open() as f:return list(csv.DictReader(f))
cmp={r['topology']:r for r in csv.DictReader((root/'comparison'/'results'/'summary.csv').open())}
def res(folder,stem):
    with (root/folder/'results'/(stem+'.csv')).open() as f:return list(csv.DictReader(f))
gls=res('generator','load_steps');gfx=res('generator','sequence_fixes')
ccs={r['topology']:r for r in res('comparison','common_cause_summary')};ccg=res('comparison','common_cause_by_group')
cmp_out={(r['topology'],r['case']):r for r in csv.DictReader((root/'comparison'/'results'/'outage_cases.csv').open())}
lf=study('load_flow_summary');fc=study('fault_currents');hc=study('hand_checks');af=study('ansi_factor')[0]
fig,axs=plt.subplots(2,1,figsize=(8.2,4.15),sharex=True)
for case,lab,col in [('normal_N_plus_one','Nominal restart','#027c75'),('late_chillers','Delayed chillers','#c56025')]:
    rows=read(case);t=[int(r['second']) for r in rows]
    for ax,key in zip(axs,['gen_kW','tank_percent']):
        ax.plot(t,[float(r[key]) for r in rows],color=col,label=lab,lw=1.8)
axs[0].set_ylabel('Generator kW');axs[1].set_ylabel('Tank reserve (%)');axs[1].set_xlabel('Seconds after utility loss')
axs[0].legend(loc='lower right',frameon=False);axs[1].axvline(614,color='#777777',lw=.75,ls=':')
for a in axs:a.grid(alpha=.17);a.spines[['top','right']].set_visible(False);a.set_xlim(0,1200)
fig.tight_layout();fig.savefig(root/'report/outage.png',dpi=175);plt.close(fig)
style=getSampleStyleSheet()
for n,size,lead,col in [('k',9,13,'#11756f'),('h',25,29,'#173951'),('sub',14,18,'#173951'),('p',10.2,15,'#223842')]:
    style.add(ParagraphStyle(n,fontName='Helvetica-Bold' if n!='p' else 'Helvetica',fontSize=size,leading=lead,textColor=colors.HexColor(col),spaceAfter=8))
style.add(ParagraphStyle('note',fontName='Helvetica-Bold',fontSize=9.2,leading=13,textColor=colors.HexColor('#7a2e12'),backColor=colors.HexColor('#fbefe6'),borderPadding=6,spaceAfter=12))
items=[]
def p(s,n='p'):items.append(Paragraph(s,style[n]))
def start(i,title):
    if i>1:items.append(PageBreak())
    p('DATA HALL PROJECT   /   ELECTRICAL DESIGN STUDY     •     AMHERST, MASSACHUSETTS','k');p(title,'h')
def tab(data,widths):
    table=Table(data,colWidths=widths,hAlign='LEFT')
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#193f53')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('FONTSIZE',(0,0),(-1,-1),9.5),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#eef4f5')]),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]))
    items.extend([table,Spacer(1,10)])
start(1,'Why the cooling budget doubled')
p('Hypothetical design. This is a design study of a hypothetical site. It has not been reviewed, approved or stamped by a licensed Professional Engineer and must not be used for construction, procurement or permitting.','note')
p('A one-megawatt hall has forty 25 kW racks. The original brief allowed 300 kW for cooling. Sizing the actual loads exposed a shortfall before a pump or room fan was counted: two reference Carrier packages alone draw 478.6 kW at their catalog rating.')
tab([['Full-duty electrical load','Calculation','kW'],['Outdoor chillers','2 × 239.3','478.6'],['Indoor room fans','11 × 10.0','110.0'],['Primary pumps','2 × 29.6 L/s at 100 kPa','8.7'],['Secondary pump','59.2 L/s at 200 kPa','17.4'],['Cooling controls','Allowance','3.0'],['Total','Mechanical UPS losses counted separately',f'{b.cooling:.1f}']],[154,236,65])
p('This changes which equipment needs batteries. Keeping the compressors on batteries would add nearly half a megawatt. A chilled-water tank lets two smaller, independent mechanical UPS systems carry the fans, circulation and controls while the generators start.')
p('The water and electrical checks','sub')
p(f'Two 687.3 kW chillers deliver 1,374.6 kW of cooling against {b.heat:,.1f} kW thermal duty; a third is spare. Each primary branch carries 29.6 L/s, matching the hall header at 59.2 L/s. The design duty requires about {b.heat/(59.2*4.18):.2f} K water rise. With eleven room units active, the revised flow is 5.38 L/s per coil. The catalog point was 4.9 L/s. Obtain new coil selections and actual piping head before specifying pumps.')
p('The change raises the previous 300 kW allowance by about 318 kW. Around 7.6% chiller derating consumes the thermal margin. Ambient temperature, glycol and actual coil inlet conditions therefore matter to both the mechanical and electrical selection. The 618 kW figure represents full-duty demand; annual energy requires a load and weather profile.')
start(2,'How the surviving path carries the hall')
p('Each 480 V path can feed every chiller and pump through local source selection. Chillers and their primary pumps transfer between raw A and B. Room units, secondary pumps and cooling controls transfer between battery-backed MU-A and MU-B. Each inverter carries the full protected duty of 130.4 kW, about 137.3 kVA at 0.95 power factor. A ten-minute planning target requires 21.7 kWh of usable AC output per unit. Verify battery discharge curves and transfer ride-through.')
p('A bus fault changes which generators can reach the load','sub')
p('G1 lands on GA, G2 on GB and the interlocked spare G3 can connect to either. The normally closed tie opens on an internal section fault. Protection also disconnects every source on the faulted section, locks that section out and blocks reclosure. The healthy section can then use its fixed generator and the spare. If the spare is unavailable during this fault, one generator cannot carry the whole hall.')
tab([['Component','Preliminary selection / check'],['Utility transformer, each path','2,500 kVA, 13.8 kV to 480Y/277 V'],['Rack distribution, each path','4 × 300 kVA, 480 V to 415Y/240 V'],['Independent generator outgoing feeders','Each 2,690.1 A recovery duty; 4,000 A busway, 3,600 A trip'],['Each rack, each cord','36.6 A at full 25 kW; 50 A 3-pole breaker'],['Two running generator sets','2,500 kW available against 2,012.9 kW recovery peak']],[197,304])
p('Fuel endurance','sub')
p(f'At peak, each running Cat D1250 GC supplies {b.peak/2:.1f} kW ({b.peak/25:.1f}% of rating). Interpolating the manufacturer\'s 75% and 100% fuel points gives {b.rate_one:.1f} L/h per set. Two sets consume {2*b.rate_one:.1f} L/h. A 24-hour target needs {24*2*b.rate_one:,.0f} L usable or {24*2*b.rate_one/.9:,.0f} L gross at 90% usable. A proposed 15,000 L tank provides {13500/(2*b.rate_one):.1f} hours. This figure is deliberately conservative: it holds the short tank-recovery peak, with the spare chiller and battery charging running, for the whole day. Recovery lasts minutes in the simulation. At the sustained two-chiller load of {b.essential:,.1f} kW the same tank lasts about {13500/(2*(176.2+(b.essential/2500-.5)/.25*(261.6-176.2))):.1f} hours. Check standby duty restrictions against the actual outage load profile.')
p('The recovery duty requires 3,363 A at the project sizing factor of 125%. Both generator feeders have been resized. Recheck measured power factor, voltage, losses and installation before fixing that trip. The screened rack drop is about 0.74% for a 30 m run.')
start(3,'What happens each second')
p('The one-second simulation starts with charged batteries and a full 42 m³ tank. It models battery energy, generator qualification, a ten-second UPS input ramp, primary-pump prestart, two staggered 60-second compressor ramps and tank discharge/recovery. The tank stores about 217 kWh of usable cooling. Start times, reserve utilization and linear ramps are study assumptions.')
items.append(Image(str(root/'report/outage.png'),width=490,height=248))
tab([['Case','Generator pickup','Minimum tank','Outcome'],['Nominal outage','30 s','70.4%','Full IT and cooling'],['Delayed chillers','30 s','0%','Heat shortfall at 614 s'],['Either bus locked out; spare available','80 s','62.3%','Full IT and cooling'],['GA locked out; spare failed','Inhibited','0%','Both UPS paths exhaust at 1,200 s']],[186,87,78,155])
p('In the nominal case the first compressor begins ramping at 120 s and the second at 195 s. Both reach duty during second 254. In the delayed case the first compressor starts at 690 s. The tank empties before then even though the generators have been supplying the racks since second 30. The accumulated 48.4 kWh thermal shortfall needs a room-temperature model to translate it into an inlet-temperature excursion.')
p('With only one available generator, the conservative interlock holds off full pickup. A staged IT shutdown or partial-load dispatch strategy could extend service. The trace reports the battery limit under the selected policy.')
start(4,'A running generator trips')
p('G1 trips at 285 s while G1 and G2 share 1,769.2 kW. Without shedding, G2 would see 141.5% of its 1,250 kW rating. The breaker trip sheds both chillers, their primary pumps and charger input, and issues a start command to G3. The tank supplies cooling. G2 carries 1,206.9 kW, 96.6% of rating. G3 qualifies at 330 s. The compressors begin restarting at 420 and 495 s.')
p('A second test trips G1 at 420 s during three-chiller recovery. The unshed demand is then 2,012.9 kW, or 161% of one set. Shedding all three chillers, their primary pumps and the chargers returns demand to 1,206.9 kW. In both cases the model retains rack power and circulation. The tank bottoms at 38.4% and 45.0%, respectively. The model resolves one second; verify protective clearing, governor response and the 43 kW steady margin with the generator and UPS suppliers.')
p('How the cold reserve is restored','sub')
p('With two duty chillers, 59.2 L/s serves a 59.2 L/s hall loop, giving zero charge flow. After stable pickup, the spare chiller CH03 and its pump PP03 start. Three pumps supply 88.8 L/s. The four-port tank charge branch receives up to 29.6 L/s; the warm return closes the loop. At 5.56 K, flow permits 688 kW thermal, capped at 683 kW by spare chiller capacity after its pump heat. The nominal run first refills the tank in interval 683 s. Allowing recovery and battery charging together determines the new feeder and fuel sizing.')
p('Where the battery energy goes','sub')
tab([['No full generator pickup','IT UPS A / B load','First unmet IT'],['Both UPS outputs healthy','508 / 508 kW','1,200 s'],['A downstream output also isolated','0 / 1,015 kW','600 s']],[205,155,100])
p('Each IT bank provides 169.2 kWh usable AC at the modeled end of life. Each mechanical bank provides 21.7 kWh; its share changes from 65.2 to 130.4 kW on loss of the other output. With both paths healthy and the spare unavailable, chilled water runs out at 614 s, before the electrical energy is exhausted. These are electrical autonomy bounds, conditional on full constant load. The room-temperature response after a thermal shortfall is outside this model.')
start(5,'Load flow and fault duty')
p('A pandapower model of the design (study/network_study.py) solves five operating cases and a three-phase fault at every bus: 2 x 13.8 kV, the 480 V source, UPS, cooling and support buses, 8 PDU secondaries and all 80 rack branches. UPS units are split for load flow and placed in bypass for faults, the bounding mode. Generator impedance is Cat D1250 GC alternator data (X\'\'d = 0.0726 pu, X/R 6.0) [18]. Impedances, lengths and breaker ratings are assumptions.')
name={'utility_normal':'Utility, both paths','utility_A_out_recovery':'Utility B only, recovery peak','generator_normal_recovery':'Two sets, recovery peak','generator_GA_locked_out_recovery':'GA locked out, two sets on GB','generator_one_set_after_trip_shed':'One set after trip, shed'}
tab([['Operating case','Source kW','Lowest bus V','Max loading','Generator']]+[[name[r['scenario']],f"{float(r['source_kw']):,.0f}",f"{float(r['min_bus_vm_pu']):.3f} pu",f"{float(r['max_branch_loading_percent']):.0f}%",(f"{r['generator_loading_percent']}% of {r['generator_sets']} set(s)" if r['generator_sets'] else '')] for r in lf],[170,62,78,70,121])
def worst(case,kv):
    rows=[r for r in fc if r['case']==case and (float(r['kv'])>1 if kv=='MV' else (float(r['kv'])<.45 if kv=='415' else .45<=float(r['kv'])<=1))]
    return max(rows,key=lambda r:float(r['screen_ka']))
fr=[['Fault case','13.8 kV','480 V worst','415 V worst','Lowest margin']]
for case,lab in [('utility_100MVA','Utility 100 MVA'),('utility_250MVA','Utility 250 MVA'),('utility_500MVA','Utility 500 MVA'),('generators_2_sets','Two generators')]:
    w=[worst(case,k) for k in ('MV','480','415')] if case!='generators_2_sets' else [None,worst(case,'480'),worst(case,'415')]
    m=min(float(x['margin_percent']) for x in w if x)
    fr.append([lab]+[(f"{float(x['screen_ka']):.1f} kA" if x else '-') for x in w]+[f'{m:.0f}%'])
tab(fr,[130,80,95,95,101])
p(f"Every bus voltage stays within ±5% and every feeder, transformer and generator stays within its rating. The worst 480 V duty is {float(worst('utility_500MVA','480')['screen_ka']):.1f} kA at the transformer secondary with a 500 MVA utility, including a 4 x FLA motor allowance, against candidate 65 kA gear. Rack panels see under 9 kA. One set after a trip carries {float(lf[-1]['source_kw']):,.1f} kW including feeder losses, {float(lf[-1]['generator_loading_percent']):.1f}% of nameplate, so the true margin is smaller than the 43 kW in the simulation.")
p('IEC 60909 versus the US (ANSI/IEEE) method','sub')
h={r['bus']:r for r in hc}
ih={(r['case'],r['bus']):r for r in study('independent_hand_calc')}
p(f"A model set-up check reproduces pandapower exactly, because it rebuilds the same impedances. An independent per-unit hand calculation (study/hand_calc.py, no shared code, NEC Chapter 9 conductor data) lands within {max(abs(float(r['hand_iec_vs_pandapower_percent'])) for k,r in ih.items() if k[0].startswith('utility')):.2f}% of pandapower on utility-fed buses and within {max(abs(float(r['hand_iec_vs_pandapower_percent'])) for k,r in ih.items() if k[0].startswith('gen')):.1f}% on generator-fed buses, where pandapower applies K_G as an admittance correction. At the 13.8 kV bus both methods give {float(h['A_UTILITY_13k8']['ansi_style_ka']):.2f} kA because the utility is specified by its fault MVA. At the transformer secondary the US first-cycle method (E = 1.0 pu, I = E/Z) gives {float(h['A_TX_480']['ansi_style_ka']):.1f} kA while IEC gives {float(h['A_TX_480']['iec_hand_ka']):.1f} kA, {float(h['A_TX_480']['iec_vs_ansi_percent']):.1f}% higher. The voltage factor c = 1.10 raises IEC current and the transformer correction K_T only partly offsets it. At the generator bus IEC is {float(h['GA_480']['iec_vs_ansi_percent']):.1f}% higher after the K_G correction. US practice instead adjusts for X/R: a low-voltage power breaker tested at X/R 6.6 needs no derating at the transformer secondary (X/R {af['tx_secondary_x_over_r']}), but at the generator bus (X/R {af['generator_bus_x_over_r'].split('.')[0]}) its factor of {af['generator_bus_lvpcb_factor']} raises the duty to {af['generator_bus_ansi_adjusted_ka']} kA. Both stay well below 65 kA.")
start(6,'Evidence and verification boundaries')
p('The editable one-line, Electrical_Schedules.xlsx and eight one-second traces carry the same load basis. The workbook reports two utility transformers, eight PDU transformers, feeder and protective-device candidates, and two separately identified branch circuits for each of forty racks. Its thermal checks and fuel formulas recalculate when their inputs change.')
p('Manufacturer inputs','sub')
p('Carrier 30RB AHRI tables [1] and 30RB-27PD, p.48 [2], supply the thermal, electrical and branch-circuit reference ratings. Vertiv Liebert CW Tables 2.1 and 2.7 [3] supply coil and fan data. The Eaton 9395XC manual, Table 6 [4], gives UPS ratings and wiring limits. EnerSys DataSafe HX discharge data [5] set the battery basis. Caterpillar D1250 GC product data and package performance EM7601 [6, 7] supply standby kVA and diesel consumption. Busway, ATS, pump and conductor references [8-11], the site design temperature [12] and the electrical code [13] complete the inputs. The fault study follows IEC 60909-0 [14] with a US first-cycle hand check [15], using pandapower [17]. The redundancy comparison on page 7 uses IEEE 493 failure data [16]. Generator transients use Cat and ISO 8528-5 data [18-20], common-cause failures [21-23], protection Eaton data [24-31] and IEEE 1584-2018 [32]. References are on page 11 and in design/sources.md.')
p('Single points of failure that remain','sub')
style.add(ParagraphStyle('cell',fontName='Helvetica',fontSize=9,leading=11.5,textColor=colors.HexColor('#223842')))
spof=[['Shared element','Effect if it fails','Mitigation to evaluate'],
     ['Cooling controls panel (one panel, one 30 A ATS)','Loss of plant sequencing, valves and setpoints for both paths','Dual-fed redundant controllers; local fail-safe valve and fan defaults'],
     ['Chilled-water tank and A/B headers','A leak, valve or tank failure affects cooling for both power paths','Isolation valves, looped headers and a tank bypass for concurrent maintenance'],
     ['Generator controls, sync and fuel storage','Can block generator service to both sections','Independent control DC, separate day tanks and transfer pumps']]
tab([spof[0]]+[[Paragraph(c,style['cell']) for c in row] for row in spof[1:]],[150,170,181])
p('The electrical paths are now independent; these shared mechanical and control elements are not, so the design does not claim full 2N independence.')
p('What still controls a real installation','sub')
p('Obtain actual utility fault current and X/R, transformer impedance and tolerances, vendor-tested selectivity and equipment withstand ratings. Close the two coordination gaps on page 9 and complete bus differential zones, ground-fault protection and breaker-failure logic for every operating mode. The one-line is an editable concept drawing. The section-fault cases assume successful isolation and transfer.')
p('Check selected coil and pump curves, chiller restart and minimum-flow guarantees, tank stratification, ATS transfer gaps, drive ride-through and controls power. Page 8 screens load steps; obtain Cat transient data, chiller starting kVA and UPS walk-in response.')
p('Massachusetts enforces 527 CMR 12.00 (NEC 2026 with state amendments, effective April 24, 2026) [13]. Verify installation details, conductor derating, emergency-load classification, motor circuits, protection, grounding and fuel permits against the site before procurement.')

refs=[
 ('Carrier, 30RB air-cooled liquid chillers, AHRI rating tables.','https://www.carrier.com/marine-offshore/en/worldwide/products/chillers/air-cooled-chillers/30rb/'),
 ('Carrier, 30RB-27PD Product Data, p.48 (size 210 electrical data).','https://www.shareddocs.com/hvac/docs/1005/public/07/30rb-27pd.pdf'),
 ('Vertiv, Liebert CW System Design Manual, Tables 2.1 and 2.7.','https://www.vertiv.com/49c67b/globalassets/products/thermal-management/room-cooling/liebert-cw-system-design-manual_00.pdf'),
 ('Eaton, 9395XC 1200-1500 kVA UPS Installation and Operation Manual 164001079.','https://www.eaton.com/content/dam/eaton/products/backup-power-ups-surge-it-power-distribution/backup-power-ups/power-xpert-9395/9395xc/manuals/eaton-9395xc-1200-1500-io-p-164001079.pdf'),
 ('EnerSys, DataSafe HX range summary (12HX505-FR discharge table).','https://www.enersys.com/496ec6/globalassets/documents/product-documentation/datasafe/hx/amer/EN-RS-AMER-DS-HX.pdf'),
 ('Caterpillar, D1250 GC diesel generator set, US product data.','https://h-cpc.cat.com/cmms/v2?cid=402&f=product&gid=18260932&it=product&lid=en&nc=1&pid=114082&sc=US'),
 ('Caterpillar, D1250 GC (60 Hz) spec sheet LEHE20274, package performance number EM7601 (standby fuel at 25/50/75/100% load).','https://emc.cat.com/n/api/pubdirect?media_string_id=LEHE20274-'),
 ('Eaton, Pow-R-Way III Busway Design Guide DG017002EN.','https://www.eaton.com/content/dam/eaton/products/design-guides---consultant-audience/eaton-busway-pow-r-way-design-guide-dg017002en.pdf'),
 ('ASCO, 7000 Series service-entrance ATS technical documents.','https://www.se.com/us/en/work/support/product-support/technical-documents/7000-series/asco-7000-series-service-entrance/'),
 ('Armstrong Fluid Technology, 4300 vertical in-line pumps.','https://armstrongfluidtechnology.com/products/4300-vertical-in-line-pumps'),
 ('Southwire, SIMpull THHN/THWN-2 copper building wire specification.','https://www.southwire.com/wire-cable/building-wire/simpull-sup-sup-thhn-thwn-2-copper/p/SPEC10000'),
 ('ENERGY STAR, Design Temperature Limit Reference Guide (2019 ed.), Hampshire County, MA.','https://www.energystar.gov/sites/default/files/asset/document/Design%20Temperature%20Limit%20Reference%20Guide%20%282019%20Ed%29%20-%20ENERGY%20STAR%20Certified%20Homes_Rev10.pdf'),
 ('Commonwealth of Massachusetts, Massachusetts Electrical Code, 527 CMR 12.00 (NFPA 70 with amendments).','https://www.mass.gov/info-details/massachusetts-electrical-code'),
 ('IEC 60909-0:2016, Short-circuit currents in three-phase a.c. systems, Part 0: Calculation of currents.',None),
 ('IEEE Std 551-2006 (Violet Book), Recommended Practice for Calculating AC Short-Circuit Currents in Industrial and Commercial Power Systems.',None),
 ('IEEE Std 493-2007 (Gold Book), Recommended Practice for the Design of Reliable Industrial and Commercial Power Systems, Table 10-4 and subclause 8.6.',None),
 ('L. Thurner et al., "pandapower: An Open-Source Python Tool for Convenient Modeling, Analysis, and Optimization of Electric Power Systems," IEEE Trans. Power Systems, vol. 33, no. 6, pp. 6510-6521, 2018.','https://doi.org/10.1109/TPWRS.2018.2829021'),
 ('Caterpillar, D1250 GC generator data, package EM7601, frame E3875L4 (X\'d, motor starting curve, rotor inertia, BMEP), in the D1250 GC submittal.','https://www.depco.com/wp-content/uploads/2026/05/D1250GC-Submittal.pdf'),
 ('ISO 8528-5, Reciprocating internal combustion engine driven a.c. generating sets, Part 5: Generating sets, Table 4 and Figure 6.',None),
 ('Caterpillar, Transient Performance Specifications for Diesel Generator Sets, LEXE22885-00, 2024.','https://www.cat.com/en_US/by-industry/electric-power/Articles/White-papers/transient-performance-specifications-for-diesel-generator-sets.html'),
 ('Idaho National Laboratory, CCF Parameter Estimations, 2020 Update, INL/EXT-21-62940 Rev. 1, and Industry-Average Performance for Components, INL/EXT-21-65055.','https://nrcoe.inl.gov/publicdocs/CCF/ccfparamest2020rev1.pdf'),
 ('IEC 61508-6:2010 Annex D, as summarised in SINTEF A26922, Common Cause Failures in Safety Instrumented Systems, 2015.','https://www.sintef.no/globalassets/project/pds/reports/sintef-a26922-common-cause-failures-in-safety-instrumented-systems-beta....pdf'),
 ('D. Kang et al., Estimation of Alpha Factor Parameters for Emergency Diesel Generator, Korean Nuclear Society, 2017.','https://www.kns.org/files/pre_paper/17/66%EA%B0%95%EB%8C%80%EC%9D%BC.pdf'),
 ('Eaton, Magnum PXR time-current curves TD013172EN.','https://www.eaton.com/content/dam/eaton/products/electrical-circuit-protection/circuit-breakers/magnum-pxr/magnum-pxr-tcc-td013172en-2023_05.pdf'),
 ('Eaton, Magnum PXR circuit breaker user manual MN013016EN, Table 1 (interrupting and short-time ratings).',None),
 ('Eaton, Power Xpert Release trip units for Power Defense breakers, MN012007EN.','https://www.eaton.com.cn/content/dam/eaton/products/electrical-circuit-protection/molded-case-circuit-breakers/power-defense-molded-case-circuit-breakers/power-xpert-release-trip-units-for-power-defense-mn012007en.pdf'),
 ('Eaton, Power Defense frame 3 time-current curves TD012065EN, Figs. 16-17.','https://www.eaton.com/content/dam/eaton/products/electrical-circuit-protection/molded-case-circuit-breakers/power-defense-molded-case-circuit-breakers/power-defense-time-current-curve-frame3-pd3-td012065en.pdf'),
 ('Eaton, Power Defense frame 2 time-current curves TD012064EN, Fig. 66 and Table 5.','https://www.eaton.com.cn/content/dam/eaton/products/electrical-circuit-protection/molded-case-circuit-breakers/power-defense-molded-case-circuit-breakers/power-defense-time-current-curve-frame2-pd2-td012064en.pdf'),
 ('Eaton, Selective coordination application paper IA01200002E, Table 1.','https://www.eaton.com/content/dam/eaton/products/electrical-circuit-protection/molded-case-circuit-breakers/selective-coordination-application-paper-ia01200002e.pdf'),
 ('Eaton, Consulting Application Guide CA08104001E, Tab 26.',None),
 ('Eaton, EDR-5000 protective relay instruction manual IM02602007E.',None),
 ('IEEE Std 1584-2018, Guide for Performing Arc-Flash Hazard Calculations (Annex D examples reproduced).','https://crates.io/crates/arcflash'),
 ('IEEE Std C57.109-2018, Guide for Liquid-Immersed Transformers Through-Fault-Current Duration (Category III curve).',None),
]
start(7,'Why 2N? Comparison with N+1 alternatives')
p('comparison/compare_topologies.py keeps everything upstream of the UPS input feeders identical and changes only the UPS-to-rack distribution. It compares the 2N design with distributed redundant (three to make two, 750 kVA and right-sized 600 kVA frames), a 2+1 catcher with a static transfer switch on every PDU, and parallel N+1 with three modules on one output switchboard. Every UPS battery is sized for ten minutes at its worst load after any single UPS failure.')
order=[('2N','2N (current)'),('DR600','DR 3 x 600'),('DR','DR 3 x 750'),('CATCHER','Catcher 2+1'),('PARALLEL','Parallel N+1')]
def cell(k,key,fmt):return format(float(cmp[k][key]),fmt)
rows=[['']+[n for _,n in order],
 ['UPS kVA installed']+[f"{cell(k,'ups_modules','.0f')} x {cell(k,'ups_kva_each',',.0f')}" for k,_ in order],
 ['Battery, usable kWh']+[cell(k,'battery_kwh','.0f') for k,_ in order],
 ['Critical-power capex']+[f"${float(cmp[k]['installed_cost_usd'])/1e6:.2f}M" for k,_ in order],
 ['vs 2N']+[cell(k,'cost_vs_2N_percent','+.1f')+'%' for k,_ in order],
 ['Losses at 50% IT, kW']+[cell(k,'loss_kw_half','.1f') for k,_ in order],
 ['Availability, nines']+[cell(k,'nines','.2f') for k,_ in order],
 ['Spare-unavailable fault']+[f"{cmp_out[(k,'GA_fault_spare_unavailable')]['first_unserved_IT_s']} s" for k,_ in order]]
tab(rows,[118,77,77,77,77,77])
p('Availability comes from exact state enumeration with IEEE 493-2007 Table 10-4 failure rates and repair times [16]. With dual-corded racks, 2N and distributed redundant tie, as they do in Gold Book Table 8-1. The catcher loses about 0.4 nines to its series STSs. Parallel N+1 loses almost four, because its single input ATS and output board sit behind both cords. These nines count independent failures only, so they rank designs rather than predict site outages; page 8 adds common-cause failures. Capex uses planning prices, not quotes, so all figures here are scenario estimates.')
sen=list(csv.DictReader((root/'comparison'/'results'/'scenario_sensitivity.csv').open()))
sg=[float(r['result'].rstrip('%')) for r in sen if r['metric']=='DR 3x600 capex vs 2N']
p(f"comparison/scenario_sensitivity.py moves every planning price by ±30%, the common-cause betas from independent to high and the shared tank outage rate from 0.001 to 0.05 per year. DR 3 x 600 stays {-max(sg):.1f}% to {-min(sg):.1f}% cheaper than 2N in every price case, and no assumption changes the ranking. What the ranges expose are two weaknesses: same-model UPS and ATS pairs, and the shared chilled-water tank, which limits the hall above about 0.0007 outages per year.")
p('Recommendation','sub')
p(f"Keep 2N at 1 MW. Distributed redundant with 600 kVA frames matches its modeled availability for about {abs(float(cmp['DR600']['cost_vs_2N_percent'])):.1f}% less critical-power capex and {float(cmp['2N']['loss_kw_half'])-float(cmp['DR600']['loss_kw_half']):.1f} kW lower losses at half load. In exchange it gives up 1,200 s of double-contingency ride-through for about 900 s unless the batteries are enlarged, and it needs rack-to-UPS load management. It becomes the better choice as the hall grows. The catcher does not pay off with only two blocks, and parallel N+1 undoes the benefit of dual cords. Details are in design/topology_comparison.md.")
start(8,'Generator load steps and common cause: screening estimates')
p('generator/load_acceptance.py screens every load step in the traces against ISO 8528-5 class G3 (frequency dip 7%, voltage dip 15%) [19, 20]. Voltage dip uses Cat\'s 0.6 pf motor-starting curve for EM7601, checked against X\'d = 0.154 [18]. Cat publishes no frequency-dip data, so frequency is scaled linearly from G3 at an assumed 25% largest step (BMEP 2,820 kPa). A trip uses a rotor-only swing equation with no governor model. Verdicts are screening estimates, not demonstrated G3 compliance.')
def ev(name,case='normal_N_plus_one',src=None):
    return next(r for r in (src or gls) if r['case']==case and r['event'].startswith(name))
grow=[['Event (per running set)','Step','V dip','f dip (est.)','Verdict']]
for lab,r in [('Compressor start, ICF inrush',ev('CH01')),
              ('Set trips at 285 s, 100 ms shed',ev('Running set','running_generator_trip')),('Walk-in defeated at transfer',ev('Walk-in defeated')),
              ('Trip with 50 ms shed + UPS limit 85%',ev('FIX','running_generator_trip',gfx)),('Stagger ATS-B 10 s (walk-in defeated)',ev('FIX: stagger',src=gfx))]:
    grow.append([lab,f"{float(r['step_percent']):.1f}%",f"{float(r['voltage_dip_percent']):.1f}%",f"{float(r['frequency_dip_estimate_percent']):.1f}%",r['verdict']])
tab(grow,[190,55,55,70,131])
p('On this screen the normal sequence stays well inside G3. A running-set trip does not: the survivor carries 141% to 161% of rating until the 100 ms shed opens and loses 6 to 9% of speed. A 50 ms hardwired shed plus a UPS input-current limit until spare G3 is on line brings it inside the screen for 2.2 kWh of battery, at the 25% step limit but not at 20%. Cat transient test data or a dynamic model is needed before calling it a fix.')
p('Common-cause failures','sub')
p('comparison/common_cause.py adds beta-factor events to the IEEE 493 model (scenario estimates; the betas are literature ranges): generators 2.1% [23], chillers and pumps 2.42% [21], ATSs and UPS modules 5%, controls and passive gear 2% (IEC 61508-6 ranges [22]), utility 10% (assumption).')
crow=[['Rack availability, nines','Independent','Beta low','Beta base','Beta high']]
for k,n in [('2N','2N (current)'),('DR600','DR 3 x 600'),('CATCHER','Catcher 2+1'),('PARALLEL','Parallel N+1')]:
    crow.append([n]+[f"{float(ccs[k]['nines_'+lv]):.2f}" for lv in ('independent','low','base','high')])
tab(crow,[150,85,85,85,96])
top2=sorted((r for r in ccg if r['topology']=='2N'),key=lambda r:-float(r['added_downtime_min_per_year']))[:2]
p(f"Common cause costs 2N about three nines, and the dual-path options converge. The UPS pair (+{float(top2[0]['added_downtime_min_per_year']):.2f} min/yr) and main ATSs (+{float(top2[1]['added_downtime_min_per_year']):.2f} min/yr) dominate, so A/B vendor and firmware diversity buys more than topology. Cooling now limits the hall: {float(ccs['2N']['powered_and_cooled_nines_base']):.2f} nines powered and cooled.")
start(9,'Protection coordination (Eaton devices)')
pc=list(csv.DictReader((root/'protection'/'results'/'selectivity.csv').open()))
afr=list(csv.DictReader((root/'protection'/'results'/'arc_flash.csv').open()))
p('protection/coordination.py sets an Eaton EDR-5000 relay on the 13.8 kV breaker, Magnum PXR power breakers with PXR 25 trip units in the 480 V switchgear and Power Defense breakers for feeders, PDUs and rack branches [24-31]. A pair is selective when the upstream earliest trip is later than the downstream latest clearing, with Eaton tolerances, at every current up to the maximum fault. Path A is shown; B is identical. Educational study, not PE reviewed.')
st=[['Device','Eaton breaker','Long delay','Short delay','Inst.','Maint. mode'],
 ['52-UA','EDR-5000 relay','51P 150 A, EI','-','50P 3,000 A','-'],
 ['52-TA','Magnum MPS-840','3,200 A, 4 s','8,000 A, 0.40 s','OFF','10,000 A'],
 ['GF-A','Magnum MPS-840','3,600 A, 4 s','7,200 A, 0.33 s','OFF','10,000 A'],
 ['QG1, QT','Magnum MPS-825/840','2,000 A, 12 s','4,400 A, 0.50 s','OFF','6,250 A+'],
 ['UPS-OUT-A','Magnum MPS-820','2,000 A, 4 s','6,000 A, 0.20 s','OFF','5,000 A'],
 ['PDU-P-A1','PD PDG3 600 A','500 A, 4 s','5,000 A, 0.10 s','7,200 A','1,500 A'],
 ['PDU-S-A1','PD PDG4 800 A','600 A, 4 s','1,800 A, 0.10 s','6,800 A','2,000 A'],
 ['R01-A','PD PDG2 50 A T/M','thermal','-','567-1,265 A','-']]
t=Table(st,colWidths=[62,104,80,90,80,85],hAlign='LEFT')
t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#193f53')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('FONTSIZE',(0,0),(-1,-1),8.6),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#eef4f5')]),('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),3)]))
items.extend([t,Spacer(1,6)])
items.append(Image(str(root/'docs/figures/tcc_utility_path.png'),width=215,height=168))
gaps=[r for r in pc if r['result'] not in ('SELECTIVE','SAME SCOPE')]
p(f"{sum(r['result']=='SELECTIVE' for r in pc)} of {len(gaps)+sum(r['result']=='SELECTIVE' for r in pc)} pair and mode checks are selective and every interrupting rating passes. Chiller feeders are 450 AT breakers (Carrier MOCP 450 A) on the drawings, schedule and study alike. On the UPS inverter (150% for 300 ms), rack and PDU secondary breakers clear inside the current-limit window. Two gaps stay open:")
gp=[['','Close-in RPP fault','One generator running'],
 ['Selective to','7.15 of 8.55 kA (PDU primary over rack)','4.17 of 5.58 kA (QG1, QT over GF-A)'],
 ['Cause','PDG3 fixed 7,200 A override is reached through the PDU transformer','One set sustains 5,640 A, below the GF-A 7,200 A short delay'],
 ['Consequence','PDU A1 trips; racks stay up on cord B without redundancy','Tie or surviving set breaker opens; one or both paths on battery until G3 connects'],
 ['Next change','Higher-override PDU frame or Eaton tested data; recheck inrush','51V on the generator (EDR-5000) or a one-set PXR setting group on GF-A']]
tab([gp[0]]+[[Paragraph(c,style['cell']) for c in row] for row in gp[1:]],[75,213,213])
start(10,'Arc flash (IEEE 1584-2018)')
p('protection/ieee1584.py implements IEEE 1584-2018 [32] and reproduces the Annex D.1 and D.2 worked examples. protection/arc_flash.py uses the fault study currents, full and reduced arcing current for VCB, VCBB and HCB electrodes, and the clearing time of the protecting device at the current it actually sees. Generator-fed arcs follow the Cat decrement [18]. Arc duration is capped at 2 s.')
def afv(loc,mode,m):
    r=[x for x in afr if x['location'].startswith(loc) and x['mode'].startswith(mode) and x['maintenance_mode']==m][0]
    return f"{float(r['incident_energy_cal_cm2']):.1f} cal/cm², {float(r['clearing_s']):.2f} s"
at=[['Location','Mode','Maint. mode off','Maint. mode on'],
 ['TX-A 13.8 kV switchgear','utility',afv('TX-A primary','utility','n/a'),'-'],
 ['52-TA line side (cleared at 13.8 kV)','utility',afv('TX-A secondary','utility','n/a'),'-'],
 ['SWBD-A bus','utility',afv('SWBD-A main bus (MAIN-ATS-A), 52-TA','utility','OFF'),afv('SWBD-A main bus (MAIN-ATS-A), 52-TA','utility','ON')],
 ['SWBD-A bus','one generator',afv('SWBD-A main bus (MAIN-ATS-A), GF-A','generator, one','OFF'),afv('SWBD-A main bus (MAIN-ATS-A), GF-A','generator, one','ON')],
 ['IT distribution','utility',afv('UPS-A output','utility','OFF'),afv('UPS-A output','utility','ON')],
 ['PDU 415 V, line side of PDU-S','utility',afv('PDU A1 415 V','utility','OFF'),afv('PDU A1 415 V','utility','ON')],
 ['RPP panelboard','utility',afv('RPP A1','utility','OFF'),afv('RPP A1','utility','ON')],
 ['RPP panelboard','UPS inverter',afv('RPP A1','UPS inverter','OFF'),'same']]
tab([at[0]]+[[Paragraph(c,style['cell']) for c in row] for row in at[1:]],[150,80,135,136])
p('Maintenance mode (Eaton ARMS) is the biggest lever: it cuts the 480 V switchboard by about 90%, and on the 1,200 A and larger breakers it satisfies NEC 240.87. The worst location is the transformer 480 V terminals, which only the 13.8 kV relay can clear; an arc-flash light-sensor relay or transformer differential protection would be needed for live work there. The PDU secondary line side is high without maintenance mode because the arcing current falls below the PDU primary short delay that was raised for inrush. One-generator operation is slow for the same reason as the coordination gap. Inverter-fed arcs are small because the UPS limits current and stops after 300 ms, although IEEE 1584 was not validated for inverter sources.')
start(11,'References')
p('Equipment data are manufacturer values used as preliminary candidates. Study assumptions are stated where they are used.')
style.add(ParagraphStyle('ref',fontName='Helvetica',fontSize=7.4,leading=8.9,textColor=colors.HexColor('#223842'),leftIndent=20,firstLineIndent=-20,spaceAfter=2))
for i,(t,u) in enumerate(refs,1):
    items.append(Paragraph(f'[{i}]&nbsp;&nbsp;{t}'+(f' <link href="{u}" color="#11756f">{u.replace("&","&amp;")}</link>' if u else ''),style['ref']))
def footer(c,d):
    c.setFillColor(colors.HexColor('#53727c'));c.setFont('Helvetica',8);c.drawString(45,26,'1 MW DATA HALL   /   HYPOTHETICAL DESIGN   /   NOT PE REVIEWED OR STAMPED');c.drawRightString(565,26,str(d.page))
SimpleDocTemplate(str(root/'report/Design_Report.pdf'),pagesize=letter,rightMargin=45,leftMargin=45,topMargin=42,bottomMargin=44).build(items,onFirstPage=footer,onLaterPages=footer)
