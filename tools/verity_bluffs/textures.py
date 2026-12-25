"""Unified Gen 5 / Pokémon Iridium + Black 2 texture atlas & water animations for Verity Bluffs (map_texture_set_083)."""

from __future__ import annotations

import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "tools/mapcraft"), str(ROOT / "tools/lake_verity")]

import nsbtx  # noqa: E402

BY_NAME = ROOT / "tools/texpack/demo/TexturePack/by_name"
PRESERVED = HERE / "preserved_083.nsbtx"

CUTOUT = {
    "vb_tips",
    "vb_lip",
    "vb_lip_mix",
    "vb_lip_aut",
    "vb_rotor",
    "vb_pine",
    "vb_pine_top",
    "vb_tips_aut",
    "vb_oak",
    "vb_crown",
    "vb_sun",
    "vb_maple_lo",
    "vb_maple_mid",
    "vb_maple_hi",
    "vb_root",
    "vb_turf",
    "vb_turf_mix",
    "vb_turf_aut",
    "vb_fl_gold",
    "vb_fl_pink",
    "vb_fl_blue",
    "vb_fl_mix",
    "vb_leaf",
    "vb_leaves",
    "vb_leaf_sc",
    "vb_rail",
    "vb_ripple",
    "vb_eddy",
    "vb_foam",
    "vb_surf",
    "vb_bank",
}

EMISSIVE = {
    "vb_lamp",
}


def _load_quantized(name: str, size: tuple[int, int], pal_hex: str, cutout: bool = False, lo: int = 1, hi: int = 10):
    im = Image.open(BY_NAME / name).convert("RGBA")
    if im.size != size:
        im = im.resize(size, Image.Resampling.NEAREST)
    arr = np.asarray(im, dtype=float)
    alpha = arr[:, :, 3]
    lum = arr[:, :, 0] * 0.299 + arr[:, :, 1] * 0.587 + arr[:, :, 2] * 0.114
    vis = alpha >= 128 if cutout else np.ones(lum.shape, dtype=bool)
    vmin, vmax = float(lum[vis].min()), float(lum[vis].max())
    t = np.clip((lum - vmin) / max(1.0, vmax - vmin), 0.0, 1.0)
    idx = np.round(lo + t * (hi - lo)).astype(int)
    if cutout:
        idx = np.where(vis, idx, 0)
    pal = [tuple(bytes.fromhex(c)) for c in pal_hex.split()]
    assert len(pal) == 16
    return idx, pal


