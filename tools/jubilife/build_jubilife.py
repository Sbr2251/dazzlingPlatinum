#!/usr/bin/env python3
"""Build the Jubilife City Gen 5 Metropolitan Overhaul (Castelia / Nimbasa cues):
  - res/field/mapmodels/data/map_data_015.bin (chunk (5,24), Jubilife SE)
  - res/field/mapmodels/data/map_data_016.bin (chunk (5,23), Jubilife NE)
  - res/field/mapmodels/data/map_data_017.bin (chunk (4,24), Jubilife SW)
  - res/field/mapmodels/data/map_data_018.bin (chunk (4,23), Jubilife NW)

Always seeds cleanly from `git show main:res/field/mapmodels/data/map_data_01X.bin`
and preserves 100% of stock buildings, props, warps, NPCs, BDHC, and walkable
permissions. Every solid ground-level structure is asserted against the stock
collision grid (must sit strictly on already-blocked tiles) and events.json.
"""

from __future__ import annotations

import argparse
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
from build_canalave import MeshBuilder  # noqa: E402

TEXSET_PATH = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_006.nsbtx"
EVENTS_PATH = ROOT / "res/field/maps/jubilife_city/events.json"

CHUNKS = {
    "015": {"origin": (5, 24), "label": "Jubilife SE"},
    "016": {"origin": (5, 23), "label": "Jubilife NE"},
    "017": {"origin": (4, 24), "label": "Jubilife SW"},
    "018": {"origin": (4, 23), "label": "Jubilife NW"},
}

MAX_MAP_FILE_BYTES = 240_000  # safely under Phase 2 MAP_MODEL_FILE_SIZE = 256 KB


def make_jubilife_materials() -> list[dict]:
    def lit(name: str, tex: str, size: list[int], cull: str = "back") -> dict:
        return {
            "name": name,
            "texture": tex,
            "palette": tex + "_pl",
            "size": size,
            "alpha": 31,
            "repeat": [True, True],
            "polygon_attr": {"lights": 1, "cull": cull, "fog": True, "alpha": 31, "polygon_id": 0},
            "tex_param": {"repeat_s": True, "repeat_t": True, "color0_transparent": False},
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
        lit("jb_glass", "jb_glass", [64, 32]),
        lit("jb_marble", "jb_marble", [32, 32]),
        lit("jb_crosswalk", "jb_crosswalk", [32, 32]),
        lit("jb_planter", "jb_planter", [32, 32]),
        emissive("jb_neon", "jb_neon", [32, 32]),
        emissive("jb_lamp", "jb_lamp", [32, 32]),
    ]


# ---------------------------------------------------------------------------
# Placement Safety Tracker
# ---------------------------------------------------------------------------

class PlacementGuard:
    """Tracks every solid ground-level footprint added to a chunk and asserts
    that 100% of touched tiles are already blocked in the stock collision grid
    and clear of warps, NPCs, hidden items, and Route 204 passage."""

    def __init__(self, cid: str, origin: tuple[int, int], perms: list[list[int]], events: dict) -> None:
        self.cid = cid
        self.ox = origin[0] * 32
        self.oz = origin[1] * 32
        self.perms = perms
        self.solid_tiles: set[tuple[int, int]] = set()
        self.warps = {(w["x"], w["z"]): w["id"] for w in events["warp_events"]}
        self.bgs = {(b["x"], b["z"]): b["hidden_item"] for b in events["bg_events"]}
        self.npcs: dict[tuple[int, int], list[str]] = {}
        for o in events["object_events"]:
            oid = o.get("id", "clone")
            self.npcs.setdefault((o["x"], o["z"]), []).append(oid)
            rx = o.get("movement_range_x", 0)
            rz = o.get("movement_range_z", 0)
            mtype = o.get("movement_type", "")
            if "WANDER" in mtype and (rx or rz):
                for dx in range(-rx, rx + 1):
                    for dz in range(-rz, rz + 1):
                        nx, nz = o["x"] + dx, o["z"] + dz
                        lx, lz = nx - self.ox, nz - self.oz
                        if 0 <= lx < 32 and 0 <= lz < 32 and not (self.perms[lz][lx] & 0x8000):
                            self.npcs.setdefault((nx, nz), []).append(oid)

    def assert_solid_rect(self, label: str, x0: float, z0: float, x1: float, z1: float) -> None:
        ix0 = math.floor(x0 + 1e-4)
        ix1 = math.floor(x1 - 1e-4)
        iz0 = math.floor(z0 + 1e-4)
        iz1 = math.floor(z1 - 1e-4)
        for wz in range(iz0, iz1 + 1):
            for wx in range(ix0, ix1 + 1):
                lx, lz = wx - self.ox, wz - self.oz
                assert 0 <= lx < 32 and 0 <= lz < 32, (
                    f"[{self.cid}] {label}: tile ({wx},{wz}) outside chunk bounds"
                )
                assert (self.perms[lz][lx] & 0x8000) != 0, (
                    f"[{self.cid}] {label}: tile ({wx},{wz}) is WALKABLE in stock perms!"
                )
                assert (wx, wz) not in self.warps, (
                    f"[{self.cid}] {label}: overlaps warp {self.warps[(wx, wz)]} at ({wx},{wz})"
                )
                assert (wx, wz) not in self.bgs, (
                    f"[{self.cid}] {label}: overlaps hidden item {self.bgs[(wx, wz)]} at ({wx},{wz})"
                )
                assert (wx, wz) not in self.npcs, (
                    f"[{self.cid}] {label}: overlaps NPC {self.npcs[(wx, wz)]} at ({wx},{wz})"
                )
                # Route 204 passage safety check
                if 736 <= wz <= 741:
                    assert not (170 <= wx <= 183 and wz <= 739), (
                        f"[{self.cid}] {label}: intrudes into Route 204 northern opening at ({wx},{wz})"
                    )
                self.solid_tiles.add((wx, wz))


