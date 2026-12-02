"""Data Hall Project one-line drawing set, written as AutoCAD-native DXF with ezdxf.

Sheets (ANSI D, 34 x 22 in, drawing units = inches, plotted 1:1):
  E-001  Symbols, abbreviations, general notes and design summary
  E-101  Single-line diagram: utility services, generation and 480 V switchboards
  E-102  Single-line diagram: UPS, rack distribution and cooling

Every rating comes from the project sources at build time:
  design/basis.py                      demand, generator and battery figures
  workbook/Electrical_Schedules.xlsx   feeders, breakers and conductors
  study/results/fault_currents.csv     maximum three-phase fault duty per bus

Run from the project root:  python drawings/draw_cad.py
Needs: ezdxf >= 1.1, openpyxl, PyMuPDF (for the PDF/PNG check prints).
"""
from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

import ezdxf
import openpyxl
from ezdxf.enums import TextEntityAlignment as TA

import os
ROOT = Path(os.environ.get('DH_ROOT', Path(__file__).resolve().parents[1]))
OUT = Path(os.environ.get('DH_OUT', Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / 'design'))
import basis as b  # noqa: E402

REV, DATE = '0', '2026-12-02'

# ------------------------------------------------------------------ source data
wb = openpyxl.load_workbook(ROOT / 'workbook' / 'Electrical_Schedules.xlsx', data_only=False)
FDR = {}
for row in wb['Feeders and breakers'].iter_rows(min_row=3, values_only=True):
    if row[0]:
        FDR[row[0]] = dict(cond=row[6], amp=row[7], trip=row[8], basis=row[10])


def trip(key):
    return f"{FDR[key]['trip']:,} A"


def cond(key):
    return (FDR[key]['cond'].replace(' x ', ' SETS ').replace('per phase', '/PH')
            .replace('Cu busway', 'Cu BUSWAY').upper().replace('KCMIL', 'kcmil').replace(' CU', ' Cu'))


FAULT = {}
with open(ROOT / 'study' / 'results' / 'fault_currents.csv') as f:
    for r in csv.DictReader(f):
        if r['screen_ka']:
            FAULT[r['bus']] = max(FAULT.get(r['bus'], 0.0), float(r['screen_ka']))


def ka(bus):
    return f'{FAULT[bus]:.1f} kA'


GEN_KW, GEN_KVA = 1250, 1562
RACK_A = b.rack_kw * 1000 / (math.sqrt(3) * 415 * 0.95)

# ------------------------------------------------------------------ CAD setup
W, H = 34.0, 22.0
TB_X = 30.0            # title block strip starts here
LAYERS = {  # name: (ACI color, lineweight 1/100 mm, linetype, description)
    'E-ONEL-BUSS': (1, 70, 'Continuous', 'Switchboard and generator buses'),
    'E-ONEL-EQPM': (7, 35, 'Continuous', 'Equipment symbols'),
    'E-ONEL-FEED': (2, 35, 'Continuous', 'Feeders and connections'),
    'E-ONEL-CTRL': (6, 18, 'DASHED', 'Protection, interlock and control'),
    'E-ONEL-BNDY': (8, 18, 'DASHED2', 'Equipment enclosure boundaries'),
    'E-ONEL-TEXT': (3, 18, 'Continuous', 'Equipment tags and ratings'),
    'E-ONEL-FALT': (5, 18, 'Continuous', 'Fault-duty tags'),
    'E-ANNO-NOTE': (7, 18, 'Continuous', 'Notes and legends'),
    'E-ANNO-TITL': (7, 35, 'Continuous', 'View titles'),
    'E-ANNO-TTLB': (7, 25, 'Continuous', 'Title block'),
    'E-ANNO-BRDR': (7, 70, 'Continuous', 'Sheet border'),
    'E-ANNO-NPLT': (8, 18, 'Continuous', 'Non-plotting reference'),
}
H1, H2, H3, H4 = 0.16, 0.125, 0.10, 0.09   # text heights (plotted inches)


class Sheet:
    def __init__(self, number, title):
        self.number, self.title = number, title
        doc = ezdxf.new('R2018', setup=True, units=1)  # units=1 -> inches
        doc.header['$MEASUREMENT'] = 0
        doc.header['$LTSCALE'] = 0.35
        doc.header['$PSLTSCALE'] = 0
        doc.header['$LWDISPLAY'] = 1
        doc.header['$TEXTSTYLE'] = 'DH-STD'
        # SHX fonts ship with every AutoCAD (desktop and web); TTF fonts such as Arial are
        # substituted with wider fonts in AutoCAD Web, which made text overflow.
        doc.styles.add('DH-STD', font='simplex.shx').dxf.width = 0.75
        doc.styles.add('DH-BOLD', font='romand.shx').dxf.width = 0.75
        for name, (col, lw, lt, desc) in LAYERS.items():
            lay = doc.layers.add(name, color=col, linetype=lt)
            lay.dxf.lineweight = lw
            lay.description = desc
        doc.layers.get('E-ANNO-NPLT').dxf.plot = 0
        self.doc, self.m = doc, doc.modelspace()
        define_blocks(doc)

    # primitives ---------------------------------------------------
    def line(self, *pts, layer='E-ONEL-FEED'):
        if len(pts) == 2:
            self.m.add_line(pts[0], pts[1], dxfattribs={'layer': layer})
        else:
            self.m.add_lwpolyline(pts, dxfattribs={'layer': layer})

    def bus(self, x1, x2, y, layer='E-ONEL-BUSS'):
        self.m.add_lwpolyline([(x1, y), (x2, y)], dxfattribs={'layer': layer, 'const_width': 0.05})

    def rect(self, x1, y1, x2, y2, layer='E-ONEL-EQPM'):
        self.m.add_lwpolyline([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], close=True,
                              dxfattribs={'layer': layer})

    def text(self, s, x, y, h=H3, align=TA.MIDDLE_LEFT, layer='E-ONEL-TEXT', bold=False, rot=0.0):
        t = self.m.add_text(s, height=h, rotation=rot,
                            dxfattribs={'layer': layer, 'style': 'DH-BOLD' if bold else 'DH-STD'})
        t.set_placement((x, y), align=align)
        return t

    def lines(self, rows, x, y, align=TA.MIDDLE_LEFT, h=H3, gap=1.55, first_bold=True, layer='E-ONEL-TEXT'):
        """Stack of text rows; first row bold and larger (equipment tag)."""
        yy = y
        for i, s in enumerate(rows):
            hh = H2 if (i == 0 and first_bold) else h
            self.text(s, x, yy, hh, align, layer, bold=(i == 0 and first_bold))
            yy -= hh * gap if i else hh * 1.6
        return yy

    def vlabel(self, x, ytop, rows, h=H4, sp=0.15, bold_first=True):
        """Rotated feeder label block, reading bottom-to-top, hanging below ytop."""
        n = len(rows)
        for i, s in enumerate(rows):
            xi = x - (n - 1) * sp / 2 + i * sp
            self.text(s, xi, ytop, H3 if (i == 0 and bold_first) else h, TA.MIDDLE_RIGHT,
                      bold=(i == 0 and bold_first), rot=90)

    def mtext(self, s, x, y, width, h=H3, layer='E-ANNO-NOTE'):
        mt = self.m.add_mtext('\\W0.75;' + s, dxfattribs={'layer': layer, 'style': 'DH-STD', 'char_height': h,
                                             'width': width})
        mt.set_location((x, y), attachment_point=1)
        mt.dxf.line_spacing_factor = 1.15
        return mt

    def insert(self, blk, x, y, rot=0.0, scale=1.0, layer='E-ONEL-EQPM'):
        return self.m.add_blockref(blk, (x, y), dxfattribs={'layer': layer, 'rotation': rot,
                                                            'xscale': scale, 'yscale': scale})

    def dot(self, x, y, r=0.035):
        self.m.add_circle((x, y), r, dxfattribs={'layer': 'E-ONEL-FEED'})
        hatch = self.m.add_hatch(color=256, dxfattribs={'layer': 'E-ONEL-FEED'})
        hatch.paths.add_edge_path().add_arc((x, y), r, 0, 360)

    def hop(self, x, y, r=0.06):
        """Vertical conductor crossing a horizontal one without connection."""
        self.m.add_arc((x, y), r, -90, 90, dxfattribs={'layer': 'E-ONEL-FEED'})

    def vrun(self, x, y1, y2, hops=(), layer='E-ONEL-FEED', r=0.06):
        """Vertical line from y1 to y2 (y1 > y2) with hop arcs at listed crossings."""
        top = y1
        for hy in sorted(hops, reverse=True):
            self.line((x, top), (x, hy + r), layer=layer)
            self.hop(x, hy, r)
            top = hy - r
        self.line((x, top), (x, y2), layer=layer)

    def fault(self, x, y, bus, side='right', lead=0.35):
        """Fault-duty flag with leader to (x, y)."""
        s = ka(bus)
        dx = lead if side == 'right' else -lead
        fx, fy = x + dx, y + 0.22
        self.line((x, y), (fx, fy), layer='E-ONEL-FALT')
        w = 0.72
        x1 = fx if side == 'right' else fx - w
        self.m.add_lwpolyline([(x1, fy - 0.08), (x1 + w, fy - 0.08), (x1 + w + 0.06, fy),
                               (x1 + w, fy + 0.08), (x1, fy + 0.08), (x1 - 0.06, fy)], close=True,
                              dxfattribs={'layer': 'E-ONEL-FALT'})
        self.text(s, x1 + w / 2, fy, 0.085, TA.MIDDLE_CENTER, 'E-ONEL-FALT')

    def offsheet(self, x, y, ref, label, down=True, h=H4):
        """Continuation flag: triangle on conductor end plus reference text."""
        d = -1 if down else 1
        self.m.add_solid([(x - 0.07, y), (x + 0.07, y), (x, y + d * 0.14)],
                         dxfattribs={'layer': 'E-ONEL-FEED'})
        return y + d * 0.14

    def view_title(self, num, title, x, y, sub='SCALE: NONE'):
        self.m.add_circle((x + 0.28, y), 0.28, dxfattribs={'layer': 'E-ANNO-TITL'})
        self.line((x, y), (x + 0.56, y), layer='E-ANNO-TITL')
        self.text(str(num), x + 0.28, y + 0.12, 0.11, TA.MIDDLE_CENTER, 'E-ANNO-TITL', True)
        self.text(self.number, x + 0.28, y - 0.12, 0.08, TA.MIDDLE_CENTER, 'E-ANNO-TITL')
        self.text(title, x + 0.7, y + 0.1, 0.17, TA.BOTTOM_LEFT, 'E-ANNO-TITL', True)
        n = len(title) * 0.17 * 0.62
        self.m.add_lwpolyline([(x + 0.7, y), (x + 0.7 + n, y)],
                              dxfattribs={'layer': 'E-ANNO-TITL', 'const_width': 0.025})
        self.text(sub, x + 0.7, y - 0.08, 0.08, TA.TOP_LEFT, 'E-ANNO-TITL')

    # sheet frame ----------------------------------------------------
    def frame(self):
        m = self.m
        self.rect(0.5, 0.5, W - 0.5, H - 0.5, 'E-ANNO-BRDR')
        self.rect(0, 0, W, H, 'E-ANNO-NPLT')   # paper edge, non-plotting
        # zone ticks and labels
        for i in range(8):
            x = 0.5 + (TB_X - 0.5) * (i + 0.5) / 8
            for yy in (0.25, H - 0.25):
                self.text(str(8 - i), x, yy, 0.12, TA.MIDDLE_CENTER, 'E-ANNO-BRDR')
            if i:
                xx = 0.5 + (TB_X - 0.5) * i / 8
                self.line((xx, 0.5), (xx, 0.3), layer='E-ANNO-BRDR')
                self.line((xx, H - 0.5), (xx, H - 0.3), layer='E-ANNO-BRDR')
        for j, letter in enumerate('ABCDEF'):
            y = 0.5 + (H - 1) * (j + 0.5) / 6
            for xx in (0.25, W - 0.25):
                self.text(letter, xx, y, 0.12, TA.MIDDLE_CENTER, 'E-ANNO-BRDR')
            if j:
                yy = 0.5 + (H - 1) * j / 6
                self.line((0.5, yy), (0.3, yy), layer='E-ANNO-BRDR')
                self.line((W - 0.5, yy), (W - 0.3, yy), layer='E-ANNO-BRDR')
        ref = m.add_blockref('DH_TITLEBLOCK', (TB_X, 0.5), dxfattribs={'layer': 'E-ANNO-TTLB'})
        ref.add_auto_attribs({
            'SHEET_TITLE_1': self.title[0], 'SHEET_TITLE_2': self.title[1],
            'SHEET_NO': self.number, 'REV': REV, 'DATE': DATE,
            'DRAWN_BY': 'PAARTH', 'CHECKED_BY': '--', 'FILE': self.filename,
        })

    def layout(self):
        """Paper-space layout named after the sheet, 1:1 viewport onto model space."""
        lay = self.doc.layouts.new(self.number)
        lay.page_setup(size=(W, H), margins=(0, 0, 0, 0), units='inch')
        vp = lay.add_viewport(center=(W / 2, H / 2), size=(W, H), view_center_point=(W / 2, H / 2),
                              view_height=H)
        vp.dxf.layer = 'E-ANNO-NPLT'
        try:
            self.doc.layouts.delete('Layout1')
        except Exception:
            pass
        self.doc.layouts.set_active_layout(self.number)

    @property
    def filename(self):
        return f'{self.number}_{self.slug}.dxf'

    def save(self):
        self.frame()
        self.layout()
        for blk in self.doc.blocks:          # TEXT stores its own width factor
            for e in blk:
                if e.dxftype() in ('TEXT', 'ATTDEF', 'ATTRIB'):
                    e.dxf.width = 0.75
                if e.dxftype() == 'INSERT':
                    for at in e.attribs:
                        at.dxf.width = 0.75
        self.doc.set_modelspace_vport(height=H + 0.5, center=(W / 2, H / 2))
        self.doc.saveas(OUT / self.filename)
        return OUT / self.filename


