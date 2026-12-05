"""Common-cause failures (beta-factor model) added to the IEEE 493 availability comparison. Standard library only.

Run from any directory:  python comparison/common_cause.py
Writes comparison/results/common_cause_*.csv.

compare_topologies.py treats every block as failing independently, which gives the 2N design about
8.7 nines of rack availability. Redundant equipment of the same make, firmware, fuel and maintenance
crew does not fail independently. The beta-factor model (IEC 61508-6 Annex D, NUREG/CR-5485) splits
each member's failure rate lambda into an independent part (1 - beta) * lambda and a common-cause
event of rate beta * lambda that fails every member of the group at once, with the member's repair
time. The structure functions, rates and repair times are exactly those of compare_topologies.py;
only the common-cause events are new.

Beta sources (low / base / high):
* Diesel generators: base 0.021 = alpha-2 for emergency diesel generators, common-cause component
  group of two, fail to start / fail to run (ICDE-based estimate, Kang et al., KNS 2017, consistent
  with the NRC/INL CCF parameter estimates). Shared bulk fuel, fuel contamination and common
  maintenance are the dominant causes in that data, so the shared fuel system is inside this beta.
* Motor-driven pumps and chillers: alpha-2 + alpha-3 = 0.0242 for normally running motor-driven pumps
  that fail to run, CCCG 3 (INL/EXT-21-62940 Rev. 1, CCF Parameter Estimations 2020 Update, rule
  ALL-MDP-FR-NR). Used as the surrogate for chillers, for which no public alpha factors were found.
* Generator bus sections GA/GB with the shared paralleling controls and the 87B relays: IEC 61508-6
  Table D.4 logic-subsystem range, 0.5% to 5%, base 2%.
* Power equipment (main ATSs, UPS modules, output switchboards, PDUs and panels): IEC 61508-6 Table D.4
  final-element range, 1% to 10%. Base 5% for the active units that share firmware and controls
  (ATS, UPS); base 2% for passive distribution. SINTEF A26922 (2015) found field betas for final
  elements of 11% to 20%, above the IEC design range, so the high case is not pessimistic.
* Two utility services: assumption, base 10% (0% to 30%). Both services come from one utility and
  share weather and transmission events. No public beta for dual utility feeds was found; replace
  with the utility's outage history for the two circuits.

Cooling is reported separately. Chillers CH01-03 (two needed) and primary pumps PP01-03 (two needed)
use INL 2020 industry-average rates (CHL-FTR-NR 3.87E-5/h, MDP-FTR-NR 2.26E-6/h) with a 24 h repair
time (assumption). The chilled-water tank and A/B headers are one shared passive element; no public
failure data were found, so its outage rate is a sensitivity (0.001 to 0.05 per year, 24 h repair).

Educational study of a hypothetical design. Not reviewed or stamped by a licensed Professional Engineer.
"""
import csv, math, sys
from itertools import product
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'comparison'))
from compare_topologies import Block, HOURS, T, UP, sources  # noqa: E402

out = root / 'comparison' / 'results'

# group -> (member blocks, low, base, high, source)
UP_GROUPS = {
    'utility':   (('NA', 'NB'), 0.0, 0.10, 0.30, 'Assumption: one utility, shared weather and transmission'),
    'generator': (('G1', 'G2', 'G3'), 0.01, 0.021, 0.05, 'EDG alpha-2, CCCG 2 (ICDE data, KNS 2017); includes shared fuel'),
    'gen_bus':   (('GA', 'GB'), 0.005, 0.02, 0.05, 'IEC 61508-6 D.4 logic subsystem: paralleling controls and 87B'),
    'main_ats':  (('PA', 'PB'), 0.01, 0.05, 0.10, 'IEC 61508-6 D.4 final elements: same ATS model and controller'),
}
# Downstream groups are found by block-name prefix inside each topology.
DOWN_GROUPS = {
    'ups':       (('U', 'M'), 0.01, 0.05, 0.10, 'IEC 61508-6 D.4 final elements: same UPS model and firmware'),
    'out_board': (('O',), 0.01, 0.02, 0.10, 'IEC 61508-6 D.4 final elements, passive switchboards'),
    'cord':      (('C',), 0.01, 0.02, 0.10, 'IEC 61508-6 D.4 final elements, passive PDUs and panels'),
}
LEVELS = {'independent': None, 'low': 1, 'base': 2, 'high': 3}


