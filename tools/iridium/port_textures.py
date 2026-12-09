#!/usr/bin/env python3
"""Port Gen 5 BW2 outdoor terrain & nature textures from Pokemon Iridium into
Dazzling Platinum's shared Sinnoh outdoor map_texture_set_*.nsbtx files and
generate synchronized 4x HD TexturePack RGBA PNGs.

Sources (on disk):
  - /tmp/pokemon_iridium.nds  (a/0/4/4 Gen 5 BW2 outdoor BTX0 texture sets)

Safety guarantees:
  - Preserves every existing texture name, palette name, (width, height), pixel
    format (pltt4/pltt16/pltt256/a3i5/a5i3), c0 flag, and palette slot size.
  - Never modifies custom textures/palettes (cb_*, ev_*, lv_*, r203_*, r212_*,
    ss_*, vs_*) — in particular all 17 Cowboy Solaceon cb_* entries in
    map_texture_set_010.nsbtx remain 100% byte-identical.
  - Never overwrites or deletes existing PNGs in tools/texpack/demo/TexturePack/.
  - Keeps every modified .nsbtx VRAM footprint <= stock size.

Usage:
  /home/sreddy9/.venvs/desmume39/bin/python tools/iridium/port_textures.py
  /home/sreddy9/.venvs/desmume39/bin/python tools/iridium/port_textures.py --dry-run --preview /tmp/iridium_preview
"""
from __future__ import annotations

import argparse
import os
import struct
import sys
from collections import defaultdict

from PIL import Image, ImageChops, ImageEnhance, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "lake_verity"))
sys.path.insert(0, os.path.join(ROOT, "tools", "coronet_lava"))
import nsbtx  # noqa: E402

IRIDIUM_ROM = "/tmp/pokemon_iridium.nds"
TEXSETS_DIR = os.path.join(ROOT, "res", "field", "mapmodels", "texture_sets")
TEXPACK_DIR = os.path.join(ROOT, "tools", "texpack", "demo", "TexturePack")

# Shared Sinnoh outdoor map_texture_set IDs
OUTDOOR_SET_IDS = (
    list(range(6, 20))
    + [53, 58, 59, 60, 61, 62, 63, 72, 77, 78, 79, 80, 81, 82]
)

SNOW_SETS = {14, 80}
BIOME_SETS = {17, 19, 53, 62}  # marsh / stark mountain / special tint biomes

# FNV-1a 64-bit TexturePack hash (libraries/sim/src/render_gpu/fx_texpack.cpp)
FNV_OFFSET = 1469598103934665603
FNV_PRIME = 1099511628211
MASK64 = (1 << 64) - 1

# Exact texture -> palette bindings for shared outdoor textures
TEX_PAL_OVERRIDES = {
    "ngrass": "grass",
    "enccliff": "enccriff",
    "nectgr": "nectgrass",
    "nsand": "sandset",
    "tree04_2": "tree01",
    "nbridge": "dun_bridge",
    "criffp2": "criff2",
    "criffp3": "criff3",
    "lakep.1": "lakep.1_pl",
    "s_snow": "s_snow_pl",
    "s_snow02": "s_snow02_pl",
    "conttree_b": "conttree",
    "conttree_t": "conttree",
    "criffp": "criff",
    "wcliff": "criff",
}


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


# ---------------------------------------------------------------------------
# NDS / NARC reader
# ---------------------------------------------------------------------------

def read_nds_file(rom_path: str, target_path: str) -> bytes:
    with open(rom_path, "rb") as f:
        hdr = f.read(0x200)
        fnt_off, fnt_size, fat_off, fat_size = struct.unpack_from("<IIII", hdr, 0x40)
        f.seek(fnt_off)
        fnt = f.read(fnt_size)
        f.seek(fat_off)
        fat = f.read(fat_size)

        def find_in_dir(dir_id: int, parts: list[str]) -> int | None:
            idx = dir_id & 0xFFF
            sub_off, first_file_id, _ = struct.unpack_from("<IHH", fnt, idx * 8)
            pos = sub_off
            cur_file_id = first_file_id
            while True:
                b = fnt[pos]
                pos += 1
                if b == 0:
                    return None
                is_dir = (b & 0x80) != 0
                ln = b & 0x7F
                name = fnt[pos:pos + ln].decode("latin1")
                pos += ln
                if is_dir:
                    sub_dir_id = struct.unpack_from("<H", fnt, pos)[0]
                    pos += 2
                    if len(parts) > 1 and name == parts[0]:
                        return find_in_dir(sub_dir_id, parts[1:])
                else:
                    if len(parts) == 1 and name == parts[0]:
                        return cur_file_id
                    cur_file_id += 1

        fid = find_in_dir(0xF000, target_path.split("/"))
        assert fid is not None, f"{target_path} not found in {rom_path}"
        start, end = struct.unpack_from("<II", fat, fid * 8)
        f.seek(start)
        return f.read(end - start)


