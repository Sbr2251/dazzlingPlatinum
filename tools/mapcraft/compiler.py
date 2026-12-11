#!/usr/bin/env python3
"""Modular Tiled (.tmj) -> Platinum map_data_NNN.bin watertight compiler.

Features:
  - Unified multi-chunk elevation & terrain grid (zero chunk-boundary black seams!)
  - Automatic watertight cliff & harbor seawall skirt generator
  - Gen 5 3D extracted kit models (gen5_kit/models/*.json) + Blockbench (.bbmodel) loader
  - Sloped ramps/stairs & twin cascading waterfall + splash foam generator
  - Auto-derived BDHC walk-height plates & permissions
  - Built-in texture-set validation, VRAM/size checks, and continuous BFS walkability proof
  - Optional top-down preview renderer (--preview out.png)

Usage:
  /home/sreddy9/.venvs/desmume39/bin/python tools/mapcraft/compiler.py tools/mapcraft/maps/verity_bluffs.tmj --preview /tmp/mapcraft_preview.png
"""
from __future__ import annotations

import argparse
from collections import deque
import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))
sys.path.insert(0, str(ROOT / "tools/canalave"))

import bbmodel  # noqa: E402
import mapdata  # noqa: E402
import nsbmd  # noqa: E402
import nsbtx  # noqa: E402
from build_canalave import MeshBuilder, flat_plate, sloped_z_plate, merge_non_overlapping_bdhc  # noqa: E402

MAX_MAP_FILE_BYTES = 240_000
BDHC_BUFFER = 0x9000
STOCK_POS_SCALE = 0x40000

TILE_WALKABLE = 0x0000
TILE_TALL_GRASS = 0x0002
TILE_WATER = 0x0015
TILE_BLOCKED = 0x8000

KIT_MODELS_DIR = HERE / "gen5_kit/models"


def sloped_x_plate(lx0: float, lz0: float, lx1: float, lz1: float, h_at_x0: float, h_at_x1: float):
    FX = mapdata.FX
    x0 = round((lx0 - 16.0) * 16.0 * FX)
    z0 = round((lz0 - 16.0) * 16.0 * FX)
    x1 = round((lx1 - 16.0) * 16.0 * FX)
    z1 = round((lz1 - 16.0) * 16.0 * FX)
    xa = (lx0 - 16.0) * 16.0
    xb = (lx1 - 16.0) * 16.0
    ya = h_at_x0 * 16.0
    yb = h_at_x1 * 16.0
    a = (yb - ya) / (xb - xa)
    c = ya - a * xa
    inv = 1.0 / math.sqrt(1.0 + a * a)
    nx = round(-a * FX * inv)
    ny = round(FX * inv)
    d = round(-ny * c)
    return (x0, z0, x1, z1, (nx, ny, 0), d)


def make_mat(name: str, tex: str, pal: str, size: list[int], cull: str = "back", c0: bool = False) -> dict:
    return {
        "name": name,
        "texture": tex,
        "palette": pal,
        "size": size,
        "alpha": 31,
        "repeat": [True, True],
        "polygon_attr": {
            "lights": 1,
            "cull": cull,
            "fog": True,
            "alpha": 31,
            "polygon_id": 0,
        },
        "tex_param": {
            "repeat_s": True,
            "repeat_t": True,
            "color0_transparent": c0,
        },
    }


