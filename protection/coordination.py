"""Data Hall Project protective-device coordination study (Eaton devices, path A; path B mirrors it).

Run from the repository root:  python protection/coordination.py
Needs study/results/fault_currents.csv (from study/network_study.py, committed) and matplotlib.
Writes protection/results/{settings,selectivity,inverter_fault,fault_duty}.csv and the TCC figures
docs/figures/tcc_*.png.

Operating modes checked
  utility   both 13.8 kV services, UPS in static bypass (bounding mode for downstream faults),
            500 MVA utility for maximum through-fault current, 100 MVA for minimum.
  generator G1 + G2 on the closed tie (two sets), first-cycle current and the 300 % sustained current,
            and one set after a running-set trip (sustained current only).
  inverter  UPS on battery or with bypass unavailable: the Eaton 9395XC inverter is current-limited.

Educational study, not PE reviewed. See design/protection.md for the write-up.
"""
import csv
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import devices as d  # noqa: E402

OUT = HERE / 'results'
FIG = ROOT / 'docs' / 'figures'
S_BASE, C = 10.0, 1.10           # per-unit base (MVA) and IEC voltage factor used by the fault study
V480_TO_138 = 0.48 / 13.8
V415_TO_480 = 0.415 / 0.48

# ---------------------------------------------------------------- device settings (path A)
DEV = {
    '52-UA': d.Relay51('52-UA', 'Eaton EDR-5000 on 15 kV vacuum breaker (TX-A primary)', ct_primary=200,
                       pickup_a=150, td=2.5, inst_a=3000, source='P8, P9'),
    '52-TA': d.PXR('52-TA', 'magnum', 'Magnum PXR MPS-840, PXR 25 (TX-A secondary main)', In=4000, Ir=3200, tr=4,
                   isd=2.5, tsd=0.40, ii=None, arms=2.5, interrupting_ka=85, short_time_ka=85, source='P1, P2'),
    'UPS-IN-A': d.PXR('UPS-IN-A', 'magnum', 'Magnum PXR MPS-825, PXR 25 (UPS-A rectifier input)', In=2500, Ir=2500,
                      tr=4, isd=1.5, tsd=0.25, ii=None, arms=2.5, interrupting_ka=85, short_time_ka=85, source='P1, P2'),
    'BYP-A': d.PXR('BYP-A', 'magnum', 'Magnum PXR MPS-820, PXR 25 (UPS-A bypass input)', In=2000, Ir=2000, tr=4,
                   isd=3.0, tsd=0.25, ii=None, arms=2.5, interrupting_ka=85, short_time_ka=85, source='P1, P2'),
    'UPS-OUT-A': d.PXR('UPS-OUT-A', 'magnum', 'Magnum PXR MPS-820, PXR 25 (UPS-A output)', In=2000, Ir=2000, tr=4,
                       isd=3.0, tsd=0.20, ii=None, arms=2.5, interrupting_ka=85, short_time_ka=85, source='P1, P2'),
    'CH-A': d.PXR('CH-A', 'pd', 'Power Defense PDG3 600 A frame, PXR 25, 65 kA (chiller ATS feeder, 450 AT per Carrier MOCP)', In=600, Ir=450,
                  tr=4, isd=4.0, tsd=0.20, ii=12.0, override=7200, arms=2.5, interrupting_ka=65, source='P3, P4'),
    'MU-IN-A': d.PXR('MU-IN-A', 'pd', 'Power Defense PDG3 250 A frame, PXR 25, 65 kA (MU-A input)', In=250, Ir=250,
                     tr=4, isd=4.0, tsd=0.20, ii=17.6, override=4400, arms=2.5, interrupting_ka=65, source='P3'),
    'PDU-P-A1': d.PXR('PDU-P-A1', 'pd', 'Power Defense PDG3 600 A frame, PXR 25, 65 kA (PDU A1 primary)', In=600,
                      Ir=500, tr=4, isd=10.0, tsd=0.10, ii=12.0, override=7200, arms=2.5, interrupting_ka=65, source='P3, P4'),
    'PDU-S-A1': d.PXR('PDU-S-A1', 'pd', 'Power Defense PDG4 800 A frame, PXR 25, 35 kA (PDU A1 secondary main)', In=800,
                      Ir=600, tr=4, isd=3.0, tsd=0.10, ii=8.5, override=6800, arms=2.5, kv=0.415, interrupting_ka=35,
                      source='P3, P6'),
    'R01-A': d.ThermalMagnetic('R01-A', 'Power Defense PDG2 3-pole 50 A fixed thermal-magnetic, 35 kA (rack branch)', 50,
                               d.PD2_50A_MIN, d.PD2_50A_MAX, mag_min=567, mag_max=1265, inst_clear=(0.010, 0.025),
                               interrupting_ka=35, source='P5'),
    'QG1': d.PXR('QG1', 'magnum', 'Magnum PXR MPS-825, PXR 25 (G1 generator breaker)', In=2500, Ir=2000, tr=12,
                 isd=2.2, tsd=0.50, ii=None, arms=2.5, interrupting_ka=85, short_time_ka=85, source='P1, P2'),
    'QT': d.PXR('QT', 'magnum', 'Magnum PXR MPS-840, PXR 25 (GA-GB bus tie)', In=4000, Ir=2000, tr=12, isd=2.2, tsd=0.50,
                ii=None, arms=2.5, interrupting_ka=85, short_time_ka=85, source='P1, P2'),
    'GF-A': d.PXR('GF-A', 'magnum', 'Magnum PXR MPS-840, PXR 25 (GA outgoing feeder to MAIN-ATS-A)', In=4000, Ir=3600,
                  tr=4, isd=2.0, tsd=0.33, ii=None, arms=2.5, interrupting_ka=85, short_time_ka=85, source='P1, P2'),
}
# Bus each device feeds (load side) and the bus on its line side (for interrupting duty).
LOAD_BUS = {'52-TA': 'A_MAIN_ATS_480', 'UPS-IN-A': 'A_UPS_IN_480', 'BYP-A': 'A_UPS_OUT_480', 'UPS-OUT-A': 'A_IT_DIST_480',
            'CH-A': 'A_CH01_480', 'MU-IN-A': 'A_MU_IN_480', 'PDU-P-A1': 'A_PDU1_480', 'PDU-S-A1': 'A_RPP1_415',
            'R01-A': 'A_R01_415', 'GF-A': 'A_MAIN_ATS_480', 'QG1': 'GA_480', 'QT': 'GA_480'}
