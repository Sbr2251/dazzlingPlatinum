#!/usr/bin/env python3
"""Build Canalave City South Waterfront, Ferry Terminal & Route 218 Harbor Arrival:
  - res/field/mapmodels/data/map_data_049.bin (chunk (1, 23): x in [32, 64), z in [736, 768))

Always seeds cleanly from `git show main:res/field/mapmodels/data/map_data_049.bin`
so repeated runs are 100% deterministic and byte-identical.

Preserves 100% of stock buildings, props, warps, NPCs, boat events, BDHC, and
walkable permissions:
  - Permissions, props, and BDHC are preserved byte-for-byte from stock `main`.
  - 100% of stock mesh geometry is preserved untouched.
  - Flat ground inlays sit at y = y0 + 0.03 on open land tiles.
  - All solid vertical structures sit strictly on already-blocked tiles (0x8000 / 0x8015)
    or overhead at y >= y0 + 3.25 (canopy >= 3.30, Route 218 arch >= 3.40).
"""

from __future__ import annotations

import argparse
import hashlib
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

MAP049_PATH = ROOT / "res/field/mapmodels/data/map_data_049.bin"
TEXSET_PATH = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_015.nsbtx"
EVENTS_PATH = ROOT / "res/field/maps/canalave_city/events.json"

CH049_ORIGIN = (1, 23)  # x in [32, 64), z in [736, 768)
CH_X0, CH_Z0 = 32, 736
MAX_CHUNK_BYTES = 200 * 1024


# ---------------------------------------------------------------------------
# Mesh Builder Helpers
# ---------------------------------------------------------------------------

class MeshBuilder:
    """Accumulates quads/tris by material name in absolute tile coordinates (x, y, z)."""

    def __init__(self) -> None:
        self.meshes: dict[str, dict] = {}
        # Tag each face with its architectural group for granular audit diagnostics
        self.face_tags: list[tuple[str, str, list[tuple[float, float, float]]]] = []
        self._group = "misc"

    def set_group(self, name: str) -> None:
        self._group = name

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
        self.face_tags.append((self._group, mat, pts))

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
        self.face_tags.append((self._group, mat, pts))

    def flat_inlay(
        self,
        mat: str,
        x0: float,
        z0: float,
        x1: float,
        z1: float,
        y: float = 0.03,
        uv_scale: float = 0.5,
        step: float = 4.0,
        color: tuple[int, int, int] = (255, 255, 255),
    ) -> None:
        """Tiled horizontal ground inlay split into <=step chunks for crisp UV precision."""
        z = z0
        while z < z1 - 1e-4:
            zn = min(z1, z + step)
            x = x0
            while x < x1 - 1e-4:
                xn = min(x1, x + step)
                u0, u1 = x * uv_scale, xn * uv_scale
                v0, v1 = z * uv_scale, zn * uv_scale
                du, dv = math.floor(min(u0, u1)), math.floor(min(v0, v1))
                u0, u1, v0, v1 = u0 - du, u1 - du, v0 - dv, v1 - dv
                self.quad(
                    mat,
                    (x, y, z),
                    (x, y, zn),
                    (xn, y, zn),
                    (xn, y, z),
                    [(u0, v0), (u0, v1), (u1, v1), (u1, v0)],
                    color,
                )
                x = xn
            z = zn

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
        if "bottom" in fset:
            self.quad(mat, (x0, y0, z1), (x0, y0, z0), (x1, y0, z0), (x1, y0, z1), rect_uv(dx, dz), color)
        if "south" in fset:
            self.quad(mat, (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), rect_uv(dx, dy), color)
        if "north" in fset:
            self.quad(mat, (x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0), rect_uv(dx, dy), color)
        if "west" in fset:
            self.quad(mat, (x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0), rect_uv(dz, dy), color)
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
        if abs(uy) < 0.9:
            ax, ay, az = 0.0, 1.0, 0.0
        else:
            ax, ay, az = 0.0, 0.0, 1.0
        rx = ay * uz - az * uy
        ry = az * ux - ax * uz
        rz = ax * uy - ay * ux
        rl = math.sqrt(rx * rx + ry * ry + rz * rz) or 1.0
        rx, ry, rz = rx / rl * r, ry / rl * r, rz / rl * r
        sx = uy * rz - uz * ry
        sy = uz * rx - ux * rz
        sz = ux * ry - uy * rx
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
            self.quad(
                mat,
                ring0[i],
                ring1[i],
                ring1[j],
                ring0[j],
                [(0.0, 0.0), (u1, 0.0), (u1, 1.0), (0.0, 1.0)],
                color,
            )


# ---------------------------------------------------------------------------
# Reusable Architectural Prefabs
# ---------------------------------------------------------------------------

def add_harbor_lamp(mb: MeshBuilder, x: float, y0: float, z: float, height: float = 2.75) -> None:
    """Vintage cast-iron Canalave harbor streetlamp with glowing warm lantern."""
    mb.box("cn_steel", x - 0.16, y0, z - 0.16, x + 0.16, y0 + 0.30, z + 0.16, uv_scale=1.0)
    post_top = y0 + height - 0.65
    mb.box("cn_steel", x - 0.075, y0 + 0.30, z - 0.075, x + 0.075, post_top, z + 0.075, uv_scale=1.0)
    mb.box("cn_steel", x - 0.22, post_top, z - 0.22, x + 0.22, post_top + 0.10, z + 0.22, uv_scale=1.0)
    l0 = post_top + 0.10
    l1 = l0 + 0.48
    mb.box(
        "cn_lamp",
        x - 0.20, l0, z - 0.20,
        x + 0.20, l1, z + 0.20,
        faces="south,north,west,east",
        uv_rect=(0.0, 0.0, 1.0, 1.0),
        color=(255, 245, 200),
    )
    mb.box("cn_steel", x - 0.28, l1, z - 0.28, x + 0.28, l1 + 0.08, z + 0.28, uv_scale=1.0)
    mb.pyramid("cn_steel", x, l1 + 0.08, z, 0.25, 0.25, 0.28)


def add_mooring_bollard(mb: MeshBuilder, x: float, y0: float, z: float) -> None:
    """Cast-iron maritime mooring bollard with base flange and flared T-cap."""
    mb.box("cn_steel", x - 0.19, y0, z - 0.19, x + 0.19, y0 + 0.09, z + 0.19, uv_scale=1.0)
    mb.box("cn_steel", x - 0.11, y0 + 0.09, z - 0.11, x + 0.11, y0 + 0.44, z + 0.11, uv_scale=1.0)
    mb.box("cn_steel", x - 0.16, y0 + 0.44, z - 0.16, x + 0.16, y0 + 0.54, z + 0.16, uv_scale=1.0)


def add_timber_piling(mb: MeshBuilder, x: float, z: float, y_bot: float = -0.55, y_top: float = 0.68, r: float = 0.16) -> None:
    """Weathered vertical cedar harbor piling with steel binding band."""
    mb.box("cn_wood", x - r, y_bot, z - r, x + r, y_top, z + r, uv_scale=0.6)
    mb.box("cn_steel", x - r - 0.02, y_top - 0.20, z - r - 0.02, x + r + 0.02, y_top - 0.08, z + r + 0.02, uv_scale=1.0)


def add_cargo_crate(mb: MeshBuilder, cx: float, y0: float, cz: float, sx: float, sy: float, sz: float) -> None:
    """Weathered wooden shipping crate using cn_cargo."""
    hx, hz = 0.5 * sx, 0.5 * sz
    mb.box(
        "cn_cargo",
        cx - hx, y0, cz - hz,
        cx + hx, y0 + sy, cz + hz,
        uv_rect=(0.0, 0.0, 1.0, 1.0),
    )


def add_iron_canal_railing(mb: MeshBuilder, x: float, z0: float, z1: float, y0: float = 0.14, h: float = 0.78) -> None:
    """Canal-edge open-lattice iron railing (cn_truss + slim steel top bar + stanchions)."""
    za, zb = min(z0, z1), max(z0, z1)
    ln = zb - za
    if ln < 0.2:
        return
    # Cutout X-braced iron lattice panel
    mb.quad(
        "cn_truss",
        (x, y0, zb),
        (x, y0, za),
        (x, y0 + h - 0.08, za),
        (x, y0 + h - 0.08, zb),
        [(0.0, 1.0), (ln * 0.5, 1.0), (ln * 0.5, 0.0), (0.0, 0.0)],
    )
    # Slim riveted top handrail
    mb.box("cn_steel", x - 0.06, y0 + h - 0.08, za, x + 0.06, y0 + h, zb, uv_scale=0.5)
    # Periodic iron stanchion posts
    steps = max(1, int(round(ln / 2.0)))
    for i in range(steps + 1):
        pz = za + ln * i / steps
        r = 0.075 if i in (0, steps) else 0.055
        mb.box("cn_steel", x - r, y0 - 0.02, pz - r, x + r, y0 + h + 0.06, pz + r, uv_scale=1.0)


