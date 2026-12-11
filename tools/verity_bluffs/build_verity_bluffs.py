#!/usr/bin/env python3
"""Build Verity Bluffs (Canalave North -> Floaroma West, 4 chunks) + Canalave Pier Seam.

Chunks built / updated:
  - res/field/mapmodels/data/map_data_681.bin  (Canalave Bay North Pier seam: (1, 21), x=32..63, z=672..703)
  - res/field/mapmodels/data/map_data_682.bin  (Zone 1 Sea-Stairs & Overlook: (1, 20), x=32..63, z=640..671)
  - res/field/mapmodels/data/map_data_683.bin  (Zone 2 Waterfall Gorge & Bridge: (2, 20), x=64..95, z=640..671)
  - res/field/mapmodels/data/map_data_684.bin  (Zone 3 Autumn-Blossom & Healer Cabin: (3, 20), x=96..127, z=640..671)
  - res/field/mapmodels/data/map_data_685.bin  (Zone 4 Floaroma Meadow Gate: (4, 20), x=128..159, z=640..671)

Usage:
  /home/sreddy9/.venvs/desmume39/bin/python tools/verity_bluffs/build_verity_bluffs.py
  /home/sreddy9/.venvs/desmume39/bin/python tools/verity_bluffs/build_verity_bluffs.py --dry-run
"""
from __future__ import annotations

import argparse
from collections import deque
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))
sys.path.insert(0, str(ROOT / "tools/canalave"))

import mapdata  # noqa: E402
import nsbmd  # noqa: E402
from build_canalave import MeshBuilder, flat_plate, sloped_z_plate, merge_non_overlapping_bdhc  # noqa: E402

BASE_REV = "1f7a8cc00c"
MAX_MAP_FILE_BYTES = 240_000
BDHC_BUFFER = 0x9000
STOCK_POS_SCALE = 0x40000

TILE_WALKABLE = 0x0000
TILE_TALL_GRASS = 0x0002
TILE_BLOCKED = 0x8000
TILE_WATER = 0x8010
TILE_LEDGE_SOUTH = 0x803B


def sloped_x_plate(lx0: float, lz0: float, lx1: float, lz1: float, h_at_x0: float, h_at_x1: float):
    """Sloped BDHC plate linear in X from h_at_x0 (at lx0) to h_at_x1 (at lx1)."""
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


def git_bytes(rev: str, rel: str) -> bytes:
    return subprocess.run(
        ["git", "-C", ROOT, "show", f"{rev}:{rel}"],
        check=True,
        capture_output=True,
    ).stdout


# ---------------------------------------------------------------------------
# Materials for Verity Bluffs (uses map_texture_set_006.nsbtx)
# ---------------------------------------------------------------------------

def make_vb_materials() -> list[dict]:
    def mat(name: str, tex: str, pal: str, size: list[int], cull: str = "back", c0: bool = False, lights: int = 1, fog: bool = True) -> dict:
        return {
            "name": name,
            "texture": tex,
            "palette": pal,
            "size": size,
            "alpha": 31,
            "repeat": [True, True],
            "polygon_attr": {
                "lights": lights,
                "cull": cull,
                "fog": fog,
                "alpha": 31,
                "polygon_id": 0,
            },
            "tex_param": {
                "repeat_s": True,
                "repeat_t": True,
                "color0_transparent": c0,
            },
        }

    return [
        mat("ngrass",        "ngrass",        "grass",           [16, 16], cull="back", c0=False),
        mat("lgreen",        "lgreen",        "lgreen",          [16, 16], cull="back", c0=False),
        mat("nsand",         "nsand",         "sandset",         [16, 16], cull="back", c0=False),
        mat("nhana",         "nhana",         "nhana",           [16, 16], cull="back", c0=True),
        mat("rhana",         "rhana",         "rhana",           [16, 16], cull="back", c0=False),
        mat("shana",         "shana",         "shana",           [16, 16], cull="back", c0=False),
        mat("nectgr",        "nectgr",        "nectgr",          [16, 16], cull="none", c0=True),
        mat("newstep",       "newstep",       "newstep",         [32, 32], cull="none", c0=False),
        mat("fenter",        "fenter",        "fenter",          [32, 32], cull="none", c0=False),
        mat("sea",           "sea",           "sea",             [16, 16], cull="back", c0=False),
        mat("tree01",        "tree01",        "tree01",          [64, 64], cull="none", c0=True),
        mat("tshadow",       "tshadow",       "tshadow",         [32, 32], cull="back", c0=True),
        mat("r202_blossom",  "r202_blossom",  "r202_blossom_pl", [32, 64], cull="none", c0=True),
        mat("r202_suntree",  "r202_suntree",  "r202_suntree_pl", [32, 64], cull="none", c0=True),
        mat("r202_brook",    "r202_brook",    "r202_brook_pl",   [32, 32], cull="back", c0=False),
        mat("r202_bank",     "r202_bank",     "r202_bank_pl",    [32, 32], cull="none", c0=False),
        mat("r202_cobble",   "r202_cobble",   "r202_cobble_pl",  [32, 32], cull="none", c0=False),
        mat("r202_bridge",   "r202_bridge",   "r202_bridge_pl",  [32, 32], cull="none", c0=False),
        mat("r202_timber",   "r202_timber",   "r202_timber_pl",  [32, 32], cull="none", c0=False),
        mat("r202_bench",    "r202_bench",    "r202_bench_pl",   [32, 32], cull="none", c0=False),
        mat("r202_lantern",  "r202_lantern",  "r202_lantern_pl", [32, 32], cull="none", c0=False, lights=0, fog=False),
        mat("r202_petals",   "r202_petals",   "r202_petals_pl",  [32, 32], cull="back", c0=True),
        mat("vb_waterfall",  "vb_waterfall",  "vb_waterfall_pl", [32, 32], cull="none", c0=False, lights=0, fog=False),
        mat("vb_cliff",      "vb_cliff",      "vb_cliff_pl",     [32, 32], cull="none", c0=False),
        mat("vb_cabin_wall", "vb_cabin_wall", "vb_cabin_wall_pl",[32, 32], cull="none", c0=False),
        mat("vb_cabin_roof", "vb_cabin_roof", "vb_cabin_roof_pl",[32, 32], cull="none", c0=False),
    ]


# ---------------------------------------------------------------------------
# Reusable 3D Prop / Terrain Helpers
# ---------------------------------------------------------------------------

def add_tree(mb: MeshBuilder, mat: str, cx: float, y: float, cz: float, w: float = 1.9, h: float = 3.2) -> None:
    """Crossed billboard tree + subtle ground shadow."""
    hw = w * 0.5
    # Ground shadow
    mb.quad("tshadow",
            (cx - 0.85, y + 0.015, cz - 0.85), (cx - 0.85, y + 0.015, cz + 0.85),
            (cx + 0.85, y + 0.015, cz + 0.85), (cx + 0.85, y + 0.015, cz - 0.85),
            [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)])
    # Front-facing tilted billboard (catches sunlight)
    mb.quad(mat,
            (cx - hw, y, cz + 0.15), (cx + hw, y, cz + 0.15),
            (cx + hw, y + h, cz - 0.15), (cx - hw, y + h, cz - 0.15),
            [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)])
    # Cross plane
    mb.quad(mat,
            (cx, y, cz - hw), (cx, y, cz + hw),
            (cx, y + h, cz + hw), (cx, y + h, cz - hw),
            [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)])