LINE_BUS = {'52-TA': 'A_TX_480', 'UPS-IN-A': 'A_MAIN_ATS_480', 'BYP-A': 'A_MAIN_ATS_480', 'UPS-OUT-A': 'A_UPS_OUT_480',
            'CH-A': 'A_MAIN_ATS_480', 'MU-IN-A': 'A_MAIN_ATS_480', 'PDU-P-A1': 'A_IT_DIST_480', 'PDU-S-A1': 'A_PDU1_415',
            'R01-A': 'A_RPP1_415', 'GF-A': 'GA_480', 'QG1': 'GA_480', 'QT': 'GA_480'}

# Pairs that must be selective: (upstream, downstream, fault bus, mode list, note)
PAIRS = [
    ('52-UA', '52-TA', 'A_MAIN_ATS_480', ['utility'], 'MV relay over 480 V main (through-fault reflected to 13.8 kV)'),
    ('52-TA', 'UPS-IN-A', 'A_UPS_IN_480', ['utility'], ''),
    ('52-TA', 'BYP-A', 'A_UPS_OUT_480', ['utility'], ''),
    ('52-TA', 'CH-A', 'A_CH01_480', ['utility'], ''),
    ('52-TA', 'MU-IN-A', 'A_MU_IN_480', ['utility'], ''),
    ('UPS-OUT-A', 'PDU-P-A1', 'A_PDU1_480', ['utility', 'generator'], 'UPS in static bypass'),
    ('BYP-A', 'PDU-P-A1', 'A_PDU1_480', ['utility', 'generator'], 'UPS in static bypass'),
    ('PDU-P-A1', 'R01-A', 'A_RPP1_415', ['utility', 'generator'], 'through the PDU transformer; fault at the RPP bus'),
    ('PDU-S-A1', 'R01-A', 'A_RPP1_415', ['utility', 'generator'], 'Eaton tested selectivity table'),
    ('QG1', 'GF-A', 'A_MAIN_ATS_480', ['generator'], 'generator breaker carries its own set only'),
    ('QT', 'GF-A', 'A_MAIN_ATS_480', ['generator'], 'tie carries the GB set only'),
    ('GF-A', 'UPS-IN-A', 'A_UPS_IN_480', ['generator'], ''),
    ('GF-A', 'BYP-A', 'A_UPS_OUT_480', ['generator'], ''),
    ('GF-A', 'CH-A', 'A_CH01_480', ['generator'], ''),
    ('GF-A', 'MU-IN-A', 'A_MU_IN_480', ['generator'], ''),
    ('QG1', 'UPS-IN-A', 'A_UPS_IN_480', ['generator'], 'generator breaker must not trip for a switchboard feeder fault'),
    ('QG1', 'BYP-A', 'A_UPS_OUT_480', ['generator'], ''),
    ('QG1', 'CH-A', 'A_CH01_480', ['generator'], ''),
]
# Series devices that interrupt the same load: tripping either one loses the same equipment,
# so selectivity between them is not required (stated, not checked).
SAME_SCOPE = [('BYP-A', 'UPS-OUT-A', 'both only feed the UPS-A output bus'),
              ('PDU-P-A1', 'PDU-S-A1', 'primary and secondary of the same PDU transformer')]
