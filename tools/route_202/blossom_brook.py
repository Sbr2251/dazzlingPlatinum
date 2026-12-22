#!/usr/bin/env python3
"""Blossom Brook and its arched timber footbridge for Route 202 chunk 014.

The channel keeps the old local footprint (pool x=9..12/z=11..12, channel
x=13..20/z=10..12), the bridge stays four tiles wide at x=13..16, and the
deck top follows the existing BDHC profile exactly: y=0 at z=10, y=0.15
across z=11..12, then y=0 again at z=13.

Water motion comes from textures the route already loads, bound here by
reference rather than copied or repainted.  Route 202 uses area_data_006 and
map_texture_set_006, which already contains ``sea``, ``hamabe``,
``searock`` and the neighbouring cliffs' ``criffp2``.  At field load,
``TextureResourceManager_LoadTexture`` scans every fldtanime entry against
that texture set (src/overlay005/fieldmap.c), and the field tick advances
the matches.  Set 006 has 13 animated matches, within its 16 texture
slots, so the 8-frame sea, the 8-frame foam apron and the 4-frame boulder
foam animate without a new animation entry, texture-set edit, or runtime
code.  Their stock palettes and UV recipes below came from existing project
chunks that already use those textures.

The banks deliberately avoid the route's city cobble.  A grass brow and
warm rock face drop to a sandy animated foam apron, with the ends and the
concave pool corner mitered as one continuous perimeter.  A blossom tree
on the blocked north-west cap frames the crossing from behind, keeping the
foreground and the four-tile deck clear.
"""
from __future__ import annotations

import math


# ---------------------------------------------------------------------------
# Materials: references into map_texture_set_006, never new artwork
# ---------------------------------------------------------------------------

def _lit(name: str, texture: str, palette: str, size: list[int],
         cull: str = "back", repeat: tuple[bool, bool] = (True, True)) -> dict:
    return {
        "name": name,
        "texture": texture,
        "palette": palette,
        "size": size,
        "alpha": 31,
        "repeat": [repeat[0], repeat[1]],
        "polygon_attr": {
            "lights": 1,
            "cull": cull,
            "fog": True,
            "alpha": 31,
            "polygon_id": 0,
        },
        "tex_param": {
            "repeat_s": repeat[0],
            "repeat_t": repeat[1],
            "color0_transparent": False,
        },
    }


def brook_materials() -> list[dict]:
    """The four stock-texture bindings ``add_brook`` needs.

    Palette pairings, sizes and repeat flags match chunks that already draw
    these textures (sea/hamabe/searock in chunk 008, criffp2 in the Route
    202 cliffs just west in chunk 013).  Colour-0 transparency for the
    boulders comes from the texture set at bind time.
    """
    return [
        _lit("r202_sea", "sea", "sea", [16, 16]),
        _lit("r202_foam", "hamabe", "hamabe", [32, 32], repeat=(True, False)),
        _lit("r202_cliff", "criffp2", "criff2", [32, 32]),
        _lit("r202_rock", "searock", "searock", [32, 32], cull="none"),
    ]


# ---------------------------------------------------------------------------
# Small geometry helpers
# ---------------------------------------------------------------------------

def _normal(pts: list[tuple[float, float, float]]) -> tuple[float, float, float]:
    nx = ny = nz = 0.0
    for i, a in enumerate(pts):
        b = pts[(i + 1) % len(pts)]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    return nx, ny, nz


def _facing(mb, mat: str, pts: list[tuple[float, float, float]],
            uvs: list[tuple[float, float]], desired: tuple[float, float, float]) -> None:
    """Emit a quad or triangle whose outward normal agrees with ``desired``."""
    n = _normal(pts)
    if n[0] * desired[0] + n[1] * desired[1] + n[2] * desired[2] < 0:
        pts = [pts[0], *reversed(pts[1:])]
        uvs = [uvs[0], *reversed(uvs[1:])]
    if len(pts) == 3:
        mb.tri(mat, *pts, uvs)
    else:
        mb.quad(mat, *pts, uvs)


