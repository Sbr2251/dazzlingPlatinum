#!/usr/bin/env python3
"""Generates include/battle/healthbox_gen5_art.h: compact Black 2 / White 2 style
pixel-art battle healthboxes mapped onto Platinum's 128x64 (two 64x64 OAM) tile layout.

The upper Name / Level area is 100% transparent (palette index 0) so the white shadowed
name and gold Lv. float directly over the 3D battle scene, while the dark diamond-textured
charcoal HP/EXP bar below is drawn with GX_OAM_MODE_XLU (semi-transparent) so any tall
sprite passing behind the bar remains visible through it.
"""
import os
import struct
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT_H = os.path.join(ROOT, "include/battle/healthbox_gen5_art.h")

# 16-color Gen 5 healthbox palette, compatible with healthbox_parts.4bpp.h indices:
#   0: transparent
#   1: metallic silver highlight bevel
#   2: dark diamond pixel / subtle dark shadow
#   3: HP/EXP bar dark recessed frame (replaces Platinum's brown)
#   4: light silver inner bevel / bar highlight
#   5: crisp black outline & text drop-shadow
#   6: green HP fill (high)
#   7: dark yellow/orange HP fill & Lv. shadow
#   8: bright gold/yellow HP fill & Black 2 Lv. icon
#   9: dark red HP fill
#  10: bright red HP fill & female icon
#  11: dark blue EXP fill & male icon
#  12: bright cyan EXP fill
#  13: magenta/purple status icon accent
#  14: pure white text & HP badge
#  15: Black 2 dark charcoal bar body (replaces Platinum's olive)
GEN5_PALETTE = [
    (0, 0, 0),        # 0  transparent
    (198, 206, 214),  # 1  metallic silver bevel
    (30, 34, 40),     # 2  dark diamond dither / deep charcoal
    (22, 26, 30),     # 3  recessed bar border
    (112, 120, 128),  # 4  mid-silver accent / bevel
    (10, 12, 16),     # 5  crisp black outline & text shadow
    (32, 214, 96),    # 6  vibrant Gen 5 green HP
    (196, 124, 0),    # 7  amber shadow / yellow HP dark
    (248, 198, 24),   # 8  Gen 5 gold Lv. / yellow HP bright
    (184, 38, 32),    # 9  red HP dark
    (248, 72, 64),    # 10 red HP bright / female
    (32, 118, 214),   # 11 blue EXP dark / male
    (64, 186, 248),   # 12 bright cyan EXP fill
    (224, 72, 208),   # 13 status magenta
    (255, 255, 255),  # 14 pure white
    (48, 54, 62),     # 15 dark charcoal diamond body
]


def rgb_to_bgr555(r, g, b):
    return ((r >> 3) & 31) | (((g >> 3) & 31) << 5) | (((b >> 3) & 31) << 10)


def draw_hp_label(grid, x0, y0):
    """Crisp Black 2 style italic white 'HP' badge (13x7) with 1px black outline."""
    # 'H' (5x5) + 'P' (5x5) slightly italicized like BW2 0x1b3
    glyph = [
        "..XX..XX..XXXX.",
        "..XX..XX..XX.XX",
        ".XXXXXXX.XXXX..",
        ".XX..XX..XX....",
        "XX..XX..XX.....",
    ]
    # Black outline pass
    for r, row in enumerate(glyph):
        for c, ch in enumerate(row):
            if ch == "X":
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        px, py = x0 + c + dx, y0 + r + dy
                        if 0 <= px < 128 and 0 <= py < 64:
                            grid[py][px] = 5
    # Pure white fill pass
    for r, row in enumerate(glyph):
        for c, ch in enumerate(row):
            if ch == "X":
                px, py = x0 + c, y0 + r
                if 0 <= px < 128 and 0 <= py < 64:
                    grid[py][px] = 14


def draw_exp_label(grid, x0, y0):
    """Compact crisp Black 2 cyan 'EXP' micro-label (11x5) with black outline; fits cleanly left of x=24."""
    glyph = [
        "XXX.X.X.XXX",
        "X...X.X.X.X",
        "XX...X..XXX",
        "X...X.X.X..",
        "XXX.X.X.X..",
    ]
    for r, row in enumerate(glyph):
        for c, ch in enumerate(row):
            if ch == "X":
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        px, py = x0 + c + dx, y0 + r + dy
                        if 0 <= px < 128 and 0 <= py < 64:
                            grid[py][px] = 5
    for r, row in enumerate(glyph):
        for c, ch in enumerate(row):
            if ch == "X":
                px, py = x0 + c, y0 + r
                if 0 <= px < 128 and 0 <= py < 64:
                    grid[py][px] = 12


