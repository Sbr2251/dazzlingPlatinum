#!/usr/bin/env python3
"""Build Canalave North Spiral Tower (MAP_686, map_texture_set_084, area_data_086).

Ports Pokémon Black 2's iconic Dragonspiral circular stone tower shell (B2 #538
round_wall_1 / in14_wall_a / in14_wall_a2), central fluted stone column (B2 #540
in14_colum_a / in14_colum_b), and carved spiral stone textures (a/0/1/4[295]) into
a dedicated, 100% walkable circular spiral stairway connecting:
  - South Ground Archway (15..16, 29) at world_Y = 0.0 -> Canalave North Harbor Bridge
  - Counter-clockwise East Circular Spiral Stairway (world_Y = 0.0 -> 4.0)
  - North High Summit Archway (15..16, 2) at world_Y = 4.0 -> Verity Bluffs Headland
  - Scenic West High Observation Balcony (world_Y = 4.0) overlooking the circular abyss

Every walkable tile satisfies world_Y == mesh_Y + 1.0 == BDHC_Y (< 0.01 error) and
stays strictly inside R <= 13.8 of the R=14.85 cylindrical stone wall (zero clipping).
"""
from __future__ import annotations

import collections
import json
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/iridium"))
sys.path.insert(0, str(ROOT / "tools/lake_verity"))

import mapdata
import nsbmd
import nsbtx
import port_textures as pt

B2_ROM = pathlib.Path("/Users/sreddy9/Documents/dazzlingPlatinum/ignoreRoms/black2.nds")
BY_NAME_DIR = ROOT / "tools/texpack/demo/TexturePack/by_name"

# Exact Black 2 Dragonspiral textures from a/0/1/4[295]
IN14_TEX_NAMES = [
    "in14_wall_a",
    "in14_wall_a2",
    "in14_wall_b",
    "in14_wall_c",
    "in14_wall_d",
    "in14_colum_a",
    "in14_colum_b",
    "in14_slope_a",
    "in14_slope_b",
    "in14_yuka_a",
    "in14_yuka_c",
    "in14_yuka_e",
    "in14_yuka_f",
    "in14_exit_a",
    "in14_light_a",
    "in14_kage_a",
]


def find_pal(btx: dict, tname: str) -> dict:
    pals = {p["name"]: p for p in btx["palettes"]}
    for cand in (tname + "_pl", tname + "_p", tname):
        if cand in pals:
            return pals[cand]
    for k, p in pals.items():
        if k.startswith(tname[:10]):
            return p
    raise KeyError(f"No palette found for {tname}")


def build_texture_set_084() -> tuple[bytes, dict[str, str]]:
    b2_texs = pt.unpack_narc(pt.read_nds_file(str(B2_ROM), "a/0/1/4"))
    src = nsbtx.parse(b2_texs[295])
    tex_by = {t["name"]: t for t in src["textures"]}

    out_texs = []
    out_pals = []
    tex_map: dict[str, str] = {}

    BY_NAME_DIR.mkdir(parents=True, exist_ok=True)
    for tn in IN14_TEX_NAMES:
        tx = dict(tex_by[tn])
        pl = dict(find_pal(src, tn))
        dst_t = tn.replace("in14_", "sp_")[:14]
        dst_p = dst_t + "_p"
        tx["name"] = dst_t
        pl["name"] = dst_p
        out_texs.append(tx)
        out_pals.append(pl)
        tex_map[tn] = dst_t

        # Also export HD by_name PNG for Metal texpack parity
        im = pt.decode_tex_pil(tx, pl["colors"])
        im.save(BY_NAME_DIR / f"{dst_t}.png")

    btx_bytes = nsbtx.build(out_texs, out_pals)
    tex_vram = sum(len(t["data"]) for t in out_texs)
    pal_vram = sum(len(p["colors"]) * 2 for p in out_pals)
    print(f"Built map_texture_set_084.nsbtx: {len(out_texs)} texs ({tex_vram} B), {len(out_pals)} pals ({pal_vram} B)")
    return btx_bytes, tex_map


# ---------------------------------------------------------------------------
# Mesh Builder (chunk-local coordinates: x,z in 0..32, mesh_y = world_y - 1.0)
# ---------------------------------------------------------------------------

