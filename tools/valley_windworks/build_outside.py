#!/usr/bin/env python3
"""Builds the Valley Windworks outside (MAP_036, 692, 693 and 694), where every outside piece gets assembled.

  ~/.venvs/desmume/bin/python tools/valley_windworks/build_outside.py              # write chunks, textures and animations
  ~/.venvs/desmume/bin/python tools/valley_windworks/build_outside.py --blockout   # the shape alone, with the station and turbines for scale
  ~/.venvs/desmume/bin/python tools/valley_windworks/build_outside.py --print      # layout and height maps
  ~/.venvs/desmume/bin/python tools/valley_windworks/build_outside.py --check      # shipped files match this source

outside_land.py is the shape and tools/verity_bluffs/vb_mesh.py draws it. wetland.py paints the ground and
the water, station.py builds the station, and turbines.py provides bridges and boardwalks when it's there;
plain planks and steel stand in until then. Trees and the rest of the dressing stay off while the owner
judges the shape -- DRESSED is the switch, and --blockout turns the same step off either way.

Textures are appended to map_texture_set_008 as it's committed, because the whole region shares that set.
Only the ww_o animations in fldtanime.narc belong to this builder.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np

import kit
import outside_land as OL
import outside_dress
import plan

ROOT = kit.ROOT
sys.path.insert(0, str(ROOT / "tools/verity_bluffs"))
import build_route as R  # noqa: E402
from build_canalave import flat_plate, sloped_z_plate  # noqa: E402
from build_route import G5, mapdata, sloped_x_plate  # noqa: E402
from vb_mesh import Surface, noise  # noqa: E402

try:
    import station
except ImportError:
    station = None
try:
    import turbines
except ImportError:
    turbines = None
try:
    import wetland
except ImportError:
    wetland = None

DATA = ROOT / "res/field/mapmodels/data"
TEXSET = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_008.nsbtx"
DRESSED = True                  # the owner approved the shape, so the planting is on
STAND = 1.0                     # drawn height 0 is world height 16; collision counts from world height 0
CHUNKS = [("MAP_692", 692, 0, 0), ("MAP_693", 693, 32, 0), ("MAP_036", 36, 0, 32), ("MAP_694", 694, 32, 32)]
NAMES = {
    "vb_sod": "ww_wmeadow", "vb_sod_mix": "ww_wlawn", "vb_sod_aut": "ww_wmeadow", "vb_road": "ww_wtrail",
    "vb_cobble": "ww_wcobble", "vb_sand": "ww_wmud", "vb_rock": "ww_wrock", "vb_rock_b": "ww_wrockfoot",
    "vb_rock_s": "ww_wrocktop", "vb_lip": "ww_wlip", "vb_lip_mix": "ww_wlip", "vb_lip_aut": "ww_wlip",
    "vb_turf": "ww_turf", "vb_turf_mix": "ww_turf", "vb_turf_aut": "ww_turf", "vb_shade": "ww_shade",
    "vb_surf": "ww_ofoam", "vb_stream": "ww_oriver", "vb_void": "ww_oriver", "vb_step": "ww_tread",
    "vb_bark": "ww_riser", "vb_sandstone": "ww_wcobble",
}
ROCKY = {"ww_wrock", "ww_wrockfoot", "ww_wrocktop"}
LEVEL = {"ww_wtrail", "ww_wlip", "ww_turf", "ww_ofoam", "ww_wmeadow", "ww_wlawn", "criff", "criffp2",
         "ngrass", "nsand", "sea"}
# The neighbours' own pictures, already in the shared set. kit.pack guesses palettes by name and gets
# these wrong (criffp wants the criff palette, ngrass wants grass), so they're named outright here.
STOCK = {"criff": ("criff", 16), "criffp": ("criff", 32), "criffp2": ("criff2", 32), "ngrass": ("grass", 16),
         "nsand": ("sandset", 16), "sea": ("sea", 16)}


def rocky(x, z):
    """Ground that belongs to a neighbour's mountain rather than to our terraces.

    West it's Route 205's purple cliff and the spurs it runs into the valley; east it's the bluff
    breaking down to Route 206's plateau. The ochre terraces stand inside both lines."""
    return (x < 4 or (20 <= z < 33 and x < 7) or (33 <= z < 47 and x < 15) or (z >= 55 and x < 8)
            or x >= 59 or (z >= 38 and x >= 57) or (z >= 47 and x >= 53))


def lawn_edge(z):
    """Where Route 205's lawn gives way to ours: round the meadow mound, never across open ground."""
    return {49: 11.5, 50: 9.0, 51: 10.0, 52: 7.5, 53: 8.5, 54: 7.0, 55: 8.0, 56: 7.5, 57: 10.0, 58: 9.0}.get(int(z), 0.0)
WET = ["ww_wlawn", "ww_wmeadow", "ww_wtrail", "ww_wlip", "ww_wrock", "ww_wrocktop", "ww_wrockfoot", "ww_wmud",
       "ww_wcobble", "ww_ostill", "ww_oriver", "ww_oriverin", "ww_ofoam", "ww_ofalls", "ww_ofallfoam", "ww_wtall"]


# ---------------------------------------------------------------- our own small textures

def _noise(h, w, cy, cx, seed):
    rng = np.random.RandomState(seed)
    g = rng.uniform(-1, 1, (cy, cx))
    yy, xx = np.mgrid[:h, :w]
    fy, fx = yy / h * cy, xx / w * cx
    iy, ix = np.floor(fy).astype(int) % cy, np.floor(fx).astype(int) % cx
    ty, tx = fy - np.floor(fy), fx - np.floor(fx)
    ty, tx = ty * ty * (3 - 2 * ty), tx * tx * (3 - 2 * tx)
    a = g[iy, ix] * (1 - tx) + g[iy, (ix + 1) % cx] * tx
    b = g[(iy + 1) % cy, ix] * (1 - tx) + g[(iy + 1) % cy, (ix + 1) % cx] * tx
    return a * (1 - ty) + b * ty


