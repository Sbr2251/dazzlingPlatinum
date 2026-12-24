#!/usr/bin/env python3
"""Blossom Brook for Route 202: a spring, a waterfall, a real course and an arched footbridge.

The spring sits on the north-east terrace (h 2). It falls about 1.4 tiles into a plunge pool on the plateau (h 1), passes
under the bridge, widens beside the wayside bench, then narrows and slips away west under the forest edge.

All water is animated by name through fldtanime: ``sea``, ``hamabe`` and ``searock`` were already in the area texture set;
``vb_falls``, ``vb_foam`` and ``vb_eddy`` are the project's own Verity Bluffs water, appended by r202_v3_textures.py. The area
has 16 animation slots and this uses the last three.

Coordinates are LOCAL tiles; see terrain.Face.
"""
from __future__ import annotations

import math

import r202_layout as L
from terrain import GRASS, ROCK, TIMBER, UP, add_boulder

BANK = 1.0                  # plateau height
WATER_Y = BANK - .55
SPRING_Y = 2.014


def _lit(name, texture, palette, size, cull="back", repeat=(True, True), lights=1):
    return {
        "name": name, "texture": texture, "palette": palette, "size": size, "alpha": 31, "repeat": list(repeat),
        "polygon_attr": {"lights": lights, "cull": cull, "fog": True, "alpha": 31, "polygon_id": 0},
        "tex_param": {"repeat_s": repeat[0], "repeat_t": repeat[1], "color0_transparent": False},
    }


def brook_materials():
    return [
        _lit("r202_sea", "sea", "sea", [16, 16]),
        _lit("r202_foam", "hamabe", "hamabe", [32, 32], repeat=(True, False)),
        _lit("r202_cliff", "criffp2", "criff2", [32, 32]),
        _lit("r202_rock", "searock", "searock", [32, 32], cull="none"),
        _lit("r202_falls", "vb_falls", "r202_falls", [64, 64], cull="none"),
        _lit("r202_spray", "vb_foam", "r202_foam", [64, 16], cull="none", repeat=(False, False)),
        _lit("r202_eddy", "vb_eddy", "r202_eddy", [64, 64], cull="none", repeat=(False, False)),
        _lit("r202_sakura", "r202_sakura", "r202_sakura", [64, 64]),
        _lit("r202_shade", "r202_shade", "r202_shade", [16, 16]),
    ]


# ---------------------------------------------------------------------------------------------------------------------------
# banks: one mitred perimeter, rounded at every convex corner, wandering everywhere except at the abutments
# ---------------------------------------------------------------------------------------------------------------------------
_PERIMETER = [(.3, 10.0), (21.0, 10.0), (21.0, 13.0), (6.0, 13.0), (6.0, 12.0), (.3, 12.0)]
_CUTS = (.5, .4, .95, .80, 0.0, .5)
# (inset, height below the bank, material of the band below, v0, v1, u per tile)
_PROFILE = [
    (-.16, .006, GRASS, 0.0, .18, 1.0), (0.0, 0.0, ROCK, .15, .22, .5), (.16, -.07, ROCK, .22, .56, .5),
    (.25, -.40, "r202_foam", .530, .992, .5), (.44, -.66, None, 0, 0, 0),
]


def _unit(ax, az, bx, bz):
    d = math.hypot(bx - ax, bz - az)
    return (bx - ax) / d, (bz - az) / d


def _arc(per, cuts, e):
    cx, cz = per[e]
    cut = cuts[e]
    if not cut:
        return [(cx, cz)]
    i, o = _unit(*per[e - 1], cx, cz), _unit(cx, cz, *per[(e + 1) % len(per)])
    a, b = (cx - i[0] * cut, cz - i[1] * cut), (cx + o[0] * cut, cz + o[1] * cut)
    return [tuple((1 - t) ** 2 * a[k] + 2 * (1 - t) * t * (cx, cz)[k] + t * t * b[k] for k in (0, 1)) for t in (0, .25, .5, .75, 1)]


def _stations(per, cuts):
    pts, n = [], len(per)
    for e in range(n):
        arc = _arc(per, cuts, e)
        pts += [(x, z, 0.0) for x, z in arc]
        a, b = arc[-1], _arc(per, cuts, (e + 1) % n)[0]
        d = math.dist(a, b)
        steps = max(1, round(d * 2))
        for k in range(1, steps):
            t = k / steps
            x, z = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            fade = min(1.0, 4 * t, 4 * (1 - t), abs(x - 14.5) / 1.2 - 1.5 if abs(x - 14.5) < 3 else 1.0)
            pts.append((x, z, max(0.0, fade) * (.09 * math.sin(1.55 * (x + z) + 1.7 * e) + .05 * math.sin(3.4 * x + e))))
    out = []
    for i, (x, z, w) in enumerate(pts):
        nn = []
        for a, b in ((pts[i - 1], pts[i]), (pts[i], pts[(i + 1) % len(pts)])):
            dx, dz = _unit(a[0], a[1], b[0], b[1])
            nn.append((-dz, dx))
        den = 1 + nn[0][0] * nn[1][0] + nn[0][1] * nn[1][1]
        assert den > .9, "folded bank"
        out.append((x, z, (nn[0][0] + nn[1][0]) / den, (nn[0][1] + nn[1][1]) / den, w))
    return out


