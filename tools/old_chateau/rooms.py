"""The rooms of the Old Chateau. Each function lays out one map: where people can stand, what's in the way, and what it looks like.

After the Strange House of Black 2 / White 2: a hall on two floors, moonlight lying on broken boards, everything else falling away into
black, furniture that isn't where you left it, and one room that has been kept perfectly clean.

The way in: the hall is cut in two by a barricade, with the chandelier down across the stairs. The only door that opens leads into the
library, which runs behind the hall to its far side. Half way through, something heavy is dragged about overhead. When you come back
out the barricade is gone, the chandelier hangs from the ceiling, and it's lit.
"""
from __future__ import annotations

import math

from house import House, MOON, VIOLET, WARM

BLOCKED, FLOOR, QUIET, MAT, DOOR, SHELF = 0x8000, 0x000B, 0x0000, 0x0065, 0x006E, 0x80E1


class Plan(House):
    """A room and its floor plan: walk[x, z] = height for every tile people can stand on."""

    def __init__(self, defs, ambient=(.20, .19, .27), tile=FLOOR):
        super().__init__(defs, ambient)
        self.walk, self.code, self.slopes, self.tile, self.props = {}, {}, [], tile, []

    def floor(self, x0, z0, x1, z1, y=0.0, mat="oc_floor", own=1.0, walk=True):
        self.flat(mat, x0, z0, x1, z1, y, own=own, div=(max(1, 2 * round(x1 - x0)), 2 * round(z1 - z0)))
        if walk:
            for x in range(round(x0), round(x1)):
                for z in range(round(z0), round(z1)):
                    self.walk[x, z] = y

    def block(self, x0, z0, x1=None, z1=None, code=BLOCKED):
        for x in range(x0, x1 if x1 is not None else x0 + 1):
            for z in range(z0, z1 if z1 is not None else z0 + 1):
                self.walk.pop((x, z), None)
                self.code[x, z] = code

    def slope(self, x0, z0, x1, z1, axis, a, b):
        self.slopes.append((x0, z0, x1, z1, axis, a, b))
        for x in range(x0, x1):
            for z in range(z0, z1):
                t = ((x + .5 - x0) / (x1 - x0)) if axis == "x" else ((z + .5 - z0) / (z1 - z0))
                self.walk[x, z] = a + (b - a) * t

    def mat(self, x, z, y=0.0):
        """The way out: step on it and press down."""
        self.walk[x, z], self.code[x, z] = y, MAT
        self.quad("oc_mat", (x - .1, y + .03, z), (x - .1, y + .03, z + 1.05), (x + 1.1, y + .03, z + 1.05), (x + 1.1, y + .03, z), n=(0, 1, 0), own=1.0)
        self.light(x + .5, y + 1.6, z + .6, (1, .95, .8), 2.6, .8)
        self.exempt = (x, z)

    def door(self, x, z, y=0.0):
        self.walk[x, z], self.code[x, z] = y, DOOR

    def put(self, piece, x, z, yaw=0, y=0.0, solid=True, pitch=0, roll=0, s=1.0, wide=None, **kw):
        with self.at(x, y, z, yaw, pitch, roll, s):
            getattr(House, piece)(self, **kw)
        if solid:
            w, d = wide or (1, 1)
            for a in range(math.floor(x - w / 2 + .26), math.ceil(x + w / 2 - .26)):
                for b in range(math.floor(z - d / 2 + .26), math.ceil(z + d / 2 - .26)):
                    self.block(a, b)

    def fallen(self, x, z, yaw=0, solid=True, y=0.0):
        """A chair on its side."""
        self.put("chair", x, z, yaw, y + .28, solid, roll=90)

    def around(self, x, z, r, n, a0=0, skip=(), solid=True):
        """Chairs in a ring, all facing the middle."""
        for i in range(n):
            if i in skip:
                continue
            a = math.radians(a0 + 360 * i / n)
            self.put("chair", x + math.sin(a) * r, z + math.cos(a) * r, math.degrees(a) + 180, solid=solid)

    def carpet_x(self, x0, x1, z, y=0.0, w=1.9):
        """The runner along a corridor."""
        n = round(x1 - x0)
        self.quad("oc_runner", (x0, y + .014, z - w / 2), (x0, y + .014, z + w / 2), (x1, y + .014, z + w / 2), (x1, y + .014, z - w / 2), [(0, x0 * .5), (1, x0 * .5), (1, x1 * .5), (0, x1 * .5)], (0, 1, 0), (n, 2))


