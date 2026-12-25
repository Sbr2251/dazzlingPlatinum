"""Planting and furniture for the Valley Windworks outside, after Icirrus City's orderly woods.

Trees come in dense groups with uneven outlines -- pines on the high ground, round trees lower --
and they frame the valley rather than filling it. Reeds and lilies follow the water, flower drifts
belong to their terrace, and the working parts of the place (fence, lamps, cable boxes) keep to
the trail and the forecourt.

One rule governs everything tall: it mayn't stand in the camera's line south of a walkable tile.
The check runs against every walkable tile, not a sample, so a tree can't hide the player, an
item or a person anywhere on the map.
"""
from __future__ import annotations

import math

import outside_land as OL
import plan
import wetland
from vb_mesh import noise


def ground(L, x, z):
    """Drawn ground height anywhere the planting goes, skirts included."""
    if z < 0:
        return OL.Y(OL.north_height(int(x), int(z)))
    if z >= 59 and 4 <= x <= 64:
        return OL.south_slope_at(x, z - (58.3 + .45 * math.sin(x * .33) + .2 * math.sin(x * .9)))[1]
    return L.level(min(63, max(0, int(x))), min(63, max(0, int(z))))


def clear(L, x, z, tall=True):
    """Whether something may stand here without hiding anybody."""
    if 0 <= x < 64 and 0 <= z < 64:
        tx, tz = int(x), int(z)
        if L.walk[tz][tx] or L.surf[tz][tx] in L.WATER or (tx, tz) in L.deck or L.kind[tz][tx] != "flat":
            return False
    if not tall:
        return True
    for wz in range(max(0, int(z) - 6), min(64, int(z) + 1)):
        for wx in range(max(0, int(x) - 2), min(64, int(x) + 3)):
            if L.walk[wz][wx] and abs(wx + .5 - x) < 1.9 and 0 < z - (wz + .5) <= 6.0:
                return False
    return True


def _in(m, x, z):
    return m.cx0 <= x < m.cx0 + 32 and ((-10 <= z < 32) if not m.cz0 else (32 <= z < 78))


def _plant(m, L, fn, x, z, seed, s=1.0, y=None, **kw):
    if _in(m, x, z):
        m.piece(lambda p: fn(p, seed=seed, s=s, **kw), x, ground(L, x, z) if y is None else y, z)


# Woodland groups: (centre x, z, radius x, z, pine above this plan height). Outlines wobble by
# noise, so no group reads as a planted rectangle, and the spacing inside stays orderly.
WOODS = [
    (10, 1, 10, 7, 6), (24, -3, 7, 6, 6), (47, -4, 11, 6, 6), (60, 0, 5, 7, 6),      # north hills
    (4, 13, 3.5, 7, 0), (2.5, 27, 3, 7, 0), (5, 40, 5, 6, 0), (4, 60, 4, 4, 0),      # west shoulders
    (60, 18, 3, 8, 0), (60, 34, 3, 7, 0), (60, 47, 3, 5, 0),                        # east bluff
    (18, 68, 13, 4, 99), (40, 69, 13, 4, 99), (56, 67, 7, 4, 99),                     # south crest
    (20, 45.5, 2.2, 1.6, 99), (51, 52, 2.4, 1.8, 99),                                 # the islands
    # Groups that put trees in shot along the way, on the land nobody walks on.
    (11, 40, 5, 5, 99), (34, 44, 3, 4, 99), (6, 24, 3, 6, 99), (29, 11, 3, 5, 99),
    (38, 11, 2.5, 5, 99), (59, 31, 2.5, 6, 99), (7, 43, 4, 3, 99), (30, 30, 3, 4, 99),
    (57, 20, 3, 5, 99), (14, 66, 8, 3, 99), (46, 66, 9, 3, 99),
]


