#!/usr/bin/env python3
"""Builds Eterna Forest (MAP_338..346): the land of land.py, drawn by tools/verity_bluffs/vb_mesh.py.

  ~/.venvs/desmume/bin/python tools/eterna_forest/build_forest.py              # write chunks, textures, water animations, event positions
  ~/.venvs/desmume/bin/python tools/eterna_forest/build_forest.py --blockout   # the shape alone: land, water, trail, bridge, landmarks
  ~/.venvs/desmume/bin/python tools/eterna_forest/build_forest.py --print      # layout map
  ~/.venvs/desmume/bin/python tools/eterna_forest/build_forest.py --check      # shipped files match this source

The forest's own look (dress.py) comes from woodland.py and build.py, the previous forest over the same files.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/verity_bluffs"))
import build_route as R  # noqa: E402
from build_canalave import flat_plate, sloped_z_plate  # noqa: E402
from build_route import G5, STAND, mapdata, sloped_x_plate, vb_tex  # noqa: E402
from vb_mesh import Surface, noise  # noqa: E402

sys.path.insert(0, str(ROOT / "tools/eterna_forest"))
import build as B  # noqa: E402
import dress as D  # noqa: E402
import land as F  # noqa: E402

EVENTS_PATH = ROOT / "res/field/maps/eterna_forest/events.json"
TEXSET = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_085.nsbtx"
R.SMOOTH.update(D.SMOOTH)
R.LEVEL.update(D.LEVEL)
DATA = ROOT / "res/field/mapmodels/data"


class Mesh(R.Mesh):
    """Takes z from the top of the whole forest and stores it from the top of the chunk."""

    def __init__(self, defs, L, cx0, cz0):
        super().__init__(defs)
        self.L, self.cx0, self.cz0 = L, cx0, cz0

    def _deep(self, mat, pts):
        """Down a pit the light goes: the deeper, the darker."""
        mat = D.NAMES.get(mat, mat)
        if mat not in D.DEEP and mat != "ef_root":
            return mat
        x, y, z = (sum(p[k] for p in pts) / len(pts) for k in range(3))
        for a, b in ((0, 0), (0, .4), (.4, 0), (-.4, 0), (0, -.4)):           # the pit it hangs over, or stands against
            s, t = int(x + self.cx0 + a), int(z + b)
            if 0 <= s < 96 and 0 <= t < 96 and self.L.surf[t][s] == "void":
                d = (self.L.level(s, t) + F.PIT - y) / F.PIT
                k = min(6, max(0, int(d * 7.5 + .3)))
                if mat == "ef_root":
                    return None if k else mat                      # no leaf mould in mid-air
                return f"{mat}_{k}" if k else mat
        return mat

    def quad(self, mat, *pts_uv):
        mat = self._deep(mat, pts_uv[:4])
        return super().quad(mat, *pts_uv) if mat else None

    def tri(self, mat, *pts_uv):
        return super().tri(self._deep(mat, pts_uv[:3]), *pts_uv)

    def _part(self, mat):
        return super()._part(D.NAMES.get(mat, mat))

    def _add(self, p, verts, uvs):
        du, dv = (math.floor(min(t[k] for t in uvs)) for k in (0, 1))      # repeats land where they did, in range of the format
        return super()._add(p, [(v[0], v[1], v[2] - self.cz0) for v in verts], [(u - du, v - dv) for u, v in uvs])


def tube(m, mat, spine, n=7, rep=.22):
    """A bent, tapering limb along [(x, y, z, radius)]."""
    rings = []
    for i, (x, y, z, r) in enumerate(spine):
        a, b = spine[max(0, i - 1)], spine[min(len(spine) - 1, i + 1)]
        d = [b[k] - a[k] for k in range(3)]
        ln = math.sqrt(sum(v * v for v in d)) or 1
        d = [v / ln for v in d]
        side = (d[2], 0, -d[0]) if abs(d[1]) < .95 else (1, 0, 0)          # level, across the limb
        sl = math.hypot(side[0], side[2]) or 1
        s = (side[0] / sl, 0, side[2] / sl)
        u = (d[1] * s[2] - d[2] * s[1], d[2] * s[0] - d[0] * s[2], d[0] * s[1] - d[1] * s[0])
        rings.append([(x + (s[0] * math.cos(t) + u[0] * math.sin(t)) * r, y + u[1] * math.sin(t) * r, z + (s[2] * math.cos(t) + u[2] * math.sin(t)) * r)
                      for t in (2 * math.pi * k / n for k in range(n))])
    v = 0.0
    for i in range(len(spine) - 1):
        step = math.dist(spine[i][:3], spine[i + 1][:3]) * rep
        c = [(spine[i][k] + spine[i + 1][k]) / 2 for k in range(3)]
        for k in range(n):
            q = [rings[i][k], rings[i + 1][k], rings[i + 1][(k + 1) % n], rings[i][(k + 1) % n]]
            mid = [sum(p[j] for p in q) / 4 - c[j] for j in range(3)]
            if mid[1] < -.6 * spine[i][3] or mid[2] < -.8 * spine[i][3]:
                continue                                                   # under it, or behind it
            m.face(mat, q, [(k / n * 2, v), (k / n * 2, v + step), ((k + 1) / n * 2, v + step), ((k + 1) / n * 2, v)], mid)
        v += step


def great_tree(m, lx, z, h, floor):
    """The tree that holds the hollow open: a trunk five tiles across, and roots that pour over the rim to the hollow's floor."""
    rings = [(3.3, -.2), (2.7, .7), (2.25, 2.2), (2.05, 5.0), (2.0, 9.5)]
    n = 14
    ring = lambda r, y: [(lx + math.sin(2 * math.pi * i / n) * r * (1 + .16 * math.sin(i * 2.4) * max(.25, 1 - y / 3)), h + y,  # noqa: E731
                          z + math.cos(2 * math.pi * i / n) * r * .92 * (1 + .16 * math.sin(i * 2.4) * max(.25, 1 - y / 3))) for i in range(n + 1)]
    for (r0, y0), (r1, y1) in zip(rings, rings[1:]):
        p, q = ring(r0, y0), ring(r1, y1)
        for i in range(n):
            out = (math.sin(2 * math.pi * (i + .5) / n), math.cos(2 * math.pi * (i + .5) / n))
            if out[1] > -.6:
                m.face("ef_drift", [q[i], p[i], p[i + 1], q[i + 1]], [(i * .5, -y1 * .25), (i * .5, -y0 * .25), (i * .5 + .5, -y0 * .25), (i * .5 + .5, -y1 * .25)], (out[0], .1, out[1]))
    for rad, y, dx, dz in ((3.4, 7.2, -1.6, 1.9), (3.2, 7.0, 1.7, 1.8), (5.2, 8.6, -.6, .4), (5.6, 10.2, .9, -.2), (4.4, 11.8, 0, -.4)):
        m.quad("vb_oak" if y < 9 else "vb_crown", (lx + dx - rad, h + y + rad * .24, z + dz - rad * .6), (lx + dx - rad, h + y - rad * .24, z + dz + rad * .6),
               (lx + dx + rad, h + y - rad * .24, z + dz + rad * .6), (lx + dx + rad, h + y + rad * .24, z + dz - rad * .6), [(0, 0), (0, 2), (2, 2), (2, 0)])
    foot, zr = floor, 45.0
    # roots that pour over the rim: where each leaves the trunk, goes over, lands, thickness
    for x0, x1, x2, zl, r in ((-.5, .2, .7, 47.6, .80), (1.2, 2.0, 1.9, 47.0, .50), (2.3, 6.9, 8.4, 48.6, .60)):
        k = 1 if x2 > x1 else -1
        floor = foot(lx + x2)
        d = h - floor
        tube(m, "ef_drift", curve([
            (lx + x0 * .7, h + 1.7, z + .9, r * 1.7), (lx + x0, h + .8, z + 1.8, r * 1.4), (lx + x0 * .5 + x1 * .5, h + .42, (z + 1.8 + zr) / 2, r * 1.15), (lx + x1, h + .20, zr - .2, r),
            (lx + x1 + (x2 - x1) * .3, h - d * .16, zr + .75, r * .95), (lx + x1 + (x2 - x1) * .55, h - d * .50, zr + (zl - zr) * .35, r * .82),
            (lx + x1 + (x2 - x1) * .85, h - d * .84, zr + (zl - zr) * .62, r * .70), (lx + x2, floor + .18, zl, r * .55), (lx + x2 + .7 * k, floor - .3, zl + 1.1, r * .3)]))
    # and roots that stay on the lawn, sinking into it as they thin out: how far each runs
    g = h - .2
    for x0, x2, t, r in ((-2.5, -3.3, 2.7, .46), (-1.7, -2.0, 1.0, .58), (-.9, -1.0, 1.1, .50), (-.3, .05, 2.6, .56)):
        tube(m, "ef_drift", curve([
            (lx + x0 * .7, h + 1.7, z + .9, r * 1.7), (lx + x0, h + .7, z + 1.7, r * 1.35), (lx + (x0 + x2) / 2, g + .26, z + 2.7, r), (lx + x2, g + .10, z + 3.5, r * .72),
            (lx + x2 + .15, g + .03, z + 3.5 + t * .4, r * .45), (lx + x2 + .02, g - .01, z + 3.5 + t * .75, r * .24), (lx + x2 + .15, g - .06, z + 3.5 + t, .03)]))


