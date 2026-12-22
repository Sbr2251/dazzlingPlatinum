#!/usr/bin/env python3
"""Scalloped wild-grass meadows for Route 202 (chunk 014, local lx/lz 0..31).

This module owns only the shape of the encounter grass and the low wildflower
accents that sit in the lawns around it. The lead builder calls it in two
steps, because the trail has a say in where flowers may land but not in where
grass grows:

    shape_grass(filtered_stock, perms)       # right after filter_stock_mesh_014
    ... build the dirt trail ...
    add_meadow(mb, perms, trail_tiles)       # trail_tiles = LOCAL dirt tiles

``shape_grass`` swaps whole tiles between the stock tall-grass mesh
(``nectgr_lm51``) and the stock lawn mesh (``ngrass_lm32``) and flips the
same tiles in ``perms`` between tall grass (``0x0002``) and plain walkable
(``0x0000``), so the grass the player sees is always exactly the grass that
can start an encounter. Nothing ever becomes blocked, so collision, ledges,
event tiles and every scripted walk stay as they were. ``add_meadow`` then
lays flat flower drifts (``nhana_lm52``) and a few petal flecks
(``r202_petals``) with the builder's MeshBuilder. Those are ground decals a
centimetre above the lawn; they obstruct nothing.

All four materials are the project's own, named by reference. No art is
copied, extracted or generated here, and the module needs no textures of
its own. Two of them already have to be in the merged material list:
``nhana_lm52`` comes with the filtered stock mesh and ``r202_petals`` is in
``make_r202_materials()`` (which the builder includes whenever a mesh uses
the name, and this module does).

How the patches are shaped
--------------------------
The stock route draws every patch as a rectangle with its long straight edge
facing the player, which is exactly what the entry screenshot shows. Each
patch here gets a different treatment rather than one rounding rule:

* **Northwest (lx 2..8, lz 4..9).** Its exposed east edge becomes a gentle
  convex arc, 6/7/8/8/7/6 tiles out by row, by cutting the two corners and
  growing a two-row bulge into the lawn. The clear notch at (2, 6) stays --
  the Potion sits there.
* **Northeast (lx 19..23, lz 4..8).** Three corners come off and nothing is
  added, because this patch borders the quiet northern clearing and the
  clearing should win the argument. The bay cut into the big east patch at
  (27..28, 11) lets that same clearing dip south a little further, between
  the ledges and the treeline.
* **East (lx 21..31, lz 10..21).** The biggest patch keeps its wooded west
  wall and its eastern seam, but its southwestern mouth opens up around
  Natalie's post, its diagonal eases into a concave arc with the toe grown
  a tile west at lz 21, and a small flower glade opens inside it at
  (26..27, 13..15). The
  glade is deliberately off-centre and asymmetric, and it leaves at least
  four tiles of grass on every side.
* **West (lx 2..8, lz 18..29).** The north end tapers toward the central
  meadow instead of ending in a flat wall, and the southern east edge bulges
  into the corridor at lz 26..27.
* **Southeast entry (lx 14..19, lz 25..29).** Only the west and east edges
  of this patch are visible -- trees close the other two -- so the north end
  rounds off over two rows on the west and the east edge takes a second bite
  at lz 28, just above the treeline. Ruth's crossing row (lz 27) and the
  southern seam row stay full width, which is why the seam's southeast
  corner is the one grass tile with a single neighbour.

What doesn't move
-----------------
The grass count goes from 252 tiles to 238, in the same five patches, with
no orphaned tufts. More importantly, there's still no grass-free way north:
a player who never steps in tall grass can't get past the southeast
clearing, because the entry patch and the west patch cover the only two
gaps in the ledge rows. The test in ``test_meadow.py`` proves that by search
rather than by eyeballing the ASCII.

Seam rows (lz 0..2 and 29..31), the hero bridge rectangle (lx 9..20,
lz 9..13) and the eastern chunk edge (lx 31) are never touched, by grass or
by flowers. No new grass lands on a trainer's sightline, on Ruth's trigger
column, or on any tile that isn't plain lawn to begin with, which keeps it
out from under the bridge, the bench and the sand paths. Flowers keep a
wider berth still: they avoid every scripted tile (both sightlines, all five
of Ruth's approach rows together with her exit walks, the signposts and the
other events), the stock flower tiles, and whatever ``trail_tiles`` says.
"""
from __future__ import annotations

Tile = tuple[int, int]

OX, OZ = 160, 800

TILE_WALKABLE = 0x0000
TILE_TALL_GRASS = 0x0002