def woods(m, L):
    done = []
    for cx, cz, rx, rz, pine_at in WOODS:
        row = 0
        z = cz - rz
        while z <= cz + rz:
            x = cx - rx + (1.0 if row % 2 else 0.0)
            while x <= cx + rx:
                jx, jz = x + .35 * noise(x, z, 3), z + .3 * noise(x, z, 7)
                d = ((jx - cx) / rx) ** 2 + ((jz - cz) / rz) ** 2
                if d < .92 + .28 * noise(jx * .5, jz * .5, 11) and clear(L, jx, jz) \
                        and not (29 <= jx <= 40 and jz < 9) and not (40 <= jx <= 58 and 0 <= jz < 14) \
                        and all(math.hypot(jx - a, jz - b) > 1.35 for a, b in done) \
                        and all(math.hypot(jx - a, jz - b) > 2.4 for a, b, *_ in plan.TURBINES):
                    done.append((jx, jz))
                    y = ground(L, jx, jz)
                    fn = wetland.pine if y - OL.BASE >= pine_at else wetland.tree
                    _plant(m, L, fn, jx, jz, int(jx * 31 + jz * 17), .92 + .16 * abs(noise(jx, jz, 13)), y=y)
                x += 1.7
            z += 1.6
            row += 1
    # A few specimen trees where the reference puts them: by the pool, the meadow and the apron.
    for x, z in ((6.5, 17.5), (30.5, 21.5), (39.5, 26.5), (14.5, 39.5), (35.5, 44.5),
                 (43.5, 22.5), (52.5, 34.5), (18.5, 34.5), (9.5, 54.5)):
        if clear(L, x, z):
            _plant(m, L, wetland.tree, x, z, int(x * 13 + z), 1.05)


def water_edge(m, L):
    """Reeds in drifts, lilies on calm water, mud where the bank is low, and soft reflections."""
    for z in range(64):
        for x in range(64):
            if L.surf[z][x] not in L.WATER or (x, z) in L.deck:
                continue
            y = L.level(x, z)
            bank = [(a, b) for a, b in ((x+1,z),(x-1,z),(x,z+1),(x,z-1))
                    if 0 <= a < 64 and 0 <= b < 64 and L.surf[b][a] not in L.WATER and L.level(a, b) - y <= 1.0]
            drift = noise(x * .28, z * .28, 23)
            if bank and drift > .12 and (x * 7 + z * 13) % 3:
                a, b = bank[0]
                px, pz = x + .5 + (a - x) * .32, z + .5 + (b - z) * .32
                fn = wetland.cattails if noise(x, z, 29) > .35 else wetland.reeds
                _plant(m, L, fn, px, pz, x * 31 + z, .9 + .25 * abs(drift), y=y - .04)
                if drift > .45 and _in(m, x + .5, z + .5):      # wet mud under the thickest beds
                    m.flat("ww_wmud", m.X(x), z, m.X(x + 1), z + 1, y + .012,
                           (x * .25, z * .25, x * .25 + .25, z * .25 + .25))
            calm = y > OL.Y(0) or z >= 46
            if calm and not bank and noise(x * .4, z * .4, 31) > .42 and (x + z) % 3 == 0:
                fn = wetland.lotus if noise(x, z, 37) > .55 else wetland.lily_pads
                _plant(m, L, fn, x + .5, z + .5, x * 17 + z, 1.0, y=y)
            if bank and noise(x * .6, z * .6, 41) > .62:
                _plant(m, L, wetland.stepping_stone, x + .5, z + .5, x * 19 + z, 1.1, y=y)
    # Reflections: long soft shadows south of the bridges, the island turbines and the high banks.
    for cx, cz, w, d, y in ((27.5, 48.5, 3.2, 3.5, OL.Y(OL.RIVER)), (34.5, 20, 7, 2.5, OL.Y(OL.RIVER)),
                            (20, 47.5, 1.2, 4, OL.Y(OL.RIVER)), (50, 56, 1.2, 3, OL.Y(OL.RIVER)),
                            (17, 13.5, 10, 1.4, OL.Y(OL.POOL))):
        if _in(m, cx, cz):
            for i in range(7):
                t = i / 7
                ww = w * (1 - .35 * t) * (1 + .08 * math.sin(i * 2.4))
                z0, z1 = cz + d * t, cz + d * (i + 1) / 7
                m.flat("ww_refl", m.X(cx - ww / 2), z0, m.X(cx + ww / 2), z1, y + .02 - i * .001,
                       (.5, .52, .5, .95))


