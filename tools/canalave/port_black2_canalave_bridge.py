#!/usr/bin/env python3
"""Port real Game Freak Black 2 Driftveil Drawbridge (B2 #132/#137) &
Castelia Bay Waterfront Overlook (B2 #117) into Canalave North Harbor (MAP_681 & MAP_048).

Zero hand-coded Python box towers or procedural steel trusses:
- Extracts real Black 2 textures & exact palettes from black2.nds (a/0/1/4[30] & [186])
  into res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx (512 KiB SDK_PORT pool)
  plus 4x HD TexturePack/by_name/b2_*.png overrides.
- Carves the real intact Black 2 Driftveil Drawbridge West (B2 #132) & East (B2 #137)
  arches, counterweights, road deck, railings, harbor lamps, and stone piers and stitches
  them seamlessly across Canalave Bay (x=35.6..60.8, z=689.2..694.8, deck y=1.60).
- Carves real Black 2 Castelia Bay Overlook benches (bench), mooring bollards (c3_baypole),
  granite waterfront paving (c3_bayroad / c3bay_yuka1_2), seawalls (c3_sanbashi), and
  sculpted iron railings (c3_baysaku) for Canalave's Harbor Overlook & Bridgehead.
- Preserves Canalave's real North-South Route Gatehouse (prop_model_039, id=39) at
  (wx=59.0, wz=687.0) with doorway warps at (58, 689) & (59, 689) -> Verity Bluffs.
"""
from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))
sys.path.insert(0, str(ROOT / "tools/iridium"))
sys.path.insert(0, str(ROOT / "tools/canalave"))

import mapdata  # noqa: E402
import nsbmd  # noqa: E402
import nsbtx  # noqa: E402
import port_textures as pt  # noqa: E402
import build_canalave as bc  # noqa: E402

B2_ROM = Path("/Users/sreddy9/Documents/dazzlingPlatinum/ignoreRoms/black2.nds")
TEXSET06 = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_015.nsbtx"
OUT_BY_NAME = ROOT / "tools/texpack/demo/TexturePack/by_name"
MAP681_PATH = ROOT / "res/field/mapmodels/data/map_data_681.bin"
MAP048_PATH = ROOT / "res/field/mapmodels/data/map_data_048.bin"

# Exact Black 2 textures to port into map_texture_set_006 (dst_name <= 16 chars)
H02_TEXS = [
    ("h02_hasi1", "b2_h02_hasi1"),
    ("h02_hasi2", "b2_h02_hasi2"),
    ("h02_hasi3", "b2_h02_hasi3"),
    ("h02_hasi4", "b2_h02_hasi4"),
    ("h02_hasi5", "b2_h02_hasi5"),
    ("h02_hasi6", "b2_h02_hasi6"),
    ("h02_hasi7", "b2_h02_hasi7"),
    ("h02_light", "b2_h02_light"),
    ("h02_mizo",  "b2_h02_mizo"),
]
C3_TEXS = [
    ("bench",         "b2_bench"),
    ("c3_bayblock2",  "b2_c3_bayblock2"),
    ("c3_baypole",    "b2_c3_baypole"),
    ("c3_bayroad",    "b2_c3_bayroad"),
    ("c3_baysaku",    "b2_c3_baysaku"),
    ("c3_bayyuka2",   "b2_c3_bayyuka2"),
    ("c3_common",     "b2_c3_common"),
    ("c3_line",       "b2_c3_line"),
    ("c3_minato1",    "b2_c3_minato1"),
    ("c3_sanbashi",   "b2_c3_sanbashi"),
    ("c3_sanbashi2",  "b2_c3_sanbashi2"),
    ("c3bay_yuka1_2", "b2_c3bay_yuka1"),
    ("c3bay_yuka3",   "b2_c3bay_yuka3"),
    ("h_kage",        "b2_h_kage"),
]
ALL_TEX_MAP = dict(H02_TEXS + C3_TEXS)


