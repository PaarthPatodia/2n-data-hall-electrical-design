"""Generator transient and load-acceptance screen for the three Cat D1250 GC sets. Standard library only.

Run from any directory after simulation/simulate.py:  python generator/load_acceptance.py
Writes generator/results/load_steps.csv and generator/results/sequence_fixes.csv.

What this is. A simplified step-response screen, not a dynamic simulation. Every block load step,
load ramp, load rejection and trip that the one-second outage traces contain is converted to a
per-set step (kW, kVA) and checked against ISO 8528-5 performance class G3:

* Voltage dip comes from Caterpillar's published motor-starting curve for this package (kVA versus
  % voltage dip at 0.6 pf, generator data for EM7601). Using the 0.6 pf curve for higher power
  factor loads (UPS rectifiers at 0.99) overstates the dip, so it is conservative. A transient-
  reactance hand check, dip = x'd*s / (1 + x'd*s), is reported beside it.
* Frequency dip is not published for this model. Caterpillar states only that the set "conforms to
  ISO 8528-5 G3 load acceptance requirements" and "accepts 100% block load in one step" (NFPA 110).
  The screen therefore asks whether a step fits inside the largest step the engine can take while
  holding G3 (G3_STEP, set from the ISO 8528-5 BMEP guidance, see below), and scales frequency dip
  and recovery time linearly from the G3 limits for larger steps. Steps between G3_STEP and 100% of
  rating are flagged "OUTSIDE G3 (screen)": the set is expected to accept them (NFPA 110), but not within G3.
* A running-set trip is the one event where the surviving set is briefly overloaded before the
  hardwired shed opens. That interval uses the swing equation with the published alternator rotor
  inertia (engine inertia ignored, so the drop is overstated).

ISO 8528-5 G3_STEP. ISO 8528-5 Figure 6 gives guide values for the first load step against brake mean
effective pressure (higher BMEP, smaller step). The C32 runs at 409 psi (2,820 kPa) BMEP at the
standby rating. Caterpillar's worked example (white paper LEXE22885, 78.1 L engine at about
2,130 kPa) takes a first step of 37%. Scaling inversely with BMEP gives about 28% for the C32; this
study uses 25% and reports 20% and 37% as sensitivities. Replace with Cat's transient data (TMI or
factory load-step report) before relying on it.

Educational study of a hypothetical design. Not reviewed or stamped by a licensed Professional Engineer.
"""
import csv, math, sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'design'))
import basis as b  # noqa: E402
out = root / 'generator' / 'results'

# ---------------------------------------------------------------- manufacturer data
# Caterpillar D1250 GC (60 Hz) standby, package EM7601, generator frame E3875L4, 480 V
# (spec sheet LEHE20274 and generator data sheet, dated 2026-03-30).
SET_KW, SET_KVA = 1250.0, 1563.0
XD_TRANSIENT = 0.1539            # X'd saturated, per unit on 1,563 kVA
TD_TRANSIENT = 0.271             # T'd, s
J_ROTOR = 24.32                  # alternator rotor inertia, kg m^2 (engine flywheel not published)
BMEP_KPA = 409 * 6.894757        # 409 psi at 1,250 ekW
# Motor starting capability, 0.6 pf: (kVA, % voltage dip) for one set.
SKVA_CURVE = [(0, 0.0), (269, 2.5), (519, 5.0), (807, 7.5), (1071, 10.0), (1368, 12.5), (1652, 15.0),
              (1964, 17.5), (2304, 20.0), (2669, 22.5), (3067, 25.0), (3580, 27.5), (4132, 30.0),
              (5023, 32.5), (5491, 35.0), (6209, 37.5), (6919, 40.0)]
# Carrier 30RB-27PD p.48, size 210, 460 V, XL start: ICF (maximum instantaneous current flow during
# the start of the last compressor with the others running) 630.9 A.
CHILLER_ICF_A, CHILLER_ICF_V = 630.9, 460.0
UPS_PF, SUPPORT_PF = 0.99, 0.90  # Eaton 9395XC input power factor (minimum 0.99 at full load)

# ISO 8528-5 performance class G3 operating limits (diesel, isochronous)
G3 = dict(freq_dip=7.0, freq_recovery=3.0, volt_dip=15.0, volt_recovery=4.0, freq_rise=10.0, volt_rise=20.0)
G3_STEP = 0.25                   # largest single step (fraction of rated kW) assumed to stay within G3
G3_STEP_RANGE = (0.20, 0.37)
SHED_TIME = 0.10                 # s, trip contact to chiller/charger breakers open (6 cycles), assumption
FAST_SHED = 0.05                 # s, proposed: 86G lockout contacts wired direct to shunt trips (3 cycles)
TRIP_HOLD = 45                   # s, single set until G3 qualifies (simulation/simulate.py)

