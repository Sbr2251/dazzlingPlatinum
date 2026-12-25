"""Everything that stands on the land of vb_land.py: woods, rocks, water in motion, planting, rails and buildings.

place(land) decides where things go and which tiles they block; Dresser.draw(m, chunk) builds one chunk's share. Trees keep out
of the way of what you need to see: none is planted where it would hide ground you can walk on.
"""
from __future__ import annotations

import math
import random

import build_gen5 as G5
from vb_land import BENCHES, BRIDGE, FOOTPRINTS, GRASSY, H, OX, OZ, POOL, RIVER, SEA, W, WATER, EVENTS, tiles
from vb_mesh import noise, noise3

LAMPS = [  # x, z, on stone
    (8.4, 19.3, True), (12.4, 19.3, True), (16.6, 19.3, True), (24.6, 19.0, False), (26.4, 6.4, False), (74.6, 13.4, False),
    (82.6, 13.4, False), (94.6, 18.3, False), (106.4, 12.5, False), (103.4, 6.5, False), (120.5, 15.4, False),
]
BOULDERS = [  # x, z, size
    (4.6, 9.0, .9), (18.6, 8.6, .9), (23.0, 19.0, .8), (31.0, 16.6, .9), (24.6, 9.6, .8), (32.7, 9.6, .8), (32.6, 20.8, .9), (39.6, 20.6, .8),
    (55.6, 9.6, .9), (63.5, 17.5, .8), (60.5, 17.6, .7), (68.0, 12.4, .8), (72.4, 14.6, .9), (76.6, 22.3, .7), (89.4, 12.8, .9), (83.6, 10.6, .7),
    (78.5, 17.6, .8), (78.3, 18.6, 1.0), (78.6, 19.6, .7), (91.7, 14.3, .9), (96.6, 19.0, .9), (107.5, 19.0, .9), (115.4, 9.6, .9), (111.6, 16.4, .8),
    (120.4, 16.5, .7), (112.6, 3.6, .9), (101.4, 4.4, .8),
]
SEA_ROCKS = [  # x, z, size
    (1.4, 21.5, 1.1), (8.8, 23.6, 1.0), (20.5, 23.2, 1.1), (29.5, 22.6, 1.1), (33.0, 25.6, .9), (41.8, 27.2, 1.1), (57.5, 26.4, 1.2),
    (66.0, 25.4, 1.0), (75.2, 24.2, .8), (79.6, 23.5, .7), (83.7, 23.7, .8), (85.0, 24.2, .6), (90.2, 24.6, 1.0), (97.5, 26.6, 1.2), (105.5, 27.0, 1.0), (108.6, 27.8, .9), (119.6, 31.0, 1.1),
]
RIVER_ROCKS = [(52.6, 20.8, .9), (46.2, 21.9, .8)]
STACKS = [  # sea stacks: x, z, radius, height, turf on top
    (24.6, 25.2, 1.25, 3.1, True), (27.0, 26.6, .75, 1.7, False), (50.6, 28.8, 1.35, 2.8, True), (72.4, 27.6, 1.7, 3.7, True), (69.9, 28.6, .85, 1.9, False),
    (101.2, 28.9, 1.4, 3.0, True), (2.0, 26.0, 1.2, 2.2, False), (87.0, 28.0, .9, 1.7, False),
]
ACCENT_TREES = [  # x, z, autumn, size: single trees people pass, always north of the trail or against a wall
    (5.4, 9.4, 0, 1.05), (22.6, 9.6, 0, 1.1), (31.2, 10.0, 0, 1.05), (25.2, 6.2, 0, 1.0), (33.6, 10.4, 0, 1.0), (55.8, 10.6, 0, 1.0),
    (61.2, 18.4, 0, 1.05), (73.6, 12.6, 1, 1.1), (83.4, 11.6, 1, 1.05), (87.2, 11.6, 1, 1.15), (77.4, 20.7, 1, 1.05), (91.6, 8.0, 0, 1.0),
    (107.6, 21.0, 0, 1.1), (110.2, 18.8, 0, 1.0), (101.2, 4.0, 0, 1.0), (115.4, 4.6, 0, 1.1), (119.2, 15.0, 0, 1.0), (97.2, 16.0, 0, .95),
]
FENCES = [  # wood rails along drops people walk beside: x0, x1, z, height
    (100.4, 111.4, 10.62, 12.0), (24.4, 31.6, 18.62, 6.0), (100.4, 102.6, 14.62, 8.0), (56.4, 59.4, 20.6, 8.0), (72.4, 75.6, 10.9, 2.0),
]
RAILS = [(7.3, 12.5, 20.36, 5.0), (16.5, 21.7, 20.36, 5.0)]
FIREWOOD = [(83.0, 12.2), (101.4, 5.6)]


def ground(L, x, z):
    return L.level(max(0, min(W - 1, int(math.floor(x)))), max(0, min(H - 1, int(math.floor(z)))))


