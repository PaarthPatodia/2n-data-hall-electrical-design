"""IEEE Std 1584-2018 arc-flash model (arcing current, incident energy, arc-flash boundary).

Standard library only. Implements equations 1-25 of IEEE 1584-2018 for 208 V - 15 kV, three-phase,
with Tables 1, 2, 3, 4, 5 and 7 (enclosure size correction). The coefficient tables were
transcribed from the standard as published in the MIT-licensed `arcflash` crate (Li-aung Yip,
https://crates.io/crates/arcflash, v0.1.1), which reproduces the Annex D worked examples; the
tests in tests/test_protection.py check this file against the same Annex D.1 (4.16 kV) and
D.2 (480 V) results.

Units: kV, kA, mm, ms in; J/cm2 and mm out. 1 cal/cm2 = 4.184 J/cm2.
"""
import math

V_LEVELS = (0.6, 2.7, 14.3)
CONFIGS = ('VCB', 'VCBB', 'HCB', 'VOA', 'HOA')

# Table 1: k1..k10 for intermediate arcing current, per (config, voltage level)
T1 = {
    ('VCB', 0.6): (-0.04287, 1.035, -0.083, 0, 0, -4.783e-09, 1.962e-06, -0.000229, 0.003141, 1.092),
    ('VCB', 2.7): (0.0065, 1.001, -0.024, -1.557e-12, 4.556e-10, -4.186e-08, 8.346e-07, 5.482e-05, -0.003191, 0.9729),
    ('VCB', 14.3): (0.005795, 1.015, -0.011, -1.557e-12, 4.556e-10, -4.186e-08, 8.346e-07, 5.482e-05, -0.003191, 0.9729),
    ('VCBB', 0.6): (-0.017432, 0.98, -0.05, 0, 0, -5.767e-09, 2.524e-06, -0.00034, 0.01187, 1.013),
    ('VCBB', 2.7): (0.002823, 0.995, -0.0125, 0, -9.204e-11, 2.901e-08, -3.262e-06, 0.0001569, -0.004003, 0.9825),
    ('VCBB', 14.3): (0.014827, 1.01, -0.01, 0, -9.204e-11, 2.901e-08, -3.262e-06, 0.0001569, -0.004003, 0.9825),
    ('HCB', 0.6): (0.054922, 0.988, -0.11, 0, 0, -5.382e-09, 2.316e-06, -0.000302, 0.0091, 0.9725),
    ('HCB', 2.7): (0.001011, 1.003, -0.0249, 0, 0, 4.859e-10, -1.814e-07, -9.128e-06, -0.0007, 0.9881),
    ('HCB', 14.3): (0.008693, 0.999, -0.02, 0, -5.043e-11, 2.233e-08, -3.046e-06, 0.000116, -0.001145, 0.9839),
    ('VOA', 0.6): (0.043785, 1.04, -0.18, 0, 0, -4.783e-09, 1.962e-06, -0.000229, 0.003141, 1.092),
    ('VOA', 2.7): (-0.02395, 1.006, -0.0188, -1.557e-12, 4.556e-10, -4.186e-08, 8.346e-07, 5.482e-05, -0.003191, 0.9729),
    ('VOA', 14.3): (0.005371, 1.0102, -0.029, -1.557e-12, 4.556e-10, -4.186e-08, 8.346e-07, 5.482e-05, -0.003191, 0.9729),
    ('HOA', 0.6): (0.111147, 1.008, -0.24, 0, 0, -3.895e-09, 1.641e-06, -0.000197, 0.002615, 1.1),
    ('HOA', 2.7): (0.000435, 1.006, -0.038, 0, 0, 7.859e-10, -1.914e-07, -9.128e-06, -0.0007, 0.9981),
    ('HOA', 14.3): (0.000904, 0.999, -0.02, 0, 0, 7.859e-10, -1.914e-07, -9.128e-06, -0.0007, 0.9981),
}
# Table 2: arcing current variation correction factor coefficients k1..k7
T2 = {
    'VCB': (0, -0.0000014269, 0.000083137, -0.0019382, 0.022366, -0.12645, 0.30226),
    'VCBB': (1.138e-06, -6.0287e-05, 0.0012758, -0.013778, 0.080217, -0.24066, 0.33524),
    'HCB': (0, -3.097e-06, 0.00016405, -0.0033609, 0.033308, -0.16182, 0.34627),
    'VOA': (9.5606e-07, -5.1543e-05, 0.0011161, -0.01242, 0.075125, -0.23584, 0.33696),
    'HOA': (0, -3.1555e-06, 0.0001682, -0.0034607, 0.034124, -0.1599, 0.34629),
}
# Tables 3, 4, 5: k1..k13 for intermediate incident energy at 600 V, 2,700 V and 14,300 V
T345 = {
    0.6: {
        'VCB': (0.753364, 0.566, 1.752636, 0, 0, -4.783e-09, 1.962e-06, -0.000229, 0.003141, 1.092, 0, -1.598, 0.957),
        'VCBB': (3.068459, 0.26, -0.098107, 0, 0, -5.767e-09, 2.524e-06, -0.00034, 0.01187, 1.013, -0.06, -1.809, 1.19),
        'HCB': (4.073745, 0.344, -0.370259, 0, 0, -5.382e-09, 2.316e-06, -0.000302, 0.0091, 0.9725, 0, -2.03, 1.036),
        'VOA': (0.679294, 0.746, 1.222636, 0, 0, -4.783e-09, 1.962e-06, -0.000229, 0.003141, 1.092, 0, -1.598, 0.997),
        'HOA': (3.470417, 0.465, -0.261863, 0, 0, -3.895e-09, 1.641e-06, -0.000197, 0.002615, 1.1, 0, -1.99, 1.04),
    },
    2.7: {
        'VCB': (2.40021, 0.165, 0.354202, -1.557e-12, 4.556e-10, -4.186e-08, 8.346e-07, 5.482e-05, -0.003191, 0.9729, 0, -1.569, 0.9778),
        'VCBB': (3.870592, 0.185, -0.736618, 0, -9.204e-11, 2.901e-08, -3.262e-06, 0.0001569, -0.004003, 0.9825, 0, -1.742, 1.09),
        'HCB': (3.486391, 0.177, -0.193101, 0, 0, 4.859e-10, -1.814e-07, -9.128e-06, -0.0007, 0.9881, 0.027, -1.723, 1.055),
        'VOA': (3.880724, 0.105, -1.906033, -1.557e-12, 4.556e-10, -4.186e-08, 8.346e-07, 5.482e-05, -0.003191, 0.9729, 0, -1.515, 1.115),
        'HOA': (3.616266, 0.149, -0.761561, 0, 0, 7.859e-10, -1.914e-07, -9.128e-06, -0.0007, 0.9981, 0, -1.639, 1.078),
    },
    14.3: {
        'VCB': (3.825917, 0.11, -0.999749, -1.557e-12, 4.556e-10, -4.186e-08, 8.346e-07, 5.482e-05, -0.003191, 0.9729, 0, -1.568, 0.99),
        'VCBB': (3.644309, 0.215, -0.585522, 0, -9.204e-11, 2.901e-08, -3.262e-06, 0.0001569, -0.004003, 0.9825, 0, -1.677, 1.06),
        'HCB': (3.044516, 0.125, 0.245106, 0, -5.043e-11, 2.233e-08, -3.046e-06, 0.000116, -0.001145, 0.9839, 0, -1.655, 1.084),
        'VOA': (3.405454, 0.12, -0.93245, -1.557e-12, 4.556e-10, -4.186e-08, 8.346e-07, 5.482e-05, -0.003191, 0.9729, 0, -1.534, 0.979),
        'HOA': (2.04049, 0.177, 1.005092, 0, 0, 7.859e-10, -1.914e-07, -9.128e-06, -0.0007, 0.9981, -0.05, -1.633, 1.151),
    },
}
# Table 7: enclosure size correction coefficients b1..b3
T7 = {
    ('typical', 'VCB'): (-0.000302, 0.03441, 0.4325), ('typical', 'VCBB'): (-0.0002976, 0.032, 0.479),
    ('typical', 'HCB'): (-0.0001923, 0.01935, 0.6899), ('shallow', 'VCB'): (0.002222, -0.02556, 0.6222),
    ('shallow', 'VCBB'): (-0.002778, 0.1194, -0.2778), ('shallow', 'HCB'): (-0.0005556, 0.03722, 0.4778),
}
# Tables 8 and 10: typical gap (mm), enclosure H x W x D (mm) and working distance (mm)
EQUIPMENT = {
    '15kV switchgear': dict(gap=152, h=1143, w=762, d=762, wd=914.4),
    'LV switchgear': dict(gap=32, h=508, w=508, d=508, wd=609.6),
    'LV panelboard': dict(gap=25, h=355.6, w=304.8, d=250, wd=457.2),
}


