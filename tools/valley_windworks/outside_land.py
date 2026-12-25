"""The shape of the land outside Valley Windworks: one river valley climbed towards the station.

    meadow 0 -> boardwalk -> islet -> arch 1 -> north bank 0 -> turbine terrace 2 -> pool terrace 4
    -> cambered footbridge -> apron 4 -> grand steps -> forecourt and station 6
    and back down the east side: east meadow 2 -> hops -> shelf 1 -> hop -> east bank 0 -> boardwalks

plan.py gives the walkable minimum of every place. The outlines here bend and widen past those rectangles,
the lower terrace always runs on to the foot of the next cliff, and the land nobody can reach keeps rising
to the edge of the map and beyond it. tools/verity_bluffs/vb_mesh.py draws the result as one organic
surface, so a border drawn here as tiles comes out rounded at its corners and wandering a little.

Heights in plan.py are relative. Route 205 walks at BDHC 5 tiles with its river at 4.5, so plan 0 is drawn
height BASE and BDHC counts one more tile on top of that. Route 206's river sits three tiles lower again,
which is why the river leaves through cascades in a bluffed channel on the southeast side.
"""
from __future__ import annotations

import math
from collections import deque

import plan

W = H = 64
BASE = 4.0                      # plan height 0, drawn: Route 205's ground
RIVER, POOL, UPPER = -0.5, 3.5, 5.5        # plan heights of the water
LOWER, LOWEST = -2.0, -3.5      # the cascades on the way to Route 206, whose river is at plan -3.5
WATER = {"river"}
GRASSY = {"grass", "mix"}
CLIMB = 1.25                    # the engine refuses a bigger break in the ground
BRIDGE_RISE = 0.6               # the footbridge's camber: a flat one leaves 36 level steps, and the gate allows 32


def Y(h):
    """A plan height as the mesh draws it."""
    return h + BASE


def tiles(x0, z0, x1, z1):
    return ((x, z) for z in range(z0, z1) for x in range(x0, x1))


def boardwalk_height(x):
    """The marsh boardwalk arches a little over the channel, as timber on posts does."""
    x0, _, x1, _ = plan.DECKS["boardwalk"][0]
    return 0.45 * math.sin(math.pi * min(1.0, max(0.0, (x - x0) / (x1 - x0))))


def bridge_height(x):
    """The footbridge deck at plan x: level with both landings, arched over the gully."""
    x0, _, x1, _ = plan.DECKS["footbridge"][0]
    return 4.0 + BRIDGE_RISE * math.sin(math.pi * min(1.0, max(0.0, (x - x0) / (x1 - x0))))


