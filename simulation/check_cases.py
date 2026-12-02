"""Regression checks for the delivered CSVs. Run after simulate.py."""
import csv
from pathlib import Path
from math import isclose
import sys
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'design'))
import basis as b
def trace(name):
    with (root/'simulation'/(name+'.csv')).open() as f:
        return [{k:(v if k=='tie' else float(v)) for k,v in row.items()} for row in csv.DictReader(f)]
for f in (root/'simulation').glob('*.csv'):
    if f.stem=='summary':continue
    rows=trace(f.stem)
    assert len(rows)==1800
    prev=b.tank_kwh
    for t,r in enumerate(rows):
        assert r['second']==t and sum(r[g+'_online'] for g in ('G1','G2','G3'))==r['available_sets']
        assert r['gen_kW']<=1250*r['available_sets']+1e-5
        assert r['tank_charge_flow_Ls']<=max(0,r['primary_flow_Ls']-b.flow)+1e-5
        assert r['CH03_fraction']>0 or r['tank_charge_kW']==0
        assert isclose(r['tank_kWh']-prev,(r['tank_charge_kW']-r['tank_discharge_kW'])/3600,abs_tol=2e-6)
        prev=r['tank_kWh']
for name,t in [('running_generator_trip',285),('trip_during_tank_recharge',420)]:
    rows=trace(name)
    assert rows[t-1]['gen_kW']>1250
    for r in rows[t:t+45]:
        assert r['fast_shed']==1 and r['primary_pumps']==r['recharge_input_kW']==0
        assert isclose(r['gen_kW'],b.initial,abs_tol=.001)
    assert rows[t+45]['G3_online']==1
    assert not any(r['IT_unserved_kW'] or r['unmet_heat_kW'] for r in rows)
for name,first,share in [('GA_fault_spare_unavailable',1200,.5),('GA_fault_plus_UPS_A_lost',600,0)]:
    rows=trace(name)
    assert next(r['second'] for r in rows if r['IT_unserved_kW']>.01)==first
    assert abs(rows[0]['IT_A_discharge_kW']-b.it_output*share)<.001
    assert abs(rows[0]['MU_A_discharge_kW']-b.protected*share)<.001
print('Eight cases verified, including machine states, trip shedding, per-path discharge, hydraulic limits and tank energy conservation.')