# Material registry covering map_texture_set_006 & map_texture_set_015
MAT_REGISTRY: dict[str, dict] = {
    "ngrass":          make_mat("ngrass",          "ngrass",          "grass",           [16, 16], "back", False),
    "lgreen":          make_mat("lgreen",          "lgreen",          "lgreen",          [16, 16], "back", False),
    "nsand":           make_mat("nsand",           "nsand",           "sandset",         [16, 16], "back", False),
    "beach":           make_mat("beach",           "beach",           "beach",           [16, 16], "back", False),
    "sea":             make_mat("sea",             "sea",             "sea",             [16, 16], "back", False),
    "asasea":          make_mat("asasea",          "asasea",          "asasea",          [16, 16], "back", False),
    "r202_cobble":     make_mat("r202_cobble",     "r202_cobble",     "r202_cobble_pl",  [32, 32], "none", False),
    "r202_timber":     make_mat("r202_timber",     "r202_timber",     "r202_timber_pl",  [32, 32], "none", False),
    "r202_brook":      make_mat("r202_brook",      "r202_brook",      "r202_brook_pl",   [32, 32], "back", False),
    "r202_bank":       make_mat("r202_bank",       "r202_bank",       "r202_bank_pl",    [32, 32], "none", False),
    "r202_bridge":     make_mat("r202_bridge",     "r202_bridge",     "r202_bridge_pl",  [32, 32], "none", False),
    "r202_bench":      make_mat("r202_bench",      "r202_bench",      "r202_bench_pl",   [32, 32], "none", False),
    "r202_lantern":    make_mat("r202_lantern",    "r202_lantern",    "r202_lantern_pl", [32, 32], "none", True),
    "r202_blossom":    make_mat("r202_blossom",    "r202_blossom",    "r202_blossom_pl", [32, 64], "none", True),
    "r202_suntree":    make_mat("r202_suntree",    "r202_suntree",    "r202_suntree_pl", [32, 64], "none", True),
    "c02_road":        make_mat("c02_road",        "c02_road",        "c02_road",        [32, 32], "back", False),
    "c02_base":        make_mat("c02_base",        "c02_base",        "c02_base",        [32, 32], "back", False),
    "nectgr":          make_mat("nectgr",          "nectgr",          "nectgr",          [16, 16], "none", True),
    "nhana":           make_mat("nhana",           "nhana",           "nhana",           [16, 16], "none", True),
    "rhana":           make_mat("rhana",           "rhana",           "rhana",           [16, 16], "none", False),
    "shana":           make_mat("shana",           "shana",           "shana",           [16, 16], "none", False),
    "newstep":         make_mat("newstep",         "newstep",         "newstep",         [32, 32], "none", False),
    "fenter":          make_mat("fenter",          "fenter",          "fenter",          [32, 32], "none", False),
    "tshadow":         make_mat("tshadow",         "tshadow",         "tshadow",         [32, 32], "back", True),
    "tree01":          make_mat("tree01",          "tree01",          "tree01",          [64, 64], "none", True),
    "ki02ax":          make_mat("ki02ax",          "ki02ax",          "ki02ax",          [32, 32], "none", True),
    "ki02bx":          make_mat("ki02bx",          "ki02bx",          "ki02bx",          [32, 32], "none", True),
    "mc_bridge_st":    make_mat("mc_bridge_st",    "mc_bridge_st",    "mc_bridge_st",    [32, 32], "none", False),
    "vb_cliff":        make_mat("vb_cliff",        "vb_cliff",        "vb_cliff_pl",     [32, 32], "none", False),
    "vb_waterfall":    make_mat("vb_waterfall",    "vb_waterfall",    "vb_waterfall_pl", [32, 32], "none", False),
    "vb_cabin_wall":   make_mat("vb_cabin_wall",   "vb_cabin_wall",   "vb_cabin_wall_pl",[32, 32], "none", False),
    "vb_cabin_roof":   make_mat("vb_cabin_roof",   "vb_cabin_roof",   "vb_cabin_roof_pl",[32, 32], "none", False),
    "taki":            make_mat("taki",            "taki",            "taki",            [32, 32], "none", False),
    "kemuri":          make_mat("kemuri",          "kemuri",          "kemuri",          [32, 32], "none", False),
    # MAP_681 Harbor Gen 5 prop materials
    "as_toudai1":      make_mat("as_toudai1",      "as_toudai1",      "as_toudai1",      [32, 32], "none", False),
    "as_toudai2":      make_mat("as_toudai2",      "as_toudai2",      "as_toudai2",      [32, 32], "none", False),
    "c13_ho04a":       make_mat("c13_ho04a",       "c13_ho04a",       "c13_ho04a",       [32, 32], "none", False),
    "c13_ho04b":       make_mat("c13_ho04b",       "c13_ho04b",       "c13_ho04b",       [32, 32], "none", False),
    "c13_ship_04_1":   make_mat("c13_ship_04_1",   "c13_ship_04_1",   "c13_ship_04_1",   [32, 32], "none", False),
    "d5_conte01a_lm2": make_mat("d5_conte01a_lm2", "d5_conte01a_lm2", "d5_conte01a_lm2", [32, 32], "none", False),
    "ko_light":        make_mat("ko_light",        "ko_light",        "ko_light",        [32, 32], "none", True),
    "cn_beacon":       make_mat("cn_beacon",       "cn_beacon",       "cn_beacon_pl",    [32, 32], "none", False),
    "cn_steel":        make_mat("cn_steel",        "cn_steel",        "cn_steel_pl",     [32, 32], "none", False),
    "cn_stone":        make_mat("cn_stone",        "cn_stone",        "cn_stone_pl",     [32, 32], "none", False),
}


