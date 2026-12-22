#!/usr/bin/env python3
"""Build the Canalave City Skybridge redesign:
  - res/field/mapmodels/data/map_data_681.bin  (new chunk (1, 21): Canalave Bay,
    North Overlook edge, Grand Twin-Tower Suspension Bridge, West/East ramps,
    Iron Island Lighthouse & distant port skyline props)
  - res/field/mapmodels/data/map_data_048.bin  (upgraded chunk (1, 22): North
    Harbor Overlook Plaza, Gatehouse, East Brick Promenade, West Library Terrace,
    and upgraded steel-truss Garius Canal Bridge — preserving all stock buildings,
    warps, and events)
  - Registers MAP_681 in generated/maps.txt, res/field/mapmodels/data/{meson.build,
    map_data.order}, and res/field/maps/groups.json (Matrix 0: (1,21)=MAP_681,
    (0..2,20)=MAP_174 ocean).

Always starts from git `main:res/field/mapmodels/data/map_data_048.bin` so re-runs
are 100% deterministic and idempotent during visual iteration.
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))

import mapdata  # noqa: E402
import nsbmd  # noqa: E402
import nsbtx  # noqa: E402

MAP048_PATH = ROOT / "res/field/mapmodels/data/map_data_048.bin"
MAP681_PATH = ROOT / "res/field/mapmodels/data/map_data_681.bin"
TEXSET_PATH = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_015.nsbtx"

# Chunk indices (each chunk is 32x32 tiles):
#   chunk (1, 21) MAP_681: x in [32, 64), z in [672, 704)
#   chunk (1, 22) MAP_048: x in [32, 64), z in [704, 736)
CH681_ORIGIN = (1, 21)
CH048_ORIGIN = (1, 22)


# ---------------------------------------------------------------------------
# Mesh Builder Helpers
# ---------------------------------------------------------------------------

class MeshBuilder:
    """Accumulates quads/tris by material name in absolute tile coordinates (x, h, z)."""

    def __init__(self) -> None:
        self.meshes: dict[str, dict] = {}

    def _me(self, mat: str) -> dict:
        if mat not in self.meshes:
            self.meshes[mat] = {
                "material": mat,
                "positions": [],
                "uvs": [],
                "colors": [],
                "normals": [],
                "tris": [],
                "quads": [],
            }
        return self.meshes[mat]

    @staticmethod
    def _normal(pts: list[tuple[float, float, float]]) -> list[float]:
        # Newell normal for CCW outward winding
        nx = ny = nz = 0.0
        n = len(pts)
        for i in range(n):
            a = pts[i]
            b = pts[(i + 1) % n]
            nx += (a[1] - b[1]) * (a[2] + b[2])
            ny += (a[2] - b[2]) * (a[0] + b[0])
            nz += (a[0] - b[0]) * (a[1] + b[1])
        ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        return [round(nx / ln, 4), round(ny / ln, 4), round(nz / ln, 4)]

    def quad(
        self,
        mat: str,
        p0: tuple[float, float, float],
        p1: tuple[float, float, float],
        p2: tuple[float, float, float],
        p3: tuple[float, float, float],
        uvs: list[tuple[float, float]],
        color: tuple[int, int, int] = (255, 255, 255),
    ) -> None:
        me = self._me(mat)
        pts = [p0, p1, p2, p3]
        nrm = self._normal(pts)
        base = len(me["positions"])
        for p, uv in zip(pts, uvs):
            me["positions"].append([round(p[0], 4), round(p[1], 4), round(p[2], 4)])
            me["uvs"].append([round(uv[0], 5), round(uv[1], 5)])
            me["colors"].append(list(color))
            me["normals"].append(nrm)
        me["quads"].append([base, base + 1, base + 2, base + 3])

    def tri(
        self,
        mat: str,
        p0: tuple[float, float, float],
        p1: tuple[float, float, float],
        p2: tuple[float, float, float],
        uvs: list[tuple[float, float]],
        color: tuple[int, int, int] = (255, 255, 255),
    ) -> None:
        me = self._me(mat)
        pts = [p0, p1, p2]
        nrm = self._normal(pts)
        base = len(me["positions"])
        for p, uv in zip(pts, uvs):
            me["positions"].append([round(p[0], 4), round(p[1], 4), round(p[2], 4)])
            me["uvs"].append([round(uv[0], 5), round(uv[1], 5)])
            me["colors"].append(list(color))
            me["normals"].append(nrm)
        me["tris"].append([base, base + 1, base + 2])

    def box(
        self,
        mat: str,
        x0: float,
        y0: float,
        z0: float,
        x1: float,
        y1: float,
        z1: float,
        uv_scale: float = 0.5,
        faces: str = "top,south,north,west,east",
        color: tuple[int, int, int] = (255, 255, 255),
        uv_rect: tuple[float, float, float, float] | None = None,
    ) -> None:
        """Axis-aligned box with CCW-outward faces."""
        fset = set(faces.split(","))
        dx, dy, dz = x1 - x0, y1 - y0, z1 - z0

        def rect_uv(w: float, h: float):
            if uv_rect is not None:
                u0, v0, u1, v1 = uv_rect
                return [(u0, v1), (u1, v1), (u1, v0), (u0, v0)]
            return [(0.0, h * uv_scale), (w * uv_scale, h * uv_scale), (w * uv_scale, 0.0), (0.0, 0.0)]

        # Top (+Y)
        if "top" in fset:
            if uv_rect is not None:
                u0, v0, u1, v1 = uv_rect
                tuv = [(u0, v0), (u0, v1), (u1, v1), (u1, v0)]
            else:
                u0, u1 = x0 * uv_scale, x1 * uv_scale
                v0, v1 = z0 * uv_scale, z1 * uv_scale
                du, dv = math.floor(min(u0, u1)), math.floor(min(v0, v1))
                u0, u1, v0, v1 = u0 - du, u1 - du, v0 - dv, v1 - dv
                tuv = [(u0, v0), (u0, v1), (u1, v1), (u1, v0)]
            self.quad(mat, (x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0), tuv, color)
        # Bottom (-Y)
        if "bottom" in fset:
            self.quad(mat, (x0, y0, z1), (x0, y0, z0), (x1, y0, z0), (x1, y0, z1), rect_uv(dx, dz), color)
        # South (+Z)
        if "south" in fset:
            self.quad(mat, (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), rect_uv(dx, dy), color)
        # North (-Z)
        if "north" in fset:
            self.quad(mat, (x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0), rect_uv(dx, dy), color)
        # West (-X)
        if "west" in fset:
            self.quad(mat, (x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0), rect_uv(dz, dy), color)
        # East (+X)
        if "east" in fset:
            self.quad(mat, (x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1), rect_uv(dz, dy), color)

    def pyramid(
        self,
        mat: str,
        cx: float,
        y0: float,
        cz: float,
        rx: float,
        rz: float,
        h: float,
        uv_rect: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
        color: tuple[int, int, int] = (255, 255, 255),
    ) -> None:
        u0, v0, u1, v1 = uv_rect
        um = 0.5 * (u0 + u1)
        apex = (cx, y0 + h, cz)
        sw = (cx - rx, y0, cz + rz)
        se = (cx + rx, y0, cz + rz)
        ne = (cx + rx, y0, cz - rz)
        nw = (cx - rx, y0, cz - rz)
        tuv = [(u0, v1), (u1, v1), (um, v0)]
        self.tri(mat, sw, se, apex, tuv, color)
        self.tri(mat, se, ne, apex, tuv, color)
        self.tri(mat, ne, nw, apex, tuv, color)
        self.tri(mat, nw, sw, apex, tuv, color)

    def beam(
        self,
        mat: str,
        p0: tuple[float, float, float],
        p1: tuple[float, float, float],
        r: float,
        uv_scale: float = 1.0,
        color: tuple[int, int, int] = (255, 255, 255),
    ) -> None:
        """Draws a 4-sided rectangular cable/strut tube between 3D points p0 and p1."""
        dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
        ln = math.sqrt(dx * dx + dy * dy + dz * dz)
        if ln < 1e-4:
            return
        ux, uy, uz = dx / ln, dy / ln, dz / ln
        # Pick orthogonal basis (rx, ry, rz) and (sx, sy, sz)
        if abs(uy) < 0.9:
            ax, ay, az = 0.0, 1.0, 0.0
        else:
            ax, ay, az = 0.0, 0.0, 1.0
        rx = ay * uz - az * uy
        ry = az * ux - ax * uz
        rz = ax * uy - ay * ux
        rl = math.sqrt(rx * rx + ry * ry + rz * rz) or 1.0
        rx, ry, rz = rx / rl * r, ry / rl * r, rz / rl * r
        sx = (uy * rz - uz * ry)
        sy = (uz * rx - ux * rz)
        sz = (ux * ry - uy * rx)
        sl = math.sqrt(sx * sx + sy * sy + sz * sz) or 1.0
        sx, sy, sz = sx / sl * r, sy / sl * r, sz / sl * r

        offs = [
            (-rx - sx, -ry - sy, -rz - sz),
            ( rx - sx,  ry - sy,  rz - sz),
            ( rx + sx,  ry + sy,  rz + sz),
            (-rx + sx, -ry + sy, -rz + sz),
        ]
        ring0 = [(p0[0] + ox, p0[1] + oy, p0[2] + oz) for ox, oy, oz in offs]
        ring1 = [(p1[0] + ox, p1[1] + oy, p1[2] + oz) for ox, oy, oz in offs]
        u1 = ln * uv_scale
        for i in range(4):
            j = (i + 1) % 4
            self.quad(mat, ring0[i], ring1[i], ring1[j], ring0[j],
                      [(0.0, 0.0), (u1, 0.0), (u1, 1.0), (0.0, 1.0)], color)


# ---------------------------------------------------------------------------
# Architectural Prefabs
# ---------------------------------------------------------------------------

def add_harbor_lamp(mb: MeshBuilder, x: float, y0: float, z: float, height: float = 2.6) -> None:
    """Vintage cast-iron Canalave harbor streetlamp with glowing warm lantern."""
    # Stone/iron plinth base
    mb.box("cn_steel", x - 0.16, y0, z - 0.16, x + 0.16, y0 + 0.28, z + 0.16, uv_scale=1.0)
    # Tapered iron post
    post_top = y0 + height - 0.65
    mb.box("cn_steel", x - 0.075, y0 + 0.28, z - 0.075, x + 0.075, post_top, z + 0.075, uv_scale=1.0)
    # Lantern collar
    mb.box("cn_steel", x - 0.22, post_top, z - 0.22, x + 0.22, post_top + 0.10, z + 0.22, uv_scale=1.0)
    # Glowing amber lantern glass (unlit emissive cn_lamp!)
    l0 = post_top + 0.10
    l1 = l0 + 0.48
    mb.box("cn_lamp", x - 0.20, l0, z - 0.20, x + 0.20, l1, z + 0.20,
           faces="south,north,west,east", uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 245, 200))
    # Pyramidal wrought-iron lantern cap + finial
    mb.box("cn_steel", x - 0.28, l1, z - 0.28, x + 0.28, l1 + 0.08, z + 0.28, uv_scale=1.0)
    mb.pyramid("cn_steel", x, l1 + 0.08, z, 0.25, 0.25, 0.28)


def add_wooden_railing(
    mb: MeshBuilder,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    y0: float,
    height: float = 0.72,
    post_step: float = 0.9,
) -> None:
    """Chunky Gen 4/5 warm cedar harbor railing (top rail, lower rail, sturdy posts)."""
    dx, dz = x1 - x0, z1 - z0
    ln = math.hypot(dx, dz)
    if ln < 0.05:
        return
    # Determine orientation (axis-aligned or general)
    if abs(dz) < 0.01:
        # East-West railing
        xa, xb = min(x0, x1), max(x0, x1)
        mb.box("cn_wood", xa, y0 + height - 0.14, z0 - 0.11, xb, y0 + height, z0 + 0.11, uv_scale=0.5)
        mb.box("cn_wood", xa, y0 + 0.18, z0 - 0.07, xb, y0 + 0.30, z0 + 0.07, uv_scale=0.5)
        steps = max(1, int(round((xb - xa) / post_step)))
        for i in range(steps + 1):
            px = xa + (xb - xa) * i / steps
            r = 0.11 if i in (0, steps) else 0.07
            ph = height + (0.06 if i in (0, steps) else -0.02)
            mb.box("cn_wood", px - r, y0, z0 - r, px + r, y0 + ph, z0 + r, uv_scale=0.5)
    else:
        # North-South railing
        za, zb = min(z0, z1), max(z0, z1)
        mb.box("cn_wood", x0 - 0.11, y0 + height - 0.14, za, x0 + 0.11, y0 + height, zb, uv_scale=0.5)
        mb.box("cn_wood", x0 - 0.07, y0 + 0.18, za, x0 + 0.07, y0 + 0.30, zb, uv_scale=0.5)
        steps = max(1, int(round((zb - za) / post_step)))
        for i in range(steps + 1):
            pz = za + (zb - za) * i / steps
            r = 0.11 if i in (0, steps) else 0.07
            ph = height + (0.06 if i in (0, steps) else -0.02)
            mb.box("cn_wood", x0 - r, y0, pz - r, x0 + r, y0 + ph, pz + r, uv_scale=0.5)


def add_harbor_bench(mb: MeshBuilder, cx: float, y0: float, cz: float, facing: str) -> None:
    """Wooden harbor park bench with seat, slatted backrest, and side legs."""
    if facing == "east":
        # Runs N-S (length 1.6 along Z), backrest on West
        mb.box("cn_wood", cx - 0.28, y0 + 0.30, cz - 0.80, cx + 0.28, y0 + 0.42, cz + 0.80, uv_scale=0.5)
        mb.box("cn_wood", cx - 0.32, y0 + 0.42, cz - 0.80, cx - 0.18, y0 + 0.85, cz + 0.80, uv_scale=0.5)
        mb.box("cn_steel", cx - 0.26, y0, cz - 0.72, cx + 0.24, y0 + 0.30, cz - 0.56, uv_scale=1.0)
        mb.box("cn_steel", cx - 0.26, y0, cz + 0.56, cx + 0.24, y0 + 0.30, cz + 0.72, uv_scale=1.0)
    elif facing == "west":
        mb.box("cn_wood", cx - 0.28, y0 + 0.30, cz - 0.80, cx + 0.28, y0 + 0.42, cz + 0.80, uv_scale=0.5)
        mb.box("cn_wood", cx + 0.18, y0 + 0.42, cz - 0.80, cx + 0.32, y0 + 0.85, cz + 0.80, uv_scale=0.5)
        mb.box("cn_steel", cx - 0.24, y0, cz - 0.72, cx + 0.26, y0 + 0.30, cz - 0.56, uv_scale=1.0)
        mb.box("cn_steel", cx - 0.24, y0, cz + 0.56, cx + 0.26, y0 + 0.30, cz + 0.72, uv_scale=1.0)
    else:  # facing north
        mb.box("cn_wood", cx - 0.80, y0 + 0.30, cz - 0.28, cx + 0.80, y0 + 0.42, cz + 0.28, uv_scale=0.5)
        mb.box("cn_wood", cx - 0.80, y0 + 0.42, cz + 0.18, cx + 0.80, y0 + 0.85, cz + 0.32, uv_scale=0.5)
        mb.box("cn_steel", cx - 0.72, y0, cz - 0.24, cx - 0.56, y0 + 0.30, cz + 0.26, uv_scale=1.0)
        mb.box("cn_steel", cx + 0.56, y0, cz - 0.24, cx + 0.72, y0 + 0.30, cz + 0.26, uv_scale=1.0)


# MAP_048 tree anchors (cx, ground y, cz). The east row continues the surviving
# stock row in this chunk at x=63, z=715, 717, ... and meets MAP_173's x=65 row;
# the old staggered second row put canopy planes over the Harbor Inn roof.
HARBOR_PLANTER_TREES = [(47.8, 0.0, 705.0), (47.8, 0.0, 707.0)]
HARBOR_EAST_TREES = [(63.0, 0.01, float(z)) for z in (705, 707, 709, 711, 713)]
LIBRARY_TERRACE_TREES = [(33.0, 0.01, float(z)) for z in (705, 707, 709, 711, 713)]
MAP048_TREES = HARBOR_PLANTER_TREES + HARBOR_EAST_TREES + LIBRARY_TERRACE_TREES


def add_pine_tree(mb: MeshBuilder, cx: float, y0: float, cz: float) -> None:
    """One stock tree01 tree, with the geometry its texture was painted for.

    tree01 is not a tileable foliage texture. Its 64x64 image is an atlas of
    four transparent cutouts -- crown, middle canopy, lower canopy/trunk and
    the flat ground contact -- and each cutout belongs on one south-facing
    quad with the matching sub-rectangle. These offsets and UVs are the intact
    tree01_lm40 tree at (63, 715) in MAP_048, measured from its anchor.

    Mapping the whole atlas onto pyramids, as this used to do, drew all four
    cutouts and their transparent gaps on every pyramid face, doubled by the
    double-sided material. That is the floating blobs either side of the
    yacht. The cutouts already carry the trunk, so there is no trunk box.
    """
    # (half width, low y, low z, high y, high z, uv rect), in stock draw order
    layers = [
        (0.6875, 1.8555, 0.1260, 2.6445, -1.0010, (0.0, 0.65625, 0.34375, 1.0)),
        (1.03125, 1.1494, 0.4551, 2.2256, -1.0801, (0.0, 0.0, 0.53125, 0.46875)),
        (1.25, 0.4531, 0.6201, 1.6719, -1.1201, (0.34375, 0.4375, 1.0, 1.0)),
        (1.0, 0.0566, 0.9375, 0.0566, -0.9375, (0.53125, 0.0, 1.0, 0.4375)),
    ]
    for half, y_lo, z_lo, y_hi, z_hi, (u0, v0, u1, v1) in layers:
        mb.quad("tree01_cn",
                (cx - half, y0 + y_lo, cz + z_lo), (cx + half, y0 + y_lo, cz + z_lo),
                (cx + half, y0 + y_hi, cz + z_hi), (cx - half, y0 + y_hi, cz + z_hi),
                [(u0, v1), (u1, v1), (u1, v0), (u0, v0)])


def add_suspension_tower(mb: MeshBuilder, tx: float, tz_center: float, deck_y: float = 1.6) -> None:
    """Monumental Canalave Bay twin-pylon stone-and-steel suspension bridge tower."""
    zn = tz_center - 2.35  # north pylon center
    zs = tz_center + 2.35  # south pylon center
    top_y = 9.0

    # Massive waterfront foundation piers rising out of the bay water
    for pz in (zn, zs):
        mb.box("cn_stone", tx - 0.85, -0.60, pz - 0.85, tx + 0.85, deck_y + 0.15, pz + 0.85, uv_scale=0.5)
        # Waterline stone cutwater lip
        mb.box("cn_stone", tx - 1.00, -0.60, pz - 1.00, tx + 1.00, 0.10, pz + 1.00, uv_scale=0.5)

        # Lower pylon shaft (deck_y -> 5.4)
        mb.box("cn_stone", tx - 0.62, deck_y + 0.15, pz - 0.62, tx + 0.62, 5.4, pz + 0.62, uv_scale=0.5)
        # Mid stone cornice ledge
        mb.box("cn_steel", tx - 0.74, 5.35, pz - 0.74, tx + 0.74, 5.65, pz + 0.74, uv_scale=0.5)
        # Upper tapered pylon shaft (5.65 -> top_y)
        mb.box("cn_stone", tx - 0.50, 5.65, pz - 0.50, tx + 0.50, top_y, pz + 0.50, uv_scale=0.5)
        # Crown stone capital
        mb.box("cn_steel", tx - 0.62, top_y - 0.25, pz - 0.62, tx + 0.62, top_y + 0.10, pz + 0.62, uv_scale=0.5)
        # Spire pinnacle
        mb.pyramid("cn_stone", tx, top_y + 0.10, pz, 0.42, 0.42, 1.15)
        # Warm glowing aviation beacon right below spire tip
        mb.box("cn_lamp", tx - 0.16, top_y + 1.15, pz - 0.16, tx + 0.16, top_y + 1.45, pz + 0.16,
               uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 220, 140))

    # Cross-beams spanning across the roadway between north and south pylons
    # Lower portal beam (y = 4.6..5.35)
    mb.box("cn_stone", tx - 0.44, 4.65, zn + 0.55, tx + 0.44, 5.40, zs - 0.55,
           faces="top,bottom,west,east", uv_scale=0.5)
    # Decorative steel truss arch trim under lower beam
    mb.box("cn_truss", tx - 0.46, 4.10, zn + 0.60, tx + 0.46, 4.65, zs - 0.60,
           faces="west,east", uv_scale=0.5)
    # Upper crown portal beam (y = 7.7..8.5)
    mb.box("cn_stone", tx - 0.38, 7.65, zn + 0.48, tx + 0.38, 8.45, zs - 0.48,
           faces="top,bottom,west,east", uv_scale=0.5)
    # Steel X-bracing between lower & upper beams
    mb.beam("cn_steel", (tx, 5.4, zn + 0.5), (tx, 7.65, zs - 0.5), 0.12)
    mb.beam("cn_steel", (tx, 5.4, zs - 0.5), (tx, 7.65, zn + 0.5), 0.12)


def add_suspension_cables(
    mb: MeshBuilder,
    x_west_anch: float,
    x_west_twr: float,
    x_east_twr: float,
    x_east_anch: float,
    z_line: float,
    deck_y: float = 1.6,
    tower_y: float = 8.45,
    sag_y: float = 3.65,
) -> None:
    """True parabolic catenary suspension cables + vertical suspenders along z_line."""
    # Main central catenary span (16 smooth segments)
    n_main = 16
    mid_x = 0.5 * (x_west_twr + x_east_twr)
    half_span = 0.5 * (x_east_twr - x_west_twr)

    def main_y(x: float) -> float:
        t = (x - mid_x) / half_span
        return sag_y + (tower_y - sag_y) * (t * t)

    pts_main = []
    for i in range(n_main + 1):
        x = x_west_twr + (x_east_twr - x_west_twr) * i / n_main
        pts_main.append((x, main_y(x), z_line))
    for i in range(n_main):
        mb.beam("cn_cable", pts_main[i], pts_main[i + 1], 0.11, uv_scale=1.5)
    # Vertical suspender rods along main span
    for i in range(1, n_main):
        if i % 2 == 1:
            x, y, z = pts_main[i]
            mb.beam("cn_cable", (x, y, z), (x, deck_y + 0.1, z), 0.045, uv_scale=2.0)

    # West backstay (tower -> west anchorage)
    n_side = 6
    pts_w = []
    for i in range(n_side + 1):
        u = i / n_side
        x = x_west_anch + (x_west_twr - x_west_anch) * u
        y = (deck_y + 0.5) + (tower_y - (deck_y + 0.5)) * (u ** 1.65)
        pts_w.append((x, y, z_line))
    for i in range(n_side):
        mb.beam("cn_cable", pts_w[i], pts_w[i + 1], 0.11, uv_scale=1.5)
        if i in (2, 4):
            x, y, z = pts_w[i]
            mb.beam("cn_cable", (x, y, z), (x, deck_y + 0.1, z), 0.045, uv_scale=2.0)

    # East backstay (tower -> east anchorage)
    pts_e = []
    for i in range(n_side + 1):
        u = i / n_side
        x = x_east_anch - (x_east_anch - x_east_twr) * u
        y = (deck_y + 0.5) + (tower_y - (deck_y + 0.5)) * (u ** 1.65)
        pts_e.append((x, y, z_line))
    for i in range(n_side):
        mb.beam("cn_cable", pts_e[i], pts_e[i + 1], 0.11, uv_scale=1.5)
        if i in (2, 4):
            x, y, z = pts_e[i]
            mb.beam("cn_cable", (x, y, z), (x, deck_y + 0.1, z), 0.045, uv_scale=2.0)


def add_horizon_skyline_props(mb: MeshBuilder) -> None:
    """Distant low-poly Canalave Bay skyline silhouettes: Iron Island Lighthouse,
    copper-domed Canalave Harbor Pavilion, yellow port cranes, and city silhouette."""
    # 1. Iron Island rocky headland + iconic red-and-white Lighthouse (center-north bay, framed through bridge!)
    ix, iz = 49.0, 676.0
    # Stepped rocky island mound rising out of the bay
    mb.box("cn_skyline", ix - 3.4, -0.55, iz - 2.0, ix + 3.4, 0.35, iz + 2.2,
           uv_rect=(0.76, 0.1, 0.99, 0.95))
    mb.box("cn_skyline", ix - 2.4, 0.35, iz - 1.5, ix + 2.4, 1.15, iz + 1.5,
           uv_rect=(0.76, 0.05, 0.99, 0.70))
    mb.pyramid("cn_skyline", ix - 1.3, 1.15, iz - 0.3, 1.4, 1.1, 1.15, uv_rect=(0.76, 0.05, 0.99, 0.65))
    # Red-and-white striped Lighthouse tower
    lx, lz = ix + 0.6, iz + 0.1
    mb.box("cn_lighthouse", lx - 0.55, 1.10, lz - 0.55, lx + 0.55, 4.35, lz + 0.55,
           uv_rect=(0.0, 0.0, 1.0, 1.0))
    # Gallery ring
    mb.box("cn_steel", lx - 0.72, 4.35, lz - 0.72, lx + 0.72, 4.55, lz + 0.72, uv_scale=1.0)
    # Glowing lantern room (unlit emissive cn_lamp!)
    mb.box("cn_lamp", lx - 0.45, 4.55, lz - 0.45, lx + 0.45, 5.15, lz + 0.45,
           uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 245, 180))
    # Crimson lighthouse cap
    mb.pyramid("cn_lighthouse", lx, 5.15, lz, 0.55, 0.55, 0.65, uv_rect=(0.1, 0.02, 0.9, 0.22))
    # Tiny keeper's cottage beside lighthouse
    mb.box("cn_lighthouse", ix - 1.2, 1.10, iz + 0.2, ix - 0.2, 1.95, iz + 1.0, uv_rect=(0.1, 0.28, 0.9, 0.48))
    mb.pyramid("cn_lighthouse", ix - 0.7, 1.95, iz + 0.6, 0.60, 0.50, 0.48, uv_rect=(0.1, 0.02, 0.9, 0.22))

    # 2. West Harbor Waterfront Skyline + Copper-Domed Pavilion + Yellow Port Cranes (left horizon!)
    # Positioned at x=30..44 so they frame cleanly on the left side of the Overlook viewport!
    towers = [
        (30.0, 673.0, 2.8, 5.8),
        (33.2, 672.5, 3.0, 7.6),
        (36.6, 673.2, 2.5, 6.4),
        (39.4, 673.5, 2.6, 5.2),
        (42.2, 673.0, 2.4, 6.0),
    ]
    for bx, bz, bw, bh in towers:
        mb.box("cn_skyline", bx, -0.55, bz - 1.2, bx + bw, bh, bz + 1.2,
               uv_rect=(0.01, 0.02, 0.24, 0.98))
        # Warm glowing harbor skyline window accents (emissive cn_lamp, sparkles at Sunset & Night!)
        mb.quad("cn_lamp",
                (bx + 0.45, bh - 1.35, bz + 1.23), (bx + bw - 0.45, bh - 1.35, bz + 1.23),
                (bx + bw - 0.45, bh - 0.95, bz + 1.23), (bx + 0.45, bh - 0.95, bz + 1.23),
                [(0.15, 0.15), (0.85, 0.15), (0.85, 0.85), (0.15, 0.85)], color=(255, 225, 145))
        mb.quad("cn_lamp",
                (bx + 0.55, bh * 0.52, bz + 1.23), (bx + bw - 0.75, bh * 0.52, bz + 1.23),
                (bx + bw - 0.75, bh * 0.52 + 0.35, bz + 1.23), (bx + 0.55, bh * 0.52 + 0.35, bz + 1.23),
                [(0.15, 0.15), (0.85, 0.15), (0.85, 0.85), (0.15, 0.85)], color=(255, 220, 140))

    # Classical Copper-Domed Canalave Harbor Library/Pavilion silhouette (x=38.5, z=677.5)
    px, pz = 38.5, 677.5
    mb.box("cn_stone", px - 2.6, -0.55, pz - 1.8, px + 2.6, 0.35, pz + 1.8, uv_scale=0.5)
    mb.box("cn_skyline", px - 2.2, 0.35, pz - 1.5, px + 2.2, 2.45, pz + 1.5,
           uv_rect=(0.26, 0.52, 0.49, 0.98))
    # Drum + Copper dome + spire
    mb.box("cn_skyline", px - 1.55, 2.45, pz - 1.35, px + 1.55, 3.35, pz + 1.35,
           uv_rect=(0.26, 0.05, 0.49, 0.48))
    mb.pyramid("cn_skyline", px, 3.35, pz, 1.45, 1.25, 1.65, uv_rect=(0.26, 0.02, 0.49, 0.45))
    mb.box("cn_lamp", px - 0.18, 4.90, pz - 0.18, px + 0.18, 5.30, pz + 0.18,
           uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 225, 150))

    # Two Iconic Yellow Gantry Port Cranes (x=33.0 and x=35.4, z=677.5)
    for cx in (32.8, 35.2):
        cz = 677.5
        mb.box("cn_skyline", cx - 0.25, -0.5, cz - 0.25, cx + 0.25, 4.8, cz + 0.25,
               uv_rect=(0.51, 0.02, 0.74, 0.98))
        mb.beam("cn_skyline", (cx, 3.8, cz), (cx + 2.1, 5.5, cz + 0.4), 0.14)
        mb.beam("cn_skyline", (cx, 4.7, cz), (cx + 1.8, 5.2, cz + 0.3), 0.08)

    # 3. East Distant Harbor Breakwater & Cranes (far right horizon for 16:9 widescreen balance!)
    for bx, bz, bw, bh in [(62.5, 673.5, 2.8, 4.6), (65.8, 673.0, 3.0, 6.0), (69.2, 674.0, 2.6, 4.2)]:
        mb.box("cn_skyline", bx, -0.55, bz - 1.2, bx + bw, bh, bz + 1.2,
               uv_rect=(0.01, 0.02, 0.24, 0.98))
        mb.quad("cn_lamp",
                (bx + 0.5, bh - 1.2, bz + 1.23), (bx + bw - 0.5, bh - 1.2, bz + 1.23),
                (bx + bw - 0.5, bh - 0.85, bz + 1.23), (bx + 0.5, bh - 0.85, bz + 1.23),
                [(0.15, 0.15), (0.85, 0.15), (0.85, 0.85), (0.15, 0.85)], color=(255, 225, 145))
    mb.box("cn_skyline", 64.2, -0.5, 677.2, 64.7, 4.2, 677.7, uv_rect=(0.51, 0.02, 0.74, 0.98))
    mb.beam("cn_skyline", (64.45, 3.3, 677.45), (62.5, 4.7, 677.8), 0.13)


# ---------------------------------------------------------------------------
# Material Definitions (matching map_texture_set_015.nsbtx)
# ---------------------------------------------------------------------------

def make_materials() -> list[dict]:
    def lit_mat(name: str, tex: str, size: list[int], cull: str = "back", pal: str | None = None, c0: bool = False) -> dict:
        return {
            "name": name,
            "texture": tex,
            "palette": pal or (tex + "_pl"),
            "size": size,
            "alpha": 31,
            "repeat": [True, True],
            "polygon_attr": {
                "lights": 1,
                "cull": cull,
                "fog": True,
                "alpha": 31,
                "polygon_id": 0,
            },
            "tex_param": {
                "repeat_s": True,
                "repeat_t": True,
                "color0_transparent": c0,
            },
        }

    def emissive_mat(name: str, tex: str, size: list[int], cull: str = "back") -> dict:
        return {
            "name": name,
            "texture": tex,
            "palette": tex + "_pl",
            "size": size,
            "alpha": 31,
            "repeat": [True, True],
            "polygon_attr": {
                "lights": 0,
                "cull": cull,
                "fog": False,
                "alpha": 31,
                "polygon_id": 0,
            },
            "tex_param": {
                "repeat_s": True,
                "repeat_t": True,
                "color0_transparent": False,
            },
        }

    return [
        lit_mat("sea_cn", "sea", [16, 16], pal="sea"),
        lit_mat("ngrass_cn", "ngrass", [16, 16], pal="grass"),
        lit_mat("tree01_cn", "tree01", [64, 64], pal="tree01", c0=True),
        lit_mat("cn_plaza", "cn_plaza", [32, 32]),
        lit_mat("cn_wood", "cn_wood", [32, 32]),
        lit_mat("cn_stone", "cn_stone", [32, 32]),
        lit_mat("cn_steel", "cn_steel", [32, 32]),
        lit_mat("cn_truss", "cn_truss", [32, 32], cull="none", c0=True),
        lit_mat("cn_cable", "cn_cable", [16, 16], cull="none"),
        lit_mat("cn_road", "cn_road", [32, 32]),
        lit_mat("cn_brick", "cn_brick", [32, 32]),
        lit_mat("cn_skyline", "cn_skyline", [64, 32]),
        lit_mat("cn_lighthouse", "cn_lighthouse", [32, 32]),
        emissive_mat("cn_gate", "cn_gate", [32, 32], cull="none"),
        emissive_mat("cn_lamp", "cn_lamp", [32, 32], cull="none"),
    ]


# ---------------------------------------------------------------------------
# BDHC Plate Helper
# ---------------------------------------------------------------------------

def flat_plate(lx0: float, lz0: float, lx1: float, lz1: float, h_tiles: float):
    """Horizontal BDHC plate in chunk-local tile coordinates (0..32) at world height h_tiles."""
    # Exact Lake Verity collision.py convention:
    # BDHC coordinates are chunk-centered fx32 world units: (lx - 16) * 16 * FX
    # Plane eq: nx*x + ny*y + nz*z + d = 0 -> with n=(0, FX, 0), d = -world_y * FX
    FX = mapdata.FX
    x0 = round((lx0 - 16.0) * 16.0 * FX)
    z0 = round((lz0 - 16.0) * 16.0 * FX)
    x1 = round((lx1 - 16.0) * 16.0 * FX)
    z1 = round((lz1 - 16.0) * 16.0 * FX)
    d = round(-h_tiles * 16.0 * FX)
    return (x0, z0, x1, z1, (0, FX, 0), d)


def sloped_z_plate(lx0: float, lz0: float, lx1: float, lz1: float, h_at_z0: float, h_at_z1: float):
    """Sloped BDHC plate linear in Z from h_at_z0 (at lz0) to h_at_z1 (at lz1)."""
    FX = mapdata.FX
    x0 = round((lx0 - 16.0) * 16.0 * FX)
    z0 = round((lz0 - 16.0) * 16.0 * FX)
    x1 = round((lx1 - 16.0) * 16.0 * FX)
    z1 = round((lz1 - 16.0) * 16.0 * FX)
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
    return (x0, z0, x1, z1, (0, ny, nz), d)


def merge_non_overlapping_bdhc(grid_32: list[list[float | None]], extra_slopes: list[tuple]) -> list[tuple]:
    """Merges a 32x32 grid of flat heights (None = covered by a slope plate) into
    strictly non-overlapping maximal rectangles + appends extra_slopes. Guarantees
    BDHC strips have zero ambiguity."""
    used = [[False] * 32 for _ in range(32)]
    out = []
    for lz in range(32):
        for lx in range(32):
            v = grid_32[lz][lx]
            if used[lz][lx] or v is None:
                continue
            w = 1
            while lx + w < 32 and not used[lz][lx + w] and grid_32[lz][lx + w] == v:
                w += 1
            d = 1
            while lz + d < 32 and all(not used[lz + d][lx + k] and grid_32[lz + d][lx + k] == v for k in range(w)):
                d += 1
            for dz in range(d):
                for k in range(w):
                    used[lz + dz][lx + k] = True
            out.append(flat_plate(float(lx), float(lz), float(lx + w), float(lz + d), v))
    out.extend(extra_slopes)
    return out


# ---------------------------------------------------------------------------
# Chunk (1, 21) — MAP_681: Canalave Bay & Grand Suspension Bridge
# ---------------------------------------------------------------------------

def build_chunk_681() -> bytes:
    mb = MeshBuilder()
    deck_y = 1.6  # mesh y = 1.6 -> BDHC height = 2.6 (2.1 tiles above sea y=-0.5!)

    # 1. Full 32x32 animated sea plane (y = -0.5)
    # Split into 4x4 tile quads so DS texture UV precision stays rock-solid
    for iz in range(0, 32, 4):
        for ix in range(0, 32, 4):
            wx0, wz0 = 32 + ix, 672 + iz
            wx1, wz1 = wx0 + 4, wz0 + 4
            mb.quad(
                "sea_cn",
                (wx0, -0.5, wz0), (wx0, -0.5, wz1), (wx1, -0.5, wz1), (wx1, -0.5, wz0),
                [(0.0, 0.0), (0.0, 4.0), (4.0, 4.0), (4.0, 0.0)],
            )

    # 2. North edge of Harbor Overlook Plaza (x=49..61, z=702..704, y=0.0)
    mb.box("cn_plaza", 49.0, -0.55, 702.0, 61.0, 0.0, 704.0, uv_scale=0.5, faces="top")
    mb.box("cn_stone", 49.0, -0.55, 702.0, 61.0, 0.0, 704.0, uv_scale=0.5, faces="north,west,east")
    # Overlook north wooden railing (x=49.1..57.6, z=702.18)
    add_wooden_railing(mb, 49.15, 702.18, 57.55, 702.18, 0.0)
    add_wooden_railing(mb, 49.15, 702.18, 49.15, 704.0, 0.0)

    # 3. Canalave Skyway Gatehouse (north half z=701.8..704.0; south half in MAP_048!)
    # Sleek angled steel shell flanking the open walk-through passage (x=58.0..60.8)
    # Roof & East outer wall
    mb.box("cn_steel", 57.6, 2.65, 701.8, 61.4, 3.25, 704.0, uv_scale=0.5)
    mb.box("cn_steel", 60.8, 0.0, 701.8, 61.4, 2.65, 704.0, uv_scale=0.5)
    # West frame pillar north of doorway (z=701.8..702.35) — wide open glowing doorway!
    mb.box("cn_steel", 57.6, 0.0, 701.8, 58.15, 2.65, 702.35, uv_scale=0.5)
    # Bright warm illuminated interior portal wall (glows visibly from the Overlook!)
    mb.quad("cn_gate",
            (60.72, 0.02, 701.9), (60.72, 0.02, 704.0), (60.72, 2.62, 704.0), (60.72, 2.62, 701.9),
            [(0.05, 0.72), (0.95, 0.72), (0.95, 0.28), (0.05, 0.28)], color=(255, 242, 196))
    # Subtle glowing threshold trim on west edge of doorway
    mb.quad("cn_gate",
            (58.18, 0.02, 702.35), (58.18, 0.02, 704.0), (58.18, 2.62, 704.0), (58.18, 2.62, 702.35),
            [(0.15, 0.70), (0.85, 0.70), (0.85, 0.30), (0.15, 0.30)], color=(255, 244, 200))
    # Framing evergreen pine on far-west edge of Overlook north planter (peeks behind left streetlamp!)
    mb.box("cn_stone", 46.6, -0.55, 702.0, 49.0, 0.0, 704.0, uv_scale=0.5, faces="top,north,west")
    add_pine_tree(mb, 47.8, 0.0, 703.0)
    # Glowing cyan header light bar on the west face (facing the Overlook!)
    mb.quad("cn_gate",
            (57.56, 2.74, 702.1), (57.56, 2.74, 704.0), (57.56, 3.12, 704.0), (57.56, 3.12, 702.1),
            [(0.05, 0.22), (0.95, 0.22), (0.95, 0.02), (0.05, 0.02)], color=(235, 252, 255))
    # Red welcome mat at the gatehouse doorway threshold (x=57.2..58.2, z=702.8..704.0)
    mb.quad("cn_gate",
            (57.15, 0.02, 702.8), (57.15, 0.02, 704.0), (58.25, 0.02, 704.0), (58.25, 0.02, 702.8),
            [(0.02, 0.76), (0.02, 0.98), (0.98, 0.98), (0.98, 0.76)], color=(255, 235, 235))

    # 4. East Bridge Approach Ramp (x=57.8..60.8, z=694.0..702.0, rising y=0.0 -> deck_y)
    r_steps = 8
    for i in range(r_steps):
        za = 702.0 - i * (8.0 / r_steps)
        zb = 702.0 - (i + 1) * (8.0 / r_steps)
        ya = deck_y * (i / r_steps)
        yb = deck_y * ((i + 1) / r_steps)
        # Road surface (sloped quad)
        mb.quad("cn_road",
                (57.8, yb, zb), (57.8, ya, za), (60.8, ya, za), (60.8, yb, zb),
                [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
        # Side stone/steel support walls down to bay
        mb.quad("cn_steel",
                (57.8, -0.55, zb), (57.8, -0.55, za), (57.8, ya, za), (57.8, yb, zb),
                [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)])
        mb.quad("cn_steel",
                (60.8, -0.55, za), (60.8, -0.55, zb), (60.8, yb, zb), (60.8, ya, za),
                [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)])
        # Transparent steel truss railings along both ramp edges
        mb.quad("cn_truss",
                (57.82, yb, zb), (57.82, ya, za), (57.82, ya + 0.72, za), (57.82, yb + 0.72, zb),
                [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)])
        mb.quad("cn_truss",
                (60.78, ya, za), (60.78, yb, zb), (60.78, yb + 0.72, zb), (60.78, ya + 0.72, za),
                [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)])
    # Support piers under East ramp
    mb.box("cn_stone", 57.6, -0.6, 697.5, 61.0, 0.8, 698.6, uv_scale=0.5)

    # 5. Grand Canalave Bay Suspension Bridge Span (x=35.6..60.8, z=690.2..694.0, y=deck_y)
    # Road deck split into 2-tile segments for clean UV tiling
    x = 35.6
    while x < 60.79:
        xn = min(60.8, x + 2.0)
        mb.quad("cn_road",
                (x, deck_y, 690.3), (x, deck_y, 693.9), (xn, deck_y, 693.9), (xn, deck_y, 690.3),
                [(0.0, 0.0), (0.0, 1.0), ((xn - x) * 0.5, 1.0), ((xn - x) * 0.5, 0.0)])
        x = xn
    # Solid steel deck slab & curbs
    mb.box("cn_steel", 35.6, deck_y - 0.25, 690.2, 60.8, deck_y + 0.04, 690.45, uv_scale=0.5)
    mb.box("cn_steel", 35.6, deck_y - 0.25, 693.75, 60.8, deck_y + 0.04, 694.0, uv_scale=0.5)
    # Deep open-lattice steel truss girder beneath the bridge deck (y = 0.65 .. deck_y - 0.20)
    mb.quad("cn_truss",
            (35.6, 0.65, 693.95), (60.8, 0.65, 693.95), (60.8, deck_y - 0.20, 693.95), (35.6, deck_y - 0.20, 693.95),
            [(0.0, 1.0), (12.5, 1.0), (12.5, 0.0), (0.0, 0.0)])
    mb.quad("cn_truss",
            (60.8, 0.65, 690.25), (35.6, 0.65, 690.25), (35.6, deck_y - 0.20, 690.25), (60.8, deck_y - 0.20, 690.25),
            [(0.0, 1.0), (12.5, 1.0), (12.5, 0.0), (0.0, 0.0)])
    # Pedestrian transparent truss safety railings (north span broken cleanly at x=57.6..60.4 for North Gatehouse doorway!)
    mb.quad("cn_truss",
            (35.6, deck_y, 690.28), (57.6, deck_y, 690.28), (57.6, deck_y + 0.72, 690.28), (35.6, deck_y + 0.72, 690.28),
            [(0.0, 1.0), (11.0, 1.0), (11.0, 0.0), (0.0, 0.0)])
    mb.quad("cn_truss",
            (38.8, deck_y, 693.92), (57.8, deck_y, 693.92), (57.8, deck_y + 0.72, 693.92), (38.8, deck_y + 0.72, 693.92),
            [(0.0, 1.0), (9.5, 1.0), (9.5, 0.0), (0.0, 0.0)])
    # Anchorage stone blocks at West & East bridge ends
    mb.box("cn_stone", 34.4, -0.6, 689.7, 36.0, deck_y + 0.75, 694.4, uv_scale=0.5)
    mb.box("cn_stone", 60.4, -0.6, 689.7, 62.0, deck_y + 0.75, 694.4, uv_scale=0.5)

    # 5b. Solid Stone & Plaza North Gatehouse Bridgehead (x=55.6..62.4, z=683.4..690.3, y=deck_y)
    # Supports Sinnoh's real North-South Route Gatehouse (prop_model_039, id=39) at (wx=59.0, wz=687.0)!
    mb.box("cn_plaza", 55.6, -0.6, 683.4, 62.4, deck_y, 690.35, uv_scale=0.5, faces="top")
    mb.box("cn_stone", 55.6, -0.6, 683.4, 62.4, deck_y, 690.35, uv_scale=0.5, faces="north,west,east")
    # Crisp welcome mat threshold at the gatehouse south archway (wx=58..60, wz=689..690.2)
    mb.quad("cn_gate",
            (58.0, deck_y + 0.02, 689.0), (58.0, deck_y + 0.02, 690.15),
            (60.0, deck_y + 0.02, 690.15), (60.0, deck_y + 0.02, 689.0),
            [(0.02, 0.76), (0.02, 0.98), (0.98, 0.98), (0.98, 0.76)], color=(255, 235, 235))

    # 6. Twin Monumental Suspension Towers (East at x=56.5, West at x=41.5)
    add_suspension_tower(mb, 56.5, 692.1, deck_y=deck_y)
    add_suspension_tower(mb, 41.5, 692.1, deck_y=deck_y)

    # 7. Sweeping Parabolic Catenary Suspension Cables & Vertical Suspenders (end at east tower x=56.6 so North Gatehouse & East Ramp are 100% unobstructed!)
    add_suspension_cables(mb, 35.0, 41.5, 56.5, 56.6, 690.25, deck_y=deck_y)
    add_suspension_cables(mb, 35.0, 41.5, 56.5, 56.6, 693.95, deck_y=deck_y)

    # 8. Bridge Deck Harbor Lamps along the span (clear of Gatehouse doorway!)
    for lx in (38.5, 45.2, 49.0, 52.8, 61.4):
        add_harbor_lamp(mb, lx, deck_y, 690.45, height=2.2)

    # 9. West Bridge Approach Ramp (x=35.8..38.8, z=694.0..704.0, descending deck_y -> 0.0)
    w_steps = 10
    for i in range(w_steps):
        za = 694.0 + i * (10.0 / w_steps)
        zb = 694.0 + (i + 1) * (10.0 / w_steps)
        ya = deck_y * (1.0 - i / w_steps)
        yb = deck_y * (1.0 - (i + 1) / w_steps)
        mb.quad("cn_road",
                (35.8, ya, za), (35.8, yb, zb), (38.8, yb, zb), (38.8, ya, za),
                [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
        mb.quad("cn_steel",
                (35.8, -0.55, za), (35.8, -0.55, zb), (35.8, yb, zb), (35.8, ya, za),
                [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)])
        mb.quad("cn_steel",
                (38.8, -0.55, zb), (38.8, -0.55, za), (38.8, ya, za), (38.8, yb, zb),
                [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)])
        mb.quad("cn_truss",
                (35.82, ya, za), (35.82, yb, zb), (35.82, yb + 0.72, zb), (35.82, ya + 0.72, za),
                [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)])
        mb.quad("cn_truss",
                (38.78, yb, zb), (38.78, ya, za), (38.78, ya + 0.72, za), (38.78, yb + 0.72, zb),
                [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)])
    mb.box("cn_stone", 35.6, -0.6, 698.0, 39.0, 0.8, 699.2, uv_scale=0.5)

    # NOTE: Removed legacy add_horizon_skyline_props(mb) — no floating low-poly
    # buildings, cranes, or box lighthouse in Canalave Bay! Clean open ocean only.

    # Compile NSBMD
    mesh_doc = {
        "name": "canalave_bay",
        "origin_tile": list(CH681_ORIGIN),
        "materials": make_materials(),
        "meshes": list(mb.meshes.values()),
    }
    model = nsbmd.mesh_to_model(mesh_doc, CH681_ORIGIN, name="map_data_681")
    bmd_bytes = nsbmd.build_bmd([model])

    # Build Permissions (32x32 grid, local x = wx - 32, local z = wz - 672)
    # 0x8000 = blocked, 0x0000 = walkable, 0x8010 = blocked water, 0x006E = WARP_ENTRANCE_NORTH
    perms = [[0x8010 for _ in range(32)] for _ in range(32)]
    # Overlook north edge (wx=50..57, wz=703; gatehouse passage wx=58..60, wz=702..703)
    for wx in range(50, 58):
        perms[703 - 672][wx - 32] = 0x0000
    for wz in (702, 703):
        for wx in range(58, 61):
            perms[wz - 672][wx - 32] = 0x0000
    # East bridge ramp (wx=58..60, wz=694..701)
    for wz in range(694, 702):
        for wx in range(58, 61):
            perms[wz - 672][wx - 32] = 0x0000
    # Main suspension bridge deck (wx=36..60, wz=691..693) + North Gatehouse approach (wx=58..59, wz=690)
    for wz in range(691, 694):
        for wx in range(36, 61):
            perms[wz - 672][wx - 32] = 0x0000
    for wx in (58, 59):
        perms[690 - 672][wx - 32] = 0x0000  # walkable threshold right outside Gatehouse archway
        perms[689 - 672][wx - 32] = 0x006E  # TILE_BEHAVIOR_WARP_ENTRANCE_NORTH -> Canalave North Gatehouse!
    # West bridge ramp (wx=36..38, wz=694..703)
    for wz in range(694, 704):
        for wx in range(36, 39):
            perms[wz - 672][wx - 32] = 0x0000

    # Build strictly non-overlapping BDHC height plates!
    hgrid: list[list[float | None]] = [[0.5 for _ in range(32)] for _ in range(32)]
    # Overlook plaza north half (lx=17..28 -> wx=49..60, lz=30..31 -> wz=702..703 -> h=1.0)
    for lz in range(30, 32):
        for lx in range(17, 29):
            hgrid[lz][lx] = 1.0
    # Main suspension bridge span (lx=4..28 -> wx=36..60, lz=18..21 -> wz=690..693 -> h=2.6)
    for lz in range(18, 22):
        for lx in range(4, 29):
            hgrid[lz][lx] = 1.0 + deck_y
    # North Gatehouse bridgehead platform (lx=23..30 -> wx=55..62, lz=11..18 -> wz=683..690 -> h=2.6)
    for lz in range(11, 18):
        for lx in range(23, 31):
            hgrid[lz][lx] = 1.0 + deck_y
    # Clear flat grid cells under East ramp (lx=26..28, lz=22..29) and West ramp (lx=4..6, lz=22..31)
    for lz in range(22, 30):
        for lx in range(26, 29):
            hgrid[lz][lx] = None
    for lz in range(22, 32):
        for lx in range(4, 7):
            hgrid[lz][lx] = None
    slope_plates = [
        # East ramp: lz=22 (h=2.6) -> lz=30 (h=1.0)
        sloped_z_plate(26.0, 22.0, 29.0, 30.0, 1.0 + deck_y, 1.0),
        # West ramp: lz=22 (h=2.6) -> lz=32 (h=1.0)
        sloped_z_plate(4.0, 22.0, 7.0, 32.0, 1.0 + deck_y, 1.0),
    ]
    plates = merge_non_overlapping_bdhc(hgrid, slope_plates)
    bdhc_dict = mapdata.build_bdhc(plates)
    # Self-check BDHC heights at key walkable tiles!
    for wx, wz, exp_h in [
        (54, 703, 1.0),
        (59, 701, 1.0 + deck_y * (0.5 / 8.0)),
        (59, 695, 1.0 + deck_y * (6.5 / 8.0)),
        (49, 692, 1.0 + deck_y),
        (58, 689, 1.0 + deck_y),
        (37, 698, 1.0 + deck_y * (5.5 / 10.0)),
        (48, 680, 0.5),
    ]:
        tx, tz = mapdata.tile_centre(wx - 32, wz - 672)
        got = mapdata.height_at(bdhc_dict, tx, tz) / 65536.0
        assert abs(got - exp_h) < 0.05, f"MAP_681 BDHC ({wx},{wz}): got {got:.3f}, expected {exp_h:.3f}"
    bdhc_bytes = mapdata.write_bdhc(bdhc_dict)
    perm_bytes = mapdata.write_permissions(perms)
    # Real Sinnoh North-South Route Gatehouse prop (prop_model_039, id=39) centered at (wx=59.0 -> lx=27.0, wz=687.0 -> lz=15.0, y=1.0+deck_y)
    # Matches MAP_152 exact alignment: south doorway warp tiles at (cx-1, cx, cz+2) = (lx=26,27, lz=17) = (wx=58,59, wz=689)!
    props_bytes = mapdata.write_props([
        {
            "model": 39,
            "pos": [int(round((27.0 - 16.0) * 65536)), int(round((1.0 + deck_y) * 65536)), int(round((15.0 - 16.0) * 65536))],
        }
    ])

    polys = sum(len(me["tris"]) + len(me["quads"]) for me in mb.meshes.values())
    print(f"map_data_681 (Canalave Bay + Skybridge + North Gatehouse): {polys} polys, model={len(bmd_bytes)}B")
    return mapdata.pack(perm_bytes, props_bytes, bmd_bytes, bdhc_bytes)


# ---------------------------------------------------------------------------
# Chunk (1, 22) — MAP_048: Upgraded Canalave North Promenade, Overlook & Garius Bridge
# ---------------------------------------------------------------------------

def build_chunk_048() -> bytes:
    # Always start cleanly from stock `main` map_data_048.bin
    raw = subprocess.check_output(["git", "show", "main:res/field/mapmodels/data/map_data_048.bin"], cwd=str(ROOT))
    u = mapdata.unpack(raw)

    # 1. Decode stock mesh, strip only the north unused sea-edge trees/impediments in z=704..713
    # where our new Overlook Plaza, East Promenade, and West Library Terrace sit.
    bmd = nsbmd.parse_bmd(u["model"])
    stock_mesh = nsbmd.model_to_mesh(bmd["models"][0], list(CH048_ORIGIN))

    def keep_face(mat: str, pts: list[list[float]]) -> bool:
        cx = sum(p[0] for p in pts) / len(pts)
        cz = sum(p[2] for p in pts) / len(pts)
        # Keep the animated sea water plane everywhere!
        if mat.startswith("sea_"):
            return True
        # Strip half-chopped stock tree skirts & dark tree shadows on West Library Terrace (z < 715.2)
        if mat.startswith(("tree01", "tshadow")) and cx < 43.0 and cz < 715.2:
            return False
        # Strip leftover stock horizontal north railings & seawall lips crossing the new walkable terraces
        if mat.startswith("c2_rale") and cz < 715.0 and (cx < 43.3 or cx > 50.7):
            return False
        if mat.startswith("seaside3") and cz < 714.5 and (cx < 43.7 or cx > 50.3):
            return False
        # Keep everything south of z=714 untouched!
        if cz >= 714.0:
            return True
        # Remove old north edge trees/impediments/cliffs/rails in z=704..714 where new waterfront lives
        if cz < 713.5 and (cx < 43.0 or cx > 47.0):
            # Keep Harbor Inn ground (x >= 56, z >= 710.5) so Harbor Inn sits cleanly on its stock pad
            if cx >= 55.8 and cz >= 710.0 and mat.startswith(("c02_base", "c02_road")):
                return True
            return False
        return True

    filtered_meshes = []
    for me in stock_mesh["meshes"]:
        pos = me["positions"]
        new_tris = [t for t in me["tris"] if keep_face(me["material"], [pos[i] for i in t])]
        new_quads = [q for q in me["quads"] if keep_face(me["material"], [pos[i] for i in q])]
        if new_tris or new_quads:
            me2 = dict(me)
            me2["tris"] = new_tris
            me2["quads"] = new_quads
            filtered_meshes.append(me2)

    # 2. Build our new architectural geometry in chunk (1, 22)
    mb = MeshBuilder()

    # A. South half of North Harbor Overlook Plaza (x=49..61, z=704..709, y=0.0)
    mb.box("cn_plaza", 49.0, -0.55, 704.0, 61.0, 0.0, 709.0, uv_scale=0.5, faces="top")
    mb.box("cn_stone", 49.0, -0.55, 704.0, 61.0, 0.0, 709.0, uv_scale=0.5, faces="south,west,east")
    # Flanking timber railings around Overlook Plaza (west edge + south return wings)
    add_wooden_railing(mb, 49.15, 704.0, 49.15, 708.85, 0.0)
    add_wooden_railing(mb, 49.15, 708.85, 51.35, 708.85, 0.0)
    add_wooden_railing(mb, 56.65, 708.85, 60.85, 708.85, 0.0)
    add_wooden_railing(mb, 60.85, 705.25, 60.85, 708.85, 0.0)
    # Harbor bench (right facing north; west colliding bench removed so north-rail Castelia benches stand cleanly!)
    add_harbor_bench(mb, 59.35, 0.0, 707.6, "north")
    # Iconic Vintage Cast-Iron Harbor Streetlamp on the left side of the Overlook!
    add_harbor_lamp(mb, 49.75, 0.0, 704.65, height=2.75)

    # South half of Canalave Skyway Gatehouse (x=57.6..61.4, z=704.0..705.2)
    # Sleek angled portal arch with glowing warm doorway facing the Overlook!
    mb.box("cn_steel", 57.6, 2.65, 704.0, 61.4, 3.25, 705.2, uv_scale=0.5)
    mb.box("cn_steel", 60.8, 0.0, 704.0, 61.4, 2.65, 705.2, uv_scale=0.5)
    mb.box("cn_steel", 57.6, 0.0, 704.8, 61.4, 2.65, 705.2, uv_scale=0.5)
    # Glowing warm portal wall visible straight through the open doorway!
    mb.quad("cn_gate",
            (60.75, 0.02, 704.0), (60.75, 0.02, 704.75), (60.75, 2.62, 704.75), (60.75, 2.62, 704.0),
            [(0.05, 0.72), (0.95, 0.72), (0.95, 0.28), (0.05, 0.28)], color=(255, 236, 180))
    mb.quad("cn_gate",
            (58.2, 0.02, 704.75), (60.75, 0.02, 704.75), (60.75, 2.62, 704.75), (58.2, 2.62, 704.75),
            [(0.05, 0.72), (0.95, 0.72), (0.95, 0.28), (0.05, 0.28)], color=(255, 236, 180))
    # Glowing cyan header light bar on the south-west front face
    mb.quad("cn_gate",
            (57.56, 2.74, 704.0), (57.56, 2.74, 705.0), (57.56, 3.12, 705.0), (57.56, 3.12, 704.0),
            [(0.05, 0.22), (0.95, 0.22), (0.95, 0.02), (0.05, 0.02)], color=(235, 252, 255))
    mb.quad("cn_gate",
            (57.8, 2.74, 705.24), (61.2, 2.74, 705.24), (61.2, 3.12, 705.24), (57.8, 3.12, 705.24),
            [(0.05, 0.22), (0.95, 0.22), (0.95, 0.02), (0.05, 0.02)], color=(235, 252, 255))
    # Red welcome mat at doorway threshold
    mb.quad("cn_gate",
            (57.15, 0.02, 704.0), (57.15, 0.02, 704.75), (58.25, 0.02, 704.75), (58.25, 0.02, 704.0),
            [(0.02, 0.76), (0.02, 0.98), (0.98, 0.98), (0.98, 0.76)], color=(255, 235, 235))

    # Framing Pine Trees on a solid stone planter terrace just west of the Overlook (matching approved mock!)
    mb.box("cn_stone", 46.6, -0.60, 704.0, 49.2, 0.0, 709.0, uv_scale=0.5, faces="top,north,west,south,east")
    for tx, ty, tz in HARBOR_PLANTER_TREES:
        add_pine_tree(mb, tx, ty, tz)

    # Dead-spot #3 fix: ensure animated sea_lm37 water covers x=42.5..51.2, z=704.0..715.0 cleanly
    # (stock sea_lm37 covers z=704..714 across x=39..55 and z=714..717 across x=44..50;
    #  fill the two quay-corner pockets at z=713.95..715.05 so zero black seam can peek under quay walls!)
    for wx0, wx1 in ((42.5, 44.05), (49.95, 51.2)):
        mb.quad(
            "sea_lm37",
            (wx0, -0.50, 713.95),
            (wx0, -0.50, 715.05),
            (wx1, -0.50, 715.05),
            (wx1, -0.50, 713.95),
            [(0.0, 0.0), (0.0, 1.1), (wx1 - wx0, 1.1), (wx1 - wx0, 0.0)],
        )

    # Dead-spot #1 fix: Solid East Embankment & Forest Floor behind Harbor Inn & Gatehouse
    # 1) Continuous stone-backed plaza sub-pad under Harbor Inn & south of Overlook (x=55.5..61.5, z=708.5..714.5)
    #    Top at y=-0.015 under stock c02_base (z>=710.0) and y=0.0 in the z=708.5..710.05 gap so zero z-fighting or void!
    mb.box("cn_plaza", 55.5, -0.60, 708.5, 61.5, 0.00, 710.05, uv_scale=0.5, faces="top")
    mb.box("cn_stone", 55.5, -0.60, 708.5, 61.5, 0.00, 710.05, uv_scale=0.5, faces="north,south,west,east")
    mb.box("cn_plaza", 55.5, -0.60, 710.0, 61.5, -0.015, 714.5, uv_scale=0.5, faces="top")
    mb.box("cn_stone", 55.5, -0.60, 710.0, 61.5, -0.015, 714.5, uv_scale=0.5, faces="south,west,east")
    # 2) Continuous east embankment & grassy border pad (x=60.5..64.2, z=704.0..715.0) down to y=-0.60
    mb.box("cn_plaza", 60.5, -0.60, 704.0, 61.6, -0.01, 715.0, uv_scale=0.5, faces="top")
    mb.box("cn_stone", 60.5, -0.60, 704.0, 64.2, 0.00, 715.0, uv_scale=0.5, faces="north,south,west,east")
    mb.box("ngrass_cn", 61.4, -0.60, 704.0, 64.2, 0.01, 714.4, uv_scale=0.5, faces="top")
    mb.box("ngrass_cn", 61.4, -0.60, 714.4, 64.2, -0.01, 715.0, uv_scale=0.5, faces="top")
    # Restore the east border on the surviving stock lattice (see HARBOR_EAST_TREES).
    for tx, ty, tz in HARBOR_EAST_TREES:
        add_pine_tree(mb, tx, ty, tz)

    # B. East Brick Harbor Promenade (x=51..56, z=709..715, connecting Harbor Inn street to Overlook!)
    mb.box("cn_brick", 51.0, -0.60, 709.0, 56.0, 0.01, 715.2, uv_scale=0.5, faces="top")
    mb.box("cn_stone", 51.0, -0.60, 709.0, 56.0, 0.01, 715.2, uv_scale=0.5, faces="west,east")
    add_wooden_railing(mb, 51.15, 709.0, 51.15, 714.8, 0.01)
    add_harbor_lamp(mb, 51.5, 0.01, 713.5, height=2.4)

    # C. West Library Harbor Terrace (Dead-spot #2 fix: x=32.0..42.5, z=704.0..715.8!)
    mb.box("cn_brick", 32.0, -0.60, 704.0, 42.5, 0.01, 715.8, uv_scale=0.5, faces="top")
    mb.box("cn_stone", 32.0, -0.60, 704.0, 42.5, -0.02, 715.8, uv_scale=0.5, faces="top,north,east,west")
    # Center plaza accent pad where the West Bridge Ramp lands
    mb.box("cn_plaza", 35.2, 0.02, 704.0, 39.4, 0.02, 709.0, uv_scale=0.5, faces="top")
    # Railings on North, West & East terrace edges
    add_wooden_railing(mb, 39.0, 704.18, 42.35, 704.18, 0.01)
    add_wooden_railing(mb, 32.15, 704.18, 35.6, 704.18, 0.01)
    add_wooden_railing(mb, 32.15, 704.18, 32.15, 714.5, 0.01)
    add_wooden_railing(mb, 42.35, 704.18, 42.35, 714.2, 0.01)
    add_harbor_lamp(mb, 41.6, 0.01, 705.2, height=2.5)
    add_harbor_bench(mb, 41.4, 0.01, 708.5, "west")
    # Evergreen border along the west terrace edge, on the same two-tile lattice.
    # The old cluster had two trees sharing a z, which would put stock canopy
    # planes exactly coplanar where they overlap.
    for tx, ty, tz in LIBRARY_TERRACE_TREES:
        add_pine_tree(mb, tx, ty, tz)

    # D. Mid-Town Garius Canal Bridge: 4 warm harbor bridge lamps flanking the stock drawbridge piers cleanly
    for lx in (43.6, 51.4):
        for lz in (722.2, 726.8):
            add_harbor_lamp(mb, lx, 0.0, lz, height=2.1)

    # Merge new materials + meshes onto stock MAP_048 mesh
    existing_mats = {m["name"] for m in stock_mesh["materials"]}
    merged_mats = list(stock_mesh["materials"])
    for m in make_materials():
        if m["name"] not in existing_mats:
            merged_mats.append(m)
    merged_meshes = filtered_meshes + list(mb.meshes.values())

    merged_doc = {
        "name": "map_data_048",
        "origin_tile": list(CH048_ORIGIN),
        "materials": merged_mats,
        "meshes": merged_meshes,
    }
    model = nsbmd.mesh_to_model(merged_doc, CH048_ORIGIN, name="map_data_048")
    bmd_bytes = nsbmd.build_bmd([model])

    # 3. Remove only the 2 north-canal buoys (prop[2], prop[3] model=34 at z=710.5) that sit in our new promenade
    props = mapdata.read_props(u["props"])
    props = [p for p in props if not (p["model"] == 34 and p["pos"][2] < -500000)]
    props_bytes = mapdata.write_props(props)

    # 4. Update Permissions cleanly in z=704..715 (preserve everything else!)
    perms = mapdata.read_permissions(u["permissions"])
    # Open Overlook Plaza walkable floor (wx=50..57, wz=704..708; gatehouse entry wx=58..60, wz=704)
    for wz in range(704, 709):
        for wx in range(50, 58):
            perms[wz - 704][wx - 32] = 0x0000
    for wx in range(58, 61):
        perms[704 - 704][wx - 32] = 0x0000
    # Open East Brick Promenade connecting stock Harbor Inn street (z=714..715) to Overlook (z=709..714)
    for wz in range(709, 716):
        for wx in range(52, 56):
            perms[wz - 704][wx - 32] = 0x0000
    # Keep Harbor Inn footprint blocked (wx=56..61, wz=710..713 except door at (58,713))
    # Open West Library Terrace connecting West Bridge Ramp (wx=36..38, wz=704) down to Library east/west paths
    for wz in range(704, 715):
        for wx in range(33, 42):
            perms[wz - 704][wx - 32] = 0x0000
    # Keep Library north wall/roof area (wx=35..39, wz=713..714) blocked so player walks neatly around Library!
    for wz in range(704, 715):
        perms[wz - 704][32 - 32] = 0x8000
    for wx, wz in [
        (33, 704), (34, 704),
        (33, 705), (34, 705),
        (33, 706), (33, 707),
        (33, 712), (33, 713),
    ]:
        perms[wz - 704][wx - 32] = 0x8000
    for wz in (713, 714):
        for wx in range(35, 40):
            perms[wz - 704][wx - 32] = 0x8000
    # Block right bench tiles on Overlook + Library pergola plinth tiles (36, 721) & (40, 721)
    perms[707 - 704][59 - 32] = 0x8000
    perms[707 - 704][60 - 32] = 0x8000
    perms[721 - 704][36 - 32] = 0x8000
    perms[721 - 704][40 - 32] = 0x8000
    perm_bytes = mapdata.write_permissions(perms)

    # 5. Update BDHC cleanly: rebuild chunk (1,22) BDHC on a non-overlapping 32x32 grid
    # preserving every stock tile height and setting our new north terraces to h=1.0!
    stock_bd = mapdata.read_bdhc(u["bdhc"])
    hgrid048: list[list[float | None]] = [[0.5 for _ in range(32)] for _ in range(32)]
    for lz in range(32):
        for lx in range(32):
            tx, tz = mapdata.tile_centre(lx, lz)
            h = mapdata.height_at(stock_bd, tx, tz)
            hgrid048[lz][lx] = (h / 65536.0) if h is not None else 0.5
    # Set Overlook Plaza + East Promenade + East Forest Embankment (lx=17..31, lz=0..11)
    # and West Library Terrace + Gateway 1 (lx=0..10, lz=0..11) to h=1.0
    for lz in range(0, 12):
        for lx in range(17, 32):
            hgrid048[lz][lx] = 1.0
    for lz in range(0, 12):
        for lx in range(0, 11):
            hgrid048[lz][lx] = 1.0
    bdhc048_dict = mapdata.build_bdhc(merge_non_overlapping_bdhc(hgrid048, []))
    for wx, wz, exp_h in [(54, 705, 1.0), (54, 712, 1.0), (37, 706, 1.0), (47, 724, 0.5)]:
        tx, tz = mapdata.tile_centre(wx - 32, wz - 704)
        got = mapdata.height_at(bdhc048_dict, tx, tz) / 65536.0
        assert abs(got - exp_h) < 0.05, f"MAP_048 BDHC ({wx},{wz}): got {got:.3f}, expected {exp_h:.3f}"
    bdhc_bytes = mapdata.write_bdhc(bdhc048_dict)

    polys = sum(len(me["tris"]) + len(me["quads"]) for me in merged_meshes)
    print(f"map_data_048 (Canalave North): {polys} polys, model={len(bmd_bytes)}B, props={len(props)}")
    return mapdata.pack(perm_bytes, props_bytes, bmd_bytes, bdhc_bytes)


# ---------------------------------------------------------------------------
# Registration in generated/maps.txt, meson.build, map_data.order, groups.json
# ---------------------------------------------------------------------------

def register_map_681() -> None:
    # 1. generated/maps.txt
    maps_txt = ROOT / "generated/maps.txt"
    txt = maps_txt.read_text()
    if "MAP_681" not in txt.splitlines():
        maps_txt.write_text(txt.rstrip("\n") + "\nMAP_681\n")
        print("updated generated/maps.txt (+MAP_681)")

    # 2. res/field/mapmodels/data/meson.build
    meson_p = ROOT / "res/field/mapmodels/data/meson.build"
    mtxt = meson_p.read_text()
    if "'map_data_681.bin'" not in mtxt:
        assert "'map_data_680.bin'" in mtxt
        mtxt = mtxt.replace("'map_data_680.bin'", "'map_data_680.bin',\n    'map_data_681.bin'")
        meson_p.write_text(mtxt)
        print("updated res/field/mapmodels/data/meson.build (+map_data_681.bin)")

    # 3. res/field/mapmodels/data/map_data.order
    order_p = ROOT / "res/field/mapmodels/data/map_data.order"
    otxt = order_p.read_text()
    if "map_data_681.bin" not in otxt.splitlines():
        order_p.write_text(otxt.rstrip("\n") + "\nmap_data_681.bin\n")
        print("updated res/field/mapmodels/data/map_data.order (+map_data_681.bin)")

    # 4. res/field/maps/groups.json — verify Matrix 0 registration without reformatting
    groups_p = ROOT / "res/field/maps/groups.json"
    groups = json.load(groups_p.open())
    m0 = groups[0]
    assert m0["headers"][21][1] == "MAP_HEADER_CANALAVE_CITY", "groups.json (1,21) header not set"
    assert m0["maps"][21][1] == "MAP_681", "groups.json (1,21) map not set to MAP_681"


def main() -> None:
    only_681 = "--only-681" in sys.argv
    b681 = build_chunk_681()
    MAP681_PATH.write_bytes(b681)
    print(f"wrote {MAP681_PATH.relative_to(ROOT)} ({len(b681)} bytes)")
    if not only_681:
        b048 = build_chunk_048()
        MAP048_PATH.write_bytes(b048)
        print(f"wrote {MAP048_PATH.relative_to(ROOT)} ({len(b048)} bytes)")
    register_map_681()


if __name__ == "__main__":
    main()