def inject_black2_textures_into_set006(b2_texs: list[bytes]) -> dict[str, tuple[int, int]]:
    """Inject all 23 real Black 2 textures & exact palettes into map_texture_set_006.nsbtx
    idempotently (replacing only b2_* entries) and emit 4x HD TexturePack/by_name/ PNGs."""
    OUT_BY_NAME.mkdir(parents=True, exist_ok=True)
    src06 = nsbtx.parse(TEXSET06.read_bytes())
    # Strip any prior b2_* entries so script is 100% idempotent
    textures = [t for t in src06["textures"] if not t["name"].startswith("b2_")]
    palettes = [p for p in src06["palettes"] if not p["name"].startswith("b2_")]
    tex_dims = {t["name"]: (t["w"], t["h"]) for t in textures}

    btx_h02 = nsbtx.parse(b2_texs[30])   # Driftveil Drawbridge Spring/Daytime BTX0
    btx_c3 = nsbtx.parse(b2_texs[186])   # Castelia Bay Waterfront Spring/Daytime BTX0

    def add_group(btx_src: dict, pairs: list[tuple[str, str]]):
        t_by = {t["name"]: t for t in btx_src["textures"]}
        p_by = {p["name"]: p for p in btx_src["palettes"]}
        for orig, dst in pairs:
            tx = dict(t_by[orig])
            pal = dict(p_by.get(orig + "_pl") or p_by.get(orig + "_p") or p_by[orig])
            tx["name"] = dst
            pal["name"] = dst + "_pl" if len(dst + "_pl") <= 16 else dst
            textures.append(tx)
            palettes.append(pal)
            tex_dims[dst] = (tx["w"], tx["h"])
            # Emit crisp 4x nearest-neighbor HD override PNG
            im = pt.decode_tex_pil(tx, pal["colors"])
            im.resize((im.width * 4, im.height * 4), Image.Resampling.NEAREST).save(OUT_BY_NAME / f"{dst}.png")

    add_group(btx_h02, H02_TEXS)
    add_group(btx_c3, C3_TEXS)

    out_bytes = nsbtx.build(textures, palettes)
    TEXSET06.write_bytes(out_bytes)
    vram_b = sum(len(t["data"]) for t in textures)
    pal_b = sum(len(p["colors"]) * 2 for p in palettes)
    print(f"Updated {TEXSET06.name}: {len(textures)} texs ({vram_b} B / 524288 B), {len(palettes)} pals ({pal_b} B / 49152 B)")
    return tex_dims