def hall(defs, moved):
    m = Plan(defs, (.25, .24, .36) if not moved else (.21, .18, .30))
    m.bounds = (4, 4, 29, 28.6, 5.0, 3.0)
    # ground floor
    m.floor(4, 16, 29, 27)
    m.floor(8, 11, 14, 16)
    m.floor(19, 11, 25, 16)
    m.floor(15, 27, 18, 28)
    m.block(15, 27, 18, 28)
    m.mat(16, 27)
    m.wall(8, 14, 11, 0, 4, gaps=((9.9, 11.1, 2.2),), cap=False)
    m.wall(19, 25, 11, 0, 4, gaps=((21.9, 23.1, 2.2),), cap=False)
    m.doorway(10.5, 11)
    m.doorway(22.5, 11)
    m.wall(4, 8, 16, 0, 4, cap=False)
    m.wall(25, 29, 16, 0, 4, gaps=((25.9, 27.1, 2.2),), cap=False)
    m.doorway(5.6, 16, kind="boards")
    m.doorway(26.5, 16)
    m.side(8, 11, 16, 1, cap=False)
    m.side(25, 11, 16, -1, cap=False)
    m.side(4, 16, 27, 1)
    m.side(29, 16, 27, -1)
    for x, z in ((10, 10), (22, 10), (26, 15)):
        m.door(x, z)
    # the stairs, and the gallery they lead to
    m.stairs(14, 19, 10, 16, 4, 0)
    m.slope(14, 10, 19, 16, "z", 4, 0)
    for x in (14, 18):                                      # nobody climbs over the banister
        m.block(x, 10, x + 1, 16)
    m.floor(4, 5, 29, 10, 4)
    m.floor(4, 10, 8, 16, 4)
    m.floor(25, 10, 29, 16, 4)
    for a, b in ((8, 14), (19, 25)):
        m.floor(a, 10, b, 11, 4, walk=False)
    for x0, x1 in ((4, 8), (25, 29)):
        m.block(x0, 15, x1, 16)
    m.door(26, 15)
    m.wall(4, 29, 5, 4, 5.6, gaps=((23.9, 25.1, 2.2),))
    m.doorway(24.5, 5, 4)
    m.door(24, 4, 4)
    m.side(4, 5, 16, 1, 4, 5.6)
    m.side(29, 5, 16, -1, 4, 5.6)
    m.rail([(8, 4, 15.8), (8, 4, 10.8), (14, 4, 10.8)], gone={(9, 11), (10, 11)})
    m.rail([(19, 4, 10.8), (25, 4, 10.8), (25, 4, 15.8)])
    m.rail([(4, 4, 15.8), (8, 4, 15.8)])
    m.rail([(25, 4, 15.8), (29, 4, 15.8)])
    m.hole(10, 8, 1.35, 4)
    m.block(9, 7, 11, 9)
    # the windows, and the moon coming through them
    m.window(16.5, 5.0, 5, 2.5, 4.1)
    m.window(13.2, 5.2, 5, 1.5, 3.2)
    m.window(19.8, 5.2, 5, 1.5, 3.2)
    m.moonlight(16.5, 21.4, 7.0, 5.0, top=(16.5, 9.0, 5.3), power=1.5 if not moved else .9)
    m.light(16.5, 7, 7.5, MOON, 8, .8)
    m.light(16.5, 4.5, 13, MOON, 6, .7)
    # what's on the walls
    m.picture(9.0, 5.7, 5, 0, 1.5, 0 if moved else 5)
    m.picture(11.1, 5.9, 5, 1, 1.2)
    m.picture(21.9, 5.8, 5, 2, 1.3, -4 if moved else 0)
    m.decal("oc_damp", 6.2, 6.4, 5.04, 2.6, 2.6)
    m.decal("oc_crack", 7.4, 4.6, 5.05, 1.6, 4.6)
    m.decal("oc_damp", 27.2, 6.0, 5.04, 2.4, 3.0)
    m.decal("oc_crack", 12.9, .8, 11.04, 1.2, 3.0)
    m.decal("oc_damp", 20.3, 1.2, 11.04, 1.8, 2.4)
    m.decal("oc_damp", 28.2, 1.0, 16.04, 1.6, 2.4)
    m.web(4.05, 9.5, 5, 1.6)
    m.web(28.95, 9.5, 5, 1.6, False)
    m.web(8.05, 3.6, 11, 1.2)
    m.web(24.95, 3.6, 11, 1.2, False)
    m.picture(24.2, 1.6, 11, 1, 1.1, 0 if moved else 8)
    m.put("clock", 7.3, 16.5)
    m.put("urn", 13.4, 16.6)
    m.put("urn", 19.6, 16.6)
    # ground floor: a carpet to the stairs, worn through
    for z0, z1 in ((16, 19), (19, 23), (23, 27)):
        m.quad("oc_runner", (15.4, .014, z0), (15.4, .014, z1), (17.6, .014, z1), (17.6, .014, z0), [(0, z0 * .25), (0, z1 * .25), (1, z1 * .25), (1, z0 * .25)], (0, 1, 0), (2, 2 * (z1 - z0)))
    m.spill("oc_rug", 9.2, 21.6, 4.6, 4.0, .017, -13)
    m.spill("oc_rug", 25.4, 22.4, 4.2, 3.6, .017, 9)
    m.hole(26.6, 25.4, .85)
    m.block(26, 25, 27, 26)
    m.props.append((523, 12.5, 0, 12.5))                # the statue that always seemed to glare
    m.block(12, 12)
    if not moved:
        with m.at(16.4, 1.05, 18.4, yaw=16, roll=22, s=1.7):      # it came down across the foot of the stairs
            m.chandelier(False, True)
        for x, z, y in ((14.9, 19.9, 40), (18.4, 17.4, -20), (15.2, 17.0, 75), (17.9, 20.0, 10)):
            m.spill("oc_shine", x, z, .3, .14, .03, y)
        m.shadow_at(16.4, 18.4, 5.0, 3.6)
        m.block(14, 16, 19, 20)
        # the barricade: everything there was, piled up from wall to wall
        m.put("cabinet", 20.6, 17.0, -6, wide=(2, 1), w=1.8)
        m.put("chair", 20.4, 16.9, 30, 2.2, False, roll=180, s=1)
        m.put("sofa", 20.7, 18.7, 86, wide=(1, 2))
        m.put("crate", 20.4, 20.6, 12)
        m.put("crate", 21.2, 21.3, -8)
        m.put("crate", 20.8, 21.0, 24, .9, False, s=.86)
        m.fallen(20.6, 19.9, 140, False, .9)
        m.put("table", 20.8, 23.0, 88, 1.25, True, roll=0, pitch=88, wide=(1, 2), w=2.3, d=1.3, cloth=False)
        m.fallen(20.3, 22.4, 35, False)
        m.put("shelf", 20.8, 25.2, -84, wide=(1, 2), w=2.1, h=2.4, rows=3)
        m.fallen(20.2, 26.2, 200, False)
        m.put("chair", 21.2, 26.4, 200)
        m.block(20, 16, 22, 27)
        m.put("sheeted", 5.6, 19.4, 90, w=1.5, h=1.5)
        m.put("sheeted", 5.6, 23.8, 82, w=1.1, h=1.7)
        m.put("sheeted", 27.4, 20.0, -90, w=1.6, h=1.4)
        m.put("lamp", 28.2, 23.9, lit=False)
        m.fallen(11.4, 24.6, 60)
        m.fallen(24.2, 19.4, 110)
        m.sconce(12.2, 1.9, 11, False)
        m.sconce(8.9, 1.9, 11, True, .75, 5)
        m.sconce(24.2 - 3.2, 1.9, 11, False)
        m.sconce(27.9, 1.9, 16, True, .7, 5)
        m.sconce(23.1 + .4, 6.0, 5, False)
    else:
        with m.at(16.5, 5.2, 20.4, s=1.7):                        # back where it belongs, and burning
            m.box("oc_iron", .04, 1.9, .04, .9, own=.5)
            m.chandelier(True)
        for x, y, z in ((12.2, 1.9, 11), (8.9, 1.9, 11), (21.0, 1.9, 11), (24.0, 1.9, 11), (27.9, 1.9, 16), (7.4, 6.4, 5), (23.4, 6.2, 5), (26.4, 6.2, 5)):
            m.sconce(x, y, z, True, .62, 4.6)
        m.around(9.2, 21.6, 2.3, 7, 12)                    # seven chairs, and somebody small in the middle of them
        m.put("doll", 9.2, 21.6)
        for k, (x, z) in enumerate(((13.2, 18.2), (19.8, 18.2))):   # the sheets stand either side of the stairs now, facing the door
            m.put("sheeted", x, z, (12, -12)[k], w=1.05, h=2.0, d=.8)
        m.put("sheeted", 27.6, 21.6, -60, w=1.1, h=1.9, d=.8)
        m.put("crate", 27.4, 18.4, 10)
        m.put("crate", 27.4, 18.4, -14, .9, False, s=.9)
        m.put("crate", 27.4, 18.4, 22, 1.74, False, s=.8)
        m.put("horse", 23.6, 22.6, 24, y=.0, wide=(1, 1))
    return m