def add_tall_grass_tuft(mb: MeshBuilder, wx: float, y: float, wz: float) -> None:
    """Lush Gen 5 BW2 crossed tall grass tuft on a tile."""
    cx, cz = wx + 0.5, wz + 0.5
    for dz in (-0.22, 0.22):
        mb.quad("nectgr",
                (cx - 0.50, y, cz + dz), (cx + 0.50, y, cz + dz),
                (cx + 0.50, y + 0.72, cz + dz - 0.08), (cx - 0.50, y + 0.72, cz + dz - 0.08),
                [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)])
    # Subtle lush ground base for interlocking Gen 5 tall-grass density
    mb.quad("nectgr",
            (wx, y + 0.02, wz), (wx, y + 0.02, wz + 1.0),
            (wx + 1.0, y + 0.02, wz + 1.0), (wx + 1.0, y + 0.02, wz),
            [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)])


def add_lantern_post(mb: MeshBuilder, x: float, y: float, z: float, height: float = 1.6) -> None:
    """Warm timber lantern post with emissive glowing amber lantern."""
    mb.box("r202_timber", x - 0.10, y, z - 0.10, x + 0.10, y + height - 0.35, z + 0.10, uv_scale=0.5)
    l0 = y + height - 0.35
    l1 = y + height
    mb.box("r202_lantern", x - 0.18, l0, z - 0.18, x + 0.18, l1, z + 0.18,
           uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 245, 200))
    mb.box("r202_timber", x - 0.22, l1, z - 0.22, x + 0.22, l1 + 0.08, z + 0.22, uv_scale=0.5)


def add_rest_bench(mb: MeshBuilder, cx: float, y: float, cz: float) -> None:
    """3D warm cedar wayside rest bench facing East (+X)."""
    mb.box("r202_timber", cx - 0.30, y + 0.30, cz - 0.85, cx + 0.30, y + 0.45, cz + 0.85, uv_scale=0.5)
    mb.box("r202_timber", cx - 0.34, y + 0.45, cz - 0.85, cx - 0.20, y + 0.90, cz + 0.85, uv_scale=0.5)
    mb.box("r202_timber", cx - 0.25, y, cz - 0.75, cx + 0.25, y + 0.30, cz - 0.55, uv_scale=0.5)
    mb.box("r202_timber", cx - 0.25, y, cz + 0.55, cx + 0.25, y + 0.30, cz + 0.75, uv_scale=0.5)


def add_cliff_wall_z(mb: MeshBuilder, x0: float, x1: float, z: float, y_bot: float, y_top: float, face_south: bool = True) -> None:
    """Sunlit cliff wall running East-West with +0.15 tilt at bottom so it catches sunlight!"""
    dz = 0.15 if face_south else -0.15
    w = abs(x1 - x0)
    h = abs(y_top - y_bot)
    mb.quad("vb_cliff",
            (x0, y_bot, z + dz), (x1, y_bot, z + dz),
            (x1, y_top, z), (x0, y_top, z),
            [(0.0, h * 0.5), (w * 0.5, h * 0.5), (w * 0.5, 0.0), (0.0, 0.0)])


def add_cliff_wall_x(mb: MeshBuilder, x: float, z0: float, z1: float, y_bot: float, y_top: float, face_east: bool = True) -> None:
    """Sunlit cliff wall running North-South with 0.15 tilt at bottom."""
    dx = 0.15 if face_east else -0.15
    d = abs(z1 - z0)
    h = abs(y_top - y_bot)
    mb.quad("vb_cliff",
            (x + dx, y_bot, z0), (x + dx, y_bot, z1),
            (x, y_top, z1), (x, y_top, z0),
            [(0.0, h * 0.5), (d * 0.5, h * 0.5), (d * 0.5, 0.0), (0.0, 0.0)])


def add_stair_z(mb: MeshBuilder, x0: float, x1: float, z0: float, z1: float, y_at_z0: float, y_at_z1: float, steps: int = 8) -> None:
    """Crisp 3D stepped stone staircase running along Z."""
    w = x1 - x0
    dz = (z1 - z0) / steps
    dy = (y_at_z1 - y_at_z0) / steps
    for i in range(steps):
        za = z0 + i * dz
        zb = za + dz
        ya = y_at_z0 + i * dy
        yb = ya + dy
        y_top = max(ya, yb)
        # Tread
        mb.quad("newstep",
                (x0, y_top, za), (x0, y_top, zb), (x1, y_top, zb), (x1, y_top, za),
                [(0.0, 0.0), (0.0, 0.5), (w * 0.5, 0.5), (w * 0.5, 0.0)])
        # Riser (south-facing if climbing north, north-facing if climbing south)
        if dy > 0:
            # y_at_z1 > y_at_z0 -> riser faces north (z=za)
            mb.quad("newstep",
                    (x0, ya, za), (x1, ya, za), (x1, yb, za), (x0, yb, za),
                    [(0.0, 0.5), (w * 0.5, 0.5), (w * 0.5, 0.0), (0.0, 0.0)])
        else:
            # y_at_z0 > y_at_z1 -> riser faces south (z=zb)
            mb.quad("newstep",
                    (x0, yb, zb + 0.04), (x1, yb, zb + 0.04), (x1, ya, zb), (x0, ya, zb),
                    [(0.0, 0.5), (w * 0.5, 0.5), (w * 0.5, 0.0), (0.0, 0.0)])


def add_stair_x(mb: MeshBuilder, x0: float, x1: float, z0: float, z1: float, y_at_x0: float, y_at_x1: float, steps: int = 8) -> None:
    """Crisp 3D stepped stone staircase running along X."""
    d = z1 - z0
    dx = (x1 - x0) / steps
    dy = (y_at_x1 - y_at_x0) / steps
    for i in range(steps):
        xa = x0 + i * dx
        xb = xa + dx
        ya = y_at_x0 + i * dy
        yb = ya + dy
        y_top = max(ya, yb)
        mb.quad("newstep",
                (xa, y_top, z0), (xa, y_top, z1), (xb, y_top, z1), (xb, y_top, z0),
                [(0.0, 0.0), (0.0, d * 0.5), (0.5, d * 0.5), (0.5, 0.0)])
        if dy > 0:
            # Riser faces west (x=xa)
            mb.quad("newstep",
                    (xa - 0.04, ya, z0), (xa - 0.04, ya, z1), (xa, yb, z1), (xa, yb, z0),
                    [(0.0, 0.5), (d * 0.5, 0.5), (d * 0.5, 0.0), (0.0, 0.0)])
        else:
            mb.quad("newstep",
                    (xb + 0.04, yb, z0), (xb + 0.04, yb, z1), (xb, ya, z1), (xb, ya, z0),
                    [(0.0, 0.5), (d * 0.5, 0.5), (d * 0.5, 0.0), (0.0, 0.0)])


