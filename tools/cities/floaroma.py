#!/usr/bin/env python3
"""Floaroma Town (MAP_032, MAP_033): the flower beds grown again on the shared lawn, and the gatehouse path.

The builder starts from the original chunks and reads the original flower planes tile by tile, so
every drift keeps its place and colour: blue, purple, pink and yellow where Platinum put them. The
flowers are Platinum's design redrawn: three round blooms to a tile in its own colours, floating just
above a small light sprig, with the lawn showing between them. Rows are staggered and a few clusters
cross over where two colours meet, so the fields don't read as a grid. Dense leaf mounds were tried
and dropped: the owner found they looked off. Nothing blocks a tile that didn't before.

MAP_032 also keeps the later collision along its west edge, where the Verity Bluffs gatehouse now
comes through the cliff (tools/verity_bluffs/vb_dress.py, town_gate). This file adds the town's
share of that arrival: a flower arch over the warp tiles, a short sand path in the town's own
pictures joining the north-south lane.

  ~/.venvs/desmume/bin/python tools/cities/floaroma.py [--check]
"""
from __future__ import annotations

import argparse
import math
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import city_kit  # noqa: E402
from city_kit import Chunk, ROOT, kit, mapdata  # noqa: E402

Y = 4.0                                     # the lawn, as the original chunks draw it
COLOURS = {                                 # Platinum's own bloom colours, with a shade under them and a light on top
    "b": ("blue", "3d78b8 5294d5 8bc5ee aedbf6 fff6bd eec86a"),
    "p": ("purple", "68589c 8373b4 b4a4e6 cabdf2 fff6bd eec86a"),
    "r": ("pink", "bf5a55 de7b73 ffb4b4 ffcdca fff6bd eec86a"),
    "y": ("yellow", "b08f22 d5b431 f6e67b fdf1a0 ffffff f0b860"),
}


# ------------------------------------------------------------------ pictures

def _paint(img, cx, cy, rx, ry, ang, colour, point=0.0):
    """One ellipse, pointed at the ends when point is set, which is how the leaves and petals are shaped."""
    h, w = img.shape
    yy, xx = np.mgrid[:h, :w].astype(float)
    dx, dy = xx - cx, yy - cy
    along = (dx * math.cos(ang) + dy * math.sin(ang)) / rx
    across = (-dx * math.sin(ang) + dy * math.cos(ang)) / ry
    img[(np.abs(along) ** (2 - point) + across ** 2) < 1] = colour


# One open bloom, 16 texels to a tile as Platinum draws them: 1 shade, 2 rim, 3 petal, 4 light, 5 eye, 6 the eye's shade.
BLOOMS = [["..2332..", "23344332", "23455432", "23356332", ".233332.", "..1221.."],
          ["..233..", ".23443.", "2345542", "2335632", ".23332.", "..121.."]]
# Where a cluster's three blooms sit. Every other cluster leans the other way.
CLUSTERS = [[(1, 0, 0), (8, 2, 0), (3, 6, 0)], [(0, 2, 0), (7, 0, 0), (6, 6, 1)],
            [(2, 1, 1), (8, 3, 0), (2, 7, 0)], [(1, 3, 0), (8, 1, 1), (7, 7, 0)]]
# The sprigs under them: 8 dark, 9 mid, a light, 7 the soft shade on the lawn.
SPRIGS = [["................", "................", "................", "................",
           "...8......8.....", ".89a8..8.8a98...", "8aa9a88a8a9aa8..", ".899a98a9a998...",
           "..7889898988 7..".replace(" ", ""), "...7789998 77...".replace(" ", ""), ".....78887......", "......777.......",
           "................", "................", "................", "................"],
          ["................", "................", "................", "................",
           ".....8.....8....", "...89a8.8.8a98..", "..8a9aa8a8a9aa8.", "...899a9a89a998.",
           "...788989898877.", ".....7899987....", "......78887.....", ".......777......",
           "................", "................", "................", "................"]]


def _stamp(img, rows, x, y):
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch != "." and 0 <= x + i < img.shape[1] and 0 <= y + j < img.shape[0]:
                img[y + j, x + i] = int(ch, 16)


