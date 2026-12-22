#!/usr/bin/env python3
"""The Route 202 dirt trail: one winding path where the old build laid grey slabs.

The trail is geometry, not a set of painted tiles. Each reach follows a
filleted centreline in LOCAL chunk coordinates (world = local + (160, 800))
and carries a solid dirt core with a scalloped dirt-to-turf strip down each
side, so the bends curve at a constant width instead of stepping from tile to
tile. The footprint is roughly three tiles across, tapering a little on the
quiet north exit and easing wider where it meets the bridge.

It follows the route the player can actually walk:

  1. a rounded south entrance near (185, 831) that curves west to the
     catching lesson at (180, 827) and stops flush with the mandatory grass;
  2. the clearing on the far side of that grass, entered on the same
     centreline, drifting gently north before it slips into the west grass;
  3. out of the west grass at its north end (never through the south ledge),
     north around the left side, east through Tristan's sightline at x=166,
     down past the front of the wayside bench, then north to the bridge with
     the Trainer Tips sign left standing on the trail's shoulder;
  4. north of the bridge as a narrower, quieter path to a rounded exit.

Tall grass is never paved. The dirt ends square to each grass boundary and
resumes on the aligned centreline, so the grass reads as the path passing
through it rather than as a gap in the design. Cobble survives only as a short
chamfered threshold at each bridge mouth, inset inside the dirt.

Materials are references to materials the chunk already uses -- ``nsand_lm45``
for the dirt core, the scalloped lower half of ``nsandp_lm63`` for the edges,
``ngrass_lm32`` to returf the stock paths, and ``r202_cobble`` for the two
thresholds. Nothing here imports art, and no shared texture set changes.

Integration surface:

  - ``build_trail_tiles(perms)`` -- every local (lx, lz) tile the trail
    surface touches, dirt and thresholds alike. This is the exclusion set
    meadow planting wants. ``build_dirt_tiles`` and
    ``build_cobble_approach_tiles`` split it if a caller needs the parts.
  - ``strip_stock_trail_meshes(mesh, trail_tiles, origin)`` -- drops every
    stock dirt path quad (including the dead-end branches, so none peek out
    beside the new trail) plus the stray snow decals lying on the west exit,
    and returns the tiles that lost their ground.
  - ``add_route_trail(mb, perms, origin, repair_tiles)`` -- returfs those
    tiles at y=0 and lays the trail over them. It verifies the finished
    geometry against ``perms`` first and raises if a later layout change has
    moved grass, water, a ledge or a prop under it.

``perms`` is the builder's permission grid, indexed ``perms[lz][lx]``, after
the bridge and bench have been carved into it.
"""
from __future__ import annotations

import math
from functools import lru_cache

Point = tuple[float, float]
# (material, local polygon, uvs, height, kind) -- kind is "dirt" or "cobble".
Polygon = tuple[str, tuple[Point, ...], tuple[Point, ...], float, str]

DIRT_MAT = "nsand_lm45"
EDGE_MAT = "nsandp_lm63"
TURF_MAT = "ngrass_lm32"
COBBLE_MAT = "r202_cobble"
STOCK_PATH_MATS = (DIRT_MAT, EDGE_MAT)
STOCK_SNOW_MATS = ("s_snow02_lm1", "s_snow03_lm1")

TILE_TALL_GRASS = 0x0002

DIRT_Y = 0.015
COBBLE_Y = 0.020

# The lower half of nsandp is a one-tile-deep edge: dirt at v=.5, scalloping
# into turf by v=1. Insetting by 1/128 keeps neighbouring atlas rows from
# bleeding in, which is how the stock map maps the same strip.
EDGE_V_DIRT = 0.508
EDGE_V_TURF = 0.992
EDGE_DEPTH = 1.0  # the strip was drawn one tile deep; keep its texel density

