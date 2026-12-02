"""Regression tests for the Data Hall Project. Run from the project root: python -m pytest -q"""
import csv, subprocess, sys
from pathlib import Path
import pytest

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'design'))
import basis as b  # noqa: E402


def rows(path):
    with (root / path).open() as f:
        return list(csv.DictReader(f))


def test_basis_values():
    assert round(b.cooling, 1) == 617.7
    assert round(b.heat, 1) == 1270.6
    assert round(b.peak, 1) == 2012.9
    assert b.peak <= 2 * 1250          # two sets carry the recovery peak
    assert b.initial <= 1250           # one set carries the shed load after a trip


def test_simulation_and_trace_checks():
    subprocess.run([sys.executable, str(root / 'simulation/simulate.py')], check=True, capture_output=True)
    subprocess.run([sys.executable, str(root / 'simulation/check_cases.py')], check=True, capture_output=True)
    s = {r['case']: r for r in rows('simulation/summary.csv')}
    assert s['normal_N_plus_one']['first_unserved_IT_s'] == ''
    assert s['running_generator_trip']['first_thermal_shortfall_s'] == ''
    assert s['GA_fault_spare_unavailable']['first_unserved_IT_s'] == '1200'


@pytest.fixture(scope='module')
def study():
    pytest.importorskip('pandapower')
    subprocess.run([sys.executable, str(root / 'study/network_study.py')], check=True, capture_output=True)


def test_network_screens_pass(study):
    for name in ['load_flow_buses.csv', 'load_flow_branches.csv', 'fault_currents.csv']:
        assert not [r for r in rows('study/results/' + name) if r['check'] == 'FAIL'], name
    assert all(r['generator_check'] in ('', 'PASS') for r in rows('study/results/load_flow_summary.csv'))
    assert all(float(r['served_it_kw']) == 1000.0 for r in rows('study/results/load_flow_summary.csv'))


def test_hand_checks_match_pandapower(study):
    for r in rows('study/results/hand_checks.csv'):
        assert abs(float(r['iec_hand_vs_pandapower_percent'])) < 0.01
        assert float(r['iec_vs_ansi_percent']) >= 0       # IEC c-factor is never below the US E/Z result here


def test_fault_current_rises_with_source_strength(study):
    f = {(r['case'], r['bus']): float(r['iec_ikss_ka']) for r in rows('study/results/fault_currents.csv')}
    for bus in ['A_TX_480', 'A_MAIN_ATS_480', 'A_R01_415']:
        assert f[('utility_100MVA', bus)] < f[('utility_250MVA', bus)] < f[('utility_500MVA', bus)]
