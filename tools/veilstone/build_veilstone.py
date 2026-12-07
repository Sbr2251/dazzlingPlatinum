#!/usr/bin/env python3
"""Build the Veilstone City Gen 5 Terraced Quarry & Meteor Shrine overhaul across
all 4 Veilstone chunks:
  - res/field/mapmodels/data/map_data_077.bin  (chunk (21, 18), Veilstone NW)
  - res/field/mapmodels/data/map_data_078.bin  (chunk (22, 18), Veilstone NE)
  - res/field/mapmodels/data/map_data_079.bin  (chunk (21, 19), Veilstone SW)
  - res/field/mapmodels/data/map_data_080.bin  (chunk (22, 19), Veilstone SE)

Always seeds from `git show main:res/field/mapmodels/data/map_data_0XX.bin` so
reruns are 100% deterministic and idempotent. Preserves 100% of stock buildings,
props, warps, NPCs, meteorites, existing `vs_*` Torii/shimenawa geometry, BDHC,
and walkable tile permissions!
"""

from __future__ import annotations

import argparse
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
import nsbtx  # noqa: E402
from build_canalave import MeshBuilder  # noqa: E402

DATA_DIR = ROOT / "res/field/mapmodels/data"
TEXSET_PATH = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_011.nsbtx"
EVENTS_PATH = ROOT / "res/field/maps/veilstone_city/events.json"

MAX_CHUNK_BYTES = 240_000

CHUNKS = [
    (77, (21, 18), "NW"),
    (78, (22, 18), "NE"),
    (79, (21, 19), "SW"),
    (80, (22, 19), "SE"),
]


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------

def make_veilstone_materials() -> list[dict]:
    def lit(name: str, tex: str, size: list[int], cull: str = "back") -> dict:
        return {
            "name": name,
            "texture": tex,
            "palette": tex + "_pl",
            "size": size,
            "alpha": 31,
            "repeat": [True, True],
            "polygon_attr": {"lights": 1, "cull": cull, "fog": True, "alpha": 31, "polygon_id": 0},
            "tex_param": {"repeat_s": True, "repeat_t": True, "color0_transparent": False},
        }

    def emissive(name: str, tex: str, size: list[int], cull: str = "none") -> dict:
        return {
            "name": name,
            "texture": tex,
            "palette": tex + "_pl",
            "size": size,
            "alpha": 31,
            "repeat": [True, True],
            "polygon_attr": {"lights": 0, "cull": cull, "fog": False, "alpha": 31, "polygon_id": 0},
            "tex_param": {"repeat_s": True, "repeat_t": True, "color0_transparent": False},
        }

    return [
        lit("vs_basalt", "vs_basalt", [32, 32]),
        lit("vs_steel", "vs_steel", [32, 32]),
        lit("vs_starstone", "vs_starstone", [32, 32]),
        emissive("vs_neon", "vs_neon", [32, 32]),
        emissive("vs_mega_glow", "vs_mega_glow", [32, 32]),
        emissive("vs_lamp", "vs_lamp", [32, 32]),
    ]


# ---------------------------------------------------------------------------
# Gen 5 Architectural Prefabs
# ---------------------------------------------------------------------------

def add_crystal_octahedron(
    mb: MeshBuilder,
    cx: float,
    y_mid: float,
    cz: float,
    rx: float,
    ry: float,
    rz: float,
    color: tuple[int, int, int] = (235, 248, 255),
) -> None:
    """Prismatic double-pyramid Key Stone / Mega Starlight crystal finial."""
    mb.pyramid("vs_mega_glow", cx, y_mid, cz, rx, rz, ry, uv_rect=(0.08, 0.08, 0.92, 0.92), color=color)
    # Inverted lower half
    apex_b = (cx, y_mid - ry, cz)
    sw = (cx - rx, y_mid, cz + rz)
    se = (cx + rx, y_mid, cz + rz)
    ne = (cx + rx, y_mid, cz - rz)
    nw = (cx - rx, y_mid, cz - rz)
    tuv = [(0.08, 0.08), (0.92, 0.08), (0.50, 0.92)]
    mb.tri("vs_mega_glow", se, sw, apex_b, tuv, color)
    mb.tri("vs_mega_glow", ne, se, apex_b, tuv, color)
    mb.tri("vs_mega_glow", nw, ne, apex_b, tuv, color)
    mb.tri("vs_mega_glow", sw, nw, apex_b, tuv, color)


def add_shrine_monolith(
    mb: MeshBuilder,
    cx: float,
    y0: float,
    cz: float,
    height: float = 4.1,
    base_depth: float = -1.0,
) -> None:
    """Carved volcanic basalt Meteor Shrine monolith inlaid with prismatic Mega Starlight crystal."""
    # Deep foundation into crater rim so no underside floats
    mb.box("vs_basalt", cx - 0.44, base_depth, cz - 0.44, cx + 0.44, y0 + 0.48, cz + 0.44, uv_scale=0.5)
    # Stepped carved plinth collar
    mb.box("vs_basalt", cx - 0.36, y0 + 0.48, cz - 0.36, cx + 0.36, y0 + 0.85, cz + 0.36, uv_scale=0.5)
    # Main tapered basalt obelisk shaft
    shaft_top = y0 + height - 0.95
    mb.box("vs_basalt", cx - 0.28, y0 + 0.85, cz - 0.28, cx + 0.28, shaft_top, cz + 0.28, uv_scale=0.5)
    # Recessed prismatic Mega Starlight crystal core inlaid on all 4 cardinal faces
    mb.box(
        "vs_mega_glow",
        cx - 0.14, y0 + 1.15, cz - 0.31,
        cx + 0.14, shaft_top - 0.25, cz + 0.31,
        uv_rect=(0.06, 0.06, 0.94, 0.94),
        color=(235, 248, 255),
    )
    mb.box(
        "vs_mega_glow",
        cx - 0.31, y0 + 1.15, cz - 0.14,
        cx + 0.31, shaft_top - 0.25, cz + 0.14,
        uv_rect=(0.06, 0.06, 0.94, 0.94),
        color=(235, 248, 255),
    )
    # Carved basalt crown capital + sloped collar
    mb.box("vs_basalt", cx - 0.36, shaft_top, cz - 0.36, cx + 0.36, shaft_top + 0.20, cz + 0.36, uv_scale=0.5)
    mb.pyramid("vs_basalt", cx, shaft_top + 0.20, cz, 0.32, 0.32, 0.42)
    # Radiant Key Stone prismatic crystal diamond poised atop the monolith!
    add_crystal_octahedron(mb, cx, shaft_top + 0.82, cz, 0.20, 0.34, 0.20)


