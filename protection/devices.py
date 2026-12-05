"""Eaton protective-device models for the Data Hall Project coordination and arc flash studies.

Every number here is either published Eaton or Caterpillar data (source in the comment, full
references in design/sources.md) or is labelled ASSUMPTION. Curves are modelled as trip bands:
for a current I (amperes, at the device's own voltage) each device returns

    (t_min, t_max)   seconds; t_min = earliest it can trip, t_max = latest it will have cleared

with math.inf meaning "does not operate". Selectivity between two devices at a current I means
the upstream t_min is greater than the downstream t_max (bands do not touch).

Sources (numbers in brackets match design/sources.md "Protection references"):
  [P1] Eaton TD013172EN, Magnum PXR / PD-SB time-current curves (PXR 20/25/35 setting ranges and tolerances).
  [P2] Eaton MN013016EN, Magnum PXR breaker user manual, Table 1 (interrupting and short-time ratings).
  [P3] Eaton MN012007EN, Power Xpert Release trip units for Power Defense, PXR 25 tables 10.2.20 and 10.2.29.
  [P4] Eaton TD012065EN, Power Defense frame 3 curves, Figs. 16-17 (PXR instantaneous band 0.02-0.05 s; 7,200 A override).
  [P5] Eaton TD012064EN, Power Defense frame 2 curves, Fig. 66 (50 A fixed thermal, fixed magnetic) and Table 5.
  [P6] Eaton IA01200002E, Circuit breaker selective coordination tables (Jan 2024), Table 1.
  [P7] Eaton CA08104001E Tab 26 (May 2017): Magnum instantaneous total clearing 60-75 ms; ARMS about 40 ms.
  [P8] Eaton EDR-5000 manual IM02602007E: 51P pickup 0.02-40.00 In, t-multiplier 0.02-20, ANSI curves; 50P DEFT 0-300 s.
  [P9] IEEE C37.112 / Eaton TD013172EN IEEE extremely inverse constants: t = TD (28.2 / (M^2 - 1) + 0.1217).
"""
import math

INF = math.inf

# ---------------------------------------------------------------- Magnum PXR tolerances [P1]
LT_PICKUP = (1.045, 1.155)          # actual LT pickup is 110 % of Ir, +/-5 %
LT_TIME_TOL = 0.30                  # I2t long delay +0 / -30 %
SD_PICKUP_TOL = 0.05                # short delay pickup +/-5 %
INST_PICKUP_TOL = 0.10              # instantaneous +/-10 %
ARMS_PICKUP_TOL = 0.20              # maintenance mode reduction pickup +/-20 %


def sd_time_band(tsd):
    """Flat short-delay band from the PXR 25 tolerance table [P1]."""
    if tsd >= 0.2:
        return tsd * 0.8, tsd
    if tsd >= 0.16:
        return tsd * 0.7, tsd
    if tsd >= 0.1:
        return tsd * 0.6, tsd
    return tsd * 0.5, tsd * 1.2


# Instantaneous / maintenance-mode total clearing bands (s)
CLEAR = {
    'magnum_inst': (0.03, 0.075),   # [P7] standard instantaneous 60-75 ms total clearing
    'magnum_arms': (0.02, 0.040),   # [P7] maintenance mode about 40 ms
    'pd_inst': (0.02, 0.050),       # [P4] read from Fig. 16/17 band
    'pd_arms': (0.02, 0.050),       # ASSUMPTION: Power Defense ARMS band taken equal to its instantaneous band
}


