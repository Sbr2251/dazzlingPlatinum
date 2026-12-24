#!/usr/bin/env python3
"""Route 202 ground, cliffs, steps, trees and planting, built from r202_layout.py.

Everything here works in LOCAL chunk tiles (x, h, z) with h = 0 at the Sandgem and Jubilife seams; ``Face`` moves it to the
absolute coordinates the NSBMD writer wants. Cliffs are drawn inside the lower tile, so no walkable centre ever hides behind
one. Contact shadows are the stock lawn on a darker palette with a hard pixel edge, like the shadows under people and signs.
"""
from __future__ import annotations

import math

import r202_layout as L

OX, OZ = 160, 800
GRASS, TALL, FLOWER, DIRT, DIRT_EDGE = "ngrass_lm32", "nectgr_lm51", "nhana_lm52", "nsand_lm45", "nsandp_lm63"
ROCK, TIMBER = "r202_cliff", "r202_timber"
SHADE = "r202_shade"
UP = (0.0, 0.998, 0.0)


def hash01(*v) -> float:
    n = 2166136261
    for c in v:
        n = ((n ^ int(round(c * 97)) & 0xFFFFFFFF) * 16777619) & 0xFFFFFFFF
        n ^= n >> 13
    return (n & 0xFFFF) / 65535.0


def newell(pts):
    n = [0.0, 0.0, 0.0]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    return n


class Face:
    """Local-coordinate wrapper around the shared MeshBuilder with explicit facing and optional vertex normals."""

    def __init__(self, mb):
        self.mb = mb

    def poly(self, mat, pts, uvs, want=(0, 1, 0), normals=None):
        n = newell(list(pts))
        if n[0] * want[0] + n[1] * want[1] + n[2] * want[2] < 0:
            pts, uvs = [pts[0], *reversed(pts[1:])], [uvs[0], *reversed(uvs[1:])]
            normals = normals and [normals[0], *reversed(normals[1:])]
        world = [(OX + x, h, OZ + z) for x, h, z in pts]
        (self.mb.quad if len(pts) == 4 else self.mb.tri)(mat, *world, list(uvs))
        if normals:
            me = self.mb.meshes[mat]
            me["normals"][-len(pts):] = [list(v) for v in normals]

    def box(self, mat, x0, h0, z0, x1, h1, z1, **kw):
        self.mb.box(mat, OX + x0, h0, OZ + z0, OX + x1, h1, OZ + z1, **kw)

    def beam(self, mat, a, b, r):
        self.mb.beam(mat, (OX + a[0], a[1], OZ + a[2]), (OX + b[0], b[1], OZ + b[2]), r)

    def flat(self, mat, x0, z0, x1, z1, h, normals=None, uv=1.0):
        self.poly(mat, [(x0, h, z1), (x1, h, z1), (x1, h, z0), (x0, h, z0)],
                  [((x - x0) * uv + (x0 % 1), (z - z0) * uv + (z0 % 1)) for x, z in ((x0, z1), (x1, z1), (x1, z0), (x0, z0))],
                  normals=normals)


# ---------------------------------------------------------------------------------------------------------------------------
# ground
# ---------------------------------------------------------------------------------------------------------------------------
# Tiles whose cliff lip runs down their middle rather than along a tile edge: (upper x range, lower x range) per tile column.
SPLIT = {**{(9, z): ((9.0, 9.5), (9.5, 10.0)) for z in range(2, 7)},
         **{(18, z): ((18.5, 19.0), (18.0, 18.5)) for z in range(4, 10)}}
