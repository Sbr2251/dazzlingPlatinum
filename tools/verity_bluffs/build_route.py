#!/usr/bin/env python3
"""Builds Verity Bluffs (MAP_682..685): the land of vb_land.py, drawn by vb_mesh.py and dressed by vb_dress.py.

  ~/.venvs/desmume/bin/python tools/verity_bluffs/build_route.py              # write chunks, textures, animations, event positions
  ~/.venvs/desmume/bin/python tools/verity_bluffs/build_route.py --blockout   # the same land with nothing standing on it
  ~/.venvs/desmume/bin/python tools/verity_bluffs/build_route.py --print      # layout map and height map
  ~/.venvs/desmume/bin/python tools/verity_bluffs/build_route.py --check      # shipped files match this source

build_gen5.py is the previous route over the same files; its building and prop stamps are still used from here.
"""
from __future__ import annotations

import argparse
import json
import math

import build_gen5 as G5
from build_gen5 import mapdata, vb_tex
from build_canalave import sloped_z_plate
from compiler import sloped_x_plate
from vb_dress import Dresser, skirt
from vb_land import BEACH, DROPPED, EVENTS, HOPS, Land, OX, OZ, STEPS, WARPS, tiles, verify
from vb_mesh import Surface

CHUNKS = [(682, 0, "vb_overlook"), (683, 32, "vb_gorge"), (684, 64, "vb_cove"), (685, 96, "vb_mill_hill")]
SMOOTH = {"vb_rock", "vb_rock_b", "vb_rock_s"}
LIMIT = 0x60000                 # MAP_MODEL_FILE_SIZE in include/overlay005/loaded_map_buffers.h
SIZES = False
LEVEL = {"vb_road", "vb_lip", "vb_lip_mix", "vb_lip_aut", "vb_root", "vb_surf", "vb_turf", "vb_turf_mix", "vb_turf_aut"}      # lit like the lawn


class Mesh(G5.MeshBuilder):
    """The shared builder plus faces that know which way they look, and rock shaded as one surface."""

    @staticmethod
    def _n(p):
        n = [0.0, 0.0, 0.0]
        for a, b in zip(p, p[1:] + p[:1]):
            n[0] += (a[1] - b[1]) * (a[2] + b[2])
            n[1] += (a[2] - b[2]) * (a[0] + b[0])
            n[2] += (a[0] - b[0]) * (a[1] + b[1])
        return n

    def face(self, mat, pts, uvs, want):
        n = self._n(list(pts))
        if n[0] * want[0] + n[1] * want[1] + n[2] * want[2] < 0:
            pts, uvs = pts[::-1], uvs[::-1]
        self.quad(mat, *pts, list(uvs))

    def beam(self, mat, a, b, r):
        """A squared timber between two points; only the faces the camera can see."""
        along_x = abs(a[0] - b[0]) > abs(a[2] - b[2])
        d = (0, 0, r) if along_x else (r, 0, 0)
        p, q = [(v[0] - d[0], v[1], v[2] - d[2]) for v in (a, b)], [(v[0] + d[0], v[1], v[2] + d[2]) for v in (a, b)]
        n = math.dist(a, b) * .5
        self.up(mat, [p[0], q[0], q[1], p[1]], [(0, 0), (.1, 0), (.1, n), (0, n)])
        for side, s in ((p, -1), (q, 1)):
            if along_x and s < 0:
                continue
            low = [(v[0], v[1] - .34, v[2]) for v in side]
            self.face(mat, [side[0], low[0], low[1], side[1]], [(0, 0), (.16, 0), (.16, n), (0, n)], (0, 0, s) if along_x else (s, 0, 0))

    def rock(self, mat, pts, uvs, out):
        self.face(mat, pts, uvs, (out[0], .05, out[1]))

    def up(self, mat, pts, uvs):
        self.face(mat, pts, uvs, (0, 1, 0))

    def build_bmd(self, name, cell):
        used, meshes = [], []
        for mat, p in self.parts.items():
            if not p["tris"] and not p["quads"]:
                continue
            d = dict(self.defs[mat])
            used.append(d)
            me = {"name": mat, "material": mat, **p}
            if d.get("polygon_attr", {}).get("lights", 1) == 0:
                me["colors"] = [[255, 240, 192]] * len(p["positions"])
            elif mat in SMOOTH:
                me["normals"] = smooth(p)
            elif mat in LEVEL:
                me["normals"] = [[0.0, 1.0, 0.0]] * len(p["positions"])
            meshes.append(me)
        return G5.nsbmd.build_bmd([G5.nsbmd.mesh_to_model({"name": name, "materials": used, "meshes": meshes}, cell)])