def bole(m, x, z, h, r, top):
    """What's left of another great tree: a broken trunk, roots spread, hollow at the top."""
    n = 12
    ring = lambda q, y, j=0: [(x + math.sin(2 * math.pi * i / n) * q * (1 + .15 * math.sin(i * 2.1)), h + y + j * (.45 * math.sin(i * 2.7) + .3 * math.sin(i * 1.3)),  # noqa: E731
                               z + math.cos(2 * math.pi * i / n) * q * .9 * (1 + .15 * math.sin(i * 2.1))) for i in range(n + 1)]
    m.flat("ef_root", x - r * 1.9, z - r * 1.5, x + r * 1.9, z + r * 1.8, h + .026)
    rows = [(r * 1.45, -.3, 0), (r * 1.12, .35, 0), (r, 1.1, 0), (r * .94, top, 1)]
    for (a, y0, j0), (b, y1, j1) in zip(rows, rows[1:]):
        p, q = ring(a, y0, j0), ring(b, y1, j1)
        for i in range(n):
            t = 2 * math.pi * (i + .5) / n
            if math.cos(t) > -.6:
                m.face("ef_drift", [q[i], p[i], p[i + 1], q[i + 1]], [(i * .5, -y1 * .3), (i * .5, -y0 * .3), (i * .5 + .5, -y0 * .3), (i * .5 + .5, -y1 * .3)], (math.sin(t), .1, math.cos(t)))
    p, q = ring(r * .94, top, 1), ring(r * .62, top - .35, 1)
    for i in range(n):
        m.up("ef_rings", [q[i], p[i], p[i + 1], q[i + 1]], [(.5 + .3 * math.sin(i), .8), (.5 + .3 * math.sin(i), .98), (.6 + .3 * math.sin(i), .98), (.6 + .3 * math.sin(i), .8)])
        m.tri("ef_dark", (x, h + top - .7, z), q[i], q[i + 1], [(.5, .5), (0, 1), (1, 1)])


