#!/usr/bin/env python3
"""Build the Black 2-style Cowboy Solaceon Town 3D map chunks:
  - res/field/mapmodels/data/map_data_072.bin  (chunk (17, 20): x=544..575, z=640..671)
  - res/field/mapmodels/data/map_data_073.bin  (chunk (18, 20): x=576..607, z=640..671)

Seeds cleanly from git `50482f890:res/field/maps/data/map_data_07{2,3}.bin` so every run
is 100% deterministic and idempotent.

HARD INVARIANTS:
  - Solaceon Ruins (x >= 590, i.e., lx >= 14 of chunk 073) is 100% untouched stock:
    every vertex, face, prop, permission, BDHC plate, warp, and ledge on x >= 590 matches
    BASE_REV = "50482f890" verbatim.
  - Uses ONLY the 17 custom Cowboy Frontier textures/materials (palette <name>_pl):
    cb_dust, cb_boardwalk, cb_clap_red, cb_clap_tan, cb_roof_red, cb_roof_gold,
    cb_roof_wood, cb_saloon_dr, cb_corral, cb_hay, cb_tower, cb_coach, cb_lantern,
    cb_loststone, cb_prairie, cb_sign_ranch, cb_sign_sal.
  - Both output files stay strictly <= 240_000 bytes and round-trip cleanly through
    mapdata.unpack + nsbmd.parse_bmd.
"""

from __future__ import annotations

import argparse
from collections import deque
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))
sys.path.insert(0, str(ROOT / "tools/canalave"))

import mapdata  # noqa: E402
import nsbmd  # noqa: E402
from build_canalave import MeshBuilder  # noqa: E402

BASE_REV = "50482f890"
MAX_MAP_FILE_BYTES = 240_000
STOCK_POS_SCALE = 0x40000

EVENTS_PATH = ROOT / "res/field/maps/solaceon_town/events.json"

CHUNKS = {
    "072": {"origin": (17, 20), "label": "Solaceon West (Ranch & Main St)"},
    "073": {"origin": (18, 20), "label": "Solaceon East (Saloon & Trail)"},
}

# Tile heights: world y = 16 + 16 * h (so ground y = 32.0 => h = 1.0)
G = 1.0
H_DUST = G + 0.15 / 16.0          # world y = 32.15
H_BOARDWALK = G + 0.25 / 16.0     # world y = 32.25
H_CURB_TOP = G + 0.65 / 16.0      # world y = 32.65 (crisp 3D timber curb edge)
H_PRAIRIE = G + 0.15 / 16.0       # world y = 32.15

TILE_WALKABLE = 0x0000
TILE_TALL_GRASS = 0x0002
TILE_BLOCKED = 0x8000
TILE_LEDGE_SOUTH = 0x803B
TILE_DOOR = 0x8069
TILE_CAVE = 0x006E

ALLOWED_CUSTOM_MATS = {
    "cb_dust", "cb_boardwalk", "cb_clap_red", "cb_clap_tan",
    "cb_roof_red", "cb_roof_gold", "cb_roof_wood", "cb_saloon_dr",
    "cb_corral", "cb_hay", "cb_tower", "cb_coach",
    "cb_lantern", "cb_loststone", "cb_prairie",
    "cb_sign_ranch", "cb_sign_sal",
}


# ---------------------------------------------------------------------------
# Materials (17 Cowboy Frontier textures)
# ---------------------------------------------------------------------------

def make_cowboy_materials() -> list[dict]:
    def lit(name: str, size: list[int]) -> dict:
        return {
            "name": name,
            "texture": name,
            "palette": f"{name}_pl",
            "size": size,
            "alpha": 31,
            "repeat": [True, True],
            "polygon_attr": {
                "lights": 1,
                "cull": "back",
                "fog": True,
                "alpha": 31,
                "polygon_id": 0,
            },
            "tex_param": {
                "repeat_s": True,
                "repeat_t": True,
                "color0_transparent": False,
            },
        }

    def emissive(name: str, size: list[int]) -> dict:
        return {
            "name": name,
            "texture": name,
            "palette": f"{name}_pl",
            "size": size,
            "alpha": 31,
            "repeat": [True, True],
            "polygon_attr": {
                "lights": 0,
                "cull": "none",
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
        lit("cb_dust", [32, 32]),
        lit("cb_boardwalk", [32, 32]),
        lit("cb_clap_red", [32, 32]),
        lit("cb_clap_tan", [32, 32]),
        lit("cb_roof_red", [32, 32]),
        lit("cb_roof_gold", [32, 32]),
        lit("cb_roof_wood", [32, 32]),
        lit("cb_saloon_dr", [32, 32]),
        lit("cb_corral", [32, 32]),
        lit("cb_hay", [32, 32]),
        lit("cb_tower", [32, 32]),
        lit("cb_coach", [32, 32]),
        emissive("cb_lantern", [32, 32]),
        lit("cb_loststone", [32, 32]),
        lit("cb_prairie", [32, 32]),
        lit("cb_sign_ranch", [64, 32]),
        lit("cb_sign_sal", [64, 32]),
    ]


# ---------------------------------------------------------------------------
# Geometry Helpers
# ---------------------------------------------------------------------------

def add_double_quad(
    mb: MeshBuilder,
    mat: str,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    p2: tuple[float, float, float],
    p3: tuple[float, float, float],
    uvs: list[tuple[float, float]],
    color: tuple[int, int, int] = (255, 255, 255),
) -> None:
    """Emit front and back faces for a double-sided card under a back-culled lit material."""
    mb.quad(mat, p0, p1, p2, p3, uvs, color)
    mb.quad(mat, p1, p0, p3, p2, [uvs[1], uvs[0], uvs[3], uvs[2]], color)


def add_ground_tile(
    mb: MeshBuilder,
    mat: str,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    y: float,
    uv_scale: float = 0.5,
) -> None:
    """Flat upward-facing ground overlay quad with rebased UVs."""
    u0, u1 = x0 * uv_scale, x1 * uv_scale
    v0, v1 = z0 * uv_scale, z1 * uv_scale
    du, dv = math.floor(min(u0, u1)), math.floor(min(v0, v1))
    uvs = [(u0 - du, v0 - dv), (u0 - du, v1 - dv), (u1 - du, v1 - dv), (u1 - du, v0 - dv)]
    mb.quad(mat, (x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0), uvs)


def add_ground_runs(
    mb: MeshBuilder,
    mat: str,
    tiles: set[tuple[int, int]],
    y: float,
    uv_scale: float = 0.5,
) -> None:
    """Merge horizontal runs of integer tiles into compact flat ground quads."""
    by_z: dict[int, list[int]] = {}
    for x, z in tiles:
        by_z.setdefault(z, []).append(x)
    for z, xs in sorted(by_z.items()):
        xs.sort()
        i = 0
        while i < len(xs):
            j = i
            while j + 1 < len(xs) and xs[j + 1] == xs[j] + 1:
                j += 1
            add_ground_tile(mb, mat, float(xs[i]), float(z), float(xs[j] + 1), float(z + 1), y, uv_scale)
            i = j + 1


def add_sloped_awning(
    mb: MeshBuilder,
    roof_mat: str,
    trim_mat: str,
    x0: float,
    x1: float,
    z_back: float,
    z_front: float,
    h_back: float,
    h_front: float,
    thick: float = 0.12,
) -> None:
    """Western storefront timber porch overhang (sloped top, fascia beam, underside)."""
    w = x1 - x0
    d = z_front - z_back
    u_w = round(w * 0.5, 3)
    u_d = round(d * 0.75, 3)
    # Sloped top shingle deck
    mb.quad(
        roof_mat,
        (x0, h_back, z_back), (x0, h_front, z_front),
        (x1, h_front, z_front), (x1, h_back, z_back),
        [(0.0, 0.0), (0.0, u_d), (u_w, u_d), (u_w, 0.0)],
    )
    # Front timber fascia board
    mb.box(trim_mat, x0 - 0.04, h_front - thick, z_front - 0.06, x1 + 0.04, h_front + 0.03, z_front + 0.05, uv_scale=0.5)
    # Side eave trims
    mb.quad(
        trim_mat,
        (x0, h_back - thick, z_back), (x0, h_front - thick, z_front),
        (x0, h_front, z_front), (x0, h_back, z_back),
        [(0.0, 0.25), (u_d, 0.25), (u_d, 0.0), (0.0, 0.0)],
    )
    mb.quad(
        trim_mat,
        (x1, h_front - thick, z_front), (x1, h_back - thick, z_back),
        (x1, h_back, z_back), (x1, h_front, z_front),
        [(0.0, 0.25), (u_d, 0.25), (u_d, 0.0), (0.0, 0.0)],
    )


def add_octagonal_prism(
    mb: MeshBuilder,
    mat: str,
    cx: float,
    cz: float,
    r: float,
    y0: float,
    y1: float,
    u_reps: float = 4.0,
    v_reps: float = 1.5,
    cap_top: bool = True,
    cap_bottom: bool = False,
) -> None:
    """8-sided cylinder prism (for cedar water tower barrel tank & mercantile barrels)."""
    ring = []
    for k in range(8):
        ang = math.pi / 8.0 + k * (math.pi / 4.0)
        ring.append((cx + r * math.cos(ang), cz + r * math.sin(ang)))
    for k in range(8):
        nk = (k + 1) % 8
        # CCW outward: bottom-right -> bottom-left -> top-left -> top-right? Let's verify normal:
        # In (x, y, z) where +x is right, +y is up, +z is south (toward viewer):
        # Going clockwise in XZ (increasing ang from +x toward +z):
        # a=(cos0, sin0), b=(cos45, sin45) -> b-a points (-, +z). Cross(b-a, +y) = (+z, 0, +x) -> OUTWARD!
        # Wait: (b - a) x (0, 1, 0) = (-(bz - az), 0, (bx - ax)).
        # If a=(1,0), b=(0.7,0.7): b-a=(-0.3, 0, 0.7). (b-a)x(0,1,0) = (-0.7, 0, -0.3) -> INWARD!
        # So reverse order: (b, y0) -> (a, y0) -> (a, y1) -> (b, y1) gives outward normal!
        ax, az = ring[k]
        bx, bz = ring[nk]
        u0 = k / 8.0 * u_reps
        u1 = (k + 1) / 8.0 * u_reps
        mb.quad(
            mat,
            (bx, y0, bz), (ax, y0, az), (ax, y1, az), (bx, y1, bz),
            [(u0, v_reps), (u1, v_reps), (u1, 0.0), (u0, 0.0)],
        )
    if cap_top:
        for k in range(8):
            nk = (k + 1) % 8
            ax, az = ring[k]
            bx, bz = ring[nk]
            # Upward normal (+Y): (a - c) x (b - c) with a=(1,0), b=(0.7,0.7) -> (0, 0 - 0.7, 0) = -Y!
            # So (c, b, a) gives +Y!
            mb.tri(mat, (cx, y1, cz), (bx, y1, bz), (ax, y1, az), [(0.5, 0.5), (1.0, 0.5), (0.85, 0.85)])
    if cap_bottom:
        for k in range(8):
            nk = (k + 1) % 8
            ax, az = ring[k]
            bx, bz = ring[nk]
            mb.tri(mat, (cx, y0, cz), (ax, y0, az), (bx, y0, bz), [(0.5, 0.5), (0.85, 0.85), (1.0, 0.5)])


def add_octagonal_cone(
    mb: MeshBuilder,
    mat: str,
    cx: float,
    cz: float,
    r: float,
    y0: float,
    y_apex: float,
) -> None:
    """8-sided conical shingle roof."""
    ring = []
    for k in range(8):
        ang = math.pi / 8.0 + k * (math.pi / 4.0)
        ring.append((cx + r * math.cos(ang), cz + r * math.sin(ang)))
    apex = (cx, y_apex, cz)
    for k in range(8):
        nk = (k + 1) % 8
        ax, az = ring[k]
        bx, bz = ring[nk]
        mb.tri(mat, (bx, y0, bz), (ax, y0, az), apex, [(0.0, 1.0), (1.0, 1.0), (0.5, 0.0)])


# ---------------------------------------------------------------------------
# Cowboy Frontier Architectural Prefabs
# ---------------------------------------------------------------------------

def add_frontier_archway(mb: MeshBuilder, z_tile: int) -> None:
    """North/South Timber Frontier Welcome Archway spanning x=556..563 at z=z_tile.
    Posts stand strictly on blocked tiles (556, z_tile) and (563, z_tile).
    Overhead timber beam sits at h = 3.55..4.55 so player walks cleanly underneath."""
    cz = z_tile + 0.5
    x_left, x_right = 556.5, 563.5
    beam_bot = G + 2.55   # h = 3.55 (2.55 tiles clear above ground!)
    beam_top = G + 2.85   # h = 3.85
    sign_top = G + 3.70   # h = 4.70
    cap_top = G + 4.00    # h = 5.00

    for px in (x_left, x_right):
        # Weathered stone & timber plinth base
        mb.box("cb_loststone", px - 0.36, G, cz - 0.36, px + 0.36, G + 0.42, cz + 0.36, uv_scale=0.5)
        # Heavy squared cedar post
        mb.box("cb_corral", px - 0.26, G + 0.42, cz - 0.26, px + 0.26, cap_top + 0.15, cz + 0.26, uv_scale=0.5)
        # Dark timber iron-collar bands
        mb.box("cb_roof_wood", px - 0.31, G + 1.35, cz - 0.31, px + 0.31, G + 1.55, cz + 0.31, uv_scale=0.5)
        mb.box("cb_roof_wood", px - 0.31, beam_bot - 0.22, cz - 0.31, px + 0.31, beam_bot, cz + 0.31, uv_scale=0.5)
        # Post pyramidal cap
        mb.box("cb_roof_wood", px - 0.36, cap_top + 0.15, cz - 0.36, px + 0.36, cap_top + 0.28, cz + 0.36, uv_scale=0.5)
        mb.pyramid("cb_roof_wood", px, cap_top + 0.28, cz, 0.30, 0.30, 0.32)

    # Diagonal cedar knee-braces (well overhead, y >= G + 2.05)
    mb.beam("cb_corral", (x_left + 0.22, beam_bot - 0.52, cz), (x_left + 1.05, beam_bot + 0.06, cz), 0.10)
    mb.beam("cb_corral", (x_right - 0.22, beam_bot - 0.52, cz), (x_right - 1.05, beam_bot + 0.06, cz), 0.10)

    # Heavy lower overhead timber cross-beam
    mb.box("cb_corral", x_left - 0.42, beam_bot, cz - 0.24, x_right + 0.42, beam_top, cz + 0.24, uv_scale=0.5)
    # Upper cornice beam & shingle cap
    mb.box("cb_corral", x_left - 0.35, sign_top, cz - 0.26, x_right + 0.35, sign_top + 0.18, cz + 0.26, uv_scale=0.5)
    mb.box("cb_roof_wood", x_left - 0.52, sign_top + 0.18, cz - 0.36, x_right + 0.52, cap_top, cz + 0.36, uv_scale=0.5)

    # Central backing timber panel + double-sided "SOLACEON RANCH" (cb_sign_ranch, 64x32) signboard
    sx0, sx1 = x_left + 0.85, x_right - 0.85
    sy0, sy1 = beam_top + 0.02, sign_top - 0.02
    mb.box("cb_corral", sx0 - 0.12, beam_top, cz - 0.14, sx1 + 0.12, sign_top, cz + 0.14, uv_scale=0.5)
    # South-facing sign face (greeted walking north!)
    mb.quad(
        "cb_sign_ranch",
        (sx0, sy0, cz + 0.17), (sx1, sy0, cz + 0.17),
        (sx1, sy1, cz + 0.17), (sx0, sy1, cz + 0.17),
        [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)],
    )
    # North-facing sign face (visible walking south!)
    mb.quad(
        "cb_sign_ranch",
        (sx1, sy0, cz - 0.17), (sx0, sy0, cz - 0.17),
        (sx0, sy1, cz - 0.17), (sx1, sy1, cz - 0.17),
        [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)],
    )

    # Warm hanging emissive oil lanterns suspended cleanly under the inner gate corners (h >= G + 2.15)
    for lx in (x_left + 0.65, x_right - 0.65):
        mb.box("cb_roof_wood", lx - 0.05, beam_bot - 0.18, cz - 0.05, lx + 0.05, beam_bot, cz + 0.05, uv_scale=1.0)
        mb.box("cb_lantern", lx - 0.13, beam_bot - 0.46, cz - 0.13, lx + 0.13, beam_bot - 0.18, cz + 0.13,
               uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 238, 178))