class Dresser:
    def __init__(self, land):
        self.L = land
        self.solid = set()
        self.trees = []
        self._fixed()
        self._woods()
        self._backdrop()
        self._planting()
        self._shrubs()

    def _block(self, x, z):
        self.solid.add((int(math.floor(x)), int(math.floor(z))))

    def _fixed(self):
        for x, z, _ in BOULDERS:
            self._block(x, z)
        for x, z, _ in LAMPS:
            self._block(x, z)
        for x, z, a, s in ACCENT_TREES:
            if self.hides(x, z, ground(self.L, x, z), 3.0 * s, trail_only=True):
                print("  skipped a tree that would hide the way:", x, z)
                continue
            self.trees.append((x, z, ground(self.L, x, z), s, bool(a)))
            self._block(x, z)
        for x, z in BENCHES:
            self._block(x, z)
            self._block(x + 1, z)
        for x, z in FIREWOOD:
            self._block(x, z)
        for x0, x1, z, _ in RAILS:
            for x in range(int(x0), int(math.ceil(x1))):
                self._block(x, z)
        x0, z0, x1, z1 = FOOTPRINTS["mill"]
        for t in tiles(x0, z0, x1, z1):
            self.solid.add(t)
        self.solid = {t for t in self.solid if self.L.surf[t[1]][t[0]] not in WATER}

    # -- woods ----------------------------------------------------------------------------------------------------------------
    def hides(self, x, z, h, top, trail_only=False):
        """Would something this tall stand between the camera and ground people use?"""
        L = self.L
        for dz in range(1, 9):
            for dx in (-1, 0, 1):
                a, b = int(math.floor(x)) + dx, int(math.floor(z)) - dz
                if not (0 <= a < W and 0 <= b < H) or not (L.walk[b][a] or L.kind[b][a] == "hop"):
                    continue
                reach = (h + top - L.level(a, b)) * .92
                if trail_only:
                    if dz < reach - .9 and dx == 0 and ((a, b) in L.trail or L.kind[b][a] == "step"):
                        return True
                elif dz < reach and ((a, b) in L.trail or dz < reach - 1.2 or L.kind[b][a] == "step"):
                    return True
        return False

    def _woods(self):
        L, rnd = self.L, random.Random(11)
        taken = [(t[0], t[1]) for t in self.trees]
        near_fall = lambda x, z: 41.5 < x < 55.5 and z < 13  # noqa: E731
        spots = []
        for i in range(-2, int(W / 1.55) + 2):
            for j in range(-9, int(H / 1.5) + 1):
                x = i * 1.55 + (.78 if j % 2 else 0) + rnd.uniform(-.34, .34)
                z = j * 1.5 + rnd.uniform(-.3, .3)
                spots.append((x, z))
        for x, z in spots:
            if 115 <= x < 118.6 and 14 < z < 23:
                continue                                  # keep the way to the gate open to view
            if not -.5 < x < W + .3:
                continue
            if z < -.6:
                if -6.9 < z < -5.4:
                    continue
                if not (3.6 < x) or 43.2 < x < 49.8 or z < (-14 if x > 84 else -4.6):
                    continue
                self.trees.append((x, z, skirt(x) + (2.2 if z < -6.4 else 0), 1.08 + .24 * noise(x * .5, z * .5, 47) + rnd.uniform(-.1, .16), False))
                continue
            a, b = int(math.floor(x)), int(math.floor(z))
            if not (0 <= a < W and 0 <= b < H) or L.walk[b][a] or L.kind[b][a] != "flat" or L.surf[b][a] not in GRASSY:
                continue
            if any(x0 - .6 <= x < x1 + .6 and z0 - .8 <= z < z1 + .6 for x0, z0, x1, z1 in FOOTPRINTS.values()) or near_fall(x, z):
                continue
            h = L.level(a, b)
            if h < 3.3 and L.surf[b][a] == "grass" or h < 1.9:
                continue
            clear = True
            for dx, dz in ((.62, 0), (-.62, 0), (0, .72), (0, -.45)):
                p, q = int(math.floor(x + dx)), int(math.floor(z + dz))
                if not (0 <= p < W and 0 <= q < H) or abs(L.level(p, q) - h) > .3:
                    clear = clear and not (0 <= p < W and 0 <= q < H)
            if not clear or any(math.dist((x, z), t) < 1.5 for t in taken):
                continue
            size = 1.0 + .16 * noise(x * .7, z * .7, 40) + rnd.uniform(-.04, .08)
            if self.hides(x, z, h, 3.0 * size) or noise(x * .22, z * .3, 41) < -.52:
                continue
            aut = L.surf[b][a] == "aut" or L.surf[b][a] == "mix" and noise(x * .5, z * .5, 42) > -.05
            self.trees.append((x, z, h, size, aut))
            taken.append((x, z))

    def _backdrop(self):
        """A close row of trees along the far edge of the bluff, so nothing beyond the map shows between them."""
        rnd = random.Random(3)
        x = 77.0
        while x < 129:
            self.trees.append((x, -13.7 + rnd.uniform(-.7, .5), skirt(x) + 2.2, rnd.uniform(.95, 1.45), False))
            x += rnd.uniform(.95, 1.5)
        x = 77.6
        while x < 128.5:                              # taller ones behind, against the sky
            self.trees.append((x, -14.75, skirt(x) + 4.0, rnd.uniform(1.25, 1.42), False))
            x += 1.7

        z = -5.0
        while z < 27:                                 # and along the east edge, over the town's flower fields
            a = min(31, max(0, int(z)))
            if not 13.4 < z < 24.4:
                self.trees.append((127.0 + rnd.uniform(-.25, .25), z, skirt(127) if z < 0 else self.L.level(127, a), rnd.uniform(1.05, 1.3), False))
            z += rnd.uniform(1.25, 1.7)

    def _shrubs(self):
        """Low bushes on ground nobody walks on: ledges, terraces and the feet of walls."""
        L, rnd = self.L, random.Random(23)
        self.shrubs = []
        for x, z in tiles(0, 0, W, H):
            if L.walk[z][x] and (x, z) not in self.solid or L.surf[z][x] not in GRASSY or L.kind[z][x] != "flat":
                continue
            if any(x0 <= x < x1 and z0 <= z < z1 for x0, z0, x1, z1 in FOOTPRINTS.values()):
                continue
            px, pz = x + rnd.uniform(.22, .78), z + rnd.uniform(.3, .7)
            if noise(x * .34, z * .5, 50) < .12 or rnd.random() < .22 or not self.level_around(px, pz, .3):
                continue
            taken = [(t[0], t[1], 1.25) for t in self.trees] + [(b[0], b[1], .95) for b in BOULDERS] + [(b[0], b[1], .8) for b in LAMPS] + [(b[0], b[1], .85) for b in self.shrubs]
            if any(abs(px - a) < r and abs(pz - b) < r for a, b, r in taken):
                continue
            aut = L.surf[z][x] == "aut" or L.surf[z][x] == "mix" and rnd.random() < .5
            self.shrubs.append((px, pz, L.level(x, z), rnd.uniform(.34, .74), aut))

        self.shrubs = [t for t in self.shrubs if not (t[0] >= 124 and 13 < t[1] < 25)]
        self.trees = [t for t in self.trees if not (t[0] >= 124 and 12 < t[1] < 26)]   # the gatehouse's town front stands clear

    # -- planting -------------------------------------------------------------------------------------------------------------
    def _planting(self):
        L, rnd = self.L, random.Random(5)
        self.flowers, self.tufts, self.leaves, self.mushrooms = [], [], [], []
        people = {(x, z) for x, z, *_ in EVENTS.values()}
        beds = [  # gathered against something, never strewn over open lawn: x, z, reach, colours
            (9.5, 14.2, 1.7, "mix gold"), (16.2, 13.6, 1.8, "blue mix"), (20.6, 19.0, 1.5, "gold mix"), (30.6, 13.5, 1.9, "pink mix"), (25.0, 11.5, 1.5, "blue mix"),
            (31.0, 17.6, 1.3, "gold"), (33.8, 18.5, 2.0, "mix pink"), (39.6, 11.5, 1.2, "blue mix"), (34.5, 21.2, 1.6, "gold mix"), (57.6, 9.8, 1.8, "mix blue"),
            (62.6, 19.0, 1.7, "gold mix"), (66.0, 21.0, 1.4, "pink"), (109.0, 19.4, 1.7, "mix blue"), (108.6, 22.0, 1.3, "gold mix"), (83.6, 20.4, 1.2, "gold mix"), (74.6, 13.8, 1.3, "gold pink"), (77.0, 19.6, 1.3, "pink mix"), (82.6, 18.6, 1.6, "gold mix"), (81.8, 14.0, 1.0, "pink"), (74.6, 12.4, 1.3, "gold pink"), (78.9, 18.0, 1.2, "pink mix"), (83.0, 12.0, 1.3, "gold"),
            (78.0, 18.0, 1.2, "gold"), (94.6, 21.0, 1.2, "gold mix"), (102.0, 15.8, 1.3, "pink mix"), (106.6, 17.4, 1.4, "blue mix"), (101.6, 5.6, 1.9, "gold mix"),
            (111.6, 8.0, 1.6, "pink mix"), (114.8, 8.6, 1.4, "blue"), (113.6, 15.6, 1.8, "gold mix"), (119.6, 21.8, 1.8, "mix pink"), (119.0, 16.6, 1.2, "blue mix"),
            (93.5, 9.0, 2.0, "mix blue"), (106.0, 12.2, 1.3, "gold"), (23.0, 11.5, 1.6, "gold"), (6.8, 12.6, 1.8, "blue mix"), (38.4, 5.4, 1.4, "mix"),
        ]
        for bx, bz, r, cols in beds:
            cols, r = cols.split(), r * .84
            for x, z in tiles(int(bx - r - 1), int(bz - r - 1), int(bx + r + 2), int(bz + r + 2)):
                if not (0 <= x < W and 0 <= z < H) or not self.lawn(x, z) or (x, z) in people:
                    continue
                d = math.dist((x + .5, z + .5), (bx, bz)) + .8 * noise(x * .9, z * .9, 60)
                if d < r * (.62 + .5 * noise(x * .7 + 9, z * .7, 61) + .25) and all((x, z) != f[:2] for f in self.flowers):
                    self.flowers.append((x, z, "vb_fl_" + cols[int(d * 2 + x) % len(cols)], rnd.randrange(4)))
        for x, z in tiles(116, 2, 128, 28):              # Floaroma's flowers drift in over the last of the bluff
            if self.lawn(x, z) and (x, z) not in people and all((x, z) != f[:2] for f in self.flowers):
                if noise(x * .55, z * .55, 65) * .5 + .5 < (x - 115) / 12 * 1.05:
                    self.flowers.append((x, z, ("vb_fl_blue", "vb_fl_pink", "vb_fl_mix", "vb_fl_mix")[int((noise(x * .3, z * .3, 66) + 1) * 2) % 4], rnd.randrange(4)))
        used = {f[:2] for f in self.flowers}
        for x, z in tiles(0, 0, W, H):
            if L.surf[z][x] not in GRASSY or L.kind[z][x] != "flat" or (x, z) in L.trail or (x, z) in L.grass or (x, z) in used:
                continue
            n = noise(x * .8, z * .8, 70)
            if n > .30 or rnd.random() < .07:
                self.tufts.append((x + rnd.uniform(.3, .7), z + rnd.uniform(.3, .7), rnd.uniform(.7, 1.05), rnd.randrange(2)))
        for x, z in sorted(L.trail):                      # the trail is worn, not paved: grass comes up along its edges
            side = [(a, b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)) if (x + a, z + b) not in L.trail and 0 <= x + a < W and L.surf[z + b][x + a] in GRASSY and
                    abs(L.level(x + a, z + b) - L.level(x, z)) < .05]
            if side and L.kind[z][x] == "flat" and rnd.random() < .55:
                a, b = side[0]
                self.tufts.append((x + .5 + a * .22 + rnd.uniform(-.2, .2) * (a == 0), z + .5 + b * .22 + rnd.uniform(-.2, .2) * (b == 0), rnd.uniform(.5, .8), rnd.randrange(2)))
        for x, z, h, s, aut in self.trees:
            if aut and z > 0:
                for _ in range(4):
                    a, b = x + rnd.uniform(-1.9, 1.9), z + rnd.uniform(-.6, 2.6)
                    if 0 <= a < W and 0 <= b < H and abs(ground(L, a, b) - h) < .05 and self.level_around(a, b, .55):
                        self.leaves.append((a, b, h, rnd.uniform(.8, 1.15), rnd.randrange(4)))
        for x, z in ((31.4, 12.6), (6.3, 14.6), (33.3, 16.4), (56.6, 19.8), (72.7, 16.2), (107.2, 15.9), (100.5, 19.4)):
            self.mushrooms.append((x, z))
            self._block(x, z)

    def lawn(self, x, z):
        L = self.L
        return L.surf[z][x] in GRASSY and L.kind[z][x] == "flat" and (x, z) not in L.trail and (x, z) not in L.grass and (x, z) not in self.solid

    def level_around(self, x, z, r):
        h = ground(self.L, x, z)
        return all(0 <= x + dx < W and 0 <= z + dz < H and abs(ground(self.L, x + dx, z + dz) - h) < .05 and
                   self.L.kind[int(z + dz)][int(x + dx)] == "flat" for dx in (-r, r) for dz in (-r, r))

    # -- drawing --------------------------------------------------------------------------------------------------------------
    def draw(self, m, mid, cx0):
        L = self.L
        mine = lambda x: cx0 <= x < cx0 + 32  # noqa: E731
        rnd = random.Random(mid)
        for x, z, h, s, aut in sorted(self.trees, key=lambda t: t[1]):
            if mine(x) or cx0 == 0 and x < 0 or cx0 == 96 and x >= 128:
                tree(m, x - cx0, z, h, s, aut, noise(x * 1.7, z * 1.7, 80) > 0, pine=not aut and noise(x * .28, z * .28, 44) + min(.16, (h - 8.5) * .16) + .4 * noise(x * 2.1, z * 2.1, 45) > .12)
        for x, z, h, s, aut in sorted(self.shrubs, key=lambda t: t[1]):
            if mine(x):
                lx = x - cx0
                m.flat("vb_root", lx - s * 1.05, z - s * .7, lx + s * 1.05, z + s, h + .03)
                for r, y, mat, tilt in ((1.0, .42, "vb_maple_lo" if aut else "vb_oak", .28), (.74, .78, "vb_maple_mid" if aut else "vb_crown", .34)):
                    a, b = r * s, h + y * s
                    m.quad(mat, (lx - a, b + a * tilt, z - a * .6), (lx - a, b - a * tilt, z + a * .6), (lx + a, b - a * tilt, z + a * .6), (lx + a, b + a * tilt, z - a * .6),
                           [(0, 0), (0, 1), (1, 1), (1, 0)])
        for x, z, s in BOULDERS:
            if mine(x):
                G5.stamp_boulder(m, x - cx0, z, ground(L, x, z), s, int(x), int(z))
        for x, z, s in SEA_ROCKS + RIVER_ROCKS:
            if mine(x):
                G5.stamp_boulder(m, x - cx0, z, RIVER if (x, z, s) in RIVER_ROCKS else SEA, s, int(x) * 3, int(z), on_water=True)
        for x, z, r, h, turf in STACKS:
            if mine(x):
                stack(m, x - cx0, z, r, h, turf, int(x))
        for x, z, stone in LAMPS:
            if mine(x):
                G5.stamp_harbor_lamp(m, x - cx0, z, ground(L, x, z), on_stone=stone, warm_base=not stone)
        for x, z in BENCHES:
            if mine(x):
                G5.stamp_bench(m, x + 1 - cx0, z + .5, ground(L, x, z))
        for x, z in FIREWOOD:
            if mine(x):
                G5.stamp_firewood(m, x - cx0, z, ground(L, x, z))
        for x, z in self.mushrooms:
            if mine(x):
                G5.stamp_mushrooms(m, x - cx0, z, ground(L, x, z), .8)
        for x0, x1, z, h in RAILS:
            if mine(x0):
                balustrade(m, x0 - cx0, x1 - cx0, z, h)
        for x0, x1, z, h in FENCES:
            if mine(x0):
                G5.stamp_wood_fence(m, x0 - cx0, x1 - cx0, z, h)
        spin = [(0, 0, 1, 1), (1, 0, 0, 1), (0, 1, 1, 0), (1, 1, 0, 0)]
        for x, z, mat, r in self.flowers:
            if mine(x):
                m.flat(mat, x - cx0 - .02, z - .02, x - cx0 + 1.02, z + 1.02, L.level(x, z) + .034, spin[r])
        for x, z, s, r in self.tufts:
            if mine(x):
                m.flat("vb_leaf", x - cx0 - s / 2, z - s / 2, x - cx0 + s / 2, z + s / 2, ground(L, x, z) + .018, spin[r])
        for x, z, h, s, r in self.leaves:
            if mine(x):
                m.flat("vb_leaf_sc", x - cx0 - s / 2, z - s / 2, x - cx0 + s / 2, z + s / 2, h + .026, spin[r])
        for x, z in sorted(L.grass):
            if mine(x):
                aut = L.surf[z][x] == "aut"
                h = L.level(x, z)
                m.flat("vb_brush_aut" if aut else "vb_brush", x - cx0, z, x - cx0 + 1, z + 1, h + .03, (0, 0, 1, 1))
                m.flat("vb_tips_aut" if aut else "vb_tips", x - cx0, z, x - cx0 + 1, z + 1, h + .16, (0, 0, 1, 1))
        landmarks(m, mid)