def our_textures():
    """The few pictures the mesh needs that wetland doesn't paint: a grass fringe, stone steps, planks and steel."""
    rng = np.random.RandomState(19)
    yy, xx = np.mgrid[:16, :64]
    x = np.arange(64)
    edge = 9 + 2.2 * np.sin(2 * math.pi * (x * 3 / 64 + .2)) + 1.8 * np.sin(2 * math.pi * (x * 7 / 64 + .6)) \
        + 1.2 * np.sin(2 * math.pi * (x * 13 / 64 + .1)) + .8 * np.sin(2 * math.pi * x * 23 / 64)
    turf = np.zeros((16, 64), int)
    grain = _noise(16, 64, 4, 16, 21) + _noise(16, 64, 8, 32, 22) * .6
    for i in range(64):
        e = int(np.clip(edge[i], 3, 15))
        turf[:e, i] = np.clip(np.round(6 + grain[:e, i]), 4, 8)
        turf[e - 1, i] = 3
    for _ in range(150):                     # blades reaching out over the trail
        i, j = rng.randint(64), rng.randint(2, 13)
        turf[max(0, j - 2):j, i] = [5, 7, 8][rng.randint(3)] if turf[j - 1, i] else turf[max(0, j - 2):j, i]

    def stone(base, seed, joints=True):
        yy, xx = np.mgrid[:32, :32]
        g = _noise(32, 32, 4, 4, seed) * .7 + _noise(32, 32, 8, 8, seed + 1) * .5
        img = np.clip(np.round(base + g - 1.6 * np.clip(1 - yy / 8, 0, 1) + (yy > 26)), 2, 9).astype(int)
        if joints:
            img = np.where(xx % 32 == 0, 2, img)
        img[rng.randint(3, 29, 18), rng.randint(3, 29, 18)] = 3
        return img

    yy, xx = np.mgrid[:32, :64]
    wood = 5.4 + _noise(32, 64, 4, 16, 31) * .8 + np.sin(yy * 1.7 + _noise(32, 64, 2, 8, 32) * 3) * .7
    plank = np.clip(np.round(wood + (xx % 16) * .12), 2, 9).astype(int)
    plank = np.where(xx % 16 == 0, 1, np.where(xx % 16 == 1, 8, plank))
    plank = np.where((xx % 16 == 4) & (yy % 16 == 3), 2, plank)
    timber = np.clip(np.round(3.8 + _noise(32, 32, 8, 4, 35) + np.sin(np.mgrid[:32, :32][1] * 1.3) * .8), 1, 7).astype(int)
    yy, xx = np.mgrid[:32, :32]
    steel = np.clip(np.round(5.2 + _noise(32, 32, 4, 4, 37) * .5 + (yy < 4) * 1.5 - (yy > 27) * 1.5), 2, 9).astype(int)
    steel = np.where((xx % 16 == 0) | (yy == 0), 2, steel)
    steel = np.where((xx % 16 == 3) & ((yy == 5) | (yy == 26)), 8, steel)
    # Route 205's river becoming ours, over sixteen tiles and without any sky in it. The neighbours'
    # sea came back with Platinum's bold diagonal stripes when the shared ground was repainted
    # (tools/cities/ground.py), so the blend starts as that sea -- same angle, same 16-texel period,
    # same colours -- and lets the stripe contrast drain away as our streaks take over. Recolouring
    # the old blend couldn't have fixed it, because its ripples ran the wrong way and it carried only
    # four texels a tile. At 256 wide it's 16 a tile, like the sea beside it, and the southeast
    # stream gets the same picture backwards for free.
    yy, xx = np.mgrid[:32, :256].astype(float)
    depth = _noise(32, 256, 3, 16, 121) + _noise(32, 256, 6, 32, 122) * .5
    streak = _noise(32, 256, 10, 12, 123) + _noise(32, 256, 16, 24, 124) * .4
    blend = []
    for f in range(8):
        k = np.clip((xx / 256 - .06) / .82, 0, 1)
        k = k * k * (3 - 2 * k)
        stripes = np.sin(2 * math.pi * ((xx - yy - 2 * f) / 16) + depth * .7) \
            + .45 * np.sin(2 * math.pi * ((xx - yy - 2 * f) / 8))
        sea = 2.6 + stripes * 1.9 + depth * .4
        river = 6.2 + depth * .8 + streak * 1.1 + np.sin(2 * math.pi * ((yy - 4 * f) / 13 + xx / 90)) * .35
        img = np.clip(np.round(sea * (1 - k) + river * k), 0, 11).astype(int)
        blend.append(img)
    lamp = np.full((16, 16), 5, int); lamp[2:14, 2:14] = 7; lamp[5:11, 5:11] = 8
    notice = np.full((32, 32), 2, int); notice[3:29, 3:29] = 6; notice[6:14, 6:15] = 8; notice[6:14, 18:26] = 7; notice[17:26, 6:26] = 8
    return {
        "ww_refl": kit.tex(np.array([[1 + 8 * int(10 * max(0, 1 - ((i-15.5)/16)**2 - ((j-15.5)/16)**2)) for j in range(32)] for i in range(32)]),
                           "1d3a4a 24485c 2c566e", "soft"),
        "ww_lamp": kit.tex(lamp, "2a2f36 4a4238 7a5c2e a87e36 d8a83e f0c85a f8dc82 fceca8 fff6c8", lit=False),
        "ww_notice": kit.tex(notice, "2d1e10 422c18 54391f 785430 9a7346 b99365 d8c8a8 e8ddc0 f4ecd4"),
        "ww_oblend": kit.tex(blend[0], "2973b4 2e7eb8 3386bc 3d90c2 4a9ccd 5aa4d5 67aed8 73b4de 7fc0e0 8bcde6 a5dbe9 c5e6ee",
                             frames=blend, ticks=5),
        "ww_turf": kit.tex(turf, "000000 2c5a2e 3a7038 417f3e 508f46 5f9f4e 6cad57 7aba61 8ac76e 9bd47e", "cut"),
        "ww_shade": kit.tex(np.full((8, 8), 1), "1d2c20 1d2c20", alpha=13),
        "ww_tread": kit.tex(stone(6.6, 23), "453a34 5c4f47 73645c 8b7b70 a39386 baaa9c cfc2b2 e2d8c8 f0e8da faf4e8"),
        "ww_riser": kit.tex(stone(4.6, 27), "332a26 453a34 5c4f47 73645c 8b7b70 a39386 baaa9c cfc2b2"),
        "ww_plank": kit.tex(plank, "2d1e10 422c18 54391f 664627 785430 89633a 9a7346 aa8354 b99365 c7a477 d5b68b"),
        "ww_timber": kit.tex(timber, "241710 33200f 472d15 5c3b1c 714a24 87602f 9e763d b68d50"),
        "ww_steel": kit.tex(steel, "232b36 33404e 46536a 5d6d80 76869a 93a2b2 b2bec8 d0d8de e8eef0 f6f8f8"),
    }


def collect_textures():
    out = our_textures()
    if wetland:
        wet = wetland.textures()
        out.update({k: wet[k] for k in WET if k in wet})
        if DRESSED:
            out.update(wet)
    else:                                    # plain water and ground if wetland isn't there yet
        yy, xx = np.mgrid[:64, :64]
        frames = []
        for f in range(8):
            v = 4 + np.sin(2 * math.pi * (yy / 16 - f / 8) + _noise(64, 64, 6, 6, 41) * 2) * 1.4 + _noise(64, 64, 12, 12, 42)
            frames.append(np.clip(np.round(v), 1, 8).astype(int))
        pal = "226d99 2c7fae 3690bc 429ec4 53aacc 6ab6d0 84c2d2 9cccd2 b0d8d4"
        grass = np.clip(np.round(5.5 + _noise(64, 64, 6, 6, 43) + _noise(64, 64, 16, 16, 44) * .6), 3, 8).astype(int)
        for name in ("ww_oriver", "ww_ostill", "ww_oriverin", "ww_ofalls"):
            out[name] = kit.tex(frames[0], pal, frames=frames, ticks=5)
        for name in ("ww_ofoam", "ww_ofallfoam"):
            out[name] = kit.tex(np.where(yy[:16] < 6, 5, 0), "000000 348cc6 54b4da 8ccede b4e2e2 dcefe8", "cut",
                                frames=[np.where(yy[:16] < 5 + f % 3, 5, 0) for f in range(8)], ticks=5)
        for name, p in (("ww_wmeadow", "417f3e 508f46 5f9f4e 6cad57 7aba61 8ac76e 9bd47e afdf94 c4eaae"),
                        ("ww_wlawn", "4a8f42 5a9f4a 6aaf54 79bd5e 88c968 97d374 a8dd84 bce79c d2f0b8"),
                        ("ww_wtrail", "9a7a48 b2925c c6a86e d8bc82 e6cc96 f0d9a8 f7e6bc fdf1d2"),
                        ("ww_wrock", "5a4522 6f562a 846833 997a3f ae8c4c c29e5c d4b06e e4c284 f0d49e"),
                        ("ww_wmud", "3a2c18 4e3c22 63502e 78643c 8d7a4c a08c5c b09c70"),
                        ("ww_wcobble", "4c463c 60584c 756c5e 8b8172 a2988a b7aea0 cabfae dcd2c0")):
            out[name] = kit.tex(grass, p)
        out["ww_wrocktop"] = out["ww_wrockfoot"] = out["ww_wrock"]
        out["ww_wlip"] = out["ww_turf"]
        out["ww_wtall"] = out["ww_turf"]
    if station:
        out.update(station.textures())
    if turbines and hasattr(turbines, "land_textures"):
        out.update(turbines.land_textures())
    return out


# ---------------------------------------------------------------- the mesh