def smooth(p):
    acc = {}
    key = lambda q: tuple(round(v, 2) for v in q)  # noqa: E731
    for f in [*p["tris"], *p["quads"]]:
        n = Mesh._n([p["positions"][i] for i in f])
        for i in f:
            a = acc.setdefault(key(p["positions"][i]), [0.0, 0.0, 0.0])
            for k in range(3):
                a[k] += n[k]
    out = []
    for q in p["positions"]:
        n = acc[key(q)]
        ln = math.hypot(*n) or 1
        out.append([v / ln for v in n])
    return out


def ramp(m, x0, z0, x1, z1, a, b):
    """Ways that climb east or west are worn earth, like the rest of the trail."""
    n = x1 - x0
    at = lambda x: a + (b - a) * (x - x0) / n  # noqa: E731
    for x in range(x0, x1):
        for z in range(z0, z1):
            m.up("vb_road", [(x, at(x), z), (x, at(x), z + 1), (x + 1, at(x + 1), z + 1), (x + 1, at(x + 1), z)],
                 [(x * .5, z * .5), (x * .5, z * .5 + .5), (x * .5 + .5, z * .5 + .5), (x * .5 + .5, z * .5)])


def steps(m, L, cx0, flights=STEPS, stone=(112,)):
    """Stone treads with a log nosing, half a tile each way, and a riser under every one."""
    for x0, z0, x1, z1, axis, a, b in flights:
        if not cx0 <= x0 < cx0 + 32:
            continue
        lx0, lx1 = x0 - cx0, x1 - cx0
        if axis == "x":
            ramp(m, lx0, z0, lx1, z1, a, b)
            continue
        wide = (z1 - z0 if axis == "x" else x1 - x0) * .5
        n = x1 - x0 if axis == "x" else (z1 - z0) * 2         # flights seen from the side get broad steps, so they read as steps
        run = (x1 - x0) / n if axis == "x" else .5
        lip = .10
        tread, riser, string = ("vb_sandstone", "vb_rock", "vb_sandstone") if x0 in stone else ("vb_step", "vb_bark", "vb_bark")      # dressed stone on the way down to town
        for k in ((z0,) if axis == "x" else (lx0, lx1)):       # a timber string along each side, but never in front of the step ends
            pts = [(lx0, a + .13, k), (lx1, b + .13, k)] if axis == "x" else [(k, a + .13, z0), (k, b + .13, z1)]
            m.beam(string, *pts, .09)
        for i in range(n + 1):
            h = a + (b - a) * (i + .5) / n                     # the tread, half a riser off the ramp people walk on
            top, low = (h, h - (b - a) / n) if b > a else (h - (b - a) / n, h)
            if i == 0:
                low, top = (a, h) if b > a else (h, a)
            elif i == n:
                low, top = (h - (b - a) / n, b) if b > a else (b, h - (b - a) / n)
            p = (lx0 if axis == "x" else z0) + i * run
            heel = (.98, .02) if b > a else (.02, .98)
            up_side = 1 if b > a else -1                       # which side of the riser is higher
            if axis == "x":
                m.face("vb_bark", [(p, top, z0), (p, low, z0), (p, low, z1), (p, top, z1)], [(0, 0), (0, .16), (wide, .16), (wide, 0)], (-up_side, 0, 0))
                if i < n:
                    hi_side, r = p + run if b > a else p, run
                    m.up("vb_step", [(p, h, z0), (p, h, z1), (p + r, h, z1), (p + r, h, z0)], [(0, heel[0]), (wide, heel[0]), (wide, heel[1]), (0, heel[1])])
                    d = -.24 if b > a else .24                        # shade under the next step up
                    m.up("vb_shade", [(hi_side, h + .02, z0), (hi_side, h + .02, z1), (hi_side + d, h + .02, z1), (hi_side + d, h + .02, z0)], [(0, 0), (0, 1), (1, 1), (1, 0)])
                    f = z1 + .05                                      # the end of the step: a pale slab on dressed stone
                    m.up("vb_step", [(p, h, z1), (p, h, f), (p + r, h, f), (p + r, h, z1)], [(0, .9), (0, .98), (.5, .98), (.5, .9)])
                    m.face("vb_step", [(p, h, f), (p, h - .14, f), (p + r, h - .14, f), (p + r, h, f)], [(0, .84), (0, .98), (.5, .98), (.5, .84)], (0, 0, 1))
                    m.face("vb_sandstone", [(p, h - .14, f - .02), (p, h - .72, f - .02), (p + r, h - .72, f - .02), (p + r, h - .14, f - .02)], [(0, 0), (0, .29), (.5, .29), (.5, 0)], (0, 0, 1))
            else:
                e = (p, p + lip) if up_side > 0 else (p - lip, p)
                m.face(riser, [(lx0, top, p), (lx0, low, p), (lx1, low, p), (lx1, top, p)], [(0, 0), (0, .16), (wide, .16), (wide, 0)], (0, 0, -up_side))
                front = p - .035 * up_side
                m.face("vb_step", [(lx0, top, front), (lx0, top - .09, front), (lx1, top - .09, front), (lx1, top, front)], [(0, .86), (0, .98), (wide, .98), (wide, .86)], (0, 0, -up_side))
                m.up("vb_step", [(lx0, top, min(p, front)), (lx0, top, max(p, front)), (lx1, top, max(p, front)), (lx1, top, min(p, front))], [(0, .9), (0, .98), (wide, .98), (wide, .9)])
                if i < n:
                    m.up(tread, [(lx0, h, p), (lx0, h, p + .5), (lx1, h, p + .5), (lx1, h, p)], [(0, heel[0]), (0, heel[1]), (wide, heel[1]), (wide, heel[0])])
                    for xx, d in ((lx0, -1), (lx1, 1)):
                        m.face("vb_step", [(xx, h, p), (xx, h - .45, p), (xx, h - .45, p + .5), (xx, h, p + .5)], [(0, 0), (0, .2), (.25, .2), (.25, 0)], (d, 0, 0))