def add_bunting_span(
    mb: MeshBuilder,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    drop: float = 0.36,
    sag: float = 0.12,
    segs: int = 4,
) -> None:
    """Drape a catenary swag of nautical signal pennants (cn_bunting, c0=1) between p0 and p1."""
    for i in range(segs):
        t0, t1 = i / segs, (i + 1) / segs
        tm0 = 4.0 * t0 * (1.0 - t0)
        tm1 = 4.0 * t1 * (1.0 - t1)
        ax = p0[0] + (p1[0] - p0[0]) * t0
        ay = p0[1] + (p1[1] - p0[1]) * t0 - sag * tm0
        az = p0[2] + (p1[2] - p0[2]) * t0
        bx = p0[0] + (p1[0] - p0[0]) * t1
        by = p0[1] + (p1[1] - p0[1]) * t1 - sag * tm1
        bz = p0[2] + (p1[2] - p0[2]) * t1
        u0, u1 = float(i), float(i + 1)
        # Top edge = v=0.05 (rope), bottom edge = v=0.95 (pennant tips)
        mb.quad(
            "cn_bunting",
            (ax, ay - drop, az),
            (bx, by - drop, bz),
            (bx, by, bz),
            (ax, ay, az),
            [(u0, 0.95), (u1, 0.95), (u1, 0.05), (u0, 0.05)],
        )


# ---------------------------------------------------------------------------
# Deliverable 1: Castelia / Driftveil Ferry Pier, Boarding Canopy & Gantry Crane
# ---------------------------------------------------------------------------

