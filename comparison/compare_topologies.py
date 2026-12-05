"""Compare the 2N critical-power design with four N+1-style alternatives. Standard library only.

Run from any directory: python comparison/compare_topologies.py
Writes comparison/results/*.csv. The figure needs matplotlib and is skipped without it.

Scope. The utility services, the two 2,500 kVA transformers, the main ATSs and 480 V switchboards,
the three-generator split bus and the whole mechanical plant are identical in every option, so the
options differ only from the UPS input feeders down to the rack cords. Those common parts are still
inside the availability and loss models so the absolute numbers mean something.
"""
import csv, math, sys
from dataclasses import dataclass, field
from itertools import product
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'design')); sys.path.insert(0, str(root / 'simulation'))
import basis as b  # noqa: E402
from simulate import cases  # noqa: E402  (reuses the eight outage scenarios unchanged)
out = root / 'comparison' / 'results'
HOURS = 8760

# ---------------------------------------------------------------- IEEE 493 data
# IEEE Std 493-2007 (Gold Book) Table 10-4, inherent availability and reliability data (PREP survey),
# failure rate per year and repair hours. Where the item has zero recorded failures the table gives a
# time-truncated rate and MTTR 0, so mean downtime (MDT) is used as the repair time instead.
# Utility: IEEE 493-2007 subclause 8.6.1 uses utility MTBF 4,478 h and MTTR 1.32 h.
GOLD = {
    'utility':      (HOURS / 4478, 1.32, '8.6.1 utility supply, MTBF 4478 h, MTTR 1.32 h'),
    'tx_liquid':    (0.00111, 5.0,   'E38-221 transformer, liquid, non-forced air, <=3000 kVA'),
    'tx_dry_pdu':   (0.00022, 3.826, 'E38-111 transformer, dry, air cooled, <=500 kVA (MDT)'),
    'ats':          (0.03187, 1.64,  'E34-110 automatic transfer switch, >600 A, <=600 V'),
    'bus_lv':       (0.00949, 7.29,  'E36-110 switchgear, bare bus, <=600 V'),
    'panel_bus':    (0.00158, 3.182, 'E36-210 switchgear, insulated bus, <=600 V (MDT)'),
    'cb_drawout':   (0.00185, 0.5,   'E12-421 breaker, 600 V drawout, >600 A, normally closed'),
    'cb_mccb':      (0.00002, 3.098, 'E12-211 breaker, 600 V fixed incl. molded case, <=600 A, n.c. (MDT)'),
    'rectifier':    (0.00447, 16.0,  'E32-000 rectifiers, all types'),
    'inverter':     (0.00482, 26.0,  'E25-000 inverters, all types'),
    'sts':          (0.00225, 13.0,  'E34-800 static transfer switch, class total'),
    'generator':    (0.12350, 18.28, 'E18-122 diesel generator, standby'),
}

@dataclass(frozen=True)
class Block:
    """Independent repairable block: failures per year and mean repair hours (series parts summed)."""
    lam: float
    r: float
    @property
    def A(self): return 1 / (1 + self.lam * self.r / HOURS)

def series(*names):
    lam = sum(GOLD[n][0] for n in names)
    return Block(lam, sum(GOLD[n][0] * GOLD[n][1] for n in names) / lam)

# Shared upstream blocks. Normal source = utility + its transformer; main = ATS + 480 V switchboard bus.
UP = {'NA': series('utility', 'tx_liquid'), 'NB': series('utility', 'tx_liquid'),
      'PA': series('ats', 'bus_lv'), 'PB': series('ats', 'bus_lv'),
      'GA': series('bus_lv'), 'GB': series('bus_lv'),
      'G1': series('generator'), 'G2': series('generator'), 'G3': series('generator')}
UPS = series('cb_drawout', 'rectifier', 'inverter', 'cb_drawout')   # input breaker, module, output breaker
OUT_BOARD = series('bus_lv')                                          # UPS output switchboard bus
CORD = series('cb_mccb', 'tx_dry_pdu', 'panel_bus', 'cb_mccb')       # PDU feeder, PDU, panel, rack branch
ATS = series('ats'); STS = series('sts')

