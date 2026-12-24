#!/usr/bin/env python3
"""Verity Bluffs blockout: one sea cliff cut by one river, with no decoration (MAP_682..685).

This is the shape of the route only: heights, cliffs, water, trail, steps and the buildings that set its scale. It exists so
height and continuity can be judged before any art goes in (see the structure gate in the gen5-route-redesign skill).

    Overlook 5 -> shelf 6 -> brow 7 -> crest 9 -> high bridge 8 -> hollow 3 -> windmill head 10 -> gate 5

Everything works in route-local tiles: x 0..127 (world = +32), z 0..31 (world = +640). Heights are in tiles. Every tile has four
corner heights, cliffs are drawn wherever an edge stands above its neighbour's, and the collision plates come from the same
numbers, so the ground you stand on is the ground you see.

  ~/.venvs/desmume/bin/python tools/verity_bluffs/build_blockout.py            # write the four chunks and the event positions
  ~/.venvs/desmume/bin/python tools/verity_bluffs/build_blockout.py --print    # layout map and height map
  ~/.venvs/desmume/bin/python tools/verity_bluffs/build_blockout.py --check    # shipped files match this layout

tools/verity_bluffs/build_gen5.py still builds the previous, fully decorated route over the same files.
"""
from __future__ import annotations

import argparse
import json
from collections import deque

import build_gen5 as G5
from build_gen5 import mapdata, MeshBuilder, vb_tex
from build_canalave import sloped_z_plate
from compiler import sloped_x_plate

W, H = 128, 32
OX, OZ = 32, 640
SEA, RIVER = 0.5, 2.6
CHUNKS = [(682, 0, "vb_block_a"), (683, 32, "vb_block_b"), (684, 64, "vb_block_c"), (685, 96, "vb_block_d")]

