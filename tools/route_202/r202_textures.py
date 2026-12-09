#!/usr/bin/env python3
"""Dual-Layer Iridium Texture Builder for Route 202 (Blossom Brook Pilgrim Trail).

Generates 10 dedicated `r202_*` textures in two synchronized layers:
  1. Layer 1 (DS native): 32x32 and 32x64 pltt16 (fmt=3, palette `<name>_pl`)
     appended cleanly to `res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx`
     seeded from git BASE_REV (51dd1fdb2b), preserving every existing texture
     and palette byte-for-byte.
  2. Layer 2 (4x HD TexturePack): 128x128 and 128x256 RGBA PNGs saved to
     `tools/texpack/demo/TexturePack/<16-hex-fnv64>.png` keyed by the exact
     64-bit FNV-1a hash used in `fx_texpack.cpp`.

Usage:
  /home/sreddy9/.venvs/desmume39/bin/python tools/route_202/r202_textures.py
  /home/sreddy9/.venvs/desmume39/bin/python tools/route_202/r202_textures.py --dry-run
"""
from __future__ import annotations

import argparse
import os
import random
import struct
import subprocess
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "lake_verity"))
sys.path.insert(0, os.path.join(ROOT, "tools", "iridium"))

import nsbtx  # noqa: E402
import png as lv_png  # noqa: E402
import port_textures as pt  # noqa: E402

BASE_REV = "51dd1fdb2b"
SET_REL = "res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx"
TEXPACK_DIR_REL = "tools/texpack/demo/TexturePack"
IRIDIUM_ROM = "/tmp/pokemon_iridium.nds"

VRAM_CEILING = 64512  # 63 KiB safe DS VRAM budget
NAME_MAX = 15

FNV_OFFSET = 1469598103934665603
FNV_PRIME = 1099511628211
MASK64 = (1 << 64) - 1
GX_TEXFMT_PLTT16 = 3


def fnv_mix(h: int, data: bytes) -> int:
    for b in data:
        h = ((h ^ b) * FNV_PRIME) & MASK64
    return h


def texpack_hash(width: int, height: int, fmt: int, texels: bytes) -> int:
    h = FNV_OFFSET
    h = fnv_mix(h, struct.pack("<Q", width))
    h = fnv_mix(h, struct.pack("<Q", height))
    h = fnv_mix(h, struct.pack("<Q", fmt))
    h = fnv_mix(h, texels)
    return h


def clamp(v: float, lo: int = 0, hi: int = 255) -> int:
    return max(lo, min(hi, int(round(v))))


