"""The machinery inside Valley Windworks: the great turbine in its pit, and everything around it.

The room is a dark hangar after Skyla's gym in Black 2 -- corrugated steel, trusses, amber lamps, hazard stripes and
machinery seen through mesh floors -- but the machines are ours, so they're clean white and steel blue with amber and
violet accents. Every static piece draws on a baked kit.Piece around its own origin, front to +z, y 0 the floor, and
the inside builder places it with p.at(...). The great turbine is different: it's an animated map prop (590, animation
98), because baked map geometry can't turn.

  ~/.venvs/desmume/bin/python tools/valley_windworks/machines.py            # write the fan's files
  ~/.venvs/desmume/bin/python tools/valley_windworks/machines.py --check    # shipped files match this source
"""
from __future__ import annotations

import argparse
import math
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kit  # noqa: E402

PROP, ANIM, FRAMES = 590, 98, 480        # 480 frames at 60 a second: one turn every eight seconds
AMBER, VIOLET, SCREEN = (1.0, .62, .25), (.55, .35, 1.0), (.35, .68, 1.0)

# Ramps shift hue as they darken: steel goes blue-violet in shadow, paint goes blue, green goes teal. Index 14 and 15
# of a ramp are accents that share the palette, so a plate can carry its own amber rivets.
STEEL = "0a0b10 16181f 22252e 30343f 414754 555c6a 6b7382 848d9b 9fa7b3 bbc2cb d3d8de e6eaee f3f5f7 fafbfc e09a34 7a54e0"
DARK = "06070a 0e1016 181b24 232732 2f3441 3e4452 515866 67707f 808a99 9aa3b0 b8bfc9 d6dbe1 eaedf1 f6f8fa e09a34 7a54e0"
WHITE = "101625 1c2539 2a3650 3a4968 4e6084 66799e 8193b4 9dafc8 b7c5da cdd8e8 e0e7f2 eef2f8 f8fafc ffffff 5b9cc4 e09a34"
BLUE = "0a1020 12203c 1a3054 23406c 2e5286 3a649e 4878b2 5a8ec2 72a4d0 8fbade b0d0ea d0e4f4 e8f2fa f8fcff f0a03c 7a54e0"
GREEN = "071510 0e241b 163628 1e4834 275c42 327252 3f8862 4f9d74 66b489 82c79e a2d8b6 c2e8d0 e0f4e6 f2faf4 e09a34 22252e"
HAZARD = "0a0a10 14141e 1e1a24 2a241e 3a2c14 543c0e 73520c 946a0e b98412 d8a018 f0b828 fcc84a feda78 ffeeaa f8fafc 252b40"

_grid = lambda h, w: np.mgrid[:h, :w]  # noqa: E731
_q = lambda a, lo=1, hi=13: np.clip(np.round(a), lo, hi).astype(int)  # noqa: E731