# ---------------------------------------------------------------------------------------------------------------------------
# layout: rectangles are (x0, z0, x1, z1) with x1 / z1 exclusive; later ones win
# ---------------------------------------------------------------------------------------------------------------------------
# (rect, height, surface, walkable)
LAND = [
    # -- backdrop: the bluff steps up to the north in uneven tiers
    ((4, 0, 96, 2), 12.0, "grass", 0),
    ((4, 2, 22, 5), 10.0, "grass", 0), ((4, 5, 15, 8), 8.0, "grass", 0), ((15, 4, 24, 9), 8.0, "grass", 0),
    ((22, 2, 41, 4), 10.5, "grass", 0), ((10, 1, 17, 4), 12.0, "grass", 0),
    # -- 1. sea overlook (5): where the tower stair comes up
    ((4, 8, 15, 16), 5.0, "grass", 1), ((15, 9, 24, 21), 5.0, "grass", 1), ((5, 8, 9, 10), 6.5, "grass", 0),
    ((5, 16, 15, 18), 5.0, "grass", 1), ((6, 18, 15, 20), 5.0, "grass", 1), ((7, 20, 15, 21), 5.0, "grass", 1),
    ((3, 15, 5, 19), 2.6, "grass", 0), ((4, 18, 6, 21), 2.6, "grass", 0),
    # -- 2. shelf (6) and brow (7): the climb bends north and doubles back
    ((24, 9, 32, 19), 6.0, "grass", 1), ((22, 18, 24, 20), 5.0, "grass", 1), ((25, 19, 29, 21), 3.0, "grass", 0),
    ((24, 4, 32, 9), 7.0, "grass", 1),
    # -- 3. crest (9) over the falls, then the high bluff (8), west of the gorge
    ((32, 7, 41, 22), 8.0, "grass", 1), ((36, 4, 41, 8), 9.0, "grass", 1), ((36, 8, 41, 10), 9.0, "grass", 0),
    ((34, 22, 41, 25), 5.5, "grass", 0), ((36, 25, 41, 28), 3.4, "grass", 0),
    # -- 4. the gorge and its river, which turns east at the foot of the cliff and runs on through the hollow
    ((41, 2, 55, 4), 10.5, "grass", 0), ((41, 4, 55, 9), 8.4, "grass", 0),
    ((43, 4, 49, 9), 7.6, "river", 0), ((51, 6, 54, 9), 7.6, "river", 0), ((47, 6, 54, 7), 7.6, "river", 0),
    ((41, 9, 55, 28), RIVER, "river", 0), ((41, 22, 91, 28), RIVER, "river", 0),
    ((40, 28, 52, 30), 3.3, "grass", 0), ((52, 28, 70, 31), 3.3, "grass", 0), ((66, 27, 80, 30), 3.6, "grass", 0),
    ((80, 28, 88, 30), 3.3, "grass", 0), ((91, 23, 95, 29), 3.6, "grass", 0),
    # -- 5. east bank (8), then down in two flights to a look back at the bridge (5)
    ((55, 2, 72, 5), 10.5, "grass", 0), ((55, 5, 68, 10), 9.0, "grass", 0),
    ((55, 10, 60, 21), 8.0, "grass", 1), ((55, 21, 60, 22), 8.0, "grass", 1), ((60, 10, 64, 11), 8.0, "grass", 0),
    ((64, 10, 68, 11), 7.0, "mix", 0), ((60, 14, 64, 20), 5.5, "mix", 0),
    ((64, 11, 68, 18), 6.0, "mix", 1), ((68, 8, 72, 20), 6.0, "mix", 0), ((60, 20, 68, 23), 5.0, "mix", 1),
    ((64, 18, 65, 20), 5.0, "mix", 0),
    # -- 6. the hollow (3): sheltered, on the river, with the healer's cottage; its north wall leans in and out
    ((72, 2, 84, 5), 10.0, "grass", 0), ((84, 1, 96, 4), 9.2, "grass", 0), ((68, 5, 79, 8), 8.4, "mix", 0),
    ((79, 4, 92, 8), 7.8, "mix", 0), ((72, 8, 83, 11), 6.2, "mix", 0), ((83, 7, 92, 10), 5.6, "mix", 0), ((86, 10, 92, 11), 5.6, "mix", 0),
    ((72, 11, 88, 23), 3.0, "aut", 1), ((83, 10, 86, 11), 3.0, "aut", 1), ((72, 11, 74, 13), 4.4, "mix", 0),
    ((72, 22, 88, 23), RIVER, "river", 0), ((76, 20, 81, 22), RIVER, "river", 0), ((77, 18, 81, 20), RIVER, "river", 0),
    ((78, 17, 80, 18), RIVER, "river", 0), ((82, 22, 88, 23), 3.0, "aut", 1),
    ((88, 11, 92, 19), 5.0, "mix", 0), ((87, 11, 88, 14), 4.2, "mix", 0), ((88, 22, 92, 23), 3.0, "aut", 0),
    # -- 7. the second climb: east, north to a turn, north again, and east on to the ridge
    ((92, 12, 96, 22), 5.0, "mix", 1), ((95, 12, 96, 14), 6.0, "mix", 0), ((92, 22, 97, 23), 4.0, "mix", 0), ((96, 12, 99, 23), 6.0, "grass", 0),
    ((92, 9, 99, 12), 6.0, "grass", 1), ((90, 5, 96, 9), 7.4, "grass", 0), ((92, 3, 96, 6), 8.4, "grass", 0),
    ((99, 5, 104, 12), 7.6, "grass", 0), ((96, 2, 100, 5), 8.0, "grass", 1), ((96, 0, 104, 2), 9.4, "grass", 0),
    # -- 8. windmill head (10): the high point, a sheer headland over a sea bay; the mill stands on a knoll (11.5) above the trail
    ((99, 12, 113, 32), SEA, "sea", 0), ((99, 12, 101, 16), 4.6, "grass", 0), ((101, 12, 104, 14), 3.0, "grass", 0),
    ((104, 0, 124, 2), 8.6, "grass", 0), ((104, 2, 118, 12), 10.0, "grass", 1), ((108, 2, 114, 9), 11.5, "grass", 0),
    ((104, 12, 109, 13), 10.0, "grass", 0), ((109, 12, 113, 14), 7.4, "grass", 0),
    # -- 9. down the east side of the bay to the gate (5)
    ((118, 2, 124, 10), 8.0, "grass", 0), ((116, 10, 122, 14), 7.0, "grass", 0), ((116, 14, 118, 20), 6.0, "grass", 0),
    ((112, 14, 113, 20), 5.4, "grass", 0), ((111, 18, 113, 23), 4.0, "grass", 0), ((112, 20, 116, 23), 6.0, "grass", 1),
    ((116, 23, 119, 25), 3.4, "grass", 0),
    ((122, 6, 128, 14), 6.0, "grass", 0), ((124, 0, 128, 6), 6.0, "grass", 0),
    ((118, 14, 121, 23), 5.0, "grass", 1), ((121, 14, 128, 24), 5.0, "grass", 0), ((124, 24, 128, 32), 5.0, "grass", 0),
]