def meadows(m, L):
    """Flower drifts by terrace, real tall grass, and the small things at cliff feet and bends."""
    for x, z in sorted(L.grass):
        _plant(m, L, wetland.tall_grass, x + .5, z + .5, x * 31 + z, 1.0, y=L.level(x, z))
        # Tufts standing out of the flat bed, so a patch reads as grass rather than a stamp.
        if _in(m, x + .5, z + .5):
            for k, (dx, dz) in enumerate(((.3, .6), (.7, .4), (.5, .8))):
                w, h = .34, L.level(x, z)
                m.quad("ww_wtall", (m.X(x + dx - w), h + .55, z + dz), (m.X(x + dx - w), h, z + dz),
                       (m.X(x + dx + w), h, z + dz), (m.X(x + dx + w), h + .55, z + dz),
                       [(.5, 0), (.5, 1), (1, 1), (1, 0)])
    people = set(plan.OUT.values())
    for z in range(64):
        for x in range(64):
            if not L.walk[z][x] or L.kind[z][x] != "flat" or (x, z) in L.trail or (x, z) in L.grass \
                    or (x, z) in people or (x, z) in L.deck or L.surf[z][x] != "grass":
                continue
            if noise(x * .3, z * .3, 43) > .64 and (x * 5 + z * 11) % 3:
                colour = "yellow" if 20 <= z < 36 and x < 34 else "pink" if x >= 38 and z >= 25 else "white"
                _plant(m, L, wetland.flowers, x + .5 + .3 * noise(x, z, 47), z + .5, x * 23 + z,
                       1.6, y=L.level(x, z), colour=colour)
    for x, z, fn in ((12.5, 35.5, wetland.log), (31.5, 34.5, wetland.rock), (37.5, 35.5, wetland.bush),
                     (43.5, 41.5, wetland.rock), (57.5, 36.5, wetland.bush), (5.5, 32.5, wetland.rock),
                     (29.5, 15.5, wetland.bush), (38.5, 14.5, wetland.rock), (15.5, 45.5, wetland.log),
                     (53.5, 27.5, wetland.bush), (33.5, 43.5, wetland.rock),
                     (44.5, 20.5, wetland.bush), (50.5, 38.5, wetland.bush), (20.5, 30.5, wetland.bush),
                     (8.5, 53.5, wetland.bush), (10.5, 55.5, wetland.bush), (56.5, 44.5, wetland.rock)):
        if clear(L, x, z, tall=False):
            _plant(m, L, fn, x, z, int(x * 29 + z), 1.15)


