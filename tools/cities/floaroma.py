#!/usr/bin/env python3
"""Floaroma Town (MAP_032, MAP_033): the flower beds grown again on the shared lawn, and the gatehouse path.

The builder starts from the original chunks and reads the original flower planes tile by tile, so
every drift keeps its place and colour: blue, purple, pink and yellow where Platinum put them. What
goes is the mint rectangle under each bed. In its place each tile gets a cut-out mound of leaves and
blooms lying straight on the lawn, smaller and looser at a drift's edge, with a swaying spray of
taller stems towards the middle. Nothing blocks a tile that didn't before: the fields are still
walked through, and the sprays stay below a player's waist.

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
COLOURS = {                                 # Platinum's own bloom colours, shaded either side
    "b": ("blue", "2c5290 477fbd 74a9d8 9fc2e2 fff6bd"),
    "p": ("purple", "50427a 7565a3 9d8bc9 b3a4d2 fff6bd"),
    "r": ("pink", "b04a44 de7b73 ffb4b4 ffe0da fff6bd"),
    "y": ("yellow", "9c7d1c d5b431 f6e67b fbf0b4 b96a2e"),
}
LEAF = "000000 173f2a 205c38 2a7044 35834e 42975a 63bd69"
# Places the story uses, in MAP_032 tiles: no new planting stands in them. The night scene has
# Alice, Cyrus and the player at (171..173, 664..665), Garius walking down from the flower shop
# and out east along z 662, and the cue that starts it across z 669.
SCENE = {(x, z) for x in range(10, 27) for z in range(21, 28)} | {(x, z) for x in range(7, 15) for z in range(27, 31)}
PEOPLE = {(6, 10), (10, 5), (16, 16), (10, 19), (23, 11), (19, 21), (8, 16), (5, 17)}   # MAP_032 object events, Alden included


# ------------------------------------------------------------------ pictures

def _paint(img, cx, cy, rx, ry, ang, colour, point=0.0):
    """One ellipse, pointed at the ends when point is set, which is how the leaves and petals are shaped."""
    h, w = img.shape
    yy, xx = np.mgrid[:h, :w].astype(float)
    dx, dy = xx - cx, yy - cy
    along = (dx * math.cos(ang) + dy * math.sin(ang)) / rx
    across = (-dx * math.sin(ang) + dy * math.cos(ang)) / ry
    img[(np.abs(along) ** (2 - point) + across ** 2) < 1] = colour


def _line(img, a, b, colour, width=1.0):
    h, w = img.shape
    yy, xx = np.mgrid[:h, :w].astype(float)
    vx, vy = b[0] - a[0], b[1] - a[1]
    t = np.clip(((xx - a[0]) * vx + (yy - a[1]) * vy) / (vx * vx + vy * vy or 1), 0, 1)
    img[np.hypot(xx - a[0] - vx * t, yy - a[1] - vy * t) < width / 2] = colour


def _bloom(img, cx, cy, r, rng, base=7):
    """A simple open bloom at Platinum's scale: pale petals over a mid tone, and a cream eye."""
    turn = rng.uniform(0, 6.28)
    _paint(img, cx, cy + r * .16, r * 1.02, r * .92, 0, 1)                   # its shade on the leaves
    for k in range(6):
        a = turn + k * 6.28 / 6
        px, py = cx + math.cos(a) * r * .52, cy + math.sin(a) * r * .52
        _paint(img, px, py, r * .62, r * .50, a, base + 1, .4)
    for k in range(6):
        a = turn + k * 6.28 / 6
        px, py = cx + math.cos(a) * r * .46, cy + math.sin(a) * r * .46 - r * .07
        _paint(img, px, py, r * .44, r * .33, a, base + 2, .4)
    _paint(img, cx, cy, r * .30, r * .27, 0, base + 4 if base < 12 else 11)
    img[int(round(cy)), int(round(cx))] = base