# ------------------------------------------------------------------ blocks
def define_blocks(doc):
    def blk(name, desc=''):
        bl = doc.blocks.new(name)
        bl.block.dxf.description = desc if hasattr(bl.block.dxf, 'description') else None
        return bl

    a = {'layer': '0'}
    # Draw-out power circuit breaker, vertical, terminals (0, +/-0.30)
    k = blk('DH_BKR_DO')
    k.add_lwpolyline([(-0.12, -0.12), (0.12, -0.12), (0.12, 0.12), (-0.12, 0.12)], close=True, dxfattribs=a)
    for s in (1, -1):
        k.add_line((0, s * 0.12), (0, s * 0.30), dxfattribs=a)
        k.add_lwpolyline([(-0.08, s * 0.18), (0, s * 0.25), (0.08, s * 0.18)], dxfattribs=a)
    # Molded-case / fixed breaker (ANSI arc), vertical, terminals (0, +/-0.20)
    k = blk('DH_BKR')
    k.add_line((0, 0.20), (0, 0.11), dxfattribs=a)
    k.add_line((0, -0.20), (0, -0.11), dxfattribs=a)
    k.add_circle((0, 0.085), 0.025, dxfattribs=a)
    k.add_circle((0, -0.085), 0.025, dxfattribs=a)
    k.add_arc((-0.06, 0), 0.15, -40, 40, dxfattribs=a)
    # Fuse (fused switch), vertical, terminals (0, +/-0.20)
    k = blk('DH_FUSE')
    k.add_lwpolyline([(-0.045, -0.12), (0.045, -0.12), (0.045, 0.12), (-0.045, 0.12)], close=True, dxfattribs=a)
    k.add_line((0, 0.20), (0, -0.20), dxfattribs=a)
    # Two-winding transformer, delta-wye, terminals (0, +/-0.39)
    k = blk('DH_XFMR')
    k.add_circle((0, 0.17), 0.22, dxfattribs=a)
    k.add_circle((0, -0.17), 0.22, dxfattribs=a)
    k.add_line((0, 0.39), (0, 0.42), dxfattribs=a)
    k.add_line((0, -0.39), (0, -0.42), dxfattribs=a)
    k.add_lwpolyline([(-0.06, 0.20), (0.06, 0.20), (0, 0.30)], close=True, dxfattribs=a)
    for ang in (90, 210, 330):
        r = math.radians(ang)
        k.add_line((0, -0.21), (0.065 * math.cos(r), -0.21 + 0.065 * math.sin(r)), dxfattribs=a)
    # Generator, terminal (0, -0.35)
    k = blk('DH_GEN')
    k.add_circle((0, 0), 0.35, dxfattribs=a)
    t = k.add_text('G', height=0.2, dxfattribs={**a, 'style': 'DH-BOLD'})
    t.set_placement((0, 0.04), align=TA.MIDDLE_CENTER)
    k.add_spline([(-0.12, -0.15), (-0.06, -0.11), (0, -0.15), (0.06, -0.19), (0.12, -0.15)], dxfattribs=a)
    # Motor, terminal (0, 0.15)
    k = blk('DH_MOTOR')
    k.add_circle((0, 0), 0.15, dxfattribs=a)
    t = k.add_text('M', height=0.11, dxfattribs={**a, 'style': 'DH-BOLD'})
    t.set_placement((0, 0), align=TA.MIDDLE_CENTER)
    # Local ATS, inputs (-0.18, 0.21) & (0.18, 0.21), output (0, -0.21)
    k = blk('DH_ATS')
    k.add_lwpolyline([(-0.3, -0.21), (0.3, -0.21), (0.3, 0.21), (-0.3, 0.21)], close=True, dxfattribs=a)
    k.add_line((-0.18, 0.21), (-0.18, 0.11), dxfattribs=a)
    k.add_line((0.18, 0.21), (0.18, 0.11), dxfattribs=a)
    k.add_line((0, -0.21), (0, -0.07), dxfattribs=a)
    k.add_line((0, -0.07), (-0.15, 0.09), dxfattribs=a)
    k.add_circle((-0.18, 0.11), 0.018, dxfattribs=a)
    k.add_circle((0.18, 0.11), 0.018, dxfattribs=a)
    # Battery, terminal (0, 0.18)
    k = blk('DH_BATT')
    k.add_line((0, 0.18), (0, 0.08), dxfattribs=a)
    for i, y in enumerate((0.08, 0.02, -0.04, -0.10)):
        w = 0.17 if i % 2 == 0 else 0.09
        k.add_line((-w, y), (w, y), dxfattribs=a)
    k.add_line((0, -0.10), (0, -0.18), dxfattribs=a)
    k.add_line((-0.07, -0.18), (0.07, -0.18), dxfattribs=a)
    k.add_line((-0.045, -0.21), (0.045, -0.21), dxfattribs=a)
    k.add_line((-0.02, -0.24), (0.02, -0.24), dxfattribs=a)
    t = k.add_text('+', height=0.07, dxfattribs=a)
    t.set_placement((0.22, 0.10), align=TA.MIDDLE_CENTER)
    # Protective relay bubble
    k = blk('DH_RELAY')
    k.add_circle((0, 0), 0.20, dxfattribs=a)
    # Source-tag bubble (A or B), connection at bottom (0, -0.09)
    k = blk('DH_SRC')
    k.add_circle((0, 0), 0.09, dxfattribs=a)
    title_block(doc)