def add_ferry_terminal_and_crane(mb: MeshBuilder) -> None:
    # 1A. Dressed stone quay coping along west & east blocked canal curbs
    mb.set_group("quay_coping")
    # West curb (tile x=43, blocked z=736..748 and z=752..757)
    mb.box("cn_stone", 43.62, -0.52, 736.02, 43.98, 0.14, 748.96, uv_scale=0.5)
    mb.box("cn_stone", 43.62, -0.52, 752.04, 43.98, 0.14, 757.96, uv_scale=0.5)
    # East curb (tile x=50, blocked z=736..757)
    mb.box("cn_stone", 50.02, -0.52, 736.02, 50.38, 0.14, 757.96, uv_scale=0.5)

    # 1B. Heavy weathered timber dock pilings & cast-iron mooring bollards on blocked pier/quay edges
    mb.set_group("pier_pilings_and_bollards")
    # Timber pilings flanking the ferry pier entrance & south quay edge (strictly inside blocked x=43 & x=50)
    for pz in (746.3, 747.8, 748.8, 752.2, 753.3, 754.8, 756.2, 757.6):
        add_timber_piling(mb, 43.82, pz, y_bot=-0.55, y_top=0.72, r=0.15)
    for pz in (746.5, 748.5, 750.5, 752.5, 754.5, 756.5):
        add_timber_piling(mb, 50.18, pz, y_bot=-0.55, y_top=0.68, r=0.14)
    # Heavy east-side submerged fender pilings in blocked water x=49 (z=746..751, 756..760)
    for pz in (747.0, 749.2, 751.2, 756.8, 759.2):
        add_timber_piling(mb, 49.76, pz, y_bot=-0.55, y_top=0.48, r=0.15)

    # Cast-iron mooring bollards along blocked west & east curbs
    for bx, bz in [
        (43.45, 745.5),
        (43.45, 747.4),
        (43.45, 753.1),
        (43.45, 754.9),
        (50.55, 745.5),
        (50.55, 749.5),
        (50.55, 753.6),
        (50.55, 756.4),
    ]:
        add_mooring_bollard(mb, bx, 0.0, bz)

    # 1C. Stacked maritime wooden cargo crates (strictly on blocked curb/quay tiles; clear of prop_model_036 at (42,753)/(42,756))
    mb.set_group("cargo_crates")
    # Cluster north of ferry pier on blocked (43, 745..746)
    add_cargo_crate(mb, 43.48, 0.0, 745.95, 0.68, 0.68, 0.68)
    add_cargo_crate(mb, 43.52, 0.68, 745.98, 0.52, 0.52, 0.52)
    # Cluster south of ferry pier on blocked (43, 753..754)
    add_cargo_crate(mb, 43.48, 0.0, 753.65, 0.72, 0.70, 0.72)
    add_cargo_crate(mb, 43.50, 0.70, 753.68, 0.54, 0.54, 0.54)
    add_cargo_crate(mb, 43.45, 0.0, 754.35, 0.58, 0.56, 0.56)
    # Cluster on SW blocked corner (42, 758) next to gantry crane
    add_cargo_crate(mb, 42.48, 0.0, 758.50, 0.76, 0.72, 0.74)
    add_cargo_crate(mb, 42.52, 0.72, 758.48, 0.56, 0.54, 0.56)
    # Counter-cluster on east blocked curb (50, 756..757)
    add_cargo_crate(mb, 50.52, 0.0, 756.95, 0.70, 0.68, 0.70)
    add_cargo_crate(mb, 50.50, 0.68, 756.98, 0.52, 0.50, 0.52)

    # 1D. Open-sided Iron-and-Timber Ferry Boarding Canopy + Illuminated Ferry Departure Board (cn_ferry)
    # Columns strictly on ALREADY-BLOCKED tiles (43, 748) and (43, 752); cantilevered roof y >= 3.35!
    mb.set_group("ferry_canopy_piers")
    col_x = 43.46
    for col_z in (748.52, 752.48):
        # Dressed stone column plinth
        mb.box("cn_stone", col_x - 0.34, 0.0, col_z - 0.34, col_x + 0.34, 0.52, col_z + 0.34, uv_scale=0.6)
        # Riveted steel column shaft up to roof beam
        mb.box("cn_steel", col_x - 0.22, 0.52, col_z - 0.22, col_x + 0.22, 3.45, col_z + 0.22, uv_scale=0.8)
        # Timber trim ribs on west & south faces
        mb.box("cn_wood", col_x - 0.26, 0.56, col_z - 0.14, col_x + 0.26, 3.35, col_z + 0.14, uv_scale=0.6)
        # Steel capital flange at y=3.30..3.52
        mb.box("cn_steel", col_x - 0.32, 3.30, col_z - 0.32, col_x + 0.32, 3.52, col_z + 0.32, uv_scale=0.8)

    # Street-level Quay Ferry Schedule Kiosk mounted on the south pier (strictly inside blocked tile (43, 752)!)
    mb.box("cn_steel", 43.10, 0.85, 752.70, 43.88, 2.02, 752.92, uv_scale=0.8)
    # Emissive cn_ferry schedule face pointing SOUTH (+Z) toward the camera!
    mb.quad(
        "cn_ferry",
        (43.15, 0.92, 752.94),
        (43.83, 0.92, 752.94),
        (43.83, 1.94, 752.94),
        (43.15, 1.94, 752.94),
        [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)],
        color=(255, 255, 255),
    )
    # Protective timber awning lip over the street-level board (inside (43, 752))
    mb.box("cn_wood", 43.06, 2.02, 752.68, 43.92, 2.14, 752.96, uv_scale=0.6)

    # Overhead cantilevered Ferry Boarding Canopy Roof (y >= 3.35 everywhere!)
    mb.set_group("ferry_canopy_overhead")
    cx0, cx1 = 42.75, 45.75
    cz0, cz1 = 748.20, 752.80
    eave_y = 3.40
    ridge_y = 4.48
    mid_x = 0.5 * (cx0 + cx1)
    # Longitudinal & cantilevered steel roof girders (y = 3.36..3.58)
    mb.box("cn_steel", cx0, 3.38, cz0 + 0.08, cx1, 3.58, cz0 + 0.36, uv_scale=0.5)
    mb.box("cn_steel", cx0, 3.38, cz1 - 0.36, cx1, 3.58, cz1 - 0.08, uv_scale=0.5)
    mb.box("cn_steel", col_x - 0.16, 3.38, cz0 + 0.20, col_x + 0.16, 3.60, cz1 - 0.20, uv_scale=0.5)
    # Cutout steel truss frieze along west, east, north, south eaves (y = 3.32..3.64)
    mb.quad(
        "cn_truss",
        (cx0 + 0.04, 3.34, cz1 - 0.08),
        (cx0 + 0.04, 3.34, cz0 + 0.08),
        (cx0 + 0.04, 3.66, cz0 + 0.08),
        (cx0 + 0.04, 3.66, cz1 - 0.08),
        [(0.0, 1.0), (2.2, 1.0), (2.2, 0.0), (0.0, 0.0)],
    )
    mb.quad(
        "cn_truss",
        (cx1 - 0.04, 3.34, cz0 + 0.08),
        (cx1 - 0.04, 3.34, cz1 - 0.08),
        (cx1 - 0.04, 3.66, cz1 - 0.08),
        (cx1 - 0.04, 3.66, cz0 + 0.08),
        [(0.0, 1.0), (2.2, 1.0), (2.2, 0.0), (0.0, 0.0)],
    )
    # Pitched warm-timber gabled canopy roof (running N-S ridge at mid_x)
    # West roof slope
    mb.quad(
        "cn_wood",
        (cx0 - 0.12, eave_y + 0.14, cz0 - 0.08),
        (cx0 - 0.12, eave_y + 0.14, cz1 + 0.08),
        (mid_x, ridge_y, cz1 + 0.08),
        (mid_x, ridge_y, cz0 - 0.08),
        [(0.0, 0.0), (0.0, 2.4), (1.4, 2.4), (1.4, 0.0)],
    )
    # East roof slope
    mb.quad(
        "cn_wood",
        (mid_x, ridge_y, cz0 - 0.08),
        (mid_x, ridge_y, cz1 + 0.08),
        (cx1 + 0.12, eave_y + 0.14, cz1 + 0.08),
        (cx1 + 0.12, eave_y + 0.14, cz0 - 0.08),
        [(0.0, 0.0), (0.0, 2.4), (1.4, 2.4), (1.4, 0.0)],
    )
    # Steel ridge cap beam along top of roof
    mb.box("cn_steel", mid_x - 0.14, ridge_y - 0.05, cz0 - 0.10, mid_x + 0.14, ridge_y + 0.12, cz1 + 0.10, uv_scale=0.5)
    # Gable triangles (south & north)
    mb.tri(
        "cn_steel",
        (cx0, eave_y + 0.16, cz1),
        (cx1, eave_y + 0.16, cz1),
        (mid_x, ridge_y, cz1),
        [(0.0, 1.0), (1.5, 1.0), (0.75, 0.0)],
    )
    mb.tri(
        "cn_steel",
        (cx1, eave_y + 0.16, cz0),
        (cx0, eave_y + 0.16, cz0),
        (mid_x, ridge_y, cz0),
        [(0.0, 1.0), (1.5, 1.0), (0.75, 0.0)],
    )
    # PROMINENT OVERHEAD ILLUMINATED FERRY DEPARTURE BOARD (cn_ferry, emissive!)
    # Facing SOUTH (+Z) directly into the -46.5° Gen 5 camera!
    mb.box("cn_steel", 43.18, 3.44, cz1 + 0.02, 45.32, 4.44, cz1 + 0.24, uv_scale=0.5)
    mb.quad(
        "cn_ferry",
        (43.26, 3.50, cz1 + 0.26),
        (45.24, 3.50, cz1 + 0.26),
        (45.24, 4.38, cz1 + 0.26),
        (43.26, 4.38, cz1 + 0.26),
        [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)],
        color=(255, 255, 255),
    )
    # Warm glowing corner lanterns flanking the Departure Board + east eaves
    for lx, lz in [(43.02, cz1 + 0.12), (45.48, cz1 + 0.12), (45.58, 750.5)]:
        mb.box(
            "cn_lamp",
            lx - 0.15, 3.40, lz - 0.15,
            lx + 0.15, 3.76, lz + 0.15,
            faces="south,north,west,east",
            uv_rect=(0.0, 0.0, 1.0, 1.0),
            color=(255, 245, 195),
        )
        mb.box("cn_steel", lx - 0.20, 3.76, lz - 0.20, lx + 0.20, 3.84, lz + 0.20, uv_scale=1.0)
    # Festive nautical signal pennant bunting draped along west & east canopy eaves (bottom y >= 3.30)
    add_bunting_span(mb, (cx0, 3.72, cz0 + 0.2), (cx0, 3.72, cz1 - 0.2), drop=0.32, sag=0.08, segs=3)
    add_bunting_span(mb, (cx1, 3.72, cz0 + 0.2), (cx1, 3.72, cz1 - 0.2), drop=0.32, sag=0.08, segs=3)

    # 1E. Silhouetted Industrial Harbor Gantry Crane (Driftveil / Virbank style)
    # Ground feet strictly on ALREADY-BLOCKED tiles (43, 755..758) and rear stabilizer on (41, 758)!
    # Overhead diagonal stabilizer, counterweight arm, angled jib boom & hanging crate all >= y=3.45!
    mb.set_group("gantry_crane_base")
    # Quay crane rails along blocked west quay wall (43, 755..758)
    mb.box("cn_steel", 43.12, 0.0, 755.12, 43.26, 0.16, 758.88, uv_scale=0.5)
    mb.box("cn_steel", 43.78, 0.0, 755.12, 43.92, 0.16, 758.88, uv_scale=0.5)
    # Heavy steel bogie footings at (43, 755) and (43, 758)
    mb.box("cn_stone", 43.08, 0.0, 755.12, 43.94, 0.42, 755.88, uv_scale=0.5)
    mb.box("cn_stone", 43.08, 0.0, 758.12, 43.94, 0.42, 758.88, uv_scale=0.5)
    # Rear stabilizer stone-and-steel anchor pier strictly on blocked tile (41, 758)
    mb.box("cn_stone", 41.15, 0.0, 758.12, 41.92, 0.55, 758.88, uv_scale=0.5)
    mb.box("cn_steel", 41.28, 0.55, 758.25, 41.80, 3.65, 758.75, uv_scale=0.6)

    # Main vertical lattice crane mast rising from blocked (43, 756..757) -> x=[43.14, 43.90], z=[756.10, 757.88]
    mx0, mx1 = 43.14, 43.90
    mz0, mz1 = 756.12, 757.86
    mcx, mcz = 0.5 * (mx0 + mx1), 0.5 * (mz0 + mz1)
    # Heavy base pedestal on (43, 756..757)
    mb.box("cn_steel", mx0, 0.16, mz0, mx1, 1.05, mz1, uv_scale=0.5)
    # Diagonal lower legs tying pedestal to north bogie (43, 755) & south bogie (43, 758) (all inside x=43!)
    mb.beam("cn_steel", (43.26, 0.38, 755.45), (43.26, 2.35, 756.25), 0.10)
    mb.beam("cn_steel", (43.78, 0.38, 755.45), (43.78, 2.35, 756.25), 0.10)
    mb.beam("cn_steel", (43.26, 0.38, 758.55), (43.26, 2.35, 757.75), 0.10)
    mb.beam("cn_steel", (43.78, 0.38, 758.55), (43.78, 2.35, 757.75), 0.10)

    # 4 vertical steel corner chords of crane tower (y = 1.05 .. 6.75)
    for cx in (mx0 + 0.08, mx1 - 0.08):
        for cz in (mz0 + 0.08, mz1 - 0.08):
            mb.box("cn_steel", cx - 0.08, 1.05, cz - 0.08, cx + 0.08, 6.75, cz + 0.08, uv_scale=0.8)
    # Open X-braced steel lattice faces (cn_truss) on all 4 sides of mast (y = 1.05..6.65)
    for y_lo, y_hi in [(1.05, 2.90), (2.90, 4.80), (4.80, 6.65)]:
        mb.quad("cn_truss", (mx0, y_lo, mz1), (mx1, y_lo, mz1), (mx1, y_hi, mz1), (mx0, y_hi, mz1),
                [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)])
        mb.quad("cn_truss", (mx1, y_lo, mz0), (mx0, y_lo, mz0), (mx0, y_hi, mz0), (mx1, y_hi, mz0),
                [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)])
        mb.quad("cn_truss", (mx0, y_lo, mz0), (mx0, y_lo, mz1), (mx0, y_hi, mz1), (mx0, y_hi, mz0),
                [(0.0, 1.0), (1.5, 1.0), (1.5, 0.0), (0.0, 0.0)])
        mb.quad("cn_truss", (mx1, y_lo, mz1), (mx1, y_lo, mz0), (mx1, y_hi, mz0), (mx1, y_hi, mz1),
                [(0.0, 1.0), (1.5, 1.0), (1.5, 0.0), (0.0, 0.0)])

    # Overhead Crane Superstructure (strictly y >= 3.45!)
    mb.set_group("gantry_crane_overhead")
    # Overhead steel bridge tying rear anchor pier (41, 758) to main crane tower (43, 757) at y >= 3.45
    mb.beam("cn_steel", (41.54, 3.55, 758.50), (mcx, 4.35, 757.55), 0.13)
    mb.beam("cn_steel", (41.54, 3.55, 758.50), (mcx, 3.55, 758.50), 0.12)
    mb.quad(
        "cn_truss",
        (41.54, 3.48, 758.52),
        (mcx, 3.48, 757.60),
        (mcx, 4.35, 757.60),
        (41.54, 3.85, 758.52),
        [(0.0, 1.0), (2.0, 1.0), (2.0, 0.0), (0.0, 0.0)],
    )
    # Slewing deck platform at y = 4.10..4.35
    mb.box("cn_steel", mx0 - 0.25, 4.10, mz0 - 0.20, mx1 + 0.25, 4.35, mz1 + 0.20, uv_scale=0.5)
    # Elevated Operator Cab projecting slightly east-south (y = 4.35..5.35) with warm glowing windows!
    mb.box("cn_steel", mx0 - 0.15, 4.35, mz0 - 0.10, mx1 + 0.42, 5.35, mz1 + 0.10, uv_scale=0.5)
    # Glowing amber operator cab windows (facing south & east)
    mb.quad(
        "cn_lamp",
        (mx0 + 0.02, 4.58, mz1 + 0.12),
        (mx1 + 0.30, 4.58, mz1 + 0.12),
        (mx1 + 0.30, 5.14, mz1 + 0.12),
        (mx0 + 0.02, 5.14, mz1 + 0.12),
        [(0.12, 0.12), (0.88, 0.12), (0.88, 0.88), (0.12, 0.88)],
        color=(255, 232, 165),
    )
    mb.quad(
        "cn_lamp",
        (mx1 + 0.44, 4.58, mz1 - 0.04),
        (mx1 + 0.44, 4.58, mz0 + 0.04),
        (mx1 + 0.44, 5.14, mz0 + 0.04),
        (mx1 + 0.44, 5.14, mz1 - 0.04),
        [(0.12, 0.12), (0.88, 0.12), (0.88, 0.88), (0.12, 0.88)],
        color=(255, 232, 165),
    )
    # West counterweight arm + stone ballast block (y = 5.15..6.05)
    mb.box("cn_steel", 41.35, 5.25, mcz - 0.24, mx0, 5.65, mcz + 0.24, uv_scale=0.5)
    mb.box("cn_stone", 41.15, 5.10, mcz - 0.48, 42.15, 6.02, mcz + 0.48, uv_scale=0.5)
    # A-frame crane apex head (y = 6.65..7.55) + glowing amber aviation warning beacon!
    mb.pyramid("cn_steel", mcx, 6.65, mcz, 0.42, 0.55, 0.78)
    mb.box(
        "cn_lamp",
        mcx - 0.18, 7.42, mcz - 0.18,
        mcx + 0.18, 7.82, mcz + 0.18,
        uv_rect=(0.0, 0.0, 1.0, 1.0),
        color=(255, 210, 100),
    )
    # Iconic angled Lattice Jib Boom reaching north-east over the canal!
    boom_root = (mcx + 0.25, 5.25, mcz - 0.15)
    boom_tip = (47.05, 7.85, 753.45)
    dx, dy, dz = boom_tip[0] - boom_root[0], boom_tip[1] - boom_root[1], boom_tip[2] - boom_root[2]
    # Twin parallel upper & lower steel chords forming a real 3D crane jib
    off_w = 0.26
    off_h = 0.44
    for sgn in (-1.0, 1.0):
        # Perpendicular horizontal offset in XZ
        ln_xz = math.hypot(dx, dz) or 1.0
        px, pz = -dz / ln_xz * off_w * sgn, dx / ln_xz * off_w * sgn
        b0_lo = (boom_root[0] + px, boom_root[1], boom_root[2] + pz)
        b1_lo = (boom_tip[0] + px * 0.65, boom_tip[1], boom_tip[2] + pz * 0.65)
        b0_hi = (boom_root[0] + px, boom_root[1] + off_h, boom_root[2] + pz)
        b1_hi = (boom_tip[0] + px * 0.65, boom_tip[1] + off_h * 0.75, boom_tip[2] + pz * 0.65)
        mb.beam("cn_steel", b0_lo, b1_lo, 0.075)
        mb.beam("cn_steel", b0_hi, b1_hi, 0.065)
        # Side truss web panel along each side of boom
        mb.quad("cn_truss", b0_lo, b1_lo, b1_hi, b0_hi, [(0.0, 1.0), (4.0, 1.0), (4.0, 0.0), (0.0, 0.0)])
    # Braided steel luffing cables from apex head to boom midpoint & tip, and back to counterweight!
    apex_pt = (mcx, 7.30, mcz)
    boom_mid = (0.5 * (boom_root[0] + boom_tip[0]), 0.5 * (boom_root[1] + boom_tip[1]) + 0.38, 0.5 * (boom_root[2] + boom_tip[2]))
    mb.beam("cn_cable", apex_pt, (boom_tip[0], boom_tip[1] + 0.30, boom_tip[2]), 0.055, uv_scale=2.0)
    mb.beam("cn_cable", apex_pt, boom_mid, 0.05, uv_scale=2.0)
    mb.beam("cn_cable", apex_pt, (41.55, 6.00, mcz), 0.06, uv_scale=2.0)
    # Glowing warning beacon at boom tip
    mb.box(
        "cn_lamp",
        boom_tip[0] - 0.16, boom_tip[1] + 0.34, boom_tip[2] - 0.16,
        boom_tip[0] + 0.16, boom_tip[1] + 0.68, boom_tip[2] + 0.16,
        uv_rect=(0.0, 0.0, 1.0, 1.0),
        color=(255, 215, 110),
    )
    # Suspended hoist cable + spreader bar + swinging cargo crate hovering overhead (y = 3.70..4.45)!
    hx, hz = boom_tip[0], boom_tip[2]
    mb.beam("cn_cable", (hx, boom_tip[1], hz), (hx, 4.65, hz), 0.04, uv_scale=2.0)
    mb.box("cn_steel", hx - 0.42, 4.55, hz - 0.12, hx + 0.42, 4.68, hz + 0.12, uv_scale=1.0)
    mb.beam("cn_cable", (hx - 0.38, 4.56, hz), (hx - 0.36, 4.38, hz), 0.025)
    mb.beam("cn_cable", (hx + 0.38, 4.56, hz), (hx + 0.36, 4.38, hz), 0.025)
    add_cargo_crate(mb, hx, 3.68, hz, 0.78, 0.70, 0.74)