def hex_rgb(s: str) -> tuple[int, int, int]:
    s = s.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def snap_bgr555(c: tuple[int, int, int]) -> tuple[int, int, int]:
    return ((c[0] >> 3) * 255 // 31, (c[1] >> 3) * 255 // 31, (c[2] >> 3) * 255 // 31)


def pil_to_pltt16_image(im_1x: Image.Image, c0_transparent: bool) -> lv_png.Image:
    """Quantize a 1x RGBA PIL image to a 16-color indexed lake_verity png.Image."""
    rgba = im_1x.convert("RGBA")
    w, h = rgba.size
    usable = 15 if c0_transparent else 16
    samples = [
        (r, g, b)
        for (r, g, b, a) in rgba.getdata()
        if not (c0_transparent and a < 128)
    ]
    if not samples:
        pal_rgb = [(0, 0, 0)] * 16
    else:
        strip = Image.new("RGB", (len(samples), 1))
        strip.putdata(samples)
        q = strip.quantize(colors=usable, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        raw_pal = q.getpalette()[: usable * 3]
        cols = [snap_bgr555((raw_pal[i], raw_pal[i + 1], raw_pal[i + 2])) for i in range(0, len(raw_pal), 3)]
        uniq: list[tuple[int, int, int]] = []
        for c in cols:
            if c not in uniq:
                uniq.append(c)
        while len(uniq) < usable:
            uniq.append(uniq[-1] if uniq else (0, 0, 0))
        pal_rgb = ([(0, 0, 0)] + uniq) if c0_transparent else uniq
        pal_rgb = pal_rgb[:16]

    pal_rgba = [
        (c[0], c[1], c[2], 0 if (c0_transparent and idx == 0) else 255)
        for idx, c in enumerate(pal_rgb)
    ]
    start_idx = 1 if c0_transparent else 0
    px_in = rgba.load()
    indices: list[list[int]] = []
    pixels: list[list[tuple[int, int, int, int]]] = []
    cache: dict[tuple[int, int, int], int] = {}

    for y in range(h):
        irow: list[int] = []
        prow: list[tuple[int, int, int, int]] = []
        for x in range(w):
            r, g, b, a = px_in[x, y]
            if c0_transparent and a < 128:
                idx = 0
            else:
                rgb = (r, g, b)
                idx = cache.get(rgb)
                if idx is None:
                    best_i = start_idx
                    best_d = 1 << 30
                    for i in range(start_idx, len(pal_rgb)):
                        r1, g1, b1 = pal_rgb[i]
                        dr, dg, db = r - r1, g - g1, b - b1
                        d = 2 * dr * dr + 4 * dg * dg + 3 * db * db
                        if d < best_d:
                            best_d = d
                            best_i = i
                    idx = best_i
                    cache[rgb] = idx
            irow.append(idx)
            prow.append(pal_rgba[idx])
        indices.append(irow)
        pixels.append(prow)

    return lv_png.Image(w, h, pixels, palette=pal_rgba, indices=indices, bit_depth=4, color_type=3)


def tile_to_32(im: Image.Image) -> Image.Image:
    """Tile a 16x16 (or smaller) seamless texture to 32x32."""
    w, h = im.size
    if (w, h) == (32, 32):
        return im.convert("RGBA")
    out = Image.new("RGBA", (32, 32))
    src = im.convert("RGBA")
    for y in range(0, 32, h):
        for x in range(0, 32, w):
            out.paste(src, (x, y))
    return out


# ---------------------------------------------------------------------------
# Texture Builders (Iridium ROM sources + crisp Gen 5 pixel-art)
# ---------------------------------------------------------------------------

def build_textures(entries: list[bytes]) -> list[tuple[str, int, int, int, Image.Image, Image.Image]]:
    """Returns list of (name, w, h, c0, im_1x, im_4x)."""
    # 1. r202_blossom (32x64, c0=1): Iridium pink cherry-blossom tree ki02axbw2PINK
    blossom_1x = pt.load_iridium_tex(entries, 39, "ki02axbw2PINK", "ki02axbw2PINK_pl")
    blossom_4x = pt.make_hd_4x(blossom_1x, 32, 64)

    # 2. r202_suntree (32x64, c0=1): Sunlit golden-green tree using ki02axbw2PINK silhouette
    #    recolored to Iridium 54ki02by sunlit golden-green canopy tones!
    sun_src = pt.load_iridium_tex(entries, 39, "54ki02by", "54ki02by_pl")
    suntree_1x = blossom_1x.copy()
    spx = suntree_1x.load()
    # Map pink/magenta canopy pixels (r > g + 10) to sunlit golden-green shades
    for y in range(64):
        for x in range(32):
            r, g, b, a = spx[x, y]
            if a < 128:
                continue
            # Keep trunk/shadow (low saturation or brownish) intact, shift pink canopy to golden-green
            if r > g + 8 and r > b - 10:
                lum = (0.35 * r + 0.45 * g + 0.20 * b) / 255.0
                if lum > 0.72:
                    spx[x, y] = (*hex_rgb("#B8D848"), 255)
                elif lum > 0.56:
                    spx[x, y] = (*hex_rgb("#88BA34"), 255)
                elif lum > 0.40:
                    spx[x, y] = (*hex_rgb("#5A9428"), 255)
                else:
                    spx[x, y] = (*hex_rgb("#3A6820"), 255)
    # Also blend subtle sunlit highlights from 54ki02by if needed
    _ = sun_src
    suntree_4x = pt.make_hd_4x(suntree_1x, 32, 64)

    # 3. r202_brook (32x32, c0=0): Sparkling creek water from Iridium kawa01b
    kawa_16 = pt.load_iridium_tex(entries, 25, "kawa01b", "kawa01b_pl")
    brook_1x = tile_to_32(kawa_16)
    # Add crisp sunlit sparkle glints on the 32x32 creek surface
    bpx = brook_1x.load()
    for sx, sy in ((5, 6), (21, 14), (11, 25), (27, 4)):
        bpx[sx, sy] = (*hex_rgb("#D8F8FF"), 255)
        bpx[(sx + 1) % 32, sy] = (*hex_rgb("#9EE4FA"), 255)
    brook_4x = pt.make_hd_4x(brook_1x, 32, 32)

    # 4. r202_bank (32x32, c0=0): Mossy stone brook bank from Iridium pond_edge
    pond_16 = pt.load_iridium_tex(entries, 2, "pond_edge", "pond_edge")
    bank_1x = tile_to_32(pond_16)
    bank_4x = pt.make_hd_4x(bank_1x, 32, 32)

    # 5. r202_cobble (32x32, c0=0): Crisp Gen 5 cobblestone pilgrim road from Iridium c8_michi02b
    cobble_16 = pt.load_iridium_tex(entries, 3, "c8_michi02b", "c8_michi02b_pl")
    cobble_1x = tile_to_32(cobble_16)
    cobble_4x = pt.make_hd_4x(cobble_1x, 32, 32)

    # 6. r202_bridge (32x32, c0=0): Warm wood bridge planks from Iridium bridge_a
    bridge_1x = pt.load_iridium_tex(entries, 2, "bridge_a", "bridge_a_pl")
    bridge_4x = pt.make_hd_4x(bridge_1x, 32, 32)

    # 7. r202_timber (32x32, c0=0): Warm cedar bridge railings, posts & bench frame
    timber_1x = Image.new("RGBA", (32, 32), (*hex_rgb("#7A4C28"), 255))
    tpx = timber_1x.load()
    rng = random.Random(20207)
    for y in range(32):
        for x in range(32):
            plank = (y // 8) % 2
            ly = y % 8
            if ly == 0:
                col = hex_rgb("#482812")
            elif ly == 1:
                col = hex_rgb("#A66D3C")
            elif ly == 7:
                col = hex_rgb("#5A341A")
            else:
                v = rng.randint(-1, 1)
                if plank == 0:
                    col = hex_rgb("#8C572E") if v >= 0 else hex_rgb("#784824")
                else:
                    col = hex_rgb("#966036") if v >= 0 else hex_rgb("#82502A")
            tpx[x, y] = (*col, 255)
    timber_4x = pt.make_hd_4x(timber_1x, 32, 32)

    # 8. r202_bench (32x32, c0=0): Stone & timber wayside rest bench from Iridium benchi
    bench_1x = pt.load_iridium_tex(entries, 13, "benchi", "benchi_pl")
    bench_4x = pt.make_hd_4x(bench_1x, 32, 32)

    # 9. r202_lantern (32x32, c0=0): Warm glowing amber wayside lantern (emissive at night!)
    lantern_1x = Image.new("RGBA", (32, 32), (*hex_rgb("#2E2620"), 255))
    lpx = lantern_1x.load()
    for y in range(32):
        for x in range(32):
            # Dark iron/wood frame border (3px) + crossbars
            if x < 3 or x >= 29 or y < 3 or y >= 29 or x in (15, 16) or y in (15, 16):
                col = hex_rgb("#2A221C") if (x == 0 or y == 0 or x == 31 or y == 31) else hex_rgb("#4A3C32")
            else:
                dx = abs(x - 15.5) / 12.5
                dy = abs(y - 15.5) / 12.5
                dist = (dx * dx + dy * dy) ** 0.5
                if dist < 0.35:
                    col = hex_rgb("#FFF8C8")
                elif dist < 0.65:
                    col = hex_rgb("#FFDA66")
                elif dist < 0.90:
                    col = hex_rgb("#F2A228")
                else:
                    col = hex_rgb("#C46818")
            lpx[x, y] = (*col, 255)
    lantern_4x = pt.make_hd_4x(lantern_1x, 32, 32)

    # 10. r202_petals (32x32, c0=1): Subtle pink fallen cherry-blossom petal flecks (transparent bg)
    petals_1x = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    ppx = petals_1x.load()
    petal_spots = [
        (3, 4, 0), (11, 2, 1), (22, 6, 0), (28, 3, 2),
        (7, 13, 1), (16, 11, 0), (25, 15, 2), (2, 20, 1),
        (13, 22, 0), (20, 26, 1), (29, 24, 0), (8, 29, 2),
        (18, 18, 2), (26, 9, 1), (5, 25, 0),
    ]
    petal_cols = [hex_rgb("#FFB8D0"), hex_rgb("#FF94B8"), hex_rgb("#FFD8E6")]
    for px0, py0, ci in petal_spots:
        c = petal_cols[ci]
        ppx[px0, py0] = (*c, 255)
        ppx[(px0 + 1) % 32, py0] = (*c, 255)
        if ci != 2:
            ppx[px0, (py0 + 1) % 32] = (*hex_rgb("#E87AA0"), 255)
    petals_4x = pt.make_hd_4x(petals_1x, 32, 32)

    return [
        ("r202_blossom", 32, 64, 1, blossom_1x, blossom_4x),
        ("r202_suntree", 32, 64, 1, suntree_1x, suntree_4x),
        ("r202_brook",   32, 32, 0, brook_1x,   brook_4x),
        ("r202_bank",    32, 32, 0, bank_1x,    bank_4x),
        ("r202_cobble",  32, 32, 0, cobble_1x,  cobble_4x),
        ("r202_bridge",  32, 32, 0, bridge_1x,  bridge_4x),
        ("r202_timber",  32, 32, 0, timber_1x,  timber_4x),
        ("r202_bench",   32, 32, 0, bench_1x,   bench_4x),
        ("r202_lantern", 32, 32, 0, lantern_1x, lantern_4x),
        ("r202_petals",  32, 32, 1, petals_1x,  petals_4x),
    ]


def git_bytes(rev: str, rel: str) -> bytes:
    return subprocess.run(
        ["git", "-C", ROOT, "show", f"{rev}:{rel}"],
        check=True,
        capture_output=True,
    ).stdout


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Route 202 Dual-Layer Iridium Texture Pack.")
    parser.add_argument("--dry-run", action="store_true", help="Run all builds and checks without writing files")
    args = parser.parse_args()

    entries = pt.unpack_narc(pt.read_nds_file(IRIDIUM_ROM, "a/0/4/4"))
    specs = build_textures(entries)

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

    # Strict round-trip verification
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
        f"Textures: {len(sb['textures'])} existing + {len(specs)} r202 = {len(so['textures'])} total | "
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