def _ground(mb, h, mat: str, x0: float, z0: float, x1: float, z1: float,
            y: float, uv_per_tile: float = 1.0) -> None:
    """One upward ground quad per tile, so affine UVs never drift."""
    nx = max(1, round(x1 - x0))
    nz = max(1, round(z1 - z0))
    for iz in range(nz):
        for ix in range(nx):
            ax, bx = x0 + (x1 - x0) * ix / nx, x0 + (x1 - x0) * (ix + 1) / nx
            az, bz = z0 + (z1 - z0) * iz / nz, z0 + (z1 - z0) * (iz + 1) / nz
            u0 = (ax % 2) * uv_per_tile
            v0 = (az % 2) * uv_per_tile
            mb.quad(
                mat,
                (h.OX + ax, y, h.OZ + az), (h.OX + ax, y, h.OZ + bz),
                (h.OX + bx, y, h.OZ + bz), (h.OX + bx, y, h.OZ + az),
                [(u0, v0), (u0, v0 + (bz - az) * uv_per_tile),
                 (u0 + (bx - ax) * uv_per_tile, v0 + (bz - az) * uv_per_tile),
                 (u0 + (bx - ax) * uv_per_tile, v0)],
            )


# ---------------------------------------------------------------------------
# Water, banks and planting
# ---------------------------------------------------------------------------

# One perimeter for the whole carve, but the plan the player sees is not
# this rectangle: every convex corner gets cut through a short arc below.
# West and east ends lose nearly a tile each way, so the pool stops reading
# as a tank while its blocked footprint stays exactly where it was.
_PERIMETER = [(9.0, 11.0), (13.0, 11.0), (13.0, 10.0),
              (21.0, 10.0), (21.0, 13.0), (9.0, 13.0)]
_CORNER_CUTS = (0.92, 0.0, 0.40, 1.02, 1.02, 0.92)  # (13,11) is concave

# (inset from the tile edge, height, material of the band below, v0, v1,
#  u repeats per tile).  The criffp2 bands and their V splits follow the
# stock cliff profile; hamabe's lower half is its animated sand-to-foam
# shoreline, exactly as the stock beaches sample it.
_PROFILE = [
    (-0.16, 0.006, "ngrass_lm32", 0.000, 0.180, 1.0),  # scalloped verge
    (0.00, 0.00, "r202_cliff", 0.000, 0.125, 1.0),     # grass brow
    (0.17, -0.07, "r202_cliff", 0.125, 0.760, 1.0),    # warm rock face
    (0.25, -0.55, "r202_foam", 0.530, 0.992, 0.5),     # sandy foam apron
    (0.41, -0.86, None, 0.0, 0.0, 0.0),                 # foot, below water
]
_WATER_Y = -0.75


def _unit(ax: float, az: float, bx: float, bz: float) -> tuple[float, float]:
    length = math.hypot(bx - ax, bz - az)
    return (bx - ax) / length, (bz - az) / length


def _corner_arc(e: int) -> list[tuple[float, float]]:
    """Quadratic arc replacing perimeter corner ``e``, or the corner itself."""
    cx, cz = _PERIMETER[e]
    cut = _CORNER_CUTS[e]
    if not cut:
        return [(cx, cz)]
    into = _unit(*_PERIMETER[e - 1], cx, cz)
    out = _unit(cx, cz, *_PERIMETER[(e + 1) % len(_PERIMETER)])
    a = (cx - into[0] * cut, cz - into[1] * cut)
    b = (cx + out[0] * cut, cz + out[1] * cut)
    return [tuple((1 - t) ** 2 * a[i] + 2 * (1 - t) * t * (cx, cz)[i] + t * t * b[i]
                  for i in (0, 1))
            for t in (0.0, 0.25, 0.5, 0.75, 1.0)]


