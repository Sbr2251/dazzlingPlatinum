#!/usr/bin/env python3
"""Jubilife City: the original Platinum streets redrawn clean, with a live screen on Jubilife TV.

The four chunks start from the original models through city_kit.Chunk, so the buildings, trees, fences,
stairs and street plan never move. This builder takes away only the flat blue-grey paving, the painted-on
road strips and the sixteen street lamps, then draws those things back in the same places: slabs with a
real kerb and gutter round every road, asphalt with a few lane marks, crossings painted on the road at
the TV, Mart and Pokemon Center junctions, and the original white lanterns drawn properly.

Jubilife TV already carries a big blank screen in its front. The screen here fits that opening exactly
and plays slow original programmes from a moving texture. The art is modular: FILMS holds the normal
broadcast and an Eclipse takeover of the same size, format and palette, so the engine can swap one for
the other without touching the model (see eclipse_film and the note by FILMS).

Collision, doors, people and props stay as they were. The end of Route 202's trail at the south edge of
MAP_015 comes from tools/route_202's own trail polygons, so the path still meets the route seamlessly.

    ~/.venvs/desmume/bin/python tools/cities/jubilife.py [--check]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/cities"))
sys.path.insert(0, str(ROOT / "tools/route_202"))
import city_kit  # noqa: E402
import r202_layout  # noqa: E402
import r202_trail  # noqa: E402

kit = city_kit.kit
CHUNKS = {"015": (160, 768), "016": (160, 736), "017": (128, 768), "018": (128, 736)}
GROUND = 1.0
ROAD_Y = 0.945
OLD = [n for base in ("jb_crosswalk", "jb_glass", "jb_lamp", "jb_marble", "jb_neon", "jb_planter")
       for n in (base, base + "_pl")]

# The road plan, read off the original faces: one avenue, three cross streets and the little
# south-west stub. Rectangles don't overlap; the outline is the kerb line round the lot.
ROADS = [(172, 745, 177, 795), (135, 757, 172, 761), (177, 757, 186, 761),
         (162, 768, 172, 772), (177, 768, 183, 772), (162, 778, 172, 782), (177, 778, 183, 782),
         (138, 790, 147, 793)]
OUTLINES = [
    [(172, 745), (172, 757), (135, 757), (135, 761), (172, 761), (172, 768), (162, 768), (162, 772),
     (172, 772), (172, 778), (162, 778), (162, 782), (172, 782), (172, 795), (177, 795), (177, 782),
     (183, 782), (183, 778), (177, 778), (177, 772), (183, 772), (183, 768), (177, 768), (177, 761),
     (186, 761), (186, 757), (177, 757), (177, 745)],
    [(138, 790), (138, 793), (147, 793), (147, 790)],
]
# Every original lamp, from the c1_o02 faces. Nothing gets a second one.
LAMPS = [(172.5, 743.5), (177.5, 743.5), (171.5, 752.5), (177.5, 752.5),
         (134.5, 756.5), (158.5, 756.5), (185.5, 756.5), (134.5, 761.5), (158.5, 761.5), (185.5, 761.5),
         (171.5, 764.5), (177.5, 764.5), (171.5, 775.5), (177.5, 775.5), (171.5, 789.5), (177.5, 789.5)]
FOUNTAINS = [(167.0, 764.0), (146.0, 787.0), (152.0, 787.0)]


# --------------------------------------------------------------------------- drawing pictures

class Px:
    """A little canvas of colour numbers."""

    def __init__(self, w, h, c=0):
        self.a = np.full((h, w), c, int)
        self.w, self.h = w, h

    def r(self, x, y, w, h, c):
        x, y = int(round(x)), int(round(y))
        w, h = int(round(w)), int(round(h))
        self.a[max(0, y):min(self.h, y + h), max(0, x):min(self.w, x + w)] = c
        return self

    def p(self, x, y, c):
        if 0 <= int(x) < self.w and 0 <= int(y) < self.h:
            self.a[int(y), int(x)] = c
        return self

    def disc(self, cx, cy, rad, c, ry=None):
        ry = rad if ry is None else ry
        for y in range(int(cy - ry - 1), int(cy + ry + 2)):
            for x in range(int(cx - rad - 1), int(cx + rad + 2)):
                if ((x + .5 - cx) / rad) ** 2 + ((y + .5 - cy) / ry) ** 2 <= 1:
                    self.p(x, y, c)
        return self

    def ring(self, cx, cy, rad, c, ry=None, t=1.6):
        ry = rad if ry is None else ry
        for y in range(self.h):
            for x in range(self.w):
                d = math.sqrt(((x + .5 - cx) / rad) ** 2 + ((y + .5 - cy) / ry) ** 2)
                if abs(d - 1) * min(rad, ry) < t / 2:
                    self.p(x, y, c)
        return self

    def line(self, x0, y0, x1, y1, c, t=1):
        n = max(1, int(max(abs(x1 - x0), abs(y1 - y0)) * 2))
        for i in range(n + 1):
            self.r(x0 + (x1 - x0) * i / n - t / 2, y0 + (y1 - y0) * i / n - t / 2, t, t, c)
        return self

    def poly(self, pts, c):
        """A filled polygon, by even-odd scanlines."""
        for y in range(self.h):
            xs = []
            for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
                if (y0 <= y + .5 < y1) or (y1 <= y + .5 < y0):
                    xs.append(x0 + (y + .5 - y0) * (x1 - x0) / (y1 - y0))
            for a, b in zip(sorted(xs)[::2], sorted(xs)[1::2]):
                self.r(math.ceil(a - .5), y, math.floor(b + .5) - math.ceil(a - .5), 1, c)
        return self

    def frame(self, x, y, w, h, c, t=1):
        return self.r(x, y, w, t, c).r(x, y + h - t, w, t, c).r(x, y, t, h, c).r(x + w - t, y, t, h, c)


SCREEN_PAL = ("172033 1d3d68 25638f 4793c2 8fc4dc e4e8e2 f6d98a f2b838 "
              "e66f35 c93a4a f0b48c 684034 2f7d5a 65b878 6e3fa0 c5a4f0")


def _cloud(px, x, y, s=1.0, c=5, shade=4):
    px.disc(x, y, 9 * s, shade, ry=4 * s).disc(x - 6 * s, y + 1, 6 * s, shade, ry=3.5 * s)
    px.disc(x + 7 * s, y + 1, 6 * s, shade, ry=3.5 * s)
    px.disc(x, y - 2 * s, 8 * s, c, ry=4 * s).disc(x - 6 * s, y, 5 * s, c, ry=3 * s)
    px.disc(x + 7 * s, y, 5 * s, c, ry=3 * s)


def _presenter(k):
    """The news: a presenter at a desk, the city behind the studio window. k is 0..3."""
    p = Px(128, 64, 1)
    p.r(0, 0, 128, 44, 4).r(0, 26, 128, 18, 3)                       # daylight through the studio glass
    for x, w, h, c in ((2, 13, 22, 2), (17, 9, 30, 1), (96, 10, 27, 2), (108, 8, 18, 1), (118, 10, 33, 2)):
        p.r(x, 44 - h, w, h, c)                                      # skyline through the glass
        for wy in range(47 - h, 42, 5):
            for wx in range(x + 2, x + w - 1, 4):
                p.r(wx, wy, 2, 2, 4 if (wx + wy) % 3 else 1)
    p.line(22, 44, 22, 6, 0, 2).disc(22, 5, 3, 9)                    # the TV mast, its beacon blinking
    if k % 2 == 0:
        p.disc(22, 5, 5, 9).disc(22, 5, 2, 5)
    p.r(0, 0, 128, 4, 0).r(0, 4, 128, 2, 3)                         # studio pelmet
    _cloud(p, 24 + k * 5, 9, .65)
    _cloud(p, 104 - k * 4, 7, .55)
    cx = 58 + (1 if k == 2 else 0)                                   # she leans a touch as she talks
    p.r(cx - 17, 42, 34, 22, 0)                                      # shoulders and suit
    p.poly([(cx - 17, 64), (cx - 17, 46), (cx - 8, 38), (cx, 42), (cx + 8, 38), (cx + 17, 46), (cx + 17, 64)], 0)
    p.poly([(cx - 7, 39), (cx, 50), (cx + 7, 39), (cx + 3, 37), (cx - 3, 37)], 5)   # shirt
    p.poly([(cx - 2, 41), (cx + 2, 41), (cx + 3, 54), (cx, 58), (cx - 3, 54)], 9)   # tie
    p.r(cx - 4, 34, 8, 7, 10)                                        # neck
    p.disc(cx, 24, 11, 11, ry=13)                                    # hair, a neat bob
    p.r(cx - 12, 22, 5, 17, 11).r(cx + 7, 22, 5, 17, 11)
    p.disc(cx, 26, 8.5, 10, ry=10)                                   # face
    p.poly([(cx - 9, 20), (cx - 6, 12), (cx + 4, 10), (cx + 9, 16), (cx + 5, 19), (cx - 2, 16), (cx - 7, 22)], 11)
    if k == 3:                                                        # a blink
        p.r(cx - 6, 26, 4, 1, 0).r(cx + 2, 26, 4, 1, 0)
    else:
        p.disc(cx - 4, 26, 1.6, 0, ry=2.2).disc(cx + 4, 26, 1.6, 0, ry=2.2)
        p.p(cx - 5, 25, 5).p(cx + 3, 25, 5)
    p.r(cx - 7, 22, 5, 1, 11).r(cx + 2, 22, 5, 1, 11)                # brows
    p.line(cx, 27, cx - 1, 30, 8)
    p.r(cx - 3, 32, 6, 2 if k % 2 else 1, 9)                         # mouth, mid-sentence
    p.r(cx - 8, 30, 3, 2, 8).r(cx + 5, 30, 3, 2, 8)                  # cheeks
    lift = (0, 3, 7, 3)[k]                                            # one arm rises to make the point
    p.poly([(cx + 8, 64), (cx + 14, 44), (cx + 20, 47), (cx + 18, 64)], 0)          # upper arm
    p.poly([(cx + 15, 50), (cx + 24, 54 - lift), (cx + 28, 57 - lift), (cx + 19, 56)], 0)  # forearm
    p.disc(cx + 27, 55 - lift, 4, 10, ry=3)                          # hand, on the end of it
    p.r(cx - 26, 50, 14, 4, 5)                                       # papers she glances at
    p.r(cx - 26, 50, 14, 1, 4)
    p.r(0, 54, 128, 10, 1).r(0, 54, 128, 2, 4)                       # the desk
    p.r(28, 57, 72, 5, 1).disc(64, 59, 5, 7, ry=3).disc(64, 59, 3, 2, ry=2)
    p.r(0, 48, 18, 6, 9).disc(9, 51, 4, 5, ry=3)                     # live bug: a dot, not fake text
    for i in range(5):                                                # lower third, coloured blocks drifting past
        x = (i * 31 - k * 9) % 150 - 12
        p.r(x, 60, 18, 3, (3, 7, 4, 3, 9)[i])
    return p.a


def _weather(k):
    """A weather map of an invented island: sun in the west, cloud and rain drifting east."""
    p = Px(128, 64, 2)
    for y in range(64):                                               # sea, deeper at the edges
        p.r(0, y, 128, 1, 1 if y < 5 or y > 58 else 2)
    for x, y in ((8, 12), (20, 52), (104, 8), (116, 44), (96, 56), (14, 34)):
        p.r(x, y, 7, 1, 3).r(x + 2, y + 2, 4, 1, 3)
    land = [(34, 14), (46, 6), (62, 9), (70, 3), (84, 8), (92, 16), (88, 26), (96, 34),
            (90, 46), (76, 52), (70, 60), (56, 56), (46, 60), (36, 50), (28, 42), (32, 30), (26, 22)]
    p.poly([(x + 2, y + 2) for x, y in land], 1)                      # coast shadow
    p.poly(land, 12)
    p.poly([(40, 16), (54, 11), (64, 15), (60, 28), (46, 30), (38, 24)], 13)
    p.poly([(58, 34), (76, 30), (84, 40), (76, 50), (60, 48), (54, 40)], 13)
    for x, y in ((58, 22), (66, 18), (63, 28), (70, 25)):             # the mountain spine
        p.poly([(x - 6, y + 6), (x, y - 5), (x + 6, y + 6)], 11)
        p.poly([(x - 2, y), (x, y - 5), (x + 2, y)], 5)
    p.disc(48, 42, 6, 3, ry=4).disc(80, 20, 5, 3, ry=3)              # lakes
    sx, sy = 38, 18                                                   # sun over the west coast
    for a in range(0, 360, 45):
        r0, r1 = 8, 11 + (2 if (a // 45 + k) % 2 else 0)
        p.line(sx + r0 * math.cos(math.radians(a + k * 6)), sy + r0 * math.sin(math.radians(a + k * 6)),
               sx + r1 * math.cos(math.radians(a + k * 6)), sy + r1 * math.sin(math.radians(a + k * 6)), 7, 2)
    p.disc(sx, sy, 8, 7).disc(sx - 2, sy - 2, 5, 6)
    cx = 76 + k * 6                                                   # the front moving through
    _cloud(p, cx, 34, 1.15)
    for i, x in enumerate(range(cx - 12, cx + 14, 6)):
        y = 42 + ((i + k) % 3) * 3
        p.line(x, y, x - 3, y + 7, 4, 2)
    _cloud(p, 58 + k * 2, 52, .8)
    p.r(0, 0, 128, 4, 0).r(0, 4, 128, 2, 3)
    return p.a


def _poketch(k):
    """A Poketch advert: the watch itself, big, its screen cycling through apps."""
    p = Px(128, 64, 6)
    for i in range(9):                                                # sunburst behind the product
        if i % 2 == 0:
            a, b = math.radians(i * 40 + k * 3), math.radians(i * 40 + 20 + k * 3)
            p.poly([(64, 34), (64 + 95 * math.cos(a), 34 + 95 * math.sin(a)),
                    (64 + 95 * math.cos(b), 34 + 95 * math.sin(b))], 5 if i % 4 else 7)
    p.r(0, 56, 128, 8, 9).r(0, 56, 128, 2, 0)
    for x in range(6, 128, 16):                                       # confetti dots on the banner
        p.disc(x + (k % 2) * 2, 60, 2, 6)
    cx, cy = 64, 31 + (1 if k % 2 else 0)                             # the watch bobs gently
    p.poly([(cx - 9, cy - 22), (cx + 9, cy - 22), (cx + 13, 0), (cx - 13, 0)], 9)      # straps
    p.poly([(cx - 9, cy + 20), (cx + 9, cy + 20), (cx + 12, 58), (cx - 12, 58)], 9)
    p.poly([(cx - 5, cy - 22), (cx + 1, cy - 22), (cx - 2, 0), (cx - 8, 0)], 8)
    for y in (4, 10, 16):
        p.disc(cx, y, 2, 0)
    p.r(cx - 24, cy - 21, 48, 42, 0)                                  # case
    p.r(cx - 22, cy - 19, 44, 38, 8)
    p.r(cx - 22, cy - 19, 44, 4, 7).r(cx - 22, cy + 15, 44, 4, 9)
    p.r(cx + 24, cy - 8, 5, 7, 1).r(cx + 24, cy + 2, 5, 7, 1)         # buttons
    p.r(cx - 17, cy - 14, 34, 28, 0).r(cx - 15, cy - 12, 30, 24, 4)   # screen
    if k % 4 == 0:                                                    # a clock
        p.disc(cx, cy, 10, 5).ring(cx, cy, 10, 1, t=2)
        p.line(cx, cy, cx, cy - 7, 0, 2).line(cx, cy, cx + 6, cy + 3, 9, 2).disc(cx, cy, 2, 0)
    elif k % 4 == 1:                                                  # a counter's big pips
        for i in range(6):
            p.disc(cx - 10 + (i % 3) * 10, cy - 5 + (i // 3) * 10, 4, 9 if i < 4 else 3)
    elif k % 4 == 2:                                                  # a map with a route
        p.poly([(cx - 13, cy + 8), (cx - 6, cy - 8), (cx + 2, cy - 10), (cx + 12, cy - 2),
                (cx + 8, cy + 9), (cx - 2, cy + 6)], 13)
        p.line(cx - 8, cy + 6, cx - 1, cy, 9, 2).line(cx - 1, cy, cx + 7, cy - 5, 9, 2)
        p.disc(cx + 7, cy - 5, 3, 7)
    else:                                                             # a heart
        p.disc(cx - 5, cy - 4, 6, 9).disc(cx + 5, cy - 4, 6, 9)
        p.poly([(cx - 11, cy - 2), (cx + 11, cy - 2), (cx, cy + 11)], 9)
        p.disc(cx - 5, cy - 6, 2, 5)
    for x, y, s in ((24, 14, 1), (102, 10, 1), (110, 40, 1), (18, 44, 1)):   # sparkles, taking turns
        if (x + k * 7) % 3:
            p.r(x - 1, y - 6, 2, 12, 5).r(x - 6, y - 1, 12, 2, 5).disc(x, y, 2, 7)
    return p.a


def _skyline(k, dusk=False):
    """The city itself: the TV tower, the fountain and a train of clouds crossing."""
    p = Px(128, 64, 14 if dusk else 3)
    bands = (0, 14, 14, 9, 8) if dusk else (2, 3, 3, 4, 4)
    for i, c in enumerate(bands):
        p.r(0, i * 8, 128, 8, c)
    if dusk:
        p.disc(104, 13, 7, 6).disc(101, 11, 6, bands[1])             # a crescent moon
    else:
        p.disc(106, 12, 8, 7).disc(104, 10, 5, 6)
    _cloud(p, 12 + k * 13, 10, .9, c=15 if dusk else 5, shade=14 if dusk else 4)
    _cloud(p, 86 - k * 8, 17, .7, c=15 if dusk else 5, shade=14 if dusk else 4)
    for x, w, h, c in ((0, 17, 26, 1), (15, 12, 36, 0), (82, 14, 31, 0), (98, 11, 22, 1), (112, 16, 39, 0)):
        p.r(x, 58 - h, w, h, c).r(x, 58 - h, w, 3, 14 if dusk else 2)
        for wy in range(62 - h, 55, 6):
            for wx in range(x + 2, x + w - 2, 5):
                p.r(wx, wy, 3, 3, 6 if (wx * 3 + wy + k) % 4 else (14 if dusk else 3))
    p.r(30, 34, 18, 24, 5).r(30, 34, 18, 4, 3)                        # a white block with teal trim
    for wy in (41, 47, 53):
        for wx in (33, 38, 43):
            p.r(wx, wy, 3, 4, 1)
    p.r(52, 26, 28, 32, 5)                                            # Jubilife TV, screen and all
    p.r(50, 22, 32, 6, 0).r(54, 30, 24, 13, 0).r(56, 32, 20, 9, 3)
    p.disc(66, 36, 4, 5, ry=3)
    p.r(52, 45, 28, 3, 3).r(62, 50, 8, 8, 2)
    p.line(66, 22, 66, 3, 0, 2).line(58, 12, 74, 12, 0, 1).line(60, 18, 72, 18, 0, 1)
    p.disc(66, 3, 4 if k % 2 == 0 else 2, 9)
    p.r(0, 57, 128, 7, 12).r(0, 57, 128, 2, 13)                       # the lawn
    p.disc(38, 60, 10, 3, ry=3).disc(38, 60, 7, 4, ry=2)             # the fountain, jet rising and falling
    h = (10, 14, 12, 8)[k]
    p.line(38, 60, 38, 60 - h, 4, 3)
    for dx in (-7, -4, 4, 7):
        p.line(38, 62 - h, 38 + dx, 59, 4, 1)
    for x in (12, 22, 92, 104, 118):                                  # street trees
        p.r(x, 52, 2, 6, 11).disc(x + 1, 49, 6, 12).disc(x - 1, 47, 4, 13)
    return p.a


def _broadcast():
    """Sixteen slow frames: news, weather, a Poketch advert and the skyline at dusk."""
    return [_presenter(k) for k in range(4)] + [_weather(k) for k in range(4)] + \
           [_poketch(k) for k in range(4)] + [_skyline(k, dusk=k >= 2) for k in range(4)]


def _eye(p, open_, look=0, ring=0):
    """The violet Eclipse eye, drawn at a size the plaza can read."""
    cx, cy = 64 + look, 32
    if ring:
        p.ring(64, 32, 27 + ring * 3, 14, ry=21 + ring * 2, t=2)
        p.ring(64, 32, 34 + ring * 3, 1, ry=26 + ring * 2, t=2)
    for y in range(64):                                               # almond lids
        for x in range(128):
            u = (x - 64) / 46
            if abs(u) < 1 and abs(y - cy) < open_ * (1 - u * u) ** .62:
                p.p(x, y, 15)
    if open_ > 3:
        p.disc(cx, cy, min(17, open_ + 3), 14, ry=min(17, open_))
        # the iris keeps its violet; the pupil is the dark of the screen itself
        p.disc(cx, cy, min(15, open_ + 1), 14, ry=min(15, open_))
        p.disc(cx, cy, 7, 0, ry=min(9, open_))
        p.disc(cx - 4, cy - 5, 3, 5)
        p.disc(cx + 5, cy + 4, 2, 15)
    for x in range(18, 111):                                          # lid lines
        u = (x - 64) / 46
        if abs(u) < 1:
            h = open_ * (1 - u * u) ** .62
            p.r(x, cy - h - 2, 1, 3, 14).r(x, cy + h, 1, 3, 14)
    return p


def _eclipse():
    """Seventeen frames: a short tear, then the open eye for as long as the loop lasts."""
    out = []
    base = _skyline(2, dusk=True)
    a = base.copy()
    for i, y in enumerate(range(4, 64, 7)):
        a[y:y + 3] = np.roll(a[y:y + 3], 14 * (1 if i % 2 else -1), axis=1)
        a[y:y + 1, ::3] = 14
    a[26:38, 20:108] = 0
    out.append(a)
    dark = Px(128, 64, 0)
    dark.r(14, 31, 100, 2, 14).disc(64, 32, 3, 15)
    out.append(dark.a)
    # Saros talks under this, so the opening is quick and everything after it is small:
    # the iris drifts across the crowd, one slow blink, and the rings breathe.
    for open_, look, ring in ((8, 0, 0), (17, 0, 1), (19, -4, 1), (19, -8, 2), (19, -8, 2),
                              (19, -3, 3), (19, 2, 3), (19, 7, 2), (19, 7, 2), (19, 3, 1),
                              (19, 0, 1), (10, 0, 1), (4, 0, 1), (12, 0, 2), (19, 0, 2)):
        p = Px(128, 64, 0)
        for x, y in ((10, 8), (24, 52), (112, 12), (104, 54), (8, 36), (120, 34)):
            p.disc(x, y, 1.5, 14)
        out.append(_eye(p, open_, look, ring).a)
    return out


# Both films share one palette, size and format, which is what makes a swap cheap. The engine hook the
# rally needs (C belongs to the parent): in src/overlay005/texture_resource_manager.c, a
# TextureResourceManager_Swap(manager, "jcn_screen", "jcn_eclipse") that finds the jcn_screen slot,
# frees its narcData, reads the fldtanime member whose table name is jcn_eclipse into that slot, points
# textureResource at it and resets currentFrame/frameCounter -- textureData and textureSize stay, since
# the destination texture never changes. A script command wrapping it lets the rally cut the channel
# over mid-scene and cut it back after. Loading by flag alone wouldn't do, because the takeover has to
# happen while the player is watching.
FILMS = {"jcn_screen": (_broadcast, 28), "jcn_eclipse": (_eclipse, 22)}


def textures():
    """{name: kit.tex(...)}: ground at about sixteen texels a tile, closer things up to twice that."""
    out = {}

    pave = Px(32, 32, 2)                                              # two tiles, running bond
    for row in range(4):
        y = row * 8
        for k in range(-1, 3):
            x = k * 16 + (row % 2) * 8
            tone = 2 if (row + k) % 2 else 3
            pave.r(x, y, 16, 8, tone)
            pave.r(x, y, 16, 1, 0).r(x, y, 1, 8, 0)                  # joints, one texel
            pave.r(x + 1, y + 1, 15, 1, 4 if tone == 3 else 3)
            pave.r(x + 1, y + 7, 15, 1, 1)
    out["jcn_pave"] = kit.tex(pave.a, "939eb0 a6b0c0 b0b9c8 b6bfcc c6cdd8")

    road = Px(64, 64, 2)                                              # calm asphalt over four tiles, near-flat
    # Platinum's road was one flat colour. The update is a breath of variation, not a pattern:
    # two broad tonal drifts whose edges step, and a few pale flecks in the aggregate.
    road.poly([(0, 0), (34, 0), (28, 14), (36, 26), (18, 34), (0, 28)], 3)
    for x, y in ((9, 12), (27, 7), (51, 22), (15, 41), (38, 55), (58, 47), (6, 58), (46, 36)):
        road.r(x, y, 2, 1, 4)
    out["jcn_road"] = kit.tex(road.a, "565f6c 5d6674 626b78 67707d 8a939f")

    kerb = Px(32, 16, 3)                                              # kerb stones, one a tile along the run
    kerb.r(0, 0, 32, 4, 5).r(0, 4, 32, 8, 3).r(0, 12, 32, 4, 2)
    kerb.r(0, 0, 1, 16, 2)                                           # one faint joint a repeat
    out["jcn_kerb"] = kit.tex(kerb.a, "596274 7d8798 99a3b3 b6bfcc cbd2dd e0e5ec")

    face = Px(32, 16, 2)                                              # the kerb's vertical face, in shade
    for x in (0, 16):
        face.r(x, 0, 16, 16, 0).r(x + 1, 2, 14, 12, 2).r(x + 1, 2, 14, 2, 4).r(x + 1, 11, 14, 3, 1)
    out["jcn_kface"] = kit.tex(face.a, "333a47 4b5465 626d80 7d8798 a7b0bf")

    gut = Px(64, 16, 1)                                               # gutter, a dark channel beside the kerb
    gut.r(0, 0, 64, 3, 0).r(0, 3, 64, 2, 2).r(0, 12, 64, 4, 2)
    out["jcn_gutter"] = kit.tex(gut.a, "414958 4d5664 596372 798292")

    paint = Px(16, 16, 2)                                             # road paint, warm white and a little worn
    paint.r(0, 0, 16, 2, 1).r(0, 14, 16, 2, 1).r(3, 6, 3, 1, 1).r(11, 10, 2, 1, 1).r(7, 3, 4, 1, 3)
    out["jcn_paint"] = kit.tex(paint.a, "8d94a0 b9bec2 e6e4d8 f4f2e6")

    col = Px(16, 16)                                                  # plain cells: 0 white 1 pale 2 grey 3 slate
    for i in range(16):                                               # 4 ink 5 teal 6 blue 7 soil 8 leaf 9 brass ...
        col.r((i % 4) * 4, (i // 4) * 4, 4, 4, i)
    out["jcn_col"] = kit.tex(col.a, "f2f5f7 d4dbe3 9aa4b2 556072 232b3a 1f6f79 27567f 4a3a2e "
                                    "2f5d3c b08a3e c8cfd8 707b8c 17303c 7a5a40 e6ebf0 10141e", two_sided=True)

    metal = Px(32, 32, 3)                                             # painted lamp metal, white over grey
    for x in range(32):
        metal.r(x, 0, 1, 32, 5 if x < 7 else 4 if x < 15 else 3 if x < 24 else 1)
    metal.r(0, 28, 32, 4, 1).r(0, 0, 32, 2, 5)
    out["jcn_metal"] = kit.tex(metal.a, "39424f 626d7c 8b95a4 aeb7c1 d2d9e0 f0f3f5")

    glass = Px(32, 32, 1)                                             # lantern glass, cool by day
    glass.r(0, 0, 32, 32, 1).r(3, 2, 26, 28, 2)
    glass.r(3, 2, 7, 28, 4)                                           # sky on one side of the pane
    glass.r(13, 12, 6, 10, 3)                                         # the bulb, a plain warm core
    glass.frame(0, 0, 32, 32, 0, 3).r(15, 0, 2, 32, 0)
    out["jcn_lamp"] = kit.tex(glass.a, "252c36 8fa0aa b9c6cc e3d3a2 dfe9ec fffff2", lit=False)

    cap = Px(32, 32, 2)                                               # one face of a lamp cap, lit down its middle
    for x in range(32):
        cap.r(x, 0, 1, 32, 0 if x < 3 or x > 28 else 1 if x < 8 or x > 23 else 3 if 12 <= x <= 19 else 2)
    cap.r(0, 27, 32, 5, 0).r(0, 24, 32, 3, 1).r(13, 0, 6, 4, 4)
    out["jcn_cap"] = kit.tex(cap.a, "2c333f 4c5665 707b8c 9aa4b2 c3cad2")

    sett = Px(32, 32, 1)                                              # stone setts where a street meets the plaza
    for row in range(4):
        for k in range(-1, 5):
            x, y = k * 8 + (row % 2) * 4, row * 8
            sett.r(x, y, 8, 8, (2, 3, 2, 4)[(row * 2 + k) % 4])
            sett.r(x, y, 8, 1, 0).r(x, y, 1, 8, 0).r(x + 1, y + 1, 7, 1, 5)
    out["jcn_sett"] = kit.tex(sett.a, "626c7c 7e8898 939dac 9fa9b8 aab3c0 c2c9d3")

    frame = Px(32, 32, 1)                                             # the screen's casing: dark blue-grey, teal pinstripe
    frame.r(0, 0, 32, 5, 4).r(0, 5, 32, 2, 5).r(0, 24, 32, 8, 0)
    for x in (4, 28):
        frame.disc(x, 16, 2, 4)
    out["jcn_frame"] = kit.tex(frame.a, "141a26 232c3d 333f55 4b5a72 7c8aa0 1f7d8a")

    def bed_picture(main, second):
        bed = Px(64, 32, 1)
        for i in range(52):
            bed.disc((i * 13 + 5) % 62, (i * 11 + 4) % 29, 4, (1, 2, 1, 3)[i % 4], ry=3)
        for i in range(26):
            x, y = 4 + (i * 17 + 6) % 57, 4 + (i * 13) % 25
            c = main if i % 3 else second
            bed.disc(x, y, 3.2, c, ry=2.8).disc(x - 1, y - 1, 1.5, 5).disc(x, y, 1.1, 4)
        return bed.a

    bed_pal = "3c2f26 26513a 326644 44804f f2c84e f6f1e2 4a7fc4 d95a4e"
    out["jcn_bed"] = kit.tex(bed_picture(6, 5), bed_pal)              # blue and white, the TV colours
    out["jcn_bed2"] = kit.tex(bed_picture(7, 5), bed_pal)             # coral and white by the Terminal

    def clump_picture(main):
        clump = Px(32, 32, 0)
        for x, y, r, c in ((9, 24, 8, 1), (23, 24, 8, 1), (16, 19, 9, 2), (8, 17, 6, 2), (24, 16, 6, 3), (16, 25, 8, 1)):
            clump.disc(x, y, r, c, ry=r * .8)
        for x, y, c in ((8, 13, main), (16, 8, main), (24, 12, 5), (12, 20, 5), (21, 21, main), (16, 15, main)):
            clump.line(16, 30, x, y + 3, 1, 1)
            clump.disc(x, y, 4, c, ry=3.5).disc(x - 1, y - 1, 2, 5).disc(x, y, 1.4, 4)
        return clump.a

    out["jcn_clump"] = kit.tex(clump_picture(6), "000000 26513a 326644 44804f f2c84e f6f1e2 4a7fc4 d95a4e",
                               kind="cut", two_sided=True)
    out["jcn_clump2"] = kit.tex(clump_picture(7), "000000 26513a 326644 44804f f2c84e f6f1e2 4a7fc4 d95a4e",
                                kind="cut", two_sided=True)

    water = []
    for k in range(6):                                                # basin water, slow rings from the middle
        w = Px(64, 64, 1)
        w.disc(32, 32, 31, 2).disc(32, 32, 23, 1).disc(32, 32, 13, 2)
        for i in range(3):
            r = 7 + ((i * 9 + k * 3) % 24)
            w.ring(32, 32, r, 3, ry=r * .9, t=2)
            w.ring(32, 32, r + 3, 0, ry=(r + 3) * .9, t=1.2)
        for x, y in ((13, 18), (48, 12), (52, 44), (16, 50)):
            w.r(x + (k % 3), y, 6, 1, 4)
        water.append(w.a)
    out["jcn_water"] = kit.tex(water[0], "17506e 1f6f96 2b8fb4 55b8d4 a5e2ee", frames=water, ticks=8)

    foam = []
    for k in range(6):                                                # foam where the jet lands, and at the rim
        f = Px(64, 64, 0)
        f.disc(32, 32, 10 + (k % 3), 2, ry=9)
        f.disc(32, 32, 7, 3, ry=6)
        for i in range(14):
            a = math.radians(i * 26 + k * 11)
            f.disc(32 + (11 + (i % 3) * 2) * math.cos(a), 32 + 10 * math.sin(a), 2.6, 3 if i % 2 else 1)
            f.disc(32 + 29 * math.cos(a + .3), 32 + 26 * math.sin(a + .3), 2, 1)
        f.ring(32, 32, 17 + k, 1, ry=15 + k, t=1.6)
        foam.append(f.a)
    out["jcn_foam"] = kit.tex(foam[0], "000000 bfe6ef e8f6f8 ffffff", kind="cut", frames=foam, ticks=8)

    shade = np.zeros((32, 32), int)                                   # a soft contact shadow
    for y in range(32):
        for x in range(32):
            d = math.hypot((x - 15.5) / 15.5, (y - 15.5) / 15.5)
            shade[y, x] = 0 + 8 * max(0, min(31, round((1 - d) ** 1.4 * 26))) if d < 1 else 0
    out["jcn_shade"] = kit.tex(shade, "141a26 " * 8, "soft", lit=False)

    for name, (make, ticks) in FILMS.items():
        films = make()
        out[name] = kit.tex(films[0], SCREEN_PAL, lit=False, frames=films, ticks=ticks)
    return out


# --------------------------------------------------------------------------- geometry helpers

def _clip(pts, uvs, rect):
    """A convex flat polygon clipped to a chunk, with its uvs carried along."""
    x0, z0, x1, z1 = rect
    for axis, value, keep in ((0, x0, 1), (0, x1, -1), (1, z0, 1), (1, z1, -1)):
        out, out_uv = [], []
        for i in range(len(pts)):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            ua, ub = uvs[i], uvs[(i + 1) % len(uvs)]
            ina, inb = (a[axis] - value) * keep >= -1e-9, (b[axis] - value) * keep >= -1e-9
            if ina:
                out.append(a); out_uv.append(ua)
            if ina != inb:
                t = (value - a[axis]) / (b[axis] - a[axis])
                out.append(tuple(a[j] + (b[j] - a[j]) * t for j in range(2)))
                out_uv.append(tuple(ua[j] + (ub[j] - ua[j]) * t for j in range(2)))
        pts, uvs = out, out_uv
        if not pts:
            break
    return pts, uvs


class Drawer:
    """Draws in world tiles on one chunk's Piece, clipping flat work at the chunk's edges."""

    def __init__(self, piece, origin):
        self.p, self.ox, self.oz = piece, *origin
        self.rect = (self.ox, self.oz, self.ox + 32, self.oz + 32)

    def inside(self, x, z, m=0.0):
        return self.ox - m <= x < self.ox + 32 + m and self.oz - m <= z < self.oz + 32 + m

    def flat(self, mat, pts, y, uvs=None):
        """pts: a convex polygon in world x,z, wound like kit's flat()."""
        uvs = uvs or [(x / 2, z / 2) for x, z in pts]
        pts, uvs = _clip(list(pts), list(uvs), self.rect)
        for i in range(1, len(pts) - 1):
            tri = [pts[0], pts[i], pts[i + 1]]
            uv = [uvs[0], uvs[i], uvs[i + 1]]
            self.p.quad(mat, *[(x - self.ox, y, z - self.oz) for x, z in tri],
                        (tri[-1][0] - self.ox, y, tri[-1][1] - self.oz), [*uv, uv[-1]], (0, 1, 0))

    def rect_flat(self, mat, x0, z0, x1, z1, y, uvs=None):
        self.flat(mat, [(x0, z0), (x0, z1), (x1, z1), (x1, z0)], y, uvs)

    def face(self, mat, a, b, y0, y1, run=2.0, flip=False):
        """A vertical face along world segment a->b, facing away from the road's inside if flip is false.

        The caller gives the segment in outline order, so the visible side is the inside of the outline.
        """
        # clip the segment to the chunk by parameter
        lo, hi = 0.0, 1.0
        for axis, mn, mx in ((0, self.ox, self.ox + 32), (1, self.oz, self.oz + 32)):
            d = b[axis] - a[axis]
            if abs(d) < 1e-9:
                if not mn - 1e-9 <= a[axis] <= mx + 1e-9:
                    return
            else:
                t0, t1 = (mn - a[axis]) / d, (mx - a[axis]) / d
                lo, hi = max(lo, min(t0, t1)), min(hi, max(t0, t1))
        if hi - lo < 1e-6:
            return
        a, b = [tuple(a[j] + (b[j] - a[j]) * t for j in range(2)) for t in (lo, hi)]
        d = (b[0] - a[0], b[1] - a[1])
        n = (d[1], -d[0])
        ln = math.hypot(*n) or 1
        n = (n[0] / ln, 0, n[1] / ln)
        if flip:
            a, b, n = b, a, (-n[0], 0, -n[2])
        # u runs with the world coordinate along the segment, so stones line up across chunks
        axis = 0 if abs(d[0]) > abs(d[1]) else 1
        ua, ub = a[axis] / run, b[axis] / run
        A, B = (a[0] - self.ox, a[1] - self.oz), (b[0] - self.ox, b[1] - self.oz)
        # viewed from the inside, b is on the left hand, so b comes first
        self.p.quad(mat, (B[0], y1, B[1]), (B[0], y0, B[1]), (A[0], y0, A[1]), (A[0], y1, A[1]),
                    [(ub, 0), (ub, 1), (ua, 1), (ua, 0)], n)

    def quad(self, mat, pts, uvs=None, n=None):
        """A world-space quad: [(x, y, z)] top-left, bottom-left, bottom-right, top-right."""
        self.p.quad(mat, *[(x - self.ox, y, z - self.oz) for x, y, z in pts],
                    uvs or ((0, 0), (0, 1), (1, 1), (1, 0)), n)

    def box(self, mat, w, h, d, y, x, z, **kw):
        self.p.box(mat, w, h, d, y, x - self.ox, z - self.oz, **kw)


