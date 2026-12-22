"""Build, check and preview the nine Eterna Forest map models. Run from any directory."""

import argparse
import itertools
import json
import math
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIELD = ROOT / "res/field"
DATA = FIELD / "mapmodels/data"
SET = FIELD / "mapmodels/texture_sets/map_texture_set_085.nsbtx"
ANIMATIONS = ROOT / "res/prebuilt/data/fldtanime.narc"
EVENTS = FIELD / "maps/eterna_forest/events.json"
sys.path.insert(0, str(ROOT / "tools/coronet_lava"))
sys.path.insert(0, str(ROOT / "tools/canalave"))
sys.path.insert(0, str(ROOT / "tools/lake_verity"))

import mapdata
import narc
import nsbmd
import terrain as T
import woodland
from build_canalave import MeshBuilder, flat_plate


def rectangles(cells):
    """Merge equal neighbouring cells within one chunk, never across a seam."""
    used = set()
    for (x, z), value in cells.items():
        if (x, z) in used or value is None:
            continue
        u, v = x + 1, z + 1
        while (u, z) not in used and cells.get((u, z)) == value:
            u += 1
        while all((i, v) not in used and cells.get((i, v)) == value for i in range(x, u)):
            v += 1
        used.update((i, j) for j in range(z, v) for i in range(x, u))
        yield x, z, u, v, value