def tree(m, x, z, h, s, autumn, sun, pine=False):
    """The shared tree with only the trunk faces the camera can see."""
    m.flat("vb_root", x - s * .95, z - s * .85, x + s * .95, z + s * .95, h + .03)
    if pine:
        s *= 1.06
        m.quad("vb_trunk", (x - .2 * s, h + .9 * s, z + .16), (x - .26 * s, h, z + .24), (x + .26 * s, h, z + .24), (x + .2 * s, h + .9 * s, z + .16), [(0, 0), (0, 1), (.5, 1), (.5, 0)])
        for rad, y, mat, tilt in ((1.12, .85, "vb_pine", .30), (.94, 1.5, "vb_pine", .34), (.74, 2.12, "vb_pine", .38), (.52, 2.75, "vb_pine_top", .40)):
            a, b = rad * s, y * s + h
            m.quad(mat, (x - a, b + a * tilt, z - a * .7), (x - a, b - a * tilt, z + a * .7), (x + a, b - a * tilt, z + a * .7), (x + a, b + a * tilt, z - a * .7),
                   [(0, 0), (0, 1), (1, 1), (1, 0)])
        return
    r = lambda k, a, y: (x + math.sin(a) * k * s, h + y, z + math.cos(a) * k * s)  # noqa: E731
    for a in (-1.15, 0.0):
        b = a + 1.15
        m.quad("vb_trunk", r(.36, a, 0), r(.36, b, 0), r(.13, b, 1.16 * s), r(.13, a, 1.16 * s), [(0, 1), (.5, 1), (.5, 0), (0, 0)])
    mats = ("vb_maple_lo", "vb_maple_mid", "vb_maple_hi") if autumn else ("vb_oak", "vb_crown", "vb_sun")
    for rad, y, mat, tilt in ((1.14, .92, mats[0], .20), (1.02, 1.56, mats[1], .26), (.86, 2.22, mats[2] if sun else mats[1], .32)):
        a, b = rad * s, y * s + h
        m.quad(mat, (x - a, b + a * tilt, z - a * .65), (x - a, b - a * tilt, z + a * .65), (x + a, b - a * tilt, z + a * .65), (x + a, b + a * tilt, z - a * .65),
               [(0, 0), (0, 1), (1, 1), (1, 0)])