def add_ground_tile_grid(mb: MeshBuilder, ox: int, oz: int, h_grid: list[list[float]], mat_grid: list[list[str]]) -> None:
    """Emit ground quads (merged in 2x2 or 1x1 where uniform) with exact heights."""
    for lz in range(32):
        for lx in range(32):
            mat = mat_grid[lz][lx]
            if mat == "NONE":
                continue
            y = h_grid[lz][lx]
            wx, wz = ox + lx, oz + lz
            uv_s = 0.5 if mat in ("r202_cobble", "r202_bridge", "r202_brook", "r202_petals") else 1.0
            mb.quad(mat,
                    (wx, y, wz), (wx, y, wz + 1), (wx + 1, y, wz + 1), (wx + 1, y, wz),
                    [(0.0, 0.0), (0.0, uv_s), (uv_s, uv_s), (uv_s, 0.0)])


def fill_cliff_transitions(mb: MeshBuilder, ox: int, oz: int, h_grid: list[list[float]]) -> None:
    """Automatically seal every height drop between adjacent tiles with sunlit vb_cliff walls."""
    for lz in range(32):
        for lx in range(32):
            y = h_grid[lz][lx]
            wx, wz = ox + lx, oz + lz
            # Check south neighbor
            if lz + 1 < 32 and h_grid[lz + 1][lx] < y - 0.05:
                add_cliff_wall_z(mb, wx, wx + 1, wz + 1, h_grid[lz + 1][lx], y, face_south=True)
            # Check north neighbor
            if lz - 1 >= 0 and h_grid[lz - 1][lx] < y - 0.05:
                add_cliff_wall_z(mb, wx, wx + 1, wz, h_grid[lz - 1][lx], y, face_south=False)
            # Check east neighbor
            if lx + 1 < 32 and h_grid[lz][lx + 1] < y - 0.05:
                add_cliff_wall_x(mb, wx + 1, wz, wz + 1, h_grid[lz][lx + 1], y, face_east=True)
            # Check west neighbor
            if lx - 1 >= 0 and h_grid[lz][lx - 1] < y - 0.05:
                add_cliff_wall_x(mb, wx, wz, wz + 1, h_grid[lz][lx - 1], y, face_east=False)


# ---------------------------------------------------------------------------
# MAP_681: Canalave Bay North Timber Pier Seam
# ---------------------------------------------------------------------------

def build_map_681_pier() -> tuple[bytes, list[list[int]]]:
    raw = git_bytes(BASE_REV, "res/field/mapmodels/data/map_data_681.bin")
    u = mapdata.unpack(raw)
    perms = mapdata.read_permissions(u["permissions"])
    bmd = nsbmd.parse_bmd(u["model"])
    stock_mesh = nsbmd.model_to_mesh(bmd["models"][0], [1, 21])

    # Remove the 4-tile north bridge railing segment at wx=57..60.8, wz=690.28
    new_meshes = []
    for me in stock_mesh["meshes"]:
        if me["material"] == "cn_truss":
            kept_q = []
            pos = me["positions"]
            for q in me["quads"]:
                pts = [pos[i] for i in q]
                xs = [p[0] for p in pts]
                zs = [p[2] for p in pts]
                ys = [p[1] for p in pts]
                # North railing on bridge deck is at z ~ 690.28, y >= 1.6
                if all(abs(z - 690.28) < 0.15 for z in zs) and min(ys) >= 1.55 and max(xs) > 57.0:
                    continue
                kept_q.append(q)
            me2 = dict(me)
            me2["quads"] = kept_q
            if me2["tris"] or me2["quads"]:
                new_meshes.append(me2)
        else:
            new_meshes.append(me)

    mb = MeshBuilder()
    deck_y = 1.6
    # 1. Sloped Timber Pier Ramp: wx=57.0..61.0 (lx=25..28), wz=683.0..690.28 (lz=11..18.28)
    #    Rises from y=0.0 at wz=683.0 up to y=deck_y (1.6) at wz=690.28
    steps = 8
    z_start, z_end = 683.0, 690.28
    for i in range(steps):
        za = z_start + i * (z_end - z_start) / steps
        zb = z_start + (i + 1) * (z_end - z_start) / steps
        ya = deck_y * (i / steps)
        yb = deck_y * ((i + 1) / steps)
        mb.quad("cn_wood",
                (57.0, ya, za), (57.0, yb, zb), (61.0, yb, zb), (61.0, ya, za),
                [(0.0, 0.0), (0.0, 1.0), (2.0, 1.0), (2.0, 0.0)])
        # Side timber skirts
        mb.quad("cn_wood",
                (57.0, -0.55, za), (57.0, -0.55, zb), (57.0, yb, zb), (57.0, ya, za),
                [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)])
        mb.quad("cn_wood",
                (61.0, -0.55, zb), (61.0, -0.55, za), (61.0, ya, za), (61.0, yb, zb),
                [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)])
        # Railings
        mb.quad("cn_truss",
                (57.05, ya, za), (57.05, yb, zb), (57.05, yb + 0.72, zb), (57.05, ya + 0.72, za),
                [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)])
        mb.quad("cn_truss",
                (60.95, yb, zb), (60.95, ya, za), (60.95, ya + 0.72, za), (60.95, yb + 0.72, zb),
                [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)])

    # 2. Flat Timber Harbor Pier: wx=57.0..61.0 (lx=25..28), wz=672.0..683.0 (lz=0..11), y=0.0
    mb.box("cn_wood", 57.0, -0.55, 672.0, 61.0, 0.0, 683.0, uv_scale=0.5, faces="top,west,east")
    # Support pilings
    for pz in (673.5, 677.5, 681.5, 686.5):
        mb.box("cn_stone", 56.85, -0.6, pz - 0.35, 57.35, 0.25, pz + 0.35, uv_scale=0.5)
        mb.box("cn_stone", 60.65, -0.6, pz - 0.35, 61.15, 0.25, pz + 0.35, uv_scale=0.5)
    # Wooden railings along west & east edges of flat pier
    for side_x in (57.10, 60.90):
        mb.box("cn_wood", side_x - 0.10, 0.56, 672.0, side_x + 0.10, 0.70, 683.0, uv_scale=0.5)
        mb.box("cn_wood", side_x - 0.07, 0.18, 672.0, side_x + 0.07, 0.30, 683.0, uv_scale=0.5)
        for pz in range(672, 684, 2):
            mb.box("cn_wood", side_x - 0.10, 0.0, pz - 0.10, side_x + 0.10, 0.76, pz + 0.10, uv_scale=0.5)
    # 2 Harbor lamps on the pier
    for lz_lamp in (674.5, 680.5):
        mb.box("cn_steel", 57.1, 0.0, lz_lamp - 0.12, 57.3, 1.5, lz_lamp + 0.12, uv_scale=1.0)
        mb.box("cn_lamp", 57.02, 1.5, lz_lamp - 0.18, 57.38, 1.95, lz_lamp + 0.18,
               uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 245, 200))

    # Merge meshes
    merged_meshes = list(new_meshes)
    by_mat = {m["material"]: m for m in merged_meshes}
    for mname, me in mb.meshes.items():
        if mname in by_mat:
            dst = by_mat[mname]
            off = len(dst["positions"])
            dst["positions"].extend(me["positions"])
            dst["uvs"].extend(me["uvs"])
            if dst["colors"] is not None:
                dst["colors"].extend(me["colors"])
            if dst["normals"] is not None:
                dst["normals"].extend(me["normals"])
            dst["tris"].extend([[i + off for i in t] for t in me["tris"]])
            dst["quads"].extend([[i + off for i in q] for q in me["quads"]])
        else:
            merged_meshes.append(me)

    mesh_doc = {
        "name": "map_data_681",
        "origin_tile": [1, 21],
        "materials": stock_mesh["materials"],
        "meshes": merged_meshes,
    }
    model = nsbmd.mesh_to_model(mesh_doc, [1, 21], name="map_data_681", pos_scale=STOCK_POS_SCALE)
    bmd_bytes = nsbmd.build_bmd([model])

    # Update permissions: lx=25..28, lz=0..18 walkable
    for lz in range(0, 19):
        for lx in range(25, 29):
            perms[lz][lx] = TILE_WALKABLE

    # Rebuild BDHC cleanly for MAP_681
    hgrid: list[list[float | None]] = [[0.5 for _ in range(32)] for _ in range(32)]
    for lz in range(30, 32):
        for lx in range(17, 29):
            hgrid[lz][lx] = 1.0
    for lz in range(18, 22):
        for lx in range(4, 29):
            hgrid[lz][lx] = 1.0 + deck_y
    for lz in range(22, 30):
        for lx in range(26, 29):
            hgrid[lz][lx] = None
    for lz in range(22, 32):
        for lx in range(4, 7):
            hgrid[lz][lx] = None
    # New pier flat + ramp
    for lz in range(0, 11):
        for lx in range(25, 29):
            hgrid[lz][lx] = 1.0
    for lz in range(11, 18):
        for lx in range(25, 29):
            hgrid[lz][lx] = None

    slope_plates = [
        sloped_z_plate(26.0, 22.0, 29.0, 30.0, 1.0 + deck_y, 1.0),
        sloped_z_plate(4.0, 22.0, 7.0, 32.0, 1.0 + deck_y, 1.0),
        sloped_z_plate(25.0, 11.0, 29.0, 18.0, 1.0, 1.0 + deck_y),
    ]
    plates = merge_non_overlapping_bdhc(hgrid, slope_plates)
    bdhc_dict = mapdata.build_bdhc(plates)
    bdhc_bytes = mapdata.write_bdhc(bdhc_dict)
    assert len(bdhc_bytes) <= BDHC_BUFFER
    perm_bytes = mapdata.write_permissions(perms)
    packed = mapdata.pack(perm_bytes, u["props"], bmd_bytes, bdhc_bytes)
    assert len(packed) <= MAX_MAP_FILE_BYTES
    return packed, perms


