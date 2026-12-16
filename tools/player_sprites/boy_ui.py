#!/usr/bin/env python3
"""Pack the boy's field and battle art into the UI archives' source layouts.

Run with /usr/bin/python3 on macOS (Pillow). The Continue screen uses the
existing tools/giratina_title/make_main_menu.py generator separately.
"""
import struct
import sys
from pathlib import Path

from PIL import Image

import boy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
from battle_stage.nitro import lz77_decompress
from coronet_lava import narc
from scripts.compress_land_data import lz10_compress

GRAPHICS = ROOT / 'res/graphics'


def gts(sheet):
    path = ROOT / 'res/prebuilt/graphic/worldtrade.narc'
    header, names, members = narc.read_files(path)
    tiles = bytearray(lz77_decompress(members[32]))
    if tiles[:4] != b'RGCN' or len(tiles) != 48 + 25 * 512 or members[8][:4] != b'RLCN':
        raise ValueError('Unexpected GTS avatar layout')
    # Nine 32x32 poses. The GTS flips the left-facing poses in hardware.
    offset = 48
    for frame in (0, 8, 4, 1, 3, 5, 7, 9, 11):
        for y in range(frame * 32, frame * 32 + 32, 8):
            for x in range(0, 32, 8):
                pixels = list(sheet.crop((x, y, x + 8, y + 8)).getdata())
                for lo, hi in zip(pixels[::2], pixels[1::2]):
                    tiles[offset] = lo | hi << 4
                    offset += 1
    members[32] = lz10_compress(bytes(tiles))
    rgb = sheet.getpalette()
    colors = [sum((rgb[i + c] >> 3) << (5 * c) for c in range(3)) for i in range(0, 48, 3)]
    members[8] = members[8][:40] + struct.pack('<16H', *colors) + members[8][72:]
    path.write_bytes(narc.build(header, names, members))


def palette_bank(path, bank, source):
    lines = path.read_bytes().splitlines(keepends=True)
    colors = source.getpalette()
    for i in range(1, 16):
        rgb = colors[i * 3:i * 3 + 3]
        lines[3 + bank * 16 + i] = ('%d %d %d\r\n' % tuple(rgb)).encode()
    path.write_bytes(b''.join(lines))


def name_entry(sheet, start_tile, palette, poses, x_offset=0):
    """Three 32px field poses, tiled in the naming screen's existing OAM order."""
    path = GRAPHICS / 'naming_screen/naming_screen_sprites.png'
    icons = Image.open(path)
    pos = start_tile * 8
    for frame in poses:
        for y in range(frame * 32, frame * 32 + 32, 8):
            for x in range(-x_offset, 32 - x_offset, 8):
                icons.paste(sheet.crop((x, y, x + 8, y + 8)), (0, pos))
                pos += 8
    icons.save(path, bits=4)
    palette_bank(path.with_suffix('.pal'), palette, sheet)


def trainer_card(front):
    folder = GRAPHICS / 'trainer_case'
    path = folder / 'player_tiles.png'
    tiles = Image.open(path)
    screen = folder / 'lucas.NSCR'
    # The female tile numbers must stay fixed. Reuse every other slot,
    # including the male-only ones in the interleaved original sheet.
    reserved = set(struct.unpack_from('<1024H', (folder / 'dawn.NSCR').read_bytes(), 36))
    available = iter(sorted(set(range(tiles.width * tiles.height // 64)) - reserved))
    for index in set(range(tiles.width * tiles.height // 64)) - reserved:
        x, y = index % 32 * 8, index // 32 * 8
        tiles.paste(0, (x, y, x + 8, y + 8))

    portrait = Image.new('P', (256, 256))
    portrait.paste(front.point([0] + [64 + i for i in range(1, 16)] + [0] * 240),
                   (203 - front.width // 2, 121 - front.height))
    entries = [0] * 1024
    for n in range(1024):
        x, y = n % 32 * 8, n // 32 * 8
        tile = portrait.crop((x, y, x + 8, y + 8))
        if tile.getbbox():
            index = next(available)
            entries[n] = index
            tiles.paste(tile, (index % 32 * 8, index // 32 * 8))
    pal = tiles.getpalette()
    pal[65 * 3:80 * 3] = front.getpalette()[3:48]
    tiles.putpalette(pal)
    tiles.save(path)
    screen.write_bytes(screen.read_bytes()[:36] + struct.pack('<1024H', *entries))
    palette_bank(folder / 'trainer_card_normal.pal', 4, front)


def dex(front, field):
    folder = GRAPHICS / 'pokedex'
    path = folder / 'size_check_icons.png'
    tiles = Image.open(path)
    # Weight check cell 3, 32x32, VRAM offset 15 * 128 bytes.
    tiles.paste(field, (0, 120))
    palette_bank(folder / 'size_check_icons.pal', 3, field)
    # Height check cell 5. Preserve the original 66px height and baseline.
    silhouette = Image.new('P', (64, 96))
    shape = front.resize((round(front.width * 66 / front.height), 66), Image.NEAREST)
    silhouette.paste(shape.point([0] + [12] * 255), (32 - shape.width // 2, 13))
    # The 64x32 lower OAM comes before the 64x64 upper OAM in VRAM.
    offset = 23 * 8
    for y in [*range(64, 96, 8), *range(0, 64, 8)]:
        for x in (0, 32):
            tiles.paste(silhouette.crop((x, y, x + 32, y + 8)), (0, offset))
            offset += 8
    tiles.save(path)


def map_head(field, front):
    # The last row of the head overlaps the jacket on the assembled field sheet.
    pixels = [0] * (boy.TILE ** 2)
    boy.draw(pixels, 0, 0, front)
    head = Image.new('P', (boy.TILE, boy.TILE))
    head.putpalette(field.getpalette())
    head.putdata(pixels)
    return head.crop(head.getbbox()).resize((16, 15), Image.NEAREST)


def town_map(field):
    folder = GRAPHICS / 'town_map'
    path = folder / 'player_icons.png'
    # nitrogfx stores grayscale pixels inverted. Keep the cell separator
    # and the female icon in their original positions.
    original = Image.open(path)
    icons = original.copy() if original.mode == 'P' else original.point([15 - v // 17 for v in range(256)], 'P')
    icons.putpalette(field.getpalette()[:48])
    head = map_head(field, boy.FRONT)
    icons.paste(0, (0, 0, 16, 16))
    icons.paste(head, (0, 0))
    icons.save(path, bits=4)
    palette_bank(folder / 'player_male.pal', 0, field)


if __name__ == '__main__':
    battle = Image.open(ROOT / 'res/trainers/classes/player_male/front.png')
    battle = battle.crop(battle.getbbox())
    player = Image.open(GRAPHICS / 'field_sprites/player/player_m.png')
    gts(player)
    name_entry(player, 606, 4, (7, 4, 5), x_offset=1)
    player = player.crop((0, 128, 32, 160))
    trainer_card(battle)
    dex(battle, player)
    town_map(player)