def balustrade(m, x0, x1, z, h):
    """A stone rail that stands up: plinth, balusters with daylight between them, and a coping."""
    m.box("sp_wall_a", x0, h, z - .15, x1, h + .16, z + .15, 2.0, .15)
    m.box("vb_cobble", x0, h + .74, z - .17, x1, h + .90, z + .17, 2.0, .2)
    n = round((x1 - x0) / .42)
    for i in range(n):
        x = x0 + (i + .5) * (x1 - x0) / n
        m.box("vb_cobble", x - .075, h + .16, z - .07, x + .075, h + .74, z + .07, .1, .3)
    k = max(1, round((x1 - x0) / 2.6))
    for i in range(k + 1):
        x = x0 + (x1 - x0) * i / k
        m.box("vb_cobble", x - .21, h, z - .21, x + .21, h + 1.06, z + .21, .3, .6)
        m.box("vb_cobble", x - .26, h + 1.06, z - .26, x + .26, h + 1.16, z + .26, .3, .3)


def skirt(x):
    """Height of the bluff where it runs on past the north edge of the map."""
    return 11.6 if x < 84 else 10.4 if x < 97 else 9.4 if x < 117 else 8.6


def stack(m, x, z, r, h, turf, seed):
    n = 11
    ring = lambda f, y: [(x + math.sin(2 * math.pi * i / n) * r * f * (1 + .2 * noise(i % n * .9, seed, 90) + .1 * noise(i % n * 1.7, y * 2 + seed, 91)), SEA + y,  # noqa: E731
                          z + math.cos(2 * math.pi * i / n) * r * f * .86 * (1 + .2 * noise(i % n * .9, seed, 90) + .1 * noise(i % n * 1.7, y * 2 + seed, 91))) for i in range(n + 1)]
    levels = [(1.16, -.15), (1.02, h * .22), (.92, h * .5), (.86, h * .78), (.78, h)]
    rings = [ring(f, y) for f, y in levels]
    for (p, (_, y0)), (q, (_, y1)) in zip(zip(rings, levels), list(zip(rings, levels))[1:]):
        for i in range(n):
            out = (math.sin(2 * math.pi * (i + .5) / n), math.cos(2 * math.pi * (i + .5) / n))
            u = [k * 4 / n * .25 * 2 for k in (i, i + 1)]
            m.rock("vb_rock", [q[i], p[i], p[i + 1], q[i + 1]], [(u[0], -y1 * .5), (u[0], -y0 * .5), (u[1], -y0 * .5), (u[1], -y1 * .5)], out=out)
    top = rings[-1]
    c = (x, SEA + h + .06, z)
    for i in range(n):
        if turf:
            m.tri("vb_sod", c, top[i], top[i + 1], [(.1, .1), (top[i][0] * .25, top[i][2] * .25), (top[i + 1][0] * .25, top[i + 1][2] * .25)])
            o = [(x + (p[0] - x) * 1.12, p[1] - .38, z + (p[2] - z) * 1.12) for p in (top[i], top[i + 1])]
            m.up("vb_lip", [top[i], o[0], o[1], top[i + 1]], [(i * .09, .4), (i * .09, .98), (i * .09 + .09, .98), (i * .09 + .09, .4)])
        else:
            m.tri("vb_rock", c, top[i], top[i + 1], [(q[0] * .25, q[2] * .5) for q in (c, top[i], top[i + 1])])
    m.flat("vb_ripple", x - r * 1.55, z - r * 1.35, x + r * 1.55, z + r * 1.5, SEA + .03)
    if turf and r > 1.3:
        G5.stamp_tree(m, x - .1, z - .1, SEA + h + .05, .82, sun=True)


