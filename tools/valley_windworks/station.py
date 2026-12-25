"""The power station outside: a white and red-brick turbine hall at the top of the climb, with its dome and forecourt.

Coordinates (the contract): the origin is the middle of the door tile at plan.OUT["door"], which puts it at plan x 49.5
and the front wall's foot at z = 0, facing +z (south), with y = 0 the forecourt. The building stays symmetrical about
the door, so its outer walls sit at x = -5.75 and +5.75 (plan 43.75..55.25). The building doesn't use the full
depth -- the wings end at z = -5.05 and the hall at z = -5.75 -- because a seven-tile-deep roof swallows the front from
the game's camera, and nothing behind the station can be seen. Only the canopy (to z = +0.85), the entrance steps
(to z = +0.95) and the contact shadow come south of the footprint. forecourt() uses the same origin
and fills the ground south and east of the building, x -8.6..8.7, z -1.6..5.1, keeping the walk from the grand steps
(x -2..2) clear.

The door recess is exactly x -1.0..1.0, y 0..2.2, opening in the z = 0 wall with painted double doors at its back, z = -0.42.
Model 69, the opening door prop, belongs with its middle at x = 0 and its face a touch inside the wall, about z = -0.08.

What the old Windworks had stays: white walls and pilasters, red brick panels, a yellow band under the roof, gold insulators
on the roof, and a white dome on a blue skirt. The massing steps up in three heights: hipped wing roofs at 4.8, the hall and its parapet at 5.4, and a glazed drum
carrying the dome to 8.2, with a little gold rotor over it. The camera looks down at 45-60 degrees, so the roof does
as much work as the front; vertical north faces aren't drawn at all, which is how the whole thing fits its budget.
"""
from __future__ import annotations

import math

import numpy as np

import kit

# --------------------------------------------------------------------------------------------------------------- textures
# Small pictures, about 32 texels to a tile, with shadows pulled towards blue-violet and the white walls sharing the dome's cool shadow colours.
# Every edge is placed by hand; the only variation inside a material is a fixed pattern of tones, never noise.