def add_shrine_cairn(
    mb: MeshBuilder,
    cx: float,
    y0: float,
    cz: float,
    height: float = 2.35,
    base_depth: float = -1.0,
) -> None:
    """Compact carved basalt shrine marker cairn with prismatic Mega Starlight core."""
    mb.box("vs_basalt", cx - 0.34, base_depth, cz - 0.34, cx + 0.34, y0 + 0.40, cz + 0.34, uv_scale=0.5)
    mb.box("vs_basalt", cx - 0.20, y0 + 0.40, cz - 0.20, cx + 0.20, y0 + 1.15, cz + 0.20, uv_scale=0.5)
    mb.box("vs_basalt", cx - 0.32, y0 + 1.15, cz - 0.32, cx + 0.32, y0 + 1.28, cz + 0.32, uv_scale=0.5)
    mb.box(
        "vs_mega_glow",
        cx - 0.22, y0 + 1.28, cz - 0.22,
        cx + 0.22, y0 + 1.82, cz + 0.22,
        uv_rect=(0.05, 0.05, 0.95, 0.95),
        color=(240, 248, 255),
    )
    mb.box("vs_basalt", cx - 0.36, y0 + 1.82, cz - 0.36, cx + 0.36, y0 + 1.96, cz + 0.36, uv_scale=0.5)
    mb.pyramid("vs_basalt", cx, y0 + 1.96, cz, 0.32, 0.32, height - 1.96)


def add_shrine_torii_arch(
    mb: MeshBuilder,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    y0: float = 0.0,
    height: float = 4.7,
    base_depth: float = -0.9,
    skip_p0: bool = False,
    skip_p1: bool = False,
) -> None:
    """Monumental carved Basalt-and-Starlight Torii / Meteor Shrine Arch.

    Supports both East-West (z0 == z1) and North-South (x0 == x1) orientation.
    Overhead beams sit strictly above y0 + 3.45 so walkable ground underneath is
    100% unobstructed.
    """
    east_west = abs(z1 - z0) < 0.01

    def pillar(px: float, pz: float) -> None:
        mb.box("vs_basalt", px - 0.40, base_depth, pz - 0.40, px + 0.40, y0 + 0.65, pz + 0.40, uv_scale=0.5)
        mb.box("vs_basalt", px - 0.29, y0 + 0.65, pz - 0.29, px + 0.29, y0 + height - 0.28, pz + 0.29, uv_scale=0.5)
        # Twin luminous Mega Starlight rune collars on each basalt column
        mb.box(
            "vs_mega_glow",
            px - 0.32, y0 + 1.55, pz - 0.32,
            px + 0.32, y0 + 1.92, pz + 0.32,
            uv_rect=(0.06, 0.06, 0.94, 0.94),
            color=(230, 248, 255),
        )
        mb.box(
            "vs_mega_glow",
            px - 0.32, y0 + 2.95, pz - 0.32,
            px + 0.32, y0 + 3.25, pz + 0.32,
            uv_rect=(0.06, 0.06, 0.94, 0.94),
            color=(230, 248, 255),
        )
        mb.box("vs_basalt", px - 0.38, y0 + height - 0.40, pz - 0.38, px + 0.38, y0 + height - 0.14, pz + 0.38, uv_scale=0.5)

    if not skip_p0:
        pillar(x0, z0)
    if not skip_p1:
        pillar(x1, z1)

    y_tie0 = y0 + height - 1.12   # 3.58 >= 3.20
    y_tie1 = y0 + height - 0.76
    y_top0 = y0 + height - 0.24
    y_top1 = y0 + height + 0.26
    cx = 0.5 * (x0 + x1)
    cz = 0.5 * (z0 + z1)

    if east_west:
        xa, xb = min(x0, x1), max(x0, x1)
        # Lower basalt tie-beam + glowing starlight under-strip
        mb.box("vs_basalt", xa - 0.45, y_tie0, cz - 0.20, xb + 0.45, y_tie1, cz + 0.20, uv_scale=0.5)
        mb.box(
            "vs_mega_glow",
            xa + 0.30, y_tie0 - 0.10, cz - 0.10,
            xb - 0.30, y_tie0 + 0.02, cz + 0.10,
            uv_rect=(0.05, 0.05, 0.95, 0.95),
            color=(230, 248, 255),
        )
        # Overhanging upper Torii lintel + dark stepped basalt cornice
        mb.box("vs_basalt", xa - 0.72, y_top0, cz - 0.34, xb + 0.72, y_top1, cz + 0.34, uv_scale=0.5)
        mb.box("vs_basalt", xa - 0.88, y_top1, cz - 0.42, xb + 0.88, y_top1 + 0.18, cz + 0.42, uv_scale=0.5)
        # Central Key Stone Crest Medallion
        mb.box("vs_basalt", cx - 0.52, y_tie0 - 0.08, cz - 0.28, cx + 0.52, y_top0 + 0.08, cz + 0.28, uv_scale=0.5)
        mb.box(
            "vs_mega_glow",
            cx - 0.30, y_tie0 + 0.06, cz - 0.33,
            cx + 0.30, y_top0 - 0.06, cz + 0.33,
            uv_rect=(0.05, 0.05, 0.95, 0.95),
            color=(245, 250, 255),
        )
    else:
        za, zb = min(z0, z1), max(z0, z1)
        mb.box("vs_basalt", cx - 0.20, y_tie0, za - 0.45, cx + 0.20, y_tie1, zb + 0.45, uv_scale=0.5)
        mb.box(
            "vs_mega_glow",
            cx - 0.10, y_tie0 - 0.10, za + 0.30,
            cx + 0.10, y_tie0 + 0.02, zb - 0.30,
            uv_rect=(0.05, 0.05, 0.95, 0.95),
            color=(230, 248, 255),
        )
        mb.box("vs_basalt", cx - 0.34, y_top0, za - 0.72, cx + 0.34, y_top1, zb + 0.72, uv_scale=0.5)
        mb.box("vs_basalt", cx - 0.42, y_top1, za - 0.88, cx + 0.42, y_top1 + 0.18, zb + 0.88, uv_scale=0.5)
        mb.box("vs_basalt", cx - 0.28, y_tie0 - 0.08, cz - 0.52, cx + 0.28, y_top0 + 0.08, cz + 0.52, uv_scale=0.5)
        mb.box(
            "vs_mega_glow",
            cx - 0.33, y_tie0 + 0.06, cz - 0.30,
            cx + 0.33, y_top0 - 0.06, cz + 0.30,
            uv_rect=(0.05, 0.05, 0.95, 0.95),
            color=(245, 250, 255),
        )
    # Radiant Starlight crystal finial crowning the Torii centerline
    add_crystal_octahedron(mb, cx, y_top1 + 0.46, cz, 0.22, 0.30, 0.22)


