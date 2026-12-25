"""Textures of the Old Chateau (map_texture_set_065): rotten boards, stained paper, dust sheets, moonlight and violet candle fire.

Solid pictures have 16 colours. Light, shadow, webs and stains carry their own transparency (eight colours, 32 steps of alpha), so a
moonbeam or a pool of shadow fades out softly instead of ending in a line.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))
import nsbtx  # noqa: E402

GLOW = {"oc_flame", "oc_candle", "oc_window", "oc_static", "oc_glow", "oc_warm", "oc_moon", "oc_shaft", "oc_lampglow", "oc_shine"}      # gives light: never shaded
hexes = lambda s: [tuple(bytes.fromhex(c)) for c in s.split()]  # noqa: E731

BOARDS = "0d070b 170d11 23151a 312023 412c2c 523936 654741 79574e 8d685a a27a68 b88f79 cca78e dfc2a8 efdcc6 fbf2e4 ffffff"
WOOD = "0b0506 160a0a 240f0e 351814 48231b 5c3023 70402d 855139 9a6547 b07c59 c6956f d9b08b ebcdac f8e6cf ffffff ffffff"
OAK = "120b06 21150b 332113 48301b 5e4025 755230 8c663e a37c4e b99262 cda97a dec096 edd6b3 f8ead2 fff8ea ffffff ffffff"
PAPER = "0c1210 141d1a 1d2a26 283833 344741 415750 50685f 5f7a70 708c81 839f93 98b2a6 aec5b9 c5d7cc dce8de f0f6f0 ffffff"
STONE = "0c0c10 17171d 24242c 33333d 43434f 545462 676776 7b7b8b 9090a0 a6a6b5 bcbcc9 d1d1dc e5e5ec f5f5f8 ffffff ffffff"
LINEN = "2a2c36 3b3e4a 4e525f 636875 7a7f8c 9296a2 a9adb7 bfc3ca d2d5da e3e5e8 eff0f2 f8f9fa ffffff ffffff ffffff ffffff"


def grid(h, w):
    return np.mgrid[:h, :w]


def noise(r, h, w, cell):
    """Soft noise that repeats without a seam."""
    y, x = grid(h, w)
    g = r.uniform(-1, 1, (max(1, h // cell), max(1, w // cell)))
    i, j, v, u = y // cell % g.shape[0], x // cell % g.shape[1], y % cell / cell, x % cell / cell
    v, u = v * v * (3 - 2 * v), u * u * (3 - 2 * u)
    a, b, c = np.roll(g, -1, 0), np.roll(g, -1, 1), np.roll(np.roll(g, -1, 0), -1, 1)
    return (g[i, j] * (1 - u) + b[i, j] * u) * (1 - v) + (a[i, j] * (1 - u) + c[i, j] * u) * v


def idx(a, lo=1, hi=13):
    return np.clip(np.round(a), lo, hi).astype(int)


def boards(r, h, w, tall, tone, long=32, worn=1.0):
    """Floor boards: every plank its own colour, dark gaps, a nail at each end, and worn pale where people once walked."""
    y, x = grid(h, w)
    row = y // tall
    shift = (row * 19) % long
    plank = (x + shift) // long % (w // long) + row * 7
    t = r.uniform(-1, 1, 64)
    grain = np.repeat(r.uniform(-1, 1, (h, w // 8)), 8, axis=1) * .55 + np.repeat(r.uniform(-1, 1, (h, w // 16)), 16, axis=1) * .5
    v = tone + t[plank % 64] * .9 + grain + noise(r, h, w, 32) * .9 * worn + noise(r, h, w, 8) * .5
    end = (x + shift) % long
    v = np.where(y % tall == tall - 1, 1.6, np.where(y % tall == 0, v + 1.1, v))
    v = np.where(end == 0, 1.6, v)
    v = np.where(((end == 2) | (end == long - 3)) & ((y % tall == 3) | (y % tall == tall - 5)), 2, v)
    for _ in range(int(w * h / 420)):                 # splits along the grain
        a, b, n = r.randint(0, w - 10), r.randint(0, h), r.randint(4, 10)
        v[b, a:a + n] -= 2.0
    return idx(v)


def paper(r, clean=False):
    """Damask paper. In the rest of the house damp has crept up it, and it has come away in strips."""
    h = w = 64
    y, x = grid(h, w)
    u, v = (x % 32 - 15.5) / 16, ((y + (x // 32) * 32) % 64 - 31.5) / 32
    leaf = np.abs(np.abs(u) - .34 * np.cos(v * math.pi * .5) ** 2 * (1 + .35 * np.cos(v * math.pi * 5))) < .075
    heart = (u / .22) ** 2 + (v / .20) ** 2 < 1
    stem = (np.abs(u) < .05) & (np.abs(v) < .82)
    base = 6.4 + .35 * ((x // 4) % 2) + noise(r, h, w, 4) * .25
    a = np.where(leaf | heart | stem, base + (1.6 if clean else 1.3), base)
    if not clean:
        a += noise(r, h, w, 32) * 1.1 + noise(r, h, w, 16) * .8
        for _ in range(9):                            # drips
            c, t, n = r.randint(0, w), r.randint(0, 20), r.randint(18, 44)
            a[t:t + n, c:c + r.randint(1, 4)] -= 1.2
    return idx(a, 1, 12)


def wainscot(r):
    y, x = grid(32, 32)
    v = 5.6 + noise(r, 32, 32, 4) * .5 + np.repeat(r.uniform(-1, 1, (1, 32)), 32, 0) * .6
    m = np.minimum(np.minimum(x, 31 - x), np.minimum(y - 5, 28 - y))
    v = np.where(m == 3, 2.4, np.where(m == 4, 8, np.where(m > 4, v - .9, v)))
    v = np.where((x == 0) | (x == 31), 2, v)
    v = np.where(y < 2, 9.5, np.where(y == 2, 7.5, np.where(y == 3, 2, v)))
    v = np.where(y > 28, 4.2, np.where(y == 28, 2, v))
    return idx(v)


def crown(r):
    y, x = grid(16, 32)
    v = np.choose(np.minimum(y // 2, 7), [9, 7.5, 3, 6.5, 8.5, 5, 2.4, 6]) + noise(r, 16, 32, 8) * .5
    dent = (y >= 6) & (y < 10) & (x % 8 < 3)
    return idx(np.where(dent, 2.6, v))


def wood(r, tone=6.0):
    y, x = grid(32, 32)
    v = tone + np.repeat(r.uniform(-1, 1, (32, 8)), 4, axis=1) * .8 + .7 * np.sin(y * .8 + 1.6 * np.sin(x * .2)) + noise(r, 32, 32, 16) * .7
    return idx(v)


def doormat(r):
    """The way out: a mat with an arrow worn into it."""
    y, x = grid(32, 32)
    m = np.minimum(np.minimum(x, 31 - x), np.minimum(y - 4, 27 - y))
    v = 5 + ((x + y) % 2) * .8 + noise(r, 32, 32, 8) * .8
    v = np.where((m == 2) | (m == 3), 9, v)
    c = np.abs(x - 15.5)
    v = np.where(((c < 2.6) & (y > 8) & (y < 16)) | ((y >= 15) & (y < 24) & (c < 24 - y)), 12, v)
    return np.where(m < 0, 0, idx(v))


def runner(r):
    """The stair carpet: crimson with a gold line, eaten away at both edges."""
    y, x = grid(64, 32)
    ragged = 1.4 + 1.2 * np.abs(np.repeat(r.uniform(-1, 1, (16, 2)), 4, axis=0))
    edge = np.where(x < 16, x - ragged[y, 0], 31 - x - ragged[y, 1])
    v = 5.4 + noise(r, 64, 32, 16) * 1.0 + noise(r, 64, 32, 4) * .5 + .6 * ((y % 16 < 8) ^ (x % 16 < 8))
    v = np.where((edge > 3) & (edge < 5.2), 11, v)
    for _ in range(26):
        a, b = r.randint(4, 27), r.randint(0, 62)
        v[b:b + 2, a:a + 3] = 2.4
    return np.where(edge < 0, 0, idx(v, 1, 12))


def rug(r, clean):
    """The sitting-room rug: concentric bands, torn at the corners. The girl's own rug has the moon on it, and not a thread loose."""
    y, x = grid(64, 64)
    m = np.minimum(np.minimum(x, 63 - x), np.minimum(y, 63 - y))
    if clean:
        v = np.choose(np.clip(m // 3, 0, 5), [9, 4, 11, 5, 10, 7])
        disc, bite = np.hypot(x - 31.5, y - 31.5) < 13, np.hypot(x - 37, y - 28) < 11
        return idx(np.where(disc, np.where(bite, 6, 12), v) + noise(r, 64, 64, 4) * .3)
    d = np.abs(x - 31.5) + np.abs(y - 31.5)
    v = np.choose(np.clip(m // 4, 0, 4), [2, 7, 3, 5.4, 3.6]) + np.where((m > 18) & (d % 12 < 5), 1.8, 0) + noise(r, 64, 64, 8) * .9 + noise(r, 64, 64, 32) * .8
    tear = m - 1.5 - 2.6 * np.abs(noise(r, 64, 64, 4)) - 13 * np.maximum(0, noise(r, 64, 64, 16) - .42)
    return np.where(tear < 0, 0, idx(v))


def books(r):
    """One shelf: spines of every height, some leaning, some gone."""
    a = np.full((32, 64), 1)
    a[:2] = 4
    a[30:] = 5
    a[2:4] = 2
    c = 0
    while c < 63:
        w = r.randint(3, 6)
        if r.rand() < .2:
            c += w + r.randint(0, 5)
            continue
        t, k = r.randint(4, 12), r.randint(6, 15)
        a[t:30, c:min(64, c + w - 1)] = k
        a[t:30, c] = 2
        a[t + 3:t + 5, c + 1:min(64, c + w - 1)] = 5
        c += w
    return a


def linen(r):
    y, x = grid(32, 32)
    f = np.sin(x * 2 * math.pi / 32 * 3 + 1.1 * np.sin(y * .12)) + .6 * np.sin(x * 2 * math.pi / 32 * 7 + 2)
    return idx(8.2 + f * 1.3 - y * .06 + noise(r, 32, 32, 8) * .5, 1, 11)


def cloth(r):
    """A table cloth nobody has changed: rings, spills and mould."""
    y, x = grid(64, 64)
    v = 9.0 + noise(r, 64, 64, 16) * .7
    for _ in range(9):
        a, b, q = r.randint(4, 60), r.randint(4, 60), r.uniform(3, 8)
        d = np.hypot(x - a, y - b)
        v = np.where(np.abs(d - q) < 1.2, v - 3, np.where(d < q, v - 1.3, v))
    return idx(v, 1, 11)


def window(r):
    """A tall arched window with the moon behind it. Some of the panes are gone."""
    y, x = grid(64, 32)
    arch = np.where(y < 16, np.hypot((x - 15.5) / 15.5, (y - 16) / 15.5) < 1, True)
    glow = 9.5 - np.hypot(x - 21, y - 17) * .10 + noise(r, 64, 32, 8) * .5
    glow = np.where(np.hypot(x - 21, y - 17) < 4.6, 14, glow)
    lead = (np.abs(x - 10) < .6) | (np.abs(x - 21) < .6) | (y % 12 == 3)
    v = np.where(lead, 2, glow)
    for a, b in ((0, 3), (1, 1), (2, 4)):             # broken out
        x0, x1, y0 = (1, 11, 22)[a], (10, 21, 31)[a], b * 12 + 4
        gone = (x >= x0) & (x < x1) & (y >= y0) & (y < y0 + 11) & (np.abs(x - x0 - 5) + np.abs(y - y0 - 5) < 6 + 3 * np.sin(x * 2.1 + y))
        v = np.where(gone & ~lead, 3, v)
    rim = arch & ~np.where(y < 16, np.hypot((x - 15.5) / 14.0, (y - 16) / 14.0) < 1, (x > 1) & (x < 30))
    v = np.where(rim | (y > 61), 1, v)
    return np.where(arch, idx(v, 1, 14), 0)


def portrait(kind, eyes):
    """A gilt frame with somebody in it. eyes: 0 shut, 1 looking ahead, 2 left, 3 right."""
    y, x = grid(32, 32)
    r = np.random.RandomState(40 + kind)
    v = 2.4 + noise(r, 32, 32, 8) * .7
    cx = 15.5
    hair = np.hypot((x - cx) / (6.4 if kind == 0 else 5.4), (y - 12.5) / 6.8) < 1
    body = (y > 19) & (np.abs(x - cx) < 4 + (y - 19) * (.75 if kind != 1 else .95))
    face = np.hypot((x - cx) / 4.1, (y - 13.6) / 5.2) < 1
    v = np.where(hair, (5, 12, 4)[kind], v)
    if kind == 0:                                     # long hair down to the shoulders
        v = np.where((np.abs(np.abs(x - cx) - 5.2) < 1.4) & (y > 12) & (y < 22), 5, v)
    v = np.where(body, (13, 1, 8)[kind], v)
    v = np.where(face, 11 - np.abs(x - cx) * .25, v)
    if kind == 1:                                     # a moustache
        v = np.where((np.abs(y - 16.5) < 1) & (np.abs(x - cx) < 3), 12, v)
    for s in (-2, 2):
        ex = int(cx + s + .5)
        if eyes == 0:
            v[13, ex - 1:ex + 1] = 4
        else:
            v[12:15, ex - 1:ex + 1] = 14
            v[13, ex - 1 + (eyes == 3 or eyes == 1 and s < 0)] = 1
            v[12, ex - 1 + (eyes == 3 or eyes == 1 and s < 0)] = 1
    v = np.where((y == 17 + (kind == 1)) & (np.abs(x - cx) < 2), 4, v)
    m = np.minimum(np.minimum(x, 31 - x), np.minimum(y, 31 - y))
    v = np.where(m < 4, np.choose(np.clip(m, 0, 3), [6, 9, 10, 3]), v)
    return idx(v, 1, 14)


def flame(k):
    """Violet candle fire, four frames."""
    y, x = grid(32, 16)
    t = (31 - y) / 31
    sway = [0, .9, .2, -.8][k] * t * t * 2.4
    w = 5.0 * np.sin(np.clip(t * 1.04 + .06, 0, 1) * math.pi) ** .8 * (1 - .45 * t) * [1, .9, 1.06, .94][k]
    d = np.abs(x - 7.5 - sway) / np.maximum(w, .01)
    v = np.where(t < .16, 6, 13 - d * 6 - t * 2.5)
    return np.where((d < 1) & (t < [.95, 1, .9, .97][k]), idx(v, 4, 14), 0)


def static(k):
    r = np.random.RandomState(90 + k)
    y, x = grid(32, 32)
    v = 7 + r.uniform(-3.4, 3.4, (32, 32)) + 2 * np.sin((y + k * 8) * 2 * math.pi / 32)
    v[(k * 9 + 5) % 32] += 4
    m = np.minimum(np.minimum(x, 31 - x), np.minimum(y, 31 - y))
    if k == 3:                                        # for a moment it isn't only noise
        v = np.where((np.hypot((np.abs(x - 15.5) - 4) * 1.2, y - 12) < 2.8) | (np.hypot((x - 15.5) * 1.5, (y - 21) * .8) < 3.4), 1, v)
    return np.where(m < 2, 1, idx(v, 2, 14))


def curtain(r):
    y, x = grid(64, 32)
    v = 5.5 + 2.4 * np.sin(x * 2 * math.pi / 32 * 4 + .4 * np.sin(y * .1)) + noise(r, 64, 32, 8) * .6 - y * .02
    end = 50 + 12 * np.repeat(r.uniform(0, 1, 16), 2)[x] - 5 * np.abs(np.sin(x * .7))
    hole = noise(r, 64, 32, 8) + .5 * noise(r, 64, 32, 4) > .86 - y * .004
    return np.where((y > end) | hole & (y > 14), 0, idx(v, 1, 11))


def hole(r):
    """Where the floor has given way: black, with broken board ends round it."""
    y, x = grid(64, 64)
    d = np.hypot((x - 31.5) / 27, (y - 31.5) / 23)
    row = y // 8
    d = d + np.repeat(r.uniform(-.22, .22, 8), 8)[y][...] + .10 * np.repeat(np.repeat(r.uniform(-1, 1, (8, 16)), 8, 0), 4, 1)
    split = (y % 8 == 7) | ((x + row * 13) % 32 == 0)
    v = np.where(d < .74, 1, np.where(split, 2, 6 + r.uniform(-1, 1, 8)[row] + np.repeat(r.uniform(-1, 1, (64, 16)), 4, 1) * .8 - (d < .84) * 2.6))
    return np.where(d < .98, idx(v), 0)


def door(r, boarded=False):
    y, x = grid(64, 32)
    v = 5.0 + np.repeat(r.uniform(-1, 1, (1, 32)), 64, 0) * .7 + noise(r, 64, 32, 16) * .7
    for y0, y1 in ((6, 27), (34, 58)):
        for x0 in (4, 18):
            m = np.minimum(np.minimum(x - x0, x0 + 9 - x), np.minimum(y - y0, y1 - y))
            v = np.where(m == 0, 2, np.where(m == 1, 8, np.where(m > 1, v - .8, v)))
    v = np.where((x < 1) | (x > 30) | (y < 2), 2, v)
    v = np.where(np.hypot(x - 27, y - 31) < 1.8, 11, v)
    if boarded:
        for c, k in ((14, .22), (30, -.28), (47, .12)):
            q = y - c - (x - 15.5) * k
            v = np.where(np.abs(q) < 4, 9 + r.uniform(-.8, .8, 32)[x] - (np.abs(q) > 3) * 5, v)
            v = np.where((np.abs(q) < 1) & ((x == 2) | (x == 29)), 1, v)
    return idx(v)


def clock():
    y, x = grid(32, 32)
    d = np.hypot(x - 15.5, y - 15.5)
    v = np.where(d < 13, 11, np.where(d < 15.4, 7, 2)).astype(float)
    for k in range(12):
        a = k * math.pi / 6
        v[int(round(15.5 - 11 * math.cos(a))), int(round(15.5 + 11 * math.sin(a)))] = 1
    for a, n in ((2 * math.pi * (2 + 17 / 60) / 12, 6), (2 * math.pi * 17 / 60, 10)):      # seventeen past two
        for t in np.linspace(0, n, 40):
            v[int(round(15.5 - t * math.cos(a))), int(round(15.5 + t * math.sin(a)))] = 1
    return idx(v)


SWATCH = ("e8e2cc c9bd98 8a6a34 c49a48 3a3a46 1c1c24 7a1c2a b8485a 2a4a7a 6a92c0 3a6a48 8aa86a f4f0e4 d890a8 5a3a6e 0a080c").split()


def swatch():
    """Sixteen plain colours for small things: wax, brass, iron, bone, toys. Picked by tile."""
    y, x = grid(32, 32)
    return y // 8 * 4 + x // 8


def soft(alpha, shade=None):
    """A picture with its own transparency: alpha 0..1, shade 0..7."""
    a = np.clip(np.round(alpha * 31), 0, 31).astype(int)
    s = np.zeros(a.shape, int) if shade is None else np.clip(np.round(shade), 0, 7).astype(int)
    return a << 3 | s


def lights():
    y, x = grid(32, 32)
    d = np.hypot(x - 15.5, y - 15.5) / 15.5
    ball = np.clip(1 - d, 0, 1)
    out = {}
    for name, pal, k in (("oc_glow", "7a3cff 9a5cff b884ff d4b0ff ecdcff ffffff ffffff ffffff", .42), ("oc_warm", "ff9a3c ffb45c ffcc84 ffe2b0 fff0dc ffffff ffffff ffffff", .46), ("oc_lampglow", "5cc8ff 84d8ff b0e8ff dcf6ff ffffff ffffff ffffff ffffff", .40)):
        out[name] = [(soft(ball ** 1.6 * k * f, ball ** 3 * 4), hexes(pal)) for f in ((1, .84, .95, .76) if name != "oc_warm" else (1,))]
    y, x = grid(64, 64)                               # the window lying on the floor
    pane = np.minimum(np.minimum((x % 21) - 1.5, 19.5 - x % 21), np.minimum(y % 16 - 1.5, 14.5 - y % 16))
    fade = np.clip(np.minimum(np.minimum(x, 62 - x), np.minimum(y, 63 - y)) / 6, 0, 1) * (1 - y / 64 * .55)
    out["oc_moon"] = [(soft(np.clip(pane / 2.2, 0, 1) * fade * .60, 2 + 0 * x), hexes("5a86c8 7aa2dc 9cc0ee bcd8fa dcecff ffffff ffffff ffffff"))]
    y, x = grid(64, 32)                               # and the beam on its way down
    s = np.clip(np.minimum(x, 31 - x) / 10, 0, 1) * (.65 + .35 * np.sin(x * .9 + 1.3 * np.sin(x * .31)))
    out["oc_shaft"] = [(soft(s * np.clip(y / 10, 0, 1) * np.clip(1 - y / 64, 0, 1) ** .8 * .34, 1 + 0 * x), hexes("6a92d4 8ab0e6 a8c8f4 c8e0ff e4f2ff ffffff ffffff ffffff"))]
    y, x = grid(32, 32)
    out["oc_shade"] = [(soft(np.clip(1.15 - d, 0, 1) ** 1.2 * .72), hexes("020104 " * 8))]
    out["oc_edge"] = [(soft((1 - y / 31) ** 1.5 * .95), hexes("000000 " * 8))]
    a = np.zeros((32, 32))                            # a web in a corner
    for k in range(7):
        t = k * math.pi / 12
        for q in np.linspace(0, 30, 90):
            i, j = int(q * math.sin(t)), int(q * math.cos(t))
            a[i, j] = max(a[i, j], .40 - q * .008)
    ang, rad = np.arctan2(y, x), np.hypot(x, y)
    for q in (6, 11, 16, 22, 28):
        sag = rad - q + 1.8 * np.sin((ang % (math.pi / 12)) * 12)
        a = np.where((np.abs(sag) < .55) & (rad < 31), np.maximum(a, .32 - q * .005), a)
    out["oc_web"] = [(soft(a), hexes("d8dce8 " * 8))]
    r = np.random.RandomState(12)
    a = np.zeros((32, 32))                            # three long scratches
    for k in range(4):
        for t in np.linspace(0, 1, 90):
            i, j = int(3 + 26 * t), int(5 + k * 6 + 5 * t + 1.2 * math.sin(t * 7 + k))
            a[i, max(0, j - (t > .2 and t < .8)):j + 1] = .85
    out["oc_claw"] = [(soft(a), hexes("0a0608 " * 8))]
    blot = np.clip(1.05 - d - .42 * noise(r, 32, 32, 8) - .3 * noise(r, 32, 32, 4), 0, 1)
    out["oc_damp"] = [(soft(np.minimum(blot * 1.6, .55)), hexes("1a1410 " * 8))]
    y, x = grid(64, 32)
    crack = np.zeros((64, 32))
    c = 14.0
    for i in range(62):
        c += r.uniform(-1.3, 1.35)
        crack[i, int(np.clip(c, 1, 30))] = .9
        if i in (18, 34, 47):
            q = c
            for j in range(r.randint(7, 14)):
                q += r.choice([-1, 1]) * r.uniform(.4, 1.4)
                crack[min(63, i + j), int(np.clip(q, 1, 30))] = .8
    out["oc_crack"] = [(soft(crack), hexes("0c0a10 " * 8))]
    out["oc_shine"] = [(soft(np.full((8, 8), .16), 3 + np.zeros((8, 8))), hexes("9cc0ee " * 8))]
    return out


def textures():
    r = np.random.RandomState(65)
    solid = {
        "oc_floor": (boards(r, 64, 64, 16, 7.2), BOARDS), "oc_floor_dk": (boards(r, 64, 64, 16, 5.0), BOARDS), "oc_floor_ok": (boards(r, 64, 64, 16, 8.0, worn=.3), OAK),
        "oc_paper": (paper(r), PAPER), "oc_paper_cl": (paper(r, True), "101a3a 172552 20346c 2a4486 35559e 4267b4 517ac8 648ed8 7aa2e4 94b8ee b0ccf6 cce0fc e6f0ff ffffff ffffff ffffff"),
        "oc_panel": (wainscot(r), WOOD), "oc_panel_cl": (wainscot(r), OAK), "oc_crown": (crown(r), WOOD), "oc_wood": (wood(r, 7.4), WOOD), "oc_mat": (doormat(r), "0c0608 1c0a0e 34121a 4e1a26 6a2432 863244 a04458 b45c6e c67c8a d69ea8 c8b878 e8dca4 fff6cc ffffff ffffff ffffff"), "oc_oak": (wood(r, 7.2), OAK),
        "oc_runner": (runner(r), "100306 22060c 380a14 50101c 6a1626 841f30 9c2b3c b23c4a a4803a c0983f d8b254 ecd07c f8e8b4 ffffff ffffff ffffff"),
        "oc_rug": (rug(r, False), "141018 241c2a 382c40 4e4056 64566c 7c6e82 948898 aca2ae c2bac4 d6d0d8 e8e4ea f6f4f6 ffffff ffffff ffffff ffffff"),
        "oc_rug_cl": (rug(r, True), "1a2438 24385a 2e4c7a 3a6296 4a7aae 6092c0 78a8ce 92bcda b0cfe4 cce0ee e4eef6 f6f0c8 fff6b0 ffffff ffffff ffffff"),
        "oc_books": (books(r), "0c0706 140c0a 20140f 3a241a 6a4a32 8a6a48 5a1c22 74303a 24344e 38506e 2c4430 48644a 5c4a22 3a2440 6e6252 8e8270"),
        "oc_linen": (linen(r), LINEN), "oc_cloth": (cloth(r), "26261e 38382c 4c4c3c 626250 7a7a66 92927e a8a894 bcbca8 ceceba deded0 ecece2 f8f8f2 ffffff ffffff ffffff ffffff"),
        "oc_quilt": (idx(6 + 2.4 * ((grid(32, 32)[0] // 8 + grid(32, 32)[1] // 8) % 2) + noise(r, 32, 32, 4) * .5), "2a1218 40202a 5a303e 744254 8e566a a66c80 bc8496 d09eac e0b8c2 eed2d8 f8e8ec ffffff ffffff ffffff ffffff ffffff"),
        "oc_window": (window(r), "04060c 0a0e18 101828 1c2a44 2a3e62 3a5480 4c6c9e 6286b8 7ca0ce 98b8e0 b4ceee cce0f8 e2eefc f4f8ff ffffff ffffff"),
        "oc_curtain": (curtain(r), "0c0406 1a080c 2a0c14 3c121c 501a26 642432 7a3040 904052 a85468 c07084 d890a0 ecb4c0 ffffff ffffff ffffff ffffff"),
        "oc_hole": (hole(r), BOARDS), "oc_door": (door(r), WOOD), "oc_door_bd": (door(r, True), WOOD), "oc_clock": (clock(), OAK), "oc_col": (swatch(), " ".join(SWATCH)),
        "oc_iron": (wood(r, 5.0), STONE), "oc_stone": (idx(6 + noise(r, 32, 32, 8) * 1.4 + noise(r, 32, 32, 4) * .8 - 3 * ((grid(32, 32)[0] % 16 == 0) | ((grid(32, 32)[1] + grid(32, 32)[0] // 16 * 9) % 16 == 0))), STONE),
        "oc_dark": (np.full((8, 8), 1), "000000 0a0810 " + "0a0810 " * 14), "oc_void": (np.full((8, 8), 1), "000000 " * 16),
    }
    skin = "120c10 1e1418 2c1e22 3e2c2e 5a4030 7a5a2c 9a7638 b8944a d4b468 b89a84 d0b8a4 e6d6c8 b4b0b0 f2ece2 fffaf0 ffffff"
    watch = [0] * 5 + [1] * 5 + [2] + [3] + [1] * 3 + [0]                             # asleep, awake, a glance either way, asleep
    moving = {"oc_flame": (6, [flame(k) for k in range(4)], "1a0838 2e1060 481c90 6430bc 8248e0 a066f4 bc88fc d4acff e6ccff f2e4ff fcf6ff ffffff ffffff ffffff ffffff ffffff"),
              "oc_candle": (6, [flame(k) for k in range(4)], "2a0c04 5a1e08 8e3a0c b85a14 dc7e20 f0a034 fcc054 ffd87c ffe8a8 fff4d0 fffcec ffffff ffffff ffffff ffffff ffffff"),
              "oc_static": (4, [static(k) for k in (0, 1, 2, 0, 1, 2, 1, 0, 2, 1, 0, 3)], "04060a 0c1420 182638 263a54 365070 48688c 5c80a6 7298be 8ab0d2 a4c6e2 bed8ee d6e8f8 ecf6ff ffffff ffffff ffffff")}
    for k in range(3):
        moving[f"oc_face{k}"] = (30 if k != 1 else 41, [portrait(k, e) for e in watch], skin)
    return solid, moving, lights()


CUTOUT = {"oc_mat", "oc_candle", "oc_runner", "oc_rug", "oc_window", "oc_curtain", "oc_hole", "oc_flame"}


def pack():
    solid, moving, soft_ = textures()
    texs, pals, defs, packed = [], [], [], {}

    def add(name, fmt, img, pal, frames=None, ticks=0):
        h, w = img.shape
        data = lambda a: (a[:, ::2] | a[:, 1::2] << 4).astype("uint8").tobytes() if fmt == 3 else a.astype("uint8").tobytes()  # noqa: E731
        t = dict(name=name, fmt=fmt, w=w, h=h, c0=int(name in CUTOUT and fmt == 3), data=data(img))
        texs.append(t)
        pals.append({"name": name, "colors": [nsbtx.bgr555(c) for c in pal], "pltt4": 0})
        if frames:
            keys, order = [], []
            for f in frames:
                k = data(f)
                if k not in keys:
                    keys.append(k)
                order.append(keys.index(k))
            packed[name] = order, ticks, nsbtx.build([dict(t, name=f"{name}.{i}", data=k) for i, k in enumerate(keys)], [])
        defs.append({"name": name, "texture": name, "palette": name, "size": [w, h], "repeat": [True, True],
                     "polygon_attr": {"lights": 0, "cull": "none", "fog": False, "polygon_id": 8 if fmt == 6 else 0}})

    for name, (img, pal) in solid.items():
        p = hexes(pal)
        add(name, 3, img, (p * 16)[:16] if len(p) < 16 else p)
    for name, (ticks, frames, pal) in moving.items():
        add(name, 3, frames[0], hexes(pal), frames, ticks)
    for name, frames in soft_.items():
        add(name, 6, frames[0][0], frames[0][1], [f[0] for f in frames] if len(frames) > 1 else None, 5)
    blob = nsbtx.build(texs, pals)
    decoded = nsbtx.parse(blob)
    used = sum(nsbtx.vram_usage(decoded))
    assert used <= 128 * 1024, used
    return blob, {d["name"]: d for d in defs}, packed
