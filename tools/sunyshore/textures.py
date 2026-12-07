#!/usr/bin/env python3
"""Generate crisp Gen 4/5 futuristic coastal solar pixel-art textures for the
Sunyshore City Solar Overlook Pier & Distant Pokemon League Horizon redesign,
and patch them into res/field/mapmodels/texture_sets/map_texture_set_013.nsbtx.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))

import nsbtx  # noqa: E402
import png as lv_png  # noqa: E402

TEX_DIR = Path(__file__).resolve().parent / "textures"
TEXSET_PATH = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_013.nsbtx"


def bgr555_rgb(r: int, g: int, b: int) -> tuple[int, int, int]:
    return (r >> 3 << 3, g >> 3 << 3, b >> 3 << 3)


def make_rgba(w: int, h: int, fill=(0, 0, 0, 255)):
    return [[fill for _ in range(w)] for _ in range(h)]


def save_tex(name: str, pixels: list[list[tuple[int, int, int, int]]], fmt: str = "pltt16", c0: int = 0) -> None:
    TEX_DIR.mkdir(parents=True, exist_ok=True)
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
    lv_png.write_rgba(str(TEX_DIR / f"{name}.png"), len(snapped[0]), len(snapped), snapped)
    (TEX_DIR / f"{name}.json").write_text(json.dumps({"format": fmt, "c0": c0}) + "\n")


def gen_ss_solar():
    """32x32 gleaming deep-sapphire photovoltaic solar-glass deck panels with brushed silver/gold grid."""
    W, H = 32, 32
    frame = (168, 184, 200, 255)
    frame_hi = (224, 236, 248, 255)
    frame_sh = (88, 104, 128, 255)
    cell_dk = (24, 56, 112, 255)
    cell_mid = (40, 88, 160, 255)
    cell_hi = (72, 136, 208, 255)
    glint = (144, 208, 248, 255)
    trace = (232, 200, 96, 255)
    px = make_rgba(W, H, cell_mid)
    for y in range(H):
        for x in range(W):
            tx, ty = x % 16, y % 16
            if tx == 0 or ty == 0:
                px[y][x] = frame_sh
            elif tx == 1 or ty == 1:
                px[y][x] = frame_hi
            elif tx == 15 or ty == 15:
                px[y][x] = frame
            elif tx == 8 or ty == 8:
                px[y][x] = trace if (tx == 8 and ty == 8) else frame_sh
            else:
                # Diagonal glassy sheen across each solar cell
                diag = (tx + ty) % 16
                if diag in (4, 5):
                    px[y][x] = glint
                elif diag in (3, 6, 7):
                    px[y][x] = cell_hi
                elif diag >= 12:
                    px[y][x] = cell_dk
                else:
                    px[y][x] = cell_mid
    save_tex("ss_solar", px)


def gen_ss_metal():
    """32x32 sleek pearl-white & brushed-titanium Sunyshore architectural plating."""
    W, H = 32, 32
    seam = (88, 104, 120, 255)
    sh = (144, 160, 176, 255)
    mid = (192, 208, 216, 255)
    hi = (232, 240, 248, 255)
    gold = (232, 184, 64, 255)
    px = make_rgba(W, H, mid)
    for y in range(H):
        for x in range(W):
            tx, ty = x % 16, y % 16
            if tx == 0 or ty == 0:
                px[y][x] = seam
            elif tx == 1 or ty == 1:
                px[y][x] = hi
            elif ty in (14, 15):
                px[y][x] = sh
            elif ty == 7 and 3 <= tx <= 12:
                px[y][x] = gold
            else:
                px[y][x] = hi if ty < 5 else mid
    save_tex("ss_metal", px)


def gen_ss_rail():
    """32x32 transparent-cutout sleek titanium & solar-cyan coastal safety railing."""
    W, H = 32, 32
    tr = (0, 0, 0, 0)
    dark = (64, 80, 104, 255)
    steel = (176, 192, 208, 255)
    hi = (232, 240, 248, 255)
    cyan = (96, 224, 248, 255)
    gold = (240, 192, 72, 255)
    px = make_rgba(W, H, tr)
    for y in range(H):
        for x in range(W):
            if y in (0, 1, 2, 3):
                px[y][x] = hi if y == 1 else (dark if y in (0, 3) else steel)
            elif y in (5, 6):
                px[y][x] = cyan
            elif y in (27, 28, 29, 30, 31):
                px[y][x] = gold if y == 28 else (dark if y in (27, 31) else steel)
            elif x in (0, 1, 2, 15, 16, 30, 31):
                px[y][x] = hi if x in (1, 15) else dark
    save_tex("ss_rail", px, fmt="pltt16", c0=1)


def gen_ss_glow():
    """32x32 emissive solar-cyan (top half) & electric-amber (bottom half) energy conduits."""
    W, H = 32, 32
    px = make_rgba(W, H, (128, 232, 255, 255))
    for y in range(H):
        for x in range(W):
            if y < 16:
                # Electric solar cyan bar
                if y in (0, 15) or x in (0, 31):
                    px[y][x] = (48, 144, 192, 255)
                elif 4 <= y <= 11:
                    px[y][x] = (224, 255, 255, 255)
                else:
                    px[y][x] = (112, 224, 248, 255)
            else:
                # Warm golden solar collector glow
                ly = y - 16
                if ly in (0, 15) or x in (0, 31):
                    px[y][x] = (168, 96, 24, 255)
                elif 4 <= ly <= 11:
                    px[y][x] = (255, 248, 192, 255)
                else:
                    px[y][x] = (248, 200, 72, 255)
    save_tex("ss_glow", px)


def gen_ss_cliff():
    """64x32 distant Victory Road stratified coastal cliffs (left 48px) + cascading waterfall (right 16px)."""
    W, H = 64, 32
    px = make_rgba(W, H, (96, 112, 128, 255))
    for y in range(H):
        for x in range(W):
            if x < 48:
                # Lush coastal cliff crown + stratified weathered rock ledges + sea mist
                crown = 5 + ((x * 5) % 3) - ((x // 9) % 2)
                if y < crown:
                    px[y][x] = (80, 144, 96, 255) if ((x + y) & 1) == 0 else (56, 112, 80, 255)
                elif y == crown:
                    px[y][x] = (48, 88, 64, 255)
                elif y >= 28:
                    px[y][x] = (176, 216, 240, 255) if ((x + y) & 1) == 0 else (128, 168, 200, 255)
                else:
                    # Horizontal rock strata with subtle vertical crag cracks (no checkerboard!)
                    band = (y + ((x * 3) // 16)) % 6
                    crack = ((x + y // 3) % 11 == 0)
                    if crack or band == 5:
                        px[y][x] = (64, 80, 96, 255)
                    elif band == 0:
                        px[y][x] = (128, 144, 160, 255)
                    elif band in (1, 2):
                        px[y][x] = (104, 120, 136, 255)
                    else:
                        px[y][x] = (88, 104, 120, 255)
            else:
                # Gleaming white-and-aqua cascading Pokemon League waterfall
                lx = x - 48
                if y >= 27 or lx in (0, 15):
                    px[y][x] = (240, 248, 255, 255)
                elif (lx + (y // 2)) % 5 == 0:
                    px[y][x] = (240, 248, 255, 255)
                elif lx % 3 == 1:
                    px[y][x] = (160, 224, 248, 255)
                else:
                    px[y][x] = (88, 176, 232, 255)
    save_tex("ss_cliff", px)


def gen_ss_league():
    """32x32 distant Pokemon League Grand Citadel ivory walls + royal-blue roofs."""
    W, H = 32, 32
    px = make_rgba(W, H, (200, 208, 224, 255))
    for y in range(H):
        for x in range(W):
            if y < 12:
                # Royal sapphire citadel spires & roof tiles
                px[y][x] = (64, 104, 176, 255) if ((x // 4) & 1) == 0 else (48, 80, 144, 255)
            else:
                # Ivory castle walls with tall arched windows
                if (x % 8 in (3, 4)) and (16 <= y <= 25):
                    px[y][x] = (248, 216, 112, 255)
                elif x % 8 == 0 or y == 12:
                    px[y][x] = (136, 152, 176, 255)
                else:
                    px[y][x] = (216, 224, 232, 255) if y < 20 else (184, 192, 208, 255)
    save_tex("ss_league", px)


def patch_texset(write: bool = True) -> None:
    raw = subprocess.check_output(
        ["git", "show", "main:res/field/mapmodels/texture_sets/map_texture_set_013.nsbtx"],
        cwd=str(ROOT),
    )
    parsed = nsbtx.parse(raw)
    textures = [t for t in parsed["textures"] if not t["name"].startswith("ss_")]
    palettes = [p for p in parsed["palettes"] if not p["name"].startswith("ss_")]

    new_texs, new_pals = nsbtx.load_texture_dir(str(TEX_DIR))
    textures.extend(new_texs)
    palettes.extend(new_pals)

    built = nsbtx.build(textures, palettes, pal_flag=parsed["header"]["pal_flag"])
    check = nsbtx.parse(built)
    vram_t, vram_p = nsbtx.vram_usage(check)
    print(f"map_texture_set_013: {len(textures)} textures (+{len(new_texs)} ss_*), "
          f"{len(palettes)} palettes, VRAM={vram_t} + {vram_p} = {vram_t + vram_p} bytes")
    if write:
        TEXSET_PATH.write_bytes(built)
        print(f"wrote {TEXSET_PATH.relative_to(ROOT)}")


def main() -> None:
    gen_ss_solar()
    gen_ss_metal()
    gen_ss_rail()
    gen_ss_glow()
    gen_ss_cliff()
    gen_ss_league()
    patch_texset(write=True)


if __name__ == "__main__":
    main()
