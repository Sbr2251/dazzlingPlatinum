#!/usr/bin/env python3
"""Render side-by-side top-down visual maps vs collision/walkability overlays and auto-flag suspect invisible walls.

Usage:
  ~/.venvs/desmume/bin/python tools/qa/walkability_audit.py --out /tmp/walk_audit
  ~/.venvs/desmume/bin/python tools/qa/walkability_audit.py --maps canalave verity_bluffs --out /tmp/walk_audit
"""

from __future__ import annotations

import argparse
from collections import deque
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "tools/lake_verity"),
    str(ROOT / "tools/routes/r206_207"),
]

import mapdata  # noqa: E402
import nsbmd  # noqa: E402
import render  # noqa: E402

DATA = ROOT / "res/field/mapmodels/data"
TEXSETS = ROOT / "res/field/mapmodels/texture_sets"
PROPS_DIR = ROOT / "res/field/props/models"

PRESETS = {
    "canalave": {
        "title": "Canalave City + North Harbor & Spiral Tower (MAP_681, 048, 049)",
        "chunks": {681: (1, 21), 48: (1, 22), 49: (1, 23)},
        "texset": "map_texture_set_015.nsbtx",
        "events": "res/field/maps/canalave_city/events.json",
        "ppt": 10,
    },
    "verity_bluffs": {
        "title": "Verity Bluffs (MAP_682..685)",
        "chunks": {682: (1, 20), 683: (2, 20), 684: (3, 20), 685: (4, 20)},
        "texset": "map_texture_set_083.nsbtx",
        "events": "res/field/maps/verity_bluffs/events.json",
        "ppt": 10,
    },
    "eterna_forest": {
        "title": "Eterna Forest (MAP_338..346)",
        "chunks": {338 + i: (i % 3, i // 3) for i in range(9)},
        "texset": "map_texture_set_085.nsbtx",
        "events": "res/field/maps/eterna_forest/events.json",
        "ppt": 8,
    },
    "route_218": {
        "title": "Route 218 Fairy Sanctuary (MAP_050..051)",
        "chunks": {50: (2, 23), 51: (3, 23)},
        "texset": "map_texture_set_077.nsbtx",
        "events": "res/field/maps/route_218/events.json",
        "ppt": 12,
    },
    "route_202": {
        "title": "Route 202 Blossom Brook (MAP_014)",
        "chunks": {14: (5, 25)},
        "texset": "map_texture_set_006.nsbtx",
        "events": "res/field/maps/route_202/events.json",
        "ppt": 14,
    },
}

WATER_PERMS = {0x0010, 0x0011, 0x0012, 0x0013, 0x0014, 0x0015, 0x0016, 0x0017}


def perm_category(p: int) -> str:
    low = p & 0x00FF
    if p & 0x8000:
        if 0x60 <= low <= 0x6F:
            return "door"
        return "blocked"
    if low in WATER_PERMS:
        return "water"
    if 0x60 <= low <= 0x6F:
        return "warp"
    if low == 0x02:
        return "grass"
    if low in (0x38, 0x39, 0x3A, 0x3B):
        return "ledge"
    return "walk"


def audit_map(name: str, cfg: dict, out_dir: Path):
    chunks: dict[int, tuple[int, int]] = cfg["chunks"]
    ppt: int = cfg["ppt"]
    cx0 = min(cx for cx, _ in chunks.values())
    cz0 = min(cz for _, cz in chunks.values())
    cx1 = max(cx for cx, _ in chunks.values())
    cz1 = max(cz for _, cz in chunks.values())
    tw = (cx1 - cx0 + 1) * 32
    th = (cz1 - cz0 + 1) * 32
    ox0, oz0 = cx0 * 32, cz0 * 32

    atlas = (TEXSETS / cfg["texset"]).read_bytes()
    prop_order = (PROPS_DIR / "map_prop_models.order").read_text().split()

    models = {}
    perm_map: dict[tuple[int, int], int] = {}
    height_map: dict[tuple[int, int], float] = {}
    prop_tiles: set[tuple[int, int]] = set()
    prop_meshes = []

    for cid, cell in chunks.items():
        raw = (DATA / f"map_data_{cid:03d}.bin").read_bytes()
        sec = mapdata.unpack(raw)
        models[cid] = sec["model"]
        pgrid = mapdata.read_permissions(sec["permissions"])
        bdhc = mapdata.read_bdhc(sec["bdhc"])
        ox, oz = cell[0] * 32, cell[1] * 32
        for lz in range(32):
            for lx in range(32):
                wx, wz = ox + lx, oz + lz
                perm_map[(wx, wz)] = pgrid[lz][lx]
                px, pz = mapdata.tile_centre(lx, lz)
                try:
                    height_map[(wx, wz)] = mapdata.height_at(bdhc, px, pz) / 65536.0
                except Exception:
                    height_map[(wx, wz)] = 0.0
        for prop in mapdata.read_props(sec["props"]):
            mid = prop["model"]
            # Prop pos is chunk-centered fx32 (tile units = pos / (16 * 4096) + 16)
            prx = ox + prop["pos"][0] / (16.0 * 4096.0) + 16.0
            prz = oz + prop["pos"][2] / (16.0 * 4096.0) + 16.0
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    prop_tiles.add((int(round(prx)) + dx, int(round(prz)) + dz))
            if 0 <= mid < len(prop_order):
                pfile = PROPS_DIR / prop_order[mid]
                if pfile.exists():
                    pdata = pfile.read_bytes()
                    try:
                        p_tex = render.texture_arrays(pdata)
                        for part in render.collect({cid: pdata}, p_tex, render.DAY, {cid: cell}):
                            part[0][:] += np.array(prop["pos"], dtype=float) / 4096.0
                            prop_meshes.append(part)
                    except Exception:
                        pass

    # Collect & rasterize clean orthographic top-down visual map!
    meshes = render.collect(models, render.texture_arrays(atlas), render.DAY, chunks)
    meshes.extend(prop_meshes)
    w_px, h_px = tw * ppt, th * ppt
    project = render.top_projector(ox0, oz0, ppt)
    arr = render.rasterise(meshes, project, w_px, h_px, render.DAY["sky"])
    visual_im = Image.fromarray(np.clip(arr * 255.0, 0, 255).astype("uint8"), mode="RGB")

    # Compute per-tile max rendered 3D geometry height above BDHC ground (to distinguish open flat ground from trees/buildings/rocks!)
    tile_max_y: dict[tuple[int, int], float] = {}
    for pts, _uv, _sh, tris, _tex, _flags in meshes:
        # pts are in world units where 1 tile = 16 units, y=0..
        arr_p = np.asarray(pts, dtype=float)
        if len(arr_p) == 0:
            continue
        t_idx = np.asarray(tris, dtype=int)
        if len(t_idx) == 0:
            continue
        # Sample triangle centroids & vertices
        xs = arr_p[:, 0] / 16.0
        ys = arr_p[:, 1] / 16.0
        zs = arr_p[:, 2] / 16.0
        cx_t = (xs[t_idx[:, 0]] + xs[t_idx[:, 1]] + xs[t_idx[:, 2]]) / 3.0
        cy_t = np.maximum(np.maximum(ys[t_idx[:, 0]], ys[t_idx[:, 1]]), ys[t_idx[:, 2]])
        cz_t = (zs[t_idx[:, 0]] + zs[t_idx[:, 1]] + zs[t_idx[:, 2]]) / 3.0
        for tx_f, ty_f, tz_f in zip(cx_t, cy_t, cz_t):
            k = (int(np.floor(tx_f)), int(np.floor(tz_f)))
            if k in perm_map:
                if k not in tile_max_y or ty_f > tile_max_y[k]:
                    tile_max_y[k] = float(ty_f)

    # Read event objects & warps
    ev_objs: set[tuple[int, int]] = set()
    ev_path = ROOT / cfg["events"]
    if ev_path.exists():
        ev = json.loads(ev_path.read_text())
        for o in ev.get("object_events", []):
            ev_objs.add((o["x"], o["z"]))

    # Auto-flag SUSPECT INVISIBLE WALLS:
    # Blocked (0x8000) tile directly bordering a walkable tile at SAME BDHC height (|dh| <= 0.15)
    # where there is NO tall 3D object above the floor (tile_max_y - bdhc_y <= 0.35), NO prop, NO NPC!
    suspects: list[tuple[int, int]] = []
    for (wx, wz), p in sorted(perm_map.items()):
        if perm_category(p) != "blocked":
            continue
        if (wx, wz) in prop_tiles or (wx, wz) in ev_objs:
            continue
        bh = height_map[(wx, wz)]
        # Must border a walkable non-water tile at essentially the same height
        adj_same_walk = False
        for dx, dz in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nk = (wx + dx, wz + dz)
            if nk in perm_map and perm_category(perm_map[nk]) in ("walk", "grass", "warp"):
                if abs(height_map[nk] - bh) <= 0.15:
                    adj_same_walk = True
                    break
        if not adj_same_walk:
            continue
        # Note: BDHC height is often (mesh_y + 1.0) in Eterna/Canalave or mesh_y in Verity Bluffs; compare against neighbors' mesh_y!
        neigh_ys = [
            tile_max_y[(wx + dx, wz + dz)]
            for dx, dz in ((-1, 0), (1, 0), (0, -1), (0, 1))
            if (wx + dx, wz + dz) in perm_map
            and perm_category(perm_map[(wx + dx, wz + dz)]) in ("walk", "grass")
            and abs(height_map[(wx + dx, wz + dz)] - bh) <= 0.15
            and (wx + dx, wz + dz) in tile_max_y
        ]
        if not neigh_ys or (wx, wz) not in tile_max_y:
            continue
        ref_y = min(neigh_ys)
        # If this blocked tile has NO 3D mesh rising > 0.32 tiles above the adjacent walkable floor, it LOOKS flat & walkable!
        if tile_max_y[(wx, wz)] <= ref_y + 0.32:
            suspects.append((wx, wz))

    # Build right-hand overlay image
    overlay = Image.new("RGBA", (w_px, h_px), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    colors = {
        "walk": (40, 230, 95, 92),
        "grass": (185, 245, 40, 105),
        "water": (40, 200, 255, 92),
        "warp": (255, 72, 232, 165),
        "door": (255, 130, 40, 165),
        "ledge": (255, 210, 60, 120),
        "blocked": (255, 35, 35, 98),
    }
    suspect_set = set(suspects)
    for (wx, wz), p in perm_map.items():
        cat = perm_category(p)
        x0, y0 = (wx - ox0) * ppt, (wz - oz0) * ppt
        x1, y1 = x0 + ppt - 1, y0 + ppt - 1
        od.rectangle([x0, y0, x1, y1], fill=colors[cat])
        if cat == "blocked":
            od.line([x0, y0, x1, y1], fill=(255, 70, 70, 110), width=1)
        if (wx, wz) in suspect_set:
            od.rectangle([x0, y0, x1, y1], fill=(255, 235, 0, 135), outline=(255, 255, 0, 255), width=2)
        if (wx, wz) in ev_objs:
            od.ellipse([x0 + 2, y0 + 2, x1 - 2, y1 - 2], fill=(255, 255, 255, 220), outline=(0, 0, 0, 255))

    right_im = Image.alpha_composite(visual_im.convert("RGBA"), overlay).convert("RGB")

    # Assemble crisp side-by-side canvas with header, coordinate rulers & legend
    pad_top = 48
    pad_ruler = 28
    gap = 20
    canvas_w = pad_ruler + w_px + gap + pad_ruler + w_px + 16
    canvas_h = pad_top + pad_ruler + h_px + 20
    canvas = Image.new("RGB", (canvas_w, canvas_h), (24, 26, 32))
    cd = ImageDraw.Draw(canvas)
    cd.text((16, 10), f"{cfg['title']}   |   LEFT: Visual Top-Down   |   RIGHT: Collision Overlay ({len(suspects)} yellow suspect tiles)", fill=(240, 244, 250))
    # Legend bar
    lx = 16
    for label, col in [
        ("Walkable", (40, 230, 95)),
        ("Tall Grass", (185, 245, 40)),
        ("Water/Surf", (40, 200, 255)),
        ("Warp/Door", (255, 72, 232)),
        ("Blocked", (255, 55, 55)),
        ("SUSPECT MISMATCH", (255, 235, 0)),
    ]:
        cd.rectangle([lx, 30, lx + 12, 42], fill=col)
        cd.text((lx + 16, 29), label, fill=(215, 222, 235))
        lx += 16 + len(label) * 7 + 16

    # Paste both panels & draw 4-tile world coordinate grid rulers!
    for panel_idx, im in enumerate((visual_im, right_im)):
        px = pad_ruler + panel_idx * (w_px + gap + pad_ruler)
        py = pad_top + pad_ruler
        canvas.paste(im, (px, py))
        for tx in range(0, tw + 1, 4):
            gx = px + tx * ppt
            cd.line([gx, py, gx, py + h_px], fill=(255, 255, 255) if tx % 32 == 0 else (90, 96, 110), width=1)
            if tx < tw:
                cd.text((gx + 2, py - 14), str(ox0 + tx), fill=(190, 200, 215))
        for tz in range(0, th + 1, 4):
            gy = py + tz * ppt
            cd.line([px, gy, px + w_px, gy], fill=(255, 255, 255) if tz % 32 == 0 else (90, 96, 110), width=1)
            if tz < th:
                cd.text((px - 26, gy + 1), str(oz0 + tz), fill=(190, 200, 215))

    out_path = out_dir / f"{name}_walkability.png"
    canvas.save(out_path)

    # Group suspects into connected clusters for concise reporting
    clusters = []
    rem = set(suspects)
    while rem:
        seed = min(rem)
        q = deque([seed])
        rem.remove(seed)
        comp = [seed]
        while q:
            cx, cz = q.popleft()
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    nk = (cx + dx, cz + dz)
                    if nk in rem:
                        rem.remove(nk)
                        comp.append(nk)
                        q.append(nk)
        xs_c = [p[0] for p in comp]
        zs_c = [p[1] for p in comp]
        clusters.append((len(comp), min(xs_c), max(xs_c), min(zs_c), max(zs_c), sorted(comp)))
    clusters.sort(reverse=True)
    print(f"\n=== {name}: {out_path} ({canvas_w}x{canvas_h}) — {len(suspects)} suspect tiles in {len(clusters)} clusters ===")
    for cnt, x0, x1, z0, z1, pts in clusters[:12]:
        print(f"  [{cnt:3d} tiles] x={x0}..{x1}, z={z0}..{z1}  sample={pts[:5]}")
    return out_path, clusters


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--maps", nargs="+", default=list(PRESETS.keys()), choices=list(PRESETS.keys()))
    ap.add_argument("--out", type=Path, default=Path("/tmp/walk_audit"))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for m in args.maps:
        audit_map(m, PRESETS[m], args.out)


if __name__ == "__main__":
    main()
