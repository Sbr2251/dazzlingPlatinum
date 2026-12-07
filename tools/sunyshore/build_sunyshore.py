#!/usr/bin/env python3
"""Build the Sunyshore City Solar Observatory Pier & Distant Pokemon League Falls
Horizon redesign on res/field/mapmodels/data/map_data_096.bin (chunk (26, 23)).

Preserves 100% of Sunyshore's stock buildings, props, NPCs (including Jasmine at
(857,741) and Garius at (855,747)), warps, BDHC, and walkable permissions!
"""

from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))
sys.path.insert(0, str(ROOT / "tools/canalave"))

import mapdata  # noqa: E402
import nsbmd  # noqa: E402
from build_canalave import MeshBuilder  # noqa: E402

MAP096_PATH = ROOT / "res/field/mapmodels/data/map_data_096.bin"
CH096_ORIGIN = (26, 23)  # x in [832, 864), z in [736, 768)


def make_sunyshore_materials() -> list[dict]:
    def lit(name: str, tex: str, size: list[int], cull: str = "back", c0: bool = False) -> dict:
        return {
            "name": name,
            "texture": tex,
            "palette": tex + "_pl",
            "size": size,
            "alpha": 31,
            "repeat": [True, True],
            "polygon_attr": {"lights": 1, "cull": cull, "fog": True, "alpha": 31, "polygon_id": 0},
            "tex_param": {"repeat_s": True, "repeat_t": True, "color0_transparent": c0},
        }

    def emissive(name: str, tex: str, size: list[int]) -> dict:
        return {
            "name": name,
            "texture": tex,
            "palette": tex + "_pl",
            "size": size,
            "alpha": 31,
            "repeat": [True, True],
            "polygon_attr": {"lights": 0, "cull": "none", "fog": False, "alpha": 31, "polygon_id": 0},
            "tex_param": {"repeat_s": True, "repeat_t": True, "color0_transparent": False},
        }

    return [
        lit("ss_solar", "ss_solar", [32, 32]),
        lit("ss_metal", "ss_metal", [32, 32]),
        lit("ss_rail", "ss_rail", [32, 32], cull="none", c0=True),
        lit("ss_cliff", "ss_cliff", [64, 32]),
        lit("ss_league", "ss_league", [32, 32]),
        emissive("ss_glow", "ss_glow", [32, 32]),
    ]


def add_solar_pylon(mb: MeshBuilder, cx: float, y0: float, cz: float, height: float = 3.2) -> None:
    """Sleek pearl-titanium Sunyshore solar energy pylon with glowing cyan/gold rings."""
    mb.box("ss_metal", cx - 0.34, y0, cz - 0.34, cx + 0.34, y0 + 0.45, cz + 0.34, uv_scale=0.5)
    mb.box("ss_metal", cx - 0.20, y0 + 0.45, cz - 0.20, cx + 0.20, y0 + height - 0.75, cz + 0.20, uv_scale=0.5)
    # Glowing electric-cyan lower band
    mb.box("ss_glow", cx - 0.26, y0 + height - 0.85, cz - 0.26, cx + 0.26, y0 + height - 0.55, cz + 0.26,
           uv_rect=(0.05, 0.05, 0.95, 0.45), color=(190, 255, 255))
    # Glowing solar-gold collector head
    mb.box("ss_glow", cx - 0.28, y0 + height - 0.45, cz - 0.28, cx + 0.28, y0 + height - 0.05, cz + 0.28,
           uv_rect=(0.05, 0.55, 0.95, 0.95), color=(255, 242, 160))
    mb.pyramid("ss_metal", cx, y0 + height - 0.05, cz, 0.30, 0.30, 0.35)


