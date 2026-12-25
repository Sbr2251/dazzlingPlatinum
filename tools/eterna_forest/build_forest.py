#!/usr/bin/env python3
"""Builds Eterna Forest (MAP_338..346): the land of land.py, drawn by tools/verity_bluffs/vb_mesh.py.

  ~/.venvs/desmume/bin/python tools/eterna_forest/build_forest.py              # write chunks, textures, water animations, event positions
  ~/.venvs/desmume/bin/python tools/eterna_forest/build_forest.py --blockout   # the shape alone: land, water, trail, bridge, landmarks
  ~/.venvs/desmume/bin/python tools/eterna_forest/build_forest.py --print      # layout map
  ~/.venvs/desmume/bin/python tools/eterna_forest/build_forest.py --check      # shipped files match this source

The forest's own look (dress.py) comes from woodland.py and build.py, the previous forest over the same files.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/verity_bluffs"))
import build_route as R  # noqa: E402
from build_canalave import flat_plate, sloped_z_plate  # noqa: E402
from build_route import G5, STAND, mapdata, sloped_x_plate, vb_tex  # noqa: E402
from vb_mesh import Surface, noise  # noqa: E402

sys.path.insert(0, str(ROOT / "tools/eterna_forest"))
import build as B  # noqa: E402
import dress as D  # noqa: E402
import land as F  # noqa: E402

EVENTS_PATH = ROOT / "res/field/maps/eterna_forest/events.json"
TEXSET = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_085.nsbtx"
R.SMOOTH.update(D.SMOOTH)
R.LEVEL.update(D.LEVEL)
DATA = ROOT / "res/field/mapmodels/data"


class Mesh(R.Mesh):
    """Takes z from the top of the whole forest and stores it from the top of the chunk."""

    def __init__(self, defs, cz0):
        super().__init__(defs)
        self.cz0 = cz0

    def _part(self, mat):
        return super()._part(D.NAMES.get(mat, mat))

    def _add(self, p, verts, uvs):
        du, dv = (math.floor(min(t[k] for t in uvs)) for k in (0, 1))      # repeats land where they did, in range of the format
        return super()._add(p, [(v[0], v[1], v[2] - self.cz0) for v in verts], [(u - du, v - dv) for u, v in uvs])


def tube(m, mat, spine, n=7, rep=.22):
    """A bent, tapering limb along [(x, y, z, radius)]."""
    rings = []
    for i, (x, y, z, r) in enumerate(spine):
        a, b = spine[max(0, i - 1)], spine[min(len(spine) - 1, i + 1)]
        d = [b[k] - a[k] for k in range(3)]
        ln = math.sqrt(sum(v * v for v in d)) or 1
        d = [v / ln for v in d]
        side = (d[2], 0, -d[0]) if abs(d[1]) < .95 else (1, 0, 0)          # level, across the limb
        sl = math.hypot(side[0], side[2]) or 1
        s = (side[0] / sl, 0, side[2] / sl)
        u = (d[1] * s[2] - d[2] * s[1], d[2] * s[0] - d[0] * s[2], d[0] * s[1] - d[1] * s[0])
        rings.append([(x + (s[0] * math.cos(t) + u[0] * math.sin(t)) * r, y + u[1] * math.sin(t) * r, z + (s[2] * math.cos(t) + u[2] * math.sin(t)) * r)
                      for t in (2 * math.pi * k / n for k in range(n))])
    v = 0.0
    for i in range(len(spine) - 1):
        step = math.dist(spine[i][:3], spine[i + 1][:3]) * rep
        c = [(spine[i][k] + spine[i + 1][k]) / 2 for k in range(3)]
        for k in range(n):
            q = [rings[i][k], rings[i + 1][k], rings[i + 1][(k + 1) % n], rings[i][(k + 1) % n]]
            mid = [sum(p[j] for p in q) / 4 - c[j] for j in range(3)]
            if mid[1] < -.6 * spine[i][3] or mid[2] < -.8 * spine[i][3]:
                continue                                                   # under it, or behind it
            m.face(mat, q, [(k / n * 2, v), (k / n * 2, v + step), ((k + 1) / n * 2, v + step), ((k + 1) / n * 2, v)], mid)
        v += step


def great_tree(m, lx, z, h, floor):
    """The tree that holds the hollow open: a trunk five tiles across, and roots that pour over the rim to the hollow's floor."""
    rings = [(3.3, -.2), (2.7, .7), (2.25, 2.2), (2.05, 5.0), (2.0, 9.5)]
    n = 14
    ring = lambda r, y: [(lx + math.sin(2 * math.pi * i / n) * r * (1 + .16 * math.sin(i * 2.4) * max(.25, 1 - y / 3)), h + y,  # noqa: E731
                          z + math.cos(2 * math.pi * i / n) * r * .92 * (1 + .16 * math.sin(i * 2.4) * max(.25, 1 - y / 3))) for i in range(n + 1)]
    for (r0, y0), (r1, y1) in zip(rings, rings[1:]):
        p, q = ring(r0, y0), ring(r1, y1)
        for i in range(n):
            out = (math.sin(2 * math.pi * (i + .5) / n), math.cos(2 * math.pi * (i + .5) / n))
            if out[1] > -.6:
                m.face("ef_drift", [q[i], p[i], p[i + 1], q[i + 1]], [(i * .5, -y1 * .25), (i * .5, -y0 * .25), (i * .5 + .5, -y0 * .25), (i * .5 + .5, -y1 * .25)], (out[0], .1, out[1]))
    for rad, y, dx, dz in ((3.4, 7.2, -1.6, 1.9), (3.2, 7.0, 1.7, 1.8), (5.2, 8.6, -.6, .4), (5.6, 10.2, .9, -.2), (4.4, 11.8, 0, -.4)):
        m.quad("vb_oak" if y < 9 else "vb_crown", (lx + dx - rad, h + y + rad * .24, z + dz - rad * .6), (lx + dx - rad, h + y - rad * .24, z + dz + rad * .6),
               (lx + dx + rad, h + y - rad * .24, z + dz + rad * .6), (lx + dx + rad, h + y + rad * .24, z + dz - rad * .6), [(0, 0), (0, 2), (2, 2), (2, 0)])
    foot, zr = floor, 45.0
    # each root: where it leaves the trunk, where it goes over the rim, where it lands, thickness
    for x0, x1, x2, zl, r in ((-1.7, -1.3, -1.0, 47.0, .62), (-.5, .2, .7, 47.6, .80), (1.2, 2.0, 1.9, 47.0, .50), (2.3, 6.9, 8.4, 48.6, .60), (-2.5, -2.9, -2.2, 46.7, .44)):
        k = 1 if x2 > x1 else -1
        floor = foot(lx + x2)
        d = h - floor
        tube(m, "ef_drift", curve([
            (lx + x0 * .7, h + 1.7, z + .9, r * 1.7), (lx + x0, h + .8, z + 1.8, r * 1.4), (lx + x0 * .5 + x1 * .5, h + .42, (z + 1.8 + zr) / 2, r * 1.15), (lx + x1, h + .20, zr - .2, r),
            (lx + x1 + (x2 - x1) * .3, h - d * .16, zr + .75, r * .95), (lx + x1 + (x2 - x1) * .55, h - d * .50, zr + (zl - zr) * .35, r * .82),
            (lx + x1 + (x2 - x1) * .85, h - d * .84, zr + (zl - zr) * .62, r * .70), (lx + x2, floor + .18, zl, r * .55), (lx + x2 + .7 * k, floor - .3, zl + 1.1, r * .3)]))


