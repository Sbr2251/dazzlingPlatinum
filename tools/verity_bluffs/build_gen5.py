#!/usr/bin/env python3
"""Build the full Gen 5 / Pokémon Iridium + Black 2 visual overhaul of Verity Bluffs (MAP_682..685).

Connects Canalave North Harbor & Spiral Tower (MAP_681) seamlessly to Floaroma Town (MAP_032)
across 4 rich, cohesive coastal bluff zones:
  - MAP_682 (x=0..31):   Spiral Tower 8-Point Compass Crown, Flush Causeway & Unified Cerulean Ocean
  - MAP_683 (x=32..63):  East Iridia Equalized Twin-Waterfall Gorge & Symmetric Open-Vault 3-Arch Limestone Bridge
  - MAP_684 (x=64..95):  Black 2 Route 20 Autumn Valley, Storybook Healer Cottage (Light-Stone Chimney & Terracotta Ridge), Springhead Cascade & Timber Bridge
  - MAP_685 (x=96..127): Full-Frame Tall Forward-Hub Hero Windmills, Organic Botanical Floaroma Meadows & Exposed Sandstone Arched Gatehouse

Usage:
  ~/.venvs/desmume/bin/python tools/verity_bluffs/build_gen5.py --write --check
"""

from __future__ import annotations

import argparse
from collections import deque
import itertools
import json
import math
from pathlib import Path
import random
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [
    str(HERE),
    str(ROOT / "tools/mapcraft"),
    str(ROOT / "tools/lake_verity"),
    str(ROOT / "tools/canalave"),
    str(ROOT / "tools/coronet_lava"),
]

import mapdata  # noqa: E402
import narc  # noqa: E402
import nsbmd  # noqa: E402
import textures as vb_tex  # noqa: E402
from build_canalave import merge_non_overlapping_bdhc, sloped_z_plate  # noqa: E402

OUT_TEXSET = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_083.nsbtx"
OUT_MAPS = ROOT / "res/field/mapmodels/data"
ANIMATIONS = ROOT / "res/prebuilt/data/fldtanime.narc"
EVENTS_PATH = ROOT / "res/field/maps/verity_bluffs/events.json"

W, H = 128, 32

TILE_WALKABLE = 0x0000
TILE_TALL_GRASS = 0x0002
TILE_WATER = 0x0015
TILE_BLOCKED = 0x8000


class MeshBuilder:
    def __init__(self, mat_defs: list[dict]):
        self.defs = {d["name"]: d for d in mat_defs}
        self.parts: dict[str, dict] = {}

    def _part(self, mat: str):
        if mat not in self.parts:
            self.parts[mat] = {"positions": [], "uvs": [], "tris": [], "quads": []}
        return self.parts[mat]

    def _add(self, p: dict, verts, uvs):
        base = len(p["positions"])
        p["positions"].extend(verts)
        p["uvs"].extend(uvs)
        return list(range(base, base + len(verts)))

    def tri(self, mat: str, a, b, c, uv):
        p = self._part(mat)
        p["tris"].append(self._add(p, (a, b, c), uv))

    def quad(self, mat: str, a, b, c, d, uv):
        p = self._part(mat)
        p["quads"].append(self._add(p, (a, b, c, d), uv))

    def flat(self, mat: str, x0: float, z0: float, x1: float, z1: float, y: float, uv=(0, 0, 1, 1)):
        a, b, c, d = uv
        self.quad(mat, (x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0), [(a, b), (a, d), (c, d), (c, b)])

    def box(self, mat: str, x0: float, y0: float, z0: float, x1: float, y1: float, z1: float, u_rep=0.5, v_rep=0.5):
        self.quad(mat, (x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0), [(0, 0), (0, v_rep), (u_rep, v_rep), (u_rep, 0)])
        self.quad(mat, (x0, y1, z1), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), [(0, 0), (0, v_rep), (u_rep, v_rep), (u_rep, 0)])
        self.quad(mat, (x1, y1, z0), (x1, y0, z0), (x0, y0, z0), (x0, y1, z0), [(0, 0), (0, v_rep), (u_rep, v_rep), (u_rep, 0)])
        self.quad(mat, (x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1), [(0, 0), (0, v_rep), (u_rep, v_rep), (u_rep, 0)])
        self.quad(mat, (x1, y1, z1), (x1, y0, z1), (x1, y0, z0), (x1, y1, z0), [(0, 0), (0, v_rep), (u_rep, v_rep), (u_rep, 0)])

    def solid(self, x: float, z: float, h: float, profile, side: str, cap: str, n: int = 8, cap_uv_scale: float = 0.495):
        angles = [2 * math.pi * i / n + (math.pi / n if n == 6 else 0.0) for i in range(n + 1)]

        def ring(r, y):
            return [(x + math.sin(a) * r, h + y, z + math.cos(a) * r) for a in angles]

        for (r0, y0), (r1, y1) in itertools.pairwise(profile):
            p, q = ring(r0, y0), ring(r1, y1)
            for i in range(n):
                self.quad(side, q[i], p[i], p[i + 1], q[i + 1], [(0, 0), (0, 1), (0.5, 1), (0.5, 0)])
        r, y = profile[-1]
        p = ring(r, y)
        for i in range(n):
            self.tri(
                cap,
                (x, h + y, z),
                p[i],
                p[i + 1],
                [(0.5, 0.5)] + [(0.5 + cap_uv_scale * math.sin(a), 0.5 + cap_uv_scale * math.cos(a)) for a in angles[i : i + 2]],
            )

    def edge_strip(self, mat: str, a, b, y: float, dx: float, dz: float):
        if (b[0] - a[0]) * dz - (b[1] - a[1]) * dx > 0:
            a, b = b, a
        if mat == "vb_root":
            uv = [(0.48, 0.96), (0.52, 0.96), (0.52, 0.50), (0.48, 0.50)]
        elif mat in ("vb_turf", "vb_turf_mix", "vb_turf_aut"):
            uv = [(0, 0.92), (0.5, 0.92), (0.5, 0.06), (0, 0.06)]
        elif mat == "vb_surf":
            uv = [(0, 0.96), (0.33, 0.96), (0.33, 0.04), (0, 0.04)]
        else:
            uv = [(0, 0.96), (0.5, 0.96), (0.5, 0.04), (0, 0.04)]
        self.quad(mat, (a[0] + dx, y, a[1] + dz), (b[0] + dx, y, b[1] + dz), (b[0], y, b[1]), (a[0], y, a[1]), uv)

    def build_bmd(self, name: str, cell: tuple[int, int]) -> bytes:
        used_mats = []
        meshes = []
        for mat_name, p in self.parts.items():
            if not p["tris"] and not p["quads"]:
                continue
            d = dict(self.defs[mat_name])
            used_mats.append(d)
            me = {
                "name": mat_name,
                "material": mat_name,
                "positions": p["positions"],
                "uvs": p["uvs"],
                "tris": p["tris"],
                "quads": p["quads"],
            }
            if d.get("polygon_attr", {}).get("lights", 1) == 0:
                me["colors"] = [[255, 240, 192]] * len(p["positions"])
            meshes.append(me)
        mesh_doc = {"name": name, "materials": used_mats, "meshes": meshes}
        return nsbmd.build_bmd([nsbmd.mesh_to_model(mesh_doc, cell)])


# =============================================================================
# SCULPTED GEN 5 / POKÉMON IRIDIUM + BLACK 2 PROPS & HERO ARCHITECTURE
# =============================================================================

def stamp_tree(m: MeshBuilder, x: float, z: float, h: float, size: float, autumn: bool = False, sun: bool = False):
    w = size
    m.flat("vb_root", x - w * 0.95, z - w * 0.95, x + w * 0.95, z + w * 0.95, h + 0.025)

    def trunk(i: int, top: bool):
        a = (i + 1) * math.pi / 4
        r = 0.13 if top else (0.42 if i % 2 else 0.21)
        return x + math.sin(a) * r * w, h + (1.16 * w if top else 0.0), z + math.cos(a) * r * w

    for i in range(8):
        m.quad("vb_trunk", trunk(i, False), trunk(i + 1, False), trunk(i + 1, True), trunk(i, True),
               [(0, 1), (0.5, 1), (0.5, 0), (0, 0)])
    mats = ("vb_maple_lo", "vb_maple_mid", "vb_maple_hi") if autumn else ("vb_oak", "vb_crown", "vb_sun")
    layers = [(1.14, 0.92, mats[0], 0.20), (1.02, 1.56, mats[1], 0.26), (0.86, 2.22, mats[2] if sun else mats[1], 0.32)]
    for rad, y_off, mat, tilt in layers:
        a, b = rad * w, y_off * w + h
        m.quad(
            mat,
            (x - a, b + a * tilt, z - a * 0.65),
            (x - a, b - a * tilt, z + a * 0.65),
            (x + a, b - a * tilt, z + a * 0.65),
            (x + a, b + a * tilt, z - a * 0.65),
            [(0, 0), (0, 1), (1, 1), (1, 0)],
        )


def stamp_boulder(m: MeshBuilder, x: float, z: float, h: float, size: float, gx: int, gz: int, on_water: bool = False):
    rng = random.Random(gx * 131 + gz * 47)

    def rock_block(cx, cz, rx, ry, rot, n_sides=6, mossy=False, lean_x=0.0):
        mat = "vb_stone_m" if (mossy and not on_water) else "vb_stone"
        if on_water:
            m.flat("vb_bank", cx - rx * 1.24, cz - rx * 1.15, cx + rx * 1.24, cz + rx * 1.28, h + 0.024, (0, 0, 0.5, 0.5))
            m.flat("vb_ripple", cx - rx * 1.48, cz - rx * 1.42, cx + rx * 1.48, cz + rx * 1.46, h + 0.044)
        else:
            m.flat("vb_root", cx - rx * 1.24, cz - rx * 1.16, cx + rx * 1.24, cz + rx * 1.20, h + 0.022)
        rim, mid, top_ring = [], [], []
        angles = [rot + i * 2 * math.pi / n_sides + rng.uniform(-0.14, 0.14) for i in range(n_sides)]
        for a in angles:
            dx, dz = math.sin(a), math.cos(a)
            r0 = rx * rng.uniform(0.88, 1.10)
            rim.append((cx + dx * r0, h - 0.14, cz + dz * r0))
            mid.append((cx + lean_x * 0.4 + dx * r0 * 0.90, h + ry * rng.uniform(0.52, 0.66), cz + dz * r0 * 0.90))
            top_ring.append((cx + lean_x + dx * r0 * 0.50, h + ry * rng.uniform(0.88, 1.00), cz + dz * r0 * 0.50))
        cap = (cx + lean_x * 1.1, h + ry * 1.04, cz - 0.04 * rx)
        for i in range(n_sides):
            j = (i + 1) % n_sides
            u0 = i / float(n_sides)
            u1 = (i + 1) / float(n_sides)
            um = 0.5 * (u0 + u1)
            m.quad(mat, rim[i], rim[j], mid[j], mid[i], [(u0, 0.96), (u1, 0.96), (u1, 0.52), (u0, 0.52)])
            m.quad(mat, mid[i], mid[j], top_ring[j], top_ring[i], [(u0, 0.52), (u1, 0.52), (u1, 0.16), (u0, 0.16)])
            m.tri(mat, cap, top_ring[i], top_ring[j], [(um, 0.03), (u0, 0.16), (u1, 0.16)])

    rot = ((gx * 41 + gz * 23) % 13) * 0.48
    variant = (gx * 7 + gz * 13) % 4
    if variant == 0:
        rock_block(x + 0.48, z + 0.52, 0.62 * size, 1.08 * size, rot, n_sides=6, mossy=False, lean_x=-0.16 * size)
        rock_block(x + 0.96, z + 0.78, 0.30 * size, 0.38 * size, rot + 1.2, n_sides=5, mossy=True)
    elif variant == 1:
        rock_block(x + 0.52, z + 0.54, 0.84 * size, 0.68 * size, rot + 0.4, n_sides=7, mossy=True, lean_x=0.05)
        rock_block(x - 0.12, z + 0.72, 0.34 * size, 0.44 * size, rot + 1.8, n_sides=5, mossy=False)
    elif variant == 2:
        rock_block(x + 0.42, z + 0.48, 0.58 * size, 0.92 * size, rot + 0.9, n_sides=5, mossy=True, lean_x=0.14 * size)
        rock_block(x + 0.88, z + 0.60, 0.44 * size, 0.64 * size, rot + 2.1, n_sides=6, mossy=False, lean_x=-0.08 * size)
        rock_block(x + 0.16, z + 0.82, 0.26 * size, 0.32 * size, rot + 3.0, n_sides=5, mossy=False)
    else:
        rock_block(x + 0.56, z + 0.50, 0.66 * size, 0.96 * size, rot + 1.5, n_sides=6, mossy=True, lean_x=0.18 * size)
        rock_block(x + 0.08, z + 0.68, 0.42 * size, 0.56 * size, rot + 2.6, n_sides=5, mossy=False)


def stamp_mushrooms(m: MeshBuilder, x: float, z: float, h: float, size: float = 0.95):
    m.flat("vb_root", x - 0.40 * size, z - 0.32 * size, x + 0.50 * size, z + 0.46 * size, h + 0.022)
    variant = int(abs(x * 7 + z * 13)) % 3
    if variant == 0:
        stems = [(0.0, 0.0, 0.78, 1.06), (0.32, 0.14, 0.56, 0.74), (-0.26, 0.20, 0.46, 0.54), (0.14, 0.32, 0.38, 0.42)]
    elif variant == 1:
        stems = [(-0.08, 0.04, 0.74, 0.98), (0.26, -0.06, 0.60, 0.82), (-0.30, 0.22, 0.44, 0.52), (0.22, 0.26, 0.42, 0.46)]
    else:
        stems = [(0.06, -0.02, 0.80, 1.08), (-0.24, 0.12, 0.54, 0.68), (0.30, 0.20, 0.46, 0.54)]
    for dx, dz, s, stem_h in stems:
        w = s * size * 0.72
        sh = stem_h * size
        px, pz = x + dx * size, z + dz * size
        m.box("vb_cap", px - w * 0.075, h, pz - w * 0.075, px + w * 0.075, h + sh, pz + w * 0.075)
        m.solid(px, pz, h + sh * 0.86, [(0.52 * w, 0.0), (0.36 * w, 0.18 * w), (0.12 * w, 0.26 * w)], "vb_fungus", "vb_cap", 6)


def stamp_coastal_rail(m: MeshBuilder, x0: float, x1: float, z: float, h: float):
    span = max(1, int(round(x1 - x0)))
    for i in range(span):
        xa, xb = x0 + i, min(x1, x0 + i + 1.0)
        m.quad("vb_rail", (xa, h + 0.78, z), (xa, h, z), (xb, h, z), (xb, h + 0.78, z), [(0, 0), (0, 1), (1, 1), (1, 0)])
        m.quad("vb_rail", (xb, h + 0.78, z), (xb, h, z), (xa, h, z), (xa, h + 0.78, z), [(0, 0), (0, 1), (1, 1), (1, 0)])
    piers = [x0]
    px = x0 + 3.0
    while px < x1 - 1.5:
        piers.append(px)
        px += 3.0
    piers.append(x1)
    for p in piers:
        m.box("vb_cobble", p - 0.16, h, z - 0.16, p + 0.16, h + 0.90, z + 0.16, 0.35, 0.5)


