#!/usr/bin/env python3
"""Render the boy's alternate field poses using the walker's head, clothes and palette.

Each list follows the original order in res/graphics/field_sprites/frame_sequences.
Run after boy.py, or use --check to compare all sheets to their source art.
"""
import argparse

import boy
from boy import draw, mirror
from integrate_mawile_overworld_sprite import read_indexed_png, write_indexed_png

UP, DOWN, SIDE = boy.BACK, boy.FRONT, boy.LEFT
BODIES = {UP: (6, boy.BACK_IDLE), DOWN: (6, boy.FRONT_IDLE), SIDE: (8, boy.SIDE_IDLE)}
DRAW = boy.INDEX


def pose(head, *, dx=0, dy=0, lean=0, nod=0, rows=13, arms=(), reference=None):
    """Keep the head and jacket aligned while leaning, ducking or extending an arm."""
    frame = [0] * 1024
    x, body = BODIES[head]
    if reference is not None:
        # The reference sheet keeps the original side-body alignment.
        if head == SIDE:
            x = 9
        head, body = reference[head]
    draw(frame, x + dx, boy.COLLAR_Y + dy, '\n'.join(body.strip().splitlines()[:rows]))
    for arm in arms:
        for y in range(20, 25):
            index = (y + dy) * 32 + arm + dx
            frame[index:index + 5] = [0] * 5
    if nod == -1:
        draw(frame, 11 + dx, 17 + dy, 'KJjtttjjK')
    draw(frame, 5 + dx + lean, boy.HEAD_Y + dy + nod, head)
    return frame


def mirror_side(frame, head_shift=(0, 0), body_shift=(0, 0), satchel=True):
    """Mirror a left-facing profile to the right, keeping the asymmetries.

    The gold strand is on his right side, so the mirrored head gains the
    full strand; the satchel is on his left hip, so facing right it shrinks
    to a sliver behind his back. Shifts are the left frame's head/body
    offsets from the idle pose, which mirror to the opposite direction.
    """
    result = mirror(frame)
    hair = {DRAW[c] for c in 'HhxKGg'}
    strand = set()
    for dy, row in enumerate(boy.RIGHT.strip().splitlines()):
        for dx, key in enumerate(row):
            if key in 'Ggw':
                x, y = 5 - head_shift[0] + dx, boy.HEAD_Y + head_shift[1] + dy
                strand.add((x, y))
                if 0 <= x < 32 and 0 <= y < 32 and result[y * 32 + x] in hair:
                    result[y * 32 + x] = DRAW[key]
    # The mirrored crown tip lands at the back of the head; the strand is
    # the only gold in his hair, so clear any other gold up there.
    for y in range(boy.HEAD_Y + head_shift[1], boy.HEAD_Y + head_shift[1] + 12):
        for x in range(32):
            if 0 <= y < 32 and (x, y) not in strand and result[y * 32 + x] in (DRAW['G'], DRAW['g']):
                result[y * 32 + x] = DRAW['h']
    if satchel:
        bag = {DRAW[c] for c in 'bpGgKJj'}
        x0, y0 = 11 - body_shift[0], 19 + body_shift[1]
        for y in range(y0, y0 + 5):
            for dx, key in enumerate((None, 'K', 'b', 'J')):
                x = x0 + dx
                if 0 <= x < 32 and 0 <= y < 32 and result[y * 32 + x] in bag:
                    result[y * 32 + x] = DRAW[key] if key else 0
        x, y = x0 + 3, y0 + 5
        if 0 <= x < 32 and 0 <= y < 32 and result[y * 32 + x] in bag:
            result[y * 32 + x] = DRAW['K']
    return result


def save(pose=pose):
    duck = pose(DOWN, nod=2, arms=(6,))
    draw(duck, 7, 19, """
..Kjtj
.KGtjj
KjjjJJ
KjjbbaK
.KJbbnK
..KKKK
""")
    return [pose(DOWN), duck]