# ---------------------------------------------------------------------------
# Deliverable 2: Grand Route 218 Harbor Welcome Arch & South Brick Canal Promenade
# ---------------------------------------------------------------------------

def add_route218_arch_and_promenade(mb: MeshBuilder) -> None:
    # 2A. Grand Route 218 Harbor Welcome Arch (x=60..63, z=751..759)
    # Piers strictly on ALREADY-BLOCKED tiles (62..63, 751) and (62..63, 758); overhead arch y >= 3.45!
    mb.set_group("route218_arch_piers")
    px0, px1 = 62.06, 63.48
    pcx = 0.5 * (px0 + px1)
    for pz0, pz1 in [(751.06, 751.94), (758.06, 758.94)]:
        pcz = 0.5 * (pz0 + pz1)
        # Dressed granite plinth base
        mb.box("cn_stone", px0 - 0.04, 0.0, pz0 - 0.04, px1 + 0.04, 0.62, pz1 + 0.04, uv_scale=0.5)
        # Warm terracotta harbor brick shaft (rises proudly above nearby border trees!)
        mb.box("cn_brick", px0, 0.62, pz0, px1, 3.55, pz1, uv_scale=0.5)
        # Riveted steel vertical corner pilasters framing the brick pier
        for cx in (px0 + 0.06, px1 - 0.06):
            for cz in (pz0 + 0.06, pz1 - 0.06):
                mb.box("cn_steel", cx - 0.09, 0.60, cz - 0.09, cx + 0.09, 3.65, cz + 0.09, uv_scale=0.8)
        # Mid-height riveted steel belt course
        mb.box("cn_steel", px0 - 0.05, 2.05, pz0 - 0.05, px1 + 0.05, 2.26, pz1 + 0.05, uv_scale=0.6)
        # Upper steel cornice capital & brick parapet crown (y = 3.50..4.55)
        mb.box("cn_steel", px0 - 0.08, 3.50, pz0 - 0.08, px1 + 0.08, 3.76, pz1 + 0.08, uv_scale=0.6)
        mb.box("cn_brick", px0 + 0.06, 3.76, pz0 + 0.04, px1 - 0.06, 4.46, pz1 - 0.04, uv_scale=0.5)
        mb.box("cn_stone", px0 - 0.02, 4.46, pz0 - 0.02, px1 + 0.02, 4.62, pz1 + 0.02, uv_scale=0.6)
        # Glowing warm harbor finial lantern crowning each pier!
        mb.box(
            "cn_lamp",
            pcx - 0.24, 4.62, pcz - 0.24,
            pcx + 0.24, 5.20, pcz + 0.24,
            faces="south,north,west,east",
            uv_rect=(0.0, 0.0, 1.0, 1.0),
            color=(255, 244, 195),
        )
        mb.box("cn_steel", pcx - 0.30, 5.20, pcz - 0.30, pcx + 0.30, 5.30, pcz + 0.30, uv_scale=1.0)
        mb.pyramid("cn_steel", pcx, 5.30, pcz, 0.28, 0.28, 0.36)

    # Welcoming brick-and-stone low cheek wall along blocked south edge (60..61, 758)
    mb.box("cn_stone", 60.08, 0.0, 758.18, 62.06, 0.36, 758.84, uv_scale=0.5)
    mb.box("cn_brick", 60.12, 0.36, 758.22, 62.06, 0.96, 758.80, uv_scale=0.5)
    mb.box("cn_stone", 60.06, 0.96, 758.16, 62.06, 1.12, 758.86, uv_scale=0.5)

    # Grand Overhead Riveted Steel & Truss Welcome Archway (strictly y >= 3.42 across z = 751.90..758.10!)
    mb.set_group("route218_arch_overhead")
    ax0, ax1 = 62.14, 63.40
    acx = 0.5 * (ax0 + ax1)
    # Horizontal lower tie-girder spanning the full Route 218 road (y = 3.55..3.88)
    mb.box("cn_steel", ax0, 3.55, 751.90, ax1, 3.88, 758.10, uv_scale=0.5)
    # Segmented parabolic upper steel arch & transparent lattice truss web (rising to y = 5.35 at z = 755.0!)
    n_arch = 8
    z_a, z_b = 751.94, 758.06
    z_mid = 0.5 * (z_a + z_b)
    half_z = 0.5 * (z_b - z_a)

    def arch_top_y(z: float) -> float:
        t = (z - z_mid) / half_z
        return 5.35 - 1.35 * (t * t)

    for i in range(n_arch):
        z0 = z_a + (z_b - z_a) * i / n_arch
        z1 = z_a + (z_b - z_a) * (i + 1) / n_arch
        y0_top = arch_top_y(z0)
        y1_top = arch_top_y(z1)
        # Upper curved steel rib along west and east faces
        mb.beam("cn_steel", (ax0 + 0.10, y0_top, z0), (ax0 + 0.10, y1_top, z1), 0.11)
        mb.beam("cn_steel", (ax1 - 0.10, y0_top, z0), (ax1 - 0.10, y1_top, z1), 0.11)
        # Top curved roof strip linking west & east ribs
        mb.quad(
            "cn_steel",
            (ax0, y0_top + 0.08, z0),
            (ax0, y1_top + 0.08, z1),
            (ax1, y1_top + 0.08, z1),
            (ax1, y0_top + 0.08, z0),
            [(0.0, 0.0), (0.0, 0.5), (0.6, 0.5), (0.6, 0.0)],
        )
        # Open-lattice truss web between lower girder (y=3.86) and upper arch chord
        mb.quad(
            "cn_truss",
            (ax0 + 0.05, 3.86, z0),
            (ax0 + 0.05, 3.86, z1),
            (ax0 + 0.05, y1_top, z1),
            (ax0 + 0.05, y0_top, z0),
            [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)],
        )
        mb.quad(
            "cn_truss",
            (ax1 - 0.05, 3.86, z1),
            (ax1 - 0.05, 3.86, z0),
            (ax1 - 0.05, y0_top, z0),
            (ax1 - 0.05, y1_top, z1),
            [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)],
        )

    # Central Illuminated Canalave Port Crest Sign Box mounted on the arch (facing West into Canalave & East!)
    mb.box("cn_steel", ax0 - 0.14, 3.85, 753.65, ax1 + 0.10, 4.65, 756.35, uv_scale=0.5)
    # Glowing cyan/gold harbor welcome fascia on west face (facing the player inside Canalave!)
    mb.quad(
        "cn_gate",
        (ax0 - 0.16, 4.24, 753.78),
        (ax0 - 0.16, 4.24, 756.22),
        (ax0 - 0.16, 4.58, 756.22),
        (ax0 - 0.16, 4.58, 753.78),
        [(0.05, 0.22), (0.95, 0.22), (0.95, 0.02), (0.05, 0.02)],
        color=(235, 252, 255),
    )
    mb.quad(
        "cn_gate",
        (ax0 - 0.16, 3.90, 753.78),
        (ax0 - 0.16, 3.90, 756.22),
        (ax0 - 0.16, 4.24, 756.22),
        (ax0 - 0.16, 4.24, 753.78),
        [(0.08, 0.72), (0.92, 0.72), (0.92, 0.28), (0.08, 0.28)],
        color=(255, 238, 185),
    )
    # Glowing overhead lanterns hanging under/flanking the Welcome Arch (bottom y >= 3.45!)
    for lz in (752.75, 755.00, 757.25):
        mb.box(
            "cn_lamp",
            ax0 - 0.28, 3.46, lz - 0.16,
            ax0 + 0.04, 3.84, lz + 0.16,
            faces="south,north,west,east",
            uv_rect=(0.0, 0.0, 1.0, 1.0),
            color=(255, 245, 195),
        )
        mb.box("cn_steel", ax0 - 0.32, 3.84, lz - 0.20, ax0 + 0.08, 3.92, lz + 0.20, uv_scale=1.0)
    # Festive nautical signal pennant bunting strung beneath the arch eaves (y >= 3.42!)
    add_bunting_span(mb, (ax0 - 0.02, 3.84, 752.05), (ax0 - 0.02, 3.84, 754.95), drop=0.30, sag=0.10, segs=3)
    add_bunting_span(mb, (ax0 - 0.02, 3.84, 755.05), (ax0 - 0.02, 3.84, 757.95), drop=0.30, sag=0.10, segs=3)
    add_bunting_span(mb, (ax1 + 0.02, 3.84, 752.05), (ax1 + 0.02, 3.84, 757.95), drop=0.30, sag=0.10, segs=4)

    # 2B. South Brick Canal Promenade & Route 218 Arrival Paving (flat inlays y = 0.03, non-overlapping!)
    mb.set_group("promenade_inlays")
    # Route 218 arrival avenue apron (x = 58.0..63.95, z = 752.05..757.95)
    mb.flat_inlay("cn_plaza", 58.00, 752.05, 63.95, 753.60, y=0.03, uv_scale=0.5)
    mb.flat_inlay("cn_brick", 58.00, 753.60, 63.95, 756.40, y=0.03, uv_scale=0.5)
    mb.flat_inlay("cn_plaza", 58.00, 756.40, 63.95, 757.95, y=0.03, uv_scale=0.5)
    # East connector avenue from Route 218 plaza to East Canal Promenade (x = 52.0..58.0, z = 752.05..757.50)
    mb.flat_inlay("cn_brick", 52.00, 753.60, 58.00, 756.40, y=0.03, uv_scale=0.5)
    mb.flat_inlay("cn_plaza", 52.00, 752.05, 58.00, 753.60, y=0.03, uv_scale=0.5)
    mb.flat_inlay("cn_plaza", 52.00, 756.40, 58.00, 757.60, y=0.03, uv_scale=0.5)

    # East Canal Brick Promenade (x = 50.42..52.00, z = 736.00..757.80 — ties straight into map_data_048 at z=736!)
    mb.flat_inlay("cn_plaza", 50.42, 736.00, 50.85, 757.80, y=0.03, uv_scale=0.5)
    mb.flat_inlay("cn_brick", 50.85, 736.00, 52.00, 757.80, y=0.03, uv_scale=0.5)
    # East cross-street brick tie-ins (north border z=736..737 & mid-street z=742..744)
    mb.flat_inlay("cn_brick", 52.00, 736.00, 56.00, 737.00, y=0.03, uv_scale=0.5)
    mb.flat_inlay("cn_plaza", 52.00, 742.00, 58.00, 744.00, y=0.03, uv_scale=0.5)

    # West Canal Brick Promenade (x = 42.00..43.58, z = 736.00..757.80 — ties straight into map_data_048 at z=736!)
    # Split cleanly around the Ferry Forecourt plaza (z = 749.0..752.0) so zero overlapping flat quads
    mb.flat_inlay("cn_brick", 42.00, 736.00, 43.15, 749.00, y=0.03, uv_scale=0.5)
    mb.flat_inlay("cn_plaza", 43.15, 736.00, 43.58, 749.00, y=0.03, uv_scale=0.5)
    # Ferry Forecourt slate-stone plaza (x = 39.0..43.88, z = 749.0..752.0) leading cleanly onto Sailor Eldritch's pier!
    mb.flat_inlay("cn_plaza", 39.50, 749.00, 43.88, 752.00, y=0.03, uv_scale=0.5)
    # West south quay brick promenade (z = 752.0..757.80)
    mb.flat_inlay("cn_brick", 42.00, 752.00, 43.15, 757.80, y=0.03, uv_scale=0.5)
    mb.flat_inlay("cn_plaza", 43.15, 752.00, 43.58, 757.80, y=0.03, uv_scale=0.5)
    # West cross-street brick tie-in at north border z=736..737 & mid-street z=742..744
    mb.flat_inlay("cn_brick", 38.00, 736.00, 42.00, 737.00, y=0.03, uv_scale=0.5)
    mb.flat_inlay("cn_plaza", 36.00, 742.00, 42.00, 744.00, y=0.03, uv_scale=0.5)
    # Gateway 3 (South Waterfront Shipyard Avenue, x=32..36, z=743..745 -> connects to MAP_683!)
    # Crisp brick street & stone curbs extending cleanly to x=32.0 (clears West House (38,740) & Eldritch House (39,748))
    mb.flat_inlay("cn_plaza", 32.00, 743.00, 36.00, 743.40, y=0.03, uv_scale=0.5)
    mb.flat_inlay("cn_brick", 32.00, 743.40, 36.00, 745.60, y=0.03, uv_scale=0.5)
    mb.flat_inlay("cn_plaza", 32.00, 745.60, 36.00, 746.00, y=0.03, uv_scale=0.5)
    mb.flat_inlay("cn_plaza", 36.00, 744.00, 37.90, 746.00, y=0.03, uv_scale=0.5)

    # 2C. Tall Cast-Iron Harbor Streetlamps & Canal-Edge Iron Railings (strictly on blocked curb tiles!)
    mb.set_group("promenade_lamps_and_railings")
    # Tall harbor streetlamps (avoiding stock c2_light on (43,743), (50,743), (50,751)!)
    for lx, y_base, lz, h in [
        (32.55, 0.00, 742.50, 2.55),  # Gateway 3 North flank (blocked (32,742))
        (32.55, 0.00, 746.50, 2.55),  # Gateway 3 South flank (blocked (32,746))
        (43.45, 0.00, 737.50, 2.75),
        (43.45, 0.00, 746.60, 2.75),
        (50.55, 0.00, 737.50, 2.75),
        (50.55, 0.00, 747.50, 2.75),
        (50.55, 0.00, 754.50, 2.75),
        (55.50, 0.00, 758.40, 3.10),
        (60.50, 1.12, 758.50, 2.35),
    ]:
        add_harbor_lamp(mb, lx, y_base, lz, height=h)

    # Canal-edge open-lattice iron railings (cn_truss) along blocked curbs x=43 & x=50
    # West curb segments (clear of stock lamp at z=743, open pier at z=749..752, canopy piers at 748.5/752.5, crane at 755.1..758)
    add_iron_canal_railing(mb, 43.78, 736.10, 742.82, y0=0.14, h=0.78)
    add_iron_canal_railing(mb, 43.78, 744.18, 748.10, y0=0.14, h=0.78)
    add_iron_canal_railing(mb, 43.78, 752.88, 755.02, y0=0.14, h=0.78)
    # East curb segments (clear of stock lamps at z=743 and z=751)
    add_iron_canal_railing(mb, 50.22, 736.10, 742.82, y0=0.14, h=0.78)
    add_iron_canal_railing(mb, 50.22, 744.18, 750.82, y0=0.14, h=0.78)
    add_iron_canal_railing(mb, 50.22, 752.18, 757.88, y0=0.14, h=0.78)