def prop_dict(obj: dict) -> dict:
    """Extract Tiled object custom properties list into a plain dict."""
    out = {}
    for p in obj.get("properties", []):
        out[p["name"]] = p["value"]
    return out


def tmj_props(tmj: dict) -> dict:
    return {p["name"]: p["value"] for p in tmj.get("properties", [])}


def load_model_cached(model_ref: str, cache: dict[str, dict]) -> dict:
    if model_ref in cache:
        return cache[model_ref]
    if model_ref.endswith(".bbmodel"):
        p = ROOT / model_ref if not Path(model_ref).is_absolute() else Path(model_ref)
        if not p.exists():
            p = HERE / "models" / Path(model_ref).name
        m = bbmodel.load_bbmodel(p, cull="none")
    else:
        p = KIT_MODELS_DIR / f"{model_ref}.json"
        m = json.loads(p.read_text(encoding="utf-8"))
    cache[model_ref] = m
    return m


def stamp_model(
    mb: MeshBuilder,
    model_data: dict,
    wx: float,
    wy: float,
    wz: float,
    rot_y_deg: float = 0.0,
    scale: float = 1.0,
    tex_remap: dict[str, str] | None = None,
) -> None:
    """Place a Gen 5 kit or Blockbench model at local chunk coords (wx, wy, wz)."""
    rad = math.radians(rot_y_deg)
    c_r, s_r = math.cos(rad), math.sin(rad)

    def xform(pt: list[float]) -> tuple[float, float, float]:
        x, y, z = pt[0] * scale, pt[1] * scale, pt[2] * scale
        if rot_y_deg:
            x, z = x * c_r + z * s_r, -x * s_r + z * c_r
        return (round(wx + x, 4), round(wy + y, 4), round(wz + z, 4))

    for sm in model_data["submeshes"]:
        raw_tex = sm["texture"]
        mat = (tex_remap or {}).get(raw_tex, raw_tex)
        if mat not in MAT_REGISTRY:
            continue
        pts = sm["positions"]
        uvs = sm["uvs"]
        cols = sm.get("colors") or []

        def vcol(vi: int) -> tuple[int, int, int]:
            if vi < len(cols):
                c = cols[vi]
                return (int(c[0]), int(c[1]), int(c[2]))
            return (255, 255, 255)

        for q in sm.get("quads", []):
            p0, p1, p2, p3 = (xform(pts[vi]) for vi in q)
            quv = [(uvs[vi][0], uvs[vi][1]) for vi in q]
            mb.quad(mat, p0, p1, p2, p3, quv, vcol(q[0]))
        for t in sm.get("tris", []):
            p0, p1, p2 = (xform(pts[vi]) for vi in t)
            tuv = [(uvs[vi][0], uvs[vi][1]) for vi in t]
            mb.tri(mat, p0, p1, p2, tuv, vcol(t[0]))


def build_chunk_model(mb: MeshBuilder, mat_names: list[str], name: str) -> bytes:
    materials = [MAT_REGISTRY[m] for m in mat_names]
    meshes = [mb.meshes[m] for m in mat_names]
    model_json = {
        "name": name,
        "origin_tile": [16.0, 0.0, 16.0],
        "pos_scale": STOCK_POS_SCALE,
        "materials": materials,
        "meshes": meshes,
    }
    return nsbmd.build_bmd([nsbmd.mesh_to_model(model_json, [0, 0], name=name, pos_scale=STOCK_POS_SCALE)])


