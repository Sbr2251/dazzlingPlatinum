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
    "b": ("blue", "315f9e 5294d5 8bc5ee cfe8fb fff6bd"),
    "p": ("purple", "5b4c8a 8373b4 b4a4e6 dcd2f6 fff6bd"),
    "r": ("pink", "b04a44 de7b73 ffb4b4 ffe0da fff6bd"),
    "y": ("yellow", "9c7d1c d5b431 f6e67b fbf0b4 b96a2e"),
}
LEAF = "000000 245c40 2d7a50 37895c 429862 4da85e 63bd69"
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
    for i in range(6):
        a = turn + i * 6.28 / 6 + rng.uniform(-.28, .28)
        d = rng.uniform(8.0, 10.8)
        placed.append((15.5 + math.cos(a) * d, 15.5 + math.sin(a) * d * .94))
    for x, y in sorted(placed, key=lambda p: p[1]):
        _bloom(img, x, y, rng.uniform(4.2, 5.1), rng, 7)   # a white one here and there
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
    for _ in range(34):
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
        if d == 1 and rng.random() < .07:
            continue                                                          # the outline breaks here and there
        w = (1.14, 1.34, 1.44)[min(d, 3) - 1] * rng.uniform(.94, 1.06)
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
            near = [beds[a, b] for a in range(x - 1, x + 2) for b in range(z - 1, z + 2) if (a, b) in beds]
            rng = random.Random(x * 71 + z * 113 + (900 if town else 0))
            if not near or not ground.get((x, z), "").startswith(("ngrass", "t3_fl_g")) or rng.random() < .45:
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
    a, b, top = (1.05, 17.58), (3.55, 20.42), 2.45
    for x, z in (a, b):                                                       # the arch stands angled to the lane, as garden arches do
        _flat(p, "flo_shade", x, z + .12, 1.05, Y + .028, d=.85)
        p.box("flo_wood", .38, .32, .38, Y, x, z)
        p.box("flo_wood", .30, top + .32, .30, Y, x, z)
        p.box("flo_wood", .34, .15, .34, Y + top + .18, x, z)
    yaw = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))
    for i in range(9):
        t0, t1 = i / 9, (i + 1) / 9
        pts = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, top + .32 + math.sin(t * math.pi) * .60) for t in (t0, t1)]
        (xa, za, ya), (xb, zb, yb) = pts
        run = math.hypot(xb - xa, zb - za)
        with p.at((xa + xb) / 2, Y + (ya + yb) / 2, (za + zb) / 2, yaw=yaw, pitch=-math.degrees(math.atan2(yb - ya, run))):
            p.box("flo_wood", .34, .34, math.hypot(run, yb - ya) + .10, -.17)
            p.box("flo_wood", .14, .48, math.hypot(run, yb - ya) + .05, -.42)  # a board under the beam, for the garland
    for i, t in enumerate((.05, .22, .4, .58, .76, .95)):                     # blossom along the whole curve
        x, z = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        y = Y + top + .10 + math.sin(t * math.pi) * .60
        _card(p, "flo_vine", x + .10, y - .55, z + .16, 1.25, 1.15, (i % 2 / 2, i % 2 / 2 + .5), lean=.10)
    _card(p, "flo_vine", b[0], Y + .55, b[1] + .17, .95, 1.9, (.5, 1), lean=.05)
    _card(p, "flo_vine", a[0] + .08, Y + .75, a[1] + .14, .85, 1.6, (0, .5), lean=.05)


def joins(p):
    """The lane carried under both town arches, so no grass gap splits Floaroma from its routes."""
    p.flat("nsand", 11, 28, 12, 34.6, Y + .018, uv=[(0, 0), (0, 6.6), (1, 6.6), (1, 0)], div=(1, 7))
    p.flat("nsandp", 10, 28, 11, 34.6, Y + .018, uv=[(0, .99), (3.3, .99), (3.3, .51), (0, .51)], div=(1, 7))
    p.flat("nsandp", 12, 28, 13, 34.6, Y + .018, uv=[(0, .51), (3.3, .51), (3.3, .99), (0, .99)], div=(1, 7))
    p.flat("nsand", 27, 20, 33.6, 21, Y + .018, uv=[(0, 0), (0, 1), (6.6, 1), (6.6, 0)], div=(7, 1))
    p.flat("nsandp", 27, 19, 33.6, 20, Y + .018, uv=[(0, .99), (0, .51), (3.3, .51), (3.3, .99)], div=(7, 1))
    p.flat("nsandp", 27, 21, 33.6, 22, Y + .018, uv=[(0, .51), (0, .99), (3.3, .99), (3.3, .51)], div=(7, 1))

def shop_and_plots(p):
    """One flower cart east of the flower shop, big enough to read as what it is."""
    x, z = 18.35, 13.65
    _flat(p, "flo_shade", x, z + .14, 1.9, Y + .028, d=1.25)
    with p.at(x, Y, z, yaw=-10):
        p.box("flo_wood", 1.42, .12, .82, .48)
        for s in (-1, 1):
            p.box("flo_wood", 1.42, .34, .08, .58, z=s * .41)
            p.box("flo_wood", .08, .34, .82, .58, x=s * .71)
            p.box("flo_wood", .08, .08, .85, .38, x=s * .48, z=-.78)          # handles
            with p.at(s * .58, .27, .22, roll=90):
                p.tube("flo_wood", [(.29, -.045), (.29, .045)], n=12, rate=(.2, .2), cap="flo_wood")
        p.box("flo_wood", .09, .48, .09, 0, x=0, z=-.32)
        _flat(p, "flo_pink", -.28, 0, 1.0, .86, (0, .25), d=.8)
        _flat(p, "flo_yellow", .36, 0, .9, .88, (.25, .5), d=.78)
        _card(p, "flo_pink_up", -.30, .74, .14, .92, .74, (0, .5))
        _card(p, "flo_yellow_up", .36, .74, .02, .82, .66, (.5, 1))
        _card(p, "flo_purple_up", .02, .78, -.16, .76, .70, (0, .5))

def build_chunk(map_id, defs, town):
    chunk = Chunk(map_id)
    beds, ground = _original(chunk)
    if town:
        later = mapdata.unpack(city_kit.stock_bytes(city_kit.DATA.format(map_id), "origin/main"))
        chunk.permissions = mapdata.read_permissions(later["permissions"])    # the gatehouse collision stays
        for x in range(11):                                                   # the path to the door crosses the blue drift's south edge
            for z in (18, 19, 20):
                beds.pop((x, z), None)
        beds.pop((5, 17), None)                                               # the lawn pocket Garius stands in to talk to Alden
        
    grass = next(m["name"] for m in chunk.materials.values() if m.get("texture") == "ngrass")
    for me in chunk.meshes:
        if me["material"].startswith("t3_fl_g"):
            me["material"] = grass                                            # the same ground, in the shared lawn
    chunk.drop(lambda mat, c, pts: mat.startswith("t3_fl_") and not mat.startswith("t3_fl_g"))
    own = dict(defs)
    for m in list(chunk.materials.values()):                                  # the town's sand pictures, with their real palettes
        if m.get("texture") in ("nsand", "nsandp"):
            own[m["texture"]] = {**m, "name": m["texture"]}
    p = kit.Piece(own)
    plant(p, beds, ground, chunk.permissions, town)
    if town:
        gate_arrival(p)
        joins(p)
        shop_and_plots(p)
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
