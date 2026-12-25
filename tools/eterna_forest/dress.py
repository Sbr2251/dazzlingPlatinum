"""The look of Eterna Forest on the land of land.py: the forest's own turf, banks, water, planks, trees, giant stumps, hollow logs,
ferns, boulders and mushrooms, from woodland.py and build.py. Nothing here changes a height."""
from __future__ import annotations

import math
import random

import build as B
import land as F
import numpy as np
import woodland
from vb_mesh import Surface, noise

# what the shared land builder calls a material -> what it is in this forest
NAMES = {
    "vb_sod": "ef_sod", "vb_sod_aut": "ef_sod", "vb_sod_mix": "ef_moss", "vb_road": "ef_sod", "vb_rock": "ef_rock", "vb_rock_b": "ef_rock_b", "vb_rock_s": "ef_rock",
    "vb_lip": "ef_lip", "vb_lip_aut": "ef_lip", "vb_lip_mix": "ef_lip_moss", "vb_turf": "ef_fringe", "vb_turf_aut": "ef_fringe", "vb_turf_mix": "ef_fringe_m",
    "vb_shade": "ef_shade", "vb_surf": "ef_bank", "vb_stream": "ef_stream", "vb_step": "ef_tread", "vb_sandstone": "ef_slab", "vb_plank": "ef_plank", "vb_bark": "ef_bark",
    "vb_trunk": "ef_bark", "vb_falls": "ef_falls", "vb_foam": "ef_foam", "vb_eddy": "ef_eddy", "vb_ripple": "ef_ripple", "vb_oak": "ef_oak", "vb_crown": "ef_crown", "vb_sun": "ef_sun",
    "vb_root": "ef_root", "vb_void": "ef_void",
}
SMOOTH, LEVEL = {n + k for n in ("ef_rock", "ef_rock_b", "ef_drift") for k in ("", "_1", "_2", "_3", "_4", "_5", "_6")}, {"ef_blades", "ef_worn", "ef_lip", "ef_lip_moss", "ef_fringe", "ef_fringe_m", "ef_bank", "ef_root", "ef_moss", "ef_leaf", "ef_bloom", "ef_litter"}
LEAF = "063318 09491f 0d6128 117931 15903b 1aa444 21b54d 2ec458 40d166 57dd78 73e88d 93f1a6 b4f8c1 d4fce0 ebffef f6fff8"
MOSS = "04201a 073022 0a402a 0c5032 10603a 157042 1b7f4a 268e54 389e62 52ae74 70d98a 92e6a5 b4f0c1 d4f8de ebfdf0 f6fff8"
BROW = "0a3a1a 0c4a20 0f6229 137a32 17913b 1ca545 26b850 38c95e 54d876 78e592 9df0b0 c4f8cf e4fdea ffffff ffffff ffffff"
hexes = lambda s: [tuple(bytes.fromhex(c)) for c in s.split()]  # noqa: E731


