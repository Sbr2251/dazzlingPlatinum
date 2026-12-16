#!/usr/bin/env python3
"""Build Design B's field sprites from 32 px layers in the game's frame order."""
import argparse
from pathlib import Path
import struct
import zlib

import boy
from boy import draw, mirror, read_indexed_png, write_indexed_png
import boy_actions

OUTPUT = boy.OUTPUT.with_name('player_f.png')
# Share the rig's symbol indices so hands, props and wheels can use the same poses.
COLORS = {
    '.': (31, 0, 31), 'K': (2, 2, 4), 'H': (4, 4, 7),
    'h': (11, 10, 14), 'x': (19, 18, 21), 's': (15, 3, 5),
    'n': (27, 17, 12), 'a': (31, 25, 21), 'w': (31, 31, 28),
    'J': (3, 5, 11), 'j': (5, 10, 19), 't': (9, 16, 26),
    'b': (7, 7, 11), 'p': (27, 26, 27), 'g': (25, 5, 6), 'G': (31, 10, 9),
}
PALETTE = [tuple(round(v * 255 / 31) for v in COLORS[k]) for k in boy.INDEX]

FRONT = """
.......KKKKKKK
.....KKpppppppKK
....KppppwwpppppK
...KpppwwwwwwppppK
..KxpppppppppppppxK
..KppwwppppppwwppxK
.KxpwpppwppwppppJKxK
.KxppxpppppppxpJjKxK
.KpxpxppxppxphKjKpxK
KxppxppxppxnhnJKxppxK
KxpxxpxhxxnaannhxxpxK
KxpxhnKKnaaaaKKnhxpxK
KxpxKnwKnaaaaKwnKxpxK
.KxxKawKaaaaaKwaKxxK
.KxhKnaaaaaaaaanKhxK
..KhKKhnaaaaanhKKhK
...KKKKsnnannsKKKK
"""
BACK = """
.......KKKKKKK
.....KKpppppppKK
....KpppwwwwppppK
...KpppppppppppppK
..KxpppppppppppppxK
..KppppppppppppppxK
.KxppwwpppppppwwppxK
.KxppppwwpppwwppppxK
.KpxppppppwppppppxpK
KxpxpppppppppppppxpxK
KxpxpppxpppppxpppxpxK
KxpxpppxpppppxpppxpxK
KxpxpxpxppxppxpxpxpxK
.KxxpxxxppxppxxxpxxK
.KxhxxxhxxxxxhxxxhxK
..KhxhhhxxhxxhhhxhK
...KKKKKhhhhhKKKKK
"""
LEFT = """
.......KKKKKKK
.....KKpppppppKK
....KpppwwppppppK
...KppwwwwpppppppK
..KppppppppppppppxK
.KxppppppppppppppxK
.KpwwpppwwppppwwppxK
KxppppxppppwwpppppxK
KxpppxJjKpppppppppxK
KxppxJjKxpppppppxppxK
KxpxnhhxppxpppppxppxK
.KhnKKKxppxpxpppxpxxK
.KnaKwxppxxpxppxxpxxK
.KaaKwxpphxxppxxxpxK
..KnaaxpxhxxxxhxxxhK
...KnaKxhKhhxxhhKhK
.....KsKKsssKKKK.K
"""

FRONT_COAT = """
...KsgGGggggggsK
...KjKgggggggKjK
..KjtwpKsssKpwtjK
..KjjwpjtwtjpwjJK
..KjjKJjtwjjJKjjK
..KwpKHHKpKHHKpwK
..KanKjjjJjjjKnaK
...KKjtjjJjjtjKK
....KKbbHKHbbKK
"""
BACK_COAT = """
...KsgggGGggggsK
...KjKssgggssKjK
..KjtKpwwwwwpKtjK
..KjjKwwwwwwwKjjK
..KjjKpppKpppKjjK
..KwpKwwKpKwwKpwK
..KanKpwwwwwpKnaK
...KKjKxxxxxKjKK
....KKbbHKHbbKK
"""
SIDE_COAT = """
.KsgGGgggggsK
.KssgggggsppK
.KtjKwpjKwwwpK
.KjjjtjjKpwwpK
.KJjjtjjKpppxK
..KHHwpKKwwpK
..KjKanKpppK
..KjjKKjjJK
..KKbbHHKK
"""
FEET = """
.....KbbKKKbbK
.....KggK.KggK
....KGggK.KggGK
....KpwwK.KwwpK
.....KKK...KKK
"""
STEP = """
.....KbbKKKbbK
.....KggK.KbbK
.....KwwK.KggK
......KK.KGgggK
.........KwwwwK
..........KKKK
"""
SIDE_FEET = """
....KbbHK
....KgggK
..KKGgggK
..KwwwwpK
...KKKKK
"""
TAIL = ["""
..KKKK
KKggggKK
sgggsGGgK
KssK.KKsK
.......K
""", """
.....KKK
..KKKggK
KKggGGsK
sgggsKK
KssK
""", """
.KKKK
KggGgKK
sgggsggK
KssKKsggK
.....KKK
"""]