def curve(p, n=3):
    """More points along a smooth line through the given ones."""
    out = []
    for i in range(len(p) - 1):
        a, b, c, d = p[max(0, i - 1)], p[i], p[i + 1], p[min(len(p) - 1, i + 2)]
        for k in range(n):
            t = k / n
            out.append(tuple(.5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t ** 3) for j in range(4)))
    return out + [p[-1]]


def plank_bridge(m, cx0, bridge):
    """Loose boards on two ropes, with daylight (or the dark) between them."""
    x0, z0, x1, z1, h = bridge
    a, b = (x0 + 1 - cx0, x1 - 1 - cx0) if bridge is F.BRIDGE else (x0 - .45 - cx0, x1 + .45 - cx0)
    n = round((b - a) / .86)
    for i in range(n):
        w = (b - a) / n
        x, t = a + w * i, .07 * noise(i * 1.7, 3, 8)
        m.box("ef_deck" if bridge is F.BRIDGE else "vb_plank", x + .15, h - .13, z0 + .10 + t, x + w - .15, h + .03, z1 - .10 + t, .25, .5)
    for z in (z0 + .34, z1 - .34):
        m.box("ef_deck" if bridge is F.BRIDGE else "ef_drift", a, h - .10, z - .045, b, h - .02, z + .045, 6, .1)
    for z in (z0 + .06, z1 - .06):
        for x in (a, b):
            t = 1.12 if bridge is F.BRIDGE else .82
            m.box("vb_bark", x - .15, h - .4, z - .15, x + .15, h + t, z + .15, .2, .6)
            m.flat("ef_rings", x - .16, z - .16, x + .16, z + .16, h + t + .01)
    if bridge is F.BRIDGE:
        for x, k in ((a, -1), (b, 1)):                 # it rests on two logs at either end
            for i in (0, 1):
                m.box("vb_bark", x + k * (.10 + .34 * i) - .17, h - .42, z0 - .25, x + k * (.10 + .34 * i) + .17, h - .02 - .05 * i, z1 + .25, .3, 1)
        for z in (z0 + .06, z1 - .06):                 # a hand rope, sagging from post to post, tied down to the boards
            n = 12
            at = [(a + (b - a) * i / n, h + .98 - .34 * (1 - (2 * i / n - 1) ** 2), z) for i in range(n + 1)]
            for i, (p, q) in enumerate(zip(at, at[1:])):
                m.quad("ef_deck", (p[0], p[1] + .05, z), (p[0], p[1] - .05, z), (q[0], q[1] - .05, z), (q[0], q[1] + .05, z), [(0, 0), (0, .1), (1, .1), (1, 0)])
                m.quad("ef_deck", (p[0], p[1] + .05, z - .05), (p[0], p[1] + .05, z + .05), (q[0], q[1] + .05, z + .05), (q[0], q[1] + .05, z - .05), [(0, 0), (0, .1), (1, .1), (1, 0)])
                if i % 2:
                    m.quad("ef_deck", (p[0] - .03, p[1], z), (p[0] - .03, h, z), (p[0] + .03, h, z), (p[0] + .03, p[1], z), [(0, 0), (0, .5), (.1, .5), (.1, 0)])