def extra_textures(base, lip, fringe):
    """The few pieces the old square terraces never needed, in the old colours."""
    grass = base["ef_sod"][0]
    out = {"ef_moss": (grass, hexes(MOSS)), "ef_shade": (np.full((8, 8), 1), hexes("06301a " * 16))}
    for name, img, pal in (("ef_lip", lip, BROW), ("ef_lip_moss", lip, MOSS), ("ef_fringe", fringe, LEAF), ("ef_fringe_m", fringe, MOSS)):
        out[name] = (img, hexes(pal))
    y, x = np.mgrid[:32, :64]
    r2 = np.random.RandomState(4)
    streak = r2.uniform(-1, 1, 32)
    grain_ = 5.2 + 1.7 * np.sin(x * 2 * math.pi * 3 / 64 + .8 * np.sin(y * 2 * math.pi / 32)) + 1.1 * np.repeat(streak, 2)[x] + .5 * np.sin(x * 2 * math.pi * 11 / 64)
    out["ef_drift"] = (np.clip(np.round(grain_), 1, 9).astype(int), hexes("2a231a 3f3528 554837 6b5c47 807058 948469 a7977b b9a98d cabb9f dacdb3 e8decb f4ede0 ffffff ffffff ffffff ffffff"))
    wood = base["ef_plank"][1]
    y1, x1 = np.mgrid[:32, :64]                       # a tread is two boards, worn pale along the edge, dark under the next riser
    g1 = np.repeat(r2.uniform(-1, 1, (32, 16)), 4, axis=1)
    tread = 6.2 + g1 * .9 + np.sin(y1 * 1.9) * .5
    tread = np.where(y1 < 5, 2 + y1 * .5, np.where(y1 == 16, 2, np.where(y1 > 27, 9.5 + g1, np.where(y1 == 27, 3, tread))))
    tread = np.where((x1 % 32 == 9) & (y1 > 5) | (x1 % 32 == 25) & (y1 > 16), 3, tread)
    out["ef_tread"] = (np.clip(np.round(tread), 1, 11).astype(int), wood)
    riser = 2.6 + np.repeat(r2.uniform(-1, 1, (16, 8)), 4, axis=1) * .8 + np.where(np.mgrid[:16, :32][0] < 3, -1.2, .4)
    out["ef_riser"] = (np.clip(np.round(riser), 1, 5).astype(int), wood)
    y2, x2 = np.mgrid[:64, :64]                       # a slope is trodden earth: soft patches, pebbles, no pattern

    def soft(cell):
        g = r2.uniform(-1, 1, (64 // cell, 64 // cell))
        i, j, v, u = y2 // cell, x2 // cell, y2 % cell / cell, x2 % cell / cell
        v, u = v * v * (3 - 2 * v), u * u * (3 - 2 * u)
        a, b = np.roll(g, -1, 0), np.roll(g, -1, 1)
        return (g[i, j] * (1 - u) + b[i, j] * u) * (1 - v) + (a[i, j] * (1 - u) + np.roll(a, -1, 1)[i, j] * u) * v

    earth = 5.6 + soft(16) * 1.3 + soft(8) * 1.0 + soft(4) * .6
    for _ in range(34):
        a, b = r2.randint(1, 61, 2)
        earth[b, a:a + 2], earth[b + 1, a:a + 2] = 8.6, 3.2
    away = np.hypot((x2 - 31.5) / 31, (y2 - 31.5) / 29) ** 1.6 + soft(16) * .20 + soft(8) * .16 + soft(4) * .10          # ragged, thinning out toward the turf
    worn = np.where(away < .80, np.clip(np.round(earth - 1.2 * (away > .66)), 2, 9), 0).astype(int)
    worn = np.where((away > .5) & (r2.uniform(0, 1, (64, 64)) < (away - .5) * 1.1), 0, worn)
    out["ef_worn"] = (worn, hexes("0a4a1e 33291a 46381f 594828 6b5832 7d683e 8e784c 9f895c b09a6e c2ae86 d4c4a2 e6dac0 ffffff ffffff ffffff ffffff"))
    y3, x3 = np.mgrid[:32, :64]                       # old flagstones with moss in the joints
    row = (y3 >= 16).astype(int)
    joint = (y3 % 16 < 1) | ((x3 + row * 13) % 21 < 1)
    slab = 6 + np.kron(r2.uniform(-1, 1, (16, 32)), np.ones((2, 2))) * .8 + ((x3 + row * 13) // 21 % 3 - 1) * .7 + np.where(y3 % 16 < 3, 1.2, 0)
    slab = np.where(joint, np.where(r2.uniform(0, 1, (32, 64)) < .45, 13, 2), np.clip(np.round(slab), 3, 10))
    slab = np.where((r2.uniform(0, 1, (32, 64)) < .03) & ~joint, 14, slab)
    out["ef_slab"] = (slab.astype(int), hexes("1c1a16 2e2a24 423d34 57513f 6b6550 7f7962 938d75 a7a189 bab59e cdc9b5 dfdccb f0eee2 1a5a28 227a34 2f9a44 40ba56"))
    for a in ("ef_brush", "ef_tips"):                 # fern in the shade of the hollow
        img, pal = base[a]
        out[a + "_d"] = (img, [tuple(int(v * k) for v, k in zip(c, (.50, .66, .80))) for c in pal])
    out["ef_deck"] = base["ef_plank"]
    bloom = np.zeros((32, 32), int)                   # small white flowers in the lawn
    for a, b in ((5, 7), (13, 4), (21, 9), (9, 17), (18, 19), (26, 22), (6, 26), (24, 3), (15, 27)):
        bloom[b - 1:b + 2, a - 1:a + 2] = [[0, 14, 0], [14, 11, 14], [0, 13, 0]]
        bloom[b + 2:b + 4, a - 2:a + 3] = [[0, 7, 6, 8, 0], [8, 0, 6, 0, 7]]
    out["ef_bloom"] = (bloom, hexes("0a3a1a 0e4a1c 15611f 1a6e28 1f7a2c 268a34 30a040 44b850 5ccc62 7ade7c e8d048 f6e88a d8ecd8 ecf8ea fafffa ffffff"))
    litter = np.zeros((32, 32), int)                  # fallen leaves under the trees
    for _ in range(26):
        a, b, c = r2.randint(2, 28), r2.randint(2, 29), r2.randint(4, 9)
        if math.hypot(a - 15.5, b - 15.5) < 14:
            litter[b, a:a + 3] = [c, c + 1, 0] if r2.rand() < .5 else [0, c, c + 1]
            litter[b + 1, a:a + 2] = c - 1
    out["ef_litter"] = (litter, hexes("1c2a10 243614 2e4218 3a4c1c 5a4a20 6e5626 84642c 9a7434 ae863e c49a4c d8b064 e8c884 f4dca4 fff0c8 ffffff ffffff"))
    out["ef_void"] = (np.full((8, 8), 1), hexes("000000 " * 16))
    blades = np.zeros((16, 64), int)                  # bright grass at the foot of every bank
    for i in range(64):
        t = int(5 + 4 * abs(math.sin(i * .9)) + r2.randint(0, 5))
        blades[16 - t:, i] = np.linspace(9, 5, t).astype(int)
    out["ef_blades"] = (blades, hexes("0a3a1a 0e4a1c 15611f 1d7a24 27932a 36ab30 4cc238 68d642 88e650 a8f268 c6f98c dffcb4 f0fed8 ffffff ffffff ffffff"))
    vine = np.zeros((32, 32), int)                    # ivy for the walls: a few strands of unequal length, leaves in pairs
    for i, a in enumerate((3, 8, 12, 19, 24, 28)):
        t = (19, 27, 12, 30, 16, 23)[i]
        for b in range(t):
            c = a + round(1.2 * math.sin(b * .35 + i * 2))
            vine[b, c] = 4
            if b % 3 == i % 3:
                w = 2 if b < t * .7 else 1
                vine[b, max(0, c - w):c], vine[b, c + 1:c + 1 + w] = 7 + b % 2, 6 + (b + i) % 3
                vine[min(31, b + 1), max(0, c - w):c + w + 1] = 5
    out["ef_vine"] = (vine, hexes("0a2410 0f3214 153f18 1b4c1c 226024 2c742c 398a34 4a9e3e 60b24a 7cc45c 9ed878 c0e89a ffffff ffffff ffffff ffffff"))
    cap = np.where(np.hypot(x[:16, :16] - 7.5, y[:16, :16] - 7.5) < 7.6, np.where((x[:16, :16] * 5 + y[:16, :16] * 3) % 11 < 2, 11, 5), 2)
    out["ef_redcap"] = (cap, hexes("3a0c0a 5c1410 7e1c16 a0261c bc3224 d24030 e05444 ea6e5e f28c7e f8b0a4 fcd4cc fff4ec ffffff ffffff ffffff ffffff"))
    rng = np.random.RandomState(17)                   # the walnut bank: upright grain, dark crevices, no brow of its own, seamless both ways
    y, x = np.mgrid[:64, :128]

    def n(cell):
        g = rng.uniform(-1, 1, (64 // cell, 128 // cell))
        i, j, v, u = y // cell, x // cell, y % cell / cell, x % cell / cell
        v, u = v * v * (3 - 2 * v), u * u * (3 - 2 * u)
        a, b = np.roll(g, -1, 0), np.roll(g, -1, 1)
        return (g[i, j] * (1 - u) + b[i, j] * u) * (1 - v) + (a[i, j] * (1 - u) + np.roll(a, -1, 1)[i, j] * u) * v

    n32, n16, n8, n4 = n(32), n(16), n(8), n(4)
    grain = n16.mean(0, keepdims=True) * 2.2 + n8.mean(0, keepdims=True) * 2.6 + n4.mean(0, keepdims=True) * 1.6
    rock = np.clip(3.9 + grain + n32 * .5 + n16 * .6 + n8 * .5 + n4 * .4, 2, 7).astype(int)
    rock = np.where(n8.mean(0, keepdims=True) * 2 + n4 * .4 < -.62, 1, rock)
    out["ef_rock"] = (rock, base["ef_cliff"][1])
    return out


def brink():
    """Water gathering speed before the fall: pale threads that lengthen toward the edge."""
    r = np.random.RandomState(8)
    y, x = np.mgrid[:32, :64]
    reach = np.repeat(r.uniform(4, 27, 32), 2)
    thread = np.repeat(r.uniform(-1, 1, (32, 32)), 2, axis=1)
    frames = []
    for i in range(8):
        v = 4.5 + y / 32 * 4.5 + np.roll(thread, i * 4, axis=0) * 1.8
        frames.append(np.where((y > reach[x]) & ((y > 25) | (np.roll(thread, i * 4, axis=0) > -.35)), np.clip(np.round(v), 2, 13), 0).astype(int))
    return frames


def pack(lip, fringe, pine, stones, eddy):
    if not getattr(woodland, "plain", None):
        woodland.plain = woodland.textures

        def textures():
            images, anims = woodland.plain()
            for gone in ("ef_cliff", "ef_turf"):
                if gone == "ef_turf":
                    del images[gone]
            images.update(extra_textures(images, lip, fringe))
            images.update(pine)
            images["ef_rock_b"] = (stones, images["ef_rock"][1])       # tall walls stand on heavy stones
            images["ef_brink"], anims["ef_brink"] = (brink()[0], images["ef_falls"][1]), (2, brink())
            images["ef_eddy"], anims["ef_eddy"] = eddy
            images["ef_dusk"] = (np.full((8, 8), 1), hexes("000000 " * 16))
            for name in DEEP:                          # the same rock and roots, further and further from the light
                for k, v in enumerate((.87, .72, .56, .40, .25, .12), 1):
                    images[f"{name}_{k}"] = (images[name][0], [tuple(int(c * v * t) for c, t in zip(q, (1.0, .95, .88) if name == "ef_drift" else (.98, .98, 1.02))) for q in images[name][1]])
            del images["ef_cliff"]
            return images, anims
        woodland.textures = textures
        woodland.CUTOUT |= {"ef_worn", "ef_tips_d", "ef_brink", "ef_bloom", "ef_litter", "ef_blades", "ef_vine", "ef_pine", "ef_pine_t", "ef_lip", "ef_lip_moss", "ef_fringe", "ef_fringe_m"}
    blob, defs, packed = woodland.pack()
    for d in defs:
        if d["name"] == "ef_shade":
            d["alpha"] = 13
        if d["name"] in ("ef_falls", "ef_foam", "ef_eddy"):
            d["polygon_attr"]["lights"] = 1            # the falls go dark with the wood
        if d["name"] == "ef_dusk":
            d["alpha"] = 5
        if d["name"] in ("ef_void", "ef_dusk"):
            d["polygon_attr"]["lights"] = 0
    return blob, defs, packed


class ForestSurface(Surface):
    """No road: the lawn runs from bank to bank, and bright grass stands along the foot of every bank."""

    def cls(self, x, z):
        s = self.L.surf[z][x]
        return "water" if s in self.L.WATER else s

    def _base(self, m, cx0, e, low, hb, drop):
        super()._base(m, cx0, e, low, hb, drop)
        if self.ground(*low) in ("step", "water") or drop < .5:
            return
        pts, ns = self.curves[e], self.normal[e]
        if ns[1][1] < .35:                            # from the side it would be a bright ribbon
            return
        rows = []
        for out, up in ((-.02, .30), (.17, .02)):
            rows.append([(p[0] + n[0] * (self.foot(e, i) + out), hb[0] + (hb[1] - hb[0]) * i / 2 + up, p[1] + n[1] * (self.foot(e, i) + out)) for i, (p, n) in enumerate(zip(pts, ns))])
        self._strip(m, "ef_blades", cx0, [(rows[0], .02), (rows[1], .98)], e)
        x, z = low
        if e[2] == "h" and ns[1][1] > .6 and drop > 1.4 and noise(x * .3, z * .3, 71) > .34:                # creeper on a sunny wall
            a, b = pts[0], pts[-1]
            t = hb[0] + drop - .1
            m.face("ef_vine", [(a[0] - cx0, t, a[1] + .16), (a[0] - cx0, t - 1.5, a[1] + .34), (b[0] - cx0, t - 1.5, b[1] + .34), (b[0] - cx0, t, b[1] + .16)], [(0, 0), (0, 1), (1, 1), (1, 0)], (0, .2, 1))


DEEP = ("ef_rock", "ef_rock_b", "ef_drift", "ef_stone")     # what grows darker down a pit
LOGS, STUMPS = 9, 13                                       # how many of each, spread along the way
BOULDERS = [(26, 84), (21, 67), (31, 62), (20, 53), (34, 53), (55, 52), (64, 60), (58, 73), (48, 73), (46, 63), (43, 56), (52, 33), (62, 35), (69, 42), (75, 42),
            (83, 40), (71, 38), (79, 34), (76, 23), (68, 17), (83, 16), (56, 80), (67, 74), (83, 71), (51, 58)]
MUSHROOMS = [(24, 78, 1.0), (33, 77, .9), (29, 60, 1.0), (22, 50, .95), (37, 65, .9), (55, 47, 1.0), (57, 63, .9), (47, 66, 1.0), (50, 53, .95), (53, 32, .9), (66, 47, 1.0),
             (74, 38, .9), (72, 24, 1.0), (82, 10, .95), (60, 78, 1.0), (75, 80, .9), (49, 35, .85)]
FLOATING = [(41, 60), (43, 64), (42, 71), (44, 30), (44, 85)]
PITS = [(18, 41, 30, 53), (66, 39, 85, 60), (71, 68, 82, 81), (54, 36, 64, 45), (31, 82, 41, 91)]
CLEAR = [(33, 36, 49, 48), (42, 40, 53, 53), (26, 86, 32, 96), (84, 35, 96, 42.6)]           # the great tree, the falls, the gates


class Forest:
    def __init__(self, events):
        self.objects = {(o["x"], o["z"]): o for o in events["object_events"]}
        self.keep = set(self.objects) | {t for r in ((28, 83, 30, 87), (81, 34, 87, 40), (72, 33, 74, 36), (73, 35, 83, 36), (23, 79, 26, 82), (81, 9, 82, 14)) for t in F.tiles(*r)}
        for (x, z), o in self.objects.items():        # what a trainer watches, and room to reach every object
            if o["id"].endswith("_ALPHA"):            # open ground, so it's seen from the way in
                self.keep |= set(F.tiles(x - 1, z - 1, x + 2, z + 2))
            if "trainer" in o:
                dx, dz = {"EAST": (1, 0), "WEST": (-1, 0), "NORTH": (0, -1), "SOUTH": (0, 1)}[o["initial_dir"][4:]]
                self.keep |= {(x + dx * k, z + dz * k) for k in range(1, o["trainer"]["sight_range"] + 1)}
        self.L = L = F.Land()
        self.in_view = {(x + a, z + b) for x, z in L.trail | set(self.objects) | set(L.deck) for a in (-1, 0, 1) for b in (-1, 0, 1)} | {t for t in F.tiles(0, 0, 96, 96) if L.kind[t[1]][t[0]] == "step"}
        self.low = {}                                 # low things a tree must never stand in front of, and their height
        self.solid, self.logs, self.stumps, self.boulders, self.mushrooms = set(), [], [], [], []
        same = lambda ts: len({L.h[z][x] for x, z in ts}) == 1 and all(L.kind[z][x] == "flat" and L.surf[z][x] not in L.WATER for x, z in ts)  # noqa: E731
        path = sorted(L.trail)
        close = lambda x, z: min(abs(x - a) + abs(z - b) for a, b in path)  # noqa: E731
        shown = L.trail | set(self.objects)
        rnd = random.Random(23)
        spots = [t for t in F.tiles(4, 4, 90, 90) if L.kind[t[1]][t[0]] == "flat"]
        rnd.shuffle(spots)
        big = []                                      # giant stumps and hollow logs: well apart, never in front of the way
        for kind, count in (("stump", STUMPS), ("log", LOGS)):
            for x, z in spots:
                r = 3 if len(self.stumps) % 4 < 3 else 2
                w, d = (r + 1, r + 1) if kind == "stump" else (3, 4)
                if len(self.stumps if kind == "stump" else self.logs) >= count:
                    break
                ts = list(F.tiles(x, z, x + w, z + d))
                gap = 13 if kind == "stump" else 8
                if any(abs(x - a) + abs(z - b) < gap for a, b in big) or not same(ts) or not 3 <= close(x + 1, z + 2) <= 9:
                    continue
                if any((a, b) in shown for a in range(x - 1, x + w + 1) for b in range(z - 3, z + d)) or set(F.tiles(x - 1, z - 1, x + w + 1, z + d + 1)) & (self.solid | set(L.deck)) or any(a - w <= x < c and b - d <= z < e for a, b, c, e in CLEAR + PITS):
                    continue
                if kind == "log" and not all(L.walk[b][x + 1] and L.level(x + 1, b) == L.level(x, z) for b in range(z - 1, z + 5)):
                    continue
                if self.open_with(ts if kind == "stump" else [t for t in ts if t[0] != x + 1]):
                    big.append((x, z))
                    self.stumps.append((x, z, r)) if kind == "stump" else self.logs.append((x, z))
        for x, z in BOULDERS:
            if (x, z) not in self.keep | L.trail | self.solid and same([(x, z)]) and self.open_with([(x, z)]):
                self.boulders.append((x, z))
        self.L = L = F.Land(self.solid)
        for x, z, s in MUSHROOMS:
            if (x, z) not in self.keep | L.trail | self.solid and L.walk[z][x] and self.open_with([(x, z)]):
                self.mushrooms.append((x + .45, z + .45, s))
        self.L = L = F.Land(self.solid)
        self.butts, rnd = [], random.Random(77)
        for x, z in F.tiles(3, 3, 93, 93):            # ordinary stumps, in twos, against a bank
            if len(self.butts) < 34 and rnd.random() < .05 and L.walk[z][x] and L.kind[z][x] == "flat" and (x, z) not in self.keep | L.trail | self.solid and L.level(x, z - 1) > L.level(x, z) + .9 and \
                    all(abs(x - a) + abs(z - b) > 5 for a, b, *_ in self.butts) and self.open_with([(x, z)]):
                self.butts.append((x + .5, z + .55, L.level(x, z), len(self.butts)))
        self.L = L = F.Land(self.solid)
        fixed = {p for p, o in self.objects.items() if not o["id"].endswith(("CHERYL", "GARDENIA", "ALICE", "CYRUS", "RIFT", "TREE_1", "TREE_2", "TREE_3", "TREE_4", "TREE_5"))}
        seen = {t[:2] for t in L.reach(F.START, fixed)}
        self.solid |= {(x, z) for x, z in F.tiles(0, 0, 96, 96) if L.walk[z][x] and (x, z) not in seen and (x, z) not in self.objects and (x, z) != (74, 15)}     # pockets nobody can reach
        self.L = F.Land(self.solid)
        for x, z in self.logs:
            self.low.update({t: L.level(x, z) + .5 for t in F.tiles(x, z, x + 3, z + 4)})
        for x, z in self.boulders + [(int(a), int(b)) for a, b, *_ in self.butts]:
            self.low[x, z] = L.level(x, z)
        self.low.update({(x, z): L.level(x, z) + F.PIT for x, z in F.tiles(0, 0, 96, 96) if L.surf[z][x] == "void"})
        self.in_view |= set(self.low)
        self._groves()
        self._trees()
        self._ferns()
        self._scatter()

    def open_with(self, ts):
        """Adds solids if everybody can still get everywhere they need to."""
        new = self.solid | {t for t in ts}
        L = F.Land(new)
        cut = {p for p, o in self.objects.items() if "CUT_TREE" in o["id"]}
        fixed = set(self.objects) - {p for p, o in self.objects.items() if o["id"].endswith(("CHERYL", "GARDENIA", "ALICE", "CYRUS", "RIFT"))}
        seen = {t[:2] for t in L.reach(F.START, fixed - cut)}
        near = lambda s: len(L.way(F.START, F.EXIT, s)) or 999  # noqa: E731
        ok = near(fixed - {p for p in cut if p[1] > 60}) < near(fixed) < 999 and F.EXIT in {t[:2] for t in L.reach(F.START, fixed)} and all(any((x + a, z + b) in seen for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))) for x, z in self.objects)
        if ok:
            self.solid = new
        return ok

    def slope(self, x, z):
        """How steeply the camera looks down here: flatter over the hollow."""
        return .86 if 33 < x < 59 and 38 < z < 74 else 1.08

    def sees(self, x, z, h, size, wide=None):
        """Can the people north of something this big still be seen?"""
        return self.limit(x, z, h, size, wide) >= size

    def limit(self, x, z, h, size, wide=None, woods=False):
        """The size at which something here starts to hide people. Out in the woods only the way itself has to stay in view."""
        L = self.L
        for d in range(0, 9):
            b = int(math.floor(z)) - d
            for a in range(int(math.floor(x - (wide or size))), int(math.floor(x + (wide or size))) + 1):
                if not (0 <= a < 96 and 0 <= b < 96) or b + .5 >= z - .2:
                    continue
                if woods and d < 5 and (a, b) not in self.in_view:
                    continue
                for level in [*L.floors(a, b), *([self.low[a, b]] if (a, b) in self.low else [])]:
                    size = min(size, (level - h + .30 + (z - b - .5) * self.slope(x, z)) / B.CROWN_REACH)
        return size

    def at(self, x, z):
        return min(95, max(0, int(math.floor(x)))), min(95, max(0, int(math.floor(z))))

    def _groves(self):
        """Trees in twos and threes out on the lawns, well off the way: a forest, not a park with a hedge round it."""
        L, rnd = self.L, random.Random(57)
        path = L.trail | set(self.objects) | set(L.deck)
        near = {(x + a, z + b) for x, z in path for a in range(-2, 3) for b in range(-2, 3) if abs(a) + abs(b) < 4}
        self.grove, batch = [], []
        spots = [t for t in F.tiles(3, 3, 93, 93) if L.walk[t[1]][t[0]] and L.kind[t[1]][t[0]] == "flat" and t not in near | self.keep | self.solid and L.surf[t[1]][t[0]] in L.GRASSY]
        rnd.shuffle(spots)
        for x, z in spots:
            if noise(x * .27, z * .27, 58) < -.30 or any(abs(x - a) < 2 and abs(z - b) < 2 for a, b in self.grove + batch) or any(L.level(*self.at(x + a, z + b)) != L.level(x, z) for a, b in ((1, 0), (-1, 0), (0, -1))):
                continue
            if self.limit(x + .5, z + .5, L.level(x, z), 1.3, woods=True) < .82 or any(a - 1 <= x < c + 1 and b - 1 <= z < d for a, b, c, d in CLEAR):
                continue
            if any(L.surf[min(95, z + b)][x + a] == "void" for a in (-1, 0, 1) for b in (1, 2)):
                continue
            batch.append((x, z))
            if len(batch) == 6:
                if self.open_with(batch):
                    self.grove += batch
                batch = []
        self.L = L = F.Land(self.solid)
        seen = {t[:2] for t in L.reach(F.START, {p for p, o in self.objects.items() if "trainer" in o})}
        self.solid |= {(x, z) for x, z in F.tiles(0, 0, 96, 96) if L.walk[z][x] and (x, z) not in seen and (x, z) not in self.objects and (x, z) != (74, 15)}
        self.L = F.Land(self.solid)

    def _trees(self):
        L, rnd = self.L, random.Random(31)
        self.trees, self.bushes, taken = [], [], []
        for x, z in self.grove:
            px, pz, h = x + rnd.uniform(.4, .6), z + rnd.uniform(.4, .6), L.level(x, z)
            self.trees.append((px, pz, h, self.limit(px, pz, h, rnd.uniform(1.12, 1.4), woods=True), noise(x * 1.9, z * 1.9, 45) > -.1, True))
            taken.append((px, pz))
        blocked = lambda a, b: not L.walk[b][a] and (a, b) not in L.deck and L.kind[b][a] == "flat" and L.surf[b][a] in L.GRASSY and (a, b) not in self.solid  # noqa: E731
        spots = [(i * 1.72 + (.86 if j % 2 else 0) + rnd.uniform(-.26, .26), j * 1.62 + rnd.uniform(-.22, .22)) for j in range(-9, 64) for i in range(-8, 65)]
        for x, z in spots:
            inside = 0 <= x < 96 and 0 <= z < 96
            if not -14 < x < 110 or not -13.6 < z < 103 or any(a <= x < c and b <= z < d for a, b, c, d in CLEAR):
                continue
            a, b = self.at(x, z)
            h = L.level(a, b)
            if inside and not blocked(a, b) or not inside and L.surf[b][a] not in L.GRASSY:
                continue
            around = [self.at(x + p, z + q) for p, q in ((.7, 0), (-.7, 0), (0, .6), (0, -.6))]
            if any(abs(L.level(*t) - h) > .3 or L.surf[t[1]][t[0]] in L.WATER for t in around + [self.at(x, z + 1.3)] if t in around or L.surf[t[1]][t[0]] == "void") or L.level(*self.at(x, z - 1.2)) > h + .6:
                continue
            if any(abs(x - s - r / 2 - .5) < r / 2 + 1.1 and abs(z - t - r / 2 - .5) < r / 2 + 1.0 for s, t, r in self.stumps) or any(s - .7 < x < s + 3.7 and t - 1 < z < t + 4.6 for s, t in self.logs):
                continue
            size = self.limit(x, z, h, (1.26 + .16 * noise(x * .3, z * .3, 44)) * rnd.uniform(.92, 1.1), woods=True)
            if size >= .74 and all(abs(x - p) + abs(z - q) > 1.5 for p, q in taken[:len(self.grove)] + taken[-160:]):
                near = inside and any(0 <= a + i < 96 and 0 <= b + j < 96 and L.walk[b + j][a + i] for i in range(-3, 4) for j in range(-3, 5))
                self.trees.append((x, z, h, size, noise(x * 1.9, z * 1.9, 45) > -.1, near))
                taken.append((x, z))
        trunks = {self.at(x, z) for x, z, *_ in self.trees}
        for x, z in F.tiles(0, 0, 96, 96):            # undergrowth wherever open-looking ground can't be walked on
            if not blocked(x, z) or any(a <= x < c and b <= z < d for a, b, c, d in CLEAR[2:]) or {(x, z), (x, z + 1)} & trunks:
                continue
            side = [(x + a, z + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)) if 0 <= x + a < 96 and 0 <= z + b < 96]
            if any(L.walk[b][a] and abs(L.level(a, b) - L.level(x, z)) < .6 for a, b in side) and noise(x * .6, z * .6, 52) > .18 and rnd.random() < .7:
                self.bushes.append((x + rnd.uniform(.36, .64), z + rnd.uniform(.42, .62), L.level(x, z), rnd.uniform(.46, .64)))

    def _ferns(self):
        """Encounter grass: deep beds of fern on the lawns, beside the way and never on it."""
        L = self.L
        bed = {(x, z) for x, z in F.tiles(0, 0, 96, 96) if L.walk[z][x] and L.kind[z][x] == "flat" and (x, z) not in L.trail | self.keep | self.solid | set(F.WARPS) and (x, z) not in L.deck
               and L.surf[z][x] in L.GRASSY and noise(x * .33, z * .33, 61) + .35 * noise(x * .9, z * .9, 62) > -.16 and not any(s - 1 <= x <= s + 3 and t - 1 <= z <= t + 4 for s, t in self.logs)}
        for _ in range(3):
            bed = {(x, z) for x, z in bed if sum((x + a, z + b) in bed for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))) >= 2}
        ragged = lambda x, z: noise(x * 1.7, z * 1.7, 63) > -.25 and any(  # noqa: E731
            (x + a, z) not in bed and (x, z + b) not in bed for a in (-1, 1) for b in (-1, 1))
        L.grass = bed - {t for t in bed if ragged(*t)}

    def _scatter(self):
        L, rnd = self.L, random.Random(9)
        self.tufts = []
        for x, z in F.tiles(0, 0, 96, 96):
            if L.walk[z][x] and L.kind[z][x] == "flat" and (x, z) not in L.grass | self.solid | set(L.deck) and L.surf[z][x] in L.GRASSY and rnd.random() < (.20 if (x, z) in L.trail else .15):
                self.tufts.append((x + rnd.uniform(.3, .7), z + rnd.uniform(.3, .7), L.level(x, z), rnd.uniform(.72, 1.05), rnd.random() < .5))

        self.blooms = [(x, z, L.level(x, z), rnd.randrange(4)) for x, z in F.tiles(0, 0, 96, 96)
                       if L.walk[z][x] and L.kind[z][x] == "flat" and (x, z) not in L.grass | self.solid | set(L.deck) | set(self.objects) and L.surf[z][x] in L.GRASSY
                       and noise(x * .42, z * .42, 64) + .3 * noise(x * 1.3, z * 1.3, 65) > (.62 if (x, z) in L.trail else .38)]
        self.litter = [(x, z + .75, h, s, rnd.random() < .5) for x, z, h, s, _, near in self.trees if near and rnd.random() < .7
                       and all(L.level(*self.at(x + a, z + b)) == h and L.kind[self.at(x + a, z + b)[1]][self.at(x + a, z + b)[0]] == "flat" for a in (-1, 1) for b in (-.2, 1.7))]

    def draw(self, m, cx0, cz0):
        L = self.L
        turn = [(0, 0, 1, 1), (1, 0, 0, 1), (0, 1, 1, 0), (1, 1, 0, 0)]
        for x, z, h, k in self.blooms:
            if cx0 <= x < cx0 + 32 and cz0 <= z < cz0 + 32:
                m.flat("ef_bloom", x - cx0, z, x - cx0 + 1, z + 1, h + .021, turn[k])
        for x, z, h, s, k in self.litter:
            if cx0 <= x < cx0 + 32 and cz0 <= z < cz0 + 32:
                m.flat("ef_litter", x - cx0 - s, z - s * .8, x - cx0 + s, z + s * .8, h + .027, turn[k])
        mine = lambda x, z: (cx0 <= x or cx0 == 0) and (x < cx0 + 32 or cx0 == 64) and (cz0 <= z or cz0 == 0) and (z < cz0 + 32 or cz0 == 64)  # noqa: E731
        for x, z, h, s, sun, near in sorted(self.trees, key=lambda t: t[1]):
            if mine(x, z):
                if noise(x * .16, z * .16, 46) + .5 * noise(x * .7, z * .7, 47) > .02:
                    pine(m, x - cx0, z, h, s, near)
                else:
                    (B.tree if near else B.canopy)(m, x - cx0, z, h, s, sun)
        for x, z, h, k in self.butts:
            if mine(x, z):
                butt(m, x - cx0, z, h, k)
        for x, z, h, s in self.bushes:
            if mine(x, z):
                m.flat("ef_root", x - cx0 - s, z - s * .7, x - cx0 + s, z + s * .95, h + .024)
                for r, y, mat in ((1.0, .40, "ef_oak"), (.76, .74, "ef_crown")):
                    a, b, lx = r * s, h + y * s, x - cx0
                    m.quad(mat, (lx - a, b - a * .3, z + a * .6), (lx + a, b - a * .3, z + a * .6), (lx + a, b + a * .3, z - a * .6), (lx - a, b + a * .3, z - a * .6), [(0, 1), (1, 1), (1, 0), (0, 0)])
        for x, z in sorted(L.grass):
            if mine(x, z):
                h, lx = L.level(x, z), x - cx0
                shade = "_d" if L.surf[z][x] == "mix" else ""
                m.flat("ef_brush" + shade, lx, z, lx + 1, z + 1, h + .02)
                a, b = (0, 1) if (3 * x + z) % 5 < 3 else (1, 0)
                m.quad("ef_tips" + shade, (lx, h, z + 1.02), (lx + 1, h, z + 1.02), (lx + 1, h + .5, z + .26), (lx, h + .5, z + .26), [(a, 1), (b, 1), (b, 0), (a, 0)])
        for x, z, h, s, flip in self.tufts:
            if mine(x, z):
                m.flat("ef_leaf", x - cx0 - s / 2, z - s / 2, x - cx0 + s / 2, z + s / 2, h + .02, (1, 0, 0, 1) if flip else (0, 0, 1, 1))
        for x, z, r in self.stumps:
            if mine(x, z):
                stump(m, x - cx0, z, r, L.level(x, z))
        for x, z in self.logs:
            if mine(x, z):
                B.hollow_log(m, x - cx0, z, L.level(x, z))
        for x, z in self.boulders:
            if mine(x, z):
                B.boulder(m, x - cx0, z, L.level(x, z), .62 + .09 * ((x * 13 + z) % 4))
        for x, z, s in self.mushrooms:
            if mine(x, z):
                B.mushrooms(m, x - cx0, z, L.level(*self.at(x, z)), s)
        for x, z in FLOATING:
            if mine(x, z) and L.surf[z][x] in L.WATER:
                h, lx = L.level(x, z), x - cx0
                m.flat("ef_ripple", lx - .18, z - .18, lx + 1.18, z + 1.18, h + .036)
                B.solid(m, lx + .5, z + .5, h, [(.45, 0), (.43, .22)], "ef_stone", "ef_rings")