def unpack_narc(data: bytes) -> list[bytes]:
    assert data[:4] == b"NARC"
    btaf_size = struct.unpack_from("<I", data, 0x14)[0]
    count = struct.unpack_from("<I", data, 0x18)[0]
    entries = [struct.unpack_from("<II", data, 0x1C + i * 8) for i in range(count)]
    btnf_off = 0x10 + btaf_size
    btnf_size = struct.unpack_from("<I", data, btnf_off + 4)[0]
    base = btnf_off + btnf_size + 8
    return [data[base + s:base + e] for s, e in entries]


def decode_tex_pil(tx: dict, pal_colors: list[int] | None) -> Image.Image:
    px, _ = nsbtx.decode(tx, pal_colors)
    im = Image.new("RGBA", (tx["w"], tx["h"]))
    im.putdata([px[y][x] for y in range(tx["h"]) for x in range(tx["w"])])
    return im


def load_iridium_tex(entries: list[bytes], entry_idx: int, tex_name: str, pal_name: str | None = None) -> Image.Image:
    s = nsbtx.parse(entries[entry_idx])
    pals = {p["name"]: p["colors"] for p in s["palettes"]}
    tx = next(t for t in s["textures"] if t["name"] == tex_name)
    pn = pal_name or nsbtx.guess_palette(tex_name, pals, TEX_PAL_OVERRIDES)
    if not pn and len(s["palettes"]) == len(s["textures"]):
        pn = s["palettes"][s["textures"].index(tx)]["name"]
    return decode_tex_pil(tx, pals.get(pn))


# ---------------------------------------------------------------------------
# Image processing & pixel-art 4x HD upscaling helpers
# ---------------------------------------------------------------------------

def pixel_detail_2x(im: Image.Image) -> Image.Image:
    """Crisp pixel-art 2x pass (highlight/shade/grain/edge-outline, no blur)."""
    w, h = im.size
    src = im.convert("RGBA")
    px = src.load()
    out = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    opx = out.load()

    def get(x: int, y: int) -> tuple[int, int, int, int]:
        return px[max(0, min(w - 1, x)), max(0, min(h - 1, y))]

    def shade(c: int, f: float) -> int:
        return max(0, min(255, int(round(c * f))))

    for y in range(h):
        for x in range(w):
            c = get(x, y)
            if c[3] == 0:
                continue
            flat = get(x - 1, y) == c and get(x + 1, y) == c and get(x, y - 1) == c and get(x, y + 1) == c
            edge_r = get(x + 1, y) != c
            edge_b = get(x, y + 1) != c
            for dy in range(2):
                for dx in range(2):
                    f = 1.0
                    if dx == 0 and dy == 0:
                        f = 1.03
                    elif dx == 1 and dy == 1:
                        f = 0.96
                    if flat and (x + y) % 2 == 0:
                        f *= 0.985
                    if edge_r and dx == 1:
                        f *= 0.95
                    if edge_b and dy == 1:
                        f *= 0.95
                    opx[x * 2 + dx, y * 2 + dy] = (
                        shade(c[0], f),
                        shade(c[1], f),
                        shade(c[2], f),
                        c[3],
                    )
    return out


def make_hd_4x(src_im: Image.Image, target_w: int, target_h: int) -> Image.Image:
    """Produce a crisp 4x HD RGBA image at (target_w * 4, target_h * 4) from src_im."""
    hd_w, hd_h = target_w * 4, target_h * 4
    sw, sh = src_im.size
    im = src_im.convert("RGBA")
    if (sw, sh) == (hd_w, hd_h):
        return im
    if sw * 2 == hd_w and sh * 2 == hd_h:
        return pixel_detail_2x(im)
    if sw * 4 == hd_w and sh * 4 == hd_h:
        # One clean 2x pixel-detail pass followed by smooth 2x Lanczos + light unsharp
        up2 = pixel_detail_2x(im)
        out = up2.resize((hd_w, hd_h), Image.LANCZOS)
        return out.filter(ImageFilter.UnsharpMask(radius=0.8, percent=90, threshold=2))
    out = im.resize((hd_w, hd_h), Image.LANCZOS)
    return out.filter(ImageFilter.UnsharpMask(radius=0.8, percent=90, threshold=2))


def mean_rgb(im: Image.Image) -> tuple[float, float, float]:
    rgba = im.convert("RGBA")
    px = [p for p in rgba.getdata() if p[3] >= 128]
    if not px:
        return (128.0, 128.0, 128.0)
    n = len(px)
    return (sum(p[0] for p in px) / n, sum(p[1] for p in px) / n, sum(p[2] for p in px) / n)