def _poly(coeffs, x):
    return sum(c * x ** p for c, p in zip(coeffs, range(len(coeffs) - 1, -1, -1)))


def var_cf(voc, config):
    """Arcing current variation correction factor (eq. 2 / Table 2)."""
    return _poly(T2[config], voc)


def enclosure_cf(voc, config, h, w, d):
    """Enclosure size correction factor CF (eqs. 11-15, Tables 6 and 7)."""
    if config in ('VOA', 'HOA'):
        return 1.0
    shallow = voc < 0.6 and h < 508 and w < 508 and d <= 203.2
    a, b = {'VCB': (4, 20), 'VCBB': (10, 24), 'HCB': (10, 22)}[config]
    mm_in = 0.03937

    def eq11(dim):
        return (660.4 + (dim - 660.4) * (voc + a) / b) / 25.4

    def side(dim, is_height):
        if dim < 508:
            return mm_in * dim if shallow else 20.0
        if dim <= 660.4:
            return mm_in * dim
        if dim <= 1244.6:
            return mm_in * dim if (is_height and config == 'VCB') else eq11(dim)
        return 49.0 if (is_height and config == 'VCB') else eq11(1244.6)

    ees = (side(w, False) + side(h, True)) / 2
    b1, b2, b3 = T7[('shallow' if shallow else 'typical', config)]
    x = b1 * ees ** 2 + b2 * ees + b3
    return 1 / x if shallow else x


