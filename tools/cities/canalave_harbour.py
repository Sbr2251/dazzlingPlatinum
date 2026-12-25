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
bridge keeps its deck and its reach and gains a timber lifting span on chains, in the language of the old
drawbridge, so the basin reads as open to the sea. Coordinates in this file are world tiles unless a helper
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
    for gy in range(-1, 4):
        for gx in range(-1, 4):
            seeds.append((gx * 24 + int(rng.integers(2, 22)), gy * 24 + int(rng.integers(2, 22)),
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


def textures():
    tex = kit.tex
    stone = "55606a 667482 7e8e9c 8fa0ae b0bcc6 4e5e5c"
    sign = "2e3642 16365e f0e6cc 1d4e8b 4a3018 2e7a5e c8a03a d86a8a f0f0e0"
    return {
        "cvn_stone": tex(_ashlar(), stone),
        "cvn_tower": tex(_ashlar(courses=4, h=64, weather=1),
                         "4c5864 5d6b78 7d8b9a 8d9cab aebcc8 46545e"),
        "cvn_cliff": tex(_cliff(), "5a534b 71695f 867d71 9a9082 aea496 c0b7aa"),
        "cvn_arch": tex(_arch(), "000000 39424e 7d8b9a 8d9cab b4c2ce", "cut"),
        "cvn_tdoor": tex(_tower_door(), "1c222c 3d3430 5a4a3e 2e3642 7b8b9c"),
        "cvn_win": tex(_slit(), "000000 8d9cab 39424e 1d2c3e 2e4a66 7ba4c5", "cut"),
        "cvn_rift": tex(_slit(True), "000000 8d9cab 39424e 241a3e 6a3ec5 c5a4f6", "cut", lit=False),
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


def lamp(p, x, z, y=0):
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
            count = max(1, round(n / 1.5))
            for i in range(count + 1):
                t = i / count
                q = tuple(a[k] + (b[k] - a[k]) * t for k in range(3))
                timber(p, (q[0], q[1], q[2]), (q[0], q[1] + .82, q[2]), .055)
        for h, r in ((.82, .065), (.46, .045)):
            timber(p, (a[0], a[1] + h, a[2]), (b[0], b[1] + h, b[2]), r)


# ---------------------------------------------------------------- harbour things

def crate(p, x, z, y, s=.72, yaw=0, up=0):
    shadow(p, x, z, s + .25, y=y + .012)
    box(p, "cvn_crate", x, y + up, z, s, s * .82, s, yaw=yaw)


def barrel(p, x, z, y):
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
    """A sign hung from an iron bracket beside a door, turned so the street can read it."""
    pieces.iron(p, _pt((x, y + 2.5, z - .02)), _pt((x, y + 2.5, z + .6)), .035)
    pieces.iron(p, _pt((x, y + 2.12, z - .02)), _pt((x, y + 2.5, z + .46)), .025)
    for dx in (-.28, .28):
        pieces.iron(p, _pt((x + dx, y + 2.5, z + .55)), _pt((x + dx, y + 2.36, z + .55)), .015)
    box(p, "cvp_wood", x, y + 1.5, z + .55, .88, .88, .07, front=mat)
    quad(p, mat, (x + .44, y + 2.38, z + .51), (x + .44, y + 1.5, z + .51),
         (x - .44, y + 1.5, z + .51), (x - .44, y + 2.38, z + .51), n=(0, 0, -1))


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
    for sx in (x - .18, x + 3.18):
        # A sloped cheek with a coping cap, instead of the old lamp posts at every corner.
        quad(p, "cvn_stone", (sx, high + .30, z - .1), (sx, low - .1, z - .1),
             (sx, low - .1, z + 3.1), (sx, low + .30, z + 3.1),
             [(0, 0), (0, .8), (.8, .8), (.8, .35)], (1 if sx > x else -1, 0, 0))
        timber_y = [(high + .34, z - .1), (low + .34, z + 3.1)]
        quad(p, "cvp_coping", (sx - .20, timber_y[0][0], timber_y[0][1]),
             (sx - .20, timber_y[1][0], timber_y[1][1]), (sx + .20, timber_y[1][0], timber_y[1][1]),
             (sx + .20, timber_y[0][0], timber_y[0][1]),
             [(0, 0), (1.6, 0), (1.6, 1), (0, 1)], UP)
    rail(p, [(x + .12, high, z), (x + .12, low, z + 3)], high)


def terraces(p):
    pieces.water(p, 16 - OX, 666 - OZ, 79.5 - OX, 704 - OZ, WATER, world=(OX, OZ))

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
    pave(p, 38, 682.3, 62.4, 686, LANE + .012)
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
    parapet(p, [(54, 690.3), (57.8, 690.3)], QUAY)
    parapet(p, [(60.8, 690.3), (64, 690.3)], QUAY)
    wall(p, [(64, 690.3), (64, 686)], QUAY, WATER - .25, foam=True)
    wall(p, [(64, 686), (64, 684)], LANE, WATER - .25, foam=True)

    for x, z, y, h, yaw in [(42, 687.4, LANE, LANE - WATER, 0), (47, 687.4, LANE, LANE - WATER, 0),
                            (50.5, 686.08, LANE, LANE - WATER, 0), (54.08, 688, QUAY, QUAY - WATER, 90),
                            (61, 686.08, LANE, LANE - QUAY, 0), (41, 680.08, SUMMIT, SUMMIT - LANE, 0),
                            (52, 680.08, SUMMIT, SUMMIT - LANE, 0), (60, 680.08, SUMMIT, SUMMIT - LANE, 0)]:
        box(p, "cvn_stone", x, y - h, z, .8, h + .02, .34, yaw=yaw, top="cvp_coping")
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
    trees += [(x, 678.5 - (i % 2), LANE) for i, x in enumerate((20, 23, 26, 29, 32, 35))]
    trees += [(x, 678 - (i % 2), LANE) for i, x in enumerate((67, 70, 73, 76))]
    trees += [(x, 671, 7.4) for x in (24, 30, 36, 58, 65, 72)]
    trees += [(x, 668.8, 10.2) for x in (21, 27, 33, 40, 55, 62, 69, 76)]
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
        uv = [(0, 0), (0, 1.85), (n / 1.5, 1.85), (n / 1.5, 0)] if along == "x" else \
             [(0, 0), (n / 1.5, 0), (n / 1.5, 1.5), (0, 1.5)]
    quad(p, mat, a, b, c, d, uv, UP, div=(max(1, round(abs(x1 - x0))), max(1, round(abs(z1 - z0)))))


def _fascia(p, a, b, drop=.78):
    d, land, n = _seg((a[0], a[2]), (b[0], b[2]))
    quad(p, "cvn_stone", a, (a[0], a[1] - drop, a[2]), (b[0], b[1] - drop, b[2]), b,
         [(0, 0), (0, drop / 2), (n / 4, drop / 2), (n / 4, 0)],
         (-land[0], 0, -land[1]), div=(max(1, round(n)), 1))
    timber(p, (a[0], a[1] - .06, a[2]), (b[0], b[1] - .06, b[2]), .09)


def pier(p, x0, x1, z0, z1, top=QUAY):
    box(p, "cvn_stone", (x0 + x1) / 2, WATER - .25, (z0 + z1) / 2, x1 - x0, top - WATER + .1,
        z1 - z0, top="cvp_coping")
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
    pier(p, 42.3, 43.7, 689.9, 694.4, y - .12)
    pier(p, 52.0, 54.0, 689.7, 694.6, y - .12)
    pier(p, 36.2, 37.4, 690.0, 694.3, y - .12)

    # The lifting span itself: dark planks on timber bearers, iron bands, and a real gap at each end.
    _deck(p, 43.62, 690.45, y + .015, 52.38, 693.85, y + .015, mat="cvp_plank")
    for z in (690.45, 693.85):
        timber(p, (43.62, y - .18, z), (52.38, y - .18, z), .16)
        timber(p, (43.62, y - .55, z), (52.38, y - .55, z), .10)
        for i in range(7):
            x = 44.2 + i * 1.28
            timber(p, (x, y - .55, z), (x + .8, y - .12, z), .055)
    for x in (44.1, 46.6, 49.1, 51.6):
        box(p, "cvp_iron", x, y + .02, 692.15, .14, .045, 3.44)

    # The A-frame over the pivot, in the old drawbridge's timber, with chains to the span's far end and
    # stone counterweights hanging behind it. This is what says the yacht can leave.
    top = y + 4.2
    for z in (689.95, 694.35):
        timber(p, (51.2, y - .1, z), (53.0, top, z), .17)
        timber(p, (54.8, y - .1, z), (53.0, top, z), .17)
        for h in (1.5, 2.9):
            timber(p, (51.2 + 1.8 * h / 4.8, y + h, z), (54.8 - 1.8 * h / 4.8, y + h, z), .08)
        timber(p, (51.8, y + 1.6, z), (53.0, y + 2.9, z), .06)
        timber(p, (54.2, y + 1.6, z), (53.0, y + 2.9, z), .06)
        end = 690.6 if z < 692 else 693.7
        pieces.iron(p, _pt((53.0, top - .15, z)), _pt((43.85, y + .85, end)), .045)
        pieces.chain(p, _pt((53.0, top - .15, z)), _pt((43.85, y + .85, end)))
        pieces.iron(p, _pt((53.0, top - .55, z)), _pt((46.5, y + .35, end)), .035)
        timber(p, (43.85, y, end), (43.85, y + .9, end), .08)
    timber(p, (53.0, top, 689.9), (53.0, top, 694.4), .15)
    timber(p, (53.0, top - 1.6, 689.95), (53.0, top - .1, 692.15), .07)
    timber(p, (53.0, top - 1.6, 694.35), (53.0, top - .1, 692.15), .07)
    pieces.post(p, 43.0 - OX, 694.15 - OZ, y - .05)
    pieces.post(p, 43.0 - OX, 690.15 - OZ, y - .05)

    parapet(p, [(43.5, 690.3), (35.8, 690.3)], y)
    parapet(p, [(38.8, 694.0), (43.5, 694.0)], y)
    parapet(p, [(57.8, 690.3), (54.0, 690.3)], y)
    parapet(p, [(54.0, 694.0), (57.8, 694.0)], y)
    parapet(p, [(60.8, 694.0), (60.8, 690.3)], y)
    rail(p, [(43.7, y + .02, 690.6), (52.3, y + .02, 690.6)], y)
    rail(p, [(43.7, y + .02, 693.7), (52.3, y + .02, 693.7)], y)
    lamp(p, 36.4, 693.4, y)

    # The two ramps, solid stone with the paving running down them to the town.
    for x0, x1, z0, z1 in ((35.8, 38.8, 694.0, 704.0), (57.8, 60.8, 694.0, 702.0)):
        _deck(p, x0, z0, y, x1, z1, 0, along="z")
        for x, pts in ((x0, [(x0, z0), (x0, z1)]), (x1, [(x1, z1), (x1, z0)])):
            a, b = pts
            ya = 0 if a[1] == z1 else y
            yb = y if b[1] == z0 else 0
            d, land, n = _seg(a, b)
            quad(p, "cvn_stone", (a[0], ya, a[1]), (a[0], WATER - .25, a[1]),
                 (b[0], WATER - .25, b[1]), (b[0], yb, b[1]),
                 [(0, 0), (0, 1.1), (n / 4, 1.1), (n / 4, -.4)],
                 (-land[0], 0, -land[1]), div=(round(n), 2))
            out = lambda q, land=land: (q[0] - land[0] * .34, WATER + .014, q[1] - land[1] * .34)  # noqa: E731
            quad(p, "cvp_foam", (a[0], WATER + .014, a[1]), (b[0], WATER + .014, b[1]), out(b), out(a),
                 [(0, 0), (n / 4, 0), (n / 4, 1), (0, 1)], UP)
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
    rope_coil(p, 48.9, 702.35, 0)

    flat(p, "cvn_compass", 55.75, 702.35, 57.25, 703.85, .018,
         uv=[(0, 0), (0, 1), (1, 1), (1, 0)])
    bench(p, 49.2, 702.45, 0)
    lamp(p, 47.55, 702.3, 0)
    lamp(p, 60.7, 702.4, 0)
    cart(p, 59.2, 703.3, 0, yaw=0)
    crate(p, 57.6, 702.25, 0, .7, yaw=8)
    crate(p, 57.55, 702.22, 0, .58, yaw=-6, up=.58)
    barrel(p, 58.35, 702.3, 0)


# ---------------------------------------------------------------- the tower

def tower(p):
    cx, cz, r = 47.0, 672.4, 3.6
    base, top = SUMMIT, SUMMIT + 8.4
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
    # Merlons, with two gone and one fallen at the foot. Something up there is old and not right.
    for i in range(18):
        if i in (2, 3, 11):
            continue
        a = 2 * math.pi * i / 18
        x, z = cx + (r + .02) * math.sin(a), cz + (r + .02) * math.cos(a)
        box(p, "cvn_tower", x, top + .48, z, .72, .62, .34, yaw=math.degrees(a), top="cvp_coping")

    for a_deg, y, mat in ((-38, base + 1.7, "cvn_win"), (38, base + 1.7, "cvn_win"),
                          (-26, base + 4.1, "cvn_win"), (0, base + 4.3, "cvn_rift"),
                          (27, base + 4.1, "cvn_win"), (0, base + 6.7, "cvn_win"), (-52, base + 6.7, "cvn_win"),
                          (54, base + 6.7, "cvn_win")):
        a = math.radians(a_deg)
        rr = r + .035 - (y - base) * .022
        x, z = cx + rr * math.sin(a), cz + rr * math.cos(a)
        dx, dz = .38 * math.cos(a), -.38 * math.sin(a)
        quad(p, mat, (x - dx, y + 1.25, z - dz), (x - dx, y, z - dz),
             (x + dx, y, z + dz), (x + dx, y + 1.25, z + dz),
             [(0, 0), (0, 1), (1, 1), (1, 0)], (math.sin(a), 0, math.cos(a)))

    # An arched portal with a real recess: stone piers, the arch face, a dark tunnel and an iron-bound door.
    front, back = cz + r + .95, cz + r + .12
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
    for sx in (-1, 1):                                        # the iron-bound leaves, standing open
        hinge = cx + sx * 1.04
        free = (cx + sx * .78, back + .78)
        quad(p, "cvn_tdoor", (hinge, base + 2.2, back + .04), (hinge, base, back + .04),
             (free[0], base, free[1]), (free[0], base + 2.2, free[1]),
             [(.5 if sx > 0 else 0, 0), (.5 if sx > 0 else 0, 1),
              (1 if sx > 0 else .5, 1), (1 if sx > 0 else .5, 0)], (sx * .3, 0, 1))
    box(p, "cvp_coping", cx, base - .02, front + .22, 2.7, .1, .8)
    shadow(p, cx, front + .7, 3.4, 1.2, y=base + .02)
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
        sign(p, mat, cx - 1.68, y, front + .02)
        # A stone doorstep and a swept apron, so each house sits in the street instead of on it.
        box(p, "cvp_coping", cx - .5, y, front + .18, 1.5, .09, .5)
    # The pilot's home: oars and a rolled green sail by the door, a rope coil where she drops her bag.
    y, front = LANE, 682.55
    for dx in (0, .16):
        timber(p, (53.15 + dx, y, front + .42), (53.35 + dx, y + 1.7, front + .06), .035)
        box(p, "cvp_plank", 53.13 + dx, y, front + .46, .13, .5, .05)
    rope_coil(p, 53.7, front + .3, y, .7)
    # The chartmaker's: a chart on an easel, and rolled charts standing in a barrel.
    box(p, "cvp_wood", 59.35, y + .42, front + .22, 1.0, 1.0, .07, front="cvn_chart")
    for dx in (-.42, .42):
        timber(p, (59.35 + dx, y, front + .38), (59.35 + dx, y + 1.45, front + .14), .04)
    timber(p, (59.35, y, front + .02), (59.35, y + 1.3, front + .16), .04)
    barrel(p, 56.15, front + .25, y)
    for dx, dz, lean in ((-.1, 0, -.12), (.08, .06, .1), (0, -.1, .02)):
        pieces.rope(p, _pt((56.15 + dx, y + .6, front + .25 + dz)),
                    _pt((56.15 + dx + lean, y + 1.55, front + .2 + dz)), sag=0)
        box(p, "cvp_white", 56.15 + dx + lean / 2, y + .6, front + .22 + dz, .11, .95, .11,
            pitch=math.degrees(lean) * .4)
    # The flower shop, down on the quay where the florist works.
    buckets(p, 63.1, 688.85, QUAY)
    buckets(p, 60.05, 688.8, QUAY)
    crate(p, 63.55, 688.2, QUAY, .62, yaw=-8)
    bench(p, 41.2, 682.65, LANE, yaw=0)
    lamp(p, 38.65, 685.65, LANE)
    lamp(p, 54.0, 685.72, LANE)
    lamp(p, 54.7, 689.6, QUAY)
    pieces.bollard(p, 55.2 - OX, 689.8 - OZ, QUAY)
    crate(p, 55.8, 687.2, QUAY, .68, yaw=5)
    barrel(p, 56.5, 687.3, QUAY)


# ---------------------------------------------------------------- the build

def build():
    chunk = city_kit.Chunk(681, rev=PINNED)
    pinned_perms = [row[:] for row in chunk.permissions]
    pinned_bdhc = chunk.sections["bdhc"]
    gone = chunk.drop(lambda mat, mid, corners: not mat.startswith("my_") or mat == "my_sea")
    print(f"kept the Mistral, dropped {gone} faces of the old harbour")
    chunk.props = []

    with city_kit.locked():
        blob, shared, films = city_kit.texture_set("015", pieces.textures(), "cvp_")
        anim = city_kit.moving_pictures(films, "cvp_")
        blob, defs, films = city_kit.texture_set("015", textures(), "cvn_", base=blob)
        anim = city_kit.moving_pictures(films, "cvn_", anim)
        defs = {**defs, **shared}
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
        out = {ROOT / city_kit.SETS.format("015"): blob,
               kit.ANIMATIONS: anim,
               ROOT / city_kit.DATA.format(681): chunk.pack(bdhc=pinned_bdhc)}
        city_kit.write_or_check(out, "--check" in sys.argv)


if __name__ == "__main__":
    build()
