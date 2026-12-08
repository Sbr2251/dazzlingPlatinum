#!/usr/bin/env python3
"""Dual-Layer Cowboy Texture Pack builder for Black 2-style Cowboy Solaceon Town.

Generates 17 bespoke cowboy frontier textures in two synchronized layers:
  1. Layer 1 (DS native): 32x32 (and 64x32 signs) pltt16 (c0=0, palette <name>_pl)
     appended cleanly to stock map_texture_set_010.nsbtx seeded from git BASE_REV
     (50482f890:res/field/maps/texture_sets/map_texture_set_010.nsbtx), preserving
     every stock texture and palette byte-for-byte.
  2. Layer 2 (4x HD TexturePack): 128x128 (and 256x128 signs) RGBA PNGs saved to
     tools/texpack/demo/TexturePack/<16-hex-fnv64>.png keyed by the exact 64-bit
     FNV-1a hash used in fx_texpack.cpp.

Usage:
  /home/sreddy9/.venvs/desmume39/bin/python tools/solaceon_town/cowboy_textures.py
  /home/sreddy9/.venvs/desmume39/bin/python tools/solaceon_town/cowboy_textures.py --preview /tmp/cb_preview
"""
from __future__ import annotations

import argparse
import math
import os
import random
import struct
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "lake_verity"))
import nsbtx  # noqa: E402
import png as lv_png  # noqa: E402

BASE_REV = "50482f890"
BASE_SET_REL = "res/field/maps/texture_sets/map_texture_set_010.nsbtx"
OUT_SET_REL = "res/field/mapmodels/texture_sets/map_texture_set_010.nsbtx"
TEXPACK_DIR_REL = "tools/texpack/demo/TexturePack"

KIT_BUDGET = 24576
VRAM_PROVEN = 76416
NAME_MAX = 15

# Exact constants from libraries/sim/src/render_gpu/fx_texpack.cpp
FNV_OFFSET = 1469598103934665603
FNV_PRIME = 1099511628211
MASK64 = (1 << 64) - 1
GX_TEXFMT_PLTT16 = 3

EXISTING_TWINLEAF_HASHES = {
    "3c4d33c827ae0904",
    "59d917fe91842e78",
    "702a99760efdc65d",
    "722591b8952a1fa0",
    "9ebe26f15034ea6d",
    "d564483074a71b3c",
    "dd7a61ecf940b3c2",
    "f03d56eb82caae4b",
}

FONT_SERIF_BOLD = "/usr/share/fonts/liberation-serif/LiberationSerif-Bold.ttf"
FONT_SANS_BOLD = "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf"


# ---------------------------------------------------------------------------
# Low-level color, FNV-1a hash, and DS pltt16 encoding helpers
# ---------------------------------------------------------------------------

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


def lerp_rgb(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        clamp(a[0] + (b[0] - a[0]) * t),
        clamp(a[1] + (b[1] - a[1]) * t),
        clamp(a[2] + (b[2] - a[2]) * t),
    )


def scale_rgb(c: tuple[int, int, int], factor: float, bias: int = 0) -> tuple[int, int, int]:
    return (
        clamp(c[0] * factor + bias),
        clamp(c[1] * factor + bias),
        clamp(c[2] * factor + bias),
    )