class PXR:
    """Electronic LSI trip unit (Magnum PXR power breaker or Power Defense MCCB).

    In: rating plug / frame amperes. Ir: long-delay setting (A). tr: long-delay time at 6 x Ir (s), I2t.
    isd: short-delay pickup (x Ir). tsd: flat short-delay time (s). ii: instantaneous (x In) or None (OFF).
    override: fixed instantaneous override (A, Power Defense only, +/-15 %). arms: maintenance-mode
    pickup (x In) used only when maintenance mode is ON.
    """

    def __init__(self, tag, family, model, In, Ir, tr, isd, tsd, ii=None, override=None, arms=None,
                 kv=0.48, interrupting_ka=None, short_time_ka=None, source=''):
        self.tag, self.family, self.model = tag, family, model
        self.In, self.Ir, self.tr, self.isd, self.tsd = In, Ir, tr, isd, tsd
        self.ii, self.override, self.arms = ii, override, arms
        self.kv, self.interrupting_ka, self.short_time_ka, self.source = kv, interrupting_ka, short_time_ka, source

    def band(self, amps, maintenance=False):
        lo, hi = INF, INF
        sd = self.isd * self.Ir
        # long delay, I2t: t = tr (6 Ir / I)^2, plotted and applied only up to the short-delay pickup
        if LT_PICKUP[0] * self.Ir < amps < sd * (1 + SD_PICKUP_TOL):
            t = self.tr * (6 * self.Ir / amps) ** 2
            lo = min(lo, t * (1 - LT_TIME_TOL))
            if amps > LT_PICKUP[1] * self.Ir:
                hi = min(hi, t)
        # short delay, flat
        smin, smax = sd_time_band(self.tsd)
        if amps >= sd * (1 - SD_PICKUP_TOL):
            lo = min(lo, smin)
        if amps >= sd * (1 + SD_PICKUP_TOL):
            hi = min(hi, smax)
        inst = CLEAR['magnum_inst' if self.family == 'magnum' else 'pd_inst']
        if self.ii:
            pk = self.ii * self.In
            if amps >= pk * (1 - INST_PICKUP_TOL):
                lo = min(lo, inst[0])
            if amps >= pk * (1 + INST_PICKUP_TOL):
                hi = min(hi, inst[1])
        if self.override:
            if amps >= self.override * 0.85:
                lo = min(lo, CLEAR['pd_inst'][0])
            if amps >= self.override * 1.15:
                hi = min(hi, CLEAR['pd_inst'][1])
        if maintenance and self.arms:
            arms = CLEAR['magnum_arms' if self.family == 'magnum' else 'pd_arms']
            pk = self.arms * self.In
            if amps >= pk * (1 - ARMS_PICKUP_TOL):
                lo = min(lo, arms[0])
            if amps >= pk * (1 + ARMS_PICKUP_TOL):
                hi = min(hi, arms[1])
        return lo, hi

    def settings(self):
        return dict(device=self.tag, model=self.model, frame_or_plug_a=self.In, ltpu_ir_a=self.Ir,
                    lt_time_s_at_6x=self.tr, sd_pickup=f'{self.isd:g} x Ir = {self.isd * self.Ir:,.0f} A',
                    sd_time_s=self.tsd, instantaneous=('OFF' if not self.ii else f'{self.ii:g} x In = {self.ii * self.In:,.0f} A'),
                    override_a=self.override or '', maintenance_mode=(f'{self.arms:g} x In = {self.arms * self.In:,.0f} A' if self.arms else ''),
                    interrupting_ka=self.interrupting_ka or '', short_time_ka=self.short_time_ka or '')


class ThermalMagnetic:
    """Fixed thermal, fixed magnetic MCCB from a digitized Eaton curve.

    Points (amperes, seconds) were read from the published log-log figure; reading accuracy is
    about +/-10 % in current. Above the magnetic band the breaker clears in the instantaneous region.
    """

    def __init__(self, tag, model, rating, min_pts, max_pts, mag_min, mag_max, inst_clear, kv=0.415,
                 interrupting_ka=None, source=''):
        self.tag, self.model, self.rating, self.kv = tag, model, rating, kv
        self.min_pts, self.max_pts = min_pts, max_pts
        self.mag_min, self.mag_max, self.inst_clear = mag_min, mag_max, inst_clear
        self.interrupting_ka, self.source = interrupting_ka, source

    @staticmethod
    def _interp(pts, amps):
        if amps <= pts[0][0]:
            return INF
        for (i1, t1), (i2, t2) in zip(pts, pts[1:]):
            if i1 <= amps <= i2:
                f = math.log(amps / i1) / math.log(i2 / i1)
                return math.exp(math.log(t1) + f * (math.log(t2) - math.log(t1)))
        return pts[-1][1]

    def band(self, amps, maintenance=False):
        lo = self.inst_clear[0] if amps >= self.mag_min else self._interp(self.min_pts, amps)
        hi = self.inst_clear[1] if amps >= self.mag_max else self._interp(self.max_pts, amps)
        return lo, hi

    def settings(self):
        return dict(device=self.tag, model=self.model, frame_or_plug_a=self.rating, ltpu_ir_a=f'{self.rating} (fixed thermal)',
                    lt_time_s_at_6x='', sd_pickup='', sd_time_s='',
                    instantaneous=f'fixed magnetic {self.mag_min:,.0f}-{self.mag_max:,.0f} A band', override_a='',
                    maintenance_mode='', interrupting_ka=self.interrupting_ka or '', short_time_ka='')


