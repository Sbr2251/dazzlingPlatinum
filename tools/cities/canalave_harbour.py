"""Canalave's north harbour, MAP_681: the part this project added north of Platinum's city, redrawn as the same town.

    ~/.venvs/desmume/bin/python tools/cities/canalave_harbour.py [--check]

There is no original chunk to start from, so the builder pins revision 54e1182bce and keeps only what that
revision got right: every walkable tile and height, the three terraces, the stairs, and the yacht Mistral
whole. Everything a player sees around them is drawn again here. The houses are Platinum's own Canalave house
prop, because inventing a near copy of a building that stands fifty tiles south is how the harbour ended up
with Bluffs plaster and three roof colours; what tells the pilot's home, the chartmaker's and the flower shop
apart is a hanging sign and what stands by the door.

Shared paving, kerbs, quay walls, lamps and benches come from canalave_pieces.py, which role canalave wrote
for both halves, and the paving runs to exactly world z 704 with no kerb across either walkable contact. The
bridge keeps its deck and its reach as a plain timber footbridge between stone abutments, because the town
already has its one drawbridge to the south. Coordinates in this file are world tiles unless a helper
says otherwise; the chunk's origin is (32, 672).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canalave_pieces as pieces  # noqa: E402
import city_kit  # noqa: E402

sys.path.insert(0, str(city_kit.ROOT / "tools/valley_windworks"))
import kit  # noqa: E402

ROOT = city_kit.ROOT
PINNED = "54e1182bce"
OX, OZ = 32, 672
QUAY, LANE, SUMMIT = 1.6, 3.1, 4.6      # the three terrace heights, as the collision has them
WATER = -0.5
UP = (0, 1, 0)


# ---------------------------------------------------------------- textures

def _canvas(w, h, c=0):
    return np.full((h, w), c, "uint8")


def _rect(a, x, y, w, h, c):
    a[max(0, y):y + h, max(0, x):x + w] = c
    return a


def _ashlar(courses=4, w=64, h=32, weather=0):
    """Coursed stone for the terrace and shore walls, four tiles by two to a repeat, in the shared stone's own
    colours. The shared cvp_stone is painted for a wall half a tile tall, algae and all, so a wall three tiles
    tall needs the same blocks laid out again at the right scale rather than that picture stretched."""
    img = _canvas(w, h)
    course = h // courses
    for c in range(courses):
        y0 = c * course
        for k in range(-1, w // 16 + 1):
            x = k * 16 + (8 if c % 2 else 0)
            tone = 2 + ((k * 3 + c * 5) % 3 == 0) + ((k + c) % 7 == 0)
            _rect(img, x + 1, y0 + 1, 15, course - 1, min(tone, 3))
            _rect(img, x + 1, y0 + 1, 15, 1, 4)               # each block catches the light on top
            _rect(img, x + 1, y0 + course - 1, 15, 1, 1)
            _rect(img, x + 15, y0 + 1, 1, course - 1, 1)
            if weather and (k * 7 + c * 11) % 9 == 0:         # one damp block in nine, never speckle
                _rect(img, x + 3, y0 + 2, 7, course - 3, 5)
    return img


def _cliff():
    """The headland rock, four tiles square to a repeat: big broken faces in a grey-brown that sits under
    the town's stone, each face lit from the same side. One scale everywhere, and no strata stripes."""
    img = _canvas(64, 64, 2)
    seeds = []
    rng = np.random.default_rng(681)
    for gy in range(-1, 7):
        for gx in range(-1, 7):
            seeds.append((gx * 12 + int(rng.integers(1, 11)), gy * 12 + int(rng.integers(1, 11)),
                          int(rng.integers(0, 4))))
    for y in range(64):
        for x in range(64):
            near = sorted(((x - sx) ** 2 + (y - sy) ** 2, sx, sy, t) for sx, sy, t in seeds)
            (d, sx, sy, t), (d2, *_ ) = near[0], near[1]
            tone = 1 + t
            if x < sx - 3:
                tone = min(5, tone + 1)                       # faces catch the light on one side
            if y > sy + 5:
                tone = max(1, tone - 1)
            img[y, x] = max(0, tone - 2) if d2 - d < 10 else tone
    return img


