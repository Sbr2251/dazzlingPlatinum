#!/usr/bin/env python3
"""Route 218 — Everspring Sanctuary Pro Redesign art pass.

Writes:
  - res/field/mapmodels/texture_sets/map_texture_set_077.nsbtx (Gen 5 mined + twilight-fairy textures)
  - res/field/mapmodels/data/map_data_050.bin & map_data_051.bin (multi-tier terrain, bridges, cliffs,
    islets, rocks, Gardevoir Fountain, Rift Conduit, permissions, BDHC)
  - res/prebuilt/data/fldtanime.narc (injects/updates ev_* animated waterfalls, foam, eddies, ripples, flames)
  - res/field/lighting/lighting_set_005.json (twilight-fairy time-of-day curve)

Usage:
  ~/.venvs/desmume/bin/python tools/everspring/build_art.py --write --preview /tmp/r218_new_preview
  ~/.venvs/desmume/bin/python tools/everspring/build_art.py --check-files
"""
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "lake_verity"))
sys.path.insert(0, os.path.join(ROOT, "tools", "coronet_lava"))
sys.path.insert(0, HERE)

import layout  # noqa: E402
import collision  # noqa: E402
import textures_math as TM  # noqa: E402
import gardevoir_fountain as GF  # noqa: E402
import mapdata  # noqa: E402
import narc  # noqa: E402
import nsbmd  # noqa: E402
import nsbtx  # noqa: E402

OUT_MAP_DIR = "res/field/mapmodels/data"
ANIMATIONS_REL = "res/prebuilt/data/fldtanime.narc"
MODEL_BUFFER = 0x40000            # include/overlay005/loaded_map_buffers.h MAP_MODEL_FILE_SIZE
BDHC_BUFFER = 0x9000              # include/constants/field/bdhc.h BDHC_BUFFER_SIZE
G, WH = layout.GROUND_H, layout.WATER_H
ISLAND_H = layout.ISLAND_H
UVR = 0.5                         # 32-texel textures repeat every 2 tiles = 16 texels/tile
OX, OZ = 64, 736                  # planar UV origin (seamless across chunks 050 & 051)
WINDOW_OX, WINDOW_OZ = 86.5, 743.5  # 16x16 rose window centered dead-center beneath fountain (94.5, 751.5)

# material key -> (texture, lit, cull)
MATS = {
    "ev_lily": ("ev_lily", True, "back"),
    "ev_window": ("ev_window", True, "back"),
    "ev_rose": ("ev_rose", True, "none"),
    "ev_lilac": ("ev_lilac", True, "none"),
    "ev_falls": ("ev_falls", True, "back"),
    "ev_foam": ("ev_foam", True, "none"),
    "ev_eddy": ("ev_eddy", True, "none"),
    "ev_ripple": ("ev_ripple", True, "none"),
    "ev_flame": ("ev_flame", False, "none"),
    "ev_grass": ("ev_grass", True, "back"),
    "ev_tgrass": ("ev_tgrass", True, "back"),
    "ev_tgrass_tips": ("ev_tgrass_tips", True, "none"),
    "ev_spiral_flw": ("ev_spiral_flw", True, "back"),
    "ev_cobble": ("ev_cobble", True, "back"),
    "ev_water": ("sea", True, "back"),
    "ev_marble": ("ev_marble", True, "back"),
    "ev_cliff": ("ev_cliff", True, "back"),
    "ev_rock": ("ev_rock", True, "back"),
    "ev_root": ("ev_root", True, "none"),
    "ev_petal": ("ev_petal", True, "none"),
    "ev_blossom": ("ev_blossom", True, "back"),
    "ev_understory": ("ev_shade", True, "back"),
    "ev_tuft": ("ev_tuft_decal", True, "none"),
    "ev_flw_lit": ("ev_flw_decal", True, "none"),
    "ev_bridge": ("ev_bridge", True, "back"),
    "u_marble": ("ev_marble", False, "back"),
    "u_water": ("sea", False, "back"),
    "u_jet": ("ev_marble", False, "none"),
    "u_gv": ("ev_gardevoir", False, "back"),
    "u_gv2": ("ev_gardevoir", False, "none"),
    "u_crystal": ("ev_crystal", False, "back"),
    "u_mushroom": ("ev_mushroom", False, "back"),
    "u_blossom": ("ev_flw_decal", False, "none"),
}
TEX_SIZES = {
    "sea": [16, 16],
    "nhana": [16, 16],
    "tshadow": [32, 32],
    "tree01": [64, 64],
    "conttree_t": [64, 64],
    "conttree_b": [64, 64],
}

# Groups snapped to 1/16-tile grid (never snap small curved props, ripples, or mushrooms!)
SNAP = {"ground", "curb", "canopy", "crowns", "bridge", "lanterns", "balcony"}


def chunk_of_x(x):
    return 50 if x < 96 else 51


def hash01(*v):
    h = 2166136261
    for c in v:
        h = ((h ^ (int(c) & 0xFFFFFFFF)) * 16777619) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 0x5BD1E995) & 0xFFFFFFFF
    return (h ^ (h >> 15)) / 4294967296.0


# ---------------------------------------------------------------------------------------------------------------
# face builder
# ---------------------------------------------------------------------------------------------------------------

class Art:
    """Faces in absolute tiles (x, h, z) per chunk and material. Lit materials carry normals (flat by default),
    unlit ones baked colours. Faces go to the chunk of their centroid unless `chunk` is given."""

    def __init__(self):
        self.faces = {c: {} for c in layout.CHUNKS}
        self.groups = {}
        self.solids = []           # non-flat faces, for the walkable-clearance check
        self.bounds = {}           # group -> [xmin, zmin, xmax, zmax, hmax]
        self.group_chunks = {}

    def add(self, mat, pts, uvs, colors=None, normals=None, facing=None, chunk=None, group=None, solid=True):
        if group in SNAP:
            pts = [tuple(round(float(c) * 16) / 16 for c in p) for p in pts]
            if len({p for p in pts}) < 3:
                return
        else:
            pts = [tuple(float(c) for c in p) for p in pts]
        uvs = [tuple(u) for u in uvs]
        n = GF.face_n(pts)
        if facing is not None and GF.dot(n, facing) < 0:
            pts, uvs = pts[::-1], uvs[::-1]
            colors = colors[::-1] if colors else colors
            normals = normals[::-1] if normals else normals
            n = tuple(-c for c in n)
        tex, lit, cull = MATS[mat]
        if lit:
            normals = [tuple(v) for v in normals] if normals else [n] * len(pts)
            colors = None
        else:
            colors = [tuple(c) for c in colors] if colors else [(255, 255, 255)] * len(pts)
            normals = None
        cx = sum(p[0] for p in pts) / len(pts)
        c = chunk if chunk is not None else chunk_of_x(cx)
        self.faces[c].setdefault(mat, []).append((pts, uvs, colors, normals, group or "misc"))
        g = group or "misc"
        self.groups[g] = self.groups.get(g, 0) + 1
        self.group_chunks.setdefault(g, set()).add(c)
        b = self.bounds.setdefault(g, [1e9, 1e9, -1e9, -1e9, -1e9])
        for p in pts:
            b[0], b[1], b[2], b[3], b[4] = min(b[0], p[0]), min(b[1], p[2]), max(b[2], p[0]), max(b[3], p[2]), max(b[4], p[1])
        if solid and abs(n[1]) < 0.999:
            self.solids.append(pts)

    def count(self, group=None):
        return self.groups.get(group, 0) if group else sum(self.groups.values())

    def box(self, mat, x0, z0, x1, z1, h0, h1, uv, color=None, sides="swet", chunk=None, group=None, solid=True,
            top_uv=None):
        u0, v0, u1, v1 = uv
        faces = {
            "s": ([(x0, h1, z1), (x1, h1, z1), (x1, h0, z1), (x0, h0, z1)], (0, 0, 1)),
            "n": ([(x1, h1, z0), (x0, h1, z0), (x0, h0, z0), (x1, h0, z0)], (0, 0, -1)),
            "e": ([(x1, h1, z1), (x1, h1, z0), (x1, h0, z0), (x1, h0, z1)], (1, 0, 0)),
            "w": ([(x0, h1, z0), (x0, h1, z1), (x0, h0, z1), (x0, h0, z0)], (-1, 0, 0)),
            "t": ([(x0, h1, z1), (x1, h1, z1), (x1, h1, z0), (x0, h1, z0)], (0, 1, 0)),
        }
        for s in sides:
            pts, n = faces[s]
            tu = top_uv if (s == "t" and top_uv) else (u0, v0, u1, v1)
            uvs = [(tu[0], tu[1]), (tu[2], tu[1]), (tu[2], tu[3]), (tu[0], tu[3])]
            cols = [color(n, p[1]) for p in pts] if color else None
            self.add(mat, pts, uvs, colors=cols, facing=n, chunk=chunk, group=group, solid=solid and s != "t")

    def flat(self, mat, x0, z0, x1, z1, h, group="ground", planar=UVR, uv=None, colors=None, chunk=None):
        pts = [(x0, h, z1), (x1, h, z1), (x1, h, z0), (x0, h, z0)]
        if uv is None:
            uvs = [((p[0] - OX) * planar, (p[2] - OZ) * planar) for p in pts]
        else:
            u0, v0, u1, v1 = uv
            uvs = [(u0, v1), (u1, v1), (u1, v0), (u0, v0)]
        self.add(mat, pts, uvs, colors=colors, facing=(0, 1, 0), chunk=chunk, group=group, solid=False)

    def wall(self, mat, a, b, h0, h1, uv, group="misc", colors=None, solid=True, chunk=None):
        """Upright quad from a to b ((x, z), left to right seen from its front)."""
        (xa, za), (xb, zb) = a, b
        u0, v0, u1, v1 = uv
        n = (-(zb - za), 0.0, xb - xa)
        self.add(mat, [(xa, h1, za), (xb, h1, zb), (xb, h0, zb), (xa, h0, za)],
                 [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], colors=colors, facing=n, chunk=chunk, group=group, solid=solid)

    def mesh(self, c, only=None):
        mats, meshes = [], []
        for mat, flist in self.faces[c].items():
            if only is not None:
                flist = [f for f in flist if f[4] in only]
                if not flist:
                    continue
            tex, lit, cull = MATS[mat]
            sz = TEX_SIZES.get(tex, list(TM.tex_size(tex)))
            mats.append({
                "name": mat,
                "texture": tex,
                "palette": TM.pal_name(tex),
                "size": sz,
                "repeat": [True, True],
                "polygon_attr": {"lights": 1 if lit else 0, "cull": cull, "fog": True},
            })
            pos, uv, col, nrm, tris, quads = [], [], [], [], [], []
            for pts, uvs, colors, normals, _ in flist:
                b = len(pos)
                pos += [list(p) for p in pts]
                uv += [list(u) for u in uvs]
                col += [list(cc) for cc in colors] if colors else [[255, 255, 255]] * len(pts)
                nrm += [list(nn) for nn in normals] if normals else [[0.0, 1.0, 0.0]] * len(pts)
                (quads if len(pts) == 4 else tris).append(list(range(b, b + len(pts))))
            meshes.append({
                "material": mat,
                "positions": pos,
                "uvs": uv,
                "colors": col,
                "normals": nrm,
                "tris": tris,
                "quads": quads,
            })
        return {"name": f"ev_r218_{c:03d}", "materials": mats, "meshes": meshes}


# ---------------------------------------------------------------------------------------------------------------
# ground, curbs, cliffs, terraces
# ---------------------------------------------------------------------------------------------------------------

def island_in(x, z):
    return layout.is_island_octagon(x, z)


def in_waterfalls(x, z):
    return any(x0 <= x <= x1 and z0 <= z <= z1 for x0, z0, x1, z1 in layout.WATERFALLS)