FLOWERS = frozenset({
    # gathered, uneven, always against something: never strewn across an open lawn
    (22, 24), (23, 24), (26, 23), (28, 24), (28, 25), (29, 24), (9, 24), (10, 24), (12, 24), (12, 25),
    (13, 21), (14, 21), (13, 22), (14, 22), (15, 22), (19, 22), (20, 22), (8, 19), (8, 20), (9, 19),
    (9, 14), (9, 15), (12, 14), (2, 13), (2, 14), (3, 13), (3, 14), (2, 15),
    (7, 9), (8, 9), (8, 5), (16, 7), (16, 8), (11, 6), (11, 7), (10, 7),
    (19, 4), (20, 4), (21, 4), (26, 8), (27, 8), (27, 7), (28, 4), (29, 4), (29, 5), (22, 9), (23, 9),
    (21, 11), (22, 11), (28, 12), (27, 13), (29, 12), (21, 16), (22, 19), (23, 20), (28, 28), (29, 27), (29, 28), (28, 29),
})


def ground_class(P, x, z):
    v = P[x, z]
    if v == L.G:
        return TALL
    return FLOWER if (x, z) in FLOWERS and v == L.W else GRASS


def add_ground(F, P, trail_tiles):
    skip = set(L.WATER) | set(L.SPRING) | {(0, 10), (0, 11), (1, 10), (1, 11)}      # the brook runs on under the forest edge
    flat: dict[tuple[str, float], set] = {}
    for (x, z), v in P.items():
        if (x, z) in skip or v == L.S or (x, z) in SPLIT or v == L.M and z in range(10, 13):
            continue
        ha, hb = L.height(x + .5, z), L.height(x + .5, z + 1 - 1e-6)
        mat = ground_class(P, x, z)
        if mat == FLOWER and (x, z) in trail_tiles:
            mat = GRASS
        if abs(ha - hb) > 1e-3:      # the crest ramp
            hb = L.height(x + .5, z + 1) if z < 6 else 1.0
            F.poly(mat, [(x, hb, z + 1), (x + 1, hb, z + 1), (x + 1, ha, z), (x, ha, z)], [(0, 1), (1, 1), (1, 0), (0, 0)])
        else:
            flat.setdefault((mat, ha), set()).add((x, z))
    for (mat, h), tiles in sorted(flat.items()):
        for z in range(32):
            xs = sorted(x for x, zz in tiles if zz == z)
            i = 0
            while i < len(xs):
                j = i
                while j + 1 < len(xs) and xs[j + 1] == xs[j] + 1:
                    j += 1
                F.flat(mat, xs[i], z, xs[j] + 1, z + 1, h)
                i = j + 1
    for (x, z), ((ua, ub), (la, lb)) in SPLIT.items():
        up = 1.0 if x == 9 else 2.0
        if (x, z) not in skip:
            F.flat(GRASS, ua, z, ub, z + 1, up)
        n = x + 1 if x == 9 else x - 1
        ha, hb = L.height(n + .5, z), 1.0 if z == 6 else L.height(n + .5, z + 1) if z < 6 else 1.0
        F.poly(GRASS, [(la, hb, z + 1), (lb, hb, z + 1), (lb, ha, z), (la, ha, z)],
               [(la % 1, 1), (la % 1 + .5, 1), (la % 1 + .5, 0), (la % 1, 0)])
    F.flat(GRASS, 0, 10, .3, 12, 1.0)
    # Turf under the spring, which is a skin of water a finger above it.
    F.flat(GRASS, 18.5, 8, 21, 10, 2.0)


# ---------------------------------------------------------------------------------------------------------------------------
# cliffs
# ---------------------------------------------------------------------------------------------------------------------------
# Open polylines along the lip. Travelling along each one, the LOWER ground is on the right.
CLIFFS = {
    "west_foot": [(-.2, 18.0), (3.0, 18.0)],
    "hollow": [(6.0, 18.0), (8.0, 18.0), (8.0, 23.0), (13.0, 23.0), (13.0, 24.0), (21.0, 24.0), (21.0, 23.0), (25.0, 23.0),
               (25.0, 22.0), (32.0, 22.0)],
    "terrace": [(20.0, 2.0), (20.0, 4.0), (18.5, 4.0), (18.5, 10.0), (27.0, 10.0)],
    "north_step": [(20.0, 0.0), (20.0, 2.0)],
    "terrace_east": [(30.0, 10.0), (32.0, 10.0)],
    "crest_west": [(9.5, 7.0), (9.5, 2.0)],
}
FOOT = .44