# The land, painted from the valley floor upwards. Later entries win, so a high terrace cuts its cliff into
# the lower ground that was laid first. (rectangles, plan height, walkable, surface)
LAND = [
    # -- the floor, then the banks that close the valley in
    ([(0, 0, 64, 64)], 0, 0, "grass"),
    ([(0, 58, 64, 64)], 2, 0, "mix"),
    ([(0, 60, 64, 64), (6, 59, 18, 60), (34, 59, 52, 60)], 3, 0, "mix"),
    ([(10, 62, 30, 64), (40, 62, 64, 64), (0, 63, 64, 64)], 4, 0, "mix"),
    ([(56, 40, 64, 58)], 2, 0, "mix"),
    ([(58, 42, 64, 56), (54, 48, 58, 53)], 3, 0, "mix"),
    ([(0, 33, 18, 46)], 1, 0, "mix"),
    ([(0, 30, 14, 42), (2, 42, 10, 46)], 2, 0, "mix"),
    ([(0, 36, 8, 46)], 3, 0, "mix"),

    # -- low ground people use. Each bank runs on to the next cliff, and the story's ground is all in here.
    ([(8, 33, 32, 43), (15, 42, 25, 43)], 0, 1, "grass"),                       # north bank and the cliff foot west of it
    ([(36, 36, 58, 48)], 0, 1, "grass"),                                        # east bank
    ([(0, 50, 16, 58), (4, 49, 12, 50), (3, 58, 12, 59), (14, 51, 17, 53), (14, 55, 17, 57)], 0, 1, "grass"),
    ([(24, 50, 31, 57), (26, 57, 30, 58), (23, 51, 24, 53), (31, 53, 32, 56)], 0, 1, "grass"),
    ([(38, 37, 60, 41), (40, 36, 44, 37), (57, 40, 59, 41)], 1, 1, "grass"),     # shelf
    ([(4, 20, 33, 36)], 2, 1, "grass"),                                         # turbine terrace, trimmed below
    ([(37, 25, 62, 37)], 2, 1, "grass"),                                        # east meadow, trimmed below

    # -- the foothills come back over the west end of the banks, so the valley narrows towards Route 205
    ([(0, 33, 10, 38), (0, 38, 7, 42)], 2, 0, "mix"),
    ([(0, 36, 6, 46), (4, 40, 8, 43)], 3, 0, "mix"),
    ([(6, 42, 14, 46), (10, 39, 15, 42), (8, 38, 12, 40)], 1, 0, "mix"),
    ([(13, 39, 32, 43), (18, 36, 32, 39), (15, 37, 18, 39)], 0, 1, "grass"),
    # the turbine terrace's south edge steps in and out; the bank below takes up what it gives back
    ([(4, 33, 10, 36), (25, 35, 26, 36), (29, 34, 33, 36), (19, 35, 25, 36)], 0, 1, "grass"),
    ([(10, 34, 14, 36), (14, 35, 19, 36)], 0, 1, "grass"),
    ([(37, 25, 42, 28), (37, 36, 40, 37), (60, 25, 62, 29)], 1, 1, "grass"),     # spurs of the shelf round the east meadow

    # -- high terraces, with lobes where the cliff should swing out or bite in
    ([(6, 23, 33, 33), (4, 25, 6, 31), (10, 33, 19, 34), (19, 33, 25, 35), (29, 33, 32, 34), (5, 31, 10, 33)], 2, 1, "grass"),
    ([(38, 16, 60, 25), (38, 13, 47, 16), (51, 13, 60, 16), (40, 25, 49, 26), (50, 25, 54, 27), (57, 25, 61, 28),
      (37, 17, 38, 23), (60, 18, 62, 23), (44, 26, 48, 27)], 4, 1, "grass"),      # apron
    ([(4, 8, 30, 20), (6, 7, 28, 8), (12, 20, 29, 21), (6, 20, 9, 21), (30, 16, 32, 20),
      (3, 16, 4, 20)], 4, 1, "grass"),                                          # pool terrace
    ([(40, 8, 58, 13), (38, 9, 40, 12), (58, 9, 60, 12), (42, 13, 46, 14), (52, 13, 57, 14)], 6, 1, "grass"),

    # -- the hills behind and beside everything. The west side is Route 205's mountain carrying on: its top
    #    is plan 4 at the seam, and the knoll with the turbine rises inland of that, never on the edge itself.
    ([(0, 0, 64, 3)], 8, 0, "mix"),
    ([(0, 3, 32, 6), (37, 3, 64, 6), (6, 6, 18, 7), (20, 6, 29, 7)], 7, 0, "mix"),
    ([(2, 6, 28, 8)], 6, 0, "mix"),
    ([(6, 7, 28, 8)], 4, 1, "grass"),
    ([(0, 0, 4, 46), (4, 12, 5, 18), (4, 33, 5, 37)], 4, 0, "mix"),
    ([(1, 9, 4, 19), (1, 7, 4, 9), (2, 19, 4, 21)], 6, 0, "mix"),
    ([(0, 28, 4, 37), (2, 25, 4, 28)], 5, 0, "mix"),
    ([(0, 42, 5, 46)], 3, 0, "mix"),
    ([(60, 0, 64, 28), (58, 0, 60, 6)], 7, 0, "mix"),
    ([(61, 28, 64, 42), (60, 34, 61, 38)], 4, 0, "mix"),
    ([(58, 42, 64, 55)], 3, 0, "mix"),
    ([(39, 0, 60, 8), (37, 5, 39, 9)], 6, 0, "grass"),                          # the station's plateau
    ([(58, 3, 64, 10), (56, 4, 58, 8)], 7, 0, "mix"),
    ([(30, 7, 32, 16), (37, 7, 39, 13)], 5, 0, "mix"),                          # cheeks of the upper gully
    # A mound in the meadow and a rocky spur south of the pool. Without them the way in and the way along
    # the pool are both dead straight for thirty steps, which the structure gate rightly refuses.
    ([(8, 51, 12, 57), (7, 54, 8, 56), (12, 54, 13, 56)], 1, 0, "mix"),
    ([(24, 16, 28, 20), (29, 19, 30, 21), (25, 20, 27, 21)], 5, 0, "mix"),  # (29, 18) stays open: the footbridge's south row lands there,
    ([(24, 38, 30, 41), (30, 39, 31, 40)], 1, 0, "mix"),       # and one on the north bank
    # Scallops along the long cliffs, at varied depth, so no terrace reads as a box. High lobes swing out
    # over the ground below and notches bite back in; the route, the steps and the scripted lanes stay clear.
    ([(12, 34, 16, 36), (20, 35, 23, 36), (6, 32, 8, 34)], 2, 1, "grass"),
    ([(16, 33, 19, 34), (29, 33, 31, 34)], 0, 1, "grass"),
    ([(16, 21, 19, 22), (7, 21, 9, 22), (24, 21, 28, 22)], 4, 1, "grass"),
    ([(42, 26, 46, 28), (52, 27, 54, 28), (38, 23, 40, 25)], 4, 1, "grass"),
    ([(48, 25, 50, 26), (57, 25, 59, 26)], 2, 1, "grass"),
    ([(40, 35, 44, 37), (58, 35, 61, 37), (44, 27, 47, 28)], 2, 1, "grass"),
    ([(38, 40, 40, 42), (56, 39, 59, 41)], 1, 1, "grass"),
    ([(10, 6, 14, 7), (20, 5, 25, 7), (40, 6, 44, 7)], 7, 0, "mix"),
    ([(4, 21, 6, 25), (4, 37, 7, 40), (2, 44, 6, 46)], 4, 0, "mix"),
    ([(14, 58, 20, 60), (34, 58, 40, 60), (4, 59, 9, 61)], 2, 0, "mix"),
    ([(60, 29, 61, 33), (58, 38, 61, 42)], 4, 0, "mix"),
    ([(30, 13, 32, 16), (37, 13, 38, 17)], 5, 0, "mix"),
    # Uneven lobes on the knolls, and rock outcrops in the south bank so it isn't a hedge.
    ([(7, 55, 8, 57), (12, 52, 13, 54), (23, 40, 24, 41), (30, 38, 31, 39)], 1, 0, "mix"),
    ([(0, 60, 2, 64), (2, 60, 4, 64)], 4, 0, "mix"),
    ([(0, 56, 2, 60)], 3, 0, "mix"),          # Route 205's mountain, closing the southwest
    ([(18, 60, 24, 63), (44, 60, 50, 63), (30, 61, 35, 64)], 5, 0, "mix"),
    ([(20, 61, 22, 63), (46, 61, 48, 63)], 6, 0, "mix"),
]