def _perimeter_stations() -> list[tuple[float, float, float, float, float]]:
    """(x, z, miter_x, miter_z, wobble) around the rounded carve.

    Straights get a station about every half tile and corners get their arc
    points.  The wobble meanders the verge, brow and lower rings together,
    because softening only the foot still leaves a ruler-straight rim.  It
    fades out at corners and across the bridge abutments (x=13..17 on the
    z=10 and z=13 edges), where the stonework needs a straight bank.
    """
    points: list[tuple[float, float, float]] = []
    count = len(_PERIMETER)
    for e in range(count):
        arc = _corner_arc(e)
        points += [(x, z, 0.0) for x, z in arc]
        start, end = arc[-1], _corner_arc((e + 1) % count)[0]
        length = math.hypot(end[0] - start[0], end[1] - start[1])
        steps = max(1, round(length * 2))
        for step in range(1, steps):
            t = step / steps
            x = start[0] + (end[0] - start[0]) * t
            z = start[1] + (end[1] - start[1]) * t
            fade = math.sin(math.pi * t)
            if z in (10.0, 13.0) and 12.5 <= x <= 17.5:
                fade = 0.0
            points.append((x, z, 0.075 * fade * math.sin(2.1 * (x + z) + 1.7 * e)))

    stations = []
    for i, (x, z, wobble) in enumerate(points):
        normals = []
        for a, b in ((points[i - 1], (x, z, 0.0)),
                     ((x, z, 0.0), points[(i + 1) % len(points)])):
            dx, dz = _unit(a[0], a[1], b[0], b[1])
            # In this winding the inside is always left in (x,z). Testing
            # against the old rectangle flips normals on the rounded cuts.
            normals.append((-dz, dx))
        # True offset miter: point + d*miter lands d inside both segments,
        # for arc joints, straights and the concave corner alike.
        denom = 1.0 + normals[0][0] * normals[1][0] + normals[0][1] * normals[1][1]
        assert denom >= 0.99, "Folded bank miter"
        stations.append((x, z, (normals[0][0] + normals[1][0]) / denom,
                         (normals[0][1] + normals[1][1]) / denom, wobble))
    return stations


def _add_banks_and_water(mb, h) -> None:
    # Animated sea, one repeat per tile as the stock coast draws it, laid
    # tile by tile under the bank feet (which end below the surface).
    for lx, lz in sorted(h.ALL_WATER_TILES):
        _ground(mb, h, "r202_sea", lx, lz, lx + 1, lz + 1, _WATER_Y)

    # Grass back into the ground each rounded corner gives up.  Without
    # these fans the cuts would open slivers into the water below.
    for e, cut in enumerate(_CORNER_CUTS):
        if not cut:
            continue
        cx, cz = _PERIMETER[e]
        arc = _corner_arc(e)
        for a, b in zip(arc, arc[1:]):
            pts = [(h.OX + cx, 0.004, h.OZ + cz),
                   (h.OX + a[0], 0.004, h.OZ + a[1]),
                   (h.OX + b[0], 0.004, h.OZ + b[1])]
            _facing(mb, "ngrass_lm32", pts,
                    [((q[0] - h.OX) % 2, (q[2] - h.OZ) % 2) for q in pts], (0.0, 1.0, 0.0))

    stations = _perimeter_stations()
    rings = []
    for ring, (inset, y, *_rest) in enumerate(_PROFILE):
        sway = (0.55, 0.55, 0.85, 1.0, 1.0)[ring]
        rings.append([
            (h.OX + x + ix * (inset + wobble * sway),
             y + (0.012 * math.sin(3.0 * (x - z)) if ring == 3 else 0.0),
             h.OZ + z + iz * (inset + wobble * sway))
            for x, z, ix, iz, wobble in stations
        ])

    # Cumulative U around the carve, so rock strata and foam don't restart
    # (and visibly repeat a motif) at every corner.
    along = [0.0]
    for i in range(1, len(stations) + 1):
        a, b = stations[i - 1], stations[i % len(stations)]
        along.append(along[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))

    for band in range(len(_PROFILE) - 1):
        _inset, _y, mat, v0, v1, u_per_tile = _PROFILE[band]
        for i in range(len(stations)):
            j = (i + 1) % len(stations)
            _x, _z, ix, iz, _w = stations[i]
            u0, u1 = along[i] * u_per_tile, along[i + 1] * u_per_tile
            _facing(
                mb, mat,
                [rings[band][i], rings[band][j], rings[band + 1][j], rings[band + 1][i]],
                [(u0, v0), (u1, v0), (u1, v1), (u0, v1)],
                (ix, 0.45, iz),
            )


def _add_boulder(mb, h, cx: float, cz: float, width: float) -> None:
    """A stock searock card at brook scale: stone, foam ring, animation.

    The stock coast draws these two tiles wide, tilted well back, with the
    base just under the water.  Half that size reads as a boulder the current
    runs around, and the top stays below the bank lip.
    """
    lean = width * 0.71
    base_y = _WATER_Y - 0.05
    mb.quad(
        "r202_rock",
        (h.OX + cx - width / 2, base_y, h.OZ + cz + lean / 2),
        (h.OX + cx + width / 2, base_y, h.OZ + cz + lean / 2),
        (h.OX + cx + width / 2, base_y + lean, h.OZ + cz - lean / 2),
        (h.OX + cx - width / 2, base_y + lean, h.OZ + cz - lean / 2),
        [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)],
    )