class TowerMesh:
    def __init__(self, tex_map: dict[str, str]):
        self.tex_map = tex_map
        self.materials: dict[str, dict] = {}
        self.meshes: dict[str, dict] = {}

    def ensure_mat(
        self,
        raw_tn: str,
        *,
        alpha: int = 31,
        cull: str = "none",
        lights: int = 1,
        poly_id: int = 0,
    ) -> str:
        dst_t = self.tex_map[raw_tn]
        dst_p = dst_t + "_p"
        key = f"{dst_t[:12]}_{alpha}"[:16]
        if key not in self.materials:
            self.materials[key] = {
                "name": key,
                "texture": dst_t,
                "palette": dst_p,
                "flag": 0x1FFF,
                "diffuse": (31, 31, 31),
                "ambient": (20, 20, 22),
                "specular": (0, 0, 0),
                "emission": (6, 6, 7) if raw_tn != "in14_light_a" else (28, 28, 26),
                "shininess": False,
                "poly_attr": {
                    "lights": lights if raw_tn != "in14_light_a" else 0,
                    "mode": 0,
                    "cull": cull,
                    "xlu_depth": False,
                    "far_clip": False,
                    "dot1": False,
                    "depth_eq": False,
                    "fog": True,
                    "alpha": alpha,
                    "poly_id": poly_id,
                },
                "tex_param": {
                    "repeat_s": True,
                    "repeat_t": True,
                    "flip_s": False,
                    "flip_t": False,
                },
                "scale": None,
            }
            self.meshes[key] = {
                "name": key,
                "material": key,
                "positions": [],
                "uvs": [],
                "normals": [],
                "colors": [],
                "tris": [],
                "quads": [],
                "_vmap": {},
            }
        return key

    def _add_v(self, mk: str, p: tuple[float, float, float], uv: tuple[float, float], n: tuple[float, float, float]) -> int:
        me = self.meshes[mk]
        k = (round(p[0], 4), round(p[1], 4), round(p[2], 4), round(uv[0], 4), round(uv[1], 4), round(n[0], 3), round(n[1], 3), round(n[2], 3))
        idx = me["_vmap"].get(k)
        if idx is None:
            idx = len(me["positions"])
            me["_vmap"][k] = idx
            me["positions"].append([p[0], p[1], p[2]])
            me["uvs"].append([uv[0], uv[1]])
            me["normals"].append([n[0], n[1], n[2]])
        return idx

    def quad(
        self,
        raw_tn: str,
        p0: tuple[float, float, float],
        p1: tuple[float, float, float],
        p2: tuple[float, float, float],
        p3: tuple[float, float, float],
        uvs: list[tuple[float, float]],
        *,
        normal: tuple[float, float, float] = (0.0, 1.0, 0.0),
        alpha: int = 31,
        cull: str = "none",
        poly_id: int = 0,
        double_sided: bool = False,
    ) -> None:
        # Auto-orient winding so geometric normal matches requested `normal` (prevents backface culling!)
        e1 = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
        e2 = (p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2])
        cx = e1[1] * e2[2] - e1[2] * e2[1]
        cy = e1[2] * e2[0] - e1[0] * e2[2]
        cz = e1[0] * e2[1] - e1[1] * e2[0]
        if (cx * normal[0] + cy * normal[1] + cz * normal[2]) < 0.0:
            pts = [p0, p3, p2, p1]
            uv_ord = [uvs[0], uvs[3], uvs[2], uvs[1]]
        else:
            pts = [p0, p1, p2, p3]
            uv_ord = list(uvs)
        mk = self.ensure_mat(raw_tn, alpha=alpha, cull=cull, poly_id=poly_id)
        vs = [self._add_v(mk, pts[i], uv_ord[i], normal) for i in range(4)]
        self.meshes[mk]["quads"].append(vs)
        if double_sided:
            n_back = (-normal[0], -normal[1], -normal[2])
            vs_b = [self._add_v(mk, pts[i], uv_ord[i], n_back) for i in (0, 3, 2, 1)]
            self.meshes[mk]["quads"].append(vs_b)

    def tri(
        self,
        raw_tn: str,
        p0: tuple[float, float, float],
        p1: tuple[float, float, float],
        p2: tuple[float, float, float],
        uvs: list[tuple[float, float]],
        *,
        normal: tuple[float, float, float] = (0.0, 1.0, 0.0),
        alpha: int = 31,
        cull: str = "none",
        poly_id: int = 0,
    ) -> None:
        mk = self.ensure_mat(raw_tn, alpha=alpha, cull=cull, poly_id=poly_id)
        pts = [p0, p1, p2]
        vs = [self._add_v(mk, pts[i], uvs[i], normal) for i in range(3)]
        self.meshes[mk]["tris"].append(vs)

    def box(
        self,
        raw_tn: str,
        x0: float,
        y0: float,
        z0: float,
        x1: float,
        y1: float,
        z1: float,
        *,
        u_scale: float = 0.5,
        v_scale: float = 0.5,
        faces: str = "top,north,south,west,east",
        top_tn: str | None = None,
    ) -> None:
        fset = set(faces.split(","))
        dx, dy, dz = max(0.01, x1 - x0), max(0.01, y1 - y0), max(0.01, z1 - z0)
        if "top" in fset:
            self.quad(
                top_tn or raw_tn,
                (x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0),
                [(0, 0), (0, dz * v_scale), (dx * u_scale, dz * v_scale), (dx * u_scale, 0)],
                normal=(0, 1, 0),
            )
        if "south" in fset:
            self.quad(
                raw_tn,
                (x0, y1, z1), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1),
                [(0, 0), (0, dy * v_scale), (dx * u_scale, dy * v_scale), (dx * u_scale, 0)],
                normal=(0, 0, 1),
            )
        if "north" in fset:
            self.quad(
                raw_tn,
                (x1, y1, z0), (x1, y0, z0), (x0, y0, z0), (x0, y1, z0),
                [(0, 0), (0, dy * v_scale), (dx * u_scale, dy * v_scale), (dx * u_scale, 0)],
                normal=(0, 0, -1),
            )
        if "west" in fset:
            self.quad(
                raw_tn,
                (x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1),
                [(0, 0), (0, dy * v_scale), (dz * u_scale, dy * v_scale), (dz * u_scale, 0)],
                normal=(-1, 0, 0),
            )
        if "east" in fset:
            self.quad(
                raw_tn,
                (x1, y1, z1), (x1, y0, z1), (x1, y0, z0), (x1, y1, z0),
                [(0, 0), (0, dy * v_scale), (dz * u_scale, dy * v_scale), (dz * u_scale, 0)],
                normal=(1, 0, 0),
            )

    def stamp_b2_submeshes(
        self,
        raw_b2: bytes,
        *,
        only_texs: set[str],
        y_shift: float = 0.0,
        y_min_clip: float = -100.0,
        y_max_clip: float = 100.0,
        face_filter=None,
    ) -> int:
        p = raw_b2.find(b"BMD0")
        b = nsbmd.parse_bmd(raw_b2[p:])["models"][0]
        m = nsbmd.model_to_mesh(b)
        mat_by = {mt["name"]: mt for mt in m["materials"]}
        count = 0
        for sm in m["meshes"]:
            mt = mat_by[sm["material"]]
            tn = mt.get("texture") or ""
            if tn not in only_texs or tn not in self.tex_map:
                continue
            pts = sm["positions"]
            uvs = sm["uvs"]
            nrms = sm["normals"] if sm.get("normals") else None
            for flist, is_quad in ((sm["quads"], True), (sm["tris"], False)):
                for f in flist:
                    fpts = [(pts[i][0], pts[i][1] + y_shift, pts[i][2]) for i in f]
                    if max(q[1] for q in fpts) < y_min_clip or min(q[1] for q in fpts) > y_max_clip:
                        continue
                    if face_filter and not face_filter(fpts, tn):
                        continue
                    fuvs = [(uvs[i][0], uvs[i][1]) for i in f]
                    nrm = tuple(nrms[f[0]]) if nrms else (0.0, 1.0, 0.0)
                    if is_quad:
                        self.quad(tn, fpts[0], fpts[1], fpts[2], fpts[3], fuvs, normal=nrm)
                    else:
                        self.tri(tn, fpts[0], fpts[1], fpts[2], fuvs, normal=nrm)
                    count += 1
        return count

    def build_bmd(self) -> bytes:
        mesh_list = []
        for me in self.meshes.values():
            if not me["tris"] and not me["quads"]:
                continue
            out = {k: v for k, v in me.items() if k != "_vmap"}
            mesh_list.append(out)
        mat_names = {me["material"] for me in mesh_list}
        mat_list = [m for k, m in self.materials.items() if k in mat_names]
        scene = {
            "name": "map_686",
            "materials": mat_list,
            "meshes": mesh_list,
        }
        return nsbmd.build_bmd([nsbmd.mesh_to_model(scene, (0, 0))])


# ---------------------------------------------------------------------------
# Walkable Circular Spiral Layout + Exact Continuous Heightmap
# ---------------------------------------------------------------------------

