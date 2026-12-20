#!/usr/bin/env python3
"""Caught Red-Handed: The Guilty Cat.

A single 1024x1024 PNG drawn with a small pure-stdlib rasterizer.
Everything is rendered at 2x and box-downsampled for anti-aliasing.
Deterministic: no randomness, no clock, no external assets.
"""

import math
import os
import struct
import zlib

W = 1024
H = 1024
SS = 2                      # supersampling factor
CW = W * SS                 # canvas width  (device px)
CH = H * SS                 # canvas height (device px)

# Palette -----------------------------------------------------------------
INK      = (58, 36, 24)     # warm dark-brown outline
WALL     = (252, 240, 214)  # morning cream wall
WALL_SH  = (247, 232, 202)  # wall shade / tile line
TABLE    = (176, 116, 72)   # wooden counter
TABLE_DK = (146, 92, 54)
TABLE_LN = (128, 78, 44)
ORANGE   = (246, 154, 60)   # tabby coat
ORANGE_D = (219, 116, 32)   # tabby stripes / shade
CREAM    = (255, 243, 222)  # muzzle, belly, paws
PINK     = (244, 144, 140)  # nose, inner ear, paw pads
WHITE    = (255, 255, 255)
COFFEE   = (92, 50, 26)     # spilled coffee
COFFEE_D = (66, 34, 17)
COFFEE_L = (140, 88, 50)    # glossy highlight on the puddle
MUG      = (32, 150, 160)   # teal mug (pops against the orange cat)
MUG_D    = (22, 112, 124)
MUG_BAND = (238, 84, 72)    # red band on the mug
HALO     = (255, 205, 64)
SWEAT    = (126, 200, 232)
SUN      = (255, 214, 92)
SKY      = (178, 224, 238)


class Canvas:
    """RGB bytearray canvas with scanline-span shape fills.

    All public coordinates are in final-image pixels (1024 space);
    internally everything is scaled by SS.
    """

    def __init__(self, color):
        self.px = bytearray(bytes(color) * (CW * CH))

    # -- low level --------------------------------------------------------
    def _span(self, y, x0, x1, color):
        """Fill device row y from x0 to x1 inclusive (clipped)."""
        if y < 0 or y >= CH:
            return
        if x0 < 0:
            x0 = 0
        if x1 >= CW:
            x1 = CW - 1
        if x1 < x0:
            return
        i = (y * CW + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = bytes(color) * n

    # -- filled shapes ----------------------------------------------------
    def rect(self, x, y, w, h, color):
        x0, x1 = int(round(x * SS)), int(round((x + w) * SS)) - 1
        for yy in range(int(round(y * SS)), int(round((y + h) * SS))):
            self._span(yy, x0, x1, color)

    def ellipse(self, cx, cy, rx, ry, color):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0, y1 = int(math.floor(cy - ry)), int(math.ceil(cy + ry))
        for yy in range(y0, y1 + 1):
            t = (yy + 0.5 - cy) / ry
            if t < -1.0 or t > 1.0:
                continue
            dx = rx * math.sqrt(1.0 - t * t)
            self._span(yy, int(math.ceil(cx - dx - 0.5)),
                       int(math.floor(cx + dx - 0.5)), color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def polygon(self, pts, color):
        """Even-odd scanline polygon fill. pts in image space."""
        P = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in P]
        y0, y1 = int(math.floor(min(ys))), int(math.ceil(max(ys)))
        n = len(P)
        for yy in range(y0, y1 + 1):
            yc = yy + 0.5
            nodes = []
            for i in range(n):
                x1, y1p = P[i]
                x2, y2p = P[(i + 1) % n]
                if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                    nodes.append(x1 + (yc - y1p) / (y2p - y1p) * (x2 - x1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, int(math.ceil(nodes[i] - 0.5)),
                           int(math.floor(nodes[i + 1] - 0.5)), color)

    def rrect(self, x, y, w, h, r, color):
        """Rounded rectangle."""
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, w, h - 2 * r, color)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color)

    # -- strokes ----------------------------------------------------------
    def stamp(self, cx, cy, r, color):
        self.circle(cx, cy, r, color)

    def line(self, x1, y1, x2, y2, width, color):
        """Thick line with round caps, stamped along its length."""
        r = width / 2.0
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist / max(1.0, r * 0.45)))
        for i in range(steps + 1):
            t = i / steps
            self.stamp(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, color)

    def polyline(self, pts, width, color, closed=False):
        seq = list(pts) + ([pts[0]] if closed else [])
        for i in range(len(seq) - 1):
            self.line(seq[i][0], seq[i][1], seq[i + 1][0], seq[i + 1][1],
                      width, color)

    def curve(self, p0, p1, p2, width, color, p3=None):
        """Quadratic (p3 None) or cubic Bezier stroke."""
        pts = []
        steps = 64
        for i in range(steps + 1):
            t = i / steps
            u = 1.0 - t
            if p3 is None:
                x = u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0]
                y = u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]
            else:
                x = (u ** 3 * p0[0] + 3 * u * u * t * p1[0]
                     + 3 * u * t * t * p2[0] + t ** 3 * p3[0])
                y = (u ** 3 * p0[1] + 3 * u * u * t * p1[1]
                     + 3 * u * t * t * p2[1] + t ** 3 * p3[1])
            pts.append((x, y))
        self.polyline(pts, width, color)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, tilt=0.0):
        """Elliptical arc stroke; angles in degrees, optional tilt."""
        steps = 96
        ct, st = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
        pts = []
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + ex * ct - ey * st, cy + ex * st + ey * ct))
        self.polyline(pts, width, color)

    # -- outlined helpers ---------------------------------------------------
    def ellipse_o(self, cx, cy, rx, ry, fill, ow=9, outline=INK):
        self.ellipse(cx, cy, rx + ow / 2.0, ry + ow / 2.0, outline)
        self.ellipse(cx, cy, rx - ow / 2.0, ry - ow / 2.0, fill)

    def polygon_o(self, pts, fill, ow=9, outline=INK):
        self.polygon(pts, fill)
        self.polyline(pts, ow, outline, closed=True)

    def rrect_o(self, x, y, w, h, r, fill, ow=9, outline=INK):
        self.rrect(x - ow / 2.0, y - ow / 2.0, w + ow, h + ow,
                   r + ow / 2.0, outline)
        self.rrect(x + ow / 2.0, y + ow / 2.0, w - ow, h - ow,
                   max(1.0, r - ow / 2.0), fill)