def sources(s):
    """480 V switchboard A and B alive: (utility OR generators on that section) AND ATS AND bus."""
    # G1 is fixed to GA, G2 to GB, G3 selectable; the normally closed tie shares sets while both
    # sections are healthy. Two running sets carry the hall (basis.peak <= 2 x 1250 kW).
    both = s['GA'] & s['GB']
    sets_a = s['G1'] + s['G3'] + (s['G2'] & both)
    sets_b = s['G2'] + s['G3'] + (s['G1'] & both)
    gen_a, gen_b = s['GA'] & (sets_a >= 2), s['GB'] & (sets_b >= 2)
    return (s['NA'] | gen_a) & s['PA'], (s['NB'] | gen_b) & s['PB']

# ---------------------------------------------------------------- topologies
@dataclass
class Topology:
    key: str
    name: str
    ups_kva: float
    units: dict                    # unit -> (fed from 'A', 'B' or 'AB' via ATS, kW share of hall when healthy)
    groups: list                   # (fraction of hall, [feed, feed]); feed = ordered options, option = pooled units
    pdus: tuple                    # (count, kVA)
    lost: tuple                    # units disabled in the 'UPS output lost' scenario
    extra: dict = field(default_factory=dict)   # other equipment: name -> count
    blocks: dict = field(default_factory=dict)  # availability blocks for one representative rack
    rack: object = None            # structure function for that rack (group index -> function)

it = b.it_output                   # 1,015.2 kW at UPS output (rack load plus PDU losses)
racks = b.rack_count
T = {}

T['2N'] = Topology('2N', '2N (current design)', 1250,
    {'UA': 'A', 'UB': 'B'}, [(1.0, [[('UA',)], [('UB',)]])], (8, 300), ('UA',),
    {'UPS output switchboards': 2, 'UPS input feeders (drawout)': 2})

# Distributed redundant, three-to-make-two. Rack groups of 14/13/13 racks take one cord from each
# UPS of a pair (1-2, 2-3, 3-1); each group has two 400 kVA PDUs, one per cord, so installed PDU kVA
# matches 2N. UPS-3 is fed through a 480 V ATS from either switchboard.
dr_groups = [(14 / 40, [[('U1',)], [('U2',)]]), (13 / 40, [[('U2',)], [('U3',)]]), (13 / 40, [[('U3',)], [('U1',)]])]
T['DR'] = Topology('DR', 'Distributed redundant (3 make 2)', 750,
    {'U1': 'A', 'U2': 'B', 'U3': 'AB'}, dr_groups, (6, 400), ('U1',),
    {'UPS output switchboards': 3, 'UPS input feeders (drawout)': 3, 'UPS input ATS': 1})

# The same distributed-redundant layout with right-sized 600 kVA frames (for example Eaton 9395P-600;
# the 9395XC family used for 2N starts at 750 kVA). The worst single-failure load is 520 kW (87%).
T['DR600'] = Topology('DR600', 'Distributed redundant, 600 kVA frames', 600,
    {'U1': 'A', 'U2': 'B', 'U3': 'AB'}, dr_groups, (6, 400), ('U1',),
    {'UPS output switchboards': 3, 'UPS input feeders (drawout)': 3, 'UPS input ATS': 1})

# Block redundant with a catcher: every PDU has an STS, preferred source its block UPS, alternate the
# reserve (catcher) UPS. A cords on block 1, B cords on block 2, so each block carries half the hall.
T['CATCHER'] = Topology('CATCHER', 'Block redundant catcher (2+1, STS)', 750,
    {'U1': 'A', 'U2': 'B', 'UC': 'AB'}, [(1.0, [[('U1',), ('UC',)], [('U2',), ('UC',)]])], (8, 300), ('U1',),
    {'UPS output switchboards': 3, 'UPS input feeders (drawout)': 3, 'UPS input ATS': 1, 'STS 400 A': 8})