TALL_GRASS_MAT = "nectgr_lm51"
LAWN_MAT = "ngrass_lm32"
FLOWER_MAT = "nhana_lm52"
PETAL_MAT = "r202_petals"

# Ground decals sit just above the lawn, below the builder's own petal
# tiles (0.025) and its road (0.02) is never underneath one of ours.
FLOWER_Y = 0.015
PETAL_Y = 0.03

# ---------------------------------------------------------------------------
# The shaped grass
# ---------------------------------------------------------------------------

# Tiles that gain tall grass. Every one of them is stock lawn today, which
# shape_grass checks against the real mesh -- a lobe can't quietly grow over
# a sand path or a structure if the stock mesh changes underneath us.
GRASS_ADD: frozenset[Tile] = frozenset({
    (8, 6), (8, 7),        # northwest bulge into the lawn
    (4, 18), (5, 18),      # west patch tapering into the central meadow
    (8, 26), (8, 27),      # west patch bulge into the corridor
    (27, 21),              # east patch toe, easing the diagonal
})

# Tiles that go back to lawn.
GRASS_REMOVE: frozenset[Tile] = frozenset({
    (7, 4), (7, 9),                                  # northwest corners
    (23, 4), (19, 8), (23, 8),                       # northeast corners
    (27, 11), (28, 11),                              # bay below the northern clearing
    (27, 13), (26, 14), (27, 14), (26, 15), (27, 15),  # the east glade
    (21, 17), (23, 18), (23, 19),                    # east mouth and diagonal
    (2, 19), (7, 25),                                # west taper and shoulder
    (14, 25), (19, 25), (14, 26), (19, 28),          # entry patch edges
})

# ---------------------------------------------------------------------------
# Wildflower accents
# ---------------------------------------------------------------------------

# Flower drifts, grouped by where they grow. The clusters are small and
# uneven on purpose: they gather in the bites the grass shaping left behind
# and along the two lawns the player lingers in, and they never carpet a
# clearing. The southeast cluster walks diagonally down toward the stock
# flowers at (29, 27) instead of joining them into one block.
FLOWER_DRIFTS: dict[str, tuple[Tile, ...]] = {
    "northwest_arc": ((7, 4), (8, 4), (7, 9)),
    "northern_clearing": ((24, 4), (23, 8), (24, 8), (25, 8), (25, 9), (28, 11)),
    "east_glade_and_toe": ((26, 14), (27, 15), (23, 19), (27, 22), (26, 22)),
    "west_taper": ((2, 19), (7, 25), (8, 25), (8, 28)),
    "southeast_entry": ((13, 25), (14, 25), (14, 26), (26, 25), (27, 25), (28, 26)),
}
FLOWER_TILES: frozenset[Tile] = frozenset(
    tile for drift in FLOWER_DRIFTS.values() for tile in drift
)

# Petal flecks are sub-tile quads with hand-placed offsets and sizes, so the
# two northern lawns don't read as the same stamp twice. Each entry is
# (tile, offset_x, offset_z, size_x, size_z) in local tiles.
PETAL_FLECKS: tuple[tuple[Tile, float, float, float, float], ...] = (
    ((8, 8), 0.12, 0.30, 0.66, 0.58),
    ((8, 5), 0.34, 0.08, 0.54, 0.62),
    ((24, 9), 0.18, 0.22, 0.70, 0.60),
    ((26, 8), 0.28, 0.36, 0.58, 0.52),
    ((25, 25), 0.16, 0.28, 0.62, 0.56),
    ((29, 25), 0.30, 0.14, 0.54, 0.60),
)

# ---------------------------------------------------------------------------
# Ground this module never touches
# ---------------------------------------------------------------------------

HERO_BRIDGE: frozenset[Tile] = frozenset(
    (lx, lz) for lx in range(9, 21) for lz in range(9, 14)
)
# The builder asserts these permission rows match stock byte for byte, and
# lx 31 belongs to the neighbouring chunk's treeline.
SEAM_TILES: frozenset[Tile] = frozenset(
    [(lx, lz) for lx in range(32) for lz in (0, 1, 2, 29, 30, 31)]
    + [(31, lz) for lz in range(32)]
)

# Tristan (6, 13) looks south five tiles; Natalie (21, 18) looks south two.
TRAINER_SIGHTLINES: frozenset[Tile] = frozenset(
    [(6, lz) for lz in range(13, 19)] + [(21, lz) for lz in range(18, 21)]
)