def add_league_waterfall_horizon(mb: MeshBuilder) -> None:
    """Sculpted distant Victory Road Island Bluff, Cascading Waterfall & Pokemon League
    Grand Citadel rising out of the northern Route 223 sea (z = 720.5..724.5) at crisp
    distant perspective scale so the spires, waterfall, open ocean & skybox shine together!"""
    cx, cz = 857.2, 722.4
    # Compact sculpted coastal island bluff with tapered rocky shoulders descending into open sea
    mb.box("ss_cliff", cx - 5.2, -0.6, cz - 1.6, cx - 1.2, 2.3, cz + 1.4, uv_rect=(0.01, 0.02, 0.72, 0.98))
    mb.box("ss_cliff", cx + 1.2, -0.6, cz - 1.6, cx + 5.2, 2.3, cz + 1.4, uv_rect=(0.01, 0.02, 0.72, 0.98))
    mb.pyramid("ss_cliff", cx - 6.8, -0.6, cz, 2.5, 1.6, 2.1, uv_rect=(0.02, 0.02, 0.70, 0.98))
    mb.pyramid("ss_cliff", cx + 6.8, -0.6, cz, 2.5, 1.6, 2.1, uv_rect=(0.02, 0.02, 0.70, 0.98))
    # Central waterfall gorge + gleaming cascading white waterfall!
    mb.box("ss_cliff", cx - 1.2, -0.6, cz - 1.6, cx + 1.2, 2.3, cz + 1.0, uv_rect=(0.01, 0.02, 0.72, 0.98))
    mb.quad("ss_cliff",
            (cx - 1.15, -0.55, cz + 1.12), (cx + 1.15, -0.55, cz + 1.12),
            (cx + 1.15, 2.28, cz + 1.12), (cx - 1.15, 2.28, cz + 1.12),
            [(0.76, 0.98), (0.99, 0.98), (0.99, 0.02), (0.76, 0.02)])
    # Luminous sea-foam plume at waterfall base
    mb.quad("ss_glow",
            (cx - 1.85, -0.45, cz + 1.38), (cx + 1.85, -0.45, cz + 1.38),
            (cx + 1.5, 0.14, cz + 1.38), (cx - 1.5, 0.14, cz + 1.38),
            [(0.05, 0.08), (0.95, 0.08), (0.95, 0.42), (0.05, 0.42)], color=(220, 248, 255))

    # Majestic Pokemon League Grand Citadel crowning the cliff summit (y = 2.3 .. 6.6) —
    # all sapphire spires & golden beacons sit cleanly in the middle of the skybox!
    mb.box("ss_league", cx - 3.3, 2.3, cz - 1.0, cx + 3.3, 3.65, cz + 0.8, uv_rect=(0.0, 0.38, 1.0, 1.0))
    for tx in (cx - 2.7, cx + 2.7):
        mb.box("ss_league", tx - 0.70, 2.3, cz - 0.9, tx + 0.70, 4.45, cz + 0.8, uv_rect=(0.0, 0.38, 1.0, 1.0))
        mb.pyramid("ss_league", tx, 4.45, cz - 0.05, 0.85, 0.85, 1.25, uv_rect=(0.05, 0.02, 0.95, 0.34))
        mb.box("ss_glow", tx - 0.12, 5.65, cz - 0.18, tx + 0.12, 5.95, cz + 0.06,
               uv_rect=(0.05, 0.55, 0.95, 0.95), color=(255, 235, 150))
    # Central Grand Keep & tall sapphire spire
    mb.box("ss_league", cx - 1.45, 3.65, cz - 0.85, cx + 1.45, 5.05, cz + 0.7, uv_rect=(0.0, 0.38, 1.0, 1.0))
    mb.pyramid("ss_league", cx, 5.05, cz - 0.05, 1.60, 1.05, 1.65, uv_rect=(0.05, 0.02, 0.95, 0.34))
    # Glowing golden League Beacon at summit + warm castle windows!
    mb.box("ss_glow", cx - 0.18, 6.65, cz - 0.24, cx + 0.18, 7.00, cz + 0.10,
           uv_rect=(0.05, 0.55, 0.95, 0.95), color=(255, 240, 160))
    mb.quad("ss_glow",
            (cx - 1.05, 4.10, cz + 0.74), (cx + 1.05, 4.10, cz + 0.74),
            (cx + 1.05, 4.45, cz + 0.74), (cx - 1.05, 4.45, cz + 0.74),
            [(0.05, 0.55), (0.95, 0.55), (0.95, 0.95), (0.05, 0.95)], color=(255, 230, 140))


