"""Shared by every Valley Windworks builder: textures, their animations, and the mesh a building or machine is drawn on.

A model is a function that draws on a Piece around its own origin: one unit is one tile, y is up, the camera looks north (-z), so a
front faces +z. A texture module has textures(), which returns {name: tex(...)}. Every name starts with "ww_" and has at most 15 letters.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / p) for p in ("tools/valley_windworks", "tools/verity_bluffs", "tools/lake_verity", "tools/canalave", "tools/coronet_lava")]
sys.path.insert(0, str(ROOT / "tools/old_chateau"))      # its house.py wants its own textures.py; Verity Bluffs has another of that name
import house  # noqa: E402

sys.path.pop(0)
sys.modules.pop("textures")
import narc  # noqa: E402
import nsbmd  # noqa: E402
import nsbtx  # noqa: E402

ANIMATIONS = ROOT / "res/prebuilt/data/fldtanime.narc"
hexes = lambda s: [tuple(bytes.fromhex(c)) for c in s.split()]  # noqa: E731


def tex(img, pal, kind="solid", lit=True, two_sided=False, frames=None, ticks=6, alpha=31, polygon_id=0):
    """img: rows of colour numbers, both sides a power of two from 8 to 256. pal: "rrggbb rrggbb ..." or a list of colours.

    kind: "solid" (16 colours), "cut" (16 colours, number 0 is a hole) or "soft" (8 colours, img = colour + 8 * alpha, alpha 0..31).
    lit=False keeps full brightness whatever the light. frames: up to 17 images of the same size, each shown for `ticks` frames."""
    pal = hexes(pal) if isinstance(pal, str) else [tuple(int(v) for v in c) for c in pal]
    n = 8 if kind == "soft" else 16
    assert len(pal) <= n, len(pal)
    img = np.asarray(img).astype("uint8")
    assert all(v in (8, 16, 32, 64, 128, 256) for v in img.shape), img.shape
    assert kind == "soft" or img.max() < 16
    return dict(img=img, pal=pal + [pal[-1]] * (n - len(pal)), kind=kind, lit=lit, two=two_sided or kind != "solid", frames=frames, ticks=ticks, alpha=alpha, id=polygon_id or (8 if kind == "soft" else 0))


def _texels(a, kind):
    a = np.asarray(a).astype("uint8")
    return a.tobytes() if kind == "soft" else (a[:, ::2] | a[:, 1::2] << 4).astype("uint8").tobytes()


def pack(textures, base=None, limit=200 * 1024):
    """-> (nsbtx file, material definitions by name, animations). base: the bytes of a shared set; ours are put after what it already has."""
    texs, pals, defs, moving = [], [], {}, {}
    if base:
        old = nsbtx.parse(base)
        texs = [t for t in old["textures"] if not t["name"].startswith("ww_")]
        pals = [p for p in old["palettes"] if not p["name"].startswith("ww_")]
    names = {p["name"] for p in pals}
    for t in texs:                                      # the shared pictures can be drawn with too
        pal = t["name"] if t["name"] in names else next((p for p in names if p.startswith(t["name"].split(".")[0][:12])), None)
        if pal:
            defs[t["name"]] = {"name": t["name"], "texture": t["name"], "palette": pal, "size": [t["w"], t["h"]], "repeat": [True, True],
                               "polygon_attr": {"lights": 1, "cull": "none" if t["c0"] else "back", "fog": True}}
    for name, t in textures.items():
        assert name.startswith("ww_") and len(name) <= 15, name
        h, w = t["img"].shape
        entry = dict(name=name, fmt=6 if t["kind"] == "soft" else 3, w=w, h=h, c0=int(t["kind"] == "cut"), data=_texels(t["img"], t["kind"]))
        texs.append(entry)
        pals.append({"name": name, "colors": [nsbtx.bgr555(c) for c in t["pal"]], "pltt4": 0})
        if t["frames"]:
            keys, order = [], []
            for f in t["frames"]:
                k = _texels(f, t["kind"])
                if k not in keys:
                    keys.append(k)
                order.append(keys.index(k))
            assert 1 < len(order) < 18 and _texels(t["img"], t["kind"]) == _texels(t["frames"][0], t["kind"]), name
            moving[name] = order, t["ticks"], nsbtx.build([dict(entry, name=f"{name}.{i}", data=k) for i, k in enumerate(keys)], [])
        defs[name] = {"name": name, "texture": name, "palette": name, "size": [w, h], "repeat": [True, True], **({"alpha": t["alpha"]} if t["alpha"] < 31 else {}),
                      "polygon_attr": {"lights": 1 if t["lit"] else 0, "cull": "none" if t["two"] else "back", "fog": t["lit"], "polygon_id": t["id"]}}
    blob = nsbtx.build(texs, pals)
    used = sum(nsbtx.vram_usage(nsbtx.parse(blob)))
    assert used <= limit, f"{used} bytes of textures"
    return blob, defs, moving


def field_animations(moving, group):
    """The shared archive with our moving pictures in it. group ("ww_o" outside, "ww_i" inside) is the start of the names we replace; everything
    else stays where it is, so the other builders' --check still passes. Moving textures must therefore be named ww_o... or ww_i..."""
    header, btnf, files = narc.read_files(ANIMATIONS)
    table, entries, members = files[0], [], []
    count = int.from_bytes(table[:4], "little")
    for i, member in enumerate(files[1:]):
        e = table[4 + i * 52:4 + (i + 1) * 52]
        if not e.startswith(group.encode()):
            entries.append(e)
            members.append(member)
    assert len(files) == count + 1
    for name in sorted(moving):
        order, ticks, blob = moving[name]
        assert name.startswith(group), name
        at = next((i for i, e in enumerate(entries) if e.startswith((b"oc_", b"ef_")) or (e.startswith(b"ww_") and e[:16].rstrip(b"\0") > name.encode())), len(entries))
        entries.insert(at, name.encode().ljust(16, b"\0") + b"".join(bytes((k, ticks - 1)) for k in order).ljust(36, b"\xff"))
        members.insert(at, blob)
    return narc.build(header, btnf, [len(entries).to_bytes(4, "little") + b"".join(entries), *members])