# Tiny stroke font (only the glyphs the caption needs) ---------------------
# Glyph space: x right, y up, baseline y=0, x-height y=4, ascenders y=6.

def _arc_pts(cx, cy, rx, ry, a0, a1, steps=20):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / steps)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / steps)))
            for i in range(steps + 1)]


_GLYPHS = {
    "w": (4.2, [[(0, 4), (0.9, 0), (1.8, 2.8), (2.7, 0), (3.6, 4)]]),
    "a": (4.0, [_arc_pts(1.7, 2, 1.7, 2, 0, 360), [(3.4, 4), (3.4, 0)]]),
    "s": (4.0, [[(3.2, 3.6), (2.4, 4.2), (1.2, 4.1), (0.5, 3.3),
                 (0.9, 2.4), (2.0, 1.9), (3.1, 1.5), (3.4, 0.7),
                 (2.6, 0.0), (1.2, 0.0), (0.4, 0.6)]]),
    "n": (3.8, [[(0.3, 0), (0.3, 4)],
                [(0.3, 3.1), (1.2, 4.1), (2.4, 4.0), (3.2, 3.0), (3.2, 0)]]),
    "'": (1.5, [[(0.7, 6), (0.35, 4.6)]]),
    "t": (3.6, [[(1.6, 6), (1.6, 0.9), (2.2, 0.1), (3.0, 0.25)],
                [(0.35, 4.2), (2.9, 4.2)]]),
    "m": (4.3, [[(0.3, 0), (0.3, 4)],
                [(0.3, 3.1), (1.1, 4.1), (2.0, 3.5), (2.0, 0)],
                [(2.0, 3.1), (2.8, 4.1), (3.7, 3.5), (3.7, 0)]]),
    "e": (4.0, [_arc_pts(1.8, 2, 1.7, 2, 55, 315), [(0.25, 2.3), (3.05, 2.3)]]),
    ".": (1.7, []),
    "!": (1.7, [[(0.6, 6), (0.6, 1.6)]]),
    " ": (2.3, []),
}


