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
    "log_tunnel": 0,
    "south": 0x6F,
    "east": 0x6C,
    "door": 0x8069,
}
# Three-tile-wide inclines recessed cleanly into continuous cliff walls (east stair at (60, 56, 3) with enclosing east cliff!)
STAIRS = [(33, 57, 3), (22, 45, 6), (59, 45, 6), (60, 56, 3)]
# x bounds inclusive, z bounds inclusive, height
BRIDGES = [(42, 40, 51, 42, 6), (42, 80, 50, 81, 0)]
FALLS = [(44, 33, 48), (44, 49, 48), (44, 58, 48)]
WARPS = {(28, 86): "south", (29, 86): "south", (86, 36): "east", (86, 37): "east", (74, 15): "door"}
ROCKS = [
    (21, 63),
    (22, 65),
    (32, 62),
    (38, 62),
    (42, 50),
    (32, 51),
    (20, 45),
    (36, 43),
    (67, 52),
    (80, 63),
    (81, 49),
    (68, 29),
    (80, 25),
    (66, 79),
    (42, 59),
    (76, 33),
    (76, 31),
    (74, 46),
    (80, 58),
]
# Sculpted landmarks. Reserve footprints before carving encounters.
# Hero 3-tier stacked giant stump at (53, 61, 3) & mid stump at (35, 36, 3): >=1.5 tiles clean grass gap from north cliffs!
STUMPS = [
    (16, 52, 3),
    (35, 36, 3),
    (58, 36, 2),
    (53, 61, 3),
    (82, 51, 3),
    (20, 77, 2),
    (70, 83, 2),
    (68, 22, 2),
    (35, 52, 2),
    (53, 52, 2),
]
LOGS = [(24, 66), (27, 39), (63, 51), (75, 74), (76, 23), (32, 79)]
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
    # Towering 3-tile terraced canyon drops aligned cleanly with stair heads (z=33, z=49, z=58 -> ZERO recessed stair pits!)
    return 9 if z < 33 else 6 if z < 49 else 3 if z < 58 else 0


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
        if 55 <= z <= 60:
            center, width = 46, 2
        for x in range(round(center - width), round(center + width) + 1):
            tiles[x, z] = "river", terrace(z) - 0.5

    # South entrance, Moss Rock detour, west bank shortcut.
    rect(28, 80, 29, 86, 0, "trail")
    rect(20, 78, 35, 83, 0, cut=2)
    rect(13, 78, 23, 83, 0, cut=2)
    rect(26, 71, 32, 81, 0, cut=2)
    rect(14, 61, 36, 72, 0, cut=3)
    rect(30, 60, 40, 70, 0, cut=2)
    rect(34, 79, 39, 82, 0, cut=1)
    rect(38, 80, 41, 81, 0, "trail")
    # Fern ledges and the upper walk beside the headwaters (flush with z=58 cliff brow -> ZERO sunken stair pit!)
    rect(15, 51, 40, 57, 3, cut=3)
    rect(19, 49, 26, 55, 3, cut=2)
    rect(39, 52, 41, 55, 3)
    rect(31, 54, 37, 57, 3, cut=1)
    rect(12, 36, 25, 44, 6, cut=3)
    rect(20, 35, 35, 45, 6, cut=3)
    rect(30, 33, 40, 43, 6, cut=2)
    rect(37, 39, 41, 43, 6, cut=1)
    # Return down the eastern bank, with a side path to the middle falls.
    rect(52, 35, 64, 44, 6, cut=3)
    rect(52, 40, 54, 42, 6)
    rect(57, 41, 63, 45, 6, cut=1)
    rect(51, 49, 66, 57, 3, cut=2)
    rect(50, 51, 51, 54, 3)
    rect(50, 55, 58, 57, 3, cut=1)
    # Open lower terrace right up to the z=58 cliff base + east stair landing at x=60..62!
    rect(32, 64, 36, 67, 0)
    rect(59, 64, 64, 67, 0)
    rect(59, 55, 64, 57, 3)
    rect(21, 50, 25, 53, 3)
    rect(58, 50, 62, 53, 3)
    rect(49, 59, 52, 62, 0)
    rect(50, 59, 64, 72, 0, cut=2)
    rect(58, 63, 70, 76, 0, cut=2)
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

    # Smooth out ALL stray 1-tile river trenches/pits/wedges + match lower waterfall outflow channel width cleanly!
    for rx, rz, rh in [
        (38, 51, 3), (39, 51, 3), (40, 51, 3), (41, 51, 3), (42, 51, 3), (43, 51, 3),
        (41, 79, 0), (50, 58, 0), (43, 57, 3), (49, 57, 3),
    ]:
        if tiles.get((rx, rz), ("forest", 0))[0] == "river":
            tiles[rx, rz] = "grass" if rx != 43 or rz != 57 else "forest", rh
    tiles[49, 58] = "forest", 0
    # Clean unnotched stream channel in pool (REMOVE isolated 1x3 water trench at (42,52..54) & right foam pinch (49,51)!)
    for rx, rz in [
        (49, 51), (49, 52), (49, 53), (49, 54), (49, 55),
        (43, 52), (43, 53), (43, 54), (42, 52), (42, 53), (42, 54),
    ]:
        if tiles.get((rx, rz), ("forest", 0))[0] == "river":
            tiles[rx, rz] = "grass", 3
    # Smooth bridge abutment banks in mid + REMOVE 1-tile grass tooth behind left bridge railing ((42, 39) -> river!)
    for rz in (39, 43):
        for rx in (43, 44, 49, 50):
            if tiles.get((rx, rz), ("forest", 0))[0] != "river":
                tiles[rx, rz] = "river", terrace(rz) - 0.5
    for rx, rz in [(42, 37), (42, 38), (42, 39)]:
        if tiles.get((rx, rz), ("forest", 0))[0] != "river":
            tiles[rx, rz] = "river", terrace(rz) - 0.5
    # Smooth right & left riverbanks in falls & mid (REMOVE flat jutting 1-tile ledges at (49,60), (43,60) & (50,38..39)!)
    tiles[49, 68] = "river", terrace(68) - 0.5
    tiles[50, 68] = "grass", 0
    for rx, rz in [(43, 60), (43, 61), (42, 62)]:
        if tiles.get((rx, rz), ("forest", 0))[0] == "grass":
            tiles[rx, rz] = "river", terrace(rz) - 0.5
    for rx, rz in [(49, 59), (49, 60)]:
        if tiles.get((rx, rz), ("forest", 0))[0] == "river":
            tiles[rx, rz] = "grass", 0

    # Keep ITEM_GREEN_SHARD (39, 55) + boulder (50, 59) + hero stump & mid stump perimeters (incl. z=40 south of (35,36,3)!) clean of tall grass!
    for gx, gz in [(39, 55), (38, 55), (40, 55), (39, 54), (39, 56), (38, 56), (54, 65), (50, 59), (51, 59)] + [(gx, 65) for gx in range(52, 58)] + [(gx, gz) for gx in range(34, 40) for gz in range(34, 41)]:
        if (gx, gz) in tiles and tiles[gx, gz][0] == "brush":
            tiles[gx, gz] = "grass", tiles[gx, gz][1]
    # Remove any remaining 0-neighbor isolated singleton tall-grass tiles anywhere in the central clearings!
    for (tx, tz), (tk, th) in list(tiles.items()):
        if tk == "brush" and 30 <= tx <= 70 and 45 <= tz <= 75:
            if not any(tiles.get(q, ("forest", 0))[0] == "brush" for q in adjacent((tx, tz))):
                tiles[tx, tz] = "grass", th
    # Carve organic irregular edges into rectangular tall-grass blocks (stumps & crossing!)
    for gx, gz in [
        (52, 65), (53, 65), (53, 66), (54, 66), (54, 67), (55, 67), (55, 68),
        (58, 69), (62, 69), (29, 76), (32, 76), (29, 79),
    ]:
        if (gx, gz) in tiles and tiles[gx, gz][0] == "brush":
            tiles[gx, gz] = "grass", tiles[gx, gz][1]
    # Lush Terrace Woods framing tall-grass ribbon weaving between lower waterfall & hero 3-tier stump (53, 60)!
    for gx, gz in [(50, 62), (51, 62), (50, 63), (51, 63), (51, 64), (50, 64), (50, 65), (51, 65), (52, 65)]:
        if tiles.get((gx, gz), ("forest", 0))[0] == "grass":
            tiles[gx, gz] = "brush", 0
    for sx, sz, sr in STUMPS:
        span = sr + 1 if (sx, sz) == (53, 61) else sr
        for gx in range(sx - 1, sx + span + 1):
            for gz in range(sz - 1, sz + span + 1):
                if (gx, gz) in tiles and tiles[gx, gz][0] == "brush":
                    tiles[gx, gz] = "grass", tiles[gx, gz][1]
    # Clean 1-tile short-grass landing buffer at top & bottom of every staircase!
    for sx, sz, _ in STAIRS:
        for gx in range(sx - 1, sx + 4):
            for gz in (sz - 1, sz - 2, sz + 7):
                if (gx, gz) in tiles and tiles[gx, gz][0] == "brush":
                    tiles[gx, gz] = "grass", tiles[gx, gz][1]
    for (tx, tz), (tk, th) in list(tiles.items()):
        if tk == "brush" and any(tiles.get(q, ("forest", 0))[0] == "river" for q in adjacent((tx, tz))):
            tiles[tx, tz] = "grass", th
    for gx in (58, 59, 62, 63):
        if tiles.get((gx, 72), ("forest", 0))[0] == "brush":
            tiles[gx, 72] = "grass", tiles[gx, 72][1]

    # Open bare-grass ledges directly west & east of the middle waterfall/surf pool (z=50..57) so ZERO invisible walls block the bank!
    for gx in range(38, 44):
        for gz in range(50, 58):
            if tiles.get((gx, gz), ("forest", 0))[0] == "forest":
                tiles[gx, gz] = "grass", 3
    for gx in range(49, 51):
        for gz in range(50, 58):
            if tiles.get((gx, gz), ("forest", 0))[0] == "forest":
                tiles[gx, gz] = "grass", 3
    for x, z, h in STAIRS:
        for i in range(7):
            rect(x, z + i, x + 2, z + i, h - i * 0.5, "stairs" if 0 < i < 6 else "trail")
        for i in range(1, 5):
            for sx in (x - 1, x + 3):
                tk, th = tiles[sx, z + i]
                if tk in ("grass", "brush", "trail"):
                    tiles[sx, z + i] = "forest", th
    for x, z, u, v, h in BRIDGES:
        rect(x, z, u, v, h, "bridge")
    for x, z, r in STUMPS:
        span = r if (x, z) == (53, 61) else r - 1
        rect(x, z, x + span, z + span, tiles[x, z][1], "stump")
    # Walk-through hollow fallen logs: 3 tiles wide (solid left/right bark walls x & x+2, walkable center tunnel lane x+1!)
    for x, z in LOGS:
        lh = tiles[x + 1, z][1]
        rect(x, z, x, z + 3, lh, "log")
        rect(x + 1, z, x + 1, z + 3, lh, "log_tunnel")
        rect(x + 2, z, x + 2, z + 3, lh, "log")
        for ez in (z - 1, z + 4):
            if tiles.get((x + 1, ez), ("forest", lh))[0] == "forest":
                tiles[x + 1, ez] = "grass", lh
    rect(18, 51, 18, 51, 3, "forest")
    rect(15, 54, 15, 54, 3, "forest")
    # Keep ONLY clean natural upper cliff along z=56..57 + ENCLOSING EAST CANYON CLIFF (x=63..68, z=56..61, h=3)
    # framing the right side of the east staircase & hero stump cove (eliminates floating stair beside flat grass!)
    for gx in range(50, 74):
        for gz in range(56, 58):
            if tiles[gx, gz][0] in ("forest", "grass", "brush") and gx not in (60, 61, 62):
                tiles[gx, gz] = "forest", 3
    for gx in range(63, 69):
        for gz in range(58, 61):
            tiles[gx, gz] = "forest", 3
    for gx in range(58, 60):
        for gz in range(58, 60):
            tiles[gx, gz] = "forest", 3
    # Ensure east stair bottom landing (60..62, 62..64) & south clearing path stay cleanly walkable at h=0!
    for gx in range(59, 64):
        for gz in range(63, 65):
            if tiles[gx, gz][0] == "forest":
                tiles[gx, gz] = "grass", 0
    # Ensure (49, 57) east bank of lower waterfall crest is solid h=3 grass cliff cheek (walkable bank & seals right corner!)
    tiles[49, 57] = "grass", 3
    # Ensure mid bridge south water (43..49, 43) is cleanly open river so ALL bridge water pilings sit 100% inside water!
    for rx in range(43, 50):
        tiles[rx, 43] = "river", terrace(43) - 0.5
    # Lush enclosing tall-grass ribbons framing the east clearing of falls & stumps (ZERO barren flat lawn!)
    for gx, gz in [(59, 65), (60, 65), (61, 65), (62, 65), (63, 65), (60, 66), (61, 66), (62, 66), (63, 66), (64, 66), (63, 67), (64, 67)]:
        if tiles.get((gx, gz), ("forest", 0))[0] == "grass":
            tiles[gx, gz] = "brush", 0
    # Wooded bluffs matching 3-tile terrace steps (0 -> 3 -> 6)
    for a, b, c, d, h in [
        (17, 62, 24, 65, 1),
        (31, 69, 36, 71, 1),
        (18, 48, 20, 50, 4),
        (31, 40, 35, 42, 7),
        (76, 60, 81, 62, 1),
        (77, 45, 81, 48, 1),
        (70, 75, 73, 78, 1),
        (23, 76, 25, 78, 1),
        (22, 35, 26, 37, 7),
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
