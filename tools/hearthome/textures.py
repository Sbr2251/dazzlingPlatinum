#!/usr/bin/env python3
"""Generate crisp Gen 4/5 European Promenade pixel-art textures for Hearthome City
and append them idempotently into res/field/mapmodels/texture_sets/map_texture_set_009.nsbtx.

Always seeds from `git show main:res/field/mapmodels/texture_sets/map_texture_set_009.nsbtx`
so re-runs are 100% deterministic and zero stock textures break.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))

import nsbtx  # noqa: E402
import png as lv_png  # noqa: E402

TEX_DIR = Path(__file__).resolve().parent / "textures"
TEXSET_PATH = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_009.nsbtx"
VRAM_LIMIT_BYTES = 76 * 1024  # Safe VRAM budget (< 76 KB)

# Standard 4x4 Bayer ordered dithering matrix normalized to [0..15]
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


def bayer_pick(x: int, y: int, t: float, ramp: list[tuple[int, int, int, int]]) -> tuple[int, int, int, int]:
    """Ordered 4x4 Bayer dither along a color ramp for authentic Gen 4/5 pixel art."""
    n = len(ramp) - 1
    scaled = max(0.0, min(float(n), t * n))
    lo = int(scaled)
    hi = min(n, lo + 1)
    frac = scaled - lo
    thresh = (BAYER4[y & 3][x & 3] + 0.5) / 16.0
    return ramp[hi] if frac > thresh else ramp[lo]


def save_tex(name: str, pixels: list[list[tuple[int, int, int, int]]], fmt: str = "pltt16", c0: int = 0) -> None:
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
                uniq.add(c)
                srow.append(c)
        snapped.append(srow)
    max_colors = 15 if c0 else 16
    assert len(uniq) <= max_colors, f"{name}: {len(uniq)} unique colors exceeds pltt16 limit ({max_colors})"
    lv_png.write_rgba(str(TEX_DIR / f"{name}.png"), len(snapped[0]), len(snapped), snapped)
    (TEX_DIR / f"{name}.json").write_text(json.dumps({"format": fmt, "c0": c0}) + "\n")


def gen_hh_sandstone() -> None:
    """32x32 warm carved cream-and-gold European limestone masonry with gilded frieze & Bayer grain."""
    W, H = 32, 32
    outline = (80, 64, 48, 255)
    mortar = (112, 96, 72, 255)
    sh = (168, 144, 112, 255)
    mid = (208, 184, 144, 255)
    hi = (232, 216, 176, 255)
    cream = (248, 240, 216, 255)
    gold_dk = (160, 120, 48, 255)
    gold_mid = (216, 176, 72, 255)
    gold_hi = (248, 224, 128, 255)
    ramp = [sh, mid, hi, cream]

    px = make_rgba(W, H, mid)
    for y in range(H):
        for x in range(W):
            # Top classical gilded dentil frieze (y = 0..5)
            if y == 0 or y == 5:
                px[y][x] = outline
            elif y == 1:
                px[y][x] = cream if (x % 4 != 0) else hi
            elif y in (2, 3, 4):
                cell = x % 8
                if cell in (0, 7):
                    px[y][x] = gold_dk if y == 4 else mortar
                elif cell in (3, 4) and y == 3:
                    px[y][x] = gold_hi
                elif cell in (2, 3, 4, 5):
                    px[y][x] = gold_mid if y != 4 else gold_dk
                else:
                    px[y][x] = sh if y == 4 else hi
            else:
                # Ashlar limestone block courses (height 9, 9, 8)
                ry = y - 6
                course = ry // 9
                cy = ry % 9
                x_off = (course & 1) * 8
                bx = (x + x_off) % 16
                if cy == 0 or bx == 0:
                    px[y][x] = outline if (cy == 0 and bx == 0) else mortar
                elif cy == 1 or bx == 1:
                    px[y][x] = cream if (cy == 1 and bx < 12) else hi
                elif cy == 8 or bx == 15:
                    px[y][x] = sh
                else:
                    # Subtle diagonal sunlight + sandstone grain via 4x4 Bayer dither
                    grad = 0.65 - (cy / 14.0) * 0.45 - (bx / 30.0) * 0.20
                    grain = (((x * 19 + y * 37) & 7) - 3.5) * 0.03
                    px[y][x] = bayer_pick(x, y, grad + grain, ramp)
    save_tex("hh_sandstone", px, c0=0)


def gen_hh_iron() -> None:
    """32x32 ornate dark wrought-iron filigree & parkway arch lattice (c0=1 transparent cutouts).
    Note: y in 0..3 and 28..31 are 100% opaque solid dark wrought-iron rails so the same texture
    can cleanly texture both openwork filigree arches and solid iron lamp posts via UV slicing.
    """
    W, H = 32, 32
    trans = (0, 0, 0, 0)
    iron_out = (24, 24, 32, 255)
    iron_dk = (40, 48, 56, 255)
    iron_mid = (64, 72, 88, 255)
    iron_hi = (104, 112, 128, 255)
    brass_dk = (152, 112, 40, 255)
    brass_hi = (232, 192, 88, 255)

    px = make_rgba(W, H, trans)
    for y in range(H):
        for x in range(W):
            # Solid top & bottom rails (100% opaque for structural beams & UV-sliced posts)
            if y in (0, 31):
                px[y][x] = iron_out
            elif y in (1, 29):
                px[y][x] = iron_hi if ((x + y) & 3) == 0 else iron_mid
            elif y in (2, 28):
                px[y][x] = iron_dk
            elif y in (3, 30):
                px[y][x] = iron_out
            else:
                # Ornate lattice interior (y = 4..27)
                dx = x - 15.5
                dy = y - 15.5
                r = math.hypot(dx, dy)
                md = abs(dx) + abs(dy)

                # Outer vertical framing stile bars & central baluster
                in_frame = x in (0, 1, 30, 31)
                in_pillar = x in (15, 16) and (y < 9 or y > 22)
                # Diagonal diamond lattice crossbars
                in_diag = abs(abs(dx) - abs(dy)) < 1.35 and md < 16.5
                # Central circular wrought-iron scroll ring
                in_ring = 5.4 <= r <= 7.4
                # Upper & lower C-scrolls flanking the medallion
                l_scroll = 3.2 <= math.hypot(x - 6.5, y - 15.5) <= 4.6
                r_scroll = 3.2 <= math.hypot(x - 24.5, y - 15.5) <= 4.6
                # Central brass rosette boss
                in_boss = r <= 2.3
                # Corner brass studs
                in_stud = (abs(dx) >= 11.5 and abs(dy) >= 8.5 and abs(abs(dx) - 12.5) < 1.3 and abs(abs(dy) - 9.5) < 1.3)

                if in_boss:
                    px[y][x] = brass_hi if r < 1.2 else brass_dk
                elif in_stud:
                    px[y][x] = brass_hi if ((x + y) & 1) == 0 else brass_dk
                elif in_frame or in_pillar or in_ring or in_diag or l_scroll or r_scroll:
                    # Crisp specular edge on upper-left of ironwork
                    if x in (0, 31) or (in_ring and r > 6.8):
                        px[y][x] = iron_out
                    elif ((x + y) & 3) == 0:
                        px[y][x] = iron_hi
                    elif ((x + y) & 1) == 0:
                        px[y][x] = iron_mid
                    else:
                        px[y][x] = iron_dk

    # Add 1px dark outline around any opaque lattice pixel touching transparency
    out_px = [row[:] for row in px]
    for y in range(4, 28):
        for x in range(1, 31):
            if px[y][x][3] == 0:
                continue
            if any(px[y + oy][x + ox][3] == 0 for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1))):
                if px[y][x] not in (brass_hi, brass_dk):
                    out_px[y][x] = iron_out
    save_tex("hh_iron", out_px, c0=1)


def gen_hh_carpet() -> None:
    """32x32 rich crimson-and-gold European mosaic cobblestone promenade runner."""
    W, H = 32, 32
    grout = (56, 24, 32, 255)
    crim_dk = (112, 32, 48, 255)
    crim_mid = (152, 40, 56, 255)
    crim_hi = (192, 64, 72, 255)
    gold_dk = (152, 112, 40, 255)
    gold_mid = (208, 168, 64, 255)
    gold_hi = (248, 216, 112, 255)
    stone_dk = (168, 152, 128, 255)
    stone_hi = (224, 208, 176, 255)
    crim_ramp = [crim_dk, crim_mid, crim_hi]

    px = make_rgba(W, H, crim_mid)
    for y in range(H):
        for x in range(W):
            # Left & right carved limestone + gilded mosaic border strips
            if x in (0, 31):
                px[y][x] = grout
            elif x in (1, 30):
                px[y][x] = stone_hi if (y % 4 != 0) else stone_dk
            elif x in (2, 29):
                px[y][x] = grout
            elif x in (3, 4, 27, 28):
                # Alternating gold Greek-key / mosaic curb cubes
                block = ((y // 4) + (x & 1)) & 1
                if y % 4 == 0:
                    px[y][x] = gold_dk
                else:
                    px[y][x] = gold_hi if block else gold_mid
            elif x in (5, 26):
                px[y][x] = grout
            else:
                # Inner mosaic cobblestone carpet (x = 6..25)
                dx = abs(x - 15.5)
                dy = abs(y - 15.5)
                md = dx + dy
                # Subtle cobblestone mosaic tile grid (4x4 tesserae)
                is_seam = (x % 4 == 0) or (y % 4 == 0)

                # Central gilded diamond emblem & corner quatrefoil accents
                if abs(md - 6.5) < 1.1:
                    px[y][x] = gold_hi if ((x + y) & 1) == 0 else gold_mid
                elif abs(md - 8.0) < 0.8:
                    px[y][x] = grout
                elif md < 3.2:
                    px[y][x] = stone_hi if md < 1.6 else gold_hi
                elif (y in (0, 31)) and (x % 4 in (1, 2)):
                    px[y][x] = gold_dk
                else:
                    # Bayer-dithered rich crimson mosaic stones
                    t = 0.72 - (md / 24.0) * 0.45
                    c = bayer_pick(x, y, t, crim_ramp)
                    if is_seam and md > 7.5:
                        px[y][x] = crim_dk if c != crim_dk else grout
                    else:
                        px[y][x] = c
    save_tex("hh_carpet", px, c0=0)


def gen_hh_flower() -> None:
    """32x32 lush blooming rose, lavender & marigold floral pergola vines on deep foliage."""
    W, H = 32, 32
    out = (24, 48, 32, 255)
    leaf_dk = (32, 80, 48, 255)
    leaf_mid = (56, 128, 64, 255)
    leaf_hi = (96, 168, 80, 255)
    rose_dk = (168, 32, 64, 255)
    rose_hi = (240, 104, 136, 255)
    lav_dk = (112, 72, 168, 255)
    lav_hi = (192, 152, 240, 255)
    gold_dk = (216, 136, 32, 255)
    gold_hi = (248, 216, 80, 255)
    cream = (248, 240, 216, 255)
    leaf_ramp = [out, leaf_dk, leaf_mid, leaf_hi]

    px = make_rgba(W, H, leaf_mid)
    # 1. Lush Bayer-dithered vine foliage backdrop
    for y in range(H):
        for x in range(W):
            wave = 0.5 + 0.35 * math.sin(x * 0.45 + y * 0.25) * math.cos(y * 0.4 - x * 0.15)
            # Dark vine stem outlines curving across the tile
            vine = abs(((x + int(3.0 * math.sin(y * 0.35))) % 11) - 5) == 0
            if vine:
                px[y][x] = out
            else:
                px[y][x] = bayer_pick(x, y, wave, leaf_ramp)

    # 2. Paint crisp outlined pixel-art blossom clusters (roses, lavender, marigolds)
    blossoms = [
        # (cx, cy, radius, dark, light, core)
        (6, 6, 3.1, rose_dk, rose_hi, cream),
        (22, 7, 3.0, gold_dk, gold_hi, cream),
        (14, 14, 3.2, lav_dk, lav_hi, cream),
        (27, 17, 2.8, rose_dk, rose_hi, cream),
        (5, 21, 2.9, gold_dk, gold_hi, cream),
        (19, 25, 3.1, rose_dk, rose_hi, cream),
        (9, 28, 2.6, lav_dk, lav_hi, cream),
        (28, 28, 2.5, gold_dk, gold_hi, cream),
        (14, 3, 2.4, lav_dk, lav_hi, cream),
    ]
    for cx, cy, rad, cdk, chi, core in blossoms:
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x = (cx + dx) % W
                y = (cy + dy) % H
                d = math.hypot(dx, dy)
                if d <= rad + 0.9:
                    if d > rad:
                        px[y][x] = out
                    elif d < 1.05:
                        px[y][x] = core
                    elif (dx + dy) < 0.5:
                        px[y][x] = chi
                    else:
                        px[y][x] = cdk
    save_tex("hh_flower", px, c0=0)


def gen_hh_banner() -> None:
    """32x32 royal Hearthome Contest Hall festival pennant (deep rose-violet & gold ribbon crest)."""
    W, H = 32, 32
    out = (48, 16, 40, 255)
    plum_dk = (88, 24, 72, 255)
    plum_mid = (136, 40, 104, 255)
    plum_hi = (176, 64, 136, 255)
    gold_dk = (152, 104, 32, 255)
    gold_mid = (216, 168, 56, 255)
    gold_hi = (248, 224, 112, 255)
    ivory = (248, 240, 224, 255)
    velvet_ramp = [plum_dk, plum_mid, plum_hi]

    px = make_rgba(W, H, plum_mid)
    for y in range(H):
        for x in range(W):
            # Ornate gold pennant frame & tassel hem
            if x in (0, 31) or y in (0, 31):
                px[y][x] = out
            elif x in (1, 2, 29, 30) or y in (1, 2, 29, 30):
                px[y][x] = gold_hi if (x in (1, 29) or y in (1, 29)) else gold_mid
            elif x in (3, 28) or y in (3, 28):
                px[y][x] = gold_dk
            elif y in (26, 27):
                # Decorative bottom gold fringe
                px[y][x] = gold_hi if (x & 1) == 0 else plum_dk
            else:
                # Draped velvet vertical fold shading via Bayer dithering
                fold = 0.55 + 0.35 * math.sin((x - 4) * 0.55)
                px[y][x] = bayer_pick(x, y, fold, velvet_ramp)

                # Central Hearthome Contest Ribbon Star Crest
                dx = abs(x - 15.5)
                dy = abs(y - 14.5)
                star = (dx + dy) * 0.65 + min(dx, dy) * 1.15
                if star < 3.0:
                    px[y][x] = ivory if star < 1.5 else gold_hi
                elif star < 6.4:
                    px[y][x] = gold_hi if ((x + y) & 1) == 0 else gold_mid
                elif star < 7.6:
                    px[y][x] = out
                # Ribbon tails beneath the star crest
                elif 18 <= y <= 24 and abs(dx - (y - 17) * 0.65) < 1.6:
                    px[y][x] = gold_mid if (x & 1) else gold_hi
                elif 18 <= y <= 24 and abs(dx - (y - 17) * 0.65) < 2.5:
                    px[y][x] = out
    save_tex("hh_banner", px, c0=0)


def gen_hh_lantern() -> None:
    """32x32 warm amber brass European globe streetlamp glow (emissive)."""
    W, H = 32, 32
    iron_dk = (32, 24, 24, 255)
    brass_dk = (120, 80, 32, 255)
    brass_hi = (192, 144, 56, 255)
    amber_dk = (208, 112, 32, 255)
    amber_mid = (240, 168, 56, 255)
    gold = (248, 216, 112, 255)
    core = (255, 248, 208, 255)
    glow_ramp = [amber_dk, amber_mid, gold, core]

    px = make_rgba(W, H, gold)
    for y in range(H):
        for x in range(W):
            # Ornate brass lantern cap/base + vertical corner ribs
            if y in (0, 1, 30, 31) or x in (0, 1, 30, 31):
                px[y][x] = iron_dk
            elif y in (2, 3, 28, 29) or x in (2, 29):
                px[y][x] = brass_hi if ((x + y) & 1) == 0 else brass_dk
            elif x in (15, 16) and (y < 7 or y > 24):
                px[y][x] = brass_dk
            else:
                # Radial warm lantern globe gradient with Bayer dithering
                d = math.hypot((x - 15.5) / 13.5, (y - 15.5) / 13.5)
                t = max(0.0, min(1.0, 1.05 - d * 0.95))
                px[y][x] = bayer_pick(x, y, t, glow_ramp)
    save_tex("hh_lantern", px, c0=0)


def gen_hh_cypress() -> None:
    """32x32 tall Mediterranean/European parkland cypress spire foliage (deep emerald & olive)."""
    W, H = 32, 32
    out = (16, 40, 32, 255)
    pine_dk = (24, 64, 48, 255)
    pine_mid = (40, 96, 64, 255)
    pine_hi = (72, 136, 72, 255)
    olive_hi = (112, 168, 88, 255)
    ramp = [out, pine_dk, pine_mid, pine_hi, olive_hi]

    px = make_rgba(W, H, pine_mid)
    for y in range(H):
        for x in range(W):
            # Layered upward-feathered cypress foliage tufts
            col = (x + (y // 6) * 3) % 8
            row = y % 6
            tuft = 0.55 - (row / 6.0) * 0.40 + (0.28 if col in (2, 3, 4) else -0.18)
            # Top-lit sunlit crown gradient
            sun = 0.22 * (1.0 - y / 31.0)
            if row == 5 and col in (0, 1, 6, 7):
                px[y][x] = out
            else:
                px[y][x] = bayer_pick(x, y, tuft + sun, ramp)
    save_tex("hh_cypress", px, c0=0)


def patch_texset(write: bool = False) -> None:
    raw = subprocess.check_output(
        ["git", "show", "main:res/field/mapmodels/texture_sets/map_texture_set_009.nsbtx"],
        cwd=str(ROOT),
    )
    parsed = nsbtx.parse(raw)
    textures = [t for t in parsed["textures"] if not t["name"].startswith("hh_")]
    palettes = [p for p in parsed["palettes"] if not p["name"].startswith("hh_")]

    new_texs, new_pals = nsbtx.load_texture_dir(str(TEX_DIR))
    textures.extend(new_texs)
    palettes.extend(new_pals)

    built = nsbtx.build(textures, palettes, pal_flag=parsed["header"]["pal_flag"])
    check = nsbtx.parse(built)
    vram_t, vram_p = nsbtx.vram_usage(check)
    total_vram = vram_t + vram_p

    # Verify all new textures round-tripped cleanly and VRAM is safely under budget
    got_names = {t["name"] for t in check["textures"]}
    for t in new_texs:
        assert t["name"] in got_names, f"missing texture after round-trip: {t['name']}"
    assert total_vram < VRAM_LIMIT_BYTES, (
        f"map_texture_set_009 VRAM {total_vram} exceeds limit {VRAM_LIMIT_BYTES}"
    )

    print(
        f"map_texture_set_009: {len(textures)} textures (+{len(new_texs)} hh_*), "
        f"{len(palettes)} palettes, VRAM={vram_t} + {vram_p} = {total_vram} bytes "
        f"({total_vram / 1024:.2f} KB < 76 KB)"
    )
    if write:
        TEXSET_PATH.write_bytes(built)
        print(f"wrote {TEXSET_PATH.relative_to(ROOT)} ({len(built)} bytes)")
    else:
        print("dry-run OK (pass --write to update map_texture_set_009.nsbtx)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true", help="Write patched map_texture_set_009.nsbtx to res/")
    args = ap.parse_args()

    gen_hh_sandstone()
    gen_hh_iron()
    gen_hh_carpet()
    gen_hh_flower()
    gen_hh_banner()
    gen_hh_lantern()
    gen_hh_cypress()
    patch_texset(write=args.write)


if __name__ == "__main__":
    main()
