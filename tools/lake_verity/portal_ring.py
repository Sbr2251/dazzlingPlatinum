#!/usr/bin/env python3
"""Builds the launchpad ring around the terrace portal (assets/portal_ring.mesh.json) from a Forma model.

    python3 tools/lake_verity/portal_ring.py [--obj RING.obj] [--check]

The ring is modelled in Forma (https://github.com/wrong-nebula/forma, a headless CAD modeller) in
tools/lake_verity/forma/portal_ring.forma. Without --obj, this runs the pinned Forma release through npx to export
the model as OBJ (needs Node; `npx -y forma-3d@FORMA_VERSION`). The OBJ is then turned into the PLAN.md mesh format
that build_art.py merges into the chunks like the castle and the bridge:

- Forma units are tiles, Z up, +Y north, origin at the portal prop's centre on the terrace floor. This maps them
  to absolute tiles: x = CX + x, h = F1_H + z, z = CZ - y (a proper rotation, so the winding stays CCW-outward).
- Faces no field camera can see are dropped (README "Conventions"): undersides, and walls facing north. Of the
  glow, only the top is kept.
- Forma's n-gon caps (the pearls' hexagons) are fanned into quads; everything else is already quads.
- UVs: tops are planar at the terrace paving's scale (16 texels per tile), walls run along the arc, and the glow
  maps the centre line of lv_glow's soft blob across the groove, so it reads as one soft strip.
- Vertex colours are baked to match the castle: each vertex takes the colour of the nearest terrace paving vertex
  (so the ring picks up the castle bake's sun, sky and AO), shaded by the face's angle to the sun (SW, above)
  relative to an up-facing top, tinted per part, and snapped to 5-5-5.

No new textures: the band and pearls use lv_stone, the groove lv_glow, both already in set 61.
The ring is visual only: the terrace BDHC and permissions are unchanged (it is 1/16 tile tall).

--check: build in memory and compare with the checked-in asset instead of writing it.
"""

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import layout  # noqa: E402

FORMA_VERSION = "0.4.5"
FORMA_SRC = os.path.join(HERE, "forma", "portal_ring.forma")
OUT = os.path.join(HERE, "assets", "portal_ring.mesh.json")
CASTLE = os.path.join(HERE, "assets", "castle.mesh.json")

# The portal prop's centre (build_art.PORTAL_PROP: the launchpad tile centre, 2 units north), on the terrace floor.
CX = layout.LAUNCHPAD[0] + 0.5
CZ = layout.LAUNCHPAD[1] + 0.5 - 2 / 16
H0 = layout.F1_H

UV_PER_TILE = 0.25                       # lv_stone / lv_paving: 64 texels over 4 tiles, as on the castle
SUN = (-0.45, 0.80, 0.40)                # towards the sun: west (-x), up (+h), south (+z)
AMBIENT, DIFFUSE = 0.62, 0.38

# Forma part (OBJ "o" name) -> material, tint and which faces to keep
PARTS = {
    "band": {"material": "lv_stone", "tint": (0.86, 0.84, 0.92), "top_only": False},
    "glow": {"material": "lv_ring_glow", "tint": None, "color": (206, 140, 255), "top_only": True},
    "pearls": {"material": "lv_pearl", "tint": (1.0, 0.86, 0.92), "top_only": False},
}
MATERIALS = [
    {"name": "lv_stone", "texture": "lv_stone", "alpha": 31, "polygon_attr": {"cull": "back"}},
    {"name": "lv_pearl", "texture": "lv_stone", "alpha": 31, "polygon_attr": {"cull": "back"}},
    # translucent a3i5: its own polygon ID, distinct from the castle's glow 1, flame 2 and foam 3
    {"name": "lv_ring_glow", "texture": "lv_glow", "alpha": 31, "polygon_attr": {"cull": "none", "polygon_id": 4}},
]


def run_forma(src):
    tmp = tempfile.mkdtemp(prefix="forma_ring_")
    out = os.path.join(tmp, "ring.obj")
    cmd = ["npx", "-y", f"forma-3d@{FORMA_VERSION}", "eval", "--strict", "--scene", "--out", out, src]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=tmp)
    if r.returncode != 0 or not os.path.exists(out):
        sys.exit(f"forma failed ({' '.join(cmd)}):\n{r.stdout}{r.stderr}")
    return out


def read_obj(path):
    """{part: [[(x, y, z), ...] per face]} (Forma coordinates; OBJ indices are global and 1-based)."""
    verts, parts, cur = [], {}, None
    for line in open(path):
        tok = line.split()
        if not tok:
            continue
        if tok[0] == "v":
            verts.append(tuple(float(c) for c in tok[1:4]))
        elif tok[0] == "o":
            cur = tok[1]
            parts.setdefault(cur, [])
        elif tok[0] == "f":
            parts[cur].append([verts[int(t.split("/")[0]) - 1] for t in tok[1:]])
    return parts


def to_tiles(p):
    x, y, z = p
    return (round(CX + x, 4), round(H0 + z, 4), round(CZ - y, 4))


def sub(a, b):
    return tuple(i - j for i, j in zip(a, b))


def normal(face):
    """Newell normal (robust for n-gons), normalised."""
    n = [0.0, 0.0, 0.0]
    for i, a in enumerate(face):
        b = face[(i + 1) % len(face)]
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    ln = math.sqrt(sum(c * c for c in n)) or 1.0
    return tuple(c / ln for c in n)