class Piece(house.House):
    """What models are drawn on. The drawing calls are house.House's: at() (move, turn, tip, scale), quad, flat, box, tube, light.

    baked=False (outside, and props): faces keep their normals and the field's lights shade them by the time of day.
    baked=True (inside): light() and ambient are worked out per corner and stored as colours, as in the Old Chateau."""

    def __init__(self, defs, baked=False, ambient=(.20, .22, .28)):
        super().__init__(defs, ambient)
        self.baked = baked

    def quad(self, mat, a, b, c, d, uv=((0, 0), (0, 1), (1, 1), (1, 0)), n=None, div=(1, 1), own=1.0):
        """a b c d: top-left, bottom-left, bottom-right, top-right as the viewer sees the face. n: None (worked out), one normal, or four (smooth).
        div=(across, down) cuts it up, which baked light needs to have a shape. own multiplies baked light only."""
        a, b, c, d = (self._m(p) for p in (a, b, c, d))
        if n is None:
            u, v = [b[i] - a[i] for i in range(3)], [d[i] - a[i] for i in range(3)]
            if max(map(abs, u)) < 1e-6:                 # the top edge of a fan is a point
                u = [c[i] - a[i] for i in range(3)]
            n = [(u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])] * 4
        else:
            n = [self._n(k) for k in (n if isinstance(n[0], (tuple, list)) else [n] * 4)]
        part = self.parts.setdefault(mat, {"positions": [], "uvs": [], "colors": [], "normals": [], "quads": [], "tris": []})
        (nu, nv), base = div, len(part["positions"])
        du, dv = (math.floor(min(t[k] for t in uv)) for k in (0, 1))
        mix = house.mix
        for j in range(nv + 1):
            for i in range(nu + 1):
                s, t = i / nu, j / nv
                k = mix(mix(n[0], n[3], s), mix(n[1], n[2], s), t)
                ln = math.sqrt(sum(v * v for v in k)) or 1
                k = tuple(v / ln for v in k)
                p, q = mix(mix(a, d, s), mix(b, c, s), t), mix(mix(uv[0], uv[3], s), mix(uv[1], uv[2], s), t)
                part["positions"].append(p)
                part["uvs"].append((q[0] - du, q[1] - dv))
                part["normals"].append(k)
                part["colors"].append((p, k, own))
        for j in range(nv):
            for i in range(nu):
                k = base + j * (nu + 1) + i
                part["quads"].append((k, k + nu + 1, k + nu + 2, k + 1))

    def tube(self, mat, rings, n=12, rate=(.25, .5), cap=None, own=1.0, smooth=True):
        """A turned piece: [(radius, height)] from the bottom up. n sides, shaded round when smooth."""
        rim = [2 * math.pi * i / n for i in range(n + 1)]
        run = 0.0
        for (r0, y0), (r1, y1) in zip(rings, rings[1:]):
            step = math.hypot(r1 - r0, y1 - y0)
            up = (r0 - r1) / (step or 1)
            for i in range(n):
                t, s = rim[i], rim[i + 1]
                p = lambda a, r, y: (math.sin(a) * r, y, math.cos(a) * r)  # noqa: E731
                k = lambda a: (math.sin(a) * (1 - up * up) ** .5, up, math.cos(a) * (1 - up * up) ** .5)  # noqa: E731
                ks = [k(t), k(t), k(s), k(s)] if smooth else k((t + s) / 2)
                self.quad(mat, p(t, r1, y1), p(t, r0, y0), p(s, r0, y0), p(s, r1, y1),
                          [(i * rate[0], -(run + step) * rate[1]), (i * rate[0], -run * rate[1]), ((i + 1) * rate[0], -run * rate[1]), ((i + 1) * rate[0], -(run + step) * rate[1])], ks, own=own)
            run += step
        r, y = rings[-1]
        if r > .02:
            for i in range(0, n, 2):
                e = [(math.sin(rim[k % n]) * r, y, math.cos(rim[k % n]) * r) for k in (i, i + 1, i + 2)]
                self.quad(cap or mat, (0, y, 0), *e, [(.5, .5)] + [(.5 + q[0] * .5 / r, .5 + q[2] * .5 / r) for q in e], (0, 1, 0), own=own)

    def triangles(self):
        return sum(2 * len(p["quads"]) + len(p["tris"]) for p in self.parts.values())

    def meshes(self, cx=0, cz=0):
        see_through = lambda m: self.defs[m]["polygon_attr"].get("polygon_id", 0)  # noqa: E731
        out = []
        for m in sorted(self.parts, key=lambda m: (see_through(m), m)):
            p = self.parts[m]
            me = {"name": m, "material": m, "positions": [(q[0] - cx, q[1], q[2] - cz) for q in p["positions"]], "uvs": p["uvs"], "quads": p["quads"], "tris": p["tris"]}
            if not self.defs[m]["polygon_attr"]["lights"]:
                me["colors"] = [[255] * 3] * len(p["positions"])
            elif self.baked:
                me["colors"] = [self.shade(*c) for c in p["colors"]]
            else:
                me["normals"] = p["normals"]
            out.append(me)
        return out

    def material(self, m):
        d = dict(self.defs[m])
        if self.baked:
            d["polygon_attr"] = {**d["polygon_attr"], "lights": 0, "fog": False}
        return d

    def model(self, name, cx=0, cz=0):
        """The finished model file. A chunk or a prop has its origin in the middle: nsbmd.mesh_to_model takes 16 tiles off x and z,
        so for a prop drawn around its own origin pass cx=-16, cz=-16."""
        meshes = self.meshes(cx, cz)
        return nsbmd.build_bmd([nsbmd.mesh_to_model({"name": name, "materials": [self.material(me["material"]) for me in meshes], "meshes": meshes}, (0, 0))])


