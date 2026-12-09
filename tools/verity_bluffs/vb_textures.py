#!/usr/bin/env python3
"""Dual-Layer Texture Builder for Verity Bluffs (Canalave North -> Floaroma West).

Appends 4 dedicated `vb_*` textures (32x32 pltt16, fmt=3, c0=0, palette `<name>_pl`)
to `res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx`, seeded cleanly from
git `1f7a8cc00c:res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx` so all
96 existing stock + r202/jb textures and 98 palettes are preserved byte-for-byte.

Also writes 4x HD (128x128 RGBA) TexturePack PNGs to
`tools/texpack/demo/TexturePack/<16-hex-fnv64>.png`.

Usage:
  /home/sreddy9/.venvs/desmume39/bin/python tools/verity_bluffs/vb_textures.py
  /home/sreddy9/.venvs/desmume39/bin/python tools/verity_bluffs/vb_textures.py --dry-run
"""
from __future__ import annotations

import argparse
import math
import os
import random
import struct
import subprocess
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "lake_verity"))
sys.path.insert(0, os.path.join(ROOT, "tools", "iridium"))
sys.path.insert(0, os.path.join(ROOT, "tools", "route_202"))

import nsbtx  # noqa: E402
import port_textures as pt  # noqa: E402
from r202_textures import (  # noqa: E402
    GX_TEXFMT_PLTT16,
    NAME_MAX,
    VRAM_CEILING,
    hex_rgb,
    pil_to_pltt16_image,
    texpack_hash,
)

BASE_REV = "1f7a8cc00c"
SET_REL = "res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx"
TEXPACK_DIR_REL = "tools/texpack/demo/TexturePack"


def make_waterfall_tex() -> Image.Image:
    """32x32 sunlit Gen 5 cascading waterfall with bright foam streaks."""
    im = Image.new("RGBA", (32, 32))
    px = im.load()
    rng = random.Random(21801)
    for y in range(32):
        for x in range(32):
            # Vertical water ribbons
            band = (x % 8)
            wave = math.sin((y * 0.45) + (x * 0.6))
            if band in (0, 4) and (y + x) % 5 != 0:
                col = hex_rgb("#E8FCFF")
            elif band in (1, 5):
                col = hex_rgb("#9EE8FF") if wave > 0 else hex_rgb("#6CD4F8")
            elif band in (2, 6):
                col = hex_rgb("#48B8EC") if rng.random() > 0.25 else hex_rgb("#8AE0FC")
            else:
                col = hex_rgb("#2C94D4") if wave < 0.3 else hex_rgb("#48B8EC")
            # Horizontal foam flecks near top/bottom
            if (y in (1, 2, 16, 17) and (x + y) % 3 == 0) or (x in (3, 19) and y % 4 == 0):
                col = hex_rgb("#F4FEFF")
            px[x, y] = (*col, 255)
    return im


def make_cliff_tex() -> Image.Image:
    """32x32 warm sunlit coastal sandstone/limestone cliff strata."""
    im = Image.new("RGBA", (32, 32))
    px = im.load()
    rng = random.Random(21802)
    for y in range(32):
        strata = y // 8
        ly = y % 8
        for x in range(32):
            jx = (x + strata * 5) % 16
            if ly == 0:
                # Top sunlit ledge highlight
                col = hex_rgb("#D8C49E") if jx % 4 != 0 else hex_rgb("#C4AC82")
            elif ly == 7:
                # Subtle strata shadow crevice
                col = hex_rgb("#7A6448")
            elif jx == 0 and ly in (2, 3, 4, 5):
                # Vertical rock crack
                col = hex_rgb("#887052")
            else:
                v = rng.randint(-1, 1)
                if strata % 2 == 0:
                    col = hex_rgb("#B89E74") if v >= 0 else hex_rgb("#A68C64")
                else:
                    col = hex_rgb("#AE946C") if v >= 0 else hex_rgb("#9C825C")
            px[x, y] = (*col, 255)
    return im