# [P6] IA01200002E Table 1: PDG4 PXR 320-800 A line breaker over PDG2 thermal-magnetic load breaker,
# 100 A row (the next larger row covering 50 A): coordination ensured up to 12.0 kA at 480 V or less.
TESTED_LIMIT_KA = {('PDU-S-A1', 'R01-A'): 12.0}


# ---------------------------------------------------------------- fault currents
def _read_faults():
    with (ROOT / 'study' / 'results' / 'fault_currents.csv').open() as f:
        return {(r['case'], r['bus']): r for r in csv.DictReader(f)}


FAULTS = _read_faults()


def ibase_ka(kv):
    return S_BASE / (math.sqrt(3) * kv)


def kv_of(bus):
    return 13.8 if bus.endswith('13k8') else (0.415 if bus.endswith('415') else 0.48)


def z_pu(case, bus):
    """Complex Thevenin impedance (pu, 10 MVA base, IEC c = 1.1 prefault) seen from a bus."""
    r = FAULTS[(case, bus)]
    mag = C * ibase_ka(kv_of(bus)) / float(r['iec_ikss_ka'])
    ang = math.atan(float(r['x_over_r']))
    return complex(mag * math.cos(ang), mag * math.sin(ang))


def bolted_ka(case, bus):
    return float(FAULTS[(case, bus)]['iec_ikss_ka'])


def gen_fault_ka(bus, t, sets=2):
    """Generator-mode bolted current at a bus t seconds after fault inception, with Cat D1250 GC decrement.

    The source is an impedance (generator X/R) that draws the Cat decrement current I(t) for a bolted
    fault at GA, added to the fixed network impedance from GA to the bus taken from the fault study.
    """
    zga = z_pu('generators_2_sets', 'GA_480')
    znet = z_pu('generators_2_sets', bus) - zga
    # Source impedance sized so a bolted fault at GA draws exactly the Cat decrement current at time t.
    zsrc = zga / abs(zga) * C * ibase_ka(0.48) / (d.generator_current(t, sets) / 1000)
    return C * ibase_ka(kv_of(bus)) / abs(zsrc + znet)


def inverter_fault_ka(bus):
    """Inverter-fed bolted current at a bus downstream of the UPS-A output (UPS on battery, bypass unavailable).

    The Eaton 9395XC is treated as a current-limited source: 150 % of rated output current (the
    published >150 % overload point, held 300 ms). The current reaching the bus is also limited by
    the network impedance from the UPS output terminals (taken from the 500 MVA fault study).
    """
    lim_pu = d.UPS['inverter_limit_pu'] * d.UPS['rated_a'] / 1000 / ibase_ka(0.48)
    znet = z_pu('utility_500MVA', bus) - z_pu('utility_500MVA', 'A_UPS_OUT_480')
    i_pu = min(lim_pu, 1.0 / abs(znet)) if abs(znet) > 0 else lim_pu
    return i_pu * ibase_ka(kv_of(bus))


def through_current(up, bus, case_amps, sets=2):
    """Current seen by the upstream device (A, at its own voltage) for a fault at `bus` of `case_amps`."""
    amps = case_amps
    if bus.endswith('415') and DEV[up].kv != 0.415:
        amps *= V415_TO_480 if up != '52-UA' else V415_TO_480 * V480_TO_138
    elif up == '52-UA':
        amps *= V480_TO_138
    if up in ('QG1', 'QT') and sets == 2:
        amps /= 2
    return amps