def add_ranch_windmill(mb: MeshBuilder, cx: float = 548.0, cz: float = 642.0) -> None:
    """Tall Spinning-Style Wooden Ranch Windmill on blocked NW ranch corner (x=547..548, z=641..642).
    4 tapered timber legs rising 5.8 tiles high + cross-bracing + angled 8-blade wooden sail wheel."""
    h_top = G + 5.80  # 5.8 tiles above ground!
    r_bot = 0.72
    r_top = 0.28
    corners_bot = [
        (cx - r_bot, G, cz - r_bot),
        (cx + r_bot, G, cz - r_bot),
        (cx + r_bot, G, cz + r_bot),
        (cx - r_bot, G, cz + r_bot),
    ]
    corners_top = [
        (cx - r_top, h_top, cz - r_top),
        (cx + r_top, h_top, cz - r_top),
        (cx + r_top, h_top, cz + r_top),
        (cx - r_top, h_top, cz + r_top),
    ]

    # 4 tapered timber legs
    for pb, pt in zip(corners_bot, corners_top):
        mb.beam("cb_corral", pb, pt, 0.10)

    # 3 tiers of horizontal girts + X-bracing
    def lerp(a: tuple[float, float, float], b: tuple[float, float, float], t: float) -> tuple[float, float, float]:
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)

    tiers = [0.22, 0.52, 0.80, 1.0]
    for ti, t in enumerate(tiers):
        ring = [lerp(corners_bot[k], corners_top[k], t) for k in range(4)]
        for k in range(4):
            mb.beam("cb_corral", ring[k], ring[(k + 1) % 4], 0.065)
        if ti > 0:
            prev = [lerp(corners_bot[k], corners_top[k], tiers[ti - 1]) for k in range(4)]
            for k in range(4):
                nk = (k + 1) % 4
                mb.beam("cb_corral", prev[k], ring[nk], 0.045)
                mb.beam("cb_corral", prev[nk], ring[k], 0.045)

    # Turret platform + shingle cupola cap
    mb.box("cb_boardwalk", cx - 0.44, h_top - 0.10, cz - 0.44, cx + 0.44, h_top + 0.08, cz + 0.44, uv_scale=0.5)
    mb.box("cb_clap_red", cx - 0.34, h_top + 0.08, cz - 0.34, cx + 0.34, h_top + 0.58, cz + 0.34, uv_scale=0.5)
    mb.pyramid("cb_roof_wood", cx, h_top + 0.58, cz, 0.44, 0.44, 0.48)

    # Horizontal drive axle extending south + rear crimson directional tail vane extending north
    hub_y = h_top + 0.34
    hub_z = cz + 0.56
    mb.beam("cb_roof_wood", (cx, hub_y, cz - 1.15), (cx, hub_y, hub_z + 0.10), 0.08)
    # Tail vane (red clapboard fin at rear)
    add_double_quad(
        mb, "cb_clap_red",
        (cx, hub_y - 0.28, cz - 1.25), (cx, hub_y - 0.18, cz - 0.55),
        (cx, hub_y + 0.35, cz - 0.55), (cx, hub_y + 0.48, cz - 1.25),
        [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)],
    )

    # Central timber hub + 8-blade wooden sail wheel facing south (slight upward tilt so camera reads silhouette!)
    mb.box("cb_roof_wood", cx - 0.18, hub_y - 0.18, hub_z - 0.12, cx + 0.18, hub_y + 0.18, hub_z + 0.14, uv_scale=1.0)
    wheel_r = 1.55
    for k in range(8):
        ang = k * (math.pi / 4.0) + math.pi / 16.0
        ca, sa = math.cos(ang), math.sin(ang)
        # Spoke beam
        tip_x = cx + wheel_r * ca
        tip_y = hub_y + wheel_r * sa
        tip_z = hub_z + 0.08 * sa  # gentle backward lean for 59-deg camera readability
        mb.beam("cb_corral", (cx, hub_y, hub_z), (tip_x, tip_y, tip_z), 0.045)
        # Angled wooden sail blade (tapered trapezoid along outer 75% of spoke)
        r_in, r_out = 0.36, wheel_r
        px_in, py_in = cx + r_in * ca, hub_y + r_in * sa
        px_out, py_out = cx + r_out * ca, hub_y + r_out * sa
        # Tangent perpendicular to spoke in XY plane, pitched slightly in Z for real windmill blade twist
        tx, ty = -sa, ca
        w_in, w_out = 0.14, 0.30
        dz_twist = 0.10
        p0 = (px_in, py_in, hub_z + 0.03)
        p1 = (px_out, py_out, tip_z + 0.03)
        p2 = (px_out + tx * w_out, py_out + ty * w_out, tip_z + dz_twist)
        p3 = (px_in + tx * w_in, py_in + ty * w_in, hub_z + dz_twist)
        add_double_quad(mb, "cb_clap_tan", p0, p1, p2, p3, [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)])