def hex_rgb(s: str) -> tuple[int, int, int]:
    s = s.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def snap_bgr555(c: tuple[int, int, int]) -> tuple[int, int, int]:
    """Quantize an RGB tuple to the exact color BGR555 decodes to."""
    return ((c[0] >> 3) * 255 // 31, (c[1] >> 3) * 255 // 31, (c[2] >> 3) * 255 // 31)


def pil_to_pltt16_image(im_1x: Image.Image, palette_rgb: list[tuple[int, int, int]]) -> lv_png.Image:
    """Convert an RGB/RGBA 1x PIL image to a lake_verity indexed png.Image using a curated <=16-color palette."""
    assert 1 <= len(palette_rgb) <= 16
    rgb_im = im_1x.convert("RGB")
    w, h = rgb_im.size
    snapped = [snap_bgr555(c) for c in palette_rgb]
    # Ensure palette colors are unique in BGR555 space while keeping order
    pal_rgba = [(c[0], c[1], c[2], 255) for c in snapped]
    px_in = rgb_im.load()
    indices: list[list[int]] = []
    pixels: list[list[tuple[int, int, int, int]]] = []
    cache: dict[tuple[int, int, int], int] = {}
    for y in range(h):
        irow = []
        prow = []
        for x in range(w):
            c = px_in[x, y]
            idx = cache.get(c)
            if idx is None:
                best_i = 0
                best_d = 1 << 30
                r0, g0, b0 = c
                for i, (r1, g1, b1) in enumerate(snapped):
                    dr = r0 - r1
                    dg = g0 - g1
                    db = b0 - b1
                    # Perceptually weighted Euclidean distance
                    d = 2 * dr * dr + 4 * dg * dg + 3 * db * db
                    if d < best_d:
                        best_d = d
                        best_i = i
                idx = best_i
                cache[c] = idx
            irow.append(idx)
            prow.append(pal_rgba[idx])
        indices.append(irow)
        pixels.append(prow)
    return lv_png.Image(w, h, pixels, palette=pal_rgba, indices=indices, bit_depth=4, color_type=3)


def make_value_noise_2d(w: int, h: int, period_x: int, period_y: int, seed: int) -> list[list[float]]:
    """Seamless periodic 2D smooth value noise in [0.0, 1.0]."""
    rng = random.Random(seed)
    grid = [[rng.random() for _ in range(period_x)] for _ in range(period_y)]
    out = [[0.0] * w for _ in range(h)]
    for y in range(h):
        fy = (y / h) * period_y
        y0 = int(math.floor(fy)) % period_y
        y1 = (y0 + 1) % period_y
        ty = fy - math.floor(fy)
        sy = ty * ty * (3.0 - 2.0 * ty)
        for x in range(w):
            fx = (x / w) * period_x
            x0 = int(math.floor(fx)) % period_x
            x1 = (x0 + 1) % period_x
            tx = fx - math.floor(fx)
            sx = tx * tx * (3.0 - 2.0 * tx)
            v00 = grid[y0][x0]
            v10 = grid[y0][x1]
            v01 = grid[y1][x0]
            v11 = grid[y1][x1]
            a = v00 + (v10 - v00) * sx
            b = v01 + (v11 - v01) * sx
            out[y][x] = a + (b - a) * sy
    return out


def fbm_periodic(w: int, h: int, seed: int, octaves: list[tuple[int, int, float]]) -> list[list[float]]:
    acc = [[0.0] * w for _ in range(h)]
    total = sum(weight for _, _, weight in octaves)
    for k, (px, py, weight) in enumerate(octaves):
        n = make_value_noise_2d(w, h, px, py, seed + k * 97)
        for y in range(h):
            row = acc[y]
            nrow = n[y]
            for x in range(w):
                row[x] += nrow[x] * weight
    inv = 1.0 / total
    for y in range(h):
        row = acc[y]
        for x in range(w):
            row[x] *= inv
    return acc


def put_wrap(px, w: int, h: int, x: int, y: int, col: tuple[int, int, int, int]):
    px[x % w, y % h] = col


def blend_px(px, w: int, h: int, x: int, y: int, col: tuple[int, int, int], alpha: float, wrap: bool = True):
    if wrap:
        x %= w
        y %= h
    elif not (0 <= x < w and 0 <= y < h):
        return
    r0, g0, b0, a0 = px[x, y]
    t = max(0.0, min(1.0, alpha))
    px[x, y] = (
        clamp(r0 + (col[0] - r0) * t),
        clamp(g0 + (col[1] - g0) * t),
        clamp(b0 + (col[2] - b0) * t),
        255,
    )


def draw_wrapped_ellipse(im: Image.Image, cx: float, cy: float, rx: float, ry: float, col: tuple[int, int, int, int]):
    w, h = im.size
    d = ImageDraw.Draw(im)
    for ox in (-w, 0, w):
        for oy in (-h, 0, h):
            x0, y0 = cx + ox - rx, cy + oy - ry
            x1, y1 = cx + ox + rx, cy + oy + ry
            if x1 >= 0 and y1 >= 0 and x0 < w and y0 < h:
                d.ellipse([x0, y0, x1, y1], fill=col)


# ---------------------------------------------------------------------------
# Crisp 5x7 western pixel font for 64x32 DS signboards (guarantees readability)
# ---------------------------------------------------------------------------

PIXEL_FONT_5X7 = {
    "A": [
        "01110",
        "10001",
        "10001",
        "11111",
        "10001",
        "10001",
        "10001",
    ],
    "C": [
        "01110",
        "10001",
        "10000",
        "10000",
        "10000",
        "10001",
        "01110",
    ],
    "E": [
        "11111",
        "10000",
        "10000",
        "11110",
        "10000",
        "10000",
        "11111",
    ],
    "H": [
        "10001",
        "10001",
        "10001",
        "11111",
        "10001",
        "10001",
        "10001",
    ],
    "L": [
        "10000",
        "10000",
        "10000",
        "10000",
        "10000",
        "10000",
        "11111",
    ],
    "M": [
        "10001",
        "11011",
        "10101",
        "10101",
        "10001",
        "10001",
        "10001",
    ],
    "N": [
        "10001",
        "11001",
        "10101",
        "10011",
        "10001",
        "10001",
        "10001",
    ],
    "O": [
        "01110",
        "10001",
        "10001",
        "10001",
        "10001",
        "10001",
        "01110",
    ],
    "R": [
        "11110",
        "10001",
        "10001",
        "11110",
        "10100",
        "10010",
        "10001",
    ],
    "S": [
        "01111",
        "10000",
        "10000",
        "01110",
        "00001",
        "00001",
        "11110",
    ],
}


def draw_pixel_text(
    px,
    w: int,
    h: int,
    text: str,
    y0: int,
    col_hi: tuple[int, int, int, int],
    col_mid: tuple[int, int, int, int],
    col_lo: tuple[int, int, int, int],
    col_shadow: tuple[int, int, int, int],
    scale: int = 1,
    spacing: int = 1,
):
    char_w = 5 * scale
    gap = spacing * scale
    total_w = len(text) * char_w + (len(text) - 1) * gap
    x_start = (w - total_w) // 2
    for ci, ch in enumerate(text):
        glyph = PIXEL_FONT_5X7[ch]
        gx0 = x_start + ci * (char_w + gap)
        # Drop shadow pass
        for r, row in enumerate(glyph):
            for c, bit in enumerate(row):
                if bit == "1":
                    for dy in range(scale):
                        for dx in range(scale):
                            sx = gx0 + c * scale + dx + scale
                            sy = y0 + r * scale + dy + scale
                            if 0 <= sx < w and 0 <= sy < h:
                                px[sx, sy] = col_shadow
        # Letter fill pass (vertical bevel gradient)
        for r, row in enumerate(glyph):
            col = col_hi if r <= 1 else (col_mid if r <= 4 else col_lo)
            for c, bit in enumerate(row):
                if bit == "1":
                    for dy in range(scale):
                        for dx in range(scale):
                            sx = gx0 + c * scale + dx
                            sy = y0 + r * scale + dy
                            if 0 <= sx < w and 0 <= sy < h:
                                px[sx, sy] = col


# ---------------------------------------------------------------------------
# Texture Generators (each returns (im_1x_RGBA, im_4x_RGBA, palette_16_rgb))
# ---------------------------------------------------------------------------

def gen_cb_dust() -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Warm ochre frontier dirt road with darker wagon wheel ruts, tiny pebbles & horseshoe prints."""
    pal = [
        hex_rgb("#5A371C"),  # 0 deep hoof/pebble shadow
        hex_rgb("#734824"),  # 1 dark rut shadow
        hex_rgb("#8B5A2E"),  # 2 deep wheel rut
        hex_rgb("#A16D3B"),  # 3 mid wheel rut
        hex_rgb("#B37E49"),  # 4 shaded ochre dirt
        hex_rgb("#C38E56"),  # 5 warm ochre base dark
        hex_rgb("#CE9B62"),  # 6 warm ochre base mid
        hex_rgb("#D9A86F"),  # 7 warm ochre base light
        hex_rgb("#E3B67E"),  # 8 sunlit dirt berm
        hex_rgb("#ECC590"),  # 9 bright sand catchlight
        hex_rgb("#8D7D6A"),  # 10 pebble grey-brown dark
        hex_rgb("#B5A38C"),  # 11 pebble mid
        hex_rgb("#D6C6AE"),  # 12 pebble highlight
        hex_rgb("#9A6535"),  # 13 warm clay accent
        hex_rgb("#C9965C"),  # 14 fine dust mid
        hex_rgb("#DFB27A"),  # 15 wind-ripple light
    ]

    def paint(scale: int) -> Image.Image:
        w = h = 32 * scale
        im = Image.new("RGBA", (w, h), (206, 155, 98, 255))
        px = im.load()
        noise = fbm_periodic(w, h, 1001, [(4, 4, 0.45), (8, 8, 0.30), (16, 16, 0.15), (32, 32, 0.10)])
        fine = make_value_noise_2d(w, h, 32, 32, 1055)

        for y in range(h):
            wy = y / h
            # Gentle seamless wobble for wheel ruts
            wobble = math.sin(wy * 2.0 * math.pi) * 0.65 * scale + math.sin(wy * 4.0 * math.pi + 1.1) * 0.3 * scale
            r1 = 7.0 * scale + wobble
            r2 = 23.0 * scale + wobble * 0.85
            for x in range(w):
                n = noise[y][x]
                f = fine[y][x]
                # Base warm frontier ochre with subtle wind-blown ripples
                ripple = math.sin((y / (4.0 * scale) + n * 1.4) * math.pi) * 0.04
                t = max(0.0, min(1.0, n * 0.72 + f * 0.28 + ripple))
                col = lerp_rgb(hex_rgb("#BA854D"), hex_rgb("#E2B57D"), t)

                # Wagon wheel ruts (two parallel recessed tracks + raised sunlit shoulders)
                for rc in (r1, r2):
                    dx = ((x - rc + w / 2) % w) - w / 2
                    adx = abs(dx)
                    rut_half = 2.6 * scale
                    berm_outer = 4.6 * scale
                    if adx < rut_half:
                        depth = math.cos((adx / rut_half) * math.pi * 0.5)
                        # Darker floor + slight inner tire-rim line
                        floor_c = hex_rgb("#7C4E27") if adx < 1.2 * scale else hex_rgb("#966334")
                        col = lerp_rgb(col, floor_c, 0.72 * depth + 0.12)
                    elif adx < berm_outer:
                        berm = math.sin(((adx - rut_half) / (berm_outer - rut_half)) * math.pi)
                        # Left shoulder catches warm sunlight, right slightly shaded
                        berm_c = hex_rgb("#EFC994") if dx < 0 else hex_rgb("#DFB178")
                        col = lerp_rgb(col, berm_c, 0.38 * berm)

                px[x, y] = (col[0], col[1], col[2], 255)

        # Crisp miniature horseshoe prints (subtle stamped impressions in dust)
        horseshoes = [
            (15.0 * scale, 7.0 * scale, 0.15, 0.52),
            (16.5 * scale, 22.0 * scale, -0.18, 0.38),
            (29.5 * scale, 14.5 * scale, 0.10, 0.34),
        ]
        for cx, cy, ang, strength in horseshoes:
            rad = 1.85 * scale
            ca, sa = math.cos(ang), math.sin(ang)
            steps = 28 if scale == 4 else 14
            for i in range(steps):
                # U-shape arc from -140 deg to +140 deg (open at bottom/back)
                a = math.radians(-140 + (280.0 * i) / (steps - 1))
                lx = math.sin(a) * rad
                ly = -math.cos(a) * rad * 1.12
                rx = cx + lx * ca - ly * sa
                ry = cy + lx * sa + ly * ca
                if scale == 4:
                    for oy in range(-2, 3):
                        for ox in range(-2, 3):
                            d2 = ox * ox + oy * oy
                            if d2 <= 3:
                                blend_px(px, w, h, int(round(rx + ox)), int(round(ry + oy)), hex_rgb("#6E4523"), strength * 0.68)
                    blend_px(px, w, h, int(round(rx - 2)), int(round(ry - 2)), hex_rgb("#ECC48E"), strength * 0.42)
                else:
                    blend_px(px, w, h, int(round(rx)), int(round(ry)), hex_rgb("#7A4E27"), min(0.75, strength + 0.22))
            if scale == 4:
                for deg in (-105, -52, 52, 105):
                    a = math.radians(deg)
                    lx = math.sin(a) * rad
                    ly = -math.cos(a) * rad * 1.12
                    rx = cx + lx * ca - ly * sa
                    ry = cy + lx * sa + ly * ca
                    blend_px(px, w, h, int(round(rx)), int(round(ry)), hex_rgb("#543318"), strength * 0.75)

        # Tiny scattered pebbles (wrap seamlessly)
        rng = random.Random(1099)
        pebble_specs = [
            (2.5, 4.0, 1.0, 0.8), (13.0, 14.5, 1.1, 0.8), (18.5, 3.0, 0.9, 0.7),
            (28.0, 26.5, 1.1, 0.9), (12.0, 28.0, 0.9, 0.7), (1.5, 19.5, 1.0, 0.8),
            (19.0, 15.0, 0.8, 0.6), (27.5, 5.5, 0.9, 0.7), (11.5, 11.0, 0.7, 0.6),
            (30.5, 22.0, 0.8, 0.7), (14.5, 18.0, 0.7, 0.6), (3.5, 29.0, 0.9, 0.7),
        ]
        for px0, py0, rx, ry in pebble_specs:
            cx, cy = px0 * scale, py0 * scale
            rxs, rys = max(0.7, rx * scale * 0.72), max(0.6, ry * scale * 0.72)
            # Shadow slightly bottom-right
            draw_wrapped_ellipse(im, cx + 0.45 * scale, cy + 0.45 * scale, rxs, rys, (*hex_rgb("#6C4523"), 255))
            # Pebble body
            body = rng.choice([hex_rgb("#A89680"), hex_rgb("#BCAA93"), hex_rgb("#96836E")])
            draw_wrapped_ellipse(im, cx, cy, rxs, rys, (*body, 255))
            # Sunlit top-left speck
            draw_wrapped_ellipse(
                im, cx - 0.25 * scale, cy - 0.25 * scale, max(0.4, rxs * 0.45), max(0.4, rys * 0.45),
                (*hex_rgb("#DECDB6"), 255),
            )
        return im

    return paint(1), paint(4), pal


def gen_cb_boardwalk() -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Weathered cedar sidewalk planks with dark seams, wood grain & iron nail heads."""
    pal = [
        hex_rgb("#26170E"),  # 0 deep plank seam / nail core
        hex_rgb("#3C2415"),  # 1 dark shadow seam
        hex_rgb("#543520"),  # 2 weathered dark cedar
        hex_rgb("#6B452A"),  # 3 deep cedar grain
        hex_rgb("#7E5333"),  # 4 aged cedar dark
        hex_rgb("#91623D"),  # 5 aged cedar mid
        hex_rgb("#A37047"),  # 6 warm cedar mid
        hex_rgb("#B27F54"),  # 7 sun-warmed cedar
        hex_rgb("#C19064"),  # 8 bleached cedar light
        hex_rgb("#CFA175"),  # 9 plank top bevel highlight
        hex_rgb("#DEC09A"),  # 10 bright edge catchlight
        hex_rgb("#353334"),  # 11 iron nail dark
        hex_rgb("#5B585A"),  # 12 iron nail mid
        hex_rgb("#888385"),  # 13 iron nail glint
        hex_rgb("#895B39"),  # 14 warm reddish cedar
        hex_rgb("#9B6B46"),  # 15 weathered cedar drift
    ]

    joints = [10, 24, 4, 18]  # 1x x-coordinates of vertical plank end-joints per row
    plank_tints = [
        (hex_rgb("#91613C"), hex_rgb("#BD8B5F")),
        (hex_rgb("#845735"), hex_rgb("#B07E53")),
        (hex_rgb("#9A6943"), hex_rgb("#C6966A")),
        (hex_rgb("#8A5D3B"), hex_rgb("#B8885E")),
    ]

    def paint(scale: int) -> Image.Image:
        w = h = 32 * scale
        im = Image.new("RGBA", (w, h), (160, 110, 70, 255))
        px = im.load()
        grain = fbm_periodic(w, h, 2002, [(4, 32, 0.55), (8, 32, 0.30), (16, 32, 0.15)])
        plank_h = 8 * scale

        for y in range(h):
            row_idx = y // plank_h
            ly = y % plank_h
            jx = joints[row_idx] * scale
            for x in range(w):
                # Slight shade step across the vertical joint so adjacent boards differ
                seg = 0 if x < jx else 1
                dark_c, light_c = plank_tints[(row_idx + seg * 2) % 4]
                if seg == 1:
                    dark_c = scale_rgb(dark_c, 0.94)
                    light_c = scale_rgb(light_c, 0.95)
                # Horizontal wood grain fibers
                g = grain[(y + row_idx * 11 * scale) % h][(x + seg * 17 * scale) % w]
                wave = 0.5 + 0.5 * math.sin((ly / scale * 2.1 + g * 5.0) * math.pi)
                t = max(0.0, min(1.0, g * 0.65 + wave * 0.25 + (1.0 - ly / plank_h) * 0.14))
                col = lerp_rgb(dark_c, light_c, t)

                # Top sunlit bevel & bottom shadow seam
                seam_w = 1 if scale == 1 else 3
                if ly < (1 if scale == 1 else 2):
                    col = lerp_rgb(col, hex_rgb("#D8B185"), 0.50)
                elif ly >= plank_h - seam_w:
                    col = hex_rgb("#2B190F") if ly == plank_h - 1 else hex_rgb("#482C1B")
                elif ly == plank_h - seam_w - 1:
                    col = lerp_rgb(col, hex_rgb("#5A3821"), 0.45)

                # Vertical plank joint gap
                dx = (x - jx) % w
                if dx < (1 if scale == 1 else 3):
                    col = hex_rgb("#26170E") if dx == 0 else hex_rgb("#462B1A")
                elif dx == (1 if scale == 1 else 3):
                    col = lerp_rgb(col, hex_rgb("#D4AB7E"), 0.35)
                elif dx == w - 1:
                    col = lerp_rgb(col, hex_rgb("#5A3821"), 0.40)

                px[x, y] = (col[0], col[1], col[2], 255)

        # Iron nail heads: pair on each side of every vertical plank joint
        for row_idx, jx1 in enumerate(joints):
            y_top = row_idx * plank_h + int(2.2 * scale)
            y_bot = row_idx * plank_h + int(5.2 * scale)
            for side in (-2, 2):
                nx = (jx1 + side) * scale + (scale // 2)
                for ny in (y_top, y_bot):
                    if scale == 1:
                        put_wrap(px, w, h, nx, ny, (*hex_rgb("#353334"), 255))
                        blend_px(px, w, h, nx, ny - 1, hex_rgb("#C99B6E"), 0.30)
                    else:
                        # Subtle wood recess around nail
                        for oy in range(-3, 4):
                            for ox in range(-3, 4):
                                d2 = ox * ox + oy * oy
                                if d2 <= 9:
                                    blend_px(px, w, h, nx + ox, ny + oy, hex_rgb("#3E2516"), 0.55)
                        # Forged iron nail head
                        for oy in range(-2, 3):
                            for ox in range(-2, 3):
                                d2 = ox * ox + oy * oy
                                if d2 <= 4:
                                    nc = hex_rgb("#282627") if (ox > 0 or oy > 0) else hex_rgb("#585558")
                                    put_wrap(px, w, h, nx + ox, ny + oy, (*nc, 255))
                        put_wrap(px, w, h, nx - 1, ny - 1, (*hex_rgb("#8C878A"), 255))
        return im

    return paint(1), paint(4), pal


def _paint_clapboard(
    scale: int,
    board_colors: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
    trim_colors: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
    seed: int,
) -> Image.Image:
    """Shared western horizontal clapboard siding + vertical corner timber trim painter."""
    w = h = 32 * scale
    im = Image.new("RGBA", (w, h), (*board_colors[1], 255))
    px = im.load()
    grain = fbm_periodic(w, h, seed, [(4, 32, 0.55), (8, 32, 0.30), (16, 16, 0.15)])
    trim_grain = make_value_noise_2d(w, h, 32, 8, seed + 41)

    b_shadow, b_dark, b_mid, b_light = board_colors
    t_shadow, t_dark, t_mid, t_light = trim_colors
    course_h = 8 * scale
    trim_w = 3 * scale

    for y in range(h):
        course = y // course_h
        ly = y % course_h
        # Clapboard angle: bottom lip sticks out & catches light, top tucks under shadow of board above
        grad = ly / (course_h - 1)
        for x in range(w):
            # Left & right vertical corner trim strips
            if x < trim_w or x >= w - trim_w:
                in_left = x < trim_w
                lx = x if in_left else (w - 1 - x)
                tg = trim_grain[y][x]
                col = lerp_rgb(t_dark, t_light, 0.35 + tg * 0.45)
                # Outer corner edge & inner shadow where trim overlaps clapboard
                if lx == 0:
                    col = lerp_rgb(col, t_light, 0.45) if in_left else lerp_rgb(col, t_dark, 0.45)
                elif lx == trim_w - 1:
                    col = t_shadow
                elif scale == 4 and lx == trim_w - 2:
                    col = lerp_rgb(col, t_dark, 0.55)
                elif scale == 4 and lx == 1:
                    col = lerp_rgb(col, t_light, 0.30)
                px[x, y] = (col[0], col[1], col[2], 255)
                continue

            # Horizontal clapboard siding
            g = grain[(y + course * 5 * scale) % h][x]
            # Subtle per-board weathering offset
            board_bias = ((course * 37) % 5 - 2) * 0.04
            t = max(0.0, min(1.0, 0.25 + grad * 0.55 + (g - 0.5) * 0.30 + board_bias))
            col = lerp_rgb(b_dark, b_light, t)

            # Deep underside shadow directly under the lap edge of the board above
            if ly < (1 if scale == 1 else 3):
                col = b_shadow if ly == 0 else lerp_rgb(b_shadow, b_dark, 0.45)
            # Crisp catchlight on the bottom protruding lip of the clapboard
            elif ly == course_h - 1:
                col = b_shadow
            elif ly == course_h - 2 or (scale == 4 and ly == course_h - 3):
                col = lerp_rgb(col, b_light, 0.45)

            # Cast shadow from the protruding vertical corner trim onto clapboard
            dist_from_trim = min(x - trim_w, (w - trim_w - 1) - x)
            if dist_from_trim < (1 if scale == 1 else 4):
                sh = 1.0 - dist_from_trim / (1.5 if scale == 1 else 4.5)
                col = lerp_rgb(col, b_shadow, 0.55 * sh)

            px[x, y] = (col[0], col[1], col[2], 255)

    # Small nail studs along the corner trim strips
    for row in range(4):
        ny = row * course_h + 4 * scale
        for nx in (int(1.2 * scale), w - int(1.8 * scale)):
            if scale == 1:
                px[nx, ny] = (*t_shadow, 255)
            else:
                for oy in range(-1, 2):
                    for ox in range(-1, 2):
                        if 0 <= nx + ox < w and 0 <= ny + oy < h:
                            px[nx + ox, ny + oy] = (*t_shadow, 255)
                px[nx, ny] = (*lerp_rgb(t_dark, t_light, 0.35), 255)
    return im


def gen_cb_clap_red() -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Western red barn/saloon horizontal clapboard siding with cream timber corner trim."""
    pal = [
        hex_rgb("#48100E"),  # 0 deep lap shadow
        hex_rgb("#681915"),  # 1 dark barn shadow
        hex_rgb("#82221C"),  # 2 dark crimson board
        hex_rgb("#962B23"),  # 3 mid-dark western red
        hex_rgb("#AA352B"),  # 4 western barn red
        hex_rgb("#BC4135"),  # 5 sunlit barn red
        hex_rgb("#CE5243"),  # 6 catchlight red
        hex_rgb("#DA6555"),  # 7 weathered highlight
        hex_rgb("#69543C"),  # 8 cream trim shadow
        hex_rgb("#8F785A"),  # 9 cream trim dark
        hex_rgb("#B59D7C"),  # 10 cream trim shaded
        hex_rgb("#CEB896"),  # 11 warm cream dark
        hex_rgb("#DFCCA9"),  # 12 warm cream mid
        hex_rgb("#EDE0C1"),  # 13 cream trim light
        hex_rgb("#F7EDD4"),  # 14 cream catchlight
        hex_rgb("#781E18"),  # 15 trim cast shadow on red
    ]
    b_cols = (hex_rgb("#4C120F"), hex_rgb("#88241E"), hex_rgb("#AE372C"), hex_rgb("#CE5243"))
    t_cols = (hex_rgb("#6B553C"), hex_rgb("#B9A280"), hex_rgb("#DFCCA9"), hex_rgb("#F5EBD1"))
    return _paint_clapboard(1, b_cols, t_cols, 3003), _paint_clapboard(4, b_cols, t_cols, 3003), pal


def gen_cb_clap_tan() -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Warm sun-baked tan frontier clapboard siding with dark cedar trim."""
    pal = [
        hex_rgb("#2C170B"),  # 0 deep cedar trim shadow
        hex_rgb("#432513"),  # 1 dark cedar trim
        hex_rgb("#5A341C"),  # 2 cedar trim mid-dark
        hex_rgb("#704426"),  # 3 cedar trim mid
        hex_rgb("#875634"),  # 4 cedar trim highlight
        hex_rgb("#6D4A26"),  # 5 tan clapboard deep shadow
        hex_rgb("#885E33"),  # 6 tan clapboard shadow
        hex_rgb("#A17645"),  # 7 shaded buckskin tan
        hex_rgb("#B68A55"),  # 8 tan board dark
        hex_rgb("#C79C65"),  # 9 tan board mid
        hex_rgb("#D5AD76"),  # 10 sun-baked tan
        hex_rgb("#E1BC87"),  # 11 sunlit tan
        hex_rgb("#ECCB99"),  # 12 bright lip highlight
        hex_rgb("#F4D9AC"),  # 13 pale sun catchlight
        hex_rgb("#78522B"),  # 14 trim cast shadow on tan
        hex_rgb("#9B6E3E"),  # 15 warm ochre grain
    ]
    b_cols = (hex_rgb("#6B4825"), hex_rgb("#B0834F"), hex_rgb("#CFA56F"), hex_rgb("#EBC997"))
    t_cols = (hex_rgb("#2D180B"), hex_rgb("#4B2A15"), hex_rgb("#683E22"), hex_rgb("#855432"))
    return _paint_clapboard(1, b_cols, t_cols, 4004), _paint_clapboard(4, b_cols, t_cols, 4004), pal


def _paint_shingles(
    scale: int,
    shingle_tones: list[tuple[int, int, int]],
    shadow_deep: tuple[int, int, int],
    shadow_mid: tuple[int, int, int],
    highlight: tuple[int, int, int],
    seed: int,
    rustic: bool = False,
) -> Image.Image:
    """Seamless 4-row staggered western shingle roof painter."""
    w = h = 32 * scale
    im = Image.new("RGBA", (w, h), (*shingle_tones[0], 255))
    px = im.load()
    grain = fbm_periodic(w, h, seed, [(32, 8, 0.55), (16, 4, 0.30), (32, 32, 0.15)])
    rng = random.Random(seed + 77)

    row_h = 8 * scale
    tile_w = 8 * scale
    # Deterministic per-shingle tone index & tiny weathering variation
    tile_choice = [[rng.randrange(len(shingle_tones)) for _ in range(4)] for _ in range(4)]
    tile_hang = [[rng.randint(0, 1) if rustic else 0 for _ in range(4)] for _ in range(4)]

    for y in range(h):
        row = y // row_h
        ly = y % row_h
        offset = (tile_w // 2) if (row % 2 == 1) else 0
        for x in range(w):
            sx = (x + offset) % w
            col_idx = sx // tile_w
            lx = sx % tile_w

            base = shingle_tones[tile_choice[row][col_idx]]
            g = grain[y][x]
            # Vertical wood/slate grain + top-to-bottom shingle slope gradient
            slope = ly / (row_h - 1)
            col = lerp_rgb(scale_rgb(base, 0.88), scale_rgb(base, 1.12), slope * 0.55 + g * 0.45)

            # Subtle rustic vertical split line inside wide cedar shakes
            if rustic and scale == 4 and lx in (10, 21) and g < 0.42:
                col = lerp_rgb(col, shadow_mid, 0.45)

            # Bottom overlap shadow & crisp shingle lip
            hang = tile_hang[row][col_idx] * (1 if scale == 4 else 0)
            seam_b = row_h - 1 - hang
            if ly >= seam_b:
                col = shadow_deep
            elif ly == seam_b - 1 or (scale == 4 and ly == seam_b - 2):
                col = lerp_rgb(col, highlight, 0.45)
            # Shadow cast by row above onto top of this shingle
            elif ly < (1 if scale == 1 else 3):
                col = lerp_rgb(col, shadow_deep, 0.72 if ly == 0 else 0.38)

            # Vertical gap between neighboring shingles
            if lx == 0 or (scale == 4 and lx == 1):
                col = shadow_deep if lx == 0 else shadow_mid
            elif lx == tile_w - 1:
                col = lerp_rgb(col, shadow_mid, 0.45)
            elif lx == (1 if scale == 1 else 2):
                col = lerp_rgb(col, highlight, 0.25)

            px[x, y] = (col[0], col[1], col[2], 255)
    return im


def gen_cb_roof_red() -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Weathered western crimson shingle roof (Saloon PokeCenter & barn accents)."""
    pal = [
        hex_rgb("#3B0D0B"), hex_rgb("#541411"), hex_rgb("#6B1B17"), hex_rgb("#7E221D"),
        hex_rgb("#912923"), hex_rgb("#A1312A"), hex_rgb("#B03B32"), hex_rgb("#BF463B"),
        hex_rgb("#CD5447"), hex_rgb("#DA6557"), hex_rgb("#E57B6B"), hex_rgb("#882824"),
        hex_rgb("#9A342E"), hex_rgb("#731E1A"), hex_rgb("#B94B40"), hex_rgb("#601714"),
    ]
    tones = [hex_rgb("#982D26"), hex_rgb("#A9362E"), hex_rgb("#8B2620"), hex_rgb("#B54137")]
    return (
        _paint_shingles(1, tones, hex_rgb("#3E0E0C"), hex_rgb("#641915"), hex_rgb("#DF6D5E"), 5005),
        _paint_shingles(4, tones, hex_rgb("#3E0E0C"), hex_rgb("#641915"), hex_rgb("#DF6D5E"), 5005),
        pal,
    )


def gen_cb_roof_gold() -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Warm golden-ochre western shingle roof (Sheriff / Gazette)."""
    pal = [
        hex_rgb("#4A2B0A"), hex_rgb("#663E10"), hex_rgb("#7E5016"), hex_rgb("#94611D"),
        hex_rgb("#AA7324"), hex_rgb("#BE852C"), hex_rgb("#CE9635"), hex_rgb("#DCA63F"),
        hex_rgb("#E8B64C"), hex_rgb("#F2C65E"), hex_rgb("#F9D778"), hex_rgb("#B37C29"),
        hex_rgb("#C68E32"), hex_rgb("#8A591A"), hex_rgb("#D49E3B"), hex_rgb("#724713"),
    ]
    tones = [hex_rgb("#C98F2E"), hex_rgb("#D8A03B"), hex_rgb("#BA8025"), hex_rgb("#E1AC46")]
    return (
        _paint_shingles(1, tones, hex_rgb("#4C2D0A"), hex_rgb("#784B15"), hex_rgb("#F6D272"), 6006),
        _paint_shingles(4, tones, hex_rgb("#4C2D0A"), hex_rgb("#784B15"), hex_rgb("#F6D272"), 6006),
        pal,
    )


def gen_cb_roof_wood() -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Dark weathered cedar roof shingles (Moomoo Saloon & Barn)."""
    pal = [
        hex_rgb("#1E1109"), hex_rgb("#2C190E"), hex_rgb("#3B2315"), hex_rgb("#492D1B"),
        hex_rgb("#573722"), hex_rgb("#65422B"), hex_rgb("#734D33"), hex_rgb("#81593D"),
        hex_rgb("#8F6648"), hex_rgb("#9E7556"), hex_rgb("#AE8667"), hex_rgb("#634431"),
        hex_rgb("#76543E"), hex_rgb("#513626"), hex_rgb("#88644C"), hex_rgb("#402819"),
    ]
    tones = [hex_rgb("#5E3D26"), hex_rgb("#6C482E"), hex_rgb("#523420"), hex_rgb("#765239")]
    return (
        _paint_shingles(1, tones, hex_rgb("#21120A"), hex_rgb("#3C2415"), hex_rgb("#A67E5E"), 7007, rustic=True),
        _paint_shingles(4, tones, hex_rgb("#21120A"), hex_rgb("#3C2415"), hex_rgb("#A67E5E"), 7007, rustic=True),
        pal,
    )


def gen_cb_saloon_dr() -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Cedar frame + warm glowing amber interior + twin louvered swinging batwing saloon doors with brass hinges."""
    pal = [
        hex_rgb("#2E190C"),  # 0 deep interior/door outline
        hex_rgb("#472915"),  # 1 dark cedar louver shadow
        hex_rgb("#613A1F"),  # 2 dark cedar jamb
        hex_rgb("#7A4C2B"),  # 3 mid cedar frame
        hex_rgb("#946038"),  # 4 warm cedar door stile
        hex_rgb("#AE7649"),  # 5 cedar slat highlight
        hex_rgb("#C68E5E"),  # 6 bright cedar bevel
        hex_rgb("#9E4D12"),  # 7 warm amber glow outer
        hex_rgb("#C96F1A"),  # 8 amber glow mid-dark
        hex_rgb("#EA9828"),  # 9 glowing amber mid
        hex_rgb("#FBC248"),  # 10 bright amber interior
        hex_rgb("#FFE484"),  # 11 radiant golden core
        hex_rgb("#FFF5BD"),  # 12 warm lamp highlight
        hex_rgb("#91651B"),  # 13 antique brass dark
        hex_rgb("#D4A336"),  # 14 antique brass mid
        hex_rgb("#FCE078"),  # 15 antique brass glint
    ]

    def paint(scale: int) -> Image.Image:
        w = h = 32 * scale
        im = Image.new("RGBA", (w, h), (*hex_rgb("#613A1F"), 255))
        px = im.load()
        grain = make_value_noise_2d(w, h, 16, 16, 8008)

        # 1. Warm glowing amber saloon interior across the doorway opening
        frame_l = 4 * scale
        frame_r = 28 * scale
        frame_t = 4 * scale
        cx, cy = w * 0.5, 11.5 * scale
        for y in range(h):
            for x in range(w):
                if frame_l <= x < frame_r and y >= frame_t:
                    dx = (x - cx) / (12.0 * scale)
                    dy = (y - cy) / (15.0 * scale)
                    dist = math.sqrt(dx * dx + dy * dy)
                    glow = max(0.0, min(1.0, 1.0 - dist * 0.72))
                    if glow > 0.65:
                        col = lerp_rgb(hex_rgb("#FBC248"), hex_rgb("#FFF4B8"), (glow - 0.65) / 0.35)
                    elif glow > 0.30:
                        col = lerp_rgb(hex_rgb("#D4781D"), hex_rgb("#FBC248"), (glow - 0.30) / 0.35)
                    else:
                        col = lerp_rgb(hex_rgb("#8A3D0E"), hex_rgb("#D4781D"), glow / 0.30)
                    px[x, y] = (col[0], col[1], col[2], 255)
                else:
                    # Rustic cedar doorframe
                    g = grain[y][x]
                    col = lerp_rgb(hex_rgb("#5A341B"), hex_rgb("#8A5833"), 0.35 + g * 0.50)
                    # Frame inner & outer trim bevels
                    if x in (0, w - 1) or y == 0:
                        col = hex_rgb("#351D0E")
                    elif x == frame_l - 1 or x == frame_r or (y == frame_t - 1 and frame_l - 1 <= x <= frame_r):
                        col = hex_rgb("#3C2110")
                    elif x == 1 or (scale == 4 and x == 2) or y == 1:
                        col = lerp_rgb(col, hex_rgb("#B88152"), 0.45)
                    px[x, y] = (col[0], col[1], col[2], 255)

        # 2. Twin louvered swinging batwing saloon doors
        # Classic batwing arch: outer edges start higher (y=8.5), swooping down toward center slit (y=12)
        door_bot = 27 * scale
        slit_l = 15 * scale + (scale // 2)
        slit_r = 16 * scale + (scale // 2)
        # Keep crisp 1px center gap at 1x (x=15..16 -> gap at x=15/16)
        if scale == 1:
            door_ranges = [(4, 15, True), (17, 28, False)]
        else:
            door_ranges = [(16, 62, True), (66, 112, False)]

        for x0, x1, is_left in door_ranges:
            dw = x1 - x0
            for x in range(x0, x1):
                # u = 0 at hinge jamb, 1 at center meeting edge
                u = (x - x0) / max(1, dw - 1) if is_left else (x1 - 1 - x) / max(1, dw - 1)
                # Graceful batwing curve: high at jamb (y=8), curving down into dip (y=12), tiny rise at center (y=11.3)
                top_1x = 8.0 + 3.8 * math.sin(u * math.pi * 0.68) ** 1.35
                y_top = int(round(top_1x * scale))
                for y in range(y_top, door_bot):
                    # Door outer outline & stiles/rails
                    margin_x = 2 * scale
                    margin_top = 2 * scale
                    margin_bot = 2 * scale
                    on_edge = (
                        x == x0
                        or x == x1 - 1
                        or y == y_top
                        or y == door_bot - 1
                        or (scale == 4 and (x == x0 + 1 or x == x1 - 2 or y == y_top + 1 or y == door_bot - 2))
                    )
                    in_louver = (
                        x0 + margin_x <= x < x1 - margin_x
                        and y_top + margin_top <= y < door_bot - margin_bot
                    )
                    g = grain[y][x]
                    if on_edge:
                        col = hex_rgb("#3A2010")
                    elif in_louver:
                        # Horizontal louvered slats (every 2px at 1x, 8px at 4x)
                        slat_h = 2 * scale
                        sy = (y - (y_top + margin_top)) % slat_h
                        if scale == 1:
                            col = hex_rgb("#A66F42") if sy == 0 else hex_rgb("#5A341A")
                        else:
                            if sy < 2:
                                col = hex_rgb("#3D2210")
                            elif sy < 4:
                                col = lerp_rgb(hex_rgb("#6E4325"), hex_rgb("#8C5934"), g)
                            elif sy < 6:
                                col = lerp_rgb(hex_rgb("#A87143"), hex_rgb("#C48D5C"), g)
                            else:
                                col = hex_rgb("#5A351C")
                    else:
                        # Solid cedar door stiles & rails
                        col = lerp_rgb(hex_rgb("#7A4C2B"), hex_rgb("#A87246"), 0.35 + g * 0.45)
                        if y < y_top + margin_top:
                            col = lerp_rgb(col, hex_rgb("#C68E5E"), 0.30)
                    px[x, y] = (col[0], col[1], col[2], 255)

        # 3. Four gleaming brass strap hinges (2 left jamb, 2 right jamb)
        hinge_ys = [11 * scale, 22 * scale]
        for hy in hinge_ys:
            for hx0 in (3 * scale, 26 * scale):
                hw = 3 * scale
                hh = 2 * scale
                for y in range(hy, hy + hh):
                    for x in range(hx0, hx0 + hw):
                        if 0 <= x < w and 0 <= y < h:
                            if y == hy:
                                col = hex_rgb("#FCE078")
                            elif y == hy + hh - 1:
                                col = hex_rgb("#8C5F18")
                            else:
                                col = hex_rgb("#D4A336")
                            px[x, y] = (col[0], col[1], col[2], 255)
                if scale == 4:
                    # Tiny dark brass screw holes on the strap
                    for rx in (hx0 + 3, hx0 + hw - 4):
                        px[rx, hy + hh // 2] = (*hex_rgb("#4A300B"), 255)
        return im

    return paint(1), paint(4), pal


def _paint_signboard(
    line1: str,
    line2: str,
    wood_palette: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
    seed: int,
    palette_16: list[tuple[int, int, int]],
) -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Shared western dark-timber signboard with antique brass frame & crisp golden lettering."""
    w_dark, w_mid, w_light = wood_palette

    def paint_1x() -> Image.Image:
        w, h = 64, 32
        im = Image.new("RGBA", (w, h), (*w_mid, 255))
        px = im.load()
        grain = make_value_noise_2d(w, h, 8, 16, seed)
        for y in range(h):
            plank_seam = y in (8, 16, 24)
            for x in range(w):
                # Outer dark shadow + antique brass border frame (x in 0..2 / 61..63, y in 0..2 / 29..31)
                if x == 0 or x == w - 1 or y == 0 or y == h - 1:
                    col = hex_rgb("#24130A")
                elif x == 1 or x == w - 2 or y == 1 or y == h - 2:
                    # Beveled antique brass outer rim
                    col = hex_rgb("#F2CB57") if (y == 1 or x == 1) else hex_rgb("#B88524")
                elif x == 2 or x == w - 3 or y == 2 or y == h - 3:
                    col = hex_rgb("#8A5E16") if (y == 2 or x == 2) else hex_rgb("#E3B442")
                else:
                    g = grain[y][x]
                    col = lerp_rgb(w_dark, w_light, 0.25 + g * 0.55)
                    if plank_seam:
                        col = scale_rgb(w_dark, 0.72)
                px[x, y] = (col[0], col[1], col[2], 255)

        # Corner brass studs (decorative notched western frame corners)
        for cx, cy in ((3, 3), (w - 4, 3), (3, h - 4), (w - 4, h - 4)):
            px[cx, cy] = (*hex_rgb("#FFF0A6"), 255)
            for ox, oy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if 2 <= cx + ox < w - 2 and 2 <= cy + oy < h - 2 and (cx + ox, cy + oy) != (cx, cy):
                    if not (cx + ox in (2, w - 3) or cy + oy in (2, h - 3)):
                        px[cx + ox, cy + oy] = (*hex_rgb("#B88524"), 255)

        # Crisp 5x7 golden lettering: top line y=6..12, bottom line y=18..24
        draw_pixel_text(
            px, w, h, line1, y0=6,
            col_hi=(*hex_rgb("#FFF2AE"), 255),
            col_mid=(*hex_rgb("#F5C445"), 255),
            col_lo=(*hex_rgb("#CF9122"), 255),
            col_shadow=(*hex_rgb("#1E0F07"), 255),
            scale=1, spacing=1,
        )
        draw_pixel_text(
            px, w, h, line2, y0=18,
            col_hi=(*hex_rgb("#FFF2AE"), 255),
            col_mid=(*hex_rgb("#F5C445"), 255),
            col_lo=(*hex_rgb("#CF9122"), 255),
            col_shadow=(*hex_rgb("#1E0F07"), 255),
            scale=1, spacing=1,
        )

        # Subtle flanking golden western stars on line 2 if space permits
        l2_w = len(line2) * 6 - 1
        star_l = (w - l2_w) // 2 - 6
        star_r = (w + l2_w) // 2 + 5
        for sx in (star_l, star_r):
            if 5 <= sx <= w - 6:
                sy = 21
                px[sx, sy] = (*hex_rgb("#FFF2AE"), 255)
                for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    px[sx + ox, sy + oy] = (*hex_rgb("#D49B2A"), 255)
        return im

    def paint_4x() -> Image.Image:
        w, h = 256, 128
        im = Image.new("RGBA", (w, h), (*w_mid, 255))
        px = im.load()
        grain = fbm_periodic(w, h, seed + 13, [(6, 32, 0.55), (12, 32, 0.30), (24, 16, 0.15)])

        # 1. Dark weathered timber planks + beveled antique brass frame
        for y in range(h):
            plank_idx = y // 32
            ly = y % 32
            for x in range(w):
                # Outer edge outline (0..2)
                if x < 3 or x >= w - 3 or y < 3 or y >= h - 3:
                    col = hex_rgb("#1E0F07")
                # Main antique brass frame band (3..10)
                elif x < 11 or x >= w - 11 or y < 11 or y >= h - 11:
                    dist_edge = min(x - 3, (w - 4) - x, y - 3, (h - 4) - y)
                    top_left = (y < 11) or (x < 11 and y < h - 11)
                    if dist_edge == 0:
                        col = hex_rgb("#FFF0A2") if top_left else hex_rgb("#8C6018")
                    elif dist_edge in (1, 2):
                        col = hex_rgb("#F2C955") if top_left else hex_rgb("#B88524")
                    elif dist_edge in (3, 4):
                        col = hex_rgb("#D9A634")
                    elif dist_edge in (5, 6):
                        col = hex_rgb("#9E6E1B") if top_left else hex_rgb("#DFB03E")
                    else:
                        col = hex_rgb("#5A3B0C")
                # Inner recessed pinstripe shadow (11..13)
                elif x < 13 or x >= w - 13 or y < 13 or y >= h - 13:
                    col = hex_rgb("#24130A")
                else:
                    g = grain[(y + plank_idx * 9) % h][x]
                    col = lerp_rgb(w_dark, w_light, 0.22 + g * 0.58)
                    # Subtle vignette toward edges for warm spotlight on lettering
                    nx = (x - w * 0.5) / (w * 0.5)
                    ny = (y - h * 0.5) / (h * 0.5)
                    vig = max(0.0, min(1.0, 1.0 - 0.28 * (nx * nx + ny * ny)))
                    col = scale_rgb(col, 0.80 + 0.28 * vig)
                    # Horizontal plank seam every 32px
                    if ly < 2:
                        col = scale_rgb(w_dark, 0.62)
                    elif ly == 2:
                        col = lerp_rgb(col, w_light, 0.20)
                px[x, y] = (col[0], col[1], col[2], 255)

        draw = ImageDraw.Draw(im)
        # Ornate brass corner brackets & raised rivets
        for cx, cy in ((14, 14), (w - 15, 14), (14, h - 15), (w - 15, h - 15)):
            draw.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=(*hex_rgb("#5E3E0D"), 255))
            draw.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=(*hex_rgb("#D4A130"), 255))
            draw.ellipse([cx - 3, cy - 3, cx + 2, cy + 2], fill=(*hex_rgb("#FFF0A6"), 255))

        # Crisp western slab-serif golden typography
        font_path = FONT_SERIF_BOLD if os.path.exists(FONT_SERIF_BOLD) else FONT_SANS_BOLD
        font1 = ImageFont.truetype(font_path, 35)
        font2 = ImageFont.truetype(font_path, 36)

        def render_gold_line(text: str, font: ImageFont.FreeTypeFont, center_y: int) -> tuple[int, int]:
            # Measure tight bbox
            tmp = Image.new("L", (w, h), 0)
            td = ImageDraw.Draw(tmp)
            bbox = td.textbbox((0, 0), text, font=font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            tx = (w - tw) // 2 - bbox[0]
            ty = center_y - th // 2 - bbox[1]
            td.text((tx, ty), text, fill=255, font=font)
            tpx = tmp.load()

            # Dark outline + drop shadow pass
            for oy in range(-2, 5):
                for ox in range(-2, 5):
                    if ox * ox + oy * oy > 18:
                        continue
                    is_shadow = (ox >= 1 and oy >= 1)
                    sh_col = hex_rgb("#160A04") if is_shadow else hex_rgb("#2C160A")
                    for y in range(max(13, center_y - th), min(h - 13, center_y + th)):
                        for x in range(13, w - 13):
                            sx, sy = x - ox, y - oy
                            if 0 <= sx < w and 0 <= sy < h and tpx[sx, sy] > 110:
                                px[x, y] = (*sh_col, 255)

            # Metallic gold vertical gradient fill pass
            y_min = max(13, center_y - th // 2)
            y_max = min(h - 13, center_y + th // 2)
            span = max(1, y_max - y_min)
            for y in range(y_min - 4, y_max + 5):
                frac = max(0.0, min(1.0, (y - y_min) / span))
                if frac < 0.35:
                    gcol = lerp_rgb(hex_rgb("#FFF6BE"), hex_rgb("#F7CE52"), frac / 0.35)
                elif frac < 0.72:
                    gcol = lerp_rgb(hex_rgb("#F7CE52"), hex_rgb("#D89A28"), (frac - 0.35) / 0.37)
                else:
                    gcol = lerp_rgb(hex_rgb("#D89A28"), hex_rgb("#AD7218"), (frac - 0.72) / 0.28)
                for x in range(13, w - 13):
                    a = tpx[x, y]
                    if a > 40:
                        blend_px(px, w, h, x, y, gcol, a / 255.0, wrap=False)
            return (w - tw) // 2, (w + tw) // 2

        render_gold_line(line1, font1, 41)
        x_l2, x_r2 = render_gold_line(line2, font2, 85)

        # Flanking 4-point western brass diamond stars beside line 2
        for sx in (x_l2 - 20, x_r2 + 20):
            if 24 <= sx <= w - 24:
                sy = 85
                poly = [(sx, sy - 8), (sx + 3, sy - 3), (sx + 8, sy), (sx + 3, sy + 3),
                        (sx, sy + 8), (sx - 3, sy + 3), (sx - 8, sy), (sx - 3, sy - 3)]
                draw.polygon([(p[0] + 2, p[1] + 2) for p in poly], fill=(*hex_rgb("#1A0C05"), 255))
                draw.polygon(poly, fill=(*hex_rgb("#F5CB54"), 255))
                draw.ellipse([sx - 2, sy - 2, sx + 2, sy + 2], fill=(*hex_rgb("#FFF6C4"), 255))
        return im

    return paint_1x(), paint_4x(), palette_16


def gen_cb_sign_ranch() -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Dark timber western signboard with brass frame & crisp golden lettering 'SOLACEON' / 'RANCH'."""
    pal = [
        hex_rgb("#1A0D06"),  # 0 letter shadow / outer outline
        hex_rgb("#28160C"),  # 1 plank seam dark
        hex_rgb("#361F12"),  # 2 dark walnut timber
        hex_rgb("#462918"),  # 3 walnut mid-dark
        hex_rgb("#56341F"),  # 4 walnut mid
        hex_rgb("#664027"),  # 5 walnut highlight
        hex_rgb("#5A3B0C"),  # 6 antique brass deep
        hex_rgb("#8A5E16"),  # 7 antique brass dark
        hex_rgb("#B88524"),  # 8 antique brass mid
        hex_rgb("#D49B2A"),  # 9 gold lower bevel
        hex_rgb("#E3B442"),  # 10 gold mid
        hex_rgb("#F5C445"),  # 11 bright gold letter
        hex_rgb("#FADC6E"),  # 12 warm gold highlight
        hex_rgb("#FFF2AE"),  # 13 cream gold catchlight
        hex_rgb("#3E2414"),  # 14 aged timber
        hex_rgb("#734A2E"),  # 15 warm timber grain
    ]
    return _paint_signboard("SOLACEON", "RANCH", (hex_rgb("#321C10"), hex_rgb("#482B19"), hex_rgb("#633D25")), 9009, pal)


def gen_cb_sign_sal() -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Dark timber western signboard with brass frame & crisp golden lettering 'MOOMOO' / 'SALOON'."""
    pal = [
        hex_rgb("#1B0B06"),  # 0 letter shadow / outer outline
        hex_rgb("#2B130B"),  # 1 plank seam dark
        hex_rgb("#3C1D12"),  # 2 dark mahogany timber
        hex_rgb("#4D2618"),  # 3 mahogany mid-dark
        hex_rgb("#5E301F"),  # 4 mahogany mid
        hex_rgb("#6F3B27"),  # 5 mahogany highlight
        hex_rgb("#5A3B0C"),  # 6 antique brass deep
        hex_rgb("#8A5E16"),  # 7 antique brass dark
        hex_rgb("#B88524"),  # 8 antique brass mid
        hex_rgb("#D49B2A"),  # 9 gold lower bevel
        hex_rgb("#E3B442"),  # 10 gold mid
        hex_rgb("#F5C445"),  # 11 bright gold letter
        hex_rgb("#FADC6E"),  # 12 warm gold highlight
        hex_rgb("#FFF2AE"),  # 13 cream gold catchlight
        hex_rgb("#452115"),  # 14 warm dark mahogany
        hex_rgb("#7D452E"),  # 15 mahogany grain
    ]
    return _paint_signboard("MOOMOO", "SALOON", (hex_rgb("#361910"), hex_rgb("#4E2618"), hex_rgb("#6B3724")), 10010, pal)


def gen_cb_corral() -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Thick split-rail timber fence logs with warm wood grain."""
    pal = [
        hex_rgb("#26140A"),  # 0 deep crevice between logs
        hex_rgb("#3A2010"),  # 1 dark underside shadow
        hex_rgb("#4E2C17"),  # 2 deep bark/knot shadow
        hex_rgb("#633A1F"),  # 3 lower log shadow
        hex_rgb("#784928"),  # 4 warm chestnut dark
        hex_rgb("#8D5A33"),  # 5 warm chestnut mid
        hex_rgb("#A16C40"),  # 6 warm cedar rail
        hex_rgb("#B37E4E"),  # 7 sunlit timber
        hex_rgb("#C4905F"),  # 8 upper rail light
        hex_rgb("#D3A372"),  # 9 top ridge highlight
        hex_rgb("#E0B687"),  # 10 bright sun glint
        hex_rgb("#59331B"),  # 11 split crack dark
        hex_rgb("#82512D"),  # 12 grain streak
        hex_rgb("#96633A"),  # 13 warm grain mid
        hex_rgb("#AC7748"),  # 14 warm grain light
        hex_rgb("#442613"),  # 15 knot core
    ]

    def paint(scale: int) -> Image.Image:
        w = h = 32 * scale
        im = Image.new("RGBA", (w, h), (*hex_rgb("#26140A"), 255))
        px = im.load()
        grain = fbm_periodic(w, h, 11011, [(4, 32, 0.55), (8, 32, 0.30), (16, 16, 0.15)])
        log_h = 16 * scale
        # Two wood knots (one on top rail, one on bottom rail)
        knots = [(11 * scale, 7 * scale), (25 * scale, 23 * scale)]

        for y in range(h):
            log_idx = y // log_h
            ly = y % log_h
            # Cylindrical normal along vertical cross-section of each thick log
            v = (ly + 0.5) / log_h  # 0 at top edge, 1 at bottom edge
            for x in range(w):
                # Crevice gap between logs (top 1px & bottom 1px in 1x)
                gap = 1 if scale == 1 else 3
                if ly < gap // 2 or ly >= log_h - max(1, gap - gap // 2):
                    px[x, y] = (*hex_rgb("#26140A"), 255)
                    continue

                # Cylindrical lighting: brightest near upper third (v ~ 0.25), deep shadow at bottom
                cyl = math.cos((v - 0.28) * math.pi * 1.15)
                cyl = max(0.0, min(1.0, cyl))
                # Flowing wavy grain around knots
                knot_warp = 0.0
                knot_dark = 0.0
                for kx, ky in knots:
                    dx = ((x - kx + w / 2) % w) - w / 2
                    dy = y - ky
                    d = math.sqrt((dx / 1.8) ** 2 + dy ** 2) / scale
                    if d < 3.5:
                        knot_warp += (3.5 - d) * 0.4
                    if d < 1.8:
                        knot_dark = max(knot_dark, 1.0 - d / 1.8)

                g = grain[(y + int(knot_warp * scale) + log_idx * 7 * scale) % h][x]
                fiber = 0.5 + 0.5 * math.sin((ly / scale * 1.9 + g * 4.5 + knot_warp) * math.pi)
                t = max(0.0, min(1.0, cyl * 0.72 + g * 0.18 + fiber * 0.14 - knot_dark * 0.55))

                if t < 0.35:
                    col = lerp_rgb(hex_rgb("#3A2010"), hex_rgb("#784928"), t / 0.35)
                elif t < 0.75:
                    col = lerp_rgb(hex_rgb("#784928"), hex_rgb("#BE8A58"), (t - 0.35) / 0.40)
                else:
                    col = lerp_rgb(hex_rgb("#BE8A58"), hex_rgb("#DFB586"), (t - 0.75) / 0.25)

                # Subtle horizontal split-wood check line
                if scale == 4 and ly in (log_h // 2, log_h // 2 + 1) and ((x // 3 + log_idx * 17) % 19) < 7:
                    col = lerp_rgb(col, hex_rgb("#351C0E"), 0.55)
                px[x, y] = (col[0], col[1], col[2], 255)
        return im

    return paint(1), paint(4), pal


def gen_cb_hay() -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Golden woven straw hay bale with twin dark brown baling twine straps."""
    pal = [
        hex_rgb("#2C180A"),  # 0 deep twine shadow
        hex_rgb("#452712"),  # 1 dark brown baling twine
        hex_rgb("#5F391D"),  # 2 twine mid
        hex_rgb("#7A4D2A"),  # 3 twine twist highlight
        hex_rgb("#7D5414"),  # 4 compressed straw deep shadow
        hex_rgb("#96681B"),  # 5 straw shadow
        hex_rgb("#AE7D23"),  # 6 dark golden straw
        hex_rgb("#C4922B"),  # 7 warm straw mid-dark
        hex_rgb("#D6A535"),  # 8 golden straw mid
        hex_rgb("#E5B842"),  # 9 bright golden straw
        hex_rgb("#F0C855"),  # 10 sunlit wheat straw
        hex_rgb("#F7D86E"),  # 11 bright straw highlight
        hex_rgb("#FDE78F"),  # 12 straw catchlight
        hex_rgb("#8B5F18"),  # 13 pinch shadow beside twine
        hex_rgb("#BA8827"),  # 14 ochre straw fiber
        hex_rgb("#CCA032"),  # 15 warm honey fiber
    ]

    def paint(scale: int) -> Image.Image:
        w = h = 32 * scale
        im = Image.new("RGBA", (w, h), (*hex_rgb("#D6A535"), 255))
        px = im.load()
        base_n = fbm_periodic(w, h, 12012, [(8, 8, 0.5), (16, 16, 0.35), (32, 32, 0.15)])

        # Base golden straw bed
        for y in range(h):
            for x in range(w):
                col = lerp_rgb(hex_rgb("#A67520"), hex_rgb("#E8BC47"), base_n[y][x])
                px[x, y] = (col[0], col[1], col[2], 255)

        # Crisscross woven golden straw stalks (seamless wrap!)
        rng = random.Random(12099)
        n_stalks = 130 if scale == 1 else 680
        stalk_cols = [
            hex_rgb("#8C6018"), hex_rgb("#B58425"), hex_rgb("#D4A334"),
            hex_rgb("#E8BC46"), hex_rgb("#F4CE5C"), hex_rgb("#FBE082"),
        ]
        for _ in range(n_stalks):
            sx = rng.randrange(w)
            sy = rng.randrange(h)
            length = rng.randint(4 * scale, 11 * scale)
            # Mostly horizontal/slightly diagonal compressed hay stalks
            ang = rng.uniform(-0.38, 0.38)
            col = rng.choice(stalk_cols)
            sh = scale_rgb(col, 0.72)
            thick = 1 if scale == 1 else rng.choice([1, 2])
            for step in range(length):
                cx = int(round(sx + math.cos(ang) * step))
                cy = int(round(sy + math.sin(ang) * step))
                put_wrap(px, w, h, cx, cy + thick, (*sh, 255))
                for t in range(thick):
                    put_wrap(px, w, h, cx, cy + t, (*col, 255))

        # Twin vertical dark-brown baling twine straps at 1x x=7..8 and x=23..24
        strap_centers = [7.5 * scale, 23.5 * scale]
        strap_half = 1.0 * scale
        for sc in strap_centers:
            x0 = int(round(sc - strap_half))
            x1 = int(round(sc + strap_half))
            for y in range(h):
                # Pinched compression shadow on straw right beside each strap
                pinch_w = 1 if scale == 1 else 5
                for d in range(1, pinch_w + 1):
                    f = 0.62 * (1.0 - (d - 1) / pinch_w)
                    blend_px(px, w, h, x0 - d, y, hex_rgb("#613E0E"), f)
                    blend_px(px, w, h, x1 + d - 1, y, hex_rgb("#613E0E"), f)
                # Twisted hemp twine strand
                for x in range(x0, x1):
                    lx = x - x0
                    sw = max(1, x1 - x0)
                    # Diagonal hemp cord twist pattern
                    twist = ((y + lx * 2) // max(1, scale)) % 4
                    if lx == 0 or lx == sw - 1:
                        col = hex_rgb("#311B0C")
                    elif twist == 0:
                        col = hex_rgb("#7A4D2A")
                    elif twist == 1:
                        col = hex_rgb("#5E381C")
                    elif twist == 2:
                        col = hex_rgb("#482913")
                    else:
                        col = hex_rgb("#3A200E")
                    put_wrap(px, w, h, x, y, (*col, 255))
        return im

    return paint(1), paint(4), pal


def gen_cb_tower() -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Vertical cedar water-tower barrel staves banded by 3 riveted iron hoops."""
    pal = [
        hex_rgb("#1C1D20"),  # 0 iron hoop shadow / rivet shadow
        hex_rgb("#2E3136"),  # 1 dark wrought iron
        hex_rgb("#474C54"),  # 2 iron hoop mid
        hex_rgb("#666D77"),  # 3 iron catchlight
        hex_rgb("#939AA4"),  # 4 rivet glint
        hex_rgb("#321D10"),  # 5 vertical stave seam
        hex_rgb("#4B2E1A"),  # 6 water-stained cedar dark
        hex_rgb("#633F25"),  # 7 damp cedar shadow
        hex_rgb("#784E2F"),  # 8 aged cedar dark
        hex_rgb("#8D5E3A"),  # 9 cedar stave mid
        hex_rgb("#A16F46"),  # 10 warm cedar mid-light
        hex_rgb("#B48155"),  # 11 sunlit cedar stave
        hex_rgb("#C69569"),  # 12 cedar stave bevel
        hex_rgb("#5A371F"),  # 13 hoop cast shadow on wood
        hex_rgb("#71472A"),  # 14 weathered stave grain
        hex_rgb("#855736"),  # 15 warm barrel stave
    ]

    def paint(scale: int) -> Image.Image:
        w = h = 32 * scale
        im = Image.new("RGBA", (w, h), (*hex_rgb("#8D5E3A"), 255))
        px = im.load()
        grain = fbm_periodic(w, h, 13013, [(32, 4, 0.55), (32, 8, 0.30), (16, 16, 0.15)])
        stave_w = 4 * scale
        stave_bias = [-0.08, 0.05, -0.02, 0.09, -0.06, 0.03, 0.07, -0.04]

        # 1. Vertical cedar barrel staves with damp weathering near lower hoops
        for y in range(h):
            damp = max(0.0, (y / h - 0.45) * 0.45)
            for x in range(w):
                st = (x // stave_w) % 8
                lx = x % stave_w
                g = grain[y][(x + st * 7 * scale) % w]
                # Slight cylindrical bevel per stave
                bevel = 0.08 if lx == (1 if scale == 1 else 2) else (-0.06 if lx == stave_w - 1 else 0.0)
                t = max(0.0, min(1.0, 0.45 + g * 0.42 + stave_bias[st] + bevel - damp))
                col = lerp_rgb(hex_rgb("#58361E"), hex_rgb("#BC8B5F"), t)
                # Crisp dark vertical stave seam
                if lx == 0 or (scale == 4 and lx == stave_w - 1):
                    col = hex_rgb("#321D10") if lx == 0 else hex_rgb("#4B2D19")
                px[x, y] = (col[0], col[1], col[2], 255)

        # 2. Three riveted wrought-iron tension hoops (top, middle, bottom)
        hoop_ys = [4 * scale, 15 * scale, 26 * scale]
        hoop_h = 3 * scale
        for hy in hoop_ys:
            # Cast shadow directly under hoop onto cedar staves
            sh_h = 1 if scale == 1 else 4
            for sy in range(hy + hoop_h, min(h, hy + hoop_h + sh_h)):
                f = 0.65 * (1.0 - (sy - (hy + hoop_h)) / sh_h)
                for x in range(w):
                    blend_px(px, w, h, x, sy, hex_rgb("#26150B"), f, wrap=False)
            # Iron band itself
            for y in range(hy, hy + hoop_h):
                ly = y - hy
                for x in range(w):
                    g = grain[y][x]
                    if ly == 0:
                        col = lerp_rgb(hex_rgb("#585F68"), hex_rgb("#737B86"), g)
                    elif ly == hoop_h - 1:
                        col = hex_rgb("#1E2024")
                    else:
                        col = lerp_rgb(hex_rgb("#30343A"), hex_rgb("#4A5059"), g)
                    px[x, y] = (col[0], col[1], col[2], 255)

            # Raised iron rivets evenly spaced along each hoop (4 rivets per 32px)
            ry = hy + hoop_h // 2
            for rx1 in (2, 10, 18, 26):
                rx = rx1 * scale + (scale // 2)
                if scale == 1:
                    px[rx, ry] = (*hex_rgb("#939AA4"), 255)
                else:
                    for oy in range(-3, 4):
                        for ox in range(-3, 4):
                            d2 = ox * ox + oy * oy
                            if d2 <= 9:
                                rc = hex_rgb("#1C1D20") if (ox > 0 or oy > 0) else hex_rgb("#585E67")
                                put_wrap(px, w, h, rx + ox, ry + oy, (*rc, 255))
                    for oy in range(-2, 2):
                        for ox in range(-2, 2):
                            if ox * ox + oy * oy <= 2:
                                put_wrap(px, w, h, rx + ox, ry + oy, (*hex_rgb("#939AA4"), 255))
        return im

    return paint(1), paint(4), pal


def gen_cb_coach() -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Crimson & brass-trimmed western stagecoach cabin with warm glowing amber window."""
    pal = [
        hex_rgb("#2C0B0A"),  # 0 deep mahogany/panel outline
        hex_rgb("#521210"),  # 1 dark crimson shadow
        hex_rgb("#761A18"),  # 2 crimson dark
        hex_rgb("#992320"),  # 3 stagecoach crimson mid
        hex_rgb("#B82E29"),  # 4 bright crimson lacquer
        hex_rgb("#CF423A"),  # 5 crimson specular catchlight
        hex_rgb("#5C3D0E"),  # 6 antique brass deep
        hex_rgb("#94671B"),  # 7 antique brass dark
        hex_rgb("#C9952B"),  # 8 antique brass mid
        hex_rgb("#ECC24E"),  # 9 gleaming brass light
        hex_rgb("#FFF099"),  # 10 brass glint / window core
        hex_rgb("#B85814"),  # 11 window warm amber edge
        hex_rgb("#E38822"),  # 12 window amber mid
        hex_rgb("#FBB83C"),  # 13 window golden glow
        hex_rgb("#FFE17A"),  # 14 bright glowing glass
        hex_rgb("#FFF8CC"),  # 15 lantern-lit window center
    ]

    def paint(scale: int) -> Image.Image:
        w = h = 32 * scale
        im = Image.new("RGBA", (w, h), (*hex_rgb("#992320"), 255))
        px = im.load()
        sheen = make_value_noise_2d(w, h, 8, 8, 14014)

        # 1. Lacquered crimson stagecoach body with subtle vertical sheen
        for y in range(h):
            vy = y / h
            for x in range(w):
                # Subtle curved cabin highlight
                n = sheen[y][x]
                t = max(0.0, min(1.0, 0.55 - abs(vy - 0.45) * 0.45 + (n - 0.5) * 0.18))
                col = lerp_rgb(hex_rgb("#781A18"), hex_rgb("#C43831"), t)

                # Outer dark mahogany cabin frame + brass molding strip
                if x < scale or x >= w - scale or y < scale or y >= h - scale:
                    col = hex_rgb("#350E0C")
                elif x < 2 * scale or x >= w - 2 * scale or y < 2 * scale or y >= h - 2 * scale:
                    # Gleaming brass perimeter molding
                    tl = (x < 2 * scale or y < 2 * scale)
                    col = hex_rgb("#ECC24E") if tl else hex_rgb("#B88424")
                elif (scale == 4 and (x == 8 or x == w - 9 or y == 8 or y == h - 9)):
                    col = hex_rgb("#5A1311")
                px[x, y] = (col[0], col[1], col[2], 255)

        # Horizontal brass beltline molding separating window half & lower door panel
        belt_y = 18 * scale
        for y in range(belt_y, belt_y + 2 * scale):
            for x in range(2 * scale, w - 2 * scale):
                if y == belt_y:
                    col = hex_rgb("#F8D66B")
                elif y == belt_y + 2 * scale - 1:
                    col = hex_rgb("#68440E")
                else:
                    col = hex_rgb("#C9952B")
                px[x, y] = (col[0], col[1], col[2], 255)

        # 2. Warm glowing amber stagecoach window (x=6..25, y=4..16 at 1x)
        wx0, wx1 = 6 * scale, 26 * scale
        wy0, wy1 = 4 * scale, 16 * scale
        wcx, wcy = (wx0 + wx1) * 0.5, (wy0 + wy1) * 0.52
        for y in range(wy0 - scale, wy1 + scale):
            for x in range(wx0 - scale, wx1 + scale):
                # Brass + dark wood window sash frame
                if x < wx0 or x >= wx1 or y < wy0 or y >= wy1:
                    on_outer = (x == wx0 - scale or x == wx1 + scale - 1 or y == wy0 - scale or y == wy1 + scale - 1)
                    col = hex_rgb("#48120F") if on_outer else hex_rgb("#D8A638")
                    if scale == 1:
                        col = hex_rgb("#D8A638")
                    px[x, y] = (col[0], col[1], col[2], 255)
                    continue
                # Warm radiant interior amber glass
                dx = (x - wcx) / ((wx1 - wx0) * 0.55)
                dy = (y - wcy) / ((wy1 - wy0) * 0.60)
                dist = math.sqrt(dx * dx + dy * dy)
                glow = max(0.0, min(1.0, 1.0 - dist * 0.72))
                if glow > 0.65:
                    col = lerp_rgb(hex_rgb("#FFE17A"), hex_rgb("#FFF8CC"), (glow - 0.65) / 0.35)
                elif glow > 0.30:
                    col = lerp_rgb(hex_rgb("#E38822"), hex_rgb("#FFE17A"), (glow - 0.30) / 0.35)
                else:
                    col = lerp_rgb(hex_rgb("#A84C10"), hex_rgb("#E38822"), glow / 0.30)
                # Subtle dark window mullion crossbars (vertical center + horizontal upper)
                mid_x = (wx0 + wx1) // 2
                if abs(x - mid_x) < (1 if scale == 1 else 2):
                    col = hex_rgb("#4A1B0E")
                elif scale == 4 and (x == wx0 or x == wx1 - 1 or y == wy0 or y == wy1 - 1):
                    col = hex_rgb("#5A2410")
                px[x, y] = (col[0], col[1], col[2], 255)

        # 3. Lower crimson coach door panel with brass inset pinstripe & brass door handle
        px0, px1 = 5 * scale, 27 * scale
        py0, py1 = 21 * scale, 29 * scale
        for y in range(py0, py1):
            for x in range(px0, px1):
                if x == px0 or x == px1 - 1 or y == py0 or y == py1 - 1:
                    col = hex_rgb("#D4A130")
                elif scale == 4 and (x == px0 + 1 or x == px1 - 2 or y == py0 + 1 or y == py1 - 2):
                    col = hex_rgb("#8C5F18")
                else:
                    col = hex_rgb("#A32722") if y < (py0 + py1) // 2 else hex_rgb("#881E1B")
                px[x, y] = (col[0], col[1], col[2], 255)

        # Gleaming brass door handle at right side of lower panel
        hx0, hy0 = 22 * scale, 23 * scale
        for y in range(hy0, hy0 + 2 * scale):
            for x in range(hx0, hx0 + 3 * scale):
                px[x, y] = (*(hex_rgb("#FFF099") if y == hy0 else hex_rgb("#C9952B")), 255)
        return im

    return paint(1), paint(4), pal


def gen_cb_lantern() -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Glowing warm golden oil-lantern glass framed in dark wrought iron."""
    pal = [
        hex_rgb("#141518"),  # 0 forged iron deepest
        hex_rgb("#23262C"),  # 1 wrought iron dark
        hex_rgb("#373B44"),  # 2 wrought iron mid
        hex_rgb("#505662"),  # 3 wrought iron catchlight
        hex_rgb("#5C3514"),  # 4 warm iron reflection dark
        hex_rgb("#8B4D18"),  # 5 warm iron rim / glass outer
        hex_rgb("#B56018"),  # 6 deep amber glass
        hex_rgb("#D87F1E"),  # 7 rich amber glow
        hex_rgb("#F0A129"),  # 8 golden oil glow
        hex_rgb("#FCC142"),  # 9 bright golden glass
        hex_rgb("#FFDC6E"),  # 10 radiant light yellow
        hex_rgb("#FFEF9E"),  # 11 inner flame halo
        hex_rgb("#FFF8CC"),  # 12 bright flame
        hex_rgb("#FFFDF0"),  # 13 white-hot flame core
        hex_rgb("#6E3B12"),  # 14 brass burner collar
        hex_rgb("#C78D28"),  # 15 brass collar catchlight
    ]

    def paint(scale: int) -> Image.Image:
        w = h = 32 * scale
        im = Image.new("RGBA", (w, h), (*hex_rgb("#1E2025"), 255))
        px = im.load()
        iron_n = make_value_noise_2d(w, h, 16, 16, 15015)

        cx, cy = w * 0.5, 16.5 * scale
        cap_b = 5 * scale
        base_t = 27 * scale
        post_w = 4 * scale

        for y in range(h):
            for x in range(w):
                # Top iron hood, bottom oil reservoir, left & right forged iron corner posts
                in_cap = y < cap_b
                in_base = y >= base_t
                in_post = x < post_w or x >= w - post_w
                if in_cap or in_base or in_post:
                    n = iron_n[y][x]
                    col = lerp_rgb(hex_rgb("#1B1D22"), hex_rgb("#3C414B"), 0.25 + n * 0.55)
                    # Subtle warm amber reflection along inner edges facing the glass
                    near_glass = (
                        (in_cap and y >= cap_b - (1 if scale == 1 else 3) and post_w <= x < w - post_w)
                        or (in_base and y < base_t + (1 if scale == 1 else 3) and post_w <= x < w - post_w)
                        or (in_post and cap_b <= y < base_t and (x >= post_w - (1 if scale == 1 else 3) and x < post_w or x < w - post_w + (1 if scale == 1 else 3) and x >= w - post_w))
                    )
                    if near_glass:
                        col = lerp_rgb(col, hex_rgb("#9E5B1E"), 0.65)
                    # Outer forged edge highlight
                    if x == 1 or (scale == 4 and x in (2, 3)) or y == 1:
                        col = lerp_rgb(col, hex_rgb("#5A616E"), 0.45)
                    if x == 0 or x == w - 1 or y == 0 or y == h - 1:
                        col = hex_rgb("#141518")
                    px[x, y] = (col[0], col[1], col[2], 255)
                    continue

                # Glowing warm golden oil-lantern glass chimney
                dx = (x - cx) / (11.5 * scale)
                dy = (y - cy) / (11.0 * scale)
                dist = math.sqrt(dx * dx + dy * dy)
                # Teardrop flame boost centered slightly above wick
                fdx = (x - cx) / (3.2 * scale)
                fdy = (y - 16.0 * scale) / (5.2 * scale)
                flame = max(0.0, 1.0 - math.sqrt(fdx * fdx + fdy * fdy))

                glow = max(0.0, min(1.0, (1.0 - dist * 0.78) + flame * 0.45))
                if glow > 0.85:
                    col = lerp_rgb(hex_rgb("#FFF4B2"), hex_rgb("#FFFDF0"), (glow - 0.85) / 0.15)
                elif glow > 0.58:
                    col = lerp_rgb(hex_rgb("#FCC142"), hex_rgb("#FFF4B2"), (glow - 0.58) / 0.27)
                elif glow > 0.28:
                    col = lerp_rgb(hex_rgb("#CE721B"), hex_rgb("#FCC142"), (glow - 0.28) / 0.30)
                else:
                    col = lerp_rgb(hex_rgb("#8C4412"), hex_rgb("#CE721B"), glow / 0.28)

                # Small brass oil wick burner collar sitting at bottom center of glass
                if y >= base_t - 3 * scale and abs(x - cx) < 3.5 * scale:
                    col = hex_rgb("#C78D28") if y == base_t - 3 * scale else hex_rgb("#6E3B12")

                # Subtle glass specular highlight stripe in HD
                if scale == 4 and 24 <= x <= 29 and 30 <= y <= 88:
                    col = lerp_rgb(col, hex_rgb("#FFF8CC"), 0.32)

                px[x, y] = (col[0], col[1], col[2], 255)

        # Two vertical protective wrought-iron cage bars across the lantern glass
        bar_xs = [10 * scale, 21 * scale]
        bar_w = 1 if scale == 1 else 3
        for bx in bar_xs:
            for y in range(cap_b, base_t):
                for dx in range(bar_w):
                    col = hex_rgb("#22252A") if dx == bar_w // 2 else hex_rgb("#5A3A1E")
                    if scale == 1:
                        col = hex_rgb("#2A2D33")
                    px[bx + dx, y] = (col[0], col[1], col[2], 255)

        # Horizontal iron cage ring across the middle (subtle)
        ring_y = 24 * scale
        for x in range(post_w, w - post_w):
            for dy in range(1 if scale == 1 else 2):
                px[x, ring_y + dy] = (*hex_rgb("#282B31"), 255)
        return im

    return paint(1), paint(4), pal


def gen_cb_loststone() -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Weathered grey-lavender stone plaque with a subtle pinned Ponyta card & horseshoe motif."""
    pal = [
        hex_rgb("#373240"),  # 0 deep chiseled groove / iron tack
        hex_rgb("#4D4759"),  # 1 dark lavender-grey stone
        hex_rgb("#635D70"),  # 2 weathered stone shadow
        hex_rgb("#787287"),  # 3 mid-dark lavender stone
        hex_rgb("#8D879C"),  # 4 lavender stone mid
        hex_rgb("#A39DB3"),  # 5 lavender stone light
        hex_rgb("#B9B3C8"),  # 6 stone highlight bevel
        hex_rgb("#CEC9DC"),  # 7 pale stone glint
        hex_rgb("#B8A586"),  # 8 parchment card shadow
        hex_rgb("#D8C6A7"),  # 9 parchment card mid
        hex_rgb("#F0E3CA"),  # 10 cream parchment card
        hex_rgb("#9E8068"),  # 11 ponyta silhouette tan
        hex_rgb("#C4501C"),  # 12 ponyta flame mane red-orange
        hex_rgb("#EC8524"),  # 13 ponyta flame mane orange
        hex_rgb("#F7C244"),  # 14 ponyta flame tip gold
        hex_rgb("#565263"),  # 15 horseshoe relief iron-stone
    ]

    def paint(scale: int) -> Image.Image:
        w = h = 32 * scale
        im = Image.new("RGBA", (w, h), (*hex_rgb("#8D879C"), 255))
        px = im.load()
        noise = fbm_periodic(w, h, 16016, [(4, 4, 0.45), (8, 8, 0.30), (16, 16, 0.15), (32, 32, 0.10)])

        # 1. Weathered grey-lavender stone plaque with chiseled bevel border
        for y in range(h):
            for x in range(w):
                n = noise[y][x]
                col = lerp_rgb(hex_rgb("#736D82"), hex_rgb("#B1ABC0"), n)
                # Outer dark frame & chiseled stone bevel
                b = 2 * scale
                if x < scale or x >= w - scale or y < scale or y >= h - scale:
                    col = hex_rgb("#454050")
                elif x < b or y < b:
                    col = lerp_rgb(col, hex_rgb("#CBC6D9"), 0.55)
                elif x >= w - b or y >= h - b:
                    col = lerp_rgb(col, hex_rgb("#524C5E"), 0.55)
                elif x == b or y == b or x == w - b - 1 or y == h - b - 1:
                    col = hex_rgb("#5A5466")
                px[x, y] = (col[0], col[1], col[2], 255)

        # Subtle diagonal weathering cracks on the stone
        draw = ImageDraw.Draw(im)
        cracks = [
            [(4 * scale, 22 * scale), (7 * scale, 24 * scale), (9 * scale, 28 * scale)],
            [(22 * scale, 3 * scale), (24 * scale, 6 * scale), (27 * scale, 7 * scale)],
        ]
        for pts in cracks:
            draw.line(pts, fill=(*hex_rgb("#524C5E"), 255), width=max(1, scale // 2))

        # 2. Engraved/relief horseshoe motif (left side of plaque, centered around x=9.5, y=12.5)
        hcx, hcy = 9.5 * scale, 12.5 * scale
        hrad = 3.8 * scale
        steps = 36 if scale == 4 else 18
        for i in range(steps):
            # Upright U-shaped lucky horseshoe (opening at top)
            a = math.radians(-140 + (280.0 * i) / (steps - 1))
            rx = hcx + math.sin(a) * hrad
            ry = hcy + math.cos(a) * hrad * 1.15
            if scale == 4:
                draw.ellipse([rx - 3.2, ry - 3.2, rx + 3.8, ry + 3.8], fill=(*hex_rgb("#3C3747"), 255))
                draw.ellipse([rx - 2.6, ry - 2.6, rx + 2.4, ry + 2.4], fill=(*hex_rgb("#686275"), 255))
                draw.ellipse([rx - 2.0, ry - 2.0, rx + 0.8, ry + 0.8], fill=(*hex_rgb("#B6B0C6"), 255))
            else:
                px[int(round(rx)), int(round(ry))] = (*hex_rgb("#4D4759"), 255)
                if int(round(rx)) - 1 >= 2:
                    blend_px(px, w, h, int(round(rx)) - 1, int(round(ry)), hex_rgb("#C4BFD3"), 0.45, wrap=False)
        # Tiny nail slots on horseshoe in HD
        if scale == 4:
            for deg in (-105, -55, 55, 105):
                a = math.radians(deg)
                rx = hcx + math.sin(a) * hrad
                ry = hcy + math.cos(a) * hrad * 1.15
                draw.ellipse([rx - 1.2, ry - 1.2, rx + 1.2, ry + 1.2], fill=(*hex_rgb("#332E3C"), 255))

        # 3. Subtle pinned Ponyta parchment card (right side: x=16..27, y=10..26 at 1x)
        cx0, cy0 = 16 * scale, 10 * scale
        cx1, cy1 = 27 * scale, 26 * scale
        # Cast drop shadow on stone
        sh_off = 1 if scale == 1 else 3
        draw.rectangle([cx0 + sh_off, cy0 + sh_off, cx1 + sh_off, cy1 + sh_off], fill=(*hex_rgb("#484254"), 255))
        # Aged cream parchment card body
        for y in range(cy0, cy1):
            for x in range(cx0, cx1):
                n = noise[y][x]
                col = lerp_rgb(hex_rgb("#D8C6A7"), hex_rgb("#F2E6CE"), 0.35 + n * 0.65)
                if x == cx0 or x == cx1 - 1 or y == cy0 or y == cy1 - 1:
                    col = hex_rgb("#B5A283")
                px[x, y] = (col[0], col[1], col[2], 255)

        # Pinned iron tack at top center of card
        tx, ty = (cx0 + cx1) // 2, cy0 + (1 if scale == 1 else 5)
        if scale == 1:
            px[tx, ty] = (*hex_rgb("#373240"), 255)
        else:
            draw.ellipse([tx - 3, ty - 2, tx + 4, ty + 5], fill=(*hex_rgb("#4D4759"), 255))
            draw.ellipse([tx - 3, ty - 3, tx + 3, ty + 3], fill=(*hex_rgb("#373240"), 255))
            draw.ellipse([tx - 2, ty - 2, tx, ty], fill=(*hex_rgb("#A8A2B8"), 255))

        # Stylized miniature Ponyta silhouette + flame mane inside the parchment card
        if scale == 1:
            def p_rect(rx0: float, ry0: float, rx1: float, ry1: float, col: tuple[int, int, int]):
                draw.rectangle(
                    [cx0 + rx0, cy0 + ry0, cx0 + rx1, cy0 + ry1],
                    fill=(*col, 255),
                )

            p_rect(3.0, 8.0, 8.2, 11.0, hex_rgb("#B5987A"))   # torso
            p_rect(2.2, 5.2, 4.8, 8.6, hex_rgb("#B5987A"))    # neck & head
            p_rect(1.6, 5.8, 3.0, 7.2, hex_rgb("#9E8068"))    # muzzle
            p_rect(3.2, 11.0, 4.2, 14.0, hex_rgb("#9E8068"))  # front leg
            p_rect(6.8, 11.0, 7.8, 14.0, hex_rgb("#9E8068"))  # hind leg
            p_rect(4.2, 4.0, 6.8, 7.6, hex_rgb("#EC8524"))    # flame mane orange
            p_rect(4.8, 3.4, 6.4, 5.6, hex_rgb("#F7C244"))    # flame mane gold tip
            p_rect(5.0, 6.2, 7.2, 8.0, hex_rgb("#C4501C"))    # flame mane deep red-orange
            p_rect(8.0, 6.8, 9.8, 9.6, hex_rgb("#EC8524"))    # flame tail orange
            p_rect(8.6, 5.8, 9.8, 7.6, hex_rgb("#F7C244"))    # flame tail gold tip
        else:
            def pt(rx: float, ry: float) -> tuple[float, float]:
                return (cx0 + rx * scale, cy0 + ry * scale)

            # Subtle ruled caption lines near bottom of the pinned notice card
            draw.line([pt(1.8, 14.6), pt(9.2, 14.6)], fill=(*hex_rgb("#B8A484"), 255), width=2)
            # Smooth stylized Ponyta body, arched neck, head & slender legs
            draw.ellipse([*pt(2.8, 8.0), *pt(8.4, 11.4)], fill=(*hex_rgb("#C4A789"), 255))
            draw.polygon([pt(3.0, 9.2), pt(2.6, 5.8), pt(4.4, 5.4), pt(5.0, 8.8)], fill=(*hex_rgb("#C4A789"), 255))
            draw.polygon([pt(1.5, 6.6), pt(2.6, 5.4), pt(4.2, 5.8), pt(3.2, 7.2)], fill=(*hex_rgb("#AE8E70"), 255))
            # Ears
            draw.polygon([pt(2.8, 5.6), pt(3.2, 4.2), pt(3.8, 5.4)], fill=(*hex_rgb("#AE8E70"), 255))
            # Four slender legs with dark hooves
            for lx0, lx1 in ((3.3, 4.0), (4.3, 4.9), (6.5, 7.1), (7.5, 8.2)):
                draw.polygon([pt(lx0, 10.6), pt(lx1, 10.6), pt(lx1 - 0.1, 13.8), pt(lx0 - 0.1, 13.8)], fill=(*hex_rgb("#A6876B"), 255))
                draw.rectangle([*pt(lx0 - 0.1, 13.3), *pt(lx1, 13.9)], fill=(*hex_rgb("#5A4A42"), 255))
            # Flowing layered flame mane
            draw.polygon([pt(4.0, 5.2), pt(5.4, 3.0), pt(6.6, 4.6), pt(7.4, 6.8), pt(5.6, 8.2), pt(4.4, 7.6)], fill=(*hex_rgb("#D85B1C"), 255))
            draw.polygon([pt(4.3, 5.4), pt(5.4, 3.6), pt(6.4, 5.2), pt(6.4, 7.2), pt(4.8, 7.4)], fill=(*hex_rgb("#F29226"), 255))
            draw.polygon([pt(4.8, 5.4), pt(5.4, 4.2), pt(5.9, 5.8), pt(5.3, 6.8)], fill=(*hex_rgb("#FAD252"), 255))
            # Flowing flame tail
            draw.polygon([pt(7.8, 8.6), pt(9.8, 5.6), pt(10.0, 8.2), pt(9.0, 10.0), pt(7.8, 9.6)], fill=(*hex_rgb("#D85B1C"), 255))
            draw.polygon([pt(8.2, 8.6), pt(9.5, 6.4), pt(9.6, 8.4), pt(8.6, 9.4)], fill=(*hex_rgb("#F29226"), 255))
            draw.polygon([pt(8.6, 8.4), pt(9.3, 7.0), pt(9.3, 8.2)], fill=(*hex_rgb("#FAD252"), 255))
            # Tiny eye dot
            draw.ellipse([*pt(2.6, 5.9), *pt(3.1, 6.4)], fill=(*hex_rgb("#373240"), 255))
        return im

    return paint(1), paint(4), pal


def gen_cb_prairie() -> tuple[Image.Image, Image.Image, list[tuple[int, int, int]]]:
    """Golden-green dry frontier prairie grass with vertical tufted blades."""
    pal = [
        hex_rgb("#3C451C"),  # 0 deep tuft shadow
        hex_rgb("#4C5623"),  # 1 dark olive shadow
        hex_rgb("#5D682B"),  # 2 prairie olive dark
        hex_rgb("#6E7933"),  # 3 dry olive mid
        hex_rgb("#7F8A3B"),  # 4 sage-olive base
        hex_rgb("#919A43"),  # 5 warm prairie green
        hex_rgb("#A3A74B"),  # 6 golden-green grass
        hex_rgb("#B5B353"),  # 7 sun-warmed blade
        hex_rgb("#C6BE5D"),  # 8 dry golden blade
        hex_rgb("#D6C868"),  # 9 wheat-gold tip
        hex_rgb("#E5D67A"),  # 10 sunlit golden seed tip
        hex_rgb("#867B3A"),  # 11 dry ochre earth peek
        hex_rgb("#9B8C45"),  # 12 warm dry straw tint
        hex_rgb("#667230"),  # 13 cool green blade mid
        hex_rgb("#788639"),  # 14 green blade highlight
        hex_rgb("#BFA852"),  # 15 golden-ochre tuft
    ]

    def paint(scale: int) -> Image.Image:
        w = h = 32 * scale
        im = Image.new("RGBA", (w, h), (*hex_rgb("#7F8A3B"), 255))
        px = im.load()
        base_n = fbm_periodic(w, h, 17017, [(4, 4, 0.45), (8, 8, 0.30), (16, 16, 0.25)])

        # Seamless golden-olive dry prairie turf base
        for y in range(h):
            for x in range(w):
                n = base_n[y][x]
                col = lerp_rgb(hex_rgb("#5D682B"), hex_rgb("#A5A74B"), n)
                px[x, y] = (col[0], col[1], col[2], 255)

        # Mid-layer scattered soft grass wisps in HD for lush seamless coverage
        rng = random.Random(17099)
        if scale == 4:
            for _ in range(320):
                bx = rng.randrange(w)
                by = rng.randrange(h)
                bh = rng.randint(5, 11)
                lean = rng.uniform(-0.35, 0.35)
                col = rng.choice([hex_rgb("#737E34"), hex_rgb("#8C9640"), hex_rgb("#A9AC4F"), hex_rgb("#C2BA5A")])
                for step in range(bh):
                    cx = int(round(bx + lean * step))
                    cy = by - step
                    blend_px(px, w, h, cx, cy, col, 0.55)

        # Seamless vertical tufted prairie grass clusters
        tufts = [
            (4, 6), (13, 4), (24, 7), (30, 13),
            (8, 15), (19, 13), (2, 23), (14, 22),
            (26, 20), (20, 29), (9, 29), (29, 28),
            (17, 7), (6, 10), (23, 14), (11, 19),
        ]
        for tx1, ty1 in tufts:
            bx = tx1 * scale + (scale // 2)
            by = ty1 * scale + (scale // 2)
            # Soft dark olive root shadow beneath tuft
            for ox in range(-2 * scale, 2 * scale + 1):
                for oy in range(0, max(1, scale)):
                    blend_px(px, w, h, bx + ox, by + oy, hex_rgb("#3E471D"), 0.55)
            # 5 to 7 vertical fanning blades per tuft
            n_blades = 5 if scale == 1 else 9
            for bi in range(n_blades):
                frac = (bi / max(1, n_blades - 1)) * 2.0 - 1.0  # -1..+1
                lean = frac * 0.42 + rng.uniform(-0.08, 0.08)
                bh = rng.randint(3 * scale, 6 * scale)
                is_golden = rng.random() < 0.55
                for step in range(bh):
                    u = step / max(1, bh - 1)
                    cx = int(round(bx + frac * 1.4 * scale + lean * step * 0.7))
                    cy = by - step
                    if u < 0.25:
                        col = hex_rgb("#4E5824")
                    elif u < 0.62:
                        col = hex_rgb("#8B9541") if is_golden else hex_rgb("#6F7C34")
                    elif u < 0.85:
                        col = hex_rgb("#C8BF5E") if is_golden else hex_rgb("#A6AA4D")
                    else:
                        col = hex_rgb("#E3D478") if is_golden else hex_rgb("#C9C260")
                    put_wrap(px, w, h, cx, cy, (*col, 255))
                    if scale == 4 and u < 0.65:
                        put_wrap(px, w, h, cx + 1, cy, (*scale_rgb(col, 0.88), 255))
        return im

    return paint(1), paint(4), pal


# ---------------------------------------------------------------------------
# Master Registry (EXACT 17-texture contract)
# ---------------------------------------------------------------------------

SPECS = [
    ("cb_dust",       32, 32, gen_cb_dust),
    ("cb_boardwalk",  32, 32, gen_cb_boardwalk),
    ("cb_clap_red",   32, 32, gen_cb_clap_red),
    ("cb_clap_tan",   32, 32, gen_cb_clap_tan),
    ("cb_roof_red",   32, 32, gen_cb_roof_red),
    ("cb_roof_gold",  32, 32, gen_cb_roof_gold),
    ("cb_roof_wood",  32, 32, gen_cb_roof_wood),
    ("cb_saloon_dr",  32, 32, gen_cb_saloon_dr),
    ("cb_sign_ranch", 64, 32, gen_cb_sign_ranch),
    ("cb_sign_sal",   64, 32, gen_cb_sign_sal),
    ("cb_corral",     32, 32, gen_cb_corral),
    ("cb_hay",        32, 32, gen_cb_hay),
    ("cb_tower",      32, 32, gen_cb_tower),
    ("cb_coach",      32, 32, gen_cb_coach),
    ("cb_lantern",    32, 32, gen_cb_lantern),
    ("cb_loststone",  32, 32, gen_cb_loststone),
    ("cb_prairie",    32, 32, gen_cb_prairie),
]


def git_bytes(rev: str, rel: str) -> bytes:
    return subprocess.run(
        ["git", "-C", ROOT, "show", f"{rev}:{rel}"],
        check=True,
        capture_output=True,
    ).stdout


def write_preview_sheet(out_dir: str, entries: list[dict], parsed_out: dict):
    """Write a labeled visual inspection contact sheet of both 1x decoded DS and 4x HD layers."""
    os.makedirs(out_dir, exist_ok=True)
    tt = {t["name"]: t for t in parsed_out["textures"]}
    pp = {p["name"]: p for p in parsed_out["palettes"]}

    # Sheet: 17 rows -> [label | 1x decoded scaled 4x nearest | 4x HD native | 4x HD tiled 2x2 (128x128 preview)]
    row_h = 152
    sheet_w = 880
    sheet = Image.new("RGBA", (sheet_w, row_h * len(entries) + 32), (24, 22, 26, 255))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype(FONT_SANS_BOLD, 14) if os.path.exists(FONT_SANS_BOLD) else ImageFont.load_default()
    draw.text((16, 8), "Texture / Hash                |  DS 1x (4x nearest)  |  4x HD Native       |  2x2 Tiled (HD)", fill=(240, 220, 170, 255), font=font)

    for idx, e in enumerate(entries):
        y0 = 32 + idx * row_h
        name = e["name"]
        # Decode back straight from built NSBTX so we inspect exact DS pixels!
        rgba_rows, _ = nsbtx.decode(tt[name], pp[e["pal_name"]]["colors"])
        ds_im = Image.new("RGBA", (e["w"], e["h"]))
        dpx = ds_im.load()
        for y in range(e["h"]):
            for x in range(e["w"]):
                dpx[x, y] = rgba_rows[y][x]
        ds_up = ds_im.resize((e["w"] * 4, e["h"] * 4), Image.Resampling.NEAREST)
        hd_im = e["hd_im"]

        draw.text((12, y0 + 28), f"{name}\n{e['w']}x{e['h']} -> {e['w']*4}x{e['h']*4}\n{e['hash_hex']}", fill=(235, 230, 220, 255), font=font)
        # Paste DS 1x (scaled 4x nearest) and 4x HD
        if e["w"] == 32:
            sheet.paste(ds_up, (210, y0 + 12))
            sheet.paste(hd_im, (380, y0 + 12))
            # 2x2 tile shrunk to 128x128 to check seams
            t2 = Image.new("RGBA", (256, 256))
            for ty in (0, 128):
                for tx in (0, 128):
                    t2.paste(hd_im, (tx, ty))
            sheet.paste(t2.resize((128, 128), Image.Resampling.LANCZOS), (560, y0 + 12))
        else:
            sheet.paste(ds_up, (210, y0 + 12))
            sheet.paste(hd_im, (490, y0 + 12))
        draw.line([(0, y0 + row_h - 1), (sheet_w, y0 + row_h - 1)], fill=(60, 56, 66, 255))

    sheet_path = os.path.join(out_dir, "cowboy_sheet.png")
    sheet.save(sheet_path)
    print(f"Wrote preview contact sheet: {sheet_path}")


def main():
    parser = argparse.ArgumentParser(description="Build the Dual-Layer Cowboy Texture Pack.")
    parser.add_argument("--dry-run", action="store_true", help="Run all builds and checks without writing files")
    parser.add_argument("--preview", metavar="DIR", help="Write a labeled visual inspection contact sheet to DIR")
    args = parser.parse_args()

    # 1. Seed set 010 cleanly from git BASE_REV
    base_bytes = git_bytes(BASE_REV, BASE_SET_REL)
    base = nsbtx.parse(base_bytes)
    stock_t = {t["name"]: t for t in base["textures"]}
    stock_p = {p["name"]: p for p in base["palettes"]}

    fails: list[str] = []
    new_textures: list[dict] = []
    new_palettes: list[dict] = []
    entries: list[dict] = []
    seen_names: set[str] = set()
    seen_hashes: set[str] = set()

    for name, w, h, gen_fn in SPECS:
        pal_name = f"{name}_pl"
        if len(name) > NAME_MAX:
            fails.append(f"{name}: texture name exceeds {NAME_MAX} chars")
        if len(pal_name) > 16:
            fails.append(f"{name}: palette name '{pal_name}' exceeds 16-byte NNSG3dResName")
        if name in stock_t or name in seen_names:
            fails.append(f"{name}: texture name clash")
        if pal_name in stock_p or pal_name in seen_names:
            fails.append(f"{name}: palette name '{pal_name}' clash")
        seen_names.add(name)
        seen_names.add(pal_name)

        im_1x, im_4x, palette_16 = gen_fn()
        if im_1x.size != (w, h):
            fails.append(f"{name}: 1x image size {im_1x.size} != {(w, h)}")
        if im_4x.size != (w * 4, h * 4):
            fails.append(f"{name}: 4x image size {im_4x.size} != {(w * 4, h * 4)}")

        lv_img = pil_to_pltt16_image(im_1x, palette_16)
        t_dict, p_dict = nsbtx.encode_texture(name, lv_img, "pltt16", c0=0)
        assert t_dict["fmt"] == GX_TEXFMT_PLTT16
        assert t_dict["c0"] == 0
        assert p_dict["name"] == pal_name

        h_val = texpack_hash(t_dict["w"], t_dict["h"], GX_TEXFMT_PLTT16, t_dict["data"])
        h_hex = f"{h_val:016x}"
        if h_hex in seen_hashes:
            fails.append(f"{name}: duplicate TexturePack hash {h_hex}")
        if h_hex in EXISTING_TWINLEAF_HASHES:
            fails.append(f"{name}: hash {h_hex} collides with existing Twinleaf demo PNG")
        seen_hashes.add(h_hex)

        new_textures.append(t_dict)
        new_palettes.append(p_dict)
        entries.append({
            "name": name,
            "pal_name": pal_name,
            "w": w,
            "h": h,
            "tex_bytes": len(t_dict["data"]),
            "pal_bytes": len(p_dict["colors"]) * 2,
            "hash_hex": h_hex,
            "hd_im": im_4x.convert("RGBA"),
        })

    # Strip old offsets so nsbtx.build packs cleanly in list order
    for t in base["textures"]:
        t.pop("off", None)
    for p in base["palettes"]:
        p.pop("off", None)

    out_bytes = nsbtx.build(
        base["textures"] + new_textures,
        base["palettes"] + new_palettes,
        pal_flag=base["header"]["pal_flag"],
    )

    # 2. Strict round-trip verification via nsbtx.parse
    sb = nsbtx.parse(base_bytes)
    so = nsbtx.parse(out_bytes)
    ot = {t["name"]: t for t in so["textures"]}
    op = {p["name"]: p for p in so["palettes"]}

    for t in sb["textures"]:
        t2 = ot.get(t["name"])
        if not t2 or t2["data"] != t["data"] or (t2["fmt"], t2["w"], t2["h"], t2["c0"]) != (
            t["fmt"], t["w"], t["h"], t["c0"]
        ):
            fails.append(f"stock texture '{t['name']}' changed in output")
    for p in sb["palettes"]:
        p2 = op.get(p["name"])
        if not p2 or not p2["data"].startswith(p["data"]):
            fails.append(f"stock palette '{p['name']}' changed in output")
    if len(so["textures"]) != len(sb["textures"]) + len(SPECS):
        fails.append(f"texture count mismatch: {len(so['textures'])} != {len(sb['textures']) + len(SPECS)}")
    if len(so["palettes"]) != len(sb["palettes"]) + len(SPECS):
        fails.append(f"palette count mismatch: {len(so['palettes'])} != {len(sb['palettes']) + len(SPECS)}")

    for e in entries:
        t2 = ot.get(e["name"])
        p2 = op.get(e["pal_name"])
        if not t2 or t2["fmt"] != GX_TEXFMT_PLTT16 or t2["c0"] != 0 or (t2["w"], t2["h"]) != (e["w"], e["h"]):
            fails.append(f"new texture '{e['name']}' failed round-trip verification")
        if not p2:
            fails.append(f"new palette '{e['pal_name']}' missing in round-trip")
        # Re-verify FNV-1a hash straight from parsed output bytes
        rt_hex = f"{texpack_hash(t2['w'], t2['h'], t2['fmt'], t2['data']):016x}"
        if rt_hex != e["hash_hex"]:
            fails.append(f"new texture '{e['name']}' hash mismatch after round-trip: {rt_hex} != {e['hash_hex']}")

    vb = nsbtx.vram_usage(sb)
    vo = nsbtx.vram_usage(so)
    delta_vram = sum(vo) - sum(vb)
    if delta_vram > KIT_BUDGET:
        fails.append(f"kit VRAM +{delta_vram} B exceeds budget {KIT_BUDGET} B")
    if sum(vo) > VRAM_PROVEN:
        fails.append(f"total set 010 VRAM {sum(vo)} B exceeds proven ceiling {VRAM_PROVEN} B")

    # Report table
    print(f"Seeded set 010 from {BASE_REV}:{BASE_SET_REL} -> {OUT_SET_REL}")
    print(f"{'texture':14s} {'palette':16s} {'1x':6s} {'4x HD':7s} {'texB':>5s} {'palB':>4s}  {'fnv64 hash':16s}  hd png")
    print("-" * 112)
    for e in entries:
        rel_png = f"{TEXPACK_DIR_REL}/{e['hash_hex']}.png"
        print(
            f"{e['name']:14s} {e['pal_name']:16s} {e['w']:2d}x{e['h']:<3d} "
            f"{e['w']*4:3d}x{e['h']*4:<3d} {e['tex_bytes']:5d} {e['pal_bytes']:4d}  "
            f"{e['hash_hex']}  {rel_png}"
        )
    print("-" * 112)
    print(
        f"Textures: {len(sb['textures'])} stock + {len(SPECS)} cowboy = {len(so['textures'])} total | "
        f"Palettes: {len(sb['palettes'])} stock + {len(SPECS)} cowboy = {len(so['palettes'])} total"
    )
    print(
        f"VRAM: {sum(vb)} -> {sum(vo)} B "
        f"(texels {vb[0]} -> {vo[0]} B, palettes {vb[1]} -> {vo[1]} B; "
        f"+{delta_vram} B, kit budget {KIT_BUDGET} B, proven ceiling {VRAM_PROVEN} B)"
    )

    if fails:
        print("CHECKS FAILED:")
        for f in fails:
            print("  -", f)
        sys.exit(1)

    if args.preview:
        write_preview_sheet(args.preview, entries, so)

    if args.dry_run:
        print("Dry run complete: all checks passed (no files written).")
        return

    # 3. Write NSBTX and 17 4x HD RGBA PNGs (preserving existing Twinleaf demo PNGs)
    out_set_path = os.path.join(ROOT, OUT_SET_REL)
    with open(out_set_path, "wb") as f:
        f.write(out_bytes)
    print(f"Wrote {OUT_SET_REL} ({len(out_bytes)} bytes)")

    texpack_dir = os.path.join(ROOT, TEXPACK_DIR_REL)
    os.makedirs(texpack_dir, exist_ok=True)
    for e in entries:
        png_path = os.path.join(texpack_dir, f"{e['hash_hex']}.png")
        e["hd_im"].save(png_path, format="PNG", optimize=True)
    print(f"Wrote {len(entries)} 4x HD RGBA PNGs to {TEXPACK_DIR_REL}/")

    # 4. Verify written files on disk
    disk_parsed = nsbtx.parse(open(out_set_path, "rb").read())
    assert len(disk_parsed["textures"]) == len(sb["textures"]) + len(SPECS)
    assert len(disk_parsed["palettes"]) == len(sb["palettes"]) + len(SPECS)
    for e in entries:
        png_path = os.path.join(texpack_dir, f"{e['hash_hex']}.png")
        assert os.path.exists(png_path), f"missing {png_path}"
        with Image.open(png_path) as check_im:
            assert check_im.mode == "RGBA", f"{png_path} mode {check_im.mode} != RGBA"
            assert check_im.size == (e["w"] * 4, e["h"] * 4), f"{png_path} size {check_im.size}"
    for twin in EXISTING_TWINLEAF_HASHES:
        assert os.path.exists(os.path.join(texpack_dir, f"{twin}.png")), f"Twinleaf PNG missing: {twin}.png"
    print("ALL CHECKS PASSED.")


if __name__ == "__main__":
    main()