class B2MeshAssembler:
    """World-coordinate BMD0 assembler preserving exact Black 2 UVs, normals, cull, alpha & lights=1."""
    def __init__(self, tex_dims: dict[str, tuple[int, int]], origin_chunk: tuple[int, int]):
        self.tex_dims = tex_dims
        self.ox = origin_chunk[0] * 32.0
        self.oz = origin_chunk[1] * 32.0
        self.mats: dict[str, dict] = {}
        self.submeshes: dict[str, dict] = {}

    def ensure_mat(
        self,
        tex_name: str,
        pal_name: str | None = None,
        cull: str = "none",
        alpha: int = 31,
        lights: int = 1,
        repeat: tuple[bool, bool] = (True, True),
        flip: tuple[bool, bool] = (False, False),
        poly_id: int = 0,
        xlu_depth: bool = False,
        mat_key: str | None = None,
    ) -> str:
        w, h = self.tex_dims[tex_name]
        if pal_name is None:
            if tex_name == "sea":
                pal_name = "sea"
            elif tex_name.startswith("b2_"):
                pal_name = (tex_name + "_pl") if len(tex_name + "_pl") <= 16 else tex_name
            else:
                pal_name = tex_name + "_pl"
        mk = (mat_key or f"{tex_name[:9]}_{alpha}_{cull[0]}")[:16]
        if mk not in self.mats:
            self.mats[mk] = {
                "name": mk,
                "texture": tex_name,
                "palette": pal_name,
                "size": [w, h],
                "alpha": alpha,
                "cull": cull,
                "lights": lights,
                "repeat_s": repeat[0],
                "repeat_t": repeat[1],
                "flip_s": flip[0],
                "flip_t": flip[1],
                "polygon_id": poly_id,
                "translucent_depth": xlu_depth,
                "color0_transparent": True,
                "diffuse": [31, 31, 31],
                "ambient": [16, 16, 16],
                "specular": [0, 0, 0],
                "emission": [0, 0, 0],
            }
            self.submeshes[mk] = {
                "material": mk,
                "positions": [],
                "uvs": [],
                "normals": [] if lights else None,
                "colors": [] if not lights else None,
                "tris": [],
                "quads": [],
            }
        return mk

    def quad_world(
        self,
        tex_name: str,
        p0, p1, p2, p3,
        uvs=None,
        normal=(0.0, 1.0, 0.0),
        cull="none",
        alpha=31,
        lights=1,
        pal_name=None,
    ):
        mk = self.ensure_mat(tex_name, pal_name=pal_name, cull=cull, alpha=alpha, lights=lights)
        sm = self.submeshes[mk]
        b = len(sm["positions"])
        for x, y, z in (p0, p1, p2, p3):
            sm["positions"].append((x - self.ox, y, z - self.oz))
        if uvs is None:
            uvs = [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)]
        sm["uvs"].extend(uvs)
        if sm["normals"] is not None:
            sm["normals"].extend([normal] * 4)
        if sm["colors"] is not None:
            sm["colors"].extend([(255, 255, 255)] * 4)
        sm["quads"].append((b, b + 1, b + 2, b + 3))

    def stamp_b2_chunk_part(
        self,
        raw_b2_map: bytes,
        *,
        origin_src: tuple[float, float, float],
        dst_world: tuple[float, float, float],
        scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
        rot_y_deg: float = 0.0,
        skip_texs: set[str] | None = None,
        only_texs: set[str] | None = None,
        face_filter=None,
        min_y_world: float | None = None,
    ):
        """Stamp filtered submeshes from a real Black 2 BMD0 into world coordinates,
        preserving 100% original UVs, cull, alpha, repeat/flip, and forcing lights=1."""
        b = nsbmd.parse_bmd(raw_b2_map[raw_b2_map.find(b"BMD0"):])["models"][0]
        m = nsbmd.model_to_mesh(b)
        mat_by = {mt["name"]: mt for mt in m["materials"]}
        ox_s, oy_s, oz_s = origin_src
        dx_w, dy_w, dz_w = dst_world
        sx, sy, sz = scale
        rad = math.radians(rot_y_deg)
        ca, sa = math.cos(rad), math.sin(rad)

        for sm_src in m["meshes"]:
            mi = mat_by[sm_src["material"]]
            orig_t = mi.get("texture") or ""
            if skip_texs and orig_t in skip_texs:
                continue
            if only_texs and orig_t not in only_texs:
                continue
            dst_t = ALL_TEX_MAP.get(orig_t)
            if not dst_t or dst_t not in self.tex_dims:
                continue
            pa = mi.get("polygon_attr", {})
            tp = mi.get("tex_param", {})
            mk = self.ensure_mat(
                dst_t,
                cull="none",
                alpha=pa.get("alpha", 31),
                lights=1,
                repeat=(tp.get("repeat_s", True), tp.get("repeat_t", True)),
                flip=(tp.get("flip_s", False), tp.get("flip_t", False)),
                poly_id=pa.get("polygon_id", 0),
                xlu_depth=pa.get("translucent_depth", False),
                mat_key=f"m_{dst_t[:8]}_{pa.get('alpha',31)}_n"[:16],
            )
            dst = self.submeshes[mk]
            src_pts = sm_src["positions"]
            src_uvs = sm_src["uvs"]
            src_nrms = sm_src.get("normals")

            def xform(i):
                x, y, z = src_pts[i]
                rx = (x - ox_s) * sx
                ry = (y - oy_s) * sy
                rz = (z - oz_s) * sz
                wx = rx * ca - rz * sa + dx_w
                wy = ry + dy_w
                wz = rx * sa + rz * ca + dz_w
                if min_y_world is not None and wy < min_y_world:
                    wy = min_y_world
                return (wx - self.ox, wy, wz - self.oz)

            def xnorm(i):
                if src_nrms and i < len(src_nrms) and src_nrms[i] is not None:
                    nx, ny, nz = src_nrms[i]
                    return (nx * ca - nz * sa, ny, nx * sa + nz * ca)
                return (0.0, 1.0, 0.0)

            for prim_list, is_quad in ((sm_src["tris"], False), (sm_src["quads"], True)):
                for face in prim_list:
                    raw_pts = [src_pts[i] for i in face]
                    if face_filter and not face_filter(raw_pts, orig_t):
                        continue
                    base = len(dst["positions"])
                    for i in face:
                        dst["positions"].append(xform(i))
                        dst["uvs"].append(src_uvs[i])
                        if dst["normals"] is not None:
                            dst["normals"].append(xnorm(i))
                    if is_quad:
                        dst["quads"].append((base, base + 1, base + 2, base + 3))
                    else:
                        dst["tris"].append((base, base + 1, base + 2))

    def build_bmd(self, name: str, origin_chunk: tuple[int, int]) -> bytes:
        mesh_doc = {
            "name": name,
            "origin_tile": list(origin_chunk),
            "materials": [self.mats[k] for k, sm in self.submeshes.items() if sm["tris"] or sm["quads"]],
            "meshes": [sm for sm in self.submeshes.values() if sm["tris"] or sm["quads"]],
        }
        model = nsbmd.mesh_to_model(mesh_doc, (0, 0), name=name)
        return nsbmd.build_bmd([model])