def library(defs):
    m = Plan(defs, (.17, .16, .23))
    m.bounds = (2, 5, 31, 14.6, 3.2, 3.0)
    m.floor(2, 5, 31, 8)
    m.floor(2, 8, 10, 12)
    m.floor(23, 8, 31, 12)
    m.floor(2, 12, 31, 14)
    m.floor(12, 8, 21, 12, -1, "oc_floor_dk", 1.15)        # the reading pit
    for x0, x1, a, b in ((10, 12, 0, -1), (21, 23, -1, 0)):
        for i in range(4):
            y = a + (b - a) * (i + .5) / 4
            hi = max(a, b) - .25 * (i if a > b else 3 - i)
            m.flat("oc_floor", x0 + i * .5, 8, x0 + i * .5 + .5, 12, hi - .125, div=(1, 4))
            q = x0 + (i + 1) * .5 if a > b else x0 + i * .5
            m.quad("oc_wood", (q, hi - .1, 8), (q, hi - .4, 8), (q, hi - .4, 12), (q, hi - .1, 12), [(0, 0), (0, .2), (4, .2), (4, 0)], (1 if a > b else -1, 0, 0), (4, 1))
    m.slope(10, 8, 12, 12, "x", 0, -1)
    m.slope(21, 8, 23, 12, "x", -1, 0)
    m.quad("oc_panel", (10, 0, 8), (10, -1, 8), (23, -1, 8), (23, 0, 8), [(10, 0), (10, 1), (23, 1), (23, 0)], (0, 0, 1), (13, 1), .8)
    for x0, x1 in ((10, 23),):                             # you go down into it by the steps, not over the edge
        m.block(x0, 6, x1, 8)
        m.block(x0, 12, x1, 13)
    m.wall(2, 31, 5, 0, 4.6)
    m.side(2, 5, 14, 1, 0, 4.6)
    m.side(31, 5, 14, -1, 0, 4.6)
    m.block(2, 5, 31, 6, SHELF)
    r = m.r
    for i, x in enumerate(range(3, 31, 2)):                # books to the ceiling
        if x in (15, 17):
            continue
        m.put("shelf", x + .0, 5.35, solid=False, w=1.94, h=3.7, rows=5, full=i % 3 > 0)
    m.block(15, 5, 18, 6)
    m.picture(16.0, 1.5, 5, 0, 2.2)                         # over the reading pit: the girl again, twice as large
    m.decal("oc_damp", 17.9, 1.0, 5.04, 1.6, 2.6)
    m.web(2.05, 4.4, 5.6, 1.3)
    m.web(30.9, 4.4, 5.6, 1.3, False)
    # the shelves that stand free: only the pit leads from one side to the other
    for x in (11.0, 22.0):
        m.put("shelf", x, 7.0, wide=(2, 1), w=1.9, h=2.5)
        m.block(int(x) - 1, 6, int(x) + 1, 8)
    with m.at(11.4, .0, 12.9, yaw=8, pitch=-62):            # this one has gone over
        m.shelf(2.0, 2.6)
    m.block(10, 12, 13, 14)
    m.put("shelf", 22.0, 13.2, wide=(2, 1), w=1.9, h=2.5)
    m.block(21, 12, 23, 14)
    m.put("shelf", 7.0, 9.4, wide=(2, 1), w=2.0, h=2.3)
    m.put("shelf", 27.0, 8.6, wide=(2, 1), w=2.0, h=2.3)
    m.rail([(12, 0, 12.1), (21, 0, 12.1)])
    m.rail([(12, 0, 7.85), (21, 0, 7.85)])
    m.block(13, 13, 21, 14)
    m.put("table", 16.5, 10.0, y=-1, wide=(3, 2), w=2.6, d=1.5)
    with m.at(16.5, -.08, 9.8):
        m.candelabra(True, power=1.25)
    m.light(16.5, 1.4, 11.4, VIOLET, 7, .7)
    with m.at(17.3, -.08, 10.3, yaw=-20):
        m.book(True)
    for x, z, c, y in ((15.5, 9.9, 8, 20), (15.6, 10.3, 10, -30)):
        with m.at(x, -.08, z, yaw=y):
            m.book(cell=c)
    m.put("chair", 16.5, 8.75, 0, -1, False)
    m.put("chair", 14.3, 10.2, 70, -1)
    m.fallen(18.9, 9.0, 40, y=-1)
    m.spill("oc_rug", 16.5, 10.1, 5.4, 3.4, -.984, 5)
    for i in range(26):                                     # books, thrown about
        x, z = r.uniform(2.6, 30.4), r.uniform(6.3, 13.4)
        y = -1 if 12 < x < 21 and 8 < z < 12 else 0
        if (10 <= x <= 12.2 or 20.8 <= x <= 23) and 8 < z < 12:
            continue
        with m.at(x, y + .01, z, yaw=r.uniform(0, 180)):
            m.book(r.random() < .35, r.choice((6, 8, 10, 14, 2)))
    m.put("desk", 25.8, 10.8, 0, wide=(2, 1))
    m.put("chair", 25.8, 12.0, 160, solid=False)
    with m.at(25.4, .92, 10.8, yaw=10):
        m.book(True)
    with m.at(26.4, .92, 10.7):
        m.candle(.26, True, .8, .6, 5)
    m.put("sheeted", 3.6, 8.8, 60, w=1.2, h=1.6)
    m.put("lamp", 29.8, 11.6, lit=False)
    m.sconce(9.2, 2.2, 5.62, False)
    m.sconce(4.0, 2.2, 5.62, True, .7, 5)
    m.mat(4, 13)
    m.mat(28, 13)
    m.fallen(7.6, 11.6, 15)
    m.block(25, 10, 27, 11)
    return m


