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


def test_topology_comparison():
    subprocess.run([sys.executable, str(root / 'comparison/compare_topologies.py')], check=True, capture_output=True)
    s = {r['topology']: r for r in rows('comparison/results/summary.csv')}
    o = {(r['topology'], r['case']): r for r in rows('comparison/results/outage_cases.csv')}
    # The comparison's battery model reproduces the main simulation for the current 2N design.
    assert o[('2N', 'GA_fault_spare_unavailable')]['first_unserved_IT_s'] == '1200'
    assert o[('2N', 'GA_fault_plus_UPS_A_lost')]['first_unserved_IT_s'] == '600'
    for top in s:
        for case in ['normal_N_plus_one', 'GA_fault_spare_to_GB', 'running_generator_trip']:
            assert o[(top, case)]['first_unserved_IT_s'] == '', (top, case)
    # A single shared output board is the parallel N+1 weak point; dual-path options stay far ahead.
    assert o[('PARALLEL', 'GA_fault_plus_UPS_A_lost')]['first_unserved_IT_s'] == '0'
    assert float(s['PARALLEL']['nines']) < float(s['2N']['nines']) - 3
    assert abs(float(s['DR']['nines']) - float(s['2N']['nines'])) < 0.1
    # No option exceeds a UPS rating after any single UPS failure.
    assert all(float(r['worst_single_failure_loading_percent']) <= 100 for r in s.values())
