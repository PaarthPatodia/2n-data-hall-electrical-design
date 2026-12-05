"""Data Hall Project arc-flash study (IEEE 1584-2018), path A; path B mirrors it.

Run from the repository root:  python protection/arc_flash.py
Uses the bolted fault currents in study/results/fault_currents.csv and the clearing times of the
device settings in protection/coordination.py. Writes protection/results/arc_flash.csv.

Method, per location and operating mode
  1. Bolted current from the fault study (IEC 60909 I''k). In generator mode the bolted current
     follows the Cat D1250 GC decrement with time (coordination.gen_fault_ka).
  2. Arcing current from IEEE 1584-2018 for three electrode configurations (VCB, VCBB, HCB),
     both the full value and the reduced value (variation correction factor, eq. 2).
  3. Clearing time from the protecting device's latest-clearing band (t_max) at the current it
     actually sees (arcing current, referred through transformers where needed). With a current that
     changes in time, the device trips when the sum of dt / t_max(I(t)) reaches 1, and the energy is
     summed step by step.
  4. Incident energy and arc-flash boundary; the worst of the six (3 configurations x full/reduced)
     is reported. Arc duration is capped at 2 s (IEEE 1584-2018 clause 6.9.1, a worker can move away).
  5. Every case is run with maintenance mode (Eaton ARMS) OFF and ON.

Educational study, not PE reviewed. See design/protection.md.
"""
import csv
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import coordination as co  # noqa: E402
import devices as d        # noqa: E402
from ieee1584 import EQUIPMENT, Arc, _afb_from_e, cal  # noqa: E402

CONFIGS = ('VCB', 'VCBB', 'HCB')
T_CAP = 2.0          # s, IEEE 1584-2018 6.9.1
DT = 0.002           # s, time step for time-varying cases
BUS_87B_S = 0.10     # ASSUMPTION: GA bus differential (87B) relay + Magnum breaker total clearing time
INVERTER_STOP_S = d.UPS['inverter_limit_s']   # 9395XC holds 150 % for 300 ms, then stops (assumed)


class Fixed:
    """A protection function with a fixed total clearing time (87B differential, inverter shutdown)."""

    def __init__(self, t):
        self.t = t

    def band(self, amps, maintenance=False):
        return self.t, self.t


# Each location: (label, bus, equipment, device tag or Fixed, how the device current relates to the
# arcing current at the bus, modes). 'ratio' multiplies arcing current (A at bus kV) into device amps.
R415 = co.V415_TO_480
R480_138 = co.V480_TO_138
LOCATIONS = [
    ('TX-A primary switchgear, load side of 52-UA', 'A_UTILITY_13k8', '15kV switchgear', '52-UA', 1.0,
     ['utility']),
    ('TX-A secondary / 52-TA line side (cleared by 52-UA at 13.8 kV)', 'A_TX_480', 'LV switchgear', '52-UA', R480_138,
     ['utility']),
    ('SWBD-A main bus (MAIN-ATS-A), 52-TA', 'A_MAIN_ATS_480', 'LV switchgear', '52-TA', 1.0, ['utility']),
    ('SWBD-A main bus (MAIN-ATS-A), GF-A', 'A_MAIN_ATS_480', 'LV switchgear', 'GF-A', 1.0, ['gen2', 'gen1']),
    ('Generator bus GA (87B bus differential)', 'GA_480', 'LV switchgear', Fixed(BUS_87B_S), 1.0, ['gen2']),
    ('UPS-A output / IT distribution switchboard, UPS-OUT-A', 'A_IT_DIST_480', 'LV switchgear', 'UPS-OUT-A', 1.0,
     ['utility', 'gen2', 'inverter']),
    ('PDU A1 480 V input section, PDU-P-A1', 'A_PDU1_480', 'LV panelboard', 'PDU-P-A1', 1.0,
     ['utility', 'gen2', 'inverter']),
    ('PDU A1 415 V secondary (line side of PDU-S-A1), cleared by PDU-P-A1', 'A_PDU1_415', 'LV panelboard', 'PDU-P-A1',
     R415, ['utility', 'gen2', 'inverter']),
    ('RPP A1 panelboard bus, PDU-S-A1', 'A_RPP1_415', 'LV panelboard', 'PDU-S-A1', 1.0,
     ['utility', 'gen2', 'inverter']),
    ('Chiller CH-01 ATS line terminals, CH-A', 'A_CH01_480', 'LV switchgear', 'CH-A', 1.0, ['utility', 'gen2']),
]
MODE_TEXT = {'utility': 'utility (500 and 100 MVA)', 'gen2': 'generator, G1 + G2', 'gen1': 'generator, one set',
             'inverter': 'UPS inverter, bypass unavailable'}


def _arc(kv, ibf_ka, eq, config):
    e = EQUIPMENT[eq]
    return Arc(kv, ibf_ka, config, e['gap'], e['wd'], e['h'], e['w'], e['d'])


