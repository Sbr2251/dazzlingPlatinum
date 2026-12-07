#!/usr/bin/env python3
"""Generate crisp Gen 4/5 Terraced Quarry & Meteor Shrine pixel-art textures
for Veilstone City and append them idempotently into
res/field/mapmodels/texture_sets/map_texture_set_011.nsbtx.

Always seeds from `git show main:res/field/mapmodels/texture_sets/map_texture_set_011.nsbtx`
and preserves 100% of stock and existing main textures/palettes (including
`vs_shide` and existing `vs_*` palettes used by stock/main map_data_080).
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
TEXSET_PATH = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_011.nsbtx"

NEW_TEX_NAMES = {
    "vs_basalt",
    "vs_steel",
    "vs_neon",
    "vs_starstone",
    "vs_mega_glow",
    "vs_lamp",
}
NEW_PAL_NAMES = {f"{name}_pl" for name in NEW_TEX_NAMES}

MAX_VRAM_BYTES = 76 * 1024  # 77,824 B safety ceiling

# Classic 4x4 ordered Bayer matrix (values 0..15) for authentic DS pixel-art dithering
BAYER4 = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)


def bgr555_rgb(r: int, g: int, b: int) -> tuple[int, int, int]:
    return (r >> 3 << 3, g >> 3 << 3, b >> 3 << 3)


def dither_pick(palette: list[tuple[int, int, int, int]], t: float, x: int, y: int) -> tuple[int, int, int, int]:
    """Select from an ordered color ramp using 4x4 Bayer ordered dithering."""
    t = max(0.0, min(1.0, t))
    n = len(palette) - 1
    scaled = t * n
    idx = int(scaled)
    if idx >= n:
        return palette[n]
    frac = scaled - idx
    threshold = (BAYER4[y & 3][x & 3] + 0.5) / 16.0
    return palette[idx + 1] if frac > threshold else palette[idx]


def make_rgba(w: int, h: int, fill: tuple[int, int, int, int] = (0, 0, 0, 255)):
    return [[fill for _ in range(w)] for _ in range(h)]


def save_tex(
    name: str,
    pixels: list[list[tuple[int, int, int, int]]],
    fmt: str = "pltt16",
    c0: int = 0,
) -> None:
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    snapped = []
    unique_colors = set()
    for row in pixels:
        srow = []
        for r, g, b, a in row:
            if c0 and a < 128:
                col = (0, 0, 0, 0)
            else:
                sr, sg, sb = bgr555_rgb(r, g, b)
                col = (sr, sg, sb, 255)
            unique_colors.add(col)
            srow.append(col)
        snapped.append(srow)
    assert len(unique_colors) <= 16, f"{name} has {len(unique_colors)} colors (max 16 for pltt16)"
    lv_png.write_rgba(str(TEX_DIR / f"{name}.png"), len(snapped[0]), len(snapped), snapped)
    (TEX_DIR / f"{name}.json").write_text(json.dumps({"format": fmt, "c0": c0}) + "\n")


def gen_vs_basalt() -> None:
    """32x32 dark carved volcanic quarry stone & stepped retaining wall ashlar masonry."""
    W, H = 32, 32
    outline = (32, 32, 48, 255)
    sh_deep = (48, 48, 64, 255)
    sh = (64, 64, 88, 255)
    mid = (80, 80, 104, 255)
    hi = (104, 104, 128, 255)
    bevel = (128, 128, 152, 255)
    fleck = (88, 72, 120, 255)  # subtle volcanic amethyst/basalt mineral grain
    ramp = [sh_deep, sh, mid, hi]

    px = make_rgba(W, H, mid)
    for y in range(H):
        course = y // 16
        ly = y % 16
        # Stagger running-bond ashlar blocks by 8 px on alternate courses
        shift = 8 if course == 1 else 0
        for x in range(W):
            lx = (x + shift) % 16
            if ly == 0 or lx == 0:
                px[y][x] = outline
            elif ly == 1 or lx == 1:
                px[y][x] = bevel if (ly == 1 and lx > 1) else hi
            elif ly == 15 or lx == 15:
                px[y][x] = sh_deep
            elif ly == 14:
                px[y][x] = sh
            else:
                # Bayer-dithered carved quarry stone gradient with subtle chiseled strata
                grad = 1.0 - (ly - 2) / 13.0
                wave = 0.14 if ((x * 5 + y * 3) % 11) < 3 else -0.08
                t = max(0.0, min(1.0, 0.25 + 0.55 * grad + wave))
                col = dither_pick(ramp, t, x, y)
                # Occasional volcanic mineral glint & chisel notch
                if (x * 13 + y * 29) % 37 == 0:
                    col = fleck
                elif (x * 7 + y * 19) % 41 == 0:
                    col = sh_deep
                px[y][x] = col
    save_tex("vs_basalt", px)


def gen_vs_steel() -> None:
    """32x32 weathered industrial gunmetal girder & terrace guardrail plating."""
    W, H = 32, 32
    outline = (24, 32, 40, 255)
    dk = (48, 56, 72, 255)
    mid = (72, 88, 104, 255)
    lt = (104, 120, 136, 255)
    hi = (144, 160, 176, 255)
    glint = (192, 208, 224, 255)
    amber_dk = (144, 96, 32, 255)
    amber_hi = (208, 152, 56, 255)
    ramp = [dk, mid, lt, hi]

    px = make_rgba(W, H, mid)
    for y in range(H):
        for x in range(W):
            tx, ty = x % 16, y % 16
            # Dark structural seam & flange edges
            if tx == 0 or ty == 0 or ty == 15:
                px[y][x] = outline
            elif ty == 1:
                px[y][x] = glint if tx in (2, 3, 12, 13) else hi
            elif ty == 2:
                px[y][x] = lt
            elif ty == 14:
                px[y][x] = dk
            elif tx == 1:
                px[y][x] = hi
            elif tx == 15:
                px[y][x] = dk
            elif ty in (7, 8):
                # Subtle industrial hazard / weathered safety rib along center web
                px[y][x] = amber_hi if ((x + y) & 3) < 2 else amber_dk
            elif ty in (6, 9):
                px[y][x] = outline
            else:
                # Brushed vertical steel gradient with Bayer dithering
                grad = 1.0 - abs(ty - 7.5) / 7.5
                t = 0.20 + 0.65 * (1.0 - grad) + (0.08 if (tx & 1) == 0 else -0.06)
                px[y][x] = dither_pick(ramp, t, x, y)
            # Corner rivets inside each 16x16 steel plate
            if (tx in (3, 12)) and (ty in (3, 12)):
                px[y][x] = glint
            elif (tx in (4, 13)) and (ty in (4, 13)):
                px[y][x] = outline
    save_tex("vs_steel", px)


def gen_vs_neon() -> None:
    """32x32 vibrant magenta-gold Gen 5 commercial neon strip (emissive)."""
    W, H = 32, 32
    frame = (24, 16, 40, 255)
    frame_hi = (56, 40, 80, 255)
    # Hot magenta / rose neon ramp
    mag_dk = (144, 24, 112, 255)
    mag_mid = (216, 48, 160, 255)
    mag_hi = (248, 120, 208, 255)
    mag_core = (255, 208, 240, 255)
    # Electric commercial gold neon ramp
    gold_dk = (168, 88, 16, 255)
    gold_mid = (232, 160, 32, 255)
    gold_hi = (248, 216, 96, 255)
    gold_core = (255, 248, 192, 255)
    # Crisp cyan micro-spark accents
    cyan = (96, 224, 248, 255)

    mag_ramp = [mag_dk, mag_mid, mag_hi, mag_core]
    gold_ramp = [gold_dk, gold_mid, gold_hi, gold_core]

    px = make_rgba(W, H, frame)
    for y in range(H):
        for x in range(W):
            # Dark outer sign housing + center divider
            if y in (0, 1, 15, 16, 30, 31) or x in (0, 31):
                px[y][x] = frame
            elif y in (2, 14, 17, 29) or x in (1, 30):
                px[y][x] = frame_hi
            elif y < 15:
                # Upper hot-magenta neon tube band with pixel diamond motif
                dy = abs(y - 8.0) / 5.5
                pulse = 1.0 - dy
                lx = x % 16
                d = abs(lx - 7.5) + abs(y - 8.0)
                if d < 2.2:
                    px[y][x] = gold_core
                elif d < 3.6:
                    px[y][x] = cyan
                else:
                    px[y][x] = dither_pick(mag_ramp, pulse, x, y)
            else:
                # Lower warm gold neon tube band with chevron rhythm
                dy = abs(y - 23.0) / 5.5
                pulse = 1.0 - dy
                if ((x + y) % 8 == 0) and 20 <= y <= 26:
                    px[y][x] = mag_hi
                else:
                    px[y][x] = dither_pick(gold_ramp, pulse, x, y)
    save_tex("vs_neon", px)


def gen_vs_starstone() -> None:
    """32x32 deep cosmic indigo shrine paving inlaid with faint golden star-dust lines."""
    W, H = 32, 32
    outline = (24, 24, 48, 255)
    ind_dk = (32, 32, 64, 255)
    ind_mid = (48, 48, 88, 255)
    ind_lt = (64, 64, 112, 255)
    ind_hi = (88, 88, 136, 255)
    gold_dk = (144, 112, 48, 255)
    gold_mid = (208, 168, 72, 255)
    gold_hi = (248, 224, 128, 255)
    star_core = (248, 248, 224, 255)
    ramp = [ind_dk, ind_mid, ind_lt, ind_hi]

    px = make_rgba(W, H, ind_mid)
    for y in range(H):
        for x in range(W):
            if x == 0 or y == 0 or x == 31 or y == 31:
                px[y][x] = outline
            elif x == 1 or y == 1:
                px[y][x] = ind_hi
            elif x == 30 or y == 30:
                px[y][x] = ind_dk
            else:
                # Subtle radial Bayer-dithered cosmic slate stone
                dx = (x - 15.5) / 15.5
                dy = (y - 15.5) / 15.5
                dist = (dx * dx + dy * dy) ** 0.5
                grain = 0.12 if ((x * 11 + y * 17) % 13) < 3 else -0.06
                t = max(0.0, min(1.0, 0.72 - 0.45 * dist + grain))
                px[y][x] = dither_pick(ramp, t, x, y)

            # Recessed golden star-dust border inlay (at inset 3)
            if (x in (3, 28) and 3 <= y <= 28) or (y in (3, 28) and 3 <= x <= 28):
                px[y][x] = gold_mid if ((x + y) & 1) == 0 else gold_dk
            # Corner star-dust diamond nodes
            if (x in (4, 27)) and (y in (4, 27)):
                px[y][x] = gold_hi

            # Faint diagonal star-dust compass lines + 4-point central Fallen Star sigil
            ax = abs(x - 15.5)
            ay = abs(y - 15.5)
            if abs(ax - ay) < 0.6 and 5.5 <= ax <= 11.5:
                px[y][x] = gold_dk if ((x + y) & 1) else gold_mid
            if (ax < 1.0 and ay <= 7.5) or (ay < 1.0 and ax <= 7.5):
                px[y][x] = gold_hi if max(ax, ay) < 3.5 else gold_mid
            if ax + ay < 3.2:
                px[y][x] = star_core if (ax + ay) < 1.5 else gold_hi
    save_tex("vs_starstone", px)


def gen_vs_mega_glow() -> None:
    """32x32 iridescent prismatic cyan-rose-gold Key Stone / Mega Starlight crystal energy (emissive)."""
    W, H = 32, 32
    edge_dk = (40, 24, 72, 255)
    cyan_dk = (48, 160, 216, 255)
    cyan_hi = (128, 232, 255, 255)
    violet = (144, 96, 224, 255)
    rose_dk = (208, 72, 168, 255)
    rose_hi = (248, 144, 216, 255)
    gold_mid = (248, 200, 96, 255)
    gold_hi = (255, 240, 176, 255)
    white = (255, 255, 248, 255)

    # Smooth iridescent Key Stone spectrum ramp (10 colors total, <= 16)
    prism = [cyan_dk, cyan_hi, violet, rose_dk, rose_hi, gold_mid, gold_hi, white]

    px = make_rgba(W, H, cyan_hi)
    for y in range(H):
        for x in range(W):
            if x in (0, 31) or y in (0, 31):
                px[y][x] = edge_dk
                continue
            dx = abs(x - 15.5)
            dy = abs(y - 15.5)
            diamond = (dx + dy) / 22.0
            # Diagonal prismatic wave shifts hue across facets (cyan -> rose -> gold -> white core)
            diag = ((x * 0.85 + y * 0.55) % 24.0) / 24.0
            core_boost = max(0.0, 1.0 - diamond * 1.15)
            if diamond < 0.22:
                px[y][x] = white
            elif diamond < 0.36:
                px[y][x] = dither_pick([gold_mid, gold_hi, white], 1.0 - (diamond - 0.22) / 0.14, x, y)
            else:
                # Faceted prismatic crystal band
                t = max(0.0, min(1.0, 0.15 + 0.65 * diag + 0.30 * core_boost))
                col = dither_pick(prism[:-1], t, x, y)
                # Crisp crystalline facet edge lines
                if abs(dx - dy) < 0.7 and dx > 4.0:
                    col = white if ((x + y) & 1) == 0 else gold_hi
                elif x in (1, 30) or y in (1, 30):
                    col = cyan_dk
                px[y][x] = col
    save_tex("vs_mega_glow", px)


def gen_vs_lamp() -> None:
    """32x32 warm industrial sodium streetlamp glow inside dark gunmetal cage (emissive)."""
    W, H = 32, 32
    cage_dk = (32, 32, 40, 255)
    cage_hi = (72, 72, 88, 255)
    amb_dk = (184, 88, 16, 255)
    amb_mid = (232, 144, 32, 255)
    sod_hi = (248, 192, 72, 255)
    cream = (255, 232, 144, 255)
    core = (255, 248, 208, 255)
    ramp = [amb_dk, amb_mid, sod_hi, cream, core]

    px = make_rgba(W, H, sod_hi)
    for y in range(H):
        for x in range(W):
            # Heavy dark industrial lantern cage frame + center mullion + louver bars
            if x in (0, 1, 30, 31) or y in (0, 1, 30, 31):
                px[y][x] = cage_dk
            elif x in (2, 29) or y in (2, 29):
                px[y][x] = cage_hi
            elif x in (15, 16) or y in (10, 21):
                px[y][x] = cage_dk if (x == 15 or y in (10, 21)) else cage_hi
            else:
                dx = abs(x - 15.5) / 13.0
                dy = abs(y - 15.5) / 13.0
                dist = (dx * dx + dy * dy) ** 0.5
                t = max(0.0, min(1.0, 1.08 - 0.92 * dist))
                px[y][x] = dither_pick(ramp, t, x, y)
    save_tex("vs_lamp", px)


def patch_texset(write: bool = True) -> dict:
    raw = subprocess.check_output(
        ["git", "show", "main:res/field/mapmodels/texture_sets/map_texture_set_011.nsbtx"],
        cwd=str(ROOT),
    )
    parsed = nsbtx.parse(raw)
    orig_tex_count = len(parsed["textures"])
    orig_pal_count = len(parsed["palettes"])

    # Only replace our 6 exact new names; preserve ALL stock and existing main vs_* textures/palettes!
    textures = [t for t in parsed["textures"] if t["name"] not in NEW_TEX_NAMES]
    palettes = [p for p in parsed["palettes"] if p["name"] not in NEW_PAL_NAMES]

    new_texs, new_pals = nsbtx.load_texture_dir(str(TEX_DIR))
    new_texs = [t for t in new_texs if t["name"] in NEW_TEX_NAMES]
    new_pals = [p for p in new_pals if p["name"] in NEW_PAL_NAMES]
    assert len(new_texs) == len(NEW_TEX_NAMES), f"Expected {len(NEW_TEX_NAMES)} textures, got {len(new_texs)}"
    assert len(new_pals) == len(NEW_PAL_NAMES), f"Expected {len(NEW_PAL_NAMES)} palettes, got {len(new_pals)}"

    textures.extend(new_texs)
    palettes.extend(new_pals)

    built = nsbtx.build(textures, palettes, pal_flag=parsed["header"]["pal_flag"])
    check = nsbtx.parse(built)
    vram_t, vram_p = nsbtx.vram_usage(check)
    total_vram = vram_t + vram_p
    assert total_vram < MAX_VRAM_BYTES, f"VRAM {total_vram}B exceeds {MAX_VRAM_BYTES}B limit!"

    # Verify zero stock/main textures or palettes were dropped
    check_tex_names = {t["name"] for t in check["textures"]}
    check_pal_names = {p["name"] for p in check["palettes"]}
    for t in parsed["textures"]:
        assert t["name"] in check_tex_names, f"Lost existing texture {t['name']}!"
    for p in parsed["palettes"]:
        assert p["name"] in check_pal_names, f"Lost existing palette {p['name']}!"
    for name in NEW_TEX_NAMES:
        assert name in check_tex_names, f"Missing new texture {name}!"
        assert f"{name}_pl" in check_pal_names, f"Missing new palette {name}_pl!"

    print(
        f"map_texture_set_011: {len(textures)} textures ({orig_tex_count} stock + {len(new_texs)} new vs_*), "
        f"{len(palettes)} palettes ({orig_pal_count} stock + {len(new_pals)} new), "
        f"VRAM={vram_t} + {vram_p} = {total_vram} bytes ({total_vram / 1024:.2f} KB < 76 KB), "
        f"file={len(built)} bytes"
    )
    if write:
        TEXSET_PATH.write_bytes(built)
        print(f"wrote {TEXSET_PATH.relative_to(ROOT)}")
    return {
        "textures": len(textures),
        "palettes": len(palettes),
        "vram_tex": vram_t,
        "vram_pal": vram_p,
        "vram_total": total_vram,
        "file_bytes": len(built),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Veilstone City Gen 5 texture kit")
    parser.add_argument("--write", action="store_true", help="Write patched map_texture_set_011.nsbtx")
    parser.add_argument("--dry-run", action="store_true", help="Build and validate without writing nsbtx")
    args = parser.parse_args()
    write = True if args.write or not args.dry_run else False

    gen_vs_basalt()
    gen_vs_steel()
    gen_vs_neon()
    gen_vs_starstone()
    gen_vs_mega_glow()
    gen_vs_lamp()
    patch_texset(write=write)


if __name__ == "__main__":
    main()