def down_amps(dn, bus, case_amps):
    return case_amps if not (bus.endswith('415') and DEV[dn].kv == 0.48) else case_amps * V415_TO_480


# ---------------------------------------------------------------- selectivity
def check_pair(up, dn, bus, i_max_bus, sets=2):
    """Sweep fault current at `bus` up to i_max_bus (A). Return (selective_up_to_A, worst_margin_s, i_at_worst)."""
    lo_bus = 100.0
    first_overlap = None
    worst = (math.inf, None)
    for i_bus in np.geomspace(lo_bus, i_max_bus, 400):
        dmin, dmax = DEV[dn].band(down_amps(dn, bus, i_bus))
        if math.isinf(dmax):
            continue                     # downstream does not clear: nothing to coordinate at this current
        umin, _ = DEV[up].band(through_current(up, bus, i_bus, sets))
        margin = umin - dmax
        if margin < worst[0]:
            worst = (margin, i_bus)
        if margin <= 0 and first_overlap is None:
            first_overlap = i_bus
    return first_overlap, worst[0], worst[1]


def selectivity():
    rows = []
    for up, dn, bus, modes, note in PAIRS:
        cases = []
        if 'utility' in modes:
            cases.append(('utility, 500 MVA', bolted_ka('utility_500MVA', bus) * 1000, 2))
        if 'generator' in modes:
            cases.append(('generator, 2 sets, first cycle', bolted_ka('generators_2_sets', bus) * 1000, 2))
            cases.append(('generator, 2 sets, sustained 300 %', gen_fault_ka(bus, 10.0, 2) * 1000, 2))
            cases.append(('generator, 1 set, sustained 300 %', gen_fault_ka(bus, 10.0, 1) * 1000, 1))
        for label, imax, sets in cases:
            overlap, margin, i_w = check_pair(up, dn, bus, imax, sets)
            tested = TESTED_LIMIT_KA.get((up, dn))
            if tested:
                ok = tested * 1000 >= imax
                method = f'Eaton tested table, selective to {tested:g} kA'
                limit = tested * 1000
            else:
                ok = overlap is None
                method = 'TCC band comparison'
                limit = imax if ok else overlap
            rows.append(dict(upstream=up, downstream=dn, fault_bus=bus, case=label, max_fault_ka=round(imax / 1000, 2),
                             selective_to_ka=round(min(limit, imax) / 1000, 2), method=method,
                             min_margin_s=round(margin, 3) if not math.isinf(margin) else '',
                             result='SELECTIVE' if ok else 'GAP', note=note))
    for a, b, why in SAME_SCOPE:
        rows.append(dict(upstream=a, downstream=b, fault_bus='', case='all', max_fault_ka='', selective_to_ka='',
                         method='not required', min_margin_s='', result='SAME SCOPE', note=why))
    return rows