# ---------------------------------------------------------------------------
# Zone 1 (MAP_682): Canalave North Sea-Stairs & Overlook ((1, 20), x=32..63)
# ---------------------------------------------------------------------------

def build_zone_1() -> tuple[bytes, list[list[int]]]:
    ox, oz = 32, 640
    mb = MeshBuilder()
    perms = [[TILE_BLOCKED for _ in range(32)] for _ in range(32)]
    h_grid = [[2.0 for _ in range(32)] for _ in range(32)]
    mat_grid = [["ngrass" for _ in range(32)] for _ in range(32)]
    bdhc_grid: list[list[float | None]] = [[3.0 for _ in range(32)] for _ in range(32)]

    # Western Ocean (lx=0..7, lz=0..31, y=-0.5 -> BDHC 0.5)
    for lz in range(32):
        for lx in range(8):
            h_grid[lz][lx] = -0.5
            mat_grid[lz][lx] = "sea"
            perms[lz][lx] = TILE_WATER
            bdhc_grid[lz][lx] = 0.5

    # Southern cove & low beach approach (lz=25..31, lx=8..31, y=0.0 -> BDHC 1.0)
    for lz in range(25, 32):
        for lx in range(8, 32):
            h_grid[lz][lx] = 0.0
            mat_grid[lz][lx] = "nsand" if lx < 16 else "ngrass"
            bdhc_grid[lz][lx] = 1.0

    # Mid-bluff terrace (lz=19..24, lx=8..31, y=1.0 -> BDHC 2.0)
    for lz in range(19, 25):
        for lx in range(8, 32):
            h_grid[lz][lx] = 1.0
            bdhc_grid[lz][lx] = 2.0

    # Pier arrival & cobblestone path up the stairs
    for lz in range(25, 32):
        for lx in range(25, 29):
            mat_grid[lz][lx] = "r202_cobble"
            perms[lz][lx] = TILE_WALKABLE
    # Stair 1: lx=25..28, lz=21..25 (y=0.0 -> 1.0)
    for lz in range(21, 25):
        for lx in range(25, 29):
            mat_grid[lz][lx] = "NONE"
            perms[lz][lx] = TILE_WALKABLE
            bdhc_grid[lz][lx] = None
    add_stair_z(mb, ox + 25, ox + 29, oz + 21, oz + 25, 1.0, 0.0, steps=8)
    add_cliff_wall_x(mb, ox + 25, oz + 21, oz + 25, 0.0, 1.0, face_east=False)
    add_cliff_wall_x(mb, ox + 29, oz + 21, oz + 25, 0.0, 1.0, face_east=True)

    # Mid-bluff walkable area + tall-grass meadow pocket (lx=16..24, lz=20..24)
    for lz in range(19, 24):
        for lx in range(15, 29):
            perms[lz][lx] = TILE_WALKABLE
    for lz in range(20, 24):
        for lx in range(16, 23):
            perms[lz][lx] = TILE_TALL_GRASS
            add_tall_grass_tuft(mb, ox + lx, 1.0, oz + lz)
    for lz in range(19, 21):
        for lx in range(25, 29):
            mat_grid[lz][lx] = "r202_cobble"

    # Stair 2: lx=25..28, lz=17..19 (y=1.0 -> 2.0)
    for lz in range(17, 19):
        for lx in range(25, 29):
            mat_grid[lz][lx] = "NONE"
            perms[lz][lx] = TILE_WALKABLE
            bdhc_grid[lz][lx] = None
    add_stair_z(mb, ox + 25, ox + 29, oz + 17, oz + 19, 2.0, 1.0, steps=6)
    add_cliff_wall_x(mb, ox + 25, oz + 17, oz + 19, 1.0, 2.0, face_east=False)
    add_cliff_wall_x(mb, ox + 29, oz + 17, oz + 19, 1.0, 2.0, face_east=True)

    # Upper coastal bluff walkable plateau + overlook (y=2.0 -> BDHC 3.0)
    for lz in range(10, 18):
        for lx in range(9, 32):
            perms[lz][lx] = TILE_WALKABLE
    for lz in range(14, 18):
        for lx in range(11, 32):
            mat_grid[lz][lx] = "r202_cobble"
    # Overlay delicate pink fallen petals on top of ngrass (never replacing ngrass!)
    for lz in range(12, 16):
        for lx in range(9, 12):
            wx, wz = ox + lx, oz + lz
            mb.quad("r202_petals",
                    (wx, 2.03, wz), (wx, 2.03, wz + 1.0),
                    (wx + 1.0, 2.03, wz + 1.0), (wx + 1.0, 2.03, wz),
                    [(0.0, 0.0), (0.0, 0.5), (0.5, 0.5), (0.5, 0.0)])

    # Overlook bench & lantern (block the bench tile itself (9,13)..(9,14))
    add_rest_bench(mb, ox + 9.5, 2.0, oz + 14.0)
    perms[13][9] = TILE_BLOCKED
    perms[14][9] = TILE_BLOCKED
    add_lantern_post(mb, ox + 9.4, 2.0, oz + 12.2)
    perms[12][9] = TILE_BLOCKED
    add_lantern_post(mb, ox + 24.5, 2.0, oz + 13.5)
    perms[13][24] = TILE_BLOCKED

    # Coastal pines & cherry blossoms framing the upper bluff & north border
    tree_spots = [
        ("tree01", 10, 6), ("tree01", 14, 6), ("tree01", 18, 6), ("tree01", 22, 6), ("tree01", 26, 6), ("tree01", 30, 6),
        ("r202_blossom", 12, 8), ("r202_suntree", 20, 8), ("r202_blossom", 28, 8),
        ("tree01", 10, 17), ("tree01", 13, 18), ("tree01", 12, 26), ("tree01", 22, 27),
    ]
    for tmat, lx, lz in tree_spots:
        add_tree(mb, tmat, ox + lx + 0.5, h_grid[lz][lx], oz + lz + 0.5)
        perms[lz][lx] = TILE_BLOCKED

    # White fence along western cliff rim (lx=8, lz=10..18)
    for lz in range(10, 19):
        mb.box("fenter", ox + 8.05, 2.0, oz + lz, ox + 8.20, 2.65, oz + lz + 1.0, uv_scale=0.5)
        perms[lz][8] = TILE_BLOCKED

    add_ground_tile_grid(mb, ox, oz, h_grid, mat_grid)
    fill_cliff_transitions(mb, ox, oz, h_grid)

    mesh_doc = {"name": "map_data_682", "origin_tile": [1, 20], "materials": make_vb_materials(), "meshes": list(mb.meshes.values())}
    model = nsbmd.mesh_to_model(mesh_doc, [1, 20], name="map_data_682", pos_scale=STOCK_POS_SCALE)
    bmd_bytes = nsbmd.build_bmd([model])

    slopes = [
        sloped_z_plate(25.0, 21.0, 29.0, 25.0, 2.0, 1.0),
        sloped_z_plate(25.0, 17.0, 29.0, 19.0, 3.0, 2.0),
    ]
    plates = merge_non_overlapping_bdhc(bdhc_grid, slopes)
    bdhc_bytes = mapdata.write_bdhc(mapdata.build_bdhc(plates))
    assert len(bdhc_bytes) <= BDHC_BUFFER
    packed = mapdata.pack(mapdata.write_permissions(perms), mapdata.write_props([]), bmd_bytes, bdhc_bytes)
    assert len(packed) <= MAX_MAP_FILE_BYTES
    return packed, perms