def _inset(outline, w):
    """The outline pushed inwards by w. The outlines run with the road on their left."""
    n = len(outline)
    out = []
    for i in range(n):
        normals = []
        for a, b in ((outline[i - 1], outline[i]), (outline[i], outline[(i + 1) % n])):
            d = (b[0] - a[0], b[1] - a[1])
            ln = math.hypot(*d)
            normals.append((d[1] / ln, -d[0] / ln))
        out.append((outline[i][0] + w * (normals[0][0] + normals[1][0]),
                    outline[i][1] + w * (normals[0][1] + normals[1][1])))
    return out


# The short arms are shared surfaces, so no kerb frames them; only the main cross has one.
SHARED_EDGES = {frozenset(e) for e in (
    ((172, 768), (162, 768)), ((162, 768), (162, 772)), ((162, 772), (172, 772)),
    ((177, 772), (183, 772)), ((183, 772), (183, 768)), ((183, 768), (177, 768)),
    ((172, 778), (162, 778)), ((162, 778), (162, 782)), ((162, 782), (172, 782)),
    ((177, 782), (183, 782)), ((183, 782), (183, 778)), ((183, 778), (177, 778)))}


def _square_ends(outer, inner, width, skip):
    """Inner points for one band, squared off where the next edge is skipped.

    A mitre is right where two kerbs meet, but where the kerb stops at a shared stone arm the
    mitre would poke a pale triangle into the setts and leave the corner open.
    """
    n = len(outer)
    skipped = [frozenset((outer[i], outer[(i + 1) % n])) in skip for i in range(n)]
    out = []
    for i in range(n):
        a, b = outer[i], outer[(i + 1) % n]
        e = (b[0] - a[0], b[1] - a[1])
        ln = math.hypot(*e) or 1
        normal = (e[1] / ln, -e[0] / ln)
        ia = (a[0] + width * normal[0], a[1] + width * normal[1]) if skipped[i - 1] else inner[i]
        ib = (b[0] + width * normal[0], b[1] + width * normal[1]) if skipped[(i + 1) % n] else inner[(i + 1) % n]
        out.append((ia, ib))
    return out


