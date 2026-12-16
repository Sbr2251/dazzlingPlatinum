#!/usr/bin/env python3
"""Tile layout of the redesigned Route 218 — Everspring Sanctuary (Crescent Fairy Glade).

Chunks: map_data_050 (matrix col 2, row 23: x=64..95, z=736..767)
        map_data_051 (matrix col 3, row 23: x=96..127, z=736..767)
Contract: docs/everspring_redesign/PLAN.md

Arc 1 East -> West (Jubilife -> Canalave) multi-tier redesign:
  * 4 walkable elevation tiers: h=0.0 (Arrival Glades & Meadows), h=1.0 (Central Sanctuary
    Island), h=1.5/2.0 (West Bridge crest & Overlook/Fairy-Ring Terraces), h=2.5 (East
    Moonbridge crest), plus staggered 3-tier north backdrop cliffs (h=2.0/4.0/6.0), mossy
    south lagoon islets (h=0.5..1.5), and raised outer edge skirts behind the gatehouses.
  * 3-wide main cobble roads, 3-wide staircases, 3-wide odd-centered Moonbridges, and a
    15x15 odd-centered Central Island (center x=94, z=752) with a 3x3 Gardevoir Fountain
    strictly inside chunk 050 (x=93..95, z=750..752).
  * 1-wide stepping-stone spur reserved exclusively for the sacred NW Fairy-Ring secret.
  * Open foreground sightlines: zero tall trees within 2 tiles south of walkable roads,
    meadows, plaza, bridges, or staircases.

Usage:
  python3 tools/everspring/layout.py --ascii --check
  python3 tools/everspring/layout.py --anchors
"""
import json
import math
import os
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))

MAP_DATA_DIR = "res/field/mapmodels/data"
X0, X1, Z0, Z1 = 64, 127, 736, 767
CHUNKS = {50: (2, 23), 51: (3, 23)}  # chunk id -> (matrix_col, matrix_row)

# Heights in tiles (world_y = 16.0 + 16.0 * h, matching stock map_data_050/051)
GROUND_H = 0.0    # world y = 16.0 (East Arrival Glade, West Glade, SW Spiral Meadow)
WATER_H = -0.5    # world y = 8.0  (Moonlit Lagoon)
ISLAND_H = 1.0    # world y = 32.0 (Raised Central Gardevoir Sanctuary Island)
TERRACE_H = 2.0   # world y = 48.0 (East Overlook Terrace & NW Fairy-Ring Terrace)

# Tile permission values (u16: low byte = TileBehavior, 0x8000 = blocked)
BLOCK = 0x8000
WALK = 0x0000
TALL_GRASS = 0x0002          # TILE_BEHAVIOR_TALL_GRASS
WATER = 0x0015               # TILE_BEHAVIOR_WATER_SEA (Surfable)
WATER_BLOCK = 0x8015         # Decorative/railing-adjacent water (impassable even with Surf)
WARP_WEST = 0x006D           # TILE_BEHAVIOR_WARP_WEST (109, Canalave Gate)
WARP_EAST = 0x006C           # TILE_BEHAVIOR_WARP_EAST (108, Jubilife Gate)

# Tile kind -> (ascii char, permission u16, default height h)
KINDS = {
    "stairs":       ("/", WALK,        GROUND_H),
    "grass":        (".", WALK,        GROUND_H),
    "cobble":       (",", WALK,        GROUND_H),
    "plaza":        (":", WALK,        ISLAND_H),
    "plaza_edge":   (";", WALK,        GROUND_H),  # Legacy Surf landing moonstone steps (unused)
    "tallgrass":    ('"', TALL_GRASS,  GROUND_H),
    "spiral_grass": ("*", TALL_GRASS,  GROUND_H),  # Spiral Blossom Meadow tall grass
    "spiral_flw":   ("o", WALK,        GROUND_H),  # Glowing spiral blossom clearing
    "bridge":       ("=", WALK,        GROUND_H),  # West & East Arched Moonbridges
    "pier":         ("-", WALK,        GROUND_H),  # Removed legacy pier (kept in KINDS for compat)
    "water":        ("~", WATER,       WATER_H),   # Surfable lagoon water
    "water_block":  ("^", WATER_BLOCK, WATER_H),   # Decorative / railing-guarded / high-bank water
    "warp_w":       ("W", WARP_WEST,   GROUND_H),  # Canalave Gate warp (70, 754..755)
    "warp_e":       ("E", WARP_EAST,   GROUND_H),  # Jubilife Gate warp (121, 758..759)
    "fountain":     ("F", BLOCK,       ISLAND_H),  # Gardevoir Fountain 3x3 (93..95, 750..752)
    "crystal":      ("C", BLOCK,       ISLAND_H),  # Rift Conduit Crystal 2x1 (97..98, 747)
    "tree":         ("T", BLOCK,       GROUND_H),  # Sakura / Wisteria blossom tree
    "cliff":        ("#", BLOCK,       GROUND_H),  # Mossy moonstone terrace/backdrop cliff
    "rock":         ("r", BLOCK,       GROUND_H),  # Low mossy coastal boulder (open sightlines)
    "islet":        ("i", BLOCK,       ISLAND_H),  # South lagoon mossy rock islet (h=0.5..1.5)
    "mushroom":     ("m", BLOCK,       GROUND_H),  # Glowing fairy mushroom cluster
    "lantern":      ("l", BLOCK,       GROUND_H),  # Fairy / spirit lantern post
    "gate_pad":     ("G", BLOCK,       GROUND_H),  # Behind gatehouse props (model 40)
}

# ---------------------------------------------------------------------------
# Single Source of Truth: Exact Anchor Coordinates (PLAN.md Section 3)
# ---------------------------------------------------------------------------

GATE_WEST_WARPS = [(70, 754), (70, 755)]
GATE_EAST_WARPS = [(121, 758), (121, 759)]

# Gardevoir Fountain (3x3 blocked, 100% inside chunk 050: x <= 95) & standing tiles
FOUNTAIN_RECT = (93, 750, 95, 752)
FOUNTAIN_BG_EVENTS = [(93, 752), (94, 752), (95, 752)]
FOUNTAIN_STAND_TILES = [(93, 753), (94, 753), (95, 753)]

# Rift Conduit Crystal Pillar (2x1 blocked, chunk 051) & standing tiles
CRYSTAL_RECT = (97, 747, 98, 747)
CRYSTAL_BG_EVENTS = [(97, 747), (98, 747)]
CRYSTAL_STAND_TILES = [(97, 748), (98, 748)]

# Major zone rectangles (inclusive x0, z0, x1, z1)
WEST_BRIDGE_RECT = (82, 751, 86, 753)      # 3-wide, chunk 050 (h: 0.0 -> 1.5 -> 1.0)
EAST_BRIDGE_RECT = (102, 751, 106, 753)    # 3-wide, chunk 051 (h: 1.0 -> 2.5 -> 2.0)
BRIDGES = [WEST_BRIDGE_RECT, EAST_BRIDGE_RECT]