# Flights of steps: (x0, z0, x1, z1, axis, height at the low coordinate, height at the high one). Half a tile up per tile along.
STEPS = [
    (22, 15, 24, 18, "x", 5.0, 6.0),
    (27, 7, 30, 9, "z", 7.0, 6.0),
    (32, 4, 36, 7, "x", 7.0, 9.0),
    (37, 8, 40, 10, "z", 9.0, 8.0),
    (60, 11, 64, 14, "x", 8.0, 6.0),
    (65, 18, 68, 20, "z", 6.0, 5.0),
    (68, 20, 72, 23, "x", 5.0, 3.0),
    (88, 19, 92, 22, "x", 3.0, 5.0),
    (92, 12, 95, 14, "z", 6.0, 5.0),
    (96, 5, 99, 9, "z", 8.0, 6.0),
    (100, 2, 104, 5, "x", 8.0, 10.0),
    (113, 12, 116, 20, "z", 10.0, 6.0),
    (116, 20, 118, 23, "x", 6.0, 5.0),
]
# One-way hops south, one tile down: (x0, x1, z, upper, lower)
HOPS = [(30, 32, 8, 7.0, 6.0)]
BRIDGE = (41, 16, 55, 19, 8.0)

# The trail: 3 wide, one continuous line from the tower to the gate.
TRAIL = [
    (13, 15, 22, 18), (13, 18, 16, 23), (24, 15, 27, 18), (27, 9, 30, 18), (27, 4, 30, 7), (27, 4, 32, 7),
    (36, 4, 40, 7), (37, 4, 40, 8), (37, 10, 40, 19), (37, 16, 41, 19), (55, 16, 60, 19), (57, 11, 60, 19), (64, 11, 68, 14),
    (65, 11, 68, 18), (65, 20, 68, 23), (72, 20, 76, 22), (73, 14, 76, 22), (73, 14, 84, 17), (81, 14, 84, 22), (81, 19, 88, 22),
    (92, 14, 95, 22), (92, 9, 99, 12), (96, 2, 99, 5), (96, 2, 100, 5), (104, 2, 107, 5), (104, 5, 107, 12), (104, 9, 116, 12),
    (113, 20, 116, 23), (118, 17, 121, 23),
]
COBBLE = [(8, 15, 19, 20), (12, 18, 17, 21), (13, 21, 16, 23)]
# Encounter grass, always beside the trail and never on it
GRASS_ROWS = [
    (10, 10, 13), (11, 8, 14), (12, 7, 12), (13, 8, 11),
    (11, 18, 21), (12, 17, 21), (13, 18, 20),
    (11, 33, 35), (12, 33, 36), (13, 33, 36), (14, 34, 36), (15, 34, 35),
    (11, 84, 85), (12, 84, 86), (13, 84, 86), (14, 84, 87), (15, 84, 87), (16, 85, 87), (17, 85, 87),
    (4, 115, 116), (5, 114, 117), (6, 114, 117), (7, 115, 117),
]
BUILDINGS_SOLID = [(75, 11, 82, 14)]
BUILDINGS_CLEAR = (121, 14, 128, 24)

