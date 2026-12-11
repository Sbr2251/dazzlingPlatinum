#!/usr/bin/env python3
"""Build a 100% original, cohesive, Sinnoh-integrated Verity Bluffs (MAP_682..685)
connecting Canalave City North Pier (MAP_681) to Floaroma Town (MAP_032) using
ONLY real extracted Black 2 & Pokémon Iridium 3D modular tiles & intact prefabs
under ONE unified Gen 5 coastal palette (area_data_085 -> map_texture_set_083.nsbtx
+ 4x HD TexturePack/by_name/ overrides):

  - 3-band sculpted Gen 5 coastal cliffs (gake1_1 grass overhang bevel + gake01a + yamagake01 + vertex AO)
  - Organic Black 2 curving dirt/gravel trails (michi01a + michi01b blended grass edges + 54ochiba01 leaves)
  - 3-tier parallax Gen 5 tall grass (kusa_ec3 / kusa_ec2 / kusa_ec1)
  - Dense interlocking Gen 5 multi-plane tree canopies (ki03 emerald pine + 54ki02 autumn/gold + ground shadows)
  - Real intact carved hero prefabs (100% original geometry & original textures untouched):
      * East Iridia Stone Balustrade Bridge (carved from IR #799)
      * Gen 5 Coastal Healer Cottage (dock_house from IR a/0/4/0[508] + a/0/7/0 textures)
      * Red-Roofed Windmills (carved from IR #782)
      * Gen 5 Waterfalls + Splash Foam + Riffled Canyon River (taki_sakai_1, taki_shibu_1, kawa01a/b, kawa_fuchi.1)
      * Gen 5 Wooden Stairs (kaidan01a), Footbridge (hashi01a), Fences (saku01a), Bench (isu), Rocks (iwa01)

Usage:
  ~/.venvs/desmume/bin/python tools/mapcraft/build_verity_bluffs_gen5.py
"""
from __future__ import annotations

import json
import math
import struct
import sys
from collections import deque
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools" / "iridium"))
sys.path.insert(0, str(ROOT / "tools" / "lake_verity"))
sys.path.insert(0, str(ROOT / "tools" / "canalave"))

import mapdata  # noqa: E402
import nsbmd  # noqa: E402
import nsbtx  # noqa: E402
import port_textures as pt  # noqa: E402
from build_canalave import flat_plate, sloped_z_plate, merge_non_overlapping_bdhc  # noqa: E402
from compiler import sloped_x_plate  # noqa: E402

B2_ROM = "/Users/sreddy9/Documents/dazzlingPlatinum/ignoreRoms/black2.nds"
IR_ROM = "/tmp/pokemon_iridium.nds"

OUT_TEXSET = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_083.nsbtx"
OUT_BY_NAME = ROOT / "tools/texpack/demo/TexturePack/by_name"
OUT_MAPS_DIR = ROOT / "res/field/mapmodels/data"

TILE_WALKABLE = 0x0000
TILE_TALL_GRASS = 0x0002
TILE_WATER = 0x0015
TILE_BLOCKED = 0x8000


def index_narc_texs(narc_list: list[bytes]):
    by_name: dict[str, tuple[dict, list | None]] = {}
    by_pair: dict[tuple[str, str], tuple[dict, list]] = {}
    for raw in narc_list:
        if len(raw) < 16 or raw[:4] != b"BTX0":
            continue
        try:
            s = nsbtx.parse(raw)
        except Exception:
            continue
        pals = {p["name"]: p["colors"] for p in s["palettes"]}
        for idx, tx in enumerate(s["textures"]):
            tn = tx["name"]
            for pk, pcols in pals.items():
                if (tn, pk) not in by_pair:
                    by_pair[(tn, pk)] = (tx, pcols)
            if tn not in by_name:
                pn = nsbtx.guess_palette(tn, pals, pt.TEX_PAL_OVERRIDES)
                if not pn and len(s["palettes"]) == len(s["textures"]):
                    pn = s["palettes"][idx]["name"]
                if not pn and s["palettes"]:
                    pn = s["palettes"][0]["name"]
                by_name[tn] = (tx, pals.get(pn))
    return by_name, by_pair


class TextureBank:
    """Unified lossless texture bank for map_texture_set_083.nsbtx + TexturePack/by_name/."""
    def __init__(self):
        self.textures: list[dict] = []
        self.palettes: list[dict] = []
        self.tex_dims: dict[str, tuple[int, int]] = {}
        self.tex_pal: dict[str, str] = {}
        self._used_t: set[str] = set()
        self._used_p: set[str] = set()

    def add(self, name: str, tx: dict, pal_cols: list | None, export_hd: bool = True) -> str:
        name = name[:16]
        if name in self._used_t:
            return name
        tx_copy = dict(tx)
        tx_copy["name"] = name
        self.textures.append(tx_copy)
        self._used_t.add(name)
        self.tex_dims[name] = (tx["w"], tx["h"])

        pname = (name[:13] + "_pl") if len(name) > 13 else (name + "_pl")
        n = 1
        while pname in self._used_p:
            pname = f"{name[:12]}_{n}p"
            n += 1
        self._used_p.add(pname)
        self.palettes.append({"name": pname, "colors": list(pal_cols) if pal_cols else [(255, 255, 255)] * 16})
        self.tex_pal[name] = pname

        if export_hd:
            im = pt.decode_tex_pil(tx, pal_cols)
            im4 = im.resize((im.width * 4, im.height * 4), Image.Resampling.NEAREST)
            im4.save(OUT_BY_NAME / f"{name}.png")
        return name

    def add_from_nsbtx(self, src_nsbtx: dict, tn: str, pal_override: str | None = None):
        if tn in self._used_t:
            return tn
        tx = next((t for t in src_nsbtx["textures"] if t["name"] == tn), None)
        if tx is None:
            return None
        pal_objs = {p["name"]: p for p in src_nsbtx["palettes"]}
        pals = {p["name"]: p["colors"] for p in src_nsbtx["palettes"]}
        pn = pal_override or (f"{tn}_pl" if f"{tn}_pl" in pals else nsbtx.guess_palette(tn, pals, pt.TEX_PAL_OVERRIDES))
        if not pn and pals:
            pn = next(iter(pals.keys()))
        self.textures.append(dict(tx))
        self._used_t.add(tn)
        self.tex_dims[tn] = (tx["w"], tx["h"])
        if pn and pn in pal_objs:
            if pn not in self._used_p:
                p_copy = dict(pal_objs[pn])
                p_copy["colors"] = list(p_copy["colors"])
                self.palettes.append(p_copy)
                self._used_p.add(pn)
            self.tex_pal[tn] = pn
        return tn