def make_cabin_wall_tex() -> Image.Image:
    """32x32 cozy wayside timber & warm cream plaster cottage wall."""
    im = Image.new("RGBA", (32, 32))
    px = im.load()
    for y in range(32):
        for x in range(32):
            # Timber corner posts & horizontal beams
            if x < 3 or x >= 29 or y < 3 or y >= 29 or y in (15, 16):
                col = hex_rgb("#6E4222") if (x in (0, 31) or y in (0, 31)) else hex_rgb("#8E5830")
            # Warm glowing cottage window in center (x=10..21, y=7..14)
            elif 10 <= x <= 21 and 7 <= y <= 14:
                if x in (10, 21, 15, 16) or y in (7, 14, 10, 11):
                    col = hex_rgb("#5A3418")
                else:
                    col = hex_rgb("#FFE898") if (x + y) % 3 != 0 else hex_rgb("#FFF6C8")
            else:
                # Cream-beige plaster with subtle horizontal wood siding at bottom
                if y >= 17:
                    col = hex_rgb("#C8A880") if y % 4 == 0 else hex_rgb("#DFC4A0")
                else:
                    col = hex_rgb("#F4E8D2") if (x + y) % 7 != 0 else hex_rgb("#E8D8BE")
            px[x, y] = (*col, 255)
    return im


def make_cabin_roof_tex() -> Image.Image:
    """32x32 warm terracotta/cedar shingle cottage roof."""
    im = Image.new("RGBA", (32, 32))
    px = im.load()
    rng = random.Random(21804)
    for y in range(32):
        row = y // 8
        ly = y % 8
        for x in range(32):
            sx = (x + row * 4) % 8
            if ly == 7:
                col = hex_rgb("#6C2C1C")
            elif ly == 0:
                col = hex_rgb("#D8724C")
            elif sx == 0:
                col = hex_rgb("#7C3422")
            else:
                col = hex_rgb("#B85436") if rng.random() > 0.35 else hex_rgb("#A4462C")
            px[x, y] = (*col, 255)
    return im


def build_textures() -> list[tuple[str, int, int, int, Image.Image, Image.Image]]:
    specs_1x = [
        ("vb_waterfall",  make_waterfall_tex()),
        ("vb_cliff",      make_cliff_tex()),
        ("vb_cabin_wall", make_cabin_wall_tex()),
        ("vb_cabin_roof", make_cabin_roof_tex()),
    ]
    return [
        (name, 32, 32, 0, im_1x, pt.make_hd_4x(im_1x, 32, 32))
        for name, im_1x in specs_1x
    ]