RIDGE = 2.2                     # the bluff steps up once more beyond the edge of the map, and hides what lies past it


def north(m, cx0):
    """The bluff runs on past the north edge of the map, and the river comes down through it."""
    for x in range(cx0 + (4 if cx0 == 0 else 0), cx0 + 32):
        lx, h = x - cx0, skirt(x)
        if 44 <= x < 49:
            m.flat("vb_stream", lx, -15.5, lx + 1, 0, 10.4, (lx * .25, 0, lx * .25 + .25, 6.5))
        else:
            m.flat("vb_sod", lx, -6, lx + 1, 0, h, (lx * .25, 0, lx * .25 + .25, 1.5))
            m.flat("vb_sod", lx, -15.5, lx + 1, -6, h + RIDGE, (lx * .25, 0, lx * .25 + .25, 2.375))
            m.rock("vb_rock", [(lx, h + RIDGE, -6), (lx, h - .1, -6), (lx + 1, h - .1, -6), (lx + 1, h + RIDGE, -6)],
                   [(lx * .25, 0), (lx * .25, RIDGE * .5), (lx * .25 + .25, RIDGE * .5), (lx * .25 + .25, 0)], out=(0, 1))
        for nx, d in ((x - 1, -1), (x + 1, 1)):
            low = 0.5 if nx < 4 else 10.4 if 44 <= nx < 49 else skirt(nx)
            if (44 <= x < 49) or h - low < .1:
                continue
            ex = lx if d < 0 else lx + 1
            for z0, z1, up in ((-6, 0, 0), (-10.5, -6, RIDGE), (-15.5, -10.5, RIDGE)):
                top, bot = h + up, low + (0 if nx < 4 or 44 <= nx < 49 else up) - .1
                n = (z1 - z0) * .25
                m.rock("vb_rock", [(ex, top, z0), (ex, bot, z0), (ex, bot, z1), (ex, top, z1)], [(0, 0), (0, (top - bot) * .5), (n, (top - bot) * .5), (n, 0)], out=(d, 0))