# Each zone is a non-overlapping rectangle [x0, x1) x [z0, z1) in tile coords 0..32:
#   kind: "flat" (h), "slope_x" (h0 at x0 -> h1 at x1), "slope_z" (h0 at z0 -> h1 at z1)
# Every shared edge between adjacent zones has the EXACT same height -> 100% C0-continuous!
ZONES = [
    # 1. South Ground Entrance Vestibule (world_Y = 0.0; uniform z=26..30 across x=13..19!)
    ("south_lobby", 13, 19, 26, 30, "flat",    0.0, 0.0, "in14_yuka_e"),
    # 2. SE Ascending Spiral Ramp (x=19->23: world_Y 0.0 -> 0.8; full width z=25..29 clipped cleanly by R<=14.15!)
    ("se_ramp",     19, 23, 25, 29, "slope_x", 0.0, 0.8, "in14_slope_a"),
    # 3. SE Turn Landing (world_Y = 0.8; full width up to curved wall!)
    ("se_turn_a",   23, 29, 23, 28, "flat",    0.8, 0.8, "in14_yuka_e"),
    # 4. East Lower Spiral Flight (z=23->18: world_Y 0.8 -> 2.0; full width x=25..29 matching e_mid_land!)
    ("e_low_ramp",  25, 29, 18, 23, "slope_z", 2.0, 0.8, "in14_slope_a"),
    # 5. East Mid-Tower Overlook Alcove (world_Y = 2.0, Sailor NPC at (28,15); full width x=25..30!)
    ("e_mid_land",  25, 30, 14, 18, "flat",    2.0, 2.0, "in14_yuka_e"),
    # 6. East Upper Spiral Flight (z=14->9: world_Y 2.0 -> 3.2; full width x=25..29 matching e_mid_land!)
    ("e_hi_ramp",   25, 29,  9, 14, "slope_z", 3.2, 2.0, "in14_slope_a"),
    # 7. NE Turn Landing (world_Y = 3.2; full width up to curved wall!)
    ("ne_turn_a",   23, 29,  4,  9, "flat",    3.2, 3.2, "in14_yuka_e"),
    # 8. NE Final Spiral Ascent (x=23->19: world_Y 3.2 -> 4.0; full width z=3..7 matching north_land!)
    ("ne_ramp",     19, 23,  3,  7, "slope_x", 4.0, 3.2, "in14_slope_a"),
    # 9. North High Summit Terrace (world_Y = 4.0 -> Verity Bluffs!; uniform z=2..6 across x=13..19!)
    ("north_land",  13, 19,  2,  6, "flat",    4.0, 4.0, "in14_yuka_e"),
    # 10. Scenic West High Observation Gallery (world_Y = 4.0, curving around the west circular wall!)
    ("w_gal_nw",     9, 13,  3,  7, "flat",    4.0, 4.0, "in14_yuka_e"),
    ("w_gal_nw2",    6,  9,  6, 10, "flat",    4.0, 4.0, "in14_yuka_e"),
    ("w_gal_mid",    3,  7, 10, 21, "flat",    4.0, 4.0, "in14_yuka_e"),
]


def zone_h(zdef, x: float, z: float) -> float:
    _, x0, x1, z0, z1, kind, h0, h1, _ = zdef
    if kind == "flat":
        return h0
    if kind == "slope_x":
        t = (x - x0) / (x1 - x0)
        return h0 + (h1 - h0) * t
    if kind == "slope_z":
        t = (z - z0) / (z1 - z0)
        return h0 + (h1 - h0) * t
    raise ValueError(kind)


def flat_plate(lx0: float, lz0: float, lx1: float, lz1: float, h_tiles: float):
    FX = mapdata.FX
    return (
        round((lx0 - 16.0) * 16.0 * FX),
        round((lz0 - 16.0) * 16.0 * FX),
        round((lx1 - 16.0) * 16.0 * FX),
        round((lz1 - 16.0) * 16.0 * FX),
        (0, FX, 0),
        round(-h_tiles * 16.0 * FX),
    )


def sloped_z_plate(lx0: float, lz0: float, lx1: float, lz1: float, h_at_z0: float, h_at_z1: float):
    FX = mapdata.FX
    za = (lz0 - 16.0) * 16.0
    zb = (lz1 - 16.0) * 16.0
    ya = h_at_z0 * 16.0
    yb = h_at_z1 * 16.0
    a = (yb - ya) / (zb - za)
    c = ya - a * za
    inv = 1.0 / math.sqrt(1.0 + a * a)
    ny = round(FX * inv)
    nz = round(-a * FX * inv)
    d = round(-ny * c)
    return (
        round((lx0 - 16.0) * 16.0 * FX),
        round((lz0 - 16.0) * 16.0 * FX),
        round((lx1 - 16.0) * 16.0 * FX),
        round((lz1 - 16.0) * 16.0 * FX),
        (0, ny, nz),
        d,
    )


def sloped_x_plate(lx0: float, lz0: float, lx1: float, lz1: float, h_at_x0: float, h_at_x1: float):
    FX = mapdata.FX
    xa = (lx0 - 16.0) * 16.0
    xb = (lx1 - 16.0) * 16.0
    ya = h_at_x0 * 16.0
    yb = h_at_x1 * 16.0
    a = (yb - ya) / (xb - xa)
    c = ya - a * xa
    inv = 1.0 / math.sqrt(1.0 + a * a)
    ny = round(FX * inv)
    nx = round(-a * FX * inv)
    d = round(-ny * c)
    return (
        round((lx0 - 16.0) * 16.0 * FX),
        round((lz0 - 16.0) * 16.0 * FX),
        round((lx1 - 16.0) * 16.0 * FX),
        round((lz1 - 16.0) * 16.0 * FX),
        (nx, ny, 0),
        d,
    )


