#!/usr/bin/env python3
"""Draw the boy's 32 walk/run frames. Run with --check to compare to the game sheet."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from integrate_mawile_overworld_sprite import read_indexed_png, write_indexed_png

OUTPUT = ROOT / 'res/graphics/field_sprites/player/player_m.png'
TILE = 32

# RGB5. Hair and gloves use the same navy shadows.
# Gold and rust shade into each other on the tucked edge of the forelock.
COLORS = {
    '.': (31, 0, 31),  # clear
    'K': (2, 2, 3), 'H': (4, 4, 7), 'h': (7, 7, 11), 'x': (11, 12, 16),
    's': (17, 5, 7), 'n': (27, 17, 11), 'a': (31, 25, 20), 'w': (31, 31, 28),
    'J': (2, 10, 13), 'j': (1, 18, 20), 't': (9, 27, 27),
    'b': (5, 7, 12), 'p': (15, 19, 23),
    'g': (29, 15, 2), 'G': (31, 26, 6),
}
PALETTE = [tuple(round(v * 255 / 31) for v in rgb) for rgb in COLORS.values()]
INDEX = {key: i for i, key in enumerate(COLORS)}

# Head, shoulders and boots share a center line at x=15.
FRONT = """
...KKKK..KK
....KxxKKHHhK
.....KhxhKKxhKKK
KKKKKKhhhhhHHhhxK
.KhhhxxxhGGhhxxhhK
..KhhxxhGGwghhxxhHK
...KKhhGGGGGGhhhhHK
..KKhhGGggGgHHhhhHHK
KKhhxggHgGGgHHHhHhhKK
..KhhHHgGGgHHnnHHhhK
...KsgGgHGgHnnanHsK
..KhgHnnHgnnaHHnnHhK
KshnHnwKnaaanKwnHnhsK
.KHnHawKaaaaaKwaHnHK
..KKHnaaaaaaaaanHKK
....KHnaaaaaaanHK
......KKnnannKK
"""

BACK = """
..........KK..KKKK
.......KKHKKKxxK
.....KKhxhKKhhxK
....KhhhHHhhhhhKKKKK
...KhhxxxhhhhhxxhhK
..KhhxxxhhhhxxhhK
.KHhhxhhhHHhhhxhhK
.KhhhhhHHhhhhhxxhhKK
.KhhHhhhhhHhhhhhxhhhK
.KHhHHhhhhhhhhHhhHHK
.KHHHhhHHhhHhhhHHHK
KHHhhhHhhhhhHHHhhhHK
KHnHHHhhhhHHhhhHHHsHK
.KnnHHHhhHHHhhHHHnHK
..KssHHHhHHHhHHHssK
....KKHHKHHHHKHHK
......KKKKKKKKKK
"""

LEFT = """
...........KK..KKKK
.........KhhKKKxhK
......KKKhhhhhxhK
....KKhhHHhhhhhKKKKK
...KhhGhxxhhhhhxxhhK
..KhhGGGhhhhhxxhhK
.KhhGGGGghHHhhhxhK
.KhGGGGghhhhhhxxhhKK
.KGGgHGgHhhHhhhhxhhhK
KGgsHHgHHhhhhhHhhHHK
KgHHnHHhhhhHhhHHHHK
.KnnHHHHhHnnHHHhhhHK
.KnaKwHHHnanHHHHHsHK
..KaKwanHnanHHHHHHK
..KnaaaaannHHHHssK
...KnaaaaaHHKHHK
.....KnnnKK..KK
"""

# Y=18 is the collar, y=30 the sole. Keep the white shoulder strap
# on the viewer's left even as the two arm poses trade places.
FRONT_IDLE = """
...KttjJnnnJjttK
...KttwwJKJjttjK
..KGtJKpwwjJKjtGK
.KbbjKJjjwwjJKjbbK
KnanK.KtjjwwK.KnanK
KHHbK.KjjjJpK.KbHHK
.KKK.KHJjjjJHK.KKK
.....KGbbHbbGK
....KbbHHHHHbbK
....KbhKK.KKhbK
....KGggK.KggGK
...KwwGGK.KGGwwK
....KKKK...KKKK
"""

BACK_IDLE = """
....KjtttttttjK
...KttJJJJJJJttK
..KGtKpppppppKtGK
.KbbjKGbbbbbGKjbbK
KnanKKGGbbbGGKKnanK
KHHbKKbGGbGGbKKbHHK
.KKK.KbbGGGbbK.KKK
.....KHbbgbbHK
....KbHHHHHHHbK
....KbhKK.KKhbK
....KgGgK.KgGgK
....KwwwK.KwwwK
.....KKK...KKK
"""

SIDE_IDLE = """
.KJttjJjtjjK
.KwwJjtJKpppK
..KpwjGjKGbbK
..KjjJjjKgGbK
..KtjKbbKbgJK
..KjjKanaKbbK
..KJJKHHKKbK
...KGbbHHHK
...KbhhhbK
...KbHKKK
..KGGggK
.KwwGGgK
..KKKKK
"""


def draw(frame, x, y, grid):
    """Paint a pixel layer at (x, y) on a flat 32 x 32 frame."""
    for dy, row in enumerate(grid.strip().splitlines()):
        for dx, key in enumerate(row):
            if key != '.':
                if not (0 <= x + dx < TILE and 0 <= y + dy < TILE):
                    raise ValueError(f'Pixel outside frame: {(x + dx, y + dy)}')
                frame[(y + dy) * TILE + x + dx] = INDEX[key]


# At the crossing poses the arm closest to the viewer overlaps the chest.
# A second front pose keeps the strap fixed under the opposite arm.
FRONT_STEP = """
...KttjJnnnJjttK
...KttwwJKJjttjK
..KGtJKpwwjJKjtGK
.KjtjKJjjwwjJKjbbK
.KjbKKKtjjwwK.KnaK
.KnaK.KjjjJpK.KbHK
.KbHK.KJjjjJK..KK
..KK.KGbbHbbGK
.....KbhHHHbbK
.....KgbKKHbbK
.....KwgK.KbhK
......KK.KgGGgK
.........KwwwwK
..........KKKK
"""

FRONT_STEP_B = """
...KttjJnnnJjttK
...KttwwJKJjttjK
..KGtJKpwwjJKjtGK
.KbbjKJjjwwjJKjtjK
.KanK.KtjjwwKKKbjK
.KHbK.KjjjJpK.KanK
..KK..KJjjjJK.KHbK
.....KGbbHbbGK.KK
.....KbbHHHhbK
.....KbbHKKbgK
.....KhbK.KgwK
....KgGGgK.KK
....KwwwwK
.....KKKK
"""

BACK_STEP = """
....KjtttttttjK
...KttJJJJJJJttK
..KGtKpppppppKtGK
.KjbJKGbbbbbGKjtjK
.KnaKKGGbbbGGKKbjK
.KbHKKbGGbGGbKKanK
..KK.KbbGGGbbKKHbK
.....KHbbgbbHK.KK
.....KbbHHHhbK
.....KbbHKKbgK
.....KhbK.KgwK
....KggggK.KK
....KwwwwK
.....KKKK
"""

SIDE_STEP_A = """
.KJttjJjtjjK
.KwwJjtJKpppK
.KpjGttjKGbbK
.KtjtjjJKgGbK
KbbjjjJJKbgJK
KnaKJjjJKbbK
KHbKKJJJHHK
.KKKGHbbbhK
...KHHHhbbK
.KgKHHKKhbbK
.KggHK..KHbGK
.KppK....KGGK
..KK.....KwwK
..........KK
"""

SIDE_STEP_B = """
.KJttjJjtjjK
.KwwJjtJKpppK
.KpwjGtjKGbbK
KJJjjJtttjgGK
KbJjjJjttjjJK
KnnKjjJJbbbjK
KHHKKJJJKanK
.KK.KGbbKHbK
...KhbbHKKK
.KgKbbhKHHK
.KGGbbK.KHHgK
KwwwGK...KggK
.KKKK....KppK
..........KK
"""

# Running adds a bent elbow, a forward lean, and a shorter contact pose.
FRONT_RUN = """
...KttjJnnnJjttK
...KttwwJKJjttjK
.KGtjJKpwwjJKjtGjK
KjtjbKJjjwwjJKbjjtK
KjbnaKKtjjwwKKanbjK
.KKHbKKjjjJpKKbHKK
...KKKGbbHbbGKKK
.....KbbHHHbbK
.....KbhKKKhbK
....KGGgK.KgGGK
....KwwwK.KwwwK
.....KKK...KKK
"""

FRONT_STRIDE = """
...KttjJnnnJjttK
..KttjwwJKJjttjK
.KGtKbanKwjJKjtGK
.KjjKHbbKwwjJKjtjK
..KjjKKtjjwwK.KjjjK
...KK.KjjjJpK..KbbK
.....KGbbHbbGK.KanK
.....KghHHHbbK.KHbK
.....KwgKKHbbK..KK
......KK.KbbhK
.........KgGGgK
.........KwwwwK
..........KKKK
"""

FRONT_STRIDE_B = """
...KttjJnnnJjttK
...KttwwJKJjttjjK
..KGtJKpwwKanbKtGK
.KjtjKJjjwKbbHKjjK
KjjjK.KtjjwwKKjjK
KbbK..KjjjJpK.KK
KnaK.KGbbHbbGK
KbHK.KbbHHHhgK
.KK..KbbHKKgwK
.....KhbbK.KK
....KgGGgK
....KwwwwK
.....KKKK
"""

BACK_RUN = """
....KjtttttttjK
...KttJJJJJJJttK
.KGtjKpppppppKjtGK
KjtjbKGbbbbbGKbjjtK
KjbnaKGGbbbGGKanbjK
.KKHbKbGGbGGbKbHKK
...KKKbbGGGbbKKK
.....KHbbgbbHK
.....KbhKKKhbK
....KgggK.KgggK
....KwwwK.KwwwK
.....KKK...KKK
"""

BACK_STRIDE = """
....KjtttttttjK
..KtttJJJJJJJttK
.KGttKpppppppKjtGK
.KjjjKGbbbbbGKjtjK
..KjjKGGbbbGGKKjjjK
...KKKbGGbGGbK.KbbK
.....KbbGGGbbK.KanK
.....KHbbgbbHK.KHbK
.....KbbHHHwgK..KK
.....KbbHKKwwK
....KggggK.KK
....KwwwwK
.....KKKK
"""

SIDE_RUN = """
.KJttjJjtjppK
.KwwJjttJKpppK
.KpwjGtjjKGbbK
KbbKJjjjJKgGbK
KanKjKbbKJbbK
.KHKKKanKHbK
...KGKHbKHK
...KbhKKbbK
...KbbbKgK
..KGGggKK
.KwwGGgK
..KKKKK
"""

SIDE_STRIDE_A = """
.KJttjJjtjppK
.KwwJjttJKpppK
KanaKjGtjKGbbK
KHbbKttjjKgGbK
.KjjttjJJKbbK
..KJJjjJJHbK....KK
...KGHbbbHK....KGwK
..KHHhhbhhKKKKKGwK
.KHHHKKbhbbbbbGGwK
.KggKK.KKKKKKKwwK
KppgK.........KK
KppK
.KK
"""

SIDE_STRIDE_B = """
.KJttjJjtjppK
.KwwJjttJKpppK
KnnKJGtjjjtjjjK
KHHKjJjjjtJjbbK
.KJJjjjJJKbKanK
..KKJjjJJHbKHbK
...KGbbbHHK.KK..KK
..KbbhhHHHKKKKKKgpK
.KbbhKKHHHHHHHggpK
.KGGKK.KKKKKKKppK
KwwGK.........KK
KwwK
.KK
"""


def mirror(frame):
    return [value for i in range(0, len(frame), TILE) for value in frame[i:i + TILE][::-1]]


def pose(head, body, y, lean=0, reverse=False):
    frame = [0] * (TILE * TILE)
    draw(frame, 9 if head == LEFT else 6, y + 17, body)
    if reverse:
        # The torso is centered at x=15, one half pixel left of tile center.
        frame = mirror(frame)[1:] + [0]
    draw(frame, 5 + lean, y, head)
    return frame


def cycle(head, idle, step, other_step=None, run=False):
    side = head == LEFT
    y = 2 if run else 1
    lean = -2 if side and run else 0
    contact = pose(head, idle, y, lean)
    first = pose(head, step, y - 1, lean if side else -int(run))
    if other_step is not None:
        last = pose(head, other_step, y - 1, lean if side else int(run))
    else:
        last = pose(head, step, y - 1, int(run), reverse=True)
    return [contact, first, contact, last]


def sheet():
    pixels = []
    for run, back, front, side in [
        (False, (BACK_IDLE, BACK_STEP), (FRONT_IDLE, FRONT_STEP, FRONT_STEP_B), (SIDE_IDLE, SIDE_STEP_A, SIDE_STEP_B)),
        (True, (BACK_RUN, BACK_STRIDE), (FRONT_RUN, FRONT_STRIDE, FRONT_STRIDE_B), (SIDE_RUN, SIDE_STRIDE_A, SIDE_STRIDE_B)),
    ]:
        left = cycle(LEFT, *side, run=run)
        for frames in [cycle(BACK, *back, run=run), cycle(FRONT, *front, run=run), left, map(mirror, left)]:
            for frame in frames:
                pixels.extend(frame)
    return TILE, TILE * 32, pixels, PALETTE


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", type=Path, default=OUTPUT)
    args = parser.parse_args()
    if args.check:
        if read_indexed_png(args.out) != sheet():
            raise SystemExit(f"{args.out} does not match the player sprite")
    else:
        write_indexed_png(args.out, *sheet())