def build_chunk_096() -> bytes:
    raw = subprocess.check_output(["git", "show", "main:res/field/mapmodels/data/map_data_096.bin"], cwd=str(ROOT))
    u = mapdata.unpack(raw)
    bmd = nsbmd.parse_bmd(u["model"])
    stock_mesh = nsbmd.model_to_mesh(bmd["models"][0], list(CH096_ORIGIN))

    # Beach overlook ground in MAP_096 (x=853..860, z=738..742) is BDHC h=1.0 -> mesh y = 0.0!
    y0 = 0.0
    mb = MeshBuilder()

    # 1. Sleek Photovoltaic Solar-Glass Observatory Pier Deck (x=853.4..860.6, z=737.4..742.8)
    mb.box("ss_solar", 853.4, y0 + 0.03, 737.4, 860.6, y0 + 0.03, 742.8, uv_scale=0.5, faces="top")
    mb.box("ss_metal", 853.2, -0.55, 737.2, 860.8, y0 + 0.03, 743.0, uv_scale=0.5, faces="north,west,east")
    # Clean metallic stair-step transition lip along the south pier rim (z=742.8..743.2)
    mb.box("ss_metal", 853.2, y0, 742.8, 860.8, y0 + 0.03, 743.0, uv_scale=0.5, faces="top,south")
    mb.box("ss_metal", 853.3, y0 - 0.02, 743.0, 860.7, y0 + 0.015, 743.2, uv_scale=0.5, faces="top,south,west,east")
    mb.quad("ss_glow",
            (853.95, y0 + 0.036, 742.84), (853.95, y0 + 0.036, 742.94),
            (860.05, y0 + 0.036, 742.94), (860.05, y0 + 0.036, 742.84),
            [(0.05, 0.05), (0.05, 0.45), (0.95, 0.45), (0.95, 0.05)], color=(180, 250, 255))
    # Glowing solar-cyan edge light strip along the north pier rim
    mb.quad("ss_glow",
            (853.4, y0 + 0.05, 737.42), (853.4, y0 + 0.05, 737.62),
            (860.6, y0 + 0.05, 737.62), (860.6, y0 + 0.05, 737.42),
            [(0.05, 0.05), (0.05, 0.45), (0.95, 0.45), (0.95, 0.05)], color=(180, 250, 255))

    # 2. Sleek Transparent Glass-and-Titanium Coastal Railings around the Overlook Pier
    mb.quad("ss_rail",
            (853.4, y0 + 0.03, 737.45), (860.6, y0 + 0.03, 737.45),
            (860.6, y0 + 0.78, 737.45), (853.4, y0 + 0.78, 737.45),
            [(0.0, 1.0), (3.6, 1.0), (3.6, 0.0), (0.0, 0.0)])
    mb.quad("ss_rail",
            (853.45, y0 + 0.03, 737.45), (853.45, y0 + 0.03, 742.8),
            (853.45, y0 + 0.78, 742.8), (853.45, y0 + 0.78, 737.45),
            [(0.0, 1.0), (2.65, 1.0), (2.65, 0.0), (0.0, 0.0)])
    mb.quad("ss_rail",
            (860.55, y0 + 0.03, 742.8), (860.55, y0 + 0.03, 737.45),
            (860.55, y0 + 0.78, 737.45), (860.55, y0 + 0.78, 742.8),
            [(0.0, 1.0), (2.65, 1.0), (2.65, 0.0), (0.0, 0.0)])

    # 3. 4 Sleek Sunyshore Solar Energy Pylons at the Pier corners + overarching Solar Arch at z=742.8
    add_solar_pylon(mb, 853.55, y0, 737.55, height=3.1)
    add_solar_pylon(mb, 860.45, y0, 737.55, height=3.1)
    add_solar_pylon(mb, 853.55, y0, 742.8, height=4.1)
    add_solar_pylon(mb, 860.45, y0, 742.8, height=4.1)
    # Graceful curved titanium solar arch spanning over the pier entrance (z=742.8) with raised camera clearance
    arch_pts = []
    for i in range(9):
        t = i / 8.0
        ax = 853.55 + (860.45 - 853.55) * t
        ay = 3.85 + 1.45 * math.sin(math.pi * t)
        arch_pts.append((ax, ay, 742.8))
    for i in range(8):
        mb.beam("ss_metal", arch_pts[i], arch_pts[i + 1], 0.16, uv_scale=1.0)
        mb.beam("ss_glow", (arch_pts[i][0], arch_pts[i][1] - 0.14, 742.8),
                (arch_pts[i + 1][0], arch_pts[i + 1][1] - 0.14, 742.8), 0.06, uv_scale=1.0,
                color=(180, 250, 255))

    # 4. Distant 3D Victory Road Waterfall Cliffs & Pokemon League Grand Citadel on the Northern Sea Horizon!
    add_league_waterfall_horizon(mb)

    existing_mats = {m["name"] for m in stock_mesh["materials"]}
    merged_mats = list(stock_mesh["materials"])
    for m in make_sunyshore_materials():
        if m["name"] not in existing_mats:
            merged_mats.append(m)
    merged_meshes = list(stock_mesh["meshes"]) + list(mb.meshes.values())

    merged_doc = {
        "name": "map_data_096",
        "origin_tile": list(CH096_ORIGIN),
        "materials": merged_mats,
        "meshes": merged_meshes,
    }
    model = nsbmd.mesh_to_model(merged_doc, CH096_ORIGIN, name="map_data_096", pos_scale=0x80000)
    bmd_bytes = nsbmd.build_bmd([model])

    polys = sum(len(me["tris"]) + len(me["quads"]) for me in merged_meshes)
    print(f"map_data_096 (Sunyshore Solar Pier & Pokemon League Horizon): {polys} polys, model={len(bmd_bytes)}B")
    return mapdata.pack(u["permissions"], u["props"], bmd_bytes, u["bdhc"])


def main() -> None:
    b096 = build_chunk_096()
    MAP096_PATH.write_bytes(b096)
    print(f"wrote {MAP096_PATH.relative_to(ROOT)} ({len(b096)} bytes)")


if __name__ == "__main__":
    main()
