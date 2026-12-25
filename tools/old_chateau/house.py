"""The Old Chateau's building kit: a mesh whose light is worked out per corner and baked in, walls, stairs, and every stick of furniture.

One unit is one tile. y 0 is the ground floor. Nothing here knows about any particular room: rooms.py puts the pieces together.
"""
from __future__ import annotations

import math
import random
import sys
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/lake_verity"), str(ROOT / "tools/old_chateau")]
import nsbmd  # noqa: E402
from textures import GLOW  # noqa: E402

VIOLET, MOON, WARM, TV = (.62, .40, 1.0), (.50, .68, 1.0), (1.0, .72, .42), (.45, .75, 1.0)
SOFT = {"oc_moon", "oc_shaft", "oc_glow", "oc_warm", "oc_lampglow", "oc_shade", "oc_edge", "oc_web", "oc_claw", "oc_damp", "oc_crack", "oc_shine"}
dot = lambda a, b: a[0] * b[0] + a[1] * b[1] + a[2] * b[2]  # noqa: E731
mix = lambda a, b, t: tuple(p + (q - p) * t for p, q in zip(a, b))  # noqa: E731


class House:
    def __init__(self, defs, ambient=(.20, .19, .27)):
        self.defs, self.ambient = defs, ambient
        self.lights, self.parts, self.stack = [], {}, []
        self.bounds, self.mats, self.r = None, [], random.Random(65)

    # -- light ----------------------------------------------------------------------------------------------------------------
    def light(self, x, y, z, colour, reach, power=1.0):
        self.lights.append((self._m((x, y, z)), colour, reach, power))

    def shade(self, p, n, own=1.0):
        c = list(self.ambient)
        c = [v * 1.6 * (1.0 + .25 * n[1]) for v in c]
        for q, colour, reach, power in self.lights:
            d = math.dist(p, q)
            if d < reach:
                a = (1 - d / reach) ** 1.6 * power * 1.12
                k = [(q[i] - p[i]) / (d or 1) for i in range(3)]
                a *= .42 + .58 * max(0.0, dot(n, k))
                c = [v + a * w for v, w in zip(c, colour)]
        if self.bounds:                               # the dark waits at the edges of every room
            x0, z0, x1, z1, south, side = self.bounds
            f = min(1, max(0, (z1 - p[2]) / south)) if south else 1
            g = min(1, .35 + .65 * max(0, min(p[0] - x0, x1 - p[0])) / side) if side else 1
            if any(abs(p[0] - x - .5) < .7 and p[2] > z - .1 for x, z in self.mats):
                f, g = max(f, .8), max(g, .9)
            c = [v * (.10 + .90 * f) * g for v in c]
        return [int(max(0, min(1, v * own)) * 255) for v in c]

    # -- where things are ---------------------------------------------------------------------------------------------------
    @contextmanager
    def at(self, x=0, y=0, z=0, yaw=0, pitch=0, roll=0, s=1.0):
        """Everything inside is drawn in the piece's own space: roll and pitch tip it over, yaw turns it (0 faces the camera)."""
        self.stack.append((x, y, z, math.radians(yaw), math.radians(pitch), math.radians(roll), s))
        yield self
        self.stack.pop()

    def _turn(self, p, t, move=True):
        x, y, z, yaw, pitch, roll, s = t
        a, b, c = p
        a, b = a * math.cos(roll) - b * math.sin(roll), a * math.sin(roll) + b * math.cos(roll)
        b, c = b * math.cos(pitch) - c * math.sin(pitch), b * math.sin(pitch) + c * math.cos(pitch)
        a, c = a * math.cos(yaw) + c * math.sin(yaw), -a * math.sin(yaw) + c * math.cos(yaw)
        return (x + a * s, y + b * s, z + c * s) if move else (a, b, c)

    def _m(self, p):
        for t in reversed(self.stack):
            p = self._turn(p, t)
        return p

    def _n(self, n):
        for t in reversed(self.stack):
            n = self._turn(n, t, False)
        return n

    # -- faces -----------------------------------------------------------------------------------------------------------------
    def quad(self, mat, a, b, c, d, uv=((0, 0), (0, 1), (1, 1), (1, 0)), n=None, div=(1, 1), own=1.0):
        """a b c d run down the left side, along the bottom, up the right: top-left, bottom-left, bottom-right, top-right."""
        a, b, c, d = (self._m(p) for p in (a, b, c, d))
        if n is None:
            u, v = [b[i] - a[i] for i in range(3)], [d[i] - a[i] for i in range(3)]
            n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            ln = math.sqrt(dot(n, n)) or 1
            n = tuple(v / ln for v in n)
        else:
            n = self._n(n)
        part = self.parts.setdefault(mat, {"positions": [], "uvs": [], "colors": [], "quads": [], "tris": []})
        nu, nv = div
        base = len(part["positions"])
        du, dv = (math.floor(min(t[k] for t in uv)) for k in (0, 1))
        for j in range(nv + 1):
            for i in range(nu + 1):
                s, t = i / nu, j / nv
                p = mix(mix(a, d, s), mix(b, c, s), t)
                q = mix(mix(uv[0], uv[3], s), mix(uv[1], uv[2], s), t)
                part["positions"].append(p)
                part["uvs"].append((q[0] - du, q[1] - dv))
                part["colors"].append(None if mat in GLOW or mat in SOFT else (p, n, own))
        for j in range(nv):
            for i in range(nu):
                k = base + j * (nu + 1) + i
                part["quads"].append((k, k + nu + 1, k + nu + 2, k + 1))

    def flat(self, mat, x0, z0, x1, z1, y, uv=None, rate=.5, div=None, own=1.0):
        """Level ground. Without uv the picture is laid at one scale over the whole map."""
        uv = uv or [(x0 * rate, z0 * rate), (x0 * rate, z1 * rate), (x1 * rate, z1 * rate), (x1 * rate, z0 * rate)]
        self.quad(mat, (x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0), uv, (0, 1, 0), div or (max(1, round(x1 - x0)), max(1, round(z1 - z0))), own)

    def box(self, mat, w, h, d, y=0.0, x=0.0, z=0.0, top=None, cell=None, own=1.0, front=None):
        """A box standing at y, w wide, h tall, d deep. cell picks one of the sixteen plain colours."""
        x0, x1, z0, z1, y1 = x - w / 2, x + w / 2, z - d / 2, z + d / 2, y + h
        if cell is not None:
            u, v = (cell % 4 + .5) / 4, (cell // 4 + .5) / 4
            uv = lambda p, q: [(u, v)] * 4  # noqa: E731
        else:
            uv = lambda p, q: [(0, 0), (0, q), (p, q), (p, 0)]  # noqa: E731
        self.quad(front or mat, (x0, y1, z1), (x0, y, z1), (x1, y, z1), (x1, y1, z1), uv(w, h) if not front else ((0, 0), (0, 1), (1, 1), (1, 0)), (0, 0, 1), own=own)
        self.quad(mat, (x1, y1, z1), (x1, y, z1), (x1, y, z0), (x1, y1, z0), uv(d, h), (1, 0, 0), own=own * .8)
        self.quad(mat, (x0, y1, z0), (x0, y, z0), (x0, y, z1), (x0, y1, z1), uv(d, h), (-1, 0, 0), own=own * .8)
        self.quad(top or mat, (x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0), uv(w, d), (0, 1, 0), own=own)
        self.quad(mat, (x1, y1, z0), (x1, y, z0), (x0, y, z0), (x0, y1, z0), uv(w, h), (0, 0, -1), own=own * .7)
        if self.stack and any(abs(t[4]) + abs(t[5]) > .1 for t in self.stack):          # tipped over: its underside shows
            self.quad(mat, (x0, y, z1), (x0, y, z0), (x1, y, z0), (x1, y, z1), uv(w, d), (0, -1, 0), own=own * .7)

    def tube(self, mat, rings, n=8, cell=None, own=1.0, cap=None):
        """A turned piece: [(radius, height)] from the bottom up."""
        pts = [[(math.sin(2 * math.pi * i / n) * r, y, math.cos(2 * math.pi * i / n) * r) for i in range(n + 1)] for r, y in rings]
        for (p, q), (r0, r1) in zip(zip(pts, pts[1:]), zip(rings, rings[1:])):
            for i in range(n):
                t = 2 * math.pi * (i + .5) / n
                uv = [((cell % 4 + .5) / 4, (cell // 4 + .5) / 4)] * 4 if cell is not None else [(i * .25, r1[1]), (i * .25, r0[1]), (i * .25 + .25, r0[1]), (i * .25 + .25, r1[1])]
                self.quad(mat, q[i], p[i], p[i + 1], q[i + 1], uv, (math.sin(t), .15, math.cos(t)), own=own)
        r, y = rings[-1]
        if r > .02:
            for i in range(0, n, 2):
                uv = [((cell % 4 + .5) / 4, (cell // 4 + .5) / 4)] * 4 if cell is not None else [(.5, .5), (.5 + pts[-1][i][0], .5 + pts[-1][i][2]), (.5 + pts[-1][i + 1][0], .5 + pts[-1][i + 1][2]), (.5 + pts[-1][(i + 2) % n][0], .5 + pts[-1][(i + 2) % n][2])]
                self.quad(cap or mat, (0, y, 0), pts[-1][i], pts[-1][i + 1], pts[-1][(i + 2) % n], uv, (0, 1, 0), own=own)

    # -- the building ----------------------------------------------------------------------------------------------------------
    def wall(self, x0, x1, z, y=0.0, h=4.0, paper="oc_paper", panel="oc_panel", crown="oc_crown", gaps=(), shift=0.0, cap=True):
        """A wall that faces the camera: panelling, paper, a moulding on top. gaps: doorways as (x0, x1, height)."""
        cuts = sorted({x0, x1, *[g for a, b, _ in gaps for g in (a, b)]})
        for a, b in zip(cuts, cuts[1:]):
            g = next((t for p, q, t in gaps if p <= a < q), 0)
            n = max(1, round(b - a))
            if g < 1.05:
                self.quad(panel, (a, y + 1.05, z), (a, y + g, z), (b, y + g, z), (b, y + 1.05, z), [(a, 0), (a, 1), (b, 1), (b, 0)], (0, 0, 1), (n, 1))
            lo = max(1.05, g)
            v = lambda t: (h - t) * .5 + shift  # noqa: E731
            self.quad(paper, (a, y + h - .32, z), (a, y + lo, z), (b, y + lo, z), (b, y + h - .32, z), [(a * .5, v(h - .32)), (a * .5, v(lo)), (b * .5, v(lo)), (b * .5, v(h - .32))], (0, 0, 1), (n, max(1, round(h - lo))))
            self.quad(crown, (a, y + h, z + .10), (a, y + h - .34, z + .02), (b, y + h - .34, z + .02), (b, y + h, z + .10), [(a, 0), (a, 1), (b, 1), (b, 0)], (0, .2, 1), (n, 1))
            if cap:
                self.flat("oc_wood", a, z - .22, b, z + .10, y + h + .01, rate=1, div=(n, 1), own=.6)
            if g < .1:
                self.quad("oc_shade", (a, y + .015, z - .5), (a, y + .015, z + .62), (b, y + .015, z + .62), (b, y + .015, z - .5), [(.5, .5), (.5, .98), (.5, .98), (.5, .5)], (0, 1, 0))

    def side(self, x, z0, z1, face, y=0.0, h=4.0, paper="oc_paper", panel="oc_panel", crown="oc_crown", cap=True):
        """A wall along the side of a room. face 1 looks east (the room's west wall), -1 looks west."""
        n = max(1, round(z1 - z0))
        a, b = (z1, z0) if face < 0 else (z0, z1)
        a, b = b, a
        for mat, t, lo, v0, v1, r in ((panel, 1.05, 0, 0, 1, 1), (paper, h - .32, 1.05, .16, (h - 1.05) * .5, .5), (crown, h, h - .34, 0, 1, 1)):
            self.quad(mat, (x, y + t, a), (x, y + lo, a), (x, y + lo, b), (x, y + t, b), [(a * r, v0), (a * r, v1), (b * r, v1), (b * r, v0)], (face, 0, 0), (n, max(1, round(t - lo))), .82)
        if cap:
            self.flat("oc_wood", min(x, x - .22 * face), z0, max(x, x - .22 * face), z1, y + h + .01, rate=1, div=(1, n), own=.6)
        self.quad("oc_shade", (x - .5 * face, y + .016, z0), (x - .5 * face, y + .016, z1), (x + .6 * face, y + .016, z1), (x + .6 * face, y + .016, z0), [(.5, .5), (.5, .5), (.98, .5), (.98, .5)], (0, 1, 0))

    def doorway(self, x, z, y=0.0, h=2.2, w=1.24, kind="open"):
        """A doorway in a wall at z: a frame, and what's in it. x is its middle."""
        if kind == "open":
            self.quad("oc_void", (x - w / 2, y + h, z - .9), (x - w / 2, y, z - .9), (x + w / 2, y, z - .9), (x + w / 2, y + h, z - .9), n=(0, 0, 1))
            for s in (-1, 1):
                self.quad("oc_dark", (x + s * w / 2, y + h, z - .9), (x + s * w / 2, y, z - .9), (x + s * w / 2, y, z), (x + s * w / 2, y + h, z), n=(-s, 0, 0))
            self.flat("oc_floor_dk", x - w / 2, z - .95, x + w / 2, z, y, own=.5)
            with self.at(x - w / 2 + .05, y, z - .08, yaw=-68):             # the door itself, standing open
                self.quad("oc_door", (0, h - .06, 0), (0, 0, 0), (w - .1, 0, 0), (w - .1, h - .06, 0), n=(0, 0, 1))
        else:
            self.quad("oc_door" if kind == "shut" else "oc_door_bd", (x - w / 2, y + h, z + .03), (x - w / 2, y, z + .03), (x + w / 2, y, z + .03), (x + w / 2, y + h, z + .03), n=(0, 0, 1))
        for s in (-1, 1):
            self.box("oc_wood", .16, h + .1, .18, y, x + s * (w / 2 + .06), z + .05)
        self.box("oc_wood", w + .5, .20, .26, y + h, x, z + .06)

    def stairs(self, x0, x1, z0, z1, high, low, runner=True, rails=True, mat="oc_floor"):
        """A flight that climbs away from the camera, from low at z1 to high at z0, in broad treads."""
        n = round((z1 - z0) * 4 / 3)
        t = (z1 - z0) / n
        rise = (high - low) / n
        cx = (x0 + x1) / 2
        rw = min(1.0, (x1 - x0) / 2 - .5)
        k = max(1, round(x1 - x0))
        for i in range(n):
            zz, y = z1 - i * t, low + rise * (i + 1)
            self.quad("oc_wood", (x0, y, zz), (x0, y - rise, zz), (x1, y - rise, zz), (x1, y, zz), [(x0, 0), (x0, rise), (x1, rise), (x1, 0)], (0, 0, 1), (k, 1), .42)
            self.flat(mat, x0, zz - t, x1, zz + .05, y, div=(k, 1), own=1.35)
            self.flat("oc_shade", x0, zz - t, x1, zz - t + .30, y + .004, [(.5, .5), (.5, .95), (.5, .95), (.5, .5)], div=(1, 1))
            self.quad("oc_wood", (x0, y + .005, zz + .05), (x0, y - .13, zz + .05), (x1, y - .13, zz + .05), (x1, y + .005, zz + .05), [(x0, 0), (x0, .1), (x1, .1), (x1, 0)], (0, .5, 1), (k, 1), 2.1)
            if runner:
                v = i * t * .5 + (i * rise * .5)
                self.quad("oc_runner", (cx - rw, y + .012, zz - t), (cx - rw, y + .012, zz + .055), (cx + rw, y + .012, zz + .055), (cx + rw, y + .012, zz - t), [(0, -v - t * .5), (0, -v), (1, -v), (1, -v - t * .5)], (0, 1, 0), (2, 1), 1.2)
                self.quad("oc_runner", (cx - rw, y + .012, zz + .056), (cx - rw, y - rise, zz + .01), (cx + rw, y - rise, zz + .01), (cx + rw, y + .012, zz + .056), [(0, -v), (0, -v + rise * .5), (1, -v + rise * .5), (1, -v)], (0, .2, 1), (2, 1), .42)
        for s, x in ((-1, x0), (1, x1)):
            self.quad("oc_panel", (x, high, z0), (x, low - .2, z0), (x, low - .2, z1), (x, low, z1), [(0, 0), (0, high - low), (z1 - z0, high - low), (z1 - z0, high - low)], (s, 0, 0), (round(z1 - z0), 1), .8)
            if rails:
                self.rail([(x, low + .05, z1 + .1), (x, high + .05, z0)], posts=(True, False))

    def side_steps(self, x0, x1, z0, z1, a, b, mat="oc_floor", runner=None):
        """Steps that climb or fall from left to right, seen from the side: each one in its own light, with a lip and a shadow."""
        n = max(2, round((x1 - x0) * 1.5))
        w, rise, k = (x1 - x0) / n, (b - a) / n, round(z1 - z0)
        for i in range(n):
            x, y = x0 + i * w, a + rise * (i + .5)
            self.flat(mat, x, z0, x + w, z1, y, div=(1, k), own=(1.30, 1.02)[i % 2])
            edge = x + w if rise < 0 else x                 # the side people step off
            lip = edge - .10 if rise < 0 else edge
            self.flat("oc_wood", lip, z0, lip + .10, z1, y + .012, rate=1, div=(1, k), own=2.0)
            foot = edge if rise < 0 else edge - .30
            yy = y + rise if rise < 0 else y - rise
            if x0 <= foot < x1:
                self.quad("oc_shade", (foot, yy + .014, z0), (foot, yy + .014, z1), (foot + .30, yy + .014, z1), (foot + .30, yy + .014, z0), [(.5, .5), (.5, .5), (.95, .5), (.95, .5)] if rise < 0 else [(.95, .5), (.95, .5), (.5, .5), (.5, .5)], (0, 1, 0))
            self.quad("oc_wood", (edge, max(y, yy), z0), (edge, min(y, yy), z0), (edge, min(y, yy), z1), (edge, max(y, yy), z1), [(0, 0), (0, .3), (k, .3), (k, 0)], (1 if rise < 0 else -1, 0, 0), (k, 1), .5)
            self.quad("oc_wood", (x, y, z1), (x, min(a, b) - .02, z1), (x + w, min(a, b) - .02, z1), (x + w, y, z1), [(0, 0), (0, 1), (w, 1), (w, 0)], (0, 0, 1), own=.7)
            if runner:
                self.quad("oc_runner", (x, y + .016, runner - .95), (x, y + .016, runner + .95), (x + w, y + .016, runner + .95), (x + w, y + .016, runner - .95), [(0, x * .5), (1, x * .5), (1, (x + w) * .5), (0, (x + w) * .5)], (0, 1, 0), (1, 2), (1.25, .95)[i % 2])

    def rail(self, pts, posts=(True, True), h=.95, gone=()):
        """A turned banister along a line of points. gone: which balusters are missing."""
        for (a, b) in zip(pts, pts[1:]):
            ln = math.hypot(b[0] - a[0], b[2] - a[2])
            n = max(1, round(ln / .42))
            for i in range(n):
                t = (i + .5) / n
                p = mix(a, b, t)
                if (round(p[0]), round(p[2])) in gone:
                    continue
                with self.at(*p):
                    self.box("oc_wood", .08, h - .06, .08, own=1.1)
            along_x = abs(a[0] - b[0]) >= abs(a[2] - b[2])
            for q, y, t in ((.15, h, .10), (.10, .10, .06)):
                o = (0, q / 2) if along_x else (q / 2, 0)
                m = max(1, round(ln))
                p, r = (a[0], a[1] + y, a[2]), (b[0], b[1] + y, b[2])
                g = [(p[0] - o[0], p[1], p[2] - o[1]), (p[0] + o[0], p[1], p[2] + o[1]), (r[0] + o[0], r[1], r[2] + o[1]), (r[0] - o[0], r[1], r[2] - o[1])]
                self.quad("oc_wood", *g, [(0, 0), (0, .15), (ln, .15), (ln, 0)], (0, 1, 0), (1, 1) if m < 2 else (1, 1), 1.35)
                self.quad("oc_wood", g[1], (g[1][0], g[1][1] - t, g[1][2]), (g[2][0], g[2][1] - t, g[2][2]), g[2], [(0, 0), (0, t), (ln, t), (ln, 0)], (0, 0, 1), own=1.0)
        for on, p in zip(posts, (pts[0], pts[-1])):
            if on:
                with self.at(*p):
                    self.box("oc_wood", .22, h + .18, .22)
                    self.tube("oc_wood", [(.06, h + .18), (.14, h + .28), (.13, h + .38), (.02, h + .46)], 8, own=1.2)

    def hole(self, x, z, r, y=0.0, d=.8):
        """A gap where the boards have given way."""
        self.quad("oc_hole", (x - r, y + .02, z - r * d), (x - r, y + .02, z + r * d), (x + r, y + .02, z + r * d), (x + r, y + .02, z - r * d), n=(0, 1, 0), div=(2, 2))
        for a, b, t in ((-.55, -.35, 20), (.5, .3, -35), (.1, -.62, 70)):
            with self.at(x + a * r, y + .05, z + b * r * d, yaw=t, roll=9):
                self.box("oc_wood", .8, .05, .16)

    def decal(self, mat, x, y, z, w, h, turn=False):
        """Something on a wall: x is its middle, y its foot."""
        uv = ((1, 0), (1, 1), (0, 1), (0, 0)) if turn else ((0, 0), (0, 1), (1, 1), (1, 0))
        self.quad(mat, (x - w / 2, y + h, z), (x - w / 2, y, z), (x + w / 2, y, z), (x + w / 2, y + h, z), uv, (0, 0, 1), (max(1, round(w)), max(1, round(h))))

    def spill(self, mat, x, z, w, d, y=.018, yaw=0):
        """Something flat on the floor."""
        with self.at(x, y, z, yaw=yaw):
            self.quad(mat, (-w / 2, 0, -d / 2), (-w / 2, 0, d / 2), (w / 2, 0, d / 2), (w / 2, 0, -d / 2), n=(0, 1, 0), div=(max(1, round(w)), max(1, round(d))))

    def shadow_at(self, x, z, w, d, y=0.0):
        with self.at(x, y, z):
            self.shadow(w, d)

    def shadow(self, w, d, y=.012):
        self.quad("oc_shade", (-w / 2, y, -d / 2), (-w / 2, y, d / 2), (w / 2, y, d / 2), (w / 2, y, -d / 2), n=(0, 1, 0))

    def web(self, x, y, z, s=1.1, left=True):
        uv = ((0, 0), (0, 1), (1, 1), (1, 0)) if left else ((1, 0), (1, 1), (0, 1), (0, 0))
        k = x if left else x - s
        self.quad("oc_web", (k, y, z + .12), (k, y - s, z + .12), (k + s, y - s, z + .12), (k + s, y, z + .12), uv, (0, 0, 1))

    # -- light you can see -------------------------------------------------------------------------------------------------------
    def fire(self, x, y, z, s=1.0, lit=True, reach=4.2, power=.95, halo=1.7):
        """lit: False, "warm" for an ordinary candle, anything else for a violet one."""
        if not lit:
            return
        warm = lit == "warm"
        self.quad("oc_candle" if warm else "oc_flame", (x - .16 * s, y + .62 * s, z - .03), (x - .16 * s, y, z + .03), (x + .16 * s, y, z + .03), (x + .16 * s, y + .62 * s, z - .03), n=(0, 0, 1))
        h = halo * s / 2
        self.quad("oc_warm" if warm else "oc_glow", (x - h, y + .22 * s + h * .8, z - h * .5 + .1), (x - h, y + .22 * s - h * .8, z + h * .5 + .1), (x + h, y + .22 * s - h * .8, z + h * .5 + .1), (x + h, y + .22 * s + h * .8, z - h * .5 + .1), n=(0, 0, 1))
        if power:
            self.light(x, y + .3, z + .25, WARM if warm else VIOLET, reach, power * (.85 if warm else 1))

    def moonlight(self, x, z, w, d, y=.0, lean=.0, top=None, power=1.0):
        """The window's shape on the floor, and the beam that carries it."""
        self.quad("oc_moon", (x - w / 2 - lean, y + .026, z - d / 2), (x - w / 2, y + .026, z + d / 2), (x + w / 2, y + .026, z + d / 2), (x + w / 2 - lean, y + .026, z - d / 2), n=(0, 1, 0))
        for a in (-.26, .22):
            if top:
                tx, ty, tz = top
                self.quad("oc_shaft", (tx + a * w - w * .2, ty, tz), (x + a * w - w * .22, y + .05, z + d * .2), (x + a * w + w * .22, y + .05, z + d * .2), (tx + a * w + w * .2, ty, tz), n=(0, 0, 1))
        self.light(x, y + 1.6, z, MOON, max(w, d) * .95 + 1.5, power)

    # -- furniture (each stands on its own origin, facing the camera) ------------------------------------------------------------
    def chair(self, mat="oc_wood", seat="oc_wood"):
        for x in (-.24, .24):
            for z in (-.24, .24):
                self.box(mat, .08, .46 if z > 0 else 1.18, .08, 0, x, z)
        self.box(mat, .60, .09, .60, .44, top=seat)
        self.box(mat, .50, .16, .06, .98, 0, -.24)
        self.box(mat, .50, .12, .06, .70, 0, -.24)

    def table(self, w, d, h=.85, cloth=True):
        for x in (-w / 2 + .15, w / 2 - .15):
            for z in (-d / 2 + .15, d / 2 - .15):
                self.box("oc_wood", .14, h, .14, 0, x, z)
        self.box("oc_wood", w, .10, d, h - .05)
        if cloth:
            n = max(2, round(w * 1.4))
            self.quad("oc_cloth", (-w / 2 - .05, h + .07, -d / 2 - .05), (-w / 2 - .05, h + .07, d / 2 + .05), (w / 2 + .05, h + .07, d / 2 + .05), (w / 2 + .05, h + .07, -d / 2 - .05), [(0, 0), (0, d * .5), (w * .5, d * .5), (w * .5, 0)], (0, 1, 0), (max(1, round(w)), max(1, round(d))))
            for i in range(n):                        # the hem, uneven
                a, b = -w / 2 - .05 + (w + .1) * i / n, -w / 2 - .05 + (w + .1) * (i + 1) / n
                p, q = h - .34 - .12 * math.sin(i * 2.1), h - .34 - .12 * math.sin((i + 1) * 2.1)
                self.quad("oc_cloth", (a, h + .07, d / 2 + .05), (a, p, d / 2 + .09), (b, q, d / 2 + .09), (b, h + .07, d / 2 + .05), [(a * .5, 0), (a * .5, .24), (b * .5, .24), (b * .5, 0)], (0, 0, 1), own=.8)
            for s in (-1, 1):
                self.quad("oc_cloth", (s * (w / 2 + .05), h + .07, -d / 2), (s * (w / 2 + .08), h - .36, -d / 2), (s * (w / 2 + .08), h - .36, d / 2), (s * (w / 2 + .05), h + .07, d / 2), [(0, 0), (0, .24), (d * .5, .24), (d * .5, 0)], (s, 0, 0), own=.7)

    def shelf(self, w=2.0, h=2.6, d=.55, rows=3, full=True):
        self.shadow(w * 1.25, d * 2.6)
        self.box("oc_wood", w, h, d, own=.8)
        for i in range(rows):
            y0, y1 = .12 + (h - .22) * i / rows, .12 + (h - .22) * (i + 1) / rows
            o = .31 * i + self.r.random()
            if full or i:
                self.quad("oc_books", (-w / 2 + .07, y1, d / 2 + .015), (-w / 2 + .07, y0, d / 2 + .015), (w / 2 - .07, y0, d / 2 + .015), (w / 2 - .07, y1, d / 2 + .015), [(o, 0), (o, 1), (o + w * .5, 1), (o + w * .5, 0)], (0, 0, 1), (max(1, round(w)), 1))
        self.box("oc_wood", w + .14, .12, d + .14, h, own=1.2)

    def book(self, open_=False, cell=6):
        if open_:
            for s in (-1, 1):
                self.quad("oc_col", (s * .02, .06, -.16), (s * .02, .06, .16), (s * .30, .03, .16), (s * .30, .03, -.16), [(.06, .06)] * 4, (0, 1, 0))
        else:
            self.box("oc_col", .30, .11, .38, cell=cell)
            self.box("oc_col", .27, .07, .012, .02, .012, .194, cell=1)          # the pages
            self.box("oc_col", .05, .112, .385, 0, -.13, cell=5)

    def candle(self, h=.3, lit=True, power=.0, s=.55, reach=3.4):
        self.tube("oc_col", [(.07, 0), (.055, h)], 6, cell=0)
        self.fire(0, h - .02, 0, s, lit, reach, power, 1.5)

    def candelabra(self, lit=True, tall=.0, power=.8):
        """Five arms of brass. tall raises it on a stand."""
        if tall:
            self.shadow(1.0, 1.0)
            self.tube("oc_col", [(.30, 0), (.26, .08), (.06, .16), (.05, tall)], 8, cell=2)
        else:
            self.tube("oc_col", [(.18, 0), (.05, .08)], 8, cell=2)
        t = tall
        self.tube("oc_col", [(.05, t), (.04, t + .42)], 6, cell=3)
        for i, x in enumerate((-.42, -.21, 0, .21, .42)):
            y = t + .30 + (.10 if x == 0 else 0) + .04 * (abs(x) < .3)
            if x:
                self.box("oc_col", abs(x), .05, .05, t + .26, x / 2, cell=3)
            self.box("oc_col", .12, .04, .12, y, x, cell=3)
            with self.at(x, y + .04, 0):
                self.candle(.22 - .05 * (i % 2), lit, power if i == 2 else 0, .5, 4.4)

    def sconce(self, x, y, z, lit=True, power=.85, reach=4.4):
        with self.at(x, y, z):
            self.box("oc_col", .20, .34, .05, 0, 0, .03, cell=2)
            self.box("oc_col", .08, .06, .24, .06, 0, .14, cell=3)
            with self.at(0, .12, .26):
                self.candle(.18, lit, power, .62, reach)

    def chandelier(self, lit=True, broken=False, power=1.2):
        """Two rings of brass and candles. Broken, half its arms are gone."""
        n = 8
        self.tube("oc_col", [(.05, -.15), (.22, 0), (.14, .22), (.26, .36), (.06, .62), (.05, .9)], 8, cell=2)
        for i in range(n):
            if broken and i in (2, 5):
                continue
            a = 2 * math.pi * (i + .3) / n
            with self.at(0, 0, 0, yaw=math.degrees(a)):
                self.box("oc_col", .07, .07, 1.25, .10, 0, .72, cell=3)
                self.box("oc_col", .20, .05, .20, .22, 0, 1.32, cell=2)
                self.box("oc_col", .06, .12, .06, .12, 0, 1.32, cell=3)
                with self.at(0, .27, 1.32):
                    self.tube("oc_col", [(.06, 0), (.05, .20)], 6, cell=0)
        for i in range(16):                           # the hoop that holds the arms, and the chains up to the boss
            a, b = 2 * math.pi * i / 16, 2 * math.pi * (i + 1) / 16
            p, q = (math.sin(a) * .92, math.cos(a) * .92), (math.sin(b) * .92, math.cos(b) * .92)
            for y0, y1, o in ((.20, .10, 1.5),):
                self.quad("oc_col", (p[0], y0, p[1]), (p[0], y1, p[1]), (q[0], y1, q[1]), (q[0], y0, q[1]), [(.62, .12)] * 4, (math.sin(a), .3, math.cos(a)), own=o * (.75, 1.05, .6, .9)[i % 4])
                self.quad("oc_col", (p[0] * .92, y0, p[1] * .92), (p[0], y0, p[1]), (q[0], y0, q[1]), (q[0] * .92, y0, q[1] * .92), [(.62, .12)] * 4, (0, 1, 0), own=(1.15, 1.6, .85, 1.35)[i % 4])
            if i % 4 == 0 and not broken:
                self.quad("oc_iron", (p[0] * .10, 1.1, p[1] * .10), (p[0], .2, p[1]), (p[0] + .05, .2, p[1]), (p[0] * .10 + .05, 1.1, p[1] * .10), [(0, 0), (0, 1), (.1, 1), (.1, 0)], (0, 0, 1), own=1.2)
        if lit:
            for i in range(n):
                a = 2 * math.pi * (i + .3) / n
                self.fire(math.sin(a) * 1.32, .44, math.cos(a) * 1.32, .55, True, 0, 0, 1.4)
            self.light(0, .2, 0, VIOLET, 11, power)
        for i in range(0, n, 2):                      # crystal
            a = 2 * math.pi * i / n
            self.box("oc_col", .07, .16, .07, -.16, math.sin(a) * .34, math.cos(a) * .34, cell=9)

    def window(self, x, y, z, w=1.7, h=3.4, drapes=True):
        self.quad("oc_window", (x - w / 2, y + h, z + .03), (x - w / 2, y, z + .03), (x + w / 2, y, z + .03), (x + w / 2, y + h, z + .03), n=(0, 0, 1))
        self.box("oc_wood", w + .5, .14, .34, y - .12, x, z + .12, own=1.3)
        if drapes:
            for s in (-1, 1):
                a, b = x + s * (w / 2 - .30), x + s * (w / 2 + .42)
                a, b = min(a, b), max(a, b)
                self.quad("oc_curtain", (a, y + h + .3, z + .16), (a, y - .35, z + .22), (b, y - .35, z + .22), (b, y + h + .3, z + .16), ((0, 0), (0, 1), (1, 1), (1, 0)) if s < 0 else ((1, 0), (1, 1), (0, 1), (0, 0)), (0, 0, 1), (1, 3))
            self.box("oc_col", w + 1.3, .09, .09, y + h + .26, x, z + .18, cell=2)

    def picture(self, x, y, z, kind=0, s=1.1, tilt=0):
        with self.at(x, y + s / 2, z, roll=tilt):
            self.quad(f"oc_face{kind}", (-s / 2, s / 2, .05), (-s / 2, -s / 2, .05), (s / 2, -s / 2, .05), (s / 2, s / 2, .05), n=(0, 0, 1), own=1.15)
            self.box("oc_col", s + .06, s + .06, .04, -s / 2 - .03, 0, .02, cell=2)

    def clock(self):
        self.shadow(1.3, 1.1)
        self.box("oc_wood", .86, .34, .56)
        self.box("oc_wood", .66, 1.5, .44, .34)
        self.box("oc_wood", .84, .86, .54, 1.84)
        self.quad("oc_clock", (-.34, 2.62, .285), (-.34, 1.92, .285), (.34, 1.92, .285), (.34, 2.62, .285), n=(0, 0, 1), own=1.3)
        self.quad("oc_void", (-.20, 1.70, .23), (-.20, .50, .23), (.20, .50, .23), (.20, 1.70, .23), n=(0, 0, 1))
        with self.at(.04, 1.62, .24, roll=7):
            self.box("oc_col", .03, .72, .02, -.72, cell=3)
            self.box("oc_col", .20, .20, .03, -.86, cell=3)
        self.box("oc_wood", .98, .12, .66, 2.70, own=1.2)

    def bed(self, linen="oc_linen", lump=False, quilt=None):
        self.shadow(2.1, 3.0)
        self.box("oc_wood", 1.7, 1.30, .14, 0, 0, -1.2)
        self.box("oc_wood", 1.7, .80, .14, 0, 0, 1.2)
        self.box("oc_wood", 1.6, .34, 2.3, .10)
        self.box(linen, 1.5, .22, 2.26, .42)
        self.box("oc_linen", .9, .16, .5, .62, 0, -.84, own=1.1)
        q = quilt or linen
        self.box(q, 1.6, .10, 1.5, .62, 0, .36)
        if lump:                                      # somebody's shape, under the sheet
            for z, w, h in ((-.62, .36, .30), (-.28, .74, .26), (.12, .66, .24), (.55, .52, .20), (.92, .44, .20)):
                self.box("oc_linen", w, h, .44, .66, .04 * math.sin(z * 9), z, own=1.05)

    def sheeted(self, w=1.2, d=.9, h=1.3, back=.5):
        """A chair or a settee under a dust sheet. In this light it could be anything."""
        self.shadow(w * 1.6, d * 1.7)
        n = 7
        top = [(-w / 2 + w * i / n) for i in range(n + 1)]
        ht = lambda t: h * (1 - .16 * (2 * t / w) ** 4) + .04 * math.sin(t * 9)  # noqa: E731
        for a, b in zip(top, top[1:]):
            ua, ub = a + 3, b + 3
            f = lambda t: .10 * math.sin(t * 13 + h * 5)  # noqa: E731
            m = h * .52
            self.quad("oc_linen", (a, ht(a), -d / 2), (a, ht(a), -d / 2 + d * back * .4), (b, ht(b), -d / 2 + d * back * .4), (b, ht(b), -d / 2), [(ua, 0), (ua, .2), (ub, .2), (ub, 0)], (0, 1, 0))
            self.quad("oc_linen", (a, ht(a), -d / 2 + d * back * .4), (a, m, d * .10), (b, m, d * .10), (b, ht(b), -d / 2 + d * back * .4), [(ua, .2), (ua, .8), (ub, .8), (ub, .2)], (0, .35, 1))
            self.quad("oc_linen", (a, m, d * .10), (a, m - .06, d / 2), (b, m - .06, d / 2), (b, m, d * .10), [(ua, .8), (ua, 1.2), (ub, 1.2), (ub, .8)], (0, 1, .2))
            self.quad("oc_linen", (a, m - .06, d / 2), (a * 1.08, .02, d / 2 + .10 + f(a)), (b * 1.08, .02, d / 2 + .10 + f(b)), (b, m - .06, d / 2), [(ua, 1.2), (ua, 1.8), (ub, 1.8), (ub, 1.2)], (0, 0, 1), own=.85)
        for s in (-1, 1):
            self.quad("oc_linen", (s * w / 2, h * .84, -d / 2), (s * w * .54, .02, -d / 2), (s * w * .54, .02, d / 2 + .1), (s * w / 2, h * .50, d / 2), [(0, 0), (0, 1), (1, 1), (1, .4)], (s, 0, 0), own=.7)

    def crate(self, s=.9):
        self.shadow(s * 1.5, s * 1.5)
        self.box("oc_oak", s, s, s, own=.72)
        for y in (.02, s - .16):
            self.box("oc_wood", s + .06, .14, s + .06, y)

    def urn(self, dead=True):
        """A planter. Whatever grew in it died a long time ago."""
        self.shadow(1.0, 1.0)
        self.tube("oc_stone", [(.24, 0), (.20, .12), (.38, .50), (.42, .62), (.36, .64)], 8, cap="oc_dark")
        for k in range(5):
            a = k * 1.3
            with self.at(math.sin(a) * .08, .6, math.cos(a) * .08, yaw=math.degrees(a), pitch=14 + 7 * (k % 3), roll=6):
                self.box("oc_col", .035, .60 + .16 * (k % 3), .035, cell=5)
                self.box("oc_col", .22, .03, .03, .38 + .1 * (k % 2), .08, cell=5)

    def fireplace(self, lit=False):
        for s in (-1, 1):
            self.box("oc_stone", .5, 2.0, .7, 0, s * 1.35, .1)
        self.box("oc_stone", 3.6, .34, .95, 1.95, 0, .15, own=1.2)
        self.box("oc_stone", 2.4, 1.9, .5, 2.28, 0, -.05)
        self.quad("oc_void", (-1.1, 1.95, .12), (-1.1, 0, .12), (1.1, 0, .12), (1.1, 1.95, .12), n=(0, 0, 1))
        self.box("oc_stone", 3.2, .10, .9, 0, 0, .8, own=.9)
        for x, a in ((-.4, 14), (.35, -10), (0, 3)):
            with self.at(x, .10, .42, yaw=a + 90):
                self.box("oc_wood", .16, .16, .9, own=.6)
        if lit:
            for x, s in ((-.55, 1.5), (0, 2.3), (.5, 1.7), (-.25, 1.2), (.28, 1.3)):
                self.fire(x, .2, .36 + .06 * s, s, True, 0, 0, 1.0)
            self.light(0, .9, 1.2, VIOLET, 8, 1.35)

    def television(self, on=True):
        self.box("oc_wood", 1.7, .55, .7)
        self.box("oc_iron", 1.36, 1.10, .62, .55, own=.8)
        self.quad("oc_static" if on else "oc_void", (-.54, 1.56, .325), (-.54, .72, .325), (.42, .72, .325), (.42, 1.56, .325), n=(0, 0, 1))
        self.box("oc_col", .08, .08, .04, 1.36, .55, .32, cell=3)
        self.box("oc_col", .08, .08, .04, 1.18, .55, .32, cell=3)
        for s in (-1, 1):
            with self.at(0, 1.62, 0, roll=26 * s):
                self.box("oc_col", .03, .62, .03, cell=5)
        if on:
            self.quad("oc_lampglow", (-1.6, 2.5, .5), (-1.6, -.1, .9), (1.5, -.1, .9), (1.5, 2.5, .5), n=(0, 0, 1))
            self.light(0, 1.1, 1.1, TV, 6.0, 1.25)

    def horse(self):
        """A rocking horse."""
        self.shadow(1.6, .9)
        for z in (-.2, .2):
            for a, b in ((-.65, 10), (-.22, 3), (.22, -3), (.65, -10)):
                with self.at(a, .05 + .06 * abs(a), z, roll=-b):
                    self.box("oc_col", .46, .07, .08, cell=6)
        for x in (-.34, .34):
            for z in (-.16, .16):
                self.box("oc_oak", .09, .50, .09, .08, x, z)
        self.box("oc_oak", .92, .34, .36, .54, own=1.1)
        self.box("oc_col", .34, .06, .40, .86, cell=6)
        with self.at(.44, .72, 0, roll=-28):
            self.box("oc_oak", .22, .56, .24, own=1.1)
            self.box("oc_col", .08, .50, .10, .06, -.14, cell=12)
        with self.at(.66, 1.16, 0, roll=-12):
            self.box("oc_oak", .42, .22, .22, own=1.1)
            self.box("oc_col", .05, .05, .24, .10, .05, cell=15)
        with self.at(-.48, .74, 0, roll=30):
            self.box("oc_col", .08, .40, .10, -.30, cell=12)

    def doll(self):
        """Sat against something, looking at you."""
        self.shadow(.8, .8)
        self.tube("oc_col", [(.26, 0), (.20, .16), (.10, .40)], 8, cell=10)
        self.tube("oc_col", [(.06, .40), (.17, .48), (.19, .62), (.13, .76), (.02, .80)], 8, cell=12)
        self.tube("oc_col", [(.205, .60), (.205, .70), (.12, .82), (.02, .84)], 8, cell=5)
        for s in (-1, 1):
            self.box("oc_col", .05, .06, .02, .60, s * .07, .185, cell=15)
            self.box("oc_col", .08, .06, .32, .02, s * .11, .28, cell=12)

    def sofa(self, mat="oc_curtain"):
        self.shadow(2.6, 1.5)
        self.box("oc_wood", 2.1, .24, .84, .06)
        self.box("oc_quilt", 1.9, .24, .72, .30, 0, .06, own=.55)
        self.box("oc_quilt", 2.1, .66, .22, .30, 0, -.36, own=.5)
        for s in (-1, 1):
            self.box("oc_quilt", .22, .46, .84, .30, s * 1.0, own=.5)

    def desk(self):
        self.shadow(2.2, 1.3)
        self.box("oc_wood", 1.7, .10, .8, .82)
        for s in (-1, 1):
            self.box("oc_wood", .44, .82, .7, 0, s * .58)
            for y in (.12, .46):
                self.box("oc_col", .10, .05, .03, y + .12, s * .58, .36, cell=3)

    def lamp(self, lit=True, power=1.0):
        """A standing lamp with a warm shade."""
        self.shadow(.9, .9)
        self.tube("oc_wood", [(.24, 0), (.06, .10), (.05, 1.25)], 8)
        self.tube("oc_col", [(.34, 1.20), (.20, 1.66)], 8, cell=0 if lit else 1, own=2.6 if lit else .8)
        if lit:
            self.quad("oc_warm", (-1.1, 2.4, -.3), (-1.1, .5, .5), (1.1, .5, .5), (1.1, 2.4, -.3), n=(0, 0, 1))
            self.light(0, 1.5, .5, WARM, 7.0, power)

    def cabinet(self, w=1.6, h=2.1):
        self.shadow(w * 1.3, 1.2)
        self.box("oc_wood", w, h, .62)
        for s in (-1, 1):
            self.quad("oc_door", (s * w / 4 - w / 4 + .05, h - .1, .325), (s * w / 4 - w / 4 + .05, .12, .325), (s * w / 4 + w / 4 - .05, .12, .325), (s * w / 4 + w / 4 - .05, h - .1, .325), n=(0, 0, 1))
        self.box("oc_wood", w + .12, .12, .74, h, own=1.2)

    # -- output ----------------------------------------------------------------------------------------------------------------
    def model(self, name, cx=0):
        order = sorted(self.parts, key=lambda m: (m in SOFT, m in ("oc_shaft", "oc_glow", "oc_lampglow", "oc_warm"), m))      # see-through things last, light over shadow
        meshes = [{"name": m, "material": m, **{k: v for k, v in self.parts[m].items()}} for m in order]
        for me in meshes:
            me["colors"] = [[255] * 3 if c is None else self.shade(*c) for c in me["colors"]]      # now every light is in its place
            me["positions"] = [(p[0] - cx, p[1], p[2]) for p in me["positions"]]
        return nsbmd.build_bmd([nsbmd.mesh_to_model({"name": name, "materials": [dict(self.defs[m]) for m in order], "meshes": meshes}, (0, 0))])
