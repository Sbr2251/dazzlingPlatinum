#!/usr/bin/env python3
"""Garius's overworld walker (docs/story/art/garius/garius.png). Pure Python, no PIL.

    python3 tools/garius_sprite/gen_garius.py [--out PATH] [--check]

Garius is the rival (docs/story/bible.md). Until now he walked around as Barry's stock sprite. This
sheet gives him his own look, designed to read apart from everyone he shares a screen with:

- Barry: spiky blond hair in every direction, orange/white stripes, green scarf, always in motion.
- Darren (the player, stock Lucas): red beret, navy and white.
- Cyrus: blue spikes, grey; Saros: silver, long collar; Eclipse: violet and black.

Design:
- Silhouette: dark chestnut hair, smooth and heavy, swept hard across to his left with a long fringe
  that falls over his left eye (the grief he doesn't talk about), a small cowlick at the crown and a
  shaggy nape. One mass where Barry has spikes; bare head where Darren has a beret.
- Colour: a deep maroon zip jacket, hood down (the hood is the rim behind his neck and the lump on his
  back), over a cream tee. Maroon is his and can drift to violet for the Arc 3 Eclipse look.
- Signature: his late father Elias's tan leather field satchel, worn across the chest from his right
  shoulder, the bag on his left hip. Seen side-on (facing left shows his left side) the bag is in full
  view; from the front and back the strap crosses the body.
- Slate trousers, cream-grey sneakers (kept off the bag's browns so bag and feet never merge); warm skin,
  dark eyes with a highlight.

How it is built: the stock Ace Trainer (male) walker supplies the slim teen body and the walk cycle
(leg poses and the 1 px bob of the step frames). Its colours are remapped onto Garius's palette, the
stock head is cleared, and a hand-drawn head per direction (the grids below) is painted on, following
the bob; then the overlays (hood, zip, strap, bag) go on the torso. The right-facing frames are the
mirror of the left ones, as in every stock Platinum walker.

Sheet format (as every field sprite): 32x512, 16 frames of 32x32 stacked vertically, up / down / left /
right, each stand, step A, stand, step B. 4-bit indexed, 16 colours stored snapped to BGR555, index 0
transparent.

--check: fail if the PNG on disk differs from what this would write.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from integrate_mawile_overworld_sprite import read_indexed_png, write_indexed_png  # noqa: E402

BASE = ROOT / "res/graphics/field_sprites/npc/ace_trainer_m.png"
OUT = ROOT / "docs/story/art/garius/garius.png"  # not registered as a field sprite yet (see README)
CELL = 32
UP, DOWN, LEFT, RIGHT = range(4)


def bgr555(c):
    return tuple(round(round(v * 31 / 255) * 255 / 31) for v in c)


PALETTE = [bgr555(c) for c in [
    (255, 0, 255),    # 0  transparent
    (24, 16, 24),     # 1  K outline
    (88, 50, 44),     # 2  H hair dark
    (144, 86, 60),    # 3  h hair mid
    (200, 136, 92),   # 4  x hair light (sheen)
    (166, 100, 84),   # 5  s skin shadow
    (224, 158, 124),  # 6  n skin mid
    (255, 214, 182),  # 7  a skin light
    (78, 22, 40),     # 8  J jacket dark
    (138, 40, 58),    # 9  j jacket mid
    (196, 74, 84),    # 10 r jacket light
    (248, 240, 216),  # 11 w cream / eye white
    (196, 178, 154),  # 12 c cream shadow
    (176, 124, 68),   # 13 t satchel tan
    (92, 58, 34),     # 14 b brown (bag shadow, shoes)
    (58, 66, 84),     # 15 p trousers slate
]]
LEGEND = {"K": 1, "H": 2, "h": 3, "x": 4, "s": 5, "n": 6, "a": 7, "J": 8, "j": 9, "r": 10, "w": 11, "c": 12,
          "t": 13, "b": 14, "p": 15}

# Stock Ace Trainer M indexes: 1 hair dark green, 2 hair light, 3 hair mid / shoes, 4 outline, 5 dark grey,
# 6 skin light, 7 eye lilac, 8 skin mid, 9 skin shadow, A eye white, B jacket dark, C jacket olive,
# D shirt mauve, E shirt peach. Only rows from the cut down survive, i.e. the body.
TORSO_MAP = {4: 1, 5: 1, 6: 7, 8: 6, 9: 5, 11: 8, 12: 9, 13: 12, 14: 11, 3: 14, 1: 8, 2: 9, 7: 12, 10: 11}
TORSO_MAP_UP = {**TORSO_MAP, 13: 9, 14: 10}
LEGS_MAP = {11: 15, 13: 15, 14: 15, 12: 15, 3: 12, 4: 1, 1: 15}
LEG_ROW = 27  # stand-frame row where the legs start (the stock jacket hem ends at row 26)
CUT = 21      # stand-frame rows above this are the stock head; cleared and redrawn

# ---- heads (x, y of the grid's top-left on the stand frame; the bob is added per frame) ----
# Proportions follow the stock boys (School Kid M, Ace Trainer M): the hair narrows to a crown, is at most 17 px
# wide, the ears show at the temples and the jaw tapers to an 11 px chin at row 20. From the front the fringe
# hides his left eye completely. Stock Platinum hair conventions kept: the top edge is outlined in the darkest hair shade (H) rather than
# black, locks are light (x) strand lines on the crown, and the lower half of the hair mass is shaded dark
# for volume; black (K) only down the sides and under the jaw. Eyes sit where every stock walker's do:
# x 12-13 and 17-18, rows 17-18.

HEAD_DOWN = (7, 6, """
|..........HH.....|
|.....HHHHHhhH....|
|...HHhhhhhhhhHH..|
|..HhhxxxxhhhhhhH.|
|.KhxxxxhhhhhhhhhK|
|.KhxxhhhhhhhhhhhK|
|KhhhhhhhhhhhhhhhK|
|KhhhhhhhhHhhhHhhK|
|KHhhhhhhhhHhhhHHK|
|KHHaaHHhhhhHHhHHK|
|KnHHaaaaaHHhhhHnK|
|KsHaaKKaaaHHhhhsK|
|.KsaaKwaaaaHHhhK.|
|..KsnaaaaaanHHK..|
|...KKsnnnnnsKK...|
""")

HEAD_UP = (7, 6, """
|......HH.........|
|....HHhhHHHHH....|
|..HHhhhhhhhhhHH..|
|.HhhxxxxhhhhhhhH.|
|.KhxxxxxhhhhhhhhK|
|KhhxxxhhhhhhhhhhK|
|KhhhxhhhhhhhhhhhK|
|KhhhhhhhhhhhhhhhK|
|KhhhhhhhhhhhhhhhK|
|KHhhhhhHhhhhhHhHK|
|KnHhHhHHhHhhHHHnK|
|KsHHHhHHHHhHHHHsK|
|.KHHHhhhhhHHHHHK.|
|..KHHHHHHHHHHHK..|
|...KHKKHHKKHKK...|
""")

HEAD_LEFT = (8, 6, """
|......HHH.......|
|....HHhhhHHH....|
|...HhhxhhhhhHH..|
|..HhxxhhhhhhhhH.|
|.KhxxhhhhhhhhhhK|
|KhhxhhhhhhhhhhhK|
|KhhhhhhhhhhhhhhK|
|KhhhhhHhhhhhhhHK|
|KHhhhhhHhhhhhHHK|
|.KHhhaHHhhhhHHHK|
|..KHaaaHHhhnHHHK|
|..KaaKKaHhnsHHK.|
|.KaaaKwaaasHHHK.|
|..KaaaaaannHHK..|
|...KKsnnnsKKK...|
""")

# ---- body overlays: (x, y, grid) on the stand frame; all follow the torso bob ----

OVERLAYS = {
    DOWN: [
        # jacket collar points either side of the neck (no hood rim in front: it read as a scarf)
        (9, 21, """