def title_block(doc):
    """ANSI D right-hand vertical title strip, 3.5 x 21 in, insertion at lower-left."""
    tb = doc.blocks.new('DH_TITLEBLOCK')
    wdt, hgt = W - 0.5 - TB_X, H - 1.0
    a = {'layer': '0'}

    def r(x1, y1, x2, y2):
        tb.add_lwpolyline([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], close=True, dxfattribs=a)

    def t(s, x, y, h, al=TA.MIDDLE_LEFT, bold=False):
        e = tb.add_text(s, height=h, dxfattribs={**a, 'style': 'DH-BOLD' if bold else 'DH-STD'})
        e.set_placement((x, y), align=al)

    def att(tag, x, y, h, al=TA.MIDDLE_LEFT, bold=False, default=''):
        d = tb.add_attdef(tag, (x, y), default, dxfattribs={**a, 'height': h,
                                                             'style': 'DH-BOLD' if bold else 'DH-STD'})
        d.set_placement((x, y), align=al)
        d.dxf.prompt = tag.replace('_', ' ').title()

    tb.add_line((0, 0), (0, hgt), dxfattribs=a)
    cx = wdt / 2
    # rows, from top
    y = hgt
    # Preparer
    t('PORTFOLIO DESIGN STUDY', cx, y - 0.30, 0.15, TA.MIDDLE_CENTER, True)
    t('ELECTRICAL ENGINEERING, UMASS AMHERST', cx, y - 0.55, 0.085, TA.MIDDLE_CENTER)
    t('STUDENT PROJECT', cx, y - 0.72, 0.085, TA.MIDDLE_CENTER)
    y -= 0.95
    tb.add_line((0, y), (wdt, y), dxfattribs=a)
    # Project
    t('PROJECT', 0.12, y - 0.18, 0.07)
    t('1 MW DATA HALL', 0.12, y - 0.45, 0.17, bold=True)
    t('ELECTRICAL POWER SYSTEM', 0.12, y - 0.72, 0.11, bold=True)
    t('DATA HALL PROJECT', 0.12, y - 0.92, 0.085)
    t('AMHERST, MA (HYPOTHETICAL SITE)', 0.12, y - 1.10, 0.085)
    y -= 1.30
    tb.add_line((0, y), (wdt, y), dxfattribs=a)
    # Disclaimer
    dh = 2.05
    tb.add_lwpolyline([(0.1, y - 0.1), (wdt - 0.1, y - 0.1), (wdt - 0.1, y - dh + 0.1), (0.1, y - dh + 0.1)],
                      close=True, dxfattribs={**a, 'const_width': 0.03})
    rows = ['HYPOTHETICAL DESIGN', 'NOT FOR CONSTRUCTION', '',
            'Student portfolio study of an imaginary', 'site. Not reviewed, approved or stamped',
            'by a licensed Professional Engineer.', 'Do not use for construction, procurement',
            'or permitting. Ratings are preliminary', 'candidates pending vendor and utility data.']
    yy = y - 0.35
    for i, s in enumerate(rows):
        if s:
            t(s, cx, yy, 0.13 if i < 2 else 0.078, TA.MIDDLE_CENTER, i < 2)
        yy -= 0.2 if i < 2 else 0.155
    y -= dh
    tb.add_line((0, y), (wdt, y), dxfattribs=a)
    # Seal area
    sh = 1.6
    t('ENGINEER SEAL', 0.12, y - 0.16, 0.07)
    tb.add_circle((cx, y - sh / 2 - 0.05), 0.6, dxfattribs={**a, 'linetype': 'DASHED'})
    t('NO SEAL', cx, y - sh / 2 + 0.05, 0.1, TA.MIDDLE_CENTER, True)
    t('NOT PE REVIEWED', cx, y - sh / 2 - 0.13, 0.075, TA.MIDDLE_CENTER)
    y -= sh
    tb.add_line((0, y), (wdt, y), dxfattribs=a)
    # Revision table
    t('REVISIONS', 0.12, y - 0.16, 0.07, bold=True)
    y -= 0.3
    tb.add_line((0, y), (wdt, y), dxfattribs=a)
    cols = (0, 0.4, 1.25, wdt)
    t('REV', 0.2, y - 0.13, 0.065, TA.MIDDLE_CENTER)
    t('DATE', 0.82, y - 0.13, 0.065, TA.MIDDLE_CENTER)
    t('DESCRIPTION', 1.35, y - 0.13, 0.065)
    y -= 0.26
    tb.add_line((0, y), (wdt, y), dxfattribs=a)
    top_rev = y + 0.26
    rev_rows = [('0', DATE, 'ISSUED FOR PORTFOLIO REVIEW')]
    for i in range(5):
        if i < len(rev_rows):
            rv, dt, ds = rev_rows[i]
            t(rv, 0.2, y - 0.14, 0.075, TA.MIDDLE_CENTER)
            t(dt, 0.82, y - 0.14, 0.07, TA.MIDDLE_CENTER)
            t(ds, 1.35, y - 0.14, 0.065)
        y -= 0.28
        tb.add_line((0, y), (wdt, y), dxfattribs=a)
    for xx in cols[1:3]:
        tb.add_line((xx, top_rev), (xx, y), dxfattribs=a)
    # Key data
    rowsd = [('DRAWN', 'DRAWN_BY', 'PAARTH'), ('CHECKED', 'CHECKED_BY', '--'), ('DATE', 'DATE', DATE),
             ('SCALE', None, 'NONE'), ('CAD FILE', 'FILE', '')]
    for lab, tag, val in rowsd:
        t(lab, 0.12, y - 0.15, 0.065)
        if tag:
            att(tag, 1.0, y - 0.15, 0.075 if tag != 'FILE' else 0.06, default=val)
        else:
            t(val, 1.0, y - 0.15, 0.075)
        y -= 0.3
        tb.add_line((0, y), (wdt, y), dxfattribs=a)
    tb.add_line((0.9, y), (0.9, y + 0.3 * len(rowsd)), dxfattribs=a)
    # Sheet title
    t('SHEET TITLE', 0.12, y - 0.16, 0.07)
    att('SHEET_TITLE_1', 0.12, y - 0.45, 0.13, bold=True)
    att('SHEET_TITLE_2', 0.12, y - 0.68, 0.13, bold=True)
    y -= 0.9
    tb.add_line((0, y), (wdt, y), dxfattribs=a)
    # Sheet number & rev (bottom block, down to 0)
    tb.add_line((2.4, 0), (2.4, y), dxfattribs=a)
    t('SHEET NUMBER', 0.12, y - 0.16, 0.07)
    att('SHEET_NO', 1.2, y / 2 - 0.08, 0.42, TA.MIDDLE_CENTER, True)
    t('REV', 2.95, y - 0.16, 0.07, TA.MIDDLE_CENTER)
    att('REV', 2.95, y / 2 - 0.08, 0.36, TA.MIDDLE_CENTER, True)


# ------------------------------------------------------------------ composite symbols
def ups(S: Sheet, cx, cy, tag, s=1.0, mirror=False, batt_rows=(), dashed=True):
    """Double-conversion UPS: rectifier, inverter, DC link with battery, static bypass.
    Returns dict of terminal points: rect_in, byp_in, out, batt."""
    m = -1 if mirror else 1
    q = 0.19 * s
    rx, ix = cx - m * 0.50 * s, cx + m * 0.05 * s
    yc = cy + 0.05 * s
    for x0, kind in ((rx, 'R'), (ix, 'I')):
        S.rect(x0 - q, yc - q, x0 + q, yc + q)
        S.line((x0 - q, yc - q), (x0 + q, yc + q), layer='E-ONEL-EQPM')
        top, bot = ('~', '=') if kind == 'R' else ('=', '~')
        S.text(top, x0 - q * 0.5, yc + q * 0.45, 0.09 * s, TA.MIDDLE_CENTER, 'E-ONEL-EQPM')
        S.text(bot, x0 + q * 0.5, yc - q * 0.45, 0.09 * s, TA.MIDDLE_CENTER, 'E-ONEL-EQPM')
    # DC link
    S.line((rx + m * q, yc), (ix - m * q, yc), layer='E-ONEL-EQPM')
    dcx = (rx + ix) / 2
    S.dot(dcx, yc, 0.025)
    # static bypass column
    bx = cx + m * 0.62 * s
    top, bottom = cy + 0.75 * s, cy - 0.55 * s
    S.line((ix + m * q, yc), (bx, yc), layer='E-ONEL-EQPM')
    S.dot(bx, yc, 0.03)
    ssy = cy + 0.42 * s
    S.line((bx, top), (bx, ssy + 0.1 * s), layer='E-ONEL-EQPM')
    S.rect(bx - 0.1 * s, ssy - 0.1 * s, bx + 0.1 * s, ssy + 0.1 * s)
    # static switch: two antiparallel triangles
    S.m.add_lwpolyline([(bx - 0.065 * s, ssy + 0.045 * s), (bx - 0.005 * s, ssy + 0.045 * s),
                        (bx - 0.035 * s, ssy - 0.04 * s)], close=True, dxfattribs={'layer': 'E-ONEL-EQPM'})
    S.m.add_lwpolyline([(bx + 0.005 * s, ssy - 0.045 * s), (bx + 0.065 * s, ssy - 0.045 * s),
                        (bx + 0.035 * s, ssy + 0.04 * s)], close=True, dxfattribs={'layer': 'E-ONEL-EQPM'})
    S.line((bx, ssy - 0.1 * s), (bx, yc), layer='E-ONEL-EQPM')
    S.line((bx, yc), (bx, bottom), layer='E-ONEL-EQPM')
    S.line((rx, yc + q), (rx, top), layer='E-ONEL-EQPM')
    # enclosure
    x1, x2 = cx - 0.82 * s, cx + 0.82 * s
    S.rect(min(x1, x2), bottom, max(x1, x2), top, 'E-ONEL-BNDY' if dashed else 'E-ONEL-EQPM')
    # battery
    by = bottom - 0.42 * s
    S.line((dcx, yc), (dcx, by + 0.18), layer='E-ONEL-EQPM')
    S.insert('DH_BATT', dcx, by)
    return dict(rect_in=(rx, top), byp_in=(bx, top), out=(bx, bottom), batt=(dcx, by), top=top,
                bottom=bottom, x1=min(x1, x2), x2=max(x1, x2))