def visible(n, top_only):
    """n in tile space (x east, h up, z south). Field cameras look north and down."""
    if top_only:
        return n[1] > 0.9
    if n[1] < -0.5:                       # underside, on the terrace floor
        return False
    return n[1] > 0.5 or n[2] > -0.1      # tops, and walls not facing north


def snap555(c):
    return [round(round(max(0, min(255, v)) * 31 / 255) * 255 / 31) for v in c]


def paving_sampler():
    castle = json.load(open(CASTLE))
    pts = []
    for me in castle["meshes"]:
        if me["material"] != "lv_paving":
            continue
        for p, c in zip(me["positions"], me["colors"]):
            if abs(p[1] - H0) < 0.01 and abs(p[0] - CX) < 6 and abs(p[2] - CZ) < 6:
                pts.append((p[0], p[2], c))
    assert pts, "no terrace paving around the launchpad in castle.mesh.json"

    def sample(x, z):
        return min(pts, key=lambda t: (t[0] - x) ** 2 + (t[1] - z) ** 2)[2]
    return sample


def shade(n):
    ln = math.sqrt(sum(c * c for c in SUN))
    sun = [c / ln for c in SUN]
    lam = lambda v: AMBIENT + DIFFUSE * max(0.0, sum(a * b for a, b in zip(v, sun)))  # noqa: E731
    return lam(n) / lam((0.0, 1.0, 0.0))


def face_uvs(part, face, n):
    if part == "glow":
        r = [math.hypot(p[0] - CX, p[2] - CZ) for p in face]
        r0, r1 = min(r), max(r)
        return [[0.5, (ri - r0) / ((r1 - r0) or 1.0)] for ri in r]
    if n[1] > 0.5:                                        # tops: planar, like the paving
        return [[p[0] * UV_PER_TILE, p[2] * UV_PER_TILE] for p in face]
    # walls: u along the arc (unwrapped around the face's first vertex), v down from the top
    a0 = math.atan2(face[0][2] - CZ, face[0][0] - CX)
    out = []
    for p in face:
        a = math.atan2(p[2] - CZ, p[0] - CX)
        a += 2 * math.pi * round((a0 - a) / (2 * math.pi))
        r = math.hypot(p[0] - CX, p[2] - CZ)
        out.append([a * r * UV_PER_TILE, (H0 + 1 - p[1]) * UV_PER_TILE])
    return out


def build(obj_path):
    parts = read_obj(obj_path)
    assert set(parts) == set(PARTS), f"Forma parts {sorted(parts)} != {sorted(PARTS)}"
    sample = paving_sampler()
    meshes = {}
    stats = {}
    for part, faces in parts.items():
        cfg = PARTS[part]
        me = meshes.setdefault(cfg["material"], {"material": cfg["material"], "positions": [], "uvs": [],
                                                 "colors": [], "tris": [], "quads": []})
        kept = 0
        for f in faces:
            face = [to_tiles(p) for p in f]
            n = normal(face)
            if not visible(n, cfg["top_only"]):
                continue
            uvs = face_uvs(part, face, n)
            base = len(me["positions"])
            for p, uv in zip(face, uvs):
                if cfg["tint"] is None:
                    col = cfg["color"]
                else:
                    pav = sample(p[0], p[2])
                    s = shade(n)
                    col = [pav[k] * s * cfg["tint"][k] for k in range(3)]
                me["positions"].append(list(p))
                me["uvs"].append([round(uv[0], 5), round(uv[1], 5)])
                me["colors"].append(snap555(col))
            idx = list(range(base, base + len(face)))
            if len(idx) == 3:
                me["tris"].append(idx)
            else:                                         # quads, and n-gons fanned into quads (+ a last tri)
                k = 1
                while k + 2 < len(idx):
                    me["quads"].append([idx[0], idx[k], idx[k + 1], idx[k + 2]])
                    k += 2
                if k + 1 < len(idx):
                    me["tris"].append([idx[0], idx[k], idx[k + 1]])
            kept += 1
        stats[part] = (len(faces), kept)
    mesh = {"name": "portal_ring", "origin_tile": [32, 0], "materials": MATERIALS,
            "meshes": [meshes[m["name"]] for m in MATERIALS if m["name"] in meshes]}
    return mesh, stats


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--obj", help="use this Forma OBJ export instead of running Forma")
    ap.add_argument("--check", action="store_true", help="compare with the checked-in asset, do not write")
    args = ap.parse_args()
    mesh, stats = build(args.obj or run_forma(FORMA_SRC))
    polys = sum(len(me["quads"]) + len(me["tris"]) for me in mesh["meshes"])
    for part, (n, kept) in stats.items():
        print(f"{part}: {n} Forma faces, {kept} kept")
    print(f"portal_ring: {polys} polygons, centre ({CX}, {CZ}), floor h {H0}")
    text = json.dumps(mesh, separators=(",", ":")) + "\n"
    if args.check:
        same = os.path.exists(OUT) and open(OUT).read() == text
        print("[ok] assets/portal_ring.mesh.json is up to date" if same else "[FAIL] assets/portal_ring.mesh.json differs")
        sys.exit(0 if same else 1)
    with open(OUT, "w", newline="\n") as f:
        f.write(text)
    print(f"wrote {os.path.relpath(OUT)}")


if __name__ == "__main__":
    main()
