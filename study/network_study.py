"""Data Hall Project steady-state load flow and three-phase fault study (pandapower).

Run from any directory:  python study/network_study.py
Writes CSV results to study/results/. Requires pandapower (see requirements.txt).

Scope and honesty notes
- Balanced positive-sequence model. Impedances, cable lengths, transformer data
  and breaker ratings are STUDY ASSUMPTIONS listed
  below, not manufacturer or utility data.
- UPS units are modeled as the v0.2 build did: for load flow, each UPS splits the
  network in two (input load = output / efficiency + charger input; output is an
  ideal regulated source). For fault studies the UPS is in static/maintenance
  bypass (ideal closed switch), which is the bounding mode for downstream fault
  current from the utility or generators. Inverter-fed fault current is NOT
  modeled (manufacturer current/time envelope required).
- Generators are an ideal slack at the generator bus for load flow and an IEC
  60909 synchronous source for faults, using Caterpillar's published D1250 GC
  alternator data (X''d = 0.0726 pu). Utility and generators are
  never paralleled (open-transition ATS), so the two fault modes are separate.
- Motor contribution is added outside pandapower as a conservative 4 x FLA
  allowance at the 480 V load buses (ANSI-style first-cycle screen).
"""
import csv, math, sys, warnings
from pathlib import Path
warnings.filterwarnings('ignore', category=FutureWarning, module='pandapower')
import pandapower as pp
import pandapower.shortcircuit as sc

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'design'))
import basis as b  # noqa: E402

out = Path(__file__).resolve().parent / 'results'
out.mkdir(exist_ok=True)

# ---------------------------------------------------------------- assumptions
SOURCE_MVA = [100.0, 250.0, 500.0]   # utility available fault level, studied range
SOURCE_XR = 10.0
TX = dict(sn_mva=2.5, vn_hv_kv=13.8, vn_lv_kv=0.48, vk_percent=5.75, vkr_percent=0.95,
          pfe_kw=3.0, i0_percent=0.3)          # 2.5 MVA, 5.75 % Z, X/R ~ 6
PDU = dict(sn_mva=0.3, vn_hv_kv=0.48, vn_lv_kv=0.415, vk_percent=4.0, vkr_percent=1.0,
           pfe_kw=0.8, i0_percent=0.4)
# Cat D1250 GC, alternator frame E3875L4, 480 V (Cat generator data sheet, 2026-03-30): 1,563 kVA,
# X''d = 0.0726 pu, X2 = 0.118 pu, Ta = 0.026 s, 25,990 A instantaneous 3-phase fault current, 300 % sustained.
# Armature resistance from Ta = X2 / (omega Ra) gives X''d / Ra = 6.0.
GEN_XR = 0.0726 / (0.118 / (2 * math.pi * 60 * 0.026))
GEN = dict(sn_mva=1.563, p_mw=1.25, xdss_pu=0.0726, xr=GEN_XR, cos_phi=0.8)
# Conductor data per set (NEC Ch.9 Table 9 style values, Cu in PVC, ohm/km) and 75 C ampacity per set (kA)
COND = {
    '500': (0.0886, 0.128, 0.380), '300': (0.144, 0.135, 0.285), '250': (0.171, 0.135, 0.255),
    '4/0': (0.203, 0.135, 0.230), '#6': (1.61, 0.167, 0.060), '#10': (3.94, 0.164, 0.035),
}
# Busway modeled as ten parallel 500 kcmil sets (equivalent impedance), rating per schedule.
BUSWAY_4000 = (0.0886 / 10, 0.128 / 10, 4.0)
FEEDERS = {  # name: (conductor, sets, length m)  -- from Electrical_Schedules.xlsx, lengths assumed
    'TX_SEC': ('busway', 1, 15), 'GF': ('busway', 1, 40), 'UPS_IN': ('500', 8, 25),
    'UPS_OUT': ('500', 6, 25), 'PDU_PRI': ('250', 2, 20), 'PDU_SEC': ('500', 2, 10),
    'RACK': ('#6', 1, 30), 'CHILLER': ('4/0', 2, 60), 'MU_IN': ('300', 1, 20),
    'MU_OUT': ('250', 1, 30), 'SUPPORT': ('#6', 1, 25), 'NONESS': ('#6', 1, 25),
}
PF = dict(it=0.95, ups_in=0.99, chiller=0.90, pump=0.85, protected=0.90, support=0.90)
RATING_KA = {'MV': 25.0, '480': 65.0, '415': 25.0}   # candidate interrupting ratings for screening
GEN_KW, GEN_KVA = 1250.0, 1562.5
MOTOR_LRC = 4.0   # first-cycle motor contribution allowance, x running FLA