def add_industrial_lamp(
    mb: MeshBuilder,
    cx: float,
    y0: float,
    cz: float,
    height: float = 3.05,
    base_depth: float | None = None,
) -> None:
    """Gen 5 industrial quarry sodium streetlamp anchored cleanly into a blocked tile."""
    yb = (y0 - 0.45) if base_depth is None else base_depth
    mb.box("vs_basalt", cx - 0.24, yb, cz - 0.24, cx + 0.24, y0 + 0.32, cz + 0.24, uv_scale=1.0)
    post_top = y0 + height - 0.72
    mb.box("vs_steel", cx - 0.09, y0 + 0.32, cz - 0.09, cx + 0.09, post_top, cz + 0.09, uv_scale=1.0)
    # Industrial bracket collar
    mb.box("vs_steel", cx - 0.24, post_top, cz - 0.24, cx + 0.24, post_top + 0.11, cz + 0.24, uv_scale=1.0)
    # Warm glowing sodium streetlamp housing (emissive!)
    l0 = post_top + 0.11
    l1 = l0 + 0.48
    mb.box(
        "vs_lamp",
        cx - 0.20, l0, cz - 0.20,
        cx + 0.20, l1, cz + 0.20,
        faces="south,north,west,east",
        uv_rect=(0.0, 0.0, 1.0, 1.0),
        color=(255, 240, 195),
    )
    # Gunmetal hood & finial
    mb.box("vs_steel", cx - 0.28, l1, cz - 0.28, cx + 0.28, l1 + 0.08, cz + 0.28, uv_scale=1.0)
    mb.pyramid("vs_steel", cx, l1 + 0.08, cz, 0.25, 0.25, 0.22)


def add_neon_gantry(
    mb: MeshBuilder,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    y_pillar_base: float = 0.0,
    y_walk: float = 0.0,
    clearance: float = 3.55,
    sign_h: float = 0.86,
) -> None:
    """Gen 5 Veilstone commercial neon boulevard sign gantry spanning two blocked curbs."""
    east_west = abs(z1 - z0) < 0.01
    y_bot = y_walk + clearance
    y_top = y_bot + 0.18 + sign_h + 0.18

    # Twin industrial steel truss masts on the blocked curb tiles
    for px, pz in [(x0, z0), (x1, z1)]:
        mb.box("vs_basalt", px - 0.28, y_pillar_base, pz - 0.28, px + 0.28, y_pillar_base + 1.35, pz + 0.28, uv_scale=0.5)
        mb.box("vs_steel", px - 0.16, y_pillar_base + 1.35, pz - 0.16, px + 0.16, y_top + 0.18, pz + 0.16, uv_scale=1.0)
        mb.box("vs_steel", px - 0.24, y_bot - 0.06, pz - 0.24, px + 0.24, y_bot + 0.12, pz + 0.24, uv_scale=1.0)
        # Sodium beacon atop each stanchion
        mb.box(
            "vs_lamp",
            px - 0.14, y_top + 0.18, pz - 0.14,
            px + 0.14, y_top + 0.44, pz + 0.14,
            uv_rect=(0.0, 0.0, 1.0, 1.0),
            color=(255, 240, 195),
        )
        mb.box("vs_steel", px - 0.18, y_top + 0.44, pz - 0.18, px + 0.18, y_top + 0.52, pz + 0.18, uv_scale=1.0)

    cx, cz = 0.5 * (x0 + x1), 0.5 * (z0 + z1)
    if east_west:
        xa, xb = min(x0, x1), max(x0, x1)
        span = xb - xa
        s0, s1 = xa + span * 0.14, xb - span * 0.14
        # Lower & upper steel gantry girders
        mb.box("vs_steel", xa - 0.15, y_bot, cz - 0.16, xb + 0.15, y_bot + 0.18, cz + 0.16, uv_scale=0.5)
        mb.box("vs_steel", xa - 0.15, y_top - 0.18, cz - 0.16, xb + 0.15, y_top, cz + 0.16, uv_scale=0.5)
        # Glowing double-sided magenta-gold commercial neon marquee
        mb.box("vs_steel", s0 - 0.08, y_bot + 0.14, cz - 0.14, s1 + 0.08, y_top - 0.14, cz + 0.14, uv_scale=0.5)
        mb.box(
            "vs_neon",
            s0, y_bot + 0.18, cz - 0.19,
            s1, y_top - 0.18, cz + 0.19,
            faces="south,north",
            uv_rect=(0.0, 0.0, 2.0, 1.0),
            color=(255, 245, 255),
        )
    else:
        za, zb = min(z0, z1), max(z0, z1)
        span = zb - za
        s0, s1 = za + span * 0.14, zb - span * 0.14
        mb.box("vs_steel", cx - 0.16, y_bot, za - 0.15, cx + 0.16, y_bot + 0.18, zb + 0.15, uv_scale=0.5)
        mb.box("vs_steel", cx - 0.16, y_top - 0.18, za - 0.15, cx + 0.16, y_top, zb + 0.15, uv_scale=0.5)
        mb.box("vs_steel", cx - 0.14, y_bot + 0.14, s0 - 0.08, cx + 0.14, y_top - 0.14, s1 + 0.08, uv_scale=0.5)
        mb.box(
            "vs_neon",
            cx - 0.19, y_bot + 0.18, s0,
            cx + 0.19, y_top - 0.18, s1,
            faces="west,east",
            uv_rect=(0.0, 0.0, 2.0, 1.0),
            color=(255, 245, 255),
        )