def hold_item(frame, ball, stage):
    overhead = stage > 0
    # Keep the free fist close to the coat and tuck the elbow under the
    # item. The hand travels one pixel inward and five up beside the head.
    draw(frame, 6 if overhead else 7, 19 if overhead else 20, """
...KKKK
.KbjtjK
KnaKjJK
KnbKJK
.KKKK
""")
    if overhead:
        draw(frame, 18, 14, """
...KnaK
...KbbK
..KjtjK
..KjGJK
.KjtjJK
KjtjJK
KjjJK
KJJK
.KK
""")
    else:
        draw(frame, 19, 19, """
..KjnaK
KjtjbbK
KjtGjK
KjjJK
.KKK
""")
    if ball:
        device = """
..KKK
.KsssK
KswsssK
KKKwKKK
KwwpwwK
.KwwwK
..KKK
"""
    else:
        device = """
..KKK
.KwwwK
KwtjtwK
KwtbtwK
.KwtwK
.KwpwK
..KpK
"""
        if stage and stage % 2 == 0:
            device = device.replace('j', 'w').replace('b', 'w').replace('t', 'w')
    draw(frame, 20 if overhead else 21, 7 if overhead else 12, device)


def raised_item(ball, pose=pose):
    # Wind up, raise at shoulder height, then extend above the ear.
    wind = pose(DOWN, lean=-1, nod=2, arms=(6, 20))
    draw(wind, 6, 19, """
..Kjj..........jjK
.Kjtj..........jtjK
.KttjK........KjttK
.KjjbbnaK..KanaJjjK
..KJbbnnK..KnnbbjK
...KKKKK....KKKKK
""")
    turn = pose(DOWN, lean=1, nod=2, arms=(6, 20))
    draw(turn, 6, 19, """
..Kjj.........KjjK
.Kjtj.........jtjK
KttjJ........KjjjK
KjjjtjjK..KabbjjK
.KJjjbbnaKnnbbjK
..KKKKKKKKKKKKK
""")
    frames = [wind, turn]
    for stage in range(2 if ball else 11):
        frame = pose(DOWN, lean=-2, nod=1 if stage == 0 else 0, rows=7, arms=(6, 20))
        draw(frame, 7, 25, """
...KbbbHHHHbbK
..KbbbKKKKbbbbK
.KGGgbK....KbbK
.KwwwK.....KgGGK
..KKK......KwwwK
............KKK
""")
        hold_item(frame, ball, stage)
        frames.append(frame)
    return frames


def heal(pose=pose):
    # Look over the right shoulder, offer the balls, wait, then put them away.
    # The counter is straight ahead, so from behind the original game
    # foreshortens that reach almost away: the hands only peek out beside
    # the shoulders, inside the idle silhouette, with a stub of sleeve
    # dropping back to the torso. Drawing the arms out to the sides instead
    # reads as a T-pose, because the give animation is a one-shot that
    # parks on frame 5 for the whole heal (sPokecenterHealBillboardAnims
    # covers ticks 0-20 and heal_pokecenter.json keys frame 6 at tick 20).
    # Frame 5 is therefore the plain idle pose, exactly as the original
    # sheet makes it identical to the last frame; the player simply stands
    # with arms at their sides while the machine works. This sheet has no
    # other facing, since every nurse and the lab table are faced north.
    over = pose(UP, arms=(20,))
    end = boy.HEAD_END * boy.TILE
    over[:end] = [0] * end
    draw(over, 5, boy.HEAD_Y, boy.RIGHT)
    reach = over.copy()
    # The free hand stays down by the satchel, then slips behind the pack.
    draw(over, 20, 20, """
tjK
JjjK
KHanK
KHbbK
.KKK
""")
    draw(reach, 20, 20, """
tjK
JjjK
KjK
KnaK
.KKK
""")

    def offer(step):
        # Halfway out, fully offered with the head dipping, then lowering
        # again a pixel below halfway (the original frames 2, 3 and 4).
        frame = pose(UP, nod=-1 if step == 1 else 0, arms=(6, 20))
        arm = ["""
.KK
KnaK
KbbjK
.KjjK
..KK
""", """
.KK
KnaK
KbbjK
.KjjK
..KJK
...K
""", """
.KK
KnaK
KbbjK
.KjjK
..KK
"""][step]
        for _ in range(2):
            draw(frame, 7, [18, 17, 19][step], arm)
            frame = mirror(frame)[1:] + [0]
        return frame

    return [over, reach, offer(0), offer(1), offer(2), pose(UP), offer(2),
            offer(1), offer(0), reach, over, pose(UP)]


