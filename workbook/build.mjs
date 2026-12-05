import fs from 'node:fs';
import {Workbook,SpreadsheetFile} from '@oai/artifact-tool';
const wb=Workbook.create();
function sheet(name,headers,rows,widths){
 const s=wb.worksheets.add(name);s.showGridLines=false;
 s.getRange('A1').values=[['DATA HALL PROJECT     '+name]];
 s.getRange('A1').format.font={name:'Arial',size:15,bold:true,color:'#183C52'};
 s.getRangeByIndexes(2,0,1,headers.length).values=[headers];
 const top=s.getRangeByIndexes(2,0,1,headers.length);
 top.format={fill:'#183C52',font:{color:'#FFFFFF',bold:true,size:10},rowHeight:30,wrapText:true};
 rows.forEach((row,i)=>row.forEach((v,j)=>{
  const c=s.getCell(i+3,j);
  if(typeof v==='string'&&v.startsWith('='))c.formulas=[[v]];
  else c.values=[[v]];
 }));
 widths.forEach((w,j)=>s.getRangeByIndexes(2,j,rows.length+1,1).format.columnWidth=w);
 s.getRangeByIndexes(3,0,rows.length,headers.length).format.rowHeight=23;
 s.freezePanes.freezeRows(3);return s;
}
const d=sheet('Demand',['Quantity','Value','Unit','Basis'],[
 ['Rack count',40,'racks','Project inventory'],['Rack power',25,'kW','Full duty'],['Distribution efficiency',.985,'fraction','Planning'],['IT UPS efficiency',.97,'fraction','AC mode estimate'],['Mechanical UPS efficiency',.95,'fraction','Planning'],['Primary flow per chiller',29.6,'L/s','Carrier catalog'],['Hall flow','=2*B9','L/s','Match duty primary flow'],['Pump wire efficiency',.68,'fraction','Assumption'],['Primary head',100,'kPa','Per active circuit'],['Hall head',200,'kPa','Index circuit budget'],['Chiller package',239.3,'kW','Carrier standard 30RB210'],['Room fans',110,'kW','11 units x 10 kW'],['Cooling controls',3,'kW','Allowance'],['Secondary pump','=B10*B13/1000/B11','kW','One running'],['One primary pump','=B9*B12/1000/B11','kW','Two running'],['Protected cooling','=SUM(B15:B17)','kW','Entire load on either MU'],['Cooling total','=B19+2*(B14+B18)','kW','Includes room and plant equipment'],['IT UPS output','=B4*B5/B6','kW','One path available'],['Generator initial','=B21/B7+B19/B8+23','kW','23 kW support and room services'],['Generator full cooling','=B22+2*(B14+B18)','kW','Before recharge'],['Generator recharge',75,'kW','Site-wide enforced AC input cap'],['Generator peak','=B23+B24+B14+B18','kW','Three chillers + three pumps + charger cap'],['Facility PF',.9,'fraction','Planning aggregate'],['Generator feeder','=B25*1000/(SQRT(3)*480*B26)','A','Each of GF-A and GF-B'],['Utility peak','=B25+25','kW','Nonessential services restored'],['Thermal duty','=B22+2*B18+55','kW thermal','Includes latent allowance; see design'],['Effective tank volume',42,'m3 gross','80% usable']],[34,20,17,56]);
d.getRange('B4:B30').setNumberFormat('#,##0.000');
const fuel=sheet('Fuel',['Quantity','Value','Unit','Basis'],[
 ['Set loading','=Demand!B25/2500','fraction','Two equal sets'],['75% point',261.6,'L/h per set','Cat EM7601'],['100% point',321.9,'L/h per set','Cat EM7601'],['Two sets burn','=2*(B5+(B4-0.75)/0.25*(B6-B5))','L/h','Valid for 75–100% loading only'],['Usable tank fraction',.90,'fraction','Planning allowance'],['Gross tank',15000,'L','Candidate'],['Autonomy','=B9*B8/B7','h','Sustained scheduled peak'],['24 h required gross','=24*B7/B8','L','No deliveries'],['48 h required gross','=48*B7/B8','L','No deliveries'],['Curve range','=IF(AND(B4>=0.75,B4<=1),"VALID","USE OTHER CURVE SEGMENT")','check','Other points in design.md']],[34,27,18,52]);fuel.getRange('B4:B12').setNumberFormat('#,##0.00');
