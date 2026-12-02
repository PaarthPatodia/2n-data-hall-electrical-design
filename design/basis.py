"""Data Hall Project engineering assumptions, SI units; stand-alone standard library."""
from math import sqrt
rack_count, rack_kw = 40, 25
it_output = rack_count*rack_kw/0.985
it_input = it_output/0.97
flow = 2*29.6
primary = 29.6*100/1000/.68
secondary = flow*200/1000/.68
protected = 110 + secondary + 3
chiller = 239.3
cooling = 2*(chiller+primary)+protected
initial = it_input + protected/.95 + 23
essential = initial + 2*(chiller+primary)
two_chiller_peak = essential + 75
peak = two_chiller_peak + primary + chiller
utility_peak = peak+25
heat = initial+2*primary+55
tank_volume, delta_t, utilization = 42, 5.56, .80
tank_kwh = tank_volume*4.18*1000*delta_t*utilization/3600
gen_amp = peak*1000/(sqrt(3)*480*.90)
rate_one = 261.6 + (peak/2500-.75)/.25*(321.9-261.6)
bulk_litres, usable_fraction = 15000,.90
if __name__ == '__main__':
    print(f'Cooling {cooling:.3f} kW; heat {heat:.3f} kW; generator {peak:.3f} kW / {gen_amp:.2f} A; fuel {2*rate_one:.2f} L/h')