def add_banks(F):
    for x, z in sorted(L.WATER | {(0, 10), (0, 11), (1, 10), (1, 11)}):
        F.flat("r202_sea", x, z, x + 1, z + 1, WATER_Y)
    for e, cut in enumerate(_CUTS):
        if cut:
            c, arc = _PERIMETER[e], _arc(_PERIMETER, _CUTS, e)
            for a, b in zip(arc, arc[1:]):
                p = [(c[0], BANK + .004, c[1]), (a[0], BANK + .004, a[1]), (b[0], BANK + .004, b[1])]
                F.poly(GRASS, p, [(q[0] % 32 - math.floor(c[0] - 1), q[2] - math.floor(c[1] - 1)) for q in p])
    st = _stations(_PERIMETER, _CUTS)
    along = [0.0]
    for i in range(1, len(st) + 1):
        a, b = st[i - 1], st[i % len(st)]
        along.append(along[-1] + math.dist(a[:2], b[:2]))
    rings = [[(x + nx * (off + w * sw), BANK + y, z + nz * (off + w * sw)) for x, z, nx, nz, w in st]
             for (off, y, *_), sw in zip(_PROFILE, (.6, .6, .85, 1, 1))]
    for k in range(len(_PROFILE) - 1):
        _o, _y, mat, v0, v1, upt = _PROFILE[k]
        for i in range(len(st)):
            j = (i + 1) % len(st)
            ua = along[i] * upt
            ub = along[i + 1] * upt
            base = math.floor(ua)
            F.poly(mat, [rings[k][i], rings[k][j], rings[k + 1][j], rings[k + 1][i]],
                   [(ua - base, v0), (ub - base, v0), (ub - base, v1), (ua - base, v1)], (st[i][2], .45, st[i][3]))


def add_searock(F, x, z, w, y=WATER_Y):
    lean = w * .71
    F.poly("r202_rock", [(x - w / 2, y - .05, z + lean / 2), (x + w / 2, y - .05, z + lean / 2),
                         (x + w / 2, y - .05 + lean, z - lean / 2), (x - w / 2, y - .05 + lean, z - lean / 2)],
           [(0, 1), (1, 1), (1, 0), (0, 0)], (0, 1, 1))


# ---------------------------------------------------------------------------------------------------------------------------
# spring and falls
# ---------------------------------------------------------------------------------------------------------------------------
FALL_X = (18.72, 20.72)


def add_spring_and_falls(F):
    # A round, sandy-edged pool that opens at the brink.
    edge = [(18.74, 10.0), (18.72, 9.50), (18.84, 8.98), (18.86, 8.52), (19.12, 8.20), (19.52, 8.10), (19.90, 7.98), (20.34, 8.10), (20.66, 8.32),
            (20.74, 8.74), (20.90, 9.12), (20.86, 9.58), (20.74, 10.0)]
    mid = (19.8, 9.35)
    for a, b in zip(edge, edge[1:]):
        F.poly("r202_sea", [(mid[0], SPRING_Y, mid[1]), (a[0], SPRING_Y, a[1]), (b[0], SPRING_Y, b[1])], [(p[0] - 18, p[1] - 7) for p in (mid, a, b)])
    F.poly("r202_sea", [(mid[0], SPRING_Y, mid[1]), (edge[0][0], SPRING_Y, 10.0), (edge[-1][0], SPRING_Y, 10.0)], [(1.8, 2.35), (.74, 3.0), (2.74, 3.0)])
    s = 0.0
    for a, b in zip(edge, edge[1:]):
        d = math.dist(a, b)

        def ring(p, f):
            vx, vz = p[0] - mid[0], (p[1] - mid[1]) * .9
            ln = math.hypot(vx, vz)
            return (p[0] + vx / ln * f, SPRING_Y + .006, p[1] + vz / ln * f)
        F.poly("r202_foam", [ring(a, .10), ring(b, .10), ring(b, -.17), ring(a, -.17)], [(s / 2, .53), ((s + d) / 2, .53), ((s + d) / 2, .97), (s / 2, .97)])
        s += d
    # The curtain leaves the brink, arcs clear of the rock and lands in the plunge pool.
    xa, xb = FALL_X
    prof = [(SPRING_Y + .010, 9.80, 0.0), (SPRING_Y - .03, 10.06, .10), (SPRING_Y - .26, 10.32, .24), (1.20, 10.52, .54), (WATER_Y - .02, 10.66, .95)]
    for (ha, za, va), (hb, zb, vb) in zip(prof, prof[1:]):
        for k in (0, 1):
            u0, u1 = k / 2, (k + 1) / 2
            p0, p1 = xa + (xb - xa) * u0, xa + (xb - xa) * u1
            F.poly("r202_falls", [(p0, ha, za), (p1, ha, za), (p1, hb, zb), (p0, hb, zb)], [(u0, va), (u1, va), (u1, vb), (u0, vb)],
                   (0, .5, 1), [(0, .75, .62)] * 4)
    # Foam where it lands, two overlapping rows, then rings spreading towards the bridge.
    for dx, z, h, w in ((-.10, 10.74, .40, 2.2), (.12, 10.92, .28, 1.9)):
        c = (xa + xb) / 2 + dx
        F.poly("r202_spray", [(c - w / 2, WATER_Y + .012, z + .16), (c + w / 2, WATER_Y + .012, z + .16), (c + w / 2, WATER_Y + h, z - .10), (c - w / 2, WATER_Y + h, z - .10)],
               [(0, 1), (1, 1), (1, 0), (0, 0)], (0, .4, 1), [UP] * 4)
    F.poly("r202_eddy", [(xa - .15, WATER_Y + .018, 12.35), (xb + .15, WATER_Y + .018, 12.35), (xb + .15, WATER_Y + .018, 10.72), (xa - .15, WATER_Y + .018, 10.72)],
           [(0, 1), (1, 1), (1, 0), (0, 0)], normals=[UP] * 4)


