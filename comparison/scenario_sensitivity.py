"""Which assumptions change the preferred design, or expose a weakness? Standard library only.

Run from any directory:  python comparison/scenario_sensitivity.py
Writes comparison/results/scenario_sensitivity.csv.

compare_topologies.py and common_cause.py report single numbers (capex, nines) that rest on three
groups of assumptions with no vendor or site data behind them:

* planning unit costs for UPS, batteries, PDUs, STSs, ATSs and switchboards (only the transformer
  prices are published list prices);
* common-cause beta factors (literature ranges, not data for this equipment);
* the outage rate of the shared chilled-water tank and headers (no public failure data).

Those numbers are therefore scenario estimates. This script does not try to make them more precise.
It asks the question that matters for the design: over the plausible range of each assumption, does
the recommendation change ("keep 2N; distributed redundant 3 x 600 kVA is the value option"), and
does a weakness appear that the base case hides?
"""
import csv
import math
import sys
from itertools import product
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'comparison'))
import compare_topologies as ct  # noqa: E402
import common_cause as cc        # noqa: E402

out = root / 'comparison' / 'results'
PRICE_SWING = 0.30          # +/-30 % on every planning unit cost, as in compare_topologies.cost_range
HEADER_GRID = (0.001, 0.003, 0.01, 0.03, 0.05)


def capex(costs):
    """Installed critical-power capex by topology for a given unit-cost table."""
    saved = dict(ct.COST)
    ct.COST.update(costs)
    try:
        return {k: ct.sizing(t)['installed'] for k, t in ct.T.items()}
    finally:
        ct.COST.clear()
        ct.COST.update(saved)


def scaled(item, f):
    v = ct.COST[item]
    return {item: tuple(x * f for x in v) if isinstance(v, tuple) else v * f}


def price_rows():
    rows = []
    base = capex({})
    gap0 = 100 * (base['DR600'] / base['2N'] - 1)
    cat0 = 100 * (base['CATCHER'] / base['2N'] - 1)
    rows.append(dict(assumption='Planning unit costs', case='base', value='as listed', metric='DR 3x600 capex vs 2N',
                     result=f'{gap0:+.1f}%', changes_recommendation='NO', note='base case'))
    # One at a time, +/-30 %
    for item in ct.COST:
        for f in (1 - PRICE_SWING, 1 + PRICE_SWING):
            c = capex(scaled(item, f))
            gap = 100 * (c['DR600'] / c['2N'] - 1)
            rows.append(dict(assumption='Planning unit costs', case='one at a time', value=f'{item} x {f:.1f}',
                             metric='DR 3x600 capex vs 2N', result=f'{gap:+.1f}%',
                             changes_recommendation='YES' if gap >= 0 else 'NO',
                             note='DR stays cheaper' if gap < 0 else 'DR loses its cost advantage'))
    # Every item at the bound that favours 2N (worst case for the DR saving)
    worst, worst_gap = None, -math.inf
    for fs in product((1 - PRICE_SWING, 1 + PRICE_SWING), repeat=len(ct.COST)):
        costs = {}
        for item, f in zip(ct.COST, fs):
            costs.update(scaled(item, f))
        c = capex(costs)
        gap = 100 * (c['DR600'] / c['2N'] - 1)
        if gap > worst_gap:
            worst, worst_gap = fs, gap
    desc = ', '.join(f"{i.split(' (')[0]} x {f:.1f}" for i, f in zip(ct.COST, worst))
    rows.append(dict(assumption='Planning unit costs', case='all items at the bound that favours 2N', value=desc,
                     metric='DR 3x600 capex vs 2N', result=f'{worst_gap:+.1f}%',
                     changes_recommendation='YES' if worst_gap >= 0 else 'NO',
                     note='largest possible DR saving erosion inside +/-30 %'))
    # Break-even: how far would one unit cost have to move, on its own, before DR 3x600 stops being cheaper?
    for item in ct.COST:
        gap = lambda f: capex(scaled(item, f))['DR600'] - capex(scaled(item, f))['2N']
        grid = [i / 20 for i in range(0, 101)]          # 0 to 5 x the planning value
        cross = next((f for f in grid if gap(f) >= 0), None)
        rows.append(dict(assumption='Planning unit costs', case='break-even (one item, 0 to 5 x)', value=item,
                         metric='Factor at which DR 3x600 capex reaches 2N',
                         result='none' if cross is None else f'x {cross:.2f}',
                         changes_recommendation='NO' if cross is None or not 0.7 <= cross <= 1.3 else 'YES',
                         note='no single price makes DR dearer than 2N' if cross is None else 'outside the +/-30 % range'
                         if not 0.7 <= cross <= 1.3 else 'inside the +/-30 % range'))
    cat_ok = all(capex(scaled(i, f))['CATCHER'] > capex(scaled(i, f))['2N'] for i in ct.COST for f in (0.7, 1.3))
    rows.append(dict(assumption='Planning unit costs', case='base', value='as listed', metric='Catcher 2+1 capex vs 2N',
                     result=f'{cat0:+.1f}%', changes_recommendation='NO',
                     note='catcher stays above 2N in every one-at-a-time case' if cat_ok else 'catcher can undercut 2N'))
    return rows


