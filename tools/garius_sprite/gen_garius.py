#!/usr/bin/env python3
"""Build Garius's 16 overworld frames from indexed pixel layers."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from integrate_mawile_overworld_sprite import read_indexed_png, write_indexed_png

GAME_OUT = ROOT / "res/graphics/field_sprites/npc/garius.png"
OUT = ROOT / "docs/story/art/garius/garius.png"
CELL = 32

# RGB5, shared by every pose. The jacket's plum shadow doubles as the cuff.
COLORS = {
    ".": (31, 0, 31), "K": (2, 2, 3),
    "H": (6, 3, 4), "h": (12, 7, 6), "x": (19, 13, 9),
    "s": (18, 8, 6), "n": (27, 17, 11), "a": (31, 25, 20),
    "J": (8, 2, 5), "j": (18, 3, 7), "r": (27, 7, 9),
    "w": (31, 30, 26), "c": (20, 20, 21),
    "t": (29, 20, 9), "b": (17, 9, 4), "p": (6, 7, 11),
}
PALETTE = [tuple(round(v * 255 / 31) for v in c) for c in COLORS.values()]
INDEX = {k: i for i, k in enumerate(COLORS)}

# The long lock covers his left eye. It falls in front of the temple
# in one profile and behind the brow in the other.
FRONT = """
.............KKKK
......KKKKKKKhhK
....KKhhhxxxhhHK
...KhhxxxxhhhhhhKK
..KhhxxhhhhHHhhhhK
.KhhhxhhhHHhhhhhhhK
.KhhhhhhHHhhhhxxhhK
KhhhHHhHhhhhhhhxxhHK
.KhhHhHHhhhhhhhhhHHK
.KHHhHnnHhhhhhhhhhHK
.KHhHnnnnHhhhhhHhhHK
.KHnnKKnaaHhhhhhHnK
.KsnawKaaaaHHhhhhHsK
.KHnawKaaaaaaHHhHHK
..KHsnaaaaaaanHHHK
....KKsnnaannsKK
"""

BACK = """
KKKK
.KhhKKKKKKKKK
.KHhhhxxxxhhhKK
..KhhhhhxxxxxhhKK
.KhhhhHHhhhxxxhhhK
.KhhhHHhhhhhhxhhhHK
.KHhhhhhhhhhhhhhhHK
KHhhhhhhhhHHhhhhhHHK
.KhhhhhHHHHhhhhhhHK
.KHHhhHHhhhhhhHhhHK
.KHhhHHhhhhHHHhhhHK
KnHHHHhhhhHHhhHHHHnK
KsnHHHhhHHHhhHHHHnsK
.KHHHHhHHHHhHHHHHHK
..KHHHHHHHHHHHHHHK
....KKHKKKKKKHKK
"""

PROFILE = """
..............KKKK
.......KKKKKKKhhK
.....KKhhxxxxhhHK
...KKhhxxxxhhhhhhK
..KhhxxxhhhHHhhhhK
.KhhxxhhhHHhhhhhhHK
.KhhhhhhHhhhhxxhhHK
KhhhhhhHhhhhhhhhhHK
.KhhhhhHhhhhhhhHHHK
.KHHhhHhhhHHhhhhHHK
.KHHhHhhHnnHHhhHHHK
.KHnnKHHnanHHHHhHHK
.KnaKwHHnanHHHHHHK
.KaaKwannaHHHHHHHK
..KnaaaaannHHHHHK
....KnnnnssKKKK
"""
# Drawn facing left, then reflected with the far side of the jacket.
FAR_FACE = """
.KHhhHnHH
.KHhHnnnH
.KHnnKKHH
.KaawKnHH
.KaawKanH
..Knaaaa
"""

# Sleeves swing separately so the strap always runs from right shoulder
# to left hip. The near arm passes in front of the leather flap.
CHEST = """
.KrrJnnnJrrK
KrjJbtcwjrjjK
KjjJbbtwJjjJK
KjJJwbbtJjjJK
KJJjwwbbtjJJK
.KJjwwwKbbbbK
.KJjcccKttwtK
..KJJJJKHbtbK
"""
HOOD = """
.KrrjjjjjrrK
KrjJrjjjrJtjK
KjJJJrrrJtbJK
KjjjJJJJtbjJK
KJjjjjttbjJJK
KbbbbbbjjjJK
KtwttKjjjjJK
KbtbHKJJJJK
"""
# Both the front and back use the same walking rhythm.
ARMS = (
    """