sheet('Transformers',['ID','Count','Primary V','Secondary V','Unit kVA','Worst duty kVA','Load fraction','Primary FLA','Secondary FLA','Basis'],[
 ['TX-A / TX-B',2,13800,480,2500,'=Demand!B28/Demand!B26','=F4/E4','=E4*1000/(SQRT(3)*C4)','=E4*1000/(SQRT(3)*D4)','Each serves full recovered hall; verify losses and taps'],
 ['PDU-A/B 1..4',8,480,415,300,'=10*Demand!B5/0.95','=F5/E5','=E5*1000/(SQRT(3)*C5)','=E5*1000/(SQRT(3)*D5)','10 racks per PDU per path; full surviving load']],[27,10,15,15,14,20,18,17,18,67]).getRange('F4:I5').setNumberFormat('#,##0.000');
const feeds=[
 // tag, circuits, current, sizing multiplier, minimum (override), conductor description, available A, trip/fuse A, basis
 ['GF-A',1,'=Demand!B27',1.25,0,'4,000 A Cu busway',4000,3600,'GA to MAIN-ATS-A; full site demand'],
 ['GF-B',1,'=Demand!B27',1.25,0,'4,000 A Cu busway',4000,3600,'GB to MAIN-ATS-B; full site demand'],
 ['QG1/QG2/QG3A/QG3B',4,'=1562*1000/(SQRT(3)*480)',1.25,0,'2,500 A Cu busway',2500,2500,'Machine-rated lead; G3 common stem same size'],
 ['QT',1,'=2*1562*1000/(SQRT(3)*480)',1,0,'4,000 A switchgear internal',4000,4000,'Two-set max; specify 100% continuous gear'],
 ['TX-A/B secondary',2,'=Transformers!I4',1.25,0,'4,000 A Cu busway',4000,4000,'Full TX FLA; verify transformer protection'],
 ['MV-A/B',2,'=Transformers!H4',1.25,0,'15 kV shielded cable, supplier ampacity >= 150 A',150,150,'15 kV class 600 A frame + relay; 150 A preliminary pickup'],
 ['IT rectifier A/B',2,1860,1.25,0,'8 x 500 kcmil Cu per phase',3040,2500,'Eaton 1250 kVA Table 6; confirm input OCPD'],
 ['IT bypass A/B',2,1443,1.25,0,'6 x 500 kcmil Cu per phase',2280,2000,'Eaton Table 6 bypass; same-path source'],
 ['IT UPS output A/B',2,1504,1.25,0,'6 x 500 kcmil Cu per phase',2280,2000,'Static bypass and downstream coordination to verify'],
 ['PDU primary A/B1..4',8,'=Transformers!H5',1.25,0,'2 x 250 kcmil Cu per phase',510,500,'3 current-carrying conductors per raceway'],
 ['PDU secondary A/B1..4',8,'=Transformers!I5',1.25,0,'2 x 500 kcmil Cu per phase + neutral',688,600,'4 CCC: 2 x min(380,430 x 0.80) A; check harmonics'],
 ['Rack branch A/B',80,'=Demand!B5*1000/(SQRT(3)*415*0.95)',1.25,0,'#6 Cu phases + full neutral; dedicated raceway',60,50,'4 CCC: min(65,75 x 0.80) A; 3-pole'],
 ['Chiller ATS / CH01..03',3,'=Demand!B14*1000/(SQRT(3)*480*0.9)',1,422.9,'2 x 4/0 Cu per phase',460,450,'450 AT Power Defense PDG3 breaker (PXR 25, 600 A frame), 600 A ATS; Carrier MCA 422.9 A, MOCP 450 A'],
 ['Primary pump PP01..03',3,'=Demand!B18*1000/(SQRT(3)*480*0.85)',1.25,0,'#10 Cu',35,30,'30 A ATS; provisional 7.5 hp VFD package, verify input MCA'],
 ['MU-A/B input',2,'=(Demand!B19/0.95+15)*1000/(SQRT(3)*480*0.95)',1.25,0,'300 kcmil Cu',285,250,'15 kW mechanical charge share of 75 kW total; enforce'],
 ['MU-A/B output',2,'=160000/(SQRT(3)*480)',1.25,0,'250 kcmil Cu',255,250,'Full inverter kVA; 3 phase 3 wire'],
 ['Room units CU01..12',12,'=10000/(SQRT(3)*480*.9)',1.25,0,'#10 Cu',35,30,'30 A ATS; fan-only configuration; verify unit MCA/MOCP'],
 ['Secondary pump SP01..02',2,'=Demand!B17*1000/(SQRT(3)*480*.85)',1.25,0,'#6 Cu',65,60,'60 A ATS; verify VFD and motor data'],
 ['Controls',1,'=3000/(SQRT(3)*480*.9)',1.25,0,'#12 Cu',25,20,'30 A ATS; local control transformer and DC ride-through'],
 ['Support / room services',2,'=23000/(SQRT(3)*480*.9)',1.25,0,'#6 Cu',65,50,'Dual-supply ATS support panel; alternate raw feeders'],
 ['Nonessential panel',1,'=25000/(SQRT(3)*480*.9)',1.25,0,'#6 Cu',65,50,'Utility duty; shed when on generator']
];
const fr=feeds.map(([id,n,i,m,min,c,a,b,note],j)=>{let r=j+4;return [id,n,i,m,min,'=MAX(C'+r+'*D'+r+',E'+r+')',c,a,b,'=IF(AND(H'+r+'>=F'+r+',I'+r+'<=H'+r+',I'+r+'>=F'+r+'),"OK","REVIEW")',note]});
sheet('Feeders and breakers',['Circuit / OCPD ID','Qty groups','Design A','Factor','MCA floor A','Required A','Candidate conductor / assembly','Ampacity A','Trip / fuse A','Thermal screen','Configuration / selection basis'],fr,[33,13,15,11,14,17,56,16,17,20,83]).getRange('C4:F24').setNumberFormat('#,##0.00');
sheet('Rack circuits',['Rack','A panel / branch','B panel / branch','Line V','Rack kW','PF','Normal A per cord','Survivor A','125% A','Breaker A','Length m','Drop %','Result'],Array.from({length:40},(_,j)=>{let r=j+4,k=Math.floor(j/10)+1,b=String(j%10+1).padStart(2,'0');return ['R'+String(j+1).padStart(2,'0'),'PDU-A'+k+' / '+b,'PDU-B'+k+' / '+b,415,'=Demand!B5',.95,'=H'+r+'/2','=E'+r+'*1000/(SQRT(3)*D'+r+'*F'+r+')','=1.25*H'+r,50,30,'=100*SQRT(3)*H'+r+'*K'+r+'/1000*(1.65*F'+r+'+0.16*SQRT(1-F'+r+'^2))/D'+r,'=IF(I'+r+'<=J'+r+',"OK","REVIEW")']}),[14,24,24,13,14,12,20,18,16,15,15,15,15]).getRange('G4:L43').setNumberFormat('#,##0.00');
sheet('Review',['Item','Basis and remaining engineering check'],[
 ['Current basis','Peak demand is at LV loads. Add actual feeder and upstream transformer losses to source demand.'],
 ['Design screen','125% project allowance for continuous loads. Equipment-specific MCA, motor, generator and transformer rules require distinct review.'],
 ['Distribution','3-phase copper, 75 C terminals, 30 C ambient. Each parallel set occupies its own raceway. Verify derating, neutral and EGC per raceway.'],
 ['Dual feeds','For each local ATS repeat the listed feeder on BOTH source inputs plus one load-side run. Quantity counts equipment groups.'],
 ['Grounding','TX neutral grounding, generator separately derived status and switching poles depend on neutral scheme. Engineer this before selecting ATS poles.'],
 ['Protection','Thermal OK does not establish interrupting duty, selectivity, arc flash or ATS withstand. Obtain source and device curves.'],
 ['Fault screen','Network study (study/network_study.py): worst 480 V duty 55.9 kA at TX secondary, 500 MVA utility, incl. 4 x FLA motor allowance, vs candidate 65 kA gear. Replaces the 52.3 kA infinite-source screen. Assumed impedances; verify with utility and vendor data.'],
 ['Rack drop','Balanced three-phase, 30 m assumed one-way, R/X = 1.65/0.16 ohm/km. Check actual path length, harmonics and cumulative drop.'],
 ['Mechanical','Confirm MCA/MOCP, inrush, overload relay and VFD bypass for each selected machine. 480 V source must meet equipment terminal limits.'],
 ['Battery circuits','DC disconnect and string conductors depend on battery fault current, endpoint and approved cabinet arrangement.'],
 ['Operating scope','Main ATS and utility 4000 A rated; ordinary support loads include 23 kW allowance. Separate statutory emergency loads require building program.']
],[29,130]);
wb.recalculate();
let amps=d.getRange('B27').values[0][0];if(Math.abs(amps-2690.11)>.1)throw Error('Demand mismatch '+amps);
d.getRange('B5').values=[[26]];wb.recalculate();if(d.getRange('B27').values[0][0]<=amps)throw Error('Driver linkage lost');
d.getRange('B5').values=[[25]];wb.recalculate();
await (await SpreadsheetFile.exportXlsx(wb)).save('Electrical_Schedules.xlsx');
console.log(amps,wb.worksheets.getItem('Feeders and breakers').getRange('J4:J24').values.flat());