# Every tile a script stands on, walks over or triggers from, taken from
# events.json and scripts.s. Ruth waits at (10, 27), crosses the entry patch
# along lz 27 to lx 18, turns to whichever of lz 25..29 the player triggered
# her from, and meets them at (19, lz) with the player on lx 20 (lx 21 if a
# push-back branch steps them east). She leaves by stepping off that row,
# walking east to lx 24 and going south out of the chunk, so the exit
# corridor counts too. The rest are the signposts, the Potion, the two
# travelers (the old man wanders a tile each way), and Ruth's later
# PokeRadar post inside the east patch.
SCRIPTED_TILES: frozenset[Tile] = frozenset(
    [(lx, 27) for lx in range(10, 20)]
    + [(lx, lz) for lx in (18, 19, 20, 21) for lz in range(25, 30)]
    + [(lx, lz) for lx in range(19, 25) for lz in range(26, 30)]
    + [(24, lz) for lz in range(26, 32)]
    + [
        (23, 25), (16, 4), (14, 16),          # signposts
        (2, 6),                                # the Potion
        (18, 7), (10, 19), (10, 20), (10, 21),  # the two rally travelers
        (26, 17),                              # Ruth's PokeRadar post
    ]
) | TRAINER_SIGHTLINES

# Flowers also steer clear of the stock flower tiles, so a drift never lands
# exactly on top of one that's already there.
STOCK_FLOWER_TILES: frozenset[Tile] = frozenset({
    (2, 14), (2, 15), (3, 14), (3, 15), (4, 14), (13, 13), (14, 13),
    (26, 4), (27, 4), (28, 4), (29, 4), (28, 28), (29, 27), (29, 28),
})

# New grass is the only change that could surprise a player, so it keeps off
# the sightlines and the trigger column as well as the bridge and the seams.
# Removing grass is safe anywhere walkable -- two of the entry bites are
# tiles Ruth ends her walk on, and she simply meets the player at the edge
# of the patch there instead of inside it.
_NO_NEW_GRASS = HERO_BRIDGE | SEAM_TILES | TRAINER_SIGHTLINES | {
    (20, lz) for lz in range(25, 30)
}
_NO_FLOWERS = HERO_BRIDGE | SEAM_TILES | SCRIPTED_TILES | STOCK_FLOWER_TILES

assert not GRASS_ADD & _NO_NEW_GRASS
assert not GRASS_REMOVE & (HERO_BRIDGE | SEAM_TILES)
assert not GRASS_ADD & GRASS_REMOVE
assert not FLOWER_TILES & _NO_FLOWERS
assert not {tile for tile, *_ in PETAL_FLECKS} & _NO_FLOWERS


# ---------------------------------------------------------------------------
# Tile-accurate mesh surgery
# ---------------------------------------------------------------------------

def _find_mesh(doc: dict, material: str) -> dict:
    found = [me for me in doc["meshes"] if me["material"] == material]
    if len(found) != 1:
        raise ValueError(f"expected exactly one {material} mesh, found {len(found)}")
    return found[0]


def _quad_tiles(mesh: dict, quad: list[int], origin: Tile) -> set[Tile]:
    """The tiles one flat, tile-aligned ground quad covers.

    The stock ground meshes are all axis-aligned rectangles at y=0, including
    the quad the builder clips at the brook. Anything else means the mesh
    isn't the one this module was written against, and it's better to stop
    than to guess.
    """
    pts = [mesh["positions"][i] for i in quad]
    xs = sorted({p[0] - origin[0] for p in pts})
    zs = sorted({p[2] - origin[1] for p in pts})
    if (
        len(xs) != 2 or len(zs) != 2
        or any(p[1] != 0.0 for p in pts)
        or any(v != int(v) for v in xs + zs)
        or {(p[0] - origin[0], p[2] - origin[1]) for p in pts}
        != {(x, z) for x in xs for z in zs}
    ):
        raise ValueError(f"{mesh['material']}: quad {pts} isn't a flat tile-aligned rectangle")
    return {
        (lx, lz)
        for lx in range(int(xs[0]), int(xs[1]))
        for lz in range(int(zs[0]), int(zs[1]))
    }


def mesh_tiles(mesh: dict, origin: Tile = (OX, OZ)) -> set[Tile]:
    """Every tile a flat ground mesh covers, refusing overlapping quads."""
    if mesh.get("tris"):
        raise ValueError(f"{mesh['material']}: triangles in a ground mesh")
    tiles: set[Tile] = set()
    for quad in mesh["quads"]:
        covered = _quad_tiles(mesh, quad, origin)
        if tiles & covered:
            raise ValueError(f"{mesh['material']}: overlapping quads on {sorted(tiles & covered)}")
        tiles |= covered
    return tiles