def spray(pose=pose):
    frames = []
    for height in [0, 1, 0, 1, 0, 2, 3]:
        frame = pose(UP, nod=-(height % 2), arms=(6,))
        draw(frame, 6, 18, """
..Kjj
.Ktjj
KjtjJ
KjjJK
.KKK
""")
        draw(frame, 1, 21 - height, """
.ppp.KKKKK
KwttKanbjj
.KwtKnbJJJ
..KwwKKKK
...KKK
""")
        frames.append(frame)
    return frames


def poketch(pose=pose):
    frames = []
    for head in (UP, DOWN, SIDE):
        for step in range(3):
            frame = pose(head, nod=[-1, 1, 2][step], arms=() if head == SIDE else (6, 20))
            if head == UP:
                if step == 0:
                    draw(frame, 3, 15, """
.KKK
KanbK
KnbbJK
.KttjjKK
..KjjjjJ
...KJJJJ
....KKKK
""")
                    draw(frame, 20, 18, """
jjjK
jtjjK
JjtjK
KjjJK
KJbbK
.KnaK
.KKK
""")
                else:
                    for _ in range(2):
                        draw(frame, 7, 18, """
.Kjj
Ktjj
KjjJ
KJJJ
.KKK
""")
                        frame = mirror(frame)[1:] + [0]
            elif head == DOWN:
                draw(frame, 7, 18 if step == 0 else 20, """
.Kjtj.......jtjK
KjtjjbanKKGwtjtjK
KjjjJbnaKKGbjjjjK
.KJJJKKKKKKJJJJK
..KKK......KKKK
""")
            else:
                draw(frame, 6, 17 if step == 0 else 20, """
.KKKKKK.jjK
KnaKwtGjtjjK
KnbKbbGjjjtjK
.KKKJJJJJjJK
......KKKKK
""")
                draw(frame, 12, 23, """
KjJJJK
KbbbhK
KbhhhK
""")
            frames.append(frame)
    return frames + [mirror_side(f, head_shift=(0, nod))
                     for f, nod in zip(frames[6:], [-1, 1, 2])]


def surf(pose=pose):
    frames = []
    for head in (UP, DOWN, SIDE):
        frame = pose(head, dy=2, lean=-1 if head == SIDE else 0, rows=7)
        if head == SIDE:
            draw(frame, 8, 23, """
....KjjGjK
...KJjjJK
..KbbJJKbK
..KanKbbbK
..KKKbbKKK
..KGGgK
..KwwwK
...KKK
""")
        else:
            draw(frame, 6, 26, """
.KnbKbbHHHHHbbKbnK
..KKKbbKKKKKbbKKK
...KGggK...KggGK
...KwwwK...KwwwK
....KKK.....KKK
""")
        frames.append(frame)
    return frames + [mirror_side(frames[-1], head_shift=(-1, 2), body_shift=(0, 2))]


def contest():
    # Navy tailcoat, gold buttons, formal shoes and a turquoise bow tie.
    frames = []
    walker = boy.sheet()[2]
    lapel_colors = {DRAW[c] for c in 'JjtbphgGw'}
    for facing, offset in [(UP, 0), (DOWN, 4), (SIDE, 8), (boy.RIGHT, 12)]:
        for i in range(4):
            y = boy.COLLAR_Y - i % 2
            start = 1024 * (offset + i)
            frame = walker[start:start + 1024]
            for j in range(y * 32, 1024):
                if frame[j] in lapel_colors:
                    frame[j] = DRAW['b' if j < (y + 10) * 32 else 'H']
            if facing == UP:
                draw(frame, 11, y, """
JjjtttjjJ
ppppppppp
bpppppppb
bbbbbbbbb
bHbbbbbHb
bHbbbbbHb
bbHHHHHbb
bbbg.gbbb
""")
            elif facing == DOWN:
                draw(frame, 11, y, """
pptnnntpp
bpjtttjpb
bppwwwppb
bbpwwwpbb
bbbpwpbbb
bbbpgpbbb
bbbpGpbbb
""")
            elif facing == SIDE:
                draw(frame, 10, y, """
KpjjjpppbKK
KtwpppbbbbK
KwpbbbbbbbK
KpbbbbbbbbK
........HbK
........HbK
""")
                for row in range(y, y + 6):
                    frame[row * 32 + 21:row * 32 + 23] = [0, 0]
            else:
                # Right profile from the walker's right frames (strand in
                # full, no satchel under the tailcoat), lapel mirrored.
                draw(frame, 11, y, """
KKbpppjjjpK
KbbbbpppwtK
KbbbbbbbpwK
KbbbbbbbbpK
KbH........
KbH........
""")
                for row in range(y, y + 6):
                    frame[row * 32 + 9:row * 32 + 11] = [0, 0]
            frames.append(frame)
    return frames


