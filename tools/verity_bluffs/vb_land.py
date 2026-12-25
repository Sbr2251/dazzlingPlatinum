"""Verity Bluffs: the shape of the land. One sea cliff that climbs to the falls, dips to a sheltered cove and climbs to the mill.

    Overlook 5 -> shelf 6 -> brow 7 -> crest 9 -> high bridge 8 -> cove 2 -> Windmill Hill 12 -> gate 5

Everything is in route-local tiles: x 0..127 (world = +32), z 0..31 (world = +640), heights in tiles. This file is the single
source for heights, what can be walked on, the trail and where people stand; vb_mesh.py draws it and build_route.py ships it.
"""
from __future__ import annotations

from collections import deque

W, H = 128, 32
OX, OZ = 32, 640
SEA, RIVER, POOL = 0.5, 2.6, 7.6
WATER = {"sea", "river"}
GRASSY = {"grass", "mix", "aut"}

# (x0, z0, x1, z1) with x1 / z1 exclusive, height, surface, walkable. Later entries win.
LAND = [
    # -- the bluff behind the overlook steps up in uneven tiers
    ((4, 0, 96, 2), 11.6, "grass", 0), ((4, 2, 13, 5), 9.6, "grass", 0), ((13, 2, 23, 4), 10.2, "grass", 0),
    ((4, 5, 10, 8), 7.6, "grass", 0), ((10, 5, 18, 7), 8.6, "grass", 0), ((13, 4, 24, 6), 8.6, "grass", 0),
    ((18, 6, 24, 8), 7.6, "grass", 0), ((10, 7, 14, 9), 6.8, "grass", 0), ((23, 2, 41, 4), 10.6, "grass", 0),
    ((28, 1, 34, 3), 11.6, "grass", 0),
    # the wall behind the brow and the crest breaks into bays and shelves
    ((24, 3, 28, 4), 9.2, "grass", 0), ((25, 2, 27, 3), 10.0, "grass", 0), ((33, 3, 37, 4), 9.7, "grass", 0),
    ((34, 1, 37, 2), 12.2, "grass", 0),
    # -- 1. sea overlook (5): where the tower stair comes up
    ((4, 8, 10, 15), 5.0, "grass", 1), ((10, 9, 18, 16), 5.0, "grass", 1), ((14, 7, 18, 9), 6.0, "grass", 0),
    ((18, 8, 24, 21), 5.0, "grass", 1), ((5, 15, 18, 18), 5.0, "grass", 1), ((6, 18, 18, 20), 5.0, "grass", 1),
    ((7, 20, 18, 21), 5.0, "grass", 1), ((22, 20, 24, 21), 3.6, "grass", 0),
    ((3, 14, 5, 18), 2.6, "grass", 0), ((4, 18, 6, 21), 2.6, "grass", 0), ((2, 16, 3, 19), 1.4, "grass", 0),
    # -- 2. shelf (6) and brow (7): the climb bends north and doubles back
    ((24, 9, 32, 19), 6.0, "grass", 1), ((22, 18, 24, 20), 5.0, "grass", 1),
    ((24, 19, 27, 21), 3.8, "grass", 0), ((27, 19, 29, 20), 2.4, "grass", 0), ((31, 19, 32, 22), 3.0, "grass", 0),
    ((24, 4, 32, 9), 7.0, "grass", 1),
    # -- 3. crest (9) over the falls, then the high bluff (8), west of the gorge
    ((32, 7, 41, 22), 8.0, "grass", 1), ((36, 4, 41, 8), 9.0, "grass", 1), ((36, 8, 41, 10), 9.0, "grass", 0),
    ((32, 4, 36, 7), 8.0, "grass", 0), ((32, 7, 33, 8), 7.0, "grass", 0), ((33, 7, 36, 8), 7.0, "grass", 0),
    ((32, 22, 37, 24), 5.4, "grass", 0), ((37, 22, 41, 23), 4.4, "grass", 0), ((33, 24, 36, 26), 3.0, "grass", 0), ((36, 23, 39, 25), 2.2, "grass", 0),
    # -- 4. the gorge: the river drops from the top of the bluff, runs under the bridge and falls into the sea
    ((41, 2, 55, 4), 10.8, "grass", 0), ((41, 4, 55, 9), 8.6, "grass", 0),
    ((44, 0, 49, 5), 10.4, "river", 0), ((43, 5, 49, 8), POOL, "river", 0), ((49, 6, 54, 8), POOL, "river", 0),
    ((43, 8, 49, 9), POOL, "river", 0), ((51, 8, 53, 9), POOL, "river", 0),
    ((42, 9, 55, 13), RIVER, "river", 0), ((41, 13, 55, 24), RIVER, "river", 0), ((54, 9, 55, 11), 4.2, "grass", 0),
    ((41, 9, 42, 13), 5.4, "grass", 0),
    # -- 5. east bank (8), then down past a look back at the bridge (4)
    ((55, 2, 64, 5), 10.6, "grass", 0), ((55, 5, 62, 9), 9.0, "grass", 0), ((62, 4, 72, 9), 8.2, "grass", 0),
    ((64, 2, 72, 4), 9.6, "grass", 0),
    ((55, 9, 60, 21), 8.0, "grass", 1), ((55, 24, 57, 25), 1.6, "grass", 0), ((58, 23, 60, 24), 1.5, "grass", 0),
    ((60, 9, 64, 11), 8.0, "grass", 0), ((64, 9, 72, 11), 7.2, "grass", 0), ((64, 11, 69, 14), 6.0, "grass", 1),
    ((60, 14, 65, 17), 6.0, "grass", 0), ((60, 16, 62, 17), 5.2, "grass", 0), ((62, 15, 64, 17), 5.0, "grass", 0), ((60, 17, 64, 22), 4.0, "grass", 1), ((64, 17, 65, 18), 4.0, "grass", 1),
    ((64, 18, 68, 22), 4.0, "grass", 1), ((68, 11, 72, 19), 5.4, "grass", 0),
    ((60, 23, 62, 24), 2.4, "grass", 0), ((60, 22, 63, 23), 4.0, "grass", 1), ((55, 21, 58, 24), 3.0, "grass", 1), ((66, 22, 68, 23), 1.9, "grass", 0), ((70, 22, 72, 23), 1.2, "grass", 0),
    # -- 6. the cove (2): sheltered on three sides, with a beach and the healer's cottage
    ((72, 2, 84, 5), 9.4, "grass", 0), ((84, 0, 97, 5), 10.4, "grass", 0), ((70, 5, 80, 8), 7.8, "mix", 0),
    ((80, 5, 92, 8), 7.0, "mix", 0), ((72, 8, 84, 11), 5.0, "mix", 0), ((84, 8, 92, 11), 4.4, "mix", 0),
    ((72, 11, 88, 21), 2.0, "aut", 1), ((83, 10, 87, 11), 2.0, "aut", 1), ((72, 11, 74, 14), 3.4, "mix", 0),
    ((88, 11, 92, 23), 4.0, "mix", 0), ((87, 11, 88, 13), 3.4, "mix", 0),
    ((76, 21, 79, 23), 2.0, "aut", 0), ((72, 21, 76, 22), 2.0, "aut", 1), ((83, 21, 88, 23), 2.0, "aut", 1), ((80, 19, 82, 20), 2.0, "sand", 1),
    ((85, 23, 90, 24), 1.2, "aut", 0),
    # -- 7. Windmill Hill, one hill climbed by a path that doubles back three times in view of the mill
    ((92, 16, 97, 23), 4.0, "mix", 1), ((93, 23, 96, 25), 2.2, "mix", 0),
    ((96, 15, 108, 20), 6.0, "grass", 1), ((100, 19, 107, 23), 6.0, "grass", 1),
    ((98, 23, 102, 24), 3.4, "grass", 0), ((102, 23, 111, 25), 3.2, "grass", 0), ((104, 25, 108, 26), 1.4, "grass", 0), ((105, 23, 107, 24), 4.7, "grass", 0), ((109, 24, 111, 25), 2.2, "grass", 0), ((101, 23, 104, 24), 6.0, "grass", 0),
    ((100, 11, 107, 15), 8.0, "grass", 1), ((96, 14, 100, 15), 7.4, "grass", 0),
    ((91, 7, 96, 16), 10.0, "grass", 1), ((91, 5, 96, 7), 10.0, "grass", 0), ((92, 2, 100, 6), 10.4, "grass", 0),
    ((96, 6, 100, 7), 11.2, "grass", 0),
    ((100, 3, 116, 11), 12.0, "grass", 1), ((104, 3, 111, 7), 12.8, "grass", 0), ((97, 0, 117, 3), 9.4, "grass", 0),
    ((96, 10, 100, 11), 10.0, "grass", 0),
    ((91, 15, 93, 16), 8.4, "grass", 0), ((93, 15, 95, 16), 7.6, "grass", 0), ((95, 15, 96, 16), 6.8, "grass", 0), ((91, 16, 92, 17), 7.0, "mix", 0), ((92, 16, 94, 17), 5.8, "mix", 0), ((94, 16, 95, 17), 5.0, "mix", 0),
    # -- 8. down the shoulder of the hill to the gate (5)
    ((107, 11, 111, 16), 9.0, "grass", 0), ((107, 11, 110, 12), 12.0, "grass", 0), ((104, 11, 107, 12), 9.6, "grass", 0), ((111, 13, 116, 17), 10.0, "grass", 1), ((111, 11, 112, 13), 10.6, "grass", 0),
    ((106, 16, 111, 20), 6.0, "grass", 1), ((111, 16, 112, 20), 7.6, "grass", 0), ((107, 20, 111, 23), 6.0, "grass", 1), ((111, 20, 112, 23), 5.0, "grass", 0),
    ((106, 15, 107, 17), 7.4, "grass", 0),
    ((111, 23, 115, 26), 7.0, "grass", 1), ((111, 26, 114, 28), 4.0, "grass", 0), ((114, 26, 118, 27), 2.6, "grass", 0), ((112, 28, 114, 29), 1.8, "grass", 0),
    ((116, 2, 121, 9), 9.4, "grass", 0), ((116, 9, 121, 14), 7.4, "grass", 0), ((115, 11, 118, 14), 8.6, "grass", 0),
    ((121, 2, 128, 9), 7.4, "grass", 0), ((121, 9, 128, 14), 6.0, "grass", 0), ((116, 0, 128, 2), 8.6, "grass", 0),
    ((115, 14, 118, 23), 6.8, "grass", 0), ((118, 14, 121, 26), 5.0, "grass", 1), ((121, 14, 128, 28), 5.0, "grass", 0), ((125, 12, 128, 17), 6.8, "grass", 0), ((126, 17, 128, 32), 6.4, "grass", 0),
    ((118, 26, 128, 28), 5.0, "grass", 0), ((117, 28, 124, 30), 2.8, "grass", 0), ((124, 28, 128, 32), 5.0, "grass", 0),
]

