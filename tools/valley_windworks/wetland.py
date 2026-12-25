"""The ground, water and plants outside Valley Windworks, after Icirrus City's colours in Black 2.

Everything is drawn here from scratch. The reference was only sampled for colour: lawns near #a8e878 with a
deeper #92d878 second tone, ochre cliff stones near #987838, pale sand near #eed898, blue water near #48b8d8
under white-cyan cloud reflections near #b8dcdc, and trees a full step darker at #188858 to #58d868. Flat ground
is authored a little darker than those samples, because the field light brightens anything that faces up.

textures() returns the whole set. Ground and water tile at the rates in RATES, in repeats per tile as (u, v);
a builder that lays uv = (x * u, z * v) for floors, or (distance * u, -height * v) for cliff sides, gets the
intended scale. Strips are different: their v runs once across the strip, with the ends named in STRIPS.

Night belongs to the engine now. Platinum's area templates do the blue tint, and the port's remaster
pass knows these textures by name, so it adds the glints, shore foam and warm pools under lamps and takes
the pool dark with the land. That's why the daytime blues here stay clear and vivid instead of hedging
toward grey, and why ww_wlamp carries lamp glass alone and unlit: the pass needs a dedicated texture to
find. There's no baked glow anywhere, because a glow card would show at noon.

Each plant function draws one thing on a kit.Piece at the origin, with y 0 the ground it stands on (the water
surface for lilies and lotus). Move it with p.at(x, y, z, yaw=...). Seeds choose the turn, lean and texture
offset, so a row of trees doesn't look stamped out; s scales the whole plant.
"""
from __future__ import annotations

import math
import random

import numpy as np

import kit

# Repeats per tile, (u, v). The lawn spreads 128 texels over eight tiles, so its repeat stays hard to find,
# while the still water spreads its clouds over eight tiles too: big reflections are the whole point of it.
RATES = {
    "ww_wlawn": (.125, .125), "ww_wmeadow": (.25, .25), "ww_wtrail": (.5, .5), "ww_wmud": (.25, .25),
    "ww_wcobble": (.5, .5), "ww_wrocktop": (.25, 1.0), "ww_wrock": (.25, .5), "ww_wrockfoot": (.25, 1.0),
    "ww_wsteps": (.5, 1.333), "ww_ostill": (.125, .125), "ww_oriver": (.25, .25),
}
STRIPS = {
    "ww_wtrailedg": "u repeats every 4 tiles; v 0 is solid trail, v 1 is open lawn, crumbs and tufts between",
    "ww_wlip": "u repeats every 4 tiles; v 0 is lawn on top, v 1 is the ragged hanging tips",
    "ww_ofoam": "u repeats every 4 tiles; v 0 is the foam line at the bank, v 1 fades into open water",
    "ww_ofalls": "u runs once across the sheet, ragged cut edges included; v 0 is the brink, v 1 the foot",
    "ww_ofallfoam": "u repeats every 2 tiles; v 0 is against the falls, v 1 is open water",
    "ww_oriverin": "u 0 is Route 205's river, u 1 is ours; v repeats every 2 tiles along the flow",
}
# Route 205's river, sampled next door: its blue is deeper and plainer than ours, with diagonal ripple lines.
# ww_oriverin carries a short blend between the two, and these are the colours it blends from.
river_in = {"deep": "#2868a8", "blue": "#3f84c4", "ripple": "#6fa8d8", "ours": "#48aed6", "cloud": "#c4e6e2"}


# ---------------------------------------------------------------- drawing helpers

def _noise(rng, h, w, cy, cx):
    """Smooth value noise that wraps around both edges, from a cy by cx grid of random values."""
    g = rng.uniform(-1, 1, (cy, cx))
    yy, xx = np.mgrid[:h, :w]
    fy, fx = yy / h * cy, xx / w * cx
    iy, ix = np.floor(fy).astype(int) % cy, np.floor(fx).astype(int) % cx
    ty, tx = fy - np.floor(fy), fx - np.floor(fx)
    ty, tx = ty * ty * (3 - 2 * ty), tx * tx * (3 - 2 * tx)
    a = g[iy, ix] * (1 - tx) + g[iy, (ix + 1) % cx] * tx
    b = g[(iy + 1) % cy, ix] * (1 - tx) + g[(iy + 1) % cy, (ix + 1) % cx] * tx
    return a * (1 - ty) + b * ty


def _fbm(rng, h, w, *layers):
    """layers: (cells down, cells across, weight)."""
    return sum(a * _noise(rng, h, w, cy, cx) for cy, cx, a in layers)


def _sample(a, X, Y):
    """Bilinear sample of a wrapping field at float coordinates, for warping one picture into another."""
    h, w = a.shape
    x0, y0 = np.floor(X).astype(int), np.floor(Y).astype(int)
    tx, ty = X - x0, Y - y0
    x0, y0 = x0 % w, y0 % h
    x1, y1 = (x0 + 1) % w, (y0 + 1) % h
    return ((a[y0, x0] * (1 - tx) + a[y0, x1] * tx) * (1 - ty)
            + (a[y1, x0] * (1 - tx) + a[y1, x1] * tx) * ty)


def _line(img, x0, y0, x1, y1, c, width=1, wrap=True, delta=False):
    """A tapered brush stroke between two points. wrap keeps tiling pictures seamless at the edges."""
    h, w = img.shape
    n = max(2, int(math.hypot(x1 - x0, y1 - y0) * 2))
    for i in range(n + 1):
        t = i / n
        r = width * (1 - abs(2 * t - 1) ** 2 * .75)
        cx, cy = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                if dx * dx + dy * dy <= r * r:
                    x, y = int(round(cx)) + dx, int(round(cy)) + dy
                    if wrap:
                        y, x = y % h, x % w
                    if 0 <= x < w and 0 <= y < h:
                        img[y, x] = np.clip(img[y, x] + c, 0, 15) if delta else c


def _strokes(img, rng, n, colours, length, angle, spread=.55, width=1.0, wrap=True, delta=False):
    """Many short strokes leaning the same way, the way the reference paints grass and leaves."""
    h, w = img.shape
    for _ in range(n):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        a = angle + rng.uniform(-spread, spread)
        ln = length * rng.uniform(.6, 1.45)
        _line(img, x, y, x + math.cos(a) * ln, y + math.sin(a) * ln,
              colours[rng.randint(len(colours))], width * rng.uniform(.7, 1.2), wrap, delta)


def _idx(v, lo, hi):
    return np.clip(np.round(v), lo, hi).astype(int)


def _stones(h, w, rows, seed, per=13, gap=1.4, squash=1.0, warp=1.3):
    """Rounded stones in level courses, as a light field: lit crowns, shaded undersides, dark joints.

    rows is a list of (top, bottom). Courses wrap sideways, and when the rows cover the full height with the
    same rhythm top and bottom, the picture tiles downward too."""
    rng = np.random.RandomState(seed)
    val = np.full((h, w), -1.75)
    yy, xx = np.mgrid[:h, :w].astype(float)
    wx = _fbm(rng, h, w, (4, 8, warp), (8, 16, warp * .4))
    wy = _fbm(rng, h, w, (4, 8, warp * .7), (8, 16, warp * .3))
    for ri, (y0, y1) in enumerate(rows):
        widths = rng.uniform(.72, 1.35, max(2, round(w / per)))
        widths *= w / widths.sum()
        off = rng.uniform(0, w) if ri % 2 else rng.uniform(0, per)
        x = -off
        for sw in widths:
            cy, tone = (y0 + y1) / 2 + rng.uniform(-2.2, 2.2), rng.uniform(-.75, .75)
            for shift in (-w, 0, w):
                cx = x + sw / 2 + shift
                dx = (xx + wx - cx) / max(1.0, sw / 2 - gap / 2)
                dy = (yy + wy - cy) / max(1.0, (y1 - y0) / 2 - gap / 2) * squash
                d = (np.abs(dx) ** 3.2 + np.abs(dy) ** 3.2) ** (1 / 3.2)
                face = tone * .7 - dy * .95 - dx * .25 + np.clip(1 - d, 0, 1) * .8
                face = np.where(dy > .55, face - (dy - .55) * 1.5, face)       # the shadow each stone throws on itself
                val = np.where(d < 1, np.maximum(val, face), val)
            x += sw
    return val


# ---------------------------------------------------------------- ground

LAWN = "4a8f42 5a9f4a 6aaf54 79bd5e 88c968 97d374 a8dd84 bce79c d2f0b8 639f52 80c064 ffffff ffffff ffffff ffffff ffffff"
MEADOW = "417f3e 508f46 5f9f4e 6cad57 7aba61 8ac76e 9bd47e afdf94 c4eaae 57934a 72b25a ffffff ffffff ffffff ffffff ffffff"
ROCK = "5c4720 735a28 8a6d31 a07f3d b6914c cba45e dcba73 eccd8d f6e0a6 6d7a36 87944a a4ae62 4c3a1e ffffff ffffff ffffff"
SAND = "9a7a48 b2925c c6a86e d8bc82 e6cc96 f0d9a8 f7e6bc fdf1d2 8a6c40 6f9a52 84b868 ffffff ffffff ffffff ffffff ffffff"