WEST_BRIDGE_HEIGHTS = {82: 0.5, 83: 1.0, 84: 1.5, 85: 1.5, 86: 1.0}
EAST_BRIDGE_HEIGHTS = {102: 1.5, 103: 2.0, 104: 2.5, 105: 2.5, 106: 2.0}

WEST_STAIRS_RECT = (75, 749, 77, 751)      # 3-wide, chunk 050 (z=748 h=2.0 -> z=752 h=0.0)
EAST_STAIRS_RECT = (115, 752, 117, 754)    # 3-wide, chunk 051 (z=751 h=2.0 -> z=755 h=0.0)
STAIRS = [WEST_STAIRS_RECT, EAST_STAIRS_RECT]

CENTRAL_ISLAND_RECT = (87, 745, 101, 759)  # 15x15 odd-centered at (94, 752), h=1.0
NW_TERRACE_RECT = (73, 744, 79, 748)       # h=2.0 Fairy-Ring Terrace
EAST_OVERLOOK_RECT = (107, 745, 119, 753)  # h=2.0 East Overlook Terrace

# Asymmetric North Backdrop Waterfalls (inclusive x0, z0, x1, z1):
#   1. Grand hero cascade centered behind the Gardevoir Fountain (x=92..95)
#   2. Staggered narrower eastern cascade framing the East Overlook (x=103..104)
WATERFALLS = [
    (92, 736, 95, 741),
    (103, 736, 104, 740),
]

# South Lagoon mossy rock islets: {(x, z): h}
SOUTH_ISLETS = {
    # West-central rocky islet
    (86, 764): 1.0, (87, 764): 1.5, (87, 765): 0.5,
    # Central-south rocky islet
    (95, 765): 1.0, (96, 764): 0.5, (96, 765): 1.5, (97, 765): 0.5,
    # East-south rocky islet
    (104, 764): 1.5, (105, 764): 1.0, (105, 765): 0.5,
}

# Surf lanes & East Lower Surf Cove Landing (legacy EAST_SURF_LANDING kept empty; pier removed)
EAST_SURF_LANDING = []
EAST_COVE_LANDING = [(109, 757), (109, 758), (110, 757), (110, 758)]
EAST_SURF_CHANNEL_NORTH = (103, 745, 105, 749)
EAST_SURF_CHANNEL_SOUTH = (103, 755, 105, 760)
EAST_PIER_RECT = None
SPIRAL_MEADOW_CENTER = (79.0, 760.0)

# Coord events: Route218_RivalScene at East & West bridge landings (x=100, z=751..753 & x=88, z=751..753, y=2)
RIVAL_COORD_EVENT_RECTS = [
    (100, 751, 100, 753),
    (88, 751, 88, 753),
]
RIVAL_COORD_EVENT_RECT = RIVAL_COORD_EVENT_RECTS[0]

# Object events (all sit on walkable ground/terrace/island tiles)
ANCHORS = {
    "LOCALID_EVERSPRING_RIVAL":         (97, 749),
    "LOCALID_RIFT_RESEARCHER":          (89, 748),
    "LOCALID_EVERSPRING_CLEFAIRY_WEST": (79, 760),
    "LOCALID_EVERSPRING_CLEFAIRY_EAST": (109, 747),
    "LOCALID_EVERSPRING_ITEM_WEST":     (76, 745),
    "LOCALID_EVERSPRING_ITEM_EAST":     (114, 746),
    "LOCALID_EVERSPRING_SIGN_WEST":     (73, 752),
    "LOCALID_EVERSPRING_SIGN_EAST":     (119, 756),
    "LOCALID_EVERSPRING_ALPHA":         (112, 747),
}

WEST_FOOT_ANCHORS = [
    "LOCALID_RIFT_RESEARCHER",
    "LOCALID_EVERSPRING_CLEFAIRY_WEST",
    "LOCALID_EVERSPRING_ITEM_WEST",
    "LOCALID_EVERSPRING_SIGN_WEST",
]

EAST_FOOT_ANCHORS = [
    "LOCALID_EVERSPRING_RIVAL",
    "LOCALID_EVERSPRING_CLEFAIRY_EAST",
    "LOCALID_EVERSPRING_ITEM_EAST",
    "LOCALID_EVERSPRING_SIGN_EAST",
    "LOCALID_EVERSPRING_ALPHA",
]

# Stock gatehouse props kept verbatim (model 40 = gate_b)
# map_data_050: prop 1 at world (67.0, h=0.0, 755.0) -> raw_pos [-851968, 65536, 196608]
# map_data_051: prop 0 at world (125.0, h=0.0, 759.0) -> raw_pos [851968, 65536, 458752]
GATE_PROPS = {
    50: [dict(model=40, pos=[-851968, 65536, 196608], rot=[0, 0, 0], scale=[4096, 4096, 4096], dummy=[0, 0])],
    51: [dict(model=40, pos=[851968, 65536, 458752], rot=[0, 0, 0], scale=[4096, 4096, 4096], dummy=[0, 0])],
}


def in_rect(r, x, z):
    return r[0] <= x <= r[2] and r[1] <= z <= r[3]


def spiral_field(x, z):
    """3-arm logarithmic spiral blossom field centered at SPIRAL_MEADOW_CENTER: sin(3*theta - 1.55*r)."""
    dx = x + 0.5 - SPIRAL_MEADOW_CENTER[0]
    dz = z + 0.5 - SPIRAL_MEADOW_CENTER[1]
    r = math.hypot(dx, dz)
    theta = math.atan2(dz, dx)
    return math.sin(3.0 * theta - 1.55 * r)


def is_island_octagon(x, z):
    """Octagonal Central Gardevoir Sanctuary Island: x=87..101, z=745..759 (15x15) with 2-tile chamfered corners."""
    x0, z0, x1, z1 = CENTRAL_ISLAND_RECT
    if not (x0 <= x <= x1 and z0 <= z <= z1):
        return False
    if (x - x0) + (z - z0) < 2:
        return False
    if (x1 - x) + (z - z0) < 2:
        return False
    if (x - x0) + (z1 - z) < 2:
        return False
    if (x1 - x) + (z1 - z) < 2:
        return False
    return True


def north_cliff_lip(x):
    """Staggered curved cliff lip (z in 740..742) across the northern lagoon backdrop x=81..107.
    Recesses cleanly at the two asymmetric waterfall clefts and advances on rocky promontories,
    always leaving z=743 open for the northern lagoon Surf channel.
    """
    for wx0, _, wx1, wz1 in WATERFALLS:
        if wx0 <= x <= wx1:
            return wz1
    # Asymmetric sculptural promontories flanking the two cascades
    if x in (81, 82, 106, 107):
        return 742
    if 85 <= x <= 89 or 97 <= x <= 100:
        return 742
    if x in (83, 84, 90, 91, 96, 101, 102, 105):
        return 741
    return 741


_CACHE = {}