# Centreline waypoints as (lx, lz, half width, corner trim). Terminal reaches
# that meet grass or the bridge run exactly along an axis -- a slanted end
# would cut into the grass on one side and leave a turf notch on the other.
# The last two fields of a reach name which end, if any, gets a rounded cap.
_REACHES: tuple[tuple[str, tuple[tuple[float, float, float, float], ...], bool, bool], ...] = (
    # South entrance (25.5, 30.5) west to the lesson, flush with grass at x=20.
    (
        "entrance",
        (
            (25.5, 30.5, 1.40, 0.0),
            (26.0, 27.5, 1.40, 2.0),
            (20.0, 27.5, 1.40, 0.0),
        ),
        True,
        False,
    ),
    # Ruth's clearing between the two grass patches, x=14 down to x=8.
    (
        "clearing",
        (
            (14.0, 27.5, 1.40, 0.0),
            (12.7, 27.5, 1.40, 0.6),
            (11.0, 27.8, 1.40, 0.8),
            (9.4, 26.9, 1.36, 0.6),
            (8.0, 26.9, 1.36, 0.0),
        ),
        False,
        False,
    ),
    # West grass exit at z=19, around the left, through Tristan's sightline
    # (x=6, z=14..18) near z=16, past the bench front, up to the bridge mouth.
    (
        "bench",
        (
            (4.4, 19.0, 1.38, 0.0),
            (4.4, 16.6, 1.38, 1.1),
            (6.4, 15.7, 1.40, 1.1),
            (8.6, 17.2, 1.42, 1.0),
            (10.5, 17.7, 1.45, 0.8),
            (13.3, 17.7, 1.45, 0.8),
            (15.4, 16.1, 1.45, 0.8),
            (15.0, 14.2, 1.50, 0.7),
            (15.0, 13.0, 1.55, 0.0),
        ),
        False,
        False,
    ),
    # North of the bridge, narrowing as it leaves the brook behind.
    (
        "north",
        (
            (15.0, 10.0, 1.55, 0.0),
            (15.0, 8.8, 1.48, 0.6),
            (14.0, 6.8, 1.38, 1.0),
            (13.6, 4.2, 1.30, 0.9),
            (13.9, 1.9, 1.26, 0.0),
        ),
        False,
        True,
    ),
)

# Chamfered cobble thresholds: (z, half width) stations out from each bridge
# mouth, centred on the deck at x=15. Under three quarters of a tile deep.
_COBBLE_PROFILES = (
    ((13.0, 1.52), (13.24, 1.52), (13.52, 1.38), (13.70, 0.95)),
    ((10.0, 1.52), (9.76, 1.52), (9.48, 1.38), (9.30, 0.95)),
)
_BRIDGE_CENTRE_X = 15.0


# ---------------------------------------------------------------------------
# Centreline
# ---------------------------------------------------------------------------

def _add(a: Point, b: Point) -> Point:
    return (a[0] + b[0], a[1] + b[1])


def _sub(a: Point, b: Point) -> Point:
    return (a[0] - b[0], a[1] - b[1])


def _mul(a: Point, s: float) -> Point:
    return (a[0] * s, a[1] * s)


def _norm(a: Point) -> Point:
    length = math.hypot(*a)
    return (a[0] / length, a[1] / length)


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _stations(waypoints) -> list[tuple[Point, Point, float, float]]:
    """Sample a reach as (centre, tangent, half width, arc length).

    Corners become quadratic Beziers trimmed back along both neighbours, which
    keeps the curve inside its control polygon: a bend can't overshoot into a
    bench or a grass tile the way a spline might. Stations land well under a
    tile apart, so the renderer's affine UV interpolation never gets a quad
    big enough to shear.
    """
    points = [(p[0], p[1]) for p in waypoints]
    widths = [p[2] for p in waypoints]

    trims = []
    for i in range(1, len(points) - 1):
        before = math.hypot(*_sub(points[i], points[i - 1]))
        after = math.hypot(*_sub(points[i + 1], points[i]))
        # Never let two corners claim the same stretch of segment.
        trim = min(waypoints[i][3], 0.46 * before, 0.46 * after)
        start = _add(points[i], _mul(_norm(_sub(points[i - 1], points[i])), trim))
        end = _add(points[i], _mul(_norm(_sub(points[i + 1], points[i])), trim))
        trims.append((
            start,
            end,
            _lerp(widths[i], widths[i - 1], trim / before),
            _lerp(widths[i], widths[i + 1], trim / after),
        ))

    pieces = []
    cursor, cursor_width = points[0], widths[0]
    for i, (start, end, start_width, end_width) in enumerate(trims, 1):
        pieces.append(("line", cursor, start, cursor_width, start_width))
        pieces.append(("bend", start, points[i], end, start_width, widths[i], end_width))
        cursor, cursor_width = end, end_width
    pieces.append(("line", cursor, points[-1], cursor_width, widths[-1]))

    sampled: list[tuple[Point, Point, float]] = []
    for piece in pieces:
        if piece[0] == "line":
            _, a, b, width_a, width_b = piece
            length = math.hypot(*_sub(b, a))
            if length < 1e-6:
                continue
            steps = max(1, math.ceil(length / 0.45))
            tangent = _norm(_sub(b, a))
            for j in range(steps + 1):
                u = j / steps
                sampled.append((_add(a, _mul(_sub(b, a), u)), tangent, _lerp(width_a, width_b, u)))
        else:
            _, a, corner, b, width_a, width_corner, width_b = piece
            span = math.hypot(*_sub(corner, a)) + math.hypot(*_sub(b, corner))
            steps = max(4, math.ceil(span / 0.38))
            for j in range(steps + 1):
                u = j / steps
                centre = _add(
                    _add(_mul(a, (1 - u) ** 2), _mul(corner, 2 * (1 - u) * u)),
                    _mul(b, u * u),
                )
                tangent = _add(_mul(_sub(corner, a), 2 * (1 - u)), _mul(_sub(b, corner), 2 * u))
                width = (1 - u) ** 2 * width_a + 2 * (1 - u) * u * width_corner + u * u * width_b
                sampled.append((centre, _norm(tangent), width))

    stations: list[tuple[Point, Point, float]] = []
    for station in sampled:
        if not stations or math.hypot(*_sub(station[0], stations[-1][0])) > 0.08:
            stations.append(station)
        elif station is sampled[-1]:
            stations[-1] = station

    lengths = [0.0]
    for a, b in zip(stations, stations[1:]):
        lengths.append(lengths[-1] + math.hypot(*_sub(b[0], a[0])))
    return [(centre, tangent, width, s) for (centre, tangent, width), s in zip(stations, lengths)]