def trail_edges(m, L):
    """Grass crumbs creeping over the trail where its tile edges still read as blocks."""
    for x, z in sorted(L.trail):
        if L.kind[z][x] != "flat" or not _in(m, x + .5, z + .5):
            continue
        for a, b in ((x+1,z),(x-1,z),(x,z+1),(x,z-1)):
            if 0 <= a < 64 and 0 <= b < 64 and (a, b) not in L.trail and L.walk[b][a] and noise(x*1.7+a, z*1.7+b, 53) > -.2:
                cx, cz = (x + a + 1) / 2, (z + b + 1) / 2
                y = L.level(x, z) + .04
                w = .75 + .3 * noise(x, z, 59)
                m.flat("ww_turf", m.X(cx - w/2), cz - .22, m.X(cx + w/2), cz + .22, y,
                       (x*.25, .05, x*.25+.25, .95)) if a == x else \
                m.flat("ww_turf", m.X(cx - .22), cz - w/2, m.X(cx + .22), cz + w/2, y,
                       (z*.25, .05, z*.25+.25, .95))


    for x, z in ((8.5, 53.5), (10.5, 55.5), (9.5, 54.5)):   # on the entrance mound itself
        _plant(m, L, wetland.bush, x, z, int(x * 7), 1.2, y=OL.Y(.95))
    for x, z, c in ((44, 21, "white"), (47, 22, "white"), (50, 34, "pink"), (12, 28, "yellow"), (9, 54, "white")):
        for i in range(5):
            _plant(m, L, wetland.flowers, x + i % 3 - 1, z + i // 3, x * 3 + i, 1.3, colour=c)


def furniture(m, L):
    """Fence, lamps, cable boxes, a bench and a noticeboard, all wetland's own pieces."""
    pts = [(12.5, 33.4), (16, 33.4), (19.5, 34.4), (23, 34.4), (25.5, 33.4)]
    for (ax, az), (bx, bz) in zip(pts, pts[1:]):
        if _in(m, (ax + bx) / 2, (az + bz) / 2):
            m.piece(lambda p, a=ax, b=az, c=bx, d=bz: wetland.fence(p, a, b, c, d), 0, OL.Y(2), 0, clip=True)
    for x, z, h in ((39.5, 15.6, 4), (44.5, 15.6, 4), (47.0, 15.6, 4), (15.5, 52.5, 0), (24.5, 50.5, 0), (31.5, 50.5, 0), (41.5, 50.5, 0), (8.5, 22.5, 2), (25.5, 35.5, 0), (29.5, 16.5, 4), (38.5, 16.5, 4)):
        _plant(m, L, wetland.lamp_post, x, z, int(x), y=OL.Y(h))
    for x, z, h in ((17.2, 25.8, 2), (47.2, 30.8, 2), (14.2, 10.2, 4)):
        _plant(m, L, wetland.cable_box, x, z, int(x), y=OL.Y(h))
    _plant(m, L, wetland.bench, 43.1, 11.3, 3, y=OL.Y(6))
    _plant(m, L, wetland.notice_board, 55.9, 11.3, 4, y=OL.Y(6))
    # Mud where the marsh meets low banks, and foam round the boardwalk posts.
    for pts, y in ((((16, 49.6), (20, 50.2), (24, 49.8), (28, 50.4)), OL.Y(OL.RIVER)),
                   (((32, 53), (36, 52.6), (40, 53.2)), OL.Y(OL.RIVER)),
                   (((10, 15.8), (14, 16.4), (19, 16.2)), OL.Y(OL.POOL))):
        if _in(m, pts[1][0], pts[1][1]):
            m.piece(lambda p, q=pts: wetland.mud_rim(p, list(q)), 0, y, 0, clip=True)
    for x, z in ((18, 54), (21, 54), (34, 52), (38, 52), (41, 49)):
        if _in(m, x, z):
            m.piece(lambda p: wetland.foam_ring(p, .35), x, OL.Y(OL.RIVER), z)
    for x, z in ((57.2, 22.6), (58.3, 23.4)):   # upright cable drums, clear of the steps
        if _in(m, x, z):
            m.solid(m.X(x), z, OL.Y(4), [(.52, 0), (.52, .1), (.34, .16), (.34, .62), (.52, .68), (.52, .78)],
                    "ww_timber", "ww_plank", n=12)
    _plant(m, L, wetland.cable_box, 55.5, 23.5, 8, y=OL.Y(4))
    if _in(m, 56, 21):
        m.box("ww_wrockfoot", m.X(54.5), OL.Y(4), 21.2, m.X(58.5), OL.Y(4) + .55, 21.55, .5, .3)
        for i in range(4):                      # one neat stack of planks
            m.box("ww_plank", m.X(56.4), OL.Y(4) + i * .13, 24.6, m.X(58.4), OL.Y(4) + i * .13 + .1, 25.15, .8, .2)
    for x, z in ((55.5, 49.5), (57, 51), (55, 51.5)):
        _plant(m, L, wetland.bush, x, z, int(x*5+z), 1.4, y=OL.Y(3))
    # A maintenance path worn to the turbine terrace's turbine.
    for i in range(16):
        t, u = i / 16, (i + 1) / 16
        at = lambda q: (19.5 - 3.2 * q + .5 * math.sin(q * 5), 29.5 - 3.6 * q)  # noqa: E731
        (ax, az), (bx, bz) = at(t), at(u)
        if _in(m, ax, az):
            m.up("ww_wtrail", [(m.X(ax - .55), OL.Y(2) + .03, az), (m.X(ax + .55), OL.Y(2) + .03, az),
                               (m.X(bx + .55), OL.Y(2) + .03, bz), (m.X(bx - .55), OL.Y(2) + .03, bz)],
                 [(ax * .5, az * .5), ((ax + 1) * .5, az * .5), ((bx + 1) * .5, bz * .5), (bx * .5, bz * .5)])


def dress(m, L):
    woods(m, L)
    water_edge(m, L)
    meadows(m, L)
    trail_edges(m, L)
    furniture(m, L)
