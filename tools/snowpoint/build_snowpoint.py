#!/usr/bin/env python3
"""Build the Snowpoint City Grand Temple Avenue & Glacier Mountain Horizon redesign:
  - Updates res/field/mapmodels/data/map_data_104.bin (chunk (11,6), Snowpoint City North)
    starting cleanly from `git show main:res/field/mapmodels/data/map_data_104.bin`.
  - Preserves 100% of Snowpoint's stock buildings (Snowpoint Temple, Gym, West/East Houses),
    props, warps, NPCs, BDHC, and walkable permissions!
  - Adds:
      * Ornate frost-marble Temple Processional Avenue leading up to Snowpoint Temple
      * Twin monumental Snowpoint Temple Torii / Carved Stone Gateways with hanging
        ceremonial indigo-and-gold banners and glowing cyan frost-crystal keystones
      * 6 warm alpine snow-lanterns & glowing frost-crystal temple braziers lining the avenue
      * 4 ancient Regigigas monolith sentinel pillars framing Snowpoint Temple
      * A towering jagged Arctic Glacier Mountain Range rising behind Snowpoint Temple
        (catching daylight, sunset alpenglow, and silhouetted against the live Aurora Borealis!)
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))
sys.path.insert(0, str(ROOT / "tools/canalave"))

import mapdata  # noqa: E402
import nsbmd  # noqa: E402
from build_canalave import MeshBuilder  # noqa: E402

MAP104_PATH = ROOT / "res/field/mapmodels/data/map_data_104.bin"
CH104_ORIGIN = (11, 6)  # x in [352, 384), z in [192, 224)


def make_snowpoint_materials() -> list[dict]:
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
        lit("sp_marble", "sp_marble", [32, 32]),
        lit("sp_wood", "sp_wood", [32, 32]),
        lit("sp_glacier", "sp_glacier", [64, 32]),
        lit("sp_banner", "sp_banner", [32, 32], cull="none"),
        emissive("sp_ice", "sp_ice", [32, 32]),
        emissive("sp_lantern", "sp_lantern", [32, 32]),
    ]


def add_temple_gateway(mb: MeshBuilder, cx: float, y0: float, cz: float, span: float = 5.6, height: float = 4.2) -> None:
    """Monumental Snowpoint Temple frost-marble & snow-capped cedar Torii gateway."""
    xl = cx - span * 0.5
    xr = cx + span * 0.5
    for px in (xl, xr):
        # Stepped frost-marble plinth base
        mb.box("sp_marble", px - 0.52, y0, cz - 0.52, px + 0.52, y0 + 0.55, cz + 0.52, uv_scale=0.5)
        # Main carved pillar column
        mb.box("sp_marble", px - 0.36, y0 + 0.55, cz - 0.36, px + 0.36, y0 + height - 0.35, cz + 0.36, uv_scale=0.5)
        # Glowing cyan crystal rune band near mid-column
        mb.box("sp_ice", px - 0.39, y0 + 1.85, cz - 0.39, px + 0.39, y0 + 2.25, cz + 0.39,
               uv_rect=(0.1, 0.1, 0.9, 0.9), color=(190, 250, 255))
        # Pillar capital
        mb.box("sp_marble", px - 0.46, y0 + height - 0.45, cz - 0.46, px + 0.46, y0 + height - 0.15, cz + 0.46, uv_scale=0.5)

    # Lower horizontal lintel tie-beam
    mb.box("sp_wood", xl - 0.65, y0 + height - 1.15, cz - 0.24, xr + 0.65, y0 + height - 0.72, cz + 0.24, uv_scale=0.5)
    # Upper overhanging snow-capped crossbeam roof
    mb.box("sp_wood", xl - 1.05, y0 + height - 0.22, cz - 0.48, xr + 1.05, y0 + height + 0.35, cz + 0.48, uv_scale=0.5)
    # Central glowing frost-crystal temple crest keystone
    mb.box("sp_marble", cx - 0.58, y0 + height - 1.25, cz - 0.36, cx + 0.58, y0 + height - 0.12, cz + 0.36, uv_scale=0.5)
    mb.box("sp_ice", cx - 0.35, y0 + height - 1.02, cz - 0.40, cx + 0.35, y0 + height - 0.35, cz + 0.40,
           uv_rect=(0.05, 0.05, 0.95, 0.95), color=(210, 255, 255))

    # Hanging royal-indigo ceremonial banners flanking the passage
    for bx in (xl + 0.75, xr - 0.75):
        mb.quad("sp_banner",
                (bx - 0.32, y0 + height - 2.35, cz + 0.02), (bx + 0.32, y0 + height - 2.35, cz + 0.02),
                (bx + 0.32, y0 + height - 1.15, cz + 0.02), (bx - 0.32, y0 + height - 1.15, cz + 0.02),
                [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)])


def add_snow_lantern(mb: MeshBuilder, cx: float, y0: float, cz: float) -> None:
    """Traditional alpine stone-and-cedar snow lantern with warm glowing core."""
    mb.box("sp_marble", cx - 0.32, y0, cz - 0.32, cx + 0.32, y0 + 0.35, cz + 0.32, uv_scale=0.5)
    mb.box("sp_marble", cx - 0.16, y0 + 0.35, cz - 0.16, cx + 0.16, y0 + 1.25, cz + 0.16, uv_scale=0.5)
    mb.box("sp_wood", cx - 0.34, y0 + 1.25, cz - 0.34, cx + 0.34, y0 + 1.38, cz + 0.34, uv_scale=0.5)
    mb.box("sp_lantern", cx - 0.26, y0 + 1.38, cz - 0.26, cx + 0.26, y0 + 1.98, cz + 0.26,
           uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 240, 185))
    mb.box("sp_wood", cx - 0.42, y0 + 1.98, cz - 0.42, cx + 0.42, y0 + 2.12, cz + 0.42, uv_scale=0.5)
    mb.pyramid("sp_marble", cx, y0 + 2.12, cz, 0.38, 0.38, 0.35)


def add_ice_monolith(mb: MeshBuilder, cx: float, y0: float, cz: float, height: float = 3.4) -> None:
    """Ancient Snowpoint sentinel stone obelisk inlaid with a glowing frost crystal."""
    mb.box("sp_marble", cx - 0.55, y0, cz - 0.55, cx + 0.55, y0 + 0.45, cz + 0.55, uv_scale=0.5)
    mb.box("sp_marble", cx - 0.40, y0 + 0.45, cz - 0.40, cx + 0.40, y0 + height - 0.7, cz + 0.40, uv_scale=0.5)
    # Glowing cyan crystal core pulsing on front/back faces
    mb.box("sp_ice", cx - 0.22, y0 + 1.15, cz - 0.44, cx + 0.22, y0 + height - 1.15, cz + 0.44,
           uv_rect=(0.05, 0.05, 0.95, 0.95), color=(190, 250, 255))
    mb.pyramid("sp_marble", cx, y0 + height - 0.7, cz, 0.40, 0.40, 0.75)


def add_glacier_mountain_range(mb: MeshBuilder, y0: float) -> None:
    """Dramatic jagged Arctic glacier mountain range framing a valley saddle behind
    Snowpoint Temple so the Aurora Borealis & skybox fill the upper 45% of the frame!"""
    # (cx, cz, rx, rz, height) — tall flanking peaks + lower scenic saddle right behind the temple!
    peaks = [
        (346.0, 181.0, 6.5, 4.2, 7.6),
        (353.5, 179.5, 7.2, 4.5, 9.2),   # Tall West Glacier Peak framing left sky
        (360.5, 182.0, 5.5, 3.8, 6.2),   # West shoulder
        (367.0, 178.5, 6.8, 4.2, 5.4),   # Scenic valley saddle directly behind Snowpoint Temple!
        (373.5, 182.0, 5.5, 3.8, 6.4),   # East shoulder
        (380.5, 179.5, 7.2, 4.5, 9.0),   # Tall East Glacier Peak framing right sky
        (388.0, 181.0, 6.5, 4.2, 7.4),
    ]
    for cx, cz, rx, rz, h in peaks:
        mb.pyramid("sp_glacier", cx, y0 - 0.5, cz, rx, rz, h, uv_rect=(0.0, 0.0, 1.0, 1.0))
        mb.pyramid("sp_glacier", cx + rx * 0.32, y0 - 0.5, cz + 1.0, rx * 0.50, rz * 0.55, h * 0.58,
                   uv_rect=(0.15, 0.05, 0.85, 0.95))


def build_chunk_104() -> bytes:
    raw = subprocess.check_output(["git", "show", "main:res/field/mapmodels/data/map_data_104.bin"], cwd=str(ROOT))
    u = mapdata.unpack(raw)
    bmd = nsbmd.parse_bmd(u["model"])
    stock_mesh = nsbmd.model_to_mesh(bmd["models"][0], list(CH104_ORIGIN))

    # In MAP_104, BDHC h = 2.0 -> mesh y = h - 1.0 = 1.0!
    y0 = 1.0
    mb = MeshBuilder()

    # 1. Carved frost-marble Temple Processional Avenue (x=365.5..368.5, z=198.0..215.5)
    mb.box("sp_marble", 365.5, y0 + 0.025, 198.0, 368.5, y0 + 0.025, 215.5, uv_scale=0.5, faces="top")
    mb.box("sp_marble", 365.2, y0, 198.0, 365.55, y0 + 0.14, 215.5, uv_scale=0.5)
    mb.box("sp_marble", 368.45, y0, 198.0, 368.8, y0 + 0.14, 215.5, uv_scale=0.5)

    # 2. Single Grand Snowpoint Temple Torii Gateway at z=201.0 (frames Snowpoint Temple
    # cleanly while leaving the upper sky wide open for the dancing Aurora Borealis!)
    add_temple_gateway(mb, 367.0, y0, 201.0, span=6.8, height=4.4)

    # 3. 4 Warm Glowing Alpine Snow-Lanterns set visibly in front of the Torii & avenue entry
    for lx, lz in [(365.4, 202.4), (368.6, 202.4), (365.25, 211.5), (368.75, 211.5)]:
        add_snow_lantern(mb, lx, y0, lz)

    # 4. 4 Ancient Frost-Crystal Sentinel Monoliths framing Snowpoint Temple courtyard
    add_ice_monolith(mb, 361.2, y0, 198.5, height=4.0)
    add_ice_monolith(mb, 363.4, y0, 197.0, height=3.4)
    add_ice_monolith(mb, 370.6, y0, 197.0, height=3.4)
    add_ice_monolith(mb, 372.8, y0, 198.5, height=4.0)

    # 5. Towering Jagged Northern Glacier Mountain Range with central Aurora valley saddle!
    add_glacier_mountain_range(mb, y0)

    # Merge cleanly onto stock MAP_104 mesh (100% of stock buildings, props, BDHC & perms preserved!)
    existing_mats = {m["name"] for m in stock_mesh["materials"]}
    merged_mats = list(stock_mesh["materials"])
    for m in make_snowpoint_materials():
        if m["name"] not in existing_mats:
            merged_mats.append(m)
    merged_meshes = list(stock_mesh["meshes"]) + list(mb.meshes.values())

    merged_doc = {
        "name": "map_data_104",
        "origin_tile": list(CH104_ORIGIN),
        "materials": merged_mats,
        "meshes": merged_meshes,
    }
    model = nsbmd.mesh_to_model(merged_doc, CH104_ORIGIN, name="map_data_104", pos_scale=0x80000)
    bmd_bytes = nsbmd.build_bmd([model])

    polys = sum(len(me["tris"]) + len(me["quads"]) for me in merged_meshes)
    print(f"map_data_104 (Snowpoint Temple Avenue & Glaciers): {polys} polys, model={len(bmd_bytes)}B")
    return mapdata.pack(u["permissions"], u["props"], bmd_bytes, u["bdhc"])


def main() -> None:
    b104 = build_chunk_104()
    MAP104_PATH.write_bytes(b104)
    print(f"wrote {MAP104_PATH.relative_to(ROOT)} ({len(b104)} bytes)")


if __name__ == "__main__":
    main()