def tiles():
    """Return {(x, z): (perm_u16, h, kind)} for x=64..127, z=736..767."""
    if "tiles" in _CACHE:
        return _CACHE["tiles"]

    grid = {}

    def put(x, z, kind, h=None):
        _, perm, default_h = KINDS[kind]
        grid[(x, z)] = (perm, default_h if h is None else h, kind)

    def fill(rect, kind, h=None):
        for x in range(rect[0], rect[2] + 1):
            for z in range(rect[1], rect[3] + 1):
                put(x, z, kind, h=h)

    # -----------------------------------------------------------------------
    # 1. Deep border woodland backdrop everywhere
    # -----------------------------------------------------------------------
    fill((X0, Z0, X1, Z1), "tree")

    # -----------------------------------------------------------------------
    # 2. Crescent Moonlit Lagoon basin (water) wrapping around the central island
    # -----------------------------------------------------------------------
    # North lagoon channel & headwater pool (z=736..744, x=81..107)
    fill((81, Z0, 107, 744), "water")
    # West lagoon channel around West Moonbridge (x=82..86, z=744..763)
    fill((82, 744, 86, 763), "water")
    # East lagoon channel around East Moonbridge (x=102..106, z=744..763)
    fill((102, 744, 106, 763), "water")
    # South lagoon crescent bay (x=82..111, z=759..767)
    fill((82, 759, 108, Z1), "water")
    fill((107, 755, 108, 764), "water")
    fill((109, 759, 111, 763), "water")
    fill((109, 764, 111, Z1), "water")
    # Organic curved outer basin shaping around island center (94.5, 752.0)
    for z in range(742, 766):
        for x in range(82, 109):
            dx = (x + 0.5 - 94.5) / 13.5
            dz = (z + 0.5 - 752.5) / 11.5
            if math.hypot(dx, dz) <= 1.0:
                put(x, z, "water")

    # -----------------------------------------------------------------------
    # 3. North Backdrop Staggered 3-Tier Cliffs (x=81..107, z=736..lip<=742)
    # -----------------------------------------------------------------------
    for x in range(81, 108):
        lip = north_cliff_lip(x)
        in_fall = any(wx0 <= x <= wx1 for wx0, _, wx1, _ in WATERFALLS)
        for z in range(Z0, lip + 1):
            if in_fall:
                # Two-step plunge ledges behind the active waterfall chutes
                if z <= 737:
                    ch = 6.0
                elif z <= 739:
                    ch = 4.0
                else:
                    ch = 2.0
            else:
                # Staggered rocky promontories (h = 6.0 -> 4.0 -> 2.0)
                top_edge = 738 if (x in (86, 87, 88, 98, 99, 106, 107)) else 737
                mid_edge = 740 if (x in (85, 86, 87, 88, 97, 98, 99, 100, 106, 107)) else 739
                if z <= top_edge:
                    ch = 6.0
                elif z <= mid_edge:
                    ch = 4.0
                else:
                    ch = 2.0
            put(x, z, "cliff", h=ch)

    # -----------------------------------------------------------------------
    # 4. West Blossom Glade (x=70..81, z=751..756, h=0.0) & NW Terrace (h=2.0)
    # -----------------------------------------------------------------------
    fill((71, 751, 81, 756), "grass", h=GROUND_H)
    # Curving 3-wide moonstone cobble road from Canalave Gate (70, 754..755)
    # straight into West Arched Moonbridge (82, 751..753)
    fill((71, 753, 76, 755), "cobble", h=GROUND_H)
    fill((77, 752, 79, 754), "cobble", h=GROUND_H)
    fill((80, 751, 81, 753), "cobble", h=GROUND_H)
    put(80, 754, "cobble", h=GROUND_H)
    # Stair landing at bottom of NW staircase (x=75..77, z=752)
    fill((75, 752, 77, 752), "cobble", h=GROUND_H)

    # West Sign at (73, 752) on level grass verge north of the 3-wide road
    put(71, 751, "tree", h=TERRACE_H)
    put(73, 752, "grass", h=GROUND_H)
    put(71, 752, "lantern", h=GROUND_H)

    # West North Lagoon Surf Cove (x=81, z=749..750 at h=0.0 -> meets water at (82, 749))
    put(81, 750, "grass", h=GROUND_H)
    put(81, 749, "grass", h=GROUND_H)
    put(81, 748, "rock", h=GROUND_H)

    # NW Fairy-Ring Terrace (x=73..79, z=744..748, h=2.0)
    fill(NW_TERRACE_RECT, "grass", h=TERRACE_H)
    # Organic corner trees on far north corners only (never south of walkable terrace)
    put(73, 744, "tree", h=TERRACE_H)
    put(79, 744, "tree", h=TERRACE_H)
    # Open fairy ring of glowing mushrooms framing the sacred alcove
    for mx, mz in [(74, 745), (78, 745), (74, 747), (78, 747)]:
        put(mx, mz, "mushroom", h=TERRACE_H)
    # Blossom ring & 1-wide secret stepping-stone spur (x=76, z=746..748) to West Item (76, 745)
    fill((75, 745, 77, 748), "spiral_flw", h=TERRACE_H)
    for sz in (746, 747, 748):
        put(76, sz, "cobble", h=TERRACE_H)
    put(76, 745, "spiral_flw", h=TERRACE_H)

    # Retaining cliffs flanking NW Staircase (x=73..74 and x=78..79, z=749..751)
    for cx in (73, 74, 78, 79):
        put(cx, 749, "cliff", h=2.0)
        put(cx, 750, "cliff", h=1.0)
        put(cx, 751, "cliff", h=0.25)
    # East flank of NW terrace sealing h=2.0 from the lagoon/cove
    fill((80, 744, 80, 748), "tree", h=TERRACE_H)
    put(80, 749, "cliff", h=1.0)
    put(80, 750, "cliff", h=0.25)
    # West & north woodland shoulders of NW terrace at h=2.0
    fill((72, 744, 72, 751), "tree", h=TERRACE_H)
    fill((72, 743, 80, 743), "tree", h=TERRACE_H)

    # 3-wide NW Staircase (x=75..77, z=749..751, h=1.5, 1.0, 0.5)
    for sx in range(WEST_STAIRS_RECT[0], WEST_STAIRS_RECT[2] + 1):
        for sz in range(WEST_STAIRS_RECT[1], WEST_STAIRS_RECT[3] + 1):
            put(sx, sz, "stairs", h=(752 - sz) * 0.5)

    # -----------------------------------------------------------------------
    # 5. SW Spiral Blossom Meadow (x=73..84, z=756..763, h=0.0)
    #    Organic scalloped crescent hugging the SW lagoon; open southern sightlines!
    # -----------------------------------------------------------------------
    # Clear low-prop buffer south of West Road (x=71..72, z=756..758) so zero trees sit south of road
    put(71, 756, "grass", h=GROUND_H)
    put(72, 756, "grass", h=GROUND_H)
    put(71, 757, "rock", h=GROUND_H)
    put(72, 757, "grass", h=GROUND_H)
    put(71, 758, "rock", h=GROUND_H)
    put(72, 758, "rock", h=GROUND_H)

    # Scalloped crescent tall-grass envelope
    sw_rows = {
        756: (73, 82),
        757: (73, 83),
        758: (73, 84),
        759: (73, 84),
        760: (74, 84),
        761: (74, 83),
        762: (75, 82),
        763: (76, 81),
    }
    for z, (rx0, rx1) in sw_rows.items():
        for x in range(rx0, rx1 + 1):
            val = spiral_field(x, z)
            if val > 0.50 and (x, z) != ANCHORS["LOCALID_EVERSPRING_CLEFAIRY_WEST"]:
                put(x, z, "spiral_grass", h=GROUND_H)
            else:
                put(x, z, "tallgrass", h=GROUND_H)

    # Open flower entrance neck from West Road into Spiral Meadow
    fill((74, 756, 76, 756), "spiral_flw", h=GROUND_H)
    # Generous wildflower clearings around Clefairy West (79, 760) & shore accents
    for fx, fz in [
        (79, 760), (78, 760), (80, 760), (79, 759), (79, 761), (78, 759),
        (84, 759), (83, 760), (76, 762),
    ]:
        put(fx, fz, "spiral_flw", h=GROUND_H)

    # Low framing rocks & glowing mushrooms along the SW meadow perimeter (NO tall trees!)
    for mx, mz in [(73, 760), (74, 762), (77, 764)]:
        put(mx, mz, "mushroom", h=GROUND_H)
    for rx, rz in [
        (72, 759), (72, 760), (72, 761), (72, 762),
        (73, 761), (73, 762), (73, 763),
        (74, 763), (75, 763),
        (74, 764), (75, 764), (76, 764), (78, 764), (79, 764), (80, 764), (81, 764),
        (75, 765), (76, 765), (77, 765), (78, 765), (79, 765), (80, 765), (81, 765),
    ]:
        put(rx, rz, "rock", h=GROUND_H)
    # Keep water directly east of SW meadow cleanly open
    put(82, 764, "water")
    put(82, 765, "water")

    # -----------------------------------------------------------------------
    # 6. West Arched Moonbridge (x=82..86, z=751..753, 3-wide, chunk 050)
    # -----------------------------------------------------------------------
    for bx in range(WEST_BRIDGE_RECT[0], WEST_BRIDGE_RECT[2] + 1):
        bh = WEST_BRIDGE_HEIGHTS[bx]
        for bz in range(WEST_BRIDGE_RECT[1], WEST_BRIDGE_RECT[3] + 1):
            put(bx, bz, "bridge", h=bh)
        # Guard north/south edges with water_block railings
        put(bx, 750, "water_block")
        put(bx, 754, "water_block")

    # -----------------------------------------------------------------------
    # 7. Raised Central Gardevoir Sanctuary Island (x=87..101, z=745..759, h=1.0)
    # -----------------------------------------------------------------------
    for z in range(CENTRAL_ISLAND_RECT[1], CENTRAL_ISLAND_RECT[3] + 1):
        for x in range(CENTRAL_ISLAND_RECT[0], CENTRAL_ISLAND_RECT[2] + 1):
            if is_island_octagon(x, z):
                put(x, z, "plaza", h=ISLAND_H)

    # Gardevoir Fountain (3x3 blocked, 100% inside chunk 050: x=93..95, z=750..752)
    fill(FOUNTAIN_RECT, "fountain", h=ISLAND_H)
    # Rift Conduit Crystal Pillar (2x1 blocked, chunk 051: x=97..98, z=747)
    fill(CRYSTAL_RECT, "crystal", h=ISLAND_H)

    # Subtle blossom accents ONLY on far north edge (zero obstruction of rose window or Rift Crystal)
    put(89, 745, "tree", h=ISLAND_H)
    put(99, 745, "tree", h=ISLAND_H)
    # Clustered glowing mushrooms on north shoulder
    for mx, mz in [(92, 745), (94, 745), (96, 745)]:
        put(mx, mz, "mushroom", h=ISLAND_H)
    # Zone-coded spirit lanterns at the 4 clean diagonal shoulders of the octagon
    for lx, lz in [(88, 747), (100, 747), (88, 757), (100, 757)]:
        put(lx, lz, "lantern", h=ISLAND_H)

    # Guard the 8 diagonal-bisected water tiles hugging the octagon chamfers
    # and the straight north/south island moat rims (no high-bank Surf dismounts)
    for wx, wz in [
        (88, 745), (87, 746),
        (100, 745), (101, 746),
        (87, 758), (88, 759),
        (101, 758), (100, 759),
    ]:
        put(wx, wz, "water_block")
    for wx in range(89, 100):
        put(wx, 744, "water_block")
        put(wx, 760, "water_block")

    # -----------------------------------------------------------------------
    # 8. Sweeping East Moonbridge (x=102..106, z=751..753, 3-wide, chunk 051)
    # -----------------------------------------------------------------------
    for bx in range(EAST_BRIDGE_RECT[0], EAST_BRIDGE_RECT[2] + 1):
        bh = EAST_BRIDGE_HEIGHTS[bx]
        for bz in range(EAST_BRIDGE_RECT[1], EAST_BRIDGE_RECT[3] + 1):
            put(bx, bz, "bridge", h=bh)
        put(bx, 750, "water_block")
        put(bx, 754, "water_block")

    # -----------------------------------------------------------------------
    # 9. East Overlook Terrace (x=107..119, z=745..753, h=2.0) — NO flat pier!
    # -----------------------------------------------------------------------
    fill(EAST_OVERLOOK_RECT, "grass", h=TERRACE_H)
    # Organic wisteria trees ONLY behind (north/east of) the terrace
    fill((107, 744, 120, 744), "tree", h=TERRACE_H)
    fill((120, 745, 120, 751), "tree", h=TERRACE_H)
    put(119, 745, "tree", h=TERRACE_H)
    put(119, 746, "tree", h=TERRACE_H)

    # 3-wide cobble promenade: top of East Staircase (115..117, 749..751) curving
    # cleanly west (107..114, 751..753) straight into the Sweeping East Moonbridge
    fill((114, 749, 117, 751), "cobble", h=TERRACE_H)
    fill((112, 750, 113, 753), "cobble", h=TERRACE_H)
    fill((107, 751, 113, 753), "cobble", h=TERRACE_H)

    # Subtle blossom trail to Item East (114, 746) — keep Clefairy East clearing on seamless 'grass'
    # so zero dark-green rectangular turf seam appears on the East Overlook!
    put(114, 748, "cobble", h=TERRACE_H)
    put(114, 747, "cobble", h=TERRACE_H)

    # Cozy overlook terrace lanterns & mushrooms
    put(108, 750, "lantern", h=TERRACE_H)
    put(118, 750, "lantern", h=TERRACE_H)
    for mx, mz in [(111, 745), (116, 746), (118, 748)]:
        put(mx, mz, "mushroom", h=TERRACE_H)

    # Retaining bluff wall separating East Overlook Terrace (h=2.0) from East Staircase
    # and East Arrival Glade (h=0.0)
    put(114, 752, "cliff", h=2.0)
    put(114, 753, "cliff", h=1.0)
    fill((107, 754, 114, 754), "cliff", h=1.0)
    for cx in (118, 119, 120):
        put(cx, 752, "cliff", h=1.5)
        put(cx, 753, "cliff", h=1.0)
        put(cx, 754, "cliff", h=0.25)

    # 3-wide East Grand Staircase (x=115..117, z=752..754, h=1.5, 1.0, 0.5)
    for sx in range(EAST_STAIRS_RECT[0], EAST_STAIRS_RECT[2] + 1):
        for sz in range(EAST_STAIRS_RECT[1], EAST_STAIRS_RECT[3] + 1):
            put(sx, sz, "stairs", h=(755 - sz) * 0.5)

    # -----------------------------------------------------------------------
    # 10. East Arrival Glade (x=109..120, z=755..760, h=0.0)
    # -----------------------------------------------------------------------
    fill((110, 755, 120, 760), "grass", h=GROUND_H)
    # Curving 3-wide moonstone cobble road from Jubilife Gate (121, 758..759)
    # north-west into the East Grand Staircase landing (115..117, 755)
    fill((118, 757, 120, 759), "cobble", h=GROUND_H)
    fill((116, 756, 118, 758), "cobble", h=GROUND_H)
    fill((115, 755, 117, 757), "cobble", h=GROUND_H)
    put(117, 758, "cobble", h=GROUND_H)
    put(117, 759, "cobble", h=GROUND_H)

    # East Sign at (119, 756) on level grass beside the 3-wide arrival road
    put(119, 756, "grass", h=GROUND_H)
    put(120, 755, "lantern", h=GROUND_H)

    # East Lower Surf Cove Landing (x=109..110, z=757..758, h=0.0) touching South Lagoon
    put(109, 755, "rock", h=GROUND_H)
    put(109, 756, "grass", h=GROUND_H)
    for lx, lz in EAST_COVE_LANDING:
        put(lx, lz, "grass", h=GROUND_H)
    put(109, 758, "spiral_flw", h=GROUND_H)
    put(109, 759, "water")
    put(110, 759, "grass", h=GROUND_H)
    put(110, 760, "water")
    put(111, 760, "water")

    # Organic Crescent East Tall Grass pocket (NEVER square, NEVER blocks main road,
    # with 4 internal bare flower clearings)
    east_tg_rows = {
        755: (111, 114),
        756: (110, 114),
        757: (111, 114),
        758: (111, 115),
        759: (111, 116),
        760: (112, 117),
    }
    for z, (rx0, rx1) in east_tg_rows.items():
        for x in range(rx0, rx1 + 1):
            put(x, z, "tallgrass", h=GROUND_H)
    for fx, fz in [(113, 755), (111, 756), (112, 758), (114, 759), (112, 760)]:
        put(fx, fz, "spiral_flw", h=GROUND_H)

    # Open southern foreground below East Arrival Glade (low rocks/mushrooms/water, NO tall trees!)
    put(118, 760, "rock", h=GROUND_H)
    put(119, 760, "mushroom", h=GROUND_H)
    put(120, 760, "rock", h=GROUND_H)
    fill((112, 761, 120, 761), "rock", h=GROUND_H)
    put(115, 761, "mushroom", h=GROUND_H)
    put(112, 762, "water")
    put(113, 762, "water")
    fill((114, 762, 120, 762), "rock", h=GROUND_H)
    put(112, 763, "water")
    put(113, 763, "water")
    fill((114, 763, 121, 763), "rock", h=GROUND_H)
    fill((112, 764, 121, 764), "cliff", h=0.5)

    # -----------------------------------------------------------------------
    # 11. South Lagoon Mossy Rock Islets (z=764..765, h=0.5..1.5, BLOCK)
    # -----------------------------------------------------------------------
    for (ix, iz), ih in SOUTH_ISLETS.items():
        put(ix, iz, "islet", h=ih)

    # -----------------------------------------------------------------------
    # 12. Gatehouse footprints & warps (NEVER MOVE!)
    # -----------------------------------------------------------------------
    # West Canalave Gatehouse prop 40 at (67.0, 755.0): x=64..70, z=752..758 (h=0.0)
    fill((64, 752, 70, 758), "gate_pad", h=GROUND_H)
    for wx, wz in GATE_WEST_WARPS:
        put(wx, wz, "warp_w", h=GROUND_H)

    # East Jubilife Gatehouse prop 40 at (125.0, 759.0): x=121..127, z=756..762 (h=0.0)
    fill((121, 756, 127, 762), "gate_pad", h=GROUND_H)
    for wx, wz in GATE_EAST_WARPS:
        put(wx, wz, "warp_e", h=GROUND_H)

    # -----------------------------------------------------------------------
    # 13. Outer Edge Skirts (stepped border heights behind gatehouses & far north)
    #     Keeps gatehouse footprints at h=0.0 while hiding edge void under Gen 5 cameras.
    # -----------------------------------------------------------------------
    for (x, z), (perm, h, kind) in list(grid.items()):
        if kind != "tree":
            continue
        skirt_h = h
        # Far west skirt (x=64..69)
        if x <= 65:
            skirt_h = max(skirt_h, 3.0)
        elif x <= 67:
            skirt_h = max(skirt_h, 2.0)
        elif x <= 69:
            skirt_h = max(skirt_h, 1.5)
        # Far east skirt (x=122..127)
        if x >= 126:
            skirt_h = max(skirt_h, 3.0)
        elif x >= 124:
            skirt_h = max(skirt_h, 2.0)
        elif x >= 122:
            skirt_h = max(skirt_h, 1.5)
        # Far north woodland ridge (z=736..742, outside north lagoon cliffs)
        if z <= 737:
            skirt_h = max(skirt_h, 4.0)
        elif z <= 739:
            skirt_h = max(skirt_h, 3.0)
        elif z <= 742:
            skirt_h = max(skirt_h, 2.5)
        elif z <= 744 and (x <= 80 or x >= 107):
            skirt_h = max(skirt_h, 2.0)
        # Far east trees immediately behind East Overlook Terrace stay >= TERRACE_H
        if x >= 120 and z <= 751:
            skirt_h = max(skirt_h, TERRACE_H)
        grid[(x, z)] = (perm, skirt_h, kind)

    # -----------------------------------------------------------------------
    # 14. No high-bank Surf dismounts: guard any water adjacent to walkable h > 0 land
    # -----------------------------------------------------------------------
    for (x, z), (perm, h, kind) in list(grid.items()):
        if perm == WATER and any(is_land_walkable(grid, *p) and grid[p][1] > 0
                                 for p in neighbours(x, z)):
            put(x, z, "water_block")

    # -----------------------------------------------------------------------
    # 15. Ensure all 4 outer perimeter borders of the 64x32 block are strictly impassable
    # -----------------------------------------------------------------------
    for x in range(X0, X1 + 1):
        for z in (Z0, Z1):
            if grid[(x, z)][2] in ("water", "water_block"):
                put(x, z, "water_block")
            elif not (grid[(x, z)][0] & BLOCK):
                put(x, z, "tree")
    for z in range(Z0, Z1 + 1):
        for x in (X0, X1):
            if grid[(x, z)][2] in ("water", "water_block"):
                put(x, z, "water_block")
            elif not (grid[(x, z)][0] & BLOCK):
                put(x, z, "tree")

    _CACHE["tiles"] = grid
    return grid