def _iarc_int(config, vlev, ibf, gap):
    k = T1[(config, vlev)]
    x1 = k[0] + k[1] * math.log10(ibf) + k[2] * math.log10(gap)
    return 10 ** x1 * _poly(k[3:], ibf)


def _interp(voc, x600, x2700, x14300):
    """Eqs. 16-24: interpolate an intermediate value to the actual voltage (voc > 0.6 kV)."""
    x1 = (x2700 - x600) / 2.1 * (voc - 2.7) + x2700
    x2 = (x14300 - x2700) / 11.6 * (voc - 14.3) + x14300
    x3 = x1 * (2.7 - voc) / 2.1 + x2 * (voc - 0.6) / 2.1
    return x3 if voc <= 2.7 else x2


def _e_int(config, vlev, iarc, ibf, t_ms, gap, d, cf, iarc600=None):
    k = T345[vlev][config]
    x3n = k[2] * (iarc600 if iarc600 is not None else iarc)
    x3d = sum(c * ibf ** (7 - n) for n, c in enumerate(k[3:10]))     # k4 Ibf^7 + ... + k10 Ibf
    exponent = (k[0] + k[1] * math.log10(gap) + x3n / x3d + k[10] * math.log10(ibf) + k[12] * math.log10(iarc)
                + math.log10(1 / cf) + k[11] * math.log10(d))
    return 12.552 / 50 * t_ms * 10 ** exponent


def _afb_from_e(vlev, config, e, d):
    k12 = T345[vlev][config][11]
    f = e / d ** k12
    return (5.0208 / f) ** (1 / k12)


class Arc:
    """One arc-flash location: voltage (kV), bolted fault (kA), configuration and geometry."""

    def __init__(self, voc, ibf, config='VCB', gap=32, d=609.6, h=508, w=508, depth=508):
        if voc <= 0.6 and not 0.5 <= ibf <= 106:
            raise ValueError('IEEE 1584-2018 LV range is 0.5 to 106 kA')
        if voc > 0.6 and not 0.2 <= ibf <= 65:
            raise ValueError('IEEE 1584-2018 MV range is 0.2 to 65 kA')
        self.voc, self.ibf, self.config, self.gap, self.d = voc, ibf, config, gap, d
        self.cf = enclosure_cf(voc, config, h, w, depth)
        self.var_cf = var_cf(voc, config)

    def currents(self, reduced=False):
        """Return (I_arc final kA, dict of intermediate values)."""
        f = (1 - 0.5 * self.var_cf) if reduced else 1.0
        i600 = _iarc_int(self.config, 0.6, self.ibf, self.gap)
        if self.voc <= 0.6:
            v = self.voc
            full = 1 / math.sqrt((0.6 / v) ** 2 * (1 / i600 ** 2 - (0.36 - v ** 2) / (0.36 * self.ibf ** 2)))   # eq. 25
            return full * f, dict(i600=i600)
        i = {lv: _iarc_int(self.config, lv, self.ibf, self.gap) * f for lv in V_LEVELS}
        return _interp(self.voc, i[0.6], i[2.7], i[14.3]), dict(i600=i[0.6], i2700=i[2.7], i14300=i[14.3])

    def energy(self, t_ms, reduced=False):
        """Incident energy (J/cm2) and arc-flash boundary (mm) for an arc lasting t_ms."""
        iarc, inter = self.currents(reduced)
        if self.voc <= 0.6:
            # Eq. 6 uses I_arc_600 at full value, even in the reduced-current case.
            i600_full = _iarc_int(self.config, 0.6, self.ibf, self.gap)
            e = _e_int(self.config, 0.6, iarc, self.ibf, t_ms, self.gap, self.d, self.cf, iarc600=i600_full)
            return e, _afb_from_e(0.6, self.config, e, self.d)
        es = {lv: _e_int(self.config, lv, inter[{0.6: 'i600', 2.7: 'i2700', 14.3: 'i14300'}[lv]], self.ibf, t_ms,
                         self.gap, self.d, self.cf) for lv in V_LEVELS}
        afb = {lv: _afb_from_e(lv, self.config, es[lv], self.d) for lv in V_LEVELS}
        return (_interp(self.voc, es[0.6], es[2.7], es[14.3]), _interp(self.voc, afb[0.6], afb[2.7], afb[14.3]))


def cal(j_per_cm2):
    return j_per_cm2 / 4.184