H = 0.5 * J_ROTOR * (2 * math.pi * 30) ** 2 / (SET_KW * 1000)    # inertia constant on kW base, s


def volt_dip(kva):
    """% voltage dip for a kVA step on one set, from the Cat 0.6 pf motor-starting curve."""
    for (k0, d0), (k1, d1) in zip(SKVA_CURVE, SKVA_CURVE[1:]):
        if kva <= k1:
            return d0 + (d1 - d0) * (kva - k0) / (k1 - k0)
    return float('inf')


def volt_dip_xd(kva):
    s = XD_TRANSIENT * kva / SET_KVA
    return 100 * s / (1 + s)


def freq(step_pu, g3_step=None):
    g3_step = g3_step or G3_STEP
    """Linear step-response estimate: G3 limit reached at exactly g3_step."""
    r = max(step_pu, 0) / g3_step
    return G3['freq_dip'] * r, G3['freq_recovery'] * r


def swing_drop(overload_pu, seconds=SHED_TIME):
    """% frequency fall while one set carries more than its rating before shedding (no governor help)."""
    return 100 * overload_pu * seconds / (2 * H)


def verdict(step_pu, after_pu, vdip, fdip, g3_step=None):
    g3_step = g3_step or G3_STEP
    if after_pu > 1.0 + 1e-9:
        return 'FAIL overload'
    if vdip <= G3['volt_dip'] and step_pu <= g3_step + 1e-9 and fdip <= G3['freq_dip'] + 1e-9:
        return 'WITHIN G3 (screen)'
    return 'OUTSIDE G3 (screen)'


def trace(case):
    with (root / 'simulation' / f'{case}.csv').open() as f:
        return [{k: float(v) if k not in ('tie',) else v for k, v in r.items()} for r in csv.DictReader(f)]


def event(case, name, t, sets, before_kw, step_kw, step_kva, note, swing=0.0, g3_step=None):
    """One per-set step. before_kw and step values are per running set."""
    step_pu, after_pu = step_kw / SET_KW, (before_kw + step_kw) / SET_KW
    vdip = volt_dip(step_kva)
    fdip, frec = freq(step_pu, g3_step)
    fdip += swing
    return dict(case=case, event=name, time_s=t, sets_online=sets,
                load_before_kw_per_set=before_kw, step_kw_per_set=step_kw, step_kva_per_set=step_kva,
                step_percent=100 * step_pu, load_after_percent=100 * after_pu,
                voltage_dip_percent=vdip, voltage_dip_xd_check_percent=volt_dip_xd(step_kva),
                frequency_dip_estimate_percent=fdip, frequency_recovery_estimate_s=frec,
                overload_swing_drop_percent=swing,
                verdict=verdict(step_pu, after_pu, vdip, fdip, g3_step), note=note)


def chiller_start_kva():
    return math.sqrt(3) * CHILLER_ICF_V * CHILLER_ICF_A / 1000