...KrK
..KrjK
.KrjJK
.KJJK
.KaaK
.KnK
..KK
""",
    """
..KrK
.KrjK
.KJJK
KanaK
.KanK
..KK
""",
    """
..KrK
.KrjK
.KjjK
KjjjK
KjjJK
.KJJK
.KnaK
..KK
""",
)
LEGS = (
    """
.KppKKKppK
.KppK.KppK
KwwcK.KcwwK
.KKK...KKK
""",
    """
.KppKKKppK
.KppK.KppK
KcccK.KppK
.KKK.KcwwK
......KKK
""",
)

SIDE = """
.KrjjjjrrK
KtjJJjjjJrK
KbtjjjjjJJjK
KwwtjjjjJjjK
KwjbtjjjJjJK
KcjJKbbbbbK
.KjJKttwttK
.KJJKbbtbbK
"""
FAR_SIDE = """
.KrjjjjrrK
KjjJjjjjJrK
KjJjjjjjJJjK
KwjJjjjjJtjK
KwjJjjjjbtJK
KcjJjjjjjjK
.KjJjjjjjJK
.KJJJJJJJK
"""
SIDE_LEGS = (
    """
..KppppK
..KpppK
.KwwccK
..KKKK
""",
    """
...KppppK
..KppKKppK
.KppK..KppK
KcccK...KwwK
.KKK.....KK
""",
    """
...KppppK
..KppKKppK
.KppK..KppK
KwwcK..KccK
.KKK....KK
""",
)
SIDE_ARMS = (
    (3, """
.KrjK
KrjjK
KjjJK
KjJJK
KJJK
KanK
.KK
"""),
    (-3, """
......KrrK
.....KrjjK
....KrjjK
..KKjjjK
.KaJJJK
.KnaKK
..KK
"""),
    (4, """
KrrK
KjrjKK
.KjrjjK
..KjJjjK
...KKJJjK
......KanK
.......KK
"""),
)


def draw(frame, x, y, grid, flip=False):
    rows = grid.strip().splitlines()
    width = max(map(len, rows))
    for dy, row in enumerate(rows):
        for dx, key in enumerate(row):
            if key == ".":
                continue
            col = x + (width - 1 - dx if flip else dx)
            assert 0 <= col < CELL and 0 <= y + dy < CELL
            frame[(y + dy) * CELL + col] = INDEX[key]


def pose(direction, step):
    frame = [0] * (CELL * CELL)
    # The head rises one pixel in the stride. Keep the planted sole at row 30.
    top = 3 - int(bool(step))
    body = top + 16
    if direction in ("up", "down"):
        draw(frame, 10, body + 8, LEGS[bool(step)], flip=step == 2)
        draw(frame, 9, body, HOOD if direction == "up" else CHEST)
        left, right = step, (0, 2, 1)[step]
        if direction == "up":
            left, right = right, left
        draw(frame, 5 if step == 0 else 6, body + 1, ARMS[left])
        draw(frame, 21, body + 1, ARMS[right], flip=True)
        draw(frame, 6, top, BACK if direction == "up" else FRONT)
    else:
        draw(frame, 10, body + 8, SIDE_LEGS[step])
        draw(frame, 10, body, SIDE if direction == "left" else FAR_SIDE)
        offset, arm = SIDE_ARMS[step]
        draw(frame, 10 + offset, body + 1, arm)
        draw(frame, 6, top, PROFILE)
        if direction == "right":
            draw(frame, 6, top + 9, FAR_FACE)
            frame = [v for i in range(0, len(frame), CELL) for v in frame[i:i + CELL][::-1]]
    return frame


def build():
    return [v for direction in ("up", "down", "left", "right")
            for step in (0, 1, 0, 2) for v in pose(direction, step)]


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
            w, h, cur, pal = read_indexed_png(target)
            ok = (w, h) == (CELL, CELL * 16) and cur == pixels and pal == PALETTE
            print(f"[{'ok' if ok else 'FAIL'}] {target}")
            all_ok = all_ok and ok
        sys.exit(0 if all_ok else 1)
    for target in targets:
        write_indexed_png(target, CELL, CELL * 16, pixels, PALETTE)
        print(f"wrote {target}")


if __name__ == "__main__":
    main()