def q(p, pf):
    return p * math.tan(math.acos(pf))


def line(net, f, t, key, name):
    cond, sets, m = FEEDERS[key]
    r, x, amp = BUSWAY_4000 if cond == 'busway' else COND[cond]
    return pp.create_line_from_parameters(net, f, t, length_km=m / 1000, r_ohm_per_km=r,
        x_ohm_per_km=x, c_nf_per_km=0, max_i_ka=amp, parallel=sets, name=name)


def bus(net, name, kv):
    return pp.create_bus(net, kv, name=name)


def load(net, at, kw, pf, name):
    return pp.create_load(net, at, kw / 1000, q(kw / 1000, pf), name=name)


# ---------------------------------------------------------------- load flow
CHILLER_KW = b.chiller + b.primary   # one chiller package plus its primary pump
SCENARIOS = {
    # name: sources per path, IT share, MU share, chillers per path, recharge, nonessential path
    'utility_normal': dict(src={'A': 'U', 'B': 'U'}, it={'A': .5, 'B': .5}, ch={'A': 1, 'B': 1}, charge=0, noness='A'),
    'utility_A_out_recovery': dict(src={'A': None, 'B': 'U'}, it={'A': 0, 'B': 1}, ch={'A': 0, 'B': 3}, charge=75, noness='B'),
    'generator_normal_recovery': dict(src={'A': 'G', 'B': 'G'}, it={'A': .5, 'B': .5}, ch={'A': 2, 'B': 1}, charge=75, noness=None, sets=2),
    'generator_GA_locked_out_recovery': dict(src={'A': None, 'B': 'G'}, it={'A': 0, 'B': 1}, ch={'A': 0, 'B': 3}, charge=75, noness=None, sets=2),
    'generator_one_set_after_trip_shed': dict(src={'A': 'G', 'B': 'G'}, it={'A': .5, 'B': .5}, ch={'A': 0, 'B': 0}, charge=0, noness=None, sets=1),
}


def downstream(path, it_share, mu_share):
    """UPS-output side networks. Returns (it_net, mu_net, it_output_kw, mu_output_kw)."""
    it = pp.create_empty_network(sn_mva=2, f_hz=60)
    o = bus(it, f'{path}_UPS_OUT_480', .48)
    pp.create_ext_grid(it, o, name='UPS_OUTPUT_REGULATED_LF_ONLY')
    dist = bus(it, f'{path}_IT_DIST_480', .48)
    line(it, o, dist, 'UPS_OUT', f'{path}_UPS_OUTPUT_FEEDER')
    for g in range(1, 5):
        p480 = bus(it, f'{path}_PDU{g}_480', .48)
        p415 = bus(it, f'{path}_PDU{g}_415', .415)
        line(it, dist, p480, 'PDU_PRI', f'{path}_PDU{g}_PRIMARY')
        pp.create_transformer_from_parameters(it, p480, p415, name=f'{path}_PDU{g}_TX', **PDU)
        rpp = bus(it, f'{path}_RPP{g}_415', .415)
        line(it, p415, rpp, 'PDU_SEC', f'{path}_PDU{g}_SECONDARY')
        for r in range(1, 11):
            n = (g - 1) * 10 + r
            rb = bus(it, f'{path}_R{n:02d}_415', .415)
            line(it, rpp, rb, 'RACK', f'{path}_R{n:02d}_BRANCH')
            if it_share:
                load(it, rb, b.rack_kw * it_share, PF['it'], f'{path}_R{n:02d}_IT')
    mu = pp.create_empty_network(sn_mva=1, f_hz=60)
    mo = bus(mu, f'{path}_MU_OUT_480', .48)
    pp.create_ext_grid(mu, mo, name='MU_OUTPUT_REGULATED_LF_ONLY')
    prot = bus(mu, f'{path}_PROTECTED_PANEL_480', .48)
    line(mu, mo, prot, 'MU_OUT', f'{path}_MU_OUTPUT_FEEDER')
    if mu_share:
        load(mu, prot, b.protected * mu_share, PF['protected'], f'{path}_PROTECTED_COOLING')
    for net in (it, mu):
        pp.runpp(net, numba=False)
    return it, mu, float(it.res_ext_grid.p_mw.sum()) * 1000, float(mu.res_ext_grid.p_mw.sum()) * 1000