def _noise(r, h, w, cell):
    """Soft noise that repeats without a seam."""
    y, x = _grid(h, w)
    g = r.uniform(-1, 1, (max(1, h // cell), max(1, w // cell)))
    i, j, v, u = y // cell % g.shape[0], x // cell % g.shape[1], y % cell / cell, x % cell / cell
    v, u = v * v * (3 - 2 * v), u * u * (3 - 2 * u)
    a, b, c = np.roll(g, -1, 0), np.roll(g, -1, 1), np.roll(np.roll(g, -1, 0), -1, 1)
    return (g[i, j] * (1 - u) + b[i, j] * u) * (1 - v) + (a[i, j] * (1 - u) + c[i, j] * u) * v


def _rivets(v, xs, ys, dark=1, hi=10):
    for y in ys:
        for x in xs:
            v[y % v.shape[0], x % v.shape[1]] = dark
            v[(y - 1) % v.shape[0], x % v.shape[1]] = hi


def _soft(alpha, shade=0):
    a = np.clip(np.round(np.asarray(alpha, float) * 31), 0, 31).astype(int)
    return (np.asarray(shade) if np.ndim(shade) else np.full(a.shape, shade)) + 8 * a


def _corrugated(r):
    """Two tiles by two of corrugated cladding: ribs, bay seams, rivets and rain stains running down them."""
    y, x = _grid(64, 64)
    v = np.choose(x % 16, [3.4, 4.0, 4.9, 6.0, 7.0, 7.8, 7.5, 6.7, 5.9, 5.3, 4.8, 4.4, 4.0, 3.7, 3.5, 3.2]) + _noise(r, 64, 64, 16) * .7 + _noise(r, 64, 64, 4) * .35
    v += np.choose((x // 32) % 2, [.35, -.35]) + np.choose((y // 32) % 2, [0, -.3])
    v = np.where(y % 32 == 0, 1, np.where(y % 32 == 1, 9.5, np.where(y % 32 == 2, v - 1.2, v)))
    v = np.where(x % 32 == 0, 1, np.where(x % 32 == 1, 8.5, v))
    for _ in range(14):                              # stains, always downwards from a seam
        c, t, n = r.randint(0, 64), int(r.choice([2, 34])), r.randint(8, 28)
        v[t:min(64, t + n), c:c + r.randint(1, 3)] -= r.uniform(.7, 1.6)
    _rivets(v, [4, 12, 20, 28, 36, 44, 52, 60], [5, 29, 37, 61])
    return _q(v, 1, 12)


def _plate(r, green=False):
    """Two tiles of floor plate. Steel gets diamond tread, the green deck gets the studs Skyla's platforms have."""
    y, x = _grid(64, 64)
    v = (5.8 if green else 4.3) + _noise(r, 64, 64, 16) * .8 + _noise(r, 64, 64, 4) * .4
    v += np.where(((x // 32) + (y // 32)) % 2, .45, -.45)
    if green:
        d = np.hypot((x + 4) % 8 - 3.5, (y + 4) % 8 - 3.5)
        v = np.where(d < 1.4, 8.2, np.where(d < 2.4, 7.0, np.where(d < 3.1, 4.2, v)))
    else:
        a, b = (x + y) % 12, (x - y) % 12
        v = np.where((a < 2) & (b > 3) & (b < 9), 6.4, np.where((b < 2) & (a > 3) & (a < 9), 5.6, v))
        for _ in range(20):                          # scuffs where things have been dragged
            c, t, n = r.randint(0, 56), r.randint(0, 64), r.randint(3, 9)
            v[t, c:c + n] += 2.2
    v = np.where((x % 32 == 0) | (y % 32 == 0), 1.4, np.where((x % 32 == 1) | (y % 32 == 1), 7.4, v))
    _rivets(v, [4, 28, 36, 60], [4, 28, 36, 60])
    return _q(v, 1, 12)


def _mesh():
    """Diamond mesh, cut out so the machinery below really shows through. Each bar keeps a bright spine."""
    y, x = _grid(32, 32)
    a, b = np.minimum((x + y) % 16, 16 - (x + y) % 16), np.minimum((x - y) % 16, 16 - (x - y) % 16)
    d = np.minimum(a, b)
    v = np.choose(np.clip(d, 0, 3), [9, 7, 3, 0])
    return np.where((a < 2) & (b < 2), 10, v)        # the crossings catch the light


def _hazard(r):
    y, x = _grid(32, 32)
    s = (x + y) % 16
    v = np.where(s < 8, 10.2, 1.8) + _noise(r, 32, 32, 4) * .7
    v = np.where((s == 0) | (s == 8), 5.5, np.where(s == 1, 12, v))
    for _ in range(26):                              # chipped paint
        v[r.randint(0, 32), r.randint(0, 32)] = 2
    return _q(v, 1, 13)


def _body(r):
    """Painted machine casing: big clean panels, a blue waistband, seams and fittings, nothing busy."""
    y, x = _grid(64, 64)
    v = 10.4 + _noise(r, 64, 64, 16) * .5 + np.where(y > 48, -1.4, 0) + np.where(y < 6, .8, 0)
    v = np.where((x % 32 == 0) | (y == 6) | (y == 48), 4.5, np.where((x % 32 == 1) | (y == 7) | (y == 49), 12.5, v))
    a = _q(v, 3, 13)
    a[40:46, :] = 14                                 # the steel-blue band every machine in the hall wears
    a[40, :] = 5
    a[46, :] = 12
    a[10:14, 4:12] = 15                              # a small amber data plate
    a[11:13, 5:11] = 6
    _rivets(a, [3, 29, 35, 61], [10, 36, 52, 61], dark=4, hi=13)
    for c in (16, 48):                               # recessed handles
        a[20:30, c - 1:c + 2] = 5
        a[20:30, c + 1] = 13
    return a


def _vent(r):
    y, x = _grid(32, 64)
    v = np.choose(y % 4, [1.2, 2.0, 6.5, 9.0]) + _noise(r, 32, 64, 8) * .4
    v = np.where(x % 21 == 0, 7.5, v)
    a = _q(v, 1, 11)
    a[:2], a[-2:], a[:, :2], a[:, -2:] = 9, 4, 8, 5
    return a


def _grille(r):
    """A round intake: dark well, radial spokes, rings, and a hub, on a white plate."""
    y, x = _grid(64, 64)
    d, t = np.hypot(x - 31.5, y - 31.5), np.arctan2(y - 31.5, x - 31.5)
    v = 10.6 + _noise(r, 64, 64, 16) * .5
    v = np.where(d < 29, 2.0 + 2.2 * np.cos(t * 3 + d * .16) ** 2, v)      # fan blades in the dark
    v = np.where(np.abs((d + 3) % 6 - 3) < .8, 8.5, v)
    v = np.where(np.abs(np.sin(t * 9)) < .10, 9.5, v)
    v = np.where((d >= 29) & (d < 31.5), 5.0, np.where(d < 6, 11.5, np.where(d < 8, 6.0, v)))
    a = _q(v, 1, 13)
    a[29:35, 29:35] = 14
    _rivets(a, [4, 59], [4, 59], dark=4, hi=13)
    return a


def _cabinet(r):
    y, x = _grid(64, 64)
    v = 8.6 + _noise(r, 64, 64, 16) * .5 - np.where(y > 52, 1.2, 0)
    v = np.where((x == 2) | (x == 31) | (x == 32) | (x == 61) | (y == 3) | (y == 58), 3.5, v)
    v = np.where((x == 3) | (x == 33) | (y == 4), 11.5, v)
    a = _q(v, 2, 13)
    for c in (7, 38):                                # vents, labels and a breaker on each door
        a[44:56:2, c:c + 19] = 3
        a[45:56:2, c:c + 19] = 7
        a[8:15, c:c + 13] = 5
        a[9:14, c + 1:c + 12] = 13
        a[10, c + 2:c + 9], a[12, c + 2:c + 7] = 6, 6
    a[19:27, 38:52] = 4
    a[20:26, 39:51] = 12
    a[22:24, 43:47] = 15                             # the amber breaker handle
    a[24:38, 28:30], a[24:38, 34:36] = 4, 4
    a[24:38, 30], a[24:38, 36] = 13, 13
    return a


def _shutter(r):
    y, x = _grid(64, 64)
    v = np.choose(y % 6, [1.4, 3.2, 7.2, 8.8, 7.0, 4.2]) + _noise(r, 64, 64, 16) * .6
    v = np.where(x % 32 == 0, v - 2.0, v)
    a = _q(v, 1, 12)
    for _ in range(16):
        c, t = r.randint(0, 58), r.randint(0, 64)
        a[t, c:c + r.randint(2, 7)] = 2
    _rivets(a, [5, 27, 37, 59], list(range(3, 64, 12)))
    return a


def _crate(r):
    y, x = _grid(64, 64)
    v = 6.4 + np.choose((y // 9) % 3, [-.6, .5, 0]) + _noise(r, 64, 64, 8) * .8 + .5 * np.sin(y * 1.7 + 2 * np.sin(x * .15))
    v = np.where(y % 9 == 8, 2.0, np.where(y % 9 == 0, 9.5, v))
    a = _q(v, 1, 12)
    a[:5], a[-5:], a[:, :5], a[:, -5:] = 14, 14, 14, 14     # steel-blue frame
    a[:2], a[:, :2] = 11, 11
    a[-2:], a[:, -2:] = 3, 3
    for i in range(58):                              # the diagonal brace
        a[5 + i, 5 + i:9 + i] = 14
    a[12:24, 38:58] = 13                             # shipping label
    a[14:16, 40:54], a[18, 40:50], a[21, 40:56:2] = 4, 4, 4
    _rivets(a, [7, 56], [7, 56], dark=2, hi=12)
    return a


def _pit_wall(r):
    """One bay of the pit: riveted plates, two pipes running round it, a conduit, and grime at the bottom."""
    y, x = _grid(64, 64)
    v = 4.6 + _noise(r, 64, 64, 16) * .8 + _noise(r, 64, 64, 4) * .35 - np.maximum(0, y - 44) * .09
    v = np.where((x % 32 == 0) | (y == 20) | (y == 44), 1.2, np.where((x % 32 == 1) | (y == 21) | (y == 45), 8.0, v))
    a = _q(v, 1, 11)
    for t, w, hi in ((10, 7, 10), (30, 5, 9)):       # pipes, shaded round
        for i in range(w):
            a[t + i] = int(round(2 + hi * math.sin(math.pi * (i + .5) / w) ** 1.4))
        a[t:t + w, 14:17], a[t:t + w, 46:49] = 3, 3         # flanges
        a[t:t + w, 17], a[t:t + w, 49] = 10, 10
    a[10:17, 14:17] = 14                             # one amber valve flange a bay
    a[:, 60:63] = 2
    a[:, 61] = 7                                     # conduit
    _rivets(a, [4, 28, 36, 57], [4, 24, 48, 61])
    return a


def _pit_floor(r):
    """The pit floor seen from above: rings of plate, a hazard ring, drains, and the socket the shaft turns in."""
    y, x = _grid(64, 64)
    d, t = np.hypot(x - 31.5, y - 31.5) / 32, np.arctan2(y - 31.5, x - 31.5)
    v = 4.6 + _noise(r, 64, 64, 16) * .38 - d * .7
    v = np.where(np.abs((d * 5) % 1) < .06, 1.2, np.where(np.abs(np.sin(t * 10)) < .045, 1.6, v))
    a = _q(v, 1, 10)
    a[(d > .90) & (d < .935)] = 9
    a[(d > .90) & (d < .935) & (np.sin(t * 20) > .55)] = 14
    a[d < .17] = 6
    a[d < .13] = 3
    a[d < .085] = 1
    for k in range(8):                               # drains between the blades
        c, s = 31.5 + 22 * math.cos(k * .785 + .4), 31.5 + 22 * math.sin(k * .785 + .4)
        a[np.hypot(x - c, y - s) < 1.9] = 1
        a[np.hypot(x - c, y - s) < 1.2] = 7
    return a


def _dial():
    """A gauge, a load bar and switches: the sort of panel you read at a glance from the catwalk."""
    y, x = _grid(32, 32)
    a = np.full((32, 32), 6)
    a[:2], a[-2:], a[:, :2], a[:, -2:] = 3, 3, 3, 3
    d = np.hypot(x - 10, y - 11)
    a[d < 8] = 3
    a[d < 7] = 13
    a[(d > 5.2) & (d < 7) & (x > 13) & (y < 11)] = 15       # the red end of the scale
    for i in range(7):
        a[11 - i, 10 + i // 2] = 1                           # the needle
    a[10:13, 9:12] = 2
    a[4:19, 21:25] = 2                                       # load bar
    a[9:18, 22:24] = 14
    a[4:7, 27:30] = 15
    for i, c in enumerate((4, 10, 16, 22)):
        a[23:28, c:c + 4] = (14, 11, 4, 14)[i]
    a[23:25, 4:26] = np.where(a[23:25, 4:26] > 5, a[23:25, 4:26], 3)
    return a

def _keys(r):
    """A desk surface: key banks, a trackball, and the big amber button nobody presses."""
    a = np.full((32, 64), 5)
    a[:2], a[-2:] = 3, 3
    for j in range(4):
        for i in range(11):
            a[5 + j * 6:9 + j * 6, 4 + i * 4:7 + i * 4] = 9 if (i * 4 + j) % 7 else 7
            a[5 + j * 6, 4 + i * 4:7 + i * 4] = 12
    y, x = _grid(32, 64)
    d = np.hypot(x - 55, y - 17)
    a[d < 7] = 3
    a[d < 5.5] = 14
    a[np.hypot(x - 53, y - 14) < 2] = 12
    a[4:9, 50:58] = 15
    a[26:29, 6:34] = 3
    return a


def _screen(k):
    """One frame of a control screen: a rotor diagram, a load trace that scrolls, and bars that breathe."""
    a = np.full((32, 64), 1)
    a[:2], a[-2:], a[:, :2], a[:, -2:] = 3, 3, 3, 3
    a[3, 4:22], a[3, 42:58] = 8, 6
    y, x = _grid(32, 64)
    d = np.hypot(x - 14, y - 17)
    a[np.abs(d - 10) < .8] = 5                       # the pit, drawn live
    for b in range(6):
        t = b * math.pi / 3 + k * .32
        for i in range(2, 20):
            a[int(17 + i * .5 * math.sin(t + i * .035)), int(14 + i * .5 * math.cos(t + i * .035))] = 11
    a[15:20, 12:17] = 9
    for i in range(30):                              # the load trace
        t = 9 + int(3.4 * math.sin((i + k * 4) * .45) + 1.4 * math.sin((i + k * 4) * 1.3))
        a[t:t + 2, 30 + i] = 12
    a[16, 29:61] = 4
    for i in range(7):
        h = 3 + int(4.5 * (1 + math.sin(k * 1.1 + i * .9)) / 2)
        a[28 - h:28, 31 + i * 4:34 + i * 4] = 14 if i == 5 else 7
    if k % 3 == 0:
        a[4:7, 56:59] = 15                           # something wants attention
    return a


def _lamp_face(k):
    y, x = _grid(32, 32)
    d = np.maximum(np.abs(x - 15.5), np.abs(y - 15.5))
    on = (13, 13, 9, 6)[k % 4]
    a = np.where(d > 14, 2, np.where(d > 12, 5, np.where(d > 8, on - 3, np.where(d > 4, on, min(15, on + 2)))))
    a[::6, :] = np.where(d[::6] <= 12, 4, a[::6])    # the grille over the glass
    return a


def _leds(k):
    a = np.full((32, 32), 2)
    for i in range(6):
        for j in range(3):
            lit = (i * 3 + j + k) % 5 != 0
            a[4 + j * 9:8 + j * 9, 3 + i * 5:6 + i * 5] = (11, 14, 8)[j] if lit else 4
    return a


def _cells():
    """Plain colours in a 4 by 4 grid, picked with box(cell=...): 0 amber, 1 dark amber, 2 violet, 3 blue, 4 teal,
    5 red, 6 white, 7 charcoal, 8 pale steel, 9 steel, 10 yellow, 11 green, 12 copper, 13 deep violet, 14 pale blue, 15 black."""
    a = np.zeros((32, 32), int)
    for i in range(16):
        a[i // 4 * 8:i // 4 * 8 + 8, i % 4 * 8:i % 4 * 8 + 8] = i
    return a


CELL_PAL = "de9c34 a86a18 8a5cff 2e5286 2a8a7a c03a3a eef2f8 1a1e2e a6b2c6 596584 f4d03a 357c5a b06a3a 2a1a50 b0d0ea 090a12"
SCREEN_PAL = "050a14 0a1626 12263c 1a3a54 226070 2a7a8a 34a0a0 3ec4b0 6ee0c8 a8f0dc d4fff0 f0b828 f6d86a 8a5cff c03a3a ffffff"
LAMP_PAL = "0a0806 181008 2a1c0a 402a0c 5c3c0e 7a500e 9a680e b98412 d8a018 f0b828 fcc84a feda78 ffeeaa fff6cc fffae0 ffffff"


def textures():
    """The static pieces' textures. Moving ones start ww_i, because the inside builder owns that group of the
    shared animation archive; everything else is ww_m."""
    r = np.random.RandomState(590)
    y, x = _grid(32, 32)
    ball = np.clip(1 - np.hypot(x - 15.5, y - 15.5) / 16, 0, 1)
    dark = _q(4.4 + _noise(r, 32, 32, 8) * .7 + np.where((x % 16 == 0) | (y % 16 == 0), -2.4, 0), 1, 10)
    _rivets(dark, [3, 13, 19, 29], [3, 13, 19, 29])
    blue = _q(7.6 + _noise(r, 32, 32, 8) * .6 + np.where(x % 16 == 0, -3.4, np.where(x % 16 == 1, 2.4, 0)), 2, 12)
    pipe = np.choose(np.clip((np.sin(np.pi * (y + .5) / 32) ** 1.2 * 9 + 2).astype(int), 1, 12), range(16))
    pipe = np.where((x % 16 < 2), 3, np.where(x % 16 == 2, 11, pipe))
    cable = _q(2.6 + 4.5 * np.sin(np.pi * (y + .5) / 32) ** 1.5, 1, 9)
    cable[:, 3] = 14                               # blue tape every so often, so a cable reads as a cable
    # glass: mostly clear, with two diagonal reflections and a brighter foot where the hall's lamps bounce
    gy, gx = _grid(32, 64)
    refl = np.exp(-((gx + gy * .8 - 18) / 5) ** 2) + .7 * np.exp(-((gx + gy * .8 - 52) / 3.5) ** 2)
    # the scorch where a generator was unbolted and taken: violet blotches, four holes, torn metal round two of them
    by, bx = _grid(64, 64)
    blot = np.clip(_noise(r, 64, 64, 8) * .55 + _noise(r, 64, 64, 16) * .45 + .75 - np.hypot(bx - 31.5, by - 31.5) / 30, 0, 1)
    shade = np.where(blot > .62, 2, np.where(blot > .38, 1, 3))
    alpha = blot * .88
    for c, s in ((15, 15), (49, 15), (15, 49), (49, 49)):
        d = np.hypot(bx - c, by - s)
        alpha = np.where(d < 8, np.maximum(alpha, .95), alpha)
        shade = np.where(d < 8, 2, np.where(d < 5.4, 4, shade))     # heat-tinted ring
        shade = np.where(d < 3.4, 0, shade)
        shade = np.where((d >= 3.4) & (d < 4.2) & (by < s), 5, shade)
    # drag marks: two grooves with scorched edges, wavering as the load swung
    dy, dx = _grid(64, 32)
    da, ds = np.zeros((64, 32)), np.zeros((64, 32), int)
    for c in (9, 23):
        w = c + 2.4 * np.sin(dy * .09 + c)
        d = np.abs(dx - w)
        da = np.maximum(da, np.clip(1 - d / 5, 0, 1) ** 1.3 * (.65 + .35 * _noise(r, 64, 32, 8)))
        ds = np.where(d < 1.0, 5, np.where(d < 3, 2, ds))            # bright metal in the groove itself
    da *= np.clip(dy / 6, 0, 1) * np.clip((63 - dy) / 10, 0, 1) + .12
    return {
        "ww_m_wall": kit.tex(_corrugated(r), STEEL),
        "ww_m_dark": kit.tex(dark, DARK),
        "ww_m_plate": kit.tex(_plate(r), STEEL),
        "ww_m_green": kit.tex(_plate(r, True), GREEN),
        "ww_m_mesh": kit.tex(_mesh(), STEEL, "cut"),
        "ww_m_hazard": kit.tex(_hazard(r), HAZARD),
        "ww_m_body": kit.tex(_body(r), WHITE),
        "ww_m_blue": kit.tex(blue, BLUE),
        "ww_m_vent": kit.tex(_vent(r), DARK),
        "ww_m_grille": kit.tex(_grille(r), WHITE),
        "ww_m_cab": kit.tex(_cabinet(r), WHITE),
        "ww_m_shutter": kit.tex(_shutter(r), STEEL),
        "ww_m_crate": kit.tex(_crate(r), "140d08 241810 362416 4a341e 5f4528 755734 8c6c42 a38254 ba9a6a d2b486 e8cea2 f6e4c4 fcf2dc ffffff 2e5286 f0a03c"),
        "ww_m_pit": kit.tex(_pit_wall(r), DARK),
        "ww_m_pitflo": kit.tex(_pit_floor(r), DARK),
        "ww_m_dial": kit.tex(_dial(), WHITE),
        "ww_m_keys": kit.tex(_keys(r), WHITE),
        "ww_m_col": kit.tex(_cells(), CELL_PAL),
        "ww_m_pipe": kit.tex(pipe, STEEL),
        "ww_m_cable": kit.tex(cable, DARK),
        "ww_m_glass": kit.tex(_soft(.16 + refl * .5 + np.maximum(0, gy - 24) * .012, np.where(refl > .45, 5, 2)),
                              "16263c 22405c 2e5a80 3f76a4 5c96c4 86bade b8d8f0 e2f0fa", "soft", lit=False),
        "ww_m_bolt": kit.tex(_soft(alpha, shade), "050308 140a24 2a1450 451f7a 6a34a8 9a8ab0 c8c0d8 f0ecf8", "soft", lit=False),
        "ww_m_drag": kit.tex(_soft(da, ds), "08060c 160c28 2c1660 451f7a 6a34a8 b8c0d4 e0e6f2 ffffff", "soft", lit=False),
        "ww_m_glow": kit.tex(_soft(ball ** 1.7 * .92, np.clip((ball ** 3 * 6).astype(int), 0, 7)),
                             "7a500e 9a680e d8a018 f0b828 fcc84a feda78 ffeeaa fff6cc", "soft", lit=False),
        "ww_m_vglow": kit.tex(_soft(ball ** 1.7 * .60, np.clip((ball ** 3 * 6).astype(int), 0, 7)),
                              "2a1450 451f7a 6a34a8 8a5cff a87fff c4a8ff e2d4ff f4eeff", "soft", lit=False),
        "ww_m_shade": kit.tex(_soft(np.clip(ball * 1.25, 0, 1) ** 1.2 * .62), "020308 " * 8, "soft", lit=False),
        "ww_i_screen": kit.tex(_screen(0), SCREEN_PAL, lit=False, frames=[_screen(k) for k in range(6)], ticks=9),
        "ww_i_lamp": kit.tex(_lamp_face(0), LAMP_PAL, lit=False, frames=[_lamp_face(k) for k in (0, 0, 1, 2, 3, 1)], ticks=14),
        "ww_i_leds": kit.tex(_leds(0), SCREEN_PAL, lit=False, frames=[_leds(k) for k in range(5)], ticks=7),
    }


def fan_textures():
    """The great turbine's own textures, for the inside builder's prop texture set. The blade is painted along its
    length (u runs root to tip, v across the chord), which is what lets the blue band and the amber leading edge
    follow the curve instead of fighting it."""
    r = np.random.RandomState(98)
    y, x = _grid(64, 64)
    v = 11.6 - np.abs(y - 26) * .07 + _noise(r, 64, 64, 16) * .45        # camber: bright along the spine
    v = np.where(y > 50, v - 2.2, v)
    v = np.where(x < 7, v - 1.6, v)
    a = _q(v, 4, 13)
    a[:, 44:54] = 14                                 # the light blue band
    a[:, 44], a[:, 53] = 5, 6
    a[:, 58:61] = 15                                 # amber tip stripe
    a[:2] = 15                                       # the leading edge, catching the pit lamps
    a[2] = 13
    a[-3:] = 5
    for c in (8, 20, 32, 44):                        # spar seams across the chord
        a[3:61, c] = 8
        a[3:61, c + 1] = 13
    a[26, 4:58] = 9                               # the spar line itself
    a[10:18, 3:11] = 8                               # root fairing plate and its bolts
    _rivets(a, [5, 9], [12, 16, 30, 46], dark=3, hi=13)
    for _ in range(18):                              # dust worked into the paint
        c, t = r.randint(4, 58), r.randint(6, 58)
        a[t, c:c + r.randint(2, 6)] -= 2
    hy, hx = _grid(32, 64)
    h = _q(10.6 + _noise(r, 32, 64, 16) * .5 + np.where(hx % 16 == 0, -4.5, np.where(hx % 16 == 1, 2.0, 0)), 3, 13)
    h[6:12] = 14                                     # blue waistband
    h[12:20:2, 3:13], h[12:20:2, 35:45] = 4, 4       # vents
    h[22:30] = np.where((hx[22:30] + hy[22:30]) % 12 < 6, 15, 2)      # warning stripes round the foot
    _rivets(h, [4, 12, 20, 28, 36, 44, 52, 60], [4, 20], dark=3, hi=13)
    cy, cx = _grid(32, 32)
    d, t = np.hypot(cx - 15.5, cy - 15.5) / 16, np.arctan2(cy - 15.5, cx - 15.5)
    cap = _q(12.4 - d * 3.2 + np.where(np.abs(np.sin(t * 6)) < .06, -3.0, 0), 3, 13)
    cap[(d > .78) & (d < .95) & (np.sin(t * 12) > 0)] = 15
    cap[(d > .78) & (d < .95) & (np.sin(t * 12) <= 0)] = 2
    cap[d < .30] = 14
    cap[d < .17] = 6
    cap[d < .09] = 15
    return {"ww_fan_blade": kit.tex(a, WHITE), "ww_fan_hub": kit.tex(h, WHITE), "ww_fan_cap": kit.tex(cap, WHITE),
            "ww_fan_col": kit.tex(_cells(), CELL_PAL)}


# ------------------------------------------------------------------------------------------------------------------ small parts
def _shadow(p, w, d, y=.014, x=0.0, z=.12):
    p.quad("ww_m_shade", (x - w / 2, y, z - d / 2), (x - w / 2, y, z + d / 2), (x + w / 2, y, z + d / 2), (x + w / 2, y, z - d / 2), n=(0, 1, 0))


def _glow(p, mat, x, y, z, w, h=None):
    """A halo leaned back towards the camera, so it reads as a ball of light from the field camera."""
    h = w if h is None else h
    p.quad(mat, (x - w / 2, y + h / 2, z - h * .30), (x - w / 2, y - h / 2, z + h * .30),
           (x + w / 2, y - h / 2, z + h * .30), (x + w / 2, y + h / 2, z - h * .30), n=(0, 0, 1))


def _face(p, mat, x, y, z, w, h, uv=((0, 0), (0, 1), (1, 1), (1, 0)), own=1.0):
    p.quad(mat, (x - w / 2, y + h, z), (x - w / 2, y, z), (x + w / 2, y, z), (x + w / 2, y + h, z), uv, (0, 0, 1), own=own)


def _cell_uv(c):
    return [((c % 4 + .5) / 4, (c // 4 + .5) / 4)] * 4


def _beam(p, mat, a, b, t=.10, own=1.3, rate=1.0, cell=None, caps=False):
    """A square bar from a to b, whatever direction that is. Trusses, rails, pipes and cables are all made of these."""
    a, b = tuple(float(v) for v in a), tuple(float(v) for v in b)
    d = [b[i] - a[i] for i in range(3)]
    ln = math.sqrt(sum(v * v for v in d)) or 1
    d = [v / ln for v in d]
    ref = (0, 1, 0) if abs(d[1]) < .8 else (1, 0, 0)
    cross = lambda u, v: (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])  # noqa: E731
    u = cross(d, ref)
    u = [v / (math.sqrt(sum(w * w for w in u)) or 1) for v in u]
    v = cross(u, d)
    corner = lambda q, s, w: tuple(q[i] + (u[i] * s + v[i] * w) * t / 2 for i in range(3))  # noqa: E731
    signs = ((1, 1), (1, -1), (-1, -1), (-1, 1))
    A, B = [corner(a, s, w) for s, w in signs], [corner(b, s, w) for s, w in signs]
    for i in range(4):
        j = (i + 1) % 4
        uv = _cell_uv(cell) if cell is not None else [(0, 0), (0, 1), (ln * rate, 1), (ln * rate, 0)]
        p.quad(mat, A[i], A[j], B[j], B[i], uv, own=own * (1.0, .62, .78, 1.25)[i])
    if caps:
        uv = _cell_uv(cell) if cell is not None else ((0, 0), (0, 1), (1, 1), (1, 0))
        p.quad(mat, B[3], B[2], B[1], B[0], uv, own=own)
        p.quad(mat, A[0], A[1], A[2], A[3], uv, own=own * .8)


def _lathe(p, mat, rings, n=16, repeat=4.0, own=1.3, cap=None, smooth=True):
    """A turned piece from [(radius, height, v)], bottom up. v is given per ring, so a painted band lands where
    the drawing wants it rather than where the profile's arc length puts it."""
    pt = lambda a, r, y: (math.sin(a) * r, y, math.cos(a) * r)  # noqa: E731
    for (r0, y0, v0), (r1, y1, v1) in zip(rings, rings[1:]):
        step = math.hypot(r1 - r0, y1 - y0) or 1
        up = (r0 - r1) / step
        k = lambda a: (math.sin(a) * (1 - up * up) ** .5, up, math.cos(a) * (1 - up * up) ** .5)  # noqa: E731
        for i in range(n):
            t, s = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
            ks = [k(t), k(t), k(s), k(s)] if smooth else k((t + s) / 2)
            p.quad(mat, pt(t, r1, y1), pt(t, r0, y0), pt(s, r0, y0), pt(s, r1, y1),
                   [(i * repeat / n, v1), (i * repeat / n, v0), ((i + 1) * repeat / n, v0), ((i + 1) * repeat / n, v1)], ks, own=own)
    if cap:
        _disc(p, cap, rings[-1][0], rings[-1][1], n, own)


def _disc(p, mat, r, y, n=16, own=1.3):
    pt = lambda a: (math.sin(a) * r, y, math.cos(a) * r)  # noqa: E731
    uv = lambda q: (.5 + q[0] * .5 / r, .5 + q[2] * .5 / r)  # noqa: E731
    for i in range(0, n, 2):
        e = [pt(2 * math.pi * (i + j) / n) for j in range(3)]
        p.quad(mat, (0, y, 0), *e, [(.5, .5)] + [uv(q) for q in e], (0, 1, 0), own=own)


def _ring(p, mat, r0, r1, y, n=20, own=1.3, repeat=10.0, v=(0, 1)):
    pt = lambda a, r: (math.sin(a) * r, y, math.cos(a) * r)  # noqa: E731
    for i in range(n):
        t, s = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        p.quad(mat, pt(t, r0), pt(t, r1), pt(s, r1), pt(s, r0),
               [(i * repeat / n, v[0]), (i * repeat / n, v[1]), ((i + 1) * repeat / n, v[1]), ((i + 1) * repeat / n, v[0])], (0, 1, 0), own=own)


def _points(points):
    """Points may be (x, z) on the floor or (x, y, z); both turn up in the inside builder's plans."""
    return [(float(q[0]), 0.0, float(q[1])) if len(q) == 2 else tuple(float(v) for v in q) for q in points]


def _lamp(p, x, y, z, s=.42, power=.85, reach=7.0, yaw=0, glow=1.7):
    """An amber lamp face with its halo and its light. yaw turns the face; the halo always leans at the camera."""
    with p.at(x, y, z, yaw=yaw):
        p.box("ww_m_dark", s * 1.18, s * 1.18, .10, -s * .59, 0, -.03, own=1.2)
        _face(p, "ww_i_lamp", 0, -s / 2, .025, s, s)
    _glow(p, "ww_m_glow", x, y, z + .10, glow * s * 2.4)
    if power:
        p.light(x, y, z + .3, AMBER, reach, power)


def _pipe_run(p, points, t=.13, own=1.35):
    pts = _points(points)
    for a, b in zip(pts, pts[1:]):
        _beam(p, "ww_m_pipe", a, b, t, own, rate=.8)
    for q in pts[1:-1]:
        with p.at(*q):
            p.box("ww_m_col", t * 1.5, t * 1.5, t * 1.5, -t * .75, cell=9, own=own)


# ------------------------------------------------------------------------------------------------------------------ the great turbine
BLADES = 6
# (radius, sweep back, half chord, height of the spine, pitch) -- broad, curved, and twisted, so the rotor reads as
# something that moves air even in a still picture. The tip sweeps back nearly two tiles from the root's line.
STATIONS = [(.95, 0.00, .46, .06, .34), (1.8, -.08, .80, .12, .42), (2.8, -.30, .99, .19, .40), (3.9, -.66, 1.00, .26, .32),
            (4.9, -1.10, .86, .32, .22), (5.8, -1.52, .56, .37, .13), (6.5, -1.90, .08, .40, .05)]


def _blade(p):
    """One blade, root at the origin and tip along +x, leading edge to +z. Cambered on top, flat underneath, with
    real thickness at both edges so it doesn't vanish where the catwalk looks along it."""
    top, bot = [], []
    for r, sweep, c, y, pitch in STATIONS:
        # z across the chord: trailing, spine, leading. The chord itself tips with the sweep, which is what
        # makes the blade look forged rather than cut out.
        row = []
        for f, lift in ((-1, 0.0), (-.15, .13), (1, 0.0)):
            row.append((r - f * c * .22, y + f * pitch + lift, sweep + f * c))
        top.append(row)
        bot.append([(q[0], q[1] - .13 - .05 * (1 - abs(q[2] - sweep) / max(c, .01)), q[2]) for q in row])
    u = [(r - STATIONS[0][0]) / (STATIONS[-1][0] - STATIONS[0][0]) for r, *_ in STATIONS]
    vs = (1.0, .42, 0.0)                              # v 0 is the leading edge, where the amber is painted
    for i in range(len(STATIONS) - 1):
        for j in range(2):
            p.quad("ww_fan_blade", top[i][j], top[i][j + 1], top[i + 1][j + 1], top[i + 1][j],
                   [(u[i], vs[j]), (u[i], vs[j + 1]), (u[i + 1], vs[j + 1]), (u[i + 1], vs[j])], own=1.15)
        p.quad("ww_fan_blade", bot[i][2], bot[i][0], bot[i + 1][0], bot[i + 1][2],
               [(u[i], 0), (u[i], 1), (u[i + 1], 1), (u[i + 1], 0)], own=.55)
        # leading edge in amber, trailing edge in shadow
        p.quad("ww_fan_blade", top[i][2], bot[i][2], bot[i + 1][2], top[i + 1][2],
               [(u[i], .01), (u[i], .05), (u[i + 1], .05), (u[i + 1], .01)], own=1.5)
        p.quad("ww_fan_blade", bot[i][0], top[i][0], top[i + 1][0], bot[i + 1][0],
               [(u[i], .97), (u[i], .93), (u[i + 1], .93), (u[i + 1], .97)], own=.7)
    i = len(STATIONS) - 1
    p.quad("ww_fan_blade", top[i][0], top[i][2], bot[i][2], bot[i][0], [(.97, 0), (.97, 1), (1, 1), (1, 0)], own=1.2)
    with p.at(1.28, .02, -.02, yaw=-6):               # the cuff the blade bolts into
        p.box("ww_fan_hub", .72, .52, .78, -.26, own=1.05)


def great_turbine(p):
    """The rotor lying flat in the pit: six broad blades, a hub with a cap, and the shaft going down to the socket.
    Origin at the centre of the rotor plane, so plan.FAN's height is where the blades turn."""
    for i in range(BLADES):
        with p.at(yaw=i * 360 / BLADES + 18):
            _blade(p)
    # shaft and collars, below the blades where the mesh floor sees them turning
    _lathe(p, "ww_fan_hub", [(.44, -2.75, 1.0), (.72, -2.02, .80), (.72, -1.78, .68), (.50, -1.02, .45), (.92, -.64, .20),
                             (.60, -.48, .08)], n=12, repeat=4, own=.95)
    # the hub barrel and its shoulder
    _lathe(p, "ww_fan_hub", [(.62, -.55, 1.0), (1.30, -.20, .82), (1.30, .40, .20), (.95, .72, .06), (.88, .84, .02)],
           n=16, repeat=4, own=1.18)
    _disc(p, "ww_fan_cap", .88, .84, 16, own=1.25)    # the painted cap, hazard ring and all

def fan_model():
    """Prop 590. Baked, with no point lights: the shading depends only on which way a face points up, so it stays
    honest while the rotor turns, and the amber comes from the paint rather than from a light that would orbit."""
    _, defs, _ = kit.pack(fan_textures())
    p = kit.Piece(defs, baked=True, ambient=(.44, .44, .45))
    great_turbine(p)
    return p.model("ww_fan", cx=-16, cz=-16), p.triangles()


def fan_animation():
    """Animation 98: one node turning about y, a rotation for every frame.

    The layout follows NNSi_G3dAnmCalcNsBca in libntrsystem and the stock files beside it (prop 439's is 025):
    a BCA0 with one JNT0, one dictionary entry, then the joint animation. Frame i holds the angle i/480 of a turn
    and the field wraps 480 back to 0, so the loop has no seam and no repeated frame. Rotations use the pivot form
    -- the y axis is pivot 4, with the sign bit that makes it a rotation rather than a reflection."""
    rot3, index = b"", b""
    for i in range(FRAMES):
        t = 2 * math.pi * i / FRAMES
        a, b = (max(-4096, min(4096, round(4096 * f(t)))) for f in (math.cos, math.sin))
        rot3 += struct.pack("<Hhh", 4 | 0x20, a, b)   # pivot 4, SIGN_REVC
        index += struct.pack("<H", 0x8000 | i)
    node = 24                                         # animation header, one offset, and padding to a word
    ofs_rot3 = node + 12                              # tag, rotation info, rotation offset
    ofs_index = ofs_rot3 + len(rot3)
    anm = b"J\0AC" + struct.pack("<HHIII", FRAMES, 1, 0, ofs_rot3, ofs_index)
    anm += struct.pack("<HH", node, 0)
    anm += struct.pack("<III", 0x02 | 0x200, FRAMES << 16, ofs_index)     # identity translation and scale, step 1
    anm += rot3 + index
    anm += b"\0" * (-len(anm) % 4)
    d = kit.nsbmd.dict_build(["ww_fan"], [struct.pack("<I", 8 + 40)])
    assert len(d) == 40, len(d)
    block = b"JNT0" + struct.pack("<I", 8 + len(d) + len(anm)) + d + anm
    return b"BCA0" + struct.pack("<HHIHHI", 0xFEFF, 1, 20 + len(block), 16, 1, 20) + block


# ------------------------------------------------------------------------------------------------------------------ floors and structure
def _top(p, mat, x0, z0, x1, z1, y, rate=.5, own=1.25, cell=None):
    uv = _cell_uv(cell) if cell is not None else [(x0 * rate, z0 * rate), (x0 * rate, z1 * rate), (x1 * rate, z1 * rate), (x1 * rate, z0 * rate)]
    div = (1, 1) if cell is not None else (max(1, round((x1 - x0) / 1.6)), max(1, round((z1 - z0) / 1.6)))
    p.quad(mat, (x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0), uv, (0, 1, 0), div, own)


def _fascia(p, x0, z0, x1, z1, y, d=.24, mat="ww_m_dark", own=1.1):
    for a, b, c, e, n, ln in (((x0, y, z1), (x0, y - d, z1), (x1, y - d, z1), (x1, y, z1), (0, 0, 1), x1 - x0),
                              ((x1, y, z0), (x1, y - d, z0), (x0, y - d, z0), (x0, y, z0), (0, 0, -1), x1 - x0),
                              ((x1, y, z1), (x1, y - d, z1), (x1, y - d, z0), (x1, y, z0), (1, 0, 0), z1 - z0),
                              ((x0, y, z0), (x0, y - d, z0), (x0, y - d, z1), (x0, y, z1), (-1, 0, 0), z1 - z0)):
        p.quad(mat, a, b, c, e, [(0, 0), (0, d), (ln * .5, d), (ln * .5, 0)], n, (max(1, round(ln / 2)), 1), own)


def _edge_line(p, x0, z0, x1, z1, y, w=.065, cell=0):
    """The thin amber line Skyla's decks are outlined with. It's geometry, so it stays crisp at any distance."""
    for a, b, c, d in ((x0, z0, x1, z0 + w), (x0, z1 - w, x1, z1), (x0, z0, x0 + w, z1), (x1 - w, z0, x1, z1)):
        _top(p, "ww_m_col", a, b, c, d, y + .012, own=1.15, cell=cell)


def floor_mesh(p, x0, z0, x1, z1, y=0.0):
    """See-through diamond mesh on girders, with the amber edge. The girders matter: they're what the eye
    measures the depth of the pit against."""
    _top(p, "ww_m_mesh", x0, z0, x1, z1, y, rate=.92, own=1.4)
    _edge_line(p, x0, z0, x1, z1, y)
    _fascia(p, x0, z0, x1, z1, y, .20, own=.95)
    w, d = x1 - x0, z1 - z0
    n = max(1, min(4, round((d if w >= d else w) / 2.5)))
    for i in range(n + 1):                           # girders under the mesh, along the longer way
        t = i / n
        a, b = ((x0 + .1, y - .34, z0 + d * t), (x1 - .1, y - .34, z0 + d * t)) if w >= d else \
            ((x0 + w * t, y - .34, z0 + .1), (x0 + w * t, y - .34, z1 - .1))
        _beam(p, "ww_m_dark", a, b, .17, own=.95, rate=.5)


def floor_plate(p, x0, z0, x1, z1, y=0.0, kind="steel"):
    """Solid floor: "steel" (or "plate"), "green" for the studded decks, "hazard" where something heavy moves."""
    mat, rate, own = {"steel": ("ww_m_plate", .5, 1.3), "plate": ("ww_m_plate", .5, 1.3),
                      "green": ("ww_m_green", .5, 1.35), "hazard": ("ww_m_hazard", .8, 1.2)}[kind]
    _top(p, mat, x0, z0, x1, z1, y, rate=rate, own=own)
    if kind != "hazard":
        _edge_line(p, x0, z0, x1, z1, y, .07, cell=0 if kind == "green" else 9)
    _fascia(p, x0, z0, x1, z1, y, .26, mat="ww_m_hazard" if kind == "hazard" else "ww_m_dark")
    if max(x1 - x0, z1 - z0) > 3.5:                  # a girder under the middle of anything that's a real deck
        a, b = ((x0 + .1, y - .42, (z0 + z1) / 2), (x1 - .1, y - .42, (z0 + z1) / 2)) if x1 - x0 >= z1 - z0 else \
            (((x0 + x1) / 2, y - .42, z0 + .1), ((x0 + x1) / 2, y - .42, z1 - .1))
        _beam(p, "ww_m_dark", a, b, .20, own=.9, rate=.5)


def pit_wall(p, r=7.5, depth=6.0):
    """The round pit. y 0 is the rim at the working level and the floor's at -depth, with ring lamps, a pipe
    running round it, and the socket in the middle. The lamps light the catwalks from below."""
    n = 20
    _disc(p, "ww_m_pitflo", r, -depth, n, own=1.35)
    pt = lambda a, q, y: (math.sin(a) * q, y, math.cos(a) * q)  # noqa: E731
    for y0, y1, v0, v1 in ((0, -depth / 2, 0, .5), (-depth / 2, -depth, .5, 1.0)):
        for i in range(n):
            t, s = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
            p.quad("ww_m_pit", pt(s, r, y0), pt(s, r, y1), pt(t, r, y1), pt(t, r, y0),
                   [((i + 1) / 2, v0), ((i + 1) / 2, v1), (i / 2, v1), (i / 2, v0)], own=1.3)
    for i in range(n):                               # the pipe, standing off the wall
        t, s = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        y = -depth * .58
        p.quad("ww_m_pipe", pt(s, r - .16, y + .14), pt(s, r - .16, y - .14), pt(t, r - .16, y - .14), pt(t, r - .16, y + .14),
               [((i + 1) * .8, 0), ((i + 1) * .8, 1), (i * .8, 1), (i * .8, 0)], own=1.45)
    _ring(p, "ww_m_hazard", r - .05, r + .46, .02, n, own=1.1, repeat=36)
    with p.at(y=-depth):
        _lathe(p, "ww_m_blue", [(1.05, 0, 1), (.80, .58, 0)], n=12, repeat=4, own=1.25, cap="ww_m_dark")
    for i in range(8):
        a = 2 * math.pi * (i + .5) / 8
        q = pt(a, r - .10, -1.25)
        with p.at(*q, yaw=math.degrees(a) + 180):
            _face(p, "ww_i_lamp", 0, -.26, 0, .52, .52)
        _glow(p, "ww_m_glow", *pt(a, r - .55, -1.25), 1.9)
        p.light(*pt(a, r - .8, -1.1), AMBER, 7.5, .62)


def wall_panel(p, w, h):
    """Corrugated cladding with real ribs and girts, centred on the origin and facing +z. Call it in bays of
    four to eight tiles; the ribs fall every two, so bays line up with each other."""
    n = max(1, round(w / 1.5))
    p.quad("ww_m_wall", (-w / 2, h, 0), (-w / 2, 0, 0), (w / 2, 0, 0), (w / 2, h, 0),
           [(0, 0), (0, h / 2), (w / 2, h / 2), (w / 2, 0)], (0, 0, 1), (n, max(1, round(h / 1.6))), 1.62)
    ribs = max(1, round(w / 2))
    for i in range(ribs + 1):
        x = -w / 2 + w * i / ribs
        p.box("ww_m_dark", .20, h, .20, 0, x, .08, own=1.25)
        p.box("ww_m_col", .05, h, .05, 0, x - .11, .16, cell=8, own=1.3)      # the lit edge of the rib
    for y in (h * .34, h * .68):
        _beam(p, "ww_m_dark", (-w / 2, y, .17), (w / 2, y, .17), .13, own=1.15, rate=.5)
    p.box("ww_m_dark", w + .1, .22, .34, h, 0, .05, own=1.2)                  # eaves
    p.box("ww_m_dark", w, .55, .14, 0, 0, .07, own=.95)                       # kick plate, scuffed dark
    _beam(p, "ww_m_col", (-w / 2, .58, .15), (w / 2, .58, .15), .06, own=1.0, cell=0)


def truss(p, a, b):
    """A lattice truss from a to b, hanging below the line between them. Horizontal ones carry the roof;
    diagonal ones brace the walls the way Skyla's do."""
    a, b = tuple(float(v) for v in a), tuple(float(v) for v in b)
    d = [b[i] - a[i] for i in range(3)]
    ln = math.sqrt(sum(v * v for v in d)) or 1
    d = [v / ln for v in d]
    off = [0 - d[0] * -d[1], -1 - d[1] * -d[1], 0 - d[2] * -d[1]]
    if math.sqrt(sum(v * v for v in off)) < .2:
        off = [1.0, 0, 0]
    off = [v / math.sqrt(sum(w * w for w in off)) * min(.62, .16 + ln * .07) for v in off]
    at = lambda t, f=0: tuple(a[i] + (b[i] - a[i]) * t + off[i] * f for i in range(3))  # noqa: E731
    _beam(p, "ww_m_dark", at(0), at(1), .14, own=1.35, rate=.5)
    _beam(p, "ww_m_dark", at(0, 1), at(1, 1), .13, own=1.2, rate=.5)
    n = max(2, min(10, round(ln / 1.25)))
    for i in range(n):
        _beam(p, "ww_m_col", at(i / n), at((i + 1) / n, 1), .07, own=1.25, cell=9)
        if i % 2 == 0:
            _beam(p, "ww_m_col", at((i + 1) / n), at(i / n, 1), .06, own=1.1, cell=7)
    for i in range(n + 1):
        _beam(p, "ww_m_col", at(i / n), at(i / n, 1), .07, own=1.2, cell=9)
    for q in (at(0, .5), at(1, .5)):                 # joint plates with an amber bolt circle
        with p.at(*q):
            p.box("ww_m_dark", .42, .62, .30, -.31, own=1.25)
            p.box("ww_m_col", .14, .14, .34, -.07, cell=0, own=1.1)


def gantry_lamp(p, h=3.4):
    """A lamp on a gantry post, arm over +z. This is most of the light in the hall, so it carries a real one."""
    _shadow(p, 1.1, 1.1)
    p.box("ww_m_dark", .62, .16, .62, 0, own=1.1)
    p.box("ww_m_blue", .17, h, .17, .12, 0, 0, own=1.3)
    for y in (h * .38, h * .72):
        p.box("ww_m_col", .24, .10, .24, y, cell=9, own=1.2)
    _beam(p, "ww_m_dark", (0, h + .10, -.1), (0, h + .10, 1.15), .12, own=1.3, rate=.5)
    _beam(p, "ww_m_col", (0, h - .75, 0), (0, h + .08, 1.0), .06, own=1.2, cell=9)
    _beam(p, "ww_m_col", (-.55, .12, -.3), (0, .85, 0), .07, own=1.1, cell=9)
    _beam(p, "ww_m_col", (.55, .12, -.3), (0, .85, 0), .07, own=1.1, cell=9)
    cable(p, [(0, h + .16, 1.1), (.06, h - .5, .35), (.12, h * .5, .12), (.14, .3, .14)], t=.045, sag=0)
    with p.at(0, h - .18, 1.08, pitch=18):           # the head, a floodlight tipped at the deck
        p.box("ww_m_dark", .78, .62, .24, -.31, 0, 0, own=1.25)
        p.box("ww_m_col", .84, .68, .07, -.34, 0, .10, cell=0, own=1.0)
        _face(p, "ww_i_lamp", 0, -.27, .15, .64, .54)
    _glow(p, "ww_m_glow", 0, h - .30, 1.45, 2.4)
    p.light(0, h - .3, 1.4, AMBER, 9.0, 1.05)

def railing(p, points):
    """Catwalk railing along points ((x, z) on the floor, or (x, y, z) where the deck climbs): amber handrail,
    a mid rail, and a kick plate, because nobody wants a dropped wrench in the rotor."""
    pts = _points(points)
    for a, b in zip(pts, pts[1:]):
        ln = math.dist(a, b)
        n = max(1, round(ln / 1.6))
        for i in range(n + 1):
            q = tuple(a[j] + (b[j] - a[j]) * i / n for j in range(3))
            if i == n and b is not pts[-1]:
                continue
            with p.at(*q):
                p.box("ww_m_dark", .09, .98, .09, 0, own=1.3)
        for dy, t, mat, cell, own in ((.98, .075, "ww_m_col", 0, .92), (.56, .055, "ww_m_col", 8, 1.25), (.16, .05, "ww_m_col", 9, 1.1)):
            _beam(p, mat, (a[0], a[1] + dy, a[2]), (b[0], b[1] + dy, b[2]), t, own=own, cell=cell)
        for u, v in ((a, b), (b, a)):
            p.quad("ww_m_dark", (u[0], u[1] + .17, u[2]), (u[0], u[1] + .02, u[2]), (v[0], v[1] + .02, v[2]), (v[0], v[1] + .17, v[2]),
                   [(0, 0), (0, .15), (ln * .5, .15), (ln * .5, 0)], own=1.05)


def steps(p, x0, x1, z0, z1, high, low, rails=True):
    """Open steel steps, high at z0 and low at z1: mesh treads with amber nosings, stringers, and handrails.
    You can see the pit through them, which is the point."""
    n = max(3, round(abs(high - low) * 3))
    run, rise = (z1 - z0) / n, (high - low) / n
    for i in range(n):
        y, z = low + rise * (i + 1), z1 - i * run
        _top(p, "ww_m_mesh", x0 + .06, z - run, x1 - .06, z + .07, y, rate=.92, own=1.5)
        _top(p, "ww_m_col", x0 + .06, z + .01, x1 - .06, z + .09, y + .012, own=1.15, cell=0)
        p.quad("ww_m_dark", (x0 + .06, y, z + .07), (x0 + .06, y - .13, z + .07), (x1 - .06, y - .13, z + .07), (x1 - .06, y, z + .07),
               [(0, 0), (0, .13), ((x1 - x0) * .5, .13), ((x1 - x0) * .5, 0)], (0, 0, 1), own=1.0)
    for x in (x0 + .05, x1 - .05):
        _beam(p, "ww_m_dark", (x, low + .02, z1 + .12), (x, high + .02, z0 - .05), .15, own=1.2, rate=.5)
        _beam(p, "ww_m_dark", (x, low - .55, z1 + .12), (x, high - .55, z0 - .05), .11, own=1.0, rate=.5)
        if rails:
            railing(p, [(x, low, z1 + .15), (x, high, z0 - .02)])


# ------------------------------------------------------------------------------------------------------------------ machines
def generator(p):
    """The machine that's still warm, about two by two. Clean casing and a round intake, but the seams glow
    faintly violet and somebody has left a cable trailing out of it."""
    _shadow(p, 2.7, 2.7)
    p.box("ww_m_dark", 2.15, .16, 2.0, 0, own=1.05)                       # skid
    p.box("ww_m_body", 1.95, 1.42, 1.72, .28, own=1.75)
    p.box("ww_m_blue", 1.70, .20, 1.46, 1.70, own=1.55)                   # shoulder
    p.box("ww_m_body", 1.34, .30, 1.10, 1.90, 0, -.08, top="ww_m_vent", own=1.7)
    _face(p, "ww_m_grille", -.34, .44, .875, 1.18, 1.18, own=1.8)
    _face(p, "ww_m_dial", .66, 1.02, .875, .52, .52, own=1.7)
    _face(p, "ww_m_vent", .66, .46, .875, .56, .42, own=1.4)
    for s in (-1, 1):                                # side vents and lifting eyes
        with p.at(s * .99, 0, -.1, yaw=s * 90):
            _face(p, "ww_m_vent", 0, .62, 0, 1.15, .72, own=1.35)
        p.box("ww_m_col", .08, .28, .20, 2.12, s * .52, -.08, cell=9, own=1.3)
    with p.at(.62, 2.16, -.42):                      # exhaust stack
        _lathe(p, "ww_m_pipe", [(.17, 0, 1), (.15, .46, .3), (.20, .60, 0)], n=8, repeat=2, own=1.4)
    _pipe_run(p, [(-.75, 2.05, -.55), (-.75, 2.28, -.55), (.30, 2.28, -.55), (.30, 2.05, -.55)], .11)
    _pipe_run(p, [(-1.0, .5, .55), (-1.18, .5, .55), (-1.18, .12, .55)], .12)
    _lamp(p, .86, 2.02, .72, .20, power=.3, reach=3.5, glow=1.1)
    # the warmth: violet along the casing seam and out of the intake, kept faint
    p.box("ww_m_col", 1.97, .045, 1.74, .34, cell=2, own=1.2)
    _glow(p, "ww_m_vglow", -.34, 1.0, 1.02, 1.55)
    _glow(p, "ww_m_vglow", 0, .22, 1.05, 2.0, .8)
    p.light(0, .8, 1.3, VIOLET, 4.5, .42)
    cable(p, [(.95, .55, .7), (1.35, .10, .95), (1.75, .05, .65), (2.0, .05, 1.05)], t=.07, sag=0)


def turbine_unit(p):
    """An upright generator set: a white barrel on a plinth, its cabinet, and the pipes that tie it to the pit."""
    _shadow(p, 2.9, 2.5)
    p.box("ww_m_dark", 2.3, .18, 1.9, 0, own=1.05)
    _edge_line(p, -1.15, -.95, 1.15, .95, .18, .07, cell=0)
    with p.at(-.28, .18, -.05):
        _lathe(p, "ww_m_body", [(.84, 0, 1), (.76, .42, .82), (.76, 2.18, .16), (.30, 2.66, 0)], n=12, repeat=4, own=1.75)
        _lathe(p, "ww_m_blue", [(.79, 1.55, 1), (.79, 1.82, 0)], n=12, repeat=4, own=1.6)     # waistband, proud of the barrel
        p.box("ww_m_col", .20, .34, .20, 2.62, cell=9, own=1.3)
    _face(p, "ww_m_dial", -.28, 1.02, .74, .58, .58, own=1.7)
    p.box("ww_m_body", .78, 1.55, .62, .18, .82, -.18, front="ww_m_cab", own=1.65)
    _face(p, "ww_i_leds", .82, 1.42, .145, .52, .20)
    p.box("ww_m_dark", .86, .10, .70, 1.73, .82, -.18, own=1.2)
    _pipe_run(p, [(.35, 2.25, -.35), (.82, 2.25, -.35), (.82, 1.85, -.35)], .12)
    _pipe_run(p, [(-1.02, .75, .35), (-1.25, .75, .35), (-1.25, .10, .35)], .14)
    _pipe_run(p, [(.45, .55, .45), (.72, .55, .45), (.72, .10, .45)], .10)
    _lamp(p, .82, 2.05, .18, .20, power=.35, reach=4.0, glow=1.1)


def console(p, w=2.6):
    """A control desk: sloped switches, a bank of live screens, and blue light spilling out from under it."""
    _shadow(p, w + .7, 1.9, z=.25)
    p.box("ww_m_dark", w, .14, 1.05, 0, 0, .02, own=1.05)
    p.box("ww_m_blue", w - .12, .72, .92, .14, 0, -.02, own=1.45)
    p.box("ww_m_body", w, .12, .30, .80, 0, .42, own=1.7)                 # the wrist rest
    p.quad("ww_m_keys", (-w / 2 + .08, 1.16, -.18), (-w / 2 + .08, .88, .40), (w / 2 - .08, .88, .40), (w / 2 - .08, 1.16, -.18),
           [(0, 0), (0, 1), (max(1, round(w / 1.6)), 1), (max(1, round(w / 1.6)), 0)], own=1.6)
    for s in (-1, 1):                                # cheeks, so the desk has a profile from the side
        x = s * w / 2
        p.quad("ww_m_body", (x, 1.82, -.42), (x, 0, -.42), (x, 0, .58), (x, .92, .58),
               [(0, 0), (0, 1), (.6, 1), (.6, .4)], (s, 0, 0), own=1.55)
    with p.at(0, 1.12, -.30, pitch=-10):             # the screen bank, tipped back a little
        p.box("ww_m_dark", w - .06, .86, .14, 0, 0, 0, own=1.25)
        n = 2 if w < 2.7 else 3
        for i in range(n):
            x = (i - (n - 1) / 2) * (w - .3) / n
            sw = (w - .3) / n - .12
            _face(p, "ww_i_screen", x, .10, .085, sw, .66,
                  uv=((1, 0), (1, 1), (0, 1), (0, 0)) if i % 2 else ((0, 0), (0, 1), (1, 1), (1, 0)))
        p.box("ww_m_col", w - .06, .06, .18, .86, cell=0, own=1.0)
    # the back, because half the time the camera sees the desk from the hall: vents, a cable tray, a data plate
    p.quad("ww_m_vent", (w / 2 - .15, .78, -.495), (w / 2 - .15, .22, -.495), (-w / 2 + .15, .22, -.495), (-w / 2 + .15, .78, -.495),
           [(0, 0), (0, 1), (w * .7, 1), (w * .7, 0)], (0, 0, -1), own=1.35)
    p.box("ww_m_dark", w - .2, .10, .12, .84, 0, -.48, own=1.15)
    p.quad("ww_m_blue", (w / 2 - .2, 1.88, -.475), (w / 2 - .2, 1.24, -.415), (-w / 2 + .2, 1.24, -.415), (-w / 2 + .2, 1.88, -.475),
           [(0, 0), (0, 1), (w * .5, 1), (w * .5, 0)], own=1.4)
    _lamp(p, w / 2 - .12, 2.22, -.30, .16, power=0, glow=.9)
    p.box("ww_m_col", w - .3, .05, .06, .16, 0, .47, cell=2, own=1.2)     # violet strip under the desk
    _glow(p, "ww_m_vglow", 0, .30, .75, w * .9, .9)
    p.light(0, 1.5, .7, SCREEN, 5.5, .75)
    cable(p, [(-w / 2 + .2, .3, -.45), (-w / 2 - .15, .06, -.6), (-w / 2 - .5, .05, -.25)], t=.06, sag=0)


def cabinet(p):
    """A tall switch cabinet with its LEDs, conduit going up out of the top, and a vent."""
    _shadow(p, 1.7, 1.3)
    p.box("ww_m_dark", 1.24, .12, .66, 0, own=1.05)
    p.box("ww_m_body", 1.16, 2.25, .60, .12, front="ww_m_cab", own=1.68)
    p.box("ww_m_dark", 1.28, .13, .72, 2.37, own=1.2)
    _face(p, "ww_i_leds", -.30, 2.02, .315, .46, .24)
    _lamp(p, .42, 2.14, .32, .15, power=.22, reach=3.0, glow=.85)
    with p.at(.59, 0, -.05, yaw=90):
        _face(p, "ww_m_vent", 0, .35, 0, .48, .9, own=1.3)
    _pipe_run(p, [(-.35, 2.5, -.15), (-.35, 3.15, -.15), (-.35, 3.15, -.75)], .09)
    _pipe_run(p, [(.30, 2.5, -.15), (.30, 2.95, -.15), (.30, 2.95, -.75)], .07)
    cable(p, [(.5, .35, .3), (.85, .06, .55), (1.15, .05, .3)], t=.06, sag=0)


def window_wall(p, w, h):
    """The control room's glass front: a sill you can lean on, mullions, and glass that catches the hall's lamps.
    The glass is soft, so the pit really is visible through it from either side."""
    sill = min(.85, h * .28)
    p.box("ww_m_blue", w, sill, .30, 0, 0, 0, own=1.5)
    p.box("ww_m_dark", w + .12, .10, .44, sill, 0, .02, own=1.25)
    p.box("ww_m_col", w + .12, .05, .46, sill + .10, 0, .02, cell=0, own=1.0)
    p.box("ww_m_dark", w + .1, .30, .36, h - .30, 0, 0, own=1.2)
    p.box("ww_m_blue", w, .14, .26, h, 0, 0, own=1.4)
    top = h - .30
    p.quad("ww_m_glass", (-w / 2, top, 0), (-w / 2, sill + .15, 0), (w / 2, sill + .15, 0), (w / 2, top, 0),
           [(0, 0), (0, 1), (w / 3, 1), (w / 3, 0)], (0, 0, 1), (max(1, round(w / 2)), 1))
    n = max(1, round(w / 1.6))
    for i in range(n + 1):
        x = -w / 2 + w * i / n
        p.box("ww_m_dark", .13, top - sill, .16, sill, x, 0, own=1.3)
        p.box("ww_m_col", .04, top - sill, .05, sill, x - .08, .07, cell=8, own=1.3)
    _beam(p, "ww_m_dark", (-w / 2, (top + sill) / 2 + .35, .06), (w / 2, (top + sill) / 2 + .35, .06), .08, own=1.2, rate=.5)
    if w > 2.5:
        _face(p, "ww_m_dial", -w / 2 + .55, .12, .165, .5, .5, own=1.6)


def loading_shutter(p, w, h):
    """A roller loading door with hazard stripes, guides, and the drum it rolls up into."""
    p.quad("ww_m_shutter", (-w / 2, h, 0), (-w / 2, .18, 0), (w / 2, .18, 0), (w / 2, h, 0),
           [(0, 0), (0, (h - .18) / 2), (w / 2, (h - .18) / 2), (w / 2, 0)], (0, 0, 1),
           (max(1, round(w / 1.6)), max(1, round(h / 1.6))), 1.42)
    p.box("ww_m_hazard", w, .30, .12, 0, 0, .05, own=1.25)                # the bottom bar
    for s in (-1, 1):
        p.box("ww_m_dark", .24, h + .35, .30, 0, s * (w / 2 + .10), .06, own=1.2)
        p.box("ww_m_hazard", .20, .95, .34, 0, s * (w / 2 + .10), .08, own=1.2)
        p.box("ww_m_col", .10, .34, .40, 1.05, s * (w / 2 + .10), .10, cell=9, own=1.2)
    p.box("ww_m_blue", w + .55, .52, .55, h + .05, 0, .10, own=1.45)       # the drum housing
    p.box("ww_m_dark", w + .65, .10, .65, h + .57, 0, .10, own=1.2)
    _lamp(p, 0, h + .32, .42, .22, power=.55, reach=6.0, glow=1.3)
    _face(p, "ww_m_dial", w / 2 + .10, 1.45, .22, .34, .34, own=1.6)
    _pipe_run(p, [(w / 2 + .10, h + .3, -.05), (w / 2 + .28, h + .3, -.05), (w / 2 + .28, 1.8, -.05)], .07)
    p.quad("ww_m_shade", (-w / 2, .016, .1), (-w / 2, .016, 1.1), (w / 2, .016, 1.1), (w / 2, .016, .1),
           [(.5, .5), (.5, .98), (.5, .98), (.5, .5)], (0, 1, 0))


def bolt_holes(p):
    """Where a generator stood: four bolt holes in a square, violet scorch, and bolts bent over by whatever took
    it. The footprint's about two tiles, the size of generator()."""
    _top(p, "ww_m_plate", -1.08, -1.0, 1.08, 1.0, .012, rate=.5, own=1.05)     # the cleaner plate it sat on
    p.quad("ww_m_bolt", (-1.35, .026, -1.35), (-1.35, .026, 1.35), (1.35, .026, 1.35), (1.35, .026, -1.35), n=(0, 1, 0), div=(2, 2))
    _edge_line(p, -1.08, -1.0, 1.08, 1.0, .012, .05, cell=9)
    for i, (x, z) in enumerate(((-.72, -.72), (.72, -.72), (-.72, .72), (.72, .72))):
        if i in (0, 3):                              # two bolts snapped off flush, two bent flat
            _beam(p, "ww_m_col", (x, .03, z), (x + .10, .22, z + .16), .07, own=1.3, cell=8, caps=True)
            with p.at(x + .12, .20, z + .19, yaw=30 * i):
                p.box("ww_m_col", .15, .09, .15, 0, cell=9, own=1.3)
        with p.at(x * 1.18, .02, z * .82, yaw=40 * i + 15):                # washers nobody picked up
            p.box("ww_m_col", .20, .035, .20, 0, cell=8, own=1.2)
    with p.at(.95, .03, -.35, yaw=-24, roll=7):       # a torn corner of plate
        p.box("ww_m_plate", .62, .045, .44, 0, own=1.3)
    _glow(p, "ww_m_vglow", 0, .18, .3, 1.9, .7)
    p.light(0, .5, .3, VIOLET, 3.5, .30)


def drag_marks(p, length=4.0):
    """Grooves dragged across the floor, running +z from the origin, with bright metal in them and violet scorch
    alongside. Point them at whatever the load was taken through."""
    p.quad("ww_m_drag", (-.75, .024, 0), (-.75, .024, length), (.75, .024, length), (.75, .024, 0),
           [(0, 0), (0, 1), (1, 1), (1, 0)], (0, 1, 0), (1, max(1, round(length))))
    r = np.random.RandomState(7)
    for i in range(9):                               # curls of metal and broken bits, thicker near the start
        z = length * (i + r.uniform(0, .7)) / 9
        x = r.uniform(-.62, .62)
        with p.at(x, .02, z, yaw=r.uniform(0, 180), roll=r.uniform(-14, 14)):
            p.box("ww_m_col", .26 - i * .012, .04, .07, 0, cell=8 if i % 3 else 9, own=1.35)
    with p.at(.45, .02, .35, yaw=35):
        p.box("ww_m_col", .16, .10, .16, 0, cell=9, own=1.2)


def crate_stack(p):
    """Spares nobody has unpacked: framed crates on a pallet, and a barrel with a cable coiled on it."""
    _shadow(p, 2.8, 2.2)
    for i in range(5):
        p.box("ww_m_crate", 1.9, .09, .16, .10, -.25, -.72 + i * .36, own=1.15)
    for x in (-1.05, -.25, .55):
        p.box("ww_m_dark", .16, .12, 1.6, 0, x, 0, own=1.0)
    with p.at(-.55, .19, -.12, yaw=4):
        p.box("ww_m_crate", 1.25, 1.05, 1.15, 0, own=1.45)
    with p.at(.48, .19, .18, yaw=-9):
        p.box("ww_m_crate", .92, .80, .88, 0, own=1.4)
    with p.at(-.48, 1.24, -.18, yaw=17):
        p.box("ww_m_crate", .88, .72, .82, 0, own=1.5)
    with p.at(1.05, 0, -.55):
        _lathe(p, "ww_m_blue", [(.36, 0, 1), (.41, .45, .5), (.36, .95, .05)], n=10, repeat=3, own=1.5, cap="ww_m_dark")
    cable(p, [(1.05, 1.0, -.55), (1.38, .7, -.25), (1.30, .06, .25), (.95, .05, .70)], t=.06, sag=0)


def cable(p, points, t=.07, sag=None):
    """A cable through points. Raised runs sag between their supports on their own; floor runs lie flat."""
    pts = _points(points)
    for a, b in zip(pts, pts[1:]):
        ln = math.dist(a, b)
        drop = (min(.45, ln * .10) if min(a[1], b[1]) > .5 else 0.0) if sag is None else sag
        n = max(1, min(6, round(ln / .9))) if drop else max(1, min(3, round(ln / 1.4)))
        q = [tuple(a[j] + (b[j] - a[j]) * i / n - (drop * 4 * i / n * (1 - i / n) if j == 1 else 0) for j in range(3)) for i in range(n + 1)]
        for u, v in zip(q, q[1:]):
            _beam(p, "ww_m_cable", u, v, t, own=1.35, rate=1.2)
    for q in (pts[0], pts[-1]):
        with p.at(*q):
            p.box("ww_m_col", t * 2.0, t * 2.0, t * 2.0, -t, cell=9, own=1.25)


# ------------------------------------------------------------------------------------------------------------------ the fan's files
MODELS = ROOT / "res/field/props/models"
ANIMATIONS = ROOT / "res/field/props/animations"
ANIME_LIST = ROOT / "res/prebuilt/arc/bm_anime_list.narc"
MATSHP = ROOT / "res/prebuilt/fielddata/build_model/build_model_matshp.dat"


def _listed(path, line, anchor=None):
    """The file with one line in it, after its anchor if it hasn't got it yet. Other agents append to these same
    order and meson files, so this never rewrites what they put there."""
    text = path.read_text()
    if line.strip() in [q.strip() for q in text.splitlines()]:
        return text
    return text.replace(anchor, anchor + line, 1) if anchor and anchor in text else text + line


def _anime_list():
    """bm_anime_list with entry 590 pointing at animation 98. Flags stay zero, so the field loads the animation
    with the area and loops it forever; nothing in C or in a script has to know the turbine exists."""
    header, btnf, files = kit.narc.read_files(ANIME_LIST)
    assert len(files) >= PROP, len(files)
    entry = struct.pack("<4B4i", 1, 0, 0, 0, ANIM, -1, -1, -1)
    files = files + [entry] if len(files) == PROP else files[:PROP] + [entry] + files[PROP + 1:]
    return kit.narc.build(header, btnf, files)


def _matshp():
    """build_model_matshp.dat with a row for 590. map_prop.c indexes this table by model id with no bound check,
    and (0, 0xFFFF) -- what 439 and 581 carry -- means draw the whole render object, which is what an animated
    prop needs anyway."""
    d = MATSHP.read_bytes()
    n, m = struct.unpack_from("<HH", d)
    assert len(d) == 4 + 4 * n + 4 * m and n >= PROP, (len(d), n, m)
    rows = [struct.unpack_from("<HH", d, 4 + 4 * i) for i in range(n)]
    rows = rows + [(0, 0xFFFF)] if n == PROP else rows[:PROP] + [(0, 0xFFFF)] + rows[PROP + 1:]
    return struct.pack("<HH", len(rows), m) + b"".join(struct.pack("<HH", *q) for q in rows) + d[4 + 4 * n:]


def _check_animation(d):
    """Reads the animation back the way libntrsystem does, and proves the turn is even and the loop is seamless."""
    assert d[:4] == b"BCA0" and struct.unpack_from("<I", d, 8)[0] == len(d)
    block = struct.unpack_from("<I", d, 16)[0]
    assert d[block:block + 4] == b"JNT0"
    a = block + 8 + 40                                # past the one-entry dictionary
    assert d[a:a + 4] == b"J\0AC"
    frames, nodes, flag, rot3, rot5 = struct.unpack_from("<HHIII", d, a + 4)
    node = a + struct.unpack_from("<H", d, a + 20)[0]
    tag, info, index = struct.unpack_from("<III", d, node)
    assert (frames, nodes, flag) == (FRAMES, 1, 0) and tag == 0x202 and not info & 0xC0000000
    angles = []
    for i in range(frames):
        q = struct.unpack_from("<H", d, a + index + 2 * i)[0]
        assert q & 0x8000 and (q & 0x7FFF) == i
        pivot, c, s = struct.unpack_from("<Hhh", d, a + rot3 + 6 * i)
        assert pivot == 4 | 0x20 and abs(math.hypot(c, s) - 4096) < 3
        angles.append(math.atan2(s, c) % (2 * math.pi))
    steps = [(angles[(i + 1) % frames] - angles[i]) % (2 * math.pi) for i in range(frames)]
    assert max(abs(q - 2 * math.pi / frames) for q in steps) < .001, "the turn isn't even"
    return frames


def files():
    model, tris = fan_model()
    assert tris <= 700, tris
    blob, _, _ = kit.pack(textures())
    used = sum(kit.nsbtx.vram_usage(kit.nsbtx.parse(blob)))
    assert used <= 48 * 1024, used
    animation = fan_animation()
    _check_animation(animation)
    name, anim = f"prop_model_{PROP}.nsbmd", f"prop_animation_{ANIM:03d}.nsbca"
    orders = {}
    for path, at, want in ((MODELS / "map_prop_models.order", PROP, name), (ANIMATIONS / "prop_animations.order", ANIM, anim)):
        text = _listed(path, want + "\n")
        assert text.splitlines()[at] == want, (path.name, at, text.splitlines()[at:at + 1])
        orders[path] = text.encode()
    return {
        MODELS / name: model,
        ANIMATIONS / anim: animation,
        ANIME_LIST: _anime_list(),
        MATSHP: _matshp(),
        MODELS / "meson.build": _listed(MODELS / "meson.build", f"    '{name}',\n", "    'prop_model_589.nsbmd',\n").encode(),
        ANIMATIONS / "meson.build": _listed(ANIMATIONS / "meson.build", f"    '{anim}',\n", "    'prop_animation_097.nsbtp',\n").encode(),
        **orders,
    }, tris, used


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    out, tris, used = files()
    fan_blob, _, _ = kit.pack(fan_textures())
    print(f"great turbine: prop {PROP}, animation {ANIM}, {tris} triangles, {FRAMES} frames "
          f"({FRAMES / 60:.0f} seconds a turn), fan textures {sum(kit.nsbtx.vram_usage(kit.nsbtx.parse(fan_blob)))} bytes; "
          f"static textures {used} bytes")
    if args.check:
        stale = [str(p.relative_to(ROOT)) for p, d in out.items() if not p.exists() or p.read_bytes() != d]
        assert not stale, f"out of date: {stale}"
        print("shipped files match this source")
    else:
        for p, d in out.items():
            p.write_bytes(d)
        print("wrote", len(out), "files")


if __name__ == "__main__":
    main()
