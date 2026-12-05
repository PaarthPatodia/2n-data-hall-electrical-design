"""Regression tests for the generator load-acceptance screen and the common-cause reliability model.

Run from the project root: python -m pytest -q
"""
import csv, subprocess, sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]


def rows(path):
    with (root / path).open() as f:
        return list(csv.DictReader(f))


def run(script):
    subprocess.run([sys.executable, str(root / script)], check=True, capture_output=True)


def test_generator_load_acceptance():
    run('simulation/simulate.py')
    run('generator/load_acceptance.py')
    steps = rows('generator/results/load_steps.csv')
    fixes = rows('generator/results/sequence_fixes.csv')
    # No event overloads a set, and every normal-sequence step (pickup, walk-in, compressor starts,
    # charging) stays inside ISO 8528-5 G3 on two sets.
    assert not [s for s in steps if s['verdict'] == 'FAIL overload']
    normal = [s for s in steps if 'trip' not in s['event'] and 'defeated' not in s['event'] and 'retransfer' not in s['event']]
    assert normal and all(s['verdict'] == 'WITHIN G3 (screen)' for s in normal)
    # The running-set trip is the step that misses G3 with the current 100 ms shed...
    trips = [s for s in steps if s['event'].startswith('Running set trips')]
    assert len(trips) == 2 and all(s['verdict'] == 'OUTSIDE G3 (screen)' for s in trips)
    # ...and the proposed sequence brings every electrical step back inside G3.
    assert all(f['verdict'] in ('WITHIN G3 (screen)', 'VENDOR DATA') for f in fixes)
    # The Cat 0.6 pf curve and the x'd hand check agree within one point of dip on every step.
    for s in steps + fixes:
        if s['voltage_dip_percent']:
            assert abs(float(s['voltage_dip_percent']) - float(s['voltage_dip_xd_check_percent'])) < 1.0
    sens = {float(r['g3_step_percent']): r for r in rows('generator/results/g3_step_sensitivity.csv')}
    assert sens[25.0]['fixed_sequence_all_g3'] == 'True'


def test_common_cause_reduces_nines_and_reproduces_independent_case():
    run('comparison/compare_topologies.py')
    run('comparison/common_cause.py')
    base = {r['topology']: r for r in rows('comparison/results/summary.csv')}
    ccf = {r['topology']: r for r in rows('comparison/results/common_cause_summary.csv')}
    # With every beta at zero the model reproduces compare_topologies.py for the single-group topologies.
    for top in ['2N', 'CATCHER', 'PARALLEL']:
        assert abs(float(ccf[top]['nines_independent']) - float(base[top]['nines'])) < 1e-6
    for top, r in ccf.items():
        n = [float(r[f'nines_{k}']) for k in ('independent', 'low', 'base', 'high')]
        assert n == sorted(n, reverse=True), top
        assert float(r['powered_and_cooled_nines_base']) < float(r['nines_base'])
    # Common cause shrinks the 2N lead over parallel N+1 from almost four nines to about one.
    gap_ind = float(ccf['2N']['nines_independent']) - float(ccf['PARALLEL']['nines_independent'])
    gap_ccf = float(ccf['2N']['nines_base']) - float(ccf['PARALLEL']['nines_base'])
    assert gap_ind > 3.5 and 0.5 < gap_ccf < 1.5
    # Same-model UPS modules and main ATSs are the largest electrical common-cause contributors.
    g = sorted((r for r in rows('comparison/results/common_cause_by_group.csv') if r['topology'] == '2N'),
               key=lambda r: -float(r['added_downtime_min_per_year']))
    assert [r['group'] for r in g[:2]] == ['ups', 'main_ats']