def textures():
    rng = np.random.RandomState(2026)
    y, x = np.mgrid[:64, :64]

    def noise(size: int):
        a = rng.uniform(-1, 1, (64 // size,) * 2)
        i, j = y // size, x // size
        u, v = (x % size) / size, (y % size) / size
        n = len(a)
        return (a[i, j] * (1 - u) + a[i, (j + 1) % n] * u) * (1 - v) + (
            a[(i + 1) % n, j] * (1 - u) + a[(i + 1) % n, (j + 1) % n] * u
        ) * v

    def pixels(data, colors: str):
        pal = [tuple(bytes.fromhex(c)) for c in colors.split()]
        assert len(pal) == 16
        return np.clip(np.round(data), 0, 15).astype(int), pal

    # 1. Sunlit Coastal Bluff Emerald Meadow (Z1, Z2, Z4) + Warm Golden-Olive Black 2 Route 20 Autumn Meadow (Z3!)
    leaf = (
        "0c2410 153a1a 1e5224 28682c 317c35 3b8f3c 48a245 5ab552 "
        "74c866 65e37b 8aef97 b0f7b7 d1fcd4 e9fee9 f6fff6 ffffff"
    )
    dapple = noise(32) * 1.15 + noise(16) * 0.90 + noise(8) * 0.55 + noise(4) * 0.30
    grass = np.clip(5.8 + dapple * 0.92, 4, 7).astype(int)
    for _ in range(110):
        j, i = rng.randint(2, 61, 2)
        grass[i, j : j + 2] = np.clip(grass[i, j : j + 2] - 1, 4, 7)
        grass[i - 1, j - 1 : j + 1] = np.clip(grass[i - 1, j - 1 : j + 1] + 1, 4, 7)
    out = {"vb_sod": pixels(grass, leaf)}

    aut_leaf = (
        "1c260b 2e3d13 41551b 556c25 6a8130 7f963d 96aa4d adbd64 "
        "d7df74 e6ec91 f1f5b0 f8facc fcfde0 fdffef fefff7 ffffff"
    )
    out["vb_sod_aut"] = pixels(grass, aut_leaf)

    # Smooth warm chartreuse-emerald transition meadow (blends Zone 3 autumn olive seamlessly into Zone 4 Floaroma emerald!)
    mix_leaf = (
        "12250b 1f3f14 2c591d 3c7227 4c8b31 5ca33c 6eb949 82cc58 "
        "99db6e b3e888 ccf2a4 e0f8c2 effcd8 f7fee9 fbfff4 ffffff"
    )
    out["vb_sod_mix"] = pixels(grass, mix_leaf)

    # 2. Richly Textured Pebbled Coastal Dirt Trail + Cobble + Sandstone + Cool-Trimmed 8-Point Compass Rose
    road_pal = (
        "4e371c 654a29 7f603b 98784e b09064 c4a67b d5bb92 e3ceaa "
        "ede0c2 f5ebd6 fbf4e8 fffcf6 0e6e2b 178d39 22ab48 34c458"
    )
    road_tex = np.clip(6.2 + noise(32) * 0.65 + noise(16) * 0.75 + noise(8) * 0.65 + noise(4) * 0.48, 3, 9).astype(int)
    for _ in range(130):
        j, i = rng.randint(2, 61, 2)
        road_tex[i, j : j + 2] = np.clip(road_tex[i, j : j + 2] - 2, 2, 6)
        road_tex[i - 1, j] = np.clip(road_tex[i - 1, j] + 1, 6, 9)
    out["vb_road"] = pixels(road_tex, road_pal)

    cobble_pal = (
        "2c3036 3f454e 555d68 6d7684 86909e 9fa8b6 b8c0cc ced5de "
        "e0e5ec eff2f6 f7f9fb fdfefe 685842 86745a a69377 c4b296"
    )
    sandstone_pal = (
        "3e3222 54442f 6c583e 846d4e 9c8360 b39974 c7ae8a d8c2a1 "
        "e6d4b7 f1e4cc f8efe0 fdf8ef 4e6828 6a8838 86a44a a2be60"
    )
    row_h = 16
    row_id = y // row_h
    x_off = (x + (row_id % 2) * 16) % 32
    y_in = y % row_h
    mortar = (y_in == 0) | (x_off == 0)
    bevel_hi = ((y_in == 1) | (x_off == 1)) & (~mortar)
    bevel_lo = ((y_in == row_h - 1) | (x_off == 31)) & (~mortar)
    paver_var = ((row_id * 7 + ((x + (row_id % 2) * 16) // 32) * 13) % 3) - 1
    cob = np.clip(6.1 + paver_var * 0.75 + noise(8) * 0.55 + noise(4) * 0.35, 4, 8)
    cob = np.where(bevel_hi, np.clip(cob + 1.8, 7, 10), cob)
    cob = np.where(bevel_lo, np.clip(cob - 1.8, 2, 5), cob)
    cob = np.where(mortar, 1, cob)
    out["vb_cobble"] = pixels(cob, cobble_pal)
    moss_speck = mortar & ((noise(4) > 0.35) | ((x + y) % 11 == 0))
    out["vb_sandstone"] = pixels(np.where(moss_speck, 13, cob), sandstone_pal)

    comp_pal = (
        "242830 39404c 525b6a 6f798a 8e98aa aeb8c6 ced5df e6ebf1 "
        "6e4e18 966c22 c29230 e6bc4a f8dc78 fff0a8 2c5884 4882b8"
    )
    u, v = (x - 31.5) / 31.0, (y - 31.5) / 31.0
    radius = np.hypot(u, v)
    ang = np.arctan2(v, u)
    comp = np.clip(4.5 + ((np.floor(ang * 8 / math.pi).astype(int) + (radius > 0.65).astype(int)) % 2) * 1.1, 3, 6)
    comp = np.where((np.abs(radius - 0.94) < 0.05) | (np.abs(radius - 0.68) < 0.03) | (np.abs(radius - 0.22) < 0.03), 1, comp)
    star4 = np.maximum(np.abs(u) + np.abs(v) * 3.4, np.abs(v) + np.abs(u) * 3.4)
    u_r, v_r = (u + v) * 0.7071, (u - v) * 0.7071
    star4d = np.maximum(np.abs(u_r) + np.abs(v_r) * 3.8, np.abs(v_r) + np.abs(u_r) * 3.8)
    comp = np.where((star4d < 0.68) & (radius > 0.16), np.where(u_r * v_r >= 0, 14, 15), comp)
    comp = np.where(star4 < 0.86, np.where((u + v) < 0, 12, 10), comp)
    comp = np.where((star4 >= 0.80) & (star4 < 0.88), 8, comp)
    comp = np.where(radius < 0.17, np.where(radius < 0.10, 13, 9), comp)
    comp = np.where(radius >= 0.95, 2, comp)
    out["vb_compass"] = pixels(comp, comp_pal)

    # 3. SOFT ORGANIC ALPHA-FEATHERED AUTUMN LEAF DRIFT OVERLAY (ZERO hard 90-degree sunken pit!)
    leaf_fall_pal = (
        "000000 5e4616 74561b 66220e 863014 a8421a c85820 e07228 "
        "f28e34 fcab46 ffc762 ffe18c 9c2418 c03422 dc4c30 f06c48"
    )
    # Organic scalloped dense leaf-drift patch with soft irregular transparent outer leaves (cutout=True!)
    drift_r = radius + noise(16) * 0.14 + noise(8) * 0.10 + noise(4) * 0.06
    lf_img = np.where(drift_r < 0.94, np.clip(7.6 + noise(8) * 1.8 + noise(4) * 1.1, 5, 10).astype(int), 0)
    rng_lf = np.random.RandomState(4209)
    for _ in range(135):
        cx, cy = rng_lf.randint(3, 60), rng_lf.randint(3, 60)
        if np.hypot((cx - 31.5) / 30.0, (cy - 31.5) / 30.0) > 1.02:
            continue
        col = [6, 7, 8, 9, 10, 13, 14, 15][rng_lf.randint(0, 8)]
        dark = max(3, col - 2) if col < 12 else 12
        hi = min(11, col + 1) if col < 12 else 15
        for dx, dy in [(0, 0), (1, 0), (2, 0), (-1, 1), (0, 1), (1, 1), (2, 1), (0, 2), (1, 2)]:
            px, py = cx + dx, cy + dy
            if 0 <= px < 64 and 0 <= py < 64:
                lf_img[py, px] = hi if dy == 0 else (dark if dy == 2 else col)
    out["vb_leaves"] = pixels(lf_img, leaf_fall_pal)

    sc_img = np.zeros((32, 32), dtype=int)
    rng_sc = np.random.RandomState(9137)
    clusters = [(5, 6), (17, 4), (25, 11), (10, 15), (21, 21), (6, 25), (15, 27), (27, 26), (13, 9), (3, 18), (27, 4), (19, 14)]
    for cx, cy in clusters:
        col = [7, 8, 9, 10, 13, 14][rng_sc.randint(0, 6)]
        hi = min(11, col + 1) if col < 12 else 15
        for dx, dy in [(0, 0), (1, 0), (-1, 1), (0, 1), (1, 1), (0, 2)]:
            px, py = max(0, min(31, cx + dx)), max(0, min(31, cy + dy))
            sc_img[py, px] = hi if dy == 0 else (3 if dy == 2 else col)
    out["vb_leaf_sc"] = pixels(sc_img, leaf_fall_pal)

    # 4. Authentic Game Freak Gen 5 Scalloped 2-Layer Tall Grass (Emerald + Warm Route 20 Autumn!)
    fern = (
        "128836 094513 105c19 1b7822 2a942b 3eb034 56c83e 72dc52 "
        "90ea6c acf488 c6f9a6 dcfbc2 edfdd9 f7ffed fbfff8 fffffe"
    )
    kusa_base, fern_pal = _load_quantized("c1_kusa_ec2.png", (16, 16), fern, cutout=True, lo=1, hi=5)
    kusa_tips, _ = _load_quantized("c1_kusa_ec1.png", (16, 16), fern, cutout=True, lo=3, hi=7)
    out["vb_brush"] = (kusa_base, fern_pal)
    out["vb_tips"] = (kusa_tips, fern_pal)

    fern_aut = (
        "84912d 443a0c 5e4e10 7a6316 987a1d b69226 d0aa34 e4c24a "
        "f2d668 fae68c fdf2b0 fef8cf fefce4 fffef2 fffff9 ffffff"
    )
    kusa_aut_b, fern_aut_pal = _load_quantized("c1_kusa_ec2.png", (16, 16), fern_aut, cutout=True, lo=1, hi=5)
    kusa_aut_t, _ = _load_quantized("c1_kusa_ec1.png", (16, 16), fern_aut, cutout=True, lo=3, hi=7)
    out["vb_brush_aut"] = (kusa_aut_b, fern_aut_pal)
    out["vb_tips_aut"] = (kusa_aut_t, fern_aut_pal)

    # 5. CRISP PIXEL-ART GEN 5 TREE CANOPIES (32x32 Game Freak g5_54ki02bx/dx)
    crown_green = (
        "0a2a0f 124018 1c5a22 27762c 369236 48ac42 5ec454 78d86a "
        "96e886 b4f2a4 cef8c0 e2fcd8 effde9 f8fef4 fcfff9 fffffe"
    )
    t_lo, g_pal = _load_quantized("g5_54ki02bx.png", (32, 32), crown_green, cutout=True, lo=1, hi=6)
    t_hi, _ = _load_quantized("g5_54ki02dx.png", (32, 32), crown_green, cutout=True, lo=2, hi=7)
    out["vb_oak"] = (np.where(t_lo == 0, 0, np.clip(t_lo - 1, 1, 5)), g_pal)
    out["vb_crown"] = (t_lo, g_pal)
    out["vb_sun"] = (t_hi, g_pal)

    crown_autumn = (
        "44150c 5e1e10 7a2a14 963a18 b24e1c cd6522 e07f2b ef9b39 "
        "f7b54d fccd69 ffe08a ffefae fff7ce fffbe2 fffdf2 fffffa"
    )
    a_lo, a_pal = _load_quantized("g5_54ki02bx.png", (32, 32), crown_autumn, cutout=True, lo=1, hi=7)
    a_hi, _ = _load_quantized("g5_54ki02dx.png", (32, 32), crown_autumn, cutout=True, lo=3, hi=9)
    out["vb_maple_lo"] = (np.where(a_lo == 0, 0, np.clip(a_lo - 1, 1, 6)), a_pal)
    out["vb_maple_mid"] = (a_lo, a_pal)
    out["vb_maple_hi"] = (a_hi, a_pal)

    # 6. ORGANIC MULTI-VARIANT BOTANICAL FLOAROMA FLOWER CLUSTERS (individual rounded blooms with organic scatter — ZERO diagonal `\ \` stripe grid!)
    def _organic_flower_cluster(pal_hex: str, blooms: list[tuple[int, int, int, int, int, int]]):
        """Hand-pixeled rounded 5-petal botanical blooms + small bright green leaves scattered organically across 32x32 transparent tile."""
        img = np.zeros((32, 32), dtype=int)
        # First stamp soft small 3-4px leaf tufts peeking behind each bloom
        for bx, by, rad, c_lo, c_mid, c_hi in blooms:
            for ldx, ldy in [(-rad, 1), (rad, 1), (0, rad)]:
                for ddx, ddy in [(0, 0), (1, 0), (0, 1)]:
                    tx, ty = bx + ldx + ddx, by + ldy + ddy
                    if 1 <= tx <= 30 and 1 <= ty <= 30 and img[ty, tx] == 0:
                        img[ty, tx] = 1 if (ddy == 1) else 2
        # Then stamp crisp rounded 5-petal pixel blooms (varied radii 2..3 so clusters look genuinely botanical!)
        for bx, by, rad, c_lo, c_mid, c_hi in blooms:
            if rad >= 3:
                shape = [
                    (-2, -1), (-1, -2), (0, -2), (1, -2), (2, -1),
                    (-2, 0), (-1, -1), (0, -1), (1, -1), (2, 0),
                    (-2, 1), (-1, 0), (1, 0), (2, 1),
                    (-1, 1), (0, 1), (1, 1), (-1, 2), (0, 2), (1, 2),
                ]
            else:
                shape = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1), (0, -2), (0, 2), (-2, 0), (2, 0)]
            for dx, dy in shape:
                tx, ty = bx + dx, by + dy
                if 1 <= tx <= 30 and 1 <= ty <= 30:
                    if dy <= -1:
                        img[ty, tx] = c_hi
                    elif dy >= 1 and abs(dx) >= 1:
                        img[ty, tx] = c_lo
                    else:
                        img[ty, tx] = c_mid
            if 1 <= bx <= 30 and 1 <= by <= 30:
                img[by, bx] = 15  # bright sunlit cream-gold stamen center
        pal = [tuple(bytes.fromhex(c)) for c in pal_hex.split()]
        assert len(pal) == 16
        return img, pal

    fl_pal = (
        "000000 186b24 2b9434 45ba48 "
        "c26814 e89e28 ffd85a "   # 4,5,6: sunny marigold / buttercup
        "b63a72 e4689e ffaed2 "   # 7,8,9: Floaroma rose-pink
        "3e6ec4 6ea0ee b4daff "   # 10,11,12: Floaroma sky-blue
        "7e52be b286ee "          # 13,14: Floaroma pastel lavender
        "fff7b4"                  # 15: bright cream-gold stamen
    )
    # 4 genuinely distinct, non-diagonal, organic rounded botanical clusters spilling naturally toward edges!
    out["vb_fl_gold"] = _organic_flower_cluster(fl_pal, [
        (6, 6, 3, 4, 5, 6), (17, 5, 2, 4, 5, 6), (26, 9, 3, 4, 5, 6),
        (11, 15, 3, 4, 5, 6), (22, 18, 2, 4, 5, 6), (6, 24, 2, 4, 5, 6), (16, 26, 3, 4, 5, 6), (27, 25, 2, 4, 5, 6),
    ])
    out["vb_fl_pink"] = _organic_flower_cluster(fl_pal, [
        (5, 8, 3, 7, 8, 9), (15, 4, 3, 13, 14, 9), (26, 6, 2, 7, 8, 9),
        (21, 14, 3, 7, 8, 9), (9, 18, 2, 13, 14, 9), (27, 22, 3, 7, 8, 9), (14, 26, 3, 7, 8, 9), (4, 27, 2, 13, 14, 9),
    ])
    out["vb_fl_blue"] = _organic_flower_cluster(fl_pal, [
        (8, 5, 3, 10, 11, 12), (21, 6, 3, 13, 14, 12), (4, 15, 2, 10, 11, 12),
        (15, 14, 3, 10, 11, 12), (26, 16, 3, 10, 11, 12), (10, 25, 3, 13, 14, 12), (22, 26, 2, 10, 11, 12),
    ])
    out["vb_fl_mix"] = _organic_flower_cluster(fl_pal, [
        (6, 5, 3, 7, 8, 9), (19, 6, 3, 4, 5, 6), (27, 11, 2, 10, 11, 12),
        (11, 14, 3, 10, 11, 12), (23, 19, 3, 7, 8, 9), (5, 23, 3, 4, 5, 6), (15, 26, 2, 13, 14, 9), (26, 27, 2, 4, 5, 6),
    ])

    # 7. Seamless Soft Ground AO (linear-safe center band for cliff edge_strips + organic radial shadow for boulders/trees)
    center_blend = np.clip((np.abs(x - 31.5) - 4.0) / 6.0, 0.0, 1.0)
    r_radial = radius + noise(4) * 0.055
    r_linear = np.abs(v)
    shadow = r_linear * (1.0 - center_blend) + r_radial * center_blend
    out["vb_root"] = pixels(np.where(shadow < 1.0, np.clip(0.9 + shadow * 1.9 + noise(4) * 0.22, 1, 3), 0), leaf)

    # 8. 100% HORIZONTALLY SEAMLESS 256x64 STRATIFIED COASTAL ROCK CLIFFS (soft natural fissures, warm weathered ledges & scalloped brow!)
    soil = (
        "21150b 342213 49311b 604226 785635 906c47 a6825c ba9771 "
        "cca985 dcc09e ead3b6 094119 106127 188135 229d44 2fb652"
    )
    soil_pal = [tuple(bytes.fromhex(c)) for c in soil.split()]
    y64, x256 = np.mgrid[:64, :256]

    def noise256(cell: int):
        grid = rng.uniform(-1, 1, (64 // cell, 256 // cell))
        row, col = y64 // cell, x256 // cell
        fy = (y64 % cell) / cell
        fx = (x256 % cell) / cell
        fy = fy * fy * (3 - 2 * fy)
        fx = fx * fx * (3 - 2 * fx)
        r1 = (row + 1) % grid.shape[0]
        c1 = (col + 1) % grid.shape[1]
        a = grid[row, col] * (1 - fx) + grid[row, c1] * fx
        b = grid[r1, col] * (1 - fx) + grid[r1, c1] * fx
        return a * (1 - fy) + b * fy

    n64, n32, n16, n8, n4 = noise256(64), noise256(32), noise256(16), noise256(8), noise256(4)
    col_profile = (
        np.mean(n16, axis=0, keepdims=True) * 0.85
        + np.mean(n8, axis=0, keepdims=True) * 1.15
        + np.mean(n4, axis=0, keepdims=True) * 0.65
    )
    col_grad = np.roll(col_profile, -1, axis=1) - np.roll(col_profile, 1, axis=1)
    strata = np.sin(y64 * 0.36 + n16 * 1.9 + n8 * 0.9) * 0.48
    fine_grain = n16 * 0.45 + n8 * 0.50 + n4 * 0.38
    cliff_256 = np.clip(5.3 + col_profile * 0.78 + col_grad * 1.65 + strata + fine_grain - (y64 / 64.0) * 1.05, 2, 8).astype(int)
    # Soft natural weathered rock crevices (strictly interior to avoid tile-edge vertical seams)
    not_panel_edge = (x256 % 32 >= 2) & (x256 % 32 <= 29)
    fissure = not_panel_edge & ((col_profile < -0.78) | ((col_grad < -0.58) & (n4 < 0.15)))
    deep_fissure = not_panel_edge & (col_profile < -1.05) & (n4 < -0.10)
    cliff_256 = np.where(fissure, 2, cliff_256)
    cliff_256 = np.where(deep_fissure, 1, cliff_256)
    # Subtle coastal moss flecks tucked under upper sandstone ledges
    cliff_moss = (y64 >= 14) & (y64 <= 25) & ((n16 * 0.65 + n8 * 0.65) > 0.66) & (cliff_256 >= 3) & (cliff_256 <= 5)
    cliff_256 = np.where(cliff_moss, 12, cliff_256)
    # Organic faceted rock footing stones along bottom rows (y >= 50)
    stone_top = 51 + (n32 * 2.4 + n16 * 2.2 + n8 * 1.3).astype(int)
    stone_val = np.clip(3.2 + col_grad * 1.0 + n8 * 0.90 - (y64 - 51) * 0.08, 2, 6).astype(int)
    stone_seam = (y64 >= stone_top) & ((np.abs(n8 + n4 * 0.5) < 0.06) | ((y64 == stone_top) & (n8 < 0.2)))
    cliff_256 = np.where(y64 >= stone_top, np.where(stone_seam, 1, stone_val), cliff_256)
    # Deeply scalloped grass overhang brow clamped strictly to y <= 14 (v <= 0.22) so lower bands stay 100% clean rock!
    edge_256 = np.clip((8.4 + n64 * 2.4 + n32 * 2.1 + n16 * 1.5 + n8 * 0.9).astype(int), 4, 14)
    cliff_256 = np.where(y64 < edge_256, np.clip(14.8 - y64 * 0.32 + n8 * 0.45, 11, 15).astype(int), cliff_256)
    cliff_256 = np.where((y64 >= edge_256) & (y64 <= edge_256 + 1), 2, cliff_256)
    out["vb_cliff"] = (cliff_256, soil_pal)

    rough = noise(4) * 0.08 + noise(2) * 0.035
    edge_64 = edge_256[:, :64]
    turf = np.where(y < edge_64 + 4, np.clip(3.4 + y / 3.2 + rough * 7, 1, 6), 0)
    turf_8 = turf[:16:2, ::2].copy()
    turf_8[7, :] = 0
    out["vb_turf"] = pixels(turf_8, leaf)
    out["vb_turf_mix"] = pixels(turf_8, mix_leaf)
    out["vb_turf_aut"] = pixels(turf_8, aut_leaf)

    # 9. Architecture & Props
    out["vb_bark"] = pixels(np.clip(4.1 + 1.8 * np.sin(0.79 * x + noise(8)) + noise(4) + noise(2), 1, 7), soil)
    trunk = np.where(x % 8 < 2, 1, 4.8 + y / 34 - x % 4 * 0.45)
    out["vb_trunk"] = pixels(trunk[::4, :16], soil)
    plank_pal = (
        "2d1e10 422c18 54391f 664627 785430 89633a 9a7346 aa8354 "
        "b99365 c7a477 d5b68b e1c8a1 ecd9b8 f5e8d0 fbf3e4 fffff8"
    )
    out["vb_plank"] = pixels(
        np.where(x % 8 == 0, 1, np.where(x % 8 == 1, 8, 5.4 + noise(4) + noise(2) + x % 8 * 0.18)), plank_pal
    )

    plaster_pal = (
        "2a1d11 422d1a 5c4026 785636 96724c b4926c cdb08e e0c9aa "
        "eedcc2 f6ead6 fbf4e8 fffcf6 3a526c 587a9c 82a8cc b8d8f2"
    )
    ry, rx = np.mgrid[:32, :32]
    plas = np.clip(9.2 + ((rx ^ ry) % 3) * 0.35 - (ry / 32.0) * 1.0, 7, 11).astype(int)
    plas = np.where(ry >= 25, np.where(((rx + (ry // 3) * 4) % 8 == 0) | (ry == 25) | (ry == 28), 3, 6), plas)
    plas[(ry <= 2) | (rx <= 1) | (rx >= 30)] = 1
    out["vb_plaster"] = pixels(plas, plaster_pal)

    roof_pal = (
        "3c1814 54241e 6e3229 884236 a25445 ba6856 ce7e6a df9682 "
        "5c4935 766048 927a5e b09878 ccb696 e4d2b4 f4e8d2 fdf7eb"
    )
    tile_var = ((ry // 8) * 5 + ((rx + (ry // 8) * 4) // 8) * 7) % 3 - 1
    shingle = np.clip(4.3 + tile_var * 0.55 + ((ry % 8) * 0.35) + np.where((rx + (ry // 8) * 4) % 8 == 0, -2.0, 0.0), 1, 7)
    shingle = np.where(ry % 8 == 7, 0, shingle)
    out["vb_roof"] = pixels(shingle, roof_pal)

    sail = np.full((32, 32), 14, dtype=int)
    sail[(rx % 8 == 0) | (ry % 8 == 0)] = 9
    sail[(rx <= 1) | (rx >= 30) | (ry <= 1) | (ry >= 30)] = 8
    out["vb_sail"] = pixels(sail, roof_pal)

    # Crisp 2px cross-mullions on EMISSIVE vb_lamp (lit=False!) so all trail lamps, bridge lanterns & cottage/gatehouse windows glow warmly golden-amber at night!
    lamp_pal = (
        "181d24 262e3a 3a4658 526176 708096 92a2b6 b8c6d6 dce4ee "
        "d67a12 f29f20 ffbd38 ffd564 ffe690 fff2bc fff9dc fffff4"
    )
    lamp = np.full((32, 32), 1, dtype=int)
    glass = (ry >= 3) & (ry <= 28) & (rx >= 3) & (rx <= 28)
    glow = 14.8 - np.hypot((rx - 15.5) / 13.0, (ry - 15.5) / 13.0) * 4.4
    lamp = np.where(glass, np.clip(glow, 9, 14), lamp)
    lamp[(ry <= 3) | (ry >= 28) | (rx <= 3) | (rx >= 28) | (rx == 15) | (rx == 16) | (ry == 15) | (ry == 16)] = 0
    out["vb_lamp"] = pixels(lamp, lamp_pal)

    # 360-degree horizontally seamless sculpted top-lit coastal boulders (ZERO vertical dark seam edge!)
    boulder_pal = (
        "281a10 3d2718 543723 6e4b31 876042 9f7655 b58d6b c9a382 "
        "dab99c e8ceb4 1c4e18 2b6c24 408a34 5aa848 76c05e 94d478"
    )
    horiz_shade = np.cos(2.0 * math.pi * (x - 18.0) / 64.0) * 0.72
    top_light = (1.0 - y / 63.0) * 3.5 + horiz_shade - np.clip((y - 44.0) / 19.0, 0.0, 1.0) * 1.15
    rock_pat = noise(16) * 0.65 + noise(8) * 0.85 + noise(4) * 0.62 + noise(2) * 0.30
    rock_val = np.clip(3.5 + top_light + rock_pat, 2, 8)
    # Subtle periodic weathered facets (never dark vertical border stripes at x=0/63 or x=21/43!)
    rock_crack = (noise(8) + noise(4) * 0.55) < -0.84
    rock_val = np.where(rock_crack, 2, rock_val)
    rock_val = np.where(y >= 59, np.clip(rock_val - 1.2, 1, 4), rock_val)
    out["vb_stone"] = pixels(rock_val[::2, ::2], boulder_pal)
    # Organic scalloped 360-degree periodic moss crown draping across top facets
    moss_edge = np.clip(11.0 + noise(16) * 3.2 + noise(8) * 2.2 + noise(4) * 1.0, 5, 17).astype(int)
    moss_tone = np.clip(14.6 - y * 0.22 + noise(4) * 0.85, 11, 15)
    moss_cap = np.where(y < moss_edge, moss_tone, np.where(y == moss_edge, 2, rock_val))
    out["vb_stone_m"] = pixels(moss_cap[::2, ::2], boulder_pal)

    # Crisp nearest-neighbor pixel-art shadowed interior doorway texture (ZERO smooth bluish-grey gradient!)
    portal_pal = (
        "0a0c10 11141c 181d28 222836 2e3545 3e3222 54442f 6c583e "
        "846d4e 9c8360 b39974 c7ae8a d8c2a1 e6d4b7 f1e4cc fdf8ef"
    )
    py_p, px_p = np.mgrid[:32, :32]
    # Solid dark shadowed interior with crisp pixel-stepped carved warm sandstone arch rim at top 4 rows & side 2 cols!
    p_val = np.full((32, 32), 1, dtype=int)
    p_val[py_p < 10] = 0
    p_val[py_p >= 24] = 2
    # Crisp dark mortar outline + warm sandstone stepped arch corners in top-left & top-right
    corner_d = np.minimum(px_p, 31 - px_p) + py_p
    p_val = np.where(corner_d <= 5, 11, np.where(corner_d == 6, 5, p_val))
    p_val[(px_p <= 1) | (px_p >= 30) | (py_p <= 1)] = 5
    out["vb_portal"] = pixels(p_val, portal_pal)

    stump_top_pal = (
        "2d220c 3f3012 52401a 665123 7b642e 8f783b a28c49 b49f5a "
        "c4b16e d3c283 e0d299 ece1b2 3c5429 527138 6b8d4a 85a861"
    )
    bayer = (((x & 1) ^ (y & 1)) - 0.5) * 0.22
    warp_r = radius + noise(16) * 0.09 + noise(8) * 0.045 + noise(4) * 0.02
    sun_grad = -(u * 0.48 + v * 0.38)
    rings = 3.2 + (radius ** 0.85) * 3.6 + np.sin(24 * warp_r) * 0.68 + sun_grad * 0.65 + bayer + noise(4) * 0.12
    out["vb_rings"] = pixels(np.where(radius > 0.94, 1, np.where(radius > 0.90, 2, np.clip(rings, 2, 8))), stump_top_pal)

    mush_pal = (
        "382e24 4b3f32 615344 776857 8d7d6a a1917d b4a591 c5b7a5 "
        "d4c8b8 e1d7ca ede5db f6f1ea b48a5c cca272 e2ba8a f4d4a6"
    )
    mush_grad = np.clip(7.6 - y * 0.09 + dapple * 0.35, 2, 8)
    mush_grad = np.where((y > 56) | (y < 3), 1, mush_grad)
    out["vb_fungus"] = pixels(mush_grad[::4, ::4], mush_pal)
    cap_grad = np.clip(7.4 - radius * 2.4 + dapple * 0.28, 3, 8)
    out["vb_cap"] = pixels(np.where(radius > 0.90, 1, np.where(radius > 0.84, 2, cap_grad)), mush_pal)

    flecks = np.array([[int(c, 16) for c in line] for line in (
        "0000000000000000", "0000000000000000", "0000000f00000000", "000f000e000f0000",
        "000e00ed000e0000", "0f0dd0dc00dd0f00", "0e0cc0cc00cc0e00", "00dccccccccd0000",
        "000cccccccc00000", "0000cccccc000000", "0000000000000000", "0000000000000000",
        "0000000000000000", "0000000000000000", "0000000000000000", "0000000000000000",
    )])
    out["vb_leaf"] = pixels(flecks, stump_top_pal)

    rail_pal = (
        "000000 18202c 263345 394b62 506680 6c84a0 8ca4be b0c4d9 "
        "d4e2ef ecf3f9 222d3d 34445a 4c5f78 687e99 889eb8 acc0d6"
    )
    rail = np.zeros((32, 32), dtype=int)
    rail[(ry >= 3) & (ry <= 6)] = np.where(ry[(ry >= 3) & (ry <= 6)] == 3, 8, np.where(ry[(ry >= 3) & (ry <= 6)] == 6, 1, 5))
    rail[(ry >= 25) & (ry <= 28)] = np.where(ry[(ry >= 25) & (ry <= 28)] == 25, 7, np.where(ry[(ry >= 25) & (ry <= 28)] == 28, 1, 4))
    for bx in (2, 10, 18, 26):
        rail[(ry >= 6) & (ry <= 25) & (rx >= bx) & (rx <= bx + 2)] = np.where(
            rx[(ry >= 6) & (ry <= 25) & (rx >= bx) & (rx <= bx + 2)] == bx, 7, np.where(
                rx[(ry >= 6) & (ry <= 25) & (rx >= bx) & (rx <= bx + 2)] == bx + 2, 1, 3
            )
        )
    out["vb_rail"] = pixels(rail, rail_pal)

    # 10. ANIMATED WATER SUITE
    animations = {}

    def animate(name: str, ticks: int, frames: list[np.ndarray], colors: str | None = None):
        pal_str = colors or river
        frames_arr = [np.clip(np.round(f), 0, 15).astype(int) for f in frames]
        visible = np.any(np.array(frames_arr) > 0, axis=0)
        assert not np.any(visible & (np.ptp(frames_arr, axis=0) == 0)), f"frozen texel in {name}"
        pal = [tuple(bytes.fromhex(c)) for c in pal_str.split()]
        assert len(pal) == 16
        out[name] = (frames_arr[0], pal)
        animations[name] = (ticks, frames_arr)

    river = (
        "0e4c5e 166278 1f788e 2c8ca2 3ca0b4 52b2c4 6cc4d2 8ad4de "
        "84e0f9 a3ecfc c0f4fd d9f9fe ecfeff f6ffff fcffff ffffff"
    )
    tau = 2 * math.pi
    w_a = noise(16) * 0.65 + noise(8) * 0.45
    w_b = noise(8) * 0.50 + noise(4) * 0.35
    stream = []
    for i in range(16):
        a = np.roll(w_a, i * 4, axis=0)
        b = np.roll(w_b, i * 4, axis=0)
        undul = np.sin(tau * x / 64.0 + a * 1.4) * 1.6
        band1 = np.cos(tau * ((y + undul) / 16.0 - i / 16.0)) * 1.15
        band2 = np.sin(tau * ((y - undul * 0.5) / 32.0 - i / 16.0) + b * 0.8) * 0.65
        val = 3.7 + band1 + band2 + a * 0.55
        stream.append(np.clip(val, 1, 7)[::2, ::2])
    animate("vb_stream", 3, stream, river)

    brook_pal = (
        "053d5c 095278 0f6992 177fa9 2293be 30a6ce 46b8dc 62c9e7 "
        "82daf0 a2e8f7 c0f2fb d9f8fd ecfeff f6ffff fcffff ffffff"
    )
    animate("vb_brook", 3, stream, brook_pal)

    ring_f = []
    for i in range(16):
        rad = radius + np.sin(x * 0.25 + y * 0.25 + i * tau / 16) * 0.020
        pulse = np.sin(tau * (rad * 2.0 - i / 16))
        inner_b = (rad > 0.68) & (rad <= 0.76)
        outer_b = (rad > 0.76) & (rad < 0.84)
        val = np.where(
            inner_b,
            np.clip(10.0 + pulse * 2.4, 7, 13),
            np.where(outer_b, np.clip(6.4 + pulse * 2.0, 4, 9), 0),
        )
        ring_f.append(val[::2, ::2])
    animate("vb_ripple", 2, ring_f, river)

    cascade = (
        "0d7e9c 1898b5 2ab0ca 40c6dc 5ad9ea 78e8f4 97f2f9 b4f8fb "
        "cefcfe e1fdfe ecfeff f4ffff f9ffff fcffff feffff ffffff"
    )
    churn = noise(4) + noise(2)
    distance = np.hypot(u * 0.78, y / 64) + churn * 0.006
    pool = []
    for i in range(16):
        front = np.cos(tau * (distance * 1.15 - i / 16))
        edge = 0.92 + front * 0.026
        ring1 = (distance > edge * 0.36) & (distance < edge * 0.56)
        ring2 = (distance > edge * 0.72) & (distance < edge * 0.92)
        val = np.where(
            distance <= edge * 0.36,
            np.clip(5.2 + front * 1.3, 3, 7),
            np.where(ring1, np.clip(8.0 + front * 1.4, 6, 10), np.where(ring2, np.clip(4.6 + front * 1.3, 2, 7), 0)),
        )
        pool.append(val)
    animate("vb_eddy", 2, pool, cascade)

    coarse = noise(16)
    streaks = rng.uniform(-1, 1, (8, 32))
    fraction = y % 8 / 8
    strands = streaks[y // 8, x // 2] * (1 - fraction) + streaks[(y // 8 + 1) % 8, x // 2] * fraction
    v_lanes = np.sin(x * 0.58) * 0.95 + np.sin(x * 1.32 + 0.6) * 0.55
    margin = np.minimum(x, 63 - x)
    curve_y = 6.0 + 3.0 * ((x - 31.5) / 31.5) ** 2
    crest = np.clip(1 - np.abs(y - curve_y) / 4.5, 0, 1)
    mist = np.clip((y - 52) / 11, 0, 1)
    falls = []
    for i in range(16):
        flow = np.roll(strands * 0.85 + coarse * 0.45, i * 4, axis=0)
        shimmer_v = np.sin(y * 0.24 - i * tau / 16 + x * 0.14) * 1.35
        top_boost = np.where(y < 12, 0.8, 0.0)
        rim_w = 1.7 + top_boost + np.sin(y * 0.30 - i * tau / 16) * 1.1 + np.sin(y * 0.71 + 1.3) * .8
        rim = np.clip((rim_w - margin) / 0.85, 0, 1)
        sheet = 5.4 + v_lanes * 0.65 + flow + shimmer_v + crest * 1.5 + mist * 1.6
        sheet -= np.maximum(0, curve_y - y) * 0.12
        falls.append(np.clip(sheet * (1 - rim) + (9.2 + flow * 1.3 + shimmer_v * 1.5) * rim, 1, 15))
    animate("vb_falls", 1, falls, cascade)

    shibu_base, _ = _load_quantized("c2_taki_shibu_1.png", (16, 16), cascade, cutout=True, lo=6, hi=14)
    shibu_base[:3, :] = 0
    shibu_64 = np.tile(shibu_base, (1, 4))
    foam = []
    for i in range(16):
        shifted = np.roll(shibu_64, i * 2, axis=1)
        pulse = np.round(np.sin(x[:16] * 0.40 + i * tau / 16) * 1.4).astype(int)
        bot_cut = 12.2 + 2.4 * np.abs(np.sin(x[:16] * np.pi / 9.0 - i * tau / 16))
        edge_d = np.minimum(x[:16], 63 - x[:16])
        corner_cut = (edge_d < 5) & (y[:16] < (7 - edge_d))
        frame = np.where((shifted == 0) | (y[:16] > bot_cut) | corner_cut, 0, np.clip(shifted + pulse, 7, 15))
        foam.append(frame)
    animate("vb_foam", 1, foam, cascade)

    surf_frames = []
    for i in range(12):
        scallop = 4.2 + 3.2 * np.abs(np.sin(tau * (x / 64.0 - i / 12.0))) + 1.6 * np.sin(tau * (x / 21.3 + i / 12.0))
        crest_b = y < (scallop * 0.42)
        mid_b = (y >= (scallop * 0.42)) & (y < (scallop * 0.88))
        outer_b = (y >= (scallop * 0.88)) & (y < (scallop + 2.4))
        w_m = np.sin(tau * (x / 32.0 - i / 12.0))
        val = np.where(
            crest_b,
            np.clip(8.8 + w_m * 1.8 - y * 0.4, 6, 12),
            np.where(mid_b, np.clip(4.6 + w_m * 1.4, 2, 7), np.where(outer_b, np.clip(2.6 + w_m * 1.1, 1, 5), 0)),
        )
        surf_frames.append(val[:16, ::2])
    animate("vb_surf", 3, surf_frames, cascade)

    rim_b = 11.5 + np.sin(tau * x / 64.0) * 1.0
    bank = []
    for i in range(12):
        wave = np.sin(tau * (x / 64.0 - i / 12.0))
        shore = np.where(y < rim_b + wave * 1.3, np.clip(1.3 + y / 8.5 + wave * 0.90, 1, 3), 0)
        bank.append(shore[:16, ::2])
    animate("vb_bank", 3, bank, river)

    out.update(shape_textures())
    rotor_frames, rotor_pal = rotor()
    out["vb_rotor"] = (rotor_frames[0], rotor_pal)
    animations["vb_rotor"] = (4, rotor_frames)
    return out, animations


ROCK_PAL = "24170e 352316 48301e 5c4028 715033 87633f 9d774e b28c61 c6a279 d8b993 f4e0c2 fbf0dc 2c4a1e 3a5e28 517634 6d8c46"


def boulders(rng, tile_noise, w, h, count, shift):
    """Rounded stones packed together: each has a lit crown and a shaded underside, and melts into the one above it."""
    pts = np.array([(rng.uniform(0, w), rng.uniform(0, h)) for _ in range(count)])
    gy, gx = np.mgrid[:h, :w]
    for _ in range(3):                                   # spread them out a little, without lining them up in courses
        dd = np.array([np.hypot((gx - px + w / 2) % w - w / 2, (gy - py + h / 2) % h - h / 2) for px, py in pts])
        near = np.argmin(dd, axis=0)
        for k, (px, py) in enumerate(pts):
            sel = near == k
            pts[k] = (px + .6 * ((gx - px + w / 2) % w - w / 2)[sel].mean()) % w, (py + .6 * ((gy - py + h / 2) % h - h / 2)[sel].mean()) % h
    seeds = [(px, py, rng.uniform(.70, 1.35), rng.uniform(-.7, .7)) for px, py in pts]
    yy, xx = np.mgrid[:h, :w].astype(float)
    warp_x, warp_y = tile_noise(16) * 3.2 + tile_noise(8) * 1.6, tile_noise(16) * 2.6 + tile_noise(8) * 1.4
    d = []
    for sx, sy, sc, _ in seeds:
        dx = (xx + warp_x - sx + w / 2) % w - w / 2
        dy = (yy + warp_y - sy + h / 2) % h - h / 2
        d.append(np.hypot(dx * 1.06, dy * .84) / sc)
    d = np.array(d)
    order = np.argsort(d, axis=0)
    d1, d2 = np.take_along_axis(d, order[:1], 0)[0], np.take_along_axis(d, order[1:2], 0)[0]
    own = order[0]
    joint = d2 - d1
    dy = np.empty((h, w))
    dx = np.empty((h, w))
    tone = np.empty((h, w))
    for k, (sx, sy, _, t) in enumerate(seeds):
        sel = own == k
        dy[sel] = ((yy + warp_y - sy + h / 2) % h - h / 2)[sel]
        dx[sel] = ((xx + warp_x - sx + w / 2) % w - w / 2)[sel]
        tone[sel] = t
    val = 5.2 + shift + tone - dy * .20 - dx * .07 + np.clip(joint, 0, 5) * .22 + tile_noise(8) * .45 + tile_noise(4) * .55
    val = np.where((dy < -3) & (joint > 3.2) & (joint < 6.4), val + 1.0, val)
    under = np.clip(dy / 7, -1, 1)                       # dark only beneath a boulder; its crown melts into the one above
    val = np.where(joint < 3.0, val - .5 - 1.3 * np.clip(under, 0, 1), val)
    val = np.where((joint < 1.3) & (under > -.25), 2.6 - under, val)
    val = np.where((joint < 1.0) & (under <= -.25), 4.2, val)
    rock = np.clip(np.round(val), 1, 9).astype(int)
    moss = (tile_noise(16) + tile_noise(8) * .7 > .78) & (dy < -1.5) & (joint > 1.3)
    rock = np.where(moss, np.clip(13 + (dy < -4), 12, 14), rock)
    return rock


def shape_textures():
    """The land's own skin: weathered rock that tiles both ways, a ragged turf lip for every grass, and beach sand."""
    rng = np.random.RandomState(77)
    w, h = 128, 64

    def tile_noise(cell):
        g = rng.uniform(-1, 1, (h // cell, w // cell))
        yy, xx = np.mgrid[:h, :w]
        i, j, fy, fx = yy // cell, xx // cell, yy % cell / cell, xx % cell / cell
        fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
        a = g[i, j] * (1 - fx) + g[i, (j + 1) % g.shape[1]] * fx
        b = g[(i + 1) % g.shape[0], j] * (1 - fx) + g[(i + 1) % g.shape[0], (j + 1) % g.shape[1]] * fx
        return a * (1 - fy) + b * fy

    out = {}
    pal = [tuple(bytes.fromhex(c)) for c in ROCK_PAL.split()]
    out["vb_rock"] = (boulders(rng, tile_noise, w, h, 17, 0.0), pal)
    out["vb_rock_b"] = (boulders(rng, tile_noise, w, h, 9, -.9), pal)
    # Thin beds of harder stone that run through the tall faces
    lay, yy, xx = np.zeros((h, w)), *np.mgrid[:h, :w]
    bend = tile_noise(32) * 3.2 + tile_noise(16) * 1.6
    pos = (yy + bend) % h
    edges = np.array([0, 7, 17, 23, 34, 41, 52, 59, 64])
    for k in range(8):
        sel = (pos >= edges[k]) & (pos < edges[k + 1])
        t = (pos - edges[k]) / (edges[k + 1] - edges[k])
        lay[sel] = (6.6 + [.5, -.7, .3, -.3, .8, -.9, .2, -.4][k] - 3.0 * t ** 1.6)[sel]
        cut = (xx + 23 * k + tile_noise(8) * 3) % (w / 3) < 1.6
        lay = np.where(sel & cut, 2.4, lay)
    out["vb_rock_s"] = (np.clip(np.round(lay + tile_noise(8) * .5 + tile_noise(4) * .5), 1, 9).astype(int), pal)

    # One dressed slab per tread: pale worn front edge, a darker heel, no joints.
    yy, xx = np.mgrid[:32, :32]
    g = tile_noise(8)[:32, :32] * .6 + tile_noise(4)[:32, :32] * .5
    slab = np.clip(np.round(6.4 + g - 2.6 * np.clip(1 - yy / 9, 0, 1) + (yy > 25)), 3, 9).astype(int)     # v 0 is the heel, in the shade of the step above
    slab[rng.randint(3, 29, 14), rng.randint(3, 29, 14)] = 3
    out["vb_step"] = (slab, [tuple(bytes.fromhex(c)) for c in (
        "2e2016 463222 5e4630 785c40 927452 a88a64 bc9f78 ceb48e dec8a6 ecdabe f6ead4 fff8ea ffffff ffffff ffffff ffffff").split()])

    # Turf lip, 64 x 32 for four tiles: soft top, bright rounded tufts, dark tips.
    x = np.arange(64)
    wave = lambda *ps: sum(a * np.sin(2 * math.pi * (x * f / 64 + p)) for a, f, p in ps)  # noqa: E731
    edge = 20 + wave((2.2, 3, .1), (2.4, 7, .37), (1.6, 13, .71), (1.2, 21, .2))
    lips = {
        "vb_lip": "0c2410 184220 225a2a 2e7234 3a8a3c 48a245 5cb452 78c866 9cdc84 c2eca8 e2f8d0 ffffff ffffff ffffff ffffff ffffff",
        "vb_lip_mix": "1c3a18 2a5420 38702a 468c34 56a63f 6abc4c 86d05e a4e076 c2ee94 dcf8b8 f0fdd8 ffffff ffffff ffffff ffffff ffffff",
        "vb_lip_aut": "26300c 3a4a16 4e611e 627828 768e32 8ca33f a4b952 bccd6c d2de90 e6ecb8 f6f8dc ffffff ffffff ffffff ffffff ffffff",
    }
    img = np.zeros((32, 64), int)
    for i in range(64):
        e = int(np.clip(edge[i], 13, 27))
        for j in range(e):
            t = j / e
            img[j, i] = 5 if t < .42 else 6 if t < .62 else 8 if t < .86 else 7
        img[e - 1, i] = 3
        if e < 31:
            img[e, i] = 1
    side = np.roll(edge, 1) - edge
    for i in range(64):
        e = int(np.clip(edge[i], 13, 27))
        if side[i] > .6:
            img[max(0, e - 6):e - 1, i] = 4
    img[:4] = 5
    for name, p in lips.items():
        out[name] = (img.copy(), [tuple(bytes.fromhex(c)) for c in p.split()])

    out["vb_shade"] = (np.full((8, 8), 1), [tuple(bytes.fromhex(c)) for c in ("0c2418 " * 16).split()])
    for name, src in (("vb_pine", "g5_ki03bx.png"), ("vb_pine_top", "g5_ki03dx.png")):
        a = np.asarray(Image.open(BY_NAME / src).convert("RGBA").resize((32, 32), Image.Resampling.NEAREST))
        q = Image.fromarray(a[:, :, :3]).quantize(15, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        p = np.array(q.getpalette()[:45]).reshape(-1, 3)
        p = np.clip(p * (.86, .92, .74), 0, 255).astype(int)
        out[name] = (np.where(a[:, :, 3] >= 128, np.asarray(q).astype(int) + 1, 0), [(0, 0, 0)] + [tuple(int(v) for v in c) for c in p])
    n = tile_noise(16)[:, :64] * .7 + tile_noise(8)[:, :64] * .6 + tile_noise(4)[:, :64] * .5
    yy, xx = np.mgrid[:64, :64]
    ripple = np.sin(2 * math.pi * (yy * 5 / 64 + .55 * np.sin(2 * math.pi * xx / 64))) * .42
    sand = np.clip(np.round(6 + n + ripple), 3, 9).astype(int)
    for _ in range(46):
        j, i = rng.randint(1, 62, 2)
        sand[i, j] = 3 if rng.rand() < .6 else 10
    out["vb_sand"] = (sand, [tuple(bytes.fromhex(c)) for c in (
        "6e5230 8a6a40 a68453 bf9c68 d3b27e e2c493 edd3a5 f4dfb6 f9e9c7 fcf1d8 fff8e8 ffffff ffffff ffffff ffffff ffffff").split()])
    return out


def rotor(n=16, size=128):
    """The mill's four lattice sails, drawn turning: 16 frames make a quarter turn, after which they repeat."""
    pal = [tuple(bytes.fromhex(c)) for c in (
        "000000 2d1e10 4a3220 684a2e 86633f a27e54 bd9a6c d8c39c ece0c4 f8f1de fffdf4 c9b58c 8c8268 b0543c d07a58 ffffff").split()]
    c = (size - 1) / 2
    yy, xx = np.mgrid[:size, :size].astype(float)
    frames = []
    for f in range(n):
        img = np.zeros((size, size), int)
        for k in range(4):
            a = math.radians(-90 * f / n + 90 * k + 28)
            ux, uy = math.cos(a), math.sin(a)
            r = (xx - c) * ux + (yy - c) * uy
            s = -(xx - c) * uy + (yy - c) * ux
            cloth = (r > 15) & (r < 61) & (s > 1.5) & (s < 17)
            img = np.where(cloth, 9, img)
            img = np.where(cloth & (s > 12.5), 8, img)
            img = np.where(cloth & ((r - 15) % 9.2 < 1.7), 5, img)
            img = np.where(cloth & (np.abs(s - 9) < .9), 6, img)
            img = np.where(cloth & ((s > 15.3) | (r > 59.3) | (r < 16.7)), 4, img)
            img = np.where((r > 0) & (r < 62.5) & (np.abs(s) < 2.0), 3, img)
            img = np.where((r > 0) & (r < 62.5) & (s > -2.0) & (s < -.8), 5, img)
        rad = np.hypot(xx - c, yy - c)
        img = np.where(rad < 7.5, 4, img)
        img = np.where(rad < 5.8, 13, img)
        img = np.where((rad < 5.8) & (yy < c - 1), 14, img)
        img = np.where((rad >= 6.6) & (rad < 7.8), 1, img)
        frames.append(img)
    return frames, pal


def texels(img: np.ndarray) -> bytes:
    assert img.min() >= 0 and img.max() < 16
    return (img[:, ::2] | img[:, 1::2] << 4).astype("uint8").tobytes()


def pack():
    base = nsbtx.parse(PRESERVED.read_bytes())
    textures_out = list(base["textures"])
    palettes = list(base["palettes"])
    defs = []
    pal_names = {p["name"] for p in palettes}
    for t in textures_out:
        tn = t["name"]
        pn = tn if tn in pal_names else next((p["name"] for p in palettes if p["name"].startswith(tn[:10])), palettes[0]["name"])
        defs.append({
            "name": tn,
            "texture": tn,
            "palette": pn,
            "size": [t["w"], t["h"]],
            "repeat": [True, True],
            "polygon_attr": {
                "lights": 1,
                "cull": "none" if t["c0"] else "back",
                "fog": True,
            },
        })

    images, animations = textures()
    packed_anims = {}
    for name, (img, pal) in images.items():
        h, w = img.shape
        tex = dict(name=name, fmt=3, w=w, h=h, c0=int(name in CUTOUT), data=texels(img))
        textures_out.append(tex)
        if name in animations:
            ticks, frames = animations[name]
            seq = [dict(tex, name=f"{name}.{i}", data=texels(f)) for i, f in enumerate(frames)]
            blob = nsbtx.build(seq, [])
            decoded = nsbtx.parse(blob)["textures"]
            assert decoded[0]["data"] == tex["data"]
            assert len({d["data"] for d in decoded}) == len(frames)
            packed_anims[name] = (len(frames), ticks, blob)
        palettes.append({"name": name, "colors": [nsbtx.bgr555(c) for c in pal], "pltt4": 0})
        is_emissive = name in EMISSIVE
        defs.append({
            **({"alpha": 13} if name == "vb_shade" else {}),
            "name": name,
            "texture": name,
            "palette": name,
            "size": [w, h],
            "repeat": [True, True],
            "polygon_attr": {
                "lights": 0 if is_emissive else 1,
                "cull": "none" if (name in CUTOUT or is_emissive) else "back",
                "fog": not is_emissive,
            },
        })

    blob = nsbtx.build(textures_out, palettes)
    decoded = nsbtx.parse(blob)
    vram_total = sum(nsbtx.vram_usage(decoded))
    assert vram_total <= 160 * 1024, f"VRAM overflow: {vram_total} B > 163840 B"
    return blob, defs, packed_anims, vram_total
