#!/usr/bin/env python3
"""Generate crisp Gen 4/5 pixel-art textures for the Canalave City Skybridge redesign
and append/update them in res/field/mapmodels/texture_sets/map_texture_set_015.nsbtx.

All textures are 4-bit indexed (pltt16, <=16 BGR555 colors), designed at Platinum's
native 16 texels/tile visual density so they blend seamlessly with stock Canalave art.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))

import nsbtx  # noqa: E402
import png as lv_png  # noqa: E402

TEX_DIR = Path(__file__).resolve().parent / "textures"
TEXSET_PATH = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_015.nsbtx"


def bgr555_rgb(r: int, g: int, b: int) -> tuple[int, int, int]:
    return (r >> 3 << 3, g >> 3 << 3, b >> 3 << 3)


def make_rgba(w: int, h: int, fill=(0, 0, 0, 255)):
    return [[fill for _ in range(w)] for _ in range(h)]


def save_tex(name: str, pixels: list[list[tuple[int, int, int, int]]], fmt: str = "pltt16", c0: int = 0) -> None:
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    # Snap RGB to BGR555 so every texture stays crisp and <= 16 colors
    snapped = []
    for row in pixels:
        srow = []
        for r, g, b, a in row:
            if c0 and a < 128:
                srow.append((0, 0, 0, 0))
            else:
                sr, sg, sb = bgr555_rgb(r, g, b)
                srow.append((sr, sg, sb, 255))
        snapped.append(srow)
    h = len(snapped)
    w = len(snapped[0])
    lv_png.write_rgba(str(TEX_DIR / f"{name}.png"), w, h, snapped)
    (TEX_DIR / f"{name}.json").write_text(json.dumps({"format": fmt, "c0": c0}) + "\n")


def gen_cn_plaza():
    """32x32 crisp cool slate-stone overlook tiles (2x2 pavers per 32x32 -> 16px/tile)."""
    W, H = 32, 32
    base = (160, 176, 184, 255)
    hi = (192, 208, 216, 255)
    mid = (144, 160, 176, 255)
    sh = (104, 120, 136, 255)
    grout = (72, 88, 104, 255)
    px = make_rgba(W, H, base)
    for y in range(H):
        for x in range(W):
            tx, ty = x % 16, y % 16
            # Subtle checker variation between adjacent tiles
            alt = ((x // 16) + (y // 16)) & 1
            if tx == 0 or ty == 0:
                px[y][x] = grout
            elif tx == 1 or ty == 1:
                px[y][x] = hi if not alt else base
            elif tx == 15 or ty == 15:
                px[y][x] = sh
            else:
                # Subtle stone grain speckle
                hval = (x * 37 + y * 91 + alt * 17) & 15
                if hval == 0:
                    px[y][x] = hi
                elif hval in (1, 2):
                    px[y][x] = mid
                elif alt and hval in (3, 4):
                    px[y][x] = mid
    save_tex("cn_plaza", px)


def gen_cn_wood():
    """32x32 warm dark cedar timber planks & balusters for railings and harbor benches."""
    W, H = 32, 32
    d0 = (56, 32, 24, 255)
    d1 = (88, 56, 32, 255)
    m0 = (128, 80, 48, 255)
    m1 = (152, 104, 64, 255)
    hi = (184, 136, 88, 255)
    px = make_rgba(W, H, m0)
    for y in range(H):
        plank = y % 8
        for x in range(W):
            if plank == 0:
                px[y][x] = d0
            elif plank == 1:
                px[y][x] = hi if ((x // 4 + y) & 1) else m1
            elif plank == 7:
                px[y][x] = d1
            else:
                grain = (x * 13 + y * 5) & 7
                px[y][x] = m1 if grain == 0 else (d1 if grain == 5 else m0)
            # Subtle plank vertical joint
            if (x == 16 and (y // 8) % 2 == 0) or (x == 0 and (y // 8) % 2 == 1):
                px[y][x] = d0
    save_tex("cn_wood", px)


def gen_cn_stone():
    """32x32 dressed maritime granite masonry blocks for suspension bridge towers & seawalls."""
    W, H = 32, 32
    grout = (64, 72, 80, 255)
    sh = (96, 104, 112, 255)
    mid = (136, 136, 136, 255)
    warm = (152, 144, 136, 255)
    hi = (184, 184, 176, 255)
    px = make_rgba(W, H, mid)
    for y in range(H):
        row = y // 8
        ly = y % 8
        off = 8 if (row & 1) else 0
        for x in range(W):
            lx = (x + off) % 16
            if ly == 0 or lx == 0:
                px[y][x] = grout
            elif ly == 1 or lx == 1:
                px[y][x] = hi
            elif ly == 7 or lx == 15:
                px[y][x] = sh
            else:
                v = (x * 19 + y * 43 + row * 7) & 7
                px[y][x] = warm if v < 3 else (sh if v == 7 else mid)
    save_tex("cn_stone", px)


def gen_cn_steel():
    """32x32 riveted maritime steel plating for bridge girders & gatehouse shell."""
    W, H = 32, 32
    dark = (48, 64, 80, 255)
    sh = (72, 88, 104, 255)
    mid = (104, 120, 136, 255)
    hi = (144, 160, 176, 255)
    rivet = (192, 208, 216, 255)
    px = make_rgba(W, H, mid)
    for y in range(H):
        for x in range(W):
            tx, ty = x % 16, y % 16
            if tx == 0 or ty == 0:
                px[y][x] = dark
            elif tx == 1 or ty == 1:
                px[y][x] = hi
            elif tx == 15 or ty == 15:
                px[y][x] = sh
            elif tx in (3, 13) and ty in (3, 13):
                px[y][x] = rivet
            elif tx in (4, 14) and ty in (4, 14):
                px[y][x] = dark
            else:
                px[y][x] = sh if (ty >= 11) else mid
    save_tex("cn_steel", px)


def gen_cn_truss():
    """32x32 transparent-cutout X-braced steel lattice girder & bridge safety railing."""
    W, H = 32, 32
    tr = (0, 0, 0, 0)
    dark = (40, 48, 64, 255)
    mid = (96, 112, 128, 255)
    hi = (160, 176, 192, 255)
    px = make_rgba(W, H, tr)
    for y in range(H):
        for x in range(W):
            # Top & bottom steel rails
            if y in (0, 1, 2, 3, 28, 29, 30, 31):
                px[y][x] = hi if y in (1, 29) else (dark if y in (0, 3, 28, 31) else mid)
            # Vertical posts at x=0..2 and x=15..17 and x=30..31
            elif x in (0, 1, 2, 15, 16, 30, 31):
                px[y][x] = hi if x in (1, 15) else dark
            else:
                # Crisp X cross-braces inside each 16x24 bay
                lx = x % 16
                ly = (y - 4) * 16 // 24
                if abs(lx - ly) <= 1 or abs((15 - lx) - ly) <= 1:
                    px[y][x] = hi if (lx == ly) else (mid if abs(lx - ly) == 1 else dark)
    save_tex("cn_truss", px, fmt="pltt16", c0=1)


def gen_cn_cable():
    """16x16 braided metallic suspension cable texture."""
    W, H = 16, 16
    dark = (56, 64, 80, 255)
    mid = (128, 136, 152, 255)
    hi = (208, 216, 224, 255)
    px = make_rgba(W, H, mid)
    for y in range(H):
        for x in range(W):
            if y in (0, 1, 14, 15):
                px[y][x] = dark
            elif y in (4, 5, 6):
                px[y][x] = hi if ((x + y) & 3) != 0 else mid
            elif ((x + y) & 3) == 0:
                px[y][x] = dark
    save_tex("cn_cable", px)


def gen_cn_road():
    """32x32 Canalave Skyway bridge walkway deck with crisp center seam & lane stripes."""
    W, H = 32, 32
    asph = (104, 112, 128, 255)
    sh = (80, 88, 104, 255)
    hi = (136, 144, 160, 255)
    curb = (176, 184, 192, 255)
    stripe = (232, 224, 168, 255)
    px = make_rgba(W, H, asph)
    for y in range(H):
        for x in range(W):
            if y in (0, 1, 30, 31):
                px[y][x] = curb
            elif y in (2, 29):
                px[y][x] = sh
            elif y in (15, 16) and (x % 16) < 10:
                px[y][x] = stripe
            else:
                v = (x * 29 + y * 53) & 15
                px[y][x] = hi if v == 0 else (sh if v in (1, 2) else asph)
    save_tex("cn_road", px)


def gen_cn_brick():
    """32x32 warm maritime terracotta harbor brick promenade."""
    W, H = 32, 32
    mortar = (80, 64, 56, 255)
    b0 = (160, 96, 72, 255)
    b1 = (184, 112, 88, 255)
    b2 = (136, 80, 64, 255)
    hi = (208, 136, 104, 255)
    px = make_rgba(W, H, b0)
    for y in range(H):
        row = y // 8
        ly = y % 8
        off = 8 if (row & 1) else 0
        for x in range(W):
            lx = (x + off) % 16
            if ly == 0 or lx == 0:
                px[y][x] = mortar
            elif ly == 1:
                px[y][x] = hi
            elif ly == 7:
                px[y][x] = b2
            else:
                bi = ((x + off) // 16 + row * 3) & 3
                px[y][x] = b1 if bi == 0 else (b2 if bi == 2 else b0)
    save_tex("cn_brick", px)


def gen_cn_gate():
    """32x32 glowing gatehouse portal: warm golden interior + cyan header bar + red carpet."""
    W, H = 32, 32
    # Split into 3 clean UV regions:
    # y=0..7   : glowing cyan header light strip
    # y=8..23  : warm golden illuminated doorway interior
    # y=24..31 : rich crimson welcome mat with gold trim
    px = make_rgba(W, H, (248, 224, 160, 255))
    for y in range(H):
        for x in range(W):
            if y < 8:
                if y in (0, 7) or x in (0, 31):
                    px[y][x] = (64, 112, 136, 255)
                elif y in (2, 3, 4, 5):
                    px[y][x] = (232, 248, 255, 255)
                else:
                    px[y][x] = (144, 216, 240, 255)
            elif y < 24:
                # Warm illuminated portal glow (brightest near center)
                dx = abs(x - 15.5)
                if dx > 13:
                    px[y][x] = (192, 136, 72, 255)
                elif dx > 9:
                    px[y][x] = (232, 184, 104, 255)
                else:
                    px[y][x] = (248, 232, 168, 255)
            else:
                # Red welcome mat
                if y in (24, 31) or x in (0, 31):
                    px[y][x] = (112, 24, 32, 255)
                elif y in (25, 30) or x in (1, 30):
                    px[y][x] = (224, 176, 80, 255)
                else:
                    px[y][x] = (192, 48, 56, 255)
    save_tex("cn_gate", px)


def gen_cn_lamp():
    """32x32 vintage cast-iron harbor lantern glass (warm cream-amber glow + iron frame)."""
    W, H = 32, 32
    iron = (40, 32, 32, 255)
    iron_hi = (80, 72, 72, 255)
    rim = (224, 160, 56, 255)
    mid = (248, 216, 112, 255)
    core = (255, 248, 200, 255)
    px = make_rgba(W, H, mid)
    for y in range(H):
        for x in range(W):
            if x in (0, 1, 2, 29, 30, 31) or y in (0, 1, 2, 29, 30, 31):
                px[y][x] = iron_hi if (x in (2, 29) or y in (2, 29)) else iron
            else:
                d = max(abs(x - 15.5), abs(y - 15.5))
                if d < 7:
                    px[y][x] = core
                elif d < 11:
                    px[y][x] = mid
                else:
                    px[y][x] = rim
    save_tex("cn_lamp", px)


def gen_cn_skyline():
    """64x32 hazy maritime skyline texture (desaturated port buildings, copper dome, yellow crane)."""
    W, H = 64, 32
    # 4 vertical 16x32 strips for UVs:
    # x=0..15  : hazy blue-grey port tower windows
    # x=16..31 : copper/patina dome roof panels
    # x=32..47 : harbor crane yellow steel lattice
    # x=48..63 : misty rocky cliff / island slope
    px = make_rgba(W, H, (120, 144, 168, 255))
    for y in range(H):
        for x in range(W):
            if x < 16:
                # Port building silhouette with faint lit windows
                if (x % 4 in (1, 2)) and (y % 6 in (2, 3)):
                    px[y][x] = (176, 192, 208, 255)
                else:
                    px[y][x] = (112, 136, 160, 255) if y < 16 else (96, 120, 144, 255)
            elif x < 32:
                # Copper-and-verdigris Canalave dome roof
                lx = x - 16
                if y < 16:
                    # Warm copper upper dome with ribs
                    px[y][x] = (184, 120, 72, 255) if (lx % 4 == 1) else (152, 96, 64, 255)
                else:
                    # Patina teal-green classical lower walls
                    px[y][x] = (96, 152, 144, 255) if (lx % 4 != 0) else (72, 112, 112, 255)
            elif x < 48:
                # Yellow harbor gantry crane
                lx = x - 32
                if (lx in (1, 2, 13, 14)) or (y % 8 in (0, 1)) or abs(lx - (y % 16)) <= 1:
                    px[y][x] = (208, 176, 80, 255)
                else:
                    px[y][x] = (144, 128, 80, 255)
            else:
                # Misty sea cliff / Iron Island rock
                v = (x * 17 + y * 31) & 7
                if y > 24:
                    px[y][x] = (160, 184, 200, 255)  # sea-spray mist at base
                elif v < 2:
                    px[y][x] = (128, 144, 160, 255)
                elif v < 5:
                    px[y][x] = (96, 112, 128, 255)
                else:
                    px[y][x] = (72, 88, 104, 255)
    save_tex("cn_skyline", px)


def gen_cn_lighthouse():
    """32x32 red-and-white striped Iron Island lighthouse masonry."""
    W, H = 32, 32
    white = (232, 232, 232, 255)
    w_sh = (184, 192, 200, 255)
    red = (200, 56, 56, 255)
    r_sh = (144, 40, 48, 255)
    win = (248, 224, 120, 255)
    px = make_rgba(W, H, white)
    for y in range(H):
        stripe_red = (y // 8) % 2 == 0
        for x in range(W):
            shaded = x < 6 or x >= 26
            if 12 <= x <= 19 and y in (11, 12, 13, 14):
                px[y][x] = win
            elif stripe_red:
                px[y][x] = r_sh if shaded else red
            else:
                px[y][x] = w_sh if shaded else white
    save_tex("cn_lighthouse", px)


def patch_texset(write: bool = True) -> None:
    # Start cleanly from stock main texture set 015 so re-runs are 100% idempotent
    raw = subprocess.check_output(
        ["git", "show", "main:res/field/mapmodels/texture_sets/map_texture_set_015.nsbtx"],
        cwd=str(ROOT),
    )
    parsed = nsbtx.parse(raw)
    # Remove any prior cn_* entries if present
    textures = [t for t in parsed["textures"] if not t["name"].startswith("cn_")]
    palettes = [p for p in parsed["palettes"] if not p["name"].startswith("cn_")]

    new_texs, new_pals = nsbtx.load_texture_dir(str(TEX_DIR))
    textures.extend(new_texs)
    palettes.extend(new_pals)

    built = nsbtx.build(textures, palettes, pal_flag=parsed["header"]["pal_flag"])
    check = nsbtx.parse(built)
    vram_t, vram_p = nsbtx.vram_usage(check)
    print(f"map_texture_set_015: {len(textures)} textures (+{len(new_texs)} cn_*), "
          f"{len(palettes)} palettes, VRAM={vram_t} + {vram_p} = {vram_t + vram_p} bytes")
    if write:
        TEXSET_PATH.write_bytes(built)
        print(f"wrote {TEXSET_PATH.relative_to(ROOT)}")


def gen_cn_cargo():
    """32x32 weathered maritime wooden cargo crate with diagonal bracing & steel corner straps."""
    W, H = 32, 32
    out = (48, 32, 24, 255)
    plank_d = (104, 72, 40, 255)
    plank_m = (144, 104, 56, 255)
    plank_h = (176, 136, 80, 255)
    band = (72, 80, 96, 255)
    rivet = (144, 152, 168, 255)
    px = make_rgba(W, H, plank_m)
    for y in range(H):
        for x in range(W):
            border = x < 3 or x >= W - 3 or y < 3 or y >= H - 3
            diag = abs(x - y) <= 2 or abs((W - 1 - x) - y) <= 2
            if x == 0 or y == 0 or x == W - 1 or y == H - 1:
                px[y][x] = out
            elif (x < 5 or x >= W - 5) and (y < 5 or y >= H - 5):
                px[y][x] = rivet if (x in (2, W - 3) and y in (2, H - 3)) else band
            elif border:
                px[y][x] = plank_h if (x == 1 or y == 1) else plank_d
            elif diag:
                px[y][x] = plank_h if (x + y) % 3 == 0 else plank_d
            elif y % 6 == 0:
                px[y][x] = out
            elif (x * 13 + y * 29) % 11 == 0:
                px[y][x] = plank_h
            elif (x * 7 + y * 19) % 9 == 0:
                px[y][x] = plank_d
    save_tex("cn_cargo", px)


def gen_cn_ferry():
    """32x32 illuminated maritime ferry departure board (deep navy housing, glowing gold/cyan schedule)."""
    W, H = 32, 32
    frame = (32, 40, 56, 255)
    trim = (88, 104, 128, 255)
    bg = (16, 24, 48, 255)
    gold = (248, 208, 72, 255)
    cyan = (104, 224, 248, 255)
    white = (240, 248, 255, 255)
    px = make_rgba(W, H, bg)
    for y in range(H):
        for x in range(W):
            if x < 2 or x >= W - 2 or y < 2 or y >= H - 2:
                px[y][x] = frame
            elif x == 2 or x == W - 3 or y == 2 or y == H - 3:
                px[y][x] = trim
            elif 5 <= y <= 8 and 4 <= x <= W - 5:
                px[y][x] = gold if ((x + y) & 1 == 0 or y in (6, 7)) else bg
            elif y in (12, 13) and 5 <= x <= 24 and (x % 3 != 0):
                px[y][x] = white
            elif y in (17, 18) and 5 <= x <= 26 and (x % 4 != 0):
                px[y][x] = cyan
            elif y in (22, 23) and 5 <= x <= 22 and (x % 3 != 1):
                px[y][x] = gold
            elif y in (12, 17, 22) and x in (27, 28):
                px[y][x] = cyan if y == 17 else gold
    save_tex("cn_ferry", px)


def gen_cn_forge():
    """32x32 glowing molten steel-forge furnace brazier (Byron's Gym emissive ember grate)."""
    W, H = 32, 32
    iron = (32, 32, 40, 255)
    iron_h = (72, 72, 88, 255)
    red = (184, 48, 24, 255)
    org = (240, 120, 32, 255)
    yel = (248, 216, 88, 255)
    hot = (248, 248, 192, 255)
    px = make_rgba(W, H, red)
    for y in range(H):
        for x in range(W):
            if x < 3 or x >= W - 3 or y < 3 or y >= H - 3 or x in (10, 11, 20, 21):
                px[y][x] = iron_h if (x in (2, 10, 20) or y == 2) else iron
            else:
                d = abs(x - 16) + abs(y - 18) * 1.1
                if d < 5:
                    px[y][x] = hot
                elif d < 9:
                    px[y][x] = yel
                elif d < 14:
                    px[y][x] = org
                else:
                    px[y][x] = red
    save_tex("cn_forge", px)


def gen_cn_bunting():
    """32x32 nautical harbour signal pennant bunting strung on rope (c0 transparent)."""
    W, H = 32, 32
    tr = (0, 0, 0, 0)
    rope = (56, 48, 40, 255)
    colors = [
        ((216, 48, 48, 255), (144, 24, 32, 255)),
        ((240, 192, 48, 255), (176, 120, 24, 255)),
        ((48, 120, 216, 255), (32, 72, 144, 255)),
        ((240, 240, 248, 255), (160, 168, 184, 255)),
    ]
    px = make_rgba(W, H, tr)
    for x in range(W):
        sag = int(round(3.0 * (1.0 - ((x - 15.5) / 15.5) ** 2)))
        ry = 4 + sag
        px[ry][x] = rope
        if ry + 1 < H:
            px[ry + 1][x] = rope
        idx = (x // 8) % 4
        lx = x % 8
        c_hi, c_sh = colors[idx]
        # Triangular maritime pennant hanging from rope
        depth = 16 - abs(lx - 3) * 4
        for dy in range(2, max(2, depth)):
            yy = ry + dy
            if yy < H:
                px[yy][x] = c_sh if (lx in (0, 7) or dy >= depth - 2) else c_hi
    save_tex("cn_bunting", px, c0=1)


def gen_cn_ivy():
    """32x32 lush dark-emerald ivy vines & golden parchment accents for Library pergola."""
    W, H = 32, 32
    tr = (0, 0, 0, 0)
    d0 = (24, 64, 32, 255)
    m0 = (48, 112, 48, 255)
    h0 = (88, 160, 72, 255)
    fl = (232, 208, 120, 255)
    px = make_rgba(W, H, tr)
    for y in range(H):
        for x in range(W):
            wave = (x * 3 + y * 5) % 13
            if y < 18 or (x % 8 in (1, 2, 3, 4) and y < 28):
                if (x + y) % 7 == 0 and y < 22:
                    px[y][x] = fl
                elif wave < 3:
                    px[y][x] = h0
                elif wave < 8:
                    px[y][x] = m0
                elif wave < 11:
                    px[y][x] = d0
    save_tex("cn_ivy", px, c0=1)


def gen_cn_darklamp():
    """32x32 eerie pale-cyan / indigo twilight lantern glass for Canalave Harbor Inn (emissive)."""
    W, H = 32, 32
    frame = (32, 24, 48, 255)
    indigo = (64, 56, 128, 255)
    cyan = (104, 192, 232, 255)
    pale = (200, 248, 248, 255)
    px = make_rgba(W, H, indigo)
    for y in range(H):
        for x in range(W):
            if x < 3 or x >= W - 3 or y < 3 or y >= H - 3 or x in (15, 16):
                px[y][x] = frame
            else:
                d = abs(x - 16) + abs(y - 16)
                if d < 5:
                    px[y][x] = pale
                elif d < 10:
                    px[y][x] = cyan
                else:
                    px[y][x] = indigo
    save_tex("cn_darklamp", px)


def gen_cn_beacon():
    """32x32 split port-red / starboard-emerald maritime channel beacon glass (emissive)."""
    W, H = 32, 32
    frame = (40, 48, 56, 255)
    r_d, r_h = (184, 32, 40, 255), (248, 128, 128, 255)
    g_d, g_h = (24, 160, 80, 255), (136, 248, 176, 255)
    px = make_rgba(W, H, frame)
    for y in range(H):
        for x in range(W):
            if x < 2 or x >= W - 2 or y < 2 or y >= H - 2 or x in (15, 16):
                px[y][x] = frame
            elif x < 15:
                px[y][x] = r_h if (6 <= x <= 10 and 8 <= y <= 23) else r_d
            else:
                px[y][x] = g_h if (21 <= x <= 25 and 8 <= y <= 23) else g_d
    save_tex("cn_beacon", px)


def main() -> None:
    gen_cn_plaza()
    gen_cn_wood()
    gen_cn_stone()
    gen_cn_steel()
    gen_cn_truss()
    gen_cn_cable()
    gen_cn_road()
    gen_cn_brick()
    gen_cn_gate()
    gen_cn_lamp()
    gen_cn_skyline()
    gen_cn_lighthouse()
    gen_cn_cargo()
    gen_cn_ferry()
    gen_cn_forge()
    gen_cn_bunting()
    gen_cn_ivy()
    gen_cn_darklamp()
    gen_cn_beacon()
    patch_texset(write=True)


if __name__ == "__main__":
    main()
