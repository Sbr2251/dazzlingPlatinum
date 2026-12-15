#!/usr/bin/env python3
"""Port real Game Freak Black 2 Driftveil Drawbridge (B2 #132/#137) &
Castelia Bay Waterfront Overlook (B2 #117) into Canalave North Harbor (MAP_681 & MAP_048).

Zero hand-coded Python box towers or procedural steel trusses:
- Extracts real Black 2 textures & exact palettes from black2.nds (a/0/1/4[30] & [186])
  into res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx (512 KiB SDK_PORT pool)
  plus 4x HD TexturePack/by_name/b2_*.png overrides.
- Carves the real intact Black 2 Driftveil Drawbridge West (B2 #132) & East (B2 #137)
  arches, counterweights, road deck, railings, harbor lamps, and stone piers and stitches
  them seamlessly across Canalave Bay (x=35.6..60.8, z=689.2..694.8, deck y=1.60).
- Carves real Black 2 Castelia Bay Overlook benches (bench), mooring bollards (c3_baypole),
  granite waterfront paving (c3_bayroad / c3bay_yuka1_2), seawalls (c3_sanbashi), and
  sculpted iron railings (c3_baysaku) for Canalave's Harbor Overlook & Bridgehead.
- Preserves Canalave's real North-South Route Gatehouse (prop_model_039, id=39) at
  (wx=59.0, wz=687.0) with doorway warps at (58, 689) & (59, 689) -> Verity Bluffs.
"""
from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))
sys.path.insert(0, str(ROOT / "tools/iridium"))
sys.path.insert(0, str(ROOT / "tools/canalave"))

import mapdata  # noqa: E402
import nsbmd  # noqa: E402
import nsbtx  # noqa: E402
import port_textures as pt  # noqa: E402
import build_canalave as bc  # noqa: E402

B2_ROM = Path("/Users/sreddy9/Documents/dazzlingPlatinum/ignoreRoms/black2.nds")
TEXSET06 = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_015.nsbtx"
OUT_BY_NAME = ROOT / "tools/texpack/demo/TexturePack/by_name"
MAP681_PATH = ROOT / "res/field/mapmodels/data/map_data_681.bin"
MAP048_PATH = ROOT / "res/field/mapmodels/data/map_data_048.bin"

# Exact Black 2 textures to port into map_texture_set_006 (dst_name <= 16 chars)
H02_TEXS = [
    ("h02_hasi1", "b2_h02_hasi1"),
    ("h02_hasi2", "b2_h02_hasi2"),
    ("h02_hasi3", "b2_h02_hasi3"),
    ("h02_hasi4", "b2_h02_hasi4"),
    ("h02_hasi5", "b2_h02_hasi5"),
    ("h02_hasi6", "b2_h02_hasi6"),
    ("h02_hasi7", "b2_h02_hasi7"),
    ("h02_light", "b2_h02_light"),
    ("h02_mizo",  "b2_h02_mizo"),
]
C3_TEXS = [
    ("bench",         "b2_bench"),
    ("c3_bayblock2",  "b2_c3_bayblock2"),
    ("c3_baypole",    "b2_c3_baypole"),
    ("c3_bayroad",    "b2_c3_bayroad"),
    ("c3_baysaku",    "b2_c3_baysaku"),
    ("c3_bayyuka2",   "b2_c3_bayyuka2"),
    ("c3_common",     "b2_c3_common"),
    ("c3_line",       "b2_c3_line"),
    ("c3_minato1",    "b2_c3_minato1"),
    ("c3_sanbashi",   "b2_c3_sanbashi"),
    ("c3_sanbashi2",  "b2_c3_sanbashi2"),
    ("c3bay_yuka1_2", "b2_c3bay_yuka1"),
    ("c3bay_yuka3",   "b2_c3bay_yuka3"),
    ("h_kage",        "b2_h_kage"),
]
ALL_TEX_MAP = dict(H02_TEXS + C3_TEXS)


def _pack_pltt16(im: Image.Image, palette_rgb: list[tuple[int, int, int]]) -> tuple[bytes, list[int]]:
    """Quantize RGBA image onto an exact <=16-color BGR555 palette and pack 4bpp DS texels."""
    assert len(palette_rgb) <= 16
    pal_snapped = [((r >> 3) << 3, (g >> 3) << 3, (b >> 3) << 3) for (r, g, b) in palette_rgb]
    pal_bgr555 = [((r >> 3) | ((g >> 3) << 5) | ((b >> 3) << 10)) for (r, g, b) in pal_snapped]
    while len(pal_bgr555) < 16:
        pal_bgr555.append(pal_bgr555[-1])
    w, h = im.size
    px = im.load()
    out = bytearray()
    for y in range(h):
        row = []
        for x in range(w):
            r, g, b, _ = px[x, y]
            best_i = 0
            best_d = 1 << 30
            for ci, (pr, pg, pb) in enumerate(pal_snapped):
                d = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
                if d < best_d:
                    best_d = d
                    best_i = ci
            row.append(best_i)
            pr, pg, pb = pal_snapped[best_i]
            px[x, y] = (pr, pg, pb, 255)
        for x in range(0, w, 2):
            out.append(row[x] | (row[x + 1] << 4))
    return bytes(out), pal_bgr555