def stamp_wood_fence(m: MeshBuilder, x0: float, x1: float, z: float, h: float):
    span = max(1, int(round(x1 - x0)))
    for ry in (h + 0.26, h + 0.56):
        m.box("vb_plank", x0, ry, z - 0.05, x1, ry + 0.11, z + 0.05, span * 0.4, 0.2)
    piers = [x0]
    px = x0 + 2.0
    while px < x1 - 0.9:
        piers.append(px)
        px += 2.0
    piers.append(x1)
    for p in piers:
        m.box("vb_bark", p - 0.10, h, z - 0.10, p + 0.10, h + 0.80, z + 0.10, 0.25, 0.5)
        m.flat("vb_rings", p - 0.11, z - 0.11, p + 0.11, z + 0.11, h + 0.81)


def stamp_bench(m: MeshBuilder, x: float, z: float, h: float):
    m.flat("vb_root", x - 1.10, z - 0.52, x + 1.10, z + 0.58, h + 0.022)
    m.box("vb_plank", x - 0.92, h + 0.36, z - 0.26, x + 0.92, h + 0.48, z + 0.28, 0.5, 0.3)
    m.box("vb_plank", x - 0.92, h + 0.54, z - 0.30, x + 0.92, h + 0.88, z - 0.18, 0.5, 0.3)
    for lx in (x - 0.72, x + 0.72):
        m.box("vb_bark", lx - 0.10, h, z - 0.26, lx + 0.10, h + 0.86, z - 0.14, 0.2, 0.4)
        m.box("vb_bark", lx - 0.10, h, z + 0.12, lx + 0.10, h + 0.42, z + 0.24, 0.2, 0.4)


def stamp_harbor_lamp(m: MeshBuilder, x: float, z: float, h: float, on_stone: bool = False, warm_base: bool = False):
    if not on_stone:
        m.flat("vb_root", x - 0.46, z - 0.42, x + 0.46, z + 0.44, h + 0.022)
    base_mat = "vb_sandstone" if warm_base else ("sp_wall_a" if on_stone else "vb_cobble")
    cap_mat = "vb_sandstone" if warm_base else "vb_cobble"
    # High-contrast stepped stone plinth pedestal (clearly visible on BOTH cobblestone plazas AND grass!)
    m.box(base_mat, x - 0.30, h + 0.01, z - 0.30, x + 0.30, h + 0.40, z + 0.30, 0.4, 0.4)
    m.box(cap_mat, x - 0.24, h + 0.40, z - 0.24, x + 0.24, h + 0.50, z + 0.24, 0.35, 0.2)
    m.box("vb_bark", x - 0.08, h + 0.50, z - 0.08, x + 0.08, h + 1.76, z + 0.08, 0.2, 0.8)
    m.box("vb_lamp", x - 0.27, h + 1.74, z - 0.27, x + 0.27, h + 2.30, z + 0.27, 1.0, 1.0)
    m.box("vb_bark", x - 0.33, h + 2.30, z - 0.33, x + 0.33, h + 2.42, z + 0.33, 0.3, 0.2)
    m.box("vb_bark", x - 0.13, h + 2.42, z - 0.13, x + 0.13, h + 2.56, z + 0.13, 0.2, 0.2)


def stamp_firewood(m: MeshBuilder, x: float, z: float, h: float):
    m.flat("vb_root", x - 0.68, z - 0.48, x + 0.68, z + 0.52, h + 0.022)
    for dy, count in [(0.18, 3), (0.48, 2)]:
        for k in range(count):
            lx = x + (k - (count - 1) * 0.5) * 0.38
            m.box("vb_bark", lx - 0.16, h + dy - 0.16, z - 0.38, lx + 0.16, h + dy + 0.16, z + 0.38, 0.4, 0.4)
            m.quad("vb_rings", (lx - 0.15, h + dy + 0.15, z + 0.39), (lx - 0.15, h + dy - 0.15, z + 0.39),
                   (lx + 0.15, h + dy - 0.15, z + 0.39), (lx + 0.15, h + dy + 0.15, z + 0.39),
                   [(0, 0), (0, 1), (1, 1), (1, 0)])


def stamp_spiral_tower_crown(m: MeshBuilder, cx: float, cz: float, y: float):
    """Spiral Tower Summit Stairwell Exit: circular crenellated turret rising from the ocean with a true 3D recessed
    descending stone stairwell, twin carved stone gateway pillars crowned by warm emissive amber summit beacons,
    and an inlaid compass rose threshold medallion (100% sightline-clean at 16:9 Day & Night!)."""
    # 1. Sea-foam contact ring around the circular tower base at water level
    m.flat("vb_ripple", cx - 3.65, cz - 3.55, cx + 3.65, cz + 3.65, 0.54)

    # 2. Lower solid turret drum from ocean (y=0.40) up to the recessed stairwell shaft floor (y=3.65, dark vb_portal!)
    well_y = y - 1.35  # 3.65 (deep shadowed shaft floor)
    deck_y = y + 0.08  # 5.08 (flush with causeway deck)
    m.solid(cx, cz, 0.40, [(2.86, 0.0), (2.80, 1.65), (2.74, well_y - 0.40)], "sp_wall_a", "vb_portal", n=16, cap_uv_scale=0.48)

    # 3. True 3D hollow upper turret ring (y=4.05..5.08) with rectangular stairwell cutout [wx0, wx1] x [wz0, wz1]
    wx0, wx1 = cx - 1.06, cx + 1.06  # 13.44..15.56 (2.12-wide staircase opening aligned with warp tiles 14..15!)
    wz0, wz1 = cz - 2.30, cz + 1.25  # 23.35..26.90 (steps descend southward into dark tower interior)
    n_seg = 16
    r_bot, r_top = 2.74, 2.70
    outer_bot, outer_top, inner_top = [], [], []
    for i in range(n_seg + 1):
        ang = 2.0 * math.pi * i / n_seg
        sa, ca = math.sin(ang), math.cos(ang)
        outer_bot.append((cx + r_bot * sa, well_y, cz + r_bot * ca))
        outer_top.append((cx + r_top * sa, deck_y, cz + r_top * ca))
        # Ray-box intersection from (cx, cz) along (sa, ca) to [wx0, wx1] x [wz0, wz1]
        tx = ((wx1 - cx) / sa) if sa > 1e-6 else (((wx0 - cx) / sa) if sa < -1e-6 else 1e9)
        tz = ((wz1 - cz) / ca) if ca > 1e-6 else (((wz0 - cz) / ca) if ca < -1e-6 else 1e9)
        t_hit = min(tx, tz)
        inner_top.append((cx + t_hit * sa, deck_y, cz + t_hit * ca))

    for i in range(n_seg):
        # Outer masonry drum wall (y=4.05..5.08)
        m.quad("sp_wall_a", outer_top[i], outer_bot[i], outer_bot[i + 1], outer_top[i + 1],
               [(0.0, 0.0), (0.0, 0.55), (0.45, 0.55), (0.45, 0.0)])
        # Top stone turret deck ring around the recessed stairwell cutout
        p0, p1 = outer_top[i], outer_top[i + 1]
        q0, q1 = inner_top[i], inner_top[i + 1]
        m.quad(
            "vb_cobble",
            q0, p0, p1, q1,
            [
                ((q0[0] - cx) * 0.45 + 0.5, (q0[2] - cz) * 0.45 + 0.5),
                ((p0[0] - cx) * 0.45 + 0.5, (p0[2] - cz) * 0.45 + 0.5),
                ((p1[0] - cx) * 0.45 + 0.5, (p1[2] - cz) * 0.45 + 0.5),
                ((q1[0] - cx) * 0.45 + 0.5, (q1[2] - cz) * 0.45 + 0.5),
            ],
        )

    # Inner recessed stairwell masonry walls (facing inward into the stairwell pit: west, east, south)
    m.quad("sp_wall_a", (wx0, deck_y, wz1), (wx0, well_y, wz1), (wx0, well_y, wz0), (wx0, deck_y, wz0),
           [(0.0, 0.0), (0.0, 0.65), (1.4, 0.65), (1.4, 0.0)])
    m.quad("sp_wall_a", (wx1, deck_y, wz0), (wx1, well_y, wz0), (wx1, well_y, wz1), (wx1, deck_y, wz1),
           [(0.0, 0.0), (0.0, 0.65), (1.4, 0.65), (1.4, 0.0)])
    m.quad("sp_wall_a", (wx1, deck_y, wz1), (wx1, well_y, wz1), (wx0, well_y, wz1), (wx0, deck_y, wz1),
           [(0.0, 0.0), (0.0, 0.65), (0.9, 0.65), (0.9, 0.0)])

    # 4. Five descending carved stone steps going SOUTH down into the shadowed Spiral Tower interior!
    #    Camera looks north-down, so every south-facing riser + horizontal tread reads crisply in 3D.
    n_steps = 5
    step_d = 0.40
    step_h = 0.25
    for s in range(n_steps):
        sz0 = wz0 + s * step_d
        sz1 = sz0 + step_d
        sy_top = deck_y - (s + 1) * step_h
        sy_bot = max(well_y, sy_top - step_h - 0.04)
        # Step horizontal stone tread (darkening gently into the shaft: upper 3 vb_cobble, lower 2 sp_wall_a)
        tread_mat = "vb_cobble" if s < 3 else "sp_wall_a"
        m.flat(tread_mat, wx0 + 0.02, sz0, wx1 - 0.02, sz1, sy_top, (0.0, 0.0, 1.1, 0.30))
        # Step south-facing vertical riser (crisp dark shadow step contrast!)
        m.quad("vb_bark", (wx0 + 0.02, sy_top, sz1), (wx0 + 0.02, sy_bot, sz1),
               (wx1 - 0.02, sy_bot, sz1), (wx1 - 0.02, sy_top, sz1),
               [(0.0, 0.0), (0.0, 0.25), (1.1, 0.25), (1.1, 0.0)])
    # Deep pitch-dark portal pit at the bottom of the descending steps into the Spiral Tower!
    m.flat("vb_portal", wx0 + 0.02, wz0 + n_steps * step_d, wx1 - 0.02, wz1 - 0.02, well_y + 0.02, (0.0, 0.0, 1.0, 1.0))

    # 5. Low carved stone stairwell parapet cheeks (kept low y<=5.52 so player at warp z=22.5 is 100% unobstructed!)
    m.box("sp_wall_a", wx0 - 0.34, deck_y, wz0 + 0.30, wx0 + 0.02, deck_y + 0.36, wz1 + 0.34, 0.4, 0.3)
    m.box("vb_cobble", wx0 - 0.38, deck_y + 0.36, wz0 + 0.26, wx0 + 0.04, deck_y + 0.46, wz1 + 0.38, 0.4, 0.2)
    m.box("sp_wall_a", wx1 - 0.02, deck_y, wz0 + 0.30, wx1 + 0.34, deck_y + 0.36, wz1 + 0.34, 0.4, 0.3)
    m.box("vb_cobble", wx1 - 0.04, deck_y + 0.36, wz0 + 0.26, wx1 + 0.38, deck_y + 0.46, wz1 + 0.38, 0.4, 0.2)
    m.box("sp_wall_a", wx0 - 0.34, deck_y, wz1 - 0.02, wx1 + 0.34, deck_y + 0.38, wz1 + 0.34, 1.2, 0.3)
    m.box("vb_cobble", wx0 - 0.38, deck_y + 0.38, wz1 - 0.04, wx1 + 0.38, deck_y + 0.48, wz1 + 0.38, 1.2, 0.2)

    # 6. Twin carved stone summit gateway pillars + warm glowing emissive amber beacon lanterns flanking the stairwell!
    #    Positioned at x = 12.68..13.44 (West) & x = 15.56..16.32 (East), z = 22.92..23.68 -> frames warp (14..15, 22) cleanly!
    for px in (wx0 - 0.38, wx1 + 0.38):
        pz = wz0 - 0.05
        # Stepped masonry base plinth
        m.box("sp_wall_a", px - 0.40, deck_y, pz - 0.38, px + 0.40, deck_y + 0.42, pz + 0.38, 0.45, 0.35)
        # Main carved stone pillar shaft
        m.box("sp_wall_a", px - 0.30, deck_y + 0.42, pz - 0.30, px + 0.30, deck_y + 1.24, pz + 0.30, 0.4, 0.65)
        # Beveled stone cornice cap
        m.box("vb_cobble", px - 0.36, deck_y + 1.24, pz - 0.36, px + 0.36, deck_y + 1.40, pz + 0.36, 0.4, 0.2)
        # Warm glowing emissive amber summit beacon lantern (vb_lamp, lights=0 -> glows brightly at night!)
        m.box("vb_lamp", px - 0.22, deck_y + 1.40, pz - 0.22, px + 0.22, deck_y + 1.88, pz + 0.22, 1.0, 1.0)
        # Dark iron corner bars + peaked stone lantern roof cap
        for ox in (-0.23, 0.23):
            for oz in (-0.23, 0.23):
                m.box("vb_bark", px + ox - 0.035, deck_y + 1.40, pz + oz - 0.035,
                      px + ox + 0.035, deck_y + 1.90, pz + oz + 0.035, 0.15, 0.4)
        m.box("vb_bark", px - 0.30, deck_y + 1.88, pz - 0.30, px + 0.30, deck_y + 1.98, pz + 0.30, 0.35, 0.15)
        m.box("sp_wall_a", px - 0.20, deck_y + 1.98, pz - 0.20, px + 0.20, deck_y + 2.12, pz + 0.20, 0.25, 0.18)

    # 7. Outer crenellated battlements around the curved south/west/east turret rim
    for i in range(12):
        ang = (i + 0.5) * 2.0 * math.pi / 12.0
        bx = cx + math.sin(ang) * 2.48
        bz = cz + math.cos(ang) * 2.48
        if bz < cz - 1.40 and abs(bx - cx) < 2.20:
            continue
        m.box("sp_wall_a", bx - 0.34, deck_y, bz - 0.34, bx + 0.34, deck_y + 0.48, bz + 0.34, 0.4, 0.4)
        m.box("vb_cobble", bx - 0.38, deck_y + 0.48, bz - 0.38, bx + 0.38, deck_y + 0.58, bz + 0.38, 0.35, 0.35)

    # 8. Flush stone causeway deck connecting turret stairwell north to the Sea Overlook balustrade + inlaid compass medallion!
    m.box("vb_cobble", cx - 2.05, y - 0.45, cz - 4.78, cx + 2.05, deck_y, wz0 + 0.02, 2.0, 1.3)
    m.solid(cx, cz - 3.65, deck_y + 0.006, [(0.86, 0.0), (0.83, 0.018)], "sp_wall_a", "vb_compass", n=16, cap_uv_scale=0.490)
    for sx in (cx - 1.72, cx + 1.72):
        m.box("sp_wall_a", sx - 0.26, y - 4.50, cz - 4.76, sx + 0.26, y + 0.26, wz0 - 0.05, 0.4, 1.6)
        m.box("vb_cobble", sx - 0.30, y + 0.26, cz - 4.80, sx + 0.30, y + 0.40, wz0 - 0.02, 0.4, 0.4)
        m.box("sp_wall_a", sx - 0.34, y - 2.80, cz - 4.65, sx + 0.34, y - 0.15, cz - 3.45, 0.5, 1.2)