class Relay51:
    """Eaton EDR-5000 phase overcurrent (51P inverse + 50P definite) tripping a 15 kV vacuum breaker.

    Currents are primary amperes at 13.8 kV. Curve: IEEE / ANSI extremely inverse [P9].
    """
    BREAKER_S = 0.083     # ASSUMPTION: 5-cycle 15 kV vacuum breaker interrupting time
    TOL = 0.05            # ASSUMPTION: +/-5 % relay timing tolerance band

    def __init__(self, tag, model, ct_primary, pickup_a, td, inst_a=None, inst_delay=0.0, kv=13.8, source=''):
        self.tag, self.model, self.ct, self.pickup, self.td = tag, model, ct_primary, pickup_a, td
        self.inst, self.inst_delay, self.kv, self.source = inst_a, inst_delay, kv, source

    def curve(self, amps):
        m = amps / self.pickup
        if m <= 1.0:
            return INF
        return self.td * (28.2 / (m ** 2 - 1) + 0.1217)

    def band(self, amps, maintenance=False):
        t = self.curve(amps)
        lo, hi = t * (1 - self.TOL), t * (1 + self.TOL) + self.BREAKER_S
        if self.inst and amps >= self.inst * 1.05:
            lo, hi = min(lo, self.inst_delay + 0.02), min(hi, self.inst_delay + 0.03 + self.BREAKER_S)
        return lo, hi

    def settings(self):
        return dict(device=self.tag, model=self.model, frame_or_plug_a=f'CT {self.ct}:5',
                    ltpu_ir_a=f'51P {self.pickup:.0f} A ({self.pickup / self.ct:.2f} In)',
                    lt_time_s_at_6x=f'ANSI EINV, TD {self.td:g}', sd_pickup='', sd_time_s='',
                    instantaneous=(f'50P {self.inst:,.0f} A, {self.inst_delay:g} s' if self.inst else 'OFF'),
                    override_a='', maintenance_mode='', interrupting_ka='', short_time_ka='')


# ---------------------------------------------------------------- published curve data
# [P5] Fig. 66, 50 A fixed thermal fixed magnetic, Power Defense frame 2 (3-pole). Digitized.
PD2_50A_MIN = [(49, 10000), (63, 1000), (92, 100), (183, 10), (420, 1.0), (567, 0.5)]
PD2_50A_MAX = [(59, 10000), (78, 1000), (132, 100), (346, 10), (790, 1.0), (1265, 0.3)]

# ---------------------------------------------------------------- transformer and generator data
# IEEE C57.109 through-fault (infrequent-fault, thermal) curve, Category III, multiples of rated current vs s.
TX_DAMAGE_PU = [(2.0, 1800), (3.0, 300), (4.75, 60), (6.3, 30), (11.3, 10), (25.0, 2)]

# Caterpillar D1250 GC, alternator E3875L4, 480 V (generator data sheet dated 2026-03-30).
GEN = dict(kva=1563.0, rated_a=1880.0, xdss=0.0726, xds=0.1539, tdss=0.018, tds=0.271, ta=0.026,
           sustained_pu=3.0)


def generator_current(t, sets=1):
    """Symmetrical RMS terminal fault current (A) of the D1250 GC sets at time t (s) after a bolted fault.

    Standard decrement: I(t) = (I'' - I') exp(-t/T''d) + (I' - I_sus) exp(-t/T'd) + I_sus, with the
    permanent-magnet excitation holding I_sus = 300 % of rated current (Cat data sheet).
    """
    g = GEN
    i2 = g['rated_a'] / g['xdss']
    i1 = g['rated_a'] / g['xds']
    isus = g['sustained_pu'] * g['rated_a']
    return sets * ((i2 - i1) * math.exp(-t / g['tdss']) + (i1 - isus) * math.exp(-t / g['tds']) + isus)


# Carrier 30RB210 single-point XL start, 460 V (30RB-27PD p.48): minimum circuit amps, maximum overcurrent
# protection and instantaneous current flow at start.
CHILLER = dict(mca_a=422.9, mocp_a=450, icf_a=630.9)

# Eaton 9395XC 1,250 kVA UPS: rated output current and inverter overload capability.
UPS = dict(rated_a=1504.0, inverter_limit_pu=1.5, inverter_limit_s=0.300)