def add_daycare_western_facade(mb: MeshBuilder) -> None:
    """Red clapboard gable trim & timber porch overhang framing the stock Day-Care Barn
    (x=550..555, z=643..645), keeping door (553, 645) and windows completely clear."""
    # Red clapboard upper front fascia & Western gable cornice along the barn front
    mb.box("cb_clap_red", 549.95, G + 2.55, 645.42, 556.05, G + 3.20, 645.88, uv_scale=0.5)
    mb.box("cb_roof_wood", 549.82, G + 3.18, 645.35, 556.18, G + 3.42, 646.02, uv_scale=0.5)
    # Side red clapboard corner pilasters (strictly outside windows 551.3..555.7)
    mb.box("cb_clap_red", 549.98, G + 0.05, 645.32, 550.52, G + 2.58, 645.72, uv_scale=0.5)
    mb.box("cb_clap_red", 555.52, G + 0.05, 645.32, 556.02, G + 2.58, 645.72, uv_scale=0.5)
    # Timber wooden overhang awning above the front door & windows (h >= G + 2.15, door top is G + 2.01)
    add_sloped_awning(mb, "cb_roof_wood", "cb_corral", 550.00, 555.95, 645.55, 646.38, G + 2.55, G + 2.18)
    # Twin cedar porch support posts strictly on blocked corner tiles (550,645) and (555,645)
    for px in (550.22, 555.75):
        mb.box("cb_corral", px - 0.11, G, 645.76, px + 0.11, G + 2.22, 645.98, uv_scale=0.5)


def add_ranch_horse_stable(mb: MeshBuilder) -> None:
    """Open-front red-clapboard & cedar-shingle Cowboy Horse Stable on the west side of the
    Mustang Corral (x=545.6..548.35, z=650.85..654.15), replacing the stock green play-tent."""
    x0, x1 = 545.6, 548.35
    z0, z1 = 650.85, 654.15
    h_back = G + 2.30
    h_front = G + 1.82

    # Warm hay-strewn stall floor pad
    mb.box("cb_boardwalk", x0, G, z0, x1, G + 0.08, z1, uv_scale=0.5)
    mb.box("cb_hay", x0 + 0.35, G + 0.08, z0 + 0.30, x1 - 0.15, G + 0.18, z1 - 0.30, uv_scale=0.5)

    # Solid weathered red clapboard back wall (west) and north/south end walls
    mb.box("cb_clap_red", x0, G, z0, x0 + 0.32, h_back, z1, uv_scale=0.5)
    mb.box("cb_clap_red", x0, G, z0, x1 - 0.10, h_front, z0 + 0.26, uv_scale=0.5)
    mb.box("cb_clap_red", x0, G, z1 - 0.26, x1 - 0.10, h_front, z1, uv_scale=0.5)
    # Sloped gable side fills on north & south walls
    add_double_quad(
        mb, "cb_clap_red",
        (x0 + 0.30, h_front, z0 + 0.13), (x1 - 0.10, h_front, z0 + 0.13),
        (x0 + 0.30, h_back, z0 + 0.13), (x0 + 0.30, h_back, z0 + 0.13),
        [(0.0, 0.0), (1.0, 0.0), (0.0, 0.5), (0.0, 0.5)],
    )
    add_double_quad(
        mb, "cb_clap_red",
        (x0 + 0.30, h_front, z1 - 0.13), (x1 - 0.10, h_front, z1 - 0.13),
        (x0 + 0.30, h_back, z1 - 0.13), (x0 + 0.30, h_back, z1 - 0.13),
        [(0.0, 0.0), (1.0, 0.0), (0.0, 0.5), (0.0, 0.5)],
    )

    # Sturdy cedar timber stall posts along open east face + header beam + stall divider rail
    for pz in (z0 + 0.14, 0.5 * (z0 + z1), z1 - 0.14):
        mb.box("cb_corral", x1 - 0.22, G, pz - 0.12, x1 + 0.02, h_front + 0.08, pz + 0.12, uv_scale=0.5)
    mb.box("cb_corral", x1 - 0.24, h_front - 0.14, z0 - 0.05, x1 + 0.04, h_front + 0.12, z1 + 0.05, uv_scale=0.5)
    mid_z = 0.5 * (z0 + z1)
    mb.box("cb_corral", x0 + 0.32, G + 0.58, mid_z - 0.06, x1 - 0.22, G + 0.74, mid_z + 0.06, uv_scale=0.5)

    # Stacked golden hay bales & timber feed crib tucked inside the stall
    mb.box("cb_hay", x0 + 0.38, G + 0.18, z0 + 0.32, x0 + 1.25, G + 0.76, z0 + 1.18, uv_scale=0.7)
    mb.box("cb_hay", x0 + 0.44, G + 0.76, z0 + 0.38, x0 + 1.15, G + 1.22, z0 + 1.05, uv_scale=0.7)
    mb.box("cb_corral", x0 + 0.38, G + 0.18, z1 - 1.15, x0 + 1.05, G + 0.62, z1 - 0.35, uv_scale=0.5)
    mb.box("cb_hay", x0 + 0.44, G + 0.58, z1 - 1.08, x0 + 0.98, G + 0.74, z1 - 0.42, uv_scale=0.6)

    # Slanted cedar-shingle overhang roof pitching west->east over the open stall
    rx0, rx1 = x0 - 0.28, x1 + 0.42
    rz0, rz1 = z0 - 0.26, z1 + 0.26
    rh0, rh1 = h_back + 0.24, h_front + 0.06
    mb.quad(
        "cb_roof_wood",
        (rx0, rh0, rz1), (rx1, rh1, rz1), (rx1, rh1, rz0), (rx0, rh0, rz0),
        [(0.0, 2.2), (2.2, 2.2), (2.2, 0.0), (0.0, 0.0)],
    )
    mb.quad(
        "cb_corral",
        (rx0, rh0 - 0.16, rz1), (rx1, rh1 - 0.16, rz1), (rx1, rh1, rz1), (rx0, rh0, rz1),
        [(0.0, 0.2), (2.0, 0.2), (2.0, 0.0), (0.0, 0.0)],
    )
    mb.quad(
        "cb_corral",
        (rx1, rh1 - 0.16, rz0), (rx0, rh0 - 0.16, rz0), (rx0, rh0, rz0), (rx1, rh1, rz0),
        [(0.0, 0.2), (2.0, 0.2), (2.0, 0.0), (0.0, 0.0)],
    )
    mb.quad(
        "cb_corral",
        (rx1, rh1 - 0.16, rz1), (rx1, rh1 - 0.16, rz0), (rx1, rh1, rz0), (rx1, rh1, rz1),
        [(0.0, 0.2), (2.2, 0.2), (2.2, 0.0), (0.0, 0.0)],
    )


def add_ranch_well(mb: MeshBuilder) -> None:
    """Rustic stone-and-cedar ranch watering well & shingled wellhouse canopy in the NW ranch
    yard (x=546.8..548.5, z=643.1..644.7), replacing the stock blue-roofed shelter."""
    cx, cz = 547.65, 643.90
    mb.box("cb_loststone", cx - 0.72, G, cz - 0.66, cx + 0.72, G + 0.68, cz + 0.66, uv_scale=0.6)
    mb.quad(
        "puddle_lm7",
        (cx - 0.50, G + 0.70, cz + 0.44),
        (cx + 0.50, G + 0.70, cz + 0.44),
        (cx + 0.50, G + 0.70, cz - 0.44),
        (cx - 0.50, G + 0.70, cz - 0.44),
        [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)],
    )
    for sx in (-0.58, 0.58):
        mb.box("cb_corral", cx + sx - 0.09, G + 0.66, cz - 0.09, cx + sx + 0.09, G + 1.88, cz + 0.09, uv_scale=0.5)
    mb.box("cb_corral", cx - 0.60, G + 1.28, cz - 0.07, cx + 0.60, G + 1.44, cz + 0.07, uv_scale=0.5)
    mb.pyramid("cb_roof_wood", cx, G + 1.86, cz, 0.96, 0.88, 0.64)


