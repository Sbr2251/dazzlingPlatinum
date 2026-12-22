#!/usr/bin/env python3
"""Build Design B's field sprites from 32 px layers in the game's frame order."""
import argparse
from functools import cache, partial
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


# Let the tips of the bob trail the change of shoulder. Keep the eye line,
# hair clip and facial shading locked in place through the gust.
FRONT_SWING = """
.......KKKKKKK
.....KKpppppppKK
....KpppwwppppppK
...KppwwwwwwpppppK
..KpwwppppppwwpppxK
.KxpwppwppwpppppJKxK
.KxppxpppppppxpJjKxK
.KpxpxppxppxphKjKpxK
KxppxppxppxnhnJKxppxK
KxpxxpxhxxnaannhxxpxK
KxpxhnKKnaaaaKKnhxpxK
KxpxKnwKnaaaaKwnKxpxK
KxpxKawKaaaaaKwaKxxK
KhxhKnaaaaaaaaanKhxK
.KhKKKhnaaaaanhKKKK
..K..KKsnnannsKK
"""
BACK_SWING = """
.......KKKKKKK
.....KKpppppppKK
....KppppwwwwpppK
...KpppppppppppppK
..KxpppppppppppppxK
.KxpppwwppppppwwppxK
.KxpppppwwpppwwpppxK
.KpxpppppppwpppppxpK
KxpxpppppppppppppxpxK
KxpxpppxpppppxpppxpxK
KxpxpppxpppppxpppxpxK
KxpxpxpxppxpppxxpppxK
.KxxpxxxppxppxxxpxpxK
..KhxxxhxxxxxxhxxxhxK
...KhhhhxxhxxhhhxhKhK
....KKKKhhhhhKKKK..K
"""
SIDE_SWING = """
.......KKKKKKK
.....KKpppppppKK
....KppppwwpppppK
...KpppwwwwppppppK
.KxppppppppppppppxK
.KpwwppppwwppppwwpxK
KxppppxpppppwwppppxK
KxpppxJjKpppppppppxK
KxppxJjKxpppppppxppxK
KxpxnhhxppxpppppxppxK
.KhnKKKxppxpxppppxpxK
.KnaKwxppxxpxppxxpxxK
.KaaKwxpphxxppxxxpxxK
..KnaaxpxhxxxxhxxxxhK
...KnaKxhKhhxxhhKhKhK
.....KsKKsssKKKK.K..K
"""

# The two passing poses exchange which cuff sits high, and which sole
# clears the ground. The scarf and hair clip keep their own orientation.
FRONT_PASS = """
...KsgGGggggggsK
..KjtKssgggssKtjK
.KjjjwpjtwjjpwjjjK
.KjjKKjjtwtjjKKwpK
KjwpKKHHKpKHHKKnaK
KanK.KjjjJjjjK.KK
.KK..KjtjJjtjK
.....KbbHKHggK
.....KGgK.KppK
.....KwwK..KK
......KK
"""
FRONT_STRIDE = """
...KsgGGggggggsK
..KjtKgggggsKKKK
.KjjjwpjtwjKaanK
.KjjKKjjtwjKwpjK
.KwpKKHHKpKHjjK
.KnaKKjtjjjjKK
..KK.KjjjJjjK
.....KggKKbbK
.....KppKKggK
......KK.KGggK
.........KwwK
..........KK
"""
BACK_PASS = """
....KggGGggggsK
...KjKssgggssKjK
..KjtKpwwwwwpKtjK
.KjjjKwwwwwwwKjjK
.KjjKKpppKpppKwpK
KjwpKKwwKpKwwKnaK
KanK.KpwwwwwpKKK
.KK..KKbbHggKK
.....KggKKppK
.....KppK.KK
......KK
"""
BACK_STRIDE = """
.....KsgGGggggsK
....KjjKssggssKKK
....KjKpwwwwwpKnaK
...KjjKwwwwwwwKpwK
..KjtjKpppKpppKjK
.KjjjKKwwKpKwwKK
KwpKK.KpwwwwpKK
KanK..KKpppKKK
.KK...KbbHbbK
......KggKbbK
......KppKggK
.......KKKGggK
.........KwwwK
..........KKK
"""

