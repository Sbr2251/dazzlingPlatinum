"""Eterna Forest: the shape of the land. An old forest folded round one deep hollow, held open by the roots of a giant tree.

    Gate glade 6 -> west shelf 8 -> crest 10 -> plank bridge 10 over the hollow -> east knoll 10 -> ledge 8 -> landing 5
      -> hollow floor 3, north UNDER the bridge to the tree's roots -> climb 6 -> terrace 8 -> dell 6 -> exit clearing 8
    Cut from the glade: straight through the south glade to the landing. Cut at the exit: up to the Old Chateau, 12.

Tiles are the map's own (x and z 0..95), heights in tiles. This file is the single source for heights, what can be walked on,
the trail and where people stand. tools/verity_bluffs/vb_mesh.py draws it and build_forest.py ships it.
"""
from __future__ import annotations

from collections import deque

W = H = 96
POOL, STREAM_TOP = 2.4, 9.4
CHUNKS = {338 + i: (i % 3, i // 3) for i in range(9)}

# (x0, z0, x1, z1) with x1 / z1 exclusive, height, surface, walkable. Later entries win.
LAND = [
    # -- the forest around: it stands high in the north, steps down to the south
    ((0, 0, 96, 96), 8, "grass", 0), ((0, 0, 96, 42), 10, "grass", 0), ((0, 42, 17, 60), 10, "grass", 0),
    ((0, 74, 96, 96), 6, "grass", 0), ((0, 0, 96, 9), 12, "grass", 0), ((18, 0, 40, 30), 12, "grass", 0), ((62, 0, 96, 16), 12, "aut", 0),
    ((58, 0, 68, 24), 12, "aut", 0), ((84, 0, 96, 26), 12, "aut", 0), ((86, 40, 96, 74), 8, "grass", 0), ((8, 60, 19, 74), 8, "grass", 0),
    ((10, 74, 21, 80), 7.4, "grass", 0), ((34, 74, 41, 78), 7.2, "grass", 0), ((0, 56, 9, 76), 9.4, "grass", 0),
    # -- 1. gate glade (6)
    ((16, 76, 27, 88), 6.8, "grass", 0), ((31, 82, 42, 90), 6.8, "grass", 0), ((12, 82, 20, 92), 7.6, "grass", 0), ((26, 87, 32, 96), 6, "grass", 0),
    ((23, 78, 36, 82), 6, "grass", 1), ((25, 75, 35, 79), 6, "grass", 1), ((28, 74, 35, 75), 6, "grass", 1), ((26, 82, 32, 87), 6, "grass", 1), ((22, 79, 23, 81), 6, "grass", 1),
    ((36, 80, 42, 82), 6, "grass", 1), ((35, 75, 38, 80), 7.2, "grass", 0), ((38, 78, 42, 80), 6.8, "grass", 0),
    # -- 2. west shelf (8): first look down into the hollow
    ((21, 63, 32, 70), 8, "grass", 1), ((31, 67, 35, 70), 8, "grass", 1), ((22, 59, 29, 64), 8, "grass", 1), ((19, 64, 22, 68), 8, "grass", 1), ((28, 60, 34, 63), 9, "grass", 0), ((25, 69, 32, 74), 8.8, "grass", 0), ((23, 72, 27, 75), 7.6, "grass", 0),
    ((17, 59, 22, 63), 9.2, "grass", 0), ((17, 68, 25, 74), 7, "grass", 0), ((24, 68, 26, 70), 9, "grass", 0),
    ((32, 58, 40, 64), 8.6, "grass", 0), ((35, 67, 40, 74), 7.6, "grass", 0), ((36, 62, 40, 70), 6, "grass", 1), ((39, 66, 40, 70), 4.4, "mix", 0),      # a balcony half way down the hollow
    # -- 3. crest (10): the bridge head
    ((19, 48, 30, 55), 9, "grass", 1), ((22, 45, 30, 50), 9, "grass", 1), ((17, 49, 20, 52), 9, "grass", 1), ((22, 54, 27, 57), 9, "grass", 1), ((30, 45, 37, 51), 10.8, "grass", 0), ((30, 51, 39, 54), 10, "grass", 1), ((37, 46, 39, 52), 10, "grass", 1),
    ((17, 52, 21, 57), 10.4, "grass", 0), ((26, 55, 34, 58), 8.6, "grass", 0),
    ((17, 55, 23, 59), 9, "grass", 0), ((34, 54, 39, 58), 8.2, "grass", 0), ((39, 52, 40, 57), 6.6, "grass", 0), ((30, 38, 42, 44), 10.8, "grass", 0), ((14, 44, 22, 48), 11.2, "grass", 0),
    ((22, 36, 31, 42), 11.2, "grass", 0),
    # -- 4. east knoll (10), ledge (8) and landing (5): the way down
    ((54, 43, 63, 54), 9, "grass", 1), ((53, 43, 54, 54), 10, "grass", 1), ((61, 43, 64, 47), 10.4, "grass", 0), ((53, 43, 56, 46), 10.6, "grass", 0), ((59, 54, 66, 58), 8, "grass", 0), ((52, 53, 56, 58), 7.6, "grass", 0),
    ((55, 58, 66, 64), 7, "grass", 1), ((61, 64, 64, 66), 7, "grass", 1), ((64, 56, 70, 66), 8.2, "grass", 0), ((52, 58, 55, 66), 5.6, "mix", 0), ((54, 64, 61, 70), 6.2, "grass", 0), ((64, 64, 70, 70), 6.6, "grass", 0),
    ((54, 70, 66, 75), 5, "mix", 1),
    # -- 5. the hollow (3): open to the south, ringed by walls up to seven tiles high
    ((40, 45, 52, 74), 3, "mix", 1), ((40, 45, 52, 60), 4, "mix", 1), ((39, 45, 41, 58), POOL, "river", 0), ((49, 70, 50, 75), 3, "mix", 1), ((51, 45, 53, 53), 4, "mix", 1),
    ((40, 45, 47, 48), POOL, "river", 0), ((40, 48, 43, 62), POOL, "river", 0), ((40, 60, 46, 66), POOL, "river", 0), ((40, 66, 45, 68), POOL, "river", 0), ((41, 68, 43, 69), POOL, "river", 0), ((39, 46, 41, 58), POOL, "river", 0),
    ((47, 53, 52, 58), 5.6, "mix", 0), ((50, 58, 52, 62), 5.0, "mix", 0), ((40, 70, 43, 74), 4.2, "mix", 0), ((40, 74, 54, 76), 5, "mix", 0),
    # -- 6. the climb out beside the falls (6), then along the terrace (8)
    ((43, 18, 46, 45), STREAM_TOP, "river", 0), ((42, 0, 47, 18), STREAM_TOP, "river", 0), ((46, 33, 48, 45), 10, "grass", 0), ((52, 39, 54, 45), 9, "grass", 0),
    ((48, 32, 57, 39), 6, "grass", 1), ((49, 39, 52, 41), 6, "grass", 1), ((54, 36, 60, 43), 8.4, "grass", 0), ((48, 29, 60, 32), 8.4, "grass", 0),
    ((60, 32, 69, 37), 8, "grass", 1), ((60, 37, 65, 41), 9, "grass", 0), ((67, 26, 69, 32), 9.6, "grass", 0), ((69, 26, 71, 34), 9.6, "grass", 0), ((69, 34, 71, 40), 9.4, "grass", 0),
    # -- 7. the dell (6): down and up again before the exit
    ((65, 41, 78, 48), 6, "grass", 1), ((68, 39, 73, 42), 8, "grass", 0), ((76, 40, 96, 45), 7.2, "grass", 0), ((87, 34, 96, 40), 8, "grass", 0), ((78, 44, 82, 49), 7, "grass", 0), ((64, 48, 80, 50), 6.6, "grass", 0),
    ((63, 41, 65, 48), 8.4, "grass", 0),
    # -- 8. exit clearing (8) and the way up to the Old Chateau (10, 12)
    ((71, 34, 87, 40), 8, "grass", 1), ((72, 33, 74, 34), 8, "grass", 1), ((74, 29, 78, 34), 8, "grass", 1), ((76, 32, 77, 34), 8, "grass", 0),
    ((78, 28, 84, 34), 9.4, "grass", 0), ((69, 16, 83, 25), 10, "aut", 1), ((78, 25, 84, 28), 10.6, "aut", 0), ((68, 25, 74, 28), 10.6, "aut", 0),
    ((66, 9, 85, 18), 12, "aut", 1), ((66, 18, 73, 20), 11, "aut", 0), ((76, 18, 84, 20), 11, "aut", 0), ((66, 8, 70, 15), 12, "aut", 0),
    # -- 9. south glade (6): the Cut shortcut, quiet and out of the way
    ((42, 78, 72, 84), 6, "mix", 1), ((66, 68, 84, 82), 6, "mix", 1), ((66, 68, 69, 71), 7.2, "mix", 0), ((58, 75, 66, 78), 7, "mix", 0),
    ((74, 72, 79, 76), 7.2, "mix", 0), ((54, 81, 59, 84), 5.4, "river", 0), ((52, 84, 60, 86), 5.4, "river", 0), ((82, 68, 84, 71), 7, "mix", 0),
]

# Flights and ramps: (x0, z0, x1, z1, axis, height at the low coordinate, height at the high one). Half a tile per tile.
STEPS = [
    (32, 70, 35, 74, "z", 8, 6), (32, 64, 36, 66, "x", 8, 6), (23, 57, 26, 59, "z", 9, 8), (30, 51, 32, 54, "x", 9, 10),
    (54, 48, 56, 50, "x", 10, 9), (56, 54, 59, 58, "z", 9, 7), (61, 66, 64, 70, "z", 7, 5), (50, 71, 54, 74, "x", 3, 5),
    (49, 41, 52, 45, "z", 6, 4), (46, 60, 50, 62, "z", 4, 3), (56, 33, 60, 36, "x", 6, 8), (65, 37, 68, 41, "z", 8, 6), (73, 40, 76, 44, "z", 8, 6),
    (74, 25, 77, 29, "z", 10, 8), (73, 18, 76, 22, "z", 12, 10), (66, 71, 68, 74, "x", 5, 6),
]
STONE_STEPS = {(74, 25), (73, 18)}
BRIDGE = (38, 48, 54, 50, 10)          # the planks: people walk over them and, seven tiles down, under them

TRAIL = [
    (28, 75, 30, 87), (29, 74, 35, 77), (32, 67, 35, 70), (24, 64, 32, 67), (30, 65, 32, 69), (23, 59, 26, 65), (23, 52, 26, 57), (24, 51, 30, 54), (32, 51, 38, 54), (37, 48, 39, 53),
    (56, 48, 59, 54), (56, 58, 59, 61), (58, 60, 63, 62), (61, 61, 64, 66), (60, 70, 64, 73), (54, 71, 62, 74),
    (46, 71, 50, 74), (47, 62, 50, 72), (47, 58, 49, 63), (43, 57, 47, 60), (43, 52, 46, 58), (43, 50, 49, 53), (48, 45, 51, 52),
    (42, 80, 50, 82), (48, 79, 56, 81), (54, 78, 68, 80), (66, 76, 70, 80), (68, 71, 70, 78),           # the quiet way, behind the Cut trees
    (49, 34, 52, 41), (50, 33, 56, 36), (60, 33, 66, 36), (65, 33, 68, 37), (65, 41, 68, 45), (66, 44, 76, 47),
    (73, 36, 76, 40), (75, 36, 87, 38), (74, 29, 76, 37), (73, 22, 76, 25), (74, 22, 77, 25), (73, 16, 76, 18),
]
GRASS_ROWS = []                          # filled in with the planting
SQUARE = [(70, 10, 79, 15)]              # ground under the Chateau keeps straight edges
SOLID = [(70, 10, 79, 15), (76, 33, 77, 34)]
WARPS = {(28, 86): 0x6F, (29, 86): 0x6F, (86, 36): 0x6C, (86, 37): 0x6C, (74, 15): 0x8069}
CHATEAU = (12, {147, 441})               # ground height under the two props of chunk 340

EVENTS = {   # (x, z), facing, movement; anything not listed keeps its place
    "BUG_CATCHER_JACK": (26, 78, "EAST", "LOOK_EAST"), "LASS_BRIANA": (31, 78, "WEST", "LOOK_WEST"),
    "BUG_CATCHER_DONALD": (28, 50, "SOUTH", "LOOK_SOUTH"), "BUG_CATCHER_PHILLIP": (28, 54, "NORTH", "LOOK_NORTH"),
    "PSYCHIC_KODY": (71, 42, "SOUTH", "LOOK_SOUTH"), "PSYCHIC_RACHAEL": (71, 47, "NORTH", "LOOK_NORTH"),
    "ITEM_ANTIDOTE": (19, 66, None, None), "ITEM_PARLYZ_HEAL": (18, 50, None, None), "ITEM_GREEN_SHARD": (38, 69, None, None),
    "ITEM_NET_BALL": (51, 81, None, None), "ITEM_POTION": (82, 78, None, None), "ITEM_ETHER": (81, 12, None, None),
    "MOSS_ROCK": (52, 47, None, None), "TRAINER_TIPS_SIGNPOST": (62, 59, None, None), "SIGNBOARD": (31, 82, None, None),
    "CUT_TREE_4": (41, 80, None, None), "CUT_TREE_5": (41, 81, None, None),
}
START, EXIT, DOOR = (28, 86), (86, 36), (74, 16)
CLIMB = 1.25                             # the engine refuses a bigger break in the ground


def tiles(x0, z0, x1, z1):
    return ((x, z) for z in range(z0, z1) for x in range(x0, x1))


class Land:
    W, H, SEA, RIVER, WATER, GRASSY, SQUARE = W, H, -99.0, POOL, {"river"}, {"grass", "mix", "aut"}, SQUARE

    def __init__(self, solids=()):
        self.h = [[(8.0,) * 4 for _ in range(W)] for _ in range(H)]          # corner heights: nw, ne, sw, se
        self.surf = [["grass"] * W for _ in range(H)]
        self.walk = [[False] * W for _ in range(H)]
        self.kind = [["flat"] * W for _ in range(H)]                          # flat / step
        for (x0, z0, x1, z1), h, s, walk in LAND:
            for x, z in tiles(x0, z0, x1, z1):
                self.h[z][x], self.surf[z][x], self.walk[z][x] = (float(h),) * 4, s, bool(walk)
        for x0, z0, x1, z1, axis, a, b in STEPS:
            for x, z in tiles(x0, z0, x1, z1):
                n, i = (x1 - x0, x - x0) if axis == "x" else (z1 - z0, z - z0)
                p, q = a + (b - a) * i / n, a + (b - a) * (i + 1) / n
                self.h[z][x] = (p, q, p, q) if axis == "x" else (p, p, q, q)
                self.surf[z][x], self.walk[z][x], self.kind[z][x] = "step", True, "step"
        x0, z0, x1, z1, h = BRIDGE
        self.deck = {t: float(h) for t in tiles(x0, z0, x1, z1)}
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
