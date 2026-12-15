#!/usr/bin/env python3
"""Build Canalave City Tier 2 Mid-Town Overhaul layered onto `map_data_048.bin`
(chunk (1, 22): x in [32, 64), z in [704, 736)):

  1. Working Canal Life (central Garius Canal water & embankment curbs, z=710..735):
     - 2 detailed weathered wooden fishing skiffs / canal barges (cn_wood hull,
       bow/stern ribs, cargo crates cn_cargo, mast & rigging, warm bow lantern cn_lamp)
       moored north & south of the Garius Drawbridge (never intersecting z=722..728)
     - 3 overhead nautical signal-flag bunting lines (cn_bunting, cull="none", y >= 4.0)
       strung between steel quay posts on blocked embankments
     - Cast-iron quay railings (cn_truss) and stone/steel mooring bollards (cn_stone + cn_steel)
       along unrailed blocked canal curb tiles

  2. Byron's Steel-Forge Gym Plaza (around Gym warp (39, 731)):
     - Driftveil/Clay-inspired riveted steel I-beam & X-truss archway (cn_steel + cn_truss)
       spanning overhead at y >= 3.45 from blocked flanking tiles (37,731) & (41,731)
     - 2 glowing Steel-Forge Furnace Braziers (cn_stone + cn_steel + emissive cn_forge)
       on blocked flanking tiles (36,731) & (42,731)
     - Industrial steel anvil / girder totems & north forge fence on blocked tiles (36..42, 727)

  3. Canalave Library Scholar's Courtyard (around Library warp (37, 718) & West Terrace):
     - Wrought-iron & ivy Scholar's Reading Pergola (cn_stone plinths + cn_steel/cn_truss
       frame on blocked edges (34,721..722) & (42,721..722) + lush draped cn_ivy canopy
       at y >= 3.35)
     - Carved sandstone scholar plinths / celestial globes (cn_plaza/cn_stone/cn_steel)
       on blocked West Terrace & Courtyard edge tiles
     - Warm amber reading streetlamps (cn_lamp) framing the West Library Plaza

  4. Eerie Darkrai / Harbor Inn Corner (around Harbor Inn warp (58, 713)):
     - Weathered dark-timber porch canopy overhang (cn_wood at y >= 3.25) anchored on
       blocked flanking tiles (56,713) & (61,713)
     - Slightly crooked wrought-iron picket accents (cn_truss + canted cn_steel posts)
       on blocked flanking alley tiles (56,710..713) & (61,713)
     - Distinct dim pale-cyan / indigo twilight lanterns (emissive cn_darklamp) mounted
       on wrought-iron posts beside the Inn door on blocked (57,713) & (61,713)

Always seeds cleanly from `git show e177e84ad3:res/field/mapmodels/data/map_data_048.bin`
(Phase 3a Skybridge baseline) so re-runs are 100% deterministic and idempotent while
preserving 100% of North Overlook, Gatehouse, Skybridge ramps, East Brick Promenade,
West Library Terrace, Garius Bridge lamps, stock buildings, props, warps, NPCs, BDHC,
and permissions byte-for-byte.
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
sys.path.insert(0, str(ROOT / "tools/canalave"))

import mapdata  # noqa: E402
import nsbmd  # noqa: E402
import nsbtx  # noqa: E402
from build_canalave import MeshBuilder, add_harbor_lamp, build_chunk_048  # noqa: E402

MAP048_REL = "res/field/mapmodels/data/map_data_048.bin"
MAP048_PATH = ROOT / MAP048_REL
TEXSET_PATH = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_015.nsbtx"
EVENTS_PATH = ROOT / "res/field/maps/canalave_city/events.json"

CH048_ORIGIN = (1, 22)  # x in [32, 64), z in [704, 736)
MAX_FILE_BYTES = 200 * 1024


# ---------------------------------------------------------------------------
# Extra Materials Needed Beyond Baseline map_data_048
# ---------------------------------------------------------------------------

def make_extra_materials() -> list[dict]:
    def lit_mat(
        name: str,
        tex: str,
        size: list[int],
        cull: str = "back",
        c0: bool = False,
    ) -> dict:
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

    def emissive_mat(
        name: str,
        tex: str,
        size: list[int],
        cull: str = "none",
    ) -> dict:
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
        lit_mat("cn_truss", "cn_truss", [32, 32], cull="none", c0=True),
        lit_mat("cn_cable", "cn_cable", [16, 16], cull="none", c0=False),
        lit_mat("cn_bunting", "cn_bunting", [32, 32], cull="none", c0=True),
        lit_mat("cn_ivy", "cn_ivy", [32, 32], cull="none", c0=True),
        lit_mat("cn_cargo", "cn_cargo", [32, 32], cull="back", c0=False),
        emissive_mat("cn_forge", "cn_forge", [32, 32], cull="none"),
        emissive_mat("cn_darklamp", "cn_darklamp", [32, 32], cull="none"),
    ]


# ---------------------------------------------------------------------------
# 1. Working Canal Life Prefabs
# ---------------------------------------------------------------------------

def add_canal_skiff(
    mb: MeshBuilder,
    cx: float,
    cz: float,
    length: float = 4.0,
    beam: float = 1.46,
    bow_dir: int = -1,  # -1 = bow faces North (-Z), +1 = bow faces South (+Z)
    moor_pt: tuple[float, float, float] | None = None,
) -> None:
    """Detailed weathered wooden fishing skiff / canal barge floating at water y=-0.50:
    tapered hull, recessed plank deck, raised gunwales, 3 structural ribs/thwarts,
    coiled cargo crates (cn_cargo), mast + cross-spar + stays, and warm bow lantern (cn_lamp)."""
    y_keel = -0.56
    y_deck = -0.20
    y_gun = 0.16
    hw = beam * 0.5
    hl = length * 0.5
    z_stern = cz - bow_dir * hl
    z_bow_shoulder = cz + bow_dir * (hl - 0.95)
    z_bow_tip = cz + bow_dir * hl

    za_body = min(z_stern, z_bow_shoulder)
    zb_body = max(z_stern, z_bow_shoulder)

    # 1. Recessed wooden plank deck (midship + stern)
    mb.box("cn_wood", cx - hw + 0.12, y_keel, za_body + 0.08,
           cx + hw - 0.12, y_deck, zb_body - 0.08, uv_scale=0.6, faces="top")

    # 2. Raised port & starboard gunwale walls + transom stern
    wall_t = 0.13
    mb.box("cn_wood", cx - hw, y_keel, za_body, cx - hw + wall_t, y_gun, zb_body, uv_scale=0.6)
    mb.box("cn_wood", cx + hw - wall_t, y_keel, za_body, cx + hw, y_gun, zb_body, uv_scale=0.6)
    # Transom stern wall
    if bow_dir == -1:
        mb.box("cn_wood", cx - hw, y_keel, z_stern - 0.14, cx + hw, y_gun + 0.06, z_stern, uv_scale=0.6)
    else:
        mb.box("cn_wood", cx - hw, y_keel, z_stern, cx + hw, y_gun + 0.06, z_stern + 0.14, uv_scale=0.6)

    # 3. Pointed tapered bow prow (2 angled outer hull cheeks + foredeck triangle + stempost)
    y_bow_top = y_gun + 0.14
    p_bl_bot = (cx - hw, y_keel, z_bow_shoulder)
    p_br_bot = (cx + hw, y_keel, z_bow_shoulder)
    p_tip_bot = (cx, y_keel + 0.08, z_bow_tip)
    p_bl_top = (cx - hw, y_gun, z_bow_shoulder)
    p_br_top = (cx + hw, y_gun, z_bow_shoulder)
    p_tip_top = (cx, y_bow_top, z_bow_tip)

    uv_q = [(0.0, 0.8), (0.8, 0.8), (0.8, 0.0), (0.0, 0.0)]
    uv_t = [(0.0, 0.8), (0.8, 0.8), (0.4, 0.0)]
    if bow_dir == -1:
        # Outward CCW normals for north-pointing bow
        mb.quad("cn_wood", p_tip_bot, p_bl_bot, p_bl_top, p_tip_top, uv_q)
        mb.quad("cn_wood", p_br_bot, p_tip_bot, p_tip_top, p_br_top, uv_q)
        mb.tri("cn_wood", p_bl_top, p_br_top, p_tip_top, uv_t)
    else:
        # Outward CCW normals for south-pointing bow
        mb.quad("cn_wood", p_bl_bot, p_tip_bot, p_tip_top, p_bl_top, uv_q)
        mb.quad("cn_wood", p_tip_bot, p_br_bot, p_br_top, p_tip_top, uv_q)
        mb.tri("cn_wood", p_br_top, p_bl_top, p_tip_top, uv_t)
    # Iron-shod stempost nose
    mb.box("cn_steel", cx - 0.07, y_keel + 0.05, z_bow_tip - 0.07,
           cx + 0.07, y_bow_top + 0.10, z_bow_tip + 0.07, uv_scale=1.0)

    # 4. Transverse bow / midship / stern wooden ribs & thwart benches
    for frac in (-0.52, -0.04, 0.36):
        rz = cz + bow_dir * (hl * frac)
        mb.box("cn_wood", cx - hw + 0.10, y_deck, rz - 0.10,
               cx + hw - 0.10, y_deck + 0.22, rz + 0.10, uv_scale=0.8)

    # 5. Coiled maritime cargo crates (cn_cargo) nested aft-midship
    z_cargo = cz - bow_dir * (hl * 0.32)
    mb.box("cn_cargo", cx - 0.44, y_deck, z_cargo - 0.36,
           cx + 0.16, y_deck + 0.56, z_cargo + 0.24, uv_rect=(0.0, 0.0, 1.0, 1.0))
    mb.box("cn_cargo", cx + 0.06, y_deck, z_cargo + 0.08,
           cx + 0.48, y_deck + 0.42, z_cargo + 0.50, uv_rect=(0.0, 0.0, 1.0, 1.0))
    # Small top crate stacked diagonally-offset on primary crate
    mb.box("cn_cargo", cx - 0.34, y_deck + 0.56, z_cargo - 0.26,
           cx + 0.04, y_deck + 0.88, z_cargo + 0.12, uv_rect=(0.0, 0.0, 1.0, 1.0))

    # 6. Sturdy wooden mast + iron collar + cross-spar boom + rigging stays
    z_mast = cz + bow_dir * (hl * 0.16)
    mast_top = 2.18
    mb.box("cn_steel", cx - 0.13, y_deck, z_mast - 0.13,
           cx + 0.13, y_deck + 0.26, z_mast + 0.13, uv_scale=1.0)
    mb.box("cn_wood", cx - 0.08, y_deck + 0.24, z_mast - 0.08,
           cx + 0.08, mast_top, z_mast + 0.08, uv_scale=0.8)
    # Cross-spar boom angled slightly
    mb.beam("cn_wood", (cx - 0.58, 1.58, z_mast - bow_dir * 0.06),
            (cx + 0.58, 1.66, z_mast + bow_dir * 0.06), 0.055, uv_scale=1.0)
    # Masthead iron cap
    mb.box("cn_steel", cx - 0.10, mast_top, z_mast - 0.10,
           cx + 0.10, mast_top + 0.10, z_mast + 0.10, uv_scale=1.0)
    # Fore & aft rope stays (cn_cable)
    mb.beam("cn_cable", (cx, mast_top - 0.08, z_mast),
            (cx, y_bow_top + 0.06, z_bow_tip), 0.025, uv_scale=2.0)
    mb.beam("cn_cable", (cx, mast_top - 0.18, z_mast),
            (cx - hw + 0.08, y_gun, z_stern), 0.022, uv_scale=2.0)
    mb.beam("cn_cable", (cx, mast_top - 0.18, z_mast),
            (cx + hw - 0.08, y_gun, z_stern), 0.022, uv_scale=2.0)

    # 7. Warm glowing bow lantern (emissive cn_lamp) on iron bowsprit post
    z_lp = z_bow_tip - bow_dir * 0.22
    y_lp0 = y_bow_top
    mb.box("cn_steel", cx - 0.05, y_lp0, z_lp - 0.05,
           cx + 0.05, y_lp0 + 0.62, z_lp + 0.05, uv_scale=1.0)
    mb.box("cn_steel", cx - 0.14, y_lp0 + 0.56, z_lp - 0.14,
           cx + 0.14, y_lp0 + 0.63, z_lp + 0.14, uv_scale=1.0)
    mb.box("cn_lamp", cx - 0.13, y_lp0 + 0.63, z_lp - 0.13,
           cx + 0.13, y_lp0 + 0.96, z_lp + 0.13,
           faces="south,north,west,east", uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 240, 185))
    mb.pyramid("cn_steel", cx, y_lp0 + 0.96, z_lp, 0.17, 0.17, 0.18)

    # 8. Mooring hawser tying skiff bow cleat to adjacent quay bollard
    if moor_pt is not None:
        mb.beam("cn_cable", (cx, y_bow_top + 0.04, z_bow_tip - bow_dir * 0.12),
                moor_pt, 0.032, uv_scale=2.5)


def add_bunting_line(
    mb: MeshBuilder,
    x0: float,
    x1: float,
    z: float,
    y_post_top: float = 4.92,
    y_sag_min: float = 4.08,
    ribbon_h: float = 0.48,
    segments: int = 8,
) -> None:
    """Tall riveted steel quay posts on blocked embankments + catenary nautical
    signal-flag bunting line (cn_bunting, double-sided cutout, strictly y >= 4.0)."""
    # Steel quay posts at x0 and x1
    for px in (x0, x1):
        mb.box("cn_stone", px - 0.17, 0.0, z - 0.17, px + 0.17, 0.30, z + 0.17, uv_scale=1.0)
        mb.box("cn_steel", px - 0.08, 0.30, z - 0.08, px + 0.08, y_post_top, z + 0.08, uv_scale=1.0)
        mb.box("cn_steel", px - 0.14, y_post_top - 0.10, z - 0.14,
               px + 0.14, y_post_top + 0.04, z + 0.14, uv_scale=1.0)
        mb.pyramid("cn_steel", px, y_post_top + 0.04, z, 0.13, 0.13, 0.18)

    # Catenary bunting ribbon (bottom edge strictly >= y_sag_min >= 4.0!)
    y_top_end = y_post_top - 0.12
    y_top_mid = y_sag_min + ribbon_h
    mid_x = 0.5 * (x0 + x1)
    half_w = 0.5 * abs(x1 - x0)

    def top_y(x: float) -> float:
        t = (x - mid_x) / half_w
        return y_top_mid + (y_top_end - y_top_mid) * (t * t)

    for i in range(segments):
        xa = x0 + (x1 - x0) * (i / segments)
        xb = x0 + (x1 - x0) * ((i + 1) / segments)
        ya_top = top_y(xa)
        yb_top = top_y(xb)
        ya_bot = ya_top - ribbon_h
        yb_bot = yb_top - ribbon_h
        # 1.0 UV repeat per segment = 4 crisp nautical pennants per segment
        mb.quad(
            "cn_bunting",
            (xa, ya_bot, z),
            (xb, yb_bot, z),
            (xb, yb_top, z),
            (xa, ya_top, z),
            [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)],
        )


def add_quay_railing(
    mb: MeshBuilder,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    y0: float = 0.0,
    height: float = 0.78,
) -> None:
    """Crisp cast-iron lattice quay railing (cn_truss cutout panel + cn_steel handrail & posts)."""
    dx, dz = x1 - x0, z1 - z0
    ln = math.hypot(dx, dz)
    if ln < 0.1:
        return
    if abs(dz) < 0.01:
        xa, xb = min(x0, x1), max(x0, x1)
        mb.quad("cn_truss",
                (xa, y0 + 0.06, z0), (xb, y0 + 0.06, z0),
                (xb, y0 + height - 0.06, z0), (xa, y0 + height - 0.06, z0),
                [(0.0, 1.0), (max(0.5, (xb - xa) * 0.75), 1.0),
                 (max(0.5, (xb - xa) * 0.75), 0.0), (0.0, 0.0)])
        mb.box("cn_steel", xa, y0 + height - 0.08, z0 - 0.06,
               xb, y0 + height, z0 + 0.06, uv_scale=1.0)
        for px in (xa, xb):
            mb.box("cn_steel", px - 0.08, y0, z0 - 0.08, px + 0.08, y0 + height + 0.06, z0 + 0.08, uv_scale=1.0)
    else:
        za, zb = min(z0, z1), max(z0, z1)
        mb.quad("cn_truss",
                (x0, y0 + 0.06, za), (x0, y0 + 0.06, zb),
                (x0, y0 + height - 0.06, zb), (x0, y0 + height - 0.06, za),
                [(0.0, 1.0), (max(0.5, (zb - za) * 0.75), 1.0),
                 (max(0.5, (zb - za) * 0.75), 0.0), (0.0, 0.0)])
        mb.box("cn_steel", x0 - 0.06, y0 + height - 0.08, za,
               x0 + 0.06, y0 + height, zb, uv_scale=1.0)
        n_posts = max(1, int(round((zb - za) / 1.5)))
        for i in range(n_posts + 1):
            pz = za + (zb - za) * (i / n_posts)
            r = 0.085 if i in (0, n_posts) else 0.065
            mb.box("cn_steel", x0 - r, y0, pz - r, x0 + r, y0 + height + 0.06, pz + r, uv_scale=1.0)


def add_mooring_bollard(mb: MeshBuilder, cx: float, cz: float, y0: float = 0.0) -> None:
    """Maritime stone plinth + riveted cast-iron mushroom mooring bollard."""
    mb.box("cn_stone", cx - 0.22, y0, cz - 0.22, cx + 0.22, y0 + 0.22, cz + 0.22, uv_scale=1.0)
    mb.box("cn_steel", cx - 0.13, y0 + 0.22, cz - 0.13, cx + 0.13, y0 + 0.56, cz + 0.13, uv_scale=1.0)
    mb.box("cn_steel", cx - 0.19, y0 + 0.52, cz - 0.19, cx + 0.19, y0 + 0.66, cz + 0.19, uv_scale=1.0)


def build_canal_life(mb: MeshBuilder) -> None:
    """Deliverable 1: Working Canal Life (z=710..735)."""
    # A. North canal stone quay aprons extending seawalls north of stock railing (z=709..714.3)
    # West quay apron on blocked (42..43, 710..714) & east quay apron on blocked (50..51, 709..714)
    mb.box("cn_stone", 42.45, -0.60, 710.0, 44.0, 0.0, 714.30, uv_scale=0.5, faces="top,north,east")
    mb.box("cn_stone", 50.0, -0.60, 709.0, 51.05, 0.0, 714.30, uv_scale=0.5, faces="top,north,west")

    # B. Cast-iron quay railings (cn_truss) along blocked canal curb tiles without stock railings
    # North-west & north-east quay wall edges (z=710.1..714.1)
    add_quay_railing(mb, 43.82, 710.15, 43.82, 714.10, y0=0.0, height=0.76)
    add_quay_railing(mb, 50.18, 710.15, 50.18, 714.10, y0=0.0, height=0.76)
    # Short north-cap returns
    add_quay_railing(mb, 42.65, 710.15, 43.82, 710.15, y0=0.0, height=0.76)
    add_quay_railing(mb, 50.18, 710.15, 50.95, 710.15, y0=0.0, height=0.76)
    # Note: (51, 728) sits directly beneath the SE drawbridge diagonal steel brace;
    # leave clear so ironwork never tangles with the bridge anchor.

    # C. Stone + Steel Mooring Bollards on blocked canal curb tiles (clear of stock railings/lamps)
    bollard_spots = [
        (43.45, 710.85),  # NW quay north
        (43.45, 713.35),  # NW quay mid
        (43.92, 715.80),  # West quay cleat for Skiff 1 bow line (water-edge lip of blocked (43,715))
        (43.45, 720.20),  # West quay north of bridge (in gap south of stock lamp 719.5)
        (50.55, 710.85),  # NE quay north
        (50.55, 713.35),  # NE quay mid
        (50.55, 720.20),  # East quay north of bridge
        (43.45, 728.25),  # SW quay south of bridge (strictly inside blocked (43,728))
        (50.08, 730.60),  # East quay cleat for Skiff 2 stern/bow line (water-edge lip of blocked (50,730))
        (43.45, 734.78),  # SW quay south end
        (50.55, 734.78),  # SE quay south end
    ]
    for bx, bz in bollard_spots:
        add_mooring_bollard(mb, bx, bz, y0=0.0)

    # D. 2 Detailed Weathered Wooden Fishing Skiffs / Canal Barges
    # Skiff 1: North of Garius Drawbridge (blocked water x=44..49, z=715..720), tucked along West quay
    add_canal_skiff(
        mb,
        cx=45.05,
        cz=717.45,
        length=4.10,
        beam=1.46,
        bow_dir=-1,  # bow pointing North
        moor_pt=(43.92, 0.42, 715.80),
    )
    # Skiff 2: South of Garius Drawbridge (canal water x=44..49, z=730..734.4), tucked tightly along East quay
    # Keeps x=44.0..48.25 wide open and stays well clear of drawbridge (z<=728.75) & south lamps (z=735.5)
    add_canal_skiff(
        mb,
        cx=49.06,
        cz=732.15,
        length=4.00,
        beam=1.44,
        bow_dir=+1,  # bow pointing South
        moor_pt=(50.08, 0.42, 730.60),
    )

    # E. 3 Overhead Nautical Signal-Flag Bunting Lines (y >= 4.0, posts strictly on blocked tiles!)
    # Line 1: North harbor canal mouth (posts on blocked (43,712) & (50,712))
    add_bunting_line(mb, 43.35, 50.65, z=712.20, y_post_top=4.95, y_sag_min=4.12)
    # Line 2: North canal mid-span above Skiff 1 (posts on blocked (43,717) & (50,717))
    add_bunting_line(mb, 43.22, 50.78, z=717.45, y_post_top=4.92, y_sag_min=4.08)
    # Line 3: South canal mid-span above Skiff 2 (posts on blocked (43,731) & (50,731))
    add_bunting_line(mb, 43.22, 50.78, z=731.50, y_post_top=4.92, y_sag_min=4.08)


# ---------------------------------------------------------------------------
# 2. Byron's Steel-Forge Gym Plaza (around Gym warp (39, 731))
# ---------------------------------------------------------------------------

def add_forge_brazier(mb: MeshBuilder, cx: float, cz: float, y0: float = 0.0) -> None:
    """Glowing Steel-Forge Furnace Brazier: granite masonry plinth, riveted steel
    cradle & corner straps, and emissive molten orange-gold cn_forge ember basket."""
    # Stepped granite masonry pedestal
    mb.box("cn_stone", cx - 0.34, y0, cz - 0.24, cx + 0.34, y0 + 0.32, cz + 0.24, uv_scale=0.8)
    mb.box("cn_stone", cx - 0.28, y0 + 0.32, cz - 0.20, cx + 0.28, y0 + 0.62, cz + 0.20, uv_scale=0.8)
    # Riveted steel brazier collar & wide lip
    mb.box("cn_steel", cx - 0.36, y0 + 0.62, cz - 0.25, cx + 0.36, y0 + 0.78, cz + 0.25, uv_scale=1.0)
    # Molten glowing furnace grate basket (emissive cn_forge!)
    mb.box("cn_forge", cx - 0.28, y0 + 0.78, cz - 0.20, cx + 0.28, y0 + 1.42, cz + 0.20,
           faces="top,south,north,west,east", uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 228, 168))
    # Glowing ember coal mound crowning the brazier
    mb.pyramid("cn_forge", cx, y0 + 1.42, cz, 0.24, 0.17, 0.26,
               uv_rect=(0.18, 0.18, 0.82, 0.82), color=(255, 238, 185))
    # 4 vertical iron cage corner straps + top iron rim
    for sx in (-0.29, 0.29):
        for sz in (-0.21, 0.21):
            mb.box("cn_steel", cx + sx - 0.04, y0 + 0.76, cz + sz - 0.04,
                   cx + sx + 0.04, y0 + 1.48, cz + sz + 0.04, uv_scale=1.0)
    mb.box("cn_steel", cx - 0.33, y0 + 1.40, cz - 0.24, cx + 0.33, y0 + 1.49, cz + 0.24,
           faces="south,north,west,east", uv_scale=1.0)


def add_steel_anvil_totem(mb: MeshBuilder, cx: float, cz: float, y0: float = 0.0) -> None:
    """Industrial Byron Steel-Gym girder & blacksmith anvil totem on blocked tile."""
    # Stone anchor base
    mb.box("cn_stone", cx - 0.38, y0, cz - 0.32, cx + 0.38, y0 + 0.42, cz + 0.32, uv_scale=0.8)
    # Heavy riveted steel I-beam upright monolith behind anvil
    mb.box("cn_steel", cx - 0.26, y0 + 0.42, cz - 0.24, cx + 0.26, y0 + 2.15, cz - 0.02, uv_scale=0.8)
    mb.box("cn_steel", cx - 0.32, y0 + 2.05, cz - 0.28, cx + 0.32, y0 + 2.26, cz + 0.02, uv_scale=1.0)
    # Glowing forge slit accent near top of totem
    mb.box("cn_forge", cx - 0.16, y0 + 1.48, cz - 0.26, cx + 0.16, y0 + 1.88, cz + 0.01,
           faces="south,north,west,east", uv_rect=(0.1, 0.1, 0.9, 0.9), color=(255, 220, 150))
    # Sculpted steel blacksmith anvil silhouette resting on front ledge of stone block
    mb.box("cn_steel", cx - 0.20, y0 + 0.42, cz + 0.04, cx + 0.20, y0 + 0.74, cz + 0.26, uv_scale=1.0)
    mb.box("cn_steel", cx - 0.34, y0 + 0.74, cz + 0.02, cx + 0.34, y0 + 0.94, cz + 0.28, uv_scale=1.0)
    # Tapered anvil horn pointing east/west
    mb.pyramid("cn_steel", cx + 0.34, y0 + 0.78, cz + 0.15, 0.10, 0.10, 0.16)


def build_byron_gym_plaza(mb: MeshBuilder) -> None:
    """Deliverable 2: Byron's Steel-Forge Gym Plaza around warp (39, 731).
    Gym building prop_model_008 occupies x=[35.84,43.31], z=[728.0,731.38] (upper awning to z=732.0).
    Blocked flanking apron tiles: (36,731), (37,731), (41,731), (42,731).
    Blocked north boundary tiles: (36..42, 727).
    Door warp (39,731) and walkable street z>=732 remain 100% clear!"""
    # A. Driftveil/Clay-Inspired Riveted Steel I-Beam Archway
    # Twin riveted I-beam columns strictly inside blocked (37,731) & (41,731), z=[731.50..731.96]
    col_z = 731.74
    col_xs = (37.45, 41.55)
    for px in col_xs:
        # Granite anchor plinth
        mb.box("cn_stone", px - 0.28, 0.0, col_z - 0.22, px + 0.28, 0.48, col_z + 0.22, uv_scale=0.8)
        # Riveted steel I-beam shaft (flanges + central web) rising to y=4.35
        mb.box("cn_steel", px - 0.20, 0.48, col_z - 0.16, px + 0.20, 4.38, col_z + 0.16, uv_scale=0.6)
        mb.box("cn_steel", px - 0.25, 0.48, col_z - 0.18, px - 0.16, 4.38, col_z + 0.18, uv_scale=0.8)
        mb.box("cn_steel", px + 0.16, 0.48, col_z - 0.18, px + 0.25, 4.38, col_z + 0.18, uv_scale=0.8)
        # Mid-column riveted collar band
        mb.box("cn_steel", px - 0.29, 2.20, col_z - 0.21, px + 0.29, 2.42, col_z + 0.21, uv_scale=1.0)
        # Overhead cantilever corbel stepping forward to z=732.24 strictly at y >= 3.45!
        mb.box("cn_steel", px - 0.22, 3.54, col_z - 0.16, px + 0.22, 4.38, 732.42, uv_scale=0.6)
        mb.beam("cn_steel", (px, 3.54, col_z + 0.12), (px, 3.70, 732.36), 0.07, uv_scale=1.0)
        # Crown steel capital spire
        mb.box("cn_steel", px - 0.30, 4.38, col_z - 0.20, px + 0.30, 4.54, 732.46, uv_scale=0.8)

    # Overhead I-Beam + Open X-Truss Header Girder spanning x=37.20..41.80 at z=732.06..732.40, y >= 3.56!
    gx0, gx1 = 37.20, 41.80
    gz0, gz1 = 732.06, 732.40
    # Lower riveted steel flange (y=3.56..3.74)
    mb.box("cn_steel", gx0, 3.56, gz0, gx1, 3.74, gz1, uv_scale=0.6)
    # Upper riveted steel flange (y=4.20..4.38)
    mb.box("cn_steel", gx0, 4.20, gz0, gx1, 4.38, gz1, uv_scale=0.6)
    # Open X-braced steel truss web between flanges (front & back faces)
    mb.quad("cn_truss", (gx0 + 0.22, 3.74, gz1 - 0.02), (gx1 - 0.22, 3.74, gz1 - 0.02),
            (gx1 - 0.22, 4.20, gz1 - 0.02), (gx0 + 0.22, 4.20, gz1 - 0.02),
            [(0.0, 1.0), (2.5, 1.0), (2.5, 0.0), (0.0, 0.0)])
    mb.quad("cn_truss", (gx1 - 0.22, 3.74, gz0 + 0.02), (gx0 + 0.22, 3.74, gz0 + 0.02),
            (gx0 + 0.22, 4.20, gz0 + 0.02), (gx1 - 0.22, 4.20, gz0 + 0.02),
            [(0.0, 1.0), (2.5, 1.0), (2.5, 0.0), (0.0, 0.0)])
    # Diagonal steel knee-braces (staying strictly at y >= 3.45!)
    mb.beam("cn_steel", (37.55, 3.52, 732.22), (38.30, 3.68, 732.22), 0.065)
    mb.beam("cn_steel", (41.45, 3.52, 732.22), (40.70, 3.68, 732.22), 0.065)
    # Central Steel-Forge Crest Medallion crowning the archway over door center x=39.50
    mb.box("cn_steel", 38.88, 4.38, gz0 - 0.04, 40.12, 4.92, gz1 + 0.04, uv_scale=0.8)
    mb.box("cn_forge", 39.06, 4.48, gz0 - 0.06, 39.94, 4.82, gz1 + 0.06,
           faces="south,north", uv_rect=(0.05, 0.05, 0.95, 0.95), color=(255, 228, 165))
    mb.pyramid("cn_steel", 39.50, 4.92, 0.5 * (gz0 + gz1), 0.55, 0.20, 0.28)

    # B. 2 Glowing Steel-Forge Furnace Braziers on blocked (36, 731) & (42, 731)
    # Clear of Gym wall (z<=731.38) and Gym Signpost NPC on (36, 732)
    add_forge_brazier(mb, 36.52, 731.68, y0=0.0)
    add_forge_brazier(mb, 42.48, 731.68, y0=0.0)

    # C. Industrial Steel Anvil / Girder Totems & North Forge Rail on blocked (36..42, 727)
    add_steel_anvil_totem(mb, 36.50, 727.46, y0=0.0)
    add_steel_anvil_totem(mb, 42.50, 727.46, y0=0.0)
    # Riveted low girder rail tying the north Gym yard cleanly along blocked (37..41, 727)
    add_quay_railing(mb, 36.95, 727.46, 42.05, 727.46, y0=0.0, height=0.82)


# ---------------------------------------------------------------------------
# 3. Canalave Library Scholar's Courtyard (around Library warp (37, 718))
# ---------------------------------------------------------------------------

def add_scholar_globe_plinth(mb: MeshBuilder, cx: float, cz: float, y0: float = 0.0) -> None:
    """Carved sandstone scholar plinth topped with a brass/iron celestial astrolabe globe."""
    # Stepped classical sandstone pedestal (cn_stone + cn_plaza cap)
    mb.box("cn_stone", cx - 0.34, y0, cz - 0.34, cx + 0.34, y0 + 0.24, cz + 0.34, uv_scale=0.8)
    mb.box("cn_plaza", cx - 0.24, y0 + 0.24, cz - 0.24, cx + 0.24, y0 + 0.96, cz + 0.24, uv_scale=0.8)
    mb.box("cn_stone", cx - 0.32, y0 + 0.96, cz - 0.32, cx + 0.32, y0 + 1.12, cz + 0.32, uv_scale=0.8)
    # Wrought-iron astrolabe stand + stylized celestial globe (faceted stone sphere + meridian bands)
    mb.box("cn_steel", cx - 0.09, y0 + 1.12, cz - 0.09, cx + 0.09, y0 + 1.32, cz + 0.09, uv_scale=1.0)
    # Faceted globe core (cn_plaza)
    mb.box("cn_plaza", cx - 0.22, y0 + 1.32, cz - 0.22, cx + 0.22, y0 + 1.74, cz + 0.22, uv_scale=1.0)
    mb.pyramid("cn_plaza", cx, y0 + 1.74, cz, 0.20, 0.20, 0.14)
    # Crossed iron meridian rings embracing the globe
    mb.box("cn_steel", cx - 0.27, y0 + 1.49, cz - 0.27, cx + 0.27, y0 + 1.56, cz + 0.27, uv_scale=1.0)
    mb.box("cn_steel", cx - 0.04, y0 + 1.28, cz - 0.27, cx + 0.04, y0 + 1.80, cz + 0.27, uv_scale=1.0)
    mb.box("cn_steel", cx - 0.27, y0 + 1.28, cz - 0.04, cx + 0.27, y0 + 1.80, cz + 0.04, uv_scale=1.0)


def build_library_courtyard(mb: MeshBuilder) -> None:
    """Deliverable 3: Canalave Library Scholar's Courtyard (around (37, 718) & West Terrace).
    Preserves full walkable clearance for Library warp (37,718), Skybridge west ramp (x=36..38,z=704),
    Fountain prop_model_244 (x=33.1..34.9, z=720.0..721.55), and all courtyard NPCs."""
    # A. Wrought-Iron & Ivy Scholar's Reading Pergola cleanly framing ONLY the Library doorway walkway!
    # 4 carved sandstone plinths & wrought-iron lattice columns strictly on blocked tiles (36, 721) & (40, 721):
    #   West: px_w=36.25 (1.27 tiles EAST of fountain rim 34.98 & west planters 35.00; clear of signboard at x=35!)
    #   East: px_e=40.55 (1.39 tiles WEST of drawbridge NW truss 41.94 & east planters 42.00; clear of bollard!)
    #   North/South: pz_n=721.26, pz_s=721.78 (canopy z=[721.06,721.98] strictly north of drawbridge 722.25!)
    px_w, px_e = 36.25, 40.55
    pz_n, pz_s = 721.26, 721.78
    y_eave = 3.55
    y_top = 4.18

    for px in (px_w, px_e):
        for pz in (pz_n, pz_s):
            # Sandstone plinth base
            mb.box("cn_stone", px - 0.20, 0.0, pz - 0.16, px + 0.20, 0.62, pz + 0.16, uv_scale=0.8)
            mb.box("cn_plaza", px - 0.23, 0.56, pz - 0.19, px + 0.23, 0.68, pz + 0.19, uv_scale=0.8)
            # Wrought-iron pillar shaft rising to pergola beam
            mb.box("cn_steel", px - 0.09, 0.68, pz - 0.09, px + 0.09, y_top, pz + 0.09, uv_scale=1.0)
            mb.box("cn_steel", px - 0.15, y_eave - 0.06, pz - 0.15,
                   px + 0.15, y_eave + 0.06, pz + 0.15, uv_scale=1.0)
        # Side wrought-iron lattice trellis & climbing ivy panel strictly between the blocked N-S pillars
        mb.quad("cn_truss",
                (px, 0.72, pz_n + 0.08), (px, 0.72, pz_s - 0.08),
                (px, y_eave, pz_s - 0.08), (px, y_eave, pz_n + 0.08),
                [(0.0, 2.0), (1.0, 2.0), (1.0, 0.0), (0.0, 0.0)])
        ivy_off = 0.05 if px == px_w else -0.05
        mb.quad("cn_ivy",
                (px + ivy_off, 0.85, pz_n + 0.06), (px + ivy_off, 0.85, pz_s - 0.06),
                (px + ivy_off, y_eave + 0.10, pz_s - 0.06), (px + ivy_off, y_eave + 0.10, pz_n + 0.06),
                [(0.0, 2.0), (1.0, 2.0), (1.0, 0.0), (0.0, 0.0)])

    # Overhead wrought-iron pergola frame strictly at y >= 3.55 (> y0 + 3.3!)
    for pz in (pz_n, pz_s):
        mb.box("cn_steel", px_w - 0.22, y_eave, pz - 0.08, px_e + 0.22, y_eave + 0.16, pz + 0.08, uv_scale=0.8)
        mb.box("cn_steel", px_w - 0.22, y_top - 0.12, pz - 0.07, px_e + 0.22, y_top, pz + 0.07, uv_scale=0.8)
        # Decorative wrought-iron truss frieze along north & south headers (y=3.71..4.06)
        mb.quad("cn_truss",
                (px_w + 0.08, y_eave + 0.14, pz), (px_e - 0.08, y_eave + 0.14, pz),
                (px_e - 0.08, y_top - 0.10, pz), (px_w + 0.08, y_top - 0.10, pz),
                [(0.0, 1.0), (4.0, 1.0), (4.0, 0.0), (0.0, 0.0)])

    # 8 transverse wrought-iron pergola rafters spanning N-S across the canopy
    n_rafters = 7
    for i in range(n_rafters):
        rx = px_w + (px_e - px_w) * (i / (n_rafters - 1))
        mb.box("cn_steel", rx - 0.055, y_top - 0.08, pz_n - 0.22,
               rx + 0.055, y_top + 0.06, pz_s + 0.22, uv_scale=1.0)

    # Lush draped emerald ivy overhead canopy (cn_ivy, double-sided cutout, strictly y >= 3.35!)
    # Top gabled ivy canopy mats resting over the rafters (y = 4.06 .. 4.30)
    z_mid = 0.5 * (pz_n + pz_s)
    mb.quad("cn_ivy",
            (px_w - 0.18, y_top + 0.05, pz_n - 0.20),
            (px_w - 0.18, y_top + 0.22, z_mid),
            (px_e + 0.18, y_top + 0.22, z_mid),
            (px_e + 0.18, y_top + 0.05, pz_n - 0.20),
            [(0.0, 0.0), (0.0, 1.0), (3.0, 1.0), (3.0, 0.0)])
    mb.quad("cn_ivy",
            (px_w - 0.18, y_top + 0.22, z_mid),
            (px_w - 0.18, y_top + 0.05, pz_s + 0.20),
            (px_e + 0.18, y_top + 0.05, pz_s + 0.20),
            (px_e + 0.18, y_top + 0.22, z_mid),
            [(0.0, 0.0), (0.0, 1.0), (3.0, 1.0), (3.0, 0.0)])
    # Draped hanging ivy valences along north & south eaves (bottom edge y = 3.38 >= 3.30!)
    mb.quad("cn_ivy",
            (px_w - 0.12, 3.38, pz_s + 0.18), (px_e + 0.12, 3.38, pz_s + 0.18),
            (px_e + 0.12, y_top + 0.08, pz_s + 0.18), (px_w - 0.12, y_top + 0.08, pz_s + 0.18),
            [(0.0, 1.0), (3.0, 1.0), (3.0, 0.0), (0.0, 0.0)])
    mb.quad("cn_ivy",
            (px_e + 0.12, 3.38, pz_n - 0.18), (px_w - 0.12, 3.38, pz_n - 0.18),
            (px_w - 0.12, y_top + 0.08, pz_n - 0.18), (px_e + 0.12, y_top + 0.08, pz_n - 0.18),
            [(0.0, 1.0), (3.0, 1.0), (3.0, 0.0), (0.0, 0.0)])

    # B. Carved Sandstone Scholar Plinths / Celestial Globes on blocked terrace & courtyard edges
    # Moved off Gateway 1 (x=32, z=708..711) to flank the grand entrance on blocked (33,707) & (33,712)!
    add_scholar_globe_plinth(mb, 33.48, 707.50, y0=0.01)
    add_scholar_globe_plinth(mb, 33.48, 712.48, y0=0.01)
    # East Library Courtyard flank (blocked (42, 716))
    add_scholar_globe_plinth(mb, 42.50, 716.65, y0=0.0)

    # C. Warm Amber Reading Streetlamps (cn_lamp) framing Gateway 1 & the Library Courtyard
    add_harbor_lamp(mb, 32.50, 0.01, 707.55, height=2.55)  # Gateway 1 North flank (blocked (32,707))
    add_harbor_lamp(mb, 32.50, 0.01, 712.45, height=2.55)  # Gateway 1 South flank (blocked (32,712))
    # West courtyard lamp placed cleanly at open NW corner of fountain on blocked (33,720) — zero planter or fountain overlap!
    # (East courtyard edge already has stock quay lamp at (43.5, 719.5), so no lamp inside the (42,719) shrub planter!)
    add_harbor_lamp(mb, 33.28, 0.00, 720.28, height=2.45)


# ---------------------------------------------------------------------------
# 4. Eerie Darkrai / Harbor Inn Corner (around Harbor Inn warp (58, 713))
# ---------------------------------------------------------------------------

def add_twilight_lantern(mb: MeshBuilder, cx: float, cz: float, y0: float = 0.0, lean_x: float = 0.05) -> None:
    """Eerie dim pale-cyan/indigo twilight lantern (emissive cn_darklamp) on a subtly
    crooked gothic wrought-iron post — contrasting with the warm amber harbor lamps."""
    # Dark stone plinth
    mb.box("cn_stone", cx - 0.16, y0, cz - 0.11, cx + 0.16, y0 + 0.28, cz + 0.11, uv_scale=1.0)
    # Slightly crooked wrought-iron shaft leaning gently toward the doorway
    top_x = cx + lean_x
    mb.beam("cn_steel", (cx, y0 + 0.26, cz), (top_x, y0 + 1.72, cz), 0.062, uv_scale=1.0)
    # Iron collar & gothic lantern cage
    mb.box("cn_steel", top_x - 0.18, y0 + 1.68, cz - 0.12,
           top_x + 0.18, y0 + 1.77, cz + 0.12, uv_scale=1.0)
    # Emissive pale-cyan / indigo twilight glass (cn_darklamp!)
    mb.box("cn_darklamp", top_x - 0.16, y0 + 1.77, cz - 0.11,
           top_x + 0.16, y0 + 2.24, cz + 0.11,
           faces="south,north,west,east", uv_rect=(0.0, 0.0, 1.0, 1.0), color=(205, 238, 255))
    # Pointed gothic wrought-iron lantern hood + finial
    mb.box("cn_steel", top_x - 0.22, y0 + 2.24, cz - 0.15,
           top_x + 0.22, y0 + 2.31, cz + 0.15, uv_scale=1.0)
    mb.pyramid("cn_steel", top_x, y0 + 2.31, cz, 0.21, 0.15, 0.34)


def build_harbor_inn_corner(mb: MeshBuilder) -> None:
    """Deliverable 4: Eerie Darkrai / Harbor Inn Corner around warp (58, 713).
    Harbor Inn prop_model_027 spans x=[56.94, 61.06], z=[711.12, 713.76], door at (58,713).
    All ground posts/pickets/lanterns stay strictly on blocked (56,710..713), (57,713), (61,713)."""
    # A. Weathered dark-timber porch canopy overhang (cn_wood, strictly y >= 3.25!)
    # Anchored on two weathered timber posts on blocked (56,713) & (61,713), z=713.86
    post_z = 713.86
    px_w, px_e = 56.80, 61.26
    for px in (px_w, px_e):
        mb.box("cn_stone", px - 0.13, 0.0, post_z - 0.11, px + 0.13, 0.34, post_z + 0.11, uv_scale=1.0)
        mb.box("cn_wood", px - 0.095, 0.34, post_z - 0.095, px + 0.095, 3.42, post_z + 0.095, uv_scale=0.6)
        # Cantilever timber corbel bracket supporting porch eave strictly at y >= 3.22
        mb.beam("cn_wood", (px, 3.29, post_z), (px, 3.38, 714.52), 0.055, uv_scale=0.8)

    # Overhead pitched weathered dark-timber porch roof (x=56.58..61.48, z=713.76..714.62, y=3.28..3.72)
    rx0, rx1 = 56.58, 61.48
    rz_back, rz_front = 713.76, 714.62
    y_front_bot, y_front_top = 3.28, 3.40
    y_back_bot, y_back_top = 3.60, 3.72
    # Sloped top shingle deck + underside soffit + front fascia + side gables
    uv_roof = [(0.0, 0.0), (0.0, 0.8), (2.4, 0.8), (2.4, 0.0)]
    mb.quad("cn_wood",
            (rx0, y_back_top, rz_back), (rx0, y_front_top, rz_front),
            (rx1, y_front_top, rz_front), (rx1, y_back_top, rz_back), uv_roof)
    mb.quad("cn_wood",
            (rx0, y_front_bot, rz_front), (rx0, y_back_bot, rz_back),
            (rx1, y_back_bot, rz_back), (rx1, y_front_bot, rz_front), uv_roof)
    mb.box("cn_wood", rx0, y_front_bot, rz_front - 0.10, rx1, y_front_top, rz_front + 0.02, uv_scale=0.6)
    mb.box("cn_steel", rx0 - 0.02, y_front_bot - 0.03, rz_front - 0.04,
           rx1 + 0.02, y_front_bot + 0.04, rz_front + 0.04, uv_scale=1.0)
    # Side gable caps
    mb.quad("cn_wood",
            (rx0, y_back_bot, rz_back), (rx0, y_front_bot, rz_front),
            (rx0, y_front_top, rz_front), (rx0, y_back_top, rz_back),
            [(0.0, 0.4), (0.6, 0.4), (0.6, 0.0), (0.0, 0.0)])
    mb.quad("cn_wood",
            (rx1, y_front_bot, rz_front), (rx1, y_back_bot, rz_back),
            (rx1, y_back_top, rz_back), (rx1, y_front_top, rz_front),
            [(0.0, 0.4), (0.6, 0.4), (0.6, 0.0), (0.0, 0.0)])

    # B. Slightly crooked wrought-iron picket accents on blocked (56, 710..713) & (61, 713)
    # Shadowed west alley fence along x=56.24, z=710.2..713.6
    mb.quad("cn_truss",
            (56.24, 0.06, 710.25), (56.24, 0.06, 713.55),
            (56.24, 0.96, 713.55), (56.24, 0.96, 710.25),
            [(0.0, 1.0), (2.2, 1.0), (2.2, 0.0), (0.0, 0.0)])
    # 4 subtly canted/crooked wrought-iron picket posts with pointed gothic finials
    for pz, lean_x, lean_z in [
        (710.25, -0.05, 0.04),
        (711.35,  0.06, -0.03),
        (712.45, -0.06, 0.05),
        (713.55,  0.05, -0.04),
    ]:
        mb.beam("cn_steel", (56.24, 0.0, pz), (56.24 + lean_x, 1.12, pz + lean_z), 0.055)
        mb.pyramid("cn_steel", 56.24 + lean_x, 1.12, pz + lean_z, 0.075, 0.075, 0.16)
    # Short crooked wrought-iron picket accent on east blocked corner (61, 713)
    mb.quad("cn_truss",
            (61.42, 0.06, 713.78), (61.92, 0.06, 713.78),
            (61.92, 0.94, 713.78), (61.42, 0.94, 713.78),
            [(0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (0.0, 0.0)])
    mb.beam("cn_steel", (61.90, 0.0, 713.78), (61.84, 1.08, 713.84), 0.052)
    mb.pyramid("cn_steel", 61.84, 1.08, 713.84, 0.07, 0.07, 0.15)

    # C. Distinct dim pale-cyan / indigo twilight lanterns (emissive cn_darklamp)
    # Primary eerie lantern post right beside the Harbor Inn doorway on blocked (57, 713)
    add_twilight_lantern(mb, 57.32, 713.84, y0=0.0, lean_x=0.05)
    # Matching subtle twilight companion lantern on blocked east corner (61, 713)
    add_twilight_lantern(mb, 61.56, 713.82, y0=0.0, lean_x=-0.04)


# ---------------------------------------------------------------------------
# Build + Audit Pipeline
# ---------------------------------------------------------------------------

def audit_geometry(
    mb: MeshBuilder,
    perms: list[list[int]],
    events: dict,
) -> dict:
    """Automated collision / warp / NPC / overhead-clearance audit on EVERY added face.

    Rules verified:
    - Walkable ground tiles (perm == 0x0000 or 0x0071), warp tiles (0x8069), and NPC / BG tiles
      must have ZERO geometry below y = 3.20 (overhead clearance).
    - Specifically:
        * Canal bunting (cn_bunting): every vertex strictly y >= 4.00
        * Gym archway over walkable z>=732 or door (39,731): strictly y >= 3.40
        * Library pergola canopy over walkable tiles: strictly y >= 3.30
        * Harbor Inn porch canopy over walkable tiles: strictly y >= 3.20
    - Canal skiffs (z in [715..720] and [730..735], x in [44..50]) must never intersect
      Garius Drawbridge deck/piers (z in [722.25, 728.75]).
    """
    warps = {(w["x"], w["z"]): w["id"] for w in events["warp_events"]
             if 32 <= w["x"] < 64 and 704 <= w["z"] < 736}
    npcs = {(o["x"], o["z"]): o["id"] for o in events["object_events"]
            if 32 <= o["x"] < 64 and 704 <= o["z"] < 736}
    bgs = {(b["x"], b["z"]): b.get("script", "BG") for b in events["bg_events"]
           if 32 <= b["x"] < 64 and 704 <= b["z"] < 736}

    violations: list[str] = []
    min_bunting_y = 1e9
    min_overhead_walk_y = 1e9
    canal_water_tiles_touched: set[tuple[int, int]] = set()
    blocked_tiles_touched: set[tuple[int, int]] = set()
    overhead_walk_tiles: set[tuple[int, int]] = set()

    for mat, me in mb.meshes.items():
        pos = me["positions"]
        for face in me["tris"] + me["quads"]:
            pts = [pos[i] for i in face]
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            zs = [p[2] for p in pts]
            x0, x1 = min(xs), max(xs)
            y0, y1 = min(ys), max(ys)
            z0, z1 = min(zs), max(zs)

            if mat == "cn_bunting":
                min_bunting_y = min(min_bunting_y, y0)
                if y0 < 4.0:
                    violations.append(f"cn_bunting below y=4.0: y0={y0:.3f} at x=[{x0:.2f},{x1:.2f}] z=[{z0:.2f},{z1:.2f}]")

            # Check bridge deck/pier zone clearance for canal water structures (y < 3.2)
            if y0 < 3.2 and x1 > 44.0 and x0 < 50.0 and z1 > 722.25 and z0 < 728.75:
                violations.append(f"{mat} intersects Garius Bridge zone z=[722.25,728.75]: x=[{x0:.2f},{x1:.2f}] z=[{z0:.2f},{z1:.2f}] y=[{y0:.2f},{y1:.2f}]")

            # Sample all tiles overlapped by this face's XZ bbox (shrunk by tiny epsilon 1e-3 so shared tile edges don't false-trigger)
            tx0 = max(32, int(math.floor(x0 + 1e-3)))
            tx1 = min(63, int(math.floor(x1 - 1e-3)))
            tz0 = max(704, int(math.floor(z0 + 1e-3)))
            tz1 = min(735, int(math.floor(z1 - 1e-3)))
            for tz in range(tz0, tz1 + 1):
                for tx in range(tx0, tx1 + 1):
                    perm = perms[tz - 704][tx - 32]
                    is_warp = (tx, tz) in warps
                    is_npc = (tx, tz) in npcs
                    is_bg = (tx, tz) in bgs
                    is_walkable = perm in (0x0000, 0x0071)
                    is_surf_water = (perm == 0x0015)
                    is_blocked = bool(perm & 0x8000) and not is_warp

                    if is_walkable or is_warp or is_npc:
                        if y0 < 3.20:
                            tag = warps.get((tx, tz)) or npcs.get((tx, tz)) or f"walkable(0x{perm:04x})"
                            violations.append(
                                f"{mat} obstructs ({tx},{tz}) [{tag}] at y=[{y0:.2f},{y1:.2f}] "
                                f"face x=[{x0:.2f},{x1:.2f}] z=[{z0:.2f},{z1:.2f}]"
                            )
                        else:
                            overhead_walk_tiles.add((tx, tz))
                            min_overhead_walk_y = min(min_overhead_walk_y, y0)
                            # Zone-specific overhead clearance checks
                            if tz >= 731 and tx <= 43 and y0 < 3.40:
                                violations.append(f"Gym archway overhead y={y0:.2f} < 3.40 over ({tx},{tz})")
                            if 715 <= tz <= 723 and tx <= 43 and y0 < 3.30:
                                violations.append(f"Library pergola overhead y={y0:.2f} < 3.30 over ({tx},{tz})")
                    elif is_surf_water:
                        canal_water_tiles_touched.add((tx, tz))
                    elif is_blocked:
                        if is_bg and y0 < 3.20:
                            violations.append(f"{mat} obstructs BG event {bgs[(tx,tz)]} at ({tx},{tz}) y={y0:.2f}")
                        blocked_tiles_touched.add((tx, tz))

    return {
        "violations": violations,
        "min_bunting_y": min_bunting_y,
        "min_overhead_walk_y": min_overhead_walk_y,
        "blocked_tiles_count": len(blocked_tiles_touched),
        "canal_water_tiles": sorted(canal_water_tiles_touched),
        "overhead_walk_tiles_count": len(overhead_walk_tiles),
    }


def build_chunk_048_midtown() -> tuple[bytes, dict]:
    # 1. Seed directly in-memory from build_canalave.build_chunk_048() so midtown ALWAYS
    #    stays in sync with dead-spot fixes, restored pines, and West Gateways 1 & 2!
    raw = build_chunk_048()
    u = mapdata.unpack(raw)
    perms = mapdata.read_permissions(u["permissions"])

    # 2. Decode baseline NSBMD mesh (preserving 100% of existing stock + build_canalave.py geometry!)
    bmd = nsbmd.parse_bmd(u["model"])
    base_mesh = nsbmd.model_to_mesh(bmd["models"][0], list(CH048_ORIGIN))

    # 3. Build all 4 Tier 2 Mid-Town deliverables
    mb = MeshBuilder()
    build_canal_life(mb)
    build_byron_gym_plaza(mb)
    build_library_courtyard(mb)
    build_harbor_inn_corner(mb)

    # 4. Run automated collision / warp / NPC / overhead-clearance audit
    events = json.loads(EVENTS_PATH.read_text())
    audit = audit_geometry(mb, perms, events)
    if audit["violations"]:
        msg = "\n  ".join(audit["violations"][:20])
        raise RuntimeError(f"Audit failed with {len(audit['violations'])} violations:\n  {msg}")

    # 5. Merge new materials & meshes cleanly onto baseline mesh
    existing_mats = {m["name"] for m in base_mesh["materials"]}
    merged_mats = list(base_mesh["materials"])
    for m in make_extra_materials():
        if m["name"] not in existing_mats:
            merged_mats.append(m)

    merged_meshes = list(base_mesh["meshes"]) + list(mb.meshes.values())
    merged_doc = {
        "name": "map_data_048",
        "origin_tile": list(CH048_ORIGIN),
        "materials": merged_mats,
        "meshes": merged_meshes,
    }
    model = nsbmd.mesh_to_model(merged_doc, CH048_ORIGIN, name="map_data_048")
    bmd_bytes = nsbmd.build_bmd([model])

    # 6. Repack preserving baseline permissions, props, and BDHC byte-for-byte!
    out_bytes = mapdata.pack(u["permissions"], u["props"], bmd_bytes, u["bdhc"])

    # 7. Round-trip verification + texture/palette cross-check against map_texture_set_015.nsbtx
    if len(out_bytes) >= MAX_FILE_BYTES:
        raise RuntimeError(f"map_data_048.bin size {len(out_bytes)} >= {MAX_FILE_BYTES} byte budget!")

    u_rt = mapdata.unpack(out_bytes)
    assert u_rt["permissions"] == u["permissions"], "Permissions drift detected!"
    assert u_rt["props"] == u["props"], "Props drift detected!"
    assert u_rt["bdhc"] == u["bdhc"], "BDHC drift detected!"
    bmd_rt = nsbmd.parse_bmd(u_rt["model"])
    rt_model = bmd_rt["models"][0]

    tx = nsbtx.parse(TEXSET_PATH.read_bytes())
    tex_names = {t["name"] for t in tx["textures"]}
    pal_names = {p["name"] for p in tx["palettes"]}
    missing_tex = [m["texture"] for m in rt_model["materials"] if m["texture"] not in tex_names]
    missing_pal = [m["palette"] for m in rt_model["materials"] if m["palette"] not in pal_names]
    if missing_tex or missing_pal:
        raise RuntimeError(f"Missing textures={missing_tex}, palettes={missing_pal} in {TEXSET_PATH.name}")

    added_polys = sum(len(me["tris"]) + len(me["quads"]) for me in mb.meshes.values())
    total_polys = rt_model["info"]["num_polygon"]
    summary = {
        "baseline_bytes": len(raw),
        "output_bytes": len(out_bytes),
        "model_bytes": len(bmd_bytes),
        "added_polys": added_polys,
        "total_polys": total_polys,
        "materials": len(rt_model["materials"]),
        "missing_textures": len(missing_tex),
        "missing_palettes": len(missing_pal),
        "sha256": hashlib.sha256(out_bytes).hexdigest(),
        "audit": audit,
    }
    return out_bytes, summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Canalave Tier 2 Mid-Town map_data_048.bin")
    parser.add_argument("--write", action="store_true", help="Write res/field/mapmodels/data/map_data_048.bin")
    args = parser.parse_args()

    out_bytes, info = build_chunk_048_midtown()
    if args.write:
        MAP048_PATH.write_bytes(out_bytes)
        action = f"WROTE {MAP048_REL}"
    else:
        action = f"DRY-RUN {MAP048_REL} (pass --write to write)"

    a = info["audit"]
    print(f"{action}: {info['output_bytes']:,} bytes ({info['output_bytes']/1024:.1f} KB, "
          f"baseline {info['baseline_bytes']:,}B, model {info['model_bytes']:,}B)")
    print(f"  polys: +{info['added_polys']} added -> {info['total_polys']} total, "
          f"materials: {info['materials']}, missing tex/pal: {info['missing_textures']}/{info['missing_palettes']}")
    print(f"  audit: 0 violations | min_bunting_y={a['min_bunting_y']:.2f} | "
          f"min_overhead_walk_y={a['min_overhead_walk_y']:.2f} | "
          f"blocked_tiles={a['blocked_tiles_count']} | "
          f"overhead_walk_tiles={a['overhead_walk_tiles_count']} | "
          f"south_canal_water_tiles={len(a['canal_water_tiles'])}")
    print(f"  sha256: {info['sha256']}")


if __name__ == "__main__":
    main()