def falls(m, x0, x1, z, high, low, reach=1.15, foam=True, bow=.0, head=-.75):
    """A sheet of water from high to low, breaking over the brink at z. bow curves the brink back in the middle, like a horseshoe, or forward when negative."""
    prof = [(head, high + .07, 0.0), (.12, high + .09, .10), (.36, high - .24, .22), (.52, high - .9, .36), (.44 * reach + .22, high - .9 - (high - low - .9) * .3, .5), (reach * .75, (high + low) / 2 - .6, .68), (reach * .9, low + (high - low) * .16, .86), (reach, low + .02, 1.0)]
    n = max(2, round((x1 - x0) / 1.0))
    back = lambda t: bow * (1 - (2 * t - 1) ** 2)  # noqa: E731
    wide = lambda side, v: (x1 - x0) * .5 - .34 * (1 - v) ** 2 + .16 * noise(v * 4.3, x0 * 1.7 + side * 9 + z, 95) * min(1, v * 4)  # noqa: E731
    across = lambda s, v: (x0 + x1) / 2 + (2 * s - 1) * wide(s > .5, v)  # noqa: E731
    for k in range(n):
        s, t = k / n, (k + 1) / n
        ua, ub = .06 + .88 * s if n < 4 else s, .06 + .88 * t if n < 4 else t
        for (d0, y0, v0), (d1, y1, v1) in zip(prof, prof[1:]):
            a, b, c, d = across(s, v0), across(t, v0), across(s, v1), across(t, v1)
            m.quad("vb_falls", (a, y0, z + d0 - back(s)), (c, y1, z + d1 - back(s)), (d, y1, z + d1 - back(t)), (b, y0, z + d0 - back(t)), [(ua, v0), (ua, v1), (ub, v1), (ub, v0)])
        if foam:
            f = (x1 - x0) / 4
            a, b, p, q = across(s, 1), across(t, 1), z + reach - back(s), z + reach - back(t)
            m.quad("vb_foam", (a, low + .85, p - .02), (a, low + .03, p + .5), (b, low + .03, q + .5), (b, low + .85, q - .02), [(s * f, 0), (s * f, 1), (t * f, 1), (t * f, 0)])
    if foam:
        m.flat("vb_eddy", x0 - .3, z + reach - .3, x1 + .3, z + reach + (1.5 if low > RIVER + 1 else 2.2), low + .03)