EVENTS = {   # route-local (x, z), facing; anything not listed keeps its place
    "LOCALID_VB_HIKER": (10, 17, "DIR_SOUTH", "MOVEMENT_TYPE_LOOK_SOUTH"),
    "LOCALID_VB_PICNICKER": (40, 14, "DIR_EAST", "MOVEMENT_TYPE_LOOK_EAST"),
    "LOCALID_VB_ITEM_SUPER_POTION": (34, 20, None, None),
    "LOCALID_VB_HEALER": (78, 15, "DIR_SOUTH", "MOVEMENT_TYPE_LOOK_SOUTH"),
    "LOCALID_VB_ITEM_GREAT_BALL": (61, 21, None, None),
    "LOCALID_VB_LASS": (120, 15, "DIR_EAST", "MOVEMENT_TYPE_LOOK_EAST"),
    "LOCALID_VB_SIGN_FLOAROMA": (118, 15, None, None),
}
DROPPED = {"LOCALID_ARC2_BOULDER_N"}      # the bridge is three wide now, so two boulders and the cracked rock fill it
WARPS = {(14, 22): 0x006F, (15, 22): 0x006F, (120, 18): 0x006C, (120, 19): 0x006C}
START, GATE = (14, 22), (120, 18)
SOD = {"grass": "vb_sod", "mix": "vb_sod_mix", "aut": "vb_sod_aut"}


class Layout:
    def __init__(self):
        self.h = [[(SEA,) * 4 for _ in range(W)] for _ in range(H)]          # corner heights: nw, ne, sw, se
        self.surf = [["sea"] * W for _ in range(H)]
        self.walk = [[False] * W for _ in range(H)]
        self.kind = [["flat"] * W for _ in range(H)]                          # flat / step / hop / deck
        for (x0, z0, x1, z1), h, s, walk in LAND:
            for x, z in tiles(x0, z0, x1, z1):
                self.h[z][x], self.surf[z][x], self.walk[z][x] = (h,) * 4, s, bool(walk)
        for x0, z0, x1, z1 in COBBLE:
            for x, z in tiles(x0, z0, x1, z1):
                self.h[z][x], self.surf[z][x], self.walk[z][x] = (5.0,) * 4, "cobble", True
        for x, z in tiles(13, 23, 16, 27):
            self.h[z][x], self.surf[z][x], self.walk[z][x] = (5.0,) * 4, "tower", False
        for x0, z0, x1, z1, axis, a, b in STEPS:
            for x, z in tiles(x0, z0, x1, z1):
                n, i = (x1 - x0, x - x0) if axis == "x" else (z1 - z0, z - z0)
                p, q = a + (b - a) * i / n, a + (b - a) * (i + 1) / n
                self.h[z][x] = (p, q, p, q) if axis == "x" else (p, p, q, q)
                self.surf[z][x], self.walk[z][x], self.kind[z][x] = "step", True, "step"
        for x0, x1, z, a, b in HOPS:
            for x in range(x0, x1):
                self.h[z][x], self.kind[z][x], self.walk[z][x] = (a, a, b, b), "hop", False
                self.surf[z][x] = "grass"
        x0, z0, x1, z1, self.deck = BRIDGE
        for x, z in tiles(x0, z0, x1, z1):
            self.kind[z][x], self.walk[z][x] = "deck", True
        self.grass = {(x, z) for z, a, b in GRASS_ROWS for x in range(a, b + 1)}
        self.trail = {t for r in TRAIL for t in tiles(*r)}
        for r in BUILDINGS_SOLID + [BUILDINGS_CLEAR]:
            for x, z in tiles(*r):
                self.walk[z][x] = False
        for x, z in WARPS:
            self.walk[z][x] = True
        self.block_rims()
        for x, z in sorted(self.grass):
            assert self.walk[z][x] and self.kind[z][x] == "flat" and (x, z) not in self.trail, ("grass", x, z)

    def edge(self, x, z, d):
        """The two corner heights along one side of a tile, ordered by increasing x or z, as you'd stand on it."""
        if self.kind[z][x] == "deck":
            return (self.deck, self.deck)
        nw, ne, sw, se = self.h[z][x]
        return {"n": (nw, ne), "s": (sw, se), "w": (nw, sw), "e": (ne, se)}[d]

    def level(self, x, z):
        return self.deck if self.kind[z][x] == "deck" else sum(self.h[z][x]) / 4

    def fits(self, a, b):
        """Can you walk between two neighbouring tiles without a jump in the ground?"""
        (ax, az), (bx, bz) = a, b
        d, e = {(1, 0): "ew", (-1, 0): "we", (0, 1): "sn", (0, -1): "ns"}[bx - ax, bz - az]
        return all(abs(p - q) < 1e-6 for p, q in zip(self.edge(ax, az, d), self.edge(bx, bz, e)))

    def block_rims(self):
        """Nobody steps over a cliff edge: where the ground breaks, the upper tile is the rim (steps themselves stay open)."""
        rim = set()
        for x, z in tiles(0, 0, W, H):
            for n in ((x + 1, z), (x, z + 1)):
                if n[0] >= W or n[1] >= H or not (self.walk[z][x] and self.walk[n[1]][n[0]]) or self.fits((x, z), n):
                    continue
                a, b = (x, z), n
                ka, kb = self.kind[z][x], self.kind[n[1]][n[0]]
                assert not (ka != "flat" and kb != "flat"), ("two slopes meet badly", a, b)
                rim.add(b if ka != "flat" else a if kb != "flat" else max(a, b, key=lambda t: self.level(*t)))
        for x, z in rim:
            assert (x, z) not in self.trail, ("a rim cuts the trail", x, z)
            self.walk[z][x] = False
            self.grass.discard((x, z))

    def neighbours(self, t):
        x, z = t
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a, b = x + dx, z + dz
            if not (0 <= a < W and 0 <= b < H):
                continue
            if self.kind[b][a] == "hop":
                if dz == 1:
                    yield a, b + 1
            elif self.walk[b][a]:
                yield a, b

    def reach(self, start, solid=()):
        prev, q = {start: None}, deque([start])
        while q:
            t = q.popleft()
            for n in self.neighbours(t):
                if n not in prev and n not in solid:
                    prev[n] = t
                    q.append(n)
        return prev


