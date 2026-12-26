"""Eterna City: the old statue hill and the Eclipse Haven, on the original chunks.

Eterna keeps its street plan, buildings, people and every walkable tile. The asphalt becomes worn stone slabs in the
same grey, the statue gets a carved paving ring and older steps, and the old Galactic building becomes what the story
says it is now: a shelter for Pokemon whose trainers have died. That means warm windows, a porch awning and lamp, a
photo noticeboard, supply crates, blankets and a memorial garden -- kind at a glance, with one small violet Eclipse
mark and rather too many crates if you look again. The yellow Galactic disc is gone.

  ~/.venvs/desmume/bin/python tools/cities/eterna.py
  ~/.venvs/desmume/bin/python tools/cities/eterna.py --check
"""
from __future__ import annotations

import argparse
import math
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import city_kit  # noqa: E402
from city_kit import ROOT, kit, nsbmd, nsbtx  # noqa: E402

SET, PREFIX = "008", "etn_"
CHUNKS = {"044": (288, 512), "046": (320, 512), "045": (288, 544)}
GROUND = 6.0  # the town's ground in chunk coordinates (the statue hill's top is 8.0)
HAVEN = ROOT / "res/field/props/models/prop_model_065.nsbmd"  # used by MAP_044 and no other map


class Px:
    """A little canvas of colour numbers."""

    def __init__(self, w, h, c=0):
        self.a = np.full((h, w), c, int)
        self.w, self.h = w, h

    def r(self, x, y, w, h, c):
        self.a[max(0, y):min(self.h, y + h), max(0, x):min(self.w, x + w)] = c
        return self

    def p(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.a[y, x] = c
        return self

    def frame(self, x, y, w, h, c, t=1):
        return self.r(x, y, w, t, c).r(x, y + h - t, w, t, c).r(x, y, t, h, c).r(x + w - t, y, t, h, c)

    def disc(self, cx, cy, rad, c, ry=None):
        ry = rad if ry is None else ry
        for y in range(int(cy - ry - 1), int(cy + ry + 2)):
            for x in range(int(cx - rad - 1), int(cx + rad + 2)):
                if ((x - cx) / rad) ** 2 + ((y - cy) / ry) ** 2 <= 1:
                    self.p(x, y, c)
        return self

    def line(self, x0, y0, x1, y1, c, t=1):
        n = max(int(abs(x1 - x0)), int(abs(y1 - y0)), 1) * 2
        for i in range(n + 1):
            self.r(round(x0 + (x1 - x0) * i / n), round(y0 + (y1 - y0) * i / n), t, t, c)
        return self


# ---------------------------------------------------------------- streets
# Road colours: 0 joint 1 slab shade 2..4 slabs (2 is the stock asphalt grey) 5 bevel 6 worn patch
# 7..10 the stock brown verge 11 kerb shade 12 kerb 13 kerb light 14 moss
ROAD = ("73716b 7a7870 82807a 8a867e 7d7b72 918d84 86827a 8f7460 b09474 c4a67e a08268 "
        "9a8f82 bdbdb2 d2d2c6 647a5c e8dcc4")


def _slab(x, y):
    """One texel of the street: small worn setts, half a tile each, close-fitting in running bond.

    The pattern is a function of position in a 4x4-tile repeat, so the straight streets, the kerb strips and the
    rounded corners all draw the same stones and their joints meet. The joints stay close to the stones in tone and
    the grey sits a step above the stock asphalt, because the field's light cools and darkens everything."""
    row = (y // 8) % 8
    xx = x + (4 if row % 2 else 0) + (3 if row in (2,5) and x>31 else 0)
    col, lx, ly = (xx // 8) % 8, xx % 8, y % 8
    if lx == 0 or (ly == 0 and not (row in (1,4,6) and col in (2,5))):
        return 14 if (row * 7 + col * 3) % 13 == 0 and 2 < (lx or ly) < 6 else 0
    tone = (2, 3, 2, 4, 3, 2, 4, 3)[(row * 3 + col * 5) % 8]
    if ly == 1 and lx < 7:
        return 5
    if ly == 7 or lx == 7:
        return 1
    return tone

def _verge(x, y):
    """The bare brown strip outside the kerb, in the stock browns."""
    n = (x * 5 + y * 11) % 23
    return 8 if n in (0, 7) else 10 if n == 13 else 9


def _kerb(x, y):
    """The kerb itself: a shadow line, pale stones a tile long with real joints, then the face down to the slabs."""
    return (11, 13, 12, 12, 1)[y] if x % 16 else (7, 11, 11, 11, 0)[y]


def _edge(side):
    """A 4-tile kerb strip. side n/s/w/e says which side of the street it stands on; the proportions are the stock ones."""
    if side in "ns":
        px = Px(64, 16)
        for y in range(16):
            d = y if side == "n" else 15 - y  # distance from the verge
            for x in range(64):
                # Slab rows are laid by world position: a north strip holds the odd half of its tile, a south strip the even.
                px.p(x, y, _verge(x, d) if d < 4 else _kerb(x, d - 4) if d < 9 else _slab(x, y + (16 if side == "n" else 0)))
        return px.a
    px = Px(16, 64)
    for x in range(16):
        d = x if side == "w" else 15 - x
        for y in range(64):
            px.p(x, y, _verge(y, d) if d < 4 else _kerb(y, d - 4) if d < 9 else _slab(x + (16 if side == "w" else 0), y))
    return px.a


def _corner(stock_name):
    """A rounded street corner: the stock picture decides where verge, kerb and street fall, and we redraw each part."""
    old = nsbtx.parse(city_kit.stock_bytes(city_kit.SETS.format(SET)))
    tex = next(t for t in old["textures"] if t["name"] == stock_name)
    pal = next(p for p in old["palettes"] if p["name"] == stock_name + "_pl")
    _, idx = nsbtx.decode(tex, pal["colors"])
    colours = [nsbtx.rgb(c) for c in pal["colors"]]
    px = Px(32, 32)
    for y in range(32):
        for x in range(32):
            r, g, b = colours[idx[y][x]]
            if b >= r and r < 130:
                c = _slab(x, y)
            elif max(r, g, b) - min(r, g, b) < 28 and r > 115:
                c = 11 if (x % 16 == 0 or y % 16 == 0 or r < 140) else 12 if r < 160 else 13
            else:
                c = 7 if r < 112 else 10 if r < 138 else 8 if r < 152 else 9
            px.p(x, y, c)
    return px.a


def _rim():
    """The ponds' stone rim, laid on the stock lip: pale coping stones on top, coursed stone down to the water."""
    px = Px(16, 32)  # v 0..7 outer slope, 8..15 inner slope, 16..31 the wall
    for y in range(16):
        for x in range(16):
            px.p(x, y, 1 if x == 0 else 4 if y in (7,) else 3 if y < 7 else 3 if y < 13 else 2)
    px.r(0, 0, 16, 1, 2).r(0, 15, 16, 1, 1)
    for row in range(2):  # wall courses, joints offset between them
        y = 16 + row * 8
        px.r(0, y, 16, 8, 3 if row else 2)
        px.r(0, y, 16, 1, 1).r(0, y + 1, 16, 1, 4 if row else 3).r(0, y + 7, 16, 1, 1)
        for x in ((0, 8) if row == 0 else (4, 12)):
            px.r(x, y, 1, 8, 1)
    px.r(0, 29, 16, 3, 6)  # a dark, wet foot where the stone meets the water
    px.r(2, 28, 3, 1, 7).r(10, 28, 4, 1, 7)
    return px.a


def _step():
    """The statue hill's steps in their stock layout: warm cheek walls, pale sage-grey treads worn in the middle."""
    px = Px(32, 32)
    for y in range(32):
        ly = y % 8  # 0..3 tread, 4..7 riser
        for x in range(32):
            if x < 4 or x > 27:  # cheek walls, coursed warm stone
                c = 9 if y % 8 == 0 else 11 if (x in (0, 31)) else 10 if (y // 8 + x) % 3 else 12
            elif ly < 4:
                c = 5 if ly == 0 else 4 if ly < 3 else 3
                if 11 < x < 21 and ly in (1, 2):
                    c = 6  # centuries of feet in the middle
            else:
                c = 1 if ly == 4 else 2 if ly < 7 else 1
                if x < 7 or x > 24:
                    c = 7 if ly > 5 else 8  # moss creeping in from the cheeks
            if x == 16 and 3 < x < 28:
                c = 2 if ly >= 4 else 3  # slab seams across the flight
            px.p(x, y, c)
    return px.a


def _ring():
    """The carved paving ring round the statue, one picture for the whole 5x5 square of pale lawn it replaces.

    Concentric courses with offset radial joints, a carved border of diamonds, and moss only in the joints and the
    corners nobody walks on. Colour 0 is transparent, so the shared lawn shows round it."""
    px = Px(128, 128)
    for y in range(128):
        for x in range(128):
            dx, dy = x - 63.5, y - 63.5
            r, a = math.hypot(dx, dy), math.atan2(dy, dx)
            if r > 61:
                continue
            seg = (a + math.pi) / (2 * math.pi)
            if r > 55:  # the carved edge
                tick = abs((seg * 24) % 1 - .5)
                c = 1 if r > 59.5 or r < 56 else 2 if abs(r - 57.8) < 1.3 - tick * 2 else 5
                px.p(x, y, c)
                continue
            course = 0 if r < 17 else 1 if r < 31 else 2 if r < 44 else 3
            n = (8, 12, 16, 20)[course]
            s = seg * n + course * .37
            if min(abs(r - k) for k in (17, 31, 44, 55)) < .8 or abs(s % 1) * 2 * math.pi * r / n < .8:
                px.p(x, y, 8 if (int(s) + course * 3) % 5 == 0 and r > 30 else 1)  # mossy joints, here and there
                continue
            tone = (3, 4, 3, 5, 4, 3)[(int(s) * 3 + course * 5) % 6]
            if (r % 14) < 2.2:
                tone = 6  # each course catches the light on its inner edge
            if course == 3 and int(s) % 7 == 2 and r > 50:
                tone = 7  # a damp corner
            px.p(x, y, tone)
    px.disc(63.5, 63.5, 7, 5).disc(63.5, 63.5, 4.5, 2).disc(63.5, 63.5, 2, 6)  # the medallion under the plinth
    return px.a


# ---------------------------------------------------------------- small things
WOODS = "3d2c22 57402e 72553a 8d6b48 a9885e c2a678 2c2019 e8dcc4 463a5c 65547c"
STONE = "4e5a54 68746c 859186 9ca89c b2bcae c6cebc 5f7a58 465c46 6e5a4a 8a7460 a89078"


def _wood():
    px = Px(32, 32, 3)
    for y in range(0, 32, 8):
        px.r(0, y, 32, 8, (3, 4, 3, 2)[y // 8])
        px.r(0, y, 32, 1, 1).r(0, y + 1, 32, 1, 5).r(0, y + 7, 32, 1, 2)
        for x, yy in ((6, 3), (19, 5), (27, 2)):
            px.r((x + y) % 32, y + yy, 4, 1, 2)  # grain, a few strokes only
    return px.a


def _crate():
    """A supply crate: planks, a diagonal brace, iron corners and a cream shipping label with one violet mark."""
    px = Px(32, 32, 3)
    for y in range(0, 32, 8):
        px.r(0, y, 32, 8, (3, 4, 3, 4)[y // 8]).r(0, y, 32, 1, 1).r(0, y + 1, 32, 1, 5)
    px.frame(0, 0, 32, 32, 2, 3).frame(3, 3, 26, 26, 1)
    px.line(4, 27, 27, 4, 2, 4).line(4, 27, 27, 4, 4, 2)
    for x, y in ((0, 0), (28, 0), (0, 28), (28, 28)):
        px.r(x, y, 4, 4, 6)
    px.r(18, 19, 11, 8, 7).frame(18, 19, 11, 8, 1)  # the label
    px.disc(21, 22.5, 2, 8).disc(22, 22.5, 1.6, 7)
    px.r(24, 21, 4, 1, 1).r(24, 23, 4, 1, 1).r(19, 25, 9, 1, 9)
    return px.a


def _notice():
    """The noticeboard's front: pinned photographs of Pokemon and the people they lost, notes, and one violet ribbon."""
    px = Px(64, 32, 2)
    px.frame(0, 0, 64, 32, 1, 2).r(2, 2, 60, 28, 3)
    for i in range(9):  # cork
        px.r(4 + i * 7, 4 + (i * 11) % 24, 3, 1, 2)
    cards = [(4, 4, 12, 13, 11), (18, 3, 10, 11, 12), (30, 5, 13, 12, 13), (45, 3, 9, 10, 11), (55, 5, 7, 9, 14),
             (6, 19, 9, 10, 14), (17, 17, 12, 12, 13), (31, 19, 9, 10, 11), (42, 16, 12, 13, 12), (56, 17, 6, 8, 14)]
    for k, (x, y, w, h, sky) in enumerate(cards):
        px.r(x + 1, y + 1, w, h, 1)  # the card's shadow on the cork
        px.r(x, y, w, h, 7)
        if sky == 14:  # a handwritten note
            for j in range(3, h - 2, 3):
                px.r(x + 2, y + j, w - 4 - (j % 3), 1, 9)
        else:  # a photograph: sky, grass, and somebody small in the middle
            px.r(x + 1, y + 1, w - 2, h - 5, sky).r(x + 1, y + h - 6, w - 2, 2, 10)
            cx = x + w // 2
            px.disc(cx - 2, y + h - 7, 2, (8, 15, 6)[k % 3], ry=3)  # the Pokemon
            px.p(cx - 3, y + h - 11, (8, 15, 6)[k % 3]).p(cx - 1, y + h - 11, (8, 15, 6)[k % 3])
            px.r(cx + 2, y + h - 10, 2, 6, 6).disc(cx + 2.5, y + h - 11, 1.4, 5)  # and its trainer
        px.p(x + w // 2, y, 8).p(x + w // 2, y + 1, 8)  # the pin
    px.r(28, 2, 3, 7, 8).r(27, 8, 2, 4, 8).r(30, 8, 2, 4, 9)  # a ribbon pinned over the middle
    return px.a


def _windows():
    """Two warm shelter windows side by side: a lounge with a plant, and a curtained room with a shelf of bowls."""
    px = Px(64, 32)
    for k in range(2):
        x = k * 32
        px.r(x, 0, 32, 32, 1).frame(x, 0, 32, 32, 0, 2).frame(x + 2, 2, 28, 28, 2)
        px.r(x + 3, 3, 26, 26, 5).r(x + 3, 3, 26, 7, 4).r(x + 3, 22, 26, 7, 3)  # warm room, darker at the foot
        px.disc(x + 16, 9, 8, 6, ry=6)  # the lamp's pool of light
        px.r(x + 15, 3, 2, 4, 0).disc(x + 16, 8, 3.4, 7, ry=2.6)  # the hanging lamp
        for s in (3, 24):  # cream curtains, tied back
            w = 6 if k == 0 else (9 if s == 3 else 5)
            xx = x + s if s == 3 else x + 29 - w
            px.r(xx, 3, w, 26, 9)
            for j in range(1, w, 2):
                px.r(xx + j, 3, 1, 26, 8)
            px.r(xx, 3, w, 3, 8).r(xx, 17, w, 2, 10)  # pelmet and tie-back
        if k == 0:
            px.r(x + 8, 21, 16, 6, 10).r(x + 8, 19, 16, 3, 11).r(x + 15, 19, 2, 8, 10)  # a sofa
            px.r(x + 23, 23, 4, 6, 3)  # a plant pot
            for dx, dy in ((-3, -6), (0, -9), (3, -7), (-5, -3), (5, -4)):
                px.line(x + 25, 23, x + 25 + dx, 23 + dy, 12, 2)
            px.disc(x + 12, 18, 3, 13, ry=2.4)  # somebody asleep on the sofa
            px.p(x + 9, 14, 13).p(x + 11, 13, 13)
        else:
            for j, y in enumerate((14, 20)):  # shelves of feeding bowls: rather a lot of them
                px.r(x + 10, y + 3, 17, 2, 3)
                for i in range(4):
                    px.r(x + 11 + i * 4, y, 3, 3, (14, 15, 13, 14)[(i + j) % 4])
            px.r(x + 11, 25, 7, 4, 10).r(x + 19, 26, 6, 3, 11)  # folded blankets below
        px.r(x + 15, 2, 2, 28, 1).r(x + 2, 2, 28, 1, 2)  # mullion
    return px.a


def _cut_kind(kind):
    if kind == "mark":  # one small Eclipse mark: a violet disc, a cream crescent, a star
        px = Px(32, 32)
        px.disc(15.5, 15.5, 13, 1).disc(15.5, 15.5, 11.5, 2)
        px.disc(14, 15.5, 8, 4).disc(17.5, 14.5, 7.6, 2)
        px.r(21, 7, 2, 6, 5).r(19, 9, 6, 2, 5)
        return px.a
    if kind == "ribbon":
        px = Px(16, 16)
        px.disc(4.5, 5, 4, 2, ry=3).disc(11.5, 5, 4, 2, ry=3).disc(4.5, 5, 2.4, 3, ry=1.8).disc(11.5, 5, 2.4, 3, ry=1.8)
        px.r(7, 3, 3, 5, 1).line(7, 7, 4, 14, 2, 3).line(9, 7, 12, 14, 2, 3)
        px.r(3, 14, 3, 2, 0).r(11, 14, 3, 2, 0)
        return px.a
    if kind == "flowers":  # a tended bed: dark soil, green mounds, white and violet flowers
        px = Px(32, 32)
        px.disc(15.5, 15.5, 15, 7, ry=11).disc(15.5, 15.5, 13.5, 1, ry=9.5)
        spots = [(6, 10), (13, 7), (21, 9), (27, 13), (9, 18), (17, 15), (25, 20), (13, 24), (21, 26), (5, 25)]
        for k, (x, y) in enumerate(spots):
            px.disc(x, y + 2, 4.2, 1, ry=2.8)
            px.disc(x - 2, y + 1, 2.6, 2, ry=1.8)
            for dx, dy in ((-2, 0), (2, -1), (0, 2), (4, 2)):
                px.disc(x + dx, y + dy, 1.25, (3, 4, 3, 5)[k % 4])
                px.p(x + dx, y + dy, 6)
        return px.a
    px = Px(32, 32)  # moss
    for k, (x, y, r) in enumerate(((9, 12, 8), (19, 9, 6), (24, 18, 7), (13, 22, 7), (5, 24, 5))):
        px.disc(x, y, r, 1, ry=r * .66)
        px.disc(x - 2, y - 1, r * .62, 2, ry=r * .4)
        px.disc(x + 3, y + 2, 2.4, 3, ry=1.6)
    return px.a


EARTH = "8f7460 a08268 b09474 ba9c78 c4a67e d2b890 8a7f72 647a5c"


def _earth(x, y):
    """Pale packed earth with grit in it: the town's courtyards and footways, which Platinum drew in cliff brown."""
    n = (x * 7 + y * 13) % 61
    if n in (0, 1):
        return 1
    if n == 17:
        return 5
    if n == 33:
        return 6  # a bit of old stone working its way up
    return 3 if (x // 9 + y // 7) % 3 == 0 else 4 if (x * 3 + y) % 17 else 2


def _earth_edge():
    """The shared lawn edge (ckado) with its brown half repainted as the same pale earth.

    The drawing and the greens are the ground builder's, read from the set as it stands, so the scalloped edge still
    matches the lawn exactly; only the bare ground on the other side of it changes."""
    old = nsbtx.parse((ROOT / city_kit.SETS.format(SET)).read_bytes())
    tex = next(t for t in old["textures"] if t["name"] == "ckado")
    pal = next(q for q in old["palettes"] if q["name"] == "ckado")
    _, idx = nsbtx.decode(tex, pal["colors"])
    colours = [nsbtx.rgb(c) for c in pal["colors"]]
    greens = []
    px = Px(32, 32)
    for y in range(32):
        for x in range(32):
            c = colours[idx[y][x]]
            if c[1] > c[0] + 18:  # lawn and its shading
                if c not in greens:
                    greens.append(c)
                px.p(x, y, 8 + greens.index(c))
            elif c[1] > c[0] - 12 and c[0] > 130:
                px.p(x, y, 7)  # the dry grass where the two meet
            else:
                px.p(x, y, _earth(x, y) if c[0] > 135 else 1 if c[0] > 125 else 0)
    return px.a, EARTH + " " + " ".join("%02x%02x%02x" % c for c in greens)


def textures():
    """{name: kit.tex(...)} -- about 16 texels a tile on the ground, up to 32 for the things looked at closely."""
    out = {"etn_stone": kit.tex(np.array([[_slab(x, y) for x in range(64)] for y in range(64)]), ROAD),
           "etn_corner": kit.tex(_corner("c4_road_k"), ROAD),
           "etn_corner2": kit.tex(_corner("c4_road_k2"), ROAD),
           "etn_rim": kit.tex(_rim(), "55645c 68766c 859186 9ca89c b2bcae c6cebc 46544e 5f7a58"),
           "etn_step": kit.tex(_step(), "5d6b62 78837a 9aa698 b8c4b4 cdd8c8 e8efe2 d8e0d0 5f7a58 465c46 "
                                        "5d4630 7a5c40 93704e b08a62"),
           "etn_ring": kit.tex(_ring(), "000000 6c7a70 55645c bac4b4 c8d0c2 d6decE f0f4e8 a2b0a2 647a5c".lower(), "cut"),
           "etn_wood": kit.tex(_wood(), WOODS), "etn_crate": kit.tex(_crate(), WOODS),
           "etn_notice": kit.tex(_notice(), "2c2019 3d2c22 8a6a4a a9885e 57402e c9a583 3a3444 f2ead8 6a4a8a "
                                            "837b73 5a7350 8fb6c9 b8cfd8 e0c9a0 f2ead8 c96a5a"),
           "etn_win": kit.tex(_windows(), "2e2838 463a5c 65547c 7a4a2c a86a34 c98a4d e8b06a fce3ae b8a888 "
                                          "e8dcc4 6a5578 8a769e 465c42 3a3444 b8b8ae c96a5a", lit=False),
           "etn_mark": kit.tex(_cut_kind("mark"), "000000 2e2838 463a5c 65547c e8dcc4 fce3ae", "cut"),
           "etn_ribbon": kit.tex(_cut_kind("ribbon"), "000000 463a5c 7a5a9a a888c0", "cut"),
           "etn_flowers": kit.tex(_cut_kind("flowers"), "000000 3f6244 557a52 f2ead8 a888c0 e8c9d8 e8b06a 4a382c 5d4836", "cut"),
           "etn_moss": kit.tex(_cut_kind("moss"), "000000 54664c 68805e 829a72", "cut")}
    edge, edge_pal = _earth_edge()
    out["etn_earth"] = kit.tex(np.array([[_earth(x, y) for x in range(64)] for y in range(64)]), EARTH)
    out["etn_earthedge"] = kit.tex(edge, edge_pal)
    for side in "nswe":
        out[f"etn_edge{side}"] = kit.tex(_edge(side), ROAD)

    lamp = Px(16, 16, 4)  # a warm paper lantern in a dark frame; the engine pools its light after dark
    lamp.frame(0, 0, 16, 16, 0, 2).r(7, 0, 2, 16, 0).r(0, 7, 16, 2, 0)
    lamp.disc(7.5, 7.5, 5.5, 5).disc(7.5, 7.5, 3, 6)
    lamp.r(7, 0, 2, 16, 0).r(0, 7, 16, 2, 0).frame(0, 0, 16, 16, 0, 2)
    out["etn_lamp"] = kit.tex(lamp.a, "2e2838 463a5c 7a4a2c a86a34 e8a85c fcc87c fce3ae", lit=False)

    cloth = Px(32, 32)  # the porch awning: dusk violet and cream canvas, seams and a shaded underside edge
    for x in range(32):
        k = (x // 4) % 2
        cloth.r(x, 0, 1, 32, 2 if x % 8 < 6 else 5 if x % 8 == 6 else 1)
    cloth.r(0, 28, 32, 4, 0).r(0, 26, 32, 2, 3)
    out["etn_cloth"] = kit.tex(cloth.a, "2e2838 463a5c 6e5a8e 6e6470 a89a8c c0b29c", two_sided=True)

    blanket = Px(32, 16)  # folded blankets, seen from the side
    for i, (a, b) in enumerate(((4, 5), (1, 2), (6, 7))):
        y = i * 5
        blanket.r(1 + i, y, 30 - i * 2, 5, a).r(1 + i, y, 30 - i * 2, 1, b).r(1 + i, y + 4, 30 - i * 2, 1, 0)
        blanket.r(6 + i, y + 1, 2, 3, b).r(24 - i, y + 1, 2, 3, b)
    out["etn_blanket"] = kit.tex(blanket.a, "33303c 65547c 8a769e cbbca6 4a6a6e 6a8a8e b8a888 e8dcc4")

    block = Px(32, 32, 2)  # weathered stone for standing stones, lanterns and doorsteps
    for y in range(32):
        for x in range(32):
            block.p(x, y, 1 if (x * 3 + y * 7) % 29 in (0, 1) else 3 if (x + y * 5) % 31 == 0 else 2)
    block.r(0, 0, 32, 2, 4)
    for x, y in ((3, 24), (19, 27), (26, 12)):
        block.r(x, y, 4, 3, 6).r(x + 1, y - 2, 2, 2, 7)
    block.line(8, 4, 12, 16, 0).line(24, 8, 21, 20, 0)  # two cracks, no more
    out["etn_block"] = kit.tex(block.a, STONE)

    flag = Px(32, 32)  # worn flagstones in the ring's own stone, two tiles to a repeat
    for y in range(32):
        for x in range(32):
            row, xx = y // 8, x + (8 if (y // 8) % 2 else 0)
            lx, ly = xx % 16, y % 8
            c = 1 if lx == 0 or ly == 0 else 5 if ly == 1 else 2 if ly == 7 else (3, 4, 3, 2)[(row * 3 + xx // 16) % 4]
            if (lx, ly) in ((13, 2), (4, 6)) and (row + xx // 16) % 3 == 0:
                c = 6
            flag.p(x, y, c)
    out["etn_flag"] = kit.tex(flag.a, STONE)

    door = Px(32, 64, 2)  # a wooden shelter door: warm glass above, panels below, brass handles
    door.frame(0, 0, 32, 64, 0, 3).frame(3, 3, 26, 58, 1, 2)
    for x in (5, 17):
        door.r(x, 5, 10, 24, 6).r(x, 5, 10, 6, 7).r(x, 23, 10, 6, 5)
        door.disc(x + 5, 13, 4, 8, ry=5)
        door.r(x, 5, 2, 24, 9).r(x + 8, 5, 2, 24, 9).frame(x, 5, 10, 24, 1, 1)
        door.frame(x, 33, 10, 12, 1, 2).frame(x, 48, 10, 11, 1, 2)
        door.r(x + 2, 35, 6, 8, 3).r(x + 2, 50, 6, 7, 3)
    door.r(15, 3, 2, 58, 0).disc(13.5, 32, 2, 8).disc(18.5, 32, 2, 8)
    door.r(3, 60, 26, 2, 0)
    out["etn_door"] = kit.tex(door.a, "2c2019 57402e 72553a 8d6b48 7a4a2c c98a4d e8b06a fcc87c fce3ae e8dcc4", lit=False)
    plaque = Px(32, 16, 2)  # the plate was torn off: bare scarred stone and four bolt holes
    plaque.frame(0, 0, 32, 16, 1, 1)
    for x, y in ((3,3),(28,3),(3,12),(28,12)): plaque.r(x, y, 2, 2, 0)
    plaque.line(5, 13, 13, 5, 0).line(13, 5, 20, 9, 0).line(22, 14, 27, 7, 1)
    out["etn_plaque"] = kit.tex(plaque.a, "4e554f 687169 9ca89c b2bcae")

    tuft = Px(32, 32)
    for k, (x, y) in enumerate(((5,8),(14,5),(24,9),(9,18),(20,16),(28,20),(6,27),(17,25),(26,29))):
        for dx in (-2,-1,0,1,2):
            tuft.line(x, y+3, x+dx, y-2-abs(dx)%2, 1+(k+dx)%2)
        tuft.p(x, y-3, 3)
    out["etn_tuft"] = kit.tex(tuft.a, "000000 4a8a52 5da463 83d57b", "cut")
    banner = Px(16, 32, 1)
    banner.frame(0,0,16,32,0,2).r(2,24,12,2,3)
    banner.disc(7,9,5,4).disc(9.5,8,4.6,1)
    for y in (18,21): banner.r(4,y,8,1,4)
    banner.r(0,28,16,4,0); banner.r(7,28,2,4,1)
    out["etn_banner"] = kit.tex(banner.a, "2e2838 463a5c 65547c c9b088 f0e6d0", two_sided=True)
    barrel = Px(32,32,3)
    for x in range(32): barrel.r(x,0,1,32, 2 if x%8==0 else 4 if x%8 in (2,3) else 3)
    for y in (3,15,27): barrel.r(0,y,32,3,0)
    out["etn_barrel"] = kit.tex(barrel.a, WOODS)
    retain = Px(32,32)
    for y in range(32):
        for x in range(32):
            row,xx=y//8,x+(8 if (y//8)%2 else 0); lx,ly=xx%16,y%8
            retain.p(x,y,1 if lx==0 or ly==0 else 5 if ly==1 else 2 if ly==7 else (3,4,2,3)[(row*3+xx//16)%4])
    out["etn_retain"] = kit.tex(retain.a, STONE)
    water = Px(32,32,2)
    for y in range(32):
        for x in range(32):
            water.p(x,y,3 if (x//8+y//6)%3==0 else 2)
    out["etn_water"] = kit.tex(water.a, "1d4258 265a76 326c8c 3d7a9c 5a94b0 8ab8cc")
    broken = Px(64, 64)  # setts breaking up into dirt, denser at the right
    for y in range(64):
        for x in range(64):
            if x//8 >= 3 + ((y//8)*3) % 3:
                broken.p(x, y, _slab(x, y) + 1)
    out["etn_broken"] = kit.tex(broken.a, "000000 " + " ".join(ROAD.split()[:15]), "cut")
    patch = Px(64, 32)
    for y in range(32):
        for x in range(64):
            d=((x-31.5)/30)**2+((y-15.5)/14)**2 + ((x*7+y*13)%9-4)*.035
            if d<1: patch.p(x,y,2 if (x//6+y//5)%3 else 1)
            if d<.75 and (x*5+y*11)%29==0: patch.p(x,y,3)
    out["etn_patch"] = kit.tex(patch.a, "000000 5da463 73c984 4a8a52", "cut")
    col = Px(16, 16)  # plain colours, four by four
    for i in range(16):
        col.r((i % 4) * 4, (i // 4) * 4, 4, 4, i)
    out["etn_col"] = kit.tex(col.a, "2e2838 463a5c 65547c 8a769e e8dcc4 cbbca6 837b73 3d2c22 "
                                    "72553a 5d6862 8f9a8e c0c9b8 33303c 54664c fce3ae 1f1b28", two_sided=True)

    y, x = np.mgrid[:32, :32]  # a soft contact shadow
    ball = np.clip(1 - np.hypot((x - 15.5) / 15.5, (y - 15.5) / 15.5), 0, 1)
    y, x = np.mgrid[:16, :64]  # route dirt feathering into the town's earth at both exits
    rag = ((y * 13) % 11 - 5) * 3.2 + ((x * 7 + y * 29) % 7 - 3) * 2.0
    out["etn_blend"] = kit.tex(8 * np.clip(np.round(np.clip(1 - (x + rag) / 58, 0, 1) ** 1.3 * 31), 0, 31).astype(int),
                               "9c7b6a " * 8, "soft")
    out["etn_shade"] = kit.tex(8 * np.clip(np.round(ball ** 1.2 * .58 * 31), 0, 31).astype(int),
                               "1c2420 " * 8, "soft", lit=False)
    return out


# ---------------------------------------------------------------- geometry helpers
def _shadow(p, x, z, w, d, y=GROUND):
    p.flat("etn_shade", x - w / 2, z - d / 2, x + w / 2, z + d / 2, y + .02,
           [(0, 0), (0, 1), (1, 1), (1, 0)], div=(1, 1))


def _front(p, mat, x0, x1, y0, y1, z, uv=((0, 0), (0, 1), (1, 1), (1, 0))):
    p.quad(mat, (x0, y1, z), (x0, y0, z), (x1, y0, z), (x1, y1, z), uv, (0, 0, 1))


def _lantern(p, x, z, y=GROUND, s=1.0):
    """A low stone lantern with a warm paper core. The engine lights etn_lamp after dark, so there's no glow card."""
    _shadow(p, x, z, .62 * s, .55 * s, y)
    p.box("etn_block", .34 * s, .10 * s, .34 * s, y, x, z)
    p.box("etn_col", .13 * s, .22 * s, .13 * s, y + .10 * s, x, z, cell=9)
    p.box("etn_lamp", .38 * s, .40 * s, .38 * s, y + .30 * s, x, z)
    p.box("etn_block", .50 * s, .07 * s, .50 * s, y + .70 * s, x, z)
    p.box("etn_col", .10 * s, .09 * s, .10 * s, y + .77 * s, x, z, cell=9)


def _doorstep(p, x, z):
    """One worn stone step at a public door, low enough that nobody trips over the collision."""
    p.box("etn_block", 1.5, .055, .62, GROUND, x, z, top="etn_block")




def _standing_stone(p, x, z, h, yaw):
    """A low squared bollard in the plaza stone, capped and mossy at the foot."""
    _shadow(p, x, z, 1.15, 1.0)
    p.box("etn_block", 1.0, .14, .92, GROUND, x, z)
    with p.at(x, GROUND + .14, z, yaw=yaw):
        p.box("etn_block", .62, h * .52, .62, 0, 0, 0)
        p.box("etn_block", .78, .13, .78, h * .52, 0, 0)
        p.box("etn_col", .34, .10, .34, h * .52 + .13, 0, 0, cell=10)


def _window(p, x, y, z, w, h, half):
    """A warm window standing a little proud of the Haven's wall, with a stone sill."""
    u = half * .5
    _front(p, "etn_win", x - w / 2, x + w / 2, y, y + h, z, [(u, 0), (u, 1), (u + .5, 1), (u + .5, 0)])
    p.box("etn_col", w + .14, .07, .10, y - .08, x, z + .02, cell=11)


# ---------------------------------------------------------------- the Haven
def _haven_yard(p):
    """The shelter's porch and memorial garden. Door tile (17,7), sign (15,10) and the cut trees (16..18,9) stay clear,
    and everything solid stands on a tile that was already blocked -- mostly in gaps taken out of the hedge."""
    # Porch: a stone step, a canvas awning on brackets, and a lamp hanging where it can be seen from the street.
    p.quad("etn_cloth", (16.55, 8.52, 7.52), (16.55, 8.24, 8.18), (18.45, 8.24, 8.18), (18.45, 8.52, 7.52),
           [(0, 0), (0, 1), (1, 1), (1, 0)], (0, 1, .25))
    _front(p, "etn_cloth", 16.55, 18.45, 8.02, 8.24, 8.18, [(0, .78), (0, 1), (1, 1), (1, .78)])
    for x in (16.58, 18.42):  # brackets, because posts would stand in the walk
        with p.at(x, 8.02, 7.58, pitch=-38):
            p.box("etn_col", .06, .06, .86, 0, 0, .36, cell=0)
    p.box("etn_col", .035, .18, .035, 7.94, 18.35, 8.45, cell=0)
    p.box("etn_lamp", .30, .34, .30, 7.60, 18.35, 8.45)
    p.box("etn_col", .38, .05, .38, 7.94, 18.35, 8.45, cell=0)

    p.flat("etn_flag", 16.75, 7.5, 18.25, 12.6, GROUND + .03, rate=.5)  # street to door, under the cut trees
    p.flat("etn_flag", 12.4, 9.9, 17.2, 10.7, GROUND + .032, rate=.5)  # and along to the noticeboard
    for x in (16.7,18.3): p.box("etn_wood",.14,2.3,.16,GROUND,x,7.42)
    p.box("etn_wood",1.8,.16,.16,8.3,17.5,7.42)
    # Windows: the lounge and the food store downstairs, two bedrooms above, one on each flank.
    _window(p, 15.95, 6.42, 7.54, 1.22, 1.08, 0)
    _window(p, 19.05, 6.42, 7.54, 1.22, 1.08, 1)
    _window(p, 16.95, 8.72, 7.04, .66, .95, 1)
    _window(p, 18.05, 8.72, 7.04, .66, .95, 0)
    for x, s in ((15.0, -1), (20.0, 1)):
        p.quad("etn_win", (x + .04 * s, 7.5, 6.45 if s > 0 else 5.25), (x + .04 * s, 6.42, 6.45 if s > 0 else 5.25),
               (x + .04 * s, 6.42, 5.25 if s > 0 else 6.45), (x + .04 * s, 7.5, 5.25 if s > 0 else 6.45),
               [(0, 0), (0, 1), (.5, 1), (.5, 0)], (s, 0, 0))
    for x in (15.95, 19.05):  # flower boxes somebody waters
        p.box("etn_wood", 1.1, .18, .24, 6.24, x, 7.62)
        p.box("etn_flowers", 1.04, .10, .20, 6.42, x, 7.62, top="etn_flowers")
    for x, sg in ((15.02,-1),(19.98,1)):  # cream band wraps both cheeks
        p.quad("etn_col",(x,9.9,7.2),(x,8.6,7.2),(x,8.6,4.2),(x,9.9,4.2),[(.7,.7),(.7,.8),(.8,.8),(.8,.7)],(sg,0,0)) if sg>0 else p.quad("etn_col",(x,9.9,4.2),(x,8.6,4.2),(x,8.6,7.2),(x,9.9,7.2),[(.7,.7),(.7,.8),(.8,.8),(.8,.7)],(sg,0,0))
        p.quad("etn_win",(x+.05*sg,9.6,6.2),(x+.05*sg,8.8,6.2),(x+.05*sg,8.8,5.2),(x+.05*sg,9.6,5.2),[(0,0),(0,1),(.5,1),(.5,0)],(sg,0,0))
    _front(p, "etn_mark", 17.12, 17.88, 10.18, 10.94, 7.05)  # one small mark, not a logo wall

    # Supplies by the east wall: crates with shipping labels, and blankets that have plainly been folded by somebody.
    _shadow(p, 20.45, 7.72, .95, .8)
    p.box("etn_wood", .68, .56, .56, GROUND, 20.45, 7.68, front="etn_crate", top="etn_wood")
    with p.at(20.48, GROUND + .56, 7.66, yaw=7):
        p.box("etn_wood", .56, .42, .48, 0, 0, 0, front="etn_crate", top="etn_wood")
    p.box("etn_wood", .62, .48, .5, GROUND, 14.55, 7.72, front="etn_crate", top="etn_wood")
    _shadow(p, 14.55, 7.78, .9, .7)
    p.box("etn_col", .58, .30, .44, GROUND + .48, 14.55, 7.72, cell=5, front="etn_blanket")

    # The noticeboard, in a gap in the west hedge, with lanterns people have left burning.
    x, z = 12.9, 9.62
    _shadow(p, x, z, 2.15, .8)
    for dx in (-.82, .82):
        p.box("etn_wood", .12, 1.72, .12, GROUND, x + dx, z - .04)
    p.box("etn_wood", 1.98, 1.08, .10, GROUND + .78, x, z + .08, front="etn_notice")
    with p.at(x, GROUND + 1.92, z + .08, pitch=14):
        p.box("etn_col", 2.08, .06, .34, 0, 0, 0, cell=1)
    _lantern(p, 11.5, 9.5, s=1.15)
    _lantern(p, 14.5, 9.5, s=1.0)

    # A bench in the matching gap on the east, a blanket left on it, and a lantern beside it.
    x, z = 21.75, 9.62
    _shadow(p, x, z, 2.05, .85)
    for dx in (-.8, .8):
        p.box("etn_block", .16, .46, .56, GROUND, x + dx, z)
        p.box("etn_col", .09, .58, .09, GROUND + .46, x + dx, z - .25, cell=0)
    p.box("etn_wood", 1.92, .09, .58, GROUND + .46, x, z)
    p.box("etn_wood", 1.92, .2, .07, GROUND + .86, x, z - .27)
    p.box("etn_wood", 1.92, .15, .07, GROUND + .64, x, z - .27)
    p.box("etn_col", .62, .16, .44, GROUND + .55, x - .48, z + .02, cell=3, front="etn_blanket")
    _lantern(p, 23.5, 9.5, s=1.1)
    _lantern(p, 15.5, 9.5, s=1.0)
    _lantern(p, 19.5, 9.5, s=1.0)

    _front(p, "etn_banner", 18.62, 19.28, 7.55, 8.95, 7.72)
    p.box("etn_col", .86, .05, .05, 8.95, 18.95, 7.72, cell=7)
    for x, z in ((11.05, 9.80),):
        _shadow(p, x, z, .62, .55)
        with p.at(x, GROUND, z):
            p.tube("etn_barrel", [(.24,0),(.30,.28),(.24,.58)], n=10, rate=(.18,.8), smooth=False)
    # The memorial garden itself: flowers tended round the trees, ribbons tied to their trunks.


def _statue(p):
    """The legend's hill: the ring, stones flanking the old steps, moss in the corners, and offerings at the plinth."""
    p.flat("ngrass", 5, 10, 10, 15, 8.0, rate=1)
    p.flat("etn_ring", 5, 10, 10, 15, 8.022, [(0, 0), (0, 1), (1, 1), (1, 0)], div=(1, 1))
    p.flat("etn_flag", 6.35, 14.6, 8.65, 17.05, 8.018, rate=.5)  # the old path to the steps
    _standing_stone(p, 4.35, 18.75, 2.35, 0)
    _standing_stone(p, 10.65, 18.75, 1.95, 0)
    _front(p, "etn_plaque", 6.92, 8.08, 8.98, 9.56, 13.56)
    _lantern(p, 6.4, 13.2, y=8.0, s=2.0)
    _lantern(p, 8.6, 13.2, y=8.0, s=2.0)


# ---------------------------------------------------------------- the building itself
PAINT = {
    # the tower and base: yellows to violet, blues to dusk violet, green glass to warm glass, greys to cream
    "c4_s04_a_pl": "6a5578 7d6690 3a3344 655a70 9c683f 4e4066 c98a4d b0a294 e8b06a 6e5c86 f2d096 937fa8 "
                   "d0c2ae e0d4bc bcaeC8 f0e6d0".lower(),
    # the roof band and spires: cool white to cream, the disc's yellows (still on the trim) to violet
    "c4_s04_b_pl": "ff00ff 6e6480 7d7290 3a3344 5a4f6e 685a7c 968aa6 857796 a696b4 8a7a98 6e5c86 4e4066 "
                   "3a3344 423a4c ffffff ffffff",
}
PROP_TEX = ROOT / "res/field/props/texture_sets/prop_texture_set_004.nsbtx"


def _haven_pictures():
    """The Haven's own pictures, repainted from Platinum's: (textures, palettes by name).

    The atlas layouts stay exactly as they were, because the stock UVs sample narrow strips of them. What changes is
    the paint, plus panel seams drawn into the big flat fields -- which also moves the pictures off any texture-pack
    hash, since the pack is keyed by texel data."""
    bmd = nsbmd.parse_bmd(city_kit.stock_bytes("res/field/props/models/prop_model_065.nsbmd"))
    tex = nsbtx.parse(bmd["tex0"])
    out_t, out_p = {}, {}
    for pal in tex["palettes"]:
        if pal["name"] in PAINT:
            out_p[pal["name"]] = {"name": pal["name"], "pltt4": pal["pltt4"],
                                  "colors": [nsbtx.bgr555(c) for c in kit.hexes(PAINT[pal["name"]])]}
    for t in tex["textures"]:
        if t["name"] not in ("c4_s04_a", "c4_s04_b"):
            continue
        pal = next(q for q in tex["palettes"] if q["name"] == t["name"] + "_pl")
        _, idx = nsbtx.decode(t, pal["colors"])
        a = np.array(idx)
        flat, seam = (15, 13) if t["name"] == "c4_s04_a" else (7, 5)
        for k in range(0, 64, 8 if t["name"] == "c4_s04_b" else 16):
            a[k, :] = np.where(np.isin(a[k, :], (flat,6,8) if t["name"]=="c4_s04_b" else (flat,)), seam, a[k, :])
            a[:, k] = np.where(np.isin(a[:, k], (flat,6,8) if t["name"]=="c4_s04_b" else (flat,)), seam, a[:, k])
        out_t[t["name"]] = {**t, "data": (a[:, ::2] | a[:, 1::2] << 4).astype("uint8").tobytes()}
    px = Px(16, 16, 3)  # etn_oval: the warm room behind the roof band's oval windows
    px.r(0, 0, 16, 5, 4).r(0, 12, 16, 4, 2).disc(7.5, 6, 6, 5, ry=5).disc(7.5, 5, 3, 6, ry=2.6)
    px.r(0, 0, 3, 16, 7).r(13, 0, 3, 16, 7).r(1, 0, 1, 16, 8).r(14, 0, 1, 16, 8)  # curtains
    px.disc(5, 13, 2.4, 1, ry=2).r(9, 11, 4, 5, 1)  # somebody, and a crate
    out_t["etn_oval"] = {"name": "etn_oval", "fmt": 3, "w": 16, "h": 16, "c0": 0,
                         "data": (px.a[:, ::2] | px.a[:, 1::2] << 4).astype("uint8").tobytes()}
    pal = kit.hexes("3a3344 4a3a34 7a4a2c c98a4d e8b06a fcc87c fce3ae e8dcc4 cbbca6")
    out_p["etn_oval"] = {"name": "etn_oval", "colors": [nsbtx.bgr555(c) for c in pal + [pal[-1]] * 7], "pltt4": 0}
    return out_t, out_p


def haven_model():
    """Prop 65, which only Eterna uses, with the yellow Galactic disc taken off.

    The disc is one shape on its own translated node, so removing it leaves the building's silhouette otherwise
    untouched. Its oval windows also stop borrowing the town's shared cold glass (h_mado) and use etn_oval."""
    bmd = nsbmd.parse_bmd(city_kit.stock_bytes("res/field/props/models/prop_model_065.nsbmd"))
    model = bmd["models"][0]
    disc = next(i for i, m in enumerate(model["materials"]) if m["name"] == "lambert6")
    for mi, si in nsbmd.shape_material_pairs(model):
        if mi == disc:
            model["shapes"][si]["dl"] = nsbmd.dl_encode([(nsbmd.NOP, [])] * 4)
        elif model["materials"][mi]["texture"] == "c4_s04_b":
            tris, quads = nsbmd.prims_to_faces(nsbmd.dl_primitives(nsbmd.dl_decode(model["shapes"][si]["dl"])))
            model["shapes"][si]["dl"] = nsbmd.dl_pack(nsbmd.encode_prims(nsbmd.faces_to_prims([], quads)))  # no spikes
    for m in model["materials"]:
        if m["texture"] == "h_mado":
            m["texture"] = m["palette"] = "etn_oval"
    for bind, old in ((model["tex_bind"], "h_mado"), (model["pltt_bind"], "h_mado_pl")):
        for e in bind:
            e["name"] = "etn_oval" if e["name"] == old else e["name"]
    tex, (mine_t, mine_p) = nsbtx.parse(bmd["tex0"]), _haven_pictures()
    tex["textures"] = [mine_t.get("etn_oval" if t["name"] == "h_mado" else t["name"], t) for t in tex["textures"]]
    tex["palettes"] = [mine_p.get("etn_oval" if q["name"] == "h_mado_pl" else q["name"], q) for q in tex["palettes"]]
    return nsbmd.build_bmd([model], tex0=nsbtx.build(tex["textures"], tex["palettes"]), version=bmd["version"])


def haven_textures():
    """prop_texture_set_004 with the Haven's pictures in it, because that's where the game really binds a prop's art.

    Only c4_s04_* (the Haven's alone) and etn_oval change; the houses, doors and turbines sharing the set stay put,
    in their order. Call this inside city_kit.locked()."""
    old, (mine_t, mine_p) = nsbtx.parse(PROP_TEX.read_bytes()), _haven_pictures()
    texs = [mine_t.get(t["name"], t) for t in old["textures"] if t["name"] != "etn_oval"]
    pals = [mine_p.get(q["name"], q) for q in old["palettes"] if q["name"] != "etn_oval"]
    texs=[t for t in texs if t["name"]!="etn_hdoor"]; pals=[q for q in pals if q["name"]!="etn_hdoor"]
    dt,dp=_door_picture(); return nsbtx.build(texs + [mine_t["etn_oval"],dt], pals + [mine_p["etn_oval"],dp])


def _door_picture():
    px=Px(32,32,2)
    for x in range(32): px.r(x,0,1,32,1 if x%5==0 else 3 if x%5==2 else 2)
    px.r(15,0,2,32,0).frame(1,2,13,12,0,1).frame(18,2,13,12,0,1).frame(1,18,13,12,0,1).frame(18,18,13,12,0,1)
    px.disc(13,16,1.6,4).disc(19,16,1.6,4)
    t={"name":"etn_hdoor","fmt":3,"w":32,"h":32,"c0":0,"data":(px.a[:,::2]|px.a[:,1::2]<<4).astype("uint8").tobytes()}
    cols=[nsbtx.bgr555(c) for c in kit.hexes("2c2019 57402e 7a5a3c 93704e c98a4d")]
    return t,{"name":"etn_hdoor","colors":cols+[cols[-1]]*11,"pltt4":0}

def door_files():
    """Prop 591: copy of yellow door 438, own wooden picture, same animation entry."""
    src=(ROOT/"res/field/props/models/yellow_wooden_door.nsbmd").read_bytes()
    bmd=nsbmd.parse_bmd(src); m=bmd["models"][0]
    for q in m["materials"]: q["texture"]=q["palette"]="etn_hdoor"
    for bind in (m["tex_bind"],m["pltt_bind"]):
        for e in bind: e["name"]="etn_hdoor"
    t,pal=_door_picture()
    model=nsbmd.build_bmd([m],tex0=nsbtx.build([t],[pal]),version=bmd["version"])
    # animation list / matshp, following machines.py prop 590
    al=ROOT/"res/prebuilt/arc/bm_anime_list.narc"; h,b,files=kit.narc.read_files(al)
    files=files+[files[438]] if len(files)==591 else files[:591]+[files[438]]+files[592:]
    mp=ROOT/"res/prebuilt/fielddata/build_model/build_model_matshp.dat"; d=mp.read_bytes()
    n,k=struct.unpack_from("<HH",d); rows=[struct.unpack_from("<HH",d,4+4*i) for i in range(n)]
    rows=rows+[(0,0xFFFF)] if n==591 else rows[:591]+[(0,0xFFFF)]+rows[592:]
    mat=struct.pack("<HH",len(rows),k)+b"".join(struct.pack("<HH",*q) for q in rows)+d[4+4*n:]
    out={ROOT/"res/field/props/models/prop_model_591.nsbmd":model,al:kit.narc.build(h,b,files),mp:mat}
    for path,line in ((ROOT/"res/field/props/models/map_prop_models.order","prop_model_591.nsbmd\n"),
                      (ROOT/"res/field/props/models/meson.build","    'prop_model_591.nsbmd',\n")):
        txt=path.read_text()
        if "prop_model_591" not in txt:
            txt=txt.replace("    'prop_model_590.nsbmd',\n","    'prop_model_590.nsbmd',\n"+line) if "meson" in path.name else txt+line
        out[path]=txt.encode()
    return out

# ---------------------------------------------------------------- putting it together
REPAINT = {"c4_road": "etn_stone", "c4_road_u": "etn_edgen", "c4_road_d": "etn_edges", "c4_road_l": "etn_edgew",
           "c4_road_r": "etn_edgee", "c4_road_k": "etn_corner", "c4_road_k2": "etn_corner2",
           "seaside3": "etn_rim", "newstep": "etn_step",
           "wcliff": "etn_earth", "ckado": "etn_earthedge"}


def _repaint(chunk, defs, p, map_id):
    """Streets, steps, earth and pond rims keep the stock geometry; UVs are re-laid so the stones line up.

    The kerb strips can't be trusted by texture name, because Platinum rotates the same picture onto strips running
    either way -- that's what put stepped notches west of the Pokemon Center. Each strip is redrawn from its own
    rectangle instead, with the verge on whichever side hasn't got street beside it."""
    interior = []
    for me in chunk.meshes:
        if chunk.materials[me["material"]]["texture"] == "c4_road":
            for f in me.get("quads", []):
                ps = [me["positions"][i] for i in f]
                interior.append((min(q[0] for q in ps), min(q[2] for q in ps), max(q[0] for q in ps), max(q[2] for q in ps)))
    def street(x0, z0, x1, z1):
        return any(a < x1 and x0 < c and b < z1 and z0 < d for a, b, c, d in interior)
    for me in list(chunk.meshes):
        old = chunk.materials[me["material"]]["texture"]
        if map_id == "046" and old in ("lake", "lakep.1"):
            for f in me.get("quads", []):
                for i in f:
                    x, _, z = me["positions"][i]
                    me["uvs"][i] = [x/2, z/2]
            chunk.materials[me["material"]] = {**defs["etn_water"], "name": me["material"]}
            continue

        if old in ("c4_road_u", "c4_road_d", "c4_road_l", "c4_road_r"):
            for f in me.get("quads", []):
                ps = [me["positions"][i] for i in f]
                x0, z0, x1, z1 = min(q[0] for q in ps), min(q[2] for q in ps), max(q[0] for q in ps), max(q[2] for q in ps)
                if x1 - x0 >= z1 - z0:
                    side = "n" if street(x0, z1, x1, z1 + .6) else "s"
                    uv = [(x0 / 4, 0), (x0 / 4, 1), (x1 / 4, 1), (x1 / 4, 0)]
                else:
                    side = "e" if street(x0 - .6, z0, x0, z1) else "w"
                    uv = [(0, z0 / 4), (0, z1 / 4), (1, z1 / 4), (1, z0 / 4)]
                p.flat(f"etn_edge{side}", x0, z0, x1, z1, GROUND, uv, div=(max(1, round(x1-x0)), max(1, round(z1-z0))))
            me["quads"], me["tris"] = [], []
            continue
        if old in ("wcliff", "ckado"):
            # The routes' own dirt comes into town first: Route 205's reaches the first kerb at x 4, and Route 211's
            # fills the whole gap between the cliffs, where the lawn edge already ends it. Only the rest is town earth.
            keep = []
            for f in me.get("quads", []):
                ps = [me["positions"][i] for i in f]
                x0, z0, x1, z1 = min(q[0] for q in ps), min(q[2] for q in ps), max(q[0] for q in ps), max(q[2] for q in ps)
                route = (map_id == "044" and old == "wcliff" and x0 < 8.61 and z0 >= 13) or \
                        (map_id == "046" and x0 >= 27.99 and 17 < z0 < 26)
                if route:
                    keep.append(f)
                elif old == "wcliff":
                    p.flat("etn_earth", x0, z0, x1, z1, ps[0][1],
                           [(x0/4, z0/4), (x0/4, z1/4), (x1/4, z1/4), (x1/4, z0/4)],
                           div=(max(1,round(x1-x0)), max(1,round(z1-z0))))
                else:
                    keep.append(f)
            if old == "wcliff":
                me["quads"] = keep
                continue
            if map_id == "046":  # split the lawn edge: the east strip stays the shared picture
                east = [f for f in me["quads"] if min(me["positions"][i][0] for i in f) >= 27.99 and 17 < min(me["positions"][i][2] for i in f) < 26]
                me["quads"] = [f for f in me["quads"] if f not in east]
                if east:
                    chunk.meshes.append({**me, "material": me["material"] + "_route", "quads": east, "tris": []})
                    chunk.materials[me["material"] + "_route"] = {**chunk.materials[me["material"]], "name": me["material"] + "_route"}
        if old not in REPAINT:
            continue
        if old in ("c4_road", "wcliff"):
            for me_f in me.get("quads", []) + me.get("tris", []):
                for i in me_f:
                    x, _, z = me["positions"][i]
                    me["uvs"][i] = [x / 4, z / 4]
        chunk.materials[me["material"]] = {**defs[REPAINT[old]], "name": me["material"]}


def _take_out_hedges(chunk, gone):
    """Hedge planters at the given tiles go, so the noticeboard and the bench stand in real gaps in the hedge."""
    n = 0
    for me in chunk.meshes:
        if chunk.materials[me["material"]]["texture"] != "imped":
            continue
        keep = []
        for f in me.get("quads", []):
            ps = [me["positions"][i] for i in f]
            tile = (int(min(q[0] for q in ps)), int(min(q[2] for q in ps)))
            if tile in gone and min(u for u, v in (me["uvs"][i] for i in f)) == .5 and min(me["uvs"][i][1] for i in f) == .5:
                n += 1
            else:
                keep.append(f)
        me["quads"] = keep
    return n


def _cover(chunk, map_id):
    """Every walkable tile still has ground under it, so a dropped face can't leave a hole in the town."""
    rects = []
    for me in chunk.meshes:
        for f in me.get("quads", []) + me.get("tris", []):
            ps = [me["positions"][i] for i in f]
            if max(q[1] for q in ps) - min(q[1] for q in ps) < 1.6 and max(q[1] for q in ps) < 9:
                rects.append((min(q[0] for q in ps), min(q[2] for q in ps), max(q[0] for q in ps), max(q[2] for q in ps)))
    holes = [(x, z) for z in range(32) for x in range(32) if not chunk.permissions[z][x] >> 15
             and not any(a - .01 <= x + .5 <= c + .01 and b - .01 <= z + .5 <= d + .01 for a, b, c, d in rects)]
    assert not holes, f"MAP_{map_id}: no ground under {holes}"


def _plateau(chunk, p, spots):
    """Clone town small-tree faces onto cliff tops, with grass patches."""
    src=[]
    for me in chunk.meshes:
        if chunk.materials[me["material"]]["texture"] in ("g1_treea","g1_treeb"):
            src.append(me)
    if not src: return
    base=min(me["positions"][i][0] for me in src for f in me["quads"][:1] for i in f)
    for x,z,y in spots:
        p.flat("etn_patch",x-1.6-(x%3)*.2,z-1.1,x+1.6+(z%3)*.2,z+1.1,y+.02,[(0,0),(0,1),(1,1),(1,0)],div=(1,1))
        for me in src:
            f0=me["quads"][0]; ps=[me["positions"][i] for i in f0]
            dx,dz=x-(min(q[0] for q in ps)+1),z-sum(q[2] for q in ps)/4
            dy=y-6.0
            for f in me["quads"][:2]:
                nf=[]
                for i in f:
                    me["positions"].append([me["positions"][i][0]+dx,me["positions"][i][1]+dy,me["positions"][i][2]+dz])
                    for k in me:
                        if k not in ("positions","quads","tris","material") and isinstance(me[k],list) and len(me[k])==len(me["positions"])-1: me[k].append(me[k][i])
                    nf.append(len(me["positions"])-1)
                me["quads"].append(nf)

def build(map_id, defs):
    chunk = city_kit.Chunk(map_id)
    p = kit.Piece(defs)
    _repaint(chunk, defs, p, map_id)
    if map_id == "044":
        assert _take_out_hedges(chunk, {(12, 9), (13, 9), (20, 9), (21, 9), (22, 9), (23, 9)}) == 6
        _haven_yard(p)
        p.flat("etn_stone", 8, 21, 15, 23.2, GROUND+.035, rate=.25)  # west island joins street
        p.flat("etn_broken", 1, 20.6, 4.6, 23.6, GROUND+.04, [(0,0),(0,1),(1,1),(1,0)], div=(1,1))
        for x,z in ((22.5,27.5),(17.5,18.5)): p.flat("etn_flag",x-.8,z,x+.8,z+1,GROUND+.04,rate=.5)
        for x,z in ((8.5,13.5),(18.5,13.5)): _lantern(p,x,z,s=1.5)
        for x, z in ((17.5, 18.35), (22.5, 18.35), (22.5, 27.35), (28.5, 9.35)):
            _doorstep(p, x, z)
        for prop in chunk.props:  # the Haven stops using a Pokemon Center door
            if prop["model"] == 70 and prop["pos"][2] < 0:
                prop["model"] = 591
                prop["pos"] = [round((18.125 - 16) * 65536), round(7.02 * 65536), round((7.30 - 16) * 65536)]
    elif map_id == "046":
        chunk.drop(lambda mat, mid, c: chunk.materials[mat]["texture"] in ("lgreen", "lgreenp"))
        _statue(p)
        _doorstep(p, 7.5, 25.35)
        for x, z, y in ((4,12,8.0),(11,14,8.0),(24,19,6.0),(6,24,6.0)):
            p.flat("etn_tuft", x-1, z-.7, x+1, z+.7, y+.035, [(0,0),(0,1),(1,1),(1,0)], div=(1,1))
        chunk.drop(lambda mat, mid, c: chunk.materials[mat]["texture"] == "ngrass" and 25.5 < mid[0] < 28.5 and 4.5 < mid[2] < 6.5)
        p.flat("etn_flag", 26, 5, 28, 6, GROUND + .02, rate=.5)
        for x,z in ():
            p.flat("etn_tuft", x-.8,z-.45,x+.8,z+.45,GROUND+.14,[(0,0),(0,1),(1,1),(1,0)],div=(1,1))
    else:
        for x, z in ((21.5, 4.35), (27.5, 4.35), (10.5, 18.35), (24.5, 18.35)):
            _doorstep(p, x, z)
        p.flat("etn_stone", 15.0, 18, 18.0, 25.8, GROUND + .04, rate=.25)
        p.flat("ngrass", 12, 29.5, 22, 32, GROUND + .02, rate=1)  # the city's grass, right up to the gate
    if map_id=="044":
        for me in chunk.meshes:
            if "tree" in chunk.materials[me["material"]]["texture"]:
                me["quads"]=[f for f in me["quads"] if not (14<sum(me["positions"][i][0] for i in f)/len(f)<19 and 5.5<sum(me["positions"][i][2] for i in f)/len(f)<8.5)]
    _plateau(chunk,p,{"044":[(3.5,1.5,7),(1.5,5,7),(4,9.5,8),(2,12.5,7),(4.5,28,7),(2,30.5,7),(30.5,1.5,7)],
      "046":[(7,1.5,7),(12,2,8),(17,1.5,7),(22,2,8),(26,2,8),(30.5,8,7),(30.5,14,7),(30.5,26,7)],
      "045":[(2,2,7),(5,7.5,7),(4,14,8),(4,21,8),(5,27,8),(8,29,8),(24,26,8),(28,27,8),(28,30.5,8)]}[map_id])
    chunk.add(p)
    _cover(chunk, map_id)
    return chunk.pack()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    with city_kit.locked():
        blob, defs, moving = city_kit.texture_set(SET, textures(), PREFIX)
        defs["wcliff"] = {"name": "wcliff", "texture": "wcliff", "palette": "criff", "size": [16, 16],
                          "repeat": [True, True], "polygon_attr": {"lights": 1, "cull": "back", "fog": True}}
        defs["ngrass"] = {"name": "ngrass", "texture": "ngrass", "palette": "grass", "size": [16, 16],
                          "repeat": [True, True], "polygon_attr": {"lights": 1, "cull": "back", "fog": True}}
        out = {ROOT / city_kit.SETS.format(SET): blob,
               ROOT / "res/prebuilt/data/fldtanime.narc": city_kit.moving_pictures(moving, PREFIX),
               HAVEN: haven_model(), PROP_TEX: haven_textures()}
        out.update({ROOT / city_kit.DATA.format(m): build(m, defs) for m in CHUNKS}); out.update(door_files())
        city_kit.write_or_check(out, args.check)


if __name__ == "__main__":
    main()