def add_neon_totem(
    mb: MeshBuilder,
    cx: float,
    y0: float,
    cz: float,
    height: float = 3.65,
    base_depth: float | None = None,
) -> None:
    """Tall Gen 5 standing Veilstone commercial neon totem on a single blocked terrace tile."""
    yb = (y0 - 0.8) if base_depth is None else base_depth
    mb.box("vs_basalt", cx - 0.34, yb, cz - 0.34, cx + 0.34, y0 + 0.55, cz + 0.34, uv_scale=0.5)
    mb.box("vs_steel", cx - 0.22, y0 + 0.55, cz - 0.22, cx + 0.22, y0 + 1.25, cz + 0.22, uv_scale=0.5)
    # Steel frame housing around the glowing neon sign panel
    mb.box("vs_steel", cx - 0.30, y0 + 1.25, cz - 0.22, cx + 0.30, y0 + height - 0.45, cz + 0.22, uv_scale=0.5)
    mb.box(
        "vs_neon",
        cx - 0.25, y0 + 1.38, cz - 0.26,
        cx + 0.25, y0 + height - 0.58, cz + 0.26,
        faces="south,north",
        uv_rect=(0.0, 0.0, 1.0, 2.0),
        color=(255, 248, 255),
    )
    mb.box(
        "vs_neon",
        cx - 0.33, y0 + 1.38, cz - 0.16,
        cx + 0.33, y0 + height - 0.58, cz + 0.16,
        faces="west,east",
        uv_rect=(0.0, 0.0, 1.0, 2.0),
        color=(255, 248, 255),
    )
    # Sodium crown beacon
    mb.box("vs_steel", cx - 0.34, y0 + height - 0.45, cz - 0.26, cx + 0.34, y0 + height - 0.33, cz + 0.26, uv_scale=0.5)
    mb.box(
        "vs_lamp",
        cx - 0.18, y0 + height - 0.33, cz - 0.18,
        cx + 0.18, y0 + height, cz + 0.18,
        uv_rect=(0.0, 0.0, 1.0, 1.0),
        color=(255, 240, 195),
    )
    mb.pyramid("vs_steel", cx, y0 + height, cz, 0.24, 0.24, 0.22)


def add_steel_guardrail(
    mb: MeshBuilder,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    y0: float,
    height: float = 0.68,
    post_step: float = 1.25,
) -> None:
    """Weathered industrial gunmetal steel terrace guardrail along blocked cliff edges."""
    dx, dz = x1 - x0, z1 - z0
    ln = math.hypot(dx, dz)
    if ln < 0.1:
        return
    if abs(dz) < 0.01:
        xa, xb = min(x0, x1), max(x0, x1)
        mb.box("vs_steel", xa, y0 + height - 0.12, z0 - 0.09, xb, y0 + height, z0 + 0.09, uv_scale=0.5)
        mb.box("vs_steel", xa, y0 + 0.24, z0 - 0.06, xb, y0 + 0.34, z0 + 0.06, uv_scale=0.5)
        steps = max(1, int(round((xb - xa) / post_step)))
        for i in range(steps + 1):
            px = xa + (xb - xa) * i / steps
            r = 0.10 if i in (0, steps) else 0.065
            mb.box("vs_steel", px - r, y0 - 0.30, z0 - r, px + r, y0 + height + 0.04, z0 + r, uv_scale=1.0)
    else:
        za, zb = min(z0, z1), max(z0, z1)
        mb.box("vs_steel", x0 - 0.09, y0 + height - 0.12, za, x0 + 0.09, y0 + height, zb, uv_scale=0.5)
        mb.box("vs_steel", x0 - 0.06, y0 + 0.24, za, x0 + 0.06, y0 + 0.34, zb, uv_scale=0.5)
        steps = max(1, int(round((zb - za) / post_step)))
        for i in range(steps + 1):
            pz = za + (zb - za) * i / steps
            r = 0.10 if i in (0, steps) else 0.065
            mb.box("vs_steel", x0 - r, y0 - 0.30, pz - r, x0 + r, y0 + height + 0.04, pz + r, uv_scale=1.0)


def add_quarry_buttress(
    mb: MeshBuilder,
    cx: float,
    y_base: float,
    cz: float,
    wx: float,
    wz: float,
    height: float,
    floodlight: bool = False,
) -> None:
    """Stepped volcanic basalt quarry cliff buttress with optional industrial floodlight tower."""
    hx, hz = wx * 0.5, wz * 0.5
    h1 = y_base + height * 0.42
    h2 = y_base + height * 0.74
    h3 = y_base + height
    # 3 crisp carved quarry terrace setbacks
    mb.box("vs_basalt", cx - hx, y_base, cz - hz, cx + hx, h1, cz + hz, uv_scale=0.5)
    mb.box("vs_basalt", cx - hx * 0.84, h1, cz - hz * 0.84, cx + hx * 0.84, h2, cz + hz * 0.84, uv_scale=0.5)
    mb.box("vs_basalt", cx - hx * 0.66, h2, cz - hz * 0.66, cx + hx * 0.66, h3, cz + hz * 0.66, uv_scale=0.5)
    # Industrial steel seismic buttress ribs on the south face
    for sx in (cx - hx * 0.42, cx + hx * 0.42):
        mb.box("vs_steel", sx - 0.14, y_base, cz + hz * 0.64, sx + 0.14, h2 + 0.15, cz + hz * 0.90, uv_scale=0.5)
    if floodlight:
        # Tall twin-mast industrial quarry floodlight tower crowning the buttress
        th = 2.65
        for sx in (cx - 0.42, cx + 0.42):
            mb.box("vs_steel", sx - 0.10, h3, cz - 0.10, sx + 0.10, h3 + th, cz + 0.10, uv_scale=1.0)
        # Cross-bracing girders
        mb.box("vs_steel", cx - 0.50, h3 + th * 0.45, cz - 0.08, cx + 0.50, h3 + th * 0.55, cz + 0.08, uv_scale=1.0)
        mb.box("vs_steel", cx - 0.68, h3 + th - 0.12, cz - 0.22, cx + 0.68, h3 + th + 0.44, cz + 0.18, uv_scale=0.5)
        # Glowing twin sodium quarry floodlight bank facing south over the city!
        mb.box(
            "vs_lamp",
            cx - 0.58, h3 + th - 0.04, cz + 0.15,
            cx + 0.58, h3 + th + 0.36, cz + 0.24,
            faces="south",
            uv_rect=(0.0, 0.0, 2.0, 1.0),
            color=(255, 245, 200),
        )
        # Neon magenta-gold aviation accent strip on top of floodlight housing
        mb.box(
            "vs_neon",
            cx - 0.44, h3 + th + 0.44, cz - 0.10,
            cx + 0.44, h3 + th + 0.62, cz + 0.10,
            uv_rect=(0.0, 0.0, 1.0, 0.48),
            color=(255, 240, 255),
        )