# ---------------------------------------------------------------------------------------------------------------------------
# the footbridge
# ---------------------------------------------------------------------------------------------------------------------------
X0, X1, Z0, Z1 = 13.0, 16.0, 9.0, 14.0
CENTRE = 14.5                                   # the axis of Jubilife's stairs
DECK = [(9.0, 0.0), (10.0, .20), (11.0, .36), (12.0, .36), (13.0, .20), (14.0, 0.0)]


def deck_h(z):
    """Walking surface above the plateau; the collision plates use the same table."""
    for (a, ha), (b, hb) in zip(DECK, DECK[1:]):
        if a <= z <= b:
            return ha + (hb - ha) * (z - a) / (b - a)
    return 0.0


def add_bridge(F):
    wood_u = 8.9 / 32
    n = 20
    for i in range(3):
        for s in range(n):
            za, zb = Z0 + s * .25, Z0 + (s + 1) * .25
            ha, hb = BANK + deck_h(za) + .02, BANK + deck_h(zb) + .02
            F.poly("r202_bridge", [(X0 + i, ha, za), (X0 + i, hb, zb), (X0 + i + 1, hb, zb), (X0 + i + 1, ha, za)],
                   [(0, za % 1), (0, za % 1 + .25), (wood_u, za % 1 + .25), (wood_u, za % 1)])
    for xa, xb in ((X0, X0 + .15), (X1 - .15, X1)):
        for s in range(n):
            za, zb = Z0 + s * .25, Z0 + (s + 1) * .25
            ha, hb = BANK + deck_h(za) + .04, BANK + deck_h(zb) + .04
            F.poly(TIMBER, [(xa, ha, za), (xa, hb, zb), (xb, hb, zb), (xb, ha, za)], [(0, za % 1), (0, za % 1 + .25), (.15, za % 1 + .25), (.15, za % 1)])
    # Log sills where the trail meets the planks.
    for z, d in ((Z0, 1), (Z1, -1)):
        a, b = sorted((z - .04 * d, z + .16 * d))
        F.box(TIMBER, X0 - .06, BANK - .05, a, X1 + .06, BANK + .075, b, uv_rect=(0, .02, 1.5, .27), faces="top,south,west,east")
    for x, out in ((X0 - .05, -1), (X1 + .05, 1)):
        # Stone abutments carry the rising deck on each bank; the timber arch springs between them.
        for za, zb in ((9.25, 10.20), (12.80, 13.75)):
            xa, xb = sorted((x + out * .06, x - out * .30))
            top = BANK + min(deck_h(za), deck_h(zb)) + (.02 if za < 10 else .02)
            F.box(ROCK, xa, WATER_Y - .1, za, xb, max(top, BANK + .10), zb, uv_rect=(.1, .30, .58, .74))
        st = [10.1 + 2.8 * k / 8 for k in range(9)]
        def under(z):
            t = (z - 11.5) / 1.4
            return BANK + .16 - .52 * t * t
        for za, zb in zip(st, st[1:]):
            F.poly(TIMBER, [(x, BANK + deck_h(za), za), (x, BANK + deck_h(zb), zb), (x, under(zb), zb), (x, under(za), za)],
                   [(za, 0), (zb, 0), (zb, .4), (za, .4)], (out, 0, 0))
            F.beam(TIMBER, (x, under(za), za), (x, under(zb), zb), .07)
        # Handrail: posts at the bays, slim balusters, a rail that keeps the arch.
        def rail(z):
            return BANK + deck_h(z) + .72 + .05 * math.cos(math.pi * (z - 11.5) / 5) ** 2
        rs = [9.35 + 4.3 * k / 12 for k in range(13)]
        for za, zb in zip(rs, rs[1:]):
            F.beam(TIMBER, (x, rail(za), za), (x, rail(zb), zb), .075)
            F.beam(TIMBER, (x, BANK + deck_h(za) + .38, za), (x, BANK + deck_h(zb) + .38, zb), .036)
        for z in (10.35, 11.5, 12.65):
            F.box(TIMBER, x - .07, BANK + deck_h(z) - .10, z - .07, x + .07, rail(z) + .04, z + .07, uv_scale=.5)
            F.box(TIMBER, x - .10, rail(z) + .04, z - .10, x + .10, rail(z) + .11, z + .10, uv_scale=1.0)
        for z in (9.85, 10.9, 12.1, 13.15):
            F.box(TIMBER, x - .035, BANK + deck_h(z), z - .035, x + .035, rail(z) - .04, z + .035, uv_scale=.5)
        # Lantern newels on their own footings, off the walking surface.
        nx = x + out * .22
        for z in (9.35, 13.65):
            F.box(ROCK, nx - .22, BANK - .05, z - .22, nx + .22, BANK + .16, z + .22, uv_rect=(.15, .30, .6, .62))
            add_lantern(F, nx, BANK + .16, z)