def ground_mat(t, x, z):
    kind = t[(x, z)][2]
    if kind in ("water", "water_block", "bridge", "islet"):
        return "ev_water", WH
    # Every terrace tile inside layout.WATERFALLS is a pure water feed basin (NEVER green grass cutting across water!)
    if in_waterfalls(x, z):
        return "ev_water", t[(x, z)][1]
    if island_in(x, z):
        return "ev_window", t[(x, z)][1]
    if kind == "stairs":
        return "ev_marble", t[(x, z)][1]
    if kind == "tree":
        return "ev_understory", t[(x, z)][1]
    if kind in ("cobble", "warp_w", "warp_e"):
        return "ev_cobble", t[(x, z)][1]
    if kind in ("tallgrass", "spiral_grass"):
        return "ev_tgrass", t[(x, z)][1]
    if kind == "spiral_flw":
        return "ev_spiral_flw", t[(x, z)][1]
    return "ev_grass", t[(x, z)][1]


def cliff_u(x, z):
    """8-tile non-repeating horizontal UV slice for the 256x64 ev_cliff texture."""
    u0 = ((x + z * 3) % 8) * 0.125
    return u0, u0 + 0.125


def build_ground(F, t):
    cells = {}
    for (x, z) in t:
        m, h = ground_mat(t, x, z)
        cells[(x, z)] = (m, h, chunk_of_x(x))
    used = set()
    for (x, z) in sorted(cells, key=lambda p: (p[1], p[0])):
        if (x, z) in used:
            continue
        k = cells[(x, z)]
        # Keep ev_window subdivided 1x1 per tile so Nitro DS affine UV interpolation (w=1)
        # has ZERO perspective drift across the 15x15 octagon at low Gen 5 camera pitch!
        if k[0] == "ev_window":
            w = d = 1
        else:
            w = 1
            while (x + w, z) not in used and cells.get((x + w, z)) == k:
                w += 1
            d = 1
            while all((x + i, z + d) not in used and cells.get((x + i, z + d)) == k for i in range(w)):
                d += 1
        for i in range(w):
            for j in range(d):
                used.add((x + i, z + j))
        m, h, _ = k
        # 16x16 textures (sea, ev_tgrass) repeat 1 tile; 32x32 textures repeat 2 tiles (UVR=0.5).
        uv_scale = 1.0 if m in ("ev_water", "ev_tgrass") else UVR
        if m == "ev_window":
            uv = ((x - WINDOW_OX) / 16.0, (z - WINDOW_OZ) / 16.0,
                  (x + w - WINDOW_OX) / 16.0, (z + d - WINDOW_OZ) / 16.0)
        else:
            uv = None
        F.flat(m, x, z, x + w, z + d, h, planar=uv_scale, uv=uv)

    # Diagonal octagon chamfers on the raised Central Sanctuary Island (h = ISLAND_H)
    for p in chamfer_triangles():
        F.add("ev_window", p, [((q[0] - WINDOW_OX) / 16.0, (q[2] - WINDOW_OZ) / 16.0) for q in p],
              facing=(0, 1, 0), group="ground", solid=False)


def chamfer_triangles():
    x0, z0, x1, z1 = layout.CENTRAL_ISLAND_RECT
    X1, Z1 = x1 + 1, z1 + 1
    ih = ISLAND_H
    return [
        # NW
        [(x0, ih, z0 + 2), (x0 + 1, ih, z0 + 1), (x0 + 1, ih, z0 + 2)],
        [(x0 + 1, ih, z0 + 1), (x0 + 2, ih, z0), (x0 + 2, ih, z0 + 1)],
        # NE
        [(X1 - 2, ih, z0), (X1 - 1, ih, z0 + 1), (X1 - 2, ih, z0 + 1)],
        [(X1 - 1, ih, z0 + 1), (X1, ih, z0 + 2), (X1 - 1, ih, z0 + 2)],
        # SW
        [(x0, ih, Z1 - 2), (x0 + 1, ih, Z1 - 2), (x0 + 1, ih, Z1 - 1)],
        [(x0 + 1, ih, Z1 - 1), (x0 + 2, ih, Z1 - 1), (x0 + 2, ih, Z1)],
        # SE
        [(X1 - 1, ih, Z1 - 2), (X1, ih, Z1 - 2), (X1 - 1, ih, Z1 - 1)],
        [(X1 - 2, ih, Z1 - 1), (X1 - 1, ih, Z1 - 1), (X1 - 2, ih, Z1)],
    ]


def chamfer_tiles():
    x0, z0, x1, z1 = layout.CENTRAL_ISLAND_RECT
    return {
        (x, z)
        for x in range(x0, x1 + 1)
        for z in range(z0, z1 + 1)
        if not island_in(x, z)
    }


def build_curbs_and_terraces(F, t):
    """Watertight sculpted cliffs & retaining walls using 8-tile non-repeating ev_cliff,
    stone-only stair cheeks (zero affine wood shear), linear ev_root base AO strips,
    and low carved sanctuary parapets on the Central Island."""
    water_kinds = {"water", "water_block", "bridge", "islet"}
    cut = chamfer_tiles()
    wf_rects = layout.WATERFALLS

    def in_wf(x, z):
        return any(x0 <= x <= x1 and z0 <= z <= z1 for x0, z0, x1, z1 in wf_rects)

    # 1. All elevation drop walls (land -> water, upper terrace -> lower terrace, stair side cheeks)
    for (x, z), (_, h, kind) in sorted(t.items()):
        if kind in water_kinds:
            continue
        for d, (dx, dz), a, b in (
            ("s", (0, 1), (x, z + 1), (x + 1, z + 1)),
            ("e", (1, 0), (x + 1, z + 1), (x + 1, z)),
            ("w", (-1, 0), (x, z), (x, z + 1)),
            ("n", (0, -1), (x + 1, z), (x, z)),
        ):
            nb = t.get((x + dx, z + dz))
            if nb is None:
                # The raised forest is visible from Canalave and Jubilife. Both
                # cities meet the route at ground level outside this tile grid.
                if dx and kind == "tree" and h > G:
                    u0, u1 = cliff_u(x, z)
                    F.wall("ev_cliff", a, b, G, h, (u0, 0.0, u1, 0.98), group="curb", solid=False)
                continue
            nb_h, nb_k = nb[1], nb[2]
            if (x + dx, z + dz) in cut:
                continue
            # Water-adjacent face drops down to WH - 0.08 (watertight)
            if nb_k in water_kinds:
                if d == "n":
                    continue  # faces away from camera
                # Skip solid south cliff wall directly behind waterfall brink so ev_falls curtain shines unobstructed!
                if d == "s" and in_wf(x, z):
                    continue
                low = WH - 0.06
                if h <= low + 0.01:
                    continue
                u0, u1 = cliff_u(x, z)
                # Pure moonstone/slate rock on island walls (v=0.24..0.98); mossy cliff brow on natural shores
                v0 = 0.24 if island_in(x, z) or kind == "stairs" else 0.0
                F.wall("ev_cliff", a, b, low, h, (u0, v0, u1, 0.98), group="curb", solid=False)
                # Soft shoreline foam strip along south, east, and west water edges (group="ripples", never snapped!)
                if nb_k in ("water", "water_block"):
                    fu0, fv0, fu1, fv1 = GF.uvbox(TM.TUFT_UV["foam"])
                    if d == "s":
                        F.flat("ev_tuft", x, z + 1.0, x + 1, z + 1.38, WH + 0.035, group="ripples",
                               uv=(fu0, fv0, fu1, fv1), chunk=chunk_of_x(x))
                    elif d == "e":
                        F.add("ev_tuft",
                              [(x + 1.0, WH + 0.035, z + 1), (x + 1.32, WH + 0.035, z + 1),
                               (x + 1.32, WH + 0.035, z), (x + 1.0, WH + 0.035, z)],
                              [(fu0, fv0), (fu0, fv1), (fu1, fv1), (fu1, fv0)],
                              facing=(0, 1, 0), chunk=chunk_of_x(x), group="ripples", solid=False)
                    elif d == "w":
                        F.add("ev_tuft",
                              [(x - 0.32, WH + 0.035, z + 1), (x, WH + 0.035, z + 1),
                               (x, WH + 0.035, z), (x - 0.32, WH + 0.035, z)],
                              [(fu0, fv1), (fu0, fv0), (fu1, fv0), (fu1, fv1)],
                              facing=(0, 1, 0), chunk=chunk_of_x(x), group="ripples", solid=False)
                continue

            # Land-to-land elevation drop
            if nb_h >= h - 0.01:
                continue
            if d == "n":
                continue  # north-facing drop faces away from camera
            # Skip solid south cliff wall directly behind upper waterfall cascade step!
            if d == "s" and in_wf(x, z):
                continue
            # Skip front step risers where two consecutive stair tiles step down — stairs build their own risers
            if d == "s" and kind == "stairs" and nb_k == "stairs":
                continue
            if d == "s" and kind == "stairs" and nb_h == h - 0.5:
                continue
            u0, u1 = cliff_u(x, z)
            # DS affine UV rule: stair side flanks (dx != 0) ALWAYS use stone-only cliff rock (never striped wood!)
            is_stair_cheek = (dx != 0) and (kind == "stairs" or nb_k == "stairs")
            v0 = 0.24 if is_stair_cheek or kind == "stairs" else 0.0
            F.wall("ev_cliff", a, b, nb_h - 0.02, h, (u0, v0, u1, 0.98), group="curb", solid=False)

            # Linear ambient occlusion strip (ev_root uniform center stripe u=0.48..0.52) at south cliff bases
            if d == "s" and not in_wf(x, z) and nb_k not in ("stairs", "water", "water_block"):
                ao_w = min(0.38, 0.22 + 0.08 * (h - nb_h))
                F.flat("ev_root", x, z + 1.0, x + 1, z + 1.0 + ao_w, nb_h + 0.014, group="curb",
                       uv=(0.48, 0.50, 0.52, 0.96), chunk=chunk_of_x(x))

    # 2. Central Island diagonal chamfer retaining walls (SW & SE visible to camera, full height WH..ISLAND_H)
    x0, z0, x1, z1 = layout.CENTRAL_ISLAND_RECT
    X1, Z1 = x1 + 1, z1 + 1
    F.wall("ev_cliff", (x0, Z1 - 2), (x0 + 2, Z1), WH - 0.06, ISLAND_H, (0.0, 0.24, 0.25, 0.98),
           group="curb", solid=False)
    F.wall("ev_cliff", (X1 - 2, Z1), (X1, Z1 - 2), WH - 0.06, ISLAND_H, (0.25, 0.24, 0.50, 0.98),
           group="curb", solid=False)
    # Matching waterline foam strips hugging both SW and SE 45-degree chamfer shorelines (zero bare corners!)
    fu0, fv0, fu1, fv1 = GF.uvbox(TM.TUFT_UV["foam"])
    fw = 0.38
    F.add("ev_tuft",
          [(x0 - fw * 0.7, WH + 0.035, Z1 - 2 + fw * 0.7), (x0 + 2 - fw * 0.7, WH + 0.035, Z1 + fw * 0.7),
           (x0 + 2, WH + 0.035, Z1), (x0, WH + 0.035, Z1 - 2)],
          [(fu0, fv1), (fu1, fv1), (fu1, fv0), (fu0, fv0)],
          facing=(0, 1, 0), group="ripples", solid=False)
    F.add("ev_tuft",
          [(X1 - 2 + fw * 0.7, WH + 0.035, Z1 + fw * 0.7), (X1 + fw * 0.7, WH + 0.035, Z1 - 2 + fw * 0.7),
           (X1, WH + 0.035, Z1 - 2), (X1 - 2, WH + 0.035, Z1)],
          [(fu0, fv1), (fu1, fv1), (fu1, fv0), (fu0, fv0)],
          facing=(0, 1, 0), group="ripples", solid=False)

    # Low carved moonstone sanctuary parapet rim framing the Central Island (never blocks sightlines!)
    lip = 0.14
    F.box("ev_marble", x0 + 2, Z1 - 0.14, X1 - 2, Z1, ISLAND_H, ISLAND_H + lip, (0, 0.0, 5, 0.15),
          sides="st", group="curb", solid=False, top_uv=(0, 0, 5, 0.1))
    F.box("ev_marble", x0, z0 + 2, x0 + 0.14, 751.0, ISLAND_H, ISLAND_H + lip, (0, 0, 2, 0.15),
          sides="wt", group="curb", solid=False, top_uv=(0, 0, 0.1, 2))
    F.box("ev_marble", x0, 754.0, x0 + 0.14, Z1 - 2, ISLAND_H, ISLAND_H + lip, (0, 0, 2, 0.15),
          sides="wt", group="curb", solid=False, top_uv=(0, 0, 0.1, 2))
    F.box("ev_marble", X1 - 0.14, z0 + 2, X1, 751.0, ISLAND_H, ISLAND_H + lip, (0, 0, 2, 0.15),
          sides="et", group="curb", solid=False, top_uv=(0, 0, 0.1, 2))
    F.box("ev_marble", X1 - 0.14, 754.0, X1, Z1 - 2, ISLAND_H, ISLAND_H + lip, (0, 0, 2, 0.15),
          sides="et", group="curb", solid=False, top_uv=(0, 0, 0.1, 2))

    # 3. Staircase front-facing step risers, flush stone cheek walls & sealed foot tread (ZERO black gap!)
    for sx0, sz0, sx1, sz1 in layout.STAIRS:
        w = sx1 - sx0 + 1
        # Flush stone cheek curbs along both flanks of the staircase (stone-only ev_cliff, zero fence clip!)
        for z in range(sz0, sz1 + 1):
            h = t[(sx0, z)][1]
            hi_top = h + 0.34
            u0, u1 = cliff_u(sx0, z)
            F.box("ev_cliff", sx0 - 0.16, z, sx0 + 0.02, z + 1, max(0.0, h - 0.52), hi_top,
                  (u0, 0.24, u1, 0.96), sides="set", group="curb", solid=False,
                  top_uv=(u0, 0.24, u1, 0.38))
            F.box("ev_cliff", sx1 + 0.98, z, sx1 + 1.16, z + 1, max(0.0, h - 0.52), hi_top,
                  (u0, 0.24, u1, 0.96), sides="swt", group="curb", solid=False,
                  top_uv=(u0, 0.24, u1, 0.38))
            # Smooth sloped stone deck + 3 crisp timber-edged front step risers per tile (dz != 0 only!)
            for sub in range(3):
                f0 = sub / 3.0
                f1 = (sub + 1) / 3.0
                hy = h + 0.25 - f0 * 0.5
                # Seal the very bottom riser (z == sz1, sub == 2) cleanly down into the h=0.0 cobbles!
                is_foot = (z == sz1 and sub == 2)
                lo_y = -0.03 if is_foot else max(0.0, hy - 0.19)
                F.flat("ev_marble", sx0, z + f0, sx1 + 1, z + f1, hy + 0.012, group="inlay",
                       uv=(0.0, 0.0, w * 0.5, 0.25))
                if hy + 0.012 > lo_y + 0.01:
                    F.wall("ev_bridge", (sx0, z + f1), (sx1 + 1, z + f1), lo_y, hy + 0.012,
                           (0.0, TRIM[1], w, 29.0 / 32.0), group="inlay", solid=False)


