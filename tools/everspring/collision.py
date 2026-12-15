#!/usr/bin/env python3
"""Permissions (32x32 u16) and BDHC heightfields for Route 218 — Everspring Sanctuary
(map_data_050.bin and map_data_051.bin), generated from tools/everspring/layout.py.

Ramps (every ramp stays strictly inside its 32x32 chunk, zero height drift at all tile
centres and quarter-steps):
  * NW Fairy-Ring Staircase (chunk 050): x=75..78, z=748.5..752.5, h: 2.0 -> 0.0 (-0.5/tile)
  * East Grand Staircase    (chunk 051): x=115..118, z=751.5..755.5, h: 2.0 -> 0.0 (-0.5/tile)
  * West Arched Moonbridge  (chunk 050): x=81.5..87.0, z=751..754, h: 0.0 -> 1.5 -> 1.5 -> 1.0
  * Sweeping East Moonbridge(chunk 051): x=101.5..107.0, z=751..754, h: 1.0 -> 2.5 -> 2.5 -> 2.0

Usage:
  python3 tools/everspring/collision.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "lake_verity"))
sys.path.insert(0, HERE)

import layout  # noqa: E402
import mapdata  # noqa: E402

FX = 4096
TILE = 16


def world_y(h):
    """Layout h -> BDHC world y (h=0.0 -> 16.0, h=-0.5 -> 8.0, matching stock map_data_050/051)."""
    return 16.0 + TILE * h


def _merge(cells, n):
    """Greedy maximal rectangles over an n x n [z][x] grid -> [(x0, z0, x1, z1, value)]."""
    used = [[False] * n for _ in range(n)]
    out = []
    for z in range(n):
        for x in range(n):
            v = cells[z][x]
            if used[z][x] or v is None:
                continue
            w = 1
            while x + w < n and not used[z][x + w] and cells[z][x + w] == v:
                w += 1
            d = 1
            while z + d < n and all(not used[z + d][x + k] and cells[z + d][x + k] == v for k in range(w)):
                d += 1
            for dz in range(d):
                for k in range(w):
                    used[z + dz][x + k] = True
            out.append((x, z, x + w, z + d, v))
    return out


def ramps():
    """Continuous bounds, gradient axis, start height and slope.

    Meets the flat landings at tile centres (and closes the east bridge deck half-tile
    seamlessly to the east landing edge so both BDHC and rendered decks have zero gaps).
    """
    # Both 3-wide staircases climb h=0.0 -> h=2.0 northwards (-0.5/tile along +z)
    for x0, z0, x1, z1 in layout.STAIRS:
        yield x0, z0 - 0.5, x1 + 1, z1 + 1.5, "z", 2.0, -0.5

    # Asymmetric arched Moonbridges:
    #   West (x=82..86, chunk 050): 0.0 -> 1.5 (3 tiles), flat 1.5 (1 tile), 1.5 -> 1.0 (1 tile), deck 1.0 (0.5 tile)
    #   East (x=102..106, chunk 051): 1.0 -> 2.5 (3 tiles), flat 2.5 (1 tile), 2.5 -> 2.0 (1 tile), deck 2.0 (0.5 tile)
    bridge_specs = [
        (layout.WEST_BRIDGE_RECT, layout.GROUND_H, 1.5, layout.ISLAND_H),
        (layout.EAST_BRIDGE_RECT, layout.ISLAND_H, 2.5, layout.TERRACE_H),
    ]
    for (x0, z0, x1, z1), h_west, h_crest, h_east in bridge_specs:
        yield x0 - 0.5, z0, x0 + 2.5, z1 + 1, "x", h_west, 0.5
        yield x0 + 2.5, z0, x0 + 3.5, z1 + 1, "x", h_crest, 0.0
        yield x0 + 3.5, z0, x0 + 4.5, z1 + 1, "x", h_crest, -0.5
        yield x0 + 4.5, z0, x1 + 1.0, z1 + 1, "x", h_east, 0.0


def plates(cid):
    cx, cz = layout.CHUNKS[cid]
    ox, oz = cx * 32, cz * 32
    grid = layout.tiles()
    # Half-tile cells allow ramps to replace just half of each landing cleanly.
    cells = [[grid[ox + x // 2, oz + z // 2][1] for x in range(64)] for z in range(64)]
    out = []

    def local(half):
        return (half * TILE // 2 - 256) * FX

    for left, top, right, bottom, axis, start, slope in ramps():
        # Every ramp must stay strictly inside a single 32x32 chunk (never straddle x=96)
        assert (left < 96 and right <= 96) or (left >= 96 and right <= 128), (left, right)
        if not ox <= left < ox + 32:
            continue
        x0, x1 = int(round(2 * (left - ox))), int(round(2 * (right - ox)))
        z0, z1 = int(round(2 * (top - oz))), int(round(2 * (bottom - oz)))
        assert 0 <= x0 < x1 <= 64 and 0 <= z0 < z1 <= 64, (cid, left, top, right, bottom)
        for z in range(z0, z1):
            for x in range(x0, x1):
                cells[z][x] = None
        if slope == 0.0:
            out.append((local(x0), local(z0), local(x1), local(z1), (0, FX, 0), round(-world_y(start) * FX)))
        else:
            # Quantize the normal as an exact 2:1 pair to avoid height drift.
            ny = 3664
            tangent = int(-slope * ny)
            nx, nz = (tangent, 0) if axis == "x" else (0, tangent)
            d = -int(ny * world_y(start)) - (nx * local(x0) + nz * local(z0)) // FX
            out.append((local(x0), local(z0), local(x1), local(z1), (nx, ny, nz), d))
    for x0, z0, x1, z1, h in _merge(cells, 64):
        out.append((local(x0), local(z0), local(x1), local(z1), (0, FX, 0), round(-world_y(h) * FX)))
    return out


def permissions(cid):
    cx, cz = layout.CHUNKS[cid]
    grid = layout.tiles()
    return mapdata.write_permissions(
        [[grid[(cx * 32 + lx, cz * 32 + lz)][0] for lx in range(32)] for lz in range(32)]
    )


def bdhc(cid):
    return mapdata.write_bdhc(mapdata.build_bdhc(plates(cid)))


def check_bdhc(cid, raw, tol=0):
    """Return [(x, z, want_h, got_h)] where BDHC height at tile centre or along an incline differs from layout."""
    cx, cz = layout.CHUNKS[cid]
    grid = layout.tiles()
    b = mapdata.read_bdhc(raw)
    bad = []
    for lz in range(32):
        for lx in range(32):
            wx, wz = cx * 32 + lx, cz * 32 + lz
            want_h = grid[(wx, wz)][1]
            want_fx = round(world_y(want_h) * FX)
            got = mapdata.height_at(b, *mapdata.tile_centre(lx, lz), current=want_fx)
            if got is None or abs(got - want_fx) > tol:
                bad.append((wx, wz, want_h, None if got is None else (got / FX - 16.0) / TILE))
    # Check every quarter-tile along all three lanes, including the joins.
    for left, top, right, bottom, axis, start, slope in ramps():
        if not cx * 32 <= left < (cx + 1) * 32:
            continue
        width, length = (bottom - top, right - left) if axis == "x" else (right - left, bottom - top)
        for lane in range(int(width)):
            for step in range(round(length * 4) + 1):
                along, across = step / 4, lane + 0.5
                dx, dz = (along, across) if axis == "x" else (across, along)
                x, z = left + dx, top + dz
                want = start + slope * along
                want_fx = round(world_y(want) * FX)
                got = mapdata.height_at(b, round((x - cx * 32 - 16) * TILE * FX),
                                        round((z - cz * 32 - 16) * TILE * FX), current=want_fx)
                if got is None or abs(got - want_fx) > tol:
                    bad.append((x, z, want, None if got is None else got / FX / TILE - 1))
    return bad


def check_permissions(cid, raw):
    """Return [(x, z, want, got)] where permissions differ from layout."""
    cx, cz = layout.CHUNKS[cid]
    grid = layout.tiles()
    p = mapdata.read_permissions(raw)
    return [
        (cx * 32 + lx, cz * 32 + lz, grid[(cx * 32 + lx, cz * 32 + lz)][0], p[lz][lx])
        for lz in range(32)
        for lx in range(32)
        if p[lz][lx] != grid[(cx * 32 + lx, cz * 32 + lz)][0]
    ]


def main():
    failed = 0
    for cid in layout.CHUNKS:
        raw_bd = bdhc(cid)
        raw_perm = permissions(cid)
        b = mapdata.read_bdhc(raw_bd)
        off_h = check_bdhc(cid, raw_bd)
        off_p = check_permissions(cid, raw_perm)
        print(
            f"chunk {cid:03d}: {len(b['plates'])} plates, {len(b['strips'])} strips, {len(raw_bd)} B BDHC; "
            f"heights off: {len(off_h)}; permissions off: {len(off_p)}"
        )
        if off_h:
            print("  sample off_h:", off_h[:8])
        if off_h or off_p:
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
