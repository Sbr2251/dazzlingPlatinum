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
# Feet stay on row 30. The head covers the top of the jacket by one row.
HEAD_Y = 3
COLLAR_Y = 18
HEAD_END = COLLAR_Y + 1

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
....KKKK
.....KxxKKKKKK
.....KhxxxxhhhKK
KKKKKKhhhhxhhhhHK
.KhhxxhhGGGGhhhhhK
..KhhhGGGwGghhhxhHK
...KhGGGgGgHHhhhhhK
.KKhGGgHGgHHHHhhHHHK
..KhGgHGGgHHnnHHHhK
...KgHGgHHHnnnaHsK
..KHHgnnnHnaannnHHK
..KnHawKnaaanKwaHnK
..KsnawKaaaaaKwansK
...KHnaaaaaaaaaHhK
.....KnaaaaaaanKK
.......KKnnnnK
"""

BACK = """
............KKKK
.......KKKKKxxK
.....KKhhxxxxhK
....KHhhhhhhhhKKKKKK
...KhhxxxxhhhhhxxhK
..KhhxxxhhhhHHhhhK
..KhhhhhhHHHHhhGGK
.KHHhhhHHHhhhgGGgKK
..KHHHHHhhhhhGGghhK
..KHHHhhhhHHGghhHK
.KnHHhhHHHHghHHHHnK
.KsnHHHHhHHHHHHHnsK
..KHhHHHhhHHHhHHHK
....KHHHHHHHHHHK
.....KKHHKKHHKK
.......KKKKKK
"""

# The single gold strand sits on his right side, so the profiles are not
# mirrors: facing left it hides behind the crown (only the tip peeks over,
# as on the back sprite), facing right it shows in full.
LEFT = """
.............KKKK
.........KKKKxxK
......KKKhhhxxhK
....KKhhhxxxxhhKKKKK
...KhhhhhhhGGhhhhxK
..KhhhhhhhGgHHhhhK
.KhhhhHHhHgHHhhxhKK
.KhHHhHHHHhhhhhhhK
KhHHhHHhhhhhhhhhHK
KhHHhHHhhhHHHHHHK
.KnnnHHHnnnHHHhhHHK
.KaKwanHnanHHHHHHK
.KnKwaaHnanHHHHKK
..KaaaaannHHHK
...KnaaaaHKKK
.....KnnK
"""

RIGHT = """
.....KKKK
......KxxKKKK
......KhxxhhhKKK
..KKKKKhhxxxxhhhKK
...KxhhhhhhhhhGGGhK
....KhhhHHhhhgGGwGGK
...KKhxhhHHHhHHgGGGGK
...KhhhhhhhHHHHgGHgGK
....KHhGGhhhhhHHgGHgGK
....KHHHgGHHhhhHHggHgK
...KHHhhHHgnnnHHHnnnK
....KHHHHHHnanHnawKaK
.....KKHHHHnanHaawKnK
........KHHHnnaaaaaK
.........KKKHaaaanK
.............KnnK
"""

# Y=18 is the collar, y=30 the sole. Keep the white shoulder strap
# on the viewer's left even as the two arm poses trade places.
FRONT_IDLE = """
...KttjJnnnJjttK
...KjtwwJJJttjjK
..KGtJKwwwjJJjtGK
.KjjJKJjpwwjJKJjjK
KnaHK.KtjJwwK.KHanK
KbbHK.KjjtGpK.KHbbK
.KKK.KJJjjjJJK.KKK
.....KGbbHbbGK
....KbbHHHHHbbK
....KbhKK.KKhbK
....KGggK.KggGK
...KwwGGK.KGGwwK
....KKKK...KKKK
"""

BACK_IDLE = """
....KjtttttttjK
...KttpppppppttK
..KGtKbbbbbbbKtGK
.KjjJKGgbbbgGKJjjK
KnaHKKGGwbgGGKKHanK
KbbHKKbGGgGGbKKHbbK
.KKK.KHbGGGbHK.KKK
.....KJbbgbbJK
....KbHHHHHHHbK
....KbhKK.KKhbK
....KgGgK.KgGgK
....KwwwK.KwwwK
.....KKK...KKK
"""

# The satchel rides on his left hip, like the strand the profiles differ:
# facing left it shows with its chevron, facing right only a navy sliver
# peeks behind his back and the strap shows at his right shoulder.
SIDE_IDLE = """
.KJttjJjKjjK
.KwwpjtJKpppK
..KpwjGjKGbGK
.KjjKtjKKbGK
.KjjKjjKKbbK
.KjJKnaKKbbK
.KHHKbbKKbK
..KKKbbHHHK
...KbhhHbK
...KbK.KbK
..KGGgK.KgK
.KwwGGK.KwK
..KKKKK.KKK
"""

SIDE_IDLE_RIGHT = """
....KjjKjJjttJK
....KbJKJtjpwwK
....KbJKjGjwpK
....KbJKKjtKjjK
....KbJKKjjKjjK
....KbJKKanKJjK
.....KbKKbbKHHK
.....KHHHbbKKK
......KbHhhbK
......KbK.KbK
.....KgK.KgGGK
.....KwK.KGGwwK
.....KKK.KKKKK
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
...KjtwwJJJttjjK
..KGtJKwwwjJJjtGK
.KjtjKJjpwwjJKJjjK
.KjbKKKtjJwwK.KnaK
.KnaK.KjjtGpK.KbHK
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
...KjtwwJJJttjjK
..KGtJKwwwjJJjtGK
.KjjJKJjpwwjJKjtjK
.KanK.KtjJwwKKKbjK
.KHbK.KjjtGpK.KanK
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
...KttpppppppttK
..KGtKbbbbbbbKtGK
.KjbJKGgbbbgGKjtjK
.KnaKKGGwbgGGKKbjK
.KbHKKbGGgGGbKKanK
..KK.KHbGGGbHKKHbK
.....KJbbgbbJK.KK
.....KbbHHHhbK
.....KbbHKKbgK
.....KhbK.KgwK
....KggggK.KK
....KwwwwK
.....KKKK
"""

SIDE_STEP_A = """
..KJttjJjtjjK
..KwwpjtJKpppK
..KpjtGtJKGbbK
KjtjjjtjJKgGbK
KbbKKtjjJKbgGK
KnaKKKjjJKbbHK
KbbKKKJJJHHK
..KKKGHbbbhK
....KHHHhbbK
..KgKHHKKhbbK
..KggHK..KHbGK
..KppK....KGGK
...KK.....KwwK
...........KK
"""

SIDE_STEP_B = """
.KJttjJjtjjK
.KwwpjtJKpppK
.KpwjGtjKGbbK
KJJjjJtttKgGK
KbJjjJjttjKbGK
KnnKjjJJbbKbbK
KHHKKJJJKanKK
.KK.KGbbKHbK
...KhbbHKKK
.KgKbbhKHHK
.KGGbbK.KHHgK
KwwwGK...KggK
.KKKK....KppK
..........KK
"""

SIDE_STEP_A_RIGHT = """
.....KjjtjJjttJK
.....KbJKJtjpwwK
.....KbJKJtGtjpK
.....KbJKJjtjjjtjK
.....KbJKJjjtKKbbK
.....KbJKJjjKKKanK
......KHHJJJKKKbbK
......KhbbbHGKKK
......KbbhHHHK
.....KbbhKKHHKgK
....KGbHK..KHggK
....KGGK....KppK
....KwwK.....KK
.....KK
"""

SIDE_STEP_B_RIGHT = """
....KjjtjJjttJK
....KbJKJtjpwwK
....KbJKjtGjwpK
....KbJKtttJjjJJK
...KbJKjttjJjjJbK
...KbJKbbJJjjKnnK
...KKnaKJJJKKHHK
....KbHKbbGK.KK
.....KKKHbbhK
.....KHHKhbbKgK
...KgHHK.KbbGGK
...KggK...KGwwwK
...KppK....KKKK
....KK
"""

# The crown and the tips trail the shoulder rotation. The brow and face
# stay fixed on the base head, which also serves as the passing pose.
FRONT_SWING = """
...KKKK
....KxxxKKKKKK
.....KhxxxxhhhKK
.KKKKKhhhhxhhhhHK
..KhxxhhGGGGhhhhhK
..KhhhGGGwGghhhxhHK
..KhhGGGgGgHHhhhhhK
KKhGGggHGgHHHHhhHHHK
"""
BACK_SWING = """
.............KKKK
.......KKKKKxxxK
.....KKhhxxxxhK
....KHhhhhhhhhKKKKK
...KhhxxxxhhhhhxxK
..KhhxxxhhhhHHhhhK
..KhhhhhhHHHHhhGGK
.KHHhhhHHHhhhgGGgKK
..KHHHHHhhhhhGGghhhK
"""
SIDE_SWING = """
..............KKKK
.........KKKKxxxK
......KKKhhhxxxhK
....KKhhhxxxxhhKKKKKK
...KhhhhhhhGGhhhhhK
..KhhhhhhhGgHHhhhhK
.KhhhhHHhHgHHhhxhK
.KhHHhHHHHhhhhhhhKK
KhHHhHHhhhhhhHHHHhK
KhHHhHHhhhHHHHHHHK
"""

SIDE_SWING_RIGHT = """
....KKKK
.....KxxxKKKK
.....KhxxxhhhKKK
.KKKKKKhhxxxxhhhKK
..KhhhhhhhhhhhGGGhK
...KhhhhHHhhhgGGwGGK
....KhxhhHHHhHHgGGGGK
..KKhhhhhhhHHHHgGHgGK
...KhHHGGhhhhhHHgGHgGK
....KHHHgGHHhhhHHggHgK
"""


# The runner leans into the step. In the south-facing view the head
# overlaps the shoulders. From behind the pack rides high between the arms.
FRONT_RUN = """
....KttjnnnjttK
...KjtwwJJJttjjK
..KtjJKwwwjJJjtjK
.KjjtKJjpwwjKKbbK
.KbbKKKtjJwwKKnaK
.KnaKKKjjtGpK.KK
..KK.KHbbHbbHK
.....KbbHKHbbK
......KbbKKggK
......KGGKKppK
......KwwK.KK
.......KK
"""

FRONT_STRIDE = """
...KtjJnnnJjttjK
..KtjwwJJJjtKKKK
.KtjJKwwwjJKKaanK
.KjjKJjpwwjKtbbHK
.KbbKKtjJwwKjjjK
.KnaKKjjtGpJKKK
..KK.KbbHHHbK
.....KggKKbbK
.....KppKKbbK
......KK.KgGGK
.........KwwK
..........KK
"""

FRONT_STRIDE_B = """
...KttjJnnnJjtjK
...KKKKwwJJttjjK
..KnaaKKwwwJJjtjK
..KHbbtKjpwwjJKjjK
...KjjjKtjJwwKKbbK
....KKKJjjtGpKKanK
......KbbHHHbK.KK
......KbbKKggK
......KbbKKppK
.....KGGgK.KK
......KwwK
.......KK
"""

FRONT_RUN_B = """
....KttjnnnjttK
...KjtwwJJJttjjK
..KtjJKwwwjJJjtjK
..KbbKJjpwwjKJtjjK
..KanKKtjJwwKKKbbK
...KK.KjjtGpKKKanK
.....KHbbHbbHK.KK
.....KbbHKHbbK
.....KggKKbbK
.....KppKKGGK
......KK.KwwK
..........KK
"""

BACK_RUN = """
....KjtttttttjK
...KttpppppppttK
..KtjKbbbbbbbKjtK
..KjjKGgbbbgGKjjjK
..KbbKGGwbgGGKKbbK
..KanKbGGgGGbKKanK
...KKKHbGGGbHKKKK
.....KbbHKHbbK
.....KggKKbbK
.....KppKKGGK
......KK.KwwK
..........KK
"""

BACK_STRIDE = """
....KjtttttttjK
...KjtppppppptjKK
...KjKbbbbbbbKjnaK
...KjKGgbbbgGKjbbK
..KjjKGGwbgGGKjjK
.KjbKKbGGgGGbKKK
KbbK.KHbGGGbHK
KanK.KJbbgbbJK
.KK..KHHHHHHK
.....KbbbKggK
.....KbbKKppK
....KgggKKKK
....KpppK
.....KKK
"""

# Profile. The lifted heel stays visible behind the planted foot. Keep
# the forearm bent and the fist above the knee as the arm comes through.
SIDE_RUN = """
.....KJttjJK
....KjwwwtjJKK
....KjtJpjjKppK
.....KjtKtjKGbK
.....KnabjjKgGK
......KHbKjKbbK
.......KbbHHKK.KK
.......KHHKbbbKgGK
.......KggKKKKGwwK
.......KppK...KKK
........KK
"""

SIDE_STRIDE_A = """
.....KttttjjK
....KjwwtttjjKK
..KKKjpJJjtjpKKKK
.KnnnKjjjJJtjjjbbK
.KHbbKjjtjjJKGKanK
..KKjjKKKjtjJbKKK
....KKKKKGbbHbK
......KbbbhhbbK..KK
.....KbbHHKKHbbKKgpK
....KGgbKK..KHbbggpK
...KwwGGK....KKKppK
....KKKK........KK
"""

SIDE_STRIDE_B = """
.....KttttjjKK
....KjwwtttjjjKK
.KKKKjppjjjpKpbbK
KaanKKjttttjJKnnK
KHbbjjjttjjJgGKK
.KKjjjtJKjjJbbK
...KKKKKKGbHbbK
......KHHHbbbbK..KK
.....KHHHKKKbbbKKgK
....KggHK...KbbbGGK
...KppggK....KKKwwK
....KKKK........KK
"""


SIDE_RUN_B = """
.....KJttjJK
....KjwwwtjJKK
....KjjJpttKppK
.....KjtKttKGbK
.....KjtKjbKggK
......KjKanKbbK
.......KbHHKKK.KK
.......KbbKHHHKgpK
.......KGgKKKKgppK
.......KwwK...KKK
........KK
"""

SIDE_RUN_RIGHT = """
..........KJjttJK
........KKJjtwwwjK
........KbJKjjpJtjK
........KbJKjtKtjK
........KbJKjjbanK
........KbJKjKbHK
.....KK.KKHHbbK
....KGgKbbbKHHK
....KwwGKKKKggK
.....KKK...KppK
............KK
"""

SIDE_STRIDE_A_RIGHT = """
.........KjjttttK
.......KKjjtttwwjK
.....KKKKpjtjJJpjKKK
.....KbJjjjtJJjjjKnnnK
....KnaKbKJjjtjjKbbHK
.....KKKbJjtjKKKjjKK
.......KbHbbGKKKKK
...KK..KbbhhbbbK
..KpgKKbbHKKHHbbK
..KpggbbHK..KKbgGK
...KppKKK....KGGwwK
....KK........KKKK
"""

SIDE_STRIDE_B_RIGHT = """
........KKjjttttK
......KKjjjtttwwjK
......KbJKpjjjppjKKKK
.....KnnKJjttttjKKnaaK
......KKbJJjjttjjjbbHK
.......KbJJjjKJtjjjKK
.......KbbHbGKKKKKK
...KK..KbbbbHHHK
...KgKKbbbKKKHHHK
...KGGbbbK...KHggK
...KwwKKK....KggppK
....KK........KKKK
"""

SIDE_RUN_B_RIGHT = """
..........KJjttJK
........KKJjtwwwjK
........KbJKttpJjjK
........KbJKttKtjK
........KbJKbjKtjK
........KbJKnaKjK
.....KK.KKKHHbK
....KpgKHHHKbbK
....KppgKKKKgGK
.....KKK...KwwK
............KK
"""


def mirror(frame):
    return [value for i in range(0, len(frame), TILE) for value in frame[i:i + TILE][::-1]]


def mirror_torso(frame, head, dy):
    # The body turns around x=15. Keep the pack's glint on its left.
    result = mirror(frame)[1:] + [0]
    if head == BACK:
        draw(result, 12, COLLAR_Y + dy + 4, 'GGwbgGG')
    return result


def profile_x(body):
    # Let the leading glove extend one pixel beyond the idle profile.
    return 7 if body in (SIDE_STEP_A, SIDE_STEP_A_RIGHT) else 8


def pose(head, body, dy, reverse=False):
    frame = [0] * (TILE * TILE)
    x = profile_x(body) if head in (LEFT, RIGHT) else 6
    draw(frame, x, COLLAR_Y + dy, body)
    if reverse:
        frame = mirror_torso(frame, head, dy)
    draw(frame, 5, HEAD_Y + dy, head)
    return frame


def cycle(head, idle, step, other_step=None):
    contact = pose(head, idle, 0)
    first = pose(head, step, -1)
    last = pose(head, other_step or step, -1, reverse=other_step is None)
    return [contact, first, contact, last]


def run_cycle(head, passing, stride, other_stride=None, *, other_pass=None,
              side=False, front=False, accessory=None, swing=None, x=6, head_x=None):
    """Four equal beats per direction, starting on the first extended leg."""
    # Front: rise off the ground when the feet pass. Back: the head dips
    # forward on push-off. Profile: move the head two pixels ahead of the hips.
    rise, land = (-1, 1) if front else (2, 0) if side else (1, -1)
    frames = []
    for i, body in enumerate((stride, passing, other_stride or stride, other_pass or passing)):
        dy = rise if i % 2 else land
        frame = [0] * (TILE * TILE)
        if accessory:
            accessory(frame, head, dy, i)
        body_layer = [0] * (TILE * TILE)
        draw(body_layer, x, COLLAR_Y + dy, body)
        if (i == 2 and other_stride is None) or (i == 3 and head == BACK):
            body_layer = mirror_torso(body_layer, head, dy)
        frame = [c or behind for c, behind in zip(body_layer, frame)]
        pose_head = head
        if swing and i == 2:
            crest = swing.strip().splitlines()
            pose_head = '\n'.join(crest + head.strip().splitlines()[len(crest):])
        draw(frame, (3 if side else 5) if head_x is None else head_x, HEAD_Y + dy, pose_head)
        frames.append(frame)
    return frames


def sheet():
    left = cycle(LEFT, SIDE_IDLE, SIDE_STEP_A, SIDE_STEP_B)
    right = cycle(RIGHT, SIDE_IDLE_RIGHT, SIDE_STEP_A_RIGHT, SIDE_STEP_B_RIGHT)
    run_left = run_cycle(LEFT, SIDE_RUN, SIDE_STRIDE_A, SIDE_STRIDE_B,
                         other_pass=SIDE_RUN_B, side=True, swing=SIDE_SWING, x=5)
    # The runner leans into the facing direction, so the right head sits
    # two pixels further right than the walk head, mirroring the left lean.
    run_right = run_cycle(RIGHT, SIDE_RUN_RIGHT, SIDE_STRIDE_A_RIGHT,
                          SIDE_STRIDE_B_RIGHT, other_pass=SIDE_RUN_B_RIGHT,
                          side=True, swing=SIDE_SWING_RIGHT, x=5, head_x=7)
    cycles = [
        cycle(BACK, BACK_IDLE, BACK_STEP),
        cycle(FRONT, FRONT_IDLE, FRONT_STEP, FRONT_STEP_B),
        left, right,
        run_cycle(BACK, BACK_RUN, BACK_STRIDE, swing=BACK_SWING),
        run_cycle(FRONT, FRONT_RUN, FRONT_STRIDE, FRONT_STRIDE_B,
                  other_pass=FRONT_RUN_B, front=True, swing=FRONT_SWING),
        run_left, run_right,
    ]
    pixels = [c for frames in cycles for frame in frames for c in frame]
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
