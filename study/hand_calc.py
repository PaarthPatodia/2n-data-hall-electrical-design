"""Independent per-unit short-circuit hand calculation for the Data Hall Project.

Run from any directory:  python study/hand_calc.py
Writes study/results/independent_hand_calc.csv. Standard library only.

Why this file exists
--------------------
study/network_study.py also has a function called hand_checks(). It rebuilds the same IEC 60909
impedances and correction factors that are given to pandapower, so it agrees with pandapower to
rounding error (0.000 %). That proves the model was entered correctly, but it does not check
the method.

This file is a separate check, done the way an engineer would do it on paper:

* per-unit on a 10 MVA base, with impedances typed from nameplate and datasheet values and
  rounded the way they are printed (transformer X/R 6.0, PDU X/R 3.9, generator X/R 6.0);
* conductor impedance from NEC Chapter 9 Table 9 in ohms per 1,000 ft (Cu, PVC conduit), with
  lengths converted to feet;
* the US (ANSI/IEEE C37 / IEEE 551) first-cycle method, E = 1.0 pu and I = E / |Z|, with no
  voltage factor and no correction factors;
* then IEC 60909 by hand: c = 1.10, K_T on each transformer and K_G on the generators.

It imports nothing from network_study.py and shares no impedance code with it. It reads the
pandapower results from study/results/fault_currents.csv only to compare.

Expected differences (explained in design/protection.md):
* hand IEC vs pandapower IEC: under 0.1 % on utility-fed buses, from rounding the datasheet X/R
  values and from ohm/1,000 ft vs ohm/km conductor data. About 1 to 1.4 % on generator-fed buses,
  because pandapower applies the generator correction K_G as an admittance correction at the
  generator bus (pandapower/shortcircuit/ppc_conversion.py) while the hand method multiplies the
  generator impedance by K_G in series.
* IEC vs ANSI: about 4 to 8 % higher, mostly the IEC voltage factor c = 1.10 (+10 %), partly
  offset by K_T (about -1 %) on transformer-fed buses. On generator-fed buses K_G (+5.4 %) is
  applied instead, giving about 4 to 5 % in total.
"""
import cmath
import csv
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / 'results'

S_BASE = 10.0                      # MVA
C_MAX = 1.10                       # IEC 60909-0 Table 1, LV with +10 % tolerance, and MV

# ------------------------------------------------------------ datasheet / nameplate values
UTILITY_MVA, UTILITY_XR = 250.0, 10.0          # utility letter value used across the project (250 MVA case)
TX_MVA, TX_Z, TX_XR = 2.5, 0.0575, 6.0         # 2,500 kVA, 5.75 % Z, X/R 6 (nameplate-style rounding)
PDU_MVA, PDU_Z, PDU_XR = 0.300, 0.040, 3.9     # 300 kVA PDU transformer, 4.0 % Z, X/R 3.9
GEN_MVA, GEN_XDSS, GEN_XR = 1.563, 0.0726, 6.0  # Cat D1250 GC, alternator E3875L4 data sheet
GEN_COS_PHI = 0.8

# NEC Chapter 9 Table 9, copper in PVC conduit, ohms to neutral per 1,000 ft: (R_ac, X_L)
TABLE9 = {'500': (0.027, 0.039), '250': (0.052, 0.041)}
FT_PER_M = 3.2808
# (conductor, parallel sets, length m). The 4,000 A busway is represented, as on the one-line
# schedule, by ten 500 kcmil sets; lengths are the study's assumed routing lengths.
RUNS = {
    'TX_SEC': ('500', 10, 15), 'GF': ('500', 10, 40), 'UPS_IN': ('500', 8, 25),
    'UPS_OUT': ('500', 6, 25), 'PDU_PRI': ('250', 2, 20), 'PDU_SEC': ('500', 2, 10),
}


def z_base(kv):
    return kv ** 2 / S_BASE


def i_base_ka(kv):
    return S_BASE / (math.sqrt(3) * kv)


def from_z_xr(z_pu, xr):
    """Complex per-unit impedance from magnitude and X/R."""
    r = z_pu / math.sqrt(1 + xr ** 2)
    return complex(r, r * xr)


def run(key, kv):
    cond, sets, metres = RUNS[key]
    r, x = TABLE9[cond]
    ft = metres * FT_PER_M
    return complex(r, x) * ft / 1000 / sets / z_base(kv)


def k_t(z_pu_own_base_x):
    """IEC 60909-0 eq. (12a): K_T = 0.95 c_max / (1 + 0.6 x_T)."""
    return 0.95 * C_MAX / (1 + 0.6 * z_pu_own_base_x)