def _clusters(lean=0):
    """The four clusters side by side. lean: how many texels the blooms nod, two clusters one way and two the other."""
    img = np.zeros((16, 64), int)
    for v, blooms in enumerate(CLUSTERS):
        cell = img[:, v * 16:v * 16 + 16]
        for x, y, kind in blooms:
            _stamp(cell, BLOOMS[kind], x + (lean if v % 2 else -lean) * (y < 6), y)
    return img


def _wood():
    """Weathered boards for the arch, the barrow and the berry plots' edges."""
    img = np.zeros((32, 32), int)
    rng = np.random.RandomState(41)
    for b in range(4):
        x0 = b * 8
        img[:, x0:x0 + 8] = 3 + b % 2
        img[:, x0] = 1
        img[:, x0 + 1] = 5
        img[:, x0 + 7] = 2
        for _ in range(9):
            x, y = x0 + rng.randint(2, 7), rng.randint(0, 28)
            img[y:y + rng.randint(3, 9), x] = rng.choice((2, 4, 5))
        y = rng.randint(4, 27)                                                # a knot a board
        _paint(img, x0 + 4, y, 1.7, 2.4, 0, 2)
        _paint(img, x0 + 4, y, .8, 1.2, 0, 1)
    return img


def textures():
    out = {}
    still, left, right = _clusters(), _clusters(-1), _clusters(1)
    for name, blooms in COLOURS.values():
        out[f"flo_{name}"] = kit.tex(still, f"000000 {blooms}", "cut", frames=[still, left, still, right], ticks=26)
    leaf = np.zeros((16, 32), int)
    for v, rows in enumerate(SPRIGS):
        _stamp(leaf[:, v * 16:v * 16 + 16], [r.ljust(16, ".")[:16] for r in rows], 0, 0)
    out["flo_leaf"] = kit.tex(leaf, "000000 000000 000000 000000 000000 000000 000000 5cb377 2f9457 46a968 74c987", "cut")
    wood = "33220f 4c3419 684a26 846339 a07c4c b99a68 e8dcc0 4a4238"
    out["flo_wood"] = kit.tex(_wood(), wood)
    return out


# ------------------------------------------------------------------ drawing

def _card(p, mat, x, y, z, w, h, u=(0, 1), lean=.14, yaw=0):
    """An upright cut-out facing the camera, tipped back a little and lit like the ground it grows from."""
    with p.at(x, y, z, yaw=yaw):
        p.quad(mat, (-w / 2, h, -lean), (-w / 2, 0, 0), (w / 2, 0, 0), (w / 2, h, -lean),
               [(u[0], 0), (u[0], 1), (u[1], 1), (u[1], 0)], (0, 1, 0))


def _inside(px, pz, pts):
    c = False
    for (x1, z1), (x2, z2) in zip(pts, pts[1:] + pts[:1]):
        if (z1 > pz) != (z2 > pz) and px < (x2 - x1) * (pz - z1) / (z2 - z1) + x1:
            c = not c
    return c


def _original(chunk):
    """-> the flower colour of each tile Platinum planted."""
    beds = {}
    for me in chunk.meshes:
        mat = me["material"]
        colour = mat[6] if mat.startswith("t3_fl_") and mat[6] in COLOURS else None
        if not colour:
            continue
        for kind in ("tris", "quads"):
            for f in me.get(kind, []):
                pts = [me["positions"][i] for i in f]
                if max(q[1] for q in pts) - min(q[1] for q in pts) > .1:
                    continue
                xz = [(q[0], q[2]) for q in pts]
                for x in range(max(0, int(min(q[0] for q in xz))), min(32, math.ceil(max(q[0] for q in xz)))):
                    for z in range(max(0, int(min(q[1] for q in xz))), min(32, math.ceil(max(q[1] for q in xz)))):
                        if _inside(x + .5, z + .5, xz):
                            beds[x, z] = colour
    return beds