# ---------------------------------------------------------------------------
# Gen 5 Metropolitan Architectural Prefabs
# ---------------------------------------------------------------------------

def add_welcome_archway(
    mb: MeshBuilder,
    guard: PlacementGuard,
    label: str,
    x_left: float,
    x_right: float,
    y0: float,
    cz: float,
    clearance: float = 3.45,
) -> None:
    """Grand Gen 5 Metropolitan Welcome Archway with steel-and-marble columns on
    already-blocked border tiles and an illuminated overhead LED ticker gantry
    spanning high above the avenue (y >= y0 + clearance)."""
    col_r = 0.38
    gantry_bot = y0 + clearance
    gantry_top = gantry_bot + 1.05
    roof_top = gantry_top + 0.24

    for side, px in (("W", x_left), ("E", x_right)):
        guard.assert_solid_rect(f"{label}_{side}", px - col_r, cz - col_r, px + col_r, cz + col_r)
        # Stepped polished marble plinth base
        mb.box("jb_marble", px - 0.38, y0, cz - 0.38, px + 0.38, y0 + 0.48, cz + 0.38, uv_scale=0.5)
        # Main marble-and-steel column shaft
        mb.box("jb_marble", px - 0.28, y0 + 0.48, cz - 0.28, px + 0.28, gantry_top, cz + 0.28, uv_scale=0.5)
        # Dark steel-glass collar accents
        mb.box("jb_glass", px - 0.32, y0 + 0.85, cz - 0.32, px + 0.32, y0 + 1.08, cz + 0.32,
               uv_rect=(0.0, 0.0, 0.25, 0.25))
        mb.box("jb_glass", px - 0.32, gantry_bot - 0.45, cz - 0.32, px + 0.32, gantry_bot - 0.18, cz + 0.32,
               uv_rect=(0.0, 0.0, 0.25, 0.25))
        # Vertical glowing LED accent strip on south (front) & north column faces
        mb.quad("jb_neon",
                (px - 0.12, y0 + 1.18, cz + 0.30), (px + 0.12, y0 + 1.18, cz + 0.30),
                (px + 0.12, gantry_bot - 0.55, cz + 0.30), (px - 0.12, gantry_bot - 0.55, cz + 0.30),
                [(0.06, 0.20), (0.94, 0.20), (0.94, 0.12), (0.06, 0.12)], color=(200, 250, 255))
        mb.quad("jb_neon",
                (px + 0.12, y0 + 1.18, cz - 0.30), (px - 0.12, y0 + 1.18, cz - 0.30),
                (px - 0.12, gantry_bot - 0.55, cz - 0.30), (px + 0.12, gantry_bot - 0.55, cz - 0.30),
                [(0.06, 0.20), (0.94, 0.20), (0.94, 0.12), (0.06, 0.12)], color=(200, 250, 255))
        # Column crown capital & warm glowing beacon finial
        mb.box("jb_marble", px - 0.40, gantry_top, cz - 0.40, px + 0.40, roof_top + 0.12, cz + 0.40, uv_scale=0.5)
        mb.box("jb_lamp", px - 0.22, roof_top + 0.12, cz - 0.22, px + 0.22, roof_top + 0.54, cz + 0.22,
               uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 244, 196))
        mb.pyramid("jb_marble", px, roof_top + 0.54, cz, 0.28, 0.28, 0.34)

    # Diagonal metropolitan steel knee-braces supporting the overhead gantry (well overhead: y >= y0+2.7)
    mb.beam("jb_marble", (x_left + 0.22, gantry_bot - 0.65, cz), (x_left + 1.15, gantry_bot + 0.05, cz), 0.09)
    mb.beam("jb_marble", (x_right - 0.22, gantry_bot - 0.65, cz), (x_right - 1.15, gantry_bot + 0.05, cz), 0.09)

    # Lower steel-marble overhead girder spanning the full boulevard
    mb.box("jb_marble", x_left - 0.46, gantry_bot, cz - 0.34, x_right + 0.46, gantry_bot + 0.22, cz + 0.34,
           uv_scale=0.5)
    # Main gantry core housing behind LED panels
    mb.box("jb_glass", x_left + 0.25, gantry_bot + 0.22, cz - 0.28, x_right - 0.25, gantry_top, cz + 0.28,
           uv_scale=0.35)
    # Upper overhanging metropolitan canopy roof
    mb.box("jb_marble", x_left - 0.62, gantry_top, cz - 0.46, x_right + 0.62, roof_top, cz + 0.46, uv_scale=0.5)

    # Double-sided glowing cyan-amber LED ticker display (emissive jb_neon!)
    lx0, lx1 = x_left + 0.55, x_right - 0.55
    ly0, ly1 = gantry_bot + 0.24, gantry_top - 0.04
    reps = max(2.0, round((lx1 - lx0) / 2.2))
    # South-facing LED billboard (greeted when walking north up the avenue!)
    mb.quad("jb_neon",
            (lx0, ly0, cz + 0.32), (lx1, ly0, cz + 0.32),
            (lx1, ly1, cz + 0.32), (lx0, ly1, cz + 0.32),
            [(0.0, 1.0), (reps, 1.0), (reps, 0.0), (0.0, 0.0)], color=(255, 255, 255))
    # North-facing LED billboard (visible when walking south!)
    mb.quad("jb_neon",
            (lx1, ly0, cz - 0.32), (lx0, ly0, cz - 0.32),
            (lx0, ly1, cz - 0.32), (lx1, ly1, cz - 0.32),
            [(0.0, 1.0), (reps, 1.0), (reps, 0.0), (0.0, 0.0)], color=(255, 255, 255))