# Water, cut last so shores can bite into the banks. One system: the upper stream falls into the gully, the
# pool drains east into the same gully, and the gully joins the river that came in from Route 205 and leaves
# through the cascades. Rectangle lists by plan height.
WATERS = [
    # The upper river comes round a bend and narrows as it goes north; the skirt in build_outside carries
    # the same bend on past the map. The plunge pool at its foot is wider than the gully below it.
    ([(34, 0, 37, 2), (33, 2, 37, 4), (32, 4, 37, 7)], UPPER),
    ([(32, 7, 37, 23), (31, 8, 32, 11), (37, 8, 38, 12), (33, 23, 38, 36), (32, 36, 37, 42), (31, 28, 33, 31)], RIVER),
    ([(10, 11, 24, 16), (9, 12, 25, 15), (15, 10, 20, 11), (12, 16, 21, 17), (14, 17, 19, 20), (24, 12, 32, 14)], POOL),
    ([(0, 46, 40, 50), (23, 42, 40, 46), (16, 44, 18, 46), (16, 50, 24, 58), (31, 47, 58, 58),
      (24, 57, 58, 59), (16, 58, 30, 59), (12, 45, 16, 46)], RIVER),
    ([(55, 53, 58, 59), (58, 54, 60, 55)], LOWER),
    # It bends south round the bluff and leaves through the gap Route 206 has for it, z 56..59.
    ([(58, 55, 61, 60), (61, 56, 64, 60)], LOWEST),
]
# Islands and shore lobes the broad water would otherwise have taken.
ISLANDS = [
    # Row spans, so the islands come out oval with a blunt nose and a trailing tail rather than slabs.
    ([(19, 42, 22, 43), (18, 43, 23, 44), (17, 44, 23, 46), (18, 46, 23, 47), (19, 47, 22, 48), (20, 48, 22, 49)], 0, 0, "grass"),
    ([(50, 49, 53, 50), (49, 50, 54, 51), (48, 51, 54, 53), (47, 53, 53, 55), (48, 55, 53, 57), (49, 57, 52, 58)], 0, 0, "grass"),
    ([(43, 47, 50, 48), (4, 49, 12, 50), (26, 57, 30, 58), (31, 53, 32, 56), (14, 51, 17, 53),
      (14, 55, 17, 57), (23, 51, 24, 53)], 0, 1, "grass"),
    ([(54, 48, 64, 53), (58, 53, 64, 55), (52, 49, 54, 52)], 3, 0, "mix"),       # bluffs past the last walkable ground
    ([(54, 59, 58, 62)], 2, 0, "mix"),
]

# Flights of steps cut into the ground. The arch's two slopes aren't here: they're a deck over the river.
# The grand steps grow one tile east of plan's rectangle, so the flight centres on the door at x 49.5.
STEPS = [(r[0], r[1], 52 if kind == "grand steps" else r[2], r[3], axis, a, b)
         for r, axis, a, b, kind in plan.SLOPES if kind != "arch"]
ARCH = [(r, a, b) for r, axis, a, b, kind in plan.SLOPES if kind == "arch"]
# Plan gives whole rows for the ledges, but only a worn chute through each cliff should be jumpable.
# The chutes sit sideways from each other, so the trail bends on the shelf between them.
HOPS = [((49, 36, 53, 37), 2, 1), ((45, 40, 49, 41), 1, 0)]

# The trail is one winding path, not a pile of rectangles: centrelines in plan tiles, and every tile
# within a little over a tile of a line wears the pale ground. The mesh then rounds its corners and lets
# grass creep over both edges, so the path keeps an even width through every curve. The story's scripted
# lanes are in here on purpose -- x 48 from the door down the grand steps, z 17-18 along the apron.
TRAIL_LINES = [
    [(0, 54.5), (5, 54.5), (7, 52), (9.5, 50.3), (13, 50.5), (15, 52), (16.5, 54)],          # in from Route 205
    [(24, 54), (27.5, 53.5), (27.5, 50)],                                                    # the islet
    [(27, 52), (31.5, 52)],                                                                  # and its east branch
    [(27.5, 41.5), (23, 41.3), (21.5, 39), (23, 36.8), (27.5, 36.5)],                        # north bank
    [(27.5, 32.5), (22, 31.5), (17, 29.5), (13, 27.5), (10.5, 24)],                          # turbine terrace
    [(27.5, 31), (29.5, 27.5), (30.5, 25.5)],                                                # spur to the honey tree
    [(10.5, 19), (13, 20.4), (20, 20.4), (28, 20.4), (28.5, 17.5), (30, 17.5)],              # round the pool
    [(38, 17.5), (44, 17.5), (48.5, 16.5), (49.5, 13)],                                      # apron to the grand steps
    [(44, 18), (47, 21), (52, 23), (55.5, 25)],                                               # east, past the drifloon
    [(49.5, 12.5), (49.5, 8.3)],                                                             # the forecourt
    [(55.5, 28.5), (52, 31), (50.5, 35), (50.5, 37.5), (47, 39.5), (47, 41.5), (44, 44), (41, 46)],                   # home down the east side
]