def upstream(case, ups_in_kw, mu_in_kw):
    net = pp.create_empty_network(sn_mva=3, f_hz=60)
    nodes = {}
    gen_mode = 'G' in case['src'].values()
    if gen_mode:
        ga, gb = bus(net, 'GA_480', .48), bus(net, 'GB_480', .48)
        locked = [p for p in 'AB' if case['src'][p] is None]
        pp.create_switch(net, ga, gb, et='b', closed=not locked, name='QT')
        slack = gb if 'A' in locked else ga
        pp.create_ext_grid(net, slack, name='GENERATORS_LF_ONLY')
        nodes['gen'] = {'A': ga, 'B': gb}
    for p in 'AB':
        if case['src'][p] is None:
            continue
        ats = bus(net, f'{p}_MAIN_ATS_480', .48)
        if case['src'][p] == 'U':
            mv = bus(net, f'{p}_UTILITY_13k8', 13.8)
            lv = bus(net, f'{p}_TX_480', .48)
            pp.create_ext_grid(net, mv, name=f'{p}_UTILITY')
            pp.create_transformer_from_parameters(net, mv, lv, name=f'TX-{p}', **TX)
            line(net, lv, ats, 'TX_SEC', f'{p}_TX_SECONDARY')
        else:
            line(net, nodes['gen'][p], ats, 'GF', f'GF-{p}')
        ups = bus(net, f'{p}_UPS_IN_480', .48)
        line(net, ats, ups, 'UPS_IN', f'{p}_UPS_RECTIFIER_FEEDER')
        load(net, ups, ups_in_kw[p], PF['ups_in'], f'{p}_IT_UPS_INPUT')
        mui = bus(net, f'{p}_MU_IN_480', .48)
        line(net, ats, mui, 'MU_IN', f'{p}_MU_INPUT_FEEDER')
        load(net, mui, mu_in_kw[p], PF['ups_in'], f'{p}_MU_INPUT')
        for k in range(case['ch'][p]):
            cb = bus(net, f'{p}_CH{k+1}_480', .48)
            line(net, ats, cb, 'CHILLER', f'{p}_CHILLER{k+1}_FEEDER')
            load(net, cb, b.chiller, PF['chiller'], f'{p}_CHILLER{k+1}')
            load(net, cb, b.primary, PF['pump'], f'{p}_PRIMARY_PUMP{k+1}')
        sup = bus(net, f'{p}_SUPPORT_480', .48)
        line(net, ats, sup, 'SUPPORT', f'{p}_SUPPORT_FEEDER')
        live = [x for x in 'AB' if case['src'][x]]
        load(net, sup, 23 / len(live), PF['support'], f'{p}_SUPPORT')
        if case['noness'] == p:
            nb = bus(net, f'{p}_NONESSENTIAL_480', .48)
            line(net, ats, nb, 'NONESS', f'{p}_NONESSENTIAL_FEEDER')
            load(net, nb, 25, PF['support'], f'{p}_NONESSENTIAL')
    pp.runpp(net, numba=False)
    return net