def _depth(beds):
    """How far each tile stands from the edge of its own drift, counting a colour change as an edge."""
    depth, frontier = {}, [t for t, c in beds.items() if any(beds.get((t[0] + a, t[1] + b)) != c for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
    for t in frontier:
        depth[t] = 1
    while frontier:
        nxt = []
        for x, z in frontier:
            for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                t = (x + a, z + b)
                if t in beds and beds[t] == beds[x, z] and t not in depth:
                    depth[t] = depth[x, z] + 1
                    nxt.append(t)
        frontier = nxt
    return depth


def plant(p, beds, town):
    """Platinum's beds: a cluster a tile, floating just above its sprig, in rows that are staggered so they don't read as a grid."""
    depth = _depth(beds)

    def cluster(x, z, colour, rng, dx=0.0):
        v, f = rng.randrange(4), rng.randrange(2)
        jx, jz = dx + rng.uniform(-.07, .07), rng.uniform(-.06, .06)
        u = (v / 4, (v + 1) / 4)
        p.flat("flo_leaf", x + jx, z + jz, x + 1 + jx, z + 1 + jz, Y + .03 + rng.randrange(3) * .004,
               uv=[(f / 2, 0), (f / 2, 1), (f / 2 + .5, 1), (f / 2 + .5, 0)], div=(1, 1))
        p.flat(f"flo_{COLOURS[colour][0]}", x + jx, z + jz + .12, x + 1 + jx, z + 1.12 + jz, Y + .40 + rng.randrange(4) * .006,
               uv=[(u[0], 0), (u[0], 1), (u[1], 1), (u[1], 0)], div=(1, 1))

    for (x, z), colour in sorted(beds.items()):
        rng = random.Random(x * 131 + z * 17 + (500 if town else 0))
        others = [beds[t] for t in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)) if beds.get(t, colour) != colour]
        if others and rng.random() < .22:
            colour = rng.choice(others)                                       # drifts mingle where they meet
        elif depth[x, z] == 1 and not others and rng.random() < .05:
            continue                                                          # the outline breaks here and there
        cluster(x, z, colour, rng, .2 if z % 2 else -.2)


def gate_arrival(p):
    """The sand path from the gatehouse door to the town lane, and the flower arch over it."""
    # the town's own pictures at the town's own scale: a sand centre with scalloped grass edges
    p.flat("nsand", 0, 19, 11, 20, Y + .018, uv=[(0, 0), (0, 1), (11, 1), (11, 0)], div=(11, 1))
    p.flat("nsandp", 0, 18, 10, 19, Y + .018, uv=[(0, .99), (0, .51), (5, .51), (5, .99)], div=(10, 1))
    p.flat("nsandp", 0, 20, 10, 21, Y + .018, uv=[(0, .51), (0, .99), (5, .99), (5, .51)], div=(10, 1))
    p.flat("nsand", 10, 18.5, 11, 20.5, Y + .019, uv=[(0, 0), (0, 2), (1, 2), (1, 0)], div=(1, 2))   # open where it meets the lane