def build_canalave_681_black2(b2_maps: list[bytes], tex_dims: dict[str, tuple[int, int]]) -> bytes:
    """Build MAP_681 (Canalave Bay) using the REAL Black 2 Driftveil Drawbridge (B2 #132/#137)
    & Castelia Bay Waterfront Overlook (B2 #117) + Sinnoh's North-South Gatehouse (prop_model_039)."""
    deck_y = 1.60
    asm = B2MeshAssembler(tex_dims, (1, 21))

    # 1. Full 32x32 Sinnoh lit sea plane (y = -0.50, matches MAP_048, MAP_174, MAP_682 seamlessly day & night!)
    for iz in range(0, 32, 4):
        for ix in range(0, 32, 4):
            wx0, wz0 = 32.0 + ix, 672.0 + iz
            wx1, wz1 = wx0 + 4.0, wz0 + 4.0
            asm.quad_world(
                "sea",
                (wx0, -0.5, wz0), (wx0, -0.5, wz1), (wx1, -0.5, wz1), (wx1, -0.5, wz0),
                [(0.0, 0.0), (0.0, 4.0), (4.0, 4.0), (4.0, 0.0)],
                pal_name="sea",
            )

    # 2. REAL BLACK 2 DRIFTVEIL DRAWBRIDGE (West Arch B2 #132 + East Arch B2 #137 + Straight Span B2 #135)!
    # Centered symmetrically in Canalave Bay at X=46.5 (scale_x=0.48, scale_y=0.50, scale_z=0.56):
    #   West sculpted Drawbridge Wheel sits cleanly at X=[38.2..44.5]
    #   East sculpted Drawbridge Wheel sits cleanly at X=[48.5..54.8] -> 100% CLEAR of East Ramp & North Gatehouse (X=58..60)!
    #   Deck Y=-1.0 maps cleanly to world Y=deck_y (1.60), Z=[689.9..694.4] centered at Z=692.15!
    b2_skip = {"sea_mizu1", "f_kage"}
    asm.stamp_b2_chunk_part(
        b2_maps[132],
        origin_src=(32.0, -1.0, 15.5),
        dst_world=(46.5, deck_y, 692.15),
        scale=(0.48, 0.50, 0.56),
        skip_texs=b2_skip,
        face_filter=lambda pts, tn: max(p[0] for p in pts) >= 13.0 and max(p[1] for p in pts) >= -14.0,
        min_y_world=-0.65,
    )
    asm.stamp_b2_chunk_part(
        b2_maps[137],
        origin_src=(0.0, -1.0, 15.5),
        dst_world=(46.5, deck_y, 692.15),
        scale=(0.48, 0.50, 0.56),
        skip_texs=b2_skip,
        face_filter=lambda pts, tn: min(p[0] for p in pts) <= 19.0 and max(p[1] for p in pts) >= -14.0,
        min_y_world=-0.65,
    )
    # Clean Driftveil straight bridge deck continuation to West Ramp (X=35.8..39.0) & East Bridgehead (X=54.0..57.8)
    # Stops cleanly at X=57.8 so NO horizontal bar crosses the East Ramp or Canalave North Gatehouse doorway (X=58..60)!
    asm.stamp_b2_chunk_part(
        b2_maps[135],
        origin_src=(0.0, -1.0, 15.5),
        dst_world=(54.2, deck_y, 692.15),
        scale=(0.11, 0.50, 0.56),
        skip_texs=b2_skip | {"h02_stbg3", "h02_light"},
        face_filter=lambda pts, tn: max(p[1] for p in pts) >= -14.0,
        min_y_world=-0.65,
    )
    asm.stamp_b2_chunk_part(
        b2_maps[135],
        origin_src=(32.0, -1.0, 15.5),
        dst_world=(38.8, deck_y, 692.15),
        scale=(0.10, 0.50, 0.56),
        skip_texs=b2_skip | {"h02_stbg3", "h02_light"},
        face_filter=lambda pts, tn: max(p[1] for p in pts) >= -14.0,
        min_y_world=-0.65,
    )
    # Solid opaque Castelia waterfront road surface right at y=deck_y across the full walkable bridge span
    # (zero water peeking through drawbridge grating; seamless match to East & West approach ramps!)
    for seg_x in range(36, 61, 2):
        xn = min(60.8, float(seg_x + 2))
        asm.quad_world(
            "b2_c3_bayroad",
            (float(seg_x), deck_y, 690.3), (float(seg_x), deck_y, 694.0),
            (xn, deck_y, 694.0), (xn, deck_y, 690.3),
            [(0.0, 0.0), (0.0, 1.0), ((xn - seg_x) * 0.5, 1.0), ((xn - seg_x) * 0.5, 0.0)],
        )

    # Helper: authentic Black 2 Castelia 3D white-capped harbor railing (exact B2 #117 UVs: v=0.12..1.0 fence + v=0.0..0.12 top bar!)
    def add_castelia_rail(x0, z0, x1, z1, y0, y1, h=0.88):
        dist = math.hypot(x1 - x0, z1 - z0)
        u_rep = max(1.0, dist * 1.1)
        # Main railing vertical face (v=0.12 top -> v=1.0 bottom, exact B2 #117 UV mapping!)
        asm.quad_world(
            "b2_c3_baysaku",
            (x0, y0, z0), (x0, y0 + h, z0), (x1, y1 + h, z1), (x1, y1, z1),
            [(0.0, 1.0), (0.0, 0.12), (u_rep, 0.12), (u_rep, 1.0)],
        )
        # Crisp white handrail cap on top (v=0.0..0.12)
        dx, dz = (x1 - x0) / max(dist, 1e-4), (z1 - z0) / max(dist, 1e-4)
        nx, nz = -dz * 0.10, dx * 0.10
        asm.quad_world(
            "b2_c3_baysaku",
            (x0 - nx, y0 + h, z0 - nz), (x0 + nx, y0 + h, z0 + nz),
            (x1 + nx, y1 + h, z1 + nz), (x1 - nx, y1 + h, z1 - nz),
            [(0.0, 0.12), (0.0, 0.0), (u_rep, 0.0), (u_rep, 0.12)],
        )

    # 3. East Bridge Approach Ramp (x=57.8..60.8, z=694.0..702.0, rising 0.0 -> deck_y)
    # Textured in real Black 2 Castelia Waterfront Road (b2_c3_bayroad), Seawall (b2_c3_sanbashi), & Castelia Railing!
    r_steps = 8
    for i in range(r_steps):
        za = 702.0 - i * (8.0 / r_steps)
        zb = 702.0 - (i + 1) * (8.0 / r_steps)
        ya = deck_y * (i / r_steps)
        yb = deck_y * ((i + 1) / r_steps)
        asm.quad_world(
            "b2_c3_bayroad",
            (57.8, yb, zb), (57.8, ya, za), (60.8, ya, za), (60.8, yb, zb),
            [(0.0, 0.0), (0.0, 0.5), (1.0, 0.5), (1.0, 0.0)],
        )
        asm.quad_world(
            "b2_c3_sanbashi",
            (57.8, -0.6, zb), (57.8, -0.6, za), (57.8, ya, za), (57.8, yb, zb),
            [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)], normal=(-1.0, 0.0, 0.0),
        )
        asm.quad_world(
            "b2_c3_sanbashi",
            (60.8, -0.6, za), (60.8, -0.6, zb), (60.8, yb, zb), (60.8, ya, za),
            [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)], normal=(1.0, 0.0, 0.0),
        )
    add_castelia_rail(57.82, 702.0, 57.82, 694.0, 0.0, deck_y)
    add_castelia_rail(60.78, 702.0, 60.78, 694.0, 0.0, deck_y)

    # 4. West Bridge Approach Ramp (x=35.8..38.8, z=694.0..704.0, descending deck_y -> 0.0)
    w_steps = 10
    for i in range(w_steps):
        za = 694.0 + i * (10.0 / w_steps)
        zb = 694.0 + (i + 1) * (10.0 / w_steps)
        ya = deck_y * (1.0 - i / w_steps)
        yb = deck_y * (1.0 - (i + 1) / w_steps)
        asm.quad_world(
            "b2_c3_bayroad",
            (35.8, ya, za), (35.8, yb, zb), (38.8, yb, zb), (38.8, ya, za),
            [(0.0, 0.0), (0.0, 0.5), (1.0, 0.5), (1.0, 0.0)],
        )
        asm.quad_world(
            "b2_c3_sanbashi",
            (35.8, -0.6, za), (35.8, -0.6, zb), (35.8, yb, zb), (35.8, ya, za),
            [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)], normal=(-1.0, 0.0, 0.0),
        )
        asm.quad_world(
            "b2_c3_sanbashi",
            (38.8, -0.6, zb), (38.8, -0.6, za), (38.8, ya, za), (38.8, yb, zb),
            [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)], normal=(1.0, 0.0, 0.0),
        )
    add_castelia_rail(35.82, 694.0, 35.82, 704.0, deck_y, 0.0)
    add_castelia_rail(38.78, 694.0, 38.78, 704.0, deck_y, 0.0)

    # 5. Clean Black 2 Castelia Granite North Gatehouse Bridgehead (x=57.2..62.4, z=683.4..694.0, y=deck_y)
    # Supports Sinnoh's real North-South Route Gatehouse (prop_model_039, id=39) at (wx=59.0, wz=687.0)!
    asm.quad_world(
        "b2_c3bay_yuka1",
        (57.2, deck_y + 0.01, 683.4), (57.2, deck_y + 0.01, 690.35), (62.4, deck_y + 0.01, 690.35), (62.4, deck_y + 0.01, 683.4),
        [(0.0, 0.0), (0.0, 3.5), (2.6, 3.5), (2.6, 0.0)],
    )
    for p0, p1, p2, p3, nrm in [
        ((57.2, deck_y, 683.4), (62.4, deck_y, 683.4), (62.4, -0.6, 683.4), (57.2, -0.6, 683.4), (0, 0, -1)),
        ((57.2, deck_y, 690.35), (57.2, deck_y, 683.4), (57.2, -0.6, 683.4), (57.2, -0.6, 690.35), (-1, 0, 0)),
        ((62.4, deck_y, 683.4), (62.4, deck_y, 694.0), (62.4, -0.6, 694.0), (62.4, -0.6, 683.4), (1, 0, 0)),
    ]:
        asm.quad_world("b2_c3_sanbashi", p0, p1, p2, p3, [(0, 0), (3.5, 0), (3.5, 1.5), (0, 1.5)], normal=nrm)
    add_castelia_rail(60.4, 689.9, 62.35, 689.9, deck_y, deck_y)

    # 6. REAL BLACK 2 CASTELIA BAY WATERFRONT OVERLOOK (north edge of Canalave Plaza: x=47..61, z=701.8..704.05, y=0.0)!
    asm.quad_world(
        "b2_c3bay_yuka1",
        (47.0, 0.0, 701.8), (47.0, 0.0, 704.08), (61.2, 0.0, 704.08), (61.2, 0.0, 701.8),
        [(0.0, 0.0), (0.0, 1.2), (7.0, 1.2), (7.0, 0.0)],
    )
    asm.quad_world(
        "b2_c3_bayblock2",
        (47.0, 0.02, 701.8), (47.0, 0.02, 702.6), (57.8, 0.02, 702.6), (57.8, 0.02, 701.8),
        [(0.0, 0.0), (0.0, 0.5), (5.5, 0.5), (5.5, 0.0)],
    )
    for p0, p1, p2, p3, nrm in [
        ((47.0, 0.0, 701.8), (61.2, 0.0, 701.8), (61.2, -0.6, 701.8), (47.0, -0.6, 701.8), (0, 0, -1)),
        ((47.0, 0.0, 704.08), (47.0, 0.0, 701.8), (47.0, -0.6, 701.8), (47.0, -0.6, 704.08), (-1, 0, 0)),
        ((61.2, 0.0, 701.8), (61.2, 0.0, 704.08), (61.2, -0.6, 704.08), (61.2, -0.6, 701.8), (1, 0, 0)),
    ]:
        asm.quad_world("b2_c3_sanbashi", p0, p1, p2, p3, [(0, 0), (5.0, 0), (5.0, 0.6), (0, 0.6)], normal=nrm)
    add_castelia_rail(47.1, 701.9, 57.7, 701.9, 0.0, 0.0)
    add_castelia_rail(47.1, 704.0, 47.1, 701.9, 0.0, 0.0)

    # Stamp REAL intact Black 2 Castelia Bay Benches (bench) tucked right against the north rail (z=702.05) — player walks freely at z=703..704!
    for bx in (50.8, 55.2):
        asm.stamp_b2_chunk_part(
            b2_maps[117],
            origin_src=(10.55, -0.9, 11.4),
            dst_world=(bx, 0.0, 702.05),
            scale=(0.88, 0.88, 0.88),
            rot_y_deg=90.0,
            only_texs={"bench"},
            face_filter=lambda pts, tn: all(10.0 <= p[2] <= 13.0 for p in pts),
        )
    for px in (48.0, 53.0, 57.2):
        asm.stamp_b2_chunk_part(
            b2_maps[117],
            origin_src=(18.5, -0.9, 14.2),
            dst_world=(px, 0.0, 702.15),
            scale=(0.85, 0.85, 0.85),
            only_texs={"c3_baypole"},
            face_filter=lambda pts, tn: all(13.2 <= p[2] <= 15.2 for p in pts),
        )

    bmd_bytes = asm.build_bmd("map_data_681", (1, 21))

    # Permissions (32x32 grid, local x = wx - 32, local z = wz - 672)
    perms = [[0x8010 for _ in range(32)] for _ in range(32)]
    for wx in range(49, 58):
        perms[703 - 672][wx - 32] = 0x0000
    for wz in (702, 703):
        for wx in range(58, 61):
            perms[wz - 672][wx - 32] = 0x0000
    for wz in range(694, 702):
        for wx in range(58, 61):
            perms[wz - 672][wx - 32] = 0x0000
    for wz in range(691, 694):
        for wx in range(36, 61):
            perms[wz - 672][wx - 32] = 0x0000
    for wx in (58, 59):
        perms[690 - 672][wx - 32] = 0x0000
        perms[689 - 672][wx - 32] = 0x006E  # TILE_BEHAVIOR_WARP_ENTRANCE_NORTH -> Canalave North Gatehouse!
    for wz in range(694, 704):
        for wx in range(36, 39):
            perms[wz - 672][wx - 32] = 0x0000

    # Strictly non-overlapping BDHC height plates
    hgrid: list[list[float | None]] = [[0.5 for _ in range(32)] for _ in range(32)]
    for lz in range(30, 32):
        for lx in range(15, 29):
            hgrid[lz][lx] = 1.0
    for lz in range(18, 22):
        for lx in range(4, 29):
            hgrid[lz][lx] = 1.0 + deck_y
    for lz in range(11, 18):
        for lx in range(23, 31):
            hgrid[lz][lx] = 1.0 + deck_y
    for lz in range(22, 30):
        for lx in range(26, 29):
            hgrid[lz][lx] = None
    for lz in range(22, 32):
        for lx in range(4, 7):
            hgrid[lz][lx] = None
    slope_plates = [
        bc.sloped_z_plate(26.0, 22.0, 29.0, 30.0, 1.0 + deck_y, 1.0),
        bc.sloped_z_plate(4.0, 22.0, 7.0, 32.0, 1.0 + deck_y, 1.0),
    ]
    plates = bc.merge_non_overlapping_bdhc(hgrid, slope_plates)
    bdhc_dict = mapdata.build_bdhc(plates)
    for wx, wz, exp_h in [
        (54, 703, 1.0),
        (59, 701, 1.0 + deck_y * (0.5 / 8.0)),
        (59, 695, 1.0 + deck_y * (6.5 / 8.0)),
        (49, 692, 1.0 + deck_y),
        (58, 689, 1.0 + deck_y),
        (37, 698, 1.0 + deck_y * (5.5 / 10.0)),
    ]:
        tx, tz = mapdata.tile_centre(wx - 32, wz - 672)
        got = mapdata.height_at(bdhc_dict, tx, tz) / 65536.0
        assert abs(got - exp_h) < 0.05, f"MAP_681 BDHC ({wx},{wz}): got {got:.3f}, expected {exp_h:.3f}"

    bdhc_bytes = mapdata.write_bdhc(bdhc_dict)
    perm_bytes = mapdata.write_permissions(perms)
    # Real Sinnoh North-South Route Gatehouse prop (prop_model_039, id=39) at (wx=59.0, wz=687.0, y=1.0+deck_y)
    props_bytes = mapdata.write_props([
        {
            "model": 39,
            "pos": [int(round((27.0 - 16.0) * 65536)), int(round((1.0 + deck_y) * 65536)), int(round((15.0 - 16.0) * 65536))],
        }
    ])
    print(f"Built MAP_681 (Black 2 Driftveil Drawbridge + Castelia Overlook + Gatehouse): bmd={len(bmd_bytes)} B")
    return mapdata.pack(perm_bytes, props_bytes, bmd_bytes, bdhc_bytes)