def load_flow():
    summary, buses, branches = [], [], []
    for name, case in SCENARIOS.items():
        ups_in, mu_in, min_v, max_load, served = {}, {}, 1.0, 0.0, 0.0
        nets = []
        live = [p for p in 'AB' if case['src'][p]]
        for p in 'AB':
            it, mu, it_kw, mu_kw = downstream(p, case['it'][p], 1 / len(live) if p in live else 0)
            served += float(it.res_load.p_mw.sum()) * 1000
            share = 1 / len(live) if p in live else 0
            ups_in[p] = it_kw / 0.97 + case['charge'] * 0.8 * share
            mu_in[p] = mu_kw / 0.95 + case['charge'] * 0.2 * share
            if p in live:
                nets += [it, mu]
        up = upstream(case, ups_in, mu_in)
        nets.append(up)
        src_kw = float(up.res_ext_grid.p_mw.sum()) * 1000
        src_kvar = float(up.res_ext_grid.q_mvar.sum()) * 1000
        for net in nets:
            for i, r in net.bus.iterrows():
                v = float(net.res_bus.at[i, 'vm_pu'])
                if math.isnan(v):  # isolated, e.g. a locked-out generator section
                    buses.append(dict(scenario=name, bus=r['name'], kv=r.vn_kv, vm_pu='', check='DEENERGIZED'))
                    continue
                ok = 0.95 <= v <= 1.05
                buses.append(dict(scenario=name, bus=r['name'], kv=r.vn_kv, vm_pu=round(v, 5), check='PASS' if ok else 'FAIL'))
                min_v = min(min_v, v)
            for i, r in net.line.iterrows():
                res = net.res_line.loc[i]
                drop = 100 * abs(net.res_bus.at[r.from_bus, 'vm_pu'] - net.res_bus.at[r.to_bus, 'vm_pu'])
                branches.append(dict(scenario=name, element=r['name'], kind='feeder', current_a=round(float(res.i_ka) * 1000, 1),
                                     rating_a=round(float(r.max_i_ka) * r.parallel * 1000), loading_percent=round(float(res.loading_percent), 1),
                                     drop_percent=round(drop, 3), check='PASS' if res.loading_percent <= 100 and drop <= 3 else 'FAIL'))
                max_load = max(max_load, float(res.loading_percent))
            for i, r in net.trafo.iterrows():
                ld = float(net.res_trafo.at[i, 'loading_percent'])
                branches.append(dict(scenario=name, element=r['name'], kind='transformer', current_a=round(float(net.res_trafo.at[i, 'i_lv_ka']) * 1000, 1),
                                     rating_a=round(r.sn_mva * 1000 / (math.sqrt(3) * r.vn_lv_kv)), loading_percent=round(ld, 1),
                                     drop_percent='', check='PASS' if ld <= 100 else 'FAIL'))
                max_load = max(max_load, ld)
        kva = math.hypot(src_kw, src_kvar)
        gen_check = ''
        if 'sets' in case:
            gen_check = 'PASS' if src_kw <= case['sets'] * GEN_KW and kva <= case['sets'] * GEN_KVA else 'FAIL'
        summary.append(dict(scenario=name, served_it_kw=round(served, 1), source_kw=round(src_kw, 1), source_kva=round(kva, 1),
                            generator_sets=case.get('sets', ''), generator_loading_percent=round(100 * src_kw / (case['sets'] * GEN_KW), 1) if 'sets' in case else '',
                            generator_check=gen_check, min_bus_vm_pu=round(min_v, 4), max_branch_loading_percent=round(max_load, 1)))
    return summary, buses, branches