class Mesh(R.Mesh):
    """build_route's mesh in our colours. x comes from the chunk's west edge and z from the top of the valley."""

    def __init__(self, defs, L, cx0, cz0):
        super().__init__(list(defs.values()))
        self.L, self.cx0, self.cz0 = L, cx0, cz0
        self.extra = []              # finished meshes from kit.Piece models, normals and all
        self.painting = False        # true while vb_mesh draws the land, so its faces can change hands

    def _repaint(self, mat, pts, uvs):
        """A face of the shared surface in the colours of the place it actually lies in.

        vb_mesh knows about grass, rock and trail, but not about whose mountain a cliff is. Rather
        than fork it, the faces it emits get looked at here: neighbours' rock keeps their own cliff
        and cliff-top pictures (and loses our grass lip, since their cliff has its own), and the
        meadow starts as Route 205's lawn and brown path until the mound."""
        x = sum(q[0] for q in pts) / len(pts) + self.cx0
        z = sum(q[2] for q in pts) / len(pts)
        if mat == "vb_shade" and (x < 9 or (x < 20 and z >= 45)):
            return None, uvs
        if mat in ("vb_shade", "vb_lip", "vb_lip_mix", "vb_turf", "vb_turf_mix") and any(
                x0 - 3 <= x <= x1 + 3 and z0 - 1.5 <= z <= z1 + 1.5 for (x0, z0, x1, z1), *_ in OL.HOPS):
            return None, uvs        # cliff shade and lips would draw the ledges' tile seams back on
        plan_uv = lambda r: [((q[0] + self.cx0) * r, q[2] * r) for q in pts]  # noqa: E731
        if mat in ("vb_rock", "vb_rock_b", "vb_rock_s") and ((2.5 <= x < 7 and z < 47) or (5.5 <= x < 9 and z >= 47) or (57 <= x < 60 or (54.5 <= x < 60 and z >= 42))):
            return "ww_wlawn", [((q[0] + self.cx0) * .125, (q[2] + q[1]) * .125) for q in pts]
        if mat in ("vb_rock", "vb_rock_b", "vb_rock_s") and rocky(x, z):
            v0 = min(v for _, v in uvs)      # the stone only, since its pale cap would stripe every course
            return "criffp", [(u * 2, .32 + (v - v0) * .55) for u, v in uvs]
        if mat == "vb_lip_mix" and rocky(x, z):
            return None, uvs
        if mat == "vb_sod_mix" and rocky(x, z):
            # Bare cliff-top only on the ledges nearest the neighbours. Broad spur tops keep their
            # grass, as Route 205's own steps do, or the foothills turn into a paved plaza.
            if x >= 53 and z >= 42:         # over the southeast stream: rock, with one grassy top
                return (mat, uvs) if 54 <= x < 58 and 47 <= z < 52 else ("criff", plan_uv(1.0))
            west = 3.0 + 1.4 * math.sin(z * .45) + .7 * math.sin(z * 1.3)
            if x < west or x >= 60.5 + math.sin(z * .5):
                return ("criffp2", plan_uv(.5)) if x >= 61 and z >= 47 else ("criff", plan_uv(1.0))
        if mat in ("vb_sod", "vb_sod_mix") and x < 7 and 42 <= z < 59 and not rocky(x, z):
            return "ngrass", plan_uv(1.0)
        if mat in ("vb_sod", "vb_road") and 49 <= z < 59:
            edge = lawn_edge(z) + (2.5 if mat == "vb_road" else 0.0)
            if x < edge:
                return ("nsand" if mat == "vb_road" else "ngrass"), plan_uv(1.0)
        return mat, uvs

    def quad(self, mat, a, b, c, d, uv):
        pts = (a, b, c, d)
        if self.painting and mat in ("vb_sod", "vb_sod_mix", "vb_road"):
            xs, zs = [q[0] for q in pts], [q[2] for q in pts]
            if max(xs) - min(xs) > 1.01 and len({round(q[1], 4) for q in pts}) == 1 and len(set(zs)) == 2:
                # A merged run of plain tiles could cross from one map's ground into the other's.
                r, y = (.5 if mat == "vb_road" else .25), pts[0][1]
                z0, z1 = min(zs), max(zs)
                n = min(xs)
                while n < max(xs) - .01:
                    e = min(max(xs), math.floor(n) + 1.0)
                    self.quad(mat, (n, y, z0), (n, y, z1), (e, y, z1), (e, y, z0),
                              [(n * r, z0 * r), (n * r, z1 * r), (e * r, z1 * r), (e * r, z0 * r)])
                    n = e
                return
        if self.painting:
            mat, uv = self._repaint(mat, pts, uv)
            if mat is None:
                return
        super().quad(mat, a, b, c, d, uv)

    def tri(self, mat, a, b, c, uv):
        if self.painting:
            mat, uv = self._repaint(mat, (a, b, c), uv)
            if mat is None:
                return
        super().tri(mat, a, b, c, uv)

    def _part(self, mat):
        return super()._part(NAMES.get(mat, mat))

    def _add(self, p, verts, uvs):
        du, dv = (math.floor(min(t[k] for t in uvs)) for k in (0, 1))
        return super()._add(p, [(v[0], v[1], v[2] - self.cz0) for v in verts], [(u - du, v - dv) for u, v in uvs])

    def here(self, x, z):
        return self.cx0 <= x < self.cx0 + 32 and self.cz0 <= z < self.cz0 + 32

    def X(self, x):
        return x - self.cx0

    def piece(self, draw, x, y, z, clip=False, bend=None):
        """A kit.Piece model (the station, a bridge) placed at plan x, drawn y, plan z.

        clip keeps the faces whose middle lies in this chunk, which is how a bridge that crosses a chunk
        edge gets drawn once. bend lifts every corner by a function of plan x."""
        p = kit.Piece(self.defs)
        with p.at(x - self.cx0, y, z - self.cz0):
            draw(p)
        meshes = p.meshes()
        if bend:
            for me in meshes:
                me["positions"] = [(a, b + bend(a + self.cx0), c) for a, b, c in me["positions"]]
        if clip:
            for me in meshes:
                for key in ("quads", "tris"):
                    me[key] = [f for f in me[key]
                               if 0 <= sum(me["positions"][i][0] for i in f) / len(f) < 32
                               and 0 <= sum(me["positions"][i][2] for i in f) / len(f) < 32]
            meshes = [me for me in meshes if me["quads"] or me["tris"]]
        self.extra += meshes
        return p

    def triangles(self):
        return sum(2 * len(p["quads"]) + len(p["tris"]) for p in self.parts.values()) + \
            sum(2 * len(p["quads"]) + len(p["tris"]) for p in self.extra)

    def build_bmd(self, name, cell):
        used, meshes, seen = [], [], set()
        for mat, p in self.parts.items():
            if not p["tris"] and not p["quads"]:
                continue
            d = dict(self.defs[mat])
            used.append(d)
            seen.add(mat)
            me = {"name": mat, "material": mat, **p}
            if d.get("polygon_attr", {}).get("lights", 1) == 0:
                me["colors"] = [[255, 255, 255]] * len(p["positions"])
            elif mat in ROCKY or mat == "criffp":
                # Ochre rock needs the sky: tipping the normals up is what the reference's cliffs do.
                me["normals"] = []
                for n in R.smooth(p):
                    v = (n[0], n[1] + .35, n[2])
                    ln = math.hypot(*v) or 1
                    me["normals"].append([c / ln for c in v])
            elif mat in LEVEL:
                me["normals"] = [[0.0, 1.0, 0.0]] * len(p["positions"])
            meshes.append(me)
        for me in self.extra:
            if me["material"] not in seen:
                used.append(dict(self.defs[me["material"]]))
                seen.add(me["material"])
            meshes.append(me)
        return G5.nsbmd.build_bmd([G5.nsbmd.mesh_to_model({"name": name, "materials": used, "meshes": meshes}, cell)])