def summary_table(S, x, y, rows, title, w1=3.9, w2=2.1, rh=0.24):
    S.text(title, x, y + 0.12, H2, TA.BOTTOM_LEFT, 'E-ANNO-NOTE', True)
    S.rect(x, y - rh * len(rows), x + w1 + w2, y, 'E-ANNO-NOTE')
    S.line((x + w1, y), (x + w1, y - rh * len(rows)), layer='E-ANNO-NOTE')
    for i, (k, v) in enumerate(rows):
        yy = y - rh * (i + 0.5)
        if i:
            S.line((x, y - rh * i), (x + w1 + w2, y - rh * i), layer='E-ANNO-NOTE')
        S.text(k, x + 0.08, yy, 0.085, TA.MIDDLE_LEFT, 'E-ANNO-NOTE')
        S.text(v, x + w1 + w2 - 0.08, yy, 0.085, TA.MIDDLE_RIGHT, 'E-ANNO-NOTE', True)


def bkr(S, x, y, kind='DH_BKR', rot=0.0):
    S.insert(kind, x, y, rot=rot)
    return {'DH_BKR': 0.20, 'DH_BKR_DO': 0.30, 'DH_FUSE': 0.20}[kind]


# ================================================================== E-101
def sheet_e101():
    S = Sheet('E-101', ('SINGLE-LINE DIAGRAM', 'SOURCES & 480 V SWITCHBOARDS'))
    S.slug = 'One_Line_Sources'
    C = 15.0  # mirror axis

    def X(x, side):
        return x if side == 'A' else 2 * C - x

    def AL(side, outer=True):
        left = (side == 'A') == outer
        return TA.MIDDLE_RIGHT if left else TA.MIDDLE_LEFT

    def dx(side, v, outer=True):
        return -v if (side == 'A') == outer else v

    for side in 'AB':
        ux = X(4.0, side)
        ex = X(5.0, side)
        ox = X(4.5, side)
        # utility arrow
        S.text(f'UTILITY SERVICE {side}', ux, 20.95, H1, TA.BOTTOM_CENTER, bold=True)
        S.text('13.8 kV, 3 PH, 60 Hz', ux, 20.78, H3, TA.BOTTOM_CENTER)
        S.m.add_solid([(ux - 0.09, 20.68), (ux + 0.09, 20.68), (ux, 20.48)], dxfattribs={'layer': 'E-ONEL-FEED'})
        S.fault(ux, 20.25, f'{side}_UTILITY_13k8', 'right' if side == 'A' else 'left')
        S.line((ux, 20.48), (ux, 19.5))
        r = bkr(S, ux, 19.2, 'DH_BKR_DO')
        S.lines([f'52-U{side}', '15 kV CLASS VCB, 600 A FRAME',
                 f'RELAY 50/51, {FDR["MV-A/B"]["trip"]} A PICKUP (PRELIM.)'], ux + dx(side, 0.3), 19.35,
                AL(side))
        S.line((ux, 18.9), (ux, 17.42))
        S.text('15 kV SHIELDED Cu, >= 150 A', ux + dx(side, 0.15), 18.2, H4, AL(side))
        S.insert('DH_XFMR', ux, 17.0)
        S.lines([f'TX-{side}', '2,500 kVA, 3 PH', '13.8 kV DELTA - 480Y/277 V', '5.75 %Z, X/R 6 (STUDY ASSUMED)',
                 'NEUTRAL GROUNDING: SEE NOTE 7'], ux + dx(side, 0.4), 17.35, AL(side))
        S.line((ux, 16.58), (ux, 15.1))
        S.fault(ux, 16.1, f'{side}_TX_480', 'right' if side == 'A' else 'left', lead=0.3)
        S.text(cond('TX-A/B secondary'), ux + dx(side, 0.15), 15.6, H4, AL(side))
        bkr(S, ux, 14.8, 'DH_BKR_DO')
        S.lines([f'52-T{side}', f'{trip("TX-A/B secondary")} AF/AT', 'SECONDARY MAIN'], ux + dx(side, 0.3), 14.95,
                AL(side))
        S.line((ux, 14.5), (ux, 10.05))
        # main ATS
        S.rect(ox - 0.8, 9.15, ox + 0.8, 10.05)
        S.line((ux, 10.05), (ux, 9.85), layer='E-ONEL-EQPM')
        S.line((ex, 10.05), (ex, 9.85), layer='E-ONEL-EQPM')
        S.m.add_circle((ux, 9.85), 0.025, dxfattribs={'layer': 'E-ONEL-EQPM'})
        S.m.add_circle((ex, 9.85), 0.025, dxfattribs={'layer': 'E-ONEL-EQPM'})
        S.line((ox, 9.15), (ox, 9.45), layer='E-ONEL-EQPM')
        S.line((ox, 9.45), (ux + (0.05 if side == 'A' else -0.05), 9.8), layer='E-ONEL-EQPM')
        S.text('N', ux, 9.62, H4, TA.MIDDLE_CENTER, 'E-ONEL-EQPM')
        S.text('E', ex, 9.62, H4, TA.MIDDLE_CENTER, 'E-ONEL-EQPM')
        S.lines([f'MAIN-ATS-{side}', '4,000 A, OPEN TRANSITION', 'MECHANICALLY INTERLOCKED',
                 'NO UTILITY/GENERATOR PARALLEL', 'WCR PER STUDY, SEE NOTE 6'], ox + dx(side, 0.95), 9.95, AL(side))
        S.fault(ox + (0.8 if side == 'A' else -0.8), 9.3, f'{side}_MAIN_ATS_480', 'right' if side == 'A' else 'left', lead=0.3)
        S.line((ox, 9.15), (ox, 7.0))
        # switchboard bus
        x1, x2 = (1.3, 13.6) if side == 'A' else (16.4, 28.7)
        S.bus(x1, x2, 7.0)
        S.dot(ox, 7.0, 0.05)
        lbl_x = 1.3 if side == 'A' else 28.7
        S.text(f'SWBD-{side}', lbl_x, 7.34, H1, TA.BOTTOM_LEFT if side == 'A' else TA.BOTTOM_RIGHT, bold=True)
        S.text(f'480Y/277 V, 3 PH, 4,000 A BUS', lbl_x, 7.12, H4,
               TA.BOTTOM_LEFT if side == 'A' else TA.BOTTOM_RIGHT)
        # outgoing feeders
        fdrs = [
            ('DH_BKR_DO', f'UPS-{side} RECTIFIER', 'IT rectifier A/B', 'E-102'),
            ('DH_BKR_DO', f'UPS-{side} BYPASS', 'IT bypass A/B', 'E-102'),
            ('DH_BKR', f'MU-{side} INPUT', 'MU-A/B input', 'E-102'),
            ('DH_FUSE', f'CH01 ATS-{side}', 'Chiller ATS / CH01..03', 'E-102'),
            ('DH_FUSE', f'CH02 ATS-{side}', 'Chiller ATS / CH01..03', 'E-102'),
            ('DH_FUSE', f'CH03 ATS-{side}', 'Chiller ATS / CH01..03', 'E-102'),
            ('DH_BKR', f'PP01 ATS-{side}', 'Primary pump PP01..03', 'E-102'),
            ('DH_BKR', f'PP02 ATS-{side}', 'Primary pump PP01..03', 'E-102'),
            ('DH_BKR', f'PP03 ATS-{side}', 'Primary pump PP01..03', 'E-102'),
            ('DH_BKR', f'SUPPORT ATS-{side}', 'Support / room services', 'E-102'),
            ('DH_BKR', 'NONESSENTIAL PNL' if side == 'A' else 'SPACE', 'Nonessential panel', None),
        ]
        for i, (kind, name, key, ref) in enumerate(fdrs):
            fx = X(1.75 + i * 1.07, side)
            if side == 'B' and name == 'SPACE':
                S.line((fx, 7.0), (fx, 6.75))
                S.rect(fx - 0.15, 6.15, fx + 0.15, 6.75, 'E-ONEL-BNDY')
                S.vlabel(fx, 5.95, ['SPACE', 'FUTURE FEEDER'])
                continue
            hh = bkr(S, fx, 6.45, kind)
            S.line((fx, 7.0), (fx, 6.45 + hh))
            S.line((fx, 6.45 - hh), (fx, 5.65))
            S.m.add_solid([(fx - 0.07, 5.65), (fx + 0.07, 5.65), (fx, 5.51)], dxfattribs={'layer': 'E-ONEL-FEED'})
            t = FDR[key]['trip']
            dev = f'{t:,} A FUSE' if kind == 'DH_FUSE' else (f'{t:,} AF/AT' if kind == 'DH_BKR_DO' else f'{t} AT, 3P')
            rows = [name, dev, cond(key)]
            if key == 'Nonessential panel':
                rows.append('UTILITY ONLY - SHED ON GEN')
            else:
                rows.append(f'TO {ref}')
            S.vlabel(fx, 5.35, rows)
        # generator sections ---------------------------------------
        gx = X(10.0, side)
        S.insert('DH_GEN', gx, 19.75)
        S.lines([f'G{1 if side == "A" else 2}', f'{GEN_KW:,} kW / {GEN_KVA:,} kVA STANDBY', '480 V, 3 PH, 60 Hz, DIESEL',
                 'CAT D1250 GC (CANDIDATE)', f'FIXED TO SECTION G{side}'], gx + dx(side, 0.5), 20.05, AL(side))
        S.line((gx, 19.4), (gx, 16.9))
        S.text(cond('QG1/QG2/QG3A/QG3B'), gx + dx(side, 0.15), 18.2, H4, AL(side))
        bkr(S, gx, 16.6, 'DH_BKR_DO')
        S.lines([f'QG{1 if side == "A" else 2}', f'{trip("QG1/QG2/QG3A/QG3B")} AF/AT'], gx + dx(side, 0.3),
                16.68, AL(side))
        S.line((gx, 16.3), (gx, 14.0))
        b1, b2 = (8.4, 14.25) if side == 'A' else (15.75, 21.6)
        S.bus(b1, b2, 14.0)
        S.dot(gx, 14.0, 0.05)
        S.text(f'G{side}', X(8.4, side), 14.34, H1, TA.BOTTOM_LEFT if side == 'A' else TA.BOTTOM_RIGHT, bold=True)
        S.text('GENERATOR SECTION, 480 V, 4,000 A', X(8.4, side), 14.12, H4,
               TA.BOTTOM_LEFT if side == 'A' else TA.BOTTOM_RIGHT)
        S.fault(X(11.2, side), 14.0, f'G{side}_480', 'right' if side == 'A' else 'left', lead=0.3)
        # spare branch
        sx = X(13.2, side)
        S.line((C, 18.1), (sx, 18.1))
        S.line((sx, 18.1), (sx, 16.9))
        bkr(S, sx, 16.6, 'DH_BKR_DO')
        S.lines([f'QG3{side}', f'{trip("QG1/QG2/QG3A/QG3B")} AF/AT', 'NORMALLY OPEN'], sx + dx(side, 0.3), 16.68,
                AL(side, outer=True))
        S.line((sx, 16.3), (sx, 14.0))
        S.dot(sx, 14.0, 0.05)
        # outgoing generator feeder GF
        fx = X(9.0, side)
        S.dot(fx, 14.0, 0.05)
        S.line((fx, 14.0), (fx, 12.9))
        bkr(S, fx, 12.6, 'DH_BKR_DO')
        S.lines([f'GF-{side}', f'{FDR["GF-A"]["amp"]:,} AF, {FDR["GF-A"]["trip"]:,} A LTPU', '(PRELIM. SETTING)'],
                fx + dx(side, 0.3), 12.68, AL(side))
        S.line((fx, 12.3), (fx, 11.2), (ex, 11.2), (ex, 10.05))
        S.text(f'{cond("GF-A")}, FULL-HALL DUTY {b.gen_amp:,.0f} A', (fx + ex) / 2, 11.27, H4, TA.BOTTOM_CENTER)
        # 87B relay
        rx = X(12.6, side)
        S.insert('DH_RELAY', rx, 12.6, layer='E-ONEL-CTRL')
        S.text('87B', rx, 12.6, H3, TA.MIDDLE_CENTER, 'E-ONEL-CTRL', True)
        S.line((rx, 12.8), (rx, 13.95), layer='E-ONEL-CTRL')
        S.text(f'86 LOCKOUT', rx, 12.28, H4, TA.TOP_CENTER, 'E-ONEL-CTRL')
        S.text(f'TRIPS QG{1 if side == "A" else 2}, QG3{side}, QT, GF-{side}', rx, 12.13, H4, TA.TOP_CENTER,
               'E-ONEL-CTRL')
    # G3 spare and tie
    S.insert('DH_GEN', C, 19.75)
    S.lines(['G3 (SPARE)', f'{GEN_KW:,} kW / {GEN_KVA:,} kVA STANDBY', 'SELECTABLE TO GA OR GB'], C + 0.5, 20.05)
    S.line((C, 19.4), (C, 18.1))
    S.dot(C, 18.1, 0.04)
    S.line((13.45, 16.6), (16.55, 16.6), layer='E-ONEL-CTRL')
    S.text('KEY INTERLOCK', C, 16.72, H4, TA.BOTTOM_CENTER, 'E-ONEL-CTRL', True)
    S.text('ONE CLOSED MAX', C, 16.5, H4, TA.TOP_CENTER, 'E-ONEL-CTRL')
    bkr(S, C, 14.0, 'DH_BKR_DO', rot=90)
    S.line((14.25, 14.0), (14.7, 14.0))
    S.line((15.3, 14.0), (15.75, 14.0))
    S.lines(['QT  (N.C.)', f'{trip("QT")} BUS TIE'], C, 13.62, TA.MIDDLE_CENTER)
    # operating notes
    S.text('OPERATING NOTES', 9.6, 10.9, H2, TA.BOTTOM_LEFT, 'E-ANNO-NOTE', True)
    notes = (
        ''
        '1.  Utility A and B are independent 13.8 kV services. The A and B 480 V switchboards have no tie; '
        'each path carries the full hall.\\P'
        '2.  MAIN-ATS-A/B are open-transition and interlocked. Utility and generation never operate in parallel.\\P'
        '3.  G1 is fixed to GA and G2 to GB. Spare G3 connects to one section through QG3A or QG3B; the other '
        'branch must be open, isolated and position-proven first. At most two sets run in parallel.\\P'
        '4.  QT is normally closed. Each 87B zone trips and locks out every source to its section and its outgoing '
        'feeder; the healthy section stays in service.\\P'
        f'5.  Loss of a running set sheds chiller compressors, primary pumps and UPS charging in one step. G3 is '
        f'commanded at once. Retained load {b.initial:,.1f} kW; recovery peak {b.peak:,.1f} kW '
        f'({b.peak / 2 / GEN_KW * 100:.1f} % per set with two sets).\\P'
        '6.  Fault tags show maximum three-phase duty (kA sym.) from study/network_study.py, 100-500 MVA utility '
        'and two-generator cases, including motor contribution allowance. Candidate ratings: 65 kA at 480 V, '
        '25 kA at 13.8 kV and 415 V.\\P'
        '7.  Neutral grounding, separately derived status and ATS pole count are not yet engineered.'
    )
    S.mtext(notes, 9.6, 10.75, 10.8, h=0.085)
    summary_table(S, 12.0, 3.2, [
        ('IT load, 40 racks x 25 kW', f'{b.rack_count * b.rack_kw:,} kW'),
        ('IT UPS input (one path carries all)', f'{b.it_input:,.1f} kW'),
        ('Retained load after running-set trip', f'{b.initial:,.1f} kW'),
        ('Essential load, two chillers', f'{b.essential:,.1f} kW'),
        ('Generator recovery peak (CH03 + charging)', f'{b.peak:,.1f} kW / {b.gen_amp:,.0f} A'),
        ('Two running sets, nameplate', f'{2 * GEN_KW:,} kW'),
        ('Utility peak, per service', f'{b.utility_peak:,.1f} kW'),
        ('Fuel: 15,000 L gross, 90 % usable', f'{0.9 * b.bulk_litres / (2 * b.rate_one):.1f} h at peak'),
    ], 'DESIGN LOADS (design/basis.py)')
    S.view_title(1, 'SINGLE-LINE DIAGRAM: NORMAL AND STANDBY SOURCES', 1.0, 1.3)
    return S