class Gen5ChunkBuilder:
    """High-craftsmanship Gen 5 chunk builder supporting vertex-AO shading,
    beveled multi-band cliffs, 3-tier tall grass, dense overlapping canopy trees,
    and intact carved 3D prefabs."""
    def __init__(self, bank: TextureBank):
        self.bank = bank
        self.mat_defs: dict[str, dict] = {}
        self.submeshes: dict[str, dict] = {}

    def ensure_mat(
        self,
        tex_name: str,
        cull: str = "none",
        alpha: int = 31,
        lights: int = 1,
        repeat: tuple[bool, bool] = (True, True),
        flip: tuple[bool, bool] = (False, False),
        poly_id: int = 0,
        xlu_depth: bool = False,
        mat_key: str | None = None,
    ) -> str:
        mk = (mat_key or tex_name)[:16]
        if mk not in self.mat_defs:
            w, h = self.bank.tex_dims.get(tex_name, (32, 32))
            self.mat_defs[mk] = {
                "name": mk,
                "texture": tex_name[:16],
                "palette": self.bank.tex_pal.get(tex_name, tex_name)[:16],
                "size": [w, h],
                "polygon_attr": {
                    "lights": lights,
                    "cull": cull,
                    "alpha": alpha,
                    "polygon_id": poly_id,
                    "fog": True,
                    "translucent_depth": xlu_depth,
                },
                "tex_param": {
                    "repeat_s": repeat[0],
                    "repeat_t": repeat[1],
                    "flip_s": flip[0],
                    "flip_t": flip[1],
                },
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

    def quad(
        self,
        tex_name: str,
        p0, p1, p2, p3,
        uvs=None,
        colors=None,
        normal=(0.0, 1.0, 0.0),
        cull: str = "none",
        alpha: int = 31,
        lights: int = 1,
        poly_id: int = 0,
        xlu_depth: bool = False,
        mat_key: str | None = None,
    ):
        mk = self.ensure_mat(tex_name, cull=cull, alpha=alpha, lights=lights,
                             poly_id=poly_id, xlu_depth=xlu_depth, mat_key=mat_key)
        sm = self.submeshes[mk]
        if uvs is None:
            uvs = [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)]
        if colors is None:
            colors = [(255, 255, 255)] * 4
        base = len(sm["positions"])
        for p, uv, col in zip((p0, p1, p2, p3), uvs, colors):
            sm["positions"].append(p)
            sm["uvs"].append(uv)
            if sm["normals"] is not None:
                sm["normals"].append(normal)
            if sm["colors"] is not None:
                sm["colors"].append(col)
        sm["quads"].append((base, base + 1, base + 2, base + 3))

    def stamp_prefab(
        self,
        prefab: dict,
        dx: float,
        dy: float,
        dz: float,
        scale: float = 1.0,
        rot_y_deg: float = 0.0,
        tex_map: dict[str, str] | None = None,
    ):
        """Stamp an intact carved 3D prefab preserving 100% of its original UVs,
        vertex colors/normals, cull, alpha, and repeat/flip attributes."""
        rad = math.radians(rot_y_deg)
        ca, sa = math.cos(rad), math.sin(rad)
        for sm_src in prefab["meshes"]:
            mi = prefab["materials"][sm_src["material"]]
            orig_t = mi.get("texture") or sm_src["material"]
            tn = (tex_map or {}).get(orig_t, orig_t)
            if tn not in self.bank.tex_dims:
                continue
            pa = mi.get("polygon_attr", {})
            tp = mi.get("tex_param", {})
            lights = pa.get("lights", 1)
            mk = self.ensure_mat(
                tn,
                cull=pa.get("cull", "none"),
                alpha=pa.get("alpha", 31),
                lights=lights,
                repeat=(tp.get("repeat_s", True), tp.get("repeat_t", True)),
                flip=(tp.get("flip_s", False), tp.get("flip_t", False)),
                poly_id=pa.get("polygon_id", 0),
                xlu_depth=pa.get("translucent_depth", False),
                mat_key=f"p_{tn[:14]}",
            )
            dst = self.submeshes[mk]
            base = len(dst["positions"])
            src_cols = sm_src.get("colors")
            src_nrms = sm_src.get("normals")
            for i, (x, y, z) in enumerate(sm_src["positions"]):
                rx = (x * ca - z * sa) * scale + dx
                ry = y * scale + dy
                rz = (x * sa + z * ca) * scale + dz
                dst["positions"].append((rx, ry, rz))
                dst["uvs"].append(sm_src["uvs"][i])
                if dst["normals"] is not None:
                    if src_nrms and i < len(src_nrms) and src_nrms[i] is not None:
                        nx, ny, nz = src_nrms[i]
                        dst["normals"].append((nx * ca - nz * sa, ny, nx * sa + nz * ca))
                    else:
                        dst["normals"].append((0.0, 1.0, 0.0))
                if dst["colors"] is not None:
                    if src_cols and i < len(src_cols) and src_cols[i] is not None:
                        dst["colors"].append(src_cols[i])
                    else:
                        dst["colors"].append((255, 255, 255))
            for a, b, c in sm_src["tris"]:
                dst["tris"].append((base + a, base + b, base + c))
            for a, b, c, d in sm_src["quads"]:
                dst["quads"].append((base + a, base + b, base + c, base + d))

    def stamp_gen5_tree(self, lx: float, y: float, lz: float, style: str = "pine"):
        """Stamp an authentic 4-plane Black 2 Gen 5 tree with built-in cast ground shadow!
        Always uses centered symmetric ki03 trunk/canopy sheets (never asymmetric edge-sheets
        54ki02ax/ay whose trunks sit off-center) with Gen 5 seasonal vertex colors."""
        t_side, t_mid, t_top, t_sh = "g5_ki03ax", "g5_ki03bx", "g5_ki03dx", "g5_ki02c"
        if style == "autumn_red":
            c_top, c_mid, c_bot = (255, 178, 138), (242, 165, 130), (218, 168, 145)
        elif style == "autumn_gold":
            c_top, c_mid, c_bot = (255, 224, 138), (245, 212, 135), (222, 200, 152)
        else:
            c_top, c_mid, c_bot = (255, 255, 255), (248, 252, 245), (225, 228, 225)

        # 1. Ground shadow decal (grounds the tree richly into the grass!)
        self.quad(t_sh,
                  (lx - 1.05, y + 0.04, lz - 0.95), (lx - 1.05, y + 0.04, lz + 1.05),
                  (lx + 1.05, y + 0.04, lz + 1.05), (lx + 1.05, y + 0.04, lz - 0.95),
                  colors=[(215, 220, 225)] * 4, lights=0)
        # 2. Tilted front canopy/trunk sheet (authentic Gen 5 -50° billboard angle!)
        self.quad(t_side,
                  (lx - 1.05, y + 3.65, lz - 0.35), (lx - 1.05, y + 0.15, lz + 0.45),
                  (lx + 1.05, y + 0.15, lz + 0.45), (lx + 1.05, y + 3.65, lz - 0.35),
                  colors=[c_top, c_bot, c_bot, c_top], lights=0)
        # 3. Mid overlapping horizontal canopy layer
        self.quad(t_mid,
                  (lx - 1.05, y + 1.65, lz - 1.05), (lx - 1.05, y + 1.65, lz + 0.95),
                  (lx + 1.05, y + 1.65, lz + 0.95), (lx + 1.05, y + 1.65, lz - 1.05),
                  colors=[c_mid] * 4, lights=0)
        # 4. Upper lush sunlit crown layer
        self.quad(t_top,
                  (lx - 1.02, y + 3.05, lz - 1.02), (lx - 1.02, y + 3.05, lz + 0.98),
                  (lx + 1.02, y + 3.05, lz + 0.98), (lx + 1.02, y + 3.05, lz - 1.02),
                  colors=[c_top] * 4, lights=0)

    def stamp_boulder(self, lx: float, y: float, lz: float, rx: float = 0.85, ry: float = 0.90, rz: float = 0.78, water_foam: bool = True):
        """Smooth 12-sided wet slate-grey river boulder (`sp_wall_a` planar-mapped — ZERO radial zebra striping!) + soft circular foam ring."""
        n = 12
        y_mid = y + ry * 0.58
        y_top = y + ry
        r_top = 0.58
        c_bot = (122, 138, 155)   # dark wet waterline slate
        c_mid = (165, 180, 196)   # smooth cool wet river rock
        c_top = (210, 222, 232)   # sunlit grey stone dome
        # Sample organic interior rock texels (u in 0.05..0.38, rotated per boulder -> ZERO centered vertical seam!)
        ang_uv = lx * 0.9 + lz * 0.4
        ca_u, sa_u = math.cos(ang_uv), math.sin(ang_uv)
        def puv(px, pz):
            dx_u, dz_u = (px - lx) * 0.16, (pz - lz) * 0.16
            return (0.22 + dx_u * ca_u - dz_u * sa_u, 0.25 + dx_u * sa_u + dz_u * ca_u)
        for i in range(n):
            a0 = 2.0 * math.pi * i / n
            a1 = 2.0 * math.pi * (i + 1) / n
            s0 = 1.0 + 0.06 * math.sin(a0 * 3.0 + lx)
            s1 = 1.0 + 0.06 * math.sin(a1 * 3.0 + lx)
            bx0, bz0 = lx + rx * s0 * math.cos(a0), lz + rz * s0 * math.sin(a0)
            bx1, bz1 = lx + rx * s1 * math.cos(a1), lz + rz * s1 * math.sin(a1)
            tx0, tz0 = lx + rx * r_top * s0 * math.cos(a0), lz + rz * r_top * s0 * math.sin(a0)
            tx1, tz1 = lx + rx * r_top * s1 * math.cos(a1), lz + rz * r_top * s1 * math.sin(a1)
            self.quad("sp_wall_a",
                      (tx1, y_mid, tz1), (bx1, y - 0.15, bz1), (bx0, y - 0.15, bz0), (tx0, y_mid, tz0),
                      [puv(tx1, tz1), puv(bx1, bz1), puv(bx0, bz0), puv(tx0, tz0)],
                      colors=[c_mid, c_bot, c_bot, c_mid], lights=0)
            self.quad("sp_wall_a",
                      (lx, y_top, lz), (tx1, y_mid, tz1), (tx0, y_mid, tz0), (lx, y_top, lz),
                      [(0.5, 0.5), puv(tx1, tz1), puv(tx0, tz0), (0.5, 0.5)],
                      colors=[c_top, c_mid, c_mid, c_top], lights=0)
            if water_foam:
                fx0, fz0 = lx + rx * 1.30 * s0 * math.cos(a0), lz + rz * 1.30 * s0 * math.sin(a0)
                fx1, fz1 = lx + rx * 1.30 * s1 * math.cos(a1), lz + rz * 1.30 * s1 * math.sin(a1)
                self.quad("g5_taki_shibu",
                          (bx1, y + 0.07, bz1), (fx1, y + 0.07, fz1), (fx0, y + 0.07, fz0), (bx0, y + 0.07, bz0),
                          [(0, 0), (0, 0.65), (0.35, 0.65), (0.35, 0)], alpha=16, normal=(0, 1, 0))

    def stamp_stone_box(self, tex: str, x0: float, y0: float, z0: float, x1: float, y1: float, z1: float, u_rep: float = 1.0, v_rep: float = 1.0, col=(255, 255, 255)):
        """Watertight outward-wound carved stone block for bridge abutments, rails, balusters, and fascia."""
        self.quad(tex, (x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0),
                  [(0, 0), (0, v_rep), (u_rep, v_rep), (u_rep, 0)], colors=[col] * 4, lights=0)
        c_side = (int(col[0] * 0.86), int(col[1] * 0.86), int(col[2] * 0.88))
        self.quad(tex, (x0, y1, z1), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1),
                  [(0, 0), (0, v_rep), (u_rep, v_rep), (u_rep, 0)], colors=[c_side] * 4, lights=0)
        self.quad(tex, (x1, y1, z0), (x1, y0, z0), (x0, y0, z0), (x0, y1, z0),
                  [(0, 0), (0, v_rep), (u_rep, v_rep), (u_rep, 0)], colors=[c_side] * 4, lights=0)
        self.quad(tex, (x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1),
                  [(0, 0), (0, v_rep), (u_rep, v_rep), (u_rep, 0)], colors=[c_side] * 4, lights=0)
        self.quad(tex, (x1, y1, z1), (x1, y0, z1), (x1, y0, z0), (x1, y1, z0),
                  [(0, 0), (0, v_rep), (u_rep, v_rep), (u_rep, 0)], colors=[c_side] * 4, lights=0)

    def stamp_spiral_tower_summit(self, cx: float, cz: float, y_base: float = 5.0, r: float = 2.75, h: float = 2.55):
        """Sleek 16-sided Black 2 Blue-Stone Circular Spiral Tower Summit Turret on MAP_682!
        Pure circular silhouette with ZERO overhanging square porch corners sticking out behind the rim."""
        n = 16
        y1 = y_base + h
        roof_r = r + 0.16
        for i in range(n):
            a0 = 2.0 * math.pi * i / n
            a1 = 2.0 * math.pi * (i + 1) / n
            am = 0.5 * (a0 + a1)
            x0t, z0t = cx + r * math.cos(a0), cz + r * math.sin(a0)
            x1t, z1t = cx + r * math.cos(a1), cz + r * math.sin(a1)
            nrm_out = (math.cos(am), 0.0, math.sin(am))
            # Stop blue-stone wall 0.12 tiles below parapet cornice top -> ZERO teal 1px poke-through on bevel!
            self.quad("sp_wall_a",
                      (x1t, y1 - 0.12, z1t), (x1t, y_base - 0.15, z1t),
                      (x0t, y_base - 0.15, z0t), (x0t, y1 - 0.12, z0t),
                      [(0.0, 0.0), (0.0, 1.5), (0.6, 1.5), (0.6, 0.0)], normal=nrm_out)
            for ry0, ry1, rr in ((y_base, y_base + 0.28, r + 0.12), (y1 - 0.26, y1 + 0.06, roof_r)):
                rx0, rz0 = cx + rr * math.cos(a0), cz + rr * math.sin(a0)
                rx1, rz1 = cx + rr * math.cos(a1), cz + rr * math.sin(a1)
                self.quad("sp_yuka_c",
                          (rx1, ry1, rz1), (rx1, ry0, rz1), (rx0, ry0, rz0), (rx0, ry1, rz0),
                          [(0.0, 0.0), (0.0, 0.28), (0.6, 0.28), (0.6, 0.0)], normal=nrm_out)
                self.quad("sp_yuka_c",
                          (x1t, ry1, z1t), (rx1, ry1, rz1), (rx0, ry1, rz0), (x0t, ry1, z0t),
                          [(0.0, 0.0), (0.0, 0.22), (0.6, 0.22), (0.6, 0.0)], normal=(0.0, 1.0, 0.0))
            rx0_top, rz0_top = cx + roof_r * math.cos(a0), cz + roof_r * math.sin(a0)
            rx1_top, rz1_top = cx + roof_r * math.cos(a1), cz + roof_r * math.sin(a1)
            self.quad("sp_yuka_c",
                      (cx, y1, cz), (rx1_top, y1, rz1_top), (rx0_top, y1, rz0_top), (cx, y1, cz),
                      [(0.5, 0.5), (0.0, 0.0), (1.0, 0.0), (0.5, 0.5)], normal=(0.0, 1.0, 0.0))
            # Matching crenellated limestone battlements symmetrically phased around due north (270° = i 11..12 open doorway)!
            # Merlons at even offsets from north (i in {0, 2, 4, 6, 8, 10, 13, 15} -> symmetric pair flanking the north walkway!)
            if i in (0, 2, 4, 6, 8, 10, 13, 15):
                r_in, r_out = r - 0.10, roof_r
                y_b, y_t = y1 + 0.02, y1 + 0.36
                ma0, ma1 = a0 + 0.04, a1 - 0.04
                o0 = (cx + r_out * math.cos(ma0), cz + r_out * math.sin(ma0))
                o1 = (cx + r_out * math.cos(ma1), cz + r_out * math.sin(ma1))
                n0 = (cx + r_in * math.cos(ma0), cz + r_in * math.sin(ma0))
                n1 = (cx + r_in * math.cos(ma1), cz + r_in * math.sin(ma1))
                self.quad("sp_yuka_c", (o1[0], y_t, o1[1]), (o1[0], y_b, o1[1]), (o0[0], y_b, o0[1]), (o0[0], y_t, o0[1]),
                          [(0, 0), (0, 0.35), (0.5, 0.35), (0.5, 0)], normal=nrm_out)
                self.quad("sp_yuka_c", (n0[0], y_t, n0[1]), (n0[0], y_b, n0[1]), (n1[0], y_b, n1[1]), (n1[0], y_t, n1[1]),
                          [(0, 0), (0, 0.35), (0.5, 0.35), (0.5, 0)], normal=(-nrm_out[0], 0.0, -nrm_out[2]))
                self.quad("sp_yuka_c", (n1[0], y_t, n1[1]), (o1[0], y_t, o1[1]), (o0[0], y_t, o0[1]), (n0[0], y_t, n0[1]),
                          [(0, 0), (0, 0.3), (0.5, 0.3), (0.5, 0)], normal=(0.0, 1.0, 0.0))
        # Prominent visible carved limestone Summit Tower Landing Apron & stepped stone curb extending clearly
        # NORTH of the turret's perspective roof projection (z=19.85..23.0) so the sandy path steps cleanly onto stone!
        self.stamp_stone_box("sp_yuka_c", cx - 1.48, y_base, 19.85, cx + 1.48, y_base + 0.10, cz - r + 0.35, u_rep=1.4, v_rep=1.4, col=(240, 236, 228))
        # Flanking carved stone entry curb piers framing the north walkway approach (z=19.85..20.55)
        self.stamp_stone_box("sp_wall_a", cx - 1.62, y_base, 19.85, cx - 1.24, y_base + 0.42, 20.55, u_rep=0.4, v_rep=0.4, col=(218, 226, 234))
        self.stamp_stone_box("sp_wall_a", cx + 1.24, y_base, 19.85, cx + 1.62, y_base + 0.42, 20.55, u_rep=0.4, v_rep=0.4, col=(218, 226, 234))
        self.stamp_stone_box("sp_yuka_c", cx - 1.66, y_base + 0.42, 19.82, cx - 1.20, y_base + 0.54, 20.58, u_rep=0.4, v_rep=0.25, col=(248, 245, 238))
        self.stamp_stone_box("sp_yuka_c", cx + 1.20, y_base + 0.42, 19.82, cx + 1.66, y_base + 0.54, 20.58, u_rep=0.4, v_rep=0.25, col=(248, 245, 238))

    def stamp_gorge_stone_bridge(self, x0: float, x1: float, z0: float, z1: float, y: float):
        """Single continuous watertight carved limestone gorge bridge using seamless Black 2 masonry (`sp_yuka_c` & `sp_wall_a`)!
        Wall-to-wall span, continuous solid north/south carved stone balustrades, EXACTLY 4 grounded corner abutment pillars
        (ZERO center stubs, ZERO gaps, ZERO overhanging rail bars, ZERO corner shards, ZERO warped deck stripes!)."""
        span = x1 - x0
        # 1. Single continuous carved limestone paving deck (flush with both bank dirt paths at y=5.02)
        self.quad("sp_yuka_c", (x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0),
                  [(0, 0), (0, 2.0), (span * 0.5, 2.0), (span * 0.5, 0)],
                  colors=[(242, 238, 230)] * 4, lights=0)
        # 2. Solid continuous dressed stone side fascia beams descending cleanly below deck (y-0.55..y)
        self.stamp_stone_box("sp_wall_a", x0, y - 0.55, z0 - 0.14, x1, y, z0 + 0.24, u_rep=span * 0.45, v_rep=0.5, col=(218, 224, 230))
        self.stamp_stone_box("sp_wall_a", x0, y - 0.55, z1 - 0.24, x1, y, z1 + 0.14, u_rep=span * 0.45, v_rep=0.5, col=(218, 224, 230))
        # 3. Continuous solid carved stone balustrades along north & south edges (ZERO gaps or broken bars!)
        for zr in (z0 + 0.05, z1 - 0.05):
            # Continuous solid carved stone parapet wall (y..y+0.78)
            self.stamp_stone_box("sp_wall_a", x0 + 0.2, y, zr - 0.16, x1 - 0.2, y + 0.78, zr + 0.16, u_rep=span * 0.5, v_rep=0.55, col=(226, 230, 236))
            # Continuous warm limestone top coping rail (y+0.78..y+0.98)
            self.stamp_stone_box("sp_yuka_c", x0 + 0.15, y + 0.78, zr - 0.22, x1 - 0.15, y + 0.98, zr + 0.22, u_rep=span * 0.5, v_rep=0.25, col=(248, 245, 238))
            # EXACTLY 4 Grounded Bank Corner Abutment Pillars (west & east ends ONLY — ZERO center stubs!)
            for px in (x0 + 0.22, x1 - 0.22):
                pw = 0.36
                self.stamp_stone_box("sp_wall_a", px - pw, y - 0.55, zr - pw, px + pw, y + 1.12, zr + pw, u_rep=0.5, v_rep=0.9, col=(220, 226, 234))
                self.stamp_stone_box("sp_yuka_c", px - pw - 0.06, y + 1.12, zr - pw - 0.06, px + pw + 0.06, y + 1.26, zr + pw + 0.06, u_rep=0.5, v_rep=0.25, col=(250, 248, 242))

    def stamp_tall_grass(self, lx: int, y: float, lz: int):
        """Authentic 3-tier parallax Black 2 tall grass (kusa_ec3 / kusa_ec2 / kusa_ec1)."""
        for tex, dy, shade in (
            ("g5_kusa_ec3", 0.12, (220, 232, 220)),
            ("g5_kusa_ec2", 0.36, (240, 248, 240)),
            ("g5_kusa_ec1", 0.52, (255, 255, 255)),
        ):
            self.quad(tex,
                      (lx, y + dy, lz), (lx, y + dy, lz + 1.0),
                      (lx + 1.0, y + dy, lz + 1.0), (lx + 1.0, y + dy, lz),
                      colors=[shade] * 4)

    def build_bmd(self, model_name: str) -> bytes:
        # In Platinum nsbmd.mesh_to_model, world_Y = h + 1.0 (e.g. Floaroma BDHC=5.0 has h=4.0 -> world_Y=5.0,
        # Canalave sea world_Y=0.50 has h=-0.5). Shift ALL authored world elevations uniformly by -1.0!
        out_meshes = []
        for sm in self.submeshes.values():
            if not (sm["tris"] or sm["quads"]):
                continue
            sm_copy = dict(sm)
            sm_copy["positions"] = [(x, y - 1.0, z) for (x, y, z) in sm["positions"]]
            out_meshes.append(sm_copy)
        mesh = {
            "materials": list(self.mat_defs.values()),
            "meshes": out_meshes,
        }
        max_world = 16.0 * nsbmd.TILE
        for sm in mesh["meshes"]:
            for x, y, z in sm["positions"]:
                max_world = max(
                    max_world,
                    abs((x - 16.0) * nsbmd.TILE),
                    abs(nsbmd.GROUND_Y + y * nsbmd.TILE),
                    abs((z - 16.0) * nsbmd.TILE),
                )
        ps = 64.0
        while max_world / ps > 7.4:
            ps *= 2.0
        pos_scale = int(ps * nsbmd.FX)
        textures_meta = {tn: {"size": [w, h]} for tn, (w, h) in self.bank.tex_dims.items()}
        mdl = nsbmd.mesh_to_model(mesh, (0, 0), name=model_name[:16], textures=textures_meta, pos_scale=pos_scale)
        return nsbmd.build_bmd([mdl])