def add_star_compass_mosaic(mb: MeshBuilder, cx: float, y: float, cz: float, r: float = 2.1) -> None:
    """Flat cosmic starlight compass mosaic inlaid cleanly onto open sanctuary paving."""
    # Outer diamond inlaid frame in prismatic Mega Starlight
    t = 0.16
    for ang_deg in (0, 90, 180, 270):
        a0 = math.radians(ang_deg)
        a1 = math.radians(ang_deg + 90)
        x0, z0 = cx + r * math.cos(a0), cz + r * math.sin(a0)
        x1, z1 = cx + r * math.cos(a1), cz + r * math.sin(a1)
        ix0, iz0 = cx + (r - t) * math.cos(a0), cz + (r - t) * math.sin(a0)
        ix1, iz1 = cx + (r - t) * math.cos(a1), cz + (r - t) * math.sin(a1)
        mb.quad(
            "vs_mega_glow",
            (x0, y, z0), (ix0, y, iz0), (ix1, y, iz1), (x1, y, z1),
            [(0.05, 0.05), (0.05, 0.95), (0.95, 0.95), (0.95, 0.05)],
            color=(225, 240, 255),
        )
    # 4-point celestial star rays at center
    ri = r * 0.58
    w = 0.14
    mb.box("vs_mega_glow", cx - ri, y, cz - w, cx + ri, y + 0.005, cz + w, faces="top",
           uv_rect=(0.05, 0.05, 0.95, 0.95), color=(240, 248, 255))
    mb.box("vs_mega_glow", cx - w, y, cz - ri, cx + w, y + 0.005, cz + ri, faces="top",
           uv_rect=(0.05, 0.05, 0.95, 0.95), color=(240, 248, 255))


# ---------------------------------------------------------------------------
# Chunk Builders (077..080)
# ---------------------------------------------------------------------------

def build_077_geometry(mb: MeshBuilder) -> None:
    """Chunk 077 (NW, x=672..703, z=576..607): NW Quarry Skyline + Dept Store West/South Rim."""
    # 1. Stepped Volcanic Basalt Quarry Buttresses along blocked North Rim (z=579..580, clear of props at z>=581)
    add_quarry_buttress(mb, 687.8, 0.0, 579.85, 3.2, 1.5, 5.4, floodlight=True)
    add_quarry_buttress(mb, 694.5, 0.0, 579.85, 3.8, 1.5, 4.6, floodlight=False)
    add_quarry_buttress(mb, 701.2, 0.0, 579.85, 3.4, 1.5, 5.6, floodlight=True)

    # 2. Department Store Terrace West & South Cliff Rims (y0 = 1.0, strictly on blocked x=695 & z=607)
    add_steel_guardrail(mb, 695.5, 603.4, 695.5, 607.2, y0=1.0)
    add_steel_guardrail(mb, 695.8, 607.45, 703.6, 607.45, y0=1.0)

    # 3. SW Department Store Corner Neon Totem & Industrial Streetlamps
    add_neon_totem(mb, 695.5, 1.0, 607.45, height=3.7, base_depth=0.0)
    add_industrial_lamp(mb, 695.5, 1.0, 603.5, height=3.05, base_depth=0.0)
    add_industrial_lamp(mb, 699.5, 1.0, 607.45, height=3.05, base_depth=0.0)
    add_industrial_lamp(mb, 703.3, 1.0, 607.45, height=3.05, base_depth=0.0)


def build_078_geometry(mb: MeshBuilder) -> None:
    """Chunk 078 (NE, x=704..735, z=576..607): Galactic Upper Quarry Skyline + Dept Store East Terrace."""
    # 1. Towering Stepped Basalt Quarry Buttresses & Twin Floodlight Towers behind Galactic HQ (z=579.5..581.5)
    add_quarry_buttress(mb, 706.5, 0.5, 580.4, 2.8, 1.8, 6.4, floodlight=True)
    add_quarry_buttress(mb, 712.5, 0.5, 580.4, 3.8, 1.8, 5.8, floodlight=False)
    add_quarry_buttress(mb, 722.5, 0.5, 580.4, 3.8, 1.8, 5.8, floodlight=False)
    add_quarry_buttress(mb, 728.2, 0.5, 580.4, 2.8, 1.8, 6.4, floodlight=True)

    # 2. Flanking Galactic Mesa East & West Quarry Buttresses (blocked x=705 & x=729, clear of radar dishes)
    add_quarry_buttress(mb, 705.5, 1.5, 588.8, 0.9, 2.8, 3.8, floodlight=False)
    add_quarry_buttress(mb, 729.5, 1.5, 588.8, 0.9, 2.8, 3.8, floodlight=False)

    # 3. Carved Basalt Retaining Buttresses along Galactic South Cliff Face behind Dept Store (z=597.5..598.4)
    for bx in (706.5, 713.5, 720.3):
        add_quarry_buttress(mb, bx, 1.0, 597.8, 0.9, 1.2, 3.1, floodlight=False)

    # 4. Department Store / NE Houses Terrace Guardrails, Neon Totems & Streetlamps (y0 = 1.0)
    add_steel_guardrail(mb, 704.3, 607.45, 707.5, 607.45, y0=1.0)
    add_steel_guardrail(mb, 720.45, 601.5, 720.45, 607.3, y0=1.0)

    add_neon_totem(mb, 706.5, 1.0, 607.45, height=3.7, base_depth=0.0)
    add_neon_totem(mb, 720.45, 1.0, 604.5, height=3.6, base_depth=0.0)

    add_industrial_lamp(mb, 704.5, 1.0, 607.45, height=3.05, base_depth=0.0)
    add_industrial_lamp(mb, 720.45, 1.0, 601.5, height=3.05, base_depth=0.0)
    add_industrial_lamp(mb, 720.45, 1.0, 607.3, height=3.05, base_depth=0.0)