def add_modern_streetlamp(
    mb: MeshBuilder,
    guard: PlacementGuard,
    label: str,
    cx: float,
    y0: float,
    cz: float,
    height: float = 3.45,
    orient: str = "ew",
) -> None:
    """Tall Gen 5 metropolitan dark-steel streetlamp with twin warm glowing lantern heads."""
    guard.assert_solid_rect(label, cx - 0.24, cz - 0.24, cx + 0.24, cz + 0.24)
    # Stepped urban plinth
    mb.box("jb_marble", cx - 0.22, y0, cz - 0.22, cx + 0.22, y0 + 0.32, cz + 0.22, uv_scale=0.5)
    # Slender dark steel post (uses dark structural band of jb_glass or shaded jb_marble)
    post_top = y0 + height - 0.20
    mb.box("jb_glass", cx - 0.08, y0 + 0.32, cz - 0.08, cx + 0.08, post_top, cz + 0.08,
           uv_rect=(0.0, 0.0, 0.12, 0.5))
    # Sleek glowing cyan accent ring mid-post
    mb.box("jb_neon", cx - 0.11, y0 + 1.35, cz - 0.11, cx + 0.11, y0 + 1.52, cz + 0.11,
           uv_rect=(0.1, 0.12, 0.9, 0.22), color=(190, 248, 255))

    # Overhead twin lantern cross-arm & warm glowing double lantern heads (y >= y0 + 2.25!)
    arm_y = post_top - 0.16
    span = 0.42
    if orient == "ew":
        mb.box("jb_marble", cx - span - 0.12, arm_y, cz - 0.07, cx + span + 0.12, arm_y + 0.12, cz + 0.07, uv_scale=1.0)
        heads = [(cx - span, cz), (cx + span, cz)]
    else:
        mb.box("jb_marble", cx - 0.07, arm_y, cz - span - 0.12, cx + 0.07, arm_y + 0.12, cz + span + 0.12, uv_scale=1.0)
        heads = [(cx, cz - span), (cx, cz + span)]

    for hx, hz in heads:
        # Lantern cap
        mb.box("jb_marble", hx - 0.19, arm_y - 0.04, hz - 0.19, hx + 0.19, arm_y + 0.06, hz + 0.19, uv_scale=1.0)
        # Warm glowing lantern glass (emissive jb_lamp!)
        mb.box("jb_lamp", hx - 0.15, arm_y - 0.42, hz - 0.15, hx + 0.15, arm_y - 0.04, hz + 0.15,
               uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 244, 192))
        # Bottom lantern finial collar
        mb.box("jb_marble", hx - 0.11, arm_y - 0.48, hz - 0.11, hx + 0.11, arm_y - 0.42, hz + 0.11, uv_scale=1.0)

    # Top central spire cap
    mb.pyramid("jb_marble", cx, post_top, cz, 0.14, 0.14, 0.28)