def _add_tree_mound(mb, h) -> None:
    """Ground the existing sun tree at (20, 11.6) instead of floating it.

    A small rounded island fits inside the carve, with enough grass
    to support the entire trunk and a rock face down to the foam.
    """
    cx, cz = 19.88, 11.76
    segments = 14
    # (rx, rz, y, material below, v0, v1)
    profile = [
        (0.80, 0.91, -0.01, "r202_cliff", 0.0, 0.76),
        (0.92, 1.01, -0.56, "r202_foam", 0.530, 0.992),
        (1.00, 1.08, -0.86, None, 0.0, 0.0),
    ]
    rings = []
    for rx, rz, y, *_rest in profile:
        ring = []
        for s in range(segments):
            a = 2 * math.pi * s / segments
            wobble = 1.0 + 0.085 * math.sin(3 * a + 0.8) + 0.04 * math.sin(5 * a)
            px, pz = math.cos(a), math.sin(a)
            ring.append((h.OX + cx + rx * wobble * px, y,
                         h.OZ + cz + rz * wobble * pz))
        rings.append(ring)
    for band in range(len(profile) - 1):
        _rx, _rz, _y, mat, v0, v1 = profile[band]
        for s in range(segments):
            j = (s + 1) % segments
            a = 2 * math.pi * (s + 0.5) / segments
            _facing(
                mb, mat,
                [rings[band][s], rings[band][j], rings[band + 1][j], rings[band + 1][s]],
                [(s * 0.45, v0), ((s + 1) * 0.45, v0), ((s + 1) * 0.45, v1), (s * 0.45, v1)],
                (math.cos(a), 0.4, math.sin(a)),
            )
    centre = (h.OX + cx, 0.0, h.OZ + cz)
    for s in range(segments):
        j = (s + 1) % segments
        pts = [centre, rings[0][s], rings[0][j]]
        _facing(mb, "ngrass_lm32", pts,
                [((p[0] - h.OX) % 2, (p[2] - h.OZ) % 2) for p in pts], (0.0, 1.0, 0.0))


def _add_blossom_frame(mb, h) -> None:
    """One flowering tree behind the pool, plus the ground it stands on.

    The tree sits on the blocked north cap at x=9..12, well west of the
    crossing, so its canopy frames the bridge without ever covering the
    deck or a foreground sightline.  It uses the route's current blossom
    card at the same size as its neighbours, but over a small earth patch
    rather than the opaque square shadow the swapped trees carry.  The
    grass seals here replace the old cobble cap and approach; trail work
    can lay its own surface over the z=9 strip.
    """
    _ground(mb, h, "ngrass_lm32", 9, 10, 13, 11, 0.0)
    _ground(mb, h, "ngrass_lm32", 13, 9, 21, 10, 0.0)

    # The removed stock divider included the ground beneath the first
    # two rows of trees downstream. Close the hole up to the surviving shadow.
    _ground(mb, h, "ngrass_lm32", 17, 13, 21, 15, 0.0)

    cx, cz = 10.4, 9.9
    # Shallow earth patch under the trunk, kept inside the blocked cap and
    # the grass behind it.
    centre = (h.OX + cx, 0.012, h.OZ + cz + 0.62)
    rim = []
    for s in range(12):
        a = 2 * math.pi * s / 12
        # Hand-scattered rather than stamped: no two reaches match, and the
        # patch reaches a little further downhill toward the pool.
        reach = 1.0 + 0.22 * math.sin(3 * a + 1.3) + 0.10 * math.sin(7 * a)
        rim.append((h.OX + cx + 0.66 * reach * math.cos(a), 0.012,
                    h.OZ + cz + 0.62 + 0.34 * reach * math.sin(a)
                    + (0.07 if math.sin(a) > 0 else 0.0)))
    for s in range(12):
        pts = [centre, rim[s], rim[(s + 1) % 12]]
        _facing(mb, "nsand_lm45", pts,
                [((p[0] - h.OX) % 2, (p[2] - h.OZ) % 2) for p in pts], (0.0, 1.0, 0.0))

    mb.quad(
        "r202_blossom",
        (h.OX + cx - 1.15, 0.04, h.OZ + cz + 0.80),
        (h.OX + cx + 1.15, 0.04, h.OZ + cz + 0.80),
        (h.OX + cx + 1.15, 2.58, h.OZ + cz - 0.55),
        (h.OX + cx - 1.15, 2.58, h.OZ + cz - 0.55),
        [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)],
    )