def add_lantern(F, x, h, z):
    F.box(TIMBER, x - .09, h, z - .09, x + .09, h + 1.22, z + .09, uv_scale=.5)
    F.box(TIMBER, x - .16, h + 1.22, z - .16, x + .16, h + 1.30, z + .16, uv_scale=1.0)
    F.box("r202_lantern", x - .13, h + 1.30, z - .13, x + .13, h + 1.64, z + .13, uv_rect=(0, 0, 1, 1), color=(255, 236, 175))
    F.box(TIMBER, x - .19, h + 1.64, z - .19, x + .19, h + 1.72, z + .19, uv_scale=1.0)
    F.mb.pyramid(TIMBER, 160 + x, h + 1.72, 800 + z, .17, .17, .16)


# Drifting blossom, from the tree over the spring down to the pool by the bench: the thread that says "follow me upstream".
PETALS = [
    (19.0, 8.15, .95, SPRING_Y + .03), (19.9, 8.7, .8, SPRING_Y + .03), (18.55, 11.55, .95, WATER_Y + .035), (16.3, 11.0, .85, WATER_Y + .035),
    (11.3, 11.6, 1.0, WATER_Y + .035), (9.2, 11.0, .75, WATER_Y + .035), (6.7, 11.8, .7, WATER_Y + .035),
    (19.2, 6.35, 1.1, 2.03), (21.05, 6.3, .9, 2.03), (20.2, 7.05, .8, 2.03), (9.0, 8.7, 1.0, 1.03), (10.3, 9.1, .8, 1.03), (10.6, 8.5, .9, 1.03),
]


def add_petals(F):
    for x, z, w, h in PETALS:
        F.poly("r202_petals", [(x, h, z + w), (x + w, h, z + w), (x + w, h, z), (x, h, z)], [(0, 1), (1, 1), (1, 0), (0, 0)])


def add_brook(F):
    add_banks(F)
    add_spring_and_falls(F)
    for x, z, w in ((18.05, 10.85, .62), (21.0 - .45, 11.15, .60), (17.35, 12.35, .44), (20.35, 12.45, .52), (16.75, 10.55, .46),
                    (12.15, 10.75, .50), (10.35, 12.45, .58), (9.25, 10.62, .44), (7.10, 12.45, .60), (6.75, 10.55, .40), (3.60, 11.50, .48), (2.25, 10.60, .42)):
        add_searock(F, x, z, w)
    for x, z, r, t in ((18.72, 8.22, .26, .8), (20.92, 8.10, .34, .85), (21.2, 8.55, .20, .8), (18.62, 9.80, .32, .9), (20.95, 9.80, .34, 1.0)):
        add_boulder(F, x, 2.0, z, r, t)
    for x, h, z, r, t in ((18.66, 1.25, 10.40, .34, 1.0), (18.70, .55, 10.62, .36, 1.1), (20.80, 1.30, 10.40, .32, 1.0), (20.74, .55, 10.66, .34, 1.1)):
        add_boulder(F, x, h, z, r, t, shadow=False)            # ledges the water has worn around
    add_petals(F)
    add_bridge(F)