# Parallel N+1: three modules on one paralleling output switchboard that feeds both PDU sets.
T['PARALLEL'] = Topology('PARALLEL', 'Parallel N+1 (3 modules, one bus)', 750,
    {'M1': 'AB', 'M2': 'AB', 'M3': 'AB'}, [(1.0, [[('M1', 'M2', 'M3')], [('M1', 'M2', 'M3')]])], (8, 300),
    ('M1', 'M2', 'M3'),  # the analogue of losing UPS-A's output board is losing the one shared board
    {'UPS output switchboards': 1, 'UPS input feeders (drawout)': 1, 'UPS input ATS': 1})

# Availability structure for one rack (both cords). s maps block name -> 0/1 state.
def rack_2n(s, g):
    sa, sb = s['SA'], s['SB']
    return (sa & s['UA'] & s['OA'] & s['CA']) | (sb & s['UB'] & s['OB'] & s['CB'])

def rack_dr(s, g):
    sa, sb = s['SA'], s['SB']
    feed = {'U1': sa, 'U2': sb, 'U3': s['ATS3'] & (sa | sb)}
    up = {u: feed[u] & s[u] & s['O' + u] for u in feed}
    pair = [('U1', 'U2'), ('U2', 'U3'), ('U3', 'U1')][g]
    # With 750 kVA units any one or two survivors carry the remaining groups (worst 27/40 of the hall).
    return (up[pair[0]] & s['CA']) | (up[pair[1]] & s['CB'])

def rack_catcher(s, g):
    sa, sb = s['SA'], s['SB']
    u1 = sa & s['U1'] & s['OU1']; u2 = sb & s['U2'] & s['OU2']
    uc = s['ATSC'] & (sa | sb) & s['UC'] & s['OUC'] & (u1 | u2)   # catcher can stand in for one block only
    side_a, side_b = u1 | uc, u2 | uc
    # Losing a whole side puts 100% of the hall on one 750 kVA unit, which trips it, so both sides are needed.
    return side_a & side_b & ((s['STSA'] & s['CA']) | (s['STSB'] & s['CB']))

def rack_parallel(s, g):
    sa, sb = s['SA'], s['SB']
    modules = s['M1'] + s['M2'] + s['M3']
    return s['ATSU'] & (sa | sb) & (modules >= 2) & s['OBUS'] & (s['CA'] | s['CB'])

T['2N'].blocks = {'UA': UPS, 'UB': UPS, 'OA': OUT_BOARD, 'OB': OUT_BOARD, 'CA': CORD, 'CB': CORD}
T['2N'].rack = rack_2n
T['DR'].blocks = {'U1': UPS, 'U2': UPS, 'U3': UPS, 'OU1': OUT_BOARD, 'OU2': OUT_BOARD, 'OU3': OUT_BOARD,
                  'ATS3': ATS, 'CA': CORD, 'CB': CORD}
T['DR'].rack = rack_dr
T['DR600'].blocks, T['DR600'].rack = T['DR'].blocks, rack_dr
T['CATCHER'].blocks = {'U1': UPS, 'U2': UPS, 'UC': UPS, 'OU1': OUT_BOARD, 'OU2': OUT_BOARD, 'OUC': OUT_BOARD,
                       'ATSC': ATS, 'STSA': STS, 'STSB': STS, 'CA': CORD, 'CB': CORD}
T['CATCHER'].rack = rack_catcher
T['PARALLEL'].blocks = {'M1': UPS, 'M2': UPS, 'M3': UPS, 'OBUS': OUT_BOARD, 'ATSU': ATS, 'CA': CORD, 'CB': CORD}
T['PARALLEL'].rack = rack_parallel

def _enumerate(blocks, forced=()):
    names = list(blocks)
    for states in product((0, 1), repeat=len(names)):
        p = 1.0
        for n, x in zip(names, states):
            a = 0.0 if n in forced else blocks[n].A
            p *= a if x else 1 - a
        if p: yield p, dict(zip(names, states))