def root(m, *points):
    """A pale old root: points are (x, height, z, thickness), from the ledge it breaks out of to where it's lost."""
    tube(m, "ef_drift", curve(list(points)), n=6, rep=.3)


def pit_roots(m, cx0, x0, lip, high, z0, floor, seed, far=1.0):
    """Three or four roots that come out of the wall behind a pit, cross the lawn and reach down into it."""
    for i, (dx, sx, reach, r) in enumerate(((.4, .9, 1.4, .30), (2.1, .3, 2.6, .44), (3.6, 1.1, 2.0, .36), (5.2, .5, 1.1, .24))):
        reach *= far
        x, k = x0 + dx - cx0, .5 * noise(seed + i * 2.3, seed, 12)
        root(m, (x, high - .35, lip - .5, r), (x + .1, high + .12, lip + .15, r), (x + sx * .3 + k, high - .2, lip + .8, r * .95), (x + sx * .7 + k, floor + 1.0, (lip + z0) / 2 + .7, r * .85),
             (x + sx + k, floor + .1, z0 + .35, r * .7), (x + sx * 1.25 + k, floor - 1.3, z0 + .5 + reach * .5, r * .5), (x + sx * 1.4 + k, floor - 2.6, z0 + .6 + reach * .8, r * .2))


def crack_roots(m, cx0, h, roots):
    """Roots that surface in the lawn behind a crack, lie along it for a step, and bend down over the lip."""
    for x, lip, dx, r in roots:
        x -= cx0
        root(m, (x - dx * .9, h - .25, lip - 1.9, r * .5), (x - dx * .6, h + .10, lip - 1.3, r * .8), (x - dx * .2, h + .20, lip - .6, r), (x, h + .12, lip + .05, r), (x + dx * .25, h - .7, lip + .55, r * .95),
             (x + dx * .5, h - 2.1, lip + .85, r * .8), (x + dx * .7, h - 3.4, lip + 1.05, r * .5), (x + dx * .8, h - 4.4, lip + 1.15, r * .15))


def cheeks(m, cx0, flight):
    """Low walls of old stone along both sides of a stone flight, stepping down with it."""
    x0, z0, x1, z1, axis, a, b = flight
    n = z1 - z0
    for x, k in ((x0 - cx0, -1), (x1 - cx0, 1)):
        for i in range(n):
            y = max(a, b) - abs(b - a) * (i if a > b else n - 1 - i) / n + .24
            w = .05 * noise(i * 2.3 + x, z0, 14)
            lo, hi = sorted((x - .06 * k, x + (.50 + w) * k))
            m.box("vb_sandstone", lo, y - 1.7, z0 + i, hi, y, z0 + i + 1, .5, .5)
            m.box("vb_sandstone", lo - .04, y, z0 + i + .02, hi + .04, y + .10, z0 + i + 1.03, .5, .2)
        m.box("vb_sandstone", lo - .08, min(a, b) - .1, z1 - .1 if a > b else z0 - .5, hi + .08, min(a, b) + .85, z1 + .5 if a > b else z0 + .1, .5, .5)      # a post at the foot


def knot(m, cx0, x, y, z, r):
    """A stub where a limb once broke off."""
    B.solid(m, x - cx0, z, y, [(r * 1.25, -r * .5), (r, r * .5), (r * .82, r * .95)], "ef_drift", "ef_rings", 7)