def _add_petals(mb, h) -> None:
    """Fallen blossom where it would actually collect, and nowhere else."""
    # On the water, clear of the deck's shadow: the pool and the east reach.
    for x, z in ((9.4, 11.5), (11.2, 12.2), (17.6, 12.1)):
        _ground(mb, h, "r202_petals", x, z, x + 1, z + 1, _WATER_Y + 0.03)
    # Under the new tree and along the north lip.
    for x, z in ((9.6, 10.0), (11.4, 10.2), (12.3, 9.4)):
        _ground(mb, h, "r202_petals", x, z, x + 1, z + 1, 0.025)


# ---------------------------------------------------------------------------
# The footbridge
# ---------------------------------------------------------------------------

def _deck_y(z: float) -> float:
    """The BDHC deck profile, unchanged: 0 -> 0.15 -> 0 over z=10..13."""
    if z < 11.0:
        return 0.15 * (z - 10.0)
    if z > 12.0:
        return 0.15 * (13.0 - z)
    return 0.15


def _add_deck(mb, h) -> None:
    """Transverse planks on the exact walking surface.

    Only the timber before the first strap at texel 9 is sampled once per tile across the
    four tiles and four planks per tile along the walk.  Short segments
    keep the sloped ends free of affine UV shear.
    """
    wood_u = 8.9 / 32.0
    for x0 in (13.0, 14.0, 15.0, 16.0):
        for s in range(12):
            z0, z1 = 10.0 + s * 0.25, 10.0 + (s + 1) * 0.25
            v0, v1 = z0 - 10.0, z1 - 10.0
            mb.quad(
                "r202_bridge",
                (h.OX + x0, _deck_y(z0), h.OZ + z0),
                (h.OX + x0, _deck_y(z1), h.OZ + z1),
                (h.OX + x0 + 1.0, _deck_y(z1), h.OZ + z1),
                (h.OX + x0 + 1.0, _deck_y(z0), h.OZ + z0),
                [(0.0, v0), (0.0, v1), (wood_u, v1), (wood_u, v0)],
            )
    # Dark edge boards just inside the railings.  They give the wide deck
    # a finished border from the approach, where the ribs are edge-on, and
    # they sit at the outer 0.16 of the edge tiles, clear of the walker.
    for x0, x1 in ((13.0, 13.16), (16.84, 17.0)):
        for s in range(12):
            z0, z1 = 10.0 + s * 0.25, 10.0 + (s + 1) * 0.25
            mb.quad(
                "r202_timber",
                (h.OX + x0, _deck_y(z0) + 0.018, h.OZ + z0),
                (h.OX + x0, _deck_y(z1) + 0.018, h.OZ + z1),
                (h.OX + x1, _deck_y(z1) + 0.018, h.OZ + z1),
                (h.OX + x1, _deck_y(z0) + 0.018, h.OZ + z0),
                [(0.0, z0), (0.0, z1), (0.16, z1), (0.16, z0)],
            )