def _leaves(img, cx, cy, rad, rng, n=46, flat=.92):
    """A low mound of leaves with a lobed outline. The dark leaves go down first, the lit ones on top."""
    lobes = [(cx + math.cos(a) * rad * rng.uniform(.45, .72), cy + math.sin(a) * rad * flat * rng.uniform(.45, .72), rad * rng.uniform(.34, .48))
             for a in [i * 6.28 / 7 + rng.uniform(-.3, .3) for i in range(7)]] + [(cx, cy, rad * .62)]
    for x, y, r in lobes:
        _paint(img, x, y + 1.2, r, r * flat, 0, 1)                            # the contact shade under the mound
    for x, y, r in lobes:
        _paint(img, x, y, r, r * flat, 0, 2)
    for i in range(n):
        x, y, r = lobes[rng.randrange(len(lobes))]
        a, d = rng.uniform(0, 6.28), rng.uniform(0, r * .85)
        px, py = x + math.cos(a) * d, y + math.sin(a) * d * flat
        tone = 2 + (d < r * .6) + (rng.random() < .22)
        _paint(img, px, py, rng.uniform(2.6, 4.2), rng.uniform(1.1, 1.7), a + rng.uniform(-.5, .5), min(5, tone), .8)
        if rng.random() < .5:                                                 # a vein, so a leaf isn't a blob
            _line(img, (px - math.cos(a) * 2, py - math.sin(a) * 2), (px + math.cos(a) * 2.4, py + math.sin(a) * 2.4), 2, .8)
    
    return lobes


def _clump(rng):
    """One tile of bed seen from above: leaves to the edges, blooms gathered unevenly over them."""
    img = np.zeros((32, 32), int)
    _leaves(img, 15.5, 15.5, 15.0, rng)
    turn = rng.uniform(0, 6.28)
    placed = [(15.5 + rng.uniform(-2, 2), 15.5 + rng.uniform(-2, 2))]
    for i in range(5):
        a = turn + i * 6.28 / 5 + rng.uniform(-.34, .34)
        d = rng.uniform(8.0, 10.8)
        placed.append((15.5 + math.cos(a) * d, 15.5 + math.sin(a) * d * .94))
    for x, y in sorted(placed, key=lambda p: p[1]):
        _bloom(img, x, y, rng.uniform(3.7, 4.5), rng, 7)   # a white one here and there
    for _ in range(4):                                                                    # buds, so the bed isn't all open
        x, y = rng.uniform(4, 28), rng.uniform(4, 28)
        if img[int(y), int(x)]:
            _paint(img, x, y, 1.6, 2.0, .4, 8, .7)
    return img


def _spray(rng):
    """The tall stems of a drift's middle, seen from the south: stems fanning from a leafy foot."""
    img = np.zeros((32, 32), int)
    heads = []
    for i in range(6):
        x = 5.0 + i * 4.4 + rng.uniform(-1.2, 1.2)
        y = rng.uniform(6.0, 10.5) + abs(x - 16) * .28                        # tallest in the middle of the spray too
        heads.append((x, y))
        bend = (x + (16 - x) * .35, (y + 31) / 2)
        _line(img, (16 + (x - 16) * .18, 31), bend, 2, 1.3)
        _line(img, bend, (x, y + 2), 3, 1.1)
        for t in (.38, .62):                                                  # a leaf pair up each stem
            px, py = 16 + (x - 16) * t, 31 + (y - 31) * t
            _paint(img, px + rng.choice((-2.4, 2.4)), py, 3.0, 1.2, rng.uniform(-.7, -.2) if px < 16 else rng.uniform(.2, .7), rng.choice((3, 4, 5)), .8)
    _leaves(img, 15.5, 29.5, 13.5, rng, 30, .34)                              # the foot, squashed by the view
    for x, y in sorted(heads, key=lambda p: -p[1]):
        _bloom(img, x, y, rng.uniform(4.2, 5.2), rng, 7)
    for x, y in heads[::3]:
        _bloom(img, x + rng.uniform(-3, 3), y + rng.uniform(6, 9), rng.uniform(3.2, 4.0), rng)
    return img


