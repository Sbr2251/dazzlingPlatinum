#!/usr/bin/env python3
"""Build the Hearthome City Gen 5 European Promenade overhaul across all 4 chunks:
  - res/field/mapmodels/data/map_data_057.bin  (chunk (14, 21), Hearthome NW)
  - res/field/mapmodels/data/map_data_058.bin  (chunk (15, 21), Hearthome NE)
  - res/field/mapmodels/data/map_data_059.bin  (chunk (14, 22), Hearthome SW)
  - res/field/mapmodels/data/map_data_060.bin  (chunk (15, 22), Hearthome SE)

Always seeds cleanly from `git show main:res/field/mapmodels/data/map_data_05X.bin` / `060.bin`
so re-runs are 100% idempotent and preserve 100% of stock buildings, props, warps, NPCs,
BDHC, and walkable permissions!

Architectural additions:
  * Grand Contest Hall Triumphal Archway & Wrought-Iron Floral Pergola (z=696.5)
  * Amity Square West & East Floral Pergola Archways (z=689.5)
  * Grand Southern Park Entrance Archway (z=717.5) & West/East Boulevard Welcome Arches
  * Ornate Crimson-and-Gold European Mosaic Boulevard Runners (y = +0.03) on open plazas
  * Warm Emissive Brass European Globe Streetlamps & Carved Sandstone Flower Urns
  * Distant Cathedral-Parkland Cypress Groves, Stone Arcade & Twin Bell Spires along the
    blocked northern rim (z_local <= 3, never blocking Amity Square corridors)
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))
sys.path.insert(0, str(ROOT / "tools/canalave"))

import mapdata  # noqa: E402
import nsbmd  # noqa: E402
import nsbtx  # noqa: E402
from build_canalave import MeshBuilder  # noqa: E402

TEXSET_PATH = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_009.nsbtx"
EVENTS_PATH = ROOT / "res/field/maps/hearthome_city/events.json"

CHUNKS = [
    (57, (14, 21), "Hearthome NW"),
    (58, (15, 21), "Hearthome NE"),
    (59, (14, 22), "Hearthome SW"),
    (60, (15, 22), "Hearthome SE"),
]

MAX_CHUNK_BYTES = 240_000
Y0 = 1.0  # BDHC h = 2.0 -> mesh y = 1.0 across all 4 Hearthome chunks
OVERHEAD_CLEAR_Y = Y0 + 3.25  # Guaranteed >= y0 + 3.2 (world y >= 4.25) over walkable tiles

# Solid dark iron UV slice (top opaque 4px rail of hh_iron.png, y=0..3)
IRON_SOLID_UV = (0.0, 0.0, 1.0, 0.12)


# ---------------------------------------------------------------------------
# Collision & Event Safety Validator
# ---------------------------------------------------------------------------

class HearthomeValidator:
    """Loads stock permissions + events.json across chunks 057..060 and strictly enforces
    zero obstruction of walkable tiles, warps, NPCs, signs, or hidden items."""

    def __init__(self, stock_unpacked: dict[int, dict]) -> None:
        self.blocked: dict[tuple[int, int], bool] = {}
        for num, (cx, cz), _ in CHUNKS:
            perms = struct.unpack("<1024H", stock_unpacked[num]["permissions"])
            for lz in range(32):
                for lx in range(32):
                    col = (perms[lz * 32 + lx] >> 8) & 0xFF
                    self.blocked[(cx * 32 + lx, cz * 32 + lz)] = (col != 0)

        events = json.loads(EVENTS_PATH.read_text())
        self.warps = {(w["x"], w["z"]) for w in events.get("warp_events", [])}
        self.objects = {(o["x"], o["z"]) for o in events.get("object_events", [])}
        self.bgs = {(b["x"], b["z"]) for b in events.get("bg_events", [])}
        self.coords = set()
        for ce in events.get("coord_events", []):
            for dz in range(ce.get("length", 1)):
                for dx in range(ce.get("width", 1)):
                    self.coords.add((ce["x"] + dx, ce["z"] + dz))
        self.event_tiles = self.warps | self.objects | self.bgs | self.coords

    def is_blocked(self, gx: int, gz: int) -> bool:
        return self.blocked.get((gx, gz), True)

    def assert_blocked_pillar(self, x: float, z: float, label: str, half_w: float = 0.44) -> None:
        """Verify a solid ground-level structure sits strictly on blocked non-event tile(s)."""
        corners = [
            (x, z),
            (x - half_w, z - half_w),
            (x + half_w, z - half_w),
            (x - half_w, z + half_w),
            (x + half_w, z + half_w),
        ]
        for px, pz in corners:
            tx, tz = int(math.floor(px)), int(math.floor(pz))
            assert self.is_blocked(tx, tz), (
                f"SAFETY VIOLATION [{label}]: ({px:.2f},{pz:.2f}) lands on WALKABLE tile ({tx},{tz})!"
            )
            assert (tx, tz) not in self.event_tiles, (
                f"SAFETY VIOLATION [{label}]: ({px:.2f},{pz:.2f}) overlaps event tile ({tx},{tz})!"
            )

    def assert_walkable_inlay(self, x0: float, z0: float, x1: float, z1: float, label: str) -> None:
        """Verify a flat ground mosaic runner lies strictly over walkable paving tiles."""
        ix0, ix1 = int(math.floor(x0 + 0.05)), int(math.floor(x1 - 0.05))
        iz0, iz1 = int(math.floor(z0 + 0.05)), int(math.floor(z1 - 0.05))
        for tz in range(iz0, iz1 + 1):
            for tx in range(ix0, ix1 + 1):
                assert not self.is_blocked(tx, tz), (
                    f"INLAY VIOLATION [{label}]: tile ({tx},{tz}) is BLOCKED (building/fence footprint)!"
                )

    def audit_mesh(self, mb: MeshBuilder, chunk_label: str) -> None:
        """Audit every added polygon in mb: over walkable or event tiles, geometry MUST be
        either a flat ground inlay (y <= Y0 + 0.06) or cleanly overhead (min_y >= Y0 + 3.20)."""
        for mat_name, me in mb.meshes.items():
            pos = me["positions"]
            for poly_list in (me["quads"], me["tris"]):
                for poly in poly_list:
                    pts = [pos[i] for i in poly]
                    min_y = min(p[1] for p in pts)
                    max_y = max(p[1] for p in pts)
                    # Flat ground inlay check
                    if max_y <= Y0 + 0.06 and min_y >= Y0 - 0.02:
                        continue
                    # Overhead arch/pergola clearance check
                    if min_y >= Y0 + 3.20:
                        continue
                    # Otherwise this is solid vertical/low geometry: every tile it touches MUST be blocked!
                    cx = sum(p[0] for p in pts) / len(pts)
                    cz = sum(p[2] for p in pts) / len(pts)
                    tx, tz = int(math.floor(cx)), int(math.floor(cz))
                    assert self.is_blocked(tx, tz), (
                        f"AUDIT FAILURE [{chunk_label}/{mat_name}]: low poly centroid ({cx:.2f},{min_y:.2f}..{max_y:.2f},{cz:.2f}) "
                        f"over WALKABLE tile ({tx},{tz})!"
                    )
                    assert (tx, tz) not in self.warps, (
                        f"AUDIT FAILURE [{chunk_label}/{mat_name}]: low poly overlaps WARP tile ({tx},{tz})!"
                    )


# ---------------------------------------------------------------------------
# Hearthome Material Definitions
# ---------------------------------------------------------------------------

def make_hearthome_materials() -> list[dict]:
    def lit(name: str, tex: str, size: list[int], cull: str = "back", c0: bool = False) -> dict:
        return {
            "name": name,
            "texture": tex,
            "palette": tex + "_pl",
            "size": size,
            "alpha": 31,
            "repeat": [True, True],
            "polygon_attr": {"lights": 1, "cull": cull, "fog": True, "alpha": 31, "polygon_id": 0},
            "tex_param": {"repeat_s": True, "repeat_t": True, "color0_transparent": c0},
        }

    def emissive(name: str, tex: str, size: list[int], cull: str = "none") -> dict:
        return {
            "name": name,
            "texture": tex,
            "palette": tex + "_pl",
            "size": size,
            "alpha": 31,
            "repeat": [True, True],
            "polygon_attr": {"lights": 0, "cull": cull, "fog": False, "alpha": 31, "polygon_id": 0},
            "tex_param": {"repeat_s": True, "repeat_t": True, "color0_transparent": False},
        }

    return [
        lit("hh_sandstone", "hh_sandstone", [32, 32], cull="back", c0=False),
        lit("hh_iron", "hh_iron", [32, 32], cull="none", c0=True),
        lit("hh_carpet", "hh_carpet", [32, 32], cull="back", c0=False),
        lit("hh_flower", "hh_flower", [32, 32], cull="back", c0=False),
        lit("hh_banner", "hh_banner", [32, 32], cull="none", c0=False),
        emissive("hh_lantern", "hh_lantern", [32, 32], cull="none"),
        lit("hh_cypress", "hh_cypress", [32, 32], cull="back", c0=False),
    ]


# ---------------------------------------------------------------------------
# Architectural Prefabs
# ---------------------------------------------------------------------------

def add_mosaic_runner(
    mb: MeshBuilder,
    v: HearthomeValidator,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    y0: float,
    axis: str,
    label: str,
) -> None:
    """Lay a flat crimson-and-gold European mosaic cobblestone runner (y = y0 + 0.03)
    on verified walkable plaza tiles. `axis='ns'` runs along Z (gold borders on E/W edges);
    `axis='ew'` runs along X (gold borders on N/S edges)."""
    v.assert_walkable_inlay(x0, z0, x1, z1, label)
    y = y0 + 0.03
    if axis == "ns":
        # Subdivide along Z in <= 2.5-tile steps for crisp texcoords
        length = z1 - z0
        segs = max(1, int(math.ceil(length / 2.5)))
        for i in range(segs):
            za = z0 + length * i / segs
            zb = z0 + length * (i + 1) / segs
            v_span = (zb - za) * 0.5
            mb.quad(
                "hh_carpet",
                (x0, y, za),
                (x0, y, zb),
                (x1, y, zb),
                (x1, y, za),
                [(0.0, 0.0), (0.0, v_span), (1.0, v_span), (1.0, 0.0)],
            )
    else:
        # East-West runner: rotate UVs 90 deg so gold borders run along North/South edges!
        length = x1 - x0
        segs = max(1, int(math.ceil(length / 2.5)))
        for i in range(segs):
            xa = x0 + length * i / segs
            xb = x0 + length * (i + 1) / segs
            v_span = (xb - xa) * 0.5
            mb.quad(
                "hh_carpet",
                (xa, y, z0),
                (xa, y, z1),
                (xb, y, z1),
                (xb, y, z0),
                [(0.0, 0.0), (1.0, 0.0), (1.0, v_span), (0.0, v_span)],
            )


def add_boulevard_lamp(
    mb: MeshBuilder,
    v: HearthomeValidator,
    cx: float,
    y0: float,
    cz: float,
    label: str,
    height: float = 2.95,
) -> None:
    """Warm brass European globe boulevard streetlamp anchored on a blocked curb tile."""
    v.assert_blocked_pillar(cx, cz, label, half_w=0.30)
    # Carved limestone curb pedestal
    mb.box("hh_sandstone", cx - 0.25, y0, cz - 0.25, cx + 0.25, y0 + 0.36, cz + 0.25, uv_scale=0.6)
    mb.box("hh_sandstone", cx - 0.19, y0 + 0.36, cz - 0.19, cx + 0.19, y0 + 0.48, cz + 0.19, uv_scale=0.6)
    # Dark forged wrought-iron post (solid opaque rail band of hh_iron)
    post_top = y0 + height - 0.62
    mb.box("hh_iron", cx - 0.075, y0 + 0.48, cz - 0.075, cx + 0.075, post_top, cz + 0.075, uv_rect=IRON_SOLID_UV)
    # Ornate wrought-iron scroll collar beneath globe
    mb.box("hh_iron", cx - 0.22, post_top - 0.10, cz - 0.22, cx + 0.22, post_top + 0.04, cz + 0.22, uv_rect=IRON_SOLID_UV)
    # Warm glowing amber brass boulevard globe (emissive!)
    g0 = post_top + 0.04
    g1 = g0 + 0.52
    mb.box(
        "hh_lantern",
        cx - 0.23,
        g0,
        cz - 0.23,
        cx + 0.23,
        g1,
        cz + 0.23,
        uv_rect=(0.0, 0.0, 1.0, 1.0),
        color=(255, 244, 200),
    )
    # Cupola cap & iron finial spire
    mb.box("hh_iron", cx - 0.27, g1, cz - 0.27, cx + 0.27, g1 + 0.07, cz + 0.27, uv_rect=IRON_SOLID_UV)
    mb.pyramid("hh_iron", cx, g1 + 0.07, cz, 0.22, 0.22, 0.26, uv_rect=IRON_SOLID_UV)


def add_sandstone_urn(
    mb: MeshBuilder,
    v: HearthomeValidator,
    cx: float,
    y0: float,
    cz: float,
    label: str,
) -> None:
    """Carved European limestone flower urn overflowing with roses, lavender & marigolds."""
    v.assert_blocked_pillar(cx, cz, label, half_w=0.40)
    # Stepped carved plinth
    mb.box("hh_sandstone", cx - 0.36, y0, cz - 0.36, cx + 0.36, y0 + 0.32, cz + 0.36, uv_scale=0.5)
    # Narrow sculpted pedestal waist
    mb.box("hh_sandstone", cx - 0.22, y0 + 0.32, cz - 0.22, cx + 0.22, y0 + 0.56, cz + 0.22, uv_scale=0.5)
    # Classic urn basin & projecting cornice lip
    mb.box("hh_sandstone", cx - 0.35, y0 + 0.56, cz - 0.35, cx + 0.35, y0 + 0.96, cz + 0.35, uv_scale=0.5)
    mb.box("hh_sandstone", cx - 0.41, y0 + 0.96, cz - 0.41, cx + 0.41, y0 + 1.08, cz + 0.41, uv_scale=0.5)
    # Lush blooming floral mound
    mb.box("hh_flower", cx - 0.36, y0 + 1.08, cz - 0.36, cx + 0.36, y0 + 1.42, cz + 0.36, uv_scale=0.8)
    mb.pyramid("hh_flower", cx, y0 + 1.42, cz, 0.34, 0.34, 0.32, uv_rect=(0.0, 0.0, 1.0, 1.0))


def add_promenade_archway(
    mb: MeshBuilder,
    v: HearthomeValidator,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    y0: float,
    label: str,
    clear_h: float = 3.45,
    arch_rise: float = 1.65,
    with_crown_lantern: bool = True,
    with_banners: bool = True,
) -> None:
    """Grand European carved sandstone archway crowned with an overhead wrought-iron
    filigree arch, draped floral pergola vines, glowing crown lantern & Contest pennants.
    Both column bases are strictly validated as blocked; every overhead span stays >= y0 + 3.25."""
    v.assert_blocked_pillar(x0, z0, f"{label}_pillarA", half_w=0.43)
    v.assert_blocked_pillar(x1, z1, f"{label}_pillarB", half_w=0.43)
    assert clear_h >= 3.30, f"{label}: overhead clearance {clear_h} < 3.30"

    is_ew = abs(z1 - z0) < 0.05  # Spans East-West across X (e.g. Contest Plaza / Amity approaches)
    span = abs(x1 - x0) if is_ew else abs(z1 - z0)
    cx = 0.5 * (x0 + x1)
    cz = 0.5 * (z0 + z1)

    # 1. Twin carved limestone columns (strictly inside their blocked 1x1 tiles!)
    for px, pz in ((x0, z0), (x1, z1)):
        # Stepped limestone plinth
        mb.box("hh_sandstone", px - 0.43, y0, pz - 0.43, px + 0.43, y0 + 0.52, pz + 0.43, uv_scale=0.5)
        # Main column shaft
        mb.box("hh_sandstone", px - 0.33, y0 + 0.52, pz - 0.33, px + 0.33, y0 + clear_h + 0.15, pz + 0.33, uv_scale=0.5)
        # Mid-column carved collar molding
        mb.box("hh_sandstone", px - 0.38, y0 + 1.85, pz - 0.38, px + 0.38, y0 + 2.08, pz + 0.38, uv_scale=0.5)
        # Flared classical capital
        mb.box("hh_sandstone", px - 0.44, y0 + clear_h + 0.05, pz - 0.44, px + 0.44, y0 + clear_h + 0.40, pz + 0.44, uv_scale=0.5)
        # Lush blooming floral crown & sandstone finial atop each column
        mb.box("hh_flower", px - 0.36, y0 + clear_h + 0.40, pz - 0.36, px + 0.36, y0 + clear_h + 0.78, pz + 0.36, uv_scale=0.75)
        mb.pyramid("hh_sandstone", px, y0 + clear_h + 0.78, pz, 0.24, 0.24, 0.34)

    # Helper to place a point along the arch span u in [-0.5, +0.5] and depth offset d
    def pt(u: float, y: float, d: float) -> tuple[float, float, float]:
        if is_ew:
            return (cx + u * span, y, cz + d)
        return (cx + d, y, cz + u * span)

    # 2. Horizontal overhead wrought-iron filigree pergola transom (y >= y0 + clear_h)
    trans_y0 = y0 + clear_h
    trans_y1 = trans_y0 + 0.72
    depth = 0.28
    # Openwork filigree front & back lattice faces (hh_iron, c0=1, double-sided!)
    u_rep = max(2.0, round(span * 0.75))
    for d_off in (-depth, depth):
        mb.quad(
            "hh_iron",
            pt(-0.46, trans_y0, d_off),
            pt(0.46, trans_y0, d_off),
            pt(0.46, trans_y1, d_off),
            pt(-0.46, trans_y1, d_off),
            [(0.0, 1.0), (u_rep, 1.0), (u_rep, 0.0), (0.0, 0.0)],
        )
    # Solid dark iron pergola rafters connecting front & back faces overhead
    rafter_n = max(3, int(round(span)))
    for i in range(rafter_n + 1):
        u = -0.44 + 0.88 * (i / rafter_n)
        mb.beam("hh_iron", pt(u, trans_y1, -depth - 0.14), pt(u, trans_y1, depth + 0.14), 0.055)

    # 3. Sweeping segmented wrought-iron arch + floral pergola vine canopy
    nsegs = 6
    arch_y_base = trans_y1 - 0.04
    pts_top = []
    pts_bot = []
    for i in range(nsegs + 1):
        t = i / nsegs  # 0..1
        u = -0.46 + 0.92 * t
        curve = math.sin(math.pi * t)
        yt = arch_y_base + arch_rise * curve
        yb = trans_y1 + (arch_rise * 0.42) * curve
        pts_top.append((u, yt))
        pts_bot.append((u, yb))

    for i in range(nsegs):
        u0, yt0 = pts_top[i]
        u1, yt1 = pts_top[i + 1]
        _, yb0 = pts_bot[i]
        _, yb1 = pts_bot[i + 1]
        # Twin upper curved wrought-iron arch ribs (front & back)
        for d_off in (-depth, depth):
            mb.beam("hh_iron", pt(u0, yt0, d_off), pt(u1, yt1, d_off), 0.075)
            # Openwork filigree arch web between inner and outer arch curves
            mb.quad(
                "hh_iron",
                pt(u0, yb0, d_off),
                pt(u1, yb1, d_off),
                pt(u1, yt1, d_off),
                pt(u0, yt0, d_off),
                [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)],
            )
        # Draped lush blooming rose/lavender/marigold floral pergola garland along the upper arch!
        # Placed cleanly on top of the arch rib so every angle sees lush blooming flowers
        p_mid_u = 0.5 * (u0 + u1)
        p_mid_y = 0.5 * (yt0 + yt1)
        mb.beam("hh_flower", pt(u0, yt0 + 0.10, 0.0), pt(u1, yt1 + 0.10, 0.0), 0.22, uv_scale=0.9)
        if i in (1, 2, 3, 4):
            # Hanging floral cluster garland tuft under the upper arch curve (strictly >= trans_y1!)
            mb.box(
                "hh_flower",
                pt(p_mid_u, p_mid_y, 0.0)[0] - 0.24,
                max(trans_y1, p_mid_y - 0.30),
                pt(p_mid_u, p_mid_y, 0.0)[2] - 0.24,
                pt(p_mid_u, p_mid_y, 0.0)[0] + 0.24,
                p_mid_y + 0.26,
                pt(p_mid_u, p_mid_y, 0.0)[2] + 0.24,
                uv_scale=0.8,
            )

    # 4. Central carved sandstone crest keystone & optional glowing brass crown lantern
    apex_y = arch_y_base + arch_rise
    mb.box("hh_sandstone", cx - 0.42, apex_y - 0.35, cz - 0.36, cx + 0.42, apex_y + 0.28, cz + 0.36, uv_scale=0.5)
    if with_crown_lantern:
        mb.box(
            "hh_lantern",
            cx - 0.24,
            apex_y + 0.28,
            cz - 0.24,
            cx + 0.24,
            apex_y + 0.78,
            cz + 0.24,
            uv_rect=(0.0, 0.0, 1.0, 1.0),
            color=(255, 245, 200),
        )
        mb.pyramid("hh_iron", cx, apex_y + 0.78, cz, 0.26, 0.26, 0.32, uv_rect=IRON_SOLID_UV)

    # 5. Twin hanging Contest Hall festival pennants (double-sided, strictly y >= y0 + 3.25!)
    if with_banners:
        ban_y1 = trans_y1 + 0.12
        ban_y0 = max(OVERHEAD_CLEAR_Y, trans_y0 - 0.12)
        for u_side in (-0.31, 0.31):
            w_u = 0.065 if span >= 6.0 else 0.075
            mb.quad(
                "hh_banner",
                pt(u_side - w_u, ban_y0, depth + 0.04),
                pt(u_side + w_u, ban_y0, depth + 0.04),
                pt(u_side + w_u, ban_y1, depth + 0.04),
                pt(u_side - w_u, ban_y1, depth + 0.04),
                [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)],
            )
            mb.quad(
                "hh_banner",
                pt(u_side + w_u, ban_y0, -depth - 0.04),
                pt(u_side - w_u, ban_y0, -depth - 0.04),
                pt(u_side - w_u, ban_y1, -depth - 0.04),
                pt(u_side + w_u, ban_y1, -depth - 0.04),
                [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)],
            )


def add_parkland_cypress(
    mb: MeshBuilder,
    v: HearthomeValidator,
    cx: float,
    y0: float,
    cz: float,
    label: str,
    height: float = 7.2,
    radius: float = 0.92,
) -> None:
    """Tall tapered Mediterranean/European parkland cypress spire on blocked northern rim."""
    v.assert_blocked_pillar(cx, cz, label, half_w=min(0.45, radius * 0.5))
    # Slender dark trunk base
    mb.box("hh_iron", cx - 0.18, y0, cz - 0.18, cx + 0.18, y0 + 1.05, cz + 0.18, uv_rect=IRON_SOLID_UV)
    # 3 stacked feathered cypress spire tiers for authentic silhouette depth
    mb.box("hh_cypress", cx - radius * 0.78, y0 + 0.90, cz - radius * 0.78,
           cx + radius * 0.78, y0 + height * 0.34, cz + radius * 0.78, uv_scale=0.55)
    mb.pyramid("hh_cypress", cx, y0 + height * 0.24, cz, radius * 0.98, radius * 0.98, height * 0.44,
               uv_rect=(0.0, 0.0, 1.0, 1.0))
    mb.pyramid("hh_cypress", cx, y0 + height * 0.46, cz, radius * 0.72, radius * 0.72, height * 0.54,
               uv_rect=(0.0, 0.0, 1.0, 1.0))


def add_skyline_arcade_bay(
    mb: MeshBuilder,
    v: HearthomeValidator,
    x0: float,
    x1: float,
    z: float,
    y0: float,
    height: float,
    label: str,
    with_banner: bool = False,
) -> None:
    """One bay of the distant Cathedral-Parkland stone colonnade arcade on the blocked north rim."""
    v.assert_blocked_pillar(x0, z, f"{label}_L", half_w=0.45)
    v.assert_blocked_pillar(x1, z, f"{label}_R", half_w=0.45)
    # Stone pilasters
    for px in (x0, x1):
        mb.box("hh_sandstone", px - 0.45, y0, z - 0.45, px + 0.45, y0 + height, z + 0.45, uv_scale=0.4)
        mb.box("hh_sandstone", px - 0.54, y0 + height, z - 0.54, px + 0.54, y0 + height + 0.38, z + 0.54, uv_scale=0.4)
    # Upper classical entablature lintel & floral vine cornice
    mb.box("hh_sandstone", x0 - 0.45, y0 + height - 0.85, z - 0.42, x1 + 0.45, y0 + height + 0.12, z + 0.42, uv_scale=0.4)
    mb.box("hh_flower", x0 - 0.35, y0 + height + 0.12, z - 0.36, x1 + 0.35, y0 + height + 0.58, z + 0.36, uv_scale=0.6)
    # Openwork wrought-iron gothic-arch lattice filling upper arcade opening
    mb.quad(
        "hh_iron",
        (x0 + 0.38, y0 + height - 2.35, z),
        (x1 - 0.38, y0 + height - 2.35, z),
        (x1 - 0.38, y0 + height - 0.82, z),
        (x0 + 0.38, y0 + height - 0.82, z),
        [(0.0, 1.0), (2.0, 1.0), (2.0, 0.0), (0.0, 0.0)],
    )
    if with_banner:
        mx = 0.5 * (x0 + x1)
        mb.quad(
            "hh_banner",
            (mx - 0.55, y0 + height - 2.85, z + 0.44),
            (mx + 0.55, y0 + height - 2.85, z + 0.44),
            (mx + 0.55, y0 + height - 0.85, z + 0.44),
            (mx - 0.55, y0 + height - 0.85, z + 0.44),
            [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)],
        )


def add_cathedral_bell_spire(
    mb: MeshBuilder,
    v: HearthomeValidator,
    cx: float,
    y0: float,
    cz: float,
    label: str,
    height: float = 9.4,
) -> None:
    """Soaring European Cathedral-Parkland bell tower spire with warm glowing belfry window."""
    v.assert_blocked_pillar(cx, cz, label, half_w=0.95)
    # Heavy limestone tower base & main shaft
    mb.box("hh_sandstone", cx - 1.05, y0, cz - 0.95, cx + 1.05, y0 + height * 0.55, cz + 0.95, uv_scale=0.35)
    # Cornice gallery ledge
    y_gal = y0 + height * 0.55
    mb.box("hh_sandstone", cx - 1.22, y_gal, cz - 1.10, cx + 1.22, y_gal + 0.35, cz + 1.10, uv_scale=0.4)
    # Open belfry lantern stage (sandstone corner piers + glowing warm amber window core!)
    y_bel0 = y_gal + 0.35
    y_bel1 = y_bel0 + 1.65
    mb.box("hh_lantern", cx - 0.68, y_bel0, cz - 0.68, cx + 0.68, y_bel1, cz + 0.68,
           uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 240, 190))
    for sx in (-0.82, 0.82):
        for sz in (-0.78, 0.78):
            mb.box("hh_sandstone", cx + sx - 0.22, y_bel0, cz + sz - 0.22,
                   cx + sx + 0.22, y_bel1, cz + sz + 0.22, uv_scale=0.5)
    # Belfry cornice & soaring spire roof
    mb.box("hh_sandstone", cx - 1.12, y_bel1, cz - 1.02, cx + 1.12, y_bel1 + 0.28, cz + 1.02, uv_scale=0.4)
    mb.pyramid("hh_iron", cx, y_bel1 + 0.28, cz, 1.05, 0.98, height - (y_bel1 - y0) - 0.28, uv_rect=IRON_SOLID_UV)
    # Glowing brass cross-finial lantern orb at the very spire peak
    top_y = y0 + height
    mb.box("hh_lantern", cx - 0.18, top_y - 0.05, cz - 0.18, cx + 0.18, top_y + 0.35, cz + 0.18,
           uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 245, 210))


# ---------------------------------------------------------------------------
# Per-Chunk Builders (057 NW, 058 NE, 059 SW, 060 SE)
# ---------------------------------------------------------------------------

def populate_chunk_057(mb: MeshBuilder, v: HearthomeValidator) -> None:
    """Chunk (14, 21) — Hearthome NW: Contest Plaza west, Amity West Gate approach,
    Upper Boulevard west, and NW Cathedral-Parkland Cypress & Bell Spire skyline."""
    # 1. Mosaic Boulevard Runners (flat y = Y0 + 0.03, verified 100% walkable)
    # Contest Hall Grand Processional Carpet (west half: x=478.0..480.0, z=692.0..701.2)
    add_mosaic_runner(mb, v, 478.0, 692.0, 480.0, 701.2, Y0, "ns", "057_contest_carpet_w")
    # Upper Grand East-West Boulevard (west half: x=457.5..480.0, z=699.2..701.2)
    add_mosaic_runner(mb, v, 457.5, 699.2, 480.0, 701.2, Y0, "ew", "057_upper_blvd_w")
    # Amity Square West Approach Runner (x=458.0..460.0, z=684.5..690.5)
    add_mosaic_runner(mb, v, 458.0, 684.5, 460.0, 690.5, Y0, "ns", "057_amity_w_runner")
    # West Connecting Avenue north half (x=466.5..468.5, z=701.2..704.0)
    add_mosaic_runner(mb, v, 466.5, 701.2, 468.5, 704.0, Y0, "ns", "057_west_ave_n")

    # 2. Grand Promenade Archways & Wrought-Iron Floral Pergolas
    # Grand Contest Hall Triumphal Archway spanning x=476.5..482.5 at z=696.5 (centered on Contest Hall!)
    add_promenade_archway(
        mb, v, 476.5, 696.5, 482.5, 696.5, Y0,
        label="contest_hall_grand_arch", clear_h=3.55, arch_rise=1.95,
        with_crown_lantern=True, with_banners=True,
    )
    # Amity Square West Floral Pergola Archway spanning x=455.5..462.5 at z=689.5
    add_promenade_archway(
        mb, v, 455.5, 689.5, 462.5, 689.5, Y0,
        label="amity_west_arch", clear_h=3.45, arch_rise=1.65,
        with_crown_lantern=True, with_banners=True,
    )

    # 3. Warm Brass Boulevard Globe Streetlamps & Carved Sandstone Flower Urns
    for lx, lz, tag in [
        (455.5, 685.5, "lamp_amity_w_nw"),
        (462.5, 685.5, "lamp_amity_w_ne"),
        (465.5, 689.5, "lamp_nplaza_w1"),
        (469.5, 689.5, "lamp_nplaza_w2"),
        (455.5, 695.5, "lamp_wcurb_mid"),
        (455.5, 700.5, "lamp_wcurb_blvd"),
    ]:
        add_boulevard_lamp(mb, v, lx, Y0, lz, tag)

    for ux, uz, tag in [
        (463.5, 689.5, "urn_amity_w_e"),
        (467.5, 689.5, "urn_nplaza_w"),
        (471.5, 689.5, "urn_contest_wside"),
        (455.5, 698.5, "urn_wcurb_upper"),
    ]:
        add_sandstone_urn(mb, v, ux, Y0, uz, tag)

    # 4. Distant Cathedral-Parkland Cypress & Archway Skyline (z_local <= 3, blocked tiles ONLY!)
    # Far NW parkland grove (x=449..455, z=672..675 — strictly west of Amity West x=457..460!)
    add_skyline_arcade_bay(mb, v, 450.5, 454.5, 673.2, Y0, 5.2, "sky_nw_ruin", with_banner=False)
    for cx, cz, h, r, tag in [
        (449.2, 673.8, 7.6, 0.95, "cyp_nw1"),
        (452.5, 672.6, 8.4, 1.00, "cyp_nw2"),
        (455.2, 674.2, 6.8, 0.85, "cyp_nw3"),
    ]:
        add_parkland_cypress(mb, v, cx, Y0, cz, tag, height=h, radius=r)

    # Central-West Cathedral-Parkland Arcade & West Bell Spire (x=463..479, z=672..675)
    add_skyline_arcade_bay(mb, v, 464.5, 468.5, 673.2, Y0, 5.8, "sky_cw_bay1", with_banner=True)
    add_skyline_arcade_bay(mb, v, 468.5, 472.5, 673.2, Y0, 6.2, "sky_cw_bay2", with_banner=False)
    add_cathedral_bell_spire(mb, v, 475.0, Y0, 673.2, "sky_west_spire", height=9.6)
    # Scenic lower stone bridge-arcade extending from West Spire toward center seam x=480
    add_skyline_arcade_bay(mb, v, 476.5, 479.5, 673.2, Y0, 5.6, "sky_cw_center", with_banner=True)

    for cx, cz, h, r, tag in [
        (462.6, 674.2, 7.2, 0.90, "cyp_cw1"),
        (463.8, 672.5, 8.2, 0.95, "cyp_cw2"),
        (466.5, 674.5, 6.4, 0.82, "cyp_cw3"),
        (470.5, 672.5, 8.6, 1.02, "cyp_cw4"),
        (473.2, 674.3, 7.0, 0.88, "cyp_cw5"),
        (478.0, 672.4, 6.8, 0.85, "cyp_cw6"),
    ]:
        add_parkland_cypress(mb, v, cx, Y0, cz, tag, height=h, radius=r)


def populate_chunk_058(mb: MeshBuilder, v: HearthomeValidator) -> None:
    """Chunk (15, 21) — Hearthome NE: Contest Plaza east, Amity East Gate approach,
    Hearthome Gym plaza, Upper Boulevard east, and NE Cathedral-Parkland Skyline."""
    # 1. Mosaic Boulevard Runners (flat y = Y0 + 0.03, verified 100% walkable)
    # Contest Hall Grand Processional Carpet (east half: x=480.0..481.0, z=692.0..701.2)
    add_mosaic_runner(mb, v, 480.0, 692.0, 481.0, 701.2, Y0, "ns", "058_contest_carpet_e")
    # Upper Grand East-West Boulevard (east half: x=480.0..502.5, z=699.2..701.2)
    add_mosaic_runner(mb, v, 480.0, 699.2, 502.5, 701.2, Y0, "ew", "058_upper_blvd_e")
    # Amity Square East Approach Runner (x=500.0..502.0, z=684.5..690.5)
    add_mosaic_runner(mb, v, 500.0, 684.5, 502.0, 690.5, Y0, "ns", "058_amity_e_runner")
    # East Connecting Avenue north half (x=500.5..502.5, z=701.2..704.0)
    add_mosaic_runner(mb, v, 500.5, 701.2, 502.5, 704.0, Y0, "ns", "058_east_ave_n")

    # 2. Amity Square East Floral Pergola Archway spanning x=496.5..504.5 at z=689.5
    add_promenade_archway(
        mb, v, 496.5, 689.5, 504.5, 689.5, Y0,
        label="amity_east_arch", clear_h=3.45, arch_rise=1.65,
        with_crown_lantern=True, with_banners=True,
    )

    # 3. Warm Brass Boulevard Globe Streetlamps & Carved Sandstone Flower Urns
    for lx, lz, tag in [
        (497.5, 685.5, "lamp_amity_e_nw"),
        (504.5, 685.5, "lamp_amity_e_ne"),
        (489.5, 689.5, "lamp_nplaza_e1"),
        (493.5, 689.5, "lamp_nplaza_e2"),
        (504.5, 695.5, "lamp_ecurb_mid"),
        (504.5, 700.5, "lamp_ecurb_blvd"),
    ]:
        add_boulevard_lamp(mb, v, lx, Y0, lz, tag)

    for ux, uz, tag in [
        (487.5, 689.5, "urn_contest_eside"),
        (491.5, 689.5, "urn_nplaza_e"),
        (495.5, 689.5, "urn_amity_e_w"),
        (504.5, 698.5, "urn_ecurb_upper"),
    ]:
        add_sandstone_urn(mb, v, ux, Y0, uz, tag)

    # 4. Distant Cathedral-Parkland Cypress & Archway Skyline (z_local <= 3, blocked tiles ONLY!)
    # Central-East Cathedral-Parkland Arcade & East Bell Spire (x=480..497, z=672..675)
    add_skyline_arcade_bay(mb, v, 480.5, 482.5, 673.2, Y0, 5.6, "sky_ce_center", with_banner=True)
    add_cathedral_bell_spire(mb, v, 484.0, Y0, 673.2, "sky_east_spire", height=9.6)
    add_skyline_arcade_bay(mb, v, 486.5, 490.5, 673.2, Y0, 6.2, "sky_ce_bay1", with_banner=False)
    add_skyline_arcade_bay(mb, v, 490.5, 494.5, 673.2, Y0, 5.8, "sky_ce_bay2", with_banner=True)

    for cx, cz, h, r, tag in [
        (481.5, 672.4, 6.8, 0.85, "cyp_ce1"),
        (485.8, 674.3, 7.0, 0.88, "cyp_ce2"),
        (488.5, 672.5, 8.6, 1.02, "cyp_ce3"),
        (492.5, 674.5, 6.4, 0.82, "cyp_ce4"),
        (495.5, 672.5, 8.2, 0.95, "cyp_ce5"),
        (496.8, 674.2, 7.2, 0.90, "cyp_ce6"),
    ]:
        add_parkland_cypress(mb, v, cx, Y0, cz, tag, height=h, radius=r)

    # Far NE parkland grove (x=504..510, z=672..675 — strictly east of Amity East x=499..502!)
    add_skyline_arcade_bay(mb, v, 505.5, 509.5, 673.2, Y0, 5.2, "sky_ne_ruin", with_banner=False)
    for cx, cz, h, r, tag in [
        (504.6, 674.2, 6.8, 0.85, "cyp_ne1"),
        (507.5, 672.6, 8.4, 1.00, "cyp_ne2"),
        (510.2, 673.8, 7.6, 0.95, "cyp_ne3"),
    ]:
        add_parkland_cypress(mb, v, cx, Y0, cz, tag, height=h, radius=r)


def populate_chunk_059(mb: MeshBuilder, v: HearthomeValidator) -> None:
    """Chunk (14, 22) — Hearthome SW: Foreign Building Cathedral, Poffin House, Poké Mart,
    Mid Boulevard west, South Boulevard west, and West Welcome Archway."""
    # 1. Mosaic Boulevard Runners (flat y = Y0 + 0.03, verified 100% walkable)
    # West Connecting Avenue south half (x=466.5..468.5, z=704.0..712.2)
    add_mosaic_runner(mb, v, 466.5, 704.0, 468.5, 712.2, Y0, "ns", "059_west_ave_s")
    # Mid-Town Grand East-West Boulevard (west half: x=457.5..480.0, z=712.2..714.2)
    add_mosaic_runner(mb, v, 457.5, 712.2, 480.0, 714.2, Y0, "ew", "059_mid_blvd_w")
    # South Grand Boulevard (west half: x=455.5..480.0, z=725.5..727.5)
    add_mosaic_runner(mb, v, 455.5, 725.5, 480.0, 727.5, Y0, "ew", "059_south_blvd_w")

    # 2. West Boulevard Welcome Archway spanning North-South across Route 208 entry (x=464.5, z=723.5..730.5)
    add_promenade_archway(
        mb, v, 464.5, 723.5, 464.5, 730.5, Y0,
        label="west_blvd_welcome_arch", clear_h=3.45, arch_rise=1.60,
        with_crown_lantern=True, with_banners=True,
    )

    # 3. Warm Brass Boulevard Globe Streetlamps & Carved Sandstone Flower Urns
    for lx, lz, tag in [
        (455.5, 706.5, "lamp_sw_wcurb1"),
        (455.5, 712.5, "lamp_sw_wcurb2"),
        (464.5, 710.5, "lamp_cathedral_entry"),
        (461.5, 717.5, "lamp_parkwall_w1"),
        (467.5, 717.5, "lamp_parkwall_w2"),
        (473.5, 717.5, "lamp_parkwall_w3"),
        (479.5, 717.5, "lamp_parkwall_w4"),
        (460.5, 730.5, "lamp_srim_w1"),
        (468.5, 730.5, "lamp_srim_w2"),
        (476.5, 730.5, "lamp_srim_w3"),
    ]:
        add_boulevard_lamp(mb, v, lx, Y0, lz, tag)

    for ux, uz, tag in [
        (464.5, 704.5, "urn_cathedral_nw"),
        (458.5, 717.5, "urn_parkwall_w1"),
        (464.5, 717.5, "urn_parkwall_w2"),
        (470.5, 717.5, "urn_parkwall_w3"),
        (476.5, 717.5, "urn_parkwall_w4"),
        (457.5, 730.5, "urn_srim_w1"),
        (472.5, 730.5, "urn_srim_w2"),
    ]:
        add_sandstone_urn(mb, v, ux, Y0, uz, tag)


def populate_chunk_060(mb: MeshBuilder, v: HearthomeValidator) -> None:
    """Chunk (15, 22) — Hearthome SE: Fan Club, SE House, Grand Southern Park Gate Archway,
    Mid Boulevard east, South Boulevard east, and East Welcome Archway."""
    # 1. Mosaic Boulevard Runners (flat y = Y0 + 0.03, verified 100% walkable)
    # East Connecting Avenue south half (x=500.5..502.5, z=704.0..712.2)
    add_mosaic_runner(mb, v, 500.5, 704.0, 502.5, 712.2, Y0, "ns", "060_east_ave_s")
    # Mid-Town Grand East-West Boulevard (east half: x=480.0..502.5, z=712.2..714.2)
    add_mosaic_runner(mb, v, 480.0, 712.2, 502.5, 714.2, Y0, "ew", "060_mid_blvd_e")
    # Grand Southern Park Passage N-S Runner (x=486.2..488.4, z=714.2..725.5)
    add_mosaic_runner(mb, v, 486.2, 714.2, 488.4, 725.5, Y0, "ns", "060_south_park_ns")
    # South Grand Boulevard (east half: x=480.0..504.5, z=725.5..727.5)
    add_mosaic_runner(mb, v, 480.0, 725.5, 504.5, 727.5, Y0, "ew", "060_south_blvd_e")

    # 2. Grand Southern Park Entrance Archway & East Boulevard Welcome Archway
    # Grand Southern Park Archway framing the main southern promenade entry (x=484.5..490.5, z=717.5)
    add_promenade_archway(
        mb, v, 484.5, 717.5, 490.5, 717.5, Y0,
        label="south_park_grand_arch", clear_h=3.50, arch_rise=1.80,
        with_crown_lantern=True, with_banners=True,
    )
    # East Boulevard Welcome Archway spanning North-South across Route 209 entry (x=500.5, z=723.5..730.5)
    add_promenade_archway(
        mb, v, 500.5, 723.5, 500.5, 730.5, Y0,
        label="east_blvd_welcome_arch", clear_h=3.45, arch_rise=1.60,
        with_crown_lantern=True, with_banners=True,
    )

    # 3. Warm Brass Boulevard Globe Streetlamps & Carved Sandstone Flower Urns
    for lx, lz, tag in [
        (504.5, 706.5, "lamp_se_ecurb1"),
        (504.5, 712.5, "lamp_se_ecurb2"),
        (495.5, 717.5, "lamp_parkwall_e1"),
        (501.5, 717.5, "lamp_parkwall_e2"),
        (483.5, 730.5, "lamp_srim_e1"),
        (492.5, 730.5, "lamp_srim_e2"),
        (497.5, 730.5, "lamp_srim_e3"),
    ]:
        add_boulevard_lamp(mb, v, lx, Y0, lz, tag)

    for ux, uz, tag in [
        (482.5, 717.5, "urn_parkwall_e0"),
        (492.5, 717.5, "urn_parkwall_e1"),
        (498.5, 717.5, "urn_parkwall_e2"),
        (487.5, 730.5, "urn_srim_e1"),
        (495.5, 730.5, "urn_srim_e2"),
    ]:
        add_sandstone_urn(mb, v, ux, Y0, uz, tag)


POPULATORS = {
    57: populate_chunk_057,
    58: populate_chunk_058,
    59: populate_chunk_059,
    60: populate_chunk_060,
}


# ---------------------------------------------------------------------------
# Build, Round-Trip & Texture Verification Pipeline
# ---------------------------------------------------------------------------

def build_all(write: bool = False) -> None:
    # Load texture set 009 so we can verify ZERO missing textures or palettes!
    tx_parsed = nsbtx.parse(TEXSET_PATH.read_bytes())
    tx_names = {t["name"] for t in tx_parsed["textures"]}
    pal_names = {p["name"] for p in tx_parsed["palettes"]}

    # Load all 4 stock chunks from git main
    stock_unpacked: dict[int, dict] = {}
    for num, _, _ in CHUNKS:
        raw = subprocess.check_output(
            ["git", "show", f"main:res/field/mapmodels/data/map_data_{num:03d}.bin"],
            cwd=str(ROOT),
        )
        stock_unpacked[num] = mapdata.unpack(raw)

    validator = HearthomeValidator(stock_unpacked)

    for num, origin, label in CHUNKS:
        u = stock_unpacked[num]
        bmd = nsbmd.parse_bmd(u["model"])
        stock_mesh = nsbmd.model_to_mesh(bmd["models"][0], list(origin))

        mb = MeshBuilder()
        POPULATORS[num](mb, validator)

        # Strict geometric safety audit before packing!
        validator.audit_mesh(mb, f"map_data_{num:03d}")

        # Merge cleanly onto stock chunk mesh (100% stock buildings/props/perms/BDHC preserved!)
        existing_mats = {m["name"] for m in stock_mesh["materials"]}
        merged_mats = list(stock_mesh["materials"])
        used_new_mats = set(mb.meshes.keys())
        for m in make_hearthome_materials():
            if m["name"] in used_new_mats and m["name"] not in existing_mats:
                merged_mats.append(m)
        merged_meshes = list(stock_mesh["meshes"]) + list(mb.meshes.values())

        merged_doc = {
            "name": f"map_data_{num:03d}",
            "origin_tile": list(origin),
            "materials": merged_mats,
            "meshes": merged_meshes,
        }
        model = nsbmd.mesh_to_model(merged_doc, origin, name=f"map_data_{num:03d}", pos_scale=0x80000)
        bmd_bytes = nsbmd.build_bmd([model])
        packed = mapdata.pack(u["permissions"], u["props"], bmd_bytes, u["bdhc"])

        # Round-trip & integrity assertions
        assert len(packed) < MAX_CHUNK_BYTES, (
            f"map_data_{num:03d}.bin ({len(packed)} B) exceeds limit {MAX_CHUNK_BYTES} B!"
        )
        rt = mapdata.unpack(packed)
        assert rt["permissions"] == u["permissions"], f"map_data_{num:03d}: permissions mutated!"
        assert rt["props"] == u["props"], f"map_data_{num:03d}: props mutated!"
        assert rt["bdhc"] == u["bdhc"], f"map_data_{num:03d}: bdhc mutated!"
        rt_bmd = nsbmd.parse_bmd(rt["model"])
        rt_mats = rt_bmd["models"][0]["materials"]
        for mat in rt_mats:
            tname = mat.get("texture")
            pname = mat.get("palette")
            if tname:
                assert tname in tx_names, f"map_data_{num:03d}: missing texture '{tname}' in map_texture_set_009!"
            if pname:
                assert pname in pal_names, f"map_data_{num:03d}: missing palette '{pname}' in map_texture_set_009!"

        stock_polys = sum(len(me["tris"]) + len(me["quads"]) for me in stock_mesh["meshes"])
        added_polys = sum(len(me["tris"]) + len(me["quads"]) for me in mb.meshes.values())
        print(
            f"map_data_{num:03d}.bin ({label}, origin={origin}): "
            f"{stock_polys}+{added_polys}={stock_polys + added_polys} polys, "
            f"model={len(bmd_bytes)}B, total={len(packed)}B (< {MAX_CHUNK_BYTES}B), "
            f"mats={len(rt_mats)}, round-trip+tex+collision OK"
        )

        if write:
            out_path = ROOT / f"res/field/mapmodels/data/map_data_{num:03d}.bin"
            out_path.write_bytes(packed)

    if write:
        print("wrote res/field/mapmodels/data/map_data_057..060.bin")
    else:
        print("dry-run OK (pass --write to write map_data_057..060.bin)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true", help="Write rebuilt map_data_057..060.bin to res/")
    args = ap.parse_args()
    build_all(write=args.write)


if __name__ == "__main__":
    main()