# ---------------------------------------------------------------------------
# Surface polygons (local coordinates; nothing here knows about the world)
# ---------------------------------------------------------------------------

def _cap_polygons(station, outward_sign: float) -> list[Polygon]:
    """A semicircular worn end: dirt core fan inside a scalloped annulus."""
    centre, tangent, half, s = station
    outward = _mul(tangent, outward_sign)
    normal = (-tangent[1], tangent[0])
    core = half - EDGE_DEPTH
    steps = 14
    directions = []
    for j in range(steps + 1):
        angle = -math.pi / 2 + math.pi * j / steps
        directions.append(_add(_mul(outward, math.cos(angle)), _mul(normal, math.sin(angle))))

    polygons: list[Polygon] = []
    for j, (d0, d1) in enumerate(zip(directions, directions[1:])):
        fan = (centre, _add(centre, _mul(d0, core)), _add(centre, _mul(d1, core)))
        polygons.append((DIRT_MAT, fan, fan, DIRT_Y, "dirt"))
        annulus = (
            _add(centre, _mul(d0, core)),
            _add(centre, _mul(d0, half)),
            _add(centre, _mul(d1, half)),
            _add(centre, _mul(d1, core)),
        )
        # 1.5 of u around the cap lands both joins on the same scallop phase as
        # the straight edge strips, whose scallops repeat every 0.25 of u.
        u0 = s / 2 + (j / steps - 0.5) * 1.5
        u1 = s / 2 + ((j + 1) / steps - 0.5) * 1.5
        polygons.append((
            EDGE_MAT,
            annulus,
            ((u0, EDGE_V_DIRT), (u0, EDGE_V_TURF), (u1, EDGE_V_TURF), (u1, EDGE_V_DIRT)),
            DIRT_Y,
            "dirt",
        ))
    return polygons