def _lawn(size, seed):
    """Bright yellow-green grass: soft dappled tone first, then long leaning blade strokes over it.

    The contrast stays low and nothing in it is a landmark, which is what hides the repeat."""
    rng = np.random.RandomState(seed)
    dapple = _fbm(rng, size, size, (3, 3, .85), (6, 6, .7), (12, 12, .5), (24, 24, .3))
    yy, xx = np.mgrid[:size, :size]
    wave = np.sin(2 * math.pi * (yy / size * 8 + .35 * np.sin(2 * math.pi * xx / size * 4))) * .16
    img = _idx(4.6 + dapple + wave, 2, 7)
    r = np.random.RandomState(seed + 1)
    n = size * size // 30
    _strokes(img, r, n // 2, [-1], size / 20, -1.15, .45, .7, delta=True)   # shade strokes lean up and right
    _strokes(img, r, n // 2, [1], size / 19, -1.15, .45, .7, delta=True)
    _strokes(img, r, n // 12, [1], size / 30, -1.2, .4, .65, delta=True)    # a few sunlit tips
    _strokes(img, r, n // 9, [-1], size / 30, -1.05, .5, .7, delta=True)
    return img


def _trail():
    rng = np.random.RandomState(31)
    img = _idx(4.7 + _fbm(rng, 64, 64, (3, 3, .8), (6, 6, .7), (12, 12, .55), (24, 24, .35)), 2, 7)
    r = np.random.RandomState(32)
    for _ in range(210):                                                    # crumbs and small pebbles
        x, y = r.randint(64), r.randint(64)
        c = [1, 2, 2, 8, 7][r.randint(5)]
        img[y, x] = c
        if r.rand() < .55:
            img[y, (x + 1) % 64] = min(7, c + 2)
        if r.rand() < .3:
            img[(y + 1) % 64, x] = max(0, c - 1)
    _strokes(img, r, 60, [6, 7], 4.5, .3, 1.2, .7)                         # worn sweeps in the sand
    _strokes(img, r, 40, [3], 4, .3, 1.2, .7)
    return img


def _edge_profile(rng, w, base, *waves):
    x = np.arange(w)
    return base + sum(a * np.sin(2 * math.pi * (x * f / w + p)) for a, f, p in waves)


def _trail_edge():
    """Where sand gives up and lawn takes over: a crumbly wavy boundary, stray crumbs, grass coming through."""
    rng = np.random.RandomState(41)
    h, w = 16, 64
    img = np.zeros((h, w), int)
    sand = _idx(4.7 + _fbm(rng, h, w, (2, 4, .8), (4, 8, .6), (8, 16, .4)), 2, 7) + 1
    edge = _edge_profile(rng, w, 8.5, (1.8, 3, .13), (1.5, 7, .41), (1.0, 13, .77), (.7, 23, .2))
    for x in range(w):
        e = int(np.clip(edge[x], 3, 13))
        img[:e, x] = sand[:e, x]
        img[e - 1, x] = 2                                                   # the damp, packed rim
        if e > 2:
            img[e - 2, x] = min(img[e - 2, x], 4)
    r = np.random.RandomState(42)
    for _ in range(90):                                                     # crumbs out on the grass
        x = r.randint(w)
        y = int(np.clip(edge[x] + r.uniform(0, 5), 0, h - 1))
        img[y, x] = [2, 3, 4, 5][r.randint(4)]
        if r.rand() < .4:
            img[y, (x + 1) % w] = 3
    for _ in range(38):                                                     # blades pushing through the sand
        x = r.randint(w)
        y = float(np.clip(edge[x] + r.uniform(-3, 1), 2, h - 2))
        _line(img, x, y + 2, x + r.uniform(1, 3), y - r.uniform(1, 3), 10 if r.rand() < .6 else 11, .7)
    return img, "000000 " + " ".join(SAND.split()[:11]) + " ffffff ffffff ffffff ffffff"


def _lip():
    """Turf rolling over a cliff edge and hanging there, bright on top and dark under the tips."""
    rng = np.random.RandomState(51)
    h, w = 32, 64
    img = np.zeros((h, w), int)
    grass = _idx(5.4 + _fbm(rng, h, w, (2, 4, .7), (4, 8, .6), (8, 16, .4)), 3, 8) + 1
    edge = _edge_profile(rng, w, 21, (2.6, 3, .31), (2.2, 7, .08), (1.6, 13, .62), (1.4, 21, .45), (1.0, 31, .1))
    for x in range(w):
        e = int(np.clip(edge[x], 12, 29))
        img[:e, x] = grass[:e, x]
        img[max(0, e - 7):e - 2, x] = np.clip(img[max(0, e - 7):e - 2, x] + 1, 3, 9)   # the rounded, sunlit brow
        img[e - 2:e, x] = 3
        img[e - 1, x] = 2                                                   # shadow under the hanging turf
    r = np.random.RandomState(52)
    for _ in range(240):                                                    # blades, longer as they reach the edge
        x = r.uniform(0, w)
        e = edge[int(x) % w]
        y = r.uniform(0, max(2, e - 2))
        c = [4, 7, 8, 9][r.randint(4)] if y > e * .45 else [5, 7, 8][r.randint(3)]
        _line(img, x, y, x + r.uniform(1, 3.5), y - r.uniform(1, 4), c, .7)
    for x in range(w):                                                      # restore the ragged hem the strokes crossed
        e = int(np.clip(edge[x], 12, 29))
        img[e:, x] = 0
        img[e - 1, x] = 2
    for _ in range(60):                                                     # single hanging roots and tips
        x = r.randint(w)
        e = int(np.clip(edge[x], 12, 29))
        _line(img, x, e - 2, x + r.uniform(-1, 1), e + r.uniform(1, 3.5), 2 if r.rand() < .5 else 4, .6, wrap=True)
    img[30:] = np.where(img[30:] > 0, img[30:], 0)
    return img, "000000 " + " ".join(LAWN.split()[:10]) + " ffffff ffffff ffffff ffffff ffffff"


def _rock_course(kind):
    if kind == "top":
        h, rows, seed, per = 32, [(-2, 17), (15, 34)], 61, 13
    elif kind == "foot":
        h, rows, seed, per = 32, [(-2, 16), (14, 35)], 67, 16
    else:
        h, rows, seed, per = 64, [(i * 16 - 1, (i + 1) * 16 + 1) for i in range(4)], 63, 13
    rng = np.random.RandomState(seed + 5)
    val = _stones(h, 64, rows, seed, per=per, gap=1.3)
    val = val + _fbm(rng, h, 64, (8, 16, .4), (16, 32, .28)) + _fbm(rng, h, 64, (3, 24, .3))   # grain and rain streaks
    yy = np.mgrid[:h, :64][0]
    if kind == "top":
        val = val + np.clip(1 - yy / 9, 0, 1) * 1.5 - .2                   # sun catches the top course
    elif kind == "foot":
        val = val - yy / h * 1.7 - .3                                       # the foot sits in its own shade
    img = _idx(5.45 + val, 0, 8)
    img = np.where(val < -1.55, 3, img)
    if kind != "top":                                                       # moss in the joints, low down
        m = (_fbm(rng, h, 64, (4, 8, 1), (8, 16, .5)) > .98) & (val < -1.2) & (yy > h * .35)
        img = np.where(m, 9, img)
    if kind == "foot":
        soil = _edge_profile(rng, 64, 28.5, (1.2, 5, .2), (.9, 11, .6), (.6, 19, .1))
        for x in range(64):
            e = int(np.clip(soil[x], 25, 31))
            img[e:, x] = 12 if x % 3 else 0                                 # packed earth against the stones
            img[e - 1, x] = 0
    return img


def _mud():
    rng = np.random.RandomState(71)
    field = _fbm(rng, 64, 64, (3, 3, 1), (6, 6, .7), (12, 12, .5), (24, 24, .3))
    img = _idx(3.4 + field * 1.1, 1, 6)
    wet = _fbm(rng, 64, 64, (3, 3, 1), (6, 6, .45))                         # the wet hollows
    img = np.where(wet > .75, 9, img)   # damp sheen, not open water
    r = np.random.RandomState(72)
    for _ in range(150):
        x, y = r.randint(64), r.randint(64)
        if img[y, x] < 8:
            img[y, x] = [0, 2, 6, 7][r.randint(4)]
    _strokes(img, r, 70, [7, 8], 4, -1.1, .6, .7)                           # marsh grass coming through
    return img


def _cobble():
    rng = np.random.RandomState(81)
    val = _stones(64, 64, [(0, 22), (21, 43), (42, 64)], 83, per=17, gap=2.0, warp=.8)
    val = val + _fbm(rng, 64, 64, (8, 8, .3), (16, 16, .2))
    img = _idx(5.2 + val * .82, 0, 9)
    img = np.where(val < -1.25, 3, img)
    m = (_fbm(rng, 64, 64, (6, 6, 1), (12, 12, .5)) > .8) & (val < -1.4)     # a little moss, not a neglected yard
    return np.where(m, 10, img)


def _steps():
    """One step that tiles: a pale worn tread, a bright nosing, and the shaded riser below it.

    Repeated up a slope at RATES it reads as a flight; a builder drawing real treads can take v 0 to .68 for
    the tread and .68 to 1 for the riser."""
    rng = np.random.RandomState(91)
    grain = _fbm(rng, 32, 64, (4, 8, .55), (8, 16, .4), (16, 32, .25))
    yy, xx = np.mgrid[:32, :64]
    img = _idx(6.0 + grain + yy / 32 * .8, 3, 9)                             # tread, lightest toward the nosing
    img[:3] = _idx(4.2 + grain[:3] * .5, 3, 6)                               # shade where the step above overhangs
    img[3] = 5
    img[20:22] = 9                                                           # the worn nosing
    img[22] = 7
    img[23:] = _idx(4.4 + grain[23:] * .6 - (yy[23:] - 23) * .12, 1, 6)      # riser
    img[23] = 2
    joint = ((xx + 16) % 32) < 1                                             # one joint per tile, staggered by the repeat
    img = np.where(joint & (yy > 2), np.clip(img - 2, 1, 9), img)
    r = np.random.RandomState(92)
    for _ in range(70):
        x, y = r.randint(64), r.randint(3, 20)
        img[y, x] = [4, 5, 8][r.randint(3)]
    return img


# ---------------------------------------------------------------- water

WATER = "1e6a9c 2780b4 3292c6 42a4d4 55b4de 70c2e4 8ccce6 a8d8e8 c0e4ec d4eef2 e6f6f6 f6fbf8 17567f 9cd8e8 ffffff ffffff"
FOAM = "000000 42a4d4 70c2e4 a8d8e8 cce8ee e2f2f2 f2f9f7 ffffff ffffff ffffff ffffff ffffff ffffff ffffff ffffff ffffff"


def _clouds(rng, size, n=11):
    """Big soft cloud reflections: a sum of wide, flat blobs that wraps, so the sheet can drift forever."""
    yy, xx = np.mgrid[:size, :size].astype(float)
    field = np.zeros((size, size))
    for _ in range(n):
        cx, cy = rng.uniform(0, size, 2)
        rx, ry = rng.uniform(26, 50), rng.uniform(12, 22)                   # clouds lie flat on water, wider than tall
        dx = (xx - cx + size / 2) % size - size / 2
        dy = (yy - cy + size / 2) % size - size / 2
        field = np.maximum(field, rng.uniform(.82, 1.12) * np.exp(-((dx / rx) ** 2 + (dy / ry) ** 2)))
    return field


def _still():
    """The pool: cloud reflections wobbling slowly over blue, twelve frames and a perfect loop.

    Nothing translates by a whole tile, because that would race. Instead the whole reflection drifts a few
    texels and comes back, local ripples bend its edges, and short glints travel across it."""
    size, frames = 128, 12
    rng = np.random.RandomState(101)
    cloud = _clouds(rng, size) + _fbm(rng, size, size, (3, 3, .08), (6, 6, .04))
    depth = _fbm(rng, size, size, (3, 3, .9), (6, 6, .4))            # broad tone only: fine grain read as pixel streaks in game
    glints = _fbm(rng, size, size, (32, 32, 1), (16, 16, .6))
    yy, xx = np.mgrid[:size, :size].astype(float)
    out = []
    for f in range(frames):
        t = 2 * math.pi * f / frames
        dx = 2.6 * math.sin(t) + 1.0 * np.sin(2 * math.pi * yy / size * 5 + t * 2 + depth * 2)
        dy = 1.8 * math.cos(t) + .8 * np.sin(2 * math.pi * xx / size * 6 - t)
        c = _sample(cloud, xx - dx + depth * 5, yy - dy + depth * 3)   # warped, so clouds aren't ovals
        ripple = np.sin(2 * math.pi * (yy / size * 7 + xx / size * 1) - t * 2 + depth * 3)
        blue = 3.5 + depth * 1.35 + ripple * .30
        img = _idx(blue, 1, 6)
        fringe = c + ripple * .03
        img = np.where(fringe > .76, _idx(1.0 + fringe * 8.0, 7, 11), img)   # clouds stay under a third of the pool  # soft steps out of the blue
        img = np.where((depth < -1.05) & (fringe <= .72), 0, img)            # a few deep places
        sparkle = _sample(glints, xx - 6 * math.sin(t), yy - 4 * math.cos(t))
        img = np.where((sparkle > 1.55) & (fringe <= .90), 13, img)          # sparse glints; at night these are the moonlight
        out.append(img)
    return out


def _river():
    """Flowing water for the gully: the same blue, but drawn out into streaks that run down the frame."""
    size, frames = 64, 12
    rng = np.random.RandomState(111)
    streak = _fbm(rng, size, size, (3, 8, .8), (5, 14, .4), (2, 5, .6))     # stretched along the flow
    depth = _fbm(rng, size, size, (3, 3, .8), (6, 6, .45))
    cloud = _clouds(rng, size, n=6)
    yy, xx = np.mgrid[:size, :size].astype(float)
    out = []
    for f in range(frames):
        shift = size * f / frames                                            # a whole tile a loop, so it never jumps
        s = _sample(streak, xx + 1.5 * np.sin(2 * math.pi * yy / size * 3), yy - shift)
        c = _sample(cloud, xx, yy - shift)
        chop = np.sin(2 * math.pi * ((yy - shift) / size * 5 + xx / size * 1) + depth * 2)
        img = _idx(3.4 + depth * .55 + s * .7 + chop * .22, 1, 7)
        img = np.where(c > .72, np.clip(img + 2, 1, 9), img)                 # sky still shows, just torn up
        img = np.where((s > 1.05) & (chop > .2), 8, img)
        img = np.where(s > 1.5, 9, img)                                    # white water on the fastest streaks
        out.append(img)
    return out


def _riverin():
    """A short blend from Route 205's plainer, deeper river into our cloudy water. u 0 is their side."""
    h, w, frames = 32, 64, 8
    rng = np.random.RandomState(121)
    depth = _fbm(rng, h, w, (3, 4, .8), (6, 8, .45))
    cloud = np.zeros((h, w))
    yy, xx = np.mgrid[:h, :w].astype(float)
    for _ in range(10):
        cx, cy = rng.uniform(18, w), rng.uniform(0, h)
        dx = xx - cx
        dy = (yy - cy + h / 2) % h - h / 2
        cloud += rng.uniform(.6, 1.1) * np.exp(-((dx / rng.uniform(8, 16)) ** 2 + (dy / rng.uniform(4, 8)) ** 2))
    out = []
    for f in range(frames):
        t = 2 * math.pi * f / frames
        k = np.clip((xx / w - .12) / .72, 0, 1)
        k = k * k * (3 - 2 * k)
        ripple = np.sin(2 * math.pi * ((yy - h * f / frames) / 8 + xx / 22) + depth)
        img = _idx(1.6 + k * 2.2 + depth * .8 + ripple * (.75 - k * .35), 0, 7)
        c = cloud * k + ripple * .04
        img = np.where(c > .55, 8, img)
        img = np.where(c > .8, 9, img)
        img = np.where(c > 1.1, 10, img)
        img = np.where((k < .5) & (ripple > .93), 13, img)                   # their diagonal ripple lines, fading out
        out.append(img)
    return out


def _foam():
    """The pale line where water meets a bank, breathing in and out by a texel or two."""
    h, w, frames = 16, 64, 8
    rng = np.random.RandomState(131)
    grain = _fbm(rng, h, w, (4, 16, .7), (8, 32, .4))
    x = np.arange(w)
    out = []
    for f in range(frames):
        t = 2 * math.pi * f / frames
        edge = 5.5 + 1.3 * np.sin(2 * math.pi * (x * 3 / w) + t) + 1.1 * np.sin(2 * math.pi * (x * 7 / w + .3) - t) \
            + .7 * np.sin(2 * math.pi * x * 15 / w + t * 2)
        img = np.zeros((h, w), int)
        for i in range(w):
            e = edge[i]
            for y in range(h):
                d = y - e + grain[y, i] * 1.2
                if y <= 2:
                    img[y, i] = 7 if y < 2 else 6                           # the bright line itself, against the bank
                elif d < -2.5:
                    img[y, i] = 5
                elif d < -.5:
                    img[y, i] = 4
                elif d < 1.2:
                    img[y, i] = 3
                elif d < 3 and grain[y, i] > .1:
                    img[y, i] = 2                                            # lace breaking away
        out.append(img)
    return out


def _falls():
    """A sheet of falling water: bright where it leaves the brink, streaked all the way down, mist at the foot."""
    size, frames = 64, 12
    rng = np.random.RandomState(141)
    lanes = _fbm(rng, size, size, (6, 24, .9), (12, 48, .55), (4, 12, .5))   # vertical streaks
    coarse = _fbm(rng, size, size, (6, 6, .6), (12, 12, .35))
    yy, xx = np.mgrid[:size, :size].astype(float)
    out = []
    for f in range(frames):
        shift = size * f / frames
        s = _sample(lanes, xx + np.sin(2 * math.pi * yy / size * 2) * .8, yy - shift)
        c = _sample(coarse, xx, yy - shift)
        val = 6.9 + s * 1.7 + c * .7
        val = val + np.clip(1 - yy / 10, 0, 1) * 3.2                         # the white brink
        val = val - np.clip((yy - 8) / 14, 0, 1) * .6
        val = val + np.clip((yy - 46) / 18, 0, 1) * 2.6                      # spray gathering at the foot
        img = _idx(val, 2, 11)
        img = np.where(s < -1.15, np.clip(img - 2, 1, 11), img)
        img = np.where(s > 1.05, np.clip(img + 2, 1, 11), img)               # white lanes in the sheet
        margin = 3.0 + 1.8 * np.sin(2 * math.pi * (yy - shift) / size * 4) + 1.2 * np.sin(2 * math.pi * (yy - shift) / size * 11 + 2)
        img = np.where((xx < margin) | (xx > size - 1 - margin[::-1]), 0, img)   # ragged sides, not a blue slab
        img = np.where((xx < margin + 2.5) | (xx > size - 3.5 - margin[::-1]), np.where(img, np.clip(img + 3, 1, 11), 0), img)
        out.append(img)
    return out


def _fallfoam():
    """Churn at the foot of the falls, thick against the sheet and lacing away into the pool."""
    h, w, frames = 32, 64, 8
    rng = np.random.RandomState(151)
    churn = _fbm(rng, h, w, (8, 16, .8), (16, 32, .5), (4, 8, .6))
    yy, xx = np.mgrid[:h, :w].astype(float)
    out = []
    for f in range(frames):
        t = 2 * math.pi * f / frames
        c = _sample(churn, xx + 2 * np.sin(t + yy / 6), yy - 2.5 * math.sin(t))
        reach = 17 + 3 * np.sin(2 * math.pi * xx / w * 4 + t) + c * 5
        img = np.zeros((h, w), int)
        img = np.where(yy < reach, _idx(7.5 - yy / 6 + c * 1.4, 3, 8), img)
        img = np.where(yy < 6, _idx(7.6 + c, 6, 8), img)
        img = np.where((yy >= reach) & (yy < reach + 4) & (c > .25), 3, img)
        img = np.where((c < -1.0) & (yy > 5), 2, img)
        img = np.where((c < -.35) & (yy > 9), 0, img)                        # holes, so it isn't a white slab                        # blue showing through the churn
        out.append(img)
    return out


# ---------------------------------------------------------------- plants, painted

TREE = "0a5a3c 11744a 178a54 1fa05e 2ab468 40c474 63d484 92e2a0 b8e88e d8f2a4 5a3a1c 7a5327 ffffff ffffff ffffff ffffff"
CUT_TREE = "000000 " + " ".join(TREE.split()[:12]) + " ffffff ffffff ffffff"


def _lobes(h, w, seed, n, wrap=True, r=(7, 14), top_light=True):
    """Leafy lobes as a light field. Each lobe is lit on its crown and shaded underneath, which is what
    makes a flat picture read as a round tree from across the map."""
    rng = np.random.RandomState(seed)
    yy, xx = np.mgrid[:h, :w].astype(float)
    val = np.full((h, w), -9.0)
    for _ in range(n):
        cx, cy = rng.uniform(0, w), rng.uniform(0, h)
        rx, ry = rng.uniform(*r), rng.uniform(r[0] * .75, r[1] * .85)
        dx = (xx - cx + w / 2) % w - w / 2 if wrap else xx - cx
        dy = (yy - cy + h / 2) % h - h / 2 if wrap else yy - cy
        d = np.hypot(dx / rx, dy / ry)
        lobe = rng.uniform(-.6, .6) - dy / ry * 2.0 - dx / rx * .55 + np.clip(1 - d, 0, 1) * 1.2
        val = np.where(d < 1, np.maximum(val, lobe - (d > .86) * 1.6), val)
    return val


def _canopy_top(seed=171, dark=0.0, size=64, dome=True):
    """One round canopy ball in clear steps, the way the reference paints its trees.

    Five greens do the work: a bright dome on top, two middle steps, a teal underside and a dark rim.
    Chunky clusters nudge a step up or down here and there. There are no leaf strokes, because in game
    they made the trees look photographic next to everything else."""
    h = w = size
    rng = np.random.RandomState(seed)
    yy, xx = np.mgrid[:h, :w].astype(float)
    u, v = (xx - (w - 1) / 2) / (w / 2 - 1), (yy - (h - 1) / 2) / (h / 2 - 1)
    ang = np.arctan2(v, u)
    rim = .98 + .035 * np.sin(ang * 7 + seed) + .02 * np.sin(ang * 13 + 1.3)
    rad = np.hypot(u, v * .98)
    # Light falls from above and a little from the left; quantising it hard gives the steps.
    light = -.95 * v - .28 * u - rad ** 2 * .55 + _fbm(rng, h, w, (5, 5, .16), (9, 9, .08))
    img = _idx(5.2 - dark + light * 2.6, 2, 9)
    r = np.random.RandomState(seed + 2)
    for _ in range(19):                                                      # chunky leaf clusters, one step each
        cx, cy = r.uniform(6, w - 6), r.uniform(5, h - 7)
        rx, ry = r.uniform(3.5, 7), r.uniform(2.5, 5)
        d = np.hypot((xx - cx) / rx, (yy - cy) / ry)
        img = np.where(d < 1, np.clip(img + (1 if r.rand() < .55 else -1), 2, 9), img)
    cap = np.hypot(u / .70, (v + .58) / .40)                                # the sunlit cap the reference always shows
    if dome:
        img = np.where(cap < 1, np.maximum(np.clip(img + 1, 2, 8), 7), img)
    img = np.where(v > .82, np.minimum(img, 3), img)                                          # dark underside, in one clean band
    img = np.where((v > .62) & (v <= .82), np.minimum(img, 5), img)
    img = np.where(rad > rim - .06, np.clip(img - 1, 2, 10), img)            # a soft rim, not an outline
    return np.where(rad <= rim, img, 0)


def _pine_disc():
    """One pine tier: a flattened cone in the same clear steps, bright on top and dark at the hem."""
    h, w = 32, 64
    rng = np.random.RandomState(181)
    yy, xx = np.mgrid[:h, :w].astype(float)
    u = (xx - 31.5) / 31.5
    hem = 27 - 7 * np.abs(u) ** 1.7 + 1.6 * np.sin(xx * 1.1) + .8 * np.sin(xx * 2.7 + 2)
    top = 2 + 11 * np.abs(u) ** 2.2
    v = (yy - top) / np.maximum(1, hem - top)
    img = _idx(7.6 - v * 4.6 - np.abs(u) * 1.2 + _fbm(rng, h, w, (5, 10, .35)), 2, 9)
    r = np.random.RandomState(183)
    for _ in range(22):
        cx, cy = r.uniform(4, 60), r.uniform(4, 26)
        d = np.hypot((xx - cx) / r.uniform(3, 6), (yy - cy) / r.uniform(2, 4))
        img = np.where(d < 1, np.clip(img + (1 if r.rand() < .5 else -1), 2, 9), img)
    img = np.where(v > .78, 2, img)
    img = np.where((yy >= top) & (yy <= hem), img, 0)
    img = np.where((yy > hem - 2) & (yy <= hem), 1, img)
    return img


def _trunk():
    """A short trunk with roots and branches on the left, cut log end and bark on the right."""
    img = np.zeros((32, 64), int)
    yy, xx = np.mgrid[:32, :64].astype(float)
    # trunk card, x 0..31: tapered, lit from the left, roots flaring at the foot
    half = 3.0 + np.clip((yy - 20) / 12, 0, 1) ** 2 * 4.5 + np.clip((8 - yy) / 8, 0, 1) * .8
    dx = xx - 15.5
    body = (np.abs(dx) <= half) & (xx < 32)
    shade = _idx(6.5 - dx * .55 - yy / 14, 2, 9)
    img = np.where(body, shade, img)
    r = np.random.RandomState(191)
    for x0, y0, x1, y1, wd in ((15, 9, 7, 1, 1.6), (16, 8, 24, 0, 1.5), (15, 12, 10, 4, 1.1), (16, 11, 21, 3, 1.1),
                               (13, 29, 8, 31, 1.5), (18, 29, 24, 31, 1.5), (15, 30, 11, 31, 1.2), (16, 30, 21, 31, 1.2)):
        _line(img, x0, y0, x1, y1, 4, wd, wrap=False)
        _line(img, x0 - 1, y0, x1 - 1, y1, 7, wd * .55, wrap=False)
    for _ in range(38):                                                      # bark fissures
        x = 15.5 + r.uniform(-3, 3)
        _line(img, x, r.uniform(4, 20), x + r.uniform(-1, 1), r.uniform(20, 31), 2, .6, wrap=False)
    img[:, 32:] = 0
    # bark, x 32..63, wrapping along a log; its last columns carry the sawn end in a second picture below
    rng = np.random.RandomState(192)
    bark = _idx(5.2 + _fbm(rng, 32, 32, (4, 16, .9), (8, 32, .6), (4, 8, .5)) * 1.5, 1, 9)
    bark = np.where(_fbm(rng, 32, 32, (24, 6, 1)) < -1.05, 1, bark)
    bark = np.where(_fbm(rng, 32, 32, (6, 6, 1)) > .95, 10, bark)           # moss on the log
    img[:, 32:] = bark
    return img


def _log_end():
    h = w = 32
    yy, xx = np.mgrid[:h, :w].astype(float)
    rad = np.hypot((xx - 15.5) / 15.5, (yy - 15.5) / 15.5)
    rng = np.random.RandomState(195)
    rings = np.sin(rad * 22 + _fbm(rng, h, w, (4, 4, 1.2))) * .9
    img = _idx(7.2 + rings - rad * 1.4, 3, 10)
    img = np.where(rad > .86, 2, img)                                        # bark rim
    img = np.where(rad > .97, 1, img)
    img = np.where((np.abs(yy - 15.5 - (xx - 15.5) * .35) < .8) & (rad < .86) & (xx > 15), 3, img)
    return img


def _root():
    """Soft contact shade with a ragged edge, so nothing floats. Cut, not soft, because cut is half the bytes."""
    h = w = 32
    yy, xx = np.mgrid[:h, :w].astype(float)
    rng = np.random.RandomState(201)
    rad = np.hypot((xx - 15.5) / 15, (yy - 16.5) / 13.5) + _fbm(rng, h, w, (6, 6, .1), (12, 12, .06))
    img = np.zeros((h, w), int)
    img = np.where(rad < 1, 1, img)
    img = np.where(rad < .78, 2, img)
    dither = ((xx + yy) % 2 == 0)
    img = np.where((rad >= .86) & (rad < 1) & dither, 0, img)               # feathered rim
    return img


def _reeds():
    """Reeds on the left half and cattails on the right, swaying together over eight frames.

    The sway grows with height and the foot never moves, so a bed of them bends the way wind bends it."""
    h, w = 64, 64
    base = np.zeros((h, w), int)
    r = np.random.RandomState(211)
    for side, cats in ((0, False), (32, True)):
        stems = []
        for _ in range(21 if not cats else 16):
            x = side + r.uniform(2, 30)
            top = r.uniform(4, 26)
            lean = r.uniform(-5, 5)
            c = [3, 4, 5, 5, 6][r.randint(5)]
            stems.append((x, top, lean))
            _line(base, x, 63, x + lean * .4, (63 + top) / 2, c, .85, wrap=False)
            _line(base, x + lean * .4, (63 + top) / 2, x + lean, top, min(8, c + 1), .7, wrap=False)
            for _ in range(2):                                               # leaves arching off the stem
                y = r.uniform(34, 58)
                d = 1 if r.rand() < .5 else -1
                _line(base, x, y, x + d * r.uniform(3, 7), y - r.uniform(8, 18), min(8, c + 2), .65, wrap=False)
        for _ in range(16):                                                  # pale seed heads and lit tips
            x, top, lean = stems[r.randint(len(stems))]
            _line(base, x + lean, top + 5, x + lean + r.uniform(-1, 1), top, 9 if r.rand() < .6 else 8, .8, wrap=False)
        if cats:
            for x, top, lean in stems[::3]:
                tx, ty = x + lean, max(6, top)
                _line(base, tx, ty + 13, tx + lean * .12, ty + 2, 11, 1.9, wrap=False)   # the brown sausage
                _line(base, tx - 1, ty + 13, tx - 1, ty + 3, 12, .8, wrap=False)
                _line(base, tx, ty + 2, tx, ty - 3, 9, .6, wrap=False)
        # keep each half inside itself
        base[:, side] = 0
        base[:, side + 31] = 0
    frames = []
    yy = np.arange(h)
    for f in range(8):
        t = 2 * math.pi * f / 8
        img = np.zeros_like(base)
        for y in range(h):
            k = ((h - 1 - y) / h) ** 1.7
            shift = int(round(3.2 * k * math.sin(t) + 1.0 * k * math.sin(2 * t + y / 9)))
            for side in (0, 32):
                row = base[y, side:side + 32]
                img[y, side:side + 32] = row
                if shift > 0:
                    img[y, side + shift:side + 32] = row[:32 - shift]
                    img[y, side:side + shift] = 0
                elif shift < 0:
                    img[y, side:side + 32 + shift] = row[-shift:]
                    img[y, side + 32 + shift:side + 32] = 0
        frames.append(img)
    return frames


def _lily():
    """Lily pads from above, clustered with daylight between them so the water still shows."""
    h = w = 64
    img = np.zeros((h, w), int)
    yy, xx = np.mgrid[:h, :w].astype(float)
    rng = np.random.RandomState(221)
    pads = [(18, 19, 12), (45, 15, 9), (49, 40, 11), (24, 47, 10)]
    for cx, cy, rad in pads:
        notch = rng.uniform(0, 2 * math.pi)
        dx, dy = xx - cx, (yy - cy) * 1.12
        d = np.hypot(dx, dy) / rad
        ang = np.arctan2(dy, dx)
        gap = np.abs((ang - notch + math.pi) % (2 * math.pi) - math.pi) < .30 * (1 - d * .35)
        veins = np.abs(np.sin(ang * 7 + cx)) > .965
        face = _idx(5.4 - d * 1.6 - dy / rad * .8 + _fbm(rng, h, w, (12, 12, .3)), 2, 8)
        face = np.where(d > .88, np.clip(face + 1, 2, 9), face)             # the rim curls up and catches light
        face = np.where(d > .96, 2, face)
        face = np.where(veins & (d > .15), np.clip(face - 1, 2, 9), face)
        img = np.where((d <= 1) & ~gap, face, img)
        img = np.where(d < .1, 3, img)
    r = np.random.RandomState(222)
    for _ in range(26):                                                      # water beads and a couple of buds
        x, y = r.randint(64), r.randint(64)
        if img[y, x]:
            img[y, x] = 9
    return img


def _lotus():
    """One lotus bloom on its stem, pink petals open around a yellow heart."""
    h = w = 32
    img = np.zeros((h, w), int)
    _line(img, 16, 31, 15, 17, 3, 1.0, wrap=False)
    _line(img, 15, 31, 14, 17, 5, .6, wrap=False)
    yy, xx = np.mgrid[:h, :w].astype(float)
    # petals as pointed ellipses fanning from the base of the bloom
    for ang, ln, wd, tone in ((-1.15, 13, 4.2, 0), (-.72, 15, 4.8, 1), (-.3, 16, 5.0, 2), (.12, 16.5, 5.2, 2),
                              (.52, 15, 4.8, 1), (.92, 13.5, 4.4, 0), (1.3, 11, 3.8, 0)):
        ux, uy = math.sin(ang), -math.cos(ang)
        dx, dy = xx - 15.5, yy - 18
        along = dx * ux + dy * uy
        across = -dx * uy + dy * ux
        shape = (along > 0) & (along < ln) & (np.abs(across) < wd * np.sin(math.pi * np.clip(along / ln, 0, 1)) ** .7)
        face = _idx(8 + tone + along / ln * 1.6 - np.abs(across) / wd * 1.2, 7, 12)
        face = np.where(np.abs(across) < .8, np.clip(face - 1, 7, 12), face)  # the fold down each petal
        img = np.where(shape, face, img)
    heart = np.hypot((xx - 15.5) / 3.4, (yy - 14.5) / 2.6) < 1
    img = np.where(heart, 13, img)
    img = np.where(np.hypot((xx - 15.5) / 2, (yy - 14) / 1.6) < 1, 14, img)
    return img


def _flowers():
    """Four drifts in one picture: white, pink, yellow and a mixed one, each a quarter of the width."""
    h, w = 32, 128
    img = np.zeros((h, w), int)
    r = np.random.RandomState(231)
    yy, xx = np.mgrid[:h, :32].astype(float)
    for q in range(4):
        patch = np.zeros((h, 32), int)
        rad = np.hypot((xx - 15.5) / 15, (yy - 15.5) / 14) + _fbm(r, h, 32, (5, 5, .14))
        leaf = _idx(2.6 + _fbm(r, h, 32, (8, 8, .8), (16, 16, .5)), 1, 4)
        patch = np.where(rad < .96, leaf, patch)                             # a low mound of leaves under the blooms
        patch = np.where((rad >= .82) & (((xx + yy) % 2) == 0), 0, patch)
        _strokes(patch, r, 60, [4, 5], 3.5, -.8, .8, .7, wrap=False)
        patch = np.where(rad < 1.02, patch, 0)
        blooms = []
        tries = 0
        while len(blooms) < 10 and tries < 300:
            tries += 1
            x, y = r.uniform(3, 29), r.uniform(3, 29)
            if math.hypot((x - 15.5) / 14, (y - 15.5) / 13) > .92 or any(math.hypot(x - a, y - b) < 4.6 for a, b in blooms):
                continue
            blooms.append((x, y))
        for i, (cx, cy) in enumerate(blooms):
            base = (6, 9, 12, (6, 9, 12)[i % 3])[q]
            rad_b = r.uniform(1.9, 2.7)
            for k in range(5):                                               # five petals, not a disc
                a = k * 2 * math.pi / 5 + r.uniform(-.2, .2)
                px, py = cx + math.cos(a) * rad_b * .62, cy + math.sin(a) * rad_b * .62
                d = np.hypot(xx - px, yy - py)
                patch = np.where(d < rad_b * .62, base + 1, patch)
                patch = np.where(d < rad_b * .38, base + 2, patch)
            d = np.hypot(xx - cx, yy - cy)
            patch = np.where(d < 1.5, base, patch)
            patch[int(round(cy)), int(round(cx))] = 14 if base != 12 else 6  # the eye
        img[:, q * 32:(q + 1) * 32] = patch
    return img


def _tall_grass_tex():
    """Tall grass in two layers, the way the rest of the project grows it: a dark scalloped base that fills
    the tile, and lighter blade tips floating over it. Left half is the base, right half the tips."""
    h, w = 32, 32
    img = np.zeros((h, w * 2), int)
    rng = np.random.RandomState(241)
    val = _lobes(h, w, 242, 30, r=(5, 9))
    base = _idx(2.7 + val * .65 + _fbm(rng, h, w, (12, 12, .35)), 1, 7)
    r = np.random.RandomState(243)
    _strokes(base, r, 240, [4, 5, 5], 6, -1.25, .38, .8)                    # blades standing up out of the base
    _strokes(base, r, 200, [2, 3], 5, -1.25, .38, .8)
    _strokes(base, r, 40, [6, 7], 5, -1.3, .35, .7)
    img[:, :w] = base
    tips = np.zeros((h, w), int)
    for _ in range(38):                                                      # tufts: fans of blades with gaps between
        x, y = r.uniform(0, w), r.uniform(0, h)
        for k in range(7):
            a = -1.57 + (k - 3) * .30 + r.uniform(-.1, .1)
            ln = r.uniform(5, 9.5) * (1 - abs(k - 3) * .09)
            c = [6, 7, 8, 8, 9][r.randint(5)]
            _line(tips, x, y, x + math.cos(a) * ln, y + math.sin(a) * ln, c, .8)
    img[:, w:] = tips
    return img


def _boulder():
    rng = np.random.RandomState(251)
    val = _fbm(rng, 32, 64, (4, 8, .9), (8, 16, .6), (16, 32, .35))
    yy = np.mgrid[:32, :64][0]
    img = _idx(5.4 + val * 1.4 - yy / 32 * 1.6, 1, 9)
    img = np.where(_fbm(rng, 32, 64, (12, 24, 1)) < -1.15, 1, img)          # cracks
    img = np.where((_fbm(rng, 32, 64, (4, 8, 1)) > .8) & (yy < 16), 10, img)  # moss on top
    return img


def _fence_tex():
    """A white picket fence, the Icirrus kind: pointed pickets on two rails, cut so you can see through it."""
    h, w = 32, 64
    img = np.zeros((h, w), int)
    rng = np.random.RandomState(301)
    grain = _fbm(rng, h, w, (8, 16, .5))
    for x in range(w):
        k = x % 8
        if k < 5:                                                            # one picket, lit from the left
            top = (2, 0, 0, 0, 2)[k]
            img[top:, x] = (5, 7, 6, 5, 3)[k]
    img[7:10] = np.where(img[7:10], np.clip(img[7:10] + 1, 1, 8), 5)        # rails behind the pickets
    img[22:25] = np.where(img[22:25], np.clip(img[22:25] - 1, 1, 8), 4)
    img[10] = np.where(img[10], 3, 0)
    img[25] = np.where(img[25], 2, 0)
    img = np.where((grain > .85) & (img > 0), np.clip(img - 1, 1, 8), img)   # paint worn here and there
    img[29:] = np.where(img[29:], np.minimum(img[29:], 3), 0)
    return img


def _wood():
    rng = np.random.RandomState(311)
    yy, xx = np.mgrid[:32, :32]
    img = _idx(5.2 + _fbm(rng, 32, 32, (4, 12, .7), (8, 24, .4)) + np.sin(yy * 1.4 + _fbm(rng, 32, 32, (3, 3, 2))) * .5, 2, 8)
    img = np.where(yy % 8 == 0, 1, np.where(yy % 8 == 1, 8, img))            # planks
    img = np.where((xx % 16 == 3) & (yy % 8 == 4), 2, img)                   # nails
    return img


def _metal():
    """Painted steel for lamp posts and cable boxes: flat, with a seam and bolts."""
    rng = np.random.RandomState(321)
    yy, xx = np.mgrid[:32, :32]
    img = _idx(5.0 + _fbm(rng, 32, 32, (4, 4, .4)) + (yy < 3) * 1.4 - (yy > 28) * 1.6, 2, 8)
    img = np.where((xx == 0) | (yy == 15), 2, img)
    for x, y in ((4, 4), (27, 4), (4, 27), (27, 27)):
        img[y:y + 2, x:x + 2] = 8
    return img


def _notice():
    """A notice board: a framed cork board with pinned papers and a little map."""
    h, w = 32, 64
    img = np.full((h, w), 4, int)
    rng = np.random.RandomState(331)
    img = np.where(_fbm(rng, h, w, (12, 24, 1)) > .6, 5, img)
    img[:3] = img[-3:] = 2
    img[:, :3] = img[:, -3:] = 2
    img[3] = img[:, 3] = 7
    for x0, y0, x1, y1, c in ((6, 6, 20, 24, 10), (23, 7, 40, 20, 11), (43, 6, 58, 17, 10), (25, 21, 37, 27, 9), (45, 19, 57, 27, 11)):
        img[y0:y1, x0:x1] = c
        img[y0, x0:x1] = 8
        for y in range(y0 + 3, y1 - 2, 3):                                  # writing
            img[y, x0 + 2:x1 - 2 - (y % 5)] = 7
        img[y0 + 1, (x0 + x1) // 2] = 12                                    # the pin
    img[9:17, 26:38] = 13                                                    # the map in the middle
    img[11:14, 28:33] = 14
    img[13, 26:38] = 7
    return img


def _cable():
    """The front of a cable box: a vent, a warning plate and a handle."""
    img = _metal()
    img[4:13, 5:27] = 2
    for y in range(5, 13, 2):
        img[y, 6:26] = 6
    img[17:24, 9:23] = 9                                                     # warning plate
    img[18:23, 13:19] = 10
    img[20, 15:17] = 2
    img[26:29, 12:20] = 2                                                    # handle
    img[26, 12:20] = 7
    return img


def _lamp():
    """Lamp glass on its own texture, unlit, so the remaster can find it and pool light under it at night.

    Warm amber panes in a dark frame. Nothing is baked around it: a glow card would show at noon too."""
    h = w = 32
    yy, xx = np.mgrid[:h, :w].astype(float)
    d = np.hypot((xx - 15.5) / 13, (yy - 15.5) / 13)
    img = _idx(8.6 - d * 3.6, 4, 9)
    img = np.where(d < .35, 9, img)
    img[:3] = img[-3:] = 1
    img[:, :3] = img[:, -3:] = 1
    img[:, 15:17] = 1                                                        # mullions
    img[15:17] = 1
    img[3] = img[:, 3] = 2
    return img


def textures():
    """Every picture the outside ground, water and plants need. Moving ones are ww_o..., the rest ww_w..."""
    tex = kit.tex
    edge, edge_pal = _trail_edge()
    lip, lip_pal = _lip()
    still, river, riverin, foam, falls, fallfoam, reeds = _still(), _river(), _riverin(), _foam(), _falls(), _fallfoam(), _reeds()
    return {
        # ground
        "ww_wlawn": tex(_lawn(128, 11), LAWN),
        "ww_wmeadow": tex(_lawn(64, 21), MEADOW),
        "ww_wtrail": tex(_trail(), SAND),
        "ww_wtrailedg": tex(edge, edge_pal, "cut"),
        "ww_wlip": tex(lip, lip_pal, "cut"),
        "ww_wrocktop": tex(_rock_course("top"), ROCK),
        "ww_wrock": tex(_rock_course("mid"), ROCK),
        "ww_wrockfoot": tex(_rock_course("foot"), ROCK),
        "ww_wmud": tex(_mud(), "4a3c22 5e4e2e 72603c 87744c 9a8860 ae9c74 bfac88 5c7a3a 75944a 77683f 7d9b96 a9beb2 ffffff ffffff ffffff ffffff"),
        "ww_wcobble": tex(_cobble(), "4c463c 60584c 756c5e 8b8172 a2988a b7aea0 cabfae dcd2c0 ece4d2 f6efe0 6d7a4a ffffff ffffff ffffff ffffff ffffff"),
        "ww_wsteps": tex(_steps(), "453a34 5c4f47 73645c 8b7b70 a39386 baaa9c cfc2b2 e2d8c8 f0e8da faf4e8 ffffff ffffff ffffff ffffff ffffff ffffff"),
        # water, all of it moving
        "ww_ostill": tex(still[0], WATER, frames=still, ticks=7),
        "ww_oriver": tex(river[0], WATER, frames=river, ticks=4),
        "ww_oriverin": tex(riverin[0], WATER, frames=riverin, ticks=5),
        "ww_ofoam": tex(foam[0], FOAM, "cut", frames=foam, ticks=7),
        "ww_ofalls": tex(falls[0], WATER, "cut", frames=falls, ticks=3),
        "ww_ofallfoam": tex(fallfoam[0], FOAM, "cut", frames=fallfoam, ticks=4),
        "ww_oreeds": tex(reeds[0], "000000 173f26 1f5530 2a6d3a 378546 479e54 5cb765 7ccb7a 9fdc92 d8c88a f0e0aa 5e3c1e 7d5529 ffffff ffffff ffffff",
                         "cut", frames=reeds, ticks=7),
        # plants and stones
        "ww_wcrown": tex(_canopy_top(271, dark=.9, dome=False), CUT_TREE, "cut"),
        "ww_wtreetop": tex(_canopy_top(), CUT_TREE, "cut"),
        "ww_wbush": tex(_canopy_top(261, dark=.3, size=32), CUT_TREE, "cut"),
        "ww_wpine": tex(_pine_disc(), "000000 073e30 0b523c 106646 167a52 1e8e5e 2aa26c 42b67c 68c894 98dcb0 ffffff ffffff ffffff ffffff ffffff ffffff", "cut"),
        "ww_wtrunk": tex(_trunk(), "000000 2c1c0e 3e2814 50341a 624221 75522b 8a6636 a07c46 b8945c d0ac76 6d7a4a ffffff ffffff ffffff ffffff ffffff", "cut"),
        "ww_wlogend": tex(_log_end(), "33200f 472d15 5c3b1c 8a6a3c a5824e bc9a62 d0b27a e2c692 f0d8a8 f8e8c2 ffffff ffffff ffffff ffffff ffffff ffffff"),
        "ww_wroot": tex(_root(), "000000 74b466 5d9a54 ffffff ffffff ffffff ffffff ffffff ffffff ffffff ffffff ffffff ffffff ffffff ffffff ffffff", "cut"),
        "ww_wlily": tex(_lily(), "000000 123f2a 1a5536 227044 2c8852 38a062 4ab675 63c98a 86daa4 b4ecc2 ffffff ffffff ffffff ffffff ffffff ffffff", "cut"),
        "ww_wlotus": tex(_lotus(), "000000 1a5536 227044 2c8852 38a062 4ab675 63c98a b45a7c cc7696 e294b0 f2b2c4 fbd0dc ffe8ee e8b83a f8dc6e ffffff", "cut"),
        "ww_wflowers": tex(_flowers(), "000000 356b34 478340 5a9a4c 6fae5c 86c070 c9c4a8 e8e2c8 fbf6e2 c47692 e298b2 f4c2d2 d8a832 f0c84e f8e07e ffffff", "cut"),
        "ww_wtall": tex(_tall_grass_tex(), "000000 0c421a 125420 186628 1f7a32 278e3c 32a248 42b65a 62c874 8edc92 ffffff ffffff ffffff ffffff ffffff ffffff", "cut"),
        # furniture. ww_wlamp is dedicated and unlit on purpose: see lamp_post
        "ww_wfence": tex(_fence_tex(), "000000 5a5c58 7c7e76 9a9c92 b8bab0 d2d4c8 e6e8de f4f6ec ffffff ffffff ffffff ffffff ffffff ffffff ffffff ffffff", "cut"),
        "ww_wwood": tex(_wood(), "2d1e10 422c18 54391f 664627 785430 89633a 9a7346 aa8354 b99365 c7a477 ffffff ffffff ffffff ffffff ffffff ffffff"),
        "ww_wmetal": tex(_metal(), "232b36 33404e 46536a 5d6d80 76869a 93a2b2 b2bec8 d0d8de e8eef0 d8a83e f0c85a ffffff ffffff ffffff ffffff ffffff"),
        "ww_wcable": tex(_cable(), "232b36 33404e 46536a 5d6d80 76869a 93a2b2 b2bec8 d0d8de e8eef0 d8a83e f0c85a ffffff ffffff ffffff ffffff ffffff"),
        "ww_wnotice": tex(_notice(), "2d1e10 422c18 54391f 785430 9a7346 b99365 d8c8a8 8a7a5c c8b892 e0d4b4 f0e8d0 f8f2e0 c44a3a 7ab06a 6fa8c0 ffffff"),
        "ww_wlamp": tex(_lamp(), "1c2026 2a2f36 4a4238 7a5c2e a87e36 c89838 e0b040 f0c85a f8dc82 fceca8 fff6c8 ffffff ffffff ffffff ffffff ffffff", lit=False),
        "ww_wboulder": tex(_boulder(), "3a2e20 4e3f2c 64533c 7a6750 918065 a99a80 c0b29c d6c8b2 e8dcc4 f4ecd8 6d7a4a ffffff ffffff ffffff ffffff ffffff"),
    }


# ---------------------------------------------------------------- plants, built

UP = (0, 1, 0)


def _shade(p, w, d=None, y=.025):
    p.flat("ww_wroot", -w / 2, -(d or w) / 2, w / 2, (d or w) / 2, y, uv=[(0, 0), (0, 1), (1, 1), (1, 0)], div=(1, 1))


def _card(p, mat, w, h, y=0.0, z=0.0, yaw=0.0, lean=0.0, u=(0, 1), v=(0, 1), flip=False):
    """One upright picture. Its normal points up, so the field light treats it like the ground it grows from
    instead of leaving it in the shade a south-facing wall gets."""
    if flip:
        u = u[::-1]
    with p.at(0, 0, 0, yaw=yaw):
        p.quad(mat, (-w / 2, y + h, z - lean), (-w / 2, y, z), (w / 2, y, z), (w / 2, y + h, z - lean),
               [(u[0], v[0]), (u[0], v[1]), (u[1], v[1]), (u[1], v[0])], UP)


def _disc(p, mat, w, y, tilt=.30, depth=.68, u=(0, 1), v=(0, 1), z=0.0):
    """A canopy tier tipped toward the camera, which is how a 50 degree camera wants to see it."""
    a, d = w / 2, w / 2 * depth
    p.quad(mat, (-a, y + a * tilt, z - d), (-a, y - a * tilt, z + d), (a, y - a * tilt, z + d), (a, y + a * tilt, z - d),
           [(u[0], v[0]), (u[0], v[1]), (u[1], v[1]), (u[1], v[0])], UP)


def _ball(p, mat, w, h, y, x=0.0, u=(0, 1)):
    """A canopy ball tipped back a little, so a 50 degree camera sees its dome and its underside."""
    d = h * .30
    p.quad(mat, (x - w / 2, y + h / 2, -d), (x - w / 2, y - h / 2, d), (x + w / 2, y - h / 2, d),
           (x + w / 2, y + h / 2, -d), [(u[0], 0), (u[0], 1), (u[1], 1), (u[1], 0)], UP)


def _lathe(p, mat, rings, n, rng, cap=None, cap_y=None, repeats=2.0, u0=0.0, lobed=.07, hem=0.0, cap_uv=.5):
    """A lobed solid from [(radius, height, v)], with its normals tipped toward the sky.

    The radius wanders around the tree and the hem rises and falls, so the silhouette isn't a cylinder."""
    wob = [1 + lobed * math.sin(3 * 2 * math.pi * i / n + rng.uniform(0, 6)) + rng.uniform(-lobed * .5, lobed * .5)
           for i in range(n)]
    lift = [hem * (math.sin(5 * 2 * math.pi * i / n + 1.7) * .6 + rng.uniform(-.5, .5)) for i in range(n)]
    pts = []
    for ri, (rad, y, v) in enumerate(rings):
        pts.append([(math.sin(2 * math.pi * i / n) * rad * wob[i % n],
                     y + (lift[i % n] if ri == 0 else lift[i % n] * .25),
                     math.cos(2 * math.pi * i / n) * rad * wob[i % n] * .92) for i in range(n + 1)])
    for ri in range(len(rings) - 1):
        for i in range(n):
            def normal(k):
                a = 2 * math.pi * k / n
                return (math.sin(a) * .72, .78, math.cos(a) * .72)         # leaves catch the sky, not the horizon
            ua, ub = u0 + repeats * i / n, u0 + repeats * (i + 1) / n
            p.quad(mat, pts[ri + 1][i], pts[ri][i], pts[ri][i + 1], pts[ri + 1][i + 1],
                   [(ua, rings[ri + 1][2]), (ua, rings[ri][2]), (ub, rings[ri][2]), (ub, rings[ri + 1][2])],
                   [normal(i), normal(i), normal(i + 1), normal(i + 1)])
    if cap:
        top, rad = pts[-1], rings[-1][0]
        c = (0, cap_y if cap_y is not None else rings[-1][1], 0)
        for i in range(0, n, 2):
            e = [top[i], top[i + 1], top[(i + 2) % n] if i + 2 == n else top[i + 2]]
            p.quad(cap, c, e[0], e[1], e[2],
                   [(.5, .5)] + [(.5 + q[0] * cap_uv / rad, .5 + q[2] * cap_uv / (rad * .92)) for q in e], UP)


def tree(p, seed=0, s=1.0):
    """A compact Gen 5 broadleaf: a big round ball over a slightly wider one, on a short trunk.

    The seed picks one of three shapes and one of two paintings, so a wood of two hundred doesn't look
    stamped out, and it costs 8 triangles. Cards beat a lobed solid here at both 45 and 60 degrees;
    the solid read as a bucket. Their weakness is a camera turned far from north, which the field
    camera doesn't do."""
    rng = random.Random(1000 + seed)
    shapes = (
        ((2.02, 1.74, 1.48, 0.0), (1.88, 1.72, 2.30, 0.0)),
        ((2.12, 1.66, 1.44, 0.0), (1.82, 1.80, 2.34, .09)),
        ((1.92, 1.80, 1.52, 0.0), (1.76, 1.76, 2.40, -.07)),
    )
    with p.at(0, 0, 0, s=s):
        _shade(p, 1.9, 1.65)
        _card(p, "ww_wtrunk", .58, 1.30, u=(0, .5), flip=bool(rng.randint(0, 1)))
        w, flip = rng.uniform(.95, 1.06), seed % 2
        mats = ("ww_wcrown", "ww_wtreetop")   # only the top ball carries the bright dome
        for i, (width, h, y, x) in enumerate(shapes[seed % 3]):
            _ball(p, mats[i % 2], width * w, h, y, x=x, u=(1, 0) if (i + flip) % 2 else (0, 1))


def pine(p, seed=0, s=1.0):
    """A pine of stacked flattened cones in the same steps, taller and narrower than the broadleaf."""
    rng = random.Random(1100 + seed)
    with p.at(0, 0, 0, s=s):
        _shade(p, 1.7, 1.5)
        _card(p, "ww_wtrunk", .52, .95, u=(0, .5))
        w = rng.uniform(.95, 1.05)
        tiers = ((1.95, .92, 1.02), (1.66, .84, 1.66), (1.32, .76, 2.28), (.94, .68, 2.86), (.54, .56, 3.34))
        if seed % 3 == 1:
            tiers = tuple((a * .92, b, y * 1.07) for a, b, y in tiers)
        for i, (width, h, y) in enumerate(tiers):
            _ball(p, "ww_wpine", width * w, h, y, u=(1, 0) if (i + seed) % 2 else (0, 1))


def bush(p, seed=0, s=1.0):
    """A low clipped bush: one ball and a smaller one on top."""
    rng = random.Random(1200 + seed)
    with p.at(0, 0, 0, s=s):
        _shade(p, 1.3, 1.1)
        w = rng.uniform(.92, 1.1)
        _ball(p, "ww_wbush", 1.28 * w, .82, .46)
        _ball(p, "ww_wbush", .92 * w, .68, .88, x=rng.uniform(-.08, .08), u=(1, 0))


def _bed(p, seed, s, u, w, h, n=3):
    rng = random.Random(seed)
    with p.at(0, 0, 0, s=s):
        for i in range(n):
            yaw = (-14, 16, 62)[i % 3] + rng.uniform(-8, 8)
            with p.at(rng.uniform(-.22, .22), 0, rng.uniform(-.2, .2), yaw=yaw):
                _card(p, "ww_oreeds", w * rng.uniform(.85, 1.1), h * rng.uniform(.88, 1.08),
                      z=0, lean=.06, u=u, flip=bool(rng.randint(0, 1)))


def reeds(p, seed=0, s=1.0):
    """A bed of reeds about a tile across, swaying on the texture's own frames."""
    _bed(p, 1300 + seed, s, (0, .5), 1.05, 1.38)


def cattails(p, seed=0, s=1.0):
    """Cattails, a little taller and sparser than the reeds. They sway on the same frames."""
    _bed(p, 1400 + seed, s, (.5, 1), .95, 1.55)


def lily_pads(p, seed=0, s=1.0):
    """Pads floating on the water. y 0 is the surface, so put this at the pool's height."""
    rng = random.Random(1500 + seed)
    with p.at(0, 0, 0, yaw=rng.uniform(0, 360), s=s):
        for x, z, w, y in ((0, 0, 1.7, .03), (.7, .5, 1.05, .045)):
            with p.at(x, 0, z, yaw=rng.uniform(0, 360)):
                p.flat("ww_wlily", -w / 2, -w / 2, w / 2, w / 2, y, uv=[(0, 0), (0, 1), (1, 1), (1, 0)], div=(1, 1))


def lotus(p, seed=0, s=1.0):
    """One bloom standing out of the pads. y 0 is the water surface."""
    rng = random.Random(1600 + seed)
    with p.at(0, 0, 0, s=s):
        p.flat("ww_wlily", -.55, -.55, .55, .55, .03, uv=[(0, 0), (0, 1), (1, 1), (1, 0)], div=(1, 1))
        _card(p, "ww_wlotus", .62, .72, lean=.05, flip=bool(rng.randint(0, 1)))
        _card(p, "ww_wlotus", .5, .66, yaw=72, lean=.05)


def flowers(p, colour="white", seed=0, s=1.0):
    """A small drift of flowers, about a tile across. colour is white, pink, yellow or mixed."""
    q = {"white": 0, "pink": 1, "yellow": 2, "mixed": 3}[colour]
    rng = random.Random(1700 + seed)
    with p.at(0, 0, 0, s=s):
        for x, z, w, y in ((0, 0, 1.15, .035), (.42, .3, .8, .05)):
            with p.at(x, 0, z, yaw=rng.uniform(0, 360)):
                p.flat("ww_wflowers", -w / 2, -w / 2, w / 2, w / 2, y,
                       uv=[(q / 4, 0), (q / 4, 1), ((q + 1) / 4, 1), ((q + 1) / 4, 0)], div=(1, 1))


def tall_grass(p, seed=0, s=1.0):
    """One tile of tall grass, exactly a tile wide: the dark base, then the tips floating over it.

    The seed only turns the tips, because the base has to meet its neighbours without a seam."""
    rng = random.Random(1800 + seed)
    with p.at(0, 0, 0, s=s):
        p.flat("ww_wtall", -.5, -.5, .5, .5, .03, uv=[(0, 0), (0, 1), (.5, 1), (.5, 0)], div=(1, 1))
        with p.at(0, 0, 0, yaw=90 * rng.randint(0, 3)):
            p.flat("ww_wtall", -.5, -.5, .5, .5, .17, uv=[(.5, 0), (.5, 1), (1, 1), (1, 0)], div=(1, 1))


def rock(p, seed=0, s=1.0):
    """A mossy boulder, sunk a little into the ground so it belongs there."""
    rng = random.Random(1900 + seed)
    with p.at(0, 0, 0, yaw=rng.uniform(0, 360), s=s):
        w = rng.uniform(.85, 1.15)
        _lathe(p, "ww_wboulder", [(.54 * w, -.06, 1.0), (.43 * w, .40, .22)], 8,
               random.Random(2200 + seed), cap="ww_wboulder", cap_y=.62, repeats=1.0, u0=rng.uniform(0, 1),
               lobed=.16, hem=.04, cap_uv=.35)


def stepping_stone(p, seed=0, s=1.0):
    """A flat stone to cross the marsh on. y 0 is the water, and the top sits a little proud of it."""
    rng = random.Random(2000 + seed)
    with p.at(0, 0, 0, yaw=rng.uniform(0, 360), s=s):
        _lathe(p, "ww_wboulder", [(.56, -.22, 1.0), (.50, .10, .35)], 8, random.Random(2300 + seed),
               cap="ww_wboulder", cap_y=.15, repeats=1.0, u0=rng.uniform(0, 1), lobed=.13, cap_uv=.3)


def log(p, seed=0, s=1.0):
    """A fallen log lying east to west, with its sawn ends showing."""
    rng = random.Random(2100 + seed)
    n, rad, half = 6, .19, .85
    with p.at(0, 0, 0, s=s):
        ends = []
        for x, r in ((-half, rad * .88), (half, rad)):
            ends.append([(x, rad + math.sin(2 * math.pi * i / n + .5) * r, math.cos(2 * math.pi * i / n + .5) * r)
                         for i in range(n + 1)])
        for i in range(n):
            a = 2 * math.pi * (i + .5) / n + .5
            normal = (0, math.sin(a) * .7 + .7, math.cos(a) * .7)
            p.quad("ww_wtrunk", ends[0][i], ends[0][i + 1], ends[1][i + 1], ends[1][i],
                   [(.5 + i / n * .5, 0), (.5 + (i + 1) / n * .5, 0), (.5 + (i + 1) / n * .5, 1), (.5 + i / n * .5, 1)], normal)
        for k, ring in enumerate(ends):
            c = (ring[0][0], rad, 0)
            for i in range(0, n, 2):
                e = [ring[i], ring[i + 1], ring[i + 2]]
                uv = [(.5, .5)] + [(.5 + q[2] / rad * .5, .5 - (q[1] - rad) / rad * .5) for q in e]
                pts = [c, e[0], e[1], e[2]] if k else [c, e[2], e[1], e[0]]
                p.quad("ww_wlogend", *pts, uv if k else [uv[0], uv[3], uv[2], uv[1]], (1 if k else -1, .5, 0))


# ---------------------------------------------------------------- furniture and banks

def _box(p, mat, w, h, d, y=0.0, x=0.0, z=0.0, front=None, top=None):
    """A box whose faces each get the whole picture, unlike house.box, which lays it at world scale."""
    x0, x1, z0, z1, y1 = x - w / 2, x + w / 2, z - d / 2, z + d / 2, y + h
    uv = [(0, 0), (0, 1), (1, 1), (1, 0)]
    p.quad(front or mat, (x0, y1, z1), (x0, y, z1), (x1, y, z1), (x1, y1, z1), uv, (0, .25, 1))
    p.quad(mat, (x1, y1, z1), (x1, y, z1), (x1, y, z0), (x1, y1, z0), uv, (1, .25, 0))
    p.quad(mat, (x0, y1, z0), (x0, y, z0), (x0, y, z1), (x0, y1, z1), uv, (-1, .25, 0))
    p.quad(mat, (x1, y1, z0), (x1, y, z0), (x0, y, z0), (x0, y1, z0), uv, (0, .25, -1))
    p.quad(top or mat, (x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0), uv, UP)


def lamp_post(p, seed=0, s=1.0):
    """A trail lamp: a steel post, a ladder bar, and a lantern in ww_wlamp.

    That texture is dedicated and unlit, which is the whole trick. The remaster classifies textures by
    exact name and clusters the lamp ones itself, so once ww_wlamp is in its table the engine pools warm
    light under every post after dark and leaves noon alone. There's no glow card here, because a card
    can't know what time it is."""
    with p.at(0, 0, 0, s=s):
        _shade(p, .8, .7)
        _box(p, "ww_wmetal", .34, .18, .34)
        _box(p, "ww_wmetal", .11, 2.15, .11, y=.12)
        _box(p, "ww_wmetal", .72, .07, .07, y=1.92)                          # ladder bar
        _box(p, "ww_wlamp", .54, .60, .54, y=2.14)
        _box(p, "ww_wmetal", .66, .07, .66, y=2.74)                          # cap
        _box(p, "ww_wmetal", .10, .12, .10, y=2.81)


def fence(p, x0, z0, x1, z1, h=.80):
    """A run of white picket fence between two points in the piece's own space, with posts at the ends.

    The ground under it should be level; split a slope into short runs instead of stretching one."""
    n = max(1, round(math.hypot(x1 - x0, z1 - z0) / 1.6))
    for i in range(n):
        a = (x0 + (x1 - x0) * i / n, z0 + (z1 - z0) * i / n)
        b = (x0 + (x1 - x0) * (i + 1) / n, z0 + (z1 - z0) * (i + 1) / n)
        run = math.hypot(b[0] - a[0], b[1] - a[1])
        p.quad("ww_wfence", (a[0], h, a[1]), (a[0], 0, a[1]), (b[0], 0, b[1]), (b[0], h, b[1]),
               [(0, 0), (0, 1), (run / 1.6, 1), (run / 1.6, 0)], UP)
    for x, z in ((x0 + (x1 - x0) * i / n, z0 + (z1 - z0) * i / n) for i in range(n + 1)):
        _box(p, "ww_wfence", .13, h + .10, .13, x=x, z=z)


def bench(p, seed=0, s=1.0):
    """A plank bench facing the camera."""
    with p.at(0, 0, 0, s=s):
        _shade(p, 1.9, .8)
        for x in (-.72, .72):
            _box(p, "ww_wmetal", .10, .46, .52, x=x)
            _box(p, "ww_wmetal", .10, .95, .09, x=x, z=-.24)
        _box(p, "ww_wwood", 1.8, .09, .56, y=.46)
        _box(p, "ww_wwood", 1.8, .20, .07, y=.88, z=-.26)
        _box(p, "ww_wwood", 1.8, .16, .07, y=.66, z=-.26)


def notice_board(p, seed=0, s=1.0):
    """A board on two posts with a little roof, facing the camera."""
    with p.at(0, 0, 0, s=s):
        _shade(p, 1.9, .7)
        for x in (-.72, .72):
            _box(p, "ww_wwood", .12, 1.75, .12, x=x, z=-.05)
        _box(p, "ww_wwood", 1.85, .98, .10, y=.72, front="ww_wnotice")
        _box(p, "ww_wwood", 2.05, .09, .42, y=1.76, z=.02)


def cable_box(p, seed=0, s=1.0):
    """A steel cable box with a vent and a warning plate, for turbine feet and the forecourt."""
    with p.at(0, 0, 0, s=s):
        _shade(p, 1.0, .8)
        _box(p, "ww_wmetal", .78, .68, .52, front="ww_wcable")
        _box(p, "ww_wmetal", .86, .08, .60, y=.68)
        _box(p, "ww_wmetal", .13, .34, .13, x=.30, z=-.34)                   # conduit going into the ground


def _ribbon(p, mat, points, width, y, rate=None, v=(0, 1), closed=False):
    pts = [(q[0], q[1] if len(q) == 3 else y, q[-1]) for q in points]
    n = len(pts)
    dist = 0.0
    for i in range(n if closed else n - 1):
        a, b = pts[i], pts[(i + 1) % n]
        dx, dz = b[0] - a[0], b[2] - a[2]
        ln = math.hypot(dx, dz) or 1
        nx, nz = -dz / ln * width / 2, dx / ln * width / 2
        corners = [(a[0] + nx, a[1], a[2] + nz), (a[0] - nx, a[1], a[2] - nz),
                   (b[0] - nx, b[1], b[2] - nz), (b[0] + nx, b[1], b[2] + nz)]
        uv = ([(c[0] * rate[0], c[2] * rate[1]) for c in corners] if rate
              else [(dist / 4, v[0]), (dist / 4, v[1]), ((dist + ln) / 4, v[1]), ((dist + ln) / 4, v[0])])
        p.quad(mat, *corners, uv, UP)
        dist += ln


def mud_rim(p, points, width=.75, y=.02):
    """Wet mud along a bank. points runs along the water's edge as (x, z) or (x, y, z), and the ribbon
    sits centred on it, so half goes under the foam and half onto the lawn."""
    _ribbon(p, "ww_wmud", points, width, y, rate=RATES["ww_wmud"])


def foam_ring(p, r=.7, y=.035, n=12):
    """A ring of foam around a stone or a post standing in water. r is the stone's radius."""
    points = [(math.sin(2 * math.pi * i / n) * (r + .17), math.cos(2 * math.pi * i / n) * (r + .17))
              for i in range(n)]
    _ribbon(p, "ww_ofoam", points, .30, y, closed=True)