def tiles(x0, z0, x1, z1):
    return ((x, z) for z in range(z0, z1) for x in range(x0, x1))


# ---------------------------------------------------------------------------------------------------------------------------
# geometry
# ---------------------------------------------------------------------------------------------------------------------------
def cliff(m, a, b, top, bot, u, brow=True):
    """A rock face from the edge top[0]..top[1] down to bot[0]..bot[1], in bands so the strata keep one scale."""
    drop = max(top[0] - bot[0], top[1] - bot[1])
    n = max(1, round(drop / 1.5))
    for i in range(n):
        f, g = i / n, (i + 1) / n
        p = [t + (c - t) * f for t, c in zip(top, bot)]
        q = [t + (c - t) * g for t, c in zip(top, bot)]
        v0, v1 = (0.0, 0.62) if i == 0 and brow else (0.34, 0.90)
        if n > 1 and i == n - 1:
            v0, v1 = 0.42, 0.98
        m.quad("vb_cliff", (a[0], p[0], a[1]), (a[0], q[0], a[1]), (b[0], q[1], b[1]), (b[0], p[1], b[1]),
               [(u, v0), (u, v1), (u + .125, v1), (u + .125, v0)])


def add_ground(m, L, cx0):
    for lx, z in tiles(0, 0, 32, 32):
        x = cx0 + lx
        s, (nw, ne, sw, se), k = L.surf[z][x], L.h[z][x], L.kind[z][x]
        water = s in ("sea", "river")
        if s == "tower":
            continue
        if water:
            x0 = -14.0 if x == 0 else lx - 0.1
            m.flat("vb_stream", x0, z - 0.1 if z else 0, lx + (9 if x == W - 1 else 1.1), z + (1.05 if z == 31 else 1.1), nw,
                   (x0 * .25, z * .25, (lx + 1) * .25, (z + 1) * .25))
            if z == 31:
                m.quad("vb_stream", (x0, nw, z + 1.05), (x0, -1.2, z + 1.05), (lx + 1, -1.2, z + 1.05), (lx + 1, nw, z + 1.05),
                       [(0, 0), (0, .45), (.25, .45), (.25, 0)])
        elif k == "step":
            along_x = nw != ne
            for i in range(2):
                f = i / 2
                hi = max(nw, ne, sw, se)
                h = (nw + (ne - nw) * (f + .25)) if along_x else (nw + (sw - nw) * (f + .25))
                base = hi - 1.1
                if along_x:
                    m.box("vb_sandstone", lx + f, base, z + .01, lx + f + .5, h, z + .99, .25, .5)
                    m.box("vb_bark", lx + f + (0 if ne > nw else .42), h, z, lx + f + (.08 if ne > nw else .5), h + .015, z + 1, .1, .5)
                else:
                    m.box("vb_sandstone", lx + .01, base, z + f, lx + .99, h, z + f + .5, .5, .25)
                    m.box("vb_bark", lx, h, z + f + .42, lx + 1, h + .015, z + f + .5, .5, .1)
        else:
            mat = {"cobble": "vb_cobble"}.get(s) or ("vb_road" if (x, z) in L.trail else SOD[s])
            if (x, z) in L.grass:
                mat = "vb_brush_aut" if s == "aut" else "vb_brush"
            r = 1.0 if (x, z) in L.grass else .25 if mat.startswith("vb_sod") else .5
            u, v = (0, 0) if r == 1.0 else (lx * r, z * r)
            m.quad(mat, (lx, nw, z), (lx, sw, z + 1), (lx + 1, se, z + 1), (lx + 1, ne, z), [(u, v), (u, v + r), (u + r, v + r), (u + r, v)])
            if (x, z) in L.grass:
                m.flat("vb_tips_aut" if s == "aut" else "vb_tips", lx, z, lx + 1, z + 1, nw + .14)
        # cliffs, all the way round
        for d, o, (dx, dz), a, b in (("s", "n", (0, 1), (0, 1), (1, 1)), ("n", "s", (0, -1), (1, 0), (0, 0)),
                                     ("w", "e", (-1, 0), (0, 0), (0, 1)), ("e", "w", (1, 0), (1, 1), (1, 0))):
            nx, nz = x + dx, z + dz
            top = raw_edge(L, x, z, d)
            low = raw_edge(L, nx, nz, o) if 0 <= nx < W and 0 <= nz < H else (5.0, 5.0) if nx >= W else (SEA, SEA)
            if d in "ne":
                top, low = top[::-1], low[::-1]
            if max(t - q for t, q in zip(top, low)) < .02 or (0 <= nx < W and 0 <= nz < H and L.surf[nz][nx] == "tower"):
                continue
            if water and top[0] - low[0] < 1 and s == (L.surf[nz][nx] if 0 <= nx < W and 0 <= nz < H else "sea"):
                continue
            pa, pb = (lx + a[0], z + a[1]), (lx + b[0], z + b[1])
            cliff(m, pa, pb, top, [min(t, q) - .15 for t, q in zip(top, low)], ((x + z * 3) % 8) * .125, k != "step")
            if s in SOD and d == "s" and top[0] == top[1]:
                m.edge_strip({"grass": "vb_turf", "mix": "vb_turf_mix", "aut": "vb_turf_aut"}[s], pa, pb, top[0] + .026, 0, -.32)