def rod_behind(frame, y, x):
    """Only draw the visible shaft segments behind the trainer."""
    for k, color in enumerate('pb'):
        idx = 32 * y + x + k
        if not frame[idx]:
            frame[idx] = DRAW[color]


def fishing(pose=pose):
    frames = []
    for head in (UP, DOWN, SIDE):
        for step in range(4):
            cast = step >= 2
            frame = pose(head, dx=3 if head == SIDE and cast else 0,
                         lean=-2 if head == SIDE and cast else 0, nod=[1, 2, -1, 0][step],
                         arms={UP: (20,), DOWN: (6,), SIDE: ()}[head])
            if head == SIDE:
                if not cast:
                    for y in range(9 + step, 19):
                        rod_behind(frame, y, 29 - (y - 9 - step))
                    draw(frame, 6, 19, """
..KKK..jjjK
.KanbKjtGjjK
.KnbbKjjjtjK
..KKJJJJJjJK
.....KKKKKJK
......KjjGjK
""")
                else:
                    draw(frame, 9, 17, """
..KKK
.KanbKKKK
.KnbbKjtGjjK
.KanbKjjjtjK
.KnbKJJJJJJK
..KKKKKKjjJK
.....KjjJJJK
.....KjjJJJK
.....KbbbbbK
""")
                    draw(frame, 1, 12 if step == 2 else 19, """
pp
bbp
..bpp
...bbp
.....bpp
......bbp
........bpg
.........bg
""" if step == 2 else "pppppppppg\nbbbbbbbbbg")
            elif head == UP:
                draw(frame, 20, 17, """
....KanK
.KKKjbbK
KjtjtjK
KjGjjK
KJJJK
.KKK
""")
                if step < 2:
                    draw(frame, 24, 13 + step, """
.....pp
...ppbb
..pbb
.pb
pg
""")
                else:
                    for y in range(1, 18):
                        x = 28 - y // 4 if step == 2 else 13 + y * 2 // 3
                        rod_behind(frame, y, x)
            else:
                draw(frame, 6, 18, """
...Kjt
..Kjtj
.KjtjJ
.KjjtbbanK
..KJJbbnnK
...KKKKKK
""")
                if step < 2:
                    for y in range(1, 20):
                        x = 5 + y // 4 if step == 0 else 13
                        rod_behind(frame, y, x)
                elif step == 2:
                    draw(frame, 7, 22, """
.....gb
....pb
...pb
...pb
..pb
..pb
.pb
.pb
pb
""")
                else:
                    for y in range(22, 31):
                        draw(frame, 14, y, 'gb' if y == 22 else 'pb')
            frames.append(frame)
    return frames + [mirror_side(f, head_shift=((3 if step >= 2 else 0)
                                                 + (-2 if step >= 2 else 0), nod),
                                  body_shift=(3 if step >= 2 else 0, 0))
                     for step, (f, nod) in enumerate(zip(frames[8:], [1, 2, -1, 0]))]


# Bicycle. Wheels and pedals move independently for the wheelie and mounting keyframes.
WHEEL = """
..KKKK
.KxxxxK
Kxp..pxK
Kx.px.xK
Kx.xppxK
Kxp..pxK
.KxxxxK
..KKKK
"""


def bike_side(step, pose=pose):
    raised = step == 5
    frame = pose(SIDE, lean=-2 if step < 4 else 0, nod=-1 if raised else 0, rows=6)
    wheel = WHEEL if step % 2 == 0 else WHEEL.replace('p', '.')
    draw(frame, 3, 20 if raised else 23, wheel)
    draw(frame, 19, 23, wheel)
    draw(frame, 6, 20, """
..KKKKK
..pppppK
..gGbbbKbbKKKK
.g.gGbbbKbgggg
.g..gGbbKg..gg
g....gGbg....gg
g.....ggg.....ggg
g......ggggggggggg
""")
    draw(frame, 6, 18 if raised else 19, """
.KKKK..KjjK
KanbKjjjGtjK
KnbbJjjjjjK
.KKKKJJJJK
""")
    if step == 2:
        draw(frame, 12, 21, """
.KbbbbK
KbbbbK
KbbKK
KbbK
KGGgK
KwwwK
.KKK
""")
    elif step == 6:
        draw(frame, 14, 23, """
KbbbbK
KbbbbK
.KbbK
.KbbK
.KbbK
.KbbK
KGGgK
KwwwK
.KKK
""")
    else:
        x, y = [(13, 22), (12, 22), (0, 0), (14, 22), (12, 22), (12, 21)][step]
        draw(frame, x, y, """
.KbbbbK
KbbbhK
.KbbK
..KbbK
..KbbK
.KGGgK
.KwwwK
..KKK
""")
    return frame


