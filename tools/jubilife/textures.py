#!/usr/bin/env python3
"""Generate crisp Gen 4/5 Metropolitan pixel-art textures for the Jubilife City
Castelia/Nimbasa-inspired overhaul and append them into map_texture_set_006.nsbtx.

Always seeds from `git show main:res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx`
so reruns are 100% idempotent and ZERO stock textures used by Twinleaf/Route 201/
Sandgem/Route 202/Jubilife are modified.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))

import nsbtx  # noqa: E402
import png as lv_png  # noqa: E402

TEX_DIR = Path(__file__).resolve().parent / "textures"
TEXSET_PATH = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx"

# 4x4 Bayer ordered dithering thresholds in [0..15]
BAYER4 = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)


def bgr555_rgb(r: int, g: int, b: int) -> tuple[int, int, int]:
    return (r >> 3 << 3, g >> 3 << 3, b >> 3 << 3)


def make_rgba(w: int, h: int, fill=(0, 0, 0, 255)):
    return [[fill for _ in range(w)] for _ in range(h)]


def bayer_pick(x: int, y: int, t: float, c_lo, c_hi):
    """Pick between c_lo and c_hi using 4x4 Bayer dithering for t in [0, 1]."""
    return c_hi if (t * 16.0) > BAYER4[y & 3][x & 3] else c_lo


def save_tex(
    name: str,
    pixels: list[list[tuple[int, int, int, int]]],
    fmt: str = "pltt16",
    c0: int = 0,
) -> None:
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    snapped = []
    uniq = set()
    for row in pixels:
        srow = []
        for r, g, b, a in row:
            if c0 and a < 128:
                srow.append((0, 0, 0, 0))
            else:
                sr, sg, sb = bgr555_rgb(r, g, b)
                c = (sr, sg, sb, 255)
                srow.append(c)
                uniq.add(c)
        snapped.append(srow)
    assert len(uniq) <= 16, f"{name}: {len(uniq)} colors exceeds 4-bit pltt16 limit (16)"
    lv_png.write_rgba(str(TEX_DIR / f"{name}.png"), len(snapped[0]), len(snapped), snapped)
    (TEX_DIR / f"{name}.json").write_text(json.dumps({"format": fmt, "c0": c0}) + "\n")


def gen_jb_glass() -> None:
    """64x32 sleek Castelia-style curtain-wall skyscraper glass facade with dark steel
    mullions, Bayer-dithered blue-teal sky reflections, and warm lit office windows."""
    W, H = 64, 32
    # 13 BGR555 colors (cleanly under 16)
    outline = (24, 32, 48, 255)
    steel_dk = (40, 56, 80, 255)
    steel_md = (72, 96, 120, 255)
    steel_hi = (112, 136, 160, 255)
    glass_dk = (48, 88, 128, 255)
    glass_md = (72, 128, 168, 255)
    glass_hi = (112, 176, 208, 255)
    glass_gl = (168, 224, 240, 255)
    lit_sh = (184, 136, 64, 255)
    lit_md = (232, 192, 96, 255)
    lit_hi = (248, 232, 160, 255)
    cyan_lit = (128, 216, 232, 255)

    # Deterministic pattern of warm lit office panes: (col 0..7, row 0..3)
    warm_panes = {
        (1, 0), (5, 0), (6, 0),
        (0, 1), (3, 1), (4, 1),
        (2, 2), (6, 2), (7, 2),
        (1, 3), (4, 3),
    }
    cyan_panes = {(2, 0), (7, 1), (5, 3)}

    px = make_rgba(W, H, glass_md)
    for y in range(H):
        row_idx = y // 8
        ly = y % 8
        for x in range(W):
            col_idx = x // 8
            lx = x % 8
            # Crisp dark steel horizontal spandrels & vertical mullions
            if ly == 0:
                px[y][x] = outline
            elif ly == 1:
                px[y][x] = steel_hi if (x & 3) != 0 else steel_md
            elif ly == 7:
                px[y][x] = steel_dk
            elif lx == 0:
                px[y][x] = outline
            elif lx == 7:
                px[y][x] = steel_dk
            elif lx == 1 and ly == 2:
                px[y][x] = steel_md
            else:
                # Inside glass pane (lx in 1..6, ly in 2..6)
                if (col_idx, row_idx) in warm_panes:
                    if ly == 2:
                        px[y][x] = lit_sh
                    elif ly in (3, 4):
                        px[y][x] = lit_hi if (2 <= lx <= 5 and ((x + y) & 1) == 0) else lit_md
                    elif ly == 5:
                        px[y][x] = lit_md if lx != 6 else lit_sh
                    else:
                        px[y][x] = lit_sh
                elif (col_idx, row_idx) in cyan_panes:
                    px[y][x] = glass_gl if ly == 3 else (cyan_lit if ly in (4, 5) else glass_md)
                else:
                    # Diagonal sky-reflection band across the curtain wall (Bayer dithered)
                    diag = ((x + y * 2) % 32) / 31.0
                    if diag < 0.22:
                        px[y][x] = bayer_pick(x, y, diag / 0.22, glass_gl, glass_hi)
                    elif diag < 0.55:
                        px[y][x] = bayer_pick(x, y, (diag - 0.22) / 0.33, glass_hi, glass_md)
                    else:
                        px[y][x] = bayer_pick(x, y, (diag - 0.55) / 0.45, glass_md, glass_dk)
    save_tex("jb_glass", px)


def gen_jb_marble() -> None:
    """32x32 polished pale slate-grey urban plaza stone slabs & dark metropolitan curb trim."""
    W, H = 32, 32
    outline = (40, 48, 64, 255)
    curb_dk = (72, 80, 96, 255)
    curb_md = (104, 112, 128, 255)
    stone_sh = (136, 144, 160, 255)
    stone_md = (176, 184, 192, 255)
    stone_hi = (208, 216, 224, 255)
    stone_gl = (232, 240, 248, 255)
    accent = (128, 160, 184, 255)

    px = make_rgba(W, H, stone_md)
    for y in range(H):
        for x in range(W):
            tx, ty = x % 16, y % 16
            if tx == 0 or ty == 0:
                px[y][x] = outline
            elif tx == 1 or ty == 1:
                px[y][x] = stone_gl if ((x + y) & 3) == 0 else stone_hi
            elif tx == 15 or ty == 15:
                px[y][x] = curb_md
            elif tx == 14 or ty == 14:
                px[y][x] = stone_sh
            elif (tx in (4, 11) and 4 <= ty <= 11) or (ty in (4, 11) and 4 <= tx <= 11):
                # Subtle metropolitan geometric plaza inlay groove
                px[y][x] = accent if ((tx + ty) & 1) == 0 else stone_hi
            elif tx in (2, 13) and ty in (2, 13):
                px[y][x] = curb_dk
            else:
                # Subtle Bayer-dithered stone speckle
                t = ((x * 7 + y * 13) % 16) / 15.0
                if t > 0.72:
                    px[y][x] = bayer_pick(x, y, 0.5, stone_md, stone_hi)
                elif t < 0.22:
                    px[y][x] = bayer_pick(x, y, 0.4, stone_md, stone_sh)
                else:
                    px[y][x] = stone_md
    save_tex("jb_marble", px)


def gen_jb_crosswalk() -> None:
    """32x32 crisp white metropolitan crosswalk zebra stripes on dark urban asphalt."""
    W, H = 32, 32
    asph_dk = (48, 56, 64, 255)
    asph_md = (64, 72, 80, 255)
    asph_hi = (80, 88, 96, 255)
    stripe_out = (96, 104, 112, 255)
    stripe_sh = (168, 176, 184, 255)
    stripe_md = (224, 232, 232, 255)
    stripe_hi = (248, 248, 248, 255)

    px = make_rgba(W, H, asph_md)
    for y in range(H):
        for x in range(W):
            # Two crisp vertical zebra bars per 32px tile (x in 3..12 and 19..28),
            # with clean asphalt margin at top/bottom (y in 0..2 and 29..31).
            in_x = (3 <= x <= 12) or (19 <= x <= 28)
            in_y = 2 <= y <= 29
            if in_x and in_y:
                on_edge_x = x in (3, 12, 19, 28)
                on_edge_y = y in (2, 29)
                if on_edge_x or on_edge_y:
                    px[y][x] = stripe_out if (y == 29 or x in (12, 28)) else stripe_sh
                elif y == 3 or x in (4, 20):
                    px[y][x] = stripe_hi
                elif y == 28 or x in (11, 27):
                    px[y][x] = stripe_sh
                else:
                    # Slight worn paint speckle so it reads like authentic DS pixel art
                    v = (x * 19 + y * 31) & 15
                    px[y][x] = stripe_hi if v < 6 else (stripe_sh if v == 15 else stripe_md)
            else:
                # Textured dark urban asphalt
                v = (x * 13 + y * 29) & 15
                if v < 3:
                    px[y][x] = asph_dk
                elif v == 15:
                    px[y][x] = asph_hi
                else:
                    px[y][x] = bayer_pick(x, y, 0.35, asph_dk, asph_md)
    save_tex("jb_crosswalk", px)


def gen_jb_neon() -> None:
    """32x32 glowing cyan-amber LED ticker / Poketch-style digital boulevard sign panel (emissive)."""
    W, H = 32, 32
    bezel_dk = (24, 24, 32, 255)
    bezel_md = (48, 56, 72, 255)
    bezel_hi = (88, 96, 112, 255)
    screen_bg = (16, 32, 48, 255)
    screen_scan = (24, 48, 64, 255)
    cyan_dk = (32, 152, 192, 255)
    cyan_md = (64, 216, 240, 255)
    cyan_hi = (176, 248, 255, 255)
    amb_dk = (208, 128, 32, 255)
    amb_md = (248, 184, 48, 255)
    amb_hi = (255, 240, 160, 255)

    px = make_rgba(W, H, screen_bg)
    for y in range(H):
        for x in range(W):
            # Sleek metallic bezel border with rivets
            if y in (0, 31) or x in (0, 31):
                px[y][x] = bezel_dk
            elif y in (1, 30) or x in (1, 30):
                px[y][x] = bezel_hi if (y == 1 or x == 1) else bezel_md
            elif y == 2 or y == 29:
                px[y][x] = bezel_dk
            elif y in (4, 5):
                # Top glowing electric-cyan LED bar with dot-matrix cadence
                if (x & 1) == 0:
                    px[y][x] = cyan_hi if y == 4 else cyan_md
                else:
                    px[y][x] = cyan_md if y == 4 else cyan_dk
            elif y in (26, 27):
                # Bottom glowing electric-cyan LED bar
                if (x & 1) == 0:
                    px[y][x] = cyan_hi if y == 26 else cyan_md
                else:
                    px[y][x] = cyan_md if y == 26 else cyan_dk
            elif y in (7, 24):
                px[y][x] = cyan_dk if (x % 4) != 0 else screen_bg
            elif 9 <= y <= 22:
                # Central digital LED ticker readout (amber Poketch blocks + cyan chevrons)
                if (y & 1) == 1:
                    # Scanline dark gap with subtle glow
                    px[y][x] = screen_scan if (3 <= x <= 28) else screen_bg
                else:
                    # Lit LED rows (y = 10, 12, 14, 16, 18, 20, 22)
                    ry = (y - 10) // 2  # 0..6
                    # Left/right glowing cyan directional chevron arrows (x=3..7, 24..28)
                    if 3 <= x <= 7:
                        d = abs(ry - 3)
                        if x - 3 == d or x - 4 == d:
                            px[y][x] = cyan_hi if x - 3 == d else cyan_md
                        else:
                            px[y][x] = screen_bg
                    elif 24 <= x <= 28:
                        d = abs(ry - 3)
                        if (28 - x) == d or (27 - x) == d:
                            px[y][x] = cyan_hi if (28 - x) == d else cyan_md
                        else:
                            px[y][x] = screen_bg
                    elif 9 <= x <= 22:
                        # Crisp amber-gold ticker bars / Poketch digital glyph matrix
                        gx = (x - 9) % 5
                        if gx == 4:
                            px[y][x] = screen_bg
                        elif ry in (0, 6) or (ry == 3 and gx in (1, 2)) or (gx in (0, 3) and ry in (1, 2, 4, 5)):
                            px[y][x] = amb_hi if ry in (0, 3) else amb_md
                        elif gx in (1, 2) and ry in (2, 4):
                            px[y][x] = amb_dk
                        else:
                            px[y][x] = screen_bg
                    else:
                        px[y][x] = screen_bg
            else:
                px[y][x] = screen_bg
    save_tex("jb_neon", px)


def gen_jb_lamp() -> None:
    """32x32 warm modern metropolitan streetlamp lantern glass & dark brushed-steel trim (emissive)."""
    W, H = 32, 32
    metal_dk = (32, 36, 48, 255)
    metal_md = (64, 72, 88, 255)
    metal_hi = (104, 112, 128, 255)
    amb_dk = (216, 144, 48, 255)
    amb_md = (248, 192, 80, 255)
    amb_hi = (255, 232, 144, 255)
    core = (255, 248, 216, 255)

    px = make_rgba(W, H, amb_md)
    for y in range(H):
        for x in range(W):
            if x in (0, 1, 30, 31) or y in (0, 1, 2, 29, 30, 31):
                px[y][x] = metal_dk
            elif x in (2, 29) or y in (3, 28):
                px[y][x] = metal_hi if (x == 2 or y == 3) else metal_md
            elif x in (15, 16):
                # Sleek vertical center mullion bar
                px[y][x] = metal_md if x == 15 else metal_dk
            else:
                # Warm Bayer-dithered lantern glow strongest near center
                dx = abs(x - 15.5) / 13.0
                dy = abs(y - 15.5) / 12.0
                dist = (dx * dx * 0.75 + dy * dy) ** 0.5
                if dist < 0.36:
                    px[y][x] = core
                elif dist < 0.62:
                    px[y][x] = bayer_pick(x, y, (dist - 0.36) / 0.26, core, amb_hi)
                elif dist < 0.88:
                    px[y][x] = bayer_pick(x, y, (dist - 0.62) / 0.26, amb_hi, amb_md)
                else:
                    px[y][x] = bayer_pick(x, y, min(1.0, (dist - 0.88) / 0.3), amb_md, amb_dk)
    save_tex("jb_lamp", px)


def gen_jb_planter() -> None:
    """32x32 lush emerald landscaped boulevard hedge & flowers (top half y=0..15)
    with sculpted stone-rimmed planter wall (bottom half y=16..31)."""
    W, H = 32, 32
    # 14 BGR555 colors
    outline = (24, 40, 32, 255)
    leaf_dk = (32, 88, 48, 255)
    leaf_md = (56, 136, 64, 255)
    leaf_hi = (96, 184, 88, 255)
    leaf_gl = (144, 216, 112, 255)
    flw_red = (232, 80, 96, 255)
    flw_yel = (248, 216, 80, 255)
    flw_cyn = (112, 208, 240, 255)
    stone_out = (48, 56, 64, 255)
    stone_dk = (96, 104, 112, 255)
    stone_md = (152, 160, 168, 255)
    stone_hi = (200, 208, 216, 255)
    stone_gl = (232, 240, 240, 255)

    px = make_rgba(W, H, leaf_md)
    # Flower blossom centers in upper foliage half (y in 2..13)
    flowers = [
        (5, 5, flw_red), (13, 10, flw_yel), (21, 4, flw_cyn), (27, 10, flw_red),
        (9, 3, flw_yel), (17, 12, flw_red), (25, 6, flw_yel), (3, 12, flw_cyn),
    ]
    for y in range(H):
        for x in range(W):
            if y < 16:
                # Lush emerald hedge foliage with chunky DS pixel leaf clusters
                if y == 0 or y == 15:
                    px[y][x] = outline if ((x + y) & 1) == 0 else leaf_dk
                else:
                    cx = (x % 8) - 3.5
                    cy = (y % 6) - 2.5
                    r2 = cx * cx + cy * cy
                    if r2 < 2.2:
                        px[y][x] = leaf_gl if ((x + y) & 1) == 0 else leaf_hi
                    elif r2 < 6.0:
                        px[y][x] = leaf_hi if ((x * 3 + y) & 3) == 0 else leaf_md
                    elif r2 < 10.0:
                        px[y][x] = leaf_md if ((x + y) & 1) == 0 else leaf_dk
                    else:
                        px[y][x] = leaf_dk
            else:
                # Sculpted urban stone planter curb wall (y in 16..31)
                sy = y - 16
                if sy == 0 or sy == 15:
                    px[y][x] = stone_out
                elif sy == 1:
                    px[y][x] = stone_gl
                elif sy == 2:
                    px[y][x] = stone_hi
                elif sy == 3:
                    px[y][x] = stone_dk
                elif sy == 14:
                    px[y][x] = stone_dk
                else:
                    # Stone ashlar block joints on planter side wall
                    bx = x % 16
                    if bx == 0:
                        px[y][x] = stone_out
                    elif bx == 1:
                        px[y][x] = stone_hi
                    elif bx == 15:
                        px[y][x] = stone_dk
                    elif sy in (6, 11) and 3 <= bx <= 12:
                        px[y][x] = stone_dk if sy == 6 else stone_hi
                    else:
                        v = (x * 11 + sy * 17) & 7
                        px[y][x] = stone_hi if v == 0 else (stone_dk if v == 7 else stone_md)

    # Stamp crisp 2x2 urban flower clusters into foliage
    for fx, fy, fcol in flowers:
        for dy in (0, 1):
            for dx in (0, 1):
                if 1 <= fy + dy <= 14 and 0 <= fx + dx < W:
                    px[fy + dy][fx + dx] = fcol if (dx + dy) < 2 else flw_yel
    save_tex("jb_planter", px)


def patch_texset(write: bool = True) -> None:
    raw = subprocess.check_output(
        ["git", "show", "main:res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx"],
        cwd=str(ROOT),
    )
    parsed = nsbtx.parse(raw)
    textures = [t for t in parsed["textures"] if not t["name"].startswith("jb_")]
    palettes = [p for p in parsed["palettes"] if not p["name"].startswith("jb_")]

    new_texs, new_pals = nsbtx.load_texture_dir(str(TEX_DIR))
    textures.extend(new_texs)
    palettes.extend(new_pals)

    built = nsbtx.build(textures, palettes, pal_flag=parsed["header"]["pal_flag"])
    check = nsbtx.parse(built)
    vram_t, vram_p = nsbtx.vram_usage(check)
    total_vram = vram_t + vram_p
    assert total_vram < 76 * 1024, f"VRAM {total_vram} exceeds 76 KB safety budget!"
    print(
        f"map_texture_set_006: {len(textures)} textures (+{len(new_texs)} jb_*), "
        f"{len(palettes)} palettes (+{len(new_pals)} jb_*), "
        f"VRAM={vram_t} + {vram_p} = {total_vram} bytes ({total_vram / 1024:.2f} KB / 76 KB)"
    )
    if write:
        TEXSET_PATH.write_bytes(built)
        print(f"wrote {TEXSET_PATH.relative_to(ROOT)} ({len(built)} bytes)")


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate Jubilife Gen 5 urban pixel-art textures.")
    ap.add_argument("--write", action="store_true", help="Write patched map_texture_set_006.nsbtx")
    ap.add_argument("--dry-run", action="store_true", help="Generate PNGs and validate VRAM without writing nsbtx")
    args = ap.parse_args()
    do_write = True if not args.dry_run else False
    if args.write:
        do_write = True

    gen_jb_glass()
    gen_jb_marble()
    gen_jb_crosswalk()
    gen_jb_neon()
    gen_jb_lamp()
    gen_jb_planter()
    patch_texset(write=do_write)


if __name__ == "__main__":
    main()