# ---------------------------------------------------------------------------
# Reachability & Validation Checks
# ---------------------------------------------------------------------------

def is_land_walkable(grid, x, z):
    v = grid.get((x, z))
    if v is None:
        return False
    perm = v[0]
    if perm & BLOCK:
        return False
    return (perm & 0xFF) != WATER


def is_surf_traversable(grid, x, z):
    v = grid.get((x, z))
    if v is None:
        return False
    perm = v[0]
    return not (perm & BLOCK)


def neighbours(x, z):
    return [(x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)]


def bfs(grid, start, allow_surf=False):
    pred = is_surf_traversable if allow_surf else is_land_walkable
    if not pred(grid, *start):
        return set()
    seen = {start}
    queue = [start]
    while queue:
        x, z = queue.pop(0)
        for n in neighbours(x, z):
            if n not in seen and pred(grid, *n) and abs(grid[n][1] - grid[x, z][1]) <= 0.5:
                seen.add(n)
                queue.append(n)
    return seen


def stock_warp_behaviors():
    """Read stock warp tile behaviors at HEAD from git (or disk fallback)."""
    out = {}
    for cid, cx, coords in [(50, 2, GATE_WEST_WARPS), (51, 3, GATE_EAST_WARPS)]:
        rel = f"{MAP_DATA_DIR}/map_data_{cid:03d}.bin"
        try:
            raw = subprocess.run(["git", "-C", ROOT, "show", f"HEAD:{rel}"],
                                 check=True, capture_output=True).stdout
        except Exception:
            raw = open(os.path.join(ROOT, rel), "rb").read()
        p_size = struct.unpack_from("<I", raw, 0)[0]
        perm = struct.unpack("<1024H", raw[16:16 + p_size])
        for wx, wz in coords:
            lx, lz = wx - cx * 32, wz - 736
            out[(wx, wz)] = perm[lz * 32 + lx]
    return out


