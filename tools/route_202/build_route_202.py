#!/usr/bin/env python3
"""Build Route 202: Blossom Brook Pilgrim Trail (res/field/mapmodels/data/map_data_014.bin).

Seeds cleanly from git `51dd1fdb2b:res/field/mapmodels/data/map_data_014.bin` (chunk (5, 25):
world x=160..191, z=800..831; local lx=0..31, lz=0..31).

Features:
  - Sunken Blossom Brook (lz=10..12, y=-0.75) with stone retaining banks and side-pool.
  - Arched Wooden Footbridge (lx=13..16, lz=10..12) with smooth sloped BDHC deck
    (y=0.0 -> +0.15 -> 0.0), timber pilings, railings, and 4 corner lantern posts.
  - Multi-species Iridium Tree Canopy: pink cherry-blossom trees (r202_blossom) and
    sunlit golden-green trees (r202_suntree) in NW Blossom Grove, Brook Banks, and
    Jubilife North Approach, keeping southern border (lz=28..31) lush green.
  - One winding dirt trail (tools/route_202/r202_trail.py) from the Sandgem entrance
    through the catching lesson grass, around the left side past Tristan and the
    Wayside Rest Bench, across the Footbridge and out to Jubilife. Cobble appears
    only as short thresholds at the two bridge mouths.
  - Five scalloped encounter meadows, flower clearings, and a quiet approach to Jubilife.
  - Preserves the North/South seam permissions, events and trainer sightlines.

Usage:
  /home/sreddy9/.venvs/desmume39/bin/python tools/route_202/build_route_202.py
  /home/sreddy9/.venvs/desmume39/bin/python tools/route_202/build_route_202.py --dry-run
"""
from __future__ import annotations