def joins(p):
    """The lane carried under both town arches, so no grass gap splits Floaroma from its routes."""
    p.flat("nsand", 11, 28, 12, 36.2, Y + .018, uv=[(0, 0), (0, 6.6), (1, 6.6), (1, 0)], div=(1, 7))
    p.flat("nsandp", 10, 28, 11, 36.2, Y + .018, uv=[(0, .99), (3.3, .99), (3.3, .51), (0, .51)], div=(1, 7))
    p.flat("nsandp", 12, 28, 13, 36.2, Y + .018, uv=[(0, .51), (3.3, .51), (3.3, .99), (0, .99)], div=(1, 7))
    p.flat("nsand", 27, 20, 33.6, 22, Y + .018, uv=[(0, 0), (0, 2), (6.6, 2), (6.6, 0)], div=(7, 2))
    p.flat("nsandp", 27, 19, 33.6, 20, Y + .018, uv=[(0, .99), (0, .51), (3.3, .51), (3.3, .99)], div=(7, 1))
    p.flat("nsandp", 27, 22, 33.6, 23, Y + .018, uv=[(0, .51), (0, .99), (3.3, .99), (3.3, .51)], div=(7, 1))
    for x, z0, z1 in ((20, 11, 20), (16, 21, 26), (24, 21, 26)):              # worn spurs to the shop, Center and south-east house
        p.flat("nsand", x, z0, x + 1, z1, Y + .016, uv=[(0, 0), (0, z1 - z0), (1, z1 - z0), (1, 0)], div=(1, z1 - z0))
        p.flat("nsandp", x - 1, z0, x, z1, Y + .016, uv=[(0, .99), ((z1 - z0) / 2, .99), ((z1 - z0) / 2, .51), (0, .51)], div=(1, z1 - z0))
        p.flat("nsandp", x + 1, z0, x + 2, z1, Y + .016, uv=[(0, .51), ((z1 - z0) / 2, .51), ((z1 - z0) / 2, .99), (0, .99)], div=(1, z1 - z0))

    # south lane and door aprons: the Centre, the south-east house, the Mart and the middle house
    for x, z0, z1 in ((16, 26, 29), (24, 26, 29), (24, 17, 20), (11, 14, 17)):
        p.flat("nsand", x, z0, x + 1, z1, Y + .018, uv=[(0, 0), (0, z1 - z0), (1, z1 - z0), (1, 0)], div=(1, z1 - z0))
        p.flat("nsandp", x - 1, z0, x, z1, Y + .018, uv=[(0, .99), ((z1 - z0) / 2, .99), ((z1 - z0) / 2, .51), (0, .51)], div=(1, z1 - z0))
        p.flat("nsandp", x + 1, z0, x + 2, z1, Y + .018, uv=[(0, .51), ((z1 - z0) / 2, .51), ((z1 - z0) / 2, .99), (0, .99)], div=(1, z1 - z0))

    p.flat("nsand", 2, -1, 3, 15, Y + .018, uv=[(0, 0), (0, 7), (1, 7), (1, 0)], div=(1, 7))
    p.flat("nsandp", 1, -1, 2, 15, Y + .018, uv=[(0, .99), (3.5, .99), (3.5, .51), (0, .51)], div=(1, 7))
    p.flat("nsandp", 3, -1, 4, 15, Y + .018, uv=[(0, .51), (3.5, .51), (3.5, .99), (0, .99)], div=(1, 7))

    p.flat("nsand", 12, 27.4, 26, 28.4, Y + .017, uv=[(0, 0), (0, 1), (14, 1), (14, 0)], div=(14, 1))
    p.flat("nsandp", 12, 26.9, 26, 27.4, Y + .017, uv=[(0, .99), (0, .51), (7, .51), (7, .99)], div=(14, 1))
    p.flat("nsandp", 12, 28.4, 26, 28.9, Y + .017, uv=[(0, .51), (0, .99), (7, .99), (7, .51)], div=(14, 1))

    for x0, z0, n in ((2.6, 15, 2.2), (3.4, 16.5, 1.95)):                                   # the meadow path bends round the arch leg
        p.flat("nsand", x0, z0, x0 + 1, z0 + n, Y + .019, uv=[(0, 0), (0, 2), (1, 2), (1, 0)], div=(1, 2))
        p.flat("nsandp", x0 - .7, z0, x0, z0 + n, Y + .019, uv=[(0, .99), (1, .99), (1, .51), (0, .51)], div=(1, 2))
        p.flat("nsandp", x0 + 1, z0, x0 + 1.7, z0 + n, Y + .019, uv=[(0, .51), (1, .51), (1, .99), (0, .99)], div=(1, 2))


def shop_and_plots(p):
    """Window boxes under the flower shop's three windows, and nothing else at the shop."""
    for i, x in enumerate((18.98, 20.50, 22.12)):
        p.box("flo_wood", 1.30, .24, .30, Y + 2.28, x, 10.72)
        for k, dx in enumerate((-.32, .32)):
            _card(p, ("flo_pink", "flo_yellow", "flo_purple")[i], x + dx, Y + 2.38, 10.88, .66, .62, (k / 4, k / 4 + .25))