def raw_edge(L, x, z, d):
    nw, ne, sw, se = L.h[z][x]
    return {"n": (nw, ne), "s": (sw, se), "w": (nw, sw), "e": (ne, se)}[d]


def add_top_risers(m, cx0):
    """The half step between a landing and the first tread below it."""
    for x0, z0, x1, z1, axis, a, b in STEPS:
        if not cx0 <= x0 < cx0 + 32:
            continue
        x0, x1, hi = x0 - cx0, x1 - cx0, max(a, b)
        if axis == "z":
            m.box("vb_sandstone", x0, hi - .5, z0 - .02, x1, hi + .004, z0 + .03, 1.5, .2)
        else:
            x = x0 if a > b else x1
            m.box("vb_sandstone", x - .03, hi - .5, z0, x + .03, hi + .004, z1, .2, 1.5)


def add_landmarks(m, mid):
    """Only what sets the scale or carries the water: the buildings stand in at their real size, undressed."""
    if mid == 682:
        for x0, x1 in ((-14, -7), (-7, 0), (0, 4.2)):
            m.flat("vb_stream", x0, -8, x1, 0, SEA, (0, 0, 1.75, 2))
        G5.stamp_spiral_tower_crown(m, 14.50, 25.65, 5.0)
        north_skirt(m, 4, 32)
    elif mid == 683:
        north_skirt(m, 0, 32)
        G5.stamp_waterfall(m, 13, 17, 4.0, 10.3, 7.60, 10.4)
        G5.stamp_waterfall(m, 11, 17, 9.0, 7.60, RIVER, 8.40)
        G5.stamp_waterfall(m, 19, 22, 9.0, 7.60, RIVER, 8.40)
        G5.stamp_stone_bridge(m, 8.8, 23.2, 16.0, 19.0, 8.02, RIVER)
    elif mid == 684:
        north_skirt(m, 0, 32)
        G5.stamp_woodland_cottage(m, 14.5, 12.5, 3.0)
        m.quad("vb_falls", (24.1, RIVER, 28.0), (24.1, SEA, 28.9), (26.9, SEA, 28.9), (26.9, RIVER, 28.0), [(0, .1), (0, 1), (1, 1), (1, .1)])
        m.quad("vb_foam", (24.0, SEA + .8, 28.8), (24.0, SEA + .03, 29.4), (27.0, SEA + .03, 29.4), (27.0, SEA + .8, 28.8), [(0, 0), (0, 1), (1, 1), (1, 0)])
    else:
        north_skirt(m, 0, 8, 9.4)
        north_skirt(m, 8, 28, 8.6)
        for x, top, low in ((0, 12.0, 9.4), (8, 9.4, 8.6)):
            for z in range(-14, 0):
                cliff(m, (x, z + 1), (x, z), (top, top), (low - .1, low - .1), (z % 8) * .125)
        G5.stamp_celestia_windmill(m, 15.0, 6.9, 11.5, tall_primary=True, sail_deg=34.0)
        G5.stamp_floaroma_gatehouse(m, 24.2, 28.4, 15.6, 22.2, 5.0)