def mill(m, x, z, y, s=1.0):
    """The windmill at the top of the hill: a stone tower with a gallery, a turning cap and four sails."""
    m.flat("vb_root", x - 3.0 * s, z - 2.5 * s, x + 3.0 * s, z + 3.0 * s, y + .03)
    m.solid(x, z, y - .3, [(2.10 * s, 0), (2.02 * s, .3), (1.90 * s, 1.25 * s)], "vb_rock", "vb_sandstone", n=12)
    m.solid(x, z, y + .9 * s, [(1.80 * s, 0), (1.62 * s, 1.3 * s), (1.40 * s, 2.7 * s), (1.26 * s, 3.7 * s)], "vb_plaster", "vb_plaster", n=12)
    m.solid(x, z, y + 1.86 * s, [(1.95 * s, 0), (2.42 * s, .10 * s), (2.42 * s, .24 * s)], "vb_bark", "vb_plank", n=12)      # gallery
    for i in range(12):
        a = 2 * math.pi * (i + .5) / 12
        px, pz = x + math.sin(a) * 2.32 * s, z + math.cos(a) * 2.32 * s
        m.box("vb_bark", px - .06, y + 2.1 * s, pz - .06, px + .06, y + 2.72 * s, pz + .06, .1, .3)
        b = 2 * math.pi * (i + 1.5) / 12
        qx, qz = x + math.sin(b) * 2.32 * s, z + math.cos(b) * 2.32 * s
        for yy in (2.36, 2.64):
            m.quad("vb_plank", (px, y + (yy + .08) * s, pz), (px, y + yy * s, pz), (qx, y + yy * s, qz), (qx, y + (yy + .08) * s, qz), [(0, 0), (0, .1), (.5, .1), (.5, 0)])
            m.quad("vb_plank", (qx, y + (yy + .08) * s, qz), (qx, y + yy * s, qz), (px, y + yy * s, pz), (px, y + (yy + .08) * s, pz), [(0, 0), (0, .1), (.5, .1), (.5, 0)])
    zf = z + 1.98 * s
    m.box("vb_sandstone", x - .72 * s, y, zf - .35, x + .72 * s, y + 1.62 * s, zf + .10, .6, .7)
    m.box("vb_bark", x - .52 * s, y + .02, zf - .2, x + .52 * s, y + 1.44 * s, zf + .16, .3, .5)
    m.box("vb_plank", x - .40 * s, y + .05, zf, x + .40 * s, y + 1.30 * s, zf + .20, .4, .5)
    for wx, wy in ((-.86, 2.95), (.86, 2.95), (0, 3.55)):
        d = 1.52 if wx else 1.42
        zz = z + math.sqrt(max(.2, (d * s) ** 2 - (wx * s) ** 2))
        m.box("vb_lamp", x + (wx - .2) * s, y + wy * s, zz - .3, x + (wx + .2) * s, y + (wy + .52) * s, zz + .07, 1, 1)
    m.solid(x, z, y + 4.5 * s, [(1.42 * s, 0), (1.42 * s, .16 * s)], "vb_bark", "vb_plank", n=12)
    m.solid(x, z, y + 4.62 * s, [(1.52 * s, 0), (1.22 * s, .55 * s), (.72 * s, 1.05 * s), (.10 * s, 1.36 * s)], "vb_roof", "vb_roof", n=12)
    m.box("vb_bark", x - .05, y + 5.9 * s, z - .05, x + .05, y + 6.3 * s, z + .05, .1, .3)
    hy, hz, r = y + 4.36 * s, z + 2.0 * s, 3.05 * s
    m.box("vb_bark", x - .17 * s, hy - .17 * s, z + 1.0 * s, x + .17 * s, hy + .17 * s, hz + .02, .3, .3)
    t = .16
    m.quad("vb_rotor", (x - r, hy + r, hz - r * t), (x - r, hy - r, hz + r * t), (x + r, hy - r, hz + r * t), (x + r, hy + r, hz - r * t), [(0, 0), (0, 1), (1, 1), (1, 0)])


def gate_arch(m, x, z0, z1, y):
    """A stone arch across the trail: it says where the way out is before the building does."""
    for z in (z0, z1):
        m.flat("vb_root", x - .6, z - .55, x + .6, z + .6, y + .03)
        m.box("sp_wall_a", x - .36, y, z - .32, x + .36, y + .5, z + .32, .5, .4)
        m.box("vb_sandstone", x - .27, y + .5, z - .25, x + .27, y + 2.15, z + .25, .4, 1.0)
        m.box("vb_sandstone", x - .36, y + 2.15, z - .33, x + .36, y + 2.32, z + .33, .4, .2)
        m.box("vb_lamp", x - .2, y + 2.62, z - .2, x + .2, y + 3.04, z + .2, 1, 1)
        m.box("vb_bark", x - .27, y + 3.04, z - .27, x + .27, y + 3.14, z + .27, .3, .2)
    m.box("vb_bark", x - .2, y + 2.32, z0 - .5, x + .2, y + 2.62, z1 + .5, .3, 1.6)