class ValleySurface(Surface):
    """vb_mesh's organic surface, with our water: a still pool, a river, and Route 205's blue blending in."""

    def _water(self, m, cx0):
        L = self.L
        for z in self.rows:
            for x in range(cx0, cx0 + 32):
                near = [(a, b) for a, b in ((x, z), (x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1))
                        if 0 <= a < L.W and 0 <= b < L.H and L.surf[b][a] in L.WATER]
                for h in sorted({L.h[b][a][0] for a, b in near}):
                    own = L.surf[z][x] in L.WATER
                    if own and h != L.h[z][x][0] or not own and not (0 < min(L.h[z][x]) - h <= 1.0):
                        continue
                    still = h > OL.Y(0)
                    mat, r = ("ww_ostill", .125) if still else ("ww_oriver", .25)
                    lx = x - cx0
                    # The neighbours' own water, well past the joins. Route 205's runs to the bend
                    # before the island and changes over six tiles of blend; Route 206's is the same
                    # picture, so the cascades hand back to it the same way.
                    if not still and 44 <= z <= 50 and x < 2:
                        m.quad("sea", (lx, h, z), (lx, h, z + 1), (lx + 1, h, z + 1), (lx + 1, h, z),
                               [(x, z), (x, z + 1), (x + 1, z + 1), (x + 1, z)])
                    elif not still and ((44 <= z <= 50 and 2 <= x < 18) or (52 <= z <= 61 and x >= 56)):
                        u = (x - 2) / 16 if z <= 50 else max(0.0, 1 - (x - 56) / 6)
                        w = 1 / 16 if z <= 50 else -1 / 6
                        m.quad("ww_oblend", (lx, h, z), (lx, h, z + 1), (lx + 1, h, z + 1), (lx + 1, h, z),
                               [(u, z * .5), (u, z * .5 + .5), (u + w, z * .5 + .5), (u + w, z * .5)])
                    else:
                        m.quad(mat, (lx, h, z), (lx, h, z + 1), (lx + 1, h, z + 1), (lx + 1, h, z),
                               [(x * r, z * r), (x * r, z * r + r), (x * r + r, z * r + r), (x * r + r, z * r)])


# ---------------------------------------------------------------- falls, decks and bridges

def falls(m, x0, x1, z, high, low, reach=1.0, rock=None):
    """A sheet of water breaking over a brink that runs east to west, with churn where it lands.

    The sheet bows out in plan and flares as it falls. Given a rock, the lower half of the middle
    strips falls back behind it, so the water plainly splits round the stone."""
    prof = [(-.7, high + .06, 0.0), (.1, high + .09, .10), (.34, high - .28, .24), (.5, high - 1.0, .38),
            (reach * .72, (high + low) / 2, .66), (reach * .92, low + (high - low) * .14, .88), (reach, low + .02, 1.0)]
    n = max(4, round((x1 - x0) * 2))
    mid = (x0 + x1) / 2
    for k in range(n):
        s, t = k / n, (k + 1) / n
        if not m.here(x0 + (x1 - x0) * (s + t) / 2, z):
            continue
        bow = lambda u: -.38 * (1 - (2 * u - 1) ** 2) + .07 * math.sin(u * 9)  # noqa: E731
        for (d0, y0, v0), (d1, y1, v1) in zip(prof, prof[1:]):
            def at(u, d, v):
                x = x0 + (x1 - x0) * u
                x = mid + (x - mid) * (1 + .16 * v)          # it spreads as it falls
                back = .4 if rock and abs(x - rock) < .75 and v > .5 else 0.0
                return x, z + d + bow(u) * (1 - v * .4) - back
            a, b = at(s, d0, v0), at(t, d0, v0)
            c, e = at(s, d1, v1), at(t, d1, v1)
            m.quad("ww_ofalls", (m.X(a[0]), y0, a[1]), (m.X(c[0]), y1, c[1]),
                   (m.X(e[0]), y1, e[1]), (m.X(b[0]), y0, b[1]),
                   [(s, v0), (s, v1), (t, v1), (t, v0)])
    if m.here((x0 + x1) / 2, z):
        # A shaded back behind the sheet and two narrower streaks in front of it, so the falls
        # have depth instead of reading as one flat curtain.
        for cx, w in ((x0 + (x1 - x0) * .3, .8), (x0 + (x1 - x0) * .72, .65)):
            for (d0, y0, v0), (d1, y1, v1) in zip(prof, prof[1:]):
                m.quad("ww_ofalls", (m.X(cx - w / 2), y0, z + d0 + .22), (m.X(cx - w / 2), y1, z + d1 + .22),
                       (m.X(cx + w / 2), y1, z + d1 + .22), (m.X(cx + w / 2), y0, z + d0 + .22),
                       [(.35, v0), (.35, v1), (.65, v1), (.65, v0)])
    if rock and m.here(rock, z + reach):
        m.piece(lambda p: wetland.rock(p, seed=7, s=1.8), rock, low - .1, z + reach + .15)
        m.piece(lambda p: wetland.rock(p, seed=9, s=1.2), rock - 1.9, low - .05, z + reach + .8)
    if m.here((x0 + x1) / 2, z):
        # A lit foam lip where the water tips over, so the brink doesn't read as a cut in the sheet.
        for i in range(12):
            a = x0 + (x1 - x0) * i / 12
            b = x0 + (x1 - x0) * (i + 1) / 12
            bow = lambda x: -.38 * (1 - (2 * (x - x0) / (x1 - x0) - 1) ** 2)  # noqa: E731
            m.up("ww_ofoam", [(m.X(a), high + .1, z - .25 + bow(a)), (m.X(a), high - .12, z + .35 + bow(a)),
                              (m.X(b), high - .12, z + .35 + bow(b)), (m.X(b), high + .1, z - .25 + bow(b))],
                 [(a * .25, .02), (a * .25, .98), (b * .25, .98), (b * .25, .02)])
        # The plunge pool: churn against the falls, then foam rings spreading into the wider basin.
        m.flat("ww_ofallfoam", m.X(x0 - .6), z + reach - .5, m.X(x1 + .6), z + reach + 2.2, low + .035,
               (0, 0, (x1 - x0 + 1.2) / 2, 1))
        for j, (rx, rz, cz) in enumerate(((3.4, 1.5, reach + 1.6), (2.5, 1.1, reach + 2.6), (1.6, .8, reach + 3.6))):
            y = low + .045 - j * .006
            outer = [(mid + rx * math.cos(t), z + cz + rz * math.sin(t)) for t in [math.pi * q / 8 for q in range(9)]]
            inner = [(mid + (rx - .45) * math.cos(t), z + cz + (rz - .3) * math.sin(t)) for t in [math.pi * q / 8 for q in range(9)]]
            for a, b, c, e in zip(outer, outer[1:], inner[1:], inner):
                m.up("ww_ofoam", [(m.X(a[0]), y, a[1]), (m.X(b[0]), y, b[1]), (m.X(c[0]), y, c[1]), (m.X(e[0]), y, e[1])],
                     [(a[0] * .25, .02), (b[0] * .25, .02), (c[0] * .25, .98), (e[0] * .25, .98)])


def falls_east(m, x, z0, z1, high, low, reach=.9):
    """The same sheet turned round, for the pool's outlet and the cascades."""
    prof = [(-.6, high + .06, 0.0), (.1, high + .09, .12), (.36, high - .4, .3), (.55, (high + low) / 2 + .4, .58),
            (reach * .9, low + (high - low) * .12, .88), (reach, low + .02, 1.0)]
    n = max(2, round(z1 - z0))
    for k in range(n):
        s, t = k / n, (k + 1) / n
        a, b = z0 + (z1 - z0) * s, z0 + (z1 - z0) * t
        if not m.here(x, (a + b) / 2):
            continue
        for (d0, y0, v0), (d1, y1, v1) in zip(prof, prof[1:]):
            m.face("ww_ofalls", [(m.X(x + d0), y0, a), (m.X(x + d1), y1, a), (m.X(x + d1), y1, b), (m.X(x + d0), y0, b)],
                   [(s * (z1 - z0) / 2, v0), (s * (z1 - z0) / 2, v1), (t * (z1 - z0) / 2, v1), (t * (z1 - z0) / 2, v0)], (1, .1, 0))
    if m.here(x, (z0 + z1) / 2):
        m.flat("ww_ofallfoam", m.X(x + reach - .4), z0 - .3, m.X(x + reach + 1.8), z1 + .3, low + .035,
               (0, 0, 1, (z1 - z0) / 2))


def _box(m, mat, x0, y0, z0, x1, y1, z1, u=.5, v=.5):
    m.box(mat, m.X(x0), y0, z0, m.X(x1), y1, z1, u, v)


