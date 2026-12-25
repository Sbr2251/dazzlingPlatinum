"""Eterna Forest: the shape of the land. An old forest folded round one deep hollow, held open by the roots of a giant tree.
After sauceyaTTa's Void Woods: lawns and low winding ledges, no road, and pits in the forest floor with roots reaching into them.

    Gate glade 6 -> west shelf 8 -> crest 10 -> plank bridge 10 over the hollow -> east knoll 10 -> ledge 8 -> landing 5
      -> hollow floor 3, north UNDER the bridge to the tree's roots -> climb 6 -> terrace 8 -> dell 6 -> exit clearing 8
    Cut from the glade: straight through the south glade to the landing. Cut at the exit: up to the Old Chateau, 12.

Tiles are the map's own (x and z 0..95), heights in tiles. This file is the single source for heights, what can be walked on,
the trail and where people stand. tools/verity_bluffs/vb_mesh.py draws it and build_forest.py ships it.
"""
from __future__ import annotations

import math
from collections import deque

W = H = 96
POOL, STREAM_TOP, PIT = 2.4, 9.4, 4.6
CHUNKS = {338 + i: (i % 3, i // 3) for i in range(9)}

# (x0, z0, x1, z1) with x1 / z1 exclusive, height, surface, walkable. Later entries win.
LAND = [      # ground people use, and water. Everything between is worked out by hills().
    # -- 1. gate glade (6)
    ((23, 78, 36, 82), 6, "grass", 1), ((25, 75, 35, 79), 6, "grass", 1), ((28, 74, 35, 75), 6, "grass", 1), ((26, 82, 32, 87), 6, "grass", 1), ((28, 87, 30, 96), 6, "grass", 0), ((26, 87, 28, 96), 6, "grass", 0), ((30, 87, 32, 96), 6, "grass", 0), ((22, 79, 23, 81), 6, "grass", 1),
    ((36, 80, 42, 82), 6, "grass", 1),
    # -- 2. west shelf (8): first look down into the hollow, and a balcony (6) half way down its side
    ((21, 63, 32, 69), 8, "grass", 1), ((31, 67, 35, 70), 8, "grass", 1), ((22, 59, 29, 64), 8, "grass", 1), ((19, 64, 22, 68), 8, "grass", 1),
    ((36, 63, 39, 70), 6, "grass", 1),
    # -- 3. crest (9, then 10): the bridge head
    ((19, 48, 30, 55), 9, "grass", 1), ((22, 45, 30, 50), 9, "grass", 1), ((17, 49, 20, 52), 9, "grass", 1), ((22, 54, 27, 57), 9, "grass", 1),
    ((30, 51, 39, 54), 10, "grass", 1), ((37, 46, 39, 52), 10, "grass", 1),
    # -- 4. east knoll (10, then 9), ledge (7) and landing (5): the way down
    ((54, 44, 62, 54), 9, "grass", 1), ((53, 46, 54, 52), 10, "grass", 1), ((55, 58, 65, 63), 7, "grass", 1), ((61, 62, 64, 66), 7, "grass", 1), ((54, 70, 66, 74), 5, "grass", 1), ((56, 74, 61, 75), 5, "grass", 1),
    # -- 5. the hollow (3, then 4): the pool under the falls, a spur of the east wall that bends the way, and a wide lower pool
    ((43, 60, 50, 74), 3, "mix", 1), ((41, 60, 43, 71), 3, "mix", 1), ((45, 74, 48, 75), 3, "mix", 1), ((40, 45, 52, 53), 4, "mix", 1), ((40, 53, 47, 57), 4, "mix", 1), ((40, 57, 50, 60), 4, "mix", 1),
    ((49, 41, 52, 46), 4, "mix", 1), ((51, 45, 53, 53), 4, "mix", 1),
    ((40, 45, 48, 51), POOL, "river", 0), ((40, 50, 43, 56), POOL, "river", 0), ((39, 54, 42, 62), POOL, "river", 0), ((39, 59, 45, 62), POOL, "river", 0), ((40, 61, 46, 66), POOL, "river", 0),
    ((41, 66, 45, 69), POOL, "river", 0), ((40, 60, 41, 62), POOL, "river", 0),
    ((41, 69, 44, 73), POOL, "river", 0), ((42, 72, 45, 77), POOL, "river", 0), ((43, 76, 46, 88), POOL, "river", 0), ((42, 87, 46, 96), POOL, "river", 0),      # and on, out of the forest

    # -- 6. the climb out beside the falls (6), then along the terrace (8)
    ((43, 18, 46, 45), STREAM_TOP, "river", 0), ((42, 0, 47, 18), STREAM_TOP, "river", 0),
    ((50, 33, 57, 36), 6, "grass", 1), ((49, 34, 53, 37), 6, "grass", 1), ((52, 32, 56, 33), 6, "grass", 1), ((53, 31, 55, 32), 6, "grass", 1), ((60, 32, 69, 37), 8, "grass", 1),
    # -- 7. the dell (6), and a slope up its far side
    ((61, 41, 69, 53), 6, "grass", 1), ((79, 44, 83, 49), 6, "grass", 1),
    # -- 8. exit clearing (8) and the way up to the Old Chateau (10, 12)
    ((68, 25, 72, 31), 11.6, "grass", 0), ((69, 31, 72, 36), 10.6, "grass", 0), ((69, 36, 72, 40), 9.6, "grass", 0), ((68, 38, 70, 41), 8.6, "grass", 0),                       # a ridge: the way to the exit goes round through the dell
    ((72, 34, 85, 40), 8, "grass", 1), ((85, 36, 87, 40), 8, "grass", 1), ((72, 33, 74, 34), 8, "grass", 1), ((74, 29, 78, 34), 8, "grass", 1), ((87, 36, 96, 38), 8, "grass", 0), ((84, 40, 90, 44), 8, "grass", 0), ((87, 38, 96, 42), 8, "grass", 0),
    ((69, 20, 83, 25), 10, "aut", 1), ((66, 9, 85, 18), 12, "aut", 1), ((67, 8, 82, 15), 12, "aut", 1),
    # -- 9. south glade (6): the Cut shortcut, quiet and out of the way
    ((46, 80, 50, 82), 6, "grass", 1), ((42, 80, 43, 82), 6, "grass", 1), ((47, 79, 72, 82), 6, "grass", 1), ((52, 78, 72, 80), 6, "grass", 1), ((61, 77, 72, 78), 6, "grass", 1), ((48, 82, 53, 84), 6, "grass", 1), ((66, 70, 84, 82), 6, "grass", 1), ((55, 82, 60, 86), 5.4, "river", 0),
    # -- pits: the forest floor has fallen in, and nobody has seen the bottom
    ((20, 43, 28, 50), 9 - PIT, "void", 0), ((20, 43, 22, 45), 11.6, "grass", 0), ((20, 48, 22, 50), 9, "grass", 1), ((26, 48, 28, 50), 9, "grass", 1),
    ((56, 38, 62, 42), 8 - PIT, "void", 0), ((56, 38, 58, 39), 8, "grass", 0), ((60, 41, 62, 42), 8, "grass", 0),
    ((33, 84, 39, 88), 6 - PIT, "void", 0), ((33, 87, 35, 88), 6, "grass", 0),
    # -- the chasm: the crack that runs through the whole forest opens here, last thing before the way out
    ((70, 40, 79, 41), 8, "grass", 0), ((69, 41, 79, 55), 6 - PIT, "void", 0), ((79, 49, 83, 53), 6 - PIT, "void", 0), ((69, 41, 71, 43), 6, "grass", 0), ((69, 52, 71, 55), 6, "grass", 0),
    ((76, 53, 79, 55), 6, "grass", 0), ((71, 55, 75, 57), 6 - PIT, "void", 0),
    ((73, 73, 80, 78), 6 - PIT, "void", 0), ((73, 73, 75, 74), 6, "grass", 1), ((78, 76, 80, 78), 6, "grass", 1),
    ((18, 36, 31, 43), 11.6, "grass", 0),
    # -- the shoulder the great tree stands on
    ((33, 38, 42, 45), 10.6, "grass", 0),
]

# Flights and ramps: (x0, z0, x1, z1, axis, height at the low coordinate, height at the high one). Half a tile per tile.
STEPS = [
    (32, 70, 35, 74, "z", 8, 6), (32, 64, 36, 66, "x", 8, 6), (23, 57, 26, 59, "z", 9, 8), (30, 51, 32, 54, "x", 9, 10),
    (54, 48, 56, 50, "x", 10, 9), (56, 54, 59, 58, "z", 9, 7), (61, 66, 64, 70, "z", 7, 5), (50, 71, 54, 74, "x", 3, 5),
    (49, 37, 52, 41, "z", 6, 4), (46, 60, 50, 62, "z", 4, 3), (56, 33, 60, 36, "x", 6, 8), (65, 37, 68, 41, "z", 8, 6), (79, 40, 82, 44, "z", 8, 6),
    (74, 25, 77, 29, "z", 10, 8), (73, 18, 76, 22, "z", 12, 10), (66, 71, 68, 74, "x", 5, 6),
]
STONE_STEPS = {(49, 37), (46, 60), (74, 25), (73, 18)}
BRIDGE = (38, 48, 54, 50, 10)          # the planks: people walk over them and, six tiles down, under them
BRIDGES = [BRIDGE, (43, 80, 46, 82, 6), (69, 45, 79, 47, 6)]      # and two small ones: over the river, and over the pit in the dell

TRAIL = [
    (28, 75, 30, 87), (29, 74, 35, 77), (32, 67, 35, 70), (24, 64, 32, 67), (30, 65, 32, 69), (23, 59, 26, 65), (23, 52, 26, 57), (24, 51, 30, 54), (32, 51, 38, 54), (37, 48, 39, 53),
    (56, 48, 59, 54), (56, 58, 59, 61), (58, 60, 63, 62), (61, 61, 64, 66), (60, 70, 64, 73), (54, 71, 62, 74),
    (46, 71, 50, 74), (47, 62, 50, 72), (47, 58, 49, 60), (43, 57, 47, 59), (43, 52, 46, 58), (43, 51, 49, 53), (48, 45, 51, 52), (49, 41, 52, 46),
    (42, 80, 50, 82), (48, 79, 56, 81), (54, 78, 68, 80), (66, 76, 70, 80), (68, 71, 70, 78),           # the quiet way, behind the Cut trees
    (49, 34, 52, 37), (50, 33, 56, 36), (60, 33, 66, 36), (65, 33, 68, 37), (65, 41, 68, 45), (65, 45, 79, 47),
    (79, 44, 82, 47), (79, 38, 82, 40), (73, 36, 87, 38), (74, 29, 76, 37), (73, 22, 76, 25), (74, 22, 77, 25), (73, 16, 76, 18),
]
WORN = [                                 # bare patches that carry a slope's path on to the next steps: x, z, width, depth
    (55.2, 34.9, 2.4, 1.7), (53.8, 35.5, 1.9, 1.4), (52.5, 36.0, 1.7, 1.3), (51.0, 36.4, 1.6, 1.1), (60.9, 34.7, 2.0, 1.5), (62.4, 34.9, 1.5, 1.1),
    (49.2, 72.7, 2.2, 1.6), (47.9, 72.0, 1.7, 1.3), (47.2, 70.8, 1.3, 1.5), (54.9, 72.6, 2.0, 1.6), (56.3, 72.8, 1.4, 1.1), (29.2, 52.6, 1.9, 1.5), (28.0, 52.9, 1.4, 1.1), (33.0, 52.6, 2.0, 1.6), (34.4, 52.8, 1.4, 1.1),
    (56.8, 49.3, 1.8, 1.3), (57.9, 50.2, 1.4, 1.2), (31.2, 65.2, 1.8, 1.3), (30.0, 65.6, 1.3, 1.0), (36.8, 65.4, 1.6, 1.3), (65.2, 72.6, 1.9, 1.6), (68.8, 73.0, 1.8, 1.4), (69.6, 74.4, 1.3, 1.3),
]
GRASS_ROWS = []                          # filled in with the planting
SQUARE = [(70, 10, 79, 15)]              # ground under the Chateau keeps straight edges
SOLID = [(37, 46, 39, 48), (70, 10, 79, 15), (76, 33, 77, 34), (55, 70, 58, 71)]
WARPS = {(28, 86): 0x6F, (29, 86): 0x6F, (86, 36): 0x6C, (86, 37): 0x6C, (74, 15): 0x8069}
CHATEAU = (12, {147, 441})               # ground height under the two props of chunk 340

EVENTS = {   # (x, z), facing, movement; anything not listed keeps its place
    "BUG_CATCHER_JACK": (26, 78, "EAST", "LOOK_EAST"), "LASS_BRIANA": (31, 78, "WEST", "LOOK_WEST"),
    "BUG_CATCHER_DONALD": (28, 50, "SOUTH", "LOOK_SOUTH"), "BUG_CATCHER_PHILLIP": (28, 54, "NORTH", "LOOK_NORTH"),
    "PSYCHIC_KODY": (64, 43, "EAST", "LOOK_EAST"), "PSYCHIC_RACHAEL": (68, 43, "WEST", "LOOK_WEST"),
    "ITEM_ANTIDOTE": (19, 66, None, None), "ITEM_PARLYZ_HEAL": (18, 50, None, None), "ITEM_GREEN_SHARD": (38, 69, None, None),
    "ITEM_NET_BALL": (51, 81, None, None), "ITEM_POTION": (82, 78, None, None), "ITEM_ETHER": (81, 12, None, None),
    "MOSS_ROCK": (52, 47, None, None), "TRAINER_TIPS_SIGNPOST": (61, 59, None, None), "SIGNBOARD": (31, 82, None, None),
    "CUT_TREE_4": (41, 80, None, None), "CUT_TREE_5": (41, 81, None, None),
}
START, EXIT, DOOR = (28, 86), (86, 36), (74, 16)
CLIMB = 1.25                             # the engine refuses a bigger break in the ground


def tiles(x0, z0, x1, z1):
    return ((x, z) for z in range(z0, z1) for x in range(x0, x1))


FIELD = {}                               # hills(), worked out once


def _noise(x, y, k=0):
    def corner(i, j):
        n = (i * 374761393 + j * 668265263 + k * 2147483647) & 0xFFFFFFFF
        n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
        return ((n ^ (n >> 16)) & 0xFFFF) / 32767.5 - 1
    i, j = math.floor(x), math.floor(y)
    u, v = x - i, y - j
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    return (corner(i, j) * (1 - u) + corner(i + 1, j) * u) * (1 - v) + (corner(i, j + 1) * (1 - u) + corner(i + 1, j + 1) * u) * v


class Land:
    ramp_turf = staticmethod(lambda x: "grass")

    W, H, SEA, RIVER, WATER, GRASSY, SQUARE = W, H, -99.0, POOL, {"river", "void"}, {"grass", "mix", "aut"}, SQUARE

    def __init__(self, solids=()):
        self.h = [[(8.0,) * 4 for _ in range(W)] for _ in range(H)]          # corner heights: nw, ne, sw, se
        self.surf = [["grass"] * W for _ in range(H)]
        self.walk = [[False] * W for _ in range(H)]
        self.kind = [["flat"] * W for _ in range(H)]                          # flat / step
        self.made = {t for rect, *_ in LAND for t in tiles(*rect)}
        for (x0, z0, x1, z1), h, s, walk in LAND:
            for x, z in tiles(x0, z0, x1, z1):
                self.h[z][x], self.surf[z][x], self.walk[z][x] = (float(h),) * 4, s, bool(walk)
        for x0, z0, x1, z1, axis, a, b in STEPS:
            for x, z in tiles(x0, z0, x1, z1):
                n, i = (x1 - x0, x - x0) if axis == "x" else (z1 - z0, z - z0)
                p, q = a + (b - a) * i / n, a + (b - a) * (i + 1) / n
                self.h[z][x] = (p, q, p, q) if axis == "x" else (p, p, q, q)
                self.surf[z][x], self.walk[z][x], self.kind[z][x] = "step", True, "step"
        self.hills()
        self.deck = {t: float(h) for x0, z0, x1, z1, h in BRIDGES for t in tiles(x0, z0, x1, z1)}
        self.grass = {(x, z) for z, a, b in GRASS_ROWS for x in range(a, b + 1)}
        self.trail = {t for r in TRAIL for t in tiles(*r)}
        for r in SOLID:
            for x, z in tiles(*r):
                self.walk[z][x] = False
        for x, z in WARPS:
            self.walk[z][x] = True
        self.block_rims()
        for x, z in solids:
            self.walk[z][x] = False
        shut = [t for t in sorted(self.trail) if not self.walk[t[1]][t[0]] and t not in self.deck]
        assert not shut, ("trail on blocked ground", shut)

    def hills(self):
        """The forest between the paths. Its height is stretched like a skin from path to path, to the water and to the map's rim,
        lifted a little, roughened, and then cut into tiers: so every cliff is a contour of the same hill or of the hollow."""
        free = [(x, z) for x, z in tiles(0, 0, W, H) if (x, z) not in self.made and self.kind[z][x] == "flat"]
        if not FIELD:
            f = [[sum(self.h[z][x]) / 4 + (PIT if self.surf[z][x] == "void" else 0) for x in range(W)] for z in range(H)]
            near, q = {t: t for t in tiles(0, 0, W, H) if t not in set(free)}, deque(t for t in tiles(0, 0, W, H) if t not in set(free))
            dist = dict.fromkeys(near, 0)
            while q:
                x, z = t = q.popleft()
                for n in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
                    if 0 <= n[0] < W and 0 <= n[1] < H and n not in near:
                        near[n], dist[n] = near[t], dist[t] + 1
                        q.append(n)
            rim = {(x, z): 14.6 - 8.0 * z / H - (1.2 if x > 70 and z > 30 else 0) + (1.4 if x < 6 else 0) for x, z in free if x in (0, W - 1) or z in (0, H - 1)}
            for x, z in free:
                f[z][x] = rim.get((x, z), f[near[x, z][1]][near[x, z][0]])
            inner = [t for t in free if t not in rim]
            for k in range(260):                      # relax, over and under, until the skin lies still
                for x, z in inner if k % 2 else reversed(inner):
                    f[z][x] += 1.6 * ((f[z][x + 1] + f[z][x - 1] + f[z + 1][x] + f[z - 1][x]) / 4 - f[z][x])
            tier = lambda v: 4.6 + 2 * round((v - 4.6) / 2)  # noqa: E731
            out = {}
            for x, z in free:
                rough = 1.5 * _noise(x * .21, z * .21, 7) + .8 * _noise(x * .5, z * .5, 8)
                v = f[z][x] + 1.1 * min(1, dist[x, z] / 3) + rough * min(1, dist[x, z] / 4)
                out[x, z] = max(4.6, tier(v))
            self._crumbs(out, free, {})
            for x, z in free:                         # a flight of steps is cut into the hill, not laid over a trench
                for a in (x - 1, x + 1):
                    if 0 <= a < W and self.kind[z][a] == "step":
                        while out[x, z] < sum(self.h[z][a]) / 4 + .3:
                            out[x, z] += 2
            for x, z in free:                         # nothing south of a path stands in front of the people on it
                for d in range(1, 8):
                    for a in (x - 1, x, x + 1):
                        if 0 <= a < W and z - d >= 0 and (self.walk[z - d][a]):
                            while out[x, z] > sum(self.h[z - d][a]) / 4 + .45 * d + .3:
                                out[x, z] -= 2
            for k in range(4):                        # no kerbs: next to a path the hill meets it, or stands clear of it
                level = {t: v for t, v in out.items()} | {t: sum(self.h[t[1]][t[0]]) / 4 for t in self.made if self.surf[t[1]][t[0]] not in self.WATER}
                for x, z in free:
                    if k and _noise(x * .45, z * .45, 9) < -.1:
                        continue
                    for n in ((x, z - 1), (x + 1, z), (x - 1, z), (x, z + 1)):
                        if n in level and 0 < abs(level[n] - out[x, z]) < 1.01 and (n in self.made or level[n] not in (4.6, 6.6, 8.6, 10.6, 12.6)):
                            out[x, z] = level[n]
                            break
            for _ in range(3):                        # and no kerbs further out: a tier within a step of a neighbour takes its height
                seen = set()
                for t in free:
                    if t in seen:
                        continue
                    part, todo, near_ = {t}, [t], {}
                    while todo:
                        x, z = todo.pop()
                        for n in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
                            if n in out and out[n] == out[t]:
                                if n not in part:
                                    part.add(n)
                                    todo.append(n)
                            else:
                                v = out.get(n, level.get(n) if n in self.made else None)
                                if v is not None and 0 < abs(v - out[t]) < .99:
                                    near_[v] = near_.get(v, 0) + 1
                    seen |= part
                    if near_:
                        out.update(dict.fromkeys(part, max(near_, key=near_.get)))
            paths = {t: sum(self.h[t[1]][t[0]]) / 4 for t in self.made if self.surf[t[1]][t[0]] not in self.WATER and self.kind[t[1]][t[0]] == "flat"}
            self._crumbs(out, free, paths)
            FIELD.update(out)
        for x, z in free:
            h = FIELD[x, z]
            self.h[z][x] = (h,) * 4
            self.surf[z][x] = "mix" if h < 4.7 else "aut" if x > 60 and z < 27 else "grass"
        guard = {t for r in ((36, 74, 50, 86), (68, 26, 82, 35), (82, 33, 96, 42), (24, 84, 34, 96), (33, 36, 56, 50), (47, 53, 55, 61), (25, 55, 32, 59)) for t in tiles(*r)}
        way = {t for r in TRAIL for t in tiles(*r)}
        for _ in range(5):                            # lawns run on as far as the ground is level: nothing invisible stops anyone
            level = lambda t: sum(self.h[t[1]][t[0]]) / 4  # noqa: E731
            new = [t for t in free if t not in guard and not self.walk[t[1]][t[0]] and 2 < t[0] < 93 and 2 < t[1] < 93 and any(
                self.walk[z][x] and self.kind[z][x] == "flat" and level((x, z)) == level(t) for x, z in ((t[0] + 1, t[1]), (t[0] - 1, t[1]), (t[0], t[1] + 1), (t[0], t[1] - 1)))]
            for x, z in new:
                beside = [(x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)]
                if not any(self.walk[b][a] and level((a, b)) != level((x, z)) and ((a, b) in way or self.kind[b][a] == "step") for a, b in beside):
                    self.walk[z][x] = True

    @staticmethod
    def _crumbs(out, free, paths):
        """A scrap of a tier joins what surrounds it: its longest border wins, a path's height included."""
        for _ in range(4):
            seen = set()
            for t in free:
                if t in seen:
                    continue
                part, todo, rim, joined = {t}, [t], {}, False
                while todo:
                    x, z = todo.pop()
                    for n in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
                        if n in out and out[n] == out[t]:
                            if n not in part:
                                part.add(n)
                                todo.append(n)
                        elif n in out or n in paths:
                            v = out.get(n, paths.get(n))
                            joined = joined or n in paths and v == out[t]          # the edge of a path is no scrap
                            rim[v] = rim.get(v, 0) + 1
                seen |= part
                if len(part) < 14 and rim and not joined:
                    out.update(dict.fromkeys(part, max(rim, key=rim.get)))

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
        """Nobody steps over a cliff edge: where the ground breaks, the upper tile is the rim (steps themselves stay open)."""
        rim = set()
        for x, z in tiles(0, 0, W, H):
            for n in ((x + 1, z), (x, z + 1)):
                if n[0] >= W or n[1] >= H or not (self.walk[z][x] and self.walk[n[1]][n[0]]) or self.fits((x, z), n):
                    continue
                a, b = (x, z), n
                ka, kb = self.kind[z][x], self.kind[n[1]][n[0]]
                assert not (ka == kb == "step"), ("two slopes meet badly", a, b)
                rim.add(b if ka == "step" else a if kb == "step" else max(a, b, key=lambda t: self.level(*t)))
        cut = sorted(rim & self.trail)
        assert not cut, ("a rim cuts the trail", cut)
        for x, z in rim:
            self.walk[z][x] = False

    def floors(self, x, z):
        """Every height somebody can stand at on this tile."""
        if self.walk[z][x]:
            yield self.level(x, z)
        if (x, z) in self.deck:
            yield self.deck[x, z]

    def neighbours(self, t):
        x, z, h = t
        for a, b in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
            if 0 <= a < W and 0 <= b < H:
                near = [f for f in self.floors(a, b) if abs(f - h) < CLIMB]
                if near:
                    yield a, b, min(near, key=lambda f: abs(f - h))

    def reach(self, start, solid=()):
        s = (*start, self.level(*start))
        prev, q = {s: None}, deque([s])
        while q:
            t = q.popleft()
            for n in self.neighbours(t):
                if n not in prev and n[:2] not in solid:
                    prev[n] = t
                    q.append(n)
        return prev

    def way(self, start, goal, solid=()):
        """The way people take: they keep to the trail where there is one."""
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
                e = c + 1 + (0 if n[:2] in self.trail or n[:2] in self.deck or self.kind[n[1]][n[0]] == "step" else 3) + \
                    sum(.3 for d in ((1, 0), (-1, 0), (0, 1), (0, -1)) if (n[0] + d[0], n[1] + d[1]) not in self.trail)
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
                k = self.kind[z][x]
                row += (mark.get((x, z)) or ("H" if (x, z) in self.deck else "=" if k == "step" else "~" if self.surf[z][x] in self.WATER else
                        " " if not self.walk[z][x] else '"' if (x, z) in self.grass else ":" if (x, z) in self.trail else "."))
            print(f"{z:3d} {row}")


def verify(L, events):
    """The promises the forest makes. Returns the way through, and the way through once the south trees are cut."""
    obj = {o["id"].removeprefix("LOCALID_"): o for o in events["object_events"]}
    solid = {(o["x"], o["z"]): n for n, o in obj.items()}
    assert len(solid) == len(obj), "two things on one tile"
    cuts = {p for p, n in solid.items() if n.startswith("CUT_TREE")}
    south, north = {p for p in cuts if p[1] > 60}, {p for p in cuts if p[1] < 60}
    moving = {p for p, n in solid.items() if n in ("CHERYL", "GARDENIA", "ARC2_ALICE", "ARC2_CYRUS", "ARC2_RIFT")}
    fixed = set(solid) - moving
    way, short = L.way(START, EXIT, fixed), L.way(START, EXIT, fixed - south)
    assert way and L.way(EXIT, START, fixed), "no way through"
    assert short and len(short) < len(way), "cutting the south trees should open a shorter way"
    at = [i for i, t in enumerate(way) if t[:2] in L.deck]
    over = [i for i in at if way[i][2] > 9]
    under = [i for i in at if way[i][2] < 5]
    assert over and under and over[-1] < under[0], "the way should cross the bridge, then pass under it"
    assert not L.way(START, EXIT, fixed | {(82, z) for z in range(34, 40)}), "Cheryl can't say goodbye if people can pass her"
    assert not L.way(START, DOOR, fixed), "the Chateau must stay behind Cut"
    assert all(L.way(START, DOOR, fixed - {t}) for t in north), "each north tree should open the Chateau"
    ground = {t[:2] for t in L.reach(START, fixed - cuts)}
    base = {t[:2] for t in L.reach(START, fixed)}
    for n, o in obj.items():
        p = (o["x"], o["z"])
        assert L.walk[p[1]][p[0]], ("on blocked ground", n, p)
        near = [(p[0] + a, p[1] + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))]
        assert any(q in (ground if n == "ITEM_ETHER" else base) and abs(L.level(*q) - L.level(*p)) < .01 for q in near), ("out of reach", n)
        if "trainer" in o:
            dx, dz = {"EAST": (1, 0), "WEST": (-1, 0), "NORTH": (0, -1), "SOUTH": (0, 1)}[o["initial_dir"][4:]]
            for k in range(1, o["trainer"]["sight_range"] + 1):
                q = p[0] + dx * k, p[1] + dz * k
                assert L.walk[q[1]][q[0]] and L.level(*q) == L.level(*p) and q not in solid, ("trainer can't see", n, q)
    for x0, z0, x1, z1 in ((28, 83, 29, 86), (81, 34, 82, 39), (82, 36, 86, 37), (83, 37, 85, 39), (72, 33, 73, 35), (73, 35, 82, 35), (23, 79, 25, 81)):
        for x, z in tiles(x0, z0, x1 + 1, z1 + 1):                  # ground the story's scripted walks use
            assert L.walk[z][x] and L.level(x, z) == L.level(x0, z1), ("scripted ground", x, z)
    lost = [t for t in tiles(0, 0, W, H) if L.walk[t[1]][t[0]] and t not in ground and t not in solid and t != (74, 15)]
    return way, short, lost