def scarf(frame, facing, y, phase, run=False):
    x = 19 if facing == LEFT else 18
    draw(frame, x, y - int(run), TAIL[phase])


def walk(facing, step, run=False, contest=False):
    side = facing == LEFT
    y = 18 + int(run) - int(bool(step))
    frame = [0] * 1024
    if side:
        if step or run:
            pose = (boy.SIDE_RUN, boy.SIDE_STRIDE_A, boy.SIDE_STRIDE_B) if run else (
                boy.SIDE_IDLE, boy.SIDE_STEP_A, boy.SIDE_STEP_B)
            legs = pose[step].strip().splitlines()[7:]
            draw(frame, 9, y + 7, '\n'.join(legs).replace('h', 'b').replace('p', 'w'))
        else:
            draw(frame, 9, y + 8, SIDE_FEET)
    else:
        feet = STEP if step else FEET
        if run:
            feet = '\n'.join(feet.strip().splitlines()[1:])
        draw(frame, 6, y + 8, feet)
        if step == 2:
            frame = mirror(frame)[1:] + [0]
    scarf(frame, facing, y - 1, step, run)
    coat = {FRONT: FRONT_COAT, BACK: BACK_COAT, LEFT: SIDE_COAT}[facing]
    if contest:
        coat = coat.replace('w', 'G').replace('p', 'g').replace('t', 'w')
    draw(frame, 9 if side else 6, y, coat)
    if step and side:
        draw(frame, 8 if step == 1 else 14, y + 2,
             '...KtjK\n..KtjjK\n.KjjjK\nKwpKK\nKanK\n.KK' if step == 1 else
             'KjtK\nKjttK\n.KjjjK\n..KKpwK\n...KnaK\n....KK')
    elif step:
        arm = [0] * 1024
        draw(arm, 7, y + 1,
             '..KjjK\n.KtjK\nKjjjK\nKwpK\nKanK\n.KK' if not run else
             '..KjjK\n.KtjanK\nKjjwpK\nKjjKK\n.KK')
        draw(arm, 20, y + 3, 'jtjK\njjjK\nKwpK\nKanK\n.KK')
        if step == 2:
            arm = mirror(arm)[1:] + [0]
        frame = [a or b for a, b in zip(arm, frame)]
    draw(frame, 5 - 2 * int(side and run), y - 17, facing)
    return frame


def sheet(contest=False):
    pixels = []
    for run in ([False] if contest else [False, True]):
        for facing in (BACK, FRONT, LEFT, LEFT):
            for step in (0, 1, 0, 2):
                frame = walk(facing, step, run, contest)
                if len(pixels) // 1024 % 16 >= 12:
                    frame = mirror(frame)
                pixels.extend(frame)
    return 32, len(pixels) // 32, pixels, PALETTE


def dress(frame, facing, nod=0, lean=0, dy=0, dx=0, rows=13, arms=(), look=False, wave=0):
    """Retain the shared action's hand and prop layers over the new coat and hair."""
    base = boy_actions.pose(facing, nod=nod, lean=lean, dy=dy, dx=dx, rows=rows, arms=arms)
    face = {boy.FRONT: FRONT, boy.BACK: BACK, boy.LEFT: LEFT}[facing]
    girl = [0] * 1024
    y = 18 + dy
    side = face == LEFT
    scarf(girl, face, y - 1, wave)
    coat = {FRONT: FRONT_COAT, BACK: BACK_COAT, LEFT: SIDE_COAT}[face]
    x = 9 if side else 6
    draw(girl, x + dx, y, '\n'.join(coat.strip().splitlines()[:rows]))
    if rows == 13:
        draw(girl, x + dx, y + 8, SIDE_FEET if side else FEET)
    for arm in arms:
        for line in range(y + 2, y + 7):
            start = line * 32 + arm + dx
            girl[start:start + 5] = [0] * 5
    if nod == -1:
        draw(girl, 11 + dx, 17 + dy, 'sgGGggggs')
    if look:
        base[:576] = mirror(boy_actions.pose(boy.LEFT))[:576]
        head = [0] * 1024
        draw(head, 5, 1, LEFT)
        girl[:576] = mirror(head)[:576]
    else:
        draw(girl, 5 + dx + lean, 1 + dy + nod, face)
    # The original rig draws tools and limbs after the torso. Preserve those
    # changes, including transparent cuts for the fishing rod and bicycle.
    return [new if src == old else src for src, old, new in zip(frame, base, girl)]