def availability(top, g=0, forced=()):
    """Exact steady-state availability by state enumeration, plus failure frequency (Birnbaum).

    The nine shared upstream blocks only matter through the two switchboard states (SA, SB), so they
    are enumerated once and the rack's own blocks are enumerated for each of the four (SA, SB) cases.
    """
    keys = list(product((0, 1), repeat=2))
    joint = dict.fromkeys(keys, 0.0)
    up_cond = {n: [dict.fromkeys(keys, 0.0), dict.fromkeys(keys, 0.0)] for n in UP}
    for p, s in _enumerate(UP):
        k = tuple(int(v) for v in sources(s))
        joint[k] += p
        for n in UP: up_cond[n][s[n]][k] += p
    down = top.blocks
    R = dict.fromkeys(keys, 0.0)
    down_cond = {n: [dict.fromkeys(keys, 0.0), dict.fromkeys(keys, 0.0)] for n in down}
    for k in keys:
        for p, s in _enumerate(down, forced):
            if top.rack({**s, 'SA': k[0], 'SB': k[1]}, g):
                R[k] += p
                for n in down: down_cond[n][s[n]][k] += p
    p_up = sum(joint[k] * R[k] for k in keys)
    share, freq = {}, 0.0
    for n, blk in {**UP, **down}.items():
        a = blk.A
        if n in forced: share[n] = 0.0; continue
        if n in UP:
            hi = sum(up_cond[n][1][k] * R[k] for k in keys) / a
            lo = sum(up_cond[n][0][k] * R[k] for k in keys) / (1 - a)
        else:
            hi = sum(joint[k] * down_cond[n][1][k] for k in keys) / a
            lo = sum(joint[k] * down_cond[n][0][k] for k in keys) / (1 - a)
        f = (hi - lo) * a * blk.lam / HOURS       # rack failures per hour initiated by this block
        share[n] = f; freq += f
    return p_up, freq, {n: v / freq for n, v in share.items()} if freq else share

MAINT_HOURS = 8.0   # planned maintenance per UPS module and per UPS output board each year (assumption)

def maintenance(top):
    """Rack outages per year caused by failures while one UPS module or output board is out for service.

    Returns (outages per year, list of blocks that cannot be taken out without dropping racks).
    """
    f, blocked = 0.0, []
    groups = range(len(top.groups)) if top.key.startswith('DR') else [0]
    for n in top.blocks:
        if not (n.startswith(('U', 'M', 'O')) and n not in ('CA', 'CB')): continue
        worst = min((availability(top, g, forced=(n,)) for g in groups), key=lambda r: r[0])
        if worst[0] < 0.5: blocked.append(n); continue
        f += MAINT_HOURS / HOURS * worst[1] * HOURS
    return f, blocked

# ---------------------------------------------------------------- sizing, losses, cost
PF_IT, PF_TX = 0.95, 0.90
UPS_EFF_FULL, UPS_NO_LOAD = 0.97, 0.010   # 97% at rated load as in basis.py; 1% no-load loss is assumed

def unit_loads(top, x=1.0, failed=()):
    """kW on each UPS output with every rack splitting equally between its live cords."""
    load = {u: 0.0 for u in top.units}
    for frac, feeds in top.groups:
        live = []
        for feed in feeds:
            for option in feed:
                us = [u for u in option if u not in failed]
                if us: live.append(us); break
        for us in live:
            for u in us: load[u] += x * it * frac / len(live) / len(us)
    return load

def worst_load(top):
    """Largest kW each unit sees after any single UPS failure (sets its battery and rating check)."""
    worst = dict(unit_loads(top))
    for f in top.units:
        for u, kw in unit_loads(top, failed=(f,)).items():
            if u != f: worst[u] = max(worst[u], kw)
    return worst

def ups_loss(kw, kva):
    k1 = 1 / UPS_EFF_FULL - 1 - UPS_NO_LOAD
    return kva * UPS_NO_LOAD + kw * k1

def tx_loss(kva_load, kva, eff_test, x_test):
    """DOE 10 CFR 431.196 efficiency at its test load; assume no-load loss equals load loss there."""
    test_loss = x_test * kva * (1 / eff_test - 1)
    return test_loss / 2 * (1 + (kva_load / (x_test * kva)) ** 2)