# Flights of steps: (x0, z0, x1, z1, axis, height at the low coordinate, height at the high one). Half a tile up per tile along.
STEPS = [
    (22, 15, 24, 18, "x", 5.0, 6.0),
    (27, 7, 30, 9, "z", 7.0, 6.0),
    (32, 4, 36, 7, "x", 7.0, 9.0),
    (37, 8, 40, 10, "z", 9.0, 8.0),
    (60, 11, 64, 14, "x", 8.0, 6.0),
    (65, 14, 68, 18, "z", 6.0, 4.0),
    (58, 21, 60, 23, "x", 3.0, 4.0),                # off the trail: down to the river, under the bridge
    (68, 19, 72, 22, "x", 4.0, 2.0),
    (88, 20, 92, 23, "x", 2.0, 4.0),
    (96, 20, 100, 23, "x", 4.0, 6.0),
    (103, 15, 106, 19, "z", 8.0, 6.0),
    (96, 11, 100, 14, "x", 10.0, 8.0),
    (96, 7, 100, 10, "x", 10.0, 12.0),
    (112, 10, 115, 14, "z", 12.0, 10.0),
    (112, 17, 115, 23, "z", 10.0, 7.0),
    (115, 23, 119, 26, "x", 7.0, 5.0),
]
# Sand that slopes into the water: (x0, z0, x1, z1, height at the top, height at the water)
BEACH = [(79, 20, 83, 23, 2.0, 0.62)]
# Grassy shoulders either side of the sand: (x, z0, z1, height on the west side or None for the beach's own, same for the east)
BANKS = [(78, 20, 23, 2.0, None), (83, 20, 23, None, 2.0)]
# One-way hops south, one tile down: (x0, x1, z, upper, lower)
HOPS = [(30, 32, 8, 7.0, 6.0)]
BRIDGE = (41, 16, 55, 19, 8.0)