def dining(defs, moved):
    m = Plan(defs, (.21, .20, .30) if not moved else (.19, .16, .27))
    m.bounds = (2, 5, 31, 13.6, 3.0, 2.4)
    m.floor(9, 5, 31, 13)
    m.floor(8.6, 5, 9, 13, walk=False)
    m.floor(2, 5, 9, 13, 0, "oc_floor_dk")
    m.wall(8.6, 31, 5, 0, 5.0)
    m.wall(2, 8.4, 5, 0, 4.0)
    m.side(2, 5, 13, 1, 0, 4)
    m.side(31, 5, 13, -1, 0, 5)
    m.side(8.6, 5, 10, 1, 0, 5.0)                           # between kitchen and dining room
    m.flat("oc_wood", 8.2, 5, 8.6, 10, 5.02, rate=1, own=.6)
    m.quad("oc_wood", (8.2, 5, 10), (8.2, 0, 10), (8.6, 0, 10), (8.6, 5, 10), n=(0, 0, 1))
    m.block(8, 5, 9, 10)
    m.block(8, 12, 9, 13)
    for x, a in ((13.6, 1), (18.6, -1), (23.6, 2)):
        m.spill("oc_rug", x, 9.3, 5.2, 5.6, .013 + .001 * a, a)
    m.mat(19, 12)
    # the fire, the windows
    with m.at(19.5, 0, 5.2):
        m.fireplace(moved)
    m.block(17, 5, 22, 6)
    m.picture(19.5, 3.0, 5.42, 1, 1.5)
    for x in (12.6, 26.4):
        m.window(x, 1.2, 5, 1.7, 3.3)
    m.moonlight(13.6, 8.6, 3.0, 5.0, top=(12.6, 4.2, 5.3), power=1.25 if not moved else .7)
    m.moonlight(25.4, 8.4, 3.0, 5.0, top=(26.4, 4.2, 5.3), power=1.25 if not moved else .7)
    m.picture(15.5, 1.9, 5, 0, 1.2, 4)
    m.picture(23.5, 1.9, 5, 2, 1.2)
    m.decal("oc_damp", 10.2, 1.6, 5.04, 2.0, 2.8)
    m.decal("oc_crack", 29.4, .9, 5.04, 1.4, 3.8)
    m.web(30.95, 4.7, 5, 1.5, False)
    m.web(9.05, 4.7, 5, 1.4)
    # the table, laid for twelve
    m.put("table", 18.5, 9.0, wide=(13, 2), w=12.6, d=1.7)
    for i, x in enumerate((13.5, 15.5, 17.5, 19.5, 21.5, 23.5)):
        for z, yaw in ((7.55, 0), (10.45, 180)):
            tz = 8.45 if z < 9 else 9.55
            if not moved:
                m.put("chair", x, z, yaw)
                with m.at(x, .925, tz):
                    m.tube("oc_col", [(.10, 0), (.22, .03)], 8, cell=12)
            else:                                           # every chair is up on the table, legs in the air, but one
                if (i, yaw) == (3, 180):
                    m.put("chair", x, 10.6, 180)
                    continue
                m.put("chair", x + .06 * math.sin(i * 3), tz + (.05 if yaw else -.05), yaw + 7 * math.sin(i * 5), .95 + .52, False, roll=180)
                if i % 2:
                    with m.at(x + .5, .015, z + (.7 if yaw else -.4), yaw=40 * i):
                        m.box("oc_col", .16, .02, .12, cell=12)
                        m.box("oc_col", .10, .02, .16, 0, .2, .1, cell=12)
    for x in (14.5, 18.5, 22.5):
        with m.at(x, .925, 9.0):
            m.candelabra(moved, power=1.0)
    with m.at(16.5, .925, 9.0):
        m.tube("oc_col", [(.34, 0), (.36, .05), (.10, .30), (.02, .34)], 8, cell=5)       # better not lift the lid
    # the head of the table
    m.floor(27, 5, 31, 13, .5)
    for z0, z1 in ((5, 13),):
        m.quad("oc_wood", (27, .5, z0), (27, .25, z0), (27, .25, z1), (27, .5, z1), [(0, 0), (0, .25), (8, .25), (8, 0)], (-1, 0, 0), (8, 1), 1.2)
        m.flat("oc_floor", 26.5, z0, 27, z1, .25, div=(1, 8))
        m.quad("oc_wood", (26.5, .25, z0), (26.5, 0, z0), (26.5, 0, z1), (26.5, .25, z1), [(0, 0), (0, .25), (8, .25), (8, 0)], (-1, 0, 0), (8, 1), 1.1)
    m.slope(26, 5, 27, 13, "x", 0, .5)
    m.spill("oc_rug", 29.0, 9.0, 3.4, 4.0, .514, 90)
    with m.at(30.2, .5, 9.0, yaw=-90, s=1.35):               # a chair with a very high back
        m.box("oc_wood", 1.0, .5, .8)
        m.box("oc_quilt", .8, .12, .7, .5, own=.6)
        m.box("oc_wood", 1.0, 2.3, .16, 0, 0, -.40)
        m.box("oc_quilt", .7, 1.3, .05, .7, 0, -.30, own=.6)
        for s in (-1, 1):
            m.box("oc_wood", .14, .34, .8, .5, .5 * s)
            m.box("oc_col", .16, .16, .16, 2.3, .42 * s, -.4, cell=3)
    m.block(30, 8, 31, 10)
    for z in (6.4, 11.8):
        with m.at(29.6, .5, z):
            m.candelabra(moved, 1.35, .9)
        m.block(29, int(z), 30, int(z) + 1)
    # the kitchen
    m.quad("oc_stone", (2.2, 1.0, 6.2), (2.2, 0, 6.2), (7.6, 0, 6.2), (7.6, 1.0, 6.2), [(0, 0), (0, 1), (5, 1), (5, 0)], (0, 0, 1), (5, 1))
    m.flat("oc_wood", 2.2, 5, 7.6, 6.3, 1.0, rate=1)
    m.block(2, 5, 8, 6)
    for x, c in ((2.9, 5), (3.8, 2), (5.2, 5)):
        with m.at(x, 1.0, 5.6):
            m.tube("oc_col", [(.20, 0), (.24, .26), (.22, .28)], 8, cell=c)
    m.box("oc_col", 5.0, .06, .06, 2.5, 5.0, 5.3, cell=5)
    for i, x in enumerate((3.0, 3.7, 4.5, 5.4, 6.4)):         # pans, and other things, on their hooks
        with m.at(x, 1.62 + .1 * (i % 2), 5.34, roll=(4, -6, 0, 9, -3)[i]):
            m.box("oc_col", .04, .84, .03, 0, cell=4)
            if i % 2:
                m.box("oc_col", .16, .44, .03, -.30, cell=9 if i == 1 else 4)
            else:
                m.box("oc_col", .36, .36, .05, -.22, cell=5)
    m.put("table", 4.6, 8.6, wide=(3, 1), w=2.6, d=1.0, cloth=False)
    with m.at(4.2, .92, 8.6, yaw=20):
        m.box("oc_oak", .9, .06, .5)
        m.box("oc_col", .5, .03, .10, .06, .1, 0, cell=9)
        m.box("oc_col", .20, .05, .07, .06, .44, 0, cell=5)
    m.put("crate", 2.7, 10.7, 8)
    m.put("crate", 3.4, 11.9, -12)
    m.put("crate", 2.7, 10.7, 30, .9, False, s=.75)
    m.block(2, 11, 3, 12)
    m.sconce(7.4, 2.0, 5, moved, .7, 5)
    m.light(4.6, 2.4, 9.5, MOON, 5, .5)
    m.sconce(10.9, 2.2, 5, moved, .6, 4.4)
    m.sconce(28.4, 2.7, 5, moved, .7, 4.6)
    m.hole(24.6, 11.9, .6)
    m.block(24, 11, 25, 13)
    return m


