#!/usr/bin/env python3
"""Check a staged game data directory against the player sheets and sequence keys."""
import argparse
import json
import struct
from pathlib import Path

import boy
import boy_actions
import girl
import hm_cut_in
import spear_pillar
from coronet_lava import narc
from lake_verity import nsbtx

FIELD = boy.OUTPUT.parents[1]
SEQUENCES = {
    '': 'walk_and_run',
    '_bike': 'bike',
    '_fishing': 'fishing',
    '_surf': 'surf',
    '_contest': 'contest',
    '_poketch': 'poketch',
    '_pokecenter_heal': 'heal_pokecenter',
    '_save': 'save',
    '_sprayduck': 'spray_duck',
    '_vs_seeker': 'vs_seeker',
    '_holding_pokeball': 'holding_poke_ball',
}


def check_sheet(name, data, sequence, keys):
    width, height, pixels, colors = boy.read_indexed_png(boy.OUTPUT.parent / f'{name}.png')
    count = keys['sheet_frames']
    sheet = nsbtx.parse(data)
    textures = sheet['textures']
    palette = [sum((v >> 3) << (5 * i) for i, v in enumerate(rgb)) for rgb in colors]
    if (width, height, len(textures)) != (32, 32 * count, count) or sheet['palettes'][0]['colors'] != palette:
        raise ValueError(f'{name}: frame count, dimensions or palette mismatch')

    # Texture names sort lexically (.10 precedes .2). Follow the compiled
    # key indices just as the game does, including repeated source frames.
    n = struct.unpack_from('<I', sequence)[0]
    if n != len(keys['keys']):
        raise ValueError(f'{name}: sequence length mismatch')
    for i, key in enumerate(keys['keys']):
        start = struct.unpack_from('<H', sequence, 4 + 2 * i)[0]
        texture = textures[sequence[4 + 2 * n + i]]
        frame = key['frame']
        offset = (frame - 1) * 1024
        actual = [v for b in texture['data'] for v in (b & 15, b >> 4)]
        if (start != key['start'] or texture['fmt'] != 3 or not texture['c0']
                or actual != pixels[offset:offset + 1024] or not any(actual)):
            raise ValueError(f'{name}: unexpected texture or timing at key {i}, frame {frame}')
    return n


def check_underground(package):
    members = narc.read_files(package / 'data/ugeffect_obj_graphic.narc')[2]
    for index, sheet in ((0, boy_actions.underground), (2, girl.underground)):
        _, _, pixels, colors = sheet()
        frames = [pixels[i:i+1024] for i in range(0, len(pixels), 1024)]
        tiles = hm_cut_in.pack_tiles(frames)
        # Both sources are stored as 4bpp in the archive, even the 8-bit PNG.
        palette = [sum((v >> 3) << (5 * i) for i, v in enumerate(rgb)) for rgb in colors[:16]]
        if members[index][48:] != tiles or members[index + 1][40:72] != struct.pack('<16H', *palette):
            raise ValueError(f'Underground trainer at index {index} differs from the field sprite')
    print('Underground transition OK')


def check(package):
    field = package / 'data/mmodel/mmodel.narc'
    members = narc.read_files(field)[2]
    order = spear_pillar.ORDER.read_text().splitlines()
    total = 0
    for suffix, sequence in SEQUENCES.items():
        keys = json.loads((FIELD / 'frame_sequences' / f'{sequence}.json').read_text())
        for gender in 'mf':
            name = f'player_{gender}{suffix}'
            total += check_sheet(name, members[order.index(name + '.nsbtx')],
                                 members[order.index(sequence + '.bin')], keys)
    print(f'{len(SEQUENCES) * 2} field sheets, {total} animation keys OK')
    check_underground(package)
    for archive, expected in [('data/field_cutin.narc', hm_cut_in.build()),
                              ('arc/demo_tengan_gra.narc', spear_pillar.build(field))]:
        if (package / archive).read_bytes() != expected:
            raise ValueError(f'{archive}: stale cutscene archive')
        print(f'{archive} OK')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path)
    check(parser.parse_args().package)