def actions():
    up, down, side = boy.BACK, boy.FRONT, boy.LEFT
    both = (6, 20)
    for name, (_, height, px, _) in boy_actions.sheets():
        if name == 'contest':
            yield name, sheet(contest=True)
            continue
        frames = []
        for i in range(height // 32):
            f = px[i * 1024:(i + 1) * 1024]
            if name == 'bike':
                if i in (0, 1, 2, 3, 4, 5, 6, 7, 20, 21):
                    front = 4 <= i <= 7 or i == 21
                    f = dress(f, down if front else up, nod=i % 2 if i < 8 else 0,
                              rows=6, arms=both, wave=i % 3)
                    if not front:
                        draw(f, 12, 22, 'pwwKwwp\nwwKpKww\npwwwwwp\nKxxxxxK')
                elif i in (12, 13, 14, 15, 18, 19, 23):
                    f = mirror(frames[i - (4 if i < 16 else 2 if i < 20 else 1)])
                else:
                    f = dress(f, side, lean=-2 if i < 12 else 0,
                              nod=-int(i == 17), rows=6, wave=i % 3)
            elif name == 'fishing':
                if i >= 12:
                    f = mirror(frames[i - 4])
                else:
                    facing = (up, down, side)[i // 4]
                    f = dress(f, facing, dx=3 if i >= 10 else 0, lean=-2 if i >= 10 else 0,
                              nod=[1, 2, -1, 0][i % 4], arms=((20,), (6,), ())[i // 4])
            elif name in ('holding_pokeball', 'vs_seeker'):
                f = dress(f, down, lean=(-1, 1)[i] if i < 2 else -2,
                          nod=2 if i < 2 else int(i == 2), rows=13 if i < 2 else 7, arms=both)
            elif name == 'pokecenter_heal':
                look = i in (0, 1, 9, 10)
                f = dress(f, up, look=look, nod=-int(i in (3, 7)),
                          arms=(20,) if look else () if i == 11 else both)
            elif name == 'poketch':
                f = (mirror(frames[i - 3]) if i >= 9 else
                     dress(f, (up, down, side)[i // 3], nod=(-1, 1, 2)[i % 3],
                           arms=both if i < 6 else ()))
            elif name == 'save':
                f = dress(f, down, nod=i * 2, arms=(6,) if i else ())
            elif name == 'sprayduck':
                f = dress(f, up, nod=-int(i in (1, 3, 6)), arms=(6,))
            elif name == 'surf':
                f = (mirror(frames[2]) if i == 3 else
                     dress(f, (up, down, side)[i], dy=2, lean=-int(i == 2), rows=7))
            else:
                raise ValueError(name)
            frames.append(f)
        yield name, (32, height, [p for frame in frames for p in frame], PALETTE)


def underground():
    _, _, px, colors = sheet()
    # Dawn's archive member takes an 8-bit source and converts to 4-bit.
    # Keep index 13 black for the entrance hole sharing this palette.
    order = (4, 0, 8, 1, 3, 5, 7, 9, 11)
    colors = colors.copy()
    colors[1], colors[13] = colors[13], (0, 0, 0)
    remap = {1: 13, 13: 1}
    frames = [remap.get(p, p) for i in order for p in px[i*1024:(i+1)*1024]]
    return 32, 288, frames, colors + [(0, 0, 0)] * 240


def write_8bit(path, w, h, px, colors):
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))
    rows = b''.join(b'\0' + bytes(px[y:y+w]) for y in range(0, w*h, w))
    path.write_bytes(b'\x89PNG\r\n\x1a\n'
                     + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 3, 0, 0, 0))
                     + chunk(b'PLTE', bytes(v for color in colors for v in color))
                     + chunk(b'tRNS', b'\0') + chunk(b'IDAT', zlib.compress(rows, 9))
                     + chunk(b'IEND', b''))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    outputs = {OUTPUT: sheet()}
    outputs.update({OUTPUT.with_name(f'player_f_{name}.png'): art for name, art in actions()})
    outputs[boy.ROOT / 'res/graphics/underground_map_transition/dawn.png'] = underground()
    for path, art in outputs.items():
        if args.check:
            if read_indexed_png(path) != art:
                raise SystemExit(f'{path} differs from Design B')
        else:
            (write_8bit if len(art[3]) == 256 else write_indexed_png)(path, *art)