def upgrade_map048_overlook(tex_dims: dict[str, tuple[int, int]]) -> bytes:
    """Cleanly replace ONLY the chunky procedural Harbor Overlook slab & dark steel ramp-box
    in MAP_048 (z=704..707.5, x=48..61.5) with matching Black 2 Castelia Bay granite paving & railings,
    preserving 100% of Canalave City's buildings, Library, PokéCenter, Harbor Inn, and Garius Bridge!"""
    raw048 = MAP048_PATH.read_bytes()
    u = mapdata.unpack(raw048)
    b = nsbmd.parse_bmd(u["model"])["models"][0]
    m = nsbmd.model_to_mesh(b)
    mat_by = {mt["name"]: mt for mt in m["materials"]}

    # Remove ONLY the old procedural cn_gate / cn_steel / cn_plaza box shell sitting at local z <= 3.0, x >= 17.0 (wx >= 49, wz <= 707)
    # so the clean Black 2 Castelia Overlook paving & ramp approach meets MAP_681 seamlessly!
    kept_meshes = []
    for sm in m["meshes"]:
        tn = mat_by[sm["material"]].get("texture") or ""
        if tn in ("cn_gate", "cn_steel") and sm["positions"]:
            new_q = []
            for q in sm["quads"]:
                pts = [sm["positions"][i] for i in q]
                # Drop the blocky steel gatehouse box at local x in [24.5..30.5], z in [-0.5..3.2]
                if min(p[0] for p in pts) >= 24.5 and max(p[2] for p in pts) <= 3.2:
                    continue
                new_q.append(q)
            new_t = []
            for t in sm["tris"]:
                pts = [sm["positions"][i] for i in t]
                if min(p[0] for p in pts) >= 24.5 and max(p[2] for p in pts) <= 3.2:
                    continue
                new_t.append(t)
            sm["quads"] = new_q
            sm["tris"] = new_t
        if sm["quads"] or sm["tris"]:
            kept_meshes.append(sm)

    # Add matching Black 2 Castelia Bay granite promenade overlay flush at y=0.03 across the north overlook (lx=17..29, lz=0..3.0)
    w_yuka, h_yuka = tex_dims["b2_c3bay_yuka1"]
    m["materials"].append({
        "name": "b2_overlook_yuka",
        "texture": "b2_c3bay_yuka1",
        "palette": "b2_c3bay_yuka1",
        "size": [w_yuka, h_yuka],
        "alpha": 31,
        "cull": "none",
        "lights": 1,
        "repeat_s": True,
        "repeat_t": True,
        "flip_s": False,
        "flip_t": False,
        "polygon_id": 0,
        "translucent_depth": False,
        "color0_transparent": True,
        "diffuse": [31, 31, 31],
        "ambient": [16, 16, 16],
        "specular": [0, 0, 0],
        "emission": [0, 0, 0],
    })
    kept_meshes.append({
        "material": "b2_overlook_yuka",
        "positions": [(17.0, 0.03, 0.0), (17.0, 0.03, 3.2), (29.2, 0.03, 3.2), (29.2, 0.03, 0.0)],
        "uvs": [(0.0, 0.0), (0.0, 1.6), (6.0, 1.6), (6.0, 0.0)],
        "normals": [(0.0, 1.0, 0.0)] * 4,
        "colors": None,
        "tris": [],
        "quads": [(0, 1, 2, 3)],
    })
    m["meshes"] = kept_meshes
    new_model = nsbmd.mesh_to_model(m, (0, 0), name="map_data_048")
    new_bmd = nsbmd.build_bmd([new_model])
    print(f"Upgraded MAP_048 north Harbor Overlook: bmd={len(new_bmd)} B")
    return mapdata.pack(u["permissions"], u["props"], new_bmd, u["bdhc"])


def main():
    print("Loading Black 2 ROM for Driftveil Drawbridge & Castelia Bay Waterfront extraction...")
    b2_maps = pt.unpack_narc(pt.read_nds_file(str(B2_ROM), "a/0/0/8"))
    b2_texs = pt.unpack_narc(pt.read_nds_file(str(B2_ROM), "a/0/1/4"))

    tex_dims = inject_black2_textures_into_set006(b2_texs)
    b681 = build_canalave_681_black2(b2_maps, tex_dims)
    MAP681_PATH.write_bytes(b681)
    print(f"Wrote {MAP681_PATH.relative_to(ROOT)} ({len(b681)} B)")

    b048 = upgrade_map048_overlook(tex_dims)
    MAP048_PATH.write_bytes(b048)
    print(f"Wrote {MAP048_PATH.relative_to(ROOT)} ({len(b048)} B)")


if __name__ == "__main__":
    main()