def chasm(m, cx0):
    """The great roots over the chasm: two arches behind the bridge, and what hangs from them into the dark."""
    r = lambda *p: root(m, *[(x - cx0, y, z, t) for x, y, z, t in p])  # noqa: E731
    bole(m, 70.5 - cx0, 37.5, 9.5, 1.15, 2.6)
    r((70.4, 9.6, 37.3, 1.02), (70.3, 10.3, 38.0, .98), (70.3, 10.5, 38.7, .84), (70.6, 10.8, 39.6, .96), (71.8, 11.4, 41.0, .80), (73.0, 11.7, 41.5, .72), (74.2, 11.5, 41.9, .90), (75.4, 11.0, 42.0, .70), (76.6, 10.4, 42.1, .78),
      (77.6, 9.0, 42.4, .60), (78.2, 7.4, 42.7, .66), (78.2, 5.4, 43.1, .5), (77.8, 2.4, 43.4, .2))
    r((70.9, 9.7, 38.0, .40), (71.2, 11.0, 39.6, .34), (71.0, 11.9, 40.6, .34), (72.2, 12.3, 41.9, .32), (73.4, 11.6, 42.6, .30), (74.6, 10.7, 42.8, .30), (75.6, 11.3, 42.4, .28), (76.5, 11.3, 41.8, .26), (77.8, 10.2, 42.0, .24), (78.8, 8.4, 42.7, .22),
      (78.9, 6.2, 43.2, .16), (78.6, 4.4, 43.4, .05))                                                                                  # a younger root wound round it
    knot(m, cx0, 72.6, 12.2, 41.2, .34)
    knot(m, cx0, 76.0, 11.4, 41.9, .26)
    r((69.4, 11.0, 37.6, .5), (69.5, 10.6, 38.3, .46), (70.1, 10.3, 39.2, .42), (71.2, 9.6, 40.6, .40), (72.6, 8.2, 42.2, .52), (74.8, 6.0, 43.4, .54), (76.0, 3.5, 43.8, .42), (76.6, 1.4, 44.0, .16))
    r((71.5, 11.0, 41.4, .32), (71.2, 9.4, 41.8, .31), (70.8, 7.6, 42.1, .28), (70.5, 6.3, 42.3, .24), (70.2, 5.9, 42.6, .14), (70.0, 5.6, 42.8, .04))             # down to the ledge
    for x, y, z, t, dx in ((73.0, 11.4, 41.9, .42, .3), (75.0, 11.0, 42.2, .30, .3), (76.9, 9.9, 42.4, .30, -.4)):                                                   # and into the rock behind
        r((x, y, z, t), (x + dx * .4, y - 1.8, z + .4, t * .95), (x + dx, y - 4.2, z + .35, t * .85), (x + dx * 1.3, y - 6.2, 41.8, t * .75), (x + dx * 1.5, y - 7.4, 41.35, t * .7), (x + dx * 1.6, y - 8.2, 40.8, t * .6))
    r((71.2, 6.3, 54.2, .4), (72.0, 6.6, 53.0, .5), (73.0, 5.4, 51.8, .5), (74.4, 3.2, 51.0, .42), (75.4, 1.4, 50.6, .15))                  # one more, reaching back from the near side
    r((83.6, 6.5, 51.0, .5), (82.6, 6.8, 50.9, .56), (81.2, 5.4, 50.8, .5), (80.0, 3.2, 50.8, .36), (79.2, 1.4, 50.8, .14))
    for x, y, z, k in ((72.4, 5.0, 43.2, .75), (75.6, 4.2, 43.0, .6), (69.7, 4.4, 46.8, .8), (69.6, 3.6, 49.4, .65), (78.4, 3.9, 47.6, .7), (81.0, 4.3, 49.8, .6)):      # rocks wedged on the way down
        B.boulder(m, x - cx0, z, y - .5, k)