# ---------------------------------------------------------------------------
# Zone 2 (MAP_683): Waterfall Gorge & Timber Suspension Bridge ((2, 20), x=64..95)
# ---------------------------------------------------------------------------

def build_zone_2() -> tuple[bytes, list[list[int]]]:
    ox, oz = 64, 640
    mb = MeshBuilder()
    perms = [[TILE_BLOCKED for _ in range(32)] for _ in range(32)]
    h_grid = [[2.0 for _ in range(32)] for _ in range(32)]
    mat_grid = [["ngrass" for _ in range(32)] for _ in range(32)]
    bdhc_grid: list[list[float | None]] = [[3.0 for _ in range(32)] for _ in range(32)]

    # Sunken Waterfall Gorge (lx=12..19, lz=0..31, y=-0.5 -> BDHC 0.5)
    for lz in range(32):
        for lx in range(12, 20):
            h_grid[lz][lx] = -0.5
            mat_grid[lz][lx] = "r202_brook"
            perms[lz][lx] = TILE_WATER
            bdhc_grid[lz][lx] = 0.5

    # High northern waterfall cliff headwall (lx=10..21, lz=0..4, y=4.5)
    for lz in range(4):
        for lx in range(10, 22):
            h_grid[lz][lx] = 4.5
            mat_grid[lz][lx] = "ngrass"
            bdhc_grid[lz][lx] = 5.5

    # Cascading Waterfall (lx=13..18, lz=4..5.5, y=4.5 -> -0.5)
    mb.quad("vb_waterfall",
            (ox + 13.0, -0.5, oz + 5.2), (ox + 19.0, -0.5, oz + 5.2),
            (ox + 19.0, 4.5, oz + 4.0), (ox + 13.0, 4.5, oz + 4.0),
            [(0.0, 2.5), (3.0, 2.5), (3.0, 0.0), (0.0, 0.0)])
    # Foam splash apron at base
    mb.quad("vb_waterfall",
            (ox + 12.8, -0.46, oz + 5.2), (ox + 12.8, -0.46, oz + 6.8),
            (ox + 19.2, -0.46, oz + 6.8), (ox + 19.2, -0.46, oz + 5.2),
            [(0.0, 0.0), (0.0, 0.8), (3.0, 0.8), (3.0, 0.0)])

    # Walkable west & east gorge approaches (lz=11..27)
    for lz in range(11, 28):
        for lx in range(0, 12):
            perms[lz][lx] = TILE_WALKABLE
        for lx in range(20, 32):
            perms[lz][lx] = TILE_WALKABLE
    # Item pocket north-east of gorge (lx=22..26, lz=7..11)
    for lz in range(7, 12):
        for lx in range(22, 27):
            perms[lz][lx] = TILE_WALKABLE

    # Cobblestone main road (lz=14..17, west lx=0..11, east lx=20..31)
    for lz in range(14, 18):
        for lx in range(0, 12):
            mat_grid[lz][lx] = "r202_cobble"
        for lx in range(20, 32):
            mat_grid[lz][lx] = "r202_cobble"

    # 4-tile-wide Timber Suspension Footbridge (lx=11..20, lz=14..17)
    #   lx=11..13: rises 2.0 -> 2.25; lx=13..18: flat 2.25; lx=18..20: descends 2.25 -> 2.0
    for lz in range(14, 18):
        for lx in range(11, 20):
            perms[lz][lx] = TILE_WALKABLE
        bdhc_grid[lz][11] = None
        bdhc_grid[lz][12] = None
        for lx in range(13, 18):
            bdhc_grid[lz][lx] = 3.25
        bdhc_grid[lz][18] = None
        bdhc_grid[lz][19] = None
    # Bridge deck geometry
    mb.quad("r202_bridge",
            (ox + 11.0, 2.02, oz + 14.0), (ox + 11.0, 2.02, oz + 18.0),
            (ox + 13.0, 2.25, oz + 18.0), (ox + 13.0, 2.25, oz + 14.0),
            [(0.0, 0.0), (0.0, 2.0), (1.0, 2.0), (1.0, 0.0)])
    mb.quad("r202_bridge",
            (ox + 13.0, 2.25, oz + 14.0), (ox + 13.0, 2.25, oz + 18.0),
            (ox + 18.0, 2.25, oz + 18.0), (ox + 18.0, 2.25, oz + 14.0),
            [(0.0, 0.0), (0.0, 2.0), (2.5, 2.0), (2.5, 0.0)])
    mb.quad("r202_bridge",
            (ox + 18.0, 2.25, oz + 14.0), (ox + 18.0, 2.25, oz + 18.0),
            (ox + 20.0, 2.02, oz + 18.0), (ox + 20.0, 2.02, oz + 14.0),
            [(0.0, 0.0), (0.0, 2.0), (1.0, 2.0), (1.0, 0.0)])
    # Timber bridge underside, handrails & pilings
    mb.box("r202_timber", ox + 11.0, 1.85, oz + 13.95, ox + 20.0, 2.02, oz + 18.05, uv_scale=0.5, faces="south,north")
    for pz_rail in (oz + 14.05, oz + 17.95):
        mb.box("r202_timber", ox + 11.0, 2.75, pz_rail - 0.08, ox + 20.0, 2.88, pz_rail + 0.08, uv_scale=0.5)
    for px_post in (ox + 11.2, ox + 19.8):
        add_lantern_post(mb, px_post, 2.02, oz + 14.05, height=1.5)
        add_lantern_post(mb, px_post, 2.02, oz + 17.95, height=1.5)
        mb.box("r202_timber", px_post - 0.14, -0.55, oz + 14.05, px_post + 0.14, 2.02, oz + 14.35, uv_scale=0.5)
        mb.box("r202_timber", px_post - 0.14, -0.55, oz + 17.65, px_post + 0.14, 2.02, oz + 17.95, uv_scale=0.5)

    # Flanking tall-grass pockets (lx=3..9, lz=20..27 and lx=22..28, lz=20..27)
    for lz in range(20, 27):
        for lx in range(3, 10):
            perms[lz][lx] = TILE_TALL_GRASS
            add_tall_grass_tuft(mb, ox + lx, 2.0, oz + lz)
        for lx in range(22, 29):
            perms[lz][lx] = TILE_TALL_GRASS
            add_tall_grass_tuft(mb, ox + lx, 2.0, oz + lz)

    # Trees framing gorge & borders
    for tmat, lx, lz in [
        ("tree01", 2, 6), ("tree01", 6, 6), ("r202_suntree", 9, 8),
        ("r202_blossom", 24, 5), ("r202_suntree", 28, 7), ("tree01", 30, 10),
        ("tree01", 2, 29), ("r202_suntree", 10, 29), ("r202_blossom", 21, 29), ("tree01", 29, 29),
    ]:
        add_tree(mb, tmat, ox + lx + 0.5, h_grid[lz][lx], oz + lz + 0.5)
        perms[lz][lx] = TILE_BLOCKED

    add_ground_tile_grid(mb, ox, oz, h_grid, mat_grid)
    fill_cliff_transitions(mb, ox, oz, h_grid)

    mesh_doc = {"name": "map_data_683", "origin_tile": [2, 20], "materials": make_vb_materials(), "meshes": list(mb.meshes.values())}
    model = nsbmd.mesh_to_model(mesh_doc, [2, 20], name="map_data_683", pos_scale=STOCK_POS_SCALE)
    bmd_bytes = nsbmd.build_bmd([model])

    slopes = [
        sloped_x_plate(11.0, 14.0, 13.0, 18.0, 3.0, 3.25),
        sloped_x_plate(18.0, 14.0, 20.0, 18.0, 3.25, 3.0),
    ]
    plates = merge_non_overlapping_bdhc(bdhc_grid, slopes)
    bdhc_bytes = mapdata.write_bdhc(mapdata.build_bdhc(plates))
    assert len(bdhc_bytes) <= BDHC_BUFFER
    packed = mapdata.pack(mapdata.write_permissions(perms), mapdata.write_props([]), bmd_bytes, bdhc_bytes)
    assert len(packed) <= MAX_MAP_FILE_BYTES
    return packed, perms