@lru_cache(maxsize=1)
def _trail_polygons() -> tuple[Polygon, ...]:
    polygons: list[Polygon] = []

    for _name, waypoints, cap_start, cap_end in _REACHES:
        stations = _stations(waypoints)
        for a, b in zip(stations, stations[1:]):
            rows = []
            for centre, tangent, half, _s in (a, b):
                normal = (-tangent[1], tangent[0])
                core = half - EDGE_DEPTH
                offsets = (-half, -core, 0.0, core, half)
                rows.append([_add(centre, _mul(normal, offset)) for offset in offsets])
            # Edge, core split down the middle, edge. The core takes planar UVs
            # straight from local coordinates, so the dirt grain stays put in
            # the world and never stretches around the outside of a bend; the
            # edges run u along arc length to hold their scallop rhythm.
            for k in range(4):
                quad = (rows[0][k], rows[1][k], rows[1][k + 1], rows[0][k + 1])
                if k in (1, 2):
                    polygons.append((DIRT_MAT, quad, quad, DIRT_Y, "dirt"))
                    continue
                inner_first = k == 3
                v0, v1 = (EDGE_V_DIRT, EDGE_V_TURF) if inner_first else (EDGE_V_TURF, EDGE_V_DIRT)
                polygons.append((
                    EDGE_MAT,
                    quad,
                    ((a[3] / 2, v0), (b[3] / 2, v0), (b[3] / 2, v1), (a[3] / 2, v1)),
                    DIRT_Y,
                    "dirt",
                ))
        if cap_start:
            polygons.extend(_cap_polygons(stations[0], -1.0))
        if cap_end:
            polygons.extend(_cap_polygons(stations[-1], 1.0))

    for profile in _COBBLE_PROFILES:
        for (z0, half0), (z1, half1) in zip(profile, profile[1:]):
            centre = _BRIDGE_CENTRE_X
            halves = (
                ((centre - half0, z0), (centre - half1, z1), (centre, z1), (centre, z0)),
                ((centre, z0), (centre, z1), (centre + half1, z1), (centre + half0, z0)),
            )
            for quad in halves:
                # The cobble texture covers two tiles, matching the dirt's texel density.
                polygons.append((
                    COBBLE_MAT,
                    quad,
                    tuple((x / 2, z / 2) for x, z in quad),
                    COBBLE_Y,
                    "cobble",
                ))
    return tuple(polygons)


# ---------------------------------------------------------------------------
# Footprint and permission checks
# ---------------------------------------------------------------------------

def _inside(point: Point, polygon: tuple[Point, ...]) -> bool:
    """Convex polygons only, which is every quad and fan this module makes."""
    sign = None
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        cross = (b[0] - a[0]) * (point[1] - a[1]) - (b[1] - a[1]) * (point[0] - a[0])
        if abs(cross) > 1e-9:
            if sign is None:
                sign = cross > 0
            elif (cross > 0) != sign:
                return False
    return True


@lru_cache(maxsize=1)
def _covered_tiles() -> dict[tuple[int, int], set[str]]:
    polygons = _trail_polygons()
    """Tiles each polygon actually covers, sampled 32x32 per tile.

    Sample centres rather than vertices, so a reach that ends exactly on a
    grass boundary doesn't claim the grass tile it only touches.
    """
    covered: dict[tuple[int, int], set[str]] = {}
    step = 32
    for _mat, polygon, _uvs, _y, kind in polygons:
        x0, x1 = min(p[0] for p in polygon), max(p[0] for p in polygon)
        z0, z1 = min(p[1] for p in polygon), max(p[1] for p in polygon)
        for iz in range(int(z0 * step), int(z1 * step) + 1):
            for ix in range(int(x0 * step), int(x1 * step) + 1):
                point = ((ix + 0.5) / step, (iz + 0.5) / step)
                if _inside(point, polygon):
                    tile = (math.floor(point[0]), math.floor(point[1]))
                    covered.setdefault(tile, set()).add(kind)
    return covered


def verify_trail(perms: list[list[int]]) -> None:
    """Raise if any of the trail isn't standing on plain walkable ground.

    This is the check that keeps a later brook, bench or grass change honest:
    moving any of them under the trail stops the build instead of quietly
    paving an encounter tile or running dirt into the water.
    """
    bad = []
    for (lx, lz) in sorted(_covered_tiles()):
        if not (0 <= lx < 32 and 0 <= lz < 32):
            bad.append(f"({lx},{lz}) is outside the chunk")
        elif perms[lz][lx] != 0:
            bad.append(f"({lx},{lz})=0x{perms[lz][lx]:04x}")
    if bad:
        raise AssertionError("Route 202 trail leaves walkable ground at " + ", ".join(bad))


def _tiles_of_kind(perms: list[list[int]], kind: str | None) -> set[tuple[int, int]]:
    tiles = set()
    for (lx, lz), kinds in _covered_tiles().items():
        if kind is not None and kind not in kinds:
            continue
        if not (0 <= lx < 32 and 0 <= lz < 32):
            continue
        # Encounter and ledge tiles never belong to the footprint, even if a
        # caller hands over permissions from before the bridge was carved.
        value = perms[lz][lx]
        if value == TILE_TALL_GRASS or (value & 0x8000 and value & 0x7FFF):
            continue
        tiles.add((lx, lz))
    return tiles


def build_trail_tiles(perms: list[list[int]]) -> set[tuple[int, int]]:
    """Local (lx, lz) tiles the trail surface touches, thresholds included.

    The edge strips count: their turf half is still trail, and planting a
    meadow over it would put flowers through the scalloping.
    """
    return _tiles_of_kind(perms, None)