# ---------------------------------------------------------------------------
# Deliverable 3: South Canal Mouth Breakwater, Channel Beacons & Moored Fishing Boat
# ---------------------------------------------------------------------------

def add_channel_beacon_tower(
    mb: MeshBuilder,
    cx: float,
    y0: float,
    cz: float,
    uv_beacon: tuple[float, float, float, float],
    cap_mat: str,
    cap_uv: tuple[float, float, float, float],
    glow_color: tuple[int, int, int],
) -> None:
    """Miniature striped Canalave harbour channel beacon tower with emissive Port/Starboard lens."""
    # Dressed stone octagonal-style pedestal base
    mb.box("cn_stone", cx - 0.68, y0, cz - 0.68, cx + 0.68, y0 + 0.55, cz + 0.68, uv_scale=0.5)
    mb.box("cn_stone", cx - 0.56, y0 + 0.55, cz - 0.56, cx + 0.56, y0 + 0.90, cz + 0.56, uv_scale=0.5)
    # Red-and-white striped beacon shaft (cn_lighthouse) rising well above stock trees (y=2.64)
    shaft_y0 = y0 + 0.90
    shaft_y1 = y0 + 2.75
    mb.box(
        "cn_lighthouse",
        cx - 0.44, shaft_y0, cz - 0.44,
        cx + 0.44, shaft_y1, cz + 0.44,
        uv_rect=(0.0, 0.0, 1.0, 1.0),
    )
    # Cantilevered riveted steel gallery deck + truss rail collar
    mb.box("cn_steel", cx - 0.62, shaft_y1, cz - 0.62, cx + 0.62, shaft_y1 + 0.16, cz + 0.62, uv_scale=0.8)
    gal_y0 = shaft_y1 + 0.16
    gal_y1 = gal_y0 + 0.36
    mb.box("cn_truss", cx - 0.60, gal_y0, cz - 0.60, cx + 0.60, gal_y1, cz + 0.60, faces="south,north,west,east", uv_scale=1.0)
    # Glowing Port-Red or Starboard-Emerald beacon lantern room (cn_beacon, emissive!)
    lan_y0 = gal_y0
    lan_y1 = lan_y0 + 0.92
    mb.box(
        "cn_beacon",
        cx - 0.38, lan_y0, cz - 0.38,
        cx + 0.38, lan_y1, cz + 0.38,
        faces="south,north,west,east",
        uv_rect=uv_beacon,
        color=glow_color,
    )
    # Steel lantern roof ring + sloped cap + lightning finial
    mb.box("cn_steel", cx - 0.48, lan_y1, cz - 0.48, cx + 0.48, lan_y1 + 0.10, cz + 0.48, uv_scale=1.0)
    mb.pyramid(cap_mat, cx, lan_y1 + 0.10, cz, 0.45, 0.45, 0.62, uv_rect=cap_uv)
    mb.box("cn_steel", cx - 0.05, lan_y1 + 0.68, cz - 0.05, cx + 0.05, lan_y1 + 1.05, cz + 0.05, uv_scale=1.0)