# ---------------------------------------------------------------------------------------------------------------
# asymmetric animated waterfalls (hero cascade + staggered eastern cascade)
# ---------------------------------------------------------------------------------------------------------------

def build_waterfalls(F, t):
    """Build two continuous multi-tier animated waterfalls from layout.WATERFALLS with sealed upper/lower
    stone cheek walls (zero stock background map slivers!), pure water basins at every step (zero grass strips!),
    silky vertical ev_falls curtains, billowing ev_foam splashes, and concentric ev_eddy plunge pools."""
    # Seal the northernmost rim (z=736.0) behind the waterfall clefts so neighbor map greenery never peeks through
    for x0, z0, x1, z1 in layout.WATERFALLS:
        w = x1 - x0 + 1
        brink_z = z1 + 1.0
        # Walk each z-step inside the waterfall channel and emit animated ev_falls + foam wherever h drops!
        for z in range(z0, z1 + 1):
            hi = t[(x0, z)][1]
            lo = t[(x0, z + 1)][1] if z < z1 else WH
            if hi <= lo + 0.05:
                continue
            edge_z = z + 1.0
            F.wall("ev_falls", (x0, edge_z + 0.05), (x1 + 1, edge_z + 0.05), lo - 0.02, hi + 0.04,
                   (0.0, 0.0, w * 0.5, 1.0), group="falls", solid=False)
            F.flat("ev_foam", x0 - 0.06, edge_z - 0.04, x1 + 1.06, edge_z + 0.80, lo + 0.048, group="falls",
                   uv=(0.0, 0.0, 1.0, 1.0))

        # Full-height sealed stone cheek walls along BOTH flanks (z0..brink_z) so zero background map peeks through!
        for sx in (x0, x1 + 1):
            # Upper cliff flank seal (z=736..brink_z, full height 2.0..6.05)
            u0, u1 = cliff_u(int(sx), z0)
            if sx == x0:
                F.box("ev_cliff", sx - 0.42, z0, sx + 0.04, brink_z, 1.90, 6.06,
                      (u0, 0.24, u1, 0.98), sides="set", group="falls", solid=False,
                      top_uv=(u0, 0.24, u1, 0.44))
                # Lower brink cheek framing the main plunge curtain
                F.box("ev_cliff", sx - 0.34, brink_z - 0.16, sx + 0.03, brink_z + 0.52, WH - 0.05, 1.98,
                      (u0, 0.24, u1, 0.98), sides="set", group="falls", solid=False,
                      top_uv=(u0, 0.24, u1, 0.44))
            else:
                F.box("ev_cliff", sx - 0.04, z0, sx + 0.42, brink_z, 1.90, 6.06,
                      (u0, 0.24, u1, 0.98), sides="swt", group="falls", solid=False,
                      top_uv=(u0, 0.24, u1, 0.44))
                F.box("ev_cliff", sx - 0.03, brink_z - 0.16, sx + 0.34, brink_z + 0.52, WH - 0.05, 1.98,
                      (u0, 0.24, u1, 0.98), sides="swt", group="falls", solid=False,
                      top_uv=(u0, 0.24, u1, 0.44))

        # Animated concentric plunge-pool eddy (~85% waterfall width, clears side banks)
        ew = w * 0.46
        cx = (x0 + x1 + 1) * 0.5
        F.flat("ev_eddy", cx - ew, brink_z + 0.18, cx + ew, brink_z + 2.02, WH + 0.035, group="falls",
               uv=(0.0, 0.0, 1.0, 1.0))


# ---------------------------------------------------------------------------------------------------------------
# blossom forest (gen 5 canopies + fallen petal ground scatter, sightline-clean!)
# ---------------------------------------------------------------------------------------------------------------

def blossom(F, x, z, h, scale, lilac, with_petals=True):
    mat = "ev_lilac" if lilac else "ev_rose"
    r = 0.16 * scale
    # Compact trunk grounded on terrain + tight AO contact shadow
    F.box("ev_blossom", x - r, z - r, x + r, z + r, h, h + 0.95 * scale, GF.uvbox(TM.BARK),
          sides="sew", group="crowns")
    sr = 0.72 * scale
    F.flat("ev_root", x - sr, z - sr * 0.8, x + sr, z + sr * 0.8, h + 0.013, group="crowns",
           uv=(0.0, 0.0, 1.0, 1.0))
    # Two-tier Gen 5 hand-pixeled scalloped canopy cards (lower shaded bough + sunlit crown)
    for radius, height in ((1.06, 0.88), (0.78, 1.56)):
        w = radius * scale
        y = h + height * scale
        pts = [
            (x - w, y + 0.42 * w, z - 0.84 * w),
            (x + w, y + 0.42 * w, z - 0.84 * w),
            (x + w, y - 0.42 * w, z + 0.84 * w),
            (x - w, y - 0.42 * w, z + 0.84 * w),
        ]
        F.add(mat, pts, [(0, 0), (1, 0), (1, 1), (0, 1)], facing=(0, 1, 0.5), group="crowns", solid=False)
    if with_petals:
        pr = 0.58 * scale
        F.flat("ev_petal", x - pr, z + 0.15, x + pr, z + 0.15 + pr * 1.15, h + 0.017, group="petals",
               uv=(0.0, 0.0, 1.0, 1.0))