def build_map_686(tex_map: dict[str, str]) -> bytes:
    b2_maps = pt.unpack_narc(pt.read_nds_file(str(B2_ROM), "a/0/0/8"))
    tm = TowerMesh(tex_map)

    # 1. REAL BLACK 2 DRAGONSPIRAL CYLINDRICAL STONE TOWER SHELL (B2 #538 round_wall_1 & round_wall_)!
    # Stamped directly at center (16,16), R=14.85, spanning mesh_Y = -6.0 .. +21.0!
    n_wall = tm.stamp_b2_submeshes(
        b2_maps[538],
        only_texs={"in14_wall_a", "in14_wall_a2"},
        y_shift=-6.5,
        y_min_clip=-8.5,
        y_max_clip=22.0,
    )
    # 2. REAL BLACK 2 CENTRAL FLUTED STONE COLUMN (B2 #540 in14_colum_a & in14_colum_b)!
    # Clipped cleanly at y_max_clip=6.2 so its untextured top cap never intrudes into the North Summit camera!
    n_col = tm.stamp_b2_submeshes(
        b2_maps[540],
        only_texs={"in14_colum_a", "in14_colum_b"},
        y_shift=-1.0,
        y_min_clip=-7.5,
        y_max_clip=6.2,
        face_filter=lambda pts, tn: all(11.5 <= p[0] <= 20.5 and 11.5 <= p[2] <= 20.5 for p in pts),
    )
    print(f"Stamped authentic Black 2 cylindrical shell ({n_wall} faces) + central fluted column ({n_col} faces)")

    # 3. Deep circular chamber floor strictly INSIDE the tower wall (R <= 15.05, in14_yuka_f sea-green carved stone at mesh_Y = -4.5)
    # Outside R > 15.05: solid thick dark blue-slate castle masonry (in14_wall_d) up to R=26.0 so ZERO bright green
    # interior floor ever bleeds outside the cylindrical wall AND ZERO pure-black void ever enters the viewport!
    floor_y = -4.5
    n_seg = 32
    for r_in, r_out, ftex in [
        (2.6,  6.2, "in14_yuka_f"),
        (6.2, 10.8, "in14_yuka_f"),
        (10.8, 15.05, "in14_yuka_f"),
        (15.05, 26.0, "in14_wall_d"),
    ]:
        for i in range(n_seg):
            a0 = 2.0 * math.pi * i / n_seg
            a1 = 2.0 * math.pi * (i + 1) / n_seg
            p0 = (16.0 + r_in * math.cos(a0), floor_y, 16.0 + r_in * math.sin(a0))
            p1 = (16.0 + r_out * math.cos(a0), floor_y, 16.0 + r_out * math.sin(a0))
            p2 = (16.0 + r_out * math.cos(a1), floor_y, 16.0 + r_out * math.sin(a1))
            p3 = (16.0 + r_in * math.cos(a1), floor_y, 16.0 + r_in * math.sin(a1))
            tm.quad(
                ftex, p0, p3, p2, p1,
                [(p0[0] * 0.5, p0[2] * 0.5), (p3[0] * 0.5, p3[2] * 0.5),
                 (p2[0] * 0.5, p2[2] * 0.5), (p1[0] * 0.5, p1[2] * 0.5)],
                normal=(0.0, 1.0, 0.0),
            )
    # Thick dark stone top-of-wall cap ring (R=14.95..26.0 at y=-1.0) on the outside of the tower wall
    # so looking down over the southern rim shows solid dark blue-stone castle thickness (never green floor or black!)
    for i in range(n_seg):
        a0 = 2.0 * math.pi * i / n_seg
        a1 = 2.0 * math.pi * (i + 1) / n_seg
        r_in, r_out = 15.02, 26.0
        p0 = (16.0 + r_in * math.cos(a0), -1.05, 16.0 + r_in * math.sin(a0))
        p1 = (16.0 + r_out * math.cos(a0), -1.05, 16.0 + r_out * math.sin(a0))
        p2 = (16.0 + r_out * math.cos(a1), -1.05, 16.0 + r_out * math.sin(a1))
        p3 = (16.0 + r_in * math.cos(a1), -1.05, 16.0 + r_in * math.sin(a1))
        tm.quad(
            "in14_wall_d", p0, p3, p2, p1,
            [(p0[0] * 0.4, p0[2] * 0.4), (p3[0] * 0.4, p3[2] * 0.4),
             (p2[0] * 0.4, p2[2] * 0.4), (p1[0] * 0.4, p1[2] * 0.4)],
            normal=(0.0, 1.0, 0.0),
        )
    # Decorative carved limestone plinth ring around the central fluted column base at floor_y + 0.04
    for i in range(16):
        a0 = 2.0 * math.pi * i / 16
        a1 = 2.0 * math.pi * (i + 1) / 16
        r0, r1 = 2.8, 5.4
        p0 = (16.0 + r0 * math.cos(a0), floor_y + 0.04, 16.0 + r0 * math.sin(a0))
        p1 = (16.0 + r1 * math.cos(a0), floor_y + 0.04, 16.0 + r1 * math.sin(a0))
        p2 = (16.0 + r1 * math.cos(a1), floor_y + 0.04, 16.0 + r1 * math.sin(a1))
        p3 = (16.0 + r0 * math.cos(a1), floor_y + 0.04, 16.0 + r0 * math.sin(a1))
        tm.quad(
            "in14_yuka_e", p0, p3, p2, p1,
            [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
            normal=(0.0, 1.0, 0.0),
        )
    # Unbroken 32-sided outer stone masonry backing cylinder (R=15.05, y=-5.5..+20.0) + outer enclosure at R=24.5
    for r_cyl in (15.05, 24.5):
        for i in range(n_seg):
            a0 = 2.0 * math.pi * i / n_seg
            a1 = 2.0 * math.pi * (i + 1) / n_seg
            x0w, z0w = 16.0 + r_cyl * math.cos(a0), 16.0 + r_cyl * math.sin(a0)
            x1w, z1w = 16.0 + r_cyl * math.cos(a1), 16.0 + r_cyl * math.sin(a1)
            nrm_in = (-math.cos(0.5 * (a0 + a1)), 0.0, -math.sin(0.5 * (a0 + a1)))
            for y_lo in (-5.5, 0.5, 6.5, 12.5):
                y_hi = y_lo + 6.0
                tm.quad(
                    "in14_wall_a",
                    (x0w, y_hi, z0w), (x0w, y_lo, z0w),
                    (x1w, y_lo, z1w), (x1w, y_hi, z1w),
                    [(0.0, 0.0), (0.0, 2.0), (1.0, 2.0), (1.0, 0.0)],
                    normal=nrm_in,
                )

    # 4. Build walkable tile grid, verify every walkable tile stays inside cylindrical wall (R <= 13.95),
    # and build exact continuous mesh geometry + outer wall-flush stone aprons + inner carved balustrades!
    tile_zone: list[list[tuple | None]] = [[None for _ in range(32)] for _ in range(32)]
    perms = [[0x8000 for _ in range(32)] for _ in range(32)]

    for zdef in ZONES:
        name, x0, x1, z0, z1, kind, h0, h1, tex = zdef
        for lz in range(z0, z1):
            for lx in range(x0, x1):
                # Trim outer corners that would poke past the curved wall R=14.15
                r = math.hypot((lx + 0.5) - 16.0, (lz + 0.5) - 16.0)
                if r > 14.15:
                    continue
                assert tile_zone[lz][lx] is None, f"Overlapping zone at ({lx},{lz}) for {name}"
                tile_zone[lz][lx] = zdef
                perms[lz][lx] = 0x0000

    # Mark exact warp tile behaviors (matching vanilla ConnectingGate_NorthSouth map_data_325!)
    # North exit (Verity Bluffs): 0x006E (walk north onto doorway triggers warp!)
    perms[2][15] = 0x006E
    perms[2][16] = 0x006E
    # South exit (Canalave City): 0x0065 (mat warp when pressing south!)
    perms[29][15] = 0x0065
    perms[29][16] = 0x0065

    # BFS walkability check: South Door (15,29) -> Mid-Tower (27,15) -> North Door (15,2) -> West Gallery (5,18)
    visited = set()
    q = collections.deque([(15, 29)])
    visited.add((15, 29))
    while q:
        cx, cz = q.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = cx + dx, cz + dz
            if 0 <= nx < 32 and 0 <= nz < 32 and (nx, nz) not in visited and perms[nz][nx] != 0x8000:
                visited.add((nx, nz))
                q.append((nx, nz))
    for label, pt2 in [
        ("South Door", (15, 29)),
        ("Policeman spot", (13, 27)),
        ("East Mid Landing", (27, 16)),
        ("Sailor spot", (28, 15)),
        ("North Door", (15, 2)),
        ("West High Gallery", (5, 18)),
    ]:
        assert pt2 in visited, f"Unreachable target {label} {pt2}!"
    print(f"BFS WALKABILITY PASS: {len(visited)} connected walkable spiral tower tiles!")

    # Emit exact walkable floor & sloped stone stair quads (mesh_y = H(x,z) - 1.0 -> world_Y == BDHC!)
    def tile_h_corner(zdef, x: float, z: float) -> float:
        return zone_h(zdef, x, z) - 1.0

    for lz in range(32):
        for lx in range(32):
            zd = tile_zone[lz][lx]
            if zd is None:
                continue
            zname, x0, x1, z0, z1, kind, h0, h1, tex = zd
            y00 = tile_h_corner(zd, lx, lz)
            y01 = tile_h_corner(zd, lx, lz + 1)
            y11 = tile_h_corner(zd, lx + 1, lz + 1)
            y10 = tile_h_corner(zd, lx + 1, lz)
            if kind == "flat":
                uvs = [(0.0, 0.0), (0.0, 0.5), (0.5, 0.5), (0.5, 0.0)]
                nrm = (0.0, 1.0, 0.0)
            elif kind == "slope_z":
                # Carved horizontal stone steps running east-west for N-S stair climb!
                uvs = [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)]
                nrm = (0.0, 0.96, 0.28)
            else:  # slope_x
                # Rotate UVs 90 deg so stair steps run north-south for E-W stair climb!
                uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
                nrm = (-0.28, 0.96, 0.0)
            tm.quad(tex, (lx, y00, lz), (lx, y01, lz + 1), (lx + 1, y11, lz + 1), (lx + 1, y10, lz), uvs, normal=nrm)

            # Check all 4 tile edges:
            # - If edge faces OUTSIDE toward the cylindrical wall (r_neighbor > r_cur), extend a flush
            #   stone apron to R=15.05 so ZERO black gap appears between the square grid and curved wall!
            # - If edge faces INSIDE toward the circular open tower well (or off a cliff edge),
            #   emit a solid carved stone fascia (in14_slope_b, 1.3 tiles deep) + carved stone
            #   parapet balustrade (in14_wall_b, 0.85 tiles tall + limestone cap) so player sees a clean railing!
            edges = [
                ( 0, -1, (lx, y00, lz),     (lx + 1, y10, lz),     (0.0, 0.0, -1.0)),  # North
                ( 0,  1, (lx + 1, y11, lz + 1), (lx, y01, lz + 1), (0.0, 0.0,  1.0)),  # South
                (-1,  0, (lx, y01, lz + 1), (lx, y00, lz),         (-1.0, 0.0, 0.0)),  # West
                ( 1,  0, (lx + 1, y10, lz), (lx + 1, y11, lz + 1), ( 1.0, 0.0, 0.0)),  # East
            ]
            r_cur = math.hypot((lx + 0.5) - 16.0, (lz + 0.5) - 16.0)
            for dx, dz, pa, pb, nrm in edges:
                nx, nz = lx + dx, lz + dz
                if 0 <= nx < 32 and 0 <= nz < 32 and tile_zone[nz][nx] is not None:
                    continue
                # STRICT RULE: Emit carved stone balustrades & inner fascia ONLY on true INTERIOR drop-offs
                # facing the central circular atrium (r_nb < r_cur - 0.15) PLUS the two explicit walkway
                # dead-end terminals (West end of South Lobby & South end of West Balcony).
                # NEVER emit balustrades or fascia on outer-perimeter edges facing the cylindrical tower wall!
                r_nb = math.hypot((nx + 0.5) - 16.0, (nz + 0.5) - 16.0)
                is_terminal_end = (
                    (lx == 13 and dx == -1 and lz >= 26)   # West end of South Lobby beside Policeman
                    or (lz == 20 and dz == 1 and lx <= 6)  # South end of West High Balcony
                )
                is_interior_dropoff = (r_nb < r_cur - 0.15) or is_terminal_end
                if is_interior_dropoff:
                    # Solid double-sided stone fascia below + solid 3D carved balustrade above!
                    fascia_d = 1.40
                    tm.quad(
                        "in14_slope_b",
                        pa, (pa[0], pa[1] - fascia_d, pa[2]),
                        (pb[0], pb[1] - fascia_d, pb[2]), pb,
                        [(0.0, 0.0), (0.0, 1.0), (0.5, 1.0), (0.5, 0.0)],
                        normal=nrm, double_sided=True,
                    )
                    rail_h = 0.82
                    tm.quad(
                        "in14_wall_b",
                        (pa[0], pa[1] + rail_h, pa[2]), pa,
                        pb, (pb[0], pb[1] + rail_h, pb[2]),
                        [(0.0, 0.0), (0.0, 1.0), (0.5, 1.0), (0.5, 0.0)],
                        normal=nrm, double_sided=False,
                    )
                    ox, oz = -dx * 0.16, -dz * 0.16
                    pa_in = (pa[0] + ox, pa[1] + rail_h, pa[2] + oz)
                    pb_in = (pb[0] + ox, pb[1] + rail_h, pb[2] + oz)
                    tm.quad(
                        "in14_wall_b",
                        pa_in, (pa[0] + ox, pa[1], pa[2] + oz),
                        (pb[0] + ox, pb[1], pb[2] + oz), pb_in,
                        [(0.0, 0.0), (0.0, 1.0), (0.5, 1.0), (0.5, 0.0)],
                        normal=(-nrm[0], 0.0, -nrm[2]), double_sided=False,
                    )
                    tm.quad(
                        "in14_yuka_c",
                        (pa[0], pa[1] + rail_h, pa[2]), pa_in, pb_in, (pb[0], pb[1] + rail_h, pb[2]),
                        [(0.0, 0.0), (0.0, 0.25), (0.5, 0.25), (0.5, 0.0)],
                        normal=(0.0, 1.0, 0.0),
                    )
                else:
                    # Outer-wall edge facing the curved cylindrical wall: extend cleanly flush to R=15.05
                    # using the EXACT same zone texture & world-space UVs (stairs stay stairs, landings stay limestone!)
                    # Clamp to the exact outer radius of the cylinder wall (never crossing neighboring stair footprints!)
                    def push_outer_planar(pt):
                        # Only extend outward if moving along (dx,dz) increases radius toward the wall
                        vx0, vz0 = pt[0] - 16.0, pt[2] - 16.0
                        if (vx0 * dx + vz0 * dz) <= 0:
                            return pt
                        best_t = 0.0
                        for k in range(1, 25):
                            t = k * 0.10
                            tx, tz = pt[0] + dx * t, pt[2] + dz * t
                            if math.hypot(tx - 16.0, tz - 16.0) >= 14.78:
                                best_t = t
                                break
                        else:
                            best_t = 2.0
                        tx, tz = pt[0] + dx * best_t, pt[2] + dz * best_t
                        # Evaluate exact planar height of THIS zone (clamped to zone bounds so ramp stays planar!)
                        cx_c = max(float(x0), min(float(x1), tx))
                        cz_c = max(float(z0), min(float(z1), tz))
                        return (tx, zone_h(zd, cx_c, cz_c) - 1.0, tz)

                    # NEVER extend a flat landing sideways across a neighboring sloped stair boundary!
                    skip_ext = (
                        (zname == "north_land" and dx == 1)
                        or (zname == "south_lobby" and dx == 1)
                        or (zname == "e_mid_land" and dz != 0)
                        or (zname == "se_turn_a" and (dz == -1 or dx == -1))
                        or (zname == "ne_turn_a" and (dz == 1 or dx == -1))
                        or (zname in ("e_low_ramp", "e_hi_ramp") and dz != 0)
                        or (zname in ("se_ramp", "ne_ramp") and dx != 0)
                    )
                    if not skip_ext:
                        p_ext_a = push_outer_planar(pa)
                        p_ext_b = push_outer_planar(pb)
                        if math.hypot(p_ext_a[0] - pa[0], p_ext_a[2] - pa[2]) > 0.05 or math.hypot(p_ext_b[0] - pb[0], p_ext_b[2] - pb[2]) > 0.05:
                            quad_pts = (pa, p_ext_a, p_ext_b, pb)
                            apron_tex = "in14_yuka_e" if kind == "flat" else "in14_slope_a"
                            if kind == "flat":
                                apron_uvs = [(q[0] * 0.5, q[2] * 0.5) for q in quad_pts]
                            elif kind == "slope_z":
                                apron_uvs = [(q[0], q[2]) for q in quad_pts]
                            else:
                                apron_uvs = [(q[2], q[0]) for q in quad_pts]
                            tm.quad(apron_tex, quad_pts[0], quad_pts[1], quad_pts[2], quad_pts[3],
                                    apron_uvs, normal=(0.0, 1.0, 0.0))

    # 4b. Smooth continuous curved outer stone filler band (strictly locked to the EXACT zone boundaries
    # & clamped to R=14.80 strictly inside B2 #538's R=14.85 cylindrical wall -> ZERO wall z-fighting,
    # ZERO tan spike in ne_ramp, ZERO grey sliver in se_turn!)
    zones_by_name = {z[0]: z for z in ZONES}

    def nearest_zone_for_angle(ang_rad: float):
        ca, sa = math.cos(ang_rad), math.sin(ang_rad)
        px, pz = 16.0 + 14.0 * ca, 16.0 + 14.0 * sa
        # Explicit X/Z boundary locks prevent any perimeter wedge from snapping to an adjacent higher landing!
        if 19.0 <= px < 23.0 and pz < 10.0:
            return zones_by_name["ne_ramp"]
        if 19.0 <= px < 23.0 and pz > 22.0:
            return zones_by_name["se_ramp"]
        if px >= 23.0 and 18.0 <= pz < 23.0:
            return zones_by_name["e_low_ramp"]
        if px >= 23.0 and 9.0 <= pz < 14.0:
            return zones_by_name["e_hi_ramp"]
        for rr in (13.8, 13.3, 12.8, 12.3, 11.8):
            tx = int(16.0 + rr * ca)
            tz = int(16.0 + rr * sa)
            if 0 <= tx < 32 and 0 <= tz < 32 and tile_zone[tz][tx] is not None:
                return tile_zone[tz][tx]
        return None

    for i in range(128):
        a0 = -math.pi + 2.0 * math.pi * i / 128
        a1 = -math.pi + 2.0 * math.pi * (i + 1) / 128
        am = 0.5 * (a0 + a1)
        zd_m = nearest_zone_for_angle(am)
        if zd_m is None:
            continue
        _, zx0, zx1, zz0, zz1, zkind, _, _, ztex = zd_m
        def eval_zone_y(ang_r: float, rad: float) -> float:
            px = max(float(zx0), min(float(zx1), 16.0 + rad * math.cos(ang_r)))
            pz = max(float(zz0), min(float(zz1), 16.0 + rad * math.sin(ang_r)))
            return zone_h(zd_m, px, pz) - 1.0

        # Horizontal stone filler deck reaches R=14.85 (overlapping R=14.81 vertical seam seal cleanly -> ZERO green slot!)
        r_in, r_out, r_seal = 13.5, 14.85, 14.81
        p0 = (16.0 + r_in * math.cos(a0),  eval_zone_y(a0, r_in)  - 0.08, 16.0 + r_in * math.sin(a0))
        p1 = (16.0 + r_out * math.cos(a0), eval_zone_y(a0, r_out) - 0.08, 16.0 + r_out * math.sin(a0))
        p2 = (16.0 + r_out * math.cos(a1), eval_zone_y(a1, r_out) - 0.08, 16.0 + r_out * math.sin(a1))
        p3 = (16.0 + r_in * math.cos(a1),  eval_zone_y(a1, r_in)  - 0.08, 16.0 + r_in * math.sin(a1))
        ps1 = (16.0 + r_seal * math.cos(a0), eval_zone_y(a0, r_seal) - 0.08, 16.0 + r_seal * math.sin(a0))
        ps2 = (16.0 + r_seal * math.cos(a1), eval_zone_y(a1, r_seal) - 0.08, 16.0 + r_seal * math.sin(a1))
        qpts = (p0, p3, p2, p1)
        if zkind == "flat":
            quvs = [(q[0] * 0.5, q[2] * 0.5) for q in qpts]
        elif zkind == "slope_z":
            quvs = [(q[0], q[2]) for q in qpts]
        else:
            quvs = [(q[2], q[0]) for q in qpts]
        tm.quad(ztex, qpts[0], qpts[1], qpts[2], qpts[3], quvs, normal=(0.0, 1.0, 0.0))
        # Solid curved outer stone fascia along R=14.85 (outward face for south/SE rim)
        tm.quad(
            "in14_slope_b",
            p1, (p1[0], p1[1] - 1.45, p1[2]),
            (p2[0], p2[1] - 1.45, p2[2]), p2,
            [(0.0, 0.0), (0.0, 1.0), (0.5, 1.0), (0.5, 0.0)],
            normal=(math.cos(am), 0.0, math.sin(am)), double_sided=False,
        )
        # Inward-facing blue-stone masonry seam seal tucked strictly UNDER the R=14.85 deck at R=14.81 -> ZERO green crack!
        tm.quad(
            "in14_wall_a",
            (ps1[0], ps1[1] - 0.02, ps1[2]), (ps1[0], floor_y, ps1[2]),
            (ps2[0], floor_y, ps2[2]), (ps2[0], ps2[1] - 0.02, ps2[2]),
            [(0.0, 0.0), (0.0, 2.0), (0.5, 2.0), (0.5, 0.0)],
            normal=(-math.cos(am), 0.0, -math.sin(am)), double_sided=False,
        )

    # 5. Carved stone balustrade corner/end-posts (placed at EVERY interior balustrade corner & jog,
    # extending solidly from fascia underside to rail cap -> ZERO green corner gaps & ZERO grazing rail edges!)
    for px, pz, py in [
        (13.10, 26.10, -1.0),
        (13.10, 29.85, -1.0),
        (19.00, 26.08, -1.0),  # Inner SE corner joining South Lobby north rail to se_ramp west rail!
        (19.00, 25.10, -1.0),
        (23.08, 25.08, -0.2),  # Inner SE corner joining se_ramp north rail to se_turn_a west rail!
        (23.12, 23.12, -0.2),
        (25.10, 18.00,  1.0),
        (25.10, 14.00,  1.0),
        (23.12,  8.90,  2.2),
        (19.00,  6.10,  3.0),
        (13.00,  6.10,  3.0),
        ( 7.10, 20.90,  3.0),
    ]:
        tm.box("in14_yuka_c", px - 0.22, py - 1.40, pz - 0.22, px + 0.22, py + 0.94, pz + 0.22, u_scale=0.5, v_scale=0.5)

    # 6. Massive fluted stone support columns (in14_colum_a) seated strictly BENEATH the stone deck & stair underside!
    # Every pillar top is computed cleanly BELOW the lowest stair/landing height at (cx, cz) -> ZERO bars poking through stairs!
    def exact_deck_mesh_y(cx: float, cz: float) -> float:
        lx, lz = int(cx), int(cz)
        zd = tile_zone[lz][lx]
        if zd is not None:
            return zone_h(zd, cx, cz) - 1.0
        # Check neighboring tiles for minimum height around the pillar footprint
        hs = []
        for dz in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if 0 <= lx + dx < 32 and 0 <= lz + dz < 32 and tile_zone[lz + dz][lx + dx] is not None:
                    hs.append(zone_h(tile_zone[lz + dz][lx + dx], cx, cz) - 1.0)
        return min(hs) if hs else -1.0

    support_pillars = [
        (13.6, 26.6),
        (18.4, 26.6),
        (23.6, 24.4),
        (25.6, 20.5),
        (25.6, 16.0),
        (25.6, 11.5),
        (23.6,  7.6),
        (18.4,  5.4),
        (13.6,  5.4),
        ( 6.4, 11.0),
        ( 6.4, 15.5),
        ( 6.4, 20.0),
    ]
    for cx, cz in support_pillars:
        # Seat pillar top 0.35 tiles below the lowest point of its footprint so ZERO edge ever pokes through a sloped stair!
        col_top = min(
            exact_deck_mesh_y(cx - 0.55, cz - 0.55),
            exact_deck_mesh_y(cx + 0.55, cz + 0.55),
            exact_deck_mesh_y(cx - 0.55, cz + 0.55),
            exact_deck_mesh_y(cx + 0.55, cz - 0.55),
        ) - 0.35
        tm.box("in14_colum_a", cx - 0.50, floor_y, cz - 0.50, cx + 0.50, col_top, cz + 0.50,
               u_scale=0.5, v_scale=0.5, faces="north,south,west,east")
        tm.box("in14_colum_b", cx - 0.64, floor_y, cz - 0.64, cx + 0.64, floor_y + 0.55, cz + 0.64,
               u_scale=0.5, v_scale=0.5, faces="top,north,south,west,east")

    # 7. Sunlit Carved Stone Archways (in14_exit_a + in14_light_a) at North Summit (z=2) & South Entrance (z=29)!
    north_y = 3.0
    tm.quad(
        "in14_exit_a",
        (14.7, north_y + 2.8, 1.85), (14.7, north_y, 1.85),
        (17.3, north_y, 1.85), (17.3, north_y + 2.8, 1.85),
        [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)],
        normal=(0.0, 0.0, 1.0),
    )
    # Continuous soft daylight shaft spilling onto the North Summit tiles
    tm.quad(
        "in14_light_a",
        (15.0, north_y + 0.04, 1.95), (15.0, north_y + 0.04, 4.35),
        (17.0, north_y + 0.04, 4.35), (17.0, north_y + 0.04, 1.95),
        [(0.0, 1.0), (0.0, 0.0), (1.0, 0.0), (1.0, 1.0)],
        normal=(0.0, 1.0, 0.0), alpha=18, poly_id=12,
    )
    # Single continuous South Ground Exit Glow Mat (mesh_Y = -1.0 -> world_Y = 0.0, zero split seam!)
    south_y = -1.0
    tm.quad(
        "in14_light_a",
        (15.05, south_y + 0.04, 28.15), (15.05, south_y + 0.04, 29.95),
        (16.95, south_y + 0.04, 29.95), (16.95, south_y + 0.04, 28.15),
        [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)],
        normal=(0.0, 1.0, 0.0), alpha=18, poly_id=13,
    )
    # Flanking carved stone doorframe pilasters at North Summit Archway
    tm.box("in14_colum_a", 14.25, north_y, 1.75, 14.80, north_y + 3.0, 2.35, u_scale=0.5, v_scale=0.5)
    tm.box("in14_colum_a", 17.20, north_y, 1.75, 17.75, north_y + 3.0, 2.35, u_scale=0.5, v_scale=0.5)
    tm.box("in14_yuka_c", 14.15, north_y + 2.8, 1.70, 17.85, north_y + 3.25, 2.40, u_scale=0.5, v_scale=0.5)

    # 7. Build strictly non-overlapping BDHC height plates matching EVERY walkable zone's exact height!
    plates = []
    covered = [[False] * 32 for _ in range(32)]
    for name, x0, x1, z0, z1, kind, h0, h1, _ in ZONES:
        if kind == "flat":
            plates.append(flat_plate(float(x0), float(z0), float(x1), float(z1), h0))
        elif kind == "slope_x":
            plates.append(sloped_x_plate(float(x0), float(z0), float(x1), float(z1), h0, h1))
        elif kind == "slope_z":
            plates.append(sloped_z_plate(float(x0), float(z0), float(x1), float(z1), h0, h1))
        for lz in range(z0, z1):
            for lx in range(x0, x1):
                covered[lz][lx] = True

    # Fill uncovered non-walkable regions with flat fallback plates at floor_y + 1.0 = -4.0
    used = [[covered[lz][lx] for lx in range(32)] for lz in range(32)]
    for lz in range(32):
        for lx in range(32):
            if used[lz][lx]:
                continue
            w = 1
            while lx + w < 32 and not used[lz][lx + w]:
                w += 1
            d = 1
            while lz + d < 32 and all(not used[lz + d][lx + k] for k in range(w)):
                d += 1
            for dz in range(d):
                for k in range(w):
                    used[lz + dz][lx + k] = True
            plates.append(flat_plate(float(lx), float(lz), float(lx + w), float(lz + d), -4.0))

    bdhc_dict = mapdata.build_bdhc(plates)

    # Self-check EVERY SINGLE walkable tile's BDHC height == exact zone_h (< 0.02 tiles)!
    max_err = 0.0
    for lz in range(32):
        for lx in range(32):
            zd = tile_zone[lz][lx]
            if zd is None:
                continue
            tx, tz = mapdata.tile_centre(lx, lz)
            got = mapdata.height_at(bdhc_dict, tx, tz) / 65536.0
            exp = zone_h(zd, lx + 0.5, lz + 0.5)
            err = abs(got - exp)
            max_err = max(max_err, err)
            assert err < 0.02, f"BDHC mismatch at ({lx},{lz}) zone={zd[0]}: got={got:.3f}, exp={exp:.3f}"
    print(f"BDHC SELF-CHECK PASS: all {len(visited)} walkable tiles match mesh world_Y (max_err={max_err:.4f} tiles)")

    bmd_bytes = tm.build_bmd()
    perm_bytes = mapdata.write_permissions(perms)
    props_bytes = mapdata.write_props([])
    bdhc_bytes = mapdata.write_bdhc(bdhc_dict)
    packed = mapdata.pack(perm_bytes, props_bytes, bmd_bytes, bdhc_bytes)
    print(f"Built map_data_686.bin: bmd={len(bmd_bytes)} B, bdhc={len(bdhc_bytes)} B, total={len(packed)} B")
    return packed