def _row_runs(tiles: set[Tile]) -> list[tuple[int, int, int]]:
    """Contiguous (lz, lx_start, lx_end_exclusive) runs, in a stable order."""
    runs = []
    for lz in sorted({z for _, z in tiles}):
        lxs = sorted(x for x, z in tiles if z == lz)
        start = prev = lxs[0]
        for lx in lxs[1:]:
            if lx != prev + 1:
                runs.append((lz, start, prev + 1))
                start = lx
            prev = lx
        runs.append((lz, start, prev + 1))
    return runs


def _retile(mesh: dict, remove: set[Tile], add: set[Tile], origin: Tile) -> None:
    """Take tiles out of a ground mesh and put others in, in place.

    Quads that don't intersect a removed tile keep their original vertices,
    so the untouched majority of the mesh stays byte for byte what the stock
    model had. A quad that does intersect one is rebuilt from its surviving
    tiles as row runs, which keeps a bite out of a big stock rectangle from
    exploding into dozens of single-tile polygons. Both ground textures
    repeat once per tile, so a run's UVs need no phase from the quad it came
    from.
    """
    covered = mesh_tiles(mesh, origin)
    if not remove <= covered:
        raise ValueError(f"{mesh['material']}: can't remove {sorted(remove - covered)}, not painted there")
    if add & covered:
        raise ValueError(f"{mesh['material']}: can't add {sorted(add & covered)}, already painted there")

    kept: list[list[int]] = []
    rebuild = set(add)
    for quad in mesh["quads"]:
        tiles = _quad_tiles(mesh, quad, origin)
        if tiles & remove:
            rebuild |= tiles - remove
        else:
            kept.append(quad)

    positions = mesh["positions"]
    # The builder's brook clip appends to "positions" without extending
    # "positions_local", so rebuild the local copy before adding our own.
    if mesh.get("positions_local") is not None:
        mesh["positions_local"] = [
            [p[0] - origin[0], p[1], p[2] - origin[1]] for p in positions
        ]
    normals = mesh.get("normals")
    colors = mesh.get("colors")
    normal = list(normals[0]) if normals else [0.0, 1.0, 0.0]
    color = list(colors[0]) if colors else [255, 255, 255]

    for lz, lx0, lx1 in _row_runs(rebuild):
        width = float(lx1 - lx0)
        # Stock winding and UV sense: u grows east, v grows south.
        corners = [(lx0, lz + 1), (lx1, lz + 1), (lx1, lz), (lx0, lz)]
        uvs = [(0.0, 1.0), (width, 1.0), (width, 0.0), (0.0, 0.0)]
        base = len(positions)
        for (lx, lzz), uv in zip(corners, uvs):
            positions.append([float(origin[0] + lx), 0.0, float(origin[1] + lzz)])
            if mesh.get("positions_local") is not None:
                mesh["positions_local"].append([float(lx), 0.0, float(lzz)])
            mesh["uvs"].append([uv[0], uv[1]])
            if normals is not None:
                normals.append(list(normal))
            if colors is not None:
                colors.append(list(color))
        kept.append([base, base + 1, base + 2, base + 3])
    mesh["quads"] = kept


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def shape_grass(filtered_stock: dict, perms: list[list[int]]) -> dict:
    """Scallop the encounter grass in the mesh and in ``perms`` together.

    Call this straight after ``filter_stock_mesh_014``, before the trail and
    before any structure claims a tile. At that point the visible tall grass
    and the tall-grass permissions still agree tile for tile, and this
    function checks that they do -- if an earlier pass has already moved one
    without the other, you'll hear about it here instead of in a screenshot.

    Both arguments are mutated. The trail that runs next should treat
    ``perms[lz][lx] == 0x0002`` as ground it doesn't lay dirt on.
    """
    origin = tuple(filtered_stock.get("origin_tile") or (OX, OZ))
    if origin != (OX, OZ):
        raise ValueError(f"meadow is written for chunk origin {(OX, OZ)}, got {origin}")
    if len(perms) != 32 or any(len(row) != 32 for row in perms):
        raise ValueError("perms isn't a 32x32 permission grid")

    grass_mesh = _find_mesh(filtered_stock, TALL_GRASS_MAT)
    lawn_mesh = _find_mesh(filtered_stock, LAWN_MAT)
    painted = mesh_tiles(grass_mesh, origin)
    permitted = {(lx, lz) for lz in range(32) for lx in range(32) if perms[lz][lx] == TILE_TALL_GRASS}
    if painted != permitted:
        raise ValueError(
            "tall grass mesh and permissions already disagree: "
            f"painted only {sorted(painted - permitted)}, permitted only {sorted(permitted - painted)}"
        )

    for lx, lz in GRASS_ADD:
        if perms[lz][lx] != TILE_WALKABLE:
            raise ValueError(f"grass lobe ({lx}, {lz}) isn't plain walkable ({perms[lz][lx]:#06x})")
    for lx, lz in GRASS_REMOVE:
        if perms[lz][lx] != TILE_TALL_GRASS:
            raise ValueError(f"grass bite ({lx}, {lz}) isn't tall grass ({perms[lz][lx]:#06x})")

    # The two meshes trade tiles, so the lawn plus the grass covers exactly
    # the ground it covered before. _retile also proves each lobe was lawn
    # and each bite was grass, which is what keeps grass off sand and stone.
    _retile(grass_mesh, set(GRASS_REMOVE), set(GRASS_ADD), origin)
    _retile(lawn_mesh, set(GRASS_ADD), set(GRASS_REMOVE), origin)

    for lx, lz in GRASS_ADD:
        perms[lz][lx] = TILE_TALL_GRASS
    for lx, lz in GRASS_REMOVE:
        perms[lz][lx] = TILE_WALKABLE

    after = mesh_tiles(grass_mesh, origin)
    if after != {(lx, lz) for lz in range(32) for lx in range(32) if perms[lz][lx] == TILE_TALL_GRASS}:
        raise AssertionError("shaped grass mesh and permissions disagree")
    return {
        "grass_before": len(painted),
        "grass_after": len(after),
        "added": sorted(GRASS_ADD),
        "removed": sorted(GRASS_REMOVE),
        "grass_quads": len(grass_mesh["quads"]),
        "lawn_quads": len(lawn_mesh["quads"]),
    }


