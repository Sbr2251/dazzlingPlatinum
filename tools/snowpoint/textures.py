#!/usr/bin/env python3
"""Generate crisp Gen 4/5 Arctic pixel-art textures for the Snowpoint City Temple
Avenue & Glacier Horizon redesign and patch them into map_texture_set_014.nsbtx.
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
TEXSET_PATH = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_014.nsbtx"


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


def gen_sp_marble():
    """32x32 frost-carved pale blue-white Snowpoint Temple marble slabs with rune border."""
    W, H = 32, 32
    grout = (88, 104, 128, 255)
    sh = (136, 152, 176, 255)
    mid = (184, 200, 216, 255)
    hi = (224, 236, 248, 255)
    snow = (248, 248, 255, 255)
    rune = (112, 168, 200, 255)
    px = make_rgba(W, H, mid)
    for y in range(H):
        for x in range(W):
            tx, ty = x % 16, y % 16
            if tx == 0 or ty == 0:
                px[y][x] = grout
            elif tx == 1 or ty == 1:
                px[y][x] = snow if ((x + y) & 3) == 0 else hi
            elif tx == 15 or ty == 15:
                px[y][x] = sh
            elif (tx in (4, 11) and 4 <= ty <= 11) or (ty in (4, 11) and 4 <= tx <= 11):
                px[y][x] = rune if ((tx + ty) & 1) == 0 else hi
            else:
                v = (x * 23 + y * 41) & 15
                px[y][x] = hi if v < 3 else (sh if v == 15 else mid)
    save_tex("sp_marble", px)


def gen_sp_ice():
    """32x32 luminous ancient frost-crystal facets (emissive cyan-teal temple crystal)."""
    W, H = 32, 32
    deep = (40, 128, 168, 255)
    mid = (80, 192, 224, 255)
    bright = (144, 232, 248, 255)
    core = (224, 255, 255, 255)
    px = make_rgba(W, H, mid)
    for y in range(H):
        for x in range(W):
            d = abs(x - 15.5) + abs(y - 15.5)
            if x in (0, 31) or y in (0, 31):
                px[y][x] = deep
            elif d < 7:
                px[y][x] = core
            elif d < 14:
                px[y][x] = bright if ((x - y) & 3) != 0 else mid
            elif d < 21:
                px[y][x] = mid
            else:
                px[y][x] = deep
    save_tex("sp_ice", px)


def gen_sp_lantern():
    """32x32 warm amber-gold alpine snow-lantern glow inside dark cedar frame."""
    W, H = 32, 32
    frame = (48, 32, 32, 255)
    frame_hi = (88, 64, 56, 255)
    amber = (232, 152, 48, 255)
    gold = (248, 208, 96, 255)
    core = (255, 248, 200, 255)
    px = make_rgba(W, H, gold)
    for y in range(H):
        for x in range(W):
            if x in (0, 1, 2, 15, 16, 29, 30, 31) or y in (0, 1, 2, 29, 30, 31):
                px[y][x] = frame_hi if x in (2, 16, 29) else frame
            else:
                d = max(abs(x - 15.5), abs(y - 15.5))
                if d < 7:
                    px[y][x] = core
                elif d < 11:
                    px[y][x] = gold
                else:
                    px[y][x] = amber
    save_tex("sp_lantern", px)


def gen_sp_wood():
    """32x32 frost-dusted dark alpine cedar beams with crisp snow cap at top edge."""
    W, H = 32, 32
    snow = (240, 248, 255, 255)
    snow_sh = (184, 208, 232, 255)
    d0 = (48, 32, 32, 255)
    d1 = (72, 48, 40, 255)
    m0 = (104, 64, 48, 255)
    hi = (136, 88, 64, 255)
    px = make_rgba(W, H, m0)
    for y in range(H):
        for x in range(W):
            if y < 5:
                px[y][x] = snow
            elif y == 5 or (y == 6 and ((x // 3) & 1)):
                px[y][x] = snow_sh
            elif y % 8 == 0:
                px[y][x] = d0
            else:
                g = (x * 11 + y * 7) & 7
                px[y][x] = hi if g == 0 else (d1 if g in (5, 6) else m0)
    save_tex("sp_wood", px)


def gen_sp_glacier():
    """64x32 towering jagged Arctic mountain rock & snow-capped glacier ridges."""
    W, H = 64, 32
    snow = (240, 248, 255, 255)
    ice_hi = (192, 224, 248, 255)
    ice_mid = (136, 176, 216, 255)
    rock_hi = (104, 128, 160, 255)
    rock_mid = (72, 96, 128, 255)
    rock_sh = (48, 64, 96, 255)
    px = make_rgba(W, H, rock_mid)
    for y in range(H):
        for x in range(W):
            # Snowline undulates crisply along the upper half of the mountain face
            snowline = 12 + ((x * 5) % 7) - ((x // 6) % 4)
            if y < snowline - 3:
                px[y][x] = snow if ((x + y) & 3) != 0 else ice_hi
            elif y < snowline:
                px[y][x] = ice_hi if ((x + y) & 1) == 0 else ice_mid
            elif y < snowline + 4:
                px[y][x] = ice_mid if ((x * 3 + y) & 3) == 0 else rock_hi
            else:
                facet = ((x // 4) + (y // 5)) & 3
                px[y][x] = rock_hi if facet == 0 else (rock_sh if facet == 3 else rock_mid)
    save_tex("sp_glacier", px)


def gen_sp_banner():
    """32x32 Snowpoint Temple ceremonial royal-indigo & gold-trimmed banner."""
    W, H = 32, 32
    navy_dk = (32, 40, 88, 255)
    navy = (48, 64, 128, 255)
    cyan = (112, 200, 232, 255)
    gold = (232, 192, 72, 255)
    gold_sh = (168, 128, 40, 255)
    px = make_rgba(W, H, navy)
    for y in range(H):
        for x in range(W):
            if x in (0, 1, 30, 31) or y in (0, 1, 30, 31):
                px[y][x] = gold_sh
            elif x in (2, 3, 28, 29) or y in (2, 3, 28, 29):
                px[y][x] = gold
            else:
                # Diamond frost emblem in center
                d = abs(x - 15.5) + abs(y - 15.5)
                if 5 <= d <= 8:
                    px[y][x] = cyan
                elif d < 4:
                    px[y][x] = gold
                elif (x + y) & 3 == 0:
                    px[y][x] = navy_dk
    save_tex("sp_banner", px)


def patch_texset(write: bool = True) -> None:
    raw = subprocess.check_output(
        ["git", "show", "main:res/field/mapmodels/texture_sets/map_texture_set_014.nsbtx"],
        cwd=str(ROOT),
    )
    parsed = nsbtx.parse(raw)
    textures = [t for t in parsed["textures"] if not t["name"].startswith("sp_")]
    palettes = [p for p in parsed["palettes"] if not p["name"].startswith("sp_")]

    new_texs, new_pals = nsbtx.load_texture_dir(str(TEX_DIR))
    textures.extend(new_texs)
    palettes.extend(new_pals)

    built = nsbtx.build(textures, palettes, pal_flag=parsed["header"]["pal_flag"])
    check = nsbtx.parse(built)
    vram_t, vram_p = nsbtx.vram_usage(check)
    print(f"map_texture_set_014: {len(textures)} textures (+{len(new_texs)} sp_*), "
          f"{len(palettes)} palettes, VRAM={vram_t} + {vram_p} = {vram_t + vram_p} bytes")
    if write:
        TEXSET_PATH.write_bytes(built)
        print(f"wrote {TEXSET_PATH.relative_to(ROOT)}")


def main() -> None:
    gen_sp_marble()
    gen_sp_ice()
    gen_sp_lantern()
    gen_sp_wood()
    gen_sp_glacier()
    gen_sp_banner()
    patch_texset(write=True)


if __name__ == "__main__":
    main()