# ---------------------------------------------------------------- equipment protection checks
def protection_checks():
    """Transformer damage and inrush, generator pickup and NEC 450.3 limits."""
    rows = []

    def add(check, value, limit, ok, basis):
        rows.append(dict(check=check, value=value, limit=limit, result='PASS' if ok else 'FLAG', basis=basis))

    relay = DEV['52-UA']
    fla_hv = 2500 / (math.sqrt(3) * 13.8)
    worst = min(t - relay.band(pu * fla_hv)[1] for pu, t in d.TX_DAMAGE_PU)
    add('52-UA clears below TX-A through-fault damage curve', f'min margin {worst:.1f} s', '> 0 s', worst > 0,
        'IEEE C57.109 Category III infrequent-fault curve')
    t_inrush = relay.band(12 * fla_hv)[0]
    add('52-UA rides through TX-A inrush (12 x FLA, 0.1 s)', f'{t_inrush:.2f} s', '> 0.10 s', t_inrush > 0.1, 'IEEE 242 inrush point')
    lv_through = bolted_ka('utility_500MVA', 'A_TX_480') * 1000 * V480_TO_138
    add('52-UA 50P above maximum 480 V through-fault (x1.6 asymmetry)', f'{relay.inst:,.0f} A', f'>= {1.6 * lv_through:,.0f} A',
        relay.inst >= 1.6 * lv_through, 'secondary faults left to 52-TA')
    mv_min = bolted_ka('utility_100MVA', 'A_UTILITY_13k8') * 1000
    add('52-UA 50P below minimum 13.8 kV fault (100 MVA)', f'{relay.inst:,.0f} A', f'< {mv_min:,.0f} A', relay.inst < mv_min,
        'primary-side faults cleared instantaneously')
    fla_lv = 2500 / (math.sqrt(3) * 0.48)
    add('52-TA long-delay pickup within NEC 450.3(A) secondary limit', f"{DEV['52-TA'].Ir:,} A", f'<= 125 % FLA = {1.25 * fla_lv:,.0f} A',
        DEV['52-TA'].Ir <= 1.25 * fla_lv, '527 CMR 12.00 / NEC 2026 450.3(A)')
    pdu_p, pdu_s = 300 / (math.sqrt(3) * 0.48), 300 / (math.sqrt(3) * 0.415)
    add('PDU primary within NEC 450.3(B) (250 % with secondary protection)', f"{DEV['PDU-P-A1'].Ir} A", f'<= {2.5 * pdu_p:,.0f} A',
        DEV['PDU-P-A1'].Ir <= 2.5 * pdu_p, 'NEC 2026 Table 450.3(B)')
    add('PDU secondary within NEC 450.3(B) (125 %, next standard size)', f"{DEV['PDU-S-A1'].Ir} A", f'125 % = {1.25 * pdu_s:,.0f} A -> 600 A',
        DEV['PDU-S-A1'].Ir <= 600, 'NEC 2026 Table 450.3(B) note 1')
    t_pdu = DEV['PDU-P-A1'].band(12 * pdu_p)[0]
    add('PDU-P-A1 rides through PDU inrush (12 x FLA, 0.1 s)', f'{t_pdu:.2f} s', '> 0.10 s', t_pdu > 0.1, 'IEEE 242 inrush point')
    ch = DEV['CH-A']
    add('CH-A long delay within Carrier 30RB210 MOCP and above MCA (NEC 440.22)', f'{ch.Ir} A',
        f"{d.CHILLER['mca_a']} A <= Ir <= {d.CHILLER['mocp_a']} A", d.CHILLER['mca_a'] <= ch.Ir <= d.CHILLER['mocp_a'],
        'Carrier 30RB-27PD p.48 (MOCP = maximum overcurrent protection, breaker or fuse)')
    t_icf = ch.band(d.CHILLER['icf_a'])[0]
    add('CH-A rides through compressor start (ICF for 10 s, assumed)', f'{t_icf:.0f} s', '> 10 s', t_icf > 10,
        'Carrier ICF 630.9 A; start duration is an assumption')
    pk = min(ch.isd * ch.Ir * (1 - 0.05), ch.override * 0.85)
    add('CH-A short delay and override above 2 x ICF (asymmetric start peak)', f'{pk:,.0f} A', f">= {2 * d.CHILLER['icf_a']:,.0f} A",
        pk >= 2 * d.CHILLER['icf_a'], 'lowest pickup including tolerance')
    sus1 = d.GEN['sustained_pu'] * d.GEN['rated_a']
    qg = DEV['QG1']
    add('QG1 short delay picks up on one set sustained current', f'{sus1:,.0f} A', f">= {qg.isd * qg.Ir * 1.05:,.0f} A",
        sus1 >= qg.isd * qg.Ir * 1.05, 'Cat D1250 GC: 300 % sustained (PM excitation)')
    gf = DEV['GF-A']
    add('GF-A short delay picks up on one set sustained current', f'{sus1:,.0f} A', f">= {gf.isd * gf.Ir * 1.05:,.0f} A",
        sus1 >= gf.isd * gf.Ir * 1.05, 'GF-A short delay 2.0 x Ir = 7,200 A, +5 % tolerance')
    return rows