def _deck_piece(m, name, x, y, z):
    """turbines.py's own bridge or boardwalk when it offers one, at the deck's origin."""
    draw = getattr(turbines, name, None) if turbines else None
    if draw is None:
        return False
    m.piece(draw, x, y, z)
    return True


def boardwalk(m, x0, z0, x1, z1, h):
    """Planks on posts over the marsh, a little uneven, with the water showing between the boards."""
    along_x = x1 - x0 >= z1 - z0
    n = round((x1 - x0 if along_x else z1 - z0) * 2)
    for i in range(n):
        a = (x0 if along_x else z0) + i * .5
        b = a + .5
        w = .035 * noise(i * 1.7, z0 + x0, 8)
        cx, cz = ((a + b) / 2, (z0 + z1) / 2) if along_x else ((x0 + x1) / 2, (a + b) / 2)
        if not m.here(cx, cz):
            continue
        if along_x:
            _box(m, "ww_plank", a + .04, h - .14, z0 + .06 + w, b - .04, h + .02, z1 - .06 + w, .25, 1)
        else:
            _box(m, "ww_plank", x0 + .06 + w, h - .14, a + .04, x1 - .06 + w, h + .02, b - .04, 1, .25)
    for side in (0, 1):                       # beams, and posts down into the water
        for i in range(n // 2 + 1):
            a = (x0 if along_x else z0) + i * 1.0
            px, pz = (a, z0 + .16 if side == 0 else z1 - .16) if along_x else (x0 + .16 if side == 0 else x1 - .16, a)
            if m.here(px, pz) and i % 2 == 0:
                _box(m, "ww_timber", px - .09, h - 1.1, pz - .09, px + .09, h + .34, pz + .09, .2, .6)
        a, b = (x0, x1) if along_x else (z0, z1)
        for i in range(int(b - a)):
            s, t = a + i, a + i + 1
            cx, cz = ((s + t) / 2, z0 + .16 if side == 0 else z1 - .16) if along_x else (x0 + .16 if side == 0 else x1 - .16, (s + t) / 2)
            if not m.here(cx, cz):
                continue
            if along_x:
                _box(m, "ww_timber", s, h - .22, cz - .07, t, h - .08, cz + .07, .5, .12)
                _box(m, "ww_timber", s, h + .26, cz - .05, t, h + .34, cz + .05, .5, .08)
            else:
                _box(m, "ww_timber", cx - .07, h - .22, s, cx + .07, h - .08, t, .12, .5)
                _box(m, "ww_timber", cx - .05, h + .26, s, cx + .05, h + .34, t, .08, .5)


def arch_bridge(m):
    """The stone arch over the river: a deck that climbs a tile, parapets, and daylight under the span."""
    x0, x1, z0, z1 = 26, 29, 42, 50
    height = lambda z: OL.Y(1.0 if 45 <= z <= 47 else (z - 42) / 3 if z < 45 else (50 - z) / 3)  # noqa: E731
    for i in range(16):
        a, b = z0 + i * .5, z0 + i * .5 + .5
        if not m.here(27.5, (a + b) / 2):
            continue
        ya, yb = height(a), height(b)
        m.up("ww_tread", [(m.X(x0 + .05), ya, a), (m.X(x0 + .05), yb, b), (m.X(x1 - .05), yb, b), (m.X(x1 - .05), ya, a)],
             [(0, i * .25), (0, i * .25 + .25), (1.5, i * .25 + .25), (1.5, i * .25)])
        for x in (x0 + .12, x1 - .12):        # parapets and the spandrel walls below them
            m.face("ww_wrock", [(m.X(x), ya + .52, a), (m.X(x), ya - .55, a), (m.X(x), yb - .55, b), (m.X(x), yb + .52, b)],
                   [(i * .125, 0), (i * .125, .5), (i * .125 + .125, .5), (i * .125 + .125, 0)], (-1 if x < 27 else 1, .1, 0))
            m.up("ww_tread", [(m.X(x - .14), ya + .56, a), (m.X(x - .14), yb + .56, b), (m.X(x + .14), yb + .56, b),
                              (m.X(x + .14), ya + .56, a)], [(0, i * .25), (0, i * .25 + .25), (.2, i * .25 + .25), (.2, i * .25)])
    for x in (x0 + .18, x1 - .18):            # the arch itself, sprung between two piers in the river
        pts = [(44 + 4 * i / 10, OL.Y(-.4) + 1.25 * math.sin(math.pi * i / 10)) for i in range(11)]
        for (za, ya), (zb, yb) in zip(pts, pts[1:]):
            if m.here(x, (za + zb) / 2):
                m.face("ww_wrockfoot", [(m.X(x), ya + .5, za), (m.X(x), ya, za), (m.X(x), yb, zb), (m.X(x), yb + .5, zb)],
                       [(za * .25, 0), (za * .25, .4), (zb * .25, .4), (zb * .25, 0)], (-1 if x < 27 else 1, .1, 0))
    for z in (43.6, 48.4):
        if m.here(27.5, z):
            _box(m, "ww_wrockfoot", x0 + .1, OL.Y(-1.2), z - .45, x1 - .1, OL.Y(.1), z + .45, 1, .7)


def footbridge(m):
    """The steel footbridge over the gully: cambered deck, trusses, and a shallow arch under it."""
    x0, z0, x1, z1 = plan.DECKS["footbridge"][0]
    h = lambda x: OL.Y(OL.bridge_height(x))  # noqa: E731
    for i in range(16):
        a, b = x0 + i * .5, x0 + i * .5 + .5
        if not m.here((a + b) / 2, (z0 + z1) / 2):
            continue
        m.up("ww_steel", [(m.X(a), h(a), z0 + .04), (m.X(a), h(a), z1 - .04), (m.X(b), h(b), z1 - .04), (m.X(b), h(b), z0 + .04)],
             [(i * .25, 0), (i * .25, 1), (i * .25 + .25, 1), (i * .25 + .25, 0)])
        for z in (z0 + .08, z1 - .08):
            m.face("ww_steel", [(m.X(a), h(a), z), (m.X(a), h(a) - .34, z), (m.X(b), h(b) - .34, z), (m.X(b), h(b), z)],
                   [(i * .25, 0), (i * .25, .3), (i * .25 + .25, .3), (i * .25 + .25, 0)], (0, .1, -1 if z < 18 else 1))
            m.face("ww_steel", [(m.X(a), h(a) + .95, z), (m.X(a), h(a) + .84, z), (m.X(b), h(b) + .84, z), (m.X(b), h(b) + .95, z)],
                   [(i * .25, 0), (i * .25, .12), (i * .25 + .25, .12), (i * .25 + .25, 0)], (0, .1, -1 if z < 18 else 1))
            if i % 2 == 0:                    # truss uprights and diagonals
                _box(m, "ww_steel", a - .05, h(a), z - .05, a + .05, h(a) + .95, z + .05, .1, .5)
                c = min(x1, a + 1)
                m.face("ww_steel", [(m.X(a), h(a) + .9, z), (m.X(a), h(a) + .78, z), (m.X(c), h(c) + .06, z), (m.X(c), h(c) + .18, z)],
                       [(0, 0), (0, .1), (.6, .1), (.6, 0)], (0, .1, -1 if z < 18 else 1))
    for z in (z0 + .14, z1 - .14):            # the arch under the deck, landing on the gully banks
        pts = [(31.4 + 5.2 * i / 12, OL.Y(1.2) + 2.5 * math.sin(math.pi * i / 12) ** .8) for i in range(13)]
        for (a, ya), (b, yb) in zip(pts, pts[1:]):
            if m.here((a + b) / 2, z):
                m.face("ww_steel", [(m.X(a), ya + .3, z), (m.X(a), ya, z), (m.X(b), yb, z), (m.X(b), yb + .3, z)],
                       [(a * .25, 0), (a * .25, .3), (b * .25, .3), (b * .25, 0)], (0, .1, -1 if z < 18 else 1))
    for x in (31.2, 37.0):
        if m.here(x, 18):
            _box(m, "ww_wrockfoot", x - .4, OL.Y(-.6), z0 - .2, x + .4, OL.Y(1.4), z1 + .2, .6, 1)


def decks(m):
    if turbines and hasattr(turbines, "footbridge"):
        for name, axis in (("boardwalk", "x"), ("boardwalk_east", "x"), ("boardwalk_north", "z")):
            (x0, z0, x1, z1), h = plan.DECKS[name]
            m.piece(lambda p, a=x0, b=z0, c=x1, d=z1, y=OL.Y(h), ax=axis: turbines.boardwalk(p, a, b, c, d, y, ax),
                    0, 0, 0, clip=True, bend=OL.boardwalk_height if name == "boardwalk" else None)
        m.piece(lambda p: turbines.arch_bridge(p, 26, 29, 42, 45, 47, 50, 1.0, y=OL.Y(0)), 0, 0, 0, clip=True)
        # Their footbridge is flat; bending it after drawing keeps the deck on its cambered collision.
        m.piece(lambda p: turbines.footbridge(p, 30, 38, 17, 19, OL.Y(4)), 0, 0, 0, clip=True,
                bend=lambda x: OL.bridge_height(x) - 4.0)
        return
    for name in ("boardwalk", "boardwalk_east", "boardwalk_north"):
        (x0, z0, x1, z1), h = plan.DECKS[name]
        boardwalk(m, x0, z0, x1, z1, OL.Y(h))
    arch_bridge(m)
    footbridge(m)


# ---------------------------------------------------------------- skirts and edges

def skirts(m, L):
    """The hills carry on north and south of the map. West and east need nothing drawn over them now:
    the edge heights are the neighbours' own and the rock is theirs, so the maps simply meet.

    The north uses the same peaks as the backdrop inside the map, which is what stops the skirt from
    starting a fresh set of bands at z 0. Its river bends and narrows as it leaves."""
    def north(x, z):
        centre = 35 + 2.8 * math.sin(z * .32) + .7 * math.sin(z * .9)
        wide = 2.3 + z * .045
        if abs(x + .5 - centre) < wide:
            return OL.Y(OL.UPPER), "ww_ostill"
        h = OL.north_height(x, z)
        if abs(x + .5 - centre) < wide + 1.3:
            h = min(h, 7.0)                 # cheeks either side of the channel, not a canyon wall
        return OL.Y(h), ("criff" if rocky(x, max(0, z)) else "ww_wlawn")

    if m.cz0:
        return                      # south is the broad slope's job, not a tiled skirt's
    at, rows = north, range(-16, 0)
    for z in rows:
        for x in range(m.cx0, m.cx0 + 32):
            h, mat = at(x, z)
            r = 1.0 if mat == "criff" else .125
            m.flat(mat, m.X(x), z, m.X(x + 1), z + 1, h, (x * r, z * r, x * r + r, z * r + r))
            if mat == "ww_ostill":
                continue
            for (nx, nz), a, b, o in (((x, z + 1), (x, z + 1), (x + 1, z + 1), (0, 1)),
                                      ((x, z - 1), (x + 1, z), (x, z), (0, -1)),
                                      ((x + 1, z), (x + 1, z + 1), (x + 1, z), (1, 0)),
                                      ((x - 1, z), (x, z), (x, z + 1), (-1, 0))):
                if nz in rows and 0 <= nx < 64:
                    low = at(nx, nz)[0]
                elif 0 <= nz < 64 and 0 <= nx < 64:
                    low = L.level(nx, nz)
                else:
                    low = h
                if abs(h - low) <= .05:
                    continue
                top, bot = max(h, low), min(h, low)   # either side may stand higher; the face is ours
                if low > h:
                    o = (-o[0], -o[1])
                rock = "criffp" if mat == "criff" else "ww_wrock"
                u = (x + z) % 4 * (.5 if rock == "criffp" else .25)
                w = .5 if rock == "criffp" else .25
                m.rock(rock, [(m.X(a[0]), top, a[1]), (m.X(a[0]), bot - .1, a[1]),
                              (m.X(b[0]), bot - .1, b[1]), (m.X(b[0]), top, b[1])],
                       [(u, .32 if rock == "criffp" else -top * .5),
                        (u, .32 + (top - bot) * .27 if rock == "criffp" else -bot * .5),
                        (u + w, .32 + (top - bot) * .27 if rock == "criffp" else -bot * .5),
                        (u + w, .32 if rock == "criffp" else -top * .5)], out=o)
                if o == (0, 1) and mat != "criff" and top == h:          # turf rolling over the faces the camera sees
                    u = x % 4 * .25
                    m.up("ww_wlip", [(m.X(x), h + .03, z + .83), (m.X(x), h - .36, z + 1.12),
                                     (m.X(x + 1), h - .36, z + 1.12), (m.X(x + 1), h + .03, z + .83)],
                         [(u, .02), (u, .98), (u + .25, .98), (u + .25, .02)])


def ledges(m, L):
    """A worn earth chute through each southeast cliff, and nothing else.

    The cliffs themselves belong to the tile surface, so they wander and carry turf like every
    other terrace. Here there's just one continuous sheet of trail per chute, dipping over the
    edge and running out below, with ochre cheeks where the cliff ends turn into it."""
    for (x0, z0, x1, z1), upper, lower in OL.HOPS:
        if not m.here((x0 + x1) / 2, z0 + .5):
            continue
        # (distance south of the hop row's top, height, half width)
        prof = [(-1.4, OL.Y(upper) + .035, .9), (-.2, OL.Y(upper) + .035, 1.0),
                (.25, OL.Y(upper) - .28, 1.0), (.65, OL.Y(lower) + .30, 1.05),
                (1.05, OL.Y(lower) + .04, 1.25), (2.0, OL.Y(lower) + .035, 1.05)]
        cx = (x0 + x1) / 2
        for i in range(10):
            u, v = -1 + i * .2, -1 + i * .2 + .2
            for (d0, y0, w0), (d1, y1, w1) in zip(prof, prof[1:]):
                def at(t, d, y, w):
                    # The sheet dishes a little in the middle and its edges wander.
                    return (m.X(cx + t * w + .08 * math.sin(d * 2 + cx)), y + .09 * t * t, z0 + d + .06 * math.sin(t * 3 + d))
                pts = [at(u, d0, y0, w0), at(u, d1, y1, w1), at(v, d1, y1, w1), at(v, d0, y0, w0)]
                m.up("ww_wtrail", pts, [((q[0] + m.cx0) * .5, q[2] * .5) for q in pts])
        for side in (-1, 1):                # the cliff ends turning into the chute
            for (d0, y0, w0), (d1, y1, w1) in zip(prof[1:4], prof[2:5]):
                a = (m.X(cx + side * w0), y0 + .09, z0 + d0)
                b = (m.X(cx + side * w1), y1 + .09, z0 + d1)
                c = (m.X(cx + side * (w1 + .55)), OL.Y(upper) + .06, z0 + d1)
                e = (m.X(cx + side * (w0 + .55)), OL.Y(upper) + .06, z0 + d0)
                m.rock("ww_wrock", [a, b, c, e],
                       [((q[0] + m.cx0) * .25, -q[1] * .5) for q in (a, b, c, e)], out=(side, 1))


def humps(m):
    """The mounds as one smooth grassy hump each, drawn over their blocked tiles.

    Tile heights alone always show their steps on a mound this size, however carefully they're
    rounded, and the owner kept reading them as layer cakes."""
    for cx, cz, rx, rz, base, top in ((9.5, 54.5, 3.2, 3.0, 0, 1.25), (25.5, 17.5, 2.2, 1.8, 4, 4.55),
                                      (27, 39.5, 3.7, 2.1, 0, 1.2)):
        if not m.here(cx, cz):
            continue
        rings = []
        for r in (1.0, .82, .62, .4, .18, 0.0):
            y = OL.Y(base) + .035 + (top - base) * (1 - r * r) ** .8
            ring = []
            for q in range(25):
                t = 2 * math.pi * q / 24
                w = r * (1 + .09 * math.sin(3 * t + cx) + .05 * math.sin(5 * t + cz))
                ring.append((m.X(cx + rx * w * math.cos(t)), y, cz + rz * w * math.sin(t)))
            rings.append(ring)
        # The meadow mound wears the meadow, not the pale lawn: Route 205's stock lawn runs up to
        # this hump, and the lawn picture made it read as a flat apron in front of a striped hill.
        mat, r = ("ww_wmeadow", .25) if cx < 16 else ("ww_wlawn", .125)
        for a, b in zip(rings, rings[1:]):
            for q in range(24):
                pts = [a[q], a[q + 1], b[q + 1], b[q]]
                m.up(mat, pts, [((q2[0] + m.cx0) * r, q2[2] * r) for q2 in pts])


def south_slope(m):
    """The south bank as one broad grassy slope with a soft crest, from the meadow to the stream.

    It's a continuous surface rather than tiles, because this bank fills the foreground for the
    whole river walk and every tile cliff on it showed as a narrow slab. Three wide ochre
    outcrops break through, and the ends taper into Route 205's mountain and the southeast bluff."""
    if not m.cz0:
        return
    def at(x, d):
        q = OL.south_slope_at(x, d)
        return (m.X(q[0]), q[1], q[2])
    ds = [i * .95 for i in range(22)]
    xs = [.5 * i for i in range(129)]
    for a, b in zip(xs, xs[1:]):
        if not m.cx0 <= (a + b) / 2 < m.cx0 + 32:
            continue
        for d, e in zip(ds, ds[1:]):
            pts = [at(a, d), at(a, e), at(b, e), at(b, d)]
            # West of a wandering line the slope wears the meadow too, for the same reason the
            # mound does; the line moves with depth so it never reads as a tile edge.
            mat, r = ("ww_wmeadow", .25) if a < 15 + 2.5 * math.sin(d * .7) + 1.2 * math.sin(d * 1.9) else ("ww_wlawn", .125)
            m.up(mat, pts, [((q[0] + m.cx0) * r, q[2] * r) for q in pts])
    for cx, d in ((22, 4.0), (38, 6.0), (52, 4.5)):       # wide ochre outcrops, half sunk in the grass
        if not m.cx0 <= cx < m.cx0 + 32:
            continue
        rings = []
        for r, lift in ((1.0, .02), (.68, .22), (.34, .38), (0.0, .46)):
            ring = []
            for q in range(17):
                t = 2 * math.pi * q / 16
                w = r * (1 + .16 * math.sin(3 * t + cx) + .08 * math.sin(5 * t))
                q2 = at(cx + 2.6 * w * math.cos(t), d + 1.3 * w * math.sin(t))
                ring.append((q2[0], q2[1] + lift, q2[2]))
            rings.append(ring)
        for a, b in zip(rings, rings[1:]):
            for q in range(16):
                pts = [a[q], a[q + 1], b[q + 1], b[q]]
                m.up("ww_wrockfoot", pts, [((q2[0] + m.cx0) * .25, q2[2] * .25) for q2 in pts])


def tufts(m, L):
    """Tall grass for now: crossed dark tufts, turned a little on every tile."""
    for x, z in sorted(L.grass):
        if not m.here(x + .5, z + .5):
            continue
        h = L.level(x, z)
        for k, (dx, dz, s) in enumerate(((.3, .62, 1.0), (.72, .38, .85), (.52, .82, .75))):
            w = .42 * s + .05 * noise(x * 2 + k, z * 2, 51)
            cx, cz = x + dx, z + dz
            m.quad("ww_wtall", (m.X(cx - w), h + .62 * s, cz), (m.X(cx - w), h, cz), (m.X(cx + w), h, cz),
                   (m.X(cx + w), h + .62 * s, cz), [(k * .33, 0), (k * .33, 1), (k * .33 + .33, 1), (k * .33 + .33, 0)])


def dress(m, L):
    """The planting and furniture, which live in outside_dress.py."""
    if m.cx0 == 0 and m.cz0 == 32:
        # Route 205's packed earth carries a few tiles into the valley and tapers, so the path's
        # scalloped rim doesn't stop dead straight at the chunk line where the player walks in.
        for a, b in zip((-3, -1, 1, 2.5, 4.5), (-1, 1, 2.5, 4.5, 7.5)):
            w0, w1 = 1.65 - .14 * max(0, a + 3) / 2, 1.65 - .14 * max(0, b + 3) / 2
            pts = [(a, OL.Y(0) + .035, 53.9 - w0), (a, OL.Y(0) + .035, 53.9 + w0),
                   (b, OL.Y(0) + .035, 53.9 + w1), (b, OL.Y(0) + .035, 53.9 - w1)]
            m.up("nsand", pts, [(q[0], q[2]) for q in pts])
        # The first tiles of the valley keep Route 205's own green and cliff picture, and bushes
        # stand where the two cliffs would otherwise meet in a square corner.
        for x0, x1, z, lo, hi in ((-.2, 4.5, 46.05, 3.4, 6.05), (-.2, 2.5, 56.0, 3.9, 5.05), (1.5, 4.5, 58.0, 3.9, 7.05)):
            m.quad("criffp", (x0, hi, z), (x0, lo, z), (x1, lo, z), (x1, hi, z),
                   [(x0 * .5, .32), (x0 * .5, .32 + (hi - lo) * .27), (x1 * .5, .32 + (hi - lo) * .27), (x1 * .5, .32)])
        if wetland:
            for x, z, y, sc in ((1.2, 46.3, OL.Y(0), 1.3), (3.6, 46.0, OL.Y(0), 1.1), (1.4, 55.7, OL.Y(0), 1.25),
                                (4.2, 57.6, OL.Y(0), 1.15), (6.2, 49.2, OL.Y(0), 1.0)):
                m.piece(lambda p, sc=sc: wetland.bush(p, seed=int(x * 7 + z), s=sc), x, y, z)
    if DRESSED and wetland:
        outside_dress.dress(m, L)


# ---------------------------------------------------------------- collision and props

STARTS = ({(16, z) for z in (53, 54)} | {(23, z) for z in (53, 54)} | {(31, z) for z in (51, 52)} |
          {(40, 47), (41, 47), (40, 50), (41, 50)} | set() |
          {(30, z) for z in (17, 18)} | {(37, z) for z in (17, 18)})


def permissions(L, cx0, cz0):
    grid = []
    for z in range(cz0, cz0 + 32):
        row = []
        for x in range(cx0, cx0 + 32):
            if z in (41, 50) and 26 <= x <= 28:
                # The arch's bridge-start tiles sit on its landings, not over the river. A surfer who
                # crossed one in the water counted as standing on the bridge and couldn't leave it
                # sideways; on land, walkers still pick the status up before the deck.
                row.append(0x70)
            elif (x, z) == plan.OUT["door"]:
                row.append(0x8069)
            elif (x, z) in L.deck:
                row.append(0x70 if (x, z) in STARTS else 0x73 if L.surf[z][x] in L.WATER else 0x71)
            elif L.kind[z][x] == "hop":
                row.append(0x803B)
            elif L.surf[z][x] in L.WATER:
                row.append(0x15)
            else:
                row.append(0x8000 if not L.walk[z][x] else 0x02 if (x, z) in L.grass else 0)
        grid.append(row)
    return grid


def plates(L, cx0, cz0):
    grid, extra = [[None] * 32 for _ in range(32)], []
    for lx, lz in OL.tiles(0, 0, 32, 32):
        x, z = cx0 + lx, cz0 + lz
        # Under a deck, only ground far enough below it counts: the river a surfer uses, never a landing
        # that would steal the deck's height from somebody walking over it.
        if L.kind[z][x] == "flat" and ((x, z) not in L.deck or L.surf[z][x] in L.WATER or abs(L.deck[x, z] - L.level(x, z)) > 1.3):
            grid[lz][lx] = L.level(x, z) + STAND
    def add(plate):
        extra.append(plate)

    for x0, z0, x1, z1, axis, a, b in OL.STEPS:
        if cx0 <= x0 < cx0 + 32 and cz0 <= z0 < cz0 + 32:
            assert x1 <= cx0 + 32 and z1 <= cz0 + 32, ("steps cross a chunk", x0, z0)
            add(sloped_z_plate(float(x0 - cx0), float(z0 - cz0), float(x1 - cx0), float(z1 - cz0),
                               OL.Y(a) + STAND, OL.Y(b) + STAND))
    for (x0, z0, x1, z1), upper, lower in OL.HOPS:
        if cx0 <= x0 < cx0 + 32 and cz0 <= z0 < cz0 + 32:
            add(sloped_z_plate(float(x0 - cx0), float(z0 - cz0), float(x1 - cx0), float(z1 - cz0),
                               OL.Y(upper) + STAND, OL.Y(lower) + STAND))
    for name, ((x0, z0, x1, z1), h) in plan.DECKS.items():
        a, b = max(x0, cx0), min(x1, cx0 + 32)
        if a >= b or not (cz0 <= z0 < cz0 + 32):
            continue
        if name in ("footbridge", "boardwalk"):   # the camber, a plate a tile so a bike rolls over it smoothly
            f = OL.bridge_height if name == "footbridge" else OL.boardwalk_height
            for x in range(a, b):
                add(sloped_x_plate(float(x - cx0), float(z0 - cz0), float(x + 1 - cx0), float(z1 - cz0),
                                   OL.Y(f(x)) + STAND, OL.Y(f(x + 1)) + STAND))
        else:
            add(flat_plate(float(a - cx0), float(z0 - cz0), float(b - cx0), float(z1 - cz0), OL.Y(h) + STAND))
    for (x0, z0, x1, z1), a, b in OL.ARCH:
        if cx0 <= x0 < cx0 + 32 and cz0 <= z0 < cz0 + 32:
            add(sloped_z_plate(float(x0 - cx0), float(z0 - cz0), float(x1 - cx0), float(z1 - cz0),
                               OL.Y(a) + STAND, OL.Y(b) + STAND))
    return G5.build_bdhc_from_grid(grid, extra)


def prop(model, x, h, z, cx0, cz0, s=1.0):
    return {"model": model, "pos": [round((x - cx0 - 16) * 65536), round((OL.Y(h) + STAND) * 65536),
                                    round((z - cz0 - 16) * 65536)],
            "rot": [0, 0, 0], "scale": [round(4096 * s)] * 3, "dummy": [0, 0]}


def props(cx0, cz0, has_station):
    out = []
    for x, z, h, s in plan.TURBINES:
        if cx0 <= x < cx0 + 32 and cz0 <= z < cz0 + 32:
            # The island turbines stand south of walked ground, where a full-size rotor crosses
            # the player from the camera. Smaller machines there keep every blade off the path.
            s = .68 if (x, z) == (50.0, 53.0) else .82 if (x, z) == (20.0, 45.0) else s
            out.append(prop(439, x, h, z, cx0, cz0, s))
    for x, s in ((13.0, 1.0), (21.0, .8)):       # the pool turbines mirrored in the still water
        if cx0 <= x < cx0 + 32 and cz0 <= 11 < cz0 + 32:
            out.append(prop(440, x, OL.POOL, 11.05, cx0, cz0, s))
    x, z = plan.OUT["honey_tree"]
    if cx0 <= x < cx0 + 32 and cz0 <= z < cz0 + 32:
        out.append(prop(26, x + .5, 2, z + .5, cx0, cz0))
    if (cx0, cz0) == (32, 0):
        if not has_station:
            out.append(prop(265, 49.5, 6, 4.5, cx0, cz0))
        # Model 69's origin is its east edge, so this puts its middle on the door and its face in the recess.
        # LoadDoorAnimation 8, 19, 17, 7 looks for it on that tile.
        out.append(prop(69, 50.14, 6, 7.92, cx0, cz0))
    return out


# ---------------------------------------------------------------- build

def build(blockout=False, quiet=False):
    base = TEXSET.read_bytes()                      # shared with Floaroma and Eterna; pack() swaps only our own pictures
    texset, defs, moving = kit.pack(collect_textures(), base=base)
    for name, (pal, size) in STOCK.items():
        defs[name] = {"name": name, "texture": name, "palette": pal, "size": [size, size],
                      "repeat": [True, True],
                      "polygon_attr": {"lights": 1, "cull": "none" if name == "nsand" else "back", "fog": True}}
    L = OL.Land()
    surface = ValleySurface(L)
    has_station = bool(station and hasattr(station, "station"))
    out, counts = {}, {}
    for name, mid, cx0, cz0 in CHUNKS:
        m = Mesh(defs, L, cx0, cz0)
        m.painting = True
        surface.draw(m, cx0, cz0)
        m.painting = False
        R.steps(m, L, cx0, [(x0, z0, x1, z1, axis, OL.Y(a), OL.Y(b)) for x0, z0, x1, z1, axis, a, b in OL.STEPS
                            if cz0 <= z0 < cz0 + 32], stone=())
        skirts(m, L)
        falls(m, 32.1, 36.9, 7, OL.Y(OL.UPPER), OL.Y(OL.RIVER), reach=1.1, rock=34.6)
        falls_east(m, 32, 12.1, 13.9, OL.Y(OL.POOL), OL.Y(OL.RIVER))
        falls_east(m, 55, 53.2, 58.8, OL.Y(OL.RIVER), OL.Y(OL.LOWER), reach=.7)
        falls_east(m, 58, 55.2, 59.8, OL.Y(OL.LOWER), OL.Y(OL.LOWEST), reach=.7)
        decks(m)
        if has_station and (cx0, cz0) == (32, 0):
            m.piece(station.station, 49.5, OL.Y(6), 8)
            if not blockout and hasattr(station, "forecourt"):
                m.piece(station.forecourt, 49.5, OL.Y(6), 8)
        ledges(m, L)
        humps(m)
        south_slope(m)
        if blockout or not DRESSED:
            tufts(m, L)
        if not blockout:
            dress(m, L)
        bmd, bdhc = m.build_bmd(f"ww_{mid}", (0, 0)), plates(L, cx0, cz0)
        assert len(bmd) <= R.LIMIT and len(bdhc) <= 0x9000, (name, len(bmd), len(bdhc))
        counts[name] = (m.triangles(), len(bmd), len(bdhc))
        out[DATA / f"map_data_{mid:03d}.bin"] = mapdata.pack(
            G5.pack_perms(permissions(L, cx0, cz0)), mapdata.write_props(props(cx0, cz0, has_station)), bmd, bdhc)
        if not quiet:
            print(f"  {name}: {counts[name][0]} triangles, model {len(bmd)} of {R.LIMIT} bytes, collision {len(bdhc)}")
    out[TEXSET] = texset
    out[kit.ANIMATIONS] = kit.field_animations({k: v for k, v in moving.items() if k.startswith("ww_o")}, "ww_o")
    return L, out, counts, len(texset), sorted(moving)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--print", action="store_true", dest="show")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--blockout", action="store_true")
    a = ap.parse_args()
    L, out, counts, texbytes, moving = build(a.blockout)
    if a.show:
        L.show({v: k[0].upper() for k, v in plan.OUT.items()})
    way, east, lost = OL.verify(L)
    assert not lost, ("walkable but unreachable", lost[:12])
    hs = [t[2] for t in way]
    print(f"{len(way) - 1} steps from Route 205 to the door, {len(east) - 1} home down the east side, "
          f"heights {min(hs) - OL.BASE:g} to {max(hs) - OL.BASE:g}, {len(L.grass)} grass tiles, "
          f"{sum(c[0] for c in counts.values())} triangles, texture set {texbytes} bytes, moving {', '.join(moving)}")
    if a.check:
        stale = [p.name for p, d in out.items() if not p.exists() or p.read_bytes() != d]
        assert not stale, f"out of date: {stale}"
        print("shipped files match the source")
    elif not a.show:
        for p, d in out.items():
            p.write_bytes(d)
        print("wrote", ", ".join(p.name for p in out))


if __name__ == "__main__":
    main()