def low_ground(x, z):
    t = (int(math.floor(x)), int(math.floor(z)))
    if t in L.WATER or 18.5 < x < 21 and 10 <= z < 13:
        return .30
    x, z = min(max(x, 0.01), 31.99), min(max(z, 0.01), 31.99)
    if 18 <= x < 18.5 and 4 <= z < 10:
        return L.height(17.5, z)
    if 9.5 <= x < 10 and z < 7:
        return L.height(10.5, z)
    return L.height(x, z)


def lip_stations(poly):
    """(x, z, nx, nz, s, wobble) along a lip; convex corners fan their normals, concave ones mitre."""
    out, s = [], 0.0
    segs = [(a, b, math.dist(a, b)) for a, b in zip(poly, poly[1:])]
    dirs = [((b[0] - a[0]) / d, (b[1] - a[1]) / d) for a, b, d in segs]
    right = [(-dz, dx) for dx, dz in dirs]
    turn = [dirs[i][0] * dirs[i + 1][1] - dirs[i][1] * dirs[i + 1][0] for i in range(len(dirs) - 1)]   # >0: turns right
    for i, (a, b, d) in enumerate(segs):
        lo = .62 if i and turn[i - 1] > 0 else 0.0
        hi = d - (.62 if i < len(turn) and turn[i] > 0 else 0.0)
        n = max(1, round((hi - lo) / .5))
        for k in range(n + 1):
            t = lo + (hi - lo) * k / n
            x, z = a[0] + dirs[i][0] * t, a[1] + dirs[i][1] * t
            ends = min(1.0, t / .8, (d - t) / .8)
            w = max(0.0, ends) * (.07 + .07 * math.sin(1.9 * (x + z) + 2.3 * i))
            out.append((x, z, *right[i], s + t, w))
        s += d
        if i < len(turn):
            c = b
            n1, n2 = right[i], right[i + 1]
            if turn[i] > 0:                               # concave towards the low side: one mitre
                out.append((*c, n1[0] + n2[0], n1[1] + n2[1], s, 0.0))
            else:                                         # convex: round the foot, keep the lip
                for f in (.33, .67):
                    vx, vz = n1[0] + (n2[0] - n1[0]) * f, n1[1] + (n2[1] - n1[1]) * f
                    ln = math.hypot(vx, vz)
                    out.append((*c, vx / ln, vz / ln, s + .02 * f, 0.0))
    return out


def add_cliffs(F, P):
    for name, poly in CLIFFS.items():
        st = lip_stations(poly)
        rings = []
        for x, z, nx, nz, s, w in st:
            ln = max(1.0, math.hypot(nx, nz))
            ux, uz = nx / ln, nz / ln
            top = 2.0 if name.startswith("terrace") else 1.0
            if name == "terrace" and z > 9.99 and 18.66 < x < 21.0:
                top = 1.80                      # the brink: water runs over this stretch
            low = low_ground(x + ux * .3, z + uz * .3)
            drop = max(0.0, top - low)
            jag = .05 * math.sin(3.7 * s) + .04 * (hash01(x, z) - .5)

            def at(off, h):
                return (x + nx * off, h, z + nz * off)
            rings.append(([at(0, top), at(w + .04, top - .004), at(w + .10, top - min(.13, drop * .2)),
                           at(w + .19 + jag, top - drop * .55), at(FOOT, low - .03)],
                          [at(FOOT - .06, low + .014), at(FOOT + .15 + .05 * math.sin(2.6 * s), low + .014)], s, drop, (ux, uz)))
        # v on criffp2: 0-.125 is its pale worn lip, below that the broken face; 16 texels per tile like the stock ground
        for (ra, fa, sa, da, na), (rb, fb, sb, db, nb) in zip(rings, rings[1:]):
            if max(da, db) < .10:
                continue
            face = max(da, db)
            v = [0.0, .15, .21, .21 + .27 * min(1.3, face), .21 + .52 * min(1.45, face)]
            want = (na[0] + nb[0], .6, na[1] + nb[1])
            ua, ub = sa / 2, sb / 2 if sb > sa + .03 else sa / 2 + .10
            for k in range(4):
                quad = [ra[k], rb[k], rb[k + 1], ra[k + 1]]
                if k == 0:
                    F.poly(GRASS, quad, [(p[0] % 1 if 0 else p[0] - math.floor(ra[0][0]), p[2] - math.floor(ra[0][2])) for p in quad])
                else:
                    F.poly(ROCK, quad, [(ua, v[k]), (ub, v[k]), (ub, v[k + 1]), (ua, v[k + 1])], want)
            if low_ground(ra[0][0] + na[0] * .3, ra[0][2] + na[1] * .3) > .31 or name == "crest_west" or min(fa[0][1], fb[0][1]) < .2:
                quad = [fa[0], fb[0], fb[1], fa[1]]
                F.poly(SHADE, quad, [(p[0] - math.floor(fa[0][0]), p[2] - math.floor(fa[0][2])) for p in quad])