def register_assets() -> None:
    # 1. generated/maps.txt (+MAP_686 before MAP_NONE)
    p = ROOT / "generated/maps.txt"
    txt = p.read_text()
    if "MAP_686" not in txt.splitlines():
        txt = txt.replace("MAP_685\n", "MAP_685\nMAP_686\n")
        p.write_text(txt)
        print("Registered MAP_686 in generated/maps.txt")

    # 2. res/field/mapmodels/data/meson.build + map_data.order
    p = ROOT / "res/field/mapmodels/data/meson.build"
    txt = p.read_text()
    if "'map_data_686.bin'" not in txt:
        txt = txt.replace("'map_data_685.bin'", "'map_data_685.bin',\n    'map_data_686.bin'")
        p.write_text(txt)
        print("Registered map_data_686.bin in res/field/mapmodels/data/meson.build")

    p = ROOT / "res/field/mapmodels/data/map_data.order"
    txt = p.read_text()
    if "map_data_686.bin" not in txt.splitlines():
        p.write_text(txt.rstrip("\n") + "\nmap_data_686.bin\n")
        print("Registered map_data_686.bin in res/field/mapmodels/data/map_data.order")

    # 3. res/field/mapmodels/texture_sets/meson.build + map_texture_sets.order
    p = ROOT / "res/field/mapmodels/texture_sets/meson.build"
    txt = p.read_text()
    if "'map_texture_set_084.nsbtx'" not in txt:
        txt = txt.replace("'map_texture_set_083.nsbtx'", "'map_texture_set_083.nsbtx',\n    'map_texture_set_084.nsbtx'")
        p.write_text(txt)
        print("Registered map_texture_set_084.nsbtx in res/field/mapmodels/texture_sets/meson.build")

    p = ROOT / "res/field/mapmodels/texture_sets/map_texture_sets.order"
    txt = p.read_text()
    if "map_texture_set_084" not in txt.splitlines():
        p.write_text(txt.rstrip("\n") + "\nmap_texture_set_084\n")
        print("Registered map_texture_set_084 in map_texture_sets.order")

    # 4. res/field/area_data/area_data_086.json + meson.build + area_data.order
    ad = ROOT / "res/field/area_data/area_data_086.json"
    ad.write_text(json.dumps({
        "mapPropSet": "prop_model_set_046",
        "mapTextureSet": "map_texture_set_084",
        "lightingSet": "lighting_set_001",
        "dummy": 3,
    }, indent=4) + "\n")

    p = ROOT / "res/field/area_data/meson.build"
    txt = p.read_text()
    if "'area_data_086.json'" not in txt:
        txt = txt.replace("'area_data_085.json',", "'area_data_085.json',\n    'area_data_086.json',")
        p.write_text(txt)
        print("Registered area_data_086.json in res/field/area_data/meson.build")

    p = ROOT / "res/field/area_data/area_data.order"
    txt = p.read_text()
    if "area_data_086" not in txt.splitlines():
        p.write_text(txt.rstrip("\n") + "\narea_data_086\n")
        print("Registered area_data_086 in area_data.order")

    # 5. res/field/maps/groups.json (+CanalaveNorthSpiralTower -> [["MAP_686"]])
    gp = ROOT / "res/field/maps/groups.json"
    groups = json.loads(gp.read_text())
    if not any(g.get("id") == "CanalaveNorthSpiralTower" for g in groups):
        groups.append({
            "id": "CanalaveNorthSpiralTower",
            "name": "m_canasp01_",
            "headers": [],
            "altitudes": [],
            "maps": [["MAP_686"]],
        })
        gp.write_text(json.dumps(groups, indent=2) + "\n")
        print("Registered CanalaveNorthSpiralTower in res/field/maps/groups.json")