def down_members(top, prefixes):
    names = []
    for n in top.blocks:
        if n in ('ATS3', 'ATSC', 'ATSU') or n.startswith('STS'):
            continue
        if prefixes == ('O',) and n.startswith('O'):
            names.append(n)
        elif prefixes == ('C',) and n in ('CA', 'CB'):
            names.append(n)
        elif prefixes == ('U', 'M') and n[0] in 'UM':
            names.append(n)
    return tuple(names)


def split(blocks, groups, betas):
    """Return independent blocks with reduced rates, plus one CCF block per group with >= 2 members."""
    ind, ccf, members = dict(blocks), {}, {}
    for g, mem in groups.items():
        beta = betas.get(g, 0.0)
        if beta <= 0 or len(mem) < 2:
            continue
        first = blocks[mem[0]]
        for m in mem:
            ind[m] = Block(blocks[m].lam * (1 - beta), blocks[m].r)
        ccf['CCF_' + g] = Block(first.lam * beta, first.r)
        members['CCF_' + g] = mem
    return ind, ccf, members


def enum(blocks):
    names = list(blocks)
    for states in product((0, 1), repeat=len(names)):
        p = 1.0
        for n, x in zip(names, states):
            a = blocks[n].A
            p *= a if x else 1 - a
        if p:
            yield p, dict(zip(names, states))


def apply(s, members):
    for c, mem in members.items():
        if not s[c]:
            for m in mem:
                s[m] = 0
    return s


def availability(top, g, betas):
    """Exact availability by state enumeration, with common-cause blocks forcing their members down."""
    up_ind, up_ccf, up_mem = split(UP, {k: v[0] for k, v in UP_GROUPS.items()}, betas)
    joint = {k: 0.0 for k in product((0, 1), repeat=2)}
    for p, s in enum({**up_ind, **up_ccf}):
        joint[tuple(int(v) for v in sources(apply(s, up_mem)))] += p
    groups = {k: down_members(top, v[0]) for k, v in DOWN_GROUPS.items()}
    dn_ind, dn_ccf, dn_mem = split(top.blocks, groups, betas)
    R = {k: 0.0 for k in joint}
    states = list(enum({**dn_ind, **dn_ccf}))
    for k in joint:
        for p, s in states:
            s = apply(dict(s), dn_mem)
            if top.rack({**s, 'SA': k[0], 'SB': k[1]}, g):
                R[k] += p
    return sum(joint[k] * R[k] for k in joint)


def rack_availability(top, betas):
    groups = range(len(top.groups)) if top.key.startswith('DR') else [0]
    return min(availability(top, g, betas) for g in groups)


def betas_at(level, only=None):
    if level == 'independent':
        return {}
    i = LEVELS[level]
    allg = {**UP_GROUPS, **DOWN_GROUPS}
    return {g: v[i] for g, v in allg.items() if only is None or g == only}


def nines(a):
    return -math.log10(1 - a) if a < 1 else float('inf')


# ---------------------------------------------------------------- cooling plant
CHILLER = Block(3.87e-5 * HOURS, 24.0)   # INL 2020 CHL-FTR-NR, repair assumed
PUMP = Block(2.26e-6 * HOURS, 24.0)      # INL 2020 MDP-FTR-NR, repair assumed
BETA_ROTATING = (0.01, 0.0242, 0.10)     # INL 2020 ALL-MDP-FR-NR, CCCG 3
HEADER_RATES = (0.001, 0.01, 0.05)       # shared tank + headers, outages per year (sensitivity)


def two_of_three(blk, beta):
    q_ind = 1 - Block(blk.lam * (1 - beta), blk.r).A
    q_ccf = 1 - Block(blk.lam * beta, blk.r).A
    q_2oo3 = 3 * q_ind ** 2 * (1 - q_ind) + q_ind ** 3
    return 1 - (q_ccf + (1 - q_ccf) * q_2oo3)


def cooling():
    rows = []
    for level, beta in [('independent', 0.0), ('low', BETA_ROTATING[0]), ('base', BETA_ROTATING[1]), ('high', BETA_ROTATING[2])]:
        plant = two_of_three(CHILLER, beta) * two_of_three(PUMP, beta)
        for rate in HEADER_RATES:
            a = plant * Block(rate, 24.0).A
            rows.append(dict(beta_level=level, beta_rotating=beta, header_outages_per_year=rate,
                             chillers_pumps_availability=plant, cooling_availability=a, cooling_nines=nines(a)))
    return rows