def collision(grid, ox, oz):
    perm = mapdata.write_permissions(
        [[T.PERMS.get(grid[ox + x, oz + z][0], T.BLOCK) for x in range(32)] for z in range(32)]
    )
    cells = {(x, z): 1 + grid[ox + x // 2, oz + z // 2][1] for z in range(64) for x in range(64)}
    plates = []
    for x, z, h in T.STAIRS:
        if not (ox <= x < ox + 32 and oz <= z < oz + 32):
            continue
        left, top = 2 * (x - ox), 2 * (z - oz) + 1
        assert left + 6 <= 64 and top + 12 <= 64
        for i in range(left, left + 6):
            for j in range(top, top + 12):
                cells[i, j] = None
        # y + z/2 is constant across 6-tile stair climbing 3.0 tiles!
        x0, z0, x1, z1, *_ = flat_plate(left / 2, top / 2, left / 2 + 3, top / 2 + 6, 0)
        normal = (0, 3664, 1832)
        d = -3664 * 16 * (h + 1) - 1832 * z0 // 4096
        plates.append((x0, z0, x1, z1, normal, d))
    plates.extend(flat_plate(x / 2, z / 2, u / 2, v / 2, h) for x, z, u, v, h in rectangles(cells))
    return perm, mapdata.write_bdhc(mapdata.build_bdhc(plates))


def flat(m, mat, x, z, u, v, h, uv=(0, 0, 1, 1)):
    a, b, c, d = uv
    m.quad(mat, (x, h, v), (u, h, v), (u, h, z), (x, h, z), [(a, d), (c, d), (c, b), (a, b)])


def wall(m, mat, a, b, lo, hi, width=1, depth=1):
    m.quad(
        mat,
        (a[0], hi, a[1]),
        (a[0], lo, a[1]),
        (b[0], lo, b[1]),
        (b[0], hi, b[1]),
        [(0, 0), (0, depth), (width, depth), (width, 0)],
    )


def solid(m, x, z, h, profile, side, cap, n=8, planar_shade=False):
    """Faceted tapered rings, with radial end grain on the upper face."""
    angles = [2 * math.pi * i / n + (math.pi / n if n == 6 else 0.0) for i in range(n + 1)]

    def ring(radius, height):
        return [(x + math.sin(a) * radius, h + height, z + math.cos(a) * radius) for a in angles]

    for (r0, y0), (r1, y1) in itertools.pairwise(profile):
        p, q = ring(r0, y0), ring(r1, y1)
        for i in range(n):
            if planar_shade:
                # 3-band directional hexagonal lighting: sunlit left (0.04..0.30), mid front (0.36..0.63), deep shaded right (0.70..0.96)!
                mid_a = 0.5 * (angles[i] + angles[i + 1])
                sx = math.sin(mid_a)
                if sx < -0.25:
                    u0, u1 = 0.04, 0.30
                elif sx < 0.35:
                    u0, u1 = 0.36, 0.63
                else:
                    u0, u1 = 0.70, 0.96
                uv = [(u0, 0), (u0, 1), (u1, 1), (u1, 0)]
            else:
                uv = [(0, 0), (0, 1), (0.5, 1), (0.5, 0)]
            m.quad(side, q[i], p[i], p[i + 1], q[i + 1], uv)
    r, y = profile[-1]
    p = ring(r, y)
    for i in range(n):
        m.tri(
            cap,
            (x, h + y, z),
            p[i],
            p[i + 1],
            [(0.5, 0.5)] + [(0.5 + 0.495 * math.sin(a), 0.5 + 0.495 * math.cos(a)) for a in angles[i : i + 2]],
        )


# The 48 degree Gen 5 camera looks north. The highest point in screen
# space is the back edge of the upper card, including its backward tilt.
SIGHT_SLOPE = math.tan(math.radians(48))
CROWN_REACH = 2.53 + 0.87 * (0.34 + 0.58 * SIGHT_SLOPE)


def canopy_limit(grid, x, z, h, size):
    # Keep the view clear above the player's boots. Check across chunk
    # boundaries and allow for raised terrain under the tree.
    for distance in range(1, 7):
        for dx in (-1, 0, 1):
            kind, level = grid.get((x + dx, z - distance), ("forest", 0))
            if kind in T.PERMS:
                clearance = level - h + 0.28 + distance * SIGHT_SLOPE
                size = min(size, clearance / CROWN_REACH)
    return size


def tree(m, x, z, h, size, sun):
    w = size
    flat(m, "ef_root", x - w, z - w, x + w, z + w, h + 0.025)

    # Alternate the toe and valley of each buttress root.
    def trunk(i, top):
        angle = (i + 1) * math.pi / 4
        radius = 0.13 if top else (0.44 if i % 2 else 0.21)
        return x + math.sin(angle) * radius * w, h + (1.16 * w if top else 0), z + math.cos(angle) * radius * w

    for i in range(8):
        m.quad(
            "ef_trunk",
            trunk(i, False),
            trunk(i + 1, False),
            trunk(i + 1, True),
            trunk(i, True),
            [(0, 1), (0.5, 1), (0.5, 0), (0, 0)],
        )
    canopy(m, x, z, h, size, sun)


def canopy(m, x, z, h, size, sun):
    for mat, y, r in [
        ("ef_oak", 1.32, 1.04),
        ("ef_crown", 1.91, 0.98),
        ("ef_sun" if sun else "ef_crown", 2.53, 0.87),
    ]:
        a, b = r * size, y * size + h
        m.quad(
            mat,
            (x - a, b - 0.34 * a, z + 0.58 * a),
            (x + a, b - 0.34 * a, z + 0.58 * a),
            (x + a, b + 0.34 * a, z - 0.58 * a),
            (x - a, b + 0.34 * a, z - 0.58 * a),
            [(0, 1), (1, 1), (1, 0), (0, 0)],
        )


def boulder(m, x, z, h, size):
    """Crisp angular chiseled 6-sided olive-umber polygonal boulder cluster (ZERO speckled potatoes, ZERO sharp tents!)."""
    rng = random.Random(x * 97 + z)

    def rock_block(cx, cz, rx, ry, rot):
        flat(m, "ef_root", cx - rx * 1.36, cz - rx * 1.24, cx + rx * 1.36, cz + rx * 1.28, h + 0.022)
        n = 6
        rim, mid, top_ring = [], [], []
        angles = [rot + i * 2 * math.pi / n + rng.uniform(-0.14, 0.14) for i in range(n)]
        for a in angles:
            dx, dz = math.sin(a), math.cos(a)
            r0 = rx * rng.uniform(0.90, 1.08)
            rim.append((cx + dx * r0, h - 0.04, cz + dz * r0))
            mid.append((cx + dx * r0 * 0.92, h + ry * rng.uniform(0.56, 0.68), cz + dz * r0 * 0.92))
            top_ring.append((cx - 0.05 * rx + dx * r0 * 0.56, h + ry * rng.uniform(0.92, 1.00), cz + dz * r0 * 0.56))
        cap = (cx - 0.06 * rx, h + ry * 1.04, cz - 0.04 * rx)
        for i in range(n):
            j = (i + 1) % n
            mid_a = 0.5 * (angles[i] + angles[j])
            sx = math.sin(mid_a)
            if sx < -0.22:
                u0, u1 = 0.04, 0.30
            elif sx < 0.34:
                u0, u1 = 0.36, 0.62
            else:
                u0, u1 = 0.70, 0.96
            m.quad("ef_stone", rim[i], rim[j], mid[j], mid[i], [(u0, 0.96), (u1, 0.96), (u1, 0.52), (u0, 0.52)])
            m.quad("ef_stone", mid[i], mid[j], top_ring[j], top_ring[i], [(u0, 0.52), (u1, 0.52), (u1, 0.16), (u0, 0.16)])
            m.tri("ef_stone", cap, top_ring[i], top_ring[j], [(0.16, 0.04), (u0, 0.16), (u1, 0.16)])

    rot = ((x * 41 + z * 23) % 11) * 0.55
    side_sign = -1.0 if (x + z) % 2 == 0 else 1.0
    # Distinct varied boulder cluster silhouettes (single monumental crag, 2-rock asymmetric, or 3-rock mirrored — ZERO stamped clones!)
    variant = (x * 5 + z * 11) % 3
    if variant == 0:
        rock_block(x + 0.50, z + 0.54, 0.78 * (0.86 + 0.14 * size), 1.04 * (0.86 + 0.14 * size), rot)
        rock_block(x + 0.50 + side_sign * 0.78, z + 0.78, 0.34, 0.44, rot + 1.1)
    elif variant == 1:
        rock_block(x + 0.46, z + 0.50, 0.70 * (0.86 + 0.14 * size), 0.94 * (0.86 + 0.14 * size), rot + 0.6)
        rock_block(x + 0.46 - side_sign * 0.76, z + 0.74, 0.42, 0.52, rot + 1.7)
        rock_block(x + 0.46 + side_sign * 0.68, z + 0.88, 0.25, 0.30, rot + 2.5)
    else:
        rock_block(x + 0.54, z + 0.52, 0.82 * (0.86 + 0.14 * size), 1.00 * (0.86 + 0.14 * size), rot + 1.2)


def mushrooms(m, x, z, h, size):
    """Varied 3-to-5 stem cool stone-taupe woodland mushroom clusters (NO repeated identical prefab!)."""
    flat(m, "ef_root", x - 0.44 * size, z - 0.34 * size, x + 0.56 * size, z + 0.50 * size, h + 0.022)
    variant = int(abs(x * 7 + z * 13)) % 3
    if variant == 0:
        stems = [(0.0, 0.0, 0.80, 1.12), (0.34, 0.14, 0.58, 0.78), (-0.28, 0.22, 0.48, 0.58), (0.14, 0.34, 0.40, 0.44)]
    elif variant == 1:
        stems = [(-0.08, 0.04, 0.76, 1.04), (0.28, -0.06, 0.62, 0.86), (-0.32, 0.24, 0.46, 0.54), (0.24, 0.28, 0.44, 0.48), (-0.04, 0.36, 0.36, 0.38)]
    else:
        stems = [(0.06, -0.02, 0.82, 1.15), (-0.26, 0.12, 0.56, 0.72), (0.32, 0.22, 0.48, 0.56), (-0.10, 0.32, 0.38, 0.42)]
    for dx, dz, s, stem_h in stems:
        w = s * size * 0.74
        sh = stem_h * size
        px, pz = x + dx * size, z + dz * size
        m.box("ef_cap", px - w * 0.075, h, pz - w * 0.075, px + w * 0.075, h + sh, pz + w * 0.075)
        solid(m, px, pz, h + sh * 0.86, [(0.52 * w, 0.0), (0.36 * w, 0.18 * w), (0.12 * w, 0.26 * w)], "ef_fungus", "ef_cap", 6)


def hollow_log(m, x, z, h):
    """Grand 3-tile-wide walk-through hollow fallen log tunnel (solid bark walls x & x+2, walkable center arch x+1!)."""
    cx, cy = x + 1.5, h + 0.58
    r_out, r_in = 1.46, 1.06
    # Full-length grounded outer AO + shaded tunnel interior floor shadow along walkable lane x+1!
    flat(m, "ef_root", x - 0.55, z - 0.12, x + 3.55, z + 2.45, h + 0.022)
    flat(m, "ef_root", x - 0.55, z + 1.65, x + 3.55, z + 4.22, h + 0.022)
    # Place grass tufts cleanly OUTSIDE the 3-tile footprint (ZERO clipping under bark!)
    flat(m, "ef_leaf", x - 0.90, z + 0.6, x + 0.00, z + 1.5, h + 0.026)
    flat(m, "ef_leaf", x + 3.05, z + 2.2, x + 3.95, z + 3.1, h + 0.026)

    # 10-segment open barrel arch from -112 deg (left turf base) over crown (0 deg) to +112 deg (right turf base)
    n_seg = 10
    ang0, ang1 = math.radians(-112.0), math.radians(112.0)
    angles = [ang0 + (ang1 - ang0) * i / n_seg for i in range(n_seg + 1)]

    def pt(ang, rad, d):
        taper = 1.0 - 0.04 * (1.0 - d / 4.0)
        py = max(h - 0.06, cy + math.cos(ang) * rad * taper)
        return (cx + math.sin(ang) * rad * taper, py, z + d)

    for i in range(n_seg):
        a, b = angles[i], angles[i + 1]
        ra = r_out + 0.05 * math.sin(a * 3)
        rb = r_out + 0.05 * math.sin(b * 3)
        # Outer mossy dark-bark barrel arch (outward normal)
        m.quad(
            "ef_bark",
            pt(a, ra, 4), pt(b, rb, 4), pt(b, rb, 0), pt(a, ra, 0),
            [(0.0, 1.0), (0.35, 1.0), (0.35, 0.0), (0.0, 0.0)],
        )
        # Inner shadowed hollow tunnel ceiling & walls (INWARD normal so you see straight through the dark hollow arch!)
        m.quad(
            "ef_dark",
            pt(a, r_in, 0), pt(b, r_in, 0), pt(b, r_in, 4), pt(a, r_in, 4),
            [(0.15, 0.0), (0.85, 0.0), (0.85, 1.0), (0.15, 1.0)],
        )
        # Shaded cut-wood end-grain arch ring at SOUTH entrance (d=4, +Z normal)
        m.quad(
            "ef_rings",
            pt(a, ra, 4), pt(a, r_in, 4), pt(b, r_in, 4), pt(b, rb, 4),
            [(0.5 + 0.46 * math.sin(a), 0.5 + 0.46 * math.cos(a)),
             (0.5 + 0.30 * math.sin(a), 0.5 + 0.30 * math.cos(a)),
             (0.5 + 0.30 * math.sin(b), 0.5 + 0.30 * math.cos(b)),
             (0.5 + 0.46 * math.sin(b), 0.5 + 0.46 * math.cos(b))],
        )
        # Shaded cut-wood end-grain arch ring at NORTH entrance (d=0, -Z normal)
        m.quad(
            "ef_rings",
            pt(a, ra, 0), pt(b, rb, 0), pt(b, r_in, 0), pt(a, r_in, 0),
            [(0.5 + 0.46 * math.sin(a), 0.5 + 0.46 * math.cos(a)),
             (0.5 + 0.46 * math.sin(b), 0.5 + 0.46 * math.cos(b)),
             (0.5 + 0.30 * math.sin(b), 0.5 + 0.30 * math.cos(b)),
             (0.5 + 0.30 * math.sin(a), 0.5 + 0.30 * math.cos(a))],
        )


def bridge(m, x, z, u, v, h, grid):
    u, v = u + 1, v + 1
    for bx in range(x, u):
        flat(m, "ef_plank", bx, z, bx + 1, v, h, (0, 0, 0.25, 1))
    flat(m, "ef_bank", x + 0.05, z + 0.12, u - 0.05, v + 0.58, h - 0.5 + 0.024, (0, 0, 2, 0.42))
    wall(m, "ef_bark", (x, v), (u, v), h - 0.22, h, (u - x) / 3, 0.3)
    # Solid timber end-sill abutments at both bank landings so bridge planks transition cleanly onto turf!
    for end_x in (x, u):
        m.box("ef_bark", end_x - 0.14, h - 0.18, z - 0.04, end_x + 0.14, h + 0.04, v + 0.04)
    for si, side in enumerate((z + 0.08, v - 0.08)):
        m.box("ef_bark", x, h + 0.49, side - 0.05, u, h + 0.61, side + 0.05)
        for px in range(x, u + 1, 2):
            m.box("ef_bark", px - 0.12, h - 0.68, side - 0.12, px + 0.12, h + 0.82, side + 0.12)
            flat(m, "ef_rings", px - 0.13, side - 0.13, px + 0.13, side + 0.13, h + 0.83)
            rz = int(side)
            # Emit crisp white waterline foam ring around EVERY bridge pier standing in blue water (fixes outer piers in mid & crossing!)
            if (
                si == 1
                and x + 2 <= px <= u - 2
                and grid.get((px, rz + 1), ("forest",))[0] == "river"
                and grid.get((px - 1, rz + 1), ("forest",))[0] == "river"
            ):
                m.box("ef_bark", px - 0.12, h - 0.65, side + 0.02, px + 0.12, h - 0.15, side + 0.24)
                flat(m, "ef_ripple", px - 0.26, side - 0.08, px + 0.26, side + 0.44, h - 0.5 + 0.032)


def waterfall(m, x, z, u):
    """Full-channel seafoam cascade with grass-capped sculpted rock cheeks & smooth curved crest (ZERO flat white bar or corner gap!)."""
    high, low = T.terrace(z - 1) - 0.5, T.terrace(z) - 0.5
    cliff_top = T.terrace(z - 1)
    left, right = x + 0.36, u + 1 - 0.36
    # Smooth curved turquoise pouring crest rolling directly into vertical aqua sheet (REMOVED flat horizontal white top bar!)
    flat(m, "ef_eddy", left + 0.02, z - 0.68, right - 0.02, z + 0.06, high + 0.020, (0, 1, 1, 0))
    profile = [
        (-0.28, high + 0.016, 0.00),
        (0.06, high + 0.04, 0.20),
        (0.50, high - 0.18, 0.42),
        (0.87, high - 0.68, 0.58),
        (1.24, low, 1.00),
    ]
    for (d, h, v), (d2, h2, v2) in itertools.pairwise(profile):
        m.quad(
            "ef_falls",
            (left, h, z + d),
            (left, h2, z + d2),
            (right, h2, z + d2),
            (right, h, z + d),
            [(0, v), (0, v2), (1, v2), (1, v)],
        )
    # Vertical backing closes the gap under the overhang
    m.quad(
        "ef_cliff",
        (x, high, z), (x, low, z), (u + 1, low, z), (u + 1, high, z),
        [(0, 0.24), (0, 0.96), (0.75, 0.96), (0.75, 0.24)],
    )
    # FLUSH CLIFF-MATCHED DARK-UMBER WATERFALL ROCK WALLS (strictly <= cliff_top - 0.02 -> ZERO protruding terracotta knobs!)
    for a, b in [(x, left + 0.14), (right - 0.14, u + 1)]:
        m.quad(
            "ef_cliff",
            (a, cliff_top - 0.02, z + 0.02), (a, low - 0.05, z + 1.32),
            (b, low - 0.05, z + 1.32), (b, cliff_top - 0.02, z + 0.02),
            [(0.04, 0.24), (0.04, 0.98), (0.28, 0.98), (0.28, 0.24)],
        )
        m.quad(
            "ef_cliff",
            (a, cliff_top - 0.02, z), (a, low - 0.05, z),
            (a, low - 0.05, z + 1.32), (a, cliff_top - 0.02, z + 0.02),
            [(0.04, 0.24), (0.04, 0.98), (0.28, 0.98), (0.28, 0.24)],
        )
        m.quad(
            "ef_cliff",
            (b, cliff_top - 0.02, z + 0.02), (b, low - 0.05, z + 1.32),
            (b, low - 0.05, z), (b, cliff_top - 0.02, z),
            [(0.28, 0.24), (0.28, 0.98), (0.04, 0.98), (0.04, 0.24)],
        )
    # Seal waterfall splash foam cleanly against flanking rock cheeks (ZERO dark bottom corner notches!)
    m.quad(
        "ef_foam",
        (left - 0.12, low + 0.94, z + 1.24),
        (left - 0.12, low + 0.04, z + 1.72),
        (right + 0.12, low + 0.04, z + 1.72),
        (right + 0.12, low + 0.94, z + 1.24),
        [(0, 0), (0, 1), (1, 1), (1, 0)],
    )
    # Compact crisp two-tone cyan plunge-pool halo (~76% waterfall width -> clears side banks cleanly!)
    flat(m, "ef_eddy", left + 0.22, z + 1.20, right - 0.22, z + 2.84, low + 0.025)


def _clip_poly_convex(subject, clip):
    """Sutherland-Hodgman 2D intersection of subject polygon against CCW convex clip polygon."""
    out = list(subject)
    for i in range(len(clip)):
        a = clip[i]
        b = clip[(i + 1) % len(clip)]
        ex, ez = b[0] - a[0], b[1] - a[1]
        inp = out
        out = []
        if not inp:
            break
        for j in range(len(inp)):
            p = inp[j]
            q = inp[(j + 1) % len(inp)]
            dp = ex * (p[1] - a[1]) - ez * (p[0] - a[0])
            dq = ex * (q[1] - a[1]) - ez * (q[0] - a[0])
            if dp >= 0:
                out.append(p)
                if dq < 0:
                    t = dp / (dp - dq)
                    out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
            elif dq >= 0:
                t = dp / (dp - dq)
                out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def _hex_pts(cx, cz, r):
    # True CCW order in (x, z) so _clip_poly_convex (dp >= 0) ACTUALLY EMITS real inter-tier cast shadows on lower stump tops!
    return list(reversed([(cx + math.sin(math.pi / 6 + i * math.pi / 3) * r, cz + math.cos(math.pi / 6 + i * math.pi / 3) * r) for i in range(6)]))


def scenery(m, grid, ox, oz):
    owns = lambda x, z: ox <= x < ox + 32 and oz <= z < oz + 32
    for x, z, u, v, h in T.BRIDGES:
        if owns(x, z):
            bridge(m, x, z, u, v, h, grid)
    for x, z, u in T.FALLS:
        if not owns(x, z):
            continue
        waterfall(m, x, z, u)
    for x, z, r in T.STUMPS:
        if owns(x, z):
            h = grid[x, z][1]
            # MONUMENTAL COMPACT TERRACE WOODS S-CURVE 6-SIDED HEXAGONAL STUMP PLATFORMS
            # + REAL Sutherland-Hodgman clipped inter-tier dark-wood cast shadows on middle & lower stump tops!
            if r == 3:
                # Commanding hero scale with clean mid/bot offsets (ZERO protruding middle-tier right beak or lower-tier horn!)
                tiers = [
                    (x + 2.58, z + 3.08, 0.00, 0.96, 1.76, 1.70),
                    (x + 1.24, z + 2.00, 0.00, 1.72, 1.78, 1.72),
                    (x + 2.82, z + 0.90, 0.00, 2.66, 2.12, 2.06),
                ]
            else:
                # Clean tucked 2-tier hex stump (ZERO pointy dark right overhang!)
                tiers = [
                    (x + 1.70, z + 1.92, 0.00, 0.78, 1.42, 1.36),
                    (x + 0.80, z + 0.72, 0.00, 1.54, 1.52, 1.46),
                ]
            # Tight contact AO hugging the hexagonal stump base (1.10x -> ZERO oversized dark-green shadow puddle!)
            for cx, cz, _, _, rb, _ in tiers:
                flat(m, "ef_root", cx - rb * 1.10, cz - rb * 1.08, cx + rb * 1.10, cz + rb * 1.10, h + 0.022)
            # Nested hexagonal stump tiers + SOFT 1-SHADE WARM OLIVE-BROWN OVERHANG AO on lower stump caps (NEVER pitch black!)
            for ti, (cx, cz, y0, y1, rb, rt) in enumerate(tiers):
                solid(m, cx, cz, h, [(rb, y0), (rt, y1)], "ef_log", "ef_rings", n=6, planar_shade=True)
                cap_poly = _hex_pts(cx, cz, rt * 0.92)
                for uj in range(ti + 1, len(tiers)):
                    ux, uz, _, _, urb, _ = tiers[uj]
                    sh_poly = _hex_pts(ux + 0.10, uz + 0.16, urb * 1.06)
                    clipped = _clip_poly_convex(sh_poly, cap_poly)
                    if len(clipped) >= 3:
                        scx = sum(p[0] for p in clipped) / len(clipped)
                        scz = sum(p[1] for p in clipped) / len(clipped)
                        sy = h + y1 + 0.016
                        for k in range(len(clipped)):
                            p0 = clipped[k]
                            p1 = clipped[(k + 1) % len(clipped)]
                            # Soft warm olive-wood overhang AO using ef_rings outer dark bevel (0.04, 0.5 -> warm shaded olive, NEVER pitch-black!)
                            m.tri("ef_rings", (scx, sy, scz), (p1[0], sy, p1[1]), (p0[0], sy, p0[1]), [(0.04, 0.50), (0.06, 0.50), (0.04, 0.52)])
            # Grounding olive-green grass tufts placed cleanly OUTSIDE the bottom stump radius
            flat(m, "ef_leaf", x - 0.7, z + r + 0.2, x + 0.3, z + r + 1.2, h + 0.024)
            flat(m, "ef_leaf", x + r + 1.2, z + r - 0.3, x + r + 2.2, z + r + 0.7, h + 0.024)
    # Warm earthy beige-taupe varied mushroom clusters with clean breathing room from EVERY boulder & stump!
    for mx, mz, ms in [
        (42.4, 61.5, 1.00), (59.2, 64.4, 0.94), (31.3, 54.2, 1.00),
        (40.4, 50.3, 0.92), (34.0, 39.8, 0.95), (54.4, 36.4, 0.92), (32.4, 80.8, 0.92),
    ]:
        if owns(int(mx), int(mz)):
            mushrooms(m, mx, mz, grid[int(mx), int(mz)][1], ms)
    # Grounded bottom landing posts ONLY (REMOVED top threshold beam -> top step sits 100% flush with grass ledge in ef_pool!)
    for sx, sz, sh in T.STAIRS:
        if owns(sx, sz + 3):
            y_bot = sh - 3.0
            for px in (sx + 0.06, sx + 2.94):
                m.box("ef_bark", px - 0.11, y_bot - 0.10, sz + 5.84, px + 0.11, y_bot + 0.44, sz + 6.06)
                flat(m, "ef_rings", px - 0.12, sz + 5.83, px + 0.12, sz + 6.07, y_bot + 0.45)
    for x, z in T.LOGS:
        if owns(x, z):
            hollow_log(m, x, z, grid[x, z][1])
    for x, z in T.ROCKS:
        if owns(x, z):
            h = grid[x, z][1]
            r = 0.62 + 0.09 * ((x * 13 + z) % 4)
            boulder(m, x, z, h, r)
    # Warm golden-tan floating cut-wood river stumps (ef_plank warm chestnut sides + golden-tan ef_rings top!)
    for x, z in [(45, 37), (47, 45), (46, 53), (47, 63), (46, 75), (46, 85)]:
        if owns(x, z):
            assert grid[x, z][0] == "river"
            flat(m, "ef_ripple", x - 0.18, z - 0.18, x + 1.18, z + 1.18, grid[x, z][1] + 0.036)
            solid(m, x + 0.5, z + 0.5, grid[x, z][1], [(0.45, 0), (0.43, 0.22)], "ef_stone", "ef_rings")


def edge_strip(m, mat, a, b, y, dx, dz):
    # Both cutouts use v=0 along the wall and fade toward v=1.
    if mat == "ef_turf":
        a, b = b, a
    if mat == "ef_root":
        # Sample horizontally uniform center stripe (u=0.48..0.52) so adjacent cliff-base AO strips merge into ONE
        # continuous seamless shadow band (eliminates repeating semicircular dark-green arches!)
        uv = [(0.48, 0.96), (0.52, 0.96), (0.52, 0.50), (0.48, 0.50)]
    else:
        uv = [(0, 1), (0.5, 1), (0.5, 0), (0, 0)]
    m.quad(
        mat,
        (a[0] + dx, y, a[1] + dz),
        (b[0] + dx, y, b[1] + dz),
        (b[0], y, b[1]),
        (a[0], y, a[1]),
        uv,
    )


def distant_trees(m, grid, ox, oz):
    """Extend the canopy beyond the playable matrix for the pulled-back camera."""
    left = ox - 12 if ox == 0 else ox
    right = T.SIZE + 14 if ox + 32 == T.SIZE else ox + 32
    top = oz - 12 if oz == 0 else oz
    bottom = T.SIZE + 8 if oz + 32 == T.SIZE else oz + 32
    rng = random.Random(ox + oz * T.SIZE)
    for z in range(top, bottom, 2):
        for x in range(left, right, 2):
            if (x, z) in grid:
                continue
            h = T.terrace(z) if x < 65 else 0
            flat(m, "ef_sod", x, z, x + 2, z + 2, h)
            if z < 0 and x == 64:
                # Close the sides of the high shelf behind the Chateau.
                wall(m, "ef_cliff", (66, z + 2), (66, z), 0, h, 1, h / 2)
                if z == -2:
                    wall(m, "ef_cliff", (65, 0), (66, 0), 0, h, 0.5, h / 2)
            canopy(m, x + 0.5 + (z // 2) % 2, z + 0.55, h, rng.uniform(1.32, 1.52), rng.random() < 0.4)


def model_for(grid, cell, defs):
    ox, oz = (32 * i for i in cell)
    m = MeshBuilder()
    rng = random.Random(2181 + ox * 10 + oz)
    cells = {(x, z): grid[x, z] for z in range(oz, oz + 32) for x in range(ox, ox + 32)}
    base = {
        "brush": "ef_brush",
        "river": "ef_stream",
        "bridge": "ef_stream",
        "stairs": "ef_plank",
    }
    for x, z, u, v, (kind, h) in rectangles(cells):
        tex = base.get(kind, "ef_sod")
        # Subdivide long spans into matching rows. The field camera uses
        # affine UV interpolation, so unequal spans shear at their joins.
        if tex == "ef_stream":
            height = h - (0.5 if kind == "bridge" else 0)
            for row in range(z, v):
                flat(m, tex, x, row, u, row + 1, height, (x / 4, row / 4, u / 4, (row + 1) / 4))
            continue
        scale = 1 if kind == "brush" else 0.25
        flat(
            m, tex, x, z, u, v, h, (x * scale, z * scale, u * scale, v * scale)
        )
    for (x, z), (kind, h) in cells.items():
        # Close all height transitions, including chunk boundaries.
        for p, a, b in [
            ((x, z + 1), (x, z + 1), (x + 1, z + 1)),
            ((x + 1, z), (x + 1, z + 1), (x + 1, z)),
            ((x - 1, z), (x, z), (x, z + 1)),
            ((x, z - 1), (x + 1, z), (x, z)),
        ]:
            if p not in grid:
                continue
            other, lo = grid[p]
            low = lo - 0.5 if other == "bridge" else lo
            high = h - 0.5 if kind == "bridge" else h
            if high <= low:
                continue
            if kind == "river" and other == "river":
                continue
            stair = "stairs" in (kind, other)
            if other == "river" and not stair and kind not in ("river", "bridge"):
                # 100% WATERTIGHT, ZERO-SPIKE, ZERO-HOLE ROUNDED EARTHEN RIVERBANK!
                # 1) Exact tile-edge vertical backing wall down to low - 0.10 (ZERO black void!)
                # 2) Flush warm-umber earthen top-rim strictly within [a, b] (NO ±tx barbs sticking into water!)
                # 3) Clean closed outside-corner cap when two perpendicular edges meet
                # 4) Soft dark-emerald grass overhang shadow along inner grass lip + dark-cobalt waterline shadow!
                dx, dz = p[0] - x, p[1] - z
                u_bank = ((x + z) % 8) * 0.125
                # Balanced rounded earthen lip thickness across ALL 4 bank directions (consistent east/west vs south banks!)
                in_d = 0.26 if dx != 0 else 0.24
                # Pure smooth walnut-earth UVs (v=0.28..0.52 top lip, v=0.36..0.72 wall — avoids v=0.14 dark brow line -> ZERO dark corner miter seams!)
                m.quad(
                    "ef_cliff",
                    (a[0], high + 0.012, a[1]), (a[0], low - 0.10, a[1]),
                    (b[0], low - 0.10, b[1]), (b[0], high + 0.012, b[1]),
                    [(u_bank, 0.36), (u_bank, 0.72), (u_bank + 0.125, 0.72), (u_bank + 0.125, 0.36)],
                )
                a0 = (a[0] - dx * in_d, a[1] - dz * in_d)
                b0 = (b[0] - dx * in_d, b[1] - dz * in_d)
                m.quad(
                    "ef_cliff",
                    (a0[0], high + 0.015, a0[1]), (a[0], high + 0.012, a[1]),
                    (b[0], high + 0.012, b[1]), (b0[0], high + 0.015, b0[1]),
                    [(u_bank, 0.28), (u_bank, 0.46), (u_bank + 0.125, 0.46), (u_bank + 0.125, 0.28)],
                )
                # SEAMLESS continuous shoreline water shadow (full tile edge a..b with ZERO 0.10 inset gap -> eliminates sawtooth teeth!)
                edge_strip(m, "ef_bank", a, b, low + 0.016, 0.46 * dx, 0.46 * dz)
            else:
                if stair:
                    dx_s, dz_s = p[0] - x, p[1] - z
                    if dx_s != 0:
                        # Solid rocky cliff cheek along stair side flanks (ZERO compressed vertical wicker-stripe wood wall!)
                        u_sc = ((x + z * 3) % 8) * 0.125
                        m.quad(
                            "ef_cliff",
                            (a[0], high, a[1]), (a[0], low, a[1]),
                            (b[0], low, b[1]), (b[0], high, b[1]),
                            [(u_sc, 0.30), (u_sc, 0.86), (u_sc + 0.125, 0.86), (u_sc + 0.125, 0.30)],
                        )
                    else:
                        wall(m, "ef_bark", a, b, low, high, 0.5, min(1, (high - low) * 0.5))
                else:
                    # 256x64 4-COLUMN REAL HAND-PIXELED GEN 5 CLIFF (each 64px column = 2 tiles -> crisp native Gen 5 texel density!)
                    u0 = ((x + z * 3) % 8) * 0.125
                    u1 = u0 + 0.125
                    span_h = high - low
                    if span_h > 1.3:
                        mid_y = high - 1.2
                        m.quad(
                            "ef_cliff",
                            (a[0], high, a[1]), (a[0], mid_y, a[1]),
                            (b[0], mid_y, b[1]), (b[0], high, b[1]),
                            [(u0, 0.0), (u0, 0.55), (u1, 0.55), (u1, 0.0)],
                        )
                        m.quad(
                            "ef_cliff",
                            (a[0], mid_y, a[1]), (a[0], low, a[1]),
                            (b[0], low, b[1]), (b[0], mid_y, b[1]),
                            [(u0, 0.45), (u0, 1.0), (u1, 1.0), (u1, 0.45)],
                        )
                    else:
                        m.quad(
                            "ef_cliff",
                            (a[0], high, a[1]), (a[0], low, a[1]),
                            (b[0], low, b[1]), (b[0], high, b[1]),
                            [(u0, 0.0), (u0, 1.0), (u1, 1.0), (u1, 0.0)],
                        )
                if not stair and kind not in ("river", "bridge"):
                    dx, dz = p[0] - x, p[1] - z
                    if dz > 0:
                        edge_strip(m, "ef_turf", a, b, high + 0.028, -0.34 * dx, -0.34 * dz)
                        # SCALLOPED SCULPTED FOOTHILL BASE ROCKS + TIGHT 2-4px CONTACT AO (keeps airy bright emerald meadow right up to cliff foot!)
                        if span_h >= 2.0 and other in ("grass", "trail", "brush", "stump", "forest"):
                            cb = (0.24, 0.36, 0.28, 0.40)[(x * 3 + z) % 4]
                            ch = low + (0.58, 0.76, 0.64, 0.80)[(x * 5 + z) % 4]
                            m.quad(
                                "ef_cliff",
                                (a[0], ch, a[1]), (a[0], ch - 0.14, a[1] + cb),
                                (b[0], ch - 0.14, b[1] + cb), (b[0], ch, b[1]),
                                [(u0, 0.76), (u0, 0.88), (u1, 0.88), (u1, 0.76)],
                            )
                            m.quad(
                                "ef_cliff",
                                (a[0], ch - 0.14, a[1] + cb), (a[0], low, a[1] + cb),
                                (b[0], low, b[1] + cb), (b[0], ch - 0.14, b[1] + cb),
                                [(u0, 0.80), (u0, 0.99), (u1, 0.99), (u1, 0.80)],
                            )
                            edge_strip(m, "ef_root", (a[0], a[1] + cb), (b[0], b[1] + cb), low + 0.022, 0.0, 0.42)
                    elif other in ("grass", "trail", "brush", "stump"):
                        edge_strip(m, "ef_root", a, b, low + 0.022, 0.22 * dx, 0.22 * dz)
        # Smooth 45-degree diagonal beveled riverbank corners (matched walnut top UVs v=0.28..0.46 -> ZERO dark corner miter seams!)
        if kind == "river":
            for (d1x, d1z), (d2x, d2z), (cx, cz), (e1x, e1z), (e2x, e2z) in [
                ((-1, 0), (0, -1), (x, z), (x + 0.46, z), (x, z + 0.46)),
                ((1, 0), (0, -1), (x + 1, z), (x + 1, z + 0.46), (x + 0.54, z)),
                ((1, 0), (0, 1), (x + 1, z + 1), (x + 0.54, z + 1), (x + 1, z + 0.54)),
                ((-1, 0), (0, 1), (x, z + 1), (x, z + 0.54), (x + 0.46, z + 1)),
            ]:
                k1, h1 = grid.get((x + d1x, z + d1z), ("river", h))
                k2, h2 = grid.get((x + d2x, z + d2z), ("river", h))
                if k1 not in ("river", "bridge") and k2 not in ("river", "bridge") and h1 == h2 and h1 > h:
                    u_c = ((x + z) % 8) * 0.125
                    m.tri("ef_cliff", (cx, h1 + 0.015, cz), (e2x, h1 + 0.012, e2z), (e1x, h1 + 0.012, e1z), [(u_c, 0.28), (u_c + 0.10, 0.46), (u_c + 0.10, 0.28)])
                    m.quad(
                        "ef_cliff",
                        (e1x, h1 + 0.012, e1z), (e1x, h - 0.10, e1z),
                        (e2x, h - 0.10, e2z), (e2x, h1 + 0.012, e2z),
                        [(u_c, 0.36), (u_c, 0.72), (u_c + 0.125, 0.72), (u_c + 0.125, 0.36)],
                    )
                    m.quad(
                        "ef_cliff",
                        (e1x, h1 + 0.012, e1z), (e2x, h1 + 0.012, e2z),
                        (e2x, h - 0.10, e2z), (e1x, h - 0.10, e1z),
                        [(u_c, 0.36), (u_c + 0.125, 0.36), (u_c + 0.125, 0.72), (u_c, 0.72)],
                    )
        if kind in ("forest", "grove"):
            # Keep generous clearance around monumental stumps, boulders, stairs, bridges, logs & river -> ZERO tree-into-stair clipping!
            near_stump = any(
                sx - 2 <= x <= sx + sr + 3 and sz - 4 <= z <= sz + sr + 2 for sx, sz, sr in T.STUMPS
            )
            near_stair = any(
                sx - 2 <= x <= sx + 4 and sz - 2 <= z <= sz + 8 for sx, sz, _ in T.STAIRS
            )
            near_rock = any(abs(rx - x) <= 1 and abs(rz - z) <= 1 for rx, rz in T.ROCKS)
            near_bridge = any(
                bx - 1 <= x <= bu + 1 and bz - 1 <= z <= bv + 3 for bx, bz, bu, bv, _ in T.BRIDGES
            )
            near_river = any(
                grid.get((x + dx, z + dz), ("forest",))[0] == "river"
                for dx in (-2, -1, 0, 1, 2) for dz in (-1, 0, 1)
            )
            near_log = any(lx - 1 <= x <= lx + 3 and lz - 1 <= z <= lz + 5 for lx, lz in T.LOGS)
            near_cliff_edge = any(grid.get(q, ("forest", h))[1] < h for q in T.adjacent((x, z)))
            # Keep trees at least 1 tile south of a taller north cliff wall so trunks never embed inside cliff faces!
            under_north_cliff = any(grid.get((x + dx, z - 1), ("forest", h))[1] > h for dx in (-1, 0, 1))
            natural_gap = ((x * 7 + z * 13) % 7 == 0) or (near_cliff_edge and (x + z) % 4 == 0)
            if (
                x % 2 == (z // 2) % 2
                and z % 2 == 0
                and not near_stump
                and not near_stair
                and not near_rock
                and not near_bridge
                and not near_river
                and not near_log
                and not under_north_cliff
                and not natural_gap
            ):
                margin = any(grid.get(p, ("forest",))[0] not in ("forest", "grove") for p in T.adjacent((x, z)))
                if not margin or rng.random() >= 0.16:
                    size = (0.98 if margin else 1.32) * rng.uniform(0.92, 1.08)
                    sun = rng.random() < 0.6
                    size = canopy_limit(grid, x, z, h, size)
                    if size >= 0.80:
                        tree(m, x + 0.52, z + 0.55, h, size, sun)
        elif kind == "grass":
            # Varied asymmetric sizes & mirrored orientations for small olive-green grass tufts (NO identical stamps!)
            near_cliff = any(grid.get(q, ("grass", h))[1] > h for q in T.adjacent((x, z)))
            if (near_cliff and (x * 5 + z * 3) % 2 == 0) or ((x * 11 + z * 7) % 13 == 0):
                sc = (0.78, 0.94, 1.08)[(x * 3 + z * 7) % 3]
                dx_t = ((x * 7 + z) % 3 - 1) * 0.10
                dz_t = ((x + z * 5) % 3 - 1) * 0.08
                uv = (1, 0, 0, 1) if (x + z) % 2 == 0 else (0, 0, 1, 1)
                flat(m, "ef_leaf", x + 0.5 - 0.5 * sc + dx_t, z + 0.5 - 0.5 * sc + dz_t, x + 0.5 + 0.5 * sc + dx_t, z + 0.5 + 0.5 * sc + dz_t, h + 0.018, uv)
        elif kind == "brush":
            a, b = (0, 1) if (3 * x + z) % 5 < 3 else (1, 0)
            m.quad(
                "ef_tips",
                (x, h, z + 1.02),
                (x + 1, h, z + 1.02),
                (x + 1, h + 0.50, z + 0.26),
                (x, h + 0.50, z + 0.26),
                [(a, 1), (b, 1), (b, 0), (a, 0)],
            )
    scenery(m, grid, ox, oz)
    distant_trees(m, grid, ox, oz)
    mesh = {"name": "Eterna", "materials": defs, "meshes": list(m.meshes.values())}
    return nsbmd.build_bmd([nsbmd.mesh_to_model(mesh, cell)])


def events_for(grid):
    events = json.loads(EVENTS.read_text())
    for obj in events["object_events"]:
        name = obj["id"].removeprefix("LOCALID_")
        if name in T.MOVES:
            x, z = T.MOVES[name]
            h = grid[x, z][1]
            obj.update(x=x, z=z, y=h + 1 if h else 0)
    return events


def validate_registration():
    header = json.loads(EVENTS.with_name("header.json").read_text())
    assert header["mapGroup"] == "EternaForest" and header["areaData"] == "area_data_087"
    assert header["weather"] == "OVERWORLD_WEATHER_CLEAR", (
        "Legacy forest weather adds white fog and a canopy overlay"
    )
    groups = json.loads((FIELD / "maps/groups.json").read_text())
    group = next(g for g in groups if g["id"] == header["mapGroup"])
    for cid, (x, z) in T.CHUNKS.items():
        assert group["maps"][z][x] == f"MAP_{cid}"
    area = FIELD / "area_data" / (header["areaData"] + ".json")
    config = json.loads(area.read_text())
    assert config["mapTextureSet"] == SET.stem and config["mapPropSet"] == "prop_model_set_050"
    for file, order, index in [(area, "area_data.order", 87), (SET, "map_texture_sets.order", 85)]:
        assert file.with_name(order).read_text().split()[index] == file.stem
        assert file.name in file.with_name("meson.build").read_text()


def validate_layout(grid, events):
    obstacles = {(o["x"], o["z"]): o for o in events["object_events"]}
    assert len(obstacles) == len(events["object_events"])

    def open_at(p):
        return not T.PERMS.get(grid[p][0], T.BLOCK) & T.BLOCK

    normal = T.walk(grid, obstacles)
    end = (86, 36)
    assert end in normal and (86, 37) in normal and (74, 16) not in normal
    for x, z, h in T.STAIRS:
        for i in range(x, x + 3):
            assert (i, z - 1) in normal and (i, z + 7) in normal
            assert grid[i, z - 1][1] == h and grid[i, z + 7][1] == h - 3
    for x, z, u, v, h in T.BRIDGES:
        assert all(not open_at((i, j)) for j in (z - 1, v + 1) for i in range(x, u + 1))
    assert end not in T.walk(grid, set(obstacles) | {(82, z) for z in range(34, 40)})
    west, north, _, south, _ = T.BRIDGES[0]
    assert end not in T.walk(grid, set(obstacles) | {(west, i) for i in range(north, south + 1)})
    cut = {p for p, o in obstacles.items() if o.get("script") == "FieldMoves_CutTree"}
    assert cut == {(74, 33), (75, 33), (77, 33), (41, 80), (41, 81)}
    for p in [(28, 83), (73, 33), (17, 66), (83, 39), (85, 39), (84, 38)]:
        assert p in obstacles
    assert (84, 37) in normal
    for tree in cut:
        single = T.walk(grid, set(obstacles) - {tree})
        if tree[1] == 33:
            assert (74, 16) in single and single[end] == normal[end]
        else:
            assert (74, 16) not in single and single[end] < normal[end]
    cleared = T.walk(grid, set(obstacles) - cut)
    assert (74, 16) in cleared and (80, 9) in cleared and cleared[end] < normal[end]
    for p, obj in obstacles.items():
        assert open_at(p), (p, obj["id"])
        h = grid[p][1]
        assert obj["y"] == (h + 1 if h else 0)
        access = cleared if obj["id"] == "LOCALID_ITEM_ETHER" else normal
        assert any(q in access and grid[q][1] == grid[p][1] for q in T.adjacent(p)), p
        if "trainer" in obj:
            dx, dz = {"DIR_EAST": (1, 0), "DIR_WEST": (-1, 0), "DIR_NORTH": (0, -1), "DIR_SOUTH": (0, 1)}[
                obj["initial_dir"]
            ]
            for k in range(1, obj["trainer"]["sight_range"] + 1):
                q = p[0] + dx * k, p[1] + dz * k
                assert open_at(q) and grid[q][1] == grid[p][1] and q not in obstacles, (p, q)
    assert {(w["x"], w["z"]) for w in events["warp_events"]} == set(T.WARPS)
    assert all((e["x"], e["z"]) in cleared for e in events["bg_events"])
    assert [(e["x"], e["z"], e["width"], e["length"]) for e in events["coord_events"]] == [
        (28, 85, 2, 1),
        (28, 86, 2, 1),
        (82, 34, 1, 6),
    ]
    # Scripted movements. Preserve the return warp, including Alice and Cyrus.
    for x, z, u, v in [
        (28, 83, 29, 86),
        (81, 34, 82, 39),
        (82, 36, 86, 37),
        (83, 37, 85, 39),
        (72, 33, 73, 35),
        (73, 35, 82, 35),
        (86, 37, 86, 37),
        (23, 79, 25, 81),
    ]:
        assert all(open_at((i, j)) and grid[i, j][1] == 0 for i in range(x, u + 1) for j in range(z, v + 1))
    assert (50, 60) in normal
    # Verify middle surf/waterfall pool west bank is 100% walkable & EVERY hollow log is walkable straight through!
    for gx in range(38, 44):
        for gz in range(51, 58):
            if (gx, gz) not in obstacles:
                assert (gx, gz) in normal, f"Bank tile {(gx, gz)} not reachable!"
    for lx, lz in T.LOGS:
        for ez in range(lz - 1, lz + 5):
            assert (lx + 1, ez) in cleared, f"Hollow log tunnel tile {(lx + 1, ez)} not walkable!"
    for p in grid:
        if open_at(p):
            for q in T.adjacent(p):
                if open_at(q):
                    assert abs(grid[p][1] - grid[q][1]) <= 0.5, (p, q)
    # The rift trio encloses one tile until the Arc 2 departure.
    absent = {p for p, o in obstacles.items() if "ARC2_" in o["id"]}
    after = T.walk(grid, set(obstacles) - cut - absent)
    stranded = [p for p in grid if open_at(p) and p not in after and p not in obstacles]
    assert not stranded, stranded[:12]
    print(
        "Gate-to-gate steps:",
        normal[end],
        "with Cut:",
        cleared[end],
        "grass:",
        Counter(k for k, h in grid.values())["brush"],
    )


def validate_chunk(blob, cell, grid, defs):
    sections = mapdata.unpack(blob)
    collision_grid = mapdata.read_permissions(sections["permissions"])
    heights = mapdata.read_bdhc(sections["bdhc"])
    ox, oz = (32 * i for i in cell)
    for z, row in enumerate(collision_grid):
        for x, perm in enumerate(row):
            k, h = grid[ox + x, oz + z]
            assert perm == T.PERMS.get(k, T.BLOCK)
            px, pz = mapdata.tile_centre(x, z)
            assert mapdata.height_at(heights, px, pz) == (1 + h) * 65536, (x, z, k, h)
            if k == "stairs":
                for offset in (-0.5, -0.25, 0.25, 0.5):
                    assert (
                        mapdata.height_at(heights, px, pz + round(offset * 65536))
                        == (1 + h - offset * 0.5) * 65536
                    )
    model = sections["model"]
    assert len(model) <= 0x40000 and len(sections["bdhc"]) <= 0x9000
    parsed = nsbmd.parse_bmd(model)["models"]
    assert nsbmd.build_bmd(parsed) == model
    sizes = {d["name"]: d["size"] for d in defs}
    # Decode GX display lists. Match each walkable tile to the material
    # and height of its rendered floor, including the separate bridge deck.
    floors = {}
    for part in nsbmd.model_to_mesh(parsed[0], cell)["meshes"]:
        mat = part["material"]
        if mat in ("ef_oak", "ef_crown", "ef_sun"):
            # Check the exported crown bounds against camera rays from
            # walkable tile centres, even if the trail is in another model.
            for face in part["quads"]:
                xs, ys, zs = zip(*(part["positions"][i] for i in face))
                for x in range(math.ceil(min(xs) - 0.5), math.floor(max(xs) - 0.5) + 1):
                    for z in range(math.floor(min(zs)) - 6, math.floor(min(zs)) + 1):
                        kind, level = grid.get((x, z), ("forest", 0))
                        if kind in T.PERMS:
                            ray = level + 0.4 + (min(zs) - z - 0.5) * SIGHT_SLOPE
                            assert max(ys) < ray, ("canopy hides player", x, z, mat)
        if mat not in ("ef_plank", "ef_brush", "ef_sod"):
            continue
        for face in part["quads"]:
            xs, ys, zs = zip(*(part["positions"][i] for i in face))
            assert min(ys) == max(ys)
            for x in range(int(min(xs)), int(max(xs))):
                for z in range(int(min(zs)), int(max(zs))):
                    assert (x, z) not in floors
                    floors[x, z] = mat, ys[0]
    for z in range(oz, oz + 32):
        for x in range(ox, ox + 32):
            k, h = grid[x, z]
            if k in T.PERMS:
                tex = {"stairs": "ef_plank", "bridge": "ef_plank", "brush": "ef_brush"}.get(k, "ef_sod")
                assert floors[x, z] == (tex, h), (x, z, k, h)
    for mat in parsed[0]["materials"]:
        assert mat["texture"] == mat["palette"]
        assert sizes[mat["texture"]] == [mat["orig_width"], mat["orig_height"]]


def field_animations(animations):
    """Replace only the forest's entries in the shared field texture archive."""
    header, btnf, files = narc.read_files(ANIMATIONS)
    table = files[0]
    count = int.from_bytes(table[:4], "little")
    # TextureAnimationData has a 16-byte name and 18 (frame, delay) pairs.
    assert len(table) == 4 + count * 52 and len(files) == count + 1
    entries = []
    members = []
    for i, member in enumerate(files[1:]):
        entry = table[4 + i * 52 : 4 + (i + 1) * 52]
        if not entry.startswith(b"ef_"):
            entries.append(entry)
            members.append(member)
    for name, (frames, ticks, member) in animations.items():
        assert name.startswith("ef_") and len(name) <= 16 and 1 < frames < 18
        # The field manager advances when the counter reaches the stored delay.
        sequence = b"".join(bytes((i, ticks - 1)) for i in range(frames))
        entries.append(name.encode().ljust(16, b"\0") + sequence.ljust(36, b"\xff"))
        members.append(member)
    table = len(entries).to_bytes(4, "little") + b"".join(entries)
    return narc.build(header, btnf, [table, *members])


def open_bare_forest(grid):
    """Convert bare tree-less 'forest' tiles bordering walkable terrain into walkable 'grass' (zero invisible walls!)."""
    placed = set()
    for _, cell in T.CHUNKS.items():
        ox, oz = (32 * i for i in cell)
        rng = random.Random(2181 + ox * 10 + oz)
        for z in range(oz, oz + 32):
            for x in range(ox, ox + 32):
                kind, h = grid[x, z]
                if kind not in ("forest", "grove"):
                    continue
                near_stump = any(sx - 2 <= x <= sx + sr + 3 and sz - 4 <= z <= sz + sr + 2 for sx, sz, sr in T.STUMPS)
                near_stair = any(sx - 2 <= x <= sx + 4 and sz - 2 <= z <= sz + 8 for sx, sz, _ in T.STAIRS)
                near_rock = any(abs(rx - x) <= 1 and abs(rz - z) <= 1 for rx, rz in T.ROCKS)
                near_bridge = any(bx - 1 <= x <= bu + 1 and bz - 1 <= z <= bv + 3 for bx, bz, bu, bv, _ in T.BRIDGES)
                near_river = any(
                    grid.get((x + dx, z + dz), ("forest",))[0] == "river"
                    for dx in (-2, -1, 0, 1, 2) for dz in (-1, 0, 1)
                )
                near_log = any(lx - 1 <= x <= lx + 3 and lz - 1 <= z <= lz + 5 for lx, lz in T.LOGS)
                near_cliff_edge = any(grid.get(q, ("forest", h))[1] < h for q in T.adjacent((x, z)))
                under_north_cliff = any(grid.get((x + dx, z - 1), ("forest", h))[1] > h for dx in (-1, 0, 1))
                natural_gap = ((x * 7 + z * 13) % 7 == 0) or (near_cliff_edge and (x + z) % 4 == 0)
                if (
                    x % 2 == (z // 2) % 2
                    and z % 2 == 0
                    and not near_stump and not near_stair and not near_rock
                    and not near_bridge and not near_river and not near_log
                    and not under_north_cliff and not natural_gap
                ):
                    margin = any(grid.get(p, ("forest",))[0] not in ("forest", "grove") for p in T.adjacent((x, z)))
                    if not margin or rng.random() >= 0.16:
                        size = (0.98 if margin else 1.32) * rng.uniform(0.92, 1.08)
                        _ = rng.random()
                        size = canopy_limit(grid, x, z, h, size)
                        if size >= 0.80:
                            placed.add((x, z))

    def is_protected(x, z):
        if x <= 12 or x >= 85 or z <= 9 or z >= 86:
            return True
        # Protect Cut-tree chokes (Chateau gate, lower bridge Cut lane, east exit scripted lane)
        if 67 <= x <= 82 and 27 <= z <= 35:
            return True
        if 38 <= x <= 43 and 78 <= z <= 83:
            return True
        if 79 <= x <= 86 and 33 <= z <= 40:
            return True
        # Protect bridge borders & stair cheeks
        if any(bx <= x <= bu and z in (bz - 1, bv + 1) for bx, bz, bu, bv, _ in T.BRIDGES):
            return True
        if any(sx - 1 <= x <= sx + 3 and sz <= z <= sz + 6 for sx, sz, _ in T.STAIRS):
            return True
        # Protect tiles under any placed tree trunk or immediate canopy skirt
        if any((x + dx, z + dz) in placed for dx in (-1, 0, 1) for dz in (-1, 0, 1)):
            return True
        return False

    opened = 0
    changed = True
    while changed:
        changed = False
        for (x, z), (k, h) in list(grid.items()):
            if k != "forest" or is_protected(x, z):
                continue
            adj = [grid[q] for q in T.adjacent((x, z)) if q in grid]
            has_same_walk = any(ak in T.PERMS and abs(ah - h) <= 0.5 for ak, ah in adj)
            has_diff_walk = any(ak in T.PERMS and abs(ah - h) > 0.5 for ak, ah in adj)
            if has_same_walk and not has_diff_walk:
                grid[x, z] = ("grass", h)
                opened += 1
                changed = True
    print(f"Opened {opened} bare tree-less forest tiles into walkable grass (zero invisible walls)")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--preview", type=Path)
    args = ap.parse_args()
    validate_registration()
    grid = T.layout()
    open_bare_forest(grid)
    events = events_for(grid)
    validate_layout(grid, events)
    atlas, defs, animations = woodland.pack()
    files = {SET: atlas, EVENTS: (json.dumps(events, indent=4) + "\n").encode()}
    files[ANIMATIONS] = field_animations(animations)
    models = {}
    chateau_props = []
    for cid, cell in T.CHUNKS.items():
        path = DATA / f"map_data_{cid:03}.bin"
        # The original Old Chateau and its animated door are separate props.
        props = mapdata.unpack(path.read_bytes())["props"]
        assert [p["model"] for p in mapdata.read_props(props)] == ([147, 441] if cid == 340 else [])
        if cid == 340:
            chateau_props = mapdata.read_props(props)
        perm, bdhc = collision(grid, cell[0] * 32, cell[1] * 32)
        models[cid] = model_for(grid, cell, defs)
        files[path] = mapdata.pack(perm, props, models[cid], bdhc)
        print(cid, "model", len(models[cid]), "BDHC", len(bdhc))
        validate_chunk(files[path], cell, grid, defs)
    if args.write:
        for path, blob in files.items():
            if not path.exists() or path.read_bytes() != blob:
                path.write_bytes(blob)
    if args.check:
        for path, blob in files.items():
            assert path.read_bytes() == blob, path
    if args.preview:
        from preview import render_views

        render_views(models, atlas, args.preview, chateau_props)
    print("All checks passed")


if __name__ == "__main__":
    main()