def build_chunk(map_id, defs, town):
    chunk = Chunk(map_id)
    beds = _original(chunk)
    if town:
        later = mapdata.unpack(city_kit.stock_bytes(city_kit.DATA.format(map_id), "origin/main"))
        chunk.permissions = mapdata.read_permissions(later["permissions"])    # the gatehouse collision stays
        for x in range(11):                                                   # the path to the door crosses the blue drift's south edge
            for z in (18, 19, 20):
                beds.pop((x, z), None)
        beds.pop((5, 17), None)
        for x in range(10, 27):                                               # the south lane and its aprons
            for z in (27, 28, 29):
                beds.pop((x, z), None)
        for x, z0, z1 in ((20, 11, 20), (16, 21, 29), (24, 17, 29), (11, 14, 17)):
            for z in range(z0, z1):
                for xx in (x - 1, x, x + 1):
                    beds.pop((xx, z), None)
        for z in range(0, 20):                                                 # a worn way to the meadow gate
            [beds.pop((x, z), None) for x in (1, 2, 3)]                                               # the lawn pocket Garius stands in to talk to Alden
        
    if town:
        arch = next(me for me in chunk.meshes if me["material"] == "lambert28")
        clone = {"material": "lambert28", "positions": [], "uvs": [], "colors": [], "normals": [], "tris": [], "quads": []}
        for kind in ("tris", "quads"):
            for f in arch.get(kind, []):
                pts = [arch["positions"][i] for i in f]
                if min(q[0] for q in pts) < 20:
                    continue                                  # Platinum's east arch, whole
                base = len(clone["positions"])
                for i in f:
                    x, y, z = arch["positions"][i]
                    clone["positions"].append((x - 29.0, y, z - 2.06))
                    clone["uvs"].append(arch["uvs"][i])
                    clone["colors"].append(arch["colors"][i])
                    clone["normals"].append(arch["normals"][i])
                clone[kind].append(list(range(base, base + len(f))))
        chunk.meshes.append(clone)
        chunk.permissions[16][2] = chunk.permissions[21][2] = 0x8000   # the arch legs
    grass = next(m["name"] for m in chunk.materials.values() if m.get("texture") == "ngrass")
    for me in chunk.meshes:
        if me["material"].startswith("t3_fl_g"):
            me["material"] = grass                                            # the same ground, in the shared lawn
    chunk.drop(lambda mat, c, pts: mat.startswith("t3_fl_") and not mat.startswith("t3_fl_g"))
    if town:
        chunk.drop(lambda mat, c, pts: mat == "lambert28" and c[1] < 4.2 and c[0] > 5)   # the arches' hard ground shadows
    own = dict(defs)
    own["nsand"] = {**own["nsand"], "palette": "sandset"}
    for m in list(chunk.materials.values()):                                  # the town's sand pictures, with their real palettes
        if m.get("texture") in ("nsand", "nsandp", "ngrass"):
            own[m["texture"]] = {**m, "name": m["texture"]}
    p = kit.Piece(own)
    plant(p, beds, town)
    if town:
        gate_arrival(p)
        joins(p)
        shop_and_plots(p)
    else:
        p.flat("nsand", 20, 1, 21, 5, Y + .018, uv=[(0, 0), (0, 6), (1, 6), (1, 0)], div=(1, 6))
        p.flat("nsandp", 19, 1, 20, 5, Y + .018, uv=[(0, .99), (3, .99), (3, .51), (0, .51)], div=(1, 6))
        p.flat("nsandp", 21, 1, 22, 5, Y + .018, uv=[(0, .51), (3, .51), (3, .99), (0, .99)], div=(1, 6))
        p.flat("nsandp", 19, 0, 22, 1.2, Y + .019, uv=[(0, .99), (0, .51), (1.5, .51), (1.5, .99)], div=(3, 1))
    chunk.add(p)
    return chunk.pack()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    with city_kit.locked():
        blob, defs, moving = city_kit.texture_set("008", textures(), "flo_")
        out = {ROOT / city_kit.SETS.format("008"): blob,
               kit.ANIMATIONS: city_kit.moving_pictures(moving, "flo_"),
               ROOT / city_kit.DATA.format("032"): build_chunk("032", defs, True),
               ROOT / city_kit.DATA.format("033"): build_chunk("033", defs, False)}
        city_kit.write_or_check(out, a.check)


if __name__ == "__main__":
    main()
