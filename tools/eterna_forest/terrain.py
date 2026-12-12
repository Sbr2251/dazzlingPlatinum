"""Eterna Forest in absolute tiles. Heights are relative to the gate landings."""

import math
from collections import deque

SIZE = 96
CHUNKS = {338 + i: (i % 3, i // 3) for i in range(9)}
BLOCK = 0x8000
PERMS = {
    "grass": 0,
    "trail": 0,
    "brush": 2,
    "bridge": 0,
    "stairs": 0,
    "south": 0x6F,
    "east": 0x6C,
    "door": 0x8069,
}
# Three-tile-wide inclines, north landing at z, south landing four tiles below.
STAIRS = [(33, 59, 2), (22, 45, 4), (59, 45, 4), (54, 59, 2)]
# x bounds inclusive, z bounds inclusive, height
BRIDGES = [(42, 40, 51, 42, 4), (42, 80, 50, 81, 0)]
FALLS = [(44, 33, 48), (44, 49, 48), (44, 61, 48)]
WARPS = {(28, 86): "south", (29, 86): "south", (86, 36): "east", (86, 37): "east", (74, 15): "door"}
ROCKS = [
    (21, 63),
    (24, 65),
    (23, 66),
    (32, 62),
    (38, 62),
    (19, 61),
    (41, 50),
    (42, 50),
    (43, 50),
    (42, 55),
    (32, 50),
    (20, 45),
    (36, 43),
    (41, 36),
    (53, 45),
    (67, 52),
    (60, 63),
    (80, 63),
    (81, 49),
    (68, 29),
    (80, 25),
    (66, 79),
    (49, 61),
    (50, 61),
    (51, 61),
    (52, 61),
    (53, 62),
    (76, 33),
    (76, 32),
    (76, 31),
    (76, 30),
    (74, 46),
    (80, 58),
]
# Sculpted landmarks. Reserve footprints before carving encounters.
STUMPS = [
    (16, 52, 3),
    (37, 35, 3),
    (56, 36, 2),
    (61, 65, 3),
    (82, 51, 3),
    (20, 77, 2),
    (70, 83, 2),
    (68, 22, 2),
    (36, 52, 2),
    (52, 53, 2),
]
LOGS = [(24, 66), (27, 39), (63, 56), (75, 74), (77, 23), (33, 82)]
# Deliberately place paired trainers across the path, facing each other.
MOVES = {
    "BUG_CATCHER_JACK": (27, 74),
    "LASS_BRIANA": (31, 74),
    "BUG_CATCHER_PHILLIP": (29, 57),
    "BUG_CATCHER_DONALD": (29, 53),
    "PSYCHIC_LINDSEY": (57, 54),
    "PSYCHIC_ELIJAH": (62, 54),
    "PSYCHIC_KODY": (74, 56),
    "PSYCHIC_RACHAEL": (77, 56),
    "CUT_TREE_4": (41, 80),
    "CUT_TREE_5": (41, 81),
    "ITEM_PARLYZ_HEAL": (14, 41),
    "ITEM_GREEN_SHARD": (39, 55),
    "ITEM_NET_BALL": (53, 84),
    "ITEM_POTION": (82, 79),
    "TRAINER_TIPS_SIGNPOST": (72, 68),
}


def adjacent(pos):
    x, z = pos
    return ((x - 1, z), (x + 1, z), (x, z - 1), (x, z + 1))


def terrace(z):
    return 7 if z < 33 else 4 if z < 49 else 2 if z < 61 else 0


def layout():
    tiles = {}
    for z in range(SIZE):
        for x in range(SIZE):
            # Recessed divides keep the high trail separate from the exit.
            h = terrace(z) if x < 67 else 0
            if z < 27 and x >= 65:
                h = 0
            tiles[x, z] = ("forest", h)

    def rect(x0, z0, x1, z1, h, kind="grass", cut=0):
        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                if min(x - x0, x1 - x) + min(z - z0, z1 - z) >= cut:
                    tiles[x, z] = kind, h

    # The spring, plunge pools and lower oxbow are a continuous enclosed
    # ravine. No Surf bypass of the Cut shortcut or trainer lanes.
    for z in range(SIZE):
        width = 2.8 + 2.4 * max(0, math.cos((z - 36) * 0.42))
        center = 46 + 1.65 * math.sin((z - 33) * 0.27)
        if any(abs(z - fz) <= 1 for _, fz, _ in FALLS):
            center, width = 46, 2
        if 40 <= z <= 42 or 80 <= z <= 81:
            center, width = 46, 3
        if 58 <= z <= 63:
            center, width = 46, 2
        for x in range(round(center - width), round(center + width) + 1):
            tiles[x, z] = "river", terrace(z) - 0.5

    # South entrance, Moss Rock detour, west bank shortcut.
    rect(28, 80, 29, 86, 0, "trail")
    rect(20, 78, 35, 83, 0, cut=2)
    rect(13, 78, 23, 83, 0, cut=2)
    rect(26, 71, 32, 81, 0, cut=2)
    rect(14, 64, 36, 72, 0, cut=3)
    rect(30, 63, 40, 70, 0, cut=2)
    rect(34, 79, 39, 82, 0, cut=1)
    rect(38, 80, 41, 81, 0, "trail")
    # Fern ledges and the upper walk beside the headwaters.
    rect(15, 51, 40, 58, 2, cut=3)
    rect(19, 49, 26, 55, 2, cut=2)
    rect(39, 52, 41, 55, 2)
    rect(31, 54, 37, 59, 2, cut=1)
    rect(12, 36, 25, 44, 4, cut=3)
    rect(20, 35, 35, 45, 4, cut=3)
    rect(30, 33, 40, 43, 4, cut=2)
    rect(37, 39, 41, 43, 4, cut=1)
    # Return down the eastern bank, with a side path to the middle falls.
    rect(52, 35, 64, 44, 4, cut=3)
    rect(52, 40, 54, 42, 4)
    rect(57, 41, 63, 45, 4, cut=1)
    rect(51, 49, 66, 57, 2, cut=2)
    rect(50, 51, 51, 54, 2)
    rect(50, 55, 58, 59, 2, cut=1)
    rect(50, 58, 52, 60, 2)
    rect(49, 62, 52, 63, 0)
    rect(50, 64, 53, 67, 0)
    rect(51, 63, 59, 72, 0, cut=2)
    rect(58, 68, 70, 76, 0, cut=2)
    rect(56, 71, 62, 83, 0, cut=2)
    rect(51, 78, 59, 85, 0, cut=2)
    rect(51, 80, 52, 81, 0)
    rect(66, 65, 79, 73, 0, cut=3)
    rect(73, 68, 83, 80, 0, cut=3)
    rect(79, 76, 85, 82, 0, cut=2)
    # Wind back north through a narrow pass, then the scripted clearing.
    rect(73, 54, 78, 68, 0, cut=1)
    rect(69, 58, 75, 63, 0, cut=2)
    rect(72, 47, 84, 53, 0, cut=2)
    rect(72, 51, 78, 55, 0, cut=1)
    rect(69, 38, 75, 50, 0, cut=2)
    rect(68, 34, 85, 39, 0)
    # Chateau gate. Three Cut trees span all northbound lanes.
    rect(72, 33, 73, 33, 0)
    rect(74, 29, 75, 33, 0)
    rect(77, 29, 77, 33, 0)
    rect(72, 23, 78, 30, 0, cut=2)
    rect(69, 16, 80, 24, 0, cut=2)
    rect(67, 14, 70, 18, 0, cut=1)
    rect(79, 9, 83, 18, 0, cut=1)
    rect(70, 10, 78, 15, 0, "house")
    rect(73, 16, 75, 19, 0, "trail")

    # Grass ribbons hug the banks. Leave the trainer approaches unobstructed.
    for x0, z0, x1, z1 in [
        (14, 78, 19, 82),
        (22, 80, 26, 82),
        (26, 75, 30, 78),
        (14, 64, 21, 71),
        (20, 68, 27, 72),
        (33, 66, 39, 69),
        (16, 51, 22, 57),
        (25, 52, 28, 55),
        (31, 56, 37, 58),
        (38, 52, 40, 57),
        (13, 36, 19, 42),
        (21, 42, 28, 44),
        (31, 34, 36, 39),
        (37, 38, 40, 42),
        (53, 39, 57, 43),
        (61, 36, 64, 40),
        (50, 49, 56, 54),
        (54, 55, 58, 58),
        (62, 53, 66, 57),
        (49, 62, 51, 67),
        (50, 64, 54, 71),
        (56, 69, 62, 72),
        (58, 76, 61, 81),
        (52, 82, 55, 85),
        (63, 72, 68, 76),
        (70, 65, 74, 69),
        (78, 69, 83, 74),
        (75, 76, 81, 80),
        (69, 58, 74, 62),
        (76, 47, 80, 53),
        (69, 40, 73, 44),
        (71, 36, 76, 39),
        (72, 25, 75, 30),
        (70, 17, 72, 23),
        (76, 16, 82, 20),
        (79, 10, 82, 14),
    ]:
        for z in range(z0, z1 + 1):
            for x in range(x0, x1 + 1):
                k, h = tiles[x, z]
                if k == "grass" and (x not in (x0, x1) or (x + z * 3) % 5):
                    tiles[x, z] = "brush", h

    for x, z, h in STAIRS:
        for i in range(5):
            rect(x, z + i, x + 2, z + i, h - i * 0.5, "stairs" if 0 < i < 4 else "trail")
    for x, z, u, v, h in BRIDGES:
        rect(x, z, u, v, h, "bridge")
    for x, z, r in STUMPS:
        rect(x, z, x + r - 1, z + r - 1, tiles[x, z][1], "stump")
    for x, z in LOGS:
        rect(x, z, x + 1, z + 3, tiles[x, z][1], "log")
    rect(18, 51, 18, 51, 2, "forest")
    # Small wooded bluffs break sightlines without covering the trail.
    for a, b, c, d, h in [
        (17, 62, 24, 65, 1),
        (31, 69, 36, 71, 1),
        (18, 48, 20, 50, 3),
        (31, 40, 35, 42, 5),
        (53, 38, 56, 39, 5),
        (58, 51, 61, 52, 3),
        (62, 68, 66, 70, 1),
        (76, 60, 81, 62, 1),
        (77, 45, 81, 48, 1),
        (70, 75, 73, 78, 1),
        (23, 76, 25, 78, 1),
        (22, 35, 26, 37, 5),
    ]:
        rect(a, b, c, d, h, "grove", cut=1)
    for p in ROCKS:
        tiles[p] = "rock", tiles[p][1]
    for p, k in WARPS.items():
        tiles[p] = k, 0
    return tiles


def walk(grid, blocked, start=(28, 85)):
    dist = {start: 0}
    q = deque([start])
    while q:
        p = q.popleft()
        for n in adjacent(p):
            if n in blocked or n in dist or n not in grid:
                continue
            kind, h = grid[n]
            if PERMS.get(kind, BLOCK) & BLOCK or abs(grid[p][1] - h) > 0.5:
                continue
            dist[n] = dist[p] + 1
            q.append(n)
    return dist