def add_split_rail_run(
    mb: MeshBuilder,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    post_step: float = 1.0,
    gap_range: tuple[float, float] | None = None,
) -> None:
    """Chunky 3D Western split-rail cedar timber fence (two horizontal rails + square posts)."""
    if abs(z1 - z0) < 0.01:
        # East-West run
        xa, xb = min(x0, x1), max(x0, x1)
        mb.box("cb_corral", xa, G + 0.64, z0 - 0.08, xb, G + 0.80, z0 + 0.08, uv_scale=0.5)
        mb.box("cb_corral", xa, G + 0.26, z0 - 0.07, xb, G + 0.42, z0 + 0.07, uv_scale=0.5)
        steps = max(1, int(round((xb - xa) / post_step)))
        for i in range(steps + 1):
            px = xa + (xb - xa) * i / steps
            r = 0.12 if i in (0, steps) else 0.095
            ph = 0.94 if i in (0, steps) else 0.88
            mb.box("cb_corral", px - r, G, z0 - r, px + r, G + ph, z0 + r, uv_scale=0.5)
    else:
        # North-South run
        za, zb = min(z0, z1), max(z0, z1)
        segs = [(za, zb)]
        if gap_range is not None:
            g0, g1 = gap_range
            segs = [(za, g0), (g1, zb)]
        for s0, s1 in segs:
            if s1 - s0 < 0.15:
                continue
            mb.box("cb_corral", x0 - 0.08, G + 0.64, s0, x0 + 0.08, G + 0.80, s1, uv_scale=0.5)
            mb.box("cb_corral", x0 - 0.07, G + 0.26, s0, x0 + 0.07, G + 0.42, s1, uv_scale=0.5)
            steps = max(1, int(round((s1 - s0) / post_step)))
            for i in range(steps + 1):
                pz = s0 + (s1 - s0) * i / steps
                r = 0.12 if i in (0, steps) else 0.095
                ph = 0.94 if i in (0, steps) else 0.88
                mb.box("cb_corral", x0 - r, G, pz - r, x0 + r, G + ph, pz + r, uv_scale=0.5)


def add_mustang_corral(mb: MeshBuilder) -> None:
    """Mustang Corral (x=549..556, z=649..656): split-rail cedar fence, blue wooden watering
    trough at (550..551, 654), stacked hay bales at (553..554, 651), and subtle Lost Ones Ref #1
    weathered stone-and-cedar plaque on the corral fencepost at x=556, z=653..654."""
    # Perimeter split-rail cedar fence on blocked stock corral tiles
    add_split_rail_run(mb, 550.30, 651.50, 556.45, 651.50, post_step=1.0)  # North rail
    add_split_rail_run(mb, 550.30, 656.50, 556.45, 656.50, post_step=1.0)  # South rail
    add_split_rail_run(mb, 556.45, 651.50, 556.45, 656.50, post_step=1.0, gap_range=(653.10, 654.90))  # East rail
    add_split_rail_run(mb, 550.30, 649.15, 550.30, 651.50, post_step=1.0)  # NW ranch rail

    # Wooden Watering Trough at x=550..551, z=654 (blocked tiles (550,654) & (551,654))
    tx0, tx1 = 550.18, 551.82
    tz0, tz1 = 654.16, 654.84
    th = G + 0.56
    wt = 0.10
    # 4 cedar plank walls + dark bottom
    mb.box("cb_corral", tx0, G, tz0, tx1, th, tz0 + wt, uv_scale=0.75)  # North wall
    mb.box("cb_corral", tx0, G, tz1 - wt, tx1, th, tz1, uv_scale=0.75)  # South wall
    mb.box("cb_corral", tx0, G, tz0 + wt, tx0 + wt, th, tz1 - wt, uv_scale=0.75)  # West wall
    mb.box("cb_corral", tx1 - wt, G, tz0 + wt, tx1, th, tz1 - wt, uv_scale=0.75)  # East wall
    # Shimmering blue water surface inside trough (uses existing stock 072 material 'puddle_lm7')
    mb.quad(
        "puddle_lm7",
        (tx0 + wt, th - 0.10, tz0 + wt), (tx0 + wt, th - 0.10, tz1 - wt),
        (tx1 - wt, th - 0.10, tz1 - wt), (tx1 - wt, th - 0.10, tz0 + wt),
        [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)],
    )

    # Stacked Golden Twine-Tied Hay Bales at x=553..554, z=651 (already blocked!)
    # Two lower bales side by side + one stacked upper bale on top
    mb.box("cb_hay", 553.06, G, 651.12, 553.98, G + 0.58, 651.86, uv_scale=0.9)
    mb.box("cb_hay", 554.02, G, 651.15, 554.94, G + 0.58, 651.88, uv_scale=0.9)
    mb.box("cb_hay", 553.48, G + 0.58, 651.16, 554.52, G + 1.12, 651.84, uv_scale=0.9)

    # Lost Ones Ref #1 (Subtle!): Single weathered stone-and-cedar plaque mounted cleanly on the
    # corral fencepost at x=556, z=653..654 (matches Arc2WallPonyta & Arc2WallElias coordinates!)
    px0, px1 = 556.16, 556.78
    pz0, pz1 = 653.15, 654.85
    # Low weathered stone plinth + sturdy flanking cedar posts
    mb.box("cb_loststone", px0, G, pz0, px1, G + 0.42, pz1, uv_scale=0.5)
    mb.box("cb_corral", px0 + 0.02, G, pz0 - 0.08, px0 + 0.24, G + 1.32, pz0 + 0.14, uv_scale=0.5)
    mb.box("cb_corral", px0 + 0.02, G, pz1 - 0.14, px0 + 0.24, G + 1.32, pz1 + 0.08, uv_scale=0.5)
    # Carved stone memorial tablet inset neatly between posts
    mb.box("cb_loststone", px0 + 0.10, G + 0.42, pz0 + 0.10, px1 - 0.04, G + 1.24, pz1 - 0.10, uv_rect=(0.0, 0.0, 1.0, 1.0))
    # Subtle pitched cedar weather-cap over the plaque
    mb.box("cb_roof_wood", px0 - 0.06, G + 1.26, pz0 - 0.12, px1 + 0.08, G + 1.40, pz1 + 0.12, uv_scale=0.5)


def add_western_storefront_pokecenter(mb: MeshBuilder) -> None:
    """Saloon PokeCenter (x=564..568, z=653..656, door 566,656): red false-front cornice +
    covered timber porch overhang + hitching rail (door & boardwalk z=657 completely clear)."""
    # False-front stepped Western parapet rising cleanly above stock PokeCenter front (z=655.65..656.25)
    mb.box("cb_clap_tan", 563.95, G + 3.25, 655.70, 569.05, G + 4.25, 656.28, uv_scale=0.45)
    # Raised central saloon pediment
    mb.box("cb_clap_tan", 565.10, G + 4.25, 655.70, 567.90, G + 4.82, 656.28, uv_scale=0.45)
    # Bold crimson Western cornice crown moldings
    mb.box("cb_roof_red", 563.82, G + 4.22, 655.60, 565.15, G + 4.46, 656.42, uv_scale=0.5)
    mb.box("cb_roof_red", 567.85, G + 4.22, 655.60, 569.18, G + 4.46, 656.42, uv_scale=0.5)
    mb.box("cb_roof_red", 564.96, G + 4.80, 655.58, 568.04, G + 5.06, 656.46, uv_scale=0.5)

    # Covered crimson timber porch awning (cleanly above door top G + 1.91)
    add_sloped_awning(mb, "cb_roof_red", "cb_corral", 563.92, 569.08, 656.10, 657.08, G + 2.58, G + 2.15)
    # Outer cedar porch posts strictly inside blocked corner tiles (564,656) & (568,656)
    for px in (564.16, 568.84):
        mb.box("cb_corral", px - 0.11, G, 656.72, px + 0.11, G + 2.20, 656.94, uv_scale=0.5)

    # Western timber hitching rails flanking the porch (strictly on blocked tiles (564,656) & (568,656))
    for rx0, rx1 in ((564.08, 565.18), (567.82, 568.92)):
        mb.box("cb_corral", rx0, G + 0.62, 656.76, rx1, G + 0.76, 656.90, uv_scale=0.5)
        mb.box("cb_corral", rx0 + 0.06, G, 656.75, rx0 + 0.22, G + 0.80, 656.91, uv_scale=0.5)
        mb.box("cb_corral", rx1 - 0.22, G, 656.75, rx1 - 0.06, G + 0.80, 656.91, uv_scale=0.5)


def add_western_storefront_gazette(mb: MeshBuilder) -> None:
    """Sheriff / Pokemon News Press Gazette (x=570..575, z=653..656, door 571,656):
    gold-trimmed false-front cornice + covered timber porch awning."""
    # Gold-trimmed Western false-front parapet framing stock t4_h01 (x=569.8..574.3)
    mb.box("cb_clap_tan", 569.85, G + 3.45, 655.90, 574.35, G + 4.70, 656.45, uv_scale=0.45)
    mb.box("cb_clap_tan", 570.85, G + 4.70, 655.90, 573.35, G + 5.25, 656.45, uv_scale=0.45)
    # Gold cornice crown trim
    mb.box("cb_roof_gold", 569.72, G + 4.68, 655.80, 570.92, G + 4.92, 656.60, uv_scale=0.5)
    mb.box("cb_roof_gold", 573.28, G + 4.68, 655.80, 574.48, G + 4.92, 656.60, uv_scale=0.5)
    mb.box("cb_roof_gold", 570.72, G + 5.22, 655.78, 573.48, G + 5.48, 656.62, uv_scale=0.5)

    # Gold-shingled porch awning (cleanly above door top G + 2.02)
    add_sloped_awning(mb, "cb_roof_gold", "cb_corral", 569.82, 574.38, 656.15, 657.10, G + 2.65, G + 2.22)
    # Corner cedar porch posts on blocked tiles (570,656) & (573,656)
    for px in (570.08, 573.92):
        mb.box("cb_corral", px - 0.11, G, 656.76, px + 0.11, G + 2.26, 656.98, uv_scale=0.5)


def add_western_storefront_mart(mb: MeshBuilder) -> None:
    """General Store Poke Mart (x=570..575, z=663..665, door 571,665):
    timber mercantile false-front, porch awning & chunky supply barrels."""
    # Mercantile false-front parapet framing stock fs (x=570.0..574.1, z=663.2..665.8)
    mb.box("cb_clap_tan", 569.96, G + 2.95, 665.10, 574.08, G + 3.85, 665.62, uv_scale=0.45)
    mb.box("cb_roof_wood", 569.84, G + 3.82, 665.00, 574.20, G + 4.08, 665.76, uv_scale=0.5)

    # Timber mercantile porch awning (above door top G + 1.94)
    add_sloped_awning(mb, "cb_roof_wood", "cb_corral", 569.92, 574.16, 665.35, 666.28, G + 2.48, G + 2.08)
    for px in (570.12, 573.88):
        mb.box("cb_corral", px - 0.10, G, 665.76, px + 0.10, G + 2.12, 665.96, uv_scale=0.5)

    # Mercantile wooden supply barrels on blocked front tiles (570,665) and (573,665)
    for bx, bz, br, bh in (
        (570.48, 665.68, 0.24, 0.62),
        (572.92, 665.66, 0.25, 0.66),
        (573.50, 665.68, 0.23, 0.56),
    ):
        add_octagonal_prism(mb, "cb_tower", bx, bz, br, G, G + bh, u_reps=2.0, v_reps=1.0, cap_top=True)