def build_079_geometry(mb: MeshBuilder) -> None:
    """Chunk 079 (SW, x=672..703, z=608..639): Commercial Neon Gantry, Guardrails & Streetlamps."""
    # 1. Central Veilstone Commercial Neon Boulevard Gantry spanning z=615.5..620.4 at x=698.5
    add_neon_gantry(mb, 698.5, 615.5, 698.5, 620.45, y_pillar_base=0.0, y_walk=0.0, clearance=3.55, sign_h=0.86)

    # 2. Industrial Steel Terrace Guardrails on blocked SW Houses rims & Alley wall (y0 = 1.0)
    add_steel_guardrail(mb, 689.5, 620.45, 700.5, 620.45, y0=1.0)
    add_steel_guardrail(mb, 686.5, 626.45, 700.5, 626.45, y0=1.0)
    add_steel_guardrail(mb, 703.45, 620.6, 703.45, 626.3, y0=1.0)

    # 3. Industrial Sodium Streetlamps on blocked terrace corners
    add_industrial_lamp(mb, 692.5, 2.0, 615.5, height=2.95, base_depth=1.0)
    add_industrial_lamp(mb, 689.5, 1.0, 620.45, height=3.05, base_depth=0.0)
    add_industrial_lamp(mb, 686.5, 1.0, 626.45, height=3.05, base_depth=0.0)
    add_industrial_lamp(mb, 693.5, 1.0, 626.45, height=3.05, base_depth=0.0)
    add_industrial_lamp(mb, 700.5, 1.0, 626.45, height=3.05, base_depth=0.0)
    add_industrial_lamp(mb, 703.45, 1.0, 620.45, height=3.05, base_depth=0.0)
    add_industrial_lamp(mb, 703.45, 1.0, 626.45, height=3.05, base_depth=0.0)


def build_080_geometry(mb: MeshBuilder) -> None:
    """Chunk 080 (SE, x=704..735, z=608..639): THE METEOR SHRINE SANCTUARY + GAME CORNER NEON DISTRICT."""
    # =========================================================================
    # A. THE METEOR SHRINE SANCTUARY (Fallen Star / Mega Evolution Birthplace!)
    # =========================================================================
    # 1. Cosmic Star-Mosaic Sanctuary Paving (flat y = 0.03 strictly on the flat y=0.0 esplanade)
    mb.box("vs_starstone", 721.1, 0.03, 615.2, 726.9, 0.03, 631.2, uv_scale=0.5, faces="top")
    mb.box("vs_starstone", 727.2, 0.03, 634.0, 731.8, 0.03, 635.6, uv_scale=0.5, faces="top")

    # Luminous prismatic starlight trim borders framing the Grand Sanctuary Esplanade (y = 0.045)
    mb.box("vs_mega_glow", 721.15, 0.045, 615.25, 721.30, 0.045, 631.15, faces="top",
           uv_rect=(0.05, 0.05, 0.95, 0.95), color=(220, 240, 255))
    mb.box("vs_mega_glow", 726.70, 0.045, 615.25, 726.85, 0.045, 631.15, faces="top",
           uv_rect=(0.05, 0.05, 0.95, 0.95), color=(220, 240, 255))
    mb.box("vs_mega_glow", 721.15, 0.045, 615.25, 726.85, 0.045, 615.40, faces="top",
           uv_rect=(0.05, 0.05, 0.95, 0.95), color=(220, 240, 255))
    mb.box("vs_mega_glow", 721.15, 0.045, 631.00, 726.85, 0.045, 631.15, faces="top",
           uv_rect=(0.05, 0.05, 0.95, 0.95), color=(220, 240, 255))

    # Central Fallen Star Cosmic Compass Mosaic at heart of the Sanctuary Esplanade
    add_star_compass_mosaic(mb, 724.0, 0.05, 623.2, r=2.15)

    # Inner Main Crater Star-Ring Floor (flat y = -1.96 on flat y=-2.0 crater floor around Meteorites & Staraptite!)
    mb.box("vs_starstone", 730.15, -1.96, 629.15, 732.85, -1.96, 630.85, uv_scale=0.5, faces="top")
    mb.box("vs_mega_glow", 730.15, -1.95, 629.15, 732.85, -1.95, 629.28, faces="top",
           uv_rect=(0.05, 0.05, 0.95, 0.95), color=(235, 248, 255))
    mb.box("vs_mega_glow", 730.15, -1.95, 630.72, 732.85, -1.95, 630.85, faces="top",
           uv_rect=(0.05, 0.05, 0.95, 0.95), color=(235, 248, 255))

    # 2. Monumental Carved Basalt-and-Starlight Torii / Shrine Gateway Arches
    # West Sanctuary Gateway Arch spanning z=615.5..620.5 at x=720.5 (frames the city avenue into the Shrine!)
    add_shrine_torii_arch(mb, 720.5, 615.5, 720.5, 620.5, y0=0.0, height=4.7, base_depth=-0.5)
    # North Sanctuary Gateway Arch spanning x=720.5..727.5 at z=615.5 (shares corner pillar (720.5, 615.5)!)
    add_shrine_torii_arch(mb, 720.5, 615.5, 727.5, 615.5, y0=0.0, height=4.7, base_depth=-0.9, skip_p0=True)

    # 3. 4 Carved Basalt Shrine Monoliths inlaid with glowing prismatic Mega Starlight crystals
    add_shrine_monolith(mb, 727.5, 0.0, 617.5, height=4.1, base_depth=-1.0)  # Speed Crater SW rim
    add_shrine_monolith(mb, 733.5, 0.0, 622.5, height=4.1, base_depth=-1.0)  # Normal Crater E rim
    add_shrine_monolith(mb, 728.5, 0.0, 627.5, height=4.4, base_depth=-1.0)  # Main Crater NW rim
    add_shrine_monolith(mb, 734.5, 0.0, 632.5, height=4.4, base_depth=-1.0)  # Main Crater SE rim

    # 4. 2 Southern Sanctuary Approach Crystal Cairns guiding players toward the south red Torii & stairs
    add_shrine_cairn(mb, 724.5, 0.0, 632.5, height=2.35, base_depth=-1.0)
    add_shrine_cairn(mb, 724.5, 0.0, 635.5, height=2.35, base_depth=-1.0)

    # =========================================================================
    # B. COMMERCIAL NEON DISTRICT (Game Corner, Prize Exchange & Pokecenter)
    # =========================================================================
    # 5. Twin Commercial Neon Boulevard Gantries spanning Pokecenter <-> Game Corner avenue (z=615.5..620.45)
    add_neon_gantry(mb, 707.5, 615.5, 707.5, 620.45, y_pillar_base=0.0, y_walk=0.0, clearance=3.55, sign_h=0.86)
    add_neon_gantry(mb, 713.5, 615.5, 713.5, 620.45, y_pillar_base=0.0, y_walk=0.0, clearance=3.55, sign_h=0.86)

    # 6. Game Corner / Prize Exchange Center Standing Neon Totem (between the two south staircases)
    add_neon_totem(mb, 711.5, 1.0, 626.45, height=3.8, base_depth=0.0)

    # 7. Industrial Steel Terrace Guardrails on blocked Pokecenter & Game Corner cliff edges (y0 = 1.0)
    add_steel_guardrail(mb, 707.6, 615.5, 709.6, 615.5, y0=1.0)
    add_steel_guardrail(mb, 713.4, 615.5, 719.6, 615.5, y0=1.0)
    add_steel_guardrail(mb, 720.45, 608.5, 720.45, 614.7, y0=1.0)

    add_steel_guardrail(mb, 708.4, 626.45, 714.6, 626.45, y0=1.0)
    add_steel_guardrail(mb, 718.3, 626.45, 720.3, 626.45, y0=1.0)
    add_steel_guardrail(mb, 720.45, 621.3, 720.45, 626.2, y0=1.0)

    # 8. Industrial Sodium Streetlamps on blocked terrace corners
    add_industrial_lamp(mb, 707.5, 1.0, 608.5, height=3.05, base_depth=0.0)
    add_industrial_lamp(mb, 720.45, 1.0, 610.5, height=3.05, base_depth=0.0)
    add_industrial_lamp(mb, 708.5, 1.0, 626.45, height=3.05, base_depth=0.0)
    add_industrial_lamp(mb, 714.5, 1.0, 626.45, height=3.05, base_depth=0.0)
    add_industrial_lamp(mb, 718.5, 1.0, 626.45, height=3.05, base_depth=0.0)
    add_industrial_lamp(mb, 720.45, 1.0, 626.45, height=3.05, base_depth=0.0)