def _sway(img, amount):
    """One frame of the sway: the tops lean a texel, the feet don't move, the two variants out of phase."""
    out = np.zeros_like(img)
    for half, sign in ((0, 1), (32, -1)):
        for y in range(32):
            shift = round(amount * sign * (1 - y / 31) ** 1.6)
            out[y, half:half + 32] = np.roll(img[y, half:half + 32], shift)
            if shift > 0:
                out[y, half:half + shift] = 0
            elif shift < 0:
                out[y, half + 32 + shift:half + 32] = 0
    return out


def _vine(rng):
    img = np.zeros((32, 32), int)
    for k in range(3):                                                        # stems winding the way the card runs
        pts = [(2 + i * 3.5, 16 + math.sin(i * 1.15 + k * 2.1) * (5 + k * 3)) for i in range(9)]
        for a, b in zip(pts, pts[1:]):
            _line(img, a, b, 2, 1.4)
    for _ in range(80):
        x, y = rng.uniform(3, 29), 16 + rng.uniform(-11, 11)
        _paint(img, x, y, rng.uniform(2.4, 3.8), 1.3, rng.uniform(0, 3.14), rng.choice((2, 3, 4, 4, 5)), .8)
    for x, y in ((6, 10), (12, 19), (17, 8), (21, 17), (27, 11), (9, 25), (25, 24)):
        _bloom(img, x, y, rng.uniform(3.6, 4.6), rng, rng.choice((7, 7, 12)))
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
    for i, (key, (name, blooms)) in enumerate(COLOURS.items()):
        pal = f"{LEAF} {blooms} a8957a e6ddc8 fbf7ea fff2c8"
        rng = random.Random(700 + i * 37)
        out[f"flo_{name}"] = kit.tex(np.hstack([_clump(rng) for _ in range(4)]), pal, "cut")
        up = np.hstack([_spray(rng), _spray(rng)])
        out[f"flo_{name}_up"] = kit.tex(up, pal, "cut", frames=[up, _sway(up, 1.4), up, _sway(up, -1.4)], ticks=22)
    scatter = np.zeros((16, 64), int)
    for i in range(4):
        rng = random.Random(900 + i)
        cell = scatter[:, i * 16:(i + 1) * 16]
        for _ in range(9):
            _paint(cell, rng.uniform(3, 13), rng.uniform(3, 13), 2.2, .9, rng.uniform(0, 3.14), rng.choice((3, 4, 5)), .8)
        for x, y in ((5, 6), (11, 10), (8, 3)):
            _bloom(cell, x, y, 2.7, rng)
    # the scatter cells share a palette, so their blooms are re-coloured by cell below through separate pictures
    for i, (key, (name, blooms)) in enumerate(COLOURS.items()):
        out[f"flo_{name}_lo"] = kit.tex(scatter[:, i * 16:(i + 1) * 16], f"{LEAF} {blooms} a8957a e6ddc8 fbf7ea fff2c8", "cut")
    rng = random.Random(515)
    out["flo_vine"] = kit.tex(np.hstack([_vine(rng), _vine(rng)]),
                              f"{LEAF} b04a44 de7b73 ffb4b4 ffe0da fff6bd 5b4c8a 8373b4 b4a4e6 fff6bd", "cut")
    wood = "33220f 4c3419 684a26 846339 a07c4c b99a68 e8dcc0 4a4238"
    out["flo_wood"] = kit.tex(_wood(), wood)
    yy, xx = np.mgrid[:16, :16].astype(float)
    alpha = np.clip((1 - np.hypot((xx - 7.5) / 7.5, (yy - 7.5) / 7.5)) * 46, 0, 17).astype(int)
    out["flo_shade"] = kit.tex(1 + 8 * alpha, "000000 14301e", "soft")
    return out