# ---------------------------------------------------------------------------------------------------------------------------
# earth-and-timber steps
# ---------------------------------------------------------------------------------------------------------------------------
def add_steps(F, x0, x1, z0, z1, top, bottom):
    """Four broad treads of packed earth held by logs, set into the cliff between fallen rock."""
    n, dz, dh = 4, (z1 - z0) / 4, (top - bottom) / 4
    for i in range(n):
        za, zb, h = z0 + i * dz, z0 + (i + 1) * dz, top - (i + .5) * dh
        for x in range(x0, x1):
            F.poly(DIRT, [(x, h, zb), (x + 1, h, zb), (x + 1, h, za), (x, h, za)], [(0, zb - z0), (1, zb - z0), (1, za - z0), (0, za - z0)])
        up = h + (dh if i else dh / 2)
        for k, (ha, hb, ya, yb) in enumerate(((up + .02, up + .02, za - .10, za + .02), (up + .02, h, za + .02, za + .06))):
            F.poly(TIMBER, [(x0 - .04, ha, ya), (x1 + .04, ha, ya), (x1 + .04, hb, yb), (x0 - .04, hb, yb)],
                   [(0, .03 + .13 * k), (1.5, .03 + .13 * k), (1.5, .16 + .10 * k), (0, .16 + .10 * k)], (0, 1, .5))
    h = bottom + dh / 2
    F.poly(TIMBER, [(x0 - .04, h + .02, z1 - .10), (x1 + .04, h + .02, z1 - .10), (x1 + .04, h + .02, z1), (x0 - .04, h + .02, z1)],
           [(0, .03), (1.5, .03), (1.5, .16), (0, .16)])
    F.poly(TIMBER, [(x0 - .04, h + .02, z1), (x1 + .04, h + .02, z1), (x1 + .04, bottom, z1 + .04), (x0 - .04, bottom, z1 + .04)],
           [(0, .16), (1.5, .16), (1.5, .26), (0, .26)], (0, 0, 1))
    for x, d in ((x0, 1), (x1, -1)):                          # the cut's own walls: rock from the turf above down to the treads
        for i in range(n):
            za, zb, h = z0 + i * dz, z0 + (i + 1) * dz, top - (i + .5) * dh - .05
            lip = L.height(x - d * .5, (za + zb) / 2)           # the ground just outside the steps
            hi, lo = max(lip, h + dh + .05), min(lip, h) - .03
            F.poly(ROCK, [(x, hi, za), (x, hi, zb), (x, lo, zb), (x, lo, za)], [(za / 2, .2), (zb / 2, .2), (zb / 2, .2 + (hi - lo) / 2), (za / 2, .2 + (hi - lo) / 2)],
                   (d if lip > h + dh / 2 else -d, 0, 0))
    for side, x in ((-1, x0 - .26), (1, x1 + .26)):
        for k, (z, r, t) in enumerate(((z0 + .10, .30, .75), (z0 + .62, .36, .9), (z0 + 1.18, .34, .95), (z0 + 1.72, .30, .8))):
            h = max(bottom, top - max(0.0, z - z0) / (z1 - z0) * (top - bottom) - .12)
            add_boulder(F, x + side * .07 * (k % 2), h - .10, z, r, t, shadow=k == 3)