def git_bytes(rev: str, rel: str) -> bytes:
    return subprocess.run(
        ["git", "-C", ROOT, "show", f"{rev}:{rel}"],
        check=True,
        capture_output=True,
    ).stdout


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Verity Bluffs Dual-Layer Texture Pack.")
    parser.add_argument("--dry-run", action="store_true", help="Run checks without writing files")
    args = parser.parse_args()

    specs = build_textures()
    base_bytes = git_bytes(BASE_REV, SET_REL)
    base = nsbtx.parse(base_bytes)
    stock_t = {t["name"]: t for t in base["textures"]}
    stock_p = {p["name"]: p for p in base["palettes"]}

    fails: list[str] = []
    new_textures: list[dict] = []
    new_palettes: list[dict] = []
    built_entries: list[dict] = []
    seen_names: set[str] = set()
    seen_hashes: set[str] = set()

    for name, w, h, c0, im_1x, im_4x in specs:
        pal_name = f"{name}_pl"
        if len(name) > NAME_MAX:
            fails.append(f"{name}: texture name exceeds {NAME_MAX} chars")
        if len(pal_name) > 16:
            fails.append(f"{name}: palette name '{pal_name}' exceeds 16 chars")
        if name in stock_t or name in seen_names:
            fails.append(f"{name}: texture name clash")
        if pal_name in stock_p or pal_name in seen_names:
            fails.append(f"{name}: palette name clash")
        seen_names.add(name)
        seen_names.add(pal_name)

        lv_img = pil_to_pltt16_image(im_1x, c0_transparent=(c0 == 1))
        t_dict, p_dict = nsbtx.encode_texture(name, lv_img, "pltt16", c0=c0)
        h_val = texpack_hash(t_dict["w"], t_dict["h"], GX_TEXFMT_PLTT16, t_dict["data"])
        h_hex = f"{h_val:016x}"
        if h_hex in seen_hashes:
            fails.append(f"{name}: duplicate hash {h_hex}")
        seen_hashes.add(h_hex)

        new_textures.append(t_dict)
        new_palettes.append(p_dict)
        built_entries.append({
            "name": name,
            "pal_name": pal_name,
            "w": w,
            "h": h,
            "c0": c0,
            "tex_bytes": len(t_dict["data"]),
            "pal_bytes": len(p_dict["colors"]) * 2,
            "hash_hex": h_hex,
            "hd_im": im_4x.convert("RGBA"),
        })

    for t in base["textures"]:
        t.pop("off", None)
    for p in base["palettes"]:
        p.pop("off", None)

    out_bytes = nsbtx.build(
        base["textures"] + new_textures,
        base["palettes"] + new_palettes,
        pal_flag=base["header"]["pal_flag"],
    )

    sb = nsbtx.parse(base_bytes)
    so = nsbtx.parse(out_bytes)
    ot = {t["name"]: t for t in so["textures"]}
    op = {p["name"]: p for p in so["palettes"]}

    for t in sb["textures"]:
        t2 = ot.get(t["name"])
        if not t2 or t2["data"] != t["data"] or (t2["fmt"], t2["w"], t2["h"], t2["c0"]) != (
            t["fmt"], t["w"], t["h"], t["c0"]
        ):
            fails.append(f"existing texture '{t['name']}' changed")
    for p in sb["palettes"]:
        p2 = op.get(p["name"])
        if not p2 or not p2["data"].startswith(p["data"]):
            fails.append(f"existing palette '{p['name']}' changed")

    vb = nsbtx.vram_usage(sb)
    vo = nsbtx.vram_usage(so)
    if sum(vo) > VRAM_CEILING:
        fails.append(f"total set 006 VRAM {sum(vo)} B exceeds {VRAM_CEILING} B")

    print(f"Seeded set 006 from {BASE_REV}:{SET_REL}")
    print(f"{'texture':14s} {'palette':16s} {'1x':6s} {'4x HD':7s} {'c0':>2s} {'texB':>5s} {'palB':>4s}  {'fnv64 hash':16s}")
    print("-" * 92)
    for e in built_entries:
        print(
            f"{e['name']:14s} {e['pal_name']:16s} {e['w']:2d}x{e['h']:<3d} "
            f"{e['w']*4:3d}x{e['h']*4:<3d} {e['c0']:2d} {e['tex_bytes']:5d} {e['pal_bytes']:4d}  "
            f"{e['hash_hex']}"
        )
    print("-" * 92)
    print(
        f"Textures: {len(sb['textures'])} existing + {len(specs)} vb = {len(so['textures'])} total | "
        f"VRAM: {sum(vb)} -> {sum(vo)} B (+{sum(vo) - sum(vb)} B, ceiling {VRAM_CEILING} B)"
    )

    if fails:
        print("CHECKS FAILED:")
        for f in fails:
            print("  -", f)
        sys.exit(1)

    if args.dry_run:
        print("Dry run complete.")
        return

    out_set_path = os.path.join(ROOT, SET_REL)
    with open(out_set_path, "wb") as f:
        f.write(out_bytes)
    print(f"Wrote {SET_REL} ({len(out_bytes)} bytes)")

    texpack_dir = os.path.join(ROOT, TEXPACK_DIR_REL)
    os.makedirs(texpack_dir, exist_ok=True)
    for e in built_entries:
        png_path = os.path.join(texpack_dir, f"{e['hash_hex']}.png")
        e["hd_im"].save(png_path, format="PNG", optimize=True)
    print(f"Wrote {len(built_entries)} 4x HD RGBA PNGs to {TEXPACK_DIR_REL}/")


if __name__ == "__main__":
    main()