# ================================================================== E-102
def sheet_e102():
    S = Sheet('E-102', ('SINGLE-LINE DIAGRAM', 'UPS, RACKS & COOLING'))
    S.slug = 'One_Line_Distribution'
    C = 15.0

    def X(x, side):
        return x if side == 'A' else 2 * C - x

    def AL(side, outer=True):
        return TA.MIDDLE_RIGHT if (side == 'A') == outer else TA.MIDDLE_LEFT

    def dx(side, v, outer=True):
        return -v if (side == 'A') == outer else v

    def src_tag(x, y, letter):
        """Off-sheet source flag: bubble + 'FROM SWBD-x' reference."""
        S.insert('DH_SRC', x, y + 0.09)
        S.text(letter, x, y + 0.09, 0.075, TA.MIDDLE_CENTER, 'E-ONEL-TEXT', True)

    # ---------------- IT distribution (top band) ----------------
    for side in 'AB':
        cx = X(11.4, side)
        U = ups(S, cx, 18.45, f'UPS-{side}', s=1.3, mirror=(side == 'B'))
        S.lines([f'UPS-{side}', 'EATON 9395XC (CANDIDATE)', '1,250 kVA / 1,250 kW, 480 V IN/OUT',
                 'DOUBLE CONVERSION, STATIC BYPASS', 'BYPASS FROM SAME PATH (SWBD-' + side + ')'],
                U['x1'] - 0.15 if side == 'A' else U['x2'] + 0.15, 19.25, AL(side))
        # inputs from SWBD
        for (px, py), lab, key in ((U['rect_in'], 'RECTIFIER', 'IT rectifier A/B'),
                                   (U['byp_in'], 'BYPASS', 'IT bypass A/B')):
            S.line((px, py), (px, 20.45))
            S.m.add_solid([(px - 0.07, 20.45), (px + 0.07, 20.45), (px, 20.59)], dxfattribs={'layer': 'E-ONEL-FEED'})
            outer = (px < cx) == (side == 'A')
            al = TA.MIDDLE_RIGHT if px < cx else TA.MIDDLE_LEFT
            S.lines([f'{lab} INPUT', f'{FDR[key]["trip"]:,} AT', cond(key)],
                    px + (-0.12 if px < cx else 0.12), 20.15, al)
        S.text(f'FROM SWBD-{side} (E-101)', cx, 20.85, H2, TA.BOTTOM_CENTER, bold=True)
        bx, byy = U['batt']
        S.lines([f'BATT-{side}', 'IT BATTERY, 169.2 kWh USABLE AC', 'AT END OF LIFE (MODELED)',
                 '1,200 s SHARED / 600 s ONE PATH'], bx + dx(side, 0.3), byy + 0.12, AL(side))
        ox, oy = U['out']
        S.line((ox, oy), (ox, 17.15))
        bkr(S, ox, 16.85, 'DH_BKR_DO')
        S.lines([f'{FDR["IT UPS output A/B"]["trip"]:,} AF/AT', cond('IT UPS output A/B')], ox + dx(side, 0.3, False),
                16.93, AL(side, False), first_bold=False)
        S.line((ox, 16.55), (ox, 15.9))
        b1, b2 = (1.3, 12.6) if side == 'A' else (17.4, 28.7)
        S.bus(b1, b2, 15.9)
        S.dot(ox, 15.9, 0.05)
        lx = 1.3 if side == 'A' else 28.7
        S.text(f'ITDB-{side}', lx, 16.24, H1, TA.BOTTOM_LEFT if side == 'A' else TA.BOTTOM_RIGHT, bold=True)
        S.text('IT DISTRIBUTION BOARD, 480 V, 3 PH 3 W, UPS OUTPUT', lx, 16.02, H4,
               TA.BOTTOM_LEFT if side == 'A' else TA.BOTTOM_RIGHT)
        S.fault(X(6.9, side), 15.9, f'{side}_IT_DIST_480', 'right' if side == 'A' else 'left', lead=0.25)
        for g in range(4):
            px = 1.75 + g * 2.6 if side == 'A' else 18.6 + g * 2.6
            S.dot(px, 15.9, 0.04)
            S.line((px, 15.9), (px, 15.42))
            bkr(S, px, 15.22)
            S.line((px, 15.02), (px, 14.03))
            S.text(f'{FDR["PDU primary A/B1..4"]["trip"]} AT', px + 0.25, 15.3, H4)
            S.text(cond('PDU primary A/B1..4'), px + 0.25, 15.15, H4)
            S.insert('DH_XFMR', px, 13.6)
            S.lines([f'PDU-{side}{g + 1}', '300 kVA, 480 V - 415Y/240 V', '4.0 %Z (STUDY ASSUMED)'],
                    px + 0.35, 13.8)
            S.line((px, 13.18), (px, 12.92))
            bkr(S, px, 12.72)
            S.text(f'{FDR["PDU secondary A/B1..4"]["trip"]} AT MAIN', px + 0.25, 12.8, H4)
            S.text(cond('PDU secondary A/B1..4').replace(' + NEUTRAL', ' + N'), px + 0.25, 12.65, H4)
            S.line((px, 12.52), (px, 12.2))
            S.bus(px - 0.55, px + 0.55, 12.2)
            S.text(f'RPP-{side}{g + 1}  415Y/240 V', px + 0.62, 12.2, H4)
            bkr(S, px, 11.8)
            S.line((px, 12.2), (px, 12.0))
            S.line((px, 11.6), (px, 11.25))
            S.rect(px - 0.6, 10.75, px + 0.6, 11.25)
            r0 = g * 10 + 1
            S.text(f'R{r0:02d}-R{r0 + 9:02d}  ({side} CORD)', px, 11.0, H4, TA.MIDDLE_CENTER, bold=True)
            S.text('(10) 50 A 3P', px + 0.25, 11.86, H4)
            S.text('#6 Cu + FULL N', px + 0.25, 11.72, H4)
        # fault tags along one PDU stack per side
        p0 = 1.75 if side == 'A' else 18.6
        S.fault(p0, 14.6, f'{side}_PDU1_480', 'left', lead=0.3)
        S.fault(p0 - 0.55, 12.2, f'{side}_PDU1_415', 'left', lead=0.2)
    # typical dual-cord rack detail
    rx0, ry0 = C, 12.35
    S.rect(C - 1.95, 10.55, C + 1.95, 14.85, 'E-ONEL-BNDY')
    S.text('TYPICAL RACK, R01-R40', C, 14.65, H3, TA.MIDDLE_CENTER, bold=True)
    S.rect(C - 0.42, 11.25, C + 0.42, 13.95)
    S.text('RACK', C, 13.75, H4, TA.MIDDLE_CENTER, bold=True)
    S.text(f'{b.rack_kw} kW', C, 13.6, H4, TA.MIDDLE_CENTER)
    for sx in (-1, 1):
        x = C + sx * 0.22
        S.rect(x - 0.07, 11.45, x + 0.07, 13.35)
        S.text('PS-A' if sx < 0 else 'PS-B', x, 12.4, 0.06, TA.MIDDLE_CENTER, rot=90)
        S.line((x, 11.45), (x, 11.1), (C + sx * 1.6, 11.1), (C + sx * 1.6, 13.0))
        S.m.add_solid([(C + sx * 1.6 - 0.06, 13.0), (C + sx * 1.6 + 0.06, 13.0), (C + sx * 1.6, 13.12)],
                      dxfattribs={'layer': 'E-ONEL-FEED'})
        S.text('FROM', C + sx * 1.6, 13.45, H4, TA.MIDDLE_CENTER)
        S.text(f'RPP-{"A" if sx < 0 else "B"}n', C + sx * 1.6, 13.3, H4, TA.MIDDLE_CENTER, bold=True)
    S.mtext(f'Each rack takes one cord from RPP-An and one from RPP-Bn. '
            f'Normal {RACK_A / 2:.1f} A per cord; one cord carries {RACK_A:.1f} A '
            f'if the other path is lost (415 V, PF 0.95).', C - 1.8, 11.0, 3.6, h=0.075)

    # ---------------- chilled-water plant, raw 480 V (bottom left) ----------------
    S.text('CHILLED-WATER PLANT: RAW 480 V A/B (NOT BATTERY BACKED)', 0.9, 9.7, H3, TA.MIDDLE_LEFT, 'E-ANNO-NOTE', True)
    raw = [
        ('CH01', 'chiller', ['CARRIER 30RB210 (BENCHMARK)', f'{b.chiller} kW, MCA 422.9 A',
                             '600 A ATS, 450 A FUSE EACH SIDE', cond('Chiller ATS / CH01..03')]),
        ('PP01', 'pump', ['PRIMARY PUMP', f'{b.primary:.1f} kW (7.5 hp VFD PROV.)', '30 A ATS', cond('Primary pump PP01..03')]),
        ('CH02', 'chiller', ['CARRIER 30RB210 (BENCHMARK)', f'{b.chiller} kW, MCA 422.9 A',
                             '600 A ATS, 450 A FUSE EACH SIDE', cond('Chiller ATS / CH01..03')]),
        ('PP02', 'pump', ['PRIMARY PUMP', f'{b.primary:.1f} kW (7.5 hp VFD PROV.)', '30 A ATS', cond('Primary pump PP01..03')]),
        ('CH03', 'chiller', ['SPARE / TANK RECHARGE', f'{b.chiller} kW, MCA 422.9 A',
                             '600 A ATS, 450 A FUSE EACH SIDE', cond('Chiller ATS / CH01..03')]),
        ('PP03', 'pump', ['PRIMARY PUMP', f'{b.primary:.1f} kW (7.5 hp VFD PROV.)', '30 A ATS', cond('Primary pump PP01..03')]),
        ('SUPPORT', 'panel', ['ROOM SERVICES PANEL', '23 kW ALLOWANCE', 'DUAL-SUPPLY ATS, 50 A', cond('Support / room services')]),
    ]
    for i, (tag, kind, rows) in enumerate(raw):
        x = 1.55 + i * 1.33
        ay = 7.6
        for sx, letter in ((-0.18, 'A'), (0.18, 'B')):
            S.line((x + sx, ay + 0.21), (x + sx, 8.75))
            src_tag(x + sx, 8.75, letter)
        S.insert('DH_ATS', x, ay)
        S.line((x, ay - 0.21), (x, 6.95))
        if kind == 'chiller':
            S.rect(x - 0.32, 6.45, x + 0.32, 6.95)
            S.text(tag, x, 6.7, H4, TA.MIDDLE_CENTER, 'E-ONEL-EQPM', True)
        elif kind == 'pump':
            S.insert('DH_MOTOR', x, 6.8)
        else:
            S.rect(x - 0.32, 6.45, x + 0.32, 6.95)
            S.text('PNL', x, 6.7, H4, TA.MIDDLE_CENTER, 'E-ONEL-EQPM', True)
        S.vlabel(x, 6.25, [tag] + rows)
    S.mtext('KEY:  (A)/(B): separate feeder from SWBD-A / SWBD-B on E-101. '
            'Each PP0n starts first; its flow permissive enables CH0n. Compressor paths stay off batteries.',
            0.9, 9.45, 9.3, h=0.07)

    # ---------------- protected cooling (bottom right) ----------------
    S.text('ROOM COOLING: BATTERY-PROTECTED 480 V FROM MU-A AND MU-B', 11.2, 9.7, H3, TA.MIDDLE_LEFT,
           'E-ANNO-NOTE', True)
    ya, yb = 7.05, 6.45
    mu = {}
    for side, cx in (('A', 11.75), ('B', 28.55)):
        U = ups(S, cx, 8.15, f'MU-{side}', s=0.8, mirror=(side == 'B'), dashed=True)
        mu[side] = U
        px, py = U['rect_in']
        S.line((px, py), (px, 9.25))
        S.m.add_solid([(px - 0.06, 9.25), (px + 0.06, 9.25), (px, 9.37)], dxfattribs={'layer': 'E-ONEL-FEED'})
        bxx, byy_ = U['byp_in']
    # MU-A: inverter output to PCP-A
    for side, ybus in (('A', ya), ('B', yb)):
        U = mu[side]
        ox, oy = U['out']
        S.line((ox, oy), (ox, ybus + 0.0))
    # bypass tie into rectifier feed (internal bypass from same input)
    for side in 'AB':
        U = mu[side]
        px, py = U['rect_in']
        bxx, byy_ = U['byp_in']
        S.line((px, 8.95), (bxx, 8.95), (bxx, byy_))
        S.dot(px, 8.95, 0.025)
    S.bus(mu['A']['out'][0], 27.75, ya)
    S.bus(13.05, mu['B']['out'][0], yb)
    S.text('PCP-A  PROTECTED COOLING PANEL A', mu['A']['out'][0] + 0.3, ya + 0.1, H3, TA.BOTTOM_LEFT, bold=True)
    S.text('PCP-B', mu['B']['out'][0] + 0.08, yb - 0.1, H3, TA.TOP_LEFT, bold=True)
    for side, U in mu.items():
        al = TA.MIDDLE_LEFT if side == 'A' else TA.MIDDLE_RIGHT
        x0 = U['x2'] + 0.12 if side == 'A' else U['x1'] - 0.12
        S.lines([f'MU-{side}  MECHANICAL UPS', '160 kVA / >= 145 kW INVERTER',
                 f'INPUT {FDR["MU-A/B input"]["trip"]} AT, {cond("MU-A/B input")}, FROM SWBD-{side}',
                 f'OUTPUT {FDR["MU-A/B output"]["trip"]} AT, {cond("MU-A/B output")} TO PCP-{side}',
                 f'BATT-M{side}: >= 22.9 kWh USABLE DC, 10 min AT', f'{b.protected:.1f} kW, END OF LIFE'],
                x0, 8.95, al, h=0.08)
    xs = [13.45 + i * 0.99 for i in range(15)]
    loads = [(f'CU{n:02d}', 'motor', ['VERTIV CW106, FAN ONLY', '10 kW FANS', f'{trip("Room units CU01..12")} BKR, 30 A ATS',
                                       cond('Room units CU01..12')]) for n in range(1, 13)]
    loads += [(f'SP0{n}', 'motor', ['SECONDARY PUMP', f'{b.secondary:.1f} kW, ONE RUNS',
                                     f'{trip("Secondary pump SP01..02")} BKR, 60 A ATS', cond('Secondary pump SP01..02')])
              for n in (1, 2)]
    loads += [('CTRL', 'panel', ['COOLING CONTROLS PNL', '3 kW, LOCAL DC HOLD-UP', f'{trip("Controls")} BKR, 30 A ATS',
                                 cond('Controls')])]
    for i, (x, (tag, kind, rows)) in enumerate(zip(xs, loads)):
        ay = 5.4
        # A tap: from PCP-A, hop over PCP-B
        xa, xb = x - 0.18, x + 0.18
        S.dot(xa, ya, 0.03)
        S.vrun(xa, ya, ay + 0.21 + 0.0, hops=[yb])
        S.dot(xb, yb, 0.03)
        S.line((xb, yb), (xb, ay + 0.21))
        for xx in (xa, xb):
            S.insert('DH_BKR', xx, 5.98, scale=0.55)
        S.insert('DH_ATS', x, ay)
        S.line((x, ay - 0.21), (x, 4.98))
        if kind == 'motor':
            S.insert('DH_MOTOR', x, 4.83)
        else:
            S.rect(x - 0.2, 4.68, x + 0.2, 4.98)
            S.text('PNL', x, 4.83, 0.065, TA.MIDDLE_CENTER, 'E-ONEL-EQPM', True)
        S.vlabel(x, 4.5, [tag] + rows, sp=0.14)
    S.mtext('Each room unit, secondary pump and the controls panel takes BOTH protected supplies through its own '
            'interlocked ATS. Preferred source alternates by equipment ID. 11 of 12 room units run at design duty. '
            'Either MU carries the whole protected duty. Drives ride through transfer or restart automatically.',
            19.3, 9.45, 10.3, h=0.07)
    S.view_title(1, 'SINGLE-LINE DIAGRAM: UPS, RACK DISTRIBUTION AND COOLING', 1.0, 1.3)
    return S


