#!/usr/bin/env python3
"""Extract authentic Gen 5 (Pokémon Iridium / BW2) 3D models & textures into
tools/mapcraft/gen5_kit/ so the Mapcraft compiler is 100% reproducible without
requiring /tmp/pokemon_iridium.nds at compile time.

Usage:
  /home/sreddy9/.venvs/desmume39/bin/python tools/mapcraft/extract_gen5_kit.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools" / "iridium"))
sys.path.insert(0, str(ROOT / "tools" / "lake_verity"))

import nsbmd  # noqa: E402
import nsbtx  # noqa: E402
import port_textures as pt  # noqa: E402

IRIDIUM_ROM = "/tmp/pokemon_iridium.nds"
KIT_DIR = HERE / "gen5_kit"
MODELS_DIR = KIT_DIR / "models"
TEX_DIR = KIT_DIR / "textures"


def save_tex_png(s: dict, tex_name: str, out_path: Path, pal_override: str | None = None) -> tuple[int, int]:
    pals = {p["name"]: p["colors"] for p in s["palettes"]}
    tx = next(t for t in s["textures"] if t["name"] == tex_name)
    pn = pal_override or nsbtx.guess_palette(tex_name, pals, pt.TEX_PAL_OVERRIDES)
    if not pn and len(s["palettes"]) == len(s["textures"]):
        pn = s["palettes"][s["textures"].index(tx)]["name"]
    if not pn and s["palettes"]:
        pn = s["palettes"][0]["name"]
    im = pt.decode_tex_pil(tx, pals.get(pn))
    im.save(out_path)
    return im.size


def extract_prop_model(bmd_bytes: bytes, out_name: str, shift_y: float = 0.0) -> dict:
    """Extract a single prop BMD0 from a/0/4/0, recentering XZ around (16, 16) -> (0, 0)."""
    parsed = nsbmd.parse_bmd(bmd_bytes)
    mdl = parsed["models"][0]
    mesh = nsbmd.model_to_mesh(mdl)
    mat_by_name = {m["name"]: m for m in mesh["materials"]}

    submeshes = []
    all_pts = []
    min_u, max_u, min_v, max_v = 1e9, -1e9, 1e9, -1e9
    total_tris, total_quads = 0, 0
    has_normals = False

    for sm in mesh["meshes"]:
        mat_info = mat_by_name.get(sm["material"], {})
        tex = mat_info.get("texture") or sm["material"]
        pal = mat_info.get("palette") or tex
        cull = mat_info.get("polygon_attr", {}).get("cull", "none")

        positions = [
            [round(p[0] - 16.0, 4), round(p[1] + shift_y, 4), round(p[2] - 16.0, 4)]
            for p in sm["positions"]
        ]
        all_pts.extend(positions)
        uvs = [[round(u[0], 4), round(u[1], 4)] for u in sm["uvs"]]
        for u, v in uvs:
            min_u, max_u = min(min_u, u), max(max_u, u)
            min_v, max_v = min(min_v, v), max(max_v, v)
        normals = [[round(n[0], 4), round(n[1], 4), round(n[2], 4)] for n in (sm["normals"] or []) if n is not None]
        if normals:
            has_normals = True
        colors = [list(c) for c in (sm["colors"] or []) if c is not None]

        tris = [list(t) for t in sm["tris"]]
        quads = [list(q) for q in sm["quads"]]
        total_tris += len(tris)
        total_quads += len(quads)

        submeshes.append({
            "material": sm["material"],
            "texture": tex,
            "palette": pal,
            "cull": cull,
            "positions": positions,
            "uvs": uvs,
            "normals": normals,
            "colors": colors,
            "tris": tris,
            "quads": quads,
        })

    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    zs = [p[2] for p in all_pts]
    out = {
        "name": out_name,
        "source_model": mdl["name"],
        "bbox": {
            "min": [round(min(xs), 3), round(min(ys), 3), round(min(zs), 3)],
            "max": [round(max(xs), 3), round(max(ys), 3), round(max(zs), 3)],
        },
        "stats": {
            "tris": total_tris,
            "quads": total_quads,
            "has_normals": has_normals,
            "uv_range": [round(min_u, 2), round(max_u, 2), round(min_v, 2), round(max_v, 2)],
        },
        "submeshes": submeshes,
    }
    (MODELS_DIR / f"{out_name}.json").write_text(json.dumps(out, indent=2))
    return out


def extract_single_tree_from_map(
    map_bmd: bytes,
    out_name: str,
    target_cx: float,
    target_cz: float,
    mat_filter: tuple[str, ...],
    radius: float = 2.5,
    base_y: float = 0.0,
) -> dict:
    """Isolate a single multi-plane Gen 5 3D tree from an outdoor map BMD0."""
    parsed = nsbmd.parse_bmd(map_bmd)
    mdl = parsed["models"][0]
    mesh = nsbmd.model_to_mesh(mdl)
    mat_by_name = {m["name"]: m for m in mesh["materials"]}

    submeshes = []
    all_pts = []
    total_tris, total_quads = 0, 0
    min_u, max_u, min_v, max_v = 1e9, -1e9, 1e9, -1e9

    for sm in mesh["meshes"]:
        mat = sm["material"]
        if not any(k in mat.lower() for k in mat_filter):
            continue
        mat_info = mat_by_name.get(mat, {})
        tex = mat_info.get("texture") or mat
        pal = mat_info.get("palette") or tex

        kept_quads = []
        kept_tris = []
        pos_map = {}
        positions, uvs, normals, colors = [], [], [], []

        def add_vert(vi: int) -> int:
            if vi in pos_map:
                return pos_map[vi]
            idx = len(positions)
            pos_map[vi] = idx
            p = sm["positions"][vi]
            positions.append([
                round(p[0] - target_cx, 4),
                round(p[1] - base_y, 4),
                round(p[2] - target_cz, 4),
            ])
            u = sm["uvs"][vi]
            uvs.append([round(u[0], 4), round(u[1], 4)])
            if sm["normals"]:
                n = sm["normals"][vi]
                normals.append([round(n[0], 4), round(n[1], 4), round(n[2], 4)])
            if sm["colors"]:
                colors.append(list(sm["colors"][vi]))
            return idx

        for q in sm["quads"]:
            pts = [sm["positions"][vi] for vi in q]
            qcx = sum(p[0] for p in pts) / 4.0
            qcz = sum(p[2] for p in pts) / 4.0
            if abs(qcx - target_cx) <= radius and abs(qcz - target_cz) <= radius:
                kept_quads.append([add_vert(vi) for vi in q])

        for t in sm["tris"]:
            pts = [sm["positions"][vi] for vi in t]
            tcx = sum(p[0] for p in pts) / 3.0
            tcz = sum(p[2] for p in pts) / 3.0
            if abs(tcx - target_cx) <= radius and abs(tcz - target_cz) <= radius:
                kept_tris.append([add_vert(vi) for vi in t])

        if not kept_quads and not kept_tris:
            continue

        all_pts.extend(positions)
        for u, v in uvs:
            min_u, max_u = min(min_u, u), max(max_u, u)
            min_v, max_v = min(min_v, v), max(max_v, v)
        total_tris += len(kept_tris)
        total_quads += len(kept_quads)

        submeshes.append({
            "material": mat,
            "texture": tex,
            "palette": pal,
            "cull": "none",
            "positions": positions,
            "uvs": uvs,
            "normals": normals,
            "colors": colors,
            "tris": kept_tris,
            "quads": kept_quads,
        })

    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    zs = [p[2] for p in all_pts]
    out = {
        "name": out_name,
        "source_model": mdl["name"],
        "bbox": {
            "min": [round(min(xs), 3), round(min(ys), 3), round(min(zs), 3)],
            "max": [round(max(xs), 3), round(max(ys), 3), round(max(zs), 3)],
        },
        "stats": {
            "tris": total_tris,
            "quads": total_quads,
            "has_normals": any(bool(s["normals"]) for s in submeshes),
            "uv_range": [round(min_u, 2), round(max_u, 2), round(min_v, 2), round(max_v, 2)],
        },
        "submeshes": submeshes,
    }
    (MODELS_DIR / f"{out_name}.json").write_text(json.dumps(out, indent=2))
    return out


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    TEX_DIR.mkdir(parents=True, exist_ok=True)

    bmd_props = pt.unpack_narc(pt.read_nds_file(IRIDIUM_ROM, "a/0/4/0"))
    bmd_maps = pt.unpack_narc(pt.read_nds_file(IRIDIUM_ROM, "a/0/6/5"))
    btx_out = pt.unpack_narc(pt.read_nds_file(IRIDIUM_ROM, "a/0/4/4"))
    btx_prop = pt.unpack_narc(pt.read_nds_file(IRIDIUM_ROM, "a/0/7/0"))

    # 1. Extract outdoor & prop textures
    out_tex_specs = [
        (25, "ki02ax", None),
        (25, "ki02bx", None),
        (25, "ki02dx", None),
        (3,  "ki02c",  None),
        (25, "ki02axbw2", None),
        (25, "ki02bxbw2", None),
        (39, "ki02dxbw2", None),
        (0,  "tree01_re", None),
        (0,  "tree01_un", None),
        (0,  "tree01gs",  None),
        (0,  "cliff01gs", None),
        (25, "gake01a",   None),
        (3,  "gake_michi", None),
        (116, "taki",     None),
        (116, "kemuri",   None),
        (0,  "sea_on",    None),
        (0,  "sea_un",    None),
        (2,  "bridge_a",  None),
    ]
    prop_tex_specs = [
        (6,   "as_toudai1", None),
        (6,   "as_toudai2", None),
        (6,   "as_mado",    None),
        (6,   "as_bench",   None),
        (126, "c13_ho04a",  None),
        (126, "c13_ho04b",  None),
        (126, "c13_ho03a",  None),
        (126, "c13_ho03b",  None),
        (0,   "h_mado",     None),
        (0,   "h_kage",     None),
        (126, "c13_ship_04_1", None),
        (126, "d5_conte01a_lm2", None),
        (126, "d5_conte02a_lm1", None),
        (4,   "ko_light",   None),
        (4,   "ko_pole",    None),
        (8,   "fu_rock",    None),
        (107, "taki_top",   None),
    ]

    print("=== Extracting Gen 5 Textures ===")
    for idx, tname, pal in out_tex_specs:
        s = nsbtx.parse(btx_out[idx])
        sz = save_tex_png(s, tname, TEX_DIR / f"{tname}.png", pal)
        print(f"  outdoor [{idx:3d}] {tname:18s} -> {sz[0]}x{sz[1]}")

    for idx, tname, pal in prop_tex_specs:
        s = nsbtx.parse(btx_prop[idx])
        sz = save_tex_png(s, tname, TEX_DIR / f"{tname}.png", pal)
        print(f"  prop    [{idx:3d}] {tname:18s} -> {sz[0]}x{sz[1]}")

    # 2. Extract Gen 5 3D trees
    print("\n=== Extracting Gen 5 3D Models ===")
    # From a/0/6/5[2] msbackup_16_14: tree at (11.0, 1.0)
    d2 = bmd_maps[2][bmd_maps[2].find(b"BMD0"):]
    oak = extract_single_tree_from_map(
        d2, "gen5_tree_oak", target_cx=11.0, target_cz=1.0,
        mat_filter=("ki02ax", "ki02bx", "ki02dx"), radius=1.5, base_y=0.25,
    )
    print(f"  {oak['name']:20s}: tris={oak['stats']['tris']} quads={oak['stats']['quads']} bbox={oak['bbox']} uv={oak['stats']['uv_range']}")

    # Autumn/warm variant: same 5-plane geometry, remapped to ki02*bw2
    autumn = json.loads(json.dumps(oak))
    autumn["name"] = "gen5_tree_autumn"
    for sm in autumn["submeshes"]:
        sm["texture"] = sm["texture"] + "bw2"
        sm["palette"] = sm["palette"] + "bw2"
        sm["material"] = sm["material"] + "bw2"
    (MODELS_DIR / "gen5_tree_autumn.json").write_text(json.dumps(autumn, indent=2))
    print(f"  {'gen5_tree_autumn':20s}: cloned 5-plane oak with bw2 warm autumn foliage")

    # Coastal angled 3D tree from a/0/6/5[11] map22_12c
    d11 = bmd_maps[11][bmd_maps[11].find(b"BMD0"):]
    coastal = extract_single_tree_from_map(
        d11, "gen5_tree_coastal", target_cx=2.0, target_cz=36.3,
        mat_filter=("tree01_re",), radius=2.5, base_y=0.0,
    )
    print(f"  {coastal['name']:20s}: tris={coastal['stats']['tris']} quads={coastal['stats']['quads']} bbox={coastal['bbox']} uv={coastal['stats']['uv_range']}")

    # 3. Extract Gen 5 Harbor & Route Hero Props from a/0/4/0
    prop_specs = [
        (110, "as_toudai"),
        (508, "dock_house"),
        (433, "c13_house_03"),
        (279, "misaki_h01"),
        (509, "docked_boat"),
        (510, "green_shipping"),
        (516, "orange_shipping"),
        (95,  "ko_light"),
        (115, "as_bench"),
        (235, "fu_rock"),
        (401, "wfall7_4dun"),
    ]
    for pid, pname in prop_specs:
        res = extract_prop_model(bmd_props[pid], pname)
        st = res["stats"]
        print(f"  {pname:20s}: tris={st['tris']:3d} quads={st['quads']:3d} norm={st['has_normals']} bbox={res['bbox']} uv={st['uv_range']}")


if __name__ == "__main__":
    main()