def _constant(kv, ibf_ka, eq, config, reduced, dev, ratio, maintenance, extra_limit=None):
    """Constant bolted current: one arcing current, one clearing time."""
    a = _arc(kv, ibf_ka, eq, config)
    iarc, _ = a.currents(reduced)
    _, t = dev.band(iarc * 1000 * ratio, maintenance)
    if extra_limit is not None:
        t = min(t, extra_limit)
    t = min(t, T_CAP)
    e, afb = a.energy(t * 1000, reduced)
    return iarc, t, e, afb


def _varying(bus, sets, eq, config, reduced, dev, maintenance):
    """Generator-fed arc: bolted current decays (Cat D1250 GC decrement); integrate trip progress and energy."""
    kv = co.kv_of(bus)
    t, prog, e = 0.0, 0.0, 0.0
    i_first = None
    while t < T_CAP and prog < 1.0:
        ibf = co.gen_fault_ka(bus, t + DT / 2, sets)
        a = _arc(kv, ibf, eq, config)
        iarc, _ = a.currents(reduced)
        i_first = i_first or iarc
        _, tmax = dev.band(iarc * 1000, maintenance)
        prog += DT / tmax if tmax > 0 else 1.0
        e += a.energy(DT * 1000, reduced)[0]
        t += DT
    afb = _afb_from_e(0.6, config, e, EQUIPMENT[eq]['wd'])
    return i_first, min(t, T_CAP), e, afb


def _gen_bolted(bus, sets):
    return co.gen_fault_ka(bus, 0.0, sets)


def evaluate(bus, eq, dev, ratio, mode, maintenance):
    """Worst case over configurations, full/reduced arcing current and (utility) source strength."""
    kv = co.kv_of(bus)
    worst = None
    for config in CONFIGS:
        for reduced in (False, True):
            if mode == 'utility':
                runs = [(c, co.bolted_ka(c, bus)) for c in ('utility_500MVA', 'utility_100MVA')]
                for case, ibf in runs:
                    iarc, t, e, afb = _constant(kv, ibf, eq, config, reduced, dev, ratio, maintenance)
                    cand = (e, afb, iarc, t, ibf, config, reduced, case)
                    worst = cand if worst is None or cand[0] > worst[0] else worst
            elif mode in ('gen2', 'gen1'):
                sets = 2 if mode == 'gen2' else 1
                if isinstance(dev, Fixed):
                    ibf = _gen_bolted(bus, sets)
                    iarc, t, e, afb = _constant(kv, ibf, eq, config, reduced, dev, ratio, maintenance)
                else:
                    iarc, t, e, afb = _varying(bus, sets, eq, config, reduced, dev, maintenance)
                    ibf = _gen_bolted(bus, sets)
                cand = (e, afb, iarc, t, ibf, config, reduced, f'{sets} set(s), Cat decrement')
                worst = cand if worst is None or cand[0] > worst[0] else worst
            else:   # inverter: current-limited, inverter stops after 300 ms if the device has not cleared
                ibf = co.inverter_fault_ka(bus)
                iarc, t, e, afb = _constant(kv, ibf, eq, config, reduced, dev, ratio, maintenance,
                                            extra_limit=INVERTER_STOP_S)
                cand = (e, afb, iarc, t, ibf, config, reduced, '150 % inverter limit')
                worst = cand if worst is None or cand[0] > worst[0] else worst
    return worst


def study():
    rows = []
    for label, bus, eq, tag, ratio, modes in LOCATIONS:
        dev = co.DEV[tag] if isinstance(tag, str) else tag
        dev_name = tag if isinstance(tag, str) else f'87B ({BUS_87B_S:g} s assumed)'
        for mode in modes:
            for maint in (False, True):
                if maint and not getattr(dev, 'arms', None):
                    continue
                e, afb, iarc, t, ibf, config, reduced, basis = evaluate(bus, eq, dev, ratio, mode, maint)
                rows.append(dict(location=label, bus=bus, equipment=eq, mode=MODE_TEXT[mode], device=dev_name,
                                 maintenance_mode='ON' if maint else ('OFF' if getattr(dev, 'arms', None) else 'n/a'),
                                 bolted_ka=round(ibf, 2), arcing_ka=round(iarc, 2), worst_config=config,
                                 arcing_current='reduced' if reduced else 'full', source_case=basis,
                                 clearing_s=round(t, 3), capped_at_2s='YES' if t >= T_CAP - 1e-9 else '',
                                 working_distance_mm=EQUIPMENT[eq]['wd'],
                                 incident_energy_cal_cm2=round(cal(e), 2), afb_mm=round(afb),
                                 over_40_cal='YES' if cal(e) > 40 else ''))
    return rows


def main():
    rows = study()
    co.save('arc_flash.csv', rows)
    for r in rows:
        print(f"{r['incident_energy_cal_cm2']:7.2f} cal/cm2  AFB {r['afb_mm']:5d} mm  t {r['clearing_s']:5.3f} s  "
              f"maint {r['maintenance_mode']:3s}  {r['mode']:32s} {r['location']}")


if __name__ == '__main__':
    main()