# ---------------------------------------------------------------- short circuit
def fault_network(mode, mva=250.0):
    """mode 'U': both utilities, UPS bypassed. mode 'G': two sets on closed tie, UPS bypassed."""
    net = pp.create_empty_network(sn_mva=3, f_hz=60)
    if mode == 'G':
        ga, gb = bus(net, 'GA_480', .48), bus(net, 'GB_480', .48)
        pp.create_switch(net, ga, gb, et='b', closed=True, name='QT')
        zb = .48 ** 2 / GEN['sn_mva']
        for n, at in [('G1', ga), ('G2', gb)]:
            pp.create_gen(net, at, p_mw=GEN['p_mw'], vm_pu=1.0, sn_mva=GEN['sn_mva'], vn_kv=.48, name=n,
                          xdss_pu=GEN['xdss_pu'], rdss_ohm=GEN['xdss_pu'] * zb / GEN['xr'], cos_phi=GEN['cos_phi'])
    for p in 'AB':
        ats = bus(net, f'{p}_MAIN_ATS_480', .48)
        if mode == 'U':
            mv, lv = bus(net, f'{p}_UTILITY_13k8', 13.8), bus(net, f'{p}_TX_480', .48)
            pp.create_ext_grid(net, mv, s_sc_max_mva=mva, rx_max=1 / SOURCE_XR, name=f'{p}_UTILITY')
            pp.create_transformer_from_parameters(net, mv, lv, name=f'TX-{p}', **TX)
            line(net, lv, ats, 'TX_SEC', f'{p}_TX_SECONDARY')
        else:
            line(net, {'A': ga, 'B': gb}[p], ats, 'GF', f'GF-{p}')
        ups_in, ups_out = bus(net, f'{p}_UPS_IN_480', .48), bus(net, f'{p}_UPS_OUT_480', .48)
        line(net, ats, ups_in, 'UPS_IN', f'{p}_UPS_RECTIFIER_FEEDER')
        pp.create_switch(net, ups_in, ups_out, et='b', closed=True, name=f'{p}_UPS_BYPASS')
        dist = bus(net, f'{p}_IT_DIST_480', .48)
        line(net, ups_out, dist, 'UPS_OUT', f'{p}_UPS_OUTPUT_FEEDER')
        for g in range(1, 5):
            p480, p415, rpp = bus(net, f'{p}_PDU{g}_480', .48), bus(net, f'{p}_PDU{g}_415', .415), bus(net, f'{p}_RPP{g}_415', .415)
            line(net, dist, p480, 'PDU_PRI', f'{p}_PDU{g}_PRIMARY')
            pp.create_transformer_from_parameters(net, p480, p415, name=f'{p}_PDU{g}_TX', **PDU)
            line(net, p415, rpp, 'PDU_SEC', f'{p}_PDU{g}_SECONDARY')
            for r in range(1, 11):
                n = (g - 1) * 10 + r
                rb = bus(net, f'{p}_R{n:02d}_415', .415)
                line(net, rpp, rb, 'RACK', f'{p}_R{n:02d}_BRANCH')
        mui, muo, prot = bus(net, f'{p}_MU_IN_480', .48), bus(net, f'{p}_MU_OUT_480', .48), bus(net, f'{p}_PROTECTED_PANEL_480', .48)
        line(net, ats, mui, 'MU_IN', f'{p}_MU_INPUT_FEEDER')
        pp.create_switch(net, mui, muo, et='b', closed=True, name=f'{p}_MU_BYPASS')
        line(net, muo, prot, 'MU_OUT', f'{p}_MU_OUTPUT_FEEDER')
        for k in range(1, 4):  # every chiller ATS can select either path; study all three on each
            cb = bus(net, f'{p}_CH0{k}_480', .48)
            line(net, ats, cb, 'CHILLER', f'{p}_CH0{k}_FEEDER')
        sup = bus(net, f'{p}_SUPPORT_480', .48)
        line(net, ats, sup, 'SUPPORT', f'{p}_SUPPORT_FEEDER')
    return net