def town_gate(m):
    """The gatehouse's east end, carried through the cliff to Floaroma's lawn.

    Chunk-local tiles, so x 32 is the town boundary and the lawn beyond it is drawn at y 4, a tile
    below the gate plateau. The same plaster, sandstone and roof run straight on from the building
    the Bluffs see; the arched doorway at z 19 is where the town's warp tiles (658, 659) lead.
    """
    x0, x1, z0, z1, zc = 28.8, 32.0, 15.6, 22.2, 18.9
    m.box("vb_sandstone", x0, 3.86, z0 - .06, x1 + .06, 5.42, z1 + .06, 2.5, .8)      # stone ground storey takes up the fall
    m.box("vb_plaster", x0, 5.40, z0, x1, 7.38, z1, 2.5, 1.0)
    m.box("vb_sandstone", x0 - .04, 5.34, z0 - .10, x1 + .10, 5.50, z1 + .10, 2.5, .2)  # string course
    for qz in (z0, z1):                                                                # east corner quoins, as at the west end
        m.box("vb_sandstone", x1 - .24, 3.86, qz - .24, x1 + .24, 7.42, qz + .24, .4, 1.6)
    for z, top in ((15.15, 6.55), (22.65, 6.15)):                                      # retaining wings where the cliff meets the walls
        m.box("vb_sandstone", 31.55, 3.86, z - .45, 32.18, top, z + .45, .5, 1.2)
        m.box("vb_sandstone", 31.48, top, z - .52, 32.25, top + .14, z + .52, .5, .2)
    # the doorway: a dark arched opening in a projecting sandstone surround, with worn steps to the lawn
    d = 19.0
    m.box("vb_sandstone", x1 - .04, 3.96, d - 1.62, x1 + .20, 6.42, d - 1.30, .25, 1.2)
    m.box("vb_sandstone", x1 - .04, 3.96, d + 1.30, x1 + .20, 6.42, d + 1.62, .25, 1.2)
    m.box("vb_sandstone", x1 - .04, 6.14, d - 1.66, x1 + .22, 6.46, d + 1.66, 1.0, .25)
    m.box("vb_sandstone", x1 - .04, 6.08, d - .30, x1 + .27, 6.52, d + .30, .3, .3)     # keystone
    m.quad("vb_portal", (x1 + .13, 6.18, d + 1.32), (x1 + .13, 4.04, d + 1.32),
           (x1 + .13, 4.04, d - 1.32), (x1 + .13, 6.18, d - 1.32), [(0, 0), (0, 1), (1, 1), (1, 0)])
    for s in (-1, 1):                                                                  # open timber doors, folded back against the reveal
        m.box("vb_plank", x1 + .10, 4.06, d + s * 1.02 - .26, x1 + .18, 5.95, d + s * 1.02 + .26, .4, .9)
    m.box("vb_sandstone", x1 - .1, 3.94, d - 1.55, x1 + .62, 4.10, d + 1.55, 1.0, .2)
    m.flat("vb_sandstone", x1, d - 1.75, x1 + 1.15, d + 1.75, 4.035, (0, 0, .6, 1.75))
    for wz in (16.65, 21.35):                                                          # a lit window each side of the door
        m.box("vb_bark", x1 - .02, 5.78, wz - .36, x1 + .14, 6.72, wz + .36, .4, .5)
        m.quad("vb_lamp", (x1 + .16, 6.62, wz + .28), (x1 + .16, 5.88, wz + .28),
               (x1 + .16, 5.88, wz - .28), (x1 + .16, 6.62, wz - .28), [(.02, .02), (.02, .98), (.98, .98), (.98, .02)])
        m.box("vb_plank", x1 + .02, 5.56, wz - .42, x1 + .28, 5.80, wz + .42, .5, .2)  # flower box
        m.flat("vb_fl_mix", x1 + .02, wz - .40, x1 + .28, wz + .40, 5.83, (0, 0, .3, 1))
    for wx in (29.9, 31.2):                                                            # high south windows, over the hill against the wall
        m.box("vb_bark", wx - .42, 6.36, z1 - .02, wx + .42, 7.28, z1 + .14, .4, .5)
        m.quad("vb_lamp", (wx - .34, 7.20, z1 + .16), (wx - .34, 6.44, z1 + .16),
               (wx + .34, 6.44, z1 + .16), (wx + .34, 7.20, z1 + .16), [(.02, .02), (.02, .98), (.98, .98), (.98, .02)])
    for tx in (29.25, 30.55, 31.75):                                                   # timber studs, matching the old front
        m.box("vb_bark", tx - .10, 5.40, z1 - .02, tx + .10, 7.38, z1 + .10, .2, .8)

    # a porch over the town door: stone pillars, a gabled tile roof and a lantern, so the entrance
    # reads from the lane even though the wall itself is nearly edge-on to the camera
    for pz in (17.35, 20.65):
        m.box("vb_sandstone", 32.55, 3.94, pz - .20, 32.95, 6.55, pz + .20, .4, 1.4)
        m.box("vb_sandstone", 32.48, 6.55, pz - .27, 33.02, 6.72, pz + .27, .4, .2)
    m.box("vb_bark", 32.62, 6.60, 17.15, 32.88, 6.86, 20.85, .3, 1.4)         # the beam the pillars carry
    for s in (-1, 1):
        m.box("vb_bark", 31.95, 6.60, 19.0 + s * 1.65 - .10, 32.90, 6.84, 19.0 + s * 1.65 + .10, .5, .2)
    m.quad("vb_roof", (31.85, 7.55, 19.0), (31.85, 6.82, 20.95), (33.10, 6.82, 20.95), (33.10, 7.55, 19.0),
           [(0, 0), (0, .8), (.8, .8), (.8, 0)])
    m.quad("vb_roof", (33.10, 7.55, 19.0), (33.10, 6.82, 17.05), (31.85, 6.82, 17.05), (31.85, 7.55, 19.0),
           [(.8, 0), (.8, .8), (0, .8), (0, 0)])
    m.box("vb_roof", 31.80, 7.48, 18.88, 33.14, 7.62, 19.12, .8, .2)
    m.tri("vb_plaster", (33.02, 6.86, 20.85), (33.02, 6.86, 17.15), (33.02, 7.52, 19.0), [(0, .6), (1, .6), (.5, 0)])
    m.box("vb_bark", 32.66, 6.28, 20.78, 32.84, 6.62, 20.86, .15, .2)         # the lantern by the south pillar
    m.box("vb_lamp", 32.60, 5.82, 20.66, 32.90, 6.30, 20.96, 1, 1)
    m.box("vb_bark", 32.56, 6.30, 20.62, 32.94, 6.40, 21.0, .2, .15)
    m.box("vb_sandstone", 28.85, 8.0, 18.55, 29.55, 9.15, 19.25, .4, .8)      # a chimney where the two roofs meet
    m.box("vb_sandstone", 28.78, 9.15, 18.48, 29.62, 9.32, 19.32, .4, .2)
    rx1, rz0, rz1 = 32.24, z0 - .28, z1 + .28                                          # the hipped roof runs on to the town eave
    m.quad("vb_roof", (28.9, 8.565, zc), (28.9, 7.365, rz1), (rx1, 7.36, rz1), (rx1 - .72, 8.56, zc),
           [(2.2, 0), (2.2, 1.4), (4.6, 1.4), (4.6, 0)])
    m.quad("vb_roof", (rx1 - .72, 8.56, zc), (rx1, 7.36, rz0), (28.9, 7.365, rz0), (28.9, 8.565, zc),
           [(4.6, 0), (4.6, 1.4), (2.2, 1.4), (2.2, 0)])
    m.tri("vb_roof", (rx1, 7.36, rz1), (rx1, 7.36, rz0), (rx1 - .72, 8.56, zc), [(0, .9), (1.2, .9), (.6, 0)])
    m.box("vb_roof", 28.6, 8.46, zc - .12, rx1 - .70, 8.62, zc + .12, 2.4, .2)