def carve_prefab(raw_bmd_container: bytes, mat_filter, bbox_filter=None, origin=(0.0, 0.0, 0.0), scale=1.0) -> dict:
    """Carve an intact 3D prefab directly from a real ROM BMD0, preserving 100% of UVs,
    vertex colors, normals, and material flags, recentered cleanly around origin."""
    bo = raw_bmd_container.find(b"BMD0")
    mdl = nsbmd.parse_bmd(raw_bmd_container[bo:])["models"][0]
    mesh = nsbmd.model_to_mesh(mdl)
    mat_by = {m["name"]: dict(m) for m in mesh["materials"]}
    ox, oy, oz = origin
    out_meshes = []
    out_mats = {}
    for sm in mesh["meshes"]:
        mi = mat_by[sm["material"]]
        tn = mi.get("texture") or sm["material"]
        if not mat_filter(sm["material"], tn):
            continue
        pos = [((p[0] - ox) * scale, (p[1] - oy) * scale, (p[2] - oz) * scale) for p in sm["positions"]]
        tris = []
        for a, b, c in sm["tris"]:
            if bbox_filter and not bbox_filter([sm["positions"][i] for i in (a, b, c)]):
                continue
            tris.append((a, b, c))
        quads = []
        for a, b, c, d in sm["quads"]:
            if bbox_filter and not bbox_filter([sm["positions"][i] for i in (a, b, c, d)]):
                continue
            quads.append((a, b, c, d))
        if not tris and not quads:
            continue
        out_mats[sm["material"]] = mi
        out_meshes.append({
            "material": sm["material"],
            "positions": pos,
            "uvs": list(sm["uvs"]),
            "normals": list(sm["normals"]) if sm.get("normals") else None,
            "colors": list(sm["colors"]) if sm.get("colors") else None,
            "tris": tris,
            "quads": quads,
        })
    return {"materials": out_mats, "meshes": out_meshes}


def pack_perms(perm: list[list[int]]) -> bytes:
    buf = bytearray(2048)
    for z in range(32):
        for x in range(32):
            struct.pack_into("<H", buf, (z * 32 + x) * 2, perm[z][x])
    return bytes(buf)


def build_bdhc_from_grid(tile_heights: list[list[float | None]], slopes: list) -> bytes:
    quant = [[(round(h * 4.0) / 4.0) if h is not None else None for h in row] for row in tile_heights]
    plates = merge_non_overlapping_bdhc(quant, slopes)
    return mapdata.write_bdhc(mapdata.build_bdhc(plates))