# ---------------------------------------------------------------------------------------------------------------------------
# trees and small plants
# ---------------------------------------------------------------------------------------------------------------------------
REMOVED_TREES = {  # stood in the brook, on the bridge, on the terrace rim or in the foreground of the falls
    ("tree01_lm41", 14.0, 11.6), ("tree01_lm41", 14.0, 9.6), ("tree01_lm41", 20.0, 9.6), ("tree04_2_lm1", 20.0, 11.6),
    ("tree01_lm41", 7.0, 10.6), ("tree01_lm41", 5.0, 12.6), ("tree01_lm41", 3.0, 12.6), ("tree01_lm41", 1.0, 10.6),
    ("tree01_lm41", 18.0, 13.6), ("tree01_lm41", 20.0, 13.6), ("tree01_lm41", 18.0, 15.6), ("tree01_lm41", 20.0, 15.6),
    ("tree01_lm41", 18.0, 17.6), ("tree04_2_lm1", 20.0, 17.6),
}
REMOVED_ROWS = {(17.0, 11.6), (17.0, 9.6), (4.0, 10.6)}          # conttree rows
BLOSSOM = {(9.0, 2.6), (9.0, .6), (19.0, 2.6), (1.0, 8.6), (1.0, 6.6), (1.0, 14.6), (21.0, 2.6)}
NEW_TREES = [("tree01_lm41", 31, z + .6) for z in (10, 12, 14, 16, 18, 20)] + [("tree01_lm41", 18.3, 17.5)]


def tree_height(cx, cz):
    x, z = min(max(cx, .5), 31.5), min(max(cz + .35, .5), 31.5)
    if 18 <= x < 20 and z < 4:
        return 0.0
    return L.height(x, z)


def soft_shadow(F, cx, h, cz, rx, rz, segs=10):
    y = h + .014
    c = (cx, y, cz)
    rim = [(cx + rx * math.cos(2 * math.pi * k / segs), y, cz + rz * math.sin(2 * math.pi * k / segs)) for k in range(segs)]
    bx, bz = math.floor(cx - rx), math.floor(cz - rz)
    for a, b in zip(rim, rim[1:] + rim[:1]):
        F.poly(SHADE, [c, a, b], [(p[0] - bx, p[2] - bz) for p in (c, a, b)])


PROMONTORY = (13, 21, 23.6, .5, 24.04)      # x range and row of the trees on the cliff, how far they step back, where their roots stop


def cut_south(pts, uvs, nrm, z1):
    """Trim a flat ground card at z1 so no root shelf hangs over a cliff."""
    zs = [p[2] for p in pts]
    if max(p[1] for p in pts) - min(p[1] for p in pts) > .01 or max(zs) <= z1:
        return pts, uvs, nrm
    lo, hi = min(zs), max(zs)
    f = (z1 - lo) / (hi - lo)
    far = {round(p[0], 3): u for p, u in zip(pts, uvs) if p[2] == lo}
    out = [((p[0], p[1], z1), tuple(far[round(p[0], 3)][k] + (u[k] - far[round(p[0], 3)][k]) * f for k in (0, 1))) if p[2] == hi else (p, u)
           for p, u in zip(pts, uvs)]
    return [o[0] for o in out], [o[1] for o in out], nrm