BUILDERS = {
    77: build_077_geometry,
    78: build_078_geometry,
    79: build_079_geometry,
    80: build_080_geometry,
}


# ---------------------------------------------------------------------------
# Verification & Packing
# ---------------------------------------------------------------------------

def load_protected_event_tiles() -> dict[tuple[int, int], list[str]]:
    ev = json.loads(EVENTS_PATH.read_text())
    protected: dict[tuple[int, int], list[str]] = {}
    for e in ev["warp_events"]:
        protected.setdefault((e["x"], e["z"]), []).append(f"warp:{e['id']}")
    for e in ev["bg_events"]:
        label = e.get("script", e.get("hidden_item", "bg"))
        protected.setdefault((e["x"], e["z"]), []).append(f"bg:{label}")
    for e in ev["object_events"]:
        protected.setdefault((e["x"], e["z"]), []).append(f"obj:{e['id']}")
    for e in ev["coord_events"]:
        for dx in range(e["width"]):
            for dz in range(e["length"]):
                protected.setdefault((e["x"] + dx, e["z"] + dz), []).append(f"coord:{e['script']}")
    return protected


def verify_added_geometry(
    mid: int,
    origin: tuple[int, int],
    permissions: bytes,
    mb: MeshBuilder,
    protected_tiles: dict[tuple[int, int], list[str]],
) -> None:
    """Mathematically verify every added face respects chunk bounds, walkable tiles,
    and all warp/meteorite/NPC event tiles."""
    ox, oz = origin
    x_min_c, x_max_c = ox * 32.0, (ox + 1) * 32.0
    z_min_c, z_max_c = oz * 32.0, (oz + 1) * 32.0

    def tile_col(wx: int, wz: int) -> int:
        tx, tz = wx - ox * 32, wz - oz * 32
        if 0 <= tx < 32 and 0 <= tz < 32:
            return permissions[(tz * 32 + tx) * 2 + 1]
        return 128

    for mname, me in mb.meshes.items():
        pos = me["positions"]
        for p in pos:
            assert x_min_c - 0.05 <= p[0] <= x_max_c + 0.05, (
                f"map_data_{mid:03d} ({mname}) vertex x={p[0]} outside chunk [{x_min_c}, {x_max_c}]"
            )
            assert z_min_c - 0.05 <= p[2] <= z_max_c + 0.05, (
                f"map_data_{mid:03d} ({mname}) vertex z={p[2]} outside chunk [{z_min_c}, {z_max_c}]"
            )

        for face in list(me["quads"]) + list(me["tris"]):
            pts = [pos[i] for i in face]
            ys = [p[1] for p in pts]
            min_y, max_y = min(ys), max(ys)
            # Ground inlays (y <= 0.12) and high overhead spans (min_y >= 3.20) are safe above walkable tiles
            if max_y <= 0.12 or min_y >= 3.20:
                continue
            # Otherwise this is a solid vertical obstacle: every interior point of its
            # footprint MUST sit on a blocked tile and MUST NOT touch any event tile!
            xs = [p[0] for p in pts]
            zs = [p[2] for p in pts]
            cx = sum(xs) / len(pts)
            cz = sum(zs) / len(pts)
            sample_pts = [(cx, cz)]
            for px, pz in zip(xs, zs):
                # Pull each vertex 0.02 inward toward face center so flush borders stay inside their tile
                ix = px + (0.02 if cx > px else (-0.02 if cx < px else 0.0))
                iz = pz + (0.02 if cz > pz else (-0.02 if cz < pz else 0.0))
                sample_pts.append((ix, iz))
            for sx, sz in sample_pts:
                wx, wz = int(math.floor(sx)), int(math.floor(sz))
                c = tile_col(wx, wz)
                assert c != 0, (
                    f"map_data_{mid:03d} ({mname}) solid vertical face at ({sx:.2f}, {min_y:.2f}..{max_y:.2f}, {sz:.2f}) "
                    f"encroaches on WALKABLE tile ({wx}, {wz})!"
                )
                assert (wx, wz) not in protected_tiles, (
                    f"map_data_{mid:03d} ({mname}) solid face overlaps protected event tile "
                    f"({wx}, {wz}): {protected_tiles[(wx, wz)]}!"
                )