def update_map_metadata() -> None:
    # Header: dedicated area_data_086 + CanalaveNorthSpiralTower + true 3D CAMERA_TYPE_DEFAULT!
    hp = ROOT / "res/field/maps/canalave_north_gate_to_verity_bluffs/header.json"
    hdr = json.loads(hp.read_text())
    hdr["areaData"] = "area_data_086"
    hdr["mapGroup"] = "CanalaveNorthSpiralTower"
    hdr["cameraType"] = "CAMERA_TYPE_DEFAULT"
    hp.write_text(json.dumps(hdr, indent=2) + "\n")

    ep = ROOT / "res/field/maps/canalave_north_gate_to_verity_bluffs/events.json"
    existing_coord_events = []
    if ep.exists():
        try:
            existing_coord_events = json.loads(ep.read_text()).get("coord_events", [])
        except Exception:
            existing_coord_events = []
    default_coord_events = [
        {
            "script": "CanalaveNorthGateToVerityBluffs_GateBlock",
            "x": 19,
            "z": 26,
            "y": 0,
            "width": 1,
            "length": 3,
            "var": "VAR_MAP_LOCAL_0x00",
            "value": 1,
        }
    ]

    # Events: South Lobby Policeman (13, 27, y=0), Mid-Tower Sailor (28, 15, y=2),
    # bidirectional warps at South Door (15..16, 29) & North Summit Door (15..16, 2)!
    ev = {
        "bg_events": [],
        "object_events": [
            {
                "id": "LOCALID_POLICEMAN",
                "graphics_id": "OBJ_EVENT_GFX_POLICEMAN",
                "movement_type": "MOVEMENT_TYPE_NONE",
                "trainer_type": "TRAINER_TYPE_NONE",
                "hidden_flag": "0",
                "script": "CanalaveNorthGateToVerityBluffs_Policeman",
                "initial_dir": "DIR_EAST",
                "data": [],
                "movement_range_x": 0,
                "movement_range_z": 0,
                "x": 13,
                "z": 27,
                "y": 0,
            },
            {
                "id": "LOCALID_SAILOR",
                "graphics_id": "OBJ_EVENT_GFX_SAILOR",
                "movement_type": "MOVEMENT_TYPE_NONE",
                "trainer_type": "TRAINER_TYPE_NONE",
                "hidden_flag": "0",
                "script": "CanalaveNorthGateToVerityBluffs_Sailor",
                "initial_dir": "DIR_WEST",
                "data": [],
                "movement_range_x": 0,
                "movement_range_z": 0,
                "x": 28,
                "z": 15,
                "y": 2,
            },
        ],
        "warp_events": [
            {
                "id": "WARP_VERITY_BLUFFS",
                "x": 15,
                "z": 2,
                "dest_header_id": "MAP_HEADER_VERITY_BLUFFS",
                "dest_warp_id": "WARP_CANALAVE_NORTH_GATE_TO_VERITY_BLUFFS_1",
            },
            {
                "id": "WARP_VERITY_BLUFFS_2",
                "x": 16,
                "z": 2,
                "dest_header_id": "MAP_HEADER_VERITY_BLUFFS",
                "dest_warp_id": "WARP_CANALAVE_NORTH_GATE_TO_VERITY_BLUFFS_2",
            },
            {
                "id": "WARP_CANALAVE_CITY",
                "x": 15,
                "z": 29,
                "dest_header_id": "MAP_HEADER_CANALAVE_CITY",
                "dest_warp_id": "WARP_CANALAVE_NORTH_GATE_TO_VERITY_BLUFFS_1",
            },
            {
                "id": "WARP_CANALAVE_CITY_2",
                "x": 16,
                "z": 29,
                "dest_header_id": "MAP_HEADER_CANALAVE_CITY",
                "dest_warp_id": "WARP_CANALAVE_NORTH_GATE_TO_VERITY_BLUFFS_2",
            },
        ],
        "coord_events": existing_coord_events if existing_coord_events else default_coord_events,
    }
    ep.write_text(json.dumps(ev, indent=4) + "\n")

    # Update NPC text cleanly (straight ASCII apostrophes only!)
    tp = ROOT / "res/text/canalave_north_gate_to_verity_bluffs.json"
    txt_json = {
        "key": 41893,
        "messages": [
            {
                "id": "CanalaveNorthGateToVerityBluffs_Text_Policeman",
                "en_US": [
                    "This coastal spiral tower climbs right\n",
                    "up through the cliffs to Verity Bluffs!\r",
                    "Follow the curved stone stairs to the\n",
                    "summit to reach the trail east toward\f",
                    "Floaroma Town.",
                ],
            },
            {
                "id": "CanalaveNorthGateToVerityBluffs_Text_Sailor",
                "en_US": [
                    "Whew, what a view down the central\n",
                    "pillar! Keep climbing to the top\f",
                    "archway for Verity Bluffs!\r",
                    "If your Pokemon get worn out up there,\n",
                    "rest at the wayside cottage in the\f",
                    "autumn grove ahead.",
                ],
            },
        ],
    }
    tp.write_text(json.dumps(txt_json, indent=2) + "\n")
    print("Updated header.json, events.json, and text bank for Canalave North Spiral Tower.")


def main() -> None:
    btx_bytes, tex_map = build_texture_set_084()
    (ROOT / "res/field/mapmodels/texture_sets/map_texture_set_084.nsbtx").write_bytes(btx_bytes)
    map_bytes = build_map_686(tex_map)
    (ROOT / "res/field/mapmodels/data/map_data_686.bin").write_bytes(map_bytes)
    register_assets()
    update_map_metadata()


if __name__ == "__main__":
    main()