# ---------------------------------------------------------------------------
# Zone 3 (MAP_684): Autumn-Blossom Split Terrace & Healer Cabin ((3, 20), x=96..127)
# ---------------------------------------------------------------------------

def build_zone_3() -> tuple[bytes, list[list[int]]]:
    ox, oz = 96, 640
    mb = MeshBuilder()
    perms = [[TILE_BLOCKED for _ in range(32)] for _ in range(32)]
    h_grid = [[2.0 for _ in range(32)] for _ in range(32)]
    mat_grid = [["ngrass" for _ in range(32)] for _ in range(32)]
    bdhc_grid: list[list[float | None]] = [[3.0 for _ in range(32)] for _ in range(32)]

    # Upper Sunlit Terrace (lx=9..26, lz=4..18, y=2.5 -> BDHC 3.5)
    for lz in range(4, 19):
        for lx in range(9, 27):
            h_grid[lz][lx] = 2.5
            bdhc_grid[lz][lx] = 3.5
            perms[lz][lx] = TILE_WALKABLE

    # West entry & East exit at y=2.0
    for lz in range(6, 29):
        for lx in range(0, 7):
            perms[lz][lx] = TILE_WALKABLE
        for lx in range(28, 32):
            perms[lz][lx] = TILE_WALKABLE
    # Lower southern path (lz=19..28, lx=7..28, y=2.0)
    for lz in range(19, 29):
        for lx in range(7, 29):
            perms[lz][lx] = TILE_WALKABLE

    # West terrace stairs (lx=7..9, lz=14..18, y=2.0 -> 2.5)
    for lz in range(14, 18):
        for lx in range(7, 9):
            mat_grid[lz][lx] = "NONE"
            perms[lz][lx] = TILE_WALKABLE
            bdhc_grid[lz][lx] = None
    add_stair_x(mb, ox + 7, ox + 9, oz + 14, oz + 18, 2.0, 2.5, steps=4)

    # East terrace stairs (lx=26..28, lz=14..18, y=2.5 -> 2.0)
    for lz in range(14, 18):
        for lx in range(26, 28):
            mat_grid[lz][lx] = "NONE"
            perms[lz][lx] = TILE_WALKABLE
            bdhc_grid[lz][lx] = None
    add_stair_x(mb, ox + 26, ox + 28, oz + 14, oz + 18, 2.5, 2.0, steps=4)

    # Cobblestone road across Zone 3 + up to Cabin porch
    for lz in range(14, 18):
        for lx in range(0, 7):
            mat_grid[lz][lx] = "r202_cobble"
        for lx in range(9, 26):
            mat_grid[lz][lx] = "r202_cobble"
        for lx in range(28, 32):
            mat_grid[lz][lx] = "r202_cobble"
    for lz in range(11, 14):
        for lx in range(19, 22):
            mat_grid[lz][lx] = "r202_cobble"

    # Petal flecks on upper terrace
    # Overlay delicate pink fallen petals on top of upper terrace ngrass
    for lx in range(10, 18):
        for lz in (11, 12, 13):
            wx, wz = ox + lx, oz + lz
            mb.quad("r202_petals",
                    (wx, 2.53, wz), (wx, 2.53, wz + 1.0),
                    (wx + 1.0, 2.53, wz + 1.0), (wx + 1.0, 2.53, wz),
                    [(0.0, 0.0), (0.0, 0.5), (0.5, 0.5), (0.5, 0.0)])

    # Wayside Healer Cabin (lx=18..23, lz=6..10, y=2.5)
    cx0, cz0, cx1, cz1 = ox + 18.2, oz + 6.2, ox + 23.8, oz + 10.2
    mb.box("vb_cabin_wall", cx0, 2.5, cz0, cx1, 5.0, cz1, uv_scale=0.5)
    # Pitched terracotta roof
    mid_z = (cz0 + cz1) * 0.5
    mb.quad("vb_cabin_roof",
            (cx0 - 0.3, 4.9, cz1 + 0.3), (cx1 + 0.3, 4.9, cz1 + 0.3),
            (cx1 + 0.3, 6.4, mid_z), (cx0 - 0.3, 6.4, mid_z),
            [(0.0, 1.5), (3.0, 1.5), (3.0, 0.0), (0.0, 0.0)])
    mb.quad("vb_cabin_roof",
            (cx1 + 0.3, 4.9, cz0 - 0.3), (cx0 - 0.3, 4.9, cz0 - 0.3),
            (cx0 - 0.3, 6.4, mid_z), (cx1 + 0.3, 6.4, mid_z),
            [(0.0, 1.5), (3.0, 1.5), (3.0, 0.0), (0.0, 0.0)])
    # Timber door + glowing porch lantern
    mb.box("r202_timber", ox + 20.4, 2.5, cz1, ox + 21.6, 4.1, cz1 + 0.08, uv_scale=0.5)
    add_lantern_post(mb, ox + 19.3, 2.5, oz + 10.6, height=1.5)
    for lz in range(6, 11):
        for lx in range(18, 24):
            perms[lz][lx] = TILE_BLOCKED
    perms[10][19] = TILE_BLOCKED

    # One-way jump ledges along south edge of upper terrace (lx=10..15, lz=18)
    for lx in range(10, 16):
        perms[18][lx] = TILE_LEDGE_SOUTH
        mb.box("vb_cliff", ox + lx, 2.0, oz + 18.85, ox + lx + 1.0, 2.55, oz + 19.05, uv_scale=0.5)

    # Tall-grass pockets (lx=3..6, lz=8..12 and lx=16..26, lz=22..27)
    for lz in range(8, 13):
        for lx in range(3, 7):
            perms[lz][lx] = TILE_TALL_GRASS
            add_tall_grass_tuft(mb, ox + lx, 2.0, oz + lz)
    for lz in range(22, 27):
        for lx in range(16, 26):
            perms[lz][lx] = TILE_TALL_GRASS
            add_tall_grass_tuft(mb, ox + lx, 2.0, oz + lz)

    # Autumn & Blossom Trees
    for tmat, lx, lz in [
        ("r202_suntree", 2, 4), ("r202_blossom", 8, 5), ("r202_suntree", 12, 5),
        ("r202_blossom", 15, 6), ("r202_suntree", 25, 6), ("r202_blossom", 29, 8),
        ("r202_blossom", 2, 22), ("r202_suntree", 8, 25), ("r202_blossom", 12, 28),
        ("r202_suntree", 28, 24), ("r202_blossom", 30, 28),
    ]:
        add_tree(mb, tmat, ox + lx + 0.5, h_grid[lz][lx], oz + lz + 0.5)
        perms[lz][lx] = TILE_BLOCKED

    add_ground_tile_grid(mb, ox, oz, h_grid, mat_grid)
    fill_cliff_transitions(mb, ox, oz, h_grid)

    mesh_doc = {"name": "map_data_684", "origin_tile": [3, 20], "materials": make_vb_materials(), "meshes": list(mb.meshes.values())}
    model = nsbmd.mesh_to_model(mesh_doc, [3, 20], name="map_data_684", pos_scale=STOCK_POS_SCALE)
    bmd_bytes = nsbmd.build_bmd([model])

    slopes = [
        sloped_x_plate(7.0, 14.0, 9.0, 18.0, 3.0, 3.5),
        sloped_x_plate(26.0, 14.0, 28.0, 18.0, 3.5, 3.0),
    ]
    plates = merge_non_overlapping_bdhc(bdhc_grid, slopes)
    bdhc_bytes = mapdata.write_bdhc(mapdata.build_bdhc(plates))
    assert len(bdhc_bytes) <= BDHC_BUFFER
    packed = mapdata.pack(mapdata.write_permissions(perms), mapdata.write_props([]), bmd_bytes, bdhc_bytes)
    assert len(packed) <= MAX_MAP_FILE_BYTES
    return packed, perms