def preview(models, texset, path, look=(0, 1, 0), pitch=50, yaw=0, dist=30.0, size=(960, 640), fov=22, sky=(.35, .55, .8), night=False, chunk=False):
    """A quick software picture of finished models: [(model bytes, (x, y, z) of its origin)]; chunk=True for whole map chunks
    drawn with cx=0. look: the tile looked at. Not the game's own light."""
    from PIL import Image
    sys.path.insert(0, str(ROOT / "tools/routes/r206_207"))
    import render
    meshes = []
    for data, at in models:
        for part in render.collect({min(render.K.CHUNKS): data}, render.texture_arrays(texset), render.NIGHT if night else render.DAY, {min(render.K.CHUNKS): (0, 0)}):
            part = list(part)
            part[0] = part[0] + (np.array(at) - (0 if chunk else np.array([16, 0, 16]))) * 16.0
            meshes.append(tuple(part))
    a, b = math.radians(pitch), math.radians(yaw)
    back = np.array([math.sin(b) * math.cos(a), math.sin(a), math.cos(b) * math.cos(a)])
    right = np.array([math.cos(b), 0, -math.sin(b)])
    up = np.cross(back, right)
    eye = np.array([look[0] * 16.0, 16 + look[1] * 16.0, look[2] * 16.0]) + back * dist * 16
    f = size[1] / 2 / math.tan(math.radians(fov / 2))

    def project(p):
        d = p - eye
        z = np.maximum(-(d @ back), .01)
        return size[0] / 2 + (d @ right) * f / z, size[1] / 2 - (d @ up) * f / z, z

    keep = []
    for m in meshes:
        z = project(m[0])[2]
        tris = [t for t in m[3] if min(z[i] for i in t) > 8]
        if tris:
            keep.append((*m[:3], tris, *m[4:]))
    Image.fromarray((np.clip(render.rasterise(keep, project, *size, sky), 0, 1) * 255).astype("uint8")).save(path)