class _Px:
    """A little canvas of colour numbers."""

    def __init__(self, w, h, c=0):
        self.a = np.full((h, w), c, int)
        self.w, self.h = w, h

    def r(self, x, y, w, h, c):
        x0, y0 = max(0, x), max(0, y)
        self.a[y0:min(self.h, y + h), x0:min(self.w, x + w)] = c
        return self

    def p(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.a[y, x] = c
        return self

    def frame(self, x, y, w, h, c, t=1):
        return self.r(x, y, w, t, c).r(x, y + h - t, w, t, c).r(x, y, t, h, c).r(x + w - t, y, t, h, c)

    def disc(self, cx, cy, rad, c, ry=None):
        ry = rad if ry is None else ry
        for y in range(int(cy - ry - 1), int(cy + ry + 2)):
            for x in range(int(cx - rad - 1), int(cx + rad + 2)):
                if ((x - cx) / rad) ** 2 + ((y - cy) / ry) ** 2 <= 1:
                    self.p(x, y, c)
        return self

    def line(self, x0, y0, x1, y1, c, t=1):
        n = max(abs(x1 - x0), abs(y1 - y0), 1) * 2
        for i in range(n + 1):
            x, y = round(x0 + (x1 - x0) * i / n), round(y0 + (y1 - y0) * i / n)
            self.r(x, y, t, t, c)
        return self


def _arch(cx, spring, rad, foot):
    """Whether a pixel lies inside an arch: a semicircle on straight sides."""
    return lambda x, y: (abs(x - cx) <= rad and spring <= y <= foot) or (x - cx) ** 2 + (y - spring) ** 2 <= rad ** 2 and y <= spring


def _glass(px, inside, top, foot, shine=0.35):
    """Teal glass with a sky reflection and warm light low down, painted into whatever shape `inside` allows.

    Colours, in every glass palette here: 5 deep, 6 teal, 7 mid, 8 pale, 9 shine, 10 amber dark, 11 amber, 12 amber pale."""
    for y in range(px.h):
        for x in range(px.w):
            if not inside(x, y):
                continue
            t = (y - top) / max(1, foot - top)
            c = 7 if t < .30 else 6 if t < .66 else 5
            if t > .74:                                          # the hall's lamps, low down
                c = 10 if t < .84 else 11 if t < .94 else 12
            d = (x - y * .55) / px.w                             # one broad diagonal reflection
            if abs(d - shine) < .07 and t < .72:
                c = 9 if abs(d - shine) < .035 else 8
            px.p(x, y, c)


def _bricks(px, x0, y0, x1, y1, course=4, long=10):
    """Red bricks in cream mortar. Colours: 1 mortar shade, 2 mortar, 3..7 brick tones, 8 sunlit top edge, 9 deep shade."""
    px.r(x0, y0, x1 - x0, y1 - y0, 2)
    tones = (5, 4, 6, 5, 3, 6, 4, 5, 6, 4, 5, 7)
    row = 0
    for y in range(y0, y1, course):
        off = (row % 2) * (long // 2)
        for x in range(x0 - long, x1, long):
            a, b = max(x0, x + off + 1), min(x1, x + off + long)
            if b <= a:
                continue
            c = tones[(row * 5 + (x // long) * 7) % len(tones)]
            px.r(a, y + 1, b - a, min(course - 1, y1 - y - 1), c)
            px.r(a, y + 1, b - a, 1, min(8, c + 2))              # a lit top edge on every brick
        px.r(x0, y, x1 - x0, 1, 1)
        row += 1


def textures():
    """{name: kit.tex(...)} for the station and its forecourt, about 26 KB of VRAM all told."""
    out = {}

    # plain colours, four by four, for trim and small parts: 0 white 1 off-white 2 tan 3 ochre / 4 deep teal 5 teal 6 blue
    # 7 slate / 8 dark slate 9 ink 10 gold 11 brass / 12 brick 13 deep green 14 stone 15 pale grey
    col = _Px(16, 16)
    for i in range(16):
        col.r((i % 4) * 4, (i // 4) * 4, 4, 4, i)
    out["ww_scol"] = kit.tex(col.a, "ffffff f0f4f8 c8af87 d99a35 1d4c5e 2a7985 33639d 46586e "
                                    "2b3446 1b2030 e8b33f a5792c 9d4634 2e5d3a 99a1a9 e6ecf3", two_sided=True)

    wall = _Px(64, 64, 2)                                        # white ashlar, two tiles to a repeat
    for row in range(4):
        for k in range(-1, 3):
            x, y = k * 32 + (row % 2) * 16, row * 16
            tone = (4, 5, 4, 6, 5, 4)[(row * 3 + k) % 6]
            wall.r(x + 1, y + 1, 31, 15, tone)
            wall.r(x + 1, y + 1, 31, 2, 7)                      # each block catches the light on top
            wall.r(x + 1, y + 14, 31, 2, 3)
            wall.r(x + 30, y + 1, 2, 15, 3)
    out["ww_swall"] = kit.tex(wall.a, "7086ab 94a9c4 b8c8da d4e0e8 eef3f7 f6f9fb fcfdfe ffffff ffffff")

    panel = _Px(32, 64, 9)                                       # one recessed brick panel, fitted to a bay
    _bricks(panel, 2, 2, 30, 62)
    panel.r(0, 0, 32, 3, 9).r(0, 0, 3, 64, 9)                   # the recess shades its top and left
    panel.r(0, 61, 32, 3, 10).r(29, 0, 3, 64, 10)                # and catches light along the foot and right
    panel.r(3, 3, 26, 2, 0).r(3, 3, 2, 58, 0)
    out["ww_spanel"] = kit.tex(panel.a, "472430 c3b2a4 e4d8cc 93362c b44632 c95a3c d96e46 e8895a f5b07c 5a2b32 f4f7fa")

    brick = _Px(64, 32, 2)                                       # plain brickwork for low walls and planters
    _bricks(brick, 0, 0, 64, 32, course=4, long=11)
    out["ww_sbrick"] = kit.tex(brick.a, "472430 c3b2a4 e4d8cc 93362c b44632 c95a3c d96e46 e8895a f5b07c 5a2b32 f4f7fa")

    pil = _Px(32, 64, 4)                                         # a pilaster: capital, fluted shaft, foot
    for x in range(32):
        c = 2 if x < 2 else 7 if x < 8 else 6 if x < 22 else 4 if x < 28 else 2
        pil.r(x, 0, 1, 64, c)
    for x in (9, 15, 21):                                        # flutes
        pil.r(x, 10, 2, 44, 4).r(x + 2, 10, 1, 44, 7)
    pil.r(0, 0, 32, 3, 8).r(0, 3, 32, 2, 2).r(0, 5, 32, 3, 6).r(2, 8, 28, 2, 2)
    pil.disc(15.5, 6.5, 3, 9, ry=2)                              # a teal boss on the capital
    pil.r(2, 54, 28, 2, 2).r(0, 56, 32, 3, 6).r(0, 59, 32, 2, 2).r(0, 61, 32, 3, 1)
    out["ww_spil"] = kit.tex(pil.a, "5f7496 8ca2c0 b4c5da d7e2ee eef3f8 f7fafc fcfdfe ffffff ffffff 25616e")

    base = _Px(64, 32, 2)                                        # blue-grey stone base course
    for k in range(4):
        x = k * 16
        base.r(x + 1, 6, 15, 20, (4, 5, 4, 5)[k])
        base.r(x + 1, 6, 15, 2, 6).r(x + 14, 6, 2, 20, 3)
    base.r(0, 0, 64, 3, 7).r(0, 3, 64, 2, 5).r(0, 5, 64, 1, 1)  # chamfered top
    base.r(0, 26, 64, 2, 2).r(0, 28, 64, 4, 0)                  # and a dark foot where it meets the ground
    out["ww_sbase"] = kit.tex(base.a, "2b2f42 3e445c 525b74 68738c 808ca2 99a4b6 b8c0cc d9dee2")

    corn = _Px(64, 32, 3)                                        # the yellow band, with a white crown over it
    corn.r(0, 0, 64, 4, 10).r(0, 4, 64, 2, 8).r(0, 6, 64, 2, 1)
    corn.r(0, 8, 64, 3, 7)                                       # lit top of the frieze
    for x in range(0, 64, 8):                                    # dentils
        corn.r(x + 1, 11, 5, 9, 6).r(x + 1, 11, 5, 2, 7).r(x + 5, 11, 1, 9, 2).r(x + 6, 11, 2, 9, 1)
    for x in range(4, 64, 16):                                   # teal diamonds between them, the station's motif
        for i in range(4):
            corn.r(x - i, 22 + i, 1 + 2 * i, 1, 11)
            corn.r(x - (3 - i), 26 + i, 1 + 2 * (3 - i), 1, 11)
    corn.r(0, 20, 64, 1, 2).r(0, 29, 64, 1, 6).r(0, 30, 64, 2, 0)
    out["ww_scorn"] = kit.tex(corn.a, "4a3230 7a4c26 a06a26 c0862d d99a35 e8b33f f2c85e f8dc8f b8c8da e6eef5 ffffff 1f5a68")

    glass_pal = "000000 77869e b9c7d8 e4ecf4 f8fbfc 173a4c 1f5a6c 2a7a86 4ea3a8 bfe6dd b5762e eaa83f ffd98a 1b2c3c f2c85e fff6e0"
    win = _Px(32, 64, 0)                                         # a tall arched window in a white surround (cut)
    outer, inner = _arch(15.5, 15, 14, 59), _arch(15.5, 15, 11.5, 57)
    for y in range(64):
        for x in range(32):
            if outer(x, y):
                win.p(x, y, 4 if x < 10 else 3 if x < 22 else 2)
    _glass(win, inner, 5, 57)
    for y in range(64):                                          # a shaded reveal inside the surround
        for x in range(32):
            if inner(x, y) and not inner(x - 1, y):
                win.p(x, y, 13)
            if inner(x, y) and not inner(x, y - 1):
                win.p(x, y, 13)
    win.r(15, 6, 2, 52, 13)                                      # mullions
    for y in (15, 28, 41):
        win.r(4, y, 24, 2, 13)
    for a in (-50, -25, 25, 50):                                 # spokes in the arch
        win.line(15, 15, 15 + round(10 * math.sin(math.radians(a))), 15 - round(10 * math.cos(math.radians(a))), 13, 2)
    for i in range(5):                                           # ochre keystone
        win.r(13 - i // 2, i, 6 + i, 1, 14 if i else 15)
    win.r(0, 59, 32, 2, 15).r(0, 61, 32, 2, 3).r(2, 63, 28, 1, 1)   # sill
    out["ww_swin"] = kit.tex(win.a, glass_pal, kind="cut", lit=False)

    big = _Px(64, 64, 0)                                         # the hall window: the great turbine glowing behind glass
    outer, inner = _arch(31.5, 31, 30, 61), _arch(31.5, 31, 26, 59)
    for y in range(64):
        for x in range(64):
            if outer(x, y):
                big.p(x, y, 4 if x < 20 else 3 if x < 45 else 2)
    _glass(big, inner, 5, 59, shine=.18)
    cx, cy, rad = 31.5, 34, 17                                   # the turbine, dark against the light
    for i in range(72):
        a = math.radians(i * 5)
        big.r(round(cx + rad * math.cos(a)) - 1, round(cy + rad * math.sin(a)) - 1, 3, 3, 13)
    for k in range(3):
        a = math.radians(90 + k * 120 + 18)
        for t in range(3, 16):
            w = 4 if t < 8 else 3 if t < 12 else 2
            big.r(round(cx + t * math.cos(a)) - w // 2, round(cy - t * math.sin(a)) - w // 2, w, w, 13)
    big.disc(cx, cy, 3.5, 13).disc(cx - 1, cy - 1, 1.5, 14)
    for y in range(64):
        for x in range(64):
            if inner(x, y) and (not inner(x - 1, y) or not inner(x, y - 1)):
                big.p(x, y, 13)
    for x in (18, 31, 44):                                       # mullions in front of it
        big.r(x, 8, 2, 52, 13)
    big.r(6, 31, 52, 2, 13).r(6, 47, 52, 2, 13)
    for a in (-60, -30, 30, 60):
        big.line(31, 31, 31 + round(26 * math.sin(math.radians(a))), 31 - round(26 * math.cos(math.radians(a))), 13, 2)
    # mullions stopped at the arch: anything outside the surround goes back to a hole
    big.a = np.where(np.array([[bool(outer(x, y)) for x in range(64)] for y in range(64)]), big.a, 0)
    for i in range(6):
        big.r(28 - i // 2, i, 8 + i, 1, 14 if i else 15)
    big.r(0, 61, 64, 2, 15).r(0, 63, 64, 1, 3)
    out["ww_swin2"] = kit.tex(big.a, glass_pal, kind="cut", lit=False)

    pane = _Px(32, 32, 13)                                       # one pane of the glazed drum
    _glass(pane, lambda x, y: 3 <= x <= 28 and 3 <= y <= 28, 3, 28, shine=.3)
    pane.frame(0, 0, 32, 32, 4, 2).frame(2, 2, 28, 28, 13, 1)
    pane.r(0, 0, 32, 2, 15).r(15, 2, 2, 28, 13)
    out["ww_sglass"] = kit.tex(pane.a, glass_pal, lit=False)

    roof = _Px(64, 64, 3)                                        # slate-blue standing seams, two tiles to a repeat
    for k in range(4):
        x = k * 16
        roof.r(x, 0, 16, 64, (4, 3, 5, 4)[k])
        roof.r(x, 0, 2, 64, 1).r(x + 2, 0, 2, 64, 6).r(x + 14, 0, 2, 64, 2)
        for y in ((0, 32), (16, 48), (8, 40), (24, 56))[k]:      # panel joints, staggered
            roof.r(x, y, 16, 1, 1).r(x + 2, y + 1, 12, 1, 6)
        for y in range(6, 64, 16):                               # seam clips
            roof.r(x + 1, y, 4, 2, 7)
    out["ww_sroof"] = kit.tex(roof.a, "1e3350 27496e 2f5c86 3a6d97 4a82a8 6398b8 86b2c6 b8d2dc")

    dome = _Px(64, 32, 5)                                        # white dome panels: ribs, courses, rivets
    for k in range(4):
        x = k * 16
        for i in range(16):
            dome.r(x + i, 0, 1, 32, 1 if i < 2 else 7 if i < 5 else 6 if i < 10 else 5 if i < 14 else 3)
    for y, c in ((6, 2), (14, 2), (23, 2)):
        dome.r(0, y, 64, 2, c).r(0, y - 2, 64, 2, 7)
        for x in range(5, 64, 8):
            dome.p(x, y + 3, 3)
    dome.r(0, 29, 64, 3, 3)
    out["ww_sdome"] = kit.tex(dome.a, "4c5f84 7086ab 94a9c4 b8c8da d4e0e8 e8eff2 f6f8f6 fffffc")

    door = _Px(64, 64, 0)                                        # the closed double doors at the back of the recess
    door.r(0, 0, 64, 64, 1)
    for s in (0, 32):
        door.r(s + 2, 2, 28, 62, 3)
        door.r(s + 2, 2, 3, 62, 4).r(s + 27, 2, 3, 62, 2)
        _glass(door, lambda x, y, s=s: s + 6 <= x <= s + 25 and 6 <= y <= 50, -24, 50, shine=.5)   # mostly warm light
        door.frame(s + 5, 5, 22, 47, 13, 2)
        door.r(s + 15, 5, 2, 47, 13).r(s + 5, 19, 22, 2, 13).r(s + 5, 36, 22, 2, 13)
        door.r(s + 4, 56, 24, 6, 14).r(s + 4, 56, 24, 2, 15)      # brass kick plate
    door.r(31, 0, 2, 64, 0)
    for x in (27, 35):                                           # long brass pulls
        door.r(x, 28, 2, 20, 14).r(x, 28, 1, 20, 15)
    door.r(0, 0, 64, 3, 0)
    out["ww_sdoor"] = kit.tex(door.a, "1c2c3e 2c4258 2a6a7c 38909c 5fb4bc 173a4c 1f5a6c 2a7a86 4ea3a8 bfe6dd "
                                      "d98a34 f4bc4e ffe0a0 1e3448 c08c30 f8d876", lit=False)

    sign = _Px(64, 32, 1)                                        # teal plaque with the turbine mark
    sign.frame(0, 0, 64, 32, 4, 2).frame(2, 2, 60, 28, 5, 1)
    sign.disc(15, 15, 10, 4)
    for k in range(3):
        a = math.radians(90 + k * 120 + 15)
        sign.line(15, 14, 15 + round(8 * math.cos(a)), 14 - round(8 * math.sin(a)), 1, 3)
    sign.r(14, 14, 3, 10, 1).disc(15, 14, 2, 6)
    for y, w in ((9, 30), (15, 24), (20, 27)):                   # lettering, read as lines at game size
        x = 30
        while x < 30 + w:
            sign.r(x, y, 3, 3, 4)
            x += 5
    out["ww_ssign"] = kit.tex(sign.a, "10222e 1d4c5e 256a76 2f7d88 e9dcbf d99a35 f8dc8f")

    leaf = _Px(64, 64, 1)                                        # clipped hedge: leaf clusters, lit from the top left
    clusters = [(x + (8 if (y // 16) % 2 else 0), y) for y in range(8, 72, 16) for x in range(0, 72, 16)]
    for cx, cy in clusters:
        leaf.disc(cx % 64, cy % 64, 10, 2, ry=8)
    for cx, cy in clusters:
        leaf.disc((cx - 2) % 64, (cy - 2) % 64, 7, 3, ry=6)
        leaf.disc((cx - 4) % 64, (cy - 4) % 64, 4, 4, ry=3)
        leaf.p((cx - 6) % 64, (cy - 5) % 64, 5)
    for cx, cy in ((12, 20), (38, 8), (54, 34), (20, 50), (46, 58), (6, 42)):
        leaf.disc(cx, cy, 2, 6).p(cx, cy, 7)
    out["ww_sleaf"] = kit.tex(leaf.a, "1d3d24 27542f 32703c 3f8a48 55a656 7cc46e f2c85e fff2cc")

    metal = _Px(32, 32, 4)                                       # pale galvanised ducting
    metal.r(0, 0, 32, 3, 6).r(0, 28, 32, 4, 2).r(0, 0, 2, 32, 1).r(2, 0, 2, 32, 6).r(30, 0, 2, 32, 2)
    metal.r(0, 14, 32, 2, 3).r(0, 16, 32, 1, 6)
    for x in (6, 15, 24):
        metal.p(x, 5, 1).p(x, 25, 1)
    out["ww_smetal"] = kit.tex(metal.a, "2b3446 46536a 647389 8593a6 a7b2bf c6ced6 e2e8ec")

    vent = _Px(32, 32, 5)                                        # a louvred vent
    vent.frame(0, 0, 32, 32, 5, 3).r(3, 3, 26, 26, 0)
    for y in range(5, 28, 5):
        vent.r(4, y, 24, 3, 3).r(4, y, 24, 1, 4).r(4, y + 3, 24, 1, 0)
    vent.r(15, 3, 2, 26, 5)
    out["ww_svent"] = kit.tex(vent.a, "141a28 2b3446 46536a 647389 93a2b2 c6ced6")

    ins = _Px(32, 32, 1)                                         # ribbed insulator with a gold cap, as the old roof had
    for y in range(10, 30, 5):
        ins.r(0, y, 32, 3, 3).r(0, y, 32, 1, 4).r(0, y + 3, 32, 2, 0)
    ins.r(0, 0, 32, 10, 6).r(0, 0, 32, 3, 8).r(0, 8, 32, 2, 5)
    for x in range(32):                                          # the cylinder's own shading, on top of the light's
        if x % 16 in (14, 15, 0):
            ins.a[:, x] = np.where(ins.a[:, x] >= 5, 5, 0)
    out["ww_sins"] = kit.tex(ins.a, "171c2a 2b3446 3d4a63 57678a 8296b2 a5792c e8b33f f2c85e ffe9a8")

    tr = _Px(64, 64, 4)                                          # a transformer tank: fins, door, warning plate
    tr.r(0, 0, 64, 5, 6).r(0, 5, 64, 2, 2).r(0, 58, 64, 6, 1)
    for x in list(range(4, 24, 5)) + list(range(42, 62, 5)):
        tr.r(x, 10, 2, 44, 2).r(x + 2, 10, 2, 44, 6)
    tr.r(25, 10, 15, 44, 5).frame(25, 10, 15, 44, 1, 2)
    tr.r(36, 28, 2, 8, 1)
    for i in range(7):                                           # ochre warning triangle
        tr.r(32 - i, 14 + i, 1 + 2 * i, 1, 7)
    tr.r(32, 16, 1, 4, 0)
    tr.r(27, 44, 11, 6, 8).r(29, 46, 7, 1, 9).r(29, 48, 5, 1, 9)
    out["ww_strans"] = kit.tex(tr.a, "1c2632 3c4e54 556b70 71888a 8fa6a2 b0c2ba d2ded4 f0c24e 1d4c5e bfe6dd")

    lad = _Px(32, 64, 0)                                         # a caged ladder (cut)
    lad.r(9, 0, 3, 64, 2).r(20, 0, 3, 64, 1)
    for y in range(3, 64, 7):
        lad.r(11, y, 10, 2, 3).r(11, y + 2, 10, 1, 1)
    for y in range(6, 64, 16):                                   # safety hoops
        lad.r(4, y, 24, 2, 4).r(4, y, 2, 6, 4).r(26, y, 2, 6, 4)
    lad.r(4, 0, 2, 64, 4).r(26, 0, 2, 64, 4)
    out["ww_slad"] = kit.tex(lad.a, "000000 2b3446 647389 a7b2bf d99a35", kind="cut")

    flag = _Px(32, 32, 0)                                        # the station flag, swallow-tailed (cut)
    for y in range(4, 28):
        edge = 31 - (10 if 12 <= y < 20 else 0) - abs(y - 16) // 6
        flag.r(2, y, edge - 1, 1, 1)
    flag.r(2, 4, 29, 3, 2).r(2, 24, 27, 4, 3)
    flag.disc(13, 15, 8, 4)
    for k in range(3):
        a = math.radians(90 + k * 120 + 15)
        flag.line(13, 14, 13 + round(6 * math.cos(a)), 14 - round(6 * math.sin(a)), 1, 3)
    flag.r(12, 14, 3, 8, 1).disc(13, 14, 2, 5)
    out["ww_sflag"] = kit.tex(flag.a, "000000 1d6a76 2f97a2 d99a35 f4ead2 f8dc8f", kind="cut")

    sh = np.zeros((32, 32), int)                                 # contact shadow: a rounded rectangle, soft at the edges
    for y in range(32):
        for x in range(32):
            d = min(x, 31 - x, y, 31 - y) / 6.0
            corner = 1.0
            for cx, cy in ((6, 6), (25, 6), (6, 25), (25, 25)):
                if (x - cx) * (1 if cx < 16 else -1) < 0 and (y - cy) * (1 if cy < 16 else -1) < 0:
                    corner = min(corner, max(0.0, (9 - math.hypot(x - cx, y - cy)) / 6.0))
            sh[y, x] = 8 * round(15 * min(1.0, d) * corner)
    out["ww_sshade"] = kit.tex(sh, "232a3d", kind="soft", lit=False)
    return out


# --------------------------------------------------------------------------------------------------------------- geometry
# Faces are named f front (+z), b back, e east (+x), w west, t top, u underside. Hidden faces simply aren't drawn.

def _uv_cell(i):
    return [((i % 4 + .5) / 4, (i // 4 + .5) / 4)] * 4


def blk(p, x0, x1, y0, y1, z0, z1, mat="ww_scol", cell=None, top=None, top_cell=None, front=None, front_uv=None,
        faces="fewt", uv="tile", rate=.5):
    """A box between two corners. uv: "tile" repeats the picture at `rate` to a tile, "band" stretches it over the height
    only, "fit" fits it to each face. A cell picks a plain colour out of ww_scol."""
    side = {
        "f": ((x0, y1, z1), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), x1 - x0),
        "b": ((x1, y1, z0), (x1, y0, z0), (x0, y0, z0), (x0, y1, z0), x1 - x0),
        "e": ((x1, y1, z1), (x1, y0, z1), (x1, y0, z0), (x1, y1, z0), z1 - z0),
        "w": ((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1), z1 - z0),
    }
    for f in faces:
        if f in side:
            *pts, w = side[f]
            ru = 1 / w if uv == "fit" else rate
            rv = (y1 - y0) * rate if uv == "tile" else 1.0
            uvs = _uv_cell(cell) if cell is not None else [(0, 0), (0, rv), (w * ru, rv), (w * ru, 0)]
            m = mat
            if f == "f" and front:
                m, uvs = front, front_uv or ((0, 0), (0, 1), (1, 1), (1, 0))
            p.quad(m, *pts, uvs)
        elif f == "t":
            m = top or mat
            if top_cell is not None or (top is None and cell is not None):
                uvs, m = _uv_cell(cell if top_cell is None else top_cell), "ww_scol"
            else:
                uvs = [(x0 * rate, z0 * rate), (x0 * rate, z1 * rate), (x1 * rate, z1 * rate), (x1 * rate, z0 * rate)]
            p.quad(m, (x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0), uvs, (0, 1, 0))
        elif f == "u":
            uvs = _uv_cell(cell) if cell is not None else [(0, 0), (0, 1), (1, 1), (1, 0)]
            p.quad(mat, (x0, y0, z1), (x0, y0, z0), (x1, y0, z0), (x1, y0, z1), uvs, (0, -1, 0))


def face_f(p, mat, x0, x1, y0, y1, z, uvs=((0, 0), (0, 1), (1, 1), (1, 0))):
    p.quad(mat, (x0, y1, z), (x0, y0, z), (x1, y0, z), (x1, y1, z), uvs, (0, 0, 1))


def face_side(p, mat, x, z0, z1, y0, y1, east=True, uvs=((0, 0), (0, 1), (1, 1), (1, 0))):
    """A flat picture on an east or west wall; z0 is the north end."""
    if east:
        p.quad(mat, (x, y1, z1), (x, y0, z1), (x, y0, z0), (x, y1, z0), uvs, (1, 0, 0))
    else:
        p.quad(mat, (x, y1, z0), (x, y0, z0), (x, y0, z1), (x, y1, z1), uvs, (-1, 0, 0))


def shadow(p, x0, x1, z0, z1, y=.02):
    p.quad("ww_sshade", (x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0), n=(0, 1, 0))


def cyl(p, mat, x, y, z, rings, n=8, rate=(.25, 1.0), cap=False, smooth=True, cell=None, cap_cell=None):
    """A turned piece through [(radius, height)], capped, in a picture or one plain colour."""
    with p.at(x, y, z):
        run = 0.0
        for (r0, y0), (r1, y1) in zip(rings, rings[1:]):
            step = math.hypot(r1 - r0, y1 - y0)
            up = (r0 - r1) / (step or 1)
            for i in range(n):
                t, q = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
                pt = lambda a, r, h: (math.sin(a) * r, h, math.cos(a) * r)  # noqa: E731
                nr = lambda a: (math.sin(a) * (1 - up * up) ** .5, up, math.cos(a) * (1 - up * up) ** .5)  # noqa: E731
                uvs = _uv_cell(cell) if cell is not None else [(i * rate[0], -(run + step) * rate[1]),
                        (i * rate[0], -run * rate[1]), ((i + 1) * rate[0], -run * rate[1]),
                        ((i + 1) * rate[0], -(run + step) * rate[1])]
                p.quad(mat, pt(t, r1, y1), pt(t, r0, y0), pt(q, r0, y0), pt(q, r1, y1), uvs,
                       [nr(t), nr(t), nr(q), nr(q)] if smooth else nr((t + q) / 2))
            run += step
        r, h = rings[-1]
        if cap and r > .02:
            for i in range(0, n, 2):
                e = [(math.sin(2 * math.pi * (k % n) / n) * r, h, math.cos(2 * math.pi * (k % n) / n) * r)
                     for k in (i, i + 1, i + 2)]
                if cap_cell is not None:
                    p.quad("ww_scol", (0, h, 0), *e, _uv_cell(cap_cell), (0, 1, 0))
                else:
                    uvs = _uv_cell(cell) if cell is not None else [(.5, .5)] + [(.5 + q[0] * .5 / r, .5 + q[2] * .5 / r) for q in e]
                    p.quad(mat, (0, h, 0), *e, uvs, (0, 1, 0))


def pipe(p, a, b, r=.09, mat="ww_smetal", n=6, cell=None):
    """A straight pipe between two points that differ along one axis."""
    d = [b[i] - a[i] for i in range(3)]
    long = max(abs(v) for v in d)
    yaw = 90 if abs(d[0]) >= max(abs(d[1]), abs(d[2])) else 0
    pitch = 0 if abs(d[1]) >= max(abs(d[0]), abs(d[2])) else 90
    start = a if sum(d) >= 0 or pitch == 0 and d[1] >= 0 else b
    if yaw and d[0] < 0:
        start = b
    if not yaw and pitch and d[2] < 0:
        start = b
    with p.at(*start, yaw=yaw, pitch=pitch):
        cyl(p, mat, 0, 0, 0, [(r, 0), (r, long)], n=n, rate=(.25, .5), cell=cell)


def rod(p, a, b, t=.05, cell=8):
    """A thin square bar along one axis, for rails and rods too small to turn."""
    blk(p, min(a[0], b[0]) - t / 2, max(a[0], b[0]) + t / 2, min(a[1], b[1]) - t / 2, max(a[1], b[1]) + t / 2,
        min(a[2], b[2]) - t / 2, max(a[2], b[2]) + t / 2, cell=cell, faces="fewt")


def hip(p, x0, x1, z0, z1, y, h):
    """A hipped slate roof with cream eaves. The ridge runs north-south, so both big slopes show from the south."""
    o = .24
    blk(p, x0 - o, x1 + o, y - .02, y + .10, z0 - o, z1 + o, cell=1, faces="few")
    cx, inset = (x0 + x1) / 2, (x1 - x0) / 2 + .15
    rs, rn = (cx, y + h, z1 - inset + .35), (cx, y + h, z0 + inset - .35)
    se, sw = (x1 + o, y + .10, z1 + o), (x0 - o, y + .10, z1 + o)
    ne, nw = (x1 + o, y + .10, z0 - o), (x0 - o, y + .10, z0 - o)
    d, w = (z1 - z0 + .5) * .55, (x1 - x0 + .5) * .55
    p.quad("ww_sroof", rs, se, ne, rn, [(d * .22, 0), (0, 1.15), (d, 1.15), (d * .78, 0)])
    p.quad("ww_sroof", rn, nw, sw, rs, [(d * .22, 0), (0, 1.15), (d, 1.15), (d * .78, 0)])
    p.quad("ww_sroof", rs, sw, se, rs, [(.5 * w, 0), (0, 1.15), (w, 1.15), (.5 * w, 0)])
    p.quad("ww_sroof", rn, ne, nw, rn, [(.5 * w, 0), (0, 1.15), (w, 1.15), (.5 * w, 0)])
    blk(p, cx - .13, cx + .13, y + h - .04, y + h + .09, rn[2] - .08, rs[2] + .08, cell=1, faces="fewt")
    return y + h


def volume(p, x0, x1, z0, z1, top, y0=0.0, faces="few", deck=True, parapet=True, base=True, roof=None):
    """One block of the hall: stone base, cream ashlar, the yellow band, a parapet with a pale cap, and a slate roof.

    `top` is the top of the yellow band; the parapet stands .34 over it and the roof deck sits just over the band, so the
    deck reads as a sunken tray from the game's camera. Returns (deck height, parapet top)."""
    if base:
        blk(p, x0 - .09, x1 + .09, y0, y0 + .58, z0 - .09, z1 + .09, "ww_sbase", faces=faces + "t", uv="band", rate=.5)
    blk(p, x0, x1, y0 + (.5 if base else 0), top - .42, z0, z1, "ww_swall", faces=faces, rate=.5)
    blk(p, x0 - .10, x1 + .10, top - .46, top, z0 - .10, z1 + .10, "ww_scorn", faces=faces + ("" if roof else "t"), uv="band", rate=.5)
    deck_y = top + .06
    if roof:
        return hip(p, x0, x1, z0, z1, top, roof), top
    if parapet:
        w = .22
        for a, b, c, d, f in ((x0, x1, z1 - w, z1, "f"), (x0, x1, z0, z0 + w, "b"),
                              (x0, x0 + w, z0 + w, z1 - w, "w"), (x1 - w, x1, z0 + w, z1 - w, "e")):
            seen = {"f": "f", "b": "f", "w": "we", "e": "ew"}[f]   # the faces a camera in the south can reach
            blk(p, a, b, top, top + .26, c, d, "ww_swall", faces=seen, rate=.5)
            blk(p, a - .07, b + .07, top + .26, top + .35, c - .07, d + .07, cell=1, faces=seen + "t")
    if deck:
        i = .20 if parapet else 0
        blk(p, x0 + i, x1 - i, deck_y - .1, deck_y, z0 + i, z1 - i, "ww_sroof", faces="t", rate=.5)
    return deck_y, top + .35


def pilaster(p, x, z, y0, y1, w=.42, d=.14):
    blk(p, x - w / 2, x + w / 2, y0, y1, z, z + d, "ww_spil", faces="few", uv="fit")


def bay_front(p, x0, x1, z, y0, y1, win_w=.86, win_y0=None, win_y1=None):
    """A brick panel with a glowing arched window and a stone sill standing proud of it."""
    face_f(p, "ww_spanel", x0, x1, y0, y1, z + .02)
    cx = (x0 + x1) / 2
    a, b = (y0 + .28 if win_y0 is None else win_y0), (y1 - .22 if win_y1 is None else win_y1)
    face_f(p, "ww_swin", cx - win_w / 2, cx + win_w / 2, a, b, z + .05)
    blk(p, cx - win_w / 2 - .07, cx + win_w / 2 + .07, a - .09, a - .01, z + .02, z + .16, cell=1, faces="ft")


def bay_side(p, x, z0, z1, y0, y1, east=True):
    s = 1 if east else -1
    face_side(p, "ww_spanel", x + s * .02, z0, z1, y0, y1, east)
    cz = (z0 + z1) / 2
    face_side(p, "ww_swin", x + s * .05, cz - .50, cz + .50, y0 + .18, y1 - .12, east)


def insulator(p, x, y, z, h=.85, r=.24):
    """A gold-capped insulator stack on a slate plinth, the old roof's furniture. The ribs are painted, not turned."""
    blk(p, x - r - .12, x + r + .12, y, y + .14, z - r - .12, z + r + .12, cell=8, faces="few")
    cyl(p, "ww_sins", x, y + .14, z, [(r, 0), (r * .82, h)], n=6, rate=(1/6, 1 / h), cap=True, cap_cell=10)


def vent_stack(p, x, y, z, h=1.1, r=.26):
    blk(p, x - r - .14, x + r + .14, y, y + .16, z - r - .14, z + r + .14, "ww_smetal", faces="few", rate=1)
    cyl(p, "ww_smetal", x, y + .16, z, [(r, 0), (r, h)], n=6, rate=(1/6, .7))
    cyl(p, "ww_scol", x, y + .16 + h, z, [(r * 1.28, 0), (.03, .34)], n=6, cell=4)


# --------------------------------------------------------------------------------------------------------------- the station

def station(p):
    """Draw the station on a kit.Piece, around the origin described at the top of this file."""
    shadow(p, -6.5, 6.5, -6.2, 1.0)

    # ---- the wings, set back half a tile so the hall stands forward of them
    for s in (-1, 1):
        x0, x1 = (-5.75, -2.2) if s < 0 else (2.2, 5.75)
        volume(p, x0, x1, -5.05, -.55, 3.72, faces="few", roof=1.10)
        z = -.55
        for cx in (s * 3.28, s * 4.92):                          # two bays to a wing
            bay_front(p, cx - .68, cx + .68, z, .70, 3.24, win_w=1.04, win_y0=.88, win_y1=3.12)
        for x in (s * 2.55, s * 4.10, s * 5.68):
            pilaster(p, x, z, .5, 3.30)
        blk(p, min(x0, x1), max(x0, x1), 3.24, 3.31, z, z + .10, cell=1, faces="f")    # string course
        # the outer side gets two bays too, because the town is seen from the sides as well
        x = s * 5.75
        for cz in (-1.65, -3.65):
            bay_side(p, x, cz - .65, cz + .65, .70, 3.24, east=s > 0)
        for cz in (-.7, -2.65, -4.65):
            blk(p, x - .02 if s > 0 else x - .12, x + .12 if s > 0 else x + .02, .5, 3.30, cz - .18, cz + .18,
                "ww_spil", faces="e" if s > 0 else "w", uv="fit")

    # ---- the hall: taller, forward, and carrying the door
    hall_deck, _ = volume(p, -2.45, 2.45, -5.75, 0.0, 5.05, faces="ew", deck=True)
    # its front is built around the door recess rather than behind it
    blk(p, -2.54, -1.0, 0, .58, -.09, .09, "ww_sbase", faces="f", uv="band", rate=.5)
    blk(p, 1.0, 2.54, 0, .58, -.09, .09, "ww_sbase", faces="f", uv="band", rate=.5)
    for x0, x1 in ((-2.45, -1.0), (1.0, 2.45)):
        face_f(p, "ww_swall", x0, x1, .5, 4.63, 0.0, [(x0 * .5, 0), (x0 * .5, 2.0), (x1 * .5, 2.0), (x1 * .5, 0)])
    face_f(p, "ww_swall", -1.0, 1.0, 2.2, 4.63, 0.0, [(-.5, 0), (-.5, 1.16), (.5, 1.16), (.5, 0)])
    blk(p, -2.55, 2.55, 4.59, 5.05, -.10, .10, "ww_scorn", faces="f", uv="band", rate=.5)
    for s in (-1, 1):                                            # brick panels flanking the door, with tall windows
        bay_front(p, s * 1.74 - .60, s * 1.74 + .60, 0.0, .70, 4.50, win_w=.88, win_y0=.95, win_y1=3.75)
        pilaster(p, s * 2.38, 0.0, .5, 4.61, w=.46, d=.16)
        pilaster(p, s * 1.12, 0.0, 2.35, 4.61, w=.30, d=.13)
    # the great window over the canopy, in its own brick panel
    face_f(p, "ww_spanel", -1.02, 1.02, 2.84, 4.54, .02)
    face_f(p, "ww_swin2", -.97, .97, 2.86, 4.60, .06)
    blk(p, -2.45, 2.45, 4.50, 4.58, 0, .10, cell=1, faces="f")
    # the hall's sides, over the wing roofs, carry louvred vents
    for s in (-1, 1):
        x = s * 2.45
        face_side(p, "ww_spanel", x + s * .02, -2.3, -1.0, 3.95, 4.65, east=s > 0)
        face_side(p, "ww_svent", x + s * .05, -2.05, -1.25, 4.05, 4.55, east=s > 0)
        face_side(p, "ww_svent", x + s * .04, -4.4, -3.6, 4.05, 4.58, east=s > 0)

    # ---- door recess, canopy and steps
    face_f(p, "ww_sdoor", -1.0, 1.0, 0, 2.2, -.42)
    for s in (-1, 1):                                            # reveals, shaded stone
        face_side(p, "ww_sbase", s * 1.0, -.42, 0.0, 0, 2.2, east=s < 0,
                  uvs=[(0, 0), (0, 1), (.3, 1), (.3, 0)])
        blk(p, s * 1.0 - .09 if s < 0 else 1.0, s * 1.0 if s < 0 else 1.09, 0, 2.32, -.02, .14, cell=15, faces="f")
    p.quad("ww_scol", (-1.0, 2.2, 0.0), (-1.0, 2.2, -.42), (1.0, 2.2, -.42), (1.0, 2.2, 0.0), _uv_cell(8), (0, -1, 0))
    blk(p, -1.14, 1.14, 2.20, 2.38, -.02, .16, cell=15, faces="ft")          # lintel
    # a stepped teal canopy on brackets, so nothing stands in the player's way
    blk(p, -1.55, 1.55, 2.44, 2.57, -.05, .78, cell=1, faces="ewt")
    blk(p, -1.55, 1.55, 2.38, 2.57, .70, .82, cell=5, faces="few")            # teal fascia
    face_f(p, "ww_scol", -1.30, 1.30, 2.30, 2.38, .83, _uv_cell(10))          # warm light under the canopy
    blk(p, -1.55, 1.55, 2.57, 2.63, .72, .85, cell=3, faces="fewt")           # ochre edge
    blk(p, -1.28, 1.28, 2.57, 2.68, -.05, .55, cell=7, faces="fewt")
    blk(p, -.58, .58, 2.68, 2.76, -.05, .34, cell=1, faces="ft")
    for s in (-1, 1):
        with p.at(s * 1.42, 2.66, .82, pitch=-52):               # tie rod back up to the wall
            cyl(p, "ww_scol", 0, 0, 0, [(.025, 0), (.025, 1.05)], n=6, cell=8)
        blk(p, s * 1.42 - .07, s * 1.42 + .07, 2.18, 2.54, 0, .34, cell=8, faces="few")   # bracket
        blk(p, s * 1.38 - .10, s * 1.38 + .10, 2.22, 2.40, .68, .86, cell=10, faces='few')
    for w, z, y in (((3.2, .95, .07), (2.9, .68, .15), (2.6, .42, .23))):
        blk(p, -w / 2, w / 2, 0, y, -.1, z, "ww_sbase", faces="fewt", uv="band", rate=.5)
        blk(p, -w / 2, w / 2, y - .035, y + .005, z - .07, z + .01, cell=8, faces="f")   # dark nosing

    # ---- roof plant: gold insulators at the eaves, vents through the ridges, ducts on the hall terrace
    for s in (-1, 1):
        insulator(p, s * 5.45, 3.82, -1.0, h=.85, r=.21)
        insulator(p, s * 5.45, 3.82, -4.65, h=.85, r=.21)
        vent_stack(p, s * 3.98, 4.52, -3.55, h=.85, r=.22)
        # a flush skylight on the outer slope
        def slope(t, z, s=s):
            return (s * (5.99 - 2.01 * t), 3.84 + 1.04 * t, z)
        a, b = slope(.78, -3.35), slope(.18, -3.35)
        c, e = slope(.18, -1.95), slope(.78, -1.95)
        order = (e, c, b, a) if s > 0 else (a, b, c, e)
        p.quad("ww_sglass", *order, [(0, 0), (0, .58), (2, .58), (2, 0)])
    face_side(p, "ww_slad", 5.86, -4.95, -4.30, 0, 3.85, east=True)        # caged ladder up the east wall
    y = hall_deck
    blk(p, .95, 2.15, y, y + .55, -5.50, -4.90, "ww_smetal", faces="fewt", rate=.8)   # air handling box
    face_f(p, "ww_svent", 1.25, 1.95, y + .09, y + .46, -4.88)
    blk(p, 1.42, 1.78, y + .55, y + .78, -5.3, -4.35, "ww_smetal", faces="fewt", rate=.8)
    vent_stack(p, -1.85, y, -5.25, h=.95, r=.20)
    insulator(p, -1.95, y, -.62, h=.70, r=.18)
    pipe(p, (1.78, y + .66, -4.6), (2.42, y + .66, -4.6), r=.08)

    # ---- drum and dome
    cz = -2.85
    cyl(p, "ww_scol", 0, hall_deck, cz, [(2.02, 0), (1.90, .22)], n=10, cell=14)
    cyl(p, "ww_sglass", 0, hall_deck + .22, cz, [(1.86, 0), (1.86, .88)], n=10, rate=(1, 1 / .88), smooth=False)
    cyl(p, "ww_scol", 0, hall_deck + 1.10, cz, [(2.10, 0), (1.96, .28)], n=10, cell=6)   # blue skirt
    dome_y = hall_deck + 1.38
    rings = [(1.94, 0), (1.86, .40), (1.60, .88), (1.18, 1.28), (.66, 1.55), (.14, 1.68)]
    cyl(p, "ww_sdome", 0, dome_y, cz, rings, n=10, rate=(1/3, .52), cap=False)
    top = dome_y + 1.68
    cyl(p, "ww_scol", 0, top - .04, cz, [(.20, 0), (.08, .16)], n=6, cell=6)
    # a little three-vane rotor on the lantern, turned to catch the light
    pipe(p, (0, top + .10, cz), (0, top + .50, cz), r=.035, mat="ww_scol", n=6, cell=8)
    with p.at(0, top + .54, cz + .12, yaw=28):
        blk(p, -.09, .09, -.09, .09, -.06, .10, cell=4, faces='fewt')
        for k in range(3):
            a = math.radians(k * 120 + 24)
            dx, dy = math.sin(a), math.cos(a)
            px_, py_ = math.cos(a), -math.sin(a)
            pts = [(dx * .08 - px_ * .085, dy * .08 - py_ * .085, 0), (dx * .08 + px_ * .085, dy * .08 + py_ * .085, 0),
                   (dx * .60 + px_ * .035, dy * .60 + py_ * .055, .04), (dx * .66, dy * .66, .05)]
            p.quad("ww_scol", pts[3], pts[0], pts[1], pts[2], _uv_cell(10), (0, 0, 1))
            tip = [(dx * .46 - px_ * .045, dy * .46 - py_ * .045, .032), (dx * .46 + px_ * .045, dy * .46 + py_ * .045, .032),
                   (dx * .60 + px_ * .035, dy * .60 + py_ * .055, .045), (dx * .66, dy * .66, .085)]
            p.quad("ww_scol", tip[3], tip[0], tip[1], tip[2], _uv_cell(4), (0, 0, 1))
    return p


# --------------------------------------------------------------------------------------------------------------- forecourt

def _lamp(p, x, z, h=2.5):
    shadow(p, x - .45, x + .45, z - .45, z + .45, y=.025)
    blk(p, x - .17, x + .17, 0, .20, z - .17, z + .17, cell=8, faces="fewt")
    blk(p, x - .05, x + .05, .2, h, z - .05, z + .05, cell=8, faces="few")
    blk(p, x - .15, x + .15, h, h + .30, z - .15, z + .15, cell=10, faces="few")
    blk(p, x - .22, x + .22, h + .30, h + .42, z - .22, z + .22, cell=4, faces="fewt")


def _planter(p, x0, x1, z0, z1, h=.36):
    shadow(p, x0 - .3, x1 + .3, z0 - .3, z1 + .45, y=.025)
    blk(p, x0, x1, 0, h, z0, z1, "ww_sbrick", faces="few", uv="band", rate=.6)
    blk(p, x0 - .06, x1 + .06, h, h + .08, z0 - .06, z1 + .06, cell=1, faces="fewt")
    blk(p, x0 + .05, x1 - .05, h + .04, h + .36, z0 + .04, z1 - .04, "ww_sleaf", faces="few", rate=.95)
    blk(p, x0 + .18, x1 - .18, h + .36, h + .50, z0 + .12, z1 - .12, "ww_sleaf", faces="fewt", rate=.95)


def forecourt(p):
    """Low walls and lamps framing the climb, planters, a flag, a sign, and the transformer bank east of the hall.

    Nothing stands in x -2..2 south of the entrance steps, and the story places (alice, cyrus, looker) stay clear."""
    # low walls along the south edge, with piers, lamps at the gap, and stone cheeks to the grand steps
    for s in (-1, 1):
        x0, x1 = (-8.6, -2.55) if s < 0 else (2.55, 8.6)
        shadow(p, x0 - .2, x1 + .2, 4.35, 5.45, y=.025)
        blk(p, x0, x1, 0, .52, 4.72, 5.02, "ww_sbrick", faces="few", uv="band", rate=.55)
        blk(p, x0 - .06, x1 + .06, .52, .63, 4.64, 5.10, cell=15, faces="fewt")
        for x in (s * 2.62, s * 5.6, s * 8.5):
            blk(p, x - .24, x + .24, 0, .78, 4.58, 5.16, "ww_swall", faces="few", rate=.5)
            blk(p, x - .31, x + .31, .78, .90, 4.52, 5.22, cell=15, faces="fewt")
            blk(p, x - .14, x + .14, .90, 1.02, 4.74, 5.0, cell=5, faces="ft")
        _lamp(p, s * 3.35, 4.25)
        # return wall part-way up each side
        x = s * 8.6
        blk(p, x - .15, x + .15, 0, .52, 1.9, 4.8, "ww_sbrick", faces="few", uv="band", rate=.55)
        blk(p, x - .22, x + .22, .52, .63, 1.84, 4.9, cell=15, faces="fewt")
        # step cheeks and nosings where the court meets the grand steps
        blk(p, s * 2.05 - .16, s * 2.05 + .16, 0, .34, 4.55, 5.35, "ww_sbase", faces="few", uv="band", rate=.5)
    blk(p, -2.1, 2.1, 0, .09, 4.78, 5.12, cell=15, faces="fewt")
    blk(p, -2.1, 2.1, 0, .045, 4.45, 4.78, cell=14, faces="ft")

    # planters against each wing and flanking the path, with lamps by the door
    _planter(p, -5.65, -2.75, -.35, .35)
    _planter(p, 2.75, 5.65, -.35, .35)
    _planter(p, -4.35, -3.05, 2.35, 3.25)
    _planter(p, 3.05, 4.35, 2.35, 3.25)
    _lamp(p, -2.45, .95, h=2.3)
    _lamp(p, 2.45, .95, h=2.3)

    # flagpole west of the court, and a teal sign by the path
    shadow(p, -7.5, -6.3, 2.2, 3.4, y=.025)
    cyl(p, "ww_sbase", -6.9, 0, 2.8, [(.55, 0), (.40, .38)], n=6, rate=(1/6, 1.8), cap=True, cap_cell=14)
    blk(p, -6.95, -6.85, .35, 5.6, 2.75, 2.85, cell=15, faces='few')
    cyl(p, "ww_scol", -6.9, 5.6, 2.8, [(.13, 0), (.02, .24)], n=6, cell=10)
    pts = [(-6.86 + i * .46, 5.50 - .07 * i, 2.8 + (.16, -.05, .12, -.10)[i]) for i in range(4)]
    for i in range(3):
        a, b = pts[i], pts[i + 1]
        p.quad("ww_sflag", a, (a[0], a[1] - 1.02, a[2]), (b[0], b[1] - 1.02, b[2]), b,
                [(i / 3, 0), (i / 3, 1), ((i + 1) / 3, 1), ((i + 1) / 3, 0)], (0, 0, 1))
    shadow(p, 2.6, 4.0, 3.7, 4.6, y=.025)
    for x in (2.95, 3.65):
        blk(p, x - .04, x + .04, 0, 1.05, 4.11, 4.19, cell=8, faces='few')
    blk(p, 2.72, 3.88, .78, 1.42, 4.08, 4.18, cell=4, faces="fewt")
    face_f(p, "ww_ssign", 2.75, 3.85, .82, 1.38, 4.20)

    # the transformer bank east of the hall: three tanks facing the court, bus bars, pipes into the east wall
    shadow(p, 6.15, 8.95, -1.2, 1.85, y=.025)
    blk(p, 6.35, 8.75, 0, .12, -.95, 1.45, cell=14, faces="fewt")          # concrete pad
    for x in (6.85, 7.62, 8.38):
        blk(p, x - .34, x + .34, .12, 1.32, -.55, 1.05, "ww_smetal", front="ww_strans", faces="fewt", rate=.8)
        blk(p, x - .38, x + .38, 1.32, 1.42, -.58, 1.08, cell=14, faces="fewt")
        for z in (-.15, .70):
            blk(p, x - .11, x + .11, 1.42, 1.80, z - .11, z + .11, "ww_sins", faces="fewt", uv="fit")
    for z in (-.15, .70):                                              # bus bars over the bank
        rod(p, (6.85, 1.82, z), (8.38, 1.82, z), t=.04)
    for z, y in ((.65, .95), (-.15, 1.22)):                                 # feeds into the east wall
        pipe(p, (5.7, y, z), (6.85, y, z), r=.10)
    for x in (6.4, 7.55, 8.7):
        rod(p, (x, 0, 1.62), (x, .72, 1.62))
    rod(p, (6.4, .72, 1.62), (8.7, .72, 1.62))

    # bollards with ochre caps where the court narrows, and cable covers across the paving
    for x, z in ((-2.5, 3.4), (2.5, 3.4)):
        blk(p, x - .12, x + .12, 0, .52, z - .12, z + .12, cell=7, faces="few")
        blk(p, x - .13, x + .13, .52, .60, z - .13, z + .13, cell=3, faces="fewt")
    return p