def build_dirt_tiles(perms: list[list[int]]) -> set[tuple[int, int]]:
    """Local tiles carrying dirt, without the cobble thresholds."""
    return _tiles_of_kind(perms, "dirt")


def build_cobble_approach_tiles(perms: list[list[int]]) -> set[tuple[int, int]]:
    """Local tiles carrying the two bridge thresholds."""
    return _tiles_of_kind(perms, "cobble")


# ---------------------------------------------------------------------------
# Stock paths out, new trail in
# ---------------------------------------------------------------------------

def strip_stock_trail_meshes(
    mesh: dict,
    trail_tiles: set[tuple[int, int]],
    origin: tuple[int, int] = (160, 800),
) -> tuple[dict, set[tuple[int, int]]]:
    """Remove every stock dirt path, returning (mesh, tiles needing turf).

    Stock Route 202 had a dead-end branch to the east grass, another into the
    north-east clearing and a stub pointing at the ledge. Leaving any of them
    would give the player two paths to read, so all of it goes and the new
    trail is the only one. Snow decals lying on the trail go too; the pair
    near the Sandgem signpost doesn't touch it and stays for the meadow pass
    to judge.
    """
    ox, oz = origin
    repair: set[tuple[int, int]] = set()
    kept_meshes = []

    for me in mesh["meshes"]:
        material = me["material"]
        if material in STOCK_PATH_MATS:
            for quad in me["quads"]:
                points = [me["positions"][i] for i in quad]
                x0 = math.floor(min(p[0] for p in points) - ox)
                x1 = math.ceil(max(p[0] for p in points) - ox)
                z0 = math.floor(min(p[2] for p in points) - oz)
                z1 = math.ceil(max(p[2] for p in points) - oz)
                repair.update((x, z) for x in range(x0, x1) for z in range(z0, z1))
            continue
        if material in STOCK_SNOW_MATS:
            kept_quads = []
            for quad in me["quads"]:
                points = [me["positions"][i] for i in quad]
                tiles = {
                    (x, z)
                    for x in range(math.floor(min(p[0] for p in points) - ox),
                                   math.ceil(max(p[0] for p in points) - ox))
                    for z in range(math.floor(min(p[2] for p in points) - oz),
                                   math.ceil(max(p[2] for p in points) - oz))
                }
                if not tiles & trail_tiles:
                    kept_quads.append(quad)
            if not kept_quads and not me["tris"]:
                continue
            me = dict(me)
            me["quads"] = kept_quads
        kept_meshes.append(me)

    out = dict(mesh)
    out["meshes"] = kept_meshes
    return out, repair


def _facing_up(polygon: tuple[Point, ...], uvs: tuple[Point, ...]):
    """Order a ground polygon so its normal points at the sky.

    The dirt and edge materials cull their back faces, and a ribbon's natural
    winding flips with its heading, so this can't be left to the caller.
    """
    area = sum(
        a[0] * b[1] - a[1] * b[0]
        for a, b in zip(polygon, polygon[1:] + polygon[:1])
    )
    if area > 0:
        return tuple(reversed(polygon)), tuple(reversed(uvs))
    return polygon, uvs


def add_route_trail(
    mb,
    perms: list[list[int]],
    origin: tuple[int, int] = (160, 800),
    repair_tiles=(),
) -> set[tuple[int, int]]:
    """Returf the stripped stock paths, then lay the trail. Returns its tiles.

    Turf goes down one tile at a time at y=0, exactly where the stock ground
    sat, so nothing z-fights and the meadow pass gets a clean lawn to plant.
    """
    verify_trail(perms)
    ox, oz = origin

    for lx, lz in sorted(repair_tiles):
        quad = (
            (float(lx), float(lz)),
            (float(lx), float(lz + 1)),
            (float(lx + 1), float(lz + 1)),
            (float(lx + 1), float(lz)),
        )
        polygon, uvs = _facing_up(quad, quad)
        mb.quad(TURF_MAT, *[(ox + x, 0.0, oz + z) for x, z in polygon], list(uvs))

    for material, local, local_uvs, y, _kind in _trail_polygons():
        polygon, uvs = _facing_up(local, local_uvs)
        points = [(ox + x, y, oz + z) for x, z in polygon]
        if len(points) == 3:
            mb.tri(material, *points, list(uvs))
        else:
            mb.quad(material, *points, list(uvs))
    return build_trail_tiles(perms)