def measure_text(text, size):
    """Width in image px; size = px per glyph unit."""
    return sum(_GLYPHS[ch][0] for ch in text) * size


def draw_text(cv, text, x, baseline, size, width, color=INK):
    """Draw text with its baseline at `baseline` (image px)."""
    cx = x
    for ch in text:
        adv, strokes = _GLYPHS[ch]
        for stroke in strokes:
            pts = [(cx + gx * size, baseline - gy * size) for gx, gy in stroke]
            cv.polyline(pts, width, color)
        if ch == ".":
            cv.circle(cx + 0.6 * size, baseline - 0.35 * size,
                      width * 0.62, color)
        if ch == "!":
            cv.circle(cx + 0.6 * size, baseline - 0.35 * size,
                      width * 0.62, color)
        cx += adv * size
    return cx - x


# Scene helpers -------------------------------------------------------------

def rot_ellipse_pts(cx, cy, rx, ry, tilt_deg, steps=72):
    ct, st = math.cos(math.radians(tilt_deg)), math.sin(math.radians(tilt_deg))
    pts = []
    for i in range(steps):
        a = 2 * math.pi * i / steps
        ex, ey = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + ex * ct - ey * st, cy + ex * st + ey * ct))
    return pts


def blob_pts(cx, cy, rx, ry, wobble, phase=0.0, steps=72):
    """Irregular closed blob (puddle / smear) via summed sines."""
    pts = []
    for i in range(steps):
        a = 2 * math.pi * i / steps
        k = (1.0 + wobble * math.sin(3 * a + phase)
             + wobble * 0.6 * math.sin(5 * a + phase * 2.1)
             + wobble * 0.35 * math.sin(8 * a + phase * 0.7))
        pts.append((cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
    return pts


def paw_print(cv, cx, cy, s, color=COFFEE):
    """One coffee paw print: main pad + three toes. s = overall scale."""
    cv.ellipse(cx, cy, 17 * s, 13 * s, color)
    for dx, dy, r in ((-19, -14, 7.5), (0, -20, 8.5), (19, -14, 7.5)):
        cv.circle(cx + dx * s, cy + dy * s, r * s, color)


def draw_background(cv):
    cv.rect(0, 0, W, H, WALL)
    # faint wall tiles
    for y in (196, 392, 588):
        cv.rect(0, y, W, 5, WALL_SH)
    for x in (256, 512, 768):
        cv.rect(x, 0, 5, 700, WALL_SH)
    # morning window, top-left
    cv.rrect_o(46, 52, 228, 288, 18, SKY, ow=11)
    cv.circle(196, 128, 40, SUN)
    cv.ellipse(132, 308, 82, 28, (146, 204, 150))
    cv.ellipse(228, 316, 46, 20, (120, 190, 132))
    cv.rect(152, 58, 9, 276, INK)
    cv.rect(52, 188, 216, 9, INK)
    # kitchen wall clock, right side: 7:05 in the morning
    cv.ellipse_o(892, 322, 70, 70, WHITE, ow=11)
    for ang in (0, 90, 180, 270):
        a = math.radians(ang)
        cv.line(892 + 52 * math.cos(a), 322 + 52 * math.sin(a),
                892 + 62 * math.cos(a), 322 + 62 * math.sin(a), 7, INK)
    cv.line(892, 322, 862, 352, 11, INK)        # hour hand toward 7
    cv.line(892, 322, 918, 282, 8, MUG_BAND)    # minute hand on 1 (5 min)
    cv.circle(892, 322, 9, INK)
    # wooden counter the cat is sitting on
    cv.rect(0, 700, W, H - 700, TABLE)
    cv.rect(0, 700, W, 16, TABLE_LN)
    for x in (170, 430, 690, 920):
        cv.line(x, 724, x - 46, H, 6, TABLE_DK)
    cv.line(0, 700, W, 700, 10, INK)


def draw_spill(cv):
    """Coffee puddle spreading from the mug toward the cat + paw trail."""
    # main puddle, reaching left under the cat's front paw
    cv.polygon(blob_pts(700, 934, 330, 66, 0.16, phase=1.3), COFFEE)
    cv.polygon(blob_pts(560, 906, 150, 34, 0.20, phase=4.0), COFFEE)
    cv.polygon(blob_pts(905, 888, 105, 30, 0.18, phase=2.2), COFFEE)
    # glossy highlights
    cv.arc(640, 922, 150, 26, 195, 320, 9, COFFEE_L)
    cv.arc(835, 946, 90, 18, 200, 315, 8, COFFEE_L)
    cv.ellipse(505, 918, 26, 7, COFFEE_L)
    # drips
    for cx, cy, r in ((392, 952, 13), (452, 972, 9), (985, 940, 11),
                      (618, 986, 10)):
        cv.ellipse(cx, cy, r * 1.7, r * 0.62, COFFEE)
    # splatter droplets flung across the counter
    for cx, cy, r in ((648, 806, 8), (612, 842, 6), (676, 766, 6),
                      (958, 828, 7), (588, 792, 5)):
        cv.circle(cx, cy, r, COFFEE)
    # the incriminating paw-print trail, stamped through the puddle
    # toward the cat (lighter where the print lifts the coffee)
    paw_print(cv, 668, 852, 0.9, color=COFFEE_D)
    paw_print(cv, 652, 956, 1.05, color=(172, 116, 70))
    paw_print(cv, 428, 980, 0.95, color=(172, 116, 70))


def draw_mug(cv):
    """Big teal mug knocked on its side, mouth facing the spill (left).

    Chunky proportions on purpose: a wide white-rimmed opening full of
    dark coffee, a short fat body, and the handle arched up off the top
    side, so it reads as a fallen mug even at thumbnail size.
    """
    tilt = -10
    mouth = (738, 818)          # centre of the mug opening
    base = (918, 782)           # centre of the mug base
    # handle arched up off the top side (body covers its feet)
    handle = rot_ellipse_pts(848, 698, 60, 44, tilt)
    cv.polyline(handle, 42, INK, closed=True)
    cv.polyline(handle, 22, MUG, closed=True)
    # body: quad between opening rim and base rim
    m_top = (mouth[0] + 16, mouth[1] - 92)
    m_bot = (mouth[0] - 16, mouth[1] + 92)
    b_top = (base[0] + 14, base[1] - 80)
    b_bot = (base[0] - 14, base[1] + 80)
    cv.polygon_o([m_top, b_top, b_bot, m_bot], MUG, ow=11)
    # glossy highlight along the top of the body
    cv.line(782, 742, 892, 716, 13, (120, 205, 212))
    # red band across the body, near the base
    band = [(852, 710), (898, 702), (880, 856), (834, 864)]
    cv.polygon(band, MUG_BAND)
    cv.line(852, 710, 834, 864, 7, INK)
    cv.line(898, 702, 880, 856, 7, INK)
    # base rim: just a slim ellipse closing the body
    cv.polygon_o(rot_ellipse_pts(base[0], base[1], 20, 80, tilt), MUG_D, ow=9)
    # opening: thick white rim, dark coffee still sloshing inside
    cv.polygon_o(rot_ellipse_pts(mouth[0], mouth[1], 54, 94, tilt), WHITE, ow=11)
    cv.polygon(rot_ellipse_pts(mouth[0] - 5, mouth[1] + 6, 38, 76, tilt),
               COFFEE_D)
    cv.arc(mouth[0] - 14, mouth[1] - 16, 18, 46, 115, 245, 8, COFFEE_L)
    cv.ellipse(mouth[0] + 12, mouth[1] + 34, 10, 20, COFFEE_L)
    # coffee dribble from the mouth down into the puddle
    cv.curve((706, 892), (692, 922), (704, 948), 18, COFFEE)
    cv.ellipse(706, 952, 24, 10, COFFEE)


def draw_cat(cv):
    """The culprit: huge guilty face, airplane ears, one paw raised in
    denial -- and that paw is covered in coffee."""
    # tail curled around on the counter, tip twitching up at the left
    tail = [(300, 880), (190, 912), (118, 896), (104, 826), (132, 772)]
    cv.polyline(tail, 84, INK)
    cv.polyline(tail, 64, ORANGE)
    for x, y in ((196, 904), (128, 862), (116, 800)):
        cv.line(x - 16, y - 24, x + 20, y + 22, 15, ORANGE_D)

    # body; the planted front leg goes down first so the belly covers
    # its shoulder and it emerges naturally below the belly
    cv.ellipse_o(420, 762, 238, 196, ORANGE, ow=11)
    cv.polygon([(438, 800), (518, 800), (514, 906), (442, 906)], ORANGE)
    cv.ellipse(412, 788, 118, 100, CREAM)               # cream belly
    for sx, sy, ex, ey in ((222, 700, 282, 724), (216, 772, 280, 786),
                           (618, 700, 558, 724), (624, 772, 560, 786)):
        cv.line(sx, sy, ex, ey, 17, ORANGE_D)
    cv.line(442, 886, 444, 902, 8, INK)                 # front-leg edges
    cv.line(514, 886, 512, 902, 8, INK)
    # haunches / back feet planted on the counter
    for fx in (292, 556):
        cv.ellipse_o(fx, 934, 82, 42, ORANGE, ow=10)
        for tx in (-28, 2):
            cv.line(fx + tx, 916, fx + tx, 940, 7, INK)
    # ...and that planted front paw is standing right in the spill
    cv.ellipse_o(478, 916, 54, 35, ORANGE, ow=10)
    cv.polygon(blob_pts(482, 926, 44, 19, 0.25, phase=0.6), COFFEE)
    for tx in (-20, 8):
        cv.line(478 + tx, 896, 478 + tx, 918, 7, INK)

    # airplane ears: flattened hard sideways in alarm, tips pointed
    cv.polygon_o([(330, 268), (82, 394), (128, 466), (300, 472)],
                 ORANGE, ow=11)
    cv.polygon([(254, 336), (138, 390), (170, 440), (258, 440)], PINK)
    cv.polygon_o([(516, 268), (764, 394), (718, 466), (546, 472)],
                 ORANGE, ow=11)
    cv.polygon([(592, 336), (708, 390), (676, 440), (588, 440)], PINK)

    # the big head
    cv.ellipse_o(423, 440, 254, 230, ORANGE, ow=12)
    # forehead tabby stripes
    for sx in (372, 423, 474):
        cv.line(sx, 238, sx + (sx - 423) // 6, 292, 17, ORANGE_D)
    for sx, sy, ex, ey in ((212, 420, 272, 438), (634, 420, 574, 438)):
        cv.line(sx, sy, ex, ey, 15, ORANGE_D)

    # cream muzzle
    cv.ellipse(423, 552, 152, 98, CREAM)

    # worried brows: raised, inner ends pulled up together
    cv.curve((252, 366), (318, 322), (396, 318), 16, INK)
    cv.curve((594, 366), (528, 322), (450, 318), 16, INK)

    # huge eyes, pupils slid sideways toward the mug / viewer
    for ex in (328, 518):
        cv.ellipse_o(ex, 442, 64, 76, WHITE, ow=10)
        cv.ellipse(ex + 26, 452, 31, 46, INK)          # pupil, hard side-eye
        cv.circle(ex + 38, 430, 11, WHITE)              # catchlight
        cv.circle(ex + 16, 472, 6, WHITE)
        cv.arc(ex, 442, 64, 76, 185, 355, 13, INK)      # heavy upper lid

    # nose
    cv.polygon_o([(396, 518), (450, 518), (423, 552)], PINK, ow=8)
    cv.line(423, 552, 423, 566, 7, INK)

    # coffee moustache: he has clearly been in the mug
    cv.polygon(blob_pts(423, 574, 102, 27, 0.22, phase=2.6), COFFEE)
    cv.ellipse(352, 596, 13, 22, COFFEE)                # drips
    cv.ellipse(496, 592, 11, 18, COFFEE)

    # clenched-teeth grimace under the moustache
    cv.rrect_o(360, 600, 126, 46, 18, WHITE, ow=8)
    for tx in (392, 423, 454):
        cv.line(tx, 606, tx, 640, 6, INK)
    cv.line(366, 623, 480, 623, 6, INK)

    # drooping whiskers, kept clear of the muzzle and the raised paw
    for sx, sy, ex, ey in ((288, 532, 176, 512), (284, 572, 182, 586),
                           (558, 532, 640, 518), (562, 572, 636, 590)):
        cv.line(sx, sy, ex, ey, 6, INK)

    # raised paw, palm out: "stop -- wasn't me" (paw dripping coffee)
    cv.line(588, 722, 676, 582, 98, INK)
    cv.line(588, 722, 676, 582, 78, ORANGE)
    cv.line(612, 676, 656, 700, 15, ORANGE_D)
    cv.ellipse_o(692, 522, 64, 76, ORANGE, ow=11)
    for bx, by, br in ((656, 478, 15), (692, 466, 17), (728, 478, 15)):
        cv.circle(bx, by, br, PINK)                     # toe beans
    cv.ellipse(692, 532, 31, 26, PINK)                  # main pad
    cv.polygon(blob_pts(676, 566, 52, 30, 0.28, phase=5.1), COFFEE)
    cv.ellipse(700, 606, 10, 20, COFFEE)                # drip off the paw
    cv.circle(702, 634, 8, COFFEE)

    # crooked halo of pretended innocence
    cv.arc(398, 148, 124, 36, 0, 360, 32, INK, tilt=-11)
    cv.arc(398, 148, 124, 36, 0, 360, 19, HALO, tilt=-11)

    # panic sweat drops flying off either side of the head
    for dx, dy, s in ((104, 556, 0.95), (722, 258, 0.8)):
        cv.ellipse_o(dx, dy + 12 * s, 21 * s, 23 * s, SWEAT, ow=8)
        cv.polygon_o([(dx - 18 * s, dy + 4 * s), (dx, dy - 42 * s),
                      (dx + 18 * s, dy + 4 * s)], SWEAT, ow=8)
        cv.rect(dx - 15 * s, dy - 2 * s, 30 * s, 12 * s, SWEAT)
        cv.circle(dx - 7 * s, dy + 8 * s, 5 * s, WHITE)


def draw_bubble(cv):
    """Small speech bubble, top-right: the denial itself."""
    # tail pointing down-left at the cat's head
    cv.polygon_o([(668, 168), (596, 238), (724, 182)], WHITE, ow=9)
    cv.rrect_o(646, 42, 336, 146, 44, WHITE, ow=10)
    size = 8.6
    line1, line2 = "...wasn't", "me."
    w1 = measure_text(line1, size)
    draw_text(cv, line1, 646 + (336 - w1) / 2, 108, size, 8.5)
    w2 = measure_text(line2, size)
    draw_text(cv, line2, 646 + (336 - w2) / 2, 162, size, 8.5)


def render():
    cv = Canvas(WALL)
    draw_background(cv)
    draw_spill(cv)
    draw_cat(cv)
    draw_mug(cv)
    draw_bubble(cv)
    return cv


def downsample(cv):
    """Box-average the 2x canvas down to 1024x1024 RGB bytes."""
    src = cv.px
    out = bytearray(W * H * 3)
    row = CW * 3
    o = 0
    for y in range(H):
        base = (2 * y) * row
        for x in range(W):
            i = base + 6 * x
            j = i + row
            out[o] = (src[i] + src[i + 3] + src[j] + src[j + 3] + 2) >> 2
            out[o + 1] = (src[i + 1] + src[i + 4] + src[j + 1]
                          + src[j + 4] + 2) >> 2
            out[o + 2] = (src[i + 2] + src[i + 5] + src[j + 2]
                          + src[j + 5] + 2) >> 2
            o += 3
    return bytes(out)


def encode_png(rgb):
    """Minimal deterministic PNG encoder (filter 0 rows, zlib level 9)."""
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    out_dir = os.environ.get("OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    png = encode_png(downsample(render()))
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as fh:
        fh.write(png)
    print(f"wrote {path} ({len(png)} bytes, {W}x{H})")


if __name__ == "__main__":
    main()