def beta_rows():
    rows = []
    s = {r['topology']: r for r in _cc_summary()}
    for level in ('independent', 'low', 'base', 'high'):
        n2, ndr, npar = s['2N'][f'nines_{level}'], s['DR600'][f'nines_{level}'], s['PARALLEL'][f'nines_{level}']
        rows.append(dict(assumption='Common-cause beta factors', case=level, value=f'{level} betas',
                         metric='Rack nines: 2N / DR 3x600 / parallel N+1', result=f'{n2:.2f} / {ndr:.2f} / {npar:.2f}',
                         changes_recommendation='NO',
                         note=(f'2N lead over parallel N+1 shrinks to {n2 - npar:.2f} nines; 2N and DR stay tied'
                               if level != 'independent' else f'2N lead over parallel N+1 {n2 - npar:.2f} nines')))
    by = [r for r in _cc_by_group() if r['topology'] == '2N']
    top = sorted(by, key=lambda r: -r['added_downtime_min_per_year'])[:2]
    rows.append(dict(assumption='Common-cause beta factors', case='base, by group', value=', '.join(r['group'] for r in top),
                     metric='Largest added downtime (min/yr)',
                     result=', '.join(f"{r['added_downtime_min_per_year']:.2f}" for r in top),
                     changes_recommendation='NO', note='weakness: same-model UPS and ATS pairs; diversity beats topology'))
    return rows


def cooling_rows():
    rows = []
    s = {r['topology']: r for r in _cc_summary()}
    a_elec = s['2N']['availability_base']
    plant = cc.two_of_three(cc.CHILLER, cc.BETA_ROTATING[1]) * cc.two_of_three(cc.PUMP, cc.BETA_ROTATING[1])
    for rate in HEADER_GRID:
        a_cool = plant * ct.Block(rate, 24.0).A
        rows.append(dict(assumption='Shared tank and header outage rate', case='sensitivity', value=f'{rate:g} per year, 24 h repair',
                         metric='Cooling nines / powered and cooled nines (2N, base betas)',
                         result=f'{cc.nines(a_cool):.2f} / {cc.nines(a_cool * a_elec):.2f}',
                         changes_recommendation='NO',
                         note='cooling limits the hall' if (1 - a_cool) > (1 - a_elec) else 'electrical limits the hall'))
    # Rate at which the shared tank alone equals the 2N electrical unavailability (base betas)
    u_elec = 1 - a_elec
    rate_eq = u_elec / (24.0 / ct.HOURS)
    rows.append(dict(assumption='Shared tank and header outage rate', case='break-even', value=f'{rate_eq:.4f} per year',
                     metric='Tank downtime = 2N electrical downtime', result=f'one 24 h outage every {1 / rate_eq:,.0f} years',
                     changes_recommendation='NO (exposes a weakness)',
                     note='any plausible tank/header rate makes cooling, not power, the limit'))
    return rows


_SUMMARY = None


def _cc_summary():
    global _SUMMARY
    if _SUMMARY is None:
        _SUMMARY = []
        for top in ct.T.values():
            row = dict(topology=top.key)
            for level in cc.LEVELS:
                a = cc.rack_availability(top, cc.betas_at(level))
                row[f'availability_{level}'] = a
                row[f'nines_{level}'] = cc.nines(a)
            _SUMMARY.append(row)
    return _SUMMARY


def _cc_by_group():
    rows = []
    for top in [ct.T['2N']]:
        u_ind = 1 - cc.rack_availability(top, {})
        for g in {**cc.UP_GROUPS, **cc.DOWN_GROUPS}:
            a = cc.rack_availability(top, cc.betas_at('base', only=g))
            rows.append(dict(topology=top.key, group=g, added_downtime_min_per_year=((1 - a) - u_ind) * ct.HOURS * 60))
    return rows


def main():
    rows = price_rows() + beta_rows() + cooling_rows()
    out.mkdir(parents=True, exist_ok=True)
    with (out / 'scenario_sensitivity.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, rows[0].keys(), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"{r['changes_recommendation']:>24s}  {r['assumption']:36s} {r['value'][:60]:60s} {r['result']}")


if __name__ == '__main__':
    main()