def curve(p, n=3):
    """More points along a smooth line through the given ones."""
    out = []
    for i in range(len(p) - 1):
        a, b, c, d = p[max(0, i - 1)], p[i], p[i + 1], p[min(len(p) - 1, i + 2)]
        for k in range(n):
            t = k / n
            out.append(tuple(.5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t ** 3) for j in range(4)))
    return out + [p[-1]]


def plank_bridge(m, cx0, bridge):
    """Loose boards on two ropes, with daylight (or the dark) between them."""
    x0, z0, x1, z1, h = bridge
    a, b = (x0 + 1 - cx0, x1 - 1 - cx0) if bridge is F.BRIDGE else (x0 - .45 - cx0, x1 + .45 - cx0)
    n = round((b - a) / .86)
    for i in range(n):
        w = (b - a) / n
        x, t = a + w * i, .07 * noise(i * 1.7, 3, 8)
        m.box("vb_plank", x + .13, h - .13, z0 + .10 + t, x + w - .13, h + .03, z1 - .10 + t, .25, .5)
    for z in (z0 + .34, z1 - .34):
        m.box("ef_drift", a, h - .10, z - .045, b, h - .02, z + .045, 6, .1)
    for z in (z0 + .06, z1 - .06):
        for x in (a, b):
            m.box("vb_bark", x - .15, h - .4, z - .15, x + .15, h + .82, z + .15, .2, .6)
            m.flat("ef_rings", x - .16, z - .16, x + .16, z + .16, h + .83)