def add_boulevard_planter(
    mb: MeshBuilder,
    guard: PlacementGuard,
    label: str,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    y0: float,
) -> None:
    """Sculpted stone-rimmed landscaped boulevard hedge/flower planter on already-blocked tiles."""
    guard.assert_solid_rect(label, x0, z0, x1, z1)
    # Stone planter wall (lower half of jb_planter: v in 0.50..1.0)
    mb.box("jb_planter", x0, y0, z0, x1, y0 + 0.42, z1,
           faces="south,north,west,east", uv_rect=(0.0, 0.50, 1.0, 1.0))
    # Polished pale marble coping lip
    mb.box("jb_marble", x0 - 0.03, y0 + 0.40, z0 - 0.03, x1 + 0.03, y0 + 0.48, z1 + 0.03, uv_scale=0.5)
    # Lush manicured emerald hedge & flowers rising above the stone rim (upper half: v in 0.0..0.48)
    inset = 0.07
    hx0, hx1 = x0 + inset, x1 - inset
    hz0, hz1 = z0 + inset, z1 - inset
    if hx1 > hx0 + 0.1 and hz1 > hz0 + 0.1:
        mb.box("jb_planter", hx0, y0 + 0.48, hz0, hx1, y0 + 0.86, hz1,
               faces="top,south,north,west,east", uv_rect=(0.0, 0.0, 1.0, 0.48))
        # Soft stepped foliage crest along top center for chunky Gen 4/5 botanical depth
        if (hx1 - hx0) > 0.35 and (hz1 - hz0) > 0.35:
            mb.box("jb_planter", hx0 + 0.08, y0 + 0.86, hz0 + 0.08, hx1 - 0.08, y0 + 0.98, hz1 - 0.08,
                   faces="top,south,north,west,east", uv_rect=(0.05, 0.02, 0.95, 0.44))


def add_crosswalk(
    mb: MeshBuilder,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    y0: float,
    axis: str = "ns",
) -> None:
    """Crisp flat boulevard zebra crosswalk at y0 + 0.032 (zero collision change).
    axis='ns': spans across N-S road (stripes run N-S, repeat across X).
    axis='ew': spans across E-W road (stripes run E-W, repeat across Z)."""
    y = y0 + 0.032
    if axis == "ns":
        reps = round((x1 - x0) * 0.65, 2)
        uvs = [(0.0, 0.0), (0.0, 1.0), (reps, 1.0), (reps, 0.0)]
    else:
        reps = round((z1 - z0) * 0.65, 2)
        uvs = [(0.0, 0.0), (reps, 0.0), (reps, 1.0), (0.0, 1.0)]
    mb.quad("jb_crosswalk", (x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0), uvs)


def add_plaza_inlay(mb: MeshBuilder, x0: float, z0: float, x1: float, z1: float, y0: float) -> None:
    """Flat polished marble urban plaza accent strip at y0 + 0.026 (zero collision change)."""
    mb.box("jb_marble", x0, y0 + 0.026, z0, x1, y0 + 0.026, z1, uv_scale=0.5, faces="top")


def add_skyline_tower(
    mb: MeshBuilder,
    guard: PlacementGuard,
    label: str,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    y0: float,
    height: float,
    setback: bool = True,
    spire: bool = True,
) -> None:
    """Castelia-style curtain-wall glass skyscraper with marble podium, stepped crown,
    glowing cyan-amber neon roof band (jb_neon), and aviation beacon spire."""
    guard.assert_solid_rect(label, x0, z0, x1, z1)
    cx = 0.5 * (x0 + x1)
    cz = 0.5 * (z0 + z1)
    w = x1 - x0
    d = z1 - z0

    # 1. Marble podium base (y0 .. y0 + 1.15)
    podium_y = y0 + 1.15
    mb.box("jb_marble", x0, y0, z0, x1, podium_y, z1, uv_scale=0.5)

    # 2. Main curtain-wall glass shaft
    shaft_top = y0 + height - (1.45 if setback else 0.45)
    mb.box("jb_glass", x0 + 0.06, podium_y, z0 + 0.06, x1 - 0.06, shaft_top, z1 - 0.06, uv_scale=0.32)

    # 3. Horizontal marble cornice & optional Art Deco / Castelia stepped upper tier
    if setback and w >= 3.0 and d >= 2.2:
        mb.box("jb_marble", x0 - 0.04, shaft_top, z0 - 0.04, x1 + 0.04, shaft_top + 0.22, z1 + 0.04, uv_scale=0.5)
        tx0, tx1 = x0 + 0.42, x1 - 0.42
        tz0, tz1 = z0 + 0.35, z1 - 0.35
        crown_base = y0 + height - 0.48
        mb.box("jb_glass", tx0, shaft_top + 0.22, tz0, tx1, crown_base, tz1, uv_scale=0.35)
    else:
        tx0, tx1 = x0 + 0.06, x1 - 0.06
        tz0, tz1 = z0 + 0.06, z1 - 0.06
        crown_base = shaft_top

    # 4. Glowing cyan-amber neon rooftop crown band (emissive jb_neon!)
    crown_top = y0 + height - 0.14
    mb.box("jb_neon", tx0 - 0.03, crown_base, tz0 - 0.03, tx1 + 0.03, crown_top, tz1 + 0.03,
           faces="south,north,west,east", uv_rect=(0.0, 0.08, 2.0, 0.92), color=(235, 252, 255))
    # Rooftop marble parapet cap
    mb.box("jb_marble", tx0 - 0.08, crown_top, tz0 - 0.08, tx1 + 0.08, y0 + height, tz1 + 0.08, uv_scale=0.5)

    # 5. Optional rooftop communications penthouse & glowing aviation beacon spire
    if spire:
        px0, px1 = cx - 0.45, cx + 0.45
        pz0, pz1 = cz - 0.38, cz + 0.38
        mb.box("jb_marble", px0, y0 + height, pz0, px1, y0 + height + 0.42, pz1, uv_scale=0.5)
        mb.box("jb_glass", cx - 0.08, y0 + height + 0.42, cz - 0.08, cx + 0.08, y0 + height + 1.35, cz + 0.08,
               uv_rect=(0.0, 0.0, 0.15, 0.4))
        mb.box("jb_lamp", cx - 0.14, y0 + height + 1.35, cz - 0.14, cx + 0.14, y0 + height + 1.65, cz + 0.14,
               uv_rect=(0.0, 0.0, 1.0, 1.0), color=(255, 224, 144))