def build_and_verify_chunk(
    mid: int,
    origin: tuple[int, int],
    label: str,
    tex_names: set[str],
    pal_names: set[str],
    protected_tiles: dict[tuple[int, int], list[str]],
    write: bool = True,
) -> dict:
    raw_stock = subprocess.check_output(
        ["git", "show", f"main:res/field/mapmodels/data/map_data_{mid:03d}.bin"],
        cwd=str(ROOT),
    )
    u_stock = mapdata.unpack(raw_stock)
    bmd_stock = nsbmd.parse_bmd(u_stock["model"])
    stock_mesh = nsbmd.model_to_mesh(bmd_stock["models"][0], list(origin))

    mb = MeshBuilder()
    BUILDERS[mid](mb)

    # Verify placement safety BEFORE packing
    verify_added_geometry(mid, origin, u_stock["permissions"], mb, protected_tiles)

    existing_mats = {m["name"] for m in stock_mesh["materials"]}
    merged_mats = list(stock_mesh["materials"])
    for m in make_veilstone_materials():
        if m["name"] not in existing_mats:
            merged_mats.append(m)
    merged_meshes = list(stock_mesh["meshes"]) + list(mb.meshes.values())

    merged_doc = {
        "name": f"map_data_{mid:03d}",
        "origin_tile": list(origin),
        "materials": merged_mats,
        "meshes": merged_meshes,
    }
    model = nsbmd.mesh_to_model(merged_doc, origin, name=f"map_data_{mid:03d}", pos_scale=0x40000)
    bmd_bytes = nsbmd.build_bmd([model])
    out_bytes = mapdata.pack(u_stock["permissions"], u_stock["props"], bmd_bytes, u_stock["bdhc"])

    # Full round-trip verification via mapdata.unpack + nsbmd.parse_bmd
    assert len(out_bytes) < MAX_CHUNK_BYTES, f"map_data_{mid:03d} size {len(out_bytes)}B >= {MAX_CHUNK_BYTES}B!"
    rt_u = mapdata.unpack(out_bytes)
    assert rt_u["permissions"] == u_stock["permissions"], f"map_data_{mid:03d} permissions altered!"
    assert rt_u["props"] == u_stock["props"], f"map_data_{mid:03d} props altered!"
    assert rt_u["bdhc"] == u_stock["bdhc"], f"map_data_{mid:03d} bdhc altered!"

    rt_bmd = nsbmd.parse_bmd(rt_u["model"])
    assert len(rt_bmd["models"]) == 1, f"map_data_{mid:03d} expected 1 model!"
    rt_model = rt_bmd["models"][0]
    missing_tex = []
    missing_pal = []
    for mat in rt_model["materials"]:
        t = mat.get("texture")
        p = mat.get("palette")
        if t and t not in tex_names:
            missing_tex.append((mat["name"], t))
        if p and p not in pal_names:
            missing_pal.append((mat["name"], p))
    assert not missing_tex, f"map_data_{mid:03d} missing textures in map_texture_set_011: {missing_tex}"
    assert not missing_pal, f"map_data_{mid:03d} missing palettes in map_texture_set_011: {missing_pal}"

    stock_polys = sum(len(me["tris"]) + len(me["quads"]) for me in stock_mesh["meshes"])
    added_polys = sum(len(me["tris"]) + len(me["quads"]) for me in mb.meshes.values())
    total_polys = stock_polys + added_polys

    out_path = DATA_DIR / f"map_data_{mid:03d}.bin"
    if write:
        out_path.write_bytes(out_bytes)

    print(
        f"map_data_{mid:03d} (Veilstone {label}, chunk {origin}): "
        f"file={len(out_bytes)}B (stock {len(raw_stock)}B, < {MAX_CHUNK_BYTES}B), "
        f"model={len(bmd_bytes)}B, polys={total_polys} (+{added_polys}), "
        f"mats={len(rt_model['materials'])}, missing_tex=0, perms/props/bdhc=EXACT"
    )
    return {
        "id": mid,
        "label": label,
        "origin": origin,
        "file_bytes": len(out_bytes),
        "stock_bytes": len(raw_stock),
        "model_bytes": len(bmd_bytes),
        "total_polys": total_polys,
        "added_polys": added_polys,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Veilstone City Gen 5 map chunks 077..080")
    parser.add_argument("--write", action="store_true", help="Write rebuilt map_data_077..080.bin")
    parser.add_argument("--dry-run", action="store_true", help="Build and verify without writing files")
    args = parser.parse_args()
    write = True if args.write or not args.dry_run else False

    tex_parsed = nsbtx.parse(TEXSET_PATH.read_bytes())
    tex_names = {t["name"] for t in tex_parsed["textures"]}
    pal_names = {p["name"] for p in tex_parsed["palettes"]}
    vram_t, vram_p = nsbtx.vram_usage(tex_parsed)
    print(f"Loaded {TEXSET_PATH.relative_to(ROOT)}: {len(tex_names)} textures, {len(pal_names)} palettes, VRAM={vram_t + vram_p}B")

    protected_tiles = load_protected_event_tiles()
    for mid, origin, label in CHUNKS:
        build_and_verify_chunk(mid, origin, label, tex_names, pal_names, protected_tiles, write=write)


if __name__ == "__main__":
    main()