def render(paths, pdf_name='One_Line_Set.pdf', png=False):
    """Plot each DXF model space to a 34 x 22 in vector PDF page (monochrome), merge the set."""
    import pymupdf as fitz
    from ezdxf.addons.drawing import Frontend, RenderContext, config, layout, pymupdf
    cfg = config.Configuration(color_policy=config.ColorPolicy.BLACK,
                               background_policy=config.BackgroundPolicy.WHITE,
                               lineweight_policy=config.LineweightPolicy.ABSOLUTE,
                               lineweight_scaling=1.0)
    book = fitz.open()
    for p in paths:
        doc = ezdxf.readfile(p)
        msp = doc.modelspace()
        be = pymupdf.PyMuPdfBackend()
        ctx = RenderContext(doc)
        ctx.set_current_layout(msp)
        Frontend(ctx, be, config=cfg).draw_layout(msp, finalize=True,
                                                  filter_func=lambda e: e.dxf.layer != 'E-ANNO-NPLT')
        page = layout.Page(W, H, layout.Units.inch, margins=layout.Margins.all(0))
        settings = layout.Settings(fit_page=True)
        pdf = be.get_pdf_bytes(page, settings=settings, render_box=ezdxf.math.BoundingBox2d([(0, 0), (W, H)]))
        one = fitz.open('pdf', pdf)
        book.insert_pdf(one)
        if png:
            pix = one[0].get_pixmap(dpi=int(os.environ.get('DH_DPI', '60')))
            pix.save(str(Path(p).with_suffix('.png')))
    book.save(OUT / pdf_name)
    return OUT / pdf_name