def tree_template(stock, mat):
    me = next(m for m in stock["meshes"] if m["material"] == mat)
    q = me["quads"][:4]
    pts = [[me["positions"][i] for i in f] for f in q]
    cx = sum(p[0] for p in pts[0]) / 4
    cz = round(sum(p[2] for p in pts[0]) / 4 - OZ, 1)
    return [([(p[0] - cx, p[1], p[2] - OZ - cz) for p in f], [me["uvs"][i] for i in idx], [me["normals"][i] for i in idx])
            for f, idx in zip(pts, q)]


def add_tree(F, tpl, mat, cx, h, cz, scale=1.0, lean=0.0, stop=None):
    for pts, uvs, nrm in tpl:
        pts = [(cx + x * scale + lean * y * scale, h + y * scale, cz + z * scale) for x, y, z in pts]
        if stop:
            pts, uvs, nrm = cut_south(pts, uvs, nrm, stop)
        F.poly(mat, pts, uvs, (0, 1, 1), nrm)


def add_forest(F, stock):
    tpl = {m: tree_template(stock, m) for m in ("tree01_lm41", "tree04_2_lm1")}
    for me in stock["meshes"]:
        mat = me["material"]
        if mat in tpl:
            for i in range(0, len(me["quads"]), 4):
                f = me["quads"][i]
                cx = round(sum(me["positions"][j][0] for j in f) / 4 - OX, 1)
                cz = round(sum(me["positions"][j][2] for j in f) / 4 - OZ, 1)
                if (mat, cx, cz) in REMOVED_TREES:
                    continue
                m, t = ("r202_sakura", tpl["tree01_lm41"]) if (cx, cz) in BLOSSOM else (mat, tpl[mat])
                back, stop = (PROMONTORY[3], PROMONTORY[4]) if PROMONTORY[0] <= cx <= PROMONTORY[1] and cz == PROMONTORY[2] else (0, None)
                add_tree(F, t, m, cx, tree_height(cx, cz), cz - back, stop=stop)
        elif mat.startswith("conttree"):
            for f in me["quads"]:
                pts = [me["positions"][j] for j in f]
                cx = sum(p[0] for p in pts) / 4 - OX
                row = min((.6, 2.6, 9.6, 10.6, 11.6, 23.6), key=lambda r: abs(sum(p[2] for p in pts) / 4 - OZ - .2 - r))
                if any(abs(cx - a) < .3 and abs(row - b) < .3 for a, b in REMOVED_ROWS):
                    continue
                h = tree_height(cx, row)
                back = PROMONTORY[3] if row == PROMONTORY[2] else 0
                card = [(p[0] - OX, h + p[1], p[2] - OZ - back) for p in pts], [me["uvs"][j] for j in f], [me["normals"][j] for j in f]
                pts, uvs, nrm = cut_south(*card, PROMONTORY[4]) if back else card
                F.poly(mat, pts, uvs, (0, 1, 1), nrm)
    for mat, cx, cz in NEW_TREES:
        add_tree(F, tpl[mat], mat, cx, tree_height(cx, cz), cz)
    # The destination: one larger blossom leaning out over the spring, and its smaller sibling across the brook.
    add_tree(F, tpl["tree01_lm41"], "r202_sakura", 20.15, 2.0, 5.75, scale=1.42, lean=-.16)
    add_tree(F, tpl["tree01_lm41"], "r202_sakura", 10.0, 1.0, 8.2, scale=1.08)


def add_shrub(F, x, h, z, r):
    """The tree atlas's small round crown on a darker skirt: knee high."""
    soft_shadow(F, x + .10 * r, h, z + .42 * r, 1.05 * r, .62 * r, 8)
    F.poly("tree01_lm41", [(x - r, h + .01, z + .78 * r), (x + r, h + .01, z + .78 * r), (x + r, h + .65 * r, z - .49 * r), (x - r, h + .65 * r, z - .49 * r)],
           [(11/32, 1), (1, 1), (1, 14/32), (11/32, 14/32)], (0, 1, 1))
    F.poly("tree01_lm41", [(x - r, h + .12 * r, z + .51 * r), (x + r, h + .12 * r, z + .51 * r), (x + r, h + r, z - .75 * r), (x - r, h + r, z - .75 * r)],
           [(0, 15/32), (17/32, 15/32), (17/32, 0), (0, 0)], (0, 1, 1))