def root(m, *points):
    """A pale old root: points are (x, height, z, thickness), from the ledge it breaks out of to where it's lost."""
    tube(m, "ef_drift", curve(list(points)), n=6, rep=.3)


def pit_roots(m, cx0, x0, lip, high, z0, floor, seed, far=1.0):
    """Three or four roots that come out of the wall behind a pit, cross the lawn and reach down into it."""
    for i, (dx, sx, reach, r) in enumerate(((.4, .9, 1.4, .30), (2.1, .3, 2.6, .44), (3.6, 1.1, 2.0, .36), (5.2, .5, 1.1, .24))):
        reach *= far
        x, k = x0 + dx - cx0, .5 * noise(seed + i * 2.3, seed, 12)
        root(m, (x, high - .35, lip - .5, r), (x + .1, high + .12, lip + .15, r), (x + sx * .3 + k, high - .2, lip + .8, r * .95), (x + sx * .7 + k, floor + 1.0, (lip + z0) / 2 + .7, r * .85),
             (x + sx + k, floor + .1, z0 + .35, r * .7), (x + sx * 1.25 + k, floor - 1.3, z0 + .5 + reach * .5, r * .5), (x + sx * 1.4 + k, floor - 2.6, z0 + .6 + reach * .8, r * .2))


def falls(m, cx0):
    from vb_dress import falls as sheet
    sheet(m, 42.9 - cx0, 46.1 - cx0, 45.0, F.STREAM_TOP, F.POOL, reach=.9, bow=-.2)


def edges(m, L, cx0, cz0):
    """The land runs on past the map as far as the camera sees: every tier, cliff and path at the rim carries straight on."""
    at = lambda x, z: (min(95, max(0, x)), min(95, max(0, z)))  # noqa: E731
    out = [(x, z) for z in range(cz0 - 15 * (cz0 == 0), cz0 + 32 + 8 * (cz0 == 64)) for x in range(cx0 - 15 * (cx0 == 0), cx0 + 32 + 15 * (cx0 == 64)) if at(x, z) != (x, z)]
    done = set()
    for x, z in out:
        a, b = at(x, z)
        h, s = L.level(a, b), L.surf[b][a]
        mat = "vb_stream" if s in L.WATER else {"road": "vb_road", "mix": "vb_sod_mix", "aut": "vb_sod_aut"}.get(s, "vb_sod")
        if (x, z) not in done:                                            # one quad for a run of the same ground
            n = 1
            while (x + n, z) in out and (x + n) % 8 and L.level(*at(x + n, z)) == h and L.surf[at(x + n, z)[1]][at(x + n, z)[0]] == s:
                done.add((x + n, z))
                n += 1
            r = .5 if s == "road" else .25
            m.flat(mat, x - cx0, z, x + n - cx0, z + 1, h, (x * r % 1, z * r % 1, x * r % 1 + n * r, z * r % 1 + r))
        for (nx, nz), p, q, o in (((x, z + 1), (x, z + 1), (x + 1, z + 1), (0, 1)), ((x + 1, z), (x + 1, z + 1), (x + 1, z), (1, 0)), ((x - 1, z), (x, z), (x, z + 1), (-1, 0))):
            low = L.level(*at(nx, nz))
            if h - low > .02:
                u = (x + z) % 4 * .25
                m.rock("vb_rock_b" if h - low > 2.2 else "vb_rock", [(p[0] - cx0, h, p[1]), (p[0] - cx0, low - .1, p[1]), (q[0] - cx0, low - .1, q[1]), (q[0] - cx0, h, q[1])],
                       [(u, -h * .5), (u, -low * .5), (u + .25, -low * .5), (u + .25, -h * .5)], out=o)
                if o[1]:
                    m.up("vb_lip", [(x - cx0, h + .03, z + .83), (x - cx0, h - .3, z + 1.12), (x + 1 - cx0, h - .3, z + 1.12), (x + 1 - cx0, h + .03, z + .83)], [(u, .02), (u, .98), (u + .25, .98), (u + .25, .02)])