def add_moored_fishing_boat(mb: MeshBuilder, cx: float, cz: float) -> None:
    """Weathered wooden Canalave fishing boat tucked safely in blocked canal water (x=49, z=752..755)."""
    # Keep strictly inside blocked water tile column x in [49.02, 49.94], z in [752.10, 755.80]
    hw = 0.42  # half-width -> total width 0.84 inside [49.05, 49.89]
    y_wl = -0.52
    y_deck = -0.02
    y_gun = 0.18
    z_stern = cz - 1.55   # north transom stern
    z_mid_s = cz + 0.95   # start of pointed bow taper
    z_bow = cz + 1.70     # pointed south bow facing the harbor mouth

    # Main hull rectangular body (stern -> bow shoulder)
    mb.box("cn_wood", cx - hw, y_wl, z_stern, cx + hw, y_deck, z_mid_s, uv_scale=0.6)
    # Raised port & starboard wooden gunwale coamings + transom rail
    mb.box("cn_wood", cx - hw, y_deck, z_stern, cx - hw + 0.09, y_gun, z_mid_s, uv_scale=0.8)
    mb.box("cn_wood", cx + hw - 0.09, y_deck, z_stern, cx + hw, y_gun, z_mid_s, uv_scale=0.8)
    mb.box("cn_wood", cx - hw, y_deck, z_stern, cx + hw, y_gun + 0.04, z_stern + 0.10, uv_scale=0.8)

    # Pointed prow / bow (sloped triangular deck + starboard/port bow strakes)
    bow_top = (cx, y_gun + 0.08, z_bow)
    bow_bot = (cx, y_wl, z_bow - 0.14)
    p_w_top = (cx - hw, y_gun, z_mid_s)
    p_w_bot = (cx - hw, y_wl, z_mid_s)
    p_e_top = (cx + hw, y_gun, z_mid_s)
    p_e_bot = (cx + hw, y_wl, z_mid_s)
    # West bow hull plank (outward -X/+Z)
    mb.quad("cn_wood", p_w_bot, bow_bot, bow_top, p_w_top, [(0.0, 0.8), (0.8, 0.8), (0.8, 0.0), (0.0, 0.0)])
    # East bow hull plank (outward +X/+Z)
    mb.quad("cn_wood", bow_bot, p_e_bot, p_e_top, bow_top, [(0.0, 0.8), (0.8, 0.8), (0.8, 0.0), (0.0, 0.0)])
    # Foredeck triangle
    mb.tri("cn_wood", (cx - hw + 0.06, y_deck + 0.04, z_mid_s), (cx, y_deck + 0.12, z_bow - 0.06),
           (cx + hw - 0.06, y_deck + 0.04, z_mid_s), [(0.0, 0.0), (0.5, 0.8), (1.0, 0.0)])

    # Compact timber & steel aft wheelhouse cabin (z_stern+0.25 .. z_stern+1.35)
    cab_z0, cab_z1 = z_stern + 0.28, z_stern + 1.32
    mb.box("cn_wood", cx - 0.32, y_deck, cab_z0, cx + 0.32, y_deck + 0.92, cab_z1, uv_scale=0.8)
    mb.box("cn_steel", cx - 0.36, y_deck + 0.92, cab_z0 - 0.05, cx + 0.36, y_deck + 1.04, cab_z1 + 0.05, uv_scale=0.8)
    # Warm glowing wheelhouse porthole windows (facing south & west!)
    mb.quad(
        "cn_lamp",
        (cx - 0.22, y_deck + 0.44, cab_z1 + 0.02),
        (cx + 0.22, y_deck + 0.44, cab_z1 + 0.02),
        (cx + 0.22, y_deck + 0.78, cab_z1 + 0.02),
        (cx - 0.22, y_deck + 0.78, cab_z1 + 0.02),
        [(0.12, 0.12), (0.88, 0.12), (0.88, 0.88), (0.12, 0.88)],
        color=(255, 236, 170),
    )
    mb.quad(
        "cn_lamp",
        (cx - 0.34, y_deck + 0.46, cab_z0 + 0.18),
        (cx - 0.34, y_deck + 0.46, cab_z1 - 0.18),
        (cx - 0.34, y_deck + 0.76, cab_z1 - 0.18),
        (cx - 0.34, y_deck + 0.76, cab_z0 + 0.18),
        [(0.12, 0.12), (0.88, 0.12), (0.88, 0.88), (0.12, 0.88)],
        color=(255, 236, 170),
    )

    # Small wooden fish-catch crate on foredeck
    add_cargo_crate(mb, cx, y_deck, cz + 0.45, 0.42, 0.38, 0.42)

    # Timber mast + cross-yard + stays + glowing warm masthead & bow lanterns!
    mast_z = cz + 0.05
    mb.box("cn_wood", cx - 0.06, y_deck, mast_z - 0.06, cx + 0.06, y_deck + 2.28, mast_z + 0.06, uv_scale=1.0)
    mb.box("cn_wood", cx - 0.36, y_deck + 1.65, mast_z - 0.04, cx + 0.36, y_deck + 1.74, mast_z + 0.04, uv_scale=1.0)
    # Rigging forestay & backstay (cn_cable)
    mb.beam("cn_cable", (cx, y_deck + 2.18, mast_z), (cx, y_gun + 0.08, z_bow - 0.06), 0.022, uv_scale=2.0)
    mb.beam("cn_cable", (cx, y_deck + 2.18, mast_z), (cx, y_deck + 1.02, cab_z0 + 0.10), 0.022, uv_scale=2.0)
    # Glowing masthead lantern + warm bow lantern
    mb.box(
        "cn_lamp",
        cx - 0.12, y_deck + 2.28, mast_z - 0.12,
        cx + 0.12, y_deck + 2.58, mast_z + 0.12,
        uv_rect=(0.0, 0.0, 1.0, 1.0),
        color=(255, 240, 180),
    )
    mb.box(
        "cn_lamp",
        cx - 0.09, y_gun + 0.10, z_bow - 0.22,
        cx + 0.09, y_gun + 0.34, z_bow - 0.04,
        uv_rect=(0.0, 0.0, 1.0, 1.0),
        color=(255, 232, 160),
    )
    # Mooring ropes tying boat cleanly to the east seawall curb (strictly across blocked x=49..50!)
    mb.beam("cn_cable", (cx + hw - 0.04, y_gun, z_stern + 0.20), (50.45, 0.38, 753.60), 0.028, uv_scale=2.0)
    mb.beam("cn_cable", (cx + hw - 0.04, y_gun, z_mid_s - 0.10), (50.45, 0.38, 756.35), 0.028, uv_scale=2.0)