def stamp_woodland_cottage(m: MeshBuilder, cx: float, cz: float, y: float):
    """Full-frame Storybook Woodland Healer Cottage: crisp light-stone chimney shaft, terracotta ridge tiles, unbroken 2px window mullions & zero green ridge leaks!"""
    x0, x1 = cx - 2.6, cx + 2.6
    z0, z1 = cz - 1.45, cz + 1.45
    # Broad dark AO shadow behind cottage sealing cliff-to-roof seam (ZERO green grass dots peeking behind roof ridge!)
    m.flat("vb_root", x0 - 0.65, z0 - 1.45, x1 + 0.65, z1 - 0.05, y + 0.025)
    m.box("vb_sandstone", x0 - 0.08, y, z0 - 0.08, x1 + 0.08, y + 0.36, z1 + 0.08, 2.2, 0.25)
    m.flat("vb_sandstone", x0 - 0.12, z1, x1 + 0.12, z1 + 0.65, y + 0.028, (0, 0, 2.6, 0.35))
    m.box("vb_plaster", x0, y + 0.34, z0, x1, y + 2.18, z1, 2.0, 1.0)
    for tx in (x0, cx - 0.98, cx + 0.98, x1):
        m.box("vb_sandstone", tx - 0.17, y, z1 - 0.06, tx + 0.17, y + 0.34, z1 + 0.16, 0.3, 0.3)
        m.box("vb_bark", tx - 0.11, y + 0.34, z1 - 0.04, tx + 0.11, y + 2.22, z1 + 0.11, 0.2, 0.8)
    m.box("vb_bark", x0 - 0.06, y + 2.06, z1 - 0.04, x1 + 0.06, y + 2.24, z1 + 0.13, 2.0, 0.2)
    m.box("vb_sandstone", cx - 0.80, y, z1 + 0.02, cx + 0.80, y + 1.72, z1 + 0.16, 0.6, 0.7)
    m.box("vb_bark", cx - 0.58, y + 0.02, z1 + 0.08, cx + 0.58, y + 1.54, z1 + 0.20, 0.3, 0.5)
    m.box("vb_plank", cx - 0.44, y + 0.06, z1 + 0.14, cx + 0.44, y + 1.24, z1 + 0.24, 0.4, 0.5)
    m.box("vb_lamp", cx - 0.36, y + 1.30, z1 + 0.16, cx + 0.36, y + 1.52, z1 + 0.24, 1.0, 1.0)
    m.box("vb_sandstone", cx - 0.94, y, z1 + 0.12, cx + 0.94, y + 0.14, z1 + 0.72, 0.8, 0.35)
    m.quad("vb_roof", (cx, y + 2.86, z1 - 0.15), (cx - 1.18, y + 1.98, z1 + 0.74),
           (cx - 1.18, y + 1.98, z1 - 0.15), (cx, y + 2.86, z1 - 0.15), [(0, 0), (0, 1.0), (1.0, 1.0), (1.0, 0)])
    m.quad("vb_roof", (cx, y + 2.86, z1 - 0.15), (cx + 1.18, y + 1.98, z1 - 0.15),
           (cx + 1.18, y + 1.98, z1 + 0.74), (cx, y + 2.86, z1 - 0.15), [(0, 0), (1.0, 1.0), (0, 1.0), (0, 0)])
    m.quad("vb_bark", (cx, y + 2.88, z1 + 0.74), (cx - 1.20, y + 1.96, z1 + 0.74),
           (cx - 1.06, y + 1.92, z1 + 0.74), (cx, y + 2.74, z1 + 0.74), [(0, 0), (1, 0), (1, 0.2), (0, 0.2)])
    m.quad("vb_bark", (cx, y + 2.88, z1 + 0.74), (cx, y + 2.74, z1 + 0.74),
           (cx + 1.06, y + 1.92, z1 + 0.74), (cx + 1.20, y + 1.96, z1 + 0.74), [(0, 0), (0, 0.2), (1, 0.2), (1, 0)])
    m.box("vb_bark", cx - 1.02, y + 1.88, z1 + 0.56, cx + 1.02, y + 2.02, z1 + 0.74, 1.0, 0.2)
    m.tri("vb_plaster", (cx - 0.96, y + 2.00, z1 + 0.66), (cx + 0.96, y + 2.00, z1 + 0.66), (cx, y + 2.72, z1 + 0.66),
          [(0, 1), (1, 1), (0.5, 0)])
    for px in (cx - 0.88, cx + 0.88):
        m.box("vb_sandstone", px - 0.15, y, z1 + 0.44, px + 0.15, y + 0.34, z1 + 0.72, 0.3, 0.3)
        m.box("vb_bark", px - 0.09, y + 0.34, z1 + 0.48, px + 0.09, y + 1.94, z1 + 0.66, 0.2, 0.8)
    for wx in (cx - 1.80, cx + 1.80):
        m.box("vb_bark", wx - 0.48, y + 0.82, z1 + 0.02, wx + 0.48, y + 1.62, z1 + 0.12, 0.4, 0.4)
        # Exact centered UVs with 2px cross-mullion -> crisp unbroken window cross on BOTH left & right windows!
        m.quad("vb_lamp", (wx - 0.38, y + 1.52, z1 + 0.14), (wx - 0.38, y + 0.92, z1 + 0.14),
               (wx + 0.38, y + 0.92, z1 + 0.14), (wx + 0.38, y + 1.52, z1 + 0.14), [(0.02, 0.02), (0.02, 0.98), (0.98, 0.98), (0.98, 0.02)])
        m.box("vb_plank", wx - 0.52, y + 0.62, z1 + 0.06, wx + 0.52, y + 0.84, z1 + 0.32, 0.5, 0.2)
        m.flat("vb_fl_gold", wx - 0.48, z1 + 0.06, wx + 0.48, z1 + 0.34, y + 0.86, (0, 0, 1, 0.4))
    # Main pitched terracotta roof + TERRACOTTA RIDGE CAP TILES (NO vertical brown wood-slat ridge!)
    rx0, rx1, rz0, rz1 = x0 - 0.40, x1 + 0.40, z0 - 0.46, z1 + 0.34
    m.quad("vb_roof", (rx0, y + 3.40, cz), (rx0, y + 2.10, rz1), (rx1, y + 2.10, rz1), (rx1, y + 3.40, cz),
           [(0, 0), (0, 1.5), (3.4, 1.5), (3.4, 0)])
    m.quad("vb_roof", (rx1, y + 3.40, cz), (rx1, y + 2.10, rz0), (rx0, y + 2.10, rz0), (rx0, y + 3.40, cz),
           [(0, 0), (0, 1.5), (3.4, 1.5), (3.4, 0)])
    m.tri("vb_plaster", (x0, y + 2.12, z0), (x0, y + 2.12, z1), (x0, y + 3.38, cz), [(0, 1), (1, 1), (0.5, 0)])
    m.tri("vb_plaster", (x1, y + 2.12, z1), (x1, y + 2.12, z0), (x1, y + 3.38, cz), [(0, 1), (1, 1), (0.5, 0)])
    m.box("vb_roof", rx0 - 0.04, y + 3.30, cz - 0.14, rx1 + 0.04, y + 3.48, cz + 0.14, 3.0, 0.25)
    # ENTIRE chimney shaft & crown in cohesive warm buff sandstone (vb_sandstone) + crisp dark flue opening on top!
    m.box("vb_sandstone", x1 - 1.18, y + 2.55, cz - 0.52, x1 - 0.40, y + 3.88, cz + 0.18, 0.55, 0.95)
    m.box("vb_sandstone", x1 - 1.26, y + 3.86, cz - 0.60, x1 - 0.32, y + 4.04, cz + 0.26, 0.60, 0.22)
    m.flat("vb_portal", x1 - 1.06, cz - 0.40, x1 - 0.52, cz + 0.06, y + 4.05, (0.2, 0.2, 0.8, 0.8))


def stamp_celestia_windmill(m: MeshBuilder, cx: float, cz: float, y: float, tall_primary: bool = True, sail_deg: float = 34.0):
    """Tall graceful tapered hero windmills: forward-offset rotor hub (+0.40 tiles CLEAR of both roof eaves AND tower walls -> 0% clipping!), broad lattice sails & clear lower windows/doors!"""
    if tall_primary:
        m.flat("vb_root", cx - 1.80, cz - 1.60, cx + 1.80, cz + 1.70, y + 0.025)
        # Tall gracefully tapered 8-sided stone plinth + cream plaster tower (total height 3.72 -> majestic hero landmark!)
        m.solid(cx, cz, y, [(1.46, 0.0), (1.36, 0.60)], "vb_sandstone", "vb_sandstone", n=8)
        m.solid(cx, cz, y + 0.58, [(1.32, 0.0), (1.08, 1.05), (0.86, 2.08)], "vb_plaster", "vb_plaster", n=8)
        m.solid(cx, cz, y + 2.62, [(1.02, 0.0), (1.02, 0.14)], "vb_bark", "vb_plank", n=8)
        # Door & small side windows cleanly BELOW the swept sail arc!
        m.box("vb_bark", cx - 0.34, y + 0.04, cz + 1.08, cx + 0.34, y + 0.88, cz + 1.38, 0.4, 0.5)
        m.box("vb_lamp", cx - 0.86, y + 0.96, cz + 0.72, cx - 0.52, y + 1.32, cz + 1.00, 1.0, 1.0)
        m.box("vb_lamp", cx + 0.52, y + 0.96, cz + 0.72, cx + 0.86, y + 1.32, cz + 1.00, 1.0, 1.0)
        # Conical terracotta roof + finial (clean 16+ px forest headroom above finial in 16:9!)
        m.solid(cx, cz, y + 2.58, [(1.14, 0.0), (0.80, 0.34), (0.38, 0.66), (0.07, 0.88)], "vb_roof", "vb_roof", n=8)
        m.box("vb_bark", cx - 0.05, y + 3.42, cz - 0.05, cx + 0.05, y + 3.60, cz + 0.05, 0.1, 0.25)
        hy, hz, r_sail, w_sail = y + 2.42, cz + 1.38, 1.56, 0.50
        m.box("vb_bark", cx - 0.16, hy - 0.16, cz + 0.78, cx + 0.16, hy + 0.16, hz + 0.10, 0.3, 0.3)
    else:
        # Matching tall graceful cream-plaster & carved stone secondary mill (distinct sail angle, NO windows cluttering behind lower blades!)
        m.flat("vb_root", cx - 1.65, cz - 1.50, cx + 1.65, cz + 1.60, y + 0.025)
        m.solid(cx, cz, y, [(1.38, 0.0), (1.28, 0.56)], "vb_sandstone", "vb_sandstone", n=8)
        m.solid(cx, cz, y + 0.54, [(1.24, 0.0), (1.02, 1.00), (0.84, 1.96)], "vb_plaster", "vb_plaster", n=8)
        m.solid(cx, cz, y + 2.46, [(0.98, 0.0), (0.98, 0.12)], "vb_bark", "vb_plank", n=8)
        m.box("vb_bark", cx - 0.32, y + 0.04, cz + 1.02, cx + 0.32, y + 0.84, cz + 1.32, 0.4, 0.5)
        m.solid(cx, cz, y + 2.56, [(1.10, 0.0), (0.76, 0.34), (0.36, 0.66), (0.07, 0.88)], "vb_roof", "vb_roof", n=8)
        m.box("vb_bark", cx - 0.05, y + 3.40, cz - 0.05, cx + 0.05, y + 3.58, cz + 0.05, 0.1, 0.25)
        hy, hz, r_sail, w_sail = y + 2.34, cz + 1.32, 1.48, 0.48
        m.box("vb_bark", cx - 0.15, hy - 0.15, cz + 0.74, cx + 0.15, hy + 0.15, hz + 0.10, 0.3, 0.3)

    # Rotor hub cap + 4 crisp framed lattice sails projecting boldly in front of the tower & past its silhouette!
    m.box("vb_bark", cx - 0.22, hy - 0.22, hz - 0.04, cx + 0.22, hy + 0.22, hz + 0.26, 0.3, 0.3)
    for k in range(4):
        ang = math.radians(sail_deg + k * 90.0)
        ux, uy = math.cos(ang), math.sin(ang)
        px, py = -uy, ux
        r0, sw = 0.12, 0.068
        m.quad(
            "vb_bark",
            (cx + ux * r0 - px * sw, hy + uy * r0 - py * sw, hz + 0.20),
            (cx + ux * r_sail - px * sw, hy + uy * r_sail - py * sw, hz + 0.20),
            (cx + ux * r_sail + px * sw, hy + uy * r_sail + py * sw, hz + 0.20),
            (cx + ux * r0 + px * sw, hy + uy * r0 + py * sw, hz + 0.20),
            [(0, 0), (0, 1), (0.2, 1), (0.2, 0)],
        )
        sa, sb = 0.30, r_sail - 0.02
        m.quad(
            "vb_sail",
            (cx + ux * sa + px * 0.04, hy + uy * sa + py * 0.04, hz + 0.17),
            (cx + ux * sb + px * 0.04, hy + uy * sb + py * 0.04, hz + 0.17),
            (cx + ux * sb + px * (0.04 + w_sail), hy + uy * sb + py * (0.04 + w_sail), hz + 0.17),
            (cx + ux * sa + px * (0.04 + w_sail), hy + uy * sa + py * (0.04 + w_sail), hz + 0.17),
            [(0, 0), (0, 1.1), (1.0, 1.1), (1.0, 0)],
        )