def add_western_storefront_saloon(mb: MeshBuilder) -> None:
    """Moomoo Milk Saloon (East House, chunk 073, stock prop x=579.7..584.5, z=653.9..657.0, door 581,656):
    bold 2-story red cedar false-front facade, overhanging 'MOOMOO SALOON' signboard (cb_sign_sal),
    swinging saloon door trim (cb_saloon_dr), and covered wooden porch awning."""
    # Bold 2-story crimson clapboard false-front facade wall
    mb.box("cb_clap_red", 579.80, G + 3.35, 655.90, 584.35, G + 5.05, 656.52, uv_scale=0.45)
    # Raised classic Western saloon central crown
    mb.box("cb_clap_red", 580.65, G + 5.05, 655.90, 583.50, G + 5.65, 656.52, uv_scale=0.45)
    # Chunky cedar shingle cornice trims
    mb.box("cb_roof_wood", 579.66, G + 5.02, 655.78, 580.72, G + 5.26, 656.68, uv_scale=0.5)
    mb.box("cb_roof_wood", 583.43, G + 5.02, 655.78, 584.49, G + 5.26, 656.68, uv_scale=0.5)
    mb.box("cb_roof_wood", 580.52, G + 5.62, 655.76, 583.63, G + 5.88, 656.72, uv_scale=0.5)

    # Overhanging "MOOMOO SALOON" signboard (cb_sign_sal, 64x32) mounted across upper porch fascia!
    mb.box("cb_corral", 580.18, G + 2.86, 656.52, 583.92, G + 3.82, 656.76, uv_scale=0.5)
    mb.quad(
        "cb_sign_sal",
        (580.26, G + 2.92, 656.79), (583.84, G + 2.92, 656.79),
        (583.84, G + 3.76, 656.79), (580.26, G + 3.76, 656.79),
        [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)],
    )

    # Covered wooden saloon porch awning (above door top G + 2.02)
    add_sloped_awning(mb, "cb_roof_wood", "cb_corral", 579.76, 584.38, 656.18, 657.16, G + 2.78, G + 2.28)
    # Heavy cedar porch columns on blocked tiles (580,656) & (583,656)
    for px in (580.06, 583.90):
        mb.box("cb_corral", px - 0.12, G, 656.78, px + 0.12, G + 2.32, 657.00, uv_scale=0.5)

    # Swinging saloon door trim (cb_saloon_dr) framing BOTH sides of doorway (581,656) without blocking warp!
    # Door opening is x=580.86..582.11, z=656.12; place angled open batwing saloon leaves at x=580.55..580.94 & 582.06..582.45
    mb.box("cb_saloon_dr", 580.54, G + 0.24, 656.34, 580.92, G + 1.56, 656.46, uv_rect=(0.0, 0.0, 0.5, 1.0))
    mb.box("cb_saloon_dr", 582.08, G + 0.24, 656.34, 582.46, G + 1.56, 656.46, uv_rect=(0.5, 0.0, 1.0, 1.0))
    # Saloon transom beam above door
    mb.box("cb_corral", 580.50, G + 1.98, 656.28, 582.50, G + 2.18, 656.50, uv_scale=0.5)

    # Saloon glowing porch lantern hanging neatly under west porch eave
    mb.box("cb_lantern", 580.32, G + 1.92, 656.82, 580.56, G + 2.20, 657.06,
           uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 232, 168))


def add_water_tower(mb: MeshBuilder, cx: float = 573.5, cz: float = 648.5) -> None:
    """Towering Wooden Water Tower at x=572..574, z=647..649 (all footprint tiles blocked):
    4 timber stilt legs with X-bracing, iron-hooped cedar barrel tank (h = 3.2..5.5 above ground),
    and conical shingle roof (peak h = 6.7 above ground)."""
    deck_y = G + 3.20     # 3.2 tiles above ground
    tank_top = G + 5.50   # 5.5 tiles above ground
    roof_peak = G + 6.70  # 6.7 tiles above ground
    r_bot = 1.12
    r_top = 0.88

    cb = [
        (cx - r_bot, G, cz - r_bot),
        (cx + r_bot, G, cz - r_bot),
        (cx + r_bot, G, cz + r_bot),
        (cx - r_bot, G, cz + r_bot),
    ]
    ct = [
        (cx - r_top, deck_y, cz - r_top),
        (cx + r_top, deck_y, cz - r_top),
        (cx + r_top, deck_y, cz + r_top),
        (cx - r_top, deck_y, cz + r_top),
    ]
    # Stone footing pads & 4 tapered stilt legs
    for pb, pt in zip(cb, ct):
        mb.box("cb_loststone", pb[0] - 0.22, G, pb[2] - 0.22, pb[0] + 0.22, G + 0.28, pb[2] + 0.22, uv_scale=0.5)
        mb.beam("cb_corral", pb, pt, 0.13)

    def lerp(a, b, t):
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)

    # 2 tiers of horizontal cross-beams + full X-bracing on all 4 sides
    mid = [lerp(cb[k], ct[k], 0.50) for k in range(4)]
    low = [lerp(cb[k], ct[k], 0.12) for k in range(4)]
    for k in range(4):
        nk = (k + 1) % 4
        mb.beam("cb_corral", mid[k], mid[nk], 0.085)
        mb.beam("cb_corral", ct[k], ct[nk], 0.095)
        mb.beam("cb_corral", low[k], mid[nk], 0.06)
        mb.beam("cb_corral", low[nk], mid[k], 0.06)
        mb.beam("cb_corral", mid[k], ct[nk], 0.06)
        mb.beam("cb_corral", mid[nk], ct[k], 0.06)

    # Heavy timber deck platform
    mb.box("cb_boardwalk", cx - 1.24, deck_y - 0.12, cz - 1.24, cx + 1.24, deck_y + 0.10, cz + 1.24, uv_scale=0.5)
    # Central vertical water standpipe down to ground
    mb.box("cb_roof_wood", cx - 0.18, G, cz - 0.18, cx + 0.18, deck_y, cz + 0.18, uv_scale=0.5)
    # Iron-hooped cedar barrel tank (8-sided prism, cb_tower)
    add_octagonal_prism(mb, "cb_tower", cx, cz, 1.15, deck_y + 0.06, tank_top, u_reps=4.0, v_reps=2.0, cap_top=True)
    # Overhanging wooden water spout chute facing west toward Main Street
    mb.beam("cb_corral", (cx - 0.95, deck_y + 0.70, cz + 0.10), (cx - 1.55, deck_y + 0.25, cz + 0.10), 0.10)
    # Conical shingle roof (cb_roof_wood, peak h = 6.7 above ground) + finial
    add_octagonal_cone(mb, "cb_roof_wood", cx, cz, 1.38, tank_top - 0.04, roof_peak)
    mb.box("cb_corral", cx - 0.07, roof_peak - 0.05, cz - 0.07, cx + 0.07, roof_peak + 0.30, cz + 0.07, uv_scale=1.0)


def add_stagecoach(mb: MeshBuilder) -> None:
    """Parked Red & Gold Western Stagecoach at x=584..586, z=652..653 (strictly x < 587.1,
    well west of Ruins x >= 590!): crimson brass-trimmed cabin (cb_coach), gold trim roof,
    4 spoked wooden wheels, driver's boot, and warm coach lantern."""
    # Centered on blocked tiles (585..586, 652..653), with shafts extending gently to x=584.95
    x0, x1 = 585.08, 586.88
    z0, z1 = 652.28, 653.72
    cx = 0.5 * (x0 + x1)
    cz = 0.5 * (z0 + z1)

    # Undercarriage timber frame & twin axles
    mb.box("cb_corral", x0 - 0.08, G + 0.36, z0 + 0.10, x1 + 0.06, G + 0.50, z1 - 0.10, uv_scale=0.5)
    # Front hitching tongue pointing west along x=584.95..585.15
    mb.box("cb_corral", 584.92, G + 0.38, cz - 0.08, x0, G + 0.48, cz + 0.08, uv_scale=0.5)

    # 4 Wooden Wagon Wheels (chunky octagonal rims + cross-spokes)
    wheels = [
        (585.26, 652.20, 0.34),  # NW front
        (585.26, 653.80, 0.34),  # SW front
        (586.64, 652.20, 0.42),  # NE rear (larger!)
        (586.64, 653.80, 0.42),  # SE rear
    ]
    for wx, wz, wr in wheels:
        wy = G + wr
        # 8-sided rim ring facing +/- Z
        mb.box("cb_corral", wx - wr, wy - wr * 0.30, wz - 0.07, wx + wr, wy + wr * 0.30, wz + 0.07, uv_scale=1.0)
        mb.box("cb_corral", wx - wr * 0.30, wy - wr, wz - 0.07, wx + wr * 0.30, wy + wr, wz + 0.07, uv_scale=1.0)
        # Diagonal spokes
        d = wr * 0.68
        mb.beam("cb_corral", (wx - d, wy - d, wz), (wx + d, wy + d, wz), 0.045)
        mb.beam("cb_corral", (wx - d, wy + d, wz), (wx + d, wy - d, wz), 0.045)
        # Brass axle hub cap
        mb.box("cb_roof_gold", wx - 0.10, wy - 0.10, wz - 0.10, wx + 0.10, wy + 0.10, wz + 0.10, uv_scale=1.0)

    # Crimson & brass-trimmed Concord stagecoach cabin (cb_coach)
    mb.box("cb_coach", x0 + 0.18, G + 0.48, z0 + 0.06, x1 - 0.14, G + 1.64, z1 - 0.06, uv_rect=(0.0, 0.0, 1.0, 1.0))
    # Front driver's boot box (west end) & rear luggage trunk (east end)
    mb.box("cb_corral", x0 - 0.04, G + 0.50, z0 + 0.16, x0 + 0.22, G + 1.18, z1 - 0.16, uv_scale=0.5)
    mb.box("cb_corral", x1 - 0.16, G + 0.54, z0 + 0.18, x1 + 0.10, G + 1.15, z1 - 0.18, uv_scale=0.5)
    # Gold-trimmed cambered coach roof + luggage rail
    mb.box("cb_roof_gold", x0 + 0.10, G + 1.62, z0, x1 - 0.06, G + 1.80, z1, uv_scale=0.5)
    mb.box("cb_roof_gold", x0 + 0.26, G + 1.80, z0 + 0.12, x1 - 0.22, G + 1.94, z1 - 0.12, uv_scale=0.5)
    # Warm glowing brass coach lantern on front-south corner
    mb.box("cb_lantern", x0 + 0.02, G + 1.18, z1 - 0.10, x0 + 0.20, G + 1.44, z1 + 0.08,
           uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 236, 175))