# The trail: 3 wide, one continuous line from the tower to the gate.
TRAIL = [
    (13, 15, 22, 18), (13, 18, 16, 23), (24, 15, 27, 18), (27, 9, 30, 11), (27, 11, 29, 17), (28, 10, 30, 13), (27, 4, 30, 7), (27, 4, 32, 7),
    (36, 4, 40, 7), (37, 4, 40, 8), (37, 10, 40, 12), (38, 12, 40, 17), (37, 14, 39, 18), (38, 16, 41, 19),
    (55, 16, 58, 19), (57, 13, 59, 17), (56, 12, 58, 15), (57, 11, 60, 14), (64, 11, 68, 14), (65, 18, 68, 20), (66, 19, 68, 22), (62, 19, 66, 21), (61, 20, 63, 22), (60, 21, 62, 23), (56, 21, 58, 23),
    (72, 19, 75, 22), (73, 17, 75, 22), (73, 16, 76, 18), (74, 15, 85, 17), (77, 14, 80, 16), (83, 16, 87, 18), (80, 17, 82, 20), (85, 17, 87, 21), (86, 20, 88, 23),
    (92, 20, 95, 23), (92, 20, 96, 23), (100, 20, 104, 23), (103, 19, 106, 22),
    (103, 13, 106, 15), (101, 12, 105, 14), (100, 11, 103, 14), (93, 11, 96, 14), (92, 9, 94, 13), (93, 7, 96, 10),
    (100, 7, 115, 10), (112, 14, 115, 17), (112, 23, 115, 25), (114, 24, 115, 26), (119, 21, 121, 25), (119, 17, 121, 21),
]
COBBLE = [(8, 15, 19, 20), (12, 18, 17, 21), (13, 21, 16, 23)]
# Encounter grass, always beside the trail and never on it: (row, first x, last x)
GRASS_ROWS = [
    (10, 12, 13), (11, 9, 13), (12, 8, 14), (13, 10, 13), (14, 11, 11),
    (10, 21, 21), (11, 19, 22), (12, 20, 22), (13, 20, 20),
    (11, 34, 34), (12, 33, 35), (13, 33, 36), (14, 34, 36), (15, 34, 34),
    (11, 84, 85), (12, 84, 86), (13, 85, 86),
    (15, 99, 100), (16, 98, 101), (17, 97, 101), (18, 97, 99),
    (4, 113, 114), (5, 112, 114), (6, 113, 113),
]
FOOTPRINTS = {"cottage": (75, 11, 82, 14), "mill": (104, 3, 111, 7), "gate": (121, 14, 126, 24)}
BENCHES = [(20, 14), (110, 6), (108, 17)]
SOLID = [(75, 11, 82, 14), (121, 14, 128, 24)]