def motor_allowance_ka():
    """4 x FLA of the largest running motor set that can sit on one 480 V bus (3 chillers + 3 pumps)."""
    fla = 3 * (b.chiller * 1000 / (math.sqrt(3) * 480 * 0.9)) + 3 * (b.primary * 1000 / (math.sqrt(3) * 480 * 0.85))
    return MOTOR_LRC * fla / 1000


def rating_class(name, kv):
    if kv > 1:
        return 'MV'
    return '415' if kv < .45 else '480'


def short_circuit():
    rows = []
    motor = motor_allowance_ka()
    results = {}
    for label, mode, mva in [(f'utility_{int(m)}MVA', 'U', m) for m in SOURCE_MVA] + [('generators_2_sets', 'G', None)]:
        net = fault_network(mode, mva or 250)
        sc.calc_sc(net, fault='3ph', case='max', lv_tol_percent=10, ip=False, ith=False, branch_results=False)
        results[label] = net
        for i, r in net.bus.iterrows():
            ka = float(net.res_bus_sc.at[i, 'ikss_ka'])
            rk, xk = float(net.res_bus_sc.at[i, 'rk_ohm']), float(net.res_bus_sc.at[i, 'xk_ohm'])
            cls = rating_class(r['name'], r.vn_kv)
            mot = motor if (cls == '480' and mode == 'U' and not r['name'].endswith(('_PROTECTED_PANEL_480', '_MU_OUT_480'))) else 0.0
            total = ka + mot
            rows.append(dict(case=label, bus=r['name'], kv=r.vn_kv, iec_ikss_ka=round(ka, 2),
                             x_over_r=round(xk / rk, 2) if rk else '', motor_allowance_ka=round(mot, 2), screen_ka=round(total, 2),
                             candidate_rating_ka=RATING_KA[cls], margin_percent=round(100 * (RATING_KA[cls] - total) / RATING_KA[cls], 1),
                             check='PASS' if total <= RATING_KA[cls] else 'FAIL'))
    return rows, results