def landmarks(m, mid):
    if mid == 682:
        for x0, x1 in ((-14, -7), (-7, 0), (0, 4.2)):
            for z0, z1 in ((-15.5, -8), (-8, 0)):
                m.flat("vb_stream", x0, z0, x1, z1, SEA, (0, 0, 1.75, 2))
        G5.stamp_spiral_tower_crown(m, 14.50, 25.65, 5.0)
        G5.stamp_wood_fence(m, 24.4, 31.6, 18.62, 6.0) if False else None
    elif mid == 683:
        falls(m, 12.2, 16.8, 5.0, 10.4, POOL, bow=-.30)
        falls(m, 11.1, 16.9, 9.0, POOL, RIVER, bow=-.35)
        falls(m, 19.1, 20.9, 9.0, POOL, RIVER)
        for x0, x1, reach, bow in ((9.2, 12.9, .75, .12), (13.8, 18.3, 1.25, -.28), (19.2, 22.9, .8, .10)):      # rocks split the last fall in three
            falls(m, x0, x1, 24.0, RIVER, SEA, reach=reach, bow=bow)
        for x, z, h, r in ((13.35, 23.75, RIVER - .35, .62), (18.75, 23.8, RIVER - .35, .58), (13.3, 24.75, SEA, .80), (18.8, 24.7, SEA, .72), (11.0, 25.5, SEA, .5),
                           (16.6, 25.9, SEA, .55), (21.4, 25.4, SEA, .45), (9.4, 24.7, SEA, .6), (22.7, 24.8, SEA, .6),
                           (10.1, 23.7, RIVER - .2, .34), (11.6, 23.95, RIVER - .3, .42), (14.9, 23.5, RIVER - .2, .36), (16.4, 23.75, RIVER - .3, .46), (17.5, 23.4, RIVER - .2, .28),
                           (20.3, 23.85, RIVER - .3, .40), (21.6, 23.55, RIVER - .2, .32), (12.4, 23.2, RIVER - .15, .3), (19.4, 23.1, RIVER - .15, .34)):
            G5.stamp_boulder(m, x, z, h, r, int(x * 7), int(z * 3), on_water=h == SEA)
        for x, z, h, r in ((10.4, 10.5, RIVER, 1.2), (17.6, 10.7, RIVER, 1.3), (22.0, 10.7, RIVER, 1.1), (13.9, 11.2, RIVER, .7),
                           (10.6, 8.5, 8.6, .7), (17.6, 8.5, 8.6, .75), (21.5, 8.4, 8.6, .7), (11.8, 5.4, POOL, .9), (17.2, 5.5, POOL, .95), (17.6, 7.3, POOL, .7),
                           (12.1, 4.9, 10.2, .62), (16.9, 4.9, 10.2, .66),         # stones the water breaks over
                           (11.0, 8.9, 7.45, .66), (16.9, 9.0, 7.45, .6), (18.75, 9.0, 7.45, .62), (21.25, 9.0, 7.45, .66), (18.7, 8.3, 7.5, .6), (21.4, 8.3, 7.5, .5)):
            G5.stamp_boulder(m, x, z, h, r, int(x * 3), int(z * 5))
        G5.stamp_stone_bridge(m, 8.8, 23.2, 16.0, 19.0, 8.02, RIVER)
        for i in range(1, 8):                             # buttresses divide the long parapets into bays
            x = 8.8 + 14.4 * i / 8
            for z, top in ((16.18, .86), (18.89, .30)):
                m.box("sp_wall_a", x - .20, 7.3, z - .24, x + .20, 8.02 + top, z + .24, .3, .8)
                m.box("vb_cobble", x - .25, 8.02 + top, z - .29, x + .25, 8.12 + top, z + .29, .3, .3)
        m.flat("vb_step", 8.8, 17.02, 23.2, 17.98, 8.04, (0, .04, 7.2, .80))
        for x in (8.72, 23.10):                           # timber sills where the boards meet the land
            m.box("vb_bark", x, 7.9, 16.9, x + .18, 8.10, 18.1, .2, .5)
        for x in (13.2, 18.8):                            # stepped footings, standing in the river
            for w, top in ((1.02, .42), (.80, .95)):
                m.box("sp_wall_a", x - w, RIVER - .3, 15.8, x + w, RIVER + top, 19.2 + w * .45, .6, .3)
            m.flat("vb_ripple", x - 1.6, 18.5, x + 1.6, 20.9, RIVER + .035)
    elif mid == 684:
        G5.stamp_woodland_cottage(m, 14.5, 12.5, 2.0)
    else:
        mill(m, 107.6 - 96, 4.35, 12.8, 1.34)
        G5.stamp_floaroma_gatehouse(m, 24.8, 29.0, 15.6, 22.2, 5.0)
        town_gate(m)