def _band(d, mat, outer, inner, y, run, skip=(), width=.28):
    """The strip between two outlines, one quad an edge, u running with the world."""
    ends = _square_ends(outer, inner, width, skip)
    for i in range(len(outer)):
        if frozenset((outer[i], outer[(i + 1) % len(outer)])) in skip:
            continue
        a, b = outer[i], outer[(i + 1) % len(outer)]
        ia, ib = ends[i]
        axis = 0 if abs(b[0] - a[0]) > abs(b[1] - a[1]) else 1
        pts = [a, b, ib, ia]
        # kit's flat winding: the outline runs with the road on its left, which is already that order
        uvs = [(a[axis] / run, 0), (b[axis] / run, 0), (b[axis] / run, 1), (a[axis] / run, 1)]
        d.flat(mat, pts, y, uvs)


def streets(d):
    """Asphalt, gutter, kerb and paint for the whole road plan, clipped to this chunk."""
    # One system: the main cross is asphalt with markings, the short arms to the Mart, the Center
    # and the school are unmarked stone shared surfaces, and the south-west rectangle is just plaza.
    for x0, z0, x1, z1 in ROADS[:3]:
        d.rect_flat("jcn_road", x0, z0, x1, z1, ROAD_Y,
                    [(x0 / 4, z0 / 4), (x0 / 4, z1 / 4), (x1 / 4, z1 / 4), (x1 / 4, z0 / 4)])
    for x0, z0, x1, z1 in ROADS[3:7]:
        d.rect_flat("jcn_sett", x0, z0, x1, z1, GROUND)
    d.rect_flat("jcn_pave", 138, 790, 147, 793, GROUND)
    for outline in OUTLINES[:1]:
        kerb, gutter = _inset(outline, .28), _inset(outline, .66)
        # the gutter band's outer line is the inset, so it takes the outline's edge names
        # the gutter band's outer line is the inset, so it takes the outline's edge names
        gutter_skip = {frozenset((kerb[i], kerb[(i + 1) % len(kerb)])) for i in range(len(kerb))
                       if frozenset((outline[i], outline[(i + 1) % len(outline)])) in SHARED_EDGES}
        _band(d, "jcn_gutter", kerb, gutter, ROAD_Y + .004, 4.0, skip=gutter_skip, width=.38)
        _band(d, "jcn_kerb", outline, kerb, GROUND + .006, 2.0, skip=SHARED_EDGES)
        for i, (a, b) in enumerate(_square_ends(outline, kerb, .28, SHARED_EDGES)):
            if frozenset((outline[i], outline[(i + 1) % len(outline)])) not in SHARED_EDGES:
                d.face("jcn_kface", a, b, ROAD_Y, GROUND + .006)
    # The stone arms sit at the paving's height, so each one gets a riser where it meets the avenue.
    for a, b in (((172, 768), (172, 772)), ((177, 772), (177, 768)),
                 ((172, 778), (172, 782)), ((177, 782), (177, 778))):
        d.face("jcn_kface", a, b, ROAD_Y, GROUND)

    def dash(x0, z0, x1, z1):
        d.rect_flat("jcn_paint", x0, z0, x1, z1, ROAD_Y + .012, [(0, 0), (0, 1), (1, 1), (1, 0)])

    # Where a street ends, stone setts carry it into the plaza instead of the asphalt stopping dead.
    # The apron sits half a step up, the way a dropped kerb does, and no centre line runs into it.
    for x0, z0, x1, z1 in ((172, 745, 177, 746.7), (172, 793.3, 177, 795), (135, 757, 136.7, 761),
                           (184.3, 757, 186, 761)):
        d.rect_flat("jcn_sett", x0, z0, x1, z1, .985)

    # Centre lines on the main cross only, broken at junctions, crossings and aprons.
    for z in (748.6, 750.8, 752.8, 786.2, 788.4, 790.6):
        dash(174.42, z, 174.58, z + 1.1)
    for a, b in ((138.4, 167.8), (180.4, 182.2)):
        for x in np.arange(a, b, 2.2):
            dash(x, 758.92, x + 1.1, 759.08)

    def across_avenue(zc):
        """A zebra over the avenue. Stripes run with the traffic and stop at the kerb."""
        for x in np.arange(172.4, 176.5, .78):
            dash(x, zc - .78, x + .42, zc + .78)

    def across_street(xc, z0, z1):
        for z in np.arange(z0 + .3, z1 - .4, .78):
            dash(xc - .78, z, xc + .78, z + .40)

    # Crossings at the three junctions people actually use, and only where both landings are open
    # pavement: the main street by Jubilife TV, then the avenue in front of the Mart and the Center.
    # The short side streets east of the avenue end in a sliver behind those roofs, so nobody is
    # invited to cross there.
    across_avenue(755.7)
    across_street(170.2, 757, 761)
    across_street(178.8, 757, 761)
    across_avenue(766.7)
    across_avenue(776.7)