# ---------------------------------------------------------------- inverter-limited faults
def inverter_check():
    """Does each downstream device clear inside the inverter's 300 ms window, and does UPS-OUT-A stay closed?"""
    rows = []
    window = d.UPS['inverter_limit_s']
    for dev, bus in [('PDU-P-A1', 'A_PDU1_480'), ('PDU-S-A1', 'A_RPP1_415'), ('R01-A', 'A_R01_415')]:
        i_bus = inverter_fault_ka(bus) * 1000
        amps = down_amps(dev, bus, i_bus)
        tmin, tmax = DEV[dev].band(amps)
        umin, _ = DEV['UPS-OUT-A'].band(through_current('UPS-OUT-A', bus, i_bus))
        clears = tmax <= window
        rows.append(dict(device=dev, fault_bus=bus, inverter_fault_a=round(i_bus), device_current_a=round(amps),
                         device_clear_max_s=round(tmax, 3) if not math.isinf(tmax) else 'no trip',
                         clears_within_300ms='YES' if clears else 'NO',
                         ups_output_breaker_min_s=round(umin, 2) if not math.isinf(umin) else 'no trip',
                         selective_with_ups_output='YES' if umin > tmax else 'NO'))
    return rows


# ---------------------------------------------------------------- interrupting duty
def fault_duty():
    rows = []
    for tag, bus in LINE_BUS.items():
        dev = DEV[tag]
        duty = max(float(FAULTS[(c, bus)]['screen_ka']) for c in ('utility_500MVA', 'generators_2_sets')
                   if (c, bus) in FAULTS)
        rows.append(dict(device=tag, line_bus=bus, max_duty_ka=round(duty, 2), interrupting_ka=dev.interrupting_ka,
                         check='PASS' if duty <= dev.interrupting_ka else 'FAIL'))
    return rows


# ---------------------------------------------------------------- TCC plots
SERIES = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#6a4ce2']   # categorical order (dataviz reference)
INK, INK2, GRID = '#191919', '#666666', '#e6e6e6'


def _band_curve(dev, currents, scale=1.0, maintenance=False):
    lo, hi = [], []
    for i in currents:
        a, b = dev.band(i * scale, maintenance)
        lo.append(a if a < 1000 else np.nan)
        hi.append(b if b < 1000 else np.nan)
    return np.array(lo), np.array(hi)


def tcc(fname, title, base_kv, entries, markers, extra=None):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8.2, 6.4))
    cur = np.geomspace(20, 200000, 900)
    for k, (tag, scale, label) in enumerate(entries):
        lo, hi = _band_curve(DEV[tag], cur, scale)
        col = SERIES[k]
        ax.fill_betweenx([0], 0, 0)
        ax.plot(cur, hi, color=col, lw=2, label=label)
        ax.plot(cur, lo, color=col, lw=1, ls='--')
        ax.fill_between(cur, lo, hi, color=col, alpha=.12, lw=0)
    if extra:
        extra(ax)
    for amps, text in markers:
        ax.axvline(amps, color=INK2, lw=.8, ls=':')
        ax.text(amps * 1.04, 0.0125, text, rotation=90, fontsize=7.5, color=INK2, va='bottom')
    ax.set_xscale('log'); ax.set_yscale('log')
    ax.set_xlim(100, 100000); ax.set_ylim(0.01, 1000)
    ax.set_xlabel(f'Current in amperes at {base_kv:g} kV', color=INK)
    ax.set_ylabel('Time in seconds', color=INK)
    ax.grid(which='both', color=GRID, lw=.6)
    ax.spines[['top', 'right']].set_visible(False)
    ax.set_title(title, loc='left', fontsize=11, color=INK)
    ax.legend(loc='upper right', frameon=False, fontsize=8)
    ax.text(0.01, -0.13, 'Solid line: latest clearing (max). Dashed: earliest trip (min). Educational study, not PE reviewed.',
            transform=ax.transAxes, fontsize=7.5, color=INK2)
    fig.tight_layout()
    fig.savefig(FIG / fname, dpi=150)
    plt.close(fig)