def log_gate(m, cx0):
    """The way out goes through a fallen trunk, lying east to west. Its broken end is cut slantwise, so the camera sees into it."""
    x0, x1, zc, h, ro, ri = 86.95 - cx0, 91.5 - cx0, 37.0, 8.0, 2.08, 1.34
    n = 12
    ang = [math.radians(-116 + 232 * i / n) for i in range(n + 1)]
    front = lambda a: x0 + .72 * math.sin(a) + .16 * math.cos(a) + .08 * math.sin(a * 7)  # noqa: E731
    at = lambda a, r, x: (x, max(h - .06, h + .76 + math.cos(a) * r), zc + math.sin(a) * r)  # noqa: E731
    m.flat("vb_root", x0 - 1.4, zc - 2.3, x1, zc + 2.6, h + .024)
    for i in range(n):
        a, b = ang[i], ang[i + 1]
        c = (a + b) / 2
        for k in range(3):
            s, t = k / 3, (k + 1) / 3
            xs = [front(v) + (x1 - front(v)) * w for v, w in ((a, s), (a, t), (b, t), (b, s))]
            uv = [(i * .35, s * 2.4), (i * .35, t * 2.4), (i * .35 + .35, t * 2.4), (i * .35 + .35, s * 2.4)]
            m.face("vb_bark", [at(a, ro, xs[0]), at(a, ro, xs[1]), at(b, ro, xs[2]), at(b, ro, xs[3])], uv, (0, math.cos(c), math.sin(c)))
            m.face("ef_dark", [at(a, ri, xs[0]), at(a, ri, xs[1]), at(b, ri, xs[2]), at(b, ri, xs[3])], [(0, s), (0, t), (1, t), (1, s)], (0, -math.cos(c), -math.sin(c)))
        m.face("ef_rings", [at(a, ro, front(a)), at(a, ri, front(a) + .06), at(b, ri, front(b) + .06), at(b, ro, front(b))], [(.5 + .46 * math.sin(a), .5 + .46 * math.cos(a)), (.5 + .3 * math.sin(a), .5 + .3 * math.cos(a)),
               (.5 + .3 * math.sin(b), .5 + .3 * math.cos(b)), (.5 + .46 * math.sin(b), .5 + .46 * math.cos(b))], (-1, .3, .9))
    for k in range(5):                                # it grows dark inside
        x = x0 + .45 + k * .24
        m.quad("ef_dusk", (x - .8, h + 2.2, zc - 1.45), (x - .8, h, zc - 1.45), (x + .9, h, zc + 1.45), (x + .9, h + 2.2, zc + 1.45), [(0, 0), (0, 1), (1, 1), (1, 0)])
    m.flat("ef_dark", x0 + .25, zc - 1.32, x0 + 1.5, zc + 1.32, h + .032)
    m.flat("ef_void", x0 + 1.5, zc - 1.42, x1, zc + 1.42, h + .034)
    m.face("ef_void", [(x0 + 1.5, h + 2.25, zc - 1.5), (x0 + 1.5, h - .05, zc - 1.5), (x0 + 2.1, h - .05, zc + 1.5), (x0 + 2.1, h + 2.25, zc + 1.5)], [(0, 0), (0, 1), (1, 1), (1, 0)], (-1, 0, .3))


def falls(m, cx0):
    from vb_dress import falls as sheet
    sheet(m, 42.9 - cx0, 46.1 - cx0, 45.0, F.STREAM_TOP, F.POOL, reach=.9, bow=-.2, head=-.12)
    for x, z, y, k in ((42.55, 46.1, F.POOL - .1, .62), (43.3, 46.5, F.POOL - .25, .42),
                       (46.45, 46.2, F.POOL - .1, .7), (45.8, 46.7, F.POOL - .25, .38)):             # rocks the water breaks on
        B.boulder(m, x - cx0, z, y, k)
    m.quad("ef_brink", (43.0 - cx0, F.STREAM_TOP + .05, 42.4), (43.05 - cx0, F.STREAM_TOP + .10, 45.1), (45.95 - cx0, F.STREAM_TOP + .10, 45.1), (46.0 - cx0, F.STREAM_TOP + .05, 42.4), [(0, 0), (0, 1), (1, 1), (1, 0)])


def edges(m, L, cx0, cz0):
    """The land runs on past the map as far as the camera sees: every tier, cliff and path at the rim carries straight on."""
    at = lambda x, z: (min(95, max(0, x)), min(95, max(0, z)))  # noqa: E731
    out = [(x, z) for z in range(cz0 - 15 * (cz0 == 0), cz0 + 32 + 8 * (cz0 == 64)) for x in range(cx0 - 15 * (cx0 == 0), cx0 + 32 + 15 * (cx0 == 64)) if at(x, z) != (x, z)]
    done = set()
    for x, z in out:
        a, b = at(x, z)
        h, s = L.level(a, b), L.surf[b][a]
        mat = "vb_stream" if s in L.WATER else {"road": "vb_road", "mix": "vb_sod_mix", "aut": "vb_sod_aut"}.get(s, "vb_sod")
        if (x, z) not in done:                                            # one quad for a run of the same ground
            n = 1
            while (x + n, z) in out and (x + n) % 8 and L.level(*at(x + n, z)) == h and L.surf[at(x + n, z)[1]][at(x + n, z)[0]] == s:
                done.add((x + n, z))
                n += 1
            r = .5 if s == "road" else .25
            m.flat(mat, x - cx0, z, x + n - cx0, z + 1, h, (x * r % 1, z * r % 1, x * r % 1 + n * r, z * r % 1 + r))
        for (nx, nz), p, q, o in (((x, z + 1), (x, z + 1), (x + 1, z + 1), (0, 1)), ((x + 1, z), (x + 1, z + 1), (x + 1, z), (1, 0)), ((x - 1, z), (x, z), (x, z + 1), (-1, 0))):
            low = L.level(*at(nx, nz))
            if h - low > .02:
                u = (x + z) % 4 * .25
                m.rock("vb_rock_b" if h - low > 2.2 else "vb_rock", [(p[0] - cx0, h, p[1]), (p[0] - cx0, low - .1, p[1]), (q[0] - cx0, low - .1, q[1]), (q[0] - cx0, h, q[1])],
                       [(u, -h * .5), (u, -low * .5), (u + .25, -low * .5), (u + .25, -h * .5)], out=o)
                if o[1]:
                    m.up("vb_lip", [(x - cx0, h + .03, z + .83), (x - cx0, h - .3, z + 1.12), (x + 1 - cx0, h - .3, z + 1.12), (x + 1 - cx0, h + .03, z + .83)], [(u, .02), (u, .98), (u + .25, .98), (u + .25, .02)])


