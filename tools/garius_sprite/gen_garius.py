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
GAME_OUT = ROOT / "res/graphics/field_sprites/npc/garius.png"
OUT = ROOT / "docs/story/art/garius/garius.png"
CELL = 32
UP, DOWN, LEFT, RIGHT = range(4)


def bgr555(c):
    return tuple(round(round(v * 31 / 255) * 255 / 31) for v in c)


PALETTE = [bgr555(c) for c in [
    (255, 0, 255),    # 0  transparent
    (24, 16, 24),     # 1  K outline
    (58, 41, 41),     # 2  H hair dark (cool espresso, distinct from jacket)
    (107, 74, 58),    # 3  h hair mid (cool dark chestnut)
    (156, 115, 90),   # 4  x hair light (ash-chestnut sheen)
    (165, 99, 82),    # 5  s skin shadow
    (222, 156, 123),  # 6  n skin mid
    (255, 214, 189),  # 7  a skin light (stock Platinum match)
    (66, 24, 49),     # 8  J jacket dark (deep wine-plum)
    (123, 33, 66),    # 9  j jacket mid (rich cool crimson-maroon)
    (173, 66, 99),    # 10 r jacket light (plum-rose highlight)
    (247, 239, 222),  # 11 w cream / eye white
    (189, 181, 165),  # 12 c cream shadow / sneakers
    (197, 148, 82),   # 13 t satchel tan (pops against cool maroon)
    (115, 74, 33),    # 14 b leather brown (bag shadow, strap)
    (57, 74, 107),    # 15 p slate blue (trousers, cool iris)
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
# Proportions follow the stock boys (School Kid M, Ace Trainer M): head at most 17 px wide, crown broken by a
# subtle cowlick and swept lock notches, ears at the temples, jaw tapering to an 11 px chin at row 20.
# Stock Platinum conventions kept: dark hair (H) top outline, contoured crown highlight ribbon (x) split by a
# swept part, stock outer-white / inner-pupil eye geometry (s/p over w/K from front, p/w over K/w in profile).

HEAD_DOWN = (7, 6, """
|.........HH......|
|....HHHHHhhHH....|
|..HHhhhxxhhhhHH..|
|.HhhxxxHxxxhhhhH.|
|KhhxxhHhhxxhhhhHK|
|KhhhhhhHhhhhhhhhK|
|.KhhHhhhhhHhhhhHK|
|KhhhHhhhhhhHhhhHK|
|KHhHHhhhHHhhHhhHK|
|KHaaHhaaaHHhhHhHK|
|KnHaannaaaHHhhHnK|
|KsHawpaaaaHhhHhsK|
|.KsawKaaaaHhhhHK.|
|..KsnaaaaaasHHK..|
|...KKsnnnnnsKK...|
""")

HEAD_UP = (7, 6, """
|......HH.........|
|....HHhhHHHHH....|
|..HHhhhhxxhhhHH..|
|.HhhhhxxxHxxxhhH.|
|KHhhhhxxhhHhxxhhK|
|KhhhhhhhhHhhhhhhK|
|KHhhhhHhhhhhHhhK.|
|KHhhhHhhhhhhHhhhK|
|KHhhHhhhhhhhhHhHK|
|KHhHHhHhhhhHHhhHK|
|KnHHHhhHHhHHhhHnK|
|KsHHhHHHhHHHhHHsK|
|.KHHHhHHHHHhHHHK.|
|..KHHHHHHHHHHHK..|
|...KKHHKKKHHKK...|
""")

HEAD_LEFT = (8, 6, """
|......HHH.......|
|....HHhhhHHH....|
|...HhhxxhhhhHH..|
|..HhhxxHxxhhhhH.|
|.KhxxhHhhxxhhhHK|
|KhhhhhhHhhhhhhhHK|
|KhhhHhhhhhHhhhHK|
|KhhHhhhhhhHhhhHK|
|KHhHhhhhhHhhhHHK|
|.KHHaHhhhHhhHHHK|
|..KHaahHhhnHHHK.|
|..KaapwaHhnsHHHK|
|..KaaKwaaasHHHK.|
|..KnaaaaannHHK..|
|...KKsnnnsKKK...|
""")

# ---- body overlays: (x, y, grid, allow_src, avoid_src, cols) on the stand frame; all follow the torso bob ----
# Masking against the stock Ace Trainer M source indices keeps swinging sleeves (12) and hands (6, 8, 9) crisp.
HAND_SRC = frozenset({6, 8, 9})
TORSO_SRC = frozenset({11, 13, 14})

OVERLAYS = {
    DOWN: [
        # collar points symmetrically framing the neck (x=12..18, centered on x=15)
        (12, 21, """
|rsnnnsr|
""", None, HAND_SRC, None),
        # open jacket tee + diagonal satchel strap, masked strictly to torso/shirt pixels so swinging sleeves overlap naturally
        (12, 22, """
|rbwwwwr|
|cwbwwwc|
|cwwbwwc|
|cwwwbwc|
|JccccbJ|
""", TORSO_SRC, None, None),
    ],
    UP: [
        # hood lying down between the shoulders: dark-maroon (J) interior outline instead of heavy black (K)
        (12, 21, """
|.JrrrJ.|
|JrjjjrJ|
|JJjjjJJ|
|.JJJJJ.|
""", frozenset({4, 5, 11, 13, 14}), HAND_SRC, None),
        # back strap clipped strictly to jacket torso (never crosses extended swinging sleeves)
        (12, 22, """
|.....tt|
|....tt.|
|..tt...|
|tt.....|
""", TORSO_SRC, HAND_SRC, None),
        # satchel at left hip; left hand draws over it when swinging down on step A
        (10, 24, """
|KKK.|
|KttK|
|KbbK|
""", None, HAND_SRC, None),
    ],
    LEFT: [
        # small hood fold behind the nape
        (18, 21, """
|rJ|
|jJ|
""", frozenset({0, 4, 11, 13, 14}), HAND_SRC, None),
        # strap over the front shoulder down into the satchel top
        (14, 22, """
|tt.|
|.tt|
""", frozenset({4, 11, 12, 13, 14}), HAND_SRC, None),
        # satchel on his left hip: unobstructed on stand & step A; on step B the back-swinging arm passes over it
        (17, 24, """
|KKKK|
|KttK|
|KbbK|
|.KK.|
""", None, HAND_SRC, frozenset({0, 1, 2})),
        (17, 24, """
|KKKK|
|KttK|
|KbbK|
|.KK.|
""", None, HAND_SRC | frozenset({12}), frozenset({3})),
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


def paint(frame, rows, x0, y0, src=None, allow=None, avoid=None):
    for dy, row in enumerate(rows):
        for dx, ch in enumerate(row):
            x, y = x0 + dx, y0 + dy
            if ch in ". " or not (0 <= x < CELL and 0 <= y < CELL):
                continue
            if src is not None:
                sv = src[y * CELL + x]
                if allow is not None and sv not in allow:
                    continue
                if avoid is not None and sv in avoid:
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
        for ox, oy, og, allow, avoid, cols in OVERLAYS.get(d, []):
            if cols is not None and col not in cols:
                continue
            paint(f, parse(og), ox, oy + bob, src=src, allow=allow, avoid=avoid)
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
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    targets = [args.out] if args.out is not None else [GAME_OUT, OUT]
    pixels = build()
    if args.check:
        all_ok = True
        for target in targets:
            _, _, cur, pal = read_indexed_png(target)
            ok = cur == pixels and list(pal[:16]) == PALETTE
            print(f"[{'ok' if ok else 'FAIL'}] {target.relative_to(ROOT)}")
            all_ok = all_ok and ok
        sys.exit(0 if all_ok else 1)
    for target in targets:
        write_indexed_png(target, CELL, CELL * 16, pixels, PALETTE)
        print(f"wrote {target}")


if __name__ == "__main__":
    main()