def trail_tiles():
    out = set()
    for line in TRAIL_LINES:
        for (ax, az), (bx, bz) in zip(line, line[1:]):
            n = max(2, int(math.hypot(bx - ax, bz - az) * 4))
            for i in range(n + 1):
                cx, cz = ax + (bx - ax) * i / n, az + (bz - az) * i / n
                for x in range(int(cx - 2), int(cx + 3)):
                    for z in range(int(cz - 2), int(cz + 3)):
                        if 0 <= x < W and 0 <= z < H and math.hypot(x + .5 - cx, z + .5 - cz) <= 1.18:
                            out.add((x, z))
    return out


# Encounter grass, in scalloped patches off the trail: (row, first x, last x)
GRASS_ROWS = [      # rounded patches, widest in the middle
    (50, 12, 13), (51, 11, 14), (52, 13, 14), (55, 6, 7), (56, 5, 8), (57, 6, 8),
    (24, 20, 21), (25, 19, 23), (26, 20, 23), (27, 21, 22),
    (28, 7, 8), (29, 6, 9), (30, 7, 8), (30, 15, 15), (31, 14, 16), (32, 14, 15),
    (29, 46, 47), (30, 45, 48), (31, 46, 47), (33, 53, 55), (34, 52, 56), (35, 53, 55),
]


def south_slope_at(x, d):
    """A point on the south bank's slope, d tiles south of its foot: (x, drawn y, z)."""
    foot = 58.3 + .45 * math.sin(x * .33) + .2 * math.sin(x * .9)
    crest = 2.7 + .55 * math.sin(x * .21 + 1) + .25 * math.sin(x * .57)
    taper = min(1.0, max(0.0, (x - 3) / 6)) * (1 - .45 * max(0.0, min(1.0, (x - 56) / 6)))
    prof = [(0, -.45), (1.2, .15), (3, .95), (5.5, 1.8), (8.5, 2.45), (11.5, 2.75), (15, 3.2), (19, 6.5), (22, 9.0)]
    y = prof[-1][1]
    for (a, b), (c, e) in zip(prof, prof[1:]):
        if a <= d <= c:
            t = (d - a) / (c - a)
            y = b + (e - b) * t * t * (3 - 2 * t)
    return (x, Y(-.45 + (y * crest / 2.75 + .45) * taper) if d > 0 else Y(-.45), foot + d)


def hill_height(x, z, peaks, base, levels):
    """Broad overlapping hills cut into uneven terraces: (centre x, z, top, radius x, z) each.

    The levels aren't evenly spaced and the peaks don't line up, so the contours read as a few big
    hills with bays between them instead of bands running across the map."""
    raw = base
    for cx, cz, top, rx, rz in peaks:
        d = math.hypot((x + .5 - cx) / rx, (z + .5 - cz) / rz)
        if d < 1:
            raw = max(raw, base + (top - base) * (1 - d * d) ** .65)
    return max([n for n in levels if n <= raw + .15] or [levels[0]])


NORTH_PEAKS = [(8, -9, 10, 13, 10), (23, -12, 9, 11, 9), (48, -10, 10, 14, 10), (62, -7, 8.5, 9, 8),
               (6, 3, 7, 8, 6), (18, 0, 6.5, 7, 5), (29, 3, 7, 6, 5), (40, -1, 7, 7, 6), (57, 2, 7.5, 7, 6)]


def north_height(x, z):
    """The hills behind the station, in the map and in the skirt past it, from the one set of peaks."""
    h = hill_height(x, z, NORTH_PEAKS, 5, [5, 6, 7, 8.5, 10])
    if x == 0:
        return 4.0                      # Route 205's cliff top
    if x == 1:
        return min(h, 5.5)
    if x == 62:
        return min(h, 2.0)              # and the east bluff still breaks down to Route 206
    if x == 63:
        return -1.0
    return h


# What the neighbours actually have at the joins, read off their models in plan heights. Route 205's
# purple cliff tops out at 4 all along the north, steps down to 1 at the river, and climbs back to 4
# behind the meadow. Route 206's brown plateau is at -1, which is why our east side has to fall a long
# way: the old edge stood seven tiles above the ground it met, and no colour could hide that.
WEST_EDGE = [4] * 32 + [4, 3] + [2] * 7 + [1] * 5 + [0] * 10 + [1, 2, 3] + [4] * 5
EAST_EDGE = [-1] * 55 + [-2] + [0] * 4 + [-2, -1, 0, 1]      # river rows keep their water; banks either side