def stamp_floaroma_gatehouse(m: MeshBuilder, x0: float, x1: float, z0: float, z1: float, y: float):
    """Full-frame Gen 5 Floaroma Route Gatehouse: boldly exposed carved sandstone arched portico projecting 1.8 tiles west (NO eave hiding it!), sealed roof-to-wall gable & full east wall inside 1024x576!"""
    zc = 0.5 * (z0 + z1)
    wmid = 0.5 * (x0 + x1)
    m.flat("vb_root", x0 - 1.75, z0 - 0.42, x1 + 0.45, z1 + 0.50, y + 0.025)
    m.box("vb_sandstone", x0 - 0.06, y, z0 - 0.06, x1 + 0.06, y + 0.42, z1 + 0.06, 2.5, 0.3)
    m.box("vb_plaster", x0, y + 0.40, z0, x1, y + 2.38, z1, 2.5, 1.0)
    for qx in (x0, x1):
        for qz in (z0, z1):
            m.box("vb_sandstone", qx - 0.24, y, qz - 0.24, qx + 0.24, y + 2.42, qz + 0.24, 0.4, 1.2)
    for tx in (x0 + 1.75, x1 - 1.75):
        m.box("vb_bark", tx - 0.10, y + 0.40, z1 - 0.02, tx + 0.10, y + 2.38, z1 + 0.10, 0.2, 0.8)

    # CLEAN, UNOCCLUDED, ZERO-SAWTOOTH CARVED SANDSTONE GATEWAY ARCHWAY FLUSH ON WEST WALL!
    # Every stone course stays strictly <= y+2.28 (cleanly BELOW the continuous straight west roof eave at y+2.36 -> ZERO roof sawtoothing!)
    # Wide (2.6-tile) tall crisp pixel-art dark-shadowed arched doorway sits on the OUTER west facade (x0-0.14) with slim flush sandstone arch trim so ZERO pilaster obscures the opening!
    m.flat("vb_sandstone", x0 - 2.60, zc - 2.00, x0 + 0.20, zc + 2.00, y + 0.042, (0, 0, 1.4, 2.0))
    # Crisp dark threshold sill flush at the base of the wide doorway
    m.box("vb_bark", x0 - 0.28, y + 0.02, zc - 1.32, x0 + 0.02, y + 0.08, zc + 1.32, 0.2, 1.2)
    # Slim flush carved warm-sandstone gateway arch surround (strictly <= y+2.28, cleanly meeting SW/NW corner quoins with ZERO gap!)
    m.box("vb_sandstone", x0 - 0.18, y, zc - 1.62, x0 + 0.04, y + 2.26, zc - 1.32, 0.25, 1.0)
    m.box("vb_sandstone", x0 - 0.18, y, zc + 1.32, x0 + 0.04, y + 2.26, zc + 1.62, 0.25, 1.0)
    m.box("vb_sandstone", x0 - 0.20, y + 1.98, zc - 1.66, x0 + 0.04, y + 2.28, zc + 1.66, 1.0, 0.22)
    m.box("vb_sandstone", x0 - 0.24, y + 1.92, zc - 0.30, x0 + 0.04, y + 2.30, zc + 0.30, 0.30, 0.28)
    # Wide (2.64-tile) unoccluded pixel-art dark-shadowed arched portal flush on outer west facade (x0-0.16) — unmistakably readable from plaza!
    m.quad("vb_portal", (x0 - 0.16, y + 2.00, zc - 1.32), (x0 - 0.16, y + 0.06, zc - 1.32),
           (x0 - 0.16, y + 0.06, zc + 1.32), (x0 - 0.16, y + 2.00, zc + 1.32),
           [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)])

    # Three 100% symmetrical south-facade windows with matching dark-oak frames, crisp 2px cross-mullions & wooden flowerboxes (ZERO olive-green lintel bleed!)
    for wx in (x0 + 0.94, wmid, x1 - 0.94):
        m.box("vb_bark", wx - 0.42, y + 0.84, z1 - 0.02, wx + 0.42, y + 1.76, z1 + 0.14, 0.4, 0.5)
        m.quad("vb_lamp", (wx - 0.34, y + 1.66, z1 + 0.16), (wx - 0.34, y + 0.94, z1 + 0.16),
               (wx + 0.34, y + 0.94, z1 + 0.16), (wx + 0.34, y + 1.66, z1 + 0.16), [(0.02, 0.02), (0.02, 0.98), (0.98, 0.98), (0.98, 0.02)])
        m.box("vb_plank", wx - 0.46, y + 0.64, z1 + 0.04, wx + 0.46, y + 0.86, z1 + 0.30, 0.5, 0.2)
        m.flat("vb_fl_mix", wx - 0.40, z1 + 0.04, wx + 0.40, z1 + 0.30, y + 0.88, (0, 0, 1, 0.4))

    # Crisp continuous hipped terracotta main roof (eaves cleanly at y+2.36 ABOVE the y+2.28 stone archway -> ZERO sawtooth intersection, clean tuned west-slope UVs!)
    rx0, rx1, rz0, rz1 = x0 - 0.22, x1 + 0.22, z0 - 0.28, z1 + 0.28
    m.quad("vb_roof", (rx0 + 0.72, y + 3.56, zc), (rx0, y + 2.36, rz1), (rx1, y + 2.36, rz1), (rx1 - 0.72, y + 3.56, zc),
           [(0, 0), (0, 1.4), (3.0, 1.4), (3.0, 0)])
    m.quad("vb_roof", (rx1 - 0.72, y + 3.56, zc), (rx1, y + 2.36, rz0), (rx0, y + 2.36, rz0), (rx0 + 0.72, y + 3.56, zc),
           [(0, 0), (0, 1.4), (3.0, 1.4), (3.0, 0)])
    m.tri("vb_roof", (rx0, y + 2.36, rz0), (rx0, y + 2.36, rz1), (rx0 + 0.72, y + 3.56, zc), [(0, 0.9), (1.2, 0.9), (0.6, 0)])
    m.tri("vb_roof", (rx1, y + 2.36, rz1), (rx1, y + 2.36, rz0), (rx1 - 0.72, y + 3.56, zc), [(0, 0.9), (1.2, 0.9), (0.6, 0)])
    m.box("vb_roof", rx0 + 0.70, y + 3.46, zc - 0.12, rx1 - 0.70, y + 3.62, zc + 0.12, 2.4, 0.2)
    m.box("vb_plaster", wmid - 0.88, y + 3.28, zc - 0.74, wmid + 0.88, y + 4.40, zc + 0.74, 1.2, 0.8)
    for cx_p in (wmid - 0.88, wmid + 0.88):
        m.box("vb_bark", cx_p - 0.09, y + 3.28, zc + 0.68, cx_p + 0.09, y + 4.42, zc + 0.80, 0.2, 0.8)
    m.quad("vb_lamp", (wmid - 0.54, y + 4.24, zc + 0.76), (wmid - 0.54, y + 3.62, zc + 0.76),
           (wmid + 0.54, y + 3.62, zc + 0.76), (wmid + 0.54, y + 4.24, zc + 0.76), [(0.02, 0.02), (0.02, 0.98), (0.98, 0.98), (0.98, 0.02)])
    m.quad("vb_roof", (wmid - 1.08, y + 5.10, zc), (wmid - 1.08, y + 4.36, zc + 0.94),
           (wmid + 1.08, y + 4.36, zc + 0.94), (wmid + 1.08, y + 5.10, zc), [(0, 0), (0, 0.8), (1.4, 0.8), (1.4, 0)])
    m.quad("vb_roof", (wmid + 1.08, y + 5.10, zc), (wmid + 1.08, y + 4.36, zc - 0.94),
           (wmid - 1.08, y + 4.36, zc - 0.94), (wmid - 1.08, y + 5.10, zc), [(0, 0), (0, 0.8), (1.4, 0.8), (1.4, 0)])
    m.box("vb_roof", wmid - 1.12, y + 5.04, zc - 0.10, wmid + 1.12, y + 5.18, zc + 0.10, 1.2, 0.2)


def stamp_stone_bridge(m: MeshBuilder, x0: float, x1: float, z0: float, z1: float, y: float, water_y: float):
    """Symmetric Open-Vault 3-Arch Limestone Gorge Bridge: BOTH left & right stone abutments grounded cleanly at waterline + ZERO horizontal water shadow seam!"""
    for bx in range(int(x0), int(x1)):
        m.flat("vb_cobble", bx, z0, bx + 1, z1, y, (0, 0, 0.5, 1.0))
    m.quad("sp_wall_a", (x0, y, z1), (x0, y - 0.62, z1), (x1, y - 0.62, z1), (x1, y, z1), [(0, 0), (0, 0.5), (3.5, 0.5), (3.5, 0)])
    # Mirror sturdy left & right outer stone abutment legs descending cleanly into the waterline on BOTH canyon walls!
    for ax0, ax1 in ((x0 - 0.04, x0 + 0.82), (x1 - 0.82, x1 + 0.04)):
        m.box("sp_wall_a", ax0, water_y - 0.25, z0 + 0.10, ax1, y - 0.02, z1 + 0.10, 0.5, 1.2)
    pier_xs = (x0 + 4.4, x1 - 4.4)
    for px in pier_xs:
        m.box("sp_wall_a", px - 0.52, water_y - 0.25, z0 + 0.12, px + 0.52, y - 0.02, z1 + 0.14, 0.5, 1.2)
        m.box("vb_cobble", px - 0.58, water_y - 0.05, z0 + 0.06, px + 0.58, water_y + 0.42, z1 + 0.22, 0.6, 0.4)
        m.flat("vb_ripple", px - 0.86, z1 - 0.35, px + 0.86, z1 + 0.64, water_y + 0.032)
    spans = [(x0 + 0.78, pier_xs[0] - 0.48), (pier_xs[0] + 0.48, pier_xs[1] - 0.48), (pier_xs[1] + 0.48, x1 - 0.78)]
    for sa, sb in spans:
        sm = 0.5 * (sa + sb)
        m.tri("sp_wall_a", (sa, y - 0.60, z1 + 0.02), (sa, y - 1.50, z1 + 0.02), (sa + 1.10, y - 0.60, z1 + 0.02), [(0, 0), (0, 0.6), (0.6, 0)])
        m.tri("sp_wall_a", (sb - 1.10, y - 0.60, z1 + 0.02), (sb, y - 1.50, z1 + 0.02), (sb, y - 0.60, z1 + 0.02), [(0, 0), (0.6, 0.6), (0.6, 0)])
        m.box("sp_wall_a", sm - 0.22, y - 0.72, z1 - 0.02, sm + 0.22, y - 0.18, z1 + 0.06, 0.25, 0.35)
    m.box("sp_wall_a", x0, y, z0 + 0.02, x1, y + 0.64, z0 + 0.34, 3.0, 0.4)
    m.box("vb_cobble", x0 - 0.04, y + 0.64, z0 - 0.02, x1 + 0.04, y + 0.76, z0 + 0.38, 3.0, 0.25)
    m.box("vb_cobble", x0 - 0.04, y, z1 - 0.26, x1 + 0.04, y + 0.16, z1 + 0.04, 3.0, 0.18)
    for px in (x0 + 0.22, x1 - 0.22):
        for pz, ph in ((z0 + 0.18, 0.88), (z1 - 0.16, 0.50)):
            m.box("sp_wall_a", px - 0.34, water_y - 0.20, pz - 0.34, px + 0.34, y + ph, pz + 0.34, 0.4, 1.5)
            m.box("vb_cobble", px - 0.38, y + ph, pz - 0.38, px + 0.38, y + ph + 0.12, pz + 0.38, 0.4, 0.4)
            m.box("vb_bark", px - 0.075, y + ph + 0.12, pz - 0.075, px + 0.075, y + ph + 0.66, pz + 0.075, 0.15, 0.4)
            m.box("vb_lamp", px - 0.23, y + ph + 0.66, pz - 0.23, px + 0.23, y + ph + 1.14, pz + 0.23, 1.0, 1.0)
            m.box("vb_bark", px - 0.29, y + ph + 1.14, pz - 0.29, px + 0.29, y + ph + 1.26, pz + 0.29, 0.3, 0.2)


def stamp_wood_bridge(m: MeshBuilder, x0: float, x1: float, z0: int, z1: int, y: float, water_y: float):
    """Sealed Timber Brook Bridge: overlapped stone approaches (ZERO green approach bleed!), dark structural south deck fascia beam clearly separating rail posts from submerged pilings, ZERO boxy water step!"""
    steps = int(round(x1 - x0))
    for i in range(steps):
        xa = x0 + i * (x1 - x0) / steps
        xb = x0 + (i + 1) * (x1 - x0) / steps
        m.flat("vb_plank", xa - 0.04, z0 - 0.06, xb + 0.04, z1 + 0.06, y + 0.02, (0, 0, 0.25, 1.0))
    # Wide overlapped stone approach slabs sealing deck-to-road transitions cleanly (ZERO green pixel bleed!)
    for ex in (x0, x1):
        m.box("vb_sandstone", ex - 0.38, y - 0.24, z0 - 0.12, ex + 0.38, y + 0.01, z1 + 0.12, 0.4, 0.6)
    # Bold dark horizontal timber fascia girder beam clearly separating upper handrail posts from lower submerged water pilings!
    m.box("vb_bark", x0 - 0.12, y - 0.30, z1 - 0.08, x1 + 0.12, y + 0.04, z1 + 0.16, 1.8, 0.35)
    m.quad("vb_bark", (x1, y, z0 - 0.06), (x1, y - 0.26, z0 - 0.06), (x0, y - 0.26, z0 - 0.06), (x0, y, z0 - 0.06), [(0, 0), (0, 0.3), (1.5, 0.3), (1.5, 0)])
    for si, sz in enumerate((z0 + 0.08, z1 - 0.06)):
        rail_h = 0.50 if si == 0 else 0.28
        m.box("vb_bark", x0, y + rail_h, sz - 0.05, x1, y + rail_h + 0.10, sz + 0.05, 1.5, 0.2)
        for px in (x0, x0 + 1.25, x1 - 1.25, x1):
            in_water = (x0 + 0.5 < px < x1 - 0.5)
            # Upper handrail post terminates cleanly ON TOP of the fascia beam; submerged piling supports the beam FROM UNDERNEATH!
            m.box("vb_bark", px - 0.12, y + 0.02, sz - 0.12, px + 0.12, y + rail_h + 0.22, sz + 0.12, 0.25, 0.4)
            m.flat("vb_rings", px - 0.13, sz - 0.13, px + 0.13, sz + 0.13, y + rail_h + 0.23)
            if si == 1 and in_water:
                pz_p = z1 + 0.10
                m.box("vb_bark", px - 0.16, water_y - 0.22, pz_p - 0.16, px + 0.16, y - 0.26, pz_p + 0.16, 0.25, 0.5)
                m.flat("vb_ripple", px - 0.34, pz_p - 0.32, px + 0.34, pz_p + 0.36, water_y + 0.032)


def stamp_terrace_stairs(m: MeshBuilder, x0: float, x1: float, z0: float, z1: float, y_hi: float, y_lo: float):
    """Chunky solid odd-width stepped wooden stairs aligned flush to BDHC slope (y_hi at z0 -> y_lo at z1) with stone/timber retaining cheeks!"""
    steps = 4
    for i in range(steps):
        t0, t1 = i / steps, (i + 1) / steps
        za, zb = z0 + t0 * (z1 - z0), z0 + t1 * (z1 - z0) + 0.02
        ys = y_hi - t0 * (y_hi - y_lo)
        yn = y_hi - t1 * (y_hi - y_lo) - 0.04
        m.box("vb_plank", x0, yn, za - 0.02, x1, ys, zb, 0.45, 0.25)
        m.quad("vb_bark", (x0, ys - 0.03, zb + 0.005), (x0, yn, zb + 0.005), (x1, yn, zb + 0.005), (x1, ys - 0.03, zb + 0.005),
               [(0, 0), (0, 0.28), (1.0, 0.28), (1.0, 0)])
    # Flush stone threshold sill at foot of stairs sealing cleanly to lower road
    m.box("vb_sandstone", x0 - 0.04, y_lo - 0.08, z1 - 0.02, x1 + 0.04, y_lo + 0.02, z1 + 0.16, 1.2, 0.2)
    # Tall solid timber-and-stone side stringers masking 100% of cliff edges on both sides!
    for sx in (x0 - 0.34, x1):
        m.box("vb_sandstone", sx, y_lo - 0.08, z0 - 0.08, sx + 0.34, y_hi + 0.14, z1 + 0.10, 0.3, 0.6)
        m.box("vb_bark", sx - 0.03, y_hi + 0.14, z0 - 0.10, sx + 0.37, y_hi + 0.22, z1 + 0.12, 0.3, 0.2)