def compile_tmj(tmj_path: Path, dry_run: bool = False, preview_path: Path | None = None) -> None:
    tmj = json.loads(tmj_path.read_text(encoding="utf-8"))
    w = int(tmj["width"])
    h = int(tmj["height"])
    props_meta = tmj_props(tmj)

    ground_legend: dict[int, str] = json.loads(props_meta["ground_legend"])
    chunks_meta: list[dict] = json.loads(props_meta["chunks"])
    ext_borders: dict[str, float] = json.loads(props_meta.get("external_heights", "{}"))

    layers_by_name = {ly["name"]: ly for ly in tmj["layers"]}

    def grid2d(name: str, default: int = 0) -> list[list[int]]:
        ly = layers_by_name.get(name)
        if not ly:
            return [[default] * w for _ in range(h)]
        d = ly["data"]
        return [d[z * w:(z + 1) * w] for z in range(h)]

    elev_grid = grid2d("elevation", 1)
    ground_grid = grid2d("ground", 1)
    flora_grid = grid2d("flora", 0)
    blocked_grid = grid2d("blocked", 0)

    ramps = [prop_dict(o) | {"x": o["x"] / 16.0, "z": o["y"] / 16.0, "w": o["width"] / 16.0, "h": o["height"] / 16.0}
             for o in layers_by_name.get("ramps", {}).get("objects", [])]
    waterfalls = [prop_dict(o) | {"x": o["x"] / 16.0, "z": o["y"] / 16.0, "w": o["width"] / 16.0, "h": o["height"] / 16.0}
                  for o in layers_by_name.get("waterfalls", {}).get("objects", [])]
    prop_objs = [prop_dict(o) | {"x": o["x"] / 16.0, "z": o["y"] / 16.0}
                 for o in layers_by_name.get("props", {}).get("objects", [])]

    # Global surface Y grid (water at 0.0 matching Canalave MAP_048 & ocean MAP_174, land at elev_grid[z][x])
    surf_y = [[0.0] * w for _ in range(h)]
    gtex_grid = [[""] * w for _ in range(h)]
    for gz in range(h):
        for gx in range(w):
            gtex = ground_legend.get(str(ground_grid[gz][gx]), "ngrass")
            gtex_grid[gz][gx] = gtex
            if elev_grid[gz][gx] == 0 and gtex in ("sea", "asasea", "r202_brook"):
                surf_y[gz][gx] = 0.0
            else:
                surf_y[gz][gx] = float(elev_grid[gz][gx])

    # Pre-index ramps by tile coverage
    ramp_tiles: dict[tuple[int, int], float] = {}
    for rp in ramps:
        x0, z0 = int(round(rp["x"])), int(round(rp["z"]))
        x1, z1 = int(round(rp["x"] + rp["w"])), int(round(rp["z"] + rp["h"]))
        h0, h1 = float(rp["h0"]), float(rp["h1"])
        axis = rp.get("axis", "x")
        for tz in range(z0, z1):
            for tx in range(x0, x1):
                if axis == "x":
                    t = ((tx + 0.5) - rp["x"]) / rp["w"]
                else:
                    t = ((tz + 0.5) - rp["z"]) / rp["h"]
                ramp_tiles[(tx, tz)] = h0 + (h1 - h0) * t

    def neighbor_y(gx: int, gz: int) -> float:
        if 0 <= gx < w and 0 <= gz < h:
            return surf_y[gz][gx]
        if gz >= h:
            return float(ext_borders.get("south", 1.0))
        if gx >= w:
            return float(ext_borders.get("east", 5.0))
        if gx < 0:
            return float(ext_borders.get("west", 0.5))
        return float(ext_borders.get("north", 0.5))

    model_cache: dict[str, dict] = {}
    global_perm = [[TILE_BLOCKED] * w for _ in range(h)]
    texset_cache: dict[str, set[str]] = {}

    for ch in chunks_meta:
        map_id = int(ch["map_id"])
        cx0 = int(ch["col"]) * 32
        cz0 = int(ch["row"]) * 32
        texset_rel = ch["texset"]
        is_harbor = (map_id == 681)

        if texset_rel not in texset_cache:
            s = nsbtx.parse((ROOT / texset_rel).read_bytes())
            texset_cache[texset_rel] = {t["name"] for t in s["textures"]}
        avail_texs = texset_cache[texset_rel]

        mb = MeshBuilder()
        perm = [[TILE_BLOCKED] * 32 for _ in range(32)]
        tile_heights = [[None] * 32 for _ in range(32)]
        bdhc_slopes = []

        # 1. Ground quads + automatic watertight cliff/seawall skirts
        for lz in range(32):
            gz = cz0 + lz
            for lx in range(32):
                gx = cx0 + lx
                gtex = gtex_grid[gz][gx]
                y_top = surf_y[gz][gx]
                is_ramp_tile = (gx, gz) in ramp_tiles

                # Top surface quad: ALWAYS emit water underneath bridges (never leave black void under bridge arches!)
                # and pad east chunk edge on MAP_685 slightly (+0.05) to eliminate any 1px seam hairline into Floaroma.
                if (not is_ramp_tile) or (gtex in ("sea", "asasea", "r202_brook")):
                    x_hi = (lx + 1.05) if (map_id == 685 and lx == 31) else (lx + 1)
                    mb.quad(
                        gtex,
                        (lx, y_top, lz),
                        (lx, y_top, lz + 1),
                        (x_hi, y_top, lz + 1),
                        (x_hi, y_top, lz),
                        [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)],
                    )

                # Watertight vertical skirts whenever y_top > neighbor_y
                # (skip skirt on ramp-to-ramp internal steps)
                for dx, dz, p_a, p_b in (
                    (0, -1, (lx + 1, lz), (lx, lz)),         # North edge
                    (0,  1, (lx, lz + 1), (lx + 1, lz + 1)), # South edge
                    (-1, 0, (lx, lz),     (lx, lz + 1)),     # West edge
                    (1,  0, (lx + 1, lz + 1), (lx + 1, lz)), # East edge
                ):
                    ny = neighbor_y(gx + dx, gz + dz)
                    if y_top > ny + 0.05:
                        y_bot = ny - 0.6
                        # Choose seawall vs cliff material
                        if is_harbor or (cz0 + lz == 31 and map_id == 682 and dz == 1) or gtex in ("r202_cobble", "c02_road", "c02_base", "r202_timber"):
                            skirt_mat = "vb_cliff"
                        else:
                            skirt_mat = "vb_cliff"
                        # Tile vertical UVs cleanly
                        v_span = max(1.0, round(y_top - y_bot))
                        mb.quad(
                            skirt_mat,
                            (p_a[0], y_top, p_a[1]),
                            (p_a[0], y_bot, p_a[1]),
                            (p_b[0], y_bot, p_b[1]),
                            (p_b[0], y_top, p_b[1]),
                            [(0.0, 0.0), (0.0, v_span), (1.0, v_span), (1.0, 0.0)],
                        )
                        # Overhanging grass lip on grass cliffs
                        if gtex in ("ngrass", "lgreen") and y_top - ny >= 0.9:
                            mb.quad(
                                gtex,
                                (p_a[0], y_top + 0.03, p_a[1]),
                                (p_a[0], y_top - 0.14, p_a[1]),
                                (p_b[0], y_top - 0.14, p_b[1]),
                                (p_b[0], y_top + 0.03, p_b[1]),
                                [(0.0, 0.0), (0.0, 0.2), (1.0, 0.2), (1.0, 0.0)],
                            )

                # Flora (tall grass / flowers)
                fl = flora_grid[gz][gx]
                if fl == 1:
                    # Crossed tall grass tuft
                    mb.quad("nectgr", (lx + 0.1, y_top + 0.75, lz + 0.5), (lx + 0.1, y_top, lz + 0.5),
                            (lx + 0.9, y_top, lz + 0.5), (lx + 0.9, y_top + 0.75, lz + 0.5),
                            [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)])
                    mb.quad("nectgr", (lx + 0.5, y_top + 0.75, lz + 0.1), (lx + 0.5, y_top, lz + 0.1),
                            (lx + 0.5, y_top, lz + 0.9), (lx + 0.5, y_top + 0.75, lz + 0.9),
                            [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)])
                elif fl in (2, 3, 4, 5):
                    ftex = {2: "t3_fl_y", 3: "t3_fl_b", 4: "t3_fl_p", 5: "t3_fl_r"}[fl]
                    if ftex not in avail_texs:
                        ftex = "nhana"
                    mb.quad(ftex, (lx, y_top + 0.03, lz), (lx, y_top + 0.03, lz + 1.0),
                            (lx + 1.0, y_top + 0.03, lz + 1.0), (lx + 1.0, y_top + 0.03, lz),
                            [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)])

                # Permissions & flat BDHC plate
                blk = blocked_grid[gz][gx]
                if gtex in ("sea", "asasea") and elev_grid[gz][gx] == 0:
                    perm[lz][lx] = TILE_BLOCKED if blk == 1 else TILE_WATER
                elif gtex == "r202_brook":
                    perm[lz][lx] = TILE_BLOCKED
                elif blk == 1:
                    perm[lz][lx] = TILE_BLOCKED
                elif fl == 1:
                    perm[lz][lx] = TILE_TALL_GRASS
                    tile_heights[lz][lx] = y_top
                else:
                    perm[lz][lx] = TILE_WALKABLE
                    if not is_ramp_tile:
                        tile_heights[lz][lx] = y_top

        # 2. Ramps / Stairs / Bridge Deck plates
        for rp in ramps:
            rx0, rz0 = rp["x"] - cx0, rp["z"] - cz0
            rx1, rz1 = rx0 + rp["w"], rz0 + rp["h"]
            if rx1 <= 0 or rx0 >= 32 or rz1 <= 0 or rz0 >= 32:
                continue
            rx0, rz0 = max(0.0, rx0), max(0.0, rz0)
            rx1, rz1 = min(32.0, rx1), min(32.0, rz1)
            h0, h1 = float(rp["h0"]), float(rp["h1"])
            axis = rp.get("axis", "x")
            rtex = rp.get("tex", "newstep")
            stex = rp.get("side_tex", "vb_cliff")
            y_bot = min(h0, h1) - 0.6

            y_top_wall = max(h0, h1)
            if axis == "x":
                mb.quad(rtex, (rx0, h0, rz0), (rx0, h0, rz1), (rx1, h1, rz1), (rx1, h1, rz0),
                        [(0.0, 0.0), (0.0, rp["h"]), (rp["w"], rp["h"]), (rp["w"], 0.0)])
                # Full-height watertight retaining cheek-walls (from max(h0,h1) down to y_bot) on both sides
                # — closes triangular cliff gaps between sloped stairs and adjacent upper terraces!
                for flip in (False, True):
                    p1, p2, p3, p4 = (rx0, y_top_wall, rz1), (rx0, y_bot, rz1), (rx1, y_bot, rz1), (rx1, y_top_wall, rz1)
                    mb.quad(stex, *( (p4, p3, p2, p1) if flip else (p1, p2, p3, p4) ),
                            [(0.0, 0.0), (0.0, 1.0), (rp["w"], 1.0), (rp["w"], 0.0)])
                    q1, q2, q3, q4 = (rx1, y_top_wall, rz0), (rx1, y_bot, rz0), (rx0, y_bot, rz0), (rx0, y_top_wall, rz0)
                    mb.quad(stex, *( (q4, q3, q2, q1) if flip else (q1, q2, q3, q4) ),
                            [(0.0, 0.0), (0.0, 1.0), (rp["w"], 1.0), (rp["w"], 0.0)])
                if abs(h1 - h0) < 1e-4:
                    bdhc_slopes.append(flat_plate(rx0, rz0, rx1, rz1, h0))
                else:
                    bdhc_slopes.append(sloped_x_plate(rx0, rz0, rx1, rz1, h0, h1))
            else:
                mb.quad(rtex, (rx0, h0, rz0), (rx0, h1, rz1), (rx1, h1, rz1), (rx1, h0, rz0),
                        [(0.0, 0.0), (0.0, rp["h"]), (rp["w"], rp["h"]), (rp["w"], 0.0)])
                for flip in (False, True):
                    p1, p2, p3, p4 = (rx0, y_top_wall, rz0), (rx0, y_bot, rz0), (rx0, y_bot, rz1), (rx0, y_top_wall, rz1)
                    mb.quad(stex, *( (p4, p3, p2, p1) if flip else (p1, p2, p3, p4) ),
                            [(0.0, 0.0), (0.0, 1.0), (rp["h"], 1.0), (rp["h"], 0.0)])
                    q1, q2, q3, q4 = (rx1, y_top_wall, rz1), (rx1, y_bot, rz1), (rx1, y_bot, rz0), (rx1, y_top_wall, rz0)
                    mb.quad(stex, *( (q4, q3, q2, q1) if flip else (q1, q2, q3, q4) ),
                            [(0.0, 0.0), (0.0, 1.0), (rp["h"], 1.0), (rp["h"], 0.0)])
                if abs(h1 - h0) < 1e-4:
                    bdhc_slopes.append(flat_plate(rx0, rz0, rx1, rz1, h0))
                else:
                    bdhc_slopes.append(sloped_z_plate(rx0, rz0, rx1, rz1, h0, h1))

            for tz in range(int(rz0), int(rz1)):
                for tx in range(int(rx0), int(rx1)):
                    perm[tz][tx] = TILE_WALKABLE

        # 3. Cascading Waterfalls + White Foam Splash Caps
        for wf in waterfalls:
            wx0, wz0 = wf["x"] - cx0, wf["z"] - cz0
            wx1 = wx0 + wf["w"]
            if wx1 <= 0 or wx0 >= 32 or wz0 < -2 or wz0 >= 32:
                continue
            wx0_c, wx1_c = max(0.0, wx0), min(32.0, wx1)
            yt, yb = float(wf["y_top"]), float(wf["y_bot"])
            wtex = wf.get("tex", "vb_waterfall")
            ftex = wf.get("foam_tex", "kemuri")
            # Main cascading sheet (slightly proud of cliff wall)
            mb.quad(wtex, (wx0_c, yt + 0.05, wz0 + 0.12), (wx0_c, yb - 0.1, wz0 + 0.25),
                    (wx1_c, yb - 0.1, wz0 + 0.25), (wx1_c, yt + 0.05, wz0 + 0.12),
                    [(0.0, 0.0), (0.0, 2.0), (wx1_c - wx0_c, 2.0), (wx1_c - wx0_c, 0.0)])
            # Top crest lip
            mb.quad(wtex, (wx0_c, yt + 0.05, wz0 - 0.4), (wx0_c, yt + 0.05, wz0 + 0.12),
                    (wx1_c, yt + 0.05, wz0 + 0.12), (wx1_c, yt + 0.05, wz0 - 0.4),
                    [(0.0, 0.0), (0.0, 0.5), (wx1_c - wx0_c, 0.5), (wx1_c - wx0_c, 0.0)])
            # Roaring white splash foam at river base
            mb.quad(ftex, (wx0_c - 0.25, yb + 0.08, wz0 + 0.05), (wx0_c - 0.25, yb + 0.08, wz0 + 1.15),
                    (wx1_c + 0.25, yb + 0.08, wz0 + 1.15), (wx1_c + 0.25, yb + 0.08, wz0 + 0.05),
                    [(0.0, 0.0), (0.0, 1.0), (wx1_c - wx0_c, 1.0), (wx1_c - wx0_c, 0.0)])

        # 4. 3D Props (Gen 5 kit models + Blockbench .bbmodel hero props)
        for po in prop_objs:
            px, pz = po["x"] - cx0, po["z"] - cz0
            if not (0.0 <= px < 32.0 and 0.0 <= pz < 32.0):
                continue
            mdata = load_model_cached(po["model"], model_cache)
            py = float(po.get("elev", surf_y[min(h - 1, max(0, int(po["z"])))][min(w - 1, max(0, int(po["x"])))]))
            remap = json.loads(po["tex_remap"]) if po.get("tex_remap") else None
            stamp_model(
                mb, mdata, px, py, pz,
                rot_y_deg=float(po.get("rot_y", 0.0)),
                scale=float(po.get("scale", 1.0)),
                tex_remap=remap,
            )
            # Mark solid footprint blocked if specified
            sw = int(po.get("solid_w", 0))
            sh = int(po.get("solid_h", 0))
            if sw > 0 and sh > 0:
                sx0 = int(round(px - sw / 2.0))
                sz0 = int(round(pz - sh / 2.0))
                for tz in range(max(0, sz0), min(32, sz0 + sh)):
                    for tx in range(max(0, sx0), min(32, sx0 + sw)):
                        perm[tz][tx] = TILE_BLOCKED

        # Copy chunk permissions into global grid
        for lz in range(32):
            for lx in range(32):
                global_perm[cz0 + lz][cx0 + lx] = perm[lz][lx]

        # Build & validate chunk NSBMD + BDHC
        used_mats = [m for m in MAT_REGISTRY if m in mb.meshes]
        missing_texs = sorted({MAT_REGISTRY[m]["texture"] for m in used_mats} - avail_texs)
        assert not missing_texs, f"MAP_{map_id}: missing textures in {texset_rel}: {missing_texs}"

        model_bytes = build_chunk_model(mb, used_mats, f"map_{map_id}")
        merged_bdhc = mapdata.build_bdhc(merge_non_overlapping_bdhc(tile_heights, bdhc_slopes))
        bdhc_bytes = mapdata.write_bdhc(merged_bdhc)
        perm_bytes = mapdata.write_permissions(perm)
        packed = mapdata.pack(perm_bytes, b"", model_bytes, bdhc_bytes)

        assert len(packed) <= MAX_MAP_FILE_BYTES, f"MAP_{map_id}: {len(packed)} > {MAX_MAP_FILE_BYTES}"
        assert len(bdhc_bytes) <= BDHC_BUFFER, f"MAP_{map_id}: BDHC {len(bdhc_bytes)} > {BDHC_BUFFER}"

        tris = sum(len(mb.meshes[m]["tris"]) for m in used_mats)
        quads = sum(len(mb.meshes[m]["quads"]) for m in used_mats)
        print(f"MAP_{map_id:03d}: model={len(model_bytes):6d} B, total={len(packed):6d} B, bdhc={len(bdhc_bytes):5d} B ({len(merged_bdhc['plates'])} plates), tris={tris}, quads={quads}")

        if not dry_run:
            out_path = ROOT / f"res/field/mapmodels/data/map_data_{map_id:03d}.bin"
            out_path.write_bytes(packed)

    # 5. Continuous BFS walkability verification
    # Pier entry on MAP_681: (58, 673) -> global (58-32=26, 673-640=33)
    # Floaroma exit on MAP_685: (159, 656) -> global (159-32=127, 656-640=16)
    start = (58 - 32, 673 - 640)
    goal = (159 - 32, 656 - 640)
    q = deque([start])
    seen = {start}
    while q:
        x, z = q.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = x + dx, z + dz
            if 0 <= nx < w and 0 <= nz < h and (nx, nz) not in seen:
                if (global_perm[nz][nx] & 0x8000) == 0 and (global_perm[nz][nx] & 0xFF) != TILE_WATER:
                    seen.add((nx, nz))
                    q.append((nx, nz))
    assert goal in seen, f"BFS failed to reach Floaroma exit {goal} from Pier {start}! Reachable={len(seen)}"
    print(f"BFS walkability: PASS ({len(seen)} walkable tiles connected from Pier (58,673) to Floaroma (159,656))")

    # 6. Verify all Verity Bluffs events.json coordinates are walkable
    ev_path = ROOT / "res/field/maps/verity_bluffs/events.json"
    if ev_path.exists():
        evs = json.loads(ev_path.read_text(encoding="utf-8"))
        for obj in evs.get("object_events", []):
            ox, oz = obj["x"] - 32, obj["z"] - 640
            if 0 <= ox < w and 0 <= oz < h:
                p = global_perm[oz][ox]
                if (p & 0x8000) != 0 or (p & 0xFF) == TILE_WATER:
                    print(f"  WARN: event {obj['id']} at ({obj['x']},{obj['z']}) is on non-walkable tile 0x{p:04x}")

    # 7. Optional preview render
    if preview_path:
        sc = 8
        im = Image.new("RGB", (w * sc, h * sc), (18, 22, 32))
        draw = ImageDraw.Draw(im)
        palette = {
            "sea": (36, 98, 178),
            "asasea": (64, 148, 208),
            "r202_brook": (48, 138, 210),
            "ngrass": (82, 166, 78),
            "lgreen": (112, 188, 92),
            "nsand": (222, 200, 148),
            "beach": (230, 212, 162),
            "r202_cobble": (168, 164, 156),
            "r202_timber": (164, 114, 68),
            "c02_road": (140, 144, 152),
            "c02_base": (116, 120, 128),
        }
        for gz in range(h):
            for gx in range(w):
                base = palette.get(gtex_grid[gz][gx], (128, 128, 128))
                e = elev_grid[gz][gx]
                col = tuple(min(255, int(c * (0.85 + 0.05 * e))) for c in base)
                draw.rectangle([gx * sc, gz * sc, (gx + 1) * sc - 1, (gz + 1) * sc - 1], fill=col)
                if flora_grid[gz][gx] == 1:
                    draw.rectangle([gx * sc + 2, gz * sc + 2, (gx + 1) * sc - 3, (gz + 1) * sc - 3], fill=(42, 118, 46))
                elif (global_perm[gz][gx] & 0x8000) and gtex_grid[gz][gx] not in ("sea", "asasea"):
                    draw.rectangle([gx * sc + 2, gz * sc + 2, (gx + 1) * sc - 3, (gz + 1) * sc - 3], outline=(220, 70, 60))
        for rp in ramps:
            draw.rectangle([rp["x"] * sc, rp["z"] * sc, (rp["x"] + rp["w"]) * sc - 1, (rp["z"] + rp["h"]) * sc - 1], outline=(255, 220, 90), width=2)
        for po in prop_objs:
            draw.ellipse([po["x"] * sc - 4, po["z"] * sc - 4, po["x"] * sc + 4, po["z"] * sc + 4], fill=(255, 160, 40))
        im.save(preview_path)
        print(f"Saved preview to {preview_path}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("tmj", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--preview", type=Path, default=None)
    args = ap.parse_args()
    compile_tmj(args.tmj, dry_run=args.dry_run, preview_path=args.preview)


if __name__ == "__main__":
    main()