def lamp(d, x, z):
    """The original lantern redrawn in its own shape: a diamond head, a pyramid cap and a finial.

    Platinum's lamp is turned 45 degrees, so from the game's camera you read two glass faces and a
    pointed cap rather than a box. Keeping that silhouette matters more than any detail on it.
    """
    d.rect_flat("jcn_shade", x - .5, z - .38, x + .5, z + .5, GROUND + .012,
                [(0, 0), (0, 1), (1, 1), (1, 0)])
    d.box("jcn_col", .44, .12, .44, GROUND, x, z, cell=3)                  # foot
    d.box("jcn_col", .28, .20, .28, GROUND + .12, x, z, cell=3)            # plinth
    d.box("jcn_col", .13, 1.62, .13, 1.30, x, z, cell=3)             # the post, dark against the slabs
    d.box("jcn_metal", .22, .08, .22, 2.86, x, z)                    # collar
    points = [(0, 1), (1, 0), (0, -1), (-1, 0)]                      # south, east, north, west
    lo, hi, y0, y1 = .32, .44, 2.98, 3.62
    for i in range(4):
        a, b = points[i], points[(i + 1) % 4]
        n = ((a[0] + b[0]) / 2, 0, (a[1] + b[1]) / 2)
        d.quad("jcn_lamp", [(x + a[0] * hi, y1, z + a[1] * hi), (x + a[0] * lo, y0, z + a[1] * lo),
                            (x + b[0] * lo, y0, z + b[1] * lo), (x + b[0] * hi, y1, z + b[1] * hi)], n=n)
        # the cap, one shaded face at a time
        d.quad("jcn_cap", [(x, 4.24, z), (x + a[0] * .50, y1 + .05, z + a[1] * .50),
                           (x + b[0] * .50, y1 + .05, z + b[1] * .50), (x, 4.24, z)],
               [(.5, 0), (0, 1), (1, 1), (.5, 0)], (n[0], .75, n[2]))
    for sx, sz in points:                                            # corner bars and the head rails
        d.box("jcn_col", .07, y1 - y0 + .08, .07, y0 - .04, x + sx * .395, z + sz * .395, cell=4)
    for r, y in ((.37, y0 - .06), (.49, y1)):
        for i in range(4):
            a, b = points[i], points[(i + 1) % 4]
            d.quad("jcn_col", [(x + a[0] * r, y + .07, z + a[1] * r), (x + a[0] * r, y, z + a[1] * r),
                               (x + b[0] * r, y, z + b[1] * r), (x + b[0] * r, y + .07, z + b[1] * r)],
                   [((4 % 4 + .5) / 4, (4 // 4 + .5) / 4)] * 4)
    d.box("jcn_col", .06, .34, .06, 4.20, x, z, cell=4)              # finial
    with d.p.at(x - d.ox, 4.58, z - d.oz):
        d.p.tube("jcn_col", [(.001, -.08), (.08, -.02), (.05, .07), (.001, .16)], n=8, rate=(.25, 1))


def fountain_water(d, cx, cz):
    """Clean moving water and foam inside the original stone basin, which stays where it was."""
    hex_ = [(cx - 1.6, cz), (cx - .8, cz + 1.39), (cx + .8, cz + 1.39),
            (cx + 1.6, cz), (cx + .8, cz - 1.39), (cx - .8, cz - 1.39)]
    for mat, y in (("jcn_water", 1.485), ("jcn_foam", 1.505)):
        uvs = [((x - cx) / 3.2 + .5, (z - cz) / 2.78 + .5) for x, z in hex_]
        # fan from the middle, in flat()'s winding
        for i in range(6):
            a, b = hex_[(i + 1) % 6], hex_[i]
            d.flat(mat, [(cx, cz), a, b], y, [(.5, .5), uvs[(i + 1) % 6], uvs[i]])


def flower_bed(d, x0, z0, x1, z1, flip=False, kind=""):
    """A raised stone planter in the same language as the city's shrub boxes."""
    d.rect_flat("jcn_shade", x0 - .14, z0 - .08, x1 + .18, z1 + .26, GROUND + .012,
                [(0, 0), (0, 1), (1, 1), (1, 0)])
    w, dep = x1 - x0, z1 - z0
    d.box("jcn_kface", w, .30, dep, GROUND, (x0 + x1) / 2, (z0 + z1) / 2)
    d.box("jcn_kface", w + .08, .06, dep + .08, GROUND + .30, (x0 + x1) / 2, (z0 + z1) / 2)
    m = .13
    u = (1, 0) if flip else (0, 1)
    d.rect_flat("jcn_bed" + kind, x0 + m, z0 + m, x1 - m, z1 - m, GROUND + .375,
                [(u[0], 0), (u[0], 1), (u[1], 1), (u[1], 0)])
    n = max(1, round(w / .75))
    rows = 2 if dep > .95 else 1
    for r in range(rows):
        for i in range(n):
            x = x0 + w * (i + .5) / n + (.08 if r else -.05)
            z = z0 + dep * (r + .5) / rows
            cw, h = .98, .58
            d.quad("jcn_clump" + kind, [(x - cw / 2, 1.36 + h, z - .07), (x - cw / 2, 1.36, z + .05),
                                        (x + cw / 2, 1.36, z + .05), (x + cw / 2, 1.36 + h, z - .07)],
                   [(1, 0), (1, 1), (0, 1), (0, 0)] if (i + r + flip) % 2 else None, (0, .35, 1))


def tv_screen(d):
    """The live screen in Jubilife TV's own opening: x 161.5..167.5, y 5.44..8.0, front at z 751.94."""
    x0, x1, y0, y1, z = 161.5, 167.5, 5.44, 8.0, 751.94
    # a casing that stands a little proud of the bevel, so the picture sits in something
    d.box("jcn_frame", 6.44, .22, .30, y1 - .02, 164.5, z + .10)     # head
    d.box("jcn_frame", 6.44, .30, .34, y0 - .28, 164.5, z + .12)     # sill, deeper than the head
    for x in (x0 - .11, x1 + .11):
        d.box("jcn_frame", .22, y1 - y0 + .5, .30, y0 - .28, x, z + .10)
    d.box("jcn_col", 6.44, .07, .06, y0 - .35, 164.5, z + .24, cell=5)   # teal strip under the sill
    for x in (162.2, 164.5, 166.8):                                  # brackets back to the facade
        d.box("jcn_col", .12, .12, .34, y0 - .42, x, z + .02, cell=4)
    d.quad("jcn_col", [(x0 - .04, y1 + .04, z + .055), (x0 - .04, y0 - .04, z + .055),
                       (x1 + .04, y0 - .04, z + .055), (x1 + .04, y1 + .04, z + .055)],
           [((15 % 4 + .5) / 4, (15 // 4 + .5) / 4)] * 4, (0, 0, 1))    # dark glass margin
    d.quad("jcn_screen", [(x0 + .06, y1 - .06, z + .085), (x0 + .06, y0 + .06, z + .085),
                          (x1 - .06, y0 + .06, z + .085), (x1 - .06, y1 - .06, z + .085)], n=(0, 0, 1))


def trail_end(d):
    """Route 202's trail where it reaches the foot of Jubilife's stairs, from the route's own polygons."""
    mats = {r202_trail.DIRT_MAT: "nsand", r202_trail.EDGE_MAT: "nsandp"}
    for mat, pts, uvs, y, (lo, hi) in r202_trail.trail_polygons(-2.02, 0.0):
        world = [(160 + x, 800 + z) for x, z in pts]
        # the route lays its dirt a hair over the turf; the height is the same one it uses
        height = r202_layout.surface(pts[0][0], min(max(pts[0][1], lo + 1e-6), hi - 1e-6)) + y
        # trail polygons wind the other way round from kit's flat()
        d.flat(mats[mat], [world[0], *reversed(world[1:])], height, [uvs[0], *reversed(uvs[1:])])


# --------------------------------------------------------------------------- the chunks

def build(cid, defs):
    origin = CHUNKS[cid]
    ox, oz = origin
    chunk = city_kit.Chunk(cid)
    piece = kit.Piece(defs)
    d = Drawer(piece, origin)

    paving, trim = [], []
    for me in chunk.meshes:
        tex = chunk.materials[me["material"]].get("texture")
        if tex not in ("c1_g1", "c1_r1_k1"):
            continue
        for kind in ("quads", "tris"):
            for f in me.get(kind, []):
                pts = [(ox + me["positions"][i][0], oz + me["positions"][i][2]) for i in f]
                if tex == "c1_g1":
                    paving.append(pts)
                elif all(161.5 <= x <= 171.5 and 761.5 <= z <= 767.5 for x, z in pts):
                    trim.append(pts)          # the fountain lawn's stone border, not a road corner

    gone = {"c1_g1", "c1_r1", "c1_r1_ud", "c1_r1_lr", "c1_r1_k1", "c1_r1_k2", "c1_r1_s1",
            "c1_o02", "c1_o02b"}
    textures_by_mat = {n: m.get("texture") for n, m in chunk.materials.items()}

    def drop(material, middle, corners):
        tex = textures_by_mat.get(material)
        if tex not in gone:
            return False
        # the road texture also makes the dark foot of the city plateau; only the streets go
        return tex != "c1_r1" or middle[1] > .5

    chunk.drop(drop)

    if cid == "016":
        # The paving south of the fountain lawn and the setts below it meet at the chunk border
        # with the same endpoints and height, yet the renderer still leaves a hairline of void
        # between two chunks at a glancing angle. This unclipped paving underlay spans the
        # border a little way into 015 and runs under the whole lawn, so any such hairline (and
        # the dots beside the lawn's raised stone border) shows paving, never black. Everything
        # real sits above it.
        pts = [(161, 761), (161, 768.25), (172, 768.25), (172, 761)]
        d.quad("jcn_pave", [(x, GROUND - .015, z) for x, z in pts],
               [(x / 2, z / 2) for x, z in pts], (0, 1, 0))
    for pts in paving:
        d.flat("jcn_pave", pts, GROUND)
    for pts in trim:
        d.flat("jcn_kerb", pts, GROUND + .008)
    streets(d)
    for x, z in LAMPS:
        if d.inside(x, z):
            lamp(d, x, z)
    for cx, cz in FOUNTAINS:
        if d.inside(cx, cz):
            fountain_water(d, cx, cz)
    if cid == "016":
        # The central lawn is the city's one real lawn, and it's walkable, so the planting goes
        # in the blocked corners of the fountain's own square and under the tree. Nobody can
        # stand in the flowers, and the collision hasn't moved at all.
        for sx in (-1, 1):
            x0 = 167 + (1.05 if sx > 0 else -1.95)
            flower_bed(d, x0, 762.15, x0 + .9, 763.0, flip=sx > 0)
            flower_bed(d, x0, 765.0, x0 + .9, 765.85, flip=sx < 0)
        tv_screen(d)
    if cid == "017":
        # The Terminal fountains stand on paving, so their planting goes in the blocked corners of
        # each basin's own square, where nobody walks.
        for cx in (146.0, 152.0):
            for sx, sz in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                x0 = cx + (1.05 if sx > 0 else -1.95)
                z0 = 787 + (1.0 if sz > 0 else -1.85)
                flower_bed(d, x0, z0, x0 + .9, z0 + .85, flip=sx > 0, kind="2")
    if cid == "015":
        trail_end(d)
    chunk.add(piece)
    return chunk.pack()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="prove the shipped files match this source")
    args = ap.parse_args()
    with city_kit.locked():
        blob, defs, moving = city_kit.texture_set("006", textures(), "jcn_", retire=OLD)
        defs["nsand"] = {**defs["nsand"], "palette": "sandset"}
        out = {ROOT / city_kit.SETS.format("006"): blob,
               kit.ANIMATIONS: city_kit.moving_pictures(moving, "jcn_")}
        for cid in CHUNKS:
            out[ROOT / city_kit.DATA.format(cid)] = build(cid, defs)
        city_kit.write_or_check(out, args.check)


if __name__ == "__main__":
    main()