def corridor(defs):
    m = Plan(defs, (.15, .14, .22))
    m.bounds = (2, 3, 37, 7.6, 2.4, 2.6)
    top = 4.4
    for x0, x1, y in ((2, 14, 1), (16, 23, 0), (25, 37, -1)):
        m.floor(x0, 3, x1, 7, y)
    for x0, a, b in ((14, 1, 0), (23, 0, -1)):               # the whole wing has sunk
        for i in range(4):
            m.flat("oc_floor", x0 + i * .5, 3, x0 + i * .5 + .5, 7, a - .25 * i - .125, div=(1, 4))
            m.quad("oc_wood", (x0 + i * .5, a - .25 * i + .125 * (i > 0), 3), (x0 + i * .5, a - .25 * i - .13, 3), (x0 + i * .5, a - .25 * i - .13, 7), (x0 + i * .5, a - .25 * i + .125 * (i > 0), 7), [(0, 0), (0, .25), (4, .25), (4, 0)], (1, 0, 0), (4, 1), .8)
        m.slope(x0, 3, x0 + 2, 7, "x", a, b)
    doors = {4: 1, 11: 1, 19: 0, 27: -1, 34: -1}
    for x0, x1, y in ((2, 14, 1), (14, 16, 0), (16, 23, 0), (23, 25, -1), (25, 37, -1)):
        m.wall(x0, x1, 3, y, top - y, gaps=[(d - .1, d + 1.1, 2.2) for d in doors if x0 <= d < x1])
    for d, y in doors.items():
        m.doorway(d + .5, 3, y)
        m.door(d, 2, y)
    m.side(2, 3, 7, 1, 1, top - 1)
    m.side(37, 3, 7, -1, -1, top + 1)
    m.carpet_x(2.6, 14, 5.1, 1)
    m.carpet_x(16, 23, 5.1, 0)
    m.carpet_x(25, 36.4, 5.1, -1)
    m.mat(19, 6)
    for x, y, k, t in ((7.6, 2.4, 0, 0), (13.1, 2.5, 2, 6), (17.2, 1.8, 1, 0), (21.9, 1.6, 0, -9), (24.0, 1.4, 2, 0), (30.8, .9, 0, 0), (36.0, 1.0, 1, 12)):
        m.picture(x, y, 3, k, 1.15, t)
    for x, y, on in ((2.9, 2.9, False), (9.3, 2.9, True), (15.4, 2.3, False), (18.4, 1.9, True), (25.9, .9, True), (29.2, .9, False), (32.4, .9, False), (35.4, .9, False)):
        m.sconce(x, y, 3, on, .9, 5.0)
    m.light(35.0, 1.2, 5.4, MOON, 4.0, .35)
    m.decal("oc_damp", 6.0, 1.9, 3.04, 1.6, 2.4)
    m.decal("oc_crack", 9.9, 1.6, 3.05, 1.2, 2.8)
    m.decal("oc_damp", 23.0, .2, 3.04, 2.0, 2.8)
    m.decal("oc_claw", 29.4, -.6, 3.05, 1.6, 2.0)
    m.decal("oc_claw", 31.9, -.3, 3.05, 1.5, 1.8, True)
    m.web(2.05, 4.1, 3, 1.2)
    m.web(36.95, 4.1, 3, 1.4, False)
    m.web(16.05, 4.1, 3, 1.0)
    m.hole(32.2, 5.3, .95, -1)
    m.block(31, 5, 33, 6)
    m.put("urn", 6.4, 3.6, y=1)
    m.put("urn", 21.0, 3.6)
    m.put("urn", 28.9, 3.6, y=-1)
    m.put("horse", 2.9, 5.6, 78, 1)
    m.put("sheeted", 36.2, 4.6, -90, -1, w=1.1, h=1.9, d=.8)
    m.fallen(26.4, 6.3, 30, y=-1)
    m.put("chair", 14.6 - 1.6, 3.7, 0, 1)
    return m