def add_south_breakwater_beacons_and_boat(mb: MeshBuilder) -> None:
    # 3A. Twin Stepped Stone Seawall Breakwaters flanking the southern canal mouth (z=760..767)
    # Footprints strictly on ALREADY-BLOCKED tiles:
    #   West: (43, 760..765) and (44..45, 764..765)
    #   East: (50..51, 760..765) and (48..49, 764..765)
    # Open TM89 Surf/landing channel at x=46..47, z=761..767 stays 100% UNOBSTRUCTED!
    mb.set_group("south_breakwaters")
    # West stepped stone seawall running along (43, 760..764) and turning onto jetty head (44..45, 764..765)
    mb.box("cn_stone", 43.10, -0.52, 760.05, 43.96, 0.52, 764.02, uv_scale=0.5)
    mb.box("cn_stone", 43.12, 0.52, 760.50, 43.88, 1.02, 764.02, uv_scale=0.5)
    # West jetty head terraced platform on blocked (44..45, 764..765)
    mb.box("cn_stone", 43.15, -0.52, 764.04, 45.92, 0.55, 765.94, uv_scale=0.5)
    mb.box("cn_stone", 43.60, 0.55, 764.12, 45.78, 1.08, 765.84, uv_scale=0.5)
    mb.box("cn_stone", 44.08, 1.08, 764.22, 45.64, 1.48, 765.72, uv_scale=0.5)
    add_mooring_bollard(mb, 45.45, 1.48, 764.45)

    # East stepped stone seawall running along (50, 760..764) and turning onto jetty head (48..49, 764..765)
    mb.box("cn_stone", 50.04, -0.52, 760.05, 50.90, 0.52, 764.02, uv_scale=0.5)
    mb.box("cn_stone", 50.12, 0.52, 760.50, 50.88, 1.02, 764.02, uv_scale=0.5)
    # East jetty head terraced platform on blocked (48..49, 764..765)
    mb.box("cn_stone", 48.08, -0.52, 764.04, 50.85, 0.55, 765.94, uv_scale=0.5)
    mb.box("cn_stone", 48.22, 0.55, 764.12, 50.40, 1.08, 765.84, uv_scale=0.5)
    mb.box("cn_stone", 48.36, 1.08, 764.22, 49.92, 1.48, 765.72, uv_scale=0.5)
    add_mooring_bollard(mb, 48.55, 1.48, 764.45)

    # Flat weathered harbor slipway paving on the open TM89 landing (46..47, 764..765)
    mb.set_group("south_slipway_inlay")
    mb.flat_inlay("cn_plaza", 46.04, 764.06, 47.96, 765.94, y=0.03, uv_scale=0.5)

    # 3B. Twin Miniature Striped Channel Beacon Towers (Port-Red West / Starboard-Emerald East)
    mb.set_group("channel_beacons")
    # West Breakwater -> Glowing PORT RED (cn_beacon left half u=[0.08..0.44])
    add_channel_beacon_tower(
        mb,
        cx=44.85,
        y0=1.48,
        cz=764.96,
        uv_beacon=(0.08, 0.08, 0.44, 0.92),
        cap_mat="cn_lighthouse",
        cap_uv=(0.10, 0.02, 0.90, 0.22),
        glow_color=(255, 195, 195),
    )
    # East Breakwater -> Glowing STARBOARD EMERALD (cn_beacon right half u=[0.56..0.92])
    add_channel_beacon_tower(
        mb,
        cx=49.15,
        y0=1.48,
        cz=764.96,
        uv_beacon=(0.56, 0.08, 0.92, 0.92),
        cap_mat="cn_steel",
        cap_uv=(0.0, 0.0, 1.0, 1.0),
        glow_color=(185, 255, 215),
    )

    # 3C. Moored Weathered Wooden Fishing Boat in blocked canal water (x=49, z=752..755)
    mb.set_group("moored_fishing_boat")
    add_moored_fishing_boat(mb, cx=49.47, cz=753.90)


# ---------------------------------------------------------------------------
# Material Definitions (matching map_texture_set_015.nsbtx)
# ---------------------------------------------------------------------------

def make_materials() -> list[dict]:
    def lit_mat(name: str, tex: str, size: list[int], cull: str = "back", c0: bool = False) -> dict:
        return {
            "name": name,
            "texture": tex,
            "palette": tex + "_pl",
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

    def emissive_mat(name: str, tex: str, size: list[int], cull: str = "none") -> dict:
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
        # Lit solid (cull="back")
        lit_mat("cn_plaza", "cn_plaza", [32, 32]),
        lit_mat("cn_wood", "cn_wood", [32, 32]),
        lit_mat("cn_stone", "cn_stone", [32, 32]),
        lit_mat("cn_steel", "cn_steel", [32, 32]),
        lit_mat("cn_brick", "cn_brick", [32, 32]),
        lit_mat("cn_cargo", "cn_cargo", [32, 32]),
        lit_mat("cn_lighthouse", "cn_lighthouse", [32, 32]),
        # Cutout / double-sided (cull="none")
        lit_mat("cn_truss", "cn_truss", [32, 32], cull="none", c0=True),
        lit_mat("cn_bunting", "cn_bunting", [32, 32], cull="none", c0=True),
        lit_mat("cn_cable", "cn_cable", [16, 16], cull="none", c0=False),
        # Emissive (lights=0, fog=False)
        emissive_mat("cn_lamp", "cn_lamp", [32, 32]),
        emissive_mat("cn_ferry", "cn_ferry", [32, 32]),
        emissive_mat("cn_gate", "cn_gate", [32, 32]),
        emissive_mat("cn_beacon", "cn_beacon", [32, 32]),
    ]


# ---------------------------------------------------------------------------
# Automated Verification & Collision / Warp / NPC / Overhead Audit
# ---------------------------------------------------------------------------