def draw_slash(grid, x0, y0):
    """Crisp white '/' separator for curHP / maxHP inside player_singles bar."""
    pts = [(5, 1), (4, 2), (4, 3), (3, 4), (3, 5), (2, 6)]
    for dx, dy in pts:
        for oy in (0, 1):
            for ox in (0, 1):
                grid[y0 + dy + oy][x0 + dx + ox] = 5
    for dx, dy in pts:
        grid[y0 + dy][x0 + dx] = 14


def draw_bw2_pill(grid, x0, x1, y0, y1, chamfer_l=3, chamfer_r=3):
    """Draw Black 2's angled dark diamond-textured pill bar from [x0..x1] x [y0..y1]."""
    h = y1 - y0
    mid = y0 + h // 2
    for y in range(y0, y1 + 1):
        # Angled chamfer at top & bottom corners like BW2 0x1b3 / 0x1b6
        d_top = y - y0
        d_bot = y1 - y
        inset_l = max(0, chamfer_l - min(d_top, d_bot))
        inset_r = max(0, chamfer_r - min(d_top, d_bot))
        lx = x0 + inset_l
        rx = x1 - inset_r
        for x in range(lx, rx + 1):
            if y == y0 or y == y1 or x == lx or x == rx:
                grid[y][x] = 5  # crisp black outer border
            elif y == y0 + 1 and lx + 1 <= x <= rx - 1:
                grid[y][x] = 4  # subtle metallic top highlight bevel
            elif y == y1 - 1 and lx + 1 <= x <= rx - 1:
                grid[y][x] = 3  # subtle bottom inner shadow
            else:
                # BW2 diagonal diamond charcoal texture (indices 2 & 15)
                grid[y][x] = 15 if ((x + y) & 1) == 0 else 2


def draw_hp_track(grid, gx0, gy0, gw=48):
    """Draw the recessed 48px HP bar track (y = gy0..gy0+5) matching healthbox_parts tiles."""
    # healthbox_parts HP gauge tiles write rows 2..5 (6 rows within tile y=32..39: y=33..38)
    for x in range(gx0 - 1, gx0 + gw + 1):
        grid[gy0][x] = 5
        grid[gy0 + 5][x] = 5
    for y in range(gy0 + 1, gy0 + 5):
        grid[y][gx0 - 1] = 5
        grid[y][gx0 + gw] = 5
        for x in range(gx0, gx0 + gw):
            grid[y][x] = 3


def make_enemy():
    """Enemy Singles / Doubles: transparent name row (y=16..31) + 11px sleek Gen 5 dark pill (y=32..42).
    Starting at y=32 (tile row 4) guarantees name/level windows (y=16..31) never erase the top border.
    HP gauge tiles sit at x=56..103, y=32..39; caught icon at x=8..15; status at x=16..39.
    """
    grid = [[0] * 128 for _ in range(64)]
    draw_bw2_pill(grid, x0=2, x1=114, y0=32, y1=42, chamfer_l=3, chamfer_r=3)
    draw_hp_track(grid, gx0=56, gy0=33, gw=48)
    draw_hp_label(grid, x0=39, y0=34)
    return grid


def make_player_doubles():
    """Player Doubles: transparent name row (y=16..31) + 11px sleek Gen 5 dark pill (y=32..42).
    HP gauge tiles sit at x=64..111, y=32..39; status at x=24..47.
    """
    grid = [[0] * 128 for _ in range(64)]
    draw_bw2_pill(grid, x0=10, x1=122, y0=32, y1=42, chamfer_l=3, chamfer_r=3)
    draw_hp_track(grid, gx0=64, gy0=33, gw=48)
    draw_hp_label(grid, x0=47, y0=34)
    return grid