def north_skirt(m, x0, x1, h=12.0):
    """The bluff runs on past the north edge of the map."""
    for x in range(x0, x1):
        m.flat("vb_sod", x, -14, x + 1, 0, h, (x * .25, 0, x * .25 + .25, 3.5))


# ---------------------------------------------------------------------------------------------------------------------------
# chunks and events
# ---------------------------------------------------------------------------------------------------------------------------
def permissions(L, cx0):
    grid = []
    for z in range(32):
        row = []
        for x in range(cx0, cx0 + 32):
            if (x, z) in WARPS:
                v = WARPS[x, z]
            elif L.kind[z][x] == "hop":
                v = 0x803B
            elif L.surf[z][x] == "sea":
                v = G5.TILE_WATER
            elif not L.walk[z][x]:
                v = G5.TILE_BLOCKED
            else:
                v = G5.TILE_TALL_GRASS if (x, z) in L.grass else G5.TILE_WALKABLE
            row.append(v)
        grid.append(row)
    return grid


def plates(L, cx0):
    grid = [[None] * 32 for _ in range(32)]
    slopes = []
    for lx, z in tiles(0, 0, 32, 32):
        x = cx0 + lx
        nw, ne, sw, se = L.h[z][x]
        if L.kind[z][x] == "deck":
            grid[z][lx] = L.deck
        elif nw == ne == sw == se:
            grid[z][lx] = nw
    for x0, z0, x1, z1, axis, a, b in STEPS + [(x0, z, x1, z + 1, "z", a, b) for x0, x1, z, a, b in HOPS]:
        if cx0 <= x0 < cx0 + 32:
            assert x1 <= cx0 + 32, ("steps cross a chunk", x0)
            f = sloped_x_plate if axis == "x" else sloped_z_plate
            slopes.append(f(float(x0 - cx0), float(z0), float(x1 - cx0), float(z1), a, b))
    return G5.build_bdhc_from_grid(grid, slopes)


