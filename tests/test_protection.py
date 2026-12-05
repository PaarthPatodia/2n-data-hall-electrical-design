"""Tests for the protection coordination, independent hand calculation and IEEE 1584 arc-flash study."""
import csv, subprocess, sys
from pathlib import Path
import pytest

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'protection'))
from ieee1584 import Arc, cal  # noqa: E402


def rows(path):
    with (root / path).open() as f:
        return list(csv.DictReader(f))


# IEEE 1584-2018 Annex D worked examples
def test_ieee1584_annex_d2_480v():
    a = Arc(0.48, 45, 'VCB', 32, 609.6, 610, 610, 254)
    assert a.currents()[0] == pytest.approx(28.793, abs=0.002)
    e, afb = a.energy(61.3)
    assert e == pytest.approx(11.585, abs=0.005) and afb == pytest.approx(1029, abs=1)
    assert a.currents(True)[0] == pytest.approx(25.244, abs=0.002)
    e, afb = a.energy(319, True)
    assert e == pytest.approx(53.156, abs=0.01) and afb == pytest.approx(2669, abs=1)


def test_ieee1584_annex_d1_4160v():
    a = Arc(4.16, 15, 'VCB', 104, 914.4, 1143, 762, 508)
    assert a.currents()[0] == pytest.approx(12.979, abs=0.002)
    e, afb = a.energy(197)
    assert e == pytest.approx(12.152, abs=0.005) and afb == pytest.approx(1606, abs=1)
    e, afb = a.energy(223, True)
    assert e == pytest.approx(13.343, abs=0.01) and afb == pytest.approx(1704, abs=1)


def test_independent_hand_calc():
    subprocess.run([sys.executable, str(root / 'study/hand_calc.py')], check=True, capture_output=True)
    for r in rows('study/results/independent_hand_calc.csv'):
        diff = abs(float(r['hand_iec_vs_pandapower_percent']))
        # Utility: same IEC method, should agree closely. Generator: pandapower applies K_G as an
        # admittance correction, the hand calc applies it to the generator impedance only (about 1 %).
        assert diff < (0.2 if r['case'].startswith('utility') else 1.5)
        if r['bus'] != 'A_UTILITY_13k8':
            assert 3.0 < float(r['iec_vs_ansi_percent']) < 10.0   # IEC c = 1.10 is above ANSI 1.0 pu


@pytest.fixture(scope='module')
def protection():
    subprocess.run([sys.executable, str(root / 'protection/coordination.py')], check=True, capture_output=True)
    subprocess.run([sys.executable, str(root / 'protection/arc_flash.py')], check=True, capture_output=True)


def test_interrupting_duty_and_checks(protection):
    assert all(r['check'] == 'PASS' for r in rows('protection/results/fault_duty.csv'))
    flags = [r['check'] for r in rows('protection/results/protection_checks.csv') if r['result'] != 'PASS']
    assert flags == ['GF-A short delay picks up on one set sustained current']


def test_selectivity_gaps_are_the_known_ones(protection):
    gaps = {(r['upstream'], r['downstream'], r['case']) for r in rows('protection/results/selectivity.csv')
            if r['result'] not in ('SELECTIVE', 'SAME SCOPE')}
    assert gaps == {
        ('PDU-P-A1', 'R01-A', 'utility, 500 MVA'),
        ('PDU-P-A1', 'R01-A', 'generator, 2 sets, first cycle'),
        ('QG1', 'GF-A', 'generator, 1 set, sustained 300 %'),
        ('QT', 'GF-A', 'generator, 1 set, sustained 300 %'),
        ('QG1', 'BYP-A', 'generator, 1 set, sustained 300 %'),
    }


def test_inverter_fed_faults(protection):
    inv = {r['device']: r for r in rows('protection/results/inverter_fault.csv')}
    assert inv['PDU-S-A1']['clears_within_300ms'] == 'YES'
    assert inv['R01-A']['clears_within_300ms'] == 'YES'
    assert inv['PDU-P-A1']['clears_within_300ms'] == 'NO'          # stated trade-off for inrush ride-through
    assert all(r['selective_with_ups_output'] == 'YES' for r in inv.values())


def test_arc_flash(protection):
    af = rows('protection/results/arc_flash.csv')
    key = {(r['location'], r['mode'], r['maintenance_mode']): float(r['incident_energy_cal_cm2']) for r in af}
    # Maintenance mode never raises incident energy and lowers it on the SWBD-A bus.
    for (loc, mode, m), e in key.items():
        if m == 'ON':
            assert e <= key[(loc, mode, 'OFF')] + 1e-9
    swbd = 'SWBD-A main bus (MAIN-ATS-A), 52-TA'
    assert key[(swbd, 'utility (500 and 100 MVA)', 'ON')] < 0.2 * key[(swbd, 'utility (500 and 100 MVA)', 'OFF')]
    # Only the 52-TA line side (cleared by the 13.8 kV relay) and the PDU secondary line side without
    # maintenance mode exceed 40 cal/cm2.
    over = {(r['location'], r['maintenance_mode']) for r in af if r['over_40_cal'] == 'YES'}
    assert over == {('TX-A secondary / 52-TA line side (cleared by 52-UA at 13.8 kV)', 'n/a'),
                    ('PDU A1 415 V secondary (line side of PDU-S-A1), cleared by PDU-P-A1', 'OFF')}
    assert cal(4.184) == 1.0


def test_chiller_breaker_matches_carrier_and_drawings(protection):
    chk = {r['check']: r for r in rows('protection/results/protection_checks.csv')}
    assert all(chk[c]['result'] == 'PASS' for c in chk if c.startswith('CH-A'))
    src = (root / 'drawings' / 'draw_cad.py').read_text()
    assert 'FUSE EACH SIDE' not in src and "('DH_FUSE', f'CH0" not in src


def test_scenario_sensitivity_keeps_recommendation():
    subprocess.run([sys.executable, str(root / 'comparison/scenario_sensitivity.py')], check=True, capture_output=True)
    sens = rows('comparison/results/scenario_sensitivity.csv')
    price = [float(r['result'].rstrip('%')) for r in sens if r['metric'] == 'DR 3x600 capex vs 2N']
    assert max(price) < 0                      # DR 3x600 stays cheaper than 2N in every price case
    assert not [r for r in sens if r['changes_recommendation'] == 'YES']