def make_player_singles():
    """Player Singles: transparent name row (y=16..31) + 22px sleek Gen 5 dark pill (y=32..53).
    HP gauge: x=72..119, y=32..39; curHP: x=64..87, y=40..47; '/': x=88..95;
    maxHP: x=96..119, y=40..47; EXP bar: x=24..119, y=48..55 (recessed track at y=49..51).
    """
    grid = [[0] * 128 for _ in range(64)]
    draw_bw2_pill(grid, x0=8, x1=126, y0=32, y1=53, chamfer_l=3, chamfer_r=3)
    draw_hp_track(grid, gx0=72, gy0=33, gw=48)
    draw_hp_label(grid, x0=55, y0=34)
    # Clean solid dark charcoal strip behind cur/max HP numbers (x=62..120, y=40..47)
    for y in range(40, 48):
        for x in range(62, 121):
            grid[y][x] = 15
    draw_slash(grid, x0=88, y0=40)
    # Compact EXP label cleanly left of the 12-tile EXP bar (x=11..21 vs bar x=24..119)
    draw_exp_label(grid, x0=11, y0=47)
    # EXP bar track caps & default empty channel (y=49..51, bottom border at y=53)
    for x in range(24, 120):
        grid[48][x] = 15
        grid[49][x] = 5
        grid[50][x] = 3
        grid[51][x] = 5
        grid[52][x] = 3
        grid[53][x] = 5
    grid[49][23] = 5
    grid[50][23] = 5
    grid[51][23] = 5
    grid[49][120] = 5
    grid[50][120] = 5
    grid[51][120] = 5
    return grid


def encode_two_64x64_oams(grid):
    """Pack a 128x64 pixel grid into two 64x64 4bpp OBJ character blocks (0x1000 bytes).
    Left 64x64 block (tiles 0..63) -> bytes 0x000..0x7FF.
    Right 64x64 block (tiles 64..127) -> bytes 0x800..0xFFF.
    """
    out = bytearray()
    for half in (0, 64):
        for ty in range(8):
            for tx in range(8):
                for py in range(8):
                    y = ty * 8 + py
                    xbase = half + tx * 8
                    for px in range(0, 8, 2):
                        lo = grid[y][xbase + px] & 0xF
                        hi = grid[y][xbase + px + 1] & 0xF
                        out.append(lo | (hi << 4))
    assert len(out) == 0x1000
    return bytes(out)


def fmt_bytes(name, data):
    lines = [f"static const u8 {name}[{len(data)}] = {{"]
    for i in range(0, len(data), 16):
        chunk = ", ".join(f"0x{b:02X}" for b in data[i:i + 16])
        lines.append(f"    {chunk},")
    lines.append("};")
    return "\n".join(lines)


def main():
    enemy = make_enemy()
    psingle = make_player_singles()
    pdouble = make_player_doubles()

    pal_vals = [rgb_to_bgr555(*c) for c in GEN5_PALETTE]
    pal_str = ", ".join(f"0x{v:04X}" for v in pal_vals)

    hdr = f"""#ifndef POKEPLATINUM_BATTLE_HEALTHBOX_GEN5_ART_H
#define POKEPLATINUM_BATTLE_HEALTHBOX_GEN5_ART_H

// Auto-generated by tools/gen5_sprites/gen5_healthbox.py
// Compact Black 2 / White 2 style translucent battle healthbox graphics (two 64x64 4bpp OAMs).

#include <nitro/types.h>

static const u16 sGen5HealthboxPalette[16] = {{
    {pal_str},
}};

{fmt_bytes("sGen5HealthboxEnemyTiles", encode_two_64x64_oams(enemy))}

{fmt_bytes("sGen5HealthboxPlayerSinglesTiles", encode_two_64x64_oams(psingle))}

{fmt_bytes("sGen5HealthboxPlayerDoublesTiles", encode_two_64x64_oams(pdouble))}

#endif // POKEPLATINUM_BATTLE_HEALTHBOX_GEN5_ART_H
"""
    with open(OUT_H, "w") as f:
        f.write(hdr)
    print(f"Wrote {OUT_H}")

    # Render preview PNG over grass green to verify look
    sheet = Image.new("RGBA", (320, 260), (48, 136, 68, 255))
    draw = ImageDraw.Draw(sheet)
    for idx, (label, g) in enumerate([("Enemy", enemy), ("Player Singles", psingle), ("Player Doubles", pdouble)]):
        im = Image.new("RGBA", (128, 64), (0, 0, 0, 0))
        for y in range(64):
            for x in range(128):
                ci = g[y][x]
                if ci != 0:
                    r, gr, b = GEN5_PALETTE[ci]
                    im.putpixel((x, y), (r, gr, b, 192))
        crop = im.crop((0, 26, 128, 56)).resize((256, 60), Image.Resampling.NEAREST)
        sheet.alpha_composite(crop, (10, 12 + idx * 80))
        draw.text((272, 24 + idx * 80), label, fill=(255, 240, 100, 255))
    sheet.save("/tmp/gen5_healthbox_skin_preview.png")
    print("Saved /tmp/gen5_healthbox_skin_preview.png")


if __name__ == "__main__":
    main()