def stamp_waterfall(m: MeshBuilder, x0: float, x1: float, z: float, high: float, low: float, cliff_top: float, water_mat: str = "vb_stream"):
    left, right = x0 + 0.24, x1 - 0.24
    m.flat(water_mat, left - 0.05, max(0.0, z - 6.0), right + 0.05, z - 0.04, high, (0, 0, (right - left) * 0.4, 1.8))
    m.flat("vb_eddy", left + 0.02, z - 0.65, right - 0.02, z + 0.08, high + 0.020, (0, 1, 1, 0))
    profile = [
        (-0.26, high + 0.016, 0.00),
        (0.08, high + 0.04, 0.18),
        (0.46, high - 0.45, 0.38),
        (0.84, (high + low) * 0.50, 0.66),
        (1.18, low, 1.00),
    ]
    for (d, hy, v), (d2, hy2, v2) in itertools.pairwise(profile):
        m.quad(
            "vb_falls",
            (left, hy, z + d), (left, hy2, z + d2), (right, hy2, z + d2), (right, hy, z + d),
            [(0, v), (0, v2), (1, v2), (1, v)],
        )
    for a, b in [(x0 - 0.04, left + 0.08), (right - 0.08, x1 + 0.04)]:
        m.quad("vb_cliff", (a, cliff_top - 0.02, z + 0.02), (a, low - 0.08, z + 0.94),
               (b, low - 0.08, z + 0.94), (b, cliff_top - 0.02, z + 0.02),
               [(0.04, 0.28), (0.04, 0.92), (0.28, 0.92), (0.28, 0.28)])
    m.quad(
        "vb_foam",
        (left - 0.08, low + 1.15, z + 1.12), (left - 0.08, low + 0.02, z + 1.74),
        (right + 0.08, low + 0.02, z + 1.74), (right + 0.08, low + 1.15, z + 1.12),
        [(0, 0), (0, 1), (1.0, 1), (1.0, 0)],
    )
    m.flat("vb_eddy", left - 0.14, z + 1.12, right + 0.14, z + 3.45, low + 0.028)


# =============================================================================
# ROUTE LAYOUT, COMPILATION & VERIFICATION
# =============================================================================

def field_animations(animations: dict) -> bytes:
    header, btnf, files = narc.read_files(ANIMATIONS)
    table = files[0]
    count = int.from_bytes(table[:4], "little")
    assert len(table) == 4 + count * 52 and len(files) == count + 1
    built = {}
    for name, (frames, ticks, member) in animations.items():
        assert name.startswith("vb_") and len(name) <= 16 and 1 < frames < 18
        seq = b"".join(bytes((i, ticks - 1)) for i in range(frames))
        built[name] = (name.encode().ljust(16, b"\0") + seq.ljust(36, b"\xff"), member)
    entries, members = [], []
    seen_vb = set()
    for i, member in enumerate(files[1:]):
        entry = table[4 + i * 52 : 4 + (i + 1) * 52]
        name = entry[:16].rstrip(b"\0").decode("latin1")
        if name.startswith("vb_"):
            if name in built:
                e_new, m_new = built[name]
                entries.append(e_new)
                members.append(m_new)
                seen_vb.add(name)
        else:
            entries.append(entry)
            members.append(member)
    for name, (e_new, m_new) in built.items():
        if name not in seen_vb:
            entries.append(e_new)
            members.append(m_new)
    table = len(entries).to_bytes(4, "little") + b"".join(entries)
    return narc.build(header, btnf, [table, *members])


def pack_perms(perm_grid) -> bytes:
    buf = bytearray()
    for z in range(32):
        for x in range(32):
            buf.extend(struct.pack("<H", perm_grid[z][x]))
    return bytes(buf)


def build_bdhc_from_grid(th, extra_slopes=None) -> bytes:
    return mapdata.write_bdhc(mapdata.build_bdhc(merge_non_overlapping_bdhc(th, extra_slopes or [])))


