"""One-second energy balance. Run from any directory. t is the start of [t,t+1)."""
import csv, sys
from pathlib import Path
from dataclasses import dataclass
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'design'))
import basis as b
out=Path(__file__).resolve().parent

@dataclass(frozen=True)
class Case:
    name: str
    ready: tuple  # qualified synchronized generators at the start of these seconds
    restart_delay: int = 90
    bus: str = ''
    trip: int = 0
    lost: str = ''  # failed bus AND associated load path; rack/ATS transfer assumed successful

cases=[Case('normal_N_plus_one',(15,25)),Case('late_chillers',(15,25),660),
       Case('GA_fault_spare_to_GB',(18,75),90,'A'),Case('GB_fault_spare_to_GA',(18,75),90,'B'),
       Case('GA_fault_spare_unavailable',(18,),90,'A'),
       Case('GA_fault_plus_UPS_A_lost',(18,),90,'A',lost='A'),
       Case('running_generator_trip',(15,25),trip=285),
       Case('trip_during_tank_recharge',(15,25),trip=420)]

def export(name,rows):
    with (out/name).open('w',newline='') as f:
        w=csv.DictWriter(f,rows[0]);w.writeheader()
        for row in rows:w.writerow({k:round(v,6) if isinstance(v,float) else v for k,v in row.items()})