def pine(m, x, z, h, s, near):
    m.flat("ef_root", x - s, z - s * .85, x + s, z + s * .95, h + .025)
    if near:
        m.quad("ef_trunk", (x - .16 * s, h + .95 * s, z + .1), (x - .24 * s, h, z + .2), (x + .24 * s, h, z + .2), (x + .16 * s, h + .95 * s, z + .1), [(0, 0), (0, 1), (1, 1), (1, 0)])
    for rad, y, mat, tilt in ((1.08, .95, "ef_pine", .34), (.88, 1.58, "ef_pine", .38), (.68, 2.18, "ef_pine", .42), (.46, 2.74, "ef_pine_t", .46)):
        a, b = rad * s, y * s + h
        m.quad(mat, (x - a, b + a * tilt, z - a * .6), (x - a, b - a * tilt, z + a * .6), (x + a, b - a * tilt, z + a * .6), (x + a, b + a * tilt, z - a * .6), [(0, 0), (0, 1), (1, 1), (1, 0)])


def butt(m, x, z, h, k):
    """The stump of an ordinary tree, with two or three red mushrooms at its foot."""
    m.flat("ef_root", x - .62, z - .5, x + .62, z + .6, h + .023)
    B.solid(m, x, z, h, [(.46, 0), (.34, .22), (.32, .52)], "ef_bark", "ef_rings", 8)
    for dx, dz, s in ((.44, .30, 1.0), (.60, .14, .75), (-.42, .36, .85))[:2 + k % 2]:
        m.box("ef_cap", x + dx - .03, h, z + dz - .03, x + dx + .03, h + .17 * s, z + dz + .03)
        B.solid(m, x + dx, z + dz, h + .13 * s, [(.13 * s, 0), (.08 * s, .08 * s)], "ef_redcap", "ef_redcap", 6)