def shell(m, x0, x1, z0=4, z1=10, clean=False, dark=False, h=3.8, mat=True):
    """The four walls of a bedroom."""
    p = ("oc_paper_cl", "oc_panel_cl", "oc_crown") if clean else ("oc_paper", "oc_panel", "oc_crown")
    m.floor(x0, z0, x1, z1, 0, "oc_floor_ok" if clean else "oc_floor_dk" if dark else "oc_floor")
    m.wall(x0, x1, z0, 0, h, *p)
    m.side(x0, z0, z1, 1, 0, h, *p)
    m.side(x1, z0, z1, -1, 0, h, *p)
    if mat:
        m.mat(x0 + (x1 - x0) // 2, z1 - 1)
    if not clean:
        m.web(x0 + .05, h - .3, z0, 1.1)
        m.web(x1 - .05, h - .3, z0, 1.2, False)


def lumber(defs):
    """West: where the furniture was put away. It looks up when you come in."""
    m = Plan(defs, (.17, .16, .25))
    m.bounds = (4, 4, 13, 10.6, 2.6, 2.0)
    shell(m, 4, 13)
    m.window(8.5, 1.0, 4, 1.5, 2.5)
    m.moonlight(8.5, 7.2, 2.6, 3.6, top=(8.5, 3.2, 4.3), power=1.1)
    m.put("shelf", 5.4, 4.5, wide=(2, 1), w=1.9, h=2.4)
    m.put("sheeted", 11.8, 5.2, -24, w=1.2, h=1.9, d=.8)
    m.put("sheeted", 11.6, 7.4, -70, w=1.5, h=1.5)
    m.put("sheeted", 5.0, 8.4, 70, w=1.1, h=1.8, d=.8)
    m.put("crate", 10.6, 4.7, 9)
    m.put("crate", 10.6, 4.7, -20, .9, False, s=.8)
    with m.at(10.6, 1.62, 4.75, yaw=-14):
        m.doll()
    m.put("horse", 11.5, 8.9, -30)
    m.fallen(7.2, 8.6, 200)
    m.decal("oc_damp", 12.0, 1.2, 4.04, 1.6, 2.2)
    m.sconce(7.0, 2.1, 4, False)
    return m


def watching(defs):
    """Next: the television, and the chairs that were pulled up to it."""
    m = Plan(defs, (.13, .13, .19))
    m.bounds = (4, 4, 13, 10.6, 2.6, 2.0)
    shell(m, 4, 13, dark=True)
    m.put("television", 9.0, 4.6, solid=False)
    m.block(8, 4, 10, 5)
    m.around(9.0, 5.0, 3.1, 8, 0, skip=(0, 2, 3, 4, 5, 6))
    for x, z, a in ((5.6, 6.2, 104), (6.8, 7.6, 132), (12.0, 6.4, -112)):
        m.put("chair", x, z, a)
    with m.at(6.8, .54, 7.6, yaw=132):
        m.doll()
    m.put("shelf", 5.3, 4.5, wide=(2, 1), w=1.8, h=2.2, rows=3)
    m.put("sofa", 11.9, 8.6, -80, wide=(1, 2))
    m.picture(11.6, 1.8, 4, 2, 1.2, 14)
    m.decal("oc_damp", 6.9, 1.2, 4.04, 1.6, 2.2)
    m.decal("oc_crack", 12.4, .6, 4.05, 1.0, 2.8)
    m.spill("oc_rug", 8.7, 7.2, 4.0, 3.2, .017, 5)
    return m


def nursery(defs):
    """The middle room. Somebody still looks after it."""
    m = Plan(defs, (.52, .47, .46), QUIET)
    m.bounds = (4, 4, 13, 11.4, 2.0, 1.0)
    shell(m, 4, 13, clean=True)
    m.window(8.5, 1.1, 4, 1.7, 2.4)
    m.spill("oc_rug_cl", 8.5, 7.0, 4.4, 3.4)
    m.put("bed", 11.8, 5.6, wide=(1, 2), linen="oc_linen", quilt="oc_quilt")
    m.block(11, 4, 13, 7)
    m.put("lamp", 10.4, 4.7, power=1.15)
    m.put("lamp", 4.8, 9.2, power=.9)
    m.put("cabinet", 5.3, 4.5, wide=(2, 1), w=1.5, h=1.7)
    m.put("horse", 5.4, 7.0, -40)
    m.put("doll", 12.0, 8.4, -50)
    for x, z, y, c, a in ((6.4, 8.7, 0, 7, 10), (6.85, 8.6, 0, 9, 40), (6.6, 8.65, .28, 11, 20)):
        with m.at(x, y, z, yaw=a):
            m.box("oc_col", .28, .28, .28, cell=c)
    m.block(6, 8, 7, 9)
    m.picture(6.6, 1.9, 4, 0, 1.0)
    with m.at(7.4, 0, 4.0):
        m.box("oc_col", .9, .5, .5, 0, -.0, .4, cell=13)
        m.box("oc_col", .96, .08, .56, .5, -.0, .4, cell=12)
    m.block(7, 4, 8, 5)
    m.light(8.5, 3, 8, WARM, 7, .5)
    return m


def empty(m, x0):
    """East: nothing in it but a chair with its face to the wall."""
    m.put("chair", x0 + 2.4, 5.1, 180)
    m.decal("oc_claw", x0 + 2.3, .9, 4.05, 2.6, 2.2)
    m.decal("oc_claw", x0 + 6.6, .5, 4.05, 1.8, 2.6, True)
    m.decal("oc_damp", x0 + 7.9, 1.0, 4.04, 1.8, 2.4)
    m.decal("oc_crack", x0 + 4.4, .8, 4.05, 1.2, 2.8)
    m.window(x0 + 5.6, 1.1, 4, 1.3, 2.3, False)
    m.moonlight(x0 + 5.4, 7.4, 2.4, 3.2, top=(x0 + 5.6, 3.0, 4.3), power=1.05)
    m.hole(x0 + 7.4, 7.2, .8)
    m.block(x0 + 7, 6, x0 + 8, 8)


def beds(defs):
    """Two beds, both slept in. You can see through to the next room, or it seems so."""
    m = Plan(defs, (.16, .15, .24))
    m.bounds = (4, 4, 22, 10.6, 2.6, 1.6)
    shell(m, 4, 13)
    m.put("bed", 5.6, 5.8, wide=(2, 3), lump=True)
    m.put("bed", 11.4, 5.8, wide=(2, 3), lump=False)
    m.block(5, 4, 7, 7)
    m.block(10, 4, 13, 7)
    m.window(8.5, 1.1, 4, 1.5, 2.4)
    m.moonlight(8.5, 7.4, 2.2, 3.2, top=(8.5, 3.0, 4.3), power=1.0)
    m.picture(5.6, 2.0, 4, 2, 1.0, 3)
    m.picture(11.4, 2.0, 4, 1, 1.0)
    m.put("cabinet", 12.2, 8.6, -90, wide=(1, 2), w=1.4, h=1.9)
    with m.at(7.4, 0, 4.7):
        m.box("oc_wood", .7, .7, .6)
        with m.at(0, .7, 0):
            m.candle(.24, True, .8, .6, 4.6)
    m.block(7, 4, 8, 5)
    shell(m, 13, 22, mat=False)
    empty(m, 13)
    for x in range(13, 22):
        for z in range(4, 10):
            m.block(x, z)
    return m


def last(defs):
    m = Plan(defs, (.16, .15, .24))
    m.bounds = (4, 4, 13, 10.6, 2.6, 2.0)
    shell(m, 4, 13)
    empty(m, 4)
    return m