def _flat_quad(mb, material: str, x0: float, z0: float, x1: float, z1: float, y: float) -> None:
    """One ground decal in local tiles, wound the way the stock ground is."""
    width, depth = x1 - x0, z1 - z0
    # A flower tile is a whole tile, so it takes the whole texture. A petal
    # fleck is smaller than a tile and takes the whole texture too, which
    # shrinks the flecks rather than cropping them at the quad's edge.
    uvs = [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)] if width <= 1.0 and depth <= 1.0 else [
        (0.0, depth), (width, depth), (width, 0.0), (0.0, 0.0)
    ]
    mb.quad(
        material,
        (OX + x0, y, OZ + z1), (OX + x1, y, OZ + z1),
        (OX + x1, y, OZ + z0), (OX + x0, y, OZ + z0),
        uvs,
    )


def add_meadow(mb, perms: list[list[int]], trail_tiles: set[Tile]) -> dict:
    """Lay the wildflower drifts and petal flecks into ``mb``.

    Run this after the trail, and pass the trail's dirt tiles in local
    coordinates -- a drift tile the trail took simply doesn't grow flowers,
    and the rest of its cluster still reads. The same goes for any tile that
    isn't plain walkable by now, so a structure the lead adds late can't end
    up with flowers under it. Permissions aren't touched at all: flowers are
    flat decals, and a player, a trainer's sightline and Ruth's walk all pass
    over them (though by design none of those actually does).
    """
    trail = {(int(lx), int(lz)) for lx, lz in trail_tiles}
    if any(not (0 <= lx < 32 and 0 <= lz < 32) for lx, lz in trail):
        raise ValueError(f"trail_tiles should be local 0..31 tiles, got {sorted(trail)[:4]}...")

    def available(tile: Tile) -> bool:
        lx, lz = tile
        return tile not in trail and perms[lz][lx] == TILE_WALKABLE

    flowers = sorted(tile for tile in FLOWER_TILES if available(tile))
    # Row runs, the way the stock flower mesh is built.
    for lz, lx0, lx1 in _row_runs(set(flowers)):
        _flat_quad(mb, FLOWER_MAT, float(lx0), float(lz), float(lx1), float(lz + 1), FLOWER_Y)

    petals = [f for f in PETAL_FLECKS if available(f[0])]
    for (lx, lz), dx, dz, width, depth in petals:
        _flat_quad(mb, PETAL_MAT, lx + dx, lz + dz, lx + dx + width, lz + dz + depth, PETAL_Y)

    return {
        "flower_tiles": flowers,
        "flowers_skipped": sorted(FLOWER_TILES - set(flowers)),
        "petal_flecks": len(petals),
    }