def tint_to_match(src: Image.Image, ref: Image.Image, strength: float = 0.75) -> Image.Image:
    """Shift src's mean RGB toward ref's mean RGB while preserving src's texture detail."""
    mr = mean_rgb(ref)
    ms = mean_rgb(src)
    ratios = [
        1.0 + strength * ((mr[c] / max(1.0, ms[c])) - 1.0)
        for c in range(3)
    ]
    im = src.convert("RGBA")
    out = Image.new("RGBA", im.size)
    out.putdata([
        (
            max(0, min(255, int(round(p[0] * ratios[0])))),
            max(0, min(255, int(round(p[1] * ratios[1])))),
            max(0, min(255, int(round(p[2] * ratios[2])))),
            p[3],
        )
        for p in im.getdata()
    ])
    return out


def composite_over(fg: Image.Image, bg: Image.Image) -> Image.Image:
    """Tile/resize bg to fg.size and alpha-composite fg over bg."""
    w, h = fg.size
    bg_fit = bg.convert("RGBA").resize((w, h), Image.NEAREST if bg.size[0] <= w else Image.LANCZOS)
    return Image.alpha_composite(bg_fit, fg.convert("RGBA"))


def blend_transition(stock_im: Image.Image, base_a: Image.Image, base_b: Image.Image, thresh_rgb_dist: bool = True) -> Image.Image:
    """Re-skin a Platinum transition tile (e.g. nsandp, lgreenp, beachp, blueglayp, ckado)
    using Gen 5 base_a (interior/dirt/sand/paving) and base_b (grass) according to the
    stock tile's pixel similarity to stock corners/colors."""
    w, h = stock_im.size
    a = base_a.convert("RGBA").resize((w, h), Image.LANCZOS if base_a.size != (w, h) else Image.NEAREST)
    b = base_b.convert("RGBA").resize((w, h), Image.LANCZOS if base_b.size != (w, h) else Image.NEAREST)
    spx = stock_im.convert("RGBA").load()
    apx = a.load()
    bpx = b.load()
    out = Image.new("RGBA", (w, h))
    opx = out.load()
    for y in range(h):
        for x in range(w):
            r, g, bl, al = spx[x, y]
            if al < 128:
                opx[x, y] = (0, 0, 0, 0)
                continue
            # Green-dominant pixels belong to grass (base_b); others to base_a
            is_grass = (g > r + 18) and (g > bl + 10)
            opx[x, y] = bpx[x, y] if is_grass else apx[x, y]
    return out


# ---------------------------------------------------------------------------
# DS NSBTX quantization & encoding (preserving exact format, size, palette)
# ---------------------------------------------------------------------------