def main() -> None:
    print("Loading Black 2 & Pokémon Iridium ROMs for modular Gen 5 asset extraction...")
    b2_maps = pt.unpack_narc(pt.read_nds_file(B2_ROM, "a/0/0/8"))
    b2_texs = pt.unpack_narc(pt.read_nds_file(B2_ROM, "a/0/1/4"))
    ir_maps = pt.unpack_narc(pt.read_nds_file(IR_ROM, "a/0/6/5"))
    ir_texs = pt.unpack_narc(pt.read_nds_file(IR_ROM, "a/0/4/4"))
    ir_props = pt.unpack_narc(pt.read_nds_file(IR_ROM, "a/0/4/0"))
    ir_ptexs = pt.unpack_narc(pt.read_nds_file(IR_ROM, "a/0/7/0"))

    b2_by_name, b2_by_pair = index_narc_texs(b2_texs)
    ir_by_name, ir_by_pair = index_narc_texs(ir_texs)
    irp_by_name, irp_by_pair = index_narc_texs(ir_ptexs)

    OUT_BY_NAME.mkdir(parents=True, exist_ok=True)
    bank = TextureBank()

    def reg_b2(orig: str, dst: str | None = None) -> str:
        tx, pals = b2_by_name[orig]
        return bank.add(dst or f"g5_{orig}"[:16], tx, pals)

    def reg_ir(orig: str, dst: str | None = None) -> str:
        tx, pals = ir_by_name[orig]
        return bank.add(dst or f"g5_{orig}"[:16], tx, pals)

    def reg_irp(orig: str, dst: str | None = None) -> str:
        tx, pals = irp_by_name[orig]
        return bank.add(dst or f"g5_{orig}"[:16], tx, pals)

    # --- Register ONE cohesive Gen 5 Sinnoh Coastal Texture Palette ---
    # Terrain & roads (Black 2 Route 20 / Undella cohesive green + sandy-gravel + autumn!)
    reg_b2("grass01ax", "g5_grass01ax")
    reg_b2("ue_grass00", "g5_ue_grass00")
    reg_b2("michi01a", "g5_michi01a")
    reg_b2("michi01b", "g5_michi01b")
    reg_b2("michi_hage", "g5_michi_hage")
    reg_b2("54ochiba01", "g5_54ochiba01")
    reg_b2("54ochiba01b", "g5_54ochiba01b")
    reg_b2("hana01.1", "g5_hana01")
    # 3-band sculpted coastal cliffs (Black 2 cohesive green overhang + weathered rock + dark strata!)
    reg_b2("gake1_1", "g5_gake1_1")
    reg_b2("gake01a", "g5_gake01a")
    reg_b2("yamagake01", "g5_yamagake01")
    # Ocean, surf foam, river, riffles & waterfalls (Black 2 / Iridium!)
    reg_b2("sea_mizu1", "g5_sea_mizu1")
    reg_b2("sea_zanami", "g5_sea_zanami")
    reg_b2("kawa_soko", "g5_kawa_soko")
    reg_b2("kawa_fuchi.1", "g5_kawa_fuchi")
    reg_b2("kawa_nose.1", "g5_kawa_nose")
    reg_ir("kawa01a", "g5_kawa01a")
    reg_ir("taki_sakai_1", "g5_taki_sakai")
    reg_ir("taki_shibu_1", "g5_taki_shibu")
    # 3-tier parallax tall grass (Black 2!)
    reg_b2("kusa_ec1", "g5_kusa_ec1")
    reg_b2("kusa_ec2", "g5_kusa_ec2")
    reg_b2("kusa_ec3", "g5_kusa_ec3")
    # Dense Gen 5 multi-plane trees (emerald pine + autumn red + autumn gold + cast ground shadow!)
    reg_b2("ki03ax", "g5_ki03ax")
    reg_b2("ki03bx", "g5_ki03bx")
    reg_b2("ki03dx", "g5_ki03dx")
    reg_b2("ki02c", "g5_ki02c")
    reg_b2("54ki02ay", "g5_54ki02ay")
    reg_b2("54ki02by", "g5_54ki02by")
    reg_b2("54ki02dy", "g5_54ki02dy")
    reg_b2("54ki02ax", "g5_54ki02ax")
    reg_b2("54ki02bx", "g5_54ki02bx")
    reg_b2("54ki02dx", "g5_54ki02dx")
    # Stairs, footbridge, fences, boulders
    reg_b2("kaidan01a", "g5_kaidan01a")
    reg_b2("hashi01a", "g5_hashi01a")
    reg_b2("saku01a", "g5_saku01a")
    reg_b2("iwa01", "g5_iwa01")
    reg_ir("saku2", "g5_saku2")
    reg_ir("saku2 kage", "g5_saku2_kage")
    reg_ir("isu", "g5_isu")
    reg_ir("h_kage", "g5_h_kage")

    # --- Carve & Register Real Intact Hero Prefabs (100% Original Geometry & Original Textures!) ---
    # 1. East Iridia Stone Balustrade Bridge from IR #799 (centered X=12.5, Y=15.0 -> 0.0, Z=18.2 -> 0.0)
    # Exclude center under-arch pier `out9_hashi1_3` (which clipped through mid-bridge!) and trim cleanly at
    # bank abutments (2.5 <= X <= 22.5 -> 20 tiles * 0.82 = 16.4 tiles covering the 14-tile gorge wall-to-wall
    # into BOTH dirt paths with balustrades ending cleanly at bank pillars, ZERO dangling rails over grass/flowers!).
    BRIDGE_MATS = {"out9_hashi1", "out9_hashi1_4", "out9_hashi2", "out09_hasi", "hashi02a"}
    bridge_prefab = carve_prefab(
        ir_maps[799],
        mat_filter=lambda m, t: m in BRIDGE_MATS or t in BRIDGE_MATS,
        bbox_filter=lambda pts: all(2.5 <= p[0] <= 22.5 for p in pts),
        origin=(12.5, 15.0, 18.25),
        scale=1.0,
    )
    bridge_tex_map = {}
    for mi in bridge_prefab["materials"].values():
        ot = mi.get("texture")
        if ot and ot in ir_by_name:
            bridge_tex_map[ot] = reg_ir(ot, f"br_{ot}"[:16])

    # 2. Red-Roofed Windmill from IR #782 (East windmill X=[27.4..30.7], Z=[15.0..17.8], base Y=-0.8)
    windmill_prefab = carve_prefab(
        ir_maps[782],
        mat_filter=lambda m, t: "farm01" in m.lower() or "farm01" in t.lower(),
        bbox_filter=lambda pts: all(p[0] >= 24.0 for p in pts),
        origin=(29.0, -0.8, 16.4),
        scale=1.0,
    )
    windmill_tex_map = {}
    for mi in windmill_prefab["materials"].values():
        ot = mi.get("texture")
        op = mi.get("palette") or ot
        if ot and (ot, op) in ir_by_pair:
            tx, pals = ir_by_pair[(ot, op)]
            windmill_tex_map[ot] = bank.add(f"wm_{ot}"[:16], tx, pals)
        elif ot and ot in ir_by_name:
            windmill_tex_map[ot] = reg_ir(ot, f"wm_{ot}"[:16])

    # 3. Real Gen 5 Coastal Healer Cottage (dock_house = IR a/0/4/0[508] with ALL 4 original textures!)
    cottage_prefab = carve_prefab(
        ir_props[508],
        mat_filter=lambda m, t: True,
        origin=(16.0, 0.0, 16.0),
        scale=1.0,
    )
    cottage_tex_map = {}
    for mi in cottage_prefab["materials"].values():
        ot = mi.get("texture")
        if ot and ot in irp_by_name:
            cottage_tex_map[ot] = reg_irp(ot, f"ct_{ot}"[:16])
        elif ot and ot in ir_by_name:
            cottage_tex_map[ot] = reg_ir(ot, f"ct_{ot}"[:16])

    # 4. Real Gen 5 Wooden Bench (isu from IR #782), Wooden Fence Post Segment (saku from IR #782), & Coastal Boulder (iwa01 from B2 #302)
    bench_prefab = carve_prefab(
        ir_maps[782],
        mat_filter=lambda m, t: m == "isu" or t == "isu",
        origin=(26.45, -1.9, 22.1),
        scale=1.0,
    )
    fence_prefab = carve_prefab(
        ir_maps[782],
        mat_filter=lambda m, t: m == "saku2" or t == "saku2",
        bbox_filter=lambda pts: all(14.0 <= p[0] <= 18.0 and 12.5 <= p[2] <= 14.2 for p in pts),
        origin=(16.0, -1.9, 13.3),
        scale=1.0,
    )
    boulder_prefab = carve_prefab(
        b2_maps[302],
        mat_filter=lambda m, t: m == "iwa01" or t == "iwa01",
        bbox_filter=lambda pts: all(p[0] <= 12.0 and p[2] >= 19.0 for p in pts),
        origin=(8.5, 0.15, 21.0),
        scale=1.0,
    )

    # --- Add Sinnoh border textures + Canalave pier & crisp waterfall (006) + Floaroma grass & flowers (008, exact palette match!) ---
    src06 = nsbtx.parse((ROOT / "res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx").read_bytes())
    for tn in ("sea", "taki", "tree01", "conttree_b", "conttree_t", "r202_timber", "r202_cobble"):
        bank.add_from_nsbtx(src06, tn)
    src08 = nsbtx.parse((ROOT / "res/field/mapmodels/texture_sets/map_texture_set_008.nsbtx").read_bytes())
    # Copy EVERY Floaroma Town (MAP_032) texture & exact palette (with pltt4/flag preserved!) from set 008
    # so walking seamlessly from Verity Bluffs into Floaroma Town renders Floaroma 100% identically to vanilla!
    flo_tex_pairs = [
        ("ngrass", "grass"), ("fenter", "fenter"), ("hage", "hage"), ("imped", "imped"),
        ("nsand", "sandset"), ("nsandp", "nsandp"), ("plant2", "plant2"), ("t03_gate", "t03_gate_pl"),
        ("tshadow", "tshadow"), ("tree01", "tree01"), ("conttree_b", "conttree"), ("conttree_t", "conttree"),
        ("t3_fl_g", "t3_fl_g_pl"),
        ("t3_fl_y.1", "t3_fl_y.1_pl"),
        ("t3_fl_b.1", "t3_fl_b.1_pl"),
        ("t3_fl_p.1", "t3_fl_p.1_pl"),
        ("t3_fl_r.1", "t3_fl_r.1_pl"),
    ]
    src08_names = {t["name"] for t in src08["textures"]}
    for tn, pn in flo_tex_pairs:
        if tn in src08_names:
            bank.add_from_nsbtx(src08, tn, pal_override=pn)
    # Seamless Black 2 carved limestone paving & wet slate-grey stone masonry from set 084 for gorge bridge & boulders!
    src84 = nsbtx.parse((ROOT / "res/field/mapmodels/texture_sets/map_texture_set_084.nsbtx").read_bytes())
    for tn in ("sp_yuka_c", "sp_wall_a"):
        bank.add_from_nsbtx(src84, tn)

    # =========================================================================
    # DESIGN ORIGINAL 128x32 UNIFIED VERITY BLUFFS WORLD GRID (x=0..127 -> world 32..159, z=0..31 -> world 640..671)
    # =========================================================================
    W, H = 128, 32
    elev = [[0.5] * W for _ in range(H)]      # 0.5 -> h=-0.5 -> world_Y=0.50 flush with Canalave/MAP_174 sea!; 5.0 -> world_Y=5.00 flush with Floaroma!
    surf = [["sea"] * W for _ in range(H)]    # sea, river, grass, road, leaf, pier_wood, pier_curb
    tgrass = [[False] * W for _ in range(H)]
    flower = [[None] * W for _ in range(H)]   # None, "g5_hana01", "t3_fl_y", "t3_fl_b", "t3_fl_p"
    solid = [[True] * W for _ in range(H)]

    def rect(x0, z0, x1, z1, e=None, s=None, tg=None, fl=None, sol=None):
        for z in range(max(0, z0), min(H, z1)):
            for x in range(max(0, x0), min(W, x1)):
                if e is not None: elev[z][x] = e
                if s is not None: surf[z][x] = s
                if tg is not None: tgrass[z][x] = tg
                if fl is not None: flower[z][x] = fl
                if sol is not None: solid[z][x] = sol

    # -------------------------------------------------------------------------
    # ZONE 1 (x=0..31 -> MAP_682): Verity Bluffs South Gatehouse & Coastal Overlook
    # -------------------------------------------------------------------------
    # Clean uniform sunlit coastal bluff plateau (x=5..32, z=5..21, elev=5.0) —
    # EXACT same south cliff rim z=21 on BOTH west and east sides of the South Gatehouse!
    # Clean SW cliff corner at (5, 21) (no stray lower ledge wedge!).
    rect(5, 5, 32, 21, e=5.0, s="grass", sol=False)
    # Narrow Spiral Tower Headland Bridge (x=13..16 -> 3 tiles tucked 100% INSIDE the 5.5-tile circular turret width
    # X=[11.75..17.25]!) so the brown south coastal cliff & shaded turf rim meet BOTH curved turret shoulders cleanly
    # with ZERO grass or sand strip bleeding down over the cliff face!
    rect(13, 21, 16, 32, e=5.0, s="grass", sol=True)
    rect(16, 27, 32, 32, e=5.0, s="grass", sol=True)
    rect(13, 18, 16, 23, e=5.0, s="road", sol=False)   # sandy trail leading straight out of the Spiral Tower north doorway!
    # North evergreen framing ridge (z=0..5, elev=5.0, blocked by dense pine canopy wall)
    rect(5, 0, 32, 5, e=5.0, s="grass", sol=True)
    # Scenic Ocean Overlook Balcony (x=8..13, z=15..19 road apron on the aligned western plateau)
    rect(8, 15, 13, 19, e=5.0, s="road", sol=False)
    # Organic curving Gen 5 sandy-gravel trail: Gatehouse trailhead -> west overlook & east to bridge
    rect(13, 14, 28, 17, e=5.0, s="road", sol=False)
    rect(24, 15, 32, 19, e=5.0, s="road", sol=False)
    # 3-tier parallax tall grass pocket & wildflower clusters
    rect(14, 8, 22, 12, e=5.0, s="grass", tg=True, sol=False)
    rect(8, 9, 13, 12, e=5.0, s="grass", fl="g5_hana01", sol=False)
    rect(20, 17, 24, 19, e=5.0, s="grass", fl="g5_hana01", sol=False)

    # -------------------------------------------------------------------------
    # ZONE 2 (x=32..63 -> MAP_683): Verity Twin-Waterfall Gorge & East Iridia Stone Bridge
    # -------------------------------------------------------------------------
    # West coastal bluff headland (x=32..41, z=5..22, elev=5.0) & East bluff headland (x=55..64, z=5..22, elev=5.0)
    rect(32, 0, 41, 22, e=5.0, s="grass", sol=False)
    rect(55, 0, 64, 22, e=5.0, s="grass", sol=False)
    rect(32, 0, 41, 5, e=5.0, s="grass", sol=True)
    rect(55, 0, 64, 5, e=5.0, s="grass", sol=True)
    # High terraced north waterfall ridge behind the gorge (x=41..55, z=0..7, elev=6.8 — crest visible right in frame!)
    rect(41, 0, 55, 7, e=6.8, s="grass", sol=True)
    # Deep turquoise coastal canyon river (x=41..55, z=7..32, elev=0.5 matching ocean world_Y=0.50 seamlessly!)
    rect(41, 7, 55, 32, e=0.5, s="river", sol=True)
    # Approach trails meeting East Iridia Stone Bridge (z=15..19, elev=5.0!)
    rect(32, 15, 41, 19, e=5.0, s="road", sol=False)
    rect(55, 15, 64, 19, e=5.0, s="road", sol=False)
    # Tall grass & flowers flanking the gorge overlook
    rect(34, 8, 39, 12, e=5.0, s="grass", tg=True, sol=False)
    rect(57, 8, 62, 12, e=5.0, s="grass", tg=True, sol=False)
    rect(34, 19, 39, 21, e=5.0, s="grass", fl="g5_hana01", sol=False)
    rect(57, 19, 62, 21, e=5.0, s="grass", fl="g5_hana01", sol=False)
    # Walkable stone bridge deck across the gorge (x=36..60, z=15..19, elev=5.0 — visual bridge stamped from IR #799!)
    rect(41, 15, 55, 19, sol=False)

    # -------------------------------------------------------------------------
    # ZONE 3 (x=64..95 -> MAP_684): Autumn-Blossom Bluff & Coastal Healer Cottage
    # -------------------------------------------------------------------------
    rect(64, 0, 96, 23, e=5.0, s="grass", sol=False)
    rect(64, 0, 96, 5, e=5.0, s="grass", sol=True)
    # Gentle coastal brook running N->S at x=87..89 (elev=4.2 water bed, crossed by real B2 wooden footbridge!)
    rect(87, 5, 90, 24, e=4.2, s="river", sol=True)
    # Curving autumn-leaf trail: west bridge (64..74, 15..18) curves gently north past Healer Cottage (74..86, 12..16) -> wooden brook bridge (86..91, 13..16) -> east!
    rect(64, 15, 75, 18, e=5.0, s="road", sol=False)
    rect(72, 13, 86, 16, e=5.0, s="road", sol=False)
    rect(77, 11, 82, 14, e=5.0, s="road", sol=False)  # cottage front garden court
    rect(86, 13, 96, 16, e=5.0, s="road", sol=False)  # crosses brook via wooden footbridge
    # Scatter warm fallen orange autumn leaves along the grove
    rect(66, 7, 74, 13, e=5.0, s="leaf", sol=False)
    rect(74, 17, 84, 21, e=5.0, s="leaf", sol=False)
    # 3-tier tall grass trainer loop south of the main trail
    rect(67, 18, 74, 21, e=5.0, s="grass", tg=True, sol=False)
    rect(79, 17, 85, 21, e=5.0, s="grass", tg=True, sol=False)
    rect(91, 8, 95, 11, e=5.0, s="grass", fl="g5_hana01", sol=False)

    # -------------------------------------------------------------------------
    # ZONE 4 (x=96..127 -> MAP_685): Windmill Ridge & Floaroma Route Gatehouse
    # -------------------------------------------------------------------------
    # Keep ALL of MAP_685 west of the East Route Gatehouse (x=96..126) in uniform sunlit Verity Bluffs grass
    # AND continue the south coastal cliff (z=24) cleanly across the full width -> ZERO mid-route biome seam or sheared cliff!
    rect(96, 0, 128, 24, e=5.0, s="grass", sol=False)
    rect(96, 0, 128, 5, e=5.0, s="grass", sol=True)  # flush with row 19 MAP_173 (alt=10 -> y=5.0)!
    # Only the hidden eastern strip under/east of prop_model_040 (x=125..128) transitions to Floaroma ngrass!
    rect(125, 0, 128, 32, e=5.0, s="flo_grass", sol=True)
    # Scenic decorative north windmill terrace (x=100..117, z=6..11, elev=6.0 -> puts BOTH red windmills front & center!)
    rect(100, 6, 117, 11, e=6.0, s="grass", sol=True)
    # Smooth, continuous sandy trail from brook (96..118, 13..16) curving seamlessly into the East Route Gatehouse doorway (120, 18..19)!
    rect(96, 13, 118, 16, e=5.0, s="road", sol=False)
    rect(114, 13, 118, 20, e=5.0, s="road", sol=False)
    rect(114, 17, 121, 20, e=5.0, s="road", sol=False)
    # East Route Gatehouse (prop_model_040 centered at lx=28 -> gx=124, lz=19; spans world x=152..160 so east exit x=160 is 100% OUTSIDE wall!)
    rect(121, 16, 128, 22, e=5.0, s="grass", sol=True)
    rect(125, 16, 128, 22, e=5.0, s="flo_grass", sol=True)
    rect(120, 18, 121, 20, e=5.0, s="road", sol=False)   # West doorway threshold tiles (lx=24 -> world x=152, lz=18..19 -> 0x006C!)
    rect(123, 0, 128, 16, e=5.0, s="grass", sol=True)
    rect(123, 22, 128, 24, e=5.0, s="grass", sol=True)
    rect(125, 0, 128, 16, e=5.0, s="flo_grass", sol=True)
    rect(125, 22, 128, 32, e=5.0, s="flo_grass", sol=True)
    # Tall grass meadow + wildflowers; keep x=120..128 clean Floaroma ngrass (NO conflicting flat flower tiles under trees!)
    rect(98, 17, 105, 21, e=5.0, s="grass", tg=True, sol=False)
    rect(107, 17, 113, 20, e=5.0, s="grass", fl="g5_hana01", sol=False)

    # Mark water/south edge tiles non-walkable cleanly
    for z in range(H):
        for x in range(W):
            if surf[z][x] in ("sea", "river") and not (41 <= x < 55 and 15 <= z < 19) and not (87 <= x < 90 and 13 <= z < 16):
                solid[z][x] = True

    # No stairs needed — player enters Verity Bluffs cleanly at y=5.0 via South Gatehouse!
    ramps = []
    ramp_cells = set()
    for rp in ramps:
        for rz in range(rp["z"], rp["z"] + rp["h"]):
            for rx in range(rp["x"], rp["x"] + rp["w"]):
                ramp_cells.add((rx, rz))
                solid[rz][rx] = False

    # Dense interlocking Gen 5 tree placements (global coords (gx, gz, style))
    trees = []
    def add_tree_row(x0, x1, z, style="pine", step=2.0):
        x = float(x0)
        while x <= x1:
            trees.append((x, float(z), style))
            x += step

    # Continuous interlocking north forest canopy wall across ALL 4 chunks!
    # Keep Zone 2 trees strictly >= 3.5 tiles clear of the x=41 & x=55 sheer waterfall cliff walls -> ZERO half-sliced trees!
    add_tree_row(5, 37.5, 2.5, "pine", 2.2)
    add_tree_row(6, 36.0, 4.3, "pine", 2.4)
    add_tree_row(43, 53, 2.2, "pine", 2.2)
    add_tree_row(44, 52, 4.2, "autumn_gold", 2.5)
    add_tree_row(58.5, 63, 2.5, "pine", 2.2)
    add_tree_row(60.0, 63, 4.3, "pine", 2.4)
    # Zone 3 warm autumn/pine blended north wall (leaving cottage clearing x=75..84 open!)
    add_tree_row(65, 74, 2.5, "autumn_red", 2.2)
    add_tree_row(66, 73, 4.5, "autumn_gold", 2.4)
    add_tree_row(75, 84, 2.0, "pine", 2.3)
    add_tree_row(85, 95, 2.5, "autumn_gold", 2.2)
    add_tree_row(86, 95, 4.5, "pine", 2.4)
    # Zone 4 dense pine + autumn north canopy blending seamlessly into MAP_173 & Floaroma!
    add_tree_row(97, 126, 2.2, "pine", 2.2)
    add_tree_row(98, 126, 4.0, "pine", 2.5)

    # Framing accent groves & south bluff clusters (strictly off the main road AND >= 3.5 tiles from waterfall cliffs!)
    accent_trees = [
        # Zone 1
        (6.0, 7.0, "pine"), (6.0, 10.5, "pine"), (23.0, 7.2, "pine"), (29.5, 7.5, "pine"),
        (30.5, 11.0, "pine"), (16.0, 19.5, "pine"), (21.0, 21.0, "pine"),
        # Zone 2 (mirrored strictly symmetrically across gorge centerline x=48.0 -> ZERO asymmetry!)
        (33.5, 6.5, "pine"), (36.5, 6.5, "autumn_gold"), (33.5, 20.5, "pine"),
        (59.5, 6.5, "autumn_gold"), (62.5, 6.5, "pine"), (62.5, 20.5, "pine"),
        # Zone 3 (lush autumn grove framing the Healer Cottage!)
        (65.5, 8.0, "autumn_red"), (71.5, 7.5, "autumn_gold"), (73.5, 10.5, "autumn_red"),
        (84.5, 7.5, "autumn_gold"), (92.5, 7.0, "autumn_red"),
        (65.5, 21.5, "autumn_gold"), (75.5, 21.5, "autumn_red"), (84.5, 21.5, "pine"), (93.5, 19.5, "autumn_gold"),
        # Zone 4 (framing the Windmills & East Route Gatehouse border cleanly!)
        (97.5, 7.5, "autumn_gold"), (97.5, 21.5, "pine"), (106.5, 21.5, "pine"),
        (114.5, 21.5, "autumn_gold"),
        # Lush border treeline flanking north & south of the East Route Gatehouse (prop_model_040 at gx=125, gz=19)
        (125.0, 6.8, "pine"), (125.0, 9.5, "autumn_gold"), (125.0, 12.2, "pine"), (125.0, 14.5, "pine"),
        (125.0, 23.0, "pine"), (125.0, 25.5, "autumn_gold"), (122.5, 23.0, "pine"),
    ]
    trees.extend(accent_trees)

    # Mark tree trunks solid on the grid
    for tx, tz, _ in trees:
        ix, iz = int(round(tx)), int(round(tz))
        for dz in (-1, 0):
            for dx in (-1, 0):
                nx, nz = ix + dx, iz + dz
                if 0 <= nx < W and 0 <= nz < H and surf[nz][nx] != "road" and not (41 <= nx < 55 and 15 <= nz < 19):
                    solid[nz][nx] = True

    # Hero building footprints solid!
    # Healer Cottage on MAP_684 at global (79.5, 8.5) -> footprint x=77..82, z=6..10
    rect(77, 6, 83, 11, sol=True)
    # Two Red-Roofed Windmills on MAP_685: West windmill (104.5, 9.2), East windmill (113.5, 9.2) on y=6.0 ridge!
    rect(102, 6, 107, 11, sol=True)
    rect(111, 6, 116, 11, sol=True)

    def neighbor_e(gx, gz):
        if 0 <= gx < W and 0 <= gz < H:
            return elev[gz][gx]
        if gz >= H:
            return 0.5  # Clean open Canalave Bay ocean to the south (world_Y=0.50 flush with MAP_681!)
        if gx >= W:
            return 5.0  # Floaroma Town MAP_032 at world_Y=5.0
        if gx < 0:
            return 0.5  # West ocean MAP_174 at world_Y=0.50
        return 5.0 if gx >= 96 else 0.5  # North row 19: MAP_173=5.0, MAP_174=0.50

    # =========================================================================
    # COMPILE ALL 4 CHUNKS (MAP_682..685)
    # =========================================================================
    chunk_perms = []
    chunk_meta = [
        (682, 0, "vb_coastal_bluff"),
        (683, 32, "vb_gorge_bridge"),
        (684, 64, "vb_autumn_grove"),
        (685, 96, "vb_windmill_pass"),
    ]

    for mid, cx0, mname in chunk_meta:
        cb = Gen5ChunkBuilder(bank)
        perm = [[TILE_BLOCKED] * 32 for _ in range(32)]
        th: list[list[float | None]] = [[None] * 32 for _ in range(32)]
        slopes = []

        # 1. Ground tiles + soft road border overlays + 3-band beveled Gen 5 cliffs with AO!
        for lz in range(32):
            for lx in range(32):
                gx = cx0 + lx
                e = elev[lz][gx]
                st = surf[lz][gx]
                is_ramp = (gx, lz) in ramp_cells

                # Map surface type -> authentic Gen 5 texture; use Sinnoh's exact 'sea' & 'ngrass' at borders!
                if st == "sea":
                    gtex = "sea"
                elif st == "river":
                    gtex = "sea"
                elif st == "road":
                    gtex = "g5_michi01b"
                elif st == "leaf":
                    gtex = "g5_54ochiba01"
                elif st == "flo_grass":
                    gtex = "ngrass"
                elif st == "pier_wood":
                    gtex = "r202_timber"
                elif st == "pier_curb":
                    gtex = "r202_cobble"
                else:
                    gtex = "g5_grass01ax"

                # Subtle ambient-occlusion tint next to cliffs or trees for depth
                ao = (255, 255, 255)
                if st in ("grass", "flo_grass", "road", "leaf"):
                    higher_nb = any(neighbor_e(gx + dx, lz + dz) > e + 0.5 for dx, dz in ((0, -1), (-1, 0), (1, 0)))
                    if higher_nb:
                        ao = (210, 216, 222)

                if (not is_ramp) or st in ("sea", "river"):
                    # Extend river/sea quads 0.45 tiles under adjacent cliff bases so ZERO riverbank black void can ever bleed through!
                    x_lo = (lx - 0.45) if (st in ("river", "sea") and gx > 0 and elev[lz][gx - 1] > e + 0.5) else float(lx)
                    x_hi = (lx + 1.45) if (st in ("river", "sea") and gx + 1 < W and elev[lz][gx + 1] > e + 0.5) else ((lx + 1.05) if (mid == 685 and lx == 31) else (lx + 1.0))
                    z_lo = (lz - 0.45) if (st in ("river", "sea") and lz > 0 and elev[lz - 1][gx] > e + 0.5) else float(lz)
                    z_hi = (lz + 1.05) if (mid == 682 and lz == 31) else (lz + 1.0)
                    if st in ("river", "sea"):
                        # Continuous world-space UVs across adjacent water tiles -> ZERO repeating tile-grid checkerboard!
                        u0, u1 = x_lo * 0.5, x_hi * 0.5
                        v0, v1 = z_lo * 0.5, z_hi * 0.5
                        cb.quad(gtex, (x_lo, e, z_lo), (x_lo, e, z_hi), (x_hi, e, z_hi), (x_hi, e, z_lo),
                                [(u0, v0), (u0, v1), (u1, v1), (u1, v0)], colors=[ao] * 4)
                    else:
                        uv_rep = 1.0 if st in ("road", "leaf") else 0.5
                        cb.quad(gtex, (x_lo, e, z_lo), (x_lo, e, z_hi), (x_hi, e, z_hi), (x_hi, e, z_lo),
                                [(0, 0), (0, uv_rep), (uv_rep, uv_rep), (uv_rep, 0)], colors=[ao] * 4)

                # Subtle organic river riffles (strictly clear of emergent boulders -> ZERO boxy ripple overlap!)
                if st == "river":
                    near_boulder = (mid == 683 and lz >= 19 and any(math.hypot(lx + 0.5 - bx, lz + 0.5 - bz) < 2.2 for bx, bz in ((11.8, 20.0), (16.0, 20.0), (20.2, 20.0))))
                    if ((lx * 7 + lz * 13) % 11) == 0 and not near_boulder:
                        cb.quad("g5_kawa_nose", (lx + 0.1, e + 0.06, lz + 0.1), (lx + 0.1, e + 0.06, lz + 0.9),
                                (lx + 0.9, e + 0.06, lz + 0.9), (lx + 0.9, e + 0.06, lz + 0.1),
                                [(0, 0), (0, 1), (1, 1), (1, 0)], alpha=18)

                # Consistent subtle shoreline surf fringe hugging south land-facing sea edges (west coast & SW corner handled by welded cliff surf!)
                if st == "sea":
                    land_n = (lz > 0 and elev[lz - 1][gx] >= 1.0)
                    if land_n and not (mid == 682 and lx < 5):
                        cb.quad("g5_sea_zanami", (lx, e + 0.05, lz), (lx, e + 0.05, lz + 0.45),
                                (lx + 1.0, e + 0.05, lz + 0.45), (lx + 1.0, e + 0.05, lz),
                                [(0, 0), (0, 0.75), (0.8, 0.75), (0.8, 0)], alpha=22)

                # Authentic Black 2 feathered grass-edge road transitions (covers both grass & flo_grass!)
                if st == "road" and not is_ramp:
                    nb_n = (lz > 0 and surf[lz - 1][gx] in ("grass", "flo_grass") and abs(elev[lz - 1][gx] - e) < 0.2)
                    nb_s = (lz + 1 < H and surf[lz + 1][gx] in ("grass", "flo_grass") and abs(elev[lz + 1][gx] - e) < 0.2)
                    nb_w = (gx > 0 and surf[lz][gx - 1] in ("grass", "flo_grass") and abs(elev[lz][gx - 1] - e) < 0.2)
                    nb_e = (gx + 1 < W and surf[lz][gx + 1] in ("grass", "flo_grass") and abs(elev[lz][gx + 1] - e) < 0.2)
                    if nb_n:
                        cb.quad("g5_michi01a", (lx, e + 0.02, lz), (lx, e + 0.02, lz + 0.45),
                                (lx + 1.0, e + 0.02, lz + 0.45), (lx + 1.0, e + 0.02, lz),
                                [(0, 0), (0, 0.55), (1, 0.55), (1, 0)])
                    if nb_s:
                        cb.quad("g5_michi01a", (lx, e + 0.02, lz + 0.55), (lx, e + 0.02, lz + 1.0),
                                (lx + 1.0, e + 0.02, lz + 1.0), (lx + 1.0, e + 0.02, lz + 0.55),
                                [(0, 0.55), (0, 0), (1, 0), (1, 0.55)])
                    if nb_w:
                        cb.quad("g5_michi01a", (lx, e + 0.025, lz), (lx, e + 0.025, lz + 1.0),
                                (lx + 0.45, e + 0.025, lz + 1.0), (lx + 0.45, e + 0.025, lz),
                                [(0, 0), (1, 0), (1, 0.55), (0, 0.55)])
                    if nb_e:
                        cb.quad("g5_michi01a", (lx + 0.55, e + 0.025, lz), (lx + 0.55, e + 0.025, lz + 1.0),
                                (lx + 1.0, e + 0.025, lz + 1.0), (lx + 1.0, e + 0.025, lz),
                                [(0, 0.55), (1, 0.55), (1, 0), (0, 0)])

                # Feathered autumn leaf fringe ONLY on outer north border of leaf patches (zero checkerboard!)
                if st == "leaf" and lz > 0 and surf[lz - 1][gx] == "grass":
                    cb.quad("g5_54ochiba01b", (lx, e + 0.03, lz - 0.5), (lx, e + 0.03, lz + 0.1),
                            (lx + 1.0, e + 0.03, lz + 0.1), (lx + 1.0, e + 0.03, lz - 0.5),
                            [(0, 0), (0, 1), (1, 1), (1, 0)])

                # 3-BAND SCULPTED GEN 5 CLIFFS (lit with outward normals — clean grassy rim + weathered rock + dark strata, ZERO black dots!)
                for dx, dz, pa, pb, nrm in (
                    (0, -1, (lx + 1.0, lz),     (lx, lz),         (0.0, 0.35, -0.94)),
                    (0,  1, (lx, lz + 1.0),     (lx + 1.0, lz + 1.0), (0.0, 0.35, 0.94)),
                    (-1, 0, (lx, lz),           (lx, lz + 1.0),   (-0.94, 0.35, 0.0)),
                    (1,  0, (lx + 1.0, lz + 1.0), (lx + 1.0, lz), (0.94, 0.35, 0.0)),
                ):
                    ny = neighbor_e(gx + dx, lz + dz)
                    if e > ny + 0.2:
                        y_bot = ny - 1.2  # extend skirt well below river/sea plane -> ZERO riverbank black voids!
                        v_rep = max(1.0, round((e - y_bot) / 1.5))
                        # For MAP_682's outer west coastline (lx==5, dx==-1): slope out to x=2.0 (clears the perspective ray by
                        # >0.8 tiles so the brown west rocky bluff & welded west+SW+south shoreline foam are 100% VISIBLE!)
                        if mid == 682 and lx == 5 and dx == -1 and ny < 1.0:
                            # West sloped rocky cliff wall (x=5.0 at top -> x=2.0 at waterline y=0.50!)
                            cb.quad("g5_yamagake01",
                                    (5.0, e + 0.03, lz), (2.0, ny - 0.15, lz),
                                    (2.0, ny - 0.15, lz + 1.0), (5.0, e + 0.03, lz + 1.0),
                                    [(0, 0), (0, v_rep), (1, v_rep), (1, 0)], normal=(-0.78, 0.62, 0.0))
                            # Continuous shoreline foam hugging strictly OUTSIDE the x=2.0 west sloped cliff foot (x=1.40..2.12)!
                            cb.quad("g5_sea_zanami",
                                    (1.40, ny + 0.05, lz), (1.40, ny + 0.05, lz + 1.0),
                                    (2.12, ny + 0.05, lz + 1.0), (2.12, ny + 0.05, lz),
                                    [(0, 0), (0.8, 0), (0.8, 0.75), (0, 0.75)], alpha=22, normal=(0, 1, 0))
                            # At SW corner (lz==20), miter the SW rock wing outward from (5.0, 5.03, 21.0) -> (2.0, ny-0.15, 21.0)
                            # and weld the SW corner foam cleanly from west (x=1.40) into south (z=21.0..21.45)!
                            if lz == 20:
                                cb.quad("g5_yamagake01",
                                        (5.0, e + 0.03, 21.0), (2.0, ny - 0.15, 21.0),
                                        (5.0, ny - 0.15, 21.0), (5.0, e + 0.03, 21.0),
                                        [(1, 0), (0, v_rep), (1, v_rep), (1, 0)], normal=(-0.38, 0.35, 0.85))
                                cb.quad("g5_sea_zanami",
                                        (1.40, ny + 0.05, 21.0), (1.40, ny + 0.05, 21.45),
                                        (5.0, ny + 0.05, 21.45), (5.0, ny + 0.05, 21.0),
                                        [(0, 0), (0, 0.75), (2.2, 0.75), (2.2, 0)], alpha=22, normal=(0, 1, 0))
                        else:
                            cb.quad("g5_yamagake01",
                                    (pa[0], e + 0.03, pa[1]), (pa[0], y_bot, pa[1]),
                                    (pb[0], y_bot, pb[1]), (pb[0], e + 0.03, pb[1]),
                                    [(0, 0), (0, v_rep), (1, v_rep), (1, 0)], normal=nrm)
                        # Distinct shaded inner turf bevel rim (dedicated vertex-colored mat_key="rim_grass", lights=0 -> GUARANTEED visible!)
                        in_wf_ch = (mid == 683 and lz == 6 and dz == 1 and (10 <= lx <= 13 or 18 <= lx <= 21))
                        if st in ("grass", "flo_grass") and not in_wf_ch:
                            ix, iz = -dx * 0.36, -dz * 0.36
                            cb.quad(gtex,
                                    (pa[0] + ix, e + 0.045, pa[1] + iz), (pa[0], e + 0.04, pa[1]),
                                    (pb[0], e + 0.04, pb[1]), (pb[0] + ix, e + 0.045, pb[1] + iz),
                                    [(0, 0), (0, 0.36), (0.5, 0.36), (0.5, 0)],
                                    colors=[(230, 242, 224), (118, 158, 108), (118, 158, 108), (230, 242, 224)],
                                    lights=0, mat_key=f"rim_{gtex}"[:16])

                # 3-Tier Parallax Gen 5 Tall Grass!
                if tgrass[lz][gx]:
                    cb.stamp_tall_grass(lx, e, lz)

                # Vibrant Wildflowers!
                fl = flower[lz][gx]
                if fl:
                    fl_tex = {"t3_fl_y": "t3_fl_y.1", "t3_fl_b": "t3_fl_b.1", "t3_fl_p": "t3_fl_p.1", "t3_fl_r": "t3_fl_r.1"}.get(fl, fl)
                    cb.quad(fl_tex, (lx, e + 0.04, lz), (lx, e + 0.04, lz + 1.0),
                            (lx + 1.0, e + 0.04, lz + 1.0), (lx + 1.0, e + 0.04, lz),
                            [(0, 0), (0, 1), (1, 1), (1, 0)])

                # Permissions & flat BDHC height
                if not solid[lz][gx]:
                    perm[lz][lx] = TILE_TALL_GRASS if tgrass[lz][gx] else TILE_WALKABLE
                    if not is_ramp:
                        if mid == 683 and 9 <= lx < 23 and 15 <= lz < 19:
                            th[lz][lx] = 5.0
                        elif mid == 684 and 23 <= lx < 26 and 13 <= lz < 16:
                            th[lz][lx] = 5.0
                        else:
                            th[lz][lx] = e
                elif st == "sea":
                    perm[lz][lx] = TILE_WATER if (2 <= lx <= 29 and 2 <= lz <= 29 and mid == 682 and lz >= 24) else TILE_BLOCKED
                else:
                    perm[lz][lx] = TILE_BLOCKED

        # 2. Authentic Black 2 Wooden/Stone Stairs (kaidan01a) + watertight retaining cheek-walls!
        for rp in ramps:
            rx0, rz0 = rp["x"] - cx0, rp["z"]
            rx1, rz1 = rx0 + rp["w"], rz0 + rp["h"]
            if rx1 <= 0 or rx0 >= 32:
                continue
            h0, h1 = rp["h0"], rp["h1"]
            cb.quad("g5_kaidan01a", (rx0, h0, rz0), (rx0, h1, rz1), (rx1, h1, rz1), (rx1, h0, rz0),
                    [(0, 0), (0, rp["h"]), (rp["w"] * 0.5, rp["h"]), (rp["w"] * 0.5, 0)])
            yt = max(h0, h1)
            yb = min(h0, h1) - 0.6
            for sx in (rx0, rx1):
                cb.quad("g5_gake01a", (sx, yt, rz0), (sx, yb, rz0), (sx, yb, rz1), (sx, yt, rz1),
                        [(0, 0), (0, 1), (rp["h"], 1), (rp["h"], 0)],
                        colors=[(230, 234, 240), (175, 180, 190), (175, 180, 190), (230, 234, 240)])
            slopes.append(sloped_z_plate(float(rx0), float(rz0), float(rx1), float(rz1), h0, h1))

        # 3. Zone-Specific Real Intact Gen 5 Hero Landmarks!
        if mid == 682:
            # Matching 16-sided Black 2 Blue-Stone Circular Spiral Tower Summit Turret seated cleanly on the cliff edge!
            cb.stamp_spiral_tower_summit(14.50, 25.65, y_base=5.0, r=2.65, h=2.75)
            # Real carved 3D wooden fences along the Ocean Overlook Balcony (x=6..15, z=20.4) + bench + coastal rocks!
            for fx in (8.0, 12.0):
                cb.stamp_prefab(fence_prefab, fx, 5.0, 20.4, tex_map={"saku2": "g5_saku2"})
            cb.stamp_prefab(bench_prefab, 10.5, 5.0, 14.2, rot_y_deg=90.0, tex_map={"isu": "g5_isu"})
            cb.stamp_prefab(boulder_prefab, 4.5, 0.0, 21.5, scale=1.0, tex_map={"iwa01": "g5_iwa01"})
            cb.stamp_prefab(boulder_prefab, 18.5, 0.0, 23.5, scale=0.9, tex_map={"iwa01": "g5_iwa01"})

        elif mid == 683:
            # Twin Roaring Layered Waterfalls seated FLUSH with the actual top cliff lip (z=7.0, y=6.80)!
            # Flat upper feeder rivers (g5_kawa01a) flow to z=7.0, curve smoothly over the 45° lip (z=7.0 -> 7.42),
            # and cascade straight down (vertical-stream rotated `taki`) into a foaming boulder-strewn plunge pool!
            for wx0, wx1 in ((10.6, 14.0), (18.0, 21.4)):
                w_tiles = wx1 - wx0
                u_rep = w_tiles * 0.90
                # 1. Flat upper plateau feeder river running strictly up to the cliff lip (z=0.0 -> 7.00, y=6.84)
                cb.quad("g5_kawa01a", (wx0, 6.84, 0.0), (wx0, 6.84, 7.00), (wx1, 6.84, 7.00), (wx1, 6.84, 0.0),
                        [(0, 0), (0, 3.5), (w_tiles * 0.5, 3.5), (w_tiles * 0.5, 0)], normal=(0, 1, 0))
                # 2. Curved 45-degree waterfall crest roll-over flush with the exact cliff edge (z=7.00 -> 7.42, y=6.84 -> 6.08)
                cb.quad("taki", (wx0, 6.84, 7.00), (wx0, 6.08, 7.42), (wx1, 6.08, 7.42), (wx1, 6.84, 7.00),
                        [(0.0, 0), (0.95, 0), (0.95, u_rep), (0.0, u_rep)], normal=(0, 0.65, 0.76))
                # 3. Main shimmering vertical cascade (y=6.08 -> 0.45, z=7.42 -> 7.72) — strictly within wx0..wx1!
                cb.quad("taki", (wx0, 6.08, 7.42), (wx0, 0.45, 7.72), (wx1, 0.45, 7.72), (wx1, 6.08, 7.42),
                        [(0.95, 0), (5.85, 0), (5.85, u_rep), (0.95, u_rep)], normal=(0, 0.08, 1.0))
                # 4. Soft plunge-pool splash mist ONLY at the waterfall base (alpha-blended, zero hard boxy tile borders!)
                cb.quad("g5_taki_shibu", (wx0 - 0.15, 1.55, 7.82), (wx0 - 0.15, 0.55, 7.82),
                        (wx1 + 0.15, 0.55, 7.82), (wx1 + 0.15, 1.55, 7.82),
                        [(0, 0), (0, 1.0), (w_tiles * 0.85, 1.0), (w_tiles * 0.85, 0)], alpha=20, normal=(0, 0, 1))
                # 5. Soft foaming plunge-pool surface apron spreading gently south (y=0.58, z=7.7 -> 9.6)
                cb.quad("g5_taki_shibu", (wx0 - 0.20, 0.58, 7.70), (wx0 - 0.20, 0.58, 9.60),
                        (wx1 + 0.20, 0.58, 9.60), (wx1 + 0.20, 0.58, 7.70),
                        [(0, 0), (0, 1.0), (w_tiles * 0.85, 1.0), (w_tiles * 0.85, 0)], alpha=20, normal=(0, 1, 0))
            # Watertight carved limestone balustrade gorge bridge (seamless Black 2 masonry, exact wall-to-wall x=8.8..23.2, 4 corner pillars ONLY!)
            cb.stamp_gorge_stone_bridge(8.8, 23.2, 15.0, 19.0, 5.02)
            # Smooth 12-sided wet slate-grey emergent river boulders with circular foam rings, ALL 100% INSIDE viewport (y < 555)!
            cb.stamp_boulder(12.2, 0.50, 10.6, rx=0.78, ry=0.82, rz=0.68)
            cb.stamp_boulder(16.0, 0.50, 10.9, rx=0.88, ry=0.92, rz=0.78)
            cb.stamp_boulder(19.8, 0.50, 10.6, rx=0.78, ry=0.82, rz=0.68)
            cb.stamp_boulder(11.8, 0.50, 20.0, rx=0.78, ry=0.84, rz=0.68)
            cb.stamp_boulder(16.0, 0.50, 20.0, rx=0.74, ry=0.80, rz=0.66)
            cb.stamp_boulder(20.2, 0.50, 20.0, rx=0.80, ry=0.86, rz=0.70)

        elif mid == 684:
            # REAL INTACT GEN 5 COASTAL HEALER COTTAGE (dock_house from IR a/0/4/0[508] with ALL 4 original textures!)
            cb.stamp_prefab(cottage_prefab, 15.5, 5.0, 8.5, scale=1.0, tex_map=cottage_tex_map)
            # REAL Black 2 Wooden Stream Footbridge (hashi01a) spanning the coastal brook at lx=22.5..26.5, lz=13..16!
            cb.quad("g5_hashi01a", (22.5, 5.02, 13.0), (22.5, 5.02, 16.0), (26.5, 5.02, 16.0), (26.5, 5.02, 13.0),
                    [(0, 0), (0, 1.5), (2.0, 1.5), (2.0, 0)])
            # Real carved 3D wooden garden fence & bench beside the cottage
            cb.stamp_prefab(fence_prefab, 11.5, 5.0, 10.6, tex_map={"saku2": "g5_saku2"})
            cb.stamp_prefab(bench_prefab, 11.8, 5.0, 12.0, rot_y_deg=90.0, tex_map={"isu": "g5_isu"})

        elif mid == 685:
            # TWO REAL INTACT RED-ROOFED WINDMILLS (carved from IR #782) perched front-and-center on the y=6.0 ridge (z=10.2)!
            cb.stamp_prefab(windmill_prefab, 8.5, 6.0, 10.2, scale=1.0, tex_map=windmill_tex_map)
            cb.stamp_prefab(windmill_prefab, 17.5, 6.0, 10.2, scale=1.0, tex_map=windmill_tex_map)
            # Real carved 3D wooden meadow fences along the Windmill Ridge!
            for fx in (8.0, 13.0, 18.0):
                cb.stamp_prefab(fence_prefab, fx, 5.0, 12.2, tex_map={"saku2": "g5_saku2"})

        # 4. Dense Interlocking Gen 5 Multi-Plane Trees with Ground Shadows!
        # Strictly skip any tree over ocean/river water (elev < 4.5) or crowding the South Gatehouse exit!
        for tx, tz, style in trees:
            lx_f = tx - cx0
            if -0.5 <= lx_f < 32.5:
                gx_i = max(0, min(W - 1, int(round(tx))))
                gz_i = max(0, min(H - 1, int(round(tz))))
                if surf[gz_i][gx_i] in ("sea", "river") or elev[gz_i][gx_i] < 4.5:
                    continue
                if 11.5 <= tx <= 19.5 and 17.5 <= tz <= 30.0:
                    continue
                ty = elev[gz_i][gx_i]
                cb.stamp_gen5_tree(lx_f, ty, tz, style=style)

        bmd_bytes = cb.build_bmd(mname)
        chunk_props = []
        if mid == 682:
            # Direct Circular Spiral Tower Summit entrance doorway tiles (46,662) & (47,662) -> no prop_model_039!
            perm[22][14] = 0x006F
            perm[22][15] = 0x006F
        elif mid == 685:
            # Authentic Sinnoh East-West Route Gatehouse (prop_model_040, id=40) connecting Verity Bluffs <-> Floaroma Town!
            # Centered at (lx=28.0, y=5.0, lz=19.0) -> world (156.0, 659.0), spanning X=[152.0..160.0]:
            # - West doorway threshold: lx=24 (world x=152), lz=18 & 19 (world z=658 & 659) -> 0x006C (WARP_ENTRANCE_EAST)
            # - East doorway threshold on MAP_032: lx=0 (world x=160), lz=18 & 19 -> 0x006D (strictly OUTSIDE east brick wall -> ZERO dither!)
            perm[18][24] = 0x006C
            perm[19][24] = 0x006C
            chunk_props.append({
                "model": 40,
                "pos": [int(round((28.0 - 16.0) * 65536)), int(round(5.0 * 65536)), int(round((19.0 - 16.0) * 65536))],
            })
        perm_bytes = pack_perms(perm)
        props_bytes = mapdata.write_props(chunk_props)
        bdhc_bytes = build_bdhc_from_grid(th, slopes)
        packed = mapdata.pack(perm_bytes, props_bytes, bmd_bytes, bdhc_bytes)
        (OUT_MAPS_DIR / f"map_data_{mid:03d}.bin").write_bytes(packed)
        chunk_perms.append(perm)
        print(f"  MAP_{mid}: bmd={len(bmd_bytes):6d} B, props={len(props_bytes):3d} B, bdhc={len(bdhc_bytes):4d} B, total={len(packed):6d} B")

    # Patch MAP_032 (Floaroma Town) western border permissions ONLY to connect cleanly to the East-West Route Gatehouse!
    # Preserves 100% of Floaroma's BMD0 model, props, and BDHC untouched.
    map032_path = OUT_MAPS_DIR / "map_data_032.bin"
    u032 = mapdata.unpack(map032_path.read_bytes())
    p032 = bytearray(u032["permissions"])
    for lz in range(12, 25):
        val = 0x006D if lz in (18, 19) else 0x8000
        struct.pack_into("<H", p032, (lz * 32 + 0) * 2, val)
    for lz in (18, 19):
        for lx in (1, 2, 3):
            struct.pack_into("<H", p032, (lz * 32 + lx) * 2, 0x0000)
    map032_path.write_bytes(mapdata.pack(bytes(p032), u032["props"], u032["model"], u032["bdhc"]))
    print("  Patched MAP_032 (Floaroma Town) west gatehouse doorway permissions (x=160, z=658..659 -> 0x006D).")

    # Write unified lossless map_texture_set_083.nsbtx!
    nsbtx_bytes = nsbtx.build(bank.textures, bank.palettes)
    OUT_TEXSET.write_bytes(nsbtx_bytes)
    vram_b = sum(len(t["data"]) for t in bank.textures)
    pal_b = sum(len(p["colors"]) * 2 for p in bank.palettes)
    print(f"Wrote {OUT_TEXSET.name}: {len(bank.textures)} texs, {len(bank.palettes)} pals, "
          f"VRAM={vram_b} B (<=524,288 B), PAL={pal_b} B (<=49,152 B)")

    # Verify continuous BFS walkability from Verity Bluffs South Tower Summit (46,662) -> East Gatehouse Doorway (153,658)!
    grid = [[False] * 128 for _ in range(32)]
    for ci, perm in enumerate(chunk_perms):
        for z in range(32):
            for x in range(32):
                grid[z][ci * 32 + x] = (perm[z][x] & 0x8000) == 0

    start = (14, 22)  # world (46, 662) Verity Bluffs South Spiral Tower summit doorway!
    goal = (120, 18)  # world (152, 658) Verity Bluffs East Route Gatehouse west doorway!
    assert grid[start[1]][start[0]], "Start not walkable!"
    assert grid[goal[1]][goal[0]], "Goal not walkable!"
    q = deque([start])
    seen = {start}
    while q:
        cx, cz = q.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = cx + dx, cz + dz
            if 0 <= nx < 128 and 0 <= nz < 32 and grid[nz][nx] and (nx, nz) not in seen:
                seen.add((nx, nz))
                q.append((nx, nz))
    assert goal in seen, f"BFS FAILED to reach East Gatehouse from South Tower! Visited {len(seen)} tiles."
    print(f"BFS WALKABILITY PASS: {len(seen)} connected walkable tiles from South Tower (46,662) -> East Gatehouse (152,658)!")

    # Place all events & BOTH South Tower + East Floaroma Gatehouse warps cleanly on verified walkable tiles!
    ev_path = ROOT / "res/field/maps/verity_bluffs/events.json"
    ev = json.loads(ev_path.read_text())
    ev["warp_events"] = [
        {
            "id": "WARP_CANALAVE_NORTH_GATE_TO_VERITY_BLUFFS_1",
            "x": 46,
            "z": 662,
            "dest_header_id": "MAP_HEADER_CANALAVE_NORTH_GATE_TO_VERITY_BLUFFS",
            "dest_warp_id": "WARP_VERITY_BLUFFS",
        },
        {
            "id": "WARP_CANALAVE_NORTH_GATE_TO_VERITY_BLUFFS_2",
            "x": 47,
            "z": 662,
            "dest_header_id": "MAP_HEADER_CANALAVE_NORTH_GATE_TO_VERITY_BLUFFS",
            "dest_warp_id": "WARP_VERITY_BLUFFS",
        },
        {
            "id": "WARP_VERITY_BLUFFS_EAST_GATE_TO_FLOAROMA_1",
            "x": 152,
            "z": 658,
            "dest_header_id": "MAP_HEADER_VERITY_BLUFFS_EAST_GATE_TO_FLOAROMA",
            "dest_warp_id": "WARP_VERITY_BLUFFS",
        },
        {
            "id": "WARP_VERITY_BLUFFS_EAST_GATE_TO_FLOAROMA_2",
            "x": 152,
            "z": 659,
            "dest_header_id": "MAP_HEADER_VERITY_BLUFFS_EAST_GATE_TO_FLOAROMA",
            "dest_warp_id": "WARP_VERITY_BLUFFS",
        },
    ]
    coords = {
        "LOCALID_VB_HIKER":             (42, 657),  # Zone 1 Ocean Overlook Balcony (clear of bench!)
        "LOCALID_VB_SIGN_CANALAVE":     (57, 654),  # Zone 1 coastal trailhead
        "LOCALID_VB_WINGULL":           (40, 658),  # Zone 1 Ocean Overlook Balcony
        "LOCALID_VB_PICNICKER":         (72, 651),  # Zone 2 open grass west gorge overlook (clear of pillar & tall grass!)
        "LOCALID_VB_BUIZEL":            (88, 653),  # Zone 2 solid east riverbank grass terrace (unclipped, clear of path & cliff!)
        "LOCALID_VB_ITEM_SUPER_POTION": (68, 659),  # Zone 2 west gorge flower overlook
        "LOCALID_VB_HEALER":            (111, 651), # Zone 3 Healer Cottage porch
        "LOCALID_VB_ITEM_GREAT_BALL":   (104, 660), # Zone 3 south autumn tall-grass loop
        "LOCALID_VB_LASS":              (140, 652), # Zone 4 Windmill Ridge trail
        "LOCALID_VB_PACHIRISU":         (135, 654), # Zone 4 Windmill flower meadow
        "LOCALID_VB_SIGN_FLOAROMA":     (154, 651), # Zone 4 Floaroma Pass sign
    }
    for obj in ev.get("object_events", []):
        oid = obj.get("id")
        if oid in coords:
            wx, wz = coords[oid]
            lx, lz = wx - 32, wz - 640
            if not (0 <= lx < 128 and 0 <= lz < 32 and grid[lz][lx]):
                for r in range(1, 6):
                    ok = False
                    for dz in range(-r, r + 1):
                        for dx in range(-r, r + 1):
                            if 0 <= lx + dx < 128 and 0 <= lz + dz < 32 and grid[lz + dz][lx + dx]:
                                wx, wz = 32 + lx + dx, 640 + lz + dz
                                ok = True
                                break
                        if ok:
                            break
                    if ok:
                        break
            obj["x"], obj["z"] = wx, wz
    ev_path.write_text(json.dumps(ev, indent=4) + "\n")
    print(f"Updated {ev_path} cleanly.")


if __name__ == "__main__":
    main()