EVENTS = {   # route-local (x, z), facing, movement; anything not listed keeps its place
    "LOCALID_VB_HIKER": (10, 17, "DIR_SOUTH", "MOVEMENT_TYPE_LOOK_SOUTH"),
    "LOCALID_VB_PICNICKER": (35, 18, "DIR_EAST", "MOVEMENT_TYPE_LOOK_EAST"),
    "LOCALID_VB_ITEM_SUPER_POTION": (34, 20, None, None),
    "LOCALID_VB_HEALER": (78, 15, "DIR_SOUTH", "MOVEMENT_TYPE_LOOK_SOUTH"),
    "LOCALID_VB_ITEM_GREAT_BALL": (56, 23, None, None),
    "LOCALID_VB_LASS": (108, 7, "DIR_NORTH", "MOVEMENT_TYPE_LOOK_NORTH"),
    "LOCALID_VB_SIGN_FLOAROMA": (118, 16, None, None),
    "LOCALID_VB_BIRD_KEEPER_MARLA": (40, 6, "DIR_WEST", "MOVEMENT_TYPE_LOOK_WEST"),
    "LOCALID_VB_FISHERMAN_OSWIN": (55, 22, "DIR_EAST", "MOVEMENT_TYPE_LOOK_WEST_AND_EAST"),
    "LOCALID_VB_TUBER_PIPPA": (82, 19, "DIR_WEST", "MOVEMENT_TYPE_LOOK_WEST"),
    "LOCALID_VB_CAMPER_FELIX": (106, 21, "DIR_WEST", "MOVEMENT_TYPE_LOOK_WEST"),
    "LOCALID_VB_HIKER_BRAM": (92, 12, "DIR_EAST", "MOVEMENT_TYPE_LOOK_EAST"),
    "LOCALID_VB_AROMA_LADY_ROWENA": (118, 20, "DIR_EAST", "MOVEMENT_TYPE_LOOK_EAST"),
}
DROPPED = {"LOCALID_ARC2_BOULDER_N"}      # the bridge is three wide, so two boulders and the cracked rock fill it
WARPS = {(14, 22): 0x006F, (15, 22): 0x006F, (120, 18): 0x006C, (120, 19): 0x006C}
START, GATE = (14, 22), (120, 18)