def build_forest(F, t):
    """Restrained Gen 5 blossom forest: sparse interior density (saves ~45% tree polys for focal details),
    full visibility on edges and outer skirts, zero trunks embedded in north cliffs, and fallen petals."""
    n = 0
    for (x, z), (_, h, kind) in sorted(t.items()):
        if kind != "tree":
            continue
        # Never embed trunks inside a taller north cliff immediately north of this tile
        north_nb = t.get((x, z - 1))
        if north_nb is not None and north_nb[1] > h + 0.5:
            continue
        edge = any(p in t and t[p][2] not in ("tree", "gate_pad") for p in layout.neighbours(x, z))
        # Outer border skirt framing (keep skyline dense along far east/west/north edges so no void shows!)
        outer_rim = x <= 68 or x >= 122 or z <= 739 or z >= 765
        if not edge and not outer_rim:
            # Sparse interior stagger (every 2x2 cell) to cut redundant hidden polygons
            if (x % 2) or (z % 2):
                continue
        elif outer_rim and not edge:
            if (x + z) % 2:
                continue
        elif edge and not island_in(x, z):
            if (x + z) % 2 and not any(t.get(p, (0, 0, "tree"))[2] in ("water", "water_block")
                                       for p in layout.neighbours(x, z)):
                continue

        cx = x + 0.5 + (hash01(x, z, 11) - 0.5) * 0.26
        cz = z + 0.5 + (hash01(x, z, 13) - 0.5) * 0.22
        scale = 0.72 if island_in(x, z) else (0.96 if edge else 1.24) + hash01(x, z, 22) * 0.22
        # West glade leans warm sakura-rose; east wisteria bluff leans twilight-lilac
        lilac = hash01(x // 2, z // 3, 28) < (0.74 if x >= 98 else 0.26)
        show_petals = edge and not island_in(x, z) and (hash01(x, z, 37) > 0.35)
        blossom(F, cx, cz, h, scale, lilac, with_petals=show_petals)
        n += 1

    # Framed blossom crowns perched atop the non-walkable northern cliff promontories (clearing waterfall clefts)
    wf_xs = {x for x0, _, x1, _ in layout.WATERFALLS for x in range(x0 - 1, x1 + 2)}
    for x in range(82, 108, 2):
        if x in wf_xs:
            continue
        for z in (737, 740):
            if t.get((x, z), (0, 0, "water"))[2] == "cliff":
                blossom(F, x + 0.5, z + 0.45, t[(x, z)][1], 1.02 + 0.28 * hash01(x, z, 44),
                        x >= 96, with_petals=False)
                n += 1
    return n


# ---------------------------------------------------------------------------------------------------------------
# low foreground moss rocks & southern lagoon coastal islets (sightline-safe!)
# ---------------------------------------------------------------------------------------------------------------

def rock_crag(F, cx, cz, base_h, rx, ry, rz, group="rocks"):
    """100% solid, closed, outward-wound 8-sided beveled stone boulder using pure rock UVs (v=0.34..0.94).
    No lathe pole artifacts, no backface slits, no dark-rimmed circular green cutout on top."""
    segs = 8
    ang0 = 0.35 + cx * 0.7
    flutes = [1.05, 0.94, 1.04, 0.92, 1.06, 0.95, 1.02, 0.96]
    # 3 solid rings: base (h0), shoulder (h1), bevel crown (h2) + solid top cap polygon (never degenerate quads!)
    rings = [
        (rx * 1.04, base_h - 0.02, 0.94),
        (rx * 0.94, base_h + ry * 0.56, 0.62),
        (rx * 0.56, base_h + ry * 0.96, 0.36),
    ]
    pts_rings = []
    for r, hy, _ in rings:
        pts_rings.append([
            (cx + r * flutes[j] * math.sin(ang0 + 2 * math.pi * j / segs),
             hy,
             cz + r * flutes[j] * math.cos(ang0 + 2 * math.pi * j / segs))
            for j in range(segs)
        ])
    # Side bands: explicitly outward-facing quads
    for ri in range(len(rings) - 1):
        va, vb = rings[ri][2], rings[ri + 1][2]
        for j in range(segs):
            k = (j + 1) % segs
            p0, p1 = pts_rings[ri][j], pts_rings[ri][k]
            p2, p3 = pts_rings[ri + 1][k], pts_rings[ri + 1][j]
            mid_a = ang0 + 2 * math.pi * (j + 0.5) / segs
            out = (math.sin(mid_a), 0.35 if ri == 1 else 0.10, math.cos(mid_a))
            u0, u1 = j / segs, (j + 1) / segs
            F.add("ev_rock", [p0, p1, p2, p3], [(u0, va), (u1, va), (u1, vb), (u0, vb)],
                  facing=out, group=group, solid=True)
    # Closed top stone cap: 8 solid triangles meeting cleanly at apex (cx, base_h + ry, cz) with pure rock top UVs
    apex = (cx, base_h + ry * 1.04, cz)
    top_ring = pts_rings[-1]
    for j in range(segs):
        k = (j + 1) % segs
        u0, u1 = j / segs, (j + 1) / segs
        F.add("ev_rock", [top_ring[j], top_ring[k], apex],
              [(u0, 0.38), (u1, 0.38), ((u0 + u1) * 0.5, 0.32)],
              facing=(0, 1, 0), group=group, solid=True)


def grass_islet(F, cx, cz, top_h, r_base, r_top, group="islets"):
    """Organic rounded grassy & mossy coastal islet rising cleanly out of the lagoon:
    tapered 8-sided ev_cliff stone bank + lush octagonal ev_grass turf crown + small flowers/pebble."""
    segs = 8
    ang0 = 0.28 + cx * 0.5
    flutes = [1.06, 0.95, 1.04, 0.94, 1.05, 0.96, 1.03, 0.95]
    bot_pts = [
        (cx + r_base * flutes[j] * math.sin(ang0 + 2 * math.pi * j / segs),
         WH - 0.06,
         cz + r_base * flutes[j] * math.cos(ang0 + 2 * math.pi * j / segs))
        for j in range(segs)
    ]
    top_pts = [
        (cx + r_top * flutes[j] * math.sin(ang0 + 2 * math.pi * j / segs),
         top_h,
         cz + r_top * flutes[j] * math.cos(ang0 + 2 * math.pi * j / segs))
        for j in range(segs)
    ]
    # Stone bank walls with mossy brow along top edge (v=0.0..0.96)
    for j in range(segs):
        k = (j + 1) % segs
        mid_a = ang0 + 2 * math.pi * (j + 0.5) / segs
        out = (math.sin(mid_a), 0.15, math.cos(mid_a))
        u0, u1 = ((int(cx) + j) % 8) * 0.125, ((int(cx) + j) % 8 + 1) * 0.125
        F.add("ev_cliff", [bot_pts[j], bot_pts[k], top_pts[k], top_pts[j]],
              [(u0, 0.96), (u1, 0.96), (u1, 0.0), (u0, 0.0)],
              facing=out, group=group, solid=True)
    # Lush octagonal spring-grass turf crown (closed triangles to center)
    center = (cx, top_h + 0.04, cz)
    for j in range(segs):
        k = (j + 1) % segs
        p0, p1 = top_pts[j], top_pts[k]
        uvs = [((p[0] - OX) * UVR, (p[2] - OZ) * UVR) for p in (p0, p1, center)]
        F.add("ev_grass", [p0, p1, center], uvs, facing=(0, 1, 0), group=group, solid=False)
    # Tiny wildflower blossom or pebble accent atop the grassy islet
    fk = ("pink", "lav", "cream")[(int(cx) + int(cz)) % 3]
    F.flat("ev_flw_lit", cx - 0.28, cz - 0.28, cx + 0.28, cz + 0.28, top_h + 0.055, group=group,
           uv=GF.uvbox(TM.BLOSSOMS[fk]))


def build_rocks_and_islets(F, t):
    """Sparse tasteful low mossy pebble outcrops (2-3 well-composed accents per zone, ZERO grid clutter!)
    + organic rounded grassy coastal islets with crisp animated ev_ripple foam rings."""
    n_rocks = n_islets = 0
    placed_rocks = set()
    for (x, z), (_, h, kind) in sorted(t.items()):
        if kind == "rock":
            # Wide 2-tile spacing buffer so boulders read as sparse natural accents, NEVER a dense grid!
            too_close = any(abs(x - rx) <= 2 and abs(z - rz) <= 2 for rx, rz in placed_rocks)
            adj_water = any(
                p in t and t[p][2] in ("water", "water_block")
                for p in layout.neighbours(x, z)
            )
            place_boulder = (not too_close) and (adj_water or hash01(x, z, 83) > 0.72)
            if place_boulder:
                placed_rocks.add((x, z))
                F.flat("ev_root", x + 0.12, z + 0.16, x + 0.88, z + 0.90, h + 0.015, group="rocks",
                       uv=(0.0, 0.0, 1.0, 1.0))
                variant = int(hash01(x, z, 81) * 3)
                if variant == 0:
                    rock_crag(F, x + 0.50, z + 0.52, h, 0.30, 0.26 + 0.06 * hash01(x, z, 82), 0.28)
                elif variant == 1:
                    rock_crag(F, x + 0.38, z + 0.52, h, 0.26, 0.28, 0.24)
                    rock_crag(F, x + 0.68, z + 0.60, h, 0.17, 0.18, 0.16)
                else:
                    rock_crag(F, x + 0.56, z + 0.50, h, 0.24, 0.26, 0.22)
                    rock_crag(F, x + 0.30, z + 0.62, h, 0.16, 0.17, 0.15)
                n_rocks += 1
            else:
                # Calm airy shore grass with occasional delicate wildflowers & fallen petals
                if hash01(x, z, 89) > 0.45:
                    fk = ("pink", "lav", "cream", "mix")[(x + z) % 4]
                    F.flat("ev_flw_lit", x + 0.12, z + 0.12, x + 0.88, z + 0.88, h + 0.018, group="rocks",
                           uv=GF.uvbox(TM.BLOSSOMS[fk]))
                if hash01(x, z, 87) > 0.68:
                    F.flat("ev_petal", x + 0.08, z + 0.08, x + 0.92, z + 0.92, h + 0.022, group="petals",
                           uv=(0.0, 0.0, 1.0, 1.0))

        elif kind == "islet":
            # Organic rounded grassy coastal islet strictly inside its blocked tile (zero Surf protrusion!)
            top_h = 0.22 + 0.24 * min(1.5, h)
            grass_islet(F, x + 0.50, z + 0.50, top_h, 0.46, 0.39, group="islets")
            if h >= 1.2:
                rock_crag(F, x + 0.36, z + 0.46, top_h + 0.01, 0.18, 0.18, 0.16, group="islets")
            # Crisp non-snapped animated water ripple foam ring lapping around the islet
            F.flat("ev_ripple", x - 0.26, z - 0.26, x + 1.26, z + 1.26, WH + 0.048, group="ripples",
                   uv=(0.0, 0.0, 1.0, 1.0))
            n_islets += 1
    return n_rocks, n_islets


# ---------------------------------------------------------------------------------------------------------------
# two-layer gen 5 tall grass, cobble fringes, wildflowers
# ---------------------------------------------------------------------------------------------------------------

def build_transitions_and_foliage(F, t):
    """Real Gen 5 two-layer scalloped tall grass, organic cobble fringes, and restrained 2-3-cluster
    wildflower accents (zero uniform confetti spam)."""
    edge_uv = GF.uvbox(TM.TUFT_UV["edge"])
    grass_kinds = {"grass", "tallgrass", "spiral_grass", "spiral_flw", "tree", "mushroom", "rock"}
    n_trans = n_tips = n_flw = 0

    u0, v0, u1, v1 = edge_uv
    fr = 0.34
    for (x, z), v in sorted(t.items()):
        if v[2] != "cobble":
            continue
        c = chunk_of_x(x)
        h = v[1]
        for (dx, dz), pts, uvs in (
            ((0, -1), [(x, h + 0.014, z + fr), (x + 1, h + 0.014, z + fr), (x + 1, h + 0.014, z), (x, h + 0.014, z)],
             [(u0, v1), (u1, v1), (u1, v0), (u0, v0)]),
            ((0, 1), [(x, h + 0.014, z + 1), (x + 1, h + 0.014, z + 1), (x + 1, h + 0.014, z + 1 - fr), (x, h + 0.014, z + 1 - fr)],
             [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]),
            ((-1, 0), [(x, h + 0.014, z + 1), (x + fr, h + 0.014, z + 1), (x + fr, h + 0.014, z), (x, h + 0.014, z)],
             [(u0, v0), (u0, v1), (u1, v1), (u1, v0)]),
            ((1, 0), [(x + 1 - fr, h + 0.014, z + 1), (x + 1, h + 0.014, z + 1), (x + 1, h + 0.014, z), (x + 1 - fr, h + 0.014, z)],
             [(u0, v1), (u0, v0), (u1, v0), (u1, v1)]),
        ):
            nb = t.get((x + dx, z + dz))
            if nb is not None and nb[2] in grass_kinds and abs(nb[1] - h) < 0.05:
                F.add("ev_tuft", pts, uvs, facing=(0, 1, 0), chunk=c, group="spiral", solid=False)
                n_trans += 1

    # Two-layer Gen 5 scalloped tall grass: lifted sunlit blade tips (c1_kusa_ec1) floating cleanly over ev_tgrass
    for (x, z), v in sorted(t.items()):
        if v[2] not in ("tallgrass", "spiral_grass"):
            continue
        F.flat("ev_tgrass_tips", x, z, x + 1, z + 1, v[1] + 0.14, group="spiral",
               uv=(0.0, 0.0, 1.0, 1.0), chunk=chunk_of_x(x))
        n_tips += 1

    # Restrained pastel wildflower accents (strictly sparse, clustered naturally, never confetti-dumped)
    flw_keys = ["pink", "lav", "cream", "mix"]
    for (x, z), v in sorted(t.items()):
        if v[2] == "grass" and (x, z) not in layout.ANCHORS.values():
            if hash01(x, z, 77) > 0.84:
                fk = flw_keys[int(hash01(x, z, 79) * len(flw_keys))]
                F.flat("ev_flw_lit", x + 0.14, z + 0.14, x + 0.86, z + 0.86, v[1] + 0.015, group="spiral",
                       uv=GF.uvbox(TM.BLOSSOMS[fk]), chunk=chunk_of_x(x))
                n_flw += 1

    return n_trans, n_tips, n_flw


# ---------------------------------------------------------------------------------------------------------------
# sweeping asymmetric moonbridges, zone-coded animated lanterns, mushrooms, spiral blossoms, Rift Conduit
# ---------------------------------------------------------------------------------------------------------------

PLANK = (0.0, 0.0, 1.0, 0.74)
TRIM = (0.0, 24.5 / 32, 1.0, 31.5 / 32)

# Zone-coded animated flame tints (SauceyaTTa's sub-zone lighting signal!)
FLAME_AMBER = (255, 224, 140)   # Traveler road, staircases & Moonbridges
FLAME_SPIRIT = (150, 244, 255)  # Central Gardevoir Sanctuary Island & Rift Conduit
FLAME_ROSE = (255, 165, 228)    # West Fairy-Ring & Spiral Meadow wisps


def bridge_deck_h(bridge_rect, x):
    """Exact continuous height of West (0->1.5->1.0) or East (1.0->2.5->2.0) Moonbridge at world x."""
    x0, _, x1, _ = bridge_rect
    base = 0.0 if x0 < 96 else 1.0
    if x <= x0 - 0.5:
        return base
    if x < x0 + 2.5:
        return base + 0.5 * (x - (x0 - 0.5))
    if x <= x0 + 3.5:
        return base + 1.5
    if x < x0 + 4.5:
        return base + 1.5 - 0.5 * (x - (x0 + 3.5))
    return base + 1.0


def build_bridge(F):
    """Cohesive asymmetric Moonbridges (West 0->1.5->1.0, East 1.0->2.5->2.0):
    per-tile subdivided decks (zero affine UV shear), solid end abutments, submerged pilings with animated
    ev_ripple foam rings, arched rose-gold railings, and amber-flame lantern posts."""
    # 1. Per-tile subdivided bridge decking & front fascia directly from collision.ramps()
    for left, top, right, bottom, axis, start, slope in collision.ramps():
        if axis != "x":
            continue
        length = right - left
        steps = max(1, int(round(length * 2)))  # half-tile subdivision guarantees zero DS affine UV shear
        for i in range(steps):
            xa = left + length * i / steps
            xb = left + length * (i + 1) / steps
            ha = start + (xa - left) * slope
            hb = start + (xb - left) * slope
            u0 = (xa - left) * 0.75
            u1 = (xb - left) * 0.75
            F.add("ev_bridge", [(xa, ha, bottom), (xb, hb, bottom), (xb, hb, top), (xa, ha, top)],
                  [(u0, 0.70), (u1, 0.70), (u1, 0.03), (u0, 0.03)], facing=(0, 1, 0), group="bridge", solid=False)
            F.add("ev_bridge", [(xa, ha, bottom), (xb, hb, bottom), (xb, hb - 0.24, bottom), (xa, ha - 0.24, bottom)],
                  [(u0, TRIM[1]), (u1, TRIM[1]), (u1, TRIM[3]), (u0, TRIM[3])],
                  facing=(0, 0, 1), group="bridge", solid=False)

    # 2. Arched rose-gold railings, submerged pilings + animated water foam rings, end abutments, amber lanterns
    for br in layout.BRIDGES:
        x0, z0, x1, z1 = br
        front = z1 + 1
        xa, xb = x0 - 0.1, x1 + 1.1
        segs = 12
        for z in (z0 - 0.06, front + 0.06):
            prev_x = prev_y = None
            for i in range(segs + 1):
                x = xa + (xb - xa) * i / segs
                dh = bridge_deck_h(br, x)
                rail_y = dh + 0.68
                F.box("ev_bridge", x - 0.055, z - 0.055, x + 0.055, z + 0.055, dh - 0.20, rail_y + 0.08,
                      PLANK, group="bridge", solid=False)
                if prev_x is not None:
                    for off in (0.0, -0.32):
                        F.add("ev_bridge",
                              [(prev_x, prev_y + off, z), (x, rail_y + off, z),
                               (x, rail_y + off - 0.10, z), (prev_x, prev_y + off - 0.10, z)],
                              [(0, TRIM[1]), (0.5, TRIM[1]), (0.5, TRIM[3]), (0, TRIM[3])],
                              facing=(0, 0, 1), group="bridge", solid=False)
                prev_x, prev_y = x, rail_y

        # Submerged stone-timber piers standing in water + crisp non-snapped animated ev_ripple foam rings (12/12!)
        for px in (x0 + 0.72, x0 + 2.50, x1 + 0.28):
            dh = bridge_deck_h(br, px)
            for pz in (z0 + 0.16, front - 0.16):
                F.box("ev_cliff", px - 0.14, pz - 0.14, px + 0.14, pz + 0.14, WH - 0.06, dh - 0.18,
                      (0.0, 0.28, 0.125, 0.96), sides="sew", group="bridge", solid=False)
                F.flat("ev_ripple", px - 0.56, pz - 0.56, px + 0.56, pz + 0.56, WH + 0.048, group="ripples",
                       uv=(0.0, 0.0, 1.0, 1.0))

        # Bridge-end warm amber lanterns sitting squarely on deck height
        for lx in (x0 + 0.15, x1 + 0.85):
            dh = bridge_deck_h(br, lx)
            lantern(F, lx, z0 - 0.18, group="bridge", base=dh, tint=FLAME_AMBER)
            lantern(F, lx, front + 0.18, group="bridge", base=dh, tint=FLAME_AMBER)


def animated_wisp(F, x, y, z, radius, tint, group="lanterns", chunk=None):
    """Crossed double-sided animated ev_flame card tinted by sub-zone color."""
    cols = [tint] * 4
    F.add("ev_flame",
          [(x - radius, y + radius, z), (x + radius, y + radius, z),
           (x + radius, y - radius, z), (x - radius, y - radius, z)],
          [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
          colors=cols, facing=(0, 0, 1), chunk=chunk, group=group, solid=False)
    F.add("ev_flame",
          [(x, y + radius, z - radius), (x, y + radius, z + radius),
           (x, y - radius, z + radius), (x, y - radius, z - radius)],
          [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
          colors=cols, facing=(1, 0, 0), chunk=chunk, group=group, solid=False)


def lantern(F, x, z, group="lanterns", base=0.0, tint=FLAME_AMBER):
    """Fairy lantern: moonstone plinth, slender silver post, animated flickering ev_flame core, rose-gold cap."""
    F.box("ev_cliff", x - 0.13, z - 0.13, x + 0.13, z + 0.13, base, base + 0.14, (0, 0.28, 0.125, 0.52),
          sides="st", group=group, top_uv=(0, 0.28, 0.125, 0.44))
    F.box("ev_bridge", x - 0.06, z - 0.06, x + 0.06, z + 0.06, base + 0.14, base + 1.22, (0.0, 0.0, 0.1, 0.7),
          sides="sew", group=group)
    # Soft lantern glass core + animated flickering flame inside
    glow = GF.uvbox(TM.MUSH_UV["glow"])
    F.box("u_mushroom", x - 0.11, z - 0.11, x + 0.11, z + 0.11, base + 1.22, base + 1.48, glow,
          color=lambda n, h: tint, sides="sewt", group=group)
    animated_wisp(F, x, base + 1.36, z + 0.02, 0.22, tint, group=group)
    GF.lathe(F, "ev_bridge", (x, z), [(0.26, base + 1.48), (0.0, base + 1.72)], 4, (0.0, TRIM[1], 1.0, TRIM[3]),
             ang0=math.pi / 4, group=group)


def build_lanterns(F, t):
    """Zone-coded lanterns: cyan-lavender spirit lights on the Central Sanctuary Island,
    warm amber traveler lanterns on East/West glades & overlooks."""
    n = 0
    for (x, z), v in sorted(t.items()):
        if v[2] == "lantern":
            tint = FLAME_SPIRIT if island_in(x, z) else FLAME_AMBER
            lantern(F, x + 0.5, z + 0.55, base=v[1], tint=tint)
            n += 1
    return n


def mushroom(F, x, z, base, r, hs, tint, group="mushrooms"):
    """Crisp upright glowing fairy toadstool: sturdy ivory stem + solid 6-sided umbrella cap
    (explicit outward triangles, ZERO lathe pole distortion, clearly visible stem at any camera pitch!)."""
    cap_y = base + hs
    cap_uv = GF.uvbox(TM.MUSH_UV["cap"])
    stem_uv = GF.uvbox(TM.MUSH_UV["stem"])
    sw = max(0.055, r * 0.30)
    # Sturdy upright ivory stalk (visible from all angles!)
    F.box("u_mushroom", x - sw, z - sw, x + sw, z + sw, base, cap_y + 0.02, stem_uv,
          color=lambda n, h: (244, 240, 255) if h > base + hs * 0.35 else (188, 180, 218),
          sides="sew", group=group, solid=True)
    # Solid 6-sided flared umbrella dome with explicit outward triangles
    segs = 6
    u0, v0, u1, v1 = cap_uv
    rim = [(x + r * math.sin(2 * math.pi * j / segs), cap_y, z + r * math.cos(2 * math.pi * j / segs))
           for j in range(segs)]
    mid = [(x + r * 0.62 * math.sin(2 * math.pi * j / segs), cap_y + r * 0.42, z + r * 0.62 * math.cos(2 * math.pi * j / segs))
           for j in range(segs)]
    tip = (x, cap_y + r * 0.64, z)
    for j in range(segs):
        k = (j + 1) % segs
        a_mid = 2 * math.pi * (j + 0.5) / segs
        n_low = GF.norm((math.sin(a_mid), 0.45, math.cos(a_mid)))
        n_top = GF.norm((math.sin(a_mid) * 0.5, 0.86, math.cos(a_mid) * 0.5))
        c_rim = GF.bake(n_low, cap_y, 0.86, tint=tint, water_h=-1, bounce=0, glow=0.10, cap=1.0)
        c_mid = GF.bake(n_top, cap_y + r * 0.42, 0.96, tint=tint, water_h=-1, bounce=0, glow=0.14, cap=1.0)
        c_tip = GF.bake((0, 1, 0), cap_y + r * 0.64, 1.0, tint=tint, water_h=-1, bounce=0, glow=0.16, cap=1.0)
        F.add("u_mushroom", [rim[j], rim[k], mid[k], mid[j]],
              [(u0, v1), (u1, v1), (u1, (v0 + v1) * 0.5), (u0, (v0 + v1) * 0.5)],
              colors=[c_rim, c_rim, c_mid, c_mid], facing=n_low, group=group, solid=True)
        F.add("u_mushroom", [mid[j], mid[k], tip],
              [(u0, (v0 + v1) * 0.5), (u1, (v0 + v1) * 0.5), ((u0 + u1) * 0.5, v0)],
              colors=[c_mid, c_mid, c_tip], facing=n_top, group=group, solid=True)


def build_mushrooms(F, t):
    """Consistent, well-separated 2-3 clusters of crisp upright fairy toadstools across the entire route
    (ZERO intersecting caps, ZERO garbled blobs!)."""
    n = 0
    for (x, z), v in sorted(t.items()):
        if v[2] != "mushroom":
            continue
        base = v[1]
        F.flat("ev_root", x + 0.10, z + 0.12, x + 0.90, z + 0.92, base + 0.014, group="mushrooms",
               uv=(0.0, 0.0, 1.0, 1.0))
        # Unified refined twilight-amethyst & soft cyan-lavender palette matching East Overlook & Sanctuary Island!
        if island_in(x, z):
            t1, t2 = (0.70, 0.98, 1.06), (0.86, 0.88, 1.06)
        else:
            t1, t2 = (0.88, 0.84, 1.04), (0.72, 0.98, 1.05)

        # Well-spaced non-overlapping upright stems (distances >= 0.40 > r1+r2 = 0.31!)
        mushroom(F, x + 0.58, z + 0.62, base, 0.18, 0.34, t1)
        mushroom(F, x + 0.24, z + 0.40, base, 0.13, 0.24, t2)
        if hash01(x, z, 9) < 0.60:
            mushroom(F, x + 0.76, z + 0.28, base, 0.11, 0.18, t1)
        # Subtle hovering rose-magenta fairy wisp over select NW Fairy-Ring mushrooms
        if x <= 80 and z <= 749 and hash01(x, z, 19) > 0.45:
            animated_wisp(F, x + 0.50, base + 0.78, z + 0.50, 0.15, FLAME_ROSE, group="mushrooms")
        n += 1
    return n


def spiral_value(px, pz):
    cx, cz = layout.SPIRAL_MEADOW_CENTER
    dx, dz = px - cx, pz - cz
    return math.sin(3.0 * math.atan2(dz, dx) - 1.55 * math.hypot(dx, dz))


def build_spiral(F, t):
    """Delicate pastel pixel-art blossoms tracing the 3-arm logarithmic spiral across the SW Spiral Meadow."""
    meadow = {k for k, v in t.items() if v[2] in ("tallgrass", "spiral_grass", "spiral_flw")
              and 72 <= k[0] <= 85 and 755 <= k[1] <= 763}
    n = 0
    names = ["pink", "lav", "cream", "mix"]
    for (x, z) in sorted(meadow):
        base = t[(x, z)][1]
        for a in (0.28, 0.74):
            for b in (0.28, 0.74):
                px, pz = x + a, z + b
                if spiral_value(px, pz) < 0.76:
                    continue
                if hash01(px * 4, pz * 4, 7) < 0.24:
                    continue
                jx = (hash01(px * 4, pz * 4, 1) - 0.5) * 0.16
                jz = (hash01(px * 4, pz * 4, 2) - 0.5) * 0.16
                name = names[int(hash01(px * 4, pz * 4, 3) * len(names))]
                box = GF.uvbox(TM.BLOSSOMS[name])
                s = 0.26 + 0.05 * hash01(px * 4, pz * 4, 5)
                F.flat("u_blossom", px + jx - s, pz + jz - s, px + jx + s, pz + jz + s, base + 0.165, group="spiral",
                       uv=box, colors=[(244, 232, 248)] * 4)
                n += 1
    return n


def build_crystal(F):
    """Rift Conduit Crystal Pillar on raised Central Island (97..98, 747, h = ISLAND_H = 1.0):
    hexagonal violet-cyan obelisk, four angled side shards, moonstone plinth, and hovering animated spirit flame."""
    x0, z0, x1, z1 = layout.CRYSTAL_RECT
    cx, cz = (x0 + x1 + 1) / 2.0, z0 + 0.5
    bh = ISLAND_H
    C = (cx, cz)
    grp = dict(group="crystal", chunk=51)
    GF.lathe(F, "u_marble", C, [(0.47, bh + 0.0), (0.47, bh + 0.12), (0.42, bh + 0.15)], 6, (0, 0, 1, 0.2),
             ang0=math.pi / 6, color=lambda n, h, j, i: GF.bake(n, h - bh, 0.85, water_h=-1, bounce=0), **grp)
    ring = GF.uvbox((0, 0, 32, 32))
    GF.disc(F, "u_crystal", C, 0.42, 0.33, bh + 0.152, 6, ring, ang0=math.pi / 6,
            color=lambda n, h, d: (150, 250, 255), solid=False, **grp)
    GF.disc(F, "u_marble", C, 0.33, 0.0, bh + 0.15, 6, (0.3, 0.3, 0.7, 0.7), ang0=math.pi / 6,
            color=lambda n, h, d: (200, 196, 240), solid=False, **grp)

    def glow(n, h, *a):
        f = min(1.0, max(0.0, (h - bh) / 2.4))
        base = GF.bake(n, h - bh, 1.0, water_h=-1, bounce=0, glow=0.08, cap=1.0)
        tint = (0.95 - 0.25 * f, 0.75 + 0.25 * f, 1.0)
        return tuple(min(255, int(base[k] * tint[k] + 30 * f)) for k in range(3))

    GF.lathe(F, "u_crystal", C, [(0.24, bh + 0.15), (0.29, bh + 0.55), (0.23, bh + 1.85), (0.0, bh + 2.55)], 6,
             (0, 0, 1, 1), ang0=0.2, color=lambda n, h, j, i: glow(n, h), **grp)
    for ang, tilt, ln, r in (
        (1.25, 0.55, 0.85, 0.09), (1.95, 0.45, 0.6, 0.075),
        (-1.2, 0.5, 0.8, 0.085), (-2.0, 0.6, 0.55, 0.07),
    ):
        bx, bz = cx + 0.26 * math.sin(ang), cz + 0.18 * math.cos(ang)
        dx, dy, dz = math.sin(ang) * math.sin(tilt), math.cos(tilt), math.cos(ang) * math.sin(tilt) * 0.55
        ax = GF.norm((dx, dy, dz))
        tip = (bx + ax[0] * ln, bh + 0.15 + ax[1] * ln, bz + ax[2] * ln)
        e1 = GF.norm(GF.cross(ax, (0, 0, 1)))
        e2 = GF.norm(GF.cross(e1, ax))
        base = [
            (bx + r * (math.cos(a) * e1[0] + math.sin(a) * e2[0]),
             bh + 0.15 + r * (math.cos(a) * e1[1] + math.sin(a) * e2[1]),
             bz + r * (math.cos(a) * e1[2] + math.sin(a) * e2[2]))
            for a in (0.0, 1.571, 3.142, 4.712)
        ]
        for q in range(4):
            tri = [base[q], base[(q + 1) % 4], tip]
            n = GF.face_n(tri)
            mid = tuple(sum(p[c] for p in tri) / 3 for c in range(3))
            if GF.dot(n, GF.sub(mid, (bx, bh + 0.15 + ln * 0.3, bz))) < 0:
                tri, n = tri[::-1], tuple(-c for c in n)
            if not GF.visible(n):
                continue
            F.add("u_crystal", tri, [(0.1, 0.9), (0.4, 0.9), (0.25, 0.1)],
                  colors=[glow(n, p[1]) for p in tri], facing=n, **grp)

    # Hovering animated cyan-lavender spirit flame crowning the Rift Conduit
    animated_wisp(F, cx, bh + 2.75, cz, 0.24, FLAME_SPIRIT, group="crystal", chunk=51)


def build_diadem(F):
    """Fluted gold crescent diadem & floating starlight diamonds framing Gardevoir on the raised h=1.0 island."""
    gold, pearl, bronze = (255, 177, 64), (255, 246, 174), (161, 70, 64)
    cx, cz, bh = GF.CX, GF.CZ, ISLAND_H

    def point(a, radius, front):
        dy = math.sin(a) * radius
        return (cx + math.cos(a) * radius, bh + 2.18 + dy, cz - 0.72 - 0.36 * dy + front)

    def face(pts, colors):
        F.add("u_jet", pts, [(0.01, 0.01)] * len(pts), colors=colors, group="diadem", chunk=50)

    last = None
    for i in range(41):
        a = math.radians(-222 + i * 6.6)
        thickness = 0.32 * math.sin(i * math.pi / 40) + 0.015
        ring = [point(a, 1.54, 0), point(a, 1.54 - thickness * 0.45, 0.13), point(a, 1.54 - thickness, 0)]
        if last:
            face([last[0], ring[0], ring[1], last[1]], [gold, gold, pearl, pearl])
            face([last[1], ring[1], ring[2], last[2]], [gold, gold, bronze, bronze])
        last = ring
    for i in range(-2, 3):
        x, h, z = cx + i * 0.56, bh + 4.45 - abs(i) * 0.36, cz - 1.15
        r = 0.20 if not i else 0.11
        for sign in (-1, 1):
            face([(x, h + 2 * r, z), (x + sign * r, h, z), (x, h - 2 * r, z)],
                 [pearl, gold if sign == 1 else (255, 124, 161), pearl])


def build_balconies_and_lilies(F, t):
    """Crisp rose-gold overlook balustrades on the NW & East h=2.0 lookout terraces, staircase lamp posts
    placed strictly on blocked cheek-wall tiles (zero walkable-tile intrusion), and shoreline lily pads."""
    # Lamp standards framing the upper cheek and base cheek of both 3-wide staircases (strictly on blocked cliff tiles!)
    for sx0, sz0, sx1, sz1 in layout.STAIRS:
        for lx in (sx0 - 0.35, sx1 + 1.35):
            # Top cheek sits on blocked cliff row sz0 (h=2.0 on NW, h=1.0..2.0 on East)
            top_h = t[(int(math.floor(lx)), sz0)][1]
            bot_h = t[(int(math.floor(lx)), sz1)][1]
            lantern(F, lx, sz0 + 0.35, group="lanterns", base=top_h, tint=FLAME_AMBER)
            lantern(F, lx, sz1 + 0.55, group="lanterns", base=bot_h, tint=FLAME_AMBER)

    # Low brass balustrades strictly flush on the h=2.0 terrace cliff lips (cleanly clearing bridge & stair cheeks!)
    balcony_spans = [
        # NW Fairy-Ring overlook lip (z=748.92 on h=2.0 terrace, stopping flush at NW stair stone cheeks)
        (73.15, 74.82, 748.92, 2.0),
        (78.18, 79.85, 748.92, 2.0),
        # East Overlook south cliff lip (clearing East Bridge SE post at x=106.85 and stopping at East stair cheek!)
        (107.25, 113.85, 753.92, 2.0),
    ]
    for left, right, bz, bh in balcony_spans:
        nposts = max(2, int(round(right - left)) + 1)
        for i in range(nposts):
            x = left + (right - left) * i / (nposts - 1)
            F.box("ev_bridge", x - 0.07, bz - 0.07, x + 0.07, bz + 0.07, bh, bh + 0.62, PLANK,
                  group="balcony", solid=False)
        for rh in (bh + 0.22, bh + 0.50):
            F.box("ev_bridge", left, bz - 0.04, right, bz + 0.04, rh, rh + 0.07, TRIM,
                  group="balcony", solid=False)

    # Shoreline lily pads in calm coves (avoiding bridge spans and waterfalls)
    for (x, z), (_, h, kind) in sorted(t.items()):
        if kind != "water":
            continue
        near = any(t.get(p, (0, 0, "water"))[2] not in ("water", "water_block") for p in layout.neighbours(x, z))
        if near and hash01(x, z, 96) > 0.64 and z not in (751, 752, 753):
            r = 0.26 + hash01(x, z, 98) * 0.22
            u = int(hash01(x, z, 99) > 0.5)
            F.flat("ev_lily", x + 0.5 - r, z + 0.5 - r, x + 0.5 + r, z + 0.5 + r, WH + 0.028,
                   uv=(u, 0, 1 - u, 1), group="lilies")


# ---------------------------------------------------------------------------------------------------------------
# fldtanime.narc updater (preserves all stock & ef_* entries, replaces only ev_* entries)
# ---------------------------------------------------------------------------------------------------------------

def field_animations(animations):
    """Replace only Everspring's ev_* entries in res/prebuilt/data/fldtanime.narc."""
    anim_path = os.path.join(ROOT, ANIMATIONS_REL)
    header, btnf, files = narc.read_files(anim_path)
    table = files[0]
    count = int.from_bytes(table[:4], "little")
    assert len(table) == 4 + count * 52 and len(files) == count + 1
    entries = []
    members = []
    for i, member in enumerate(files[1:]):
        entry = table[4 + i * 52 : 4 + (i + 1) * 52]
        if not entry.startswith(b"ev_"):
            entries.append(entry)
            members.append(member)
    for name, (frames, ticks, member) in animations.items():
        assert name.startswith("ev_") and len(name) <= 16 and 1 < frames < 18
        sequence = b"".join(bytes((i, ticks - 1)) for i in range(frames))
        entries.append(name.encode().ljust(16, b"\0") + sequence.ljust(36, b"\xff"))
        members.append(member)
    table = len(entries).to_bytes(4, "little") + b"".join(entries)
    return narc.build(header, btnf, [table, *members])


# ---------------------------------------------------------------------------------------------------------------
# assembly
# ---------------------------------------------------------------------------------------------------------------

def art_faces():
    t = layout.tiles()
    F = Art()
    build_ground(F, t)
    build_curbs_and_terraces(F, t)
    build_waterfalls(F, t)
    info = {}
    info["crowns"] = build_forest(F, t)
    info["rocks"], info["islets"] = build_rocks_and_islets(F, t)
    info["transitions"], info["tips"], info["wildflowers"] = build_transitions_and_foliage(F, t)
    build_bridge(F)
    info["lanterns"] = build_lanterns(F, t)
    info["mushrooms"] = build_mushrooms(F, t)
    info["spiral_blossoms"] = build_spiral(F, t)
    build_crystal(F)
    build_diadem(F)
    build_balconies_and_lilies(F, t)
    info["fountain"] = GF.build(F, base_h=ISLAND_H)
    return F, info


def stock_gate_props():
    out = {}
    for c in layout.CHUNKS:
        raw = subprocess.run(["git", "-C", ROOT, "show", f"HEAD:{OUT_MAP_DIR}/map_data_{c:03d}.bin"], check=True,
                             capture_output=True).stdout
        out[c] = [p for p in mapdata.read_props(mapdata.unpack(raw)["props"]) if p["model"] == 40]
    return out


def build():
    tex = TM.build_set()
    textures = {name: {"size": list(size), "palette": pal} for name, (pal, size) in tex["table"].items()}
    F, info = art_faces()
    out = {}
    for c, cell in layout.CHUNKS.items():
        mesh = F.mesh(c)
        model = nsbmd.mesh_to_model(mesh, cell, name=mesh["name"], textures=textures)
        nsb = nsbmd.build_bmd([model])
        perm = collision.permissions(c)
        bd = collision.bdhc(c)
        props = mapdata.write_props(layout.GATE_PROPS[c])
        data = mapdata.pack(perm, props, nsb, bd)
        out[c] = dict(model=model, nsb=nsb, perm=perm, bdhc=bd, props=props, data=data, mesh=mesh)
    return out, F, info, tex


# ---------------------------------------------------------------------------------------------------------------
# checks
# ---------------------------------------------------------------------------------------------------------------

def floor_check(out, t):
    faces = {}
    for c, o in out.items():
        mesh = nsbmd.model_to_mesh(nsbmd.parse_bmd(o["nsb"])["models"][0], layout.CHUNKS[c])
        for me in mesh["meshes"]:
            P = me["positions"]
            for f in me["quads"] + me["tris"]:
                vs = [P[i] for i in f]
                nx, ny, nz = GF.face_n(vs)
                if abs(ny) < 0.999 and not (me["material"] == "ev_bridge" and ny > 0.85):
                    continue
                for tx in range(math.floor(min(v[0] for v in vs)), math.ceil(max(v[0] for v in vs))):
                    for tz in range(math.floor(min(v[2] for v in vs)), math.ceil(max(v[2] for v in vs))):
                        if point_in_poly(tx + 0.5, tz + 0.5, [(v[0], v[2]) for v in vs]):
                            x0, h0, z0 = vs[0]
                            floor = h0 - (nx * (tx + 0.5 - x0) + nz * (tz + 0.5 - z0)) / ny
                            faces.setdefault((tx, tz), []).append((floor, me["material"]))
    bad, missing = [], []
    for (x, z), v in t.items():
        if v[0] & layout.BLOCK:
            continue
        layers = faces.get((x, z), [])
        expected = "ev_bridge" if v[2] == "bridge" else ground_mat(t, x, z)[0]
        if not any(m == expected and abs(h - v[1]) < 0.05 for h, m in layers):
            missing.append((x, z))
        hs = [h for h, m in layers if h <= v[1] + 0.6 and m not in ("ev_tgrass_tips", "u_blossom", "ev_flw_lit", "ev_tuft", "ev_root", "ev_petal", "ev_foam", "ev_eddy", "ev_ripple", "ev_lily")]
        if not hs or abs(max(hs) - v[1]) > 0.30:
            bad.append((x, z))
    return bad, missing


def point_in_poly(px, pz, poly):
    inside = False
    n = len(poly)
    for i in range(n):
        (x0, z0), (x1, z1) = poly[i], poly[(i + 1) % n]
        if (z0 > pz) != (z1 > pz):
            xi = x0 + (pz - z0) * (x1 - x0) / (z1 - z0)
            if px < xi:
                inside = not inside
    return inside


def clearance_check(F, t):
    """Nothing solid inside a walkable tile's inner 0.8 x 0.8 below 1.3 tiles above its floor."""
    bad = set()
    walk = {k for k, v in t.items() if not v[0] & layout.BLOCK}
    for pts in F.solids:
        samples = list(pts) + [tuple(sum(p[k] for p in pts) / len(pts) for k in range(3))]
        samples += [tuple((pts[i][k] + pts[(i + 1) % len(pts)][k]) / 2 for k in range(3)) for i in range(len(pts))]
        for x, h, z in samples:
            tx, tz = math.floor(x), math.floor(z)
            if (tx, tz) in walk and 0.1 < x - tx < 0.9 and 0.1 < z - tz < 0.9 and h < t[(tx, tz)][1] + 1.3:
                bad.add((tx, tz))
    return sorted(bad)


def run_checks(out, F, info, tex):
    t = layout.tiles()
    res = []
    for desc, ok in layout.checks():
        res.append(("layout: " + desc, ok))
    set_parsed = nsbtx.parse(tex["bytes"])
    T = {x["name"]: x for x in set_parsed["textures"]}
    P = {x["name"] for x in set_parsed["palettes"]}
    for c, o in out.items():
        sec = mapdata.unpack(o["data"])
        res.append((f"chunk {c}: map_data sections unpack (perm {len(sec['permissions'])}, props {len(sec['props'])}, "
                    f"model {len(sec['model'])}, BDHC {len(sec['bdhc'])} B)",
                    len(sec["permissions"]) == 2048 and sec["model"] == o["nsb"] and sec["bdhc"] == o["bdhc"]))
        offp = collision.check_permissions(c, sec["permissions"])
        res.append((f"chunk {c}: permissions equal the layout ({len(offp)} off)", not offp))
        offh = collision.check_bdhc(c, sec["bdhc"])
        res.append((f"chunk {c}: BDHC height at tile centres and quarter steps matches terrain ({len(offh)} off)", not offh))
        b = mapdata.read_bdhc(sec["bdhc"])
        res.append((f"chunk {c}: BDHC {len(sec['bdhc'])} B <= {BDHC_BUFFER} ({len(b['plates'])} plates, "
                    f"{len(b['strips'])} strips)", len(sec["bdhc"]) <= BDHC_BUFFER))
        res.append((f"chunk {c}: model {len(o['nsb'])} B <= {MODEL_BUFFER} (MAP_MODEL_FILE_SIZE)",
                    len(o["nsb"]) <= MODEL_BUFFER))
        back = nsbmd.parse_bmd(o["nsb"])
        res.append((f"chunk {c}: NSBMD parse -> rebuild byte-identical", nsbmd.build_bmd(back["models"]) == o["nsb"]))
        bad = []
        for m in back["models"][0]["materials"]:
            tx = T.get(m["texture"])
            if not tx or m["palette"] not in P or (tx["w"], tx["h"]) != (m["orig_width"], m["orig_height"]):
                bad.append(m["name"])
        res.append((f"chunk {c}: all {len(back['models'][0]['materials'])} materials' textures + palettes exist in "
                    f"set 077 with matching sizes (bad: {bad})", not bad))
        props = mapdata.read_props(sec["props"])
        res.append((f"chunk {c}: gatehouse props identical to stock HEAD ({len(props)} x model 40)",
                    props == stock_gate_props()[c]))
    for x, edge in ((layout.X0, layout.X0), (layout.X1, layout.X1 + 1)):
        walls = {frozenset(pts) for pts, *_ in F.faces[chunk_of_x(x)]["ev_cliff"]}
        missing = [z for (tx, z), (_, h, kind) in t.items() if tx == x and kind == "tree" and h > G
                   and frozenset((edge, y, tz) for y in (G, h) for tz in (z, z + 1)) not in walls]
        res.append((f"forest edge x={edge} reaches city ground (missing rows: {missing})", not missing))
    fl, off = floor_check(out, t)
    res.append((f"every walkable tile is drawn at its layout height ({len(fl)} off: {fl[:6]})", not fl))
    res.append((f"Walkable tile centres have the expected surface material and height ({len(off)} off: {off[:6]})", not off))
    cl = clearance_check(F, t)
    res.append((f"nothing solid drawn low over a walkable tile ({len(cl)}: {cl[:8]})", not cl))
    fb = F.bounds["fountain"]
    fx0, fz0, fx1, fz1 = layout.FOUNTAIN_RECT
    res.append((f"fountain inside its blocked rect x {fx0}..{fx1 + 1}, z {fz0}..{fz1 + 1} "
                f"(x {fb[0]:.2f}..{fb[2]:.2f}, z {fb[1]:.2f}..{fb[3]:.2f}, top h {fb[4]:.2f})",
                fb[0] >= fx0 and fb[2] <= fx1 + 1 and fb[1] >= fz0 and fb[3] <= fz1 + 1))
    res.append((f"fountain entirely in map_data_050 (chunks {sorted(F.group_chunks['fountain'])}); statue centre "
                f"x {GF.CX} < 96", F.group_chunks["fountain"] == {50} and GF.CX < 96))
    cb = F.bounds["crystal"]
    cx0, cz0, cx1, cz1 = layout.CRYSTAL_RECT
    res.append((f"Rift Conduit inside its rect x {cx0}..{cx1 + 1}, z {cz0}..{cz1 + 1} (x {cb[0]:.2f}..{cb[2]:.2f}, "
                f"z {cb[1]:.2f}..{cb[3]:.2f}) and in map_data_051",
                cb[0] >= cx0 and cb[2] <= cx1 + 1 and cb[1] >= cz0 and cb[3] <= cz1 + 1
                and F.group_chunks["crystal"] == {51}))
    for f in tex["fails"]:
        res.append(("set 077: " + f, False))
    anims = tex["animations"]
    res.append((f"field animations: {len(anims)} ev_* tracks ({', '.join(sorted(anims))})",
                len(anims) >= 5 and all(k in T for k in anims)))
    ltext, lfails = build_lighting()
    for f in lfails:
        res.append((f, False))
    res.append((f"lighting_set_005: {len(json.loads(ltext))} time blocks, lighting_set_000 schema, 5-bit colours, "
                f"stock directions and lights 1..3", not lfails))
    vb, vo = tex["vram"]
    res.append((f"set 077: {len(tex['generated'])} textures round-trip, stock unchanged, VRAM {sum(vo)} B ({sum(vo) / 1024:.1f} KB) <= "
                f"{TM.VRAM_TARGET // 1024} KB target (budget {TM.VRAM_BUDGET // 1024} KB)", not tex["fails"]))
    return res


# ---------------------------------------------------------------------------------------------------------------
# lighting_set_005: the Everspring twilight-fairy curve
# ---------------------------------------------------------------------------------------------------------------

LIGHTING_REL = "res/field/lighting/lighting_set_005.json"
LIGHTING_TEMPLATE = "res/field/lighting/lighting_set_000.json"
NIGHT = ((12, 12, 21), (14, 13, 18), (10, 9, 14), (14, 13, 18), (9, 8, 14))
LIGHT_CURVE = {
    0: NIGHT,
    7200: NIGHT,
    8100: ((13, 12, 21), (12, 11, 16), (12, 11, 15), (10, 9, 15), (10, 9, 14)),
    9000: ((16, 13, 21), (12, 11, 14), (11, 10, 13), (12, 11, 15), (13, 11, 15)),
    14400: ((22, 21, 24), (15, 15, 15), (10, 10, 11), (15, 15, 16), (14, 14, 15)),
    20700: ((25, 25, 26), (16, 16, 16), (10, 11, 11), (16, 16, 16), (14, 14, 15)),
    21600: ((26, 26, 26), (17, 17, 17), (11, 11, 11), (17, 17, 17), (14, 14, 14)),
    27000: ((27, 26, 26), (18, 18, 17), (11, 12, 12), (18, 18, 18), (14, 14, 14)),
    27900: ((26, 24, 25), (17, 16, 16), (11, 11, 12), (17, 17, 17), (13, 13, 14)),
    30600: ((23, 20, 23), (15, 15, 15), (11, 11, 12), (17, 16, 17), (13, 12, 13)),
    32400: ((22, 17, 21), (15, 14, 15), (11, 11, 13), (16, 15, 17), (12, 10, 12)),
    33300: ((20, 14, 20), (14, 13, 15), (12, 11, 13), (15, 14, 16), (11, 9, 12)),
    34200: ((17, 13, 21), (14, 13, 15), (12, 11, 14), (14, 13, 16), (10, 9, 13)),
    36000: ((13, 12, 21), (14, 13, 16), (11, 10, 14), (14, 13, 17), (9, 8, 13)),
    43200: NIGHT,
}


def build_lighting():
    raw = subprocess.run(["git", "-C", ROOT, "show", f"HEAD:{LIGHTING_TEMPLATE}"], check=True,
                         capture_output=True).stdout.decode()
    tmpl = json.loads(raw)
    fails = []
    out = json.loads(raw)
    rgb = lambda c: {"red": c[0], "green": c[1], "blue": c[2]}  # noqa: E731
    for blk in out:
        cur = LIGHT_CURVE.get(blk["endTime"])
        if cur is None:
            fails.append(f"lighting: no curve entry for endTime {blk['endTime']}")
            continue
        blk["lights"][0]["color"] = rgb(cur[0])
        for key, c in zip(("diffuseColor", "ambientColor", "specularColor", "emissionColor"), cur[1:]):
            blk[key] = rgb(c)
    text = json.dumps(out, indent=4) + "\n"
    back = json.loads(text)

    def shape(v):
        return {k: shape(x) for k, x in v.items()} if isinstance(v, dict) else [shape(x) for x in v] \
            if isinstance(v, list) else type(v).__name__
    if shape(back) != shape(tmpl) or [list(b.keys()) for b in back] != [list(b.keys()) for b in tmpl]:
        fails.append("lighting: schema differs from lighting_set_000")
    if [b["endTime"] for b in back] != [b["endTime"] for b in tmpl]:
        fails.append("lighting: block times differ from stock")
    for b in back:
        cols = [b[k] for k in ("diffuseColor", "ambientColor", "specularColor", "emissionColor")] + \
            [lt["color"] for lt in b["lights"]]
        if any(not (0 <= v <= 31) or not isinstance(v, int) for c in cols for v in c.values()):
            fails.append(f"lighting: colour out of 5-bit range at endTime {b['endTime']}")
        if [lt["direction"] for lt in b["lights"]] != [lt["direction"] for lt in tmpl[back.index(b)]["lights"]]:
            fails.append(f"lighting: light directions changed at endTime {b['endTime']}")
        if b["lights"][1:] != tmpl[back.index(b)]["lights"][1:]:
            fails.append(f"lighting: lights 1..3 changed at endTime {b['endTime']}")
    return text, fails


# ---------------------------------------------------------------------------------------------------------------
# preview rasteriser
# ---------------------------------------------------------------------------------------------------------------

VIEWS = {
    "east_arrival": (118, 757),
    "east_overlook": (111, 751),
    "east_bridge": (104, 752),
    "fountain": (94, 754),
    "crystal": (97, 749),
    "falls": (94, 747),
    "west_bridge": (84, 752),
    "west_approach": (76, 754),
    "meadow": (79, 759),
    "alcove": (76, 747),
}


def render(out, tex, target, path, night=False, w=640, h=360, top=False, zoom=1.0, target_h=0.0):
    import numpy as np
    from PIL import Image
    btx = nsbtx.parse(tex["bytes"])
    textures = {t["name"]: t for t in btx["textures"]}
    palettes = {p["name"]: p["colors"] for p in btx["palettes"]}
    texs = {}
    pitch, yaw, dist, fovy = math.radians(46), 0.0, 415.0, math.radians(13.8) * 2
    tx, tz = target
    if not top and zoom == 1:
        target_h += layout.tiles()[int(tx), int(tz)][1]
        if 88 <= tx <= 100 and 746 <= tz <= 758:
            pitch, dist, fovy = math.radians(37), 387.0, math.radians(14.9) * 2
            target_h += 1.0
            tz -= 0.875
        elif 101 <= tx <= 115 and 745 <= tz <= 754:
            pitch, yaw, dist, fovy = math.radians(39), math.radians(5.5), 440.0, math.radians(14.5) * 2
            target_h += 0.7
            tz -= 0.7
        elif 82 <= tx <= 86 and 750 <= tz <= 754:
            pitch, yaw, dist, fovy = math.radians(41.5), math.radians(-5.0), 433.0, math.radians(14.3) * 2
            target_h += 0.5
            tz -= 0.6
    if top:
        pitch, dist, fovy = math.radians(89.0), 3000.0, math.radians(15.5)
    fovy = 2 * math.atan(math.tan(fovy / 2) / zoom)
    tgt = np.array([(tx + 0.5) * 16, 16.0 + 16 * target_h, (tz + 0.5) * 16])
    cam = tgt + np.array([
        dist * math.cos(pitch) * math.sin(yaw),
        dist * math.sin(pitch),
        dist * math.cos(pitch) * math.cos(yaw),
    ])
    fwd = (tgt - cam) / np.linalg.norm(tgt - cam)
    right = np.cross(fwd, [0, 1, 0])
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    f = 1 / math.tan(fovy / 2)
    img = np.zeros((h, w, 3))
    img[:] = (0.10, 0.08, 0.18) if night else (0.55, 0.62, 0.85)
    zb = np.full((h, w), np.inf)
    light = np.array([0.46, -0.88, -0.11]) * -1
    lc = (0.45, 0.42, 0.62) if night else (0.85, 0.82, 0.90)
    amb = (0.42, 0.40, 0.60) if night else (0.62, 0.60, 0.66)
    for c, o in out.items():
        mesh = nsbmd.model_to_mesh(nsbmd.parse_bmd(o["nsb"])["models"][0], layout.CHUNKS[c])
        mats = {m["name"]: m for m in mesh["materials"]}
        for me in mesh["meshes"]:
            m = mats[me["material"]]
            lit = m["polygon_attr"]["lights"] != 0
            two = m["polygon_attr"]["cull"] != "back"
            key = m["texture"], m["palette"]
            if key not in texs:
                rgba, _ = nsbtx.decode(textures[key[0]], palettes[key[1]])
                texs[key] = np.array(rgba, float) / 255.0
            T = texs[key]
            P = np.array(me["positions"]) * [16, 16, 16] + [0, 16, 0]
            UV = np.array(me["uvs"])
            CO = np.array(me["colors"], float) / 255.0
            NO = np.array([n if n else [0, 1, 0] for n in me["normals"]]) if me["normals"] else None
            rel = P - cam
            xc, yc, zc = rel @ right, rel @ up, rel @ fwd
            sx = w / 2 + xc / zc * f * h / 2
            sy = h / 2 - yc / zc * f * h / 2
            tris = [tuple(q) for q in me["tris"]] + [tri for q in me["quads"] for tri in ((q[0], q[1], q[2]), (q[0], q[2], q[3]))]
            for a, b, cc in tris:
                if min(zc[a], zc[b], zc[cc]) < 50:
                    continue
                x0, y0, x1, y1, x2, y2 = sx[a], sy[a], sx[b], sy[b], sx[cc], sy[cc]
                area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
                if area == 0 or (area > 0 and not two):
                    continue
                bx0, bx1 = max(int(min(x0, x1, x2)), 0), min(int(max(x0, x1, x2)) + 1, w)
                by0, by1 = max(int(min(y0, y1, y2)), 0), min(int(max(y0, y1, y2)) + 1, h)
                if bx0 >= bx1 or by0 >= by1:
                    continue
                gy, gx = np.mgrid[by0:by1, bx0:bx1] + 0.5
                w0 = ((x1 - gx) * (y2 - gy) - (x2 - gx) * (y1 - gy)) / area
                w1 = ((x2 - gx) * (y0 - gy) - (x0 - gx) * (y2 - gy)) / area
                w2 = 1 - w0 - w1
                msk = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
                if not msk.any():
                    continue
                iz = w0 / zc[a] + w1 / zc[b] + w2 / zc[cc]
                depth = 1 / iz
                sub = zb[by0:by1, bx0:bx1]
                msk &= depth < sub
                if not msk.any():
                    continue
                pu = (w0 * UV[a, 0] / zc[a] + w1 * UV[b, 0] / zc[b] + w2 * UV[cc, 0] / zc[cc]) * depth
                pv = (w0 * UV[a, 1] / zc[a] + w1 * UV[b, 1] / zc[b] + w2 * UV[cc, 1] / zc[cc]) * depth
                th, tw = T.shape[:2]
                sample = T[np.floor(pv * th).astype(int) % th, np.floor(pu * tw).astype(int) % tw]
                msk &= sample[..., 3] > 0.5
                tc = sample[..., :3]
                if lit:
                    sh = [np.array([amb[k] + lc[k] * 0.8 * max(0.0, float(np.dot(NO[v], light))) for k in range(3)])
                          for v in (a, b, cc)]
                    shade = w0[..., None] * sh[0] + w1[..., None] * sh[1] + w2[..., None] * sh[2]
                    col = tc * np.clip(shade, 0, 1.15)
                else:
                    vc = (w0[..., None] * CO[a] + w1[..., None] * CO[b] + w2[..., None] * CO[cc])
                    col = tc * vc
                reg = img[by0:by1, bx0:bx1]
                reg[msk] = np.clip(col[msk], 0, 1)
                sub[msk] = depth[msk]
    Image.fromarray((img * 255).astype("uint8")).resize((w * 2, h * 2), Image.NEAREST).save(path)


def write_preview(d, out, tex):
    os.makedirs(d, exist_ok=True)
    TM.write_preview(os.path.join(d, "tex"), tex["generated"])
    for name, tgt in VIEWS.items():
        render(out, tex, tgt, os.path.join(d, f"view_{name}.png"))
    render(out, tex, VIEWS["fountain"], os.path.join(d, "view_fountain_night.png"), night=True)
    render(out, tex, (95.5, 751.5), os.path.join(d, "top.png"), w=1280, h=640, top=True, zoom=1.45)
    render(out, tex, (94.5, 751.5), os.path.join(d, "zoom_fountain.png"), zoom=2.3, target_h=3.0)
    print("wrote previews to", d)


# ---------------------------------------------------------------------------------------------------------------

def main():
    args = sys.argv[1:]
    out, F, info, tex = build()
    anim_narc = field_animations(tex["animations"])
    res = run_checks(out, F, info, tex)
    if "--check-files" in args:
        expected = {
            TM.SET_REL: tex["bytes"],
            LIGHTING_REL: build_lighting()[0].encode(),
            ANIMATIONS_REL: anim_narc,
        }
        for c, o in out.items():
            expected[f"{OUT_MAP_DIR}/map_data_{c:03d}.bin"] = o["data"]
        for path, data in expected.items():
            with open(os.path.join(ROOT, path), "rb") as stream:
                res.append((f"{path} matches generator", stream.read() == data))
    TM.report(tex)
    print(f"\n{'chunk':>5} {'polys':>6} {'tris':>5} {'quads':>6} {'verts':>6} {'mats':>4} {'model B':>8} {'BDHC B':>7} "
          f"{'map_data B':>10}")
    total = 0
    for c, o in out.items():
        st = nsbmd.model_stats(o["model"])
        total += st["polygons"]
        print(f"{c:>5} {st['polygons']:>6} {st['triangles']:>5} {st['quads']:>6} {st['vertices_sent']:>6} "
              f"{len(o['model']['materials']):>4} {len(o['nsb']):>8} {len(o['bdhc']):>7} {len(o['data']):>10}")
    print(f"total {total} polygons")
    print("faces by group (before strip packing): " + ", ".join(f"{k} {v}" for k, v in sorted(F.groups.items())))
    print(f"crowns {info['crowns']}, rocks {info['rocks']}, islets {info['islets']}, lanterns {info['lanterns']}, "
          f"mushrooms {info['mushrooms']}, spiral blossoms {info['spiral_blossoms']}")
    s, _ = GF.summary()
    print("Gardevoir Fountain (map_data_050):\n" + s)
    nfail = 0
    for desc, ok in res:
        if not ok or "--verbose" in args or not desc.startswith("layout: "):
            print(("PASS " if ok else "FAIL ") + desc)
        nfail += not ok
    print(f"({sum(1 for d, _ in res if d.startswith('layout: '))} layout checks, all "
          f"{'pass' if all(ok for d, ok in res if d.startswith('layout: ')) else 'NOT passing'}; --verbose lists them)")
    print(f"{nfail} failed")
    if "--preview" in args:
        write_preview(args[args.index("--preview") + 1], out, tex)
    if "--write" in args:
        if nfail:
            print("refusing to write: checks failed")
            return 1
        open(os.path.join(ROOT, TM.SET_REL), "wb").write(tex["bytes"])
        open(os.path.join(ROOT, LIGHTING_REL), "w").write(build_lighting()[0])
        open(os.path.join(ROOT, ANIMATIONS_REL), "wb").write(anim_narc)
        for c, o in out.items():
            open(os.path.join(ROOT, OUT_MAP_DIR, f"map_data_{c:03d}.bin"), "wb").write(o["data"])
        print(f"wrote {TM.SET_REL} ({len(tex['bytes'])} B), {LIGHTING_REL}, {ANIMATIONS_REL} ({len(anim_narc)} B), " +
              ", ".join(f"{OUT_MAP_DIR}/map_data_{c:03d}.bin ({len(o['data'])} B)" for c, o in out.items()))
    return 1 if nfail else 0


if __name__ == "__main__":
    sys.exit(main())
