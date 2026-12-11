#!/usr/bin/env python3
"""Blockbench (.bbmodel) JSON loader -> Mapcraft mesh format.

Supports standard Blockbench Java/Generic model JSON:
  - resolution: {"width": W, "height": H}
  - textures: [{"name": "...", "id": ..., ...}]
  - elements: [{"name": "...", "from": [x,y,z], "to": [x,y,z],
                "origin": [ox,oy,oz], "rotation": [rx,ry,rz],
                "faces": {"north": {"uv": [u0,v0,u1,v1], "texture": idx}, ...}}]

Coordinate convention:
  16 Blockbench units == 1.0 Mapcraft/Platinum tile (16 world units).
  UVs in Blockbench are in pixels (0..resolution.width, 0..resolution.height)
  and are converted to normalized tile UVs (1.0 == 1 full texture repeat).
  16px = 1 tile pixel-snapped UVs when `auto_uv` is used or explicit `uv` is given.

Usage:
  /home/sreddy9/.venvs/desmume39/bin/python tools/mapcraft/bbmodel.py tools/mapcraft/models/verity_stone_bridge.bbmodel
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

BB_UNITS_PER_TILE = 16.0

# Face vertex orders (CCW outward winding in Y-up right-handed space: +X right, +Y up, +Z south)
FACE_DEFS = {
    "up":    ([(0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)], (0.0, 1.0, 0.0)),
    "down":  ([(0, 0, 1), (0, 0, 0), (1, 0, 0), (1, 0, 1)], (0.0, -1.0, 0.0)),
    "north": ([(1, 1, 0), (1, 0, 0), (0, 0, 0), (0, 1, 0)], (0.0, 0.0, -1.0)),
    "south": ([(0, 1, 1), (0, 0, 1), (1, 0, 1), (1, 1, 1)], (0.0, 0.0, 1.0)),
    "west":  ([(0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1)], (-1.0, 0.0, 0.0)),
    "east":  ([(1, 1, 1), (1, 0, 1), (1, 0, 0), (1, 1, 0)], (1.0, 0.0, 0.0)),
}


def _rot_vec(v: tuple[float, float, float], rot_deg: list[float]) -> tuple[float, float, float]:
    x, y, z = v
    rx, ry, rz = (math.radians(a) for a in rot_deg)
    if rx:
        c, s = math.cos(rx), math.sin(rx)
        y, z = y * c - z * s, y * s + z * c
    if ry:
        c, s = math.cos(ry), math.sin(ry)
        x, z = x * c + z * s, -x * s + z * c
    if rz:
        c, s = math.cos(rz), math.sin(rz)
        x, y = x * c - y * s, x * s + y * c
    return (x, y, z)


def load_bbmodel(path: str | Path, palette_map: dict[str, str] | None = None, cull: str = "back") -> dict:
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    res = data.get("resolution", {"width": 16, "height": 16})
    res_w = float(res.get("width", 16))
    res_h = float(res.get("height", 16))

    textures = data.get("textures", [])
    tex_names = []
    for t in textures:
        name = Path(t.get("name", "default")).stem
        tex_names.append(name)

    # Group quads by texture name
    by_tex: dict[str, dict] = {}
    all_pts = []
    total_quads = 0
    min_u, max_u, min_v, max_v = 1e9, -1e9, 1e9, -1e9

    for elem in data.get("elements", []):
        if elem.get("visibility") is False:
            continue
        f_pt = elem["from"]
        t_pt = elem["to"]
        orig = elem.get("origin", [0.0, 0.0, 0.0])
        rot = elem.get("rotation", [0.0, 0.0, 0.0])
        has_rot = any(abs(a) > 1e-6 for a in rot)

        faces = elem.get("faces", {})
        for fname, fdata in faces.items():
            if not fdata or fdata.get("texture") is None:
                continue
            if fname not in FACE_DEFS:
                continue
            t_idx = fdata["texture"]
            if isinstance(t_idx, int) and 0 <= t_idx < len(tex_names):
                tname = tex_names[t_idx]
            else:
                tname = str(t_idx)

            sm = by_tex.setdefault(tname, {
                "material": tname,
                "texture": tname,
                "palette": (palette_map or {}).get(tname, tname),
                "cull": cull,
                "positions": [],
                "uvs": [],
                "normals": [],
                "colors": [],
                "tris": [],
                "quads": [],
            })

            corners, base_n = FACE_DEFS[fname]
            n_rot = _rot_vec(base_n, rot) if has_rot else base_n
            n_list = [round(n_rot[0], 4), round(n_rot[1], 4), round(n_rot[2], 4)]

            uv_px = fdata.get("uv", [0.0, 0.0, res_w, res_h])
            u0, v0, u1, v1 = [float(x) for x in uv_px]
            # Normalize pixel UVs to 0..1 (1.0 == 1 texture repeat)
            nu0, nv0 = round(u0 / res_w, 4), round(v0 / res_h, 4)
            nu1, nv1 = round(u1 / res_w, 4), round(v1 / res_h, 4)
            face_uvs = [(nu0, nv0), (nu0, nv1), (nu1, nv1), (nu1, nv0)]

            base_vi = len(sm["positions"])
            for ci, (cx, cy, cz) in enumerate(corners):
                px = f_pt[0] if cx == 0 else t_pt[0]
                py = f_pt[1] if cy == 0 else t_pt[1]
                pz = f_pt[2] if cz == 0 else t_pt[2]
                if has_rot:
                    rx, ry, rz = _rot_vec((px - orig[0], py - orig[1], pz - orig[2]), rot)
                    px, py, pz = rx + orig[0], ry + orig[1], rz + orig[2]
                pos = [
                    round(px / BB_UNITS_PER_TILE, 4),
                    round(py / BB_UNITS_PER_TILE, 4),
                    round(pz / BB_UNITS_PER_TILE, 4),
                ]
                sm["positions"].append(pos)
                all_pts.append(pos)
                u, v = face_uvs[ci]
                sm["uvs"].append([u, v])
                min_u, max_u = min(min_u, u), max(max_u, u)
                min_v, max_v = min(min_v, v), max(max_v, v)
                sm["normals"].append(n_list)
                sm["colors"].append([255, 255, 255])

            sm["quads"].append([base_vi, base_vi + 1, base_vi + 2, base_vi + 3])
            total_quads += 1

    xs = [pt[0] for pt in all_pts] or [0.0]
    ys = [pt[1] for pt in all_pts] or [0.0]
    zs = [pt[2] for pt in all_pts] or [0.0]
    return {
        "name": data.get("name", p.stem),
        "source_model": p.name,
        "bbox": {
            "min": [round(min(xs), 3), round(min(ys), 3), round(min(zs), 3)],
            "max": [round(max(xs), 3), round(max(ys), 3), round(max(zs), 3)],
        },
        "stats": {
            "tris": 0,
            "quads": total_quads,
            "has_normals": True,
            "uv_range": [round(min_u, 2), round(max_u, 2), round(min_v, 2), round(max_v, 2)],
        },
        "submeshes": list(by_tex.values()),
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: bbmodel.py <model.bbmodel>")
        sys.exit(1)
    m = load_bbmodel(sys.argv[1])
    print(f"{m['name']}: quads={m['stats']['quads']} bbox={m['bbox']} uv={m['stats']['uv_range']} mats={[s['material'] for s in m['submeshes']]}")