def permissions(L, cx0, cz0):
    return [[F.WARPS.get((x, z)) or (G5.TILE_BLOCKED if not L.walk[z][x] and (x, z) not in L.deck else G5.TILE_TALL_GRASS if (x, z) in L.grass else G5.TILE_WALKABLE)
             for x in range(cx0, cx0 + 32)] for z in range(cz0, cz0 + 32)]


def plates(L, cx0, cz0):
    grid, slopes = [[None] * 32 for _ in range(32)], []
    for lx, lz in F.tiles(0, 0, 32, 32):
        t = (cx0 + lx, cz0 + lz)
        if L.kind[t[1]][t[0]] == "flat" and (t not in L.deck or L.walk[t[1]][t[0]]):       # under the planks only ground people can stand on counts
            grid[lz][lx] = L.level(*t) + STAND
    for x0, z0, x1, z1, axis, a, b in F.STEPS:
        if cx0 <= x0 < cx0 + 32 and cz0 <= z0 < cz0 + 32:
            assert x1 <= cx0 + 32 and z1 <= cz0 + 32, ("a slope crosses a chunk", x0, z0)
            slopes.append((sloped_x_plate if axis == "x" else sloped_z_plate)(float(x0 - cx0), float(z0 - cz0), float(x1 - cx0), float(z1 - cz0), a + STAND, b + STAND))
    for x0, z0, x1, z1, h in F.BRIDGES:
        if not (cx0 <= x0 < cx0 + 32 and cz0 <= z0 < cz0 + 32):
            continue
        slopes.append(flat_plate(float(x0 - cx0), float(z0 - cz0), float(x1 - cx0), float(z1 - cz0), h + STAND))
    return G5.build_bdhc_from_grid(grid, slopes)