def steps(g3_step=None):
    """All load events in the traces, per running set."""
    rows = []
    for case in ['normal_N_plus_one', 'GA_fault_spare_to_GB', 'running_generator_trip', 'trip_during_tank_recharge']:
        r = trace(case)
        g = [x['gen_kW'] for x in r]
        n = [int(x['available_sets']) for x in r]
        pickup = next(i for i, x in enumerate(r) if x['ATS_generator'])
        sets = n[pickup]
        # 1. Main ATSs close on the generator bus: support load and the first second of the 10 s walk-in.
        rows.append(event(case, 'Pickup: support load + first second of UPS rectifier walk-in', pickup, sets,
                          0.0, g[pickup] / sets, (23 / SUPPORT_PF + (g[pickup] - 23) / UPS_PF) / sets,
                          'Both main ATSs close together; walk-in modeled as a 10 s linear ramp', g3_step=g3_step))
        ramp = max(g[t] - g[t - 1] for t in range(pickup + 1, pickup + 10))
        rows.append(event(case, 'UPS rectifier walk-in, worst 1 s increment', pickup + 1, sets,
                          g[pickup] / sets, ramp / sets, ramp / UPS_PF / sets,
                          f'Ramp {100 * ramp / sets / SET_KW:.1f}% of rating per second per set', g3_step=g3_step))
        # 2. Compressor starts: Carrier ICF inrush at 0.6 pf (the curve pf), all running sets share.
        skva = chiller_start_kva()
        for key, label in [('chiller1_fraction', 'CH01'), ('chiller2_fraction', 'CH02'), ('CH03_fraction', 'CH03 (tank recharge)')]:
            t = next((i for i, x in enumerate(r) if x[key] > 0), None)
            if t is None:
                continue
            m = n[t]
            rows.append(event(case, f'{label} compressor start (Carrier ICF inrush)', t, m, g[t - 1] / m,
                              skva * 0.6 / m, skva / m, f'ICF {CHILLER_ICF_A} A at {CHILLER_ICF_V:.0f} V = {skva:.0f} kVA, 0.6 pf assumed', g3_step=g3_step))
        # 3. UPS battery recharge enabled (step in the trace)
        t = next(i for i, x in enumerate(r) if x['recharge_input_kW'] > 0)
        rows.append(event(case, 'UPS battery recharge enabled', t, n[t], g[t - 1] / n[t], (g[t] - g[t - 1]) / n[t],
                          (g[t] - g[t - 1]) / UPS_PF / n[t], 'Eaton "On Generator" input limits charger current', g3_step=g3_step))
        # 4. Running-set trip: survivor overloaded for SHED_TIME, then carries the shed load alone.
        trip = next((i for i in range(1, len(r)) if n[i] < n[i - 1]), None)
        if trip:
            before, after = g[trip - 1] / 2, g[trip]
            overload = g[trip - 1] / SET_KW - 1
            rows.append(event(case, 'Running set trips; G2 alone after hardwired shed', trip, 1, before,
                              after - before, (after - before) / UPS_PF,
                              f'Unshed demand {g[trip - 1]:,.0f} kW = {100 * g[trip - 1] / SET_KW:.0f}% of one set for {SHED_TIME * 1000:.0f} ms',
                              swing=swing_drop(overload), g3_step=g3_step))
    # 5. Scenario events that are not steps in the traces
    rows.append(event('normal_N_plus_one', 'Walk-in defeated (UPS on static bypass or ECO at transfer)', 30, 2, 0.0,
                      b.initial / 2, (b.initial - 23) / 2 / 0.95 + 23 / SUPPORT_PF / 2,
                      'Whole hall as one block on two sets; ECO is inhibited on generator by the Eaton "On Generator" input', g3_step=g3_step))
    rej = b.peak / 2
    rows.append(dict(case='normal_N_plus_one', event='Utility returns: open-transition retransfer of both paths (load rejection)',
                     time_s='', sets_online=2, load_before_kw_per_set=rej, step_kw_per_set=-rej, step_kva_per_set=rej / .92,
                     step_percent=-100 * rej / SET_KW, load_after_percent=0.0, voltage_dip_percent='', voltage_dip_xd_check_percent='',
                     frequency_dip_estimate_percent='', frequency_recovery_estimate_s='', overload_swing_drop_percent=0.0,
                     verdict='VENDOR DATA', note=f'G3 rejection limits +{G3["freq_rise"]:.0f}% frequency, +{G3["volt_rise"]:.0f}% voltage; Cat claims G3 for acceptance only'))
    return rows