PDU_EFF = {300: 0.9902, 400: 0.9908}      # low-voltage dry-type, 35% load, 2016 standard (400 kVA interpolated 300-500)
TX_EFF = 0.9953                           # liquid-immersed 2,500 kVA, 50% load, 2016 standard

def losses(top, x):
    n, kva = top.pdus
    rack_kw = x * racks * b.rack_kw
    pdu = n * tx_loss(rack_kw / n / PF_IT, kva, PDU_EFF[kva], 0.35)
    loads = unit_loads(top, x)
    ups = sum(ups_loss(kw, top.ups_kva) for kw in loads.values())
    side = {'A': 0.0, 'B': 0.0}
    for u, kw in loads.items():
        src = top.units[u]
        inp = kw + ups_loss(kw, top.ups_kva)
        if src == 'AB': side['A'] += inp / 2; side['B'] += inp / 2   # ATS units alternate preferred source
        else: side[src] += inp
    mech = b.cooling / 2
    tx = sum(tx_loss((side[s] + mech) / PF_TX, 2500, TX_EFF, 0.5) for s in side)
    return dict(ups=ups, pdu=pdu, tx=tx, total=ups + pdu + tx)

# Planning unit costs, 2025 USD, equipment only. Transformer list prices: Giga Energy online catalog
# (2,500 kVA pad-mount from $88,000; 2,000 kVA from $79,000). The other unit costs are this study's
# planning assumptions, not quotes; cost_range applies -30%/+30% to every one of them.
COST = {
    'UPS module per kVA at 1,250 kVA': 230.0,     # scaled by (kVA/1250)^0.8 for smaller frames
    'Battery per usable kWh (VRLA, end of life)': 500.0,
    'PDU 300 kVA': 55000.0,                       # scaled by (kVA/300)^0.6
    'STS 400 A': 40000.0,
    'UPS input ATS': 35000.0,
    'UPS output switchboard (fixed + per amp)': (20000.0, 20.0),
    'UPS input feeders (drawout)': 12000.0,
}
INSTALL = 1.35       # installation, cabling and commissioning multiplier (assumption)
ELECTRICITY = 0.2393 # $/kWh, EIA Electric Power Monthly Table 5.6.A, Massachusetts commercial, Nov 2025

def sizing(top):
    worst = worst_load(top)
    batt = {u: kw / 6 for u, kw in worst.items()}           # ten minutes at the unit's worst load
    # Output board: next standard frame above 125% of the rated output it collects (N modules on the
    # shared parallel board, one module elsewhere).
    kva_on_board = top.ups_kva * (2 if top.key == 'PARALLEL' else 1)
    amps = 1.25 * kva_on_board * 1000 / (math.sqrt(3) * 480)
    board = next(a for a in (800, 1200, 1600, 2000, 2500, 3000, 4000) if a >= amps)
    n, kva = top.pdus
    items = {
        'UPS modules': (len(top.units), top.ups_kva * (top.ups_kva / 1250) ** -0.2 * COST['UPS module per kVA at 1,250 kVA']),
        'Batteries (kWh usable)': (sum(batt.values()), COST['Battery per usable kWh (VRLA, end of life)']),
        f'PDUs {kva} kVA': (n, COST['PDU 300 kVA'] * (kva / 300) ** 0.6),
        'UPS output switchboards': (top.extra.get('UPS output switchboards', 0),
                                    COST['UPS output switchboard (fixed + per amp)'][0] + COST['UPS output switchboard (fixed + per amp)'][1] * board),
        'UPS input feeders (drawout)': (top.extra.get('UPS input feeders (drawout)', 0), COST['UPS input feeders (drawout)']),
        'UPS input ATS': (top.extra.get('UPS input ATS', 0), COST['UPS input ATS']),
        'STS 400 A': (top.extra.get('STS 400 A', 0), COST['STS 400 A']),
    }
    equipment = sum(q * c for q, c in items.values())
    return dict(worst=worst, batt=batt, board=board, items=items, equipment=equipment, installed=equipment * INSTALL)