# ---------------------------------------------------------------------------
# Per-Chunk Builders (015 SE, 016 NE, 017 SW, 018 NW)
# ---------------------------------------------------------------------------

def populate_chunk_015(mb: MeshBuilder, guard: PlacementGuard) -> None:
    """Chunk (5,24) Jubilife SE: x in [160,192), z in [768,800), city plateau y0 = 1.0."""
    y0 = 1.0

    # 1. South Grand Metropolitan Welcome Archway spanning Main N-S Avenue (from Route 202)
    add_welcome_archway(mb, guard, "south_arch", x_left=170.5, x_right=178.5, y0=y0, cz=794.5, clearance=3.45)

    # 2. Polished marble welcome entry runner directly beneath the South Archway
    add_plaza_inlay(mb, 172.35, 793.75, 176.65, 795.20, y0)

    # 3. Crisp Boulevard Crosswalks at Mid-South (z=768..771) & South (z=778..781) Intersections
    # Mid-South intersection (between Poke Mart/Fountain Plaza & Trainers' School/Pokemon Center)
    add_crosswalk(mb, 170.70, 768.35, 171.80, 771.65, y0, axis="ew")
    add_crosswalk(mb, 177.20, 768.35, 178.30, 771.65, y0, axis="ew")
    add_crosswalk(mb, 172.35, 772.10, 176.65, 773.20, y0, axis="ns")
    # South intersection (Trainers' School / Pokemon Center / GTS Avenue)
    add_crosswalk(mb, 172.35, 776.95, 176.65, 777.95, y0, axis="ns")
    add_crosswalk(mb, 172.35, 782.05, 176.65, 783.05, y0, axis="ns")
    add_crosswalk(mb, 170.70, 778.35, 171.80, 781.65, y0, axis="ew")
    add_crosswalk(mb, 177.20, 778.35, 178.30, 781.65, y0, axis="ew")

    # 4. Tall Modern Gen 5 Avenue Streetlamps on verified open blocked corners
    add_modern_streetlamp(mb, guard, "se_lamp_school_ne", 170.5, y0, 772.5, orient="ns")
    add_modern_streetlamp(mb, guard, "se_lamp_pokecenter_ne", 183.5, y0, 773.5, orient="ew")
    add_modern_streetlamp(mb, guard, "se_lamp_south_ave_w", 163.5, y0, 782.5, orient="ew")
    add_modern_streetlamp(mb, guard, "se_lamp_avenue_w", 169.5, y0, 783.5, orient="ns")
    add_modern_streetlamp(mb, guard, "se_lamp_avenue_e", 181.5, y0, 787.5, orient="ns")

    # 5. Sculpted Stone-Rimmed Boulevard Planters on verified open blocked borders
    add_boulevard_planter(mb, guard, "se_planter_school_n", 166.20, 772.15, 169.75, 772.85, y0)
    add_boulevard_planter(mb, guard, "se_planter_pokecenter_se", 183.15, 776.15, 184.85, 776.85, y0)
    add_boulevard_planter(mb, guard, "se_planter_south_ave_sw", 160.20, 782.15, 162.80, 782.85, y0)
    add_boulevard_planter(mb, guard, "se_planter_south_house_n", 165.20, 783.15, 168.75, 783.85, y0)
    add_boulevard_planter(mb, guard, "se_planter_south_e", 182.20, 787.15, 184.75, 787.85, y0)
    # Flanking the South Welcome Archway (note: keeps z=795 hidden Stardust at (168,795) 100% clear!)
    add_boulevard_planter(mb, guard, "se_planter_gate_w", 165.20, 794.15, 169.75, 794.85, y0)
    add_boulevard_planter(mb, guard, "se_planter_gate_e", 179.25, 794.15, 180.85, 794.85, y0)


