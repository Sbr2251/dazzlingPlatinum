#!/usr/bin/env python3
"""Blossom Brook and its arched timber footbridge for Route 202 chunk 014.

This module replaces both former builders in ``build_route_202.py``:

    from blossom_brook import add_brook, brook_materials

    materials = make_r202_materials() + brook_materials()
    # ... where the builder formerly called add_sunken_brook/add_footbridge:
    add_brook(mb)

The lead only needs that materials extension; ``add_brook`` itself does not
touch permissions, BDHC, events, trail tiles, or the camera.  The channel
keeps the old local footprint (pool x=9..12/z=11..12, channel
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
import sys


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


def _host():
    """Return build_route_202 without making the lead's import circular.

    The lead may import this module at the top of build_route_202, and may
    also run that file as ``__main__``.  Reuse the running host when it is
    the one asking; otherwise import it normally, inside the call.
    """
    main = sys.modules.get("__main__")
    if main is not None and hasattr(main, "ALL_WATER_TILES") and hasattr(main, "add_lantern_post"):
        return main
    import build_route_202
    return build_route_202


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

# One perimeter for the whole carve.  (13, 11) is the concave corner where
# the side pool meets the channel; offsetting every vertex by the sum of
# its two inward edge normals miters convex and concave corners alike.
_PERIMETER = [(9.0, 11.0), (13.0, 11.0), (13.0, 10.0),
              (21.0, 10.0), (21.0, 13.0), (9.0, 13.0)]

# (inset from the tile edge, height, material of the band below, v0, v1,
#  u repeats per tile).  The criffp2 bands and their V splits follow the
# stock cliff profile; hamabe's lower half is its animated sand-to-foam
# shoreline, exactly as the stock beaches sample it.
_PROFILE = [
    (0.00, 0.00, "r202_cliff", 0.000, 0.125, 1.0),   # grass brow
    (0.13, -0.10, "r202_cliff", 0.125, 0.760, 1.0),  # warm rock face
    (0.21, -0.58, "r202_foam", 0.530, 0.992, 0.5),   # sandy foam apron
    (0.38, -0.86, None, 0.0, 0.0, 0.0),               # foot, below water
]
_WATER_Y = -0.75


def _perimeter_stations() -> list[tuple[float, float, float, float, float]]:
    """(x, z, inward_x, inward_z, wobble) every half tile around the carve.

    The wobble is a gentle deterministic meander for the lower bank rings.
    It fades to zero at every corner and across the bridge abutments
    (x=13..17 on the z=10 and z=13 edges), so the miters stay watertight
    and the stonework meets a straight bank.
    """
    stations = []
    count = len(_PERIMETER)
    for e in range(count):
        ax, az = _PERIMETER[e]
        bx, bz = _PERIMETER[(e + 1) % count]
        length = abs(bx - ax) + abs(bz - az)
        steps = round(length * 2)
        # Interior lies south/east/north/west of these edges in turn; the
        # traversal keeps it on the same hand throughout.
        inward = ((bz - az) / length, -(bx - ax) / length)
        if _inside((ax + bx) / 2 + inward[0] * 0.1, (az + bz) / 2 + inward[1] * 0.1) is False:
            inward = (-inward[0], -inward[1])
        for s in range(steps):
            t = s / steps
            x, z = ax + (bx - ax) * t, az + (bz - az) * t
            # Vertex stations take both edges' inward normals (the miter);
            # edge stations take their own.
            if s == 0:
                px, pz = _PERIMETER[e - 1]
                plen = abs(ax - px) + abs(az - pz)
                prev = ((az - pz) / plen, -(ax - px) / plen)
                if _inside((ax + px) / 2 + prev[0] * 0.1, (az + pz) / 2 + prev[1] * 0.1) is False:
                    prev = (-prev[0], -prev[1])
                ix, iz = inward[0] + prev[0], inward[1] + prev[1]
            else:
                ix, iz = inward
            fade = math.sin(math.pi * t)
            if z in (10.0, 13.0) and 12.5 <= x <= 17.5:
                fade = 0.0
            wobble = 0.045 * fade * math.sin(2.1 * (x + z) + 1.7 * e)
            stations.append((x, z, ix, iz, wobble))
    return stations


def _inside(x: float, z: float) -> bool:
    return (9 <= x <= 21 and 11 <= z <= 13) or (13 <= x <= 21 and 10 <= z <= 11)


def _add_banks_and_water(mb, h) -> None:
    # Animated sea, one repeat per tile as the stock coast draws it, laid
    # tile by tile under the bank feet (which end below the surface).
    for lx, lz in sorted(h.ALL_WATER_TILES):
        _ground(mb, h, "r202_sea", lx, lz, lx + 1, lz + 1, _WATER_Y)

    stations = _perimeter_stations()
    rings = []
    for ring, (inset, y, *_rest) in enumerate(_PROFILE):
        # The lip stays on the tile edge; lower rings pick up the meander.
        sway = (0.0, 0.35, 0.8, 1.0)[ring]
        rings.append([
            (h.OX + x + ix * (inset + wobble * sway),
             y + (0.012 * math.sin(3.0 * (x - z)) if ring == 2 else 0.0),
             h.OZ + z + iz * (inset + wobble * sway))
            for x, z, ix, iz, wobble in stations
        ])

    # Cumulative U around the carve, so rock strata and foam don't restart
    # (and visibly repeat a motif) at every corner.
    along = [0.0]
    for i in range(1, len(stations) + 1):
        a, b = stations[i - 1], stations[i % len(stations)]
        along.append(along[-1] + abs(b[0] - a[0]) + abs(b[1] - a[1]))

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

    That tree stands in the east channel, so the brook ends around a small
    rooted mound: foam apron, rock shoulder, grass top sized under the
    tree's own shadow card.  If the lead later drops the tree, this still
    reads as the planted point where the brook turns out of sight.
    """
    cx, cz = 20.0, 11.6
    segments = 14
    # (rx, rz, y, material below, v0, v1)
    profile = [
        (1.08, 0.98, -0.01, "r202_cliff", 0.0, 0.76),
        (1.18, 1.07, -0.56, "r202_foam", 0.530, 0.992),
        (1.32, 1.18, -0.86, None, 0.0, 0.0),
    ]
    rings = []
    for rx, rz, y, *_rest in profile:
        ring = []
        for s in range(segments):
            a = 2 * math.pi * s / segments
            wobble = 1.0 + 0.045 * math.sin(3 * a + 0.8)
            # A squarish rounded plan, so the tree's shadow card rests on
            # grass at its corners too.
            ca, sa = math.cos(a), math.sin(a)
            px = math.copysign(abs(ca) ** 0.7, ca)
            pz = math.copysign(abs(sa) ** 0.7, sa)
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

    cx, cz = 10.4, 9.9
    # Shallow earth patch under the trunk, kept inside the blocked cap and
    # the grass behind it.
    centre = (h.OX + cx, 0.012, h.OZ + cz + 0.55)
    rim = []
    for s in range(12):
        a = 2 * math.pi * s / 12
        rim.append((h.OX + cx + 1.05 * math.cos(a), 0.012,
                    h.OZ + cz + 0.55 + 0.48 * math.sin(a)))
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

    Only the timber part of r202_bridge is sampled (its right quarter is a
    grey strap that used to stripe every tile of deck), twice across the
    four tiles and four planks per tile along the walk.  Short segments
    keep the sloped ends free of affine UV shear.
    """
    wood_u = 23.0 / 32.0
    for x0 in (13.0, 15.0):
        for s in range(12):
            z0, z1 = 10.0 + s * 0.25, 10.0 + (s + 1) * 0.25
            v0, v1 = z0 - 10.0, z1 - 10.0
            mb.quad(
                "r202_bridge",
                (h.OX + x0, _deck_y(z0), h.OZ + z0),
                (h.OX + x0, _deck_y(z1), h.OZ + z1),
                (h.OX + x0 + 2.0, _deck_y(z1), h.OZ + z1),
                (h.OX + x0 + 2.0, _deck_y(z0), h.OZ + z0),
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
    """Rock abutments and timber sills where the bridge meets the banks.

    Tops sit just below the walking surface, so the crossing still reads
    as one smooth path, while the lantern newels get something solid to
    stand on instead of hovering over the old bank slope.
    """
    for z0, z1 in ((9.84, 10.22), (12.78, 13.16)):
        mb.box("r202_cliff", h.OX + 12.78, _WATER_Y - 0.06, h.OZ + z0,
               h.OX + 17.22, -0.12, h.OZ + z1,
               uv_rect=(0.0, 0.14, 2.2, 0.78))
        mb.box("r202_timber", h.OX + 12.72, -0.12, h.OZ + z0 + 0.04,
               h.OX + 17.28, -0.015, h.OZ + z1 - 0.04, uv_scale=0.5)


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
        for z in (10.42, 11.12, 11.87, 12.58):
            mb.box("r202_timber", h.OX + x - 0.04, _deck_y(z) - 0.06, h.OZ + z - 0.04,
                   h.OX + x + 0.04, rail_y(z) - 0.04, h.OZ + z + 0.04, uv_scale=0.5)
        # Lantern newels on the abutment sills, at both mouths.
        for z in (10.10, 12.90):
            h.add_lantern_post(mb, h.OX + x, h.OZ + z, y_base=-0.02)


def add_brook(mb) -> None:
    """Add the whole Blossom Brook centerpiece to the Route 202 mesh.

    Draw order matters only for the transparent petals and boulder foam,
    so they come after the water; the bridge stands over everything.
    """
    h = _host()
    _add_banks_and_water(mb, h)
    _add_tree_mound(mb, h)
    _add_blossom_frame(mb, h)
    for cx, cz, width in ((10.1, 12.05, 0.72), (12.35, 11.45, 0.55),
                          (18.05, 11.15, 0.65)):
        _add_boulder(mb, h, cx, cz, width)
    _add_petals(mb, h)
    _add_abutments(mb, h)
    _add_arch_ribs(mb, h)
    _add_deck(mb, h)
    _add_railings(mb, h)