def add_boulder(F, x, h, z, r, tall=.8, shadow=True):
    """A closed, faceted rock with a broken, off-centre crown. The stone texture is laid across it in one piece, facing the camera,
    so the facets come from light rather than from a pinwheel of seams."""
    if shadow:
        soft_shadow(F, x + .10 * r, h, z + .20 * r, 1.14 * r, .98 * r, 8)
    seg, turn = 7, 6.28 * hash01(x, z)
    lx, lz = .22 * (hash01(z, x) - .5), -.10 - .12 * hash01(x + 1, z)
    rings = []
    for k, (rr, hh) in enumerate(((1.0, -.06), (1.0, .30), (.74, .80), (.36, .98))):
        ring = []
        for s in range(seg):
            a = 2 * math.pi * s / seg + turn
            q = r * rr * (1 + .34 * (hash01(x, z, s, (k + 1) // 2) - .5))
            up = hh + (.16 * (hash01(z, s, k) - .5) if k > 1 else 0)
            ring.append((x + q * math.cos(a) + r * lx * hh, h + r * tall * up, z + .84 * q * math.sin(a) + r * lz * hh))
        rings.append(ring)
    u0 = hash01(x, z, 3)

    def uv(p):
        return (u0 + (p[0] - x) * .5, .42 + ((p[2] - z) - (p[1] - h)) * .30)
    for k in range(3):
        for s in range(seg):
            t = (s + 1) % seg
            a = 2 * math.pi * (s + .5) / seg + turn
            f = [rings[k][s], rings[k][t], rings[k + 1][t], rings[k + 1][s]]
            F.poly(ROCK, f, [uv(p) for p in f], (math.cos(a), .5, math.sin(a)))
    top = rings[3]
    for s in range(1, seg - 1):
        f = [top[0], top[s], top[s + 1]]
        F.poly(ROCK, f, [uv(p) for p in f])


SHRUBS = [  # x, z, radius: low masses that close corners without closing views, always in twos and threes
    (17.62, 14.55, .50), (18.32, 14.95, .38), (20.45, 14.85, .56), (19.72, 15.30, .40), (17.55, 16.50, .52), (19.62, 16.55, .58), (20.35, 16.25, .40),
    (17.50, 4.75, .46), (17.42, 6.40, .42), (21.62, 9.42, .38), (6.55, 17.05, .34), (2.35, 17.05, .34), (26.5, 11.75, .36),
    (18.95, 4.55, .36), (9.35, 8.80, .34), (10.72, 8.95, .30), (29.55, 25.6, .44), (29.1, 26.25, .34), (21.45, 29.5, .40),
]
BOULDERS = [  # x, z, radius, height ratio
    (17.35, 9.45, .50, 1.05), (17.80, 9.80, .34, .8), (21.35, 9.75, .46, .95), (21.55, 10.55, .42, .9), (26.40, 10.55, .46, .95),
    (18.55, 13.70, .56, .62), (19.35, 13.95, .40, .60), (20.35, 13.62, .46, .62), (18.95, 14.45, .28, .8), (18.85, 16.00, .34, .8),
    (9.55, 4.40, .36, .8), (9.60, 5.45, .28, .8), (9.70, 6.30, .22, .8),
    (30.2, 10.6, .4, .9), (21.35, 24.75, .30, .8), (12.55, 24.35, .30, .8), (29.6, 23.2, .34, .8), (25.3, 23.45, .24, .8), (28.9, 24.0, .22, .8),
]


def add_planting(F):
    for x, z, r in SHRUBS:
        add_shrub(F, x, 2.0 if x > 18.5 and z < 10 else L.height(x, z), z, r)
    for x, z, r, t in BOULDERS:
        add_boulder(F, x, 2.0 if x > 18.5 and z < 10 else L.height(x, z), z, r, t)