def build(dressed, quiet=False):
    shared = vb_tex.textures()[0]
    texset, defs, water = D.pack(shared["vb_lip"][0], shared["vb_turf"][0], {"ef_pine": shared["vb_pine"], "ef_pine_t": shared["vb_pine_top"]})
    L = F.Land()
    events = json.loads(EVENTS_PATH.read_text())
    for o in events["object_events"]:
        n = o["id"].removeprefix("LOCALID_")
        if n in F.EVENTS:
            x, z, face, move = F.EVENTS[n]
            o["x"], o["z"] = x, z
            if face:
                o["initial_dir"], o["movement_type"] = f"DIR_{face}", f"MOVEMENT_TYPE_{move}"
        o["y"] = int(L.level(o["x"], o["z"])) + 1
    for o in events["bg_events"]:
        o["y"] = int(L.level(o["x"], o["z"])) + 1
    out = {EVENTS_PATH: (json.dumps(events, indent=4) + "\n").encode(), TEXSET: texset, B.ANIMATIONS: B.field_animations(water)}
    forest = D.Forest(events) if dressed else None
    L = forest.L if dressed else L
    surface = D.ForestSurface(L)
    for cid, (cx, cz) in F.CHUNKS.items():
        cx0, cz0 = cx * 32, cz * 32
        m = Mesh(defs, cz0)
        surface.draw(m, cx0, cz0)
        R.steps(m, L, cx0, [s for s in F.STEPS if cz0 <= s[1] < cz0 + 32], stone={x for x, z in F.STONE_STEPS if cz0 <= z < cz0 + 32})
        edges(m, L, cx0, cz0)
        for x0, z0, x1, z1, axis, a, b in F.STEPS:                    # a slope from side to side is lawn, with logs let into it as steps
            if axis == "x" and cx0 <= x0 < cx0 + 32 and cz0 <= z0 < cz0 + 32:
                for k in range(x1 - x0):
                    x, y, w = x0 - cx0 + k + .5, a + (b - a) * (k + .5) / (x1 - x0), .12 * noise(k * 1.3, x0, 5)
                    m.flat("vb_root", x - .55, z0 - .1, x + .55, z1 + .2, y - .22 + .30)
                    m.box("vb_bark", x - .17, y - .3, z0 + .10 + w, x + .17, y + .15, z1 - .08 + w, .3, .9)
                    m.flat("ef_rings", x - .16, z1 - .10 + w, x + .16, z1 - .07 + w, y + .15)
        if (cx, cz) == (1, 1):
            plank_bridge(m, cx0, F.BRIDGE)
            falls(m, cx0)
            great_tree(m, 39.4 - cx0, 41.2, 10.8, lambda x: 4 if x + cx0 > 48 else F.POOL if x + cx0 > 39.2 else 10)
        if (cx, cz) == (1, 2):
            plank_bridge(m, cx0, F.BRIDGES[1])
        if (cx, cz) == (2, 2):
            pit_roots(m, cx0, 73.4, 70, 8, 74, 6, 5)
        if (cx, cz) == (0, 1):
            pit_roots(m, cx0, 21.0, 43, 11.6, 43.8, 9, 1)
        if (cx, cz) == (2, 1):
            plank_bridge(m, cx0, F.BRIDGES[2])
            pit_roots(m, cx0, 69.4, 41, 8, 42.8, 6, 3, far=.45)              # short of the planks
            root(m, (87.7 - cx0, 9.4, 33.9, .55), (87.8 - cx0, 11.0, 34.9, .55), (87.7 - cx0, 11.9, 36.4, .46), (87.6 - cx0, 11.6, 38.0, .42), (87.6 - cx0, 10.0, 39.5, .42), (87.7 - cx0, 7.6, 40.2, .55))      # the way out
            root(m, (88.6 - cx0, 9.2, 34.2, .34), (88.5 - cx0, 10.6, 35.2, .36), (88.3 - cx0, 11.3, 37.0, .30), (88.4 - cx0, 10.2, 39.0, .28), (88.6 - cx0, 7.7, 40.0, .36))
        if dressed:
            forest.draw(m, cx0, cz0)
        path = DATA / f"map_data_{cid}.bin"
        props = mapdata.read_props(mapdata.unpack(path.read_bytes())["props"])
        for p in props:
            if p["model"] in F.CHATEAU[1]:
                p["pos"][1] = (1 + F.CHATEAU[0]) * 65536
        bmd, bdhc = m.build_bmd(f"ef_{cid}", (0, 0)), plates(L, cx0, cz0)
        assert len(bmd) <= R.LIMIT and len(bdhc) <= 0x9000, (cid, len(bmd), len(bdhc))
        out[path] = mapdata.pack(G5.pack_perms(permissions(L, cx0, cz0)), mapdata.write_props(props), bmd, bdhc)
        if not quiet:
            print(f"  MAP_{cid}: model {len(bmd)} of {R.LIMIT} bytes, collision {len(bdhc)}")
    return L, out, events, forest


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--print", action="store_true", dest="show")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--blockout", action="store_true")
    a = ap.parse_args()
    L, out, events, forest = build(not a.blockout)
    if a.show:
        L.show({(o["x"], o["z"]): o["id"][8] for o in events["object_events"]})
    way, short, lost = F.verify(L, events)
    assert not lost, ("walkable but unreachable", len(lost), lost[:12])
    hs = [t[2] for t in way]
    print(f"{len(way) - 1} steps from gate to gate ({len(short) - 1} with Cut), heights {min(hs):g} to {max(hs):g}")
    if forest:
        print(f"{len(forest.trees)} trees, {len(L.grass)} fern tiles, {len(forest.stumps)} stumps, {len(forest.logs)} hollow logs, {len(forest.boulders)} boulders")
    if a.check:
        stale = [p.name for p, d in out.items() if p.read_bytes() != d]
        assert not stale, f"out of date: {stale}"
        print("shipped files match the source")
    elif not a.show:
        for p, d in out.items():
            p.write_bytes(d)
        print("wrote", len(out), "files")


if __name__ == "__main__":
    main()