def plots():
    def tx_damage(ax):
        fla = 2500 / (math.sqrt(3) * 0.48)
        pts = d.TX_DAMAGE_PU
        ax.plot([p * fla for p, _ in pts], [t for _, t in pts], color=INK, lw=1.4, label='TX-A damage, C57.109 Cat III')
        ax.legend(loc='upper right', frameon=False, fontsize=8)

    relay_scale = 1 / V480_TO_138   # plot the 13.8 kV relay at 480 V: device sees I x 0.48/13.8
    tcc('tcc_utility_path.png', 'Utility mode, path A: 13.8 kV relay to rack branch (480 V base)', 0.48,
        [('52-UA', 1 / relay_scale, '52-UA EDR-5000 (13.8 kV, referred)'), ('52-TA', 1, '52-TA main, 3,200 A'),
         ('UPS-OUT-A', 1, 'UPS-OUT-A, 2,000 A'), ('PDU-P-A1', 1, 'PDU-P-A1 primary, 500 A'),
         ('PDU-S-A1', 1 / V415_TO_480, 'PDU-S-A1 secondary, 600 A (referred)'), ('R01-A', 1 / V415_TO_480, 'R01-A rack 50 A (referred)')],
        [(bolted_ka('utility_500MVA', 'A_MAIN_ATS_480') * 1000, 'SWBD-A 50.2 kA'),
         (bolted_ka('utility_500MVA', 'A_PDU1_480') * 1000, 'PDU primary 34.1 kA'),
         (bolted_ka('utility_500MVA', 'A_RPP1_415') * 1000 * V415_TO_480, 'RPP (480 V eq.)')], tx_damage)

    def gen_curve(ax):
        t = np.geomspace(0.01, 20, 200)
        ax.plot([d.generator_current(x, 1) for x in t], t, color=INK, lw=1.4, label='One D1250 GC, decrement (Cat data)')
        ax.legend(loc='upper right', frameon=False, fontsize=8)
    tcc('tcc_generator_path.png', 'Generator mode, path A: generator breaker to switchboard feeders (480 V)', 0.48,
        [('QG1', 1, 'QG1 generator, 2,000 A'), ('GF-A', 1, 'GF-A feeder, 3,600 A'), ('UPS-IN-A', 1, 'UPS-IN-A rectifier, 2,500 A'),
         ('BYP-A', 1, 'BYP-A bypass, 2,000 A'), ('CH-A', 1, 'CH-A chiller, 450 A')],
        [(d.GEN['sustained_pu'] * d.GEN['rated_a'], 'one set sustained 5.6 kA'),
         (2 * d.GEN['sustained_pu'] * d.GEN['rated_a'], 'two sets sustained 11.3 kA')], gen_curve)

    def inverter(ax):
        ilim = d.UPS['inverter_limit_pu'] * d.UPS['rated_a'] / V415_TO_480
        ax.plot([ilim, ilim], [0.01, d.UPS['inverter_limit_s']], color=INK, lw=1.4)
        ax.plot([100, ilim], [d.UPS['inverter_limit_s']] * 2, color=INK, lw=1.4, label='9395XC inverter limit (150 %, 300 ms)')
        ax.legend(loc='upper right', frameon=False, fontsize=8)
    tcc('tcc_rpp_inverter.png', 'PDU secondary and rack branch at 415 V, with the inverter-limited fault', 0.415,
        [('PDU-S-A1', 1, 'PDU-S-A1 secondary main, 600 A'), ('R01-A', 1, 'R01-A rack branch, 50 A'),
         ('PDU-P-A1', V415_TO_480, 'PDU-P-A1 primary (referred to 415 V)')],
        [(bolted_ka('utility_500MVA', 'A_RPP1_415') * 1000, 'RPP bolted 8.6 kA'),
         (bolted_ka('utility_500MVA', 'A_R01_415') * 1000, 'rack end 4.0 kA'),
         (inverter_fault_ka('A_RPP1_415') * 1000, 'RPP on inverter')], inverter)


def save(name, rows):
    OUT.mkdir(exist_ok=True)
    with (OUT / name).open('w', newline='') as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)


def main():
    save('settings.csv', [dict(v.settings(), source=v.source) for v in DEV.values()])
    sel = selectivity()
    save('selectivity.csv', sel)
    inv = inverter_check()
    save('inverter_fault.csv', inv)
    duty = fault_duty()
    save('fault_duty.csv', duty)
    chk = protection_checks()
    save('protection_checks.csv', chk)
    for r in chk:
        print(r['result'], r['check'], r['value'], r['limit'])
    FIG.mkdir(parents=True, exist_ok=True)
    plots()
    for r in sel:
        print(f"{r['result']:10s} {r['upstream']:>9s} over {r['downstream']:9s} {r['case']:36s} max {r['max_fault_ka']} kA, selective to {r['selective_to_ka']} kA")
    for r in inv:
        print(r)
    print([r for r in duty if r['check'] == 'FAIL'] or 'All interrupting duties pass')


if __name__ == '__main__':
    main()