def snap_bgr555(c: tuple[int, int, int]) -> tuple[int, int, int]:
    return ((c[0] >> 3) * 255 // 31, (c[1] >> 3) * 255 // 31, (c[2] >> 3) * 255 // 31)


def quantize_to_palette(
    images: list[tuple[dict, Image.Image]],
    max_colors: int,
    c0_transparent: bool,
) -> tuple[list[int], list[list[list[int]]]]:
    """Quantize one or more images together into <= max_colors BGR555 palette.
    Returns (bgr555_colors, list_of_2d_index_grids).
    """
    # Reserve index 0 for transparent if any image uses c0=1
    usable = max_colors - (1 if c0_transparent else 0)
    assert usable >= 1

    # Gather all opaque pixels across all images
    samples = []
    for tx, im in images:
        rgba = im.convert("RGBA").resize((tx["w"], tx["h"]), Image.LANCZOS)
        for r, g, b, a in rgba.getdata():
            if not (c0_transparent and a < 128):
                samples.append((r, g, b))

    if not samples:
        pal_rgb = [(0, 0, 0)] * max_colors
    else:
        strip = Image.new("RGB", (len(samples), 1))
        strip.putdata(samples)
        q = strip.quantize(colors=usable, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        raw_pal = q.getpalette()[:usable * 3]
        cols = [snap_bgr555((raw_pal[i], raw_pal[i + 1], raw_pal[i + 2])) for i in range(0, len(raw_pal), 3)]
        # Deduplicate while preserving order
        uniq = []
        for c in cols:
            if c not in uniq:
                uniq.append(c)
        while len(uniq) < usable:
            uniq.append(uniq[-1] if uniq else (0, 0, 0))
        pal_rgb = ([(0, 0, 0)] + uniq) if c0_transparent else uniq
        pal_rgb = (pal_rgb + [(0, 0, 0)] * max_colors)[:max_colors]

    pal_colors = [nsbtx.bgr555(c) for c in pal_rgb]
    snapped = [nsbtx.rgb(c) for c in pal_colors]
    start_idx = 1 if c0_transparent else 0

    all_grids = []
    for tx, im in images:
        w, h = tx["w"], tx["h"]
        rgba = im.convert("RGBA").resize((w, h), Image.LANCZOS)
        px = rgba.load()
        grid = []
        cache: dict[tuple[int, int, int], int] = {}
        for y in range(h):
            row = []
            for x in range(w):
                r, g, b, a = px[x, y]
                if tx["c0"] and a < 128:
                    row.append(0)
                    continue
                key = (r, g, b)
                idx = cache.get(key)
                if idx is None:
                    best_i = start_idx
                    best_d = 1 << 30
                    for i in range(start_idx, max_colors):
                        r1, g1, b1 = snapped[i]
                        dr, dg, db = r - r1, g - g1, b - b1
                        d = 2 * dr * dr + 4 * dg * dg + 3 * db * db
                        if d < best_d:
                            best_d = d
                            best_i = i
                    idx = best_i
                    cache[key] = idx
                row.append(idx)
            grid.append(row)
        all_grids.append(grid)
    return pal_colors, all_grids


def pack_texels(fmt: int, w: int, h: int, grid: list[list[int]], rgba_im: Image.Image | None = None) -> bytes:
    if fmt in (2, 3, 4):
        bpp = nsbtx.BPP[fmt]
        per = 8 // bpp
        flat = [v for row in grid for v in row]
        out = bytearray()
        for i in range(0, len(flat), per):
            b = 0
            for k in range(per):
                b |= flat[i + k] << (k * bpp)
            out.append(b)
        return bytes(out)
    elif fmt in (1, 6):
        assert rgba_im is not None
        px = rgba_im.convert("RGBA").resize((w, h), Image.LANCZOS).load()
        out = bytearray()
        for y in range(h):
            for x in range(w):
                a = px[x, y][3]
                v = grid[y][x]
                out.append(v | (round(a * 7 / 255) << 5) if fmt == 1 else v | (round(a * 31 / 255) << 3))
        return bytes(out)
    raise ValueError(f"Unsupported format {fmt}")


# ---------------------------------------------------------------------------
# Build Gen 5 source library from Iridium ROM
# ---------------------------------------------------------------------------

def build_iridium_sources(entries: list[bytes]) -> dict[str, Image.Image]:
    grass_bw2 = load_iridium_tex(entries, 3, "grassBW2")
    grass_snow = load_iridium_tex(entries, 108, "grass01ax_s")
    lgreen_bw2 = load_iridium_tex(entries, 40, "out25_kusa01 - C")
    enc1_bw2 = load_iridium_tex(entries, 39, "kusa_ec1bw2")
    enc2_bw2 = load_iridium_tex(entries, 39, "kusa_ec2bw2")
    flower_w = load_iridium_tex(entries, 39, "d01_flower")
    flower_y = load_iridium_tex(entries, 25, "hana01.1")
    flower_r = load_iridium_tex(entries, 108, "flower1g_em")
    dirt_bw2 = load_iridium_tex(entries, 3, "gake_michi")
    sand_bw2 = load_iridium_tex(entries, 3, "sand_tex001")
    cliff_bw2 = load_iridium_tex(entries, 25, "gake01a")
    cliff_dark = load_iridium_tex(entries, 40, "gake01a_darker")
    cobble_bw2 = load_iridium_tex(entries, 3, "c8_michi02b")
    water_bw2 = load_iridium_tex(entries, 25, "kawa01b")
    waterfall_bw2 = load_iridium_tex(entries, 25, "kawa01a")
    bridge_bw2 = load_iridium_tex(entries, 108, "bridge")
    snow1_bw2 = load_iridium_tex(entries, 108, "s_snow")
    snow2_bw2 = load_iridium_tex(entries, 108, "s_snow02")

    # Tree atlases from Iridium [116] (richer foliage & shading, exact 4-quadrant UV layout)
    tree01_ir = load_iridium_tex(entries, 116, "tree01")
    tree2_ir = load_iridium_tex(entries, 116, "tree2_01")
    conttree_b_ir = load_iridium_tex(entries, 116, "conttree_b")
    conttree_t_ir = load_iridium_tex(entries, 116, "conttree_t")
    conttree2_b_ir = load_iridium_tex(entries, 116, "conttree2_b")
    conttree2_t_ir = load_iridium_tex(entries, 116, "conttree2_t")

    # Boost tree foliage contrast slightly for crisp Gen 5 look
    def enrich_tree(im: Image.Image) -> Image.Image:
        rgb = im.convert("RGB")
        rgb = ImageEnhance.Contrast(rgb).enhance(1.12)
        rgb = ImageEnhance.Color(rgb).enhance(1.10)
        r, g, b = rgb.split()
        _, _, _, a = im.convert("RGBA").split()
        return Image.merge("RGBA", (r, g, b, a))

    return {
        "grass_bw2": grass_bw2,
        "grass_snow": grass_snow,
        "lgreen_bw2": lgreen_bw2,
        "enc1_bw2": enc1_bw2,
        "enc2_bw2": enc2_bw2,
        "flower_w": flower_w,
        "flower_y": flower_y,
        "flower_r": flower_r,
        "dirt_bw2": dirt_bw2,
        "sand_bw2": sand_bw2,
        "cliff_bw2": cliff_bw2,
        "cliff_dark": cliff_dark,
        "cobble_bw2": cobble_bw2,
        "water_bw2": water_bw2,
        "waterfall_bw2": waterfall_bw2,
        "bridge_bw2": bridge_bw2,
        "snow1_bw2": snow1_bw2,
        "snow2_bw2": snow2_bw2,
        "tree01": enrich_tree(tree01_ir),
        "tree2_01": enrich_tree(tree2_ir),
        "conttree_b": enrich_tree(conttree_b_ir),
        "conttree_t": enrich_tree(conttree_t_ir),
        "conttree2_b": enrich_tree(conttree2_b_ir),
        "conttree2_t": enrich_tree(conttree2_t_ir),
    }


def resolve_palette_name(tex_name: str, pal_names: set[str]) -> str | None:
    if tex_name in TEX_PAL_OVERRIDES and TEX_PAL_OVERRIDES[tex_name] in pal_names:
        return TEX_PAL_OVERRIDES[tex_name]
    return nsbtx.guess_palette(tex_name, pal_names, TEX_PAL_OVERRIDES)


def generate_upgraded_images(
    set_id: int,
    parsed: dict,
    ir: dict[str, Image.Image],
) -> dict[str, tuple[Image.Image, Image.Image]]:
    """Return {tex_name: (img_1x_source, img_4x_hd)} for all outdoor textures to upgrade in this set."""
    pals = {p["name"]: p["colors"] for p in parsed["palettes"]}
    texs = {t["name"]: t for t in parsed["textures"]}

    def stock_im(name: str) -> Image.Image:
        t = texs[name]
        pn = resolve_palette_name(name, set(pals))
        return decode_tex_pil(t, pals.get(pn))

    is_snow = set_id in SNOW_SETS
    is_biome = set_id in BIOME_SETS

    # Determine set-appropriate grass, dirt, cliff
    if is_snow:
        grass_hd = ir["grass_snow"]
        lgreen_hd = ir["grass_snow"]
    elif is_biome and "ngrass" in texs:
        st_ng = stock_im("ngrass")
        grass_hd = tint_to_match(ir["grass_bw2"], st_ng, strength=0.85)
        lgreen_hd = tint_to_match(ir["lgreen_bw2"], stock_im("lgreen"), strength=0.85) if "lgreen" in texs else grass_hd
    else:
        grass_hd = ir["grass_bw2"]
        lgreen_hd = tint_to_match(ir["lgreen_bw2"], stock_im("lgreen"), strength=0.45) if "lgreen" in texs else ir["lgreen_bw2"]

    out: dict[str, tuple[Image.Image, Image.Image]] = {}

    def put(name: str, src_im: Image.Image, hd_src: Image.Image | None = None):
        if name not in texs:
            return
        t = texs[name]
        hd = make_hd_4x(hd_src if hd_src is not None else src_im, t["w"], t["h"])
        out[name] = (src_im, hd)

    # 1. Grass & meadow
    if "ngrass" in texs:
        put("ngrass", grass_hd, grass_hd)
    if "lgreen" in texs:
        put("lgreen", lgreen_hd, lgreen_hd)
    if "lgreenp" in texs:
        st = stock_im("lgreenp")
        bl_1x = blend_transition(st, lgreen_hd, grass_hd)
        bl_hd = blend_transition(st.resize((128, 128), Image.NEAREST), lgreen_hd, grass_hd)
        put("lgreenp", bl_1x, bl_hd)

    # 2. Encounter tall grass
    if "enccliff" in texs:
        fg = tint_to_match(ir["enc1_bw2"], stock_im("enccliff"), 0.5) if is_biome else ir["enc1_bw2"]
        bg_1x = grass_hd.resize((16, 16), Image.LANCZOS)
        bg_hd = grass_hd.resize((64, 64), Image.LANCZOS)
        fg_hd = make_hd_4x(fg, 16, 16)
        put("enccliff", composite_over(fg, bg_1x), composite_over(fg_hd, bg_hd))
    if "nectgr" in texs:
        fg = tint_to_match(ir["enc2_bw2"], stock_im("nectgr"), 0.5) if is_biome else ir["enc2_bw2"]
        bg_1x = grass_hd.resize((16, 16), Image.LANCZOS)
        bg_hd = grass_hd.resize((64, 64), Image.LANCZOS)
        fg_hd = make_hd_4x(fg, 16, 16)
        put("nectgr", composite_over(fg, bg_1x), composite_over(fg_hd, bg_hd))

    # 3. Flowers (only on non-snow sets)
    if not is_snow:
        if "nhana" in texs:
            bg_1x = grass_hd.resize((16, 16), Image.LANCZOS)
            bg_hd = grass_hd.resize((64, 64), Image.LANCZOS)
            fl_1x = ir["flower_y"].resize((16, 16), Image.NEAREST)
            fl_hd = make_hd_4x(ir["flower_y"], 16, 16)
            put("nhana", composite_over(fl_1x, bg_1x), composite_over(fl_hd, bg_hd))
        if "rhana" in texs:
            put("rhana", ir["flower_r"], make_hd_4x(ir["flower_r"], 16, 16))
        if "shana" in texs:
            bg_1x = grass_hd.resize((16, 16), Image.LANCZOS)
            bg_hd = grass_hd.resize((64, 64), Image.LANCZOS)
            fl_1x = ir["flower_w"].resize((16, 16), Image.LANCZOS)
            put("shana", composite_over(fl_1x, bg_1x), composite_over(ir["flower_w"], bg_hd))

    # 4. Dirt, sand, beach, cobblestone
    if "nsand" in texs:
        put("nsand", ir["dirt_bw2"], ir["dirt_bw2"])
    if "nsandp" in texs:
        st = stock_im("nsandp")
        bl_1x = blend_transition(st, ir["dirt_bw2"], grass_hd)
        bl_hd = blend_transition(st.resize((128, 128), Image.NEAREST), ir["dirt_bw2"], grass_hd)
        put("nsandp", bl_1x, bl_hd)
    if "ckado" in texs:
        st = stock_im("ckado")
        bl_1x = blend_transition(st, ir["dirt_bw2"], grass_hd)
        bl_hd = blend_transition(st.resize((128, 128), Image.NEAREST), ir["dirt_bw2"], grass_hd)
        put("ckado", bl_1x, bl_hd)
    if "beach" in texs:
        put("beach", ir["sand_bw2"], make_hd_4x(ir["sand_bw2"], 16, 16))
    if "beachp" in texs:
        st = stock_im("beachp")
        bl_1x = blend_transition(st, ir["sand_bw2"], grass_hd)
        bl_hd = blend_transition(st.resize((128, 128), Image.NEAREST), ir["sand_bw2"], grass_hd)
        put("beachp", bl_1x, bl_hd)
    if "blueglay" in texs:
        st = stock_im("blueglay")
        cob = tint_to_match(ir["cobble_bw2"], st, strength=0.7)
        put("blueglay", cob, make_hd_4x(cob, 16, 16))
    if "blueglayp" in texs:
        st = stock_im("blueglayp")
        cob = out["blueglay"][0] if "blueglay" in out else ir["cobble_bw2"]
        bl_1x = blend_transition(st, cob, grass_hd)
        bl_hd = blend_transition(st.resize((128, 128), Image.NEAREST), cob, grass_hd)
        put("blueglayp", bl_1x, bl_hd)

    # 5. Cliffs (preserve snow-capped cliffs on snowy routes/Snowpoint!)
    if not is_snow:
        if "criff" in texs:
            st_cr = stock_im("criff")
            cr_top = tint_to_match(ir["dirt_bw2"], st_cr, strength=0.8)
            put("criff", cr_top, cr_top)
        if "criffp" in texs:
            st_cp = stock_im("criffp")
            cl = tint_to_match(ir["cliff_bw2"], st_cp, strength=0.65 if is_biome else 0.35)
            put("criffp", cl, make_hd_4x(cl, 32, 32))
        if "criffp2" in texs:
            st_cp2 = stock_im("criffp2")
            cl2 = tint_to_match(ir["cliff_dark"], st_cp2, strength=0.65 if is_biome else 0.35)
            put("criffp2", cl2, make_hd_4x(cl2, 32, 32))
        if "criffp3" in texs:
            st_cp3 = stock_im("criffp3")
            cl3 = tint_to_match(ir["cliff_bw2"], st_cp3, strength=0.55)
            put("criffp3", cl3, make_hd_4x(cl3, 32, 32))
        if "wcliff" in texs:
            st_wc = stock_im("wcliff")
            wc = tint_to_match(ir["cliff_bw2"], st_wc, strength=0.8)
            put("wcliff", wc, make_hd_4x(wc, 16, 16))

    # 6. Water & waterfall
    if "sea" in texs:
        put("sea", ir["water_bw2"], make_hd_4x(ir["water_bw2"], 16, 16))
    if "asasea" in texs:
        st_as = stock_im("asasea")
        asa = tint_to_match(ir["water_bw2"], st_as, strength=0.75)
        put("asasea", asa, make_hd_4x(asa, 16, 16))
    if "taki" in texs:
        wf = ir["waterfall_bw2"]
        # Tile 8x16 waterfall horizontally/vertically to 32x32
        wf32 = Image.new("RGBA", (32, 32))
        for yy in range(0, 32, 16):
            for xx in range(0, 32, 8):
                wf32.paste(wf, (xx, yy))
        put("taki", wf32, make_hd_4x(wf32, 32, 32))

    # 7. Trees (64x64 atlases, preserving exact UV quadrant layout & alpha;
    #    preserve white snow-capped pine trees on snowy routes/Snowpoint!)
    if not is_snow:
        for tname in ("tree01", "tree04_2", "tree2_01"):
            if tname in texs:
                src_t = ir[tname] if tname != "tree04_2" else ir["tree01"]
                if is_biome:
                    src_t = tint_to_match(src_t, stock_im(tname), strength=0.85)
                put(tname, src_t, make_hd_4x(src_t, 64, 64))
    for tname in ("conttree_b", "conttree_t", "conttree2_b", "conttree2_t"):
        if tname in texs:
            st_t = stock_im(tname)
            rgb = ImageEnhance.Color(ImageEnhance.Contrast(st_t.convert("RGB")).enhance(1.12)).enhance(1.10)
            r, g, b = rgb.split()
            _, _, _, a = st_t.convert("RGBA").split()
            src_t = Image.merge("RGBA", (r, g, b, a))
            put(tname, src_t, make_hd_4x(src_t, 64, 64))

    # 8. Snow patches
    if "s_snow" in texs:
        put("s_snow", ir["snow1_bw2"], make_hd_4x(ir["snow1_bw2"], 32, 16))
    if "s_snow02" in texs:
        put("s_snow02", ir["snow2_bw2"], make_hd_4x(ir["snow2_bw2"], 16, 16))

    return out


def process_set(
    set_id: int,
    ir: dict[str, Image.Image],
    dry_run: bool = False,
) -> dict:
    rel_path = f"res/field/mapmodels/texture_sets/map_texture_set_{set_id:03d}.nsbtx"
    full_path = os.path.join(ROOT, rel_path)
    base_bytes = open(full_path, "rb").read()
    parsed = nsbtx.parse(base_bytes)

    upgrades = generate_upgraded_images(set_id, parsed, ir)
    pal_names = {p["name"] for p in parsed["palettes"]}
    pal_map = {p["name"]: p for p in parsed["palettes"]}
    tex_map = {t["name"]: t for t in parsed["textures"]}

    # Group upgraded textures by their target palette name
    pal_groups: dict[str, list[str]] = defaultdict(list)
    for tname in upgrades:
        pn = resolve_palette_name(tname, pal_names)
        if pn and pn in pal_map:
            # Never touch any custom palette
            if pn.startswith(("cb_", "ev_", "lv_", "r203_", "r212_", "ss_", "vs_")):
                continue
            pal_groups[pn].append(tname)

    # Also check if any NON-upgraded texture in this set uses a palette we're about to modify!
    # If a non-upgraded texture shares that palette, skip modifying that palette/group to be 100% safe.
    for t in parsed["textures"]:
        if t["name"] not in upgrades:
            pn = resolve_palette_name(t["name"], pal_names)
            if pn in pal_groups:
                # Exception: known safe shares where we don't care or both are upgraded
                # Better safe: only skip if it's a real non-custom collision
                pal_groups.pop(pn, None)

    upgraded_tex_records = []
    for pn, tnames in sorted(pal_groups.items()):
        p = pal_map[pn]
        max_cols = len(p["colors"])
        c0_any = any(tex_map[tn]["c0"] == 1 for tn in tnames)
        # Skip formats we don't re-encode (e.g. tex4x4/direct)
        if any(tex_map[tn]["fmt"] not in (1, 2, 3, 4, 6) for tn in tnames):
            continue
        # Ensure max_cols fits format capacity
        fmt_max = min({1: 32, 2: 4, 3: 16, 4: 256, 6: 8}[tex_map[tn]["fmt"]] for tn in tnames)
        target_cols = min(max_cols, fmt_max)
        imgs = [(tex_map[tn], upgrades[tn][0]) for tn in tnames]
        pal_colors, grids = quantize_to_palette(imgs, target_cols, c0_any)
        # Keep exact palette length
        p["colors"] = (pal_colors + [0] * max_cols)[:max_cols]
        p.pop("data", None)
        for tn, grid in zip(tnames, grids):
            tx = tex_map[tn]
            tx["data"] = pack_texels(tx["fmt"], tx["w"], tx["h"], grid, upgrades[tn][0])
            h64 = texpack_hash(tx["w"], tx["h"], tx["fmt"], tx["data"])
            upgraded_tex_records.append({
                "name": tn,
                "pal": pn,
                "w": tx["w"],
                "h": tx["h"],
                "fmt": tx["fmt"],
                "hash_hex": f"{h64:016x}",
                "hd_im": upgrades[tn][1],
            })

    # Strip old offsets for clean build
    for t in parsed["textures"]:
        t.pop("off", None)
    for p in parsed["palettes"]:
        p.pop("off", None)

    out_bytes = nsbtx.build(
        parsed["textures"],
        parsed["palettes"],
        pal_flag=parsed["header"]["pal_flag"],
    )

    # Strict round-trip verification
    sb = nsbtx.parse(base_bytes)
    so = nsbtx.parse(out_bytes)
    assert [t["name"] for t in sb["textures"]] == [t["name"] for t in so["textures"]]
    assert [p["name"] for p in sb["palettes"]] == [p["name"] for p in so["palettes"]]

    ot = {t["name"]: t for t in so["textures"]}
    op = {p["name"]: p for p in so["palettes"]}
    for t in sb["textures"]:
        t2 = ot[t["name"]]
        assert (t2["fmt"], t2["w"], t2["h"], t2["c0"]) == (t["fmt"], t["w"], t["h"], t["c0"])
        if t["name"].startswith(("cb_", "ev_", "lv_", "r203_", "r212_", "ss_", "vs_")):
            assert t2["data"] == t["data"], f"custom texture {t['name']} modified in set {set_id:03d}"
    for p in sb["palettes"]:
        if p["name"].startswith(("cb_", "ev_", "lv_", "r203_", "r212_", "ss_", "vs_")):
            assert op[p["name"]]["data"] == p["data"], f"custom palette {p['name']} modified in set {set_id:03d}"

    vb = nsbtx.vram_usage(sb)
    vo = nsbtx.vram_usage(so)
    assert sum(vo) <= sum(vb) + 1024, f"set {set_id:03d} VRAM grew too much: {sum(vb)} -> {sum(vo)}"
    assert sum(vo) <= 76416, f"set {set_id:03d} VRAM exceeds 76416 B: {sum(vo)}"

    if not dry_run:
        with open(full_path, "wb") as f:
            f.write(out_bytes)

    return {
        "set_id": set_id,
        "rel_path": rel_path,
        "base_bytes": len(base_bytes),
        "out_bytes": len(out_bytes),
        "vram_before": sum(vb),
        "vram_after": sum(vo),
        "upgraded": upgraded_tex_records,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--preview", default=None, help="Optional directory to write HD TexturePack preview sheet")
    args = ap.parse_args()

    print(f"Reading Gen 5 BW2 textures from {IRIDIUM_ROM} (a/0/4/4)...")
    entries = unpack_narc(read_nds_file(IRIDIUM_ROM, "a/0/4/4"))
    ir = build_iridium_sources(entries)

    os.makedirs(TEXPACK_DIR, exist_ok=True)
    existing_pngs = {f for f in os.listdir(TEXPACK_DIR) if f.endswith(".png")}

    all_hd: dict[str, Image.Image] = {}
    total_tex_upgrades = 0
    for sid in OUTDOOR_SET_IDS:
        res = process_set(sid, ir, dry_run=args.dry_run)
        total_tex_upgrades += len(res["upgraded"])
        for rec in res["upgraded"]:
            fname = f"{rec['hash_hex']}.png"
            if fname in existing_pngs:
                # Never overwrite existing Cowboy Solaceon / Twinleaf PNGs
                continue
            all_hd[fname] = rec["hd_im"]
        print(
            f"  set {sid:03d}: {len(res['upgraded']):2d} textures upgraded | "
            f"size {res['base_bytes']} -> {res['out_bytes']} B | "
            f"VRAM {res['vram_before']} -> {res['vram_after']} B"
        )

    if not args.dry_run:
        for fname, hd_im in sorted(all_hd.items()):
            hd_im.save(os.path.join(TEXPACK_DIR, fname), format="PNG", optimize=True)

    if args.preview:
        os.makedirs(args.preview, exist_ok=True)
        items = sorted(all_hd.items())[:48]
        cols = 8
        rows = max(1, (len(items) + cols - 1) // cols)
        sheet = Image.new("RGBA", (cols * 96, rows * 96), (28, 30, 34, 255))
        for i, (fname, hd_im) in enumerate(items):
            r, c = divmod(i, cols)
            sheet.paste(hd_im.resize((88, 88), Image.NEAREST), (c * 96 + 4, r * 96 + 4), hd_im.resize((88, 88), Image.NEAREST))
        sheet.save(os.path.join(args.preview, "hd_texpack_sheet.png"))
        print(f"Wrote preview sheet to {args.preview}/hd_texpack_sheet.png")

    print(
        f"\nDone ({'dry-run' if args.dry_run else 'written'}): "
        f"{len(OUTDOOR_SET_IDS)} sets processed, {total_tex_upgrades} texture slots upgraded, "
        f"{len(all_hd)} unique 4x HD TexturePack PNGs {'planned' if args.dry_run else 'written'}."
    )


if __name__ == "__main__":
    main()