# ---------------------------------------------------------------- outage scenarios
def outage(top, case, seconds=1800):
    """Second-by-second IT battery model on the eight simulate.py scenarios.

    Racks share load equally between live cords. A UPS whose input is dead runs on battery until it
    reaches end of discharge, then drops out and its racks move to their other cord (or the STS moves
    them to the catcher). A unit loaded beyond its kW rating trips. The generator side is unchanged
    from simulate.py: pickup times, the 10 s rectifier walk-in and the bus lockouts are the same.
    """
    sz = sizing(top)
    energy = dict(sz['batt']); cap = dict(sz['batt'])
    pickup = case.ready[1] + 5 if len(case.ready) > 1 else 10 ** 9
    live_at = {'A': 10 ** 9 if case.bus == 'A' else pickup, 'B': 10 ** 9 if case.bus == 'B' else pickup}
    live_at['AB'] = min(live_at['A'], live_at['B'])
    dead = set(top.lost) if case.lost else set()
    first_unserved, first_exhausted, peak = None, None, 0.0
    for t in range(seconds):
        walk = {u: min(1, max(0, (t - live_at[s] + 1) / 10)) for u, s in top.units.items()}
        for _ in range(10):
            load = unit_loads(top, 1.0, failed=dead)
            changed = False
            for u, kw in load.items():
                if u in dead: continue
                if kw > top.ups_kva * 1.0 + 1e-9:               # unity-pf frames: kW rating = kVA
                    dead.add(u); changed = True
                elif kw * (1 - walk[u]) / 3600 > energy[u] + 1e-9:
                    dead.add(u); changed = True
                    if first_exhausted is None: first_exhausted = t
            if not changed: break
        served = sum(load[u] for u in top.units if u not in dead)
        if served < it - 1e-6 and first_unserved is None: first_unserved = t
        for u in top.units:
            if u not in dead:
                energy[u] -= load[u] * (1 - walk[u]) / 3600
                peak = max(peak, load[u] / top.ups_kva)
    return dict(first_unserved_IT_s=first_unserved, first_ups_end_of_discharge_s=first_exhausted,
                battery_kwh_used=sum(cap.values()) - sum(max(0.0, e) for e in energy.values()),
                peak_unit_loading_percent=100 * peak)

# ---------------------------------------------------------------- run
def write(name, rows):
    out.mkdir(exist_ok=True)
    with (out / name).open('w', newline='') as f:
        w = csv.DictWriter(f, rows[0]); w.writeheader()
        for r in rows: w.writerow({k: round(v, 9) if isinstance(v, float) else v for k, v in r.items()})

