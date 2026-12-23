#!/usr/bin/env python3
"""Refresh the Spear Pillar trainer models from a built field_sprites.narc.

Pass the path to res/graphics/field_sprites/field_sprites.narc in a build
directory or data/mmodel/mmodel.narc in a package. Rebuild after refreshing.
"""
import argparse
import struct
from pathlib import Path

import boy
from coronet_lava import narc
from lake_verity import nsbtx

ARCHIVE = boy.ROOT / 'res/prebuilt/arc/demo_tengan_gra.narc'
ORDER = boy.ROOT / 'res/graphics/field_sprites/field_sprites.order'


def texture_offset(data, magic):
    if data[:4] != magic:
        raise ValueError(f'Expected {magic!r}')
    count = struct.unpack_from('<H', data, 14)[0]
    offset = struct.unpack_from(f'<{count}I', data, 16)[-1]
    if data[offset:offset+4] != b'TEX0' or offset + struct.unpack_from('<I', data, offset + 4)[0] != len(data):
        raise ValueError('Expected a final TEX0 block')
    return offset


def replace_textures(model, field):
    # Reuse the full dictionary. Running frames 1 and 3 no longer always
    # share pixels, so overwriting the old texels in place loses poses.
    head = bytearray(model[:texture_offset(model, b'BMD0')])
    tex = field[texture_offset(field, b'BTX0'):]
    before, after = nsbtx.parse(model), nsbtx.parse(field)
    for key in ('textures', 'palettes'):
        if [x['name'] for x in before[key]] != [x['name'] for x in after[key]]:
            raise ValueError(f'Changed {key} would break the cutscene animation')
    struct.pack_into('<I', head, 8, len(head) + len(tex))
    return head + tex


def build(field_archive):
    order = ORDER.read_text().splitlines()
    field = narc.read_files(field_archive)[2]
    header, names, members = narc.read_files(ARCHIVE)
    # See dialga_palkia_arrival.c and giratina_intervention.c. The
    # corresponding pattern animations in members 62 and 64 stay intact.
    for member, gender in ((61, 'm'), (63, 'f')):
        texture = field[order.index(f'player_{gender}.nsbtx')]
        members[member] = replace_textures(members[member], texture)
    return narc.build(header, names, members)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('field_archive', type=Path)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    data = build(args.field_archive)
    if args.check:
        if ARCHIVE.read_bytes() != data:
            raise SystemExit('Spear Pillar trainers differ from the field sprites')
    else:
        ARCHIVE.write_bytes(data)