def populate_chunk_016(mb: MeshBuilder, guard: PlacementGuard) -> None:
    """Chunk (5,23) Jubilife NE: x in [160,192), z in [736,768), city plateau y0 = 1.0,
    northern skyline rim z <= 739 has y0 = 0.0."""
    y0 = 1.0

    # 1. North Boulevard Metropolitan Welcome Archway approaching Jubilife TV / Route 204
    add_welcome_archway(mb, guard, "north_arch", x_left=171.5, x_right=178.5, y0=y0, cz=741.4, clearance=3.45)

    # 2. Main Central Intersection Crisp Boulevard Crosswalks (surrounding Central Plaza!)
    add_crosswalk(mb, 172.35, 755.65, 176.65, 756.85, y0, axis="ns")
    add_crosswalk(mb, 172.35, 761.15, 176.65, 762.35, y0, axis="ns")
    add_crosswalk(mb, 170.65, 757.35, 171.85, 760.65, y0, axis="ew")
    add_crosswalk(mb, 177.15, 757.35, 178.35, 760.65, y0, axis="ew")
    # North crosswalk of Mid-South intersection (kept strictly inside chunk 016: z <= 767.85)
    add_crosswalk(mb, 172.35, 766.85, 176.65, 767.85, y0, axis="ns")

    # 3. Sleek Marble Plaza Promenade Borders framing the Central Fountain Park & Jubilife TV forecourt
    add_plaza_inlay(mb, 163.50, 761.18, 170.10, 761.82, y0)
    add_plaza_inlay(mb, 163.50, 766.18, 170.10, 766.82, y0)
    add_plaza_inlay(mb, 172.35, 744.20, 176.65, 745.10, y0)

    # 4. 4 Tall Modern Gen 5 Streetlamps framing the 4 outer blocked corners of Central Fountain Plaza
    add_modern_streetlamp(mb, guard, "ne_lamp_fountain_nw", 165.35, y0, 762.35, orient="ew")
    add_modern_streetlamp(mb, guard, "ne_lamp_fountain_ne", 168.65, y0, 762.35, orient="ew")
    add_modern_streetlamp(mb, guard, "ne_lamp_fountain_sw", 165.35, y0, 765.65, orient="ew")
    add_modern_streetlamp(mb, guard, "ne_lamp_fountain_se", 168.65, y0, 765.65, orient="ew")
    # 2 Tall Modern Streetlamps framing the East Boulevard approach from Route 203
    add_modern_streetlamp(mb, guard, "ne_lamp_east_n", 188.5, y0, 756.5, orient="ew")
    add_modern_streetlamp(mb, guard, "ne_lamp_east_s", 188.5, y0, 761.5, orient="ew")

    # 5. Sculpted Stone-Rimmed Boulevard Planters on open blocked corners
    add_boulevard_planter(mb, guard, "ne_planter_north_w", 169.15, 743.15, 170.85, 743.85, y0)
    add_boulevard_planter(mb, guard, "ne_planter_condo_e", 184.15, 751.15, 186.85, 751.85, y0)
    add_boulevard_planter(mb, guard, "ne_planter_east_s", 185.15, 763.15, 187.85, 763.85, y0)
    add_boulevard_planter(mb, guard, "ne_planter_mart_e", 182.15, 764.15, 182.85, 765.85, y0)

    # 6. Distant Castelia-style Curtain-Wall Glass Skyline Backdrop along blocked northern rim (z_local <= 3)
    #    Route 204 passage (x = 170..183) stays 100% OPEN & UNOBSTRUCTED!
    y_rim = 0.0
    # West of Route 204 (blocked x = 160..169, z = 736..739)
    add_skyline_tower(mb, guard, "ne_skyline_w1", 160.20, 736.25, 164.60, 739.35, y_rim, height=8.4, setback=True, spire=True)
    add_skyline_tower(mb, guard, "ne_skyline_w2", 165.30, 736.25, 169.75, 739.40, y_rim, height=9.5, setback=True, spire=True)
    # East of Route 204 (blocked x = 184..191, z = 736..739)
    add_skyline_tower(mb, guard, "ne_skyline_e1", 184.20, 736.25, 187.90, 739.40, y_rim, height=8.5, setback=True, spire=True)
    add_skyline_tower(mb, guard, "ne_skyline_e2", 188.35, 736.35, 191.70, 739.35, y_rim, height=6.8, setback=False, spire=False)