def east(m, L):
    """The bluff falls away to Floaroma at the map's east edge. Seen from the town, this is the wall on its west side."""
    from vb_mesh import noise
    foot = -1.1                                       # Floaroma's lawn is drawn one tile below the height people walk at
    top = lambda z: skirt(127) + (RIDGE if z < -6 else 0) if z < 0 else max(L.h[min(31, z)][127])  # noqa: E731
    def lean(z, y):                                   # depends on the height alone, so neighbours of different heights meet
        f = max(0.0, (4.8 - y) / (4.8 - foot))
        return 32 + .34 * f + .20 * math.sin(math.pi * f) * (.4 + noise(z * .8, y * .5, 97))

    for z in range(-15, 32):
        if 16 <= z <= 21:
            continue                                  # the gatehouse comes through the cliff here (vb_dress.town_gate)
        h, K = top(z), 5
        for j in range(K):
            y0, y1 = (h + (foot - h) * k / K for k in (j, j + 1))
            m.rock("vb_rock_s" if j == 2 else "vb_rock_b" if j > 2 else "vb_rock", [(lean(z + 1, y0), y0, z + 1), (lean(z + 1, y1), y1, z + 1), (lean(z, y1), y1, z), (lean(z, y0), y0, z)],
                   [(z * .25 + .25, -y0 * .5), (z * .25 + .25, -y1 * .5), (z * .25, -y1 * .5), (z * .25, -y0 * .5)], out=(1, 0))
        m.up("vb_lip", [(31.8, h + .03, z), (32.18, h - .4, z), (32.18, h - .4, z + 1), (31.8, h + .03, z + 1)], [(z * .25, .02), (z * .25, .98), (z * .25 + .25, .98), (z * .25 + .25, .02)])
        m.up("vb_shade", [(32.3, foot + .12, z), (32.8, foot + .12, z), (32.8, foot + .12, z + 1), (32.3, foot + .12, z + 1)], [(.5, .95), (.5, .52), (.5, .52), (.5, .95)])


def permissions(L, cx0):
    grid = []
    for z in range(32):
        row = []
        for x in range(cx0, cx0 + 32):
            row.append(WARPS[x, z] if (x, z) in WARPS else 0x803B if L.kind[z][x] == "hop" else G5.TILE_WATER if L.surf[z][x] == "sea" else
                       G5.TILE_BLOCKED if not L.walk[z][x] else G5.TILE_TALL_GRASS if (x, z) in L.grass else G5.TILE_WALKABLE)
        grid.append(row)
    return grid


STAND = 1.0                     # drawn height 0 is world height 16, one tile up, and collision counts from world height 0