def _add_arch_ribs(mb, h) -> None:
    """The silhouette: curved timber ribs, pilings and their bracing.

    The walking surface can only rise 0.15, so the arch lives underneath
    it.  Each rib's lower edge sweeps from the abutments up toward midspan,
    which is what you'd see from the pool or the east reach; the cross
    beams and X-bracing stop the pilings reading as four loose sticks.
    """
    stations = [10.0 + 0.375 * s for s in range(9)]

    def rib_bottom(z: float) -> float:
        t = (z - 11.5) / 1.5
        return -0.10 - 0.38 * t * t

    for x, outward in ((12.96, -1.0), (17.04, 1.0)):
        inner = x - outward * 0.16
        for z0, z1 in zip(stations, stations[1:]):
            # Outer face, then the underside back to the deck so the rib
            # has real thickness at grazing angles.
            _facing(
                mb, "r202_timber",
                [(h.OX + x, _deck_y(z0) - 0.02, h.OZ + z0),
                 (h.OX + x, _deck_y(z1) - 0.02, h.OZ + z1),
                 (h.OX + x, rib_bottom(z1), h.OZ + z1),
                 (h.OX + x, rib_bottom(z0), h.OZ + z0)],
                [(z0, 0.0), (z1, 0.0), (z1, 0.45), (z0, 0.45)],
                (outward, 0.0, 0.0),
            )
            _facing(
                mb, "r202_timber",
                [(h.OX + x, rib_bottom(z0), h.OZ + z0),
                 (h.OX + x, rib_bottom(z1), h.OZ + z1),
                 (h.OX + inner, rib_bottom(z1), h.OZ + z1),
                 (h.OX + inner, rib_bottom(z0), h.OZ + z0)],
                [(z0, 0.0), (z1, 0.0), (z1, 0.16), (z0, 0.16)],
                (0.0, -1.0, 0.0),
            )
            # Roundish lower chord following the curve.
            mb.beam("r202_timber",
                    (h.OX + x - outward * 0.08, rib_bottom(z0), h.OZ + z0),
                    (h.OX + x - outward * 0.08, rib_bottom(z1), h.OZ + z1), 0.075)

    # Pilings in pairs, tied across the channel and braced along each side.
    for pz in (11.0, 12.0):
        for px in (13.3, 16.7):
            mb.box("r202_timber", h.OX + px - 0.11, _WATER_Y - 0.08, h.OZ + pz - 0.11,
                   h.OX + px + 0.11, _deck_y(pz) - 0.10, h.OZ + pz + 0.11, uv_scale=0.5)
        mb.beam("r202_timber", (h.OX + 13.2, -0.28, h.OZ + pz),
                (h.OX + 16.8, -0.28, h.OZ + pz), 0.07)
    for px in (13.3, 16.7):
        mb.beam("r202_timber", (h.OX + px, -0.66, h.OZ + 11.0),
                (h.OX + px, -0.16, h.OZ + 12.0), 0.05)
        mb.beam("r202_timber", (h.OX + px, -0.16, h.OZ + 11.0),
                (h.OX + px, -0.66, h.OZ + 12.0), 0.05)
        # Knee braces from the pilings out to the ribs' low ends.
        mb.beam("r202_timber", (h.OX + px, -0.55, h.OZ + 11.0),
                (h.OX + px, -0.30, h.OZ + 10.35), 0.05)
        mb.beam("r202_timber", (h.OX + px, -0.55, h.OZ + 12.0),
                (h.OX + px, -0.30, h.OZ + 12.65), 0.05)


def _add_abutments(mb, h) -> None:
    """Rock abutments the player can actually see at both mouths.

    The buried sill alone didn't read at all in the hero view: the trail's
    apron covered it and the deck seemed to start in mid-air.  Now brown
    rock cheeks flank each mouth a little proud of the grass, with a timber
    threshold across the deck end tying them together.  Cheeks stay inside
    the channel rows, and the threshold rises only 0.04, so neither the
    four-wide crossing nor its heights change in any way that matters.
    """
    for z0, z1 in ((9.84, 10.22), (12.78, 13.16)):
        mb.box("r202_cliff", h.OX + 12.78, _WATER_Y - 0.06, h.OZ + z0,
               h.OX + 17.22, -0.12, h.OZ + z1,
               uv_rect=(0.0, 0.14, 2.2, 0.78))
        mb.box("r202_timber", h.OX + 12.72, -0.12, h.OZ + z0 + 0.04,
               h.OX + 17.28, -0.015, h.OZ + z1 - 0.04, uv_scale=0.5)
    for z0, z1 in ((10.0, 10.42), (12.58, 13.0)):
        for x0, x1 in ((12.49, 13.0), (17.0, 17.51)):
            mb.box("r202_cliff", h.OX + x0, _WATER_Y - 0.06, h.OZ + z0,
                   h.OX + x1, 0.17, h.OZ + z1,
                   uv_rect=(0.1, 0.10, 0.75, 0.80))
            # Timber cap where the rib and railing land on the stone.
            mb.box("r202_timber", h.OX + x0 + 0.09, 0.17, h.OZ + z0 + 0.07,
                   h.OX + x1 - 0.09, 0.20, h.OZ + z1 - 0.07, uv_scale=0.5)
        # Threshold sill across the mouth, its top following the deck ends.
        edge = 10.0 if z0 == 10.0 else 13.0
        near, far = (10.02, 10.20) if edge == 10.0 else (12.80, 12.98)
        mb.box("r202_timber", h.OX + 12.96, -0.06, h.OZ + near,
               h.OX + 17.04, _deck_y((near + far) / 2) + 0.04, h.OZ + far,
               uv_scale=0.5)