def tiles(x0, z0, x1, z1):
    return ((x, z) for z in range(z0, z1) for x in range(x0, x1))


class Land:
    ramp_turf = staticmethod(lambda x: "mix" if 68 <= x < 92 else "grass")            # which turf creeps over the edge of an earth ramp
    W, H, SEA, RIVER, WATER, GRASSY = W, H, SEA, RIVER, WATER, GRASSY
    SQUARE = [FOOTPRINTS["cottage"], FOOTPRINTS["gate"]]                  # ground under buildings keeps straight edges

    @staticmethod
    def beach_height(z):
        _, z0, _, z1, a, b = BEACH[0]
        return a + (b - a) * min(1, max(0, (z - z0) / (z1 - z0)))

    def __init__(self, solids=()):
        self.h = [[(SEA,) * 4 for _ in range(W)] for _ in range(H)]          # corner heights: nw, ne, sw, se
        self.surf = [["sea"] * W for _ in range(H)]
        self.walk = [[False] * W for _ in range(H)]
        self.kind = [["flat"] * W for _ in range(H)]                          # flat / step / slope / hop / deck
        for (x0, z0, x1, z1), h, s, walk in LAND:
            for x, z in tiles(x0, z0, x1, z1):
                self.h[z][x], self.surf[z][x], self.walk[z][x] = (h,) * 4, s, bool(walk)
        for r in COBBLE:
            for x, z in tiles(*r):
                self.h[z][x], self.surf[z][x], self.walk[z][x] = (5.0,) * 4, "cobble", True
        for x, z in tiles(13, 23, 16, 27):
            self.h[z][x], self.surf[z][x], self.walk[z][x] = (5.0,) * 4, "tower", False
        for x0, z0, x1, z1, axis, a, b in STEPS:
            for x, z in tiles(x0, z0, x1, z1):
                n, i = (x1 - x0, x - x0) if axis == "x" else (z1 - z0, z - z0)
                p, q = a + (b - a) * i / n, a + (b - a) * (i + 1) / n
                self.h[z][x] = (p, q, p, q) if axis == "x" else (p, p, q, q)
                self.surf[z][x], self.walk[z][x], self.kind[z][x] = "step", True, "step"
        for x0, z0, x1, z1, a, b in BEACH:
            for x, z in tiles(x0, z0, x1, z1):
                p, q = a + (b - a) * (z - z0) / (z1 - z0), a + (b - a) * (z + 1 - z0) / (z1 - z0)
                self.h[z][x], self.surf[z][x], self.walk[z][x], self.kind[z][x] = (p, p, q, q), "sand", True, "slope"
        bx0, bz0, bx1, bz1, ba, bb = BEACH[0]
        for x, z0, z1, west, east in BANKS:
            for z in range(z0, z1):
                p, q = (ba + (bb - ba) * (k - bz0) / (bz1 - bz0) for k in (z, z + 1))
                self.h[z][x] = (p if west is None else west, p if east is None else east, q if west is None else west, q if east is None else east)
                self.surf[z][x], self.walk[z][x], self.kind[z][x] = "aut", False, "bank"
        for x0, x1, z, a, b in HOPS:
            for x in range(x0, x1):
                self.h[z][x], self.kind[z][x], self.walk[z][x], self.surf[z][x] = (a, a, b, b), "hop", False, "grass"
        x0, z0, x1, z1, self.deck = BRIDGE
        for x, z in tiles(x0, z0, x1, z1):
            self.kind[z][x], self.walk[z][x] = "deck", True
        self.grass = {(x, z) for z, a, b in GRASS_ROWS for x in range(a, b + 1)}
        self.trail = {t for r in TRAIL for t in tiles(*r)}
        for r in SOLID:
            for x, z in tiles(*r):
                self.walk[z][x] = False
        for x, z in WARPS:
            self.walk[z][x] = True
        self.block_rims()
        on_trail = sorted(set(solids) & self.trail)
        assert not on_trail, ("something solid stands on the trail", on_trail)
        for x, z in solids:
            self.walk[z][x] = False
        if solids:                                    # pockets closed off behind trees and rocks aren't ground people use
            seen = self.reach(START, {(x, z) for x, z, *_ in EVENTS.values()})
            for x, z in tiles(0, 0, W, H):
                if self.walk[z][x] and (x, z) not in seen and (x, z) not in {t[:2] for t in EVENTS.values()}:
                    self.walk[z][x] = False
        self.grass = {t for t in self.grass if self.walk[t[1]][t[0]]}
        for x, z in sorted(self.grass):
            assert self.kind[z][x] == "flat" and (x, z) not in self.trail and self.surf[z][x] in GRASSY, ("grass", x, z)
        for x, z in sorted(self.trail):
            assert self.kind[z][x] in ("flat", "deck", "step"), ("trail", x, z, self.kind[z][x])

    def edge(self, x, z, d):
        """The two corner heights along one side of a tile, ordered by increasing x or z, as you'd stand on it."""
        return (self.deck, self.deck) if self.kind[z][x] == "deck" else self.raw_edge(x, z, d)

    def raw_edge(self, x, z, d):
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
                assert not (ka in ("step", "deck") and kb in ("step", "deck")), ("two slopes meet badly", a, b)
                if "slope" in (ka, kb):
                    rim.add(a if ka == "slope" else b)
                    continue
                rim.add(b if ka in ("step", "deck") else a if kb in ("step", "deck") else max(a, b, key=lambda t: self.level(*t)))
        cut = sorted(rim & self.trail)
        assert not cut, ("a rim cuts the trail", cut)
        for x, z in rim:
            self.walk[z][x] = False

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

    def show(self):
        mark = {(x, z): n.split("_")[-1][0] for n, (x, z, *_) in EVENTS.items()}
        for x0, x1 in ((0, 64), (64, 128)):
            print("    " + "".join(str(x // 10 % 10) for x in range(x0, x1)))
            print("    " + "".join(str(x % 10) for x in range(x0, x1)))
            for z in range(H):
                row = ""
                for x in range(x0, x1):
                    k, s = self.kind[z][x], self.surf[z][x]
                    row += (mark.get((x, z)) or {"step": "=", "hop": "v", "deck": "H", "slope": "_"}.get(k) or
                            ("~" if s in WATER else "#" if not self.walk[z][x] else '"' if (x, z) in self.grass else
                             ":" if (x, z) in self.trail else "."))
                print(f"{z:3d} {row}")
            print()
            for z in range(H):
                print(f"{z:3d} " + "".join("0123456789abcdef"[int(self.level(x, z))] for x in range(x0, x1)))
            print()


def verify(L, events):
    """The promises the route makes; returns the shortest way from the tower to the gate and how much ground can be reached."""
    solid = {(x, z) for x, z, *_ in EVENTS.values()} | {(18, 15)}
    seen = L.reach(START, solid)
    assert GATE in seen, "the gate can't be reached"
    assert START in L.reach(GATE, solid), "the way back is blocked"
    assert GATE not in L.reach(START, {(48, 16), (48, 17), (48, 18)}), "the rockslide on the bridge can be walked around"
    lost = [t for t in tiles(0, 0, W, H) if L.walk[t[1]][t[0]] and t not in seen and t not in solid]
    assert not lost, ("walkable but unreachable", lost[:12])
    for n, (x, z, *_) in EVENTS.items():
        assert L.walk[z][x], ("event on blocked ground", n)
        assert any(t in seen and abs(L.level(*t) - L.level(x, z)) < .01 for t in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1))), n
    for x, z in L.trail:
        assert L.walk[z][x], ("trail on blocked ground", x, z)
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
    assert not holes, ("land missing", holes[:12])
    path, t = [], GATE
    while t:
        path.append(t)
        t = seen[t]
    return path[::-1], len(seen)


if __name__ == "__main__":
    land = Land()
    land.show()
    print(len(verify(land, {"object_events": []})[0]) - 1, "steps")