# The hand passes the belt between strides. Keep the satchel at the rear
# shoulder and a muted sole on the lifted heel behind the support foot.
SIDE_PASS_A = """
.....KsgGGgggsK
....KjjKssggsspK
....KjwpKjttKwwK
...KnaKKKJJjKwwK
....KKKjjKjtKppK
......KjjKwpKppKKK
.......KjKanKKKKgpK
........KbbKKbbgppK
.........KggK.KKKK
.........KwwK
..........KK
"""
SIDE_PASS_B = """
.....KsgGGgggsK
....KjjKssggsspK
....KjwpKjtjKwwK
....KjjjtjtJKwwK
....KKjtjKjjKppK
...KwpjKKjjjKppK
...KnaK.KjbbKK.KK
....KK..KKbHbgKgpK
........KgggK.KppK
........KwwwK..KK
.........KKK
"""
SIDE_STRIDE_A = """
.....KsgGGgggsK
....KjKssggssKK
....KwpKjtjtjtttKKK
....KanKjjJJtjjjwpKK
.....KnKjjjJKwwpKnaK
......KKKjtjJwwpKKK
........KjjjKppK
.......KKKbbbbK..KK
......KbbbbKKbbKKgpK
......KggKK.KbbgggpK
.....KGGK...KKKKppK
....KwwgK.......KK
.....KKK
"""
SIDE_STRIDE_B = """
.....KsgGGgggsK
....KjKssggsspKKK
.KKKKjwpjjjtKwpwpK
KaanKKjtttjjKwwnaK
KpwjjjjtjjjjKwwKK
.KKjjjtJKjjjKppK
...KKKKKKKjjjKK
........KbbbbbK
....KKKKbbKKKbbK
...KgggbKK..KgggK
...KwwgK.....KgpwK
....KKK.......KppK
...............KK
"""

# A travelling fold delays the scarf tip by a beat behind the shoulder.
SIDE_TAIL = ("""
......KKKK
.KKKKKgggK
KggGGggsK
sgggssKK
.KKK
""", """
..KKKK
KKggggKKKK
gGGgssgggK
ssKK..KKsK
........K
""", """
..KKKK
.KggggKK
KggGGggKKK
.KKsssgggK
...KKKKKK
""", """
....KKKK
..KKggggKK
KKgGGssggK
ggssK..KK
ssKK
""")


def run_layers(frame, facing, dy, phase):
    if facing == LEFT:
        draw(frame, 20, 16 + dy, SIDE_TAIL[phase])
    else:
        draw(frame, 19, 17 + dy, TAIL[(1, 0, 2, 0)[phase]])
    if phase % 2 == 0:
        return
    # Draw the passes here, behind the head, so that the shared rig can
    # use different limbs in each pass without reflecting the scarf.
    y = boy.COLLAR_Y + dy
    if facing == LEFT:
        draw(frame, 5, y, SIDE_PASS_A if phase == 1 else SIDE_PASS_B)
        if phase == 1:
            draw(frame, 20, y - 4, 'KxxK\n.KhhK\n..KhK\n...K')
    else:
        body = [0] * 1024
        draw(body, 6, y, FRONT_PASS if facing == FRONT else BACK_PASS)
        if phase == 3:
            body = mirror(body)[1:] + [0]
        frame[:] = [c or behind for c, behind in zip(body, frame)]
        if phase == 1:
            draw(frame, 4, y - 3, 'KxhK\nKhK\n.KK')
        else:
            draw(frame, 23, y - 3, 'KhxK\n.KhK\n.KK')


def scarf(frame, facing, y, phase):
    x = 19 if facing == LEFT else 18
    draw(frame, x, y, TAIL[phase])