def plates(L, cx0):
    grid, slopes = [[None] * 32 for _ in range(32)], []
    for lx, z in tiles(0, 0, 32, 32):
        c = L.h[z][cx0 + lx]
        if L.kind[z][cx0 + lx] == "deck":
            grid[z][lx] = L.deck + STAND
        elif len(set(c)) == 1 or L.kind[z][cx0 + lx] == "bank":
            grid[z][lx] = max(c) + STAND
    slanted = STEPS + [(x0, z, x1, z + 1, "z", a, b) for x0, x1, z, a, b in HOPS] + [(x0, z0, x1, z1, "z", a, b) for x0, z0, x1, z1, a, b in BEACH]
    for x0, z0, x1, z1, axis, a, b in slanted:
        if cx0 <= x0 < cx0 + 32:
            assert x1 <= cx0 + 32, ("a slope crosses a chunk", x0)
            slopes.append((sloped_x_plate if axis == "x" else sloped_z_plate)(float(x0 - cx0), float(z0), float(x1 - cx0), float(z1), a + STAND, b + STAND))
    return G5.build_bdhc_from_grid(grid, slopes)


def build(dressed=True, quiet=False):
    texset, defs, anims, vram = vb_tex.pack()
    dress = Dresser(Land())
    L = Land(dress.solid if dressed else {t for t in dress.solid if 104 <= t[0] < 111 and 3 <= t[1] < 7})
    dress.L = L
    surface = Surface(L)
    out = {}
    for mid, cx0, name in CHUNKS:
        m = Mesh(defs)
        surface.draw(m, cx0)
        steps(m, L, cx0)
        north(m, cx0)
        if cx0 == 96:
            east(m, L)
        if dressed:
            dress.draw(m, mid, cx0)
        else:
            from vb_dress import landmarks
            landmarks(m, mid)
        if SIZES:
            print(mid, sorted(((len(p["tris"]) + len(p["quads"]), k) for k, p in m.parts.items()), reverse=True)[:12])
        bmd = m.build_bmd(name, (0, 0))
        assert len(bmd) <= LIMIT, f"MAP_{mid} model is {len(bmd)} bytes"
        bdhc = plates(L, cx0)
        assert len(bdhc) <= 0x9000, f"MAP_{mid} collision is {len(bdhc)} bytes"
        out[G5.OUT_MAPS / f"map_data_{mid:03d}.bin"] = mapdata.pack(G5.pack_perms(permissions(L, cx0)), mapdata.write_props([]), bmd, bdhc)
        if not quiet:
            print(f"  MAP_{mid}: model {len(bmd)} of {LIMIT} bytes")
    events = json.loads(G5.EVENTS_PATH.read_text())
    events["object_events"] = [o for o in events["object_events"] if o["id"] not in DROPPED]
    for o in events["object_events"]:
        if o["id"] in EVENTS:
            x, z, face, move = EVENTS[o["id"]]
            o["x"], o["z"] = x + OX, z + OZ
            if face:
                o["initial_dir"], o["movement_type"] = face, move
    out[G5.EVENTS_PATH] = (json.dumps(events, indent=4) + "\n").encode()
    out[G5.OUT_TEXSET] = texset
    out[G5.ANIMATIONS] = G5.field_animations(anims)
    return L, out, events, vram, dress


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--print", action="store_true", dest="show")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--blockout", action="store_true")
    a = ap.parse_args()
    L, out, events, vram, dress = build(not a.blockout)
    if a.show:
        L.show()
    path, n = verify(L, events)
    levels = [L.level(*t) for t in path]
    print(f"{len(path) - 1} steps from tower to gate, heights {min(levels):g} to {max(levels):g}, {n} reachable tiles, {len(L.grass)} grass, "
          f"{len(dress.trees)} trees, textures {vram} bytes")
    if a.check:
        stale = [p.name for p, d in out.items() if p.read_bytes() != d]
        assert not stale, f"out of date: {stale}"
        print("shipped files match the source")
    elif not a.show:
        for p, d in out.items():
            p.write_bytes(d)
        print("wrote", ", ".join(p.name for p in out))


if __name__ == "__main__":
    main()
