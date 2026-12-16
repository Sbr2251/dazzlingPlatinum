#!/usr/bin/env python3
"""Pack Design B into shared UI sheets. Run after the field and battle generators
(and after make_main_menu.py if rebuilding the menu). Requires Pillow.
"""
import struct

from PIL import Image

from boy_ui import GRAPHICS, ROOT, lz10_compress, lz77_decompress, narc, palette_bank


def tiles(image):
    for y in range(0, image.height, 8):
        for x in range(0, image.width, 8):
            yield image.crop((x, y, x + 8, y + 8))


def pose(sheet, n):
    return sheet.crop((0, 32 * n, 32, 32 * (n + 1)))


def avatars(sheet):
    # GTS character bank 1 starts after the boy's nine 32x32 poses.
    path = ROOT / 'res/prebuilt/graphic/worldtrade.narc'
    header, names, members = narc.read_files(path)
    data = bytearray(lz77_decompress(members[32]))
    if len(data) != 48 + 25 * 512 or data[:4] != b'RGCN' or members[8][:4] != b'RLCN':
        raise ValueError('Unexpected GTS graphics layout')
    pos = 48 + 9 * 512
    for n in (0, 8, 4, 1, 3, 5, 7, 9, 11):
        for tile in tiles(pose(sheet, n)):
            px = list(tile.getdata())
            data[pos:pos + 32] = bytes(a | b << 4 for a, b in zip(px[::2], px[1::2]))
            pos += 32
    members[32] = lz10_compress(bytes(data))
    rgb = sheet.getpalette()
    colors = [sum((rgb[i + c] >> 3) << (5 * c) for c in range(3)) for i in range(0, 48, 3)]
    members[8] = members[8][:72] + struct.pack('<16H', *colors) + members[8][104:]
    path.write_bytes(narc.build(header, names, members))

    # Name entry sequence 49 cycles cells 48, 49, 50, 49.
    path = GRAPHICS / 'naming_screen/naming_screen_sprites.png'
    icons = Image.open(path)
    pos = 654 * 8
    for n in (5, 4, 7):
        for tile in tiles(pose(sheet, n)):
            icons.paste(tile, (0, pos))
            pos += 8
    icons.save(path, bits=4)
    palette_bank(path.with_suffix('.pal'), 5, sheet)


def map_icon(field):
    folder = GRAPHICS / 'town_map'
    path = folder / 'player_icons.png'
    icons = Image.open(path)
    # The cursor shares entry 6 (white). Trade the girl's cream highlight
    # for pure white here, moving skin shadow from 6 to 8.
    head = field.crop((5, 1, 26, 18)).resize((16, 15), Image.NEAREST)
    indices = list(range(256))
    indices[6], indices[8] = 8, 6
    icons.paste(0, (0, 17, 16, 33))
    icons.paste(head.point(indices), (0, 17))
    icons.save(path, bits=4)
    rgb = head.getpalette()
    rgb[24:27], rgb[18:21] = rgb[18:21], [255] * 3
    head.putpalette(rgb)
    palette_bank(folder / 'cursor_player_female.pal', 0, head)