def run(case,seconds=1800):
    # Available AC output energy at end of life. Each side alone gets 10 minutes.
    capacity=[b.it_output/6]*2+[b.protected/6]*2
    energy=capacity.copy()
    share={'A':[0,1],'B':[1,0],'':[.5,.5]}[case.lost]
    tank=b.tank_kwh
    rows=[]
    pickup=case.ready[1]+5 if len(case.ready)>1 else 10**9
    ch_start=[pickup+case.restart_delay,pickup+case.restart_delay+75]
    recovery_complete = False
    for t in range(seconds):
        machines=sum(t>=s for s in case.ready)
        # At 285 s G1 trips at full hall duty with charging enabled. G2 remains;
        # G3 starts on the trip and qualifies at 330 s. Bus tie stays closed.
        during_trip = case.trip and case.trip <= t < case.trip+45
        if during_trip:
            machines = 1
        if case.trip and t == case.trip:
            recovery_complete = False
            ch_start = [t+135,t+210]  # restart permissives after G3 qualifies
        # Open-transfer + five-second qualification, ten-second rectifier walk-in.
        walk=min(1,max(0,(t-pickup+1)/10))
        gen=walk*(b.it_input+b.protected/.95)+(23 if t>=pickup else 0)
        if case.bus and t>=pickup:
            share = [0,1] if case.bus=="A" else [1,0]
        demand=[b.it_output*s for s in share]+[b.protected*s for s in share]
        deficit=[]
        for i,kw in enumerate(demand):
            requested=kw*(1-walk)/3600
            used=min(energy[i],requested)
            energy[i]-=used
            deficit.append((requested-used)*3600)
        pump_count=sum(t>=s-5 for s in ch_start)
        frac=[min(1,max(0,(t-s+1)/60)) for s in ch_start]
        gen+=pump_count*b.primary+sum(frac)*b.chiller
        can_recover = t >= ch_start[1]+120 and machines==2 and not recovery_complete
        spare_fraction = min(1,(t-(ch_start[1]+120)+1)/60) if can_recover else 0
        spare_pump = machines==2 and t>=ch_start[1]+115 and not recovery_complete
        gen += b.primary*spare_pump + b.chiller*spare_fraction
        primary_flow = 29.6*(pump_count+int(spare_pump))
        excess_flow = max(0,primary_flow-b.flow)
        cold=sum(frac)*687.3
        extra_cold=spare_fraction*687.3
        tank_before=tank
        # Fixed peak thermal duty, including auxiliaries, bounds the first seconds.
        # No credit for cooling after loss of required protected circulation.
        circulation_ok=sum(deficit[2:])<1e-6
        need=max(0,b.heat-cold)
        draw=min(tank,need/3600) if circulation_ok else 0
        tank-=draw
        unmet_heat=max(0,need-draw*3600) if circulation_ok else b.heat
        # Four-pipe tank. Flow-balancing valves route unqualified primary water
        # around the cold outlet during restart. PP03 provides charge flow.
        tank_charge=0
        if can_recover and circulation_ok:
            tank_charge=min(excess_flow*4.18*b.delta_t,
                max(0,extra_cold-b.primary), max(0,cold+extra_cold-b.heat-b.primary),
                (b.tank_kwh-tank)*3600)
            tank+=tank_charge/3600
            if tank>=b.tank_kwh-1e-8:
                recovery_complete=True
        assert abs(tank-tank_before+draw-tank_charge/3600)<1e-8
        assert tank_charge<=excess_flow*4.18*b.delta_t+1e-7
        # Cap at 60 kW IT and 15 kW MU. Store 90% of charger input as usable AC.
        charge=0
        if t>=ch_start[1]+75:
            for i in range(4):
                kw=min((60 if i<2 else 15)*share[i%2],(capacity[i]-energy[i])*3600/.90)
                energy[i]+=kw*.90/3600
                charge+=kw
        gen+=charge
        assert gen<=machines*1250+1e-6 and min(energy)>-1e-8 and tank>=-1e-8
        rows.append(dict(second=t,available_sets=machines,tie='LOCKED_OPEN' if case.bus else 'CLOSED',
                         G1_online=int(t>=case.ready[0] and case.bus!='A' and not(case.trip and t>=case.trip)),
                         G2_online=int((case.bus=='A' and t>=case.ready[0]) or
                           (not case.bus and len(case.ready)>1 and t>=case.ready[1])),
                         G3_online=int((bool(case.bus) and len(case.ready)>1 and t>=case.ready[1]) or (case.trip and t>=case.trip+45)),
                         IT_A_AC_demand_kW=demand[0],IT_B_AC_demand_kW=demand[1],
                         MU_A_AC_demand_kW=demand[2],MU_B_AC_demand_kW=demand[3],
                         IT_A_discharge_kW=demand[0]*(1-walk)-deficit[0],IT_B_discharge_kW=demand[1]*(1-walk)-deficit[1],
                         MU_A_discharge_kW=demand[2]*(1-walk)-deficit[2],MU_B_discharge_kW=demand[3]*(1-walk)-deficit[3],
                         spare_start_command=int(case.trip and t>=case.trip),
                         fast_shed=int(during_trip),primary_flow_Ls=primary_flow,tank_charge_flow_Ls=tank_charge/(4.18*b.delta_t),
                         tank_charge_kW=tank_charge,tank_discharge_kW=draw*3600,
                         CH03_fraction=spare_fraction,PP03_on=int(spare_pump),
                         start_command=int(t>=1),ATS_generator=int(t>=pickup),rectifier_fraction=walk,
                         IT_A_kWh=energy[0],IT_B_kWh=energy[1],MU_A_kWh=energy[2],MU_B_kWh=energy[3],
                         battery_AC_kW=sum(demand)*(1-walk)-sum(deficit),primary_pumps=pump_count+int(spare_pump),
                         chiller1_fraction=frac[0],chiller2_fraction=frac[1],cooling_produced_kW=cold+extra_cold,
                         tank_kWh=tank,tank_percent=tank/b.tank_kwh*100,unmet_heat_kW=unmet_heat,
                         IT_unserved_kW=sum(deficit[:2])*.985,mechanical_unserved_kW=sum(deficit[2:]),
                         recharge_input_kW=charge,gen_kW=gen))
    export(case.name+'.csv',rows)
    first=lambda key:next((r['second'] for r in rows if r[key]>.001),None)
    return dict(case=case.name,pickup_s=pickup if pickup<seconds else None,
                compressor1_start_s=first('chiller1_fraction'),
                compressor2_start_s=first('chiller2_fraction'),
                both_at_duty_s=next((r['second'] for r in rows if r['chiller2_fraction']==1),None),
                tank_refilled_s=next((r['second'] for r in rows if r['tank_charge_kW']>0 and r['tank_percent']>99.999999),None),
                min_tank_percent=min(r['tank_percent'] for r in rows),
                peak_gen_kW=max(r['gen_kW'] for r in rows),first_thermal_shortfall_s=first('unmet_heat_kW'),
                first_unserved_IT_s=first('IT_unserved_kW'),unmet_thermal_kWh=sum(r['unmet_heat_kW'] for r in rows)/3600)
if __name__=='__main__':
    result=[run(c) for c in cases];export('summary.csv',result)
    assert result[0]['first_thermal_shortfall_s'] is None
    assert result[1]['first_thermal_shortfall_s'] is not None
    assert all(result[i]['first_unserved_IT_s'] is None for i in [0,1,2,3])
    assert result[4]['first_unserved_IT_s']==1200 and result[5]['first_unserved_IT_s']==600
    assert result[6]['first_unserved_IT_s'] is None and result[6]['first_thermal_shortfall_s'] is None
    for r in result:print(r)