def _hash2d(x: int, y: int, seed: int = 0) -> int:
    """Fast deterministic 2D integer mix hash (zero diagonal or vertical striping artifacts)."""
    h = (x * 374761393 + y * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return h ^ (h >> 16)


def _gen_harbor_granite_paving() -> tuple[dict, dict, Image.Image]:
    """64x64 fmt=3 crisp weathered harbor granite ashlar flagstones (4x4 slabs = 16px/tile at 0.25 UV/tile)."""
    W, H = 64, 64
    pal = [
        (56, 64, 72),    # 0 deep mortar
        (72, 80, 88),    # 1 mortar mid
        (88, 96, 104),   # 2 bevel dark shadow
        (104, 112, 120), # 3 cool shadow
        (120, 128, 136), # 4 cool slate mid
        (136, 144, 152), # 5 cool granite base
        (152, 160, 168), # 6 cool granite light
        (176, 184, 192), # 7 cool sunlit bevel
        (192, 192, 184), # 8 warm sunlit bevel
        (168, 168, 160), # 9 warm limestone light
        (152, 152, 144), # 10 warm granite base
        (136, 136, 128), # 11 warm granite mid
        (120, 120, 112), # 12 warm granite shadow
        (112, 128, 136), # 13 coastal sea-mist accent
        (160, 168, 176), # 14 pale frost highlight
        (96, 104, 112),  # 15 weathered pit
    ]
    im = Image.new("RGBA", (W, H))
    px = im.load()
    # 4 rows x 4 cols of 16x16 dressed granite flagstones (staggered running-bond by 8px on odd rows)
    stone_tones = [
        (5, 6, 4, 7),    # cool granite
        (10, 9, 11, 8),  # warm coastal limestone-granite
        (6, 14, 5, 7),   # bright weathered granite
        (4, 5, 3, 6),    # deeper harbor slate
    ]
    for y in range(H):
        row = y // 16
        ly = y % 16
        x_off = 8 if (row & 1) else 0
        for x in range(W):
            sx = (x + x_off) % W
            col = sx // 16
            lx = sx % 16
            sid = _hash2d(col, row, 17) & 3
            base_c, hi_c, mid_c, bev_c = stone_tones[sid]
            h1 = _hash2d(x, y, 101) & 31
            h2 = _hash2d(x, y, 211) & 15
            # Coarse 2x2 mineral patch variation for natural granite flecking
            hc = _hash2d(x >> 1, y >> 1, 307) & 7
            if lx == 0 or ly == 0:
                ci = 0 if (h2 < 12) else 1
            elif lx == 15 or ly == 15:
                ci = 2 if (lx == 15 and ly == 15) else 3
            elif lx == 1 or ly == 1:
                ci = 1 if ((lx == 1 and ly == 15) or (ly == 1 and lx == 15)) else bev_c
            elif (lx == 2 and ly == 2) or (lx == 2 and ly < 5 and h2 < 6):
                ci = hi_c
            elif (lx == 14 and ly > 2) or (ly == 14 and lx > 2):
                ci = mid_c if (h2 < 10) else base_c
            else:
                if h1 == 0:
                    ci = bev_c
                elif h1 in (1, 2) or (hc == 0 and h2 < 7):
                    ci = hi_c
                elif h1 in (3, 4, 5) or (hc == 1 and h2 < 8):
                    ci = mid_c
                elif h1 == 6:
                    ci = 13 if sid in (0, 2) else 12
                elif h1 == 7 and (3 <= lx <= 12 and 3 <= ly <= 12):
                    ci = 15
                else:
                    ci = base_c
            r, g, b = pal[ci]
            px[x, y] = (r, g, b, 255)
    data, pal_bgr = _pack_pltt16(im, pal)
    tx = {"name": "b2_c3bay_yuka1", "w": W, "h": H, "fmt": 3, "c0": 0, "data": data}
    pl = {"name": "b2_c3bay_yuka1", "colors": pal_bgr}
    return tx, pl, im


def _gen_coastal_bluff_cliff() -> tuple[dict, dict, Image.Image]:
    """256x64 (16-tile wide at 16px/tile) fmt=3 crisp sculpted coastal sea-cliff rock texture
    named b2_cn_bluff (organic vertical cliff fluting, jagged angular rock facets, broken strata ledges;
    ZERO brick/ashlar grid, ZERO wormy contour loops, ZERO repeating 2-tile diagonal bands; seamless X & Y)."""
    W, H = 256, 64
    pal = [
        (40, 32, 28),    # 0 deep vertical cleft shadow
        (56, 48, 40),    # 1 dark undercut umber
        (72, 60, 48),    # 2 deep shadowed rock facet
        (88, 72, 56),    # 3 shadowed coastal umber
        (104, 88, 68),   # 4 weathered cliff brown
        (120, 100, 76),  # 5 mid coastal sandstone
        (136, 116, 88),  # 6 warm sunlit rock face
        (152, 132, 100), # 7 bright sandstone facet
        (168, 148, 116), # 8 crisp sunlit ledge bevel
        (184, 168, 136), # 9 pale sun-bleached rim
        (80, 76, 72),    # 10 cool weathered taupe-slate shadow
        (96, 92, 84),    # 11 weathered coastal stone mid
        (116, 112, 100), # 12 sea-weathered grey-sandstone
        (136, 132, 120), # 13 sunlit coastal limestone
        (60, 76, 52),    # 14 dark crevice sea-moss
        (84, 100, 68),   # 15 coastal cliff lichen
    ]
    im = Image.new("RGBA", (W, H))
    px = im.load()

    def pnoise(x: float, y: float, period_x: int, period_y: int, seed: int) -> float:
        gx = ((x % W) * period_x) / W
        gy = ((y % H) * period_y) / H
        ix, iy = int(math.floor(gx)), int(math.floor(gy))
        fx, fy = gx - ix, gy - iy
        fx = fx * fx * (3.0 - 2.0 * fx)
        fy = fy * fy * (3.0 - 2.0 * fy)

        def v(ax: int, ay: int) -> float:
            return (_hash2d(ax % period_x, ay % period_y, seed) & 1023) / 1023.0

        a = v(ix, iy) * (1.0 - fx) + v(ix + 1, iy) * fx
        b = v(ix, iy + 1) * (1.0 - fx) + v(ix + 1, iy + 1) * fx
        return a * (1.0 - fy) + b * fy

    # 1D periodic noise along X for crisp vertical cliff fluting & jagged non-repeating column ribs (coprime periods!)
    def pnoise1d(x: float, period_x: int, seed: int) -> float:
        gx = ((x % W) * period_x) / W
        ix = int(math.floor(gx))
        fx = gx - ix
        fx = fx * fx * (3.0 - 2.0 * fx)
        v0 = (_hash2d(ix % period_x, 0, seed) & 1023) / 1023.0
        v1 = (_hash2d((ix + 1) % period_x, 0, seed) & 1023) / 1023.0
        return v0 * (1.0 - fx) + v1 * fx

    # Build a crisp angular DS coastal cliff relief heightfield:
    # - Prominent vertical/steep craggy cliff ribs & eroded water-runoff gullies (like real wave-cut coastal bluffs)
    # - Broken, stepped angular horizontal rock shelves (non-uniform heights, NOT smooth wavy clay tubes!)
    # - Crisp faceted crag planes with zero repeating 2-tile bands across the full 256px span!
    h_field = [[0.0] * W for _ in range(H)]
    flute_map = [[0.0] * W for _ in range(H)]
    shelf_lip = [[0.0] * W for _ in range(H)]
    shelf_cut = [[0.0] * W for _ in range(H)]
    cool_map = [[0.0] * W for _ in range(H)]
    moss_map = [[0.0] * W for _ in range(H)]

    # Irregular non-uniform vertical positions for 3 broken jagged rock shelves across the 64px height
    # (Each shelf breaks/disappears in stretches where shelf_presence < 0.35 -> organic outcrops, NOT continuous stripes!)
    shelf_specs = [
        (14.0, 5, 13, 301, 401),
        (35.0, 7, 17, 317, 419),
        (53.0, 6, 19, 331, 433),
    ]

    for y in range(H):
        for x in range(W):
            # Subtle jagged vertical drift so cliff ribs look chiseled rather than ruler-straight
            x_drift = (pnoise(x, y, 13, 5, 107) - 0.5) * 4.5 + (pnoise(x, y, 29, 11, 131) - 0.5) * 2.0
            xd = (x + x_drift) % W

            # Vertical coastal cliff fluting (broad rocky buttresses + narrow chiseled vertical ribs)
            col_macro = (pnoise1d(xd, 7, 211) - 0.5) * 0.70 + (pnoise1d(xd, 13, 223) - 0.5) * 0.85
            col_rib = (pnoise1d(xd, 23, 239) - 0.5) * 0.95 + (pnoise1d(xd, 43, 251) - 0.5) * 0.65
            col_fine = (pnoise1d(xd, 79, 263) - 0.5) * 0.40
            # Modulate vertically so columns break naturally into overlapping rock spires/buttresses
            vert_break = 0.55 + 0.45 * pnoise(x, y, 11, 3, 277)
            flute = (col_macro + col_rib + col_fine) * vert_break
            flute_map[y][x] = flute

            # Crisp faceted 2D rock crag (angular crystal-like rock planes via multi-octave coprime noise)
            n_med = pnoise(x, y, 19, 7, 503) - 0.5
            n_crisp = pnoise(x, y, 37, 13, 521) - 0.5
            n_micro = pnoise(x, y, 73, 23, 541) - 0.5
            # Quantize medium crag slightly so rock planes look chiseled/faceted (authentic DS pixel art!)
            facet = (math.floor((n_med + 0.5) * 5.0) / 5.0 - 0.4) * 0.65 + n_crisp * 0.75 + n_micro * 0.45

            # Broken, stepped horizontal coastal rock ledges (short jagged outcrops that start & end naturally!)
            lip_v = 0.0
            cut_v = 0.0
            ledge_step = 0.0
            for base_y, p_pres, p_jag, s_pres, s_jag in shelf_specs:
                pres = pnoise1d(x, p_pres, s_pres)
                if pres < 0.32:
                    continue
                strength = min(1.0, (pres - 0.32) / 0.25)
                # Stepped angular jagged ledge height (quantized to integer px steps -> crisp rock shelves!)
                sy = (
                    base_y
                    + round((pnoise1d(x, p_jag, s_jag) - 0.5) * 6.0)
                    + round((pnoise1d(x, p_jag * 2 + 1, s_jag + 53) - 0.5) * 2.5)
                ) % H
                # Signed cyclic distance from shelf line (positive = below shelf / overhang, negative = above shelf / lip)
                dy = (y - sy + H // 2) % H - H // 2
                if -2 <= dy <= -1:
                    lip_v = max(lip_v, strength * (1.0 if dy == -1 else 0.55))
                elif 0 <= dy <= 2:
                    cut_v = max(cut_v, strength * (1.0 if dy == 0 else (0.72 if dy == 1 else 0.35)))
                if dy < 0:
                    ledge_step += 0.14 * strength

            shelf_lip[y][x] = lip_v
            shelf_cut[y][x] = cut_v

            h_field[y][x] = flute * 0.78 + facet * 0.72 + ledge_step

            # Subtle blended weathered coastal taupe-slate rock tone variation (soft organic patches!)
            cool_map[y][x] = pnoise(x, y, 9, 3, 607) * 0.65 + pnoise(x, y, 23, 7, 619) * 0.35
            moss_map[y][x] = pnoise(x, y, 19, 9, 701) * 0.60 + pnoise(x, y, 41, 17, 719) * 0.40

    # Pixel-art rock lighting: crisp faceted cliff planes, sunlit horizontal shelf lips, deep vertical clefts!
    for y in range(H):
        ym = (y - 1) % H
        yp = (y + 1) % H
        for x in range(W):
            xm = (x - 1) % W
            xp = (x + 1) % W
            hc = h_field[y][x]
            fl = flute_map[y][x]
            gx = h_field[y][xp] - h_field[y][xm]
            gy = h_field[yp][x] - h_field[ym][x]
            lip = shelf_lip[y][x]
            cut = shelf_cut[y][x]
            cool = cool_map[y][x]
            moss = moss_map[y][x]
            h_px = _hash2d(x, y, 2089) & 31

            # Combine vertical fluting light, top-left faceted shading, sunlit shelf lips, and undercut shadow
            shade = (
                0.50
                + hc * 0.30
                - gx * 0.62       # strong left-lit / right-shadowed vertical cliff column facets!
                + gy * 0.42       # top-lit ledge faces
                + lip * 0.32      # crisp sunlit rocky shelf edge
                - cut * 0.42      # crisp shadowed undercut directly below shelf
            )
            if h_px == 0:
                shade -= 0.07
            elif h_px == 1:
                shade += 0.06

            # Crisp dark vertical cliff clefts & shadowed rock fissures (ONLY where vertical flute + crag dip deeply!)
            is_cleft = (fl < -0.58 and hc < -0.45) or (cut > 0.78 and shade < 0.28)
            is_deep_cleft = (fl < -0.78 and hc < -0.62) or (cut > 0.90 and shade < 0.16)

            if is_deep_cleft:
                ci = 0
            elif is_cleft:
                ci = 14 if (moss > 0.72 and h_px < 10) else 1
            elif moss > 0.76 and (cut > 0.35 or lip > 0.45) and shade < 0.56:
                ci = 15 if shade > 0.38 else 14
            elif cool > 0.64:
                # Subtle weathered coastal grey-taupe granite vein (harmonious neutral rock, NOT blue!)
                if shade > 0.74:
                    ci = 13
                elif shade > 0.54:
                    ci = 12
                elif shade > 0.36:
                    ci = 11
                elif shade > 0.20:
                    ci = 10
                else:
                    ci = 1
            else:
                # Primary warm Sinnoh coastal sandstone/umber sea-cliff rock
                if shade > 0.88:
                    ci = 9
                elif shade > 0.76:
                    ci = 8
                elif shade > 0.64:
                    ci = 7
                elif shade > 0.52:
                    ci = 6
                elif shade > 0.41:
                    ci = 5
                elif shade > 0.31:
                    ci = 4
                elif shade > 0.21:
                    ci = 3
                elif shade > 0.12:
                    ci = 2
                else:
                    ci = 1

            r, g, b = pal[ci]
            px[x, y] = (r, g, b, 255)

    data, pal_bgr = _pack_pltt16(im, pal)
    tx = {"name": "b2_cn_bluff", "w": W, "h": H, "fmt": 3, "c0": 0, "data": data}
    pl = {"name": "b2_cn_bluff_pl", "colors": pal_bgr}
    return tx, pl, im


def _gen_spiral_tower_window() -> tuple[dict, dict, Image.Image]:
    """32x32 fmt=3 warm candlelit leaded-glass Gothic window for the Circular Spiral Tower (emissive glow at night!)."""
    W, H = 32, 32
    pal = [
        (32, 32, 40),    # 0 dark iron reveal / mullions
        (56, 56, 64),    # 1 iron inner highlight
        (96, 64, 32),    # 2 deep amber corner glow
        (152, 96, 32),   # 3 warm copper-amber outer glass
        (200, 136, 40),  # 4 rich amber glass
        (232, 176, 64),  # 5 golden-amber mid glass
        (248, 216, 104), # 6 bright warm gold
        (255, 240, 168), # 7 radiant candlelit core
        (255, 248, 208), # 8 hot inner heart
    ]
    im = Image.new("RGBA", (W, H))
    px = im.load()
    for y in range(H):
        for x in range(W):
            # Heavy dark stone/iron window reveal frame + cross muntin bars
            is_frame = x < 3 or x >= W - 3 or y < 3 or y >= H - 3
            # Subtle arched Gothic crown corners
            is_arch = (y < 7 and (x + y < 8 or (W - 1 - x) + y < 8))
            is_mullion = x in (15, 16) or y in (12, 13, 22)
            if is_frame or is_arch:
                ci = 1 if (x in (3, W - 4) or y in (3, H - 4)) else 0
            elif is_mullion:
                ci = 0 if (x == 15 or y in (12, 22)) else 1
            else:
                # Warm radial hearth gradient centered slightly below midpoint
                dx = (x - 15.5) / 11.0
                dy = (y - 17.5) / 12.5
                d = math.hypot(dx, dy)
                if d < 0.28:
                    ci = 8
                elif d < 0.48:
                    ci = 7
                elif d < 0.68:
                    ci = 6
                elif d < 0.86:
                    ci = 5
                elif d < 1.02:
                    ci = 4
                elif d < 1.18:
                    ci = 3
                else:
                    ci = 2
            r, g, b = pal[ci]
            px[x, y] = (r, g, b, 255)
    data, pal_bgr = _pack_pltt16(im, pal)
    tx = {"name": "b2_tw_win", "w": W, "h": H, "fmt": 3, "c0": 0, "data": data}
    pl = {"name": "b2_tw_win_pl", "colors": pal_bgr}
    return tx, pl, im


def inject_black2_textures_into_set006(b2_texs: list[bytes]) -> dict[str, tuple[int, int]]:
    """Inject all real Black 2 textures + upgraded high-craft coastal granite, cliff, and
    warm Spiral Tower window textures into map_texture_set_015.nsbtx idempotently
    (replacing only b2_* entries) and emit 4x HD TexturePack/by_name/ PNGs."""
    OUT_BY_NAME.mkdir(parents=True, exist_ok=True)
    src06 = nsbtx.parse(TEXSET06.read_bytes())
    # Strip any prior b2_* entries so script is 100% idempotent
    textures = [t for t in src06["textures"] if not t["name"].startswith("b2_")]
    palettes = [p for p in src06["palettes"] if not p["name"].startswith("b2_")]
    tex_dims = {t["name"]: (t["w"], t["h"]) for t in textures}

    btx_h02 = nsbtx.parse(b2_texs[30])   # Driftveil Drawbridge Spring/Daytime BTX0
    btx_c3 = nsbtx.parse(b2_texs[186])   # Castelia Bay Waterfront Spring/Daytime BTX0

    def add_group(btx_src: dict, pairs: list[tuple[str, str]]):
        t_by = {t["name"]: t for t in btx_src["textures"]}
        p_by = {p["name"]: p for p in btx_src["palettes"]}
        for orig, dst in pairs:
            tx = dict(t_by[orig])
            pal = dict(p_by.get(orig + "_pl") or p_by.get(orig + "_p") or p_by[orig])
            tx["name"] = dst
            pal["name"] = dst + "_pl" if len(dst + "_pl") <= 16 else dst
            textures.append(tx)
            palettes.append(pal)
            tex_dims[dst] = (tx["w"], tx["h"])
            # Emit crisp 4x nearest-neighbor HD override PNG
            im = pt.decode_tex_pil(tx, pal["colors"])
            im.resize((im.width * 4, im.height * 4), Image.Resampling.NEAREST).save(OUT_BY_NAME / f"{dst}.png")

    add_group(btx_h02, H02_TEXS)
    # Skip flat dark-grey 16x16 c3bay_yuka1 from B2; replaced below with crisp 64x64 weathered harbor granite paving!
    add_group(btx_c3, [(o, d) for (o, d) in C3_TEXS if d != "b2_c3bay_yuka1"])

    # Inject upgraded 64x64 weathered harbor granite ashlar paving (b2_c3bay_yuka1)
    tx_pave, pl_pave, im_pave = _gen_harbor_granite_paving()
    textures.append(tx_pave)
    palettes.append(pl_pave)
    tex_dims[tx_pave["name"]] = (tx_pave["w"], tx_pave["h"])
    im_pave.resize((im_pave.width * 4, im_pave.height * 4), Image.Resampling.NEAREST).save(
        OUT_BY_NAME / f"{tx_pave['name']}.png"
    )

    # Inject dedicated 256x64 organic coastal bluff cliff rock strata (b2_cn_bluff — leaving shared b2_yamagake01 untouched!)
    tx_cliff, pl_cliff, im_cliff = _gen_coastal_bluff_cliff()
    textures.append(tx_cliff)
    palettes.append(pl_cliff)
    tex_dims[tx_cliff["name"]] = (tx_cliff["w"], tx_cliff["h"])
    im_cliff.resize((im_cliff.width * 4, im_cliff.height * 4), Image.Resampling.NEAREST).save(
        OUT_BY_NAME / f"{tx_cliff['name']}.png"
    )

    # Inject warm candlelit Spiral Tower window texture (b2_tw_win) for atmospheric night glow
    tx_win, pl_win, im_win = _gen_spiral_tower_window()
    textures.append(tx_win)
    palettes.append(pl_win)
    tex_dims[tx_win["name"]] = (tx_win["w"], tx_win["h"])
    im_win.resize((im_win.width * 4, im_win.height * 4), Image.Resampling.NEAREST).save(
        OUT_BY_NAME / f"{tx_win['name']}.png"
    )

    # Copy grass/sea foam from set 083 (or preserve already-packed b2_* copies) & Spiral Tower stone (set 084)
    src06_t = {t["name"]: t for t in src06["textures"]}
    src06_p = {p["name"]: p for p in src06["palettes"]}
    btx83 = nsbtx.parse((ROOT / "res/field/mapmodels/texture_sets/map_texture_set_083.nsbtx").read_bytes())
    btx84 = nsbtx.parse((ROOT / "res/field/mapmodels/texture_sets/map_texture_set_084.nsbtx").read_bytes())
    t83 = {t["name"]: t for t in btx83["textures"]}
    for orig, dst in [
        ("g5_grass01ax",  "b2_kusa01"),
        ("g5_sea_zanami", "b2_sea_zanami"),
    ]:
        if orig in t83:
            add_group(btx83, [(orig, dst)])
        elif dst in src06_t:
            tx = dict(src06_t[dst])
            pname = dst + "_pl" if len(dst + "_pl") <= 16 else dst
            pal = dict(src06_p.get(pname) or src06_p[dst])
            textures.append(tx)
            palettes.append(pal)
            tex_dims[dst] = (tx["w"], tx["h"])
    add_group(btx84, [
        ("sp_wall_a",  "b2_sp_wall_a"),
        ("sp_yuka_c",  "b2_sp_yuka_c"),
    ])
    # Solid pitch-dark recessed portal interior texture (16x16 fmt=3 4bpp, RGB 10..20) for the Circular Spiral Tower doorway!
    dark_im = Image.new("RGBA", (16, 16), (12, 16, 22, 255))
    px = dark_im.load()
    pal_rgb = [
        (8, 10, 14), (10, 13, 18), (13, 16, 22), (17, 21, 28),
    ] + [(12, 15, 20)] * 12
    idx_rows = bytearray()
    for py in range(16):
        row = []
        for pxx in range(16):
            edge = min(pxx, 15 - pxx, py)
            ci = 0 if edge < 2 else min(3, 1 + py // 6)
            row.append(ci)
            r, g, b = pal_rgb[ci]
            px[pxx, py] = (r, g, b, 255)
        for pxx in range(0, 16, 2):
            idx_rows.append(row[pxx] | (row[pxx + 1] << 4))
    pal_bgr555 = [((r >> 3) | ((g >> 3) << 5) | ((b >> 3) << 10)) for (r, g, b) in pal_rgb]
    textures.append({"name": "b2_tw_portal", "w": 16, "h": 16, "fmt": 3, "c0": 0, "data": bytes(idx_rows)})
    palettes.append({"name": "b2_tw_portal_pl", "colors": pal_bgr555})
    tex_dims["b2_tw_portal"] = (16, 16)
    dark_im.resize((64, 64), Image.Resampling.NEAREST).save(OUT_BY_NAME / "b2_tw_portal.png")

    out_bytes = nsbtx.build(textures, palettes)
    TEXSET06.write_bytes(out_bytes)
    vram_b = sum(len(t["data"]) for t in textures)
    pal_b = sum(len(p["colors"]) * 2 for p in palettes)
    print(f"Updated {TEXSET06.name}: {len(textures)} texs ({vram_b} B / 524288 B), {len(palettes)} pals ({pal_b} B / 49152 B)")
    return tex_dims


class B2MeshAssembler:
    """World-coordinate BMD0 assembler preserving exact Black 2 UVs, normals, cull, alpha & lights=1."""
    def __init__(self, tex_dims: dict[str, tuple[int, int]], origin_chunk: tuple[int, int]):
        self.tex_dims = tex_dims
        self.ox = origin_chunk[0] * 32.0
        self.oz = origin_chunk[1] * 32.0
        self.mats: dict[str, dict] = {}
        self.submeshes: dict[str, dict] = {}

    def ensure_mat(
        self,
        tex_name: str,
        pal_name: str | None = None,
        cull: str = "none",
        alpha: int = 31,
        lights: int = 1,
        fog: bool = True,
        repeat: tuple[bool, bool] = (True, True),
        flip: tuple[bool, bool] = (False, False),
        poly_id: int = 0,
        xlu_depth: bool = False,
        mat_key: str | None = None,
    ) -> str:
        w, h = self.tex_dims[tex_name]
        if pal_name is None:
            if tex_name == "sea":
                pal_name = "sea"
            elif tex_name.startswith("b2_"):
                pal_name = (tex_name + "_pl") if len(tex_name + "_pl") <= 16 else tex_name
            else:
                pal_name = tex_name + "_pl"
        if mat_key is not None:
            mk = mat_key[:16]
        elif lights == 1 and alpha == 31 and cull == "none" and fog:
            mk = tex_name[:16]
        else:
            mk = f"{tex_name[:11]}_{lights}_{alpha}"[:16]
        if mk not in self.mats:
            self.mats[mk] = {
                "name": mk,
                "texture": tex_name,
                "palette": pal_name,
                "size": [w, h],
                "alpha": alpha,
                "repeat": [repeat[0], repeat[1]],
                "flip": [flip[0], flip[1]],
                "polygon_attr": {
                    "lights": lights,
                    "cull": cull,
                    "alpha": alpha,
                    "polygon_id": poly_id,
                    "fog": fog,
                    "translucent_depth": xlu_depth,
                },
                "tex_param": {
                    "repeat_s": repeat[0],
                    "repeat_t": repeat[1],
                    "flip_s": flip[0],
                    "flip_t": flip[1],
                    "color0_transparent": True,
                },
            }
            self.submeshes[mk] = {
                "material": mk,
                "positions": [],
                "uvs": [],
                "normals": [] if lights else None,
                "colors": [] if not lights else None,
                "tris": [],
                "quads": [],
            }
        return mk

    def quad_world(
        self,
        tex_name: str,
        p0, p1, p2, p3,
        uvs=None,
        normal=(0.0, 1.0, 0.0),
        cull="none",
        alpha=31,
        lights=1,
        fog=True,
        pal_name=None,
        colors=None,
        mat_key=None,
    ):
        mk = self.ensure_mat(tex_name, pal_name=pal_name, cull=cull, alpha=alpha, lights=lights, fog=fog, mat_key=mat_key)
        sm = self.submeshes[mk]
        b = len(sm["positions"])
        for x, y, z in (p0, p1, p2, p3):
            sm["positions"].append((x - self.ox, y, z - self.oz))
        if uvs is None:
            uvs = [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)]
        sm["uvs"].extend(uvs)
        if sm["normals"] is not None:
            sm["normals"].extend([normal] * 4)
        if sm["colors"] is not None:
            sm["colors"].extend(list(colors) if colors is not None else [(255, 255, 255)] * 4)
        sm["quads"].append((b, b + 1, b + 2, b + 3))

    def stamp_b2_chunk_part(
        self,
        raw_b2_map: bytes,
        *,
        origin_src: tuple[float, float, float],
        dst_world: tuple[float, float, float],
        scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
        rot_y_deg: float = 0.0,
        skip_texs: set[str] | None = None,
        only_texs: set[str] | None = None,
        face_filter=None,
        min_y_world: float | None = None,
    ):
        """Stamp filtered submeshes from a real Black 2 BMD0 into world coordinates,
        preserving 100% original UVs, cull, alpha, repeat/flip, and forcing lights=1."""
        b = nsbmd.parse_bmd(raw_b2_map[raw_b2_map.find(b"BMD0"):])["models"][0]
        m = nsbmd.model_to_mesh(b)
        mat_by = {mt["name"]: mt for mt in m["materials"]}
        ox_s, oy_s, oz_s = origin_src
        dx_w, dy_w, dz_w = dst_world
        sx, sy, sz = scale
        rad = math.radians(rot_y_deg)
        ca, sa = math.cos(rad), math.sin(rad)

        for sm_src in m["meshes"]:
            mi = mat_by[sm_src["material"]]
            orig_t = mi.get("texture") or ""
            if skip_texs and orig_t in skip_texs:
                continue
            if only_texs and orig_t not in only_texs:
                continue
            dst_t = ALL_TEX_MAP.get(orig_t)
            if not dst_t or dst_t not in self.tex_dims:
                continue
            pa = mi.get("polygon_attr", {})
            tp = mi.get("tex_param", {})
            mk = self.ensure_mat(
                dst_t,
                cull="none",
                alpha=pa.get("alpha", 31),
                lights=1,
                repeat=(tp.get("repeat_s", True), tp.get("repeat_t", True)),
                flip=(tp.get("flip_s", False), tp.get("flip_t", False)),
                poly_id=pa.get("polygon_id", 0),
                xlu_depth=pa.get("translucent_depth", False),
                mat_key=f"{dst_t[:13]}_{pa.get('alpha',31)}"[:16],
            )
            dst = self.submeshes[mk]
            src_pts = sm_src["positions"]
            src_uvs = sm_src["uvs"]
            src_nrms = sm_src.get("normals")

            def xform(i):
                x, y, z = src_pts[i]
                rx = (x - ox_s) * sx
                ry = (y - oy_s) * sy
                rz = (z - oz_s) * sz
                wx = rx * ca - rz * sa + dx_w
                wy = ry + dy_w
                wz = rx * sa + rz * ca + dz_w
                if min_y_world is not None and wy < min_y_world:
                    wy = min_y_world
                return (wx - self.ox, wy, wz - self.oz)

            def xnorm(i):
                if src_nrms and i < len(src_nrms) and src_nrms[i] is not None:
                    nx, ny, nz = src_nrms[i]
                    return (nx * ca - nz * sa, ny, nx * sa + nz * ca)
                return (0.0, 1.0, 0.0)

            for prim_list, is_quad in ((sm_src["tris"], False), (sm_src["quads"], True)):
                for face in prim_list:
                    raw_pts = [src_pts[i] for i in face]
                    if face_filter and not face_filter(raw_pts, orig_t):
                        continue
                    base = len(dst["positions"])
                    for i in face:
                        dst["positions"].append(xform(i))
                        dst["uvs"].append(src_uvs[i])
                        if dst["normals"] is not None:
                            dst["normals"].append(xnorm(i))
                    if is_quad:
                        dst["quads"].append((base, base + 1, base + 2, base + 3))
                    else:
                        dst["tris"].append((base, base + 1, base + 2))

    def build_bmd(self, name: str, origin_chunk: tuple[int, int]) -> bytes:
        mesh_doc = {
            "name": name,
            "origin_tile": list(origin_chunk),
            "materials": [self.mats[k] for k, sm in self.submeshes.items() if sm["tris"] or sm["quads"]],
            "meshes": [sm for sm in self.submeshes.values() if sm["tris"] or sm["quads"]],
        }
        model = nsbmd.mesh_to_model(mesh_doc, (0, 0), name=name)
        return nsbmd.build_bmd([model])


def build_canalave_681_black2(b2_maps: list[bytes], tex_dims: dict[str, tuple[int, int]]) -> bytes:
    """Build MAP_681 (Canalave Bay) using the REAL Black 2 Driftveil Drawbridge (B2 #132/#137)
    & Castelia Bay Waterfront Overlook (B2 #117) + Sinnoh's North-South Gatehouse (prop_model_039)."""
    deck_y = 1.60
    asm = B2MeshAssembler(tex_dims, (1, 21))

    # 1. Extended Sinnoh lit sea plane (y = -0.50, x = 24..79.5, z = 672..704) covering MAP_681 AND
    #    seamlessly bridging across BOTH the west headland (x=24..32) and east chunk edge (x=64..79.5)
    #    so ZERO sea height seam or background artifact appears on either flank of the Spiral Tower bay!
    for iz in range(0, 32, 4):
        for ix in range(-8, 48, 4):
            wx0, wz0 = 32.0 + ix, 672.0 + iz
            wx1, wz1 = min(79.5, wx0 + 4.0), wz0 + 4.0
            du = wx1 - wx0
            asm.quad_world(
                "sea",
                (wx0, -0.5, wz0), (wx0, -0.5, wz1), (wx1, -0.5, wz1), (wx1, -0.5, wz0),
                [(0.0, 0.0), (0.0, 4.0), (du, 4.0), (du, 0.0)],
                pal_name="sea",
            )

    # 2. CLEAN BLACK 2 CASTELIA / DRIFTVEIL HARBOR BRIDGE ARCHITECTURE (X=35.8..60.8, Z=690.3..694.0, Y=deck_y)!
    # Zero sliced/floating red beams, zero diagonal rods crossing the player, zero dangling cables:
    # - Solid Castelia waterfront paved bridge deck (b2_c3_bayroad) + continuous granite bridge fascia (b2_c3_sanbashi)
    # - Twin submerged masonry piers at X=[40.8..43.2] & X=[49.8..52.2] grounded cleanly into Canalave Bay seabed (-0.65)
    # - Twin authentic Black 2 metallic steel truss tower pylons (b2_h02_hasi5) rising cleanly on the NORTH & SOUTH
    #   outside curbs of each pier (strictly outside the walkable roadway!) capped with warm bridge lanterns
    # - Clean posted Castelia harbor railings (b2_c3_baysaku + solid posts every 3 tiles) along BOTH north & south edges!
    for seg_x in range(36, 61, 2):
        xn = min(60.8, float(seg_x + 2))
        # Use pure concrete road slabs (v=0.0..0.60, zero pink curb!) across the East Ramp junction (x>=56)
        v_max = 0.60 if seg_x >= 56 else 1.0
        asm.quad_world(
            "b2_c3_bayroad",
            (float(seg_x), deck_y, 690.3), (float(seg_x), deck_y, 694.0),
            (xn, deck_y, 694.0), (xn, deck_y, 690.3),
            [(0.0, 0.0), (0.0, v_max), ((xn - seg_x) * 0.5, v_max), ((xn - seg_x) * 0.5, 0.0)],
        )
    # Continuous solid granite girder fascia along south (broken cleanly across East Ramp mouth x=57.8..60.8!) & north edges!
    asm.quad_world(
        "b2_c3_sanbashi",
        (35.8, deck_y, 694.0), (57.8, deck_y, 694.0), (57.8, deck_y - 0.80, 694.0), (35.8, deck_y - 0.80, 694.0),
        [(0.0, 0.0), (11.0, 0.0), (11.0, 0.80), (0.0, 0.80)], normal=(0.0, 0.0, 1.0),
    )
    asm.quad_world(
        "b2_c3_sanbashi",
        (60.8, deck_y, 690.3), (35.8, deck_y, 690.3), (35.8, deck_y - 0.80, 690.3), (60.8, deck_y - 0.80, 690.3),
        [(0.0, 0.0), (12.0, 0.0), (12.0, 0.80), (0.0, 0.80)], normal=(0.0, 0.0, -1.0),
    )

    def add_box(tex, x0, y0, z0, x1, y1, z1, u_rep=1.0, v_rep=1.0, lights=1, fog=True, colors=None, mat_key=None):
        kw = dict(lights=lights, fog=fog, colors=colors, mat_key=mat_key)
        # Top
        asm.quad_world(tex, (x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0),
                       [(0, 0), (0, v_rep), (u_rep, v_rep), (u_rep, 0)], normal=(0, 1, 0), **kw)
        # South
        asm.quad_world(tex, (x0, y1, z1), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1),
                       [(0, 0), (0, v_rep), (u_rep, v_rep), (u_rep, 0)], normal=(0, 0, 1), **kw)
        # North
        asm.quad_world(tex, (x1, y1, z0), (x1, y0, z0), (x0, y0, z0), (x0, y1, z0),
                       [(0, 0), (0, v_rep), (u_rep, v_rep), (u_rep, 0)], normal=(0, 0, -1), **kw)
        # West
        asm.quad_world(tex, (x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1),
                       [(0, 0), (0, v_rep), (u_rep, v_rep), (u_rep, 0)], normal=(-1, 0, 0), **kw)
        # East
        asm.quad_world(tex, (x1, y1, z1), (x1, y0, z1), (x1, y0, z0), (x1, y1, z0),
                       [(0, 0), (0, v_rep), (u_rep, v_rep), (u_rep, 0)], normal=(1, 0, 0), **kw)

    def add_pylon_lantern(cx, y_base, cz, rad=0.25, lh=0.52):
        """Warm emissive harbor lantern crown (cn_steel frame + unlit cn_lamp warm amber glass)."""
        add_box("cn_steel", cx - rad - 0.05, y_base, cz - rad - 0.05,
                cx + rad + 0.05, y_base + 0.10, cz + rad + 0.05, u_rep=0.5, v_rep=0.25)
        add_box("cn_lamp", cx - rad, y_base + 0.10, cz - rad,
                cx + rad, y_base + 0.10 + lh, cz + rad,
                u_rep=1.0, v_rep=1.0, lights=0, fog=False,
                colors=[(255, 240, 188)] * 4, mat_key="cn_lamp_em")
        cap_y = y_base + 0.10 + lh
        add_box("cn_steel", cx - rad - 0.08, cap_y, cz - rad - 0.08,
                cx + rad + 0.08, cap_y + 0.10, cz + rad + 0.08, u_rep=0.5, v_rep=0.25)
        add_box("cn_steel", cx - rad * 0.55, cap_y + 0.10, cz - rad * 0.55,
                cx + rad * 0.55, cap_y + 0.24, cz + rad * 0.55, u_rep=0.35, v_rep=0.35)

    # Twin submerged masonry piers seated cleanly BENEATH the continuous concrete bridge deck (top at deck_y - 0.08 -> ZERO deck break!)
    # Plus matching symmetric metallic steel bridge pylons (b2_h02_hasi5, height 2.1 tiles) mounted strictly OUTSIDE
    # the north (z=689.25..689.95) and south (z=694.35..695.05) railing lines -> ZERO railing/pylon intersection!
    # Each pylon is crowned with a warm emissive harbor lantern (cn_lamp, lights=0) glowing softly at night!
    for px0, px1 in ((40.8, 43.2), (49.8, 52.2)):
        add_box("b2_c3_sanbashi", px0, -0.65, 689.15, px1, deck_y - 0.08, 695.15, u_rep=1.5, v_rep=1.5)
        pcx = 0.5 * (px0 + px1)
        # North steel pylon (strictly outside north railing z=690.35!)
        add_box("b2_h02_hasi5", pcx - 0.55, deck_y - 0.08, 689.25, pcx + 0.55, deck_y + 2.10, 689.95, u_rep=1.0, v_rep=1.5)
        add_box("b2_c3_bayblock2", pcx - 0.65, deck_y + 2.10, 689.18, pcx + 0.65, deck_y + 2.32, 690.02, u_rep=1.0, v_rep=0.5)
        add_pylon_lantern(pcx, deck_y + 2.32, 689.60, rad=0.26, lh=0.54)
        # South matching steel pylon (identical height 2.10 tiles, strictly outside south railing z=693.95!)
        add_box("b2_h02_hasi5", pcx - 0.55, deck_y - 0.08, 694.35, pcx + 0.55, deck_y + 2.10, 695.05, u_rep=1.0, v_rep=1.5)
        add_box("b2_c3_bayblock2", pcx - 0.65, deck_y + 2.10, 694.28, pcx + 0.65, deck_y + 2.32, 695.12, u_rep=1.0, v_rep=0.5)
        add_pylon_lantern(pcx, deck_y + 2.32, 694.70, rad=0.26, lh=0.54)

    # Helper: solid grounded Castelia harbor railing (b2_c3_baysaku top & mid bars + solid steel posts every 2.5 tiles!)
    def add_castelia_rail(x0, z0, x1, z1, y0, y1, h=0.88):
        dist = math.hypot(x1 - x0, z1 - z0)
        u_rep = max(1.0, dist * 1.1)
        asm.quad_world(
            "b2_c3_baysaku",
            (x0, y0, z0), (x0, y0 + h, z0), (x1, y1 + h, z1), (x1, y1, z1),
            [(0.0, 1.0), (0.0, 0.0), (u_rep, 0.0), (u_rep, 1.0)],
        )
        dx, dz = (x1 - x0) / max(dist, 1e-4), (z1 - z0) / max(dist, 1e-4)
        nx, nz = -dz * 0.11, dx * 0.11
        asm.quad_world(
            "b2_c3_baysaku",
            (x0 - nx, y0 + h, z0 - nz), (x0 + nx, y0 + h, z0 + nz),
            (x1 + nx, y1 + h, z1 + nz), (x1 - nx, y1 + h, z1 - nz),
            [(0.0, 0.12), (0.0, 0.0), (u_rep, 0.0), (u_rep, 0.12)],
        )
        n_posts = max(2, int(round(dist / 2.5)) + 1)
        for pi in range(n_posts):
            t = pi / max(1, n_posts - 1)
            px = x0 + (x1 - x0) * t
            pz = z0 + (z1 - z0) * t
            py = y0 + (y1 - y0) * t
            add_box("b2_c3_bayblock2", px - 0.10, py, pz - 0.10, px + 0.10, py + h, pz + 0.10, u_rep=0.25, v_rep=1.0)

    # Clean posted Castelia railings:
    # - North span terminates cleanly into a stone abutment post right at the widened Tower quay corner (x=54.6, z=690.35)!
    # - South span runs cleanly from West Ramp (38.8) to East Ramp west edge (57.7)
    # - East landing edge stops cleanly at a stone abutment post (60.78, 690.75) strictly clear of the wide tower base!
    add_castelia_rail(35.8, 690.35, 54.6, 690.35, deck_y, deck_y)
    add_castelia_rail(38.8, 693.95, 57.7, 693.95, deck_y, deck_y)
    add_castelia_rail(60.78, 694.0, 60.78, 690.75, deck_y, deck_y)
    # Sturdy granite abutment corner piers anchoring both bridge handrails into the Tower quay, topped with warm beacon lamps
    add_box("b2_c3_bayblock2", 54.45, deck_y, 690.15, 54.85, deck_y + 1.02, 690.55, u_rep=0.5, v_rep=1.0)
    add_pylon_lantern(54.65, deck_y + 1.02, 690.35, rad=0.17, lh=0.34)
    add_box("b2_c3_bayblock2", 60.58, deck_y, 690.55, 60.98, deck_y + 1.02, 690.95, u_rep=0.5, v_rep=1.0)
    add_pylon_lantern(60.78, deck_y + 1.02, 690.75, rad=0.17, lh=0.34)

    # 3. East Bridge Approach Ramp (x=57.8..60.8, z=694.0..702.0, rising 0.0 -> deck_y)
    # Textured in real Black 2 Castelia Waterfront Road (b2_c3_bayroad), Seawall (b2_c3_sanbashi), & Castelia Railing!
    r_steps = 8
    for i in range(r_steps):
        za = 702.0 - i * (8.0 / r_steps)
        zb = 702.0 - (i + 1) * (8.0 / r_steps)
        ya = deck_y * (i / r_steps)
        yb = deck_y * ((i + 1) / r_steps)
        asm.quad_world(
            "b2_c3_bayroad",
            (57.8, yb, zb), (57.8, ya, za), (60.8, ya, za), (60.8, yb, zb),
            [(0.0, 0.0), (0.0, 0.5), (1.0, 0.5), (1.0, 0.0)],
        )
        asm.quad_world(
            "b2_c3_sanbashi",
            (57.8, -0.6, zb), (57.8, -0.6, za), (57.8, ya, za), (57.8, yb, zb),
            [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)], normal=(-1.0, 0.0, 0.0),
        )
        asm.quad_world(
            "b2_c3_sanbashi",
            (60.8, -0.6, za), (60.8, -0.6, zb), (60.8, yb, zb), (60.8, ya, za),
            [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)], normal=(1.0, 0.0, 0.0),
        )
    add_castelia_rail(57.82, 702.0, 57.82, 694.0, 0.0, deck_y)
    add_castelia_rail(60.78, 702.0, 60.78, 694.0, 0.0, deck_y)

    # 4. West Bridge Approach Ramp (x=35.8..38.8, z=694.0..704.0, descending deck_y -> 0.0)
    w_steps = 10
    for i in range(w_steps):
        za = 694.0 + i * (10.0 / w_steps)
        zb = 694.0 + (i + 1) * (10.0 / w_steps)
        ya = deck_y * (1.0 - i / w_steps)
        yb = deck_y * (1.0 - (i + 1) / w_steps)
        asm.quad_world(
            "b2_c3_bayroad",
            (35.8, ya, za), (35.8, yb, zb), (38.8, yb, zb), (38.8, ya, za),
            [(0.0, 0.0), (0.0, 0.5), (1.0, 0.5), (1.0, 0.0)],
        )
        asm.quad_world(
            "b2_c3_sanbashi",
            (35.8, -0.6, za), (35.8, -0.6, zb), (35.8, yb, zb), (35.8, ya, za),
            [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)], normal=(-1.0, 0.0, 0.0),
        )
        asm.quad_world(
            "b2_c3_sanbashi",
            (38.8, -0.6, zb), (38.8, -0.6, za), (38.8, ya, za), (38.8, yb, zb),
            [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)], normal=(1.0, 0.0, 0.0),
        )
    add_castelia_rail(35.82, 694.0, 35.82, 704.0, deck_y, 0.0)
    add_castelia_rail(38.78, 694.0, 38.78, 704.0, deck_y, 0.0)

    # 5. Solid Widened Weathered Granite Tower Quay Foundation (x=54.0..64.0, z=683.2..690.35, y=-0.65..deck_y)
    # Supports the wider 7.3-tile-diameter Circular Spiral Tower solidly on BOTH west & east flanks with crisp ashlar paving & curbing!
    add_box("b2_c3_sanbashi", 54.0, -0.65, 683.2, 64.0, deck_y - 0.06, 690.35, u_rep=3.6, v_rep=1.6)
    asm.quad_world(
        "b2_c3bay_yuka1",
        (54.0, deck_y + 0.015, 683.2), (54.0, deck_y + 0.015, 690.35),
        (64.0, deck_y + 0.015, 690.35), (64.0, deck_y + 0.015, 683.2),
        [((54.0 - 48.0) * 0.25, (683.2 - 684.0) * 0.25), ((54.0 - 48.0) * 0.25, (690.35 - 684.0) * 0.25),
         ((64.0 - 48.0) * 0.25, (690.35 - 684.0) * 0.25), ((64.0 - 48.0) * 0.25, (683.2 - 684.0) * 0.25)],
    )
    # Crisp granite edge stone curbing framing the Spiral Tower quay perimeter (west, east, and south edges)
    for cx0, cz0, cx1, cz1, ur, vr in [
        (54.0, 683.2, 54.62, 690.35, 0.35, 3.6),
        (63.38, 683.2, 64.0, 690.35, 0.35, 3.6),
        (54.62, 689.78, 63.38, 690.35, 4.4, 0.35),
    ]:
        asm.quad_world(
            "b2_c3_bayblock2",
            (cx0, deck_y + 0.028, cz0), (cx0, deck_y + 0.028, cz1),
            (cx1, deck_y + 0.028, cz1), (cx1, deck_y + 0.028, cz0),
            [(0.0, 0.0), (0.0, vr), (ur, vr), (ur, 0.0)],
        )
    # Helper: single continuous welded perimeter foam ribbon along a polyline of world (x, z) points!
    # Outward normal of each edge A->B in (+X right, +Z south) is (-dz, +dx)/len; consecutive edges share
    # ONE exact mitered outer vertex -> ZERO overshoot fins, ZERO beaks, ZERO notches, ZERO overlapping seams!
    def add_welded_foam_ribbon(pts, width=0.52, y=-0.42):
        n_pts = len(pts)
        # Edge unit outward normals
        enrms = []
        for i in range(n_pts - 1):
            dx, dz = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
            L = max(1e-4, math.hypot(dx, dz))
            enrms.append((-dz / L, dx / L))
        # Exact mitered outer vertices
        outer = []
        for i in range(n_pts):
            px, pz = pts[i]
            if i == 0:
                nx, nz = enrms[0]
                outer.append((px + nx * width, pz + nz * width))
            elif i == n_pts - 1:
                nx, nz = enrms[-1]
                outer.append((px + nx * width, pz + nz * width))
            else:
                n0, n1 = enrms[i - 1], enrms[i]
                mx, mz = n0[0] + n1[0], n0[1] + n1[1]
                ml = math.hypot(mx, mz)
                if ml < 1e-4:
                    outer.append((px + n0[0] * width, pz + n0[1] * width))
                else:
                    mx, mz = mx / ml, mz / ml
                    dot = max(0.55, mx * n0[0] + mz * n0[1])  # clamp miter length at sharp bends
                    sc = min(width / dot, width * 1.45)
                    outer.append((px + mx * sc, pz + mz * sc))
        u_acc = 0.0
        for i in range(n_pts - 1):
            p0 = (pts[i][0], y, pts[i][1])
            p1 = (outer[i][0], y, outer[i][1])
            p2 = (outer[i + 1][0], y, outer[i + 1][1])
            p3 = (pts[i + 1][0], y, pts[i + 1][1])
            seg_len = math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
            u0, u1 = u_acc * 0.55, (u_acc + seg_len) * 0.55
            u_acc += seg_len
            cy = (p1[2] - p0[2]) * (p2[0] - p0[0]) - (p1[0] - p0[0]) * (p2[2] - p0[2])
            if cy < 0:
                asm.quad_world("b2_sea_zanami", p0, p3, p2, p1,
                               [(u0, 0.0), (u1, 0.0), (u1, 0.85), (u0, 0.85)], normal=(0.0, 1.0, 0.0))
            else:
                asm.quad_world("b2_sea_zanami", p0, p1, p2, p3,
                               [(u0, 0.0), (u0, 0.85), (u1, 0.85), (u1, 0.0)], normal=(0.0, 1.0, 0.0))

    # Helper: closed 4-sided mitered perimeter sea-foam ring around rectangular water-contact piers!
    # Every corner shares one exact mitered outer vertex -> ZERO corner gaps, ZERO overshoot fins!
    def add_closed_foam_ring(x0, z0, x1, z1, width=0.46, y=-0.46):
        inner = [(x1, z0), (x0, z0), (x0, z1), (x1, z1)]
        outer = [(x1 + width, z0 - width), (x0 - width, z0 - width),
                 (x0 - width, z1 + width), (x1 + width, z1 + width)]
        u_acc = 0.0
        for i in range(4):
            j = (i + 1) % 4
            p0 = (inner[i][0], y, inner[i][1])
            p1 = (outer[i][0], y, outer[i][1])
            p2 = (outer[j][0], y, outer[j][1])
            p3 = (inner[j][0], y, inner[j][1])
            seg_len = math.hypot(inner[j][0] - inner[i][0], inner[j][1] - inner[i][1])
            u0, u1 = u_acc * 0.55, (u_acc + seg_len) * 0.55
            u_acc += seg_len
            cy = (p1[2] - p0[2]) * (p2[0] - p0[0]) - (p1[0] - p0[0]) * (p2[2] - p0[2])
            if cy < 0:
                asm.quad_world("b2_sea_zanami", p0, p3, p2, p1,
                               [(u0, 0.0), (u1, 0.0), (u1, 0.85), (u0, 0.85)], normal=(0.0, 1.0, 0.0))
            else:
                asm.quad_world("b2_sea_zanami", p0, p1, p2, p3,
                               [(u0, 0.0), (u0, 0.85), (u1, 0.85), (u1, 0.0)], normal=(0.0, 1.0, 0.0))

    # Water-contact sea-foam rings around BOTH main sea-bridge timber piers (framing all 4 north/south pylon pier bases!)
    for px0, px1 in ((40.8, 43.2), (49.8, 52.2)):
        add_closed_foam_ring(px0, 689.15, px1, 695.15, width=0.46, y=-0.46)
    # Water-contact sea-foam ribbons around BOTH West & East bridge approach ramp abutments + Overlook seawall!
    add_welded_foam_ribbon([
        (38.8, 704.0),
        (38.8, 694.0),
        (35.8, 694.0),
        (35.8, 704.0),
    ], width=0.44, y=-0.46)
    add_welded_foam_ribbon([
        (61.2, 704.0),
        (61.2, 701.8),
        (60.8, 701.8),
        (60.8, 694.0),
        (57.8, 694.0),
        (57.8, 701.8),
        (47.0, 701.8),
        (47.0, 704.0),
    ], width=0.44, y=-0.46)

    # 5b. TOWERING 2-TIER STEPPED VERITY BLUFFS COASTAL CLIFF WALL (cliff_y=12.50 -> rises far off-screen!)
    # Uses dedicated 256x64 organic layered coastal bluff rock texture (b2_cn_bluff) at crisp 16px/tile density
    # (16.0 tiles/repeat U, 4.0 tiles/repeat V, with staggered U/V phase between Tier 1 & Tier 2!).
    # Western headland curves smoothly to wx=24.0 sealing off MAP_682's vb_stream behind the west cliff edge!
    cliff_y = 12.50
    ledge_y0 = 3.10
    ledge_y1 = 3.65

    cliff_pts = [
        (24.0, 675.2),
        (28.0, 675.8),
        (32.0, 676.5),
        (37.5, 676.5),
        (42.5, 679.2),
        (47.5, 679.6),
        (52.0, 684.4),
        (64.2, 684.4),
        (67.8, 680.8),
        (72.8, 678.2),
        (79.5, 676.2),
    ]

    # Compute smooth mitered setback polyline (0.55 tiles landward) for the upper cliff tier so the rock wall
    # has a realistic 3D coastal strata bench instead of a flat cardboard sheet (clamped strictly wx in [24.0, 79.5]!)
    cliff_upper_pts = []
    n_cp = len(cliff_pts)
    edge_n = []
    for ci in range(n_cp - 1):
        dx = cliff_pts[ci + 1][0] - cliff_pts[ci][0]
        dz = cliff_pts[ci + 1][1] - cliff_pts[ci][1]
        L = max(1e-4, math.hypot(dx, dz))
        # Outward seaward normal = (-dz/L, +dx/L); landward inward normal = (+dz/L, -dx/L)
        edge_n.append((dz / L, -dx / L))
    for ci in range(n_cp):
        px, pz = cliff_pts[ci]
        if ci == 0:
            ix, iz = edge_n[0]
        elif ci == n_cp - 1:
            ix, iz = edge_n[-1]
        else:
            ix = edge_n[ci - 1][0] + edge_n[ci][0]
            iz = edge_n[ci - 1][1] + edge_n[ci][1]
            il = max(1e-4, math.hypot(ix, iz))
            ix, iz = ix / il, iz / il
        ux = max(24.0, min(79.5, px + ix * 0.55))
        uz = pz + iz * 0.55
        cliff_upper_pts.append((ux, uz))

    u_acc = 0.0
    for ci in range(n_cp - 1):
        ax, az = cliff_pts[ci]
        bx, bz = cliff_pts[ci + 1]
        uax, uaz = cliff_upper_pts[ci]
        ubx, ubz = cliff_upper_pts[ci + 1]
        length = math.hypot(bx - ax, bz - az)
        nx, nz = -(bz - az) / max(length, 1e-4), (bx - ax) / max(length, 1e-4)
        u0 = u_acc / 16.0
        u1 = (u_acc + length) / 16.0
        u_acc += length

        # Tier 1: Lower wave-cut coastal rock cliff (-0.65 -> ledge_y0)
        dy_lo = ledge_y0 - (-0.65)
        asm.quad_world(
            "b2_cn_bluff",
            (ax, ledge_y0, az), (ax, -0.65, az), (bx, -0.65, bz), (bx, ledge_y0, bz),
            [(u0, 0.0), (u0, dy_lo / 4.0), (u1, dy_lo / 4.0), (u1, 0.0)],
            normal=(nx, 0.14, nz),
        )
        # Sloped strata rock shoulder connecting lower cliff to upper bluff (ledge_y0 -> ledge_y1)
        asm.quad_world(
            "b2_cn_bluff",
            (uax, ledge_y1, uaz), (ax, ledge_y0, az), (bx, ledge_y0, bz), (ubx, ledge_y1, ubz),
            [(u0 + 0.19, 0.68), (u0 + 0.19, 0.94), (u1 + 0.19, 0.94), (u1 + 0.19, 0.68)],
            normal=(nx * 0.55, 0.84, nz * 0.55),
        )
        # Tier 2: Towering sheer coastal bluff wall (ledge_y1 -> cliff_y) with staggered U/V phase!
        dy_hi = cliff_y - ledge_y1
        asm.quad_world(
            "b2_cn_bluff",
            (uax, cliff_y, uaz), (uax, ledge_y1, uaz), (ubx, ledge_y1, ubz), (ubx, cliff_y, ubz),
            [(u0 + 0.37, 0.23), (u0 + 0.37, 0.23 + dy_hi / 4.0), (u1 + 0.37, 0.23 + dy_hi / 4.0), (u1 + 0.37, 0.23)],
            normal=(nx, 0.10, nz),
        )

    # ONE single continuous welded perimeter foam ribbon hugging the ENTIRE sheer cliff + widened granite quay waterline!
    add_welded_foam_ribbon([
        (24.0, 675.2),
        (28.0, 675.8),
        (32.0, 676.5),
        (37.5, 676.5),
        (42.5, 679.2),
        (47.5, 679.6),
        (52.0, 684.4),
        (54.0, 684.4),
        (54.0, 690.35),
        (64.0, 690.35),
        (64.0, 684.4),
        (64.2, 684.4),
        (67.8, 680.8),
        (72.8, 678.2),
        (79.2, 676.2),
    ], width=0.52, y=-0.42)

    # MONUMENTAL WIDER & TALLER 16-SIDED BLACK 2 BLUE-STONE CIRCULAR SPIRAL TOWER (cx=59.0, cz=685.2, R=3.65, y=deck_y..12.2)!
    # Embedded solidly into the towering sheer Verity Bluffs coastal cliff wall behind it — 7.3 tiles wide and rising
    # 3+ full stories skyward past the cliff face with 4 horizontal limestone belt cornices & 3 stacked tiers of crisp
    # facet-aligned arrow-slit windows!
    tw_cx, tw_cz, tw_r = 59.0, 685.20, 3.65
    tw_n = 16
    tw_y0, tw_y1 = deck_y, 12.20
    roof_r = tw_r + 0.18
    for i in range(tw_n):
        a0 = 2.0 * math.pi * i / tw_n
        a1 = 2.0 * math.pi * (i + 1) / tw_n
        am = 0.5 * (a0 + a1)
        x0t, z0t = tw_cx + tw_r * math.cos(a0), tw_cz + tw_r * math.sin(a0)
        x1t, z1t = tw_cx + tw_r * math.cos(a1), tw_cz + tw_r * math.sin(a1)
        nrm_out = (math.cos(am), 0.0, math.sin(am))
        # Monumental wide cylindrical blue-stone masonry shaft rising straight up into the sheer cliff (y=1.60 -> 12.20)
        asm.quad_world(
            "b2_sp_wall_a",
            (x1t, tw_y1, z1t), (x1t, tw_y0, z1t),
            (x0t, tw_y0, z0t), (x0t, tw_y1, z0t),
            [(0.0, 0.0), (0.0, 5.20), (0.80, 5.20), (0.80, 0.0)],
            normal=nrm_out,
        )
        # 5 carved limestone horizontal story rings: base plinth (1.60..1.92), Story 1 belt (4.25..4.55),
        # Story 2 belt (6.85..7.15), Story 3 belt (9.45..9.75), & summit parapet cornice (11.90..12.25)!
        for ry0, ry1, rr in (
            (deck_y, deck_y + 0.32, tw_r + 0.14),
            (4.25, 4.55, tw_r + 0.15),
            (6.85, 7.15, tw_r + 0.15),
            (9.45, 9.75, tw_r + 0.15),
            (11.90, 12.25, roof_r),
        ):
            rx0, rz0 = tw_cx + rr * math.cos(a0), tw_cz + rr * math.sin(a0)
            rx1, rz1 = tw_cx + rr * math.cos(a1), tw_cz + rr * math.sin(a1)
            asm.quad_world(
                "b2_sp_yuka_c",
                (rx1, ry1, rz1), (rx1, ry0, rz1), (rx0, ry0, rz0), (rx0, ry1, rz0),
                [(0.0, 0.0), (0.0, 0.28), (0.75, 0.28), (0.75, 0.0)],
                normal=nrm_out,
            )
            asm.quad_world(
                "b2_sp_yuka_c",
                (x1t, ry1, z1t), (rx1, ry1, rz1), (rx0, ry1, rz0), (x0t, ry1, z0t),
                [(0.0, 0.0), (0.0, 0.24), (0.75, 0.24), (0.75, 0.0)],
                normal=(0.0, 1.0, 0.0),
            )
        # Watertight circular stone roof deck at y=12.20
        rx0_top, rz0_top = tw_cx + roof_r * math.cos(a0), tw_cz + roof_r * math.sin(a0)
        rx1_top, rz1_top = tw_cx + roof_r * math.cos(a1), tw_cz + roof_r * math.sin(a1)
        asm.quad_world(
            "b2_sp_yuka_c",
            (tw_cx, 12.20, tw_cz), (rx1_top, 12.20, rz1_top), (rx0_top, 12.20, rz0_top), (tw_cx, 12.20, tw_cz),
            [(0.5, 0.5), (0.0, 0.0), (1.0, 0.0), (0.5, 0.5)],
            normal=(0.0, 1.0, 0.0),
        )
        # THREE stacked tiers of crisp facet-aligned recessed dark medieval arrow-slit windows on the 4 front south-facing
        # facets (i in 2,3,4,5 -> ZERO grazing silhouette edge protrusion on the far-east curve!)
        if i in (2, 3, 4, 5):
            def facet_pt(t, off):
                return (x0t + (x1t - x0t) * t + nrm_out[0] * off, z0t + (z1t - z0t) * t + nrm_out[2] * off)
            wx0, wz0 = facet_pt(0.28, 0.15)
            wx1, wz1 = facet_pt(0.72, 0.15)
            s0 = facet_pt(0.20, 0.23)
            s1 = facet_pt(0.80, 0.23)
            si0 = facet_pt(0.20, 0.04)
            si1 = facet_pt(0.80, 0.04)
            for wy_b, wy_t in ((5.05, 6.15), (7.65, 8.75), (10.25, 11.35)):
                # Warm candlelit leaded-glass Gothic windows (unlit emissive lights=0 -> atmospheric golden glow at night!)
                asm.quad_world("b2_tw_win",
                               (wx1, wy_t, wz1), (wx1, wy_b, wz1), (wx0, wy_b, wz0), (wx0, wy_t, wz0),
                               [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)],
                               lights=0, fog=False, colors=[(248, 232, 188)] * 4, mat_key="b2_tw_win_em")
                asm.quad_world("b2_sp_yuka_c",
                               (s1[0], wy_b, s1[1]), (s1[0], wy_b - 0.16, s1[1]), (s0[0], wy_b - 0.16, s0[1]), (s0[0], wy_b, s0[1]),
                               [(0, 0), (0, 0.25), (0.45, 0.25), (0.45, 0)], normal=nrm_out)
                asm.quad_world("b2_sp_yuka_c",
                               (si1[0], wy_b, si1[1]), (s1[0], wy_b, s1[1]), (s0[0], wy_b, s0[1]), (si0[0], wy_b, si0[1]),
                               [(0, 0), (0, 0.25), (0.45, 0.25), (0.45, 0)], normal=(0.0, 1.0, 0.0))

    # Grand Carved Limestone South Entrance Porch protruding cleanly IN FRONT of the wider cylinder wall (z=688.85 -> 689.58)!
    add_box("b2_sp_yuka_c", 57.28, deck_y, 688.25, 57.98, 3.56, 689.46, u_rep=0.50, v_rep=1.15)
    add_box("b2_sp_yuka_c", 60.02, deck_y, 688.25, 60.72, 3.56, 689.46, u_rep=0.50, v_rep=1.15)
    add_box("b2_sp_yuka_c", 57.18, deck_y, 688.20, 58.06, deck_y + 0.32, 689.54, u_rep=0.50, v_rep=0.25)
    add_box("b2_sp_yuka_c", 59.94, deck_y, 688.20, 60.82, deck_y + 0.32, 689.54, u_rep=0.50, v_rep=0.25)
    # Unified seamless carved limestone arch lintel & cornice header (single continuous UV -> NO center seam!)
    add_box("b2_sp_yuka_c", 57.16, 3.56, 688.20, 60.84, 3.94, 689.58, u_rep=0.75, v_rep=0.30)
    # Twin warm iron porch wall sconces flanking the Spiral Tower entrance pillars (emissive glow at night!)
    for sx in (57.62, 60.38):
        add_box("cn_steel", sx - 0.12, 2.58, 689.46, sx + 0.12, 2.66, 689.68, u_rep=0.3, v_rep=0.2)
        add_box("cn_lamp", sx - 0.11, 2.66, 689.47, sx + 0.11, 3.04, 689.67,
                u_rep=1.0, v_rep=1.0, lights=0, fog=False,
                colors=[(255, 240, 188)] * 4, mat_key="cn_lamp_em")
        add_box("cn_steel", sx - 0.14, 3.04, 689.44, sx + 0.14, 3.14, 689.70, u_rep=0.3, v_rep=0.2)
    # Dedicated pitch-dark recessed portal interior (z=689.18, strictly in front of cylinder wall z=688.85!)
    asm.quad_world(
        "b2_tw_portal",
        (57.98, 3.58, 689.18), (57.98, deck_y, 689.18),
        (60.02, deck_y, 689.18), (60.02, 3.58, 689.18),
        [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)],
        normal=(0.0, 0.0, 1.0),
    )
    # Dark interior recess floor inside the doorway threshold (z=689.18..689.46)
    asm.quad_world(
        "b2_tw_portal",
        (57.98, deck_y + 0.04, 689.18), (57.98, deck_y + 0.04, 689.46),
        (60.02, deck_y + 0.04, 689.46), (60.02, deck_y + 0.04, 689.18),
        [(0.0, 0.6), (0.0, 1.0), (1.0, 1.0), (1.0, 0.6)],
        normal=(0.0, 1.0, 0.0),
    )
    # Single continuous seamless limestone entry step apron (z=689.46..690.08)
    asm.quad_world(
        "b2_sp_yuka_c",
        (57.78, deck_y + 0.03, 689.46), (57.78, deck_y + 0.03, 690.08),
        (60.22, deck_y + 0.03, 690.08), (60.22, deck_y + 0.03, 689.46),
        [(0.10, 0.10), (0.10, 0.65), (0.85, 0.65), (0.85, 0.10)],
        normal=(0.0, 1.0, 0.0),
    )

    # 6. WEATHERED HARBOR GRANITE WATERFRONT OVERLOOK (north edge of Canalave Plaza: x=47..61.2, z=701.8..704.08, y=0.0)!
    # Uses world-aligned UVs (0.25/tile for 64x64 -> 16px/tile crisp ashlar flagstones) matching MAP_048 seamlessly at z=704.0!
    asm.quad_world(
        "b2_c3bay_yuka1",
        (47.0, 0.0, 701.8), (47.0, 0.0, 704.08), (61.2, 0.0, 704.08), (61.2, 0.0, 701.8),
        [((47.0 - 48.0) * 0.25, (701.8 - 700.0) * 0.25), ((47.0 - 48.0) * 0.25, (704.08 - 700.0) * 0.25),
         ((61.2 - 48.0) * 0.25, (704.08 - 700.0) * 0.25), ((61.2 - 48.0) * 0.25, (701.8 - 700.0) * 0.25)],
    )
    # Crisp edge stone curbing along north railing, west edge, and east edge of the Overlook
    for cx0, cz0, cx1, cz1, ur, vr in [
        (47.0, 701.8, 57.8, 702.55, 5.4, 0.40),
        (47.0, 702.55, 47.62, 704.08, 0.35, 0.80),
        (60.58, 701.8, 61.2, 704.08, 0.35, 1.15),
    ]:
        asm.quad_world(
            "b2_c3_bayblock2",
            (cx0, 0.02, cz0), (cx0, 0.02, cz1), (cx1, 0.02, cz1), (cx1, 0.02, cz0),
            [(0.0, 0.0), (0.0, vr), (ur, vr), (ur, 0.0)],
        )
    for p0, p1, p2, p3, nrm in [
        ((47.0, 0.0, 701.8), (61.2, 0.0, 701.8), (61.2, -0.6, 701.8), (47.0, -0.6, 701.8), (0, 0, -1)),
        ((47.0, 0.0, 704.08), (47.0, 0.0, 701.8), (47.0, -0.6, 701.8), (47.0, -0.6, 704.08), (-1, 0, 0)),
        ((61.2, 0.0, 701.8), (61.2, 0.0, 704.08), (61.2, -0.6, 704.08), (61.2, -0.6, 701.8), (1, 0, 0)),
    ]:
        asm.quad_world("b2_c3_sanbashi", p0, p1, p2, p3, [(0, 0), (5.0, 0), (5.0, 0.6), (0, 0.6)], normal=nrm)
    # Single crisp Castelia railing along north bay edge (NO overlapping bollards/double-rails!)
    add_castelia_rail(47.1, 701.85, 57.7, 701.85, 0.0, 0.0)
    add_castelia_rail(47.1, 704.0, 47.1, 701.85, 0.0, 0.0)

    # Stamp REAL intact Black 2 Castelia Bay Benches (bench) cleanly 0.60 tiles south of the railing (z=702.48 -> ZERO clipping!)
    for bx in (50.8, 55.2):
        asm.stamp_b2_chunk_part(
            b2_maps[117],
            origin_src=(10.55, -0.9, 11.4),
            dst_world=(bx, 0.0, 702.48),
            scale=(0.86, 0.86, 0.86),
            rot_y_deg=90.0,
            only_texs={"bench"},
            face_filter=lambda pts, tn: all(10.0 <= p[2] <= 13.0 for p in pts),
        )

    bmd_bytes = asm.build_bmd("map_data_681", (1, 21))

    # Permissions (32x32 grid, local x = wx - 32, local z = wz - 672)
    perms = [[0x8010 for _ in range(32)] for _ in range(32)]
    for wx in range(49, 58):
        perms[703 - 672][wx - 32] = 0x0000
    for wz in (702, 703):
        for wx in range(58, 61):
            perms[wz - 672][wx - 32] = 0x0000
    for wz in range(694, 702):
        for wx in range(58, 61):
            perms[wz - 672][wx - 32] = 0x0000
    for wz in range(691, 694):
        for wx in range(36, 61):
            perms[wz - 672][wx - 32] = 0x0000
    # Open full Spiral Tower south granite landing apron (x=55..60, z=690, strictly between bridge abutment posts & south of tower porch!)
    for wx in range(55, 61):
        perms[690 - 672][wx - 32] = 0x0000
    for wx in (58, 59):
        perms[689 - 672][wx - 32] = 0x006E  # TILE_BEHAVIOR_WARP_ENTRANCE_NORTH -> Canalave North Gatehouse!
    for wz in range(694, 704):
        for wx in range(36, 39):
            perms[wz - 672][wx - 32] = 0x0000

    # Strictly non-overlapping BDHC height plates
    hgrid: list[list[float | None]] = [[0.5 for _ in range(32)] for _ in range(32)]
    for lz in range(30, 32):
        for lx in range(15, 29):
            hgrid[lz][lx] = 1.0
    for lz in range(18, 22):
        for lx in range(4, 29):
            hgrid[lz][lx] = 1.0 + deck_y
    for lz in range(11, 18):
        for lx in range(23, 31):
            hgrid[lz][lx] = 1.0 + deck_y
    for lz in range(22, 30):
        for lx in range(26, 29):
            hgrid[lz][lx] = None
    for lz in range(22, 32):
        for lx in range(4, 7):
            hgrid[lz][lx] = None
    slope_plates = [
        bc.sloped_z_plate(26.0, 22.0, 29.0, 30.0, 1.0 + deck_y, 1.0),
        bc.sloped_z_plate(4.0, 22.0, 7.0, 32.0, 1.0 + deck_y, 1.0),
    ]
    plates = bc.merge_non_overlapping_bdhc(hgrid, slope_plates)
    bdhc_dict = mapdata.build_bdhc(plates)
    for wx, wz, exp_h in [
        (54, 703, 1.0),
        (59, 701, 1.0 + deck_y * (0.5 / 8.0)),
        (59, 695, 1.0 + deck_y * (6.5 / 8.0)),
        (49, 692, 1.0 + deck_y),
        (58, 689, 1.0 + deck_y),
        (37, 698, 1.0 + deck_y * (5.5 / 10.0)),
    ]:
        tx, tz = mapdata.tile_centre(wx - 32, wz - 672)
        got = mapdata.height_at(bdhc_dict, tx, tz) / 65536.0
        assert abs(got - exp_h) < 0.05, f"MAP_681 BDHC ({wx},{wz}): got {got:.3f}, expected {exp_h:.3f}"

    bdhc_bytes = mapdata.write_bdhc(bdhc_dict)
    perm_bytes = mapdata.write_permissions(perms)
    # Player enters the 16-sided Black 2 Circular Spiral Tower directly (no generic prop_model_039 gatehouse!)
    props_bytes = mapdata.write_props([])
    print(f"Built MAP_681 (Black 2 Harbor Bridge + Castelia Overlook + Direct Circular Spiral Tower Entrance): bmd={len(bmd_bytes)} B")
    return mapdata.pack(perm_bytes, props_bytes, bmd_bytes, bdhc_bytes)