def _add_railings(mb, h) -> None:
    """Arched handrails, balusters and warm lantern newels.

    Posts stand outside x=13..17 (only their caps overhang the edge tiles
    by a tenth), so the full four-tile crossing stays clear.  The handrail carries a little more arch than the deck
    can, which is the curve you actually read from the approach.
    """
    def rail_y(z: float) -> float:
        return _deck_y(z) + 0.80 + 0.07 * math.cos(math.pi * (z - 11.5) / 3.0) ** 2

    for x in (12.90, 17.10):
        stations = [10.10 + 0.35 * s for s in range(9)]
        for z0, z1 in zip(stations, stations[1:]):
            mb.beam("r202_timber", (h.OX + x, rail_y(z0), h.OZ + z0),
                    (h.OX + x, rail_y(z1), h.OZ + z1), 0.085)
            mb.beam("r202_timber", (h.OX + x, _deck_y(z0) + 0.42, h.OZ + z0),
                    (h.OX + x, _deck_y(z1) + 0.42, h.OZ + z1), 0.038)
        # Sturdy posts at the bays, slimmer balusters between them.  Their
        # feet land on the rib, a little below the deck edge.
        for z in (10.75, 11.5, 12.25):
            mb.box("r202_timber", h.OX + x - 0.075, _deck_y(z) - 0.10, h.OZ + z - 0.075,
                   h.OX + x + 0.075, rail_y(z) + 0.05, h.OZ + z + 0.075, uv_scale=0.5)
            mb.box("r202_timber", h.OX + x - 0.11, rail_y(z) + 0.05, h.OZ + z - 0.11,
                   h.OX + x + 0.11, rail_y(z) + 0.12, h.OZ + z + 0.11, uv_scale=1.0)
            # Timber shoe bolting the post to the rib.
            mb.box("r202_timber", h.OX + x - 0.13, _deck_y(z) - 0.09, h.OZ + z - 0.13,
                   h.OX + x + 0.13, _deck_y(z) + 0.03, h.OZ + z + 0.13, uv_scale=1.0)
        for z in (10.42, 11.12, 11.87, 12.58):
            mb.box("r202_timber", h.OX + x - 0.04, _deck_y(z) - 0.06, h.OZ + z - 0.04,
                   h.OX + x + 0.04, rail_y(z) - 0.04, h.OZ + z + 0.04, uv_scale=0.5)
        # Lantern newels on small rock plinths over the cheeks.  The old
        # posts started below the deck edge, which is why they looked
        # planted in the deck itself from the approach.
        for z in (10.16, 12.84):
            mb.box("r202_cliff", h.OX + x - 0.20, -0.10, h.OZ + z - 0.20,
                   h.OX + x + 0.20, 0.16, h.OZ + z + 0.20,
                   uv_rect=(0.15, 0.12, 0.70, 0.78))
            mb.box("r202_timber", h.OX + x - 0.15, 0.16, h.OZ + z - 0.15,
                   h.OX + x + 0.15, 0.21, h.OZ + z + 0.15, uv_scale=1.0)
            h.add_lantern_post(mb, h.OX + x, h.OZ + z, y_base=0.21)


def add_brook(mb, h) -> None:
    """Add the whole Blossom Brook centerpiece to the Route 202 mesh.

    Draw order matters only for the transparent petals and boulder foam,
    so they come after the water; the bridge stands over everything.
    """
    _add_banks_and_water(mb, h)
    _add_tree_mound(mb, h)
    _add_blossom_frame(mb, h)
    # Rock where a real bank would shed it: clusters in the pool's rounded
    # corners and the concave joint, single stones breaking the north rim,
    # and a low spit easing the water around the east mound.  Nothing sits
    # south of the east reach, where low bushes are taking over.
    for cx, cz, width in ((9.75, 11.55, 0.78), (10.25, 12.45, 0.55),
                          (9.65, 12.55, 0.62), (11.35, 11.30, 0.46),
                          (12.55, 11.35, 0.70), (12.15, 12.55, 0.42),
                          (17.75, 10.55, 0.52), (18.45, 11.75, 0.66),
                          (19.05, 12.35, 0.46), (18.15, 12.45, 0.40)):
        _add_boulder(mb, h, cx, cz, width)
    _add_petals(mb, h)
    _add_abutments(mb, h)
    _add_arch_ribs(mb, h)
    _add_deck(mb, h)
    _add_railings(mb, h)