def add_oil_lantern_post(mb: MeshBuilder, tx: int, tz: int) -> None:
    """Tall Western Frontier iron/wood street lantern post with emissive cb_lantern glow."""
    cx, cz = tx + 0.5, tz + 0.5
    # Stone/cedar base plinth
    mb.box("cb_loststone", cx - 0.20, G, cz - 0.20, cx + 0.20, G + 0.30, cz + 0.20, uv_scale=0.5)
    # Tall timber-and-iron lamp post
    post_top = G + 2.38
    mb.box("cb_roof_wood", cx - 0.08, G + 0.30, cz - 0.08, cx + 0.08, post_top, cz + 0.08, uv_scale=0.5)
    # Collar & cross-bar
    mb.box("cb_corral", cx - 0.18, post_top - 0.35, cz - 0.06, cx + 0.18, post_top - 0.25, cz + 0.06, uv_scale=1.0)
    # Emissive glowing oil lantern housing (cb_lantern: lights=0, cull=none, fog=False!)
    l0 = post_top - 0.02
    l1 = l0 + 0.44
    mb.box("cb_lantern", cx - 0.18, l0, cz - 0.18, cx + 0.18, l1, cz + 0.18,
           uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 240, 180))
    # Peaked dark iron cap + finial
    mb.box("cb_roof_wood", cx - 0.25, l1, cz - 0.25, cx + 0.25, l1 + 0.08, cz + 0.25, uv_scale=1.0)
    mb.pyramid("cb_roof_wood", cx, l1 + 0.08, cz, 0.22, 0.22, 0.24)


def add_vigil_stone(mb: MeshBuilder, tx: int = 564, tz: int = 665) -> None:
    """Lost Ones Ref #2 (Subtle!): One quiet weathered vigil stone (cb_loststone) topped with
    a small warm lantern (cb_lantern) at (564, 665), beside the south boardwalk & cedar grove."""
    cx, cz = tx + 0.5, tz + 0.5
    # Stepped weathered stone base & carved stele
    mb.box("cb_loststone", cx - 0.36, G, cz - 0.32, cx + 0.36, G + 0.26, cz + 0.32, uv_scale=0.5)
    mb.box("cb_loststone", cx - 0.26, G + 0.26, cz - 0.22, cx + 0.26, G + 1.12, cz + 0.22, uv_rect=(0.0, 0.0, 1.0, 1.0))
    # Stone cap shelf
    mb.box("cb_loststone", cx - 0.32, G + 1.12, cz - 0.28, cx + 0.32, G + 1.22, cz + 0.28, uv_scale=0.5)
    # Small warm glowing vigil lantern perched atop the stone
    mb.box("cb_lantern", cx - 0.15, G + 1.22, cz - 0.15, cx + 0.15, G + 1.56, cz + 0.15,
           uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 232, 165))
    # Small cedar rooflet over the vigil flame
    mb.pyramid("cb_roof_wood", cx, G + 1.56, cz, 0.24, 0.24, 0.24)