# ---------------------------------------------------------------------------
# Zone 4 (MAP_685): Floaroma West Meadow Gate ((4, 20), x=128..159)
# ---------------------------------------------------------------------------

def build_zone_4() -> tuple[bytes, list[list[int]]]:
    ox, oz = 128, 640
    mb = MeshBuilder()
    perms = [[TILE_BLOCKED for _ in range(32)] for _ in range(32)]
    h_grid = [[4.0 for _ in range(32)] for _ in range(32)]
    mat_grid = [["ngrass" for _ in range(32)] for _ in range(32)]
    bdhc_grid: list[list[float | None]] = [[5.0 for _ in range(32)] for _ in range(32)]

    # West tier (lx=0..5, y=2.0 -> BDHC 3.0)
    for lz in range(32):
        for lx in range(0, 6):
            h_grid[lz][lx] = 2.0
            bdhc_grid[lz][lx] = 3.0
    # Mid tier (lx=6..15, y=3.0 -> BDHC 4.0)
    for lz in range(32):
        for lx in range(6, 16):
            h_grid[lz][lx] = 3.0
            bdhc_grid[lz][lx] = 4.0
    # East tier (lx=16..31, y=4.0 -> BDHC 5.0, exact Floaroma Town MAP_032 height!)

    # Walkable meadow & garden path
    for lz in range(10, 22):
        for lx in range(0, 32):
            perms[lz][lx] = TILE_WALKABLE
    for lz in range(14, 18):
        for lx in range(0, 32):
            mat_grid[lz][lx] = "r202_cobble"

    # Stair A: lx=6..9, lz=14..18 (y=2.0 -> 3.0)
    for lz in range(14, 18):
        for lx in range(6, 9):
            mat_grid[lz][lx] = "NONE"
            bdhc_grid[lz][lx] = None
    add_stair_x(mb, ox + 6, ox + 9, oz + 14, oz + 18, 2.0, 3.0, steps=6)

    # Stair B: lx=16..19, lz=14..18 (y=3.0 -> 4.0)
    for lz in range(14, 18):
        for lx in range(16, 19):
            mat_grid[lz][lx] = "NONE"
            bdhc_grid[lz][lx] = None
    add_stair_x(mb, ox + 16, ox + 19, oz + 14, oz + 18, 3.0, 4.0, steps=6)

    # Vibrant multi-color Floaroma wildflower fields!
    flower_mats = ("nhana", "rhana", "shana")
    for lz in range(10, 14):
        for lx in range(10, 31):
            if lx not in (16, 17, 18):
                mat_grid[lz][lx] = flower_mats[(lx + lz) % 3]
    for lz in range(18, 22):
        for lx in range(10, 31):
            if lx not in (16, 17, 18):
                mat_grid[lz][lx] = flower_mats[(lx + lz + 1) % 3]

    # White timber fence borders (lz=9 and lz=22)
    for lx in range(20, 32):
        mb.box("fenter", ox + lx, 4.0, oz + 9.8, ox + lx + 1.0, 4.65, oz + 9.95, uv_scale=0.5)
        mb.box("fenter", ox + lx, 4.0, oz + 22.05, ox + lx + 1.0, 4.65, oz + 22.2, uv_scale=0.5)
        perms[9][lx] = TILE_BLOCKED
        perms[22][lx] = TILE_BLOCKED

    # Cherry-blossom arch trees & lanterns welcoming travelers to Floaroma Town
    for tmat, lx, lz in [
        ("r202_blossom", 3, 8), ("r202_suntree", 12, 7), ("r202_blossom", 22, 7), ("r202_blossom", 29, 7),
        ("r202_blossom", 3, 24), ("r202_suntree", 12, 25), ("r202_blossom", 22, 25), ("r202_blossom", 29, 25),
    ]:
        add_tree(mb, tmat, ox + lx + 0.5, h_grid[lz][lx], oz + lz + 0.5)
        perms[lz][lx] = TILE_BLOCKED

    add_lantern_post(mb, ox + 28.5, 4.0, oz + 13.5)
    perms[13][28] = TILE_BLOCKED
    add_lantern_post(mb, ox + 28.5, 4.0, oz + 18.5)
    perms[18][28] = TILE_BLOCKED

    add_ground_tile_grid(mb, ox, oz, h_grid, mat_grid)
    fill_cliff_transitions(mb, ox, oz, h_grid)

    mesh_doc = {"name": "map_data_685", "origin_tile": [4, 20], "materials": make_vb_materials(), "meshes": list(mb.meshes.values())}
    model = nsbmd.mesh_to_model(mesh_doc, [4, 20], name="map_data_685", pos_scale=STOCK_POS_SCALE)
    bmd_bytes = nsbmd.build_bmd([model])

    slopes = [
        sloped_x_plate(6.0, 14.0, 9.0, 18.0, 3.0, 4.0),
        sloped_x_plate(16.0, 14.0, 19.0, 18.0, 4.0, 5.0),
    ]
    plates = merge_non_overlapping_bdhc(bdhc_grid, slopes)
    bdhc_bytes = mapdata.write_bdhc(mapdata.build_bdhc(plates))
    assert len(bdhc_bytes) <= BDHC_BUFFER
    packed = mapdata.pack(mapdata.write_permissions(perms), mapdata.write_props([]), bmd_bytes, bdhc_bytes)
    assert len(packed) <= MAX_MAP_FILE_BYTES
    return packed, perms


