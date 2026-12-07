#!/usr/bin/env python3
"""Build Canalave City 2x2 West Expansion:
  - res/field/mapmodels/data/map_data_682.bin  (chunk (0, 22): x in [0, 32), z in [704, 736))
      West Harbor Park, Wrought-Iron & Ivy Reading Gazebos, Grand Canalave Maritime
      Market Square (4 Waterfront Market Stalls + Central 6.5-tile Harbor Clocktower),
      North/West dressed stone seawall & animated sea_lm37 ocean, Gateways 1 & 2 into MAP_048.
  - res/field/mapmodels/data/map_data_683.bin  (chunk (0, 23): x in [0, 32), z in [736, 768))
      Canalave West Shipyard, Recessed Stone Drydock Basin & Moored Tall Canalave Schooner,
      Overhead Shipyard Steel Gantry Crane, 2 Red-Brick Port Warehouses, Walkable West
      Sunset Boardwalk Pier with Red/Green Channel Beacon, Gateway 3 into MAP_049,
      and Southern Seawall with Coastal Breakwater Rocks.

100% procedural and deterministic: repeated runs produce byte-identical output.
All materials reference textures/palettes already present in map_texture_set_015.nsbtx.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import sys
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))
sys.path.insert(0, str(ROOT / "tools/canalave"))

import mapdata  # noqa: E402
import nsbmd  # noqa: E402
import nsbtx  # noqa: E402
from build_canalave import (  # noqa: E402
    MeshBuilder,
    add_harbor_bench,
    add_harbor_lamp,
    add_pine_tree,
    add_wooden_railing,
    merge_non_overlapping_bdhc,
)

MAP682_PATH = ROOT / "res/field/mapmodels/data/map_data_682.bin"
MAP683_PATH = ROOT / "res/field/mapmodels/data/map_data_683.bin"
TEXSET_PATH = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_015.nsbtx"

CH682_ORIGIN = (0, 22)  # x in [0, 32), z in [704, 736)
CH683_ORIGIN = (0, 23)  # x in [0, 32), z in [736, 768)
MAX_CHUNK_BYTES = 200 * 1024

PERM_WALK = 0x0000
PERM_BLOCK = 0x8000
PERM_WATER = 0x8010


# ---------------------------------------------------------------------------
# Material Definitions (100% present in map_texture_set_015.nsbtx)
# ---------------------------------------------------------------------------

def make_west_materials(used_names: set[str]) -> list[dict]:
    def lit_mat(
        name: str,
        tex: str,
        size: list[int],
        cull: str = "back",
        pal: str | None = None,
        c0: bool = False,
    ) -> dict:
        return {
            "name": name,
            "texture": tex,
            "palette": pal or (tex + "_pl"),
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

    def emissive_mat(
        name: str,
        tex: str,
        size: list[int],
        cull: str = "none",
    ) -> dict:
        return {
            "name": name,
            "texture": tex,
            "palette": tex + "_pl",
            "size": size,
            "alpha": 31,
            "repeat": [True, True],
            "polygon_attr": {
                "lights": 0,
                "cull": cull,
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

    catalog = [
        lit_mat("sea_lm37", "sea", [16, 16], pal="sea"),
        lit_mat("tree01_cn", "tree01", [64, 64], cull="none", pal="tree01", c0=True),
        lit_mat("ngrass_cn", "ngrass", [16, 16], pal="grass"),
        lit_mat("searock_cn", "searock", [32, 32], cull="none", pal="searock", c0=True),
        lit_mat("cn_plaza", "cn_plaza", [32, 32]),
        lit_mat("cn_brick", "cn_brick", [32, 32]),
        lit_mat("cn_stone", "cn_stone", [32, 32]),
        lit_mat("cn_wood", "cn_wood", [32, 32]),
        lit_mat("cn_steel", "cn_steel", [32, 32]),
        lit_mat("cn_road", "cn_road", [32, 32]),
        lit_mat("cn_cargo", "cn_cargo", [32, 32]),
        lit_mat("cn_lighthouse", "cn_lighthouse", [32, 32]),
        lit_mat("cn_skyline", "cn_skyline", [64, 32]),
        lit_mat("cn_truss", "cn_truss", [32, 32], cull="none", c0=True),
        lit_mat("cn_cable", "cn_cable", [16, 16], cull="none"),
        lit_mat("cn_bunting", "cn_bunting", [32, 32], cull="none", c0=True),
        lit_mat("cn_ivy", "cn_ivy", [32, 32], cull="none", c0=True),
        emissive_mat("cn_lamp", "cn_lamp", [32, 32], cull="none"),
        emissive_mat("cn_beacon", "cn_beacon", [32, 32], cull="none"),
        emissive_mat("cn_gate", "cn_gate", [32, 32], cull="none"),
        emissive_mat("cn_ferry", "cn_ferry", [32, 32], cull="none"),
    ]
    return [m for m in catalog if m["name"] in used_names]


# ---------------------------------------------------------------------------
# Ground & Sea Tiling Helpers
# ---------------------------------------------------------------------------

def add_sea_plane(mb: MeshBuilder, x0: int, z0: int, x1: int, z1: int, y: float = -0.50) -> None:
    """Emit full 4x4 tiled animated sea_lm37 plane for rock-solid UV precision & zero void."""
    for iz in range(z0, z1, 4):
        zn = min(z1, iz + 4)
        for ix in range(x0, x1, 4):
            xn = min(x1, ix + 4)
            du = float(xn - ix)
            dv = float(zn - iz)
            mb.quad(
                "sea_lm37",
                (ix, y, iz), (ix, y, zn), (xn, y, zn), (xn, y, iz),
                [(0.0, 0.0), (0.0, dv), (du, dv), (du, 0.0)],
            )


def add_tiled_ground(
    mb: MeshBuilder,
    mat: str,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    y: float = 0.0,
    uv_scale: float = 0.5,
    step: float = 4.0,
    color: tuple[int, int, int] = (255, 255, 255),
) -> None:
    """Horizontal ground surface split into <=step quads to keep DS texcoords crisp."""
    z = z0
    while z < z1 - 1e-4:
        zn = min(z1, z + step)
        x = x0
        while x < x1 - 1e-4:
            xn = min(x1, x + step)
            u0, u1 = x * uv_scale, xn * uv_scale
            v0, v1 = z * uv_scale, zn * uv_scale
            du, dv = math.floor(min(u0, u1)), math.floor(min(v0, v1))
            tuv = [(u0 - du, v0 - dv), (u0 - du, v1 - dv), (u1 - du, v1 - dv), (u1 - du, v0 - dv)]
            mb.quad(mat, (x, y, z), (x, y, zn), (xn, y, zn), (xn, y, z), tuv, color)
            x = xn
        z = zn


def add_seawall_segment(
    mb: MeshBuilder,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    y_bot: float = -0.55,
    y_top: float = 0.0,
    facing: str = "west",
    coping: bool = True,
) -> None:
    """Dressed granite seawall vertical face + overhanging stone coping lip."""
    if facing == "west":
        mb.quad(
            "cn_stone",
            (x0, y_bot, z0), (x0, y_bot, z1), (x0, y_top, z1), (x0, y_top, z0),
            [(0.0, 0.5), ((z1 - z0) * 0.5, 0.5), ((z1 - z0) * 0.5, 0.0), (0.0, 0.0)],
        )
        if coping:
            mb.box("cn_stone", x0 - 0.14, y_top - 0.12, z0, x0 + 0.36, y_top + 0.06, z1, uv_scale=0.5)
    elif facing == "east":
        mb.quad(
            "cn_stone",
            (x0, y_bot, z1), (x0, y_bot, z0), (x0, y_top, z0), (x0, y_top, z1),
            [(0.0, 0.5), ((z1 - z0) * 0.5, 0.5), ((z1 - z0) * 0.5, 0.0), (0.0, 0.0)],
        )
        if coping:
            mb.box("cn_stone", x0 - 0.36, y_top - 0.12, z0, x0 + 0.14, y_top + 0.06, z1, uv_scale=0.5)
    elif facing == "north":
        mb.quad(
            "cn_stone",
            (x1, y_bot, z0), (x0, y_bot, z0), (x0, y_top, z0), (x1, y_top, z0),
            [(0.0, 0.5), ((x1 - x0) * 0.5, 0.5), ((x1 - x0) * 0.5, 0.0), (0.0, 0.0)],
        )
        if coping:
            mb.box("cn_stone", x0, y_top - 0.12, z0 - 0.14, x1, y_top + 0.06, z0 + 0.36, uv_scale=0.5)
    elif facing == "south":
        mb.quad(
            "cn_stone",
            (x0, y_bot, z0), (x1, y_bot, z0), (x1, y_top, z0), (x0, y_top, z0),
            [(0.0, 0.5), ((x1 - x0) * 0.5, 0.5), ((x1 - x0) * 0.5, 0.0), (0.0, 0.0)],
        )
        if coping:
            mb.box("cn_stone", x0, y_top - 0.12, z0 - 0.36, x1, y_top + 0.06, z0 + 0.14, uv_scale=0.5)


def add_bollard(mb: MeshBuilder, cx: float, y0: float, cz: float) -> None:
    """Cast-iron & granite harbor mooring bollard."""
    mb.box("cn_stone", cx - 0.22, y0, cz - 0.22, cx + 0.22, y0 + 0.12, cz + 0.22, uv_scale=1.0)
    mb.box("cn_steel", cx - 0.14, y0 + 0.12, cz - 0.14, cx + 0.14, y0 + 0.56, cz + 0.14, uv_scale=1.0)
    mb.box("cn_steel", cx - 0.20, y0 + 0.52, cz - 0.20, cx + 0.20, y0 + 0.64, cz + 0.20, uv_scale=1.0)


def add_breakwater_rock(mb: MeshBuilder, cx: float, cz: float, rx: float = 1.15, rz: float = 0.95, h: float = 0.85) -> None:
    """Stepped maritime granite breakwater boulder cluster rising out of the sea."""
    mb.box("cn_stone", cx - rx, -0.58, cz - rz, cx + rx, 0.12, cz + rz, uv_scale=0.5, color=(190, 200, 210))
    mb.box("cn_stone", cx - rx * 0.72, 0.12, cz - rz * 0.68, cx + rx * 0.68, 0.12 + h * 0.55, cz + rz * 0.65,
           uv_scale=0.5, color=(205, 210, 215))
    mb.pyramid("cn_stone", cx - 0.1, 0.12 + h * 0.55, cz, rx * 0.55, rz * 0.50, h * 0.55, color=(215, 220, 225))


def add_bunting_line(
    mb: MeshBuilder,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    sag: float = 0.28,
    segs: int = 4,
    drop: float = 0.62,
) -> None:
    """Overhead nautical pennant bunting strung between two 3D anchor points."""
    for i in range(segs):
        t0 = i / segs
        t1 = (i + 1) / segs
        x0 = p0[0] + (p1[0] - p0[0]) * t0
        z0 = p0[2] + (p1[2] - p0[2]) * t0
        y0 = p0[1] + (p1[1] - p0[1]) * t0 - sag * 4.0 * t0 * (1.0 - t0)
        x1 = p0[0] + (p1[0] - p0[0]) * t1
        z1 = p0[2] + (p1[2] - p0[2]) * t1
        y1 = p0[1] + (p1[1] - p0[1]) * t1 - sag * 4.0 * t1 * (1.0 - t1)
        mb.quad(
            "cn_bunting",
            (x0, y0 - drop, z0), (x1, y1 - drop, z1), (x1, y1, z1), (x0, y0, z0),
            [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)],
        )


# ---------------------------------------------------------------------------
# District Architectural Prefabs
# ---------------------------------------------------------------------------

def add_gateway_arch(
    mb: MeshBuilder,
    x_center: float,
    z_north: float,
    z_south: float,
    y0: float = 0.0,
) -> None:
    """Stone & riveted-steel district archway framing an East-West boulevard gateway.
    Pillars sit strictly on blocked z_north and z_south; lintel sits overhead at y >= 3.45.
    """
    for pz in (z_north, z_south):
        # Dressed stone pedestal + column
        mb.box("cn_stone", x_center - 0.45, y0, pz - 0.45, x_center + 0.45, y0 + 0.80, pz + 0.45, uv_scale=0.5)
        mb.box("cn_brick", x_center - 0.36, y0 + 0.80, pz - 0.36, x_center + 0.36, y0 + 3.20, pz + 0.36, uv_scale=0.5)
        mb.box("cn_stone", x_center - 0.44, y0 + 3.15, pz - 0.44, x_center + 0.44, y0 + 3.45, pz + 0.44, uv_scale=0.5)
        # Warm gateway lantern perched on top of pillar
        mb.box("cn_lamp", x_center - 0.22, y0 + 3.45, pz - 0.22, x_center + 0.22, y0 + 3.92, pz + 0.22,
               uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 240, 195))
        mb.pyramid("cn_steel", x_center, y0 + 3.92, pz, 0.28, 0.28, 0.30)

    # Overhead steel & truss gateway beam spanning cleanly at y = 3.45..4.10
    mb.box("cn_steel", x_center - 0.32, y0 + 3.65, z_north - 0.35, x_center + 0.32, y0 + 4.05, z_south + 0.35,
           uv_scale=0.5)
    mb.quad(
        "cn_truss",
        (x_center - 0.33, y0 + 3.15, z_north + 0.38),
        (x_center - 0.33, y0 + 3.15, z_south - 0.38),
        (x_center - 0.33, y0 + 3.68, z_south - 0.38),
        (x_center - 0.33, y0 + 3.68, z_north + 0.38),
        [(0.0, 1.0), (max(1.0, (z_south - z_north) * 0.5), 1.0),
         (max(1.0, (z_south - z_north) * 0.5), 0.0), (0.0, 0.0)],
    )
    mb.quad(
        "cn_truss",
        (x_center + 0.33, y0 + 3.15, z_south - 0.38),
        (x_center + 0.33, y0 + 3.15, z_north + 0.38),
        (x_center + 0.33, y0 + 3.68, z_north + 0.38),
        (x_center + 0.33, y0 + 3.68, z_south - 0.38),
        [(0.0, 1.0), (max(1.0, (z_south - z_north) * 0.5), 1.0),
         (max(1.0, (z_south - z_north) * 0.5), 0.0), (0.0, 0.0)],
    )


def add_ivy_gazebo(mb: MeshBuilder, x0: float, z0: float, x1: float, z1: float, y0: float = 0.0) -> None:
    """Wrought-iron & draped-ivy park reading gazebo on a raised stone plinth."""
    cx = 0.5 * (x0 + x1)
    cz = 0.5 * (z0 + z1)
    # Stone floor plinth
    mb.box("cn_stone", x0, y0, z0, x1, y0 + 0.25, z1, uv_scale=0.5)
    mb.box("cn_plaza", x0 + 0.12, y0 + 0.26, z0 + 0.12, x1 - 0.12, y0 + 0.26, z1 - 0.12,
           uv_scale=0.5, faces="top")
    # Four wrought-iron corner columns
    corners = [(x0 + 0.20, z0 + 0.20), (x1 - 0.20, z0 + 0.20), (x1 - 0.20, z1 - 0.20), (x0 + 0.20, z1 - 0.20)]
    for px, pz in corners:
        mb.box("cn_steel", px - 0.12, y0 + 0.25, pz - 0.12, px + 0.12, y0 + 2.45, pz + 0.12, uv_scale=1.0)
    # Decorative wrought-iron truss eaves on all 4 sides
    mb.quad("cn_truss", (x0 + 0.2, y0 + 1.95, z1 - 0.18), (x1 - 0.2, y0 + 1.95, z1 - 0.18),
            (x1 - 0.2, y0 + 2.48, z1 - 0.18), (x0 + 0.2, y0 + 2.48, z1 - 0.18),
            [(0.0, 1.0), (2.0, 1.0), (2.0, 0.0), (0.0, 0.0)])
    mb.quad("cn_truss", (x1 - 0.2, y0 + 1.95, z0 + 0.18), (x0 + 0.2, y0 + 1.95, z0 + 0.18),
            (x0 + 0.2, y0 + 2.48, z0 + 0.18), (x1 - 0.2, y0 + 2.48, z0 + 0.18),
            [(0.0, 1.0), (2.0, 1.0), (2.0, 0.0), (0.0, 0.0)])
    mb.quad("cn_truss", (x0 + 0.18, y0 + 1.95, z0 + 0.2), (x0 + 0.18, y0 + 1.95, z1 - 0.2),
            (x0 + 0.18, y0 + 2.48, z1 - 0.2), (x0 + 0.18, y0 + 2.48, z0 + 0.2),
            [(0.0, 1.0), (1.5, 1.0), (1.5, 0.0), (0.0, 0.0)])
    mb.quad("cn_truss", (x1 - 0.18, y0 + 1.95, z1 - 0.2), (x1 - 0.18, y0 + 1.95, z0 + 0.2),
            (x1 - 0.18, y0 + 2.48, z0 + 0.2), (x1 - 0.18, y0 + 2.48, z1 - 0.2),
            [(0.0, 1.0), (1.5, 1.0), (1.5, 0.0), (0.0, 0.0)])
    # Steel hipped pagoda roof + lush draped ivy skirts
    mb.box("cn_steel", x0 - 0.10, y0 + 2.45, z0 - 0.10, x1 + 0.10, y0 + 2.60, z1 + 0.10, uv_scale=0.5)
    mb.pyramid("cn_steel", cx, y0 + 2.60, cz, 0.5 * (x1 - x0) + 0.08, 0.5 * (z1 - z0) + 0.08, 0.95)
    # Draped emerald ivy curtains hanging from the roofline
    mb.quad("cn_ivy", (x0 - 0.05, y0 + 1.55, z1 + 0.08), (x1 + 0.05, y0 + 1.55, z1 + 0.08),
            (x1 + 0.05, y0 + 2.55, z1 + 0.08), (x0 - 0.05, y0 + 2.55, z1 + 0.08),
            [(0.0, 1.0), (2.0, 1.0), (2.0, 0.0), (0.0, 0.0)])
    mb.quad("cn_ivy", (x1 + 0.05, y0 + 1.55, z0 - 0.08), (x0 - 0.05, y0 + 1.55, z0 - 0.08),
            (x0 - 0.05, y0 + 2.55, z0 - 0.08), (x1 + 0.05, y0 + 2.55, z0 - 0.08),
            [(0.0, 1.0), (2.0, 1.0), (2.0, 0.0), (0.0, 0.0)])
    mb.quad("cn_ivy", (x0 - 0.08, y0 + 1.55, z0 - 0.05), (x0 - 0.08, y0 + 1.55, z1 + 0.05),
            (x0 - 0.08, y0 + 2.55, z1 + 0.05), (x0 - 0.08, y0 + 2.55, z0 - 0.05),
            [(0.0, 1.0), (1.5, 1.0), (1.5, 0.0), (0.0, 0.0)])
    mb.quad("cn_ivy", (x1 + 0.08, y0 + 1.55, z1 + 0.05), (x1 + 0.08, y0 + 1.55, z0 - 0.05),
            (x1 + 0.08, y0 + 2.55, z0 - 0.05), (x1 + 0.08, y0 + 2.55, z1 + 0.05),
            [(0.0, 1.0), (1.5, 1.0), (1.5, 0.0), (0.0, 0.0)])
    # Cozy reading bench & warm hanging lantern inside gazebo
    add_harbor_bench(mb, cx, y0 + 0.25, cz - 0.15, "north")
    mb.box("cn_lamp", cx - 0.18, y0 + 1.95, cz - 0.18, cx + 0.18, y0 + 2.35, cz + 0.18,
           uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 240, 185))


def add_market_stall(
    mb: MeshBuilder,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    facing: str = "south",
    awning_color: tuple[int, int, int] = (255, 225, 215),
    awning_mat: str = "cn_lighthouse",
    y0: float = 0.0,
) -> None:
    """Gen 5 Canalave Maritime Market Stall with timber frame, striped awning,
    bunting valance, stacked cn_cargo crates, and glowing counter lanterns."""
    # Wooden counter deck & front display panel
    mb.box("cn_wood", x0 + 0.12, y0, z0 + 0.12, x1 - 0.12, y0 + 0.78, z1 - 0.12, uv_scale=0.5)
    # Four sturdy corner posts
    for px in (x0 + 0.14, x1 - 0.14):
        for pz in (z0 + 0.14, z1 - 0.14):
            mb.box("cn_wood", px - 0.10, y0, pz - 0.10, px + 0.10, y0 + 2.15, pz + 0.10, uv_scale=1.0)
    # Sloped colorful striped awning canopy
    z_front = z1 + 0.18 if facing == "south" else z0 - 0.18
    z_back = z0 - 0.12 if facing == "south" else z1 + 0.12
    y_front = y0 + 2.02
    y_back = y0 + 2.52
    if facing == "south":
        mb.quad(
            awning_mat,
            (x0 - 0.14, y_back, z_back), (x0 - 0.14, y_front, z_front),
            (x1 + 0.14, y_front, z_front), (x1 + 0.14, y_back, z_back),
            [(0.0, 0.0), (0.0, 1.0), (2.0, 1.0), (2.0, 0.0)],
            color=awning_color,
        )
        # Hanging colorful bunting valance on the front edge
        mb.quad(
            "cn_bunting",
            (x0 - 0.14, y_front - 0.50, z_front + 0.02), (x1 + 0.14, y_front - 0.50, z_front + 0.02),
            (x1 + 0.14, y_front + 0.02, z_front + 0.02), (x0 - 0.14, y_front + 0.02, z_front + 0.02),
            [(0.0, 1.0), (2.0, 1.0), (2.0, 0.0), (0.0, 0.0)],
        )
        # Front counter lanterns
        for lx in (x0 + 0.25, x1 - 0.25):
            mb.box("cn_lamp", lx - 0.14, y0 + 0.78, z1 - 0.34, lx + 0.14, y0 + 1.14, z1 - 0.06,
                   uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 240, 185))
    else:  # facing north
        mb.quad(
            awning_mat,
            (x0 - 0.14, y_front, z_front), (x0 - 0.14, y_back, z_back),
            (x1 + 0.14, y_back, z_back), (x1 + 0.14, y_front, z_front),
            [(0.0, 0.0), (0.0, 1.0), (2.0, 1.0), (2.0, 0.0)],
            color=awning_color,
        )
        mb.quad(
            "cn_bunting",
            (x1 + 0.14, y_front - 0.50, z_front - 0.02), (x0 - 0.14, y_front - 0.50, z_front - 0.02),
            (x0 - 0.14, y_front + 0.02, z_front - 0.02), (x1 + 0.14, y_front + 0.02, z_front - 0.02),
            [(0.0, 1.0), (2.0, 1.0), (2.0, 0.0), (0.0, 0.0)],
        )
        # Also add south back bunting so the stall looks rich from the -46.5 deg camera!
        mb.quad(
            "cn_bunting",
            (x0 - 0.14, y_back - 0.50, z_back + 0.02), (x1 + 0.14, y_back - 0.50, z_back + 0.02),
            (x1 + 0.14, y_back + 0.02, z_back + 0.02), (x0 - 0.14, y_back + 0.02, z_back + 0.02),
            [(0.0, 1.0), (2.0, 1.0), (2.0, 0.0), (0.0, 0.0)],
        )
        for lx in (x0 + 0.25, x1 - 0.25):
            mb.box("cn_lamp", lx - 0.14, y0 + 0.78, z0 + 0.06, lx + 0.14, y0 + 1.14, z0 + 0.34,
                   uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 240, 185))

    # Stacked cargo goods & market display crates on and beside the counter
    cx = 0.5 * (x0 + x1)
    cz = 0.5 * (z0 + z1)
    mb.box("cn_cargo", cx - 0.72, y0 + 0.78, cz - 0.32, cx - 0.12, y0 + 1.32, cz + 0.28, uv_rect=(0.0, 0.0, 1.0, 1.0))
    mb.box("cn_cargo", cx + 0.08, y0 + 0.78, cz - 0.28, cx + 0.64, y0 + 1.26, cz + 0.28, uv_rect=(0.0, 0.0, 1.0, 1.0))
    mb.box("cn_cargo", cx - 0.55, y0 + 1.32, cz - 0.22, cx - 0.05, y0 + 1.72, cz + 0.22, uv_rect=(0.0, 0.0, 1.0, 1.0))


def add_harbor_clocktower(mb: MeshBuilder, x0: float, z0: float, x1: float, z1: float, y0: float = 0.0) -> None:
    """Iconic 4-sided Canalave Maritime Clocktower / Compass Pavilion rising 6.75 tiles high!
    Sits on blocked 4x4 footprint [x0..x1] x [z0..z1].
    """
    cx = 0.5 * (x0 + x1)
    cz = 0.5 * (z0 + z1)

    # 1. Stepped octagonal-feel stone & compass-plaza podium (y = 0.0..0.55)
    mb.box("cn_stone", x0 + 0.05, y0, z0 + 0.05, x1 - 0.05, y0 + 0.30, z1 - 0.05, uv_scale=0.5)
    mb.box("cn_plaza", x0 + 0.20, y0 + 0.31, z0 + 0.20, x1 - 0.20, y0 + 0.31, z1 - 0.20,
           uv_scale=0.5, faces="top")
    mb.box("cn_stone", x0 + 0.35, y0 + 0.30, z0 + 0.35, x1 - 0.35, y0 + 0.65, z1 - 0.35, uv_scale=0.5)

    # 2. Lower & Mid Brick Tower Shaft (y = 0.65..3.45) with dressed stone corner pilasters
    tx0, tx1 = x0 + 0.52, x1 - 0.52
    tz0, tz1 = z0 + 0.52, z1 - 0.52
    mb.box("cn_brick", tx0, y0 + 0.65, tz0, tx1, y0 + 3.45, tz1, uv_scale=0.5)
    for px in (tx0, tx1):
        for pz in (tz0, tz1):
            mb.box("cn_stone", px - 0.22, y0 + 0.65, pz - 0.22, px + 0.22, y0 + 4.95, pz + 0.22, uv_scale=0.5)
    # Recessed wooden harbor doors & glowing transom on south & north faces
    mb.box("cn_wood", cx - 0.55, y0 + 0.65, tz1 - 0.04, cx + 0.55, y0 + 2.05, tz1 + 0.08, uv_scale=0.5)
    mb.box("cn_wood", cx - 0.55, y0 + 0.65, tz0 - 0.08, cx + 0.55, y0 + 2.05, tz0 + 0.04, uv_scale=0.5)
    mb.box("cn_stone", cx - 0.68, y0 + 2.05, tz1 - 0.06, cx + 0.68, y0 + 2.28, tz1 + 0.14, uv_scale=0.5)
    mb.box("cn_stone", cx - 0.68, y0 + 2.05, tz0 - 0.14, cx + 0.68, y0 + 2.28, tz0 + 0.06, uv_scale=0.5)

    # 3. Mid Stone Cornice Gallery (y = 3.35..3.60)
    mb.box("cn_stone", tx0 - 0.24, y0 + 3.35, tz0 - 0.24, tx1 + 0.24, y0 + 3.60, tz1 + 0.24, uv_scale=0.5)

    # 4. Illuminated Clock Chamber (y = 3.60..4.95) with glowing cn_lamp clock faces on ALL 4 SIDES!
    mb.box("cn_stone", tx0 + 0.05, y0 + 3.60, tz0 + 0.05, tx1 - 0.05, y0 + 4.95, tz1 - 0.05, uv_scale=0.5)
    c_bot, c_top = y0 + 3.74, y0 + 4.82
    c_rad = 0.58
    # South clock face (+Z)
    mb.quad("cn_lamp", (cx - c_rad, c_bot, tz1 + 0.02), (cx + c_rad, c_bot, tz1 + 0.02),
            (cx + c_rad, c_top, tz1 + 0.02), (cx - c_rad, c_top, tz1 + 0.02),
            [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)], color=(255, 245, 200))
    # Clock hands on South face
    mb.box("cn_steel", cx - 0.05, 0.5 * (c_bot + c_top) - 0.04, tz1 + 0.03,
           cx + 0.05, c_top - 0.16, tz1 + 0.08, uv_scale=1.0)
    mb.box("cn_steel", cx - 0.04, 0.5 * (c_bot + c_top) - 0.05, tz1 + 0.03,
           cx + 0.34, 0.5 * (c_bot + c_top) + 0.05, tz1 + 0.08, uv_scale=1.0)
    # North clock face (-Z)
    mb.quad("cn_lamp", (cx + c_rad, c_bot, tz0 - 0.02), (cx - c_rad, c_bot, tz0 - 0.02),
            (cx - c_rad, c_top, tz0 - 0.02), (cx + c_rad, c_top, tz0 - 0.02),
            [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)], color=(255, 245, 200))
    # West clock face (-X)
    mb.quad("cn_lamp", (tx0 - 0.02, c_bot, cz - c_rad), (tx0 - 0.02, c_bot, cz + c_rad),
            (tx0 - 0.02, c_top, cz + c_rad), (tx0 - 0.02, c_top, cz - c_rad),
            [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)], color=(255, 245, 200))
    # East clock face (+X)
    mb.quad("cn_lamp", (tx1 + 0.02, c_bot, cz + c_rad), (tx1 + 0.02, c_bot, cz - c_rad),
            (tx1 + 0.02, c_top, cz - c_rad), (tx1 + 0.02, c_top, cz + c_rad),
            [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)], color=(255, 245, 200))

    # 5. Upper Steel Belfry Cornice & Steep Maritime Spire (y = 4.95..6.80)
    mb.box("cn_steel", tx0 - 0.28, y0 + 4.95, tz0 - 0.28, tx1 + 0.28, y0 + 5.20, tz1 + 0.28, uv_scale=0.5)
    mb.pyramid("cn_steel", cx, y0 + 5.20, cz, 0.5 * (tx1 - tx0) + 0.16, 0.5 * (tz1 - tz0) + 0.16, 1.35)
    # Glowing harbor spire beacon finial at top (y = 6.45..6.80)
    mb.box("cn_lamp", cx - 0.18, y0 + 6.45, cz - 0.18, cx + 0.18, y0 + 6.80, cz + 0.18,
           uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 235, 165))
    # 4 corner plaza lanterns on the base podium corners
    for lx in (x0 + 0.22, x1 - 0.22):
        for lz in (z0 + 0.22, z1 - 0.22):
            mb.box("cn_steel", lx - 0.10, y0 + 0.30, lz - 0.10, lx + 0.10, y0 + 0.95, lz + 0.10, uv_scale=1.0)
            mb.box("cn_lamp", lx - 0.14, y0 + 0.95, lz - 0.14, lx + 0.14, y0 + 1.28, lz + 0.14,
                   uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 240, 185))


def add_brick_warehouse(
    mb: MeshBuilder,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    door_side: str = "south",
    y0: float = 0.0,
) -> None:
    """Authentic Gen 5 Red-Brick Canalave Port Warehouse:
    cn_brick walls, cn_stone foundation & quoins, pitched cn_steel corrugated roof,
    lit cn_lamp loft windows, and timber loading dock + cn_cargo crates.
    """
    cz = 0.5 * (z0 + z1)
    # Stone foundation plinth
    mb.box("cn_stone", x0, y0, z0, x1, y0 + 0.45, z1, uv_scale=0.5)
    # Main red-brick warehouse walls (y = 0.45..2.85)
    mb.box("cn_brick", x0 + 0.06, y0 + 0.45, z0 + 0.06, x1 - 0.06, y0 + 2.85, z1 - 0.06, uv_scale=0.5)
    # Dressed stone corner pilasters & upper cornice
    for px in (x0 + 0.14, x1 - 0.14):
        for pz in (z0 + 0.14, z1 - 0.14):
            mb.box("cn_stone", px - 0.20, y0 + 0.45, pz - 0.20, px + 0.20, y0 + 2.95, pz + 0.20, uv_scale=0.5)
    mb.box("cn_stone", x0 - 0.06, y0 + 2.82, z0 - 0.06, x1 + 0.06, y0 + 3.00, z1 + 0.06, uv_scale=0.5)

    # Pitched corrugated steel gable roof (ridge running E-W along cz, y = 3.00..4.35)
    y_eave = y0 + 2.98
    y_ridge = y0 + 4.32
    rx0, rx1 = x0 - 0.22, x1 + 0.22
    rz0, rz1 = z0 - 0.22, z1 + 0.22
    # South roof slope
    mb.quad(
        "cn_steel",
        (rx0, y_ridge, cz), (rx0, y_eave, rz1), (rx1, y_eave, rz1), (rx1, y_ridge, cz),
        [(0.0, 0.0), (0.0, 1.5), ((rx1 - rx0) * 0.5, 1.5), ((rx1 - rx0) * 0.5, 0.0)],
    )
    # North roof slope
    mb.quad(
        "cn_steel",
        (rx1, y_ridge, cz), (rx1, y_eave, rz0), (rx0, y_eave, rz0), (rx0, y_ridge, cz),
        [(0.0, 0.0), (0.0, 1.5), ((rx1 - rx0) * 0.5, 1.5), ((rx1 - rx0) * 0.5, 0.0)],
    )
    # West & East brick gable triangles
    mb.tri("cn_brick", (x0 + 0.06, y_eave, z0 + 0.06), (x0 + 0.06, y_eave, z1 - 0.06), (x0 + 0.06, y_ridge, cz),
           [(0.0, 1.0), (2.0, 1.0), (1.0, 0.0)])
    mb.tri("cn_brick", (x1 - 0.06, y_eave, z1 - 0.06), (x1 - 0.06, y_eave, z0 + 0.06), (x1 - 0.06, y_ridge, cz),
           [(0.0, 1.0), (2.0, 1.0), (1.0, 0.0)])
    # Ridge steel ventilator cap
    mb.box("cn_steel", x0 + 1.0, y_ridge - 0.05, cz - 0.32, x1 - 1.0, y_ridge + 0.34, cz + 0.32, uv_scale=0.5)

    # Glowing amber loft windows along South & West walls
    win_xs = [x0 + 1.35, 0.5 * (x0 + x1), x1 - 1.35]
    for wx in win_xs:
        mb.quad("cn_lamp", (wx - 0.42, y0 + 1.85, z1 - 0.02), (wx + 0.42, y0 + 1.85, z1 - 0.02),
                (wx + 0.42, y0 + 2.55, z1 - 0.02), (wx - 0.42, y0 + 2.55, z1 - 0.02),
                [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)], color=(255, 238, 175))
        mb.quad("cn_lamp", (wx + 0.42, y0 + 1.85, z0 + 0.02), (wx - 0.42, y0 + 1.85, z0 + 0.02),
                (wx - 0.42, y0 + 2.55, z0 + 0.02), (wx + 0.42, y0 + 2.55, z0 + 0.02),
                [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)], color=(255, 238, 175))
    # West gable loft window
    mb.quad("cn_lamp", (x0 + 0.02, y0 + 2.05, cz - 0.45), (x0 + 0.02, y0 + 2.05, cz + 0.45),
            (x0 + 0.02, y0 + 2.75, cz + 0.45), (x0 + 0.02, y0 + 2.75, cz - 0.45),
            [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)], color=(255, 238, 175))

    # Wide timber cargo bay doors + steel lintel on door_side
    cx = 0.5 * (x0 + x1)
    if door_side == "south":
        mb.box("cn_wood", cx - 1.35, y0 + 0.45, z1 - 0.06, cx + 1.35, y0 + 2.05, z1 + 0.08, uv_scale=0.5)
        mb.box("cn_steel", cx - 1.50, y0 + 2.05, z1 - 0.08, cx + 1.50, y0 + 2.26, z1 + 0.24, uv_scale=0.5)
        # Timber loading dock step
        mb.box("cn_wood", cx - 1.85, y0, z1, cx + 1.85, y0 + 0.40, z1 + 0.35, uv_scale=0.5)
    else:  # north facing onto Shipyard Avenue
        mb.box("cn_wood", cx - 1.35, y0 + 0.45, z0 - 0.08, cx + 1.35, y0 + 2.05, z0 + 0.06, uv_scale=0.5)
        mb.box("cn_steel", cx - 1.50, y0 + 2.05, z0 - 0.24, cx + 1.50, y0 + 2.26, z0 + 0.08, uv_scale=0.5)
        mb.box("cn_wood", cx - 1.85, y0, z0 - 0.35, cx + 1.85, y0 + 0.40, z0, uv_scale=0.5)


def add_canalave_schooner(mb: MeshBuilder, cx: float, z_stern: float, z_bow: float) -> None:
    """Large detailed wooden Canalave Tall Schooner moored in the recessed Drydock Basin!
    Multi-tier cn_wood hull, aft cabin with lit cn_lamp portholes, twin masts, yardarms,
    cn_cable shrouds & stays, cn_bunting flags, stacked cn_cargo, and timber gangplank.
    """
    half_w = 1.95
    y_water = -0.52
    y_deck = 0.92
    z_mid_bow = z_bow - 1.65

    # 1. Lower & Upper Multi-Tier Wooden Hull
    # Main rectangular mid-body (z_stern .. z_mid_bow)
    mb.box("cn_wood", cx - half_w * 0.88, y_water, z_stern + 0.15, cx + half_w * 0.88, 0.20, z_mid_bow,
           uv_scale=0.5, color=(190, 175, 165))
    mb.box("cn_wood", cx - half_w, 0.20, z_stern, cx + half_w, y_deck, z_mid_bow, uv_scale=0.5)
    # Dark steel waterline rub-rail strake
    mb.box("cn_steel", cx - half_w - 0.06, 0.16, z_stern - 0.04, cx + half_w + 0.06, 0.32, z_mid_bow + 0.04,
           uv_scale=0.5)
    # Pointed tapered bow prism (z_mid_bow .. z_bow)
    bow_tip_low = (cx, y_water, z_bow)
    bow_tip_hi = (cx, y_deck + 0.28, z_bow + 0.25)
    bl_low = (cx - half_w, y_water, z_mid_bow)
    br_low = (cx + half_w, y_water, z_mid_bow)
    bl_hi = (cx - half_w, y_deck, z_mid_bow)
    br_hi = (cx + half_w, y_deck, z_mid_bow)
    # West & East bow planks + bow deck triangle
    mb.quad("cn_wood", bl_low, bow_tip_low, bow_tip_hi, bl_hi, [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)])
    mb.quad("cn_wood", bow_tip_low, br_low, br_hi, bow_tip_hi, [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)])
    mb.tri("cn_wood", bl_hi, bow_tip_hi, br_hi, [(0.0, 0.0), (0.5, 1.0), (1.0, 0.0)], color=(235, 225, 210))
    # Bowsprit spar jutting south over the harbor mouth
    mb.beam("cn_wood", (cx, y_deck + 0.15, z_mid_bow + 0.6), (cx, y_deck + 0.72, z_bow + 1.55), 0.11)

    # Raised gunwale rails around deck edges
    mb.box("cn_wood", cx - half_w, y_deck, z_stern, cx - half_w + 0.20, y_deck + 0.36, z_mid_bow, uv_scale=0.5)
    mb.box("cn_wood", cx + half_w - 0.20, y_deck, z_stern, cx + half_w, y_deck + 0.36, z_mid_bow, uv_scale=0.5)
    mb.box("cn_wood", cx - half_w, y_deck, z_stern, cx + half_w, y_deck + 0.42, z_stern + 0.24, uv_scale=0.5)

    # 2. Aft Quarterdeck & Captain's Cabin (z_stern .. z_stern + 2.45)
    zc0, zc1 = z_stern + 0.22, z_stern + 2.40
    mb.box("cn_wood", cx - 1.48, y_deck, zc0, cx + 1.48, y_deck + 1.25, zc1, uv_scale=0.5)
    mb.box("cn_steel", cx - 1.56, y_deck + 1.25, zc0 - 0.08, cx + 1.56, y_deck + 1.42, zc1 + 0.08, uv_scale=0.5)
    # Glowing amber cabin windows on East, West, and South faces
    for wz in (zc0 + 0.58, zc1 - 0.58):
        mb.quad("cn_lamp", (cx + 1.50, y_deck + 0.45, wz + 0.24), (cx + 1.50, y_deck + 0.45, wz - 0.24),
                (cx + 1.50, y_deck + 0.92, wz - 0.24), (cx + 1.50, y_deck + 0.92, wz + 0.24),
                [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)], color=(255, 240, 180))
        mb.quad("cn_lamp", (cx - 1.50, y_deck + 0.45, wz - 0.24), (cx - 1.50, y_deck + 0.45, wz + 0.24),
                (cx - 1.50, y_deck + 0.92, wz + 0.24), (cx - 1.50, y_deck + 0.92, wz - 0.24),
                [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)], color=(255, 240, 180))
    mb.quad("cn_lamp", (cx - 0.55, y_deck + 0.45, zc1 + 0.02), (cx + 0.55, y_deck + 0.45, zc1 + 0.02),
            (cx + 0.55, y_deck + 0.95, zc1 + 0.02), (cx - 0.55, y_deck + 0.95, zc1 + 0.02),
            [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)], color=(255, 240, 180))

    # 3. Stacked Maritime Cargo on Mid-Deck
    z_cargo = zc1 + 0.55
    mb.box("cn_cargo", cx - 1.15, y_deck, z_cargo, cx - 0.20, y_deck + 0.85, z_cargo + 0.95, uv_rect=(0.0, 0.0, 1.0, 1.0))
    mb.box("cn_cargo", cx + 0.15, y_deck, z_cargo + 0.10, cx + 1.05, y_deck + 0.78, z_cargo + 0.95, uv_rect=(0.0, 0.0, 1.0, 1.0))
    mb.box("cn_cargo", cx - 0.75, y_deck + 0.85, z_cargo + 0.15, cx + 0.15, y_deck + 1.52, z_cargo + 0.85, uv_rect=(0.0, 0.0, 1.0, 1.0))

    # 4. Twin Tall Masts, Yardarms, Furled Sails & Cable Shrouds
    z_main = zc1 + 1.35
    z_fore = z_mid_bow - 0.45
    y_main_top = 6.25
    y_fore_top = 5.55

    for mz, mtop, y1, y2, half_yard in [
        (z_main, y_main_top, 3.15, 4.75, 1.85),
        (z_fore, y_fore_top, 2.85, 4.25, 1.55),
    ]:
        # Tapered timber mast
        mb.box("cn_wood", cx - 0.15, y_deck, mz - 0.15, cx + 0.15, mtop - 1.2, mz + 0.15, uv_scale=0.5)
        mb.box("cn_wood", cx - 0.10, mtop - 1.2, mz - 0.10, cx + 0.10, mtop, mz + 0.10, uv_scale=0.5)
        # Crow's nest platform
        mb.box("cn_wood", cx - 0.36, y2 + 0.20, mz - 0.36, cx + 0.36, y2 + 0.42, mz + 0.36, uv_scale=1.0)
        # Horizontal yardarms + furled white canvas sail rolls
        for yy, hy in [(y1, half_yard), (y2, half_yard * 0.78)]:
            mb.beam("cn_wood", (cx - hy, yy, mz + 0.16), (cx + hy, yy, mz + 0.16), 0.075)
            mb.box("cn_lighthouse", cx - hy * 0.88, yy - 0.24, mz + 0.06, cx + hy * 0.88, yy + 0.04, mz + 0.34,
                   uv_rect=(0.15, 0.30, 0.85, 0.46), color=(248, 244, 232))
        # Port & Starboard standing cable shrouds
        for side in (-1.0, 1.0):
            mb.beam("cn_cable", (cx + side * (half_w - 0.12), y_deck + 0.25, mz - 0.35), (cx + side * 0.16, y2 + 0.25, mz), 0.04)
            mb.beam("cn_cable", (cx + side * (half_w - 0.12), y_deck + 0.25, mz + 0.35), (cx + side * 0.16, y2 + 0.25, mz), 0.04)

    # Fore-and-aft stays + festive nautical bunting lines between masts, stern & bowsprit!
    mb.beam("cn_cable", (cx, y_deck + 1.4, zc0 + 0.2), (cx, y_main_top - 0.15, z_main), 0.045)
    mb.beam("cn_cable", (cx, y_main_top - 0.15, z_main), (cx, y_fore_top - 0.15, z_fore), 0.045)
    mb.beam("cn_cable", (cx, y_fore_top - 0.15, z_fore), (cx, y_deck + 0.72, z_bow + 1.50), 0.045)
    add_bunting_line(mb, (cx, y_deck + 1.5, zc0 + 0.3), (cx, y_main_top - 0.25, z_main), sag=0.18, segs=3, drop=0.52)
    add_bunting_line(mb, (cx, y_main_top - 0.25, z_main), (cx, y_fore_top - 0.25, z_fore), sag=0.18, segs=3, drop=0.52)
    add_bunting_line(mb, (cx, y_fore_top - 0.25, z_fore), (cx, y_deck + 0.78, z_bow + 1.35), sag=0.18, segs=3, drop=0.50)

    # Warm masthead & stern lanterns + wooden gangplank to East Quay (x = 18.0)
    mb.box("cn_lamp", cx - 0.14, y_main_top, z_main - 0.14, cx + 0.14, y_main_top + 0.30, z_main + 0.14,
           uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 240, 180))
    mb.box("cn_lamp", cx - 0.14, y_deck + 1.42, zc0 + 0.12, cx + 0.14, y_deck + 1.72, zc0 + 0.40,
           uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 240, 180))
    # Gangplank bridging starboard hull to the east drydock quay
    mb.quad(
        "cn_wood",
        (cx + half_w - 0.15, y_deck, zc1 - 0.35), (cx + half_w - 0.15, y_deck, zc1 + 0.45),
        (18.15, 0.06, zc1 + 0.45), (18.15, 0.06, zc1 - 0.35),
        [(0.0, 0.0), (0.0, 1.0), (1.5, 1.0), (1.5, 0.0)],
    )


def add_shipyard_gantry(mb: MeshBuilder, x_west: float, x_east: float, cz: float, y0: float = 0.0) -> None:
    """Overhead riveted-steel & timber Shipyard Gantry Crane spanning the Drydock Basin!
    Legs sit strictly on blocked tiles at x_west and x_east; bridge beam sits at y = 4.6..5.3.
    """
    y_beam = y0 + 4.70
    # Sturdy A-frame legs on west & east sides
    for px in (x_west, x_east):
        mb.box("cn_stone", px - 0.42, y0, cz - 0.85, px + 0.42, y0 + 0.40, cz + 0.85, uv_scale=0.5)
        mb.beam("cn_steel", (px, y0 + 0.35, cz - 0.65), (px, y_beam + 0.1, cz - 0.18), 0.16)
        mb.beam("cn_steel", (px, y0 + 0.35, cz + 0.65), (px, y_beam + 0.1, cz + 0.18), 0.16)
        # Cross truss panel between A-frame legs
        mb.quad("cn_truss", (px, y0 + 1.4, cz - 0.48), (px, y0 + 1.4, cz + 0.48),
                (px, y0 + 3.4, cz + 0.30), (px, y0 + 3.4, cz - 0.30),
                [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)])
        # Industrial work floodlamp mounted on leg
        mb.box("cn_lamp", px - 0.18, y_beam - 0.55, cz + 0.32, px + 0.18, y_beam - 0.22, cz + 0.52,
               uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 240, 185))

    # Overhead double-girder steel lattice bridge spanning west -> east
    mb.box("cn_steel", x_west - 0.65, y_beam + 0.45, cz - 0.42, x_east + 0.65, y_beam + 0.72, cz + 0.42, uv_scale=0.5)
    mb.box("cn_steel", x_west - 0.65, y_beam - 0.10, cz - 0.42, x_east + 0.65, y_beam + 0.08, cz + 0.42, uv_scale=0.5)
    span_u = (x_east - x_west) * 0.5
    mb.quad("cn_truss", (x_west - 0.5, y_beam + 0.05, cz + 0.42), (x_east + 0.5, y_beam + 0.05, cz + 0.42),
            (x_east + 0.5, y_beam + 0.48, cz + 0.42), (x_west - 0.5, y_beam + 0.48, cz + 0.42),
            [(0.0, 1.0), (span_u, 1.0), (span_u, 0.0), (0.0, 0.0)])
    mb.quad("cn_truss", (x_east + 0.5, y_beam + 0.05, cz - 0.42), (x_west - 0.5, y_beam + 0.05, cz - 0.42),
            (x_west - 0.5, y_beam + 0.48, cz - 0.42), (x_east + 0.5, y_beam + 0.48, cz - 0.42),
            [(0.0, 1.0), (span_u, 1.0), (span_u, 0.0), (0.0, 0.0)])

    # Hoist trolley & suspended cargo sling dangling over the quay-side drydock edge
    hx = x_east - 2.25
    mb.box("cn_steel", hx - 0.55, y_beam - 0.32, cz - 0.48, hx + 0.55, y_beam - 0.02, cz + 0.48, uv_scale=0.5)
    mb.beam("cn_cable", (hx - 0.18, y_beam - 0.30, cz), (hx - 0.18, y_beam - 1.55, cz), 0.04)
    mb.beam("cn_cable", (hx + 0.18, y_beam - 0.30, cz), (hx + 0.18, y_beam - 1.55, cz), 0.04)
    mb.box("cn_cargo", hx - 0.45, y_beam - 2.25, cz - 0.42, hx + 0.45, y_beam - 1.50, cz + 0.42,
           uv_rect=(0.0, 0.0, 1.0, 1.0))


def add_channel_beacon(mb: MeshBuilder, cx: float, cz: float, y_base: float = -0.55) -> None:
    """Maritime channel red/green harbor beacon tower at the West Sunset Pier tip."""
    # Heavy stone & timber dolphin foundation rising out of the sea
    mb.box("cn_stone", cx - 0.65, y_base, cz - 0.65, cx + 0.65, 0.35, cz + 0.65, uv_scale=0.5)
    # Red-and-white striped beacon pedestal
    mb.box("cn_lighthouse", cx - 0.42, 0.35, cz - 0.42, cx + 0.42, 2.35, cz + 0.42, uv_rect=(0.0, 0.0, 1.0, 1.0))
    # Steel lantern gallery
    mb.box("cn_steel", cx - 0.56, 2.35, cz - 0.56, cx + 0.56, 2.52, cz + 0.56, uv_scale=1.0)
    # Emissive port-red / starboard-emerald split maritime channel beacon lantern!
    mb.box("cn_beacon", cx - 0.38, 2.52, cz - 0.38, cx + 0.38, 3.22, cz + 0.38,
           faces="south,north,west,east", uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 255, 255))
    # Cap & lightning finial
    mb.box("cn_steel", cx - 0.48, 3.22, cz - 0.48, cx + 0.48, 3.34, cz + 0.48, uv_scale=1.0)
    mb.pyramid("cn_steel", cx, 3.34, cz, 0.42, 0.42, 0.55)


# ---------------------------------------------------------------------------
# Chunk (0, 22) — MAP_682: West Harbor Park & Maritime Market Quarter
# ---------------------------------------------------------------------------

def build_chunk_682() -> tuple[bytes, list[list[int]], dict]:
    mb = MeshBuilder()

    # 1. Full animated sea_lm37 base + western ocean apron past col 0 (ZERO black edge!)
    add_sea_plane(mb, -16, 704, 32, 736, y=-0.50)

    # Coastal breakwater boulders in outer West & North ocean
    add_breakwater_rock(mb, 4.5, 705.2, rx=1.25, rz=0.95, h=0.80)
    add_breakwater_rock(mb, 3.6, 715.5, rx=1.35, rz=1.10, h=0.95)
    add_breakwater_rock(mb, 5.2, 728.8, rx=1.15, rz=1.00, h=0.75)

    # 2. Harbor Landmass (x = 8..32, z = 707..736, y = 0.00)
    # Dressed stone seawall on West (x = 8.0) and North (z = 707.0)
    add_seawall_segment(mb, 8.0, 707.0, 8.0, 736.0, facing="west")
    add_seawall_segment(mb, 8.0, 707.0, 32.0, 707.0, facing="north")

    # Base ground surfaces (100% tile coverage over [8..32] x [707..736]):
    # - North-West Pine Park base lawn (x = 8..29, z = 707..719)
    add_tiled_ground(mb, "ngrass_cn", 8.0, 707.0, 29.0, 719.0, y=0.0, uv_scale=0.5)
    # - East evergreen pine border lawn (x = 29..32, z = 707..736)
    add_tiled_ground(mb, "ngrass_cn", 29.0, 707.0, 32.0, 736.0, y=0.0, uv_scale=0.5)
    # - Grand Maritime Market Square slate plaza (x = 8..29, z = 719..736)
    add_tiled_ground(mb, "cn_plaza", 8.0, 719.0, 29.0, 736.0, y=0.0, uv_scale=0.5)

    # Walkable brick promenades & park paths (y = 0.015 crisp inlay over grass/plaza):
    # - North waterfront brick esplanade & Gateway 1 boulevard (x = 8.35..32.0, z = 708.0..712.0)
    add_tiled_ground(mb, "cn_brick", 8.35, 708.0, 32.0, 712.0, y=0.015, uv_scale=0.5)
    # - West harbor seawall promenade (x = 8.35..11.5, z = 712.0..735.0)
    add_tiled_ground(mb, "cn_brick", 8.35, 712.0, 11.5, 735.0, y=0.015, uv_scale=0.5)
    # - Park central N-S path (x = 15.0..18.0, z = 712.0..719.5)
    add_tiled_ground(mb, "cn_brick", 15.0, 712.0, 18.0, 719.5, y=0.015, uv_scale=0.5)
    # - Park mid E-W winding path (x = 11.5..29.0, z = 715.0..717.5)
    add_tiled_ground(mb, "cn_brick", 11.5, 715.0, 29.0, 717.5, y=0.015, uv_scale=0.5)
    # - East park avenue (x = 24.0..29.0, z = 712.0..719.5)
    add_tiled_ground(mb, "cn_brick", 24.0, 712.0, 29.0, 719.5, y=0.015, uv_scale=0.5)
    # - Gateway 2 brick boulevard (x = 27.0..32.0, z = 732.0..735.0)
    add_tiled_ground(mb, "cn_brick", 27.0, 732.0, 32.0, 735.0, y=0.015, uv_scale=0.5)
    # - Grand North-South Promenade avenue border leading into MAP_683 (x = 12.0..25.0, z = 732.0..736.0)
    add_tiled_ground(mb, "cn_brick", 12.0, 732.0, 25.0, 736.0, y=0.015, uv_scale=0.5)
    # - Market Square central brick framing runners (N-S through clocktower axis & E-W)
    add_tiled_ground(mb, "cn_brick", 18.0, 719.0, 22.0, 732.0, y=0.012, uv_scale=0.5)
    add_tiled_ground(mb, "cn_brick", 11.5, 724.5, 28.5, 727.5, y=0.012, uv_scale=0.5)

    # 3. Seawall Wooden Railings, Bollards & Streetlamps along North (z=707) & West (x=8)
    add_wooden_railing(mb, 8.20, 707.25, 29.0, 707.25, 0.04)
    add_wooden_railing(mb, 8.20, 707.25, 8.20, 735.85, 0.04)
    for bx in (10.5, 16.5, 22.5, 27.5):
        add_bollard(mb, bx, 0.04, 707.62)
    for bz in (711.5, 718.5, 725.5, 732.5):
        add_bollard(mb, 8.58, 0.04, bz)
    for lx in (13.5, 19.5, 25.5):
        add_harbor_lamp(mb, lx, 0.04, 707.55, height=2.55)
    for lz in (714.5, 722.5, 729.5):
        add_harbor_lamp(mb, 8.55, 0.04, lz, height=2.55)

    # 4. North-West Pine Park Groves, Reading Gazebos & Park Benches
    # Grove A: blocked (12..14, 712..714) — lush pine cluster + stone border curb
    mb.box("cn_stone", 12.04, 0.0, 712.04, 14.96, 0.14, 714.96, uv_scale=0.5, faces="south,north,west,east")
    add_pine_tree(mb, 12.85, 0.0, 712.85, scale=1.02)
    add_pine_tree(mb, 14.15, 0.0, 713.25, scale=0.92)
    add_pine_tree(mb, 13.35, 0.0, 714.15, scale=0.90)

    # Grove B: blocked (18..23, 712..714) — Wrought-iron & Ivy Reading Gazebo + flanking pines!
    add_ivy_gazebo(mb, 19.12, 712.12, 22.88, 714.88, y0=0.0)
    add_pine_tree(mb, 18.55, 0.0, 713.45, scale=0.92)
    add_pine_tree(mb, 23.45, 0.0, 713.45, scale=0.92)

    # Grove C: blocked (12..14, 718) & Grove D: blocked (18..22, 718) — Park-to-Market transition planters!
    mb.box("cn_stone", 12.04, 0.0, 718.04, 14.96, 0.18, 718.96, uv_scale=0.5)
    add_pine_tree(mb, 12.8, 0.16, 718.5, scale=0.86)
    add_harbor_bench(mb, 14.1, 0.16, 718.5, "north")

    mb.box("cn_stone", 18.04, 0.0, 718.04, 22.96, 0.18, 718.96, uv_scale=0.5)
    add_pine_tree(mb, 18.85, 0.16, 718.5, scale=0.88)
    add_harbor_lamp(mb, 20.4, 0.16, 718.5, height=2.35)
    add_harbor_bench(mb, 22.0, 0.16, 718.5, "north")

    # East park bench tucked strictly inside blocked (28, 713..714)
    add_harbor_bench(mb, 28.5, 0.0, 714.0, "west")

    # 5. Central Canalave Harbor Clocktower / Compass Pavilion (blocked x=18..21, z=724..727)
    add_harbor_clocktower(mb, 18.0, 724.0, 22.0, 728.0, y0=0.0)

    # 6. Four Colorful Gen 5 Waterfront Market Stalls around the Market Square edges
    # Stall 1 (NW — Red/White Maritime Fishmonger): blocked x=12..14, z=721..722
    add_market_stall(mb, 12.05, 721.05, 14.95, 722.95, facing="south",
                     awning_color=(255, 220, 215), awning_mat="cn_lighthouse")
    # Stall 2 (NE — Warm Terracotta Spice & Tea Merchant): blocked x=25..27, z=721..722
    add_market_stall(mb, 25.05, 721.05, 27.95, 722.95, facing="south",
                     awning_color=(255, 235, 195), awning_mat="cn_brick")
    # Stall 3 (SW — Azure Sail & Rope Chandler): blocked x=12..14, z=729..730
    add_market_stall(mb, 12.05, 729.05, 14.95, 730.95, facing="north",
                     awning_color=(185, 220, 255), awning_mat="cn_lighthouse")
    # Stall 4 (SE — Harbor Bakery & Lanterns): blocked x=25..27, z=729..730
    add_market_stall(mb, 25.05, 729.05, 27.95, 730.95, facing="north",
                     awning_color=(255, 238, 175), awning_mat="cn_skyline")

    # Festive overhead market bunting strung high above the Market Square (y = 3.5..4.0)
    add_bunting_line(mb, (14.8, 3.65, 722.2), (18.4, 3.85, 724.5), sag=0.26, segs=3, drop=0.58)
    add_bunting_line(mb, (25.2, 3.65, 722.2), (21.6, 3.85, 724.5), sag=0.26, segs=3, drop=0.58)
    add_bunting_line(mb, (14.8, 3.65, 729.8), (18.4, 3.85, 727.5), sag=0.26, segs=3, drop=0.58)
    add_bunting_line(mb, (25.2, 3.65, 729.8), (21.6, 3.85, 727.5), sag=0.26, segs=3, drop=0.58)
    # Tall timber bunting masts tucked cleanly on the inner blocked stall corners
    for mx, mz in [(14.8, 722.2), (25.2, 722.2), (14.8, 729.8), (25.2, 729.8)]:
        mb.box("cn_steel", mx - 0.08, 2.0, mz - 0.08, mx + 0.08, 3.78, mz + 0.08, uv_scale=1.0)

    # Market Square perimeter streetlamps (on blocked tiles!)
    add_harbor_lamp(mb, 11.5, 0.0, 735.4, height=2.55)
    add_harbor_lamp(mb, 25.5, 0.0, 735.4, height=2.55)
    add_harbor_lamp(mb, 28.5, 0.0, 725.5, height=2.55)

    # 7. East Evergreen Pine Border (x = 29..31) & Stone/Steel Gateway Arches 1 & 2
    # Gateway 1 (z = 708..711): arch pillars at z=707.5 & z=712.5
    add_gateway_arch(mb, 30.2, 707.5, 712.5, y0=0.0)
    # Gateway 2 (z = 732..734): arch pillars at z=731.5 & z=735.5
    add_gateway_arch(mb, 30.2, 731.5, 735.5, y0=0.0)

    # Dense evergreen pines along blocked east border (skipping Gateways 1 & 2)
    east_pines = [
        (29.6, 714.0, 1.06), (31.0, 714.6, 1.00),
        (29.8, 716.8, 1.04), (31.1, 717.5, 0.96),
        (29.5, 719.6, 1.08), (31.0, 720.4, 1.02),
        (29.7, 722.4, 1.04), (31.1, 723.2, 0.98),
        (29.6, 725.2, 1.08), (31.0, 726.0, 1.02),
        (29.7, 728.0, 1.06), (31.1, 728.8, 0.98),
        (29.6, 730.2, 0.96),
    ]
    for px, pz, sc in east_pines:
        add_pine_tree(mb, px, 0.0, pz, scale=sc)

    # South transition flank planters at z=735 outside the x=12..24 Promenade
    mb.box("cn_stone", 8.5, 0.0, 735.0, 11.9, 0.22, 736.0, uv_scale=0.5)
    add_pine_tree(mb, 10.0, 0.20, 735.5, scale=0.88)
    mb.box("cn_stone", 25.1, 0.0, 735.0, 29.4, 0.22, 736.0, uv_scale=0.5)
    add_pine_tree(mb, 27.6, 0.20, 735.5, scale=0.88)

    # 8. Build Permissions Grid (32x32: perms[lz][lx], lx = x, lz = z - 704)
    perms = [[PERM_WATER for _ in range(32)] for _ in range(32)]
    # Make all harbor land walkable first (x = 9..28, z = 708..734)
    for wz in range(708, 735):
        for wx in range(9, 29):
            perms[wz - 704][wx] = PERM_WALK
    # Seawall coping border: x = 8 (z=707..735) and z = 707 (x=8..31)
    for wz in range(707, 736):
        perms[wz - 704][8] = PERM_BLOCK
    for wx in range(8, 32):
        perms[707 - 704][wx] = PERM_BLOCK
    # East pine border: x = 29..31, z = 707..735 -> blocked EXCEPT Gateways 1 & 2
    for wz in range(707, 736):
        for wx in range(29, 32):
            perms[wz - 704][wx] = PERM_BLOCK
    # Open Gateway 1 (x = 29..31, z = 708..711)
    for wz in range(708, 712):
        for wx in range(29, 32):
            perms[wz - 704][wx] = PERM_WALK
    # Open Gateway 2 (x = 29..31, z = 732..734)
    for wz in range(732, 735):
        for wx in range(29, 32):
            perms[wz - 704][wx] = PERM_WALK
    # South edge (z = 735): North-South Promenade x = 12..24 walkable, flanks blocked
    for wx in range(9, 29):
        perms[735 - 704][wx] = PERM_WALK if 12 <= wx <= 24 else PERM_BLOCK

    # Block interior park groves, gazebos, clocktower, stalls & accent fixtures
    blocked_rects = [
        (12, 712, 14, 714),  # Pine Grove A
        (18, 712, 23, 714),  # Reading Gazebo + flanking pines
        (12, 718, 14, 718),  # Grove C planter/bench
        (18, 718, 22, 718),  # Grove D planter/lamp/bench
        (28, 713, 28, 714),  # East park bench
        (28, 725, 28, 725),  # East market lamp
        (18, 724, 21, 727),  # Central Harbor Clocktower (4x4)
        (12, 721, 14, 722),  # Market Stall 1 (NW)
        (25, 721, 27, 722),  # Market Stall 2 (NE)
        (12, 729, 14, 730),  # Market Stall 3 (SW)
        (25, 729, 27, 730),  # Market Stall 4 (SE)
    ]
    for rx0, rz0, rx1, rz1 in blocked_rects:
        for wz in range(rz0, rz1 + 1):
            for wx in range(rx0, rx1 + 1):
                perms[wz - 704][wx] = PERM_BLOCK

    # 9. Non-Overlapping BDHC Height Grid (land = 1.0, ocean = 0.5)
    hgrid: list[list[float | None]] = [[0.5 for _ in range(32)] for _ in range(32)]
    for wz in range(707, 736):
        for wx in range(8, 32):
            hgrid[wz - 704][wx] = 1.0
    bdhc_dict = mapdata.build_bdhc(merge_non_overlapping_bdhc(hgrid, []))
    for wx, wz, exp_h in [
        (31, 709, 1.0),
        (31, 733, 1.0),
        (18, 735, 1.0),
        (15, 724, 1.0),
        (4, 720, 0.5),
        (16, 705, 0.5),
    ]:
        tx, tz = mapdata.tile_centre(wx, wz - 704)
        got = mapdata.height_at(bdhc_dict, tx, tz) / 65536.0
        assert abs(got - exp_h) < 0.05, f"MAP_682 BDHC ({wx},{wz}): got {got:.3f}, exp {exp_h:.3f}"

    # 10. Compile NSBMD & pack map_data_682.bin
    mesh_doc = {
        "name": "canalave_west_market",
        "origin_tile": list(CH682_ORIGIN),
        "materials": make_west_materials(set(mb.meshes.keys())),
        "meshes": list(mb.meshes.values()),
    }
    model = nsbmd.mesh_to_model(mesh_doc, CH682_ORIGIN, name="map_data_682", pos_scale=0x80000)
    bmd_bytes = nsbmd.build_bmd([model])
    perm_bytes = mapdata.write_permissions(perms)
    props_bytes = mapdata.write_props([])
    bdhc_bytes = mapdata.write_bdhc(bdhc_dict)
    packed = mapdata.pack(perm_bytes, props_bytes, bmd_bytes, bdhc_bytes)

    polys = sum(len(me["tris"]) + len(me["quads"]) for me in mb.meshes.values())
    stats = {"polys": polys, "bmd_bytes": len(bmd_bytes), "total_bytes": len(packed), "mats": len(mesh_doc["materials"])}
    return packed, perms, stats


# ---------------------------------------------------------------------------
# Chunk (0, 23) — MAP_683: West Shipyard, Drydock Quay & Sunset Pier
# ---------------------------------------------------------------------------

def build_chunk_683() -> tuple[bytes, list[list[int]], dict]:
    mb = MeshBuilder()

    # 1. Full animated sea_lm37 ocean base + western ocean apron past col 0 (ZERO black edge!)
    add_sea_plane(mb, -16, 736, 32, 768, y=-0.50)

    # Coastal breakwater boulders along West & South sea so there is ZERO abrupt edge
    add_breakwater_rock(mb, 3.4, 739.5, rx=1.20, rz=1.05, h=0.80)
    add_breakwater_rock(mb, 2.8, 756.5, rx=1.35, rz=1.10, h=0.95)
    add_breakwater_rock(mb, 6.8, 761.2, rx=1.30, rz=0.95, h=0.85)
    add_breakwater_rock(mb, 19.5, 761.8, rx=1.45, rz=1.05, h=0.92)
    add_breakwater_rock(mb, 26.8, 760.5, rx=1.35, rz=1.00, h=0.88)
    add_breakwater_rock(mb, 12.2, 764.0, rx=1.20, rz=0.90, h=0.72)

    # 2. Stone Shipyard Quay (x = 9..32, z = 736..757) MINUS Recessed Drydock Basin (x = 10..18, z = 748..757)
    # Seamless stone corner buttress at (8..9, 736..737) bridging MAP_682's x=8.0 seawall to MAP_683's x=9.0 quay
    mb.box("cn_stone", 8.0, -0.55, 736.0, 9.0, 0.0, 737.2, uv_scale=0.5)

    # Quay ground surfaces (100% tile coverage over quay footprint x=9..32, z=736..758 minus drydock):
    # - North Shipyard Apron & Avenue (x = 9..29, z = 736..748)
    add_tiled_ground(mb, "cn_plaza", 9.0, 736.0, 29.0, 748.0, y=0.0, uv_scale=0.5)
    # - West Drydock Jetty Finger (x = 9..10, z = 748..758)
    add_tiled_ground(mb, "cn_stone", 9.0, 748.0, 10.0, 758.0, y=0.0, uv_scale=0.5)
    # - East Shipyard Quay & South Esplanade (x = 18..29, z = 748..758)
    add_tiled_ground(mb, "cn_plaza", 18.0, 748.0, 29.0, 758.0, y=0.0, uv_scale=0.5)
    # - East evergreen pine border lawn (x = 29..32, z = 736..758)
    add_tiled_ground(mb, "ngrass_cn", 29.0, 736.0, 32.0, 758.0, y=0.0, uv_scale=0.5)

    # Crisp brick avenues (y = 0.015 inlay) guiding the eye from Gateway 3 -> Sunset Pier & North Promenade!
    # - North-South Promenade arrival (x = 12..25, z = 736..738) and west avenue down to Shipyard Avenue (x = 11..18, z = 738..748)
    add_tiled_ground(mb, "cn_brick", 12.0, 736.0, 25.0, 738.0, y=0.015, uv_scale=0.5)
    add_tiled_ground(mb, "cn_brick", 12.0, 738.0, 18.0, 748.0, y=0.015, uv_scale=0.5)
    # - East-West Main Shipyard Boulevard connecting Gateway 3 (x=31, z=743..745) straight to Sunset Pier (x=9, z=746..748)
    add_tiled_ground(mb, "cn_brick", 9.0, 743.0, 32.0, 747.5, y=0.015, uv_scale=0.5)
    # - South Breakwater Esplanade behind South Warehouse (x = 18..29, z = 754..757.2)
    add_tiled_ground(mb, "cn_brick", 18.0, 754.0, 29.0, 757.2, y=0.015, uv_scale=0.5)

    # Dressed stone seawalls around outer quay & inner drydock slipway
    add_seawall_segment(mb, 9.0, 736.0, 9.0, 746.0, facing="west")
    add_seawall_segment(mb, 9.0, 751.0, 9.0, 758.0, facing="west")
    add_seawall_segment(mb, 9.0, 758.0, 10.0, 758.0, facing="south")
    add_seawall_segment(mb, 18.0, 758.0, 32.0, 758.0, facing="south")
    # Recessed Drydock Basin inner stone walls (x = 10..18, z = 748..758)
    add_seawall_segment(mb, 10.0, 748.0, 18.0, 748.0, facing="south")
    add_seawall_segment(mb, 10.0, 748.0, 10.0, 758.0, facing="east")
    add_seawall_segment(mb, 18.0, 748.0, 18.0, 758.0, facing="west")
    # Timber rub-fenders along inner drydock walls
    for fz in (749.5, 752.0, 754.5, 756.5):
        mb.box("cn_wood", 9.95, -0.45, fz - 0.14, 10.14, 0.05, fz + 0.14, uv_scale=1.0)
        mb.box("cn_wood", 17.86, -0.45, fz - 0.14, 18.05, 0.05, fz + 0.14, uv_scale=1.0)

    # Safety wooden harbor railings, bollards & lamps strictly on blocked seawall/coping rows!
    add_wooden_railing(mb, 9.20, 736.15, 9.20, 746.05, 0.04)
    add_wooden_railing(mb, 9.20, 750.95, 9.20, 757.75, 0.04)
    add_wooden_railing(mb, 10.12, 748.14, 17.86, 748.14, 0.04)
    add_wooden_railing(mb, 17.86, 748.14, 17.86, 750.25, 0.04)
    add_wooden_railing(mb, 17.86, 752.35, 17.86, 757.75, 0.04)
    add_wooden_railing(mb, 18.05, 757.75, 29.0, 757.75, 0.04)
    for bz in (738.5, 742.5, 754.2, 756.8):
        add_bollard(mb, 9.52, 0.04, bz)
    for bx in (19.5, 23.5, 27.5):
        add_bollard(mb, bx, 0.04, 757.42)

    # 3. Walkable Timber-and-Stone West Sunset Pier (x = 4..9, z = 746..750)
    # Stone abutment trim + warm cedar timber boardwalk deck (y = 0.00)
    mb.box("cn_stone", 8.65, -0.55, 746.0, 9.25, 0.02, 751.0, uv_scale=0.5)
    add_tiled_ground(mb, "cn_wood", 4.0, 746.0, 9.0, 751.0, y=0.0, uv_scale=0.5, step=2.5)
    # Heavy cedar side stringer beams & pier pilings plunging into the sea
    mb.box("cn_wood", 3.92, -0.22, 745.92, 9.05, 0.04, 746.20, uv_scale=0.5)
    mb.box("cn_wood", 3.92, -0.22, 750.80, 9.05, 0.04, 751.08, uv_scale=0.5)
    mb.box("cn_wood", 3.92, -0.22, 745.92, 4.10, 0.04, 751.08, uv_scale=0.5)
    for px in (4.15, 5.75, 7.35, 8.75):
        for pz in (746.08, 750.92):
            mb.box("cn_wood", px - 0.16, -0.60, pz - 0.16, px + 0.16, 0.18, pz + 0.16, uv_scale=0.5)
    # Pier timber safety railings along North (z=746.18), South (z=750.82), and West tip outer beam (x=3.88)
    add_wooden_railing(mb, 3.88, 746.18, 9.18, 746.18, 0.02)
    add_wooden_railing(mb, 3.88, 750.82, 9.18, 750.82, 0.02)
    add_wooden_railing(mb, 3.88, 746.18, 3.88, 750.82, 0.02)
    # Warm harbor lamps & sunset viewing bench on blocked pier edges (z=746 & z=750)
    add_harbor_lamp(mb, 5.2, 0.02, 746.45, height=2.45)
    add_harbor_lamp(mb, 7.8, 0.02, 746.45, height=2.45)
    add_harbor_lamp(mb, 5.2, 0.02, 750.55, height=2.45)
    add_harbor_lamp(mb, 7.8, 0.02, 750.55, height=2.45)
    add_harbor_bench(mb, 6.5, 0.02, 746.55, "north")
    # Iconic Red/Green Maritime Channel Beacon Tower standing right off the West Sunset Pier tip!
    add_channel_beacon(mb, 3.05, 748.50, y_base=-0.58)

    # 4. Moored Tall Canalave Schooner inside the Recessed Drydock Basin (x = 10..17, z = 748..756)
    add_canalave_schooner(mb, cx=13.95, z_stern=748.65, z_bow=756.15)

    # 5. Overhead Shipyard Steel Gantry Crane straddling the Drydock & East Quay!
    # West leg sits on blocked West Jetty Finger (9, 752..753); East leg sits on blocked cargo pad (19, 752..753)
    add_shipyard_gantry(mb, x_west=9.50, x_east=19.45, cz=752.85, y0=0.0)

    # 6. Two Authentic Gen 5 Red-Brick Port Warehouses & Cargo Loading Docks
    # North Port Warehouse: blocked x = 20..27, z = 738..742 (doors facing south onto Shipyard Avenue!)
    add_brick_warehouse(mb, 20.14, 738.14, 27.86, 742.55, door_side="south", y0=0.0)
    # Cargo stacks tucked on blocked pad (19, 739..741) beside North Warehouse
    mb.box("cn_cargo", 19.08, 0.0, 739.10, 19.92, 0.85, 739.95, uv_rect=(0.0, 0.0, 1.0, 1.0))
    mb.box("cn_cargo", 19.08, 0.0, 740.05, 19.92, 0.85, 740.95, uv_rect=(0.0, 0.0, 1.0, 1.0))
    mb.box("cn_cargo", 19.16, 0.85, 739.55, 19.86, 1.55, 740.45, uv_rect=(0.0, 0.0, 1.0, 1.0))
    mb.box("cn_cargo", 19.08, 0.0, 741.08, 19.92, 0.72, 741.90, uv_rect=(0.0, 0.0, 1.0, 1.0))

    # South Port Warehouse: blocked x = 20..27, z = 748..753 (doors facing north onto Shipyard Avenue!)
    add_brick_warehouse(mb, 20.14, 748.45, 27.86, 753.86, door_side="north", y0=0.0)
    # Cargo stacks on blocked pad (19, 749..751) beside South Warehouse
    mb.box("cn_cargo", 19.08, 0.0, 749.08, 19.92, 0.85, 749.92, uv_rect=(0.0, 0.0, 1.0, 1.0))
    mb.box("cn_cargo", 19.08, 0.0, 750.05, 19.92, 0.85, 750.92, uv_rect=(0.0, 0.0, 1.0, 1.0))
    mb.box("cn_cargo", 19.15, 0.85, 749.45, 19.85, 1.52, 750.35, uv_rect=(0.0, 0.0, 1.0, 1.0))
    mb.box("cn_cargo", 19.12, 0.0, 751.08, 19.88, 0.72, 751.85, uv_rect=(0.0, 0.0, 1.0, 1.0))

    # Warm industrial harbor lamps framing Shipyard Avenue, Drydock & South Esplanade (strictly on blocked tiles!)
    add_harbor_lamp(mb, 11.5, 0.0, 736.5, height=2.55)
    add_harbor_lamp(mb, 25.5, 0.0, 736.5, height=2.55)
    add_harbor_lamp(mb, 9.5, 0.0, 741.5, height=2.55)
    add_harbor_lamp(mb, 28.5, 0.0, 741.5, height=2.55)
    add_harbor_lamp(mb, 28.5, 0.0, 747.5, height=2.55)
    add_harbor_lamp(mb, 21.5, 0.0, 757.45, height=2.55)
    add_harbor_lamp(mb, 26.5, 0.0, 757.45, height=2.55)

    # Festive maritime bunting strung high over the North-South Promenade arrival (y = 3.6..4.0)
    add_bunting_line(mb, (11.5, 3.65, 737.0), (19.5, 3.85, 738.5), sag=0.25, segs=4, drop=0.58)

    # 7. East Evergreen Pine Border (x = 29..31, z = 736..757) & Gateway 3 Arch (z = 743..745)
    add_gateway_arch(mb, 30.2, 742.5, 746.5, y0=0.0)
    east_pines = [
        (29.6, 737.2, 1.05), (31.0, 737.8, 0.98),
        (29.8, 739.8, 1.06), (31.1, 740.6, 1.00),
        (29.6, 748.4, 1.08), (31.0, 749.2, 1.02),
        (29.8, 751.2, 1.04), (31.1, 752.0, 0.98),
        (29.6, 754.0, 1.06), (31.0, 754.8, 1.00),
        (29.8, 756.2, 0.96),
    ]
    for px, pz, sc in east_pines:
        add_pine_tree(mb, px, 0.0, pz, scale=sc)

    # North flank planters at z=736 outside the x=12..24 Promenade (mirroring MAP_682 z=735!)
    mb.box("cn_stone", 9.0, 0.0, 736.0, 11.9, 0.22, 736.96, uv_scale=0.5)
    add_pine_tree(mb, 10.3, 0.20, 736.5, scale=0.88)
    mb.box("cn_stone", 25.1, 0.0, 736.0, 29.4, 0.22, 736.96, uv_scale=0.5)
    add_pine_tree(mb, 27.6, 0.20, 736.5, scale=0.88)

    # 8. Build Permissions Grid (32x32: perms[lz][lx], lx = x, lz = z - 736)
    perms = [[PERM_WATER for _ in range(32)] for _ in range(32)]

    # Main Quay walkable ground:
    # - North Shipyard Apron & Boulevard (x = 10..28, z = 737..747)
    for wz in range(737, 748):
        for wx in range(10, 29):
            perms[wz - 736][wx] = PERM_WALK
    # - East Quay & South Esplanade (x = 18..28, z = 748..756)
    for wz in range(748, 757):
        for wx in range(18, 29):
            perms[wz - 736][wx] = PERM_WALK
    # - North Promenade Seam (z = 736): x = 12..24 walkable, flanks blocked
    for wx in range(9, 29):
        perms[736 - 736][wx] = PERM_WALK if 12 <= wx <= 24 else PERM_BLOCK
    # - West Seawall & Jetty Finger (x = 9, z = 736..756): blocked EXCEPT Pier entrance (z = 747..749)!
    for wz in range(736, 757):
        perms[wz - 736][9] = PERM_BLOCK
    # - West Sunset Pier (x = 4..9, z = 746..750):
    #     z = 746 & z = 750 blocked (railings, lamps, bench), z = 747..749 WALKABLE all the way to x = 4!
    for wx in range(4, 10):
        perms[746 - 736][wx] = PERM_BLOCK
        perms[750 - 736][wx] = PERM_BLOCK
    for wz in range(747, 750):
        for wx in range(4, 10):
            perms[wz - 736][wx] = PERM_WALK
    # - Pier tip beacon dolphin (x = 3, z = 748): blocked
    perms[748 - 736][3] = PERM_BLOCK
    # - Recessed Drydock Basin (x = 10..17, z = 748..756): blocked water (PERM_WATER)
    for wz in range(748, 757):
        for wx in range(10, 18):
            perms[wz - 736][wx] = PERM_WATER
    # - Southern Seawall Coping (z = 757, x = 9 & x = 18..31): blocked
    perms[757 - 736][9] = PERM_BLOCK
    for wx in range(18, 32):
        perms[757 - 736][wx] = PERM_BLOCK
    # - East Pine Border (x = 29..31, z = 736..756): blocked EXCEPT Gateway 3 (z = 743..745)!
    for wz in range(736, 757):
        for wx in range(29, 32):
            perms[wz - 736][wx] = PERM_BLOCK
    for wz in range(743, 746):
        for wx in range(29, 32):
            perms[wz - 736][wx] = PERM_WALK

    # Block interior buildings, cargo docks, gantry legs, and lamps
    blocked_rects = [
        (20, 738, 27, 742),  # North Red-Brick Port Warehouse
        (19, 739, 19, 741),  # North Warehouse cargo dock
        (20, 748, 27, 753),  # South Red-Brick Port Warehouse
        (19, 749, 19, 751),  # South Warehouse cargo stack
        (19, 752, 19, 753),  # Shipyard Gantry East A-frame leg
        (28, 741, 28, 741),  # Avenue lamp
        (28, 747, 28, 747),  # Avenue lamp
    ]
    for rx0, rz0, rx1, rz1 in blocked_rects:
        for wz in range(rz0, rz1 + 1):
            for wx in range(rx0, rx1 + 1):
                perms[wz - 736][wx] = PERM_BLOCK

    # 9. Non-Overlapping BDHC Height Grid (quay + pier = 1.0, ocean + drydock = 0.5)
    hgrid: list[list[float | None]] = [[0.5 for _ in range(32)] for _ in range(32)]
    # Quay (x = 9..31, z = 736..757)
    for wz in range(736, 758):
        for wx in range(9, 32):
            hgrid[wz - 736][wx] = 1.0
    # Carve recessed Drydock Basin water (x = 10..17, z = 748..757) back to 0.5
    for wz in range(748, 758):
        for wx in range(10, 18):
            hgrid[wz - 736][wx] = 0.5
    # West Sunset Pier (x = 4..8, z = 746..750) at 1.0
    for wz in range(746, 751):
        for wx in range(4, 9):
            hgrid[wz - 736][wx] = 1.0

    bdhc_dict = mapdata.build_bdhc(merge_non_overlapping_bdhc(hgrid, []))
    for wx, wz, exp_h in [
        (31, 744, 1.0),
        (18, 736, 1.0),
        (14, 745, 1.0),
        (6, 748, 1.0),
        (4, 748, 1.0),
        (14, 752, 0.5),
        (14, 762, 0.5),
        (2, 742, 0.5),
    ]:
        tx, tz = mapdata.tile_centre(wx, wz - 736)
        got = mapdata.height_at(bdhc_dict, tx, tz) / 65536.0
        assert abs(got - exp_h) < 0.05, f"MAP_683 BDHC ({wx},{wz}): got {got:.3f}, exp {exp_h:.3f}"

    # 10. Compile NSBMD & pack map_data_683.bin
    mesh_doc = {
        "name": "canalave_west_shipyard",
        "origin_tile": list(CH683_ORIGIN),
        "materials": make_west_materials(set(mb.meshes.keys())),
        "meshes": list(mb.meshes.values()),
    }
    model = nsbmd.mesh_to_model(mesh_doc, CH683_ORIGIN, name="map_data_683", pos_scale=0x80000)
    bmd_bytes = nsbmd.build_bmd([model])
    perm_bytes = mapdata.write_permissions(perms)
    props_bytes = mapdata.write_props([])
    bdhc_bytes = mapdata.write_bdhc(bdhc_dict)
    packed = mapdata.pack(perm_bytes, props_bytes, bmd_bytes, bdhc_bytes)

    polys = sum(len(me["tris"]) + len(me["quads"]) for me in mb.meshes.values())
    stats = {"polys": polys, "bmd_bytes": len(bmd_bytes), "total_bytes": len(packed), "mats": len(mesh_doc["materials"])}
    return packed, perms, stats


# ---------------------------------------------------------------------------
# Verification Suite
# ---------------------------------------------------------------------------

def verify_chunks(b682: bytes, b683: bytes) -> None:
    btx = nsbtx.parse(TEXSET_PATH.read_bytes())
    tex_names = {t["name"] for t in btx["textures"]}
    pal_names = {p["name"] for p in btx["palettes"]}

    unpacked = {}
    for name, raw in [("map_data_682", b682), ("map_data_683", b683)]:
        assert len(raw) < MAX_CHUNK_BYTES, f"{name} exceeds 200 KB: {len(raw)} bytes"
        u = mapdata.unpack(raw)
        bmd = nsbmd.parse_bmd(u["model"])
        assert len(bmd["models"]) == 1, f"{name}: expected 1 model"
        mats = bmd["models"][0]["materials"]
        missing_tex = [m["texture"] for m in mats if m["texture"] not in tex_names]
        missing_pal = [m["palette"] for m in mats if m["palette"] not in pal_names]
        assert not missing_tex, f"{name}: missing textures in set 015: {missing_tex}"
        assert not missing_pal, f"{name}: missing palettes in set 015: {missing_pal}"
        unpacked[name] = (u, mapdata.read_permissions(u["permissions"]))

    # Combined 32x64 walkable grid across MAP_682 (z=704..735) + MAP_683 (z=736..767)
    p682 = unpacked["map_data_682"][1]
    p683 = unpacked["map_data_683"][1]

    def is_walkable(wx: int, wz: int) -> bool:
        if not (0 <= wx < 32 and 704 <= wz < 768):
            return False
        if wz < 736:
            return p682[wz - 704][wx] == PERM_WALK
        return p683[wz - 736][wx] == PERM_WALK

    # Check exact Connection Contract tiles are walkable
    contract_tiles = (
        [(31, z) for z in (708, 709, 710, 711)]       # Gateway 1
        + [(31, z) for z in (732, 733, 734)]          # Gateway 2
        + [(31, z) for z in (743, 744, 745)]          # Gateway 3
        + [(x, 735) for x in range(12, 25)]           # Promenade North side
        + [(x, 736) for x in range(12, 25)]           # Promenade South side
    )
    for wx, wz in contract_tiles:
        assert is_walkable(wx, wz), f"Connection contract tile ({wx}, {wz}) is NOT walkable!"

    # BFS from Gateway 1 (31, 709) across the entire West Canalave 2-chunk district
    start = (31, 709)
    seen = {start}
    q = deque([start])
    while q:
        cx, cz = q.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = cx + dx, cz + dz
            if (nx, nz) not in seen and is_walkable(nx, nz):
                seen.add((nx, nz))
                q.append((nx, nz))

    # Every walkable tile in both chunks must be reachable in ONE connected component!
    all_walkable = {(x, z) for z in range(704, 768) for x in range(32) if is_walkable(x, z)}
    unreachable = all_walkable - seen
    assert not unreachable, f"Disconnected walkable islands detected: {sorted(unreachable)[:10]}"

    landmarks = {
        "Gateway 1": (31, 709),
        "Gateway 2": (31, 733),
        "Gateway 3": (31, 744),
        "NW Pine Park": (10, 710),
        "Market Square West": (16, 725),
        "Market Square East": (23, 725),
        "Clocktower North": (19, 723),
        "Clocktower South": (19, 728),
        "Promenade Seam N": (18, 735),
        "Promenade Seam S": (18, 736),
        "Shipyard Avenue": (24, 745),
        "Drydock Overlook": (14, 747),
        "South Esplanade": (24, 755),
        "Sunset Pier Mid": (6, 748),
        "Sunset Pier Tip": (4, 748),
    }
    for label, pt in landmarks.items():
        assert pt in seen, f"Landmark {label} {pt} is NOT reachable via BFS!"

    print(f"VERIFIED: 0 missing textures/palettes, 100% single-component BFS ({len(seen)} walkable tiles across MAP_682+MAP_683)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Canalave City West Expansion (MAP_682 & MAP_683).")
    parser.add_argument("--write", action="store_true", help="Write map_data_682.bin and map_data_683.bin to disk.")
    args = parser.parse_args()

    b682, _, s682 = build_chunk_682()
    b683, _, s683 = build_chunk_683()
    verify_chunks(b682, b683)

    h682 = hashlib.sha256(b682).hexdigest()
    h683 = hashlib.sha256(b683).hexdigest()
    print(f"map_data_682: {s682['polys']} polys, {s682['mats']} mats, bmd={s682['bmd_bytes']}B, total={s682['total_bytes']}B, sha256={h682[:16]}")
    print(f"map_data_683: {s683['polys']} polys, {s683['mats']} mats, bmd={s683['bmd_bytes']}B, total={s683['total_bytes']}B, sha256={h683[:16]}")

    if args.write:
        MAP682_PATH.write_bytes(b682)
        MAP683_PATH.write_bytes(b683)
        print(f"wrote {MAP682_PATH.relative_to(ROOT)} ({len(b682)} bytes)")
        print(f"wrote {MAP683_PATH.relative_to(ROOT)} ({len(b683)} bytes)")


if __name__ == "__main__":
    main()