def populate_chunk_017(mb: MeshBuilder, guard: PlacementGuard) -> None:
    """Chunk (4,24) Jubilife SW: x in [128,160), z in [768,800), city plateau y0 = 1.0."""
    y0 = 1.0

    # 1. GTS Plaza Crosswalk & Twin Fountains Marble Promenade Inlay
    add_crosswalk(mb, 156.40, 778.35, 157.60, 781.65, y0, axis="ew")
    add_plaza_inlay(mb, 148.20, 782.20, 150.80, 789.50, y0)

    # 2. 4 Tall Modern Streetlamps framing the outer corners of the SW Twin Fountains + 1 at GTS East Plaza
    add_modern_streetlamp(mb, guard, "sw_lamp_fountain_w_nw", 144.35, y0, 785.35, orient="ew")
    add_modern_streetlamp(mb, guard, "sw_lamp_fountain_w_se", 147.65, y0, 788.65, orient="ew")
    add_modern_streetlamp(mb, guard, "sw_lamp_fountain_e_sw", 150.35, y0, 788.65, orient="ew")
    add_modern_streetlamp(mb, guard, "sw_lamp_fountain_e_ne", 153.65, y0, 785.35, orient="ew")
    add_modern_streetlamp(mb, guard, "sw_lamp_gts_e", 158.5, y0, 782.5, orient="ew")

    # 3. Sculpted Boulevard Planters along GTS Plaza & Southern Park Promenade
    add_boulevard_planter(mb, guard, "sw_planter_gts_e", 155.20, 782.15, 157.80, 782.85, y0)
    add_boulevard_planter(mb, guard, "sw_planter_park_w", 140.20, 794.15, 144.80, 794.85, y0)
    add_boulevard_planter(mb, guard, "sw_planter_park_c", 146.20, 794.15, 150.80, 794.85, y0)
    add_boulevard_planter(mb, guard, "sw_planter_park_e", 151.80, 794.15, 154.80, 794.85, y0)


def populate_chunk_018(mb: MeshBuilder, guard: PlacementGuard) -> None:
    """Chunk (4,23) Jubilife NW: x in [128,160), z in [736,768), city plateau y0 = 1.0,
    northern skyline rim z <= 739 has y0 = 0.0."""
    y0 = 1.0

    # 1. West Boulevard Crosswalks (Poketch Co. & West Plaza crossings)
    add_crosswalk(mb, 148.40, 757.35, 149.60, 760.65, y0, axis="ew")
    add_crosswalk(mb, 156.40, 757.35, 157.60, 760.65, y0, axis="ew")

    # 2. Tall Modern Streetlamps flanking West Boulevard & Poketch Co. Plaza
    add_modern_streetlamp(mb, guard, "nw_lamp_poketch_w", 140.5, y0, 755.5, orient="ew")
    add_modern_streetlamp(mb, guard, "nw_lamp_poketch_e", 155.5, y0, 755.5, orient="ew")
    add_modern_streetlamp(mb, guard, "nw_lamp_west_sw", 140.5, y0, 762.5, orient="ew")
    add_modern_streetlamp(mb, guard, "nw_lamp_west_se", 155.5, y0, 762.5, orient="ew")

    # 3. Sculpted Boulevard Planters lining West Boulevard sidewalks
    add_boulevard_planter(mb, guard, "nw_planter_n_w", 136.20, 755.15, 139.75, 755.85, y0)
    add_boulevard_planter(mb, guard, "nw_planter_n_c", 148.20, 755.15, 150.75, 755.85, y0)
    add_boulevard_planter(mb, guard, "nw_planter_s_w", 136.20, 762.15, 139.75, 762.85, y0)
    add_boulevard_planter(mb, guard, "nw_planter_s_e", 156.20, 762.15, 157.80, 762.85, y0)

    # 4. Distant Castelia-style Curtain-Wall Glass Skyline Backdrop along blocked northern rim (z_local <= 3)
    #    Starts at x >= 131.3 to keep unused warp tiles (128,736)/(129,736) untouched!
    y_rim = 0.0
    add_skyline_tower(mb, guard, "nw_skyline_1", 131.30, 736.35, 135.40, 739.30, y_rim, height=6.6, setback=False, spire=False)
    add_skyline_tower(mb, guard, "nw_skyline_2", 136.30, 736.25, 141.20, 739.40, y_rim, height=8.6, setback=True, spire=True)
    add_skyline_tower(mb, guard, "nw_skyline_3", 142.10, 736.45, 146.40, 739.45, y_rim, height=7.2, setback=False, spire=False)
    add_skyline_tower(mb, guard, "nw_skyline_4", 147.30, 736.25, 152.70, 739.40, y_rim, height=9.4, setback=True, spire=True)
    add_skyline_tower(mb, guard, "nw_skyline_5", 153.60, 736.35, 159.20, 739.40, y_rim, height=7.8, setback=True, spire=False)


POPULATORS = {
    "015": populate_chunk_015,
    "016": populate_chunk_016,
    "017": populate_chunk_017,
    "018": populate_chunk_018,
}