def hand_checks(results):
    """Model set-up check (NOT an independent hand calculation).

    This function rebuilds the same IEC 60909 impedances and correction factors that are fed to pandapower,
    so it agrees with pandapower to rounding error. That proves the network was entered correctly. The
    independent per-unit hand calculation, written from nameplate values with no shared code, is
    study/hand_calc.py (results in study/results/independent_hand_calc.csv).

    Two-method comparison at three buses.

    ANSI/IEEE-style (IEEE 551 / C37 first-cycle, simplified): prefault E = 1.0 pu, I = E / (sqrt3 |Z|),
    no voltage factor, no impedance correction factors. IEC 60909: c_max = 1.10 (LV, 10 % tolerance)
    and 1.10 (MV), transformer correction K_T = 0.95 c_max / (1 + 0.6 x_T), generator correction
    K_G = c_max / (1 + x''d sin phi_rG). Motor contribution excluded from both so the methods match bus for bus.
    """
    c = 1.10
    rows = []
    net = results['utility_250MVA']
    zq_mag = 13.8 ** 2 / 250
    zq = complex(zq_mag / math.sqrt(1 + SOURCE_XR ** 2), zq_mag * SOURCE_XR / math.sqrt(1 + SOURCE_XR ** 2))
    zb = .48 ** 2 / TX['sn_mva']
    rt = TX['vkr_percent'] / 100
    xt = math.sqrt((TX['vk_percent'] / 100) ** 2 - rt ** 2)
    zt = complex(rt, xt) * zb
    kt = .95 * c / (1 + .6 * xt)
    busway = complex(*BUSWAY_4000[:2]) * FEEDERS['TX_SEC'][2] / 1000
    ref = (.48 / 13.8) ** 2

    def sw(name, res=net):
        idx = res.bus.index[res.bus.name == name][0]
        return float(res.res_bus_sc.at[idx, 'ikss_ka'])

    cases = [
        ('A_UTILITY_13k8', 13.8, zq, c * zq),
        ('A_TX_480', .48, zq * ref + zt, c * zq * ref + kt * zt),
        ('A_MAIN_ATS_480', .48, zq * ref + zt + busway, c * zq * ref + kt * zt + busway),
    ]
    for name, v, z_ansi, z_iec in cases:
        ansi = v / (math.sqrt(3) * abs(z_ansi))
        iec = c * v / (math.sqrt(3) * abs(z_iec))
        rows.append(dict(bus=name, case='utility_250MVA', ansi_style_ka=round(ansi, 3), iec_hand_ka=round(iec, 3),
                         pandapower_ka=round(sw(name), 3), iec_hand_vs_pandapower_percent=round(100 * (sw(name) - iec) / iec, 3),
                         iec_vs_ansi_percent=round(100 * (iec - ansi) / ansi, 2), x_over_r=round(z_ansi.imag / z_ansi.real, 2)))
    # Generator bus, two sets in parallel on closed tie
    g = results['generators_2_sets']
    zg_base = .48 ** 2 / GEN['sn_mva']
    zg = complex(GEN['xdss_pu'] / GEN['xr'], GEN['xdss_pu']) * zg_base
    kg = c / (1 + GEN['xdss_pu'] * math.sin(math.acos(GEN['cos_phi'])))
    ansi = .48 / (math.sqrt(3) * abs(zg / 2))
    iec = c * .48 / (math.sqrt(3) * abs(kg * zg / 2))
    rows.append(dict(bus='GA_480', case='generators_2_sets', ansi_style_ka=round(ansi, 3), iec_hand_ka=round(iec, 3),
                     pandapower_ka=round(sw('GA_480', g), 3), iec_hand_vs_pandapower_percent=round(100 * (sw('GA_480', g) - iec) / iec, 3),
                     iec_vs_ansi_percent=round(100 * (iec - ansi) / ansi, 2), x_over_r=round(GEN['xr'], 2)))
    # ANSI low-voltage power circuit breaker multiplying factor (test X/R 6.6) at the TX secondary
    def mf(xr):
        return max(1.0, (1 + math.exp(-math.pi / xr)) / (1 + math.exp(-math.pi / 6.6)))
    xr_tx, xr_g = rows[1]['x_over_r'], GEN['xr']
    return rows, dict(tx_secondary_x_over_r=xr_tx, tx_secondary_lvpcb_factor=round(mf(xr_tx), 3),
                      tx_secondary_ansi_adjusted_ka=round(rows[1]['ansi_style_ka'] * mf(xr_tx), 2),
                      generator_bus_x_over_r=round(xr_g, 2), generator_bus_lvpcb_factor=round(mf(xr_g), 3),
                      generator_bus_ansi_adjusted_ka=round(rows[3]['ansi_style_ka'] * mf(xr_g), 2))


def save(name, rows):
    with (out / name).open('w', newline='') as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)


if __name__ == '__main__':
    summary, buses, branches = load_flow()
    save('load_flow_summary.csv', summary)
    save('load_flow_buses.csv', buses)
    save('load_flow_branches.csv', branches)
    faults, nets = short_circuit()
    save('fault_currents.csv', faults)
    hands, factor = hand_checks(nets)
    save('hand_checks.csv', hands)
    save('ansi_factor.csv', [factor])
    fails = [r for r in buses + branches + faults if r['check'] == 'FAIL'] + [r for r in summary if r['generator_check'] == 'FAIL']
    for r in summary:
        print(r)
    worst = {}
    for r in faults:
        k = (r['case'], r['kv'] > 1 and 'MV' or (r['kv'] < .45 and '415' or '480'))
        worst[k] = max(worst.get(k, 0), r['screen_ka'])
    print('Worst screened fault kA by case and class:', worst)
    for r in hands:
        print(r)
    print(factor)
    print(f'{len(fails)} screen failures')