def checks():
    grid = tiles()
    res = []

    # 1. Exact warp coordinates & behaviors matching stock
    stock_w = stock_warp_behaviors()
    for p in GATE_WEST_WARPS:
        v = grid[p][0]
        res.append((f"Canalave Gate warp {p} has behavior 0x{WARP_WEST:04x} (stock 0x{stock_w[p]:04x})",
                    v == WARP_WEST and v == stock_w[p]))
    for p in GATE_EAST_WARPS:
        v = grid[p][0]
        res.append((f"Jubilife Gate warp {p} has behavior 0x{WARP_EAST:04x} (stock 0x{stock_w[p]:04x})",
                    v == WARP_EAST and v == stock_w[p]))

    # 2. Odd-centered Central Island (15x15 at h=1.0), 3x3 Fountain in chunk 050, Crystal in chunk 051
    ix0, iz0, ix1, iz1 = CENTRAL_ISLAND_RECT
    res.append(("Central Island (87..101, 745..759) is 15x15 odd-centered at (94, 752)",
                (ix1 - ix0 + 1) == 15 and (iz1 - iz0 + 1) == 15 and (ix0 + ix1) // 2 == 94 and (iz0 + iz1) // 2 == 752))
    island_h_ok = all(grid[(x, z)][1] == ISLAND_H
                      for x in range(ix0, ix1 + 1)
                      for z in range(iz0, iz1 + 1)
                      if is_island_octagon(x, z))
    res.append(("All Central Island octagon tiles sit at h=1.0", island_h_ok))

    fx0, fz0, fx1, fz1 = FOUNTAIN_RECT
    f_blocked = all((grid[(x, z)][0] & BLOCK) and grid[(x, z)][1] == ISLAND_H
                    for x in range(fx0, fx1 + 1)
                    for z in range(fz0, fz1 + 1))
    res.append(("Gardevoir Fountain (93..95, 750..752) is 3x3 blocked, odd-width, 100% in chunk 050",
                f_blocked and (fx1 - fx0 + 1) == 3 and (fz1 - fz0 + 1) == 3 and fx1 <= 95))
    res.append(("Fountain plaque standing tiles (93..95, 753) are walkable at h=1.0",
                all(is_land_walkable(grid, *p) and grid[p][1] == ISLAND_H for p in FOUNTAIN_STAND_TILES)))

    cx0, cz0, cx1, cz1 = CRYSTAL_RECT
    c_blocked = all((grid[(x, z)][0] & BLOCK) and grid[(x, z)][1] == ISLAND_H
                    for x in range(cx0, cx1 + 1)
                    for z in range(cz0, cz1 + 1))
    res.append(("Rift Conduit Crystal (97..98, 747) is 2x1 blocked in chunk 051 at h=1.0",
                c_blocked and cx0 >= 96))
    res.append(("Rift Conduit standing tiles (97..98, 748) are walkable at h=1.0",
                all(is_land_walkable(grid, *p) and grid[p][1] == ISLAND_H for p in CRYSTAL_STAND_TILES)))

    # 3. Odd-width bridges & staircases, exact asymmetric heights, chunk containment, no legacy pier
    bridges_odd = all((b[3] - b[1] + 1) == 3 for b in BRIDGES)
    stairs_odd = all((s[2] - s[0] + 1) == 3 for s in STAIRS)
    res.append(("Both Moonbridges and both Staircases are 3 tiles wide (odd width)", bridges_odd and stairs_odd))

    wb_ok = all(is_land_walkable(grid, x, z) and grid[(x, z)][1] == WEST_BRIDGE_HEIGHTS[x]
                for x in range(WEST_BRIDGE_RECT[0], WEST_BRIDGE_RECT[2] + 1)
                for z in range(WEST_BRIDGE_RECT[1], WEST_BRIDGE_RECT[3] + 1))
    wb_rails = all(grid[(x, 750)][0] == WATER_BLOCK and grid[(x, 754)][0] == WATER_BLOCK
                   for x in range(WEST_BRIDGE_RECT[0], WEST_BRIDGE_RECT[2] + 1))
    res.append(("West Arched Moonbridge (82..86, 751..753) matches h=0.5,1.0,1.5,1.5,1.0 in chunk 050 with rails",
                wb_ok and wb_rails and WEST_BRIDGE_RECT[2] <= 95))

    eb_ok = all(is_land_walkable(grid, x, z) and grid[(x, z)][1] == EAST_BRIDGE_HEIGHTS[x]
                for x in range(EAST_BRIDGE_RECT[0], EAST_BRIDGE_RECT[2] + 1)
                for z in range(EAST_BRIDGE_RECT[1], EAST_BRIDGE_RECT[3] + 1))
    eb_rails = all(grid[(x, 750)][0] == WATER_BLOCK and grid[(x, 754)][0] == WATER_BLOCK
                   for x in range(EAST_BRIDGE_RECT[0], EAST_BRIDGE_RECT[2] + 1))
    res.append(("Sweeping East Moonbridge (102..106, 751..753) matches h=1.5,2.0,2.5,2.5,2.0 in chunk 051 with rails",
                eb_ok and eb_rails and EAST_BRIDGE_RECT[0] >= 96))

    ws_ok = all(is_land_walkable(grid, x, z) and grid[(x, z)][1] == (752 - z) * 0.5
                for x in range(WEST_STAIRS_RECT[0], WEST_STAIRS_RECT[2] + 1)
                for z in range(WEST_STAIRS_RECT[1], WEST_STAIRS_RECT[3] + 1))
    es_ok = all(is_land_walkable(grid, x, z) and grid[(x, z)][1] == (755 - z) * 0.5
                for x in range(EAST_STAIRS_RECT[0], EAST_STAIRS_RECT[2] + 1)
                for z in range(EAST_STAIRS_RECT[1], EAST_STAIRS_RECT[3] + 1))
    res.append(("NW Staircase (75..77, 749..751) and East Grand Staircase (115..117, 752..754) climb h=0.0->2.0",
                ws_ok and es_ok and WEST_STAIRS_RECT[2] <= 95 and EAST_STAIRS_RECT[0] >= 96))

    res.append(("No legacy flat pier tiles remain on the map",
                all(v[2] != "pier" for v in grid.values()) and EAST_PIER_RECT is None))

    # 4. Sightline check: zero tall trees within 2 tiles south of walkable roads, meadows, plaza, bridges, or stairs
    sight_kinds = {"cobble", "tallgrass", "spiral_grass", "spiral_flw", "plaza", "bridge", "stairs"}
    tree_blockers = [
        (x, z, z + dz)
        for (x, z), v in grid.items()
        if v[2] in sight_kinds
        for dz in (1, 2)
        if (x, z + dz) in grid and grid[(x, z + dz)][2] == "tree"
    ]
    res.append((f"Zero tall trees within 2 tiles south of walkable paths/meadows/plaza/bridges ({len(tree_blockers)}: {tree_blockers[:5]})",
                not tree_blockers))

    # 5. Surf lagoon channels & East Lower Surf Cove Landing
    surf_n_ok = all(grid[(x, z)][0] == WATER and grid[(x, z)][1] == WATER_H
                    for x in range(EAST_SURF_CHANNEL_NORTH[0], EAST_SURF_CHANNEL_NORTH[2] + 1)
                    for z in range(EAST_SURF_CHANNEL_NORTH[1], EAST_SURF_CHANNEL_NORTH[3] + 1))
    surf_s_ok = all(grid[(x, z)][0] == WATER and grid[(x, z)][1] == WATER_H
                    for x in range(EAST_SURF_CHANNEL_SOUTH[0], EAST_SURF_CHANNEL_SOUTH[2] + 1)
                    for z in range(EAST_SURF_CHANNEL_SOUTH[1], EAST_SURF_CHANNEL_SOUTH[3] + 1))
    cove_ok = all(is_land_walkable(grid, *p) and grid[p][1] == GROUND_H for p in EAST_COVE_LANDING) and \
              any(grid[(108, z)][0] == WATER for z in (757, 758))
    res.append(("North & South East Lagoon pockets (103..105) remain Surf water and East Surf Cove Landing is at h=0.0",
                surf_n_ok and surf_s_ok and cove_ok))

    # 6. Rival coord event rectangles (East & West bridge landings) walkable at h=1.0
    rc_ok = all(is_land_walkable(grid, x, z) and grid[(x, z)][1] == ISLAND_H
                for r in RIVAL_COORD_EVENT_RECTS
                for x in range(r[0], r[2] + 1)
                for z in range(r[1], r[3] + 1))
    res.append(("Rival coord event rects (East 100,751..753 & West 88,751..753) are fully walkable at h=1.0", rc_ok))

    # 7. BFS on foot from East (Jubilife, Arc 1 progression) and West (Canalave)
    foot_east = bfs(grid, GATE_EAST_WARPS[0], allow_surf=False)
    foot_west = bfs(grid, GATE_WEST_WARPS[0], allow_surf=False)
    res.append(("On-foot route connects Jubilife Gate (121, 758) <-> Canalave Gate (70, 754) without Surf",
                GATE_WEST_WARPS[0] in foot_east and GATE_EAST_WARPS[0] in foot_west))
    for name, p in ANCHORS.items():
        res.append((f"On-foot from Jubilife reaches {name} at {p}", p in foot_east))
    for p in FOUNTAIN_STAND_TILES:
        res.append((f"On-foot reaches Fountain stand {p}", p in foot_east))
    for p in CRYSTAL_STAND_TILES:
        res.append((f"On-foot reaches Rift Crystal stand {p}", p in foot_east))

    # Plaza loop encircles 3x3 Gardevoir Fountain (93..95, 750..752)
    ring_pts = [(94, 749), (92, 751), (96, 751), (94, 753)]
    res.append(("Walkable plaza ring encircles Gardevoir Fountain", all(p in foot_east for p in ring_pts)))

    # 8. BFS with Surf reaches both North & South lagoon pockets and East Cove Landing
    surf_all = bfs(grid, GATE_EAST_WARPS[0], allow_surf=True)
    res.append(("With Surf reaches North Lagoon pocket (104, 748)", (104, 748) in surf_all))
    res.append(("With Surf reaches South Lagoon pocket (104, 757)", (104, 757) in surf_all))
    res.append(("With Surf reaches North Waterfall basin (93, 743)", (93, 743) in surf_all))

    # 9. Tall grass counts on both SW Spiral Meadow and East Crescent Pocket
    w_tg = sum(1 for (x, z), (perm, _, _) in grid.items() if x < 96 and perm == TALL_GRASS)
    e_tg = sum(1 for (x, z), (perm, _, _) in grid.items() if x >= 96 and perm == TALL_GRASS)
    res.append((f"Spiral Blossom Meadow has tall grass ({w_tg} tiles) and East Crescent has tall grass ({e_tg} tiles)",
                w_tg >= 40 and e_tg >= 20))

    # 10. No isolated unreachable land tiles
    unreachable_land = [p for p in grid if is_land_walkable(grid, *p) and p not in foot_east]
    res.append((f"Every walkable land tile is reachable on foot ({len(unreachable_land)} isolated: {unreachable_land[:5]})",
                not unreachable_land))

    # 11. Simulate live visit with all events.json objects, BG events, coord event, and warps
    with open(os.path.join(ROOT, "res/field/maps/route_218/events.json")) as stream:
        events = json.load(stream)
    objects = {e["id"]: (e["x"], e["z"]) for e in events["object_events"]}
    res.append(("Object coordinates match layout ANCHORS", objects == ANCHORS))

    # Validate exact y values: y == 1 + h for h > 0, y == 0 for h == 0
    obj_y_ok = all(
        o["y"] == (int(1 + grid[(o["x"], o["z"])][1]) if grid[(o["x"], o["z"])][1] > 0 else 0)
        for o in events["object_events"]
    )
    res.append(("All object_events have exact y == (1 + h if h > 0 else 0)", obj_y_ok))

    bg_fountain = [(b["x"], b["z"]) for b in events["bg_events"] if b["script"] == "Route218_GardevoirFountain"]
    bg_crystal = [(b["x"], b["z"]) for b in events["bg_events"] if b["script"] == "Route218_RiftShrine"]
    bg_y_ok = all(
        b["y"] == int(1 + grid[(b["x"], b["z"])][1])
        for b in events["bg_events"]
    )
    res.append(("BG events match Fountain (93..95, 752) & Crystal (97..98, 747) at y=2",
                bg_fountain == FOUNTAIN_BG_EVENTS and bg_crystal == CRYSTAL_BG_EVENTS and bg_y_ok))

    ces = [
        (ce["x"], ce["z"], ce["x"] + ce["width"] - 1, ce["z"] + ce["length"] - 1)
        for ce in events["coord_events"]
        if ce["script"] == "Route218_RivalScene" and ce["y"] == int(1 + ISLAND_H)
    ]
    ce_ok = ces == RIVAL_COORD_EVENT_RECTS
    res.append(("Rival coord_events (East & West bridge landings) and y=2 match Central Island", ce_ok))

    # Connectivity with all objects occupying their tiles
    occupied = grid.copy()
    for p in objects.values():
        occupied[p] = (BLOCK, grid[p][1], "occupied")
    west = bfs(occupied, GATE_WEST_WARPS[0])
    east = bfs(occupied, GATE_EAST_WARPS[0])
    res.append(("With objects present, on-foot route connects Jubilife and Canalave Gates",
                GATE_EAST_WARPS[0] in west and GATE_WEST_WARPS[0] in east))
    res.append(("Fountain and crystal still accessible with objects present",
                east.issuperset(FOUNTAIN_STAND_TILES + CRYSTAL_STAND_TILES)))
    for name, p in objects.items():
        res.append((f"Level interaction tile for {name}",
                    any(n in east and grid[n][1] == grid[p][1] for n in neighbours(*p))))

    # 12. Surf pocket connectivity & no exposed cliff / high Surf dismount
    water = {p: v for p, v in grid.items() if v[0] == WATER}
    north_pocket = bfs(water, (104, 748), True)
    south_pocket = bfs(water, (104, 757), True)
    isolated = water.keys() - (north_pocket | south_pocket)
    res.append((f"Every Surf tile connects to the north or south lagoon pocket ({len(isolated)} isolated)", not isolated))

    res.append(("No exposed cliff or high Surf dismount (all traversable neighbor |dh| <= 0.5)",
                all(abs(v[1] - grid[q][1]) <= 0.5 for p, v in grid.items() if not v[0] & BLOCK
                    for q in neighbours(*p) if is_surf_traversable(grid, *q))))

    # 13. Perimeter is sealed
    edge_walk = [p for p in grid if (p[0] in (X0, X1) or p[1] in (Z0, Z1)) and not (grid[p][0] & BLOCK)]
    res.append((f"Outer 64x32 perimeter is sealed ({len(edge_walk)} leaks)", not edge_walk))

    return res


def ascii_map(grid=None):
    grid = grid or tiles()
    anchor_mark = {}
    labels = {
        "LOCALID_EVERSPRING_RIVAL": "B",
        "LOCALID_RIFT_RESEARCHER": "R",
        "LOCALID_EVERSPRING_CLEFAIRY_WEST": "c",
        "LOCALID_EVERSPRING_CLEFAIRY_EAST": "c",
        "LOCALID_EVERSPRING_ITEM_WEST": "I",
        "LOCALID_EVERSPRING_ITEM_EAST": "I",
        "LOCALID_EVERSPRING_SIGN_WEST": "S",
        "LOCALID_EVERSPRING_SIGN_EAST": "S",
        "LOCALID_EVERSPRING_ALPHA": "A",
    }
    for name, pos in ANCHORS.items():
        anchor_mark[pos] = labels[name]

    lines = [
        "      " + "".join(str(x // 10 % 10) for x in range(X0, X1 + 1)),
        "      " + "".join(str(x % 10) for x in range(X0, X1 + 1)),
        "      " + ("-" * 32) + "|" + ("-" * 31) + "  (chunk 050 | chunk 051)",
    ]
    for z in range(Z0, Z1 + 1):
        row = []
        for x in range(X0, X1 + 1):
            if (x, z) in anchor_mark:
                row.append(anchor_mark[(x, z)])
            else:
                row.append(KINDS[grid[(x, z)][2]][0])
        lines.append(f"{z:4d}  " + "".join(row))
    return "\n".join(lines)


LEGEND = """legend:  . grass   , cobble   : island plaza (h=1.0)   / stairs (h=0->2)   "/* tall grass (spiral)
         o spiral flowers   = Moonbridges (West 0->1.5->1, East 1->2.5->2)   ~ Surf lagoon   ^ guarded water
         # cliff   T blossom tree   r low coastal rock   i mossy islet   m fairy mushroom   l lantern   G gatehouse
         F Gardevoir Fountain (3x3, chunk 050)   C Rift Crystal (2x1, chunk 051)
         W Canalave warp (0x6D)   E Jubilife warp (0x6C)
anchors: B Barry (94,755 y=2)   R Researcher (89,748 y=2)   c Clefairies (79,760 y=0 & 109,747 y=3)
         I Items (76,745 y=3 & 114,746 y=3)   S Signs (73,752 y=0 & 119,756 y=0)"""


def main():
    if "--ascii" in sys.argv or len(sys.argv) == 1:
        print(ascii_map())
        print(LEGEND)
    if "--anchors" in sys.argv:
        print("West warps:", GATE_WEST_WARPS)
        print("East warps:", GATE_EAST_WARPS)
        print("Fountain:", FOUNTAIN_RECT, "bg:", FOUNTAIN_BG_EVENTS, "stand:", FOUNTAIN_STAND_TILES)
        print("Crystal:", CRYSTAL_RECT, "bg:", CRYSTAL_BG_EVENTS, "stand:", CRYSTAL_STAND_TILES)
        print("Waterfalls:", WATERFALLS)
        print("Bridges:", BRIDGES)
        print("Stairs:", STAIRS)
        print("Rival coord rect:", RIVAL_COORD_EVENT_RECT)
        for k, v in ANCHORS.items():
            print(f"  {k}: {v}")
    if "--check" in sys.argv:
        bad = 0
        for desc, ok in checks():
            print(("PASS " if ok else "FAIL ") + desc)
            bad += not ok
        print(f"\n{bad} failed")
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