|..Kr.....rK..|
"""),
        # the open jacket over a plain cream tee, the satchel strap crossing it from his right shoulder
        # (screen left) to his left hip; drawn over the stock shirt, whose boundary pixels read as noise
        (11, 21, """
|.KrnnnrK.|
|jrbwwwwrj|
|Kcwbwwwcj|
|Kcwwbbwcj|
|Kcwwwwbcj|
|KJcccccbK|
"""),
    ],
    UP: [
        # the hood lying down between the shoulders, strap across the back, bag corner at the screen-left hip
        (12, 21, """
|.KrrrrK.|
|KrjjjjrK|
|KJjjjjJK|
|.KJJJJK.|
"""),
        (9, 22, """
|..........tt|
|........tt..|
|......tt....|
|KKKKtt......|
|KtttK.......|
|KbbbK.......|
"""),
    ],
    LEFT: [
        # strap over the front shoulder down to the satchel on his left hip, the bag sticking out behind
        (14, 22, """
|t......|
|.tt....|
|..KKKKK|
|..KtttK|
|..KbbbK|
|...KKK.|
"""),
    ],
}


def parse(grid):
    rows = []
    for line in grid.strip("\n").splitlines():
        line = line.strip()
        if line.startswith("|"):
            line = line[1:]
        if line.endswith("|"):
            line = line[:-1]
        rows.append(line)
    return rows


def paint(frame, rows, x0, y0):
    for dy, row in enumerate(rows):
        for dx, ch in enumerate(row):
            x, y = x0 + dx, y0 + dy
            if ch in ". " or not (0 <= x < CELL and 0 <= y < CELL):
                continue
            frame[y * CELL + x] = 0 if ch == "_" else LEGEND[ch]


def top_row(frame):
    for y in range(CELL):
        if any(frame[y * CELL:(y + 1) * CELL]):
            return y
    return CELL


def build():
    w, h, pixels, _ = read_indexed_png(BASE)
    assert (w, h) == (CELL, CELL * 16), (w, h)
    base = [pixels[i * CELL * CELL:(i + 1) * CELL * CELL] for i in range(16)]
    heads = {UP: HEAD_UP, DOWN: HEAD_DOWN, LEFT: HEAD_LEFT}
    frames = []
    for n in range(12):
        d, col = divmod(n, 4)
        src = base[n]
        bob = top_row(src) - top_row(base[d * 4])
        f = [0] * (CELL * CELL)
        for y in range(CELL):
            for x in range(CELL):
                v = src[y * CELL + x]
                if not v or y < CUT + bob:
                    continue
                torso = TORSO_MAP_UP if d == UP else TORSO_MAP
                f[y * CELL + x] = (LEGS_MAP if y >= LEG_ROW + bob else torso).get(v, v)
        hx, hy, hg = heads[d]
        paint(f, parse(hg), hx, hy + bob)
        for ox, oy, og in OVERLAYS.get(d, []):
            paint(f, parse(og), ox, oy + bob)
        frames.append(f)
    for n in range(4):  # right = mirror of left
        src = frames[8 + n]
        frames.append([src[y * CELL + (CELL - 1 - x)] for y in range(CELL) for x in range(CELL)])
    for i, f in enumerate(frames):
        bad = {v for v in f if v >= 16}
        assert not bad, f"frame {i}: unmapped stock indexes {bad}"
    return [v for f in frames for v in f]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    pixels = build()
    if args.check:
        _, _, cur, pal = read_indexed_png(args.out)
        ok = cur == pixels and list(pal[:16]) == PALETTE
        print(f"[{'ok' if ok else 'FAIL'}] {args.out.relative_to(ROOT)}")
        sys.exit(0 if ok else 1)
    write_indexed_png(args.out, CELL, CELL * 16, pixels, PALETTE)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