def calculate():
    zu = from_z_xr(S_BASE / UTILITY_MVA, UTILITY_XR)                     # utility, on 10 MVA base
    zt_own = from_z_xr(TX_Z, TX_XR)
    zt = zt_own * S_BASE / TX_MVA
    zpdu_own = from_z_xr(PDU_Z, PDU_XR)
    zpdu = zpdu_own * S_BASE / PDU_MVA
    kt, kpdu = k_t(zt_own.imag), k_t(zpdu_own.imag)
    zg = from_z_xr(GEN_XDSS, GEN_XR) * S_BASE / GEN_MVA                 # one set
    kg = C_MAX / (1 + GEN_XDSS * math.sin(math.acos(GEN_COS_PHI)))      # IEC 60909-0 eq. (18)

    # Series chain, utility mode, UPS in static bypass (same bounding mode as the network study).
    chain_u = [
        ('A_UTILITY_13k8', 13.8, zu, C_MAX * zu),
        ('A_TX_480', 0.48, zt, kt * zt),
        ('A_MAIN_ATS_480', 0.48, run('TX_SEC', .48), run('TX_SEC', .48)),
        ('A_UPS_IN_480', 0.48, run('UPS_IN', .48), run('UPS_IN', .48)),
        ('A_IT_DIST_480', 0.48, run('UPS_OUT', .48), run('UPS_OUT', .48)),
        ('A_PDU1_480', 0.48, run('PDU_PRI', .48), run('PDU_PRI', .48)),
        ('A_PDU1_415', 0.415, zpdu, kpdu * zpdu),
        ('A_RPP1_415', 0.415, run('PDU_SEC', .415), run('PDU_SEC', .415)),
    ]
    # Generator mode: two sets in parallel on the closed tie, then GF-A to the main switchboard.
    chain_g = [
        ('GA_480', 0.48, zg / 2, kg * zg / 2),
        ('A_MAIN_ATS_480', 0.48, run('GF', .48), run('GF', .48)),
        ('A_UPS_IN_480', 0.48, run('UPS_IN', .48), run('UPS_IN', .48)),
        ('A_IT_DIST_480', 0.48, run('UPS_OUT', .48), run('UPS_OUT', .48)),
        ('A_PDU1_480', 0.48, run('PDU_PRI', .48), run('PDU_PRI', .48)),
        ('A_PDU1_415', 0.415, zpdu, kpdu * zpdu),
    ]
    rows = []
    for case, chain in (('utility_250MVA', chain_u), ('generators_2_sets', chain_g)):
        z_ansi = z_iec = 0j
        for bus, kv, dz_ansi, dz_iec in chain:
            # Utility impedance is specified by fault MVA at 13.8 kV: IEC applies c to Z_Q (eq. 10a)
            # so that Ik'' at the point of supply equals the letter value.
            z_ansi += dz_ansi
            z_iec += dz_iec
            ansi = i_base_ka(kv) / abs(z_ansi)
            iec = C_MAX * i_base_ka(kv) / abs(z_iec)
            rows.append(dict(case=case, bus=bus, kv=kv, z_pu=round(abs(z_ansi), 5),
                             x_over_r=round(z_ansi.imag / z_ansi.real, 2),
                             hand_ansi_ka=round(ansi, 3), hand_iec_ka=round(iec, 3)))
    return rows


def compare(rows):
    with (OUT / 'fault_currents.csv').open() as f:
        pp = {(r['case'], r['bus']): float(r['iec_ikss_ka']) for r in csv.DictReader(f)}
    for r in rows:
        model = pp[(r['case'], r['bus'])]
        r['pandapower_iec_ka'] = model
        r['hand_iec_vs_pandapower_percent'] = round(100 * (r['hand_iec_ka'] - model) / model, 2)
        r['iec_vs_ansi_percent'] = round(100 * (r['hand_iec_ka'] - r['hand_ansi_ka']) / r['hand_ansi_ka'], 2)
    return rows


if __name__ == '__main__':
    rows = compare(calculate())
    with (OUT / 'independent_hand_calc.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"{r['case']:18s} {r['bus']:16s} ANSI {r['hand_ansi_ka']:7.2f} kA  hand IEC {r['hand_iec_ka']:7.2f} kA  "
              f"pandapower {r['pandapower_iec_ka']:7.2f} kA  diff {r['hand_iec_vs_pandapower_percent']:+.2f} %  "
              f"IEC/ANSI {r['iec_vs_ansi_percent']:+.2f} %")