def fixes():
    """Sequence changes for every step that is not WITHIN G3 (screen), re-checked with the same screen."""
    rows = []
    ups_in = b.it_input + b.protected / .95
    # Trip at 285 s: G2 goes from half of 1,769.2 kW to 1,206.9 kW.
    for case in ['running_generator_trip', 'trip_during_tank_recharge']:
        r = trace(case); g = [x['gen_kW'] for x in r]; n = [int(x['available_sets']) for x in r]
        trip = next(i for i in range(1, len(r)) if n[i] < n[i - 1])
        before, after = g[trip - 1] / 2, g[trip]
        swing = swing_drop(g[trip - 1] / SET_KW - 1, FAST_SHED)
        # Largest residual step that keeps swing drop + step dip inside the G3 frequency limit, 10% margin.
        allow = 0.9 * G3_STEP * SET_KW * (G3['freq_dip'] - swing) / G3['freq_dip']
        cut = max(0.0, after - before - allow)
        limit = math.floor((1 - cut / ups_in) * 20) / 20    # Eaton setting rounded down to 5%
        cut = (1 - limit) * ups_in
        battery_kwh = cut * TRIP_HOLD / 3600
        e = event(case, f'FIX: {FAST_SHED * 1000:.0f} ms shed + UPS input limit {100 * limit:.0f}% until G3 is on line', trip, 1,
                  before, after - cut - before, (after - cut - before) / UPS_PF,
                  f'Batteries carry {cut:.0f} kW for {TRIP_HOLD} s ({battery_kwh:.1f} kWh of {2 * b.it_output / 6:.0f} kWh IT battery)',
                  swing=swing)
        rows.append(e)
    # Walk-in defeated: stagger the A and B main ATS transfers so each path is a separate block.
    rows.append(event('normal_N_plus_one', 'FIX: stagger main ATS-B transfer 10 s after ATS-A', 30, 2, 0.0, b.initial / 4,
                      (b.initial - 23) / 4 / 0.95 + 23 / SUPPORT_PF / 4,
                      'Even with walk-in defeated each block is half the hall; path B rides its battery 10 s longer'))
    rej = b.peak / 4
    rows.append(dict(case='normal_N_plus_one', event='FIX: retransfer path A, then path B 60 s later', time_s='', sets_online=2,
                     load_before_kw_per_set=2 * rej, step_kw_per_set=-rej, step_kva_per_set=rej / .92,
                     step_percent=-100 * rej / SET_KW, load_after_percent=100 * rej / SET_KW, voltage_dip_percent='',
                     voltage_dip_xd_check_percent='', frequency_dip_estimate_percent='', frequency_recovery_estimate_s='',
                     overload_swing_drop_percent=0.0, verdict='VENDOR DATA',
                     note='Halves each rejection to about 40% of rating; confirm with Cat 100% rejection test data'))
    return rows


def sensitivity():
    """Count of non-G3 events for each assumed G3 step size."""
    res = []
    global G3_STEP
    base = G3_STEP
    for s in (G3_STEP_RANGE[0], base, G3_STEP_RANGE[1]):
        G3_STEP = s
        ev = steps(s) + fixes()
        res.append(dict(g3_step_percent=100 * s, events=len(ev),
                        pass_g3=sum(e['verdict'] == 'WITHIN G3 (screen)' for e in ev),
                        nfpa110_only=sum(e['verdict'] == 'OUTSIDE G3 (screen)' for e in ev),
                        overload=sum(e['verdict'] == 'FAIL overload' for e in ev),
                        vendor_data=sum(e['verdict'] == 'VENDOR DATA' for e in ev),
                        fixed_sequence_all_g3=all(e['verdict'] in ('WITHIN G3 (screen)', 'VENDOR DATA') for e in fixes())))
    G3_STEP = base
    return res


def write(name, rows):
    out.mkdir(parents=True, exist_ok=True)
    with (out / name).open('w', newline='') as f:
        w = csv.DictWriter(f, rows[0]); w.writeheader()
        for r in rows:
            w.writerow({k: round(v, 3) if isinstance(v, float) else v for k, v in r.items()})


def main():
    ev, fx, sens = steps(), fixes(), sensitivity()
    write('load_steps.csv', ev); write('sequence_fixes.csv', fx); write('g3_step_sensitivity.csv', sens)
    write('generator_data.csv', [dict(item=k, value=v) for k, v in [
        ('set_kw', SET_KW), ('set_kva', SET_KVA), ('xd_transient_pu', XD_TRANSIENT), ('Td_transient_s', TD_TRANSIENT),
        ('rotor_inertia_kgm2', J_ROTOR), ('inertia_constant_H_s', H), ('bmep_kpa', BMEP_KPA), ('g3_step_assumed', G3_STEP),
        ('shed_time_s', SHED_TIME), ('chiller_start_kva', chiller_start_kva())]])
    print(f'H = {H:.3f} s (rotor only), BMEP {BMEP_KPA:.0f} kPa, chiller start {chiller_start_kva():.0f} kVA')
    for e in ev + fx:
        print(f"{e['case'][:24]:24s} {e['event'][:62]:62s} step {e['step_percent']:6.1f}%  "
              f"V {e['voltage_dip_percent'] if e['voltage_dip_percent'] == '' else round(e['voltage_dip_percent'], 1)!s:>5}%  "
              f"f {e['frequency_dip_estimate_percent'] if e['frequency_dip_estimate_percent'] == '' else round(e['frequency_dip_estimate_percent'], 1)!s:>5}%  {e['verdict']}")
    for s in sens:
        print(s)


if __name__ == '__main__':
    main()