def pokedex(front, field):
    path = GRAPHICS / 'pokedex/size_check_icons.png'
    graphics = Image.open(path)
    graphics.paste(field, (0, 19 * 8))
    palette_bank(path.with_suffix('.pal'), 4, field)
    # Cell 6 is two stacked OAMs. Its bottom 32 rows are stored first.
    shape = front.resize((round(front.width * 66 / front.height), 66), Image.NEAREST)
    shadow = Image.new('P', (64, 96))
    shadow.paste(shape.point([0] + [12] * 255), (32 - shape.width // 2, 13))
    pos = 47 * 8
    for y in [*range(64, 96, 8), *range(0, 64, 8)]:
        for x in (0, 32):
            graphics.paste(shadow.crop((x, y, x + 32, y + 8)), (0, pos))
            pos += 8
    graphics.save(path)


def trainer_card(front):
    folder = GRAPHICS / 'trainer_case'
    path = folder / 'player_tiles.png'
    graphics = Image.open(path)
    reserved = set(struct.unpack_from('<1024H', (folder / 'lucas.NSCR').read_bytes(), 36))
    free = sorted(set(range(graphics.width * graphics.height // 64)) - reserved)
    positions = [(i % 32 * 8, i // 32 * 8) for i in free]
    for x, y in positions:
        graphics.paste(0, (x, y, x + 8, y + 8))
    canvas = Image.new('P', (256, 256))
    canvas.paste(front.point([0] + list(range(81, 96)) + [0] * 240),
                 (200 - front.width // 2, 121 - front.height))
    occupied = [(i, t) for i, t in enumerate(tiles(canvas)) if t.getbbox()]
    if len(occupied) > len(free):
        raise ValueError('Girl exceeds trainer card tile budget')
    entries = [0] * 1024
    for (i, tile), idx, xy in zip(occupied, free, positions):
        graphics.paste(tile, xy)
        entries[i] = idx
    rgb = graphics.getpalette()
    rgb[81 * 3:96 * 3] = front.getpalette()[3:48]
    graphics.putpalette(rgb)
    graphics.save(path)
    screen = folder / 'dawn.NSCR'
    screen.write_bytes(screen.read_bytes()[:36] + struct.pack('<1024H', *entries))
    palette_bank(folder / 'trainer_card_normal.pal', 5, front)


def continue_card(front):
    folder = GRAPHICS / 'main_menu'
    path = folder / 'menu_top_continue.png'
    new_path = folder / 'menu_top_new_game.png'
    base = Image.open(path).crop((0, 0, 256, 192))
    new = Image.open(new_path)
    # Keep both existing screens pixel-identical. Only unused entries in
    # the shared palette may be allocated to the girl's new colors.
    rgb = base.getpalette()
    used = (set(base.getdata()) | set(new.getdata())) & set(range(48, 256))
    target = [front.getpalette()[i:i + 3] for i in range(3, 48, 3)]

    def nearest(color):
        return min((sum((a - b) ** 2 for a, b in zip(color, rgb[3*i:3*i+3])), i)
                   for i in used)

    for slot in sorted(set(range(48, 256)) - used):
        rgb[slot*3:slot*3+3] = max(target, key=lambda c: nearest(c)[0])
        used.add(slot)
    lookup = [0] + [nearest(c)[1] for c in target] + [0] * 240

    # Restore the slot's repeating 4x4 dither behind the new silhouette.
    female = base.copy()
    for y in range(69, 140):
        for x in range(50, 95):
            female.putpixel((x, y), base.getpixel((48 + x % 4, y)))
    female.paste(front.point(lookup), (72 - front.width // 2, 140 - front.height),
                 front.point([0] + [255] * 255, 'L'))
    screen = folder / 'menu_top_continue_female.NSCR'
    data = (folder / 'menu_top_continue.NSCR').read_bytes()
    entries = list(struct.unpack_from('<1024H', data, 36))
    extra = []
    for i, (a, b) in enumerate(zip(tiles(base), tiles(female))):
        if a.tobytes() != b.tobytes():
            entries[i] = 768 + len(extra)
            extra.append(b)
    if len(extra) > 160:
        raise ValueError('Continue tiles overflow the BG2 character block')
    out = Image.new('P', (256, 192 + 8 * ((len(extra) + 31) // 32)))
    out.paste(base, (0, 0))
    for i, tile in enumerate(extra):
        out.paste(tile, (8 * (i % 32), 192 + 8 * (i // 32)))
    out.putpalette(rgb)
    new.putpalette(rgb)
    out.save(path, transparency=0)
    new.save(new_path, transparency=0)
    screen.write_bytes(data[:36] + struct.pack('<1024H', *entries))


if __name__ == '__main__':
    battle = Image.open(ROOT / 'res/trainers/classes/player_female/front.png')
    battle = battle.crop(battle.getbbox())
    sheet = Image.open(GRAPHICS / 'field_sprites/player/player_f.png')
    trainer_card(battle)
    continue_card(battle)
    avatars(sheet)
    map_icon(pose(sheet, 4))
    pokedex(battle, pose(sheet, 4))