def build_verity_bluffs(write: bool = True, check: bool = True):
    texset_blob, mat_defs, packed_anims, vram_bytes = vb_tex.pack()
    print(f"Packed map_texture_set_083: {len(mat_defs)} mats, {len(packed_anims)} animated water layers, VRAM={vram_bytes} B / 131072 B")

    elev = [[0.5 for _ in range(W)] for _ in range(H)]
    surf = [["sea" for _ in range(W)] for _ in range(H)]
    tgrass = [[False for _ in range(W)] for _ in range(H)]
    flower = [[None for _ in range(W)] for _ in range(H)]
    solid = [[True for _ in range(W)] for _ in range(H)]

    def rect(x0, z0, x1, z1, e=None, s=None, tg=None, fl=None, sol=None):
        for z in range(max(0, z0), min(H, z1)):
            for x in range(max(0, x0), min(W, x1)):
                if e is not None:
                    elev[z][x] = e
                if s is not None:
                    surf[z][x] = s
                if tg is not None:
                    tgrass[z][x] = tg
                if fl is not None:
                    flower[z][x] = fl
                if sol is not None:
                    solid[z][x] = sol

    # =========================================================================
    # ZONE 1 (x=0..31 -> MAP_682)
    # =========================================================================
    rect(4, 0, 32, 16, e=5.0, s="grass", sol=False)
    rect(5, 16, 32, 18, e=5.0, s="grass", sol=False)
    rect(6, 18, 32, 20, e=5.0, s="grass", sol=False)
    rect(7, 20, 32, 21, e=5.0, s="grass", sol=False)
    rect(20, 21, 24, 22, e=5.0, s="grass", sol=False)
    rect(27, 21, 30, 22, e=5.0, s="grass", sol=False)
    rect(3, 15, 5, 19, e=2.6, s="grass", sol=True)
    rect(4, 19, 6, 21, e=2.6, s="grass", sol=True)
    rect(4, 0, 32, 6, e=8.0, s="grass", sol=True)
    rect(13, 21, 16, 27, e=5.0, s="cobble", sol=True)
    rect(12, 18, 17, 21, e=5.0, s="cobble", sol=False)  # Flush stone under BOTH balustrade-to-pier corners -> ZERO green grass gap!
    rect(13, 21, 16, 23, e=5.0, s="cobble", sol=False)
    rect(8, 15, 19, 20, e=5.0, s="cobble", sol=False)
    rect(19, 15, 26, 18, e=5.0, s="road", sol=False)
    rect(24, 16, 32, 19, e=5.0, s="road", sol=False)
    # Organic scalloped Zone 1 tall-grass meadows (asymmetric curved lobes, zero rectangular boxes or singletons!)
    for gx, gz in [
        (14, 8), (15, 8), (16, 8),
        (12, 9), (13, 9), (14, 9), (15, 9), (16, 9), (17, 9), (18, 9),
        (13, 10), (14, 10), (15, 10), (17, 10), (18, 10), (19, 10),
        (17, 11), (18, 11),
        (27, 9), (28, 9), (26, 10), (27, 10), (28, 10), (29, 10), (27, 11), (28, 11),
    ]:
        tgrass[gz][gx] = True
    for gx, gz, fl in [
        (7, 10, "vb_fl_gold"), (8, 10, "vb_fl_mix"), (9, 10, "vb_fl_gold"),
        (8, 11, "vb_fl_blue"), (9, 11, "vb_fl_mix"),
        (16, 10, "vb_fl_mix"), (16, 11, "vb_fl_gold"),
        (20, 18, "vb_fl_mix"), (21, 18, "vb_fl_pink"), (22, 18, "vb_fl_mix"),
        (20, 19, "vb_fl_gold"), (21, 19, "vb_fl_mix"), (22, 19, "vb_fl_gold"), (23, 19, "vb_fl_blue"),
        (27, 19, "vb_fl_mix"), (28, 19, "vb_fl_gold"),
    ]:
        flower[gz][gx] = fl

    # =========================================================================
    # ZONE 2 (x=32..63 -> MAP_683): Equalized Twin Waterfalls & Symmetric 3-Arch Bridge
    # =========================================================================
    # Symmetric left & right gorge banks under & south of the 3-arch bridge -> BOTH stone abutments stand cleanly at waterline!
    rect(32, 0, 41, 22, e=5.0, s="grass", sol=False)
    rect(55, 0, 64, 22, e=5.0, s="grass", sol=False)
    rect(54, 9, 55, 14, e=5.0, s="grass", sol=False)
    rect(32, 22, 41, 28, e=5.0, s="grass", sol=True)
    rect(55, 22, 64, 28, e=5.0, s="grass", sol=True)
    rect(32, 0, 41, 6, e=8.0, s="grass", sol=True)
    rect(55, 0, 64, 6, e=8.0, s="grass", sol=True)
    rect(41, 0, 55, 7, e=7.8, s="grass", sol=True)
    rect(41, 7, 55, 26, e=2.6, s="river", sol=True)
    rect(54, 9, 55, 14, e=5.0, s="grass", sol=False)
    rect(41, 26, 55, 32, e=0.5, s="sea", sol=True)
    rect(32, 16, 38, 19, e=5.0, s="road", sol=False)
    rect(38, 15, 41, 19, e=5.0, s="cobble", sol=False)
    rect(55, 15, 58, 19, e=5.0, s="cobble", sol=False)
    rect(58, 15, 64, 18, e=5.0, s="road", sol=False)
    rect(41, 15, 55, 19, sol=False)
    # Organic scalloped Zone 2 tall-grass patches tucked off-path
    for gx, gz in [
        (34, 8), (35, 8),
        (33, 9), (34, 9), (35, 9), (36, 9),
        (33, 10), (34, 10), (35, 10), (36, 10), (37, 10),
        (35, 11), (36, 11),
        (58, 9), (59, 9),
        (57, 10), (58, 10), (59, 10), (60, 10),
        (58, 11), (59, 11), (60, 11), (61, 11),
        (59, 12), (60, 12),
    ]:
        tgrass[gz][gx] = True
    for gx, gz, fl in [
        (34, 19, "vb_fl_pink"), (35, 19, "vb_fl_mix"), (36, 19, "vb_fl_blue"),
        (35, 20, "vb_fl_gold"), (36, 20, "vb_fl_mix"), (37, 20, "vb_fl_gold"),
        (57, 19, "vb_fl_gold"), (58, 19, "vb_fl_mix"), (59, 19, "vb_fl_pink"),
        (58, 20, "vb_fl_mix"), (59, 20, "vb_fl_gold"), (60, 20, "vb_fl_gold"),
    ]:
        flower[gz][gx] = fl

    # =========================================================================
    # ZONE 3 (x=64..95 -> MAP_684)
    # =========================================================================
    rect(64, 0, 96, 23, e=5.0, s="aut_grass", sol=False)
    # Step eastern south bluff edge smoothly at x=93..96 so bluff rim aligns cleanly across chunk seam to Zone 4!
    rect(93, 23, 96, 24, e=5.0, s="mix_grass", sol=False)
    rect(64, 0, 96, 6, e=8.0, s="aut_grass", sol=True)
    rect(86, 6, 89, 11, e=4.3, s="brook", sol=True)
    rect(85, 10, 88, 19, e=4.3, s="brook", sol=True)
    rect(84, 18, 87, 24, e=4.3, s="brook", sol=True)
    rect(64, 15, 74, 18, e=5.0, s="road", sol=False)
    rect(72, 14, 85, 17, e=5.0, s="road", sol=False)
    rect(75, 12, 82, 16, e=5.0, s="sandstone", sol=False)
    rect(84, 14, 96, 17, e=5.0, s="road", sol=False)
    # Alpha-feathered autumn leaf drifts drawn cleanly OVER turf (ZERO hard sunken 90° bevel!)
    leaf_core = {
        (66, 9), (67, 9), (68, 9), (66, 10), (67, 10), (68, 10),
        (73, 18), (74, 18), (75, 18), (73, 19), (74, 19), (75, 19),
    }
    leaf_scatter = {
        (65, 9), (65, 10), (66, 8), (67, 8), (68, 8), (69, 9), (69, 10), (66, 11), (67, 11), (68, 11),
        (72, 18), (72, 19), (73, 17), (74, 17), (75, 17), (76, 18), (76, 19), (73, 20), (74, 20), (75, 20),
        # Soft autumn-to-Floaroma transition leaf scatter straddling the biome curve
        (91, 12), (92, 12), (93, 11), (94, 12), (92, 17), (93, 18), (94, 18), (95, 17), (96, 18), (97, 17),
    }
    # Organic scalloped autumn tall-grass patches — keeping Great Ball clearing (71, 19) 100% open & visible!
    for gx, gz in [
        (66, 18), (67, 18), (68, 18),
        (65, 19), (66, 19), (67, 19), (68, 19), (69, 19),
        (66, 20), (67, 20), (68, 20),
        (67, 21), (68, 21),
        (78, 18), (79, 18), (80, 18),
        (77, 19), (78, 19), (79, 19), (80, 19), (81, 19),
        (79, 20), (80, 20), (81, 20),
        (79, 21), (80, 21),
    ]:
        tgrass[gz][gx] = True
    for gx, gz, fl in [
        (71, 19, "vb_fl_gold"), (70, 19, "vb_fl_gold"), (71, 20, "vb_fl_mix"),
        (82, 12, "vb_fl_gold"), (83, 12, "vb_fl_gold"), (83, 13, "vb_fl_gold"),
        (91, 8, "vb_fl_gold"), (92, 8, "vb_fl_gold"), (91, 9, "vb_fl_gold"), (92, 9, "vb_fl_mix"), (93, 9, "vb_fl_gold"), (92, 10, "vb_fl_gold"),
        (89, 18, "vb_fl_gold"), (90, 18, "vb_fl_gold"), (90, 19, "vb_fl_mix"),
        (93, 19, "vb_fl_mix"), (94, 19, "vb_fl_gold"), (94, 20, "vb_fl_mix"), (95, 19, "vb_fl_mix"), (95, 20, "vb_fl_pink"),
        (96, 19, "vb_fl_mix"), (96, 20, "vb_fl_gold"), (97, 20, "vb_fl_mix"),
    ]:
        flower[gz][gx] = fl

    # =========================================================================
    # ZONE 4 (x=96..127 -> MAP_685): Walkable Windmill Overlook Terrace & Exposed Arched Gatehouse
    # =========================================================================
    rect(96, 0, 128, 24, e=5.0, s="grass", sol=False)
    rect(96, 0, 128, 5, e=5.0, s="grass", sol=True)
    # Staggered western corner on the Windmill Terrace cliff so it doesn't cut a ruler-straight seam at x=96!
    rect(96, 0, 128, 10, e=6.0, s="grass", sol=True)
    rect(97, 10, 128, 12, e=6.0, s="grass", sol=True)
    # Real walkable 3-wide odd-width Scenic Windmill Overlook Terrace between the two turning windmills!
    rect(107, 9, 110, 12, e=6.0, s="sandstone", sol=False)
    rect(106, 9, 107, 11, e=6.0, s="grass", sol=False)
    rect(110, 9, 111, 11, e=6.0, s="grass", sol=False)
    # Block stair side-stringer flank tiles at lz=12 so player climbs strictly up the 3-wide stairs (lx=11..13)!
    solid[12][106] = True
    solid[12][110] = True
    # Smooth curved road across the chunk seam (x=96..99 eases 1 tile north smoothly away from x=96!)
    rect(96, 14, 100, 17, e=5.0, s="road", sol=False)
    rect(98, 13, 111, 16, e=5.0, s="road", sol=False)
    rect(110, 14, 116, 17, e=5.0, s="road", sol=False)
    rect(114, 16, 118, 20, e=5.0, s="road", sol=False)
    # Continuous seamless sandstone plaza running uninterrupted right under the entire Gatehouse portico (ZERO green grass seam hole!)
    rect(113, 17, 122, 21, e=5.0, s="sandstone", sol=False)
    rect(121, 15, 128, 23, e=5.0, s="grass", sol=True)
    rect(119, 17, 122, 21, e=5.0, s="sandstone", sol=False)
    rect(121, 17, 122, 21, sol=True)
    rect(123, 0, 128, 15, e=5.0, s="grass", sol=True)
    rect(123, 23, 128, 24, e=5.0, s="grass", sol=True)

    # Organic curved Autumn-to-Floaroma meadow biome transition straddling x=91..100 (ZERO straight vertical chunk cut!)
    for gz in range(H):
        curve = int(round(1.6 * math.sin(gz * 0.42 + 0.5)))
        for gx in range(90, 101):
            if surf[gz][gx] not in ("aut_grass", "grass", "mix_grass"):
                continue
            x_rel = gx + curve
            if x_rel <= 92:
                surf[gz][gx] = "aut_grass"
            elif x_rel <= 97:
                surf[gz][gx] = "mix_grass"
            else:
                surf[gz][gx] = "grass"

    # Organic scalloped Zone 4 Floaroma tall-grass meadow (well east of biome seam, irregular curved lobes!)
    for gx, gz in [
        (100, 17), (101, 17),
        (98, 18), (99, 18), (100, 18), (101, 18), (102, 18),
        (99, 19), (100, 19), (101, 19), (102, 19), (103, 19),
        (99, 20), (100, 20), (101, 20), (102, 20),
        (100, 21), (101, 21),
    ]:
        tgrass[gz][gx] = True
    for gx, gz, fl in [
        (107, 18, "vb_fl_pink"), (108, 18, "vb_fl_mix"), (109, 18, "vb_fl_gold"), (110, 18, "vb_fl_mix"), (111, 18, "vb_fl_blue"),
        (106, 19, "vb_fl_pink"), (107, 19, "vb_fl_mix"), (108, 19, "vb_fl_gold"), (109, 19, "vb_fl_mix"),
        (110, 19, "vb_fl_blue"), (111, 19, "vb_fl_mix"), (112, 19, "vb_fl_pink"),
        (107, 20, "vb_fl_mix"), (108, 20, "vb_fl_blue"), (109, 20, "vb_fl_mix"), (110, 20, "vb_fl_gold"), (111, 20, "vb_fl_mix"),
        (108, 21, "vb_fl_gold"), (109, 21, "vb_fl_mix"), (110, 21, "vb_fl_pink"), (111, 21, "vb_fl_mix"),
        (108, 22, "vb_fl_pink"), (109, 22, "vb_fl_blue"), (110, 22, "vb_fl_mix"),
        (117, 14, "vb_fl_mix"), (118, 14, "vb_fl_pink"), (117, 15, "vb_fl_blue"), (118, 15, "vb_fl_mix"),
        (114, 21, "vb_fl_pink"), (115, 21, "vb_fl_mix"), (116, 21, "vb_fl_gold"), (117, 21, "vb_fl_mix"),
        (115, 22, "vb_fl_mix"), (116, 22, "vb_fl_blue"),
        # Scenic Windmill Overlook Terrace wildflower wings
        (100, 10, "vb_fl_gold"), (106, 9, "vb_fl_pink"), (106, 10, "vb_fl_mix"),
        (110, 9, "vb_fl_gold"), (110, 10, "vb_fl_blue"), (117, 11, "vb_fl_pink"),
    ]:
        flower[gz][gx] = fl

    for z in range(H):
        for x in range(W):
            if surf[z][x] in ("sea", "river", "brook") and not (41 <= x < 55 and 15 <= z < 19) and not (84 <= x < 89 and 14 <= z < 17):
                solid[z][x] = True

    rect(76, 8, 82, 13, sol=True)
    rect(101, 8, 106, 12, sol=True)
    rect(112, 8, 117, 13, sol=True)

    # =========================================================================
    # CURATED PROPS — SIGHTLINE-CLEAN FOREGROUND, ZERO COLLISIONS, ZERO OVERLAPS!
    # =========================================================================
    boulders = [
        (6, 13, 1.00), (9, 7, 0.94), (22, 7, 0.95), (29, 7, 0.90),
        (33, 13, 0.92), (38, 7, 0.90), (57, 7, 0.94), (62, 13, 0.95),
        # Low foreground coastal boulders replacing south sightline-blocking trees
        (33, 20, 0.76), (62, 20, 0.78),
        (65, 13, 0.92), (73, 7, 0.90), (83, 7, 0.92),
        (71, 21, 0.78), (82, 21, 0.76), (92, 21, 0.80),
        (95.25, 11.20, 0.86, 96, 11), (98, 22, 0.78), (120, 13, 0.86), (105, 21, 0.82), (111, 22, 0.78),
    ]
    for b in boulders:
        bx, bz = b[0], b[1]
        ix, iz = int(math.floor(bx)), int(math.floor(bz))
        solid[iz][ix] = True
        if bx != ix and ix + 1 < W:
            solid[iz][ix + 1] = True

    lamps = [
        (8.4, 19.4, True, False), (12.3, 19.4, True, False), (16.7, 19.4, True, False), (24.5, 19.6, False, False),
        (74.4, 13.1, False, True), (82.6, 13.1, False, True),
        # Odd-width symmetric terrace lanterns flanking the 3-wide Windmill Overlook stairs!
        (106.5, 11.45, False, True), (110.5, 11.45, False, True),
        # Zone 4 Gatehouse: generous 1.2-tile breathing room west of portico (ZERO cramped lantern!)
        (113.4, 16.4, False, True), (116.2, 16.2, False, True),
    ]
    for lx_g, lz_g, _, _ in lamps:
        ix, iz = int(math.floor(lx_g)), int(round(lz_g))
        if 0 <= ix < W and 0 <= iz < H and surf[iz][ix] not in ("road", "cobble", "sandstone"):
            solid[iz][ix] = True
    # Ensure both Windmill Terrace cliff-edge lantern tiles stay blocked so player descends strictly via stairs
    solid[11][106] = True
    solid[11][110] = True

    benches = [
        (9.6, 14.1),
        (21.5, 14.1),
        (71.6, 13.2),
        (103.6, 17.2),
        # Scenic Windmill Overlook Terrace bench centered between both giant windmills!
        (108.5, 8.35),
    ]
    for bx_g, bz_g in benches:
        for dx in (-1, 0, 1):
            ix, iz = int(round(bx_g)) + dx, int(round(bz_g))
            if 0 <= ix < W and 0 <= iz < H and surf[iz][ix] not in ("road", "cobble", "sandstone"):
                solid[iz][ix] = True

    mushrooms = [
        (10.5, 7.6, 0.95), (23.4, 7.6, 0.92),
        (37.2, 7.8, 0.94), (58.4, 7.8, 0.92),
        (34.4, 20.6, 0.86), (61.2, 20.6, 0.86),
        (72.2, 7.8, 0.96), (82.8, 8.2, 0.92),
        # Foreground mushroom clusters replacing south trees along Zones 3 & 4
        (72.4, 21.4, 0.88), (83.2, 21.3, 0.86), (93.6, 21.4, 0.88),
        (96.6, 12.2, 0.88), (99.4, 22.3, 0.86), (106.2, 21.6, 0.86), (112.4, 22.4, 0.88),
        (99.2, 12.6, 0.90), (118.4, 13.8, 0.90),
    ]

    trees: list[tuple[float, float, bool, bool]] = []

    def add_row(x0: float, x1: float, z: float, autumn: bool = False, step: float = 2.3):
        tx, k = float(x0), 0
        while tx <= x1:
            trees.append((tx, float(z), autumn, (k % 2 == 0)))
            tx += step
            k += 1

    add_row(5.0, 39.0, 2.2, autumn=False, step=2.2)
    add_row(6.0, 38.0, 4.2, autumn=False, step=2.4)
    add_row(43.0, 53.0, 2.0, autumn=False, step=2.2)
    add_row(44.0, 52.0, 4.0, autumn=False, step=2.6)
    add_row(57.0, 64.0, 2.2, autumn=False, step=2.2)
    add_row(58.0, 63.0, 4.2, autumn=False, step=2.4)
    add_row(65.5, 76.0, 2.2, autumn=True, step=2.2)
    add_row(66.5, 75.0, 4.2, autumn=True, step=2.4)
    add_row(77.0, 85.0, 2.0, autumn=True, step=2.3)
    add_row(86.0, 93.5, 2.2, autumn=True, step=2.2)
    add_row(87.0, 94.5, 4.2, autumn=True, step=2.4)
    # Blended autumn+emerald north canopy transition across x=94..100
    trees.extend([(95.2, 2.2, False, True), (96.2, 4.0, True, False), (97.2, 2.0, True, True)])
    add_row(99.0, 127.5, 2.0, autumn=False, step=2.0)
    add_row(98.4, 127.5, 3.8, autumn=False, step=2.0)

    # Sightline-clean accent trees: STRICTLY north of walkable roads/plazas or backing the East Gatehouse (ZERO south foreground canopy clutter!)
    accent_trees = [
        (5.4, 7.8, False, True), (9.4, 7.6, False, False), (5.6, 11.2, False, False),
        (24.5, 8.2, False, True), (30.5, 8.2, False, False), (30.8, 12.2, False, True),
        (36.2, 7.6, False, True),
        (60.5, 7.8, False, True),
        (65.5, 8.8, True, True), (71.0, 8.6, True, False), (72.6, 10.6, True, True),
        (83.6, 9.0, True, True), (92.4, 8.2, True, False), (94.4, 9.2, False, True),
        (97.6, 8.2, True, True),
        # Dense emerald border forest cleanly framing & backing the full-frame Gatehouse (x=120..128)
        (120.8, 5.8, False, True), (123.0, 5.8, False, False), (125.2, 5.8, False, True), (127.4, 5.8, False, False),
        (120.8, 8.2, False, False), (123.0, 8.2, False, True), (125.2, 8.2, False, False), (127.4, 8.2, False, True),
        (120.8, 10.6, False, True), (123.0, 10.6, False, False), (125.2, 10.6, False, True), (127.4, 10.6, False, False),
        (120.8, 13.0, False, False), (123.0, 13.0, False, True), (125.2, 13.0, False, False), (127.4, 13.0, False, True),
        (126.2, 15.6, False, True), (127.6, 15.6, False, False),
        (126.4, 18.6, False, False), (127.6, 18.6, False, True),
        (126.4, 21.6, False, True), (127.6, 21.6, False, False),
    ]
    trees.extend(accent_trees)

    for tx, tz, _, _ in trees:
        ix, iz = int(round(tx)), int(round(tz))
        for dz in (-1, 0):
            for dx in (-1, 0):
                nx, nz = ix + dx, iz + dz
                if 0 <= nx < W and 0 <= nz < H and surf[nz][nx] not in ("road", "cobble", "sandstone") and not (41 <= nx < 55 and 15 <= nz < 19):
                    solid[nz][nx] = True

    def neighbor_e(gx: int, gz: int) -> float:
        if 0 <= gx < W and 0 <= gz < H:
            return elev[gz][gx]
        if gz >= H:
            return 0.5
        if gx >= W:
            return 5.0
        if gx < 0:
            return 0.5
        return 5.0 if gx >= 96 else 0.5

    def neighbor_s(gx: int, gz: int) -> str:
        if 0 <= gx < W and 0 <= gz < H:
            return surf[gz][gx]
        if gz >= H or gx < 0:
            return "sea"
        return "grass"

    # =========================================================================
    # COMPILE ALL 4 CHUNKS (MAP_682..685)
    # =========================================================================
    chunk_meta = [
        (682, 0, "vb_coastal_bluff"),
        (683, 32, "vb_gorge_bridge"),
        (684, 64, "vb_autumn_grove"),
        (685, 96, "vb_windmill_pass"),
    ]
    chunk_perms = []
    out_files = {}

    def turf_for(s: str) -> str:
        if s == "aut_grass":
            return "vb_turf_aut"
        if s == "mix_grass":
            return "vb_turf_mix"
        return "vb_turf"

    for mid, cx0, mname in chunk_meta:
        m = MeshBuilder(mat_defs)
        perm = [[TILE_BLOCKED] * 32 for _ in range(32)]
        th: list[list[float | None]] = [[None] * 32 for _ in range(32)]
        extra_slopes = []

        for lz in range(32):
            for lx in range(32):
                gx = cx0 + lx
                e = elev[lz][gx]
                st = surf[lz][gx]

                if st in ("sea", "river", "brook") and not (41 <= gx < 55 and 15 <= lz < 19) and not (84 <= gx < 89 and 14 <= lz < 17):
                    perm[lz][lx] = TILE_WATER if st == "sea" else TILE_BLOCKED
                    th[lz][lx] = e
                elif 41 <= gx < 55 and 15 <= lz < 19:
                    perm[lz][lx] = TILE_WALKABLE
                    th[lz][lx] = 5.0
                elif 84 <= gx < 89 and 14 <= lz < 17:
                    perm[lz][lx] = TILE_WALKABLE
                    th[lz][lx] = 5.0
                else:
                    if solid[lz][gx]:
                        perm[lz][lx] = TILE_BLOCKED
                    elif tgrass[lz][gx]:
                        perm[lz][lx] = TILE_TALL_GRASS
                    else:
                        perm[lz][lx] = TILE_WALKABLE
                    th[lz][lx] = e

                if st == "brook":
                    gtex = "vb_brook"
                elif st in ("sea", "river"):
                    gtex = "vb_stream"
                elif st == "road":
                    gtex = "vb_road"
                elif st == "cobble":
                    gtex = "vb_cobble"
                elif st == "sandstone":
                    gtex = "vb_sandstone"
                elif tgrass[lz][gx]:
                    gtex = "vb_brush_aut" if st == "aut_grass" else "vb_brush"
                elif st == "aut_grass":
                    gtex = "vb_sod_aut"
                elif st == "mix_grass":
                    gtex = "vb_sod_mix"
                else:
                    gtex = "vb_sod"

                is_w = st in ("river", "sea", "brook")
                # Extend MAP_682 western sea tiles 3.5 tiles west AT IDENTICAL y=e (0.50 -> ZERO vertical crack / black dotted line!)
                if mid == 682 and lx == 0 and st == "sea":
                    x_lo = -3.5
                else:
                    x_lo = (lx - 0.14) if (is_w and gx > 0 and elev[lz][gx - 1] > e + 0.4) else float(lx)
                x_hi = (lx + 1.14) if (is_w and gx + 1 < W and elev[lz][gx + 1] > e + 0.4) else ((lx + 1.05) if (mid == 685 and lx == 31) else (lx + 1.0))
                z_lo = (lz - 0.14) if (is_w and lz > 0 and elev[lz - 1][gx] > e + 0.4) else float(lz)
                z_hi = (lz + 1.05) if (lz == 31 and st == "sea") else (lz + 1.0)

                if is_w:
                    sc = 0.25
                    m.flat(gtex, x_lo, z_lo, x_hi, z_hi, e, (x_lo * sc, z_lo * sc, x_hi * sc, z_hi * sc))
                    # Extend MAP_682 off-map western ocean skirt out to lx=-14.0 in clean subdivided strips (ZERO L-shaped neighbor seam!)
                    if mid == 682 and lx == 0 and st == "sea":
                        for xa, xb in ((-14.0, -10.5), (-10.5, -7.0), (-7.0, -3.5)):
                            m.flat(gtex, xa, z_lo, xb, z_hi, e, (xa * sc, z_lo * sc, xb * sc, z_hi * sc))
                            if lz == 31:
                                m.quad(gtex, (xa, e, z_hi), (xa, -1.20, z_hi), (xb, -1.20, z_hi), (xb, e, z_hi),
                                       [(xa * sc, 0.0), (xa * sc, 0.45), (xb * sc, 0.45), (xb * sc, 0.0)])
                    # Drop seamless water skirt along south chunk seam (lz == 31) down to y=-1.2 (eliminates black void gap above MAP_174 sea!)
                    if lz == 31 and st == "sea":
                        m.quad(gtex, (x_lo, e, z_hi), (x_lo, -1.20, z_hi), (x_hi, -1.20, z_hi), (x_hi, e, z_hi),
                               [(x_lo * sc, 0.0), (x_lo * sc, 0.45), (x_hi * sc, 0.45), (x_hi * sc, 0.0)])
                elif gtex in ("vb_brush", "vb_brush_aut"):
                    m.flat(gtex, lx, lz, lx + 1, lz + 1, e, (0, 0, 1, 1))
                    tips_mat = "vb_tips_aut" if gtex == "vb_brush_aut" else "vb_tips"
                    m.flat(tips_mat, lx, lz, lx + 1, lz + 1, e + 0.14, (0, 0, 1, 1))
                else:
                    # Skip flat terrain cobble plug over the recessed Spiral Tower summit stairwell (built cleanly by stamp_spiral_tower_crown)
                    if not (mid == 682 and 13 <= lx < 16 and 23 <= lz < 27):
                        sc = 0.50 if gtex in ("vb_cobble", "vb_sandstone", "vb_road") else 0.25
                        m.flat(gtex, x_lo, z_lo, x_hi, z_hi, e, (lx * sc, lz * sc, (lx + (x_hi - lx)) * sc, (lz + (z_hi - lz)) * sc))

                # Soft organic scalloped turf-biome feathering across aut_grass -> mix_grass -> grass (ZERO straight grid cut!)
                if st in ("mix_grass", "grass") and not tgrass[lz][gx]:
                    for dx, dz, a, b in [
                        (0, -1, (lx + 1, lz), (lx, lz)),
                        (0, 1, (lx, lz + 1), (lx + 1, lz + 1)),
                        (-1, 0, (lx, lz), (lx, lz + 1)),
                        (1, 0, (lx + 1, lz + 1), (lx + 1, lz)),
                    ]:
                        ns = neighbor_s(gx + dx, lz + dz)
                        if abs(neighbor_e(gx + dx, lz + dz) - e) < 0.1:
                            if st == "mix_grass" and ns == "aut_grass":
                                m.edge_strip("vb_turf_aut", a, b, e + 0.015, -0.36 * dx, -0.36 * dz)
                            elif st == "grass" and ns in ("mix_grass", "aut_grass"):
                                m.edge_strip(turf_for(ns), a, b, e + 0.015, -0.36 * dx, -0.36 * dz)

                # Soft organic alpha-feathered autumn leaf drifts drawn ON TOP of turf (ZERO hard 90° bevel!)
                if (gx, lz) in leaf_core and st in ("aut_grass", "mix_grass"):
                    rot_k = (gx * 5 + lz * 3) % 4
                    uvs_l = [(0, 0, 1, 1), (1, 0, 0, 1), (0, 1, 1, 0), (1, 1, 0, 0)][rot_k]
                    m.flat("vb_leaves", lx - 0.18, lz - 0.18, lx + 1.18, lz + 1.18, e + 0.022, uvs_l)
                elif (gx, lz) in leaf_scatter and st in ("aut_grass", "mix_grass", "grass"):
                    rot_k = (gx * 3 + lz * 7) % 4
                    uvs_r = [(0, 0, 1, 1), (1, 0, 0, 1), (0, 1, 1, 0), (1, 1, 0, 0)][rot_k]
                    m.flat("vb_leaf_sc", lx, lz, lx + 1, lz + 1, e + 0.020, uvs_r)

                if st in ("cobble", "sandstone"):
                    curb_mat = "vb_sandstone" if st == "sandstone" else "vb_cobble"
                    for dx, dz, a, b in [
                        (0, -1, (lx, lz), (lx + 1, lz)),
                        (0, 1, (lx, lz + 1), (lx + 1, lz + 1)),
                        (-1, 0, (lx, lz), (lx, lz + 1)),
                        (1, 0, (lx + 1, lz), (lx + 1, lz + 1)),
                    ]:
                        ns = neighbor_s(gx + dx, lz + dz)
                        if ns in ("grass", "mix_grass", "aut_grass", "road") and abs(neighbor_e(gx + dx, lz + dz) - e) < 0.1:
                            if dx == 0:
                                m.box(curb_mat, a[0], e, a[1] - 0.11, b[0], e + 0.08, b[1] + 0.11, 0.5, 0.2)
                            else:
                                m.box(curb_mat, a[0] - 0.11, e, a[1], b[0] + 0.11, e + 0.08, b[1], 0.2, 0.5)
                elif st == "road":
                    for dx, dz, a, b in [
                        (0, -1, (lx + 1, lz), (lx, lz)),
                        (0, 1, (lx, lz + 1), (lx + 1, lz + 1)),
                        (-1, 0, (lx, lz), (lx, lz + 1)),
                        (1, 0, (lx + 1, lz + 1), (lx + 1, lz)),
                    ]:
                        ns = neighbor_s(gx + dx, lz + dz)
                        if ns in ("grass", "mix_grass", "aut_grass") and abs(neighbor_e(gx + dx, lz + dz) - e) < 0.1:
                            m.edge_strip(turf_for(ns), a, b, e + 0.020, -0.24 * dx, -0.24 * dz)

                if flower[lz][gx] is not None:
                    # 4-way rotated organic botanical clusters (ZERO diagonal `\ \` grid!)
                    rot_f = (gx * 5 + lz * 7) % 4
                    uv_f = [(0, 0, 1, 1), (1, 0, 0, 1), (0, 1, 1, 0), (1, 1, 0, 0)][rot_f]
                    m.flat(flower[lz][gx], lx - 0.02, lz - 0.02, lx + 1.02, lz + 1.02, e + 0.024, uv_f)

                if st in ("grass", "mix_grass", "aut_grass") and not tgrass[lz][gx] and flower[lz][gx] is None and not solid[lz][gx]:
                    near_cl = any(neighbor_e(gx + dx, lz + dz) > e + 0.5 for dx, dz in ((0, -1), (-1, 0), (1, 0)))
                    if (near_cl and (gx * 5 + lz * 3) % 2 == 0) or ((gx * 11 + lz * 7) % 13 == 0):
                        sc_t = (0.76, 0.92, 1.06)[(gx * 3 + lz * 7) % 3]
                        dx_t = ((gx * 7 + lz) % 3 - 1) * 0.09
                        dz_t = ((gx + lz * 5) % 3 - 1) * 0.07
                        uv_t = (1, 0, 0, 1) if (gx + lz) % 2 == 0 else (0, 0, 1, 1)
                        m.flat("vb_leaf", lx + 0.5 - 0.5 * sc_t + dx_t, lz + 0.5 - 0.5 * sc_t + dz_t,
                               lx + 0.5 + 0.5 * sc_t + dx_t, lz + 0.5 + 0.5 * sc_t + dz_t, e + 0.018, uv_t)

                for dx, dz, a, b in [
                    (0, 1, (lx, lz + 1), (lx + 1, lz + 1)),
                    (0, -1, (lx + 1, lz), (lx, lz)),
                    (-1, 0, (lx, lz), (lx, lz + 1)),
                    (1, 0, (lx + 1, lz + 1), (lx + 1, lz)),
                ]:
                    ne = neighbor_e(gx + dx, lz + dz)
                    ns = neighbor_s(gx + dx, lz + dz)
                    if e <= ne + 0.05:
                        continue
                    if mid == 682 and dz > 0 and lz == 20 and 13 <= lx < 16:
                        continue
                    # Skip rectangular brown dirt cliff skirts around the circular Spiral Tower turret footprint (owned by stamp_spiral_tower_crown)
                    if mid == 682 and 13 <= lx < 16 and 23 <= lz < 27:
                        continue
                    # Flush opening at top of Zone 4 Windmill Overlook 3-wide stairs (lx=11..13, lz=11 -> 12)
                    if mid == 685 and dz > 0 and lz == 11 and 11 <= lx < 14:
                        continue
                    if st == "river" and ns == "sea":
                        continue
                    span_h = e - ne
                    # Continuous consecutive horizontal U = (gx % 8) * 0.125 -> 100% seamless fluted rock across adjacent tiles!
                    u0 = (gx % 8) * 0.125
                    u1 = u0 + 0.125
                    tile_turf = turf_for(st)

                    if ns in ("river", "sea", "brook") and span_h <= 1.2:
                        in_d = 0.24 if dx != 0 else 0.22
                        m.quad("vb_cliff", (a[0], e + 0.012, a[1]), (a[0], ne - 0.14, a[1]),
                               (b[0], ne - 0.14, b[1]), (b[0], e + 0.012, b[1]),
                               [(u0, 0.36), (u0, 0.72), (u1, 0.72), (u1, 0.36)])
                        a0 = (a[0] - dx * in_d, a[1] - dz * in_d)
                        b0 = (b[0] - dx * in_d, b[1] - dz * in_d)
                        m.quad("vb_cliff", (a0[0], e + 0.015, a0[1]), (a[0], e + 0.012, a[1]),
                               (b[0], e + 0.012, b[1]), (b0[0], e + 0.015, b0[1]),
                               [(u0, 0.28), (u0, 0.46), (u1, 0.46), (u1, 0.28)])
                        m.edge_strip("vb_bank", a, b, ne + 0.016, 0.48 * dx, 0.48 * dz)
                    else:
                        bot_y = ne - 0.22
                        # Lower cliff bands strictly start at v >= 0.28 (below edge_256 <= 0.22) -> ZERO stray horizontal dark dashes mid-wall!
                        if span_h > 3.2:
                            y1 = e - 1.55
                            y2 = e - 3.05
                            m.quad("vb_cliff", (a[0], e, a[1]), (a[0], y1, a[1]), (b[0], y1, b[1]), (b[0], e, b[1]),
                                   [(u0, 0.00), (u0, 0.62), (u1, 0.62), (u1, 0.00)])
                            m.quad("vb_cliff", (a[0], y1, a[1]), (a[0], y2, a[1]), (b[0], y2, b[1]), (b[0], y1, b[1]),
                                   [(u0, 0.30), (u0, 0.80), (u1, 0.80), (u1, 0.30)])
                            m.quad("vb_cliff", (a[0], y2, a[1]), (a[0], bot_y, a[1]), (b[0], bot_y, b[1]), (b[0], y2, b[1]),
                                   [(u0, 0.42), (u0, 0.98), (u1, 0.98), (u1, 0.42)])
                        elif span_h > 1.8:
                            y1 = e - 1.45
                            m.quad("vb_cliff", (a[0], e, a[1]), (a[0], y1, a[1]), (b[0], y1, b[1]), (b[0], e, b[1]),
                                   [(u0, 0.00), (u0, 0.62), (u1, 0.62), (u1, 0.00)])
                            m.quad("vb_cliff", (a[0], y1, a[1]), (a[0], bot_y, a[1]), (b[0], bot_y, b[1]), (b[0], y1, b[1]),
                                   [(u0, 0.38), (u0, 0.98), (u1, 0.98), (u1, 0.38)])
                        else:
                            m.quad("vb_cliff", (a[0], e, a[1]), (a[0], bot_y, a[1]),
                                   (b[0], bot_y, b[1]), (b[0], e, b[1]),
                                   [(u0, 0.0), (u0, 0.98), (u1, 0.98), (u1, 0.0)])
                        if dz > 0:
                            if st in ("grass", "mix_grass", "aut_grass"):
                                m.edge_strip(tile_turf, a, b, e + 0.026, 0.0, -0.32)
                            if ns in ("grass", "mix_grass", "aut_grass", "road", "cobble", "sandstone"):
                                cb = (0.20, 0.28, 0.24, 0.30)[(gx * 3 + lz) % 4]
                                ch = ne + min(span_h * 0.46, (0.46, 0.58, 0.50, 0.62)[(gx * 5 + lz) % 4])
                                m.quad("vb_cliff", (a[0], ch, a[1]), (a[0], ch - 0.08, a[1] + cb),
                                       (b[0], ch - 0.08, b[1] + cb), (b[0], ch, b[1]),
                                       [(u0, 0.74), (u0, 0.86), (u1, 0.86), (u1, 0.74)])
                                m.quad("vb_cliff", (a[0], ch - 0.08, a[1] + cb), (a[0], ne, a[1] + cb),
                                       (b[0], ne, b[1] + cb), (b[0], ch - 0.08, b[1] + cb),
                                       [(u0, 0.78), (u0, 0.98), (u1, 0.98), (u1, 0.78)])
                                m.edge_strip("vb_root", (a[0], a[1] + cb), (b[0], b[1] + cb), ne + 0.022, 0.0, 0.42)
                            elif ns in ("river", "sea", "brook"):
                                m.edge_strip("vb_bank", a, b, ne + 0.020, 0.0, 0.65)
                                if ns == "sea":
                                    m.edge_strip("vb_surf", a, b, ne + 0.036, 0.0, 0.72)
                        else:
                            # Soft scalloped turf lip on side cliffs (dx != 0) to eliminate razor-sharp brown edge drop-offs!
                            if dx != 0 and st in ("grass", "mix_grass", "aut_grass"):
                                m.edge_strip(tile_turf, a, b, e + 0.026, -0.24 * dx, 0.0)
                            if ns in ("grass", "mix_grass", "aut_grass", "road", "cobble", "sandstone"):
                                m.edge_strip("vb_root", a, b, ne + 0.022, 0.26 * dx, 0.26 * dz)
                            elif ns in ("river", "sea", "brook"):
                                m.edge_strip("vb_bank", a, b, ne + 0.020, 0.52 * dx, 0.52 * dz)
                                if ns == "sea":
                                    m.edge_strip("vb_surf", a, b, ne + 0.036, 0.64 * dx, 0.64 * dz)

                if st in ("river", "brook") and e > 3.0:
                    for (d1x, d1z), (d2x, d2z), (cx, cz), (e1x, e1z), (e2x, e2z) in [
                        ((-1, 0), (0, -1), (lx, lz), (lx + 0.48, lz), (lx, lz + 0.48)),
                        ((1, 0), (0, -1), (lx + 1, lz), (lx + 1, lz + 0.48), (lx + 0.52, lz)),
                        ((1, 0), (0, 1), (lx + 1, lz + 1), (lx + 0.52, lz + 1), (lx + 1, lz + 0.52)),
                        ((-1, 0), (0, 1), (lx, lz + 1), (lx, lz + 0.52), (lx + 0.48, lz + 1)),
                    ]:
                        h1, h2 = neighbor_e(gx + d1x, lz + d1z), neighbor_e(gx + d2x, lz + d2z)
                        s1, s2 = neighbor_s(gx + d1x, lz + d1z), neighbor_s(gx + d2x, lz + d2z)
                        if s1 not in ("river", "sea", "brook") and s2 not in ("river", "sea", "brook") and abs(h1 - h2) < 0.05 and h1 > e:
                            u_c = (gx % 8) * 0.125
                            m.tri("vb_cliff", (cx, h1 + 0.015, cz), (e2x, h1 + 0.012, e2z), (e1x, h1 + 0.012, e1z),
                                  [(u_c, 0.28), (u_c + 0.10, 0.46), (u_c + 0.10, 0.28)])
                            m.quad("vb_cliff", (e1x, h1 + 0.012, e1z), (e1x, e - 0.14, e1z),
                                   (e2x, e - 0.14, e2z), (e2x, h1 + 0.012, e2z),
                                   [(u_c, 0.36), (u_c, 0.72), (u_c + 0.125, 0.72), (u_c + 0.125, 0.36)])

        # 2. Zone-Specific Hero Landmarks!
        if mid == 682:
            # Extend MAP_682 off-map northern/NW ocean skirt to lz=-8.0 (seamlessly aligned at y=0.50 -> ZERO L-shaped neighbor seam!)
            sc_w = 0.25
            for za, zb in ((-8.0, -4.0), (-4.0, 0.0)):
                for xa, xb in ((-14.0, -10.5), (-10.5, -7.0), (-7.0, -3.5), (-3.5, 1.0), (1.0, 2.0), (2.0, 3.0), (3.0, 4.14), (4.14, 5.5)):
                    m.flat("vb_stream", xa, za, xb, zb, 0.50, (xa * sc_w, za * sc_w, xb * sc_w, zb * sc_w))
            stamp_spiral_tower_crown(m, 14.50, 25.65, 5.0)
            # Clean symmetric balustrade junctions (west post at 12.38 clears west causeway parapet cleanly, matching east 16.62!)
            stamp_coastal_rail(m, 7.2, 12.38, 20.80, 5.0)
            stamp_coastal_rail(m, 16.62, 31.2, 20.80, 5.0)
            for wx, wz, wh, ws in [(4.3, 17.0, 2.6, 0.84), (4.8, 19.4, 2.6, 0.82)]:
                stamp_boulder(m, wx, wz, wh, ws, int(wx * 5) + 1, int(wz) + 2, on_water=False)
            for sx, sz, sr, seed_x in [(1.8, 19.5, 1.04, 2), (8.6, 23.0, 1.04, 3), (20.8, 23.2, 1.08, 4), (26.2, 23.4, 0.94, 5)]:
                stamp_boulder(m, sx, sz, 0.50, sr, seed_x * 3, int(sz), on_water=True)

        elif mid == 683:
            # Equalized Twin Waterfalls centered cleanly over the 3-arch bridge centerline (4.0 tiles each: 9.8..13.8 & 18.2..22.2!)
            stamp_waterfall(m, 9.8, 13.8, 7.0, 7.35, 2.60, 7.80)
            stamp_waterfall(m, 18.2, 22.2, 7.0, 7.35, 2.60, 7.80)
            stamp_stone_bridge(m, 8.8, 23.2, 15.0, 19.0, 5.02, 2.60)
            m.quad("vb_falls", (9.6, 2.62, 25.85), (9.6, 0.48, 26.85), (22.4, 0.48, 26.85), (22.4, 2.62, 25.85),
                   [(0.0, 0.08), (0.0, 1.0), (2.2, 1.0), (2.2, 0.08)])
            m.quad("vb_foam", (9.7, 1.38, 26.75), (9.7, 0.52, 27.40), (22.3, 0.52, 27.40), (22.3, 1.38, 26.75),
                   [(0.0, 0.0), (0.0, 1.0), (2.2, 1.0), (2.2, 0.0)])
            stamp_coastal_rail(m, 0.5, 9.5, 21.65, 5.0)
            stamp_coastal_rail(m, 22.5, 31.5, 21.65, 5.0)
            for rx, rz, rs, sid in [(11.2, 20.4, 0.94, 1), (18.8, 21.4, 0.86, 2)]:
                stamp_boulder(m, rx, rz, 2.60, rs, sid * 5 + cx0, int(rz), on_water=True)
            m.flat("vb_ripple", 14.2 - 0.18, 21.2 - 0.18, 14.2 + 1.18, 21.2 + 1.18, 2.635)
            m.solid(14.7, 21.7, 2.60, [(0.45, 0.0), (0.43, 0.26)], "vb_stone", "vb_rings")

        elif mid == 684:
            stamp_woodland_cottage(m, 14.5, 10.6, 5.0)
            stamp_waterfall(m, 22.0, 25.0, 6.0, 7.60, 4.30, 8.00, water_mat="vb_brook")
            # Split-rail fences end cleanly 1 full tile OUTSIDE both cottage lanterns (ZERO fence clipping through lantern shafts!)
            stamp_wood_fence(m, 7.2, 9.4, 12.0, 5.0)
            stamp_wood_fence(m, 19.6, 20.8, 12.0, 5.0)
            stamp_firewood(m, 11.2, 11.0, 5.0)
            stamp_wood_bridge(m, 20.6, 24.4, 14, 17, 5.02, 4.30)
            stamp_wood_fence(m, 0.5, 18.6, 22.65, 5.0)
            stamp_wood_fence(m, 22.6, 28.8, 22.65, 5.0)
            stamp_wood_fence(m, 29.2, 31.8, 23.65, 5.0)
            for rx, rz in [(22.6, 9.8), (20.8, 19.6)]:
                m.flat("vb_ripple", rx - 0.12, rz - 0.12, rx + 0.96, rz + 0.96, 4.33)
                m.solid(rx + 0.42, rz + 0.42, 4.30, [(0.38, 0.0), (0.36, 0.22)], "vb_stone", "vb_rings")

        elif mid == 685:
            # TWO TALL COHESIVE CREAM-PLASTER FORWARD-HUB HERO WINDMILLS framing a real walkable 3-wide scenic overlook terrace!
            stamp_celestia_windmill(m, 7.4, 10.4, 6.00, tall_primary=True, sail_deg=34.0)
            stamp_celestia_windmill(m, 17.4, 10.5, 6.00, tall_primary=False, sail_deg=58.0)
            # Scenic split-rail fences framing the walkable Windmill Overlook Terrace (zero cliff fall-offs!)
            stamp_wood_fence(m, 9.6, 10.7, 11.75, 6.00)
            stamp_wood_fence(m, 14.3, 15.4, 11.75, 6.00)
            # Split north fence into two clean flanking wings >= 0.63 tiles clear of the centered bench (lx=12.5, lz=8.35)!
            stamp_wood_fence(m, 9.5, 10.85, 8.00, 6.00)
            stamp_wood_fence(m, 14.15, 15.5, 8.00, 6.00)
            stamp_wood_fence(m, 19.8, 21.8, 11.4, 6.00)
            stamp_terrace_stairs(m, 11.0, 14.0, 12.00, 13.00, 6.00, 5.00)
            # Smooth BDHC slope plate matching the 3-wide stairs (lx=11..14, lz=12..13: h=6.0 -> 5.0)
            for lx_s in (11, 12, 13):
                th[12][lx_s] = None
                perm[12][lx_s] = TILE_WALKABLE
            extra_slopes.append(sloped_z_plate(11.0, 12.0, 14.0, 13.0, 6.0, 5.0))
            stamp_coastal_rail(m, 0.2, 30.8, 23.65, 5.0)
            # Compact Full-Frame Gatehouse (x=22.4..26.8 -> entire east roof, corner quoins & 90+ px emerald border forest cleanly inside 1024x576!)
            stamp_floaroma_gatehouse(m, 22.4, 26.8, 15.6, 22.2, 5.0)

        # 3. Shared Chunk Props
        for b in boulders:
            bx, bz, bs = b[0], b[1], b[2]
            seed_x = b[3] if len(b) > 3 else int(bx)
            seed_z = b[4] if len(b) > 4 else int(bz)
            if cx0 <= bx < cx0 + 32:
                stamp_boulder(m, bx - cx0, bz, elev[int(bz)][int(bx)], bs, seed_x, seed_z, on_water=False)
        for lx_g, lz_g, on_st, wb in lamps:
            if cx0 <= lx_g < cx0 + 32:
                stamp_harbor_lamp(m, lx_g - cx0, lz_g, elev[int(round(lz_g))][int(round(lx_g))], on_stone=on_st, warm_base=wb)
        for bx_g, bz_g in benches:
            if cx0 <= bx_g < cx0 + 32:
                stamp_bench(m, bx_g - cx0, bz_g, elev[int(round(bz_g))][int(round(bx_g))])
        for mx_g, mz_g, ms in mushrooms:
            if cx0 <= mx_g < cx0 + 32:
                stamp_mushrooms(m, mx_g - cx0, mz_g, elev[int(mz_g)][int(mx_g)], ms)
        for tx, tz, autumn, sun in trees:
            lx_f = tx - cx0
            if -0.4 <= lx_f < 32.4:
                gx_i = max(0, min(W - 1, int(round(tx))))
                gz_i = max(0, min(H - 1, int(round(tz))))
                if surf[gz_i][gx_i] in ("sea", "river", "brook") or elev[gz_i][gx_i] < 4.5:
                    continue
                if 11.5 <= tx <= 19.5 and 17.5 <= tz <= 30.0:
                    continue
                if 113.0 <= tx <= 121.0 and 15.0 <= tz <= 22.0:
                    continue
                sz = 1.04 + 0.14 * ((gx_i * 7 + gz_i * 13) % 3) * 0.5
                stamp_tree(m, lx_f, tz, elev[gz_i][gx_i], sz, autumn=autumn, sun=sun)

        bmd_bytes = m.build_bmd(mname, (0, 0))
        assert len(bmd_bytes) <= 0x40000, f"MAP_{mid} BMD0 overflow: {len(bmd_bytes)} B"

        chunk_props = []
        if mid == 682:
            perm[22][14] = 0x006F
            perm[22][15] = 0x006F
        elif mid == 685:
            # Keep exact warp tiles (152, 658..659) -> lx=24 walkable right through the arched portico portal!
            perm[18][24] = 0x006C
            perm[19][24] = 0x006C
            for lx_p in (21, 22, 23):
                perm[18][lx_p] = TILE_WALKABLE
                perm[19][lx_p] = TILE_WALKABLE

        perm_bytes = pack_perms(perm)
        props_bytes = mapdata.write_props(chunk_props)
        bdhc_bytes = build_bdhc_from_grid(th, extra_slopes)
        assert len(bdhc_bytes) <= 0x9000, f"MAP_{mid} BDHC overflow: {len(bdhc_bytes)} B"
        packed = mapdata.pack(perm_bytes, props_bytes, bmd_bytes, bdhc_bytes)
        out_files[OUT_MAPS / f"map_data_{mid:03d}.bin"] = packed
        chunk_perms.append(perm)
        print(f"  MAP_{mid}: bmd={len(bmd_bytes):6d} B, props={len(props_bytes):3d} B, bdhc={len(bdhc_bytes):4d} B")

    # =========================================================================
    # VERIFY WALKABILITY + WINDMILL TERRACE + ORGANIC TALL GRASS + ALL 12 EVENTS
    # =========================================================================
    # Verify zero isolated 0-neighbor singleton tall-grass squares!
    for gz in range(H):
        for gx in range(W):
            if tgrass[gz][gx]:
                nbrs = sum(1 for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))
                           if 0 <= gx + dx < W and 0 <= gz + dz < H and tgrass[gz + dz][gx + dx])
                assert nbrs >= 1, f"Isolated singleton tall grass at ({gx},{gz})"

    walk = [[(chunk_perms[x // 32][z][x % 32] & 0x8000) == 0 for x in range(W)] for z in range(H)]
    start, goal = (14, 22), (120, 18)
    assert walk[start[1]][start[0]], "Start (46,662) not walkable!"
    assert walk[goal[1]][goal[0]], "Goal (152,658) not walkable!"
    q = deque([start])
    seen = {start}
    while q:
        cx, cz = q.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = cx + dx, cz + dz
            if 0 <= nx < W and 0 <= nz < H and walk[nz][nx] and (nx, nz) not in seen:
                seen.add((nx, nz))
                q.append((nx, nz))
    assert goal in seen, "No continuous walkable path from Spiral Tower Summit to Floaroma Gatehouse!"
    assert (108, 10) in seen, "Zone 4 Windmill Overlook Terrace (140,650) not reachable up the 3-wide stairs!"
    assert not tgrass[19][71], "Great Ball (103,659) must sit on open non-tall-grass clearing!"
    assert not tgrass[19][36], "Super Potion (68,659) must sit on open non-tall-grass clearing!"
    print(f"  BFS walkability OK: {len(seen)} reachable tiles (Spiral Tower -> Windmill Terrace -> Floaroma Gatehouse)")

    events = json.loads(EVENTS_PATH.read_text())
    placement = {
        "LOCALID_VB_HIKER":             (42, 656, "DIR_SOUTH", "MOVEMENT_TYPE_LOOK_SOUTH"),
        "LOCALID_VB_WINGULL":           (40, 656, None, None),
        "LOCALID_VB_SIGN_CANALAVE":     (50, 655, None, None),
        "LOCALID_VB_PICNICKER":         (70, 656, "DIR_EAST",  "MOVEMENT_TYPE_LOOK_EAST"),
        "LOCALID_VB_ITEM_SUPER_POTION": (68, 659, None, None),
        "LOCALID_VB_BUIZEL":            (89, 656, None, None),
        "LOCALID_VB_HEALER":            (110, 653, "DIR_SOUTH", "MOVEMENT_TYPE_LOOK_SOUTH"),
        "LOCALID_VB_ITEM_GREAT_BALL":   (103, 659, None, None),
        "LOCALID_VB_PACHIRISU":         (135, 654, None, None),
        "LOCALID_VB_LASS":              (141, 655, "DIR_EAST",  "MOVEMENT_TYPE_LOOK_EAST"),
        "LOCALID_VB_COMBEE":            (144, 654, None, None),
        "LOCALID_VB_SIGN_FLOAROMA":     (143, 657, None, None),  # Cleanly separated 3+ tiles from lamps & Combee!
    }
    for obj in events["object_events"]:
        oid = obj["id"]
        if oid in placement:
            wx, wz, facing, mtype = placement[oid]
            gx, gz = wx - 32, wz - 640
            assert (gx, gz) in seen, f"{oid} at ({wx},{wz}) -> ({gx},{gz}) not reachable!"
            obj["x"], obj["z"], obj["y"] = wx, wz, 0
            if facing is not None:
                obj["initial_dir"] = facing
            if mtype is not None:
                obj["movement_type"] = mtype
    out_files[EVENTS_PATH] = (json.dumps(events, indent=4) + "\n").encode()
    out_files[OUT_TEXSET] = texset_blob
    out_files[ANIMATIONS] = field_animations(packed_anims)

    if write:
        for path, data in out_files.items():
            path.write_bytes(data)
        map032_path = OUT_MAPS / "map_data_032.bin"
        u032 = mapdata.unpack(map032_path.read_bytes())
        p032 = bytearray(u032["permissions"])
        for lz in range(12, 25):
            struct.pack_into("<H", p032, (lz * 32 + 0) * 2, 0x006D if lz in (18, 19) else 0x8000)
        for lz in (18, 19):
            for lx in (1, 2, 3):
                struct.pack_into("<H", p032, (lz * 32 + lx) * 2, 0x0000)
        map032_path.write_bytes(mapdata.pack(bytes(p032), u032["props"], u032["model"], u032["bdhc"]))
        print("Wrote MAP_682..685, map_texture_set_083.nsbtx, fldtanime.narc (vb_* animations), events.json & MAP_032 seam.")

    if check:
        for path, data in out_files.items():
            assert path.read_bytes() == data, f"Mismatch after write: {path}"
        print("All Verity Bluffs checks passed!")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    build_verity_bluffs(write=args.write or not args.check, check=args.check)