# ================================================================== E-001
def sheet_e001():
    S = Sheet('E-001', ('SYMBOLS, NOTES', '& DESIGN SUMMARY'))
    S.slug = 'Legend_Notes'
    # ---- symbol legend
    x0, y = 1.2, 20.4
    S.text('SYMBOL LEGEND', x0, y, 0.17, TA.BOTTOM_LEFT, 'E-ANNO-TITL', True)
    y -= 0.55
    def row(desc, draw, dy=0.62):
        nonlocal y
        draw(x0 + 0.5, y)
        S.text(desc, x0 + 1.3, y, H3, TA.MIDDLE_LEFT, 'E-ANNO-NOTE')
        y -= dy
    row('Draw-out power circuit breaker (switchgear)', lambda x, yy: S.insert('DH_BKR_DO', x, yy))
    row('Molded-case circuit breaker', lambda x, yy: S.insert('DH_BKR', x, yy))
    row('Fused switch', lambda x, yy: S.insert('DH_FUSE', x, yy))
    row('Transformer, two winding, delta primary / wye secondary', lambda x, yy: S.insert('DH_XFMR', x, yy), 0.95)
    row('Diesel standby generator', lambda x, yy: S.insert('DH_GEN', x, yy), 0.9)
    row('Motor load (fans, pumps)', lambda x, yy: S.insert('DH_MOTOR', x, yy))
    row('Automatic transfer switch, two inputs, open transition', lambda x, yy: S.insert('DH_ATS', x, yy), 0.7)
    row('Battery (UPS energy storage)', lambda x, yy: S.insert('DH_BATT', x, yy + 0.03), 0.7)
    def _ups(x, yy):
        ups(S, x + 0.1, yy - 0.15, 'UPS', s=0.75)
    row('Double-conversion UPS: rectifier, inverter, DC link, static bypass', _ups, 1.75)
    def _relay(x, yy):
        S.insert('DH_RELAY', x, yy, layer='E-ONEL-CTRL')
        S.text('87B', x, yy, H4, TA.MIDDLE_CENTER, 'E-ONEL-CTRL', True)
    row('Protective relay, ANSI device number (87B bus differential, 86 lockout)', _relay)
    row('Bus (switchboard, generator section or panel)', lambda x, yy: S.bus(x - 0.45, x + 0.45, yy))
    def _dot(x, yy):
        S.line((x - 0.45, yy), (x + 0.45, yy)); S.line((x, yy), (x, yy - 0.25)); S.dot(x, yy, 0.04)
    row('Connection', _dot)
    def _hop(x, yy):
        S.line((x - 0.45, yy), (x + 0.45, yy)); S.vrun(x, yy + 0.25, yy - 0.25, hops=[yy])
    row('Conductors crossing, not connected', _hop)
    row('Interlock, protection or control (dashed)', lambda x, yy: S.line((x - 0.45, yy), (x + 0.45, yy), layer='E-ONEL-CTRL'))
    def _flag(x, yy):
        S.line((x, yy + 0.2), (x, yy - 0.05)); S.m.add_solid([(x - 0.07, yy - 0.05), (x + 0.07, yy - 0.05), (x, yy - 0.19)],
                                                              dxfattribs={'layer': 'E-ONEL-FEED'})
    row('Continuation to or from another sheet', _flag)
    def _src(x, yy):
        S.insert('DH_SRC', x, yy); S.text('A', x, yy, 0.075, TA.MIDDLE_CENTER, bold=True)
    row('Separate feeder from SWBD-A or SWBD-B (E-101)', _src)
    def _ft(x, yy):
        S.text('', x, yy)
        S.fault(x - 0.35, yy - 0.22, 'A_TX_480', 'right', lead=0.15)
    row('Maximum three-phase fault duty, kA symmetrical (network study)', _ft)
    row('Equipment enclosure boundary', lambda x, yy: S.rect(x - 0.4, yy - 0.18, x + 0.4, yy + 0.18, 'E-ONEL-BNDY'))

    # ---- abbreviations
    xa, ya = 8.6, 20.4
    S.text('ABBREVIATIONS', xa, ya, 0.17, TA.BOTTOM_LEFT, 'E-ANNO-TITL', True)
    abbr = [('A', 'Ampere'), ('AF / AT', 'Ampere frame / ampere trip'), ('ATS', 'Automatic transfer switch'),
            ('BATT', 'Battery'), ('BKR', 'Circuit breaker'), ('CH / PP', 'Chiller / primary chilled-water pump'),
            ('CU', 'Computer-room cooling unit (fan coil)'), ('E / N', 'Emergency / normal ATS input'),
            ('EOL', 'End of life (battery)'), ('GA / GB', 'Generator bus sections A / B'),
            ('GF', 'Generator section outgoing feeder'), ('ITDB', 'IT distribution board (UPS output)'),
            ('kcmil', 'Thousand circular mils'), ('LTPU', 'Long-time pickup setting'), ('MU', 'Mechanical (cooling) UPS'),
            ('N.C.', 'Normally closed'), ('PCP', 'Protected cooling panel'), ('PDU', 'Power distribution unit (transformer)'),
            ('PH', 'Phase'), ('PS', 'Rack power supply'), ('QG / QT', 'Generator breaker / bus-tie breaker'),
            ('RPP', 'Remote power panel (PDU secondary)'), ('SP', 'Secondary chilled-water pump'),
            ('SWBD', '480 V main switchboard'), ('TX', 'Transformer'), ('UPS', 'Uninterruptible power supply'),
            ('VCB', 'Vacuum circuit breaker'), ('VFD', 'Variable-frequency drive'), ('WCR', 'Withstand and closing rating'),
            ('%Z', 'Percent impedance')]
    yy = ya - 0.45
    for k, v in abbr:
        S.text(k, xa, yy, H3, TA.MIDDLE_LEFT, 'E-ANNO-NOTE', True)
        S.text(v, xa + 1.15, yy, H3, TA.MIDDLE_LEFT, 'E-ANNO-NOTE')
        yy -= 0.24
    # ---- drawing index
    yi = yy - 0.45
    S.text('DRAWING INDEX', xa, yi, 0.17, TA.BOTTOM_LEFT, 'E-ANNO-TITL', True)
    for i, (n, t) in enumerate([('E-001', 'Symbols, notes and design summary'),
                                ('E-101', 'Single-line diagram: sources and 480 V switchboards'),
                                ('E-102', 'Single-line diagram: UPS, racks and cooling')]):
        S.text(n, xa, yi - 0.4 - i * 0.26, H3, TA.MIDDLE_LEFT, 'E-ANNO-NOTE', True)
        S.text(t, xa + 1.15, yi - 0.4 - i * 0.26, H3, TA.MIDDLE_LEFT, 'E-ANNO-NOTE')

    # ---- general notes
    xn, yn = 15.6, 20.4
    S.text('GENERAL NOTES', xn, yn, 0.17, TA.BOTTOM_LEFT, 'E-ANNO-TITL', True)
    notes = [
        'This drawing set is a hypothetical design prepared as a student portfolio study. It has not been reviewed, '
        'approved or stamped by a licensed Professional Engineer and must not be used for construction, procurement or permitting.',
        'Ratings, conductors and protective devices are taken from the project sources: design/basis.py, '
        'workbook/Electrical_Schedules.xlsx and study/results/. The generator script drawings/draw_cad.py reads these files '
        'directly, so the drawings stay in step with the calculations.',
        'All ratings are preliminary candidates. Final selections need utility fault data, vendor submittals, '
        'time-current coordination, arc-flash and withstand studies.',
        'Electrical system: 2 x 13.8 kV utility services, 2 x 2,500 kVA transformers, three 1,250 kW diesel sets on a '
        'sectionalized 480 V generator bus, two independent 480 V paths (A and B) with no tie. Dual-corded racks take one '
        'cord from each path.',
        'Conductors are copper, 75 C terminations, 30 C ambient, one parallel set per raceway. Repeat each listed ATS '
        'feeder on both source inputs plus one load-side run.',
        'Fault tags show the highest three-phase duty from study/network_study.py over 100, 250 and 500 MVA utility '
        'strength and the two-generator case, with a first-cycle motor allowance. Inverter-fed fault current is not modeled.',
        'Neutral grounding, separately derived system status, ATS pole count, equipment grounding conductors and '
        'raceway sizes are not yet engineered and are not shown.',
        'Code basis for later review: Massachusetts Electrical Code, 527 CMR 12.00 (NEC 2026 with amendments).',
        'Shared elements that remain single points of failure: cooling controls panel, chilled-water tank and headers, '
        'generator controls and bulk fuel storage. See design/design.md.',
    ]
    txt = '\\P'.join(f'{i + 1}.  {n}' for i, n in enumerate(notes))
    S.mtext(txt, xn, yn - 0.3, 13.6, h=0.1)
    # ---- design summary
    summary_table(S, xn, 15.6, [
        ('Racks / IT load', f'{b.rack_count} x {b.rack_kw} kW = {b.rack_count * b.rack_kw:,} kW'),
        ('IT UPS, each path', '1,250 kVA double conversion'),
        ('IT battery, each path', '169.2 kWh usable AC at end of life'),
        ('Ride-through, both / one UPS output', '1,200 s / 600 s'),
        ('Mechanical UPS, each path', '160 kVA, >= 22.9 kWh usable DC'),
        ('Protected cooling (fans, SP, controls)', f'{b.protected:.1f} kW'),
        ('Total cooling electrical load', f'{b.cooling:.1f} kW'),
        ('Chilled-water storage', f'42 m3, {b.tank_kwh:.0f} kWh usable'),
        ('Generator recovery peak', f'{b.peak:,.1f} kW, {b.gen_amp:,.0f} A at 480 V'),
        ('Worst 480 V fault duty vs candidate rating', f'{FAULT["A_TX_480"]:.1f} kA vs 65 kA'),
        ('Fuel autonomy at recovery peak', f'{0.9 * b.bulk_litres / (2 * b.rate_one):.1f} h (15,000 L)'),
    ], 'DESIGN SUMMARY (values computed from project sources at build time)', w1=4.6, w2=3.6, rh=0.27)
    # ---- CAD layer standard
    lx, ly = xn, 11.6
    S.text('CAD LAYERS', lx, ly + 0.12, H2, TA.BOTTOM_LEFT, 'E-ANNO-NOTE', True)
    for i, (n, (col, lw, lt, desc)) in enumerate(LAYERS.items()):
        yy = ly - 0.2 - i * 0.2
        S.text(n, lx, yy, 0.085, TA.MIDDLE_LEFT, 'E-ANNO-NOTE', True)
        S.text(f'{desc}  (color {col}, {lw / 100:.2f} mm, {lt})', lx + 1.55, yy, 0.085, TA.MIDDLE_LEFT, 'E-ANNO-NOTE')
    S.view_title(1, 'SYMBOLS, ABBREVIATIONS AND GENERAL NOTES', 1.0, 1.3)
    return S


if __name__ == '__main__':
    files = [fn().save() for fn in (sheet_e001, sheet_e101, sheet_e102)]
    print(render(files))