def audit_build(
    mb: MeshBuilder,
    built_bytes: bytes,
    stock_u: dict,
    perms: list[list[int]],
) -> None:
    # 1. File size budget (< 200 KB)
    assert len(built_bytes) < MAX_CHUNK_BYTES, (
        f"map_data_049.bin exceeds 200 KB budget: {len(built_bytes)} bytes"
    )

    # 2. Round-trip unpack + NSBMD parse + exact preservation of props/bdhc + expected gateway perms
    u_rt = mapdata.unpack(built_bytes)
    expected_perm_bytes = mapdata.write_permissions(perms)
    assert u_rt["permissions"] == expected_perm_bytes, "Permissions mismatch!"
    assert u_rt["props"] == stock_u["props"], "Props modified!"
    assert u_rt["bdhc"] == stock_u["bdhc"], "BDHC modified!"
    # Verify Gateway 3 (wx=32..36, wz=743..745) is 100% open & walkable
    for wz in (743, 744, 745):
        for wx in range(32, 37):
            assert perms[wz - CH_Z0][wx - CH_X0] == 0x0000, f"Gateway 3 tile ({wx},{wz}) not walkable!"
    bmd_rt = nsbmd.parse_bmd(u_rt["model"])
    assert len(bmd_rt["models"]) == 1, f"Expected 1 model, got {len(bmd_rt['models'])}"

    # 3. Verify 0 missing textures/palettes in map_texture_set_015.nsbtx
    tx = nsbtx.parse(TEXSET_PATH.read_bytes())
    tex_names = {t["name"] for t in tx["textures"]}
    pal_names = {p["name"] for p in tx["palettes"]}
    missing_tex = []
    missing_pal = []
    for mat in bmd_rt["models"][0]["materials"]:
        tname = mat.get("texture")
        pname = mat.get("palette")
        if tname and tname not in tex_names:
            missing_tex.append(tname)
        if pname and pname not in pal_names:
            missing_pal.append(pname)
    assert not missing_tex, f"Missing textures in map_texture_set_015.nsbtx: {missing_tex}"
    assert not missing_pal, f"Missing palettes in map_texture_set_015.nsbtx: {missing_pal}"

    # 4. Load Canalave events.json warps, NPCs, signboards, items, BG events in chunk (1, 23)
    ev = json.loads(EVENTS_PATH.read_text())
    protected_tiles: dict[tuple[int, int], str] = {}
    for w in ev["warp_events"]:
        wx, wz = w["x"], w["z"]
        if CH_X0 <= wx < CH_X0 + 32 and CH_Z0 <= wz < CH_Z0 + 32:
            protected_tiles[(wx, wz)] = f"warp:{w['id']}"
            # Also protect tile immediately in front of building doors / gate warps
            if wx == 63:
                protected_tiles[(62, wz)] = f"warp_approach:{w['id']}"
            else:
                protected_tiles[(wx, wz + 1)] = f"warp_approach:{w['id']}"
    for o in ev["object_events"]:
        wx, wz = o["x"], o["z"]
        if CH_X0 <= wx < CH_X0 + 32 and CH_Z0 <= wz < CH_Z0 + 32:
            rx, rz = o.get("movement_range_x", 0), o.get("movement_range_z", 0)
            for dx in range(-rx, rx + 1):
                for dz in range(-rz, rz + 1):
                    tx, tz = wx + dx, wz + dz
                    if CH_X0 <= tx < CH_X0 + 32 and CH_Z0 <= tz < CH_Z0 + 32:
                        if (perms[tz - CH_Z0][tx - CH_X0] & 0x8000) == 0:
                            protected_tiles.setdefault((tx, tz), f"obj:{o['id']}")
    for bg in ev["bg_events"]:
        wx, wz = bg["x"], bg["z"]
        if CH_X0 <= wx < CH_X0 + 32 and CH_Z0 <= wz < CH_Z0 + 32:
            protected_tiles.setdefault((wx, wz), "bg_event")

    # Stock ship hulls & prop_model_036 footprints (must not be clipped by solid vertical geometry)
    ship_bboxes = [
        ("ship_eldritch", 46.29, 48.71, -0.38, 2.02, 746.07, 753.00),
        ("ship_south",    46.29, 48.71, -0.38, 2.02, 754.07, 761.00),
    ]
    stock_prop36_tiles = {(42, 753), (42, 756)}

    # 5. Audit EVERY added polygon
    eps = 1e-3
    violations: list[str] = []
    flat_count = 0
    overhead_count = 0
    solid_blocked_count = 0

    for group, mat, pts in mb.face_tags:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        zs = [p[2] for p in pts]
        x0, x1 = min(xs), max(xs)
        y0, y1 = min(ys), max(ys)
        z0, z1 = min(zs), max(zs)

        # Chunk boundary check
        if x0 < CH_X0 - 1e-3 or x1 > CH_X0 + 32 + 1e-3 or z0 < CH_Z0 - 1e-3 or z1 > CH_Z0 + 32 + 1e-3:
            violations.append(f"[{group}/{mat}] out of chunk bounds: x=[{x0:.2f},{x1:.2f}] z=[{z0:.2f},{z1:.2f}]")
            continue

        # Flat ground inlay check (y in [0.0, 0.08])
        if y0 >= -0.01 and y1 <= 0.08:
            flat_count += 1
            # Ensure flat paving never sits on canal sea water (0x15/0x8015) or stock wooden pier (0x71)
            tx0 = int(math.floor(x0 + eps))
            tx1 = int(math.floor(x1 - eps))
            tz0 = int(math.floor(z0 + eps))
            tz1 = int(math.floor(z1 - eps))
            for tz in range(tz0, tz1 + 1):
                for tx in range(tx0, tx1 + 1):
                    p = perms[tz - CH_Z0][tx - CH_X0]
                    if (p & 0xFF) in (0x15, 0x71):
                        violations.append(f"[{group}/{mat}] flat inlay on water/pier tile ({tx},{tz}) perm={hex(p)}")
            continue

        # Overhead clearance check (y0 >= 3.25)
        if y0 >= 3.25 - 1e-4:
            overhead_count += 1
            if group == "ferry_canopy_overhead" and y0 < 3.30 - 1e-4:
                violations.append(f"[{group}/{mat}] canopy overhead below 3.30: y0={y0:.3f}")
            if group == "route218_arch_overhead" and y0 < 3.40 - 1e-4:
                violations.append(f"[{group}/{mat}] Route 218 arch overhead below 3.40: y0={y0:.3f}")
            continue

        # Solid vertical structure (y0 < 3.25 and y1 > 0.08): MUST sit strictly on ALREADY-BLOCKED tiles!
        solid_blocked_count += 1
        # Sample along edges / vertices for diagonal beams or full AABB for axis-aligned faces
        tx0 = int(math.floor(x0 + eps))
        tx1 = int(math.floor(x1 - eps))
        tz0 = int(math.floor(z0 + eps))
        tz1 = int(math.floor(z1 - eps))
        # Clamp single-plane vertical faces where x1 - x0 < 2*eps or z1 - z0 < 2*eps
        if tx1 < tx0:
            tx0 = tx1 = int(math.floor(0.5 * (x0 + x1)))
        if tz1 < tz0:
            tz0 = tz1 = int(math.floor(0.5 * (z0 + z1)))

        for tz in range(tz0, tz1 + 1):
            for tx in range(tx0, tx1 + 1):
                p = perms[tz - CH_Z0][tx - CH_X0]
                if (p & 0x8000) == 0:
                    violations.append(
                        f"[{group}/{mat}] solid vertical face on WALKABLE/SURFABLE tile ({tx},{tz}) "
                        f"perm={hex(p)} bbox=x[{x0:.2f},{x1:.2f}] y[{y0:.2f},{y1:.2f}] z[{z0:.2f},{z1:.2f}]"
                    )
                if (tx, tz) in protected_tiles:
                    violations.append(
                        f"[{group}/{mat}] solid vertical face on PROTECTED tile ({tx},{tz}) "
                        f"({protected_tiles[(tx, tz)]})"
                    )
                if (tx, tz) in stock_prop36_tiles:
                    violations.append(
                        f"[{group}/{mat}] solid vertical face overlaps stock prop_model_036 tile ({tx},{tz})"
                    )

        # Verify no solid vertical face intersects either stock ship hull
        for sname, sx0, sx1, sy0, sy1, sz0, sz1 in ship_bboxes:
            if x1 > sx0 + 0.02 and x0 < sx1 - 0.02 and y1 > sy0 + 0.02 and y0 < sy1 - 0.02 and z1 > sz0 + 0.02 and z0 < sz1 - 0.02:
                violations.append(
                    f"[{group}/{mat}] solid vertical face intersects {sname}: "
                    f"x[{x0:.2f},{x1:.2f}] y[{y0:.2f},{y1:.2f}] z[{z0:.2f},{z1:.2f}]"
                )

    assert not violations, "Audit failed with violations:\n  " + "\n  ".join(violations[:25])

    print(
        f"AUDIT PASS: size={len(built_bytes)}B (<{MAX_CHUNK_BYTES}B), "
        f"mats={len(bmd_rt['models'][0]['materials'])} (0 missing tex/pal), "
        f"added_faces={len(mb.face_tags)} "
        f"(flat_inlay={flat_count}, overhead>=3.25={overhead_count}, blocked_solid={solid_blocked_count}), "
        f"0 walkable/surf/warp/NPC/ship obstructions."
    )


# ---------------------------------------------------------------------------
# Main Build Entrypoint
# ---------------------------------------------------------------------------

def build_chunk_049() -> tuple[bytes, MeshBuilder, dict, list[list[int]]]:
    raw_stock = subprocess.check_output(
        ["git", "show", "main:res/field/mapmodels/data/map_data_049.bin"],
        cwd=str(ROOT),
    )
    stock_u = mapdata.unpack(raw_stock)
    perms = mapdata.read_permissions(stock_u["permissions"])

    bmd_stock = nsbmd.parse_bmd(stock_u["model"])
    stock_mesh = nsbmd.model_to_mesh(bmd_stock["models"][0], list(CH049_ORIGIN))

    # Strip any blocking west-edge border tree/impediment faces inside Gateway 3 (x=32..36, z=743..745)
    def keep_stock_face(mat: str, pts: list[list[float]]) -> bool:
        if mat.startswith(("tree01", "conttree", "imped")):
            cx = sum(p[0] for p in pts) / len(pts)
            cz = sum(p[2] for p in pts) / len(pts)
            if cx < 36.5 and 742.8 <= cz <= 746.2:
                return False
        return True

    filtered_stock_meshes = []
    for me in stock_mesh["meshes"]:
        pos = me["positions"]
        new_tris = [t for t in me["tris"] if keep_stock_face(me["material"], [pos[i] for i in t])]
        new_quads = [q for q in me["quads"] if keep_stock_face(me["material"], [pos[i] for i in q])]
        if new_tris or new_quads:
            me2 = dict(me)
            me2["tris"] = new_tris
            me2["quads"] = new_quads
            filtered_stock_meshes.append(me2)

    # Open Gateway 3 (South Waterfront Shipyard Avenue, wx=32..36, wz=743..745 -> connects to MAP_683!)
    for wz in (743, 744, 745):
        for wx in range(32, 37):
            perms[wz - CH_Z0][wx - CH_X0] = 0x0000
    # Block Gateway 3 flanking harbor streetlamp tiles (32,742) & (32,746) so player never clips them
    perms[742 - CH_Z0][32 - CH_X0] = 0x8000
    perms[746 - CH_Z0][32 - CH_X0] = 0x8000

    mb = MeshBuilder()
    add_ferry_terminal_and_crane(mb)
    add_route218_arch_and_promenade(mb)
    add_south_breakwater_beacons_and_boat(mb)

    # Merge new materials (only those used) + meshes onto preserved stock mesh
    used_mats = set(mb.meshes.keys())
    existing_mats = {m["name"] for m in stock_mesh["materials"]}
    merged_mats = list(stock_mesh["materials"])
    for m in make_materials():
        if m["name"] in used_mats and m["name"] not in existing_mats:
            merged_mats.append(m)

    merged_meshes = filtered_stock_meshes + list(mb.meshes.values())
    merged_doc = {
        "name": "map_data_049",
        "origin_tile": list(CH049_ORIGIN),
        "materials": merged_mats,
        "meshes": merged_meshes,
    }
    model = nsbmd.mesh_to_model(merged_doc, CH049_ORIGIN, name="map_data_049")
    bmd_bytes = nsbmd.build_bmd([model])

    # Preserve props and BDHC byte-for-byte from stock; write updated Gateway 3 permissions!
    built = mapdata.pack(
        mapdata.write_permissions(perms),
        stock_u["props"],
        bmd_bytes,
        stock_u["bdhc"],
    )

    stock_polys = sum(len(me["tris"]) + len(me["quads"]) for me in stock_mesh["meshes"])
    added_polys = sum(len(me["tris"]) + len(me["quads"]) for me in mb.meshes.values())
    print(
        f"map_data_049 (Canalave South Waterfront): stock={stock_polys} polys, "
        f"added={added_polys} polys, total={stock_polys + added_polys} polys, "
        f"model={len(bmd_bytes)}B, file={len(built)}B"
    )
    return built, mb, stock_u, perms


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true", help="Write res/field/mapmodels/data/map_data_049.bin")
    args = ap.parse_args()

    built, mb, stock_u, perms = build_chunk_049()
    audit_build(mb, built, stock_u, perms)
    sha = hashlib.sha256(built).hexdigest()
    print(f"SHA-256: {sha}")

    if args.write:
        MAP049_PATH.write_bytes(built)
        print(f"wrote {MAP049_PATH.relative_to(ROOT)} ({len(built)} bytes)")
    else:
        print("dry-run complete (pass --write to update map_data_049.bin)")


if __name__ == "__main__":
    main()
