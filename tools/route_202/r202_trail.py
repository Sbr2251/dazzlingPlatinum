#!/usr/bin/env python3
"""The Route 202 dirt trail: one worn path from Sandgem's gate to the foot of Jubilife's stairs.

Each reach is a filleted centreline in LOCAL tiles with a solid dirt core and scalloped turf edges. It is broken only where the
route is meant to be: at the two encounter-grass bands, the earth steps and the bridge. At a grass band both ends are square-
shouldered and flush with the blades, at the same width and on the same line, so the grass reads as grown over the path.

The path runs a few tiles into the neighbouring chunks (z < 0 and z > 32); ``trail_polygons`` clips it for each one. Heights
come from layout.surface, and ``verify_trail`` fails the build if any sliver of dirt touches encounter grass, a ledge, water or
a blocked tile.
"""
from __future__ import annotations

import math
from functools import lru_cache

import r202_layout as L

Point = tuple[float, float]
# (material, local polygon, uvs, height, kind)
Polygon = tuple[str, tuple[Point, ...], tuple[Point, ...], float, str]

DIRT_MAT = "nsand_lm45"
EDGE_MAT = "nsandp_lm63"
TURF_MAT = "ngrass_lm32"

DIRT_Y = 0.028          # the core rides just above the scallops, so where two paths meet the dirt wins
EDGE_Y = 0.018
LAP = 0.05

# The lower half of nsandp is dirt at v=.5 scalloping into turf, but its turf
# rows are a brighter green than the surrounding meadow. Mapping the whole
# strip therefore framed the trail in a mint halo about a third of a tile
# wide. Stopping at v=.883 keeps the scallops and leaves roughly 0.15 tiles
# of turf, while the matching depth holds the strip's original texel density.
EDGE_V_DIRT = 0.508
EDGE_V_TURF = 0.883
EDGE_DEPTH = 0.78