def permissions(L, cx0, cz0):
    return [[F.WARPS.get((x, z)) or (G5.TILE_BLOCKED if not L.walk[z][x] and (x, z) not in L.deck else G5.TILE_TALL_GRASS if (x, z) in L.grass else G5.TILE_WALKABLE)
             for x in range(cx0, cx0 + 32)] for z in range(cz0, cz0 + 32)]


def plates(L, cx0, cz0):
    grid, slopes = [[None] * 32 for _ in range(32)], []
    for lx, lz in F.tiles(0, 0, 32, 32):
        t = (cx0 + lx, cz0 + lz)
        if L.kind[t[1]][t[0]] == "flat" and (t not in L.deck or L.walk[t[1]][t[0]]):       # under the planks only ground people can stand on counts
            grid[lz][lx] = L.level(*t) + STAND
    for x0, z0, x1, z1, axis, a, b in F.STEPS:
        if cx0 <= x0 < cx0 + 32 and cz0 <= z0 < cz0 + 32:
            assert x1 <= cx0 + 32 and z1 <= cz0 + 32, ("a slope crosses a chunk", x0, z0)
            slopes.append((sloped_x_plate if axis == "x" else sloped_z_plate)(float(x0 - cx0), float(z0 - cz0), float(x1 - cx0), float(z1 - cz0), a + STAND, b + STAND))
    for x0, z0, x1, z1, h in F.BRIDGES:
        if not (cx0 <= x0 < cx0 + 32 and cz0 <= z0 < cz0 + 32):
            continue
        slopes.append(flat_plate(float(x0 - cx0), float(z0 - cz0), float(x1 - cx0), float(z1 - cz0), h + STAND))
    return G5.build_bdhc_from_grid(grid, slopes)