# ------------------------------------------------------------------ drawing

def _flat(p, mat, x, z, w, y, u=(0, 1), flip=0, d=None):
    a, b = u[::-1] if flip & 1 else u
    c, e = (1, 0) if flip & 2 else (0, 1)
    p.flat(mat, x - w / 2, z - (d or w) / 2, x + w / 2, z + (d or w) / 2, y,
           uv=[(a, c), (a, e), (b, e), (b, c)], div=(1, 1))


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
    """-> (the flower colour of each tile Platinum planted, the ground picture under each tile)."""
    beds, ground = {}, {}
    for me in chunk.meshes:
        mat = me["material"]
        colour = mat[6] if mat.startswith("t3_fl_") and mat[6] in COLOURS else None
        for kind in ("tris", "quads"):
            for f in me.get(kind, []):
                pts = [me["positions"][i] for i in f]
                if max(q[1] for q in pts) - min(q[1] for q in pts) > .1:
                    continue
                xz = [(q[0], q[2]) for q in pts]
                for x in range(max(0, int(min(q[0] for q in xz))), min(32, math.ceil(max(q[0] for q in xz)))):
                    for z in range(max(0, int(min(q[1] for q in xz))), min(32, math.ceil(max(q[1] for q in xz)))):
                        if _inside(x + .5, z + .5, xz):
                            (beds.__setitem__((x, z), colour) if colour else ground.__setitem__((x, z), mat))
    return beds, ground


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


def plant(p, beds, ground, permissions, town):
    """The beds themselves, then the blossoms that have wandered onto the lawn beside them."""
    depth = _depth(beds)
    for (x, z), colour in sorted(beds.items()):
        rng = random.Random(x * 131 + z * 17 + (500 if town else 0))
        d, name, variant = depth[x, z], COLOURS[colour][0], rng.randrange(4)
        if d == 1 and rng.random() < .06:
            continue                                                          # the outline breaks here and there
        w = (1.14, 1.34, 1.44)[min(d, 3) - 1] * rng.uniform(.84, 1.16)
        cx, cz = x + .5 + rng.uniform(-.13, .13), z + .5 + rng.uniform(-.13, .13)
        _flat(p, f"flo_{name}", cx, cz, w, Y + .035 + rng.randrange(5) * .006,
              (variant / 4, (variant + 1) / 4), rng.randrange(4))
        if rng.random() < (.22, .58, .8)[min(d, 3) - 1] and not (town and (x, z) in PEOPLE | {(a, b + 1) for a, b in PEOPLE}):
            h = min(.74, .34 + d * .12) * rng.uniform(.9, 1.1)
            _card(p, f"flo_{name}_up", cx + rng.uniform(-.16, .16), Y + .02, z + rng.uniform(.42, .72),
                  h * 1.25, h, (variant % 2 / 2, variant % 2 / 2 + .5) if rng.random() < .5 else (variant % 2 / 2 + .5, variant % 2 / 2))
    for (x, z), colour in sorted(beds.items()):                               # drifts mingle where they meet
        rng = random.Random(x * 37 + z * 211 + (300 if town else 0))
        for a, b in ((1, 0), (0, 1)):
            other = beds.get((x + a, z + b))
            if other and other != colour and rng.random() < .8:
                _flat(p, f"flo_{COLOURS[other][0]}_lo", x + .5 + a * .42 + rng.uniform(-.15, .15),
                      z + .5 + b * .42 + rng.uniform(-.15, .15), rng.uniform(.7, 1.0), Y + .075, (0, 1), rng.randrange(4))
                _flat(p, f"flo_{COLOURS[colour][0]}_lo", x + .5 + a * .75 + rng.uniform(-.15, .15),
                      z + .5 + b * .75 + rng.uniform(-.15, .15), rng.uniform(.6, .9), Y + .078, (0, 1), rng.randrange(4))
    for x in range(32):
        for z in range(32):
            if (x, z) in beds or permissions[z][x] & 0x8000 or (town and (x, z) in SCENE):
                continue
            if town and ((z in (18, 19, 20, 21, 27, 28, 29) and x < 28) or (x in (10, 11, 12, 15, 16, 17, 19, 20, 21, 23, 24, 25) and z > 10)):
                continue
            near = [beds[a, b] for a in range(x - 1, x + 2) for b in range(z - 1, z + 2) if (a, b) in beds]
            rng = random.Random(x * 71 + z * 113 + (900 if town else 0))
            if not near or not ground.get((x, z), "").startswith(("ngrass", "t3_fl_g")) or rng.random() < .18:
                continue
            _flat(p, f"flo_{COLOURS[near[rng.randrange(len(near))]][0]}_lo",
                  x + .5 + rng.uniform(-.25, .25), z + .5 + rng.uniform(-.25, .25), rng.uniform(.55, .85),
                  Y + .03, (0, 1), rng.randrange(4))