class Land:
    ramp_turf = staticmethod(lambda x: "grass")
    W, H, WATER, GRASSY = W, H, WATER, GRASSY
    SEA, RIVER = Y(LOWEST), Y(RIVER)
    SQUARE = [plan.STATION] + [r for r, *_ in HOPS]   # the station and the ledges keep straight edges

    @staticmethod
    def beach_height(z):
        return Y(RIVER)

    def __init__(self, solids=()):
        self.h = [[(BASE,) * 4 for _ in range(W)] for _ in range(H)]
        self.surf = [["grass"] * W for _ in range(H)]
        self.walk = [[False] * W for _ in range(H)]
        self.kind = [["flat"] * W for _ in range(H)]
        for rects, h, walk, surf in LAND:
            for r in rects:
                for x, z in tiles(*r):
                    self.h[z][x], self.surf[z][x], self.walk[z][x] = (Y(h),) * 4, surf, bool(walk)
        for x, z in tiles(41, 8, 58, 13):            # the forecourt is paved, wall to wall
            if self.surf[z][x] == "grass":
                self.surf[z][x] = "cobble"
        for x0, z0, x1, z1, axis, a, b in STEPS:
            for x, z in tiles(x0, z0, x1, z1):
                n, i = z1 - z0, z - z0
                p, q = Y(a + (b - a) * i / n), Y(a + (b - a) * (i + 1) / n)
                self.h[z][x] = (p, p, q, q)
                self.surf[z][x], self.walk[z][x], self.kind[z][x] = "step", True, "step"
        for (x0, z0, x1, z1), upper, lower in HOPS:
            for x, z in tiles(x0, z0, x1, z1):
                self.h[z][x] = (Y(upper), Y(upper), Y(lower), Y(lower))
                self.surf[z][x], self.walk[z][x], self.kind[z][x] = "grass", False, "hop"
        for rects, h in WATERS:
            for r in rects:
                for x, z in tiles(*r):
                    if self.kind[z][x] == "flat":
                        self.h[z][x], self.surf[z][x], self.walk[z][x] = (Y(h),) * 4, "river", False
        for rects, h, walk, surf in ISLANDS:
            for r in rects:
                for x, z in tiles(*r):
                    if self.kind[z][x] == "flat":
                        self.h[z][x], self.surf[z][x], self.walk[z][x] = (Y(h),) * 4, surf, bool(walk)

        self._backdrops()
        # Decks stand over the ground, so they get their own heights. A tile keeps the water (or land) under
        # it as well, and the collision plates carry both.
        self.deck = {}
        for name, (r, h) in plan.DECKS.items():
            for x, z in tiles(*r):
                self.deck[x, z] = Y(bridge_height(x + .5) if name == "footbridge" else boardwalk_height(x + .5) if name == "boardwalk" else h)
        for (x0, z0, x1, z1), a, b in ARCH:
            for x, z in tiles(x0, z0, x1, z1):
                self.deck[x, z] = Y(a + (b - a) * (z + .5 - z0) / (z1 - z0))

        self.trail = trail_tiles()
        self.grass = {(x, z) for z, a, b in GRASS_ROWS for x in range(a, b + 1)}
        for x, z in tiles(*plan.STATION):            # solid, apart from the door tile the warp stands on
            self.walk[z][x] = False
            self.h[z][x] = (Y(6),) * 4
        self.block_rims()
        self.solid = set(solids) | self._solids()
        for x, z in self.solid:
            self.walk[z][x] = False
        seen = {t[:2] for t in self.reach(plan.MAIN_WAY[0])}   # pockets behind a cliff aren't ground people use
        for x, z in tiles(0, 0, W, H):
            if self.walk[z][x] and (x, z) not in seen:
                self.walk[z][x] = False
        self.grass = {t for t in self.grass if self.walk[t[1]][t[0]] and t not in self.trail}
        self.trail = {t for t in self.trail if (self.walk[t[1]][t[0]] and self.kind[t[1]][t[0]] == "flat") or self.kind[t[1]][t[0]] == "hop"}


    def _backdrops(self):
        """The land nobody walks on, reshaped so each edge belongs to the map beyond it.

        Nothing here may touch a walkable tile, a flight, a hop or water. That guard is the whole
        safety of the pass, because the story's collision has to come out exactly as it went in."""
        def put(x, z, h, surf="mix"):
            if 0 <= x < W and 0 <= z < H and not self.walk[z][x] and self.kind[z][x] == "flat" \
                    and self.surf[z][x] not in WATER:
                self.h[z][x], self.surf[z][x] = (Y(h),) * 4, surf

        # North: three big hills and the bays between them, west of the station and round its east side.
        # The station's own plateau keeps its height, so the building doesn't end up in a pit.
        for x, z in tiles(0, 0, W, 8):
            if not (38 <= x <= 57 and z >= 0):
                put(x, z, north_height(x, z))
        for x, z in ((39, 8), (39, 12), (58, 12), (59, 12), (28, 7), (29, 7)):
            put(x, z, 6 if x > 30 else 5)           # pockets the rectangles left at ground level

        # West foothills and the south bank: Route 205's mountain running on in uneven spurs, ten or
        # more tiles deep where the valley gives it room, with our terraces standing in front of it.
        for x, z in tiles(0, 32, 16, 47):
            put(x, z, hill_height(x, z, [(2, 36, 5, 7, 6), (7, 41, 3.5, 8, 5), (12, 39, 2, 6, 4),
                                         (5, 45, 2.5, 7, 4), (13, 44, 1.5, 5, 3)], 0, [0, 1, 2, 3, 4, 5]))
        for x, z in tiles(0, 55, 18, 64):
            put(x, z, hill_height(x, z, [(3, 63, 5.5, 8, 6), (10, 65, 5, 9, 6), (16, 61, 3.5, 6, 4)],
                                  1, [1, 2, 3, 4.5, 5.5]))
        # The knoll with the pool turbine keeps its foot, but its corners come down so it isn't a slab.
        for x, z in tiles(0, 7, 7, 28):
            if (x, z) not in {(2, 13), (2, 14), (3, 13), (3, 14)}:
                put(x, z, 4.0 if x >= 4 else hill_height(x, z, [(3, 14, 6, 4.5, 8), (2, 24, 5, 5, 5)], 4, [4, 5, 6]))
        for x, z in tiles(28, 0, 40, 8):    # cheeks the upper river can't show a sheet of water through
            if self.surf[z][x] not in WATER and any(0 <= a < W and 0 <= b < H and self.surf[b][a] in WATER
                                                    for a, b in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1))):
                put(x, z, max(7.0, self.level(x, z) - BASE))
        for z in range(H):                  # the seam itself, at the neighbour's own height for that row
            put(0, z, WEST_EDGE[z])

        # East: a rocky bluff that breaks down in uneven steps. Spurs hold their height for a few rows
        # and bays between them give up a tile earlier, so no contour runs straight down the map.
        spur = ([1] * 6 + [0] * 5 + [1] * 4 + [0] * 6 + [1] * 7 + [0] * 4 + [1] * 5 + [0] * 6 + [1] * 6 + [0] * 6)
        for z in range(55):
            s = spur[z]
            if z < 13:
                top = {58: 7, 59: 7 if s or z < 9 else 6, 60: 7 if s or 3 <= z <= 9 else 5.5,
                       61: 5 if s else 3.5, 62: 2 if s else 1, 63: -1}
            elif z < 28:
                top = {60: 4.6 if s else 4.2, 61: 3 if s else 2.2, 62: 1 if s else .5, 63: -1}
            elif z < 42:
                top = {58: 4, 59: 4 if s else 3, 60: 2.6 if s else 2.3, 61: 1.5 if s else 1,
                       62: .5 if s else 0, 63: -1}
            else:
                # One grassy top over the stream, then plain rock falling in two broad steps.
                top = {54: 3, 55: 3, 56: 3, 57: 3, 58: 1.2 if s else 1.0, 59: .2, 60: 0, 61: 0,
                       62: 0, 63: -1}
            for x, h in top.items():
                put(x, z, h)
        # Banks round the southeast gap, low enough that the river plainly bends through it.
        for x, z in tiles(58, 52, 64, 56):
            put(x, z, 1.5 - (x - 58) * .4 - (z - 52) * .3)
        for x, z in tiles(54, 59, 64, 64):
            put(x, z, hill_height(x, z, [(56, 65, 4.5, 8, 6), (63, 67, 2.5, 7, 6)], 0, [0, 1, 2, 3, 4.5]))
        for z in range(H):
            put(63, z, EAST_EDGE[z])

        # The small mounds flatten into the ground here, because build_outside draws one smooth hump
        # over each and tile steps would only show through it. They stay blocked either way.
        for cx, cz, rx, rz, base, top in ((9.5, 54.5, 3.2, 3.0, 0, 1.15), (26.5, 18, 3, 2.4, 4, 5.2),
                                          (27, 39.5, 3.6, 2, 0, 1.15), (21, 62, 4, 2.5, 3, 5.5),
                                          (47, 62, 4, 2.5, 3, 5.5), (32.5, 62, 3.5, 2.5, 3, 5)):
            for x in range(int(cx - rx - 1), int(cx + rx + 2)):
                for z in range(int(cz - rz - 1), int(cz + rz + 2)):
                    if 0 <= x < W and 0 <= z < H and not self.walk[z][x] and self.surf[z][x] == "mix":
                        d = math.hypot((x + .5 - cx) / rx, (z + .5 - cz) / rz)
                        if d < 1.25:
                            put(x, z, base + .05 if top - base < 2 else base + (top - base) * max(0.0, 1 - d * d) ** .7 + .18)
        # The southeast cliffs run unbroken from the river to the grass before the bluff, wandering
        # a tile in and out as the row alternates between the upper and lower terrace. Only the
        # chutes in HOPS interrupt them.
        for z, upper, lower, lobes in ((36, 2, 1, ((40, 43), (45, 49), (54, 57))),
                                       (40, 1, 0, ((40, 43), (49, 50), (52, 55), (56, 58)))):
            for x in range(37, 58):
                put(x, z, upper if any(a <= x < b for a, b in lobes) else lower, "grass")
        # Ochre never butts against the neighbours' rock. The mesas beside the paths come down to a
        # grassy shoulder first; build_outside draws the buffer faces as grass, and the red-brown
        # rock rises out of that.
        for x, z in tiles(1, 7, 7, 47):
            if (x, z) not in {(2, 13), (2, 14), (3, 13), (3, 14)}:
                put(x, z, min(self.level(x, z) - BASE, 5.0 if z < 20 else 3.2 if z < 33 else 3.5))
        for z in range(13, 55):
            base = 4 if z < 28 else 2 if z < 37 else 1 if z < 42 else 0
            put(58, z, base + .45)
            put(59, z, base + .9)
        for x, z in tiles(5, 56, 16, 59):
            put(x, z, min(self.level(x, z) - BASE, .6))
        # The south bank flattens here too: build_outside draws it as one broad slope, because tile
        # cliffs on a bank the camera looks along turn into a comb of narrow slabs.
        for x, z in tiles(5, 59, 59, 64):
            put(x, z, .1)
        # The sign stands on the meadow, not on the mound: exactly ground level under it and all round,
        # or the engine won't let anybody a tile below read it.
        sx, sz = plan.OUT["sign"]
        for x, z in tiles(sx - 1, sz - 1, sx + 2, sz + 2):
            if self.surf[z][x] not in WATER:
                self.h[z][x] = (Y(0),) * 4

    @staticmethod
    def _solids():
        """Turbine feet and the honey tree. A mast on a tile corner takes the tiles round it, which keeps
        people from walking through the base without closing the north shore of the pool."""
        out = {plan.OUT["honey_tree"]}
        # The forecourt's furniture (station.forecourt, origin 49.5, 8): south and return walls, planters
        # against the wings and the path, the transformer pad, the flagpole and the sign. The door, the
        # story places and x 48 stay clear, which verify() checks.
        for r in ((41, 12, 47, 13), (52, 12, 58, 13), (40, 10, 41, 13), (58, 10, 59, 13), (44, 8, 47, 9),
                  (52, 8, 56, 9), (45, 10, 47, 12), (52, 10, 54, 12), (56, 7, 59, 10), (42, 10, 43, 11), (52, 12, 54, 13)):
            out |= set(tiles(*r))
        for x, z, h, s in plan.TURBINES:
            for a in (math.floor(x - .4), math.floor(x + .4)):
                for b in (math.floor(z - .4), math.floor(z + .4)):
                    if 0 <= a < W and 0 <= b < H:
                        out.add((a, b))
        return out

    def raw_edge(self, x, z, d):
        nw, ne, sw, se = self.h[z][x]
        return {"n": (nw, ne), "s": (sw, se), "w": (nw, sw), "e": (ne, se)}[d]

    def level(self, x, z):
        return sum(self.h[z][x]) / 4

    def fits(self, a, b):
        (ax, az), (bx, bz) = a, b
        d, e = {(1, 0): "ew", (-1, 0): "we", (0, 1): "sn", (0, -1): "ns"}[bx - ax, bz - az]
        return all(abs(p - q) < 1e-6 for p, q in zip(self.raw_edge(ax, az, d), self.raw_edge(bx, bz, e)))

    def block_rims(self):
        """Nobody climbs a one-tile cliff or steps sideways into a flight of steps.

        A break of two tiles needs no help: the engine already refuses it, and leaving those edges open is
        what lets people stand at the top of the pool terrace and look down the valley."""
        rim = set()
        for x, z in tiles(0, 0, W, H):
            for n in ((x + 1, z), (x, z + 1)):
                if n[0] >= W or n[1] >= H or not (self.walk[z][x] and self.walk[n[1]][n[0]]) or self.fits((x, z), n):
                    continue
                a, b = (x, z), n
                ka, kb = self.kind[z][x], self.kind[n[1]][n[0]]
                if "step" in (ka, kb):
                    rim.add(b if ka == "step" else a)
                elif abs(self.level(*a) - self.level(*b)) < CLIMB:
                    rim.add(max(a, b, key=lambda t: self.level(*t)))
        for x, z in rim:
            self.walk[z][x] = False

    def floors(self, x, z):
        if self.walk[z][x]:
            yield self.level(x, z)
        if (x, z) in self.deck:
            yield self.deck[x, z]

    def neighbours(self, t):
        x, z, h = t
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a, b = x + dx, z + dz
            if not (0 <= a < W and 0 <= b < H):
                continue
            if self.kind[b][a] == "hop":
                if dz == 1 and b + 1 < H and self.walk[b + 1][a]:
                    yield a, b + 1, self.level(a, b + 1)
                continue
            near = [f for f in self.floors(a, b) if abs(f - h) < CLIMB]
            if near:
                yield a, b, min(near, key=lambda f: abs(f - h))

    def reach(self, start, solid=()):
        s = (*start, self.deck.get(start, self.level(*start)) if not self.walk[start[1]][start[0]] else self.level(*start))
        prev, q = {s: None}, deque([s])
        while q:
            t = q.popleft()
            for n in self.neighbours(t):
                if n not in prev and n[:2] not in solid:
                    prev[n] = t
                    q.append(n)
        return prev

    def way(self, start, goal, solid=()):
        """The way people take: they keep to the trail and the decks where there is one."""
        import heapq
        s = (*start, self.level(*start))
        cost, prev, q = {s: 0.0}, {s: None}, [(0.0, s)]
        while q:
            c, t = heapq.heappop(q)
            if c > cost[t]:
                continue
            if t[:2] == goal:
                out = []
                while t:
                    out.append(t)
                    t = prev[t]
                return out[::-1]
            for n in self.neighbours(t):
                if n[:2] in solid:
                    continue
                e = c + 1 + (0 if n[:2] in self.trail or n[:2] in self.deck or self.kind[n[1]][n[0]] == "step" else 3)
                if e < cost.get(n, 1e9):
                    cost[n], prev[n] = e, t
                    heapq.heappush(q, (e, n))
        return []

    def show(self, marks=()):
        mark = dict(marks)
        print("    " + "".join(str(x // 10) for x in range(W)) + "\n    " + "".join(str(x % 10) for x in range(W)))
        for z in range(H):
            row = ""
            for x in range(W):
                k, s = self.kind[z][x], self.surf[z][x]
                row += (mark.get((x, z)) or ("H" if (x, z) in self.deck else "=" if k == "step" else "v" if k == "hop" else
                        "~" if s in WATER else "#" if (x, z) in self.solid else " " if not self.walk[z][x] else
                        '"' if (x, z) in self.grass else ":" if (x, z) in self.trail else "."))
            print(f"{z:3d} {row}")
        print()
        for z in range(H):
            print(f"{z:3d} " + "".join("0123456789abcdef"[max(0, min(15, int(self.level(x, z))))] for x in range(W)))


def verify(L):
    """The promises the valley makes. Returns the main way and the way back down the east side."""
    people = {plan.OUT[n] for n in ("alice", "cyrus", "looker", "drifloon", "sign")}
    start, door = plan.MAIN_WAY
    way = L.way(start, door, people)
    assert way, "no way from Route 205 to the door"
    assert L.way(door, start, people), "the way back is blocked"
    east = L.way(door, start, people | {(30, 17), (30, 18), (26, 45), (27, 45), (28, 45)})
    assert east, "no way home down the east side and over the boardwalks"
    assert len(east) > len(way) - 40, "the hops shouldn't become the way up"
    # Nobody can climb the east side: with the footbridge shut, the door is out of reach from the meadow.
    assert not L.way(start, door, people | {(33, 17), (33, 18)}), "the hops or the gully banks can be climbed"
    ground = {t[:2] for t in L.reach(start, people)}
    for name, (x, z) in plan.OUT.items():
        near = [(x + a, z + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        if name == "door":
            assert (x, z + 1) in ground, "the door can't be faced"
        elif name in ("honey_tree", "sign"):
            assert any(q in ground for q in near), (name, "can't be faced")
        else:
            assert L.walk[z][x] and ((x, z) in ground or any(q in ground for q in near)), (name, "out of reach", x, z)
    for x in (48,):                                  # the morning scene's lane, and its run along the apron
        for z in range(8, 17):
            assert L.walk[z][x] or L.kind[z][x] == "step", ("scripted lane shut", x, z)
    for z in (17, 18):
        for x in range(30, 49):
            assert L.walk[z][x] or (x, z) in L.deck, ("scripted apron lane shut", x, z)
    bent = {t for r in ((7, 51, 13, 57), (24, 16, 30, 20), (23, 38, 31, 41), (0, 56, 2, 58)) for t in tiles(*r)}   # the mound and spur above
    for (x0, z0, x1, z1), h in [(plan.GROUND[n][0], plan.GROUND[n][1]) for n in plan.GROUND]:
        for x, z in tiles(x0, z0, x1, z1):
            if L.surf[z][x] not in WATER and L.kind[z][x] == "flat" and (x, z) not in L.deck and (x, z) not in bent:
                assert abs(L.level(x, z) - Y(h)) < .01, ("plan height moved", x, z, L.level(x, z), Y(h))
    for x, z, h, s in plan.TURBINES:
        assert abs(L.level(min(63, int(x)), min(63, int(z))) - Y(h)) < .01, ("turbine foot", x, z)
    # One water system, and a surfer can't climb out of it anywhere but a low bank.
    wet = {t for t in tiles(0, 0, W, H) if L.surf[t[1]][t[0]] in WATER}
    seen, q = {(0, 47)}, deque([(0, 47)])
    while q:
        x, z = q.popleft()
        for n in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
            if n in wet and n not in seen:
                seen.add(n)
                q.append(n)
    assert seen == wet, ("water cut off from the river", len(wet - seen), sorted(wet - seen)[:8])
    for x, z in wet:
        for a, b in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
            if 0 <= a < W and 0 <= b < H and L.walk[b][a] and L.kind[b][a] == "flat":
                d = L.level(a, b) - L.level(x, z)
                assert d <= .6 or d >= CLIMB, ("a surfer could climb this bank", a, b, d)
    assert all(L.surf[z][0] in WATER and L.level(0, z) == Y(RIVER) for z in range(46, 50)), "the river doesn't meet Route 205"
    assert all(L.surf[z][63] in WATER and L.level(63, z) == Y(LOWEST) for z in range(56, 60)), "the river doesn't meet Route 206"
    lost = [t for t in tiles(0, 0, W, H) if L.walk[t[1]][t[0]] and t not in ground and t not in people]
    return way, east, lost


if __name__ == "__main__":
    land = Land()
    land.show({v: k[0].upper() for k, v in plan.OUT.items()})
    w, e, lost = verify(land)
    print(len(w) - 1, "steps in,", len(e) - 1, "home down the east side,", len(lost), "walkable but unreachable", lost[:12])