def bike(pose=pose):
    frames = []
    for head in (UP, DOWN):
        for i in range(4):
            frame = pose(head, nod=i % 2, rows=6, arms=(6, 20))
            draw(frame, 8, 24, """
.KbbbbHHHbbbbK
..KbbKgpggbbK
..KbbKKpKKbbK
...KKKKpKKKK
......KpK
......KbK
......KKK
""")
            for x, dy in [(10, i), (17, (i + 2) % 4)]:
                draw(frame, x, 24 + [1, 2, 1, 0][dy], "KbbK\nKggK\nKwwK\n.KK")
            if head == DOWN:
                draw(frame, 7, 18, """
...tt.......tt
..Ktj.......jtK
.KGjj.......jjGK
KjtjK.......KjtjK
KanbKpppppppKbnaK
KbbKwwwpwpwwwKbbK
.KKKKKKgpGKKKKKK
""")
            else:
                draw(frame, 7, 18, """
...tt.......tt
..Ktj.......jtK
.KGjj.......jjGK
KjtjK.......KjtjK
KbbK.GGbbbGG.KbbK
.KKK.bGGbGGb.KKK
....KbbGGGbbK
....KHbbgbbHK
""")
            frames.append(frame)
    side = [bike_side(i, pose) for i in range(7)]
    frames.extend(side[:4] + [mirror_side(f, head_shift=(-2, 0), satchel=False)
                               for f in side[:4]])
    frames.extend(side[4:6] + [mirror_side(side[4], satchel=False),
                                mirror_side(side[5], head_shift=(0, -1), satchel=False)])
    for f in [0, 4]:
        frame = frames[f].copy()
        draw(frame, 8, 25, "KbbK\nKbbK\nKbbK\nKbbK\nKGGK\nKwwK\n.KK")
        frames.append(frame)
    return frames + [side[6], mirror_side(side[6], satchel=False)]


def underground():
    """Reorder the walk cycle for the Underground entrance and exit cells."""
    width, _, pixels, colors = boy.sheet()
    # The cell bank mirrors the left-facing poses for right-facing movement.
    order = (4, 0, 8, 1, 3, 5, 7, 9, 11)
    size = width * width
    # The hole shares this palette and references only transparency and black.
    # Trade the outline and strap slots to keep its black at index 13.
    colors = colors.copy()
    outline = boy.INDEX['K']
    colors[outline], colors[13] = colors[13], (0, 0, 0)
    remap = {outline: 13, 13: outline}
    frames = [remap.get(c, c) for i in order for c in pixels[i * size:(i + 1) * size]]
    return width, width * len(order), frames, colors


def sheets(draw_pose=pose):
    for action, frames in [
        ('bike', bike(draw_pose)), ('contest', contest()), ('fishing', fishing(draw_pose)),
        ('holding_pokeball', raised_item(True, draw_pose)), ('pokecenter_heal', heal(draw_pose)),
        ('poketch', poketch(draw_pose)), ('save', save(draw_pose)), ('sprayduck', spray(draw_pose)),
        ('surf', surf(draw_pose)), ('vs_seeker', raised_item(False, draw_pose))
    ]:
        yield action, (32, 32 * len(frames), [c for frame in frames for c in frame], boy.PALETTE)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    outputs = {boy.OUTPUT.with_name(f'player_m_{action}.png'): sheet for action, sheet in sheets()}
    outputs[boy.ROOT / 'res/graphics/underground_map_transition/lucas.png'] = underground()
    for path, sheet in outputs.items():
        if args.check:
            if read_indexed_png(path) != sheet:
                raise SystemExit(f'{path} differs from the action art')
        else:
            write_indexed_png(path, *sheet)