import argparse
from collections import deque
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))
sys.path.insert(0, str(ROOT / "tools/canalave"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import mapdata  # noqa: E402
import nsbmd  # noqa: E402
from build_canalave import MeshBuilder, flat_plate, sloped_z_plate, merge_non_overlapping_bdhc  # noqa: E402
from blossom_brook import add_brook, brook_materials  # noqa: E402
from meadow import add_meadow, shape_grass  # noqa: E402
from r202_trail import (  # noqa: E402
    add_route_trail,
    build_trail_tiles,
    strip_stock_trail_meshes,
)

BASE_REV = "51dd1fdb2b"
CHUNK_ID = "014"
ORIGIN = (5, 25)
OX, OZ = ORIGIN[0] * 32, ORIGIN[1] * 32  # 160, 800
MAX_MAP_FILE_BYTES = 240_000
BDHC_BUFFER = 0x9000
STOCK_POS_SCALE = 0x40000

EVENTS_PATH = ROOT / "res/field/maps/route_202/events.json"

TILE_WALKABLE = 0x0000
TILE_TALL_GRASS = 0x0002
TILE_BLOCKED = 0x8000
TILE_LEDGE_SOUTH = 0x803B

# Sunken brook water tiles (local coords):
#   - Side-pool: lx=9..12, lz=11..12 (blocked water; (8,11) stays walkable grassy bank)
#   - Under-bridge channel: lx=13..16, lz=10..12 (water at y=-0.75 underneath walkable bridge deck)
#   - East brook channel: lx=17..20, lz=10..12 (blocked water)
POOL_TILES = {(lx, lz) for lx in range(9, 13) for lz in range(11, 13)}
UNDER_BRIDGE_TILES = {(lx, lz) for lx in range(13, 17) for lz in range(10, 13)}
EAST_BROOK_TILES = {(lx, lz) for lx in range(17, 21) for lz in range(10, 13)}
ALL_WATER_TILES = POOL_TILES | UNDER_BRIDGE_TILES | EAST_BROOK_TILES

# Stock tree centers (local (lx_center, lz_center)) to swap to r202_blossom / r202_suntree
BLOSSOM_TREE_CENTERS = {
    # NW Blossom Grove (lx=0..7, lz=4..9)
    (1.0, 4.6), (1.0, 6.6), (1.0, 8.6),
    # Brook Banks (lz=9..13)
    (1.0, 10.6), (3.0, 12.6), (7.0, 10.6),
    # Jubilife North Approach (lz=0..3)
    (1.0, 0.6), (9.0, 0.6), (19.0, 2.6), (21.0, 0.6),
}
SUNTREE_CENTERS = {
    # Brook Banks
    (1.0, 12.6), (5.0, 12.6), (20.0, 11.6),
    # Jubilife North Approach
    (1.0, 2.6), (7.0, 0.6), (9.0, 2.6), (19.0, 0.6), (21.0, 2.6),
}
# Trees overlapping the bridge/brook channel to remove cleanly
REMOVED_TREE_CENTERS = {
    (14.0, 9.6), (14.0, 11.6), (20.0, 9.6),
    # Replace the first row on the near bank and the tree overlapping the wayside lamp.
    (18.0, 13.6), (20.0, 13.6), (18.0, 15.6),
}


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------

def make_r202_materials() -> list[dict]:
    def lit(name: str, size: list[int], cull: str = "back", c0: bool = False) -> dict:
        return {
            "name": name,
            "texture": name,
            "palette": f"{name}_pl",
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

    def emissive(name: str, size: list[int]) -> dict:
        return {
            "name": name,
            "texture": name,
            "palette": f"{name}_pl",
            "size": size,
            "alpha": 31,
            "repeat": [True, True],
            "polygon_attr": {
                "lights": 0,
                "cull": "none",
                "fog": False,
                "alpha": 31,
                "polygon_id": 0,
            },
            "tex_param": {
                "repeat_s": True,
                "repeat_t": True,
                "color0_transparent": False,
            },
        }

    return [
        lit("r202_blossom", [32, 64], cull="none", c0=True),
        lit("r202_suntree", [32, 64], cull="none", c0=True),
        lit("r202_cobble",  [32, 32], cull="none", c0=False),
        lit("r202_bridge",  [32, 32], cull="none", c0=False),
        lit("r202_timber",  [32, 32], cull="back", c0=False),
        lit("r202_bench",   [32, 32], cull="back", c0=False),
        emissive("r202_lantern", [32, 32]),
        lit("r202_petals",  [32, 32], cull="back", c0=True),
    ]


# ---------------------------------------------------------------------------
# Stock Mesh Filtering
# ---------------------------------------------------------------------------

def _quad_center_local(pos: list, q: list[int]) -> tuple[float, float]:
    pts = [pos[i] for i in q]
    cx = sum(p[0] for p in pts) / 4.0 - OX
    cz = sum(p[2] for p in pts) / 4.0 - OZ
    return (round(cx, 1), round(cz, 1))


def filter_stock_mesh_014(stock_mesh: dict) -> tuple[dict, list[tuple[str, float, float]]]:
    """Remove stock quads that intersect the carved brook/bridge and extract swapped tree centers."""
    swapped_trees: list[tuple[str, float, float]] = []
    new_meshes = []

    for me in stock_mesh["meshes"]:
        mat = me["material"]
        pos = me["positions"]
        uv = me["uvs"]

        if mat in ("s_snow02_lm1", "s_snow03_lm1"):
            # Isolated white winter decals on the entrance lawn and west bend.
            continue
        if mat in ("tree01_lm41", "tree04_2_lm1"):
            kept_quads = []
            # Each tree is 4 consecutive quads (q0..q3)
            for qi in range(0, len(me["quads"]), 4):
                group = me["quads"][qi:qi + 4]
                if len(group) < 4:
                    kept_quads.extend(group)
                    continue
                cx, cz = _quad_center_local(pos, group[0])
                # Match against nearest center within 0.25 tiles
                matched_blossom = any(abs(cx - bx) < 0.25 and abs(cz - bz) < 0.25 for bx, bz in BLOSSOM_TREE_CENTERS)
                matched_sun = any(abs(cx - sx) < 0.25 and abs(cz - sz) < 0.25 for sx, sz in SUNTREE_CENTERS)
                matched_rem = any(abs(cx - rx) < 0.25 and abs(cz - rz) < 0.25 for rx, rz in REMOVED_TREE_CENTERS)
                if matched_blossom:
                    swapped_trees.append(("r202_blossom", cx, cz))
                elif matched_sun:
                    swapped_trees.append(("r202_suntree", cx, cz))
                elif matched_rem:
                    pass  # removed cleanly for bridge/brook
                else:
                    kept_quads.extend(group)
            me2 = dict(me)
            me2["quads"] = kept_quads
            if me2["tris"] or me2["quads"]:
                new_meshes.append(me2)

        elif mat in ("conttree_b_lm12", "conttree_t_lm12"):
            # Remove central divider connected trees at lx=15..19, lz=8.8..13.0
            kept_quads = []
            for q in me["quads"]:
                pts = [pos[i] for i in q]
                cx = sum(p[0] for p in pts) / 4.0 - OX
                cz = sum(p[2] for p in pts) / 4.0 - OZ
                if 14.5 <= cx <= 19.5 and 8.5 <= cz <= 13.2:
                    continue
                kept_quads.append(q)
            me2 = dict(me)
            me2["quads"] = kept_quads
            if me2["tris"] or me2["quads"]:
                new_meshes.append(me2)

        elif mat == "tshadow_lm5":
            kept_quads = []
            for q in me["quads"]:
                pts = [pos[i] for i in q]
                xs = [p[0] - OX for p in pts]
                zs = [p[2] - OZ for p in pts]
                if max(xs) > 9.0 and min(xs) < 20.5 and max(zs) > 10.0 and min(zs) < 13.0:
                    continue
                kept_quads.append(q)
            me2 = dict(me)
            me2["quads"] = kept_quads
            if me2["tris"] or me2["quads"]:
                new_meshes.append(me2)

        elif mat == "allpeak_lm29":
            # Remove stock south-ledge faces on (9..13, 10..11) where we place stone bank
            kept_quads = []
            for q in me["quads"]:
                pts = [pos[i] for i in q]
                xs = [p[0] - OX for p in pts]
                zs = [p[2] - OZ for p in pts]
                if max(xs) > 9.0 and min(xs) < 13.1 and max(zs) > 10.0 and min(zs) < 11.1:
                    continue
                kept_quads.append(q)
            me2 = dict(me)
            me2["quads"] = kept_quads
            if me2["tris"] or me2["quads"]:
                new_meshes.append(me2)

        elif mat == "ngrass_lm32":
            # Remove grass quads inside ALL_WATER_TILES; clip quad spanning lx=12..13, lz=8..12
            kept_quads = []
            extra_pos = list(pos)
            extra_uv = list(uv)
            extra_nrm = list(me.get("normals") or [])
            extra_col = list(me.get("colors") or [])
            for q in me["quads"]:
                pts = [pos[i] for i in q]
                xs = [p[0] - OX for p in pts]
                zs = [p[2] - OZ for p in pts]
                x0, x1 = min(xs), max(xs)
                z0, z1 = min(zs), max(zs)
                if max(xs) > 9.0 and min(xs) < 20.5 and max(zs) > 10.0 and min(zs) < 13.0:
                    if z0 < 10.0 < z1:
                        # Clip north portion (z0..10.0) so lz=8..9 stays lush green!
                        base_i = len(extra_pos)
                        wx0, wx1 = OX + x0, OX + x1
                        wz0, wz1 = OZ + z0, OZ + 10.0
                        extra_pos.extend([
                            [wx0, 0.0, wz0], [wx0, 0.0, wz1],
                            [wx1, 0.0, wz1], [wx1, 0.0, wz0],
                        ])
                        extra_uv.extend([
                            [0.0, 0.0], [0.0, 10.0 - z0],
                            [x1 - x0, 10.0 - z0], [x1 - x0, 0.0],
                        ])
                        if extra_nrm:
                            extra_nrm.extend([[0.0, 1.0, 0.0]] * 4)
                        if extra_col:
                            extra_col.extend([[1.0, 1.0, 1.0]] * 4)
                        kept_quads.append([base_i, base_i + 1, base_i + 2, base_i + 3])
                    continue
                kept_quads.append(q)
            me2 = dict(me)
            me2["positions"] = extra_pos
            me2["uvs"] = extra_uv
            if extra_nrm:
                me2["normals"] = extra_nrm
            if extra_col:
                me2["colors"] = extra_col
            me2["quads"] = kept_quads
            if me2["tris"] or me2["quads"]:
                new_meshes.append(me2)
        else:
            new_meshes.append(me)

    out = dict(stock_mesh)
    out["meshes"] = new_meshes
    return out, swapped_trees


# ---------------------------------------------------------------------------
# 3D Geometry Builders
# ---------------------------------------------------------------------------

def add_iridium_tree(mb: MeshBuilder, mat: str, lx_c: float, lz_c: float) -> None:
    """Gen 5 Iridium 32x64 tree card pitched toward the field camera."""
    cx = OX + lx_c
    cz = OZ + lz_c
    w_half = 1.15
    # Retained tree beds and the brook mound already have ground.
    mb.quad(
        mat,
        (cx - w_half, 0.04, cz + 0.80), (cx + w_half, 0.04, cz + 0.80),
        (cx + w_half, 2.58, cz - 0.55), (cx - w_half, 2.58, cz - 0.55),
        [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)],
    )


def add_bank_shrubs(mb: MeshBuilder) -> None:
    """Keep the blocked near bank legible without masking the eastern channel.

    The upper-left of the tree atlas holds the rounded middle crown. Plant it
    low in two staggered rows, leaving room for the lamp on the left.
    """
    for x, z, radius in (
        (9.43, 10.52, .48), (11.61, 10.51, .56), (12.43, 10.55, .43),
        (17.62, 13.68, .56), (18.57, 13.50, .50), (19.40, 13.78, .63), (20.42, 13.61, .56),
        (17.94, 14.57, .73), (19.01, 14.43, .58), (20.11, 14.56, .79),
        (17.69, 15.40, .59), (18.55, 15.70, .72), (18.55, 16.53, .52),
    ):
        cx, cz = OX + x, OZ + z
        # Seat the bright crown on a slightly wider, darker skirt from the
        # lower right of the same atlas; keep it low enough to see the water.
        mb.quad("tree01_lm41",
                (cx - radius, .01, cz + .78 * radius), (cx + radius, .01, cz + .78 * radius),
                (cx + radius, .65 * radius, cz - .49 * radius), (cx - radius, .65 * radius, cz - .49 * radius),
                [(11/32, 1), (1, 1), (1, 14/32), (11/32, 14/32)])
        mb.quad("tree01_lm41",
                (cx - radius, .12 * radius, cz + .51 * radius), (cx + radius, .12 * radius, cz + .51 * radius),
                (cx + radius, radius, cz - .75 * radius), (cx - radius, radius, cz - .75 * radius),
                [(0, 15/32), (17/32, 15/32), (17/32, 0), (0, 0)])


def add_lantern_post(mb: MeshBuilder, wx: float, wz: float, y_base: float = 0.0) -> None:
    """Warm wooden lantern post with glowing amber r202_lantern housing."""
    mb.box("r202_timber", wx - 0.10, y_base, wz - 0.10, wx + 0.10, y_base + 1.45, wz + 0.10, uv_scale=0.5)
    mb.box("r202_timber", wx - 0.16, y_base + 1.45, wz - 0.16, wx + 0.16, y_base + 1.54, wz + 0.16, uv_scale=1.0)
    mb.box("r202_lantern", wx - 0.14, y_base + 1.54, wz - 0.14, wx + 0.14, y_base + 1.92, wz + 0.14,
           uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 236, 175))
    mb.box("r202_timber", wx - 0.20, y_base + 1.92, wz - 0.20, wx + 0.20, y_base + 2.00, wz + 0.20, uv_scale=1.0)
    mb.pyramid("r202_timber", wx, y_base + 2.00, wz, 0.18, 0.18, 0.18)


def add_wooden_bench(mb: MeshBuilder, wx0: float, wz0: float) -> None:
    """3D wooden wayside rest bench at (lx=11..12, lz=15), facing south."""
    x0, x1 = wx0 + 0.15, wx0 + 1.85
    z0, z1 = wz0 + 0.20, wz0 + 0.82
    # Legs
    for lx in (x0 + 0.10, x1 - 0.22):
        mb.box("r202_timber", lx, 0.0, z0 + 0.04, lx + 0.12, 0.34, z1 - 0.04, uv_scale=0.5)
    # Seat & backrest (warm cedar timber planks)
    mb.box("r202_timber", x0, 0.34, z0 + 0.02, x1, 0.46, z1, uv_scale=0.5)
    mb.box("r202_timber", x0, 0.46, z0, x1, 0.86, z0 + 0.14, uv_scale=0.5)
    # Armrests
    for lx in (x0, x1 - 0.12):
        mb.box("r202_timber", lx, 0.46, z0 + 0.14, lx + 0.12, 0.62, z1 - 0.04, uv_scale=0.5)


# ---------------------------------------------------------------------------
# Build, Pack & Verification
# ---------------------------------------------------------------------------

def git_stock_chunk() -> bytes:
    return subprocess.check_output(
        ["git", "show", f"{BASE_REV}:res/field/mapmodels/data/map_data_{CHUNK_ID}.bin"],
        cwd=str(ROOT),
    )


def build_route_202() -> tuple[bytes, list[list[int]], list[list[int]], dict]:
    raw_stock = git_stock_chunk()
    u = mapdata.unpack(raw_stock)
    stock_perms = mapdata.read_permissions(u["permissions"])
    perms = [list(row) for row in stock_perms]

    def set_p(lx: int, lz: int, val: int) -> None:
        assert 0 <= lx < 32 and 0 <= lz < 32
        perms[lz][lx] = val

    # 1. Permissions updates:
    #    - Sunken brook side-pool & east channel: blocked water (0x8000)
    for lx, lz in POOL_TILES | EAST_BROOK_TILES:
        set_p(lx, lz, TILE_BLOCKED)
    #    - Stone bank overlooking side-pool (9..12, 10): blocked (prevents ledge-into-water)
    for lx in range(9, 13):
        set_p(lx, 10, TILE_BLOCKED)
    #    - Footbridge deck (lx=13..16, lz=10..12) + north bridge mouth & removed-tree bank (lx=13..20, lz=9): walkable (0x0000)
    for lx, lz in UNDER_BRIDGE_TILES:
        set_p(lx, lz, TILE_WALKABLE)
    for lx in range(13, 21):
        set_p(lx, 9, TILE_WALKABLE)
    #    - Wayside Rest Bench (11..12, 15) & 2 Wayside Lanterns (10, 15), (17, 16): blocked
    set_p(11, 15, TILE_BLOCKED)
    set_p(12, 15, TILE_BLOCKED)
    set_p(10, 15, TILE_BLOCKED)
    set_p(17, 16, TILE_BLOCKED)

    # 2. Filter stock mesh & collect swapped trees
    bmd = nsbmd.parse_bmd(u["model"])
    stock_mesh = nsbmd.model_to_mesh(bmd["models"][0], list(ORIGIN))
    filtered_stock, swapped_trees = filter_stock_mesh_014(stock_mesh)
    shape_grass(filtered_stock, perms)

    # Every stock dirt path goes, dead ends included, so the new trail is the
    # only path on the route; the tiles they vacate get turf again below.
    trail_tiles = build_trail_tiles(perms)
    filtered_stock, trail_repair_tiles = strip_stock_trail_meshes(
        filtered_stock, (OX, OZ)
    )

    # 3. Populate Route 202 3D geometry
    mb = MeshBuilder()
    add_brook(mb, sys.modules[__name__])
    add_bank_shrubs(mb)

    # Dirt trail over the returfed stock paths. Cobble here means the two
    # short bridge thresholds and nothing else; the grey slabs are gone.
    add_route_trail(mb, perms, (OX, OZ), trail_repair_tiles)

    add_meadow(mb, perms, trail_tiles)

    # Wayside Rest Bench & 2 Wayside Lanterns
    add_wooden_bench(mb, float(OX + 11), float(OZ + 15))
    add_lantern_post(mb, OX + 10.5, OZ + 15.5, y_base=0.0)
    add_lantern_post(mb, OX + 17.5, OZ + 16.5, y_base=0.0)

    # Swapped Iridium multi-species canopy trees
    for mat, cx, cz in swapped_trees:
        add_iridium_tree(mb, mat, cx, cz)

    # 4. Merge materials & meshes
    stock_mat_names = {m["name"] for m in filtered_stock["materials"]}
    merged_mats = list(filtered_stock["materials"])
    for m in make_r202_materials() + brook_materials():
        if m["name"] in mb.meshes and m["name"] not in stock_mat_names:
            merged_mats.append(m)

    merged_meshes = list(filtered_stock["meshes"]) + list(mb.meshes.values())
    merged_doc = {
        "name": f"map_data_{CHUNK_ID}",
        "origin_tile": list(ORIGIN),
        "materials": merged_mats,
        "meshes": merged_meshes,
    }
    model = nsbmd.mesh_to_model(merged_doc, ORIGIN, name=f"map_data_{CHUNK_ID}", pos_scale=STOCK_POS_SCALE)
    bmd_bytes = nsbmd.build_bmd([model])

    # 5. Build BDHC with smooth arched footbridge plates (1.0 -> 1.15 -> 1.0)
    bdhc_grid: list[list[float | None]] = [[1.0] * 32 for _ in range(32)]
    for lx in range(13, 17):
        bdhc_grid[10][lx] = None
        bdhc_grid[11][lx] = 1.15
        bdhc_grid[12][lx] = None
    slopes = [
        sloped_z_plate(13.0, 10.0, 17.0, 11.0, 1.0, 1.15),
        sloped_z_plate(13.0, 12.0, 17.0, 13.0, 1.15, 1.0),
    ]
    plates = merge_non_overlapping_bdhc(bdhc_grid, slopes)
    bdhc_bytes = mapdata.write_bdhc(mapdata.build_bdhc(plates))
    assert len(bdhc_bytes) <= BDHC_BUFFER

    perm_bytes = mapdata.write_permissions(perms)
    packed = mapdata.pack(perm_bytes, u["props"], bmd_bytes, bdhc_bytes)
    assert len(packed) <= MAX_MAP_FILE_BYTES

    # 6. Round-trip verification
    u_rt = mapdata.unpack(packed)
    assert u_rt["props"] == u["props"]
    assert u_rt["permissions"] == perm_bytes
    bmd_rt = nsbmd.parse_bmd(u_rt["model"])
    st_rt = nsbmd.model_stats(bmd_rt["models"][0])
    bdhc_rt = mapdata.read_bdhc(u_rt["bdhc"])
    assert abs(mapdata.height_at(bdhc_rt, *mapdata.tile_centre(14, 11), current=16 * mapdata.FX) / mapdata.FX - 18.4) < 0.05
    assert abs(mapdata.height_at(bdhc_rt, *mapdata.tile_centre(14, 0), current=16 * mapdata.FX) / mapdata.FX - 16.0) < 0.01
    assert abs(mapdata.height_at(bdhc_rt, *mapdata.tile_centre(22, 31), current=16 * mapdata.FX) / mapdata.FX - 16.0) < 0.01

    stats = {
        "stock_bytes": len(raw_stock),
        "new_bytes": len(packed),
        "model_bytes": len(bmd_bytes),
        "bdhc_bytes": len(bdhc_bytes),
        "total_polys": st_rt["polygons"],
        "triangles": st_rt["triangles"],
        "quads": st_rt["quads"],
        "materials": len(bmd_rt["models"][0]["materials"]),
        "swapped_trees": len(swapped_trees),
    }
    return packed, perms, stock_perms, stats


def verify_walkability_and_events(perms: list[list[int]], stock_perms: list[list[int]]) -> None:
    # 1. North seam (lz=0..2) and South seam (lz=29..31) exact stock preservation
    for lz in (0, 1, 2, 29, 30, 31):
        assert perms[lz] == stock_perms[lz], f"Seam row lz={lz} modified!"

    # 2. Every south ledge lands on a walkable tile
    for lz in range(31):
        for lx in range(32):
            if perms[lz][lx] == TILE_LEDGE_SOUTH:
                assert (perms[lz + 1][lx] & 0x8000) == 0, f"Ledge ({lx},{lz}) lands on blocked!"

    # 3. Validate all events.json objects & coord_events
    events = json.loads(EVENTS_PATH.read_text())
    for o in events["object_events"]:
        lx, lz = o["x"] - OX, o["z"] - OZ
        assert 0 <= lx < 32 and 0 <= lz < 32
        assert (perms[lz][lx] & 0x8000) == 0, f"Object {o['id']} at ({lx},{lz}) is BLOCKED!"
        # Both remaining trainers face south. Keep the entire sightline walkable.
        if o.get("trainer_type") == "TRAINER_TYPE_NORMAL":
            sr = o["trainer"]["sight_range"]
            for dz in range(1, sr + 1):
                assert (perms[lz + dz][lx] & 0x8000) == 0, f"Trainer {o['id']} sightline blocked at ({lx},{lz+dz})!"

    # Catching tutorial trigger (lx=20, lz=25..29)
    for lz in range(25, 30):
        assert (perms[lz][20] & 0x8000) == 0, f"Tutorial trigger blocked at (20,{lz})"

    # 4. BFS reachability from South exit (22, 31)
    start = (22, 31)
    seen = {start}
    q = deque([start])
    while q:
        x, z = q.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = x + dx, z + dz
            if not (0 <= nx < 32 and 0 <= nz < 32):
                continue
            v = perms[nz][nx]
            if (v & 0x8000) == 0 and (nx, nz) not in seen:
                seen.add((nx, nz))
                q.append((nx, nz))
            elif dz == 1 and v == TILE_LEDGE_SOUTH and nz + 1 < 32 and (perms[nz + 1][nx] & 0x8000) == 0:
                if (nx, nz + 1) not in seen:
                    seen.add((nx, nz + 1))
                    q.append((nx, nz + 1))

    for o in events["object_events"]:
        pt = (o["x"] - OX, o["z"] - OZ)
        assert pt in seen, f"Event {o['id']} at {pt} unreachable!"
    for name, pt in [("NorthGate", (14, 0)), ("Bridge", (14, 11)), ("PoolBank", (8, 11)), ("BenchApproach", (11, 16))]:
        assert pt in seen, f"Landmark {name} at {pt} unreachable!"

    print(f"  [PASS] Route 202 walkability: seams intact, {len(events['object_events'])} events + {len(seen)} walkable tiles reachable.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Route 202 Blossom Brook Pilgrim Trail.")
    ap.add_argument("--dry-run", action="store_true", help="Verify without writing map_data_014.bin")
    args = ap.parse_args()

    packed, perms, stock_perms, st = build_route_202()
    verify_walkability_and_events(perms, stock_perms)

    out_path = ROOT / f"res/field/mapmodels/data/map_data_{CHUNK_ID}.bin"
    if not args.dry_run:
        out_path.write_bytes(packed)
        tag = "WROTE"
    else:
        tag = "CHECK"

    print(
        f"  [{tag}] map_data_{CHUNK_ID}.bin: {st['stock_bytes']}B -> {st['new_bytes']}B "
        f"(model={st['model_bytes']}B, bdhc={st['bdhc_bytes']}B, "
        f"polys={st['total_polys']} [{st['triangles']}t/{st['quads']}q], "
        f"mats={st['materials']}, swapped_trees={st['swapped_trees']})"
    )


if __name__ == "__main__":
    main()