def build(dressed, quiet=False):
    shared, moving = vb_tex.textures()
    texset, defs, water = D.pack(shared["vb_lip"][0], shared["vb_turf"][0], {"ef_pine": shared["vb_pine"], "ef_pine_t": shared["vb_pine_top"]}, shared["vb_rock_b"][0], (shared["vb_eddy"], moving["vb_eddy"]))
    L = F.Land()
    events = json.loads(EVENTS_PATH.read_text())
    for o in events["object_events"]:
        n = o["id"].removeprefix("LOCALID_")
        if n in F.EVENTS:
            x, z, face, move = F.EVENTS[n]
            o["x"], o["z"] = x, z
            if face:
                o["initial_dir"], o["movement_type"] = f"DIR_{face}", f"MOVEMENT_TYPE_{move}"
        o["y"] = int(L.level(o["x"], o["z"])) + 1
    for o in events["bg_events"]:
        o["y"] = int(L.level(o["x"], o["z"])) + 1
    out = {EVENTS_PATH: (json.dumps(events, indent=4) + "\n").encode(), TEXSET: texset, B.ANIMATIONS: B.field_animations(water)}
    forest = D.Forest(events) if dressed else None
    L = forest.L if dressed else L
    surface = D.ForestSurface(L)
    for cid, (cx, cz) in F.CHUNKS.items():
        cx0, cz0 = cx * 32, cz * 32
        m = Mesh(defs, L, cx0, cz0)
        surface.draw(m, cx0, cz0)
        D.NAMES["vb_bark"] = "ef_riser"
        R.steps(m, L, cx0, [s for s in F.STEPS if cz0 <= s[1] < cz0 + 32], stone={x for x, z in F.STONE_STEPS if cz0 <= z < cz0 + 32})
        for f in F.STEPS:
            if f[:2] in F.STONE_STEPS and cx0 <= f[0] < cx0 + 32 and cz0 <= f[1] < cz0 + 32:
                cheeks(m, cx0, f)
        D.NAMES["vb_bark"] = "ef_bark"
        edges(m, L, cx0, cz0)
        for x0, z0, x1, z1, axis, a, b in F.STEPS:                    # a slope from side to side is lawn, worn through where people walk
            if axis == "x" and cx0 <= x0 < cx0 + 32 and cz0 <= z0 < cz0 + 32:
                y = lambda x: (a if x < x0 else b if x > x1 else a + (b - a) * (x - x0) / (x1 - x0)) + .03  # noqa: E731
                xs = [x0 - .7, *range(x0, x1 + 1), x1 + .7]
                for p, q in zip(xs, xs[1:]):
                    u, v = (p - xs[0]) / (xs[-1] - xs[0]), (q - xs[0]) / (xs[-1] - xs[0])
                    m.up("ef_worn", [(p - cx0, y(p), z0 + .1), (p - cx0, y(p), z1 - .1), (q - cx0, y(q), z1 - .1), (q - cx0, y(q), z0 + .1)], [(u, 0), (u, 1), (v, 1), (v, 0)])
        for i, (x, z, w, d) in enumerate(F.WORN):                     # and on, thinning out, to where the path goes next
            if cx0 <= x < cx0 + 32 and cz0 <= z < cz0 + 32:
                lx = x - cx0
                w, d = w * 1.4, d * 1.35
                m.flat("ef_worn", lx - w / 2, z - d / 2, lx + w / 2, z + d / 2, L.level(int(x), int(z)) + .026 + .002 * (i % 3), ((0, 0, 1, 1), (1, 0, 0, 1), (0, 1, 1, 0))[i % 3])
        if (cx, cz) == (1, 1):
            plank_bridge(m, cx0, F.BRIDGE)
            falls(m, cx0)
            great_tree(m, 39.4 - cx0, 41.2, 10.8, lambda x: 4 if x + cx0 > 48 else F.POOL if x + cx0 > 39.2 else 10)
        if (cx, cz) == (1, 2):
            plank_bridge(m, cx0, F.BRIDGES[1])
        if (cx, cz) == (2, 2):
            pit_roots(m, cx0, 73.4, 70, 8, 74, 6, 5)
        if (cx, cz) == (1, 1):
            crack_roots(m, cx0, 8, ((56.8, 38.9, .9, .30), (58.6, 38.0, .5, .42), (60.2, 38.0, 1.0, .34)))
        if (cx, cz) == (1, 2):
            crack_roots(m, cx0, 6, ((33.9, 84.0, .7, .36), (35.6, 84.0, .4, .44), (37.4, 84.0, -.6, .32)))
        if (cx, cz) == (0, 1):
            pit_roots(m, cx0, 21.0, 43, 11.6, 43.8, 9, 1)
        if (cx, cz) == (2, 1):
            plank_bridge(m, cx0, F.BRIDGES[2])
            chasm(m, cx0)
            log_gate(m, cx0)
        if dressed:
            forest.draw(m, cx0, cz0)
        path = DATA / f"map_data_{cid}.bin"
        props = mapdata.read_props(mapdata.unpack(path.read_bytes())["props"])
        for p in props:
            if p["model"] in F.CHATEAU[1]:
                p["pos"][1] = (1 + F.CHATEAU[0]) * 65536
        bmd, bdhc = m.build_bmd(f"ef_{cid}", (0, 0)), plates(L, cx0, cz0)
        assert len(bmd) <= R.LIMIT and len(bdhc) <= 0x9000, (cid, len(bmd), len(bdhc))
        out[path] = mapdata.pack(G5.pack_perms(permissions(L, cx0, cz0)), mapdata.write_props(props), bmd, bdhc)
        if not quiet:
            print(f"  MAP_{cid}: model {len(bmd)} of {R.LIMIT} bytes, collision {len(bdhc)}")
    return L, out, events, forest


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--print", action="store_true", dest="show")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--blockout", action="store_true")
    a = ap.parse_args()
    L, out, events, forest = build(not a.blockout)
    if a.show:
        L.show({(o["x"], o["z"]): o["id"][8] for o in events["object_events"]})
    way, short, lost = F.verify(L, events)
    assert not lost, ("walkable but unreachable", len(lost), lost[:12])
    hs = [t[2] for t in way]
    print(f"{len(way) - 1} steps from gate to gate ({len(short) - 1} with Cut), heights {min(hs):g} to {max(hs):g}")
    if forest:
        print(f"{len(forest.trees)} trees, {len(L.grass)} fern tiles, {len(forest.stumps)} stumps, {len(forest.logs)} hollow logs, {len(forest.boulders)} boulders")
    if a.check:
        stale = [p.name for p, d in out.items() if p.read_bytes() != d]
        assert not stale, f"out of date: {stale}"
        print("shipped files match the source")
    elif not a.show:
        for p, d in out.items():
            p.write_bytes(d)
        print("wrote", len(out), "files")


if __name__ == "__main__":
    main()