def main():
    summary, equipment, avail_rows, outage_rows, contrib_rows = [], [], [], [], []
    base = None
    for top in T.values():
        sz = sizing(top)
        groups = range(len(top.groups)) if top.key.startswith('DR') else [0]
        results = [availability(top, g) for g in groups]
        weights = [frac for frac, _ in top.groups] if top.key.startswith('DR') else [1.0]
        A = sum(w * r[0] for w, r in zip(weights, results))
        worst = min(results, key=lambda r: r[0])
        freq = sum(w * r[1] for w, r in zip(weights, results))
        for name, sh in sorted(worst[2].items(), key=lambda kv: -kv[1])[:5]:
            contrib_rows.append(dict(topology=top.key, block=name, share_of_failures=sh))
        l100, l50 = losses(top, 1.0), losses(top, 0.5)
        kva_ups, (n, kva) = len(top.units) * top.ups_kva, top.pdus
        row = dict(topology=top.key, name=top.name, ups_modules=len(top.units), ups_kva_each=top.ups_kva,
                   installed_ups_kva=kva_ups, pdus=n, pdu_kva_each=kva, installed_pdu_kva=n * kva,
                   installed_transformer_kva=2 * 2500 + n * kva,   # two 2,500 kVA utility units are common to all
                   sts=top.extra.get('STS 400 A', 0), ups_input_ats=top.extra.get('UPS input ATS', 0),
                   ups_output_boards=top.extra.get('UPS output switchboards', 0),
                   battery_kwh=sum(sz['batt'].values()),
                   normal_ups_loading_percent=100 * max(unit_loads(top).values()) / top.ups_kva,
                   worst_single_failure_loading_percent=100 * max(sz['worst'].values()) / top.ups_kva,
                   equipment_cost_usd=sz['equipment'], installed_cost_usd=sz['installed'],
                   cost_low_usd=0.7 * sz['installed'], cost_high_usd=1.3 * sz['installed'],
                   loss_kw_full=l100['total'], loss_kw_half=l50['total'],
                   annual_loss_mwh_half=l50['total'] * HOURS / 1000,
                   annual_loss_cost_usd_half=l50['total'] * HOURS * ELECTRICITY,
                   availability=A, worst_rack_availability=worst[0],
                   downtime_min_per_year=(1 - A) * HOURS * 60,
                   rack_outage_frequency_per_year=freq * HOURS,
                   mtbf_years=1 / (freq * HOURS))
        mf, blocked = maintenance(top)
        row['outages_per_year_during_maintenance'] = mf
        row['needs_bypass_to_maintain'] = ' '.join(blocked) or 'none'
        base = base or row
        row['cost_vs_2N_percent'] = 100 * (row['installed_cost_usd'] / base['installed_cost_usd'] - 1)
        row['nines'] = -math.log10(1 - A)
        summary.append(row)
        for item, (q, c) in sz['items'].items():
            equipment.append(dict(topology=top.key, item=item, quantity=q, unit_cost_usd=c, cost_usd=q * c))
        for key, part in [('full', l100), ('half', l50)]:
            avail_rows.append(dict(topology=top.key, it_load=key, ups_kw=part['ups'], pdu_kw=part['pdu'],
                                   main_tx_kw=part['tx'], total_kw=part['total']))
        for case in cases:
            outage_rows.append(dict(topology=top.key, case=case.name, **outage(top, case)))
    write('summary.csv', summary); write('equipment_cost.csv', equipment)
    write('losses.csv', avail_rows); write('outage_cases.csv', outage_rows)
    write('availability_contributors.csv', contrib_rows)
    write('reliability_data.csv', [dict(key=k, failures_per_year=v[0], repair_hours=v[1], ieee_493_2007=v[2])
                                   for k, v in GOLD.items()])
    figure(summary)
    return summary, outage_rows

def figure(summary):
    try:
        import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    except ImportError:
        return
    names = ['2N', 'DR 750', 'DR 600', 'Catcher', 'Parallel']
    fig, axs = plt.subplots(1, 3, figsize=(11, 3.2))
    data = [([r['installed_cost_usd'] / 1e6 for r in summary], 'Critical-power capex ($M)'),
            ([r['loss_kw_half'] for r in summary], 'Losses at 50% IT (kW)'),
            ([r['downtime_min_per_year'] for r in summary], 'Rack downtime, independent failures (min/yr)')]
    axs[2].set_yscale('log')
    for ax, (vals, title) in zip(axs, data):
        ax.bar(names, vals, color=['#173951', '#11756f', '#5aa39c', '#7f9fb0', '#c56025'])
        ax.set_title(title, fontsize=10); ax.tick_params(labelsize=7.5)
        ax.spines[['top', 'right']].set_visible(False); ax.grid(axis='y', alpha=.2)
    fig.tight_layout(); fig.savefig(root / 'docs/figures/topology_comparison.png', dpi=160); plt.close(fig)

if __name__ == '__main__':
    s, o = main()
    for r in s:
        print(f"{r['topology']:9s} capex ${r['installed_cost_usd']/1e6:5.2f}M ({r['cost_vs_2N_percent']:+5.1f}%)  "
              f"loss@50% {r['loss_kw_half']:5.1f} kW  A={r['availability']:.8f} ({r['nines']:.2f} nines)  "
              f"{r['downtime_min_per_year']:.3f} min/yr  MTBF {r['mtbf_years']:.0f} y")
    for r in o:
        if r['first_unserved_IT_s'] is not None or r['case'].startswith('GA_fault'):
            print(r)