# ---------------------------------------------------------------------------
# Cross-Chunk BFS Walkability & Seam Verification
# ---------------------------------------------------------------------------

def verify_full_route(chunks: dict[str, list[list[int]]]) -> None:
    raw_032 = (ROOT / "res/field/mapmodels/data/map_data_032.bin").read_bytes()
    p032 = mapdata.read_permissions(mapdata.unpack(raw_032)["permissions"])

    # Stitch world grid: (c1,r21)=681, (c1..c4,r20)=682..685, (c5,r20)=032
    def is_walkable(wx: int, wz: int) -> bool:
        if 32 <= wx < 64 and 672 <= wz < 704:
            v = chunks["681"][wz - 672][wx - 32]
        elif 32 <= wx < 64 and 640 <= wz < 672:
            v = chunks["682"][wz - 640][wx - 32]
        elif 64 <= wx < 96 and 640 <= wz < 672:
            v = chunks["683"][wz - 640][wx - 64]
        elif 96 <= wx < 128 and 640 <= wz < 672:
            v = chunks["684"][wz - 640][wx - 96]
        elif 128 <= wx < 160 and 640 <= wz < 672:
            v = chunks["685"][wz - 640][wx - 128]
        elif 160 <= wx < 192 and 640 <= wz < 672:
            v = p032[wz - 640][wx - 160]
        else:
            return False
        return (v & 0x8000) == 0

    start = (59, 692)  # Canalave Skybridge deck
    goal = (162, 655)  # Inside Floaroma Town west lawn (MAP_032)
    assert is_walkable(*start), "Start on MAP_681 blocked!"
    assert is_walkable(*goal), "Goal on MAP_032 blocked!"

    seen = {start}
    q = deque([start])
    while q:
        x, z = q.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = x + dx, z + dz
            if (nx, nz) not in seen and is_walkable(nx, nz):
                seen.add((nx, nz))
                q.append((nx, nz))

    assert goal in seen, f"Goal {goal} in Floaroma Town NOT reachable from Canalave {start}!"
    # Check key landmarks & wildlife
    landmarks = [
        ("CanalavePierExit", (58, 672)),
        ("Zone1Overlook", (42, 654)),
        ("Zone1Wingull", (43, 652)),
        ("Zone2Bridge", (80, 655)),
        ("Zone2Buizel", (85, 658)),
        ("Zone2Item", (89, 648)),
        ("Zone3Healer", (116, 651)),
        ("Zone3Pachirisu", (110, 659)),
        ("Zone3Item", (102, 647)),
        ("Zone4Combee", (152, 652)),
        ("FloaromaSeam", (160, 655)),
    ]
    for name, pt in landmarks:
        assert pt in seen, f"Landmark {name} at {pt} NOT reachable!"
    print(f"  [PASS] Cross-chunk BFS: {len(seen)} walkable tiles reachable from Canalave {start} -> Floaroma {goal}!")


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Verity Bluffs 4-chunk route + MAP_681 pier seam.")
    ap.add_argument("--dry-run", action="store_true", help="Verify without writing map_data_*.bin")
    args = ap.parse_args()

    builders = [
        ("681", build_map_681_pier),
        ("682", build_zone_1),
        ("683", build_zone_2),
        ("684", build_zone_3),
        ("685", build_zone_4),
    ]

    packed_map: dict[str, bytes] = {}
    perms_map: dict[str, list[list[int]]] = {}
    for cid, fn in builders:
        packed, perms = fn()
        # Round-trip check
        u_rt = mapdata.unpack(packed)
        bmd_rt = nsbmd.parse_bmd(u_rt["model"])
        st = nsbmd.model_stats(bmd_rt["models"][0])
        packed_map[cid] = packed
        perms_map[cid] = perms
        print(
            f"  [OK] map_data_{cid}.bin: {len(packed):6d}B | model={len(u_rt['model']):6d}B | "
            f"bdhc={len(u_rt['bdhc']):4d}B | polys={st['polygons']:4d} ({st['triangles']}t/{st['quads']}q)"
        )

    verify_full_route(perms_map)

    if args.dry_run:
        print("Dry run complete.")
        return

    for cid, packed in packed_map.items():
        out_p = ROOT / f"res/field/mapmodels/data/map_data_{cid}.bin"
        out_p.write_bytes(packed)
    print(f"Wrote {len(packed_map)} map_data_*.bin files.")


if __name__ == "__main__":
    main()