def build(L):
    _, mat_defs, _, _ = vb_tex.pack()
    out = {}
    for mid, cx0, name in CHUNKS:
        m = MeshBuilder(mat_defs)
        add_ground(m, L, cx0)
        add_top_risers(m, cx0)
        add_landmarks(m, mid)
        bmd = m.build_bmd(name, (0, 0))
        assert len(bmd) <= 0x40000, f"MAP_{mid} model is {len(bmd)} bytes"
        out[G5.OUT_MAPS / f"map_data_{mid:03d}.bin"] = mapdata.pack(
            G5.pack_perms(permissions(L, cx0)), mapdata.write_props([]), bmd, plates(L, cx0))
    events = json.loads(G5.EVENTS_PATH.read_text())
    events["object_events"] = [o for o in events["object_events"] if o["id"] not in DROPPED]
    for o in events["object_events"]:
        if o["id"] in EVENTS:
            x, z, face, move = EVENTS[o["id"]]
            o["x"], o["z"] = x + OX, z + OZ
            if face:
                o["initial_dir"], o["movement_type"] = face, move
    out[G5.EVENTS_PATH] = (json.dumps(events, indent=4) + "\n").encode()
    return out, events


def verify(L, events):
    solid = {(x, z) for x, z, *_ in EVENTS.values()} | {(18, 15)}
    seen = L.reach(START, solid)
    assert GATE in seen, "the gate can't be reached"
    assert START in L.reach(GATE, solid), "the way back is blocked"
    assert GATE not in L.reach(START, {(48, 16), (48, 17), (48, 18)}), "the rockslide on the bridge can be walked around"
    unreached = [t for t in tiles(0, 0, W, H) if L.walk[t[1]][t[0]] and t not in seen and t not in solid]
    assert not unreached, ("walkable but unreachable", unreached[:12])
    for n, (x, z, *_) in EVENTS.items():
        assert L.walk[z][x], ("event on blocked ground", n)
        assert any(t in seen and abs(L.level(*t) - L.level(x, z)) < .01 for t in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1))), n
    for t in L.trail:
        assert L.walk[t[1]][t[0]], ("trail on blocked ground", t)
    for o in events["object_events"]:
        x, z = o["x"] - OX, o["z"] - OZ
        assert L.walk[z][x], ("event on blocked ground", o["id"], x, z)
    sea, q = {(0, 31)}, deque([(0, 31)])
    while q:
        x, z = q.popleft()
        for n in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
            if 0 <= n[0] < W and 0 <= n[1] < H and L.surf[n[1]][n[0]] == "sea" and n not in sea:
                sea.add(n)
                q.append(n)
    holes = [t for t in tiles(0, 0, W, H) if L.surf[t[1]][t[0]] == "sea" and t not in sea]
    assert not holes, ("land missing", holes[:8])
    path, t = [], GATE
    while t:
        path.append(t)
        t = seen[t]
    return path[::-1], len(seen)


def show(L):
    mark = {(x, z): n.split("_")[-1][0] for n, (x, z, *_) in EVENTS.items()}
    for x0, x1 in ((0, 64), (64, 128)):
        print("    " + "".join(str(x // 10 % 10) for x in range(x0, x1)))
        print("    " + "".join(str(x % 10) for x in range(x0, x1)))
        for z in range(H):
            row = ""
            for x in range(x0, x1):
                k, s = L.kind[z][x], L.surf[z][x]
                row += (mark.get((x, z)) or {"step": "=", "hop": "v", "deck": "H"}.get(k) or ("~" if s in ("sea", "river") else
                        "#" if not L.walk[z][x] else '"' if (x, z) in L.grass else ":" if (x, z) in L.trail else "."))
            print(f"{z:3d} {row}")
        print()
        for z in range(0, H):
            print(f"{z:3d} " + "".join("0123456789abcd"[int(L.level(x, z))] for x in range(x0, x1)))
        print()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--print", action="store_true", dest="show")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    L = Layout()
    if a.show:
        show(L)
    out, events = build(L)
    path, n = verify(L, events)
    levels = [L.level(*t) for t in path]
    print(f"{len(path) - 1} steps from tower to gate, heights {min(levels):g} to {max(levels):g}, {n} reachable tiles, {len(L.grass)} grass tiles")
    if a.check:
        stale = [p.name for p, d in out.items() if p.read_bytes() != d]
        assert not stale, f"out of date: {stale}"
        print("shipped files match the layout")
    elif not a.show:
        for p, d in out.items():
            p.write_bytes(d)
            print("wrote", p.relative_to(G5.ROOT), len(d))


if __name__ == "__main__":
    main()