def stump(m, x, z, r, h):
    """The forest's giant stumps: hexagonal tiers, each shading the one below."""
    tiers = [(x + 2.58, z + 3.08, 0, .96, 1.76, 1.70), (x + 1.24, z + 2.0, 0, 1.72, 1.78, 1.72), (x + 2.82, z + .9, 0, 2.66, 2.12, 2.06)] if r == 3 else \
        [(x + 1.70, z + 1.92, 0, .78, 1.42, 1.36), (x + .80, z + .72, 0, 1.54, 1.52, 1.46)]
    for cx, cz, _, _, rb, _ in tiers:
        m.flat("ef_root", cx - rb * 1.1, cz - rb * 1.08, cx + rb * 1.1, cz + rb * 1.1, h + .022)
    for i, (cx, cz, y0, y1, rb, rt) in enumerate(tiers):
        B.solid(m, cx, cz, h, [(rb, y0), (rt, y1)], "ef_log", "ef_rings", n=6, planar_shade=True)
        for ux, uz, _, _, ub, _ in tiers[i + 1:]:
            c = B._clip_poly_convex(B._hex_pts(ux + .1, uz + .16, ub * 1.06), B._hex_pts(cx, cz, rt * .92))
            if len(c) >= 3:
                sx, sz, sy = sum(p[0] for p in c) / len(c), sum(p[1] for p in c) / len(c), h + y1 + .016
                for p, q in zip(c, c[1:] + c[:1]):
                    m.tri("ef_rings", (sx, sy, sz), (q[0], sy, q[1]), (p[0], sy, p[1]), [(.04, .5), (.06, .5), (.04, .52)])
