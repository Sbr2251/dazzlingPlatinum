#!/usr/bin/env python3
"""Pack the generated field and Poké Ball poses into the shared HM cut-in.

Run after boy_actions.py and girl.py. Use --check to verify the game archive.
The original bird and clouds still use member 3, so the male player gets a
dedicated palette at the end of the archive (see CutIn_PlayerPaletteMember).
"""
import argparse
import struct

import boy
from coronet_lava import narc

ARCHIVE = boy.ROOT / 'res/prebuilt/data/field_cutin.narc'
PLAYERS = boy.OUTPUT.parent


def player_frames(gender):
    width, height, walk, colors = boy.read_indexed_png(PLAYERS / f'player_{gender}.png')
    ball_w, ball_h, ball, ball_colors = boy.read_indexed_png(PLAYERS / f'player_{gender}_holding_pokeball.png')
    if (width, height, ball_w, ball_h) != (32, 1024, 32, 128) or colors != ball_colors:
        raise ValueError('Unexpected field or Poké Ball sheet')

    back = walk[:1024]
    front = walk[4 * 1024:5 * 1024]
    raise_ball = [ball[i:i+1024] for i in range(0, len(ball), 1024)]

    # The cut-in sprite is centred one pixel higher than the field actor.
    def grounded(frame):
        return [0] * 32 + frame[:31 * 32]

    # Compress the knees under the coat for touchdown. Keep the head, hands,
    # satchel and boots intact. The front crouch uses the ball wind-up pose.
    land = [0] * 64 + back[:26 * 32] + back[28 * 32:]
    crouch = grounded(raise_ball[0])

    # While being carried, tuck the legs up under the jacket.
    def tucked(frame):
        return frame[:26 * 32] + frame[28 * 32:] + [0] * 64

    # Animation IDs 0-5 have one cell each. ID 6 plays the four ball cells.
    frames = [grounded(back), grounded(front), land, crouch, tucked(back), tucked(front)]
    frames.extend(grounded(frame) for frame in raise_ball)
    return frames, colors


def pack_tiles(frames):
    # Each NCER cell is one 32x32, 4bpp object in 1D tile order.
    data = bytearray()
    for frame in frames:
        for y in range(0, 32, 8):
            for x in range(0, 32, 8):
                for row in range(y, y + 8):
                    start = row * 32 + x
                    for i in range(start, start + 8, 2):
                        data.append(frame[i] | frame[i + 1] << 4)
    return data


def build():
    header, names, members = narc.read_files(ARCHIVE)
    if len(members) == 19:
        members.append(members[3])
    if len(members) != 20:
        raise ValueError('Unexpected field cut-in member count')

    for gender, tiles_id, palette_id in [('m', 13, 19), ('f', 16, 4)]:
        tiles, palette = members[tiles_id], members[palette_id]
        frames, colors = player_frames(gender)
        packed = pack_tiles(frames)
        if tiles[:4] != b'RGCN' or len(tiles) != 48 + len(packed) or palette[:4] != b'RLCN':
            raise ValueError('Unexpected HM sprite data layout')
        bgr555 = [sum((v >> 3) << (5 * i) for i, v in enumerate(rgb)) for rgb in colors]
        members[tiles_id] = tiles[:48] + packed
        members[palette_id] = palette[:40] + struct.pack('<16H', *bgr555) + palette[72:]
    return narc.build(header, names, members)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    data = build()
    if args.check:
        if ARCHIVE.read_bytes() != data:
            raise SystemExit('HM cut-in differs from the field sprites')
    else:
        ARCHIVE.write_bytes(data)