def build_chunk(cid: str, events: dict, tex_names: set[str], pal_names: set[str]) -> tuple[bytes, dict]:
    meta = CHUNKS[cid]
    origin = meta["origin"]
    raw_main = subprocess.check_output(
        ["git", "show", f"main:res/field/mapmodels/data/map_data_{cid}.bin"],
        cwd=str(ROOT),
    )
    u = mapdata.unpack(raw_main)
    perms = mapdata.read_permissions(u["permissions"])
    bmd = nsbmd.parse_bmd(u["model"])
    stock_mesh = nsbmd.model_to_mesh(bmd["models"][0], list(origin))

    mb = MeshBuilder()
    guard = PlacementGuard(cid, origin, perms, events)
    POPULATORS[cid](mb, guard)

    existing_mats = {m["name"] for m in stock_mesh["materials"]}
    merged_mats = list(stock_mesh["materials"])
    for m in make_jubilife_materials():
        if m["name"] not in existing_mats:
            merged_mats.append(m)
    merged_meshes = list(stock_mesh["meshes"]) + list(mb.meshes.values())

    merged_doc = {
        "name": f"map_data_{cid}",
        "origin_tile": list(origin),
        "materials": merged_mats,
        "meshes": merged_meshes,
    }
    model = nsbmd.mesh_to_model(merged_doc, origin, name=f"map_data_{cid}", pos_scale=0x80000)
    bmd_bytes = nsbmd.build_bmd([model])
    packed = mapdata.pack(u["permissions"], u["props"], bmd_bytes, u["bdhc"])

    # Round-trip & integrity assertions
    assert len(packed) < MAX_MAP_FILE_BYTES, (
        f"map_data_{cid}.bin ({len(packed)}B) exceeds {MAX_MAP_FILE_BYTES}B budget!"
    )
    u_rt = mapdata.unpack(packed)
    assert u_rt["permissions"] == u["permissions"], f"map_data_{cid}: permissions changed!"
    assert u_rt["props"] == u["props"], f"map_data_{cid}: props changed!"
    assert u_rt["bdhc"] == u["bdhc"], f"map_data_{cid}: bdhc changed!"

    bmd_rt = nsbmd.parse_bmd(u_rt["model"])
    assert len(bmd_rt["models"]) == 1
    m_rt = bmd_rt["models"][0]
    missing_tex = [mat["texture"] for mat in m_rt["materials"] if mat["texture"] not in tex_names]
    missing_pal = [mat["palette"] for mat in m_rt["materials"] if mat["palette"] not in pal_names]
    assert not missing_tex, f"map_data_{cid}: missing textures in map_texture_set_006: {missing_tex}"
    assert not missing_pal, f"map_data_{cid}: missing palettes in map_texture_set_006: {missing_pal}"

    stock_polys = sum(len(me["tris"]) + len(me["quads"]) for me in stock_mesh["meshes"])
    added_polys = sum(len(me["tris"]) + len(me["quads"]) for me in mb.meshes.values())
    stats = {
        "cid": cid,
        "label": meta["label"],
        "origin": origin,
        "stock_bytes": len(raw_main),
        "new_bytes": len(packed),
        "model_bytes": len(bmd_bytes),
        "stock_polys": stock_polys,
        "added_polys": added_polys,
        "total_polys": stock_polys + added_polys,
        "solid_tiles": len(guard.solid_tiles),
        "materials": len(m_rt["materials"]),
    }
    return packed, stats


def main() -> None:
    ap = argparse.ArgumentParser(description="Build Jubilife City Gen 5 Metropolitan map chunks 015..018.")
    ap.add_argument("--write", action="store_true", help="Write rebuilt map_data_015..018.bin")
    ap.add_argument("--dry-run", action="store_true", help="Build and verify without writing files")
    args = ap.parse_args()
    do_write = True if not args.dry_run else False
    if args.write:
        do_write = True

    assert TEXSET_PATH.exists(), f"Missing {TEXSET_PATH}; run tools/jubilife/textures.py --write first"
    tx_parsed = nsbtx.parse(TEXSET_PATH.read_bytes())
    tex_names = {t["name"] for t in tx_parsed["textures"]}
    pal_names = {p["name"] for p in tx_parsed["palettes"]}
    vram_t, vram_p = nsbtx.vram_usage(tx_parsed)

    events = json.loads(EVENTS_PATH.read_text())

    print(f"Verified map_texture_set_006: {len(tex_names)} textures, {len(pal_names)} palettes, "
          f"VRAM={vram_t + vram_p}B ({(vram_t + vram_p) / 1024:.2f} KB)")
    for cid in ("015", "016", "017", "018"):
        packed, st = build_chunk(cid, events, tex_names, pal_names)
        out_path = ROOT / f"res/field/mapmodels/data/map_data_{cid}.bin"
        if do_write:
            out_path.write_bytes(packed)
            status = "WROTE"
        else:
            status = "CHECK"
        print(
            f"  [{status}] map_data_{cid}.bin ({st['label']} {st['origin']}): "
            f"{st['stock_bytes']}B -> {st['new_bytes']}B (model={st['model_bytes']}B, "
            f"polys={st['stock_polys']}+{st['added_polys']}={st['total_polys']}, "
            f"mats={st['materials']}, verified_blocked_tiles={st['solid_tiles']})"
        )


if __name__ == "__main__":
    main()