# ---------------------------------------------------------------- generators on demand
# The availability model uses IEEE 493 standby-generator repair statistics, which say little about a
# set failing to start when it is needed. This demand check uses INL 2020 industry-average EDG data.
EDG_FTS = 2.22e-3        # per demand, EDG-FTS
EDG_FTLR = 3.31e-3       # per hour, EDG-FTLR (first hour of running)
RIDE_THROUGH_H = 20 / 60  # usable UPS battery time before the generators must carry the hall


def generator_demand(beta_util=UP_GROUPS['utility'][2], beta_gen=UP_GROUPS['generator'][2]):
    """Hall losses per year because fewer than two of three sets start and run through a dual-utility outage."""
    lam_u, r_u = UP['NA'].lam, UP['NA'].r
    f_dual = beta_util * lam_u + 2 * ((1 - beta_util) * lam_u) ** 2 * r_u / HOURS   # both feeds down, per year
    q = EDG_FTS + EDG_FTLR * r_u                                                    # one set fails on demand
    q_ind = 3 * ((1 - beta_gen) * q) ** 2
    q_ccf = beta_gen * q
    p_fail = q_ccf + q_ind
    loss_h = max(r_u - RIDE_THROUGH_H, 0)
    return dict(beta_utility=beta_util, beta_generator=beta_gen, dual_utility_outages_per_year=f_dual,
                set_failure_on_demand=q, p_fewer_than_two_sets_independent=q_ind, p_fewer_than_two_sets_ccf=q_ccf,
                hall_losses_per_year=f_dual * p_fail, downtime_min_per_year=f_dual * p_fail * loss_h * 60)


def main():
    summary, by_group = [], []
    for top in T.values():
        row = dict(topology=top.key, name=top.name)
        for level in LEVELS:
            a = rack_availability(top, betas_at(level))
            row[f'availability_{level}'] = a
            row[f'nines_{level}'] = nines(a)
            row[f'downtime_min_per_year_{level}'] = (1 - a) * HOURS * 60
        summary.append(row)
        u_ind = 1 - row['availability_independent']
        for g in {**UP_GROUPS, **DOWN_GROUPS}:
            a = rack_availability(top, betas_at('base', only=g))
            by_group.append(dict(topology=top.key, group=g, beta=betas_at('base')[g],
                                 nines_with_only_this_group=nines(a),
                                 added_downtime_min_per_year=((1 - a) - u_ind) * HOURS * 60))
    cool = cooling()
    base_cool = next(r for r in cool if r['beta_level'] == 'base' and r['header_outages_per_year'] == 0.01)
    for row in summary:
        row['powered_and_cooled_nines_base'] = nines(row['availability_base'] * base_cool['cooling_availability'])
    write('common_cause_summary.csv', summary)
    write('common_cause_by_group.csv', by_group)
    write('common_cause_cooling.csv', cool)
    demand = [generator_demand(bu, bg) for bu in (0.0, 0.10, 0.30) for bg in (0.0, 0.021, 0.05)]
    write('common_cause_generator_demand.csv', demand)
    write('common_cause_betas.csv', [dict(group=g, members=' '.join(v[0]) if g in UP_GROUPS else '/'.join(v[0]) + '*',
                                          beta_low=v[1], beta_base=v[2], beta_high=v[3], source=v[4])
                                     for g, v in {**UP_GROUPS, **DOWN_GROUPS}.items()]
                                    + [dict(group='chillers, primary pumps', members='CH01-03, PP01-03', beta_low=BETA_ROTATING[0],
                                            beta_base=BETA_ROTATING[1], beta_high=BETA_ROTATING[2],
                                            source='INL/EXT-21-62940 Rev.1 ALL-MDP-FR-NR alpha2+alpha3, CCCG 3')])
    for r in summary:
        print(f"{r['topology']:9s} nines independent {r['nines_independent']:.2f}  low {r['nines_low']:.2f}  "
              f"base {r['nines_base']:.2f}  high {r['nines_high']:.2f}  powered+cooled {r['powered_and_cooled_nines_base']:.2f}")
    for r in by_group:
        if r['topology'] == '2N':
            print(f"  2N only {r['group']:10s} beta {r['beta']:.3f}: {r['nines_with_only_this_group']:.2f} nines, +{r['added_downtime_min_per_year']:.3f} min/yr")
    for r in cool:
        print(r)
    for r in demand:
        print(r)


def write(name, rows):
    out.mkdir(parents=True, exist_ok=True)
    with (out / name).open('w', newline='') as f:
        w = csv.DictWriter(f, rows[0]); w.writeheader()
        for r in rows:
            w.writerow({k: round(v, 9) if isinstance(v, float) else v for k, v in r.items()})


if __name__ == '__main__':
    main()