def walk(facing, step, contest=False):
    side = facing == LEFT
    dy = -int(bool(step))
    y = boy.COLLAR_Y + dy
    frame = [0] * 1024
    if side:
        if step:
            pose = (boy.SIDE_IDLE, boy.SIDE_STEP_A, boy.SIDE_STEP_B)
            legs = pose[step].strip().splitlines()[7:]
            draw(frame, boy.profile_x(pose[step]), y + 7, '\n'.join(legs).replace('h', 'b').replace('p', 'w'))
        else:
            draw(frame, 9, y + 8, SIDE_FEET)
    else:
        feet = STEP if step else FEET
        draw(frame, 6, y + 8, feet)
        if step == 2:
            frame = mirror(frame)[1:] + [0]
    scarf(frame, facing, y - 1, step)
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
             '..KjjK\n.KtjK\nKjjjK\nKwpK\nKanK\n.KK')
        draw(arm, 20, y + 3, 'jtjK\njjjK\nKwpK\nKanK\n.KK')
        if step == 2:
            arm = mirror(arm)[1:] + [0]
        frame = [a or b for a, b in zip(arm, frame)]
    draw(frame, 5, boy.HEAD_Y + dy, facing)
    return frame


def sheet(contest=False):
    cycles = [[walk(face, step, contest) for step in (0, 1, 0, 2)] for face in (BACK, FRONT, LEFT)]
    cycles.append(list(map(mirror, cycles[-1])))
    if not contest:
        left = boy.run_cycle(LEFT, '', SIDE_STRIDE_A, SIDE_STRIDE_B,
                             side=True, accessory=run_layers, swing=SIDE_SWING, x=5)
        cycles.extend([
            boy.run_cycle(BACK, '', BACK_STRIDE, accessory=run_layers, swing=BACK_SWING),
            boy.run_cycle(FRONT, '', FRONT_STRIDE, front=True, accessory=run_layers, swing=FRONT_SWING),
            left, map(mirror, left),
        ])
    pixels = [c for frames in cycles for frame in frames for c in frame]
    return 32, len(pixels) // 32, pixels, PALETTE


@cache
def action_pose():
    """Keep the prop masks independent of changes to the male character.

    The shared actions paint hands and tools over a base pose. The comparison
    in dress() needs the original unpainted layers, including the hidden collar.
    Each 32px cell stores head above body, in back/front/profile order.
    """
    path = Path(__file__).with_name('action_reference.png')
    width, height, pixels, _ = read_indexed_png(path)
    assert (width, height) == (32, 96)
    keys = list(boy.INDEX)
    rows = [''.join(keys[p] for p in pixels[i:i + width]).rstrip('.') for i in range(0, len(pixels), width)]
    reference = {}
    for facing, y in zip((boy.BACK, boy.FRONT, boy.LEFT), (0, 32, 64)):
        reference[facing] = ('\n'.join(rows[y:y + 16]), '\n'.join(rows[y + 16:y + 32]))
    return partial(boy_actions.pose, reference=reference)


def dress(frame, facing, nod=0, lean=0, dy=0, dx=0, rows=13, arms=(), look=False, wave=0):
    """Retain the shared action's hand and prop layers over the new coat and hair."""
    pose = action_pose()
    base = pose(facing, nod=nod, lean=lean, dy=dy, dx=dx, rows=rows, arms=arms)
    face = {boy.FRONT: FRONT, boy.BACK: BACK, boy.LEFT: LEFT}[facing]
    girl = [0] * 1024
    y = boy.COLLAR_Y + dy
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
        end = boy.HEAD_END * boy.TILE
        base[:end] = mirror(pose(boy.LEFT))[:end]
        head = [0] * 1024
        draw(head, 5, boy.HEAD_Y, LEFT)
        girl[:end] = mirror(head)[:end]
    else:
        draw(girl, 5 + dx + lean, boy.HEAD_Y + dy + nod, face)
    # The original rig draws tools and limbs after the torso. Preserve those
    # changes, including transparent cuts for the fishing rod and bicycle.
    return [new if src == old else src for src, old, new in zip(frame, base, girl)]


def actions():
    up, down, side = boy.BACK, boy.FRONT, boy.LEFT
    both = (6, 20)
    for name, (_, height, px, _) in boy_actions.sheets(action_pose()):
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