def gate_arrival(p):
    """The sand path from the gatehouse door to the town lane, and the flower arch over it."""
    # the town's own pictures at the town's own scale: a sand centre with scalloped grass edges
    p.flat("nsand", 0, 19, 11, 20, Y + .018, uv=[(0, 0), (0, 1), (11, 1), (11, 0)], div=(11, 1))
    p.flat("nsandp", 0, 18, 11, 19, Y + .018, uv=[(0, .99), (0, .51), (5.5, .51), (5.5, .99)], div=(11, 1))
    p.flat("nsandp", 0, 20, 11, 21, Y + .018, uv=[(0, .51), (0, .99), (5.5, .99), (5.5, .51)], div=(11, 1))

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

    for x0, z0 in ((2.6, 15), (3.4, 16.5)):                                   # the meadow path bends round the arch leg
        p.flat("nsand", x0, z0, x0 + 1, z0 + 2.2, Y + .019, uv=[(0, 0), (0, 2), (1, 2), (1, 0)], div=(1, 2))
        p.flat("nsandp", x0 - .7, z0, x0, z0 + 2.2, Y + .019, uv=[(0, .99), (1, .99), (1, .51), (0, .51)], div=(1, 2))
        p.flat("nsandp", x0 + 1, z0, x0 + 1.7, z0 + 2.2, Y + .019, uv=[(0, .51), (1, .51), (1, .99), (0, .99)], div=(1, 2))


def shop_and_plots(p):
    """Window boxes under the flower shop's three windows, and nothing else at the shop."""
    for i, x in enumerate((18.98, 20.50, 22.12)):
        p.box("flo_wood", 1.30, .24, .30, Y + 2.28, x, 10.72)
        _flat(p, ("flo_pink", "flo_yellow", "flo_purple")[i], x, 10.72, 1.25, Y + 2.56, (i / 4, i / 4 + .25), d=.34)
        _card(p, ("flo_pink_up", "flo_yellow_up", "flo_purple_up")[i], x, Y + 2.42, 10.82, 1.05, .62, (0, .5))

def build_chunk(map_id, defs, town):
    chunk = Chunk(map_id)
    beds, ground = _original(chunk)
    if town:
        later = mapdata.unpack(city_kit.stock_bytes(city_kit.DATA.format(map_id), "origin/main"))
        chunk.permissions = mapdata.read_permissions(later["permissions"])    # the gatehouse collision stays
        for x in range(11):                                                   # the path to the door crosses the blue drift's south edge
            for z in (18, 19, 20):
                beds.pop((x, z), None)
        beds.pop((5, 17), None)
        for t, c in {**{(x, 22): "p" for x in range(26, 30)}, **{(x, 23): "y" for x in range(27, 30)},
                     **{(x, 25): "p" for x in range(19, 23)}, **{(28, z): "y" for z in range(17, 20)}}.items():
            beds.setdefault(t, c)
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
    plant(p, beds, ground, chunk.permissions, town)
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