def add_prairie_tall_grass(mb: MeshBuilder, tiles: set[tuple[int, int]]) -> None:
    """Crisp cb_prairie ground overlay + crossed 3D prairie grass tuft quads on walkable tall-grass tiles."""
    add_ground_runs(mb, "cb_prairie", tiles, H_PRAIRIE, uv_scale=1.0)
    # Crossed diagonal 3D grass blades per tile (double-sided via front+back lit quads)
    for tx, tz in sorted(tiles):
        cx, cz = tx + 0.5, tz + 0.5
        r = 0.36
        h0 = H_PRAIRIE
        h1 = G + 0.52
        uvs = [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
        # Blade 1 (SW -> NE)
        add_double_quad(mb, "cb_prairie", (cx - r, h0, cz + r), (cx + r, h0, cz - r),
                        (cx + r, h1, cz - r), (cx - r, h1, cz + r), uvs)
        # Blade 2 (NW -> SE)
        add_double_quad(mb, "cb_prairie", (cx - r, h0, cz - r), (cx + r, h0, cz + r),
                        (cx + r, h1, cz + r), (cx - r, h1, cz - r), uvs)


def add_boardwalk_strip(
    mb: MeshBuilder,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    curb_sides: str = "",
) -> None:
    """Raised cedar timber boardwalk deck at world y = 32.25 (H_BOARDWALK) with crisp 3D timber
    curb edges along the requested sides ('w', 'e', 'n', 's')."""
    add_ground_tile(mb, "cb_boardwalk", x0, z0, x1, z1, H_BOARDWALK, uv_scale=0.5)
    cw = 0.11
    if "w" in curb_sides:
        mb.box("cb_corral", x0 - 0.04, G, z0, x0 + cw, H_CURB_TOP, z1, uv_scale=0.5)
    if "e" in curb_sides:
        mb.box("cb_corral", x1 - cw, G, z0, x1 + 0.04, H_CURB_TOP, z1, uv_scale=0.5)
    if "s" in curb_sides:
        mb.box("cb_corral", x0, G, z1 - cw, x1, H_CURB_TOP, z1 + 0.04, uv_scale=0.5)
    if "n" in curb_sides:
        mb.box("cb_corral", x0, G, z0 - 0.04, x1, H_CURB_TOP, z0 + cw, uv_scale=0.5)


# ---------------------------------------------------------------------------
# Stock Mesh Filtering (strictly west of x = 590!)
# ---------------------------------------------------------------------------

def filter_stock_mesh_072(stock_mesh: dict) -> dict:
    """Clean out ONLY:
      1. The 5-board stone memorial wall ('sol_wall', 'sol_stone') from 50482f890
         (replaced by our Mustang Corral fence + single cb_loststone plaque).
      2. Stock white picket fence quads ('imped_lm50') around the Mustang Corral
         (x in 550..557, z in 649.5..657.0) so our split-rail cedar corral doesn't clip.
      3. The 2 stock trees ('tree2_01_lm5') inside the Water Tower footprint
         (x in 571.5..574.5, z in 645.8..650.0) so foliage never clips the cedar tank.
    """
    new_mats = [m for m in stock_mesh["materials"] if m["name"] not in ("sol_wall", "sol_stone")]
    new_meshes = []
    for me in stock_mesh["meshes"]:
        mat = me["material"]
        if mat in ("sol_wall", "sol_stone"):
            continue
        if mat in ("imped_lm50", "tree2_01_lm5"):
            pos = me["positions"]
            kept_quads = []
            for q in me["quads"]:
                pts = [pos[i] for i in q]
                cx = sum(p[0] for p in pts) / 4.0
                cz = sum(p[2] for p in pts) / 4.0
                if mat == "imped_lm50" and (550.0 <= cx <= 557.0 and 649.5 <= cz <= 657.0):
                    continue
                if mat == "tree2_01_lm5" and (571.5 <= cx <= 574.5 and 645.8 <= cz <= 650.0):
                    continue
                kept_quads.append(q)
            me2 = dict(me)
            me2["quads"] = kept_quads
            if me2["tris"] or me2["quads"]:
                new_meshes.append(me2)
        else:
            new_meshes.append(me)
    out = dict(stock_mesh)
    out["materials"] = new_mats
    out["meshes"] = new_meshes
    return out


def filter_stock_mesh_073(stock_mesh: dict) -> dict:
    """Clean out ONLY the single stock tree ('tree2_01_lm4') at bin=(586, 652)
    (x=[585.75..588.25], z=[651.88..653.94]) that overlaps the Parked Stagecoach.
    NEVER touches ANY face with any vertex at x >= 589.0 (Ruins x >= 590 100% untouched!)."""
    new_meshes = []
    for me in stock_mesh["meshes"]:
        if me["material"] == "tree2_01_lm4":
            pos = me["positions"]
            kept_quads = []
            for q in me["quads"]:
                pts = [pos[i] for i in q]
                max_x = max(p[0] for p in pts)
                cx = sum(p[0] for p in pts) / 4.0
                cz = sum(p[2] for p in pts) / 4.0
                # Strictly < 589.0 guard!
                if max_x < 589.0 and (585.5 <= cx <= 588.5 and 651.8 <= cz <= 654.0):
                    continue
                kept_quads.append(q)
            me2 = dict(me)
            me2["quads"] = kept_quads
            new_meshes.append(me2)
        else:
            new_meshes.append(me)
    out = dict(stock_mesh)
    out["meshes"] = new_meshes
    return out


# ---------------------------------------------------------------------------
# Permissions & Geometry Population per Chunk
# ---------------------------------------------------------------------------

def populate_072(mb: MeshBuilder, perms: list[list[int]]) -> None:
    """Chunk (17, 20): x=544..575, z=640..671."""
    ox, oz = 17 * 32, 20 * 32

    def get_p(x: int, z: int) -> int:
        return perms[z - oz][x - ox]

    def set_p(x: int, z: int, val: int) -> None:
        assert 544 <= x <= 575 and 640 <= z <= 671, f"072 OOB: ({x},{z})"
        perms[z - oz][x - ox] = val

    # -- Permission updates (strictly west of x=590) --
    # 1. North & South Archway east posts at (563, 641) and (563, 669)
    #    ((556, 641) and (556, 669) are already 0x8000; x=557..562 stay 100% walkable!)
    set_p(563, 641, TILE_BLOCKED)
    set_p(563, 669, TILE_BLOCKED)

    # 2. Ranch Windmill corner footprint (547..548, 641..642)
    for x in (547, 548):
        for z in (641, 642):
            set_p(x, z, TILE_BLOCKED)

    # 3. Corral Watering Trough footprint (550..551, 654)
    set_p(550, 654, TILE_BLOCKED)
    set_p(551, 654, TILE_BLOCKED)

    # 4. Water Tower footprint (572..574, 647..649) + convert ledge (574, 646) to blocked
    #    so player jumps cleanly off (575, 646) onto walkable (575, 647) with zero ledge-into-wall bug!
    for x in (572, 573, 574):
        for z in (647, 648, 649):
            set_p(x, z, TILE_BLOCKED)
    set_p(574, 646, TILE_BLOCKED)

    # 5. Oil Street Lantern posts in 072: (556,646), (556,660), (563,648), (563,659)
    for lx, lz in ((556, 646), (556, 660), (563, 648), (563, 659)):
        set_p(lx, lz, TILE_BLOCKED)

    # 6. Lost Ones Ref #2 Vigil Stone at (564, 665)
    set_p(564, 665, TILE_BLOCKED)

    # 7. SW Ranch Meadow Tall Grass (x=550..554, z=657..660; only walkable tiles, leaving stock fence x=550 blocked!)
    sw_grass: set[tuple[int, int]] = set()
    for z in range(657, 661):
        for x in range(550, 555):
            if get_p(x, z) == TILE_WALKABLE:
                set_p(x, z, TILE_TALL_GRASS)
                sw_grass.add((x, z))

    # -- 3D Geometry --
    # 1. Wide Dusty Main Street (x=557..562, z=640..671) & East Cross-Street (x=562..575, z=657..660 walkable)
    dust_tiles: set[tuple[int, int]] = set()
    for z in range(640, 672):
        for x in range(557, 563):
            dust_tiles.add((x, z))
    for z in range(657, 661):
        for x in range(563, 576):
            if get_p(x, z) == TILE_WALKABLE:
                dust_tiles.add((x, z))
    # Also dust connector on z=661 across x=572..575 leading east into chunk 073
    for x in range(572, 576):
        if get_p(x, 661) == TILE_WALKABLE:
            dust_tiles.add((x, 661))
    add_ground_runs(mb, "cb_dust", dust_tiles, H_DUST, uv_scale=0.5)

    # 2. Raised Cedar Timber Boardwalks (world y = 32.25, walkable!) with crisp 3D timber curb edges
    #    - West boardwalk curb along x=556 (z=642..669)
    add_boardwalk_strip(mb, 556.06, 642.0, 557.00, 669.0, curb_sides="e")
    #    - East Main Street boardwalk along x=563 (z=643..668)
    add_boardwalk_strip(mb, 563.00, 643.0, 564.00, 668.0, curb_sides="w")
    #    - Storefront boardwalk apron in front of PokeCenter & Gazette (z=657, x=564..574 — stops cleanly at stock trees x=574)
    add_boardwalk_strip(mb, 564.00, 656.86, 574.00, 658.00, curb_sides="s")
    #    - Storefront boardwalk apron in front of Poke Mart (z=666, x=570..574 — stops cleanly at stock trees x=574)
    add_boardwalk_strip(mb, 569.90, 665.86, 574.00, 667.00, curb_sides="s")

    # 3. North & South Timber Frontier Welcome Archways (z=641 and z=669, spanning x=556..563)
    add_frontier_archway(mb, 641)
    add_frontier_archway(mb, 669)

    # 4. West Ranch, Open Horse Stable, Rustic Well & Mustang Corral
    add_ranch_windmill(mb, cx=548.0, cz=642.0)
    add_ranch_horse_stable(mb)
    add_ranch_well(mb)
    add_daycare_western_facade(mb)
    add_mustang_corral(mb)

    # 5. East Frontier Storefronts & Water Tower (072 side)
    add_western_storefront_pokecenter(mb)
    add_western_storefront_gazette(mb)
    add_western_storefront_mart(mb)
    add_water_tower(mb, cx=573.5, cz=648.5)

    # 6. Oil Street Lanterns (072 side)
    for lx, lz in ((556, 646), (556, 660), (563, 648), (563, 659)):
        add_oil_lantern_post(mb, lx, lz)

    # 7. Lost Ones Ref #2: Weathered Vigil Stone + Small Lantern at (564, 665)
    add_vigil_stone(mb, 564, 665)

    # 8. SW Ranch Meadow Prairie Tall Grass
    add_prairie_tall_grass(mb, sw_grass)

    # 9. NW under-skirt grass apron sealing the altitude-0 vs altitude-4/6 seam gap
    #    under MAP_176 (west, alt 4) & MAP_175 (NW, alt 6) when viewed at Gen 5 low pitch
    mb.quad(
        "lgreen_lm47",
        (538.0, G - 0.01, 646.0),
        (545.0, G - 0.01, 646.0),
        (545.0, G - 0.01, 634.0),
        (538.0, G - 0.01, 634.0),
        [(0.0, 12.0), (7.0, 12.0), (7.0, 0.0), (0.0, 0.0)],
    )


def populate_073(mb: MeshBuilder, perms: list[list[int]]) -> None:
    """Chunk (18, 20): x=576..607, z=640..671.
    STRICTLY modifies ONLY x <= 588 (lx <= 12). NEVER touches x >= 590 (lx >= 14)!"""
    ox, oz = 18 * 32, 20 * 32

    def get_p(x: int, z: int) -> int:
        return perms[z - oz][x - ox]

    def set_p(x: int, z: int, val: int) -> None:
        assert 576 <= x <= 589 and 640 <= z <= 671, f"073 RUINS GUARD violation at ({x},{z})!"
        perms[z - oz][x - ox] = val

    # -- Permission updates (ALL strictly x <= 588!) --
    # 1. Oil Street Lantern at (576, 658)
    set_p(576, 658, TILE_BLOCKED)

    # 2. Parked Stagecoach at x=585..586, z=652..653 (leaves x=584 walkable trail + converts (585,651)
    #    ledge to blocked so player jumps cleanly off (584,651) onto walkable (584,652)!)
    set_p(585, 652, TILE_BLOCKED)
    set_p(585, 653, TILE_BLOCKED)
    set_p(585, 651, TILE_BLOCKED)

    # 3. SE Prairie Tall Grass (x=578..585, z=661..665; strictly walkable tiles, keeping PP_UP (584,662) clear!)
    se_grass: set[tuple[int, int]] = set()
    for z in range(661, 666):
        for x in range(578, 586):
            if (x, z) == (584, 662):
                continue  # keep PP_UP Pokeball clearly visible
            if get_p(x, z) == TILE_WALKABLE:
                set_p(x, z, TILE_TALL_GRASS)
                se_grass.add((x, z))

    # -- 3D Geometry (EVERY vertex strictly x <= 589.0!) --
    # 1. East Cross-Street dusty trail continuation (x=576..588, z=657..660 walkable tiles only)
    dust_tiles: set[tuple[int, int]] = set()
    for z in range(657, 661):
        for x in range(576, 589):
            if get_p(x, z) == TILE_WALKABLE:
                dust_tiles.add((x, z))
    # Also connect z=661 at x=576..577 into the east cross-street
    for x in (576, 577):
        if get_p(x, 661) == TILE_WALKABLE:
            dust_tiles.add((x, 661))
    add_ground_runs(mb, "cb_dust", dust_tiles, H_DUST, uv_scale=0.5)

    # 2. Moomoo Saloon storefront boardwalk apron (z=657, x=580..584 — cleanly in front of door 581,656)
    add_boardwalk_strip(mb, 579.90, 656.86, 584.00, 658.00, curb_sides="s")

    # 3. Moomoo Milk Saloon 2-story cedar false-front, signboard, swinging doors & porch awning
    add_western_storefront_saloon(mb)

    # 4. Parked Red & Gold Western Stagecoach (x=584.9..586.9, z=652.1..653.9)
    add_stagecoach(mb)

    # 5. Oil Street Lantern at (576, 658)
    add_oil_lantern_post(mb, 576, 658)

    # 6. SE Prairie Tall Grass
    add_prairie_tall_grass(mb, se_grass)


# ---------------------------------------------------------------------------
# Build, Pack & Verification Pipeline
# ---------------------------------------------------------------------------

def git_stock_chunk(cid: str) -> bytes:
    return subprocess.check_output(
        ["git", "show", f"{BASE_REV}:res/field/maps/data/map_data_{cid}.bin"],
        cwd=str(ROOT),
    )


def build_chunk(cid: str) -> tuple[bytes, list[list[int]], list[list[int]], dict]:
    meta = CHUNKS[cid]
    origin = meta["origin"]
    raw_stock = git_stock_chunk(cid)
    u = mapdata.unpack(raw_stock)
    stock_perms = mapdata.read_permissions(u["permissions"])
    perms = [list(row) for row in stock_perms]

    bmd = nsbmd.parse_bmd(u["model"])
    stock_mesh = nsbmd.model_to_mesh(bmd["models"][0], list(origin))

    if cid == "072":
        filtered_stock = filter_stock_mesh_072(stock_mesh)
        mb = MeshBuilder()
        populate_072(mb, perms)
    else:
        filtered_stock = filter_stock_mesh_073(stock_mesh)
        mb = MeshBuilder()
        populate_073(mb, perms)

    # Validate every custom mesh stays in allowed 17 materials (plus existing stock 'puddle_lm7' for trough water)
    stock_mat_names = {m["name"] for m in filtered_stock["materials"]}
    for mname, me in mb.meshes.items():
        assert mname in ALLOWED_CUSTOM_MATS or mname in stock_mat_names, (
            f"[{cid}] disallowed material name: {mname}"
        )
        if cid == "073":
            for pt in me["positions"]:
                assert pt[0] <= 589.0 + 1e-4, (
                    f"[073] RUINS VIOLATION: custom mesh '{mname}' has vertex at x={pt[0]:.3f} (> 589.0)!"
                )

    # Only include custom materials actually referenced by this chunk
    used_custom = {mname for mname in mb.meshes if mname in ALLOWED_CUSTOM_MATS}
    merged_mats = list(filtered_stock["materials"])
    for m in make_cowboy_materials():
        if m["name"] in used_custom and m["name"] not in stock_mat_names:
            merged_mats.append(m)

    merged_meshes = list(filtered_stock["meshes"]) + list(mb.meshes.values())
    merged_doc = {
        "name": f"map_data_{cid}",
        "origin_tile": list(origin),
        "materials": merged_mats,
        "meshes": merged_meshes,
    }
    model = nsbmd.mesh_to_model(merged_doc, origin, name=f"map_data_{cid}", pos_scale=STOCK_POS_SCALE)
    bmd_bytes = nsbmd.build_bmd([model])
    perm_bytes = mapdata.write_permissions(perms)
    packed = mapdata.pack(perm_bytes, u["props"], bmd_bytes, u["bdhc"])

    # --- Hard Assertions ---
    assert len(packed) <= MAX_MAP_FILE_BYTES, (
        f"map_data_{cid}.bin ({len(packed)}B) exceeds {MAX_MAP_FILE_BYTES}B limit!"
    )

    # Round-trip unpack + NSBMD parse check
    u_rt = mapdata.unpack(packed)
    assert u_rt["props"] == u["props"], f"map_data_{cid}: props changed!"
    assert u_rt["bdhc"] == u["bdhc"], f"map_data_{cid}: bdhc changed!"
    assert u_rt["permissions"] == perm_bytes, f"map_data_{cid}: permissions round-trip mismatch!"
    bmd_rt = nsbmd.parse_bmd(u_rt["model"])
    assert len(bmd_rt["models"]) == 1
    m_rt = bmd_rt["models"][0]

    # Verify Ruins x >= 590 (lx >= 14) 100% untouched in chunk 073!
    if cid == "073":
        perms_rt = mapdata.read_permissions(u_rt["permissions"])
        for lz in range(32):
            for lx in range(14, 32):
                assert perms_rt[lz][lx] == stock_perms[lz][lx], (
                    f"RUINS PERM MISMATCH at ({18*32+lx},{20*32+lz}): "
                    f"got 0x{perms_rt[lz][lx]:04x}, expected 0x{stock_perms[lz][lx]:04x}"
                )
        # Also verify every stock face with any vertex x >= 590 is preserved identically in round-trip mesh!
        rt_mesh = nsbmd.model_to_mesh(m_rt, list(origin))
        def ruins_face_sig(mesh_doc: dict) -> dict[str, int]:
            counts: dict[str, int] = {}
            for me in mesh_doc["meshes"]:
                pos = me["positions"]
                cnt = 0
                for f in me["tris"] + me["quads"]:
                    if any(pos[i][0] >= 590.0 - 1e-4 for i in f):
                        cnt += 1
                if cnt:
                    counts[me["material"]] = counts.get(me["material"], 0) + cnt
            return counts
        sig_stock = ruins_face_sig(stock_mesh)
        sig_rt = ruins_face_sig(rt_mesh)
        assert sig_stock == sig_rt, f"RUINS GEOMETRY CHANGED! stock={sig_stock}, rebuilt={sig_rt}"

    stock_polys = sum(len(me["tris"]) + len(me["quads"]) for me in filtered_stock["meshes"])
    added_polys = sum(len(me["tris"]) + len(me["quads"]) for me in mb.meshes.values())
    st_rt = nsbmd.model_stats(m_rt)
    stats = {
        "cid": cid,
        "label": meta["label"],
        "stock_bytes": len(raw_stock),
        "new_bytes": len(packed),
        "model_bytes": len(bmd_bytes),
        "stock_polys": stock_polys,
        "added_polys": added_polys,
        "total_polys": st_rt["polygons"],
        "triangles": st_rt["triangles"],
        "quads": st_rt["quads"],
        "materials": len(m_rt["materials"]),
        "custom_materials": sorted(used_custom),
    }
    return packed, perms, stock_perms, stats


def verify_world_and_events(perms_072: list[list[int]], perms_073: list[list[int]]) -> None:
    """Cross-chunk collision, seam, ledge-landing, BFS reachability, and events.json validation."""
    grid: dict[tuple[int, int], int] = {}
    for lz in range(32):
        for lx in range(32):
            grid[(17 * 32 + lx, 20 * 32 + lz)] = perms_072[lz][lx]
            grid[(18 * 32 + lx, 20 * 32 + lz)] = perms_073[lz][lx]

    # 1. Seam walkability (Route 210 South z=640 & Route 209 z=671, x=557..563)
    for x in range(557, 564):
        assert (grid[(x, 640)] & 0x8000) == 0, f"North seam blocked at ({x}, 640)!"
        assert (grid[(x, 671)] & 0x8000) == 0, f"South seam blocked at ({x}, 671)!"
    # Archway road x=557..562 must be 100% walkable at z=641 and z=669
    for z in (641, 669):
        for x in range(557, 563):
            assert (grid[(x, z)] & 0x8000) == 0, f"Archway roadway blocked at ({x}, {z})!"

    # 2. Every south ledge in x < 590 must land on a walkable tile (zero ledge-into-wall traps!)
    for (x, z), v in grid.items():
        if x < 590 and v == TILE_LEDGE_SOUTH:
            land = grid.get((x, z + 1), TILE_BLOCKED)
            assert (land & 0x8000) == 0, f"Ledge at ({x},{z}) lands on blocked tile ({x},{z+1})=0x{land:04x}!"

    # 3. Validate events.json against new collision grid
    events = json.loads(EVENTS_PATH.read_text())
    warps = {(w["x"], w["z"]): w["id"] for w in events["warp_events"]}
    for w in events["warp_events"]:
        wx, wz = w["x"], w["z"]
        v = grid[(wx, wz)]
        assert v in (TILE_DOOR, TILE_CAVE), f"Warp {w['id']} at ({wx},{wz}) not on door/cave tile (0x{v:04x})"
        if wx < 590:
            south = grid[(wx, wz + 1)]
            assert (south & 0x8000) == 0, f"Warp {w['id']} exit ({wx},{wz+1}) is blocked (0x{south:04x})!"

    for o in events["object_events"]:
        ox, oz = o["x"], o["z"]
        if (ox, oz) not in grid:
            continue  # e.g. Route 209 cloned signpost at z=678
        assert (ox, oz) not in warps, f"Object {o.get('id')} overlaps warp {warps[(ox, oz)]} at ({ox},{oz})!"
        v = grid[(ox, oz)]
        if o.get("movement_type") == "MOVEMENT_TYPE_BERRY_SOIL":
            assert v == 0x80A0, f"Berry soil {o.get('id')} not on berry tile: 0x{v:04x}"
        else:
            assert (v & 0x8000) == 0, f"Object {o.get('id')} sits on BLOCKED tile ({ox},{oz})=0x{v:04x}!"

    # 4. BFS reachability from Main Street (560, 660) including south ledge hops
    start = (560, 660)
    assert (grid[start] & 0x8000) == 0
    seen = {start}
    q = deque([start])
    while q:
        x, z = q.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = x + dx, z + dz
            if (nx, nz) not in grid:
                continue
            v = grid[(nx, nz)]
            if (v & 0x8000) == 0:
                if (nx, nz) not in seen:
                    seen.add((nx, nz))
                    q.append((nx, nz))
            elif dz == 1 and v == TILE_LEDGE_SOUTH:
                lx, lz = nx, nz + 1
                if (lx, lz) in grid and (grid[(lx, lz)] & 0x8000) == 0 and (lx, lz) not in seen:
                    seen.add((lx, lz))
                    q.append((lx, lz))

    must_reach = {
        "north_exit": (560, 640),
        "south_exit": (560, 671),
        "daycare_approach": (553, 646),
        "north_house_approach": (565, 647),
        "pokecenter_approach": (566, 657),
        "gazette_approach": (571, 657),
        "mart_approach": (571, 666),
        "ne_house_approach": (579, 649),
        "saloon_approach": (581, 657),
        "corral_plaque_1": (557, 653),
        "corral_plaque_2": (557, 654),
        "vigil_stone_approach": (563, 665),
        "sw_grass": (552, 658),
        "se_grass": (580, 663),
        "ruins_approach": (591, 660),
    }
    for name, pt in must_reach.items():
        assert pt in seen, f"Reachability FAIL: '{name}' at {pt} is NOT reachable from Main Street!"
    print(f"  [PASS] World & Events check: all {len(warps)} warps, all NPCs, seams, ledges, "
          f"and {len(must_reach)}/{len(must_reach)} key landmarks reachable ({len(seen)} walkable tiles).")


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Black 2 Cowboy Solaceon Town chunks 072 & 073.")
    ap.add_argument("--dry-run", action="store_true", help="Build and verify without writing .bin files")
    ap.add_argument("--write", action="store_true", help="Write map_data_072.bin and map_data_073.bin (default)")
    args = ap.parse_args()
    do_write = not args.dry_run or args.write

    built = {}
    for cid in ("072", "073"):
        packed, perms, stock_perms, st = build_chunk(cid)
        built[cid] = (packed, perms, stock_perms, st)

    verify_world_and_events(built["072"][1], built["073"][1])

    all_used = set()
    for cid in ("072", "073"):
        packed, _, _, st = built[cid]
        all_used.update(st["custom_materials"])
        out_path = ROOT / f"res/field/mapmodels/data/map_data_{cid}.bin"
        if do_write:
            out_path.write_bytes(packed)
            tag = "WROTE"
        else:
            tag = "CHECK"
        print(
            f"  [{tag}] map_data_{cid}.bin ({st['label']}): "
            f"{st['stock_bytes']}B -> {st['new_bytes']}B (model={st['model_bytes']}B, "
            f"polys={st['stock_polys']}+{st['added_polys']}={st['total_polys']} "
            f"[{st['triangles']}t/{st['quads']}q], mats={st['materials']})"
        )
    print(f"  Custom Cowboy materials used ({len(all_used)}/17): {sorted(all_used)}")
    unused = ALLOWED_CUSTOM_MATS - all_used
    if unused:
        print(f"  WARNING: unused custom materials: {sorted(unused)}")


if __name__ == "__main__":
    main()