def _sign(kind):
    """One hanging sign: a cobalt board with a cream border and the trade painted plainly on it."""
    img = _canvas(32, 32)
    _rect(img, 1, 1, 30, 30, 1)
    _rect(img, 3, 3, 26, 26, 2)
    _rect(img, 5, 5, 22, 22, 3)
    img[3:5, 14:18] = 0
    if kind == "sail":
        for y in range(8, 24):                                # a green sail, the one her father watches for
            _rect(img, 15, y, 1, 1, 4)
            _rect(img, 16, y, max(1, (y - 7) * 10 // 16), 1, 5)
            _rect(img, 15 - max(1, (y - 10) * 6 // 14) if y > 10 else 15, y,
                  max(0, (y - 10) * 6 // 14), 1, 2)
        _rect(img, 8, 24, 17, 2, 4)
        _rect(img, 10, 26, 13, 1, 4)
    elif kind == "chart":
        for i in range(9):                                    # a compass rose
            img[16 - i, 15:17] = img[16 + i, 15:17] = 6
            img[15:17, 16 - i] = img[15:17, 16 + i] = 6
            if i < 7:
                img[16 - i, 16 - i] = img[16 + i, 16 + i] = 2
                img[16 - i, 16 + i] = img[16 + i, 16 - i] = 2
        _rect(img, 13, 13, 6, 6, 6)
        _rect(img, 15, 15, 2, 2, 3)
        for x, y in ((8, 8), (22, 8), (8, 22), (22, 22)):
            _rect(img, x, y, 2, 2, 2)
    else:
        for cx, cy, c in ((16, 11, 7), (10, 16, 8), (22, 16, 7), (13, 9, 8), (20, 9, 6)):
            for dy in range(-3, 4):
                for dx in range(-3, 4):
                    if dx * dx + dy * dy <= 10:
                        img[cy + dy, cx + dx] = c
            img[cy, cx] = 6
        for i in range(7):                                    # stems into a bucket
            img[17 + i, 12 + i // 2] = img[17 + i, 20 - i // 2] = img[17 + i, 16] = 5
        _rect(img, 11, 23, 11, 5, 4)
        _rect(img, 11, 23, 11, 1, 2)
    return img


def _chart_board():
    """A harbour chart pinned to a board: cream paper, a blue coast, the channel and a red mark."""
    img = _canvas(32, 32, 1)
    _rect(img, 2, 2, 28, 28, 2)
    for y in range(2, 30):                                    # the sea, west and south of the headland
        edge = 9 + (y * y) // 40 if y < 18 else 17 - (y - 18)
        _rect(img, 2, y, max(2, edge - 2), 1, 3)
        img[y, min(29, edge)] = 4
    for i in range(20):                                       # the channel, dashed
        if i % 4 < 2:
            _rect(img, 5 + i // 3, 27 - i, 2, 1, 5)
    _rect(img, 20, 7, 5, 5, 4)                                # the tower, and the town under it
    _rect(img, 18, 16, 9, 3, 6)
    _rect(img, 19, 21, 7, 2, 6)
    img[12:15, 11:14] = 7
    img[13, 12] = 2
    _rect(img, 2, 2, 28, 1, 0)
    return img


def _crate():
    img = _canvas(32, 32, 2)
    for i in range(4):
        _rect(img, 0, i * 8, 32, 1, 0)
        _rect(img, 0, i * 8 + 1, 32, 1, 3)
        _rect(img, (i * 11) % 24, i * 8 + 4, 8, 1, 3)
    for x, y, w, h in ((0, 0, 32, 4), (0, 28, 32, 4), (0, 0, 4, 32), (28, 0, 4, 32)):
        _rect(img, x, y, w, h, 1)
    _rect(img, 0, 0, 32, 1, 3)
    _rect(img, 12, 13, 8, 6, 4)                               # a stencilled mark, no lettering to go illegible
    _rect(img, 14, 15, 4, 2, 2)
    return img


def _staves():
    img = _canvas(32, 32, 2)
    for x in range(0, 32, 4):
        _rect(img, x, 0, 1, 32, 0)
        _rect(img, x + 1, 0, 1, 32, 3)
    for y in (4, 15, 26):
        _rect(img, 0, y, 32, 3, 4)
        _rect(img, 0, y, 32, 1, 5)
    return img


def _flowers():
    """A bucketful of coastal blooms, cut out, so two crossed quads read as a bunch from the street."""
    img = _canvas(32, 32)
    rng = np.random.default_rng(62)
    for _ in range(46):
        x, y = int(rng.integers(4, 28)), int(rng.integers(3, 18))
        if (x - 16) ** 2 / 170 + (y - 11) ** 2 / 70 < 1:
            _rect(img, x, y, 3, 3, 1)
    for x, y, c in ((9, 7, 2), (16, 4, 3), (23, 8, 2), (12, 13, 4), (20, 14, 3),
                    (16, 10, 2), (7, 12, 3), (25, 13, 4), (13, 6, 4), (19, 7, 2)):
        _rect(img, x - 2, y - 2, 5, 5, c)
        _rect(img, x - 1, y - 3, 3, 7, c)
        img[y, x] = 5
    for i in range(10):
        img[18 + i, 11 + i // 3] = img[18 + i, 21 - i // 3] = img[18 + i, 16] = 1
    return img


def _coil():
    img = _canvas(32, 32)
    for y in range(32):
        for x in range(32):
            d = math.hypot(x - 15.5, y - 15.5)
            if 4 < d < 15:
                img[y, x] = 1 + (int(d) % 3 == 0) + (int(d + (x > 16)) % 3 == 2)
    return img


def _arch():
    """The tower's arch face, with the opening cut out of it so the recess behind is real depth. Voussoirs
    follow the curve, and one stone on the right has slipped."""
    img = _canvas(64, 64, 2)
    for c in range(8):                                        # the wall the arch is set into
        y0 = c * 8
        img[y0] = 1
        img[y0 + 1] = 4
        for k in range(5):
            x = k * 16 + (8 if c % 2 else 0)
            if 0 <= x < 64:
                img[y0:y0 + 8, x] = 1
            _rect(img, x + 1, y0 + 2, 15, 6, 3 if (k + c) % 3 else 2)
    cx, spring, r = 31.5, 30, 17
    for y in range(64):
        for x in range(64):
            d = math.hypot(x - cx, y - spring) if y <= spring else abs(x - cx)
            if r < d < r + 9 and y < spring + 4:
                img[y, x] = 4 if int((math.atan2(spring - y, x - cx) * 9) % 2) else 3
                if d < r + 1.5 or d > r + 8:
                    img[y, x] = 1
            if d <= r and y >= 8:
                img[y, x] = 0                                 # the opening itself
    for a in range(10):                                       # joints between voussoirs
        t = math.pi * a / 9
        for d in range(int(r), int(r + 9)):
            x, y = round(cx + d * math.cos(t)), round(spring - d * math.sin(t))
            if 0 <= x < 64 and 0 <= y < 64:
                img[y, x] = 1
    _rect(img, 44, 17, 7, 6, 1)                               # the slipped stone, and the dark behind it
    _rect(img, 45, 18, 6, 4, 3)
    img[58:] = np.where(img[58:] == 0, 0, 1)                  # damp at the foot
    # Colour 0 is the hole in a cut texture, so joints and shade take the next colour down.
    return img


def _tower_door():
    img = _canvas(32, 64, 1)
    for x in range(0, 32, 4):
        _rect(img, x, 0, 1, 64, 0)
        _rect(img, x + 1, 0, 1, 64, 2)
    _rect(img, 15, 0, 2, 64, 0)
    for y in (8, 30, 52):                                     # iron bands and their studs
        _rect(img, 0, y, 32, 4, 3)
        _rect(img, 0, y, 32, 1, 4)
        for x in range(3, 32, 6):
            img[y + 2, x] = 4
    _rect(img, 11, 34, 3, 6, 3)
    _rect(img, 18, 34, 3, 6, 3)
    img[:6] = 0                                               # the dark under the arch
    return img


def _slit(violet=False):
    """A narrow tower window. The ordinary ones are dark glass with sky in them; the highest is not."""
    img = _canvas(16, 32)
    _rect(img, 2, 1, 12, 30, 1)
    _rect(img, 4, 3, 8, 27, 2)
    for y in range(5, 29):
        _rect(img, 5, y, 6, 1, 4 if violet and 9 < y < 24 else 3)
    _rect(img, 6, 6, 2, 8, 5)
    if violet:
        _rect(img, 7, 10, 2, 13, 5)
    _rect(img, 2, 29, 12, 2, 1)
    img[1, 5:11] = 1
    return img


def _compass():
    """The one medallion, inlaid in the quay where sailors can see the channel: cobalt and brass on stone."""
    img = _canvas(64, 64, 1)
    for y in range(64):
        for x in range(64):
            d = math.hypot(x - 31.5, y - 31.5)
            if d > 31:
                img[y, x] = 0
            elif d > 28:
                img[y, x] = 2
            elif d > 25:
                img[y, x] = 3
            elif d > 23:
                img[y, x] = 2
    for a in range(8):
        t = math.pi * a / 4
        long = 24 if a % 2 == 0 else 15
        for i in range(long):
            w = max(0, 3 - i // 6)
            for s in range(-w, w + 1):
                x = round(31.5 + i * math.sin(t) + s * math.cos(t))
                y = round(31.5 - i * math.cos(t) + s * math.sin(t))
                if 0 <= x < 64 and 0 <= y < 64:
                    img[y, x] = 4 if s <= 0 else 5
    for y in range(64):
        for x in range(64):
            if math.hypot(x - 31.5, y - 31.5) < 5:
                img[y, x] = 5
    _rect(img, 30, 2, 4, 6, 6)                                # north, in the posts' red
    return img


def _glass_blocks():
    """The yacht's windows at the houses' pixel scale: one flat blue window in a white frame to a repeat."""
    img = _canvas(32, 32, 0)
    _rect(img, 3, 4, 26, 24, 1)
    _rect(img, 5, 6, 22, 20, 2)
    _rect(img, 5, 6, 22, 6, 3)
    _rect(img, 8, 7, 5, 12, 4)
    _rect(img, 17, 12, 8, 12, 4)   # warm cabin light, which the engine picks up after dark
    return img


def _buoy():
    img = _canvas(32, 32)
    for y in range(32):
        for x in range(32):
            d = math.hypot(x - 15.5, y - 15.5)
            if 8 < d < 15:
                img[y, x] = 2 if (abs(x - 15.5) < 4 or abs(y - 15.5) < 4) else 1
                if d > 13.5 or d < 9.5:
                    img[y, x] = 3 if img[y, x] == 2 else 4
    return img


def _net():
    img = _canvas(32, 32)
    for i in range(-32, 64, 6):
        for k in range(32):
            if 0 <= i + k < 32:
                img[k, i + k] = 1
            if 0 <= i - k < 32:
                img[k, i - k] = 2
    return img


def textures():
    tex = kit.tex
    stone = "55606a 667482 7e8e9c 8fa0ae b0bcc6 4e5e5c"
    sign = "2e3642 16365e f0e6cc 1d4e8b 4a3018 2e7a5e c8a03a d86a8a f0f0e0"
    return {
        "cvn_stone": tex(_ashlar(), stone),
        "cvn_tower": tex(_ashlar(courses=4, h=64, weather=1),
                         "4c5864 5d6b78 7d8b9a 8d9cab aebcc8 46545e"),
        "cvn_cliff": tex(_cliff(), "5d5a55 736e66 8a8378 9e968a b2aa9e c4bcaf"),
        "cvn_arch": tex(_arch(), "000000 39424e 7d8b9a 8d9cab b4c2ce", "cut"),
        "cvn_tdoor": tex(_tower_door(), "141c28 1d3a5e 2e557e 2e3642 7b8b9c"),
        "cvn_win": tex(_slit(), "000000 8d9cab 39424e 1d2c3e 2e4a66 7ba4c5", "cut"),
        "cvn_rift": tex(_slit(True), "000000 8d9cab 39424e 241a3e 4e2e8b 7a5ec5", "cut"),
        "cvn_sail": tex(_sign("sail"), sign),
        "cvn_rose": tex(_sign("chart"), sign),
        "cvn_bloom": tex(_sign("flower"), sign),
        "cvn_chart": tex(_chart_board(), "4a3018 86603a f0e6cc 4a94f6 5d5750 1d4e8b 94a4a4 b41010"),
        "cvn_crate": tex(_crate(), "3d2812 644424 94704a b08a5c 1d4e8b"),
        "cvn_staves": tex(_staves(), "3d2812 644424 86603a a87e52 333d4a 7b8b9c"),
        "cvn_flowers": tex(_flowers(), "000000 2e6a3e d86a8a f0d488 f0f0e0 c8a03a", "cut"),
        "cvn_coil": tex(_coil(), "000000 86603a a87e52 c8a673", "cut"),
        "cvn_compass": tex(_compass(), "000000 94bdac 626a6a 16365e 1d4e8b c8a03a b41010", "cut"),
        "cvn_wet": tex(np.tile(np.array([[1], [1], [2], [0]], "uint8"), (4, 16)),
                       "2e3e3a 4a6a62 5d7d72"),
        "cvn_cabin": tex(_glass_blocks(), "eef2f2 24303e 2e3a4e 5a6a7e f0c85a"),
        "cvn_buoy": tex(_buoy(), "000000 eef2f2 b41010 7b0000 a87e52", "cut"),
        "cvn_net": tex(_net(), "000000 5a6a62 8aa49a", "cut"),
        "cvn_slate": tex(_ashlar(courses=6, h=32), "14264e 1d3a6e 28509c 3264b4 5a84c5 1d3a6e"),
        "cvn_dark": tex(np.full((16, 16), 1, "uint8"), "0c1018 141c28 1d2c3e", lit=False),
        "cvn_green": tex(np.full((16, 16), 1, "uint8"), "1d4e3e 2e7a5e 4a9a72"),
    }


# ---------------------------------------------------------------- drawing in world tiles

def _pt(q):
    return (q[0] - OX, q[1], q[2] - OZ)


def quad(p, mat, a, b, c, d, uv=None, n=None, div=(1, 1)):
    p.quad(mat, _pt(a), _pt(b), _pt(c), _pt(d),
           uv or [(0, 0), (0, 1), (1, 1), (1, 0)], n, div=div)


def flat(p, mat, x0, z0, x1, z1, y, rate=1.0, uv=None):
    uv = uv or [(x0 * rate, z0 * rate), (x0 * rate, z1 * rate),
                (x1 * rate, z1 * rate), (x1 * rate, z0 * rate)]
    p.flat(mat, x0 - OX, z0 - OZ, x1 - OX, z1 - OZ, y, uv=uv)


def pave(p, x0, z0, x1, z1, y=0, dark=False):
    (pieces.paving_dark if dark else pieces.paving)(
        p, x0 - OX, z0 - OZ, x1 - OX, z1 - OZ, y, world=(OX, OZ))


def box(p, mat, x, y, z, w, h, d, yaw=0, pitch=0, **kw):
    with p.at(x - OX, y, z - OZ, yaw=yaw, pitch=pitch):
        p.box(mat, w, h, d, **kw)


def shadow(p, x, z, w, d=None, y=0.012):
    flat(p, "cvp_shadow", x - w / 2, z - (d or w) / 2, x + w / 2, z + (d or w) / 2, y,
         uv=[(0, 0), (0, 1), (1, 1), (1, 0)])


def _seg(a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dz) or 1
    return (dx / n, dz / n), (dz / n, -dx / n), n     # the second points at the land, as in canalave_pieces


def _prism(p, a, b, o0, o1, y0, y1, top, side):
    d, land, n = _seg(a, b)
    pt = lambda q, o, y: (q[0] + land[0] * o, y, q[1] + land[1] * o)  # noqa: E731
    u = n / 2
    quad(p, top, pt(a, o0, y1), pt(b, o0, y1), pt(b, o1, y1), pt(a, o1, y1),
         [(0, 0), (u, 0), (u, 1), (0, 1)], UP, div=(max(1, round(n)), 1))
    for o, sgn in ((o0, -1), (o1, 1)):
        q = (pt(a, o, y1), pt(a, o, y0), pt(b, o, y0), pt(b, o, y1))
        quad(p, side, *(q if sgn < 0 else (q[3], q[2], q[1], q[0])),
             [(0, 0), (0, .3), (u, .3), (u, 0)], (sgn * land[0], 0, sgn * land[1]),
             div=(max(1, round(n)), 1))
    for q, sgn in ((b, 1), (a, -1)):
        c = (pt(q, o0, y1), pt(q, o0, y0), pt(q, o1, y0), pt(q, o1, y1))
        quad(p, side, *(c if sgn > 0 else (c[3], c[2], c[1], c[0])),
             [(0, 0), (0, .3), (.2, .3), (.2, 0)], (sgn * d[0], 0, sgn * d[1]))


def parapet(p, points, y):
    """The shared quay parapet's exact shape, drawn where a terrace drops instead of where water does."""
    for a, b in zip(points, points[1:]):
        _prism(p, a, b, .02, .34, y - .02, y + .30, "cvn_stone", "cvn_stone")
        _prism(p, a, b, -.06, .40, y + .30, y + .40, "cvp_coping", "cvp_coping")


def sloped_parapet(p, a, b):
    """The quay parapet following a ramp: a and b are (x, y, z) on the water's edge, land on the left."""
    d, land, n = _seg((a[0], a[2]), (b[0], b[2]))
    for o0, o1, h0, h1, mat in ((.02, .34, -.02, .30, "cvn_stone"), (-.06, .40, .30, .40, "cvp_coping")):
        pt = lambda q, o, h: (q[0] + land[0] * o, q[1] + h, q[2] + land[1] * o)  # noqa: E731
        quad(p, mat, pt(a, o0, h1), pt(b, o0, h1), pt(b, o1, h1), pt(a, o1, h1),
             [(0, 0), (n / 2, 0), (n / 2, 1), (0, 1)], UP, div=(max(1, round(n)), 1))
        for o, sgn in ((o0, -1), (o1, 1)):
            q = (pt(a, o, h1), pt(a, o, h0), pt(b, o, h0), pt(b, o, h1))
            quad(p, mat, *(q if sgn < 0 else (q[3], q[2], q[1], q[0])),
                 [(0, 0), (0, .25), (n / 2, .25), (n / 2, 0)],
                 (sgn * land[0], 0, sgn * land[1]), div=(max(1, round(n)), 1))


def wall(p, points, top, base, mat="cvn_stone", guard=True, foam=False, scale=2.0):
    """A stone face along a polyline, land on the left, blocks at one scale however tall it is."""
    for a, b in zip(points, points[1:]):
        d, land, n = _seg(a, b)
        u, v = n / 4, (top - base) / scale
        quad(p, mat, (a[0], top, a[1]), (a[0], base, a[1]), (b[0], base, b[1]), (b[0], top, b[1]),
             [(0, 0), (0, v), (u, v), (u, 0)], (-land[0], 0, -land[1]),
             div=(max(1, round(n)), max(1, round(top - base))))
        if foam:
            quad(p, "cvn_wet", (a[0] - land[0] * .012, WATER + .28, a[1] - land[1] * .012),
                 (a[0] - land[0] * .012, WATER - .2, a[1] - land[1] * .012),
                 (b[0] - land[0] * .012, WATER - .2, b[1] - land[1] * .012),
                 (b[0] - land[0] * .012, WATER + .28, b[1] - land[1] * .012),
                 [(0, 0), (0, 1), (n, 1), (n, 0)], (-land[0], 0, -land[1]))
            out = lambda q: (q[0] - land[0] * .34, WATER + .014, q[1] - land[1] * .34)  # noqa: E731
            quad(p, "cvp_foam", (a[0], WATER + .014, a[1]), (b[0], WATER + .014, b[1]), out(b), out(a),
                 [(0, 0), (n / 4, 0), (n / 4, 1), (0, 1)], UP, div=(max(1, round(n)), 1))
    if guard:
        parapet(p, points, top)


def cliff(p, points, top, base=WATER - .25, guard=False):
    wall(p, points, top, base, "cvn_cliff", guard=guard, scale=4.0)


def pine(p, x, z, y):
    """One of Canalave's own conical trees, on the geometry its stock texture was painted for."""
    layers = [(.6875, 1.8555, .1260, 2.6445, -1.0010, (0.0, .65625, .34375, 1.0)),
              (1.03125, 1.1494, .4551, 2.2256, -1.0801, (0.0, 0.0, .53125, .46875)),
              (1.25, .4531, .6201, 1.6719, -1.1201, (.34375, .4375, 1.0, 1.0)),
              (1.0, .0566, .9375, .0566, -.9375, (.53125, 0.0, 1.0, .4375))]
    for half, lo, zlo, hi, zhi, (u0, v0, u1, v1) in layers:
        quad(p, "tree01", (x - half, y + lo, z + zlo), (x + half, y + lo, z + zlo),
             (x + half, y + hi, z + zhi), (x - half, y + hi, z + zhi),
             [(u0, v1), (u1, v1), (u1, v0), (u0, v0)], (0, .45, 1))


FOOTPRINTS = []
GROUND = [(38, 665, 64, 680), (38, 680, 64, 686), (40, 686, 47, 687.33), (54, 686, 64, 690.3),
          (35.8, 690.3, 60.8, 694), (35.8, 694, 38.8, 704), (57.8, 694, 60.8, 702),
          (47, 701.8, 61.2, 704)]      # where stone or ground is actually drawn


def lamp(p, x, z, y=0):
    FOOTPRINTS.append(("lamp", x, z, .18))
    pieces.lamp(p, x - OX, z - OZ, y)


def bench(p, x, z, y=0, yaw=180):
    pieces.bench(p, x - OX, z - OZ, y, yaw=yaw)


def timber(p, a, b, r=.09):
    pieces.timber(p, _pt(a), _pt(b), r)


def rail(p, points, y, posts=True):
    """A timber railing for the bridge: posts on the deck edge and two rails, low enough to see the water."""
    for a, b in zip(points, points[1:]):
        d, land, n = _seg((a[0], a[2]), (b[0], b[2]))
        if posts:
            count = max(1, round(n / .8))
            for i in range(count + 1):
                t = i / count
                q = tuple(a[k] + (b[k] - a[k]) * t for k in range(3))
                timber(p, (q[0], q[1], q[2]), (q[0], q[1] + .88, q[2]), .075)
        for h, r in ((.88, .09), (.5, .06), (.14, .05)):
            timber(p, (a[0], a[1] + h, a[2]), (b[0], b[1] + h, b[2]), r)


# ---------------------------------------------------------------- harbour things

def crate(p, x, z, y, s=.72, yaw=0, up=0):
    FOOTPRINTS.append(("crate", x, z, s / 2))
    shadow(p, x, z, s + .25, y=y + .012)
    box(p, "cvn_crate", x, y + up, z, s, s * .82, s, yaw=yaw)


def barrel(p, x, z, y):
    FOOTPRINTS.append(("barrel", x, z, .31))
    shadow(p, x, z, .75, y=y + .012)
    with p.at(x - OX, y, z - OZ):
        p.tube("cvn_staves", [(.24, 0), (.29, .12), (.31, .38), (.29, .64), (.24, .76)],
               n=10, rate=(.2, 1.3), cap="cvp_plank")


def rope_coil(p, x, z, y, s=.85):
    flat(p, "cvn_coil", x - s / 2, z - s / 2, x + s / 2, z + s / 2, y + .025,
         uv=[(0, 0), (0, 1), (1, 1), (1, 0)])


def buckets(p, x, z, y):
    for dx, dz in ((-0.42, 0), (0.05, .08), (.5, -.02)):
        shadow(p, x + dx, z + dz, .5, y=y + .012)
        with p.at(x + dx - OX, y, z + dz - OZ):
            p.tube("cvp_iron", [(.15, 0), (.19, .36), (.21, .40)], n=9, rate=(.25, 1), smooth=False)
        for yaw in (0, 90):
            a = math.radians(yaw)
            dx2, dz2 = .42 * math.cos(a), .42 * math.sin(a)
            quad(p, "cvn_flowers",
                 (x + dx - dx2, y + 1.08, z + dz - dz2), (x + dx - dx2, y + .30, z + dz - dz2),
                 (x + dx + dx2, y + .30, z + dz + dz2), (x + dx + dx2, y + 1.08, z + dz + dz2),
                 [(0, 0), (0, 1), (1, 1), (1, 0)], (0, .3, 1))


def sign(p, mat, x, y, z):
    """A painted sign flat and square on the wall beside a door."""
    quad(p, mat, (x - .4, y + 2.15, z + .07), (x - .4, y + 1.35, z + .07),
         (x + .4, y + 1.35, z + .07), (x + .4, y + 2.15, z + .07), n=(0, 0, 1))


def cart(p, x, z, y, yaw=0):
    """A hand cart with a crate still on it, left where the quay work stopped."""
    shadow(p, x, z, 1.9, 1.1, y=y + .012)
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    at = lambda a, b: (x + a * c + b * s, z - a * s + b * c)  # noqa: E731
    box(p, "cvp_plank", x, y + .48, z, 1.55, .09, .82, yaw=yaw)
    for b in (-.38, .38):
        q = at(0, b)
        box(p, "cvp_wood", q[0], y + .57, q[1], 1.55, .16, .06, yaw=yaw)
        w = at(-.25, b * 1.18)
        with p.at(w[0] - OX, y + .34, w[1] - OZ, yaw=yaw, pitch=90):
            p.tube("cvp_iron", [(.32, -.045), (.36, 0), (.32, .045)], n=12, rate=(.2, 1),
                   cap="cvp_iron", smooth=False)
        a, b2 = at(.72, b), at(1.08, b)
        timber(p, (a[0], y + .5, a[1]), (b2[0], y + .18, b2[1]), .04)
        q = at(.68, b)
        timber(p, (q[0], y, q[1]), (q[0], y + .48, q[1]), .04)
    q = at(-.3, 0)
    crate(p, q[0], q[1], y + .57, .66, yaw=yaw)
    q = at(.38, .05)
    rope_coil(p, q[0], q[1], y + .57, .55)


# ---------------------------------------------------------------- the terraces

def stairs(p, x, z, high, low):
    """One of the two flights, in the terraces' own stone. The collision rises over the same three rows."""
    steps = 9
    for i in range(steps):
        za = z + i * 3 / steps
        y = high - (high - low) * i / steps
        box(p, "cvn_stone", x + 1.5, y - .2, za + 1.5 / steps, 3.0, .2, 3 / steps + .02,
            top="cvn_stone")
    flat(p, "cvn_stone", x - .45, z - .2, x + 3.45, z + 3.2, low + .005, rate=.25)
    for sx in (x - .18, x + 3.18):
        box(p, "cvn_stone", sx, low, z + 1.5, .42, .35, 3.3)
        # A sloped cheek with a coping cap, instead of the old lamp posts at every corner.
        quad(p, "cvn_stone", (sx, high + .30, z - .1), (sx, low - .1, z - .1),
             (sx, low - .1, z + 3.1), (sx, low + .30, z + 3.1),
             [(0, 0), (0, .8), (.8, .8), (.8, .35)], (1 if sx > x else -1, 0, 0))
        timber_y = [(high + .34, z - .1), (low + .34, z + 3.1)]
        quad(p, "cvp_coping", (sx - .20, timber_y[0][0], timber_y[0][1]),
             (sx - .20, timber_y[1][0], timber_y[1][1]), (sx + .20, timber_y[1][0], timber_y[1][1]),
             (sx + .20, timber_y[0][0], timber_y[0][1]),
             [(0, 0), (1.6, 0), (1.6, 1), (0, 1)], UP)


def terraces(p):
    # Inside the chunk the water is canalave's exactly, same height and phase, ending at z 704. The sheets
    # outside sit a touch higher, because the neighbouring sea chunks lie at -0.5 and would fight them.
    for x0, z0, x1, z1, yy in ((32, 672, 64, 704, WATER), (16, 666, 32, 704, WATER + .06),
                               (64, 666, 79.5, 704, WATER + .06), (32, 666, 64, 672, WATER + .06)):
        quad(p, "cvp_water", (x0, yy, z0), (x0, yy, z1), (x1, yy, z1), (x1, yy, z0),
             [(x0 / 8, z0 / 8), (x0 / 8, z1 / 8), (x1 / 8, z1 / 8), (x1 / 8, z0 / 8)], UP, div=(4, 4))
    for x0, z0, x1, z1 in ((16, 666, 32, 704), (64, 666, 79.5, 704), (32, 666, 64, 672)):
        pieces.water(p, x0 - OX, z0 - OZ, x1 - OX, z1 - OZ, WATER + .06, world=(OX, OZ))

    # The headland's natural flanks, and the grass they carry at lane level.
    for shore, flip in (([(16, 684), (21, 680.5), (27, 678.5), (33, 679.5), (38, 682)], 0),
                        ([(64, 684), (69, 682), (74, 680.5), (79.5, 683.5)], 1)):
        cliff(p, shore, LANE)
        for a, b in zip(shore, shore[1:]):
            quad(p, "ngrass", (a[0], LANE, 665), (a[0], LANE, a[1]), (b[0], LANE, b[1]),
                 (b[0], LANE, 665), [(a[0], 665), (a[0], a[1]), (b[0], b[1]), (b[0], 665)], UP)
        for a, b in zip(shore, shore[1:]):                    # foam where the sea touches the rock
            d, land, n = _seg(a, b)
            out = lambda q, land=land: (q[0] - land[0] * .4, WATER + .014, q[1] - land[1] * .4)  # noqa: E731
            quad(p, "cvp_foam", (a[0], WATER + .014, a[1]), (b[0], WATER + .014, b[1]), out(b), out(a),
                 [(0, 0), (n / 4, 0), (n / 4, 1), (0, 1)], UP)

    # Lane and summit tops: paving where people walk, plain grass everywhere else.
    flat(p, "ngrass", 38, 680, 64, 686, LANE)
    flat(p, "ngrass", 40, 686, 47, 687.33, LANE)
    pave(p, 38, 680, 62.4, 686, LANE + .012)
    pave(p, 40, 686, 47, 687.33, LANE + .012)
    pave(p, 54, 686, 64, 690.3, QUAY)
    pave(p, 54, 688.8, 64, 690.3, QUAY + .008, dark=True)
    flat(p, "ngrass", 38, 665, 64, 680, SUMMIT)
    pave(p, 40.8, 675.7, 52.2, 680, SUMMIT + .012)
    pieces.kerb(p, [(x - OX, z - OZ) for x, z in
                    ((40.8, 680), (40.8, 675.7), (52.2, 675.7), (52.2, 680))], SUMMIT + .012)
    pieces.kerb(p, [(62.4 - OX, 682.3 - OZ), (62.4 - OX, 686 - OZ)], LANE + .012)

    # The built shore, in one stone, with the parapet broken only where the bridge lands.
    shore = [(38, 682), (38, 686), (40, 686), (40, 687.33), (47, 687.33), (47, 686), (54, 686)]
    wall(p, shore, LANE, WATER - .25, foam=True)
    wall(p, [(54, 686), (54, 690.3)], QUAY, WATER - .25, foam=True)
    wall(p, [(54, 690.3), (64, 690.3)], QUAY, WATER - .25, guard=False, foam=True)
    parapet(p, [(60.8, 690.3), (64, 690.3)], QUAY)
    wall(p, [(64, 690.3), (64, 686)], QUAY, WATER - .25, foam=True)
    wall(p, [(64, 686), (64, 684)], LANE, WATER - .25, foam=True)

    # Retaining walls between the terraces. Land stays on the left, so a south-facing wall walks east.
    wall(p, [(54, 686), (56, 686)], LANE, QUAY - .05)
    wall(p, [(59, 686), (64, 686)], LANE, QUAY - .05)
    wall(p, [(38, 680), (44, 680)], SUMMIT, LANE - .05)
    wall(p, [(47, 680), (64, 680)], SUMMIT, LANE - .05)
    wall(p, [(64, 680), (64, 672.5)], SUMMIT, LANE - .05, guard=False)
    wall(p, [(38, 672.5), (38, 680)], SUMMIT, LANE - .05, guard=False)
    stairs(p, 56, 686, LANE, QUAY)
    stairs(p, 44, 680, SUMMIT, LANE)

    # The cliff behind the tower: two stepped beds with grass ledges, not one sheer decorated wall.
    for z0, z1, y0, y1 in ((672.5, 670.0, SUMMIT, 7.4), (670.0, 667.5, 7.4, 10.2)):
        line = [(18, z0 + 2.5), (26, z0 + 1.1), (34, z0 + .4), (42, z0), (52, z0 + .3), (64, z0), (72, z0 + 1.2), (79.5, z0 + 3.5)]
        cliff(p, line, y1, y0 - .1)
        for a, b in zip(line, line[1:]):
            quad(p, "ngrass", (a[0], y1, z1 - (a[1] - z0)), (a[0], y1, a[1]), (b[0], y1, b[1]),
                 (b[0], y1, z1 - (b[1] - z0)),
                 [(a[0], z1), (a[0], a[1]), (b[0], b[1]), (b[0], z1)], UP)
    flat(p, "ngrass", 16, 665, 79.5, 668.5, 10.2)

    # Canalave's pines, in the rows Platinum plants, and none of them over a roof or a door.
    trees = [(39.2, 677.5, SUMMIT), (39.2, 674.5, SUMMIT), (54.5, 677.5, SUMMIT),
             (57, 676, SUMMIT), (59.5, 677.5, SUMMIT), (62, 676, SUMMIT), (62.5, 679, SUMMIT),
             (54.5, 673.5, SUMMIT), (59, 673.5, SUMMIT),
             (39.3, 681.3, LANE), (63.2, 681.3, LANE), (63.2, 684, LANE)]
    trees += [(x, 676.5 - (i % 2), LANE) for i, x in enumerate((20, 23, 26, 29, 32, 35))]
    trees += [(x, 678 - (i % 2), LANE) for i, x in enumerate((67, 70, 73, 76))]
    trees += [(x, 669.6, 7.4) for x in (24, 30, 36, 58, 65, 72)]
    trees += [(x, 668.8, 10.2) for x in (21, 27, 33, 40, 55, 62, 69, 76)]
    trees += [(36.5, 675.5, SUMMIT), (39, 672.8, SUMMIT), (57, 679, SUMMIT), (63, 678, SUMMIT),
              (34, 676, LANE), (67, 681, LANE), (71, 682.5, LANE)]
    for x, z, y in trees:
        pine(p, x, z, y)


# ---------------------------------------------------------------- the bridge

def _deck(p, x0, z0, y0, x1, z1, y1, mat="cvp_pave", along="x"):
    """A deck slab between two edges, with the shared flags laid by world tiles even on a ramp."""
    if along == "x":
        a, b, c, d = (x0, y0, z0), (x0, y0, z1), (x1, y1, z1), (x1, y1, z0)
    else:
        a, b, c, d = (x0, y0, z0), (x0, y1, z1), (x1, y1, z1), (x1, y0, z0)
    if mat == "cvp_pave":
        uv = [(q[0] / 4, q[2] / 4) for q in (a, b, c, d)]
    else:
        n = math.hypot(x1 - x0, z1 - z0)
        uv = [(0, 0), (0, 3.4), (n / 3, 3.4), (n / 3, 0)] if along == "x" else \
             [(0, 0), (n / 1.5, 0), (n / 1.5, 1.5), (0, 1.5)]
    quad(p, mat, a, b, c, d, uv, UP, div=(max(1, round(abs(x1 - x0))), max(1, round(abs(z1 - z0)))))


def _fascia(p, a, b, drop=.78):
    d, land, n = _seg((a[0], a[2]), (b[0], b[2]))
    quad(p, "cvn_stone", a, (a[0], a[1] - drop, a[2]), (b[0], b[1] - drop, b[2]), b,
         [(0, 0), (0, drop / 2), (n / 4, drop / 2), (n / 4, 0)],
         (-land[0], 0, -land[1]), div=(max(1, round(n)), 1))


def pier(p, x0, x1, z0, z1, top=QUAY):
    box(p, "cvn_stone", (x0 + x1) / 2, WATER - .25, (z0 + z1) / 2, x1 - x0, top - WATER + .25,
        z1 - z0, top="cvp_coping")
    box(p, "cvn_wet", (x0 + x1) / 2, WATER - .2, (z0 + z1) / 2, x1 - x0 + .06, .5, z1 - z0 + .06)
    for a, b in (((x0, z1), (x1, z1)), ((x1, z0), (x0, z0)), ((x0, z0), (x0, z1)), ((x1, z1), (x1, z0))):
        d, land, n = _seg(a, b)
        out = lambda q, land=land: (q[0] - land[0] * .36, WATER + .014, q[1] - land[1] * .36)  # noqa: E731
        quad(p, "cvp_foam", (a[0], WATER + .014, a[1]), (b[0], WATER + .014, b[1]), out(b), out(a),
             [(0, 0), (n / 4, 0), (n / 4, 1), (0, 1)], UP)


def bridge(p):
    y = QUAY
    # Fixed spans in the town's paving on stone piers; the channel between the piers stays open.
    _deck(p, 35.8, 690.3, y, 43.5, 694.0, y)
    _deck(p, 52.5, 690.3, y, 60.8, 694.0, y)
    for x0, x1 in ((35.8, 43.5), (52.5, 60.8)):
        _fascia(p, (x0, y, 694.0), (x1, y, 694.0))
        _fascia(p, (x1, y, 690.3), (x0, y, 690.3))
    pier(p, 41.9, 43.9, 689.6, 694.7, y - .05)
    pier(p, 51.8, 54.4, 689.5, 694.8, y - .05)
    pier(p, 35.9, 37.7, 689.8, 694.5, y - .05)

    # The timber footbridge between the stone abutments: dark planks on bearers, with rails both sides.
    # The town has one drawbridge, south of here, and this crossing doesn't pretend to be a second.
    _deck(p, 43.62, 690.45, y + .015, 52.38, 693.85, y + .015, mat="cvp_plank")
    for z in (690.45, 693.85):
        timber(p, (43.62, y - .18, z), (52.38, y - .18, z), .16)
        timber(p, (43.62, y - .55, z), (52.38, y - .55, z), .10)
        for i in range(7):
            x = 44.2 + i * 1.28
            timber(p, (x, y - .55, z), (x + .8, y - .12, z), .055)
    for x in (44.6, 46.6, 48.6, 50.6, 51.9):
        for z in (690.55, 693.85):
            timber(p, (x, WATER - .25, z), (x, y + .02, z), .14)
        timber(p, (x, y - .35, 690.6), (x, y - .35, 693.7), .07)

    pieces.post(p, 43.0 - OX, 694.15 - OZ, y - .05)
    pieces.post(p, 43.0 - OX, 690.15 - OZ, y - .05)

    parapet(p, [(43.5, 690.3), (35.8, 690.3)], y)
    parapet(p, [(38.8, 694.0), (43.5, 694.0)], y)
    parapet(p, [(57.8, 690.3), (54.0, 690.3)], y)
    parapet(p, [(54.0, 694.0), (57.8, 694.0)], y)
    parapet(p, [(60.8, 694.0), (60.8, 690.3)], y)
    rail(p, [(43.7, y + .02, 690.85), (52.3, y + .02, 690.85)], y)
    rail(p, [(43.7, y + .02, 693.92), (52.3, y + .02, 693.92)], y)
    for x in (44.5, 46.8, 49.1, 51.4):
        timber(p, (x, y - .12, 690.35), (x, y - .12, 693.95), .09)
    pieces.post(p, 54.6 - OX, 694.15 - OZ, y - .05)
    pieces.post(p, 54.6 - OX, 690.15 - OZ, y - .05)

    # The two ramps, solid stone with the paving running down them to the town.
    for x0, x1, z0, z1 in ((35.8, 38.8, 694.0, 704.0), (57.8, 60.8, 694.0, 702.0)):
        _deck(p, x0, z0, y, x1, z1, 0, along="z")
        for x, pts in ((x0, [(x0, z0), (x0, z1)]), (x1, [(x1, z1), (x1, z0)])):
            a, b = pts
            ya = 0 if a[1] == z1 else y
            yb = y if b[1] == z0 else 0
            d, land, n = _seg(a, b)
            a = (a[0] - land[0] * .14, a[1] - land[1] * .14)
            b = (b[0] - land[0] * .14, b[1] - land[1] * .14)
            quad(p, "cvn_stone", (a[0], ya - .05, a[1]), (a[0], WATER - .25, a[1]),
                 (b[0], WATER - .25, b[1]), (b[0], yb - .05, b[1]),
                 [(0, 0), (0, 1.1), (n / 4, 1.1), (n / 4, -.4)],
                 (-land[0], 0, -land[1]), div=(round(n), 2))
            quad(p, "cvn_wet", (a[0] - land[0] * .02, WATER + .3, a[1] - land[1] * .02),
                 (a[0] - land[0] * .02, WATER - .2, a[1] - land[1] * .02),
                 (b[0] - land[0] * .02, WATER - .2, b[1] - land[1] * .02),
                 (b[0] - land[0] * .02, WATER + .3, b[1] - land[1] * .02),
                 [(0, 0), (0, 1), (n, 1), (n, 0)], (-land[0], 0, -land[1]))
        sloped_parapet(p, (x0, y, z0), (x0, 0, z1))
        sloped_parapet(p, (x1, 0, z1), (x1, y, z0))


def quay(p):
    """The south quay and the Mistral's moorings. Cyrus stands at (51, 704), so nothing stands near him."""
    pave(p, 47, 701.8, 61.2, 704.0, 0)
    pave(p, 47, 701.8, 61.2, 702.6, .008, dark=True)
    # West wall down to the join, then east along z 704 over the canal, meeting canalave's wall at (50, 704).
    pieces.quay_wall(p, [(x - OX, z - OZ) for x, z in ((47, 701.8), (47, 704))], 0, WATER)
    pieces.quay_wall(p, [(x - OX, z - OZ) for x, z in ((47, 704), (50, 704))], 0, WATER)
    pieces.quay_wall(p, [(x - OX, z - OZ) for x, z in
                         ((52, 701.8), (47, 701.8))], 0, WATER)
    pieces.quay_wall(p, [(x - OX, z - OZ) for x, z in ((57.8, 701.8), (54, 701.8))], 0, WATER)
    pieces.quay_wall(p, [(x - OX, z - OZ) for x, z in ((61.2, 704), (61.2, 701.8))], 0, WATER)
    pave(p, 57.8, 701.8, 61.2, 702.0, 0)

    hull = [(39.25, .025), (40.8, 1.12), (42.5, 1.98), (44.0, 2.38), (46.0, 2.42), (52.0, 2.42),
            (54.0, 2.42), (55.3, 2.34), (56.32, 1.88), (56.7, 1.32)]
    ring = [(x, 697.7 + w) for x, w in hull] + [(x, 697.7 - w) for x, w in hull[::-1]]
    for i, a in enumerate(ring):                              # one clean contact: shade, then a foam line
        b = ring[(i + 1) % len(ring)]
        d, land, n = _seg(a, b)
        for o0, o1, mat, yy in ((0, .30, "cvp_shadow", .012), (.26, .58, "cvp_foam", .018)):
            q = lambda t, o, land=land: (t[0] - land[0] * o, WATER + yy, t[1] - land[1] * o)  # noqa: E731
            quad(p, mat, q(a, o0), q(b, o0), q(b, o1), q(a, o1),
                 [(0, .35), (n / 4, .35), (n / 4, 1), (0, 1)], UP)
    for x, cleat in ((48.2, (45.5, .62, 700.0)), (55.2, (55.6, .62, 699.9)), (57.2, (56.4, .55, 698.9))):
        pieces.bollard(p, x - OX, 702.05 - OZ, 0)
        pieces.rope(p, _pt((x, .48, 702.05)), _pt(cleat), sag=.16)
    for x in (45.5, 48.5, 51.0, 55.5):
        with p.at(x - OX, WATER + .05, 700.25 - OZ):
            p.tube("cvp_iron", [(.10, 0), (.15, .18), (.15, .52), (.10, .7)], n=8, rate=(.25, 1))
        pieces.rope(p, _pt((x, .62, 700.12)), _pt((x, WATER + .75, 700.25)), sag=0)
    rope_coil(p, 48.9, 702.35, 0)

    barrel(p, 56.55, 702.3, 0)
    crate(p, 57.4, 702.3, 0, .68)
    crate(p, 57.45, 702.28, 0, .55, yaw=7, up=.56)
    rope_coil(p, 56.9, 703.3, 0, .75)
    crate(p, 47.6, 703.4, 0, .68)
    barrel(p, 48.35, 703.45, 0)
    quad(p, "cvn_net", (47.15, .75, 701.95), (47.15, .02, 702.2), (48.15, .02, 702.2),
         (48.15, .75, 701.95), [(0, 0), (0, 1), (2, 1), (2, 0)], (0, .3, 1))
    lamp(p, 54.6, 702.25, 0)


# ---------------------------------------------------------------- the tower

def tower(p):
    cx, cz, r = 47.0, 672.4, 3.6
    base, top = SUMMIT, SUMMIT + 4.9
    with p.at(cx - OX, 0, cz - OZ):
        p.tube("cvn_tower", [(r + .22, base - .1), (r + .18, base + .5), (r, base + .72),
                             (r - .18, top - .5), (r - .05, top - .28)], n=18, rate=(.335, .5),
               cap="cvn_tower")
        for y in (base + 2.9, base + 5.7):                    # two string courses, not five cornices
            rr = r - .06 - (y - base) * .02
            p.tube("cvp_coping", [(rr + .13, y), (rr + .15, y + .16), (rr + .05, y + .24)],
                   n=18, rate=(.5, 1))
        p.tube("cvn_tower", [(r + .10, top - .28), (r + .12, top + .35)], n=18, rate=(.335, .5))
        p.tube("cvp_coping", [(r + .20, top + .35), (r + .20, top + .48)], n=18, rate=(.5, 1),
               cap="cvn_tower")
    with p.at(cx - OX, 0, cz - OZ):
        p.tube("cvn_slate", [(r + .45, top + .42), (r + .30, top + .62), (1.6, top + 1.75),
                             (.18, top + 2.25)], n=18, rate=(.335, 1))
        p.tube("cvp_iron", [(.07, top + 2.2), (.05, top + 2.75)], n=8, rate=(.25, 1))

    for a_deg, y, mat in ((-38, base + 1.7, "cvn_win"), (38, base + 1.7, "cvn_win"),
                          (-26, base + 4.1, "cvn_win"), (0, base + 4.3, "cvn_win"),
                          (27, base + 4.1, "cvn_win"), (0, base + 4.0, "cvn_win"), (-52, base + 4.0, "cvn_win"),
                          (54, base + 4.0, "cvn_win")):
        a = math.radians(a_deg)
        rr = r + .035 - (y - base) * .022
        x, z = cx + rr * math.sin(a), cz + rr * math.cos(a)
        dx, dz = .38 * math.cos(a), -.38 * math.sin(a)
        quad(p, mat, (x - dx, y + 1.25, z - dz), (x - dx, y, z - dz),
             (x + dx, y, z + dz), (x + dx, y + 1.25, z + dz),
             [(0, 0), (0, 1), (1, 1), (1, 0)], (math.sin(a), 0, math.cos(a)))

    # An arched portal with a real recess: stone piers, the arch face, a dark tunnel and an iron-bound door.
    front, back = cz + r + .95, cz + r + .34
    for sx in (-1, 1):
        box(p, "cvn_tower", cx + sx * 1.42, base, (front + back) / 2, .72, 2.5, front - back,
            top="cvp_coping")
        box(p, "cvp_coping", cx + sx * 1.42, base, front - .1, .92, .3, .5)
    quad(p, "cvn_arch", (cx - 1.78, base + 3.1, front), (cx - 1.78, base, front),
         (cx + 1.78, base, front), (cx + 1.78, base + 3.1, front), n=(0, 0, 1))
    for sx in (-1, 1):                                        # the tunnel's sides and its vault
        quad(p, "cvn_tower", (cx + sx * 1.06, base + 2.35, front), (cx + sx * 1.06, base, front),
             (cx + sx * 1.06, base, back), (cx + sx * 1.06, base + 2.35, back),
             [(0, 0), (0, .6), (.25, .6), (.25, 0)], (-sx, 0, 0))
    quad(p, "cvn_tower", (cx - 1.06, base + 2.35, front), (cx + 1.06, base + 2.35, front),
         (cx + 1.06, base + 2.35, back), (cx - 1.06, base + 2.35, back),
         [(0, 0), (.5, 0), (.5, .25), (0, .25)], (0, -1, 0))
    quad(p, "cvn_dark", (cx - 1.06, base + 2.35, back), (cx - 1.06, base, back),
         (cx + 1.06, base, back), (cx + 1.06, base + 2.35, back), n=(0, 0, 1))
    box(p, "cvp_coping", cx, base - .02, front + .22, 2.7, .1, .8)
    shadow(p, cx, front + .7, 3.4, 1.2, y=base + .02)
    lamp(p, 44.6, 676.3, SUMMIT)
    lamp(p, 49.4, 676.3, SUMMIT)
    lamp(p, 42.2, 676.4, SUMMIT)
    lamp(p, 51.8, 679.4, SUMMIT)


# ---------------------------------------------------------------- houses and furniture

# Platinum's Canalave house: 4.1 tiles wide, its front wall 1.05 south of the prop's origin, the blue door
# half a tile west of the middle. (centre x, front z, ground, sign)
HOUSES = [(52.0, 682.55, LANE, "cvn_sail"), (58.0, 682.55, LANE, "cvn_rose"),
          (61.85, 688.55, QUAY, "cvn_bloom")]


def houses(p, chunk):
    for cx, front, y, mat in HOUSES:
        cz = front - 1.05
        for model, dx, dz, dy in ((27, 0, 0, 1.0), (312, .1355, .7789, 1.0796)):
            chunk.props.append({
                "model": model,
                "pos": [round((cx + dx - OX - 16) * 65536), round((y + dy) * 65536),
                        round((cz + dz - OZ - 16) * 65536)],
                "rot": [0, 0, 0], "scale": [4096, 4096, 4096], "dummy": [0, 0]})
        sign(p, mat, cx - 1.45, y, front)
        # A stone doorstep and a swept apron, so each house sits in the street instead of on it.
        box(p, "cvp_coping", cx - .5, y, front + .18, 1.5, .09, .5)
    # The pilot's home: oars and a rolled green sail by the door, a rope coil where she drops her bag.
    y, front = LANE, 682.55
    # The chartmaker's: a chart on an easel, and rolled charts standing in a barrel.
    barrel(p, 55.35, front + .08, y)
    for dx, dz, lean in ((-.1, 0, -.12), (.08, .06, .1), (0, -.1, .02)):
        pieces.rope(p, _pt((55.35 + dx, y + .6, front + .08 + dz)),
                    _pt((55.35 + dx + lean, y + 1.55, front + .05 + dz)), sag=0)
        box(p, "cvp_rope", 55.35 + dx + lean / 2, y + .6, front + .06 + dz, .11, .95, .11,
            pitch=math.degrees(lean) * .4)
    # The flower shop, down on the quay where the florist works.
    buckets(p, 63.3, 688.85, QUAY)
    buckets(p, 59.6, 688.8, QUAY)
    crate(p, 63.55, 688.2, QUAY, .62, yaw=-8)
    for i in range(5):                                        # the shop's awning, cobalt and cream
        mat = "cvp_blue" if i % 2 else "cvp_white"
        x0 = 60.45 + i * .38
        quad(p, mat, (x0, QUAY + 2.2, 688.5), (x0, QUAY + 2.0, 689.0),
             (x0 + .38, QUAY + 2.0, 689.0), (x0 + .38, QUAY + 2.2, 688.5), n=(0, 1, .4))
        box(p, mat, x0 + .19, QUAY + 1.88, 689.0, .38, .12, .05)
    # Each house keeps Canalave's body and roof, and gets one thing of its own.
    box(p, "cvn_stone", 53.3, LANE + 3.1, 680.9, .55, 1.15, .55, top="cvp_coping")
    box(p, "cvp_coping", 53.3, LANE + 4.25, 680.9, .72, .14, .72)
    quad(p, "cvn_buoy", (50.18, LANE + 1.22, front + .08), (50.18, LANE + .48, front + .08),
         (50.92, LANE + .48, front + .08), (50.92, LANE + 1.22, front + .08), n=(0, 0, 1))
    box(p, "cvn_stone", 59.3, LANE, front + .08, 1.25, 1.55, .34, top="cvn_slate")
    quad(p, "cvn_cabin", (58.78, LANE + 1.35, front + .26), (58.78, LANE + .35, front + .26),
         (59.82, LANE + .35, front + .26), (59.82, LANE + 1.35, front + .26), n=(0, 0, 1))
    box(p, "cvn_slate", 59.3, LANE + 1.55, front + .08, 1.45, .14, .5)
    box(p, "cvp_plank", 63.2, QUAY, 689.6, 1.1, .66, .4, top="cvp_wood")
    bench(p, 41.2, 682.65, LANE, yaw=0)
    lamp(p, 38.65, 685.65, LANE)
    lamp(p, 55.6, 688.6, QUAY)
    pieces.bollard(p, 55.2 - OX, 689.8 - OZ, QUAY)


# ---------------------------------------------------------------- the build

def build():
    chunk = city_kit.Chunk(681, rev=PINNED)
    pinned_perms = [row[:] for row in chunk.permissions]
    pinned_bdhc = chunk.sections["bdhc"]
    gone = chunk.drop(lambda mat, mid, corners: not mat.startswith("my_") or mat == "my_sea")
    print(f"kept the Mistral, dropped {gone} faces of the old harbour")
    chunk.props = []
    # QA walked every tile: blocked water still launched Surf in mid-air, so its behaviour goes plain, and
    # three edge tiles the roofs hide close. Nothing else in the pinned collision moves.
    for j, row in enumerate(chunk.permissions):
        for i, v in enumerate(row):
            if v == 0x8010:
                row[i] = 0x8000
    for x, z in ((60, 685), (61, 685), (51, 679)):
        chunk.permissions[z - OZ][x - OX] = 0x8000
    pinned_perms = [[0x8000 if v == 0x8010 else v for v in row] for row in pinned_perms]
    for x, z in ((60, 685), (61, 685), (51, 679)):
        pinned_perms[z - OZ][x - OX] = 0x8000

    with city_kit.locked():
        blob, shared, films = city_kit.texture_set("015", pieces.textures(), "cvp_")
        anim = city_kit.moving_pictures(films, "cvp_")
        blob, defs, films = city_kit.texture_set("015", textures(), "cvn_", base=blob)
        anim = city_kit.moving_pictures(films, "cvn_", anim)
        defs = {**defs, **shared, **{k: v for k, v in defs.items() if k.startswith("cvn_")}}
        # Stock pictures whose palette the kit cannot guess from the name.
        for name, pal, size, cut in (("ngrass", "grass", [16, 16], False),
                                     ("tree01", "tree01", [64, 64], True)):
            defs[name] = {"name": name, "texture": name, "palette": pal, "size": size,
                          "repeat": [True, True],
                          "polygon_attr": {"lights": 1, "cull": "none" if cut else "back",
                                           "fog": True}}
        p = kit.Piece(defs)
        terraces(p)
        bridge(p)
        quay(p)
        tower(p)
        houses(p, chunk)
        chunk.add(p)
        assert chunk.permissions == pinned_perms, "collision moved"
        for kind, x, z, r in FOOTPRINTS:
            for cx in (x - r, x + r):
                for cz in (z - r, z + r):
                    assert chunk.permissions[int(cz) - OZ][int(cx) - OX] & 0x8000, (kind, x, z, "on a walkable tile")
                    assert any(a <= cx <= c and b <= cz <= d for a, b, c, d in GROUND), (kind, x, z, "over water")
        out = {ROOT / city_kit.SETS.format("015"): blob,
               kit.ANIMATIONS: anim,
               ROOT / city_kit.DATA.format(681): chunk.pack(bdhc=pinned_bdhc)}
        city_kit.write_or_check(out, "--check" in sys.argv)


if __name__ == "__main__":
    build()