# Centreline waypoints as (lx, lz, control half width, corner trim), then which ends get a square-shouldered cap.
_REACHES = (
    ("entrance", ((23.5, 38.9, 1.24, 0.0), (23.5, 37.3, 1.28, .9), (25.5, 35.3, 1.38, 1.1), (25.5, 27.5, 1.46, 2.6), (18.50, 27.5, 1.42, 0.0)), False, True),
    ("hollow", ((14.50, 27.5, 1.42, 0.0), (10.6, 27.5, 1.46, 1.2), (7.2, 27.3, 1.30, .9), (4.5, 26.9, 1.24, 1.6),
                (4.5, 25.0, 1.36, .1), (4.5, 24.51, 1.36, 0.0)), True, True),
    ("foot", ((4.5, 20.49, 1.36, 0.0), (4.5, 19.0, 1.42, 0.0)), True, False),
    ("wayside", ((4.5, 17.0, 1.42, 0.0), (4.5, 15.2, 1.46, 1.5), (7.6, 15.4, 1.40, 1.3), (9.4, 17.48, 1.40, .8),
                 (14.5, 17.48, 1.42, 1.5), (14.5, 14.0, 1.42, 0.0)), False, False),
    ("spur", ((14.3, 18.2, .80, 0.0), (14.7, 20.5, .86, 1.7), (18.2, 20.7, .78, .6), (20.15, 20.55, .46, 0.0)), False, True),
    ("fleck", ((20.98, 20.36, .30, 0.0), (21.22, 20.30, .26, 0.0)), True, True),
    ("fleck_far", ((21.58, 20.74, .19, 0.0), (21.74, 20.71, .17, 0.0)), True, True),
    ("crest", ((14.5, 9.0, 1.42, 0.0), (14.5, 8.3, 1.42, .3), (14.1, 6.2, 1.46, 1.2), (14.5, 3.0, 1.46, 1.6), (14.5, -2.02, 1.34, 0.0)), False, False),
)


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

    # Allocate trims per segment, not with one blanket fraction. A corner
    # beside an endpoint may use 95% of its open side, and two internal
    # corners share 92% of the segment between them in proportion to what
    # they asked for. The old 46% cap starved endpoint bends until their
    # radius fell inside the trail's half width and the inner edge folded
    # into grass triangles.
    segments = [
        math.hypot(*_sub(points[i + 1], points[i])) for i in range(len(points) - 1)
    ]
    requested = [[waypoints[i][3], waypoints[i][3]] for i in range(1, len(points) - 1)]
    for segment, length in enumerate(segments):
        claims = []
        if segment > 0:
            claims.append((segment - 1, 1))
        if segment < len(requested):
            claims.append((segment, 0))
        budget = (0.95 if len(claims) == 1 else 0.92) * length
        total = sum(requested[corner][side] for corner, side in claims)
        if total > budget:
            for corner, side in claims:
                requested[corner][side] *= budget / total

    trims = []
    for i in range(1, len(points) - 1):
        before, after = segments[i - 1], segments[i]
        trim_before, trim_after = requested[i - 1]
        start = _add(points[i], _mul(_norm(_sub(points[i - 1], points[i])), trim_before))
        end = _add(points[i], _mul(_norm(_sub(points[i + 1], points[i])), trim_after))
        trims.append((
            start,
            end,
            _lerp(widths[i], widths[i - 1], trim_before / before),
            _lerp(widths[i], widths[i + 1], trim_after / after),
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

CAP_DEPTH = .50


def _cap_polygons(station, outward_sign: float) -> list[Polygon]:
    """A worn, square-shouldered end that stops flush with the grass."""
    centre, tangent, half, s = station
    out, nrm = _mul(tangent, outward_sign), (-tangent[1], tangent[0])
    depth, core = min(CAP_DEPTH, half * .7), half - _edge(half)
    steps, power = 14, 4.0
    pts = []
    for j in range(steps + 1):
        a = -math.pi / 2 + math.pi * j / steps
        c, d = math.cos(a), math.sin(a)
        r = (abs(c) ** power + abs(d) ** power) ** (-1 / power)
        pts.append((c * r, d * r))

    def at(p, half_width, reach):
        return _add(centre, _add(_mul(out, p[0] * reach), _mul(nrm, p[1] * half_width)))
    polygons: list[Polygon] = []
    for j, (a, b) in enumerate(zip(pts, pts[1:])):
        fan = (centre, at(a, core + LAP, depth * .45 + LAP), at(b, core + LAP, depth * .45 + LAP))
        polygons.append((DIRT_MAT, fan, fan, DIRT_Y, "dirt"))
        ring = (at(a, core, depth * .45), at(a, half, depth), at(b, half, depth), at(b, core, depth * .45))
        u0, u1 = s / 2 + (j / steps - .5) * 1.5, s / 2 + ((j + 1) / steps - .5) * 1.5
        polygons.append((EDGE_MAT, ring, ((u0, EDGE_V_DIRT), (u0, EDGE_V_TURF), (u1, EDGE_V_TURF), (u1, EDGE_V_DIRT)), EDGE_Y, "dirt"))
    return polygons


def _edge(half: float) -> float:
    """The scalloped strip narrows with the path so the spur keeps a dirt core."""
    return min(EDGE_DEPTH, half * .62)


@lru_cache(maxsize=1)
def _trail_polygons() -> tuple[Polygon, ...]:
    polygons: list[Polygon] = []

    for _name, waypoints, cap_start, cap_end in _REACHES:
        stations = _stations(waypoints)
        for a, b in zip(stations, stations[1:]):
            rows = []
            for centre, tangent, half, _s in (a, b):
                normal = (-tangent[1], tangent[0])
                core = half - _edge(half)
                rows.append([_add(centre, _mul(normal, offset)) for offset in (-half, -core, 0.0, core, half)]
                            + [_add(centre, _mul(normal, offset)) for offset in (-core - LAP, core + LAP)])
            # Edge, core split down the middle, edge. The core takes planar UVs
            # straight from local coordinates, so the dirt grain stays put in
            # the world and never stretches around the outside of a bend; the
            # edges run u along arc length to hold their scallop rhythm.
            for k in range(4):
                quad = (rows[0][k], rows[1][k], rows[1][k + 1], rows[0][k + 1])
                if k in (1, 2):
                    # The core laps a hair over the scallops: no T-junction for the turf to sparkle through.
                    quad = (rows[0][5], rows[1][5], rows[1][2], rows[0][2]) if k == 1 else (rows[0][2], rows[1][2], rows[1][6], rows[0][6])
                    polygons.append((DIRT_MAT, quad, quad, DIRT_Y, "dirt"))
                    continue
                inner_first = k == 3
                v0, v1 = (EDGE_V_DIRT, EDGE_V_TURF) if inner_first else (EDGE_V_TURF, EDGE_V_DIRT)
                polygons.append((
                    EDGE_MAT,
                    quad,
                    ((a[3] / 2, v0), (b[3] / 2, v0), (b[3] / 2, v1), (a[3] / 2, v1)),
                    EDGE_Y,
                    "dirt",
                ))
        if cap_start:
            polygons.extend(_cap_polygons(stations[0], -1.0))
        if cap_end:
            polygons.extend(_cap_polygons(stations[-1], 1.0))

    # Worn turning ground above the steps, where the inside of the bend would otherwise pinch.
    for x0, z0, x1, z1 in ((3.75, 15.3, 4.85, 17.0), (4.85, 15.3, 5.72, 17.0)):
        quad = ((x0, z0), (x0, z1), (x1, z1), (x1, z0))
        polygons.append((DIRT_MAT, quad, quad, DIRT_Y, "dirt"))
    return tuple(polygons)


# ---------------------------------------------------------------------------
# Footprint and permission checks
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _covered_tiles() -> dict[tuple[int, int], set[str]]:
    """Test convex trail faces against tile interiors, excluding mere contact.

    The bounding box handles the tile axes. For each remaining separating
    axis (a polygon edge normal), project the unit square about its centre.
    Even a subpixel sliver over encounter grass must fail the build.
    """
    covered: dict[tuple[int, int], set[str]] = {}
    for _, points, _, _, kind in _trail_polygons():
        xs, zs = zip(*points)
        axes = []
        for a, b in zip(points, points[1:] + points[:1]):
            nx, nz = b[1] - a[1], a[0] - b[0]
            radius = 0.5 * (abs(nx) + abs(nz))
            dots = [nx * x + nz * z for x, z in points]
            axes.append((nx, nz, min(dots) - radius, max(dots) + radius))
        for x in range(math.floor(min(xs)), math.ceil(max(xs))):
            for z in range(math.floor(min(zs)), math.ceil(max(zs))):
                if all(lo + 1e-9 < nx * (x + .5) + nz * (z + .5) < hi - 1e-9
                       for nx, nz, lo, hi in axes):
                    covered.setdefault((x, z), set()).add(kind)
    return covered


def verify_trail(P, neighbours=None) -> None:
    """P is r202_layout.perms(); only plain ground and Alice's trigger column may carry dirt. ``neighbours`` maps the tiles past
    the seams to their raw permissions, so the path can't run under Sandgem's trees either."""
    bad = [f"({x},{z})={P[x, z]}" for x, z in sorted(_covered_tiles()) if (x, z) in P and P[x, z] not in (L.W, L.T)]
    bad += [f"({x},{z}) outside" for x, z in _covered_tiles() if not 0 <= x < 32]
    if neighbours is not None:
        bad += [f"({x},{z})={neighbours.get((x, z))}" for x, z in _covered_tiles() if (x, z) not in P and neighbours.get((x, z), 1)]
    if bad:
        raise AssertionError("Route 202 trail leaves plain ground at " + ", ".join(bad))


def build_trail_tiles(P) -> set[tuple[int, int]]:
    return {t for t in _covered_tiles() if t in P}


# ---------------------------------------------------------------------------
# Laying it down
# ---------------------------------------------------------------------------

def _lerp2(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _clip(points, uvs, value: float, keep_below: bool):
    """Cut a convex polygon at z = value."""
    out, out_uv = [], []
    n = len(points)

    def inside(p):
        return p[1] <= value + 1e-9 if keep_below else p[1] >= value - 1e-9
    for i in range(n):
        a, b, ua, ub = points[i], points[(i + 1) % n], uvs[i], uvs[(i + 1) % n]
        if inside(a):
            out.append(a)
            out_uv.append(ua)
        if inside(a) != inside(b):
            t = (value - a[1]) / (b[1] - a[1])
            out.append(_lerp2(a, b, t))
            out_uv.append(_lerp2(ua, ub, t))
    return out, out_uv


def trail_polygons(z0: float, z1: float):
    """Convex pieces between two latitudes, split wherever the ground changes slope."""
    cuts = [z0, *(c for c in (3.0, 7.0) if z0 < c < z1), z1]
    for mat, pts, uvs, y, _kind in _trail_polygons():
        for lo, hi in zip(cuts, cuts[1:]):
            p, u = _clip(list(pts), list(uvs), hi, True)
            if len(p) >= 3:
                p, u = _clip(p, u, lo, False)
            area = abs(sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(p, p[1:] + p[:1]))) if len(p) >= 3 else 0
            if area > 1e-5:
                yield mat, p, u, y, (lo, hi)


def add_trail(F, z0=0.0, z1=32.0, mats=None) -> int:
    n = 0
    for mat, p, u, y, (lo, hi) in trail_polygons(z0, z1):
        base = (math.floor(min(q[0] for q in u)), math.floor(min(q[1] for q in u)))
        u = [(a - base[0], b - base[1]) for a, b in u]
        v = [(x, L.surface(x, min(max(z, lo + 1e-6), hi - 1e-6)) + y, z) for x, z in p]
        m = (mats or {}).get(mat, mat)
        if len(v) == 4:
            F.poly(m, v, u)
        else:
            for i in range(1, len(v) - 1):
                F.poly(m, [v[0], v[i], v[i + 1]], [u[0], u[i], u[i + 1]])
        n += 1
    return n