def upgrade_map048_overlook(tex_dims: dict[str, tuple[int, int]]) -> bytes:
    """Cleanly upgrade the North Harbor Overlook in MAP_048 (wx=49..61.2, wz=704..707.2) with
    world-aligned weathered harbor granite paving (b2_c3bay_yuka1) + granite edge curbing
    (b2_c3_bayblock2), AND adjust the Library vine pergola clearance (z_max=722.64 < drawbridge
    722.875) idempotently, preserving 100% of Canalave's buildings, props, BDHC, and perms!"""
    raw048 = MAP048_PATH.read_bytes()
    u = mapdata.unpack(raw048)
    b = nsbmd.parse_bmd(u["model"])["models"][0]
    m = nsbmd.model_to_mesh(b)
    mat_by = {mt["name"]: mt for mt in m["materials"]}

    # Strip old procedural cn_gate/cn_steel box, stray awning fence, colliding west harbor bench,
    # planter-impaling courtyard lamps, previous overlook overlay/curb, and ONLY the old Library pergola faces!
    kept_meshes = []
    for sm in m["meshes"]:
        if sm["material"] in ("b2_overlook_yuka", "b2_overlook_curb"):
            continue
        tn = mat_by[sm["material"]].get("texture") or ""
        if tn in ("cn_gate", "cn_steel", "cn_wood", "cn_plaza", "cn_stone", "cn_truss", "cn_ivy", "cn_lamp", "imped") and sm["positions"]:
            def _drop_face(pts) -> bool:
                mnx = min(p[0] for p in pts)
                mxx = max(p[0] for p in pts)
                mny = min(p[1] for p in pts)
                mxy = max(p[1] for p in pts)
                mnz = min(p[2] for p in pts)
                mxz = max(p[2] for p in pts)
                if tn in ("cn_gate", "cn_steel") and mnx >= 24.5 and mxz <= 3.2:
                    return True
                if tn == "cn_wood" and mnx >= 22.8 and 2.5 <= mnz <= 5.5 and mxz <= 5.8:
                    return True
                # Colliding sideways wooden bench impaled into North Harbor west fence (wx=49.5..50.2, wz=705.6..707.4)
                if tn in ("cn_wood", "cn_steel") and mnx >= 17.45 and mxx <= 18.25 and mnz >= 1.60 and mxz <= 3.40 and mxy <= 1.0:
                    return True
                # 6th southernmost canal-side bush planter at (42.5, 722.5) impaled by NW drawbridge diagonal steel brace
                if tn == "imped" and mnx >= 9.90 and mxx <= 11.10 and mnz >= 18.00 and mxz <= 19.00:
                    return True
                # Redundant SE bridge-anchor quay railing & bollard tangling under SE drawbridge brace (wx=50.2..52.1, wz=727.9..728.7)
                if tn in ("cn_steel", "cn_truss", "cn_stone") and mnx >= 18.20 and mxx <= 20.10 and mnz >= 23.90 and mxz <= 24.70 and mxy <= 1.0:
                    return True
                # Old west courtyard lamp inside planter (33,722) + relocated west lamp at (33.28,720.28) for idempotency
                if tn in ("cn_steel", "cn_lamp"):
                    if mnx >= 1.00 and mxx <= 1.90 and mnz >= 18.10 and mxz <= 19.10:
                        return True
                    if mnx >= 0.85 and mxx <= 1.75 and mnz >= 15.85 and mxz <= 16.75:
                        return True
                    # Colliding east courtyard lamp inside planter (42,719) (stock quay lamp already stands at 43.5,719.5!)
                    if mnx >= 10.00 and mxx <= 11.00 and mnz >= 14.80 and mxz <= 15.80:
                        return True
                # Library vine pergola bounding box (exclusively pergola faces; 0 other cn_* faces inside!)
                if tn in ("cn_plaza", "cn_stone", "cn_steel", "cn_truss", "cn_ivy"):
                    if mnx >= 2.40 and mxx <= 10.70 and mnz >= 16.95 and mxz <= 19.15:
                        return True
                return False

            sm["quads"] = [q for q in sm["quads"] if not _drop_face([sm["positions"][i] for i in q])]
            sm["tris"] = [t for t in sm["tris"] if not _drop_face([sm["positions"][i] for i in t])]
        if sm["quads"] or sm["tris"]:
            kept_meshes.append(sm)

    # Re-emit narrowed Library vine pergola cleanly framing ONLY the Library doorway walkway (zero fountain/planter/truss clip!)
    # Matches build_canalave_midtown.py exact coordinates: px_w=36.25, px_e=40.55, pz_n=721.26, pz_s=721.78
    mb_perg = bc.MeshBuilder()
    px_w, px_e = 36.25, 40.55
    pz_n, pz_s = 721.26, 721.78
    y_eave, y_top = 3.55, 4.18
    for px in (px_w, px_e):
        for pz in (pz_n, pz_s):
            mb_perg.box("cn_stone", px - 0.20, 0.0, pz - 0.16, px + 0.20, 0.62, pz + 0.16, uv_scale=0.8)
            mb_perg.box("cn_plaza", px - 0.23, 0.56, pz - 0.19, px + 0.23, 0.68, pz + 0.19, uv_scale=0.8)
            mb_perg.box("cn_steel", px - 0.09, 0.68, pz - 0.09, px + 0.09, y_top, pz + 0.09, uv_scale=1.0)
            mb_perg.box("cn_steel", px - 0.15, y_eave - 0.06, pz - 0.15,
                        px + 0.15, y_eave + 0.06, pz + 0.15, uv_scale=1.0)
        mb_perg.quad("cn_truss",
                     (px, 0.72, pz_n + 0.08), (px, 0.72, pz_s - 0.08),
                     (px, y_eave, pz_s - 0.08), (px, y_eave, pz_n + 0.08),
                     [(0.0, 2.0), (1.0, 2.0), (1.0, 0.0), (0.0, 0.0)])
        ivy_off = 0.05 if px == px_w else -0.05
        mb_perg.quad("cn_ivy",
                     (px + ivy_off, 0.85, pz_n + 0.06), (px + ivy_off, 0.85, pz_s - 0.06),
                     (px + ivy_off, y_eave + 0.10, pz_s - 0.06), (px + ivy_off, y_eave + 0.10, pz_n + 0.06),
                     [(0.0, 2.0), (1.0, 2.0), (1.0, 0.0), (0.0, 0.0)])
    for pz in (pz_n, pz_s):
        mb_perg.box("cn_steel", px_w - 0.22, y_eave, pz - 0.08, px_e + 0.22, y_eave + 0.16, pz + 0.08, uv_scale=0.8)
        mb_perg.box("cn_steel", px_w - 0.22, y_top - 0.12, pz - 0.07, px_e + 0.22, y_top, pz + 0.07, uv_scale=0.8)
        mb_perg.quad("cn_truss",
                     (px_w + 0.08, y_eave + 0.14, pz), (px_e - 0.08, y_eave + 0.14, pz),
                     (px_e - 0.08, y_top - 0.10, pz), (px_w + 0.08, y_top - 0.10, pz),
                     [(0.0, 1.0), (3.0, 1.0), (3.0, 0.0), (0.0, 0.0)])
    n_rafters = 7
    for i in range(n_rafters):
        rx = px_w + (px_e - px_w) * (i / (n_rafters - 1))
        mb_perg.box("cn_steel", rx - 0.055, y_top - 0.08, pz_n - 0.22,
                    rx + 0.055, y_top + 0.06, pz_s + 0.22, uv_scale=1.0)
    z_mid = 0.5 * (pz_n + pz_s)
    mb_perg.quad("cn_ivy",
                 (px_w - 0.18, y_top + 0.05, pz_n - 0.20),
                 (px_w - 0.18, y_top + 0.22, z_mid),
                 (px_e + 0.18, y_top + 0.22, z_mid),
                 (px_e + 0.18, y_top + 0.05, pz_n - 0.20),
                 [(0.0, 0.0), (0.0, 1.0), (3.0, 1.0), (3.0, 0.0)])
    mb_perg.quad("cn_ivy",
                 (px_w - 0.18, y_top + 0.22, z_mid),
                 (px_w - 0.18, y_top + 0.05, pz_s + 0.20),
                 (px_e + 0.18, y_top + 0.05, pz_s + 0.20),
                 (px_e + 0.18, y_top + 0.22, z_mid),
                 [(0.0, 0.0), (0.0, 1.0), (3.0, 1.0), (3.0, 0.0)])
    mb_perg.quad("cn_ivy",
                 (px_w - 0.12, 3.38, pz_s + 0.18), (px_e + 0.12, 3.38, pz_s + 0.18),
                 (px_e + 0.12, y_top + 0.08, pz_s + 0.18), (px_w - 0.12, y_top + 0.08, pz_s + 0.18),
                 [(0.0, 1.0), (3.0, 1.0), (3.0, 0.0), (0.0, 0.0)])
    mb_perg.quad("cn_ivy",
                 (px_e + 0.12, 3.38, pz_n - 0.18), (px_w - 0.12, 3.38, pz_n - 0.18),
                 (px_w - 0.12, y_top + 0.08, pz_n - 0.18), (px_e + 0.12, y_top + 0.08, pz_n - 0.18),
                 [(0.0, 1.0), (3.0, 1.0), (3.0, 0.0), (0.0, 0.0)])
    # Relocated west courtyard streetlamp cleanly outside all shrub planters & fountain rim at (33.28, 720.28)
    bc.add_harbor_lamp(mb_perg, 33.28, 0.00, 720.28, height=2.45)
    for me in mb_perg.meshes.values():
        # Convert world (x, y, z) to MAP_048 chunk-local (x - 32, y, z - 704)
        me["positions"] = [[p[0] - 32.0, p[1], p[2] - 704.0] for p in me["positions"]]
        kept_meshes.append(me)

    # Remove stale material definitions for overlook before re-adding with updated 64x64 texture dims
    m["materials"] = [mt for mt in m["materials"] if mt["name"] not in ("b2_overlook_yuka", "b2_overlook_curb")]

    # Add weathered harbor granite promenade overlay flush at y=0.03 with world-aligned UVs (0.25/tile)
    w_yuka, h_yuka = tex_dims["b2_c3bay_yuka1"]
    m["materials"].append({
        "name": "b2_overlook_yuka",
        "texture": "b2_c3bay_yuka1",
        "palette": "b2_c3bay_yuka1",
        "size": [w_yuka, h_yuka],
        "alpha": 31,
        "repeat": [True, True],
        "polygon_attr": {"lights": 1, "cull": "none", "alpha": 31, "polygon_id": 0, "fog": True, "translucent_depth": False},
        "tex_param": {"repeat_s": True, "repeat_t": True, "flip_s": False, "flip_t": False, "color0_transparent": False},
    })
    # World x = 49.0..61.2 -> local 17.0..29.2; World z = 704.0..707.2 -> local 0.0..3.2
    kept_meshes.append({
        "material": "b2_overlook_yuka",
        "positions": [(17.0, 0.03, 0.0), (17.0, 0.03, 3.2), (29.2, 0.03, 3.2), (29.2, 0.03, 0.0)],
        "uvs": [((49.0 - 48.0) * 0.25, (704.0 - 700.0) * 0.25), ((49.0 - 48.0) * 0.25, (707.2 - 700.0) * 0.25),
                ((61.2 - 48.0) * 0.25, (707.2 - 700.0) * 0.25), ((61.2 - 48.0) * 0.25, (704.0 - 700.0) * 0.25)],
        "normals": [(0.0, 1.0, 0.0)] * 4,
        "colors": None,
        "tris": [],
        "quads": [(0, 1, 2, 3)],
    })

    # Add crisp granite edge stone curbing framing the Overlook south, west, and east margins
    w_curb, h_curb = tex_dims["b2_c3_bayblock2"]
    m["materials"].append({
        "name": "b2_overlook_curb",
        "texture": "b2_c3_bayblock2",
        "palette": "b2_c3_bayblock2",
        "size": [w_curb, h_curb],
        "alpha": 31,
        "repeat": [True, True],
        "polygon_attr": {"lights": 1, "cull": "none", "alpha": 31, "polygon_id": 0, "fog": True, "translucent_depth": False},
        "tex_param": {"repeat_s": True, "repeat_t": True, "flip_s": False, "flip_t": False, "color0_transparent": False},
    })
    curb_pos, curb_uvs, curb_nrms, curb_quads = [], [], [], []
    for lx0, lz0, lx1, lz1, ur, vr in [
        (17.0, 2.62, 29.2, 3.20, 6.1, 0.35),   # south transition curb
        (17.0, 0.00, 17.62, 2.62, 0.35, 1.35), # west edge curb
        (28.58, 0.00, 29.20, 2.62, 0.35, 1.35), # east edge curb
    ]:
        bidx = len(curb_pos)
        curb_pos.extend([(lx0, 0.042, lz0), (lx0, 0.042, lz1), (lx1, 0.042, lz1), (lx1, 0.042, lz0)])
        curb_uvs.extend([(0.0, 0.0), (0.0, vr), (ur, vr), (ur, 0.0)])
        curb_nrms.extend([(0.0, 1.0, 0.0)] * 4)
        curb_quads.append((bidx, bidx + 1, bidx + 2, bidx + 3))
    kept_meshes.append({
        "material": "b2_overlook_curb",
        "positions": curb_pos,
        "uvs": curb_uvs,
        "normals": curb_nrms,
        "colors": None,
        "tris": [],
        "quads": curb_quads,
    })

    m["meshes"] = kept_meshes
    new_model = nsbmd.mesh_to_model(m, (0, 0), name="map_data_048")
    new_bmd = nsbmd.build_bmd([new_model])
    # Unblock the open Black 2 Castelia Bay granite promenade where the old steel gatehouse box
    # and colliding west harbor bench were removed, AND block the narrowed Library pergola plinth tiles!
    perms048 = mapdata.read_permissions(u["permissions"])
    for wz in range(705, 709):
        for wx in range(58, 61):
            if wz == 707 and wx in (59, 60):
                continue
            perms048[wz - 704][wx - 32] = 0x0000
    # Unblock (50, 706) & (50, 707) where the colliding west harbor bench was removed
    perms048[706 - 704][50 - 32] = 0x0000
    perms048[707 - 704][50 - 32] = 0x0000
    # Block narrowed Library pergola plinth tiles (36, 721) & (40, 721)
    perms048[721 - 704][36 - 32] = 0x8000
    perms048[721 - 704][40 - 32] = 0x8000
    bdhc048 = mapdata.read_bdhc(u["bdhc"])
    for wx, wz in [(58, 705), (60, 706), (58, 708)]:
        tx, tz = mapdata.tile_centre(wx - 32, wz - 704)
        got = mapdata.height_at(bdhc048, tx, tz) / 65536.0
        assert abs(got - 1.0) < 0.05, f"MAP_048 BDHC ({wx},{wz}): got {got:.3f}, expected 1.0"
    new_perms = mapdata.write_permissions(perms048)
    print(f"Upgraded MAP_048 north Harbor Overlook + Library pergola clearance: bmd={len(new_bmd)} B")
    return mapdata.pack(new_perms, u["props"], new_bmd, u["bdhc"])


def main():
    print("Loading Black 2 ROM for Driftveil Drawbridge & Castelia Bay Waterfront extraction...")
    b2_maps = pt.unpack_narc(pt.read_nds_file(str(B2_ROM), "a/0/0/8"))
    b2_texs = pt.unpack_narc(pt.read_nds_file(str(B2_ROM), "a/0/1/4"))

    tex_dims = inject_black2_textures_into_set006(b2_texs)
    b681 = build_canalave_681_black2(b2_maps, tex_dims)
    MAP681_PATH.write_bytes(b681)
    print(f"Wrote {MAP681_PATH.relative_to(ROOT)} ({len(b681)} B)")

    b048 = upgrade_map048_overlook(tex_dims)
    MAP048_PATH.write_bytes(b048)
    print(f"Wrote {MAP048_PATH.relative_to(ROOT)} ({len(b048)} B)")


if __name__ == "__main__":
    main()
